"""Populate the local fictional workspace through the API. Starts simulations only."""

import argparse
import io
import time
from urllib.parse import urlsplit

import httpx
from docx import Document

CAMPAIGN = "10000000-0000-4000-8000-000000000003"
RESUMES = {
    "Priya Sharma": ("5 years of experience building Python APIs with FastAPI and PostgreSQL.",
                     "Built a job orchestration service and reduced slow requests by 24%."),
    "Arjun Mehta": ("4 years as a Python and Django backend developer.",
                    "Implemented Redis caching and Docker deployment for an analytics project."),
    "Neha Patel": ("3 years of experience working with Node.js, TypeScript and PostgreSQL.",
                   "Developed a service to validate large CSV imports with transaction rollback."),
    "Vikram Rao": ("6 years of experience using Go, PostgreSQL and Kubernetes.",
                   "Led a project to add rate limiting and observability to backend services."),
    "Ananya Gupta": ("2 years as a Python developer working with FastAPI and SQL.",
                    "Built an integration test suite for service endpoints."),
}


def checked(response):
    response.raise_for_status()
    return response.json()


def seed(base, email, password):
    url = urlsplit(base)
    if url.scheme != "http" or url.hostname not in {"localhost", "127.0.0.1", "::1"} or url.username or url.path not in {"", "/"}:
        raise SystemExit("The data script only accepts an HTTP loopback API.")
    with httpx.Client(base_url=base, headers={"x-scout-request": "1"}, timeout=15) as client:
        if not checked(client.get("/api/auth/config"))["local_demo"]:
            raise SystemExit("The data script only runs against local demo mode.")
        checked(client.post("/api/auth/login", json={"email": email, "password": password}))
        candidates = [row for row in checked(client.get(f"/api/candidates?campaign_id={CAMPAIGN}"))
                      if row["synthetic"] and row["name"] in RESUMES and not row["phone"]]
        if len(candidates) != 5:
            raise SystemExit("Apply supabase/seed.sql to a fresh local database first.")
        for row in candidates:
            path = f'/api/candidates/{row["id"]}'
            profile = checked(client.get(path))
            if not profile["resumes"]:
                doc = Document()
                doc.add_heading(row["name"], 0)
                for line in RESUMES[row["name"]]:
                    doc.add_paragraph(line)
                stream = io.BytesIO()
                doc.save(stream)
                checked(client.post(path + "/resume", files={"file": ("fictional-resume.docx", stream.getvalue())}))
            if not row["contact_allowed"]:
                checked(client.post(path + "/contact-permission", json={
                    "contact_allowed": True, "source": "Offline fictional demo permission",
                }))
        for _ in range(60):
            if all(checked(client.get(f'/api/candidates/{row["id"]}'))["resumes"][0]["status"] == "ready" for row in candidates):
                break
            time.sleep(1)
        else:
            raise SystemExit("Resume worker did not finish. Check the worker logs and try again.")

        job = checked(client.post("/api/interviews/generate", json={
            "campaign_id": CAMPAIGN, "candidate_ids": [row["id"] for row in candidates],
        }))
        for _ in range(60):
            state = checked(client.get(f'/api/jobs/{job["job_id"]}'))
            if state["state"] == "done":
                sessions = [checked(client.get(f"/api/interviews/{sid}")) for sid in state["result"]["interviews"]]
                break
            if state["state"] == "dead":
                raise SystemExit("Interview generation failed. Review worker logs.")
            time.sleep(1)
        else:
            raise SystemExit("Interview generation did not finish. Check the worker.")
        if checked(client.get(f"/api/campaigns/{CAMPAIGN}"))["status"] == "draft":
            checked(client.post(f"/api/campaigns/{CAMPAIGN}/approve", json={}))
        for row in sessions:
            if not row["approved_at"] and row["state"] == "NOT_STARTED":
                checked(client.post(f'/api/interviews/{row["id"]}/approve', json={}))
        if all(row["state"] == "NOT_STARTED" for row in sessions):
            ready = {c["id"] for c in candidates if c["name"] in {"Priya Sharma", "Arjun Mehta", "Neha Patel"}}
            checked(client.post("/api/interviews/batch", json={
                "interview_ids": [row["id"] for row in sessions if row["candidate_id"] in ready],
                "mode": "simulated",
            }))
        print("Five fictional profiles prepared. Three scripted interviews queued on a fresh workspace.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", default="http://127.0.0.1:8000")
    parser.add_argument("--email", default="alex@scout.test")
    parser.add_argument("--password", default="scout-local-demo")
    args = parser.parse_args()
    seed(args.api, args.email, args.password)
