"""Resolve the exact reviewed film, account, probes and delivery targets."""

from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path
from subprocess import TimeoutExpired
from typing import Any

from contentops.accounts import read_project_config
from contentops.media.probe import (
    display_geometry as _strict_display_geometry,
    probe_media,
    sha256_file as _sha256,
)
from contentops.media.qc_canonical import (
    CURRENCY_CURRENT, QC_CANONICAL_SCHEMA, matches_graded_video,
)
from contentops.platforms import video_package
from contentops.workflow.m5_review_stage import (
    current_human_review, current_quality_evidence, delivery_context,
)

ROOT = Path(__file__).resolve().parents[4]


class DeliverySelectionError(RuntimeError):
    """The exact selected deliverable cannot be verified."""


def _project_yaml(project_dir: Path) -> dict[str, Any]:
    try:
        return read_project_config(project_dir)
    except (OSError, ValueError, TypeError, RuntimeError):
        raise DeliverySelectionError("PROJECT_CONFIG_INVALID: current project.yaml is unreadable, linked or ambiguous") from None


def _account_for(project_dir: Path, data: dict[str, Any]) -> dict[str, Any]:
    from contentops.accounts import load_named_account, account_kind, VIDEO
    slug = data.get("account_slug")
    if not isinstance(slug, str) or not slug:
        raise DeliverySelectionError("ACCOUNT_REQUIRED: project.yaml has no declared account_slug")
    try:
        result = load_named_account(ROOT, slug)
    except (OSError, ValueError, TypeError):
        raise DeliverySelectionError("ACCOUNT_UNKNOWN: account DNA is missing or mismatched") from None
    if account_kind(result) != VIDEO:
        raise DeliverySelectionError("VIDEO_ACCOUNT_REQUIRED")
    return result


def _requested_targets(account: dict[str, Any], raw: str, project_data: dict | None = None) -> list[str]:
    declared = video_package.targets(account)
    slot = (project_data or {}).get("video_slot")
    if slot is not None:
        if not isinstance(slot, dict) or slot.get("platform") not in declared:
            raise DeliverySelectionError("VIDEO_SLOT_PLATFORM_NOT_DECLARED")
        declared = [slot["platform"]]
    if not raw:
        return declared
    chosen = []
    for name in raw.split(","):
        pid = video_package.canonical_platform(name)
        if not pid or pid not in declared:
            raise DeliverySelectionError("VIDEO_PLATFORM_NOT_DECLARED: select a video platform in this account DNA")
        if pid not in chosen:
            chosen.append(pid)
    return chosen


def _selection_record(path: Path, reason: str) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise DeliverySelectionError(reason) from None
    if not isinstance(data, dict):
        raise DeliverySelectionError(reason)
    return data


def _named_final(project_dir: Path, name: str) -> Path:
    if not isinstance(name, str) or not name.lower().endswith(".mp4") or any(
            sep in name for sep in ("/", ":", "\\\\")):
        raise DeliverySelectionError("SELECTED_VIDEO_INVALID: select one MP4 filename in final/")
    final = project_dir / "final"
    path = final / name
    if not path.is_file():
        raise DeliverySelectionError("SELECTED_VIDEO_MISSING: restore the selected output or rerun review")
    try:
        local = path.resolve().is_relative_to(final.resolve())
    except (OSError, RuntimeError):
        local = False
    if not local:
        raise DeliverySelectionError("SELECTED_VIDEO_INVALID: select an MP4 inside final/")
    return path


def _local_package_path(project: Path, ref: str) -> Path:
    """Resolve the package's logical reference only within this project."""
    if not isinstance(ref, str) or not ref.startswith("project://"):
        raise DeliverySelectionError("VIDEO_PACKAGE_REPACK_REQUIRED: expected project-relative media")
    relative = ref.removeprefix("project://")
    if (not relative or any(part in ("", ".", "..") for part in relative.split("/"))
            or any(char in relative for char in ("\\", ":"))):
        raise DeliverySelectionError("VIDEO_PACKAGE_PATH_INVALID: invalid project media reference")
    base = project.resolve()
    path = (base / relative).resolve()
    if not path.is_relative_to(base):
        raise DeliverySelectionError("VIDEO_PACKAGE_PATH_INVALID: media lies outside the project")
    return path


