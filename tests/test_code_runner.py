"""Tests for CodeRunner — all Piston HTTP calls are mocked."""
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.code_runner import CodeRunner, RunResult, _parse_response


@pytest.fixture(autouse=True)
def fake_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-placeholder")


# ── _parse_response unit tests (pure logic, no HTTP) ─────────────────────────

def test_parse_python_success() -> None:
    data = {"language": "python", "version": "3.10.0",
            "run": {"stdout": "hello\n", "stderr": "", "code": 0, "signal": None, "output": "hello\n"}}
    r = _parse_response(data)
    assert r.success
    assert r.stdout == "hello\n"
    assert not r.timed_out


def test_parse_compile_error() -> None:
    data = {
        "language": "c++", "version": "10.2.0",
        "compile": {"stdout": "", "stderr": "error: ';' expected", "code": 1, "signal": None, "output": "error: ';' expected"},
        "run": {},
    }
    r = _parse_response(data)
    assert not r.success
    assert "error" in r.stderr.lower()


def test_parse_runtime_error() -> None:
    data = {"language": "python", "version": "3.10.0",
            "run": {"stdout": "", "stderr": "NameError: name 'x' is not defined", "code": 1, "signal": None, "output": ""}}
    r = _parse_response(data)
    assert not r.success
    assert "NameError" in r.stderr


def test_parse_timeout() -> None:
    data = {"language": "python", "version": "3.10.0",
            "run": {"stdout": "", "stderr": "", "code": -1, "signal": "SIGKILL", "output": ""}}
    r = _parse_response(data)
    assert r.timed_out
    assert not r.success


# ── display_output property ───────────────────────────────────────────────────

def test_display_output_prefers_stdout() -> None:
    r = RunResult(stdout="2550\n", stderr="some warning", success=True, timed_out=False)
    assert r.display_output == "2550"


def test_display_output_falls_back_to_stderr() -> None:
    r = RunResult(stdout="", stderr="NameError: x", success=False, timed_out=False)
    assert r.display_output == "NameError: x"


def test_display_output_placeholder_when_empty() -> None:
    r = RunResult(stdout="", stderr="", success=True, timed_out=False)
    assert r.display_output == "(no output)"


# ── CodeRunner.run (mocked httpx) ─────────────────────────────────────────────

@pytest.mark.asyncio
async def test_run_python_success() -> None:
    payload = {"run": {"stdout": "1\n", "stderr": "", "code": 0, "signal": None, "output": "1\n"}}
    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = payload

    with patch("app.core.code_runner.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)
        mock_client.post = AsyncMock(return_value=mock_resp)
        mock_client_cls.return_value = mock_client

        runner = CodeRunner()
        result = await runner.run(code="print(1)", language="python")

    assert result.success
    assert "1" in result.stdout


@pytest.mark.asyncio
async def test_run_piston_unreachable_returns_error_result() -> None:
    import httpx as _httpx

    with patch("app.core.code_runner.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)
        mock_client.post = AsyncMock(side_effect=_httpx.ConnectError("refused"))
        mock_client_cls.return_value = mock_client

        runner = CodeRunner()
        result = await runner.run(code="print(1)", language="python")

    assert not result.success
    assert "unavailable" in result.stderr.lower()


@pytest.mark.asyncio
async def test_run_unsupported_language() -> None:
    runner = CodeRunner()
    result = await runner.run(code="something", language="brainfuck")
    assert not result.success
    assert "not supported" in result.stderr.lower()


@pytest.mark.asyncio
async def test_run_no_language() -> None:
    runner = CodeRunner()
    result = await runner.run(code="print(1)", language=None)
    assert not result.success


@pytest.mark.asyncio
async def test_run_disabled_by_config(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.config import settings
    monkeypatch.setattr(settings, "RUN_CODE_ENABLED", False)

    runner = CodeRunner()
    result = await runner.run(code="print(1)", language="python")
    assert not result.success
    assert "disabled" in result.stderr.lower()


@pytest.mark.asyncio
async def test_run_java_extracts_class_name() -> None:
    """Verify the Java file is named after the public class."""
    captured_payload: dict = {}

    payload = {"run": {"stdout": "hello\n", "stderr": "", "code": 0, "signal": None, "output": "hello\n"}}
    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = payload

    async def fake_post(url, json=None, **kwargs):
        captured_payload.update(json or {})
        return mock_resp

    with patch("app.core.code_runner.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)
        mock_client.post = fake_post
        mock_client_cls.return_value = mock_client

        runner = CodeRunner()
        await runner.run(code="public class HelloWorld { public static void main(String[] args) {} }", language="java")

    assert captured_payload["files"][0]["name"] == "HelloWorld.java"
