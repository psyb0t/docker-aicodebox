# Changelog

All notable changes per release. Versions follow [semver](https://semver.org)
pre-1.0 conventions: minor bumps may include breaking REST changes (called
out explicitly), patch bumps are docs / build / fixes only.

## v0.19.0, 2026-12-31

- Fixes a workspace that stayed busy until a restart and answered every request with `409 workspace busy, retry later`. A streamed OpenAI request whose client disconnected before the response started kept the workspace lock. The lock is now released whenever the response ends.
- Adds `AICODEBOX_RUN_TIMEOUT_SECONDS`, the timeout for runs whose caller sets none, in every mode. The default is 7200. **Behavior change:** such runs used to wait for the agent to exit. They now stop after two hours with exit code 124. Set `0` for no limit. API mode refuses to start when the value is not a non-negative whole number of seconds.
- Adds `AICODEBOX_LOG_AGENT_OUTPUT=1`. It logs the agent's full text, stdout and stderr at WARNING for each schema attempt whose output did not parse as JSON. Attempts that parse are not logged, and the response does not change. It is off by default because the output can contain anything the agent read or wrote.
- Explains the `parse_json_response: ... none parsed as JSON` log message on the troubleshooting page.
- Keeps only project-specific rules in `.agents/rules/`.

## v0.18.4, 2026-11-10

- Fixes a 500 from the OpenAI-compatible endpoint when a message has `content: null`, such as an assistant turn that only carried tool calls. Such messages now count as empty text.
- Checks every redirect of a remote `image_url` fetch against the same safety rules as the first URL, so a redirect to a loopback or private address is refused.
- Confines `/run`, OpenAI and cron workspaces with a real path comparison. A symlink to a sibling directory that only shares the workspace prefix is now rejected.
- MCP `run_prompt` takes the same per-workspace lock as `/run` and returns an error result when the workspace is busy. With `json_schema` it retries like `/run` and returns the validated JSON. The agent runs in a worker thread, so a long run no longer blocks the API server.
- A `TELEGRAM_CHAT_ID` that is not a numeric chat ID now stops the bot at startup instead of leaving it open to every chat. Surrounding whitespace is ignored.
- Telegram `/model` matches choices ignoring case and stores them as listed. An `/effort` override now replaces a `thinking` value from `telegram.yml`.
- Cron `{system_datetime}` is converted to UTC, as its label says, instead of printing local time.
- `.env.example` leaves the MCP host and origin allowlists commented out, so a copy of it keeps MCP working.
- Fixes `make run` and removes the broken `make format` target.
- Titles the README and the documentation site `aicodebox`, without the `docker-` prefix.

## v0.18.3, 2026-11-10

- Publishes the documentation at https://psyb0t.github.io/docker-aicodebox/ and moves the reference material out of the README into it. Corrects the cron example: prompts only expand `{system_datetime}` and `{job_name}`. Documents that the Telegram bot answers every chat when no allowlist or `TELEGRAM_CHAT_ID` is set.
- Runs flake8, pyright and the unit tests on every branch push, in a pinned uv container. Pyright errors now fail `make lint`.
- Adds Buy Me a Coffee to the funding links, and commits `AGENTS.md` and the project rules in `.agents/rules/` for coding agents.

## v0.18.2, 2026-10-22

- Handles workspace UID/GID and Docker socket GID collisions with existing image accounts. Preserves the workspace primary group, supplementary groups and passwordless sudo when IDs overlap.
- Adds real-container regression tests for startup identity, ownership, socket permissions and repeated startup.

## v0.18.1, 2026-10-20

- Applies optional Git name and email settings to the runtime user's global configuration before init hooks and agent startup. Preserves existing values when settings are empty and rejects multiline input.
- Makes `make version V=X.Y.Z` update package metadata without committing or tagging.
- Adds real-container Git identity checks alongside the existing startup-hook integration tests.

## v0.18.0, 2026-10-19

- Updates Python to 3.14.8, Node to 24.21.0, uv to 0.13.0, and the locked API, MCP and Telegram dependencies. MCP stays on the compatible 1.x SDK.
- Updates the full image to Go 1.27.2 and refreshes its pinned Go, Node and Python tools. Builds gopls in its own locked module graph and stops immediately if any Go tool fails to build.
- First-party image consumers follow the published `latest` and `latest-full` variants. External tool images remain digest-pinned.
- Retains the optional Node tools with their remaining dependency vulnerabilities documented in [the advisory inventory](docs/dependency-audit.md).
- Default-branch pushes build both image variants and publish per-commit SHA tags. Release tags wait for that same commit's successful default-branch run, then promote its images without rebuilding and create the GitHub release from the annotated tag notes.

## v0.17.0, 2026-10-07

Adds user init scripts and a user `bin/` directory, and runs init once per container.

- Executables in `$HOME/.aicodebox/bin` are on `PATH` ahead of everything else, for the agent in every mode, for init scripts, and for `docker exec` shells.
- After the child image's `/aicodebox-init.d/*.sh`, the entrypoint runs `$HOME/.aicodebox/init.d/*.sh` from the state directory in filename order, as `aicode` with passwordless sudo. A failing script is logged as `[entrypoint] init script <path> failed` and the rest still run.
- Init now runs once per container. The marker moved from `$HOME/.aicodebox/.init-done` to `/var/lib/aicodebox/init-done` in the container filesystem. Child images bind-mount the state directory from the host, so the old marker made init run once for the life of that host directory, and every later container skipped it. After upgrading, a child image's init scripts run again in each new container, so they must be safe to repeat. A leftover `.init-done` in a mounted state directory is ignored and can be deleted.
- `make test-integration` builds the image and checks these hooks in real containers.

## v0.16.1, 2026-09-29

Corrects the MCP and cron operational contracts.

- API-mounted MCP now has `/mcp/` as its canonical endpoint, while slashless `/mcp` reaches the same handler without a redirect. Standalone MCP serves at the port root.
- MCP keeps DNS rebinding protection enabled. Reverse-proxy deployments can allow exact `Host` and browser `Origin` values with `AICODEBOX_MCP_MODE_ALLOWED_HOSTS` and `AICODEBOX_MCP_MODE_ALLOWED_ORIGINS`.
- `AICODEBOX_CRON_MODE_HISTORY_DIR` now controls all cron state, including run artifacts, job summaries, and Telegram reply metadata. A cron job can set `telegram_chat_id: 0` to opt out of a root notification default. Successful jobs with an explicitly configured recipient now notify Telegram even when their result text is empty.

## v0.16.0, 2026-09-14

Adds opt-in native provider records to OpenAI-compatible streaming.

- Send `"stream_options": {"include_aicodebox_events": true}` with
  `stream: true` to receive named `aicodebox.native` SSE events alongside the
  standard OpenAI chunks. Existing content chunks and `[DONE]` are unchanged.
- Each native event carries its sequence, retry attempt, adapter backend, event
  type, and the original provider object or raw stdout line. This preserves
  thinking, tool, and diagnostic records without altering normal streams.
- The option is rejected with `400` unless its value is a boolean and
  `stream: true` is set.

## v0.15.1, 2026-09-13

Refreshes the base image, application dependencies, build tools, and locked
full-image Node and Python toolchains to age-eligible upstream releases. Adds
the async pytest plugin required to run the full project's test suite.

## v0.15.0, 2026-09-12

Adds the full development-toolchain image variant.

- Publishes `psyb0t/aicodebox:latest-full` alongside the minimal `latest`
  image. The matching version tag is `v0.15.0-full`.
- Moves the shared Go, Node, Python, editor, diagnostic, database-client, and
  operations toolchain into the base image, so agent images can inherit it
  instead of each rebuilding it.
- Adds `make build-full`, `make build-all`, and `make test-full-image`. CI
  publishes the matching minimal image before building the full variant.

## v0.14.8, 2026-09-06

Updates the base Python runtime to 3.14.7.

- Builds CPython 3.14.7 from its SHA256-verified official source archive.
- Uses the new runtime for aicodebox and every child image.
- Includes runtime libraries and compatible `python`, `python3`, `pip`, and
  `pip3` commands in the final image.

## v0.14.7, 2026-09-06

Pins the base image to the current Node.js LTS release.

- Replaced the floating NodeSource 22.x apt setup with the official Node.js
  24.20.0 archives for amd64 and arm64.
- Added per-architecture SHA256 verification and a build-time version check.
- Updated the runtime documentation to identify Node.js 24 LTS.

## v0.14.6 — 2026-09-04

Adds independent native event retention to `POST /run`.

- `eventMode` is now the event-retention control: `full` returns untouched
  provider records in the stable `{sequence, attempt, backend, eventType,
  event}` envelope, while `none` omits them. `auto` preserves the previous
  schema and `json-verbose` compatibility behaviour.
- Structured JSON, session metadata, usage, retry attempts, and raw output
  remain independent from event retention. Schema retries retain records from
  every attempt when events are enabled.
- Corrects `/openai/v1/*` route references and the OpenAI adapter's capability
  documentation. Adds unit coverage for the public event response contract.

## v0.14.5 — 2026-08-13

Re-releases v0.14.4 with a consistent lockfile. No code change.

- v0.14.4 bumped `pyproject.toml` to `0.14.4` but did not stage `uv.lock`, so
  the lockfile's editable `aicodebox` entry was left at `0.14.0`. The image
  build was unaffected (`uv export --frozen` resolves regardless), but the
  version was inconsistent. This release moves both `pyproject.toml` and
  `uv.lock` to `0.14.5` so the tag is internally consistent. Pin downstream
  images to this tag rather than `v0.14.4`.
- The restart-loop fix from v0.14.4 (agent spawned with `start_new_session=True`
  in both paths of `aicodebox/shared/runner.py`) is unchanged and carried
  forward.

## v0.14.4 — 2026-08-13

Fixes the API-mode container restart-looping while an agent request runs.

- The agent subprocess is now spawned with its own session and process group
  (`start_new_session=True`) in both the synchronous `run()` path and the
  streaming `run_stream()` path in `aicodebox/shared/runner.py`. Previously it
  inherited the launcher's process group; in `api` mode the server is PID 1, so
  a `SIGTERM`/`SIGINT` the agent CLI (or a tool it spawned) delivered to that
  shared group also reached uvicorn. uvicorn shut down cleanly — exit 0, and
  because `uvicorn.run(..., log_config=None)` suppresses its own shutdown lines
  the exit was silent — and the container's restart policy relaunched it. The
  loop tracked request activity rather than any crash or OOM.
- Added regression tests asserting both spawn paths pass `start_new_session`;
  they fail if the flag is dropped from either site.
- Bumped `pyproject.toml` to `0.14.4`. It had been left at `0.14.0` across the
  v0.14.1–v0.14.3 tags, so the Makefile — which derives the image tag from that
  field — would have labelled builds `v0.14.0`. This release realigns the two.

## v0.14.3 — 2026-08-01

Infrastructure only — the image and its behaviour are unchanged.

- Every branch and tag push is now mirrored to GitLab and Codeberg.
- The default branch and tags are archived to the Wayback Machine and Software
  Heritage, on push and monthly.
- Issues opened on the mirrors are pulled back into GitHub every six hours.
- Ignores a local `.research_files/` scratch dir.

## v0.14.2 — 2026-07-27

- Added a GitHub Actions CI status badge to the README.

## v0.14.1 — 2026-07-27

- Added self-hosted version and license badges plus a Docker Hub pulls badge; wired a badges job into pipeline.yml.

## v0.14.0 — 2026-07-20

Serve `stream:true` for tool-calling and schema modes as **buffered SSE**
instead of returning a 400. A streaming client now gets a valid stream,
not an error.

### What changed

A tool call or a schema-validated answer only exists once the full response
is computed, so it can't stream token-by-token. Previously `stream:true`
with `tools` or `response_format` returned **400**. Now the route computes
the whole answer non-streamed and replays it as a single-shot SSE stream
(`text/event-stream`):

- an opening `{"role":"assistant"}` chunk,
- one `content` delta (schema/text) or one `tool_calls` delta — streaming
  `tool_calls` carry the required `index` so clients reconstruct them
  correctly,
- the finish chunk (`finish_reason:"stop"` or `"tool_calls"`),
- `data: [DONE]`.

The client's streaming SDK is satisfied — it just isn't token-incremental.
**Plain chat still streams incrementally** as before; only tool/schema
modes buffer. Genuine failures still surface as HTTP errors (schema
validation exhausted → 422, agent crash → 500) rather than a stream.

### Under the hood

`modes/api/oai.py` gains `_envelope_as_sse`, which replays a finished
`chat.completion` envelope as SSE chunks. The incremental streaming path
(`_stream_response`) is now gated to plain chat only. For schema mode the
per-request ephemeral workspace is still cleaned up (synchronously, before
the stream is handed back) — no leak.

### Migration

None — additive and more permissive. The v0.13.0 `400` on
`tools` / `response_format` + `stream:true` is replaced by buffered SSE.
Clients that special-cased that 400 can drop the workaround.

## v0.13.0 — 2026-07-18

Let `tools` and `response_format` compose in one request — an agentic
tool-calling flow can now end in a **schema-validated structured JSON**
reply. v0.12.0 rejected the combination with a 400; that was too strict.

### What changed

`tools` + `response_format` (or `x-aicodebox-json-schema`) together is now
allowed. They describe **different turn types**, exactly like OpenAI:

- A **tool-call turn** → `tool_calls` / `finish_reason:"tool_calls"`, and is
  **not** schema-validated (calling a tool isn't the final answer).
- The **final answer turn** (model stops calling tools) → validated against
  the schema with the same up-to-3-retry self-correction as pure schema
  mode, returned as canonical JSON / `finish_reason:"stop"`. Exhausted
  retries → **422**; agent crash → **500**; per-attempt usage under
  `aicodebox_attempts`.

The tools directive now carries the final-answer schema, so the model is
told both exits coherently: emit `tool_calls` to call a tool, otherwise emit
JSON matching the schema.

### Under the hood

`shared/runner.py:run_with_json_retry` gains an optional `early_accept`
callback. In combined mode the OAI handler passes a tool-call detector so a
tool-call turn short-circuits the retry loop instead of being (wrongly)
re-prompted as a schema-validation failure.

### Errors

- `tools` + `stream:true` still → **400** (streaming tool-call deltas remain
  a planned follow-up; set `stream=false`).

### Migration

None — additive and more permissive. The v0.12.0 `400` on
`tools` + `response_format` is removed; that pairing now works.

## v0.12.0 — 2026-07-18

Support **OpenAI-style client-executed tool calling** on
`POST /openai/v1/chat/completions`. A client that defines `tools` (an
OpenAI/MCP client, an agentic IDE assistant, etc.) can now use an
aicodebox machine as a plain function-calling model: it responds with
`tool_calls` when it wants a tool, the client runs the tool in its own
environment, sends the result back, and the loop continues.

### What's new

- `tools` / `tool_choice` in the request body are now honored instead of
  rejected with a `400`.
- When `tools` is a non-empty array and `tool_choice` isn't `"none"`, the
  route injects the tool schemas plus an "emit `{"tool_calls":[...]}` and
  stop" protocol into the agent's system prompt, flattens the full
  message history (including prior assistant `tool_calls` and
  `role:"tool"` results), runs the agent, and parses its output back into
  OpenAI `tool_calls`.
- Response shape matches OpenAI exactly:
  - tool needed → `{message:{role:"assistant", content:null,
    tool_calls:[{id, type:"function", function:{name, arguments}}]},
    finish_reason:"tool_calls"}` (`arguments` is a JSON **string**, per
    the OpenAI wire format).
  - no tool needed → normal `content` + `finish_reason:"stop"`.
- **Stateless**, exactly like OpenAI: the client resends the whole
  history each round-trip, so there's no server-side session to pin.
- `tool_choice` honored: `"auto"` (default), `"none"` (plain chat, no
  tool injection), `"required"` (must call a tool), and a specific
  `{type:"function", function:{name}}` (must call that tool).
- Tolerant parsing: the agent's `{"tool_calls":...}` block is extracted
  even when wrapped in prose or ``` fences (reuses the same
  `parse_json_response` extractor as schema mode).

In tool mode the harness's **own** internal tools (bash, file edits)
default **off** — the machine acts as a pure function-calling model for
the client's tools, so it doesn't autonomously fulfil the request itself
and skip emitting the tool call. Send `x-aicodebox-no-tools: 0` (or
`false`) to re-enable the hybrid (internal tools + client tools together).
Non-tool requests are unchanged (internal tools on unless the header
disables them).

### Errors

- `tools` + `response_format`/`x-aicodebox-json-schema` → **400** (two
  different response contracts; pick one).
- `tools` + `stream:true` → **400** (streaming tool-call deltas aren't in
  this release; set `stream=false`). Streaming tool-calls are a planned
  follow-up.

### Migration

None — additive. Requests without `tools` behave exactly as before. The
previous blanket `400` on `tools`/`tool_choice` is gone; clients that
relied on that rejection as a signal should stop sending `tools` if they
don't want tool calling.

## v0.11.0 — 2026-07-09

Surface upstream provider errors (content-safety rejections, rate limits,
auth failures) as proper HTTP error responses instead of a `200` with
empty `text`.

### The problem

An adapter can reach a state where the underlying model provider itself
rejected the request — e.g. a `400` with a content-safety error code
from the provider — while the agent process still exits `0` (it did
run, it just got an error turn back from the model). Previously
`RunResult` had no field to carry that distinction, so `chat_completions`
returned `text=""` with a `200` and no indication anything went wrong.
Downstream OAI-compatible clients treat an empty string as a valid
(if useless) completion, so the failure was invisible until something
further down the chain choked on the empty content.

### The fix

**Breaking.** `RunResult` gains a `provider_error: str | None` field.
Adapters that already detect an upstream provider error (surfaced by
the underlying agent CLI as a per-turn error, e.g. an `errorMessage` on
an assistant turn) can now populate it instead of silently discarding
the detail.

`chat_completions` (`/openai/v1/chat/completions`) checks
`result.provider_error` in both the schema-mode and plain-text code
paths, ahead of the existing exit-code / parse-error checks. When set,
the endpoint returns HTTP `400` with the provider's error message as
the detail, instead of a `200` with empty `text`. This applies whether
or not `response_format`/JSON-schema mode is in use.

`run_with_json_retry` also checks `provider_error` on every attempt and
stops re-prompting the moment it appears — a provider rejection means
the request itself was rejected, not that the JSON was malformed, so
retrying the same prompt against the same filter wastes the retry
budget for nothing.

Adapters that never set `provider_error` (the field defaults to `None`)
see no behavior change — this is opt-in per adapter.

### Tests

- `tests/test_oai_schema.py::test_schema_provider_error_returns_400_not_422`
  (NEW) — a `RunResult` with `provider_error` set returns `400` with
  the provider's message on the first attempt, with no retries fired.
- `tests/test_oai_schema.py::test_plain_provider_error_returns_400`
  (NEW) — same signal on the non-schema chat path.

## v0.10.1 — 2026-06-28

Add the periodic safety-net purge that v0.10.0 forgot. Without it,
ephemeral workspace orphans accumulated under `/tmp/aicodebox/` on
abnormal exits (SIGKILL mid-request, container restart with leftover
root, cleanup-helper itself failing) — the per-request `finally`
cleanup couldn't reach those cases.

### What was missing in v0.10.0

`chat_completions` cleans up its allocated `/tmp/aicodebox/<uuid>/`
in a `finally` block on every code path (success, 422, 500, 400). But
`finally` doesn't run when the process is SIGKILL'd, when the
container restarts with the previous run's root still on disk, or
when `_cleanup_ephemeral_workspace` itself raises (permission error
after a UID change, etc.). In those cases the dir stayed around
forever.

The OAI uploads dir (`UPLOAD_DIR`) already had a periodic
`purge_stale_uploads` wired into `server._purge_loop`. Ephemeral
workspaces didn't — easy miss, fixed here.

### The fix

New `aicodebox.modes.api.oai.purge_stale_workspaces(now=None)`:

- Iterates `EPHEMERAL_WORKSPACE_ROOT` (direct children only).
- Skips non-directory entries.
- Skips dirs whose `mtime` is newer than
  `EPHEMERAL_WORKSPACE_TTL_SECONDS` (3600s = 1h; covers worst-case
  schema runs by an order of magnitude).
- `shutil.rmtree`s the rest.
- Returns the count actually purged.
- Logs a WARN per skipped/failed entry so leaks stay visible in
  operator logs.

Wired into `server._purge_loop`, which runs every
`PURGE_INTERVAL_SECONDS` (600s = 10min) alongside the existing
`RUNS.purge_stale()` and `_purge_oai_uploads()` calls.

`purge_stale_uploads` also gained a WARN log on its skipped-entry
`OSError` path — previously silently `continue`d.

### Tests

- `tests/test_oai_schema.py::test_purge_stale_workspaces_removes_orphans_older_than_ttl`
  (NEW) — seeds 2 stale + 1 fresh dir, asserts only the stale ones
  get rmtree'd.
- `tests/test_oai_schema.py::test_purge_stale_workspaces_handles_missing_root`
  (NEW) — no-op when the root dir doesn't exist yet (first server
  boot, no schema requests ever fired).
- `tests/test_oai_schema.py::test_purge_stale_workspaces_ignores_files`
  (NEW) — stray non-dir entries (someone dropped a file in the root)
  are left alone; purge only touches the per-request subdirs.

Total: 167 tests (164 from v0.10.0 + 3 new). All pass.

### Migration

None — pure safety-net addition. No public surface changed. Existing
v0.10.0 deployments will accumulate stale dirs until restarted; the
v0.10.1 image will sweep them on the first purge-loop tick.

## v0.10.0 — 2026-06-27

Cheap schema-mode retries via ephemeral per-request workspaces +
session continuation. Cuts token cost on retrying schema requests by
roughly 100x for large prompts.

### What was broken

`/openai/v1/chat/completions` with a JSON schema would replay the
full original prompt on every retry attempt:

```
Attempt 1: 100k input + bad output
Attempt 2: 100k input (replayed) + bad output
Attempt 3: 100k input (replayed) + bad output
Attempt 4: 100k input (replayed) + good output
Total:     400k input tokens billed for ONE conceptual request
```

The replay was a workaround for v0.9.1's `no_continue=True`
fresh-session retry mode — the agent had no conversation history, so
the prompt had to carry the original task verbatim every time.

### What v0.10.0 does

- When a schema-mode request hits `/openai/v1/chat/completions` AND
  the caller didn't set `x-aicodebox-workspace`, the route allocates
  an ephemeral workspace at `/tmp/aicodebox/<uuid>/` for this request
  only. The directory is cleaned up in `finally` after the request
  returns (success, 422, 500 — any path).
- `run_with_json_retry` is told `continue_session_on_retry=True`.
  Retries now run with `no_continue=False` so the adapter
  session-continues the conversation in the workspace. The retry
  prompt is a short corrective message (error + directive + schema,
  roughly 500 tokens) instead of the full original task.

```
Attempt 1: 100k input + bad output
Attempt 2:   500 input (continuation correction) + bad output
Attempt 3:   500 input (continuation correction) + bad output
Attempt 4:   500 input (continuation correction) + good output
Total:     about 101.5k input tokens — under 1/3 of v0.9.1's cost
```

When the caller DOES set `x-aicodebox-workspace` (their dir, possibly
shared with other sessions), the route falls back to fresh-session
retries (v0.9.1 behavior). We can't safely session-continue in a
workspace whose contents we don't control.

### Library-level change

`run_with_json_retry` gains a `continue_session_on_retry` parameter
(default `False` — `/run` callers see no behavior change). When
`True`, each retry's spec is built with `no_continue=False` and the
prompt is the new minimal `_json_retry_prompt_continue` form. When
`False`, behavior is identical to v0.9.1 (`no_continue=True` plus
`_json_retry_prompt_fresh` with the original task re-stated).

### Safety

`_cleanup_ephemeral_workspace` refuses to `rmtree` any path that
doesn't start with `EPHEMERAL_WORKSPACE_ROOT + "/"`. Defense in
depth against a bug ever passing a non-ephemeral path. Cleanup
failures log a warning but never raise (cleanup runs in `finally`
and must not mask the original exception).

The stream+schema 400 check is moved earlier in the request
lifecycle so a rejected request doesn't leave a
`/tmp/aicodebox/<uuid>/` behind.

### Tests

- `tests/test_usage_accumulation.py::test_continue_mode_retry_prompt_is_minimal`
  (NEW) — asserts the retry spec has `no_continue=False`, the retry
  prompt does NOT contain the original task, and the prompt is under
  1000 chars.
- `tests/test_oai_schema.py::test_schema_allocates_ephemeral_workspace_and_uses_continuation`
  (NEW) — TestClient end-to-end: schema request + no workspace header
  → ephemeral allocated under `EPHEMERAL_WORKSPACE_ROOT`, retry
  helper called with `continue_session_on_retry=True`, dir cleaned
  up after response.
- `tests/test_oai_schema.py::test_schema_with_caller_workspace_does_not_allocate_ephemeral`
  (NEW) — schema + caller workspace header → no ephemeral
  allocation, retry helper called with
  `continue_session_on_retry=False`.
- `tests/test_oai_schema.py::test_stream_plus_schema_400_does_not_leak_ephemeral`
  (NEW) — stream+schema rejection happens before ephemeral
  allocation; no `/tmp/aicodebox/<uuid>/` is created on the 400 path.
- `tests/test_oai_schema.py::test_ephemeral_cleanup_refuses_path_outside_root`
  (NEW) — `_cleanup_ephemeral_workspace` refuses paths outside its
  designated root.

Total: 164 tests (159 from v0.9.1 + 5 new). All pass.

### Migration

None for `/openai/v1/chat/completions` callers — purely additive
token savings. Existing schema-mode requests with no workspace
header now cost roughly 100x less on retries.

`/run` callers see no change — the helper's default
(`continue_session_on_retry=False`) preserves v0.9.1 behavior. A
`/run` caller that wants the cheap retries can opt in by setting up
a per-request workspace themselves; the helper supports the flag now.

## v0.9.1 — 2026-06-19

Fix the schema-mode retry helper so the LLM gets the task context it
needs to make an informed correction. Without this fix, retries on
context-sensitive failures (large enum constraints, allowed-values
lists, domain-specific validation) had ~zero chance of self-correcting
— the model would re-pick blindly or give up entirely.

### What was broken

`run_with_json_retry` runs each retry attempt with `no_continue=True`
(fresh session, no conversation history). That design exists for a
real reason: continuing the session lets the model see "I just said
X, the user is asking again" and double down on its bad answer.

But the retry prompt the helper built only contained:

- A "your previous response could not be parsed as JSON" header
- The previous (bad) response verbatim
- The parse / validation error
- The schema

It did NOT include the ORIGINAL task. So a retry agent woke up in a
fresh session, saw "you said `{currency: 'LKR'}` but `LKR` is not
one of `[EUR, GBP, JPY, USD]`, re-emit valid JSON matching this
schema" — with no idea what task it was correcting. Was it a brief
about Sri Lanka where `LKR` would make sense? About the EU? About
Japan? It had no clue, so it re-picked blindly or fell back to
free-form prose.

This was masked by tests that used trivial schemas (e.g. `{n: int}`)
where structural correction works without context. The bug surfaces
when the schema has constraints the model can only satisfy by knowing
the original task — enum picks from large allowed lists, domain
identifiers, structured references.

### The fix

`_json_retry_prompt` now takes the original prompt as a parameter
and includes it in the retry prompt body. Layout:

```
Your previous response to the task below could not be parsed as JSON.
Re-do the task. This time emit ONLY valid JSON matching the schema.

─── Original task ───
<spec.prompt verbatim>

─── Your previous (invalid) response ───
<prev_text>

─── Parse / validation error ───
<parse_error>

Re-emit ONLY valid JSON. No prose, no markdown, no code fences, no
commentary before or after the JSON.

─── Required schema ───
<schema JSON>
```

The `no_continue=True` fresh-session benefit is preserved (no prior
turn polluting context, no doubling-down on the bad answer), but now
the model has the task context it needs to make an INFORMED
correction.

### Tests

- `tests/test_usage_accumulation.py::test_retry_prompt_includes_original_task`
  (NEW) — regression catch. Drives a 4-value enum mismatch through
  the retry helper and asserts the retry prompt contains:
  - the original task verbatim
  - the bad output
  - the validation error (mentioning the bad value)
  - the schema (allowed values re-stated)

Total: 159 tests (158 from v0.9.0 + 1 new). All pass.

### Migration

None — internal correctness fix. Retry prompts are longer now (they
carry the original task), so each retry attempt costs slightly more
input tokens. But retries should succeed MORE often, so total token
usage on schema-mode runs should drop on the net.

## v0.9.0 — 2026-06-19

Support OpenAI's standard `response_format` body field on
`/openai/v1/chat/completions`. Stock OpenAI SDKs and clients can now
drive schema-validated JSON without knowing about our custom
`x-aicodebox-json-schema` header.

### What was broken

Up to v0.8.3 the OAI route only accepted schema constraints via our
proprietary `x-aicodebox-json-schema` header. Standard OpenAI clients
that set `response_format: {"type": "json_object"}` got a **400 not
supported**, and `response_format: {"type": "json_schema", ...}`
(OpenAI's structured-outputs shape) was silently dropped by Pydantic
`extra="ignore"`. So callers using LangChain, the official `openai`
SDK, LlamaIndex, etc. couldn't get JSON enforcement without
custom-header surgery.

### What's new

`POST /openai/v1/chat/completions` now reads OpenAI's standard
`response_format` body field and runs the same schema-validation +
3-retry self-correction path the header has used since v0.8.0:

```jsonc
// Permissive — "just emit JSON, any shape"
{ "response_format": { "type": "json_object" } }

// Structured — strict schema constraint
{
  "response_format": {
    "type": "json_schema",
    "json_schema": {
      "name": "answer",
      "schema": {                       // ← the actual JSON schema
        "type": "object",
        "properties": { "n": { "type": "integer" } },
        "required": ["n"]
      },
      "strict": true                    // ← accepted but not enforced
                                        //    differently — we always
                                        //    validate the agent's
                                        //    final assistant turn
    }
  }
}

// Default — plain text, no schema
{ "response_format": { "type": "text" } }
```

Failure semantics are identical to the header path:
- success → `message.content` carries canonical re-serialized JSON
- retries exhausted → **422** with the validation error in `detail`
- agent process crash → **500** with exit code + stderr in `detail`
- combined with `stream=true` → **400** (schema validation needs the
  complete response)

### Body field wins over header

If a caller sets BOTH `response_format` (body) AND
`x-aicodebox-json-schema` (header), the body field wins — that's the
OpenAI standard. The route logs an INFO line noting the conflict so
operators can tell when callers are double-specifying. The header
stays supported as a fallback for clients that can't set the body
field cleanly (curl one-liners, fixed-shape SDKs).

### Entry log shape change

The OAI request entry log's `has_schema=<bool>` field is replaced
with `schema_via=<source>`. Values:
- `response_format.json_schema` — body field, structured-outputs
- `response_format.json_object` — body field, permissive
- `x-aicodebox-json-schema` — header
- `none` — no schema constraint

### Tests

`tests/test_oai_schema.py` gains 7 new cases:
- `test_response_format_json_schema_drives_validation` — body field
  triggers the retry helper end-to-end.
- `test_response_format_json_object_forces_json` — permissive shape
  drives validation without rejecting any structure.
- `test_response_format_text_no_schema` — `text` is a no-op (default).
- `test_response_format_body_wins_over_header` — both set → body
  wins; verified by inspecting the spec passed into `run()`.
- `test_response_format_unknown_type_returns_400` — unknown `type`
  values rejected with a clear error.
- `test_response_format_json_schema_missing_inner_returns_400` —
  malformed nested shape rejected.
- `test_response_format_stream_incompatible_returns_400` — same
  guard as the header.

Total: 158 tests (151 from v0.8.3 + 7 new).

### Migration

None for new callers — fully additive. Stock OpenAI clients now
"just work" with schema enforcement out of the box.

Existing callers using the `x-aicodebox-json-schema` header keep
working unchanged. The previous **400** on
`response_format=json_object` is gone — callers that were silently
relying on that rejection to short-circuit a code path need to
update (it now triggers schema validation instead of erroring).

## v0.8.3 — 2026-06-19

Fix the version-reporting drift v0.8.2 (and every prior release)
shipped with: `aicodebox.__version__` reported `0.1.0` regardless of
the actual release tag, and the docker image only ever tagged
`:latest`. One canonical version source now; everything derives.

### What was wrong

Up to v0.8.2 inclusive:

- `pyproject.toml` `[project] version` was stuck at `0.1.0` (never
  bumped).
- `aicodebox/__init__.py` had `__version__ = "0.1.0"` hardcoded
  (also never bumped).
- `Makefile` tagged every build `psyb0t/aicodebox:latest` — no
  `vX.Y.Z` tag.

So a customer running v0.8.2 from docker saw
`aicodebox.__version__ == "0.1.0"` even though the released tag was
`v0.8.2`. The OAI `info.version` in any generated spec, the
`/healthz` payload, and any `--version` output would have lied
about what was actually running.

### The fix — single source of truth

- **`pyproject.toml` `[project] version`** is now THE canonical
  string. Bump that one line, everything else follows.
- **`aicodebox/__init__.py`** reads it at import time via
  `importlib.metadata.version("aicodebox")`. Falls back to
  `"0.0.0+source"` only if the package isn't installed (source
  checkout without `uv sync` — that fallback exists so the bug
  is OBVIOUS rather than silently reporting a stale number).
- **`Makefile`** derives the docker tag from `pyproject.toml` via
  `awk` and tags BOTH `psyb0t/aicodebox:vX.Y.Z` AND
  `psyb0t/aicodebox:latest` on every `make build`. New `make
  version` target prints what would be tagged. Override at build
  time via `VERSION=… make build` for one-offs.

### Release flow going forward

```bash
$EDITOR pyproject.toml      # bump version = "0.X.Y"
uv lock                     # refresh uv.lock with new project version
make version                # confirm derived tag matches
make build                  # tags :vX.Y.Z + :latest
docker run --rm --entrypoint python3 psyb0t/aicodebox:vX.Y.Z \
    -c "import aicodebox; print(aicodebox.__version__)"
                            # confirms runtime matches
```

Then the usual git commit + tag + push via `git-update.sh`.

### Migration

None. Anyone scripting against `aicodebox.__version__` was
already getting `"0.1.0"` regardless of what they pulled —
they'll now get the real version starting with v0.8.3. Strict
improvement.

## v0.8.2 — 2026-06-19

Backfill proper logging across the schema-mode code path so a future
operator can reconstruct exactly what happened from logs alone. No
behavior change.

### Logging additions

- **`adapters.base.parse_json_response`** — was completely silent.
  Now: DEBUG per candidate (which extraction strategy, length,
  sample, parse outcome, schema outcome), DEBUG on winning candidate
  with its length, INFO summary on "all candidates tried, none
  matched" with the first error. When a schema is provided but the
  `jsonschema` lib isn't importable, WARN that validation was
  skipped. Module gains its own logger (`adapters.base`).
- **`shared.runner.run_with_json_retry`** — was emitting only the
  per-retry INFO line. Now: INFO on entry (max retries, schema
  keys), DEBUG on each attempt outcome (exit code, parse error,
  usage keys), INFO/WARN per retry transition, WARN on
  attempt-crashed-mid-retry abort, INFO terminal summary
  (outcome=success|exhausted|crashed, attempts, retries,
  total usage).
- **`modes.api.oai.chat_completions`** — INFO entry log (model,
  stream flag, message count, schema/resume/no-tools presence
  flags). On schema-mode success: INFO with retries, attempts
  count, total usage, content length. On non-schema success: INFO
  with text length + usage. Header parse helpers
  (`_parse_int_header` / `_parse_dict_header` / `_parse_list_header`)
  WARN with the rejected value truncated before raising 400.

### Format

Uses the existing project logger (`shared.logging._JsonFormatter`).
JSON shape when `DEBUG=1` includes `ts/level/logger/func/line/file/
msg`. Plain `LEVEL logger: msg` text otherwise. No secrets, tokens,
full request bodies, or env dumps in any added call. Header values
truncated to ≤80 chars in the rejection warnings; raw stderr
truncated to 200 chars in the crash warnings (consistent with
existing log calls in the same files).

### Tests

All 151 existing tests still pass. No new test files — added
logging is best-effort observability, not functional contract.
Manually verified the JSON shape end-to-end with `DEBUG=1` against
`parse_json_response` (fenced-prose input) and confirmed `ts /
level / logger / func / line / file / msg` all present.

### Migration

None — internal observability improvement only. No public surface
changed.

## v0.8.1 — 2026-06-18

Three correctness fixes on the v0.8.0 schema-mode path: distinguish
agent crashes from validation failures (500 vs 422), sum token usage
across retry attempts so the bill is honest, and surface per-attempt
breakdown so callers can debug + bill per attempt. Plus regression
tests for streaming RunSpec plumbing that v0.7.0 shipped untested.

### Bug fix — agent crash in schema mode returns 500, not 422

In v0.8.0 a schema-mode request whose agent process exited non-zero
(crash, timeout, missing binary) returned **422** — the same code used
for "agent ran fine but the JSON it produced still doesn't match your
schema after 3 retries". That conflated two very different failure
sources: caller-side schema problems vs server-side process problems.
A client retrying on 422 (assuming "my schema is too strict") would
loop indefinitely on a real server crash.

Now:
- **422** — retries exhausted, agent's output still doesn't validate.
  Caller's schema or prompt is the root cause.
- **500** — agent process exited non-zero. Server-side problem.
  Detail includes the exit code + the first 200 chars of stderr.

The non-schema path is unchanged (it never inspected `exit_code` and
still returns 200 with whatever text the agent produced, matching
prior behavior).

### Bug fix — usage is summed across retries

In v0.8.0 the schema-mode response surfaced `result.usage` from the
FINAL attempt only. Every retry is its own paid LLM call; reporting
only the last attempt's tokens under-counted the actual provider bill.

`run_with_json_retry` now sums every numeric usage field — including
`input_tokens` / `output_tokens` / `total_tokens` / `cache_creation_*`
/ `cache_read_*` / anything else the adapter surfaces — across all
attempts. The summed total is written back to `result.usage` so
downstream payloads (`/run` response, OAI envelope) report the real
billable cost without needing to know retries happened. Non-numeric
fields (model id, request id, etc.) keep the first occurrence —
summing strings is meaningless.

### New — per-attempt breakdown

The retry helper now also populates `result.attempts`, a list of
per-attempt records:

```json
[
  {"index": 0, "usage": {"input_tokens": 100, "output_tokens": 20},
   "exitCode": 0, "parseError": "schema mismatch: n is string"},
  {"index": 1, "usage": {"input_tokens": 110, "output_tokens": 25},
   "exitCode": 0, "parseError": "schema mismatch: n is string"},
  {"index": 2, "usage": {"input_tokens": 120, "output_tokens": 30},
   "exitCode": 0, "parseError": null}
]
```

Surfaced as `attempts` on the `/run` response and as
`aicodebox_attempts` on the OAI envelope (vendor extension key — OAI
clients ignore unknown fields). Callers can render "retry 2/3 cost X
tokens", debug which retry failed which way, or bill per attempt.
Always present in schema mode; absent in non-schema mode.

### Tests

- `tests/test_usage_accumulation.py` (NEW) — 14 cases covering the
  `_accumulate_usage` helper (numeric sum, cache-token fields, none /
  empty handling, new-key inclusion, non-numeric first-wins, bool
  edge case, float sum, type-mismatch preservation) and
  `run_with_json_retry` end-to-end (success path with summed usage +
  3-entry attempts array, exhaustion with 4× sum + 4-entry array,
  crash mid-retry, single-entry array on no-retries-needed, missing
  per-attempt usage).
- `tests/test_oai_schema.py::test_schema_retry_succeeds` — extended
  to assert summed `usage` (210 / 50 / 260) and the
  `aicodebox_attempts` array in the OAI envelope.
- `tests/test_oai_schema.py::test_schema_agent_crash_returns_500` —
  asserts the new 500 with the exit code + stderr in `detail`.
- `tests/test_oai_schema.py::test_schema_failure_after_retries_returns_422`
  — extended to assert the actual retry count (initial + 3 retries =
  4 attempts, matching `JSON_RETRY_MAX = 3`).
- `tests/test_oai_schema.py::test_stream_plumbs_runspec_headers` —
  new regression catch: verifies the streaming path's `_stream_response`
  threads `extra_args` / `no_tools` / `tools_allowlist` /
  `timeout_seconds` / `resume` from headers all the way into the
  `RunSpec` built inside the async generator. v0.7.0 added these
  kwargs but never tested them end-to-end.

### Migration

None — strict improvement. Clients that read `usage` get the real
total now (previously under-counted). Clients that need per-attempt
detail read `attempts` (`/run`) or `aicodebox_attempts` (OAI). Clients
catching 5xx for "server problem, maybe retry" already do the right
thing. Clients with a specific 422 handler should narrow it to
"schema validation failed" and add a 500 handler for "agent crashed".

## v0.8.0 — 2026-06-18

Wire the schema validation + self-correction path into
`/openai/v1/chat/completions` and make `parse_json_response` tolerant of
LLMs that wrap JSON in fences mid-prose. v0.7.0 plumbed
`x-aicodebox-json-schema` through to the adapter but ignored
`result.parsed` / `result.parse_error` — the route returned the raw text
into `message.content` with no validation. This release closes that gap
and reserves the retry budget for actual structural failures.

### Schema validation on `/openai/v1/chat/completions`

When `x-aicodebox-json-schema` is set, the route now runs the same
self-correction path `/run` uses (up to 3 re-prompts on parse /
validation failure). On success `message.content` carries the canonical
re-serialized JSON — no fences, no surrounding prose, regardless of how
the LLM originally formatted it. On exhaustion the route returns
**422** with the validation error in `detail`. Setting `stream=true`
together with the schema header returns **400** — schema validation
requires the complete response and there's no clean way to recover from
a mid-stream parse failure over the SSE wire.

### Smarter JSON extraction in `adapters.base.parse_json_response`

`parse_json_response` now tries multiple extraction strategies in order
before declaring a response invalid:

1. Clean JSON — caller already returned just JSON.
2. Edge-fences stripped — `` ```json\n{...}\n``` `` at the boundaries.
3. Mid-prose ``` fenced blocks — LAST block first (LLMs that emit
   prose-then-answer put the canonical value in the trailing fence).
4. Balanced-brace extraction — first complete `{...}` or `[...]`
   substring, with proper string-literal + escape handling so braces
   inside JSON strings don't throw off the depth counter.

When a schema is provided, the loop prefers candidates that BOTH parse
AND schema-validate. The retry budget is therefore reserved for the
"agent emitted JSON with the wrong structure" case — pure fencing /
chatter issues are absorbed here without a round trip.

Benefits `/run` callers too (same shared helper). New extractor in
`adapters/base.py`; the public surface (`parse_json_response`,
`strip_json_fences`) is unchanged. Private helpers `_json_candidates`
and `_balanced_extract` exposed for tests.

### Refactor

- Move `_retry_prompt` + `_run_json_with_retry` out of
  `modes/api/server.py` into `shared/runner.py` as `_json_retry_prompt`
  + `run_with_json_retry`. Both `/run` and `/openai/v1/chat/completions`
  call it now. `JSON_RETRY_MAX = 3` lives next to it.

### Tests

- `tests/test_json_extraction.py` — 15 cases covering clean JSON, edge
  fences, mid-prose fenced blocks (single, multiple, last-wins), brace
  extraction with strings + escapes + nesting, schema-aware candidate
  selection.
- `tests/test_oai_schema.py` — 7 TestClient-driven end-to-end cases:
  schema success (canonical content), retry success, exhaustion → 422,
  `stream=true` + schema → 400, other-header plumbing,
  malformed-header 400.
- `tests/test_api_run_response.py` — patcher updated to also intercept
  `shared.runner.run` (call site moved during the refactor).

### Migration

None — additive. v0.7.0 callers that set `x-aicodebox-json-schema` and
got back unvalidated text in `message.content` now get either canonical
JSON (success) or a 422 (validation failure after retries). Clients
that were silently accepting malformed JSON should add a 422 handler.

## v0.7.0 — 2026-06-07

Expose the remaining RunSpec knobs on `/openai/v1/chat/completions` so OAI
clients no longer have to drop down to `/run` for schema-validated output,
session resumes, or tool-allowlist control.

- New request headers on `/openai/v1/chat/completions`:
  - `x-aicodebox-json-schema` — JSON object; schema-validates the agent's
    final assistant turn and flips the run to `output_format=json-verbose`
    so the adapter event stream is available end-to-end (mirrors `/run`'s
    `_derive_output_format`).
  - `x-aicodebox-resume` — string; resumes a specific adapter session id.
  - `x-aicodebox-extra-args` — JSON array OR comma-separated string;
    appended to the adapter's CLI invocation.
  - `x-aicodebox-timeout-seconds` — integer; per-run timeout.
  - `x-aicodebox-tools-allowlist` — JSON array OR comma-separated string;
    restricts which adapter tools the run may use.
  - `x-aicodebox-no-tools` — `1` / `true` / `yes`; disables the adapter's
    tool surface entirely.
- Malformed header values surface as 400 with the offending header name
  in the detail; parsing helpers (`_parse_bool_header`, `_parse_int_header`,
  `_parse_dict_header`, `_parse_list_header`) live in `aicodebox/modes/api/oai.py`.
- Body-level 400s on `tools` / `tool_choice` / `response_format=json_object`
  are unchanged — those are distinct OAI-protocol concerns from the new
  `tools_allowlist` / `no_tools` / `json_schema` RunSpec knobs.
- Repo: add `.github/FUNDING.yml` for GitHub Sponsors / Monero links.

No breaking changes — all new headers default to off, existing requests
keep their prior shape.

## v0.6.0 — 2026-05-23

Collapse v0.5.0's two-flag matrix on `/run`. `jsonSchema` is now the only
dial that decides response richness.

- **Breaking.** `/run` request model no longer accepts `verbose`. Pydantic
  silently drops it (`extra=ignore`), so stale `verbose=true` callers get
  the lean text response without a 422.
- `/run` response shape is fully determined by `jsonSchema`:
  - no `jsonSchema` → `{runId, workspace, exitCode, text}` (lean)
  - `jsonSchema` set → `{runId, workspace, exitCode, text, json, events,
    sessionId, usage}` (full); on schema-validation failure after 3
    retries, `json` is replaced by `parseError` + `jsonRetries`.
- Want events without strict validation? Pass `"jsonSchema": {"type":
  "object"}` — permissive, just forces JSON output.

Migration:
- drop `verbose=true`; if you wanted events / sessionId / usage, set
  `jsonSchema` (use `{"type":"object"}` for permissive).
- schema-set callers now also receive `text` + `events` + `sessionId` +
  `usage` alongside `json`.
- SDK regen recommended.

## v0.5.0 — 2026-05-23

Split LLM output style and response richness into two orthogonal request
flags on `/run`.

- **Breaking.** Replace v0.4.0's `outputFormat` enum with two booleans:
  - `jsonSchema` (dict | null) — agent runs in JSON mode, response carries
    `json` field. 3-retry self-correction on parse / schema failure.
  - `verbose` (bool) — response includes `events` + `sessionId` + `usage`
    alongside `text`.
- `jsonSchema` + `verbose=true` composes — verbose surface plus `json`
  (or `parseError` + `jsonRetries` on failure).
- **Breaking.** Field rename: `parsed` → `json`. SDK regen recommended.

## v0.4.0 — 2026-05-23

Restructure `/run`'s response payload around an explicit `outputFormat`
dial and add JSON self-correction.

- **Breaking.** `/run` no longer ships `raw_stdout` / `raw_stderr` by
  default. Payload shape is now strictly determined by `outputFormat`:
  - `text` → `{..., text}`
  - `json` → `{..., parsed}` on success; `{..., text, parseError,
    jsonRetries}` on retry exhaustion.
  - `json-verbose` → `{..., events}`.
- Always-when-populated: `sessionId`, `usage`. Opt-in via
  `includeRaw=true`: `stdout` + `stderr`. Auto-included on
  `exitCode != 0`: `stderr`.
- JSON mode now self-corrects: failed JSON decode / schema validation
  triggers up to 3 retries where the agent is re-prompted with its prior
  bad output and the specific error. `jsonRetries` reports the count.
- `AgentAdapter` gains `parse_events(stdout, req)` — invoked only in
  `json-verbose` mode. Default returns `[]`; adapters emitting structured
  streams override to JSON-decode each line.

Migration: callers reading `result.stdout` / `result.stderr` must opt
into `includeRaw` or migrate to `result.text` / `result.parsed` /
`result.events`. JSON callers reading raw text on success must move to
`parsed`. SDK regen recommended.

## v0.3.0 — 2026-05-23

Real OAI streaming on `/openai/v1/chat/completions` — replaces the
previous single-chunk fake-stream.

- New `StreamEvent` + `AgentAdapter.parse_stream_event` — typed per-line
  adapter hook for structured streaming.
- `shared.runner.run_stream` — async generator over the agent's stdout.
  Default behaviour: one text delta per line; adapters override
  `parse_stream_event` to decode their native event stream (json-verbose,
  etc.).
- `oai.py _stream_response` emits one `chat.completion.chunk` per delta
  event in real time. Subprocess is killed on client disconnect.
- `oai.py` reads usage token counts through an alias-aware helper
  (`input_tokens` / `inputTokens` / `input` — same for output) so
  adapters don't need to dual-write the key shape.

No breaking changes — adapters without a custom `parse_stream_event` get
the default line-per-delta behaviour automatically.

## v0.2.1 — 2026-05-21

Require an explicit model list for API mode; remove the silent
adapter-name fallback.

- **Breaking.** API mode refuses to boot if neither
  `AICODEBOX_AVAILABLE_MODELS` nor `adapter.available_models` declares
  anything. Previously the harness fell back to `[adapter.name]` (e.g.
  `["pi"]`), which is a binary name and not a valid model id.
- `/v1/models` reflects the configured list verbatim — no adapter-name
  fallback.
- Telegram `/model` and `/effort` pickers degrade gracefully on empty
  list (reply with a "set this env var" message; bot keeps running).
- Cron / MCP / passthrough are unaffected — they forward the caller's
  model string to the harness, which errors directly on bad model ids.
- `shared/choices.py` is the single source of truth for the list.

Migration: API-mode containers that didn't set
`AICODEBOX_AVAILABLE_MODELS` used to boot and serve `/v1/models` with the
bogus fallback. Now they refuse to start. Set the env var
(comma-separated) with the model ids your provider actually serves.

## v0.2.0 — 2026-05-21

Env-var rename to the `<MODE>_MODE` convention + standalone MCP mode.

- **Breaking.** Every mode flag and knob follows
  `<MODE>_MODE` / `<MODE>_MODE_<KNOB>` now. Every consumer setting
  `AICODEBOX_MODE_API`, `AICODEBOX_TELEGRAM_BOT_TOKEN`,
  `AICODEBOX_MODE_CRON_FILE`, etc., must rename to the new shape. No
  backwards-compat shim.
- MCP is independent of API / Telegram / Cron and can coexist (sidecar
  in non-API modes, `/mcp` mount inside API).
- Separate bearer token per surface (`API_MODE_TOKEN` vs
  `MCP_MODE_TOKEN`), no fallback between them.

## v0.1.3 — 2026-05-20

Documentation fix.

- Correct mode-combination claims in `README.md` (some combinations
  previously listed as supported were not).

## v0.1.2 — 2026-05-20

Build fixes.

- Fix arm64 build path.
- Use `uv`'s system install flow inside the image.

## v0.1.1 — 2026-05-19

Tooling + supply-chain hardening.

- Switch Python dependency management from pip / requirements files to
  `uv` with a lockfile.
- Pin every base / tool image by `@sha256:` digest.

## v0.1.0 — 2026-05-19

Initial release — agent-agnostic foundation image. Provides the
`AgentAdapter` contract, the `/run` synchronous + asynchronous run path,
the `/openai/v1` chat-completions translator, Telegram bot mode, cron
mode, and MCP mode, all selected at runtime via env-var flags. Concrete
adapters (claude-code, pi, codex, …) ship as downstream images that
subclass `AgentAdapter` and set `AICODEBOX_ADAPTER`.
