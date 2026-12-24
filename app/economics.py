"""
TerraLux AI — Module Économique, Rendement & Risque Marché / Inflation (economics.py)
Intègre les données macro-économiques agricoles 2025-2026 :
1. Calcul du rendement attendu (t/ha et total en t) selon la surface de la parcelle
2. Calcul du revenu brut (€ / MGA), coût des intrants et marge nette
3. Évaluation du risque de marché (Faible / Moyen / Élevé) face à l'inflation des intrants et la volatilité des cours :
   - Luxembourg : hausse des engrais azotés de +35%, blé fragilisé en 2026, colza résilient et rémunérateur.
   - Madagascar : baisse du cours du riz de 25%, exposition cyclonique de nov à avril, manioc et cacao protecteurs.
"""
import logging
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from app.models import Parcel, Plant, PlantCountry

logger = logging.getLogger("terralux.economics")

EUR_TO_MGA = 5000.0  # Taux indicatif Ariary / Euro — à actualiser avant usage financier réel

# Référence de prix : fenêtre 12 mois glissante interne. Fourchette haute/basse
# indicative (±15 %) en l'absence de cours temps réel ; jamais une cotation officielle.
PRICE_REFERENCE_DATE = "2025-08 to 2026-07 (indicative internal reference window)"
PRICE_BAND_LOW = 0.85
PRICE_BAND_HIGH = 1.15

# English-only public API rendering. Internal dictionary keys remain the legacy
# French labels used for matching Plant.name_fr; they are never returned as API text.
RISK_EN = {"Faible": "Low", "Moyen": "Medium", "Élevé": "High"}

CROP_EN = {
    "Blé d'hiver": "Winter wheat",
    "Colza d'hiver": "Winter rapeseed",
    "Pomme de terre": "Potato",
    "Avoine": "Oats",
    "Orge d'hiver": "Winter barley",
    "Maïs ensilage": "Silage maize",
    "Trèfle blanc": "White clover",
    "Féverole": "Field faba bean",
    "Riz pluvial": "Upland rice",
    "Manioc": "Cassava",
    "Cacaoyer": "Cocoa",
    "Vanille": "Vanilla",
    "Caféier Robusta": "Robusta coffee",
    "Patate douce": "Sweet potato",
    "Arachide": "Groundnut",
    "Niébé (Cowpea)": "Cowpea",
    "Maïs tropical": "Tropical maize",
    "Bananier plantain": "Plantain banana",
}

JUSTIFICATION_EN = {
    "Blé d'hiver": "2026 yields are under pressure and fertilizer costs are up (+35%); gross margin is squeezed by volatile global prices.",
    "Colza d'hiver": "Resilient yield (3.9 t/ha), strong European oilseed demand and stable prices; a good hedge against input-cost inflation.",
    "Pomme de terre": "High gross value per hectare on the Oesling Ardennes terroir.",
    "Avoine": "Low-input rustic crop (about EUR 450/ha fertilizer); minimal financial risk.",
    "Orge d'hiver": "Good yield but moderate selling price; margin sensitive to nitrogen fertilizer cost.",
    "Maïs ensilage": "Value depends on the local livestock feed market; sensitive to summer heat stress.",
    "Trèfle blanc": "Nitrogen-fixing legume that immediately reduces nitrogen fertilizer bills.",
    "Féverole": "Nitrogen self-sufficient with remunerative European protein-crop outlets.",
    "Riz pluvial": "Local rice prices fell about 25%; parcels are exposed to cyclones and flooding from November to April.",
    "Manioc": "Roots are less exposed to cyclone winds; low input costs and a food-security contribution; yield is not guaranteed.",
    "Cacaoyer": "High-value Sambirano cocoa; global prices are unusually high in 2025-2026.",
    "Vanille": "High market value but historically volatile export prices and mechanical cyclone vulnerability.",
    "Caféier Robusta": "Firm demand and shrub resilience after weather events.",
    "Patate douce": "Short cycle (3-4 months) that can avoid the peak cyclone season.",
    "Arachide": "Nitrogen-fixing legume with a strong local oil and confectionery market.",
    "Niébé (Cowpea)": "Low-input food crop well suited to crop rotation.",
    "Maïs tropical": "Sensitive to lodging in cyclone gusts and to fall armyworm.",
    "Bananier plantain": "Pseudostems break in Category 1+ cyclones but regrow quickly.",
}

