import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from docx import Document as Docx
from fastapi.testclient import TestClient

from app.core.docx_builder import DocxBuilder
from app.models.code import CodeSolveResponse

VALID_SOLUTION = CodeSolveResponse(
    tushuntirish="Dastur 1 dan 100 gacha juft sonlar yig'indisini hisoblaydi.",
    yondashuv="1. Sikl yarating.\n2. Juft sonlarni tekshiring.\n3. Yig'indini chiqaring.",
    kod="#include <iostream>\nusing namespace std;\nint main() {\n    int yigindi = 0;\n    for (int k = 2; k <= 100; k += 2) {\n        yigindi += k;\n    }\n    cout << yigindi << endl;\n    return 0;\n}",
    kutilgan_output="2550",
    ishlatilgan_konstruksiyalar=["for sikli", "shart"],
)

VALID_GEMINI_PAYLOAD = VALID_SOLUTION.model_dump()


@pytest.fixture(autouse=True)
def fake_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-placeholder")


@pytest.fixture()
def client(fake_env: None) -> TestClient:
    from app.main import app
    return TestClient(app)


# ── DocxBuilder unit tests ────────────────────────────────────────────────────

def test_builder_creates_valid_docx(tmp_path: Path) -> None:
    builder = DocxBuilder()
    out = builder.build(
        VALID_SOLUTION,
        question="1 dan 100 gacha juft sonlar yig'indisi",
        language="cpp",
        output_language="uz",
        include_title=False,
        title_data=None,
        logo_path=None,
        outputs_dir=tmp_path,
    )
    assert out.exists()
    assert out.suffix == ".docx"
    doc = Docx(str(out))
    texts = " ".join(p.text for p in doc.paragraphs)
    assert "Savol" in texts
    assert "Kod" in texts
    assert "Natija" in texts
    assert "Javob" not in texts


def test_builder_ru_labels(tmp_path: Path) -> None:
    builder = DocxBuilder()
    out = builder.build(
        VALID_SOLUTION,
        question="Найдите сумму чётных чисел от 1 до 100",
        language="cpp",
        output_language="ru",
        include_title=False,
        title_data=None,
        logo_path=None,
        outputs_dir=tmp_path,
    )
    doc = Docx(str(out))
    texts = " ".join(p.text for p in doc.paragraphs)
    assert "Вопрос" in texts
    assert "Код" in texts
    assert "Результат" in texts
    assert "Ответ" not in texts


def test_include_title_false_no_title_page(tmp_path: Path) -> None:
    builder = DocxBuilder()
    out = builder.build(
        VALID_SOLUTION,
        question="Test",
        language="cpp",
        output_language="uz",
        include_title=False,
        title_data=None,
        logo_path=None,
        outputs_dir=tmp_path,
    )
    doc = Docx(str(out))
    headings = [p.text for p in doc.paragraphs if p.style.name.startswith("Heading")]
    assert headings[0] == "Savol"


# ── template_filler unit test ─────────────────────────────────────────────────

def test_placeholder_replacement_handles_split_runs(tmp_path: Path) -> None:
    from app.core.template_filler import replace_placeholders

    doc = Docx()
    p = doc.add_paragraph()
    p.add_run("{ism")
    p.add_run("} ")
    p.add_run("{familya}")
    doc.save(str(tmp_path / "split.docx"))

    doc2 = Docx(str(tmp_path / "split.docx"))
    replace_placeholders(doc2, {"{ism}": "Jasur", "{familya}": "Toshmatov"})
    assert doc2.paragraphs[0].text == "Jasur Toshmatov"


# ── Endpoint tests ────────────────────────────────────────────────────────────

def test_generate_docx_returns_file_id(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.config import settings
    monkeypatch.setattr(settings, "OUTPUTS_DIR", str(tmp_path))

    with patch("app.core.code_solver.get_ai_client") as mock_get:
        mock_ai = AsyncMock()
        mock_ai.generate = AsyncMock(return_value=json.dumps(VALID_GEMINI_PAYLOAD))
        mock_get.return_value = mock_ai

        response = client.post(
            "/api/v1/code/generate-docx",
            json={"language": "cpp", "question": "1 dan 100 gacha juft sonlar"},
        )

    assert response.status_code == 200
    body = response.json()
    assert "main" in body
    assert body["main"]["download_url"].endswith("/download")
    assert (tmp_path / f"{body['main']['file_id']}.docx").exists()


def test_download_endpoint_returns_docx(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.config import settings
    monkeypatch.setattr(settings, "OUTPUTS_DIR", str(tmp_path))

    with patch("app.core.code_solver.get_ai_client") as mock_get:
        mock_ai = AsyncMock()
        mock_ai.generate = AsyncMock(return_value=json.dumps(VALID_GEMINI_PAYLOAD))
        mock_get.return_value = mock_ai

        gen = client.post(
            "/api/v1/code/generate-docx",
            json={"language": "python", "question": "Hello world"},
        )
    assert gen.status_code == 200
    file_id = gen.json()["main"]["file_id"]

    dl = client.get(f"/api/v1/code/{file_id}/download")
    assert dl.status_code == 200
    assert "wordprocessingml" in dl.headers["content-type"]


def test_download_invalid_id_returns_400(client: TestClient) -> None:
    response = client.get("/api/v1/code/not-a-valid-uuid/download")
    assert response.status_code == 400


def test_download_missing_file_returns_404(client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.config import settings
    monkeypatch.setattr(settings, "OUTPUTS_DIR", str(tmp_path))
    import uuid
    fake_id = uuid.uuid4().hex
    response = client.get(f"/api/v1/code/{fake_id}/download")
    assert response.status_code == 404


def test_generate_docx_missing_question_returns_422(client: TestClient) -> None:
    response = client.post("/api/v1/code/generate-docx", json={"language": "cpp"})
    assert response.status_code == 422
