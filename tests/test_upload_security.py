"""
Mission 0.3 — Tests de sécurité des uploads, validation d'image, suppression EXIF et téléchargements.
"""
import io
import os
import re
import uuid

import pytest
from PIL import Image
from fastapi.testclient import TestClient

from app.main import app
from app.config import settings
from app.db import SessionLocal
from app.models import Parcel, ParcelPhoto
from app.photo_utils import safe_photo_path

client = TestClient(app)


def _make_image_bytes(fmt: str = "PNG", size=(16, 16), color=(42, 138, 60), exif=None) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", size, color=color)
    kwargs = {}
    if exif is not None:
        kwargs["exif"] = exif
    img.save(buf, format=fmt, **kwargs)
    return buf.getvalue()


def _make_jpeg_with_gps_exif() -> bytes:
    from PIL.TiffImagePlugin import IFDRational

    img = Image.new("RGB", (32, 24), color=(50, 120, 40))
    exif = img.getexif()
    # Tag 271 = Make, 272 = Model, 274 = Orientation (6 = rotate 90 CW)
    exif[271] = "SecretCameraBrand"
    exif[272] = "GPS-Model-X"
    exif[274] = 6
    # Sub-IFD GPS (tag 34853)
    gps_ifd = {
        1: "N",
        2: (IFDRational(49, 1), IFDRational(36, 1), IFDRational(42, 1)),
        3: "E",
        4: (IFDRational(6, 1), IFDRational(7, 1), IFDRational(55, 1)),
    }
    exif[34853] = gps_ifd
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=98, exif=exif.tobytes())
    return buf.getvalue()


def _create_owned_parcel(user_id: str, name: str = "Upload Test Parcel") -> str:
    db = SessionLocal()
    try:
        parcel = Parcel(
            user_id=user_id,
            name=name,
            latitude=49.61,
            longitude=6.13,
            country="LUX",
            region="Gutland",
            area_ha=3.0,
        )
        db.add(parcel)
        db.commit()
        db.refresh(parcel)
        return parcel.id
    finally:
        db.close()


@pytest.mark.parametrize(
    "fmt,filename,mime,expected_ext",
    [
        ("JPEG", "leaf.jpg", "image/jpeg", ".jpg"),
        ("PNG", "leaf.png", "image/png", ".png"),
        ("WEBP", "leaf.webp", "image/webp", ".webp"),
    ],
)
def test_upload_valid_image_formats_and_secure_download(user_a, fmt, filename, mime, expected_ext):
    user_a_id, headers_a = user_a
    pid = _create_owned_parcel(user_a_id, f"Valid {fmt}")

    raw = _make_image_bytes(fmt=fmt, size=(40, 30), color=(28, 145, 58))
    resp = client.post(
        f"/parcels/{pid}/photo",
        files={"file": (filename, io.BytesIO(raw), mime)},
        headers=headers_a,
    )
    assert resp.status_code == 200, resp.text
    photo_id = resp.json()["photo_id"]

    db = SessionLocal()
    try:
        record = db.query(ParcelPhoto).filter(ParcelPhoto.id == photo_id).first()
        assert record is not None
        stored_name = os.path.basename(record.path)
        # Nom généré côté serveur (UUID hex + extension canonique), sans nom utilisateur
        assert re.fullmatch(rf"[0-9a-f]{{32}}\{expected_ext}", stored_name), stored_name
        assert safe_photo_path(record.path) is not None
        assert os.path.isfile(record.path)
    finally:
        db.close()

    # Téléchargement sécurisé : media_type et headers stricts
    dl = client.get(f"/parcels/{pid}/photos/{photo_id}", headers=headers_a)
    assert dl.status_code == 200
    assert dl.headers["content-type"].startswith(mime)
    assert dl.headers.get("x-content-type-options") == "nosniff"
    assert f'{photo_id}{expected_ext}' in dl.headers.get("content-disposition", "")

    # Image téléchargée reste parfaitement décodable et aux mêmes dimensions
    with Image.open(io.BytesIO(dl.content)) as out_img:
        assert out_img.size == (40, 30)
        assert out_img.format == fmt


def test_exif_metadata_stripped_preserving_orientation_and_quality(user_a):
    user_a_id, headers_a = user_a
    pid = _create_owned_parcel(user_a_id, "EXIF Strip Test")

    raw_jpeg = _make_jpeg_with_gps_exif()
    # Vérifie que l'image source contient bien les métadonnées EXIF avant upload
    with Image.open(io.BytesIO(raw_jpeg)) as src_img:
        src_exif = src_img.getexif()
        assert src_exif.get(271) == "SecretCameraBrand"
        assert 34853 in src_exif

    resp = client.post(
        f"/parcels/{pid}/photo",
        files={"file": ("field_exif.jpg", io.BytesIO(raw_jpeg), "image/jpeg")},
        headers=headers_a,
    )
    assert resp.status_code == 200, resp.text
    photo_id = resp.json()["photo_id"]

    dl = client.get(f"/parcels/{pid}/photos/{photo_id}", headers=headers_a)
    assert dl.status_code == 200
    assert b"SecretCameraBrand" not in dl.content
    assert b"GPS-Model-X" not in dl.content

    with Image.open(io.BytesIO(dl.content)) as out_img:
        # Orientation EXIF 6 (rotation 90°) appliquée sur les pixels : 32x24 -> 24x32
        assert out_img.size == (24, 32)
        out_exif = out_img.getexif()
        assert len(out_exif) == 0
        # Couleur moyenne fidèlement préservée (pas de dégradation excessive)
        r, g, b = out_img.getpixel((12, 16))
        assert abs(r - 50) <= 5 and abs(g - 120) <= 5 and abs(b - 40) <= 5


