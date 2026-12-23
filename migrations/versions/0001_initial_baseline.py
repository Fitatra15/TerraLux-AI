"""Initial baseline schema covering all 27 TerraLux-AI tables.

Revision ID: 0001_initial_baseline
Revises:
Create Date: 2026-12-23

Notes:
- Creates all 27 ORM tables if absent (checkfirst=True), preserving compatibility
  with existing databases stamped at this baseline.
- Keeps parcels.user_id nullable at baseline so the 275 legacy orphaned parcels
  are preserved intact pending explicit quarantine/archival.
- Adds performance/isolation indexes if absent.
"""
from alembic import context, op
import sqlalchemy as sa

from app.db import Base
import app.models  # noqa: F401


revision = "0001_initial_baseline"
down_revision = None
branch_labels = None
depends_on = None

_BASELINE_INDEXES = [
    ("ix_parcels_user_id", "parcels", ["user_id"]),
    ("ix_observations_parcel_id", "observations", ["parcel_id"]),
    ("ix_soil_profiles_parcel_id", "soil_profiles", ["parcel_id"]),
    ("ix_chat_messages_session_id", "chat_messages", ["session_id"]),
]


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)

    if context.is_offline_mode():
        for idx_name, table_name, columns in _BASELINE_INDEXES:
            op.create_index(idx_name, table_name, columns, unique=False)
        return

    inspector = sa.inspect(bind)
    for idx_name, table_name, columns in _BASELINE_INDEXES:
        existing_indexes = {idx["name"] for idx in inspector.get_indexes(table_name)}
        if idx_name not in existing_indexes:
            op.create_index(idx_name, table_name, columns, unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    if context.is_offline_mode():
        for idx_name, table_name, _ in _BASELINE_INDEXES:
            op.drop_index(idx_name, table_name=table_name)
        Base.metadata.drop_all(bind=bind)
        return

    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    for idx_name, table_name, _ in _BASELINE_INDEXES:
        if table_name in existing_tables:
            existing_indexes = {idx["name"] for idx in inspector.get_indexes(table_name)}
            if idx_name in existing_indexes:
                op.drop_index(idx_name, table_name=table_name)

    Base.metadata.drop_all(bind=bind)
