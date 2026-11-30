from app.services.resumes import SKILLS, compare_claims

RUBRIC = [
    {"id": "technical", "label": "Technical knowledge", "weight": 40, "anchors": [
        "Incorrect or irrelevant explanation with direct evidence", "Identifies a relevant concept with gaps",
        "Explains concepts and constraints accurately", "Explains tradeoffs and failure modes accurately"]},
    {"id": "practical", "label": "Practical implementation", "weight": 25, "anchors": [
        "Cannot describe a relevant implementation despite answering", "Names a task without concrete implementation",
        "Describes specific implementation and ownership", "Explains implementation, verification and observed result"]},
    {"id": "problem", "label": "Problem-solving", "weight": 25, "anchors": [
        "Gives an unsupported approach despite answering", "Suggests one plausible step", "Gives a reasoned diagnostic plan",
        "Prioritizes hypotheses and explains how to measure outcomes"]},
    {"id": "role", "label": "Role understanding", "weight": 10, "anchors": [
        "Shows a clear role-relevant misconception", "Recognizes basic responsibilities",
        "Explains a relevant teamwork or ownership practice", "Explains ownership, handoff and outcomes with an example"]},
]


def core_plan(campaign):
    required = campaign["settings"].get("required_skills", [])
    backend = any(skill.casefold() in {"fastapi", "postgresql", "python"} for skill in required)
    items = [
        ("technical", "How can a blocking database query affect an async FastAPI endpoint?" if backend else
         "Explain a core technical concept you use in this role and a common failure mode."),
        ("practical", "Describe a service or project you implemented. What did you personally build and how did you verify it?"),
        ("problem", "A release causes a sudden increase in errors. How would you diagnose it and confirm a fix?"),
        ("technical", "How would you test a FastAPI endpoint that uses an injected database dependency?" if backend else
         "How would you test the quality and reliability of a key deliverable in this role?"),
        ("role", "How do you communicate risks and hand off work to teammates when a deadline is tight?"),
        ("eligibility", "What is your current notice period and what are your salary expectations?"),
    ]
    return make_questions(items)


def make_questions(items, prefix="q"):
    return [{"id": f"{prefix}{i}", "criterion": criterion, "prompt": prompt,
             "expected": "Seek a specific, verifiable example or concrete explanation."}
            for i, (criterion, prompt) in enumerate(items, 1)]


def personalize(campaign, claims, core):
    required = campaign["settings"].get("required_skills", [])
    safe_skills = [s for s in claims.get("skills", []) if s in SKILLS]
    if "FastAPI" in safe_skills:
        first = "Describe a FastAPI project from your resume. How did you use dependency injection or asynchronous I/O?"
    elif safe_skills:
        first = f"Describe how you applied {safe_skills[0]} in a project you mention on your resume."
    else:
        first = "Choose an example from your resume and explain your specific contribution."
    return {
        "core": core,
        "personal": make_questions([("practical", first),
                                     ("problem", "What implementation constraint did you encounter, and how did you test your solution?")], "r"),
        "comparison": compare_claims(claims, required),
        "opening": "Identify yourself as Scout, an AI recruitment assistant. Verify the intended recipient and their availability.",
        "consent": "Ask permission to transcribe and process answers. Stop upon refusal or withdrawal.",
        "follow_up": "Probe concrete tradeoffs, verification and personal contribution. Ask one question at a time.",
        "closing": "Thank the candidate and explain that a human recruiter will review the interview.",
        "minutes": campaign["settings"].get("duration", 5),
    }


async def store_plan(db, org, campaign, core, version, rubric=None):
    plan = await db.fetchrow(
        """insert into interview_plans(org_id,campaign_id,version,configuration) values($1,$2,$3,$4)
           returning *""", org, campaign, version, {"core": core},
    )
    await db.executemany(
        "insert into interview_questions(org_id,plan_id,question_id,prompt,criterion,position) values($1,$2,$3,$4,$5,$6)",
        [(org, plan["id"], q["id"], q["prompt"], q["criterion"], n) for n, q in enumerate(core, 1)],
    )
    await db.execute("insert into evaluation_rubrics(org_id,plan_id,criteria) values($1,$2,$3)", org, plan["id"], rubric or RUBRIC)
    return plan


async def generate_sessions(db, campaign, candidate_ids):
    org = campaign["org_id"]
    plan = await db.fetchrow(
        "select * from interview_plans where org_id=$1 and campaign_id=$2 order by version desc limit 1",
        org, campaign["id"],
    )
    if not plan:
        plan = await store_plan(db, org, campaign["id"], core_plan(campaign), 1)
    rubric = await db.fetchval("select criteria from evaluation_rubrics where org_id=$1 and plan_id=$2", org, plan["id"])
    sessions = []
    for candidate in dict.fromkeys(candidate_ids):
        claims = await db.fetchval(
            """select x.claims from resumes r join resume_extractions x on x.resume_id=r.id
               where r.org_id=$1 and r.candidate_id=$2 order by r.created_at desc limit 1""", org, candidate,
        ) or {}
        snapshot = {"plan": personalize(campaign, claims, plan["configuration"]["core"]), "rubric": rubric,
                    "resume": {k: v for k, v in claims.items() if k != "text"}}
        row = await db.fetchrow(
            """insert into interview_sessions(org_id,campaign_id,candidate_id,plan_id,snapshot)
               values($1,$2,$3,$4,$5) on conflict(campaign_id,candidate_id,plan_id) do update
               set snapshot=case when interview_sessions.state='NOT_STARTED' and interview_sessions.approved_at is null
                   then excluded.snapshot else interview_sessions.snapshot end returning *""",
            org, campaign["id"], candidate, plan["id"], snapshot,
        )
        sessions.append(dict(row))
    return sessions
