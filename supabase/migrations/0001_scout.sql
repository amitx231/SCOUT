begin;
create table organizations (
  id uuid primary key default gen_random_uuid(), name text not null, created_at timestamptz not null default now()
);
create table profiles (
  id uuid primary key, name text not null, created_at timestamptz not null default now()
);
create table organization_members (
  org_id uuid not null references organizations on delete cascade,
  user_id uuid not null references profiles on delete cascade,
  role text not null check (role in ('admin','recruiter')), created_at timestamptz not null default now(),
  primary key(org_id,user_id)
);
create table campaigns (
  id uuid primary key default gen_random_uuid(), org_id uuid not null references organizations on delete cascade,
  title text not null, company text not null, description text not null,
  settings jsonb not null default '{}', status text not null default 'draft'
    check(status in ('draft','approved','active','paused','completed')),
  created_at timestamptz not null default now(), unique(org_id,id)
);
create table candidates (
  id uuid primary key default gen_random_uuid(), org_id uuid not null references organizations on delete cascade,
  name text not null, email text, phone text, role text not null default '', experience text not null default '',
  language text not null default 'English', synthetic boolean not null default false,
  created_at timestamptz not null default now(), unique(org_id,id), unique(org_id,phone),
  check(phone is null or phone ~ '^\+[1-9][0-9]{6,14}$')
);
create unique index candidates_email on candidates (org_id, lower(email)) where email is not null;
create table campaign_candidates (
  org_id uuid not null references organizations on delete cascade, campaign_id uuid not null, candidate_id uuid not null,
  created_at timestamptz not null default now(), primary key(campaign_id,candidate_id),
  foreign key(org_id,campaign_id) references campaigns(org_id,id) on delete cascade,
  foreign key(org_id,candidate_id) references candidates(org_id,id) on delete cascade
);
create table consent_records (
  id uuid primary key default gen_random_uuid(), org_id uuid not null references organizations on delete cascade,
  candidate_id uuid not null, actor_id uuid references profiles, phone text,
  contact_allowed boolean not null, adult_tester boolean not null default false,
  transcription_allowed boolean not null default false, source text not null,
  created_at timestamptz not null default now(),
  foreign key(org_id,candidate_id) references candidates(org_id,id) on delete cascade
);
create index consent_latest on consent_records(org_id,candidate_id,created_at desc,id desc);
create table resumes (
  id uuid primary key default gen_random_uuid(), org_id uuid not null references organizations on delete cascade,
  candidate_id uuid not null, filename text not null, content bytea, object_path text,
  status text not null default 'queued', created_at timestamptz not null default now(), unique(org_id,id),
  check ((content is null) <> (object_path is null)),
  foreign key(org_id,candidate_id) references candidates(org_id,id) on delete cascade
);
create table resume_extractions (
  resume_id uuid primary key, org_id uuid not null references organizations on delete cascade,
  claims jsonb not null, created_at timestamptz not null default now(),
  foreign key(org_id,resume_id) references resumes(org_id,id) on delete cascade
);
create table interview_plans (
  id uuid primary key default gen_random_uuid(), org_id uuid not null references organizations on delete cascade,
  campaign_id uuid not null, version int not null check(version > 0), approved_at timestamptz,
  approved_by uuid references profiles, configuration jsonb not null, created_at timestamptz not null default now(),
  unique(campaign_id,version), unique(org_id,id), unique(org_id,campaign_id,id),
  foreign key(org_id,campaign_id) references campaigns(org_id,id) on delete cascade
);
create table interview_questions (
  org_id uuid not null references organizations on delete cascade, plan_id uuid not null, question_id text not null,
  prompt text not null, criterion text not null, position int not null, primary key(plan_id,question_id),
  foreign key(org_id,plan_id) references interview_plans(org_id,id) on delete cascade
);
create table evaluation_rubrics (
  id uuid primary key default gen_random_uuid(), org_id uuid not null references organizations on delete cascade,
  plan_id uuid not null unique, criteria jsonb not null, created_at timestamptz not null default now(),
  foreign key(org_id,plan_id) references interview_plans(org_id,id) on delete cascade
);
create table interview_sessions (
  id uuid primary key default gen_random_uuid(), org_id uuid not null references organizations on delete cascade,
  campaign_id uuid not null, candidate_id uuid not null, plan_id uuid not null,
  state text not null default 'NOT_STARTED' check(state in ('NOT_STARTED','QUEUED','INITIATING','RINGING','CONNECTED',
    'CONSENT_PENDING','INTERVIEW_IN_PROGRESS','CALL_ENDED','TRANSCRIPT_PROCESSING','EVALUATION_IN_PROGRESS',
    'REPORT_READY','BUSY','NO_ANSWER','FAILED','CALLBACK_REQUESTED','CONSENT_DENIED','CONSENT_WITHDRAWN',
    'INCOMPLETE','WRONG_RECIPIENT','QUOTA_EXHAUSTED','CANCELLED','SUBMISSION_UNKNOWN')),
  provider text check(provider in ('simulated','bolna')), snapshot jsonb not null,
  approved_at timestamptz, approved_by uuid references profiles, created_at timestamptz not null default now(),
  unique(org_id,id), unique(campaign_id,candidate_id,plan_id),
  foreign key(org_id,candidate_id) references candidates(org_id,id) on delete cascade,
  foreign key(org_id,campaign_id,plan_id) references interview_plans(org_id,campaign_id,id) on delete cascade,
  foreign key(campaign_id,candidate_id) references campaign_candidates on delete cascade
);
create table call_attempts (
  id uuid primary key default gen_random_uuid(), org_id uuid not null references organizations on delete cascade,
  session_id uuid not null, attempt smallint not null default 1 check(attempt between 1 and 2),
  execution_id text unique, provider_status text, requested_by uuid references profiles, duration_seconds integer check(duration_seconds >= 0),
  created_at timestamptz not null default now(), unique(session_id,attempt), unique(org_id,id),
  foreign key(org_id,session_id) references interview_sessions(org_id,id) on delete cascade
);
create table call_events (
  id uuid primary key default gen_random_uuid(), org_id uuid not null references organizations on delete cascade,
  session_id uuid not null, state text not null, created_at timestamptz not null default now(),
  foreign key(org_id,session_id) references interview_sessions(org_id,id) on delete cascade
);
create table transcripts (
  id uuid primary key default gen_random_uuid(), org_id uuid not null references organizations on delete cascade,
  session_id uuid not null unique, original text not null, created_at timestamptz not null default now(), unique(org_id,id),
  foreign key(org_id,session_id) references interview_sessions(org_id,id) on delete cascade
);
create table transcript_segments (
  org_id uuid not null references organizations on delete cascade, transcript_id uuid not null,
  position int not null, speaker text not null check(speaker in ('scout','candidate','unknown')),
  body text not null, seconds numeric, uncertain boolean not null default false, primary key(transcript_id,position),
  foreign key(org_id,transcript_id) references transcripts(org_id,id) on delete cascade
);
create table candidate_answers (
  org_id uuid not null references organizations on delete cascade, session_id uuid not null,
  question_id text not null, segment_positions integer[] not null, primary key(session_id,question_id),
  foreign key(org_id,session_id) references interview_sessions(org_id,id) on delete cascade
);
create table evaluations (
  id uuid primary key default gen_random_uuid(), org_id uuid not null references organizations on delete cascade,
  session_id uuid not null unique, assessment jsonb not null, score numeric check(score between 0 and 100),
  coverage numeric not null check(coverage between 0 and 100), created_at timestamptz not null default now(), unique(org_id,id),
  foreign key(org_id,session_id) references interview_sessions(org_id,id) on delete cascade
);
create table evaluation_evidence (
  org_id uuid not null references organizations on delete cascade, evaluation_id uuid not null,
  criterion text not null, transcript_id uuid not null, position int not null, quote text not null,
  primary key(evaluation_id,criterion,position), foreign key(org_id,evaluation_id) references evaluations(org_id,id) on delete cascade,
  foreign key(org_id,transcript_id) references transcripts(org_id,id) on delete cascade,
  foreign key(transcript_id,position) references transcript_segments on delete cascade
);
create table candidate_reports (
  id uuid primary key default gen_random_uuid(), org_id uuid not null references organizations on delete cascade,
  session_id uuid not null unique, data jsonb not null, created_at timestamptz not null default now(), unique(org_id,id),
  foreign key(org_id,session_id) references interview_sessions(org_id,id) on delete cascade
);
create table recruiter_reviews (
  id uuid primary key default gen_random_uuid(), org_id uuid not null references organizations on delete cascade,
  report_id uuid not null, reviewer_id uuid not null references profiles, note text not null, score numeric check(score between 0 and 100),
  created_at timestamptz not null default now(), foreign key(org_id,report_id) references candidate_reports(org_id,id) on delete cascade
);
create table background_jobs (
  id uuid primary key default gen_random_uuid(), org_id uuid not null references organizations on delete cascade,
  candidate_id uuid, kind text not null, payload jsonb not null, dedupe text not null unique,
  state text not null default 'pending' check(state in ('pending','running','done','dead')),
  attempts int not null default 0, max_attempts int not null default 5,
  available_at timestamptz not null default now(), lease_until timestamptz, lease_token uuid, error text, result jsonb,
  created_at timestamptz not null default now(),
  foreign key(org_id,candidate_id) references candidates(org_id,id) on delete cascade
);
create index background_job_claim on background_jobs(state,available_at,lease_until);
create table provider_usage (
  id uuid primary key default gen_random_uuid(), org_id uuid not null references organizations on delete cascade,
  session_id uuid references interview_sessions on delete set null,
  attempt_id uuid unique references call_attempts on delete set null,
  provider text not null, reserved numeric not null check(reserved >= 0), actual numeric check(actual >= 0),
  currency text not null, created_at timestamptz not null default now()
);
create table webhook_events (
  id uuid primary key default gen_random_uuid(), org_id uuid not null references organizations on delete cascade,
  session_id uuid not null, execution_id text not null, provider_status text not null, digest text not null unique,
  created_at timestamptz not null default now(),
  foreign key(org_id,session_id) references interview_sessions(org_id,id) on delete cascade
);
create table audit_logs (
  id uuid primary key default gen_random_uuid(), org_id uuid not null references organizations on delete cascade,
  actor_id uuid references profiles, action text not null, entity_id uuid, created_at timestamptz not null default now()
);
create index audit_recent on audit_logs(org_id,created_at desc);
create index candidate_org on candidates(org_id,created_at desc);
create index reports_org on candidate_reports(org_id,created_at desc);
create index sessions_org_state on interview_sessions(org_id,state);
create index events_session on call_events(org_id,session_id,created_at);

-- FastAPI owns all writes. Supabase client roles have no direct access to sensitive tables.
do $$
declare table_name text;
begin
  foreach table_name in array array['organizations','organization_members','profiles','campaigns','candidates',
    'campaign_candidates','resumes','resume_extractions','interview_plans','interview_questions','evaluation_rubrics',
    'interview_sessions','call_attempts','call_events','transcripts','transcript_segments','candidate_answers','evaluations',
    'evaluation_evidence','candidate_reports','consent_records','background_jobs','provider_usage','webhook_events',
    'recruiter_reviews','audit_logs'] loop
      execute format('alter table public.%I enable row level security',table_name);
      execute format('revoke all on public.%I from public',table_name);
      if exists(select 1 from pg_roles where rolname='anon') then
        execute format('revoke all on public.%I from anon, authenticated',table_name);
      end if;
  end loop;
end $$;
commit;
