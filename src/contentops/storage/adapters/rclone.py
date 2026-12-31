"""rclone-backed destinations (Google Drive, WebDAV, S3, ...).

``rclone`` is the cross-platform transfer tool for drives with no first-party
integration in this repository. It has no Baidu Netdisk backend
(``rclone/rclone`` backend list has no baidu), so Baidu uses the official
``bdpan`` CLI instead. One adapter serves every rclone remote because the
registry names the remote.

Only ``copy``/``copyto`` are used -- never ``sync`` -- so a delivery can create
or (with explicit approval) replace its own target but can never delete remote
files. A missing binary is refused before any call.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path
from typing import Any, Dict, Optional

from ..contract import Destination, StorageError, normalize_relative_target, normalize_remote_path

_REMOTE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_ENV_BINARY = "CONTENTOPS_RCLONE"


def _default_runner(cmd: list[str], *, cwd: Optional[str] = None, timeout: float = 600):
    import sys

    repo_root = Path(__file__).resolve().parents[4]
    scripts = repo_root / "scripts"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    from process_utils import hidden_run  # noqa: E402

    return hidden_run(cmd, cwd=cwd, timeout=timeout)


def _run(runner: Optional[Any], cmd: list[str], *, timeout: float = 600):
    if runner is not None:
        return runner(cmd, cwd=None, timeout=timeout)
    return _default_runner(cmd, timeout=timeout)


def resolve_binary(destination: Destination) -> Optional[str]:
    explicit = (destination.binary or os.environ.get(_ENV_BINARY, "")).strip()
    if explicit:
        return explicit if Path(explicit).exists() or shutil.which(explicit) else None
    return shutil.which("rclone")


def _remote_spec(destination: Destination, target: str) -> str:
    remote = (destination.remote or "").strip()
    if not remote:
        raise StorageError("NOT_CONFIGURED", f"rclone destination {destination.id!r} has no remote")
    if not _REMOTE_RE.match(remote):
        raise StorageError("NOT_CONFIGURED", f"rclone destination {destination.id!r} has an invalid remote name")
    prefix = normalize_remote_path(destination.remote_path)
    parts = [part for part in (prefix, target) if part]
    return f"{remote}:{'/'.join(parts)}"


def _uri(destination: Destination, target: str) -> str:
    remote = (destination.remote or "").strip()
    prefix = normalize_remote_path(destination.remote_path)
    parts = [part for part in (prefix, target) if part]
    return f"rclone://{remote}/{'/'.join(parts)}"


def probe(destination: Destination) -> Dict[str, Any]:
    remote = (destination.remote or "").strip()
    if not remote or not _REMOTE_RE.match(remote):
        return {
            "available": False,
            "status": "NOT_CONFIGURED",
            "detail": "destination has no valid rclone remote name",
            "hint": destination.setup,
        }
    if resolve_binary(destination) is None:
        return {
            "available": False,
            "status": "TOOL_NOT_INSTALLED",
            "detail": "rclone is not installed or not on PATH",
            "hint": destination.setup,
        }
    return {"available": True, "status": "READY", "detail": "rclone binary found; remote is checked on transfer", "hint": ""}


def _exists(runner, binary: str, destination: Destination, target: str, kind: str) -> bool:
    """Ask rclone whether the target (or any file under it) already exists.

    Exit code 3 is rclone's "directory/file not found"; any other failure is
    treated as unknown and fails closed so an unreadable remote is never
    mistaken for an empty one.
    """
    if kind == "file":
        spec = _remote_spec(destination, target)
        parent, _, name = spec.rpartition("/")
        if not parent:
            parent = spec.split(":", 1)[0] + ":"
        result = _run(runner, [binary, "lsf", "--files-only", parent])
        if result.returncode == 3:
            return False
        if result.returncode != 0:
            raise StorageError("TRANSFER_FAILED", f"rclone lsf failed with exit code {result.returncode}")
        return name in [line.strip() for line in (result.stdout or "").splitlines() if line.strip()]
    spec = _remote_spec(destination, target)
    result = _run(runner, [binary, "lsf", "-R", "--files-only", spec])
    if result.returncode == 3:
        return False
    if result.returncode != 0:
        raise StorageError("TRANSFER_FAILED", f"rclone lsf failed with exit code {result.returncode}")
    return bool((result.stdout or "").strip())


def _verify_remote(runner, binary: str, destination: Destination, manifest: Dict[str, Any], target: str) -> Dict[str, Any]:
    spec = _remote_spec(destination, target)
    size = _run(runner, [binary, "size", "--json", spec])
    if size.returncode != 0:
        return {
            "verified": False,
            "method": None,
            "source_digest": manifest["digest"],
            "target_digest": None,
            "detail": f"rclone size failed with exit code {size.returncode}",
        }
    try:
        payload = json.loads(size.stdout or "{}")
    except ValueError:
        payload = {}
    count_ok = int(payload.get("count", -1)) == manifest["file_count"]
    bytes_ok = int(payload.get("bytes", -1)) == manifest["bytes"]
    target_digest = None
    method = "size+count"

    if manifest["kind"] == "file":
        hashed = _run(runner, [binary, "hashsum", "sha256", spec])
        if hashed.returncode == 0:
            for token in (hashed.stdout or "").replace("\n", " ").split():
                if re.fullmatch(r"[0-9a-fA-F]{64}", token):
                    target_digest = token.lower()
                    method = "sha256"
                    break

    if method == "sha256" and count_ok and bytes_ok and target_digest == manifest["sha256"]:
        return {
            "verified": True,
            "method": "sha256",
            "source_digest": manifest["sha256"],
            "target_digest": target_digest,
            "detail": "",
        }
    if count_ok and bytes_ok:
        return {
            "verified": True,
            "method": "size+count",
            "source_digest": manifest["digest"],
            "target_digest": target_digest,
            "detail": "",
        }
    return {
        "verified": False,
        "method": method,
        "source_digest": manifest["digest"],
        "target_digest": target_digest,
        "detail": f"remote count={payload.get('count')} bytes={payload.get('bytes')} do not match the source manifest",
    }


def upload(
    source: Path,
    manifest: Dict[str, Any],
    destination: Destination,
    target: str,
    *,
    dry_run: bool,
    approve_overwrite: bool,
    runner: Optional[Any] = None,
) -> Dict[str, Any]:
    binary = resolve_binary(destination)
    if binary is None:
        raise StorageError("TOOL_NOT_INSTALLED", "rclone is not installed or not on PATH", details={"hint": destination.setup})
    normalised = normalize_relative_target(target)
    _remote_spec(destination, normalised)
    if dry_run:
        return {
            "performed": False,
            "uri": _uri(destination, normalised),
            "target_exists": None,
            "verification": {"verified": False, "method": None, "source_digest": manifest["digest"]},
        }
    if _exists(runner, binary, destination, normalised, manifest["kind"]):
        if not approve_overwrite:
            raise StorageError(
                "TARGET_EXISTS",
                "target already exists on the remote; overwrite requires explicit approval",
            )
    spec = _remote_spec(destination, normalised)
    cmd = [binary, "copyto", str(source), spec] if manifest["kind"] == "file" else [binary, "copy", str(source), spec]
    result = _run(runner, cmd)
    if result.returncode != 0:
        raise StorageError("TRANSFER_FAILED", f"rclone transfer failed with exit code {result.returncode}")
    check = _verify_remote(runner, binary, destination, manifest, normalised)
    return {"performed": True, "uri": _uri(destination, normalised), "target_exists": None, "verification": check}


def verify(
    source: Path,
    manifest: Dict[str, Any],
    destination: Destination,
    target: str,
    *,
    runner: Optional[Any] = None,
) -> Dict[str, Any]:
    del source
    binary = resolve_binary(destination)
    if binary is None:
        raise StorageError("TOOL_NOT_INSTALLED", "rclone is not installed or not on PATH", details={"hint": destination.setup})
    normalised = normalize_relative_target(target)
    if not _exists(runner, binary, destination, normalised, manifest["kind"]):
        raise StorageError("TARGET_NOT_FOUND", "target does not exist on the remote")
    return _verify_remote(runner, binary, destination, manifest, normalised)
