"""Tests for the Natija (output) section: screenshot image vs text fallback."""
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from docx import Document as Docx

from app.core.docx_builder import DocxBuilder
from app.models.code import CodeSolveResponse

SOLUTION = CodeSolveResponse(
    tushuntirish="Dastur juft sonlar yig'indisini hisoblaydi.",
    yondashuv="Sikl ishlatiladi.",
    kod="print(sum(range(0, 101, 2)))",
    kutilgan_output="2550",
    ishlatilgan_konstruksiyalar=["range", "sum"],
)

VALID_GEMINI_PAYLOAD = SOLUTION.model_dump()


@pytest.fixture(autouse=True)
def fake_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-placeholder")


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch):
    from app.main import app
    from fastapi.testclient import TestClient
    return TestClient(app)


def _make_real_png(tmp_path: Path) -> Path:
    """Create a minimal valid 1×1 PNG for testing."""
    import struct
    import zlib
    def chunk(name: bytes, data: bytes) -> bytes:
        c = struct.pack(">I", len(data)) + name + data
        crc = zlib.crc32(name + data) & 0xFFFFFFFF
        return c + struct.pack(">I", crc)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b"\x00\xff\xff\xff"))
        + chunk(b"IEND", b"")
    )
    p = tmp_path / "test.png"
    p.write_bytes(png)
    return p


# ── DocxBuilder unit tests ────────────────────────────────────────────────────

def test_natija_uses_image_when_provided(tmp_path: Path) -> None:
    """When output_image is given, the Natija section must contain an inline image."""
    img = _make_real_png(tmp_path)
    builder = DocxBuilder()
    out = builder.build(
        SOLUTION,
        question="test",
        language="python",
        output_language="uz",
        include_title=False,
        title_data=None,
        logo_path=None,
        outputs_dir=tmp_path,
        accent_color="2DD4BF",
        output_image=img,
    )
    doc = Docx(str(out))
    # An inline image shows up as a drawing in the XML
    from docx.oxml.ns import qn
    body_xml = doc.element.body.xml
    assert "drawing" in body_xml or "pic:" in body_xml or "blip" in body_xml.lower(), \
        "Expected an embedded image in the docx"


def test_natija_falls_back_to_text_when_no_image(tmp_path: Path) -> None:
    builder = DocxBuilder()
    out = builder.build(
        SOLUTION,
        question="test",
        language="python",
        output_language="uz",
        include_title=False,
        title_data=None,
        logo_path=None,
        outputs_dir=tmp_path,
        accent_color="2DD4BF",
        output_image=None,
    )
    doc = Docx(str(out))
    texts = " ".join(p.text for p in doc.paragraphs)
    assert "2550" in texts   # kutilgan_output text is shown as fallback


def test_natija_falls_back_when_image_path_missing(tmp_path: Path) -> None:
    """output_image pointing to a non-existent file → text fallback, no crash."""
    ghost = tmp_path / "ghost.png"   # does NOT exist
    builder = DocxBuilder()
    out = builder.build(
        SOLUTION,
        question="test",
        language="python",
        output_language="uz",
        include_title=False,
        title_data=None,
        logo_path=None,
        outputs_dir=tmp_path,
        accent_color="2DD4BF",
        output_image=ghost,
    )
    doc = Docx(str(out))
    texts = " ".join(p.text for p in doc.paragraphs)
    assert "2550" in texts


# ── Endpoint integration tests (mocked runner + screenshot) ──────────────────

