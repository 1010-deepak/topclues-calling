# API Keys & Environment Setup Guide

Complete list of credentials required for the **Meta/Facebook Lead → Google Sheets → Fast2SMS WhatsApp → Twilio AI Voice Call → Gemini + ElevenLabs → Google Sheets write-back** system.

> **Important:** Never commit `.env`, `service_account.json`, or real keys to Git. Add them locally in `.env` and in **Vercel → Project → Settings → Environment Variables** for production. The app boots with empty keys; services return `skipped_pending_credentials` until you add them.

---

## Quick Checklist

| # | Variable | Required? | Where to get it |
| :- | :--- | :--- | :--- |
| 1 | `GOOGLE_SHEETS_ID` | Required | Google Sheets URL |
| 2 | `GOOGLE_SERVICE_ACCOUNT_JSON` (or `GOOGLE_SERVICE_ACCOUNT_EMAIL` + `GOOGLE_PRIVATE_KEY`) | Required | Google Cloud Console → Service Account |
| 3 | `GEMINI_API_KEY` | Required | Google AI Studio |
| 4 | `FAST2SMS_API_KEY` | Required | Fast2SMS Dashboard → Dev API |
| 5 | `FAST2SMS_TEMPLATE_ID` | Required | Fast2SMS WhatsApp Manager (approved template Message ID) |
| 6 | `FAST2SMS_PHONE_NUMBER_ID` | Optional | Fast2SMS WhatsApp Manager → Numbers |
| 7 | `TWILIO_ACCOUNT_SID` | Required | Twilio Console → Account Info |
| 8 | `TWILIO_AUTH_TOKEN` | Required | Twilio Console → Account Info |
| 9 | `TWILIO_PHONE_NUMBER` | Required | Twilio Console → Phone Numbers |
| 10 | `ELEVENLABS_API_KEY` | Required | ElevenLabs Dashboard → API Keys |
| 11 | `ELEVENLABS_VOICE_ID` | Required | ElevenLabs Dashboard → Voices |
| 12 | `VOICE_STREAM_WSS_URL` | Required (live calls) | Vercel bridge service `wss://<domain>/bridge/media-stream` (or container URL `wss://.../media-stream`) |
| 13 | `APP_BASE_URL` | Required (callbacks) | Your Vercel production URL |
| 14 | `BRIDGE_SHARED_SECRET` | Recommended | Generate any long random string |
| 15 | `CRON_SECRET` | Recommended | Generate any long random string |
| 16 | `DASHBOARD_TOKEN` | Optional | Generate any long random string (protects `/dashboard` APIs) |
| 17 | `MCP_AUTH_TOKEN` | Optional | Generate any long random string |

---

## 1. Google Cloud & Google Sheets

### `GOOGLE_SHEETS_ID`
1. Create/open a Google Sheet with columns: `Timestamp | Name | Phone | Interest | Status | WA_Sent_At | Call_Duration_Sec | Intent | AI_Remark | Recording_URL`.
2. Open the Sheet URL: `https://docs.google.com/spreadsheets/d/<THIS_IS_THE_SHEET_ID>/edit`.
3. Copy the value between `/d/` and `/edit` into `GOOGLE_SHEETS_ID`.
4. If the Sheet already has these headers in row 1, the app uses them; otherwise it writes them automatically when the Sheet is empty.

### Service Account Credentials
Choose **Option A** (recommended for Vercel) or **Option B**:

**Step-by-step (Google Cloud Console):**
1. Go to https://console.cloud.google.com/ and create/select a project.
2. Go to **APIs & Services → Library**, search for **Google Sheets API**, click **Enable**. Also enable **Google Drive API** (used for opening Sheets by key).
3. Go to **IAM & Admin → Service Accounts → Create Service Account**. Give it a name (e.g. `topclues-sheets`).
4. Open the created service account → **Keys → Add Key → Create new key → JSON**. A JSON file downloads.
5. Copy the service account email (looks like `topclues-sheets@<project>.iam.gserviceaccount.com`).
6. Open your Google Sheet → **Share** → paste that email → role **Editor** → Send/Share.
7. Set the variable:
   - **Option A (recommended):** `GOOGLE_SERVICE_ACCOUNT_JSON` = paste the **entire JSON file contents** (single line is fine).
   - **Option B:** `GOOGLE_SERVICE_ACCOUNT_EMAIL` = service account email, and `GOOGLE_PRIVATE_KEY` = the `private_key` value from the JSON (keep `-----BEGIN PRIVATE KEY-----` and `-----END PRIVATE KEY-----`, replace literal newlines with `\n`).
   - **Local only:** place the JSON file as `service_account.json` in the project root (ignored by `.gitignore`).

---

## 2. Gemini 2.5 Flash

