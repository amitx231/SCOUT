do $$
begin
  if to_regclass('storage.buckets') is not null then
    insert into storage.buckets(id,name,public,file_size_limit,allowed_mime_types)
    values('scout-resumes','scout-resumes',false,8388608,
      array['application/pdf','application/vnd.openxmlformats-officedocument.wordprocessingml.document'])
    on conflict(id) do nothing;
  end if;
end $$;

create table scout_rate_limits (
  scope text not null, minute timestamptz not null, hits int not null default 1,
  primary key(scope,minute)
);
alter table scout_rate_limits enable row level security;
revoke all on scout_rate_limits from public;
do $$
begin
  if exists(select 1 from pg_roles where rolname='anon') then
    revoke all on scout_rate_limits from anon, authenticated;
  end if;
end $$;
