import logging
import re
from dataclasses import dataclass

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

# Maps our language strings → (piston_language, file_extension)
_LANG_MAP: dict[str, tuple[str, str]] = {
    "python": ("python", "main.py"),
    "py": ("python", "main.py"),
    "cpp": ("c++", "main.cpp"),
    "c++": ("c++", "main.cpp"),
    "c": ("c", "main.c"),
    "java": ("java", "Main.java"),
    "javascript": ("javascript", "main.js"),
    "js": ("javascript", "main.js"),
    "pascal": ("pascal", "main.pas"),
}

_CONNECT_TIMEOUT = 5.0   # seconds to establish connection
_READ_TIMEOUT = 30.0     # seconds to wait for Piston response


@dataclass
class RunResult:
    stdout: str
    stderr: str
    success: bool
    timed_out: bool

    @property
    def display_output(self) -> str:
        """Best text to show the student: stdout, then stderr, then placeholder."""
        out = self.stdout.strip()
        if out:
            return out
        err = self.stderr.strip()
        if err:
            return err
        return "(no output)"


class CodeRunner:
    """Executes code via a self-hosted Piston instance."""

    async def run(
        self, *, code: str, language: str | None, stdin: str = ""
    ) -> RunResult:
        """Run code and return a RunResult. Never raises — errors become RunResult."""
        if not settings.RUN_CODE_ENABLED:
            return RunResult(stdout="", stderr="Code execution disabled", success=False, timed_out=False)

        if not language:
            return RunResult(stdout="", stderr="No language specified", success=False, timed_out=False)

        mapping = _LANG_MAP.get(language.lower().strip())
        if mapping is None:
            return RunResult(
                stdout="", stderr=f"Language not supported by runner: {language!r}",
                success=False, timed_out=False,
            )

        piston_lang, filename = mapping

        # Java: file must match the public class name
        if piston_lang == "java":
            m = re.search(r"public\s+class\s+(\w+)", code)
            if m:
                filename = f"{m.group(1)}.java"

        payload = {
            "language": piston_lang,
            "version": "*",
            "files": [{"name": filename, "content": code}],
            "stdin": stdin,
            "args": [],
            "run_timeout": 3000,      # Piston default cap is 3000ms
            "compile_timeout": 10000,
        }

        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(_READ_TIMEOUT, connect=_CONNECT_TIMEOUT)
            ) as client:
                resp = await client.post(
                    f"{settings.PISTON_BASE_URL}/api/v2/execute", json=payload
                )
            resp.raise_for_status()
            return _parse_response(resp.json())

        except httpx.ConnectError as exc:
            logger.warning("Piston not reachable: %s", exc)
            return RunResult(stdout="", stderr="Piston service unavailable", success=False, timed_out=False)
        except httpx.TimeoutException as exc:
            logger.warning("Piston request timed out: %s", exc)
            return RunResult(stdout="", stderr="Execution timed out", success=False, timed_out=True)
        except Exception as exc:
            logger.warning("CodeRunner.run failed: %s", exc)
            return RunResult(stdout="", stderr=str(exc), success=False, timed_out=False)


def _parse_response(data: dict) -> RunResult:
    compile_info = data.get("compile") or {}
    run_info = data.get("run") or {}

    # Compile error (compiled languages)
    if compile_info and compile_info.get("code", 0) != 0:
        return RunResult(
            stdout="",
            stderr=compile_info.get("stderr") or compile_info.get("output") or "Compile error",
            success=False,
            timed_out=False,
        )

    stdout = run_info.get("stdout") or run_info.get("output") or ""
    stderr = run_info.get("stderr") or ""
    code = run_info.get("code", 1)
    signal = run_info.get("signal")
    timed_out = signal == "SIGKILL"
    success = code == 0 and not timed_out

    return RunResult(stdout=stdout, stderr=stderr, success=success, timed_out=timed_out)
