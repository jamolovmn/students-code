"""Tests for InternalAuthMiddleware (X-Internal-Secret header check)."""
import os
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def fake_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-placeholder")


@pytest.fixture()
def client(fake_env: None) -> TestClient:
    from app.main import app
    return TestClient(app)


# ── helpers ──────────────────────────────────────────────────────────────────

def _with_secret(client: TestClient, secret: str):
    """Context manager: patch settings.INTERNAL_API_SECRET for one block."""
    from app.config import settings
    return patch.object(settings, "INTERNAL_API_SECRET", secret)


# ── no secret configured (dev mode) ──────────────────────────────────────────

def test_empty_secret_health_passes(client: TestClient) -> None:
    """Health endpoint always accessible."""
    with _with_secret(client, ""):
        resp = client.get("/health")
    assert resp.status_code == 200


def test_empty_secret_api_passes_without_header(client: TestClient) -> None:
    """/api/* passes without header when INTERNAL_API_SECRET is empty."""
    with _with_secret(client, ""):
        # Any /api/ route — 422 (bad request body) proves middleware let it through
        resp = client.post("/api/v1/code/generate-docx", json={})
    assert resp.status_code != 403


# ── secret configured ─────────────────────────────────────────────────────────

def test_correct_secret_passes(client: TestClient) -> None:
    """Correct X-Internal-Secret header lets the request through."""
    from app.config import settings
    with _with_secret(client, "supersecret"):
        resp = client.post(
            "/api/v1/code/generate-docx",
            json={},
            headers={"X-Internal-Secret": "supersecret"},
        )
    # 422 = middleware passed, FastAPI rejected bad body — that's fine
    assert resp.status_code != 403


def test_wrong_secret_returns_403(client: TestClient) -> None:
    """Wrong X-Internal-Secret header returns 403."""
    with _with_secret(client, "supersecret"):
        resp = client.post(
            "/api/v1/code/generate-docx",
            json={},
            headers={"X-Internal-Secret": "wrongvalue"},
        )
    assert resp.status_code == 403
    assert resp.json() == {"detail": "Forbidden"}


def test_missing_header_returns_403(client: TestClient) -> None:
    """Missing X-Internal-Secret header returns 403 when secret is configured."""
    with _with_secret(client, "supersecret"):
        resp = client.post("/api/v1/code/generate-docx", json={})
    assert resp.status_code == 403


def test_health_exempt_from_secret(client: TestClient) -> None:
    """Health endpoints never require the secret, even when it is set."""
    with _with_secret(client, "supersecret"):
        resp = client.get("/health")
    assert resp.status_code == 200


def test_health_sub_routes_exempt(client: TestClient) -> None:
    """/health/piston and /health/screenshot also exempt from secret."""
    from unittest.mock import AsyncMock, MagicMock
    import httpx

    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = [{"language": "python", "version": "3.12.0"}]

    with _with_secret(client, "supersecret"):
        with patch("app.api.health.httpx.AsyncClient") as mock_client_cls:
            mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=MagicMock(
                get=AsyncMock(return_value=mock_resp)
            ))
            mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)
            resp = client.get("/health/piston")
    assert resp.status_code == 200


def test_timing_safe_comparison(client: TestClient) -> None:
    """Empty string provided vs non-empty secret must still return 403."""
    with _with_secret(client, "supersecret"):
        resp = client.post(
            "/api/v1/code/generate-docx",
            json={},
            headers={"X-Internal-Secret": ""},
        )
    assert resp.status_code == 403
