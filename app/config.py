import json
import logging
import os
import secrets
from typing import List, Optional

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger("terralux.config")

_FORBIDDEN_JWT_SECRETS = {
    "terralux_hackathon_super_secret_jwt_2026",
    "terralux_super_secret_jwt_key_hackathon_2026",
    "terralux_eu_sovereign_master_key_2026",
    "changeme",
    "change_me",
    "secret",
}
_MIN_PROD_JWT_SECRET_LENGTH = 32
_ALLOWED_JWT_ALGORITHMS = {"HS256", "HS384", "HS512"}
_DEFAULT_DEV_CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
]


def _parse_cors_origins(value) -> List[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(o).strip().rstrip("/") for o in value if str(o).strip()]
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return []
        if raw.startswith("["):
            parsed = json.loads(raw)
            if not isinstance(parsed, list):
                raise ValueError("CORS_ORIGINS JSON value must be a list of origin strings.")
            return [str(o).strip().rstrip("/") for o in parsed if str(o).strip()]
        return [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]
    raise ValueError("CORS_ORIGINS must be a list or comma-separated string.")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(case_sensitive=True, env_file=".env", extra="allow")

    PROJECT_NAME: str = "TerraLux AI"
    VERSION: str = "2.0.0"
    API_V1_STR: str = ""
    ENVIRONMENT: str = "development"

    # LLM & Function Calling (OpenAI, Groq, Ollama, Tavily)
    OPENAI_API_KEY: Optional[str] = None
    GROQ_API_KEY: Optional[str] = None
    TAVILY_API_KEY: Optional[str] = None
    OLLAMA_URL: Optional[str] = None
    LLM_MODEL: str = "llama-3.3-70b-versatile"

    # Database & migrations
    DATABASE_URL: str = "sqlite:///./terralux.db"
    AUTO_CREATE_TABLES: bool = True
    LEGACY_SCHEMA_AUTO_PATCH: bool = False
    SEED_DEMO_PARCELS: Optional[bool] = None

    # Storage backend ('local' par défaut ; 's3' préparé pour future intégration MinIO / S3)
    STORAGE_BACKEND: str = "local"
    REPORTS_DIR: str = "reports"
    PASSPORTS_DIR: str = "reports/passports"
    S3_ENDPOINT_URL: Optional[str] = None
    S3_REGION: str = "eu-central-1"
    S3_BUCKET: Optional[str] = None
    S3_ACCESS_KEY: Optional[str] = None
    S3_SECRET_KEY: Optional[str] = None
    S3_KEY_PREFIX: str = "terralux"

    # Auth (no hardcoded secret default)
    JWT_SECRET: Optional[str] = None
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # CORS
    CORS_ORIGINS: List[str] = list(_DEFAULT_DEV_CORS_ORIGINS)
    CORS_ALLOW_CREDENTIALS: bool = True

    # Uploads (limites configurables pour sécuriser la mémoire et le décodage d'images)
    UPLOAD_DIR: str = "uploads"
    # Taille maximale autorisée par fichier uploadé (défaut : 10 Mo)
    MAX_UPLOAD_SIZE_BYTES: int = 10 * 1024 * 1024
    # Nombre maximal de pixels décodés (protection contre les bombes de décompression, défaut : 25 MP)
    MAX_IMAGE_PIXELS: int = 25_000_000
    # Taille de lecture incrémentale pour rejeter les fichiers trop lourds avant chargement complet (64 Ko)
    UPLOAD_CHUNK_SIZE_BYTES: int = 64 * 1024
    # Formats d'image autorisés après vérification de signature et décodage réel
    ALLOWED_IMAGE_FORMATS: List[str] = ["JPEG", "PNG", "WEBP"]
    # Qualité de ré-encodage haute fidélité après suppression des métadonnées EXIF (JPEG / WEBP)
    IMAGE_REENCODE_QUALITY: int = 95

    # Scoring weights (Prompt 3)
    WEIGHT_CLIMATE: float = 0.40
    WEIGHT_SOIL: float = 0.30
    WEIGHT_ROTATION: float = 0.30

    # Soil richness weights (Prompt 2 & 4)
    WEIGHT_DEPTH_0_5: float = 0.50
    WEIGHT_DEPTH_5_15: float = 0.30
    WEIGHT_DEPTH_15_30: float = 0.20

    # Soil Richness index component weights (Prompt 2)
    WEIGHT_RICHNESS_SOC: float = 0.40
    WEIGHT_RICHNESS_CEC: float = 0.30
    WEIGHT_RICHNESS_N: float = 0.20
    WEIGHT_RICHNESS_PH: float = 0.10

    # Multimodal context fusion weights (Prompt 6)
    WEIGHT_FUSION_IMAGE: float = 0.60
    WEIGHT_FUSION_CLIMATE: float = 0.25
    WEIGHT_FUSION_SOIL: float = 0.15

    # Mission 0.5 — Leaf vision model & real image-quality thresholds
    LEAF_MODEL_PATH: Optional[str] = None
    LEAF_MODEL_MANIFEST_PATH: Optional[str] = None
    LEAF_MODEL_MIN_CONFIDENCE: float = 0.45
    LEAF_MODEL_CONFIRMED_CONFIDENCE: float = 0.70
    LEAF_MIN_BLUR_SCORE: float = 40.0
    LEAF_MIN_DIMENSION_PX: int = 128

    # Mission 1.1-C — Copernicus Data Space Ecosystem (CDSE) Sentinel-2 L2A
    CDSE_CLIENT_ID: Optional[str] = None
    CDSE_CLIENT_SECRET: Optional[str] = None
    CDSE_TOKEN_URL: str = (
        "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
    )
    CDSE_STAC_URL: str = "https://stac.dataspace.copernicus.eu/v1"
    CDSE_PROCESS_URL: str = "https://sh.dataspace.copernicus.eu/api/v1/process"
    CDSE_TIMEOUT_SECONDS: float = 30.0
    CDSE_MAX_RETRIES: int = 2
    CDSE_MAX_DATE_RANGE_DAYS: int = 365
    CDSE_MAX_CONCURRENT_REQUESTS: int = 2
    CDSE_MIN_SECONDS_BETWEEN_USER_ACQUISITIONS: float = 5.0
    CDSE_MAX_OUTPUT_DIM_PX: int = 512
    CDSE_HARMONIZE_VALUES: bool = True

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins_field(cls, v):
        return _parse_cors_origins(v)

    @field_validator("JWT_ALGORITHM")
    @classmethod
    def validate_jwt_algorithm(cls, v: str) -> str:
        alg = (v or "").upper()
        if alg not in _ALLOWED_JWT_ALGORITHMS:
            raise ValueError(f"Unsupported JWT_ALGORITHM '{v}'. Allowed: {sorted(_ALLOWED_JWT_ALGORITHMS)}.")
        return alg

    @field_validator("ACCESS_TOKEN_EXPIRE_MINUTES")
    @classmethod
    def validate_token_expiry(cls, v: int) -> int:
        if v < 1 or v > 60 * 24 * 7:
            raise ValueError("ACCESS_TOKEN_EXPIRE_MINUTES must be between 1 and 10080 (7 days).")
        return v

    @field_validator("MAX_UPLOAD_SIZE_BYTES")
    @classmethod
    def validate_max_upload_size(cls, v: int) -> int:
        if v < 1024 or v > 100 * 1024 * 1024:
            raise ValueError("MAX_UPLOAD_SIZE_BYTES must be between 1024 bytes and 100 MB.")
        return v

    @field_validator("MAX_IMAGE_PIXELS")
    @classmethod
    def validate_max_image_pixels(cls, v: int) -> int:
        if v < 1 or v > 100_000_000:
            raise ValueError("MAX_IMAGE_PIXELS must be between 1 and 100,000,000 pixels.")
        return v

    @field_validator("UPLOAD_CHUNK_SIZE_BYTES")
    @classmethod
    def validate_upload_chunk_size(cls, v: int) -> int:
        if v < 1024 or v > 4 * 1024 * 1024:
            raise ValueError("UPLOAD_CHUNK_SIZE_BYTES must be between 1 KB and 4 MB.")
        return v

    @field_validator("ALLOWED_IMAGE_FORMATS")
    @classmethod
    def validate_allowed_image_formats(cls, v: List[str]) -> List[str]:
        supported = {"JPEG", "PNG", "WEBP"}
        normalized = [str(fmt).strip().upper() for fmt in v if str(fmt).strip()]
        if not normalized or not set(normalized).issubset(supported):
            raise ValueError(f"ALLOWED_IMAGE_FORMATS must be a non-empty subset of {sorted(supported)}.")
        return normalized

    @field_validator("IMAGE_REENCODE_QUALITY")
    @classmethod
    def validate_image_reencode_quality(cls, v: int) -> int:
        if v < 75 or v > 100:
            raise ValueError("IMAGE_REENCODE_QUALITY must be between 75 and 100.")
        return v

    @model_validator(mode="after")
    def validate_security_settings(self):
        env = (self.ENVIRONMENT or "development").strip().lower()
        is_production = env in {"production", "prod"}

        # Ollama fallback env name compatibility
        if not self.OLLAMA_URL:
            self.OLLAMA_URL = os.getenv("OLLAMA_HOST")

        # Validate CORS configuration
        if "*" in self.CORS_ORIGINS and self.CORS_ALLOW_CREDENTIALS:
            raise ValueError(
                "Invalid CORS configuration: wildcard origin '*' cannot be combined with allow_credentials=True."
            )

        if is_production and "CORS_ORIGINS" not in self.model_fields_set:
            # Fail closed in production when origins are not explicitly configured
            self.CORS_ORIGINS = []

        # Default demo parcel seeding: disabled in production to prevent orphaned user_id=NULL parcels
        if self.SEED_DEMO_PARCELS is None:
            self.SEED_DEMO_PARCELS = not is_production

        # Validate storage backend choice
        storage_mode = (self.STORAGE_BACKEND or "local").strip().lower()
        if storage_mode not in {"local", "s3"}:
            raise ValueError(f"Unsupported STORAGE_BACKEND '{self.STORAGE_BACKEND}'. Allowed: ['local', 's3'].")
        self.STORAGE_BACKEND = storage_mode

        # Validate JWT secret
        secret = (self.JWT_SECRET or "").strip()
        if is_production:
            if (
                not secret
                or len(secret) < _MIN_PROD_JWT_SECRET_LENGTH
                or secret.lower() in _FORBIDDEN_JWT_SECRETS
                or secret.lower().startswith("change_me")
            ):
                raise ValueError(
                    "Invalid production JWT_SECRET: must be set, not a placeholder/default, "
                    f"and at least {_MIN_PROD_JWT_SECRET_LENGTH} characters long."
                )
            self.JWT_SECRET = secret
        else:
            if not secret:
                self.JWT_SECRET = secrets.token_urlsafe(48)
                logger.warning(
                    "JWT_SECRET is not set in '%s' mode; generated an ephemeral runtime key "
                    "(tokens will be invalidated on restart).",
                    env,
                )
            else:
                self.JWT_SECRET = secret

        return self


settings = Settings()
