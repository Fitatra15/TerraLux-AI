from pydantic import BaseModel, EmailStr, Field, ConfigDict
from typing import Optional, List, Dict, Any
from datetime import datetime, date

# --- Health ---
class HealthResponse(BaseModel):
    status: str = "ok"
    version: str = "2.0.0"
    revision: Optional[str] = None

# --- Auth ---
class UserRegister(BaseModel):
    email: EmailStr
    password: str
    # Public registration is restricted to 'farmer'. Institutional roles require admin provisioning.
    role: str = Field(default="farmer", pattern="^farmer$")
    language: str = "en"

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    role: str

class UserProfile(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    role: str
    language: str
    created_at: Optional[datetime] = None

# --- Parcels ---
class ParcelCreate(BaseModel):
    name: Optional[str] = "My Parcel"
    latitude: float
    longitude: float
    country: Optional[str] = None
    area_ha: Optional[float] = 1.0
    elevation_m: Optional[float] = 250.0
    slope_pct: Optional[float] = 2.0
    canton: Optional[str] = None
    region_natural: Optional[str] = None
    boundary_geojson: Optional[Dict[str, Any]] = None
    geometry_source: Optional[str] = "user_drawn"

class ParcelGeometryUpdate(BaseModel):
    geometry: Dict[str, Any]
    source: str = Field(default="user_drawn", pattern="^(user_drawn|imported_geojson)$")

class ParcelGeometryOut(BaseModel):
    parcel_id: str
    has_geometry: bool
    geometry: Optional[Dict[str, Any]] = None
    geometry_source: str = "centroid_only"
    area_ha: Optional[float] = None
    perimeter_m: Optional[float] = None
    centroid: Dict[str, float]
    bbox: Optional[List[float]] = None
    vertex_count: int = 0
    geometry_hash: Optional[str] = None
    calculation_method: str
    limitations: List[str] = Field(default_factory=list)
    provenance: Optional[Dict[str, Any]] = None

class EOAcquisitionRequest(BaseModel):
    scene_id: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    max_cloud_cover_pct: float = Field(default=60.0, ge=0.0, le=100.0)
    indices: List[str] = Field(default_factory=lambda: ["NDVI", "NDMI", "NDWI", "EVI"])
    force_refresh: bool = False

class EOCompareRequest(BaseModel):
    older_observation_id: str
    newer_observation_id: str

class ParcelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: Optional[str] = None
    latitude: float
    longitude: float
    country: Optional[str] = None
    region: Optional[str] = None
    canton: Optional[str] = None
    region_natural: Optional[str] = None
    area_ha: Optional[float] = 1.0
    elevation_m: Optional[float] = 250.0
    slope_pct: Optional[float] = 2.0
    boundary_geojson: Optional[Dict[str, Any]] = None
    perimeter_m: Optional[float] = None
    geometry_source: Optional[str] = None
    has_geometry: bool = False
    created_at: Optional[datetime] = None
    soil_type: Optional[str] = None
    score: Optional[float] = None
    status: Optional[str] = "Ready"

class ParcelPhotoOut(BaseModel):
    photo_id: str
    url: str
    photo_type: Optional[str] = "leaf"
    caption: Optional[str] = None
    taken_at: Optional[datetime] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None

class ParcelPhotoItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    parcel_id: str
    url: str
    photo_type: Optional[str] = "leaf"
    caption: Optional[str] = None
    size_bytes: Optional[int] = None
    taken_at: Optional[datetime] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None

# --- Recommendations ---
class RecommendationReason(BaseModel):
    positive: List[str] = []
    negative: List[str] = []
    rotation: Optional[str] = None

class CropRecommendationItem(BaseModel):
    plant_id: str
    name: str
    plant_name_fr: Optional[str] = None
    scientific_name: Optional[str] = None
    score: float
    reasons: RecommendationReason
    yield_t_ha: Optional[float] = None
    expected_yield_t: Optional[float] = None
    price_eur_t: Optional[float] = None
    gross_revenue_eur: Optional[float] = None
    gross_revenue_mga: Optional[float] = None
    input_cost_eur: Optional[float] = None
    net_margin_eur: Optional[float] = None
    market_risk: Optional[str] = "Low"  # Low, Medium, High
    market_risk_justification: Optional[str] = None

class CropEconomicItem(BaseModel):
    crop_name: str
    scientific_name: Optional[str] = None
    area_ha: float
    yield_t_ha: float
    expected_yield_t: float
    price_eur_t: float
    gross_revenue_eur: float
    gross_revenue_mga: Optional[float] = None
    input_cost_eur_ha: float
    input_cost_total_eur: float
    net_margin_eur: float
    profitability_score: float
    market_risk: str
    market_risk_justification: str

class ParcelEconomicsResponse(BaseModel):
    parcel_id: str
    parcel_name: str
    country: str
    area_ha: float
    elevation_m: Optional[float] = None
    slope_pct: Optional[float] = None
    currency: str
    economic_items: List[CropEconomicItem]
    inflation_context: str

class RecommendationResponse(BaseModel):
    parcel_id: str
    top3: List[CropRecommendationItem]
    engine_version: str = "rules-v2"
    provenance: Optional[Dict[str, Any]] = None

# --- Events ---
class EventOut(BaseModel):
    id: Optional[str] = None
    type: str
    start: Optional[str] = None
    end: Optional[str] = None
    source: Optional[str] = None
    confidence: Optional[float] = 0.90

# --- Soil ---
class SoilPropertyItem(BaseModel):
    value: float
    unit: str
    depth: str
    status: str

class SoilProfileResponse(BaseModel):
    parcel_id: str
    wrb_class: str
    richness_index: float
    richness_label: str
    properties: Dict[str, SoilPropertyItem]
    deficiencies: List[str]
    interpretation: str
    provenance: Optional[Dict[str, Any]] = None

# --- Diseases ---
class DiseaseRiskOut(BaseModel):
    disease: str
    risk_level: str # low, medium, high
    confidence: float
    reason: Optional[str] = None
    source: Optional[str] = None
    observed: Optional[Dict[str, Any]] = None
    provenance: Optional[Dict[str, Any]] = None

# --- Diagnosis (Leaf Vision & Multimodal Context Fusion — Mission 0.5) ---
class DiagnosisResponse(BaseModel):
    status: str = "model_unavailable"
    image_confidence: Optional[float] = None
    climate_plausibility: Optional[float] = None
    soil_plausibility: Optional[float] = None
    contextual_confidence: Optional[float] = None
    final_diagnosis: str
    explanation: str
    warning: Optional[str] = None
    top_3_image: List[Dict[str, Any]] = []
    model_info: Optional[Dict[str, Any]] = None
    image_quality: Optional[Dict[str, Any]] = None
    symptom_indicators: Optional[Dict[str, Any]] = None
    data_sources_used: List[str] = []
    limitations: List[str] = []
    next_steps: List[str] = []

# --- Chat ---
class ChatRequest(BaseModel):
    message: str
    parcel_id: Optional[str] = None
    session_id: Optional[str] = None

class ChatResponse(BaseModel):
    response: str
    tool_calls: List[Dict[str, Any]] = []
    session_id: Optional[str] = None
    message_id: Optional[str] = None

class ChatFeedbackCreate(BaseModel):
    message_id: str
    rating: int # 1 for up, -1 for down
    comment: Optional[str] = None

class ChatFeedbackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    message_id: str
    rating: int
    comment: Optional[str] = None
    created_at: datetime

class ChatMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    role: str
    content: str
    tool_calls: Optional[Any] = None
    created_at: datetime

class ChatSessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    parcel_id: Optional[str] = None
    created_at: datetime
    messages: List[ChatMessageOut] = []

# --- Crops (Fiche Plante) ---
class PlantDetailOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name_fr: str
    name_en: Optional[str] = None
    scientific_name: Optional[str] = None
    family: Optional[str] = None
    type: Optional[str] = None
    temp_min: Optional[float] = None
    temp_max: Optional[float] = None
    rain_min: Optional[float] = None
    rain_max: Optional[float] = None
    ph_min: Optional[float] = None
    ph_max: Optional[float] = None
    source: Optional[str] = "FAO ECOCROP"
    suitable_countries: List[str] = []

# --- Alerts ---
class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    parcel_id: str
    type: str
    severity: str
    text: str
    created_at: datetime
    read: bool

# --- Dashboard Stats ---
class RegionStat(BaseModel):
    region: str
    country: str
    parcels_count: int
    avg_soil_richness: float
    top_recommended_crop: str
    cyclone_risk: str
    drought_risk: str

class StatsOverviewResponse(BaseModel):
    total_parcels: int
    total_area_ha: float
    active_farmers: int
    regions: List[RegionStat]
    # "live" = computed from the database; "demo" = fallback reference values while empty
    data_mode: Optional[str] = "demo"

# --- Reforestation ---
class ReforestationZoneOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: Optional[str] = None
    risk_type: Optional[str] = None
    polygon_geojson: Optional[Dict[str, Any]] = None
    species_proposed: Optional[List[str]] = None
    area_ha: Optional[float] = None

# --- Jumeau de Rupture (Innovation I2) ---
class RuptureSimulateRequest(BaseModel):
    region: str = "Luxembourg"
    stress_type: str = "drought" # drought, cyclone, flood, pathogen
    duration_days: int = 30
    country: Optional[str] = None
