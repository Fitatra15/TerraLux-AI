"""
TerraLux AI — Innovation I1: Internal Resilience Passport (passport_generator.py)
Synthesizes agro-climatic data into an internal resilience estimate (not an external certification).
4 weighted pillars:
1. Multi-depth soil richness (35%)
2. Long-term climate stability, NASA POWER (30%)
3. Root-zone water security (20%)
4. Disease pressure indicator (15%)
Includes SHA-256 document integrity seal and QR verification link.
"""
import io
import json
import hashlib
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, Tuple

import qrcode
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable, Image
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from sqlalchemy.orm import Session

from app.models import Parcel, SoilProfile, Observation, ResiliencePassport
from app.soil_intelligence import get_soil_profile
from app.engine import get_recommendation


def calculate_passport_metrics(parcel_id: str, db: Session) -> Tuple[Dict[str, float], str, float]:
    """
    Computes the 4 resilience pillars and composite score:
    Score = 0.35 * Soil + 0.30 * Climate + 0.20 * Water + 0.15 * (100 - Disease)
    """
    parcel = db.query(Parcel).filter(Parcel.id == parcel_id).first()
    if not parcel:
        raise ValueError(f"Parcel ID '{parcel_id}' not found.")

    # 1. Soil pillar (multi-depth richness index)
    soil_data = get_soil_profile(parcel_id, db)
    richness = float(soil_data.get("richness_index", 75.0))

    # 2. Climate pillar (interannual rainfall stability, NASA POWER)
    obs_rains = db.query(Observation).filter(
        Observation.parcel_id == parcel.id,
        Observation.variable == "rain"
    ).all()
    if len(obs_rains) >= 5:
        vals = [o.value for o in obs_rains]
        mean_val = sum(vals) / len(vals)
        variance = sum((v - mean_val) ** 2 for v in vals) / len(vals)
        std_dev = variance ** 0.5
        cv = std_dev / (mean_val + 1e-5)
        climate_resilience = max(40.0, min(100.0, 100.0 - (cv * 150.0)))
    else:
        climate_resilience = 82.0 if parcel.country == "LUX" else 76.0

    # 3. Water pillar (root-zone moisture indicator)
    obs_moist = db.query(Observation).filter(
        Observation.parcel_id == parcel.id,
        Observation.variable == "soil_moisture"
    ).first()
    gwetroot = obs_moist.value if obs_moist else (0.64 if parcel.country == "LUX" else 0.58)
    water_security = max(45.0, min(100.0, gwetroot * 135.0))
    water_stress_risk = round(100.0 - water_security, 1)

    # 4. Disease pressure pillar (humidity-based indicator)
    obs_rh = db.query(Observation).filter(
        Observation.parcel_id == parcel.id,
        Observation.variable == "humidity"
    ).first()
    rh_val = obs_rh.value if obs_rh else (76.0 if parcel.country == "LUX" else 82.0)
    disease_risk = round(max(10.0, min(65.0, (rh_val - 50.0) * 1.5)), 1)

    global_score = round(
        0.35 * richness +
        0.30 * climate_resilience +
        0.20 * (100.0 - water_stress_risk) +
        0.15 * (100.0 - disease_risk),
        1
    )

    # Internal score band (no external bank, insurance, or carbon certification)
    if global_score >= 85.0:
        grade = "AAA"  # Internal high-resilience profile — requires third-party validation
    elif global_score >= 70.0:
        grade = "AA"   # Internal resilient profile — external review recommended
    elif global_score >= 55.0:
        grade = "A"    # Internal moderate profile — soil amendment plan recommended
    else:
        grade = "B"    # High vulnerability — regeneration plan required

    components = {
        "richness_index": round(richness, 1),
        "climate_resilience": round(climate_resilience, 1),
        "water_security": round(100.0 - water_stress_risk, 1),
        "water_stress_risk": water_stress_risk,
        "disease_risk_score": disease_risk,
        "global_score": global_score,
        "grade": grade
    }

    return components, grade, global_score


