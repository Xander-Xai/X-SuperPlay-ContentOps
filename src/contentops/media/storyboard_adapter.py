"""Translate M5's evidence chain into the storyboard the pinned composer reads.

M5 and the M4.5 integration sample each built a storyboard, and they did not
agree. M5 emits ``duration_s``, ``caption``, ``narration``, ``claim`` and a
``source_type`` derived from its own asset map; ``manifest_to_storyboard`` emits
``duration``, ``shot_id`` and ``source``, and only it emits ``video``. The
composer reads ``duration`` and ``video``, so M5's own builder could not express
a clip at all and its per-shot timing was ignored.

This module is the single mapping. It is deliberately not a second asset list:
every shot comes from a line that already has an asset and a measured duration,
and it refuses rather than substituting a still or a default.

Rules enforced here, all raising :class:`StoryboardContractError`:

- a shot needs a positive measured duration;
- a video shot needs both the ``video`` key and an existing file;
- a declared asset that does not exist stops the build;
- ``duration`` and ``duration_s`` always carry the same value, so a receipt
  reader and the composer cannot disagree about a shot's length.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math
import hashlib
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence

VIDEO_SUFFIXES = (".mp4", ".mov", ".webm", ".m4v", ".mkv")

#: Asset types that mean "moving picture". ``motion`` is the M4.5 name for a
#: rendered clip; ``video`` is the M5 name.
VIDEO_TYPES = ("video", "motion", "generated_video")


class StoryboardContractError(Exception):
    """A shot cannot be expressed without guessing. The build must stop."""


@dataclass(frozen=True)
class NarrationSegment:
    """A semantic script unit timed by the measured narration audio."""

    segment_id: str
    text: str
    start: float
    end: float
    claim: Any = None
    evidence_ref: Any = None

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class VisualShot:
    """One visual placement; several placements may explain one segment."""

    shot_id: str
    segment_id: str
    asset_id: str
    visual_role: str
    evidence_ref: Any
    duration_weight: float = 1.0
    variation: str = ""
    caption: str = ""
    visual_focus: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


VISUAL_ROLES = {"proof", "demo", "explain", "context", "transition"}


def is_video(asset_path: str, source_type: str) -> bool:
    if (source_type or "").lower() in VIDEO_TYPES:
        return True
    return Path(asset_path).suffix.lower() in VIDEO_SUFFIXES


def _positive_duration(value: Any, shot_id: str) -> float:
    try:
        duration = float(value)
    except (TypeError, ValueError):
        raise StoryboardContractError(
            f"shot {shot_id!r} has no numeric duration ({value!r})")
    if not math.isfinite(duration) or duration <= 0:
        raise StoryboardContractError(
            f"shot {shot_id!r} has a non-positive duration ({duration})")
    return round(duration, 3)


def validate_visual_order(lines: Sequence[Dict[str, Any]],
                          visual_shots: Sequence[Dict[str, Any]] | None) -> None:
    """A visual plan is ordered author content, not a bag of interchangeable clips."""
    if visual_shots is None:
        return
    if not isinstance(visual_shots, (list, tuple)) or not visual_shots:
        raise StoryboardContractError("VISUAL_PLAN_REQUIRED")
    if not isinstance(lines, (list, tuple)) or not lines or any(not isinstance(line, dict) for line in lines):
        raise StoryboardContractError("VISUAL_NARRATION_PLAN_INVALID")
    ids = [str(line.get("id") or f"segment-{index + 1:03d}")
           for index, line in enumerate(lines)]
    order = {cue: index for index, cue in enumerate(ids)}
    if len(order) != len(ids):
        raise StoryboardContractError("DUPLICATE_NARRATION_SEGMENT")
    prior = -1
    covered = set()
    for shot in visual_shots:
        if not isinstance(shot, dict) or str(shot.get("segment_id") or "") not in order:
            raise StoryboardContractError("VISUAL_SEGMENT_UNKNOWN")
        cue = str(shot["segment_id"])
        position = order[cue]
        if position < prior:
            raise StoryboardContractError("VISUAL_SEGMENT_ORDER_MISMATCH")
        covered.add(cue)
        prior = position
        try:
            weight = float(shot.get("duration_weight", 1.0))
        except (TypeError, ValueError):
            weight = 0.0
        if isinstance(shot.get("duration_weight"), bool) or not math.isfinite(weight) or weight <= 0:
            raise StoryboardContractError("VISUAL_DURATION_WEIGHT_INVALID")
    if covered != set(ids):
        raise StoryboardContractError("VISUAL_SEGMENT_MISSING")


ROLLS = {"A_ROLL", "B_ROLL"}
MOTION_MODES = {"SOURCE", "ANIMATE"}
# Source crops, arbitrary in/out and native audio are deliberately not supported
# by this cut contract. An explicit request must not disappear at the bridge.
VISUAL_SHOT_FIELDS = {"shot_id", "segment_id", "asset_id", "visual_role", "evidence_ref",
                      "duration_weight", "variation", "caption", "visual_focus", "roll",
                      "motion_mode", "style_variant", "animation_type", "animation", "audio_mode", "dna_role"}


def validate_roll_plan(lines: Sequence[Dict[str, Any]],
                       visual_shots: Sequence[Dict[str, Any]] | None,
                       *, required: bool = False) -> bool:
    """One reviewed visual list; explicit A/B plans preserve source/animation choice.

    The legacy one-shot path is still readable, not proof of this newer contract.
    No minimum B-roll ratio: narration or an uninterrupted demonstration can be
    the best choice, but at least one declared main visual must carry a film.
    """
    validate_visual_order(lines, visual_shots)
    active = required or any(isinstance(row, dict) and
                             ("roll" in row or "motion_mode" in row)
                             for row in (visual_shots or []))
    if not active:
        return False
    if not visual_shots:
        raise StoryboardContractError("AB_ROLL_PLAN_REQUIRED: choose primary visuals and meaningful support shots")
    ids = set()
    seen_main = False
    for row in visual_shots:
        if set(row) - VISUAL_SHOT_FIELDS or row.get("audio_mode", "dub") != "dub":
            raise StoryboardContractError("AB_ROLL_UNSUPPORTED_SHOT_FIELDS: prepare actual cropped/trimmed video first; native audio needs independent synchronization")
        shot_id = row.get("shot_id")
        role = row.get("visual_role")
        roll = row.get("roll")
        mode = row.get("motion_mode")
        focus = row.get("visual_focus")
        if (not isinstance(shot_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,50}", shot_id) or shot_id in ids
                or not isinstance(row.get("asset_id"), str) or not row["asset_id"].strip()
                or not isinstance(roll, str) or roll not in ROLLS
                or not isinstance(mode, str) or mode not in MOTION_MODES
                or not isinstance(role, str) or role not in VISUAL_ROLES
                or not isinstance(focus, str) or not focus.strip()):
            raise StoryboardContractError("AB_ROLL_SHOT_INVALID: each shot needs a unique id, asset, role, roll, motion mode and purpose")
        ids.add(shot_id)
        if "dna_role" in row and (not isinstance(row["dna_role"], str) or not row["dna_role"].strip()):
            raise StoryboardContractError("AB_ROLL_DNA_ROLE_INVALID")
        if roll == "A_ROLL":
            if role in {"context", "transition"}:
                raise StoryboardContractError("AB_ROLL_PRIMARY_REQUIRED: a context/transition insert is not the main visual")
            seen_main = True
        if mode == "ANIMATE" and role in {"proof", "demo"}:
            raise StoryboardContractError("AB_ROLL_EVIDENCE_MUST_REMAIN_SOURCE: generated visual support is not a real demonstration")
    if not seen_main:
        raise StoryboardContractError("AB_ROLL_PRIMARY_REQUIRED: at least one main visual is required")
    return True


def validate_visual_asset(row: Dict[str, Any], line: Dict[str, Any],
                          asset: Dict[str, Any], *, strict: bool,
                          evidence_ids: Iterable[str] | None = None) -> None:
    """Enforce the existing material scopes when a particular shot consumes them."""
    role = str(row.get("visual_role") or line.get("visual_role") or "explain").lower()
    roll = row.get("roll")
    reference = row.get("evidence_ref")
    kind = str(asset.get("type") or "").upper()
    origin = str(asset.get("origin") or "").upper()
    scope = str(asset.get("usage_scope") or "").upper()
    from contentops.media.stock_media import is_stock
    stock = is_stock(asset)
    generated = bool(asset.get("generated")) or kind.startswith("GENERATED") or kind in {
        "MOTION", "GENERATED_VIDEO"}
    # The rights gate may verify a source document's bytes *only* for a quote,
    # not license the document itself for display in a video.
    if origin == "SELF_CAPTURED" and (scope == "EVIDENCE_REVIEW_REQUIRED"
            or asset.get("crop") is not None or asset.get("trim_ms") is not None):
        raise StoryboardContractError("RECORDING_DERIVATIVE_REVIEW_REQUIRED: the raw intake crop/time is not a rendered and reviewed derivative")
    if scope == "CLAIM_VERIFICATION_ONLY" or asset.get("media_use_authorized") is False:
        raise StoryboardContractError("VISUAL_MATERIAL_EVIDENCE_ONLY: review the actual visual-use rights")
    from contentops.media.recording_derivative import derivative_recording
    if derivative_recording(asset) and (
            not strict or row.get("motion_mode") != "SOURCE" or line.get("claim") not in asset.get("claim_ids",[])):
        raise StoryboardContractError("RECORDING_REVIEWED_CLAIM_SOURCE_REQUIRED")
    declared_roles = asset.get("visual_role_allowlist")
    if declared_roles is not None and (not isinstance(declared_roles, (list, tuple))
                                      or role not in declared_roles):
        raise StoryboardContractError("VISUAL_ASSET_ROLE_FORBIDDEN")
    if stock:
        from contentops.media.stock_media import BROLL_ROLES
        if (not strict or role not in BROLL_ROLES or roll!="B_ROLL" or reference
                or row.get("motion_mode")!="SOURCE"):
            raise StoryboardContractError("STOCK_BROLL_ILLUSTRATION_ONLY")
    if role == "proof" or (strict and role == "demo" and line.get("claim")):
        if not reference:
            raise StoryboardContractError("proof shot needs evidence_ref")
        # Never treat an explicit negative evidence-capability marker as
        # positive just because the storyteller named some other evidence.
        if (stock or generated or asset.get("evidence_capable") is False or
                scope == "LOCAL_PREVIEW_ONLY"):
            raise StoryboardContractError("VISUAL_ASSET_NOT_FACTUAL_EVIDENCE")
        if strict and asset.get("evidence_capable") is not True:
            raise StoryboardContractError("VISUAL_EVIDENCE_CAPABILITY_REQUIRED")
        claims = asset.get("claim_ids")
        claim = line.get("claim")
        if claims is not None and (not isinstance(claims, list) or claim not in claims):
            raise StoryboardContractError("VISUAL_EVIDENCE_CLAIM_MISMATCH")
        if strict:
            allowed = set(str(value) for value in (evidence_ids or []))
            if not claim or (evidence_ids is not None and str(reference) not in allowed | {str(claim)}):
                raise StoryboardContractError("VISUAL_EVIDENCE_REFERENCE_MISMATCH")
            # Existing claim_ids, or an explicit source-artifact link, bind
            # the visual itself to what this narration is claiming.
            linked = (claims is not None and claim in claims) or any(
                str(asset.get(key) or "") == str(reference) for key in
                ("source_ref", "source_artifact_id", "evidence_ref"))
            if not linked:
                raise StoryboardContractError("VISUAL_EVIDENCE_ASSET_NOT_LINKED")
    if strict and role == "demo" and (generated or stock or asset.get("evidence_capable") is not True
                                     or scope == "LOCAL_PREVIEW_ONLY"):
        raise StoryboardContractError("VISUAL_DEMO_NOT_REAL: label the explanatory simulation as explain")


def validate_script_visual_assets(script: Dict[str, Any], assets: Dict[str, Any],
                                  *, claims: Dict[str, Any] | None = None,
                                  required: bool = False) -> bool:
    """Pre-provider and pre-compose validation use the same role predicate."""
    lines = script.get("lines") or []
    visuals = script.get("visual_shots")
    active = validate_roll_plan(lines, visuals, required=required)
    lines_by_id = {str(line.get("id") or ""): line for line in lines}
    if visuals is None:
        visuals = [{**line, "segment_id": line.get("id")} for line in lines]
    for row in visuals:
        line = lines_by_id.get(str(row.get("segment_id") or ""))
        if line is None:
            raise StoryboardContractError("VISUAL_SEGMENT_UNKNOWN")
        asset_id = str(row.get("asset_id") or line.get("asset_id") or "")
        asset = assets.get(asset_id)
        if not asset:
            raise StoryboardContractError("VISUAL_ASSET_UNREGISTERED: " + asset_id)
        evidence_ids = None
        if claims is not None:
            claim = claims.get(str(line.get("claim") or ""))
            evidence_ids = (claim.get("artifacts") or []) if isinstance(claim, dict) else getattr(claim, "artifacts", [])
        validate_visual_asset(row, line, asset, strict=active, evidence_ids=evidence_ids)
    return active


def build_shots(*,
                lines: Sequence[Dict[str, Any]],
                narration_lines: Sequence[Dict[str, Any]],
                assets: Dict[str, Any],
                repo_root: Path,
                project_root: Path | None = None,
                require_video_exists: bool = True,
                visual_shots: Sequence[Dict[str, Any]] | None = None) -> List[Dict[str, Any]]:
    """Map semantic narration to one or more visual placements.

    ``visual_shots`` is an explicit shot plan. Its rows point back to a
    semantic script line through ``segment_id``. Historical M5 projects omit
    that plan; they are converted to one placement per line without changing
    their existing asset, narration, caption, or measured timing contract.
    """
    if len(lines) != len(narration_lines):
        raise StoryboardContractError(
            f"{len(lines)} script lines but {len(narration_lines)} measured "
            f"narration timings — the timeline is not aligned")

    explicit_roll = validate_roll_plan(lines, visual_shots)
    planned_by_segment: Dict[str, List[Dict[str, Any]]] = {}
    for index, row in enumerate(visual_shots or ()):
        if not isinstance(row, dict):
            raise StoryboardContractError(f"visual_shots[{index}] must be an object")
        segment_id = str(row.get("segment_id") or "").strip()
        if not segment_id:
            raise StoryboardContractError(f"visual_shots[{index}] has no segment_id")
        planned_by_segment.setdefault(segment_id, []).append(row)

    for segment_id, rows in planned_by_segment.items():
        by_asset: Dict[str, List[Dict[str, Any]]] = {}
        for row in rows:
            by_asset.setdefault(str(row.get("asset_id") or ""), []).append(row)
        for asset_id, repeated in by_asset.items():
            if asset_id and len(repeated) > 1:
                reasons = [str(row.get("variation") or "").strip() for row in repeated]
                if any(not reason for reason in reasons) or len(set(reasons)) != len(reasons):
                    raise StoryboardContractError(
                        f"segment {segment_id!r} repeats asset {asset_id!r} without distinct variation reasons")

    line_ids = {str(line.get("id") or f"segment-{index + 1:03d}")
                for index, line in enumerate(lines)}
    unknown_segments = sorted(set(planned_by_segment) - line_ids)
    if unknown_segments:
        raise StoryboardContractError(
            "visual_shots reference unknown narration segment(s): "
            + ", ".join(unknown_segments))

    shots: List[Dict[str, Any]] = []
    used_shot_ids: set[str] = set()
    for index, (line, timing) in enumerate(zip(lines, narration_lines)):
        segment_id = str(line.get("id") or f"segment-{index + 1:03d}")
        segment_start = float(timing.get("start") or 0.0)
        if index + 1 < len(narration_lines) and narration_lines[index + 1].get("start") is not None:
            segment_end = float(narration_lines[index + 1].get("start") or 0.0)
        else:
            segment_end = segment_start + float(timing.get("duration") or 0.0)
        narration_segment = NarrationSegment(
            segment_id=segment_id,
            text=str(line.get("narration") or ""),
            start=segment_start,
            end=segment_end,
            claim=line.get("claim"),
            evidence_ref=line.get("evidence_ref") or line.get("claim"),
        )
        if narration_segment.end <= narration_segment.start:
            raise StoryboardContractError(
                f"narration segment {segment_id!r} has a non-positive measured span")
        segment_rows = planned_by_segment.get(segment_id)
        if visual_shots is not None and not segment_rows:
            raise StoryboardContractError(
                f"narration segment {segment_id!r} has no visual shot plan")
        if segment_rows:
            weights = []
            for row in segment_rows:
                try:
                    weight = float(row.get("duration_weight", 1.0))
                except (TypeError, ValueError):
                    weight = 0.0
                if weight <= 0:
                    raise StoryboardContractError(
                        f"visual shot {row.get('shot_id')!r} has a non-positive duration_weight")
                weights.append(weight)
        else:
            segment_rows = [{
                "shot_id": f"{line.get('asset_id') or 'shot'}__{index + 1:03d}",
                "segment_id": segment_id,
                "asset_id": line.get("asset_id"),
                "visual_role": str(line.get("visual_role") or "explain"),
                "evidence_ref": line.get("evidence_ref") or line.get("claim"),
                "duration_weight": 1.0,
                "caption": line.get("caption") or "",
            }]
            weights = [1.0]

        for sub_index, (row, weight) in enumerate(zip(segment_rows, weights)):
            asset_id = str(row.get("asset_id") or "").strip()
            if not asset_id:
                raise StoryboardContractError(
                    f"visual shot {row.get('shot_id')!r} has no asset_id")
            if asset_id not in assets:
                raise StoryboardContractError(
                    f"visual shot references unknown asset {asset_id!r}")
            role = str(row.get("visual_role") or "").strip().lower()
            if role not in VISUAL_ROLES:
                raise StoryboardContractError(
                    f"visual shot {row.get('shot_id')!r} has invalid visual_role {role!r}")
            evidence_ref = row.get("evidence_ref")
            if role == "proof" and not evidence_ref:
                raise StoryboardContractError(
                    f"proof shot {row.get('shot_id')!r} needs evidence_ref")
            asset = assets[asset_id]
            validate_visual_asset(row, line, asset, strict=explicit_roll)
            reference = asset.get("repo_path")
            if not reference:
                raise StoryboardContractError(f"asset {asset_id!r} has no repo_path")
            source_type = str(asset.get("type", "")).lower()
            duration = _positive_duration(timing.get("duration"), segment_id)
            video = is_video(reference, source_type)
            if video and require_video_exists:
                from contentops.media.media_paths import checked_asset_path
                try:
                    checked_asset_path(reference,repo_root=repo_root,project_root=project_root)
                except (OSError,ValueError):
                    raise StoryboardContractError(f"asset {asset_id!r} is declared as a clip but missing or unsafe on disk") from None
            shot_id = str(row.get("shot_id") or f"{asset_id}__{index + 1:03d}-{sub_index + 1:02d}")
            if shot_id in used_shot_ids:
                raise StoryboardContractError(f"duplicate shot_id {shot_id!r}")
            used_shot_ids.add(shot_id)
            visual_shot = VisualShot(
                shot_id=shot_id, segment_id=narration_segment.segment_id,
                asset_id=asset_id, visual_role=role, evidence_ref=evidence_ref,
                duration_weight=weight, variation=str(row.get("variation") or ""),
                caption=str(row.get("caption") or ""),
                visual_focus=str(row.get("visual_focus") or ""),
            )
            shot: Dict[str, Any] = {
                **visual_shot.as_dict(),
                "caption": row.get("caption") or (line.get("caption") if len(segment_rows) == 1 else ""),
                "narration": line.get("narration") if sub_index == 0 else "",
                "claim": line.get("claim"),
                "source": reference,
                "source_type": source_type,
                "duration_weight": weight,
                "duration": round(duration * weight / sum(weights), 3),
                "duration_s": round(duration * weight / sum(weights), 3),
                **({"roll": row["roll"], "motion_mode": row["motion_mode"]} if explicit_roll else {}),
                **({"dna_role": row["dna_role"]} if explicit_roll and "dna_role" in row else {}),
                **{key: asset[key] for key in ("generated", "evidence_capable") if key in asset},
            }
            if video:
                if explicit_roll:
                    # The existing measured narration is the one audio spine.
                    # Do not accidentally introduce the recording/stock sound.
                    shot["audio_mode"] = "dub"
                shot["video"] = reference
                shot["image"] = reference
                shot["motion"] = "static"
            else:
                shot["image"] = reference
                shot["motion"] = "static"
            shots.append(shot)
    return shots


def _roll_media_file(repo_root: Path, reference: str, project: Path | None = None) -> Path:
    from contentops.media.media_paths import checked_asset_path
    try:
        return checked_asset_path(reference,repo_root=repo_root,project_root=project)
    except (OSError, ValueError):
        raise StoryboardContractError("AB_ROLL_MEDIA_PATH_INVALID_OR_MISSING") from None


def _media_sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def composer_duration(shot: Dict[str,Any]) -> float:
    """One actual visible span; Easel consumes duration, not duration_s."""
    if shot.get("duration") is None:
        raise StoryboardContractError("AB_ROLL_COMPOSER_DURATION_MISMATCH")
    values=[shot.get(name) for name in ("duration","duration_s") if shot.get(name) is not None]
    if (not values or any(type(v) not in (int,float) or not math.isfinite(v) or v<=0 for v in values)
            or (len(values)==2 and abs(values[0]-values[1])>.001)):
        raise StoryboardContractError("AB_ROLL_COMPOSER_DURATION_MISMATCH")
    seconds=float(values[0])
    if "start" in shot or "end" in shot:
        start,end=shot.get("start"),shot.get("end")
        if (any(type(v) not in (int,float) or not math.isfinite(v) for v in (start,end))
                or start<0 or abs(end-start-seconds)>.002):
            raise StoryboardContractError("AB_ROLL_COMPOSER_SPAN_MISMATCH")
    return seconds


def check_roll_media_window(shot: Dict[str, Any], asset: Dict[str, Any], repo_root: Path,
                            *, inspect: bool, project: Path | None = None) -> Dict[str, Any]:
    """Actual source coverage cannot be inferred from a timeline or file name.

    The first cut window starts at 0 in an already-normalized clip. Explicit
    authoring must prepare a different range before registration; we never
    loop/freeze a short demonstration to satisfy a longer narrative interval.
    """
    reference = str(asset.get("repo_path") or "")
    path = _roll_media_file(repo_root, reference, project)
    if (shot.get("source") != reference or (shot.get("video") or shot.get("image")) != reference
            or not isinstance(asset.get("sha256"), str)
            or _media_sha(path) != asset["sha256"]):
        raise StoryboardContractError("AB_ROLL_MEDIA_IDENTITY_CHANGED")
    seconds=composer_duration(shot)
    if not shot.get("video"):
        return {"sha256": asset["sha256"], "kind": "STILL"}
    if inspect:
        from contentops.media.transport import ffprobe_json
        from contentops.media.video_qc import video_timeline_check
        try:
            actual = video_timeline_check(path, ffprobe_json(path))
        except (OSError, RuntimeError, ValueError, TypeError):
            raise StoryboardContractError("AB_ROLL_VIDEO_UNMEASURED") from None
        if not actual.get("ok") or abs(float(actual.get("video_start_s") or 0)) > 0.12:
            raise StoryboardContractError("AB_ROLL_VIDEO_UNMEASURED: normalize and recheck the actual display track")
        available = float(actual["video_end_s"]) - float(actual["video_start_s"])
        frames = int(actual["decoded_frames"])
    else:
        prior = shot.get("source_window") or {}
        try:
            available, frames = float(prior["available_s"]), int(prior["decoded_frames"])
        except (ValueError, TypeError, KeyError):
            raise StoryboardContractError("AB_ROLL_VIDEO_WINDOW_UNVERIFIED") from None
    if not math.isfinite(available) or available <= 0 or frames < 1 or available + 0.12 < seconds:
        raise StoryboardContractError("AB_ROLL_SOURCE_TOO_SHORT: split the cue or prepare a longer real clip; no looping as proof")
    result = {"sha256": asset["sha256"], "kind": "VIDEO", "available_s": round(available, 6),
              "decoded_frames": frames, "in_s": 0.0, "out_s": seconds}
    if not inspect and shot.get("source_window") != result:
        raise StoryboardContractError("AB_ROLL_VIDEO_WINDOW_STALE")
    return result


def validate_dub_audio_strategy(config: Dict[str, Any]) -> None:
    """Current video supports one DUB_NARRATION track, not native/KEEP audio."""
    for section in (config, config.get("narration"), config.get("target"), config.get("audio")):
        if isinstance(section, dict) and "audio_strategy" in section:
            if section["audio_strategy"] != "DUB_NARRATION":
                raise StoryboardContractError("NATIVE_AROLL_UNSUPPORTED: use an authorized, reviewed local narration")


def verify_current_board_timing(project: Path, script: Dict[str, Any], board: Dict[str, Any]) -> dict:
    """All typed placements share the actual cue timeline, not only stock shots."""
    import json
    from contentops.workflow.m5_transaction import _safe
    from contentops.workflow.m5_subtitles_stage import validate_timings
    from contentops.workflow.m5_storyboard_stage import align_shots_to_narration
    try:
        raw = _safe(project, "receipts/narration.json").read_bytes()
        narration = json.loads(raw.decode("utf-8"))
        if narration.get("schema") != "contentops.m5-narration/v1":
            raise ValueError("schema")
    except (OSError, ValueError, RuntimeError, TypeError, AttributeError):
        raise StoryboardContractError("AB_ROLL_CURRENT_NARRATION_TIMING_REQUIRED") from None
    validate_timings(script,narration,blocked_error=StoryboardContractError,require_ids=True)
    first,last=narration["lines"][0],narration["lines"][-1]
    if first["start"]>.05 or narration["duration_s"]-last["start"]-last["duration"]>.05:
        raise StoryboardContractError("AB_ROLL_TIMELINE_HEAD_TAIL_UNCOVERED")
    expected=[{"shot_id":row["shot_id"],"segment_id":row["segment_id"],
               "duration_weight":row.get("duration_weight",1.)} for row in script["visual_shots"]]
    align_shots_to_narration(expected,narration["lines"],blocked_error=StoryboardContractError)
    shots=board.get("shots") or []
    if [row.get("shot_id") for row in shots]!=[row["shot_id"] for row in expected]:
        raise StoryboardContractError("AB_ROLL_CURRENT_SHOT_ORDER_CHANGED")
    result={}
    for actual,planned in zip(shots,expected):
        duration=composer_duration(actual)
        if (actual.get("segment_id")!=planned["segment_id"]
                or abs(duration-planned["duration"])>.001
                or actual.get("start")!=planned["start"] or actual.get("end")!=planned["end"]):
            raise StoryboardContractError("AB_ROLL_CURRENT_CUE_INTERVAL_CHANGED")
        if (actual.get("video") and actual.get("audio_mode")!="dub"
                or actual.get("audio_mode") not in (None,"dub")):
            raise StoryboardContractError("NATIVE_AROLL_UNSUPPORTED")
        result[planned["shot_id"]]={k:planned[k] for k in ("segment_id","start","end","duration")}
        result[planned["shot_id"]]["narration_receipt_sha256"]=hashlib.sha256(raw).hexdigest()
    return result


def current_roll_authority(project: Path, repo_root: Path, script: Dict[str, Any]) -> Dict[str, Any] | None:
    """Recheck the same A/B placements and bytes during current handoff selection."""
    import json
    active = validate_roll_plan(script.get("lines") or [], script.get("visual_shots"))
    if not active:
        return None
    from contentops.workflow.m5_transaction import _safe
    manifest = json.loads(_safe(project, "sources/assets.json").read_text(encoding="utf-8"))
    board = json.loads(_safe(project, "script/storyboard.json").read_text(encoding="utf-8"))
    stage = json.loads(_safe(project, "receipts/motion-stage.json").read_text(encoding="utf-8"))
    claims = json.loads(_safe(project, "script/claims.json").read_text(encoding="utf-8"))
    assets = {str(asset["id"]): asset for asset in manifest["assets"]}
    if len(assets) != len(manifest["assets"]):
        raise StoryboardContractError("AB_ROLL_ASSET_DUPLICATE")
    validate_script_visual_assets(script, assets, claims={row["id"]:row for row in claims["claims"]})
    from contentops.media.stock_selection import validate_plan
    validate_plan(project,repo_root,script)
    timing = verify_current_board_timing(project,script,board)
    planned = script["visual_shots"]
    shots = board.get("shots") or []
    if ([row.get("shot_id") for row in shots] != [row["shot_id"] for row in planned]
            or board.get("ab_roll_policy") != "CURRENT_EXPLICIT"):
        raise StoryboardContractError("AB_ROLL_STORYBOARD_STALE")
    motion = {row.get("placement_id"):row.get("asset_id") for row in stage.get("shots") or []}
    expected = {row["shot_id"] for row in planned if row["motion_mode"] == "ANIMATE"}
    if stage.get("state") != "OK" or set(motion) != expected:
        raise StoryboardContractError("AB_ROLL_MOTION_SELECTION_MISMATCH")
    # Import the existing canonical payload digest, not a new checksum contract.
    import json as _json
    expected_sha = hashlib.sha256(_json.dumps(script, sort_keys=True, ensure_ascii=False,
                                      separators=(",", ":")).encode("utf-8")).hexdigest()
    if stage.get("script_sha256") != expected_sha:
        raise StoryboardContractError("AB_ROLL_MOTION_CONTEXT_CHANGED")
    output = {}
    for plan, shot in zip(planned, shots):
        shot_id = plan["shot_id"]
        selected = motion[shot_id] if shot_id in expected else plan["asset_id"]
        if (any(shot.get(key) != plan.get(key) for key in ("segment_id","visual_role","roll","motion_mode","dna_role"))
                or (shot.get("video") and shot.get("audio_mode") != "dub")
                or shot.get("asset_id") != selected or selected not in assets):
            raise StoryboardContractError("AB_ROLL_STORYBOARD_STALE")
        measured = check_roll_media_window(shot, assets[selected], repo_root, inspect=False,project=project)
        if shot.get("source_window") != measured:
            raise StoryboardContractError("AB_ROLL_MEDIA_WINDOW_STALE")
        # Include the *planned* source used by an animation as well as its
        # selected generated output. Neither may become stale at delivery.
        source = assets[plan["asset_id"]]
        source_sha = _media_sha(_roll_media_file(repo_root, str(source.get("repo_path") or ""),project))
        if source_sha != source.get("sha256"):
            raise StoryboardContractError("AB_ROLL_MEDIA_IDENTITY_CHANGED")
        output[shot_id] = {"selected": selected, "planned_source_sha256": source_sha, "window": measured,
                           "timeline": timing[shot_id]}
        from contentops.media.recording_derivative import verify_selected_shot
        recording = verify_selected_shot(project,repo_root,shot)
        if recording is not None:
            output[shot_id]["recording_review"] = recording
        from contentops.media.stock_selection import verify_selected_shot as verify_stock_shot
        stock = verify_stock_shot(project,repo_root,shot)
        if stock is not None:
            output[shot_id]["stock_review"] = stock
    return output


def shot_is_video(shot: Dict[str, Any]) -> bool:
    return bool(shot.get("video"))


def timeline_duration(shots: Iterable[Dict[str, Any]]) -> float:
    return round(sum(float(shot.get("duration") or 0.0) for shot in shots), 3)
