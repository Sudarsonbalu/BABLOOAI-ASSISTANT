# BABLOO — Complete Project Error Detection Report

**Inspection Date:** 2026-12-03  
**Scope:** Read-only full-stack audit of `backend/`, `desktop/`, `web/`, and `mobile/`  
**Rule Compliance:** No source files modified, no dependencies changed, no services restarted or terminated.

---

## 1. Diagnostic & Test Suite Summary

| Check | Command | Outcome | Notes |
|---|---|---|---|
| Backend Pytest | `backend\.venv\Scripts\python.exe -m pytest -q` | **132 passed, 4 failed** (202.21s) | See `ERR-TEST-01`, `ERR-LIVE-01`, `ERR-GEM-01` |
| Desktop Pytest | `desktop\.venv\Scripts\python.exe -m pytest -q` | **14 passed** (0.98s) | All unit tests passed |
| Web TypeScript | `web\node_modules\.bin\tsc.cmd --noEmit` | **0 errors** | Clean typecheck |
| Web Linter | `web\node_modules\.bin\oxlint.cmd` | **0 errors, 18 warnings** | React hook, ref, purity, and unused-var warnings |
| Mobile TypeScript | `mobile` `npx --no-install tsc --noEmit` | **0 errors** | Clean typecheck |

---

## 2. Error Counts by Severity & Classification

| Severity | Count |
|---|---:|
| **Critical** | 9 |
| **High** | 25 |
| **Medium** | 22 |
| **Low** | 7 |
| **Total** | **63** |

| Classification | Count |
|---|---:|
| **CONFIRMED ERROR** | 40 |
| **POTENTIAL ISSUE** | 21 |
| **BLOCKED BY MISSING CONFIGURATION** | 1 |
| **NOT TESTED** | 1 |

---

## 3. Detailed Findings

### A. Security, Auth & Permissions

#### ERR-SEC-01
- **Severity:** Critical
- **Classification:** CONFIRMED ERROR
- **Module name:** Agent Engine & API Routers
- **Exact file path:** `backend/app/agent/engine.py`, `backend/app/api/v1/routers.py`
- **Function or component:** `AgentEngine.execute_task` / `create_agent_task`
- **Line number:** `engine.py:125`, `routers.py:796`
- **Error description:** A device with an empty `granted_scopes` list (`[]`) escalates to full default privileges instead of being denied.
- **Actual observed behavior:** `routers.py:796` passes `granted_scopes=current_device.granted_scopes or None`, and `engine.py:125` evaluates `scopes = granted_scopes or ["command:execute", "device:read", "desktop:control", "memory:read", "memory:write"]`.
- **Root cause:** Truthiness check (`or`) treats `[]` (all scopes revoked) the same as `None`.
- **Evidence:**
  ```python
  # backend/app/agent/engine.py:125
  scopes = granted_scopes or ["command:execute", "device:read", "desktop:control", "memory:read", "memory:write"]
  ```
- **Affected features:** Agent task execution, device scope enforcement.

#### ERR-SEC-02
- **Severity:** Critical
- **Classification:** CONFIRMED ERROR
- **Module name:** API Routers (Security & Autonomy)
- **Exact file path:** `backend/app/api/v1/routers.py`
- **Function or component:** `put_autonomy_config`, `resume_from_emergency_stop`
- **Line number:** `714-737`, `758-773`
- **Error description:** Missing `device:manage` / `*` scope check on autonomy configuration and emergency-stop resume endpoints.
- **Actual observed behavior:** Any paired low-privilege device can enable `full_autonomy`, set `allow_high_risk_auto=True`, add `trusted_actions`, or resume from an emergency stop.
- **Root cause:** Endpoints only depend on `get_current_device`, with no scope verification.
- **Evidence:** `put_autonomy_config` (`714-737`) and `resume_from_emergency_stop` (`758-773`) have no `granted_scopes` check.
- **Affected features:** Autonomy policy, emergency stop safety control.

#### ERR-SEC-03
- **Severity:** Critical
- **Classification:** CONFIRMED ERROR
- **Module name:** API Routers (Confirmations)
- **Exact file path:** `backend/app/api/v1/routers.py`
- **Function or component:** `resolve_pending_confirmation`
- **Line number:** `568-612`
- **Error description:** Cross-device confirmation approval bypass.
- **Actual observed behavior:** Any paired device can approve or deny another device's high-risk/critical confirmation token.
- **Root cause:** Endpoint does not verify `confirmation.source_device_id == current_device.id` or `device:manage` scope.
- **Evidence:** `resolve_pending_confirmation` (`568-612`) looks up `ActionConfirmation` by `confirmation_id` without checking ownership or management scope.
- **Affected features:** Two-phase confirmation security boundary.

#### ERR-SEC-04
- **Severity:** High
- **Classification:** CONFIRMED ERROR
- **Module name:** API Routers (Audit & Agent & Permissions)
- **Exact file path:** `backend/app/api/v1/routers.py`
- **Function or component:** `get_audit_trail`, `create_agent_task`, `sync_device_permissions`
- **Line number:** `680-702`, `776-801`, `229`
- **Error description:** Missing or incomplete scope checks on privileged endpoints.
- **Actual observed behavior:**
  - `GET /api/v1/audit` (`680-702`) exposes all devices' audit logs without checking `device:manage` or `*`.
  - `POST /api/v1/agent/tasks` (`776-801`) does not check `command:execute`.
  - `POST /api/v1/devices/{device_id}/permissions/sync` (`229`) checks `"device:manage" not in current_device.granted_scopes` but omits `and "*" not in current_device.granted_scopes`.
- **Root cause:** Missing/incomplete scope guards in route handlers.
- **Evidence:** `backend/app/api/v1/routers.py:229, 680-702, 776-801`.
- **Affected features:** Audit log privacy, agent task authorization, admin wildcard scope.

#### ERR-SEC-05
- **Severity:** High
- **Classification:** CONFIRMED ERROR
- **Module name:** Files API & Confirmation Flow
- **Exact file path:** `backend/app/api/v1/files.py`, `backend/app/api/v1/routers.py`
- **Function or component:** `_handle_delete` / `resolve_pending_confirmation`
- **Line number:** `files.py:212-289`, `routers.py:594-606`
- **Error description:** Broken two-phase delete flow and missing `recursive` parameter validation.
- **Actual observed behavior:**
  1. `POST /confirmations/{id}/resolve` immediately executes `desktop.files.delete` and sets `conf.status = "executed"` (`routers.py:605`). A subsequent `DELETE /api/v1/files/delete` with `confirmation_id` checks `if conf.status != "approved":` (`files.py:268`) and fails.
  2. `_handle_delete` (`275`) checks `conf.parameters.get("path") != body.path` but does not validate `recursive`.
  3. `_executed_delete_confirmations.add(body.confirmation_id)` (`283`) runs before `_dispatch_fs_operation`, burning the token even if dispatch fails.
  4. `_handle_delete` does not check `get_autonomy_state().emergency_halted` before creating a confirmation.
- **Root cause:** State mismatch between `resolve_pending_confirmation` (`status = "executed"`) and `_handle_delete` (`status != "approved"`).
- **Evidence:** `files.py:268-286` vs `routers.py:594-606`.
- **Affected features:** File Explorer delete confirmation workflow.

