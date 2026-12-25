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


# The existing QUALITY-STANDARD 100-point scorecard, shared by M5 and its
# manual-review sheet. The creator supplies these values; no automated gate
# assigns or raises a score.
VIDEO_REVIEW_WEIGHTS = {
    "hook": 15, "information_density": 15, "evidence_quality": 15,
    "voice_naturalness": 15, "visual_quality": 15, "pacing": 10,
    "platform_fit": 10, "trustworthiness": 5,
}


def delivery_context(project: Path, root: Path) -> dict | None:
    """Re-read the portable identity of the episode, account and actual Bundle.

    No named account, invalid/missing declared bundle, or an unbound old
    production is never evidence for a platform handoff. No external calls.
    """
    import yaml
    from contentops.content_kernel.handoff import handoff_filename, verify_bundle_unchanged
    from contentops.workflow.copy_review import film_fingerprint

    def sha(path: Path):
        return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None

    try:
        config = project / "project.yaml"
        from contentops.accounts import read_project_config, load_named_account, account_kind, VIDEO, video_duration_range
        data = read_project_config(project)
        from contentops.media.storyboard_adapter import validate_dub_audio_strategy, StoryboardContractError
        try:
            validate_dub_audio_strategy(data)
        except StoryboardContractError:
            return None
        account = data.get("account_slug")
        from contentops.accounts import validate_video_identity
        validate_video_identity(project, account, formal=True)
        profile = load_named_account(root, account)
        if account_kind(profile) != VIDEO:
            return None
        dna = sha(root / "config" / "accounts" / (account + ".json"))
        if not dna:
            return None
        bundle = None
        if data.get("content_bundle") is not None:
            handoff = json.loads((project / "receipts" / handoff_filename("VIDEO")).read_text(encoding="utf-8"))
            verify_bundle_unchanged(handoff, repo_root=root, project_dir=project)
            if not handoff.get("bundle_id") or not handoff.get("bundle_sha256"):
                return None
            bundle = {"id": handoff["bundle_id"], "sha256": handoff["bundle_sha256"]}
        authority = {p: sha(project / p) for p in (
            "00_brief/brief.json", "00_brief/evidence-pack.json", "00_brief/source-permissions.json",
            "sources/assets.json", "sources/source-refs.json", "script/asset-map.json",
            "script/storyboard.json")}
        # Bind the current account duration contract so old approvals made
        # before the migrated account-range gate cannot be reused.
        if (profile.get("narrative") or {}).get("target_duration_s") is not None:
            authority["account_duration_contract"] = {"basis": "account-dna-measured/v1",
                                                       "range_s": list(video_duration_range(profile))}
        manifest_path = project / "sources/assets.json"
        if manifest_path.is_file():
            from contentops.media.stock_selection import production_manifest_bytes
            stock_projection = production_manifest_bytes(
                project, json.loads(manifest_path.read_text(encoding="utf-8")))
            if stock_projection is not None:
                authority["sources/assets.json"] = hashlib.sha256(stock_projection).hexdigest()
        slot = None
        research = None
        from contentops.platforms.adaptation import is_video_slot_project
        if is_video_slot_project(project, data):
            from contentops.platforms.adaptation import video_slot_context
            slot = video_slot_context(project, root)
            from contentops.workflow import creator_grill, preresearch
            precopy = preresearch.check(project)
            grill = creator_grill.check_creator_grill(project, research_project=project)
            research = {"precopy_state": precopy.get("state"),
                        "precopy_artifacts_sha256": precopy.get("artifacts_sha256"),
                        "precopy_receipt_sha256": sha(project / preresearch.RECEIPT),
                        "grill_state": grill.get("status"),
                        "grill_sha256": grill.get("grill_sha256"),
                        "grill_receipt_sha256": sha(project / creator_grill.RECEIPT)}
        if slot is not None:
            # Prepared slots still expose their identity to the planner; a
            # historical signed film without the new plan cannot masquerade
            # as current production. This changes the old receipt context and
            # the actual review/selection gates below require CURRENT_EXPLICIT.
            authority["ab_roll_plan_state"] = "NEEDS_PLAN"
        script_path = project / "script/script.json"
        script = None
        if script_path.is_file():
            script = json.loads(script_path.read_text(encoding="utf-8"))
            from contentops.workflow.m5_pronunciation import current_authority
            from contentops.workflow.m5_subtitles_stage import current_caption_authority
            lines = script.get("lines") or []
            pronunciation = (current_authority(project, script, sha)
                             if any(isinstance(line, dict) and "pronunciation" in line for line in lines) else None)
            captions = (current_caption_authority(project, script, sha)
                        if any(isinstance(line, dict) and any(k in line for k in
                               ("caption_zh", "caption_en", "caption_exception")) for line in lines) else None)
            if pronunciation is not None:
                authority["pronunciation_review"] = pronunciation
            if captions is not None:
                authority["bilingual_captions"] = captions
            from contentops.media.storyboard_adapter import current_roll_authority, StoryboardContractError
            try:
                rolls = current_roll_authority(project, root, script)
            except StoryboardContractError as exc:
                raise ValueError(str(exc)) from None
            if rolls is not None:
                authority["ab_roll_placements"] = rolls
                if slot is not None:
                    authority["ab_roll_plan_state"] = "CURRENT_EXPLICIT"
        # New/current work cannot reuse a historical SKIPPED or injected detector
        # receipt. Keep pre-existing legacy review contexts distinguishable.
        if (slot is not None or (project / "receipts/production-intent.json").is_file()
                or (project / "00_brief/brief.json").is_file() or (project / "receipts/narration.json").is_file()):
            authority["local_asr_gate"] = {"state": "REQUIRED"}
            board=None
            from contentops.workflow.m5_media_use_stage import current_support_audio, current_project_audio_path
            from contentops.workflow.m5_transaction import _safe
            board_path=_safe(project,"script/storyboard.json")
            if board_path.is_file():
                board=json.loads(board_path.read_text(encoding="utf-8"))
                if (board.get("audio_strategy") not in (None,"DUB_NARRATION") or any(
                        shot.get("audio_mode") not in (None,"dub") or (shot.get("video") and shot.get("audio_mode")!="dub")
                        for shot in board.get("shots") or [])):
                    return None
                authority["audio_contract"]="DUB_NARRATION_CURRENT"
                support=current_support_audio(project,root,data,board)
                if support is not None:
                    authority["support_audio"]=support
                # Prepared/silent diagnostics keep the local gate REQUIRED.
                # Current composed works must select the actual authorized tracks.
                for field,relative,key in (
                        ("narration","assets/voice/narration.wav","selected_narration_sha256"),
                        ("subtitle","assets/captions/default.srt","selected_subtitle_sha256")):
                    if board.get(field):
                        try:
                            authority[key]=sha(current_project_audio_path(project,root,board[field],relative))
                        except (OSError,ValueError,RuntimeError,TypeError):
                            authority[key]=None
            if isinstance(script, dict) and isinstance(script.get("lines"), list):
                from contentops.media.asr_local import current_authority, LocalAsrBlocked
                try:
                    local_gate = current_authority(project, script, account)
                    if (board is None or
                            authority.get("selected_narration_sha256") != local_gate["source"]["audio_sha256"]
                            or not authority.get("selected_subtitle_sha256")
                            or (captions is not None and board.get("subtitle_policy")!="BILINGUAL_SINGLE_LINE")):
                        raise ValueError("CURRENT_A_B_AUDIO_SUBTITLE_REQUIRED")
                    authority["local_asr_gate"] = local_gate
                except (OSError, ValueError, RuntimeError, TypeError, KeyError, AttributeError):
                    pass
        motion = data.get("motion") or {}
        source_only = isinstance(script, dict) and bool(script.get("visual_shots")) and all(
            row.get("roll") and row.get("motion_mode") == "SOURCE" for row in script["visual_shots"])
        if motion.get("shot_plan") or (motion.get("backend") == "hyperframes" and not source_only):
            from contentops.media.hyperframes_import import delivery_authority
            imported = delivery_authority(project, root, data)
            if imported is not None:
                authority["hyperframes_imports"] = imported
        return {"schema": "contentops.video-selection-context/v1", "account": account,
                **({"video_slot": slot, "slot_research": research} if slot is not None else {}),
                "account_dna_sha256": dna, "project_config_sha256": sha(config), "bundle": bundle,
                "film_source_sha256": film_fingerprint(project), "source_authority": authority}
    except (OSError, ValueError, RuntimeError, TypeError, AttributeError, KeyError, yaml.YAMLError):
        return None


