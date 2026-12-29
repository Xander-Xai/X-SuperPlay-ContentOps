# This is a V1 video ContentOps runtime for the X-SuperPlay accounts.
#
# Pipeline:
#   Source -> Script -> Storyboard -> Voice -> Subtitle -> Compose -> QC -> final.mp4
#
# Easel is the pinned upstream runtime. Do not edit it. Do not commit .runtime/.
#
# See AGENTS.md for the full operating rules.

import argparse
import importlib.util
import json
import os
import re
import shutil
import sys
from pathlib import Path
from datetime import datetime, timezone
from importlib import metadata

from process_utils import hidden_run

ROOT = Path(__file__).resolve().parents[1]
GIT_MIN_VERSION = (2, 30)

# Credential files are checked for existence only. Their contents are never
# opened, parsed or printed -- doctor is a read-only diagnostic.
CREDENTIAL_FILES = (".env", ".private/wechat.env")

PACKAGE_SPECS = (
    {
        "name": "Pillow", "import_name": "PIL", "group": "core",
        "extras": (), "install_hint": "python -m pip install -e .",
    },
    {
        "name": "PyYAML", "import_name": "yaml", "group": "core",
        "extras": (), "install_hint": "python -m pip install -e .",
    },
    {
        "name": "pyJianYingDraft", "import_name": "pyJianYingDraft",
        "group": "optional", "extras": ("video", "dev"),
        "required_version": "0.3.1",
        "install_hint": "python -m pip install pyJianYingDraft==0.3.1",
    },
    {
        "name": "pytest", "import_name": "pytest", "group": "optional",
        "extras": ("dev",), "install_hint": 'python -m pip install -e ".[dev]"',
    },
    {
        "name": "playwright", "import_name": "playwright", "group": "optional",
        "extras": ("graphic",), "install_hint": 'python -m pip install -e ".[graphic]"',
    },
    {
        "name": "wechatpy", "import_name": "wechatpy", "group": "optional",
        "extras": ("graphic",), "install_hint": 'python -m pip install -e ".[graphic]"',
    },
    {
        "name": "bilibili-api-python", "import_name": "bilibili_api",
        "group": "optional", "extras": ("metrics",),
        "install_hint": 'python -m pip install -e ".[metrics]"',
    },
)

INSTALL_COMMANDS = {
    "core": "python -m pip install -e .",
    "video": 'python -m pip install -e ".[video]"',
    "graphic": 'python -m pip install -e ".[graphic]"',
    "metrics": 'python -m pip install -e ".[metrics]"',
    "dev": 'python -m pip install -e ".[dev]"',
    "all": 'python -m pip install -e ".[all]"',
}

TRACK_REQUIREMENTS = {
    "graphic_offline": {"packages": ("Pillow", "PyYAML"), "install": "core"},
    "video_offline": {
        "packages": ("Pillow", "PyYAML", "pyJianYingDraft"), "install": "video",
    },
    "dev_test": {
        "packages": ("Pillow", "PyYAML", "pyJianYingDraft", "pytest"),
        "install": "dev",
    },
}


def _red(msg: str) -> str:
    return f"\033[31m{msg}\033[0m"


def _green(msg: str) -> str:
    return f"\033[32m{msg}\033[0m"


def _yellow(msg: str) -> str:
    return f"\033[33m{msg}\033[0m"


def _cyan(msg: str) -> str:
    return f"\033[36m{msg}\033[0m"


def _check_tool(name: str, version_args: list[str], min_version: tuple = None) -> dict:
    path = shutil.which(name)
    if not path:
        return {"name": name, "ok": False, "reason": "not found in PATH"}
    try:
        out = hidden_run(
            [name, *version_args],
            timeout=15,
        )
        version_str = (out.stdout or out.stderr).strip().splitlines()[0] if (out.stdout or out.stderr) else "?"
    except Exception as e:
        return {"name": name, "ok": False, "path": path, "reason": str(e)}

    ok = True
    if min_version:
        try:
            tokens = version_str.replace(",", " ").split()
            ver = None
            for tok in tokens:
                if tok[0].isdigit():
                    ver = tuple(int(x) for x in tok.split(".") if x.isdigit())
                    break
            if ver and ver < min_version:
                ok = False
        except Exception:
            pass

    return {
        "name": name,
        "ok": ok,
        "path": path,
        "version": version_str,
    }


