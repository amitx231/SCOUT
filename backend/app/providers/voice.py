import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from uuid import UUID

import httpx

from app.core.config import settings
from app.models.states import State


@dataclass(frozen=True)
class Capabilities:
    telephone: bool
    webhook: bool
    live_transcript: bool
    recording: bool
    cancellation: bool
    usage: bool


@dataclass
class Result:
    state: State | None
    provider_status: str
    transcript: str = ""
    duration: int | None = None
    actual: Decimal | None = None
    recording_detected: bool = False
    context_session: str | None = None
    recipient: str | None = None


class VoiceProvider(ABC):
    capabilities: Capabilities

    @abstractmethod
    async def initiate_call(self, session):
        pass

    @abstractmethod
    async def get_call_result(self, execution, session):
        pass

    async def get_call_status(self, execution, session):
        return (await self.get_call_result(execution, session)).state

    async def get_transcript(self, execution, session):
        return (await self.get_call_result(execution, session)).transcript

    async def cancel_pending(self, execution):
        raise ValueError("Cancellation capability unavailable")

    async def get_recording(self, execution, session):
        return None

    def normalize_webhook_event(self, payload):
        raise ValueError("Webhook capability unavailable")

    async def get_usage(self):
        return None


BOLNA_STATES = {
    "ringing": State.RINGING, "in-progress": State.CONNECTED, "call-disconnected": State.CALL_ENDED,
    "completed": State.TRANSCRIPT_PROCESSING, "failed": State.FAILED, "busy": State.BUSY,
    "no-answer": State.NO_ANSWER, "canceled": State.CANCELLED, "stopped": State.CANCELLED, "error": State.FAILED,
    "balance-low": State.QUOTA_EXHAUSTED,
}


class BolnaProvider(VoiceProvider):
    capabilities = Capabilities(True, True, False, False, True, True)

    def __init__(self, transport=None):
        self.transport = transport

    async def request(self, method, path, payload=None):
        async with httpx.AsyncClient(
            base_url="https://api.bolna.ai", timeout=10, transport=self.transport,
            headers={"Authorization": f"Bearer {settings.bolna_api_key}"},
        ) as client:
            response = await client.request(method, path, json=payload)
            response.raise_for_status()
            data = response.json()
        if not isinstance(data, dict):
            raise ValueError("Invalid Bolna response")
        return data

    async def initiate_call(self, session):
        plan = session["snapshot"]["plan"]
        questions = "\n".join(f'[{q["id"]}] {q["prompt"]}' for q in plan["core"] + plan["personal"])
        data = await self.request("POST", "/call", {
            "agent_id": settings.bolna_agent_id,
            "recipient_phone_number": session["phone"],
            "agent_version_id": settings.bolna_agent_version_id,
            "user_data": {"scout_session_id": str(session["id"]), "candidate_alias": session["name"],
                          "role_title": session["title"], "company_name": session["company"],
                          "interview_language": session["language"], "approved_questions": questions},
        })
        return str(UUID(data["execution_id"]))

    async def get_usage(self):
        return await self.request("GET", "/user/me")

    async def verify_agent(self):
        agent = UUID(settings.bolna_agent_id)
        version = UUID(settings.bolna_agent_version_id)
        data = await self.request("GET", f"/v2/agent/{agent}/versions/{version}")
        config = data.get("agent_config", data)
        tasks = config.get("tasks", [])
        conversation = [task for task in tasks if task.get("task_type") == "conversation"]
        if len(conversation) != 1:
            return False
        cap = conversation[0].get("task_config", {}).get("call_terminate")
        return type(cap) in (int, float) and 0 < cap <= settings.bolna_verified_duration_seconds

    async def cancel_pending(self, execution):
        return await self.request("POST", f"/call/{UUID(execution)}/stop")


    def normalize_webhook_event(self, payload):
        execution = str(UUID(payload.get("id") or payload.get("execution_id") or ""))
        status = payload.get("status", "")
        if not isinstance(status, str) or not re.fullmatch(r"[a-z][a-z-]{0,39}", status):
            raise ValueError("Invalid provider status")
        return execution, status

    async def get_call_result(self, execution, session):
        data = await self.request("GET", f"/executions/{UUID(execution)}")
        result_id, status = self.normalize_webhook_event(data)
        if result_id != execution or str(data.get("agent_id")) != settings.bolna_agent_id:
            raise ValueError("Execution does not match Scout's agent")
        state = BOLNA_STATES.get(status)
        done = state is not None and state not in {State.RINGING, State.CONNECTED, State.CALL_ENDED}
        reason = data.get("termination_reason")
        if done:
            if reason in {"no_answer", "dial_timeout", "voicemail_reached"} or data.get("answered_by_voice_mail") is True:
                state = State.NO_ANSWER
            elif reason == "busy":
                state = State.BUSY
            elif reason in {"insufficient_balance", "provider_account_balance"}:
                state = State.QUOTA_EXHAUSTED
            elif reason in {"invalid_number", "number_blocked", "number_unreachable", "network_error",
                            "account_suspended", "rate_limited"}:
                state = State.FAILED
            elif state == State.TRANSCRIPT_PROCESSING:
                extraction = (data.get("extracted_data") or {}).get("Scout", {})
                outcome = extraction.get("Trial outcome") or {}
                if outcome.get("status") == "completed":
                    state = {
                        "wrong_recipient": State.WRONG_RECIPIENT, "callback_requested": State.CALLBACK_REQUESTED,
                        "consent_denied": State.CONSENT_DENIED, "consent_withdrawn": State.CONSENT_WITHDRAWN,
                    }.get(outcome.get("objective"), state)
        duration = data.get("conversation_duration")
        telephony = data.get("telephony_data") or {}
        context = data.get("context_details") or {}
        recipient_data = context.get("recipient_data") or {}
        transcript = data.get("transcript")
        actual = None
        if done:
            cents = (data.get("cost_breakdown") or {}).get("total_cost_to_deduct")
            try:
                if cents is not None:
                    amount = Decimal(str(cents)) / 100
                    if amount.is_finite() and amount >= 0:
                        actual = amount
            except (ValueError, InvalidOperation):
                pass
        return Result(
            state, status, transcript[:100000] if state == State.TRANSCRIPT_PROCESSING and isinstance(transcript, str) else "",
            int(duration) if done and isinstance(duration, (float, int)) and 0 <= duration < 86400 else None,
            actual=actual, recording_detected=bool(data.get("recording_url") or telephony.get("recording_url")),
            context_session=recipient_data.get("scout_session_id") or context.get("scout_session_id"),
            recipient=data.get("user_number") or telephony.get("to_number"),
        )


