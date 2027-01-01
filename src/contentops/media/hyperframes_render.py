"""Controlled HyperFrames render adapter (pinned 0.10.84, fail closed).

Founder decision 2026-12-31: HyperFrames 0.10.84 becomes a first-class motion
engine, but it is only ever executed through this adapter — never bare
``npx hyperframes render``. The adapter resolves the repository-local pinned
CLI from :mod:`contentops.media.hyperframes_runtime`, re-verifies the
installed version on every call, renders to an atomic candidate file,
validates the produced MP4 with ffprobe, then atomically promotes the
candidate. Every success writes a receipt that is explicitly
``production_ready: false`` and ``publish_authorized: false``; a human review
is still required before any production claim.

Everything is pure Python standard library plus the repository's
``scripts/process_utils`` subprocess layer (no new dependencies).
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from contentops.media.hyperframes_runtime import (
    PACKAGE_DIR,
    VERSION,
    cli_script,
    verify_installed_version,
)

SCHEMA = "contentops.hyperframes-render/v1"
BACKEND = "hyperframes"
QUALITIES = ("draft", "looks", "delivery")
MIN_CANDIDATE_BYTES = 10000
DEFAULT_TIMEOUT_S = 600.0
CHECK_TIMEOUT_S = 120.0


def _chrome_executable() -> str | None:
    """Resolve an installed Chrome binary so render never downloads a browser."""
    configured = os.environ.get("HYPERFRAMES_BROWSER_PATH") or os.environ.get(
        "CONTENTOPS_HYPERFRAMES_CHROME"
    )
    candidates = [configured] if configured else []
    candidates.extend([
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    ])
    for name in ("chrome", "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "msedge"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    for item in candidates:
        if item and Path(item).is_file():
            return str(Path(item).resolve())
    return None


def _subprocess_env() -> dict[str, str]:
    env = dict(os.environ)
    env["HYPERFRAMES_TELEMETRY"] = "0"
    env["DO_NOT_TRACK"] = "1"
    env["HYPERFRAMES_RENDER_LOCK"] = "off"
    chrome = _chrome_executable()
    if chrome:
        env["HYPERFRAMES_BROWSER_PATH"] = chrome
    return env


def _checked_env() -> dict[str, str]:
    env = _subprocess_env()
    if not env.get("HYPERFRAMES_BROWSER_PATH"):
        raise RenderError(
            "HYPERFRAMES_CHROME_NOT_FOUND",
            "no installed Chrome/Chromium/Edge binary found; set HYPERFRAMES_BROWSER_PATH "
            "to an existing browser (auto-download is forbidden)",
        )
    return env

_SCRIPTS_DIR = Path(__file__).resolve().parents[3] / "scripts"


class RenderError(RuntimeError):
    """A controlled render refused to run or failed validation."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"[{code}] {detail}")
        self.code = code
        self.detail = detail


def _runner() -> Callable[..., Any]:
    """Default runner: the repository's hidden subprocess layer."""
    if str(_SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(_SCRIPTS_DIR))
    from process_utils import hidden_run  # noqa: E402  (scripts/ import pattern)

    return hidden_run


def _node() -> str:
    return shutil.which("node") or "node"


def _ffprobe() -> str:
    return shutil.which("ffprobe") or "ffprobe"


def _atomic_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, delete=False, suffix=".tmp"
    )
    try:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.flush()
        os.fsync(handle.fileno())
        handle.close()
        os.replace(handle.name, path)
    except BaseException:
        handle.close()
        try:
            os.unlink(handle.name)
        except OSError:
            pass
        raise


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _rel(path: Path, repo_root: Path) -> str:
    """Logical path: repo-relative when inside the repo, else the file name."""
    try:
        return path.resolve().relative_to(repo_root).as_posix()
    except ValueError:
        return path.name


def _validate_composition_dir(composition_dir: Path, composition: str | None) -> Path:
    if not composition_dir.is_dir():
        raise RenderError(
            "HYPERFRAMES_COMPOSITION_DIR_MISSING", str(composition_dir)
        )
    comp_resolved = composition_dir.resolve()
    target = (comp_resolved / (composition or "index.html")).resolve()
    if not target.is_relative_to(comp_resolved):
        raise RenderError("HYPERFRAMES_COMPOSITION_PATH_ESCAPE", str(composition))
    if not target.is_file():
        name = composition or "index.html"
        raise RenderError(
            "HYPERFRAMES_COMPOSITION_ENTRY_MISSING",
            f"{name} not found inside {composition_dir}",
        )
    return composition_dir


def _validate_output(output_mp4: Path, *, allow_final: bool = False) -> Path:
    """Refuse non-MP4 outputs and any output path inside a ``final/`` directory.

    ADR-031: only the unified producer promotes into ``final/`` under the
    project transaction lock. The standalone renderer never writes there; the
    historical ``allow_final`` parameter is kept for call-signature stability
    but is ignored — ``True`` is refused exactly like ``False``.
    """
    del allow_final  # retained for signature compatibility; final/ is always refused
    output_mp4 = Path(output_mp4)
    if output_mp4.suffix.lower() != ".mp4":
        raise RenderError(
            "HYPERFRAMES_OUTPUT_MP4_REQUIRED", f"{output_mp4} must end in .mp4"
        )
    resolved = output_mp4.resolve()
    if "final" in resolved.parts:
        raise RenderError(
            "HYPERFRAMES_FINAL_PATH_FORBIDDEN",
            "standalone rendering never writes into final/; the unified producer "
            "is the only path that promotes a final video",
        )
    return output_mp4


