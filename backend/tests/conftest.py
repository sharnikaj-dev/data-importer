from __future__ import annotations

import io
from pathlib import Path

import pytest

from app import create_app


@pytest.fixture()
def app(tmp_path):
    database_path = tmp_path / "test.db"
    application = create_app(
        {
            "TESTING": True,
            "DATABASE_URL": f"sqlite:///{database_path.as_posix()}",
            "ALLOW_SQLITE_FALLBACK": False,
            "MAX_UPLOAD_MB": 10,
        }
    )
    yield application
    engine = application.extensions.get("db_engine")
    if engine is not None:
        engine.dispose()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def sample_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "sample_data"


def upload_sample(client, schema_id: int, filename: str = "customer_contacts_messy.csv"):
    sample_path = Path(__file__).resolve().parents[2] / "sample_data" / filename
    with open(sample_path, "rb") as handle:
        content = handle.read()
    return client.post(
        "/api/imports/upload",
        data={
            "schema_id": str(schema_id),
            "file": (io.BytesIO(content), filename),
        },
        content_type="multipart/form-data",
    )


def schema_by_name(client, name: str) -> dict:
    response = client.get("/api/schemas")
    assert response.status_code == 200
    return next(schema for schema in response.get_json()["schemas"] if schema["name"] == name)


CUSTOMER_MAPPING = {
    "full_name": "Full Name",
    "email": "Email Address",
    "phone": "Phone Number",
    "company": "Company Name",
    "plan_tier": "Plan Tier",
}
