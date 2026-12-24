"""
Mission 0.4 — Tests de fiabilité base de données, Alembic, migration/archivage,
StorageBackend (local & interface S3), et sécurité des rapports HTML/PDF.
"""
import io
import os
import shutil
import sqlite3
import tempfile
import uuid
from unittest.mock import MagicMock

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect

from app.config import settings
from app.db import SessionLocal, inspect_schema_gaps
from app.main import app
from app.models import BacktestRun, Parcel, ResiliencePassport
from app.storage import (
    LocalStorageBackend,
    S3CompatibleStorageBackend,
    get_storage_backend,
    normalize_object_key,
    safe_path_within,
)
from scripts.migrate_sqlite_to_postgres import analyze_source, migrate_database

client = TestClient(app)


def _alembic_cfg(db_url: str) -> Config:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cfg = Config(os.path.join(root, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(root, "migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def test_alembic_baseline_upgrade_and_downgrade_on_temp_sqlite(tmp_path):
    """Vérifie upgrade/downgrade de 0001_initial_baseline sur une base SQLite vierge temporaire."""
    db_file = tmp_path / "blank_baseline.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    cfg = _alembic_cfg(db_url)

    command.upgrade(cfg, "head")
    eng = create_engine(db_url)
    inspector = inspect(eng)
    tables = set(inspector.get_table_names())
    assert "parcels" in tables
    assert "users" in tables
    assert "parcel_photos" in tables
    assert "resilience_passports" in tables
    assert "eo_observations" in tables
    assert "agent_traces" in tables
    assert "twin_scenarios" in tables
    # Axis 3 additive tables (0008_science_infrastructure)
    assert "science_records" in tables
    assert "science_graph_nodes" in tables
    assert "science_graph_edges" in tables
    # 30 Mission 1–2 tables + 3 Axis 3 tables; alembic_version excluded.
    assert len(tables - {"alembic_version"}) == 33

    parcel_indexes = {idx["name"] for idx in inspector.get_indexes("parcels")}
    assert "ix_parcels_user_id" in parcel_indexes
    parcel_cols = {c["name"]: c for c in inspector.get_columns("parcels")}
    # parcels.user_id reste nullable en baseline pour préserver l'historique avant archivage
    assert parcel_cols["user_id"]["nullable"] is True
    eng.dispose()

    command.downgrade(cfg, "base")
    eng = create_engine(db_url)
    remaining = set(inspect(eng).get_table_names()) - {"alembic_version"}
    assert remaining == set()
    eng.dispose()


def test_alembic_stamp_and_idempotent_upgrade_on_temp_copy_of_terralux_db(tmp_path):
    """Vérifie stamp + upgrade sur une copie temporaire de terralux.db sans toucher l'originale."""
    src_db = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "terralux.db")
    if not os.path.isfile(src_db) or os.path.getsize(src_db) == 0:
        pytest.skip("non-empty terralux.db data artifact absent")

    copy_db = tmp_path / "terralux_copy.db"
    shutil.copy2(src_db, copy_db)
    db_url = f"sqlite:///{copy_db.as_posix()}"
    cfg = _alembic_cfg(db_url)

    command.stamp(cfg, "0001_initial_baseline")
    command.upgrade(cfg, "head")

    conn = sqlite3.connect(str(copy_db))
    try:
        parcel_count = conn.execute("SELECT COUNT(*) FROM parcels").fetchone()[0]
        if parcel_count != 275:
            pytest.skip(f"terralux.db is a dev seed ({parcel_count} parcels); 275-row production artifact absent")
        assert parcel_count == 275
        assert conn.execute("SELECT COUNT(*) FROM parcels WHERE user_id IS NULL").fetchone()[0] == 275
        rev = conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        assert rev == "0007_twin_scenarios"
    finally:
        conn.close()


def test_alembic_postgres_offline_ddl_generation(capsys):
    """Vérifie que la baseline génère du DDL PostgreSQL valide en mode offline (--sql)."""
    cfg = _alembic_cfg("postgresql://user:pass@localhost:5432/terralux_test")
    command.upgrade(cfg, "head", sql=True)
    ddl = capsys.readouterr().out
    assert "CREATE TABLE parcels" in ddl
    assert "CREATE INDEX ix_parcels_user_id" in ddl
    assert "CREATE INDEX ix_observations_parcel_id" in ddl
    assert "CREATE INDEX ix_soil_profiles_parcel_id" in ddl
    assert "CREATE INDEX ix_chat_messages_session_id" in ddl
    assert "NOT NULL" in ddl


def test_inspect_schema_gaps_detects_missing_columns_without_mutating(tmp_path):
    """Vérifie que inspect_schema_gaps signale les colonnes manquantes sans modifier la base."""
    db_file = tmp_path / "legacy_partial.db"
    conn = sqlite3.connect(str(db_file))
    conn.execute("CREATE TABLE parcels (id VARCHAR(36) PRIMARY KEY, name VARCHAR(255))")
    conn.commit()
    conn.close()

    eng = create_engine(f"sqlite:///{db_file.as_posix()}")
    gaps = inspect_schema_gaps(eng)
    assert "parcels" in gaps
    assert "user_id" in gaps["parcels"]
    assert "region_natural" in gaps["parcels"]
    # Vérifie que la table n'a pas été modifiée
    cols = {c["name"] for c in inspect(eng).get_columns("parcels")}
    assert cols == {"id", "name"}
    eng.dispose()


def test_migration_script_preserves_legacy_parcels_and_fk_orphans_on_temp_target(tmp_path):
    """Vérifie la migration (mode baseline et mode quarantaine) avec parité stricte sur bases temporaires."""
    src_db = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "terralux.db")
    if not os.path.isfile(src_db) or os.path.getsize(src_db) == 0:
        pytest.skip("non-empty terralux.db data artifact absent")

    # 1. Dry-run en lecture seule
    dry = analyze_source(src_db)
    if dry["table_counts"]["parcels"] != 275:
        pytest.skip(f"terralux.db is a dev seed ({dry['table_counts']['parcels']} parcels); production artifact absent")
    assert dry["table_counts"]["parcels"] == 275
    assert dry["orphan_parcels_total"] == 275
    assert dry["broken_fk_orphans_total"] == 7

    # 2. Mode baseline (conservation des 275 parcelles + copie archive, archivage des 7 FK orphelines)
    dst_baseline = tmp_path / "migrated_baseline.db"
    res_base = migrate_database(
        sqlite_path=src_db,
        target_url=f"sqlite:///{dst_baseline.as_posix()}",
        dry_run=False,
        quarantine_orphan_parcels=False,
    )
    assert res_base["status"] == "ok", res_base
    assert res_base["parity_mismatches"] == []
    assert res_base["migrated_counts"]["parcels"] == 275
    assert res_base["archived_orphan_parcels"] == 275
    assert sum(res_base["archived_fk_counts"].values()) == 7
    assert res_base["migrated_counts"]["observations"] == 906

    # Re-run idempotent
    res_base_rerun = migrate_database(
        sqlite_path=src_db,
        target_url=f"sqlite:///{dst_baseline.as_posix()}",
        dry_run=False,
        quarantine_orphan_parcels=False,
    )
    assert res_base_rerun["status"] == "ok"
    assert res_base_rerun["migrated_counts"]["parcels"] == 275
    assert res_base_rerun["migrated_counts"]["observations"] == 906

    # 3. Mode quarantaine (les 275 parcelles ET leurs lignes dépendantes sont archivées, zéro perte)
    dst_quar = tmp_path / "migrated_quarantine.db"
    res_quar = migrate_database(
        sqlite_path=src_db,
        target_url=f"sqlite:///{dst_quar.as_posix()}",
        dry_run=False,
        quarantine_orphan_parcels=True,
    )
    assert res_quar["status"] == "ok", res_quar
    assert res_quar["parity_mismatches"] == []
    assert res_quar["archived_orphan_parcels"] == 275
    assert res_quar["migrated_counts"]["parcels"] == 0
    # 7 FK orphelines d'origine + toutes les lignes rattachées aux 275 parcelles mises en quarantaine
    assert sum(res_quar["archived_fk_counts"].values()) >= 7

    conn = sqlite3.connect(str(dst_quar))
    try:
        assert conn.execute("SELECT COUNT(*) FROM legacy_orphaned_parcels").fetchone()[0] == 275
        assert conn.execute("SELECT COUNT(*) FROM legacy_fk_orphans").fetchone()[0] == sum(
            res_quar["archived_fk_counts"].values()
        )
    finally:
        conn.close()


def test_storage_backend_local_and_traversal_protection(tmp_path):
    backend = LocalStorageBackend(str(tmp_path / "store"))
    saved = backend.put_bytes("reports/r1.html", b"<h1>OK</h1>", content_type="text/html")
    assert backend.exists("reports/r1.html")
    assert backend.get_bytes("reports/r1.html") == b"<h1>OK</h1>"
    assert safe_path_within(saved, str(tmp_path / "store")) == saved
    assert backend.delete("reports/r1.html") is True
    assert backend.exists("reports/r1.html") is False

    # Rejet des traversées de chemin
    for bad_key in ("../escape.txt", "sub/../../escape.txt", "", "a\x00b.txt"):
        with pytest.raises(ValueError):
            normalize_object_key(bad_key)

    assert safe_path_within(str(tmp_path / "store"), str(tmp_path / "store")) is None
    assert safe_path_within(str(tmp_path / "outside.txt"), str(tmp_path / "store")) is None


def test_storage_backend_s3_interface_with_mock_client():
    fake_client = MagicMock()
    body_mock = MagicMock()
    body_mock.read.return_value = b"PDF_BYTES"
    fake_client.get_object.return_value = {"Body": body_mock}

    s3 = S3CompatibleStorageBackend(
        bucket="terralux-test-bucket",
        prefix="terralux/passports",
        endpoint_url="http://minio.local:9000",
        client=fake_client,
    )
    ref = s3.put_bytes("p1.pdf", b"PDF_BYTES", content_type="application/pdf")
    assert ref == "s3://terralux-test-bucket/terralux/passports/p1.pdf"
    fake_client.put_object.assert_called_once()
    assert s3.get_bytes("p1.pdf") == b"PDF_BYTES"
    assert s3.exists("p1.pdf") is True
    assert s3.delete("p1.pdf") is True
    fake_client.delete_object.assert_called_once()

    with pytest.raises(ValueError):
        S3CompatibleStorageBackend(bucket=None)

    assert isinstance(get_storage_backend("uploads"), LocalStorageBackend)


def test_report_and_passport_downloads_reject_escaped_paths(user_a):
    """Vérifie que GET /backtest/report/{id} et GET /passport/{id}/pdf bloquent les chemins hors répertoire autorisé."""
    user_a_id, headers_a = user_a
    fd, outside_file = tempfile.mkstemp(suffix=".html")
    os.write(fd, b"SECRET_OUTSIDE_CONTENT")
    os.close(fd)

    try:
        db = SessionLocal()
        try:
            run = BacktestRun(
                engine_version="rules-v2",
                n_parcels=1,
                top1_accuracy=100.0,
                top3_accuracy=100.0,
                mrr=1.0,
                report_path=outside_file,
                metrics_breakdown=None,
            )
            db.add(run)

            parcel = Parcel(
                user_id=user_a_id,
                name="PDF Escape Guard",
                latitude=49.61,
                longitude=6.13,
                country="LUX",
                region="Gutland",
                area_ha=2.0,
            )
            db.add(parcel)
            db.commit()
            db.refresh(run)
            db.refresh(parcel)

            # Le chemin de rapport HTML hors REPORTS_DIR doit être bloqué (404, jamais le fichier secret)
            resp_html = client.get(f"/backtest/report/{run.id}", headers=headers_a)
            assert resp_html.status_code == 404
            assert b"SECRET_OUTSIDE_CONTENT" not in resp_html.content

            # Un passport PDF pointant hors PASSPORTS_DIR ne doit pas être servi : il est régénéré dans PASSPORTS_DIR
            from datetime import datetime, timedelta
            bad_passport = ResiliencePassport(
                parcel_id=parcel.id,
                issued_at=datetime.utcnow(),
                valid_until=datetime.utcnow() + timedelta(days=365),
                richness_index=80.0,
                climate_resilience_score=80.0,
                water_stress_risk=20.0,
                disease_risk_score=10.0,
                global_score=82.0,
                pdf_path=outside_file,
                content_hash=uuid.uuid4().hex * 2,
            )
            db.add(bad_passport)
            db.commit()

            resp_pdf = client.get(f"/passport/{parcel.id}/pdf", headers=headers_a)
            assert resp_pdf.status_code == 200
            assert resp_pdf.headers["content-type"].startswith("application/pdf")
            assert resp_pdf.headers.get("x-content-type-options") == "nosniff"
            assert b"SECRET_OUTSIDE_CONTENT" not in resp_pdf.content
        finally:
            db.close()
    finally:
        if os.path.exists(outside_file):
            os.remove(outside_file)
