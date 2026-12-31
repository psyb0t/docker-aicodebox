"""Translate a mode-side request (API JSON body, cron job, telegram message)
into a RunRequest and invoke the configured agent adapter."""

from __future__ import annotations

import asyncio
import dataclasses
import json
import logging
import os
import subprocess
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Callable

from aicodebox.adapters import (
    EVENT_MODE_FULL,
    NATIVE_EVENT_KEY,
    NATIVE_LINE_KEY,
    ProcHook,
    RunRequest,
    RunResult,
    StreamEvent,
    STREAM_EVENT_NATIVE,
    get_adapter,
    parse_native_event_lines,
    parse_json_response,
)

log = logging.getLogger("runner")

JSON_RETRY_MAX = 3

RUN_TIMEOUT_ENV = "AICODEBOX_RUN_TIMEOUT_SECONDS"
DEFAULT_RUN_TIMEOUT_SECONDS = 7200
LOG_AGENT_OUTPUT_ENV = "AICODEBOX_LOG_AGENT_OUTPUT"
_FLAG_ON = "1"


def default_run_timeout_seconds() -> int | None:
    """Return the timeout for a run whose caller set none.

    Reads ``AICODEBOX_RUN_TIMEOUT_SECONDS``: unset or empty gives
    ``DEFAULT_RUN_TIMEOUT_SECONDS`` and ``0`` gives ``None`` (no limit).
    Raises ValueError for anything that is not a whole number of seconds,
    zero or more.
    """
    raw = os.environ.get(RUN_TIMEOUT_ENV, "").strip()
    if not raw:
        return DEFAULT_RUN_TIMEOUT_SECONDS
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(
            f"{RUN_TIMEOUT_ENV} must be a whole number of seconds, got {raw!r}",
        ) from exc
    if value < 0:
        raise ValueError(f"{RUN_TIMEOUT_ENV} must be 0 or more, got {value}")
    if value == 0:
        return None
    return value


def _log_unparsed_output(
    attempt: int,
    result: RunResult,
    parse_error: str,
) -> None:
    """Log the raw agent output of a schema attempt that did not parse.

    Off unless ``AICODEBOX_LOG_AGENT_OUTPUT=1``, because the output can
    hold anything the agent read or wrote.
    """
    if os.environ.get(LOG_AGENT_OUTPUT_ENV) != _FLAG_ON:
        return
    log.warning(
        "schema retry: attempt %d output did not parse (%s) exit=%d "
        "text=%r stdout=%r stderr=%r",
        attempt,
        parse_error,
        result.exit_code,
        result.text,
        result.raw_stdout,
        result.raw_stderr,
    )


@dataclass
class RunSpec:
    """Mode-facing request — what an API caller / cron job / telegram chat
    sends in. Translated into a RunRequest for the adapter."""

    prompt: str
    workspace: str
    model: str | None = None
    system_prompt: str | None = None
    append_system_prompt: str | None = None
    json_schema: dict | None = None
    output_format: str = "text"
    no_continue: bool = False
    resume: str | None = None
    timeout_seconds: int | None = None
    thinking: str | None = None
    tools_allowlist: list[str] | None = None
    no_tools: bool = False
    event_mode: str = "none"
    extra_args: list[str] = field(default_factory=list)


def validate_spec(spec: RunSpec) -> None:
    """Raise ValueError if spec is invalid. Pure check — no side effects."""
    req = _to_request(spec)
    get_adapter().validate(req)


def spec_to_request(
    spec: RunSpec, proc_hook: ProcHook = None,
) -> RunRequest:
    """Convert a mode-facing RunSpec into an adapter-facing RunRequest.

    Public helper for modes that need a RunRequest outside ``run`` so the
    conversion stays in one place.
    """
    model = spec.model or os.environ.get("ANTHROPIC_MODEL") or None
    timeout_seconds = spec.timeout_seconds
    if timeout_seconds is None:
        timeout_seconds = default_run_timeout_seconds()
    return RunRequest(
        prompt=spec.prompt,
        workspace=spec.workspace,
        model=model,
        system_prompt=spec.system_prompt,
        append_system_prompt=spec.append_system_prompt,
        json_schema=spec.json_schema,
        output_format=spec.output_format,
        no_continue=spec.no_continue,
        resume=spec.resume,
        extra_args=list(spec.extra_args),
        timeout_seconds=timeout_seconds,
        proc_hook=proc_hook,
        thinking=spec.thinking,
        tools_allowlist=spec.tools_allowlist,
        no_tools=spec.no_tools,
        event_mode=spec.event_mode,
    )


