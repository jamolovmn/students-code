import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from docx import Document as Docx
from fastapi.testclient import TestClient

from app.core.docx_builder import DocxBuilder
from app.models.code import CodeSolveResponse
from app.models.explanation import ExplanationResponse

SAMPLE_EXPLANATION = {
    "bloklar": [
        {"sarlavha": "Kiritish qismi", "izoh": "Foydalanuvchi n ta son kiritadi."},
        {"sarlavha": "Asosiy sikl", "izoh": "For sikli yordamida juft sonlar qo'shiladi."},
        {"sarlavha": "Natijani chiqarish", "izoh": "Yig'indi ekranga chiqariladi."},
    ],
    "ustoz_savollari": [
        {"savol": "Nima uchun for sikl ishlatildi?", "javob": "Chunki takrorlash soni oldindan ma'lum."},
        {"savol": "i += 2 nima qiladi?", "javob": "Har safar i ga 2 qo'shiladi, faqat juft sonlar olinadi."},
        {"savol": "Agar n=0 bo'lsa nima bo'ladi?", "javob": "Sikl umuman ishlamaydi, natija 0 bo'ladi."},
        {"savol": "sum o'zgaruvchi nima uchun kerak?", "javob": "Juft sonlar yig'indisini saqlash uchun."},
    ],
    "maslahatlar": [
        "Kodni qo'lda 1-3 qiymatlar bilan sinab ko'ring.",
        "Har bir o'zgaruvchi nima uchun ekanini tushuning.",
    ],
}

SAMPLE_SOLUTION = CodeSolveResponse(
    tushuntirish="Dastur 1 dan 100 gacha juft sonlar yig'indisini hisoblaydi.",
    yondashuv="1. Sikl. 2. Juft tekshir. 3. Qo'sh.",
    kod="int main(){int s=0;for(int i=2;i<=100;i+=2)s+=i;cout<<s;return 0;}",
    kutilgan_output="2550",
    ishlatilgan_konstruksiyalar=["for"],
)

SAMPLE_GEMINI_PAYLOAD = SAMPLE_SOLUTION.model_dump()


@pytest.fixture(autouse=True)
def fake_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-placeholder")


@pytest.fixture()
def client() -> TestClient:
    from app.main import app
    return TestClient(app)


# ── ExplanationGenerator ──────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_explanation_generator_returns_valid_response() -> None:
    from app.core.explanation_generator import ExplanationGenerator

    gen = ExplanationGenerator()
    with patch("app.core.explanation_generator.get_ai_client") as mock_get:
        mock_ai = MagicMock()
        mock_ai.generate = AsyncMock(return_value=json.dumps(SAMPLE_EXPLANATION))
        mock_get.return_value = mock_ai

        result = await gen.generate(
            question="1 dan 100 gacha juft sonlar yig'indisi",
            code=SAMPLE_SOLUTION.kod,
            language="cpp",
            output_language="uz",
        )

    assert isinstance(result, ExplanationResponse)
    assert len(result.bloklar) == 3
    assert result.bloklar[0].sarlavha == "Kiritish qismi"
    assert len(result.ustoz_savollari) == 4
    assert len(result.maslahatlar) == 2


@pytest.mark.asyncio
async def test_explanation_generator_empty_response_raises() -> None:
    from app.core.explanation_generator import ExplanationError, ExplanationGenerator

    gen = ExplanationGenerator()
    with patch("app.core.explanation_generator.get_ai_client") as mock_get:
        mock_ai = MagicMock()
        mock_ai.generate = AsyncMock(return_value="")
        mock_get.return_value = mock_ai

        with pytest.raises(ExplanationError, match="empty"):
            await gen.generate(
                question="test", code="int main(){}", language="cpp", output_language="uz"
            )


# ── DocxBuilder.build_explanation_docx ───────────────────────────────────────

def test_explanation_docx_is_valid(tmp_path: Path) -> None:
    builder = DocxBuilder()
    expl = ExplanationResponse.model_validate(SAMPLE_EXPLANATION)
    out = builder.build_explanation_docx(expl, output_language="uz", outputs_dir=tmp_path)
    assert out.exists()
    assert out.suffix == ".docx"
    Docx(str(out))  # must open without error


def test_explanation_docx_has_three_sections(tmp_path: Path) -> None:
    builder = DocxBuilder()
    expl = ExplanationResponse.model_validate(SAMPLE_EXPLANATION)
    out = builder.build_explanation_docx(expl, output_language="uz", outputs_dir=tmp_path)
    doc = Docx(str(out))
    texts = " ".join(p.text for p in doc.paragraphs)

    assert "Kodning qismlari" in texts
    assert "Ustoz so'rashi mumkin bo'lgan savollar" in texts
    assert "Foydali maslahatlar" in texts


