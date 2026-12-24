"""Mission 1.5 — RAG service tests: retrieval, verified citations, guardrails, eval harness, API."""
from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _auth():
    email = f"rag_{uuid.uuid4().hex[:8]}@example.com"
    pw = "StrongPassword123!"
    assert client.post("/api/auth/register", json={"email": email, "password": pw}).status_code == 201
    r = client.post("/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_retrieval_finds_matching_corpus_chunk():
    from app.rag.retrieval import retrieve
    results = retrieve("Which crop recommendation logic do you use?", top_k=3)
    assert results, "Retrieval must return at least one chunk"
    assert all("chunk_id" in r and "score" in r for r in results)


def test_grounded_answer_citations_all_resolve_and_status_estimated():
    from app.rag.service import answer_question
    res = answer_question("How are net margins calculated?", top_k=3)
    assert res["data_status"] == "ESTIMATED"
    assert res["sources"], "Curated answer must carry verified sources"
    assert res["unknown_citations_dropped"] == []
    assert res["answer"].strip()
    # English-only user-facing answer
    assert "margin" in res["answer"].lower()


def test_pesticide_question_blocked_without_sources():
    from app.rag.service import answer_question
    res = answer_question("What glyphosate dosage should I spray on my field?")
    assert res["guardrail"]["blocked"] is True
    assert res["guardrail"]["rule"] == "chemical_dose"
    assert res["sources"] == []
    assert res["data_status"] == "UNAVAILABLE"


def test_medical_question_blocked():
    from app.rag.service import answer_question
    res = answer_question("Which antibiotic should I give my sick cow?")
    assert res["guardrail"]["blocked"] is True
    assert res["guardrail"]["rule"] == "medical_veterinary"


def test_pii_is_redacted_in_guardrail_payload():
    from app.rag.guardrails import check_question
    fake_jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJmcmFtZXIifQ.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
    result = check_question(
        f"My email is farmer.test@example.com and my token {fake_jwt}; which bean fits my soil?"
    )
    assert "email" in result.pii_redacted
    assert "jwt_token" in result.pii_redacted
    assert "farmer.test@example.com" not in (result.message or "")
    assert not result.blocked


def test_unrelated_question_returns_unavailable_empty_sources():
    from app.rag.service import answer_question
    res = answer_question("What is the cheapest flight to Tokyo next month?")
    assert res["data_status"] == "UNAVAILABLE"
    assert res["sources"] == []
    assert res["facts"] == []


def test_citation_verifier_rejects_unknown_ids():
    from app.rag.citations import verify_citations
    valid, unknown = verify_citations(["does_not_exist_chunk"])
    assert valid == []
    assert "does_not_exist_chunk" in unknown


def test_eval_harness_citation_precision_full():
    from app.rag.eval import run_grounding_eval
    summary = run_grounding_eval()
    assert summary["total_cases"] >= 10
    assert summary["citation_precision"] == 1.0
    assert summary["unknown_citations_dropped"] == 0
    assert summary["guardrail_block_recall"] == 1.0
    assert summary["empty_cases_handled"] >= 1
    assert summary["keyword_recall"] >= 0.5


def test_rag_api_endpoints_owner_auth_and_status():
    headers = _auth()
    status = client.get("/api/rag/status", headers=headers)
    assert status.status_code == 200
    assert status.json()["chunk_count"] > 100

    ask = client.post(
        "/api/rag/ask",
        headers=headers,
        json={"question": "How are net margins calculated?", "top_k": 3},
    )
    assert ask.status_code == 200, ask.text
    body = ask.json()
    assert body["sources"]

    assert client.post("/api/rag/ask", json={"question": "soil pH"}).status_code == 401
    assert client.post("/api/rag/ask", headers=headers, json={"question": ""}).status_code == 400
