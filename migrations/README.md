# Migrations — TerraLux-AI (Mission 0.4)

## Current architecture

- `alembic` declared in `requirements.txt`; `alembic.ini` and `migrations/env.py` support both SQLite batch mode and PostgreSQL/PostGIS.
- **Active chain** (`migrations/versions/`), single head `0005_eo_observations`:
  1. `0001_initial_baseline.py` — 28-table ORM baseline; key indexes (`ix_parcels_user_id`, `ix_observations_parcel_id`, `ix_soil_profiles_parcel_id`, `ix_chat_messages_session_id`); keeps `parcels.user_id` nullable to preserve historical rows.
  2. `0002_parcel_photo_metadata.py` — photo provenance metadata columns.
  3. `0004_parcel_geometry_geojson.py` — RFC 7946 GeoJSON geometry and `geometry_hash` (Mission 1.1-A).
  4. `0005_eo_observations.py` — scalar Earth Observation observations table (Mission 1.1-B/C).
- **Deferred migration** (`migrations/pending/`): `0003_parcel_user_id_not_null.py`. It stays out of `versions/` so `alembic upgrade head` does **not** impose `NOT NULL` before legacy parcels without `user_id` are archived/quarantined with explicit validation.
- Chain consistency: `0003.down_revision = 0005_eo_observations`. When the file is promoted to `versions/`, the chain becomes
  `0001 -> 0002 -> 0004 -> 0005 -> 0003`, remaining a single head. Pointing `0003` at `0002` would create two parallel heads.

## Common commands (always test on a temporary copy first)

```bash
# Baseline on a fresh database (PostgreSQL or SQLite copy)
alembic -x db_url=sqlite:///./temp_copy.db upgrade head

# Stamp an existing baseline database without recreating tables
alembic -x db_url=sqlite:///./temp_copy.db stamp 0001_initial_baseline

# Rollback on a test environment only
alembic -x db_url=sqlite:///./temp_copy.db downgrade base
```

## Promotion procedure for `0003_parcel_user_id_not_null`

1. Back up the database and verify the backup SHA-256 (see `scripts/backup_sqlite.sh`).
2. Run `scripts/migrate_sqlite_to_postgres.py` with quarantine/archive mode; zero deletions, zero arbitrary reassignment.
3. Verify `SELECT COUNT(*) FROM parcels WHERE user_id IS NULL;` returns `0`.
4. Move `migrations/pending/0003_parcel_user_id_not_null.py` into `migrations/versions/` and run `alembic upgrade head`.
5. Re-run the migration test suite before any production deploy.

## Non-destructive constraints

- The migration refuses to apply when `parcels.user_id IS NULL` rows remain.
- No destructive `ALTER`; `downgrade()` restores nullability and removes the index only when present.
- Production persistence (PostgreSQL/PostGIS) and durable raster storage (S3/MinIO) are prerequisites for running this chain against real data; see `docs/TERRALUX_RISK_REGISTER.md` R-01/R-02.
