from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

Language = Literal["English", "Hindi", "Hinglish"]
CampaignStatus = Literal["draft", "approved", "active", "paused", "completed"]
Mode = Literal["simulated", "bolna"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Credentials(Input):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)


class Workspace(Input):
    name: str = Field(min_length=2, max_length=100)
    display_name: str = Field(min_length=2, max_length=100)


class Member(Input):
    user_id: UUID
    role: Literal["admin", "recruiter"] = "recruiter"


class CampaignSettings(Input):
    required_skills: list[str] = Field(default_factory=list, max_length=30)
    preferred_skills: list[str] = Field(default_factory=list, max_length=30)
    experience: str = Field("", max_length=200)
    vacancies: int = Field(1, ge=1, le=1000)
    salary: str = Field("", max_length=200)
    location: str = Field("", max_length=200)
    arrangement: Literal["On-site", "Hybrid", "Remote"] = "Hybrid"
    notice_period: str = Field("", max_length=200)
    language: Language = "English"
    duration: int = Field(5, ge=1, le=5)

    @field_validator("required_skills", "preferred_skills")
    @classmethod
    def skills(cls, values):
        if any(not v.strip() or len(v) > 64 for v in values):
            raise ValueError("Skills must contain 1 to 64 characters")
        return list(dict.fromkeys(v.strip() for v in values))


class Campaign(Input):
    title: str = Field(min_length=2, max_length=120)
    company: str = Field(min_length=2, max_length=120)
    description: str = Field(min_length=10, max_length=8000)
    settings: CampaignSettings = Field(default_factory=CampaignSettings)


class CampaignPatch(Input):
    title: str | None = Field(None, min_length=2, max_length=120)
    company: str | None = Field(None, min_length=2, max_length=120)
    description: str | None = Field(None, min_length=10, max_length=8000)
    settings: CampaignSettings | None = None
    status: CampaignStatus | None = None


class Candidate(Input):
    name: str = Field(min_length=2, max_length=120)
    email: str | None = Field(None, max_length=254)
    phone: str | None = Field(None, max_length=32)
    role: str = Field("", max_length=120)
    experience: str = Field("", max_length=120)
    language: Language = "English"
    synthetic: bool = False

    @field_validator("email")
    @classmethod
    def email_shape(cls, email):
        if email and (email.count("@") != 1 or any(c.isspace() for c in email) or "." not in email.split("@")[1]):
            raise ValueError("Invalid email address")
        return email.lower() if email else None


class Consent(Input):
    contact_allowed: bool
    adult_tester: bool = False
    transcription_allowed: bool = False
    source: str = Field(min_length=3, max_length=240)


class Assign(Input):
    campaign_id: UUID


class Generate(Input):
    campaign_id: UUID
    candidate_ids: list[UUID] = Field(min_length=1, max_length=30)


class RubricEdit(Input):
    id: Literal["technical", "practical", "problem", "role"]
    weight: int = Field(ge=1, le=97)
    anchors: list[str] = Field(min_length=4, max_length=4)

    @field_validator("anchors")
    @classmethod
    def anchors_have_content(cls, anchors):
        if any(not a.strip() or len(a) > 500 for a in anchors):
            raise ValueError("Each scoring anchor must contain 1 to 500 characters")
        return [a.strip() for a in anchors]


class QuestionEdit(Input):
    rubric: list[RubricEdit] | None = Field(None, min_length=4, max_length=4)
    prompts: list[str] = Field(min_length=5, max_length=7)

    @field_validator("rubric")
    @classmethod
    def rubric_totals(cls, criteria):
        if criteria is not None and (len({c.id for c in criteria}) != 4 or sum(c.weight for c in criteria) != 100):
            raise ValueError("Use four distinct criteria with weights totaling 100")
        return criteria

    @field_validator("prompts")
    @classmethod
    def check_prompts(cls, prompts):
        if any(not p.strip() or len(p) > 500 for p in prompts):
            raise ValueError("Questions must contain 1 to 500 characters")
        return [p.strip() for p in prompts]


class Start(Input):
    mode: Mode = "simulated"
    confirm_real_call: bool = False


class Batch(Start):
    interview_ids: list[UUID] = Field(min_length=1, max_length=3)


class Review(Input):
    note: str = Field(min_length=3, max_length=4000)
    score: float | None = Field(None, ge=0, le=100)
