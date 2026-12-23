import os
import secrets
import shutil
import tempfile
import uuid
import pytest

# Isolate database, uploads, and reports BEFORE importing app modules during test collection
_TEST_TMP_DIR = tempfile.mkdtemp(prefix="terralux_pytest_")
_TEST_DB_PATH = os.path.join(_TEST_TMP_DIR, "test_terralux.db")
_TEST_UPLOAD_DIR = os.path.join(_TEST_TMP_DIR, "uploads")
_TEST_REPORTS_DIR = os.path.join(_TEST_TMP_DIR, "reports")
_TEST_PASSPORTS_DIR = os.path.join(_TEST_REPORTS_DIR, "passports")
os.makedirs(_TEST_UPLOAD_DIR, exist_ok=True)
os.makedirs(_TEST_PASSPORTS_DIR, exist_ok=True)

os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB_PATH}"
os.environ["UPLOAD_DIR"] = _TEST_UPLOAD_DIR
os.environ["REPORTS_DIR"] = _TEST_REPORTS_DIR
os.environ["PASSPORTS_DIR"] = _TEST_PASSPORTS_DIR
os.environ["JWT_SECRET"] = secrets.token_urlsafe(48)
os.environ["CORS_ORIGINS"] = '["http://localhost:5173","http://localhost:8000"]'

from fastapi.testclient import TestClient  # noqa: E402
from app.db import SessionLocal, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402
from app.auth import get_password_hash, create_access_token  # noqa: E402
from db_seed import seed_database  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def init_isolated_db():
    init_db()
    seed_database()
    yield
    shutil.rmtree(_TEST_TMP_DIR, ignore_errors=True)


def create_user_and_headers(email: str | None = None, password: str = "StrongPass!2026", role: str = "farmer"):
    """Creates a user in the isolated test DB and returns (user_id, auth_headers)."""
    db = SessionLocal()
    try:
        user_email = email or f"user-{uuid.uuid4().hex[:8]}@terralux.test"
        existing = db.query(User).filter(User.email == user_email).first()
        if not existing:
            existing = User(
                email=user_email,
                password_hash=get_password_hash(password),
                role=role,
                language="en",
            )
            db.add(existing)
            db.commit()
            db.refresh(existing)
        token = create_access_token(data={"sub": existing.id, "role": existing.role})
        return existing.id, {"Authorization": f"Bearer {token}"}
    finally:
        db.close()


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def user_a():
    return create_user_and_headers()


@pytest.fixture
def user_b():
    return create_user_and_headers()


@pytest.fixture
def auth_headers(user_a):
    return user_a[1]
