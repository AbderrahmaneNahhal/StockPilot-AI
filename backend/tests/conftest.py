import os
from pathlib import Path
import secrets
from datetime import datetime, timezone
from uuid import uuid4

os.environ["JWT_SECRET"] = secrets.token_urlsafe(64)

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_session
from app.main import create_app
from app.modules.auth.models import User
from app.modules.auth.security import hash_password
from app.modules.catalog.models import Brand, Category


@pytest.fixture(scope="session")
def integration_engine():
    raw = os.environ.get("TEST_DATABASE_URL")
    if not raw:
        pytest.skip("Base dédiée requise : utiliser scripts/run_backend_tests.py")
    url = make_url(raw)
    if not url.database or not url.database.endswith("_test"):
        pytest.fail("Refus d’utiliser une base autre que *_test")
    os.environ["DATABASE_URL"] = raw
    get_settings.cache_clear()
    command.upgrade(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")), "head")
    engine = create_engine(url, hide_parameters=True, connect_args={"connect_timeout": 3})
    yield engine
    engine.dispose()


@pytest.fixture
def db(integration_engine, tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "media_root", tmp_path / "images")
    connection = integration_engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    yield session
    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture
def api_client(db, monkeypatch):
    # Horloge déterministe : les pauses de la machine ne doivent pas expirer un
    # JWT entre deux assertions. Les tests d'expiration déplacent leurs dates.
    import jwt.api_jwt
    from app.modules.auth import security

    instant = datetime.now(timezone.utc)

    class TestDateTimeMeta(type):
        def __instancecheck__(cls, instance):
            return isinstance(instance, datetime)

    class TestDateTime(datetime, metaclass=TestDateTimeMeta):
        @classmethod
        def now(cls, tz=None):
            return instant.astimezone(tz) if tz else instant.replace(tzinfo=None)

    monkeypatch.setattr(security, "datetime", TestDateTime)
    monkeypatch.setattr(jwt.api_jwt, "datetime", TestDateTime)
    from app.modules.documents.availability import record_heartbeat

    monkeypatch.setattr(get_settings(), "documents_mode", "enabled")
    record_heartbeat(db, uuid4())
    db.commit()
    application = create_app()
    application.dependency_overrides[get_session] = lambda: db
    with TestClient(application) as client:
        yield client


@pytest.fixture
def accounts(db):
    password = secrets.token_urlsafe(18)
    hashed = hash_password(password)
    result = {}
    for role in ("ADMIN", "STOCK_MANAGER", "SALES_AGENT", "CUSTOMER"):
        user = User(
            username=role.lower(),
            display_name=f"Fictif {role}",
            password_hash=hashed,
            role=role,
            is_active=True,
        )
        db.add(user)
        result[role] = user
    db.commit()
    return {"users": result, "password": password}


@pytest.fixture
def auth_headers(api_client, accounts):
    def authenticate(role="ADMIN"):
        response = api_client.post(
            "/api/v1/auth/login", json={"username": role.lower(), "password": accounts["password"]}
        )
        assert response.status_code == 200, response.status_code
        return {"Authorization": "Bearer " + response.json()["access_token"]}

    return authenticate


@pytest.fixture
def taxonomies(db):
    category = Category(name="Écriture fictive", name_key="ecriture fictive")
    brand = Brand(name="Marque fictive", name_key="marque fictive")
    db.add_all([category, brand])
    db.commit()
    return category, brand


@pytest.fixture
def product_payload(taxonomies):
    category, brand = taxonomies
    return {
        "sku": "TEST-BLUE-001",
        "name": "Stylo bleu fictif",
        "category_id": str(category.id),
        "brand_id": str(brand.id),
        "pieces_per_box": 50,
        "packagings": [
            {"name": "Boîte", "unit": "BOX", "factor": "1", "is_reference": True},
            {"name": "Carton", "unit": "CARTON", "factor": "20", "is_reference": False},
        ],
    }
