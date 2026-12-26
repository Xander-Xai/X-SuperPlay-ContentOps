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
the imported track with ``contentops.media.audio.measure_audio``, applies the
existing ``bgm_planner.build_mix_plan`` gain math for the catalog's
``max_db_below_voice`` (at least 18 dB), records the measured values in
``receipts/bgm-library-mix.json`` and returns the linear ``bgm_volume`` for the
pinned Easel storyboard. Missing, silent or invalid measurements fail closed.

No download, network or paid call happens here. A missing file, a missing or
refused/unbound rights record, or a conflicting BGM source blocks the run
instead of silently dropping the requested music.
"""

from __future__ import annotations

import json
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


def _project_audio_path(project: Path, value: Any, label: str, *,
                        blocked_error: type[Exception]) -> tuple[Path, str]:
    if not isinstance(value, str) or not value.strip():
        raise blocked_error(f"bgm library mix: {label} path is missing")
    raw = value.removeprefix("project://")
    relative = Path(raw)
    if relative.is_absolute() or ".." in relative.parts:
        raise blocked_error(f"bgm library mix: {label} must be project-relative")
    root = Path(project).resolve()
    target = (root / relative).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        raise blocked_error(f"bgm library mix: {label} escapes the project") from None
    return target, relative.as_posix()


def _repo_audio_path(repo_root: Path, value: Any, label: str, *,
                     blocked_error: type[Exception]) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise blocked_error(f"bgm library mix: {label} path is missing")
    root = Path(repo_root).resolve()
    target = (root / value.removeprefix("project://")).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        raise blocked_error(f"bgm library mix: {label} escapes the repository") from None
    return target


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
    library_manifest: Optional[Path] = None,
) -> Dict[str, Any]:
    """Measure real narration and imported BGM, then derive ``bgm_volume``.

    This seam runs only after the narration stage has written its audio. It
    keeps manual/media_use mix behaviour untouched: only the library BGM path
    is measured and rewritten with a computed volume.
    """
    if bgm_library.get("state") != "OK":
        return {"state": bgm_library.get("state", "DISABLED"),
                "audio": {"bgm": None}}
    audio = bgm_library.get("audio") if isinstance(bgm_library, Mapping) else None
    bgm_audio = audio.get("bgm") if isinstance(audio, Mapping) else None
    if not isinstance(bgm_audio, Mapping):
        raise blocked_error("bgm library mix: imported BGM audio record is missing")

    margin = bgm_library.get("max_db_below_voice")
    if margin is None:
        manifest_path = (Path(library_manifest) if library_manifest is not None
                         else Path(repo_root) / "config" / "media" / "bgm-library.json")
        try:
            margin = load_library(manifest_path)["max_db_below_voice"]
        except BgmLibraryError as exc:
            raise blocked_error(f"bgm library manifest: {exc.code}: {exc.detail}") from None
    if (isinstance(margin, bool) or not isinstance(margin, (int, float))
            or float(margin) < MIN_DB_BELOW_VOICE):
        raise blocked_error(
            f"bgm library mix: max_db_below_voice must be at least "
            f"{MIN_DB_BELOW_VOICE:g} dB")

    if not isinstance(narration, Mapping):
        raise blocked_error("bgm library mix: narration record is missing")
    narration_path, narration_rel = _project_audio_path(
        Path(project), narration.get("audio"), "narration audio",
        blocked_error=blocked_error)
    narration_actual = _sha256_if_file(
        narration_path, "narration audio", blocked_error=blocked_error)
    narration_sha = str(narration.get("sha256") or "").strip().lower()
    if len(narration_sha) != 64 or narration_sha != narration_actual:
        raise blocked_error(
            "bgm library mix: narration audio bytes do not match the narration receipt sha256")

    bgm_path = _repo_audio_path(
        Path(repo_root), bgm_audio.get("repo_path"), "BGM audio",
        blocked_error=blocked_error)
    bgm_actual = _sha256_if_file(bgm_path, "BGM audio", blocked_error=blocked_error)
    bgm_sha = str(bgm_audio.get("sha256") or "").strip().lower()
    if len(bgm_sha) != 64 or bgm_sha != bgm_actual:
        raise blocked_error(
            "bgm library mix: imported BGM bytes do not match the registered asset sha256")

    meter = measure or measure_audio
    try:
        voice_metrics = meter(narration_path)
        track_metrics = meter(bgm_path)
    except blocked_error:
        raise
    except Exception as exc:  # noqa: BLE001 - a failed meter must fail closed
        raise blocked_error(
            f"bgm library mix: audio measurement failed ({type(exc).__name__}): {exc}"
        ) from None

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
        "narration": {"path": narration_rel, "sha256": narration_actual},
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
            "volume_semantics": "linear gain multiplier; the adapter preserves 0 as muted",
            "verified_from": [
                "scripts/assemble_easel.py (passes finite nonnegative bgm_volume "
                "unchanged and notes Easel v0.3 uses `value or 0.25`)",
                "docs/adr/ADR-008-media-use-adapter.md (contract accepts bgm and "
                "bgm_volume; upstream default 0.25; no per-track fade field)",
                "research/CONTENT-MEDIA-WORKFLOW-2026-12-18.md (pinned Easel BGM "
                "uses only the fixed bgm_volume mix; native clip ducking is not BGM ducking)",
            ],
            "ducking_applied": False,
            "duck_plan_not_applied": mix["duck"],
        },
        "enforcement": {
            "scope": "measured_source_track_integrated_lufs_target",
            "target_rule": ("track integrated LUFS <= narration integrated LUFS - "
                            "max_db_below_voice"),
            "minimum_required_db": mix["max_db_below_voice"],
            "measured_margin_db": mix["measured_margin_db"],
            "final_mix_measured": False,
            "not_verified": [
                "rendered mix loudness, style or auditory balance",
                "native-audio shots or H3 avatar bookends outside the narration measurement",
                "engine-side normalization or filtering beyond the checked-in "
                "bgm_volume contract",
            ],
            "owner_decision": {
                "state": "REQUIRED_IF_FINAL_MIX_IS_THE_ACCEPTANCE_BAR",
                "detail": (
                    "This receipt bounds the measured source track against the measured "
                    "narration. If the 18 dB rule must hold in the rendered mix, including "
                    "native-audio shots, H3 avatar bookends or upstream mixing order, that "
                    "needs a pinned-engine measurement or mixer decision; it is not claimed here."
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
        "track": bgm_library.get("track"),
        "receipt": "receipts/bgm-library-mix.json",
    }
