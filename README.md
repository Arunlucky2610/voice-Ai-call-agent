<div align="center">

# VoicePulse AI

### Multilingual AI Voice Calling Management System

[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18-61DAFB?style=for-the-badge&logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.6-3178C6?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-15-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Lyzr AI](https://img.shields.io/badge/Lyzr_AI-Voice_Agent-6366F1?style=for-the-badge)](https://www.lyzr.ai/)
[![Exotel](https://img.shields.io/badge/Exotel-India_Outbound-10B981?style=for-the-badge)](https://exotel.com/)

A full-stack, production-minded **AI Voice Calling Management System** built for administrators to manage customers, enforce Indian outbound calling compliance (consent & DND), and trigger AI voice calls that speak directly to customers in **multiple languages—including Telugu, English, Hindi, Tamil, Kannada, Malayalam, and other STT/TTS-supported languages—not Telugu only**.

</div>

---

## Table of Contents

- [Core Architecture](#-core-architecture)
- [Multilingual AI Voice Support](#-multilingual-ai-voice-support)
- [Implemented Features](#-implemented-features)
- [Tech Stack](#-tech-stack)
- [Project Structure](#-project-structure)
- [Quick Start](#-quick-start)
- [Environment Configuration](#-environment-configuration)
- [API Endpoints](#-api-endpoints)
- [Testing](#-running-tests)
- [Going Live (Lyzr AI + Exotel India)](#-enabling-live-outbound-calls-india)
- [Security & Compliance](#-security--compliance)

---

## Core Architecture

**VoicePulse AI** strictly separates **AI intelligence** from **telephony transport** and enforces server-side verification on every call:

1. The **AI speaks directly to the customer**, never to the administrator.
2. Phone numbers are **always retrieved from PostgreSQL** by `customer_id`—never accepted blindly from the frontend.
3. **Mock Mode** is enabled by default (`ALLOW_LIVE_CALLS=false`) so the entire workflow can be tested safely at zero cost.

```mermaid
flowchart LR
    UI["Admin Dashboard<br/>React + TypeScript + TanStack Query"] -->|"1. Confirm Masked Number & Initiate"| API["FastAPI Backend<br/>POST /api/calls/{id}/initiate"]
    API -->|"2. Verify JWT, Consent, DND,<br/>Cooldown & Saved E.164 Number"| DB[("PostgreSQL 15<br/>Customers · Calls · Consent · Webhooks")]
    API -->|"3a. Development (Default)"| MOCK["MockTelephonyProvider<br/>Bilingual Simulation & Transcripts"]
    API -->|"3b. Live Mode (ALLOW_LIVE_CALLS=true)"| EXO["Exotel Connect Voice AI<br/>api.in.exotel.com"]
    EXO <-->|"4. Bidirectional Audio Stream"| WS["WebSocket Media Bridge<br/>/ws/telephony/media/{call_id}"]
    EXO -->|"5. StatusCallback Events"| WH1["POST /api/webhooks/telephony"]
    WS <-->|"6. Turn Inference & Summary"| LYZR["Lyzr Agent Studio API<br/>agent-prod · voice-livekit"]
    LYZR -->|"7. Post-Call Webhook (HMAC-SHA256)"| WH2["POST /api/webhooks/lyzr"]
    WH1 --> DB
    WH2 --> DB
```

---

## Multilingual AI Voice Support

**VoicePulse AI supports multiple languages—not Telugu only.** The voice pipeline is designed for multilingual Indian and English customer conversations with per-customer language preferences and automatic mid-call adaptation.

### 1. Supported Languages & Language Codes

| Language | Native Name | BCP-47 Code | Configured STT / TTS Providers |
| :--- | :--- | :--- | :--- |
| **Telugu** | తెలుగు | `te-IN` | Sarvam / Deepgram STT · Sarvam / ElevenLabs TTS |
| **English (India)** | English | `en-IN` | Sarvam / Deepgram STT · ElevenLabs / Cartesia TTS |
| **Hindi** | हिन्दी | `hi-IN` | Sarvam / Deepgram STT · Sarvam / ElevenLabs TTS |
| **Tamil** | தமிழ் | `ta-IN` | Sarvam STT · Sarvam / ElevenLabs TTS |
| **Kannada** | ಕನ್ನಡ | `kn-IN` | Sarvam STT · Sarvam TTS |
| **Malayalam** | മലയാളം | `ml-IN` | Sarvam STT · Sarvam TTS |
| **Additional Languages** | — | Any BCP-47 | Extensible via Lyzr LiveKit STT/TTS plugins |

### 2. Automatic Language Detection
- Implemented in [`backend/app/core/languages.py`](backend/app/core/languages.py) (`detect_text_language` and `resolve_turn_language`) and configured via `DEFAULT_LANGUAGE_MODE=auto`.
- When a customer speaks, the STT engine and turn resolver detect the language automatically. If detection confidence is low or ambiguous, the AI agent politely asks the customer which language they prefer rather than guessing.

### 3. Same-Language Response Behavior
- The active language is injected into the Lyzr Voice Agent session context (`build_call_instructions` in [`voice_agent.py`](backend/app/integrations/lyzr/voice_agent.py)), instructing the LLM and TTS engine to reply in the exact language the customer is speaking.
- Per-customer language preferences (`preferred_language`: `auto`, `te-IN`, `en-IN`, `hi-IN`, `ta-IN`, `kn-IN`, `ml-IN`) are stored in PostgreSQL and editable in the **Add/Edit Customer** modal.

### 4. Mid-Call Language Switching
- Customers can switch languages naturally mid-call (e.g., starting in **Telugu**, switching to **English**, then switching to **Hindi**).
- `resolve_turn_language` updates `active_language` on each turn while preserving the shared `session_id` (`call_{call_id}`), ensuring full conversation context is retained across language switches.

### 5. STT / TTS Provider Configuration
- Configure `MULTILINGUAL_STT_PROVIDER`, `MULTILINGUAL_TTS_PROVIDER`, `DEFAULT_LANGUAGE_MODE`, and `SUPPORTED_LANGUAGES` in `backend/.env`.
- In **Lyzr Agent Studio** (`voice-livekit.studio.lyzr.ai`), configure your Voice Agent in **Pipeline Mode** with multilingual/Indic STT and TTS plugins (such as Sarvam AI, Deepgram, or ElevenLabs) matching your target languages.

### 6. Adding More Languages in the Future
1. Confirm your chosen STT and TTS providers in Lyzr LiveKit support the target BCP-47 language code.
2. Add a `LanguageProfile` entry to `SUPPORTED_LANGUAGES` in [`backend/app/core/languages.py`](backend/app/core/languages.py) and its script/detector rule if needed.
3. Append the code to `SUPPORTED_LANGUAGES` in `backend/.env` and add the `<option>` to `CustomerFormModal.tsx`.
4. Add language detection & switching tests, then verify with real audio before marking `verified_real_audio=True`.

### 7. Language Verification Status (Honest Audit)

| Language | STT Provider / Model | STT Verified | TTS Provider / Model | TTS Verified | Real Audio Tested | Language Switching Tested | Final Status | Failure Reason, If Any |
| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :--- | :--- |
| **Telugu (`te-IN`)** | Sarvam (`saaras:v2`) / Deepgram (via Lyzr LiveKit) | No | Sarvam (`bulbul`) / ElevenLabs (via Lyzr LiveKit) | No | No | Mock Only | **Configured** (Pending) | Missing `LYZR_API_KEY`, `LYZR_AGENT_ID`, and live STT/TTS provider keys |
| **English (`en-IN`)** | Sarvam (`saaras:v2`) / Deepgram Nova-2 (via Lyzr LiveKit) | No | ElevenLabs / Cartesia / Sarvam (via Lyzr LiveKit) | No | No | Mock Only | **Configured** (Pending) | Missing `LYZR_API_KEY`, `LYZR_AGENT_ID`, and live STT/TTS provider keys |
| **Hindi (`hi-IN`)** | Sarvam (`saaras:v2`) / Deepgram (via Lyzr LiveKit) | No | Sarvam (`bulbul`) / ElevenLabs (via Lyzr LiveKit) | No | No | Mock Only | **Configured** (Pending) | Missing `LYZR_API_KEY`, `LYZR_AGENT_ID`, and live STT/TTS provider keys |
| **Tamil (`ta-IN`)** | Sarvam (`saaras:v2`) (via Lyzr LiveKit) | No | Sarvam (`bulbul`) / ElevenLabs (via Lyzr LiveKit) | No | No | Mock Only | **Configured** (Pending) | Missing `LYZR_API_KEY`, `LYZR_AGENT_ID`, and live STT/TTS provider keys |
| **Kannada (`kn-IN`)** | Sarvam (`saaras:v2`) (via Lyzr LiveKit) | No | Sarvam (`bulbul`) (via Lyzr LiveKit) | No | No | Mock Only | **Configured** (Pending) | Missing `LYZR_API_KEY`, `LYZR_AGENT_ID`, and live STT/TTS provider keys |
| **Malayalam (`ml-IN`)** | Sarvam (`saaras:v2`) (via Lyzr LiveKit) | No | Sarvam (`bulbul`) (via Lyzr LiveKit) | No | No | Mock Only | **Configured** (Pending) | Missing `LYZR_API_KEY`, `LYZR_AGENT_ID`, and live STT/TTS provider keys |

---

## Implemented Features

| Area | Capabilities |
| :--- | :--- |
| **Authentication** | JWT Bearer authentication, `bcrypt` password hashing, protected API routes, and password rotation endpoint. |
| **Dashboard** | Real-time PostgreSQL metrics (Total Customers, Total Calls, Successful Calls, Failed/Missed, Total Talk Duration), 7-day call activity chart, status breakdown, and recent activity. |
| **Customer Management** | Create, view, edit, and delete customers; E.164 phone validation (`+91` default); duplicate phone prevention; search & pagination; consent/DND flags; per-row **Voice Call** button. |
| **Outbound Voice Calls** | Confirmation dialog with masked phone (`+91 ••••••3210`), consent & DND checks, sliding-window rate limiter, duplicate/cooldown guard, and full status lifecycle (`Pending` → `Initiating` → `Ringing` → `In Progress` → `Completed` / `Failed` / `No Answer` / `Busy` / `Cancelled`). |
| **Call History & Detail** | Search & filter by status and date range; Telugu/English UTF-8 transcript viewer; AI-generated summary & outcome; audio recording player; interactive mock call stepper. |
| **AI & Telephony Settings** | Editable Business Name, Call Purpose, Default Languages (`te-IN / en-IN`), Lyzr Agent ID, and System Instructions; live integration status & Lyzr agent verification. |

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, TanStack Query v5, React Router v6, Lucide Icons, Sonner |
| **Backend** | Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, `httpx`, `phonenumbers`, `bcrypt`, `python-jose` |
| **Database** | PostgreSQL 15 (Local or Docker Compose) |
| **AI Platform** | Lyzr Agent Studio (`voice-livekit.studio.lyzr.ai`, `agent-prod.studio.lyzr.ai`, `scheduler.studio.lyzr.ai`) |
| **Telephony** | Exotel Connect Voice AI API (India) + Built-in Mock Provider |

---

## Project Structure

```text
voice-Ai-call-agent/
├── backend/
│   ├── alembic/                      # Database migration scripts
│   ├── app/
│   │   ├── api/
│   │   │   ├── deps.py               # JWT admin auth dependency
│   │   │   └── routes/               # auth, customers, calls, webhooks, dashboard, settings, media_ws
│   │   ├── core/                     # config, security, phone (E.164), rate_limit, logging
│   │   ├── database/                 # SQLAlchemy engine & session factory
│   │   ├── integrations/
│   │   │   ├── lyzr/                 # client.py, voice_agent.py, schemas.py
│   │   │   └── telephony/            # base.py, mock.py, exotel.py, provider.py, webhooks.py, schemas.py
│   │   ├── models/                   # AdminUser, Customer, CallConsentRecord, Call, WebhookEvent, AgentConfiguration
│   │   ├── schemas/                  # Pydantic validation & serialization schemas
│   │   ├── services/                 # customer_service, call_service, dashboard_service, seed_service
│   │   └── main.py                   # FastAPI application & router registration
│   ├── tests/                        # Pytest API & integration tests
│   ├── pyproject.toml
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── components/               # CallConfirmModal, CustomerFormModal, CustomerDetailDrawer, StatusBadge
│   │   ├── hooks/                    # useAuth, useTheme (Light/Dark)
│   │   ├── layouts/                  # Responsive SaaS Sidebar & Topbar layout
│   │   ├── lib/                      # Date, duration & styling helpers
│   │   ├── pages/                    # Login, Dashboard, Customers, CallHistory, CallDetail, Settings
│   │   ├── services/                 # Typed fetch wrapper & API endpoint clients
│   │   └── types/                    # TypeScript domain interfaces
│   ├── package.json
│   └── .env.example
├── docker-compose.yml                # PostgreSQL 15 container
└── README.md
```

---

## Quick Start

### 1. Database (PostgreSQL)

Choose either Docker Compose or your local PostgreSQL installation:

```bash
# Option A: Docker Compose
docker compose up -d

# Option B: Local PostgreSQL
createdb voice_ai_call_agent
```

### 2. Backend Setup

```bash
cd backend
cp .env.example .env
# Edit backend/.env with your PostgreSQL DATABASE_URL and secrets

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Apply database migrations
alembic upgrade head

# Start the FastAPI server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

> On initial startup, the backend automatically seeds:
> - **Default Admin**: `admin@voicepulse.ai` / `Admin@12345` *(configurable via `.env`)*
> - **Default Agent Configuration**: Bilingual Telugu & English voice instructions
> - **Zero fake customers or calls** are ever created.

### 3. Frontend Setup

```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```

Access the application:
- **Frontend Console**: `http://localhost:5173`
- **Swagger API Docs**: `http://localhost:8000/docs`

---

## Environment Configuration

Key variables in [`backend/.env.example`](backend/.env.example):

| Variable | Default | Description |
| :--- | :--- | :--- |
| `DATABASE_URL` | `postgresql+psycopg2://...` | PostgreSQL connection string |
| `SECRET_KEY` | — | Strong random JWT signing secret |
| `ALLOW_LIVE_CALLS` | `false` | Safety lock; must be `true` for real PSTN calls |
| `TELEPHONY_PROVIDER` | `mock` | `mock` for safe simulation, `exotel` for live India calls |
| `REQUIRE_CALL_CONSENT` | `true` | Blocks calls to customers without consent |
| `BLOCK_DND_NUMBERS` | `true` | Blocks calls to DND-flagged numbers (TRAI compliance) |
| `CALL_RATE_LIMIT_PER_MINUTE` | `10` | Max call initiations per admin per minute |
| `ACTIVE_CALL_COOLDOWN_SECONDS` | `60` | Cooldown window to prevent accidental duplicate calls |
| `LYZR_API_KEY` | — | Lyzr Studio API key (`x-api-key`) |
| `LYZR_AGENT_ID` | — | Lyzr Voice Agent ID |
| `EXOTEL_*` | — | Exotel Account SID, API Key, Token, Subdomain & ExoPhone |

---

## API Endpoints

| Group | Method & Path | Purpose |
| :--- | :--- | :--- |
| **Health** | `GET /health` | Health & active provider status |
| **Auth** | `POST /api/auth/login` · `GET /api/auth/me` · `POST /api/auth/change-password` | Admin authentication & profile |
| **Customers** | `GET / POST /api/customers` · `GET / PUT / DELETE /api/customers/{id}` | Customer CRUD, search & pagination |
| **Consent** | `POST /api/customers/{id}/consent` | Update customer consent & DND audit log |
| **Calls** | `POST /api/calls/{customer_id}/initiate` | Initiate outbound AI call (Mock or Exotel) |
| **Calls** | `GET /api/calls` · `GET /api/calls/{id}` | Searchable call history & detailed transcript/summary |
| **Calls** | `POST /api/calls/{id}/mock-progress` · `POST /api/calls/{id}/cancel` | Mock simulation stepper & call cancellation |
| **Dashboard** | `GET /api/dashboard/stats` · `GET /api/dashboard/recent-calls` · `GET /api/dashboard/overview` | Real-time PostgreSQL analytics |
| **Settings** | `GET / PUT /api/settings/agent` · `GET /api/settings/integrations` | AI prompt config & Lyzr/Exotel readiness |
| **Webhooks** | `POST /api/webhooks/telephony` · `POST /api/webhooks/lyzr` | Provider `StatusCallback` & Lyzr post-call webhooks |
| **Media WS** | `WS /ws/telephony/media/{call_id}` | Bidirectional WebSocket bridge for Exotel Voice AI |

---

## Running Tests

Tests run against a separate PostgreSQL database (`voice_ai_call_agent_test`) with mocked external HTTP calls—**never placing real phone calls**:

```bash
createdb voice_ai_call_agent_test   # one-time setup
cd backend
.venv/bin/pytest -v
```

Frontend TypeScript check & production build:

```bash
cd frontend
npm run build
```

---

## Enabling Live Outbound Calls (India)

1. **Lyzr AI ([lyzr.ai](https://www.lyzr.ai/))**: Add `LYZR_API_KEY`, `LYZR_AGENT_ID`, `LYZR_USER_ID`, and optional `LYZR_WEBHOOK_SECRET` to `backend/.env`.
2. **Exotel India**: Complete Exotel KYC / TRAI DLT registration, obtain an ExoPhone (`EXOTEL_CALLER_ID`), and enable the **Connect Voice AI API** (`api.in.exotel.com`).
3. **Public HTTPS/WSS URL**: Deploy or tunnel your backend (e.g., Cloud Run, Render, Railway, or ngrok) and set `PUBLIC_BASE_URL=https://your-domain.com` so Exotel can reach `/api/webhooks/telephony` and `/ws/telephony/media/{call_id}`.
4. **Activate Live Mode**: Set `TELEPHONY_PROVIDER=exotel` and `ALLOW_LIVE_CALLS=true`, restart the backend, and click **Verify** on the **AI & Telephony** settings page.

---

## Security & Compliance

- `backend/.env` and `frontend/.env` are excluded from Git via `.gitignore`.
- Webhook payloads support HMAC-SHA256 signature validation (`X-Webhook-Signature` / `X-Exotel-Signature`), enforced in production (`APP_ENV=production`).
- Rotate `SECRET_KEY` and `DEFAULT_ADMIN_PASSWORD` before deploying to production.
- **Indian Telecom Compliance (TRAI / DLT / Exotel)**:
  - Complete Exotel business KYC and TRAI DLT entity/header registration before requesting an ExoPhone.
  - Maintain explicit customer opt-in (`REQUIRE_CALL_CONSENT=true`) and respect DND registries (`BLOCK_DND_NUMBERS=true`).

---

## Asterisk Open-Source Telephony & Local SIP Softphone Testing

VoicePulse AI includes an **Asterisk ARI** provider ([`asterisk.py`](backend/app/integrations/telephony/asterisk.py)) for open-source PBX integration and zero-cost local SIP softphone testing—without calling real mobile numbers.

1. **Start Local Asterisk (Native Apple Silicon `arm64` Docker Image)**:
   ```bash
   docker compose --profile asterisk up -d --build
   ```
   Built from [`asterisk/Dockerfile`](asterisk/Dockerfile) (`debian:bookworm-slim` + official `asterisk` package), with ports bound strictly to `127.0.0.1` (`5060`, `8088`, `10000-10020`) and credentials injected from environment variables (`ASTERISK_ARI_PASSWORD`, `ASTERISK_EXT_1001_PASSWORD`, `ASTERISK_EXT_1002_PASSWORD`).
2. **Register a Local SIP Softphone** (e.g., Zoiper, Linphone, or MicroSIP):
   - SIP Server: `127.0.0.1:5060` (UDP)
   - Username: `1001` · Password: `softphone-1001-dev`
3. **Configure `backend/.env` for Local Softphone Testing**:
   ```env
   TELEPHONY_PROVIDER=asterisk
   ALLOW_LIVE_CALLS=true
   ASTERISK_ARI_URL=http://localhost:8088/ari
   ASTERISK_ARI_USERNAME=voicepulse
   ASTERISK_ARI_PASSWORD=change-asterisk-ari-password
   ASTERISK_SIP_ENDPOINT=PJSIP/1001
   ```
4. **Audio Integration Note**:
   - Asterisk connects to **LiveKit + Lyzr Voice Agent** via a PJSIP trunk to LiveKit SIP or ARI `externalMedia` RTP (`slin16`). Lyzr's `/v3/inference/chat/` is text-only and does not stream raw audio.
   - Calling real Indian mobile numbers through Asterisk requires connecting an external, KYC/DLT-compliant Indian SIP trunk.

---

## Troubleshooting Guide

| Symptom | Likely Cause | Fix |
| :--- | :--- | :--- |
| `Address already in use` on port `8000` | Another `uvicorn` process is already running | Run `lsof -i :8000` and `kill <PID>` or reuse the running server |
| `Live calling is disabled (ALLOW_LIVE_CALLS=false)` | Safe development lock is active | Keep `mock` for dev, or set `ALLOW_LIVE_CALLS=true` after adding live keys |
| `Customer is ineligible` (`400`) | Customer has `dnd_status=true` or `call_consent_given=false` | Update consent / DND status in Customer edit or `/consent` endpoint |
| `409 Conflict` when clicking Voice Call | An active call or 60s cooldown is active for that customer | Wait for the active call to reach a terminal state or cancel it |
| Exotel webhooks not arriving | `PUBLIC_BASE_URL` is `http://localhost:8000` | Use a public `https://` URL (Cloud Run, Render, or `ngrok http 8000`) |
| `401 Unauthorized` on webhooks | `EXOTEL_WEBHOOK_SECRET` or `LYZR_WEBHOOK_SECRET` mismatch | Verify HMAC-SHA256 secret matches in `.env` and provider dashboard |
