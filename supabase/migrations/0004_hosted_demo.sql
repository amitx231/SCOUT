begin;
create table scout_demo_workspaces (
  org_id uuid primary key references organizations on delete cascade,
  user_id uuid not null unique references profiles on delete cascade,
  expires_at timestamptz not null
);
create index scout_demo_expiry on scout_demo_workspaces(expires_at);
alter table scout_demo_workspaces enable row level security;
revoke all on scout_demo_workspaces from public;
do $$
begin
  if exists(select 1 from pg_roles where rolname='anon')
    and exists(select 1 from pg_roles where rolname='authenticated') then
    revoke all on scout_demo_workspaces from anon, authenticated;
    create policy scout_api_only on scout_demo_workspaces as restrictive for all to anon, authenticated
      using(false) with check(false);
  end if;
end $$;
commit;
