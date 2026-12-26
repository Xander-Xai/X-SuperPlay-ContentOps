"""Catalog and local resolution for the operator's BGM library.

``config/media/bgm-library.json`` is the tracked catalog: it names the tracks
this repository may use as background music, but carries no audio bytes and no
rights approval. The downloaded audio files and one
``contentops.media-rights-review/v1`` record per track stay on the operator's
host under the library root (default ``assert/bgm/``, override with
``CONTENTOPS_BGM_LIBRARY``). Nothing is downloaded, fetched or rights-cleared
by this module.

A track is ``USABLE`` only when all three hold:

* an audio file exists directly under the library root and matches the track by
  its id or title, ignoring case and punctuation (``The king.mp3`` matches the
  track ``the-king`` / ``The king``);
* a sibling ``<id>.rights.json`` passes the existing ``rights_gate`` policy
  and binds the current audio bytes through ``audio_sha256`` (computed with
  ``contentops.media.fingerprint.sha256_file``), so a replacement file cannot
  reuse an earlier approval;
* the bytes can be read and hashed.

Anything else is reported with a named state and reasons, never guessed.
Importing happens per project: the selected audio and its review record are
copied into ``<project>/assets/bgm/`` and registered in
``<project>/sources/assets.json`` so the pinned assembler can verify them.
After narration exists, ``compute_voice_margin_mix`` uses the existing
``bgm_planner`` gain math and loudness measured over the placed narration
program window (looped/truncated as the pinned Easel plays it), deriving the
linear ``bgm_volume`` for the ``max_db_below_voice`` target (at least 18 dB);
no fixed percentage is accepted.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional

from contentops.media.audio import AudioMeasurements
from contentops.media.bgm_planner import AUDIO_SUFFIXES, build_mix_plan
from contentops.media.fingerprint import sha256_file
from contentops.media.rights_gate import (
    RIGHTS_CLAIM_SCHEMA,
    RIGHTS_SCHEMA,
    RightsError,
    validate_declared_asset,
    validate_request_rights,
)

LIBRARY_SCHEMA = "contentops.bgm-library/v1"
STAGE_SCHEMA = "contentops.m5-bgm-library/v1"
MIX_SCHEMA = "contentops.m5-bgm-library-mix/v1"
ASSET_MANIFEST_SCHEMA = "contentops.m5-assets/v1"
DEFAULT_LOCAL_ROOT = "assert/bgm"
LOCAL_ROOT_ENV = "CONTENTOPS_BGM_LIBRARY"
MIN_DB_BELOW_VOICE = 18.0
#: Integrated loudness at or below this is silence/unmeasured, not quiet music.
SILENCE_LUFS_FLOOR = -70.0
SILENCE_PEAK_DB = -50.0
TRACK_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")

USABLE = "USABLE"
MISSING_FILE = "MISSING_FILE"
AMBIGUOUS_FILE = "AMBIGUOUS_FILE"
LINKED_FILE = "LINKED_FILE"
INVALID_FILE = "INVALID_FILE"
RIGHTS_PENDING = "RIGHTS_PENDING"
NO_USABLE_TRACK = "NO_USABLE_TRACK"


class BgmLibraryError(ValueError):
    """The library or a selected track cannot be used; nothing was guessed."""

    def __init__(self, code: str, detail: str):
        super().__init__(detail)
        self.code = code
        self.detail = detail


def _normalise(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value).casefold())


def _number(value: Any, *, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise BgmLibraryError("BGM_LIBRARY_INVALID", f"{label} must be a number")
    return float(value)


def load_library(path: Path) -> Dict[str, Any]:
    """Read and validate the tracked BGM catalog. Raises BgmLibraryError."""
    path = Path(path)
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise BgmLibraryError("BGM_LIBRARY_UNREADABLE", f"cannot read {path.name}: {exc}") from None
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise BgmLibraryError("BGM_LIBRARY_INVALID", f"{path.name} is not valid JSON: {exc}") from None
    if not isinstance(data, dict) or data.get("schema") != LIBRARY_SCHEMA:
        raise BgmLibraryError("BGM_LIBRARY_INVALID", f"{path.name} is not {LIBRARY_SCHEMA}")
    tracks = data.get("tracks")
    if not isinstance(tracks, list) or not tracks:
        raise BgmLibraryError("BGM_LIBRARY_INVALID", "tracks must be a non-empty list")
    seen = set()
    clean_tracks: List[Dict[str, Any]] = []
    for index, row in enumerate(tracks):
        if not isinstance(row, dict):
            raise BgmLibraryError("BGM_LIBRARY_INVALID", f"tracks[{index}] must be an object")
        track_id = str(row.get("id") or "").strip()
        title = str(row.get("title") or "").strip()
        if not TRACK_ID_RE.fullmatch(track_id):
            raise BgmLibraryError("BGM_LIBRARY_INVALID",
                                  f"tracks[{index}].id must match {TRACK_ID_RE.pattern}")
        if not title:
            raise BgmLibraryError("BGM_LIBRARY_INVALID", f"tracks[{index}].title is required")
        if track_id in seen:
            raise BgmLibraryError("BGM_LIBRARY_INVALID", f"duplicate track id {track_id!r}")
        seen.add(track_id)
        moods = row.get("moods") or []
        if not isinstance(moods, list) or any(not isinstance(item, str) for item in moods):
            raise BgmLibraryError("BGM_LIBRARY_INVALID", f"{track_id}: moods must be a list of strings")
        clean_tracks.append({"id": track_id, "title": title,
                             "moods": [item.strip().lower() for item in moods if item.strip()]})

    if "default_volume" in data:
        # Legacy metadata only. Mixing no longer accepts a fixed volume; the
        # gain is measured after narration exists. Keep validating the field so
        # an older catalog stays readable without changing its behaviour.
        legacy_volume = _number(data.get("default_volume"), label="default_volume")
        if not 0.0 < legacy_volume <= 1.0:
            raise BgmLibraryError("BGM_LIBRARY_INVALID",
                                  "default_volume must be greater than 0 and at most 1")
    margin = _number(data.get("max_db_below_voice", MIN_DB_BELOW_VOICE), label="max_db_below_voice")
    if margin < MIN_DB_BELOW_VOICE:
        raise BgmLibraryError(
            "BGM_LIBRARY_INVALID",
            f"max_db_below_voice must be at least {MIN_DB_BELOW_VOICE:g} dB")
    local_root = str(data.get("local_root") or DEFAULT_LOCAL_ROOT).strip()
    if not local_root or Path(local_root).is_absolute() or ".." in Path(local_root).parts:
        raise BgmLibraryError("BGM_LIBRARY_INVALID",
                              "local_root must be a relative path without parent traversal")
    local_root_env = str(data.get("local_root_env") or LOCAL_ROOT_ENV).strip()
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", local_root_env):
        raise BgmLibraryError("BGM_LIBRARY_INVALID", "local_root_env is not an environment variable name")
    return {
        "schema": LIBRARY_SCHEMA,
        "local_root": local_root.replace("\\", "/"),
        "local_root_env": local_root_env,
        "max_db_below_voice": margin,
        "tracks": clean_tracks,
    }


def resolve_library_root(library: Mapping[str, Any], repo_root: Path,
                         *, env: Optional[Mapping[str, str]] = None) -> Path:
    """Return the local library directory; an environment override wins."""
    env_map = os.environ if env is None else env
    env_name = str(library.get("local_root_env") or LOCAL_ROOT_ENV)
    raw = str(env_map.get(env_name) or library.get("local_root") or DEFAULT_LOCAL_ROOT).strip()
    candidate = Path(raw).expanduser()
    if not candidate.is_absolute():
        candidate = Path(repo_root) / candidate
    return candidate.resolve(strict=False)


def _display_root(root: Path, repo_root: Path) -> str:
    try:
        return root.resolve().relative_to(Path(repo_root).resolve()).as_posix()
    except ValueError:
        return "<CONTENTOPS_BGM_LIBRARY>"


def _rights_for_track(track_id: str, root_dir: Path,
                      problems: List[str], *,
                      audio_sha256: Optional[str] = None) -> Optional[Dict[str, Any]]:
    rights_name = f"{track_id}.rights.json"
    rights_path = root_dir / rights_name
    if rights_path.is_symlink():
        problems.append(f"rights record {rights_name} is a link")
        return None
    if not rights_path.is_file():
        problems.append(f"rights record missing: {rights_name}")
        return None
    try:
        record = json.loads(rights_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        problems.append(f"rights record {rights_name} is unreadable: {exc}")
        return None
    if not isinstance(record, dict) or record.get("schema") != RIGHTS_SCHEMA:
        problems.append(f"rights record {rights_name} is not {RIGHTS_SCHEMA}")
        return None
    # The current `contentops.media-rights-review/v1` schema has no asset digest
    # field, so a historical approval would otherwise clear any replacement file
    # with the same track name. The library requires `audio_sha256` (computed
    # with the existing `contentops.media.fingerprint.sha256_file` primitive)
    # and fails closed when it is missing or names different bytes. Promoting
    # this digest into the shared sidecar contract itself needs an owner/schema
    # decision; until then this is the narrow, fail-closed binding for BGM.
    if audio_sha256 is not None:
        bound = record.get("audio_sha256")
        if not isinstance(bound, str) or not re.fullmatch(r"[0-9a-f]{64}", bound.strip().lower()):
            problems.append(
                f"rights record {rights_name} does not bind current audio bytes: "
                "audio_sha256 is missing or invalid (use the sha256_file digest "
                "of the reviewed audio)")
            return None
        if bound.strip().lower() != audio_sha256:
            problems.append(
                f"rights record {rights_name} binds different audio bytes: "
                f"audio_sha256 {bound.strip().lower()[:12]} != current {audio_sha256[:12]}")
            return None
    claim = {
        "schema": RIGHTS_CLAIM_SCHEMA,
        "license_id": record.get("license_id"),
        "source_url": record.get("source_url"),
        "reviewed_by": record.get("reviewed_by"),
        "reviewed_at": record.get("reviewed_at"),
        "review_evidence": rights_name,
        "attribution": record.get("attribution") or "",
        "synthetic": bool(record.get("synthetic", False)),
    }
    try:
        validated = validate_request_rights({"rights": claim}, root_dir)
    except RightsError as exc:
        problems.append(f"rights record refused: {exc}")
        return None
    if audio_sha256 is not None:
        validated["reviewed_audio_sha256"] = audio_sha256
    return validated


def resolve_track(track: Mapping[str, Any], root_dir: Path) -> Dict[str, Any]:
    """Resolve one catalog entry to a local file and a passing rights record."""
    track_id = str(track["id"])
    title = str(track["title"])
    problems: List[str] = []
    file_path: Optional[Path] = None
    digest: Optional[str] = None
    file_state: Optional[str] = None

    if not root_dir.is_dir():
        problems.append("library root directory is missing")
        file_state = MISSING_FILE
    else:
        wanted = {_normalise(track_id), _normalise(title)}
        matches = sorted(
            (item for item in root_dir.iterdir()
             if item.suffix.casefold() in AUDIO_SUFFIXES
             and _normalise(item.stem) in wanted),
            key=lambda item: item.name.casefold(),
        )
        if not matches:
            problems.append(
                f"no audio file matching '{track_id}' or '{title}' in the library root")
            file_state = MISSING_FILE
        elif len(matches) > 1:
            problems.append(
                "ambiguous audio files: " + ", ".join(item.name for item in matches))
            file_state = AMBIGUOUS_FILE
        else:
            candidate = matches[0]
            if candidate.is_symlink():
                problems.append(f"linked audio file refused: {candidate.name}")
                file_state = LINKED_FILE
            elif not candidate.is_file() or candidate.stat().st_size <= 0:
                problems.append(f"audio file is empty or unreadable: {candidate.name}")
                file_state = INVALID_FILE
            else:
                file_path = candidate
                try:
                    digest = sha256_file(candidate)
                except OSError as exc:
                    problems.append(f"audio file is unreadable: {candidate.name}: {exc}")
                    file_state = INVALID_FILE
                    file_path = None

    rights = _rights_for_track(track_id, root_dir, problems,
                               audio_sha256=digest)
    if file_state is None and rights is not None:
        state = USABLE
    elif file_state is not None:
        state = file_state
    else:
        state = RIGHTS_PENDING
    return {
        "id": track_id,
        "title": title,
        "state": state,
        "file_name": file_path.name if file_path is not None else None,
        "sha256": digest,
        "rights": rights,
        "problems": problems,
    }


def resolve_library(library: Mapping[str, Any], repo_root: Path, *,
                    env: Optional[Mapping[str, str]] = None,
                    library_root: Optional[Path] = None) -> Dict[str, Any]:
    """Resolve every catalog entry against the local library root."""
    root_dir = Path(library_root) if library_root is not None else resolve_library_root(
        library, repo_root, env=env)
    tracks = [resolve_track(track, root_dir) for track in library.get("tracks") or []]
    usable = [track for track in tracks if track["state"] == USABLE]
    return {
        "schema": LIBRARY_SCHEMA,
        "state": "READY" if usable else NO_USABLE_TRACK,
        "local_root": _display_root(root_dir, repo_root),
        "root_exists": root_dir.is_dir(),
        "tracks": tracks,
        "usable_count": len(usable),
        "total_count": len(tracks),
    }


def select_track(resolved: Mapping[str, Any], *, track_id: Optional[str] = None,
                 selection_key: str = "") -> Dict[str, Any]:
    """Pick one usable track: explicit id wins, otherwise deterministic rotation."""
    tracks = list(resolved.get("tracks") or [])
    requested = str(track_id or "auto").strip()
    if requested and requested != "auto":
        selected = next((row for row in tracks if row.get("id") == requested), None)
        if selected is None:
            raise BgmLibraryError(
                "BGM_TRACK_UNKNOWN",
                f"unknown track {requested!r}; known ids: "
                + ", ".join(str(row.get("id")) for row in tracks))
        if selected.get("state") != USABLE:
            raise BgmLibraryError(
                "BGM_TRACK_NOT_USABLE",
                f"{requested}: {selected.get('state')}: "
                + "; ".join(selected.get("problems") or []))
        return {"schema": LIBRARY_SCHEMA, "state": "SELECTED", "selection": "explicit",
                "track": selected, "usable_count": sum(
                    1 for row in tracks if row.get("state") == USABLE)}
    usable = [row for row in tracks if row.get("state") == USABLE]
    if not usable:
        raise BgmLibraryError(
            "BGM_NO_USABLE_TRACK",
            "no usable local BGM track: "
            + "; ".join(f"{row.get('id')}={row.get('state')}" for row in tracks))
    index = 0
    if selection_key:
        digest = hashlib.sha256(str(selection_key).encode("utf-8")).digest()
        index = int.from_bytes(digest[:8], "big") % len(usable)
    return {
        "schema": LIBRARY_SCHEMA, "state": "SELECTED",
        "selection": "deterministic_rotation" if selection_key else "first_usable",
        "track": usable[index], "usable_count": len(usable),
    }


def _finite_number(value: Any) -> bool:
    return (not isinstance(value, bool) and isinstance(value, (int, float))
            and math.isfinite(float(value)))


def _measurement_summary(measurement: Any) -> Dict[str, Any]:
    return {
        "codec": getattr(measurement, "codec", None),
        "duration_s": getattr(measurement, "duration_s", None),
        "integrated_lufs": getattr(measurement, "integrated_lufs", None),
        "true_peak_db": getattr(measurement, "true_peak_db", None),
        "peak_db": getattr(measurement, "peak_db", None),
        "loudness_range_lu": getattr(measurement, "loudness_range_lu", None),
        "window_s": getattr(measurement, "window_s", None),
        "source_duration_s": getattr(measurement, "source_duration_s", None),
        "looped": getattr(measurement, "looped", None),
    }


def _validate_measurement(measurement: Any, label: str, *,
                          blocked_error: type[Exception]) -> float:
    if measurement is None:
        raise blocked_error(f"bgm library mix: {label} measurement is missing")
    lufs = getattr(measurement, "integrated_lufs", None)
    if not _finite_number(lufs):
        raise blocked_error(
            f"bgm library mix: {label} integrated loudness is missing, silent or "
            "invalid; refusing a fixed volume fallback")
    lufs = float(lufs)
    if lufs <= SILENCE_LUFS_FLOOR:
        raise blocked_error(
            f"bgm library mix: {label} integrated loudness {lufs:.1f} LUFS is at or "
            f"below the silence floor {SILENCE_LUFS_FLOOR:.1f} LUFS")
    peak = getattr(measurement, "peak_db", None)
    if peak is not None:
        if not _finite_number(peak):
            raise blocked_error(f"bgm library mix: {label} sample peak is invalid")
        if float(peak) <= SILENCE_PEAK_DB:
            raise blocked_error(
                f"bgm library mix: {label} peak {float(peak):.1f} dB is at or below "
                f"the silence floor {SILENCE_PEAK_DB:.1f} dB")
    true_peak = getattr(measurement, "true_peak_db", None)
    if true_peak is not None and not _finite_number(true_peak):
        raise blocked_error(f"bgm library mix: {label} true peak is invalid")
    duration = getattr(measurement, "duration_s", None)
    if not _finite_number(duration) or float(duration) <= 0:
        raise blocked_error(
            f"bgm library mix: {label} duration is missing, non-positive or invalid")
    loudness_range = getattr(measurement, "loudness_range_lu", None)
    if loudness_range is not None and (not _finite_number(loudness_range)
                                       or float(loudness_range) < 0):
        raise blocked_error(f"bgm library mix: {label} loudness range is invalid")
    return lufs


def compute_voice_margin_mix(
    voice: AudioMeasurements,
    track: AudioMeasurements,
    *,
    max_db_below_voice: float,
    blocked_error: type[Exception] = ValueError,
    track_asset_id: str = "",
) -> Dict[str, Any]:
    """Derive the pinned Easel ``bgm_volume`` from measured loudness.

    Uses the existing ``contentops.media.bgm_planner.build_mix_plan`` gain math:
    target track LUFS = measured narration LUFS - ``max_db_below_voice``; the
    resulting dB gain is converted with ``10 ** (gain_db / 20)``, the
    linear-amplitude convention implied by the checked-in contract (ADR-008's
    upstream 0.25 default and the adapter's pass-through of finite nonnegative
    values). Checked-in sources do not state the upstream mixing formula, so
    the mix receipt records that assumption and the final-mix limit explicitly.
    The planner may clamp an upward gain to its true-peak ceiling, which only
    moves the track further below the voice. Pass measurements taken over the
    placed program window (see ``contentops.media.audio.measure_audio``) so the
    reported integrated LUFS describes what the pinned Easel actually plays.
    Missing, silent or invalid measurements fail closed; no fixed percentage
    fallback exists.
    """
    if not _finite_number(max_db_below_voice):
        raise blocked_error("bgm library mix: max_db_below_voice must be a finite number")
    margin = float(max_db_below_voice)
    if margin < MIN_DB_BELOW_VOICE:
        raise blocked_error(
            f"bgm library mix: max_db_below_voice must be at least "
            f"{MIN_DB_BELOW_VOICE:g} dB, got {margin:g}")
    voice_lufs = _validate_measurement(voice, "narration", blocked_error=blocked_error)
    track_lufs = _validate_measurement(track, "bgm track", blocked_error=blocked_error)
    try:
        plan = build_mix_plan(
            voice, track, target_duration_s=float(voice.duration_s),
            max_db_below_voice=margin, track_asset_id=track_asset_id)
    except (TypeError, ValueError) as exc:
        raise blocked_error(f"bgm library mix: planner refused measurements: {exc}") from None
    if plan.get("state") != "PLANNED":
        raise blocked_error(
            f"bgm library mix: {plan.get('state') or 'UNPLANNED'}: "
            f"{plan.get('reason') or 'no measured gain'}")
    gain_db = plan.get("gain_db")
    if not _finite_number(gain_db):
        raise blocked_error("bgm library mix: planner produced a non-finite gain")
    gain_db = float(gain_db)
    try:
        volume = 10 ** (gain_db / 20.0)
    except OverflowError:
        raise blocked_error("bgm library mix: gain overflows a linear volume") from None
    if not math.isfinite(volume) or volume <= 0:
        raise blocked_error("bgm library mix: linear volume must be finite and positive")
    # Compare the unrounded margin. The planner rounds gain_db to 0.01 dB, so a
    # raw margin of 17.996 dB must fail closed rather than display as 18.0.
    raw_effective_track_lufs = track_lufs + gain_db
    raw_margin_db = voice_lufs - raw_effective_track_lufs
    if raw_margin_db < margin - 1e-9:
        raise blocked_error(
            f"bgm library mix: measured margin {raw_margin_db:.3f} dB is below "
            f"{margin:g} dB after planner gain rounding")
    return {
        "schema": MIX_SCHEMA,
        "state": "PLANNED",
        "max_db_below_voice": margin,
        "voice_integrated_lufs": round(voice_lufs, 3),
        "track_integrated_lufs": round(track_lufs, 3),
        "target_track_lufs": plan["target_track_lufs"],
        "effective_track_lufs": round(raw_effective_track_lufs, 3),
        "measured_margin_db": round(raw_margin_db, 3),
        "gain_db": gain_db,
        "volume": volume,
        "volume_basis": ("10**(gain_db/20) under the checked-in linear bgm_volume "
                         "convention; target = measured narration LUFS - "
                         "max_db_below_voice"),
        "gain_basis": plan["gain_basis"],
        "loudness_checks": list(plan["loudness_checks"]),
        "duck": plan["duck"],
        "window": {
            "voice_s": getattr(voice, "window_s", None),
            "track_s": getattr(track, "window_s", None),
            "track_source_duration_s": getattr(track, "source_duration_s", None),
            "track_looped": getattr(track, "looped", None),
        },
        "voice": _measurement_summary(voice),
        "track": _measurement_summary(track),
    }


def credits_text(track: Mapping[str, Any]) -> str:
    """Human-readable credit line for the selected track; never invents an author."""
    rights = track.get("rights") or {}
    parts = [f"Music: {track.get('title')} ({rights.get('license_id') or 'unrecorded'})"]
    if rights.get("attribution"):
        parts.append(str(rights["attribution"]))
    if rights.get("source_url"):
        parts.append(f"Source: {rights['source_url']}")
    return " — ".join(parts)


def import_track(project: Path, track: Mapping[str, Any], library_root: Path, *,
                  repo_root: Path,
                  relative_label: Callable[..., str]) -> Dict[str, Any]:
    """Copy a usable library track into one project and register it as an asset."""
    if track.get("state") != USABLE or not track.get("rights"):
        raise BgmLibraryError("BGM_TRACK_NOT_USABLE",
                              f"{track.get('id')}: track is not usable")
    project = Path(project).resolve()
    library_root = Path(library_root)
    source_audio = library_root / str(track.get("file_name") or "")
    if (not source_audio.is_file() or source_audio.is_symlink()
            or source_audio.suffix.casefold() not in AUDIO_SUFFIXES):
        raise BgmLibraryError("BGM_SOURCE_MISSING", "library audio file is missing or unsafe")
    try:
        audio_bytes = source_audio.read_bytes()
    except OSError as exc:
        raise BgmLibraryError("BGM_SOURCE_UNREADABLE", f"cannot read library audio: {exc}") from None
    digest = hashlib.sha256(audio_bytes).hexdigest()
    if digest != track.get("sha256"):
        raise BgmLibraryError("BGM_SOURCE_CHANGED",
                              "library audio changed after it was resolved; rerun the check")

    target_dir = project / "assets" / "bgm"
    if target_dir.is_symlink():
        raise BgmLibraryError("BGM_TARGET_UNSAFE", "project assets/bgm is a link")
    target_dir.mkdir(parents=True, exist_ok=True)
    try:
        target_dir.resolve().relative_to(project)
    except ValueError:
        raise BgmLibraryError("BGM_TARGET_UNSAFE",
                              "project assets/bgm resolves outside the project") from None

    audio_target = target_dir / f"{track['id']}{source_audio.suffix.casefold()}"
    if audio_target.is_symlink():
        raise BgmLibraryError("BGM_TARGET_UNSAFE", "imported audio target is a link")
    if not audio_target.is_file() or audio_target.read_bytes() != audio_bytes:
        audio_target.write_bytes(audio_bytes)
    if sha256_file(audio_target) != digest:
        raise BgmLibraryError("BGM_IMPORT_FAILED", "copied audio digest does not match the source")

    rights_source = library_root / f"{track['id']}.rights.json"
    if not rights_source.is_file() or rights_source.is_symlink():
        raise BgmLibraryError("BGM_RIGHTS_MISSING", "library rights record is missing or unsafe")
    rights_bytes = rights_source.read_bytes()
    try:
        rights_record = json.loads(rights_bytes.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise BgmLibraryError("BGM_RIGHTS_INVALID",
                              f"library rights record is unreadable: {exc}") from None
    bound = (rights_record.get("audio_sha256")
             if isinstance(rights_record, dict) else None)
    if not isinstance(bound, str) or bound.strip().lower() != digest:
        raise BgmLibraryError(
            "BGM_RIGHTS_UNBOUND",
            "library rights record no longer binds these audio bytes; re-review the file")
    rights_target = target_dir / f"{track['id']}.rights.json"
    if rights_target.is_symlink():
        raise BgmLibraryError("BGM_TARGET_UNSAFE", "imported rights target is a link")
    if not rights_target.is_file() or rights_target.read_bytes() != rights_bytes:
        rights_target.write_bytes(rights_bytes)
    rights_relative = f"assets/bgm/{track['id']}.rights.json"

    rights_info = track.get("rights") or {}
    rights_claim = {
        "schema": RIGHTS_CLAIM_SCHEMA,
        "license_id": rights_info.get("license_id"),
        "source_url": rights_info.get("source_url"),
        "reviewed_by": rights_info.get("reviewed_by"),
        "reviewed_at": rights_info.get("reviewed_at"),
        "review_evidence": rights_relative,
        "attribution": rights_info.get("attribution") or "",
        "synthetic": bool(rights_info.get("synthetic", False)),
    }
    row = {
        "id": f"bgm-{track['id']}",
        "type": "BGM",
        "origin": "BGM_LIBRARY",
        "title": track["title"],
        "repo_path": relative_label(audio_target, repo_root),
        "sha256": digest,
        "permission": "LICENSED",
        "usage_scope": "background music under narration; never claim evidence",
        "evidence_capable": False,
        "license": rights_info.get("license_id"),
        "attribution": rights_info.get("attribution") or "",
        "rights": rights_claim,
        "rights_review_audio_sha256": rights_info.get("reviewed_audio_sha256"),
    }
    try:
        validate_declared_asset(row, project)
    except RightsError as exc:
        raise BgmLibraryError("BGM_RIGHTS_INVALID", f"rights gate refused the imported track: {exc}") from None

    manifest_path = project / "sources" / "assets.json"
    if not manifest_path.is_file():
        raise BgmLibraryError("BGM_ASSET_MANIFEST_MISSING",
                              "sources/assets.json is required before importing BGM")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BgmLibraryError("BGM_ASSET_MANIFEST_INVALID", f"sources/assets.json is unreadable: {exc}") from None
    if not isinstance(manifest, dict) or not isinstance(manifest.get("assets"), list):
        raise BgmLibraryError("BGM_ASSET_MANIFEST_INVALID",
                              "sources/assets.json must be an object with an assets list")
    rows = [item for item in manifest["assets"] if isinstance(item, dict)]
    conflicts = [item for item in rows
                 if str(item.get("type") or "").upper() == "BGM"
                 and item.get("origin") != "BGM_LIBRARY"]
    if conflicts:
        raise BgmLibraryError(
            "BGM_SOURCE_CONFLICT",
            "project already declares a non-library BGM asset; use one BGM source only")
    kept = [item for item in manifest["assets"]
            if not (isinstance(item, dict) and item.get("origin") == "BGM_LIBRARY")]
    kept.append(row)
    manifest["assets"] = kept
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
    return {
        "asset": row,
        "audio": {
            "id": row["id"],
            "repo_path": row["repo_path"],
            "sha256": digest,
            "license": rights_info.get("license_id"),
            "attribution": rights_info.get("attribution") or "",
        },
        "rights": rights_info,
    }


__all__ = [
    "ASSET_MANIFEST_SCHEMA",
    "BgmLibraryError",
    "LIBRARY_SCHEMA",
    "LOCAL_ROOT_ENV",
    "MIX_SCHEMA",
    "MIN_DB_BELOW_VOICE",
    "NO_USABLE_TRACK",
    "SILENCE_LUFS_FLOOR",
    "SILENCE_PEAK_DB",
    "STAGE_SCHEMA",
    "USABLE",
    "compute_voice_margin_mix",
    "credits_text",
    "import_track",
    "load_library",
    "resolve_library",
    "resolve_library_root",
    "resolve_track",
    "select_track",
]