INFLATION_EN = {
    "LUX": "Luxembourg 2025-2026: nitrogen fertilizer and energy input costs rose about +35% (Statec / ASTA), pressuring conventional cereal margins.",
    "MDG": "Madagascar (Diana region) 2025-2026: local rice prices fell about 25%, with recurring cyclone risk from November to April (Mozambique Channel depressions).",
}


def _crop_label(french_key: Optional[str]) -> Optional[str]:
    return CROP_EN.get(french_key, french_key) if french_key else None


def _risk_en(french_risk: Optional[str]) -> str:
    return RISK_EN.get(french_risk or "", "Medium")

# Indicative 2025-2026 economic & market-risk reference profiles (not certified quotes)
MARKET_RISK_KNOWLEDGE = {
    "LUX": {
        "inflation_context": "Luxembourg 2025-2026 : hausse des engrais azotés et intrants énergétiques de +35% (Statec / ASTA). Pression sur les marges des céréales conventionnelles.",
        "crops": {
            "Blé d'hiver": {
                "risk_level": "Élevé",
                "default_yield_t_ha": 5.8,
                "price_eur_t": 255.0,
                "input_cost_eur_ha": 980.0,
                "justification": "Rendement 2026 sous pression et coûts des engrais en hausse (+35%). Marge brute comprimée face aux cours mondiaux volatils.",
                "safer_alternative": "Colza d'hiver"
            },
            "Colza d'hiver": {
                "risk_level": "Faible",
                "default_yield_t_ha": 3.9,
                "price_eur_t": 510.0,
                "input_cost_eur_ha": 780.0,
                "justification": "Rendement résilient (3,9 t/ha), forte demande oléagineuse européenne et cours très stables. Excellente couverture contre l'inflation des intrants.",
                "safer_alternative": None
            },
            "Pomme de terre": {
                "risk_level": "Faible",
                "default_yield_t_ha": 38.0,
                "price_eur_t": 240.0,
                "input_cost_eur_ha": 3400.0,
                "justification": "Forte valeur ajoutée brute à l'hectare (~9 120 €/ha). Terroir ardennais d'Oesling particulièrement propice.",
                "safer_alternative": None
            },
            "Avoine": {
                "risk_level": "Faible",
                "default_yield_t_ha": 4.5,
                "price_eur_t": 185.0,
                "input_cost_eur_ha": 450.0,
                "justification": "Culture rustique nécessitant très peu d'engrais (coût d'intrants réduit à 450 €/ha). Risque financier minimal.",
                "safer_alternative": None
            },
            "Orge d'hiver": {
                "risk_level": "Moyen",
                "default_yield_t_ha": 6.4,
                "price_eur_t": 195.0,
                "input_cost_eur_ha": 780.0,
                "justification": "Bon rendement mais prix de vente modéré. Marge sensible au coût de fertilisation azotée.",
                "safer_alternative": "Colza d'hiver"
            },
            "Maïs ensilage": {
                "risk_level": "Moyen",
                "default_yield_t_ha": 12.0,
                "price_eur_t": 120.0,
                "input_cost_eur_ha": 850.0,
                "justification": "Valeur dépendante du marché de l'élevage local. Sensible au stress thermique estival.",
                "safer_alternative": "Trèfle blanc"
            },
            "Trèfle blanc": {
                "risk_level": "Faible",
                "default_yield_t_ha": 5.0,
                "price_eur_t": 150.0,
                "input_cost_eur_ha": 300.0,
                "justification": "Légumineuse fixatrice d'azote atmosphérique. Réduit immédiatement la facture d'engrais azotés.",
                "safer_alternative": None
            },
            "Féverole": {
                "risk_level": "Faible",
                "default_yield_t_ha": 3.5,
                "price_eur_t": 280.0,
                "input_cost_eur_ha": 400.0,
                "justification": "Autonomie en azote et débouchés protéagineux rémunérateurs en Europe.",
                "safer_alternative": None
            }
        }
    },
    "MDG": {
        "inflation_context": "Madagascar (Région Diana) 2025-2026 : baisse de 25% du cours du riz local et risque cyclonique récurrent de novembre à avril (systèmes dépressionnaires du Canal du Mozambique).",
        "crops": {
            "Riz pluvial": {
                "risk_level": "Élevé",
                "default_yield_t_ha": 2.8,
                "price_eur_t": 300.0,
                "input_cost_eur_ha": 380.0,
                "justification": "Le prix du riz sur les marchés locaux a baissé de 25% et les parcelles sont exposées aux cyclones et inondations cycloniques de novembre à avril.",
                "safer_alternative": "Manioc"
            },
            "Manioc": {
                "risk_level": "Faible",
                "default_yield_t_ha": 18.0,
                "price_eur_t": 85.0,
                "input_cost_eur_ha": 240.0,
                "justification": "Tubercules enfouis moins exposés aux vents cycloniques. Faibles coûts d'intrants et contribution possible à la sécurité alimentaire, sans garantie de rendement.",
                "safer_alternative": None
            },
            "Cacaoyer": {
                "risk_level": "Faible",
                "default_yield_t_ha": 1.0,
                "price_eur_t": 4800.0,
                "input_cost_eur_ha": 550.0,
                "justification": "Cacao d'origine Sambirano à très haute valeur ajoutée. Cours mondiaux exceptionnellement élevés en 2025-2026.",
                "safer_alternative": None
            },
            "Vanille": {
                "risk_level": "Moyen",
                "default_yield_t_ha": 0.3,
                "price_eur_t": 9500.0,
                "input_cost_eur_ha": 1200.0,
                "justification": "Forte valeur marchande mais volatilité historique des cours d'exportation et vulnérabilité mécanique aux cyclones.",
                "safer_alternative": "Cacaoyer"
            },
            "Caféier Robusta": {
                "risk_level": "Faible",
                "default_yield_t_ha": 1.1,
                "price_eur_t": 2600.0,
                "input_cost_eur_ha": 500.0,
                "justification": "Demande ferme et résilience arbustive après passage des intempéries.",
                "safer_alternative": None
            },
            "Patate douce": {
                "risk_level": "Faible",
                "default_yield_t_ha": 13.0,
                "price_eur_t": 140.0,
                "input_cost_eur_ha": 220.0,
                "justification": "Cycle court (3 à 4 mois) permettant d'esquiver la haute saison cyclonique.",
                "safer_alternative": None
            },
            "Arachide": {
                "risk_level": "Faible",
                "default_yield_t_ha": 1.8,
                "price_eur_t": 680.0,
                "input_cost_eur_ha": 320.0,
                "justification": "Légumineuse fixatrice d'azote avec un marché local d'huile et confiserie très porteur.",
                "safer_alternative": None
            },
            "Niébé (Cowpea)": {
                "risk_level": "Faible",
                "default_yield_t_ha": 1.4,
                "price_eur_t": 450.0,
                "input_cost_eur_ha": 180.0,
                "justification": "Culture vivrière très économe, idéale en rotation culturale.",
                "safer_alternative": None
            },
            "Maïs tropical": {
                "risk_level": "Moyen",
                "default_yield_t_ha": 2.8,
                "price_eur_t": 240.0,
                "input_cost_eur_ha": 280.0,
                "justification": "Sensible à la verse lors des rafales cycloniques et aux chenilles légionnaires.",
                "safer_alternative": "Manioc"
            },
            "Bananier plantain": {
                "risk_level": "Moyen",
                "default_yield_t_ha": 18.0,
                "price_eur_t": 220.0,
                "input_cost_eur_ha": 650.0,
                "justification": "Pseudo-troncs cassants en cas de cyclone de catégorie 1+, mais repousse rapide.",
                "safer_alternative": "Manioc"
            }
        }
    }
}


