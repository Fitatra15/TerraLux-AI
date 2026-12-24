"""Mission 1.6 — agent orchestration audit trace table.

Revision ID: 0006_agent_traces
Revises: 0005_eo_observations
Additive, reversible; creates only ``agent_traces``.
"""
from alembic import context, op
import sqlalchemy as sa


revision = "0006_agent_traces"
down_revision = "0005_eo_observations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if context.is_offline_mode():
        return
    bind = op.get_bind()
    if bind is not None:
        inspector = sa.inspect(bind)
        if "agent_traces" in inspector.get_table_names():
            return

    op.create_table(
        "agent_traces",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("parcel_id", sa.String(length=36), sa.ForeignKey("parcels.id"), nullable=True, index=True),
        sa.Column("query", sa.Text(), nullable=False),
        sa.Column("intents", sa.JSON(), nullable=True),
        sa.Column("conclusion_status", sa.String(length=20), nullable=False, default="UNAVAILABLE"),
        sa.Column("refused", sa.Boolean(), nullable=False, default=False),
        sa.Column("trace_json", sa.JSON(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, index=True),
    )


def downgrade() -> None:
    op.drop_table("agent_traces")
