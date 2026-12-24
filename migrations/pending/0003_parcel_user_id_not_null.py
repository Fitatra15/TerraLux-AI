"""Require parcels.user_id to be NOT NULL (after explicit ownership backfill).

Revision ID: 0003_parcel_user_id_not_null
Revises: 0005_eo_observations (chain tip at promotion time)
Create Date: 2026-12-22

IMPORTANT:
- Placed in migrations/pending/ so `alembic upgrade head` does NOT impose
  NOT NULL before the legacy parcels without user_id are archived/quarantined.
- Chain order once promoted to migrations/versions/:
  0001_initial_baseline -> 0002_parcel_photo_metadata -> 0004_parcel_geometry_geojson
  -> 0005_eo_observations -> 0003_parcel_user_id_not_null (single Alembic head).
  down_revision therefore points to 0005, NOT 0002, to avoid two parallel heads.
- Do NOT run blindly against an existing database containing rows with
  parcels.user_id IS NULL.
"""
from alembic import op
import sqlalchemy as sa


revision = "0003_parcel_user_id_not_null"
down_revision = "0005_eo_observations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    orphan_count = bind.execute(
        sa.text("SELECT COUNT(*) FROM parcels WHERE user_id IS NULL")
    ).scalar()
    if orphan_count and orphan_count > 0:
        raise RuntimeError(
            f"Refusing to apply NOT NULL constraint: {orphan_count} parcel(s) "
            "still have user_id IS NULL. Backfill or archive them first."
        )

    with op.batch_alter_table("parcels") as batch_op:
        batch_op.alter_column(
            "user_id",
            existing_type=sa.String(length=36),
            nullable=False,
        )

    # ix_parcels_user_id already exists from 0001_initial_baseline; create only if absent.
    inspector = sa.inspect(bind)
    existing_indexes = {idx["name"] for idx in inspector.get_indexes("parcels")}
    if "ix_parcels_user_id" not in existing_indexes:
        op.create_index("ix_parcels_user_id", "parcels", ["user_id"], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_indexes = {idx["name"] for idx in inspector.get_indexes("parcels")}
    if "ix_parcels_user_id" in existing_indexes:
        op.drop_index("ix_parcels_user_id", table_name="parcels")
    with op.batch_alter_table("parcels") as batch_op:
        batch_op.alter_column(
            "user_id",
            existing_type=sa.String(length=36),
            nullable=True,
        )
