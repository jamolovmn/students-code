from typing import Any

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor
from pygments import lex
from pygments.lexers import get_lexer_by_name, guess_lexer
from pygments.styles import get_style_by_name

_STYLE = get_style_by_name("default")   # light style, readable on white/near-white
_CODE_BG = "F6F8FA"                     # GitHub-like off-white
_DEFAULT_FG = RGBColor(0x24, 0x29, 0x2E)
_FONT = "Consolas"
_FONT_PT = 10

# Maps common language aliases → Pygments lexer name
_LEXER_MAP: dict[str, str] = {
    "c": "c",
    "cpp": "cpp", "c++": "cpp",
    "python": "python", "py": "python",
    "java": "java",
    "javascript": "javascript", "js": "javascript",
    "typescript": "typescript", "ts": "typescript",
    "csharp": "csharp", "c#": "csharp",
    "pascal": "pascal",
    "sql": "sql",
    "rust": "rust",
    "go": "go",
    "kotlin": "kotlin",
    "php": "php",
    "ruby": "ruby", "rb": "ruby",
    "bash": "bash", "sh": "bash",
}


def _get_lexer(language: str, code: str):
    name = _LEXER_MAP.get(language.lower().strip())
    if name:
        try:
            return get_lexer_by_name(name, stripall=False, ensurenl=False)
        except Exception:
            pass
    try:
        return get_lexer_by_name(language, stripall=False, ensurenl=False)
    except Exception:
        return guess_lexer(code, stripall=False, ensurenl=False)


def _shading(paragraph: Any, fill: str) -> None:
    pPr = paragraph._p.get_or_add_pPr()
    ex = pPr.find(qn("w:shd"))
    if ex is not None:
        pPr.remove(ex)
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    pPr.append(shd)



def highlight_code_block(
    doc: Document,
    code: str,
    language: str,
) -> None:
    """Add syntax-highlighted code to doc as one paragraph per source line.

    Token colors come from Pygments 'default' style and are fixed (light, readable).
    """
    lexer = _get_lexer(language, code)

    # Split flat token stream into per-line lists of (ttype, text) fragments
    line_tokens: list[list[tuple]] = [[]]
    for ttype, text in lex(code, lexer):
        parts = text.split("\n")
        for i, part in enumerate(parts):
            if i > 0:
                line_tokens.append([])
            if part:
                line_tokens[-1].append((ttype, part))

    for fragments in line_tokens:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        _shading(p, _CODE_BG)

        for ttype, text in fragments:
            tok_style = _STYLE.style_for_token(ttype)
            color_hex = tok_style.get("color")

            run = p.add_run(text)
            run.font.name = _FONT
            run.font.size = Pt(_FONT_PT)
            run.font.color.rgb = (
                RGBColor(int(color_hex[0:2], 16), int(color_hex[2:4], 16), int(color_hex[4:6], 16))
                if color_hex
                else _DEFAULT_FG
            )
            if tok_style.get("bold"):
                run.font.bold = True
            if tok_style.get("italic"):
                run.font.italic = True

        if not fragments:
            run = p.add_run("")
            run.font.name = _FONT
            run.font.size = Pt(_FONT_PT)
