"""Mission 2 — Deployment readiness probe.

Aggregates non-secret operational facts: database dialect/connectivity, storage backend
health, Alembic head, frontend build artifact, and the configuration status of every
external integration. Each external gate keeps its honest label:
- ``CONFIGURED``: credentials/settings are present (live upstream reachability still unknown);
- ``UNAVAILABLE``: not configured in this environment;
- ``REAL``: local health check actually succeeded;
- ``ESTIMATED``: default/reference behavior in use.

No secret value, token or URL credential is returned.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings

REPO_ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIST = REPO_ROOT / "frontend" / "dist" / "index.html"


def _db_check(db: Session) -> Dict[str, Any]:
    dialect = db.bind.dialect.name if db.bind else "unknown"
    try:
        db.execute(text("SELECT 1"))
        connected = True
    except Exception as exc:  # pragma: no cover - operational guard
        connected = False
        error = f"{type(exc).__name__}: {exc}"
    else:
        error = None

    if dialect.startswith("postgres"):
        status = "REAL" if connected else "UNAVAILABLE"
        note = "Managed PostgreSQL connection responded to SELECT 1."
    else:
        status = "ESTIMATED" if connected else "UNAVAILABLE"
        note = (
            "SQLite local/test engine; production must switch DATABASE_URL to PostgreSQL/PostGIS. "
            "psycopg2 driver and Alembic chain are ready for that switch."
        )
    return {
        "status": status,
        "dialect": dialect,
        "connected": connected,
        "error": error,
        "note": note,
    }


def _storage_check() -> Dict[str, Any]:
    mode = (settings.STORAGE_BACKEND or "local").strip().lower()
    if mode == "s3":
        configured = bool(settings.S3_BUCKET and settings.S3_ACCESS_KEY and settings.S3_SECRET_KEY)
        return {
            "status": "CONFIGURED" if configured else "UNAVAILABLE",
            "backend": "s3",
            "bucket_configured": bool(settings.S3_BUCKET),
            "credentials_configured": bool(settings.S3_ACCESS_KEY and settings.S3_SECRET_KEY),
            "note": "S3/MinIO client is implemented; live bucket connectivity is verified at request time when configured.",
        }
    try:
        from app.storage import get_storage_backend

        backend = get_storage_backend("uploads")
        probe_key = ".readiness/probe.bin"
        backend.put_bytes(probe_key, b"terralux-readiness", content_type="application/octet-stream")
        ok = backend.exists(probe_key) and backend.get_bytes(probe_key) == b"terralux-readiness"
        backend.delete(probe_key)
        return {
            "status": "REAL" if ok else "UNAVAILABLE",
            "backend": "local",
            "writable": ok,
            "note": "Local disk backend passed a write/read/delete probe; durable production object storage requires S3/MinIO configuration.",
        }
    except Exception as exc:  # pragma: no cover - operational guard
        return {
            "status": "UNAVAILABLE",
            "backend": mode,
            "writable": False,
            "error": f"{type(exc).__name__}: {exc}",
            "note": "Local storage probe failed.",
        }


def _migration_check() -> Dict[str, Any]:
    try:
        from alembic.config import Config
        from alembic.script import ScriptDirectory

        cfg = Config(str(REPO_ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(REPO_ROOT / "migrations"))
        script_dir = ScriptDirectory.from_config(cfg)
        heads = script_dir.get_heads()
        expected_head = "0008_science_infrastructure"
        return {
            "status": "REAL" if heads else "UNAVAILABLE",
            "heads": heads,
            "expected_head": expected_head,
            "chain_complete": heads == [expected_head],
        }
    except Exception as exc:  # pragma: no cover
        return {"status": "UNAVAILABLE", "error": f"{type(exc).__name__}: {exc}"}


def _external_gates() -> List[Dict[str, Any]]:
    gates: List[Dict[str, Any]] = []

    cdse_configured = bool(settings.CDSE_CLIENT_ID and settings.CDSE_CLIENT_SECRET)
    gates.append({
        "key": "cdse_sentinel2",
        "label": "Copernicus Data Space Ecosystem (Sentinel-2 L2A)",
        "status": "CONFIGURED" if cdse_configured else "UNAVAILABLE",
        "required_settings": ["CDSE_CLIENT_ID", "CDSE_CLIENT_SECRET"],
        "note": "OAuth2 token, STAC discovery and Process API connectors implemented; no live pixels without credentials.",
    })

    try:
        from app.leaf_diagnosis import get_model_status

        vision = get_model_status()
        vision_ready = vision.get("status") != "not_deployed" and bool(vision.get("backend"))
        gates.append({
            "key": "leaf_vision_onnx",
            "label": "ONNX leaf-disease vision model",
            "status": "CONFIGURED" if vision_ready else "UNAVAILABLE",
            "required_settings": ["LEAF_MODEL_PATH", "LEAF_MODEL_MANIFEST_PATH"],
            "detail": {"status": vision.get("status"), "validated_classes": vision.get("validated_classes", [])},
            "note": "Image QA heuristics active; disease predictions are refused until a validated ONNX artifact exists.",
        })
    except Exception as exc:  # pragma: no cover
        gates.append({"key": "leaf_vision_onnx", "status": "UNAVAILABLE",
                      "error": f"{type(exc).__name__}: {exc}"})

    gates.append({
        "key": "tavily_web_search",
        "label": "Tavily web retrieval for RAG",
        "status": "CONFIGURED" if bool(settings.TAVILY_API_KEY) else "UNAVAILABLE",
        "required_settings": ["TAVILY_API_KEY"],
        "note": "Curated local RAG corpus works offline; live web grounding requires the key.",
    })
    gates.append({
        "key": "live_market_prices",
        "label": "Live commodity price adapter",
        "status": "CONFIGURED" if bool(os.getenv("MARKET_API_BASE_URL")) else "UNAVAILABLE",
        "required_settings": ["MARKET_API_BASE_URL", "MARKET_API_KEY"],
        "note": "Without a provider, the adapter returns the documented ESTIMATED reference band rather than a live price.",
    })
    try:
        from app.eo.connectors.s1_radar import describe_s1_readiness

        s1 = describe_s1_readiness()
        gates.append({
            "key": "sentinel1_sar",
            "label": "Sentinel-1 SAR backscatter processing",
            "status": "CONFIGURED" if s1.get("configured") else "UNAVAILABLE",
            "required_settings": ["CDSE_CLIENT_ID", "CDSE_CLIENT_SECRET", "SNAP/RTC processor", "calibration geometry"],
            "detail": {"sar_ready": s1.get("sar_ready"), "blockers": s1.get("blockers", [])},
            "note": "Readiness metadata only; no SAR scene is downloaded or geocoded in this environment.",
        })
    except Exception as exc:  # pragma: no cover
        gates.append({"key": "sentinel1_sar", "status": "UNAVAILABLE",
                      "error": f"{type(exc).__name__}: {exc}"})
    gates.append({
        "key": "biodiversity_registries",
        "label": "GBIF occurrences, CITES listings and WDPA protected areas",
        "status": "UNAVAILABLE",
        "required_settings": ["public registry endpoints or keys when rate limits require them"],
        "note": "The local invasive checklist remains an ESTIMATED advisory; external biodiversity records are not connected.",
    })
    gates.append({
        "key": "durable_object_storage",
        "label": "S3/MinIO durable object storage",
        "status": "CONFIGURED" if settings.STORAGE_BACKEND == "s3" else "UNAVAILABLE",
        "required_settings": ["STORAGE_BACKEND=s3", "S3_BUCKET", "S3_ACCESS_KEY", "S3_SECRET_KEY"],
        "note": "Local backend passes health checks; raster assets and upload durability depend on S3 in production.",
    })
    return gates


def collect_readiness(db: Session) -> Dict[str, Any]:
    db_check = _db_check(db)
    storage_check = _storage_check()
    migration_check = _migration_check()
    gates = _external_gates()
    external_ready = sum(1 for g in gates if g["status"] == "CONFIGURED")

    return {
        "application": {
            "name": settings.PROJECT_NAME,
            "version": settings.VERSION,
            "environment": settings.ENVIRONMENT,
            "revision": os.getenv("RENDER_GIT_COMMIT"),
            "jwt_production_enforced": settings.ENVIRONMENT.lower() in {"production", "prod"},
            "cors_origin_count": len(settings.CORS_ORIGINS),
        },
        "database": db_check,
        "storage": storage_check,
        "migrations": migration_check,
        "frontend_build": {
            "status": "REAL" if FRONTEND_DIST.exists() else "UNAVAILABLE",
            "dist_index_exists": FRONTEND_DIST.exists(),
            "note": "Run `npm run build` in frontend/; Dockerfile builds the SPA during image creation.",
        },
        "external_gates": gates,
        "summary": {
            "configured_external_gates": external_ready,
            "total_external_gates": len(gates),
            "local_core_ready": db_check["connected"] and storage_check.get("writable", False),
            "overall_status": (
                "READY_LOCAL_CORE"
                if db_check["connected"] and storage_check.get("writable", False)
                else "NOT_READY"
            ),
        },
    }
