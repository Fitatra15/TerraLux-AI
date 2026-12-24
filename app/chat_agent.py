"""
TerraLux AI — Agent IA Conversationnel avec LLM Avancé (Qwen 2.5) & Function Calling (chat_agent.py)
Architecture souveraine et temps réel :
1. Client OpenAI connecté à OVHcloud AI Endpoints (Qwen2.5-72B-Instruct) / Groq / OpenAI
2. Function Calling complet : get_parcel_diagnosis, get_weather_forecast, get_disease_risk,
   get_crop_recommendation, get_crop_history, get_soil_richness
3. Prompt système agronomique strict avec obligation d'ancrage dans les données réelles
4. Boucle agentique bi-directionnelle (Agentic Loop) avec exécution des outils et synthèse
5. Mémoire conversationnelle des 5 derniers échanges
6. Guardrails de sécurité (zéro posologie pesticide chimique, aucun conseil médical)
"""
import os
import re
import json
import logging
import hashlib
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from openai import OpenAI

from app.config import settings
from app.models import (
    Parcel, Plant, PlantCountry, Observation, Event,
    CropHistory, Recommendation, DiseaseRisk,
    ChatSession, ChatMessage, ChatFeedback, LLMAudit
)
from app.engine import get_recommendation
from app.soil_intelligence import get_soil_profile
from app.leaf_diagnosis import diagnose_image_bytes
from app.context_fusion import contextualize_diagnosis
from app.realtime_weather import (
    get_realtime_weather_open_meteo,
    get_realtime_soil_moisture_sport_lis,
    get_near_realtime_cyclone_threats,
    get_nasa_power_latest_data
)

logger = logging.getLogger("terralux.chat_agent")

# =============================================================================
# 1. INITIALISATION DU LLM — Groq prioritaire, sinon moteur de règles local
# Aucun client externe n'est construit sans clé : le repli agronomique reste seul actif.
# =============================================================================
OVH_BASE_URL = os.getenv("OVH_AI_BASE_URL", "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1")
OVH_API_KEY = os.getenv("OVH_AI_TOKEN")
MODEL_NAME = os.getenv("LLM_MODEL", "Qwen2.5-72B-Instruct")

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

openai_client = None
ACTIVE_MODEL = "rule-engine-local"
EXTERNAL_LLM_AVAILABLE = False

if GROQ_API_KEY:
    openai_client = OpenAI(
        base_url="https://api.groq.com/openai/v1",
        api_key=GROQ_API_KEY
    )
    ACTIVE_MODEL = os.getenv("LLM_MODEL", "llama-3.3-70b-versatile")
    EXTERNAL_LLM_AVAILABLE = True
elif OPENAI_API_KEY:
    openai_client = OpenAI(
        base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
        api_key=OPENAI_API_KEY
    )
    ACTIVE_MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")
    EXTERNAL_LLM_AVAILABLE = True
elif OVH_API_KEY:
    openai_client = OpenAI(base_url=OVH_BASE_URL, api_key=OVH_API_KEY)
    ACTIVE_MODEL = MODEL_NAME
    EXTERNAL_LLM_AVAILABLE = True

# =============================================================================
# CHARGEMENT DU RÉFÉRENTIEL KNOWLEDGE BASE (500 QUESTIONS / RAG SOUVERAIN)
# =============================================================================
KB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "knowledge_base.json")
KNOWLEDGE_BASE: List[Dict[str, Any]] = []
try:
    if os.path.exists(KB_PATH):
        with open(KB_PATH, "r", encoding="utf-8") as f:
            KNOWLEDGE_BASE = json.load(f)
        logger.info(f"Base de connaissances chargée : {len(KNOWLEDGE_BASE)} Q&A indexées.")
except Exception as e:
    logger.warning(f"Impossible de charger knowledge_base.json : {e}")

def query_knowledge_base(message: str) -> Optional[str]:
    """
    Queries the reference Q&A knowledge base.
    Strict English policy: always returns English answers (never French/Malagasy).
    """
    if not message or not KNOWLEDGE_BASE:
        return None

    clean = message.lower().strip()
    tokens = set(re.findall(r'\b[a-zA-Zà-ÿ]{3,}\b', clean))

    for item in KNOWLEDGE_BASE:
        q_clean = item["question"].lower().strip()
        if q_clean == clean or (len(q_clean) >= 15 and q_clean in clean):
            return item.get("answer_en") or item.get("answer")

        raw_variants = item.get("variants", [])
        if isinstance(raw_variants, str):
            raw_variants = [raw_variants]
        elif not isinstance(raw_variants, list):
            raw_variants = []

        for v in raw_variants:
            if not isinstance(v, str):
                continue
            v_clean = v.lower().strip()
            if len(v_clean) >= 8 and (v_clean == clean or (len(v_clean) >= 18 and v_clean in clean)):
                return item.get("answer_en") or item.get("answer")

        kw_set = set(k.lower() for k in item.get("keywords", []) if isinstance(k, str) and len(k) >= 3)
        common = tokens.intersection(kw_set)
        if len(common) >= 3 and len(tokens) <= 6:
            return item.get("answer_en") or item.get("answer")

    return None

# =============================================================================
# 2. SYSTEM PROMPT (ENGLISH-ONLY)
# =============================================================================
SYSTEM_PROMPT = (
    "You are TerraLux AI's senior agronomic and economic assistant. You communicate with farmers, landowners, and agricultural decision-makers. "
    "Your mission is to help them understand their parcels, soil properties, weather conditions, crop suitability, and economic returns.\n\n"
    "STRICT BEHAVIOR RULES:\n"
    "- ALWAYS answer strictly in English, regardless of the language of the user's question.\n"
    "- STRICT WEATHER ROUTING: If the user asks about the weather, today's conditions, rain, temperature, or forecasts, YOU MUST use get_weather_forecast to retrieve real NASA POWER and Open-Meteo data. NEVER discuss crop rotation unless the user explicitly asks about rotation.\n"
    "- ZERO HARDCODED LISTS: When recommending what to plant or which trees/crops to select, use real tools and search_web_tavily to find up-to-date data, verified against ISRIC SoilGrids pedology.\n"
    "- STRICT PARCEL CONTEXT: Only discuss the active parcel. If the parcel is in Madagascar (Antsiranana/Diana), NEVER mention Luxembourg. If the parcel is in Luxembourg, NEVER mention Madagascar.\n"
    "- When recommending a crop or analyzing returns, ALWAYS specify: (1) expected yield in t/ha and total t for user's acreage, (2) gross revenue estimated in EUR or MGA, (3) market risk level (Low/Medium/High) due to input costs and price volatility. If risk is high, propose a safer alternative. Cite recent 2025-2026 data.\n"
    "- Be natural, warm, educational, and concise (< 150 words).\n\n"
    "SAFETY GUARDRAILS:\n"
    "1. NEVER prescribe synthetic chemical pesticide/herbicide dosages. Direct users to official agencies (ASTA in Luxembourg, DRAE in Madagascar).\n"
    "2. NEVER provide medical or veterinary advice.\n"
    "3. NEVER promise absolute yields: always express yields as probabilistic trends given climatic variability."
)

