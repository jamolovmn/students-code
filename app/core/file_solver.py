import json
import logging
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from app.core.ai_client import get_ai_client
from app.models.code import GEMINI_CODE_SCHEMA, CodeSolveResponse

logger = logging.getLogger(__name__)

_PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "file_solve.txt"

# Extends FAZA-1 schema with a sentinel so we can detect "variant not found"
# without changing CodeSolveResponse itself.
FILE_SOLVE_SCHEMA: dict = {
    "type": "object",
    "properties": {
        **GEMINI_CODE_SCHEMA["properties"],
        "variant_found": {"type": "boolean"},
    },
    "required": [*GEMINI_CODE_SCHEMA["required"], "variant_found"],
}


class FileSolverError(Exception):
    pass


class FileSolver:
    async def solve(
        self,
        *,
        file_text: str,
        variant: str,
        language: str | None,
        output_language: Literal["uz", "ru"],
    ) -> CodeSolveResponse:
        language_section = (
            f"Use this programming language: {language}"
            if language
            else "Infer the programming language from the file and variant context."
        )

        prompt = _PROMPT_PATH.read_text(encoding="utf-8").format(
            file_text=file_text,
            variant=variant,
            language_section=language_section,
            output_language=output_language,
        )

        logger.info("FileSolver: variant=%r lang=%r", variant, language)
        raw = await get_ai_client().generate(prompt, response_schema=FILE_SOLVE_SCHEMA)

        if not raw or not raw.strip():
            raise FileSolverError("Gemini returned an empty response")

        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise FileSolverError(f"Gemini response is not valid JSON: {exc}") from exc

        if not data.get("variant_found", True):
            raise FileSolverError(
                f"Variant {variant!r} was not found in the uploaded file. "
                "Check that the file contains this variant number."
            )

        data.pop("variant_found", None)

        try:
            return CodeSolveResponse.model_validate(data)
        except ValidationError as exc:
            raise FileSolverError(f"Gemini response has wrong shape: {exc}") from exc
