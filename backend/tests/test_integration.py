import asyncio
import os
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

import asyncpg
import pytest
from docx import Document
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.repositories.db import connect
from app.workers.runner import claim, finish, run_one

ROOT = Path(__file__).resolve().parents[2]
DB = os.getenv("SCOUT_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB, reason="SCOUT_TEST_DATABASE_URL points to a fresh dedicated database")
BASE = "/api"
HEADERS = {"x-scout-request": "1"}
ORG = "10000000-0000-4000-8000-000000000001"
CAMPAIGN = "10000000-0000-4000-8000-000000000003"


@pytest.fixture(scope="module", autouse=True)
def migrate():
    if not DB:
        return

    async def apply():
        db = await asyncpg.connect(DB)
        try:
            for path in sorted((ROOT / "supabase" / "migrations").glob("*.sql")):
                await db.execute(path.read_text())
            await db.execute((ROOT / "supabase" / "seed.sql").read_text())
        finally:
            await db.close()

    asyncio.run(apply())


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, "database_url", DB)
    monkeypatch.setattr(settings, "local_demo", True)
    monkeypatch.setattr(settings, "secure_cookies", False)
    monkeypatch.setattr(settings, "session_secret", "integration-test-key-integration-test-key")
    monkeypatch.setattr(settings, "enable_real_calls", False)
    monkeypatch.setattr(settings, "voice_provider", "simulated")
    with TestClient(app, headers=HEADERS) as http:
        yield http


def check(response, expected):
    assert response.status_code == expected, response.text
    return response.json() if response.content else None


def login(client):
    return check(client.post(BASE + "/auth/login", json={"email": settings.demo_email,
                 "password": settings.demo_password}), 200)


async def drain():
    pool = await connect()
    try:
        for _ in range(25):
            await pool.execute("update background_jobs set available_at=now() where state='pending'")
            if not await run_one(pool):
                break
    finally:
        await pool.close()


def test_full_pipeline(client):
    check(client.get(BASE + "/candidates"), 401)
    check(client.post(BASE + "/auth/login", json={"email": "bad@test.invalid", "password": "bad-password"}), 401)
    login(client)
    check(client.get(BASE + "/me"), 200)
    count = check(client.get(BASE + "/dashboard/stats"), 200)["candidates"]
    csv = b"name,email,role,experience,language,contact_permission\nQA Fiction,qa@example.invalid,Backend Developer,3 years,English,yes"
    path = BASE + "/candidates/import?fictional=true"
    rows = check(client.post(path, files={"file": ("candidates.csv", csv, "text/csv")}), 200)
    candidate, = rows["created"]
    assert check(client.post(path, files={"file": ("candidates.csv", csv, "text/csv")}), 200)["duplicates"] == 1
    assert check(client.get(BASE + "/calls"), 200) == []
    assert check(client.get(BASE + "/dashboard/stats"), 200)["candidates"] == count + 1

    new = check(client.post(BASE + "/workspaces", json={"name": "Other tenant", "display_name": "Recruiter"}), 201)
    other = {"x-scout-workspace": new["id"]}
    assert check(client.get(BASE + "/candidates", headers=other), 200) == []
    check(client.get(f"{BASE}/candidates/{candidate}", headers=other), 404)
    check(client.get(BASE + "/candidates", headers={"x-scout-workspace": str(uuid4())}), 403)

    check(client.post(f"{BASE}/candidates/{candidate}/assign", json={"campaign_id": CAMPAIGN}), 200)
    doc = Document()
    doc.add_paragraph("Built a FastAPI and PostgreSQL API using Python.")
    file = BytesIO()
    doc.save(file)
    check(client.post(f"{BASE}/candidates/{candidate}/resume", files={"file": ("fiction.docx", file.getvalue())}), 202)
    asyncio.run(drain())
    profile = check(client.get(f"{BASE}/candidates/{candidate}"), 200)
    assert "FastAPI" in profile["resumes"][0]["claims"]["skills"]
    job = check(client.post(BASE + "/interviews/generate", json={"campaign_id": CAMPAIGN, "candidate_ids": [candidate]}), 202)
    asyncio.run(drain())
    sid = check(client.get(f"{BASE}/jobs/{job['job_id']}"), 200)["result"]["interviews"][0]
    check(client.post(f"{BASE}/interviews/{sid}/start", json={}), 409)
    check(client.post(f"{BASE}/interviews/{sid}/approve", json={}), 409)
    check(client.post(f"{BASE}/campaigns/{CAMPAIGN}/approve", json={}), 200)
    check(client.post(f"{BASE}/interviews/{sid}/approve", json={}), 200)
    check(client.post(f"{BASE}/interviews/{sid}/start", json={"mode": "bolna", "confirm_real_call": True}), 409)
    check(client.post(f"{BASE}/interviews/{sid}/start", json={"mode": "simulated"}), 202)
    check(client.post(f"{BASE}/interviews/{sid}/start", json={"mode": "simulated"}), 409)
    asyncio.run(drain())
    call = check(client.get(f"{BASE}/interviews/{sid}"), 200)
    assert call["state"] == "REPORT_READY", call
    summary = check(client.get(BASE + "/reports"), 200)[0]
    report_id = summary["id"]
    report = check(client.get(f"{BASE}/reports/{report_id}"), 200)
    assert report["provider"] == "simulated" and report["score"] is not None and report["coverage"] == 100
    assert len(report["transcript"]["segments"]) == 16 and "I consent" not in report["transcript"]["original"]
    check(client.get(f"{BASE}/reports/{report_id}", headers=other), 404)
    check(client.post(f"{BASE}/reports/{report_id}/review", json={"note": "Checked supporting transcript evidence", "score": 82}), 201)
    ranking = check(client.get(f"{BASE}/campaigns/{CAMPAIGN}/rankings"), 200)
    assert ranking["candidates"][0]["override"] == 82 and ranking["candidates"][0]["rank"] == 1
    assert client.get(f"{BASE}/reports/{report_id}/csv").headers["content-type"].startswith("text/csv")
    check(client.post(BASE + "/auth/logout", json={}), 200)
    check(client.get(BASE + "/reports"), 401)


