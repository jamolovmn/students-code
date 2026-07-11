import os
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def fake_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure settings can be loaded without a real API key."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-placeholder")


@pytest.fixture()
def client(fake_env: None) -> TestClient:
    # Import inside fixture so monkeypatch takes effect before settings are loaded.
    from app.main import app

    return TestClient(app)


def test_health_returns_ok(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_ai_ok(client: TestClient) -> None:
    mock_genai = MagicMock()
    with patch("app.api.health.genai", mock_genai):
        response = client.get("/health/ai")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert "model" in body


def test_health_ai_error(client: TestClient) -> None:
    mock_genai = MagicMock()
    mock_genai.Client.side_effect = RuntimeError("bad key")
    with patch("app.api.health.genai", mock_genai):
        response = client.get("/health/ai")
    assert response.status_code == 503
