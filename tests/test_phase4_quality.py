"""
Phase 4 — Qualité, conformité, déploiement et limites honnêtes.
"""
import pathlib
from types import SimpleNamespace

import yaml
from sqlalchemy import text

from app.db import init_db, engine

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_render_config_is_valid_and_frankfurt():
    cfg = yaml.safe_load((ROOT / "render.yaml").read_text(encoding="utf-8"))
    svc = cfg["services"][0]
    assert svc["runtime"] == "docker"
    assert svc["region"] == "frankfurt"
    keys = {v["key"] for v in svc["envVars"]}
    assert {"DATABASE_URL", "GROQ_API_KEY", "CORS_ORIGINS", "UPLOAD_DIR"} <= keys


def test_methodology_and_legal_docs_present_with_honest_limits():
    meth = (ROOT / "docs" / "METHODOLOGIE.md").read_text(encoding="utf-8")
    legal = (ROOT / "docs" / "AVIS_JURIDIQUE_ET_CONFORMITE.md").read_text(encoding="utf-8")
    assert "16 days" in meth
    assert "not certified" in meth.lower()
    assert "ASTA" in legal and "DRAE" in legal
    assert "carbon credit" in legal.lower()


def test_photo_columns_migrate_on_existing_sqlite_database():
    init_db()
    with engine.connect() as conn:
        cols = [r[1] for r in conn.execute(text("PRAGMA table_info(parcel_photos);"))]
    for column in ("photo_type", "caption", "latitude", "longitude"):
        assert column in cols


def test_economics_exposes_price_band_and_reference_date():
    from app.economics import get_crop_economic_data

    data = get_crop_economic_data(SimpleNamespace(name_fr="Vanille", scientific_name="Vanilla planifolia"), "MDG")
    assert data["price_low_eur_t"] < data["price_eur_t"] < data["price_high_eur_t"]
    assert data["price_reference_date"]


def test_restoration_biomass_labeled_as_non_certified_estimate():
    source = (ROOT / "app" / "restoration_service.py").read_text(encoding="utf-8")
    assert "not certified" in source.lower()