def test_webhook_deduplication_and_crash_lease(client, monkeypatch):
    login(client)
    secret = "simulation-test-webhook-secret-0123456789"
    monkeypatch.setattr(settings, "bolna_webhook_secret", secret)
    execution = uuid4()

    async def insert():
        pool = await connect()
        try:
            row = await pool.fetchrow("select * from interview_sessions where org_id=$1 order by created_at desc limit 1", UUID(ORG))
            if not row:
                pytest.skip("Full pipeline must create an interview first")
            await pool.execute("update interview_sessions set provider='bolna' where id=$1", row["id"])
            await pool.execute("update call_attempts set execution_id=$2 where session_id=$1", row["id"], str(execution))
            return row["id"]
        finally:
            await pool.close()

    sid = asyncio.run(insert())
    payload = {"id": str(execution), "status": "completed", "transcript": "Private payload omitted from stored metadata."}
    check(client.post(BASE + "/webhooks/bolna", json=payload), 404)
    unmatched = uuid4()
    check(client.post(BASE + "/webhooks/bolna", params={"token": secret},
                      json={"id": str(unmatched), "status": "queued"}), 202)
    for _ in range(2):
        check(client.post(BASE + "/webhooks/bolna", params={"token": secret}, json=payload), 202)

    async def exercise():
        pool = await connect()
        try:
            assert await pool.fetchval("select count(*) from webhook_events where execution_id=$1", str(execution)) == 1
            assert await pool.fetchval(
                "select count(*) from webhook_events where execution_id=$1 and session_id is null", str(unmatched),
            ) == 1
            job = await claim(pool)
            assert job["kind"] == "webhook"
            assert await claim(pool) is None
            await pool.execute("update background_jobs set lease_until=now()-interval '1 second' where id=$1", job["id"])
            recovered = await claim(pool)
            assert recovered["id"] == job["id"] and recovered["lease_token"] != job["lease_token"]
            await finish(pool, job, "done")
            assert await pool.fetchval("select state from background_jobs where id=$1", job["id"]) == "running"
            await finish(pool, recovered, "done")
            await pool.execute("update interview_sessions set provider='simulated' where id=$1", sid)
        finally:
            await pool.close()

    asyncio.run(exercise())


