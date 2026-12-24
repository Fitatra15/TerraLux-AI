"""Mission 1.9 — Rules-v3 recommendation backtest.

Reuses the curated GroundTruth rows but evaluates the rules-v3 explainable service (not the
legacy engine). Ephemeral parcel objects carry only coordinates/country; the actual crop id is
never supplied to the recommender. Metrics are numeric only when records exist; an empty
ground-truth set yields an explicit UNAVAILABLE result instead of fabricated accuracy.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

import backtest as legacy_backtest


def _transient_parcel(gt) -> Any:
    class _Parcel:
        id = None
        latitude = gt.latitude
        longitude = gt.longitude
        country = gt.country
        region = gt.region
        area_ha = 1.0

    return _Parcel()


def run_rules_v3_backtest(db: Session) -> Dict[str, Any]:
    from app.agronomy_service import recommend_crops_v3
    from app.models import GroundTruth, Plant

    legacy_backtest.seed_ground_truth(db)
    records = db.query(GroundTruth).all()
    n_total = len(records)

    if n_total == 0:
        return {
            "status": "UNAVAILABLE",
            "engine_version": "rules-v3",
            "coverage_count": 0,
            "metrics": None,
            "confusion_matrix": {},
            "cases": [],
            "note": "No curated ground-truth records; accuracy metrics withheld.",
        }

    top1_hits = 0
    top3_hits = 0
    reciprocal_ranks: List[float] = []
    confusion: Dict[str, Dict[str, int]] = {}
    cases: List[Dict[str, Any]] = []

    for gt in records:
        actual = gt.actual_crop
        parcel = _transient_parcel(gt)
        result = recommend_crops_v3(parcel, db, limit=3)
        candidates = result.get("candidates", [])

        rank: Optional[int] = None
        for idx, cand in enumerate(candidates, start=1):
            if cand.get("plant_id") == actual.id:
                rank = idx
                break

        if rank == 1:
            top1_hits += 1
            top3_hits += 1
            reciprocal_ranks.append(1.0)
        elif rank in (2, 3):
            top3_hits += 1
            reciprocal_ranks.append(1.0 / rank)
        else:
            reciprocal_ranks.append(0.0)

        actual_family = (actual.family or "unknown")
        top_plant_id = candidates[0].get("plant_id") if candidates else None
        top_plant = db.get(Plant, top_plant_id) if top_plant_id else None
        predicted_family = (top_plant.family if top_plant else None) or "none"
        confusion.setdefault(actual_family, {}).setdefault(predicted_family, 0)
        confusion[actual_family][predicted_family] += 1

        cases.append({
            "country": gt.country,
            "region": gt.region,
            "actual_crop": actual.name_en or actual.name_fr,
            "actual_crop_id": actual.id,
            "rank": rank or ">3",
            "top1": candidates[0].get("name") if candidates else None,
            "matched": rank is not None and rank <= 3,
        })

    metrics = {
        "coverage_count": n_total,
        "top1_count": top1_hits,
        "top3_count": top3_hits,
        "top1_pct": round(100.0 * top1_hits / n_total, 1),
        "top3_pct": round(100.0 * top3_hits / n_total, 1),
        "mrr": round(sum(reciprocal_ranks) / n_total, 4),
    }
    return {
        "status": "REAL",
        "engine_version": result.get("engine_version", "rules-v3"),
        "coverage_count": n_total,
        "metrics": metrics,
        "confusion_matrix": confusion,
        "cases": cases,
        "data_split_note": (
            "Curated seed backtest; a field pilot held-out split (train/val/test with anti-leakage "
            "audits) remains required before any model release claim."
        ),
    }
