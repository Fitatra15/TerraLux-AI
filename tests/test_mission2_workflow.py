"""Mission 2 — Complete authenticated agronomic workflow across Mission 1 modules.

Drives register -> parcel -> agronomy, twin simulation/comparison, multi-agent answer,
environmental dossier, RAG answer and R&D manifest in one flow. A second user is used
to assert owner isolation on every resource touched by the first user.
External providers are monkeypatched to an honest offline state; no network-dependent
value may be asserted as REAL.
"""
from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _register(prefix: str):
    email = f"wf_{prefix}_{uuid.uuid4().hex[:8]}@example.com"
    pw = "StrongPassword123!"
    r = client.post("/api/auth/register", json={"email": email, "password": pw})
    assert r.status_code == 201, r.text
    r = client.post("/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _make_parcel(headers, country="MDG"):
    r = client.post(
        "/api/parcels",
        headers=headers,
        json={
            "name": f"Workflow {uuid.uuid4().hex[:6]}",
            "latitude": -12.34,
            "longitude": 49.28,
            "area_ha": 4.0,
            "country": country,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _isolate_external_providers(monkeypatch):
    from app import climate_service, market_service

    monkeypatch.setattr(
        climate_service,
        "fetch_nasa_power_daily",
        lambda lat, lon, days=365: {"data_status": "UNAVAILABLE", "daily": [], "error": "offline test"},
    )
    monkeypatch.setattr(
        market_service,
        "fetch_live_price",
        lambda product_key, country=None, getter=None: {
            "data_status": "UNAVAILABLE", "price": None, "currency": None,
            "provider": None, "error": "offline test",
        },
    )
    monkeypatch.setattr(
        market_service,
        "fetch_fx_rate",
        lambda base, target, **kwargs: {
            "base": base, "target": target, "data_status": "UNAVAILABLE",
            "rate": None, "provider": None, "error": "offline test",
        },
    )


def test_full_workflow_and_owner_isolation(monkeypatch):
    _isolate_external_providers(monkeypatch)
    headers_a = _register("A")
    headers_b = _register("B")
    parcel_id = _make_parcel(headers_a)

    # 1. Rules-v3 agronomy recommendation + rotation plan
    rec = client.get(f"/api/parcels/{parcel_id}/agronomy/v3", headers=headers_a)
    assert rec.status_code == 200, rec.text
    rec_body = rec.json()
    assert rec_body["engine_version"]
    assert isinstance(rec_body["candidates"], list) and rec_body["candidates"]

    rotation = client.get(f"/api/parcels/{parcel_id}/rotation", headers=headers_a)
    assert rotation.status_code == 200, rotation.text
    assert rotation.json()["seasons"]

    # 2. Digital twin baseline + drought scenario and side-by-side comparison
    base = client.post(
        f"/api/parcels/{parcel_id}/twin/scenarios",
        headers=headers_a,
        json={"scenario_type": "baseline", "name": "Workflow baseline"},
    )
    assert base.status_code == 200, base.text
    assert base.json()["conclusion_status"] == "SIMULATED"

    drought = client.post(
        f"/api/parcels/{parcel_id}/twin/scenarios",
        headers=headers_a,
        json={"scenario_type": "drought", "name": "Workflow drought"},
    )
    assert drought.status_code == 200, drought.text

    cmp_r = client.post(
        f"/api/parcels/{parcel_id}/twin/compare",
        headers=headers_a,
        json={"scenario_ids": [base.json()["id"], drought.json()["id"]]},
    )
    assert cmp_r.status_code == 200, cmp_r.text
    comparison = cmp_r.json()
    assert comparison["conclusion_status"] == "SIMULATED"
    assert len(comparison["rows"]) == 2

    # 3. Multi-agent orchestration across agronomy, climate and market intents
    agent = client.post(
        "/api/agents/orchestrate",
        headers=headers_a,
        json={
            "parcel_id": parcel_id,
            "query": "Which crop suits this parcel, what is the water situation, and what price outlook should I plan for?",
        },
    )
    assert agent.status_code == 200, agent.text
    agent_body = agent.json()
    assert agent_body["parcel_id"] == parcel_id
    assert len(agent_body["agents"]) >= 2
    assert agent_body["conclusion_status"] in {"REAL", "ESTIMATED", "SIMULATED", "UNAVAILABLE"}
    assert agent_body["trace_id"]

    # 4. Environmental dossier with separated REAL evidence and ESTIMATED biomass
    dossier = client.get(f"/api/parcels/{parcel_id}/environmental/dossier", headers=headers_a)
    assert dossier.status_code == 200, dossier.text
    dossier_body = dossier.json()
    assert dossier_body["land_cover"]["data_status"] in {"REAL", "UNAVAILABLE"}
    assert dossier_body["biomass"]["data_status"] == "ESTIMATED"
    joined = str(dossier_body).lower()
    assert "certified carbon credit" not in joined

    # 5. Grounded RAG answer (offline curated corpus)
    rag = client.post(
        "/api/rag/ask",
        headers=headers_a,
        json={"question": "What crop rotation principles reduce soil erosion on sloped land?"},
    )
    assert rag.status_code == 200, rag.text
    rag_body = rag.json()
    assert rag_body["answer"]
    assert isinstance(rag_body["sources"], list)

    # 6. R&D dataset governance manifest
    manifest = client.get("/api/rd/datasets/manifest", headers=headers_a)
    assert manifest.status_code == 200, manifest.text
    assert manifest.json()["summary"]["registered"] >= 1

    # Owner isolation: B cannot read A's resources
    assert client.get(f"/api/parcels/{parcel_id}/environmental/dossier", headers=headers_b).status_code == 403
    assert client.get(f"/api/parcels/{parcel_id}/agronomy/v3", headers=headers_b).status_code == 403
    assert client.get(f"/api/parcels/{parcel_id}/twin/scenarios", headers=headers_b).status_code == 403
    assert client.get(f"/api/twin/scenarios/{base.json()['id']}", headers=headers_b).status_code == 403

    # B receives its own empty, isolated scenario list rather than A's data
    b_parcel = _make_parcel(headers_b)
    b_list = client.get(f"/api/parcels/{b_parcel}/twin/scenarios", headers=headers_b)
    assert b_list.status_code == 200
    assert b_list.json()["scenarios"] == []
