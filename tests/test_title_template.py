import base64
import json
import struct
import zipfile
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from docx import Document as Docx
from fastapi.testclient import TestClient

from app.core.title_template import TitleData, TitleTemplateFiller

_TEMPLATE_PATH = Path("app/templates/titul.docx")

SAMPLE_DATA = TitleData(
    universitet="Toshkent Axborot Texnologiyalari Universiteti",
    fakultet="Dasturiy injiniring",
    guruh="SE-22",
    ism_familiya="Jasur Toshmatov",
    oqituvchi="Karimov Alisher",
)


@pytest.fixture(autouse=True)
def fake_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-placeholder")


@pytest.fixture()
def client() -> TestClient:
    from app.main import app
    return TestClient(app)


@pytest.fixture()
def filler() -> TitleTemplateFiller:
    return TitleTemplateFiller()


# ── TitleTemplateFiller unit tests ────────────────────────────────────────────

@pytest.mark.skipif(not _TEMPLATE_PATH.exists(), reason="template not present")
def test_fill_removes_all_bracket_placeholders(filler: TitleTemplateFiller, tmp_path: Path) -> None:
    out = tmp_path / "filled.docx"
    filler.fill(_TEMPLATE_PATH, SAMPLE_DATA, logo_path=None, out_path=out)

    with zipfile.ZipFile(out) as z:
        xml = z.read("word/document.xml").decode("utf-8")

    # No bracket placeholder should remain
    assert "[UNIVERSITET NOMI]" not in xml
    assert "[FAKULTET NOMI]" not in xml
    assert "[GURUH]" not in xml
    assert "[FAN NOMI]" not in xml
    assert "[ISH TURI]" not in xml
    assert "[ISM FAMILIYA]" not in xml
    assert "QITUVCHI ISM FAMILIYASI]" not in xml  # catches both apostrophe variants


@pytest.mark.skipif(not _TEMPLATE_PATH.exists(), reason="template not present")
def test_fill_injects_correct_values(filler: TitleTemplateFiller, tmp_path: Path) -> None:
    out = tmp_path / "filled.docx"
    filler.fill(_TEMPLATE_PATH, SAMPLE_DATA, logo_path=None, out_path=out)

    with zipfile.ZipFile(out) as z:
        xml = z.read("word/document.xml").decode("utf-8")

    assert "Toshkent Axborot Texnologiyalari Universiteti" in xml
    assert "Dasturiy injiniring" in xml
    assert "SE-22" in xml
    assert "Dasturlash" in xml
    assert "Mustaqil ish" in xml  # ish_turi is hardcoded
    assert "Jasur Toshmatov" in xml
    assert "Karimov Alisher" in xml


@pytest.mark.skipif(not _TEMPLATE_PATH.exists(), reason="template not present")
def test_fill_produces_valid_docx(filler: TitleTemplateFiller, tmp_path: Path) -> None:
    out = tmp_path / "filled.docx"
    filler.fill(_TEMPLATE_PATH, SAMPLE_DATA, logo_path=None, out_path=out)
    # Must open without exceptions
    doc = Docx(str(out))
    assert doc is not None


@pytest.mark.skipif(not _TEMPLATE_PATH.exists(), reason="template not present")
def test_fill_replaces_logo(filler: TitleTemplateFiller, tmp_path: Path) -> None:
    # Create a minimal 1x1 white PNG
    def _make_png(width: int = 1, height: int = 1) -> bytes:
        import zlib
        raw_row = b"\x00" + b"\xff\xff\xff" * width
        compressed = zlib.compress(raw_row * height)
        def chunk(name: bytes, data: bytes) -> bytes:
            import struct as s
            c = s.pack(">I", len(data)) + name + data
            crc = zlib.crc32(name + data) & 0xFFFFFFFF
            return c + s.pack(">I", crc)
        return (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", compressed)
            + chunk(b"IEND", b"")
        )

    logo_png = tmp_path / "logo.png"
    logo_png.write_bytes(_make_png())
    original_logo_size = (tmp_path / "original.png")

    with zipfile.ZipFile(_TEMPLATE_PATH) as z:
        original_logo_size.write_bytes(z.read("word/media/image1.png"))

    out = tmp_path / "filled_with_logo.docx"
    filler.fill(_TEMPLATE_PATH, SAMPLE_DATA, logo_path=logo_png, out_path=out)

    with zipfile.ZipFile(out) as z:
        new_logo = z.read("word/media/image1.png")

    assert new_logo == logo_png.read_bytes()
    assert new_logo != original_logo_size.read_bytes()


