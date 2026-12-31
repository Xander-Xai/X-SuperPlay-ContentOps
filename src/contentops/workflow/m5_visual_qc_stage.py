"""M5 automated visual-QC stage (Issue #140 slice)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict, Optional


def stage_visual_qc(
    project: Path,
    slug: str,
    *,
    repo_root: Path,
    python_executable: Callable[[], str],
    hidden_run: Callable[..., Any],
    run_qc: Callable[..., Dict[str, Any]],
    file_sha256: Callable[[Path], str],
    read_json_or_none: Callable[[Path], Optional[Dict[str, Any]]],
    write_json: Callable[[Path, Dict[str, Any]], None],
    blocked_error: type[Exception],
) -> Dict[str, Any]:
    """Sample fixed-interval frames and interpret the local visual gate.

    The Huashu film gate is used when its runtime is installed; otherwise the
    repository's own frame-sampling evidence (``qc_visual``) is the gate. A
    missing Huashu runtime is no longer a block: the shot-spec main chain does
    not depend on it. Incomplete frame sampling is still BLOCKED.
    """
    from contentops.media.visual_gate import evaluate_film_gate

    video = project / "final" / f"{slug}.mp4"
    if not video.is_file():
        raise blocked_error("visual QC requires the composed final video")
    video_sha = file_sha256(video)
    receipts = project / "receipts"
    visual_receipt_path = receipts / "visual-gate.json"
    contact_sheet = receipts / "visual-contact-sheet.png"
    visual_qc_path = receipts / "visual-qc.json"

    emitted = run_qc(project, target=f"{slug}.mp4")
    visual_qc = read_json_or_none(visual_qc_path)
    if (not isinstance(emitted, dict) or emitted.get("diagnostic_only")
            or emitted.get("status") not in {"PASS", "WARN"} or visual_qc != emitted):
        visual_qc = None
    if visual_qc is not None:
        recorded_video = visual_qc.get("video")
        try:
            same_video = bool(recorded_video) and Path(recorded_video).resolve() == video.resolve()
        except (OSError, RuntimeError):
            same_video = False
        if (not same_video or visual_qc.get("video_sha256") != video_sha
                or not contact_sheet.is_file()
                or visual_qc.get("contact_sheet_sha256") != file_sha256(contact_sheet)
                or file_sha256(video) != video_sha):
            visual_qc = None
    if visual_qc is not None:
        if visual_qc.get("contact_sheet") and contact_sheet.is_file():
            visual_qc["contact_sheet"] = "project://receipts/visual-contact-sheet.png"
        visual_qc.pop("project", None)
        visual_qc.pop("video", None)
        write_json(visual_qc_path, visual_qc)
    frame_summary = (visual_qc or {}).get("summary") or {}
    frame_sampling_valid = (
        visual_qc is not None
        and visual_qc.get("status") in {"PASS", "WARN"}
        and contact_sheet.is_file()
        and frame_summary.get("extraction_failures", 10) <= 3
    )

    from qc_video import _expected_canvas
    try:
        width, height, _ = _expected_canvas(project)
    except ValueError as exc:
        raise blocked_error("visual QC target is not validated: " + str(exc)) from None
    vertical = "yes" if height > width else "no"

    # The Huashu film gate is calibrated for Huashu motion renders; it is used
    # only when this project's recorded renderer is a Huashu backend. Every
    # other renderer (shot-spec main chain, FFmpeg compose, Easel) is graded by
    # the repository's own frame-sampling evidence below.
    engine = ""
    try:
        storyboard = json.loads((project / "script" / "storyboard.json")
                                .read_text(encoding="utf-8"))
        if isinstance(storyboard, dict) and isinstance(storyboard.get("engine"), str):
            engine = storyboard["engine"].strip().lower()
    except (OSError, ValueError):
        engine = ""
    if not engine:
        try:
            from contentops.workflow import motion_backend

            engine = str(motion_backend.resolve_motion_backend(project, repo_root)
                         .get("effective_backend") or "").strip().lower()
        except Exception:  # noqa: BLE001 - unknown route uses the local gate
            engine = ""
    from contentops.media.animation_backend import HUASHU_BACKENDS

    runtime = None
    gate_script = None
    if engine in {str(name).lower() for name in HUASHU_BACKENDS}:
        try:
            from contentops.media.huashu_runtime import find_runtime

            runtime = find_runtime(repo_root)
        except Exception:  # noqa: BLE001 - absence falls back to the local gate
            runtime = None
        gate_script = (runtime / "scripts" / "film_gate.py") if runtime is not None else None

    if gate_script is not None and gate_script.is_file():
        proc = hidden_run(
            [python_executable(), str(gate_script), str(video), "--json",
             "--vertical", vertical, "--no-template"], cwd=str(repo_root), timeout=900,
        )
        try:
            payload = json.loads(proc.stdout or "")
        except (TypeError, ValueError):
            payload = {}
        result = evaluate_film_gate(payload, proc.returncode)
        gate_source = "huashu_film_gate"
    else:
        status = (visual_qc or {}).get("status")
        summary = (visual_qc or {}).get("summary") or {}
        shot_qc = (visual_qc or {}).get("shot_content_qc") or {}
        if visual_qc is None:
            payload = {"gate_light": "", "verdict": "blocked", "explain":
                       "visual QC frame sampling produced no current receipt"}
            exit_code = 2
        elif status == "PASS":
            payload = {"gate_light": "green", "verdict": "pass"}
            exit_code = 0
        elif status == "WARN":
            payload = {"gate_light": "yellow", "verdict": "pass"}
            exit_code = 0
        elif status == "FAIL":
            payload = {"gate_light": "red", "verdict": "red", "explain":
                       "visual QC frame sampling reported FAIL"}
            exit_code = 2
        else:
            payload = {"gate_light": "", "verdict": str(status or "blocked"),
                       "explain": "visual QC frame sampling is incomplete"}
            exit_code = 2
        result = evaluate_film_gate(payload, exit_code)
        metrics = dict(result.get("metrics") or {})
        metrics.update({"gate_source": "local_frame_sampling",
                        "frame_sampling_status": status,
                        "summary": summary,
                        "shot_content_state": shot_qc.get("state")})
        result["metrics"] = metrics
        gate_source = "local_frame_sampling"

    sampling_block_reason = None
    if not frame_sampling_valid and result["state"] not in {"FAIL", "BLOCKED"}:
        result["state"] = "BLOCKED"
        sampling_block_reason = "fixed-interval frame sampling or contact sheet is incomplete"
    result.update({
        "video_sha256": video_sha,
        "gate_source": gate_source,
        "target_orientation": "vertical" if vertical == "yes" else "horizontal",
        "frame_sampling": visual_qc.get("status") if visual_qc else "BLOCKED",
        "frame_sampling_failures": (visual_qc.get("summary") or {}).get("extraction_failures")
        if visual_qc else None,
        "contact_sheet_sha256": file_sha256(contact_sheet) if frame_sampling_valid else None,
        "visual_qc_sha256": file_sha256(visual_qc_path) if frame_sampling_valid else None,
        "contact_sheet": "project://receipts/visual-contact-sheet.png"
        if contact_sheet.is_file() else None,
        "reason": sampling_block_reason or (
            None if result["state"] in {"PASS", "WARN"}
            else ((result.get("metrics") or {}).get("explain")
                  or "visual gate returned an unrecognized result")
        ),
    })
    write_json(visual_receipt_path, result)
    if file_sha256(video) != video_sha:
        result.update({"state": "BLOCKED", "reason": "visual QC input changed"})
        write_json(visual_receipt_path, result)
    if result["state"] in {"BLOCKED", "FAIL"}:
        raise blocked_error(
            f"visual motion gate {result['state']}: "
            f"{result.get('reason') or result.get('gate_light')}"
        )
    return result
