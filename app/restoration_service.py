"""
TerraLux AI — Phase 3 : reforestation multi-usages, agro-tourisme et contrôle GPS.

Principes :
- Arbres utiles aux populations (bois d'œuvre/énergie, fruit, médicinal, fourrage, clôture)
  ET à l'environnement (fixation N, couverture de sol, brise-vent, ripisylve, biodiversité).
- Estimation de biomasse/CO₂ indicative : aucun crédit carbone certifié sans standard externe.
- Points d'intérêt touristiques proches (agro-tourisme) avec distance GPS calculée.
- Contrôle de cohérence des coordonnées (boîtes géographiques Diana / Luxembourg)
  et conseils quand le point GPS est isolé, en bordure ou hors zone.
"""
from __future__ import annotations

import math
from typing import Dict, Any, List, Optional


# ---------------------------------------------------------------------------
# 1. Catalogue multi-usages par écozone
# ---------------------------------------------------------------------------
SPECIES_CATALOG: Dict[str, List[Dict[str, Any]]] = {
    "MDG": [
        {
            "scientific_name": "Moringa oleifera",
            "common_name": "Moringa (arbre miracle)",
            "uses": ["feuilles et gousses alimentaires", "usage médicinal traditionnel", "brise-vent court", "ombre légère", "couverture de sol"],
            "wood_use": "Bois léger, perches et bois de feu rapide",
            "climate": {"temp_c": [22, 38], "rain_mm": [500, 2500], "soil_ph": [5.0, 7.5]},
            "spacing_m": 4.0,
            "cycle_months_to_first_harvest": 12,
            "maintenance": "Taille deux fois par an ; les résidus constituent un paillis riche.",
            "role": "Nutrition familiale et démarrage rapide de la couverture végétale",
            "biomass_tco2_ha_yr_estimate": 12.8,
        },
        {
            "scientific_name": "Gliricidia sepium",
            "common_name": "Gliricidia / Madre de Cacao",
            "uses": ["engrais vert (fixation N)", "clôture vivante", "fourrage", "ombrage vanille/cacao"],
            "wood_use": "Bûchettes, pertes et bois de chauffe",
            "climate": {"temp_c": [22, 35], "rain_mm": [900, 3000], "soil_ph": [4.8, 7.0]},
            "spacing_m": 5.0,
            "cycle_months_to_first_harvest": 18,
            "maintenance": "Coppage réglé tous les 6–12 mois entre les lignes de culture.",
            "role": "Engrais vivant associé aux plantes pérennes (vanille, cacao)",
            "biomass_tco2_ha_yr_estimate": 15.0,
        },
        {
            "scientific_name": "Tectona grandis",
            "common_name": "Teck",
            "uses": ["bois d'œuvre de longue durée", "canopée protectrice", "protection contre l'érosion"],
            "wood_use": "Bois d'œuvre valorisable (construction, mobilier)",
            "climate": {"temp_c": [24, 36], "rain_mm": [1200, 2800], "soil_ph": [5.0, 7.5]},
            "spacing_m": 8.0,
            "cycle_months_to_first_harvest": 120,
            "maintenance": "Éclaircies progressives ; couronne réservée en haut de tige.",
            "role": "Patrimoine boiserie sur 8–10 ans, culture longue",
            "biomass_tco2_ha_yr_estimate": 16.8,
        },
        {
            "scientific_name": "Albizia lebbeck",
            "common_name": "Albizia Bois Noir",
            "uses": ["ombre fixante", "brise-vent", "litière humifère"],
            "wood_use": "Poteaux et bois de service",
            "climate": {"temp_c": [22, 36], "rain_mm": [700, 2200], "soil_ph": [5.0, 8.0]},
            "spacing_m": 6.0,
            "cycle_months_to_first_harvest": 36,
            "maintenance": "Taille de formation la première année.",
            "role": "Stabilisation des sols latériques et ombrage diffus",
            "biomass_tco2_ha_yr_estimate": 14.2,
        },
        {
            "scientific_name": "Cinnamomum verum",
            "common_name": "Cannelier de Ceylan",
            "uses": ["écorce épicée", "usage médicinal", "ombre pérenne"],
            "wood_use": "Petit bois d'artisanat après récolte d'écorce",
            "climate": {"temp_c": [23, 32], "rain_mm": [1500, 3500], "soil_ph": [5.5, 7.0]},
            "spacing_m": 5.0,
            "cycle_months_to_first_harvest": 36,
            "maintenance": "Récolte d'écorce par tronçonnement sélectif et rejets de souche.",
            "role": "Revenu complémentaire et biodiversité de sous-bois",
            "biomass_tco2_ha_yr_estimate": 9.5,
        },
        {
            "scientific_name": "Adansonia madagascariensis",
            "common_name": "Baobab malgache",
            "uses": ["culturel et paysager", "réserve d'eau", "brise-vent structural"],
            "wood_use": "Bougeau léger, sans usage de menuiserie lourde",
            "climate": {"temp_c": [24, 38], "rain_mm": [400, 1600], "soil_ph": [5.5, 8.5]},
            "spacing_m": 15.0,
            "cycle_months_to_first_harvest": 120,
            "maintenance": "Protection des jeunes plants contre les feux de brousse.",
            "role": "Arbre repère patrimonial et micro-réserve d'eau en saison sèche",
            "biomass_tco2_ha_yr_estimate": 8.4,
        },
    ],
    "LUX": [
        {
            "scientific_name": "Quercus robur",
            "common_name": "Chêne pédonculé",
            "uses": ["bois d'œuvre premium", "biodiversité", "glanes/acornes", "ombrage"],
            "wood_use": "Bois de chauffage dur et menuiserie de longue durée",
            "climate": {"temp_c": [8, 24], "rain_mm": [700, 1200], "soil_ph": [5.0, 7.8]},
            "spacing_m": 10.0,
            "cycle_months_to_first_harvest": 180,
            "maintenance": "Taille de formation ; protéger du gibier jeune temps.",
            "role": "Patrimoine forestier et cadre de paysage",
            "biomass_tco2_ha_yr_estimate": 14.5,
        },
        {
            "scientific_name": "Castanea sativa",
            "common_name": "Châtaignier",
            "uses": ["fruit comestible", "bois de taille", "coppage", "paysager"],
            "wood_use": "Bûches, piquets et bois de tournage",
            "climate": {"temp_c": [7, 23], "rain_mm": [800, 1300], "soil_ph": [4.5, 6.5]},
            "spacing_m": 8.0,
            "cycle_months_to_first_harvest": 60,
            "maintenance": "Greffage variété productive ; taille de fructification.",
            "role": "Revenu fruitier et bois de cueillette sur sol acide",
            "biomass_tco2_ha_yr_estimate": 11.7,
        },
        {
            "scientific_name": "Tilia cordata",
            "common_name": "Tilleul à petites feuilles",
            "uses": ["miellée", "ombrage public", "infusion florale", "bois léger"],
            "wood_use": "Bois de sculpture et de cadre léger",
            "climate": {"temp_c": [6, 22], "rain_mm": [750, 1100], "soil_ph": [5.5, 7.5]},
            "spacing_m": 8.0,
            "cycle_months_to_first_harvest": 72,
            "maintenance": "Taille de couronne tous les 3–5 ans.",
            "role": "Apiculture et qualité paysagère",
            "biomass_tco2_ha_yr_estimate": 13.2,
        },
        {
            "scientific_name": "Salix alba",
            "common_name": "Saule blanc",
            "uses": ["ripisylve", "biomasse rapide", "vannerie", "protection de berge"],
            "wood_use": "Bois de chauffage court et osier",
            "climate": {"temp_c": [4, 24], "rain_mm": [800, 1400], "soil_ph": [5.0, 8.0]},
            "spacing_m": 4.0,
            "cycle_months_to_first_harvest": 24,
            "maintenance": "Recépage à 3 ans sur zones humides.",
            "role": "Rétention d'eau et lutte contre l'érosion des berges",
            "biomass_tco2_ha_yr_estimate": 10.0,
        },
        {
            "scientific_name": "Alnus glutinosa",
            "common_name": "Aulne glutineux",
            "uses": ["fixation azote", "ripisylve", "bois moyen", "biodiversité"],
            "wood_use": "Bois de tournerie et charronnerie légère",
            "climate": {"temp_c": [5, 22], "rain_mm": [800, 1300], "soil_ph": [5.0, 7.5]},
            "spacing_m": 6.0,
            "cycle_months_to_first_harvest": 60,
            "maintenance": "Plantation sur sols frais à humides, absence de fumure N.",
            "role": "Restauration des bas-fonds humides",
            "biomass_tco2_ha_yr_estimate": 12.1,
        },
        {
            "scientific_name": "Carpinus betulus",
            "common_name": "Charme",
            "uses": ["haie brise-vent", "bois dur d'outils", "ombrage dense"],
            "wood_use": "Bois de manche et décoration",
            "climate": {"temp_c": [6, 23], "rain_mm": [700, 1200], "soil_ph": [5.5, 7.8]},
            "spacing_m": 3.0,
            "cycle_months_to_first_harvest": 84,
            "maintenance": "Taille en haie ou cime libre selon l'usage.",
            "role": "Filet brise-vent autour des parcelles cultivées",
            "biomass_tco2_ha_yr_estimate": 12.1,
        },
    ],
}