def _check_python() -> dict:
    import sys as _s
    return {
        "name": "python",
        "ok": _s.version_info >= (3, 10),
        "path": _s.executable,
        "version": f"{_s.version_info.major}.{_s.version_info.minor}.{_s.version_info.micro}",
        "required": ">=3.10",
    }


def _check_node() -> dict:
    path = shutil.which("node")
    if not path:
        return {"name": "node", "ok": False, "path": None,
                "reason": "not found in PATH"}
    try:
        out = hidden_run(["node", "--version"], timeout=10)
    except Exception as e:
        return {"name": "node", "ok": False, "path": path, "reason": str(e)}
    ver_str = (out.stdout or out.stderr).strip().lstrip("v")
    try:
        major = int(ver_str.split(".")[0])
        ok = major >= 22
    except Exception:
        ok = False
    return {
        "name": "node",
        "ok": ok,
        "path": path,
        "version": ver_str,
        "required": ">=22.19",
    }


def _check_ffmpeg() -> dict:
    return _check_tool("ffmpeg", ["-version"])


def _check_ffprobe() -> dict:
    return _check_tool("ffprobe", ["-version"])


def _check_easel_checkout() -> dict:
    """Verify the pinned Easel runtime via the shared resolver.

    Accepts either a git checkout whose HEAD is the pinned commit, or a
    release archive whose content matches the upstream tree (verified live
    here; run with --offline elsewhere to use recorded provenance). A
    directory whose remote is not ZJU-REAL/Easel is rejected, never treated
    as Easel (AGENTS.md §1.6 / V1 spec §3).
    """
    import resolve_easel as rez
    pin = rez.load_pin()
    res = rez.resolve_easel(live=True)
    if res["status"] == "OK":
        out = {
            "name": "easel_checkout", "ok": True,
            "path": res["easel_dir"], "release": pin["tag"],
            "expected_commit": pin["commit"],
            "acquisition": res["acquisition"],
            "verification": res["verification"],
        }
        for k in ("verified_blobs", "verified_at", "note"):
            if k in res:
                out[k] = res[k]
        return out
    return {
        "name": "easel_checkout", "ok": False,
        "release": pin["tag"], "expected_commit": pin["commit"],
        "reason": "; ".join(res.get("reasons", ["unresolved"])),
        "remedy": res.get("remedy"),
    }


def _nearest_existing_writable(path: Path) -> bool:
    """Read-only OS access probe: can a product be created under ``path``?

    Walks up to the nearest existing ancestor so a not-yet-created gitignored
    product directory is judged by the directory that would create it. Never
    creates, opens or modifies anything.
    """
    probe = Path(path)
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    return probe.exists() and os.access(probe, os.W_OK)


def _check_repo_layout() -> dict:
    # The products live outside the checkout when an output root is
    # configured, so ``outputs/`` is then expected under that root rather
    # than inside the repository.
    import sys

    if str(ROOT / "src") not in sys.path:
        sys.path.insert(0, str(ROOT / "src"))
    from contentops.paths import (deliverables_root, output_root, tmp_root,
                                  workspace_root)

    root = output_root()
    required = [
        ROOT / "scripts",
        ROOT / "templates",
        ROOT / "projects",
        ROOT / "runtime",
        ROOT / "docs",
    ]
    if root is not None:
        # A configured output root must exist: a mistyped path would send
        # every product somewhere nobody looks for it, and this check is
        # where that is caught. With no root configured there is nothing to
        # require -- the in-repository products/ is gitignored and a clean
        # checkout legitimately has no outputs/ directory at all.
        required.append(root)
    missing = []
    for path in required:
        if path.exists():
            continue
        try:
            missing.append(str(path.relative_to(ROOT)))
        except ValueError:
            missing.append(str(path))
    product_roots = {
        "workspace": workspace_root(),
        "deliverables": deliverables_root(),
        "tmp": tmp_root(),
    }
    writable_targets = {"repo": ROOT, **product_roots}
    if root is not None:
        writable_targets["output_root"] = root
    return {
        "name": "repo_layout",
        "ok": not missing,
        "missing": missing,
        "output_root": str(root) if root else "in-repository",
        "product_roots": {k: str(v) for k, v in product_roots.items()},
        "writable": {
            key: _nearest_existing_writable(path)
            for key, path in writable_targets.items()
        },
    }


