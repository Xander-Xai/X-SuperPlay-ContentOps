"""Content manifest for a deliverable: one file or a directory tree.

A delivery receipt must prove *what* was copied, not just that a command
exited 0. The manifest hashes every byte once on the source side; adapters
compare the destination against it. Symlinks and special files are refused so
a directory delivery cannot follow a link outside the project.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Dict, List

from .contract import StorageError

_CHUNK = 1024 * 1024


def _hash_file(path: Path) -> tuple[str, str, int]:
    sha = hashlib.sha256()
    md5 = hashlib.md5()  # noqa: S324 - compatibility hash for remote backends, not security
    size = 0
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(_CHUNK)
            if not chunk:
                break
            size += len(chunk)
            sha.update(chunk)
            md5.update(chunk)
    return sha.hexdigest(), md5.hexdigest(), size


def build_manifest(path: Path) -> Dict[str, Any]:
    """Return a deterministic manifest for a file or directory.

    Keys: ``kind`` (file/directory), ``name``, ``files`` (sorted list of
    ``{path, bytes, sha256, md5}``; path is POSIX-relative, ``""`` for a file),
    ``file_count``, ``bytes``, ``sha256`` (file), ``tree_sha256`` (directory),
    and ``digest`` (the value used for ``asset_id`` and receipt checks).
    """
    source = Path(path)
    if source.is_symlink():
        raise StorageError("SOURCE_CONTAINS_LINK", "source may not be a symbolic link")
    if not source.exists():
        raise StorageError("SOURCE_NOT_FOUND", "source does not exist")
    if source.is_file():
        sha256, md5, size = _hash_file(source)
        return {
            "kind": "file",
            "name": source.name,
            "files": [{"path": "", "bytes": size, "sha256": sha256, "md5": md5}],
            "file_count": 1,
            "bytes": size,
            "sha256": sha256,
            "tree_sha256": None,
            "digest": sha256,
        }
    if not source.is_dir():
        raise StorageError("INVALID_SOURCE", "source must be a regular file or directory")

    files: List[Dict[str, Any]] = []
    for child in sorted(source.rglob("*"), key=lambda p: p.relative_to(source).as_posix()):
        if child.is_symlink():
            raise StorageError(
                "SOURCE_CONTAINS_LINK",
                "source directory contains a symbolic link",
                details={"path": child.relative_to(source).as_posix()},
            )
        if child.is_dir():
            continue
        if not child.is_file():
            raise StorageError(
                "INVALID_SOURCE",
                "source directory contains a non-regular file",
                details={"path": child.relative_to(source).as_posix()},
            )
        sha256, md5, size = _hash_file(child)
        files.append(
            {
                "path": child.relative_to(source).as_posix(),
                "bytes": size,
                "sha256": sha256,
                "md5": md5,
            }
        )
    if not files:
        raise StorageError("EMPTY_SOURCE", "source directory contains no files")

    tree = hashlib.sha256()
    for item in files:
        tree.update(f"{item['sha256']}  {item['path']}\n".encode("utf-8"))
    tree_sha256 = tree.hexdigest()
    return {
        "kind": "directory",
        "name": source.name,
        "files": files,
        "file_count": len(files),
        "bytes": sum(item["bytes"] for item in files),
        "sha256": None,
        "tree_sha256": tree_sha256,
        "digest": tree_sha256,
    }


def verify_directory_manifest(source_manifest: Dict[str, Any], target_manifest: Dict[str, Any]) -> Dict[str, Any]:
    """Compare two directory manifests; extra or missing files are a mismatch."""
    source_paths = {item["path"]: item for item in source_manifest["files"]}
    target_paths = {item["path"]: item for item in target_manifest["files"]}
    missing = sorted(set(source_paths) - set(target_paths))
    extra = sorted(set(target_paths) - set(source_paths))
    changed = sorted(
        path
        for path in set(source_paths) & set(target_paths)
        if source_paths[path]["sha256"] != target_paths[path]["sha256"]
    )
    return {
        "verified": not missing and not extra and not changed,
        "missing": missing,
        "extra": extra,
        "changed": changed,
        "target_tree_sha256": target_manifest.get("tree_sha256"),
    }
