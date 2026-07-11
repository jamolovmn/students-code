"""FAZA 5 design tests: no Javob, syntax highlighting, accent color, bold headings."""
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from docx import Document as Docx
from docx.shared import RGBColor

from app.core.docx_builder import THEME_COLORS, DocxBuilder
from app.models.code import CodeSolveResponse
from app.models.explanation import ExplanationResponse


SOLUTION = CodeSolveResponse(
    tushuntirish="Dastur juft sonlar yig'indisini hisoblaydi.",
    yondashuv="Sikl ishlatiladi.",
    kod="#include <iostream>\nusing namespace std;\nint main() {\n    int s = 0;\n    for (int i = 2; i <= 10; i += 2) s += i;\n    cout << s;\n    return 0;\n}",
    kutilgan_output="30",
    ishlatilgan_konstruksiyalar=["for"],
)

EXPLANATION = ExplanationResponse.model_validate({
    "bloklar": [
        {"sarlavha": "Kiritish", "izoh": "Foydalanuvchi son kiritadi."},
        {"sarlavha": "Sikl", "izoh": "For sikli sonlarni yig'adi."},
    ],
    "ustoz_savollari": [
        {"savol": "Nima uchun for?", "javob": "Chunki soni oldindan ma'lum."},
    ],
    "maslahatlar": ["Kodni sinab ko'ring."],
})

_FIXED_ACCENT = "3B82F6"


@pytest.fixture(autouse=True)
def fake_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-placeholder")


# ── FIX 1: No Javob section ───────────────────────────────────────────────────

def test_main_doc_has_no_javob(tmp_path: Path) -> None:
    builder = DocxBuilder()
    out = builder.build(
        SOLUTION, question="test", language="cpp", output_language="uz",
        include_title=False, title_data=None, logo_path=None,
        outputs_dir=tmp_path, accent_color=_FIXED_ACCENT,
    )
    texts = " ".join(p.text for p in Docx(str(out)).paragraphs)
    assert "Javob" not in texts
    assert SOLUTION.tushuntirish not in texts
    assert SOLUTION.yondashuv not in texts


def test_main_doc_ru_has_no_otvet(tmp_path: Path) -> None:
    builder = DocxBuilder()
    out = builder.build(
        SOLUTION, question="test", language="cpp", output_language="ru",
        include_title=False, title_data=None, logo_path=None,
        outputs_dir=tmp_path, accent_color=_FIXED_ACCENT,
    )
    texts = " ".join(p.text for p in Docx(str(out)).paragraphs)
    assert "Ответ" not in texts


# ── FIX 2: Syntax highlighting ────────────────────────────────────────────────

def test_highlight_code_block_produces_multiple_runs() -> None:
    from app.core.code_highlighter import highlight_code_block

    doc = Docx()
    highlight_code_block(doc, "int main() { return 0; }", "cpp")
    non_empty = [p for p in doc.paragraphs if p.runs]
    assert len(non_empty) > 0, "expected at least one paragraph with runs"
    total_runs = sum(len(p.runs) for p in non_empty)
    assert total_runs > 1, "expected multiple runs from syntax highlighting"


def test_highlight_code_block_runs_have_colors() -> None:
    from app.core.code_highlighter import highlight_code_block

    doc = Docx()
    highlight_code_block(doc, "int x = 42;", "cpp")
    all_runs = [r for p in doc.paragraphs for r in p.runs]
    colors = {str(r.font.color.rgb) for r in all_runs if r.font.color.rgb}
    assert len(colors) >= 1, "expected at least one explicitly colored run"


def test_highlight_code_block_uses_light_background() -> None:
    from app.core.code_highlighter import _CODE_BG, highlight_code_block
    from docx.oxml.ns import qn

    doc = Docx()
    highlight_code_block(doc, "x = 1", "python")
    fills = []
    for p in doc.paragraphs:
        shd = p._p.pPr.find(qn("w:shd")) if p._p.pPr is not None else None
        if shd is not None:
            fills.append(shd.get(qn("w:fill")))
    assert any(f == _CODE_BG for f in fills), "expected code-block background fill"


def test_highlight_unknown_language_does_not_crash() -> None:
    from app.core.code_highlighter import highlight_code_block

    doc = Docx()
    highlight_code_block(doc, "some code here", "brainfuck_xyz_unknown")
    assert len(doc.paragraphs) >= 1


# ── FIX 3: Random accent color ────────────────────────────────────────────────

def test_accent_override_sets_heading_color(tmp_path: Path) -> None:
    builder = DocxBuilder()
    out = builder.build(
        SOLUTION, question="q", language="cpp", output_language="uz",
        include_title=False, title_data=None, logo_path=None,
        outputs_dir=tmp_path, accent_color=_FIXED_ACCENT,
    )
    doc = Docx(str(out))
    headings = [p for p in doc.paragraphs if p.style.name.startswith("Heading") and p.runs]
    assert headings, "expected at least one heading"
    color = headings[0].runs[0].font.color.rgb
    assert str(color).upper() == _FIXED_ACCENT.upper()


