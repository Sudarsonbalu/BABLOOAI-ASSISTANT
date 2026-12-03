# BABLOO — Phased Development Roadmap

Each phase ends with a **Verification Gate**—no phase is marked complete until its automated tests and live end-to-end checks pass.

## Phase 0: Environment & Repository Bootstrap
- **Tasks:**
  - Install/verify prerequisites (`git`, `ollama`, Python 3.11/3.12 venv for ML compatibility).
  - Initialize Git repository, `.gitignore`, `.env.example`, and monorepo directory skeleton.
  - Scaffold `backend/` FastAPI app with `/api/v1/health`, SQLite (WAL mode) + Alembic, and `/ws/v1/connect` WebSocket hub.
- **Verification Gate:** `pytest` passes health & WebSocket handshake tests; `uvicorn` starts cleanly.

## Phase 1: BABLOO Core, Memory & Security
- **Tasks:**
  - Implement `BABLOO Security`: device pairing (`/auth/pair/*`), JWT auth, capability scopes, two-phase action confirmations (`/confirmations/*`), and audit log.
  - Implement `BABLOO Memory`: persistent CRUD, scoped recall, export/delete controls.
  - Implement `BABLOO Core`: LLM Router (Local Ollama primary + Cloud LLM fallback), structured tool-calling, and `Plan → Confirm → Dispatch → Verify` orchestrator.
- **Verification Gate:** Automated tests verify JWT enforcement, confirmation blocking/approval for high-risk actions, memory persistence, and Ollama/mocked LLM tool-calling.

## Phase 2: BABLOO Desktop & BABLOO Voice
- **Tasks:**
  - Build `desktop/` Windows Python agent: WebSocket client, system telemetry (`psutil`), UI Automation window/app control, media keys, and post-action verification.
  - Build `BABLOO Voice`: multilingual STT, original BABLOO TTS voice profile, and local wake-word (`"Babloo"`) trigger on Desktop.
- **Verification Gate:** Live voice or text command from Desktop executes a verified Windows action (e.g., open/focus app, query CPU, adjust volume) and responds in BABLOO's voice.

## Phase 3: BABLOO Web (Holographic 3D Interface)
- **Tasks:**
  - Scaffold `web/` with React, TypeScript, Three.js, and React Three Fiber.
  - Build audio-reactive 3D Hologram Core, spatial device constellation, live command stream, Confirmation modal, Memory manager, and Security/Device console.
- **Verification Gate:** Production Vite build succeeds (`npm run build`), WebSocket syncs live Desktop telemetry and command confirmations in the browser.

## Phase 4: BABLOO Mobile & BABLOO Intelligence
- **Tasks:**
  - Scaffold `mobile/` with React Native + Expo Development Build (`expo prebuild`) and Kotlin native modules (`BablooForegroundService`, `BablooDeviceControlModule`, `BablooNotificationListener`, `BablooAccessibilityService`).
  - Build `BABLOO Intelligence`: cross-device notification triage, summarization, and authorized third-party connectors.
- **Verification Gate:** Android dev build pairs with backend, forwards notifications to Intelligence, and executes verified Android actions from Web/Voice commands.

## Phase 5: BABLOO Vision, PostgreSQL & Production Hardening
- **Tasks:**
  - Implement `BABLOO Vision` (opt-in webcam face presence & eye/gaze tracking with explicit consent gate and privacy indicator).
  - Migrate/validate centralized **PostgreSQL** deployment via Alembic.
  - End-to-end multi-device integration testing, latency profiling, and packaging.
- **Verification Gate:** Full multi-device demo (Web + Windows + Android) passes end-to-end verification suite with zero unverified action claims.