def get_crop_economic_data(plant: Plant, country: str) -> Dict[str, Any]:
    """Récupère les paramètres technico-économiques d'une culture."""
    ctry = "LUX" if country == "LUX" else "MDG"
    ctry_info = MARKET_RISK_KNOWLEDGE.get(ctry, MARKET_RISK_KNOWLEDGE["LUX"])
    crop_info = ctry_info["crops"].get(plant.name_fr, {})

    crop_key = plant.name_fr if plant.name_fr in ctry_info["crops"] else None
    french_risk = crop_info.get("risk_level", "Moyen")
    french_justification = crop_info.get(
        "justification", f"Standard market conditions for {plant.name_fr}."
    )
    safer_alt_fr = crop_info.get("safer_alternative")

    yield_t_ha = getattr(plant, "yield_t_ha", None) or crop_info.get("default_yield_t_ha", 4.0)
    price_eur_t = getattr(plant, "price_eur_t", None) or crop_info.get("price_eur_t", 250.0)
    input_cost_ha = getattr(plant, "input_cost_eur_ha", None) or crop_info.get("input_cost_eur_ha", 600.0)

    return {
        "yield_t_ha": round(float(yield_t_ha), 2),
        "price_eur_t": round(float(price_eur_t), 2),
        "price_low_eur_t": round(float(price_eur_t) * PRICE_BAND_LOW, 2),
        "price_high_eur_t": round(float(price_eur_t) * PRICE_BAND_HIGH, 2),
        "price_reference_date": PRICE_REFERENCE_DATE,
        "input_cost_eur_ha": round(float(input_cost_ha), 2),
        "risk_level": _risk_en(french_risk),
        "justification": JUSTIFICATION_EN.get(crop_key, french_justification),
        "safer_alternative": _crop_label(safer_alt_fr),
        # Internal-only values retained for deterministic matching; not part of the public schema.
        "crop_key": crop_key,
        "risk_level_raw": french_risk,
    }


