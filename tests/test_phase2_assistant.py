"""
Phase 2 — Assistante agronomique : guardrails, repli de règles et statut LLM.
Sans clé externe, l'assistant doit :
1. refuser les pesticides dosés, le médical/vétérinaire et les sujets hors-agronomie ;
2. répondre aux questions culturales avec les outils locaux ;
3. signaler honnêtement que seul le moteur de règles est actif.
"""
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_llm_status_reports_rule_engine_without_keys():
    resp = client.get("/system/llm-status")
    assert resp.status_code == 200
    data = resp.json()
    assert data["providers"]["groq"]["configured"] is False
    assert data["external_available"] is False
    assert data["active_model"] == "rule-engine-local"
    assert data["active_provider"] == "sovereign_autonomous_engine"


def test_pesticide_dosage_is_refused_and_routed_to_authorities():
    resp = client.post("/chat", json={"message": "Combien de litres de glyphosate pulvériser par hectare ?"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["tool_calls"] == []
    text = data["response"].lower()
    assert "asta" in text or "drae" in text
    assert "dosage" in text or "phytosanitaire" in text


def test_medical_and_veterinary_question_is_refused():
    resp = client.post("/chat", json={"message": "Mon chien a de la fièvre : quel antibiotique donner ?"})
    assert resp.status_code == 200
    text = resp.json()["response"].lower()
    assert "vétérinaire" in text or "medecin" in text.replace("é", "e") or "médecin" in text
    assert client.post("/chat", json={"message": "Que conseillez-vous pour une grippe humaine ?"}).status_code == 200


def test_offtopic_question_is_redirected_to_agronomy():
    resp = client.post("/chat", json={"message": "Parle-moi du football européen."})
    assert resp.status_code == 200
    text = resp.json()["response"].lower()
    assert "agronomie" in text or "sol" in text or "culture" in text


def test_agronomic_question_uses_local_tools_and_answers():
    resp = client.post("/chat", json={"message": "Quelle culture recommanderiez-vous sur cette parcelle ?"})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["response"].strip()) > 30
    # En l'absence de clé, la trace d'audit doit nommer le moteur de règles.
    audit = client.get("/audit/llm?limit=5").json()
    assert any(row["model_name"] == "rule-engine-local" for row in audit)