# Backwards-compat alias for internal callers.
_to_request = spec_to_request


def _json_retry_prompt_fresh(
    original_prompt: str,
    prev_text: str,
    parse_error: str,
    schema: dict | None,
) -> str:
    """Build the re-prompt for FRESH-SESSION retry mode (no continuation).

    Used when ``run_with_json_retry`` runs each retry with
    ``no_continue=True`` — agent has no conversation history, so the
    retry prompt must carry the original task + bad output + error +
    schema in full. Expensive for large prompts (every retry re-sends
    the original context) but works on any workspace, including shared
    ones that might have unrelated sessions in them.

    For the cheap session-continuation mode see
    ``_json_retry_prompt_continue``.
    """
    parts = [
        "Your previous response to the task below could not be parsed "
        "as JSON. Re-do the task. This time emit ONLY valid JSON "
        "matching the schema.",
        "",
        "─── Original task ───",
        original_prompt or "(empty)",
        "",
        "─── Your previous (invalid) response ───",
        prev_text or "(empty)",
        "",
        "─── Parse / validation error ───",
        parse_error,
        "",
        "Re-emit ONLY valid JSON. No prose, no markdown, no code fences, "
        "no commentary before or after the JSON.",
    ]
    if schema is not None:
        parts.append("")
        parts.append("─── Required schema ───")
        parts.append(json.dumps(schema))
    return "\n".join(parts)


def _json_retry_prompt_continue(
    parse_error: str, schema: dict | None,
) -> str:
    """Build the re-prompt for SESSION-CONTINUATION retry mode.

    Used when ``run_with_json_retry`` is told the caller's workspace is
    isolated to this request and the adapter can session-continue
    (``no_continue=False`` on the retry spec). The agent already has the
    original task + its bad output in the live conversation — we just
    point at the error and ask for a corrected re-emit. Massively
    cheaper than the fresh-session form (each retry adds ~500 tokens
    instead of replaying the full original prompt).

    The schema is re-stated even in continuation mode — the prior turn
    may have been many tokens ago and models are notably better at
    constraint satisfaction when the constraint is fresh on screen.
    """
    parts = [
        "Your previous response could not be parsed as valid JSON "
        "matching the schema.",
        "",
        f"Error: {parse_error}",
        "",
        "Re-emit ONLY valid JSON matching the schema. No prose, no "
        "markdown, no code fences, no commentary before or after the "
        "JSON.",
    ]
    if schema is not None:
        parts.append("")
        parts.append(f"Schema: {json.dumps(schema)}")
    return "\n".join(parts)


def _accumulate_usage(
    target: dict[str, Any], src: dict[str, Any] | None,
) -> None:
    """Sum compatible numeric usage fields from ``src`` into ``target``.

    Each retry runs the agent again and the provider bills for every
    attempt. Without this accumulator the caller sees only the FINAL
    attempt's tokens — under-counting the actual cost. Non-numeric or
    type-mismatched fields keep the first occurrence (caller can still
    surface things like model id / request id sensibly).
    """
    if not src:
        return
    for key, val in src.items():
        if isinstance(val, bool):
            # bool is a subclass of int — treat as non-numeric.
            target.setdefault(key, val)
            continue
        if isinstance(val, (int, float)):
            existing = target.get(key, 0)
            if isinstance(existing, bool) or not isinstance(
                existing, (int, float),
            ):
                target.setdefault(key, val)
                continue
            target[key] = existing + val
            continue
        target.setdefault(key, val)


