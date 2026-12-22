# AI Voice & WhatsApp Automation Agent Blueprint

An end-to-end automated lead engagement system that captures **Meta Leads** in **Google Sheets**, sends an instant **WhatsApp message with a "Request Call Back" button** via **Fast2SMS**, triggers a live **AI Voice Call** via **Twilio + ElevenLabs + Gemini** when the user taps the button, and logs structured call remarks back into Google Sheets.

---

## 1. Tech Stack Overview

| Layer | Tool / Service | Role in Architecture |
| :--- | :--- | :--- |
| **Orchestration & Hosting** | **Vercel** | Hosts serverless API routes (`/api/new-lead`, `/api/fast2sms-webhook`, `/api/call-status`) and Cron jobs. |
| **CRM & Lead Source** | **Google Sheets API** | Stores incoming Meta leads, tracks lead status, stores call recordings, and saves AI-generated remarks. |
| **WhatsApp Automation** | **Fast2SMS (WhatsApp API)** | Sends approved templates with a `Request Call Back` Quick Reply button and fires inbound webhooks on click (₹0/mo platform fee). |
| **Telephony (Voice)** | **Twilio** | Initiates outbound AI calls, handles call status callbacks, and streams bidirectional audio via Media Streams. |
| **AI Brain (LLM)** | **Gemini 2.5 Flash** | Drives real-time voice conversation logic, qualifies leads, answers FAQs, and generates post-call JSON summaries/remarks. |
| **Voice Synthesis (TTS)** | **ElevenLabs API (Flash v2.5)** | Converts Gemini text responses into natural, low-latency human-like speech. |

---

## 2. End-to-End Automation Workflow

```text
[Meta Lead Form]
       │
       ▼
[Google Sheets] ──(Apps Script onChange / Vercel Cron)──► [Vercel: POST /api/new-lead]
                                                                 │
                                                                 ▼
                                                  [Fast2SMS WhatsApp API]
                                            (Sends Template + "Request Call Back")
                                                                 │
                                                      (User Taps Button)
                                                                 │
                                                                 ▼
                                                 [Vercel: POST /api/fast2sms-webhook]
                                                                 │
                                              (Fetches Lead Context from Google Sheets)
                                                                 │
                                                                 ▼
                                                   [Twilio Outbound Call API]
                                                                 │
                                              (Bidirectional Audio Media Stream)
                                                                 │
                                                                 ▼
                                         [Audio Bridge: STT ↔ Gemini ↔ ElevenLabs]
                                                                 │
                                                           (Call Ends)
                                                                 │
                                                                 ▼
                                                   [Vercel: POST /api/call-status]
                                            (Gemini summarizes transcript → JSON Remark)
                                                                 │
                                                                 ▼
                                                  [Google Sheets API Update]
                                     (Status, Duration, Recording URL, Intent & AI Remark)
```

### Step-by-Step Flow
1. **Lead Ingestion (`Status = NEW`):**
   * Meta Lead Form appends a new row (`Name`, `Phone`, `City`, `Interest`, `Status = NEW`) to Google Sheets.
   * A Google Apps Script `onChange` trigger (or a Vercel Cron job polling every minute) sends the row data to `POST /api/new-lead`.
2. **First WhatsApp Message (`Status = WA_SENT`):**
   * Vercel calls the **Fast2SMS WhatsApp Template API** with the lead's phone number, template ID, and variables (`Name`).
   * The message includes a Quick Reply button labeled **`Request Call Back`**.
   * Vercel updates the sheet row to `Status = WA_SENT`.
3. **Callback Trigger (`Status = CALL_TRIGGERED`):**
   * When the lead taps **`Request Call Back`**, Fast2SMS sends an inbound webhook to `POST /api/fast2sms-webhook`.
   * Vercel looks up the lead's details in Google Sheets by phone number and triggers an outbound call using the **Twilio REST API**.
4. **Live AI Voice Call (`Status = CALL_IN_PROGRESS`):**
   * Twilio connects the call and opens a bidirectional **Media Stream** WebSocket to your lightweight audio bridge server (note: long-lived WebSockets require a companion container like Cloud Run/Render, since Vercel serverless functions time out on persistent sockets).
   * Speech is transcribed (STT) → processed by **Gemini 2.5 Flash** → synthesized via **ElevenLabs Flash v2.5** → streamed back to Twilio in real time.
5. **Post-Call Summary & CRM Remark (`Status = COMPLETED`):**
   * When the call ends, Twilio calls `POST /api/call-status` on Vercel.
   * Vercel passes the call transcript to **Gemini** to extract structured JSON:
     ```json
     {
       "intent": "Hot | Warm | Cold",
       "budget": "Extracted budget or N/A",
       "summary": "2-line concise call remark",
       "next_action": "Follow-up recommendation"
     }
     ```
   * Vercel writes `Status`, `Duration`, `Recording URL`, `Intent`, and `AI Remark` back to the Google Sheet.

---

## 3. Recommended Google Sheet Schema

