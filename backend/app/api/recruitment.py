from asyncio import to_thread
from pathlib import Path
from uuid import UUID, uuid4

import asyncpg
from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Request,
    Response,
    UploadFile,
)

from app.core.auth import Recruiter, recruiter
from app.core.config import settings
from app.providers.storage import Storage
from app.repositories.db import audit, enqueue
from app.schemas.inputs import Assign, Campaign, CampaignPatch, Candidate, Consent
from app.services.candidates import latest_consent, normalize_phone, parse_csv
from app.services.resumes import MAX_UPLOAD, validate_document
from app.services.spreadsheets import (
    MAX_SPREADSHEET_BYTES,
    XLSX_MIME,
    excel_template,
    parse_xlsx,
)

router = APIRouter(prefix="/api")


def found(row, label):
    if not row:
        raise HTTPException(404, f"{label} not found")
    return dict(row)


def db_for(request):
    return request.app.state.db


@router.get("/campaigns")
async def campaigns(request: Request, user: Recruiter = Depends(recruiter)):
    rows = await db_for(request).fetch(
        """select c.*, (select count(*) from campaign_candidates cc where cc.campaign_id=c.id) as candidate_count
           from campaigns c where org_id=$1 order by created_at desc,id limit 250""", user.org,
    )
    return [dict(row) for row in rows]


@router.post("/campaigns", status_code=201)
async def create_campaign(payload: Campaign, request: Request, user: Recruiter = Depends(recruiter)):
    async with db_for(request).acquire() as db, db.transaction():
        row = await db.fetchrow(
            "insert into campaigns(org_id,title,company,description,settings) values($1,$2,$3,$4,$5) returning *",
            user.org, payload.title, payload.company, payload.description, payload.settings.model_dump(),
        )
        await audit(db, user.org, user.user, "Campaign created", row["id"])
    return dict(row)


@router.get("/campaigns/{campaign_id}")
async def campaign(campaign_id: UUID, request: Request, user: Recruiter = Depends(recruiter)):
    db = db_for(request)
    row = found(await db.fetchrow("select * from campaigns where org_id=$1 and id=$2", user.org, campaign_id), "Campaign")
    row["candidates"] = [dict(item) for item in await db.fetch(
        """select c.id,c.name,c.role,c.synthetic from candidates c join campaign_candidates cc on cc.candidate_id=c.id
           where cc.org_id=$1 and cc.campaign_id=$2 order by c.name""", user.org, campaign_id,
    )]
    row["plans"] = [dict(plan) for plan in await db.fetch(
        """select p.id,p.version,p.configuration,p.approved_at,r.criteria as rubric
           from interview_plans p join evaluation_rubrics r on r.plan_id=p.id
           where p.org_id=$1 and p.campaign_id=$2 order by p.version desc""", user.org, campaign_id,
    )]
    return row


@router.patch("/campaigns/{campaign_id}")
async def edit_campaign(campaign_id: UUID, payload: CampaignPatch, request: Request, user: Recruiter = Depends(recruiter)):
    async with db_for(request).acquire() as db, db.transaction():
        row = found(await db.fetchrow("select * from campaigns where org_id=$1 and id=$2 for update", user.org, campaign_id), "Campaign")
        new = payload.model_dump(exclude_none=True)
        fields = set(new) - {"status"}
        if fields and (row["status"] != "draft" or await db.fetchval(
            "select exists(select 1 from interview_plans where org_id=$1 and campaign_id=$2)", user.org, campaign_id,
        )):
            raise HTTPException(409, "Create a new campaign to change requirements after planning")
        status = new.pop("status", row["status"])
        allowed = {"draft": {"draft"}, "approved": {"approved", "paused", "completed"},
                   "active": {"active", "paused", "completed"}, "paused": {"paused", "active", "completed"},
                   "completed": {"completed"}}
        if status not in allowed[row["status"]]:
            raise HTTPException(409, "Invalid campaign status change")
        row.update(new)
        updated = await db.fetchrow(
            """update campaigns set title=$3,company=$4,description=$5,settings=$6,status=$7
               where org_id=$1 and id=$2 returning *""",
            user.org, campaign_id, row["title"], row["company"], row["description"], row["settings"], status,
        )
        await audit(db, user.org, user.user, f"Campaign updated ({status})", campaign_id)
    return dict(updated)


