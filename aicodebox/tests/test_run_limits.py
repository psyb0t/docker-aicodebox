"""Tests for the default run timeout, the streaming workspace lock and the
opt-in raw output log for schema attempts that do not parse."""

from __future__ import annotations

import logging

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.requests import ClientDisconnect

from aicodebox.adapters.base import RunResult, StreamEvent
from aicodebox.modes.api import oai as oai_mod
from aicodebox.modes.api.runs import REGISTRY as RUNS
from aicodebox.shared import runner as runner_mod
from aicodebox.shared.runner import (
    DEFAULT_RUN_TIMEOUT_SECONDS,
    RunSpec,
    default_run_timeout_seconds,
    run_with_json_retry,
    spec_to_request,
)

_SCHEMA = {"type": "object", "required": ["ok"]}
_STDOUT_MARKER = "agent-stdout-marker"
_STDERR_MARKER = "agent-stderr-marker"


def _assert_workspace_free(workspace: str) -> None:
    assert RUNS.acquire_workspace(workspace), f"{workspace} is still locked"
    RUNS.release_workspace(workspace)


async def _open_stream(workspace: str):
    return await oai_mod._stream_response(
        prompt="hi",
        system_prompt=None,
        append_system_prompt=None,
        workspace=workspace,
        model=None,
        no_continue=False,
        thinking=None,
        req_model="stub-a",
    )


async def _one_delta_stream(spec):
    del spec
    yield StreamEvent(type="delta", text="ok")
    yield StreamEvent(type="stop", data={"reason": "stop"})


# ── default run timeout ──────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("env_value", "caller_timeout", "expected"),
    [
        (None, None, DEFAULT_RUN_TIMEOUT_SECONDS),
        ("", None, DEFAULT_RUN_TIMEOUT_SECONDS),
        ("90", None, 90),
        (" 90 ", None, 90),
        ("0", None, None),
        ("90", 5, 5),
        ("0", 5, 5),
    ],
)
def test_run_timeout_resolution(
    monkeypatch,
    env_value,
    caller_timeout,
    expected,
):
    if env_value is not None:
        monkeypatch.setenv("AICODEBOX_RUN_TIMEOUT_SECONDS", env_value)
    spec = RunSpec(prompt="p", workspace="/w", timeout_seconds=caller_timeout)
    assert spec_to_request(spec).timeout_seconds == expected


@pytest.mark.parametrize("raw", ["abc", "1.5", "-1", "1e3"])
def test_invalid_run_timeout_raises(monkeypatch, raw):
    monkeypatch.setenv("AICODEBOX_RUN_TIMEOUT_SECONDS", raw)
    with pytest.raises(ValueError, match="AICODEBOX_RUN_TIMEOUT_SECONDS"):
        default_run_timeout_seconds()


def test_api_main_refuses_invalid_run_timeout(stub_adapter, monkeypatch):
    del stub_adapter
    from aicodebox.modes.api import server as server_mod

    monkeypatch.setattr(server_mod, "configure_logging", lambda: None)
    monkeypatch.setenv("AICODEBOX_RUN_TIMEOUT_SECONDS", "soon")
    assert server_mod.main() == 1


# ── streaming workspace lock ─────────────────────────────────────────────────


def test_stream_releases_workspace_after_completion(
    stub_adapter,
    monkeypatch,
    tmp_path,
):
    del stub_adapter
    monkeypatch.setenv("AICODEBOX_AVAILABLE_MODELS", "stub-a")
    monkeypatch.setenv("AICODEBOX_WORKSPACE", str(tmp_path))
    monkeypatch.setattr(oai_mod, "run_stream", _one_delta_stream)
    app = FastAPI()
    app.include_router(oai_mod.router)

    resp = TestClient(app).post(
        "/openai/v1/chat/completions",
        json={
            "model": "stub-a",
            "messages": [{"role": "user", "content": "hi"}],
            "stream": True,
        },
    )

    assert resp.status_code == 200
    assert "data: [DONE]" in resp.text
    _assert_workspace_free(str(tmp_path))


async def test_stream_releases_workspace_when_client_left_before_body(
    stub_adapter,
    monkeypatch,
    tmp_path,
):
    """A client gone before the first byte leaves the body generator
    unstarted. The lock must still be released, or every later request
    for the workspace answers 409 until the process restarts."""
    del stub_adapter
    monkeypatch.setattr(oai_mod, "run_stream", _one_delta_stream)
    workspace = str(tmp_path)
    response = await _open_stream(workspace)
    assert not RUNS.acquire_workspace(workspace)

    async def receive():
        return {"type": "http.disconnect"}

    async def send(message):
        del message
        raise OSError("client gone")

    scope = {"type": "http", "asgi": {"spec_version": "2.4"}}
    with pytest.raises(ClientDisconnect):
        await response(scope, receive, send)

    _assert_workspace_free(workspace)


async def test_stream_answers_409_while_workspace_busy(stub_adapter, tmp_path):
    del stub_adapter
    workspace = str(tmp_path)
    assert RUNS.acquire_workspace(workspace)
    try:
        with pytest.raises(oai_mod.HTTPException) as caught:
            await _open_stream(workspace)
        assert caught.value.status_code == 409
    finally:
        RUNS.release_workspace(workspace)


# ── raw output log for unparsed schema attempts ──────────────────────────────


def _run_unparsable_schema(monkeypatch) -> None:
    def fake_run(spec, proc_hook=None):
        del spec, proc_hook
        return RunResult(
            text="",
            raw_stdout=_STDOUT_MARKER,
            raw_stderr=_STDERR_MARKER,
            exit_code=0,
        )

    monkeypatch.setattr(runner_mod, "run", fake_run)
    run_with_json_retry(
        RunSpec(prompt="p", workspace="/w", json_schema=_SCHEMA),
        max_retries=1,
    )


@pytest.mark.parametrize("flag", [None, "0", "true"])
def test_unparsed_output_is_not_logged_unless_flag_is_1(
    monkeypatch,
    caplog,
    flag,
):
    if flag is not None:
        monkeypatch.setenv("AICODEBOX_LOG_AGENT_OUTPUT", flag)
    caplog.set_level(logging.DEBUG, logger="runner")
    _run_unparsable_schema(monkeypatch)
    assert _STDOUT_MARKER not in caplog.text


def test_unparsed_output_is_logged_for_every_attempt(monkeypatch, caplog):
    monkeypatch.setenv("AICODEBOX_LOG_AGENT_OUTPUT", "1")
    caplog.set_level(logging.WARNING, logger="runner")
    _run_unparsable_schema(monkeypatch)
    dumps = [
        record for record in caplog.records
        if _STDOUT_MARKER in record.getMessage()
    ]
    assert len(dumps) == 2
    assert all(_STDERR_MARKER in record.getMessage() for record in dumps)
    assert all(record.levelno == logging.WARNING for record in dumps)
