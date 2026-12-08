"""FastAPI smoke tests (no database required)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def test_health(client: TestClient) -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json().get("status") == "ok"


def test_client_config(client: TestClient) -> None:
    r = client.get("/api/config/client")
    assert r.status_code == 200
    body = r.json()
    assert "jwt_required" in body
    assert "schema_slice_enabled" in body
    assert "ask_allowed_organization_ids" in body
    assert isinstance(body["ask_allowed_organization_ids"], list)
    assert "governance_scope_hint_active" in body
    assert "rbac_table_policy_active" in body
    assert "rbac_table_policy_error" in body