def _validate_args(fps: int, quality: str) -> None:
    if isinstance(fps, bool) or not isinstance(fps, int) or not 1 <= fps <= 240:
        raise RenderError(
            "HYPERFRAMES_FPS_INVALID",
            f"fps must be an integer in 1..240, got {fps!r}",
        )
    if quality not in QUALITIES:
        raise RenderError(
            "HYPERFRAMES_QUALITY_INVALID",
            f"quality must be one of {', '.join(QUALITIES)}, got {quality!r}",
        )


def composition_inputs_sha256(composition_dir: Path) -> str:
    """Canonical sha256 over sorted relative-path/file-digest pairs.

    Covers ``.html``/``.js``/``.mjs``/``.css``/``.json`` files inside the
    composition directory (recursive), so any edit to the composition changes
    the receipt fingerprint.
    """
    rows: list[list[str]] = []
    for path in sorted(composition_dir.rglob("*")):
        if path.is_file() and path.suffix.lower() in {".html", ".js", ".mjs", ".css", ".json"}:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            rows.append([path.relative_to(composition_dir).as_posix(), digest])
    payload = json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def run_check(composition_dir: Path, *, repo_root: Path | None = None,
              runner: Callable[..., Any] | None = None) -> dict:
    """Run the pinned CLI's ``check`` gate on a composition directory.

    Returns ``{"state": "OK", ...}`` when the CLI exits 0 and
    ``{"state": "BLOCKED", ...}`` on a non-zero exit; pre-flight failures
    (missing runtime, bad version, missing directory) raise :class:`RenderError`.
    """
    root = Path(repo_root).resolve() if repo_root is not None else None
    version = verify_installed_version(root)
    cli = cli_script(root)
    composition_dir = Path(composition_dir)
    if not composition_dir.is_dir():
        raise RenderError(
            "HYPERFRAMES_COMPOSITION_DIR_MISSING", str(composition_dir)
        )
    run = runner or _runner()
    argv = [_node(), str(cli), "check", str(composition_dir), "--json"]
    result = run(argv, timeout=CHECK_TIMEOUT_S, env=_checked_env())
    stdout = str(result.stdout or "")
    try:
        report = json.loads(stdout) if stdout.strip() else None
    except ValueError:
        report = None
    state = "OK" if result.returncode == 0 else "BLOCKED"
    return {
        "schema": SCHEMA,
        "check": "hyperframes-check",
        "backend": BACKEND,
        "version": version,
        "state": state,
        "returncode": result.returncode,
        "argv_summary": argv,
        "report": report,
        "output_tail": (stdout + "\n" + str(result.stderr or "")).strip()[-4000:],
        "production_ready": False,
        "publish_authorized": False,
    }


