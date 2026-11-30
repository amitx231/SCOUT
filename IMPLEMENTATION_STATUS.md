# Scout implementation status

## Scope and assumptions

The workspace started with three PNG files and no application source. Scout runs locally as a fictional recruitment workspace with simulation enabled. A separate Supabase Auth configuration is required before Bolna dialing can be enabled. Transitions UI was left out as requested. The interface uses local transitions, a credited Uiverse button adaptation, attributed Flaticon images, Geist, Lucide and a black dark mode with blue accents.

## Phase 1 — Recruitment workspace

Implemented campaign and candidate management, tenant-scoped workspaces and roles, Supabase Auth session handling and a loopback-only demo account. Added Excel and CSV bulk import with a template, duplicate checks, contact permission records, candidate files and PostgreSQL migrations with RLS. Built the responsive recruitment dashboard and its campaign, candidate, call, report, ranking, activity and settings views.

Verified with PostgreSQL integration tests covering login, logout, workspace membership and cross-organization access, and browser checks for desktop and mobile navigation. A hosted Supabase account was unavailable for an authenticated trial of Auth and Storage.

## Phase 2 — Resume and interview preparation

Implemented isolated PDF/DOCX text extraction with Tesseract for scanned PDFs, self-reported resume claims and role matching. Persistent plan jobs generate shared core questions and candidate-specific follow-ups. Recruiters can edit core prompts, rubric weights and anchors and approve the generated versions.

Verified DOCX ingestion through the API and worker and scanned-PDF OCR in the Compose worker. Tested that embedded resume instructions do not alter generated prompts.

## Phase 3 — Voice and call operations

Implemented the Bolna calling, authenticated wallet, pinned agent-version, execution lookup and pending-cancellation endpoints against the published REST contract. Real calls require an explicit recruiter action, verified fictional tester context, contact permission, provider configuration, a priced duration cap, concurrency limits and an atomic budget reservation. Both providers use the PostgreSQL job queue. Webhooks store minimal metadata before acknowledging, deduplicate repeated statuses and schedule authenticated reconciliation. An uncertain submission is never automatically redialed.

Verified the REST contract with HTTP mocks and the worker with a simulated Bolna provider in PostgreSQL, including cost reservation, reconciliation and quota exhaustion. No actual call, carrier routing, account balance, webhook delivery from Bolna, multilingual voice quality or live latency was verified. The manual setup and smoke test are in [docs/BOLNA.md](docs/BOLNA.md).

## Phase 4 — Evidence and reports

Implemented consent-gated transcript retention, speaker normalization, question alignment, source-quote validation and deterministic scoring. Reports include transcript navigation, eligibility information, rubric output, exports and audited recruiter review. Rankings are confined to a campaign, rubric version and source. Unscored or incomplete interviews remain visible without a numerical rank. Bolna scores require human review before ranking.

Verified the simulation all the way from resume upload to HR-reviewed report and ranking, including a desktop and mobile browser check that follows evidence to its source and downloads CSV. The optional Gemini and Ollama adapters were not exercised with live services. The Gemini adapter accepts curated simulation fixtures only. Without local inference, live-call reports retain evidence for manual review and omit a numerical score.

## Phase 5 — Running and maintaining Scout

Implemented job leases, crash recovery, bounded retries, rate limits, structured redacted logs, private storage, retention controls, provider budget guards, Docker Compose and a GitHub Actions workflow. Compose uses simulation-only configuration and requires no billing or credentials. The repository contains setup and optional free-tier deployment instructions.

Executed locally. The **23 pytest**, **2 Vitest** and **4 desktop/mobile Playwright** tests passed. Ruff, Python compilation, TypeScript, ESLint and the optimized Next.js build passed. Built and started the four-service Compose stack and generated three simulation reports from the five-candidate seed. GitHub Actions was not run. The Next.js frontend built on Vercel Hobby. A hosted FastAPI URL and its Supabase and worker configuration are required to enable sign-in and recruitment workflows on that deployment.

## Deployment limits

Audio retention is disabled. The provider must independently confirm recording and retention settings for the chosen trial. OCR uses English. The live adapter uses one pinned Bolna account and agent version per deployment. Live transcript timestamps, if absent from the provider response, stay unset. Usage and account controls are deliberately conservative where cost is missing or call submission is uncertain. The deployment guide covers additional production work for monitoring, privacy, audit, identity, language and bias validation.

## Cost

The default local simulation requires zero service spend. Live calls consume available Bolna trial credits only after operator setup. The project does not purchase numbers, enroll in paid plans or enable billing or top-ups.
