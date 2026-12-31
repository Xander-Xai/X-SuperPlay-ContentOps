"""M5 storyboard construction and narration alignment (Issue #140 slice)."""

from __future__ import annotations

import json
import math
from itertools import groupby
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional


def _measured_lines(narration_lines, blocked_error, *, expected_ids=None, duration_s=None):
    """Validate the ordered single narration lane before grouping any visuals."""
    def refuse(detail):
        raise blocked_error(f"NARRATION_ALIGNMENT_INVALID: {detail}")

    if (not isinstance(narration_lines, list) or not narration_lines
            or any(not isinstance(row, dict) for row in narration_lines)):
        refuse("measured narration rows are missing or invalid")

    ids = []
    tagged = any("line_id" in row or "segment_id" in row for row in narration_lines)
    for index, row in enumerate(narration_lines, 1):
        keys = [row[key] for key in ("line_id", "segment_id") if key in row]
        if tagged and (not keys or any(not isinstance(key, str) or not key.strip() for key in keys)
                       or len(set(keys)) != 1):
            refuse(f"line {index} has missing or conflicting ID")
        ids.append(keys[0] if keys else None)
    if tagged and len(set(ids)) != len(ids):
        refuse("duplicate narration line ID")
    if expected_ids is not None:
        if (len(expected_ids) != len(ids)
                or any(not isinstance(value, str) or not value.strip() for value in expected_ids)
                or len(set(expected_ids)) != len(expected_ids)):
            refuse("unique script line IDs and every measured narration row are required")
        if tagged and ids != expected_ids:
            refuse("measured IDs must match current script IDs in order")

    def number(value):
        if isinstance(value, bool):
            raise ValueError
        value = float(value)
        if not math.isfinite(value):
            raise ValueError
        return value

    bounds = []
    try:
        limit = number(duration_s) if duration_s is not None else None
        if limit is not None and limit <= 0:
            raise ValueError
        for row in narration_lines:
            start, duration = number(row["start"]), number(row["duration"])
            end = start + duration
            if start < 0 or duration <= 0 or not math.isfinite(end):
                raise ValueError
            if "end" in row and abs(number(row["end"]) - end) > 0.001000001:
                raise ValueError
            # Measurements are independently rounded to ms; tolerate only their
            # one-ms boundary noise, not an overlapping/different narration lane.
            if bounds and (round(start * 1000) <= round(bounds[-1][0] * 1000)
                           or start + 0.001000001 < bounds[-1][1]):
                raise ValueError
            if limit is not None and end > limit + 0.001000001:
                raise ValueError
            end = min(end, limit) if limit is not None else end
            if round(end * 1000) <= round(start * 1000):
                raise ValueError
            bounds.append((start, end))
    except (KeyError, ValueError, TypeError, OverflowError):
        refuse("measured times must be finite, ordered, nonoverlapping and within audio duration")
    return ids, bounds


def _visual_groups(shots, expected, blocked_error):
    segments = [row.get("segment_id") for row in shots]
    if any(not isinstance(value, str) or not value.strip() for value in segments):
        raise blocked_error("NARRATION_ALIGNMENT_INVALID: a visual placement has no segment ID")
    groups = [(value, list(rows)) for value, rows in groupby(shots, key=lambda row: row["segment_id"])]
    order = [value for value, _ in groups]
    if len(set(order)) != len(order) or (expected is not None and order != expected):
        raise blocked_error("NARRATION_ALIGNMENT_INVALID: visual segments must cover each narration ID in order")
    return groups


def validate_script_visual_order(script, *, blocked_error):
    """Refuse malformed authored IDs before a provider or visual engine starts."""
    rows = script.get("lines") if isinstance(script, dict) else None
    if not isinstance(rows, list) or not rows or any(not isinstance(row, dict) for row in rows):
        raise blocked_error("NARRATION_ALIGNMENT_INVALID: script lines must be objects")
    expected = [row.get("id") for row in rows]
    if (any(not isinstance(value, str) or not value.strip() for value in expected)
            or len(set(expected)) != len(expected)):
        raise blocked_error("NARRATION_ALIGNMENT_INVALID: script line IDs must be unique")
    authored = script.get("visual_shots")
    if authored is not None:
        if not isinstance(authored, list) or any(not isinstance(row, dict) for row in authored):
            raise blocked_error("NARRATION_ALIGNMENT_INVALID: visual plan must contain placements")
        shot_ids = [row.get("shot_id") or row.get("placement_id") for row in authored]
        if (any(not isinstance(key, str) or not key.strip() for key in shot_ids)
                or len(set(shot_ids)) != len(shot_ids)):
            raise blocked_error("NARRATION_ALIGNMENT_INVALID: authored visual shot IDs must be unique")
        _visual_groups(authored, expected, blocked_error)
    return expected


