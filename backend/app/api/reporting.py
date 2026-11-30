import csv
import io
from dataclasses import asdict
from decimal import Decimal, InvalidOperation
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.api.interviews import transcript_data
from app.api.recruitment import db_for, found
from app.core.auth import Recruiter, recruiter
from app.core.config import settings
from app.models.states import PROVIDER_ACTIVE
from app.providers.voice import provider
from app.repositories.db import audit
from app.schemas.inputs import Review
from app.services.calling import estimate

router = APIRouter(prefix="/api")
REPORTS = """select r.id,r.session_id,r.created_at,c.name,c.id as candidate_id,s.provider,s.state,s.campaign_id,
    cp.title,p.version,e.score,e.coverage,v.score as override,v.created_at as reviewed_at
    from candidate_reports r join interview_sessions s on s.id=r.session_id
    join candidates c on c.id=s.candidate_id join campaigns cp on cp.id=s.campaign_id
    join interview_plans p on p.id=s.plan_id join evaluations e on e.session_id=s.id
    left join lateral (select score,created_at from recruiter_reviews rr where rr.report_id=r.id
    order by created_at desc,id desc limit 1) v on true"""


@router.get("/reports")
async def reports(request: Request, user: Recruiter = Depends(recruiter)):
    return [dict(row) for row in await db_for(request).fetch(
        REPORTS + " where r.org_id=$1 order by r.created_at desc limit 250", user.org,
    )]


async def full_report(db, org, report_id):
    row = found(await db.fetchrow(REPORTS + " where r.org_id=$1 and r.id=$2", org, report_id), "Report")
    row["data"] = await db.fetchval("select data from candidate_reports where org_id=$1 and id=$2", org, report_id)
    row["assessment"] = await db.fetchval(
        "select assessment from evaluations where org_id=$1 and session_id=$2", org, row["session_id"],
    )
    row["transcript"] = await transcript_data(db, org, row["session_id"])
    row["reviews"] = [dict(item) for item in await db.fetch(
        """select r.id,r.note,r.score,r.created_at,p.name from recruiter_reviews r join profiles p on p.id=r.reviewer_id
           where r.org_id=$1 and r.report_id=$2 order by r.created_at desc,r.id desc""", org, report_id,
    )]
    return row


@router.get("/reports/{report_id}")
async def report(report_id: UUID, request: Request, user: Recruiter = Depends(recruiter)):
    return await full_report(db_for(request), user.org, report_id)