# ── Integration: endpoint tests ───────────────────────────────────────────────

VALID_SOLUTION = {
    "tushuntirish": "Sikl yordamida juft sonlar yig'indisi hisoblanadi.",
    "yondashuv": "1. Sikl. 2. Juft tekshir. 3. Qo'sh.",
    "kod": "#include <iostream>\nusing namespace std;\nint main(){int s=0;for(int i=2;i<=100;i+=2)s+=i;cout<<s;return 0;}",
    "kutilgan_output": "2550",
    "ishlatilgan_konstruksiyalar": ["for", "if"],
}


def test_generate_docx_no_title(client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.config import settings
    monkeypatch.setattr(settings, "OUTPUTS_DIR", str(tmp_path))

    with patch("app.core.code_solver.get_ai_client") as mock_get:
        mock_ai = AsyncMock()
        mock_ai.generate = AsyncMock(return_value=json.dumps(VALID_SOLUTION))
        mock_get.return_value = mock_ai

        resp = client.post(
            "/api/v1/code/generate-docx",
            json={"language": "cpp", "question": "1 dan 100 gacha juft sonlar"},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert "main" in body
    out = tmp_path / f"{body['main']['file_id']}.docx"
    assert out.exists()
    doc = Docx(str(out))
    texts = " ".join(p.text for p in doc.paragraphs)
    assert "Savol" in texts
    assert "Kod" in texts


@pytest.mark.skipif(not _TEMPLATE_PATH.exists(), reason="template not present")
def test_generate_docx_with_title(client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.config import settings
    monkeypatch.setattr(settings, "OUTPUTS_DIR", str(tmp_path))

    with patch("app.core.code_solver.get_ai_client") as mock_get:
        mock_ai = AsyncMock()
        mock_ai.generate = AsyncMock(return_value=json.dumps(VALID_SOLUTION))
        mock_get.return_value = mock_ai

        resp = client.post(
            "/api/v1/code/generate-docx",
            json={
                "language": "cpp",
                "question": "Sikllar",
                "include_title": True,
                "title_data": {
                    "universitet": "TATU",
                    "fakultet": "Dasturiy injiniring",
                    "guruh": "SE-22",
                    "ism_familiya": "Jasur Toshmatov",
                    "oqituvchi": "Karimov A.",
                },
            },
        )

    assert resp.status_code == 200
    file_id = resp.json()["main"]["file_id"]
    out = tmp_path / f"{file_id}.docx"
    assert out.exists()

    with zipfile.ZipFile(out) as z:
        xml = z.read("word/document.xml").decode("utf-8")

    assert "[UNIVERSITET NOMI]" not in xml
    assert "TATU" in xml
    assert "SE-22" in xml
    assert "Mustaqil ish" in xml


def test_download_endpoint_works(client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.config import settings
    monkeypatch.setattr(settings, "OUTPUTS_DIR", str(tmp_path))

    with patch("app.core.code_solver.get_ai_client") as mock_get:
        mock_ai = AsyncMock()
        mock_ai.generate = AsyncMock(return_value=json.dumps(VALID_SOLUTION))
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


def test_download_invalid_uuid_returns_400(client: TestClient) -> None:
    assert client.get("/api/v1/code/not-a-uuid/download").status_code == 400


def test_download_missing_file_returns_404(client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.config import settings
    monkeypatch.setattr(settings, "OUTPUTS_DIR", str(tmp_path))
    import uuid
    assert client.get(f"/api/v1/code/{uuid.uuid4().hex}/download").status_code == 404