def test_mocked_trial_reserves_and_settles_budget_before_reporting(client, monkeypatch):
    from decimal import Decimal
    from types import SimpleNamespace

    from app.core.auth import DEMO_USER, identity
    from app.models.states import State
    from app.providers.voice import Result, SimulatedVoiceProvider

    login(client)
    campaign = check(client.post(BASE + "/campaigns", json={
        "title": "Backend Developer", "company": "QA Workspace", "description": "Maintain Python and FastAPI services.",
        "settings": {"required_skills": ["FastAPI"], "duration": 5},
    }), 201)["id"]
    ids = []
    numbers = ["+919900000001", "+919900000002"]
    for index, number in enumerate(numbers):
        candidate = check(client.post(BASE + "/candidates", json={
            "name": f"Mock Trial {index}", "phone": number, "synthetic": True,
        }), 201)["id"]
        ids.append(candidate)
        check(client.post(f"{BASE}/candidates/{candidate}/assign", json={"campaign_id": campaign}), 200)
        check(client.post(f"{BASE}/candidates/{candidate}/contact-permission", json={
            "contact_allowed": True, "source": "QA pre-call permission record",
            "adult_tester": True, "transcription_allowed": True,
        }), 200)
    job = check(client.post(BASE + "/interviews/generate", json={"campaign_id": campaign, "candidate_ids": ids}), 202)
    asyncio.run(drain())
    sessions = check(client.get(f"{BASE}/jobs/{job['job_id']}"), 200)["result"]["interviews"]
    check(client.post(f"{BASE}/campaigns/{campaign}/approve", json={}), 200)
    for sid in sessions:
        check(client.post(f"{BASE}/interviews/{sid}/approve", json={}), 200)

    for field, value in {
        "local_demo": False, "enable_real_calls": True, "voice_provider": "bolna",
        "bolna_agent_id": str(uuid4()), "bolna_agent_version_id": str(uuid4()), "bolna_api_key": "mock-only",
        "bolna_trial_only_verified": True, "bolna_shared_india_verified": True,
        "bolna_recording_disabled_verified": True, "bolna_wallet_usd_verified": True,
        "bolna_webhook_secret": "mock-only-webhook-01234567890123456789",
        "bolna_verified_duration_seconds": 120, "bolna_trial_budget_usd": Decimal("0.50"),
        "bolna_max_cost_per_increment_usd": Decimal("0.10"), "bolna_verified_numbers": ",".join(numbers),
    }.items():
        monkeypatch.setattr(settings, field, value)
    monkeypatch.setattr("app.services.calling.calling_hours", lambda: True)
    monkeypatch.setattr("app.workers.runner.calling_hours", lambda: True)

    class FakeTrial:
        capabilities = SimpleNamespace(telephone=True)
        wallet = Decimal("0.15")
        submissions = []

        async def verify_agent(self):
            return True

        async def get_usage(self):
            return {"wallet": str(self.wallet), "concurrency": {"max": 2, "current": 0}}

        async def initiate_call(self, session):
            pool = await connect()
            try:
                reserved = await pool.fetchval("select reserved from provider_usage where session_id=$1", session["id"])
                assert reserved == Decimal("0.20")
            finally:
                await pool.close()
            self.submissions.append(session["id"])
            return str(uuid4())

        async def get_call_result(self, execution, session):
            result = await SimulatedVoiceProvider().get_call_result(execution, session)
            return Result(State.TRANSCRIPT_PROCESSING, "completed", result.transcript, 90,
                          Decimal("0.12"), recipient=session["phone"])

    fake = FakeTrial()
    monkeypatch.setattr("app.workers.runner.provider", lambda mode: fake if mode == "bolna" else SimulatedVoiceProvider())
    app.dependency_overrides[identity] = lambda: DEMO_USER
    try:
        check(client.post(f"{BASE}/interviews/{sessions[0]}/start", json={"mode": "bolna"}), 422)
        data = {"mode": "bolna", "confirm_real_call": True}
        check(client.post(f"{BASE}/interviews/{sessions[0]}/start", json=data), 202)
        asyncio.run(drain())
        assert not fake.submissions
        assert check(client.get(f"{BASE}/interviews/{sessions[0]}"), 200)["state"] == "QUOTA_EXHAUSTED"
        fake.wallet = Decimal("0.45")
        check(client.post(f"{BASE}/interviews/{sessions[1]}/start", json=data), 202)
        asyncio.run(drain())
        assert len(fake.submissions) == 1
        assert check(client.get(f"{BASE}/interviews/{sessions[1]}"), 200)["state"] == "REPORT_READY"
        usage = check(client.get(BASE + "/usage"), 200)
        assert usage["actual"] == 0.12 and usage["reserved"] == 0
        reports = [r for r in check(client.get(BASE + "/reports"), 200) if r["provider"] == "bolna"]
        assert len(reports) == 1 and reports[0]["score"] is None
    finally:
        app.dependency_overrides.clear()


