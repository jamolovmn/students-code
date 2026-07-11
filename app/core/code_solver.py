import json
import logging
from pathlib import Path

from pydantic import ValidationError

from app.core.ai_client import get_ai_client
from app.models.code import GEMINI_CODE_SCHEMA, CodeSolveRequest, CodeSolveResponse

logger = logging.getLogger(__name__)

_PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "code_solve.txt"


def _build_level_section(level: str | None) -> str:
    if level:
        return f"Level / constraints (MUST follow strictly): {level}"
    return "Level: not specified — infer from the question (see RULE 2)"


def _load_prompt(request: CodeSolveRequest) -> str:
    template = _PROMPT_PATH.read_text(encoding="utf-8")
    return template.format(
        language=request.language,
        question=request.question,
        level_section=_build_level_section(request.level),
        output_language=request.output_language,
        student_name=request.student_name or "noma'lum",
    )


class SolverError(Exception):
    """Raised when Gemini returns an unusable response."""


class CodeSolver:
    async def solve(self, request: CodeSolveRequest) -> CodeSolveResponse:
        prompt = _load_prompt(request)
        client = get_ai_client()

        logger.info(
            "Solving: lang=%s output_lang=%s level=%r",
            request.language,
            request.output_language,
            request.level,
        )

        raw = await client.generate(prompt, response_schema=GEMINI_CODE_SCHEMA)

        if not raw or not raw.strip():
            raise SolverError("Gemini returned an empty response")

        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            logger.error("Gemini returned non-JSON: %s", raw[:200])
            raise SolverError(f"Gemini response is not valid JSON: {exc}") from exc

        try:
            response = CodeSolveResponse.model_validate(data)
        except ValidationError as exc:
            logger.error("Gemini response failed Pydantic validation: %s", exc)
            raise SolverError(f"Gemini response has wrong shape: {exc}") from exc

        logger.info("Solve complete, code len=%d", len(response.kod))
        return response
