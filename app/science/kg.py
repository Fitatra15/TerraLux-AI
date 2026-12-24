"""Axis 3 — Knowledge graph over records, topics, crops and methods.

Derived graph (rebuildable): nodes are publications, datasets, topics, crops and
connectors/methods; edges are typed and carry provenance status. Rebuilding only
touches derived graph rows; scientific records and user data are never deleted.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models import Plant
from app.science.models import ScienceGraphEdge, ScienceGraphNode, ScienceRecord

logger = logging.getLogger("terralux.science.kg")

_RELATION_TOPIC = "has_topic"
_RELATION_METHOD = "published_via"
_RELATION_CROP = "relates_to_crop"
_RELATION_SAME_AS = "same_as"


def _node(db: Session, kind: str, label: str, *, external_id: Optional[str] = None,
          record_id: Optional[str] = None, attributes: Optional[Dict[str, Any]] = None,
          status: str = "ESTIMATED") -> ScienceGraphNode:
    label = (label or "").strip()[:250]
    node = (
        db.query(ScienceGraphNode)
        .filter(ScienceGraphNode.node_kind == kind, ScienceGraphNode.label == label)
        .first()
    )
    if node is None:
        node = ScienceGraphNode(
            node_kind=kind, label=label, external_id=external_id,
            record_id=record_id, attributes_json=attributes or {}, data_status=status,
        )
        db.add(node)
        db.flush()
    elif record_id and node.record_id is None:
        node.record_id = record_id
    return node


def _edge(db: Session, a: ScienceGraphNode, b: ScienceGraphNode, relation: str,
          *, weight: float = 1.0, provenance: Optional[Dict[str, Any]] = None) -> None:
    exists = (
        db.query(ScienceGraphEdge)
        .filter(ScienceGraphEdge.from_node_id == a.id,
                ScienceGraphEdge.to_node_id == b.id,
                ScienceGraphEdge.relation == relation)
        .first()
    )
    if exists is None:
        db.add(ScienceGraphEdge(
            from_node_id=a.id, to_node_id=b.id, relation=relation,
            weight=weight, provenance_json=provenance or {},
        ))


def sync_graph(db: Session) -> Dict[str, Any]:
    """Rebuild the derived knowledge graph from persisted scientific records."""
    db.query(ScienceGraphEdge).delete()
    db.query(ScienceGraphNode).delete()
    db.flush()

    records = db.query(ScienceRecord).all()
    topic_counts: Dict[str, int] = defaultdict(int)
    crop_hits: Dict[str, int] = defaultdict(int)

    for rec in records:
        payload = rec.payload_json or {}
        kind = "publication" if rec.record_type == "publication" else "dataset"
        record_node = _node(
            db, kind, rec.title or "Untitled", external_id=rec.pid_value,
            record_id=rec.id,
            attributes={"year": rec.year, "source_id": rec.source_id,
                        "doi": rec.doi, "data_status": rec.data_status},
            status=rec.data_status,
        )
        method_node = _node(
            db, "method", f"connector:{rec.source_id}",
            external_id=rec.source_id, status=rec.data_status,
        )
        _edge(db, record_node, method_node, _RELATION_METHOD,
              provenance={"source_id": rec.source_id})

        for topic in (payload.get("topics") or [])[:8]:
            topic_node = _node(db, "topic", str(topic), status="ESTIMATED")
            _edge(db, record_node, topic_node, _RELATION_TOPIC, weight=1.0)
            topic_counts[str(topic).lower()] += 1

        # Crop linkage: title/abstract/topic overlap with scientific or common names.
        haystack = " ".join([
            rec.title or "", payload.get("abstract") or "",
            " ".join(payload.get("topics") or []),
        ]).lower()
        for plant in db.query(Plant).all():
            names = [n for n in [plant.scientific_name, plant.name_en, plant.name_fr] if n]
            if any(name.lower() in haystack for name in names):
                crop_node = _node(
                    db, "crop", plant.name_en or plant.name_fr or plant.scientific_name,
                    external_id=plant.id, status="ESTIMATED",
                )
                _edge(db, record_node, crop_node, _RELATION_CROP, weight=0.8,
                      provenance={"matched_names": names})
                crop_hits[plant.id] += 1

    db.commit()

    summary = graph_summary(db)
    summary["rebuilt_records"] = len(records)
    summary["top_topics"] = sorted(topic_counts.items(), key=lambda kv: kv[1], reverse=True)[:10]
    summary["crop_linkages"] = len(crop_hits)
    return summary


def graph_summary(db: Session) -> Dict[str, Any]:
    node_counts: Dict[str, int] = defaultdict(int)
    edge_counts: Dict[str, int] = defaultdict(int)
    status_counts: Dict[str, int] = defaultdict(int)
    for n in db.query(ScienceGraphNode).all():
        node_counts[n.node_kind] += 1
        status_counts[n.data_status] += 1
    for e in db.query(ScienceGraphEdge).all():
        edge_counts[e.relation] += 1
    return {
        "nodes": dict(node_counts),
        "edges": dict(edge_counts),
        "node_status": dict(status_counts),
        "total_nodes": sum(node_counts.values()),
        "total_edges": sum(edge_counts.values()),
    }


def crop_subgraph(db: Session, plant_id: str, *, limit: int = 12) -> Dict[str, Any]:
    plant = db.query(Plant).filter(Plant.id == plant_id).first()
    if plant is None:
        return {"found": False, "nodes": [], "edges": []}
    crop_node = (
        db.query(ScienceGraphNode)
        .filter(ScienceGraphNode.node_kind == "crop", ScienceGraphNode.external_id == plant_id)
        .first()
    )
    nodes: List[Dict[str, Any]] = []
    edges: List[Dict[str, Any]] = []
    if crop_node is not None:
        incident = (
            db.query(ScienceGraphEdge)
            .filter(ScienceGraphEdge.to_node_id == crop_node.id,
                    ScienceGraphEdge.relation == _RELATION_CROP)
            .limit(limit).all()
        )
        node_ids = {crop_node.id}
        for e in incident:
            parent = db.query(ScienceGraphNode).get(e.from_node_id)
            if parent is None:
                continue
            node_ids.add(parent.id)
            rec = db.query(ScienceRecord).filter(ScienceRecord.id == parent.record_id).first()
            nodes.append({
                "id": parent.id, "kind": parent.node_kind, "label": parent.label,
                "data_status": parent.data_status,
                "year": (rec.year if rec else None),
                "doi": (rec.doi if rec else None),
                "url": (rec.url if rec else None),
                "completeness": (rec.completeness if rec else None),
            })
            edges.append({"from": parent.id, "to": crop_node.id, "relation": e.relation,
                          "weight": e.weight})
    nodes.append({
        "id": crop_node.id if crop_node else f"crop:{plant_id}",
        "kind": "crop",
        "label": plant.name_en or plant.name_fr or plant.scientific_name,
        "data_status": "ESTIMATED",
        "scientific_name": plant.scientific_name,
    })
    return {
        "found": True,
        "crop": {"id": plant.id, "name": plant.name_en, "scientific_name": plant.scientific_name,
                 "family": plant.family, "type": plant.type},
        "nodes": nodes,
        "edges": edges,
        "disclaimer": "Graph links are retrieval associations (name overlap), not evidence of scientific validation.",
    }
