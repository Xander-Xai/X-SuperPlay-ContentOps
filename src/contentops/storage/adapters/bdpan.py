"""Baidu Netdisk destination through the official ``bdpan`` CLI.

The CLI comes from the official ``baidu-netdisk/bdpan-storage`` skill
(Apache-2.0 skill; the CLI binary is downloaded from Baidu's CDN). Its cloud
scope is ``/apps/bdpan/`` only. Native Windows is not supported by the
official skill: on Windows set ``mode: "wsl"`` in the registry (the adapter
then runs ``wsl [--distro] -- bdpan ...`` and converts local paths with
``wslpath``).

Behaviour mirrored from the official command contract:

* default upload never overwrites (a conflicting name becomes a renamed copy);
  single-file overwrite needs ``--overwrite`` and is only passed with explicit
  approval. Folder upload has no overwrite switch, so an existing target folder
  is refused.
* an upload result is metadata-only (``content_verified=false``), so this
  adapter downloads the uploaded object back into a temporary directory and
  compares SHA-256 against the source manifest. A failed read-back is a
  failed verification, never a success.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..contract import Destination, StorageError, normalize_relative_target, normalize_remote_path
from ..manifest import build_manifest, verify_directory_manifest

_ENV_BINARY = "CONTENTOPS_BDPAN_BIN"
_NOT_FOUND_HINTS = ("not found", "no such", "not exist", "不存在", "找不到", "errno=-9", "errno=31066")
_CHUNK = 1024 * 1024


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


def _binary_name(destination: Destination) -> str:
    return (destination.binary or os.environ.get(_ENV_BINARY, "") or "bdpan").strip()


def resolve_binary(destination: Destination) -> Optional[str]:
    if destination.mode == "wsl":
        return "wsl" if shutil.which("wsl") else None
    name = _binary_name(destination)
    if Path(name).exists():
        return name
    return shutil.which(name)


def _prefix(destination: Destination) -> List[str]:
    if destination.mode == "wsl":
        prefix = ["wsl"]
        if destination.distro:
            prefix += ["-d", str(destination.distro)]
        prefix += ["--"]
        return prefix + [_binary_name(destination)]
    binary = resolve_binary(destination) or _binary_name(destination)
    return [binary]


def probe(destination: Destination) -> Dict[str, Any]:
    if destination.mode == "wsl":
        if not shutil.which("wsl"):
            return {
                "available": False,
                "status": "TOOL_NOT_INSTALLED",
                "detail": "wsl is not available on PATH",
                "hint": destination.setup,
            }
        return {
            "available": True,
            "status": "READY",
            "detail": "wsl found; bdpan inside the distribution is checked on transfer",
            "hint": "",
        }
    if resolve_binary(destination) is None:
        return {
            "available": False,
            "status": "TOOL_NOT_INSTALLED",
            "detail": "bdpan CLI is not installed or not on PATH",
            "hint": destination.setup,
        }
    return {"available": True, "status": "READY", "detail": "bdpan binary found; login is checked on transfer", "hint": ""}


def _session_args() -> List[str]:
    session_id = f"{int(time.time())}-{secrets.token_hex(3)}"
    return [
        "--agentname",
        "contentops",
        "--session-input",
        "contentops storage delivery",
        "--session-id",
        session_id,
    ]


def _remote_target(destination: Destination, target: str) -> str:
    prefix = normalize_remote_path(destination.remote_path)
    parts = [part for part in (prefix, target) if part]
    return "/".join(parts)


def _uri(destination: Destination, target: str) -> str:
    return f"bdpan://apps/bdpan/{_remote_target(destination, target)}"


def _to_cli_path(runner, destination: Destination, path: Path) -> str:
    if destination.mode != "wsl":
        return str(path)
    wsl = ["wsl"]
    if destination.distro:
        wsl += ["-d", str(destination.distro)]
    result = _run(runner, wsl + ["wslpath", "-a", "-u", str(path)])
    lines = [line.strip() for line in (result.stdout or "").splitlines() if line.strip()]
    if result.returncode != 0 or not lines:
        raise StorageError("TRANSFER_FAILED", "could not convert a local path for WSL")
    return lines[0]


def _run_bdpan(runner, destination: Destination, args: List[str]):
    return _run(runner, _prefix(destination) + args + _session_args())


def _parse_json(result, what: str) -> Any:
    try:
        return json.loads(result.stdout or "")
    except ValueError as exc:
        raise StorageError("TRANSFER_FAILED", f"bdpan {what} did not return JSON") from exc


def _extract_names(payload: Any) -> List[str]:
    names: List[str] = []
    if isinstance(payload, dict):
        for key in ("saved_path", "remote_path", "requested_path", "path"):
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                names.append(value.strip().rstrip("/").rsplit("/", 1)[-1])
        for key in ("name", "filename", "file_name"):
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                names.append(value.strip())
        for value in payload.values():
            names.extend(_extract_names(value))
    elif isinstance(payload, list):
        for item in payload:
            names.extend(_extract_names(item))
    return names


def _target_exists(runner, destination: Destination, remote: str) -> bool:
    parent = remote.rsplit("/", 1)[0] if "/" in remote else ""
    name = remote.rsplit("/", 1)[-1]
    args = ["ls"]
    if parent:
        args.append(parent)
    args += ["--json"]
    result = _run_bdpan(runner, destination, args)
    if result.returncode != 0:
        combined = f"{result.stdout or ''}\n{result.stderr or ''}".lower()
        if any(hint in combined for hint in _NOT_FOUND_HINTS):
            return False
        raise StorageError("TRANSFER_FAILED", f"bdpan ls failed with exit code {result.returncode}")
    payload = _parse_json(result, "ls")
    return name in _extract_names(payload)


def _data_field(payload: Any, field: str) -> Optional[str]:
    if isinstance(payload, dict):
        if field in payload and isinstance(payload[field], str):
            return payload[field]
        for value in payload.values():
            found = _data_field(value, field)
            if found is not None:
                return found
    elif isinstance(payload, list):
        for item in payload:
            found = _data_field(item, field)
            if found is not None:
                return found
    return None


def _code_ok(payload: Any) -> bool:
    if isinstance(payload, dict) and "code" in payload:
        code = payload.get("code")
        return code in (0, "0", None)
    return True


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _readback(runner, destination: Destination, manifest: Dict[str, Any], remote: str) -> Dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="contentops-bdpan-") as tmp:
        tmp_dir = Path(tmp)
        if manifest["kind"] == "file":
            out = tmp_dir / "readback.bin"
            local_arg = _to_cli_path(runner, destination, out)
            result = _run_bdpan(runner, destination, ["download", remote, local_arg, "--json"])
            if result.returncode != 0 or not out.is_file():
                return {
                    "verified": False,
                    "method": "readback_sha256",
                    "source_digest": manifest["sha256"],
                    "target_digest": None,
                    "detail": "bdpan download read-back failed",
                }
            target_hash = _sha256(out)
            return {
                "verified": target_hash == manifest["sha256"],
                "method": "readback_sha256",
                "source_digest": manifest["sha256"],
                "target_digest": target_hash,
                "detail": "" if target_hash == manifest["sha256"] else "read-back digest does not match the source",
            }
        out_dir = tmp_dir / "readback"
        local_arg = _to_cli_path(runner, destination, out_dir)
        result = _run_bdpan(runner, destination, ["download", remote.rstrip("/") + "/", local_arg, "--json"])
        actual = out_dir if out_dir.is_dir() else None
        if actual is None:
            candidates = [p for p in tmp_dir.iterdir() if p.is_dir()]
            actual = candidates[0] if len(candidates) == 1 else None
        if result.returncode != 0 or actual is None:
            return {
                "verified": False,
                "method": "readback_sha256",
                "source_digest": manifest["tree_sha256"],
                "target_digest": None,
                "detail": "bdpan download read-back failed",
            }
        try:
            target_manifest = build_manifest(actual)
        except StorageError as exc:
            return {
                "verified": False,
                "method": "readback_sha256",
                "source_digest": manifest["tree_sha256"],
                "target_digest": None,
                "detail": f"read-back manifest failed: {exc.code}",
            }
        comparison = verify_directory_manifest(manifest, target_manifest)
        return {
            "verified": bool(comparison["verified"]),
            "method": "readback_sha256",
            "source_digest": manifest["tree_sha256"],
            "target_digest": target_manifest["tree_sha256"],
            "detail": "" if comparison["verified"] else "read-back tree differs from the source manifest",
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
    if resolve_binary(destination) is None:
        raise StorageError("TOOL_NOT_INSTALLED", "bdpan CLI is not installed or not on PATH", details={"hint": destination.setup})
    normalised = normalize_relative_target(target)
    remote = _remote_target(destination, normalised)
    if dry_run:
        return {
            "performed": False,
            "uri": _uri(destination, normalised),
            "target_exists": None,
            "verification": {"verified": False, "method": None, "source_digest": manifest["digest"]},
        }
    exists = _target_exists(runner, destination, remote)
    if exists:
        if not approve_overwrite:
            raise StorageError(
                "TARGET_EXISTS",
                "target already exists in /apps/bdpan/; overwrite requires explicit approval",
            )
        if manifest["kind"] == "directory":
            raise StorageError(
                "UNSUPPORTED_OPERATION",
                "bdpan folder upload has no overwrite switch; choose a new target folder",
            )
    local_arg = _to_cli_path(runner, destination, source)
    remote_arg = remote + "/" if manifest["kind"] == "directory" else remote
    args = ["upload", local_arg, remote_arg]
    if approve_overwrite and manifest["kind"] == "file":
        args.append("--overwrite")
    args.append("--json")
    result = _run_bdpan(runner, destination, args)
    if result.returncode != 0:
        raise StorageError("TRANSFER_FAILED", f"bdpan upload failed with exit code {result.returncode}")
    payload = _parse_json(result, "upload")
    if not _code_ok(payload):
        raise StorageError("TRANSFER_FAILED", "bdpan upload returned a non-zero code")
    action = _data_field(payload, "action")
    if not approve_overwrite and action in ("renamed", "unchanged", "overwritten"):
        return {
            "performed": True,
            "uri": _uri(destination, normalised),
            "target_exists": True,
            "verification": {
                "verified": False,
                "method": "readback_sha256",
                "source_digest": manifest["digest"],
                "target_digest": None,
                "detail": f"bdpan reported action={action}; target conflict was not approved",
            },
        }
    check = _readback(runner, destination, manifest, remote)
    return {
        "performed": True,
        "uri": _uri(destination, normalised),
        "target_exists": exists,
        "verification": check,
    }


def verify(
    source: Path,
    manifest: Dict[str, Any],
    destination: Destination,
    target: str,
    *,
    runner: Optional[Any] = None,
) -> Dict[str, Any]:
    del source
    if resolve_binary(destination) is None:
        raise StorageError("TOOL_NOT_INSTALLED", "bdpan CLI is not installed or not on PATH", details={"hint": destination.setup})
    normalised = normalize_relative_target(target)
    remote = _remote_target(destination, normalised)
    if not _target_exists(runner, destination, remote):
        raise StorageError("TARGET_NOT_FOUND", "target does not exist under /apps/bdpan/")
    return _readback(runner, destination, manifest, remote)
