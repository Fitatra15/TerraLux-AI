"""Mission 1.1-D — Persistent Sentinel-2 time-series assembly over scalar observations.

Honesty contract:
- A series is built ONLY from persisted ``EOObservation`` rows (REAL acquisitions).
- When no REAL observations exist the endpoint returns ``data_status=UNAVAILABLE``
  with an empty ``series``; no illustrative, interpolated, or synthetic curve is emitted.
- Trend statistics are computed on observed means; a slope above the change-detection
  threshold surfaces an *alert candidate* (see ``app.eo.change``), not a certified
  vegetation loss/gain event.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import numpy as np
from sqlalchemy.orm import Session

from app.eo.change import compare_observations
from app.models import EOObservation
from app.provenance import DataStatus, build_provenance

logger = logging.getLogger("terralux.eo.timeseries")

SLOPE_ALERT_ABS = 0.03  # index-units per 10 acquisitions, descriptive only


def _iso(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.replace(tzinfo=timezone.utc).isoformat() if value.tzinfo is None else value.isoformat()
    return str(value)


def _point(row: EOObservation) -> Dict[str, Any]:
    return {
        "observation_id": str(row.id),
        "scene_id": row.scene_id,
        "date": _iso(row.acquired_at),
        "mean": row.mean_val,
        "median": row.median_val,
        "std": row.std_val,
        "min": row.min_val,
        "max": row.max_val,
        "valid_pixel_ratio": row.valid_pixel_ratio,
        "scene_cloud_cover_pct": row.scene_cloud_cover_pct,
        "parcel_cloud_shadow_ratio": row.parcel_cloud_shadow_ratio,
        "quality_status": row.quality_status,
        "data_status": row.data_status,
    }


def build_parcel_timeseries(
    db: Session,
    parcel_id: str,
    index_name: Optional[str] = None,
    limit_per_index: int = 60,
) -> Dict[str, Any]:
    """Assemble REAL scalar time series for one owned parcel.

    Returns a payload with per-index series, a descriptive trend, consecutive-pair
    alert candidates, and full provenance. ``data_status`` is REAL only when at least
    one REAL observation exists; otherwise UNAVAILABLE.
    """
    query = (
        db.query(EOObservation)
        .filter(EOObservation.parcel_id == parcel_id)
        .order_by(EOObservation.acquired_at.asc())
    )
    if index_name:
        query = query.filter(EOObservation.index_name == index_name.strip().upper())

    rows: List[EOObservation] = query.all()
    real_rows = [r for r in rows if r.data_status == "REAL"]

    by_index: Dict[str, List[EOObservation]] = {}
    for row in real_rows:
        by_index.setdefault(row.index_name, []).append(row)

    series: List[Dict[str, Any]] = []
    trend_alerts: List[Dict[str, Any]] = []

    for idx_name, idx_rows in sorted(by_index.items()):
        points = [_point(r) for r in idx_rows[-limit_per_index:]]
        means = [p["mean"] for p in points if p["mean"] is not None]

        slope_per_point: Optional[float] = None
        direction = "INSUFFICIENT_DATA"
        if len(means) >= 2:
            x = np.arange(len(means), dtype=float)
            slope = float(np.polyfit(x, np.asarray(means, dtype=float), 1)[0])
            slope_per_point = round(slope, 5)
            if slope > SLOPE_ALERT_ABS:
                direction = "IMPROVING"
            elif slope < -SLOPE_ALERT_ABS:
                direction = "DECLINING"
            else:
                direction = "STABLE"

        # Consecutive-pair change candidates (scalar eligibility enforced in change.py)
        for older, newer in zip(idx_rows, idx_rows[1:]):
            comparison = compare_observations(older, newer)
            if comparison.get("alert_candidate"):
                trend_alerts.append(
                    {
                        "index_name": idx_name,
                        "comparison_status": comparison["comparison_status"],
                        "older_observation_id": comparison["older"]["observation_id"],
                        "newer_observation_id": comparison["newer"]["observation_id"],
                        "delta_mean": comparison["delta_mean"],
                        "gap_days": comparison["gap_days"],
                        "reasons": comparison.get("reasons", []),
                    }
                )

        series.append(
            {
                "index_name": idx_name,
                "observation_count": len(points),
                "direction": direction,
                "slope_per_point": slope_per_point,
                "points": points,
            }
        )

    has_real = len(real_rows) > 0
    status = DataStatus.REAL if has_real else DataStatus.UNAVAILABLE

    provenance = build_provenance(
        source="TerraLux EO scalar time-series engine (persisted Sentinel-2 observations)",
        status=status,
        method="persisted_scalar_index_series_with_linear_descriptive_trend",
        resolution="Parcel-level 10 m / 20 m scalar aggregates",
        geographic_coverage="Owned parcel polygon (EPSG:4326)",
        uncertainty=(
            "Trend is descriptive; it smooths local heterogeneity and requires field inspection "
            "or pixel-level change masks before issuing verified agronomic action."
            if has_real
            else "No REAL Sentinel-2 observations are persisted for this parcel yet; series unavailable."
        ),
        limitations=[
            "Only scalar mean/median/std statistics are stored; rasters live in object storage once configured.",
            "No interpolation between cloudy or missing acquisitions; gaps remain visible in points.",
            "Alert candidates are thresholds, not confirmed stress events.",
        ],
        model_or_method_version="eo-timeseries-v1.0",
        reproducibility={
            "indices": sorted(by_index.keys()),
            "real_observation_count": len(real_rows),
            "slope_alert_threshold_per_point": SLOPE_ALERT_ABS,
        },
    )

    return {
        "parcel_id": str(parcel_id),
        "data_status": status.value,
        "series_available": has_real,
        "series": series,
        "trend_alerts": trend_alerts,
        "message": (
            f"Assembled {len(real_rows)} REAL scalar observation(s) across {len(series)} index(es)."
            if has_real
            else "No REAL satellite observations yet. Run a CDSE acquisition (requires CDSE credentials) before viewing the time series."
        ),
        "provenance": provenance.model_dump(),
    }
