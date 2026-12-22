# TopClues AI Voice Calling & WhatsApp Automation

Serverless **FastAPI** backend (Vercel-ready) implementing the **Fast2SMS → Twilio → Gemini 2.5 Flash → ElevenLabs Flash v2.5** automation flow, plus a companion WebSocket **Audio Bridge** for live Twilio Media Streams.

## Architecture Implemented

### Primary Flow (Fast2SMS + Twilio + Gemini + ElevenLabs)
- **`POST /api/new-lead`** — Accepts a lead (`name`, `phone`, `interest`/`city`), appends it to Google Sheets with `Status = NEW` (idempotent by phone), sends the approved **Fast2SMS WhatsApp template** with the **`Request Call Back`** button, and updates `Status = WA_SENT` + `WA_Sent_At`.
- **`GET|POST /api/fast2sms-webhook`** — Receives incoming Fast2SMS WhatsApp webhooks (Standard + META DIRECT formats), detects the `Request Call Back` button reply, looks up the lead by phone, triggers a **Twilio outbound call** with inline TwiML connecting to the Media Stream, and updates `Status = CALL_TRIGGERED`.
- **`GET|POST /api/twilio-voice`** — Returns TwiML `<Connect><Stream url="wss://...">` for the audio bridge (usable as Twilio voice webhook).
- **`POST /api/call-status`** — Receives Twilio status callbacks (validated with `X-Twilio-Signature` when `TWILIO_AUTH_TOKEN` is set) and/or JSON transcript completion posts from the audio bridge (`X-Bridge-Token`). Updates `CALL_IN_PROGRESS` / `COMPLETED`, runs **Gemini 2.5 Flash** (via Google ADK) to extract structured `{intent: Hot|Warm|Cold, budget, summary, next_action}` with deterministic fallback, and writes `Call_Duration_Sec`, `Intent`, `AI_Remark`, `Recording_URL` back to Sheets.
- **`GET|POST /api/cron/poll-new-leads`** — Cron/Apps Script alternative that polls Google Sheets for `Status = NEW` rows and sends the first WhatsApp template (protected by `CRON_SECRET`).
- **`GET /api/automation/leads`** — Lists leads and pipeline stats for the new Sheet schema.

### Audio Bridge (`bridge/` — deploy separately on Cloud Run/Render)
Vercel serverless cannot hold persistent WebSocket connections. The companion service in `bridge/` implements:
- Twilio Media Streams WebSocket at `/media-stream` (μ-law 8 kHz).
- Silence-based utterance detection (pure-Python G.711 decoder, no `audioop` dependency).
- Gemini 2.5 Flash transcription + conversation, **ElevenLabs Flash v2.5** TTS (`ulaw_8000`), streamed back to Twilio.
- On call end, posts the full transcript + duration to `APP_BASE_URL/api/call-status`.

### Control Panel & Usage Dashboard (`/dashboard`)
Mobile-responsive interactive dashboard served by the FastAPI app:
- KPI cards: total leads, WhatsApp sent, calls triggered, completed, hot leads, failed events, total talk time, average call duration.
- Interactive pipeline funnel + lead intent donut, plus status/intent/search/sort filters on the leads & AI remarks list.
- **Failed Events** panel backed by a `Failures` tab in Google Sheets (auto-created) recording WhatsApp send failures, Twilio call trigger failures, and busy/no-answer/failed call outcomes.
- Per-lead **Call Now** and **Send WhatsApp** actions (`POST /api/dashboard/leads/{phone}/call|whatsapp`).
- Auto-refresh toggle (30s), manual refresh, optional protection via `DASHBOARD_TOKEN` (UI prompts for the Bearer token; stored in browser localStorage).
- APIs: `GET /api/dashboard/summary`, `GET /api/dashboard/leads`, `GET /api/dashboard/failures`, `POST /api/dashboard/leads/{phone}/call`, `POST /api/dashboard/leads/{phone}/whatsapp`.