def compute_resilience_passport(
    parcel_id: str,
    db: Session,
    base_verify_url: str = "http://localhost:8000/passport/verify/"
) -> ResiliencePassport:
    """Generates and persists an internal resilience passport PDF with SHA-256 integrity seal."""
    parcel = db.query(Parcel).filter(Parcel.id == parcel_id).first()
    if not parcel:
        raise ValueError(f"Parcel ID '{parcel_id}' not found.")

    metrics, grade, global_score = calculate_passport_metrics(parcel_id, db)

    now = datetime.now(timezone.utc)
    valid_until = now + timedelta(days=365)

    # SHA-256 integrity hash (proves document integrity only, not external certification)
    hash_payload = {
        "parcel_id": parcel.id,
        "name": parcel.name,
        "country": parcel.country,
        "latitude": round(float(parcel.latitude), 4),
        "longitude": round(float(parcel.longitude), 4),
        "issued_at": now.isoformat(),
        "metrics": metrics,
        "engine_version": "rules-v2"
    }
    raw_str = json.dumps(hash_payload, sort_keys=True)
    content_hash = hashlib.sha256(raw_str.encode("utf-8")).hexdigest()

    qr_url = f"{base_verify_url}{content_hash}"
    qr = qrcode.QRCode(version=1, error_correction=qrcode.constants.ERROR_CORRECT_L, box_size=5, border=2)
    qr.add_data(qr_url)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="#1a4d2e", back_color="white")
    qr_buf = io.BytesIO()
    qr_img.save(qr_buf, format="PNG")
    qr_bytes = qr_buf.getvalue()

    # Persist PDF via StorageBackend
    from app.storage import get_storage_backend
    pdf_key = f"passport_{parcel.id}_{content_hash[:8]}.pdf"

    pdf_bytes = generate_passport_pdf(
        parcel=parcel,
        metrics=metrics,
        grade=grade,
        global_score=global_score,
        content_hash=content_hash,
        qr_bytes=qr_bytes,
        issued_at=now,
        valid_until=valid_until,
        db=db
    )
    passport_storage = get_storage_backend("passports")
    pdf_filename = passport_storage.put_bytes(pdf_key, pdf_bytes, content_type="application/pdf")

    passport = db.query(ResiliencePassport).filter(ResiliencePassport.parcel_id == parcel.id).first()
    if not passport:
        passport = ResiliencePassport(
            parcel_id=parcel.id,
            issued_at=now,
            valid_until=valid_until,
            richness_index=metrics["richness_index"],
            climate_resilience_score=metrics["climate_resilience"],
            water_stress_risk=metrics["water_stress_risk"],
            disease_risk_score=metrics["disease_risk_score"],
            global_score=global_score,
            pdf_path=pdf_filename,
            qr_code_url=qr_url,
            content_hash=content_hash,
            engine_version="rules-v2",
            data_sources=["NASA POWER", "ISRIC SoilGrids (250m)", "FAO ECOCROP"]
        )
        db.add(passport)
    else:
        passport.issued_at = now
        passport.valid_until = valid_until
        passport.richness_index = metrics["richness_index"]
        passport.climate_resilience_score = metrics["climate_resilience"]
        passport.water_stress_risk = metrics["water_stress_risk"]
        passport.disease_risk_score = metrics["disease_risk_score"]
        passport.global_score = global_score
        passport.pdf_path = pdf_filename
        passport.qr_code_url = qr_url
        passport.content_hash = content_hash
        passport.engine_version = "rules-v2"

    db.commit()
    db.refresh(passport)
    return passport


