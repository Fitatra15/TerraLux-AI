import logging
from typing import Dict, List

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker
from app.config import settings

logger = logging.getLogger("terralux.db")

# Engine configuration with sqlite thread safety if needed
connect_args = {}
if settings.DATABASE_URL.startswith("sqlite"):
    connect_args = {"check_same_thread": False}

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

# Colonnes historiquement ajoutées hors Alembic (contrôle explicite en lecture seule)
_REQUIRED_COLUMNS: Dict[str, List[str]] = {
    "parcels": [
        "user_id",
        "region_natural",
        "canton",
        "elevation_m",
        "slope_pct",
        "boundary_geojson",
        "perimeter_m",
        "geometry_source",
        "geometry_hash",
    ],
    "parcel_photos": ["photo_type", "caption", "latitude", "longitude"],
    "plants": ["yield_t_ha", "price_eur_t", "input_cost_eur_ha"],
    "regions": ["country"],
    "cantons": ["country"],
    "communes": ["country"],
    "localities": ["country"],
}


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def inspect_schema_gaps(target_engine=None) -> Dict[str, List[str]]:
    """Détecte les colonnes attendues manquantes sans modifier la base silencieusement."""
    eng = target_engine or engine
    inspector = inspect(eng)
    existing_tables = set(inspector.get_table_names())
    gaps: Dict[str, List[str]] = {}
    for table_name, expected_cols in _REQUIRED_COLUMNS.items():
        if table_name not in existing_tables:
            gaps[table_name] = list(expected_cols)
            continue
        present_cols = {col["name"] for col in inspector.get_columns(table_name)}
        missing = [c for c in expected_cols if c not in present_cols]
        if missing:
            gaps[table_name] = missing
    return gaps


def _apply_legacy_auto_patch(conn) -> None:
    """Mode de compatibilité hérité (désactivé par défaut). Utiliser Alembic à la place."""
    if settings.DATABASE_URL.startswith("postgresql"):
        stmts = [
            "ALTER TABLE parcels ADD COLUMN IF NOT EXISTS region_natural VARCHAR(100);",
            "ALTER TABLE parcels ADD COLUMN IF NOT EXISTS canton VARCHAR(100);",
            "ALTER TABLE parcels ADD COLUMN IF NOT EXISTS elevation_m FLOAT DEFAULT 250.0;",
            "ALTER TABLE parcels ADD COLUMN IF NOT EXISTS slope_pct FLOAT DEFAULT 2.0;",
            "ALTER TABLE parcel_photos ADD COLUMN IF NOT EXISTS photo_type VARCHAR(20) DEFAULT 'leaf';",
            "ALTER TABLE parcel_photos ADD COLUMN IF NOT EXISTS caption TEXT;",
            "ALTER TABLE parcel_photos ADD COLUMN IF NOT EXISTS latitude FLOAT;",
            "ALTER TABLE parcel_photos ADD COLUMN IF NOT EXISTS longitude FLOAT;",
            "ALTER TABLE plants ADD COLUMN IF NOT EXISTS yield_t_ha FLOAT DEFAULT 4.0;",
            "ALTER TABLE plants ADD COLUMN IF NOT EXISTS price_eur_t FLOAT DEFAULT 250.0;",
            "ALTER TABLE plants ADD COLUMN IF NOT EXISTS input_cost_eur_ha FLOAT DEFAULT 600.0;",
            "ALTER TABLE regions ADD COLUMN IF NOT EXISTS country VARCHAR(10) DEFAULT 'LUX';",
            "ALTER TABLE cantons ADD COLUMN IF NOT EXISTS country VARCHAR(10) DEFAULT 'LUX';",
            "ALTER TABLE communes ADD COLUMN IF NOT EXISTS country VARCHAR(10) DEFAULT 'LUX';",
            "ALTER TABLE localities ADD COLUMN IF NOT EXISTS country VARCHAR(10) DEFAULT 'LUX';",
        ]
        for stmt in stmts:
            conn.execute(text(stmt))
        conn.commit()
    else:
        sqlite_patches = [
            ("parcels", "region_natural", "VARCHAR(100)"),
            ("parcels", "canton", "VARCHAR(100)"),
            ("parcels", "elevation_m", "FLOAT DEFAULT 250.0"),
            ("parcels", "slope_pct", "FLOAT DEFAULT 2.0"),
            ("parcel_photos", "photo_type", "VARCHAR(20) DEFAULT 'leaf'"),
            ("parcel_photos", "caption", "TEXT"),
            ("parcel_photos", "latitude", "FLOAT"),
            ("parcel_photos", "longitude", "FLOAT"),
            ("plants", "yield_t_ha", "FLOAT DEFAULT 4.0"),
            ("plants", "price_eur_t", "FLOAT DEFAULT 250.0"),
            ("plants", "input_cost_eur_ha", "FLOAT DEFAULT 600.0"),
            ("regions", "country", "VARCHAR(10) DEFAULT 'LUX'"),
            ("cantons", "country", "VARCHAR(10) DEFAULT 'LUX'"),
            ("communes", "country", "VARCHAR(10) DEFAULT 'LUX'"),
            ("localities", "country", "VARCHAR(10) DEFAULT 'LUX'"),
        ]
        for table_name, col_name, col_def in sqlite_patches:
            rows = conn.execute(text(f"PRAGMA table_info({table_name});")).fetchall()
            col_names = {r[1] for r in rows}
            if col_name not in col_names:
                conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def};"))
        conn.commit()


def init_db():
    """Initializes database tables (dev/tests) and logs schema drift instead of mutating silently."""
    if settings.DATABASE_URL.startswith("postgresql"):
        try:
            with engine.connect() as conn:
                conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis;"))
                conn.commit()
        except Exception as exc:
            logger.warning("PostGIS extension could not be enabled automatically (continuing without it): %s", exc)

    if settings.AUTO_CREATE_TABLES:
        Base.metadata.create_all(bind=engine)

    gaps = inspect_schema_gaps(engine)
    if not gaps:
        return

    if settings.LEGACY_SCHEMA_AUTO_PATCH:
        logger.warning(
            "LEGACY_SCHEMA_AUTO_PATCH=True : application des patches manuels pour %s. "
            "Privilégiez 'alembic upgrade head'.",
            gaps,
        )
        try:
            with engine.connect() as conn:
                _apply_legacy_auto_patch(conn)
        except Exception as exc:
            logger.error("Échec du patch de schéma hérité : %s", exc)
            raise
    else:
        logger.warning(
            "Écarts de schéma détectés (%s). Aucune modification silencieuse effectuée : "
            "exécutez 'alembic upgrade head'.",
            gaps,
        )