def run_with_json_retry(
    spec: RunSpec,
    proc_hook: ProcHook = None,
    max_retries: int = JSON_RETRY_MAX,
    continue_session_on_retry: bool = False,
    early_accept: Callable[[str], bool] | None = None,
) -> tuple[RunResult, Any, str | None, int]:
    """Run a schema-validated spec with up to ``max_retries`` re-prompts on
    parse / validation failure. Returns
    ``(final_result, parsed, parse_error, retries_used)``.

    Callable for both ``output_format=json`` and
    ``output_format=json-verbose`` — schema validation runs against
    ``result.text`` (the final assistant turn) regardless of which mode
    the adapter ran in. Retries abort early if any attempt exits non-zero
    — that means the agent itself failed (timeout, missing binary,
    internal error) and replaying the prompt won't help.

    ``continue_session_on_retry`` chooses between two retry strategies:

      * **False (default)** — fresh-session retry. Each attempt runs
        with ``no_continue=True`` and the retry prompt carries the
        original task + bad output + error + schema (so the agent has
        the task context). Safe on any workspace (including shared
        ones with unrelated sessions), but each retry re-sends the
        full original prompt: a 100k-token request that needs 3
        retries pays 400k input tokens.

      * **True** — session-continuation retry. Each attempt runs with
        ``no_continue=False`` so the agent picks up the conversation
        from its own session storage in the workspace. The retry
        prompt is a short corrective message (just the error + the
        directive to re-emit). Massively cheaper (~500 tokens per
        retry vs the full prompt), but REQUIRES the workspace to be
        isolated to this request — if the workspace contains other
        sessions, the agent may continue the wrong one. Callers using
        this mode are responsible for guaranteeing isolation
        (typically by allocating an ephemeral per-request workspace
        like ``/tmp/aicodebox/<uuid>/``).

    ``final_result.usage`` is the SUMMED usage across every attempt
    (initial + each retry). Reporting only the last attempt's usage
    would under-count what the provider actually billed, since every
    attempt is its own paid LLM call.
    """
    retry_mode = "continue" if continue_session_on_retry else "fresh"
    log.info(
        "schema retry: starting (max_retries=%d, mode=%s, schema_keys=%s)",
        max_retries,
        retry_mode,
        list(spec.json_schema.keys()) if spec.json_schema else None,
    )
    result = run(spec, proc_hook=proc_hook)
    accumulated_usage: dict[str, Any] = {}
    _accumulate_usage(accumulated_usage, result.usage)
    event_attempts: list[list[dict[str, Any]]] = [list(result.events)]

    # ``early_accept`` lets a caller declare that some non-schema outputs are
    # legitimate and must NOT be retried — e.g. in combined tools+schema mode
    # a tool-call turn is a valid answer whose shape isn't the schema. When it
    # fires, we skip schema validation and leave parse_error None so the loop
    # doesn't re-prompt.
    def _accepted_early(text: str) -> bool:
        return early_accept is not None and early_accept(text or "")

    parsed = result.parsed
    parse_error = result.parse_error
    if parsed is None and parse_error is None and result.exit_code == 0:
        if not _accepted_early(result.text or ""):
            parsed, parse_error = parse_json_response(
                result.text or "", spec.json_schema,
            )
    if parse_error:
        _log_unparsed_output(0, result, parse_error)

    log.debug(
        "schema retry: initial attempt exit=%d parse_error=%s usage_keys=%s",
        result.exit_code,
        parse_error,
        sorted(result.usage.keys()) if result.usage else None,
    )

    # Per-attempt breakdown — initial + each retry. Caller can render
    # "retry 2/3 cost X tokens" / debug which attempts failed which way.
    attempts: list[dict[str, Any]] = [{
        "index": 0,
        "usage": dict(result.usage) if result.usage else None,
        "exitCode": result.exit_code,
        "parseError": parse_error,
    }]

    retries = 0
    while (
        parse_error
        and result.exit_code == 0
        and not result.provider_error
        and retries < max_retries
    ):
        retries += 1
        log.info(
            "schema retry: re-prompting %d/%d mode=%s (error: %s)",
            retries, max_retries, retry_mode, parse_error,
        )
        if continue_session_on_retry:
            retry_prompt = _json_retry_prompt_continue(
                parse_error, spec.json_schema,
            )
        else:
            retry_prompt = _json_retry_prompt_fresh(
                spec.prompt, result.text or "", parse_error,
                spec.json_schema,
            )
        retry_spec = dataclasses.replace(
            spec,
            prompt=retry_prompt,
            no_continue=not continue_session_on_retry,
            resume=None,
        )
        result = run(retry_spec, proc_hook=proc_hook)
        _accumulate_usage(accumulated_usage, result.usage)
        event_attempts.append(list(result.events))
        if result.exit_code != 0:
            log.warning(
                "schema retry: attempt %d crashed (exit=%d, stderr=%r) "
                "— aborting retry loop",
                retries, result.exit_code, result.raw_stderr[:200],
            )
            attempts.append({
                "index": retries,
                "usage": dict(result.usage) if result.usage else None,
                "exitCode": result.exit_code,
                "parseError": None,
            })
            break
        if result.provider_error:
            log.warning(
                "schema retry: attempt %d hit provider error (%s) "
                "— aborting retry loop, replaying the prompt won't help",
                retries, result.provider_error[:200],
            )
            attempts.append({
                "index": retries,
                "usage": dict(result.usage) if result.usage else None,
                "exitCode": result.exit_code,
                "parseError": None,
            })
            break
        parsed = result.parsed
        parse_error = result.parse_error
        if parsed is None and parse_error is None:
            if not _accepted_early(result.text or ""):
                parsed, parse_error = parse_json_response(
                    result.text or "", spec.json_schema,
                )
        if parse_error:
            _log_unparsed_output(retries, result, parse_error)
        log.debug(
            "schema retry: attempt %d exit=%d parse_error=%s "
            "usage_keys=%s",
            retries, result.exit_code, parse_error,
            sorted(result.usage.keys()) if result.usage else None,
        )
        attempts.append({
            "index": retries,
            "usage": dict(result.usage) if result.usage else None,
            "exitCode": result.exit_code,
            "parseError": parse_error,
        })

    # Overwrite final result's usage with the cross-attempt total so
    # downstream callers (server.py /run payload, oai.py OAI envelope)
    # see the real billable cost without needing to know retries
    # happened. The per-attempt breakdown stays available via
    # result.attempts.
    if accumulated_usage:
        result.usage = accumulated_usage
    result.attempts = attempts
    result.event_attempts = event_attempts

    if parse_error and result.exit_code == 0:
        outcome = "exhausted"
    elif result.exit_code != 0:
        outcome = "crashed"
    else:
        outcome = "success"
    log.info(
        "schema retry: complete outcome=%s attempts=%d retries=%d "
        "total_usage=%s",
        outcome, len(attempts), retries, accumulated_usage or None,
    )

    return result, parsed, parse_error, retries


