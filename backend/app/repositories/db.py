import json

import asyncpg

from app.core.config import settings


async def configure(connection):
    await connection.set_type_codec("jsonb", schema="pg_catalog", encoder=json.dumps, decoder=json.loads)


async def connect():
    return await asyncpg.create_pool(
        settings.database_url.replace("postgresql+asyncpg://", "postgresql://", 1),
        min_size=1, max_size=3 if settings.hosted_worker else 6, init=configure, command_timeout=20, statement_cache_size=0,
    )


async def audit(db, org, actor, action, entity=None):
    await db.execute(
        "insert into audit_logs(org_id,actor_id,action,entity_id) values($1,$2,$3,$4)",
        org, actor, action, entity,
    )


async def enqueue(db, org, kind, payload, dedupe, candidate=None, delay=0):
    return await db.execute(
        """insert into background_jobs(org_id,kind,payload,dedupe,candidate_id,available_at)
           values($1,$2,$3,$4,$5,now()+$6*interval '1 second') on conflict(dedupe) do nothing""",
        org, kind, payload, dedupe, candidate, delay,
    )