# ---------------------------------------------------------------------------
# 2. Plan de plantation par usage, par zones et calendrier 0–38 mois
# ---------------------------------------------------------------------------
ZONE_PLAN = [
    {
        "zone": "Lisière / brise-vent",
        "purpose": "Protéger les cultures sensibles (vanille, jeunes arbres, céréales) du vent cyclonal ou des rafales froides.",
        "pattern": "Ligne continue en limite de propriété, arbres compacts et résistants.",
    },
    {
        "zone": "Bande ripicole / bas-fond",
        "purpose": "Ralentir le ruissellement, filtrer les intrants et stabiliser les berges.",
        "pattern": "Essences hygrophiles en bandes discontinues le long du cours d'eau.",
    },
    {
        "zone": "Courbes de niveau (pente > 5 %)",
        "purpose": "Réduire l'érosion et concentrer l'humus sur les parcelles pentues.",
        "pattern": "Haies et arbustes alignés suivant les courbes de niveau.",
    },
    {
        "zone": "Sous-bois / association culturale",
        "purpose": "Ombrage partiel pour vanille, cacao, café, plantes médicinales.",
        "pattern": "Arbres épars tous les 5–10 m avec culture associée entre les lignes.",
    },
]

SCHEDULE_MONTHS = [
    {"window": "M0–3", "actions": ["Semis en pépinière et bouturage", "Bornage GPS des zones", "Paillis et apport initial de matière organique"]},
    {"window": "M3–12", "actions": ["Plantation des brise-vents et bandes ripicoles", "Taille de formation", "Premiers apports de couverture vivante"]},
    {"window": "M12–24", "actions": ["Entretien des jeunes arbres (2–3 passages/an)", "Premières récoltes alimentaires/ médicinales pour les espèces rapides", "Suci de croissance tous les 6 mois"]},
    {"window": "M24–38", "actions": ["Éclaircies et sélection des tiges d'avenir", "Valorisation du bois de service (perches, feu, petits copeaux)", "Bilan biomasse interne et discussion futur standard carbone"]},
]


