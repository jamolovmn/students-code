import base64
import json
import logging
import random
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse

from app.config import settings
from app.core.code_runner import CodeRunner
from app.core.code_solver import CodeSolver, SolverError
from app.core.docx_builder import THEME_COLORS, DocxBuilder
from app.core.explanation_generator import ExplanationError, ExplanationGenerator
from app.core.screenshot import screenshot_output
from app.core.file_extractor import ExtractionError, FileExtractor, ScannedPdfError
from app.core.file_solver import FileSolver, FileSolverError
from app.core.title_template import TitleData
from app.models.code import CodeSolveRequest, CodeSolveResponse
from app.models.docx_models import DocxFileRef, GenerateDocxResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/code", tags=["code"])

_solver = CodeSolver()
_file_solver = FileSolver()
_extractor = FileExtractor()
_runner = CodeRunner()
_builder = DocxBuilder()
_explainer = ExplanationGenerator()


def _file_ref(path: Path) -> DocxFileRef:
    fid = path.stem
    return DocxFileRef(file_id=fid, download_url=f"/api/v1/code/{fid}/download")


@router.post("/solve", response_model=CodeSolveResponse)
async def solve(request: CodeSolveRequest) -> CodeSolveResponse:
    try:
        return await _solver.solve(request)
    except SolverError as exc:
        logger.error("Solver error: %s", exc)
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Unexpected error in /solve")
        raise HTTPException(status_code=500, detail="Internal solver error") from exc


@router.post("/solve-from-file")
async def solve_from_file(
    file: UploadFile = File(...),
    variant: str = Form(...),
    language: str | None = Form(None),
    output_language: Literal["uz", "ru"] = Form("uz"),
    generate_docx: bool = Form(False),
    include_title: bool = Form(False),
    title_data: str | None = Form(None),  # JSON-encoded TitleData
    logo: str | None = Form(None),        # base64-encoded PNG
    explain: bool = Form(False),
) -> JSONResponse:
    # ── validate file type early ──────────────────────────────────────────────
    filename = file.filename or "upload"
    suffix = Path(filename).suffix.lower()
    if suffix not in {".txt", ".docx", ".pdf"}:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported file type {suffix!r}. Upload .txt, .docx, or .pdf.",
        )

    # ── save upload to temp file ──────────────────────────────────────────────
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            shutil.copyfileobj(file.file, tmp)
            tmp_path = Path(tmp.name)

        try:
            file_text = _extractor.extract(tmp_path)
        except ScannedPdfError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except ExtractionError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        if not file_text.strip():
            raise HTTPException(status_code=422, detail="Extracted file text is empty.")
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)

    # ── solve via AI ──────────────────────────────────────────────────────────
    try:
        solution: CodeSolveResponse = await _file_solver.solve(
            file_text=file_text,
            variant=variant,
            language=language,
            output_language=output_language,
        )
    except FileSolverError as exc:
        status = 404 if "not found" in str(exc).lower() else 502
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("FileSolver unexpected error")
        raise HTTPException(status_code=500, detail="Internal solver error") from exc

    # ── return JSON solution if no docx requested ─────────────────────────────
    if not generate_docx:
        return JSONResponse(content=solution.model_dump())

    # ── parse optional title_data ─────────────────────────────────────────────
    td: TitleData | None = None
    if title_data:
        try:
            td = TitleData(**json.loads(title_data))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid title_data JSON: {exc}") from exc

    # ── decode optional logo ──────────────────────────────────────────────────
    logo_path: Path | None = None
    _tmp_logo: Path | None = None
    if include_title and logo:
        try:
            logo_bytes = base64.b64decode(logo)
        except Exception:
            raise HTTPException(status_code=400, detail="logo must be valid base64")
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as lf:
            lf.write(logo_bytes)
            _tmp_logo = Path(lf.name)
        logo_path = _tmp_logo

    outputs_dir = Path(settings.OUTPUTS_DIR)
    accent = random.choice(THEME_COLORS)

    # Run code and screenshot output (best-effort; failures use text fallback)
    output_image: Path | None = None
    if settings.RUN_CODE_ENABLED:
        try:
            run_result = await _runner.run(code=solution.kod, language=language)
            display = run_result.display_output
            img_path = outputs_dir / f"{uuid.uuid4().hex}_ss.png"
            await screenshot_output(display, img_path)
            output_image = img_path
        except Exception:
            logger.exception("Code run/screenshot failed in solve-from-file; using text fallback")

    try:
        main_path = _builder.build(
            solution,
            question=f"Variant {variant} (from uploaded file)",
            language=language or "text",
            output_language=output_language,
            include_title=include_title,
            title_data=td,
            logo_path=logo_path,
            outputs_dir=outputs_dir,
            accent_color=accent,
            output_image=output_image,
        )
    except Exception as exc:
        logger.exception("DocxBuilder error in solve-from-file")
        raise HTTPException(status_code=500, detail=f"Document build failed: {exc}") from exc
    finally:
        if _tmp_logo is not None:
            _tmp_logo.unlink(missing_ok=True)
        if output_image is not None:
            output_image.unlink(missing_ok=True)

    # ── optional explanation docx ─────────────────────────────────────────────
    explanation_ref: DocxFileRef | None = None
    if explain:
        try:
            expl = await _explainer.generate(
                question=f"Variant {variant}",
                code=solution.kod,
                language=language or "unknown",
                output_language=output_language,
            )
            expl_path = _builder.build_explanation_docx(
                expl, output_language=output_language, outputs_dir=outputs_dir,
                accent_color=accent,
            )
            explanation_ref = _file_ref(expl_path)
        except ExplanationError as exc:
            logger.error("ExplanationGenerator error: %s", exc)
            raise HTTPException(status_code=502, detail=f"Explanation generation failed: {exc}") from exc
        except Exception as exc:
            logger.exception("Unexpected error building explanation docx")
            raise HTTPException(status_code=500, detail="Explanation build failed") from exc

    return JSONResponse(
        content=GenerateDocxResponse(
            main=_file_ref(main_path),
            explanation=explanation_ref,
        ).model_dump()
    )
