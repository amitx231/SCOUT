"""Apply tracked Scout schema migrations with the direct PostgreSQL connection."""

import asyncio
import hashlib
from pathlib import Path

import asyncpg
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]


async def migrate():
    config = dotenv_values(ROOT / ".env")
    db = await asyncpg.connect(config["DATABASE_URL_UNPOOLED"], timeout=15)
    try:
        await db.execute(
            """create table if not exists scout_schema_migrations(
               name text primary key, digest text not null, applied_at timestamptz default now())""",
        )
        await db.execute("select pg_advisory_lock(391018226)")
        for migration in sorted((ROOT / "supabase/migrations").glob("*.sql")):
            source = migration.read_text()
            digest = hashlib.sha256(source.encode()).hexdigest()
            old = await db.fetchval("select digest from scout_schema_migrations where name=$1", migration.name)
            if old:
                if old != digest:
                    raise RuntimeError(f"Applied migration was edited: {migration.name}")
                continue
            # Keep the schema and its migration record in one transaction.
            sql = source.strip()
            if sql.startswith("begin;") and sql.endswith("commit;"):
                sql = sql.removeprefix("begin;").removesuffix("commit;")
            async with db.transaction():
                await db.execute(sql)
                await db.execute("insert into scout_schema_migrations(name,digest) values($1,$2)", migration.name, digest)
            print(f"Applied {migration.name}")
        print("Scout database schema is current.")
    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(migrate())
