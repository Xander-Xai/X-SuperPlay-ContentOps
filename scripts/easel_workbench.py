#!/usr/bin/env python3
"""Launch the pinned upstream Easel v0.3.0 native workbench on loopback.

Founder decision (2026-12-31):
- Easel is our workbench (and its reference), **not** a video render engine.
- Use the upstream native workbench directly (`web/app.py` + React `dist` +
  `easel/harnesses`); we do not self-build a replacement workbench backend/UI.

What this thin launcher does (and ONLY this):
1. Refuses to bind anything other than ``127.0.0.1`` / ``localhost`` (upstream
   ``web/app.py`` ``__main__`` binds ``0.0.0.0``; we never run that block).
2. Sets ``cwd`` and ``sys.path`` to the pinned runtime root so upstream's
   ``.env`` / ``sessions`` / ``outputs`` stay inside ``.runtime/easel-v030``.
3. Loads the unmodified upstream FastAPI ``app`` and runs uvicorn on it.

By default ``--runtime auto`` does not set ``EASEL_AGENT_RUNTIME`` in the
environment, because upstream locks the agent runtime from UI switching when
that env var is present. Use ``--runtime openclaw|opencode`` to pin it explicitly.

Usage:
    python scripts/easel_workbench.py status
    python scripts/easel_workbench.py serve --port 7864 --runtime auto
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PORT = 7864
LOOPBACK_HOSTS = ("127.0.0.1", "localhost")
RUNTIME_CHOICES = ("auto", "openclaw", "opencode", "codex")


class WorkbenchConfigError(ValueError):
    """Invalid launch configuration (e.g. non-loopback bind host)."""


def default_easel_root() -> Path:
    return ROOT / ".runtime" / "easel-v030"


def inspect_environment(easel_root: Path | None = None) -> dict[str, Any]:
    root = Path(easel_root) if easel_root is not None else default_easel_root()
    web_app = root / "web" / "app.py"
    dist_index = root / "web" / "frontend" / "dist" / "index.html"
    modules = {name: importlib.util.find_spec(name) is not None
               for name in ("fastapi", "uvicorn", "pydantic", "sse_starlette")}
    cli = {name: shutil.which(name) is not None for name in ("openclaw", "opencode")}
    ready = (web_app.is_file() and dist_index.is_file()
             and all(modules.values()) and any(cli.values()))
    return {
        "ready": ready,
        "easel_runtime_dir": ".runtime/easel-v030" if root == default_easel_root() else root.name,
        "web_app_present": web_app.is_file(),
        "frontend_dist_present": dist_index.is_file(),
        "python_modules": modules,
        "cli_available": cli,
    }


def _load_upstream_app(easel_root: Path) -> Any:
    root = Path(easel_root).resolve()
    os.chdir(root)
    for entry in (str(root), str(root / "scripts")):
        if entry not in sys.path:
            sys.path.insert(0, entry)
    spec = importlib.util.spec_from_file_location("web.app", root / "web" / "app.py")
    if spec is None or spec.loader is None:
        raise WorkbenchConfigError(f"cannot load upstream web/app.py in {root.name}")
    module = importlib.util.module_from_spec(spec)
    sys.modules["web.app"] = module
    spec.loader.exec_module(module)
    return module.app


def _launch_uvicorn(app: Any, host: str, port: int) -> None:
    import uvicorn
    uvicorn.run(app, host=host, port=port, log_level="info")


def serve(*, port: int = DEFAULT_PORT, host: str = "127.0.0.1",
          runtime: str = "auto", easel_root: Path | None = None) -> None:
    if host not in LOOPBACK_HOSTS:
        raise WorkbenchConfigError(
            f"non-loopback host {host!r} refused; bind only 127.0.0.1 or localhost"
        )
    if runtime not in RUNTIME_CHOICES:
        raise WorkbenchConfigError(f"runtime must be one of {RUNTIME_CHOICES}")
    if not isinstance(port, int) or not 1024 <= port <= 65535:
        raise WorkbenchConfigError(f"port must be in 1024..65535, got {port!r}")
    root = Path(easel_root) if easel_root is not None else default_easel_root()
    if not (root / "web" / "app.py").is_file():
        raise WorkbenchConfigError(f"pinned runtime missing web/app.py under {root.name}")

    previous_env = os.environ.get("EASEL_AGENT_RUNTIME")
    previous_port = os.environ.get("EASEL_PORT")
    previous_cwd = os.getcwd()
    try:
        if runtime == "auto":
            os.environ.pop("EASEL_AGENT_RUNTIME", None)
        else:
            os.environ["EASEL_AGENT_RUNTIME"] = runtime
        os.environ["EASEL_PORT"] = str(port)
        app = _load_upstream_app(root)
        print(f"Easel native workbench on http://127.0.0.1:{port} (runtime={runtime})")
        _launch_uvicorn(app, "127.0.0.1", port)
    finally:
        os.chdir(previous_cwd)
        if previous_env is None:
            os.environ.pop("EASEL_AGENT_RUNTIME", None)
        else:
            os.environ["EASEL_AGENT_RUNTIME"] = previous_env
        if previous_port is None:
            os.environ.pop("EASEL_PORT", None)
        else:
            os.environ["EASEL_PORT"] = previous_port


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p_status = sub.add_parser("status", help="report native workbench readiness")
    p_status.add_argument("--easel-root", default=None)
    p_serve = sub.add_parser("serve", help="serve native workbench on loopback")
    p_serve.add_argument("--port", type=int, default=DEFAULT_PORT)
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--runtime", choices=RUNTIME_CHOICES, default="auto")
    p_serve.add_argument("--easel-root", default=None)
    args = parser.parse_args(argv)

    try:
        if args.command == "status":
            info = inspect_environment(Path(args.easel_root) if args.easel_root else None)
            print(json.dumps(info, ensure_ascii=False, indent=2))
            return 0 if info["ready"] else 2
        serve(port=args.port, host=args.host, runtime=args.runtime,
              easel_root=Path(args.easel_root) if args.easel_root else None)
        return 0
    except WorkbenchConfigError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
