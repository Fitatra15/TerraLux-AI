"""Mission 0.4 — Read-only parcel ownership integrity audit tests.

Covers scripts/audit_parcel_ownership.py: NULL-user parcels, dangling child rows,
and the non-destructive remediation guidance. The audit must never mutate rows.
"""
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.models import Parcel, ParcelPhoto
from scripts.audit_parcel_ownership import (
    collect_ownership_report,
    remediation_guidance,
)


def _isolated_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def test_report_counts_null_ownership_and_dangling_photos():
    db = _isolated_session()
    db.add(Parcel(name="legacy-orphan", country="MDG", latitude=-12.0, longitude=-45.0, user_id=None))
    db.add(Parcel(name="owned-parcel", country="LUX", latitude=49.5, longitude=6.0, user_id="user-1"))
    db.add(ParcelPhoto(parcel_id="does-not-exist", path="legacy/missing.jpg"))
    db.commit()

    report = collect_ownership_report(db)

    assert report["totals"]["parcels"] == 2
    assert report["totals"]["orphan_ownership_parcels"] == 1
    assert report["orphan_country_counts"] == [{"country": "MDG", "parcels": 1}]
    assert report["orphan_samples"][0]["name"] == "legacy-orphan"
    assert report["dangling_child_rows"]["parcel_photos"]["count"] == 1
    assert report["dangling_child_rows"]["parcel_photos"]["sample_ids"]

    # The audit is strictly read-only: counts remain identical after the call.
    again = collect_ownership_report(db)
    assert again["totals"] == report["totals"]
    db.rollback()
    db.close()


def test_remediation_guidance_is_non_destructive_and_ordered():
    steps = remediation_guidance()
    joined = "\n".join(steps).lower()
    assert "backup" in joined
    assert "never cascade-delete" in joined
    assert "0003_parcel_user_id_not_null" in joined
    assert len(steps) == 6
    assert all(step[:1].isdigit() for step in steps)
