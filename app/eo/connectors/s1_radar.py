"""Mission 1.1-F — Sentinel-1 SAR connector foundation (honest, non-fabricated).

This module exposes readiness metadata only. It deliberately performs **no**
network call and returns **no** fabricated backscatter values.

Blockers before real SAR processing:
1. ESA SNAP (or `esa-snap` Python bindings) for GRD RTC terrain correction and
   terrain flattening; not installed in the application image.
2. CDSE OAuth2 credentials with Sentinel-1 GRD collection access (same client
   credentials as Sentinel-2, but the Process API graph differs).
3. Durable raster storage (S3/MinIO COG) and PostGIS geometry columns (Mission 0.4).
4. Calibration against field biomass/vegetation reference data; SAR backscatter
   (VV/VH dB) must not be presented as a crop-health diagnosis without validation.

When these prerequisites exist, implement acquisition and RTC processing here;
until then the API reports ``sar_status=UNAVAILABLE`` with the blocker list.
"""
from __future__ import annotations

from typing import Any, Dict, List

from app.provenance import DataStatus, build_provenance

S1_COLLECTION = "sentinel-1-grd"
S1_REQUIRED_BANDS = ["VV", "VH"]

S1_BLOCKERS: List[str] = [
    "SNAP RTC/terrain-flattening processor not installed in the runtime image.",
    "CDSE OAuth2 credentials not configured; Sentinel-1 GRD Process API graph not wired.",
    "No durable COG raster storage (S3/MinIO) and no PostGIS geometry columns yet (Mission 0.4).",
    "No field calibration dataset for VV/VH dB backscatter; values must not be labelled crop health.",
]


def is_s1_configured() -> bool:
    """True only when a future SNAP-backed processor and credentials are present."""
    return False


def describe_s1_readiness() -> Dict[str, Any]:
    """Readiness descriptor consumed by GET /api/eo/status. No network, no numbers."""
    provenance = build_provenance(
        source="Copernicus Sentinel-1 GRD (planned connector)",
        status=DataStatus.UNAVAILABLE,
        method="sar_readiness_metadata_only",
        uncertainty="No SAR acquisition or processing has been executed; this descriptor lists prerequisites.",
        limitations=S1_BLOCKERS,
        model_or_method_version="s1-foundation-v0.1",
    )
    return {
        "collection": S1_COLLECTION,
        "required_bands": S1_REQUIRED_BANDS,
        "sar_ready": False,
        "sar_status": "UNAVAILABLE",
        "configured": is_s1_configured(),
        "blockers": S1_BLOCKERS,
        "provenance": provenance.model_dump(),
    }