def test_upload_rejects_malicious_and_invalid_files(user_a):
    user_a_id, headers_a = user_a
    pid = _create_owned_parcel(user_a_id, "Invalid Files Test")

    valid_png = _make_image_bytes("PNG")
    valid_jpeg = _make_image_bytes("JPEG")

    cases = [
        ("empty.png", b"", "image/png", 400),
        ("fake.png", b"<html><script>alert(1)</script></html>", "image/png", 415),
        ("magic_fake.png", b"\x89PNG\r\n\x1a\nFAKEPNG_NOT_VALID", "image/png", 400),
        ("evil.php.png", valid_png, "image/png", 400),
        ("mismatch_ext.png", valid_jpeg, "image/jpeg", 415),
        ("mismatch_mime.png", valid_png, "text/html", 415),
        ("svg_not_allowed.svg", b"<svg xmlns='http://www.w3.org/2000/svg'></svg>", "image/svg+xml", 400),
    ]

    for fname, payload, mime, expected_status in cases:
        resp = client.post(
            f"/parcels/{pid}/photo",
            files={"file": (fname, io.BytesIO(payload), mime)},
            headers=headers_a,
        )
        assert resp.status_code == expected_status, f"Cas {fname}: attendu {expected_status}, reçu {resp.status_code} ({resp.text})"

    # Aucun fichier ne doit avoir été enregistré en base
    db = SessionLocal()
    try:
        assert db.query(ParcelPhoto).filter(ParcelPhoto.parcel_id == pid).count() == 0
    finally:
        db.close()


def test_upload_path_traversal_filename_ignored(user_a):
    user_a_id, headers_a = user_a
    pid = _create_owned_parcel(user_a_id, "Traversal Test")

    valid_png = _make_image_bytes("PNG")
    resp = client.post(
        f"/parcels/{pid}/photo",
        files={"file": ("../../etc/passwd.png", io.BytesIO(valid_png), "image/png")},
        headers=headers_a,
    )
    assert resp.status_code == 200, resp.text
    photo_id = resp.json()["photo_id"]

    db = SessionLocal()
    try:
        record = db.query(ParcelPhoto).filter(ParcelPhoto.id == photo_id).first()
        assert record is not None
        assert "passwd" not in record.path
        assert ".." not in os.path.basename(record.path)
        assert safe_photo_path(record.path) is not None
    finally:
        db.close()


def test_upload_rejects_oversized_file_413(user_a, monkeypatch):
    user_a_id, headers_a = user_a
    pid = _create_owned_parcel(user_a_id, "Oversize Test")

    monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE_BYTES", 2048)
    monkeypatch.setattr(settings, "UPLOAD_CHUNK_SIZE_BYTES", 512)
    big_payload = b"\x89PNG\r\n\x1a\n" + (b"A" * 4096)

    resp = client.post(
        f"/parcels/{pid}/photo",
        files={"file": ("huge.png", io.BytesIO(big_payload), "image/png")},
        headers=headers_a,
    )
    assert resp.status_code == 413, resp.text


def test_upload_rejects_excessive_pixel_count(user_a, monkeypatch):
    user_a_id, headers_a = user_a
    pid = _create_owned_parcel(user_a_id, "Pixel Limit Test")

    # 100x100 = 10 000 pixels > limite abaissée à 2 500
    monkeypatch.setattr(settings, "MAX_IMAGE_PIXELS", 2500)
    large_dim_png = _make_image_bytes("PNG", size=(100, 100))

    resp = client.post(
        f"/parcels/{pid}/photo",
        files={"file": ("big_dims.png", io.BytesIO(large_dim_png), "image/png")},
        headers=headers_a,
    )
    assert resp.status_code == 400, resp.text


def test_safe_photo_path_rejects_upload_root_itself():
    upload_root = os.path.realpath(settings.UPLOAD_DIR)
    assert safe_photo_path(upload_root) is None
    assert safe_photo_path(os.path.join(upload_root, "..")) is None


def test_diagnose_endpoint_validates_uploaded_file_without_fake_fallback(user_a, monkeypatch):
    user_a_id, headers_a = user_a
    pid = _create_owned_parcel(user_a_id, "Diagnose Upload Guard")

    # Fichier malveillant -> doit retourner 415, jamais un faux diagnostic 200
    bad = client.post(
        f"/parcels/{pid}/diagnose",
        files={"file": ("bad.png", io.BytesIO(b"not-an-image"), "image/png")},
        headers=headers_a,
    )
    assert bad.status_code == 415, bad.text

    # Fichier trop volumineux -> doit retourner 413
    monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE_BYTES", 2048)
    oversize = client.post(
        f"/parcels/{pid}/diagnose",
        files={"file": ("big.png", io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"0" * 4096), "image/png")},
        headers=headers_a,
    )
    assert oversize.status_code == 413, oversize.text
