import logging
import random
import uuid
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

from app.core.code_highlighter import highlight_code_block
from app.core.title_template import TitleData, TitleTemplateFiller
from app.models.code import CodeSolveResponse
from app.models.explanation import ExplanationResponse

logger = logging.getLogger(__name__)

THEME_COLORS: list[str] = ["2DD4BF", "3B82F6", "8B5CF6", "F59E0B"]
THEME_GREEN = THEME_COLORS[0]   # kept for any external references

_OUTPUT_BG = "F3F3F3"
_HEADING_PT: dict[int, int] = {1: 16, 2: 14, 3: 13}

_TEMPLATE_PATH = Path(__file__).parent.parent / "templates" / "titul.docx"

_LABELS: dict[str, dict[str, str]] = {
    "uz": {
        "question": "Savol",
        "code": "Kod",
        "output": "Natija",
    },
    "ru": {
        "question": "Вопрос",
        "code": "Код",
        "output": "Результат",
    },
}

_EXPLANATION_LABELS: dict[str, dict[str, str]] = {
    "uz": {
        "heading": "Kod tushuntirishi",
        "blocks": "Kodning qismlari",
        "questions": "Ustoz so'rashi mumkin bo'lgan savollar",
        "tips": "Foydali maslahatlar",
    },
    "ru": {
        "heading": "Объяснение кода",
        "blocks": "Части кода",
        "questions": "Возможные вопросы преподавателя",
        "tips": "Полезные советы",
    },
}


def _hex_to_rgb(hex_color: str) -> RGBColor:
    h = hex_color.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def pick_accent(accent_color: str | None = None) -> str:
    """Return accent_color if given, else pick a random one from THEME_COLORS."""
    return accent_color if accent_color else random.choice(THEME_COLORS)


def _set_shading(paragraph: Any, fill: str) -> None:
    pPr = paragraph._p.get_or_add_pPr()
    ex = pPr.find(qn("w:shd"))
    if ex is not None:
        pPr.remove(ex)
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    pPr.append(shd)


def _set_left_border(paragraph: Any, color: str, sz: int = 24) -> None:
    pPr = paragraph._p.get_or_add_pPr()
    ex = pPr.find(qn("w:pBdr"))
    if ex is not None:
        pPr.remove(ex)
    pBdr = OxmlElement("w:pBdr")
    left = OxmlElement("w:left")
    left.set(qn("w:val"), "single")
    left.set(qn("w:sz"), str(sz))
    left.set(qn("w:color"), color)
    left.set(qn("w:space"), "4")
    pBdr.append(left)
    pPr.append(pBdr)


class DocxBuilder:
    def __init__(self) -> None:
        self._filler = TitleTemplateFiller()

    # ── main solution document ────────────────────────────────────────────────

    def build(
        self,
        solution: CodeSolveResponse,
        *,
        question: str,
        language: str,
        output_language: str,
        include_title: bool,
        title_data: TitleData | None,
        logo_path: Path | None,
        outputs_dir: Path,
        accent_color: str | None = None,
        output_image: Path | None = None,
    ) -> Path:
        color = pick_accent(accent_color)
        color_rgb = _hex_to_rgb(color)
        labels = _LABELS.get(output_language, _LABELS["uz"])
        outputs_dir.mkdir(parents=True, exist_ok=True)

        file_id = uuid.uuid4().hex
        out_path = outputs_dir / f"{file_id}.docx"

        if include_title and _TEMPLATE_PATH.exists() and title_data is not None:
            tmp_filled = outputs_dir / f"{file_id}_title_tmp.docx"
            self._filler.fill(_TEMPLATE_PATH, title_data, logo_path, tmp_filled)
            doc = Document(str(tmp_filled))
            tmp_filled.unlink(missing_ok=True)
            doc.add_page_break()
        else:
            doc = Document()

        self._add_heading(doc, labels["question"], color_rgb=color_rgb)
        doc.add_paragraph(question)

        self._add_heading(doc, labels["code"], color_rgb=color_rgb)
        highlight_code_block(doc, solution.kod, language)

        self._add_heading(doc, labels["output"], color_rgb=color_rgb)
        if output_image is not None and output_image.exists():
            img_para = doc.add_paragraph()
            img_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            img_para.add_run().add_picture(str(output_image), width=Inches(5.5))
        else:
            self._add_output_block(doc, solution.kutilgan_output, accent_color=color)

        doc.save(str(out_path))
        logger.info("Saved main docx to %s", out_path)
        return out_path

    # ── explanation document ──────────────────────────────────────────────────

    def build_explanation_docx(
        self,
        explanation: ExplanationResponse,
        *,
        output_language: str,
        outputs_dir: Path,
        accent_color: str | None = None,
    ) -> Path:
        color = pick_accent(accent_color)
        color_rgb = _hex_to_rgb(color)
        lbl = _EXPLANATION_LABELS.get(output_language, _EXPLANATION_LABELS["uz"])
        outputs_dir.mkdir(parents=True, exist_ok=True)

        doc = Document()

        self._add_heading(doc, lbl["heading"], level=1, color_rgb=color_rgb)

        self._add_heading(doc, lbl["blocks"], color_rgb=color_rgb)
        for blok in explanation.bloklar:
            self._add_heading(doc, blok.sarlavha, level=3, color_rgb=color_rgb)
            doc.add_paragraph(blok.izoh)

        self._add_heading(doc, lbl["questions"], color_rgb=color_rgb)
        for qa in explanation.ustoz_savollari:
            q_para = doc.add_paragraph()
            q_run = q_para.add_run(qa.savol)
            q_run.font.bold = True
            doc.add_paragraph(qa.javob)

        self._add_heading(doc, lbl["tips"], color_rgb=color_rgb)
        for tip in explanation.maslahatlar:
            doc.add_paragraph(tip, style="List Bullet")

        file_id = uuid.uuid4().hex
        out_path = outputs_dir / f"{file_id}.docx"
        doc.save(str(out_path))
        logger.info("Saved explanation docx to %s", out_path)
        return out_path

    # ── shared helpers ────────────────────────────────────────────────────────

    def _add_heading(
        self, doc: Document, text: str, level: int = 2, *, color_rgb: RGBColor
    ) -> None:
        h = doc.add_paragraph(style=f"Heading {level}")
        run = h.add_run(text)
        run.font.bold = True
        run.font.size = Pt(_HEADING_PT.get(level, 14))
        run.font.color.rgb = color_rgb

    def _add_output_block(self, doc: Document, output: str, *, accent_color: str) -> None:
        border_color = accent_color.lstrip("#")
        for line in output.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            run = p.add_run(line)
            run.font.name = "Consolas"
            run.font.size = Pt(10)
            _set_shading(p, _OUTPUT_BG)
            _set_left_border(p, border_color)
