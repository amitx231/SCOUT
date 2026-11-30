insert into organizations(id,name) values ('10000000-0000-4000-8000-000000000001','Talent Studio') on conflict do nothing;
insert into profiles(id,name) values ('10000000-0000-4000-8000-000000000002','Alex Morgan') on conflict do nothing;
insert into organization_members(org_id,user_id,role)
values('10000000-0000-4000-8000-000000000001','10000000-0000-4000-8000-000000000002','admin') on conflict do nothing;
insert into campaigns(id,org_id,title,company,description,settings,status)
values
('10000000-0000-4000-8000-000000000003','10000000-0000-4000-8000-000000000001','Backend Developer','Talent Studio','Build reliable API services and own performance, testing and observability.',
 '{"required_skills":["Python","FastAPI","PostgreSQL"],"preferred_skills":["Docker"],"language":"English","duration":5,"location":"Bengaluru","arrangement":"Hybrid","vacancies":2}', 'draft'),
('10000000-0000-4000-8000-000000000004','10000000-0000-4000-8000-000000000001','Product Designer','Talent Studio','Design and test accessible product workflows.','{"required_skills":["Figma"],"language":"English","duration":5}', 'draft')
on conflict do nothing;
insert into candidates(id,org_id,name,email,role,experience,language,synthetic)
select id::uuid,'10000000-0000-4000-8000-000000000001',name,email,'Backend Developer',exp,lang,true
from (values
('10000000-0000-4000-8000-000000000011','Priya Sharma','priya@example.invalid','5 years','English'),
('10000000-0000-4000-8000-000000000012','Arjun Mehta','arjun@example.invalid','4 years','Hinglish'),
('10000000-0000-4000-8000-000000000013','Neha Patel','neha@example.invalid','3 years','Hindi'),
('10000000-0000-4000-8000-000000000014','Vikram Rao','vikram@example.invalid','6 years','English'),
('10000000-0000-4000-8000-000000000015','Ananya Gupta','ananya@example.invalid','2 years','English')
) as seed(id,name,email,exp,lang) on conflict do nothing;
insert into campaign_candidates(org_id,campaign_id,candidate_id)
select org_id,'10000000-0000-4000-8000-000000000003',id from candidates
where id::text between '10000000-0000-4000-8000-000000000011' and '10000000-0000-4000-8000-000000000015'
on conflict do nothing;