### `GEMINI_API_KEY`
1. Go to https://aistudio.google.com/app/apikey (Google AI Studio).
2. Sign in with your Google account and click **Create API key** (or **Get API key**).
3. Copy the key (`AIza...`) into `GEMINI_API_KEY`.
4. Optional: set `GEMINI_MODEL=gemini-2.5-flash` (default).

Used for: chat replies in the voice bridge, call transcript classification/summaries in `app/services/summarizer.py`, and STT in `bridge/clients.py`.

---

## 3. Fast2SMS (WhatsApp API)

### `FAST2SMS_API_KEY`
1. Sign up/login at https://www.fast2sms.com/.
2. Go to **Dashboard → Dev API / API** (or https://www.fast2sms.com/dashboard/dev-api).
3. Copy your **Authorization / API key** into `FAST2SMS_API_KEY`.
4. Keep it server-side only (never in frontend/mobile apps).

### Connect WhatsApp number & get `FAST2SMS_TEMPLATE_ID`
1. In Fast2SMS open **WhatsApp Manager**.
2. Connect your WhatsApp Business number via **Facebook Login** and complete verification.
3. Go to **Templates → Create Template**:
   - Category: **Marketing** (or Utility if you prefer; blueprint assumes Marketing).
   - Body should include the lead name variable, e.g. `Hi {{1}}, thanks for your inquiry. Tap below and we will call you shortly.`
   - Add a **Quick Reply button** labelled exactly **`Request Call Back`** (payload e.g. `request_callback`).
   - Submit and wait for **APPROVED** status.
4. On the approved template card, copy the **Message ID** (e.g. `20005`, NOT Meta's long Template ID) into `FAST2SMS_TEMPLATE_ID`.
5. Optional: in **WhatsApp Manager → Numbers**, copy the **Phone Number ID** into `FAST2SMS_PHONE_NUMBER_ID` if you have multiple numbers.

### Set the Fast2SMS inbound webhook
1. In Fast2SMS, go to **Webhook** configuration (WhatsApp Manager / Developer settings).
2. Create a webhook:
   - Event: **Incoming Messages**.
   - Method: `POST`, Content-Type: `application/json`.
   - URL: `https://topclues-calling.vercel.app/api/fast2sms-webhook` (replace with your domain if different).
   - Format: **Standard Webhook** (recommended) with fields `from`, `webhook_type`, `message_type`, `button_text`, `button_payload`, `body`, `message_id`, `context_message_id`. **META DIRECT** format is also supported by the app.
3. The app detects the `Request Call Back` button, looks up the lead by phone in Google Sheets, and triggers the Twilio call.

---

## 4. Twilio (Voice + Media Streams)

### `TWILIO_ACCOUNT_SID` and `TWILIO_AUTH_TOKEN`
1. Sign up/login at https://console.twilio.com/.
2. On the Console home page, find **Account Info** (or go to **Account → API keys & tokens**).
3. Copy:
   - **Account SID** (`AC...`) → `TWILIO_ACCOUNT_SID`
   - **Auth Token** → `TWILIO_AUTH_TOKEN` (click the eye icon to reveal; if you use a secondary API key, use its SID/Secret instead, but this project expects Account SID + Auth Token for Basic Auth).

### `TWILIO_PHONE_NUMBER`
1. Go to **Phone Numbers → Manage → Buy a number**.
2. Buy a **voice-capable** number (supports outbound calls). Copy it in E.164 format (e.g. `+12025550123`) into `TWILIO_PHONE_NUMBER`.
3. India outbound calling requirement: go to **Voice → Settings → Geo Permissions** and enable **India** (and any other destination countries you call).
4. Status callback: the app automatically passes `StatusCallback=https://<APP_BASE_URL>/api/call-status` on each outbound call when `APP_BASE_URL` is set. If you configure it manually on a Twilio number, point it to `https://topclues-calling.vercel.app/api/call-status`.
5. Optional: set `TWILIO_VALIDATE_SIGNATURE=true` (default) so `/api/call-status` validates `X-Twilio-Signature`.

---

## 5. ElevenLabs (Voice TTS)

### `ELEVENLABS_API_KEY`
1. Sign up/login at https://elevenlabs.io/.
2. Click your profile avatar → **API Keys** (or go to https://elevenlabs.io/app/settings/api-keys).
3. Create a key and copy it into `ELEVENLABS_API_KEY`.

### `ELEVENLABS_VOICE_ID`
1. Go to https://elevenlabs.io/app/voice-library or **Voices**.
2. Pick a natural Hindi/Hinglish/English-capable voice (e.g. a conversational female/male voice that supports Hindi/multilingual).
3. Open the voice → copy its **Voice ID** (a string like `21m00Tcm4TlvDq8ikWAM`).
4. Set `ELEVENLABS_VOICE_ID=<that id>` and leave `ELEVENLABS_TTS_MODEL=eleven_flash_v2_5` (low latency).

Used by the companion audio bridge at `bridge/clients.py` to generate `ulaw_8000` audio for Twilio.

---

## 6. Audio Bridge & Vercel Variables

### `VOICE_STREAM_WSS_URL`
1. Deploy the `bridge/` service to a host that supports long-lived WebSockets (Cloud Run, Render, Fly.io). Example Cloud Run command:
   ```bash
   gcloud run deploy topclues-voice-bridge --source . --dockerfile bridge/Dockerfile --region asia-south1 --allow-unauthenticated
   ```
   (Run from project root; the Dockerfile is `bridge/Dockerfile`; bridge env vars: `GEMINI_API_KEY`, `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID`, `APP_BASE_URL`, `BRIDGE_SHARED_SECRET`.)
2. Cloud Run gives `https://<service>-<hash>-as.a.run.app`; convert to `wss://<same-host>/media-stream`.
3. Set `VOICE_STREAM_WSS_URL` in **Vercel** env vars to that `wss://.../media-stream` URL.

### `APP_BASE_URL`
- Your Vercel production domain, e.g. `https://topclues-calling.vercel.app`.
- Used to build Twilio `StatusCallback` (`<APP_BASE_URL>/api/call-status`) and by the bridge to POST call transcripts back to `/api/call-status`.

### `BRIDGE_SHARED_SECRET`
- Generate any long random string, e.g. PowerShell:
  ```powershell
  -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 40 | ForEach-Object {[char]$_})
  ```
- Set the same value in both Vercel env and the bridge container env. The bridge sends it as `X-Bridge-Token` on `/api/call-status` JSON posts.

### `CRON_SECRET`
- Generate another random string. Used to protect `/api/cron/poll-new-leads` and `/api/cron/process-retries`.
- Call cron endpoints with header `Authorization: Bearer <CRON_SECRET>`.
- Vercel Hobby cron runs daily (configured in `vercel.json`); for 1-minute polling use Google Apps Script `onChange` calling `POST /api/new-lead`, or an external scheduler (cron-job.org / Upstash QStash) hitting `/api/cron/poll-new-leads`.

### `DASHBOARD_TOKEN` (Optional)
- If set, `GET /api/dashboard/*` and dashboard action endpoints require `Authorization: Bearer <DASHBOARD_TOKEN>`. The `/dashboard` UI prompts for this token and stores it in browser localStorage.
- Leave empty to keep the dashboard APIs open (not recommended for public production with real lead data).

### `MCP_AUTH_TOKEN` (Optional)
- Only needed for the legacy `/mcp` endpoint used by ChatGPT/Claude connectors. Generate any random string and send `Authorization: Bearer <MCP_AUTH_TOKEN>`.

---

## 7. How to Add Keys

### Local `.env`
1. Copy `.env.example` to `.env`.
2. Fill values. `.env` is git-ignored.
3. Test:
   ```powershell
   .\.venv\Scripts\python.exe -m pytest -q
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
   ```
4. Open `http://127.0.0.1:8000/health` and check `pending_api_keys` is empty (for required keys).

### Vercel (Production)
Dashboard: **Vercel → Project `topclues-calling` → Settings → Environment Variables** → add each key for **Production** (and Preview if needed), then redeploy:
```powershell
vercel --prod --yes
```
Or CLI example:
```powershell
vercel env add GEMINI_API_KEY production
vercel env add FAST2SMS_API_KEY production
```

After adding keys, verify:
```powershell
vercel curl https://topclues-calling.vercel.app/health
```
`pending_api_keys` should no longer list the keys you added. Then register webhooks and run the live end-to-end test.

---

## 8. Optional / Legacy Keys (Not Needed for the Fast2SMS Flow)

These exist only for the older Meta Lead Ads → ElevenLabs Conversational AI → Wati stack:
- `META_VERIFY_TOKEN`, `META_APP_SECRET`, `META_PAGE_ACCESS_TOKEN`
- `ELEVENLABS_AGENT_ID`, `ELEVENLABS_AGENT_PHONE_NUMBER_ID`, `ELEVENLABS_WEBHOOK_SECRET`
- `WATI_API_ENDPOINT`, `WATI_API_TOKEN`, `WATI_BROADCAST_NAME`, `WHATSAPP_TEMPLATE_QUALIFIED`, `WHATSAPP_TEMPLATE_CALLBACK`

Ignore these unless you still use the legacy endpoints (`/webhooks/meta-leads`, `/webhooks/elevenlabs-post-call`, `/api/cron/process-retries`).

---

## 9. Security Notes
- Do not commit `.env`, `service_account.json`, or keys. `.gitignore` already excludes `.env`, `.env.local`, `service_account.json`, and `.vercel/`.
- If Vercel Deployment Protection is enabled, external webhooks (Fast2SMS/Twilio) may be blocked. Disable protection for the production deployment or configure a bypass for webhook paths.
- Rotate keys immediately if any key is accidentally exposed.
