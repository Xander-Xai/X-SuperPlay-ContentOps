"""Engine-neutral technical QC stage (canonical QC verdict + receipt)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict


def stage_qc(
    project: Path,
    slug: str,
    *,
    repo_root: Path,
    run_qc: Callable[..., Dict[str, Any]],
    has_audio: Callable[[Path], bool],
    write_json: Callable[[Path, Dict[str, Any]], None],
    blocked_error: type[Exception],
) -> Dict[str, Any]:
    """Run technical QC, persist the canonical verdict, and refuse blockers."""
    from contentops.media.qc_canonical import (
        CURRENCY_CURRENT,
        canonical_qc_report,
        matches_graded_video,
        render_canonical_qc_markdown,
    )
    from contentops.media.qc_verdict import judge_technical_qc, project_is_account_bound

    # Call the same QC core in-process. The enclosing production ContextVar
    # owns the lock; an independently invoked CLI cannot borrow this scope.
    emitted = run_qc(project, target=f"{slug}.mp4")
    if (not isinstance(emitted, dict) or emitted.get("state") == "BLOCKED"
            or emitted.get("diagnostic_only")):
        reason = emitted.get("reason", "no current verdict") if isinstance(emitted, dict) else "no current verdict"
        raise blocked_error("QC_PROCESS_FAILED: " + str(reason))
    report_path = project / "receipts" / f"qc-report-{slug}.json"
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise blocked_error("QC_PROCESS_NO_CURRENT_REPORT: no usable fresh receipt") from None
    if emitted != report:
        raise blocked_error("QC_PROCESS_NO_CURRENT_REPORT: retained receipt is not a new verdict")
    video = project / "final" / f"{slug}.mp4"
    graded_target = f"project://final/{slug}.mp4"
    if report.get("overall") in ("PASS", "WARN") and not matches_graded_video(report, video):
        raise blocked_error("QC_VIDEO_IDENTITY_REQUIRED: rerun QC on the current rendered bytes")
    audio = has_audio(video)
    canonical = canonical_qc_report(
        report, repo_root=repo_root, project_root=project,
        graded_target=graded_target, currency=CURRENCY_CURRENT,
    )
    canonical["project"] = (
        project.relative_to(repo_root).as_posix() if project.is_relative_to(repo_root) else "project://"
    )
    judged = dict(canonical)
    declared = report.get("graded_target")
    if declared not in (None, "", graded_target):
        judged["graded_target"] = declared
    decision = judge_technical_qc(
        judged, has_audio=audio,
        account_bound=project_is_account_bound(project),
        graded_target=graded_target,
    )
    canonical["m5_checks"] = {
        "audio_stream": audio,
        "overall": decision["overall"],
        "blocked": decision["blocked"],
        "reason": decision["reason"],
        "historical_exception": decision["historical_exception"],
        "production_ready": False,
        "publish_authorized": False,
    }
    canonical["production_ready"] = False
    canonical["publish_authorized"] = False
    write_json(report_path, canonical)
    (project / "receipts" / f"qc-report-{slug}.md").write_text(
        render_canonical_qc_markdown(canonical, project_name=project.name), encoding="utf-8"
    )
    if decision["blocked"]:
        raise blocked_error("QC failed: " + json.dumps(canonical["m5_checks"]))
    return {"report": canonical, "video": str(video)}