def roll_context_ready(context: dict) -> bool:
    """A prepared slot context is useful to plan, but not to hand off an old film."""
    if not context.get("video_slot"):
        return True
    authority = context.get("source_authority") or {}
    return (authority.get("ab_roll_plan_state") == "CURRENT_EXPLICIT"
            and isinstance(authority.get("ab_roll_placements"), dict)
            and bool(authority["ab_roll_placements"]))


def asr_context_ready(context: dict) -> bool:
    gate = (context.get("source_authority") or {}).get("local_asr_gate")
    return gate is None or (isinstance(gate, dict) and gate.get("state") == "CURRENT")


def local_audio_review_ready(review: dict, context: dict, video_sha: str) -> bool:
    gate = (context.get("source_authority") or {}).get("local_asr_gate")
    if gate is None:  # historical unbound evidence stays historical
        return True
    listened = review.get("local_audio_review") or {}
    return (asr_context_ready(context) and listened.get("method") == "HUMAN_LISTENING"
            and listened.get("decision") == "ACCEPTED" and listened.get("reviewer") == review.get("reviewer")
            and listened.get("asr_receipt_sha256") == gate.get("receipt_sha256")
            and listened.get("audio_sha256") == (gate.get("source") or {}).get("audio_sha256")
            and listened.get("video_sha256") == video_sha
            and isinstance(listened.get("notes"), str) and bool(listened["notes"].strip()))


