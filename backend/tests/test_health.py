from importlib import import_module

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.main import create_app

health_module = import_module("app.api.v1.health")


@pytest.fixture
def client():
    with TestClient(create_app()) as test_client:
        yield test_client


def test_health_is_independent_of_database(client, monkeypatch):
    def fail():
        raise AssertionError("La liveness ne doit pas interroger PostgreSQL")

    monkeypatch.setattr(health_module, "check_database", fail)
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "stockpilot-api", "version": "0.4.0"}
    assert response.headers["x-request-id"]


def test_ready_when_database_responds(client, monkeypatch):
    monkeypatch.setattr(health_module, "check_database", lambda: None)
    response = client.get("/api/v1/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "up"}


def test_ready_returns_503_without_leaking_secrets(client, monkeypatch):
    def fail():
        raise OperationalError("SELECT 1", {}, Exception("password=private-secret"))

    monkeypatch.setattr(health_module, "check_database", fail)
    response = client.get("/api/v1/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "database": "down"}
    assert "private-secret" not in response.text


def test_cors_accepts_only_local_origin(client):
    allowed = client.get("/api/v1/health", headers={"Origin": "http://localhost:5173"})
    denied = client.get("/api/v1/health", headers={"Origin": "https://untrusted.example"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-origin" not in denied.headers


def test_openapi_documents_readiness_failure(client):
    response = client.get("/openapi.json")
    assert response.status_code == 200
    assert "503" in response.json()["paths"]["/api/v1/ready"]["get"]["responses"]
    assert client.get("/docs").status_code == 200


def test_unexpected_errors_are_sanitized(caplog):
    application = create_app()

    @application.get("/test-error")
    def fail():
        raise RuntimeError("private-secret")

    with TestClient(application, raise_server_exceptions=False) as client:
        response = client.get("/test-error")
    assert response.status_code == 500
    assert "private-secret" not in response.text
    assert response.json()["request_id"]
    assert response.headers["x-request-id"]
    assert "private-secret" not in caplog.text
