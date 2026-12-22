# Project TODO List: AI Voice & WhatsApp Automation Agent

Generated from [ai_voice_whatsapp_automation_agent_blueprint.md](./ai_voice_whatsapp_automation_agent_blueprint.md).

> **Target architecture:** Meta Lead Form → Google Sheets → Fast2SMS WhatsApp template with **`Request Call Back`** button → Fast2SMS inbound webhook → Twilio outbound call + bidirectional Media Stream (`STT ↔ Gemini 2.5 Flash ↔ ElevenLabs Flash v2.5`) → Gemini post-call JSON remark → Google Sheets write-back.
>
> **Status:** The Fast2SMS/Twilio/Gemini implementation is complete in code and unit-tested (24 tests passing) and deployed to Vercel. Remaining unchecked items are external account provisioning, credential/env-var setup, audio-bridge hosting, and live end-to-end verification. The earlier Meta Lead Ads → ElevenLabs ConvAI + Wati stack remains in the codebase for compatibility but is not the focus of this list.

---

## Phase 1: External Accounts & API Keys
- [ ] **Google Cloud & Sheets**
  - [ ] Create Google Cloud Project and enable **Google Sheets API**.
  - [ ] Create Service Account, download the JSON key, and share the Sheet as **Editor** with the service account email.
  - [ ] Set `GOOGLE_SHEETS_ID` and `GOOGLE_SERVICE_ACCOUNT_JSON` (or `GOOGLE_SERVICE_ACCOUNT_EMAIL` + `GOOGLE_PRIVATE_KEY`).
- [ ] **Fast2SMS (WhatsApp API)**
  - [ ] Connect WhatsApp number via Facebook Login in Fast2SMS.
  - [ ] Submit and get approved the **Marketing template** containing the `Request Call Back` Quick Reply button.
  - [ ] Set `FAST2SMS_API_KEY` and `FAST2SMS_TEMPLATE_ID` (optional `FAST2SMS_PHONE_NUMBER_ID`).
  - [ ] Point Fast2SMS inbound webhook to `https://<your-app>.vercel.app/api/fast2sms-webhook` (after deploy).
- [ ] **Twilio (Voice)**
  - [ ] Purchase a voice-capable number and enable **India outbound calling** in Voice Geo Permissions.
  - [ ] Set `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, and `TWILIO_PHONE_NUMBER`.
  - [ ] Configure status callback URL to `https://<your-app>.vercel.app/api/call-status` (after deploy; also auto-passed when `APP_BASE_URL` is set).
- [ ] **Gemini 2.5 Flash & ElevenLabs**
  - [ ] Generate and set `GEMINI_API_KEY` (`GEMINI_MODEL=gemini-2.5-flash`).
  - [ ] Set `ELEVENLABS_API_KEY` and `ELEVENLABS_VOICE_ID` (low-latency **Flash v2.5**, `ELEVENLABS_TTS_MODEL=eleven_flash_v2_5`).
- [ ] **Audio Bridge Hosting (WebSocket)**
  - [ ] Provision a companion long-lived container (Cloud Run / Render) because Vercel serverless cannot hold persistent WebSocket Media Streams.
  - [ ] Set `VOICE_STREAM_WSS_URL` (e.g. `wss://<bridge-host>/media-stream`).

---

## Phase 2: Project Scaffolding & Vercel Configuration
- [x] Initialize Python project (`requirements.txt`, `requirements-dev.txt`) with FastAPI, `uvicorn`, `gspread`, `httpx`, `pydantic-settings`, `mcp`, and `tzdata`.
- [x] Create Vercel ASGI entrypoint (`api/index.py`) and `vercel.json` (catch-all route to the ASGI app + daily crons for `/api/cron/poll-new-leads` and `/api/cron/process-retries`).
- [x] Create `.env.example` and `.gitignore` (ignore `.env`, `service_account.json`, `.venv`).
- [x] Extend `app/config.py` with all new settings: Google Sheets (`GOOGLE_SHEETS_ID`, `GOOGLE_SERVICE_ACCOUNT_JSON` or email + private key), Gemini, Fast2SMS, Twilio, ElevenLabs voice ID / TTS model, `VOICE_STREAM_WSS_URL`, `APP_BASE_URL`, `BRIDGE_SHARED_SECRET`, `CRON_SECRET`. `missing_keys()` reports pending credentials.
- [x] Route wiring for `/api/new-lead`, `/api/fast2sms-webhook`, `/api/twilio-voice`, `/api/call-status`, `/api/cron/poll-new-leads`, and `/api/automation/leads` is covered by the catch-all ASGI entrypoint (`app/main.py`).

