"""Axis 4 — 3D crop growth digital-twin API (simulation payloads for the interactive scene)."""
from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth import get_current_user, require_parcel_owner
from app.db import get_db
from app.models import User
from app.digital_twin.growth import compare_scenarios, run_growth_scenario

router = APIRouter(tags=["3D Agricultural Digital Twin — Axis 4"])


@router.post("/parcels/{parcel_id}/twin/growth")
def twin_growth_scenario(parcel_id: str,
                          payload: Dict[str, Any] = Body(default={}),
                          db: Session = Depends(get_db),
                          current_user: User = Depends(get_current_user)):
    parcel = require_parcel_owner(parcel_id, current_user, db)
    if "drought_factor" in payload and not (0.0 <= float(payload["drought_factor"]) <= 1.5):
        raise HTTPException(status_code=400, detail="drought_factor must be between 0.0 and 1.5.")
    if "planting_month" in payload and not (1 <= int(payload["planting_month"]) <= 12):
        raise HTTPException(status_code=400, detail="planting_month must be 1–12.")
    return run_growth_scenario(parcel, db, payload)


@router.post("/parcels/{parcel_id}/twin/growth/compare")
def twin_growth_compare(parcel_id: str,
                         payload: Dict[str, List[Dict[str, Any]]] = Body(default={}),
                         db: Session = Depends(get_db),
                         current_user: User = Depends(get_current_user)):
    parcel = require_parcel_owner(parcel_id, current_user, db)
    scenarios = payload.get("scenarios") or []
    if not isinstance(scenarios, list) or not scenarios:
        raise HTTPException(status_code=400, detail="scenarios must be a non-empty list.")
    if len(scenarios) > 4:
        raise HTTPException(status_code=400, detail="Compare up to 4 scenarios at once.")
    return compare_scenarios(parcel, db, scenarios)