def test_xlsx_upload_creates_profiles_and_skips_duplicates(client):
    from openpyxl import load_workbook

    check(client.get(BASE + "/candidates/import/template"), 401)
    login(client)
    template = client.get(BASE + "/candidates/import/template")
    assert template.status_code == 200 and ".xlsx" in template.headers["content-disposition"]
    workbook = load_workbook(BytesIO(template.content))
    sheet = workbook.active
    sheet.append(["Sheet Demo", "sheet@example.invalid", "9876543221", "Backend Developer", "5 years", "Hindi", "Yes"])
    sheet.append(["Duplicate", "SHEET@example.invalid", "9876543223", None, None, None, None])
    data = BytesIO()
    workbook.save(data)
    call_count = len(check(client.get(BASE + "/calls"), 200))
    files = {"file": ("candidates.xlsx", data.getvalue())}
    result = check(client.post(BASE + "/candidates/import?fictional=true", files=files), 200)
    assert result["duplicates"] == 1
    profile = check(client.get(f"{BASE}/candidates/{result['created'][0]}"), 200)
    assert profile["name"] == "Sheet Demo" and profile["phone"] == "+919876543221"
    assert profile["experience"] == "5 years" and profile["language"] == "Hindi"
    assert profile["synthetic"] and profile["consent"]["source"] == "Excel declaration"
    assert not profile["consent"]["adult_tester"] and not profile["consent"]["transcription_allowed"]
    assert len(check(client.get(BASE + "/calls"), 200)) == call_count

    malformed = load_workbook(BytesIO(template.content))
    malformed.active.append(["Should Roll Back", "rollback@example.invalid"])
    malformed.active.append(["Invalid Row", "email-is-invalid"])
    data = BytesIO()
    malformed.save(data)
    response = client.post(BASE + "/candidates/import", files={"file": ("invalid.xlsx", data.getvalue())})
    assert check(response, 422)["detail"].startswith("Row ")
    assert check(client.get(BASE + "/candidates?q=rollback@example.invalid"), 200) == []


def test_hosted_demo_is_persisted_and_tenant_isolated(client, monkeypatch):
    monkeypatch.setattr(settings, "local_demo", False)
    monkeypatch.setattr(settings, "hosted_demo", True)
    monkeypatch.setattr(settings, "hosted_worker", True)
    check(client.post(BASE + "/auth/demo", json={}), 201)
    first_token = client.cookies.get("scout_session")
    first = check(client.get(BASE + "/me"), 200)
    assert first["workspaces"][0]["name"] == "Scout Demo"
    assert check(client.get(BASE + "/dashboard/stats"), 200)["candidates"] == 5
    assert check(client.post(BASE + "/jobs/advance", json={}), 200)["pending"]
    asyncio.run(drain())
    assert check(client.get(BASE + "/dashboard/stats"), 200)["completed_interviews"] == 1
    check(client.post(BASE + "/workspaces", json={"name": "Another", "display_name": "Guest"}), 403)
    check(client.post(BASE + "/auth/demo", json={}), 201)
    second = check(client.get(BASE + "/me"), 200)
    assert first["id"] != second["id"]
    check(client.get(BASE + "/candidates", headers={"x-scout-workspace": first["workspaces"][0]["id"]}), 403)
    check(client.post(BASE + "/auth/logout", json={}), 200)
    check(client.get(BASE + "/me"), 401)
    client.cookies.set("scout_session", first_token)
    assert check(client.get(BASE + "/me"), 200)["id"] == first["id"]