def run(spec: RunSpec, proc_hook: ProcHook = None) -> RunResult:
    adapter = get_adapter()
    req = _to_request(spec, proc_hook=proc_hook)
    adapter.validate(req)

    argv = adapter.build_argv(req)
    env = adapter.build_env(req)
    cwd = req.workspace or os.getcwd()
    log.info("running adapter=%s workspace=%s", adapter.name, cwd)
    return _run_popen(argv, cwd, env, req, adapter)


def _run_popen(
    argv: list[str],
    cwd: str,
    env: dict[str, str],
    req: RunRequest,
    adapter,
) -> RunResult:
    try:
        proc = subprocess.Popen(
            argv,
            cwd=cwd,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            # Give the agent its own session/process group. Without this it
            # shares the server's group; when the agent CLI (or a tool it
            # spawns) signals that group on exit, SIGTERM/SIGINT also reaches
            # the API server. In api mode the server is PID 1, so uvicorn shuts
            # down cleanly (exit 0) and the container restart-loops.
            start_new_session=True,
        )
    except FileNotFoundError as exc:
        return RunResult(
            text="",
            raw_stdout="",
            raw_stderr=f"binary not found: {exc}",
            exit_code=127,
        )
    if req.proc_hook is not None:
        try:
            req.proc_hook(proc)
        except Exception:  # noqa: BLE001
            pass
    try:
        stdout, stderr = proc.communicate(
            input=req.prompt, timeout=req.timeout_seconds,
        )
    except subprocess.TimeoutExpired:
        proc.kill()
        stdout, stderr = proc.communicate()
        result = adapter.parse_output(stdout or "", req)
        result.raw_stdout = stdout or ""
        result.raw_stderr = f"timeout after {req.timeout_seconds}s"
        result.exit_code = 124
        _attach_events(result, adapter, req)
        return result
    result = adapter.parse_output(stdout or "", req)
    result.raw_stdout = stdout or ""
    result.raw_stderr = stderr or ""
    result.exit_code = proc.returncode
    _attach_events(result, adapter, req)
    return result


