"""Axis 3 — Scientific records and knowledge-graph ORM tables (additive, non-destructive).

The full canonical record lives in ``payload_json``; indexed columns support search
and filtering without duplicating connector logic. SQLite (development) and
PostgreSQL (target) are both supported; geometry uses plain GeoJSON text rather
than PostGIS-specific types so the development fallback remains valid.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Column, DateTime, Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.db import Base


def _utcnow_naive():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _uuid() -> str:
    return str(uuid.uuid4())


class ScienceRecord(Base):
    """A normalized publication or dataset descriptor harvested by a connector."""

    __tablename__ = "science_records"
    __table_args__ = (
        UniqueConstraint("fingerprint", "source_id", name="uq_science_record_fingerprint_source"),
    )

    id = Column(String(36), primary_key=True, default=_uuid)
    record_type = Column(String(20), nullable=False, index=True)  # publication | dataset
    source_id = Column(String(80), nullable=False, index=True)
    provider = Column(String(160), nullable=True)
    pid_type = Column(String(30), nullable=True)
    pid_value = Column(String(255), nullable=True)
    doi = Column(String(255), nullable=True, index=True)
    title = Column(Text, nullable=False)
    year = Column(Integer, nullable=True, index=True)
    venue = Column(String(255), nullable=True)
    abstract = Column(Text, nullable=True)
    url = Column(Text, nullable=True)
    license_json = Column(JSON, nullable=True)
    topics_json = Column(JSON, nullable=True)
    citation_count = Column(Integer, nullable=True)
    publication_type = Column(String(60), nullable=True)
    geospatial_json = Column(JSON, nullable=True)
    temporal_json = Column(JSON, nullable=True)
    units_json = Column(JSON, nullable=True)
    fingerprint = Column(String(32), nullable=False, index=True)
    completeness = Column(Float, nullable=True)
    quality_flags_json = Column(JSON, nullable=True)
    data_status = Column(String(20), nullable=False, default="UNAVAILABLE", index=True)
    fetched_at = Column(DateTime, nullable=True)
    payload_json = Column(JSON, nullable=False)
    created_at = Column(DateTime, default=_utcnow_naive, nullable=False, index=True)

    graph_nodes = relationship("ScienceGraphNode", back_populates="record", cascade="all, delete-orphan")


class ScienceGraphNode(Base):
    """Node in the scientific knowledge graph (publication, dataset, topic, crop, method)."""

    __tablename__ = "science_graph_nodes"
    __table_args__ = (
        UniqueConstraint("node_kind", "label", name="uq_science_node_kind_label"),
    )

    id = Column(String(36), primary_key=True, default=_uuid)
    node_kind = Column(String(30), nullable=False, index=True)
    label = Column(String(255), nullable=False, index=True)
    external_id = Column(String(255), nullable=True)
    record_id = Column(String(36), ForeignKey("science_records.id"), nullable=True, index=True)
    attributes_json = Column(JSON, nullable=True)
    data_status = Column(String(20), nullable=False, default="ESTIMATED")
    created_at = Column(DateTime, default=_utcnow_naive, nullable=False, index=True)

    record = relationship("ScienceRecord", back_populates="graph_nodes")
    outgoing = relationship(
        "ScienceGraphEdge", foreign_keys="ScienceGraphEdge.from_node_id",
        back_populates="from_node", cascade="all, delete-orphan",
    )
    incoming = relationship(
        "ScienceGraphEdge", foreign_keys="ScienceGraphEdge.to_node_id",
        back_populates="to_node", cascade="all, delete-orphan",
    )


class ScienceGraphEdge(Base):
    """Typed edge between graph nodes (cites, has_topic, relates_to_crop, derived_from...)."""

    __tablename__ = "science_graph_edges"
    __table_args__ = (
        UniqueConstraint("from_node_id", "to_node_id", "relation", name="uq_science_edge_triple"),
    )

    id = Column(String(36), primary_key=True, default=_uuid)
    from_node_id = Column(String(36), ForeignKey("science_graph_nodes.id"), nullable=False, index=True)
    to_node_id = Column(String(36), ForeignKey("science_graph_nodes.id"), nullable=False, index=True)
    relation = Column(String(40), nullable=False, index=True)
    weight = Column(Float, nullable=False, default=1.0)
    provenance_json = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=_utcnow_naive, nullable=False, index=True)

    from_node = relationship("ScienceGraphNode", foreign_keys=[from_node_id], back_populates="outgoing")
    to_node = relationship("ScienceGraphNode", foreign_keys=[to_node_id], back_populates="incoming")
