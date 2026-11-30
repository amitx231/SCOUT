import asyncio
import contextlib
import json
import logging
import sys
from datetime import UTC, datetime, timedelta
from os import environ
from pathlib import Path
from uuid import UUID, uuid4

import httpx

from app.agents.evaluator import evaluate
from app.core.config import settings
from app.core.logging import configure_logging
from app.models.states import PROVIDER_ACTIVE, TERMINAL, State, transition
from app.providers.storage import Storage
from app.providers.voice import provider
from app.repositories.db import audit, connect, enqueue
from app.services.calling import calling_hours, eligible, load_session, reserve
from app.services.candidates import consent_valid, latest_consent
from app.services.evaluation import (
    consent_boundary,
    match_answers,
    normalize_transcript,
    validated_assessment,
)
from app.services.planning import generate_sessions

logger = logging.getLogger("scout.worker")
LEASE = 120


class Pending(Exception):
    def __init__(self, delay=20):
        self.delay = delay


async def claim(pool, org=None):
    return await pool.fetchrow(
        """with job as (
             select id from background_jobs where ($2::uuid is null or org_id=$2) and
               ((state='pending' and available_at<=now()) or (state='running' and lease_until<=now()))
             order by available_at,created_at for update skip locked limit 1
           )
           update background_jobs j set state='running', attempts=attempts+1,
             lease_until=now()+$1*interval '1 second',lease_token=gen_random_uuid()
           from job where j.id=job.id returning j.*""", LEASE, org,
    )


async def process_resume(pool, job):
    resume = UUID(job["payload"]["resume"])
    row = await pool.fetchrow("select * from resumes where org_id=$1 and id=$2", job["org_id"], resume)
    if not row:
        return
    content = row["content"] if row["object_path"] is None else await Storage().get(row["object_path"])
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "app.workers.extract", row["filename"],
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        env={"PATH": environ.get("PATH", ""), "PYTHONPATH": str(Path(__file__).resolve().parents[2])},
    )
    try:
        async with asyncio.timeout(70):
            output, _ = await process.communicate(content)
    except (TimeoutError, asyncio.CancelledError):
        with contextlib.suppress(ProcessLookupError):
            process.kill()
        await process.wait()
        raise
    if process.returncode:
        raise ValueError("Resume extraction failed")
    claims = json.loads(output)
    async with pool.acquire() as db, db.transaction():
        await db.execute(
            """insert into resume_extractions(org_id,resume_id,claims) values($1,$2,$3)
               on conflict(resume_id) do nothing""", row["org_id"], resume, claims,
        )
        await db.execute("update resumes set status='ready' where org_id=$1 and id=$2", row["org_id"], resume)


async def prepare_interviews(pool, job):
    org = job["org_id"]
    campaign_id = UUID(job["payload"]["campaign"])
    candidate_ids = [UUID(value) for value in job["payload"]["candidates"]]
    actor = UUID(job["payload"]["actor"])
    async with pool.acquire() as db, db.transaction():
        if await db.fetchval("select result from background_jobs where id=$1", job["id"]) is not None:
            return
        campaign = await db.fetchrow("select * from campaigns where org_id=$1 and id=$2 for update", org, campaign_id)
        if not campaign or campaign["status"] == "completed" or not await db.fetchval(
            "select exists(select 1 from organization_members where org_id=$1 and user_id=$2)", org, actor,
        ):
            raise ValueError("Campaign or permission no longer available")
        assigned = await db.fetch(
            """select candidate_id from campaign_candidates where org_id=$1 and campaign_id=$2
               and candidate_id=any($3::uuid[])""", org, campaign_id, candidate_ids,
        )
        if await db.fetchval(
            "select exists(select 1 from resumes where org_id=$1 and candidate_id=any($2::uuid[]) and status='queued')",
            org, candidate_ids,
        ):
            raise Pending(5)
        sessions = await generate_sessions(db, campaign, [row["candidate_id"] for row in assigned])
        await db.execute(
            "update background_jobs set result=$2 where id=$1", job["id"], {"interviews": [str(row["id"]) for row in sessions]},
        )
        await audit(db, org, actor, "Interview plans generated", campaign_id)