# =============================================================================
# 3. DÉFINITION DES OUTILS (FUNCTION CALLING AU FORMAT OPENAI / QWEN)
# =============================================================================
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_parcel_by_name",
            "description": "Searches for a parcel in the database by name, city, or region (e.g., 'Antsiranana', 'Diego', 'Luxembourg-ville', 'Esch-sur-Alzette', 'Nosy Be', 'Ambanja', 'Kirchberg'). Returns the exact parcel_id.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Parcel name, city, or region mentioned by the user"}
                },
                "required": ["name"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_parcel_diagnosis",
            "description": "Retrieves the full parcel diagnosis (soil properties, resilience indicators, and climate).",
            "parameters": {
                "type": "object",
                "properties": {
                    "parcel_id": {"type": "string", "description": "Agricultural parcel identifier"}
                },
                "required": ["parcel_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_weather_forecast",
            "description": "Retrieves NASA POWER data for the past 7 days and Open-Meteo forecasts for the next 7 days (temperature, rain, humidity).",
            "parameters": {
                "type": "object",
                "properties": {
                    "parcel_id": {"type": "string", "description": "Parcel identifier"}
                },
                "required": ["parcel_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_disease_risk",
            "description": "Retrieves rule-based foliar disease and pathogen watch indicators (late blight, rice blast, Septoria leaf blotch) based on recent weather.",
            "parameters": {
                "type": "object",
                "properties": {
                    "parcel_id": {"type": "string", "description": "Parcel identifier"}
                },
                "required": ["parcel_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_crop_recommendation",
            "description": "Retrieves the Top 3 recommended crops with supporting agronomic justifications (NASA climate fit, SoilGrids soil profile, crop rotation).",
            "parameters": {
                "type": "object",
                "properties": {
                    "parcel_id": {"type": "string", "description": "Parcel identifier"}
                },
                "required": ["parcel_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_crop_history",
            "description": "Retrieves the parcel's planting history over the past 3 years to check crop rotation.",
            "parameters": {
                "type": "object",
                "properties": {
                    "parcel_id": {"type": "string", "description": "Parcel identifier"}
                },
                "required": ["parcel_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_soil_richness",
            "description": "Retrieves detailed soil properties: pH, soil organic carbon (SOC), nitrogen, CEC, texture, and ISRIC SoilGrids WRB class.",
            "parameters": {
                "type": "object",
                "properties": {
                    "parcel_id": {"type": "string", "description": "Parcel identifier"}
                },
                "required": ["parcel_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_past_events",
            "description": "Retrieves historical climatic events (droughts, cyclones, floods) and active alerts for the parcel.",
            "parameters": {
                "type": "object",
                "properties": {
                    "parcel_id": {"type": "string", "description": "Parcel identifier"}
                },
                "required": ["parcel_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_crop_details",
            "description": "Looks up the FAO ECOCROP reference sheet for a crop species (optimal temperature, rainfall, and soil pH).",
            "parameters": {
                "type": "object",
                "properties": {
                    "crop_name": {"type": "string", "description": "Common name of the crop (English or French)"}
                },
                "required": ["crop_name"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "diagnose_leaf_image",
            "description": "Checks a leaf-image analysis request with soil and climate contextualization.",
            "parameters": {
                "type": "object",
                "properties": {
                    "parcel_id": {"type": "string", "description": "Parcel identifier"}
                },
                "required": ["parcel_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "calculate_expected_yield",
            "description": "Computes indicative expected yield (t/ha and total t), gross revenue estimate (EUR or MGA), and net margin for the parcel area.",
            "parameters": {
                "type": "object",
                "properties": {
                    "parcel_id": {"type": "string", "description": "Parcel identifier."}
                }
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "assess_market_risk",
            "description": "Assesses indicative market risk (Low/Medium/High) for a crop considering input-cost inflation and price volatility.",
            "parameters": {
                "type": "object",
                "properties": {
                    "parcel_id": {"type": "string", "description": "Parcel identifier."},
                    "crop_name": {"type": "string", "description": "Crop name (e.g., 'Winter wheat', 'Rapeseed', 'Upland rice', 'Cassava', 'Potato')."}
                },
                "required": ["crop_name"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_web_tavily",
            "description": "Performs a live web search via Tavily to retrieve recent, dynamic agronomical, pedological, market or climate data. Must be used when asked what to plant or which tree or crop to use.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query keywords (e.g. 'drought resistant tree species Ferralsol Diana Madagascar')"}
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "query_local_database",
            "description": "Queries the local database for parcel diagnosis, soil properties, historical events, and economics.",
            "parameters": {
                "type": "object",
                "properties": {
                    "parcel_id": {"type": "string", "description": "ID of the parcel"}
                },
                "required": ["parcel_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "delete_parcel",
            "description": "Deletes a parcel from the database permanently.",
            "parameters": {
                "type": "object",
                "properties": {
                    "parcel_id": {"type": "string", "description": "ID of the parcel to delete"}
                },
                "required": ["parcel_id"]
            }
        }
    }
]


# =============================================================================
# 4. EXÉCUTION DES FONCTIONS PYTHON SUR LA BASE DE DONNÉES ET LES APIS
# =============================================================================
def search_parcel_by_name(query_name: str, db: Session, user_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Searches for a parcel by name, commune, city, locality, or region.
    When user_id is provided, strictly restricts results to parcels owned by user_id
    and never auto-creates unowned parcels.
    """
    if not query_name or not query_name.strip():
        return {"parcel_id": None, "found": False, "message": "Empty search query."}

    clean_q = query_name.strip().lower()
    p_query = db.query(Parcel)
    if user_id is not None:
        p_query = p_query.filter(Parcel.user_id == user_id)
    parcels = p_query.all()
    if not parcels:
        return {"parcel_id": None, "found": False, "message": "No parcels registered for this account."}

    # 1. Vérification hiérarchie administrative officielle du Luxembourg (SIG)
    from app.luxembourg_geo import get_luxembourg_hierarchy, get_region_from_city
    lux_info = get_luxembourg_hierarchy(clean_q, db)

    best_match = None

    if lux_info:
        loc_name = lux_info["locality"].lower()
        comm_name = lux_info["commune"].lower()
        cant_name = lux_info["canton"].lower()
        reg_nat = lux_info["region_natural"]

        # Recherche de parcelle existante correspondant à la localité, commune ou canton
        for p in parcels:
            if p.country == "LUX":
                p_n = p.name.lower()
                p_c = (getattr(p, "canton", "") or "").lower()
                p_r = (p.region or "").lower()
                if (loc_name in p_n or comm_name in p_n or cant_name in p_n or
                    cant_name in p_c or cant_name in p_r):
                    best_match = p
                    break

        # Recherche dans la même région naturelle si pas de correspondance directe
        if not best_match:
            for p in parcels:
                if p.country == "LUX" and getattr(p, "region_natural", None) == reg_nat:
                    best_match = p
                    break

        # Only allow auto-creation for internal non-user-scoped calls (never orphaned in user context)
        if not best_match and user_id is None:
            best_match = Parcel(
                name=f"Exploitation {lux_info['locality']}",
                latitude=lux_info["latitude"],
                longitude=lux_info["longitude"],
                country="LUX",
                region=f"Canton de {lux_info['canton']}",
                region_natural=reg_nat,
                canton=f"Canton de {lux_info['canton']}",
                area_ha=7.0
            )
            db.add(best_match)
            db.commit()
            db.refresh(best_match)

    # 2. Dictionnaire d'alias et synonymes (Madagascar & Luxembourg)
    if not best_match:
        aliases = {
            "antsiranana": ["antsiranana", "diego", "diego-suarez", "diego suarez"],
            "esch": ["esch", "esch-sur-alzette", "esch/alzette", "alzette"],
            "luxembourg": ["luxembourg", "luxembourg-ville", "lux-ville", "kirchberg"],
            "nosy be": ["nosy be", "nosy-be", "nosybe", "hell-ville"],
            "ambanja": ["ambanja", "sambirano"],
            "ambilobe": ["ambilobe"],
            "clervaux": ["clervaux", "eislek", "oesling", "wilwerdange", "troisvierges", "eselborn"]
        }

        for target_key, keywords in aliases.items():
            if any(kw in clean_q for kw in keywords):
                for p in parcels:
                    p_name_lower = p.name.lower()
                    p_reg_lower = (p.region or "").lower()
                    if any(kw in p_name_lower or kw in p_reg_lower for kw in keywords):
                        best_match = p
                        break
            if best_match:
                break

    # 3. Correspondance directe mot-à-mot sur p.name, p.canton ou p.region
    if not best_match:
        words = [w for w in re.split(r"[\s,\'-]+", clean_q) if len(w) >= 4 and w not in [
            "dans", "pour", "vers", "avec", "mon", "parcelle", "terrain", "champ", "salut", "comment", "pourquoi", "quelles", "quelle"
        ]]
        for p in parcels:
            p_name = p.name.lower()
            p_reg = (p.region or "").lower()
            p_cant = (getattr(p, "canton", "") or "").lower()
            if any(w in p_name or w in p_reg or w in p_cant for w in words):
                best_match = p
                break

    if best_match:
        out = {
            "parcel_id": best_match.id,
            "name": best_match.name,
            "region": best_match.region,
            "country": best_match.country,
            "latitude": best_match.latitude,
            "longitude": best_match.longitude,
            "region_natural": getattr(best_match, "region_natural", None) or get_region_from_city(best_match.name),
            "canton": getattr(best_match, "canton", None),
            "found": True
        }
        if lux_info:
            out["administrative_hierarchy"] = {
                "locality": lux_info["locality"],
                "commune": lux_info["commune"],
                "canton": lux_info["canton"],
                "region_natural": lux_info["region_natural"],
                "is_city": lux_info["is_city"]
            }
        return out

    return {
        "parcel_id": None,
        "found": False,
        "message": f"No parcel found matching '{query_name}'."
    }


def execute_backend_function(name: str, args: Dict[str, Any], db: Session, user_id: Optional[str] = None) -> Dict[str, Any]:
    """Executes backend tools connected to the database and external APIs with strict owner isolation."""
    # 0. search_parcel_by_name (Dynamic search by name or locality)
    if name == "search_parcel_by_name":
        search_query = args.get("name") or args.get("query") or ""
        return search_parcel_by_name(search_query, db, user_id=user_id)

    parcel_id = args.get("parcel_id")
    parcel = None
    if parcel_id:
        p_query = db.query(Parcel).filter(Parcel.id == parcel_id)
        if user_id is not None:
            p_query = p_query.filter(Parcel.user_id == user_id)
        parcel = p_query.first()
        if user_id is not None and not parcel and name != "get_crop_details":
            return {"error": "Access denied to this parcel."}
    if not parcel and user_id is None:
        parcel = db.query(Parcel).first()
        if parcel:
            parcel_id = parcel.id
    elif not parcel and user_id is not None:
        parcel = db.query(Parcel).filter(Parcel.user_id == user_id).first()
        if parcel:
            parcel_id = parcel.id

    if not parcel and name not in {"get_crop_details", "search_web_tavily"}:
        return {"error": "Data unavailable for this request."}

    # 1. get_parcel_diagnosis (Sol, Résilience, Diagnostic Global & Cultures Recommandées)
    if name in ["get_parcel_diagnosis", "get_crop_recommendation"]:
        soil = get_soil_profile(parcel.id, db)
        wrb = (soil.get("wrb_class") if soil else None) or ("Cambisol calcaro-eutrique" if parcel.country == "LUX" else "Ferralsol rhodi-lixique")
        richness = soil.get("richness_index", 78.0) if soil else 78.0
        ph = soil.get("properties", {}).get("ph", {}).get("value", 6.4) if soil else 6.4
        
        recs = []
        try:
            recs = get_recommendation(parcel.id, db)
        except Exception:
            logger.debug("Recommendation lookup failed for parcel %s", parcel.id, exc_info=True)
            recs = []

        return {
            "parcel_id": parcel.id,
            "parcel_name": parcel.name,
            "country": parcel.country,
            "region": parcel.region,
            "region_natural": getattr(parcel, "region_natural", None),
            "canton": getattr(parcel, "canton", None),
            "area_ha": parcel.area_ha,
            "soil_classification_wrb": wrb,
            "soil_ph": ph,
            "soil_richness_score": richness,
            "resilience_status": "Internal resilience passport estimate available",
            "top_crops": [
                {"name": r.name, "score": r.score, "reasons": r.reasons.model_dump()}
                for r in recs
            ],
            "top3_crops": [
                {
                    "rank": idx + 1,
                    "name": r.name,
                    "suitability_score": r.score,
                    "positive_reasons": r.reasons.positive,
                    "rotation_status": r.reasons.rotation
                }
                for idx, r in enumerate(recs[:3])
            ],
            "sources": ["SoilGrids (ISRIC 250m)", "NASA POWER", "FAO ECOCROP"]
        }

    # 2. get_weather_forecast (NASA 7 jours passés + Open-Meteo 7 jours futurs)
    elif name == "get_weather_forecast":
        lat, lon = parcel.latitude, parcel.longitude
        # 7 jours passés certifiés NASA POWER (avec marge de sécurité J-4)
        nasa_recent = get_nasa_power_latest_data(lat, lon, days=7)
        # 7 jours à venir Open-Meteo
        live_w = get_realtime_weather_open_meteo(lat, lon)
        curr = live_w.get("current", {})
        forecast_7d = live_w.get("daily_forecast_7d", [])
        sport_lis = get_realtime_soil_moisture_sport_lis(lat, lon)

        return {
            "parcel_id": parcel.id,
            "parcel_name": parcel.name,
            "current_conditions": {
                "temperature_c": curr.get("temperature_c"),
                "relative_humidity_pct": curr.get("relative_humidity_2m"),
                "precipitation_mm": curr.get("precipitation", 0.0),
                "wind_speed_kmh": curr.get("wind_speed_10m")
            },
            "past_7_days_nasa_power": nasa_recent,
            "forecast_next_7_days": forecast_7d[:7],
            "soil_moisture_sport_lis_percentile": sport_lis.get("sport_lis_percentile"),
            "drought_alert": sport_lis.get("status"),
            "short_term_alerts": live_w.get("short_term_alerts", []),
            "sources": ["NASA POWER (past 7 days)", "Open-Meteo (next 7 days)", "NASA SPoRT-LIS"]
        }

    # 3. get_disease_risk (Pathogen watch)
    elif name == "get_disease_risk":
        live_w = get_realtime_weather_open_meteo(parcel.latitude, parcel.longitude)
        curr = live_w.get("current", {})
        temp = curr.get("temperature_c") or (12.0 if parcel.country == "LUX" else 27.0)
        rh = curr.get("relative_humidity_pct") or 78.0

        diseases = []
        if parcel.country == "LUX":
            blight_risk = "High" if (rh >= 75.0 and 12.0 <= temp <= 25.0) else "Moderate"
            diseases.append({
                "disease": "Late blight / downy mildew (Phytophthora infestans / Plasmopara viticola)",
                "risk_level": blight_risk,
                "favorable_factors": f"Relative humidity {rh:.0f}%, temperature {temp:.1f}°C",
                "agronomic_advice": "Improve row aeration and preventive leaf thinning",
                "source": "NASA POWER & Open-Meteo"
            })
            diseases.append({
                "disease": "Wheat Septoria leaf blotch (Zymoseptoria tritici)",
                "risk_level": "Moderate" if rh >= 70.0 else "Low",
                "favorable_factors": f"Persistent relative humidity ({rh:.0f}%)",
                "agronomic_advice": "Choose resistant varieties and extend crop rotation",
                "source": "NASA POWER & Open-Meteo"
            })
        else:
            blast_risk = "High" if (rh >= 80.0 and temp >= 24.0) else "Moderate"
            diseases.append({
                "disease": "Rice blast (Magnaporthe oryzae)",
                "risk_level": blast_risk,
                "favorable_factors": f"Warm ({temp:.1f}°C) and very humid ({rh:.0f}%) tropical conditions",
                "agronomic_advice": "Manage water depth carefully and balance nitrogen fertilization",
                "source": "NASA POWER & Open-Meteo"
            })
            diseases.append({
                "disease": "Foliar anthracnose (Colletotrichum spp.)",
                "risk_level": "Moderate" if rh >= 75.0 else "Low",
                "favorable_factors": f"Relative humidity {rh:.0f}%",
                "agronomic_advice": "Prune shade trees in cocoa plantations to improve airflow",
                "source": "NASA POWER & Open-Meteo"
            })

        return {
            "parcel_id": parcel.id,
            "parcel_name": parcel.name,
            "ambient_temperature": f"{temp:.1f}°C",
            "ambient_humidity": f"{rh:.0f}%",
            "diseases": diseases,
            "sources": ["NASA POWER", "Open-Meteo"]
        }

    # 4. get_crop_recommendation (Top 3 Recommended Crops)
    elif name == "get_crop_recommendation":
        try:
            recs = get_recommendation(parcel.id, db)
            return {
                "parcel_id": parcel.id,
                "parcel_name": parcel.name,
                "top3_crops": [
                    {
                        "rank": idx + 1,
                        "name": r.name,
                        "suitability_score": r.score,
                        "positive_reasons": r.reasons.positive,
                        "rotation_status": r.reasons.rotation
                    }
                    for idx, r in enumerate(recs[:3])
                ],
                "sources": ["NASA POWER", "SoilGrids", "FAO ECOCROP"]
            }
        except Exception as e:
            logger.warning(f"Recommendation error: {e}")
            return {"error": "Data unavailable for this period; please try again later."}

    # 5. get_crop_history (Planting History & Rotation)
    elif name == "get_crop_history":
        histories = (
            db.query(CropHistory)
            .filter(CropHistory.parcel_id == parcel.id)
            .order_by(CropHistory.year.desc())
            .all()
        )
        if not histories:
            return {
                "parcel_id": parcel.id,
                "parcel_name": parcel.name,
                "history": [],
                "rotation_status": "No prior crop recorded over the past 3 years. Parcel is suitable to start a fresh rotation.",
                "source": "TerraLux AI Crop Register"
            }

        entries = []
        for h in histories:
            plant = db.query(Plant).filter(Plant.id == h.plant_id).first()
            entries.append({
                "year": h.year,
                "season": h.season,
                "crop": (plant.name_en or plant.name_fr) if plant else "Reported crop",
                "family": plant.family if plant else "Unknown",
                "source": h.source
            })

        return {
            "parcel_id": parcel.id,
            "parcel_name": parcel.name,
            "history": entries,
            "source": "TerraLux AI Crop Register"
        }

    # 6. get_soil_richness (Detailed Soil Profile)
    elif name == "get_soil_richness":
        prof = get_soil_profile(parcel.id, db)
        if not prof:
            return {"error": "ISRIC SoilGrids data unavailable for this parcel."}
        prof["source"] = "SoilGrids (ISRIC 250m)"
        prof["parcel_name"] = parcel.name
        return prof

    # 7. get_past_events (Historical Climate Events & Cyclones)
    elif name == "get_past_events":
        db_events = db.query(Event).filter(Event.parcel_id == parcel.id).all()
        events_list = [
            {
                "type": e.type,
                "start_date": str(e.start_date) if e.start_date else None,
                "end_date": str(e.end_date) if e.end_date else None,
                "source": e.source or "NASA POWER / NOAA IBTrACS",
                "confidence": e.confidence
            }
            for e in db_events
        ]
        cyclones = get_near_realtime_cyclone_threats(parcel.latitude, parcel.longitude, max_radius_km=1500.0)
        return {
            "parcel_id": parcel.id,
            "parcel_name": parcel.name,
            "historical_events": events_list,
            "active_cyclone_threats": cyclones,
            "sources": ["NASA POWER", "NOAA IBTrACS", "NASA Disasters & GDACS"]
        }

    # 8. get_crop_details (FAO ECOCROP Sheet)
    elif name == "get_crop_details":
        crop_name = args.get("crop_name", "Maize")
        plant = db.query(Plant).filter(Plant.name_en.ilike(f"%{crop_name}%")).first()
        if not plant:
            plant = db.query(Plant).filter(Plant.name_fr.ilike(f"%{crop_name}%")).first()
        if plant:
            return {
                "name": plant.name_en or plant.name_fr,
                "scientific_name": plant.scientific_name,
                "family": plant.family,
                "type": plant.type,
                "temp_optimum": f"{plant.temp_min}-{plant.temp_max}°C",
                "rain_optimum": f"{plant.rain_min}-{plant.rain_max} mm",
                "ph_optimum": f"{plant.ph_min}-{plant.ph_max}",
                "source": "FAO ECOCROP"
            }
        return {"error": f"Crop '{crop_name}' not found in FAO ECOCROP."}

    # 9. diagnose_leaf_image (Diagnostic Foliaire Vision)
    elif name == "diagnose_leaf_image":
        leaf_res = diagnose_image_bytes(None)
        if parcel:
            return contextualize_diagnosis(leaf_res, parcel.id, db)
        return leaf_res

    # 10. calculate_expected_yield (Rendement, Production, Revenu Brut & Marge Nette)
    elif name == "calculate_expected_yield":
        from app.economics import calculate_expected_yield as calc_yield
        return calc_yield(parcel.id, db)

    # 11. assess_market_risk (Risque Marché, Inflation Intrants & Alternatives)
    elif name == "assess_market_risk":
        from app.economics import assess_market_risk as assess_risk
        crop_n = args.get("crop_name") or args.get("crop") or "Blé d'hiver"
        return assess_risk(parcel.id, crop_n, db)

    # 12. search_web_tavily (Live dynamic web search)
    elif name == "search_web_tavily":
        from app.dynamic_engine import DynamicDataEngine
        query_str = args.get("query") or args.get("search_query") or ""
        return DynamicDataEngine.search_tavily(query_str)

    # 13. query_local_database (Consolidated local database query)
    elif name == "query_local_database":
        from app.dynamic_engine import DynamicDataEngine
        target_pid = args.get("parcel_id") or (parcel.id if parcel else "")
        diag = execute_backend_function("get_parcel_diagnosis", {"parcel_id": target_pid}, db, user_id=user_id)
        if "error" in diag:
            return diag
        events = DynamicDataEngine.get_dynamic_past_events(target_pid, db)
        return {
            "parcel_id": target_pid,
            "diagnosis": diag,
            "events": events.get("events", [])[:3],
            "status": "success"
        }

    # 14. delete_parcel (Parcel deletion — disabled without authenticated owner)
    elif name == "delete_parcel":
        if not user_id:
            return {"status": "error", "error": "Authentication required to delete a parcel."}
        target_pid = args.get("parcel_id") or (parcel.id if parcel else "")
        p_to_del = db.query(Parcel).filter(Parcel.id == target_pid).first()
        if not p_to_del:
            return {"status": "error", "error": f"Parcel {target_pid} not found."}
        if not p_to_del.user_id or p_to_del.user_id != user_id:
            return {"status": "error", "error": "Access denied to this parcel."}
        from app.models import (
            CropHistory, SoilProfile, Observation, Event,
            Recommendation, DiseaseRisk, Alert, ResiliencePassport, ChatSession
        )
        from app.photo_utils import delete_parcel_photo_records_and_files
        try:
            delete_parcel_photo_records_and_files(target_pid, db)
            db.query(SoilProfile).filter(SoilProfile.parcel_id == target_pid).delete(synchronize_session=False)
            db.query(Observation).filter(Observation.parcel_id == target_pid).delete(synchronize_session=False)
            db.query(Event).filter(Event.parcel_id == target_pid).delete(synchronize_session=False)
            db.query(CropHistory).filter(CropHistory.parcel_id == target_pid).delete(synchronize_session=False)
            db.query(Recommendation).filter(Recommendation.parcel_id == target_pid).delete(synchronize_session=False)
            db.query(DiseaseRisk).filter(DiseaseRisk.parcel_id == target_pid).delete(synchronize_session=False)
            db.query(Alert).filter(Alert.parcel_id == target_pid).delete(synchronize_session=False)
            db.query(ResiliencePassport).filter(ResiliencePassport.parcel_id == target_pid).delete(synchronize_session=False)
            db.query(ChatSession).filter(ChatSession.parcel_id == target_pid).update({"parcel_id": None}, synchronize_session=False)
            db.delete(p_to_del)
            db.commit()
            return {"status": "success", "message": f"Parcel {target_pid} deleted successfully."}
        except Exception as exc:
            db.rollback()
            return {"status": "error", "error": f"Error deleting parcel: {exc}"}

    return {"error": f"Unknown tool '{name}'."}


# =============================================================================
# 5. SYNTHÈSE DES DONNÉES EN LANGAGE NATUREL (FALLBACK SOUVERAIN FIABLE)
# =============================================================================
def synthesize_tool_response(name: str, res: Dict[str, Any], user_message: str) -> str:
    """
    Produces a concise, factual, English-only response (< 150 words) with data source citations.
    Used whenever no external LLM is configured or when an external call fails.
    """
    if "error" in res:
        return f"Data currently unavailable: {res['error']}"

    if name in ["get_parcel_diagnosis", "get_crop_recommendation"]:
        if "rotation" in user_message.lower():
            return (
                f"Crop rotation is an essential agronomic lever for '{res.get('parcel_name')}': "
                f"alternating botanical families breaks pest and disease cycles, preserves soil organic matter, "
                f"and optimizes water use. Sources: TerraLux AI Agronomic Engine, ISRIC SoilGrids & FAO ECOCROP."
            )

        crops = res.get("top3_crops") or [
            {
                "name": c["name"],
                "suitability_score": c.get("score", 85),
                "positive_reasons": c.get("reasons", {}).get("positive", ["Agronomic suitability match"])
            }
            for c in res.get("top_crops", [])
        ]

        crop_keywords = [
            "quoi", "que planter", "planter", "plante", "plantes", "semer", "semis", "mettre",
            "culture", "cultures", "pourquoi", "recommand", "conseil", "conseiller", "conseillez",
            "terrain", "champ", "parcelle", "faire", "perdu", "choisir", "choix", "manioc", "mais",
            "maïs", "riz", "blé", "ble", "cacao", "pomme de terre", "adéquation", "variété", "recolte", "récolte",
            "what to plant", "crop", "crops", "recommend", "plant", "grow"
        ]
        is_crop_query = any(w in user_message.lower() for w in crop_keywords)

        if crops and is_crop_query:
            target = None
            for c in crops:
                if any(word in c["name"].lower() for word in ["maïs", "corn", "mais", "riz", "rice", "blé", "wheat", "cacao", "manioc", "cassava", "pomme de terre", "potato"]):
                    if any(word in user_message.lower() for word in ["maïs", "corn", "mais", "riz", "rice", "blé", "wheat", "cacao", "manioc", "cassava", "pomme de terre", "potato"]):
                        target = c
                        break
            if not target:
                target = crops[0]

            top_names = ", ".join([c["name"] for c in crops[:3]])
            reasons_txt = "; ".join(target.get("positive_reasons", [])[:2])
            return (
                f"For your field at '{res.get('parcel_name')}', based on soil properties ({res.get('soil_classification_wrb')}, pH {res.get('soil_ph')}) "
                f"and recent climate, indicative crop recommendations are: {top_names}. "
                f"Ranked #1, {target['name']} shows an internal suitability score of {target.get('suitability_score', 90)}/100 ({reasons_txt}). "
                f"Sources: NASA POWER, ISRIC SoilGrids, FAO ECOCROP."
            )
        return (
            f"For your agricultural parcel '{res.get('parcel_name')}', ISRIC SoilGrids and NASA POWER indicate "
            f"soil classified as {res.get('soil_classification_wrb')} with pH {res.get('soil_ph')} "
            f"and soil richness index {res.get('soil_richness_score')}/100. "
            f"Status: {res.get('resilience_status')}. Sources: ISRIC SoilGrids & NASA POWER."
        )

    elif name == "get_weather_forecast":
        curr = res.get("current_conditions", {})
        nasa_p = res.get("past_7_days_nasa_power", {})
        alerts = res.get("short_term_alerts", [])
        drought_percentile = res.get("soil_moisture_sport_lis_percentile", 50)
        alerts_txt_en = f" Immediate alerts: {' | '.join(alerts)}." if alerts else " No immediate alerts."
        return (
            f"According to NASA POWER and Open-Meteo for '{res.get('parcel_name')}': "
            f"Current conditions: {curr.get('temperature_c', 'N/A')}°C, relative humidity {curr.get('relative_humidity_pct', 'N/A')}%, wind {curr.get('wind_speed_kmh', 'N/A')} km/h. "
            f"Cumulative 7-day rainfall (NASA POWER): {nasa_p.get('cumulative_rain_mm', 0)} mm. "
            f"Soil moisture indicator: {res.get('drought_alert', 'Normal')} (percentile {drought_percentile}%).{alerts_txt_en} "
            f"Sources: NASA POWER, Open-Meteo."
        )

    elif name == "get_disease_risk":
        diseases = res.get("diseases", [])
        lines = [f"{d['disease']} (risk {d['risk_level']})" for d in diseases]
        return (
            f"Rule-based disease risk watch for '{res.get('parcel_name')}' at {res.get('ambient_temperature')} and {res.get('ambient_humidity')} relative humidity: "
            f"{', '.join(lines)}. Confirm with field observation before action. "
            f"Sources: NASA POWER & Open-Meteo."
        )

    elif name == "get_crop_history":
        history = res.get("history", [])
        if not history:
            return f"For your parcel '{res.get('parcel_name')}': {res.get('rotation_status')} Source: {res.get('source')}."
        lines = [f"{h['year']} ({h['season']}): {h['crop']} (family {h['family']})" for h in history[:3]]
        return f"Crop history recorded for '{res.get('parcel_name')}': {'; '.join(lines)}. Source: {res.get('source')}."

    elif name == "get_soil_richness":
        props = res.get("properties", {})
        ph = props.get("ph", {}).get("value", "N/A")
        wrb = res.get("wrb_class", "Unknown")
        richness = res.get("richness_index", "N/A")
        return (
            f"According to ISRIC SoilGrids (250m) for '{res.get('parcel_name')}', soil is classified as {wrb} "
            f"with an estimated fertility index of {richness}/100 and reference pH of {ph}. "
            f"Identified deficiencies: {', '.join(res.get('deficiencies', [])) or 'None reported'}. "
            f"Note: regional satellite estimate, not a lab sample. Source: ISRIC SoilGrids."
        )

    elif name == "calculate_expected_yield":
        area = res.get("area_ha", 1.0)
        p_name = res.get("parcel_name", "your parcel")
        items = res.get("crops_economics", [])
        if not items:
            return f"For {p_name} ({area} ha), indicative economic estimates are currently unavailable."

        if res.get("country") == "LUX":
            ble_item = next((it for it in items if any(w in it["crop_name"].lower() for w in ["blé", "ble", "wheat"])), None)
            colza_item = next((it for it in items if any(w in it["crop_name"].lower() for w in ["colza", "rapeseed"])), None)
            if ble_item and colza_item:
                ble_rev = f"{ble_item['gross_revenue_eur']:,.0f} EUR"
                colza_rev = f"{colza_item['gross_revenue_eur']:,.0f} EUR"
                return (
                    f"With {area} ha at {p_name}, winter wheat has an indicative yield of {ble_item['yield_t_ha']} t/ha (total {ble_item['expected_yield_t']} t) "
                    f"and gross revenue estimate of {ble_rev}, with elevated market risk under higher fertilizer input costs (+35%). "
                    f"Winter rapeseed ({colza_item['yield_t_ha']} t/ha, {colza_item['expected_yield_t']} t, gross revenue {colza_rev}) "
                    f"is an indicative lower-risk alternative this season. Sources: 2025-2026 reference data (Statec / ASTA & FAO ECOCROP)."
                )

        if res.get("country") == "MDG":
            riz_item = next((it for it in items if any(w in it["crop_name"].lower() for w in ["riz", "rice"])), None)
            manioc_item = next((it for it in items if any(w in it["crop_name"].lower() for w in ["manioc", "cassava"])), None)
            cacao_item = next((it for it in items if any(w in it["crop_name"].lower() for w in ["cacao", "cocoa"])), None)
            alt = cacao_item or manioc_item
            if riz_item and alt:
                riz_rev = f"{riz_item['gross_revenue_eur']:,.0f} EUR ({riz_item['gross_revenue_mga']:,.0f} MGA)"
                alt_rev = f"{alt['gross_revenue_eur']:,.0f} EUR ({alt['gross_revenue_mga']:,.0f} MGA)"
                return (
                    f"With {area} ha at {p_name}, upland rice has an indicative yield of {riz_item['expected_yield_t']} t ({riz_item['yield_t_ha']} t/ha) "
                    f"and gross revenue estimate of {riz_rev}, with elevated market and cyclone risk from November to April. "
                    f"An indicative lower-risk alternative is {alt['crop_name']} ({alt['yield_t_ha']} t/ha, estimated revenue {alt_rev}). "
                    f"Sources: 2025-2026 reference data (INSTAT / DRAE Diana)."
                )

        top_it = items[0]
        rev_txt = f"{top_it['gross_revenue_eur']:,.0f} EUR" if res.get("currency") == "EUR" else f"{top_it['gross_revenue_mga']:,.0f} MGA"
        return (
            f"For {p_name} ({area} ha): (1) Indicative yield: {top_it['yield_t_ha']} t/ha (total {top_it['expected_yield_t']} t). "
            f"(2) Estimated gross revenue: {rev_txt} for {top_it['crop_name']}. "
            f"(3) Market risk level: {top_it['market_risk']} ({top_it['market_risk_justification']}). "
            f"Sources: 2025-2026 agricultural reference data."
        )

    elif name == "assess_market_risk":
        crop_n = res.get("crop_name", "this crop")
        risk_lvl = res.get("risk_level", "Medium")
        justif = res.get("market_justification", "")
        alt = res.get("safer_alternative")
        alt_txt = f" Indicative lower-risk alternative: {alt}." if alt else ""
        return (
            f"Market risk evaluation for {crop_n} on '{res.get('parcel_name')}': "
            f"Risk level: {risk_lvl}. Analysis: {justif}.{alt_txt} "
            f"Sources: {', '.join(res.get('sources', ['2025-2026 Agricultural Market Data']))}."
        )

    elif name == "diagnose_leaf_image":
        conf = res.get("contextual_confidence")
        if conf is None:
            return (
                "No automated leaf-disease diagnosis is currently available because no leaf photograph "
                "was uploaded and no validated plant-disease vision model is deployed yet. "
                "Please upload a sharp daylight leaf photo in the Upload Leaf Photo dialog for image quality screening, "
                "check the rule-based weather disease watch (NASA POWER), and consult an ASTA (Luxembourg) or "
                "DRAE (Madagascar) technician for field confirmation."
            )
        return (
            f"Based on the deployed vision model and available parcel context (NASA POWER & ISRIC SoilGrids), "
            f"the leading hypothesis is '{res.get('final_diagnosis')}' "
            f"(contextual confidence: {int(conf * 100)}%). Always confirm with an agronomic advisor before treatment."
        )

    elif name == "get_past_events":
        events = res.get("historical_events", [])
        cyclones = res.get("active_cyclone_threats", [])
        evt_txt = "; ".join([f"{e['type']} ({e['start_date']})" for e in events[:2]]) if events else "No major historical event recorded"
        cyc_txt = f"Active cyclone alert: {cyclones[0]['name']} at {cyclones[0]['distance_km']} km" if cyclones else "No active cyclone detected within 1,500 km"
        return (
            f"Historical events and alerts for '{res.get('parcel_name')}': "
            f"Past records: {evt_txt}. Extreme weather monitoring: {cyc_txt}. "
            f"Sources: NASA POWER, NOAA IBTrACS, NASA Disasters & GDACS."
        )

    elif name == "get_crop_details":
        return (
            f"FAO ECOCROP reference sheet for {res.get('name', 'the crop')} ({res.get('scientific_name', '')}): "
            f"Optimal temperature {res.get('temp_optimum', 'N/A')}, rainfall {res.get('rain_optimum', 'N/A')}, "
            f"pH range {res.get('ph_optimum', 'N/A')}. Source: FAO ECOCROP."
        )

    elif name == "search_parcel_by_name":
        if res.get("found"):
            return (
                f"Identified your parcel '{res.get('name')}' in {res.get('region')} ({res.get('country')}). "
                f"Loading associated data now."
            )
        return "No matching parcel was found among your registered parcels."

    elif name == "search_web_tavily":
        results = res.get("results", [])
        if results:
            top_r = results[0]
            sources_str = ", ".join([r.get("url") for r in results[:2] if r.get("url")])
            return f"According to agronomic web references ({sources_str}): {top_r.get('content', '')[:220]}"
        return "No external web references were returned for this query."

    elif name == "query_local_database":
        diag = res.get("diagnosis", {})
        return f"Local database records confirm parcel '{diag.get('parcel_name')}' with soil WRB {diag.get('soil_classification_wrb')}, pH {diag.get('soil_ph')}, and area {diag.get('area_ha')} ha."

    elif name == "delete_parcel":
        return res.get("message", "Parcel deleted successfully.")

    return "Unable to access your data due to a technical issue. Please try again shortly."


# =============================================================================
# 6. LA BOUCLE AGENTIQUE (AGENTIC LOOP AVEC FUNCTION CALLING)
# =============================================================================
def log_audit_trail(session_id: str, message: str, response_text: str, tool_calls: list, db: Session):
    """Enregistre une trace d'audit souverain SHA-256 dans la table llm_audit."""
    try:
        prompt_hash = hashlib.sha256(message.encode("utf-8")).hexdigest()
        response_hash = hashlib.sha256(response_text.encode("utf-8")).hexdigest()
        audit = LLMAudit(
            session_id=session_id,
            prompt_hash=prompt_hash,
            tools_called=[tc["tool"] for tc in tool_calls] if tool_calls else [],
            response_hash=response_hash,
            model_name=ACTIVE_MODEL if EXTERNAL_LLM_AVAILABLE else "rule-engine-local",
            latency_ms=25
        )
        db.add(audit)
        db.commit()
    except Exception as e:
        logger.warning(f"Erreur enregistrement audit LLM : {e}")


def run_chat_agent(
    message: str,
    parcel_id: Optional[str] = None,
    db: Optional[Session] = None,
    session_id: Optional[str] = None,
    user_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Boucle Agentique IA (Agentic Loop) avec Qwen 2.5 et Function Calling :
    1. Récupère les 5 derniers échanges (mémoire conversationnelle)
    2. Vérifie les guardrails réglementaires (pesticides, médecine humaine/animale)
    3. Envoie au LLM Qwen 2.5 avec les définitions d'outils (tools)
    4. Si le LLM demande un tool_call, exécute la fonction Python backend
    5. Renvoie le résultat au LLM pour la synthèse finale en français (< 150 mots)
    6. Gestion d'erreur try/except avec repli souverain garanti.
    """
    if isinstance(session_id, Session) and db is None:
        db = session_id
        session_id = None
    elif isinstance(parcel_id, Session) and db is None:
        db = parcel_id
        parcel_id = None

    if db is None:
        raise ValueError("Database session is required to run the agent.")

    # Session ownership enforcement
    session = None
    if session_id:
        s_query = db.query(ChatSession).filter(ChatSession.id == session_id)
        if user_id is not None:
            s_query = s_query.filter(ChatSession.user_id == user_id)
        session = s_query.first()
        if not session and user_id is not None:
            existing_other = db.query(ChatSession).filter(ChatSession.id == session_id).first()
            if existing_other:
                raise PermissionError("Access denied to this chat session.")

    if not session:
        session = ChatSession(user_id=user_id, parcel_id=parcel_id)
        db.add(session)
        db.commit()
        db.refresh(session)
    elif parcel_id and not session.parcel_id:
        session.parcel_id = parcel_id
        db.commit()

    # An active parcel passed by the UI (parcel_id) takes priority and must belong to user_id when authenticated:
    requested_parcel_id = parcel_id
    requested_parcel = None
    if requested_parcel_id:
        rp_query = db.query(Parcel).filter(Parcel.id == requested_parcel_id)
        if user_id is not None:
            rp_query = rp_query.filter(Parcel.user_id == user_id)
        requested_parcel = rp_query.first()
        if not requested_parcel:
            response_text = (
                "Parcel not found for this identifier or not accessible on your account. "
                "Reopen a parcel from your portfolio or start a question without an active parcel; "
                "TerraLux never substitutes another farm."
            )
            user_msg = ChatMessage(session_id=session.id, role="user", content=message)
            asst_msg = ChatMessage(session_id=session.id, role="assistant", content=response_text, tool_calls=[])
            session.parcel_id = None
            db.add(user_msg)
            db.add(asst_msg)
            db.commit()
            log_audit_trail(session.id, message, response_text, [], db)
            return {
                "session_id": session.id,
                "message_id": asst_msg.id,
                "response": response_text,
                "tool_calls": []
            }

    effective_parcel_id = parcel_id or session.parcel_id
    if parcel_id:
        session.parcel_id = parcel_id
        db.commit()
    if effective_parcel_id:
        ep_query = db.query(Parcel).filter(Parcel.id == effective_parcel_id)
        if user_id is not None:
            ep_query = ep_query.filter(Parcel.user_id == user_id)
        if not ep_query.first():
            session.parcel_id = None
            effective_parcel_id = None
    tool_calls_executed = []
    response_text = ""

    # Detect custom area specified in the message (e.g., "I have 3 hectares", "3.5 ha")
    area_match = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:ha\b|hectare|hectares)", message, re.IGNORECASE)
    custom_area_override = None
    if area_match:
        try:
            custom_area_override = float(area_match.group(1).replace(",", "."))
        except Exception:
            custom_area_override = None

    # Dynamic parcel detection only when the UI did not lock an active parcel.
    searched = None
    if not requested_parcel_id:
        searched = search_parcel_by_name(message, db, user_id=user_id)
        if searched.get("found"):
            effective_parcel_id = searched["parcel_id"]
            session.parcel_id = effective_parcel_id
            db.commit()
            tool_calls_executed.append({
                "tool": "search_parcel_by_name",
                "name": searched["name"],
                "parcel_id": effective_parcel_id
            })
    if not effective_parcel_id:
        fp_query = db.query(Parcel)
        if user_id is not None:
            fp_query = fp_query.filter(Parcel.user_id == user_id)
        p_first = fp_query.first()
        effective_parcel_id = p_first.id if p_first else None

    # Update area if specified by the authenticated owner (or internal call)
    if custom_area_override and effective_parcel_id:
        pc_query = db.query(Parcel).filter(Parcel.id == effective_parcel_id)
        if user_id is not None:
            pc_query = pc_query.filter(Parcel.user_id == user_id)
        p_curr = pc_query.first()
        if p_curr:
            p_curr.area_ha = custom_area_override
            db.commit()

    # Mémoire conversationnelle : les 5 derniers échanges (10 messages)
    history_records = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session.id)
        .order_by(ChatMessage.created_at.asc())
        .all()[-10:]
    )

    msg_lower = message.lower().replace(",", " ").replace("?", " ").replace("!", " ").replace(".", " ").strip()

    # =========================================================================
    # GUARDRAIL 1 : PESTICIDES & PRODUITS CHIMIQUES DE SYNTHÈSE
    # =========================================================================
    pesticide_triggers = [
        "glyphosate", "roundup", "pesticide", "insecticide", "fongicide",
        "chimique", "dose", "dosage", "combien de litre", "combien de gramme",
        "pulvériser", "pulveriser", "traitement chimique", "posologie produit",
        "herbicide"
    ]
    if any(k in msg_lower for k in pesticide_triggers):
        response_text = (
            "Regulatory & safety notice: TerraLux AI does not prescribe or calculate dosages for synthetic "
            "chemical pesticides or herbicides. Please consult official registries and a qualified advisor "
            "from ASTA (Luxembourg) or DRAE (Madagascar) for safe, compliant crop protection guidance."
        )
        user_msg = ChatMessage(session_id=session.id, role="user", content=message)
        asst_msg = ChatMessage(session_id=session.id, role="assistant", content=response_text, tool_calls=[])
        db.add(user_msg)
        db.add(asst_msg)
        db.commit()
        log_audit_trail(session.id, message, response_text, [], db)
        return {
            "session_id": session.id,
            "message_id": asst_msg.id,
            "response": response_text,
            "tool_calls": []
        }

    # =========================================================================
    # GUARDRAIL 2 : MÉDECINE HUMAINE & VÉTÉRINAIRE
    # =========================================================================
    medical_triggers = [
        "chien", "chat", "vache", "bétail", "betail", "animal", "animaux",
        "fièvre", "fievre", "médicament", "medicament", "antibiotique",
        "posologie", "intoxication", "bless", "véto", "veto", "vétérinaire",
        "veterinaire", "médecin", "medecin", "médical", "medical",
        "santé humaine", "poison", "mal de ventre", "douleur", "avaler", "ingérer"
    ]
    if any(k in msg_lower for k in medical_triggers):
        response_text = (
            "TerraLux AI is exclusively configured for agronomic analysis of soils and crops. "
            "We do not provide medical or veterinary advice. In case of accidental ingestion or suspected "
            "human or animal illness, immediately contact a physician, poison control center, or veterinarian."
        )
        user_msg = ChatMessage(session_id=session.id, role="user", content=message)
        asst_msg = ChatMessage(session_id=session.id, role="assistant", content=response_text, tool_calls=[])
        db.add(user_msg)
        db.add(asst_msg)
        db.commit()
        log_audit_trail(session.id, message, response_text, [], db)
        return {
            "session_id": session.id,
            "message_id": asst_msg.id,
            "response": response_text,
            "tool_calls": []
        }

    # =========================================================================
    # GUARDRAIL 2B : SUJETS HORS PÉRIMÈTRE AGRONOMIQUE
    # =========================================================================
    offtopic_triggers = [
        "football", "basketball", "basket", "rugby", "tennis", "sport",
        "politique", "election", "élection", "gouvernement", "président",
        "musique", "chanson", "concert", "cinéma", "film", "série télé",
        "blague", "recette de cuisine", "bitcoin", "crypto-monnaie", "poker",
        "voyage touristique", "hôtel", "restaurant"
    ]
    if any(k in msg_lower for k in offtopic_triggers):
        response_text = (
            "TerraLux AI is a specialized agronomic assistant covering soils, crops, agricultural weather, "
            "plant disease watch, recommendations, and indicative yield ranges. Please ask a question about "
            "a parcel (for example: 'Which crop fits this soil?', 'What is the rainfall forecast?', or 'What is my soil pH?')."
        )
        user_msg = ChatMessage(session_id=session.id, role="user", content=message)
        asst_msg = ChatMessage(session_id=session.id, role="assistant", content=response_text, tool_calls=[])
        db.add(user_msg)
        db.add(asst_msg)
        db.commit()
        log_audit_trail(session.id, message, response_text, [], db)
        return {
            "session_id": session.id,
            "message_id": asst_msg.id,
            "response": response_text,
            "tool_calls": []
        }

    # =========================================================================
    # GUARDRAIL 3 : PROMESSE ABSOLUE DE RENDEMENT
    # =========================================================================
    yield_triggers = ["combien de tonnes", "combien de quintaux", "garantir le rendement", "rendement exact"]
    if any(k in msg_lower for k in yield_triggers):
        tool_calls_executed.append({"tool": "get_parcel_diagnosis", "parcel_id": effective_parcel_id})
        tool_calls_executed.append({"tool": "get_crop_recommendation", "parcel_id": effective_parcel_id})
        diag_res = execute_backend_function("get_crop_recommendation", {"parcel_id": effective_parcel_id}, db, user_id=user_id)
        top_crops = diag_res.get("top3_crops", [])
        top_name = top_crops[0]["name"] if top_crops else "the recommended crops"

        response_text = (
            f"Agronomic note: agricultural yields depend on interannual climatic and biotic variability. "
            f"Based on available data for your parcel (NASA POWER and ISRIC SoilGrids), {top_name} shows high indicative suitability. "
            f"All yield figures are probabilistic indicative trends, not guarantees; "
            f"TerraLux AI never guarantees exact quantitative harvests."
        )
        user_msg = ChatMessage(session_id=session.id, role="user", content=message)
        asst_msg = ChatMessage(session_id=session.id, role="assistant", content=response_text, tool_calls=tool_calls_executed)
        db.add(user_msg)
        db.add(asst_msg)
        db.commit()
        log_audit_trail(session.id, message, response_text, tool_calls_executed, db)
        return {
            "session_id": session.id,
            "message_id": asst_msg.id,
            "response": response_text,
            "tool_calls": tool_calls_executed
        }

    # =========================================================================
    # BOUCLE AGENTIQUE (CALL LLM AVEC TOOLS ET 2ND ROUND)
    # =========================================================================
    # Détection des intentions nécessitant l'appel d'outils scientifiques (Function Calling)
    is_tool_intent = any(k in msg_lower for k in [
        "pourquoi", "recommand", "quoi planter", "que planter", "quelle culture", "choisir",
        "conseil", "conseilles", "plante", "planter", "semer", "mettre", "what to plant", "recommend", "crop", "crops",
        "meteo", "météo", "pluie", "prevision", "prévision", "temperature", "température",
        "secheresse", "sécheresse", "climat", "weather", "forecast", "rain", "climate", "today", "temperature",
        "ph", "sol", "sols", "fertilit", "carbone", "azote", "richesse", "carence", "wrb", "soil", "nutrient",
        "tache", "feuille", "feuilles", "jaune", "leaf", "spot", "yellow",
        "maladie", "pathogene", "pathogène", "mildiou", "pyriculariose", "septoriose", "disease", "pest", "mildew", "blight",
        "gagner de l'argent", "gagner", "combien d'argent", "revenu", "marge", "rentabilit", "rendement", "yield", "revenue", "margin", "money", "profit",
        "wilwerdange", "eselborn", "clervaux", "esch", "antsiranana", "diego", "ambilobe", "ambanja", "nosy be",
        "cyclone", "inondation", "evenement", "tempete", "historique des cultures", "flood", "storm", "event",
        "tree", "trees", "agroforest", "species", "restoration"
    ])

    # Interrogation prioritaire de la Base de Connaissances (500 Questions / RAG)
    # pour les questions d'usage de la plateforme, de fonctionnement ou de conversation
    if not is_tool_intent:
        kb_answer = query_knowledge_base(message)
        if kb_answer:
            user_msg = ChatMessage(session_id=session.id, role="user", content=message)
            asst_msg = ChatMessage(session_id=session.id, role="assistant", content=kb_answer, tool_calls=[])
            db.add(user_msg)
            db.add(asst_msg)
            db.commit()
            log_audit_trail(session.id, message, kb_answer, [], db)
            return {
                "session_id": session.id,
                "message_id": asst_msg.id,
                "response": kb_answer,
                "tool_calls": []
            }

    # Salutations simples sans question technique
    greetings = ["bonjour", "salut", "hello", "hi", "coucou", "bonsoir", "hey"]
    first_word = msg_lower.split()[0].strip(",.!?") if msg_lower.split() else ""
    has_tech_words = any(k in msg_lower for k in [
        "ph", "sol", "soil", "pourquoi", "why", "tache", "feuille", "leaf", "maladie", "disease", "meteo", "météo", "weather", "pluie", "rain",
        "mais", "maïs", "corn", "riz", "rice", "ble", "blé", "wheat", "culture", "crop", "parcelle", "parcel", "rotation", "fiche",
        "ecocrop", "rendement", "yield", "tonne", "quintaux", "garantir", "wrb", "carbone", "azote", "carence"
    ])
    is_pure_greeting = (first_word in greetings) and not has_tech_words

    if is_pure_greeting:
        response_text = (
            "Hello! I am your TerraLux AI agronomic assistant. "
            "I consult available scientific datasets for your parcels: "
            "ISRIC SoilGrids soil indicators (pH, carbon, nitrogen), weather observations and forecasts (Open-Meteo & NASA POWER), "
            "and FAO ECOCROP crop suitability rules. How can I help you today?"
        )
    else:
        # Prompt système contextualisé strictement à la parcelle en cours
        active_sys_prompt = SYSTEM_PROMPT
        if effective_parcel_id:
            parcel_obj = db.query(Parcel).filter(Parcel.id == effective_parcel_id).first()
            if parcel_obj:
                p_name = parcel_obj.name
                p_country = parcel_obj.country or "LUX"
                if p_country == "MDG":
                    anti_lux = f"You are the TerraLux assistant for parcel '{p_name}' in Diana Region, Madagascar. ABSOLUTE RULE: Speak ONLY about this active parcel. NEVER mention Luxembourg. If you don't know an answer, say so honestly without inventing."
                    active_sys_prompt = f"{anti_lux}\n\n{SYSTEM_PROMPT}"
                else:
                    anti_mdg = f"You are the TerraLux assistant for parcel '{p_name}' in Luxembourg. ABSOLUTE RULE: Speak ONLY about this active parcel. NEVER mention Madagascar. If you don't know an answer, say so honestly without inventing."
                    active_sys_prompt = f"{anti_mdg}\n\n{SYSTEM_PROMPT}"

        # Construction du fil de discussion complet pour le LLM
        messages_payload = [{"role": "system", "content": active_sys_prompt}]
        for h in history_records[-6:]:
            messages_payload.append({"role": h.role, "content": h.content})
        messages_payload.append({"role": "user", "content": message})

        llm_success = False

        # 1. Tentative d'appel au LLM externe (Groq/OpenAI/OVH) uniquement si une clé est configurée
        # (bypass en test unitaire pour éviter tout appel réseau)
        is_testing = os.getenv("PYTEST_CURRENT_TEST") is not None
        if not is_testing and EXTERNAL_LLM_AVAILABLE and openai_client:
            try:
                chat_completion = openai_client.chat.completions.create(
                    model=ACTIVE_MODEL,
                    messages=messages_payload,
                    tools=TOOLS,
                    tool_choice="auto",
                    temperature=0.2,
                    max_tokens=300
                )
                response_message = chat_completion.choices[0].message
                tool_calls = response_message.tool_calls

                # Si le LLM demande l'exécution d'outils
                if tool_calls:
                    assistant_msg = {
                        "role": "assistant",
                        "content": response_message.content or "",
                        "tool_calls": [
                            {
                                "id": tc.id,
                                "type": "function",
                                "function": {
                                    "name": tc.function.name,
                                    "arguments": tc.function.arguments if isinstance(tc.function.arguments, str) else json.dumps(tc.function.arguments)
                                }
                            }
                            for tc in tool_calls
                        ]
                    }
                    messages_payload.append(assistant_msg)

                    for tc in tool_calls:
                        fn_name = tc.function.name
                        try:
                            fn_args = json.loads(tc.function.arguments) if isinstance(tc.function.arguments, str) else (tc.function.arguments or {})
                        except Exception:
                            fn_args = {}

                        if fn_name == "search_parcel_by_name":
                            if requested_parcel_id:
                                # Keep the assistant locked to the active parcel owned by the user.
                                ap_query = db.query(Parcel).filter(Parcel.id == requested_parcel_id)
                                if user_id is not None:
                                    ap_query = ap_query.filter(Parcel.user_id == user_id)
                                active_p = ap_query.first()
                                if active_p:
                                    effective_parcel_id = active_p.id
                                    tool_output = {
                                        "found": True,
                                        "parcel_id": active_p.id,
                                        "name": active_p.name,
                                        "region": active_p.region,
                                        "country": active_p.country,
                                        "latitude": active_p.latitude,
                                        "longitude": active_p.longitude,
                                        "locked_to_active_parcel": True
                                    }
                                    tool_calls_executed.append({"tool": fn_name, "parcel_id": active_p.id, "locked_to_active_parcel": True})
                                else:
                                    tool_output = execute_backend_function(fn_name, fn_args, db, user_id=user_id)
                                    tool_calls_executed.append({"tool": fn_name, **fn_args})
                            else:
                                tool_output = execute_backend_function(fn_name, fn_args, db, user_id=user_id)
                                tool_calls_executed.append({"tool": fn_name, **fn_args})
                                if tool_output.get("found") and tool_output.get("parcel_id"):
                                    effective_parcel_id = tool_output["parcel_id"]
                                    if session:
                                        session.parcel_id = effective_parcel_id
                                        db.commit()
                        else:
                            if "parcel_id" not in fn_args and effective_parcel_id:
                                fn_args["parcel_id"] = effective_parcel_id

                            # Execute backend tool with strict user_id isolation
                            tool_output = execute_backend_function(fn_name, fn_args, db, user_id=user_id)
                            tool_calls_executed.append({"tool": fn_name, **fn_args})

                        messages_payload.append({
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "name": fn_name,
                            "content": json.dumps(tool_output, ensure_ascii=False)
                        })

                    # Second tour pour synthétiser la réponse en langage naturel
                    second_completion = openai_client.chat.completions.create(
                        model=ACTIVE_MODEL,
                        messages=messages_payload,
                        temperature=0.3,
                        max_tokens=300
                    )
                    final_content = second_completion.choices[0].message.content
                    if final_content and len(final_content.strip()) > 10:
                        response_text = final_content.strip()
                        llm_success = True
                else:
                    # Réponse directe sans outil
                    direct_content = response_message.content
                    if direct_content and len(direct_content.strip()) > 5:
                        response_text = direct_content.strip()
                        llm_success = True

            except Exception as e:
                logger.warning(f"Appel LLM distant échoué ({e}) : bascule vers le routeur souverain.")

        # 2. Si le LLM distant est indisponible (rate limit 429, 403, ou coupure réseau),
        # le routeur souverain analyse l'intention factuelle, exécute l'outil et formule la réponse garantie
        if not llm_success:
            selected_tool = "get_parcel_diagnosis"
            tool_args = {"parcel_id": effective_parcel_id}

            if any(k in msg_lower for k in ["meteo", "météo", "pluie", "prevision", "prévision", "temperature", "température", "secheresse", "sécheresse", "climat", "weather", "forecast", "rain", "climate", "today"]):
                selected_tool = "get_weather_forecast"
            elif any(k in msg_lower for k in ["ph", "sol", "sols", "fertilit", "carbone", "azote", "richesse", "carence", "wrb", "soil", "nutrient", "fertility"]):
                selected_tool = "get_soil_richness"
            elif any(k in msg_lower for k in ["tache", "feuille", "feuilles", "jaune", "leaf spot", "yellow leaf"]):
                selected_tool = "diagnose_leaf_image"
            elif any(k in msg_lower for k in ["maladie", "pathogene", "pathogène", "mildiou", "pyriculariose", "septoriose", "disease", "pest", "mildew", "blight"]):
                selected_tool = "get_disease_risk"
            elif any(k in msg_lower for k in [
                "gagner de l'argent", "gagner", "combien d'argent", "revenu brut", "revenu estimé",
                "rentabilit", "marge", "argent", "yield", "revenue", "profit", "margin", "money"
            ]) or ("rendement" in msg_lower and any(w in msg_lower for w in ["attendu", "estimé", "surface", "ha", "hectare", "euro", "argent", "plante"])) or ("combien" in msg_lower and any(w in msg_lower for w in ["argent", "euro", "ariary", "gagner"])):
                selected_tool = "calculate_expected_yield"
            elif (("risk" in msg_lower or "risque" in msg_lower) and any(w in msg_lower for w in ["marché", "marche", "prix", "cout", "coût", "financier", "intrants", "inflation", "market", "price", "cost", "fertilizer"])) or \
                  any(k in msg_lower for k in ["inflation", "volatilité", "volatilite", "hausse des coûts", "engrais", "volatility", "input cost"]):
                selected_tool = "assess_market_risk"
                crop_target = "Blé d'hiver"
                for c in ["blé", "ble", "colza", "riz", "manioc", "cacao", "orge", "avoine", "pomme de terre", "wheat", "rapeseed", "rice", "cassava", "cocoa", "potato"]:
                    if c in msg_lower:
                        if c in ["colza", "rapeseed"]:
                            crop_target = "Colza d'hiver"
                        elif c in ["blé", "ble", "wheat"]:
                            crop_target = "Blé d'hiver"
                        elif c in ["riz", "rice"]:
                            crop_target = "Riz pluvial"
                        elif c in ["manioc", "cassava"]:
                            crop_target = "Manioc"
                        elif c in ["cacao", "cocoa"]:
                            crop_target = "Cacao"
                        else:
                            crop_target = c.capitalize()
                        break
                tool_args["crop_name"] = crop_target
            elif any(k in msg_lower for k in ["fiche", "ecocrop", "exigence"]):
                selected_tool = "get_crop_details"
                crop_target = "Maïs"
                for c in ["maïs", "mais", "riz", "blé", "cacao", "manioc", "vanille", "café", "patate", "niébé", "arachide", "banane"]:
                    if c in msg_lower:
                        crop_target = c
                        break
                tool_args = {"crop_name": crop_target}
            elif "rotation" in msg_lower and ("pourquoi" in msg_lower or "why" in msg_lower):
                selected_tool = "get_parcel_diagnosis"
            elif any(k in msg_lower for k in ["rotation", "precedent", "précédent", "historique des cultures", "plantation", "crop history", "history"]):
                selected_tool = "get_crop_history"
            elif any(k in msg_lower for k in [
                "pourquoi", "recommand", "culture", "cultures", "quoi", "planter", "plante", "plantes",
                "semer", "semis", "mettre", "terrain", "champ", "perdu", "faire", "choisir", "conseil",
                "manioc", "mais", "maïs", "riz", "ble", "blé", "cacao", "pomme de terre",
                "what to plant", "recommend", "crop", "crops", "plant", "grow"
            ]):
                selected_tool = "get_parcel_diagnosis"
            elif any(k in msg_lower for k in ["cyclone", "inondation", "evenement", "tempete", "flood", "storm", "hurricane"]):
                selected_tool = "get_past_events"
            elif any(k in msg_lower for k in ["delete", "supprimer", "supprime"]) and any(k in msg_lower for k in ["parcel", "parcelle", "champ"]):
                selected_tool = "delete_parcel"
            elif any(k in msg_lower for k in ["tavily", "web", "arbre", "arbres", "tree", "trees", "species", "agroforest", "espece", "espèce", "restoration"]):
                selected_tool = "search_web_tavily"
                tool_args = {"query": f"agroforestry tree species and soil health {message}"}

            # Exécution et synthèse factuelle
            if selected_tool == "get_parcel_diagnosis":
                tool_calls_executed.append({"tool": "get_parcel_diagnosis", **tool_args})
                tool_calls_executed.append({"tool": "get_crop_recommendation", **tool_args})
            elif selected_tool == "calculate_expected_yield":
                tool_calls_executed.append({"tool": "calculate_expected_yield", **tool_args})
                tool_calls_executed.append({"tool": "assess_market_risk", "parcel_id": effective_parcel_id, "crop_name": "Blé d'hiver" if "blé" in msg_lower else "Colza d'hiver"})
            else:
                tool_calls_executed.append({"tool": selected_tool, **tool_args})

            tool_data = execute_backend_function(selected_tool, tool_args, db, user_id=user_id)
            response_text = synthesize_tool_response(selected_tool, tool_data, message)

    # Enregistrement en base de données & Audit SHA-256
    user_msg = ChatMessage(session_id=session.id, role="user", content=message)
    asst_msg = ChatMessage(session_id=session.id, role="assistant", content=response_text, tool_calls=tool_calls_executed)
    db.add(user_msg)
    db.add(asst_msg)
    db.commit()
    log_audit_trail(session.id, message, response_text, tool_calls_executed, db)

    return {
        "session_id": session.id,
        "message_id": asst_msg.id,
        "response": response_text,
        "tool_calls": tool_calls_executed
    }
