"""Tests for screenshot_output.

The integration test requires Playwright + Chromium. It is skipped automatically
when Chromium is not installed. Run `playwright install chromium` to enable it.
"""
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


def _chromium_available() -> bool:
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch()
                browser.close()
                return True
            except Exception:
                return False
    except Exception:
        return False


_CHROMIUM = _chromium_available()


@pytest.fixture(autouse=True)
def fake_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-placeholder")


# ── Unit test: mock Playwright ────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_screenshot_calls_playwright(tmp_path: Path) -> None:
    """Verify screenshot_output creates the output file (playwright mocked)."""
    out = tmp_path / "out.png"
    out.write_bytes(b"\x89PNG fake")  # simulate playwright writing a png

    mock_element = AsyncMock()
    mock_element.screenshot = AsyncMock()

    mock_page = AsyncMock()
    mock_page.set_content = AsyncMock()
    mock_page.query_selector = AsyncMock(return_value=mock_element)

    mock_browser = AsyncMock()
    mock_browser.new_page = AsyncMock(return_value=mock_page)
    mock_browser.close = AsyncMock()

    mock_chromium = AsyncMock()
    mock_chromium.launch = AsyncMock(return_value=mock_browser)

    mock_pw = AsyncMock()
    mock_pw.__aenter__ = AsyncMock(return_value=mock_pw)
    mock_pw.__aexit__ = AsyncMock(return_value=None)
    mock_pw.chromium = mock_chromium

    with patch("app.core.screenshot.async_playwright", return_value=mock_pw):
        from app.core.screenshot import screenshot_output
        result = await screenshot_output("hello world", out)

    mock_page.set_content.assert_called_once()
    mock_page.query_selector.assert_called_once_with("#terminal")
    mock_element.screenshot.assert_called_once()
    assert result == out


@pytest.mark.asyncio
async def test_screenshot_escapes_html_in_output(tmp_path: Path) -> None:
    """Verify < > & are HTML-escaped before rendering."""
    captured_content: list[str] = []

    mock_element = AsyncMock()
    mock_element.screenshot = AsyncMock()

    mock_page = AsyncMock()
    async def fake_set_content(content, **kwargs):
        captured_content.append(content)
    mock_page.set_content = fake_set_content
    mock_page.query_selector = AsyncMock(return_value=mock_element)

    mock_browser = AsyncMock()
    mock_browser.new_page = AsyncMock(return_value=mock_page)
    mock_browser.close = AsyncMock()

    mock_chromium = AsyncMock()
    mock_chromium.launch = AsyncMock(return_value=mock_browser)

    mock_pw = AsyncMock()
    mock_pw.__aenter__ = AsyncMock(return_value=mock_pw)
    mock_pw.__aexit__ = AsyncMock(return_value=None)
    mock_pw.chromium = mock_chromium

    with patch("app.core.screenshot.async_playwright", return_value=mock_pw):
        from app.core.screenshot import screenshot_output
        out = tmp_path / "out.png"
        await screenshot_output("<script>alert('xss')</script>", out)

    assert captured_content
    html = captured_content[0]
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


# ── Integration test: real Chromium ──────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.skipif(not _CHROMIUM, reason="Chromium not installed — run: playwright install chromium")
async def test_screenshot_produces_real_png(tmp_path: Path) -> None:
    from app.core.screenshot import screenshot_output

    out = tmp_path / "terminal.png"
    result = await screenshot_output("Hello, World!\n2550", out)

    assert result.exists(), "screenshot file was not created"
    assert result.stat().st_size > 1000, "screenshot file is suspiciously small"

    # Verify it's a valid PNG
    header = result.read_bytes()[:8]
    assert header == b"\x89PNG\r\n\x1a\n", "output is not a valid PNG"


@pytest.mark.asyncio
@pytest.mark.skipif(not _CHROMIUM, reason="Chromium not installed — run: playwright install chromium")
async def test_screenshot_multiline_output(tmp_path: Path) -> None:
    from app.core.screenshot import screenshot_output

    text = "\n".join(f"Line {i}: result = {i * 42}" for i in range(10))
    out = tmp_path / "multiline.png"
    await screenshot_output(text, out)
    assert out.stat().st_size > 2000
