"""M5 video finalization chain (Issue #460 slice).

Runs compose, optional avatar bookend post-processing, final identity and
technical QC, visual QC, quality-evidence binding and the pending human-review
receipt. All stage callables, I/O helpers, the audio probe and the blocked error
type are injected by the compatibility facade so runtime monkeypatch seams and
existing refusal behavior stay unchanged. This module never approves production
or publication.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple


def complete_video_run(
    project: Path,
    slug: str,
    run_stage,
    stages: Dict[str, Any],
    avatar: Optional[Dict[str, Any]],
    *,
    stage_compose: Callable[..., Any],
    compose_avatar_bookends: Callable[..., Any],
    stage_qc: Callable[..., Any],
    stage_visual_qc: Callable[..., Any],
    stage_review: Callable[..., Any],
    has_audio: Callable[[Path], bool],
    read_json_or_none: Callable[[Path], Any],
    write_json: Callable[[Path, Dict[str, Any]], None],
    blocked_error: type[Exception],
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Existing final stages, with one identity and no best-effort approval."""
    if avatar is not None and avatar.get("state") != "READY":
        raise blocked_error("VIDEO_AVATAR_REQUIRED_NOT_READY")
    compose = run_stage("compose", stage_compose, project, slug)
    composed_avatar = None
    if avatar is not None and avatar.get("state") == "READY":
        try:
            composed_avatar = run_stage(compose_avatar_bookends.__name__,
                                        compose_avatar_bookends, project, slug, avatar,
                                        project / "final" / f"{slug}.mp4")
            if not isinstance(composed_avatar, dict) or composed_avatar.get("state") != "COMPOSED":
                raise blocked_error("VIDEO_AVATAR_POSTPROCESS_NOT_COMPLETE")
            stages["avatar_compose"] = composed_avatar
        except blocked_error as exc:
            stages["avatar_compose"] = {"state": "BLOCKED", "reason": str(exc),
                                         "production_ready": False}
            avatar_receipt = read_json_or_none(project / "receipts" / "avatar-bookends.json") or {}
            avatar_receipt["compose_blocked_reason"] = str(exc)
            write_json(project / "receipts" / "avatar-bookends.json", avatar_receipt)
            raise
    stages["compose"] = {"state": "OK", "video": compose.get("video"),
                         "receipt": "receipts/compose.json",
                         "compose_attempt": compose.get("compose_attempt")}
    from contentops.workflow.m5_transaction import final_identity, check_final
    identity = final_identity(project, slug, compose, composed_avatar)
    qc = run_stage("qc", stage_qc, project, slug)
    report = qc["report"]
    if (report.get("graded_target") != identity["target"]
            or report.get("graded_video_sha256") != identity["video_sha256"]
            or not check_final(project, identity, identity["target"])):
        raise blocked_error("VIDEO_FINAL_QC_IDENTITY_MISMATCH")
    from contentops.media.qc_verdict import judge_technical_qc, project_is_account_bound
    if judge_technical_qc(report, has_audio=has_audio(project / "final" / f"{slug}.mp4"),
                          account_bound=project_is_account_bound(project),
                          graded_target=identity["target"])["blocked"]:
        raise blocked_error("VIDEO_FINAL_TECHNICAL_QC_BLOCKED")
    qc["final_identity"] = identity
    stages["qc"] = {"overall": qc["report"].get("overall"),
                    "audio": qc["report"]["m5_checks"]["audio_stream"]}
    visual = run_stage("visual_qc", stage_visual_qc, project, slug)
    if (visual.get("video_sha256") != identity["video_sha256"]
            or not check_final(project, identity, identity["target"])):
        raise blocked_error("VIDEO_FINAL_VISUAL_IDENTITY_MISMATCH")
    stages["visual_qc"] = {
        "state": visual["state"], "gate_light": visual.get("gate_light"),
        "receipt": "receipts/visual-gate.json",
        "contact_sheet": visual.get("contact_sheet"),
    }
    from contentops.workflow.m5_review_stage import current_quality_evidence
    quality = current_quality_evidence(project, identity["target"], identity["video_sha256"])
    if quality is None:
        raise blocked_error("VIDEO_FINAL_QUALITY_EVIDENCE_REQUIRED")
    review = run_stage("human_review_package", stage_review, project, slug, qc,
                       bundle=stages.get("bundle"))
    if (review.get("final_identity") != identity
            or review.get("quality_evidence") != quality
            or review.get("video_sha256") != identity["video_sha256"]
            or not check_final(project, identity, identity["target"])):
        raise blocked_error("VIDEO_FINAL_REVIEW_IDENTITY_MISMATCH")
    return identity, review


_complete_video_run = complete_video_run
