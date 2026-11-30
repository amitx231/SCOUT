# Scout

**From resumes to ranked candidates, one phone call at a time.**

Scout is a recruitment screening workspace with a Next.js dashboard, a FastAPI API and worker, and a PostgreSQL job queue. Recruiters control campaign approval, contact permission, call authorization, assessment review and every hiring decision.

## Start the local simulation

Requires Docker Compose and Python 3 on the host to generate a local session secret.

```bash
./scripts/setup-local.sh
```

Open [Scout at localhost:3000](http://localhost:3000) and choose **Open local demo**. The local account is `alex@scout.test` with password `scout-local-demo`. The development stack binds its published ports to loopback. Compose sets simulation-only mode, including when Bolna variables exist in the environment.

The database starts with two campaigns and five fictional Backend Developer candidates. To populate all five with DOCX resumes, approve their plans and run three simulations, use the worker container's Python environment.

```bash
docker compose exec -T api python - --api http://127.0.0.1:8000 < scripts/demo_data.py
```

To import your own candidate list, open **Candidates → Bulk import**, download the Excel template, and upload an .xlsx or CSV file. Scout maps names, contact details, role, experience, and language into candidate profiles. Import itself does not start calls.

Watch **AI Call Center** as the worker processes the batch. **Interview Reports** shows transcripts and evidence-linked rubric drafts. **Candidate Rankings** shows comparable simulated results, keeping incomplete or unscored interviews outside the numerical ranking. The other two prepared interviews can be queued from the dashboard.

[Interactive API documentation](http://localhost:8000/docs) and [OpenAPI JSON](http://localhost:8000/openapi.json) are served by the local API.

## Run without Docker

Requires Python 3.12+, Node 22, and PostgreSQL 17. Install Poppler (`pdftoppm`) and Tesseract for scanned PDFs. Create a fresh database and set `DATABASE_URL` in a copy of `.env.example`. Set `SESSION_SECRET` to a random value of at least 32 characters. Load the local settings into the shell before applying migrations.

```bash
set -a
source .env
set +a
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f supabase/migrations/0001_scout.sql -f supabase/migrations/0002_private_storage.sql -f supabase/migrations/0003_api_access_and_webhooks.sql -f supabase/migrations/0004_hosted_demo.sql -f supabase/seed.sql
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
(cd backend && ../.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log)
```

In separate terminals:

```bash
cd backend && ../.venv/bin/python -m app.workers.runner
```

```bash
cd frontend && npm ci && npm run dev -- --hostname 127.0.0.1
```

```bash
.venv/bin/python scripts/demo_data.py
```

Use `http://localhost:3000`. If you use another browser origin, set the exact `APP_ORIGIN` on the backend and restart. Set `API_INTERNAL_URL` in the frontend process or `frontend/.env.local` for a non-default API address. Set `SCOUT_COMPOSE_DB_PORT`, `SCOUT_COMPOSE_API_PORT` and `SCOUT_COMPOSE_FRONTEND_PORT` to change Compose's published host ports. PostgreSQL initializes only on a new Compose volume.

## Verify

```bash
.venv/bin/pip install ruff
.venv/bin/ruff check backend scripts
.venv/bin/python -m pytest -c backend/pyproject.toml backend/tests
(cd frontend && npm run lint && npm run typecheck && npm test && npm run build)
```

Set `SCOUT_TEST_DATABASE_URL` to a **fresh, dedicated database** to run integration tests as well. Populate the local workspace with `scripts/demo_data.py`, wait for three reports and run `cd frontend && npx playwright install chromium && npm run test:e2e` against the running application. The tests use the documented local demo account and have no live telephone credentials.

## Project guides

- [Bolna trial setup, provider contract and manual smoke test](docs/BOLNA.md)
- [Architecture, API map and scoring](docs/ARCHITECTURE.md)
- [Free-tier deployment, privacy and production limits](docs/DEPLOYMENT.md)
- [Simulation walkthrough](docs/DEMO.md)
- [Implementation and verification status](IMPLEMENTATION_STATUS.md)