def test_explanation_docx_has_no_title_page(tmp_path: Path) -> None:
    builder = DocxBuilder()
    expl = ExplanationResponse.model_validate(SAMPLE_EXPLANATION)
    out = builder.build_explanation_docx(expl, output_language="uz", outputs_dir=tmp_path)
    doc = Docx(str(out))
    # No template content (e.g. university name) should appear
    texts = " ".join(p.text for p in doc.paragraphs)
    assert "UNIVERSITET" not in texts
    assert "TATU" not in texts


def test_explanation_docx_ru_labels(tmp_path: Path) -> None:
    builder = DocxBuilder()
    expl = ExplanationResponse.model_validate(SAMPLE_EXPLANATION)
    out = builder.build_explanation_docx(expl, output_language="ru", outputs_dir=tmp_path)
    doc = Docx(str(out))
    texts = " ".join(p.text for p in doc.paragraphs)
    assert "Части кода" in texts
    assert "Возможные вопросы" in texts
    assert "Полезные советы" in texts


def test_explanation_docx_contains_block_content(tmp_path: Path) -> None:
    builder = DocxBuilder()
    expl = ExplanationResponse.model_validate(SAMPLE_EXPLANATION)
    out = builder.build_explanation_docx(expl, output_language="uz", outputs_dir=tmp_path)
    doc = Docx(str(out))
    texts = " ".join(p.text for p in doc.paragraphs)
    assert "Kiritish qismi" in texts
    assert "Asosiy sikl" in texts
    assert "for sikl" in texts.lower() or "for sikli" in texts.lower()


# ── generate-docx endpoint: explain=true/false ────────────────────────────────

def test_generate_docx_explain_false_returns_no_explanation(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.config import settings
    monkeypatch.setattr(settings, "OUTPUTS_DIR", str(tmp_path))

    with patch("app.core.code_solver.get_ai_client") as mock_get:
        mock_ai = MagicMock()
        mock_ai.generate = AsyncMock(return_value=json.dumps(SAMPLE_GEMINI_PAYLOAD))
        mock_get.return_value = mock_ai

        resp = client.post(
            "/api/v1/code/generate-docx",
            json={"language": "cpp", "question": "juft sonlar", "explain": False},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert "main" in body
    assert body["explanation"] is None


def test_generate_docx_explain_true_returns_both_files(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.config import settings
    monkeypatch.setattr(settings, "OUTPUTS_DIR", str(tmp_path))

    with patch("app.core.code_solver.get_ai_client") as mock_get, \
         patch("app.api.docx._explainer") as mock_expl:
        mock_ai = MagicMock()
        mock_ai.generate = AsyncMock(return_value=json.dumps(SAMPLE_GEMINI_PAYLOAD))
        mock_get.return_value = mock_ai

        mock_expl.generate = AsyncMock(
            return_value=ExplanationResponse.model_validate(SAMPLE_EXPLANATION)
        )

        resp = client.post(
            "/api/v1/code/generate-docx",
            json={"language": "cpp", "question": "juft sonlar", "explain": True},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert "main" in body
    assert body["explanation"] is not None
    assert "file_id" in body["explanation"]
    assert body["explanation"]["download_url"].endswith("/download")

    assert (tmp_path / f"{body['main']['file_id']}.docx").exists()
    assert (tmp_path / f"{body['explanation']['file_id']}.docx").exists()


def test_generate_docx_both_files_downloadable(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.config import settings
    monkeypatch.setattr(settings, "OUTPUTS_DIR", str(tmp_path))

    with patch("app.core.code_solver.get_ai_client") as mock_get, \
         patch("app.api.docx._explainer") as mock_expl:
        mock_ai = MagicMock()
        mock_ai.generate = AsyncMock(return_value=json.dumps(SAMPLE_GEMINI_PAYLOAD))
        mock_get.return_value = mock_ai
        mock_expl.generate = AsyncMock(
            return_value=ExplanationResponse.model_validate(SAMPLE_EXPLANATION)
        )

        resp = client.post(
            "/api/v1/code/generate-docx",
            json={"language": "cpp", "question": "test", "explain": True},
        )

    body = resp.json()
    for ref_key in ("main", "explanation"):
        dl = client.get(body[ref_key]["download_url"])
        assert dl.status_code == 200
        assert "wordprocessingml" in dl.headers["content-type"]