def _production_selection(project_dir: Path) -> tuple[Path, dict[str, Any]]:
    receipts = project_dir / "receipts"
    production = _selection_record(
        receipts / "produce-video.json",
        "VIDEO_SELECTION_REQUIRED: no readable production receipt; choose and review a final render")
    if (production.get("schema") != "contentops.produce-video/v1"
            or production.get("state") != "QC_PASSED"
            or production.get("mode") != "STRICT"):
        raise DeliverySelectionError(
            "VIDEO_SELECTION_REQUIRED: run STRICT production with current technical QC")
    target = production.get("video")
    prefix = "project://final/"
    if not isinstance(target, str) or not target.startswith(prefix):
        raise DeliverySelectionError("SELECTED_VIDEO_INVALID: missing final target in production receipt")
    video = _named_final(project_dir, target[len(prefix):])
    qc_name = f"qc-report-{video.stem}.json"
    if production.get("qc_receipt") != qc_name:
        raise DeliverySelectionError("SELECTED_QC_REQUIRED: receipt does not select this video's QC")
    qc = _selection_record(
        receipts / qc_name, "SELECTED_QC_REQUIRED: rerun QC for the selected output")
    digest = production.get("video_sha256")
    if (qc.get("schema") != QC_CANONICAL_SCHEMA or qc.get("currency") != CURRENCY_CURRENT
            or qc.get("overall") != "PASS" or qc.get("graded_target") != target
            or qc.get("graded_video_sha256") != digest):
        raise DeliverySelectionError("SELECTED_QC_REQUIRED: selected version and current QC disagree")
    if not matches_graded_video(qc, video):
        raise DeliverySelectionError("SELECTED_VIDEO_CHANGED: review and grade the current output")
    context = delivery_context(project_dir, ROOT)
    if not context or production.get("delivery_context") != context:
        raise DeliverySelectionError("PRODUCTION_CONTEXT_CHANGED: rerun STRICT production and review this account, Bundle and episode; old receipts cannot authorize handoff")
    from contentops.workflow.m5_review_stage import roll_context_ready, asr_context_ready
    if not asr_context_ready(context):
        raise DeliverySelectionError("CURRENT_LOCAL_ASR_REQUIRED: exact audio and local detector evidence required")
    if not roll_context_ready(context):
        raise DeliverySelectionError("AB_ROLL_PLAN_REQUIRED: prepare and review the actual current A/B placements")
    from contentops.workflow.m5_transaction import check_final
    identity = production.get("final_identity")
    if not check_final(project_dir, identity, target):
        raise DeliverySelectionError("VIDEO_FINAL_IDENTITY_REQUIRED: rerun current complete production before handoff")
    if context.get("video_slot"):
        from contentops.platforms.adaptation import require_video_slot_inputs, AdaptationError
        try:
            require_video_slot_inputs(project_dir, ROOT)
        except AdaptationError as exc:
            raise DeliverySelectionError(str(exc)) from None
    quality = current_quality_evidence(project_dir, target, digest)
    if not quality or production.get("quality_evidence") != quality:
        raise DeliverySelectionError("VIDEO_QUALITY_EVIDENCE_REQUIRED: rerun complete current QC and review")
    return video, {
        "quality_evidence": quality,
        "final_identity": identity,
        "scope": "TECHNICAL_QC_BOUND",
        "delivery_context": context,
        "target": target,
        "sha256": digest,
        "production_receipt": "receipts/produce-video.json",
        "qc_receipt": f"receipts/{qc_name}",
    }


def _stream_duration(stream: dict[str, Any], fallback: float) -> float:
    try:
        duration = float(stream.get("duration"))
    except (TypeError, ValueError):
        return fallback
    return duration if 0 < duration < float("inf") else fallback


def _probe(path: Path) -> dict[str, Any]:
    from contentops.media.video_qc import primary_video_stream, video_timeline_check
    try:
        payload = probe_media(path, timeout=30).as_dict()
        stream = primary_video_stream(payload)
        if stream is None:
            raise ValueError("no display video")
        timeline = video_timeline_check(path, payload)
        if not timeline["ok"]:
            raise DeliverySelectionError("VIDEO_TIMELINE_REQUIRED: " + timeline["code"])
        fmt = payload.get("format") or {}
        try:
            width, height, aspect = _strict_display_geometry(stream)
        except (KeyError, ValueError, TypeError, OverflowError, ZeroDivisionError):
            raise DeliverySelectionError("ASPECT_UNVERIFIED: invalid display geometry or rotation") from None
        seconds = timeline["media_end_s"] - timeline["media_start_s"]
        if width <= 0 or height <= 0 or not 0 < seconds < float("inf"):
            raise ValueError
        return {
            "path": str(path), "width": width, "height": height,
            "aspect": aspect, "geometry_basis": "ffprobe-display-ratio/v1",
            "duration_s": seconds,
            "video_duration_s": timeline["video_end_s"] - timeline["video_start_s"],
            "video_timeline": timeline,
            "size_bytes": int(fmt.get("size") or path.stat().st_size),
            "sha256": _sha256(path),
        }
    except (OSError, StopIteration, ValueError, TypeError, TimeoutExpired):
        raise DeliverySelectionError("SELECTED_VIDEO_UNREADABLE: ffprobe could not measure the selected file") from None