### Legacy Flow (Meta Lead Ads → ElevenLabs ConvAI → Wati) — kept for compatibility
- `GET|POST /webhooks/meta-leads`, `POST /webhooks/elevenlabs-post-call`, `GET|POST /api/cron/process-retries`, `GET /api/leads`, `GET /api/leads/pending`, and MCP endpoint `/mcp` (8 tools).

## AI Voice Agent Knowledge
The calling agent's plans, pricing, terms, company facts, achievements and compliance rules are sourced from [`TOPCLUES_KNOWLEDGE_BASE.md`](./TOPCLUES_KNOWLEDGE_BASE.md) and injected at runtime from `topclues_knowledge.py` into both `app/prompts.py` and `bridge/prompts.py`. Update `topclues_knowledge.py` to change what the voice agent says; keep the markdown in sync for human reference.

## Google Sheet Schema (Primary Flow)
Columns: `Timestamp | Name | Phone | Interest | Status | WA_Sent_At | Call_Duration_Sec | Intent | AI_Remark | Recording_URL`
Status lifecycle: `NEW → WA_SENT → CALL_TRIGGERED → CALL_IN_PROGRESS → COMPLETED`

## Local Development & Tests
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

## Environment Variables (`.env`)
Copy `.env.example` → `.env` and fill the keys. The app boots and all tests pass with **empty keys**; services return `skipped_pending_credentials` until configured.
- **Google Sheets:** `GOOGLE_SHEETS_ID`, `GOOGLE_SERVICE_ACCOUNT_JSON` (or `GOOGLE_SERVICE_ACCOUNT_EMAIL` + `GOOGLE_PRIVATE_KEY`)
- **Gemini:** `GEMINI_API_KEY`, `GEMINI_MODEL=gemini-2.5-flash`
- **Fast2SMS:** `FAST2SMS_API_KEY`, `FAST2SMS_TEMPLATE_ID`, optional `FAST2SMS_PHONE_NUMBER_ID`
- **Twilio:** `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_PHONE_NUMBER`, `VOICE_STREAM_WSS_URL`
- **ElevenLabs:** `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID`, `ELEVENLABS_TTS_MODEL=eleven_flash_v2_5`
- **App/Security:** `APP_BASE_URL`, `CRON_SECRET`, `BRIDGE_SHARED_SECRET`, `DASHBOARD_TOKEN` (optional dashboard API protection), `MCP_AUTH_TOKEN`

## Deploying to Vercel
```powershell
npm i -g vercel
vercel --prod
```
1. Add the environment variables above in **Vercel Project → Settings → Environment Variables** (`GOOGLE_SERVICE_ACCOUNT_JSON` should be the raw JSON contents).
2. `api/index.py` is the ASGI entrypoint; `vercel.json` routes all requests to it and schedules daily crons for `/api/cron/poll-new-leads` and `/api/cron/process-retries`.
3. After deploy, set:
   - Fast2SMS webhook URL → `https://<app>.vercel.app/api/fast2sms-webhook`
   - Twilio status callback → automatically passed as `https://<app>.vercel.app/api/call-status` when `APP_BASE_URL` is set.

### Deploy the Audio Bridge (required for live calls)
```powershell
gcloud run deploy topclues-voice-bridge --source . --dockerfile bridge/Dockerfile --region asia-south1 --allow-unauthenticated
```
Or deploy `bridge/` on Render/Fly.io using `bridge/Dockerfile`. Set env vars: `GEMINI_API_KEY`, `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID`, `APP_BASE_URL`, `BRIDGE_SHARED_SECRET`. Then set Vercel `VOICE_STREAM_WSS_URL=wss://<bridge-host>/media-stream`.

## MCP Server (Legacy Dashboard)
Remote endpoint: `https://<app>.vercel.app/mcp` (Bearer `MCP_AUTH_TOKEN`). Local stdio: `python -m mcp_server.server --transport stdio`.
