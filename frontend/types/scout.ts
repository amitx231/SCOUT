export type Workspace = { id: string; name: string; role: string; display_name: string };
export type Me = { id: string; name: string; workspaces: Workspace[]; local_demo: boolean };
export type Campaign = {
  id: string; title: string; company: string; description: string; status: string; candidate_count?: number;
  settings: { required_skills?: string[]; preferred_skills?: string[]; duration?: number; language?: string; location?: string;
    arrangement?: string; experience?: string; salary?: string; vacancies?: number; notice_period?: string };
  candidates?: Candidate[]; plans?: { id: string; version: number; approved_at: string | null; configuration: { core: Question[] }; rubric: { id: string; label: string; weight: number; anchors: string[] }[] }[];
};
export type Candidate = {
  id: string; name: string; email?: string | null; phone?: string | null; role: string; experience: string;
  synthetic: boolean; language: string; contact_allowed?: boolean; resumes_ready?: number;
  consent?: { contact_allowed: boolean; adult_tester: boolean; transcription_allowed: boolean };
  resumes?: { id: string; filename: string; status: string; claims?: { skills?: string[]; source: string; text?: string } }[];
  interviews?: { id: string; state: string; approved_at?: string; title: string; plan: Plan; report_id?: string; version: number }[];
};
export type Question = { id: string; prompt: string; criterion: string; expected: string };
export type Plan = { core: Question[]; personal: Question[]; minutes: number; comparison: { matching_skills: string[]; unconfirmed_skills: string[] } };
export type Segment = { position: number; speaker: string; body: string; seconds: number | null; uncertain: boolean };
export type Assessment = { id: string; label: string; score: number | null; weight: number; rationale: string;
  evidence: { position: number; quote: string; question_id: string }[]; strengths: string[]; missing: string[] };
export type Report = {
  id: string; candidate_id: string; name: string; title: string; state: string; provider: string; version: number; score: number | null;
  coverage: number; override: number | null; created_at: string; reviewed_at?: string;
  data?: { duration_seconds: number; plan: Plan; resume: { skills?: string[]; experience?: string[]; projects?: string[] };
    eligibility: string[]; unanswered: string[]; follow_up: string[]; candidate: { experience_claim: string; role: string } };
  assessment?: Assessment[]; transcript?: { segments: Segment[]; answers: Record<string, number[]> };
  reviews?: { id: string; note: string; name: string; score: number | null; created_at: string }[];
};
export type Call = {
  id: string; candidate_id: string; name: string; title: string; state: string; provider: string | null; approved_at?: string;
  provider_status?: string; duration_seconds?: number | null; created_at: string;
};
export type Activity = { id: string; action: string; actor?: string | null; created_at: string };
export type Stats = { candidates: number; active_campaigns: number; pending_interviews: number; completed_interviews: number;
  attention: number; awaiting_review: number; trend: { day: string; completed: number; simulated: number }[] };
export type Provider = { default: string; real_calls_enabled: boolean; simulated: string; bolna: string; wallet: number | null };
export type Usage = { actual: number | null; reserved: number; reservations: number; active: number; max_concurrent: number;
  estimated_per_call: number | null; configured_trial_cap: number | null };
export type Ranking = {
  version: number; versions: number[];
  candidates: { candidate_id: string; name: string; score: number | null; override: number | null; rank: number | null;
    coverage: number | null; state: string | null; assessment: Assessment[] | null; created_at: string | null;
    report_id: string | null; reviewed_at: string | null }[];
};