def validate_storyboard_inputs(script, narration, *, blocked_error):
    """Check caller-owned timing and authored visual order without opening assets."""
    expected = validate_script_visual_order(script, blocked_error=blocked_error)
    if not isinstance(narration, dict):
        raise blocked_error("NARRATION_ALIGNMENT_INVALID: measured narration record required")
    _measured_lines(narration.get("lines"), blocked_error, expected_ids=expected,
                    duration_s=narration.get("duration_s"))


def align_shots_to_narration(
    shots: List[Dict[str, Any]],
    narration_lines: List[Dict[str, Any]],
    *,
    blocked_error: type[Exception],
    duration_s: float | None = None,
) -> List[Dict[str, Any]]:
    """Align visual placements; update caller rows only after every check passes."""
    ids, bounds = _measured_lines(narration_lines, blocked_error, duration_s=duration_s)
    if not shots or any(not isinstance(row, dict) for row in shots):
        raise blocked_error("NARRATION_ALIGNMENT_INVALID: storyboard visual placements missing or invalid")
    shot_ids = [row.get("shot_id") for row in shots if row.get("shot_id") is not None]
    if any(not isinstance(value, str) or not value.strip() for value in shot_ids) or len(set(shot_ids)) != len(shot_ids):
        raise blocked_error("NARRATION_ALIGNMENT_INVALID: duplicate or invalid visual shot ID")
    if any("segment_id" in row for row in shots):
        groups = _visual_groups(shots, ids if ids[0] else None, blocked_error)
    else:
        groups = [(value or str(index + 1), [row])
                  for index, (value, row) in enumerate(zip(ids, shots))]
    if len(groups) != len(bounds) or sum(len(rows) for _, rows in groups) != len(shots):
        raise blocked_error("NARRATION_ALIGNMENT_INVALID: every measured line needs its visual placements")

    updates = []
    for index, ((segment, rows), (start, speech_end)) in enumerate(zip(groups, bounds)):
        end = bounds[index + 1][0] if index + 1 < len(bounds) else speech_end
        weights = []
        for row in rows:
            try:
                raw_weight = row.get("duration_weight", row.get("duration", 1.0))
                if isinstance(raw_weight, bool):
                    raise ValueError
                weight = float(raw_weight)
                if not math.isfinite(weight) or weight <= 0:
                    raise ValueError
            except (TypeError, ValueError, OverflowError):
                raise blocked_error("NARRATION_ALIGNMENT_INVALID: visual weight must be positive and finite") from None
            weights.append(weight)
        scale = max(weights)
        weights = [value / scale for value in weights]
        # Allocate content within the measured semantic span. Leading/trailing
        # silence extends only the outer placements; it cannot move the interior
        # narration-aligned visual boundaries or alter the audio/caption clock.
        cursor = round(start * 1000)
        running = 0.0
        for j, (row, weight) in enumerate(zip(rows, weights)):
            running += weight
            boundary = end if j == len(rows) - 1 else start + (end - start) * (running / sum(weights))
            boundary_ms = round(boundary * 1000)
            if boundary_ms <= cursor:
                raise blocked_error("NARRATION_ALIGNMENT_INVALID: a visual placement collapses at millisecond precision")
            actual_start = 0 if duration_s is not None and index == 0 and j == 0 else cursor
            actual_end = (round(float(duration_s) * 1000)
                          if duration_s is not None and index + 1 == len(bounds)
                          and j + 1 == len(rows) else boundary_ms)
            duration = (actual_end - actual_start) / 1000
            updates.append((row, {"segment_id": segment, "start": actual_start / 1000,
                                  "end": actual_end / 1000, "duration": duration,
                                  "duration_s": duration}))
            cursor = boundary_ms
    for row, values in updates:
        row.update(values)
    return shots