async def launch(pool, job):
    org = job["org_id"]
    sid = UUID(job["payload"]["session"])
    row = await load_session(pool, org, sid)
    if not row:
        return
    voice = provider(row["provider"])
    real = voice.capabilities.telephone
    attempt = job["payload"].get("attempt", 1)
    actor = UUID(job["payload"]["actor"])
    if row["state"] == State.INITIATING and row["attempt"] == attempt:
        if not row["execution_id"]:
            async with pool.acquire() as db, db.transaction():
                await transition(db, org, sid, State.SUBMISSION_UNKNOWN)
        return
    if row["state"] != State.QUEUED or (row["attempt"] or 0) >= attempt:
        return
    if real and not calling_hours():
        raise Pending(120)
    account = None
    if real and settings.real_call_configured():
        if await voice.verify_agent():
            account = await voice.get_usage()
    attempt_id = uuid4()
    async with pool.acquire() as db, db.transaction():
        await db.execute("select pg_advisory_xact_lock(391018223)")
        await db.fetchval("select id from candidates where org_id=$1 and id=$2 for update", org, row["candidate_id"])
        await db.fetchval("select id from campaigns where org_id=$1 and id=$2 for update", org, row["campaign_id"])
        row = await load_session(db, org, sid)
        if not row or row["state"] != State.QUEUED:
            return
        if row["campaign_status"] == "paused":
            raise Pending(60)
        if await eligible(db, row, real) or not await db.fetchval(
            "select exists(select 1 from organization_members where org_id=$1 and user_id=$2)", org, actor,
        ):
            await transition(db, org, sid, State.FAILED)
            return
        if real and account is None:
            await transition(db, org, sid, State.FAILED)
            await audit(db, org, None, "Bolna agent duration could not be verified", sid)
            return
        if not real and await db.fetchval(
            "select count(*) from interview_sessions where provider='simulated' and state=any($1::text[]) and org_id=$2",
            list(PROVIDER_ACTIVE - {State.SUBMISSION_UNKNOWN}), org,
        ):
            raise Pending(2)
        if real:
            await db.execute(
                "insert into call_attempts(id,org_id,session_id,attempt,requested_by) values($1,$2,$3,$4,$5)",
                attempt_id, org, sid, attempt, actor,
            )
            decision = await reserve(db, row, account, attempt_id)
            if decision == "wait":
                raise Pending(30)
            if decision == "blocked":
                await transition(db, org, sid, State.QUOTA_EXHAUSTED)
                return
        else:
            await db.execute(
                "insert into call_attempts(id,org_id,session_id,attempt,requested_by) values($1,$2,$3,$4,$5)",
                attempt_id, org, sid, attempt, actor,
            )
        if not await transition(db, org, sid, State.INITIATING):
            raise Pending(2)
    try:
        execution = await voice.initiate_call(row)
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        known_rejection = isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code in {400, 401, 403, 404, 422, 429}
        async with pool.acquire() as db, db.transaction():
            await transition(db, org, sid, State.SUBMISSION_UNKNOWN if real and not known_rejection else State.FAILED)
            if known_rejection:
                await db.execute("update provider_usage set actual=0 where attempt_id=$1", attempt_id)
        return
    async with pool.acquire() as db, db.transaction():
        await db.execute(
            "update call_attempts set execution_id=$3,provider_status=$4 where org_id=$1 and id=$2",
            org, attempt_id, execution, "queued" if real else "simulated-queued",
        )
        mapped = await db.execute(
            "update webhook_events set org_id=$2,session_id=$3 where execution_id=$1 and session_id is null",
            execution, org, sid,
        )
        delay = (15 if mapped == "UPDATE 0" else 0) if real else 2
        await enqueue(db, org, "poll", {"session": str(sid), "execution": execution}, f"poll:{execution}",
                      row["candidate_id"], delay)