def _discover_python_packages() -> dict:
    """Return {distribution name: installed version or None}.

    Read-only and offline: uses importlib metadata / find_spec only. Never
    installs, downloads or executes package code.
    """
    versions = {}
    for spec in PACKAGE_SPECS:
        name = spec["name"]
        try:
            present = importlib.util.find_spec(spec["import_name"]) is not None
        except (ImportError, ValueError):
            present = False
        if not present:
            versions[name] = None
            continue
        version = None
        for dist_name in (name, spec["import_name"]):
            try:
                version = metadata.version(dist_name)
                break
            except metadata.PackageNotFoundError:
                continue
        versions[name] = version or "unknown"
    return versions


def evaluate_python_packages(present: dict) -> dict:
    """Classify installed packages into core and optional readiness.

    Pure function: ``present`` maps package name to version string or None,
    which keeps the logic testable without touching the host environment.
    Missing optional packages never fail the core ``ok`` flag; every missing
    entry carries an actionable install hint.
    """
    core, optional = {}, {}
    core_missing, optional_missing = [], []
    for spec in PACKAGE_SPECS:
        name = spec["name"]
        raw_version = present.get(name)
        installed = raw_version is not None
        info = {
            "installed": installed,
            "version": raw_version,
            "extras": list(spec["extras"]),
            "install_hint": spec["install_hint"],
        }
        required = spec.get("required_version")
        if required:
            info["required_version"] = required
            info["version_ok"] = bool(
                installed and str(raw_version).strip() == required
            )
            if not info["version_ok"]:
                info["install_hint"] = (
                    f"python -m pip install {name}=={required}"
                )
        if spec["group"] == "core":
            core[name] = info
            if not installed:
                core_missing.append(name)
        else:
            optional[name] = info
            if not installed:
                optional_missing.append(name)
    return {
        "ok": not core_missing,
        "core_missing": core_missing,
        "optional_missing": optional_missing,
        "core": core,
        "optional": optional,
    }


def evaluate_track_readiness(packages: dict) -> dict:
    """Summarize which offline tracks have their required packages present."""
    core = packages.get("core", {})
    optional = packages.get("optional", {})
    tracks = {}
    for key, spec in TRACK_REQUIREMENTS.items():
        missing = []
        for name in spec["packages"]:
            info = core.get(name) or optional.get(name) or {}
            if not info.get("installed") or not info.get("version_ok", True):
                missing.append(name)
        tracks[key] = {
            "ready": not missing,
            "missing": missing,
            "packages": list(spec["packages"]),
            "install_hint": INSTALL_COMMANDS[spec["install"]],
        }
    return tracks


def _check_python_packages() -> dict:
    result = evaluate_python_packages(_discover_python_packages())
    return {"name": "python_packages", **result}


def _check_credential_files(root: Path | None = None) -> dict:
    """Report credential file presence using existence checks only.

    The files are never opened, parsed or echoed: ``is_file()`` is the only
    operation, so secret values can never reach doctor output.
    """
    base = Path(root) if root is not None else ROOT
    files = [
        {"path": rel, "exists": (base / rel).is_file()}
        for rel in CREDENTIAL_FILES
    ]
    return {
        "name": "credential_files",
        "ok": True,
        "mode": "existence_only",
        "read_contents": False,
        "present": [item["path"] for item in files if item["exists"]],
        "missing": [item["path"] for item in files if not item["exists"]],
        "files": files,
    }


def _check_track_readiness() -> dict:
    packages = _check_python_packages()
    return {
        "name": "track_readiness",
        "ok": True,
        **evaluate_track_readiness(packages),
    }


def run(json_output: bool = False) -> int:
    checks = [
        _check_python(),
        _check_node(),
        _check_ffmpeg(),
        _check_ffprobe(),
        _check_tool("git", ["--version"]),
        _check_easel_checkout(),
        _check_repo_layout(),
        _check_python_packages(),
        _check_credential_files(),
        _check_track_readiness(),
    ]

    overall_ok = all(c.get("ok") for c in checks)

    if json_output:
        print(json.dumps({"ok": overall_ok, "checks": checks}, indent=2))
    else:
        print(_cyan("=== X-SuperPlay-ContentOps doctor ==="))
        for c in checks:
            mark = _green("OK ") if c.get("ok") else _red("FAIL")
            print(f"[{mark}] {c.get('name')}")
            for k, v in c.items():
                if k in ("name", "ok"):
                    continue
                print(f"        {k}: {v}")
        print()
        if overall_ok:
            print(_green("All checks passed."))
        else:
            print(_red("Some checks failed. See above."))

    return 0 if overall_ok else 1


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    sys.exit(run(json_output=args.json))


if __name__ == "__main__":
    main()