import pytest
from app.db import SessionLocal, init_db
from app.models import Parcel, Observation, SoilProfile
from app.context_fusion import contextualize_diagnosis


@pytest.fixture(autouse=True)
def setup_db():
    init_db()


@pytest.fixture
def db():
    session = SessionLocal()
    yield session
    session.close()


def test_context_fusion_diana_humidity(db):
    """Real predicted vision result + recorded NASA POWER & SoilGrids observations yield ICC > 0.75."""
    parcel = Parcel(
        name="Parcel Diana Fusion Test",
        latitude=-12.2794,
        longitude=49.2914,
        country="MDG",
        region="Diana",
    )
    db.add(parcel)
    db.commit()

    db.add(Observation(parcel_id=parcel.id, variable="humidity", value=92.0, source="nasa_power"))
    db.add(Observation(parcel_id=parcel.id, variable="temp", value=22.0, source="nasa_power"))
    db.add(SoilProfile(parcel_id=parcel.id, depth_cm="0-5cm", ph=5.8, nitrogen=1.5, soc=20.0, cec=14.0, wrb_class="Ferralsol"))
    db.commit()

    image_result = {
        "status": "predicted",
        "disease_id": "potato_late_blight",
        "label": "Late blight (Phytophthora infestans)",
        "confidence": 0.85,
        "top_3": [{"label": "Late blight (Phytophthora infestans)", "confidence": 0.85}],
        "model_info": {"status": "loaded", "name": "test-model", "version": "1.0"},
    }

    fusion_res = contextualize_diagnosis(image_result, parcel.id, db)

    assert fusion_res["contextual_confidence"] > 0.75
    assert fusion_res["climate_plausibility"] >= 0.85
    assert "NASA POWER" in fusion_res["explanation"]
    assert "SoilGrids" in fusion_res["explanation"]
    assert fusion_res["warning"] is None


def test_context_fusion_low_confidence_warning(db):
    """Low confidence prediction without fake weather/soil defaults triggers an uncertain warning."""
    parcel = Parcel(
        name="Parcel Missing Observations",
        latitude=-12.2794,
        longitude=49.2914,
        country="MDG",
    )
    db.add(parcel)
    db.commit()

    image_result = {
        "status": "uncertain",
        "disease_id": "unknown_rust",
        "label": "Uncertain: Yellow rust",
        "confidence": 0.30,
        "top_3": [],
    }

    fusion_res = contextualize_diagnosis(image_result, parcel.id, db)
    assert fusion_res["climate_plausibility"] is None
    assert fusion_res["soil_plausibility"] is None
    assert fusion_res["contextual_confidence"] < 0.50
    assert fusion_res["warning"] is not None
    assert "uncertain" in fusion_res["warning"].lower()
