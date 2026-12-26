"""Public read-only journey API (no authentication).

Serves the cinematic `/journey` experience. Every endpoint composes existing
services; failed upstream calls degrade to explicit UNAVAILABLE payloads rather
than HTTP 500s so the public tour remains navigable.
"""
from __future__ import annotations

import logging
import time
from typing import Any, Dict

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.journey import service as journey_service

logger = logging.getLogger("terralux.journey.api")

router = APIRouter(prefix="/journey", tags=["Public Scientific Journey"])


def _safe(fn, db: Session, *args) -> Dict[str, Any]:
    try:
        return fn(db, *args)
    except Exception as exc:  # pragma: no cover - defensive public boundary
        logger.exception("Journey endpoint failure: %s", exc)
        return {
            "data_status": "UNAVAILABLE",
            "error": f"{type(exc).__name__}: service degraded",
            "provenance": [],
        }


@router.get("/context")
def journey_context(db: Session = Depends(get_db)) -> Dict[str, Any]:
    return _safe(journey_service.get_context, db)


@router.get("/climate")
def journey_climate(db: Session = Depends(get_db)) -> Dict[str, Any]:
    parcel = journey_service.select_demo_parcel(db)
    return _safe(journey_service.get_climate, db, parcel)


@router.get("/soil")
def journey_soil(db: Session = Depends(get_db)) -> Dict[str, Any]:
    parcel = journey_service.select_demo_parcel(db)
    return _safe(journey_service.get_soil, db, parcel)


@router.get("/recommendation")
def journey_recommendation(db: Session = Depends(get_db)) -> Dict[str, Any]:
    parcel = journey_service.select_demo_parcel(db)
    return _safe(journey_service.get_recommendation, db, parcel)


@router.get("/farm")
def journey_farm(db: Session = Depends(get_db)) -> Dict[str, Any]:
    parcel = journey_service.select_demo_parcel(db)
    return _safe(journey_service.get_farm, db, parcel)


@router.get("/growth")
def journey_growth(db: Session = Depends(get_db)) -> Dict[str, Any]:
    parcel = journey_service.select_demo_parcel(db)
    return _safe(journey_service.get_growth, db, parcel)


@router.get("/market")
def journey_market(db: Session = Depends(get_db)) -> Dict[str, Any]:
    parcel = journey_service.select_demo_parcel(db)
    return _safe(journey_service.get_market, db, parcel)


_FILM_CACHE: Dict[str, Any] = {"at": 0.0, "payload": None}
_FILM_CACHE_TTL_S = 300


@router.get("/film")
def journey_film(db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Single cinematic composition payload: one parcel identity, the ordered
    automatic scene list, backend→3D bindings and an honest source inventory.

    Successful compositions are cached in-process for five minutes because the
    upstream science services can be slow to seed; degraded responses are not
    cached so a recovering upstream can replace them on the next request.
    """
    now = time.time()
    cached = _FILM_CACHE["payload"]
    if cached and now - float(_FILM_CACHE["at"]) < _FILM_CACHE_TTL_S:
        return cached
    from app.journey.film import build_film
    payload = _safe(build_film, db)
    if payload.get("data_status") != "UNAVAILABLE":
        _FILM_CACHE["payload"] = payload
        _FILM_CACHE["at"] = now
    return payload
