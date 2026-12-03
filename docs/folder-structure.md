# BABLOO — Complete Monorepo Folder Structure

This structure separates the shared AI backend, platform-native agents/clients, shared contracts, and documentation into clear, independently testable packages.

```text
BABLOO/
├── README.md
├── .gitignore
├── .env.example
├── docs/
│   ├── folder-structure.md          # This file
│   ├── architecture.md              # High-level topology, flows, DB & security model
│   ├── api-contracts.md             # Module responsibilities, REST & WebSocket schemas
│   ├── platform-limitations.md      # Android, Windows, Web, and ML runtime constraints
│   └── roadmap.md                   # Phased implementation plan & verification gates
│
├── shared/
│   ├── schemas/                     # Language-agnostic JSON Schemas (commands, events, errors)
│   │   ├── command.schema.json
│   │   ├── ws-envelope.schema.json
│   │   └── device-capability.schema.json
│   └── constants/
│       └── error_codes.json
│
├── backend/                         # Shared AI Backend (Python + FastAPI)
│   ├── pyproject.toml
│   ├── alembic.ini                  # DB migrations (SQLite -> PostgreSQL)
│   ├── migrations/
│   └── app/
│       ├── main.py                  # FastAPI entrypoint, lifespan, router & WS mounting
│       ├── config.py                # Pydantic Settings (env, LLM keys, DB URL, CORS)
│       ├── core/                    # BABLOO Core (reasoning, intent, tool-calling, LLM router)
│       │   ├── router_llm.py        # Ollama (local) + Cloud LLM provider abstraction
│       │   ├── orchestrator.py      # Plan -> Confirm -> Dispatch -> Verify loop
│       │   ├── intent_parser.py     # Structured command & tool-call extraction
│       │   └── persona.py           # BABLOO system identity & response style
│       ├── voice/                   # BABLOO Voice (server-side STT/TTS orchestration)
│       │   ├── stt_service.py       # Multilingual speech-to-text adapter
│       │   ├── tts_service.py       # Original BABLOO voice synthesis & audio streaming
│       │   └── wake_word.py         # Wake-word config & sensitivity profiles
│       ├── intelligence/            # BABLOO Intelligence (notifications & 3rd-party apps)
│       │   ├── notification_hub.py  # Cross-device notification triage & summarization
│       │   └── connectors/          # OAuth/API connectors (Calendar, Mail, Media, etc.)
│       ├── memory/                  # BABLOO Memory (user-controlled persistent memory)
│       │   ├── store.py             # CRUD, scoping, TTL, export/delete controls
│       │   └── retrieval.py         # Keyword + semantic/embedding recall
│       ├── security/                # BABLOO Security (auth, permissions, confirmations)
│       │   ├── auth.py              # JWT / device pairing tokens
│       │   ├── permissions.py       # Capability & scope enforcement per device/module
│       │   ├── confirmation.py      # Two-phase action confirmation tokens & audit log
│       │   └── audit.py             # Immutable action & permission audit trail
│       ├── ws/                      # Real-time WebSocket Hub
│       │   ├── manager.py           # Connected device registry & heartbeat tracking
│       │   └── handlers.py          # Inbound/outbound WS event routing
│       ├── api/v1/                  # Versioned REST API routers
│       │   ├── health.py
│       │   ├── auth.py
│       │   ├── commands.py
│       │   ├── confirmations.py
│       │   ├── devices.py
│       │   ├── memory.py
│       │   ├── voice.py
│       │   ├── vision.py
│       │   └── intelligence.py
│       ├── db/                      # SQLAlchemy models & session management
│       │   ├── base.py
│       │   ├── session.py
│       │   └── models/
│       └── tests/                   # Unit & integration tests (pytest + httpx)
│
├── desktop/                         # Windows Agent (Python: BABLOO Desktop + Vision)
│   ├── pyproject.toml
│   └── babloo_desktop/
│       ├── main.py                  # Agent daemon & WS client to FastAPI backend
│       ├── system_monitor.py        # CPU, RAM, disk, battery, active window telemetry
│       ├── automation/              # OS-safe Windows control
│       │   ├── window_mgr.py        # Window focus, list, snap (pywinauto / uiautomation)
│       │   ├── app_launcher.py      # Whitelisted app launch & process verification
│       │   └── media_keys.py        # Volume, brightness, media playback controls
│       ├── voice_client/            # Local mic capture, wake-word ("Babloo"), audio playback
│       └── vision/                  # BABLOO Vision (opt-in webcam face & eye tracking)
│           ├── consent_guard.py     # Hardware/software privacy gate & status indicator
│           ├── tracker.py           # Face presence & gaze/attention estimation
│           └── events.py            # Emits anonymized state events (never raw video by default)
│
├── mobile/                          # Android Client (React Native + Expo Dev Build + Kotlin)
│   ├── app.json
│   ├── package.json
│   ├── tsconfig.json
│   ├── src/
│   │   ├── app/                     # Screens (Command, Permissions, Devices, Voice)
│   │   ├── services/                # WS client, REST client, audio streaming
│   │   └── native/                  # TypeScript bridges to Kotlin native modules
│   └── android/                     # Generated via `expo prebuild` (custom native Kotlin)
│       └── app/src/main/java/com/babloo/mobile/
│           ├── DeviceActionEngine.kt       # Orchestrates verified Android actions & foreground service
│           ├── NotificationIntelligence.kt # NotificationListenerService -> Intelligence
│           ├── AppLauncher.kt              # Safe package/Intent launching & verification
│           ├── PermissionManager.kt        # Runtime, Accessibility & Settings permission checks
│           ├── ScreenControl.kt            # AccessibilityService UI actions (explicit user grant)
│           └── VoiceCommandRouter.kt       # Audio capture, wake-word & command routing
│
├── web/                             # BABLOO Web (React + TypeScript + Three.js + R3F)
│   ├── package.json
│   ├── tsconfig.json
│   ├── vite.config.ts
│   └── src/
│       ├── main.tsx
│       ├── App.tsx
│       ├── scene/                   # Three.js / React Three Fiber holographic OS
│       │   ├── HologramCore.tsx     # Audio-reactive 3D BABLOO core orb & shaders
│       │   ├── SpatialHUD.tsx       # Floating telemetry, device nodes, command stream
│       │   └── PostProcessing.tsx   # Bloom / holographic scanlines
│       ├── components/              # Functional control panels (Confirmations, Memory, Auth)
│       ├── hooks/                   # WebSocket, WebAudio API, Speech/Mic hooks
│       ├── stores/                  # State management (Zustand)
│       └── api/                     # Typed REST + WS client matching backend contracts
│
└── scripts/
    ├── setup_dev.ps1                # Windows dev environment bootstrap
    └── run_all_dev.ps1              # Launch backend, desktop agent, and web UI
```
