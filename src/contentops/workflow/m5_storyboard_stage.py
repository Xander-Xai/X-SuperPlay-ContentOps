"""M5 storyboard construction and narration alignment (Issue #140 slice)."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional


def align_shots_to_narration(
    shots: List[Dict[str, Any]],
    narration_lines: List[Dict[str, Any]],
    *,
    blocked_error: type[Exception],
) -> List[Dict[str, Any]]:
    """Align visual placements to measured narration, retaining legacy behavior."""
    if not shots or not narration_lines:
        return shots
    segment_ids = [str(line.get("line_id") or line.get("segment_id") or "")
                   for line in narration_lines]
    has_segment_ids = any(shot.get("segment_id") for shot in shots)
    if has_segment_ids and any(not value for value in segment_ids):
        ordered_segments = list(dict.fromkeys(str(shot.get("segment_id") or "")
                                              for shot in shots))
        if (any(not value for value in segment_ids)
                and all(not value for value in segment_ids)
                and len(ordered_segments) == len(narration_lines)):
            segment_ids = ordered_segments
        else:
            raise blocked_error("measured narration lines need line_id to align multi-shot segments")
    if has_segment_ids and len(set(segment_ids)) != len(segment_ids):
        raise blocked_error("DUPLICATE_NARRATION_SEGMENT")
    if not has_segment_ids and len(shots) != len(narration_lines):
        raise blocked_error("storyboard shots do not match measured narration lines")

    grouped: Dict[str, List[Dict[str, Any]]] = {}
    if has_segment_ids:
        ranks = {key: index for index, key in enumerate(segment_ids)}
        prior = -1
        for shot in shots:
            segment_id = str(shot.get("segment_id") or "")
            if segment_id not in segment_ids:
                raise blocked_error(f"storyboard references unknown narration segment {segment_id!r}")
            if ranks[segment_id] < prior:
                raise blocked_error("VISUAL_SEGMENT_ORDER_MISMATCH")
            prior = ranks[segment_id]
            grouped.setdefault(segment_id, []).append(shot)
    for index, line in enumerate(narration_lines):
        segment_id = segment_ids[index]
        rows = grouped.get(segment_id, []) if has_segment_ids else [shots[index]]
        if not rows:
            raise blocked_error(f"narration segment {segment_id or index + 1!r} has no visual shot")
        start = float(line.get("start") or 0.0)
        if index + 1 < len(narration_lines):
            end = float(narration_lines[index + 1].get("start") or 0.0)
        else:
            end = start + float(line.get("duration") or 0.0)
        span = end - start
        if not math.isfinite(span) or span <= 0:
            raise blocked_error(f"narration line {index + 1} has a non-positive timeline span")
        weights = []
        for shot in rows:
            try:
                weight = float(shot.get("duration_weight") or shot.get("duration") or 1.0)
            except (TypeError, ValueError):
                weight = 0.0
            if not math.isfinite(weight) or weight <= 0:
                raise blocked_error(f"shot {shot.get('shot_id')!r} has a non-positive timeline weight")
            weights.append(weight)
        cursor = start
        for row_index, (shot, weight) in enumerate(zip(rows, weights)):
            shot_end = end if row_index == len(rows) - 1 else cursor + span * weight / sum(weights)
            duration = shot_end - cursor
            shot["segment_id"] = segment_id or str(line.get("line_id") or index + 1)
            shot["start"] = round(cursor, 3)
            shot["end"] = round(shot_end, 3)
            shot["duration"] = round(duration, 3)
            shot["duration_s"] = round(duration, 3)
            cursor = shot_end
    return shots


def stage_storyboard(
    project: Path,
    config: Dict[str, Any],
    script: Dict[str, Any],
    narration: Dict[str, Any],
    subtitles: Dict[str, Any],
    assets: Dict[str, Any],
    media_audio: Optional[Dict[str, Any]] = None,
    *,
    repo_root: Path,
    blocked_error: type[Exception],
    payload_sha256: Callable[[Dict[str, Any]], str],
    relative_label: Callable[[Path], str],
    write_json: Callable[[Path, Dict[str, Any]], None],
    align: Callable[[List[Dict[str, Any]], List[Dict[str, Any]]], List[Dict[str, Any]]],
) -> Dict[str, Any]:
    """Build the M5 storyboard while preserving evidence, motion and audio gates."""
    from contentops.media.storyboard_adapter import StoryboardContractError, build_shots, validate_roll_plan, validate_dub_audio_strategy
    from contentops.workflow.m5_subtitles_stage import validate_timings, caption_rows, validate_caption_width
    # Preserve test/legacy diagnostic plans that have no real measured audio total;
    # production stage_subtitles always verifies it before calling here.
    if "duration_s" in narration:
        validate_timings(script, narration, blocked_error=blocked_error,
                         require_ids=any("pronunciation" in line or "caption_zh" in line or "caption_en" in line
                                         for line in script["lines"]))
    try:
        validate_dub_audio_strategy(config)
        explicit_roll = validate_roll_plan(script["lines"], script.get("visual_shots"),
                                           required="video_slot" in config)
        bilingual_rows = caption_rows(script)
        if bilingual_rows is not None:
            width, height = (int(num) for num in str((config.get("target") or {}).get("resolution")
                                                      or "1080x1920").lower().split("x"))
            validate_caption_width(bilingual_rows, width, height)
    except (StoryboardContractError, ValueError, TypeError, KeyError) as exc:
        raise blocked_error(str(exc)) from None

    if explicit_roll:
        # The composer concatenates visible intervals, not an arbitrary first
        # offset or unexplained tail. Preserve only ordinary timing rounding.
        # For a true opening/ending hold, author it explicitly in the cues.
        try:
            total = narration["duration_s"]
            validate_timings(script, narration, blocked_error=blocked_error, require_ids=True)
            last = narration["lines"][-1]
            if (narration["lines"][0]["start"] > 0.05
                    or total - (last["start"] + last["duration"]) > 0.05):
                raise blocked_error("AB_ROLL_TIMELINE_HEAD_TAIL_UNCOVERED: explicit visuals must cover the full narration timeline")
        except (ValueError, TypeError, KeyError) as exc:
            raise blocked_error(str(exc)) from None

    motion_assets = {}
    motion_receipt = project / "receipts" / "motion-stage.json"
    from contentops.media.animation_backend import CLIP_BACKENDS, HUASHU_BACKENDS, normalize_backend
    motion_configured = normalize_backend((config.get("motion") or {}).get("backend")) in (
        CLIP_BACKENDS + HUASHU_BACKENDS)
    imported_clips = {}
    if motion_configured and not motion_receipt.is_file():
        raise blocked_error("motion backend was requested but no motion-stage receipt was written")
    if motion_receipt.is_file():
        try:
            motion_data = json.loads(motion_receipt.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise blocked_error(f"motion stage receipt is invalid: {exc}") from None
        if (normalize_backend((config.get("motion") or {}).get("backend")) == "hyperframes"
                and motion_data.get("state") != "OK"):
            raise blocked_error("HyperFrames requires a current successful motion-stage receipt")
        if motion_data.get("state") == "OK":
            expected_script_sha = payload_sha256(script)
            if motion_data.get("script_sha256") != expected_script_sha:
                if motion_configured:
                    raise blocked_error("motion-stage receipt does not match the current M5 script")
            else:
                motion_assets = {
                    str(row.get("placement_id")): str(row.get("asset_id"))
                    for row in motion_data.get("shots", [])
                    if row.get("placement_id") and row.get("asset_id")
                }
                for row in motion_data.get("shots", []):
                    if row.get("backend") != "hyperframes":
                        continue
                    from contentops.media.hyperframes_import import verify_registered
                    from process_utils import hidden_run
                    try:
                        clip = verify_registered(project, repo_root, row,
                                                 account_id=str(config.get("account_slug") or ""),
                                                 run=hidden_run)
                    except (OSError, ValueError, RuntimeError, TypeError, KeyError) as exc:
                        raise blocked_error(f"HyperFrames storyboard import is stale: {exc}") from None
                    selected = assets.get(str(row["asset_id"])) or {}
                    if (selected.get("sha256") != clip["sha256"]
                            or (repo_root / str(selected.get("repo_path") or "")).resolve()
                            != (project / clip["output"]).resolve()):
                        raise blocked_error("HyperFrames registered asset identity changed")
                    imported_clips[str(row["placement_id"])] = clip
    if (config.get("motion") or {}).get("shot_plan") or imported_clips:
        from contentops.media.hyperframes_import import planned_rows
        try:
            expected_imports = planned_rows(project, config)
        except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
            raise blocked_error(f"motion plan unavailable: {exc}") from None
        if expected_imports or imported_clips:
            expected = {str(row.get("placement_id") or row.get("id")):
                        (str(row.get("asset_id") or row.get("placement_id") or row.get("id")),
                         str(row.get("spec") or ""))
                        for row in expected_imports}
            actual = {key: (value["context"]["asset_id"], value["spec"])
                      for key, value in imported_clips.items()}
            if expected != actual:
                raise blocked_error("HyperFrames current motion plan differs from the imported shots")
    if explicit_roll:
        expected_motion = {row["shot_id"] for row in script["visual_shots"]
                           if row["motion_mode"] == "ANIMATE"}
        if set(motion_assets) != expected_motion:
            raise blocked_error("AB_ROLL_MOTION_SELECTION_MISMATCH: missing ANIMATE output or unexpected SOURCE override")
    storyboard_lines = []
    for original in script["lines"]:
        line = dict(original)
        motion_id = ("" if explicit_roll else str(motion_assets.get(str(line.get("id")))
                        or line.get("motion_asset_id") or ""))
        if motion_id:
            motion_asset = assets.get(motion_id)
            if not motion_asset:
                raise blocked_error(f"{line.get('id')}: motion asset {motion_id!r} is not registered")
            if not (motion_asset.get("generated")
                    or str(motion_asset.get("type") or "").lower().startswith("generated_")):
                raise blocked_error(
                    f"{line.get('id')}: motion asset {motion_id!r} is not generated visual support")
            line["asset_id"] = motion_id
        storyboard_lines.append(line)
    storyboard_visuals = None
    if script.get("visual_shots") is not None:
        storyboard_visuals = []
        for original in script.get("visual_shots") or []:
            row = dict(original)
            placement_id = str(row.get("shot_id") or row.get("placement_id") or "")
            motion_id = (str(motion_assets.get(placement_id) or row.get("asset_id") or "")
                         if explicit_roll else str(motion_assets.get(placement_id)
                            or row.get("motion_asset_id") or row.get("asset_id") or ""))
            if motion_id:
                motion_asset = assets.get(motion_id)
                if not motion_asset:
                    raise blocked_error(
                        f"{placement_id}: visual asset {motion_id!r} is not registered")
                if (motion_assets.get(placement_id)
                        and not (motion_asset.get("generated")
                                 or str(motion_asset.get("type") or "").lower().startswith("generated_"))):
                    raise blocked_error(
                        f"{placement_id}: motion asset {motion_id!r} is not generated visual support")
                row["asset_id"] = motion_id
            storyboard_visuals.append(row)
    try:
        shots = build_shots(lines=storyboard_lines,
                            narration_lines=narration["lines"],
                            assets=assets, repo_root=repo_root, project_root=project,
                            visual_shots=storyboard_visuals)
    except StoryboardContractError as exc:
        raise blocked_error(f"storyboard contract: {exc}")
    shots = align(shots, narration["lines"])
    if explicit_roll:
        from contentops.media.storyboard_adapter import check_roll_media_window
        try:
            from contentops.media.recording_derivative import verify_selected_shot
            from contentops.media.stock_selection import verify_selected_shot as verify_stock_shot, validate_plan
            validate_plan(project,repo_root,script)
            for shot in shots:
                shot["source_window"] = check_roll_media_window(shot, assets[shot["asset_id"]],
                                                                 repo_root, inspect=True,project=project)
                recording = verify_selected_shot(project,repo_root,shot)
                if recording is not None:
                    shot["recording_review"] = recording
                stock=verify_stock_shot(project,repo_root,shot)
                if stock is not None:
                    shot["stock_review"]=stock
        except (StoryboardContractError, OSError, ValueError, RuntimeError, TypeError, KeyError) as exc:
            raise blocked_error(str(exc)) from None
    if set(imported_clips) - {str(shot.get("shot_id") or "") for shot in shots}:
        raise blocked_error("HyperFrames motion receipt is not used by the current storyboard")
    for shot in shots:
        imported = imported_clips.get(str(shot.get("shot_id") or ""))
        if imported and abs(float(shot["duration_s"]) - imported["duration_s"]) > 0.05:
            raise blocked_error("HyperFrames clip duration no longer matches measured shot; export the current shot again")
    target = (config.get("target") or {}).get("resolution", "1080x1920")
    generated_visual_ids = sorted({
        str(shot.get("asset_id")) for shot in shots
        if shot.get("asset_id") in assets
        and (bool(assets[shot["asset_id"]].get("generated"))
             or str(assets[shot["asset_id"]].get("type") or "").lower().startswith("generated_"))
    })
    storyboard = {
        "size": target,
        "image_motion": "static",
        "pad_mode": "trim",
        "shots": shots,
        "narration": ("project://assets/voice/narration.wav" if explicit_roll else
                      f"{relative_label(project)}/assets/voice/narration.wav"),
        "subtitle": f"{relative_label(project)}/assets/captions/default.srt",
        "engine": "easel",
        "voice_provider": (f"{narration.get('voice_provider', narration.get('engine', 'unknown'))}"
                           f"/{narration.get('voice') or 'unspecified'}"),
        "generated_visuals": {
            "count": len(generated_visual_ids),
            "asset_ids": generated_visual_ids,
            "policy": "visual_support_not_claim_evidence" if generated_visual_ids else "real_assets_only",
        },
    }

    if explicit_roll:
        storyboard["ab_roll_policy"] = "CURRENT_EXPLICIT"
    if bilingual_rows is not None:
        if subtitles.get("policy") != "BILINGUAL_SINGLE_LINE":
            raise blocked_error("BILINGUAL_CAPTION_RECEIPT_REQUIRED")
        import hashlib
        from contentops.workflow.m5_subtitles_stage import current_caption_authority
        try:
            current_caption_authority(project, script, lambda p: hashlib.sha256(p.read_bytes()).hexdigest())
        except (ValueError, OSError, TypeError, KeyError, RuntimeError) as exc:
            raise blocked_error(str(exc)) from None
        storyboard["subtitle_policy"] = "BILINGUAL_SINGLE_LINE"

    # Supplied audio is a support track underneath narration, never a claim source.
    if media_audio:
        bgm = media_audio.get("bgm")
        if bgm:
            if not (repo_root / bgm["repo_path"]).is_file():
                raise blocked_error(f"bgm file missing: {bgm['repo_path']}")
            storyboard["bgm"] = bgm["repo_path"]
            storyboard["bgm_volume"] = bgm["volume"]
        total = float(narration.get("duration_s") or 0.0)
        placements = []
        for sfx in media_audio.get("sfx") or []:
            if not (repo_root / sfx["repo_path"]).is_file():
                raise blocked_error(f"sfx file missing: {sfx['repo_path']}")
            at = float(sfx["at"])
            if total and at >= total:
                raise blocked_error(
                    f"{sfx['id']}: sfx placement {at:.3f}s is at or beyond the "
                    f"{total:.3f}s narration timeline"
                )
            entry = {"file": sfx["repo_path"], "at": at, "volume": sfx["volume"]}
            if any(old["file"] == entry["file"] and old["at"] == entry["at"]
                   for old in placements):
                raise blocked_error(f"{sfx['id']}: duplicate sfx placement")
            placements.append(entry)
        if placements:
            storyboard["sfx"] = placements

    path = project / "script" / "storyboard.json"
    write_json(path, storyboard)
    return {"storyboard": storyboard, "shots": len(shots), "path": path}
