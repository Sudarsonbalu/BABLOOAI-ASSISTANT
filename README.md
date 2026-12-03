# BABLOO — Personal AI Operating System

BABLOO is a modular, multi-device Personal AI Operating System spanning **Windows**, **Android**, and **Web**, unified by a shared **FastAPI** AI backend.

> **Status:** Architecture & Initialization Phase (awaiting architecture approval before implementation).

## Documentation Index

1. [Folder Structure](docs/folder-structure.md) — Complete monorepo layout for all 9 modules.
2. [System Architecture](docs/architecture.md) — Topology, data flows, AI routing, database strategy, and security model.
3. [Module Responsibilities & API Contracts](docs/api-contracts.md) — Detailed module boundaries, REST endpoints, and WebSocket event schemas.
4. [Platform Limitations & Constraints](docs/platform-limitations.md) — OS security boundaries (Android, Windows, Web) and runtime constraints.
5. [Phased Development Roadmap](docs/roadmap.md) — Incremental delivery milestones with verification gates.

## Core Principles

- **Shared AI Brain:** All clients (Desktop, Mobile, Web) connect to a single FastAPI core.
- **Permission-First Execution:** Sensitive OS actions and Vision tracking require explicit user consent and verifiable confirmation tokens.
- **Verified Actions Only:** No action is reported as complete without execution verification from the target device/module.
- **Original Identity:** Dedicated BABLOO voice profile and 3D holographic Web interface.
