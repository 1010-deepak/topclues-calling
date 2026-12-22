# Project Blueprint: Meta Leads → AI Voice Calling & WhatsApp Automation Agent

## 1. Executive Summary
A custom, zero-seat-fee outbound sales and lead-qualification system built on **Google ADK (Agent Development Kit)**. The system captures Meta (Facebook/Instagram) Lead Ads in real time, logs them to Google Sheets, initiates an instant AI voice call using **ElevenLabs + Twilio**, writes the call outcome and AI remarks back to the exact same row in Google Sheets, and triggers automated **WhatsApp Cloud API** follow-ups.

---

## 2. System Architecture & Workflow

```
Meta Lead Ads (Webhook / Instant Form)
        │
        ▼
FastAPI Server (Hosted on VPS / Google Cloud Run)
        │
        ├──► 1. Google Sheets API: Append new row (lead_id, status="PENDING")
        ├──► 2. Time-Check Guard: Verify Indian calling hours (9:30 AM – 8:00 PM IST)
        └──► 3. Google ADK Agent (Python Orchestrator)
                  │
                  ├── Tool A: trigger_ai_call()       ──► ElevenLabs + Twilio Outbound API
                  ├── Tool B: update_lead_remark()    ──► Google Sheets API (Write-back by lead_id)
                  └── Tool C: send_whatsapp_followup()──► Meta WhatsApp Cloud API (Direct)
```

### End-to-End Scenario Flow
1. **Lead Capture:** Prospect submits a Facebook/Instagram Instant Form (Name, Phone, Campaign, Budget/City).
2. **Sheet Logging:** FastAPI receives the Meta `leadgen` webhook, fetches full lead details via Graph API, and appends a row to Google Sheets with a unique `lead_id`.
3. **Instant Outbound Call:** Within ~60 seconds (during allowed IST hours), the agent dials the prospect with dynamic variables (`lead_name`, `campaign`, `lead_id`).
4. **AI Qualification:** The voice agent speaks naturally (Hindi/Hinglish/English), asks 2–3 qualifying questions, and handles objections.
5. **Post-Call Write-Back:** When the call ends, ElevenLabs posts the transcript and duration to `/webhooks/elevenlabs-post-call`. The Google ADK agent classifies the lead (`QUALIFIED`, `CALLBACK_REQUESTED`, `NOT_INTERESTED`, `NO_ANSWER`), generates a 2-line summary, and updates the exact row in Google Sheets.
6. **Automated Follow-Up:** Qualified leads immediately receive a WhatsApp template message (brochure, booking link, or confirmation). Missed calls increment the `Attempts` counter for scheduled retries.

---

## 3. Recommended Google Sheet Schema
Match rows using `Lead ID` (never row numbers, to prevent sorting errors).

| Column Group | Columns |
| :--- | :--- |
| **Meta Lead Data** | `Lead ID` \| `Timestamp` \| `Name` \| `Phone (+91...)` \| `Campaign / Ad Name` \| `Form Answer` |
| **Call Control** | `Call Status` (`PENDING`, `CALLING`, `COMPLETED`, `RETRY`) \| `Attempts` \| `Last Called At` |
| **AI Remark & Outcome** | `Disposition` \| `AI Summary (2 lines)` \| `Next Action / Slot` \| `Recording URL` |

---

## 4. Complete Cost Breakdown in INR (All Usage + Hosting)
*Exchange rate assumption: **~₹92.40 per USD** (excludes 18% GST and local carrier taxes).*

### A. Per-Minute & Per-Call Variable Costs
Assuming an average **3-minute AI voice call** per lead/user:

| Component | Service / Model | Cost / Minute (INR) | Cost / 3-Min Call (INR) |
| :--- | :--- | :--- | :--- |
| **Orchestration** | **Google ADK** (Open Source, Apache 2.0) | ₹0.00 | ₹0.00 |
| **LLM (Brain)** | **Gemini 2.5 Flash** (via ADK) | ~₹0.50 – ₹1.50 | ~₹1.50 – ₹4.50 |
| **Voice AI (Option A)** | **ElevenLabs TTS API** (Flash/Turbo) | ~₹2.80 – ₹3.70 | ~₹8.40 – ₹11.10 |
| **Voice AI (Option B)** | **ElevenLabs Conversational AI** ($0.08/min) | ~₹7.40 | ~₹22.20 |
| **Telephony (Twilio)** | **Twilio India Outbound + Media Streams** | ~₹5.00 – ₹6.85 | ~₹15.00 – ₹20.55 |
| **WhatsApp Follow-Up** | **Meta WhatsApp Cloud API** (1 Utility/Marketing msg) | — | ~₹0.15 – ₹0.90 / user |
| **Google Sheets & Meta** | **Sheets API + Meta Lead Ads Webhook** | ₹0.00 | ₹0.00 |