async def reconcile(pool, job):
    org = job["org_id"]
    sid = UUID(job["payload"]["session"])
    row = await load_session(pool, org, sid)
    if not row or row["state"] in TERMINAL or row["state"] in {State.TRANSCRIPT_PROCESSING, State.EVALUATION_IN_PROGRESS}:
        return
    if not row["execution_id"] or row["execution_id"] != job["payload"].get("execution"):
        return
    if row["state"] == State.QUEUED:
        return
    voice = provider(row["provider"])
    result = await voice.get_call_result(row["execution_id"], row)
    if voice.capabilities.telephone and result.recipient and result.recipient != row["phone"]:
        raise ValueError("Provider recipient mismatch")
    normalized = normalize_transcript(result.transcript)
    permission, boundary = consent_boundary(normalized)
    if result.state in PROVIDER_ACTIVE or result.state is None:
        if row["attempt_started"] < datetime.now(UTC) - timedelta(minutes=30):
            async with pool.acquire() as db, db.transaction():
                await transition(db, org, sid, State.SUBMISSION_UNKNOWN)
            return
    async with pool.acquire() as db, db.transaction():
        await db.fetchval("select id from candidates where org_id=$1 and id=$2 for update", org, row["candidate_id"])
        if not await db.fetchval(
            "select id from interview_sessions where org_id=$1 and id=$2 for update", org, sid,
        ):
            return
        latest = await load_session(db, org, sid)
        if latest["execution_id"] != row["execution_id"] or latest["state"] in TERMINAL | {State.QUEUED}:
            return
        if result.actual is not None:
            await db.execute("update provider_usage set actual=$2 where attempt_id=$1", row["attempt_id"], result.actual)
        if result.state == State.TRANSCRIPT_PROCESSING:
            consent = await latest_consent(db, org, row["candidate_id"])
            state = {
                "withdrawn": State.CONSENT_WITHDRAWN, "denied": State.CONSENT_DENIED,
                "missing": State.INCOMPLETE, "granted": State.TRANSCRIPT_PROCESSING,
            }[permission]
            if not consent_valid(consent, row["phone"], voice.capabilities.telephone):
                state = State.CONSENT_WITHDRAWN
            if result.recording_detected:
                state = State.INCOMPLETE
                await audit(db, org, None, "Unexpected provider recording: investigate retention", sid)
            if not await transition(db, org, sid, state):
                return
            if state == State.TRANSCRIPT_PROCESSING:
                segments = [s for s in normalized if s["position"] > boundary]
                original = "\n".join(f'{s["speaker"]}: {s["body"]}' for s in segments)
                tid = await db.fetchval(
                    "insert into transcripts(org_id,session_id,original) values($1,$2,$3) returning id", org, sid, original,
                )
                await db.executemany(
                    """insert into transcript_segments(org_id,transcript_id,position,speaker,body,seconds,uncertain)
                       values($1,$2,$3,$4,$5,$6,$7)""",
                    [(org, tid, s["position"], s["speaker"], s["body"], s["seconds"], s["uncertain"]) for s in segments],
                )
                await enqueue(db, org, "evaluate", {"session": str(sid)}, f"evaluate:{sid}", row["candidate_id"])
        elif result.state and not await transition(db, org, sid, result.state) and latest["state"] != result.state:
            return
        await db.execute(
            """update call_attempts set provider_status=$3,duration_seconds=coalesce($4,duration_seconds)
               where org_id=$1 and id=$2""", org, row["attempt_id"], result.provider_status, result.duration,
        )
        if (row["provider"] == "bolna" and settings.auto_retry_calls and row["attempt"] == 1
                and row["requested_by"] and result.state in {State.BUSY, State.NO_ANSWER}
                and result.provider_status in {"busy", "no-answer"}
                and await transition(db, org, sid, State.QUEUED)):
            await enqueue(db, org, "call", {"session": str(sid), "actor": str(row["requested_by"]), "attempt": 2},
                          f"call:{sid}:2", row["candidate_id"], 600)
            await audit(db, org, None, "One authorized retry scheduled", sid)
    if (result.state in PROVIDER_ACTIVE or result.state is None) and job["kind"] == "poll":
        raise Pending(25)


