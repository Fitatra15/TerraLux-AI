import io
import os
import pytest
from pydantic import ValidationError

from app.config import Settings
from app.db import SessionLocal
from app.models import Parcel, ParcelPhoto, ChatSession, Alert
from app.auth import create_access_token
from app.chat_agent import execute_backend_function


def _create_parcel_as(client, headers, name="Parcelle Test A", lat=49.6116, lon=6.1319, area_ha=3.0):
    resp = client.post(
        "/parcels",
        json={"name": name, "latitude": lat, "longitude": lon, "area_ha": area_ha},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_1_unauthenticated_cannot_read_private_resources(client, user_a):
    _, headers_a = user_a
    parcel = _create_parcel_as(client, headers_a)
    pid = parcel["id"]

    private_gets = [
        "/me",
        "/system/llm-status",
        "/parcels",
        f"/parcels/{pid}",
        f"/parcels/{pid}/photos",
        f"/parcels/{pid}/recommendation",
        f"/parcels/{pid}/economics",
        f"/parcels/{pid}/market-risk",
        f"/parcels/{pid}/report.pdf",
        f"/parcels/{pid}/events",
        f"/parcels/{pid}/soil",
        f"/parcels/{pid}/diseases",
        f"/parcels/{pid}/dynamic-events",
        "/alerts",
        "/restoration/plan",
        "/dashboard/dynamic-summary",
        "/backtest/history",
        f"/api/passport/{pid}",
        f"/passport/{pid}/pdf",
        "/rupture/zones",
        "/rupture/geojson",
        "/federated/status",
        "/audit/llm",
    ]
    for path in private_gets:
        resp = client.get(path)
        assert resp.status_code == 401, f"Expected 401 for anonymous GET {path}, got {resp.status_code}"

    # Non-JSON /passport/{id} also requires auth when Accept is application/json
    resp_pp = client.get(f"/passport/{pid}", headers={"Accept": "application/json"})
    assert resp_pp.status_code == 401

    # Chat & mutation endpoints require auth
    assert client.post("/chat", json={"message": "Hello"}).status_code == 401
    assert client.delete(f"/parcels/{pid}").status_code == 401
    assert client.delete(f"/parcels/{pid}/photos").status_code == 401
    assert client.post(f"/parcels/{pid}/diagnose").status_code == 401
    assert client.post(f"/passport/{pid}").status_code == 401
    assert client.post("/rupture/simulate", json={"region": "Luxembourg"}).status_code == 401
    assert client.post("/backtest/run").status_code == 401
    assert client.post("/federated/round").status_code == 401

    # Public routes remain accessible
    assert client.get("/health").status_code == 200
    assert client.get("/locations").status_code == 200
    assert client.get("/compliance/registre").status_code == 200


def test_2_unauthenticated_cannot_create_private_parcel(client):
    resp = client.post(
        "/parcels",
        json={"name": "Anon Parcel", "latitude": -12.2794, "longitude": 49.2914, "area_ha": 2.0},
    )
    assert resp.status_code == 401


def test_3_user_a_can_access_own_parcel(client, user_a):
    user_a_id, headers_a = user_a
    parcel = _create_parcel_as(client, headers_a, name="Domaine A")
    pid = parcel["id"]

    db = SessionLocal()
    try:
        db_parcel = db.query(Parcel).filter(Parcel.id == pid).first()
        assert db_parcel is not None
        assert db_parcel.user_id == user_a_id
    finally:
        db.close()

    lst = client.get("/parcels", headers=headers_a)
    assert lst.status_code == 200
    assert any(p["id"] == pid for p in lst.json())

    assert client.get(f"/parcels/{pid}", headers=headers_a).status_code == 200
    assert client.get(f"/parcels/{pid}/soil", headers=headers_a).status_code == 200
    assert client.get(f"/parcels/{pid}/recommendation", headers=headers_a).status_code == 200
    assert client.get(f"/parcels/{pid}/economics", headers=headers_a).status_code == 200


def test_4_user_b_cannot_read_user_a_parcel(client, user_a, user_b):
    _, headers_a = user_a
    _, headers_b = user_b

    parcel_a = _create_parcel_as(client, headers_a, name="Domaine Privé A")
    pid_a = parcel_a["id"]

    # User B listing never includes User A's parcel
    lst_b = client.get("/parcels", headers=headers_b)
    assert lst_b.status_code == 200
    assert all(p["id"] != pid_a for p in lst_b.json())

    # Direct URL manipulation returns 403
    for path in [
        f"/parcels/{pid_a}",
        f"/parcels/{pid_a}/recommendation",
        f"/parcels/{pid_a}/economics",
        f"/parcels/{pid_a}/market-risk",
        f"/parcels/{pid_a}/report.pdf",
        f"/parcels/{pid_a}/events",
        f"/parcels/{pid_a}/soil",
        f"/parcels/{pid_a}/diseases",
        f"/parcels/{pid_a}/dynamic-events",
        f"/api/passport/{pid_a}",
        f"/passport/{pid_a}/pdf",
        f"/restoration/plan?parcel_id={pid_a}",
    ]:
        r = client.get(path, headers=headers_b)
        assert r.status_code == 403, f"Expected 403 for User B GET {path}, got {r.status_code}"

    # User B cannot trigger diagnose/passport/chat on User A's parcel
    assert client.post(f"/parcels/{pid_a}/diagnose", headers=headers_b).status_code == 403
    assert client.post(f"/passport/{pid_a}", headers=headers_b).status_code == 403
    assert client.post("/chat", json={"message": "soil pH?", "parcel_id": pid_a}, headers=headers_b).status_code == 403


def test_5_user_b_cannot_delete_user_a_parcel(client, user_a, user_b):
    _, headers_a = user_a
    user_b_id, headers_b = user_b

    parcel_a = _create_parcel_as(client, headers_a, name="Domaine Protégé A")
    pid_a = parcel_a["id"]

    # REST deletion denied
    del_resp = client.delete(f"/parcels/{pid_a}", headers=headers_b)
    assert del_resp.status_code == 403

    # Chat tool deletion denied both anonymously and cross-user
    db = SessionLocal()
    try:
        res_anon = execute_backend_function("delete_parcel", {"parcel_id": pid_a}, db, user_id=None)
        assert res_anon["status"] == "error"
        res_b = execute_backend_function("delete_parcel", {"parcel_id": pid_a}, db, user_id=user_b_id)
        assert "error" in res_b
        assert db.query(Parcel).filter(Parcel.id == pid_a).first() is not None
    finally:
        db.close()

    # Owner A still has access
    assert client.get(f"/parcels/{pid_a}", headers=headers_a).status_code == 200


def test_6_user_b_cannot_view_upload_or_delete_user_a_photos(client, user_a, user_b):
    _, headers_a = user_a
    _, headers_b = user_b

    parcel_a = _create_parcel_as(client, headers_a, name="Parcelle Photo A")
    pid_a = parcel_a["id"]

    # User A uploads a valid PNG photo
    from PIL import Image
    png_buf = io.BytesIO()
    Image.new("RGB", (8, 8), color=(34, 139, 34)).save(png_buf, format="PNG")
    valid_png = png_buf.getvalue()

    up_a = client.post(
        f"/parcels/{pid_a}/photo",
        files={"file": ("leaf.png", io.BytesIO(valid_png), "image/png")},
        headers=headers_a,
    )
    assert up_a.status_code == 200, up_a.text
    photo_id = up_a.json()["photo_id"]
    photo_url = up_a.json()["url"]

    # Public static /uploads mount is no longer served
    assert client.get("/uploads/nonexistent.png").status_code in (404, 405)

    # Anonymous & User B cannot list, fetch, upload, or delete User A's photos
    assert client.get(f"/parcels/{pid_a}/photos").status_code == 401
    assert client.get(f"/parcels/{pid_a}/photos/{photo_id}").status_code == 401
    assert client.get(f"/parcels/{pid_a}/photos", headers=headers_b).status_code == 403
    assert client.get(f"/parcels/{pid_a}/photos/{photo_id}", headers=headers_b).status_code == 403
    assert (
        client.post(
            f"/parcels/{pid_a}/photo",
            files={"file": ("x.png", io.BytesIO(b"abc"), "image/png")},
            headers=headers_b,
        ).status_code
        == 403
    )
    assert client.delete(f"/parcels/{pid_a}/photos", headers=headers_b).status_code == 403

    # User A CAN list and fetch own photo with nosniff header
    list_a = client.get(f"/parcels/{pid_a}/photos", headers=headers_a)
    assert list_a.status_code == 200
    assert len(list_a.json()) == 1
    file_a = client.get(photo_url, headers=headers_a)
    assert file_a.status_code == 200
    assert file_a.headers.get("x-content-type-options") == "nosniff"

    # Deleting parcel A as owner also removes the physical photo file from disk
    db = SessionLocal()
    try:
        photo_row = db.query(ParcelPhoto).filter(ParcelPhoto.id == photo_id).first()
        disk_path = photo_row.path
        assert os.path.isfile(disk_path)
    finally:
        db.close()

    assert client.delete(f"/parcels/{pid_a}", headers=headers_a).status_code == 200
    assert not os.path.exists(disk_path)


def test_7_authenticated_user_normal_flow_and_session_isolation(client, user_a, user_b):
    _, headers_a = user_a
    _, headers_b = user_b

    parcel_a = _create_parcel_as(client, headers_a, name="Domaine Flux Normal")
    pid_a = parcel_a["id"]

    # Create chat session and feedback as A
    chat_a = client.post("/chat", json={"message": "Quel est le pH de mon sol ?", "parcel_id": pid_a}, headers=headers_a)
    assert chat_a.status_code == 200
    sess_a = chat_a.json()["session_id"]
    msg_a = chat_a.json()["message_id"]

    assert client.get(f"/chat/sessions/{sess_a}", headers=headers_a).status_code == 200
    assert client.get(f"/chat/sessions/{sess_a}", headers=headers_b).status_code == 403
    assert client.post("/chat/feedback", json={"message_id": msg_a, "rating": 1}, headers=headers_b).status_code == 403
    assert client.post("/chat/feedback", json={"message_id": msg_a, "rating": 1}, headers=headers_a).status_code == 200

    # User B cannot read User A's audit logs
    assert client.get(f"/audit/llm?session_id={sess_a}", headers=headers_b).status_code == 403
    audit_a = client.get(f"/audit/llm?session_id={sess_a}", headers=headers_a)
    assert audit_a.status_code == 200
    assert len(audit_a.json()) >= 1

    # /system/llm-status does not leak key previews
    llm_st = client.get("/system/llm-status", headers=headers_a)
    assert llm_st.status_code == 200
    for prov_info in llm_st.json()["providers"].values():
        assert "key_preview" not in prov_info
        assert "url" not in prov_info


def test_8_production_rejects_missing_or_weak_jwt_secret():
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            JWT_SECRET=None,
            CORS_ORIGINS=["https://terralux-ai.onrender.com"],
        )

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            JWT_SECRET="short-secret",
            CORS_ORIGINS=["https://terralux-ai.onrender.com"],
        )

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            JWT_SECRET="terralux_hackathon_super_secret_jwt_2026",
            CORS_ORIGINS=["https://terralux-ai.onrender.com"],
        )

    # Valid production secret succeeds
    valid = Settings(
        _env_file=None,
        ENVIRONMENT="production",
        JWT_SECRET="a" * 40,
        CORS_ORIGINS=["https://terralux-ai.onrender.com"],
    )
    assert len(valid.JWT_SECRET) >= 32


def test_9_cors_wildcard_with_credentials_rejected():
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            ENVIRONMENT="development",
            CORS_ORIGINS=["*"],
            CORS_ALLOW_CREDENTIALS=True,
        )

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            JWT_SECRET="b" * 40,
            CORS_ORIGINS='["*"]',
            CORS_ALLOW_CREDENTIALS=True,
        )

    # Evil origin is not echoed by runtime middleware
    from app.main import app
    from fastapi.testclient import TestClient
    c = TestClient(app)
    r = c.get("/health", headers={"Origin": "https://evil.example"})
    assert r.headers.get("access-control-allow-origin") != "https://evil.example"
    assert r.headers.get("access-control-allow-origin") != "*"