def test_main_and_explanation_share_accent(tmp_path: Path) -> None:
    builder = DocxBuilder()
    fixed = "8B5CF6"
    main_out = builder.build(
        SOLUTION, question="q", language="cpp", output_language="uz",
        include_title=False, title_data=None, logo_path=None,
        outputs_dir=tmp_path, accent_color=fixed,
    )
    expl_out = builder.build_explanation_docx(
        EXPLANATION, output_language="uz", outputs_dir=tmp_path, accent_color=fixed,
    )

    def first_heading_color(path: Path) -> str:
        doc = Docx(str(path))
        for p in doc.paragraphs:
            if p.style.name.startswith("Heading") and p.runs:
                return str(p.runs[0].font.color.rgb).upper()
        return ""

    assert first_heading_color(main_out) == first_heading_color(expl_out) == fixed.upper()


def test_random_accent_comes_from_theme_colors(tmp_path: Path) -> None:
    """Without override, the heading color must be one of THEME_COLORS."""
    builder = DocxBuilder()
    out = builder.build(
        SOLUTION, question="q", language="cpp", output_language="uz",
        include_title=False, title_data=None, logo_path=None,
        outputs_dir=tmp_path,
    )
    doc = Docx(str(out))
    headings = [p for p in doc.paragraphs if p.style.name.startswith("Heading") and p.runs]
    color = str(headings[0].runs[0].font.color.rgb).upper()
    assert color in [c.upper() for c in THEME_COLORS]


# ── FIX 4: Bold, larger headings ─────────────────────────────────────────────

def test_headings_are_bold(tmp_path: Path) -> None:
    builder = DocxBuilder()
    out = builder.build(
        SOLUTION, question="q", language="cpp", output_language="uz",
        include_title=False, title_data=None, logo_path=None,
        outputs_dir=tmp_path, accent_color=_FIXED_ACCENT,
    )
    doc = Docx(str(out))
    headings = [p for p in doc.paragraphs if p.style.name.startswith("Heading") and p.runs]
    assert headings, "expected headings in main doc"
    for h in headings:
        assert h.runs[0].font.bold, f"heading '{h.text}' is not bold"


def test_heading_font_size_at_least_13pt(tmp_path: Path) -> None:
    from docx.shared import Pt

    builder = DocxBuilder()
    out = builder.build(
        SOLUTION, question="q", language="cpp", output_language="uz",
        include_title=False, title_data=None, logo_path=None,
        outputs_dir=tmp_path, accent_color=_FIXED_ACCENT,
    )
    doc = Docx(str(out))
    headings = [p for p in doc.paragraphs if p.style.name.startswith("Heading") and p.runs]
    for h in headings:
        size = h.runs[0].font.size
        assert size is not None, f"heading '{h.text}' has no explicit font size"
        assert size >= Pt(13), f"heading '{h.text}' size {size} is too small"


def test_explanation_headings_are_bold(tmp_path: Path) -> None:
    builder = DocxBuilder()
    out = builder.build_explanation_docx(
        EXPLANATION, output_language="uz", outputs_dir=tmp_path, accent_color=_FIXED_ACCENT,
    )
    doc = Docx(str(out))
    headings = [p for p in doc.paragraphs if p.style.name.startswith("Heading") and p.runs]
    assert headings, "expected headings in explanation doc"
    for h in headings:
        assert h.runs[0].font.bold, f"explanation heading '{h.text}' is not bold"


# ── Endpoint: shared accent via random.choice ─────────────────────────────────

def test_endpoint_main_and_explanation_share_color(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json
    from fastapi.testclient import TestClient

    from app.config import settings
    monkeypatch.setattr(settings, "OUTPUTS_DIR", str(tmp_path))

    sample_solution = SOLUTION.model_dump()
    fixed_endpoint_color = "F59E0B"

    from app.main import app
    client = TestClient(app)

    with patch("app.api.docx.random.choice", return_value=fixed_endpoint_color), \
         patch("app.core.code_solver.get_ai_client") as mock_get, \
         patch("app.api.docx._explainer") as mock_expl:
        mock_ai = MagicMock()
        mock_ai.generate = AsyncMock(return_value=json.dumps(sample_solution))
        mock_get.return_value = mock_ai
        mock_expl.generate = AsyncMock(return_value=EXPLANATION)

        resp = client.post(
            "/api/v1/code/generate-docx",
            json={"language": "cpp", "question": "test", "explain": True},
        )

    assert resp.status_code == 200
    body = resp.json()

    def first_heading_color(fid: str) -> str:
        doc = Docx(str(tmp_path / f"{fid}.docx"))
        for p in doc.paragraphs:
            if p.style.name.startswith("Heading") and p.runs:
                return str(p.runs[0].font.color.rgb).upper()
        return ""

    main_color = first_heading_color(body["main"]["file_id"])
    expl_color = first_heading_color(body["explanation"]["file_id"])
    assert main_color == expl_color == fixed_endpoint_color.upper()
