import logging
from typing import Any

from google import genai
from google.genai import types

from app.config import settings

logger = logging.getLogger(__name__)


class AIClient:
    def __init__(self) -> None:
        self._client = genai.Client(api_key=settings.GEMINI_API_KEY)
        self._model = settings.GEMINI_MODEL
        logger.info("AIClient initialized with model %s", self._model)

    async def generate(self, prompt: str, *, response_schema: Any = None) -> str:
        logger.debug("Generating response for prompt (len=%d)", len(prompt))
        try:
            config: dict[str, Any] = {}
            if response_schema is not None:
                config["response_mime_type"] = "application/json"
                config["response_schema"] = response_schema

            response = await self._client.aio.models.generate_content(
                model=self._model,
                contents=prompt,
                config=types.GenerateContentConfig(**config) if config else None,
            )
            text = response.text or ""
            logger.debug("Generated %d chars", len(text))
            return text
        except Exception:
            logger.exception("Gemini generate_content failed")
            raise


_client_instance: AIClient | None = None


def get_ai_client() -> AIClient:
    global _client_instance
    if _client_instance is None:
        _client_instance = AIClient()
    return _client_instance
