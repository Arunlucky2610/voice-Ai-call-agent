<div align="center">

<!-- Animated Wave Header -->
<img src="https://capsule-render.vercel.app/api?type=waving&color=0:4f46e5,50:6366f1,100:0ea5e9&height=210&section=header&text=VoicePulse%20AI&fontSize=56&fontColor=ffffff&fontAlignY=38&desc=Real-Time%20AI%20Voice%20Calling%20%26%20Asterisk%20RTP%20Platform&descAlignY=60&descSize=18&animation=fadeIn" width="100%" alt="VoicePulse AI Banner" />

<!-- Animated Typing Tagline -->
<a href="https://github.com/Arunlucky2610/voice-Ai-call-agent">
  <img src="https://readme-typing-svg.demolab.com?font=Inter&weight=600&size=20&duration=3000&pause=1000&color=6366F1&center=true&vCenter=true&multiline=false&width=760&height=42&lines=Real-Time+AI+Voice+Agent+%E2%80%A2+Asterisk+20+ARI+%26+G.711+ulaw+RTP;Free+Offline+Speech%3A+faster-whisper+STT+%2B+piper-tts+TTS;Credit-Safe+Lyzr+AI+Brain+%2B+SaaS+Contacts+%26+Calling+UI;Multilingual+India%3A+Telugu+%E2%80%A2+English+%E2%80%A2+Hindi+%E2%80%A2+Tamil+%E2%80%A2+Kannada" alt="Typing SVG" />
</a>

<br/>