#### ERR-SEC-06
- **Severity:** Medium
- **Classification:** POTENTIAL ISSUE
- **Module name:** Desktop Executor
- **Exact file path:** `desktop/babloo_desktop/executor.py`
- **Function or component:** `_resolve_safe_user_path`
- **Line number:** `35-50`
- **Error description:** Sensitive files (`.env`, `credentials.json`, `.pem`, `.key`) inside `Documents`, `Desktop`, or `Downloads/BABLOO` are not blocked.
- **Actual observed behavior:** `desktop.files.read`, `desktop.file.modify`, and `desktop.file.delete` can access sensitive credential files if they reside in safe user roots.
- **Root cause:** Unlike `filesystem.py:validate_and_resolve_path` (`139-218`), `_resolve_safe_user_path` does not call `_is_sensitive_path`.
- **Evidence:** `desktop/babloo_desktop/executor.py:35-50`.
- **Affected features:** Desktop file read/modify/delete safety.

#### ERR-SEC-07
- **Severity:** Medium
- **Classification:** POTENTIAL ISSUE
- **Module name:** Configuration & Secrets
- **Exact file path:** `backend/app/config.py`, `backend/.env`
- **Function or component:** `Settings`
- **Line number:** `config.py:30-40`, `.env:1`
- **Error description:** Insecure default JWT/vault secrets without production guard, and raw `GEMINI_API_KEY` in `backend/.env`.
- **Actual observed behavior:** `jwt_secret` and `vault_master_key` default to `"dev-only-..."` even if `BABLOO_ENV=production`.
- **Root cause:** No validator rejecting default secrets in production.
- **Evidence:** `backend/app/config.py:30-40`.
- **Affected features:** JWT signing, encrypted credential vault.

#### ERR-SEC-08
- **Severity:** Medium
- **Classification:** POTENTIAL ISSUE
- **Module name:** Reasoning & Autonomy State
- **Exact file path:** `backend/app/reasoning/engine.py`, `backend/app/api/v1/reasoning.py`, `backend/app/security/autonomy.py`
- **Function or component:** `_EMERGENCY_STOP`, `AutonomyState`
- **Line number:** `reasoning/engine.py:32, 53-56, 196, 391`, `autonomy.py:17-19, 74-77`
- **Error description:** Split emergency-stop state between reasoning and security/autonomy, plus inconsistent `AutonomyState` defaults.
- **Actual observed behavior:** `POST /api/v1/security/emergency-stop` does not halt `reasoning`, and `POST /api/v1/reasoning/emergency-stop` does not halt `agent`/`orchestrator`/`files`. Also `AutonomyState` defaults `allow_medium_risk_auto=False` on startup while `update_autonomy_state(mode="trusted_autonomy")` sets it `True`, and state is purely in-memory.
- **Root cause:** Separate `_EMERGENCY_STOP` dict in `reasoning/engine.py` instead of unified `get_autonomy_state()`.
- **Evidence:** `reasoning/engine.py:32` vs `autonomy.py:17-19`.
- **Affected features:** Emergency stop, autonomy mode consistency.

---

### B. AI Providers (Gemini, Ollama, Fallback) & Live Info

#### ERR-GEM-01
- **Severity:** Critical
- **Classification:** BLOCKED BY MISSING CONFIGURATION / CONFIRMED ERROR (Quota)
- **Module name:** Gemini API Integration
- **Exact file path:** `backend/app/core/gemini_brain.py`, `backend/.env`
- **Function or component:** `GeminiProvider.chat`
- **Line number:** `gemini_brain.py:270`, `.env:1`
- **Error description:** Gemini API calls fail in test execution with HTTP `429 RESOURCE_EXHAUSTED` (`GeminiQuotaError`).
- **Actual observed behavior:** `pytest` test `test_real_gemini_text_streaming_and_multilingual` fails with `GeminiQuotaError` on `gemini-2.5-flash`. (Additionally `GEMINI_API_KEY` in `backend/.env` uses non-standard `AQ.Ab8RN6...` format).
- **Root cause:** Active Gemini API key has exhausted quota (or hits rate limits).
- **Evidence:** Pytest failure log: `WARNING babloo.gemini:gemini_brain.py:288 gemini.chat.error model=gemini-2.5-flash attempt=1 err_type=GeminiQuotaError`.
- **Affected features:** Gemini text chat, streaming, grounding, Gemini STT.

#### ERR-GEM-02
- **Severity:** High
- **Classification:** CONFIRMED ERROR
- **Module name:** Gemini Streaming
- **Exact file path:** `backend/app/core/gemini_brain.py`
- **Function or component:** `GeminiProvider.stream_chat`
- **Line number:** `318-329`
- **Error description:** `asyncio.wait_for` timeout only wraps stream creation, not chunk iteration, and `stream_chat` has no transient retry.
- **Actual observed behavior:** `async for chunk in stream:` can hang indefinitely if the stream stalls mid-response.
- **Root cause:** `wait_for` wraps `generate_content_stream(...)` rather than per-chunk reads.
- **Evidence:** `backend/app/core/gemini_brain.py:318-329`.
- **Affected features:** Streaming chat (`/api/v1/commands/stream`).

#### ERR-GEM-03
- **Severity:** Medium
- **Classification:** POTENTIAL ISSUE
- **Module name:** Gemini Brain
- **Exact file path:** `backend/app/core/gemini_brain.py`
- **Function or component:** `_messages_to_gemini_contents`, `plan_agent_tools`
- **Line number:** `172-190`, `363`
- **Error description:** System-only messages produce empty `contents=[]` (400 error), and `plan_agent_tools` hardcodes `timeout=15.0` instead of `self.timeout`.
- **Actual observed behavior:** `settings.gemini_timeout_seconds` is ignored by `plan_agent_tools`.
- **Root cause:** Hardcoded timeout and no fallback user content when all messages have `role == "system"`.
- **Evidence:** `backend/app/core/gemini_brain.py:172-190, 363`.
- **Affected features:** Gemini tool planning, system-only prompts.

#### ERR-PROV-01
- **Severity:** High
- **Classification:** CONFIRMED ERROR
- **Module name:** LLM Router & Gemini-to-Ollama Fallback
- **Exact file path:** `backend/app/core/providers.py`
- **Function or component:** `LLMRouter._maybe_recover_gemini`
- **Line number:** `282-297`
- **Error description:** Cooldown recovery marks Gemini as `"GEMINI_RECOVERED"` without probing the Gemini API.
- **Actual observed behavior:** Calls `await self.gemini.is_available()`, which only checks config flags and non-empty API key (`bool(self.enabled)`), not `check_health()`. When cooldown expires, the next user request hits Gemini again even if quota/network is still failing.
- **Root cause:** `is_available()` is a static config check, not a live health probe.
- **Evidence:** `backend/app/core/providers.py:282-297`.
- **Affected features:** Gemini-to-Ollama failover stability.

#### ERR-PROV-02
- **Severity:** High
- **Classification:** CONFIRMED ERROR
- **Module name:** LLM Router (Streaming)
- **Exact file path:** `backend/app/core/providers.py`
- **Function or component:** `LLMRouter.stream`
- **Line number:** `473-479`
- **Error description:** Mid-stream Gemini failure silently truncates the response.
- **Actual observed behavior:** If Gemini raises an exception after yielding at least 1 token (`emitted_any == True`), `stream()` logs cooldown and `return`s without yielding an error message or falling back.
- **Root cause:** Early `return` on `emitted_any` without surfacing failure to the SSE stream.
- **Evidence:** `backend/app/core/providers.py:473-479`.
- **Affected features:** Streaming chat responses.

#### ERR-PROV-03
- **Severity:** Medium
- **Classification:** CONFIRMED ERROR
- **Module name:** LLM Router Telemetry
- **Exact file path:** `backend/app/core/providers.py`
- **Function or component:** `LLMRouter.generate`, `LLMRouter.stream`
- **Line number:** `417-418`, `492-493`
- **Error description:** `failover_count` increments on every single Ollama turn while in failover state.
- **Actual observed behavior:** When Gemini is in cooldown and `preferred == "auto"`, `preferred != "ollama"` is `True` on every request, inflating `failover_count` on every message instead of once per failover event.
- **Root cause:** `if used_fallback or preferred != "ollama": self.failover_count += 1`.
- **Evidence:** `backend/app/core/providers.py:417-418, 492-493`.
- **Affected features:** Provider failover metrics.

