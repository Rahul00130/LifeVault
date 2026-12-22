from datetime import datetime
from uuid import UUID

from fastapi.testclient import TestClient

from app.core.settings import Settings
from app.main import create_app


def client(**kwargs):
    values = {"service_profile": "native", "database_url": None, "app_env": "test"} | kwargs
    return TestClient(create_app(Settings(_env_file=None, **values)))


def test_health_and_headers():
    response = client().get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert datetime.fromisoformat(response.json()["timestamp"]).utcoffset().total_seconds() == 0
    assert UUID(response.headers["X-Request-ID"]).version == 4
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["X-Content-Type-Options"] == "nosniff"


def test_native_readiness_requires_postgres_and_checks_storage(tmp_path):
    response = client(
        local_storage_root=tmp_path,
        document_key_root=None,
    ).get("/api/v1/ready")
    assert response.status_code == 503
    assert response.json() == {
        "status": "unavailable",
        "dependencies": {"postgresql": "unconfigured", "storage": "up"},
    }
    assert list(tmp_path.iterdir()) == []


def test_native_reports_postgres_failure(tmp_path):
    api = client(
        database_url="postgresql+psycopg://test@127.0.0.1:1/test",
        local_storage_root=tmp_path,
        document_key_root=None,
    )
    response = api.get("/api/v1/ready")
    assert response.status_code == 503
    assert response.json()["dependencies"] == {"postgresql": "down", "storage": "up"}


def test_native_reports_missing_or_invalid_storage(tmp_path):
    missing = tmp_path / "missing"
    file = tmp_path / "file"
    file.write_bytes(b"synthetic")
    for path in (missing, file):
        response = client(local_storage_root=path).get("/api/v1/ready")
        assert response.status_code == 503
        assert response.json()["dependencies"]["storage"] == "down"
    assert not missing.exists()


def test_deployment_requires_optional_integrations():
    response = client(
        service_profile="deployment", redis_url=None, s3_endpoint_url=None,
        s3_access_key_id=None, s3_secret_access_key=None, s3_bucket=None,
    ).get("/api/v1/ready")
    assert response.status_code == 503
    assert response.json()["dependencies"] == {
        "postgresql": "unconfigured", "redis": "down", "storage": "down",
    }


def test_cors():
    api = client()
    allowed = api.get("/api/v1/health", headers={"Origin": "http://localhost:5173"})
    denied = api.get("/api/v1/health", headers={"Origin": "https://other.invalid"})
    assert allowed.headers["Access-Control-Allow-Origin"] == "http://localhost:5173"
    assert "Access-Control-Allow-Origin" not in denied.headers


def test_safe_error_and_openapi():
    api = client()
    error = api.get("/synthetic-missing-route")
    assert error.json() == {"detail": "Not Found", "request_id": error.headers["X-Request-ID"]}
    assert {"/api/v1/health", "/api/v1/ready", "/api/v1/auth/login"} <= set(api.get("/openapi.json").json()["paths"])
