from enum import StrEnum


class State(StrEnum):
    NOT_STARTED = "NOT_STARTED"
    QUEUED = "QUEUED"
    INITIATING = "INITIATING"
    RINGING = "RINGING"
    CONNECTED = "CONNECTED"
    CONSENT_PENDING = "CONSENT_PENDING"
    INTERVIEW_IN_PROGRESS = "INTERVIEW_IN_PROGRESS"
    CALL_ENDED = "CALL_ENDED"
    TRANSCRIPT_PROCESSING = "TRANSCRIPT_PROCESSING"
    EVALUATION_IN_PROGRESS = "EVALUATION_IN_PROGRESS"
    REPORT_READY = "REPORT_READY"
    BUSY = "BUSY"
    NO_ANSWER = "NO_ANSWER"
    FAILED = "FAILED"
    CALLBACK_REQUESTED = "CALLBACK_REQUESTED"
    CONSENT_DENIED = "CONSENT_DENIED"
    CONSENT_WITHDRAWN = "CONSENT_WITHDRAWN"
    INCOMPLETE = "INCOMPLETE"
    WRONG_RECIPIENT = "WRONG_RECIPIENT"
    QUOTA_EXHAUSTED = "QUOTA_EXHAUSTED"
    CANCELLED = "CANCELLED"
    SUBMISSION_UNKNOWN = "SUBMISSION_UNKNOWN"


TERMINAL = {State.REPORT_READY, State.BUSY, State.NO_ANSWER, State.FAILED, State.CALLBACK_REQUESTED,
            State.CONSENT_DENIED, State.CONSENT_WITHDRAWN, State.INCOMPLETE, State.WRONG_RECIPIENT,
            State.QUOTA_EXHAUSTED, State.CANCELLED}
PROVIDER_ACTIVE = {State.INITIATING, State.RINGING, State.CONNECTED, State.CONSENT_PENDING,
                   State.INTERVIEW_IN_PROGRESS, State.CALL_ENDED, State.SUBMISSION_UNKNOWN}
CALL_FAILURE = {State.BUSY, State.NO_ANSWER, State.FAILED, State.CALLBACK_REQUESTED, State.CONSENT_DENIED,
                State.CONSENT_WITHDRAWN, State.WRONG_RECIPIENT, State.INCOMPLETE, State.CANCELLED, State.QUOTA_EXHAUSTED}
TRANSITIONS = {
    State.NOT_STARTED: {State.QUEUED, State.CANCELLED},
    State.BUSY: {State.QUEUED},
    State.NO_ANSWER: {State.QUEUED},
    State.QUEUED: {State.INITIATING, State.CANCELLED, State.FAILED, State.QUOTA_EXHAUSTED},
    State.INITIATING: {State.RINGING, State.CONNECTED, State.CALL_ENDED, State.TRANSCRIPT_PROCESSING,
                       State.QUOTA_EXHAUSTED, State.SUBMISSION_UNKNOWN} | CALL_FAILURE,
    State.RINGING: {State.CONNECTED, State.CALL_ENDED, State.TRANSCRIPT_PROCESSING, State.SUBMISSION_UNKNOWN} | CALL_FAILURE,
    State.CONNECTED: {State.CONSENT_PENDING, State.CALL_ENDED, State.TRANSCRIPT_PROCESSING, State.SUBMISSION_UNKNOWN} | CALL_FAILURE,
    State.CONSENT_PENDING: {State.INTERVIEW_IN_PROGRESS, State.CALL_ENDED} | CALL_FAILURE,
    State.INTERVIEW_IN_PROGRESS: {State.CALL_ENDED, State.TRANSCRIPT_PROCESSING} | CALL_FAILURE,
    State.CALL_ENDED: {State.TRANSCRIPT_PROCESSING, State.SUBMISSION_UNKNOWN} | CALL_FAILURE,
    State.SUBMISSION_UNKNOWN: {State.RINGING, State.CONNECTED, State.CALL_ENDED, State.TRANSCRIPT_PROCESSING} | CALL_FAILURE,
    State.TRANSCRIPT_PROCESSING: {State.EVALUATION_IN_PROGRESS, State.INCOMPLETE, State.CONSENT_WITHDRAWN},
    State.EVALUATION_IN_PROGRESS: {State.REPORT_READY, State.INCOMPLETE, State.CONSENT_WITHDRAWN},
}


def can_transition(previous, target):
    return target in TRANSITIONS.get(previous, set())


async def transition(db, org, session_id, target):
    row = await db.fetchrow(
        "select state from interview_sessions where org_id=$1 and id=$2 for update", org, session_id,
    )
    if not row or not can_transition(row["state"], target):
        return False
    await db.execute("update interview_sessions set state=$3 where org_id=$1 and id=$2", org, session_id, target)
    await db.execute("insert into call_events(org_id,session_id,state) values($1,$2,$3)", org, session_id, target)
    return True
