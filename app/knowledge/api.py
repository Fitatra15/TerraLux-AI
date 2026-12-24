"""Axis 4 — Agricultural Knowledge Engine API."""
from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth import get_current_user, require_parcel_owner
from app.db import get_db
from app.models import Plant, User
from app.knowledge.engine import advise_parcel
from app.knowledge.profiles import build_crop_profile, list_crop_profiles

router = APIRouter(tags=["Agricultural Knowledge Engine — Axis 4"])


@router.get("/knowledge/crops")
def knowledge_crop_index(country: str = Query("MDG"),
                         db: Session = Depends(get_db),
                         current_user: User = Depends(get_current_user)):
    return {"crops": list_crop_profiles(db, country=country), "data_status": "ESTIMATED"}


@router.get("/knowledge/crops/{plant_id}")
def knowledge_crop_profile(plant_id: str,
                           country: str = Query("MDG"),
                           db: Session = Depends(get_db),
                           current_user: User = Depends(get_current_user)):
    plant = db.query(Plant).filter(Plant.id == plant_id).first()
    if plant is None:
        raise HTTPException(status_code=404, detail="Crop not found in the local catalog.")
    return build_crop_profile(plant, db=db, country=country)


@router.post("/parcels/{parcel_id}/knowledge/advise")
def knowledge_advise(parcel_id: str,
                      payload: Dict[str, Any] = Body(default={}),
                      db: Session = Depends(get_db),
                      current_user: User = Depends(get_current_user)):
    parcel = require_parcel_owner(parcel_id, current_user, db)
    return advise_parcel(parcel, db, payload=payload)