---

## Phase 3: Google Sheets Integration & Lead Data Layer
- [x] New `app/services/lead_sheet.py` (`LeadSheetService`) with gspread auth (JSON, email+key, or file), idempotent append by phone, and lookup/update by phone.
- [x] Exact new schema: `Timestamp`, `Name`, `Phone`, `Interest`, `Status`, `WA_Sent_At`, `Call_Duration_Sec`, `Intent`, `AI_Remark`, `Recording_URL`.
- [x] `find_row_by_phone()` / `get_lead_by_phone()` lookup for the Fast2SMS callback webhook.
- [x] Status lifecycle helpers: `NEW → WA_SENT → CALL_TRIGGERED → CALL_IN_PROGRESS → COMPLETED` (`AutomationStatus` in `app/models.py`).
- [x] Row helpers to set `WA_Sent_At` and write post-call fields (`Call_Duration_Sec`, `Intent`, `AI_Remark`, `Recording_URL`).
- [x] `+91` E.164 phone normalizer (`normalize_lead_phone` in `app/services/lead_sheet.py`, reusing `normalize_indian_phone` in `app/utils.py`) plus 10-digit `phone_key` comparison.

---

## Phase 4: Lead Ingestion & First WhatsApp Message (`POST /api/new-lead`)
- [x] Implement `POST /api/new-lead` to accept new lead data (`Name`, `Phone`, `City`, `Interest`) via `NewLeadPayload` (`app/models.py`) and `LeadAutomationOrchestrator.handle_new_lead` (`app/automation.py`).
- [x] Trigger source: `GET|POST /api/cron/poll-new-leads` (`CRON_SECRET` protected, scheduled daily in `vercel.json` for Hobby; use Apps Script `onChange` or an external scheduler for 1-minute polling) as the Apps Script `onChange` alternative.
- [x] Call **Fast2SMS WhatsApp Template API** (`app/services/fast2sms.py`, `POST https://www.fast2sms.com/dev/whatsapp` with `message_id`/`numbers`/`variables_values`/`udf1`/optional `phone_number_id`).
- [x] Update Sheet row to `Status = WA_SENT` and set `WA_Sent_At`.
- [x] Idempotency guard so a lead is never appended twice and is not re-messaged once past `NEW` (`handle_new_lead`).

---

## Phase 5: Fast2SMS Callback Webhook & Outbound Call (`POST /api/fast2sms-webhook`)
- [x] Implement `GET|POST /api/fast2sms-webhook` parsing Standard + META DIRECT payloads and detecting the `Request Call Back` button (`Fast2SMSService.parse_webhook`).
- [x] Look up the lead in Google Sheets by phone number.
- [x] Trigger outbound call via **Twilio REST API** (`Calls.json`) with inline TwiML `<Connect><Stream url=VOICE_STREAM_WSS_URL>` and `recording=true` (`app/services/twilio_voice.py`); `/api/twilio-voice` also serves the TwiML endpoint.
- [x] Update Sheet row to `Status = CALL_TRIGGERED` → `CALL_IN_PROGRESS`.
- [x] Handle duplicate button taps (`call_already_triggered`), unknown numbers (`lead_not_found`), and missing phone gracefully.

---

## Phase 6: Live AI Voice Calling (Audio Bridge)
- [x] Companion WebSocket **Audio Bridge** service in `bridge/` (`bridge/server.py`) compatible with Twilio Media Streams (bidirectional `audio/x-mulaw` 8 kHz) at `/media-stream`, plus `/health`.
- [x] Streaming STT: silence-based utterance detection with pure-Python μ-law decode (`bridge/audio.py`), Gemini 2.5 Flash transcription (`bridge/clients.py`).
- [x] Wire **Gemini 2.5 Flash** conversation loop (qualification questions, FAQ answers, objection handling; `bridge/prompts.py`).
- [x] Wire **ElevenLabs Flash v2.5** TTS (`ulaw_8000`) streaming synthesized audio back to Twilio (`bridge/clients.py`).
- [x] Capture per-call transcript, duration, and call outcome; post to `APP_BASE_URL/api/call-status` with `X-Bridge-Token` (`bridge/server.py`).
- [x] Containerization: `bridge/Dockerfile` and `bridge/requirements.txt`.
- [ ] Deploy the audio bridge container to Cloud Run/Render and set `VOICE_STREAM_WSS_URL` (see Phase 1 / Phase 8).

---

