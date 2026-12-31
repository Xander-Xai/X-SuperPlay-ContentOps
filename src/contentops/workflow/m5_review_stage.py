"""M5 human-review receipt stage (Issue #140 slice).

The stage records automated QC context and a pending review receipt only. It
never approves production or publication; bundle changes revoke prior review.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from contentops.paths import relative_label


def current_quality_evidence(project: Path, target: str, video_sha: str) -> dict | None:
    """Exact current technical, visual and contact-sheet evidence.

    Merely finding old PASS labels in a directory is insufficient. The visual
    gate must select the same file and fresh contact sheet. These digests are
    then bound into the production and named human review receipts, so a later
    change to either verdict cannot retain an old approval.
    """
    from contentops.workflow.m5_transaction import _safe, _sha, VideoTransactionError
    from contentops.media.qc_canonical import CURRENCY_CURRENT, QC_CANONICAL_SCHEMA
    try:
        project = project.resolve(strict=True)
        if (not isinstance(target, str) or not target.startswith("project://final/")
                or not target.lower().endswith(".mp4")
                or not isinstance(video_sha, str) or not re.fullmatch(r"[0-9a-f]{64}", video_sha)):
            return None
        video = _safe(project, target.removeprefix("project://"))
        if _sha(video) != video_sha:
            return None
        refs = {"technical_qc": f"receipts/qc-report-{video.stem}.json",
                "visual_gate": "receipts/visual-gate.json",
                "visual_qc": "receipts/visual-qc.json",
                "contact_sheet": "receipts/visual-contact-sheet.png"}
        paths = {name: _safe(project, ref) for name, ref in refs.items()}
        qc, gate, visual = (json.loads(paths[name].read_text(encoding="utf-8"))
                           for name in ("technical_qc", "visual_gate", "visual_qc"))
        hashes = {name + "_sha256": _sha(path) for name, path in paths.items()}
        if (not isinstance(qc, dict) or qc.get("schema") != QC_CANONICAL_SCHEMA
                or qc.get("currency") != CURRENCY_CURRENT or qc.get("overall") not in {"PASS", "WARN"}
                or qc.get("graded_target") != target or qc.get("graded_video_sha256") != video_sha
                or (qc.get("m5_checks") or {}).get("blocked") is not False
                or (qc.get("m5_checks") or {}).get("audio_stream") is not True
                or not isinstance(gate, dict) or gate.get("schema") != "contentops.visual-gate/v1"
                or gate.get("state") not in {"PASS", "WARN"}
                or gate.get("video_sha256") != video_sha
                or gate.get("contact_sheet") != "project://" + refs["contact_sheet"]
                or gate.get("contact_sheet_sha256") != hashes["contact_sheet_sha256"]
                or gate.get("visual_qc_sha256") != hashes["visual_qc_sha256"]
                or not isinstance(visual, dict) or visual.get("video_sha256") != video_sha
                or visual.get("status") not in {"PASS", "WARN"}
                or visual.get("contact_sheet_sha256") != hashes["contact_sheet_sha256"]
                or gate.get("frame_sampling") != visual["status"]
                or type(gate.get("frame_sampling_failures")) is not int
                or not 0 <= gate["frame_sampling_failures"] <= 3
                or gate["frame_sampling_failures"] != (visual.get("summary") or {}).get("extraction_failures")):
            return None
        for name, value in (("technical_qc", qc), ("visual_gate", gate), ("visual_qc", visual)):
            if json.loads(paths[name].read_text(encoding="utf-8")) != value:
                return None
        if _sha(video) != video_sha or any(_sha(path) != hashes[name+"_sha256"] for name, path in paths.items()):
            return None
        return {"schema": "contentops.video-quality-evidence/v1", "video_sha256": video_sha, **hashes}
    except (OSError, ValueError, TypeError, AttributeError, KeyError, VideoTransactionError):
        return None


def current_human_review(project: Path, root: Path, *, video: Path,
                         selection: dict | None = None) -> dict:
    """The sole current-video approval predicate; never a publication receipt."""
    from contentops.workflow.m5_transaction import _safe, _sha, check_final, VideoTransactionError
    pending = {"approved": False, "reason": "VIDEO_REVIEW_REQUIRED", "review_sha256": None}
    try:
        project = project.resolve(strict=True)
        path = _safe(project, "receipts/human-review.json")
        raw = path.read_bytes()
        review = json.loads(raw.decode("utf-8"))
        target = f"project://final/{video.name}"
        digest = _sha(video)
        stamp = datetime.fromisoformat(str(review.get("reviewed_at") or "").replace("Z", "+00:00"))
        if (not isinstance(review, dict) or review.get("decision") not in {"APPROVE", "APPROVED"}
                or review.get("state") not in {"APPROVED", "CONTENT_REVIEWED"}
                or review.get("production_ready") is not True
                or review.get("hard_fail") is True
                or not isinstance(review.get("reviewer"), str) or not review["reviewer"].strip()
                or stamp.tzinfo is None or stamp > datetime.now(timezone.utc)):
            return {**pending, "reason": "VIDEO_REVIEW_INCOMPLETE"}
        if review.get("video_target") != target or review.get("video_sha256") != digest:
            return {**pending, "reason": "VIDEO_REVIEW_STALE"}
        identity = review.get("final_identity")
        if not check_final(project, identity, target):
            return {**pending, "reason": "VIDEO_REVIEW_STALE"}
        proof = current_quality_evidence(project, target, digest)
        if not proof or review.get("quality_evidence") != proof:
            return {**pending, "reason": "VIDEO_REVIEW_STALE"}
        if selection is not None and (
                selection.get("final_identity") != identity
                or selection.get("target") != target
                or selection.get("sha256") != digest
                or selection.get("quality_evidence") != proof):
            return {**pending, "reason": "VIDEO_REVIEW_STALE"}
        if path.read_bytes() != raw:
            return {**pending, "reason": "VIDEO_REVIEW_STALE"}
        return {"approved": True, "reason": "CONTENT_REVIEW_APPROVED",
                "review_sha256": hashlib.sha256(raw).hexdigest()}
    except (OSError, ValueError, TypeError, AttributeError, KeyError, VideoTransactionError):
        return pending


def stage_review(
    project: Path,
    slug: str,
    qc: Dict[str, Any],
    bundle: Optional[Dict[str, Any]] = None,
    *,
    read_json_or_none: Callable[[Path], Any],
    write_json: Callable[[Path, Dict[str, Any]], None],
) -> Dict[str, Any]:
    """Write a pending human-review receipt bound to the current Bundle."""
    report = qc["report"]
    video_target = f"project://final/{slug}.mp4"
    video_sha = (report.get("graded_video_sha256")
                 if report.get("graded_target") == video_target else None)
    fails = [c["id"] for c in report.get("checks", []) if c.get("severity") == "FAIL"]
    warns = [c["id"] for c in report.get("checks", []) if c.get("severity") == "WARN"]
    bundle_id = (bundle or {}).get("bundle_id")
    bundle_sha = (bundle or {}).get("bundle_sha256")

    # A review is bound to the Bundle bytes it saw. If those bytes moved, the
    # old review is revoked rather than left standing next to fresh evidence.
    previous = read_json_or_none(project / "receipts" / "human-review.json")
    revoked = None
    if previous:
        reviewed = previous.get("reviewer") or previous.get("decision")
        bundle_changed = bundle_sha is not None and previous.get("bundle_sha256") != bundle_sha
        video_changed = previous.get("video_sha256") and (
            previous.get("video_target") != video_target or previous["video_sha256"] != video_sha)
        if reviewed and (bundle_changed or video_changed):
            revoked = previous

    voice_check = next((check for check in report.get("checks", [])
                        if check.get("id") == "voice_quality_declared"), {})
    voice_quality = (voice_check.get("voice_quality")
                     or voice_check.get("voice_provider") or "unknown")

    caption_check = next((check for check in report.get("checks", [])
                          if check.get("id") == "subtitle_burned_or_track"), {})
    storyboard = read_json_or_none(project / "script" / "storyboard.json") or {}
    recorded_engine = storyboard.get("engine") if isinstance(storyboard, dict) else None
    if not isinstance(recorded_engine, str) or not recorded_engine.strip():
        recorded_engine = "ffmpeg"
    payload = {
        "caption_layout_advice": caption_check.get("layout_advice"),
        **({"final_identity": qc["final_identity"]} if qc.get("final_identity") else {}),
        "quality_evidence": current_quality_evidence(project, video_target, video_sha),
        "project": relative_label(project),
        "video": f"{relative_label(project)}/final/{slug}.mp4",
        "video_target": video_target,
        "video_sha256": video_sha,
        "engine": recorded_engine,
        "voice_quality": voice_quality,
        "bundle_id": bundle_id,
        "bundle_sha256": bundle_sha,
        "production_ready": False,
        "state": "PENDING_FOUNDER_REVIEW",
        "auto_qc_result": report.get("overall"),
        "auto_qc_checks": len(report.get("checks", [])),
        "auto_qc_fails": fails,
        "auto_qc_warns": warns,
        "reviewer": None,
        "reviewed_at": None,
        "scores": None,
        "decision": None,
        "note": "scores are null until a human fills them; this file is not an approval",
    }
    if revoked:
        payload["review_revoked_reason"] = (
            "BUNDLE_CHANGED" if bundle_sha is not None and revoked.get("bundle_sha256") != bundle_sha
            else "VIDEO_CHANGED_OR_UNBOUND")
        payload["revoked_review"] = {
            key: revoked.get(key)
            for key in ("reviewer", "reviewed_at", "decision", "bundle_sha256")
        }
    write_json(project / "receipts" / "human-review.json", payload)
    return payload
