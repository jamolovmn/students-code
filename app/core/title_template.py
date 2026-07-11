import zipfile
from dataclasses import dataclass
from pathlib import Path

from lxml import etree

_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_OQITUVCHI = "[O‘QITUVCHI ISM FAMILIYASI]"


@dataclass
class TitleData:
    universitet: str
    fakultet: str
    guruh: str
    ism_familiya: str
    oqituvchi: str


class TitleTemplateFiller:
    """Fills bracket-style placeholders in titul.docx via direct XML manipulation.

    Text lives inside textboxes (mc:AlternateContent → Choice+Fallback), so
    python-docx's paragraph API cannot reach it. We walk every <w:t> node in the
    raw XML instead, which covers both the DrawingML and VML copies transparently.
    """

    def fill(
        self,
        template_path: Path,
        data: TitleData,
        logo_path: Path | None,
        out_path: Path,
    ) -> Path:
        replacements = {
            "[UNIVERSITET NOMI]": data.universitet,
            "[FAKULTET NOMI]": data.fakultet,
            "[GURUH]": data.guruh,
            "[FAN NOMI]": "Dasturlash",
            "[ISH TURI]": "Mustaqil ish",
            "[ISM FAMILIYA]": data.ism_familiya,
            _OQITUVCHI: data.oqituvchi,
        }

        with zipfile.ZipFile(template_path, "r") as zin:
            archive: dict[str, bytes] = {name: zin.read(name) for name in zin.namelist()}

        xml_bytes = archive["word/document.xml"]
        root = etree.fromstring(xml_bytes)

        for t_elem in root.iter(f"{{{_W}}}t"):
            if t_elem.text:
                for key, value in replacements.items():
                    t_elem.text = t_elem.text.replace(key, value)

        new_xml = etree.tostring(
            root, xml_declaration=True, encoding="UTF-8", standalone=True
        )
        archive["word/document.xml"] = new_xml

        # Sanity check — no placeholder bracket should remain
        for key in replacements:
            if key.encode("utf-8") in new_xml:
                raise ValueError(f"Placeholder was not replaced: {key!r}")

        if logo_path is not None:
            archive["word/media/image1.png"] = logo_path.read_bytes()

        out_path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zout:
            for name, data_bytes in archive.items():
                zout.writestr(name, data_bytes)

        return out_path
