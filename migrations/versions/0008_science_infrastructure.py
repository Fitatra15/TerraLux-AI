"""Axis 3 — scientific records, knowledge-graph nodes and edges (additive).

Revision ID: 0008_science_infrastructure
Revises: 0007_twin_scenarios

Non-destructive: three new tables only; no existing table is altered or dropped.
"""
from alembic import context, op
import sqlalchemy as sa


revision = "0008_science_infrastructure"
down_revision = "0007_twin_scenarios"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if context.is_offline_mode():
        return
    bind = op.get_bind()
    if bind is not None:
        inspector = sa.inspect(bind)
        existing = set(inspector.get_table_names())
    else:
        existing = set()

    if "science_records" not in existing:
        op.create_table(
            "science_records",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("record_type", sa.String(length=20), nullable=False, index=True),
            sa.Column("source_id", sa.String(length=80), nullable=False, index=True),
            sa.Column("provider", sa.String(length=160), nullable=True),
            sa.Column("pid_type", sa.String(length=30), nullable=True),
            sa.Column("pid_value", sa.String(length=255), nullable=True),
            sa.Column("doi", sa.String(length=255), nullable=True, index=True),
            sa.Column("title", sa.Text(), nullable=False),
            sa.Column("year", sa.Integer(), nullable=True, index=True),
            sa.Column("venue", sa.String(length=255), nullable=True),
            sa.Column("abstract", sa.Text(), nullable=True),
            sa.Column("url", sa.Text(), nullable=True),
            sa.Column("license_json", sa.JSON(), nullable=True),
            sa.Column("topics_json", sa.JSON(), nullable=True),
            sa.Column("citation_count", sa.Integer(), nullable=True),
            sa.Column("publication_type", sa.String(length=60), nullable=True),
            sa.Column("geospatial_json", sa.JSON(), nullable=True),
            sa.Column("temporal_json", sa.JSON(), nullable=True),
            sa.Column("units_json", sa.JSON(), nullable=True),
            sa.Column("fingerprint", sa.String(length=32), nullable=False, index=True),
            sa.Column("completeness", sa.Float(), nullable=True),
            sa.Column("quality_flags_json", sa.JSON(), nullable=True),
            sa.Column("data_status", sa.String(length=20), nullable=False, default="UNAVAILABLE", index=True),
            sa.Column("fetched_at", sa.DateTime(), nullable=True),
            sa.Column("payload_json", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False, index=True),
            sa.UniqueConstraint("fingerprint", "source_id", name="uq_science_record_fingerprint_source"),
        )

    if "science_graph_nodes" not in existing:
        op.create_table(
            "science_graph_nodes",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("node_kind", sa.String(length=30), nullable=False, index=True),
            sa.Column("label", sa.String(length=255), nullable=False, index=True),
            sa.Column("external_id", sa.String(length=255), nullable=True),
            sa.Column("record_id", sa.String(length=36), sa.ForeignKey("science_records.id"), nullable=True, index=True),
            sa.Column("attributes_json", sa.JSON(), nullable=True),
            sa.Column("data_status", sa.String(length=20), nullable=False, default="ESTIMATED"),
            sa.Column("created_at", sa.DateTime(), nullable=False, index=True),
            sa.UniqueConstraint("node_kind", "label", name="uq_science_node_kind_label"),
        )

    if "science_graph_edges" not in existing:
        op.create_table(
            "science_graph_edges",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("from_node_id", sa.String(length=36), sa.ForeignKey("science_graph_nodes.id"), nullable=False, index=True),
            sa.Column("to_node_id", sa.String(length=36), sa.ForeignKey("science_graph_nodes.id"), nullable=False, index=True),
            sa.Column("relation", sa.String(length=40), nullable=False, index=True),
            sa.Column("weight", sa.Float(), nullable=False, default=1.0),
            sa.Column("provenance_json", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, index=True),
            sa.UniqueConstraint("from_node_id", "to_node_id", "relation", name="uq_science_edge_triple"),
        )


def downgrade() -> None:
    op.drop_table("science_graph_edges")
    op.drop_table("science_graph_nodes")
    op.drop_table("science_records")