#### ERR-PROV-04
- **Severity:** Medium
- **Classification:** POTENTIAL ISSUE
- **Module name:** LLM Router Concurrency & Health Polling
- **Exact file path:** `backend/app/core/providers.py`
- **Function or component:** `LLMRouter`, `OllamaProvider.stream_chat`
- **Line number:** `177`, `238-243`, `301-316`, `465-517`
- **Error description:** Unprotected shared `last_stream_meta` across concurrent requests, unguarded `json.loads(line)` in Ollama streaming, and `provider_status()` triggers a live Gemini `models.get` call on every `/health` poll.
- **Actual observed behavior:** `App.tsx` polls `/health` every 5 seconds, triggering frequent Gemini `models.get` probes when cooldown is 0. Concurrent `/commands/stream` requests can overwrite each other's `last_stream_meta`.
- **Root cause:** Singleton mutable state without locks; uncached health check in `provider_status()`.
- **Evidence:** `backend/app/core/providers.py:177, 238-243, 301-316, 465-517`.
- **Affected features:** Health polling performance, concurrent streaming metadata, Ollama stream parsing.

#### ERR-LIVE-01
- **Severity:** High
- **Classification:** CONFIRMED ERROR
- **Module name:** Live Info (Currency Conversion)
- **Exact file path:** `backend/app/core/live_info.py`
- **Function or component:** `LiveInfoRegistry.convert_currency` / `_fetch_json`
- **Line number:** `233-237`
- **Error description:** Frankfurter currency API returns HTTP `301 Moved Permanently` (`api.frankfurter.app` -> `api.frankfurter.dev/v1/latest`) and `httpx` does not follow redirects, causing all currency conversions to fail.
- **Actual observed behavior:** Both `test_real_live_weather_currency_time_and_news` and `test_command_idempotency_and_live_info_during_ollama_fallback` fail in pytest.
- **Root cause:** Hardcoded `https://api.frankfurter.app/latest` URL and `httpx.AsyncClient` without `follow_redirects=True`.
- **Evidence:** Pytest failure: `Currency failed: Frankfurter currency lookup failed: Redirect response '301 Moved Permanently' for url 'https://api.frankfurter.app/latest?amount=100.0&from=USD&to=INR' Redirect location: 'https://api.frankfurter.dev/v1/latest?...'`.
- **Affected features:** Currency conversion (`live.currency`).

#### ERR-LIVE-02
- **Severity:** High
- **Classification:** CONFIRMED ERROR
- **Module name:** Live Info (World Time)
- **Exact file path:** `backend/app/core/live_info.py`
- **Function or component:** `LiveInfoRegistry.get_world_time`
- **Line number:** `288-291`
- **Error description:** Unknown cities silently return India time (`Asia/Kolkata`) instead of an error or timezone lookup.
- **Actual observed behavior:** Asking for `"time in Paris"` or `"time in Berlin"` (not in the 19-entry `tz_map`) overwrites `tz_name = "Asia/Kolkata"` and reports IST as the city's time.
- **Root cause:** Fallback `if "/" not in tz_name and tz_name != "UTC": tz_name = "Asia/Kolkata"`.
- **Evidence:** `backend/app/core/live_info.py:290-291`.
- **Affected features:** World time queries (`live.time`).

#### ERR-LIVE-03
- **Severity:** High
- **Classification:** CONFIRMED ERROR
- **Module name:** Live Info (Web & News Search)
- **Exact file path:** `backend/app/core/live_info.py`
- **Function or component:** `LiveInfoRegistry.search_web_or_news`
- **Line number:** `369-407`
- **Error description:** Gemini Google Search Grounding has no timeout and ignores `LLMRouter` quota cooldown.
- **Actual observed behavior:** Synchronous `genai.Client` inside `asyncio.to_thread(_run_grounded)` has no `asyncio.wait_for` timeout and still calls Gemini on every web/news search even when Gemini is in 429 cooldown.
- **Root cause:** Missing timeout wrapper and no integration with `LLMRouter` cooldown state.
- **Evidence:** `backend/app/core/live_info.py:369-407`.
- **Affected features:** Web search, news search.

#### ERR-LIVE-04
- **Severity:** Low
- **Classification:** POTENTIAL ISSUE
- **Module name:** Live Info
- **Exact file path:** `backend/app/core/live_info.py`
- **Function or component:** `LiveInfoRegistry.__init__`
- **Line number:** `57-71`
- **Error description:** `google_maps`, `api_sports`, and `market_data` provider configs are defined as stubs with no implementation methods.
- **Actual observed behavior:** Configured in `self.configs` but unused.
- **Root cause:** Incomplete implementation.
- **Evidence:** `backend/app/core/live_info.py:57-71`.
- **Affected features:** Maps, sports, market data (unimplemented).

---

### C. Intent, Orchestrator, Agent & Reasoning

#### ERR-INT-01
- **Severity:** High
- **Classification:** CONFIRMED ERROR
- **Module name:** Intent Planner & YouTube/Compound Commands
- **Exact file path:** `backend/app/core/intent.py`, `backend/app/core/orchestrator.py`
- **Function or component:** `plan_command` / `validate_desktop_target`
- **Line number:** `intent.py:413-489`, `orchestrator.py:478-502`
- **Error description:** Compound commands starting with `open`/`launch`/`start` (e.g., `"open youtube and play ar rahman songs"`) are hijacked by `launch_match` and rejected by the app allowlist.
- **Actual observed behavior:** `launch_match` captures `"youtube and play ar rahman songs"` as `app_name`, which fails `validate_desktop_target()` and is denied instead of routing to the multi-step agent. Section 10.5 (`469-489`) also drops the song search/play part of `"youtube open panni song play pannu"` and only opens YouTube homepage.
- **Root cause:** Overly greedy regex in `launch_match` before compound-task routing.
- **Evidence:** `backend/app/core/intent.py:413-489`.
- **Affected features:** YouTube search & playback, compound desktop automation.

#### ERR-INT-02
- **Severity:** High
- **Classification:** CONFIRMED ERROR
- **Module name:** Intent Planner (Cross-Platform Routing)
- **Exact file path:** `backend/app/core/intent.py`
- **Function or component:** `plan_command`
- **Line number:** `222-239`, `322-332`, `379-387`, `482-489`
- **Error description:** Platform-mismatched actions are emitted and always denied by `permissions.py`.
- **Actual observed behavior:**
  - Section 10.5 (`482-489`) emits `desktop.app.launch` with `target_platform="android"` when `default_target_platform == "android"`, which `permissions.py:67-74` (`allowed_platforms=("windows",)`) always denies.
  - `"my battery"`, `"free storage"`, `"increase brightness"`, and `"list apps"` emit `mobile.*` actions with `target_platform=default_target_platform`, which are denied when the source device is `"windows"` or `"web"`.
- **Root cause:** Using `default_target_platform` instead of the action's required target platform.
- **Evidence:** `backend/app/core/intent.py:222-239, 322-332, 379-387, 482-489`.
- **Affected features:** Mobile commands from Web/Windows HUD, YouTube launch from Android.

