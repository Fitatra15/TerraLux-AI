"""Add persistent RFC 7946 parcel geometry columns (Mission 1.1-A).

Revision ID: 0004_parcel_geometry_geojson
Revises: 0002_parcel_photo_metadata
Create Date: 2026-12-23

Notes:
- Additive and fully reversible: all four new columns on ``parcels`` are nullable,
  preserving 100% compatibility with historical parcels that only have centroid coordinates.
- Intentionally chains off ``0002_parcel_photo_metadata`` and does NOT depend on or execute
  pending governance migration ``migrations/pending/0003_parcel_user_id_not_null.py``.
- PostgreSQL / PostGIS compatibility:
  * ``sa.JSON()`` maps cleanly to SQLite ``TEXT``/``JSON`` and PostgreSQL ``JSON``.
  * When PostGIS is provisioned in production, a subsequent migration can add a derived
    indexed ``geom geometry(MultiPolygon, 4326)`` column populated via
    ``ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON(boundary_geojson::text), 4326))``
    with a GiST spatial index, keeping ``boundary_geojson`` as the canonical API representation.
"""
from alembic import context, op
import sqlalchemy as sa


revision = "0004_parcel_geometry_geojson"
down_revision = "0002_parcel_photo_metadata"
branch_labels = None
depends_on = None

_GEOMETRY_COLUMNS = [
    ("boundary_geojson", sa.Column("boundary_geojson", sa.JSON(), nullable=True)),
    ("perimeter_m", sa.Column("perimeter_m", sa.Float(), nullable=True)),
    ("geometry_source", sa.Column("geometry_source", sa.String(length=50), nullable=True)),
    ("geometry_hash", sa.Column("geometry_hash", sa.String(length=64), nullable=True)),
]


def upgrade() -> None:
    if context.is_offline_mode():
        # In offline DDL generation from current metadata, 0001_initial_baseline already includes these columns.
        return

    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_cols = {c["name"] for c in inspector.get_columns("parcels")}
    missing = [col for name, col in _GEOMETRY_COLUMNS if name not in existing_cols]
    if not missing:
        return

    with op.batch_alter_table("parcels") as batch_op:
        for col in missing:
            batch_op.add_column(col)


def downgrade() -> None:
    if context.is_offline_mode():
        return

    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_cols = {c["name"] for c in inspector.get_columns("parcels")}
    present = [name for name, _ in _GEOMETRY_COLUMNS if name in existing_cols]
    if not present:
        return

    with op.batch_alter_table("parcels") as batch_op:
        for name in present:
            batch_op.drop_column(name)
