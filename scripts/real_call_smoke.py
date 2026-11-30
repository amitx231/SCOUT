"""Manually enqueue one authorized Bolna trial call. Importing this file never dials."""

import argparse
from getpass import getpass
from uuid import UUID

import httpx


def main():
    args = argparse.ArgumentParser()
    args.add_argument("interview_id", type=UUID)
    args.add_argument("--email", required=True)
    args.add_argument("--workspace", type=UUID, required=True)
    args.add_argument("--api", required=True, help="Trusted Scout API URL, usually a deployed HTTPS backend")
    values = args.parse_args()
    if not values.api.startswith("https://") and values.api not in {"http://127.0.0.1:8000", "http://localhost:8000"}:
        args.error("Use HTTPS or the loopback development API")
    with httpx.Client(base_url=values.api, timeout=20, headers={
        "x-scout-request": "1", "x-scout-workspace": str(values.workspace),
    }) as client:
        auth = client.post("/api/auth/login", json={"email": values.email, "password": getpass("Scout password: ")})
        auth.raise_for_status()
        status = client.get("/api/providers/status")
        status.raise_for_status()
        if not status.json()["real_calls_enabled"]:
            raise SystemExit("Bolna is disabled. Review docs/BOLNA.md.")
        interview = client.get(f"/api/interviews/{values.interview_id}")
        interview.raise_for_status()
        row = interview.json()
        if row["state"] != "NOT_STARTED" or not row["approved_at"] or not row["synthetic"]:
            raise SystemExit("Select an approved, unstarted fictional interview first.")
        phrase = "DIAL VERIFIED CONSENTING ADULT"
        if input(f"Type {phrase} after confirming trial credits and tester consent: ") != phrase:
            raise SystemExit("No call queued.")
        response = client.post(f"/api/interviews/{values.interview_id}/start", json={
            "mode": "bolna", "confirm_real_call": True,
        })
        if response.status_code != 202:
            raise SystemExit(response.json().get("detail", "Call could not be queued"))
        print("Bolna call queued. Track it and confirm the tester's phone rings in Scout.")


if __name__ == "__main__":
    main()
