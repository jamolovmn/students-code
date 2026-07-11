import logging

import httpx
from fastapi import APIRouter, HTTPException
from google import genai

from app.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/health", tags=["health"])


@router.get("")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ai")
async def health_ai() -> dict[str, str]:
    try:
        genai.Client(api_key=settings.GEMINI_API_KEY)
        return {"status": "ok", "model": settings.GEMINI_MODEL}
    except Exception as exc:
        logger.error("AI client health check failed: %s", exc)
        raise HTTPException(status_code=503, detail={"status": "error", "message": str(exc)}) from exc


@router.get("/piston")
async def health_piston() -> dict:
    """Check Piston connectivity and list installed runtimes."""
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{settings.PISTON_BASE_URL}/api/v2/runtimes")
        resp.raise_for_status()
        runtimes = resp.json()
        languages = sorted({r["language"] for r in runtimes})
        return {"status": "ok", "languages": languages, "runtime_count": len(runtimes)}
    except httpx.ConnectError as exc:
        raise HTTPException(
            status_code=503, detail={"status": "error", "message": f"Piston unreachable: {exc}"}
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=503, detail={"status": "error", "message": str(exc)}
        ) from exc


@router.get("/screenshot")
async def health_screenshot() -> dict:
    """Verify Playwright + Chromium are working by taking a tiny test screenshot."""
    import tempfile
    from pathlib import Path

    from app.core.screenshot import screenshot_output

    try:
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            out = Path(f.name)
        await screenshot_output("OK", out)
        size = out.stat().st_size
        out.unlink(missing_ok=True)
        return {"status": "ok", "screenshot_bytes": size}
    except Exception as exc:
        logger.error("Screenshot health check failed: %s", exc)
        raise HTTPException(
            status_code=503, detail={"status": "error", "message": str(exc)}
        ) from exc