def test_generate_docx_with_screenshot(
    client, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Endpoint: run succeeds + screenshot succeeds → image embedded in docx."""
    from app.config import settings
    monkeypatch.setattr(settings, "OUTPUTS_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "RUN_CODE_ENABLED", True)

    fake_png = _make_real_png(tmp_path)

    from app.core.code_runner import RunResult
    mock_run_result = RunResult(stdout="2550\n", stderr="", success=True, timed_out=False)

    async def fake_screenshot(output_text, out_path):
        import shutil
        shutil.copy(fake_png, out_path)
        return out_path

    with patch("app.core.code_solver.get_ai_client") as mock_get, \
         patch("app.api.docx._runner") as mock_runner, \
         patch("app.api.docx.screenshot_output", side_effect=fake_screenshot):
        mock_ai = MagicMock()
        mock_ai.generate = AsyncMock(return_value=json.dumps(VALID_GEMINI_PAYLOAD))
        mock_get.return_value = mock_ai
        mock_runner.run = AsyncMock(return_value=mock_run_result)

        resp = client.post(
            "/api/v1/code/generate-docx",
            json={"language": "python", "question": "sum of evens"},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert (tmp_path / f"{body['main']['file_id']}.docx").exists()

    doc = Docx(str(tmp_path / f"{body['main']['file_id']}.docx"))
    body_xml = doc.element.body.xml
    assert "drawing" in body_xml or "blip" in body_xml.lower(), \
        "Expected screenshot image in docx"


def test_generate_docx_fallback_when_runner_fails(
    client, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Endpoint: runner raises → docx still generated with text fallback."""
    from app.config import settings
    monkeypatch.setattr(settings, "OUTPUTS_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "RUN_CODE_ENABLED", True)

    with patch("app.core.code_solver.get_ai_client") as mock_get, \
         patch("app.api.docx._runner") as mock_runner:
        mock_ai = MagicMock()
        mock_ai.generate = AsyncMock(return_value=json.dumps(VALID_GEMINI_PAYLOAD))
        mock_get.return_value = mock_ai
        mock_runner.run = AsyncMock(side_effect=RuntimeError("piston down"))

        resp = client.post(
            "/api/v1/code/generate-docx",
            json={"language": "python", "question": "sum of evens"},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert (tmp_path / f"{body['main']['file_id']}.docx").exists()

    doc = Docx(str(tmp_path / f"{body['main']['file_id']}.docx"))
    texts = " ".join(p.text for p in doc.paragraphs)
    assert "2550" in texts  # text fallback


def test_generate_docx_fallback_when_screenshot_fails(
    client, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Endpoint: runner OK but screenshot raises → text fallback, no 500."""
    from app.config import settings
    monkeypatch.setattr(settings, "OUTPUTS_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "RUN_CODE_ENABLED", True)

    from app.core.code_runner import RunResult
    mock_run_result = RunResult(stdout="2550\n", stderr="", success=True, timed_out=False)

    with patch("app.core.code_solver.get_ai_client") as mock_get, \
         patch("app.api.docx._runner") as mock_runner, \
         patch("app.api.docx.screenshot_output", side_effect=RuntimeError("chromium crash")):
        mock_ai = MagicMock()
        mock_ai.generate = AsyncMock(return_value=json.dumps(VALID_GEMINI_PAYLOAD))
        mock_get.return_value = mock_ai
        mock_runner.run = AsyncMock(return_value=mock_run_result)

        resp = client.post(
            "/api/v1/code/generate-docx",
            json={"language": "python", "question": "sum of evens"},
        )

    assert resp.status_code == 200
    doc = Docx(str(tmp_path / f"{resp.json()['main']['file_id']}.docx"))
    texts = " ".join(p.text for p in doc.paragraphs)
    assert "2550" in texts


def test_generate_docx_run_disabled(
    client, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When RUN_CODE_ENABLED=False, text fallback is used without calling runner."""
    from app.config import settings
    monkeypatch.setattr(settings, "OUTPUTS_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "RUN_CODE_ENABLED", False)

    with patch("app.core.code_solver.get_ai_client") as mock_get, \
         patch("app.api.docx._runner") as mock_runner:
        mock_ai = MagicMock()
        mock_ai.generate = AsyncMock(return_value=json.dumps(VALID_GEMINI_PAYLOAD))
        mock_get.return_value = mock_ai
        mock_runner.run = AsyncMock()  # should NOT be called

        resp = client.post(
            "/api/v1/code/generate-docx",
            json={"language": "python", "question": "sum of evens"},
        )

    assert resp.status_code == 200
    mock_runner.run.assert_not_called()
