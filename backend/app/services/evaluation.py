import re
from collections import defaultdict
from decimal import Decimal
from itertools import pairwise
from typing import Literal

from pydantic import BaseModel, Field

from app.providers.voice import (
    CONSENT_HINDI_PROMPT,
    CONSENT_HINDI_RESPONSE,
    CONSENT_HINDI_RESPONSE_F,
    CONSENT_PROMPT,
    CONSENT_RESPONSE,
)

SPEAKERS = {"assistant": "scout", "agent": "scout", "scout": "scout",
            "user": "candidate", "human": "candidate", "candidate": "candidate"}
TURN = re.compile(r"^(assistant|agent|scout|user|human|candidate):\s*(.*)$", re.I)
WITHDRAWAL = re.compile(r"withdraw.*consent|stop (?:the )?(?:recording|transcription|interview)|"
                        r"do not (?:record|transcribe|retain)|don't (?:record|transcribe|retain)|सहमति वापस|बंद करो", re.I)
UNCERTAIN = re.compile(r"\[(?:inaudible|unclear|unintelligible|overlap)\]", re.I)


def normalize_transcript(raw):
    segments = []
    for line in raw.splitlines():
        match = TURN.match(line)
        if match:
            segments.append({"speaker": SPEAKERS[match[1].lower()], "body": match[2], "seconds": None})
        elif line.strip():
            if segments:
                segments[-1]["body"] += "\n" + line
            else:
                segments.append({"speaker": "unknown", "body": line, "seconds": None})
    return [{**line, "position": i, "uncertain": line["speaker"] == "unknown" or bool(UNCERTAIN.search(line["body"]))}
            for i, line in enumerate(segments, 1)]


def consent_boundary(segments):
    if any(WITHDRAWAL.search(s["body"]) for s in segments if s["speaker"] == "candidate"):
        return "withdrawn", 0
    prompts = (CONSENT_PROMPT.casefold(), CONSENT_HINDI_PROMPT.casefold())
    accepted = {text.casefold() for text in (CONSENT_RESPONSE, CONSENT_HINDI_RESPONSE, CONSENT_HINDI_RESPONSE_F)}
    for ask, answer in pairwise(segments):
        if (ask["speaker"] == "scout" and any(prompt in ask["body"].casefold() for prompt in prompts)
                and answer["speaker"] == "candidate" and not answer["uncertain"]):
            phrase = answer["body"].strip(" .!।").casefold()
            if phrase in accepted:
                return "granted", answer["position"]
            if phrase in {"no", "i do not consent", "i don't consent", "नहीं", "मैं सहमत नहीं हूँ"}:
                return "denied", 0
    return "missing", 0


def match_answers(segments, questions):
    matches = defaultdict(list)
    current = None
    for line in segments:
        if line["speaker"] == "scout":
            text = line["body"].casefold()
            match = next((q["id"] for q in questions if f'[{q["id"]}]' in text
                          or q["prompt"].casefold().strip("?") in text), None)
            if not match and re.search(r"(?:thank you for your time|this concludes|end of the interview)", text):
                current = None
            else:
                current = match or current
        elif line["speaker"] == "candidate" and current:
            matches[current].append(line)
    return dict(matches)


class Quote(BaseModel):
    question_id: str
    position: int
    quote: str = Field(min_length=1, max_length=2500)


class Criterion(BaseModel):
    id: Literal["technical", "practical", "problem", "role"]
    score: int | None = Field(None, ge=0, le=100)
    evidence: list[Quote] = Field(default_factory=list, max_length=15)
    rationale: str = Field(max_length=2000)
    strengths: list[str] = Field(default_factory=list, max_length=10)
    missing: list[str] = Field(default_factory=list, max_length=10)


class Assessment(BaseModel):
    criteria: list[Criterion] = Field(max_length=4)


def validated_assessment(proposed, rubric, core, answers):
    question_types = {q["id"]: q["criterion"] for q in core}
    rows = []
    weighted = Decimal(0)
    weights = Decimal(0)
    for rule in rubric:
        item = next((c for c in proposed.criteria if c.id == rule["id"]), None)
        evidence = []
        if item:
            for quote in item.evidence:
                if question_types.get(quote.question_id) != rule["id"]:
                    continue
                if any(
                    line["position"] == quote.position and not line["uncertain"] and quote.quote.strip()
                    and quote.quote in line["body"] for line in answers.get(quote.question_id, [])
                ) and not any(e.position == quote.position for e in evidence):
                    evidence.append(quote)
        score = item.score if item and evidence else None
        if score is not None:
            weighted += Decimal(score) * rule["weight"]
            weights += rule["weight"]
        rows.append({**rule, "score": score, "evidence": [e.model_dump() for e in evidence],
                     "rationale": item.rationale if evidence else "Insufficient evidence",
                     "strengths": item.strengths if evidence else [],
                     "missing": item.missing if evidence else ["A scored answer with a validated transcript quote"],
                     "requires_human_review": True})
    required = [q["id"] for q in core if q["criterion"] != "eligibility"]
    covered = {q for q in required if any(not segment["uncertain"] for segment in answers.get(q, []))}
    total = (weighted / 100).quantize(Decimal("0.01")) if weights == 100 and len(covered) == len(required) else None
    return rows, total, Decimal(round(100 * len(covered) / max(len(required), 1), 2))


def fixture_assessment(core, answers):
    criteria = []
    for category in ("technical", "practical", "problem", "role"):
        evidence = [Quote(question_id=question["id"], position=line["position"], quote=line["body"][:2500])
                    for question in core if question["criterion"] == category
                    for line in answers.get(question["id"], [])[:1] if line["body"]]
        score = {"technical": 89, "practical": 84, "problem": 86, "role": 80}[category]
        if any("team's existing implementation" in quote.quote or "ask a teammate" in quote.quote for quote in evidence):
            score -= 20
        criteria.append(Criterion(id=category, score=score if evidence else None, evidence=evidence,
                                  rationale="Scripted simulation assessment of the cited answer.",
                                  strengths=["Provided a role-relevant example"] if evidence else []))
    return Assessment(criteria=criteria)
