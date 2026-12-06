<div align="center">

# 🎙️ VoicePulse AI — Bilingual AI Voice Calling Management System

**Production-minded outbound AI voice calling platform supporting natural Telugu, English, and Telugu–English code-switching conversations.**

[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18-61DAFB?style=flat-square&logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.6-3178C6?style=flat-square&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-15-4169E1?style=flat-square&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Lyzr AI](https://img.shields.io/badge/AI-Lyzr%20Agent%20Studio-6366F1?style=flat-square)](https://www.lyzr.ai/)
[![Exotel India](https://img.shields.io/badge/Telephony-Exotel%20India%20%7C%20Mock-10B981?style=flat-square)](https://exotel.com/)

</div>

---

## ✨ Overview

**VoicePulse AI** lets an administrator manage customers, verify calling consent & TRAI/DND eligibility, and trigger outbound AI voice calls directly to a customer's saved mobile number with **one click**.

> **Core Principle:** The AI speaks **directly to the customer**—not the administrator. Phone numbers are always fetched and verified on the backend from PostgreSQL, never trusted from untrusted client payloads.

### Key Highlights

- **Bilingual Conversational AI (Telugu + English)**: Configured for natural Telugu, English, and Telugu–English code-switching with customizable business name, call purpose, and system instructions.
- **Separated AI & Telephony Architecture**:
  - **AI Layer ([`LyzrVoiceAgentService`](backend/app/integrations/lyzr/voice_agent.py))**: Handles conversation logic, turn inference, and post-call transcript summarization via official Lyzr APIs (zero OpenAI dependency).
  - **Telephony Layer ([`TelephonyProvider`](backend/app/integrations/telephony/base.py))**: Provider-independent adapter supporting **Safe Mock Simulation** (`MockTelephonyProvider`) for zero-cost testing and **Exotel India** (`ExotelTelephonyProvider`) for real Indian outbound calls + bidirectional WebSocket audio streaming.
- **TRAI / DND & Safety Guardrails**:
  - Outbound consent tracking (`call_consent_records` audit trail)
  - DND (Do Not Disturb) blocking
  - E.164 phone number validation & normalization (`+91...` default)
  - Duplicate active call & cooldown prevention
  - Per-admin sliding-window rate limiting
  - `ALLOW_LIVE_CALLS=false` safe default so no accidental real calls or charges occur during development
- **Modern SaaS Dashboard**: Linear/Vercel-inspired UI with light & dark mode, live PostgreSQL analytics, searchable/paginated customer table, masked-number call confirmation modal, call history filters, Telugu/English transcript viewer, and audio recording player.

---

## 🏗️ System Architecture

```mermaid
flowchart LR
    A["Admin Dashboard<br/>(React + Vite + TanStack Query)"] -->|"1. Click Voice Call & Confirm"| B["FastAPI Backend<br/>POST /api/calls/{id}/initiate"]
    B -->|"2. Verify JWT, Consent, DND,<br/>Cooldown & Saved E.164 Number"| C[("PostgreSQL 15<br/>Customers, Calls, Consent, Webhooks")]
    B -->|"3a. Mock Mode (Default)"| D["MockTelephonyProvider<br/>Simulated Bilingual Lifecycle"]
    B -->|"3b. Live Mode (ALLOW_LIVE_CALLS=true)"| E["Exotel India Connect Voice AI<br/>api.in.exotel.com"]
    E <-->|"4. Bidirectional Audio Stream"| F["WebSocket Media Bridge<br/>/ws/telephony/media/{call_id}"]
    E -->|"5. StatusCallback Webhook"| G["POST /api/webhooks/telephony"]
    F <-->|"6. Turn Inference & Summary"| H["Lyzr Agent Studio API<br/>agent-prod / voice-livekit"]
    H -->|"7. Post-Call Webhook (HMAC-SHA256)"| I["POST /api/webhooks/lyzr"]
    G --> C
    I --> C
```

---

## 🚀 Features

| Module | Capabilities |
| :--- | :--- |
| **Dashboard** | Live stats from PostgreSQL (Total Customers, Total Calls, Successful Calls, Failed/Missed, Total Duration), 7-day call activity chart, status breakdown, recent calls, and quick actions. |
| **Customer Management** | Add, view, edit, delete customers; E.164 mobile validation (`+91` default); duplicate phone check; search & pagination; consent & DND status; dedicated **Voice Call** button per row. |
| **Voice Call Workflow** | Confirmation modal with customer name & masked phone (`+91 ••••••3210`), eligibility verification, mock scenario selector (Bilingual Telugu+English, English, No Answer, Busy, Failed), and real-time status tracking. |
| **Call History & Detail** | Filter by status, date range, and search query; full Telugu/English transcript viewer; AI-generated summary & call outcome; recording player; interactive mock lifecycle stepper. |
| **AI & Telephony Settings** | Edit Business Name, Call Purpose, Default Languages, Lyzr Agent ID, and System Prompt; live **Verify** button for Lyzr Voice Agent & Exotel readiness. |

---

## 🛠️ Tech Stack

- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, TanStack Query, React Router, Lucide Icons, Sonner Toasts
- **Backend**: Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, `httpx`, `phonenumbers`, `bcrypt`, `python-jose`
- **Database**: PostgreSQL 15
- **AI Platform**: Lyzr Agent Studio (`voice-livekit.studio.lyzr.ai`, `agent-prod.studio.lyzr.ai`, `scheduler.studio.lyzr.ai`)
- **Telephony**: Exotel Connect Voice AI API (India) + Built-in Mock Provider

---

## 📂 Project Structure

```text
voice-Ai-call-agent/
├── backend/
│   ├── alembic/                      # Alembic migrations & environment
│   ├── app/
│   │   ├── api/
│   │   │   ├── deps.py               # JWT admin dependency
│   │   │   └── routes/               # auth, customers, calls, webhooks, dashboard, settings, media_ws
│   │   ├── core/                     # config, security (JWT/bcrypt/HMAC), phone (E.164), rate_limit, logging
│   │   ├── database/                 # SQLAlchemy engine & session
│   │   ├── integrations/
│   │   │   ├── lyzr/                 # client.py, voice_agent.py, schemas.py
│   │   │   └── telephony/            # base.py, mock.py, exotel.py, provider.py, webhooks.py, schemas.py
│   │   ├── models/                   # AdminUser, Customer, CallConsentRecord, Call, WebhookEvent, AgentConfig
│   │   ├── schemas/                  # Pydantic request/response models
│   │   ├── services/                 # customer_service, call_service, dashboard_service, seed_service
│   │   └── main.py                   # FastAPI application entrypoint
│   ├── tests/                        # Pytest API & integration test suite
│   ├── pyproject.toml
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── components/               # CallConfirmModal, CustomerFormModal, CustomerDetailDrawer, StatusBadge
│   │   ├── hooks/                    # useAuth, useTheme
│   │   ├── layouts/                  # DashboardLayout (Sidebar, Topbar, Theme & Mode indicators)
│   │   ├── lib/                      # Date, duration & className utilities
│   │   ├── pages/                    # Login, Dashboard, Customers, CallHistory, CallDetail, Settings
│   │   ├── services/                 # Typed API client & endpoint wrappers
│   │   └── types/                    # TypeScript interfaces
│   ├── package.json
│   └── .env.example
├── docker-compose.yml                # PostgreSQL 15 container
└── README.md
```

---

## ⚡ Quick Start (Local Development)

### 1. Start PostgreSQL

**Option A — Docker Compose:**
```bash
docker compose up -d
```

**Option B — Local PostgreSQL:**
```bash
createdb voice_ai_call_agent
```

### 2. Setup & Run Backend

```bash
cd backend
cp .env.example .env
# Update DATABASE_URL in backend/.env if using custom Postgres credentials

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Run database migrations
alembic upgrade head

# Start FastAPI server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

> On first startup, the backend seeds the default admin (`admin@voicepulse.ai` / `Admin@12345`) and default bilingual AI agent configuration. **No fake customers or calls are ever seeded.**

### 3. Setup & Run Frontend

```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```

Open **`http://localhost:5173`** in your browser (Swagger API docs at **`http://localhost:8000/docs`**).

---

## 🔌 API Reference

| Category | Method & Endpoint | Description |
| :--- | :--- | :--- |
| **Health** | `GET /health` | Service status, active telephony mode & live-call flag |
| **Auth** | `POST /api/auth/login` | Admin login (returns JWT Bearer token) |
| **Auth** | `GET /api/auth/me` | Current authenticated admin profile |
| **Auth** | `POST /api/auth/change-password` | Update admin password |
| **Customers** | `POST /api/customers` | Create customer with E.164 phone & duplicate validation |
| **Customers** | `GET /api/customers` | Search & paginate customers with call counts/status |
| **Customers** | `GET /api/customers/{id}` | Customer detail |
| **Customers** | `PUT /api/customers/{id}` | Update customer & log consent changes |
| **Customers** | `POST /api/customers/{id}/consent` | Record explicit consent / DND update |
| **Customers** | `DELETE /api/customers/{id}` | Delete customer |
| **Calls** | `POST /api/calls/{customer_id}/initiate` | Initiate outbound AI call (Mock or Exotel) |
| **Calls** | `GET /api/calls` | Search & filter call history (status, date range) |
| **Calls** | `GET /api/calls/{call_id}` | Detailed call record, transcript, AI summary & recording |
| **Calls** | `POST /api/calls/{call_id}/mock-progress` | Advance/complete a mock simulation call |
| **Calls** | `POST /api/calls/{call_id}/cancel` | Cancel an active call (when supported by provider) |
| **Dashboard** | `GET /api/dashboard/stats` | Real-time aggregated call & customer metrics |
| **Dashboard** | `GET /api/dashboard/recent-calls` | Latest call records |
| **Dashboard** | `GET /api/dashboard/overview` | Combined stats, recent calls & recent customers |
| **Settings** | `GET / PUT /api/settings/agent` | View/update bilingual AI agent prompt & business context |
| **Settings** | `GET /api/settings/integrations` | Check Lyzr & Exotel configuration & verify Lyzr agent |
| **Webhooks** | `POST /api/webhooks/telephony` | Exotel `StatusCallback` receiver (HMAC-SHA256 optional/verified) |
| **Webhooks** | `POST /api/webhooks/lyzr` | Lyzr post-call webhook receiver (`X-Webhook-Signature`) |
| **Media WS** | `WS /ws/telephony/media/{call_id}` | Bidirectional WebSocket stream for Exotel Connect Voice AI |

---

## 🧪 Running Tests

Tests run against a dedicated PostgreSQL test database (`voice_ai_call_agent_test`) with mocked HTTP transports—**never placing real phone calls**:

```bash
createdb voice_ai_call_agent_test   # one-time setup
cd backend
.venv/bin/pytest -v
```

Frontend production type-check & build:
```bash
cd frontend
npm run build
```

---

## 📞 Enabling Live Outbound Calls (Lyzr AI + Exotel India)

By default, `ALLOW_LIVE_CALLS=false` and `TELEPHONY_PROVIDER=mock`. When you are ready for live Indian mobile calling:

1. **Configure Lyzr AI** ([lyzr.ai](https://www.lyzr.ai/)):
   ```env
   LYZR_API_KEY=your_lyzr_api_key
   LYZR_AGENT_ID=your_lyzr_voice_agent_id
   LYZR_USER_ID=your_lyzr_account_email
   LYZR_WEBHOOK_SECRET=your_optional_hmac_secret
   ```
2. **Configure Exotel India** (requires KYC/TRAI DLT registration & an ExoPhone):
   ```env
   TELEPHONY_PROVIDER=exotel
   ALLOW_LIVE_CALLS=true
   PUBLIC_BASE_URL=https://your-public-backend-domain.com

   EXOTEL_ACCOUNT_SID=your_exotel_sid
   EXOTEL_API_KEY=your_exotel_api_key
   EXOTEL_API_TOKEN=your_exotel_api_token
   EXOTEL_SUBDOMAIN=api.in.exotel.com
   EXOTEL_CALLER_ID=your_exophone_number
   EXOTEL_WEBHOOK_SECRET=your_optional_hmac_secret
   ```
3. Restart the backend and click **Verify** in **AI & Telephony Settings** to confirm live connectivity.

---

## 🔐 Security & Compliance Notes

- **Never commit `.env` files**: Both `backend/.env` and `frontend/.env` are excluded in `.gitignore`.
- **Indian Outbound Calling (TRAI / DND)**: Always maintain verifiable customer opt-in consent (`REQUIRE_CALL_CONSENT=true`) and respect DND registries (`BLOCK_DND_NUMBERS=true`).
- **Admin Credentials**: Change `DEFAULT_ADMIN_PASSWORD` and `SECRET_KEY` before deploying to any shared or production environment.