def assess_market_risk(parcel_id: str, crop_name: str, db: Session) -> Dict[str, Any]:
    """
    Market-risk level (Low/Medium/High) from indicative price volatility and input-cost
    inflation for a crop on a parcel.

    Honesty rule (Mission 1.4): an unknown parcel ID raises an explicit error; there is
    no fallback to a default country that could attach risk evidence to the wrong parcel.
    """
    parcel = db.query(Parcel).filter(Parcel.id == parcel_id).first()
    if not parcel:
        raise ValueError(f"Parcel ID '{parcel_id}' not found; market risk cannot be assessed.")

    country = parcel.country or ("MDG" if parcel.latitude < 0 else "LUX")

    ctry_key = "LUX" if country == "LUX" else "MDG"
    ctry_data = MARKET_RISK_KNOWLEDGE.get(ctry_key, MARKET_RISK_KNOWLEDGE["LUX"])

    # Recherche de la culture par correspondance souple
    matched_crop = None
    clean_crop = crop_name.strip().lower()
    for name, data in ctry_data["crops"].items():
        if clean_crop in name.lower() or name.lower() in clean_crop:
            matched_crop = (name, data)
            break

    if not matched_crop:
        # Generic fallback; labels and justifications are English-only in the public payload.
        matched_crop = (crop_name, {
            "risk_level": "Moyen",
            "justification": f"Stable market conditions for {crop_name}.",
            "safer_alternative": "Colza d'hiver" if country == "LUX" else "Manioc"
        })

    french_name, data = matched_crop
    return {
        "parcel_id": parcel.id if parcel else parcel_id,
        "parcel_name": parcel.name if parcel else "Parcel",
        "country": country,
        "crop_name": _crop_label(french_name) or french_name,
        "crop_key": french_name,
        "risk_level": _risk_en(data["risk_level"]),
        "inflation_context": INFLATION_EN.get(ctry_key, ctry_data["inflation_context"]),
        "market_justification": JUSTIFICATION_EN.get(french_name, data["justification"]),
        "safer_alternative": _crop_label(data["safer_alternative"]),
        "data_status": "ESTIMATED",
        "sources": [
            "Statec & Ministry of Agriculture (Luxembourg) 2025-2026" if country == "LUX" else "INSTAT & DRAE Diana (Madagascar) 2025-2026",
            "FAO ECOCROP & international agricultural reference markets (indicative, not a live quote)"
        ]
    }


