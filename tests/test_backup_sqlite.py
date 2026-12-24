"""Mission 0.4.7 — non-destructive SQLite backup and SHA-256 manifest verification.

Covers the local backup tooling (``scripts/backup_sqlite.py``): a copied backup
must hash-match its manifest, the source database must be left byte-identical,
and a tampered backup must fail verification. Durable cloud storage (S3/Postgres)
remains out of scope here and stays BLOCKED in the Phase 0 acceptance matrix.
"""
from __future__ import annotations

import hashlib
import importlib.util
import sqlite3
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT_PATH = _REPO_ROOT / "scripts" / "backup_sqlite.py"

_spec = importlib.util.spec_from_file_location("backup_sqlite", _SCRIPT_PATH)
backup_sqlite = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(backup_sqlite)


def _make_sqlite(path: Path) -> None:
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE parcels (id INTEGER PRIMARY KEY, name TEXT)")
    conn.execute("INSERT INTO parcels (id, name) VALUES (1, 'evidence-parcel')")
    conn.commit()
    conn.close()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_backup_copies_db_and_manifest_hashes_match(tmp_path: Path) -> None:
    source = tmp_path / "terralux.db"
    out = tmp_path / "backups"
    _make_sqlite(source)
    source_sha_before = _sha256(source)

    report = backup_sqlite.backup(source, out)

    backup_file = Path(report["backup"])
    manifest_file = Path(report["manifest"])
    assert backup_file.exists()
    assert manifest_file.exists()
    assert _sha256(backup_file) == report["manifest_data"]["entries"][0]["sha256"]
    assert report["manifest_data"]["entries"][0]["source_sha256"] == source_sha_before
    # Source database must remain untouched by the backup operation.
    assert _sha256(source) == source_sha_before


def test_verify_accepts_good_manifest_and_rejects_tampering(tmp_path: Path) -> None:
    source = tmp_path / "terralux.db"
    out = tmp_path / "backups"
    _make_sqlite(source)
    report = backup_sqlite.backup(source, out)
    manifest_file = Path(report["manifest"])

    good = backup_sqlite.verify(manifest_file)
    assert all(item["ok"] for item in good)

    backup_file = Path(report["backup"])
    backup_file.write_bytes(backup_file.read_bytes() + b"--tampered--")
    results = backup_sqlite.verify(manifest_file)
    assert any(not item["ok"] for item in results)
