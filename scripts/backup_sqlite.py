#!/usr/bin/env python3
"""Non-destructive SQLite backup with SHA-256 manifest (Mission 0.4).

Usage:
    python scripts/backup_sqlite.py [--db PATH] [--out DIR] [--verify MANIFEST]

This script only reads the database file and writes timestamped copies into the
backup directory. It never runs migrations, never deletes rows, and never calls
VACUUM INTO on a live production file without a pre-copy lock strategy.

Manifest format (JSON):
    {
      "created_at": "ISO-8601 UTC",
      "source": "/absolute/path/terralux.db",
      "entries": [{"file": "terralux-20261224T031500Z.db",
                   "sha256": "...", "size_bytes": 12345, "source_sha256": "..."}]
    }

Verification re-hashes every listed backup file and compares against the manifest.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _utc_stamp() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def backup(db_path: Path, out_dir: Path) -> dict:
    if not db_path.exists():
        raise SystemExit(f"Database file not found: {db_path}")
    out_dir.mkdir(parents=True, exist_ok=True)
    source_sha = _sha256(db_path)
    stamp = _utc_stamp()
    dest = out_dir / f"{db_path.stem}-{stamp}{db_path.suffix}"
    shutil.copy2(db_path, dest)
    backup_sha = _sha256(dest)
    manifest = {
        "created_at": _dt.datetime.now(_dt.timezone.utc).isoformat(),
        "source": str(db_path.resolve()),
        "entries": [
            {
                "file": dest.name,
                "sha256": backup_sha,
                "size_bytes": dest.stat().st_size,
                "source_sha256": source_sha,
            }
        ],
    }
    manifest_path = out_dir / f"manifest-{stamp}.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    return {"backup": str(dest), "manifest": str(manifest_path), "manifest_data": manifest}


def verify(manifest_path: Path) -> list:
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    results = []
    for entry in data.get("entries", []):
        f = manifest_path.parent / entry["file"]
        if not f.exists():
            results.append({"file": entry["file"], "ok": False, "reason": "missing"})
            continue
        actual = _sha256(f)
        results.append(
            {
                "file": entry["file"],
                "ok": actual == entry["sha256"],
                "expected_sha256": entry["sha256"],
                "actual_sha256": actual,
            }
        )
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Non-destructive SQLite backup and verifier.")
    parser.add_argument("--db", default="terralux.db", help="Source SQLite database path.")
    parser.add_argument("--out", default="backups", help="Backup output directory.")
    parser.add_argument("--verify", help="Verify an existing manifest JSON file instead of backing up.")
    args = parser.parse_args()

    if args.verify:
        results = verify(Path(args.verify))
        for r in results:
            print(json.dumps(r, sort_keys=True))
        return 0 if all(r["ok"] for r in results) else 1

    report = backup(Path(args.db), Path(args.out))
    print(json.dumps({"backup": report["backup"], "manifest": report["manifest"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
