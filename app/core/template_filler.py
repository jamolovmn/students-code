from docx.document import Document
from docx.text.paragraph import Paragraph


def replace_placeholders(doc: Document, replacements: dict[str, str]) -> None:
    """Replace placeholders throughout a document, handling split runs."""
    for paragraph in doc.paragraphs:
        _replace_in_paragraph(paragraph, replacements)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    _replace_in_paragraph(paragraph, replacements)


def _replace_in_paragraph(paragraph: Paragraph, replacements: dict[str, str]) -> None:
    """
    Collapse all runs in a paragraph into the first run and do replacements.

    python-docx often splits a single typed word into multiple runs (e.g. when
    formatting was applied mid-word in the editor), so we must re-join before
    searching. We preserve the first run's character formatting and clear the rest.
    """
    full_text = "".join(run.text for run in paragraph.runs)
    if not any(k in full_text for k in replacements):
        return

    new_text = full_text
    for key, value in replacements.items():
        new_text = new_text.replace(key, value)

    if not paragraph.runs:
        return
    paragraph.runs[0].text = new_text
    for run in paragraph.runs[1:]:
        run.text = ""