def build_restoration_plan(parcel: Optional[Any], country: str) -> Dict[str, Any]:
    catalog = SPECIES_CATALOG.get(country, SPECIES_CATALOG["MDG"])
    area_ha = float(getattr(parcel, "area_ha", 5.0) or 5.0)

    # Répartition indicative par famille d'usage (part de la surface boisée)
    use_mix = [
        {"use": "Bois de service / chauffe / perches", "share_pct": 35, "examples": [s["common_name"] for s in catalog if "bois" in " ".join(s["wood_use"]).lower()][:3]},
        {"use": "Alimentation / fruit / épice / médicinal", "share_pct": 30, "examples": [s["common_name"] for s in catalog if any(k in " ".join(s["uses"]).lower() for k in ["fruit", "aliment", "médic", "épice", "feuilles"])][:3]},
        {"use": "Brise-vent / clôture / protection", "share_pct": 20, "examples": [s["common_name"] for s in catalog if any(k in " ".join(s["uses"]).lower() for k in ["brise-vent", "clôture", "ombre"])][:3]},
        {"use": "Sol et eau (fixation, érosion, ripisylve)", "share_pct": 15, "examples": [s["common_name"] for s in catalog if any(k in " ".join(s["uses"]).lower() for k in ["érosion", "sol", "ombre fixante", "ripisylve"])][:3]},
    ]

    # Estimation interne de biomasse : simple moyenne × surface boisée indicative
    planted_area_ha = round(area_ha * 0.12, 2)  # 12 % de la parcelle en arbres d'accompagnement
    avg_biomass = round(sum(s["biomass_tco2_ha_yr_estimate"] for s in catalog) / len(catalog), 1)
    estimated_tco2_yr = round(planted_area_ha * avg_biomass, 1)

    return {
        "country": country,
        "parcel_name": getattr(parcel, "name", None) or "Parcelle non renseignée",
        "area_ha": area_ha,
        "planted_area_ha_estimate": planted_area_ha,
        "species": catalog,
        "use_mix": use_mix,
        "zones": ZONE_PLAN,
        "schedule_months": SCHEDULE_MONTHS,
        "biomass_estimate": {
            "estimated_tco2_ha_yr": avg_biomass,
            "estimated_total_tco2_yr_on_parcel": estimated_tco2_yr,
            "note": "Estimation interne de culture, non certifiée. Un crédit carbone nécessite un standard reconnu (ex. VCS, Plan Vivo) et un auditeur externe.",
        },
        "data_mode": "reference_catalog",
    }


