"""Controlled SQLite -> PostgreSQL/PostGIS migration & legacy archival script (Mission 0.4).

Safety guarantees:
- Defaults to ``--dry-run`` (read-only analysis, zero writes to source or target).
- Never deletes or modifies the source SQLite database (opened in read-only URI mode).
- Never arbitrarily assigns orphaned parcels (user_id IS NULL) to a real user.
- Archives the 7 known FK orphan rows (and any other FK orphans) into JSON quarantine
  tables (``legacy_fk_orphans``) instead of dropping them or failing the import.
- Optionally quarantines orphaned parcels (user_id IS NULL) into ``legacy_orphaned_parcels``
  OR keeps them with user_id=NULL at baseline depending on ``--quarantine-orphan-parcels``.
- Verifies strict row-count parity between source and target (active + archived).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Set, Tuple

from sqlalchemy import (
    Boolean, Column, Date, DateTime, Integer, JSON, MetaData, String, Table, Text,
    create_engine, func, inspect, select
)
from sqlalchemy.engine import Engine

# Ensure project root is importable when invoked as `python scripts/migrate_sqlite_to_postgres.py`
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app.db import Base  # noqa: E402
import app.models  # noqa: F401, E402

# Ordered parent -> child insertion sequence respecting all FK constraints
TABLE_ORDER: List[str] = [
    "users",
    "plants",
    "diseases",
    "reforestation_zones",
    "backtest_runs",
    "llm_audit",
    "rupture_zones",
    "federated_rounds",
    "regions",
    "cantons",
    "communes",
    "localities",
    "parcels",
    "plant_countries",
    "ground_truth",
    "parcel_photos",
    "observations",
    "events",
    "soil_profiles",
    "crop_history",
    "recommendations",
    "disease_risks",
    "alerts",
    "resilience_passports",
    "chat_sessions",
    "chat_messages",
    "chat_feedback",
]

# Foreign key checks used to detect and quarantine orphaned rows without deletion
FK_CHECKS: Dict[str, List[Tuple[str, str, str]]] = {
    "parcels": [("user_id", "users", "id")],
    "plant_countries": [("plant_id", "plants", "id")],
    "ground_truth": [("plant_id", "plants", "id")],
    "parcel_photos": [("parcel_id", "parcels", "id")],
    "observations": [("parcel_id", "parcels", "id")],
    "events": [("parcel_id", "parcels", "id")],
    "soil_profiles": [("parcel_id", "parcels", "id")],
    "crop_history": [("parcel_id", "parcels", "id"), ("plant_id", "plants", "id")],
    "recommendations": [("parcel_id", "parcels", "id"), ("plant_id", "plants", "id")],
    "disease_risks": [("parcel_id", "parcels", "id"), ("disease_id", "diseases", "id")],
    "alerts": [("parcel_id", "parcels", "id")],
    "resilience_passports": [("parcel_id", "parcels", "id")],
    "chat_sessions": [("parcel_id", "parcels", "id")],
    "chat_messages": [("session_id", "chat_sessions", "id")],
    "chat_feedback": [("message_id", "chat_messages", "id")],
    "cantons": [("region_id", "regions", "id")],
    "communes": [("canton_id", "cantons", "id")],
    "localities": [("commune_id", "communes", "id")],
}

KNOWN_SEED_PREFIXES = (
    "Exploitation Luxembourg-ville",
    "Exploitation Esch-sur-Alzette",
    "Domaine Antsiranana",
    "Domaine Nosy Be",
    "Domaine Ambanja",
    "Domaine Ambilobe",
)


def _json_safe(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8", errors="replace")
    return value


def _serialize_row(row: Dict[str, Any]) -> Dict[str, Any]:
    return {k: _json_safe(v) for k, v in row.items()}


def _coerce_value_for_column(col: Column, value: Any) -> Any:
    """Converts raw SQLite scalar representations (ISO strings, JSON text, 0/1 bools)
    into native Python types expected by SQLAlchemy across SQLite and PostgreSQL.
    """
    if value is None:
        return None
    col_type = col.type
    if isinstance(col_type, DateTime) and isinstance(value, str):
        raw = value.strip()
        if raw.endswith("Z"):
            raw = raw[:-1]
        return datetime.fromisoformat(raw)
    if isinstance(col_type, Date) and not isinstance(col_type, DateTime) and isinstance(value, str):
        return date.fromisoformat(value.strip()[:10])
    if isinstance(col_type, Boolean) and isinstance(value, (int, str)):
        if isinstance(value, int):
            return bool(value)
        return value.strip().lower() in {"1", "true", "t", "yes"}
    if isinstance(col_type, JSON) and isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


def _coerce_row_for_table(row: Dict[str, Any], table_obj: Table) -> Dict[str, Any]:
    coerced: Dict[str, Any] = {}
    for col in table_obj.columns:
        if col.name in row:
            coerced[col.name] = _coerce_value_for_column(col, row[col.name])
    return coerced


def _open_sqlite_readonly(sqlite_path: str) -> Engine:
    abs_path = os.path.abspath(sqlite_path).replace("\\", "/")
    if not os.path.isfile(sqlite_path):
        raise FileNotFoundError(f"Source SQLite database not found: {sqlite_path}")
    return create_engine(f"sqlite:///file:{abs_path}?mode=ro&uri=true")


def _ensure_archive_tables(target_engine: Engine) -> Tuple[Table, Table]:
    archive_meta = MetaData()
    legacy_parcels = Table(
        "legacy_orphaned_parcels",
        archive_meta,
        Column("id", String(36), primary_key=True),
        Column("classification", String(50), nullable=False),
        Column("reason", String(255), nullable=False),
        Column("payload", JSON, nullable=False),
        Column("archived_at", DateTime, nullable=False),
    )
    legacy_fk_orphans = Table(
        "legacy_fk_orphans",
        archive_meta,
        Column("id", String(128), primary_key=True),
        Column("source_table", String(100), nullable=False),
        Column("source_pk", String(64), nullable=False),
        Column("broken_fk", String(150), nullable=False),
        Column("payload", JSON, nullable=False),
        Column("archived_at", DateTime, nullable=False),
    )
    archive_meta.create_all(bind=target_engine, checkfirst=True)
    return legacy_parcels, legacy_fk_orphans


def _classify_parcel(row: Dict[str, Any]) -> str:
    name = (row.get("name") or "").strip()
    if name.startswith(KNOWN_SEED_PREFIXES):
        return "demo_seed"
    if "test" in name.lower() or "backtest" in name.lower() or name in {
        "Ma Parcelle",
        "Parcelle Incompatible",
        "Parcelle Kirchberg",
        "Parcelle Diego Suarez",
    }:
        return "legacy_test_or_demo"
    return "unassigned_legacy"


def analyze_source(sqlite_path: str) -> Dict[str, Any]:
    """Read-only inventory of source SQLite DB including orphan parcels and broken FKs."""
    src_engine = _open_sqlite_readonly(sqlite_path)
    inspector = inspect(src_engine)
    existing_tables = set(inspector.get_table_names())

    id_sets: Dict[str, Set[str]] = {}
    table_counts: Dict[str, int] = {}
    fk_orphans: List[Dict[str, Any]] = []
    orphan_parcels_summary: Dict[str, int] = {"demo_seed": 0, "legacy_test_or_demo": 0, "unassigned_legacy": 0}

    with src_engine.connect() as conn:
        for table_name in TABLE_ORDER:
            if table_name not in existing_tables:
                table_counts[table_name] = 0
                id_sets[table_name] = set()
                continue
            source_table = Base.metadata.tables[table_name]
            rows = [dict(r._mapping) for r in conn.execute(source_table.select()).fetchall()]
            table_counts[table_name] = len(rows)
            if rows and "id" in rows[0]:
                id_sets[table_name] = {str(r["id"]) for r in rows if r.get("id") is not None}
            else:
                id_sets[table_name] = set()

            if table_name == "parcels":
                for r in rows:
                    if r.get("user_id") is None:
                        orphan_parcels_summary[_classify_parcel(r)] += 1

            # Check non-user FK integrity (user_id IS NULL on parcels is tracked separately)
            checks = FK_CHECKS.get(table_name, [])
            for r in rows:
                for col, ref_tbl, _ref_col in checks:
                    if table_name == "parcels" and col == "user_id":
                        continue
                    fk_val = r.get(col)
                    if fk_val is not None and str(fk_val) not in id_sets.get(ref_tbl, set()):
                        fk_orphans.append({
                            "source_table": table_name,
                            "source_pk": str(r.get("id", "")),
                            "broken_fk": f"{col}->{ref_tbl}.{_ref_col}={fk_val}",
                        })

    src_engine.dispose()
    return {
        "sqlite_path": os.path.abspath(sqlite_path),
        "tables_present": len(existing_tables),
        "table_counts": table_counts,
        "orphan_parcels_total": sum(orphan_parcels_summary.values()),
        "orphan_parcels_breakdown": orphan_parcels_summary,
        "broken_fk_orphans_total": len(fk_orphans),
        "broken_fk_orphans": fk_orphans,
    }


def migrate_database(
    sqlite_path: str,
    target_url: str,
    dry_run: bool = True,
    quarantine_orphan_parcels: bool = False,
) -> Dict[str, Any]:
    """Copies all rows from SQLite into target DB without deleting or misattributing data."""
    report = analyze_source(sqlite_path)
    report["target_url_scheme"] = target_url.split(":", 1)[0]
    report["dry_run"] = dry_run
    report["quarantine_orphan_parcels"] = quarantine_orphan_parcels

    if dry_run:
        report["status"] = "dry_run_ok"
        return report

    src_engine = _open_sqlite_readonly(sqlite_path)
    dst_engine = create_engine(target_url, pool_pre_ping=True)

    # Ensure schema matches ORM metadata (in production, run `alembic upgrade head` first)
    Base.metadata.create_all(bind=dst_engine, checkfirst=True)
    legacy_parcels_tbl, legacy_fk_tbl = _ensure_archive_tables(dst_engine)

    now = datetime.utcnow()
    src_inspector = inspect(src_engine)
    src_tables = set(src_inspector.get_table_names())

    migrated_counts: Dict[str, int] = {}
    archived_fk_counts: Dict[str, int] = {}
    archived_orphan_parcels = 0
    valid_ids_in_target: Dict[str, Set[str]] = {}

    with src_engine.connect() as sconn, dst_engine.begin() as dconn:
        for table_name in TABLE_ORDER:
            if table_name not in src_tables or table_name not in Base.metadata.tables:
                migrated_counts[table_name] = 0
                valid_ids_in_target[table_name] = set()
                continue

            table_obj = Base.metadata.tables[table_name]
            target_cols = {c.name for c in table_obj.columns}
            rows = [dict(r._mapping) for r in sconn.execute(table_obj.select()).fetchall()]

            active_rows: List[Dict[str, Any]] = []
            checks = FK_CHECKS.get(table_name, [])

            for row in rows:
                row_pk = str(row.get("id", ""))

                # Archive broken FK rows (preserving full payload, never dropping)
                broken_reason = None
                for col, ref_tbl, ref_col in checks:
                    if table_name == "parcels" and col == "user_id":
                        continue
                    fk_val = row.get(col)
                    if fk_val is not None and str(fk_val) not in valid_ids_in_target.get(ref_tbl, set()):
                        broken_reason = f"{col}->{ref_tbl}.{ref_col}={fk_val}"
                        break

                if broken_reason:
                    archive_id = f"{table_name}:{row_pk}"
                    dconn.execute(
                        legacy_fk_tbl.delete().where(legacy_fk_tbl.c.id == archive_id)
                    )
                    dconn.execute(
                        legacy_fk_tbl.insert().values(
                            id=archive_id,
                            source_table=table_name,
                            source_pk=row_pk,
                            broken_fk=broken_reason,
                            payload=_serialize_row(row),
                            archived_at=now,
                        )
                    )
                    archived_fk_counts[table_name] = archived_fk_counts.get(table_name, 0) + 1
                    continue

                # Optionally record orphan parcels in legacy_orphaned_parcels archive
                if table_name == "parcels" and row.get("user_id") is None:
                    dconn.execute(
                        legacy_parcels_tbl.delete().where(legacy_parcels_tbl.c.id == row_pk)
                    )
                    dconn.execute(
                        legacy_parcels_tbl.insert().values(
                            id=row_pk,
                            classification=_classify_parcel(row),
                            reason="user_id IS NULL in legacy SQLite source",
                            payload=_serialize_row(row),
                            archived_at=now,
                        )
                    )
                    archived_orphan_parcels += 1
                    if quarantine_orphan_parcels:
                        continue

                filtered = _coerce_row_for_table(row, table_obj)
                active_rows.append(filtered)
                if row_pk:
                    valid_ids_in_target.setdefault(table_name, set()).add(row_pk)

            # Idempotent reload: skip rows whose PK already exists in target
            if active_rows:
                pk_col = next(iter(table_obj.primary_key.columns)).name
                existing_pks = {
                    str(r[0]) for r in dconn.execute(select(table_obj.c[pk_col])).fetchall()
                }
                to_insert = [r for r in active_rows if str(r.get(pk_col, "")) not in existing_pks]
                if to_insert:
                    dconn.execute(table_obj.insert(), to_insert)

            target_total = dconn.execute(select(func.count()).select_from(table_obj)).scalar() or 0
            migrated_counts[table_name] = int(target_total)

    # Parity check: source_count == active_target_count + archived_fk_count (+ quarantined_parcels)
    parity_mismatches: List[Dict[str, Any]] = []
    for table_name in TABLE_ORDER:
        src_n = report["table_counts"].get(table_name, 0)
        dst_n = migrated_counts.get(table_name, 0)
        arch_fk_n = archived_fk_counts.get(table_name, 0)
        quar_n = archived_orphan_parcels if (quarantine_orphan_parcels and table_name == "parcels") else 0
        if src_n != (dst_n + arch_fk_n + quar_n):
            parity_mismatches.append({
                "table": table_name,
                "source": src_n,
                "target": dst_n,
                "archived_fk": arch_fk_n,
                "quarantined": quar_n,
            })

    src_engine.dispose()
    dst_engine.dispose()

    report["migrated_counts"] = migrated_counts
    report["archived_orphan_parcels"] = archived_orphan_parcels
    report["archived_fk_counts"] = archived_fk_counts
    report["parity_mismatches"] = parity_mismatches
    report["status"] = "ok" if not parity_mismatches else "parity_mismatch"
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Migrate TerraLux-AI SQLite database to PostgreSQL/target DB safely.")
    parser.add_argument("--source", default="terralux.db", help="Path to source SQLite database (read-only).")
    parser.add_argument("--target", default=os.getenv("TARGET_DATABASE_URL", ""), help="Target SQLAlchemy URL.")
    parser.add_argument("--execute", action="store_true", help="Actually write to target DB (default is --dry-run).")
    parser.add_argument(
        "--quarantine-orphan-parcels",
        action="store_true",
        help="Store user_id IS NULL parcels ONLY in legacy_orphaned_parcels (do not copy into parcels).",
    )
    parser.add_argument("--output-json", default="", help="Optional path to save the migration report JSON.")
    args = parser.parse_args()

    dry_run = not args.execute
    if not dry_run and not args.target:
        print("ERROR: --target URL is required when using --execute.", file=sys.stderr)
        return 2

    target_url = args.target or "sqlite:///:memory:"
    res = migrate_database(
        sqlite_path=args.source,
        target_url=target_url,
        dry_run=dry_run,
        quarantine_orphan_parcels=args.quarantine_orphan_parcels,
    )

    text_out = json.dumps(res, indent=2, ensure_ascii=False)
    print(text_out)
    if args.output_json:
        os.makedirs(os.path.dirname(os.path.abspath(args.output_json)), exist_ok=True)
        with open(args.output_json, "w", encoding="utf-8") as fh:
            fh.write(text_out)

    return 0 if res.get("status") in ("dry_run_ok", "ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
