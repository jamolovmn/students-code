import logging
import logging.config
import secrets

from fastapi import FastAPI
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.api.code import router as code_router
from app.api.docx import router as docx_router
from app.api.health import router as health_router
from app.config import settings


class InternalAuthMiddleware(BaseHTTPMiddleware):
    """Require X-Internal-Secret header on /api/* routes when INTERNAL_API_SECRET is set."""

    async def dispatch(self, request: Request, call_next):
        secret = settings.INTERNAL_API_SECRET
        if secret and request.url.path.startswith("/api/"):
            provided = request.headers.get("X-Internal-Secret", "")
            if not provided or not secrets.compare_digest(provided, secret):
                return JSONResponse({"detail": "Forbidden"}, status_code=403)
        return await call_next(request)

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Dasturlash Engine",
    version="0.1.0",
    description="Programming homework solver service for the Students platform",
)

app.add_middleware(InternalAuthMiddleware)

app.include_router(health_router)
app.include_router(code_router)
app.include_router(docx_router)

logger.info("Dasturlash Engine started (env=%s, model=%s)", settings.ENV, settings.GEMINI_MODEL)
