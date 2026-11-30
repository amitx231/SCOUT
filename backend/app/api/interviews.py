import hashlib
import hmac
from uuid import UUID, uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.recruitment import db_for, found
from app.core.auth import Recruiter, recruiter
from app.core.config import settings
from app.models.states import State, transition
from app.providers.voice import BolnaProvider
from app.repositories.db import audit, enqueue
from app.schemas.inputs import Batch, Generate, QuestionEdit, Start
from app.schemas.voice import RecoverExecution
from app.services.calling import eligible, load_session, queue_call
from app.services.planning import RUBRIC, core_plan, store_plan
from app.workers.runner import run_one

router = APIRouter(prefix="/api")


@router.post("/interviews/generate", status_code=202)
async def generate(payload: Generate, request: Request, user: Recruiter = Depends(recruiter)):
    org = user.org
    job = uuid4()
    ids = list(dict.fromkeys(payload.candidate_ids))
    async with db_for(request).acquire() as db, db.transaction():
        campaign = found(await db.fetchrow(
            "select * from campaigns where org_id=$1 and id=$2 for update", org, payload.campaign_id,
        ), "Campaign")
        if campaign["status"] == "completed":
            raise HTTPException(409, "The campaign is complete")
        matched = await db.fetchval(
            """select count(*) from campaign_candidates where org_id=$1 and campaign_id=$2
               and candidate_id=any($3::uuid[])""", org, payload.campaign_id, ids,
        )
        if matched != len(ids):
            raise HTTPException(404, "Assign each candidate to this campaign first")
        await db.execute(
            "insert into background_jobs(id,org_id,kind,payload,dedupe) values($1,$2,'plan',$3,$4)",
            job, org, {"campaign": str(payload.campaign_id), "candidates": [str(i) for i in ids], "actor": str(user.user)},
            f"plan:{job}",
        )
    return {"job_id": job, "status": "pending"}


@router.post("/jobs/advance")
async def advance_jobs(request: Request, user: Recruiter = Depends(recruiter)):
    if not settings.hosted_worker:
        return {"processed": False, "pending": False}
    pool = db_for(request)
    processed = await run_one(pool, user.org)
    pending = await pool.fetchval(
        "select exists(select 1 from background_jobs where org_id=$1 and state in ('pending','running'))", user.org,
    )
    return {"processed": processed, "pending": pending}


@router.get("/jobs/{job_id}")
async def job_status(job_id: UUID, request: Request, user: Recruiter = Depends(recruiter)):
    return found(await db_for(request).fetchrow(
        "select id,state,kind,result from background_jobs where org_id=$1 and id=$2", user.org, job_id,
    ), "Job")


@router.put("/campaigns/{campaign_id}/questions")
async def revise_questions(campaign_id: UUID, payload: QuestionEdit, request: Request, user: Recruiter = Depends(recruiter)):
    async with db_for(request).acquire() as db, db.transaction():
        campaign = found(await db.fetchrow(
            "select * from campaigns where org_id=$1 and id=$2 for update", user.org, campaign_id,
        ), "Campaign")
        if campaign["status"] == "completed":
            raise HTTPException(409, "The campaign is complete")
        last = await db.fetchrow(
            "select * from interview_plans where org_id=$1 and campaign_id=$2 order by version desc limit 1",
            user.org, campaign_id,
        )
        base = core_plan(campaign)
        mapping = ["technical", "practical", "problem", "technical", "role", "eligibility", "practical"]
        edited = [{**base[min(index, 5)], "id": f"q{index+1}", "prompt": prompt, "criterion": mapping[index]}
                  for index, prompt in enumerate(payload.prompts)]
        rubric = await db.fetchval(
            "select criteria from evaluation_rubrics where org_id=$1 and plan_id=$2", user.org, last["id"],
        ) if last else RUBRIC
        if payload.rubric:
            rubric = [
                {**criterion, "weight": item.weight, "anchors": item.anchors}
                for criterion in RUBRIC for item in payload.rubric if item.id == criterion["id"]
            ]
        row = await store_plan(db, user.org, campaign_id, edited, last["version"] + 1 if last else 1, rubric)
        await audit(db, user.org, user.user, "Interview plan version created", row["id"])
    return dict(row)