def platform_text_digest(project: Path) -> str | None:
    path = project / "script/platform-copy.json"
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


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
        # New account formal outputs must carry the actual speech span/signal
        # and independently measured A/B quality gates, not old QC labels.
        from qc_video import current_video_quality_required
        if current_video_quality_required(project):
            required_ids = {"audio_present", "voice_not_silence", "narration_audio_timeline", "account_dna_roles",
                            "account_verified_recording_duration", "account_static_hold"}
            by_id = {row.get("id"): row for row in qc.get("checks", []) if isinstance(row, dict)}
            if not all(by_id.get(key, {}).get("ok") is True for key in required_ids) or "account_composition_mix" not in by_id:
                return None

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
        # Detect a concurrently changed receipt between parsing and hashing.
        for name, value in (("technical_qc", qc), ("visual_gate", gate), ("visual_qc", visual)):
            if json.loads(paths[name].read_text(encoding="utf-8")) != value:
                return None
        if _sha(video) != video_sha or any(_sha(path) != hashes[name+"_sha256"] for name,path in paths.items()):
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
        scores = review.get("scores")
        complete = (isinstance(scores, dict) and set(scores) == set(VIDEO_REVIEW_WEIGHTS)
                    and all(type(scores[key]) in {int, float} and math.isfinite(scores[key])
                            and 0 <= scores[key] <= weight for key,weight in VIDEO_REVIEW_WEIGHTS.items()))
        if (not isinstance(review, dict) or review.get("decision") not in {"APPROVE", "APPROVED"}
                or review.get("state") not in {"APPROVED", "CONTENT_REVIEWED"}
                or review.get("production_ready") is not True
                or review.get("hard_fail") is not False or not complete
                or sum(scores.values()) < 80 or review.get("total") != sum(scores.values())
                or not isinstance(review.get("reviewer"), str) or not review["reviewer"].strip()
                or stamp.tzinfo is None or stamp > datetime.now(timezone.utc)):
            return {**pending, "reason": "VIDEO_REVIEW_INCOMPLETE"}
        context = delivery_context(project, root)
        if context and not roll_context_ready(context):
            return {**pending, "reason": "AB_ROLL_PLAN_REQUIRED"}
        if context and not asr_context_ready(context):
            return {**pending, "reason": "CURRENT_LOCAL_ASR_REQUIRED"}
        if context and not local_audio_review_ready(review, context, digest):
            return {**pending, "reason": "CURRENT_AUDIO_HUMAN_LISTENING_REQUIRED"}
        proof = current_quality_evidence(project, target, digest)
        if proof and (context.get("source_authority") or {}).get("local_asr_gate"):
            qpath = _safe(project, f"receipts/qc-report-{video.stem}.json")
            quality = json.loads(qpath.read_text(encoding="utf-8"))
            composition = next((row for row in quality.get("checks",[]) if row.get("id")=="account_composition_mix"), {})
            if composition.get("editorial_review_required"):
                rationale = review.get("composition_review") or {}
                if not (rationale.get("reviewer") == review.get("reviewer") and rationale.get("decision") == "ACCEPTED_CREATOR_VARIATION"
                        and rationale.get("qc_sha256") == _sha(qpath) and isinstance(rationale.get("notes"),str) and rationale["notes"].strip()):
                    return {**pending,"reason":"ACCOUNT_COMPOSITION_EDITORIAL_REVIEW_REQUIRED"}
        identity = review.get("final_identity")
        if (not context or not proof or review.get("quality_evidence") != proof
                or review.get("delivery_context") != context
                or review.get("platform_text_sha256") != platform_text_digest(project)
                or review.get("bundle_id") != (context.get("bundle") or {}).get("id")
                or review.get("bundle_sha256") != (context.get("bundle") or {}).get("sha256")
                or review.get("video_target") != target or review.get("video_sha256") != digest
                or not check_final(project, identity, target)
                or (selection is not None and (selection.get("final_identity") != identity
                        or selection.get("delivery_context") != context
                        or selection.get("quality_evidence") != proof
                        or selection.get("target") != target or selection.get("sha256") != digest))
                or path.read_bytes() != raw):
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

    context = delivery_context(project, Path(__file__).resolve().parents[3])
    payload = {
        **({"final_identity": qc["final_identity"]} if qc.get("final_identity") else {}),
        "delivery_context": context,
        "platform_text_sha256": platform_text_digest(project),
        "quality_evidence": current_quality_evidence(project, video_target, video_sha),
        "project": relative_label(project),
        "video": f"{relative_label(project)}/final/{slug}.mp4",
        "video_target": video_target,
        "video_sha256": video_sha,
        "engine": "easel",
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
        "scores": {key: None for key in VIDEO_REVIEW_WEIGHTS},
        "weights": VIDEO_REVIEW_WEIGHTS,
        "total": None,
        "hard_fail": None,
        "decision": None,
        "note": "Complete all eight scores, total >=80, no hard fail, named reviewer, time and APPROVED decision/state. This template is not an approval.",
    }
    if context and isinstance((context.get("source_authority") or {}).get("local_asr_gate"), dict):
        asr = context["source_authority"]["local_asr_gate"]
        payload["local_audio_review"] = {"method": "HUMAN_LISTENING", "decision": None, "reviewer": None,
            "asr_receipt_sha256": asr.get("receipt_sha256"), "audio_sha256": (asr.get("source") or {}).get("audio_sha256"),
            "video_sha256": video_sha, "detector_status": asr.get("status"), "notes": None}
    mix = next((row for row in report.get("checks",[]) if row.get("id")=="account_composition_mix"), {})
    if mix.get("editorial_review_required"):
        from contentops.workflow.m5_transaction import _safe, _sha
        payload["composition_review"] = {"reviewer":None,"decision":None,
            "qc_sha256":_sha(_safe(project,f"receipts/qc-report-{slug}.json")),"notes":None}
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