@router.post("/campaigns/{campaign_id}/approve")
async def approve_campaign(campaign_id: UUID, request: Request, user: Recruiter = Depends(recruiter)):
    async with db_for(request).acquire() as db, db.transaction():
        record = found(await db.fetchrow(
            "select * from campaigns where org_id=$1 and id=$2 for update", user.org, campaign_id,
        ), "Campaign")
        if record["status"] != "draft":
            raise HTTPException(409, "Campaign is already approved or closed")
        plan = await db.fetchval(
            "select id from interview_plans where org_id=$1 and campaign_id=$2 order by version desc limit 1",
            user.org, campaign_id,
        )
        if not plan:
            raise HTTPException(409, "Generate an interview plan first")
        await db.execute(
            "update interview_plans set approved_at=now(),approved_by=$3 where org_id=$1 and id=$2 and approved_at is null",
            user.org, plan, user.user,
        )
        await db.execute("update campaigns set status='approved' where org_id=$1 and id=$2", user.org, campaign_id)
        await audit(db, user.org, user.user, "Campaign and plan approved", campaign_id)
    return {"status": "approved", "plan_id": plan}


@router.get("/candidates")
async def candidates(request: Request, q: str = "", campaign_id: UUID | None = None, user: Recruiter = Depends(recruiter)):
    rows = await db_for(request).fetch(
        """select c.*, coalesce(s.contact_allowed and s.phone is not distinct from c.phone,false) as contact_allowed,
             (select count(*) from resumes r where r.candidate_id=c.id and r.status='ready') as resumes_ready
           from candidates c left join lateral (select * from consent_records x where x.candidate_id=c.id
             order by x.created_at desc,x.id desc limit 1) s on true
           where c.org_id=$1 and ($2='' or position(lower($2) in lower(c.name || ' ' || c.role || ' ' || coalesce(c.email,'')))>0)
             and ($3::uuid is null or exists(select 1 from campaign_candidates cc where cc.candidate_id=c.id and cc.campaign_id=$3))
           order by c.created_at desc,c.name limit 500""", user.org, q[:100], campaign_id,
    )
    return [dict(row) for row in rows]


async def insert_candidate(db, user, payload):
    try:
        phone = normalize_phone(payload.phone)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return await db.fetchrow(
        """insert into candidates(org_id,name,email,phone,role,experience,language,synthetic)
           values($1,$2,$3,$4,$5,$6,$7,$8) on conflict do nothing returning *""",
        user.org, payload.name, payload.email, phone, payload.role, payload.experience, payload.language, payload.synthetic,
    )


@router.post("/candidates", status_code=201)
async def create_candidate(payload: Candidate, request: Request, user: Recruiter = Depends(recruiter)):
    async with db_for(request).acquire() as db, db.transaction():
        result = await insert_candidate(db, user, payload)
        if not result:
            raise HTTPException(409, "A candidate with this email or number already exists")
        await audit(db, user.org, user.user, "Candidate added", result["id"])
    return dict(result)


@router.get("/candidates/import/template")
async def import_template(user: Recruiter = Depends(recruiter)):
    return Response(await to_thread(excel_template), media_type=XLSX_MIME, headers={
        "Content-Disposition": 'attachment; filename="scout-candidates-template.xlsx"',
    })


@router.post("/candidates/import")
async def import_candidates(request: Request, file: UploadFile = File(...), fictional: bool = False,
                            user: Recruiter = Depends(recruiter)):
    extension = Path(file.filename or "").suffix.lower()
    if extension not in {".csv", ".xlsx"}:
        raise HTTPException(422, "Choose an Excel (.xlsx) or CSV file")
    content = await file.read(MAX_SPREADSHEET_BYTES + 1)
    if len(content) > MAX_SPREADSHEET_BYTES:
        raise HTTPException(413, "Use a spreadsheet under 500 KB")
    spreadsheet = extension == ".xlsx"
    source = "Excel declaration" if spreadsheet else "CSV declaration"
    try:
        rows = await to_thread(parse_xlsx if spreadsheet else parse_csv, content)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    created, duplicates = [], 0
    async with db_for(request).acquire() as db, db.transaction():
        for candidate, permission in rows:
            candidate.synthetic = fictional
            row = await insert_candidate(db, user, candidate)
            if not row:
                duplicates += 1
                continue
            created.append(row["id"])
            await db.execute(
                """insert into consent_records(org_id,candidate_id,actor_id,phone,contact_allowed,source)
                   values($1,$2,$3,$4,$5,$6)""", user.org, row["id"], user.user, row["phone"], permission, source,
            )
        await audit(db, user.org, user.user, "Candidates imported from Excel" if spreadsheet else "Candidates imported from CSV")
    return {"created": created, "duplicates": duplicates}