@router.get("/interviews/{interview_id}")
async def get_interview(interview_id: UUID, request: Request, user: Recruiter = Depends(recruiter)):
    row = found(await load_session(db_for(request), user.org, interview_id), "Interview")
    row.pop("phone", None)
    return row


@router.post("/interviews/{interview_id}/approve")
async def approve_interview(interview_id: UUID, request: Request, user: Recruiter = Depends(recruiter)):
    async with db_for(request).acquire() as db, db.transaction():
        row = found(await load_session(db, user.org, interview_id), "Interview")
        await db.fetchval("select id from campaigns where org_id=$1 and id=$2 for update", user.org, row["campaign_id"])
        row = found(await load_session(db, user.org, interview_id), "Interview")
        if row["state"] != State.NOT_STARTED or row["campaign_status"] not in {"approved", "active"}:
            raise HTTPException(409, "Approve or resume the campaign before approving this interview")
        await db.execute(
            "update interview_plans set approved_at=now(),approved_by=$3 where org_id=$1 and id=$2 and approved_at is null",
            user.org, row["plan_id"], user.user,
        )
        await db.execute(
            "update interview_sessions set approved_at=now(),approved_by=$3 where org_id=$1 and id=$2 and approved_at is null",
            user.org, interview_id, user.user,
        )
        await audit(db, user.org, user.user, "Interview approved", interview_id)
    return {"approved": True}


async def start_many(request, user, ids, payload):
    if len(ids) > settings.max_calls_per_batch or len(set(ids)) != len(ids):
        raise HTTPException(422, "Batch contains too many or duplicate interviews")
    real = payload.mode == "bolna"
    if real and user.demo:
        raise HTTPException(403, "Demo workspaces only support simulated interviews")
    if real and not payload.confirm_real_call:
        raise HTTPException(422, "Explicit real-call confirmation is required")
    async with db_for(request).acquire() as db, db.transaction():
        rows = [found(await load_session(db, user.org, sid), "Interview") for sid in sorted(ids)]
        for campaign in sorted({row["campaign_id"] for row in rows}):
            await db.fetchval("select id from campaigns where org_id=$1 and id=$2 for update", user.org, campaign)
        for row in rows:
            row = found(await load_session(db, user.org, row["id"]), "Interview")
            if row["state"] != State.NOT_STARTED:
                raise HTTPException(409, "Interview already queued or completed")
            if reason := await eligible(db, row, real):
                raise HTTPException(409, reason)
            if not await queue_call(db, user.org, user.user, row, payload.mode):
                raise HTTPException(409, "Interview already queued or completed")
    return {"queued": ids, "mode": payload.mode}


@router.post("/interviews/batch", status_code=202)
async def batch(payload: Batch, request: Request, user: Recruiter = Depends(recruiter)):
    return await start_many(request, user, payload.interview_ids, payload)


@router.post("/interviews/{interview_id}/start", status_code=202)
async def start(interview_id: UUID, payload: Start, request: Request, user: Recruiter = Depends(recruiter)):
    return await start_many(request, user, [interview_id], payload)


@router.post("/interviews/{interview_id}/cancel")
async def cancel(interview_id: UUID, request: Request, user: Recruiter = Depends(recruiter)):
    async with db_for(request).acquire() as db, db.transaction():
        row = found(await load_session(db, user.org, interview_id), "Interview")
        if row["state"] == State.QUEUED and await transition(db, user.org, interview_id, State.CANCELLED):
            await audit(db, user.org, user.user, "Queued interview cancelled", interview_id)
            return {"state": State.CANCELLED}
    if row["provider"] != "bolna" or not row["execution_id"] or row["provider_status"] not in {"queued", "scheduled"}:
        raise HTTPException(409, "Only pending calls can be cancelled")
    try:
        await BolnaProvider().cancel_pending(row["execution_id"])
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(409, "Bolna did not confirm cancellation. Check the current execution state.") from exc
    async with db_for(request).acquire() as db, db.transaction():
        await audit(db, user.org, user.user, "Provider cancellation requested", interview_id)
    return {"state": row["state"], "message": "Bolna will report the cancellation status"}