def _selected_probe(project: Path, video: Path) -> dict[str, Any]:
    """Recheck actual picture/audio even when historic QC predates the new gate."""
    from assemble_easel import _declared_audio_span, _looped_bgm_span
    import os

    measured = _probe(video)
    storyboard = project / "script" / "storyboard.json"
    if storyboard.is_file():
        source = _selection_record(storyboard, "VIDEO_STORYBOARD_UNREADABLE: prepare the reviewed storyboard")
        if _declared_audio_span(source):
            audio = _looped_bgm_span(video, env=dict(os.environ), picture=measured["video_timeline"])
            if not audio["ok"]:
                raise DeliverySelectionError("VIDEO_AUDIO_TIMELINE_REQUIRED: " + audio["code"])
            measured["audio_timeline"] = audio
    return measured


def _apply_review_state(project_dir: Path, package: dict[str, Any]) -> dict[str, Any]:
    """Reuse one quality-bound human review. Approval is not publication."""
    selection = package["video_selection"]
    review = current_human_review(
        project_dir, ROOT, video=_local_package_path(project_dir, selection["target"]),
        selection=selection)
    reviewed = review["approved"]
    package["review_evidence"] = review
    package["video_review"] = "APPROVED_CURRENT_VIDEO" if reviewed else "AWAITING_VIDEO_REVIEW"
    for row in [package, *(package.get("platforms") or [])]:
        if row.get("state") in (video_package.STATE_READY, "AWAITING_VIDEO_REVIEW"):
            row["state"] = video_package.STATE_READY if reviewed else "AWAITING_VIDEO_REVIEW"
    return package


def _validate_requested_variant(project_dir: Path, video: Path, selection: dict[str, Any],
                                media: dict[str, Any], requested: str | None) -> dict[str, Any] | None:
    if not requested:
        return None
    from qc_video import _expected_canvas, _native_full_decode

    width, height = media["width"], media["height"]
    dar = Fraction(media["aspect"].replace(":", "/"))
    actual = "horizontal" if dar > 1 else "vertical" if dar < 1 else "square"
    if requested != actual:
        raise DeliverySelectionError(
            f"VARIANT_SELECTION_REQUIRED: requested {requested}; selected file displays {width}x{height}; "
            "no alternate file was selected")
    if requested == "horizontal" and selection["scope"] != "DIAGNOSTIC_ONLY":
        try:
            is_native = _expected_canvas(project_dir) == (1920, 1080, "16:9")
        except ValueError:
            is_native = False
        qc = _selection_record(project_dir / selection["qc_receipt"], "VARIANT_NATIVE_QC_REQUIRED")
        native = any(row.get("id") == "native_storyboard_source_geometry" and row.get("ok") is True
                     for row in qc.get("checks") or [] if isinstance(row, dict))
        if not is_native or (width, height) != (1920, 1080) or dar != Fraction(16, 9) or not native:
            raise DeliverySelectionError(
                "VARIANT_NATIVE_QC_REQUIRED: select a native 1920x1080 output with its native source QC; "
                "a padded carrier is diagnostic only")
    if (selection["scope"] != "DIAGNOSTIC_ONLY" and _apply_review_state(
            project_dir, {"video_selection": selection})["video_review"] != "APPROVED_CURRENT_VIDEO"):
        raise DeliverySelectionError("VIDEO_REVIEW_REQUIRED: approve the requested exact output before planning handoff")
    if not _native_full_decode(video, media["sha256"])["ok"]:
        raise DeliverySelectionError("SELECTED_VIDEO_DECODE_FAILED: selected output did not decode completely")
    return {"requested": requested, "actual": actual, "width": width, "height": height}
