"""Mission 1.1-E — Temporal Change Detection over scalar EO observations.

Scope and honesty contract:
- This module compares **persisted scalar observations** (mean/median/spread,
  coverage and provenance metadata) of two valid Sentinel-2 L2A records for the
  same parcel and index.
- It does **not** perform pixel-level raster differencing. Pixel-level change
  masks require acquired band rasters (Mission 1.1-C/F) and remain unavailable
  until CDSE acquisition and durable raster storage are configured.
- No change signal is emitted unless both observations carry ``data_status=REAL``,
  ``quality_status=VALID`` and a minimum valid-pixel ratio.

Reference thresholds (Mission blueprint 1.1-E, scalar operational adaptation):
- valid_pixel_ratio >= 0.60 on both scenes
- parcel cloud/shadow ratio <= 0.30 on both scenes
- geometry_hash identical (same parcel mask between dates)
- absolute mean-index change >= 0.15 is surfaced as an alert candidate; the
  blueprint's pixel-area criterion (>=25 % pixels changed) cannot be evaluated
  from scalars and is reported as an open limitation.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.provenance import DataStatus, build_provenance

logger = logging.getLogger("terralux.eo.change")

CHANGE_MIN_VALID_PIXEL_RATIO = 0.60
CHANGE_MAX_CLOUD_SHADOW_RATIO = 0.30
CHANGE_MEAN_DELTA_ALERT = 0.15
CHANGE_SPREAD_DELTA_ALERT = 0.20

_COMPARABLE_QUALITY = {"VALID"}


def _value(row: Any, key: str, default: Any = None) -> Any:
    """Read a field from an ORM instance or a plain mapping."""
    if row is None:
        return default
    if isinstance(row, dict):
        return row.get(key, default)
    return getattr(row, key, default)


def _iso(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.replace(tzinfo=timezone.utc).isoformat() if value.tzinfo is None else value.isoformat()
    return str(value)


def compare_observations(older: Any, newer: Any) -> Dict[str, Any]:
    """Compare two EOObservation records (ORM rows or serialised dicts).

    Returns a stable dictionary with ``comparison_status`` one of:
    - ``COMPARED_REAL`` : both records passed validity gates; scalar delta computed.
    - ``NOT_COMPARABLE`` : records exist but fail eligibility; reasons list populated.
    - ``UNAVAILABLE`` : no valid records supplied.
    """
    reasons: List[str] = []
    if older is None or newer is None:
        unavailable_provenance = build_provenance(
            source="TerraLux EO change engine (scalar observations)",
            status=DataStatus.UNAVAILABLE,
            method="scalar_temporal_delta",
            uncertainty="No persisted observations available to compare.",
            limitations=[
                "Pixel-level differencing is not implemented; only scalar index statistics are compared.",
            ],
        )
        return {
            "comparison_status": "UNAVAILABLE",
            "eligible": False,
            "reasons": ["Both observations must be supplied to run a temporal comparison."],
            "provenance": unavailable_provenance.model_dump(),
        }

    # Order chronologically regardless of input order.
    older_dt = _value(older, "acquired_at")
    newer_dt = _value(newer, "acquired_at")
    if older_dt and newer_dt and newer_dt < older_dt:
        older, newer = newer, older
        older_dt, newer_dt = newer_dt, older_dt

    index_old = _value(older, "index_name")
    index_new = _value(newer, "index_name")
    if index_old != index_new:
        reasons.append(f"Index mismatch: {index_old!r} vs {index_new!r}. Compare two records of the same index.")

    if _value(older, "data_status") != "REAL" or _value(newer, "data_status") != "REAL":
        reasons.append("Both observations must carry data_status=REAL; SIMULATED/UNAVAILABLE records are not compared.")

    for label, row in (("older", older), ("newer", newer)):
        if _value(row, "quality_status") not in _COMPARABLE_QUALITY:
            reasons.append(f"{label.title()} observation quality_status={_value(row, 'quality_status')!r}; expected VALID.")
        ratio = _value(row, "valid_pixel_ratio")
        if ratio is None or ratio < CHANGE_MIN_VALID_PIXEL_RATIO:
            reasons.append(
                f"{label.title()} observation valid_pixel_ratio={ratio!r}; required >= {CHANGE_MIN_VALID_PIXEL_RATIO:.2f}."
            )
        cloud = _value(row, "parcel_cloud_shadow_ratio")
        if cloud is not None and cloud > CHANGE_MAX_CLOUD_SHADOW_RATIO:
            reasons.append(
                f"{label.title()} parcel cloud/shadow ratio={cloud:.3f}; allowed <= {CHANGE_MAX_CLOUD_SHADOW_RATIO:.2f}."
            )

    if _value(older, "geometry_hash") != _value(newer, "geometry_hash"):
        reasons.append("geometry_hash differs; the parcel mask changed between acquisitions and scalar deltas are not comparable.")

    eligible = not reasons

    older_mean = _value(older, "mean_val")
    newer_mean = _value(newer, "mean_val")
    older_median = _value(older, "median_val")
    newer_median = _value(newer, "median_val")
    older_spread = None
    newer_spread = None
    if _value(older, "p90_val") is not None and _value(older, "p10_val") is not None:
        older_spread = _value(older, "p90_val") - _value(older, "p10_val")
    if _value(newer, "p90_val") is not None and _value(newer, "p10_val") is not None:
        newer_spread = _value(newer, "p90_val") - _value(newer, "p10_val")

    delta_mean = (newer_mean - older_mean) if (older_mean is not None and newer_mean is not None) else None
    delta_median = (newer_median - older_median) if (older_median is not None and newer_median is not None) else None
    delta_spread = (newer_spread - older_spread) if (older_spread is not None and newer_spread is not None) else None

    gap_days = None
    if isinstance(older_dt, datetime) and isinstance(newer_dt, datetime):
        gap_days = (newer_dt - older_dt).days
    elif older_dt and newer_dt:
        try:
            gap_days = (
                datetime.fromisoformat(str(newer_dt).replace("Z", "+00:00"))
                - datetime.fromisoformat(str(older_dt).replace("Z", "+00:00"))
            ).days
        except ValueError:
            gap_days = None

    alert_candidate = False
    if eligible and delta_mean is not None and abs(delta_mean) >= CHANGE_MEAN_DELTA_ALERT:
        alert_candidate = True

    provenance = build_provenance(
        source="TerraLux EO change engine (scalar observations)",
        status=DataStatus.REAL if eligible else DataStatus.UNAVAILABLE,
        method="scalar_temporal_delta",
        acquired_at=_iso(newer_dt),
        resolution="10 m native Sentinel-2 L2A (scalar parcel aggregates)",
        geographic_coverage="Parcel polygon mask, EPSG:4326",
        uncertainty=(
            "Scalar mean/median deltas smooth local heterogeneity; field inspection or pixel-level "
            "change masks (1.1-F) are required before issuing a verified agronomic alert."
            if eligible
            else "Comparison blocked by validity gates; no change signal was computed or asserted."
        ),
        limitations=[
            "No pixel raster differencing; the blueprint >=25%-changed-pixel criterion cannot be evaluated from scalars.",
            "Small parcels (<0.2 ha) and cloudy acquisitions remain unreliable regardless of scalar delta.",
            "A delta above threshold is an alert candidate, not a confirmed vegetation loss or gain.",
        ],
        model_or_method_version="eo-change-scalar-v1.0",
        reproducibility={
            "older_observation_id": _value(older, "id"),
            "newer_observation_id": _value(newer, "id"),
            "index_name": index_old if index_old == index_new else None,
            "thresholds": {
                "min_valid_pixel_ratio": CHANGE_MIN_VALID_PIXEL_RATIO,
                "max_cloud_shadow_ratio": CHANGE_MAX_CLOUD_SHADOW_RATIO,
                "mean_delta_alert": CHANGE_MEAN_DELTA_ALERT,
            },
        },
    )

    return {
        "comparison_status": "COMPARED_REAL" if eligible else "NOT_COMPARABLE",
        "eligible": eligible,
        "alert_candidate": alert_candidate,
        "index_name": index_old if index_old == index_new else None,
        "older": {
            "observation_id": _value(older, "id"),
            "scene_id": _value(older, "scene_id"),
            "acquired_at": _iso(older_dt),
            "mean": older_mean,
            "median": older_median,
            "spread_p10_p90": older_spread,
        },
        "newer": {
            "observation_id": _value(newer, "id"),
            "scene_id": _value(newer, "scene_id"),
            "acquired_at": _iso(newer_dt),
            "mean": newer_mean,
            "median": newer_median,
            "spread_p10_p90": newer_spread,
        },
        "gap_days": gap_days,
        "delta_mean": delta_mean,
        "delta_median": delta_median,
        "delta_spread_p10_p90": delta_spread,
        "reasons": reasons,
        "provenance": provenance.model_dump(),
    }