@router.get("/candidates/{candidate_id}")
async def candidate(candidate_id: UUID, request: Request, user: Recruiter = Depends(recruiter)):
    db = db_for(request)
    row = found(await db.fetchrow("select * from candidates where org_id=$1 and id=$2", user.org, candidate_id), "Candidate")
    consent = await latest_consent(db, user.org, candidate_id)
    row["consent"] = dict(consent) if consent else None
    row["resumes"] = [dict(item) for item in await db.fetch(
        """select r.id,r.filename,r.status,r.created_at,x.claims from resumes r
           left join resume_extractions x on x.resume_id=r.id where r.org_id=$1 and r.candidate_id=$2
           order by r.created_at desc""", user.org, candidate_id,
    )]
    row["interviews"] = [dict(item) for item in await db.fetch(
        """select s.id,s.state,s.approved_at,s.snapshot->'plan' as plan,c.title,p.version,r.id as report_id
           from interview_sessions s join campaigns c on c.id=s.campaign_id join interview_plans p on p.id=s.plan_id
           left join candidate_reports r on r.session_id=s.id where s.org_id=$1 and s.candidate_id=$2 order by s.created_at desc""",
        user.org, candidate_id,
    )]
    return row


@router.patch("/candidates/{candidate_id}")
async def edit_candidate(candidate_id: UUID, payload: Candidate, request: Request, user: Recruiter = Depends(recruiter)):
    try:
        phone = normalize_phone(payload.phone)
        async with db_for(request).acquire() as db, db.transaction():
            await db.fetchval("select id from candidates where org_id=$1 and id=$2 for update", user.org, candidate_id)
            if await db.fetchval(
                """select exists(select 1 from interview_sessions where org_id=$1 and candidate_id=$2 and
                    state in ('INITIATING','SUBMISSION_UNKNOWN','RINGING','CONNECTED','CALL_ENDED','TRANSCRIPT_PROCESSING','EVALUATION_IN_PROGRESS'))""",
                user.org, candidate_id,
            ):
                raise HTTPException(409, "Wait for the active interview to finish")
            row = found(await db.fetchrow(
                """update candidates set name=$3,email=$4,phone=$5,role=$6,experience=$7,language=$8,synthetic=$9
                   where org_id=$1 and id=$2 returning *""",
                user.org, candidate_id, payload.name, payload.email, phone, payload.role, payload.experience,
                payload.language, payload.synthetic,
            ), "Candidate")
            await audit(db, user.org, user.user, "Candidate updated", candidate_id)
            return row
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except asyncpg.UniqueViolationError as exc:
        raise HTTPException(409, "Duplicate candidate") from exc


@router.post("/candidates/{candidate_id}/assign")
async def assign(candidate_id: UUID, payload: Assign, request: Request, user: Recruiter = Depends(recruiter)):
    async with db_for(request).acquire() as db, db.transaction():
        if not await db.fetchval("select id from candidates where org_id=$1 and id=$2 for update", user.org, candidate_id):
            raise HTTPException(404, "Candidate not found")
        if not await db.fetchval("select id from campaigns where org_id=$1 and id=$2 for update", user.org, payload.campaign_id):
            raise HTTPException(404, "Campaign not found")
        await db.execute(
            "insert into campaign_candidates(org_id,campaign_id,candidate_id) values($1,$2,$3) on conflict do nothing",
            user.org, payload.campaign_id, candidate_id,
        )
        await audit(db, user.org, user.user, "Candidate assigned to campaign", candidate_id)
    return {"assigned": True}


@router.post("/candidates/{candidate_id}/contact-permission")
async def permission(candidate_id: UUID, payload: Consent, request: Request, user: Recruiter = Depends(recruiter)):
    async with db_for(request).acquire() as db, db.transaction():
        row = found(await db.fetchrow(
            "select phone,synthetic from candidates where org_id=$1 and id=$2 for update", user.org, candidate_id,
        ), "Candidate")
        if (payload.adult_tester or payload.transcription_allowed) and not (row["synthetic"] and row["phone"] and payload.contact_allowed):
            raise HTTPException(422, "Tester permission requires a fictional profile with an adult tester's number")
        await db.execute(
            """insert into consent_records(org_id,candidate_id,actor_id,phone,contact_allowed,adult_tester,transcription_allowed,source)
               values($1,$2,$3,$4,$5,$6,$7,$8)""",
            user.org, candidate_id, user.user, row["phone"], payload.contact_allowed, payload.adult_tester,
            payload.transcription_allowed, payload.source,
        )
        await audit(db, user.org, user.user, "Contact permission changed", candidate_id)
    return {"contact_allowed": payload.contact_allowed}


