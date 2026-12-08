"""
Isolation globale de la suite de tests TerraLux AI.

- Base SQLite temporaire par session (aucune pollution de terralux.db).
- Répertoire d'uploads temporaire.
- Jeu de référence ensemencé une fois par session (plantes ECOCROP,
  parcelles de démonstration, profils de sol) pour les tests qui
  s'appuient sur un jeu minimal cohérent.
"""
import os
import tempfile
import pathlib

_TMP = pathlib.Path(tempfile.mkdtemp(prefix="terralux-tests-"))
os.environ["DATABASE_URL"] = "sqlite:///" + str(_TMP / "test_terralux.db")
os.environ.setdefault("JWT_SECRET", "test-secret-key-terralux")
os.environ.setdefault("UPLOAD_DIR", str(_TMP / "uploads"))
os.environ.setdefault("ENVIRONMENT", "test")

import pytest  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _seed_reference_dataset():
    from app.db import init_db
    from db_seed import seed_database

    init_db()
    seed_database()
    yield
