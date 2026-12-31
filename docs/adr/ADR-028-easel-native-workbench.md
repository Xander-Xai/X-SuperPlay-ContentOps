# ADR-028: Use upstream Easel v0.3.0 native workbench directly (workbench role, not render engine, not a self-built replacement)

Status: **Accepted — Owner directive, 2026-12-31**
Date: 2026-12-31
Issues: [#251](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/251), [#173](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/173)
Refines: ADR-016 (host role only; ADR-016 read-only guarded host is kept separate), ADR-022 (workbench candidate boundary).

## Context

Our earlier wrappers made Easel look like a non-functional shell: `scripts/easel_host.py` serves a deliberately read-only guarded host (`--offline-tasks-only` writes offline markdown drafts and makes no model/agent call), while the Owner's actual goal is a mature, agent-driven workbench similar to Easel. An initial port attempt started writing a custom replacement FastAPI backend — the Owner explicitly rejected self-building one.

On 2026-12-31 the Owner directed:
- **Easel is only our workbench / workbench reference, not our render engine** (ADR-026);
- **use the mature upstream Easel 3.0 workbench directly — do not self-build a workbench**;
- the workbench agent kernel may be **OpenClaw or OpenCode** (whichever works reliably on this machine; OpenClaw allowed and can be switched back).

## Decision

### D1 — Run upstream native `web/app.py` unmodified on loopback

We run pinned upstream Easel v0.3.0 (`bb3c8ff0463f36c202454d74171682ba6e470cb1`, Apache-2.0) from `.runtime/easel-v030/` (`web/app.py` with its native `web/frontend/dist` React UI, native `/api/chat/stream` SSE and native `easel/harnesses`):
- `scripts/easel_workbench.py` is a **thin launcher only** (no custom routes, no custom chat loop, no replacement frontend): refuses non-loopback `--host` (`127.0.0.1`/`localhost` only — never upstream `__main__`'s `0.0.0.0`), sets cwd/`sys.path` to the pinned runtime root, loads upstream `web.app` and calls `uvicorn.run`.
- Minimum Web Python dependency `sse-starlette` per upstream `pyproject.toml` (`>=2.1,<4`, installed `3.8.0`). **No local offline model packages** (`faster-whisper`, `kokoro`, `torch`) are installed.
- Upstream source bytes inside `.runtime/easel-v030` are not modified; AGPL `skills/builtin/gzh-design` is never copied into ContentOps tracked code.

### D2 — Agent kernel: switchable via native settings; OpenCode ACP verified, OpenClaw supported

- Default launch `--runtime auto` does **not** export `EASEL_AGENT_RUNTIME` (upstream locks runtime switching when that env var is set). Operators can switch kernels in the native Settings UI via native `/api/settings/harness`.
- **OpenCode ACP (`opencode acp`, ACP v1)** is verified working live on this host (receipts recorded in `research/easel-native-workbench-verification-2026-12-31.md`: native switch returned `locked=false`; a minimal chat turn completed in 17.39 s with `status="done"`, `clean_end=true`, `text="OK"`; a tool-use turn executed `python -c "print(123+456)"` via native `bash` tool and returned `579` in 16.49 s).
- **OpenClaw** (`OpenClaw 2026.10.5` installed) is also selectable via native settings once its gateway daemon is running (at verification time its gateway daemon was not running, so `/api/status` reported `gateway=false`).

### D3 — Relationship to guarded read-only host and human gates

ADR-016 D2 and `scripts/easel_host.py` remain unchanged for anyone using the **guarded read-only** host surface. This ADR authorizes a separate local loopback launch path for the **native** Easel workbench as our operator workbench. Running upstream's native UI locally does not grant ContentOps publication authority: ContentOps production still passes its own gates, `human-review.json` is never written by an agent tool, and platform publication on every track remains human-only (`MANUAL_ONLY`).

## Consequences

- The team gets the mature Easel workbench UI, SSE chat, tool permissions and skills immediately rather than maintaining a parallel self-built workbench backend.
- Driving ContentOps' corrected HyperFrames master video chain from inside the workbench is done through explicit workspace/agent command contracts pointing at ContentOps governed CLI entry points (`scripts/make_content.py` / v2 entry), not by letting the agent call random render CLIs.
- Risks and next steps (documented honestly): upstream native `web/app.py` includes its own publish/settings routes inside `.runtime`; publishing from it is not authorized and remains human-only on platforms. Full end-to-end production execution initiated from inside the workbench chat is a follow-up verification slice (`NOT_RUN` until executed with receipts).