## Phase 7: Post-Call Summary & Sheet Write-Back (`POST /api/call-status`)
- [x] Implement `POST /api/call-status` for Twilio status callbacks (validates `X-Twilio-Signature` when `TWILIO_AUTH_TOKEN` is set) and bridge JSON posts (`X-Bridge-Token`).
- [x] Pass stored call transcript to **Gemini** to extract structured JSON (`app/services/summarizer.py`, Google ADK, with deterministic fallback):
  - [x] `intent` (`Hot` | `Warm` | `Cold`)
  - [x] `budget` (extracted or `N/A`)
  - [x] `summary` (2-line concise remark)
  - [x] `next_action` (follow-up recommendation)
- [x] Write back to Google Sheet: `Status = COMPLETED`, `Call_Duration_Sec`, `Intent`, `AI_Remark`, `Recording_URL`.
- [x] Handle missed/unanswered calls (fallback summary flags retry; `no-answer`/`busy`/`failed` handling).

---

## Phase 8: Testing, Deployment & Live Verification
- [x] Add unit tests for `/api/new-lead`, `/api/fast2sms-webhook`, `/api/call-status`, Sheet schema/idempotency, Fast2SMS/Twilio clients, and the full lifecycle with fakes (`tests/test_automation.py`). Full suite: **24 passed** (new + legacy).
- [x] Deploy FastAPI app to **Vercel** (production URL below; `/health` and `/api/automation/leads` verified).
- [ ] Add all environment variables in Vercel (see `.env.example`).
- [ ] Deploy Audio Bridge container to Cloud Run/Render.
- [ ] Register Fast2SMS webhook + Twilio status callback URLs.
- [ ] Run end-to-end test with your own phone number: submit lead → receive WhatsApp template → tap `Request Call Back` → receive AI call → verify Sheet update.

---

## Deployment Status

- **Production URL (verified):** https://topclues-calling.vercel.app
- **Deployment URL:** https://topclues-calling-37bvc7zzk-deepaks-projects-db37ce37.vercel.app
- **`/health`:** OK — reports `pending_api_keys` (credentials not yet configured).
- **`/api/automation/leads`:** OK — `configured=false` (Sheet not yet connected).
- **Audio bridge:** code complete in `bridge/`; **not yet deployed** (Cloud Run/Render pending).
- **Note:** Vercel Deployment Protection is enabled (a protection bypass was added for `vercel curl`); it may need to be disabled or bypassed so external Fast2SMS/Twilio webhooks can reach the endpoints.

**Pending environment variables (Vercel):**
`GOOGLE_SHEETS_ID`, `GOOGLE_SERVICE_ACCOUNT_JSON` (or `GOOGLE_SERVICE_ACCOUNT_EMAIL` + `GOOGLE_PRIVATE_KEY`), `GEMINI_API_KEY`, `FAST2SMS_API_KEY`, `FAST2SMS_TEMPLATE_ID`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_PHONE_NUMBER`, `VOICE_STREAM_WSS_URL`, `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID`, `APP_BASE_URL`, `BRIDGE_SHARED_SECRET`, `CRON_SECRET`.

---

## Cost Summary (INR, Excl. 18% GST, ~₹92.45 / USD)

| Tool / Service | Pricing | 100 Leads / Mo (300 mins) | 500 Leads / Mo (1,500 mins) | 1,000 Leads / Mo (3,000 mins) |
| :--- | :--- | :--- | :--- | :--- |
| Vercel (Pro; Hobby ₹0 non-commercial) | $20/mo | ₹1,849 (or ₹0) | ₹1,849 | ₹1,849 |
| Google Sheets API | Free | ₹0 | ₹0 | ₹0 |
| Fast2SMS WhatsApp | ₹0/mo + ₹0.95/msg Marketing | ₹95 | ₹475 | ₹950 |
| Twilio (Number + India Mobile + Streams) | $1.15/mo + $0.0496/min + $0.0044/min | ₹1,604 | ₹7,594 | ₹15,083 |
| ElevenLabs Flash v2.5 | Creator/Pro/Scale | ~₹2,034 | ~₹9,153 | ~₹27,643 |
| Gemini 2.5 Flash | ~₹1.50 – ₹4.50 / 3-min call | ₹150 – ₹450 | ₹750 – ₹2,250 | ₹1,500 – ₹4,500 |
| **Total Monthly Cost** | | **₹5,732 – ₹6,032** | **₹19,821 – ₹21,321** | **₹47,025 – ₹50,025** |
| **Effective Cost / Lead** | | **~₹57 – ₹60** | **~₹40 – ₹43** | **~₹47 – ₹50** |

> **Real-World Note:** If only 40%–50% of leads tap *Request Call Back*, actual call/voice spend drops significantly—bringing 1,000 leads/month closer to **₹25,000 – ₹30,000/month**.