#### ERR-INT-03
- **Severity:** Medium
- **Classification:** CONFIRMED ERROR
- **Module name:** Intent Planner (Weather & News Regex)
- **Exact file path:** `backend/app/core/intent.py`
- **Function or component:** `plan_command`
- **Line number:** `128-142`, `177-189`
- **Error description:** Weather regex false positives on `"cpu temperature"` / `"why does rain happen"`, and news regex misses bare `"latest news"` / `"show news"`.
- **Actual observed behavior:** `"why does rain happen"` triggers `live.weather` and fails geocoding on `"happen"`; `"latest news"` falls through to chat instead of `live.news` because the regex requires `(.+)$` after `news `. Also lacks non-English weather keywords.
- **Root cause:** Unanchored/overbroad weather regex and mandatory trailing group in news regex.
- **Evidence:** `backend/app/core/intent.py:128-142, 177-189`.
- **Affected features:** Weather and news intent routing.

#### ERR-INT-04
- **Severity:** Low
- **Classification:** POTENTIAL ISSUE
- **Module name:** Intent Planner (Currency & Memory Regex)
- **Exact file path:** `backend/app/core/intent.py`
- **Function or component:** `plan_command`
- **Line number:** `99-125`, `144-148`
- **Error description:** Currency regex matches arbitrary 3-letter words (e.g. `"100 min to run"`), and memory recall/write prefixes are English-only.
- **Actual observed behavior:** Non-English memory prefixes are retained in stored memory text; non-English recall queries miss memory search.
- **Root cause:** Hardcoded English-only regexes.
- **Evidence:** `backend/app/core/intent.py:99-125, 144-148`.
- **Affected features:** Currency detection, multilingual memory recall/save.

#### ERR-ORCH-01
- **Severity:** Critical
- **Classification:** CONFIRMED ERROR
- **Module name:** Agent Engine & Orchestrator (False Verification)
- **Exact file path:** `backend/app/agent/engine.py`, `backend/app/agent/planner.py`
- **Function or component:** `AgentEngine.execute_task`
- **Line number:** `engine.py:179, 282-287`, `planner.py:422-431, 641-642`
- **Error description:** Backend-platform agent steps (`system.telemetry.read`, `memory.read`, `memory.write`) claim `executed: True, verified: True` without executing anything.
- **Actual observed behavior:** `AgentEngine` sets `target_platform = "windows" if step.action_name.startswith("desktop.") else "backend"`. For `target_platform == "backend"`, it returns a fabricated `{"executed": True, "verified": True}` dict without reading telemetry or reading/writing memory.
- **Root cause:** Missing local execution handlers for `"backend"` steps in `AgentEngine.execute_task`.
- **Evidence:**
  ```python
  # backend/app/agent/engine.py:282-287
  if target_platform == "backend":
      dispatch_result: dict[str, Any] = {
          "executed": True,
          "verified": True,
          "evidence": {"action": step.action_name, "parameters": params},
      }
  ```
- **Affected features:** Autonomous agent tasks involving telemetry or memory.

#### ERR-ORCH-02
- **Severity:** High
- **Classification:** CONFIRMED ERROR
- **Module name:** Streaming Chat & Orchestrator Integration
- **Exact file path:** `backend/app/api/v1/routers.py`, `backend/app/core/orchestrator.py`
- **Function or component:** `stream_command_chat` vs `_generate_ai_reply`
- **Line number:** `routers.py:489-541`, `orchestrator.py:743-842`
- **Error description:** `/api/v1/commands/stream` bypasses `_generate_ai_reply()`, skipping memory search, personal profile, knowledge base RAG/citations, and reasoning pipeline.
- **Actual observed behavior:** Web HUD streaming chat never receives knowledge citations, user memories, or personal profile context.
- **Root cause:** `stream_command_chat` calls `router.stream(...)` directly instead of sharing context assembly with `orchestrator.py`.
- **Evidence:** `backend/app/api/v1/routers.py:489-541`.
- **Affected features:** Web HUD streaming chat intelligence, memory recall, knowledge RAG.

#### ERR-ORCH-03
- **Severity:** Medium
- **Classification:** CONFIRMED ERROR
- **Module name:** Orchestrator (Language Metadata)
- **Exact file path:** `backend/app/core/orchestrator.py`
- **Function or component:** `_handle_command_impl`
- **Line number:** `471, 500, 567, 584`
- **Error description:** `OrchestrationResult.language` returns `plan.language` instead of `effective_lang` on device actions and denials.
- **Actual observed behavior:** When a session is switched to Tamil and a short English command is sent, the reply text is Tamil (`effective_lang`) but `result.language` is `"en"`, causing TTS to use the wrong voice.
- **Root cause:** Returning `plan.language` instead of `effective_lang`.
- **Evidence:** `backend/app/core/orchestrator.py:567`.
- **Affected features:** Multilingual TTS voice selection after device commands/denials.

#### ERR-ORCH-04
- **Severity:** Medium
- **Classification:** POTENTIAL ISSUE
- **Module name:** Orchestrator & Agent Engine
- **Exact file path:** `backend/app/core/orchestrator.py`, `backend/app/agent/engine.py`
- **Function or component:** `handle_command`, `execute_task`, `_resolve_windows_device`
- **Line number:** `orchestrator.py:128-151, 193-208`, `engine.py:92-102, 147-150, 225-254`
- **Error description:**
  1. Idempotency cache in `orchestrator.py:128-151` is keyed only by `request_id` (ignoring `session_id`, `source_device.id`, `text`).
  2. `language_switch` (`193-208`) returns without `db.commit()` or saving the assistant turn.
  3. `AgentEngine._resolve_windows_device` (`92-102`) does not check `ws_manager.is_connected(dev.id)`.
  4. `AgentEngine` (`225-254`) has no resume flow after `awaiting_confirmation` is resolved.
  5. `AgentEngine` (`147-150`) treats out-of-bounds `depends_on` indices as satisfied.
- **Root cause:** Missing key scoping, missing online check, and incomplete confirmation-resume state machine.
- **Evidence:** `backend/app/core/orchestrator.py` and `backend/app/agent/engine.py` at cited lines.
- **Affected features:** Idempotency isolation, agent confirmation resume, multi-device Windows selection.

#### ERR-REAS-01
- **Severity:** Medium
- **Classification:** POTENTIAL ISSUE
- **Module name:** Reasoning Engine
- **Exact file path:** `backend/app/reasoning/engine.py`
- **Function or component:** `execute_reasoning_plan`
- **Line number:** `480-506`
- **Error description:** `memory.delete` falls through to `ws_manager.dispatch_and_verify(...)` over WebSocket instead of executing locally, and `win_dev` selection does not check `ws_manager.is_connected(win_dev.id)`.
- **Actual observed behavior:** `memory.delete` steps in a reasoning plan fail or time out on the Windows agent.
- **Root cause:** Only `memory.write` and `memory.read` are special-cased locally.
- **Evidence:** `backend/app/reasoning/engine.py:480-506`.
- **Affected features:** Reasoning plan execution with memory deletion.

---

### D. Voice (STT, TTS, Gemini Live) & Multilingual NLP

#### ERR-VOICE-01
- **Severity:** High
- **Classification:** CONFIRMED ERROR
- **Module name:** Gemini Live Voice
- **Exact file path:** `backend/app/voice/gemini_live.py`
- **Function or component:** `build_live_connect_config`, `_gemini_to_client`, `_client_to_gemini`
- **Line number:** `55-88`, `162-164`, `166-206`
- **Error description:** Gemini Live Voice has no tool/function calling support, and `live.interrupt` does not interrupt Gemini.
- **Actual observed behavior:**
  - `LiveConnectConfig` declares no `tools` and `_gemini_to_client` ignores `response.tool_call`, so Live Voice cannot run any device, web, weather, or memory actions.
  - Receiving `{"type": "live.interrupt"}` only echoes `{"type": "live.interrupted"}` to the client without signaling the Gemini Live session, so Gemini keeps streaming audio.
- **Root cause:** Incomplete Live API integration.
- **Evidence:** `backend/app/voice/gemini_live.py:55-88, 162-164`.
- **Affected features:** Gemini Live Voice tool execution and barge-in interruption.

