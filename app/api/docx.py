import base64
import logging
import random
import tempfile
import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.config import settings
from app.core.code_runner import CodeRunner
from app.core.code_solver import CodeSolver, SolverError
from app.core.docx_builder import THEME_COLORS, DocxBuilder
from app.core.explanation_generator import ExplanationError, ExplanationGenerator
from app.core.screenshot import screenshot_output
from app.core.title_template import TitleData
from app.models.code import CodeSolveRequest
from app.models.docx_models import DocxFileRef, GenerateDocxRequest, GenerateDocxResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/code", tags=["code"])

_solver = CodeSolver()
_runner = CodeRunner()
_builder = DocxBuilder()
_explainer = ExplanationGenerator()


def _file_ref(path: Path) -> DocxFileRef:
    fid = path.stem
    return DocxFileRef(file_id=fid, download_url=f"/api/v1/code/{fid}/download")


async def _run_and_screenshot(
    code: str, language: str | None, outputs_dir: Path
) -> Path | None:
    """Try to run code and screenshot the output. Returns PNG path or None on any failure."""
    if not settings.RUN_CODE_ENABLED:
        return None
    try:
        result = await _runner.run(code=code, language=language)
        display = result.display_output
        img_path = outputs_dir / f"{uuid.uuid4().hex}_ss.png"
        await screenshot_output(display, img_path)
        return img_path
    except Exception:
        logger.exception("Code run/screenshot failed; using text fallback for Natija")
        return None


@router.post("/generate-docx", response_model=GenerateDocxResponse)
async def generate_docx(request: GenerateDocxRequest) -> GenerateDocxResponse:
    solve_request = CodeSolveRequest(
        language=request.language,
        question=request.question,
        level=request.level,
        output_language=request.output_language,
        student_name=request.student_name,
    )

    try:
        solution = await _solver.solve(solve_request)
    except SolverError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Solver error in generate-docx")
        raise HTTPException(status_code=500, detail="Solver error") from exc

    title_data: TitleData | None = None
    if request.title_data is not None:
        td = request.title_data
        title_data = TitleData(
            universitet=td.universitet,
            fakultet=td.fakultet,
            guruh=td.guruh,
            ism_familiya=td.ism_familiya,
            oqituvchi=td.oqituvchi,
        )

    logo_path: Path | None = None
    _tmp_logo_file = None
    if request.include_title and request.logo:
        try:
            logo_bytes = base64.b64decode(request.logo)
        except Exception:
            raise HTTPException(status_code=400, detail="logo must be valid base64")
        _tmp_logo_file = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        _tmp_logo_file.write(logo_bytes)
        _tmp_logo_file.flush()
        logo_path = Path(_tmp_logo_file.name)

    outputs_dir = Path(settings.OUTPUTS_DIR)
    accent = random.choice(THEME_COLORS)

    output_image = await _run_and_screenshot(solution.kod, request.language, outputs_dir)

    try:
        main_path = _builder.build(
            solution,
            question=request.question,
            language=request.language,
            output_language=request.output_language,
            include_title=request.include_title,
            title_data=title_data,
            logo_path=logo_path,
            outputs_dir=outputs_dir,
            accent_color=accent,
            output_image=output_image,
        )
    except Exception as exc:
        logger.exception("DocxBuilder error")
        raise HTTPException(status_code=500, detail=f"Document build failed: {exc}") from exc
    finally:
        if _tmp_logo_file is not None:
            try:
                Path(_tmp_logo_file.name).unlink(missing_ok=True)
            except Exception:
                pass
        if output_image is not None:
            output_image.unlink(missing_ok=True)

    explanation_ref: DocxFileRef | None = None
    if request.explain:
        try:
            expl = await _explainer.generate(
                question=request.question,
                code=solution.kod,
                language=request.language,
                output_language=request.output_language,
            )
            expl_path = _builder.build_explanation_docx(
                expl,
                output_language=request.output_language,
                outputs_dir=outputs_dir,
                accent_color=accent,
            )
            explanation_ref = _file_ref(expl_path)
        except ExplanationError as exc:
            logger.error("ExplanationGenerator error: %s", exc)
            raise HTTPException(status_code=502, detail=f"Explanation generation failed: {exc}") from exc
        except Exception as exc:
            logger.exception("Unexpected error building explanation docx")
            raise HTTPException(status_code=500, detail="Explanation build failed") from exc

    return GenerateDocxResponse(main=_file_ref(main_path), explanation=explanation_ref)


@router.get("/{file_id}/download")
async def download_docx(file_id: str) -> FileResponse:
    try:
        uuid.UUID(file_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid file ID")

    file_path = Path(settings.OUTPUTS_DIR) / f"{file_id}.docx"
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found or expired")

    return FileResponse(
        path=str(file_path),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename="solution.docx",
    )