@router.get("/reports/{report_id}/csv")
async def report_csv(report_id: UUID, request: Request, user: Recruiter = Depends(recruiter)):
    row = await full_report(db_for(request), user.org, report_id)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["Candidate", "Campaign", "Provider", "Rubric version", "Criterion", "Score", "Evidence"])
    for criterion in row["assessment"]:
        values = [row["name"], row["title"], row["provider"], row["version"], criterion["label"], criterion["score"],
                  "\n".join(q["quote"] for q in criterion["evidence"])]
        writer.writerow(["'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v for v in values])
    return Response(buffer.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="scout-{report_id}.csv"'})


@router.post("/reports/{report_id}/review", status_code=201)
async def report_review(report_id: UUID, payload: Review, request: Request, user: Recruiter = Depends(recruiter)):
    async with db_for(request).acquire() as db, db.transaction():
        report = found(await db.fetchrow(REPORTS + " where r.org_id=$1 and r.id=$2", user.org, report_id), "Report")
        if payload.score is not None and report["score"] is None:
            raise HTTPException(409, "Reports with insufficient evidence cannot be given a ranking score")
        review = await db.fetchrow(
            """insert into recruiter_reviews(org_id,report_id,reviewer_id,note,score) values($1,$2,$3,$4,$5)
               returning id,created_at""", user.org, report_id, user.user, payload.note,
            Decimal(str(payload.score)) if payload.score is not None else None,
        )
        await audit(db, user.org, user.user, "Assessment reviewed" if payload.score is None else "Assessment score overridden", report_id)
    return dict(review)


@router.get("/campaigns/{campaign_id}/rankings")
async def rankings(campaign_id: UUID, request: Request, version: int | None = None,
                   mode: str = "simulated", user: Recruiter = Depends(recruiter)):
    if mode not in {"simulated", "bolna"}:
        raise HTTPException(422, "Invalid interview mode")
    db = db_for(request)
    found(await db.fetchrow("select id from campaigns where org_id=$1 and id=$2", user.org, campaign_id), "Campaign")
    versions = await db.fetch(
        """select distinct p.version from interview_plans p join interview_sessions s on s.plan_id=p.id
           where p.org_id=$1 and p.campaign_id=$2 and s.provider=$3 order by p.version desc""", user.org, campaign_id, mode,
    )
    version = version if version is not None else (versions[0]["version"] if versions else 1)
    rows = await db.fetch(
        """select c.id as candidate_id,c.name,s.id as session_id,s.state,s.created_at,r.id as report_id,
           e.score,e.coverage,e.assessment,v.score as override,v.created_at as reviewed_at
           from campaign_candidates cc join candidates c on c.id=cc.candidate_id
           left join interview_plans p on p.campaign_id=cc.campaign_id and p.version=$3
           left join interview_sessions s on s.plan_id=p.id and s.candidate_id=c.id and (s.provider=$4 or s.provider is null)
           left join evaluations e on e.session_id=s.id left join candidate_reports r on r.session_id=s.id
           left join lateral (select score,created_at from recruiter_reviews rr where rr.report_id=r.id
                order by created_at desc,id desc limit 1) v on true
           where cc.org_id=$1 and cc.campaign_id=$2
           order by case when $4='simulated' or v.created_at is not null then coalesce(v.score,e.score) end desc nulls last,c.name""",
        user.org, campaign_id, version, mode,
    )
    rank, output = 0, []
    for row in rows:
        entry = dict(row)
        if entry["score"] is not None and (mode == "simulated" or entry["reviewed_at"]):
            rank += 1
            entry["rank"] = rank
        else:
            entry["rank"] = None
        output.append(entry)
    return {"version": version, "versions": [v["version"] for v in versions], "mode": mode, "candidates": output}


@router.get("/calls")
async def calls(request: Request, user: Recruiter = Depends(recruiter)):
    return [dict(row) for row in await db_for(request).fetch(
        """select s.id,s.state,s.provider,s.approved_at,s.created_at,c.name,c.id as candidate_id,
           cp.title,a.provider_status,a.duration_seconds from interview_sessions s
           join candidates c on c.id=s.candidate_id join campaigns cp on cp.id=s.campaign_id
           left join lateral (select * from call_attempts t where t.session_id=s.id order by t.attempt desc limit 1) a on true where s.org_id=$1
           order by s.created_at desc limit 250""", user.org,
    )]


@router.get("/activity")
async def activity(request: Request, user: Recruiter = Depends(recruiter)):
    return [dict(row) for row in await db_for(request).fetch(
        """select a.id,a.action,a.created_at,p.name as actor from audit_logs a left join profiles p on p.id=a.actor_id
           where a.org_id=$1 order by a.created_at desc limit 60""", user.org,
    )]


@router.get("/dashboard/stats")
async def stats(request: Request, user: Recruiter = Depends(recruiter)):
    db = db_for(request)
    row = await db.fetchrow(
        """select (select count(*) from candidates where org_id=$1) as candidates,
          (select count(*) from campaigns where org_id=$1 and status='active') as active_campaigns,
          (select count(*) from interview_sessions where org_id=$1 and state in
            ('NOT_STARTED','QUEUED','INITIATING','RINGING','CONNECTED','CALL_ENDED','TRANSCRIPT_PROCESSING','EVALUATION_IN_PROGRESS'))
            as pending_interviews,
          (select count(*) from candidate_reports where org_id=$1) as completed_interviews,
          (select count(*) from interview_sessions where org_id=$1 and state in
            ('FAILED','BUSY','NO_ANSWER','CALLBACK_REQUESTED','SUBMISSION_UNKNOWN','INCOMPLETE','QUOTA_EXHAUSTED')) as attention,
          (select count(*) from candidate_reports r where org_id=$1 and not exists
            (select 1 from recruiter_reviews v where v.report_id=r.id)) as awaiting_review""", user.org,
    )
    trend = [dict(item) for item in await db.fetch(
        """select to_char(d.day,'YYYY-MM-DD') as day,count(r.id) as completed,
           count(r.id) filter(where s.provider='simulated') as simulated
           from generate_series(current_date-6,current_date,interval '1 day') d(day)
           left join candidate_reports r on r.org_id=$1 and r.created_at>=d.day and r.created_at<d.day+interval '1 day'
           left join interview_sessions s on s.id=r.session_id group by d.day order by d.day""", user.org,
    )]
    return {**dict(row), "trend": trend}


@router.get("/usage")
async def usage(request: Request, user: Recruiter = Depends(recruiter)):
    row = await db_for(request).fetchrow(
        """select coalesce(sum(reserved) filter(where actual is null),0) as reserved,
           sum(actual) as actual,count(*) as reservations
           from provider_usage where org_id=$1 and provider='bolna'""", user.org,
    )
    active = await db_for(request).fetchval(
        "select count(*) from interview_sessions where org_id=$1 and state=any($2::text[])",
        user.org, list(PROVIDER_ACTIVE),
    )
    return {**dict(row), "active": active, "max_concurrent": settings.max_concurrent_calls,
            "estimated_per_call": estimate() if settings.real_call_configured() else None,
            "configured_trial_cap": settings.bolna_trial_budget_usd if settings.real_call_configured() else None}


@router.get("/providers/status")
async def providers_status(user: Recruiter = Depends(recruiter)):
    ready = settings.real_call_configured() and not settings.local_demo
    available = "disabled"
    wallet = None
    if ready:
        try:
            data = await provider("bolna").get_usage()
            balance = Decimal(str(data.get("wallet")))
            if balance.is_finite() and balance >= 0:
                wallet = balance
                available = "available" if balance >= estimate() else "credits exhausted"
            else:
                available = "unavailable"
        except (httpx.HTTPError, InvalidOperation, TypeError, ValueError):
            available = "unavailable"
    return {"default": settings.voice_provider if available == "available" else "simulated",
            "real_calls_enabled": ready and available == "available",
            "bolna": available, "simulated": "available", "wallet": wallet,
            "capabilities": asdict(provider("bolna").capabilities)}