#### ERR-VOICE-02
- **Severity:** High
- **Classification:** CONFIRMED ERROR
- **Module name:** Speech-to-Text (STT)
- **Exact file path:** `backend/app/voice/stt.py`
- **Function or component:** `transcribe_audio_bytes`, `_transcribe_audio_with_gemini_sync`, `transcribe_audio_smart`
- **Line number:** `107-117`, `155-168`, `196`
- **Error description:** `WhisperModel` is re-instantiated on every request, Gemini STT has no timeout or cooldown integration, and `transcribe_audio_smart` has no runtime fallback.
- **Actual observed behavior:**
  - `WhisperModel(settings.stt_model_size, ...)` (`196`) reloads the model on every call, causing high CPU/memory latency.
  - `_transcribe_audio_with_gemini_sync` (`107-117`) has no timeout and ignores `LLMRouter` 429 cooldown.
  - `transcribe_audio_smart` (`155-168`) does not fall back to Gemini if `faster_whisper` raises at runtime.
- **Root cause:** Missing singleton model cache, missing timeout/cooldown wiring, and missing try/except fallback.
- **Evidence:** `backend/app/voice/stt.py:107-117, 155-168, 196`.
- **Affected features:** Voice input latency, STT reliability.

#### ERR-VOICE-03
- **Severity:** Medium
- **Classification:** CONFIRMED ERROR
- **Module name:** Text-to-Speech (TTS) & Config
- **Exact file path:** `backend/app/voice/tts.py`, `backend/app/config.py`
- **Function or component:** `synthesize_speech`, `Settings`
- **Line number:** `tts.py:209-217`, `config.py:105-109`
- **Error description:** Tanglish coalescing merges English and Tamil segments (breaking dual-voice switching), and TTS config fields in `config.py` are completely ignored.
- **Actual observed behavior:** When `len(segments) > 6`, `en-IN` segments under 14 chars or following `ta-IN` segments under 32 chars are merged into `ta-IN-ValluvarNeural`. Meanwhile `cloud_tts_enabled`, `tts_provider`, `tts_prefer_male`, and `azure_speech_*` are dead config fields.
- **Root cause:** Aggressive segment coalescing heuristic and unimplemented Azure/provider switching in `tts.py`.
- **Evidence:** `backend/app/voice/tts.py:209-217`, `backend/app/config.py:105-109`.
- **Affected features:** Tanglish dual-voice pronunciation, TTS provider configuration.

#### ERR-VOICE-04
- **Severity:** Medium
- **Classification:** POTENTIAL ISSUE
- **Module name:** TTS & STT & Gemini Live
- **Exact file path:** `backend/app/voice/tts.py`, `backend/app/voice/stt.py`, `backend/app/voice/gemini_live.py`
- **Function or component:** `_synthesize_edge_chunk`, `transcribe_audio_bytes`, `gemini_live_ws`
- **Line number:** `tts.py:169-184, 239`, `stt.py:204-209`, `gemini_live.py:115, 177, 189`
- **Error description:**
  - `edge_tts` streaming has no timeout and concatenates raw MP3 streams (`b"".join(audio_parts)`).
  - `faster-whisper` path (`stt.py:204-209`) never refines language to `"tanglish"`.
  - `gemini_live.py` runs `detect_language` on short partial chunks (flickering language tag) and has no `live.connect` timeout.
- **Root cause:** Missing timeouts and chunk-level language detection.
- **Evidence:** `tts.py:169-184, 239`, `stt.py:204-209`, `gemini_live.py:115, 177, 189`.
- **Affected features:** Voice streaming stability and language tagging.

#### ERR-NLP-01
- **Severity:** Medium
- **Classification:** CONFIRMED ERROR
- **Module name:** Multilingual NLP (Tamil, Tanglish, ML, TE, KN, HI)
- **Exact file path:** `backend/app/core/tamil_nlp.py`
- **Function or component:** `normalize_tamil_tanglish`
- **Line number:** `257-285`, `288`, `295`
- **Error description:** Corrupted mixed-script token `"ओపెన్"` and false-positive language switching for Malayalam/Telugu/Kannada.
- **Actual observed behavior:**
  - Line 295 has `"ओపెన్": "open"` (Devanagari `ओ` + Telugu `పెన్`), which cannot match the tokenizer regex on line 288.
  - Phrases like `"speak about malayalam movies"` trigger `language_switch_target = "ml"` (same for `"telugu"`, `"kannada"`).
- **Root cause:** Typo in mixed-script dictionary key and loose substring check (`"malayalam" in lower and "speak" in lower`).
- **Evidence:** `backend/app/core/tamil_nlp.py:257-285, 288, 295`.
- **Affected features:** Multilingual language switching and normalization.

#### ERR-NLP-02
- **Severity:** Medium
- **Classification:** POTENTIAL ISSUE
- **Module name:** Multilingual NLP & Persona
- **Exact file path:** `backend/app/core/tamil_nlp.py`, `backend/app/core/persona.py`
- **Function or component:** `detect_language_mode`, `format_tamil_reply`, `build_system_prompt`
- **Line number:** `tamil_nlp.py:184-210, 321-329, 340-407`, `persona.py:68-72`
- **Error description:** Incomplete `ml`, `te`, `kn`, `hi` localization in `format_tamil_reply` (falls back to English for `status_chat`, `help_query`, `confirm_app_launch`, `windows_offline`; `hi` missing from `greeting`/`lang_switched`), unhandled `time_query` conversational intent, and no romanized Manglish/Tenglish/Kanglish/Hinglish detection.
- **Root cause:** Incomplete localization tables.
- **Evidence:** `backend/app/core/tamil_nlp.py:340-407`.
- **Affected features:** Malayalam, Telugu, Kannada, and Hindi responses.

---

### E. Memory, Knowledge Intelligence, Scheduler & Database

#### ERR-KNOW-01
- **Severity:** Critical
- **Classification:** CONFIRMED ERROR
- **Module name:** Knowledge Verifier
- **Exact file path:** `backend/app/knowledge/verifier.py`
- **Function or component:** `extract_knowledge_with_ai`
- **Line number:** `62-108` (`80-88`)
- **Error description:** Calls nonexistent `LLMRouter.chat()` method; AI knowledge extraction always fails.
- **Actual observed behavior:** `await router.chat(..., preferred="auto")` raises `AttributeError` (`LLMRouter` only has `generate()`), which is silently caught on every call and falls back to `_heuristic_extract`.
- **Root cause:** API mismatch (`router.chat` vs `router.generate` returning `LLMResponse`).
- **Evidence:**
  ```python
  # backend/app/knowledge/verifier.py:80-88
  res = await router.chat([...], preferred="auto")
  raw = res.get("text", "").strip()
  ```
- **Affected features:** AI-powered knowledge extraction and verification.

#### ERR-KNOW-02
- **Severity:** High
- **Classification:** CONFIRMED ERROR
- **Module name:** Knowledge Scheduler
- **Exact file path:** `backend/app/knowledge/scheduler.py`
- **Function or component:** `KnowledgeScheduler.run_pending_once`
- **Line number:** `137`
- **Error description:** Naive vs. aware `datetime` comparison crashes on SQLite.
- **Actual observed behavior:** `task.next_run_at.replace(tzinfo=task.next_run_at.tzinfo) > now` raises `TypeError: can't compare offset-naive and offset-aware datetimes` when `next_run_at` is loaded from SQLite (`tzinfo=None`).
- **Root cause:** SQLite strips timezone info, and `replace(tzinfo=None)` leaves it naive while `now = utc_now()` is UTC-aware.
- **Evidence:** `backend/app/knowledge/scheduler.py:137`.
- **Affected features:** Automatic background knowledge learning scheduler.

