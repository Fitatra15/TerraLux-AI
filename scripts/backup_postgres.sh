#!/usr/bin/env bash
# Mission 0.4 — Non-destructive PostgreSQL/PostGIS backup helper.
# Requires a PostgreSQL client (pg_dump) on the host where this runs.
# Never embeds credentials: DATABASE_URL must be provided in the environment or
# Render secret management. This script only creates dump files; it restores
# nothing automatically.
set -euo pipefail

: "${DATABASE_URL:?Set DATABASE_URL (e.g. postgresql://user:pass@host:5432/db)}"

BACKUP_DIR="${BACKUP_DIR:-backups/postgres}"
mkdir -p "${BACKUP_DIR}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
DUMP_FILE="${BACKUP_DIR}/terralux-${STAMP}.sql.gz"

# --format=custom enables pg_restore selective recovery; gzip keeps size low.
pg_dump "${DATABASE_URL}" --no-owner --no-privileges -Fc | gzip -c > "${DUMP_FILE}"

# SHA-256 manifest for restore verification.
python3 - "${DUMP_FILE}" <<'PY'
import hashlib, json, pathlib, sys
p = pathlib.Path(sys.argv[1])
digest = hashlib.sha256(p.read_bytes()).hexdigest()
print(json.dumps({"file": p.name, "sha256": digest, "size_bytes": p.stat().st_size}, sort_keys=True))
PY

echo "Backup written to ${DUMP_FILE}. Test restore on a staging database before promoting."