async def transcript_data(db, org, sid):
    transcript = await db.fetchrow(
        "select id,original from transcripts where org_id=$1 and session_id=$2", org, sid,
    )
    if not transcript:
        return None
    transcript = dict(transcript)
    transcript["segments"] = [dict(x) for x in await db.fetch(
        """select position,speaker,body,seconds,uncertain from transcript_segments
           where org_id=$1 and transcript_id=$2 order by position""", org, transcript["id"],
    )]
    transcript["answers"] = {r["question_id"]: r["segment_positions"] for r in await db.fetch(
        "select question_id,segment_positions from candidate_answers where org_id=$1 and session_id=$2", org, sid,
    )}
    return transcript


@router.get("/interviews/{interview_id}/transcript")
async def transcript(interview_id: UUID, request: Request, user: Recruiter = Depends(recruiter)):
    return found(await transcript_data(db_for(request), user.org, interview_id), "Transcript")


@router.post("/webhooks/bolna", status_code=202)
async def bolna_webhook(request: Request):
    token = request.query_params.get("token", "")
    if len(settings.bolna_webhook_secret) < 32 or not hmac.compare_digest(
        token.encode(), settings.bolna_webhook_secret.encode(),
    ):
        raise HTTPException(404, "Endpoint not found")
    try:
        payload = await request.json()
        execution, status = BolnaProvider().normalize_webhook_event(payload)
    except (AttributeError, TypeError, ValueError) as exc:
        raise HTTPException(422, "Malformed execution event") from exc
    digest = hashlib.sha256(f"{execution}:{status}".encode()).hexdigest()
    async with db_for(request).acquire() as db, db.transaction():
        attempt = await db.fetchrow(
            """select a.org_id,a.session_id,s.candidate_id from call_attempts a
               join interview_sessions s on s.id=a.session_id where a.execution_id=$1 and s.provider='bolna'""", execution,
        )
        org, sid = (attempt["org_id"], attempt["session_id"]) if attempt else (None, None)
        await db.execute(
            """insert into webhook_events(org_id,session_id,execution_id,provider_status,digest)
               values($1,$2,$3,$4,$5) on conflict(digest) do nothing""", org, sid, execution, status, digest,
        )
        if attempt:
            await enqueue(db, org, "webhook", {"session": str(sid), "execution": execution}, f"webhook:{digest}", attempt["candidate_id"])
    return {"accepted": True}


@router.post("/interviews/{interview_id}/reconcile")
async def reconcile_submission(
    interview_id: UUID, payload: RecoverExecution, request: Request, user: Recruiter = Depends(recruiter),
):
    if user.role != "admin":
        raise HTTPException(403, "An administrator must reconcile an uncertain submission")
    pool = db_for(request)
    row = found(await load_session(pool, user.org, interview_id), "Interview")
    if row["provider"] != "bolna" or row["state"] != State.SUBMISSION_UNKNOWN or not row["attempt_id"]:
        raise HTTPException(409, "This interview has no uncertain Bolna attempt")
    execution = str(payload.execution_id)
    if row["execution_id"] and execution != row["execution_id"]:
        raise HTTPException(409, "An execution is already associated with this interview")
    try:
        result = await BolnaProvider().get_call_result(execution, row)
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
        raise HTTPException(409, "The execution could not be verified in Bolna") from exc
    existing = row["execution_id"] == execution
    if not existing and (result.context_session != str(interview_id) or result.recipient != row["phone"]):
        raise HTTPException(409, "Bolna did not return matching session context and recipient")
    async with pool.acquire() as db, db.transaction():
        locked = await db.fetchval(
            "select state from interview_sessions where org_id=$1 and id=$2 for update", user.org, interview_id,
        )
        if locked != State.SUBMISSION_UNKNOWN:
            raise HTTPException(409, "The interview state changed during reconciliation")
        await db.execute(
            "update call_attempts set execution_id=$3 where org_id=$1 and id=$2",
            user.org, row["attempt_id"], execution,
        )
        await db.execute(
            """update background_jobs set state='pending',attempts=0,available_at=now(),lease_token=null,lease_until=null
               where org_id=$1 and dedupe=$2 and state in ('dead','done')""", user.org, f"poll:{execution}",
        )
        await enqueue(db, user.org, "poll", {"session": str(interview_id), "execution": execution},
                      f"poll:{execution}", row["candidate_id"])
        await audit(db, user.org, user.user, "Bolna execution reconciliation requested", interview_id)
    return {"submitted": True}
