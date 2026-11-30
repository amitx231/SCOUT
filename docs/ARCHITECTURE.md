# Architecture and API

```text
Next.js dashboard
  └─ same-origin /api rewrite → FastAPI routes
       ├─ Supabase Auth session verification and workspace authorization
       ├─ PostgreSQL campaign, candidate, interview and evidence records
       ├─ Private resume storage (local database or Supabase)
       └─ PostgreSQL job queue → worker
            ├─ Isolated resume extraction → claim matching and interview preparation
            ├─ Simulated provider or Bolna → authenticated execution reconciliation
            └─ Consented transcript → evidence validation → report and rankings
```

## Workflow

Campaigns own interview plan versions. Every candidate interview references the approved plan, core questions, personalized questions and rubric snapshot. Generating a new plan version preserves already-approved interview records. Draft core question and rubric edits create a new version. Simulations and Bolna results use the same persisted state transitions, transcript, assessment and report flow.

Background jobs use PostgreSQL `FOR UPDATE SKIP LOCKED`, time-limited leases, conditional completion against the lease token, retries for read/extraction steps, dedupe keys, persisted results and dead-letter state. Calls save a reservation and attempt before POSTing to Bolna. A crash after a submission can leave a held reservation and an uncertain state, which requires also checking Bolna's authenticated execution history. The live provider has pending-call cancellation. The production endpoint does not support stopping a call mid-conversation from Scout.

The transcript parser preserves speaker turns and marks missing or uncertain content. Core question alignment relies on clear prompts and explicit labels when available. A post-call evaluator sees stored consented answers, not the audio. Exact source quotes must belong to the referenced candidate segment and approved question. Python applies the approved rubric weights. Missing core evidence or missing rubric scores prevent numerical rankings. Eligibility answers are displayed separately from technical scores. Live-call results require HR review before being ranked. Score corrections create a review record and audit entry.

## Endpoint map

All paths below except `/health` use the `/api` prefix. OpenAPI and Swagger are at `/openapi.json` and `/docs` on the backend. Browser-origin writes require the `X-Scout-Request: 1` header. Multi-workspace requests can specify `X-Scout-Workspace`.

| Area | Paths |
| --- | --- |
| Auth & workspaces | `GET /me`, `GET /auth/config`, `POST /auth/login`, `/auth/register`, `/auth/refresh`, `/auth/logout`, `/workspaces`, `/workspaces/members` |
| Campaigns | `GET/POST /campaigns`, `GET/PATCH /campaigns/{id}`, `POST /campaigns/{id}/approve`, `PUT /campaigns/{id}/questions` |
| Candidates | `GET/POST /candidates`, `POST /candidates/import`, `GET /candidates/import/template`, `GET/PATCH/DELETE /candidates/{id}`, `POST /candidates/{id}/assign`, `/resume`, `/contact-permission`, `GET /candidates/{id}/resume/{resume_id}` |
| Interviews | `POST /interviews/generate`, `/interviews/batch`, `/interviews/{id}/approve`, `/start`, `/cancel`, `/reconcile`, `GET /interviews/{id}`, `/interviews/{id}/transcript`, `/jobs/{id}` |
| Webhook | `POST /webhooks/bolna?token=…` |
| Reports and rankings | `GET /reports`, `/reports/{id}`, `/reports/{id}/csv`, `/campaigns/{id}/rankings`, `POST /reports/{id}/review` |
| Operations | `GET /dashboard/stats`, `/activity`, `/calls`, `/usage`, `/providers/status`, `/health`, `POST /retention/run` |

CSV headers include `name,contact_permission` and optional `email,phone,role,experience,language`. The `phone_number` and `preferred_language` aliases are accepted. Duplicate email or phone within a workspace is skipped and counted. CSV permission declarations can never authorize a real call.

Excel imports read the first worksheet and map common headers such as Full Name, Email Address and Mobile Number. Excel accepts separate First Name and Last Name columns. Optional Excel consent defaults to no permission. Spreadsheet imports validate the batch before creating any profiles and skip duplicates by normalized email or phone.
