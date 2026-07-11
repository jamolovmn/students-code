import html
import logging
from pathlib import Path

from playwright.async_api import async_playwright

logger = logging.getLogger(__name__)

_TEMPLATE_PATH = Path(__file__).parent.parent / "templates" / "terminal.html"
_MAX_OUTPUT_CHARS = 3000  # truncate very long output before rendering


def _render_html(output_text: str) -> str:
    text = output_text[:_MAX_OUTPUT_CHARS]
    if len(output_text) > _MAX_OUTPUT_CHARS:
        text += "\n… (truncated)"
    escaped = html.escape(text)
    template = _TEMPLATE_PATH.read_text(encoding="utf-8")
    return template.replace("{{OUTPUT}}", escaped)


async def screenshot_output(output_text: str, out_path: Path) -> Path:
    """Render terminal HTML with output_text and save a PNG screenshot to out_path.

    Raises on failure — callers should catch and fall back to text output.
    """
    html_content = _render_html(output_text)

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            args=["--no-sandbox", "--disable-setuid-sandbox"]
        )
        try:
            page = await browser.new_page(
                viewport={"width": 660, "height": 400}
            )
            await page.set_content(html_content, wait_until="domcontentloaded")
            element = await page.query_selector("#terminal")
            if element is None:
                raise RuntimeError("Terminal element not found in rendered HTML")
            await element.screenshot(path=str(out_path))
        finally:
            await browser.close()

    return out_path