async def assess(pool, job):
    org = job["org_id"]
    sid = UUID(job["payload"]["session"])
    row = await load_session(pool, org, sid)
    if not row or row["state"] not in {State.TRANSCRIPT_PROCESSING, State.EVALUATION_IN_PROGRESS}:
        return
    plan, rubric = row["snapshot"]["plan"], row["snapshot"]["rubric"]
    async with pool.acquire() as db, db.transaction():
        await transition(db, org, sid, State.EVALUATION_IN_PROGRESS)
    tid = await pool.fetchval("select id from transcripts where org_id=$1 and session_id=$2", org, sid)
    segments = [dict(s) for s in await pool.fetch(
        """select position,speaker,body,seconds,uncertain from transcript_segments
           where org_id=$1 and transcript_id=$2 order by position""", org, tid,
    )]
    answers = match_answers(segments, plan["core"] + plan["personal"])
    proposal = await evaluate(row["provider"], plan["core"], rubric, answers, pool)
    rows, score, coverage = validated_assessment(proposal, rubric, plan["core"], answers)
    async with pool.acquire() as db, db.transaction():
        await db.fetchval("select id from candidates where org_id=$1 and id=$2 for update", org, row["candidate_id"])
        if await db.fetchval("select state from interview_sessions where org_id=$1 and id=$2 for update", org, sid) != State.EVALUATION_IN_PROGRESS:
            return
        eid = await db.fetchval(
            """insert into evaluations(org_id,session_id,assessment,score,coverage) values($1,$2,$3,$4,$5)
               on conflict(session_id) do update set session_id=excluded.session_id returning id""", org, sid, rows, score, coverage,
        )
        for question, lines in answers.items():
            await db.execute(
                """insert into candidate_answers(org_id,session_id,question_id,segment_positions)
                   values($1,$2,$3,$4) on conflict do nothing""", org, sid, question, [line["position"] for line in lines],
            )
        for criterion in rows:
            await db.executemany(
                """insert into evaluation_evidence(org_id,evaluation_id,criterion,transcript_id,position,quote)
                   values($1,$2,$3,$4,$5,$6) on conflict do nothing""",
                [(org, eid, criterion["id"], tid, q["position"], q["quote"]) for q in criterion["evidence"]],
            )
        report = {
            "candidate": {"name": row["name"], "experience_claim": row["experience"], "role": row["role"]},
            "plan": plan, "resume": row["snapshot"]["resume"], "duration_seconds": row["duration_seconds"],
            "provider": row["provider"], "rubric_version": row["version"], "transcript_id": str(tid),
            "eligibility": [s["body"] for s in answers.get("q6", []) if not s["uncertain"]],
            "unanswered": [q["id"] for q in plan["core"] + plan["personal"] if q["id"] not in answers],
            "follow_up": [c["label"] for c in rows if c["score"] is None or c["score"] < 75],
            "human_review_required": True,
        }
        await db.execute(
            "insert into candidate_reports(org_id,session_id,data) values($1,$2,$3) on conflict(session_id) do nothing",
            org, sid, report,
        )
        await transition(db, org, sid, State.REPORT_READY)
        await audit(db, org, None, "Interview report generated", sid)


HANDLERS = {"resume": process_resume, "plan": prepare_interviews, "call": launch, "poll": reconcile, "webhook": reconcile, "evaluate": assess}


async def finish(pool, job, target, delay=0, error=None, reset=False):
    await pool.execute(
        """update background_jobs set state=$3,error=$4,available_at=now()+$5*interval '1 second',
           lease_until=null,lease_token=null,attempts=case when $6 then greatest(attempts-1,0) else attempts end
           where id=$1 and lease_token=$2""", job["id"], job["lease_token"], target, error, delay, reset,
    )


async def run_one(pool, org=None):
    job = await claim(pool, org)
    if not job:
        return False
    try:
        async with asyncio.timeout(90):
            await HANDLERS[job["kind"]](pool, job)
        await finish(pool, job, "done")
    except Pending as exc:
        await finish(pool, job, "pending", exc.delay, reset=True)
    except Exception as exc:
        logger.warning("job processing failed", extra={"job_id": str(job["id"]), "kind": job["kind"],
                                                       "error_type": type(exc).__name__})
        dead = job["attempts"] >= job["max_attempts"]
        await finish(pool, job, "dead" if dead else "pending", min(300, 2**job["attempts"]), type(exc).__name__)
        if dead and job["kind"] in {"call", "poll"}:
            async with pool.acquire() as db, db.transaction():
                sid = UUID(job["payload"]["session"])
                row = await load_session(db, job["org_id"], sid)
                if row:
                    target = State.FAILED if row["state"] == State.QUEUED else State.SUBMISSION_UNKNOWN
                    await transition(db, job["org_id"], sid, target)
        if dead and job["kind"] == "evaluate":
            async with pool.acquire() as db, db.transaction():
                await transition(db, job["org_id"], UUID(job["payload"]["session"]), State.INCOMPLETE)
        if dead and job["kind"] == "resume":
            await pool.execute("update resumes set status='failed' where org_id=$1 and id=$2",
                               job["org_id"], UUID(job["payload"]["resume"]))
    return True


async def main():
    pool = await connect()
    try:
        cleanup = datetime.now(UTC)
        while True:
            now = datetime.now(UTC)
            if now >= cleanup:
                await pool.execute("delete from scout_rate_limits where minute < now()-interval '2 days'")
                await pool.execute("delete from webhook_events where session_id is null and created_at < now()-interval '1 day'")
                cleanup = now + timedelta(hours=1)
            if not await run_one(pool):
                await asyncio.sleep(0.7)
    finally:
        await pool.close()


if __name__ == "__main__":
    configure_logging()
    asyncio.run(main())
