"""Single source of truth for the pinned HyperFrames runtime and local CLI.

Founder decision 2026-12-31: HyperFrames is unified to ``0.10.84``
(Apache-2.0) across code, lock files and configuration. Every consumer reads
the version and the local CLI path from this module only — never from a hard
coded copy of the version string and never by resolving ``npx`` or PATH.

The runtime is installed by ``npm ci`` from the committed
``extensions/hyperframes-composer/package-lock.json``. If it is not installed,
every accessor fails closed with ``HYPERFRAMES_RUNTIME_NOT_INSTALLED``; there
is no fallback to any other copy of the package on this machine.
"""

from __future__ import annotations

import json
from pathlib import Path

__all__ = [
    "VERSION",
    "LICENSE",
    "NPM_INTEGRITY",
    "NPM_SHASUM",
    "PACKAGE_DIR",
    "ENTRY",
    "LOCK_PATH",
    "cli_script",
    "installed_package_dir",
    "verify_installed_version",
]

VERSION = "0.10.84"
LICENSE = "Apache-2.0"
NPM_INTEGRITY = (
    "sha512-bKFaJvMFrkYhZnhCOekniaKycpAqiLyb1LWbDo7L/sZSWcHZK42ILI4TmZ1Uk8N7"
    "IcTXt9hOFIkyckp/HcESxw=="
)
NPM_SHASUM = "3834c3cdb7f6c3ab00eaa8cae11e18f31c489591"

PACKAGE_DIR = "extensions/hyperframes-composer"
ENTRY = f"{PACKAGE_DIR}/node_modules/hyperframes/bin/hyperframes.mjs"
LOCK_PATH = "runtime/hyperframes.lock.json"

_MEDIA_DIR = Path(__file__).resolve().parent
#: src/contentops/media/hyperframes_runtime.py -> repository root.
DEFAULT_REPO_ROOT = _MEDIA_DIR.parents[2]


def _resolve_root(repo_root: Path | str | None) -> Path:
    root = Path(repo_root).resolve() if repo_root is not None else DEFAULT_REPO_ROOT
    return root


def cli_script(repo_root: Path | str | None = None) -> Path:
    """Return the pinned local ``hyperframes.mjs`` CLI inside this repository.

    Never ``npx``, never PATH, never an out-of-repo cache. Raises
    ``RuntimeError(HYPERFRAMES_RUNTIME_NOT_INSTALLED)`` when the pinned
    package has not been installed into the repository.
    """
    path = _resolve_root(repo_root) / ENTRY
    if not path.is_file():
        raise RuntimeError(
            f"HYPERFRAMES_RUNTIME_NOT_INSTALLED: pinned HyperFrames {VERSION} "
            f"is not installed; run `npm ci` in {PACKAGE_DIR} (missing {ENTRY})"
        )
    return path


def installed_package_dir(repo_root: Path | str | None = None) -> Path:
    """Return the installed ``node_modules/hyperframes`` package directory."""
    path = _resolve_root(repo_root) / PACKAGE_DIR / "node_modules/hyperframes"
    if not path.is_dir():
        raise RuntimeError(
            f"HYPERFRAMES_RUNTIME_NOT_INSTALLED: missing {PACKAGE_DIR}/node_modules/hyperframes"
        )
    return path


def verify_installed_version(repo_root: Path | str | None = None) -> str:
    """Fail closed unless the installed package is exactly the pinned version.

    Reads ``node_modules/hyperframes/package.json`` from the repository-local
    install and compares its ``version`` against :data:`VERSION`. Returns the
    version when it matches; raises otherwise.
    """
    package_dir = installed_package_dir(repo_root)
    manifest = package_dir / "package.json"
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RuntimeError(
            f"HYPERFRAMES_RUNTIME_MANIFEST_UNREADABLE: {manifest}"
        ) from exc
    installed = str((data or {}).get("version") or "")
    if installed != VERSION:
        raise RuntimeError(
            f"HYPERFRAMES_RUNTIME_VERSION_MISMATCH: installed {installed!r} "
            f"!= pinned {VERSION!r} ({manifest})"
        )
    return installed
