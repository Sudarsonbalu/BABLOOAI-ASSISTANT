# BABLOO — System Architecture

## 1. Architectural Overview

BABLOO is built as a **hub-and-spoke Personal AI Operating System**. A single **FastAPI AI Backend** acts as the central nervous system, while **Windows Desktop**, **Android Mobile**, and **Holographic Web** act as authenticated, capability-declared client nodes connected via **REST** and **bidirectional WebSockets**.

```mermaid
flowchart TB
    subgraph Clients["Client Nodes (Authenticated Devices)"]
        WEB["BABLOO Web (React + Three.js / R3F)"]
        WIN["BABLOO Desktop & Vision (Windows Python Agent)"]
        AND["BABLOO Mobile (Expo Dev Build + Kotlin)"]
    end

    subgraph Gateway["Backend Gateway (FastAPI)"]
        REST["REST API (/api/v1/*)"]
        WS["WebSocket Hub (/ws/v1/connect)"]
        SEC["BABLOO Security (JWT, Device Pairing, Scopes, Confirmations)"]
    end

    subgraph Brain["AI & Domain Services"]
        CORE["BABLOO Core (Orchestrator, Intent, Tool Router)"]
        VOICE["BABLOO Voice (Multilingual STT / Original TTS)"]
        MEM["BABLOO Memory (User-Controlled Persistent Store)"]
        INTEL["BABLOO Intelligence (Notifications & 3rd-Party Apps)"]
    end

    subgraph Providers["AI & Storage Backends"]
        OLLAMA["Local Ollama (Private / Offline Models)"]
        CLOUD["Cloud LLM Providers (Fallback / Complex Reasoning)"]
        DB["SQLite (Dev) -> PostgreSQL (Centralized Prod)"]
    end

    WEB <-->|HTTPS + WSS| Gateway
    WIN <-->|HTTPS + WSS| Gateway
    AND <-->|HTTPS + WSS| Gateway

    REST --> SEC
    WS --> SEC
    SEC --> CORE
    CORE <--> VOICE
    CORE <--> MEM
    CORE <--> INTEL
    CORE <--> OLLAMA
    CORE <--> CLOUD
    MEM <--> DB
    SEC <--> DB
    INTEL <--> DB
```

## 2. Core Execution Pipeline (Plan → Confirm → Dispatch → Verify)

Every command—whether spoken, typed in the Web HUD, or triggered by a notification/vision rule—follows a deterministic, verifiable pipeline:

1. **Ingress & Authentication:** Input arrives via REST or WebSocket. `BABLOO Security` validates the device JWT, device status, and capability permissions.
2. **Speech-to-Text (if audio):** `BABLOO Voice` transcribes multilingual audio into normalized text with language metadata.
3. **Context & Memory Retrieval:** `BABLOO Core` queries `BABLOO Memory` for relevant user preferences, active device states, and recent conversation context.
4. **Intent & Tool Planning:** The LLM Router selects **Local Ollama** (default for privacy, low latency, and routine device commands) or a **Cloud LLM** (for complex multi-step reasoning when permitted by user privacy settings) to produce a structured execution plan (`target_device`, `action`, `parameters`, `risk_level`).
5. **Security & Confirmation Gate:**
   - **Low-risk actions** (e.g., querying CPU usage, reading weather, focusing a window) execute immediately.
   - **High-risk / OS-mutating actions** (e.g., deleting files, killing processes, sending messages, toggling sensitive Android settings, enabling Vision camera) enter `PENDING_CONFIRMATION`. A one-time confirmation token is pushed to the user's active UI (Web/Mobile/Desktop) and must be explicitly approved before dispatch.
6. **Device Dispatch & Verification:** The backend dispatches `action.execute` over WebSocket to the target node (`desktop` or `mobile`). The node executes the OS call, verifies the post-condition (e.g., process PID exists, volume level changed), and returns `action.result` (`success` / `failed` + evidence).
7. **Response & Voice Synthesis:** Only after receiving verified `action.result` does `BABLOO Core` report success. `BABLOO Voice` synthesizes the response in BABLOO's original voice, and `BABLOO Web` animates the 3D Hologram Core in sync.

## 3. AI Routing Strategy (Local Ollama + Online LLM)

| Tier | Provider | Use Cases | Privacy & Fallback |
| :--- | :--- | :--- | :--- |
| **Tier 1 (Default)** | Local Ollama | Device commands, intent classification, memory summarization, private queries | 100% local; works offline |
| **Tier 2 (Escalation)** | Online LLM (configurable) | Complex planning, multi-document synthesis, code/research tasks | Requires explicit user opt-in; PII scrubbing via `BABLOO Security` before egress |

## 4. Database & Persistence Strategy

- **ORM & Migrations:** SQLAlchemy 2.0 (async) + Alembic.
- **Phase 1–3 (Local / Single-Host):** **SQLite** (`babloo.db` with WAL mode) for zero-setup development.
- **Phase 4–5 (Multi-Device Centralized):** **PostgreSQL** (with `pgvector` extension when semantic memory search scales). All SQLite models must avoid SQLite-only types so the PostgreSQL migration is a configuration + migration step rather than a rewrite.

## 5. Identity, Voice & Holographic Presence

- **BABLOO Identity:** Concise, calm, systems-oriented assistant—never verbose filler. Speaks in first person, clearly distinguishes *planned*, *awaiting confirmation*, *verified complete*, and *blocked/failed* states.
- **BABLOO Voice:** Dedicated TTS voice profile (consistent pitch, cadence, and subtle spatial/harmonic post-processing) paired with a custom wake word (`"Babloo"`).
- **BABLOO Web:** A 3D spatial OS built with React Three Fiber (`Three.js`), featuring an audio-reactive holographic core, live connected-device constellation, real-time telemetry, and actionable confirmation/memory consoles.
