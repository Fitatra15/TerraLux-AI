#!/usr/bin/env python3
"""Read-only ownership integrity audit for parcels (Mission 0.4 data governance).

This script NEVER writes, deletes, reassigns or migrates rows. It reports:

* parcels with ``user_id IS NULL`` (legacy public/reference parcels or records
  captured before authentication existed), including per-country counts;
* child rows (photos, observations, events, soil profiles) whose ``parcel_id``
  points at a parcel that no longer exists (dangling references);
* a non-destructive remediation plan expressed as reviewed SQL templates, to be
  executed manually on a verified backup after a confirmed ownership mapping.

Pending Alembic revision ``0003_parcel_user_id_not_null`` deliberately refuses to
apply while NULL ownership rows exist; this audit feeds that safe gate.

Usage:
    python scripts/audit_parcel_ownership.py            # human-readable summary
    python scripts/audit_parcel_ownership.py --json     # machine-readable report
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

# Allow direct execution from a checkout without installing the project package.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text
from sqlalchemy.orm import Session

# Child tables with a non-optional parcel foreign key in the current model.
_CHILD_TABLES = (
    ("parcel_photos", "photo"),
    ("observations", "observation"),
    ("events", "event"),
    ("soil_profiles", "soil_profile"),
)
_ALLOWED_CHILD_TABLES = {name for name, _label in _CHILD_TABLES}


def _rows(db: Session, sql: str, limit: int) -> List[dict]:
    result = db.execute(text(sql), {"limit": limit})
    return [dict(row) for row in result.mappings().all()]


def collect_ownership_report(db: Session, sample_limit: int = 50) -> Dict[str, Any]:
    """Compute the read-only ownership report against an open SQLAlchemy session."""
    orphan_count = db.execute(
        text("SELECT COUNT(*) FROM parcels WHERE user_id IS NULL")
    ).scalar() or 0

    orphan_samples = _rows(
        db,
        """
        SELECT id, name, country, region, latitude, longitude, created_at
        FROM parcels
        WHERE user_id IS NULL
        ORDER BY COALESCE(country, ''), COALESCE(name, '')
        LIMIT :limit
        """,
        sample_limit,
    )

    country_counts = [
        dict(row)
        for row in db.execute(
            text(
                """
                SELECT COALESCE(country, 'UNKNOWN') AS country, COUNT(*) AS parcels
                FROM parcels
                WHERE user_id IS NULL
                GROUP BY COALESCE(country, 'UNKNOWN')
                ORDER BY parcels DESC, country
                """
            )
        ).mappings()
    ]

    dangling: Dict[str, Dict[str, Any]] = {}
    for table, label in _CHILD_TABLES:
        if table not in _ALLOWED_CHILD_TABLES:
            raise ValueError(f"Unsupported child table for ownership audit: {table!r}")
        count_sql = f"""
            SELECT COUNT(*) FROM {table} AS child
            LEFT JOIN parcels AS p ON child.parcel_id = p.id
            WHERE p.id IS NULL
            """  # nosec B608: table name is a static allowlist member
        count = db.execute(text(count_sql)).scalar() or 0
        sample_sql = f"""
            SELECT child.id, child.parcel_id
            FROM {table} AS child
            LEFT JOIN parcels AS p ON child.parcel_id = p.id
            WHERE p.id IS NULL
            LIMIT :limit
            """  # nosec B608: table name is a static allowlist member
        samples = _rows(db, sample_sql, sample_limit)
        dangling[table] = {
            "label": label,
            "count": count,
            "sample_ids": [row["id"] for row in samples],
        }

    total_parcels = db.execute(text("SELECT COUNT(*) FROM parcels")).scalar() or 0
    return {
        "scope": "read-only; no rows modified by this script",
        "totals": {"parcels": total_parcels, "orphan_ownership_parcels": orphan_count},
        "orphan_samples": orphan_samples,
        "orphan_country_counts": country_counts,
        "dangling_child_rows": dangling,
        "remediation": remediation_guidance(),
    }


def remediation_guidance() -> List[str]:
    """Order-independent, non-destructive operator guidance (never executed here)."""
    return [
        "1. Take a verified backup first (scripts/backup_sqlite.py for SQLite; "
        "scripts/backup_postgres.sh for PostgreSQL/PostGIS) and record its SHA-256 manifest.",
        "2. Classify NULL-user parcels: seed/reference parcels vs. forgotten user parcels. "
        "Do not assign an owner automatically without confirmation.",
        "3. For confirmed historical/reference parcels, keep them readable under a documented "
        "system owner (for example a dedicated 'registry' user) rather than deleting them.",
        "4. For user-owned legacy parcels, build a reviewed mapping table "
        "(parcel_id -> user_id) from immutable evidence, then backfill inside a transaction: "
        "BEGIN; UPDATE parcels SET user_id = :mapped_user WHERE id = :parcel_id; "
        "verify counts; COMMIT (ROLLBACK on any mismatch).",
        "5. For dangling child rows, preserve evidence in a quarantine table before any "
        "deletion; never cascade-delete observations or photos of historical parcels.",
        "6. Only after zero NULL ownership parcels remain, promote "
        "migrations/pending/0003_parcel_user_id_not_null.py and run 'alembic upgrade head' "
        "on a staging copy; the revision refuses to apply while NULL rows exist.",
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true", help="Emit the full report as JSON")
    parser.add_argument("--limit", type=int, default=50, help="Sample rows per category")
    args = parser.parse_args()

    from app.db import SessionLocal, engine  # noqa: E402  (path inserted above)
    from sqlalchemy import inspect  # noqa: E402

    db: Optional[Session] = None
    try:
        if not inspect(engine).has_table("parcels"):
            print(
                "No parcels table found for the configured DATABASE_URL. "
                "Initialize the database (Alembic upgrade head / seed) before auditing ownership."
            )
            return 2
        db = SessionLocal()
        report = collect_ownership_report(db, sample_limit=args.limit)
        if args.json:
            print(json.dumps(report, indent=2, default=str))
            return 0
        totals = report["totals"]
        print("Parcel ownership audit (read-only)")
        print(f"  parcels total: {totals['parcels']}")
        print(f"  parcels with NULL user_id: {totals['orphan_ownership_parcels']}")
        for row in report["orphan_country_counts"]:
            print(f"    - {row['country']}: {row['parcels']}")
        for table, info in report["dangling_child_rows"].items():
            if info["count"]:
                print(f"  dangling {table}: {info['count']}")
        print("Remediation guidance:")
        for step in report["remediation"]:
            print(f"  {step}")
        return 0
    finally:
        if db is not None:
            db.close()


if __name__ == "__main__":
    raise SystemExit(main())
