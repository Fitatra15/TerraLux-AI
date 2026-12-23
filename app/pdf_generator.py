"""
TerraLux AI — Agronomic PDF Report Generator (ReportLab)
Exports a downloadable parcel agronomic report in English.
"""
import io
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from sqlalchemy.orm import Session

from app.models import Parcel
from app.engine import get_recommendation
from app.soil_intelligence import get_soil_profile


def generate_parcel_pdf(parcel_id: str, db: Session) -> bytes:
    parcel = db.query(Parcel).filter(Parcel.id == parcel_id).first()
    if not parcel:
        raise ValueError("Parcel not found.")

    soil_data = get_soil_profile(parcel_id, db)
    recs = get_recommendation(parcel_id, db)

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=40, leftMargin=40,
        topMargin=40, bottomMargin=40
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=20,
        leading=24,
        textColor=colors.HexColor('#1a4d2e')
    )
    subtitle_style = ParagraphStyle(
        'DocSubtitle',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=10,
        leading=14,
        textColor=colors.HexColor('#e67e22')
    )
    heading_style = ParagraphStyle(
        'Heading2',
        parent=styles['Heading2'],
        fontName='Helvetica-Bold',
        fontSize=13,
        leading=16,
        textColor=colors.HexColor('#1a4d2e'),
        spaceBefore=12,
        spaceAfter=6
    )
    body_style = ParagraphStyle(
        'Body',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9,
        leading=13,
        textColor=colors.HexColor('#2c3e50')
    )

    elements = []

    elements.append(Paragraph("TerraLux AI — Agronomic Decision Report", title_style))
    elements.append(Paragraph("Internal rule-based agronomic summary (not an external certification)", subtitle_style))
    elements.append(Spacer(1, 10))
    elements.append(HRFlowable(width="100%", thickness=2, color=colors.HexColor('#1a4d2e'), spaceAfter=15))

    info_data = [
        [Paragraph("<b>Parcel ID:</b>", body_style), Paragraph(parcel.id, body_style),
         Paragraph("<b>Country / Region:</b>", body_style), Paragraph(f"{parcel.country or 'MDG'} ({parcel.region or 'N/A'})", body_style)],
        [Paragraph("<b>GPS Coordinates:</b>", body_style), Paragraph(f"[{parcel.latitude:.4f}, {parcel.longitude:.4f}]", body_style),
         Paragraph("<b>Area:</b>", body_style), Paragraph(f"{float(parcel.area_ha or 0.0):.2f} ha", body_style)]
    ]
    t_info = Table(info_data, colWidths=[90, 160, 90, 160])
    t_info.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#fbf9f4')),
        ('PADDING', (0,0), (-1,-1), 6),
        ('BOX', (0,0), (-1,-1), 0.5, colors.HexColor('#e0ce99')),
    ]))
    elements.append(t_info)
    elements.append(Spacer(1, 15))

    elements.append(Paragraph("1. Soil Profile & Richness Index (SoilGrids v2.0)", heading_style))
    soil_props = soil_data.get("properties", {})
    soil_rows = [
        ["WRB Class", "Richness Index", "pH (0-5 cm)", "Organic Carbon (SOC)", "Total Nitrogen"],
        [
            soil_data.get("wrb_class", "Unknown"),
            f"{soil_data.get('richness_index', 'N/A')}/100 ({soil_data.get('richness_label', 'Estimate')})",
            str(soil_props.get("ph", {}).get("value", "N/A")),
            f"{soil_props.get('soc', {}).get('value', 'N/A')} g/kg",
            f"{soil_props.get('nitrogen', {}).get('value', 'N/A')} g/kg"
        ]
    ]
    t_soil = Table(soil_rows, colWidths=[130, 110, 80, 90, 90])
    t_soil.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#1a4d2e')),
        ('TEXTCOLOR', (0,0), (-1,0), colors.white),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('FONTSIZE', (0,0), (-1,-1), 9),
        ('ALIGN', (0,0), (-1,-1), 'CENTER'),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#bdc3c7')),
        ('PADDING', (0,0), (-1,-1), 5),
    ]))
    elements.append(t_soil)
    elements.append(Spacer(1, 8))
    elements.append(Paragraph(f"<b>Interpretation:</b> {soil_data.get('interpretation', 'Data unavailable.')}", body_style))
    elements.append(Spacer(1, 15))

    elements.append(Paragraph("2. Top 3 Indicative Crop Recommendations (FAO ECOCROP + NASA POWER)", heading_style))
    for idx, crop in enumerate(recs):
        crop_title = f"<b>#{idx+1} {crop.name}</b> ({crop.scientific_name}) — <b>Score: {crop.score}/100</b>"
        elements.append(Paragraph(crop_title, body_style))
        pos_txt = " • ".join(crop.reasons.positive[:2])
        elements.append(Paragraph(f"<i>Supporting factors:</i> {pos_txt}", body_style))
        if crop.reasons.rotation:
            elements.append(Paragraph(f"<i>Rotation note:</i> {crop.reasons.rotation}", body_style))
        elements.append(Spacer(1, 6))

    elements.append(Spacer(1, 20))
    elements.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor('#bdc3c7'), spaceAfter=10))
    elements.append(Paragraph(
        "This internal report is generated automatically by TerraLux AI from reference agro-climatic datasets "
        "(NASA POWER, ISRIC SoilGrids, FAO ECOCROP) and rule-based logic. It does not replace field observation "
        "or advice from a qualified agronomist.",
        ParagraphStyle('Footer', parent=styles['Normal'], fontName='Helvetica-Oblique', fontSize=7, textColor=colors.gray)
    ))

    doc.build(elements)
    buffer.seek(0)
    return buffer.getvalue()