### B. Fixed Monthly Hosting & Infrastructure Costs
| Item | Service / Setup | Monthly Cost (INR) | Notes |
| :--- | :--- | :--- | :--- |
| **Backend Hosting** | VPS (Hetzner/DigitalOcean) or **Google Cloud Run** | ₹0 – ₹500 / mo | Handles thousands of webhooks/calls |
| **Phone Number** | Twilio Dedicated Number Rental | ~₹105 – ₹185 / mo | $1.15 – $2.00/mo |
| **Automation Tool** | Custom FastAPI + Google ADK (No Zapier/Make/Wati) | ₹0 / mo | Eliminates ₹2,500–₹4,500/mo SaaS fees |
| **Total Fixed Overhead** | | **~₹105 – ₹685 / mo** | Shared across all users |

---

## 5. Total All-In Cost Per User (INR)

| Stack Option | 1 × 3-Min Call / User | 5 × 3-Min Calls / User (15 mins) |
| :--- | :--- | :--- |
| **ElevenLabs Flash API + ADK + Twilio + WA** | **~₹25 – ₹37 / user** | **~₹125 – ₹185 / user / mo** |
| **ElevenLabs ConvAI + ADK + Twilio + WA** | **~₹39 – ₹48 / user** | **~₹195 – ₹240 / user / mo** |
| **Cost-Optimized (Exotel/Plivo + Flash + ADK + WA)** | **~₹12 – ₹19 / user** | **~₹60 – ₹95 / user / mo** |

### Monthly Budget Projections (All-In: Calling + AI + WhatsApp + Hosting)
* **100 Leads/month** (1 × 3-min call each, 300 mins):
  * *With Twilio + ElevenLabs Flash:* **~₹2,800 – ₹4,200 / month**
  * *With Exotel/Plivo + ElevenLabs Flash:* **~₹1,400 – ₹2,400 / month**
* **1,000 Leads/month** (1 × 3-min call each, 3,000 mins):
  * *With Twilio + ElevenLabs Flash:* **~₹25,500 – ₹37,500 / month**
  * *With Exotel/Plivo + ElevenLabs Flash:* **~₹12,500 – ₹19,500 / month**

---

## 6. Key Cost & Reliability Optimizations
1. **Replace Twilio with Exotel or Plivo for India:** Drops telephony rates from ~₹5.00–₹6.85/min down to **~₹0.60–₹0.90/min**, cutting per-user cost nearly in half.
2. **Use Gemini Live API (Optional):** Inside Google ADK, switching from ElevenLabs to Gemini Live API (`runner.run_live()`) removes the ElevenLabs fee entirely if custom cloned voices are not required.
3. **Skip Third-Party WhatsApp Platforms:** Connecting directly to the **Meta WhatsApp Cloud API** saves Wati/Interakt monthly subscription fees.
4. **Enforce Calling Hours:** Always validate timestamps in FastAPI so late-night Meta leads queue for 9:30 AM IST the next morning.
5. **High-Intent Meta Forms:** Add a brief consent line (*"We will call you shortly regarding your inquiry"*) to boost answer rates and reduce wasted dial attempts.

---

## 7. Implementation Checklist
- [ ] Create Google Cloud Project, enable **Google Sheets API**, download `service_account.json`, and share the Sheet as *Editor*.
- [ ] Set up **Meta Developer App** with `leadgen` webhook and **WhatsApp Cloud API** template approval.
- [ ] Import Twilio (or Indian SIP/Exotel) number into **ElevenLabs** and configure the post-call webhook URL.
- [ ] Deploy FastAPI + Google ADK container to **Cloud Run** or a low-cost VPS.
- [ ] Test end-to-end with a Meta Lead Ads Testing Tool submission before launching live ads.