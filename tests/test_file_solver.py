import json
import zipfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from docx import Document as Docx
from fastapi.testclient import TestClient

from app.core.file_extractor import ExtractionError, FileExtractor, ScannedPdfError
from app.models.code import CodeSolveResponse

FIXTURES = Path(__file__).parent / "fixtures"

VALID_SOLUTION = {
    "tushuntirish": "Dastur n ta sonning o'rta arifmetigini hisoblaydi.",
    "yondashuv": "1. Sonlar kiritiladi.\n2. Yig'indi hisoblanadi.\n3. O'rta arifmetik topiladi.",
    "kod": "#include <iostream>\nusing namespace std;\nint main(){\n    int n,s=0;\n    cin>>n;\n    int a[100];\n    for(int i=0;i<n;i++){cin>>a[i];s+=a[i];}\n    cout<<(double)s/n;\n    return 0;\n}",
    "kutilgan_output": "3.5",
    "ishlatilgan_konstruksiyalar": ["for sikli", "massiv", "kiritish/chiqarish"],
    "variant_found": True,
}


@pytest.fixture(autouse=True)
def fake_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-placeholder")


@pytest.fixture()
def client() -> TestClient:
    from app.main import app
    return TestClient(app)


@pytest.fixture()
def extractor() -> FileExtractor:
    return FileExtractor()


# ── FileExtractor: .txt ───────────────────────────────────────────────────────

def test_extract_txt_returns_content(extractor: FileExtractor) -> None:
    text = extractor.extract(FIXTURES / "sample_variants.txt")
    assert "2-variant" in text
    assert "o'rta arifmetik" in text.lower() or "o'rta arifmeti" in text.lower()


def test_extract_txt_truncates_large_file(extractor: FileExtractor, tmp_path: Path) -> None:
    big = tmp_path / "big.txt"
    big.write_text("x" * 25_000, encoding="utf-8")
    result = extractor.extract(big)
    assert len(result) < 25_000
    assert "truncated" in result


def test_extract_unsupported_type_raises(extractor: FileExtractor, tmp_path: Path) -> None:
    f = tmp_path / "file.csv"
    f.write_text("a,b,c")
    with pytest.raises(ExtractionError, match="Unsupported"):
        extractor.extract(f)


# ── FileExtractor: .docx ─────────────────────────────────────────────────────

def test_extract_docx_returns_paragraph_text(extractor: FileExtractor, tmp_path: Path) -> None:
    doc = Docx()
    doc.add_paragraph("1-variant")
    doc.add_paragraph("Masala: sonlar yig'indisi.")
    doc.add_paragraph("2-variant")
    doc.add_paragraph("Masala: ko'paytma.")
    path = tmp_path / "variants.docx"
    doc.save(str(path))

    text = extractor.extract(path)
    assert "1-variant" in text
    assert "2-variant" in text
    assert "yig'indisi" in text


def test_extract_docx_includes_textbox_content(extractor: FileExtractor, tmp_path: Path) -> None:
    # Use the real titul.docx template which has textboxes — verify extraction doesn't crash
    # and returns non-empty text from its textboxes.
    template = Path("app/templates/titul.docx")
    if not template.exists():
        pytest.skip("template not present")
    text = extractor.extract(template)
    # Template has bracket placeholders in textboxes
    assert "[UNIVERSITET NOMI]" in text or "UNIVERSITET" in text


# ── FileExtractor: .pdf ───────────────────────────────────────────────────────

def test_extract_pdf_scanned_raises(extractor: FileExtractor, tmp_path: Path) -> None:
    fake_pdf = tmp_path / "scan.pdf"
    fake_pdf.write_bytes(b"%PDF-1.4 fake")

    with patch.object(extractor, "_pdftotext", return_value=""), \
         patch.object(extractor, "_pypdf", return_value="   "):
        with pytest.raises(ScannedPdfError, match="Scanned PDF"):
            extractor.extract(fake_pdf)


def test_extract_pdf_with_text_layer(extractor: FileExtractor, tmp_path: Path) -> None:
    fake_pdf = tmp_path / "text.pdf"
    fake_pdf.write_bytes(b"%PDF-1.4 fake")
    sample_text = "1-variant\nMasala: sonlar.\n2-variant\nMasala: ko'paytma." * 3

    with patch.object(extractor, "_pdftotext", return_value=sample_text):
        text = extractor.extract(fake_pdf)
    assert "1-variant" in text
    assert "2-variant" in text


def test_extract_pdf_falls_back_to_pypdf(extractor: FileExtractor, tmp_path: Path) -> None:
    fake_pdf = tmp_path / "text.pdf"
    fake_pdf.write_bytes(b"%PDF-1.4 fake")
    pypdf_text = "3-variant\nMasala: ikkita sonning yig'indisi." * 5

    with patch.object(extractor, "_pdftotext", return_value=""), \
         patch.object(extractor, "_pypdf", return_value=pypdf_text):
        text = extractor.extract(fake_pdf)
    assert "3-variant" in text


