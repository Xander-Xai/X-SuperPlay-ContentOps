"""Shared helpers for storage adapters.

Each adapter shells out to the tool that owns its platform. These helpers keep
the subprocess boundary, binary resolution and digest code in one place so the
Windows no-popup policy and binary checks cannot drift between adapters.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Any, Optional

from ..contract import Destination, StorageError

_CHUNK = 1024 * 1024


def default_runner(cmd: list[str], *, cwd: Optional[str] = None, timeout: float = 600):
    import sys

    repo_root = Path(__file__).resolve().parents[4]
    scripts = repo_root / "scripts"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    from process_utils import hidden_run  # noqa: E402

    return hidden_run(cmd, cwd=cwd, timeout=timeout)


def run(runner: Optional[Any], cmd: list[str], *, timeout: float = 600):
    """Run one tool invocation through an injected or real hidden runner."""
    if runner is not None:
        return runner(cmd, cwd=None, timeout=timeout)
    return default_runner(cmd, timeout=timeout)


def resolve_binary(destination: Destination, *, env_name: str, default_name: str) -> Optional[str]:
    explicit = (destination.binary or os.environ.get(env_name, "")).strip()
    if explicit:
        return explicit if Path(explicit).exists() or shutil.which(explicit) else None
    return shutil.which(default_name)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_json(result, what: str, tool: str) -> Any:
    try:
        return json.loads(result.stdout or "")
    except ValueError as exc:
        raise StorageError("TRANSFER_FAILED", f"{tool} {what} did not return JSON") from exc
