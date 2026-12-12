import os

import pytest
from fastapi.testclient import TestClient

from app.core.database import check_database
from app.core.settings import Settings
from app.main import create_app


@pytest.mark.skipif(
    os.getenv("LIFEVAULT_TEST_POSTGRES") != "1",
    reason="Requires a configured native PostgreSQL LifeVault application role",
)
def test_live_postgres_and_readiness(tmp_path):
    settings = Settings(service_profile="native", local_storage_root=tmp_path)
    assert settings.database_url is not None, "Set DATABASE_URL in the ignored .env"
    check_database(settings.database_url.get_secret_value(), verify_native_role=True)
    response = TestClient(create_app(settings)).get("/api/v1/ready")
    assert response.status_code == 200
    dependencies = response.json()["dependencies"]
    assert dependencies["postgresql"] == dependencies["storage"] == "up"
    if settings.document_key_root is not None:
        assert dependencies["document_keys"] == "up"