def planned_visual_slots(script: Dict[str, Any], narration: Dict[str, Any], *,
                         blocked_error: type[Exception]) -> List[Dict[str, Any]]:
    """One measured clock for the motion planner and the Easel storyboard.

    Existing audio/receipt cues never change. The first/last visual placement
    owns the uncovered lead-in/tail; all intervening weighted boundaries keep
    their narration-relative position. A renderer must supply a clip long
    enough for its slot or fail closed, not freeze/truncate a shorter clip.
    """
    validate_storyboard_inputs(script, narration, blocked_error=blocked_error)
    if narration.get("duration_s") is None:
        raise blocked_error("NARRATION_ALIGNMENT_INVALID: measured total duration is required")
    authored = script.get("visual_shots")
    if authored is not None:
        rows = [{"placement_id": shot.get("shot_id") or shot.get("placement_id"),
                 "segment_id": shot["segment_id"],
                 "duration_weight": shot.get("duration_weight", 1.0)} for shot in authored]
    else:
        rows = [{"placement_id": line["id"], "segment_id": line["id"],
                 "duration_weight": 1.0} for line in script["lines"]]
    align_shots_to_narration(rows, narration["lines"], blocked_error=blocked_error,
                             duration_s=narration["duration_s"])
    return [{key: row[key] for key in ("placement_id", "segment_id", "start", "end",
                                      "duration_s", "duration")} for row in rows]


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
    align: Callable[..., List[Dict[str, Any]]],
) -> Dict[str, Any]:
    """Build the M5 storyboard while preserving evidence, motion and audio gates."""
    from contentops.media.rights_gate import RightsError
    from contentops.media.storyboard_adapter import StoryboardContractError, build_shots
    from .contract import WorkflowError
    from .visual_route import require_material_needs

    try:
        require_material_needs(project, Path(repo_root).resolve(), assets)
    except WorkflowError as exc:
        raise blocked_error(f"{exc.code}: {exc.detail}") from None
    except RightsError as exc:
        raise blocked_error(f"VISUAL_RIGHTS_MISSING: {exc}") from None

    slots = planned_visual_slots(script, narration, blocked_error=blocked_error)
    timeline_sha256 = payload_sha256({"slots": slots, "narration_lines": narration["lines"],
                                      "duration_s": narration["duration_s"]})
    motion_assets = {}
    captions_in_frame = False
    motion_receipt = project / "receipts" / "motion-stage.json"
    motion = config.get("motion")
    backend = motion.get("backend") if isinstance(motion, dict) else None
    motion_configured = bool(backend and str(backend).lower() not in {"none", "disabled"})
    if motion_configured and not motion_receipt.is_file():
        raise blocked_error("motion backend was requested but no motion-stage receipt was written")
    if motion_receipt.is_file():
        try:
            motion_data = json.loads(motion_receipt.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise blocked_error(f"motion stage receipt is invalid: {exc}") from None
        if not isinstance(motion_data, dict):
            raise blocked_error("motion-stage receipt must be a JSON object")
        if motion_data.get("state") == "OK":
            expected_script_sha = payload_sha256(script)
            if motion_data.get("script_sha256") != expected_script_sha:
                # An auto-profile can be active without config.motion.backend. A
                # stale success cannot authorize a line-level cached clip or a
                # silent fallback. The current motion stage must run again.
                raise blocked_error("motion-stage receipt does not match the current M5 script")
            elif motion_data.get("narration_timeline_sha256") != timeline_sha256:
                raise blocked_error("motion-stage receipt does not match the current narration timeline; re-render motion")
            else:
                motion_assets = {
                    str(row.get("placement_id")): str(row.get("asset_id"))
                    for row in motion_data.get("shots", [])
                    if row.get("placement_id") and row.get("asset_id")
                }
                captions_in_frame = bool(motion_assets) and all(
                    row.get("captions_in_frame") for row in motion_data.get("shots", [])
                    if isinstance(row, dict) and row.get("placement_id"))
    from .m5_motion_stage import authored_material_placements, reject_authored_render_outputs
    authored = authored_material_placements(script, blocked_error=blocked_error)
    reject_authored_render_outputs(
        [{"placement_id": placement, "asset_id": asset_id}
         for placement, asset_id in motion_assets.items()], authored, blocked_error=blocked_error,
        registered=assets)
    storyboard_lines = []
    for original in script["lines"]:
        line = dict(original)
        motion_id = str(motion_assets.get(str(line.get("id")))
                        or line.get("motion_asset_id") or "")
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
            row["shot_id"] = placement_id
            motion_id = str(motion_assets.get(placement_id)
                            or row.get("motion_asset_id") or row.get("asset_id") or "")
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
                            assets=assets, repo_root=repo_root,
                            visual_shots=storyboard_visuals)
    except StoryboardContractError as exc:
        raise blocked_error(f"storyboard contract: {exc}")
    if len(shots) != len(slots):
        raise blocked_error("NARRATION_ALIGNMENT_INVALID: rendered placements differ from measured visual slots")
    for shot, slot in zip(shots, slots):
        if (shot.get("segment_id") != slot["segment_id"]
                or (storyboard_visuals is not None and shot.get("shot_id") != slot["placement_id"])):
            raise blocked_error("NARRATION_ALIGNMENT_INVALID: rendered placement ID/order differs from measured visual slots")
        shot.update(slot)
    # Final material validation consumes this measured clock, not the
    # adapter's preliminary narration-weight estimates.
    from .contract import WorkflowError
    from .visual_route import require_authored_shots
    try:
        require_authored_shots(script, assets, project, repo_root, final_shots=shots)
    except WorkflowError as exc:
        raise blocked_error(f"{exc.code}: {exc.detail}") from None
    target = (config.get("target") or {}).get("resolution", "1080x1920")
    generated_visual_ids = sorted({
        str(shot.get("asset_id")) for shot in shots
        if shot.get("asset_id") in assets
        and (bool(assets[shot["asset_id"]].get("generated"))
             or str(assets[shot["asset_id"]].get("type") or "").lower().startswith("generated_"))
    })
    from .renderer_route import recorded_renderer

    recorded_engine = recorded_renderer(project, repo_root, config=config)
    storyboard = {
        "size": target,
        "image_motion": "static",
        "pad_mode": "trim",
        "shots": shots,
        "narration_timeline_sha256": timeline_sha256,
        "narration": f"{relative_label(project)}/assets/voice/narration.wav",
        "subtitle": f"{relative_label(project)}/assets/captions/default.srt",
        "engine": recorded_engine,
        "voice_provider": (f"{narration.get('voice_provider', narration.get('engine', 'unknown'))}"
                           f"/{narration.get('voice') or 'unspecified'}"),
        "generated_visuals": {
            "count": len(generated_visual_ids),
            "asset_ids": generated_visual_ids,
            "policy": "visual_support_not_claim_evidence" if generated_visual_ids else "real_assets_only",
        },
        # True only when every placement is a rendered shot-spec clip that
        # already draws its caption events in frame; the composer then embeds
        # the subtitle track instead of burning duplicate subtitles.
        "captions_in_frame": bool(captions_in_frame and len(motion_assets) >= len(slots)),
    }

    # Supplied audio is a support track underneath narration, never a claim source.
    if media_audio:
        bgm = media_audio.get("bgm")
        if bgm:
            if not (repo_root / bgm["repo_path"]).is_file():
                raise blocked_error(f"bgm file missing: {bgm['repo_path']}")
            if bgm.get("origin") == "BGM_LIBRARY":
                volume = bgm.get("volume")
                if (type(volume) not in (int, float) or not math.isfinite(volume)
                        or volume <= 0):
                    raise blocked_error(
                        "BGM_LIBRARY_VOLUME_UNMEASURED: library BGM needs the measured "
                        "gain from the narration mix stage before storyboard")
            storyboard["bgm"] = bgm["repo_path"]
            storyboard["bgm_volume"] = bgm["volume"]
        total = float(narration["duration_s"])
        placements = []
        from .m5_media_use_stage import resolve_sfx_timing

        # Cue IDs refer to actual measured narration, not an authored motion
        # phase or a visual slot extended by silent lead-in/reading time.
        ids = [line["id"] for line in script["lines"]]
        _tags, bounds = _measured_lines(narration["lines"], blocked_error,
                                        expected_ids=ids, duration_s=total)
        cue_bounds = dict(zip(ids, bounds))
        for sfx in media_audio.get("sfx") or []:
            if not (repo_root / sfx["repo_path"]).is_file():
                raise blocked_error(f"sfx file missing: {sfx['repo_path']}")
            timing = resolve_sfx_timing(sfx, sfx["id"], cue_bounds=cue_bounds,
                                        duration_s=total, blocked_error=blocked_error)
            entry = {"file": sfx["repo_path"], "volume": sfx["volume"], **timing}
            if "cue_id" in timing:
                entry["narration_timeline_sha256"] = timeline_sha256
            if any(old["file"] == entry["file"] and old["at"] == entry["at"]
                   for old in placements):
                raise blocked_error(f"{sfx['id']}: duplicate sfx placement")
            placements.append(entry)
        if placements:
            storyboard["sfx"] = placements

    path = project / "script" / "storyboard.json"
    write_json(path, storyboard)
    return {"storyboard": storyboard, "shots": len(shots), "path": path}
