"""Local deliverables destination.

A controlled copy into a configured root (by default the repository's
deliverables root from :mod:`contentops.paths`). Files are written to a
temporary sibling, hashed, then atomically moved into place, so a failed copy
never leaves a plausible-looking partial deliverable. Existing targets are
refused unless overwrite was explicitly approved.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import uuid
from pathlib import Path
from typing import Any, Dict, Optional

from ..contract import Destination, StorageError, normalize_relative_target
from ..manifest import build_manifest, verify_directory_manifest

_CHUNK = 1024 * 1024


def _paths_module():
    # Imported lazily so a test can vary CONTENTOPS_OUTPUT_ROOT per case.
    from contentops import paths

    return paths


def resolve_root(destination: Destination) -> tuple[Path, str]:
    """Return (root path, logical uri prefix) for a local destination."""
    raw = (destination.root or "").strip()
    if not raw:
        raise StorageError("NOT_CONFIGURED", f"local destination {destination.id!r} has no root")
    if raw == "@deliverables":
        paths = _paths_module()
        return paths.deliverables_root(), "deliverables"
    if raw == "@workspace":
        paths = _paths_module()
        return paths.workspace_root(), "workspace"
    return Path(raw).expanduser().resolve(), destination.id


def _target_path(root: Path, target: str) -> Path:
    candidate = (root / target).resolve()
    resolved_root = root.resolve()
    if candidate != resolved_root and resolved_root not in candidate.parents:
        raise StorageError("INVALID_TARGET", "target escapes the destination root")
    return candidate


def _uri(prefix: str, target: str) -> str:
    return f"local://{prefix}/{target}"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def probe(destination: Destination) -> Dict[str, Any]:
    try:
        root, _ = resolve_root(destination)
    except StorageError as exc:
        return {"available": False, "status": exc.code, "detail": exc.message, "hint": destination.setup}
    if root.exists() and not root.is_dir():
        return {
            "available": False,
            "status": "NOT_CONFIGURED",
            "detail": "configured local root exists but is not a directory",
            "hint": destination.setup,
        }
    check = root
    while not check.exists() and check != check.parent:
        check = check.parent
    if check.exists() and not os.access(check, os.W_OK):
        return {
            "available": False,
            "status": "NOT_WRITABLE",
            "detail": "the local root (or its nearest existing parent) is not writable",
            "hint": destination.setup,
        }
    return {"available": True, "status": "READY", "detail": "local root is usable", "hint": ""}


def _conflicts(target: Path, manifest: Dict[str, Any]) -> list[str]:
    if manifest["kind"] == "file":
        if target.exists() or target.is_symlink():
            return [""]
        return []
    if target.exists() and not target.is_dir():
        return [""]
    found = []
    for item in manifest["files"]:
        if (target / item["path"]).exists() or (target / item["path"]).is_symlink():
            found.append(item["path"])
    return found


def _copy_one(source: Path, target: Path, *, expected_sha: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink():
        raise StorageError("TARGET_EXISTS", "target is a symbolic link")
    temp = target.with_name(f".{target.name}.part-{uuid.uuid4().hex}")
    try:
        shutil.copy2(source, temp)
        if _sha256(temp) != expected_sha:
            raise StorageError("VERIFICATION_FAILED", "copied bytes do not match the source digest")
        os.replace(temp, target)
    finally:
        if temp.exists():
            try:
                temp.unlink()
            except OSError:
                pass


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
    del runner  # local adapter never spawns a process
    root, prefix = resolve_root(destination)
    normalised = normalize_relative_target(target)
    final = _target_path(root, normalised)
    conflicts = _conflicts(final, manifest)
    if conflicts and not approve_overwrite:
        raise StorageError(
            "TARGET_EXISTS",
            "target already exists; overwrite requires explicit approval",
            details={"conflicts": conflicts[:20]},
        )
    if dry_run:
        return {
            "performed": False,
            "uri": _uri(prefix, normalised),
            "target_exists": bool(conflicts),
            "verification": {"verified": False, "method": None, "source_digest": manifest["digest"]},
        }

    if manifest["kind"] == "file":
        _copy_one(source, final, expected_sha=manifest["sha256"])
    else:
        for item in manifest["files"]:
            _copy_one(source / item["path"], final / item["path"], expected_sha=item["sha256"])
    check = verify(source, manifest, destination, normalised)
    return {
        "performed": True,
        "uri": _uri(prefix, normalised),
        "target_exists": bool(conflicts),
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
    del source, runner
    root, _ = resolve_root(destination)
    normalised = normalize_relative_target(target)
    final = _target_path(root, normalised)
    if not final.exists():
        raise StorageError("TARGET_NOT_FOUND", "target does not exist in the local destination")
    if manifest["kind"] == "file":
        if not final.is_file():
            return {
                "verified": False,
                "method": "sha256",
                "source_digest": manifest["sha256"],
                "target_digest": None,
                "detail": "target is not a regular file",
            }
        target_sha = _sha256(final)
        return {
            "verified": target_sha == manifest["sha256"],
            "method": "sha256",
            "source_digest": manifest["sha256"],
            "target_digest": target_sha,
            "detail": "",
        }
    if not final.is_dir():
        return {
            "verified": False,
            "method": "sha256",
            "source_digest": manifest["tree_sha256"],
            "target_digest": None,
            "detail": "target is not a directory",
        }
    try:
        target_manifest = build_manifest(final)
    except StorageError as exc:
        return {
            "verified": False,
            "method": "sha256",
            "source_digest": manifest["tree_sha256"],
            "target_digest": None,
            "detail": exc.code,
        }
    comparison = verify_directory_manifest(manifest, target_manifest)
    return {
        "verified": bool(comparison["verified"]),
        "method": "sha256",
        "source_digest": manifest["tree_sha256"],
        "target_digest": target_manifest["tree_sha256"],
        "detail": "" if comparison["verified"] else "target tree differs from the source manifest",
    }
