"""Axis 4 — Agricultural Knowledge Engine.

Structured crop/variety knowledge profiles, site-adapted advice, missing-knowledge
detection and provenance-linked scientific references. All advisory outputs are
ESTIMATED unless a live upstream component provides REAL data; nothing is promoted
to a validated prediction.
"""
from app.knowledge.profiles import build_crop_profile, list_crop_profiles
from app.knowledge.engine import advise_parcel

__all__ = ["build_crop_profile", "list_crop_profiles", "advise_parcel"]