def calculate_expected_yield(parcel_id: str, db: Session, *, live_prices: bool = False) -> Dict[str, Any]:
    """
    Estimated yield (t/ha), total production (t), gross revenue (EUR / MGA) and
    net margin for each recommended crop on the parcel's actual area.

    Honesty rule (R-07): an unknown parcel ID returns an explicit error. There is
    deliberately no ``db.query(Parcel).first()`` fallback that would attach economic
    estimates to an arbitrary, possibly foreign, parcel.
    When ``live_prices=True``, Mission 1.4 live quotes are attached per crop; failure
    leaves the ESTIMATED reference band untouched and never blocks the estimate.
    """
    parcel = db.query(Parcel).filter(Parcel.id == parcel_id).first()
    if not parcel:
        return {
            "parcel_found": False,
            "error": f"Parcel ID '{parcel_id}' not found.",
            "data_status": "UNAVAILABLE",
        }

    area_ha = float(parcel.area_ha or 1.0)
    country = parcel.country or ("MDG" if parcel.latitude < 0 else "LUX")

    from app.engine import get_recommendation
    try:
        recs = get_recommendation(parcel.id, db)
    except Exception as e:
        logger.warning(f"Recommandations non disponibles pour l'estimation économique : {e}")
        recs = []

    economic_items = []
    currency = "EUR" if country == "LUX" else "MGA"

    for r in recs:
        plant = db.query(Plant).filter(Plant.id == r.plant_id).first()
        if not plant:
            continue

        eco_data = get_crop_economic_data(plant, country)
        yield_t_ha = eco_data["yield_t_ha"]
        total_prod_t = round(yield_t_ha * area_ha, 2)
        price_eur_t = eco_data["price_eur_t"]

        # Mission 1.4: optional live market quote attached alongside the ESTIMATED band.
        market_quote = None
        if live_prices:
            try:
                from app.market_service import get_crop_price_quote
                market_quote = get_crop_price_quote(plant, country)
            except Exception as exc:  # network degradation must not block estimates
                logger.warning("Live market quote unavailable for %s: %s", plant.name_fr, exc)

        gross_rev_eur = round(total_prod_t * price_eur_t, 2)
        input_cost_total_eur = round(eco_data["input_cost_eur_ha"] * area_ha, 2)
        net_margin_eur = round(gross_rev_eur - input_cost_total_eur, 2)
        gross_rev_mga = round(gross_rev_eur * EUR_TO_MGA, 0) if country == "MDG" else None

        # Score de rentabilité normalisé (marge nette à l'hectare)
        net_margin_per_ha = net_margin_eur / max(0.1, area_ha)
        profitability_score = min(100.0, max(0.0, round(50.0 + (net_margin_per_ha / 50.0), 1)))

        economic_items.append({
            "plant_id": plant.id,
            "crop_name": _crop_label(plant.name_fr) or plant.name_fr,
            "crop_key": plant.name_fr,
            "scientific_name": plant.scientific_name,
            "area_ha": area_ha,
            "yield_t_ha": yield_t_ha,
            "expected_yield_t": total_prod_t,
            "price_eur_t": price_eur_t,
            "price_low_eur_t": eco_data["price_low_eur_t"],
            "price_high_eur_t": eco_data["price_high_eur_t"],
            "price_reference_date": eco_data["price_reference_date"],
            "gross_revenue_eur": gross_rev_eur,
            "gross_revenue_mga": gross_rev_mga,
            "input_cost_eur_ha": eco_data["input_cost_eur_ha"],
            "input_cost_total_eur": input_cost_total_eur,
            "net_margin_eur": net_margin_eur,
            "profitability_score": profitability_score,
            "market_risk": eco_data["risk_level"],
            "market_risk_justification": eco_data["justification"],
            "safer_alternative": eco_data["safer_alternative"],
            "market_quote": market_quote,
        })

    ctry_key = "LUX" if country == "LUX" else "MDG"
    return {
        "parcel_id": parcel.id,
        "parcel_name": parcel.name,
        "country": country,
        "area_ha": area_ha,
        "elevation_m": getattr(parcel, "elevation_m", 250.0),
        "slope_pct": getattr(parcel, "slope_pct", 2.0),
        "currency": currency,
        "crops_economics": economic_items,
        "price_reference_date": PRICE_REFERENCE_DATE,
        "prices_are_internal_estimate": True,
        "data_status": "ESTIMATED",
        "live_prices_enabled": live_prices,
        "inflation_context": INFLATION_EN.get(ctry_key, ""),
        "sources": [
            "Statec (Luxembourg) 2025-2026" if country == "LUX" else "INSTAT Madagascar 2025-2026",
            "FAO ECOCROP indicative economic reference; official prices must be confirmed before a financial decision"
        ]
    }
