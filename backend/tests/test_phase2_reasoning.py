"""Tests for BABLOO Phase 2 Advanced Reasoning & Decision Intelligence."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.core.providers import LLMResponse
from app.db.session import get_session_factory
from app.knowledge.acquisition import AcquiredSource, normalize_url
from app.knowledge.service import store_acquired_knowledge
from app.reasoning.engine import classify_reasoning_mode


def _pair_device(client: TestClient, name: str, scopes: list[str] | None = None) -> dict[str, str]:
    init = client.post(
        "/api/v1/auth/pair/init",
        json={
            "device_name": name,
            "platform": "web",
            "requested_scopes": scopes or ["command:execute", "memory:read", "memory:write"],
        },
    ).json()
    comp = client.post(
        "/api/v1/auth/pair/complete",
        json={"code": init["code"], "device_name": name, "platform": "web"},
    ).json()
    return {"Authorization": f"Bearer {comp['access_token']}"}


def test_reasoning_mode_classifier():
    assert classify_reasoning_mode("Compare FastAPI vs Django for my project") == "decision_comparison"
    assert classify_reasoning_mode("BABLOO, help me build an AI cybersecurity project") == "project_planning"
    assert classify_reasoning_mode("Debug why this Python asyncio function hangs") == "problem_solving"
    assert classify_reasoning_mode("Hello Babloo") == "standard"


@pytest.mark.asyncio
async def test_decision_comparison_planning_and_knowledge_integration(client: TestClient, monkeypatch):
    headers = _pair_device(client, "Phase2Tester")
    factory = get_session_factory()

    # Seed conflicting knowledge to verify uncertainty handling
    async with factory() as db:
        await store_acquired_knowledge(
            db,
            topic="AI cybersecurity latency",
            sources=[
                AcquiredSource(
                    title="Benchmark A",
                    url="https://example.org/cyber-a",
                    normalized_url=normalize_url("https://example.org/cyber-a"),
                    publisher="LabA",
                    text="Packet inspection latency is 12 ms on FastAPI.",
                ),
                AcquiredSource(
                    title="Benchmark B",
                    url="https://example.com/cyber-b",
                    normalized_url=normalize_url("https://example.com/cyber-b"),
                    publisher="LabB",
                    text="Packet inspection latency is 45 ms on FastAPI.",
                ),
            ],
            actor_device_id="phase2_seed",
        )

    async def _fake_generate(self, messages, preferred="auto"):
        payload = {
            "objective": "Build an AI cybersecurity monitoring architecture",
            "category": "planning",
            "options": [
                {
                    "name": "FastAPI + Async Packet Analyzer",
                    "pros": ["High async throughput", "Native Pydantic validation"],
                    "cons": ["Requires worker tuning"],
                    "risk_level": "low",
                    "estimated_cost": "Low",
                    "estimated_time": "2 weeks",
                    "priority_score": 9,
                },
                {
                    "name": "Monolithic Polling Script",
                    "pros": ["Simple setup"],
                    "cons": ["Poor concurrency"],
                    "risk_level": "high",
                    "estimated_cost": "Low",
                    "estimated_time": "3 days",
                    "priority_score": 4,
                },
            ],
            "recommended_option": "FastAPI + Async Packet Analyzer",
            "rationale": "FastAPI provides low-latency async endpoints and clean schema validation.",
            "missing_information": ["Target network interface throughput"],
            "verified_facts": ["FastAPI supports async ASGI concurrency."],
            "assumptions": ["Local Python 3.12 runtime is available."],
            "uncertainties": ["Conflicting packet inspection latency benchmarks (12 ms vs 45 ms)."],
            "plan_steps": [
                {
                    "step_number": 1,
                    "title": "Design telemetry schema",
                    "description": "Define packet event schema and risk rules.",
                    "depends_on": [],
                    "priority": "high",
                    "action_name": None,
                    "parameters": {},
                },
                {
                    "step_number": 2,
                    "title": "Save architecture note to memory",
                    "description": "Persist selected architecture.",
                    "depends_on": [1],
                    "priority": "medium",
                    "action_name": "memory.write",
                    "parameters": {"key": "cyber_arch", "content": "FastAPI Async"},
                },
            ],
            "user_reply": "I recommend FastAPI + Async Packet Analyzer for your AI cybersecurity project.",
        }
        return LLMResponse(text=json.dumps(payload), provider="gemini", model="gemini-2.5-flash")

    monkeypatch.setattr("app.core.providers.LLMRouter.generate", _fake_generate)

    resp = client.post(
        "/api/v1/reasoning/analyze",
        json={"query": "BABLOO, help me build an AI cybersecurity project"},
        headers=headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["recommended_option"] == "FastAPI + Async Packet Analyzer"
    assert len(data["options"]) == 2
    assert len(data["plan_steps"]) == 2
    assert data["plan_id"] is not None

    # Execute the plan -> step 1 advisory + step 2 authorized memory.write
    exec_resp = client.post(f"/api/v1/reasoning/plans/{data['plan_id']}/execute", headers=headers)
    assert exec_resp.status_code == 200
    assert exec_resp.json()["status"] == "completed"
    assert exec_resp.json()["current_step"] == 2

    # Decision & Plan persistence check
    decs = client.get("/api/v1/reasoning/decisions", headers=headers).json()
    assert any(d["id"] == data["decision_id"] for d in decs)


def test_reasoning_permission_enforcement_and_emergency_stop(client: TestClient, monkeypatch):
    # Device with NO desktop:control scope
    limited_headers = _pair_device(client, "LimitedDev", scopes=["command:execute"])

    async def _fake_generate(self, messages, preferred="auto"):
        payload = {
            "objective": "Launch application",
            "category": "planning",
            "options": [],
            "recommended_option": "Use desktop.app.launch",
            "rationale": "Attempt tool execution.",
            "verified_facts": [],
            "assumptions": [],
            "uncertainties": [],
            "plan_steps": [
                {
                    "step_number": 1,
                    "title": "Launch Chrome",
                    "description": "Requires desktop:control scope",
                    "depends_on": [],
                    "priority": "high",
                    "action_name": "desktop.app.launch",
                    "parameters": {"app_name": "chrome"},
                }
            ],
            "user_reply": "Prepared launch plan.",
        }
        return LLMResponse(text=json.dumps(payload), provider="ollama", model="qwen2.5:3b")

    monkeypatch.setattr("app.core.providers.LLMRouter.generate", _fake_generate)

    res = client.post(
        "/api/v1/reasoning/analyze",
        json={"query": "Help me build a browser automation plan"},
        headers=limited_headers,
    ).json()
    exec_res = client.post(f"/api/v1/reasoning/plans/{res['plan_id']}/execute", headers=limited_headers).json()
    assert exec_res["status"] == "failed"
    assert exec_res["steps"][0]["status"] == "denied"

    # Global emergency stop blocks new reasoning until resumed
    stop_res = client.post("/api/v1/reasoning/emergency-stop", headers=limited_headers)
    assert stop_res.status_code == 200
    assert stop_res.json()["emergency_stopped"] is True

    blocked = client.post(
        "/api/v1/reasoning/analyze",
        json={"query": "Compare Python vs Rust"},
        headers=limited_headers,
    )
    assert blocked.status_code == 409

    resumed = client.post("/api/v1/reasoning/resume", headers=limited_headers)
    assert resumed.status_code == 200
    assert resumed.json()["emergency_stopped"] is False


def test_task_cancel_retry_and_user_isolation(client: TestClient, monkeypatch):
    user_a = _pair_device(client, "Phase2UserA")
    user_b = _pair_device(client, "Phase2UserB")

    async def _fake_generate(self, messages, preferred="auto"):
        payload = {
            "objective": "Verify plan cancel and retry",
            "category": "planning",
            "options": [],
            "recommended_option": "Plan A",
            "rationale": "Test plan lifecycle",
            "verified_facts": [],
            "assumptions": [],
            "uncertainties": [],
            "plan_steps": [
                {
                    "step_number": 1,
                    "title": "Save note",
                    "description": "Write to memory",
                    "depends_on": [],
                    "priority": "high",
                    "action_name": "memory.write",
                    "parameters": {"key": "p2_note", "content": "saved"},
                }
            ],
            "user_reply": "Plan created.",
        }
        return LLMResponse(text=json.dumps(payload), provider="gemini", model="gemini-2.5-flash")

    monkeypatch.setattr("app.core.providers.LLMRouter.generate", _fake_generate)

    res = client.post(
        "/api/v1/reasoning/analyze",
        json={"query": "Help me build a backup plan"},
        headers=user_a,
    ).json()
    plan_id = res["plan_id"]

    # User B cannot see or cancel User A's plan/decisions
    assert client.get("/api/v1/reasoning/plans", headers=user_b).json() == []
    assert client.post(f"/api/v1/reasoning/plans/{plan_id}/cancel", headers=user_b).status_code == 404

    # Cancel User A's plan
    cancelled = client.post(f"/api/v1/reasoning/plans/{plan_id}/cancel", headers=user_a)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "stopped"

    # Retry executes and completes
    retried = client.post(f"/api/v1/reasoning/plans/{plan_id}/retry", headers=user_a)
    assert retried.status_code == 200
    assert retried.json()["status"] == "completed"


def test_multiturn_context_chat_voice_and_ollama_fallback(client: TestClient, monkeypatch):
    headers = _pair_device(client, "ContextTester")
    seen_contexts: list[str] = []

    async def _fake_generate(self, messages, preferred="auto"):
        joined = "\n".join(m["content"] for m in messages)
        seen_contexts.append(joined)
        return LLMResponse(
            text="Continuing your AI Cybersecurity project: I recommend FastAPI + Suricata telemetry.",
            provider="ollama",
            model="qwen2.5:3b",
            is_fallback=True,
        )

    monkeypatch.setattr("app.core.providers.LLMRouter.generate", _fake_generate)

    # Turn 1 (Chat Mode)
    t1 = client.post(
        "/api/v1/commands",
        json={"text": "I want to build an AI project.", "session_id": "ctx-sess"},
        headers=headers,
    )
    assert t1.status_code == 200

    # Turn 2 (Follow-up)
    t2 = client.post(
        "/api/v1/commands",
        json={"text": "Debug cybersecurity architecture for it", "session_id": "ctx-sess"},
        headers=headers,
    )
    assert t2.status_code == 200
    assert t2.json()["provider"] == "ollama"
    assert "I want to build an AI project." in seen_contexts[-1]

    # Voice Mode streaming endpoint
    async def _fake_stream(self, messages, preferred="auto"):
        yield "FastAPI "
        yield "works great."

    monkeypatch.setattr("app.core.providers.LLMRouter.stream", _fake_stream)
    stream_resp = client.post(
        "/api/v1/commands/stream",
        json={"text": "Compare FastAPI vs Flask", "session_id": "ctx-sess"},
        headers=headers,
    )
    assert stream_resp.status_code == 200
    assert "FastAPI" in stream_resp.text
