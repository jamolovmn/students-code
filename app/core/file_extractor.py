import subprocess
from pathlib import Path

from lxml import etree

_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_MAX_CHARS = 20_000


class ExtractionError(Exception):
    pass


class ScannedPdfError(ExtractionError):
    pass


def _truncate(text: str) -> str:
    if len(text) <= _MAX_CHARS:
        return text
    return text[:_MAX_CHARS] + f"\n[... {len(text) - _MAX_CHARS} chars truncated ...]"


class FileExtractor:
    def extract(self, file_path: Path) -> str:
        suffix = file_path.suffix.lower()
        if suffix == ".txt":
            return self._extract_txt(file_path)
        if suffix == ".docx":
            return self._extract_docx(file_path)
        if suffix == ".pdf":
            return self._extract_pdf(file_path)
        raise ExtractionError(f"Unsupported file type: {suffix!r}. Allowed: .txt, .docx, .pdf")

    # ── format handlers ──────────────────────────────────────────────────────

    def _extract_txt(self, path: Path) -> str:
        return _truncate(path.read_text(encoding="utf-8", errors="replace"))

    def _extract_docx(self, path: Path) -> str:
        from docx import Document

        doc = Document(str(path))
        lines: list[str] = []

        # Walk every <w:p> in the full document XML (covers body, tables, textboxes).
        for para_elem in doc.element.iter(f"{{{_W}}}p"):
            texts = [t.text for t in para_elem.findall(f".//{{{_W}}}t") if t.text]
            line = "".join(texts)
            if line.strip():
                lines.append(line)

        return _truncate("\n".join(lines))

    def _extract_pdf(self, path: Path) -> str:
        text = self._pdftotext(path) or self._pypdf(path)
        if len(text.strip()) < 50:
            raise ScannedPdfError(
                "Scanned PDF detected — text layer is absent or too thin. "
                "OCR is not supported yet. Please upload a text-based PDF."
            )
        return _truncate(text)

    # ── PDF back-ends ─────────────────────────────────────────────────────────

    def _pdftotext(self, path: Path) -> str:
        try:
            result = subprocess.run(
                ["pdftotext", "-layout", str(path), "-"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            return result.stdout
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
            return ""

    def _pypdf(self, path: Path) -> str:
        try:
            from pypdf import PdfReader

            reader = PdfReader(str(path))
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        except Exception:
            return ""
