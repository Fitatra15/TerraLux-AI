"""Add Phase 1 photo metadata columns (photo_type, caption, latitude, longitude).

Revision ID: 0002_parcel_photo_metadata
Revises: 0001_initial_baseline
Create Date: 2026-12-23
"""
from alembic import context, op
import sqlalchemy as sa


revision = "0002_parcel_photo_metadata"
down_revision = "0001_initial_baseline"
branch_labels = None
depends_on = None

_PHOTO_COLUMNS = [
    ("photo_type", sa.Column("photo_type", sa.String(length=20), nullable=True, server_default="leaf")),
    ("caption", sa.Column("caption", sa.Text(), nullable=True)),
    ("latitude", sa.Column("latitude", sa.Float(), nullable=True)),
    ("longitude", sa.Column("longitude", sa.Float(), nullable=True)),
]


def upgrade() -> None:
    if context.is_offline_mode():
        # In offline DDL generation from current metadata, 0001_initial_baseline already includes columns.
        return

    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_cols = {c["name"] for c in inspector.get_columns("parcel_photos")}
    missing = [col for name, col in _PHOTO_COLUMNS if name not in existing_cols]
    if not missing:
        return

    with op.batch_alter_table("parcel_photos") as batch_op:
        for col in missing:
            batch_op.add_column(col)


def downgrade() -> None:
    if context.is_offline_mode():
        return

    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_cols = {c["name"] for c in inspector.get_columns("parcel_photos")}
    present = [name for name, _ in _PHOTO_COLUMNS if name in existing_cols]
    if not present:
        return

    with op.batch_alter_table("parcel_photos") as batch_op:
        for name in present:
            batch_op.drop_column(name)
