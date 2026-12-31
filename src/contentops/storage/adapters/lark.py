"""Feishu Drive destination through the official ``@larksuite/cli``.

The CLI (``lark-cli``, MIT, maintained by larksuite) owns authentication and
the Drive API. This adapter only shapes argv and verifies the result.

* Single file: ``drive +upload`` into a folder (``--file-token`` for an
  approved in-place overwrite).
* Directory: folders are resolved/created under the base folder token with
  ``drive +create-folder``, then ``drive +push`` mirrors the local tree.
  ``--delete-remote`` is never passed; overwrite uses ``--if-exists overwrite``
  only with explicit approval.
* Verification: the uploaded file(s) are downloaded back with
  ``drive +download`` and SHA-256 compared with the source manifest. Upload
  responses alone are not treated as proof.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional, List

from ..contract import Destination, StorageError, normalize_relative_target

_ENV_BINARY = "CONTENTOPS_LARK_CLI"
_DEFAULT_FOLDER_ENV = "CONTENTOPS_FEISHU_DRIVE_FOLDER"
_CHUNK = 1024 * 1024
_MAX_PAGES = 50
_MAX_DEPTH = 16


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
    return shutil.which("lark-cli")


def folder_token(destination: Destination) -> Optional[str]:
    env_name = (destination.folder_token_env or _DEFAULT_FOLDER_ENV).strip()
    value = os.environ.get(env_name, "").strip()
    return value or None


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _uri(token: str, target: str) -> str:
    return f"feishu://drive/{token}/{target}"


def probe(destination: Destination) -> Dict[str, Any]:
    if resolve_binary(destination) is None:
        return {
            "available": False,
            "status": "TOOL_NOT_INSTALLED",
            "detail": "lark-cli is not installed or not on PATH",
            "hint": destination.setup,
        }
    if folder_token(destination) is None:
        return {
            "available": False,
            "status": "NOT_CONFIGURED",
            "detail": "the Feishu target folder token environment variable is not set",
            "hint": destination.setup,
        }
    return {
        "available": True,
        "status": "READY",
        "detail": "lark-cli found and folder token is set; authentication is checked on transfer",
        "hint": "",
    }


def _parse_json(result, what: str) -> Dict[str, Any]:
    try:
        payload = json.loads(result.stdout or "")
    except ValueError as exc:
        raise StorageError("TRANSFER_FAILED", f"lark-cli {what} did not return JSON") from exc
    if not isinstance(payload, dict):
        raise StorageError("TRANSFER_FAILED", f"lark-cli {what} returned an unexpected JSON shape")
    return payload


def _list_children(runner, binary: str, token: str) -> List[Dict[str, Any]]:
    page_token = ""
    entries: List[Dict[str, Any]] = []
    for _ in range(_MAX_PAGES):
        params: Dict[str, Any] = {"folder_token": token, "page_size": 200}
        if page_token:
            params["page_token"] = page_token
        result = _run(
            runner,
            [binary, "drive", "files", "list", "--params", json.dumps(params), "--format", "json"],
        )
        if result.returncode != 0:
            raise StorageError(
                "TRANSFER_FAILED",
                f"lark-cli drive files list failed with exit code {result.returncode}",
            )
        payload = _parse_json(result, "drive files list")
        data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
        files = data.get("files") if isinstance(data, dict) else None
        for entry in files or []:
            if isinstance(entry, dict):
                entries.append(entry)
        has_more = bool(data.get("has_more")) if isinstance(data, dict) else False
        page_token = str(data.get("next_page_token") or "") if isinstance(data, dict) else ""
        if not has_more or not page_token:
            return entries
    raise StorageError("TRANSFER_FAILED", "Feishu folder listing exceeded the pagination bound")


def _find_child(entries: List[Dict[str, Any]], name: str) -> Optional[Dict[str, Any]]:
    for entry in entries:
        if entry.get("name") == name:
            return entry
    return None


def _entry_token(entry: Dict[str, Any]) -> str:
    return str(entry.get("token") or entry.get("file_token") or "").strip()


def _entry_is_folder(entry: Dict[str, Any]) -> bool:
    return str(entry.get("type") or "").lower() == "folder"


def _find_token(payload: Any, skip: Optional[tuple] = None) -> Optional[str]:
    wanted = ("folder_token", "file_token", "token", "fileToken", "folderToken")
    if isinstance(payload, dict):
        for key in wanted:
            value = payload.get(key)
            if isinstance(value, str) and value.strip() and value.strip() not in (skip or ()):
                return value.strip()
        for value in payload.values():
            found = _find_token(value, skip=skip)
            if found:
                return found
    elif isinstance(payload, list):
        for item in payload:
            found = _find_token(item, skip=skip)
            if found:
                return found
    return None


def _create_folder(runner, binary: str, parent_token: str, name: str) -> str:
    result = _run(
        runner,
        [
            binary,
            "drive",
            "+create-folder",
            "--name",
            name,
            "--folder-token",
            parent_token,
            "--format",
            "json",
        ],
    )
    if result.returncode != 0:
        raise StorageError(
            "TRANSFER_FAILED",
            f"lark-cli drive +create-folder failed with exit code {result.returncode}",
        )
    payload = _parse_json(result, "drive +create-folder")
    token = _find_token(payload, skip=(parent_token,))
    if not token:
        raise StorageError("TRANSFER_FAILED", "drive +create-folder response did not include a folder token")
    return token


def _resolve_existing_folder(runner, binary: str, base_token: str, segments: List[str]) -> tuple[Optional[str], int]:
    """Walk existing folders; return (token or None, index of first missing segment)."""
    token = base_token
    for index, segment in enumerate(segments):
        entries = _list_children(runner, binary, token)
        entry = _find_child(entries, segment)
        if entry is None:
            return None, index
        if not _entry_is_folder(entry):
            raise StorageError("TARGET_EXISTS", f"a Drive file already uses the folder name {segment!r}")
        child = _entry_token(entry)
        if not child:
            raise StorageError("TRANSFER_FAILED", "Feishu folder entry has no token")
        token = child
    return token, len(segments)


def _ensure_folder_path(runner, binary: str, base_token: str, segments: List[str]) -> str:
    """Resolve or create a folder chain under the base folder token."""
    token, missing_at = _resolve_existing_folder(runner, binary, base_token, segments)
    if token is not None:
        return token
    parent = base_token
    if missing_at > 0:
        # Re-walk the existing prefix to get its token.
        existing_token, _ = _resolve_existing_folder(runner, binary, base_token, segments[:missing_at])
        if existing_token is None:
            raise StorageError("TRANSFER_FAILED", "could not resolve the existing Feishu folder prefix")
        parent = existing_token
    for segment in segments[missing_at:]:
        parent = _create_folder(runner, binary, parent, segment)
    return parent


def _download_and_hash(runner, binary: str, file_token: str) -> Optional[str]:
    with tempfile.TemporaryDirectory(prefix="contentops-lark-") as tmp:
        out = Path(tmp) / "readback.bin"
        result = _run(
            runner,
            [
                binary,
                "drive",
                "+download",
                "--file-token",
                file_token,
                "--output",
                str(out),
                "--format",
                "json",
            ],
        )
        if result.returncode != 0 or not out.is_file():
            return None
        return _sha256(out)


def _walk_files(runner, binary: str, token: str, prefix: str = "", depth: int = 0) -> Dict[str, Dict[str, Any]]:
    if depth > _MAX_DEPTH:
        raise StorageError("TRANSFER_FAILED", "Feishu folder tree exceeded the depth bound")
    mapping: Dict[str, Dict[str, Any]] = {}
    for entry in _list_children(runner, binary, token):
        name = str(entry.get("name") or "")
        if not name:
            continue
        rel = f"{prefix}/{name}" if prefix else name
        if _entry_is_folder(entry):
            child = _entry_token(entry)
            if not child:
                raise StorageError("TRANSFER_FAILED", "Feishu folder entry has no token")
            mapping.update(_walk_files(runner, binary, child, rel, depth + 1))
        else:
            mapping[rel] = entry
    return mapping


def _verify_files(source_manifest: Dict[str, Any], entries: Dict[str, Dict[str, Any]], download_hash) -> Dict[str, Any]:
    verified = True
    mismatched: List[str] = []
    missing: List[str] = []
    for item in source_manifest["files"]:
        rel = item["path"]
        entry = entries.get(rel)
        if entry is None:
            missing.append(rel)
            verified = False
            continue
        token = _entry_token(entry)
        if not token:
            missing.append(rel)
            verified = False
            continue
        target_hash = download_hash(token)
        if target_hash != item["sha256"]:
            mismatched.append(rel)
            verified = False
    return {
        "verified": verified and not missing and not mismatched,
        "missing": missing,
        "mismatched": mismatched,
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
        raise StorageError("TOOL_NOT_INSTALLED", "lark-cli is not installed or not on PATH", details={"hint": destination.setup})
    token = folder_token(destination)
    if token is None:
        raise StorageError(
            "NOT_CONFIGURED",
            "the Feishu target folder token environment variable is not set",
            details={"hint": destination.setup},
        )
    normalised = normalize_relative_target(target)
    segments = normalised.split("/")
    if dry_run:
        return {
            "performed": False,
            "uri": _uri(token, normalised),
            "target_exists": None,
            "verification": {"verified": False, "method": None, "source_digest": manifest["digest"]},
        }

    if manifest["kind"] == "file":
        name = segments[-1]
        parent_segments = segments[:-1]
        if parent_segments:
            parent_token = _ensure_folder_path(runner, binary, token, parent_segments)
        else:
            parent_token = token
        entries = _list_children(runner, binary, parent_token)
        existing = _find_child(entries, name)
        existing_token = None
        if existing is not None:
            if _entry_is_folder(existing):
                raise StorageError("TARGET_EXISTS", "a Drive folder already has the target name")
            if not approve_overwrite:
                raise StorageError(
                    "TARGET_EXISTS",
                    "a Drive file with the target name already exists; overwrite requires explicit approval",
                )
            existing_token = _entry_token(existing)
            if not existing_token:
                raise StorageError("TARGET_EXISTS", "existing Drive entry has no usable token for in-place overwrite")
        cmd = [
            binary,
            "drive",
            "+upload",
            "--file",
            str(source),
            "--folder-token",
            parent_token,
            "--name",
            name,
            "--format",
            "json",
        ]
        if existing_token:
            cmd += ["--file-token", existing_token]
        result = _run(runner, cmd)
        if result.returncode != 0:
            raise StorageError(
                "TRANSFER_FAILED",
                f"lark-cli drive +upload failed with exit code {result.returncode}",
            )
        payload = _parse_json(result, "drive +upload")
        uploaded_token = _find_token(payload, skip=(parent_token,)) or existing_token
        if not uploaded_token:
            return {
                "performed": True,
                "uri": _uri(token, normalised),
                "target_exists": existing is not None,
                "verification": {
                    "verified": False,
                    "method": None,
                    "source_digest": manifest["sha256"],
                    "target_digest": None,
                    "detail": "upload response did not include a file token",
                },
            }
        target_hash = _download_and_hash(runner, binary, uploaded_token)
        return {
            "performed": True,
            "uri": _uri(token, normalised),
            "target_exists": existing is not None,
            "verification": {
                "verified": target_hash == manifest["sha256"],
                "method": "sha256",
                "source_digest": manifest["sha256"],
                "target_digest": target_hash,
                "detail": "" if target_hash == manifest["sha256"] else "read-back download could not be verified",
            },
        }

    # Directory: refuse an existing target folder unless overwrite is approved.
    existing_token, missing_at = _resolve_existing_folder(runner, binary, token, segments)
    if existing_token is not None and not approve_overwrite:
        raise StorageError(
            "TARGET_EXISTS",
            "the target Drive folder already exists; overwrite requires explicit approval",
        )
    final_token = _ensure_folder_path(runner, binary, token, segments)
    if_exists = "overwrite" if approve_overwrite else "skip"
    result = _run(
        runner,
        [
            binary,
            "drive",
            "+push",
            "--local-dir",
            str(source),
            "--folder-token",
            final_token,
            "--if-exists",
            if_exists,
            "--format",
            "json",
        ],
    )
    if result.returncode != 0:
        raise StorageError(
            "TRANSFER_FAILED",
            f"lark-cli drive +push failed with exit code {result.returncode}",
        )
    entries = _walk_files(runner, binary, final_token)
    check = _verify_files(
        manifest,
        entries,
        lambda file_token: _download_and_hash(runner, binary, file_token),
    )
    return {
        "performed": True,
        "uri": _uri(token, normalised),
        "target_exists": existing_token is not None,
        "verification": {
            "verified": bool(check["verified"]),
            "method": "sha256",
            "source_digest": manifest["tree_sha256"],
            "target_digest": None,
            "detail": "" if check["verified"] else f"read-back mismatch: missing={check['missing']} mismatched={check['mismatched']}",
        },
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
    binary = resolve_binary(destination)
    if binary is None:
        raise StorageError("TOOL_NOT_INSTALLED", "lark-cli is not installed or not on PATH", details={"hint": destination.setup})
    token = folder_token(destination)
    if token is None:
        raise StorageError("NOT_CONFIGURED", "the Feishu target folder token environment variable is not set", details={"hint": destination.setup})
    normalised = normalize_relative_target(target)
    segments = normalised.split("/")
    if manifest["kind"] == "file":
        parent_segments = segments[:-1]
        name = segments[-1]
        parent_token, missing_at = _resolve_existing_folder(runner, binary, token, parent_segments)
        if parent_token is None:
            raise StorageError("TARGET_NOT_FOUND", "target folder does not exist in Feishu")
        entry = _find_child(_list_children(runner, binary, parent_token), name)
        if entry is None:
            raise StorageError("TARGET_NOT_FOUND", "target does not exist in the Feishu folder")
        file_token = _entry_token(entry)
        if not file_token:
            raise StorageError("TARGET_NOT_FOUND", "Feishu entry has no file token to verify")
        target_hash = _download_and_hash(runner, binary, file_token)
        return {
            "verified": target_hash == manifest["sha256"],
            "method": "sha256",
            "source_digest": manifest["sha256"],
            "target_digest": target_hash,
            "detail": "" if target_hash == manifest["sha256"] else "read-back download could not be verified",
        }
    final_token, _ = _resolve_existing_folder(runner, binary, token, segments)
    if final_token is None:
        raise StorageError("TARGET_NOT_FOUND", "target folder does not exist in Feishu")
    entries = _walk_files(runner, binary, final_token)
    check = _verify_files(manifest, entries, lambda file_token: _download_and_hash(runner, binary, file_token))
    return {
        "verified": bool(check["verified"]),
        "method": "sha256",
        "source_digest": manifest["tree_sha256"],
        "target_digest": None,
        "detail": "" if check["verified"] else f"read-back mismatch: missing={check['missing']} mismatched={check['mismatched']}",
    }
