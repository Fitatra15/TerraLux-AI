"""Require parcels.user_id to be NOT NULL (after explicit ownership backfill).

Revision ID: 0003_parcel_user_id_not_null
Revises: 0002_parcel_photo_metadata
Create Date: 2026-12-22

IMPORTANT:
- Placed in migrations/pending/ so `alembic upgrade head` does NOT impose
  NOT NULL before the 275 legacy orphaned parcels are archived/quarantined.
- Do NOT run blindly against an existing database containing rows with
  parcels.user_id IS NULL.
"""
from alembic import op
import sqlalchemy as sa


revision = "0003_parcel_user_id_not_null"
down_revision = "0002_parcel_photo_metadata"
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
        batch_op.create_index("ix_parcels_user_id", ["user_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("parcels") as batch_op:
        batch_op.drop_index("ix_parcels_user_id")
        batch_op.alter_column(
            "user_id",
            existing_type=sa.String(length=36),
            nullable=True,
        )