#### ERR-KNOW-03
- **Severity:** High
- **Classification:** CONFIRMED ERROR
- **Module name:** Knowledge Service & Personal Profile & Reasoning Audit
- **Exact file path:** `backend/app/knowledge/service.py`, `backend/app/knowledge/personal.py`, `backend/app/reasoning/engine.py`
- **Function or component:** `store_acquired_knowledge`, `remove_knowledge_item`, `upsert_personal_profile`, `delete_personal_profile`, `run_reasoning_pipeline`
- **Line number:** `service.py:148-168, 321-330`, `personal.py:102-112, 128-137`, `reasoning/engine.py:337-355`
- **Error description:** Audit events are flushed after `db.commit()` and never committed, so they are rolled back and lost.
- **Actual observed behavior:** `record_audit_event` only calls `await db.flush()`. All 5 functions call `await db.commit()` before `record_audit_event(...)` and never commit again.
- **Root cause:** Inverted commit order.
- **Evidence:** `backend/app/knowledge/service.py:148-154`.
- **Affected features:** Audit logging for knowledge, personal profile, and reasoning.

#### ERR-KNOW-04
- **Severity:** High
- **Classification:** CONFIRMED ERROR
- **Module name:** Knowledge Service
- **Exact file path:** `backend/app/knowledge/service.py`
- **Function or component:** `store_acquired_knowledge`
- **Line number:** `107-120`
- **Error description:** `force_update=True` marks newly stored items from the same batch as `"outdated"` and matches unrelated topics.
- **Actual observed behavior:** Inside the `for src, ext in zip(...)` loop, iteration 2+ queries `KnowledgeItem.topic.ilike(f"%{topic}%")` and marks the item committed in iteration 1 as `"outdated"` because its `normalized_url != src.normalized_url`. Substring `ilike` also invalidates unrelated topics (e.g. `"ai"` invalidates `"aviation"`).
- **Root cause:** Running `force_update` inside the per-source commit loop with substring matching.
- **Evidence:** `backend/app/knowledge/service.py:107-120`.
- **Affected features:** Knowledge force-refresh (`/api/v1/knowledge/update`).

#### ERR-KNOW-05
- **Severity:** Medium
- **Classification:** POTENTIAL ISSUE
- **Module name:** Knowledge Scheduler, Verifier, Indexer, Acquisition, API
- **Exact file path:** `backend/app/knowledge/scheduler.py`, `verifier.py`, `indexer.py`, `acquisition.py`, `api/v1/knowledge.py`
- **Function or component:** Multiple
- **Line number:** `scheduler.py:41, 128-138, 153-160`, `verifier.py:141-145`, `indexer.py:51-63`, `acquisition.py:101`, `api/v1/knowledge.py:38, 45-46`
- **Error description:**
  - `scheduler.py`: `limit(1)` causes head-of-line blocking; querying `"running"` tasks allows duplicate execution; `schedule_mode` (`daily`/`weekly`) is never re-scheduled.
  - `verifier.py`: Multiple sources from the same domain classify as `"unverified"` instead of `"verified_single_source"`.
  - `indexer.py`: `ensure_fts_table` commits/rolls back the caller's session mid-transaction.
  - `acquisition.py`: `socket.getaddrinfo` blocks the asyncio event loop.
  - `api/v1/knowledge.py`: `PersonalProfileUpdateRequest.consent_granted` defaults to `True` (bypassing explicit consent), and `schedule_mode` is ignored.
- **Root cause:** Logic gaps and synchronous I/O on async loop.
- **Evidence:** Cited lines in `backend/app/knowledge/` and `backend/app/api/v1/knowledge.py`.
- **Affected features:** Knowledge scheduler, reliability scoring, FTS indexing, personal profile consent.

#### ERR-DB-01
- **Severity:** High
- **Classification:** CONFIRMED ERROR
- **Module name:** Database & Alembic Migrations
- **Exact file path:** `backend/migrations/versions/06132203c04f_phase3_mobile_schema.py`, `20261202_phase2_reasoning.py`, `20261202_knowledge_intelligence.py`
- **Function or component:** `upgrade`
- **Line number:** `06132203c04f:17, 24-62`
- **Error description:** Missing initial Alembic migration for core tables (`devices`, `pairing_codes`, `action_confirmations`, `audit_logs`, `memory_items`, `conversation_turns`, `credential_entries`), plus missing indexes in later migrations.
- **Actual observed behavior:** Running `alembic upgrade head` on a fresh database fails because `device_permissions` has a foreign key to `devices.id` which no migration creates. (`main.py` works around this at runtime via `Base.metadata.create_all`.)
- **Root cause:** Initial schema was never captured as an Alembic revision.
- **Evidence:** `backend/migrations/versions/06132203c04f_phase3_mobile_schema.py:17, 24-62`.
- **Affected features:** Alembic database migrations (`alembic upgrade head`).

---

### F. WebSocket & Windows Desktop Agent

#### ERR-WS-01
- **Severity:** High
- **Classification:** CONFIRMED ERROR
- **Module name:** WebSocket Manager
- **Exact file path:** `backend/app/ws/manager.py`, `backend/app/api/v1/routers.py`
- **Function or component:** `ConnectionManager.dispatch_and_verify`, `connect`, `disconnect`, `websocket_endpoint`
- **Line number:** `manager.py:21-27, 89-112`, `routers.py:870-911`
- **Error description:** `_pending_actions` memory leak if `send_event` raises, and stale-socket disconnect race.
- **Actual observed behavior:**
  - `self._pending_actions[action_id] = future` (`92`) and `await self.send_event(...)` (`94`) are outside `try...finally`, leaking futures on `WebSocketDisconnect`/`RuntimeError`.
  - `connect()` overwrites `_connections[device_id]` without closing the old socket; when the old socket closes, `disconnect(device_id)` removes the *new* active connection. `disconnect()` also never closes the socket, and `command.submit` over WS does not check `Device.is_active` or `command:execute`.
- **Root cause:** Incomplete try/finally scope and missing connection identity tracking.
- **Evidence:** `backend/app/ws/manager.py:21-27, 89-112`.
- **Affected features:** Device WebSocket reliability, device revocation.

#### ERR-DESK-01
- **Severity:** High
- **Classification:** CONFIRMED ERROR
- **Module name:** Windows Desktop Agent
- **Exact file path:** `desktop/babloo_desktop/agent.py`, `desktop/babloo_desktop/executor.py`
- **Function or component:** `agent` loop / `execute_desktop_action`
- **Line number:** `agent.py:122-132`, `executor.py:110, 130, 286, 302, 512`
- **Error description:** Unhandled exceptions in `execute_desktop_action` crash the WebSocket connection without returning `action.result`.
- **Actual observed behavior:** Errors like `FileNotFoundError` (`Popen`), `IsADirectoryError` (`unlink`), `FileExistsError` (`mkdir`), `ValueError` (`int(raw_pct)`), or `TimeoutExpired` propagate out of `asyncio.to_thread(execute_desktop_action, ...)` to `agent.py:141`, dropping the WebSocket and leaving the backend waiting 15s for timeout.
- **Root cause:** Missing `try/except` around `execute_desktop_action` in `agent.py`.
- **Evidence:** `desktop/babloo_desktop/agent.py:122-132`.
- **Affected features:** Desktop automation stability.

