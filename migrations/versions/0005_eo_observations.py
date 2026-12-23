"""Add eo_observations table for scalar Sentinel-2 metadata and provenance (Mission 1.1-C).

Revision ID: 0005_eo_observations
Revises: 0004_parcel_geometry_geojson
Create Date: 2026-12-23

Notes:
- Additive and fully reversible: creates only the new ``eo_observations`` table without
  modifying any existing table or historical parcel record.
- Does NOT touch pending governance migration ``migrations/pending/0003_parcel_user_id_not_null.py``.
- Raw satellite rasters/archives are NOT stored in this table; only scalar metrics,
  quality ratios, and provenance metadata are persisted.
"""
from alembic import context, op
import sqlalchemy as sa


revision = "0005_eo_observations"
down_revision = "0004_parcel_geometry_geojson"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if context.is_offline_mode():
        # In offline DDL generation from current metadata, 0001_initial_baseline already creates eo_observations.
        return
    bind = op.get_bind()
    if bind is not None:
        inspector = sa.inspect(bind)
        if "eo_observations" in inspector.get_table_names():
            return

    op.create_table(
        "eo_observations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("parcel_id", sa.String(length=36), nullable=False),
        sa.Column("provider", sa.String(length=80), nullable=False),
        sa.Column("collection", sa.String(length=50), nullable=False),
        sa.Column("sensor", sa.String(length=80), nullable=True),
        sa.Column("scene_id", sa.String(length=180), nullable=False),
        sa.Column("product_id", sa.String(length=255), nullable=True),
        sa.Column("processing_baseline", sa.String(length=32), nullable=True),
        sa.Column("acquired_at", sa.DateTime(), nullable=False),
        sa.Column("processed_at", sa.DateTime(), nullable=False),
        sa.Column("index_name", sa.String(length=20), nullable=False),
        sa.Column("formula", sa.String(length=160), nullable=False),
        sa.Column("engine_version", sa.String(length=40), nullable=False),
        sa.Column("scl_policy_version", sa.String(length=40), nullable=False),
        sa.Column("resolution_m", sa.Integer(), nullable=False),
        sa.Column("resampling_method", sa.String(length=40), nullable=True),
        sa.Column("harmonized_values", sa.Boolean(), nullable=False),
        sa.Column("data_status", sa.String(length=20), nullable=False),
        sa.Column("quality_status", sa.String(length=20), nullable=False),
        sa.Column("scene_cloud_cover_pct", sa.Float(), nullable=True),
        sa.Column("parcel_cloud_shadow_ratio", sa.Float(), nullable=True),
        sa.Column("valid_pixel_ratio", sa.Float(), nullable=True),
        sa.Column("total_pixels", sa.Integer(), nullable=False),
        sa.Column("valid_pixels", sa.Integer(), nullable=False),
        sa.Column("invalid_pixels", sa.Integer(), nullable=False),
        sa.Column("mean_val", sa.Float(), nullable=True),
        sa.Column("median_val", sa.Float(), nullable=True),
        sa.Column("std_val", sa.Float(), nullable=True),
        sa.Column("min_val", sa.Float(), nullable=True),
        sa.Column("max_val", sa.Float(), nullable=True),
        sa.Column("p10_val", sa.Float(), nullable=True),
        sa.Column("p90_val", sa.Float(), nullable=True),
        sa.Column("change_detection_eligible", sa.Boolean(), nullable=False),
        sa.Column("geometry_hash", sa.String(length=64), nullable=True),
        sa.Column("mask_policy", sa.String(length=32), nullable=True),
        sa.Column("preview_storage_key", sa.String(length=255), nullable=True),
        sa.Column("provenance_json", sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(["parcel_id"], ["parcels.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "parcel_id", "scene_id", "index_name",
            name="uq_eo_observations_parcel_scene_index",
        ),
    )
    op.create_index("ix_eo_observations_parcel_id", "eo_observations", ["parcel_id"])
    op.create_index("ix_eo_observations_scene_id", "eo_observations", ["scene_id"])
    op.create_index("ix_eo_observations_acquired_at", "eo_observations", ["acquired_at"])
    op.create_index("ix_eo_observations_index_name", "eo_observations", ["index_name"])


def downgrade() -> None:
    if context.is_offline_mode():
        return
    bind = op.get_bind()
    if bind is not None:
        inspector = sa.inspect(bind)
        if "eo_observations" not in inspector.get_table_names():
            return

    op.drop_index("ix_eo_observations_index_name", table_name="eo_observations")
    op.drop_index("ix_eo_observations_acquired_at", table_name="eo_observations")
    op.drop_index("ix_eo_observations_scene_id", table_name="eo_observations")
    op.drop_index("ix_eo_observations_parcel_id", table_name="eo_observations")
    op.drop_table("eo_observations")
