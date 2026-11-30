from uuid import uuid4

from fastapi import HTTPException

from app.services.calling import load_session, queue_call
from app.services.planning import generate_sessions

EXPIRES_SECONDS = 7200
SYNTHETIC_CANDIDATES = [
    ("Priya Sharma", "5 years", "English"),
    ("Arjun Mehta", "4 years", "Hinglish"),
    ("Neha Patel", "3 years", "Hindi"),
    ("Vikram Rao", "6 years", "English"),
    ("Ananya Gupta", "2 years", "English"),
]


async def create_demo_workspace(db):
    await db.execute("select pg_advisory_xact_lock(391018225)")
    expired = await db.fetch("select org_id,user_id from scout_demo_workspaces where expires_at <= now()")
    if expired:
        await db.execute("delete from organizations where id=any($1::uuid[])", [row["org_id"] for row in expired])
        await db.execute("delete from profiles where id=any($1::uuid[])", [row["user_id"] for row in expired])
    if await db.fetchval("select count(*) from scout_demo_workspaces") >= 100:
        raise HTTPException(429, "Demo capacity is full. Try again later.")
    actor = uuid4()
    await db.execute("insert into profiles(id,name) values($1,'Alex Morgan')", actor)
    org = await db.fetchval("insert into organizations(name) values('Scout Demo') returning id")
    await db.execute("insert into organization_members(org_id,user_id,role) values($1,$2,'recruiter')", org, actor)
    await db.execute(
        "insert into scout_demo_workspaces(org_id,user_id,expires_at) values($1,$2,now()+$3*interval '1 second')",
        org, actor, EXPIRES_SECONDS,
    )
    campaign = await db.fetchrow(
        """insert into campaigns(org_id,title,company,description,settings,status)
           values($1,'Backend Developer','Talent Studio','Build reliable APIs with Python, FastAPI and PostgreSQL.',
                  $2,'approved') returning *""",
        org, {"required_skills": ["Python", "FastAPI", "PostgreSQL"], "language": "English", "duration": 5},
    )
    candidates = []
    for name, experience, language in SYNTHETIC_CANDIDATES:
        candidate = await db.fetchval(
            """insert into candidates(org_id,name,role,experience,language,synthetic)
               values($1,$2,'Backend Developer',$3,$4,true) returning id""", org, name, experience, language,
        )
        candidates.append(candidate)
        await db.execute("insert into campaign_candidates(org_id,campaign_id,candidate_id) values($1,$2,$3)",
                         org, campaign["id"], candidate)
        await db.execute(
            """insert into consent_records(org_id,candidate_id,actor_id,contact_allowed,source)
               values($1,$2,$3,true,'Fictional simulation consent')""", org, candidate, actor,
        )
    sessions = await generate_sessions(db, campaign, candidates)
    await db.execute("update interview_plans set approved_at=now(),approved_by=$2 where org_id=$1", org, actor)
    await db.execute("update interview_sessions set approved_at=now(),approved_by=$2 where org_id=$1", org, actor)
    await queue_call(db, org, actor, await load_session(db, org, sessions[0]["id"]), "simulated")
    return actor
