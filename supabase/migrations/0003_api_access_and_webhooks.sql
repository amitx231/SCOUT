begin;
alter table webhook_events alter column org_id drop not null;
alter table webhook_events alter column session_id drop not null;
alter table webhook_events add constraint webhook_mapping_pair
  check ((org_id is null) = (session_id is null));
create index webhook_unmapped_execution on webhook_events(execution_id) where session_id is null;

do $$
declare name text;
begin
  if exists(select 1 from pg_roles where rolname='anon')
    and exists(select 1 from pg_roles where rolname='authenticated') then
    foreach name in array array['organizations','organization_members','profiles','campaigns','candidates',
      'campaign_candidates','resumes','resume_extractions','interview_plans','interview_questions','evaluation_rubrics',
      'interview_sessions','call_attempts','call_events','transcripts','transcript_segments','candidate_answers',
      'evaluations','evaluation_evidence','candidate_reports','consent_records','background_jobs','provider_usage',
      'webhook_events','recruiter_reviews','audit_logs','scout_rate_limits'] loop
        execute format(
          'create policy scout_api_only on public.%I as restrictive for all to anon, authenticated using(false) with check(false)',
          name
        );
    end loop;
    if to_regclass('storage.objects') is not null then
      execute $policy$create policy scout_private_resumes on storage.objects as restrictive
        for all to anon, authenticated
        using(bucket_id <> 'scout-resumes') with check(bucket_id <> 'scout-resumes')$policy$;
    end if;
  end if;
end $$;
commit;
