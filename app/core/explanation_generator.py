import json
import logging
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from app.core.ai_client import get_ai_client
from app.models.explanation import GEMINI_EXPLANATION_SCHEMA, ExplanationResponse

logger = logging.getLogger(__name__)

_PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "explanation.txt"


class ExplanationError(Exception):
    pass


class ExplanationGenerator:
    async def generate(
        self,
        *,
        question: str,
        code: str,
        language: str,
        output_language: Literal["uz", "ru"],
    ) -> ExplanationResponse:
        prompt = _PROMPT_PATH.read_text(encoding="utf-8").format(
            question=question,
            language=language,
            code=code,
            output_language=output_language,
        )

        logger.info("ExplanationGenerator: lang=%r output_lang=%r", language, output_language)
        raw = await get_ai_client().generate(prompt, response_schema=GEMINI_EXPLANATION_SCHEMA)

        if not raw or not raw.strip():
            raise ExplanationError("Gemini returned an empty response")

        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ExplanationError(f"Gemini response is not valid JSON: {exc}") from exc

        try:
            return ExplanationResponse.model_validate(data)
        except ValidationError as exc:
            raise ExplanationError(f"Gemini response has wrong shape: {exc}") from exc
