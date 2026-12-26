"""M5 stages that add one operator-approved local BGM track to a project.

The stage is opt-in through ``project.yaml``::

    bgm_library:
      enabled: true
      track: auto          # or a catalog id such as lifetime

It resolves the local library (``config/media/bgm-library.json`` plus the
operator's downloaded files and rights records), selects one usable track,
copies that track and its review record into the project, registers it in
``sources/assets.json`` and writes ``receipts/bgm-library-stage.json``.

No fixed volume is accepted: the gain must be derived after the actual
narration exists. ``stage_bgm_library_mix`` measures the staged narration and
the imported track over the assembled narration program window with
``contentops.media.audio.measure_audio``: the track is looped at the input when
shorter than the window and truncated at the window's end, matching how the
pinned Easel places a BGM source (looped, output bounded by the project video
duration). It applies the existing ``bgm_planner.build_mix_plan`` gain math
for the catalog's ``max_db_below_voice`` (at least 18 dB), records the measured
values in ``receipts/bgm-library-mix.json`` and returns the linear
``bgm_volume`` for the pinned Easel storyboard. Missing, silent, invalid or
unknowable windows fail closed. The path beyond the narration window (native
dialogue, post-processed H3 avatar bookends, final mix) is not claimed and
stays an explicit owner decision.

No download, network or paid call happens here. A missing file, a missing or
refused/unbound rights record, or a conflicting BGM source blocks the run
instead of silently dropping the requested music.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

from contentops.media.audio import measure_audio
from contentops.media.bgm_library import (
    BgmLibraryError,
    MIX_SCHEMA,
    MIN_DB_BELOW_VOICE,
    STAGE_SCHEMA,
    compute_voice_margin_mix,
    credits_text,
    import_track,
    load_library,
    resolve_library,
    resolve_library_root,
    select_track,
)
from contentops.media.fingerprint import sha256_file


def _sha256_if_file(path: Path, label: str, *, blocked_error: type[Exception]) -> str:
    if not path.is_file():
        raise blocked_error(f"bgm library mix: {label} is missing")
    try:
        return sha256_file(path)
    except OSError as exc:
        raise blocked_error(f"bgm library mix: {label} is unreadable: {exc}") from None


def _contained_audio_path(root: Path, value: Any, label: str, *,
                          blocked_error: type[Exception]) -> tuple[Path, str]:
    if not isinstance(value, str) or not value.strip():
        raise blocked_error(f"bgm library mix: {label} path is missing")
    relative = Path(value.removeprefix("project://"))
    if relative.is_absolute():
        raise blocked_error(f"bgm library mix: {label} must be relative")
    resolved_root = Path(root).resolve()
    target = (resolved_root / relative).resolve()
    try:
        target.relative_to(resolved_root)
    except ValueError:
        raise blocked_error(f"bgm library mix: {label} escapes the allowed root") from None
    return target, relative.as_posix()


def stage_bgm_library(
    project: Path,
    config: Mapping[str, Any],
    *,
    repo_root: Path,
    blocked_error: type[Exception],
    write_json: Any,
    relative_label: Any,
    media_audio: Optional[Mapping[str, Any]] = None,
    library_manifest: Optional[Path] = None,
    library_root: Optional[Path] = None,
    env: Optional[Mapping[str, str]] = None,
) -> Dict[str, Any]:
    """Resolve, import and receipt one library BGM track for the project."""
    disabled = {"state": "DISABLED", "audio": {"bgm": None}}
    settings = config.get("bgm_library")
    if settings is None or settings is False:
        return disabled
    if not isinstance(settings, Mapping):
        raise blocked_error("bgm_library must be a mapping")
    if settings.get("enabled") is not True:
        return disabled
    for flag in ("allow_network", "allow_paid", "allow_download", "download"):
        if settings.get(flag):
            raise blocked_error(
                "bgm_library is local-only; downloads, network and paid flags are not allowed")
    if "volume" in settings:
        raise blocked_error(
            "bgm_library.volume is not accepted: library BGM gain is derived from "
            "measured narration loudness after narration exists")
    if media_audio and media_audio.get("bgm"):
        raise blocked_error(
            "a project can declare only one bgm source: media_use bgm and "
            "bgm_library cannot both be active")

    manifest_path = (Path(library_manifest) if library_manifest is not None
                     else Path(repo_root) / "config" / "media" / "bgm-library.json")
    try:
        library = load_library(manifest_path)
    except BgmLibraryError as exc:
        raise blocked_error(f"bgm library manifest: {exc.code}: {exc.detail}") from None
    root_dir = (Path(library_root) if library_root is not None
                else resolve_library_root(library, repo_root, env=env))
    resolved = resolve_library(library, repo_root, env=env, library_root=root_dir)

    track_setting = settings.get("track", "auto")
    if track_setting is None or track_setting == "":
        track_setting = "auto"
    if not isinstance(track_setting, str):
        raise blocked_error("bgm_library.track must be 'auto' or a catalog track id")
    selection_key = str(config.get("id") or Path(project).name)
    try:
        selection = select_track(resolved, track_id=track_setting,
                                 selection_key=selection_key)
    except BgmLibraryError as exc:
        raise blocked_error(f"{exc.code}: {exc.detail}") from None

    track = selection["track"]
    try:
        imported = import_track(project, track, root_dir, repo_root=repo_root,
                                relative_label=relative_label)
    except BgmLibraryError as exc:
        raise blocked_error(f"{exc.code}: {exc.detail}") from None

    rights = track.get("rights") or {}
    receipt = {
        "schema": STAGE_SCHEMA,
        "state": "OK",
        "selected_track": {
            "id": track["id"],
            "title": track["title"],
            "sha256": track["sha256"],
            "selection": selection["selection"],
            "selection_key": selection_key,
        },
        "asset_id": imported["asset"]["id"],
        "repo_path": imported["asset"]["repo_path"],
        "mix_policy": {
            "max_db_below_voice": library["max_db_below_voice"],
            "mode": "measured_after_narration",
            "receipt": "receipts/bgm-library-mix.json",
        },
        "library_local_root": resolved["local_root"],
        "rights": {
            "license_id": rights.get("license_id"),
            "source_url": rights.get("source_url"),
            "reviewed_by": rights.get("reviewed_by"),
            "reviewed_at": rights.get("reviewed_at"),
            "attribution": rights.get("attribution") or "",
            "third_party": rights.get("third_party"),
            "synthetic": rights.get("synthetic"),
            "reviewed_audio_sha256": rights.get("reviewed_audio_sha256"),
        },
        "credits_text": credits_text(track),
        "download_attempted": False,
        "network": False,
        "paid": False,
        "production_ready": False,
        "publish_authorized": False,
        "human_review": "PENDING_FOUNDER_REVIEW",
    }
    write_json(Path(project) / "receipts" / "bgm-library-stage.json", receipt)
    audio_bgm = {**imported["audio"], "origin": "BGM_LIBRARY"}
    return {
        "state": "OK",
        "audio": {"bgm": audio_bgm},
        "asset": imported["asset"],
        "max_db_below_voice": library["max_db_below_voice"],
        "track": {
            "id": track["id"],
            "title": track["title"],
            "selection": selection["selection"],
            "sha256": track["sha256"],
        },
    }


def _finite_number(value: Any) -> bool:
    return (not isinstance(value, bool) and isinstance(value, (int, float))
            and math.isfinite(float(value)))


def _program_window_s(narration: Mapping[str, Any], *,
                      blocked_error: type[Exception]) -> tuple[float, float, str]:
    """Return ``(duration_s, storyboard_first_start_s, basis)`` for the program.

    The M5 storyboard aligns shots to the measured narration lines through
    ``m5_storyboard_stage._measured_lines`` and starts the first placement at
    the first measured bound, which may be nonzero. The video duration is the
    summed millisecond length from the first line start to the last line end,
    so ``duration_s`` is ``last_end - first_start``. The pinned Easel adds the
    narration file with ``-i`` and no ``-ss`` or ``atrim``, so both audio
    inputs play from offset zero: ``storyboard_first_start_s`` is recorded for
    traceability only and is never used as a measurement offset. Without
    lines, the measured narration duration starting at 0 is the only known
    bound. A missing or inconsistent window blocks instead of guessing one.
    """
    from contentops.workflow.m5_storyboard_stage import _measured_lines

    limit = narration.get("duration_s")
    limit_s: Optional[float] = None
    if limit is not None:
        if not _finite_number(limit) or float(limit) <= 0:
            raise blocked_error(
                "bgm library mix: narration duration_s must be a finite positive number")
        limit_s = float(limit)
    lines = narration.get("lines")
    if lines is not None:
        try:
            _ids, bounds = _measured_lines(
                lines, blocked_error, duration_s=limit_s)
        except blocked_error as exc:
            raise blocked_error(
                f"bgm library mix: narration lines did not validate: {exc}") from None
        first_start_ms = round(bounds[0][0] * 1000)
        last_end_ms = round(bounds[-1][1] * 1000)
        window_ms = last_end_ms - first_start_ms
        if window_ms <= 0:
            raise blocked_error(
                "bgm library mix: narration program window is not positive")
        return round(window_ms / 1000, 3), round(first_start_ms / 1000, 3), \
            "narration_lines_timeline_end"
    if limit_s is None:
        raise blocked_error(
            "bgm library mix: narration has no measured duration or line timings; "
            "the effective playback window is unknown")
    return round(limit_s, 3), 0.0, "narration_duration_s"


def stage_bgm_library_mix(
    project: Path,
    config: Mapping[str, Any],
    *,
    bgm_library: Mapping[str, Any],
    narration: Mapping[str, Any],
    repo_root: Path,
    blocked_error: type[Exception],
    write_json: Any,
    measure: Any = None,
) -> Dict[str, Any]:
    """Measure real narration and the placed BGM window, then derive ``bgm_volume``.

    This seam runs only after the narration stage has written its audio. The
    program window length comes from the measured narration record (the summed
    millisecond span from the first line start to the last line end as
    ``align_shots_to_narration`` places it, or the narration duration when lines
    are absent). Both audio inputs play from offset zero in the pinned Easel
    (``-i`` with no ``-ss`` or ``atrim``), so the narration is measured from
    offset zero over that clip length and the imported track over a window of
    the same length looped and truncated like the pinned Easel BGM placement.
    It keeps manual/media_use mix behaviour untouched: only the library BGM
    path is measured and rewritten with a computed volume.
    """
    if bgm_library.get("state") != "OK":
        return {"state": bgm_library.get("state", "DISABLED"),
                "audio": {"bgm": None}}
    audio = bgm_library.get("audio") if isinstance(bgm_library, Mapping) else None
    bgm_audio = audio.get("bgm") if isinstance(audio, Mapping) else None
    if not isinstance(bgm_audio, Mapping):
        raise blocked_error("bgm library mix: imported BGM audio record is missing")

    margin = bgm_library.get("max_db_below_voice")
    if (isinstance(margin, bool) or not isinstance(margin, (int, float))
            or float(margin) < MIN_DB_BELOW_VOICE):
        raise blocked_error(
            f"bgm library mix: max_db_below_voice must be at least "
            f"{MIN_DB_BELOW_VOICE:g} dB")

    if not isinstance(narration, Mapping):
        raise blocked_error("bgm library mix: narration record is missing")
    narration_path, narration_rel = _contained_audio_path(
        Path(project), narration.get("audio"), "narration audio",
        blocked_error=blocked_error)
    narration_actual = _sha256_if_file(
        narration_path, "narration audio", blocked_error=blocked_error)
    narration_sha = str(narration.get("sha256") or "").strip().lower()
    if len(narration_sha) != 64 or narration_sha != narration_actual:
        raise blocked_error(
            "bgm library mix: narration audio bytes do not match the narration receipt sha256")

    bgm_path, _ = _contained_audio_path(
        Path(repo_root), bgm_audio.get("repo_path"), "BGM audio",
        blocked_error=blocked_error)
    bgm_actual = _sha256_if_file(bgm_path, "BGM audio", blocked_error=blocked_error)
    bgm_sha = str(bgm_audio.get("sha256") or "").strip().lower()
    if len(bgm_sha) != 64 or bgm_sha != bgm_actual:
        raise blocked_error(
            "bgm library mix: imported BGM bytes do not match the registered asset sha256")

    window_s, storyboard_first_start_s, window_basis = _program_window_s(
        narration, blocked_error=blocked_error)

    meter = measure or measure_audio
    try:
        voice_metrics = meter(narration_path, window_s=window_s, loop=False)
        track_metrics = meter(bgm_path, window_s=window_s, loop=True)
    except blocked_error:
        raise
    except Exception as exc:  # noqa: BLE001 - a failed meter must fail closed
        raise blocked_error(
            f"bgm library mix: audio measurement failed ({type(exc).__name__}): {exc}"
        ) from None

    measured_voice_source = getattr(voice_metrics, "source_duration_s", None)
    if measured_voice_source is None:
        measured_voice_source = getattr(voice_metrics, "duration_s", None)
    if (not _finite_number(measured_voice_source)
            or window_s > float(measured_voice_source) + 0.05):
        raise blocked_error(
            "bgm library mix: narration program window exceeds the measured "
            "narration audio duration")
    track_source = getattr(track_metrics, "source_duration_s", None)
    if track_source is None:
        track_source = getattr(track_metrics, "duration_s", None)
    looped = getattr(track_metrics, "looped", None)
    if looped is None:
        looped = bool(_finite_number(track_source)
                      and window_s > float(track_source) + 1e-6)
    program_window = {
        "source_offset_s": 0.0,
        "storyboard_first_start_s": round(storyboard_first_start_s, 3),
        "duration_s": round(window_s, 3),
        "basis": window_basis,
        "scope": "narration_program_timeline",
        "track_source_duration_s": (round(float(track_source), 3)
                                    if _finite_number(track_source) else None),
        "track_looped": bool(looped),
        "track_play_mode": ("looped_and_truncated" if looped else "truncated"),
        "engine_behavior": (
            "pinned Easel adds the narration file with -i (no -ss or atrim) "
            "and loops the BGM source; both audio inputs play from offset zero "
            "and output is bounded by the project video duration"),
    }

    track_meta = bgm_library.get("track") if isinstance(bgm_library.get("track"), Mapping) else {}
    asset_meta = bgm_library.get("asset") if isinstance(bgm_library.get("asset"), Mapping) else {}
    mix = compute_voice_margin_mix(
        voice_metrics, track_metrics, max_db_below_voice=float(margin),
        blocked_error=blocked_error,
        track_asset_id=str(track_meta.get("id") or asset_meta.get("id") or bgm_audio.get("id") or ""))

    receipt = {
        "schema": MIX_SCHEMA,
        "state": "OK",
        "track": {
            "id": track_meta.get("id"),
            "sha256": track_meta.get("sha256") or bgm_sha,
            "asset_id": asset_meta.get("id") or bgm_audio.get("id"),
        },
        "bgm": {"repo_path": bgm_audio.get("repo_path"), "sha256": bgm_sha},
        "narration": {
            "path": narration_rel, "sha256": narration_actual,
            "program_window_s": round(window_s, 3),
        },
        "program_window": program_window,
        "max_db_below_voice": mix["max_db_below_voice"],
        "voice_integrated_lufs": mix["voice_integrated_lufs"],
        "track_integrated_lufs": mix["track_integrated_lufs"],
        "target_track_lufs": mix["target_track_lufs"],
        "effective_track_lufs": mix["effective_track_lufs"],
        "measured_margin_db": mix["measured_margin_db"],
        "gain_db": mix["gain_db"],
        "volume": mix["volume"],
        "volume_basis": mix["volume_basis"],
        "gain_basis": mix["gain_basis"],
        "loudness_checks": mix["loudness_checks"],
        "measurements": {"voice": mix["voice"], "track": mix["track"]},
        "engine": {
            "contract": "storyboard bgm + bgm_volume",
            "volume_semantics": (
                "assumed linear amplitude multiplier (10**(gain_db/20)); the adapter "
                "preserves finite nonnegative values and treats 0 as muted"),
            "verified_from": [
                "scripts/assemble_easel.py: passes finite nonnegative bgm_volume "
                "unchanged, treats 0 as muted, and notes Easel v0.3 uses "
                "`value or 0.25`",
                "docs/adr/ADR-008-media-use-adapter.md: storyboard accepts bgm and "
                "bgm_volume; defaults mirror upstream 0.25 (BGM) / 0.9 (SFX) and "
                "there is no per-track fade field",
                "pinned Easel v0.3.0 (bb3c8ff) auto-short-video/scripts/assemble.py: "
                "numeric bgm_volume goes to an FFmpeg volume filter, the BGM source "
                "loops, the mix is not normalized, and output is bounded by the "
                "project video duration (observed; the pinned source is not checked "
                "in here)",
            ],
            "unverified_from_checked_in_sources": [
                "that upstream bgm_volume is a linear amplitude multiplier rather "
                "than another scale",
                "upstream mixing, normalization order and ducking behaviour; no "
                "BGM ducking field exists in the checked-in contract",
            ],
            "ducking_applied": False,
            "duck_plan_not_applied": mix["duck"],
        },
        "enforcement": {
            "scope": "measured_source_track_in_program_window_integrated_lufs_target",
            "target_rule": (
                "track integrated LUFS over the placed program window "
                "(looped/truncated as the pinned Easel plays it) <= narration "
                "integrated LUFS over the same window - max_db_below_voice"),
            "program_window_s": round(window_s, 3),
            "program_window_basis": window_basis,
            "minimum_required_db": mix["max_db_below_voice"],
            "measured_margin_db": mix["measured_margin_db"],
            "final_mix_measured": False,
            "effective_playback_window_known": False,
            "not_verified": [
                "rendered mix loudness, style or auditory balance",
                "the effective playback window when native-dialogue shots or "
                "post-processed H3 avatar bookends extend or replace audio beyond "
                "the measured narration program window; the 18 dB margin is not "
                "claimed there",
                "engine-side normalization or filtering beyond the checked-in "
                "bgm_volume contract",
            ],
            "owner_decision": {
                "state": "REQUIRED_IF_FINAL_MIX_IS_THE_ACCEPTANCE_BAR",
                "detail": (
                    "This receipt bounds the measured source track against the measured "
                    "narration over the assembled narration program window, using the "
                    "pinned Easel loop/truncate placement and the assumed linear "
                    "bgm_volume convention. The final program window is not known at "
                    "this post-narration seam: if native-dialogue shots or "
                    "post-processed H3 avatar bookends extend or replace audio beyond "
                    "that window, or if the 18 dB rule must hold in the rendered mix, "
                    "an owner decision or pinned-engine measurement is required; it is "
                    "not claimed here."
                ),
            },
        },
        "download_attempted": False,
        "network": False,
        "paid": False,
        "production_ready": False,
        "publish_authorized": False,
        "human_review": "PENDING_FOUNDER_REVIEW",
    }
    write_json(Path(project) / "receipts" / "bgm-library-mix.json", receipt)
    audio_bgm = {
        **bgm_audio,
        "volume": mix["volume"],
        "origin": "BGM_LIBRARY",
        "mix": {
            "schema": MIX_SCHEMA,
            "gain_db": mix["gain_db"],
            "measured_margin_db": mix["measured_margin_db"],
            "max_db_below_voice": mix["max_db_below_voice"],
            "receipt": "receipts/bgm-library-mix.json",
        },
    }
    return {
        "state": "OK",
        "audio": {"bgm": audio_bgm},
        "mix": mix,
        "program_window": program_window,
        "track": bgm_library.get("track"),
        "receipt": "receipts/bgm-library-mix.json",
    }
