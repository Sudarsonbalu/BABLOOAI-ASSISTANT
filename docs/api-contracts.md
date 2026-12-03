# BABLOO — Module Responsibilities & API Contracts

## 1. Module Responsibilities

| # | Module | Location | Core Responsibilities | Explicit Non-Responsibilities |
| :--- | :--- | :--- | :--- | :--- |
| 1 | **BABLOO Core** | `backend/app/core/` | Intent parsing, LLM routing (Ollama/Cloud), multi-step orchestration, verification enforcement | Direct OS calls; storing raw credentials |
| 2 | **BABLOO Voice** | `backend/app/voice/` + client audio | Wake-word detection (client), multilingual STT, original BABLOO TTS audio generation | Deciding action permissions |
| 3 | **BABLOO Mobile** | `mobile/` (Expo + Kotlin) | Android device control (apps, media, volume, intents), foreground WS lifecycle, native bridges | Running heavy LLM inference on-device |
| 4 | **BABLOO Intelligence** | `backend/app/intelligence/` | Cross-device notification triage, summarization, authorized 3rd-party app connectors | Scraping notifications without explicit Android grant |
| 5 | **BABLOO Desktop** | `desktop/babloo_desktop/` | Windows system telemetry (CPU/RAM/battery/active window), UI Automation, app launch, media keys | Bypassing UAC or elevated windows |
| 6 | **BABLOO Vision** | `desktop/babloo_desktop/vision/` | Opt-in webcam face presence & eye/gaze tracking; emits state events (`user_present`, `looking_at_screen`) | Always-on silent recording; transmitting raw video without explicit stream consent |
| 7 | **BABLOO Web** | `web/` (React + TS + R3F) | 3D holographic OS interface, audio-reactive core, live device/memory/confirmation UI | Direct local OS or hardware access |
| 8 | **BABLOO Memory** | `backend/app/memory/` | User-controlled persistent memory (facts, preferences, routines), scoped recall, export/wipe | Silent retention of restricted/ephemeral sessions |
| 9 | **BABLOO Security** | `backend/app/security/` | Device pairing, JWT auth, capability scopes, two-phase action confirmations, audit logging | Executing business logic |

---

## 2. REST API Contracts (`/api/v1`)

All authenticated endpoints require `Authorization: Bearer <device_or_user_jwt>`.

### Health & System
- `GET /api/v1/health` → `{ "status": "ok", "version": "0.1.0", "ollama_connected": true, "db": "sqlite" }`

### Auth & Device Pairing (`BABLOO Security`)
- `POST /api/v1/auth/pair/init` — Generate short-lived pairing code / QR payload for a new Desktop, Mobile, or Web client.
- `POST /api/v1/auth/pair/complete` — Exchange pairing code + device metadata (`device_id`, `platform`, `capabilities[]`) for `access_token` + `refresh_token`.
- `POST /api/v1/auth/refresh` — Rotate access token.
- `GET /api/v1/devices` — List registered devices, online status, and granted capability scopes.
- `PATCH /api/v1/devices/{device_id}/scopes` — Grant/revoke device capabilities.

### Commands & Confirmations (`BABLOO Core` + `BABLOO Security`)
- `POST /api/v1/commands`
  - Request: `{ "text": "Open VS Code on my desktop", "source_device_id": "web-01", "target_device_id": "win-01" }`
  - Response (`200` or `202`):
    ```json
    {
      "command_id": "cmd_01J...",
      "status": "awaiting_confirmation | executing | completed | failed",
      "requires_confirmation": false,
      "confirmation_id": null,
      "reply_text": "Verified: VS Code launched on Desktop.",
      "actions": [{ "action": "app.launch", "target": "win-01", "verified": true }]
    }
    ```
- `GET /api/v1/confirmations/pending` — List actions awaiting user approval.
- `POST /api/v1/confirmations/{confirmation_id}/resolve`
  - Request: `{ "decision": "approve | deny", "reason": "optional" }`

### Memory (`BABLOO Memory`)
- `GET /api/v1/memory?scope=global&q=...` — Search/list user memories.
- `POST /api/v1/memory` — Create explicit memory item (`key`, `content`, `category`, `retention_policy`).
- `DELETE /api/v1/memory/{memory_id}` — Permanently delete a memory item.
- `POST /api/v1/memory/export` — Export all user memory as JSON.

### Voice (`BABLOO Voice`)
- `POST /api/v1/voice/transcribe` — Multipart audio upload → `{ "text": "...", "language": "en", "confidence": 0.96 }`.
- `POST /api/v1/voice/synthesize` — `{ "text": "...", "emotion": "calm" }` → audio stream (`audio/wav` or `audio/opus`).

### Vision (`BABLOO Vision`)
- `POST /api/v1/vision/consent` — `{ "device_id": "win-01", "enabled": true, "mode": "presence_and_gaze" }` (requires explicit user confirmation).
- `GET /api/v1/vision/status/{device_id}` — Current camera consent & tracking state.

### Intelligence (`BABLOO Intelligence`)
- `GET /api/v1/intelligence/notifications?unread=true` — Summarized cross-device notifications.
- `GET /api/v1/intelligence/connectors` — List available/connected third-party integrations.

---

## 3. WebSocket Event Contract (`/ws/v1/connect`)

Every WebSocket frame uses a typed JSON envelope:

```json
{
  "event_id": "evt_01J...",
  "type": "command.submit",
  "timestamp": "2026-12-01T12:00:00Z",
  "source_device_id": "win-01",
  "payload": {}
}
```

### Core Event Types

| Direction | Event Type | Purpose |
| :--- | :--- | :--- |
| Client → Server | `device.heartbeat` | Periodic liveness + CPU/RAM/battery telemetry |
| Client → Server | `command.submit` | Submit text/voice-transcribed command |
| Client → Server | `action.result` | Verified execution outcome (`ok`, `error`, `evidence`) |
| Client → Server | `notification.ingest` | Forward Android/Desktop notification to `BABLOO Intelligence` |
| Client → Server | `vision.gaze_state` | Anonymized presence/gaze state (`present: bool`, `looking: bool`) |
| Server → Client | `action.execute` | Instruct target device (`win-01` or `and-01`) to run a verified action |
| Server → Client | `action.request_confirmation` | Prompt active UI to approve/deny a high-risk action |
| Server → Client | `command.stream` | Token-by-token AI response stream for Web/Mobile/Desktop |
| Server → Client | `voice.tts_ready` | Notify client of synthesized BABLOO audio URL/stream |
| Server → Client | `system.state_sync` | Broadcast updated device list & active state to Web HUD |