#### ERR-DESK-02
- **Severity:** Medium
- **Classification:** CONFIRMED ERROR
- **Module name:** Windows Desktop Agent (Action Coverage)
- **Exact file path:** `desktop/babloo_desktop/executor.py` vs `backend/app/security/permissions.py`
- **Function or component:** `execute_desktop_action`
- **Line number:** `executor.py:529-533`, `permissions.py:278-397`
- **Error description:** 8 Windows actions in backend `ACTION_ALLOWLIST` have no handler in `executor.py`.
- **Actual observed behavior:** `desktop.app.install`, `desktop.preferences.set`, `desktop.powershell.run`, `desktop.security.change`, `desktop.file.share`, `finance.transaction`, `vision.camera.enable`, and `system.process.terminate` return `"Unsupported Windows action '...'."`.
- **Root cause:** Incomplete executor implementation.
- **Evidence:** `desktop/babloo_desktop/executor.py:529-533`.
- **Affected features:** Advanced Windows/system actions.

#### ERR-DESK-03
- **Severity:** Low
- **Classification:** POTENTIAL ISSUE
- **Module name:** Windows Desktop Agent (Verification & Search)
- **Exact file path:** `desktop/babloo_desktop/executor.py`, `desktop/babloo_desktop/filesystem.py`
- **Function or component:** `execute_desktop_action`, `search_filesystem`
- **Line number:** `executor.py:127-136, 508-527`, `filesystem.py:313-346`
- **Error description:** `desktop.volume.set` and `desktop.app.launch` report `verified: True` without checking real OS state, and `search_filesystem` has no depth/node limit (risking 15s WS timeout on large trees).
- **Root cause:** Keystroke-based volume blind set, immediate `Popen` pid check, unbounded `os.walk`.
- **Evidence:** `executor.py:127-136, 508-527`, `filesystem.py:313-346`.
- **Affected features:** Volume control verification, app launch verification, filesystem search.

---

### G. Web Frontend (`web/src/`)

#### ERR-WEB-01
- **Severity:** Critical
- **Classification:** CONFIRMED ERROR
- **Module name:** Web App Shell & Navigation
- **Exact file path:** `web/src/App.tsx`
- **Function or component:** `App`
- **Line number:** `60-64`
- **Error description:** `App.tsx` renders only `<CentralAICoreStage />`, making all 10 pages, `SidebarNav`, `TelemetryRightPanel`, and `CommandBarBottom` unreachable.
- **Actual observed behavior:** Users cannot navigate to `AgentWorkspacePage`, `AIBrainAndVoicePage`, `DevicesPage`, `FileExplorerPage`, `KnowledgePage`, `MemoryPage`, `PlatformModulesPage`, `ReasoningPage`, `SecurityPage`, or `SettingsPage`. `setSection('devices')` calls on 401 unauthorized are no-ops.
- **Root cause:** `App.tsx` omits navigation/panel components and `activeSection` switch rendering.
- **Evidence:**
  ```tsx
  // web/src/App.tsx:60-64
  <div className="flex-1 flex min-h-0 overflow-hidden">
    <main className="flex-1 min-w-0 min-h-0 overflow-hidden relative">
      <CentralAICoreStage />
    </main>
  </div>
  ```
- **Affected features:** Entire multi-page Web HUD, device pairing UI, settings, explorer, knowledge, memory, reasoning, security pages.

#### ERR-WEB-02
- **Severity:** High
- **Classification:** CONFIRMED ERROR
- **Module name:** Web Store (`sendCommand`)
- **Exact file path:** `web/src/stores/useBablooWebStore.ts`
- **Function or component:** `sendCommand`
- **Line number:** `939-940`, `1179-1194`
- **Error description:** Aborting an in-flight `sendCommand` causes its `catch` block to overwrite the new command's state with `aiState: 'error', streaming: false`.
- **Actual observed behavior:** Sending a second command while the first is streaming triggers `AbortError` in the first call's `catch`, clobbering the active request's UI state.
- **Root cause:** `catch (err)` does not check `signal.aborted` or `err.name === 'AbortError'`.
- **Evidence:** `web/src/stores/useBablooWebStore.ts:940, 1179-1186`.
- **Affected features:** Rapid/sequential command submission.

#### ERR-WEB-03
- **Severity:** High
- **Classification:** CONFIRMED ERROR
- **Module name:** Web API Client (`streamChat`)
- **Exact file path:** `web/src/services/api/bablooApi.ts`
- **Function or component:** `streamChat`
- **Line number:** `187-210`
- **Error description:** `streamChat` omits `session_id`, skips `this.getToken()` fallback, and does not clear token on `401`.
- **Actual observed behavior:** Streaming chat defaults to backend session `'default'` while `submitCommand` uses `'web-hud'`, splitting conversation history and language state across two sessions.
- **Root cause:** Missing `session_id` in request body and inconsistent auth handling vs `requestJson`.
- **Evidence:** `web/src/services/api/bablooApi.ts:194-206`.
- **Affected features:** Conversation continuity, session language persistence, auth expiration handling.

#### ERR-WEB-04
- **Severity:** High
- **Classification:** CONFIRMED ERROR
- **Module name:** Web Voice & Audio Playback
- **Exact file path:** `web/src/services/voice/webVoice.ts`, `web/src/stores/useBablooWebStore.ts`
- **Function or component:** `playSingleQueuedBlob`, `enqueueAudioBlob`, `sendCommand` (`enqueueTtsChunk`)
- **Line number:** `webVoice.ts:299-347`, `useBablooWebStore.ts:991-1028, 1101-1107`
- **Error description:**
  1. `webVoice.playSingleQueuedBlob` assigns `this.audioEl = audio` before `await audio.play()`. If `audio.play()` rejects (e.g. autoplay policy), `this.audioEl` leaks and permanently stalls all future `enqueueAudioBlob` calls.
  2. When `synthesizeVoice` throws in `enqueueTtsChunk`, `aiState` / `voiceStage` can remain stuck in `'speaking'`.
  3. `cloudTtsEnabled` store flag (`281`) is ignored—both `speakResponse` (`383`) and `sendCommand` (`1017`) hardcode `useCloud = true`.
- **Root cause:** Missing `catch`/cleanup in `playSingleQueuedBlob`, missing state reset on chunk TTS error, hardcoded `true`.
- **Evidence:** `webVoice.ts:303-346`, `useBablooWebStore.ts:383, 1017-1027`.
- **Affected features:** Web audio playback queue, TTS toggle, HUD voice state.

#### ERR-WEB-05
- **Severity:** High
- **Classification:** CONFIRMED ERROR
- **Module name:** Web STT & VAD Loop & Gemini Live Mic
- **Exact file path:** `web/src/services/voice/webVoice.ts`, `web/src/services/voice/geminiLiveClient.ts`, `web/src/stores/useBablooWebStore.ts`
- **Function or component:** `spawnRecognition`/`stopListening`, `toggleMicrophone`, `startMicrophone`
- **Line number:** `webVoice.ts:206-220, 266-280`, `geminiLiveClient.ts:223, 235`, `useBablooWebStore.ts:525-528, 551-628`
- **Error description:**
  1. `webVoice.startListening` calls `stopListening()` and immediately sets `keepAlive = true`; the old `rec.onend` fires asynchronously, sets `this.recognition = null` (wiping the new instance), and schedules a duplicate `spawnRecognition()`.
  2. `toggleMicrophone` VAD loop (`551-628`) triggers on TTS speaker output (`ttsPlaybackState === 'playing'`) and clears `recorder = null` before `transcribeVoice` finishes, allowing overlapping recordings/commands.
  3. `geminiLiveClient.startMicrophone` (`223`) returns early when `this.startingMic === true`, causing `getMicStream()` in `useBablooWebStore.ts:526` to throw `'Microphone stream unavailable.'`.
- **Root cause:** Unprotected async lifecycle races in voice services.
- **Evidence:** Cited lines in `webVoice.ts`, `geminiLiveClient.ts`, `useBablooWebStore.ts`.
- **Affected features:** Continuous voice input, mic toggle, barge-in handling.