# ---------------------------------------------------------------------------
# 3. Agro-tourisme : points d'intérêt proches, distance GPS
# ---------------------------------------------------------------------------
TOURISM_POINTS: Dict[str, List[Dict[str, Any]]] = {
    "MDG": [
        {"name": "Ferme vanille d'Ambanja", "type": "Ferme / culture", "lat": -13.68, "lng": 48.45,
         "interest": "Visite de culture de vanille, récolte et préparation", "season": "Octobre–mars"},
        {"name": "Nosy Be — plages et sentiers côtiers", "type": "Paysage côtier", "lat": -13.32, "lng": 48.24,
         "interest": "Sortie nature après la visite de domaine, plages et palmeraies", "season": "Mai–novembre"},
        {"name": "Montagne d'Ambre (Jardin d'État)", "type": "Réserve naturelle", "lat": -12.58, "lng": 49.16,
         "interest": "Forêt humide endémique, cascades, sentiers guidés", "season": "Toute l'année, préférence mai–octobre"},
        {"name": "Lokobe (forêt sèche à l'Ouest de Nosy Be)", "type": "Forêt protégée", "lat": -13.42, "lng": 48.22,
         "interest": "Lémuriens et arbres anciens, complément pédagogique biodiversité", "season": "Mai–novembre"},
        {"name": "Tsingy Rouge (diabolon)", "type": "Site géologique", "lat": -12.27, "lng": 49.29,
         "interest": "Formation lateritique rouge courte randonnée près d'Antsiranana", "season": "Toute l'année"},
        {"name": "MARCHÉ d'Ambilobe (épices et produits vivriers)", "type": "Marché local", "lat": -13.65, "lng": 48.46,
         "interest": "Filières vanille, girofle, gingembre ; rencontre producteurs", "season": "Marchés hebdomadaires"},
    ],
    "LUX": [
        {"name": "Verger conservatoire et sentier des saveurs (Clervaux)", "type": "Verger / agro-tourisme", "lat": 50.04, "lng": 6.03,
         "interest": "Variétés fruitières régionales, cueillette selon saison", "season": "Juin–octobre"},
        {"name": "Vallée de l'Alzette et prairies humides", "type": "Randonnée nature", "lat": 49.50, "lng": 6.12,
         "interest": "Boucles piétonnes le long des zones de ripisylve restaurées", "season": "Avril–octobre"},
        {"name": "Coteaux de la Moselle (vignoble)", "type": "Paysage viticole", "lat": 49.61, "lng": 6.37,
         "interest": "Vignes en terrasses et lieux-dits complémentaires au paysage agricole", "season": "Août–novembre"},
        {"name": "Forêt de Grünewald / forêt urbaine périphérique", "type": "Forêt de promenade", "lat": 49.62, "lng": 6.13,
         "interest": "Sentiers famille et observation de la stratification arborescente", "season": "Mai–septembre"},
        {"name": "Ferme houblonnière / petite culture locale (région Eischen)", "type": "Ferme visite", "lat": 49.69, "lng": 5.87,
         "interest": "Exploitation diversifiée, produits fermiers et discussion rotation", "season": "Juin–septembre"},
    ],
}