[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18-61DAFB?style=for-the-badge&logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.6-3178C6?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-15-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Asterisk](https://img.shields.io/badge/Asterisk_20-ARI_%2B_RTP-F97316?style=for-the-badge&logo=asterisk&logoColor=white)](https://www.asterisk.org/)
[![Lyzr AI](https://img.shields.io/badge/Lyzr_AI-Credit_Safe_Brain-6366F1?style=for-the-badge)](https://www.lyzr.ai/)
[![Whisper](https://img.shields.io/badge/faster--whisper-Local_STT-10B981?style=for-the-badge)](https://github.com/SYSTRAN/faster-whisper)
[![Piper TTS](https://img.shields.io/badge/Piper_TTS-Local_Voice-0EA5E9?style=for-the-badge)](https://github.com/rhasspy/piper)

<p>
  <strong>VoicePulse AI</strong> is a full-stack, production-minded <strong>AI Voice Calling Management System</strong> combining a sleek SaaS Contacts &amp; Calling Dashboard, real-time <strong>Asterisk ARI + G.711 u-law RTP</strong> media bridging, zero-cost local <strong>faster-whisper</strong> STT &amp; <strong>Piper</strong> TTS, and a <strong>Credit-Safe Lyzr AI</strong> conversational brain.
</p>

</div>

---

## Navigation

- [Live Architecture](#-live-architecture)
- [Key Capabilities](#-key-capabilities)
- [SaaS Contacts & AI Calling Workflow](#-saas-contacts--ai-calling-workflow)
- [Multilingual India Support](#-multilingual-india-support)
- [Quick Start & Local SIP Testing](#-quick-start--local-sip-testing)
- [API Endpoints & Environment](#-api-endpoints--environment)
- [Testing & Verification](#-testing--verification)
- [Author & Designed By](#-author--designed-by)

---

## Live Architecture

VoicePulse AI keeps **AI intelligence**, **local speech processing**, and **telephony transport** cleanly decoupled, with `ALLOW_LIVE_CALLS=false` by default for zero-risk local development:

```mermaid
flowchart LR
    UI["SaaS Dashboard<br/>React + TypeScript + TanStack Query"] -->|"1. One-Click Row Call (mode=ai_voice)"| API["FastAPI Backend (:8000)<br/>POST /api/settings/asterisk/local-test-call"]
    API -->|"2. ARI Originate (PJSIP/1002)"| AST["Asterisk 20 Docker<br/>Stasis Mixing Bridge"]
    PHONE["macOS SIP Softphone<br/>Telephone / Linphone (1001 / 1002)"] <-->|"3. SIP / G.711 u-law PT 0"| AST
    AST <-->|"4. externalMedia UDP :40000<br/>8kHz u-law (160B / 20ms)"| RTP["Asyncio UDP RTP Bridge<br/>VAD + Barge-In + SSRC 0x56504149"]
    RTP -->|"5. 8kHz -> 16kHz PCM"| STT["faster-whisper (base, int8)<br/>Free Local STT"]
    STT -->|"6. Credit-Safe Guards<br/>(Local Greeting & Noise Filter)"| LYZR["Lyzr Voice Agent<br/>CreditSafeLyzrBrain"]
    LYZR -->|"7. Concise Plain-Text Reply"| TTS["piper-tts (en_US-lessac-medium)<br/>+ macOS say Fallback"]
    TTS -->|"8. 8kHz u-law Stream"| RTP
    UI <-->|"9. 1.5s Live Polling<br/>Transcript · Reply · Credits"| STATS["GET /api/settings/asterisk/rtp-stats"]
```

---

## Key Capabilities

| Layer | Implementation | Highlights |
| :--- | :--- | :--- |
| **SaaS Calling UI** | `ContactsCallingWorkspace.tsx` | Add Contact modal, `localStorage` + backend sync, per-row **Call** button, status badges (`Ready`, `Ringing`, `In Progress`, `Completed`), and live **Active Call Panel**. |
| **Telephony Bridge** | `asterisk_ari_listener.py` & `rtp_bridge.py` | Asterisk 20 ARI WebSocket + `externalMedia` (`ulaw` PT 0, 8kHz, 160B/20ms) with distinct server SSRC (`0x56504149`), monotonic `seq`/`ts`, RMS VAD, and **barge-in** cancellation. |
| **Local STT & TTS** | `lyzr_voice_pipeline.py` | 100% free local `faster-whisper` (`base`, int8 CPU) + `piper-tts` (`en_US-lessac-medium.onnx`) with automatic macOS `say` + `afconvert` 8kHz PCM16 fallback. |
| **Credit-Safe AI Brain** | `CreditSafeLyzrBrain` | Static local pickup greeting (`0` credits), local greeting replies (`"Hi"`/`"Hello"` = `0` credits), noise/filler filtering, 1–2 sentence plain-text enforcement, and `lyzr_calls_made` tracking. |
| **Compliance & Auth** | `PostgreSQL 15` + JWT | JWT Bearer auth, E.164 phone validation, consent & DND checks, rate limiting, cooldown protection, and HMAC-SHA256 webhook verification. |

---

## SaaS Contacts & AI Calling Workflow

1. **Add Leads or SIP Extensions**: Click **Add Contact** on the Dashboard to save **Full Name**, **Phone / Extension Number** (`1001`, `1002`, or `+91...`), and **Call Context / Notes**.
2. **One-Click AI Voice Call**: Click **Call** on any contact row. SIP extensions ring directly; full phone numbers automatically route to `1002` in safe demo mode (`ALLOW_LIVE_CALLS=false`).
3. **Live Active Call Panel**: Polls `GET /api/settings/asterisk/rtp-stats` every `1.5s` to display **ARI Bridge Status**, **Lyzr AI Status**, **Caller Transcript**, **AI Agent Reply**, **Turns Completed**, and **Lyzr Calls Used**.
4. **Save Call Summary**: Click **End / Close Call View** to save the latest transcript and AI reply onto the contact row as **Last AI Summary** and mark the status `Completed`.

---

## Multilingual India Support

Configured via [`backend/app/core/languages.py`](backend/app/core/languages.py) with `DEFAULT_LANGUAGE_MODE=auto`:

| Language | Native Script | BCP-47 Code | Pipeline Support |
| :--- | :--- | :---: | :--- |
| **Telugu** | తెలుగు | `te-IN` | Auto-detection + Lyzr session context |
| **English (India)** | English | `en-IN` | Live local Whisper + Piper + Lyzr verified |
| **Hindi** | हिन्दी | `hi-IN` | Auto-detection + Lyzr session context |
| **Tamil** | தமிழ் | `ta-IN` | Auto-detection + Lyzr session context |
| **Kannada** | ಕನ್ನಡ | `kn-IN` | Auto-detection + Lyzr session context |
| **Malayalam** | മലയാളം | `ml-IN` | Auto-detection + Lyzr session context |

---

## Quick Start & Local SIP Testing

```bash
# 1. Start Asterisk 20 (Apple Silicon arm64 Docker)
docker compose --profile asterisk up -d --build

# 2. Start FastAPI Backend (:8000)
cd backend
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000

# 3. Start React Frontend (:5173)
cd frontend
npm run dev
```

Open **http://localhost:5173**, register your macOS softphone (**Telephone** or **Linphone**) on `127.0.0.1:5060` as extension `1002` (or `1001`), and click **Call** on any contact row.

---

## API Endpoints & Environment

<details>
<summary><strong>Click to expand API Endpoints</strong></summary>

| Group | Method & Path | Purpose |
| :--- | :--- | :--- |
| **Health** | `GET /health` | Health & active provider status |
| **Auth** | `POST /api/auth/login` · `GET /api/auth/me` | Admin JWT authentication |
| **Customers** | `GET / POST /api/customers` · `PUT / DELETE /api/customers/{id}` | Customer CRUD, search & E.164 validation |
| **Asterisk AI Call** | `POST /api/settings/asterisk/local-test-call` | Originate local `ai_voice` or `echo` call |
| **Live RTP Telemetry** | `GET /api/settings/asterisk/rtp-stats` | Live ARI status, transcript, AI reply & credit counter |
| **Calls & Analytics** | `GET /api/calls` · `GET /api/dashboard/overview` | Call history, transcripts & PostgreSQL metrics |
| **Webhooks & Media** | `POST /api/webhooks/telephony` · `WS /ws/telephony/media/{call_id}` | Provider callbacks & Exotel media bridge |

</details>

<details>
<summary><strong>Click to expand Key Environment Variables (backend/.env)</strong></summary>

| Variable | Default / Example | Description |
| :--- | :--- | :--- |
| `ALLOW_LIVE_CALLS` | `false` | Safety lock preventing accidental PSTN calls |
| `TELEPHONY_PROVIDER` | `mock` | `mock`, `asterisk`, `exotel`, or `livekit_sip` |
| `LYZR_API_KEY` | — | Lyzr Studio API key (kept strictly local in `.env`) |
| `LYZR_AGENT_ID` | — | Target Lyzr Agent ID |
| `ASTERISK_ARI_URL` | `http://localhost:8088/ari` | Local Docker Asterisk ARI endpoint |
| `ASTERISK_EXTERNAL_MEDIA_HOST` | `192.168.65.254:40000` | Host UDP RTP target from Docker container |
| `PIPER_MODEL_PATH` | `models/piper/en_US-lessac-medium.onnx` | Local Piper ONNX voice model |

</details>

---

## Testing & Verification

```bash
# Backend unit & integration tests (31 tests)
cd backend && .venv/bin/pytest -v

# Frontend TypeScript & Vite production build
cd frontend && npm run build
```

---

## Author & Designed By

<div align="center">

<a href="https://readme-typing-svg.demolab.com">
  <img src="https://readme-typing-svg.demolab.com?font=Inter&weight=700&size=22&duration=3500&pause=1200&color=0EA5E9&center=true&vCenter=true&width=520&height=40&lines=Designed+%26+Engineered+by+Arun;Building+Real-Time+AI+%26+Voice+Systems" alt="Author Typing SVG" />
</a>

<br/>

### **Arun** (`@Arunlucky2610`)

[![GitHub Profile](https://img.shields.io/badge/GitHub-Arunlucky2610-181717?style=for-the-badge&logo=github&logoColor=white)](https://github.com/Arunlucky2610)
[![Repo](https://img.shields.io/badge/Repository-voice--Ai--call--agent-6366F1?style=for-the-badge&logo=git&logoColor=white)](https://github.com/Arunlucky2610/voice-Ai-call-agent)
[![GitHub Followers](https://img.shields.io/github/followers/Arunlucky2610?style=for-the-badge&color=0EA5E9&logo=github)](https://github.com/Arunlucky2610?tab=followers)
[![GitHub Stars](https://img.shields.io/github/stars/Arunlucky2610/voice-Ai-call-agent?style=for-the-badge&color=F59E0B&logo=github)](https://github.com/Arunlucky2610/voice-Ai-call-agent/stargazers)

<br/>

<!-- Animated Footer Wave -->
<img src="https://capsule-render.vercel.app/api?type=waving&color=0:0ea5e9,50:6366f1,100:4f46e5&height=120&section=footer&animation=fadeIn" width="100%" alt="Footer Wave" />

</div>
