"""Mission 1.6 — Multi-agent orchestrator tests.

Covers:
- multi-specialist dispatch for a compound agronomic question;
- ACL denial degradation with an honest UNAVAILABLE label;
- owner scoping (foreign parcel never leaks; traces isolated per user);
- unavailable vision specialist refusal (no ONNX weights -> no diagnosis invented);
- RAG fallback on general questions;
- persisted trace shape with agent/intent/status/tools/latency and provenance.
"""
from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.agents.base import BaseAgent, AgentResult, AgentContext, AgentACLError
from app.main import app

client = TestClient(app)


def _register(prefix: str):
    email = f"ag_{prefix}_{uuid.uuid4().hex[:8]}@example.com"
    pw = "StrongPassword123!"
    r = client.post("/api/auth/register", json={"email": email, "password": pw})
    assert r.status_code == 201, r.text
    r = client.post("/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200
    return r.json()["user_id"], {"Authorization": f"Bearer {r.json()['access_token']}"}


def _make_parcel(headers):
    r = client.post(
        "/api/parcels",
        headers=headers,
        json={"name": f"Parcel {uuid.uuid4().hex[:6]}", "latitude": -18.879, "longitude": 47.508,
              "area_ha": 5.0, "country": "MG"},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


VALID_STATUSES = {"REAL", "ESTIMATED", "SIMULATED", "UNAVAILABLE"}


def _isolate_external_calls(monkeypatch):
    """Sandbox has no network; keep agents honest without real remote attempts."""
    from app import climate_service, market_service

    monkeypatch.setattr(
        climate_service, "fetch_nasa_power_daily",
        lambda lat, lon, days=365: {"data_status": "UNAVAILABLE", "daily": [], "error": "offline test"},
    )
    monkeypatch.setattr(
        market_service, "fetch_live_price",
        lambda product_key, country=None, getter=None: {
            "data_status": "UNAVAILABLE", "price": None, "currency": None,
            "provider": None, "error": "offline test",
        },
    )
    monkeypatch.setattr(
        market_service, "fetch_fx_rate",
        lambda base, target, **kwargs: {
            "base": base, "target": target, "data_status": "UNAVAILABLE",
            "rate": None, "provider": None, "error": "offline test",
        },
    )


def test_compound_query_dispatches_multiple_specialists(monkeypatch):
    _isolate_external_calls(monkeypatch)
    _, headers = _register("multi")
    parcel_id = _make_parcel(headers)
    r = client.post(
        "/api/agents/orchestrate",
        headers=headers,
        json={"query": "Which crop suits this parcel, what does the water balance show, "
                       "and what price outlook should I expect?", "parcel_id": parcel_id},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["agents"]) >= 2
    names = {a["agent"] for a in body["agents"]}
    assert {"agronomy_agent", "climate_agent", "market_agent"} & names
    assert body["conclusion_status"] in VALID_STATUSES
    assert body["parcel_id"] == parcel_id
    assert body["trace_id"]
    # Trace shape contract
    for step in body["trace"]:
        assert {"agent", "intent", "status", "tools_used", "latency_ms", "summary"} <= set(step)
        assert step["status"] in VALID_STATUSES
        assert isinstance(step["tools_used"], list)


def test_acl_denial_degrades_to_unavailable():
    class LockedAgent(BaseAgent):
        name = "locked_agent"
        intents = ["locked"]
        allowed_tools = set()

        def run(self, context: AgentContext) -> AgentResult:
            self.check_tool("secret_tool")
            return AgentResult(agent=self.name, intent="locked", status="REAL", summary="no-op")

    agent = LockedAgent()
    ctx = AgentContext(query="q", user_id="u")
    result = agent.timed_run(ctx)
    assert result.status == "UNAVAILABLE"
    assert "ACL" in (result.error or "") or "denied" in (result.summary or "")
    # Direct ACL contract
    try:
        agent.check_tool("secret_tool")
        raised = False
    except AgentACLError:
        raised = True
    assert raised


def test_foreign_parcel_is_not_resolved_and_no_trace_leak():
    _, headers_a = _register("ownerA")
    _, headers_b = _register("ownerB")
    foreign_parcel = _make_parcel(headers_b)

    r = client.post(
        "/api/agents/orchestrate",
        headers=headers_a,
        json={"query": "Which crop suits this parcel?", "parcel_id": foreign_parcel},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["parcel_id"] is None  # foreign -> no parcel context, no fallback data

    trace_id = body["trace_id"]
    mine = client.get("/api/agents/traces", headers=headers_a).json()["traces"]
    theirs = client.get("/api/agents/traces", headers=headers_b).json()["traces"]
    assert any(t["id"] == trace_id for t in mine)
    assert not any(t["id"] == trace_id for t in theirs)


def test_unavailable_vision_specialist_refuses_diagnosis():
    _, headers = _register("vision")
    r = client.post(
        "/api/agents/orchestrate",
        headers=headers,
        json={"query": "Give me a leaf disease diagnosis from my photo."},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    vision = next(a for a in body["agents"] if a["agent"] == "vision_agent")
    assert vision["status"] == "UNAVAILABLE"
    assert body["refused"] is True
    assert body["conclusion_status"] == "UNAVAILABLE"
    assert "not deployed" in vision["summary"] or "refused" in body["answer"].lower()


def test_general_question_falls_back_to_rag_agent():
    _, headers = _register("ragfallback")
    r = client.post(
        "/api/agents/orchestrate",
        headers=headers,
        json={"query": "What does the term food sovereignty mean in rural extension work?"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert any(a["agent"] == "rag_agent" for a in body["agents"])
    assert body["conclusion_status"] in VALID_STATUSES


def test_traces_endpoint_lists_persisted_audit_steps():
    _, headers = _register("trace")
    r = client.post(
        "/api/agents/orchestrate",
        headers=headers,
        json={"query": "What crop rotation would work here?"},
    )
    assert r.status_code == 200, r.text
    trace_id = r.json()["trace_id"]
    listed = client.get("/api/agents/traces", headers=headers).json()["traces"]
    entry = next(t for t in listed if t["id"] == trace_id)
    assert entry["conclusion_status"] in VALID_STATUSES
    assert isinstance(entry["steps"], list) and entry["steps"]
    assert entry["query"]