def _attach_events(result: RunResult, adapter: Any, req: RunRequest) -> None:
    """Retain all provider stdout lines only when the caller asked for them."""
    if req.event_mode != "full":
        return
    try:
        result.events = parse_native_event_lines(result.raw_stdout)
    except Exception:  # noqa: BLE001
        log.exception("event retention failed for adapter=%s", adapter.name)
        result.events = []


# ── async streaming ──────────────────────────────────────────────────────────


async def run_stream(spec: RunSpec) -> AsyncIterator[StreamEvent]:
    """Run the adapter and yield StreamEvents as stdout arrives.

    Uses ``asyncio.create_subprocess_exec`` so stdout is consumed line-by-line
    while the agent is still running — the synchronous ``run()`` path buffers
    everything via ``proc.communicate()`` and only returns on exit, which
    defeats OAI streaming.

    The adapter's ``parse_stream_event`` decides what to emit per line. After
    the process exits, a terminal ``stop`` event is yielded (with reason
    ``"error"`` if the exit code is non-zero, otherwise ``"stop"``). If
    cancelled mid-flight (e.g. client disconnect on a StreamingResponse), the
    subprocess is killed in the ``finally`` block so we don't leak child
    processes.
    """
    adapter = get_adapter()
    req = _to_request(spec)
    adapter.validate(req)

    argv = adapter.build_argv(req)
    env = adapter.build_env(req)
    cwd = req.workspace or os.getcwd()
    log.info("streaming adapter=%s workspace=%s", adapter.name, cwd)

    try:
        proc = await asyncio.create_subprocess_exec(
            *argv,
            cwd=cwd,
            env=env,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            # Own session/process group — see the sync spawn in _run_popen.
            # A group signal from the agent must not reach the API server.
            start_new_session=True,
        )
    except FileNotFoundError as exc:
        yield StreamEvent(
            type="error",
            text=f"binary not found: {exc}",
            data={"exit_code": 127},
        )
        yield StreamEvent(type="stop", data={"reason": "error"})
        return

    if proc.stdin is not None:
        try:
            if req.prompt:
                proc.stdin.write(req.prompt.encode())
                await proc.stdin.drain()
        finally:
            try:
                proc.stdin.close()
            except (BrokenPipeError, ConnectionResetError):
                pass

    stderr_buf = bytearray()

    async def _drain_stderr() -> None:
        if proc.stderr is None:
            return
        while True:
            chunk = await proc.stderr.read(4096)
            if not chunk:
                return
            stderr_buf.extend(chunk)

    stderr_task = asyncio.create_task(_drain_stderr())

    try:
        if proc.stdout is None:
            await proc.wait()
        else:
            while True:
                try:
                    line_bytes = await asyncio.wait_for(
                        proc.stdout.readline(),
                        timeout=req.timeout_seconds,
                    )
                except asyncio.TimeoutError:
                    proc.kill()
                    yield StreamEvent(
                        type="error",
                        text=f"timeout after {req.timeout_seconds}s",
                        data={"exit_code": 124},
                    )
                    yield StreamEvent(type="stop", data={"reason": "timeout"})
                    return
                if not line_bytes:
                    break
                line = line_bytes.decode(errors="replace").rstrip("\r\n")
                if req.event_mode == EVENT_MODE_FULL:
                    try:
                        native_event = json.loads(line)
                    except json.JSONDecodeError:
                        native_data = {NATIVE_LINE_KEY: line}
                    else:
                        native_data = (
                            {NATIVE_EVENT_KEY: native_event}
                            if isinstance(native_event, dict)
                            else {NATIVE_LINE_KEY: line}
                        )
                    yield StreamEvent(
                        type=STREAM_EVENT_NATIVE,
                        data=native_data,
                    )
                event = adapter.parse_stream_event(line, req)
                if event is not None:
                    yield event
        rc = await proc.wait()
    except asyncio.CancelledError:
        try:
            proc.kill()
        except ProcessLookupError:
            pass
        raise
    finally:
        if proc.returncode is None:
            try:
                proc.kill()
                await proc.wait()
            except ProcessLookupError:
                pass
        await stderr_task

    if rc != 0:
        yield StreamEvent(
            type="error",
            text=stderr_buf.decode(errors="replace")[:500],
            data={"exit_code": rc},
        )
        yield StreamEvent(type="stop", data={"reason": "error"})
        return
    yield StreamEvent(type="stop", data={"reason": "stop"})