@router.post("/candidates/{candidate_id}/resume", status_code=202)
async def upload_resume(candidate_id: UUID, request: Request, file: UploadFile = File(...), user: Recruiter = Depends(recruiter)):
    data = await file.read(MAX_UPLOAD + 1)
    filename = Path((file.filename or "").replace("\\", "/")).name[:180]
    try:
        mime = validate_document(filename, data)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    storage = Storage()
    resume_id = uuid4()
    path = f"{user.org}/{candidate_id}/{resume_id}{Path(filename).suffix.lower()}" if storage.remote else None
    uploaded = False
    try:
        async with db_for(request).acquire() as db, db.transaction():
            if not await db.fetchval("select id from candidates where org_id=$1 and id=$2 for update", user.org, candidate_id):
                raise HTTPException(404, "Candidate not found")
            if path:
                await storage.put(path, data, mime)
                uploaded = True
            await db.execute(
                "insert into resumes(id,org_id,candidate_id,filename,content,object_path) values($1,$2,$3,$4,$5,$6)",
                resume_id, user.org, candidate_id, filename, None if path else data, path,
            )
            await enqueue(db, user.org, "resume", {"resume": str(resume_id)}, f"resume:{resume_id}", candidate_id)
            await audit(db, user.org, user.user, "Resume uploaded", candidate_id)
    except HTTPException:
        raise
    except Exception as exc:
        if uploaded:
            await storage.delete([path])
        raise HTTPException(503, "Resume storage is unavailable") from exc
    return {"id": resume_id, "status": "queued"}


@router.get("/candidates/{candidate_id}/resume/{resume_id}")
async def download_resume(candidate_id: UUID, resume_id: UUID, request: Request, user: Recruiter = Depends(recruiter)):
    row = found(await db_for(request).fetchrow(
        "select * from resumes where org_id=$1 and candidate_id=$2 and id=$3", user.org, candidate_id, resume_id,
    ), "Resume")
    if row["object_path"]:
        return {"url": await Storage().sign(row["object_path"])}
    return Response(row["content"], media_type="application/octet-stream",
                    headers={"Content-Disposition": "attachment", "Cache-Control": "no-store"})


async def delete_candidate(db, org, candidate_id, actor):
    if not await db.fetchval("select id from candidates where org_id=$1 and id=$2 for update", org, candidate_id):
        return False
    if await db.fetchval(
        """select exists(select 1 from interview_sessions where org_id=$1 and candidate_id=$2
           and state in ('INITIATING','RINGING','CONNECTED','CALL_ENDED','SUBMISSION_UNKNOWN'))""", org, candidate_id,
    ):
        raise HTTPException(409, "An active or unreconciled call must be resolved before deletion")
    paths = await db.fetch("select object_path from resumes where org_id=$1 and candidate_id=$2 and object_path is not null",
                           org, candidate_id)
    await Storage().delete([row["object_path"] for row in paths])
    await db.execute("delete from candidates where org_id=$1 and id=$2", org, candidate_id)
    await audit(db, org, actor, "Candidate data deleted", candidate_id)
    return True


@router.delete("/candidates/{candidate_id}", status_code=204)
async def remove_candidate(candidate_id: UUID, request: Request, user: Recruiter = Depends(recruiter)):
    if user.role != "admin":
        raise HTTPException(403, "A workspace administrator must delete candidates")
    async with db_for(request).acquire() as db, db.transaction():
        if not await delete_candidate(db, user.org, candidate_id, user.user):
            raise HTTPException(404, "Candidate not found")
    return Response(status_code=204)


@router.post("/retention/run")
async def retention(request: Request, user: Recruiter = Depends(recruiter)):
    if user.role != "admin":
        raise HTTPException(403, "An administrator must run retention")
    pool = db_for(request)
    rows = await pool.fetch(
        """select id from candidates where org_id=$1 and created_at < now()-$2*interval '1 day'
           and not exists(select 1 from interview_sessions s where s.candidate_id=candidates.id
               and s.state in ('INITIATING','RINGING','CONNECTED','CALL_ENDED','SUBMISSION_UNKNOWN')) limit 100""",
        user.org, settings.retention_days,
    )
    removed = 0
    for row in rows:
        async with pool.acquire() as db, db.transaction():
            removed += await delete_candidate(db, user.org, row["id"], user.user)
    return {"removed": removed, "retention_days": settings.retention_days}
