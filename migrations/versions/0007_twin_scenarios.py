"""Mission 1.7 — digital twin persisted scenario table.

Revision ID: 0007_twin_scenarios
Revises: 0006_agent_traces
"""
from alembic import context, op
import sqlalchemy as sa


revision = "0007_twin_scenarios"
down_revision = "0006_agent_traces"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if context.is_offline_mode():
        return
    bind = op.get_bind()
    if bind is not None:
        inspector = sa.inspect(bind)
        if "twin_scenarios" in inspector.get_table_names():
            return

    op.create_table(
        "twin_scenarios",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("parcel_id", sa.String(length=36), sa.ForeignKey("parcels.id"), nullable=False, index=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("name", sa.String(length=140), nullable=False),
        sa.Column("scenario_type", sa.String(length=24), nullable=False),
        sa.Column("assumptions_json", sa.JSON(), nullable=False),
        sa.Column("result_json", sa.JSON(), nullable=False),
        sa.Column("conclusion_status", sa.String(length=20), nullable=False, default="SIMULATED"),
        sa.Column("created_at", sa.DateTime(), nullable=False, index=True),
    )


def downgrade() -> None:
    op.drop_table("twin_scenarios")