| Column | Header | Example Value | Updated By |
| :--- | :--- | :--- | :--- |
| A | `Timestamp` | `2026-12-22 10:30:00` | Meta / Zapier / Sheet |
| B | `Name` | `Rahul Patel` | Meta Lead Form |
| C | `Phone` | `+9198XXXXXXXX` | Meta Lead Form |
| D | `Interest` | `3BHK Apartment` | Meta Lead Form |
| E | `Status` | `COMPLETED` | Vercel API |
| F | `WA_Sent_At` | `2026-12-22 10:30:12` | Vercel (`/api/new-lead`) |
| G | `Call_Duration_Sec` | `165` | Vercel (`/api/call-status`) |
| H | `Intent` | `Hot` | Gemini Post-Call Agent |
| I | `AI_Remark` | `Interested in site visit this Saturday; budget ₹85L.` | Gemini Post-Call Agent |
| J | `Recording_URL` | `https://api.twilio.com/...` | Twilio Callback |

---

## 4. Environment Variables (`.env.local`)

```env
# Google Sheets API
GOOGLE_SHEETS_ID=your_spreadsheet_id
GOOGLE_SERVICE_ACCOUNT_EMAIL=your-service-account@project.iam.gserviceaccount.com
GOOGLE_PRIVATE_KEY="-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----\n"

# Fast2SMS (WhatsApp API)
FAST2SMS_API_KEY=your_fast2sms_api_key
FAST2SMS_TEMPLATE_ID=your_approved_template_id

# Twilio (Voice)
TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_AUTH_TOKEN=your_twilio_auth_token
TWILIO_PHONE_NUMBER=+1XXXXXXXXXX
VOICE_STREAM_WSS_URL=wss://your-audio-bridge-url/media-stream

# AI & Voice
GEMINI_API_KEY=your_gemini_api_key
ELEVENLABS_API_KEY=your_elevenlabs_api_key
ELEVENLABS_VOICE_ID=your_selected_voice_id
```

---

## 5. Monthly Cost Estimate (INR, Excluding 18% GST)

*USD converted at **₹92.45 / USD** (Dec 2026 rates). Assumes every lead receives 1 Fast2SMS Marketing template + 1 × 3-minute Twilio India Mobile call.*

| Tool / Service | Pricing Rate | 100 Leads / Mo *(300 mins)* | 500 Leads / Mo *(1,500 mins)* | 1,000 Leads / Mo *(3,000 mins)* |
| :--- | :--- | :--- | :--- | :--- |
| **Vercel (Pro)** | $20/mo *(Hobby is ₹0 non-commercial)* | **₹1,849** *(or ₹0 Hobby)* | **₹1,849** | **₹1,849** |
| **Google Sheets API** | Free | **₹0** | **₹0** | **₹0** |
| **Fast2SMS (WhatsApp)** | ₹0/mo + **₹0.95/msg** Marketing *(Webhooks free)* | **₹95** | **₹475** | **₹950** |
| **Twilio (Number + India Mobile + Streams)** | $1.15/mo + **$0.0496/min** + **$0.0044/min** streams | **₹1,604** | **₹7,594** | **₹15,083** |
| **ElevenLabs API (Flash v2.5)** | Creator ($22) / Pro ($99) / Scale ($299) | **~₹2,034** *(Creator)* | **~₹9,153** *(Pro)* | **~₹27,643** *(Scale)* |
| **Gemini 2.5 Flash** | ~₹1.50 – ₹4.50 per 3-min call + remark | **₹150 – ₹450** | **₹750 – ₹2,250** | **₹1,500 – ₹4,500** |
| **Total Monthly Cost** | | **₹5,732 – ₹6,032** | **₹19,821 – ₹21,321** | **₹47,025 – ₹50,025** |
| **Effective Cost / Lead** | | **~₹57 – ₹60** | **~₹40 – ₹43** | **~₹47 – ₹50** |

> **Real-World Note:** If only **40%–50%** of leads tap *"Request Call Back"*, your actual call minutes and ElevenLabs/Twilio spend drop significantly—bringing a 1,000 leads/month campaign closer to **₹25,000 – ₹30,000/month** in real usage.

---

## 6. Setup Checklist

- [ ] **Google Sheets:** Create sheet with the schema above and share it with your Google Service Account email.
- [ ] **Fast2SMS:** Connect your WhatsApp number via Facebook Login, submit the Marketing template with a `Request Call Back` button, and set your Webhook URL to `https://your-app.vercel.app/api/fast2sms-webhook`.
- [ ] **Twilio:** Purchase a voice-capable number, enable India outbound calling in Voice Geo Permissions, and configure the status callback URL.
- [ ] **ElevenLabs & Gemini:** Generate API keys, choose a low-latency ElevenLabs Flash v2.5 voice, and write your system prompt with lead qualification rules.
- [ ] **Vercel:** Deploy the API endpoints, add all environment variables, and run an end-to-end test with your own phone number.