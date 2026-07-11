import json
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient


VALID_GEMINI_PAYLOAD = {
    "tushuntirish": "Dastur ikkita sonni qo'shadi.",
    "yondashuv": "1. Ikki son kiritiladi.\n2. Ular qo'shiladi.\n3. Natija chiqariladi.",
    "kod": '#include <iostream>\nusing namespace std;\nint main() {\n    int a, b;\n    cin >> a >> b;\n    cout << a + b << endl;\n}',
    "kutilgan_output": "7",
    "ishlatilgan_konstruksiyalar": ["kiritish/chiqarish", "o'zgaruvchi"],
}


@pytest.fixture(autouse=True)
def fake_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-placeholder")


@pytest.fixture()
def client(fake_env: None) -> TestClient:
    from app.main import app

    return TestClient(app)


# ── Validation ──────────────────────────────────────────────────────────────

def test_missing_question_returns_422(client: TestClient) -> None:
    response = client.post("/api/v1/code/solve", json={"language": "cpp"})
    assert response.status_code == 422


def test_missing_language_returns_422(client: TestClient) -> None:
    response = client.post("/api/v1/code/solve", json={"question": "Ikkita son yig'indisi"})
    assert response.status_code == 422


# ── Happy path ───────────────────────────────────────────────────────────────

def test_solve_returns_correct_shape(client: TestClient) -> None:
    mock_raw = json.dumps(VALID_GEMINI_PAYLOAD)

    with patch("app.core.code_solver.get_ai_client") as mock_get:
        mock_client = AsyncMock()
        mock_client.generate = AsyncMock(return_value=mock_raw)
        mock_get.return_value = mock_client

        response = client.post(
            "/api/v1/code/solve",
            json={"language": "cpp", "question": "Ikkita son yig'indisini toping"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["tushuntirish"] == VALID_GEMINI_PAYLOAD["tushuntirish"]
    assert body["kod"] == VALID_GEMINI_PAYLOAD["kod"]
    assert isinstance(body["ishlatilgan_konstruksiyalar"], list)


def test_no_level_uses_auto_detect(client: TestClient) -> None:
    """Normal case: level absent, AI infers from question."""
    mock_raw = json.dumps(VALID_GEMINI_PAYLOAD)

    with patch("app.core.code_solver.get_ai_client") as mock_get:
        mock_client = AsyncMock()
        mock_client.generate = AsyncMock(return_value=mock_raw)
        mock_get.return_value = mock_client

        response = client.post(
            "/api/v1/code/solve",
            json={"language": "cpp", "question": "Ikkita son yig'indisini toping"},
        )

    assert response.status_code == 200
    # confirm the prompt contained the auto-detect marker, not a hardcoded level
    call_args = mock_client.generate.call_args
    prompt: str = call_args[0][0]
    assert "infer from the question" in prompt
    assert "MUST follow strictly" not in prompt


def test_explicit_level_is_passed_through(client: TestClient) -> None:
    """Optional level override: when provided, it must appear in the prompt."""
    mock_raw = json.dumps(VALID_GEMINI_PAYLOAD)

    with patch("app.core.code_solver.get_ai_client") as mock_get:
        mock_client = AsyncMock()
        mock_client.generate = AsyncMock(return_value=mock_raw)
        mock_get.return_value = mock_client

        response = client.post(
            "/api/v1/code/solve",
            json={
                "language": "python",
                "question": "Sikldan foydalanib 1 dan 10 gacha chiqar",
                "level": "1-kurs, faqat sikl",
                "output_language": "ru",
                "student_name": "Jasur",
            },
        )

    assert response.status_code == 200
    call_args = mock_client.generate.call_args
    prompt: str = call_args[0][0]
    assert "1-kurs, faqat sikl" in prompt
    assert "MUST follow strictly" in prompt


# ── Error handling ───────────────────────────────────────────────────────────

def test_empty_gemini_response_returns_502(client: TestClient) -> None:
    with patch("app.core.code_solver.get_ai_client") as mock_get:
        mock_client = AsyncMock()
        mock_client.generate = AsyncMock(return_value="")
        mock_get.return_value = mock_client

        response = client.post(
            "/api/v1/code/solve",
            json={"language": "cpp", "question": "Test"},
        )

    assert response.status_code == 502


def test_invalid_json_gemini_response_returns_502(client: TestClient) -> None:
    with patch("app.core.code_solver.get_ai_client") as mock_get:
        mock_client = AsyncMock()
        mock_client.generate = AsyncMock(return_value="not json at all {{{")
        mock_get.return_value = mock_client

        response = client.post(
            "/api/v1/code/solve",
            json={"language": "cpp", "question": "Test"},
        )

    assert response.status_code == 502


def test_wrong_shape_gemini_response_returns_502(client: TestClient) -> None:
    with patch("app.core.code_solver.get_ai_client") as mock_get:
        mock_client = AsyncMock()
        mock_client.generate = AsyncMock(return_value=json.dumps({"wrong": "field"}))
        mock_get.return_value = mock_client

        response = client.post(
            "/api/v1/code/solve",
            json={"language": "cpp", "question": "Test"},
        )

    assert response.status_code == 502