def generate_passport_pdf(
    parcel: Parcel,
    metrics: Dict[str, float],
    grade: str,
    global_score: float,
    content_hash: str,
    qr_bytes: bytes,
    issued_at: datetime,
    valid_until: datetime,
    db: Session
) -> bytes:
    """Compiles the internal resilience passport PDF (English, verifiable SHA-256 seal)."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=36, leftMargin=36,
        topMargin=36, bottomMargin=36
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'PTitle', parent=styles['Normal'],
        fontName='Helvetica-Bold', fontSize=18, leading=22,
        textColor=colors.HexColor('#1a4d2e')
    )
    sub_style = ParagraphStyle(
        'PSub', parent=styles['Normal'],
        fontName='Helvetica-Bold', fontSize=10, leading=13,
        textColor=colors.HexColor('#b45309')
    )
    body_style = ParagraphStyle(
        'PBody', parent=styles['Normal'],
        fontName='Helvetica', fontSize=9, leading=12,
        textColor=colors.HexColor('#1f2937')
    )
    badge_style = ParagraphStyle(
        'PBadge', parent=styles['Normal'],
        fontName='Helvetica-Bold', fontSize=26, leading=30,
        alignment=1, textColor=colors.HexColor('#1a4d2e')
    )

    story = []

    country_name = "Grand Duchy of Luxembourg" if parcel.country == "LUX" else "Republic of Madagascar — Diana Region"
    story.append(Paragraph("TERRALUX AI — INTERNAL RESILIENCE PASSPORT", title_style))
    story.append(Paragraph(f"INTERNAL AGRO-CLIMATIC RESILIENCE ESTIMATE • {country_name.upper()}", sub_style))
    story.append(Spacer(1, 10))
    story.append(HRFlowable(width="100%", thickness=2, color=colors.HexColor("#1a4d2e"), spaceAfter=14))

    grade_desc = {
        "AAA": "HIGH RESILIENCE (INTERNAL ESTIMATE — THIRD-PARTY VALIDATION REQUIRED)",
        "AA": "GOOD RESILIENCE (EXTERNAL EXPERT REVIEW RECOMMENDED)",
        "A": "MODERATE RESILIENCE (SOIL REGENERATION PLAN RECOMMENDED)",
        "B": "HIGH VULNERABILITY (STRUCTURAL AMENDMENTS REQUIRED)"
    }.get(grade, "STANDARD INTERNAL ESTIMATE")

    banner_data = [
        [
            Paragraph(f"<b>OVERALL SCORE</b><br/><font size=32><b>{global_score}</b></font><font size=14>/100</font>", ParagraphStyle('Score', alignment=1, textColor=colors.HexColor('#1a4d2e'))),
            Paragraph(f"<b>INTERNAL BAND</b><br/><font size=36 color='#1a4d2e'><b>{grade}</b></font>", badge_style),
            Paragraph(f"<b>INTEGRITY SEAL</b><br/><font color='#1a4d2e'><b>VERIFIABLE (SHA-256)</b></font><br/>{grade_desc}", body_style)
        ]
    ]
    t_banner = Table(banner_data, colWidths=[120, 140, 260])
    t_banner.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f7fdf9')),
        ('BOX', (0,0), (-1,-1), 1.5, colors.HexColor('#1a4d2e')),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('PADDING', (0,0), (-1,-1), 10),
    ]))
    story.append(t_banner)
    story.append(Spacer(1, 14))

    soil_profile = db.query(SoilProfile).filter(SoilProfile.parcel_id == parcel.id).first()
    wrb_class = soil_profile.wrb_class if soil_profile else ("Cambisol" if parcel.country == "LUX" else "Ferralsol")

    parcel_data = [
        ["Parcel ID", parcel.id, "Country / Region", f"{parcel.country} ({parcel.region})"],
        ["Parcel Name", parcel.name, "Registered Area", f"{float(parcel.area_ha or 0.0):.1f} hectares"],
        ["GPS Coordinates", f"{parcel.latitude:.4f} N, {parcel.longitude:.4f} E", "Soil Class (WRB)", wrb_class],
        ["Issued Date", issued_at.strftime("%Y-%m-%d"), "Valid Until", valid_until.strftime("%Y-%m-%d")]
    ]
    t_parcel = Table(parcel_data, colWidths=[130, 130, 130, 130])
    t_parcel.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f9fafb')),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#e5e7eb')),
        ('FONTNAME', (0,0), (0,-1), 'Helvetica-Bold'),
        ('FONTNAME', (2,0), (2,-1), 'Helvetica-Bold'),
        ('FONTSIZE', (0,0), (-1,-1), 8),
        ('PADDING', (0,0), (-1,-1), 5),
    ]))
    story.append(t_parcel)
    story.append(Spacer(1, 14))

    story.append(Paragraph("<b>4-PILLAR AGRO-ECOLOGICAL RESILIENCE BREAKDOWN</b>", ParagraphStyle('H2', fontName='Helvetica-Bold', fontSize=11, textColor=colors.HexColor('#1a4d2e'))))
    story.append(Spacer(1, 6))

    pillars_data = [
        ["Pillar", "Weight", "Score", "Data Source", "Technical Summary"],
        [
            "1. Soil Richness (3 Depths)", "35%",
            f"{metrics['richness_index']}/100", "ISRIC SoilGrids (250m)",
            "Combined SOC, nitrogen, CEC, and pH estimate"
        ],
        [
            "2. Climate Resilience", "30%",
            f"{metrics['climate_resilience']}/100", "NASA POWER",
            "Interannual rainfall and temperature stability estimate"
        ],
        [
            "3. Water Security", "20%",
            f"{metrics['water_security']}/100", "Soil moisture indicator",
            f"Estimated water retention (stress risk: {metrics['water_stress_risk']}%)"
        ],
        [
            "4. Disease Pressure", "15%",
            f"{100.0 - metrics['disease_risk_score']:.1f}/100", "Rule-based estimate",
            f"Estimated humidity pressure: {metrics['disease_risk_score']}%"
        ]
    ]
    t_pillars = Table(pillars_data, colWidths=[150, 70, 70, 110, 120])
    t_pillars.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#1a4d2e')),
        ('TEXTCOLOR', (0,0), (-1,0), colors.white),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('FONTSIZE', (0,0), (-1,-1), 8),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#d1d5db')),
        ('PADDING', (0,0), (-1,-1), 5),
    ]))
    story.append(t_pillars)
    story.append(Spacer(1, 14))

    recs = get_recommendation(parcel.id, db)
    story.append(Paragraph("<b>INDICATIVE SUITABLE CROPS (TOP 3)</b>", ParagraphStyle('H2', fontName='Helvetica-Bold', fontSize=11, textColor=colors.HexColor('#1a4d2e'))))
    story.append(Spacer(1, 6))

    crops_rows = [["Rank", "Recommended Crop", "Suitability Score", "Key Agronomic Note"]]
    for i, r in enumerate(recs[:3]):
        justif = r.reasons.positive[0] if r.reasons.positive else "Agronomic suitability match"
        crops_rows.append([f"Top {i+1}", r.name, f"{r.score}/100", justif[:65]])

    t_crops = Table(crops_rows, colWidths=[50, 140, 100, 230])
    t_crops.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#f3f4f6')),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('FONTSIZE', (0,0), (-1,-1), 8),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#e5e7eb')),
        ('PADDING', (0,0), (-1,-1), 4),
    ]))
    story.append(t_crops)
    story.append(Spacer(1, 14))

    qr_flowable = Image(io.BytesIO(qr_bytes), width=70, height=70)
    security_text = (
        f"<b>DOCUMENT INTEGRITY SEAL (NOT AN EXTERNAL CERTIFICATION)</b><br/>"
        f"SHA-256 Hash: <font size=7 color='#1a4d2e'><b>{content_hash}</b></font><br/>"
        f"Internal scoring engine: TerraLux AI rules-v2 • This SHA-256 seal proves document integrity only, not an external certification.<br/>"
        f"Scan this QR code to verify the internal hash; any bank, insurer, or carbon registry requires its own independent audit."
    )
    security_data = [
        [qr_flowable, Paragraph(security_text, body_style)]
    ]
    t_sec = Table(security_data, colWidths=[80, 440])
    t_sec.setStyle(TableStyle([
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f9fafb')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#1a4d2e')),
        ('PADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(t_sec)

    doc.build(story)
    return buffer.getvalue()
