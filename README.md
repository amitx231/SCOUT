# SCOUT
### AI-Powered Voice Recruitment Assistant

**From resumes to ranked candidates, one phone call at a time.**

[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Next.js](https://img.shields.io/badge/Next.js-React-000000?logo=next.js)](https://nextjs.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Database-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)

---

## Overview

SCOUT is an AI-powered recruitment screening workspace designed to streamline candidate evaluation through voice-based interviews, automated assessments, and structured candidate rankings.

Built with a Next.js dashboard, FastAPI backend, background worker, and PostgreSQL job queue, SCOUT helps recruiters manage the candidate screening process from campaign creation to interview evaluation.

Recruiters remain in control of campaign approval, contact permissions, call authorization, assessment reviews, and every final hiring decision.

## Key Features

- **Recruitment Campaigns:** Create and manage recruitment campaigns from a centralized workspace.
- **Bulk Candidate Import:** Import candidate information through Excel and CSV files.
- **Voice Interview Workflow:** Process interview requests through a background worker.
- **AI-Assisted Assessment:** Generate interview transcripts and evidence-linked rubric drafts.
- **Candidate Ranking:** Compare candidates using structured assessment results while keeping incomplete or unscored interviews outside numerical rankings.
- **Interview Reports:** Review transcripts, candidate responses, and assessment evidence.
- **Recruiter Dashboard:** Manage campaigns, candidates, interviews, and reports in one place.
- **Simulation Mode:** Explore the complete recruitment workflow using fictional candidates without requiring live telephone credentials.

## Tech Stack

| Component | Technology |
|---|---|
| Frontend | Next.js, React, TypeScript |
| Backend | Python, FastAPI |
| Background Processing | Python Worker |
| Database | PostgreSQL |
| Database Migrations | SQL |
| Containerization | Docker, Docker Compose |
| Backend Testing | Pytest |
| Frontend Testing | Vitest, Playwright |
| Code Quality | Ruff, ESLint |

---

## System Architecture

SCOUT follows a frontend–backend architecture with asynchronous interview processing through a dedicated worker.

### Architecture Diagram

```mermaid
flowchart TD
    A([Recruiter]) --> B[Next.js Dashboard]
    B --> C[FastAPI Backend]

    C --> D[(PostgreSQL Database)]

    D --> E[Background Worker]
    E --> F[Interview Processing]

    F --> G[Transcripts and Assessment Reports]
    G --> D

    D --> C
    C --> B

    style A fill:#2563eb,color:#fff
    style B fill:#1d4ed8,color:#fff
    style C fill:#0f766e,color:#fff
    style D fill:#334155,color:#fff
    style E fill:#7c3aed,color:#fff
    style F fill:#7c3aed,color:#fff
    style G fill:#15803d,color:#fff
```

### End-to-End Recruitment Workflow

The following flowchart illustrates how SCOUT handles candidates from campaign creation to final recruiter evaluation.

```mermaid
flowchart TD
    A([Recruiter]) --> B[Create Recruitment Campaign]

    B --> C[Add Candidates]
    C --> D[Bulk Import or Manual Entry]

    D --> E[Candidate Profiles]
    E --> F[Review Candidate Information]

    F --> G[Review and Approve Interview Plans]

    G --> H{Contact Permission and Call Authorization}

    H -->|Not Authorized| I[Wait for Approval]
    I --> G

    H -->|Authorized| J[Create Interview Job]

    J --> K[(PostgreSQL Job Queue)]
    K --> L[Background Worker]

    L --> M[Voice Interview Processing]

    M --> N[Interview Transcript]
    N --> O[AI-Assisted Assessment]

    O --> P[Evidence-Linked Rubric Draft]
    P --> Q[(Store Interview Results)]

    Q --> R[Interview Reports]
    R --> S[Candidate Rankings]

    S --> T[Recruiter Review]
    T --> U([Final Hiring Decision])

    style A fill:#2563eb,color:#fff
    style H fill:#d97706,color:#fff
    style K fill:#334155,color:#fff
    style L fill:#7c3aed,color:#fff
    style O fill:#7c3aed,color:#fff
    style U fill:#15803d,color:#fff
```

### Core Workflow

1. Recruiters create a recruitment campaign.
2. Candidates are added manually or through bulk import.
3. Candidate information and interview plans are reviewed.
4. Contact permissions and call authorization are checked.
5. Authorized interview jobs are processed by the background worker.
6. Interview transcripts and assessment drafts are generated.
7. Results are stored and presented through interview reports.
8. Recruiters compare candidates using structured assessment results.
9. Final hiring decisions remain with recruiters.

---

## Getting Started

SCOUT provides a local simulation environment so developers can explore the recruitment workflow without configuring live telephone integrations.

### Prerequisites

For the Docker-based setup:

- Docker Desktop
- Docker Compose
- Python 3 installed on the host

### 1. Clone the Repository

```bash
git clone https://github.com/amitx231/SCOUT.git

cd SCOUT
```

### 2. Start the Local Simulation

```bash
./scripts/setup-local.sh
```

The setup script prepares the local environment, generates a session secret if needed, and starts the Docker Compose services.

**Windows users:** Run this Bash script using Git Bash or WSL with Docker Desktop running.

### 3. Open SCOUT

Visit:

**http://localhost:3000**

Choose **Open local demo** to access the application.

### 4. Local Demo Credentials

| Field | Value |
|---|---|
| Email | alex@scout.test |
| Password | scout-local-demo |

These credentials are intended for the local simulation environment only.

### 5. Explore the Demo

The local database starts with:

- 2 recruitment campaigns
- 5 fictional Backend Developer candidates

To populate all five candidates with DOCX resumes, approve their plans, and run three simulations, execute:

```bash
docker compose exec -T api python - --api http://127.0.0.1:8000 < scripts/demo_data.py
```

### 6. Import Your Own Candidates

1. Open **Candidates → Bulk Import**.
2. Download the Excel template.
3. Upload an `.xlsx` or `.csv` file.
4. Review the imported candidate profiles.

SCOUT maps candidate names, contact details, role, experience, and language into candidate profiles.

**Note:** Importing candidates does not automatically initiate calls.

### 7. Explore Interview Results

Once the worker processes the interview batch, explore:

- **AI Call Center:** Monitor interview processing.
- **Interview Reports:** Review transcripts and evidence-linked rubric drafts.
- **Candidate Rankings:** Compare simulated candidate results.

The other two prepared interviews can be queued directly from the dashboard.

### API Documentation

The local API also provides interactive documentation:

- [Swagger UI](http://localhost:8000/docs)
- [OpenAPI JSON](http://localhost:8000/openapi.json)

---

## Run Without Docker

For manual development, the following dependencies are required:

- Python 3.12+
- Node.js 22
- PostgreSQL 17
- Poppler (`pdftoppm`) for PDF processing
- Tesseract for scanned PDF processing

### 1. Configure Environment Variables

Create a fresh PostgreSQL database and copy `.env.example` to `.env`.

Configure `DATABASE_URL` and set `SESSION_SECRET` to a random value containing at least 32 characters.

Load the local environment variables into your shell:

```bash
set -a
source .env
set +a
```

### 2. Apply Database Migrations

```bash
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 \
  -f supabase/migrations/0001_scout.sql \
  -f supabase/migrations/0002_private_storage.sql \
  -f supabase/migrations/0003_api_access_and_webhooks.sql \
  -f supabase/migrations/0004_hosted_demo.sql \
  -f supabase/seed.sql
```

### 3. Set Up the Python Environment

```bash
python3 -m venv .venv

.venv/bin/pip install -r backend/requirements.txt
```

### 4. Start the Backend API

From the project root:

```bash
cd backend

../.venv/bin/uvicorn app.main:app \
  --host 127.0.0.1 \
  --port 8000 \
  --no-access-log
```

### 5. Start the Background Worker

Open another terminal:

```bash
cd backend

../.venv/bin/python -m app.workers.runner
```

### 6. Start the Frontend

Open another terminal:

```bash
cd frontend

npm ci

npm run dev -- --hostname 127.0.0.1
```

### 7. Populate Demo Data

From the project root, run:

```bash
.venv/bin/python scripts/demo_data.py
```

Open the application:

**http://localhost:3000**

### Additional Configuration

- If you use another browser origin, set the exact `APP_ORIGIN` on the backend and restart it.
- Set `API_INTERNAL_URL` in the frontend process or `frontend/.env.local` when using a non-default API address.
- Use `SCOUT_COMPOSE_DB_PORT`, `SCOUT_COMPOSE_API_PORT`, and `SCOUT_COMPOSE_FRONTEND_PORT` to change Compose's published host ports.
- PostgreSQL initializes only when a new Compose volume is created.

The manual setup commands above use a Bash-compatible shell.

---

## Testing and Verification

SCOUT includes backend and frontend tests to verify application functionality.

### Backend Checks

Install Ruff:

```bash
.venv/bin/pip install ruff
```

Run linting:

```bash
.venv/bin/ruff check backend scripts
```

Run backend tests:

```bash
.venv/bin/python -m pytest -c backend/pyproject.toml backend/tests
```

### Frontend Checks

From the frontend directory:

```bash
cd frontend
```

Run linting:

```bash
npm run lint
```

Run type checking:

```bash
npm run typecheck
```

Run unit tests:

```bash
npm test
```

Build the application:

```bash
npm run build
```

### Integration and End-to-End Tests

Set `SCOUT_TEST_DATABASE_URL` to a fresh, dedicated database before running integration tests.

To populate the local workspace:

```bash
.venv/bin/python scripts/demo_data.py
```

Wait for three reports to be generated, then install Playwright Chromium:

```bash
cd frontend

npx playwright install chromium
```

Run end-to-end tests against the running application:

```bash
npm run test:e2e
```

The tests use the documented local demo account and do not require live telephone credentials.

---

## Project Documentation

Explore the following guides for more information about SCOUT's implementation and configuration.

| Documentation | Description |
|---|---|
| [Architecture](docs/ARCHITECTURE.md) | System architecture, API map, and scoring |
| [Bolna Integration](docs/BOLNA.md) | Trial setup, provider contract, and manual smoke testing |
| [Deployment Guide](docs/DEPLOYMENT.md) | Free-tier deployment, privacy, and production limitations |
| [Simulation Walkthrough](docs/DEMO.md) | Local simulation and demo instructions |
| [Implementation Status](IMPLEMENTATION_STATUS.md) | Implementation and verification status |

---

## Security and Privacy

- Local simulation operates in simulation-only mode.
- Demo candidates use fictional data.
- Live telephone integrations require separate provider configuration.
- Recruiter approval and authorization are part of the interview workflow.
- Assessment reports support recruiter review; they do not replace human hiring decisions.
- API keys, database credentials, and private environment variables should never be committed to version control.

---

## Author

**Amit Chauhan**

- GitHub: [@amitx231](https://github.com/amitx231)

**Honours Bhadauria**

- GitHub: [@honoursbhaduria](https://github.com/honoursbhaduria)

**Aditya Gupta**

- GitHub: [@adityagupta25bcs303-collab](https://github.com/adityagupta25bcs303-collab)

---

<p align="center">
  <strong>SCOUT — From resumes to ranked candidates, one phone call at a time.</strong>
</p>