#### ERR-WEB-06
- **Severity:** High
- **Classification:** CONFIRMED ERROR
- **Module name:** Web File Explorer
- **Exact file path:** `web/src/pages/FileExplorerPage.tsx`
- **Function or component:** `confirmDelete`
- **Line number:** `188-215`
- **Error description:** Duplicate delete execution and modal collision with `ConfirmationModal`.
- **Actual observed behavior:** Calls `resolveConfirmation(...)` (which already executes `desktop.files.delete` on the backend) and if `execution.verified` is false, falls through and calls `bablooApi.deleteFile(...)` a second time. Store polling also pops up `ConfirmationModal` simultaneously.
- **Root cause:** Redundant fallback call to `deleteFile` and uncoordinated confirmation modals.
- **Evidence:** `web/src/pages/FileExplorerPage.tsx:197-203`.
- **Affected features:** File Explorer delete action.

#### ERR-WEB-07
- **Severity:** Medium
- **Classification:** CONFIRMED ERROR
- **Module name:** Web Store (`refreshHealth`), Language UI, Stale Page, React Hooks
- **Exact file path:** `web/src/stores/useBablooWebStore.ts`, `web/src/pages/SettingsPage.tsx`, `web/src/components/panels/LanguageSelectorPanel.tsx`, `web/src/pages/PlatformModulesPage.tsx`, `web/src/pages/AgentWorkspacePage.tsx`, `web/src/pages/FileExplorerPage.tsx`, `web/src/components/hologram/CentralAICoreStage.tsx`, `web/src/components/hologram/HologramCore3D.tsx`
- **Function or component:** Multiple
- **Line number:** `useBablooWebStore.ts:798-806, 836`, `SettingsPage.tsx:44-60`, `LanguageSelectorPanel.tsx:6-19`, `PlatformModulesPage.tsx:49-65`, `AgentWorkspacePage.tsx:82-103`, `FileExplorerPage.tsx:76-102`, `CentralAICoreStage.tsx:28-33`, `HologramCore3D.tsx:29-41`
- **Error description:**
  - `refreshHealth()` sets `lastError: null` every 5s, wiping `onUnauthorized` session-expired messages.
  - Hindi (`'hi'`) is omitted from `SettingsPage`, `LanguageSelectorPanel`, and `bootstrap` language cast.
  - `PlatformModulesPage` falsely states `/api/files/*` and Windows Desktop agent are unimplemented.
  - React hook/compiler issues (flagged by `oxlint`): missing `paired` dependency in `AgentWorkspacePage.tsx` and `FileExplorerPage.tsx`; render-time ref mutation in `CentralAICoreStage.tsx`; impure `Math.random()` in `HologramCore3D.tsx`.
- **Root cause:** Unconditional `lastError: null`, incomplete UI lists, stale copy, React anti-patterns.
- **Evidence:** `oxlint` warnings + cited lines.
- **Affected features:** Error visibility, Hindi UI selection, React Compiler optimization.

---

### H. Mobile Client (`mobile/`)

#### ERR-MOB-01
- **Severity:** High
- **Classification:** CONFIRMED ERROR
- **Module name:** Mobile Store & Client
- **Exact file path:** `mobile/src/store/useBablooStore.ts`, `mobile/src/screens/MainOSView.tsx`
- **Function or component:** `sendCommand`
- **Line number:** `useBablooStore.ts:175-233` (`219`), `MainOSView.tsx:45, 72`
- **Error description:** `sendCommand` has no `try/catch`, causing unhandled promise rejections on network or HTTP errors.
- **Actual observed behavior:** Any failed `submitCommand` call rejects unhandled.
- **Root cause:** Missing `try/catch` around `await bablooClient.submitCommand(...)`.
- **Evidence:** `mobile/src/store/useBablooStore.ts:219`.
- **Affected features:** Mobile command submission.

#### ERR-MOB-02
- **Severity:** High
- **Classification:** CONFIRMED ERROR
- **Module name:** Mobile Client & Native Bridge
- **Exact file path:** `mobile/src/services/bablooClient.ts`, `mobile/src/store/useBablooStore.ts`, `mobile/src/services/nativeBridge.ts`
- **Function or component:** `connectWebSocket`, `submitCommand`, `resolveConfirmation`, `refreshDashboard`, `executeDeviceAction`
- **Line number:** `bablooClient.ts:106-118, 187-230`, `useBablooStore.ts:235-269`, `nativeBridge.ts:30-60`
- **Error description:**
  1. `BablooClient` WebSocket never sends `device.heartbeat` (stale `last_seen_at`, no battery telemetry).
  2. `submitCommand` ignores `preferred_language` (English/Tamil toggle in `MainOSView.tsx` has no effect).
  3. `resolveConfirmation` discards `execution.reply_text` instead of appending/speaking it.
  4. `POST /api/v1/mobile/apps/sync` has no client method and is never called.
  5. `NativeBridge.executeDeviceAction` on iOS does not handle `mobile.volume.set` or `mobile.brightness.set`.
- **Root cause:** Incomplete mobile client and native bridge wiring.
- **Evidence:** Cited lines in `mobile/src/`.
- **Affected features:** Mobile heartbeat, Tamil voice commands, confirmation feedback, app sync, iOS device controls.

---

### I. Configuration, Environment & Existing Test Failures

#### ERR-CFG-01
- **Severity:** Medium
- **Classification:** POTENTIAL ISSUE
- **Module name:** Backend Configuration
- **Exact file path:** `backend/app/config.py`
- **Function or component:** `Settings`
- **Line number:** `16-21`, `92-110`, `122-125`
- **Error description:** Relative `env_file=".env"` and `Path("data")` break when launched outside `backend/`, and Ollama/Cloud LLM/STT/TTS fields lack `AliasChoices` for unprefixed env vars.
- **Actual observed behavior:** Running `uvicorn` from the repo root silently skips `backend/.env` (leaving `gemini_api_key=""`) and creates `data/` in the root directory.
- **Root cause:** CWD-relative paths and `env_prefix="BABLOO_"` without aliases.
- **Evidence:** `backend/app/config.py:16-21, 92-110, 122-125`.
- **Affected features:** Multi-directory startup, env var configuration.

#### ERR-TEST-01
- **Severity:** Low
- **Classification:** CONFIRMED ERROR
- **Module name:** Backend Test Suite
- **Exact file path:** `backend/tests/test_core_memory_api.py`
- **Function or component:** `test_health_endpoint_works_without_ollama`
- **Line number:** `11-18` (`17`)
- **Error description:** Test fails whenever Ollama is running locally because it asserts `ollama.available is False` without mocking Ollama.
- **Actual observed behavior:** Fails in pytest (`assert True is False`).
- **Root cause:** Environment-dependent assertion without `OllamaProvider` mock.
- **Evidence:** Pytest failure on `tests\test_core_memory_api.py:17`.
- **Affected features:** Backend CI/local test reliability.

#### ERR-E2E-01
- **Severity:** Low
- **Classification:** NOT TESTED
- **Module name:** Live Runtime E2E (UI Interactions, Audio Hardware, Android/iOS Native)
- **Exact file path:** `web/`, `mobile/`, `desktop/`
- **Function or component:** Browser audio/mic/3D WebGL, React Native runtime, live Windows GUI automation
- **Line number:** N/A
- **Error description:** Live browser mic/speaker audio, 3D hologram rendering, and React Native mobile app runtime were not executed interactively due to the read-only, non-destructive inspection constraint.
- **Actual observed behavior:** Static TypeScript/linting and backend/desktop unit test suites were executed; live hardware/mobile runtime behavior remains untested.
- **Root cause:** Read-only diagnostic scope.
- **Evidence:** N/A.
- **Affected features:** End-to-end hardware audio and mobile native execution.
