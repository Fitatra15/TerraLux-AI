"""
Phase 5 polish : contexte parcelle verrouillé dans l'assistant et libellés honnêtes.
"""
import pathlib
import re

from fastapi.testclient import TestClient

from app.main import app
from app.db import SessionLocal
from app.models import Parcel

ROOT = pathlib.Path(__file__).resolve().parents[1]
client = TestClient(app)


def _mdg_parcel():
    db = SessionLocal()
    try:
        return db.query(Parcel).filter(Parcel.country == "MDG").order_by(Parcel.name).first()
    finally:
        db.close()


def test_assistant_keeps_explicit_parcel_even_when_message_names_another_region():
    from app.chat_agent import run_chat_agent

    parcel = _mdg_parcel()
    assert parcel is not None
    db = SessionLocal()
    try:
        result = run_chat_agent(
            "Quelle culture planter près de Clervaux ou au Luxembourg ?",
            parcel_id=parcel.id,
            db=db,
        )
        tool_targets = {
            tuple(tc.items()) for tc in result.get("tool_calls", []) if isinstance(tc, dict)
        }
        # Aucune recherche textuelle ne doit remplacer la parcelle active de l'interface.
        assert not any("search_parcel_by_name" in tc.get("tool", "") for tc in result.get("tool_calls", []))
        assert parcel.name in result["response"]
        assert "Exploitation Luxembourg" not in result["response"]
    finally:
        db.close()


def test_unknown_explicit_parcel_is_rejected_instead_of_defaulting():
    from app.chat_agent import run_chat_agent

    db = SessionLocal()
    try:
        result = run_chat_agent(
            "Quelle culture recommander ici ?",
            parcel_id="00000000-0000-0000-0000-000000000000",
            db=db,
        )
        assert result["tool_calls"] == []
        assert "introuvable" in result["response"]
    finally:
        db.close()


def test_honest_labels_are_used_across_ui_sources():
    forbidden = [
        "Grade AAA Strong",
        "Grade AA Eligible",
        "certified Resilience Passports",
        "Certified Resilience Passport",
        "Download Official Certified PDF",
        "SHA-256 Merkle Certified",
    ]
    scanned = []
    for rel in [
        "frontend/src/pages/ParcelPortfolio.jsx",
        "frontend/src/pages/ResiliencePassportScreen.jsx",
        "frontend/src/pages/SettingsPage.jsx",
        "frontend/src/locales/en.json",
        "frontend/src/locales/fr.json",
        "frontend/src/locales/mg.json",
    ]:
        scanned.append((rel, (ROOT / rel).read_text(encoding="utf-8")))
    for rel, text in scanned:
        for phrase in forbidden:
            assert phrase not in text, f"{rel} still contains: {phrase}"


def test_passport_pdf_source_labels_score_as_internal_not_bankable():
    text = (ROOT / "app" / "passport_generator.py").read_text(encoding="utf-8")
    assert "aucune certification bancaire" in text
    assert "pas une certification externe" in text or "certification externe" in text
    assert "taux bonifié" not in text
