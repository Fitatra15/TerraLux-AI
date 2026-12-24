"""Mission 1.8 — Environmental Intelligence.

Temporal land-cover monitoring built only on persisted REAL Sentinel-2 NDVI observations.
Biomass and land-cover-class inferences are explicitly ESTIMATED; there are no carbon-credit,
baseline-certification or verified-removal claims. Legal protected-area status requires an
external registry (WDPA/CITES/GBIF) that is not connected in this deployment.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models import EOObservation, Parcel

# Curated invasive / undesirable checklist for the pilot region (ESTIMATED reference list).
INVASIVE_CHECKLIST: List[Dict[str, Any]] = [
    {
        "scientific_name": "Lantana camara",
        "common_name": "Lantana / wild sage",
        "region": "MDG",
        "category": "invasive_shrub",
        "note": "Smothers native regeneration; remove before seeding native multispecies plots.",
    },
    {
        "scientific_name": "Psidium cattleianum",
        "common_name": "Strawberry guava / goyave fraise",
        "region": "MDG",
        "category": "invasive_tree",
        "note": "Bird-dispersed; suppress in riparian buffers and reserve edges.",
    },
    {
        "scientific_name": "Imperata cylindrica",
        "common_name": "Cogon grass",
        "region": "MDG",
        "category": "invasive_grass",
        "note": "Fire-prone dense sward; plough under before perennial establishment.",
    },
    {
        "scientific_name": "Mimosa diplotricha",
        "common_name": "Giant sensitive plant",
        "region": "MDG",
        "category": "invasive_legume_vine",
        "note": "Smothers young shrubs; monitor edge plots annually.",
    },
]

PROTECTED_ADVISORY = {
    "habitats": [
        "Riparian buffer along permanent watercourses",
        "Steep slopes (above ~25% incline) for erosion control",
        "Known remnant native forest fragments",
    ],
    "legal_status": (
        "Legal protected-area status and CITES listing verification require external "
        "registries (WDPA, CITES Checklist, GBIF); none are connected here. Do not infer "
        "legal protection from this checklist."
    ),
}

# NDVI cover-class decision rules (ESTIMATED inference rule, not a classified land-cover map).
COVER_RULES = [
    (0.60, "Dense perennial / woody cover (rule estimate)"),
    (0.35, "Open mixed herbaceous / crop cover (rule estimate)"),
    (-1.0, "Sparse or bare soil / sparse herbaceous (rule estimate)"),
]

DECLINE_DELTA = -0.15
GREENING_DELTA = 0.12


def _real_ndvi_rows(parcel_id: str, db: Session) -> List[EOObservation]:
    return (
        db.query(EOObservation)
        .filter(
            EOObservation.parcel_id == parcel_id,
            EOObservation.index_name == "NDVI",
            EOObservation.data_status == "REAL",
        )
        .order_by(EOObservation.acquired_at.desc())
        .all()
    )


def land_cover_baseline(parcel: Parcel, db: Session) -> Dict[str, Any]:
    rows = _real_ndvi_rows(parcel.id, db)
    if not rows:
        return {
            "data_status": "UNAVAILABLE",
            "observation_count": 0,
            "latest": None,
            "cover_class": None,
            "cover_class_status": "UNAVAILABLE",
            "note": "No REAL Sentinel-2 NDVI acquisition persisted; land-cover baseline withheld.",
            "provenance": [{
                "component": "land_cover_baseline", "data_status": "UNAVAILABLE",
                "source": "eo_observations table (empty for this parcel)",
            }],
        }
    latest = rows[0]
    ndvi = float(latest.mean_val or 0.0)
    label = next(text for threshold, text in COVER_RULES if ndvi >= threshold)
    return {
        "data_status": "REAL",
        "observation_count": len(rows),
        "latest": {
            "scene_id": latest.scene_id,
            "acquired_at": latest.acquired_at.isoformat() if latest.acquired_at else None,
            "ndvi_mean": round(ndvi, 4),
            "quality_status": latest.quality_status,
        },
        "ndvi_mean": round(ndvi, 4),
        "cover_class": label,
        "cover_class_status": "ESTIMATED",
        "note": "Class label follows a simple NDVI threshold rule; it replaces neither a WorldCover map nor a field survey.",
        "provenance": [{
            "component": "latest_ndvi", "data_status": "REAL",
            "source": latest.scene_id, "acquired_at": latest.acquired_at.isoformat() if latest.acquired_at else None,
        }, {
            "component": "cover_class_rule", "data_status": "ESTIMATED",
            "source": "internal NDVI threshold rule (0.35 / 0.60)",
        }],
    }


def ndvi_change_alerts(parcel: Parcel, db: Session) -> Dict[str, Any]:
    rows = _real_ndvi_rows(parcel.id, db)
    if len(rows) < 2:
        return {
            "data_status": "UNAVAILABLE",
            "alerts": [],
            "note": "At least two REAL NDVI acquisitions are required for temporal change detection.",
        }
    latest, previous = rows[0], rows[1]
    delta = (latest.mean_val or 0.0) - (previous.mean_val or 0.0)
    days = None
    if latest.acquired_at and previous.acquired_at:
        days = max(1, (latest.acquired_at - previous.acquired_at).days)
    slope_per_30d = (delta / days * 30.0) if days else None
    alerts: List[Dict[str, Any]] = []
    if delta <= DECLINE_DELTA:
        alerts.append({
            "type": "ndvi_decline",
            "severity": "high" if delta <= -0.25 else "medium",
            "delta_ndvi": round(delta, 4),
            "from_scene": previous.scene_id,
            "to_scene": latest.scene_id,
            "recommendation": "Inspect for stress, disturbance or land-cover change; compare with SCL quality before any land-use decision.",
            "data_status": "REAL",
        })
    elif delta >= GREENING_DELTA:
        alerts.append({
            "type": "ndvi_greening",
            "severity": "low",
            "delta_ndvi": round(delta, 4),
            "from_scene": previous.scene_id,
            "to_scene": latest.scene_id,
            "recommendation": "Positive NDVI trend; continue monitoring against cloud-free scenes.",
            "data_status": "REAL",
        })
    return {
        "data_status": "REAL",
        "observation_count": len(rows),
        "latest_scene": latest.scene_id,
        "previous_scene": previous.scene_id,
        "delta_ndvi": round(delta, 4),
        "slope_ndvi_per_30d": round(slope_per_30d, 5) if slope_per_30d is not None else None,
        "alerts": alerts,
        "provenance": [{
            "component": "ndvi_change", "data_status": "REAL",
            "source": f"{previous.scene_id} -> {latest.scene_id}",
        }],
    }


def species_checklist(country: str = "MDG") -> Dict[str, Any]:
    items = [s for s in INVASIVE_CHECKLIST if s["region"] == country]
    return {
        "data_status": "ESTIMATED",
        "country": country,
        "invasive_species": items,
        "protected_advisory": PROTECTED_ADVISORY,
        "external_registry_status": "UNAVAILABLE",
        "external_note": (
            "GBIF occurrence records, CITES species listings and WDPA protected boundaries are "
            "not connected. This checklist is a local agronomic advisory, not a biodiversity audit."
        ),
    }


def biomass_estimate(parcel: Parcel, baseline: Dict[str, Any]) -> Dict[str, Any]:
    area_ha = float(getattr(parcel, "area_ha") or 0.0)
    if baseline.get("data_status") == "REAL":
        ndvi = float(baseline.get("ndvi_mean") or 0.0)
        ndvi_status = "REAL"
    else:
        ndvi = 0.45
        ndvi_status = "UNAVAILABLE"
    # Generic pantropical proxy rule (ESTIMATED): AGB ~ 8 + 35*NDVI t/ha; 0.45 t C per t dry biomass.
    agb_t_ha = 8.0 + 35.0 * ndvi
    agb_t = agb_t_ha * area_ha
    co2e_t = agb_t * 0.45 * 3.67
    return {
        "data_status": "ESTIMATED",
        "area_ha": area_ha,
        "baseline_ndvi_status": ndvi_status,
        "baseline_ndvi": round(ndvi, 4),
        "above_ground_biomass_t_ha": round(agb_t_ha, 2),
        "above_ground_biomass_t": round(agb_t, 2),
        "co2e_tonnes_equivalent_estimate": round(co2e_t, 2),
        "uncertainty_band_pct": 60,
        "disclaimer": (
            "Indicative proxy biomass only. It is NOT a certified carbon stock, does not support "
            "carbon-credit issuance, and excludes below-ground biomass, mortality and harvest losses. "
            "Any VCS, Plan Vivo or REDD+ verification requires an external third-party standard, "
            "field plot measurements and permanent plot monitoring."
        ),
        "provenance": [{
            "component": "biomass_proxy", "data_status": "ESTIMATED",
            "source": "generic NDVI proxy rule; not a field inventory",
        }],
    }


def monitoring_dossier(parcel: Parcel, db: Session) -> Dict[str, Any]:
    baseline = land_cover_baseline(parcel, db)
    changes = ndvi_change_alerts(parcel, db)
    checklist = species_checklist(parcel.country or "MDG")
    biomass = biomass_estimate(parcel, baseline)

    statuses = {baseline["data_status"], changes["data_status"], checklist["data_status"], biomass["data_status"]}
    conclusion_status = "REAL" if "REAL" in statuses else "UNAVAILABLE"

    provenance: List[Dict[str, Any]] = []
    provenance.extend(baseline.get("provenance", []))
    provenance.extend(changes.get("provenance", []))
    provenance.extend(biomass.get("provenance", []))

    return {
        "parcel_id": parcel.id,
        "conclusion_status": conclusion_status,
        "land_cover": baseline,
        "ndvi_changes": changes,
        "species": checklist,
        "biomass": biomass,
        "disclaimers": [
            "No carbon-credit certification, verified removal claim, or legal protected-area designation is produced here.",
            checklist["external_note"],
            biomass["disclaimer"],
        ],
        "provenance": provenance,
    }