# ── FileSolver ────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_file_solver_returns_valid_response() -> None:
    from app.core.file_solver import FileSolver

    solver = FileSolver()
    with patch("app.core.file_solver.get_ai_client") as mock_get:
        mock_ai = MagicMock()
        mock_ai.generate = AsyncMock(return_value=json.dumps(VALID_SOLUTION))
        mock_get.return_value = mock_ai

        result = await solver.solve(
            file_text="2-variant\nMasala: o'rta arifmetik.",
            variant="2-variant",
            language="cpp",
            output_language="uz",
        )

    assert isinstance(result, CodeSolveResponse)
    assert result.kod
    assert result.tushuntirish


@pytest.mark.asyncio
async def test_file_solver_variant_not_found_raises() -> None:
    from app.core.file_solver import FileSolver, FileSolverError

    not_found_payload = {**VALID_SOLUTION, "variant_found": False}

    solver = FileSolver()
    with patch("app.core.file_solver.get_ai_client") as mock_get:
        mock_ai = MagicMock()
        mock_ai.generate = AsyncMock(return_value=json.dumps(not_found_payload))
        mock_get.return_value = mock_ai

        with pytest.raises(FileSolverError, match="not found"):
            await solver.solve(
                file_text="1-variant only",
                variant="99-variant",
                language="cpp",
                output_language="uz",
            )


@pytest.mark.asyncio
async def test_file_solver_empty_response_raises() -> None:
    from app.core.file_solver import FileSolver, FileSolverError

    solver = FileSolver()
    with patch("app.core.file_solver.get_ai_client") as mock_get:
        mock_ai = MagicMock()
        mock_ai.generate = AsyncMock(return_value="")
        mock_get.return_value = mock_ai

        with pytest.raises(FileSolverError, match="empty"):
            await solver.solve(
                file_text="some text",
                variant="1",
                language="cpp",
                output_language="uz",
            )


# ── Endpoint: POST /api/v1/code/solve-from-file ───────────────────────────────

def test_solve_from_file_txt_returns_json(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with patch("app.api.code._file_solver") as mock_solver:
        mock_solver.solve = AsyncMock(return_value=CodeSolveResponse(**{k: v for k, v in VALID_SOLUTION.items() if k != "variant_found"}))

        with open(FIXTURES / "sample_variants.txt", "rb") as f:
            resp = client.post(
                "/api/v1/code/solve-from-file",
                data={"variant": "2-variant", "language": "cpp", "output_language": "uz"},
                files={"file": ("variants.txt", f, "text/plain")},
            )

    assert resp.status_code == 200
    body = resp.json()
    assert "kod" in body
    assert "tushuntirish" in body


def test_solve_from_file_unsupported_type_returns_415(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/code/solve-from-file",
        data={"variant": "1"},
        files={"file": ("data.csv", b"a,b,c", "text/csv")},
    )
    assert resp.status_code == 415


def test_solve_from_file_scanned_pdf_returns_422(client: TestClient) -> None:
    with patch("app.api.code._extractor") as mock_ex:
        mock_ex.extract.side_effect = ScannedPdfError("Scanned PDF detected")
        resp = client.post(
            "/api/v1/code/solve-from-file",
            data={"variant": "1"},
            files={"file": ("scan.pdf", b"%PDF fake", "application/pdf")},
        )
    assert resp.status_code == 422
    assert "Scanned PDF" in resp.json()["detail"]


def test_solve_from_file_variant_not_found_returns_404(client: TestClient) -> None:
    from app.core.file_solver import FileSolverError

    with patch("app.api.code._extractor") as mock_ex, \
         patch("app.api.code._file_solver") as mock_fs:
        mock_ex.extract.return_value = "some file text"
        mock_fs.solve = AsyncMock(
            side_effect=FileSolverError("Variant '99-variant' was not found")
        )
        resp = client.post(
            "/api/v1/code/solve-from-file",
            data={"variant": "99-variant"},
            files={"file": ("hw.txt", b"1-variant only", "text/plain")},
        )
    assert resp.status_code == 404


def test_solve_from_file_generate_docx(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.config import settings
    monkeypatch.setattr(settings, "OUTPUTS_DIR", str(tmp_path))

    with patch("app.api.code._file_solver") as mock_fs, \
         patch("app.api.code._extractor") as mock_ex:
        mock_ex.extract.return_value = "2-variant\nMasala: test."
        mock_fs.solve = AsyncMock(
            return_value=CodeSolveResponse(**{k: v for k, v in VALID_SOLUTION.items() if k != "variant_found"})
        )

        resp = client.post(
            "/api/v1/code/solve-from-file",
            data={
                "variant": "2-variant",
                "language": "cpp",
                "generate_docx": "true",
            },
            files={"file": ("hw.txt", b"2-variant\nMasala: test.", "text/plain")},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert "main" in body
    assert "download_url" in body["main"]
    assert (tmp_path / f"{body['main']['file_id']}.docx").exists()
