"""Preflight before high-cost M5 stages: fail closed on missing runtimes.

Issue #256 AC4, extended by Issue #550 T2. Visual QC needs the repository
framing script; the selected renderer is probed through the engine registry
(Huashu keeps its own versioned runtime + ``scripts/film_gate.py`` probe);
the main chain composes with FFmpeg, and a pinned Easel runtime is required
only when a project opts in with ``compose.engine: easel``. Discovering a
missing runtime only after expensive generation wastes the run, so the same
presence checks run before the first stage.

This is a presence/version check only. It never runs the gate, renders,
approves the film or authorises publication, and it writes no absolute host
paths into the receipt.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional

PREFLIGHT_SCHEMA = "contentops.m5-preflight/v1"
VISUAL_QC_SCRIPT = Path("scripts") / "qc_visual.py"
_VERSION_LINE = re.compile(r"^\s*version:\s*[\"']?([^\"'\s]+)", re.M)
MEDIA_USE_REPAIR_HINT = (
    "install and lock the approved media-use runtime with "
    "scripts/media_use_runtime.py (install, lock), set "
    "CONTENTOPS_MEDIA_USE_RUNTIME_LOCK to the verified lock file, or set "
    "media_use.enabled: false in project.yaml"
)


def _media_use_enabled(project: Optional[Path],
                       config: Optional[Mapping[str, Any]]) -> bool:
    """Whether the project declares an enabled local media-use stage."""
    data: Any = config
    if data is None and project is not None:
        path = Path(project) / "project.yaml"
        try:
            import yaml

            data = (yaml.safe_load(path.read_text(encoding="utf-8"))
                    if path.is_file() else {})
        except Exception:  # noqa: BLE001 - unreadable is not enabled
            data = {}
    if not isinstance(data, Mapping):
        return False
    settings = data.get("media_use")
    return isinstance(settings, Mapping) and settings.get("enabled") is True


def _media_use_runtime_check(
    environ: Optional[Mapping[str, str]],
) -> Dict[str, Any]:
    """Verify the local media-use runtime without executing any external tool."""
    env = os.environ if environ is None else environ
    try:
        from contentops.media.media_use_adapter import (
            ENV_BASELINE,
            ENV_RUNTIME_LOCK,
            verify_runtime_lock,
        )

        lock_value = str(env.get(ENV_RUNTIME_LOCK) or "").strip()
        baseline_value = str(env.get(ENV_BASELINE) or "").strip()
        runtime = verify_runtime_lock(
            Path(lock_value).expanduser() if lock_value else None,
            baseline_path=(Path(baseline_value).expanduser()
                           if baseline_value else None),
        )
    except Exception:  # noqa: BLE001 - a crashing probe is not a pass
        return {"state": "BLOCKED", "runtime_state": "PROBE_FAILED",
                "checked": True, "repair": MEDIA_USE_REPAIR_HINT}
    state = str(getattr(runtime, "state", "UNKNOWN") or "UNKNOWN")
    if bool(getattr(runtime, "trusted", False)):
        return {"state": "OK", "runtime_state": state, "checked": True}
    return {"state": "BLOCKED", "runtime_state": state,
            "checked": True, "repair": MEDIA_USE_REPAIR_HINT}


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
    probe_huashu = False
    skip_reason: Optional[str] = "NO_PROJECT"
    effective_backend: Optional[str] = None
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
                skip_reason = "MOTION_DISABLED"
            elif not motion.get("effective_backend"):
                skip_reason = "MOTION_UNSET"
            elif motion["effective_backend"] in HUASHU_BACKENDS:
                probe_huashu = True
                skip_reason = None
            else:
                skip_reason = "NOT_HUASHU_BACKEND"
            if not motion.get("disabled"):
                effective_backend = motion.get("effective_backend")

    # Issue #550 / T2: preflight probes the renderer the project actually
    # selected. A registered shot-spec engine is probed through the same
    # registry seam its renderer uses; Huashu keeps its own runtime probe.
    renderer: Dict[str, Any] = {"engine": effective_backend, "state": "NOT_SELECTED"}
    if effective_backend and not probe_huashu:
        from contentops.media import engine_registry

        try:
            renderer_probe = engine_registry.probe(effective_backend, root)
        except Exception as exc:  # noqa: BLE001 - a crashing probe is not a pass
            renderer_probe = {"available": False, "version": None,
                              "note": f"{type(exc).__name__}: {exc}"}
        renderer = {
            "engine": effective_backend,
            "available": bool(renderer_probe.get("available")),
            "version": renderer_probe.get("version"),
            "note": renderer_probe.get("note") or "",
            "state": "OK" if renderer_probe.get("available") else "BLOCKED",
        }
        if not renderer["available"]:
            problems.append(
                "RENDERER_RUNTIME_MISSING:" + effective_backend + ":"
                + (renderer["note"] or "runtime unavailable"))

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

    media_use: Dict[str, Any] = {"state": "DISABLED", "checked": False}
    if _media_use_enabled(project, config):
        media_use = _media_use_runtime_check(environ)
        if media_use["state"] != "OK":
            problems.append(
                "MEDIA_USE_RUNTIME_UNAVAILABLE:" + media_use["runtime_state"]
                + " — " + MEDIA_USE_REPAIR_HINT)
            media_use["state"] = "BLOCKED"

    # The main chain composes with FFmpeg (``engine_render.py --compose``);
    # Easel is only required when the project opts in with compose.engine.
    composer: Dict[str, Any] = {"engine": None, "state": "NOT_CHECKED"}
    easel: Dict[str, Any] = {"state": "NOT_CHECKED", "reasons": []}
    from contentops.workflow import renderer_route

    try:
        compose_engine: Optional[str] = renderer_route.resolve_compose_engine(
            Path(project) if project is not None else root, config=config,
            blocked_error=ValueError)
    except ValueError as exc:
        compose_engine = None
        problems.append(str(exc))
    if compose_engine == "ffmpeg":
        from contentops.media import engine_registry

        ffmpeg_probe = engine_registry.probe("ffmpeg", root)
        composer = {"engine": "ffmpeg",
                    "available": bool(ffmpeg_probe.get("available")),
                    "note": ffmpeg_probe.get("note") or "",
                    "state": "OK" if ffmpeg_probe.get("available") else "BLOCKED"}
        if not composer["available"]:
            problems.append(
                "COMPOSE_RUNTIME_MISSING:ffmpeg:"
                + (composer["note"] or "ffmpeg/ffprobe not found on PATH"))
    elif compose_engine == "easel":
        composer = {"engine": "easel", "state": "NOT_CHECKED"}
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
            composer = {"engine": "easel", "state": easel["state"]}
        else:
            composer = {"engine": "easel", "state": "NOT_CHECKED"}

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
            "renderer": renderer,
            "composer": composer,
            "media_use_runtime": media_use,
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
