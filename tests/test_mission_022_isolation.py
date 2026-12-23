"""
Mission 0.2.2 — Tests d'isolation inter-utilisateurs, rôles, suppression physique via chat et nettoyage frontend.
"""
import os
import tempfile
import uuid
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.config import settings
from app.db import SessionLocal
from app.models import Parcel, ParcelPhoto, SoilProfile, User
from app.chat_agent import execute_backend_function

client = TestClient(app)


def _create_user_and_headers(prefix: str):
    email = f"{prefix}_{uuid.uuid4().hex[:8]}@example.com"
    password = "StrongPassword123!"
    reg = client.post("/auth/register", json={"email": email, "password": password, "language": "fr"})
    assert reg.status_code == 201, reg.text
    login = client.post("/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    data = login.json()
    return data["user_id"], {"Authorization": f"Bearer {data['access_token']}"}


def _create_parcel(db, user_id: str, name: str, lat: float, lon: float, country: str, region: str, area_ha: float, soil_score: float):
    parcel = Parcel(
        user_id=user_id,
        name=name,
        latitude=lat,
        longitude=lon,
        country=country,
        region=region,
        area_ha=area_ha,
    )
    db.add(parcel)
    db.commit()
    db.refresh(parcel)
    soil = SoilProfile(
        parcel_id=parcel.id,
        depth_cm="0-5",
        wrb_class="Cambisol" if country == "LUX" else "Ferralsol",
        ph=6.5 if country == "LUX" else 5.8,
        clay=30.0,
        richness_index=soil_score,
    )
    db.add(soil)
    db.commit()
    return parcel


def test_A_restoration_plan_isolated_no_foreign_fallback(user_a, user_b):
    """A — GET /restoration/plan ne renvoie jamais la parcelle d'un autre utilisateur."""
    user_a_id, headers_a = user_a
    user_b_id, headers_b = user_b
    _, headers_empty = _create_user_and_headers("empty_restoration")

    db = SessionLocal()
    try:
        parcel_a = _create_parcel(db, user_a_id, "Parcelle Secret A", 49.61, 6.13, "LUX", "Gutland", 10.0, 80.0)
        parcel_b = _create_parcel(db, user_b_id, "Parcelle B", -12.28, 49.29, "MDG", "Diana", 4.0, 65.0)
        pid_a, pid_b = parcel_a.id, parcel_b.id
    finally:
        db.close()

    # Utilisateur sans parcelle : réponse vide contrôlée, aucune fuite vers parcel_a
    resp_empty = client.get("/restoration/plan", headers=headers_empty)
    assert resp_empty.status_code == 200, resp_empty.text
    empty_data = resp_empty.json()
    assert empty_data["parcel"] is None
    assert empty_data["recommended_species"] == []
    assert "Parcelle Secret A" not in resp_empty.text
    assert pid_a not in resp_empty.text

    # Utilisateur B sans paramètre -> uniquement sa propre parcelle B
    resp_b = client.get("/restoration/plan", headers=headers_b)
    assert resp_b.status_code == 200, resp_b.text
    assert resp_b.json()["parcel"]["id"] == pid_b

    # Utilisateur B essayant de cibler la parcelle de A -> 403/404 refusé
    resp_idor = client.get(f"/restoration/plan?parcel_id={pid_a}", headers=headers_b)
    assert resp_idor.status_code in (403, 404)


def test_B_rupture_endpoints_strictly_isolated(user_a, user_b):
    """B — POST /rupture/simulate, GET /rupture/zones et GET /rupture/geojson sont strictement isolés."""
    user_a_id, headers_a = user_a
    user_b_id, headers_b = user_b
    _, headers_empty = _create_user_and_headers("empty_rupture")

    db = SessionLocal()
    try:
        p_a = _create_parcel(db, user_a_id, "Ferme Confidentielle A", 49.6116, 6.1319, "LUX", "Gutland", 12.0, 82.0)
        p_b = _create_parcel(db, user_b_id, "Domaine Privé B", 49.5000, 5.9800, "LUX", "Gutland", 6.0, 70.0)
        pid_a, pid_b = p_a.id, p_b.id
    finally:
        db.close()

    # A lance une simulation
    sim_a = client.post(
        "/rupture/simulate",
        json={"region": "Gutland", "stress_type": "drought", "duration_days": 30, "country": "LUX"},
        headers=headers_a,
    )
    assert sim_a.status_code == 200, sim_a.text
    sim_a_data = sim_a.json()
    sim_a_id = sim_a_data["simulation_id"]
    a_feature_ids = [f["properties"]["parcel_id"] for f in sim_a_data["geojson"]["features"]]
    assert a_feature_ids == [pid_a]
    assert "Domaine Privé B" not in sim_a.text

    # B lance une simulation : ne voit que sa parcelle B
    sim_b = client.post(
        "/rupture/simulate",
        json={"region": "Gutland", "stress_type": "drought", "duration_days": 30, "country": "LUX"},
        headers=headers_b,
    )
    assert sim_b.status_code == 200, sim_b.text
    sim_b_data = sim_b.json()
    sim_b_id = sim_b_data["simulation_id"]
    b_feature_ids = [f["properties"]["parcel_id"] for f in sim_b_data["geojson"]["features"]]
    assert b_feature_ids == [pid_b]
    assert "Ferme Confidentielle A" not in sim_b.text
    assert pid_a not in sim_b.text

    # GET /rupture/zones : chacun voit uniquement ses propres zones
    zones_b = client.get("/rupture/zones", headers=headers_b)
    assert zones_b.status_code == 200
    zone_ids_b = [z["id"] for z in zones_b.json()]
    assert sim_b_id in zone_ids_b
    assert sim_a_id not in zone_ids_b

    # GET /rupture/geojson : B ne reçoit que les coordonnées/IDs de B
    geo_b = client.get("/rupture/geojson?region=Gutland", headers=headers_b)
    assert geo_b.status_code == 200
    geo_b_ids = [f["properties"]["parcel_id"] for f in geo_b.json()["features"]]
    assert geo_b_ids == [pid_b]
    assert pid_a not in geo_b.text

    # Utilisateur sans parcelle : 404 sur simulate, liste vide sur zones, FeatureCollection vide sur geojson
    sim_empty = client.post(
        "/rupture/simulate",
        json={"region": "Gutland", "stress_type": "drought", "duration_days": 30, "country": "LUX"},
        headers=headers_empty,
    )
    assert sim_empty.status_code == 404
    zones_empty = client.get("/rupture/zones", headers=headers_empty)
    assert zones_empty.status_code == 200 and zones_empty.json() == []
    geo_empty = client.get("/rupture/geojson?region=Gutland", headers=headers_empty)
    assert geo_empty.status_code == 200
    assert geo_empty.json() == {"type": "FeatureCollection", "features": []}


def test_C_dynamic_dashboard_summary_isolated(user_a, user_b):
    """C — GET /dashboard/dynamic-summary agrège uniquement les parcelles du compte authentifié."""
    user_a_id, headers_a = user_a
    user_b_id, headers_b = user_b
    _, headers_empty = _create_user_and_headers("empty_dash")

    db = SessionLocal()
    try:
        _create_parcel(db, user_a_id, "Dash A1", 49.61, 6.13, "LUX", "Gutland", 10.0, 90.0)
        _create_parcel(db, user_a_id, "Dash A2", 49.62, 6.14, "LUX", "Gutland", 5.5, 70.0)
        _create_parcel(db, user_b_id, "Dash B1", -12.28, 49.29, "MDG", "Diana", 3.0, 60.0)
    finally:
        db.close()

    resp_a = client.get("/dashboard/dynamic-summary", headers=headers_a)
    assert resp_a.status_code == 200, resp_a.text
    data_a = resp_a.json()
    assert data_a["total_parcels"] == 2
    assert data_a["total_area_ha"] == 15.5
    assert data_a["active_farmers"] == 1
    assert data_a["average_soil_health"] == 80.0

    resp_b = client.get("/dashboard/dynamic-summary", headers=headers_b)
    assert resp_b.status_code == 200, resp_b.text
    data_b = resp_b.json()
    assert data_b["total_parcels"] == 1
    assert data_b["total_area_ha"] == 3.0
    assert data_b["active_farmers"] == 1
    assert data_b["average_soil_health"] == 60.0

    resp_empty = client.get("/dashboard/dynamic-summary", headers=headers_empty)
    assert resp_empty.status_code == 200, resp_empty.text
    data_empty = resp_empty.json()
    assert data_empty["total_parcels"] == 0
    assert data_empty["total_area_ha"] == 0.0
    assert data_empty["active_farmers"] == 0
    assert data_empty["average_soil_health"] is None


def test_D_register_rejects_privileged_roles():
    """D — L'inscription publique refuse government/ngo et ne produit que des comptes farmer."""
    for forbidden_role in ("government", "ngo", "admin"):
        email = f"priv_{forbidden_role}_{uuid.uuid4().hex[:8]}@example.com"
        resp = client.post(
            "/auth/register",
            json={
                "email": email,
                "password": "StrongPassword123!",
                "role": forbidden_role,
                "language": "fr",
            },
        )
        assert resp.status_code == 422, f"Le rôle {forbidden_role} doit être refusé : {resp.text}"
        assert any("role" in err.get("loc", []) for err in resp.json().get("detail", [])), resp.text

        db = SessionLocal()
        try:
            assert db.query(User).filter(User.email == email).first() is None
        finally:
            db.close()

    # Sans rôle précisé -> rôle forcé 'farmer'
    ok_email = f"farmer_{uuid.uuid4().hex[:8]}@example.com"
    ok_resp = client.post(
        "/auth/register",
        json={"email": ok_email, "password": "StrongPassword123!", "language": "fr"},
    )
    assert ok_resp.status_code == 201, ok_resp.text
    db = SessionLocal()
    try:
        u = db.query(User).filter(User.email == ok_email).first()
        assert u is not None and u.role == "farmer"
    finally:
        db.close()


def test_E_chat_delete_parcel_removes_physical_photos_safely(user_a, user_b):
    """E — La suppression via le chat supprime les photos physiques dans UPLOAD_DIR sans toucher aux fichiers externes ou étrangers."""
    user_a_id, _ = user_a
    user_b_id, _ = user_b

    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    photo_a_path = os.path.join(settings.UPLOAD_DIR, f"chat_del_a_{uuid.uuid4().hex}.png")
    photo_b_path = os.path.join(settings.UPLOAD_DIR, f"chat_del_b_{uuid.uuid4().hex}.png")
    missing_path = os.path.join(settings.UPLOAD_DIR, f"missing_{uuid.uuid4().hex}.png")

    with open(photo_a_path, "wb") as f:
        f.write(b"fake-png-a")
    with open(photo_b_path, "wb") as f:
        f.write(b"fake-png-b")

    fd, outside_path = tempfile.mkstemp(suffix=".png")
    os.write(fd, b"outside-file-must-survive")
    os.close(fd)

    db = SessionLocal()
    try:
        p_a = _create_parcel(db, user_a_id, "Chat Delete A", 49.61, 6.13, "LUX", "Gutland", 2.0, 75.0)
        p_b = _create_parcel(db, user_b_id, "Chat Keep B", 49.62, 6.14, "LUX", "Gutland", 2.0, 75.0)
        pid_a, pid_b = p_a.id, p_b.id

        db.add_all([
            ParcelPhoto(parcel_id=pid_a, path=photo_a_path),
            ParcelPhoto(parcel_id=pid_a, path=missing_path),
            ParcelPhoto(parcel_id=pid_a, path=outside_path),
            ParcelPhoto(parcel_id=pid_b, path=photo_b_path),
        ])
        db.commit()

        res = execute_backend_function("delete_parcel", {"parcel_id": pid_a}, db, user_id=user_a_id)
        assert res["status"] == "success", res

        # Parcelle A et ses lignes ParcelPhoto supprimées
        assert db.query(Parcel).filter(Parcel.id == pid_a).first() is None
        assert db.query(ParcelPhoto).filter(ParcelPhoto.parcel_id == pid_a).count() == 0

        # Fichier physique de A dans UPLOAD_DIR supprimé
        assert not os.path.exists(photo_a_path)
        # Fichier hors UPLOAD_DIR préservé
        assert os.path.exists(outside_path)
        # Fichier et enregistrement de B préservés
        assert os.path.exists(photo_b_path)
        assert db.query(ParcelPhoto).filter(ParcelPhoto.parcel_id == pid_b).count() == 1
    finally:
        db.close()
        for path in (photo_a_path, photo_b_path, outside_path):
            if os.path.exists(path):
                os.remove(path)


def test_F_frontend_cleaned_of_hardcoded_uuids_and_fake_fallbacks():
    """F — Les fichiers frontend actifs ne contiennent plus aucun UUID de démo, p-antsiranana ni hash fictif (Navbar.jsx supprimé)."""
    root = Path(__file__).resolve().parent.parent
    navbar = root / "frontend" / "src" / "components" / "Navbar.jsx"
    assert not navbar.exists(), "Navbar.jsx inutilisé doit rester supprimé."
    files = [
        root / "frontend" / "src" / "pages" / "GuidesPage.jsx",
        root / "frontend" / "src" / "pages" / "ResiliencePassportScreen.jsx",
        root / "frontend" / "src" / "pages" / "PastEventsScreen.jsx",
        root / "frontend" / "src" / "pages" / "ParcelPortfolio.jsx",
        root / "frontend" / "src" / "pages" / "ParcelDetail.jsx",
    ]
    forbidden_tokens = [
        "845ef4e9-b776-40b4-af77-c84510862b1e",
        "95304210-d47a-4bef-9d28-d8a07f48dd8b",
        "abc8c355-0775-463b-be1d-a705287617d6",
        "07c8c5d0-f66b-4aac-8a24-eb369b56c8ea",
        "197a3c10-1ee9-404f-b3ec-4b463902898b",
        "197a3c10-1ee9-404f",
        "p-antsiranana",
        "2cb828976e2e7ecd31c53804f8423a6c1a7a6bf7d42c4ebddbca16f473134cc2",
    ]
    for fpath in files:
        content = fpath.read_text(encoding="utf-8")
        for token in forbidden_tokens:
            assert token not in content, f"Token interdit '{token}' encore présent dans {fpath.name}"