CONSENT_PROMPT = "Do you consent to transcription and processing of your interview answers?"
CONSENT_RESPONSE = "I consent"
CONSENT_HINDI_PROMPT = "क्या आप अपने इंटरव्यू के जवाबों की ट्रांसक्रिप्शन और प्रोसेसिंग के लिए सहमति देते हैं?"
CONSENT_HINDI_RESPONSE = "मैं सहमति देता हूँ"
CONSENT_HINDI_RESPONSE_F = "मैं सहमति देती हूँ"
SIMULATED_ANSWERS = {
    "q1": "A synchronous query blocks the event loop while waiting for I/O. I use an async driver and a bounded connection pool.",
    "q2": "I built a Python API for job intake and used integration tests against PostgreSQL to verify transaction rollback.",
    "q3": "I would compare the old and new release metrics, inspect error traces, roll back if needed, then test the fix under representative traffic.",
    "q4": "I override the FastAPI dependency with a test database session and exercise HTTP behavior with a test client.",
    "q5": "I flag the impact and owner in the team channel, document the handoff and agree on follow-up with the next owner.",
    "q6": "I have a 30-day notice period. I'd discuss the salary range with the recruiter.",
    "r1": "I built the endpoint and added integration checks for valid and invalid requests.",
    "r2": "I had to limit connection use. I tested with parallel requests and monitored pool utilization.",
}


class SimulatedVoiceProvider(VoiceProvider):
    capabilities = Capabilities(False, False, False, False, False, False)

    async def initiate_call(self, session):
        return f'sim-{session["id"]}'

    async def get_call_result(self, execution, session):
        plan = session["snapshot"]["plan"]
        parts = [f"assistant: {CONSENT_PROMPT}", f"user: {CONSENT_RESPONSE}"]
        profile = sum(ord(ch) for ch in session["name"]) % 3
        for question in plan["core"] + plan["personal"]:
            question_id = question["id"]
            answer = SIMULATED_ANSWERS.get(question_id, "I would like to discuss this in a follow-up.")
            if profile == 1 and question_id == "q3":
                answer = "I would read the error messages and ask a teammate to review the release."
            if profile == 2 and question_id in {"q1", "q4"}:
                answer = "I would check the team's existing implementation and write a test for the endpoint."
            parts.extend([f'assistant: [{question_id}] {question["prompt"]}', f"user: {answer}"])
        return Result(State.TRANSCRIPT_PROCESSING, "simulated-completed", "\n".join(parts),
                      95 + profile * 12, Decimal("0"))


def provider(mode):
    return BolnaProvider() if mode == "bolna" else SimulatedVoiceProvider()
