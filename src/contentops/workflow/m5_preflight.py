"""Preflight before high-cost M5 stages: fail closed on missing runtimes.

Checks the repository framing/QC script, the effective motion backend decision
(Remotion clips only; retired renderers are rejected by ``motion_backend``), and
optionally a caller-supplied Easel resolver for legacy compose stages.

This is a presence/config check only. It never runs a render, approves the film
or authorises publication, and it writes no absolute host paths into the receipt.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional

PREFLIGHT_SCHEMA = "contentops.m5-preflight/v1"
VISUAL_QC_SCRIPT = Path("scripts") / "qc_visual.py"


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
    from contentops.workflow import motion_backend

    root = Path(repo_root)
    problems: list[str] = []

    script = root / VISUAL_QC_SCRIPT
    script_present = script.is_file()
    if not script_present:
        problems.append("VISUAL_QC_RUNTIME_MISSING:scripts/qc_visual.py")

    motion: Dict[str, Any] = {"state": "NOT_CHECKED"}
    if project is not None:
        try:
            motion = motion_backend.resolve_motion_backend(
                project, root, config=config)
        except ValueError as exc:
            motion = {"schema": motion_backend.SCHEMA, "state": "BLOCKED",
                      "problems": [str(exc)]}
            problems.append("MOTION_BACKEND_BLOCKED:" + str(exc))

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
            "easel_runtime": easel,
            "motion_backend": motion,
        },
        "production_ready": False,
        "publish_authorized": False,
        "note": "Preflight checks only that required local QC scripts, supported "
                "motion backend and (when resolved) compose runtime are present. "
                "It does not render or approve the film.",
    }


def _default_write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")


def run_preflight(
    project: Path,
    repo_root: Path,
    *,
    config: Optional[Mapping[str, Any]] = None,
    resolve_easel: Optional[Callable[[], Dict[str, Any]]] = None,
    environ: Optional[Mapping[str, str]] = None,
    home: Optional[Path] = None,
    write_json: Optional[Callable[[Path, Dict[str, Any]], None]] = None,
    blocked_error: type[Exception] = RuntimeError,
) -> Dict[str, Any]:
    """Evaluate preflight, write ``receipts/m5-preflight.json`` and fail closed."""
    payload = evaluate_preflight(repo_root, project=project, config=config,
                                 resolve_easel=resolve_easel,
                                 environ=environ, home=home)
    writer = write_json or _default_write_json
    writer(Path(project) / "receipts" / "m5-preflight.json", payload)
    if payload["state"] != "READY":
        raise blocked_error("M5 preflight blocked: " + "; ".join(payload["problems"]))
    return payload
