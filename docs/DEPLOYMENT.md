# Deployment, data handling and limits

## Free tiers

- **Local** is the guaranteed no-provider-credit option. PostgreSQL, the API, the worker and the browser app run on one computer. No paid services or billing are required for the simulation.
- **Supabase Free** can host Auth, PostgreSQL and private Storage. Use a Free project without a billing upgrade, monitor included allowances and apply the SQL migrations before starting the API and worker. The Supabase project credentials and database URL stay on the server. [Supabase pricing](https://supabase.com/pricing) · [Private buckets](https://supabase.com/docs/guides/storage/buckets/fundamentals)
- **Vercel Hobby** is restricted to eligible personal, non-commercial use. Deploy the `frontend` directory with `API_INTERNAL_URL` set to the HTTPS API when building. Set the API's exact `APP_ORIGIN` to the Vercel frontend origin. Without `API_INTERNAL_URL`, a Vercel deployment displays a frontend preview and connection status. Real recruiting for a business should use the local deployment or infrastructure approved for that usage. [Vercel Hobby terms](https://vercel.com/docs/plans/hobby)
- **Render Free** can host the FastAPI HTTP app from the `backend` Dockerfile. Route the hostname to port 8000, set `SECURE_COOKIES=true`, keep `LOCAL_DEMO=false` and supply the Supabase configuration. Render free web services may sleep. Run the separate worker locally against the same Supabase database, and use polling with webhooks as a signal. For reliable trial timing, keep the worker and an HTTPS webhook target available throughout the test window. [Render Free limits](https://render.com/docs/free)
- **Gemini Flash-Lite** is optional. Set the free-project confirmation only for a legitimately free project without billing. Scout checks the questions, rubric and answers against curated fixtures before sending synthetic evaluation content. Live calls, resumes and identifiable transcript content are ineligible. On errors Scout resumes with deterministic simulation fixtures. [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing) · [Structured output](https://ai.google.dev/gemini-api/docs/structured-output)
- **Bolna** is optional and consumes available trial wallet credits. Commercial rates and trial access vary by route and account. See [BOLNA.md](BOLNA.md).

## Scout production deployment

Scout uses Supabase Auth for email/password sessions and Neon Postgres for workspaces, demo data, the job queue and reports. The Vercel frontend relays API requests and the FastAPI service verifies Supabase access tokens. The hosted demo opens a separate two-hour workspace with fictional data and uses simulated interviews. The browser advances its queued jobs while the workspace is open. A separate worker is still available for unattended processing.

Run `neon deploy` on the pinned branch and `python scripts/migrate.py` using the direct Neon connection. Set the API's `DATABASE_URL` to the pooled connection. Configure the [Supabase Auth URL settings](https://supabase.com/docs/guides/auth/redirect-urls) with site URL `https://scout-callsu.vercel.app` and redirect URL `https://scout-callsu.vercel.app/auth/confirm` for email confirmation.

## Supabase configuration

1. Apply `supabase/migrations/*.sql` using the project's SQL migration workflow. `seed.sql` is for the local single-account demo.
2. Enable email/password Auth and set the verified site URL to the frontend URL. Configure email confirmations according to the Free account's Auth mail limits. Set `SUPABASE_URL` and `SUPABASE_ANON_KEY` (the server can use a legacy anon key). The API uses Supabase's authenticated user endpoint to validate sessions on the server, then checks local workspace membership.
3. Connect the backend and worker to Postgres with the project database URL. A TLS session or transaction pooler connection works with prepared statement caching disabled. Use a trusted server connection. Add `sslmode=require` as supported by the endpoint.
4. Set `SUPABASE_SERVICE_ROLE_KEY` for the private resume bucket. Reads and upload authorization pass through tenant checks. Download URLs expire after 60 seconds. Use a dedicated project for the MVP.
5. Run `python -m app.workers.runner` separately from the API. Run just one real-call deployment against any trial wallet. Its database serializes reservations across its worker processes.

## Data handling

The database denies direct access through anonymous/authenticated Supabase data roles. API queries and foreign keys enforce workspace scope. Browser session cookies are HttpOnly and use SameSite=Lax. Set secure cookies in HTTPS deployments. Mutating browser requests require an application header and a matching browser origin. Avoid public network ingress on the fixed-credential demo.

Scout stores scoped private resume files, extraction claims, approvals, transcript evidence and human review audit entries. Transcript processing preserves the consented speaker-turn text and excludes pre-consent content. Scout applies admin-triggered retention deletion based on candidate age. Retention and opt-out at the voice provider must be managed separately. Scout records no voice biometrics, emotion scores or automated hiring actions.

Current limits include English OCR, one app-managed Bolna account/agent version per deployment, no live transcript in the dashboard, disabled audio retention, human confirmation of trial/account settings, and manual resolution of uncertain submissions. Free instances can sleep or reach quota. A production rollout would require audited consent and retention controls across vendors, independent scoring validation with evidence, backup and restore drills, identity lifecycle and audit export, accessibility and regional language testing, monitoring and service limits for expected traffic, and confirmation of applicable telecom and employment requirements.