def _haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 1)


def list_tourism_points(lat: Optional[float], lng: Optional[float], country: str) -> Dict[str, Any]:
    points = TOURISM_POINTS.get(country, TOURISM_POINTS["MDG"])
    enriched = []
    for p in points:
        item = dict(p)
        if lat is not None and lng is not None:
            item["distance_km_from_parcel"] = _haversine(lat, lng, p["lat"], p["lng"])
        enriched.append(item)
    enriched.sort(key=lambda x: x.get("distance_km_from_parcel", 0))
    return {
        "country": country,
        "points": enriched,
        "note": "Sélection à visée agro-touristique et pédagogique ; la réservation reste à traiter avec les guides ou sites locaux.",
    }


# ---------------------------------------------------------------------------
# 4. Contrôle GPS de la parcelle
# ---------------------------------------------------------------------------
GEOBOX = {
    "MDG": {"lat_min": -14.6, "lat_max": -11.3, "lng_min": 47.4, "lng_max": 50.7,
            "reference_name": "Région Diana (Nord de Madagascar)",
            "center": {"lat": -13.25, "lng": 49.0}},
    "LUX": {"lat_min": 49.40, "lat_max": 50.18, "lng_min": 5.72, "lng_max": 6.50,
            "reference_name": "Grand-Duché de Luxembourg",
            "center": {"lat": 49.77, "lng": 6.10}},
}


def gps_check(parcel: Any) -> Dict[str, Any]:
    country = getattr(parcel, "country", None) or "MDG"
    lat = getattr(parcel, "latitude", None)
    lng = getattr(parcel, "longitude", None)
    box = GEOBOX.get(country, GEOBOX["MDG"])

    issues: List[str] = []
    status = "ok"

    if lat is None or lng is None:
        status = "missing"
        issues.append("Coordonnées GPS absentes : relever le point au centre de la parcelle.")
    else:
        if not (box["lat_min"] <= lat <= box["lat_max"] and box["lng_min"] <= lng <= box["lng_max"]):
            status = "out_of_box"
            issues.append(
                f"Point hors de la zone attendue ({box['reference_name']}). Vérifier l'unité (degrés décimaux), "
                f"le signe de latitude (négatif pour Madagascar) et le relevé."
            )
        if abs(lng - box["center"]["lng"]) > 0.6 or abs(lat - box["center"]["lat"]) > 1.2:
            issues.append("Point situé en périphérie de la région : ajouter un second point ou un polygone pour décrire la parcelle.")
        if getattr(parcel, "slope_pct", None) is None:
            issues.append("Pente absente : une pente estimée améliore le choix des espèces anti-érosion.")
        if getattr(parcel, "elevation_m", None) is None:
            issues.append("Altitude absente : relever le GPS en altitude pour affiner la tolérance climatique.")

    if status == "ok" and issues:
        status = "warn"

    return {
        "status": status,
        "country": country,
        "coordinates": {"latitude": lat, "longitude": lng},
        "valid_range": box,
        "issues": issues,
        "suggestions": [
            "Utiliser le centre géométrique de la parcelle en cas de point unique incertain.",
            "Saisir 3 à 6 points de contour ou un polygone si la parcelle est longue ou morcelée.",
            "Recaler le relevé tôt le matin sans couverture nuageuse basse et activer le GPS avant de pénétrer au champ.",
            "Pour les parcelles de grande taille, croiser le GPS avec l'orthophoto (Esri/NASA).",
        ],
        "reference_center": box["center"],
    }
