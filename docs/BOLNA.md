# Bolna telephone trial

Scout calls through a pinned Bolna agent version with a provider-managed telephony, transcription, conversation and speech pipeline. The adapter has mock coverage. A real call requires a configured eligible account, a consenting verified tester and a recruiter explicitly queuing the call.

## Confirm the account and telephony

1. Open [Bolna](https://platform.bolna.ai/) and confirm that the account still has bonus trial funds, access to shared outbound Indian telephony, and no payment method, automatic top-up, paid add-on, subscription or purchased number. Bolna documents verified recipients, up to two concurrent trial calls and $5 of new-account credits. Account eligibility and available routes can differ. Verify the account in use. [Outbound trial details](https://www.bolna.ai/ai-outbound-calling)
2. In **User Profile → Verified Numbers**, verify the consenting adult tester's actual +91 mobile. Use a fictional profile and alias. Obtain advance permission for the trial and disclose that Bolna processes telephone audio and may retain transcripts under its account terms. Use an approved shared Indian route from your trial. Scout omits `from_phone_number` so Bolna uses the configured default route. The explicit caller-number parameter is documented for purchased numbers. If a shared number is unavailable through your account's API, retain simulation mode. [Make a call](https://www.bolna.ai/docs/api-reference/calls/make)
3. Confirm monetary units from the dashboard against authenticated `GET /user/me`. Scout expects an available USD wallet amount and reads the documented concurrency values on every call. Confirm an upper cost per billing increment and any fixed costs for the exact shared route and all platform, TTS, STT, LLM, telephony and extraction charges. Use the actual verified maximum rather than the advertised entry rate. [User info](https://www.bolna.ai/docs/api-reference/user/info) · [Cost per call](https://www.bolna.ai/docs/pricing/call-pricing)

## Configure the agent

1. Create a dedicated conversation agent and API key in **Developers → API Keys**. Give it the prompt in [scout-voice.md](../backend/app/prompts/scout-voice.md). Use a generic welcome message such as “Hello, this is Scout, an AI recruitment assistant. Is this a good time to speak?” Let the prompt perform recipient verification before discussing application information.
2. In the provider's audio settings, choose trial-eligible bundled LLM, STT and voice models. Choose a single multilingual voice where available. Enable Hindi and English and configure automatic switching if supported by the selected voice and transcriber. Match actual account model availability and cost in **Preferred models**. Set conversational interruption handling, retain default thinking pauses initially, enable voicemail detection, configure silence timeout and enable the end-call tool. [Agent setup](https://www.bolna.ai/docs/agent-setup/overview) · [Preferred models](https://www.bolna.ai/docs/pricing/preferred-models)
3. Use a maximum call duration of five minutes or less and set provider calling hours compatible with 09:00–19:00 Asia/Kolkata. Switch off provider retries, transfers, call summary, additional tools and chargeable extractions unless explicitly accounted for in the reservation. If the account supports Extractions and their cost is covered, the optional `Scout` category with objective extraction `Trial outcome` can return `wrong_recipient`, `callback_requested`, `consent_denied` or `consent_withdrawn`. Scout also checks the transcript consent exchange and screens for withdrawal independently. [Call settings](https://www.bolna.ai/docs/agent-setup/call-tab) · [Extraction output](https://www.bolna.ai/docs/prompting/extraction-output)
4. Disable call recording at Bolna and in the telephony route. Verify provider-side audio retention and transcript handling for the chosen configuration with the provider or account documentation. Scout discards executions containing unexpected recording links and never exposes or stores the audio. Provider-side recordings, transcripts and diagnostic logs are distinct from Scout retention. Leave real calls disabled if you cannot verify the recording-off setting and consent-compatible provider behavior. Candidates can request a human-led alternative.
5. Save the configuration as a dedicated version. Set `BOLNA_AGENT_ID` and `BOLNA_AGENT_VERSION_ID` from the dashboard or the version API. Scout will read the version's conversation task and check its `call_terminate` cap before requesting a dial. Insert the HTTPS webhook URL as `https://<api-host>/api/webhooks/bolna?token=<secret>` under **Push all execution data to webhook** before saving that version. Avoid recording query strings in the proxy, tunnel and platform logs. The endpoint accepts a secret and persists mapped execution metadata, then independently retrieves the authoritative execution with the bearer credential. No per-call text or recordings are persisted from webhook bodies. [Agent version](https://www.bolna.ai/docs/api-reference/agent/v2/versions/get) · [Execution webhooks](https://www.bolna.ai/docs/post-call/polling-call-status-webhooks)

## Backend and worker settings

Run the API and worker with a normal Supabase Auth workspace (`LOCAL_DEMO=false`). The fixed-password demo cannot authorize live calls. Keep configuration exclusively on the backend and worker, including the following shared settings.

| Setting | Value |
| --- | --- |
| `FREE_TIER_ONLY`, `ENABLE_REAL_CALLS`, `VOICE_PROVIDER` | `true`, `true`, `bolna` only after all checks |
| `AUTO_TOP_UP`, `AUTO_RETRY_CALLS` | `false`, `false`. A verified operator can enable one delayed retry for explicit busy/no-answer outcomes. |
| `BOLNA_API_KEY`, `BOLNA_AGENT_ID`, `BOLNA_AGENT_VERSION_ID` | Dedicated account key and exact registered agent/version IDs |
| `BOLNA_SHARED_INDIA_VERIFIED`, `BOLNA_TRIAL_ONLY_VERIFIED` | Set both to `true` only after verifying the shared route and the funding restrictions |
| `BOLNA_WALLET_USD_VERIFIED` | `true` after comparing the account's wallet units against the dashboard |
| `BOLNA_RECORDING_DISABLED_VERIFIED` | `true` only for the verified recording-off version and route |
| `BOLNA_VERIFIED_NUMBERS` | Comma-separated allowlist of verified, consenting adult tester numbers |
| `BOLNA_WEBHOOK_SECRET` | Random URL-safe string of at least 32 characters |
| `BOLNA_VERIFIED_DURATION_SECONDS` | Confirmed provider limit no greater than the app maximum and the approved interview time |
| `BOLNA_TRIAL_BUDGET_USD` | Verified starting trial allowance capped at $5 |
| `BOLNA_BILLING_INCREMENT_SECONDS`, `BOLNA_MAX_COST_PER_INCREMENT_USD`, `BOLNA_FIXED_COST_USD` | Confirmed worst-case pricing, including extras. Default zero disables dialing. |

The worker reserves `fixed + ceil(max seconds / billing increment) × all-inclusive increment cost` under a database advisory lock. It compares current wallet funds, unsettled reservations, settled deductions and the local trial cap. Reported `cost_breakdown.total_cost_to_deduct` is converted from cents only once the provider reaches a terminal state. An absent deduction leaves the reservation held. A deduction above its reservation blocks subsequent calls until investigated. [Execution billing fields](https://www.bolna.ai/docs/post-call/execution-payload)

## Manual smoke test

1. Sign in normally, create a campaign, upload an invented DOCX or PDF and assign a fictional profile with the verified tester's number. Save a contact-permission record containing both the adult tester and prior transcription attestations. Generate the interview, inspect the version, approve the campaign and approve the individual interview.
2. With the tester available and the trial controls verified, select one interview and choose **Use Bolna trial** then **Queue trial calls**. Confirm explicitly. The [manual CLI smoke test](../scripts/real_call_smoke.py) performs the same final action with a typed confirmation and never runs in CI.
3. Confirm the tester's mobile rings. Ask the tester to switch language, pause before answering, interrupt once and give a short answer that merits a technical follow-up. Verify recipient identification and consent, context, call ending, transcript speaker turns and evidence. Time a few conversational turn gaps using the provider's call logs or a manual stopwatch. Two seconds is a target, and Scout has no measured live latency from this implementation.
4. Compare the wallet deduction against the reservation. Open the report and record recruiter review. Use local Ollama for draft scores on live-call transcripts. Scout otherwise generates a report for manual review with no numerical ranking if evidence cannot be scored.
5. When a submission times out before returning an execution ID, investigate in Bolna Call History. Only a known matching execution can be associated using `POST /api/interviews/{id}/reconcile`; Scout verifies the execution ID, agent, recipient and session context when binding an unknown attempt. No automated redial occurs for uncertain submissions. If the provider's metadata lacks the needed linkage, leave it unresolved and obtain provider support.

Real calling and live quality checks have not been run against a Bolna account in this workspace.
