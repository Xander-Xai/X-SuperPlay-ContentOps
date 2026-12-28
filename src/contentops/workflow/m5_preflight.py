"""Preflight before high-cost M5 stages: fail closed on missing runtimes.

Issue #256 AC4. Visual QC needs the repository framing script and a versioned
local Huashu installation with ``scripts/film_gate.py``; compose needs a
resolvable pinned Easel runtime. Discovering either only after a full compose
wastes the expensive generation and leaves a half-finished project, so the
same presence checks run before the first stage.

This is a presence/version check only. It never runs the gate, renders,
approves the film or authorises publication, and it writes no absolute host
paths into the receipt.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional

PREFLIGHT_SCHEMA = "contentops.m5-preflight/v1"
VISUAL_QC_SCRIPT = Path("scripts") / "qc_visual.py"
_VERSION_LINE = re.compile(r"^\s*version:\s*[\"']?([^\"'\s]+)", re.M)


def _skill_version(skill_md: Path) -> Optional[str]:
    try:
        text = skill_md.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    match = _VERSION_LINE.search(text)
    return match.group(1) if match else None


def evaluate_preflight(
    repo_root: Path,
    *,
    project: Optional[Path] = None,
    config: Optional[Mapping[str, Any]] = None,
    resolve_easel: Optional[Callable[[], Dict[str, Any]]] = None,
    environ: Optional[Mapping[str, str]] = None,
    home: Optional[Path] = None,
) -> Dict[str, Any]:
    """Return a receipt-ready preflight record; never raises for absence."""
    from contentops.media.huashu_runtime import find_runtime
    from contentops.workflow import motion_backend

    root = Path(repo_root)
    problems: list[str] = []

    script = root / VISUAL_QC_SCRIPT
    script_present = script.is_file()
    if not script_present:
        problems.append("VISUAL_QC_RUNTIME_MISSING:scripts/qc_visual.py")

    motion: Dict[str, Any] = {"state": "NOT_CHECKED"}
    probe_huashu = True
    if project is not None:
        from contentops.media.animation_backend import HUASHU_BACKENDS

        try:
            motion = motion_backend.resolve_motion_backend(
                project, root, config=config)
        except ValueError as exc:
            motion = {"schema": motion_backend.SCHEMA, "state": "BLOCKED",
                      "problems": [str(exc)]}
            problems.append("MOTION_BACKEND_BLOCKED:" + str(exc))
        else:
            if motion.get("disabled"):
                probe_huashu = False
                skip_reason = "MOTION_DISABLED"
            elif not motion.get("effective_backend"):
                probe_huashu = False
                skip_reason = "MOTION_UNSET"
            elif motion["effective_backend"] not in HUASHU_BACKENDS:
                probe_huashu = False
                skip_reason = "NOT_HUASHU_BACKEND"
            else:
                skip_reason = None

    huashu: Dict[str, Any] = {"found": False, "version": None, "film_gate": False}
    if not probe_huashu:
        huashu["skipped_reason"] = skip_reason
    else:
        try:
            runtime = find_runtime(root, environ=environ, home=home)
        except (OSError, RuntimeError):
            problems.append(
                "HUASHU_RUNTIME_MISSING:no supported local Huashu Art Motion installation")
        else:
            huashu["found"] = True
            version = _skill_version(runtime / "SKILL.md")
            if not version:
                problems.append("HUASHU_RUNTIME_UNVERSIONED:SKILL.md declares no version")
            huashu["version"] = version
            gate = runtime / "scripts" / "film_gate.py"
            if gate.is_file():
                huashu["film_gate"] = True
            else:
                problems.append("HUASHU_FILM_GATE_MISSING:scripts/film_gate.py")

    easel: Dict[str, Any] = {"state": "NOT_CHECKED", "reasons": []}
    if resolve_easel is not None:
        try:
            result = resolve_easel() or {}
        except Exception as exc:  # noqa: BLE001 - a crashing resolver is not a pass
            result = {"status": "BLOCKED",
                      "reasons": [f"resolver error: {type(exc).__name__}"]}
        if result.get("status") == "OK":
            easel = {
                "state": "OK",
                "engine_id": result.get("engine_id"),
                "tag": result.get("tag"),
                "commit": result.get("commit"),
            }
        else:
            reasons = [str(item) for item in (result.get("reasons") or ["unknown"])]
            easel = {"state": "BLOCKED", "reasons": reasons}
            problems.append("EASEL_RUNTIME_BLOCKED:" + "; ".join(reasons))

    return {
        "schema": PREFLIGHT_SCHEMA,
        "state": "BLOCKED" if problems else "READY",
        "problems": problems,
        "checks": {
            "visual_qc_script": {"path": VISUAL_QC_SCRIPT.as_posix(),
                                 "present": script_present},
            "huashu_runtime": huashu,
            "easel_runtime": easel,
            "motion_backend": motion,
        },
        "production_ready": False,
        "publish_authorized": False,
        "note": "Preflight checks only that required local runtimes are present "
                "and versioned before compose. It does not run the gate, render "
                "or approve the film.",
    }


def _default_write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")


def run_preflight(
    project: Path,
    repo_root: Path,
    *,
    resolve_easel: Optional[Callable[[], Dict[str, Any]]] = None,
    environ: Optional[Mapping[str, str]] = None,
    home: Optional[Path] = None,
    write_json: Optional[Callable[[Path, Dict[str, Any]], None]] = None,
    blocked_error: type[Exception] = RuntimeError,
) -> Dict[str, Any]:
    """Evaluate preflight, write ``receipts/m5-preflight.json`` and fail closed."""
    payload = evaluate_preflight(repo_root, project=project,
                                 resolve_easel=resolve_easel,
                                 environ=environ, home=home)
    writer = write_json or _default_write_json
    writer(Path(project) / "receipts" / "m5-preflight.json", payload)
    if payload["state"] != "READY":
        raise blocked_error("M5 preflight blocked: " + "; ".join(payload["problems"]))
    return payload