def render_composition(
    composition_dir: Path,
    output_mp4: Path,
    *,
    repo_root: Path | None = None,
    fps: int = 30,
    quality: str = "looks",
    start: float | None = None,
    end: float | None = None,
    workers: int | None = 1,
    strict: bool = True,
    receipt_path: Path | None = None,
    runner: Callable[..., Any] | None = None,
    composition: str | None = None,
    allow_final: bool = False,
    timeout: float = DEFAULT_TIMEOUT_S,
) -> dict:
    """Render a composition through the pinned local CLI, fail closed.

    Hard contract:

    - the installed runtime must be exactly the pinned version;
    - ``composition_dir`` must exist and contain ``index.html`` (or the
      explicit ``composition`` file inside it);
    - ``quality`` is restricted to draft/looks/delivery, ``fps`` to 1..240;
    - argv always includes ``--no-best-effort``, ``-f <fps>`` and
      ``-q <quality>``, plus ``--strict`` when ``strict=True`` and
      ``--start``/``--end`` when given (animatic / partial-shot preview);
    - the browser is the system-resolved Chrome; auto-download never runs
      (``CONTENTOPS_HYPERFRAMES_CHROME`` is passed through when set);
    - output is written to ``<name>.candidate-<pid>.mp4`` first, checked for
      size and ffprobe-decoded video facts, and only then promoted with
      ``os.replace``; a failure keeps a ``.failed-`` candidate for diagnosis
      and never overwrites an existing output;
    - writes into any ``final/`` directory are always refused (ADR-031): only
      the unified producer promotes a final video under the transaction lock.
      ``allow_final`` is accepted for call compatibility and has no effect.
    """
    started = _now()
    root = Path(repo_root).resolve() if repo_root is not None else None
    version = verify_installed_version(root)
    cli = cli_script(root)
    composition_dir = _validate_composition_dir(Path(composition_dir), composition)
    output_mp4 = _validate_output(Path(output_mp4), allow_final=allow_final)
    _validate_args(fps, quality)
    inputs_sha = composition_inputs_sha256(composition_dir)

    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    candidate = output_mp4.parent / f"{output_mp4.stem}.candidate-{os.getpid()}.mp4"
    failed = output_mp4.parent / f"{output_mp4.stem}.failed-{os.getpid()}.mp4"

    run = runner or _runner()
    argv = [
        _node(), str(cli), "render", str(composition_dir),
        "--no-best-effort",
        "--no-wait",
        "-f", str(fps),
        "-q", quality,
    ]
    if strict:
        argv.append("--strict")
    if start is not None:
        argv += ["--start", str(start)]
    if end is not None:
        argv += ["--end", str(end)]
    if workers is not None:
        argv += ["-w", str(workers)]
    argv += ["-o", str(candidate)]

    env = _checked_env()

    def _fail(code: str, detail: str) -> RenderError:
        if candidate.exists():
            try:
                if failed.exists():
                    failed.unlink()
                os.replace(candidate, failed)
            except OSError:
                pass
        return RenderError(code, detail)

    try:
        result = run(argv, timeout=timeout, env=env)
    except RenderError:
        raise
    except Exception as exc:  # noqa: BLE001 - runner failures stay diagnosable
        raise _fail("HYPERFRAMES_RENDER_RUN_FAILED", repr(exc)) from exc
    finished = _now()
    if result.returncode != 0:
        raise _fail(
            "HYPERFRAMES_RENDER_FAILED",
            f"exit {result.returncode}: {str(result.stderr or result.stdout or '')[-2000:]}",
        )
    if not candidate.exists() or candidate.stat().st_size <= MIN_CANDIDATE_BYTES:
        raise _fail(
            "HYPERFRAMES_RENDER_OUTPUT_INVALID",
            f"candidate missing or not larger than {MIN_CANDIDATE_BYTES} bytes",
        )
    try:
        probe = _probe_candidate(candidate, run=run)
        os.replace(candidate, output_mp4)
    except RenderError as exc:
        raise _fail(exc.code, exc.detail) from exc
    except OSError as exc:
        raise _fail("HYPERFRAMES_PROMOTE_FAILED", str(exc)) from exc

    receipt: dict[str, Any] = {
        "schema": SCHEMA,
        "backend": BACKEND,
        "version": version,
        "input_dir": _rel(composition_dir, root) if root else composition_dir.name,
        "composition_inputs_sha256": inputs_sha,
        "output": _rel(output_mp4, root) if root else output_mp4.name,
        "output_sha256": hashlib.sha256(output_mp4.read_bytes()).hexdigest(),
        "duration_s": probe["duration_s"],
        "width": probe["width"],
        "height": probe["height"],
        "fps": fps,
        "quality": quality,
        "strict": strict,
        "workers": workers,
        "start_s": start,
        "end_s": end,
        "argv_summary": _argv_summary(argv, root),
        "started_at": started,
        "finished_at": finished,
        "returncode": result.returncode,
        "production_ready": False,
        "publish_authorized": False,
        "human_review": "PENDING_HUMAN_REVIEW",
    }
    if receipt_path is not None:
        _atomic_json(Path(receipt_path), receipt)
    return receipt


def _argv_summary(argv: list[str], root: Path | None) -> list[str]:
    """argv with repo-local absolute paths relativized; never contains env."""
    summary: list[str] = []
    for item in argv:
        if root and ("/" in item or "\\" in item):
            try:
                summary.append(Path(item).resolve().relative_to(root).as_posix())
                continue
            except (ValueError, OSError):
                pass
        summary.append(Path(item).name if Path(item).is_absolute() else item)
    return summary


def _probe_candidate(candidate: Path, *, run: Callable[..., Any]) -> dict:
    argv = [
        _ffprobe(), "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(candidate),
    ]
    result = run(argv, timeout=120)
    if result.returncode != 0:
        raise RenderError(
            "HYPERFRAMES_FFPROBE_FAILED",
            f"ffprobe exit {result.returncode}: {str(result.stderr or '')[-1000:]}",
        )
    try:
        data = json.loads(str(result.stdout or "{}"))
    except ValueError as exc:
        raise RenderError("HYPERFRAMES_FFPROBE_UNREADABLE", repr(exc)) from exc
    streams = [row for row in (data.get("streams") or [])
               if row.get("codec_type") == "video"]
    if len(streams) != 1:
        raise RenderError(
            "HYPERFRAMES_VIDEO_STREAM_REQUIRED",
            f"expected exactly one video stream, found {len(streams)}",
        )
    video = streams[0]
    width = int(video.get("width") or 0)
    height = int(video.get("height") or 0)
    duration = float((data.get("format") or {}).get("duration") or 0.0)
    if width <= 0 or height <= 0 or duration <= 0.0:
        raise RenderError(
            "HYPERFRAMES_PROBE_FACTS_INVALID",
            f"width={width} height={height} duration={duration}",
        )
    return {"width": width, "height": height, "duration_s": round(duration, 3)}
