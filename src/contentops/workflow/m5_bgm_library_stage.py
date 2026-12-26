"""M5 stage that adds one operator-approved local BGM track to a project.

The stage is opt-in through ``project.yaml``::

    bgm_library:
      enabled: true
      track: auto          # or a catalog id such as lifetime
      volume: 0.18         # optional; defaults to the catalog default

It resolves the local library (``config/media/bgm-library.json`` plus the
operator's downloaded files and rights records), selects one usable track,
copies that track and its review record into the project, registers it in
``sources/assets.json`` and writes ``receipts/bgm-library-stage.json``. The
returned ``audio.bgm`` entry is handed to the existing storyboard stage, which
writes ``bgm`` and ``bgm_volume`` for the pinned Easel assembler.

No download, network or paid call happens here. A missing file, a missing or
refused rights record, or a conflicting BGM source blocks the run instead of
silently dropping the requested music.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Mapping, Optional

from contentops.media.bgm_library import (
    BgmLibraryError,
    STAGE_SCHEMA,
    credits_text,
    import_track,
    load_library,
    resolve_library,
    resolve_library_root,
    select_track,
)


def _valid_volume(value: Any) -> bool:
    return (not isinstance(value, bool) and isinstance(value, (int, float))
            and 0.0 < float(value) <= 1.0)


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

    volume = settings.get("volume", library["default_volume"])
    if not _valid_volume(volume):
        raise blocked_error("bgm_library.volume must be a number greater than 0 and at most 1")
    volume = float(volume)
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
        "volume": volume,
        "max_db_below_voice": library["max_db_below_voice"],
        "library_local_root": resolved["local_root"],
        "rights": {
            "license_id": rights.get("license_id"),
            "source_url": rights.get("source_url"),
            "reviewed_by": rights.get("reviewed_by"),
            "reviewed_at": rights.get("reviewed_at"),
            "attribution": rights.get("attribution") or "",
            "third_party": rights.get("third_party"),
            "synthetic": rights.get("synthetic"),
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
    audio_bgm = {**imported["audio"], "volume": volume}
    return {
        "state": "OK",
        "audio": {"bgm": audio_bgm},
        "asset": imported["asset"],
        "track": {
            "id": track["id"],
            "title": track["title"],
            "selection": selection["selection"],
            "sha256": track["sha256"],
        },
    }
