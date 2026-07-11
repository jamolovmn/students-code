"""
Creates the default app/templates/titul.docx placeholder template.
Run once: python scripts/create_template.py
Replace with the real university template later — keep the same {placeholder} names.
"""

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt

OUT = Path(__file__).parent.parent / "app" / "templates" / "titul.docx"


def main() -> None:
    doc = Document()

    def centered(text: str, size: int = 12, bold: bool = False) -> None:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(text)
        run.font.size = Pt(size)
        run.font.bold = bold

    centered("O'ZBEKISTON RESPUBLIKASI RAQAMLI TEXNOLOGIYALAR VAZIRLIGI", size=11)
    centered("MUHAMMAD AL-XORAZMIY NOMIDAGI", size=12, bold=True)
    centered("TOSHKENT AXBOROT TEXNOLOGIYALARI UNIVERSITETI", size=12, bold=True)

    doc.add_paragraph()
    doc.add_paragraph()

    centered("DASTURLASH ASOSLARI fanidan", size=12)
    centered("AMALIY MASHG'ULOT", size=14, bold=True)

    doc.add_paragraph()
    doc.add_paragraph()

    # Student info — right-aligned block
    info_lines = [
        ("Bajardi: ", "{ism} {familya}"),
        ("Guruh:   ", "{guruh}"),
        ("Tekshirdi: ", "{ustoz}"),
    ]
    for label, value in info_lines:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        r1 = p.add_run(label)
        r1.font.size = Pt(12)
        r2 = p.add_run(value)
        r2.font.size = Pt(12)
        r2.font.bold = True

    doc.add_paragraph()

    mavzu_p = doc.add_paragraph()
    mavzu_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = mavzu_p.add_run("Mavzu: {mavzu}")
    r.font.size = Pt(12)
    r.font.bold = True

    doc.add_paragraph()
    doc.add_paragraph()

    centered(f"Toshkent — 2026", size=12)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT))
    print(f"Template written to {OUT}")


if __name__ == "__main__":
    main()
