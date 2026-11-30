from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from math import ceil
from zoneinfo import ZoneInfo

from app.core.config import settings
from app.models.states import PROVIDER_ACTIVE, State, transition
from app.repositories.db import audit, enqueue
from app.services.candidates import INDIAN_MOBILE, consent_valid, latest_consent


def estimate():
    return (settings.bolna_fixed_cost_usd + settings.bolna_max_cost_per_increment_usd
            * ceil(settings.bolna_verified_duration_seconds / settings.bolna_billing_increment_seconds))


def budget_allows(wallet, held, limit, amount):
    try:
        balance = Decimal(str(wallet))
        return balance.is_finite() and amount > 0 and held + amount <= min(balance, limit)
    except (InvalidOperation, TypeError, ValueError):
        return False


def allowed_phone(phone):
    numbers = {n.strip() for n in settings.bolna_verified_numbers.split(",") if n.strip()}
    return bool(phone and INDIAN_MOBILE.fullmatch(phone) and phone in numbers)


def calling_hours(now=None):
    local = (now or datetime.now(UTC)).astimezone(ZoneInfo("Asia/Kolkata"))
    return 9 <= local.hour < 19


async def load_session(db, org, session):
    return await db.fetchrow(
        """select s.*,c.name,c.phone,c.language,c.synthetic,c.experience,c.role,
             c.created_at as candidate_created,cp.title,cp.company,cp.status as campaign_status,
             cp.settings,p.version,p.approved_at as plan_approved,
             a.execution_id,a.duration_seconds,a.provider_status,a.attempt,a.id as attempt_id,a.requested_by,a.created_at as attempt_started
           from interview_sessions s
           join candidates c on (c.org_id,c.id)=(s.org_id,s.candidate_id)
           join campaigns cp on (cp.org_id,cp.id)=(s.org_id,s.campaign_id)
           join interview_plans p on p.id=s.plan_id
           left join lateral (select * from call_attempts t where t.session_id=s.id order by t.attempt desc limit 1) a on true
           where s.org_id=$1 and s.id=$2""", org, session,
    )


async def eligible(db, row, real):
    if not row["approved_at"] or not row["plan_approved"] or row["campaign_status"] not in {"approved", "active"}:
        return "Approve the campaign and interview before calling"
    if not row["synthetic"]:
        return "This MVP supports fictional candidate profiles only"
    consent = await latest_consent(db, row["org_id"], row["candidate_id"])
    if not consent_valid(consent, row["phone"], real):
        return "Record contact permission for this candidate and number"
    if real:
        if not settings.real_call_configured() or settings.local_demo:
            return "Bolna trial calling is disabled in this workspace configuration"
        if not allowed_phone(row["phone"]):
            return "Use an allowlisted verified Indian trial number"
        if await db.fetchval(
            """select exists(select 1 from interview_sessions s join candidates c on c.id=s.candidate_id
               where c.phone=$1 and s.provider='bolna' and s.id<>$2 and s.state=any($3::text[]))""",
            row["phone"], row["id"], list(PROVIDER_ACTIVE),
        ):
            return "An active or unreconciled call exists for this number"
        if not calling_hours():
            return "Calling hours are 09:00–19:00 Asia/Kolkata"
        if row["snapshot"]["plan"]["minutes"] * 60 < settings.bolna_verified_duration_seconds:
            return "Bolna's verified duration cap exceeds this interview plan"
    return None


async def queue_call(db, org, actor, row, mode):
    if not await transition(db, org, row["id"], State.QUEUED):
        return False
    await db.execute("update interview_sessions set provider=$3 where org_id=$1 and id=$2", org, row["id"], mode)
    await db.execute(
        "update campaigns set status='active' where org_id=$1 and id=$2 and status='approved'", org, row["campaign_id"],
    )
    await enqueue(db, org, "call", {"session": str(row["id"]), "actor": str(actor)}, f'call:{row["id"]}', row["candidate_id"])
    await audit(db, org, actor, f"{mode} call queued", row["id"])
    return True


async def reserve(db, row, account, attempt_id):
    cap = account.get("concurrency") or {}
    remote_max, remote_current = cap.get("max"), cap.get("current")
    if not isinstance(remote_max, int) or not isinstance(remote_current, int) or remote_max < 1 or remote_current < 0:
        return "blocked"
    active = await db.fetchval(
        "select count(*) from interview_sessions where provider='bolna' and state=any($1::text[])", list(PROVIDER_ACTIVE),
    )
    if max(remote_current, active) >= min(settings.max_concurrent_calls, remote_max):
        return "wait"
    if await db.fetchval("select exists(select 1 from provider_usage where provider='bolna' and actual > reserved)"):
        return "blocked"
    budget = await db.fetchrow(
        """select coalesce(sum(reserved) filter(where actual is null),0) as held,
                  coalesce(sum(actual),0) as spent from provider_usage where provider='bolna'""",
    )
    amount = estimate()
    if not budget_allows(account.get("wallet"), budget["held"], settings.bolna_trial_budget_usd - budget["spent"], amount):
        return "blocked"
    await db.execute(
        """insert into provider_usage(org_id,session_id,attempt_id,provider,reserved,currency)
           values($1,$2,$3,'bolna',$4,'USD')""", row["org_id"], row["id"], attempt_id, amount,
    )
    return "reserved"
