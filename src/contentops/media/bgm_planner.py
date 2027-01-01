"""Local-only BGM/SFX planning: rights, mood, loudness-aware mix, attribution.

This is a planning layer, not a new audio engine and not a second BGM catalog:
the canonical operator catalog remains ``config/media/bgm-library.json``. It
reuses ``contentops.media.audio.measure_audio`` for real LUFS / true-peak
numbers and ``contentops.media.rights_gate`` for every rights decision, then
emits an ffmpeg filter description for the existing composer. No MoviePy, no
paid music vendor, no automatic download, and no fabricated rights review.

Beyond track selection and mixing it provides pure, offline helpers for the
video pipeline: anchor-clamped BGM dropout spans and their ffmpeg volume
expression (``normalize_bgm_dropouts`` / ``build_bgm_dropout_filter``),
hard-cut-dominant chapter transitions with ffmpeg xfade offsets computed by
planner arithmetic — no render is run, so measured runtime output duration is
``NOT_RUN`` (``plan_chapter_transitions``) — semantic-to-legacy local SFX cue
resolution
(``resolve_sfx_asset`` / ``resolve_sfx_asset_report``), and deterministic
stdlib procedural SFX WAV synthesis (``generate_procedural_sfx``). A
library-directory index (``index_audio_library``) delegates every row to the
canonical Rights Gate, reports unindexable rows in ``invalid_rows`` and fails
closed on a malformed manifest; local path helpers never download or clear
rights.

The decisive difference from a fixed ``bgm_volume`` percentage: the music gain
is derived from the *measured* integrated loudness of the narration and of the
track, and a sidechain duck reacts to the actual voice, not to a constant.
"""

from __future__ import annotations

import json
import math
import random
import re
import struct
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from contentops.media.fingerprint import sha256_file
from contentops.media.audio import (
    NORMALISATION_TRUE_PEAK_DB,
    AudioMeasurements,
    measure_audio,
)
from contentops.media.rights_gate import (
    RightsError,
    license_policy,
    validate_declared_asset,
)

SCHEMA = "contentops.bgm-plan/v1"
MANIFEST_SCHEMA = "contentops.m5-assets/v1"

MOODS = ("calm", "energetic", "cinematic", "focused", "tense")
ACCOUNT_MOOD_PREFERENCE: Dict[str, Sequence[str]] = {
    "x-superplay-1024": ("focused", "energetic", "cinematic"),
    "x-superplay-future-intelligence": ("calm", "focused", "cinematic"),
}
CONTENT_MOOD_PREFERENCE: Dict[str, Sequence[str]] = {
    "tech_review": ("calm", "focused"),
    "engineering_deep_dive": ("calm", "focused", "cinematic"),
    "product_demo": ("energetic", "focused"),
    "news": ("energetic", "tense"),
}

AUDIO_SUFFIXES = (".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg")
DEFAULT_MAX_DB_BELOW_VOICE = 18.0
DEFAULT_TRUE_PEAK_CEILING_DB = NORMALISATION_TRUE_PEAK_DB

# Chapter transitions stay short and hard cuts stay dominant (ported from #238).
MAX_CHAPTER_TRANSITION_S = 0.18
MIN_HARD_CUT_RATIO = 0.80

# BGM dropout spans are anchored at a cue and clamped to a 0.35-0.45 s window.
MIN_DROPOUT_S = 0.35
MAX_DROPOUT_S = 0.45
DEFAULT_DROPOUT_S = 0.40
MIN_DROPOUT_KEEP_S = 0.20
DROPOUT_FADE_OUT_S = 0.045
DROPOUT_FADE_IN_S = 0.065

# Procedural SFX synthesis parameters (stdlib only, deterministic seeds).
SFX_SAMPLE_RATE = 48000
SFX_TARGET_PEAK = 0.708  # -3.0 dBFS

_BGM_PLAN_ROOT = Path(__file__).resolve().parents[3]
_SFX_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")

# Semantic SFX cue names and their legacy fallbacks. These name local files;
# they are not a BGM catalog.
SEMANTIC_SFX_ALIASES: Dict[str, Tuple[str, ...]] = {
    "camera_whoosh": ("camera_whoosh", "whoosh_soft"),
    "card_pop": ("card_pop", "pop_crisp"),
    "node_tick": ("node_tick", "tick_mech"),
    "alert_buzz": ("alert_buzz", "thud_low"),
    "insight_chime": ("insight_chime", "pop_crisp"),
    "counter_rise": ("counter_rise", "tick_mech"),
    "whoosh": ("camera_whoosh", "whoosh_soft"),
    "pop": ("card_pop", "pop_crisp"),
    "tick": ("node_tick", "tick_mech"),
    "success": ("insight_chime", "pop_crisp"),
    "whoosh_soft": ("whoosh_soft", "camera_whoosh"),
    "pop_crisp": ("pop_crisp", "card_pop"),
    "tick_mech": ("tick_mech", "node_tick"),
    "thud_low": ("thud_low", "alert_buzz"),
}

# The ten procedural SFX cues, in stable generation order, with their default
# duration in milliseconds (legacy 4 first, then the V3-A 6 semantic cues).
PROCEDURAL_SFX_DURATION_MS: Dict[str, int] = {
    "whoosh_soft": 190,
    "pop_crisp": 95,
    "tick_mech": 85,
    "thud_low": 180,
    "camera_whoosh": 180,
    "card_pop": 90,
    "node_tick": 75,
    "alert_buzz": 190,
    "insight_chime": 210,
    "counter_rise": 200,
}


@dataclass
class TrackRecord:
    asset_id: str
    path: Path
    sha256: str = ""
    license_id: str = ""
    author: str = ""
    source_url: str = ""
    moods: List[str] = field(default_factory=list)
    duration_s: Optional[float] = None
    integrated_lufs: Optional[float] = None
    true_peak_db: Optional[float] = None
    peak_db: Optional[float] = None
    rights_state: str = "UNKNOWN"
    usable: bool = False
    reasons: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "asset_id": self.asset_id, "path": self.path.name, "sha256": self.sha256,
            "license_id": self.license_id, "author": self.author,
            "source_url": self.source_url, "moods": list(self.moods),
            "duration_s": self.duration_s, "integrated_lufs": self.integrated_lufs,
            "true_peak_db": self.true_peak_db, "peak_db": self.peak_db,
            "rights_state": self.rights_state, "usable": self.usable,
            "reasons": list(self.reasons),
        }


def _moods_from(row: Mapping[str, Any], path: Path) -> List[str]:
    raw = row.get("moods") or row.get("mood") or []
    if isinstance(raw, str):
        raw = [raw]
    elif not isinstance(raw, (list, tuple)):
        raw = []
    declared = [str(m).strip().lower() for m in raw if str(m).strip()]
    if not declared:
        declared = [token for token in re.split(r"[^a-z]+", path.stem.lower())
                    if token in MOODS]
    return [m for m in declared if m in MOODS]


def _sha256(path: Path) -> str:
    return sha256_file(path)


def _finite_float(value: Any) -> Optional[float]:
    """Return a finite float, or ``None`` for missing/bool/non-numeric/NaN."""
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _is_within(path: Path, root: Path) -> bool:
    """Whether ``path`` resolves to ``root`` or a descendant."""
    try:
        path.resolve().relative_to(root.resolve())
    except (OSError, ValueError):
        return False
    return True


def _disposition_is_synthetic(disposition: Mapping[str, Any]) -> bool:
    """Whether canonical Rights Gate metadata marks the audio synthetic."""
    if disposition.get("synthetic") is True:
        return True
    license_id = str(disposition.get("license_id") or "").strip()
    if not license_id:
        return False
    try:
        return bool(license_policy(license_id).get("synthetic_allowed"))
    except RightsError:
        return False


def _disposition_authorizes_media_use(disposition: Mapping[str, Any]) -> bool:
    """Whether a canonical disposition positively authorizes media use.

    ``media_use_authorized: True`` is affirmative. The owned and
    rights-reviewed records returned by ``validate_declared_asset`` carry a
    non-empty ``license_id`` instead and omit that key, while an evidence-only
    or denial disposition is refused earlier. Any other shape — neither
    affirmative marker and no ``license_id`` — is not approval and fails
    closed.
    """
    if disposition.get("media_use_authorized") is True:
        return True
    if disposition.get("evidence_only") or disposition.get("media_use_authorized") is False:
        return False
    return bool(str(disposition.get("license_id") or "").strip())


def _assess_local_track(
    record: TrackRecord,
    row: Mapping[str, Any],
    *,
    rights_root: Path,
    meter: Callable[[Path], AudioMeasurements],
    require_sha256: bool,
) -> None:
    """Shared fail-closed verification for one local BGM track record.

    The canonical Rights Gate decides clearance through its structured
    disposition. A manifest's self-declared ``rights_state`` is never trusted,
    and a row flagged synthetic cannot become usable. A track only becomes
    ``usable`` after the audio exists, its bytes match any declared digest, and
    ``validate_declared_asset`` returns a disposition that authorizes media use
    and is not evidence-only or synthetic/generated. A disposition that neither
    carries ``media_use_authorized: True`` nor a non-empty ``license_id`` from
    the gate fails closed as ``PENDING_HUMAN_REVIEW``.
    """
    if row.get("synthetic"):
        record.rights_state = "REJECTED_SYNTHETIC"
        record.reasons.append("reject: synthetic wave cannot serve as real BGM")
        return
    candidate = record.path
    if not candidate.is_file():
        record.reasons.append("reject: audio file missing")
        return
    try:
        actual = _sha256(candidate)
    except OSError as exc:
        record.reasons.append(f"reject: unreadable bytes: {exc}")
        return
    if require_sha256 and not record.sha256:
        record.rights_state = "PENDING_HUMAN_REVIEW"
        record.reasons.append(
            "reject: manifest row omits sha256; bytes cannot be verified")
        return
    if record.sha256 and actual != record.sha256:
        record.reasons.append("reject: sha256 does not match the manifest")
        return
    record.sha256 = actual

    try:
        disposition = validate_declared_asset(dict(row), rights_root)
    except RightsError as exc:
        record.rights_state = "PENDING_HUMAN_REVIEW"
        record.reasons.append(f"reject: rights gate refused: {exc}")
        return
    except (OSError, ValueError, TypeError) as exc:
        record.rights_state = "PENDING_HUMAN_REVIEW"
        record.reasons.append(f"reject: rights gate could not read the row: {exc}")
        return
    if not isinstance(disposition, Mapping):
        record.rights_state = "PENDING_HUMAN_REVIEW"
        record.reasons.append(
            "reject: rights gate returned no structured disposition")
        return
    if disposition.get("evidence_only") or disposition.get("media_use_authorized") is False:
        record.rights_state = "EVIDENCE_ONLY"
        record.reasons.append(
            "reject: rights gate disposition is evidence-only; "
            "media use is not authorized")
        return
    if not _disposition_authorizes_media_use(disposition):
        record.rights_state = "PENDING_HUMAN_REVIEW"
        record.reasons.append(
            "reject: rights gate disposition does not authorize media use")
        return
    if _disposition_is_synthetic(disposition):
        record.rights_state = "REJECTED_SYNTHETIC"
        record.reasons.append(
            "reject: canonical rights metadata marks this audio synthetic or generated")
        return
    record.rights_state = "CLEARED_LOCAL"

    metrics = meter(candidate)
    record.duration_s = metrics.duration_s
    record.integrated_lufs = metrics.integrated_lufs
    record.true_peak_db = metrics.true_peak_db
    record.peak_db = metrics.peak_db
    if metrics.true_peak_db is not None and metrics.true_peak_db > -1.0:
        record.reasons.append(
            f"warn: true peak {metrics.true_peak_db:.1f} dBTP is above -1.0 dBTP")
    if not record.moods:
        record.reasons.append("warn: no mood tag; falls back to lowest priority")
    record.usable = True
    record.reasons.append(
        "accept: local, hash-verified, rights-cleared, loudness measured")


def index_local_tracks(project_dir: Path, *,
                       manifest_path: Optional[Path] = None,
                       measure: Optional[Callable[[Path], AudioMeasurements]] = None
                       ) -> Dict[str, Any]:
    """Index rights-cleared local BGM tracks and their measured loudness.

    A track is only ``usable`` when its bytes match the recorded hash and the
    real Rights Gate clears it. Missing review records stay ``PENDING``; they
    are never silently upgraded into licensed music.
    """
    project = Path(project_dir).resolve()
    path = manifest_path or project / "sources" / "assets.json"
    meter = measure or measure_audio
    records: List[TrackRecord] = []
    if not path.is_file():
        return {"schema": SCHEMA, "state": "NO_LOCAL_TRACKS",
                "tracks": [], "reason": "sources/assets.json is absent"}

    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"schema": SCHEMA, "state": "NO_LOCAL_TRACKS", "tracks": [],
                "reason": f"manifest unreadable: {exc}"}
    if manifest.get("schema") != MANIFEST_SCHEMA:
        return {"schema": SCHEMA, "state": "NO_LOCAL_TRACKS", "tracks": [],
                "reason": "unsupported manifest schema"}

    for row in manifest.get("assets") or []:
        if not isinstance(row, Mapping):
            continue
        blob = " ".join(str(row.get(k) or "") for k in ("type", "kind", "role", "id")).lower()
        if not ("bgm" in blob or "music" in blob or "soundtrack" in blob):
            continue
        rel = str(row.get("repo_relative_path") or row.get("repo_path") or "")
        candidate = (project / rel) if rel else None
        if candidate is None or not rel.lower().endswith(AUDIO_SUFFIXES):
            continue
        if not candidate.is_file() and (project.parent.parent / rel).is_file():
            candidate = project.parent.parent / rel
        record = TrackRecord(asset_id=str(row.get("id") or candidate.name),
                             path=candidate,
                             sha256=str(row.get("sha256") or ""),
                             license_id=str(row.get("license") or ""),
                             author=str(row.get("author") or ""),
                             source_url=str(row.get("source_url") or ""),
                             moods=_moods_from(row, candidate))
        _assess_local_track(record, row, rights_root=project, meter=meter,
                            require_sha256=False)
        records.append(record)

    usable = [r for r in records if r.usable]
    return {
        "schema": SCHEMA,
        "state": "READY" if usable else "NO_LICENSED_TRACK",
        "tracks": [r.as_dict() for r in records],
        "usable_count": len(usable), "total_count": len(records),
        "license_policy": "local-only; no automatic download of third-party music",
    }


_LIBRARY_ROW_STRING_FIELDS = (
    "id", "path", "file", "sha256", "license", "license_id", "author",
    "source_url", "permission", "type", "evidence_use", "usage_scope",
)
_LIBRARY_ROW_BOOL_FIELDS = ("synthetic", "evidence_capable")
_LIBRARY_RIGHTS_STRING_FIELDS = (
    "schema", "license_id", "review_evidence", "source_url", "reviewed_by",
    "reviewed_at", "attribution",
)
_LIBRARY_RIGHTS_BOOL_FIELDS = ("synthetic", "rights_reviewed")


def _library_row_problem(row: Any) -> Optional[str]:
    """Return why a manifest ``bgm_tracks`` entry is malformed, or ``None``."""
    if not isinstance(row, Mapping):
        return "audio library manifest bgm_tracks entries must be JSON objects"
    for key in _LIBRARY_ROW_STRING_FIELDS:
        value = row.get(key)
        if value is not None and not isinstance(value, str):
            return f"audio library manifest {key} must be a string"
    for key in _LIBRARY_ROW_BOOL_FIELDS:
        value = row.get(key)
        if value is not None and not isinstance(value, bool):
            return f"audio library manifest {key} must be a boolean"
    moods = row.get("moods") if row.get("moods") is not None else row.get("mood")
    if moods is not None:
        if isinstance(moods, str):
            pass
        elif isinstance(moods, (list, tuple)) and all(
                isinstance(m, str) for m in moods):
            pass
        else:
            return "audio library manifest moods must be a string or a list of strings"
    rights = row.get("rights")
    if rights is not None:
        if not isinstance(rights, Mapping):
            return "audio library manifest rights must be an object"
        for key in _LIBRARY_RIGHTS_STRING_FIELDS:
            value = rights.get(key)
            if value is not None and not isinstance(value, str):
                return f"audio library manifest rights.{key} must be a string"
        for key in _LIBRARY_RIGHTS_BOOL_FIELDS:
            value = rights.get(key)
            if value is not None and not isinstance(value, bool):
                return f"audio library manifest rights.{key} must be a boolean"
    return None


def _sfx_map_problem(manifest: Mapping[str, Any]) -> str:
    """Return why a manifest ``sfx`` map is malformed, or ``""``."""
    if "sfx" not in manifest:
        return ""
    raw = manifest.get("sfx")
    if not isinstance(raw, Mapping):
        return "audio library manifest sfx must be an object"
    for name, entry in raw.items():
        if not isinstance(name, str) or not isinstance(entry, Mapping):
            return "audio library manifest sfx entries must be JSON objects"
        file_value = entry.get("file")
        if file_value is not None and not isinstance(file_value, str):
            return "audio library manifest sfx.file must be a string"
    return ""


def _library_manifest_problem(manifest: Mapping[str, Any]) -> str:
    """Return why a loaded audio-library manifest is malformed, or ``""``.

    This is the one shape validator for ``manifest.json``: ``bgm_tracks``
    must be a list of well-typed row objects and ``sfx`` must be an object of
    cue entries whose ``file`` is a string. ``index_audio_library`` and SFX
    resolution both call it, so the same malformed manifest yields the same
    ``INVALID_MANIFEST`` reason in either helper instead of one helper
    ignoring the section the other one rejects.
    """
    raw_tracks = manifest.get("bgm_tracks", [])
    if not isinstance(raw_tracks, list):
        return "audio library manifest bgm_tracks must be a list"
    for row in raw_tracks:
        problem = _library_row_problem(row)
        if problem is not None:
            return problem
    return _sfx_map_problem(manifest)


def _load_audio_library_manifest(
    lib: Path,
) -> Tuple[Optional[Mapping[str, Any]], str, str]:
    """Read ``lib/manifest.json`` with one classification for every helper.

    Returns ``(manifest, "", "")`` when the file is a readable JSON object, or
    ``(None, state, reason)`` where ``state`` is ``NO_LOCAL_TRACKS`` when the
    manifest is absent and ``INVALID_MANIFEST`` when it exists but cannot be
    read or is not a JSON object. Both ``index_audio_library`` and the SFX
    resolver reuse this classification, so a malformed manifest is reported in
    the same structured form and is never silently treated as an empty
    manifest.
    """
    manifest_path = lib / "manifest.json"
    if not manifest_path.is_file():
        return (None, "NO_LOCAL_TRACKS",
                f"audio library manifest absent: {manifest_path}")
    try:
        manifest_text = manifest_path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        return (None, "INVALID_MANIFEST",
                f"audio library manifest is not valid UTF-8: {exc}")
    except OSError as exc:
        return (None, "INVALID_MANIFEST",
                f"audio library manifest unreadable: {exc}")
    try:
        manifest = json.loads(manifest_text)
    except json.JSONDecodeError as exc:
        return (None, "INVALID_MANIFEST",
                f"audio library manifest is not valid JSON: {exc}")
    if not isinstance(manifest, Mapping):
        return (None, "INVALID_MANIFEST",
                "audio library manifest must be a JSON object")
    return manifest, "", ""


def _resolve_library_row_path(
    lib: Path, row: Mapping[str, Any]
) -> Tuple[Optional[Path], str]:
    """Resolve one library row's audio path inside ``lib`` or say why not.

    Returns ``(candidate, "")`` on success or ``(None, reason)`` when the row
    declares no ``path``/``file``, uses a non-audio suffix, cannot be resolved
    or escapes the library root. The reason is reported in ``invalid_rows``
    instead of silently dropping the row.
    """
    rel = str(row.get("path") or row.get("file") or "").strip()
    if not rel:
        return None, "reject: row declares no path or file"
    if not rel.lower().endswith(AUDIO_SUFFIXES):
        return None, f"reject: file {rel!r} does not use a supported audio suffix"
    try:
        candidate = (lib / rel).resolve()
    except (OSError, ValueError) as exc:
        return None, f"reject: file {rel!r} cannot be resolved: {exc}"
    if not _is_within(candidate, lib):
        return None, f"reject: file {rel!r} escapes the audio library root"
    return candidate, ""


def index_audio_library(
    library_dir: Path,
    *,
    measure: Optional[Callable[[Path], AudioMeasurements]] = None,
) -> Dict[str, Any]:
    """Index cleared local audio assets under an explicit root directory.

    This is a host-local helper, not a second BGM catalog: the canonical
    operator catalog remains ``config/media/bgm-library.json`` (resolved by
    ``contentops.media.bgm_library``), and no manifest or audio bytes are
    tracked here. Every path in the local manifest must stay inside
    ``library_dir``; synthetic placeholders and unlicensed rows are refused.

    Trust boundary: ``library_dir/manifest.json`` is self-declared, so a row's
    own ``rights_state`` string is never trusted or copied. Every row's
    clearance is the structured disposition returned by the canonical
    ``contentops.media.rights_gate.validate_declared_asset`` contract (an owned
    permission or a complete ``rights`` block with review evidence inside
    ``library_dir``), and its bytes must match the manifest ``sha256``. Only a
    media-use-authorized, non-synthetic disposition becomes ``CLEARED_LOCAL``
    and usable; an evidence-only disposition stays ``EVIDENCE_ONLY``, synthetic
    or generated audio stays ``REJECTED_SYNTHETIC``, and rows that omit
    ``sha256`` or fail the gate stay ``PENDING_HUMAN_REVIEW``. Malformed or
    unreadable manifests (an OSError, invalid UTF-8 or JSON, a non-object
    root, a non-list ``bgm_tracks`` or non-object entry, wrong field types,
    or a non-object ``sfx`` map/entry) fail closed as ``INVALID_MANIFEST``.
    The whole manifest shape is checked by the same validator SFX resolution
    uses, so either helper reports the same ``INVALID_MANIFEST`` reason for
    the same malformed file.

    Rows that cannot be indexed are never dropped silently: a row without a
    ``path``/``file``, with a non-audio suffix, with an unresolvable path or
    with a path that escapes ``library_dir`` is reported in ``invalid_rows``
    (``row_index``, ``asset_id``, ``file``, ``reason``) and counted in
    ``invalid_count``; it never enters ``tracks``/``total_count`` and can
    never become usable.
    """
    lib = Path(library_dir).resolve()
    base: Dict[str, Any] = {
        "schema": SCHEMA,
        "state": "NO_LOCAL_TRACKS",
        "tracks": [],
        "usable_count": 0,
        "total_count": 0,
        "invalid_rows": [],
        "invalid_count": 0,
        "library_dir": str(lib),
    }
    manifest, failure_state, failure_reason = _load_audio_library_manifest(lib)
    if manifest is None:
        return {**base, "state": failure_state, "reason": failure_reason}
    manifest_problem = _library_manifest_problem(manifest)
    if manifest_problem:
        return {**base, "state": "INVALID_MANIFEST", "reason": manifest_problem}
    raw_tracks = manifest.get("bgm_tracks", [])

    meter = measure or measure_audio
    records: List[TrackRecord] = []
    invalid_rows: List[Dict[str, Any]] = []
    for row_index, row in enumerate(raw_tracks):
        rel = str(row.get("path") or row.get("file") or "").strip()
        candidate, problem = _resolve_library_row_path(lib, row)
        if candidate is None:
            invalid_rows.append({
                "row_index": row_index,
                "asset_id": str(row.get("id") or "").strip() or None,
                "file": rel or None,
                "reason": problem,
            })
            continue
        record = TrackRecord(
            asset_id=str(row.get("id") or candidate.stem),
            path=candidate,
            sha256=str(row.get("sha256") or ""),
            license_id=str(row.get("license") or row.get("license_id") or ""),
            author=str(row.get("author") or ""),
            source_url=str(row.get("source_url") or ""),
            moods=_moods_from(row, candidate),
        )
        _assess_local_track(record, row, rights_root=lib, meter=meter,
                            require_sha256=True)
        records.append(record)

    usable = [r for r in records if r.usable]
    return {
        "schema": SCHEMA,
        "state": "READY" if usable else "NO_LICENSED_TRACK",
        "tracks": [r.as_dict() for r in records],
        "usable_count": len(usable),
        "total_count": len(records),
        "invalid_rows": invalid_rows,
        "invalid_count": len(invalid_rows),
        "library_dir": str(lib),
        "license_policy": "local-only; no download and no synthetic placeholder BGM",
    }


def _sfx_manifest_entries(
    lib: Path, sfx_map: Mapping[str, Any]
) -> Tuple[Dict[str, Path], List[Dict[str, Any]]]:
    """Split a validated manifest ``sfx`` map into targets and rejections.

    Returns ``(targets, rejected)``: ``targets`` maps each lower-cased cue
    name to the in-library audio file it declares, and ``rejected`` lists
    every entry that cannot be used — no ``file``, blank file, non-audio
    suffix, path escaping ``lib``, or file missing on disk — as
    ``{"cue", "file", "reason"}`` in manifest order, so an unusable entry is
    reported instead of silently skipped.
    """
    targets: Dict[str, Path] = {}
    rejected: List[Dict[str, Any]] = []
    for cue, entry in sfx_map.items():
        raw_file = entry.get("file")
        rel = raw_file.strip() if isinstance(raw_file, str) else ""
        if not rel:
            rejected.append({
                "cue": str(cue), "file": None,
                "reason": "reject: manifest sfx entry declares no file"})
            continue
        if not rel.lower().endswith(AUDIO_SUFFIXES):
            rejected.append({
                "cue": str(cue), "file": rel,
                "reason": f"reject: manifest sfx.file {rel!r} does not use a supported audio suffix"})
            continue
        try:
            target = (lib / rel).resolve()
        except (OSError, ValueError) as exc:
            rejected.append({
                "cue": str(cue), "file": rel,
                "reason": f"reject: manifest sfx.file {rel!r} cannot be resolved: {exc}"})
            continue
        if not _is_within(target, lib):
            rejected.append({
                "cue": str(cue), "file": rel,
                "reason": f"reject: manifest sfx.file {rel!r} escapes the audio library root"})
            continue
        if not target.is_file():
            rejected.append({
                "cue": str(cue), "file": rel,
                "reason": f"reject: manifest sfx.file {rel!r} does not exist"})
            continue
        targets[str(cue).strip().lower()] = target
    return targets, rejected


def resolve_sfx_asset_report(
    event_name: str,
    *,
    library_dir: Optional[Path] = None,
    fallback_sfx_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Resolve a semantic or legacy SFX cue name and report why.

    Looks the name (or its semantic aliases) up in an optional
    ``library_dir/manifest.json`` ``sfx`` map, then searches each directory
    exhaustively: ``library_dir/sfx`` across all aliases and allowed
    extensions first, then ``fallback_sfx_dir``. The result carries a
    structured ``state``:

    * ``RESOLVED`` — ``path`` is the winning file and ``source`` names the
      root that supplied it (``manifest``, ``library_dir/sfx`` or
      ``fallback_sfx_dir``);
    * ``NOT_FOUND`` — ``path`` is ``None`` for an unsafe name or a missing cue;
    * ``INVALID_MANIFEST`` — ``library_dir/manifest.json`` exists but is
      malformed or unreadable. The manifest shape is checked by the same
      validator and yields the same reason ``index_audio_library`` reports,
      so resolution fails closed instead of silently treating the manifest as
      absent and falling through to a directory or fallback search.

    Manifest ``sfx`` entries that are well-typed but unusable (no ``file``, a
    path escaping ``library_dir``, a file missing on disk) never disappear:
    each is listed in ``rejected_manifest_entries``, and a requested cue whose
    entry was rejected says so in ``reason``. When both roots are omitted the
    fallback directory defaults to the repo-local, untracked ``assets/sfx``;
    pass explicit roots for hermetic behaviour.
    """
    key = str(event_name or "").strip().lower()
    report: Dict[str, Any] = {
        "schema": SCHEMA,
        "event": str(event_name or ""),
        "state": "NOT_FOUND",
        "path": None,
        "source": None,
        "reason": "",
        "rejected_manifest_entries": [],
    }
    if not _SFX_NAME_RE.fullmatch(key):
        report["reason"] = f"unsafe or empty SFX cue name: {event_name!r}"
        return report
    candidates = SEMANTIC_SFX_ALIASES.get(key, (key,))
    lib = Path(library_dir).resolve() if library_dir else None
    legacy_dir: Optional[Path]
    if fallback_sfx_dir is not None:
        legacy_dir = Path(fallback_sfx_dir).resolve()
    elif lib is None:
        legacy_dir = (_BGM_PLAN_ROOT / "assets" / "sfx").resolve()
    else:
        # An explicit library root never silently falls back to a repo directory.
        legacy_dir = None
    targets: Dict[str, Path] = {}
    rejected_entries: List[Dict[str, Any]] = []
    if lib is not None:
        manifest, failure_state, failure_reason = _load_audio_library_manifest(lib)
        if manifest is None and failure_state == "INVALID_MANIFEST":
            report["state"] = "INVALID_MANIFEST"
            report["reason"] = failure_reason
            return report
        if manifest is not None:
            manifest_problem = _library_manifest_problem(manifest)
            if manifest_problem:
                report["state"] = "INVALID_MANIFEST"
                report["reason"] = manifest_problem
                return report
            targets, rejected_entries = _sfx_manifest_entries(
                lib, manifest.get("sfx") or {})
    report["rejected_manifest_entries"] = rejected_entries
    search_roots: List[Tuple[Path, str]] = []
    if lib is not None:
        search_roots.append(((lib / "sfx").resolve(), "library_dir/sfx"))
    if legacy_dir is not None:
        search_roots.append((legacy_dir, "fallback_sfx_dir"))
    for candidate_name in candidates:
        target = targets.get(candidate_name)
        if target is not None:
            report.update({
                "state": "RESOLVED", "path": str(target),
                "source": "manifest",
                "reason": f"resolved {candidate_name!r} from the manifest sfx map",
            })
            return report
    for base, source in search_roots:
        for candidate_name in candidates:
            if not _SFX_NAME_RE.fullmatch(candidate_name):
                continue
            for ext in (".wav", ".mp3"):
                candidate = (base / f"{candidate_name}{ext}").resolve()
                if _is_within(candidate, base) and candidate.is_file():
                    report.update({
                        "state": "RESOLVED", "path": str(candidate),
                        "source": source,
                        "reason": f"resolved {candidate_name}{ext} from {source}",
                    })
                    return report
    rejected_for_request = [entry for entry in rejected_entries
                            if entry["cue"] in candidates]
    if rejected_for_request:
        report["reason"] = (
            f"no usable local SFX file for {key!r}; manifest entry rejected: "
            + "; ".join(entry["reason"] for entry in rejected_for_request))
    else:
        report["reason"] = f"no local SFX file found for {key!r}"
    return report


def resolve_sfx_asset(
    event_name: str,
    *,
    library_dir: Optional[Path] = None,
    fallback_sfx_dir: Optional[Path] = None,
) -> Optional[Path]:
    """Resolve a semantic or legacy SFX cue name inside explicit local roots.

    Thin wrapper over ``resolve_sfx_asset_report``: returns the resolved
    ``Path`` or ``None``. A malformed ``library_dir/manifest.json`` fails
    closed to ``None`` with the same ``INVALID_MANIFEST`` classification
    ``index_audio_library`` reports; use ``resolve_sfx_asset_report`` to read
    that structured diagnosis. Unsafe names, paths that escape a search root
    and missing cues also return ``None``.
    """
    report = resolve_sfx_asset_report(
        event_name, library_dir=library_dir, fallback_sfx_dir=fallback_sfx_dir)
    return Path(report["path"]) if report["state"] == "RESOLVED" else None


def select_track(index: Mapping[str, Any], *, account_slug: str,
                 content_type: str = "tech_review",
                 mood: Optional[str] = None) -> Dict[str, Any]:
    """Choose one track by mood, account DNA and content type, with reasons."""
    rows = [r for r in index.get("tracks") or [] if r.get("usable")]
    if not rows:
        return {"schema": SCHEMA, "state": "NO_LICENSED_TRACK", "selected": None,
                "reason": "no rights-cleared local track; output stays without BGM",
                "rejected": [{"asset_id": r.get("asset_id"), "reasons": r.get("reasons")}
                             for r in index.get("tracks") or []]}
    preferred: List[str] = []
    if mood:
        preferred.append(mood)
    preferred.extend(ACCOUNT_MOOD_PREFERENCE.get(account_slug, ()))
    preferred.extend(CONTENT_MOOD_PREFERENCE.get(content_type, ()))
    order = {name: i for i, name in enumerate(dict.fromkeys(preferred))}

    scored: List[Dict[str, Any]] = []
    for row in rows:
        moods = row.get("moods") or []
        hits = [(order[m], m) for m in moods if m in order]
        best = min(hits) if hits else (len(order) + 10, None)
        score = -float(best[0])
        if row.get("duration_s"):
            score += 0.5
        scored.append({"row": row, "score": score, "mood_match": best[1],
                       "reason": (f"mood {best[1]} matches {account_slug}/{content_type}"
                                  if best[1] else "no declared mood match; chosen last")})
    scored.sort(key=lambda item: -item["score"])
    winner = scored[0]
    return {
        "schema": SCHEMA, "state": "SELECTED", "selected": winner["row"],
        "selection_reason": winner["reason"],
        "rejected": [{"asset_id": s["row"].get("asset_id"),
                      "reason": s["reason"], "score": s["score"]}
                     for s in scored[1:]],
        "account_slug": account_slug, "content_type": content_type,
    }


def build_mix_plan(voice: AudioMeasurements, track: AudioMeasurements, *,
                   target_duration_s: float,
                   max_db_below_voice: float = DEFAULT_MAX_DB_BELOW_VOICE,
                   fade_in_s: float = 0.8, fade_out_s: float = 1.2,
                   true_peak_ceiling_db: float = DEFAULT_TRUE_PEAK_CEILING_DB,
                   track_asset_id: str = "") -> Dict[str, Any]:
    """Compute a loudness-derived gain and a voice-driven duck plan.

    Returns an ffmpeg filter description. It refuses to guess a gain when
    either side is unmeasured: a fixed percentage masquerading as a mix is
    exactly the failure this replaces.
    """
    if voice.integrated_lufs is None or track.integrated_lufs is None:
        return {
            "schema": SCHEMA, "state": "UNMEASURED_AUDIO",
            "reason": "integrated LUFS is missing for voice or music; "
                      "measure both before mixing (no fixed volume fallback)",
            "bgm_enabled": False,
        }
    voice_lufs = float(voice.integrated_lufs)
    track_lufs = float(track.integrated_lufs)
    target_lufs = voice_lufs - float(max_db_below_voice)
    gain_db = round(target_lufs - track_lufs, 2)

    checks: List[str] = []
    track_peak = track.true_peak_db if track.true_peak_db is not None else track.peak_db
    if track_peak is not None and track_peak + gain_db > true_peak_ceiling_db:
        clamped = round(true_peak_ceiling_db - track_peak, 2)
        checks.append(f"gain clamped {gain_db} -> {clamped} dB to respect "
                      f"{true_peak_ceiling_db} dBTP ceiling")
        gain_db = clamped
    else:
        checks.append("post-gain true peak stays within ceiling")
    if voice.true_peak_db is not None and voice.true_peak_db > -1.0:
        checks.append(f"voice true peak {voice.true_peak_db:.1f} dBTP needs review")

    # Duck depth follows the measured voice/music distance and the voice's own
    # dynamic range. A constant reduction would be a fixed percentage in disguise.
    loudness_gap = max(0.0, voice_lufs - track_lufs)
    voice_range = max(0.0, float(voice.loudness_range_lu or 0.0))
    duck_db = round(max(4.0, min(12.0, 4.0 + loudness_gap * 0.4 + voice_range * 0.2)), 2)
    threshold_db = round(voice_lufs - 6.0, 2)
    track_duration = track.duration_s or 0.0
    loop = track_duration > 0 and track_duration < target_duration_s - fade_out_s
    trim = max(0.0, target_duration_s - fade_in_s - fade_out_s)

    # A short track is looped at the *input* (-stream_loop -1), which works for
    # any sample rate; an in-filter aloop would need an exact sample count.
    filters = [
        f"[1:a]volume={gain_db}dB",
        f"atrim=0:{max(0.0, target_duration_s):.3f}",
        f"afade=t=in:st=0:d={fade_in_s:.3f}",
        f"afade=t=out:st={max(0.0, target_duration_s - fade_out_s):.3f}:d={fade_out_s:.3f}",
    ]
    music_chain = ",".join(filters) + "[music]"
    duck_chain = (
        f"[music][0:a]sidechaincompress=threshold={threshold_db}dB:ratio=4:"
        f"attack=20:release=400:makeup={duck_db}dB[ducked]"
    )
    mix_chain = "[0:a][ducked]amix=inputs=2:duration=first:dropout_transition=0,alimiter=limit=0.95[mixed]"
    return {
        "schema": SCHEMA, "state": "PLANNED", "bgm_enabled": True,
        "track_asset_id": track_asset_id,
        "voice_integrated_lufs": round(voice_lufs, 2),
        "track_integrated_lufs": round(track_lufs, 2),
        "target_track_lufs": round(target_lufs, 2),
        "gain_db": gain_db,
        "gain_basis": "measured voice LUFS minus max_db_below_voice minus measured track LUFS",
        "duck": {"threshold_db": threshold_db, "ratio": 4,
                 "attack_ms": 20, "release_ms": 400, "makeup_db": duck_db,
                 "key": "measured narration track",
                 "basis": "measured voice/music LUFS gap + measured voice loudness range"},
        "fades": {"fade_in_s": fade_in_s, "fade_out_s": fade_out_s},
        "input": {"stream_loop": -1 if loop else 0,
                  "note": "short tracks loop at input; long tracks are trimmed by atrim"},
        "duration": {"target_s": target_duration_s, "track_s": track_duration,
                     "loop": loop, "trim_s": round(trim, 3)},
        "loudness_checks": checks,
        "ffmpeg_filter_complex": ";".join((music_chain, duck_chain, mix_chain)),
        "note": "describes the mix for the existing composer; no audio is rendered here",
    }


def attribution_manifest(selection: Mapping[str, Any]) -> Dict[str, Any]:
    """Produce the credit list a published video needs, without inventing data."""
    chosen = selection.get("selected")
    if not chosen:
        return {"schema": f"{SCHEMA}/attribution", "state": "NO_BGM",
                "items": [], "credits_text": "No background music used."}
    item = {
        "asset_id": chosen.get("asset_id"),
        "title": chosen.get("path"),
        "author": chosen.get("author") or "unknown local author",
        "license_id": chosen.get("license_id") or "unrecorded",
        "source_url": chosen.get("source_url") or "",
        "sha256": chosen.get("sha256"),
    }
    parts = [f"Music: {item['title']} by {item['author']}"]
    if item["license_id"] != "unrecorded":
        parts.append(f"Licence: {item['license_id']}")
    if item["source_url"]:
        parts.append(f"Source: {item['source_url']}")
    return {"schema": f"{SCHEMA}/attribution", "state": "REQUIRED",
            "items": [item], "credits_text": " — ".join(parts),
            "human_review": "PENDING"}


def no_bgm_plan(reason: str) -> Dict[str, Any]:
    """Explicit, honest 'no music' outcome. Never downloads an unlicensed track."""
    return {"schema": SCHEMA, "state": "NO_BGM", "bgm_enabled": False,
            "reason": reason, "download_attempted": False,
            "attribution": attribution_manifest({})}


def normalize_bgm_dropouts(
    dropouts: Sequence[Mapping[str, Any]],
    *,
    max_duration_s: Optional[float] = None,
) -> List[Tuple[float, float]]:
    """Convert dropout cues into clamped, sorted, non-overlapping spans.

    A cue is anchored by ``dropout_ms``, ``at_ms`` or ``at`` (seconds). When
    the anchor is at least one window in, the dropout ends at the anchor;
    otherwise it starts at the anchor. Durations clamp to ``0.35-0.45 s``
    (default ``0.40 s``), spans clamp to ``max_duration_s``, malformed cues and
    spans shorter than ``0.20 s`` are ignored, and overlapping or touching
    spans merge into one. A ``max_duration_s`` that is zero, negative or
    non-finite describes an empty timeline and yields ``[]``. Ignoring
    malformed cues is deliberate for this pure span builder (it returns spans,
    not diagnostics); per-row rejection reporting lives in
    ``index_audio_library``.
    """
    if max_duration_s is None:
        max_duration: Optional[float] = None
    else:
        max_duration = _finite_float(max_duration_s)
        if max_duration is None or max_duration <= 0.0:
            return []
    spans: List[Tuple[float, float]] = []
    for item in dropouts or ():
        if not isinstance(item, Mapping):
            continue
        anchor_s: Optional[float] = None
        if item.get("dropout_ms") is not None:
            raw_ms = _finite_float(item.get("dropout_ms"))
            if raw_ms is None:
                continue
            anchor_s = raw_ms / 1000.0
        elif item.get("at_ms") is not None:
            raw_ms = _finite_float(item.get("at_ms"))
            if raw_ms is None:
                continue
            anchor_s = raw_ms / 1000.0
        elif item.get("at") is not None:
            anchor_s = _finite_float(item.get("at"))
        if anchor_s is None or anchor_s < 0.0:
            continue

        duration_s: Optional[float]
        if item.get("duration_s") is not None:
            duration_s = _finite_float(item.get("duration_s"))
            if duration_s is None:
                continue
        elif item.get("duration_ms") is not None:
            duration_ms = _finite_float(item.get("duration_ms"))
            if duration_ms is None:
                continue
            duration_s = duration_ms / 1000.0
        else:
            duration_s = DEFAULT_DROPOUT_S
        duration_s = max(MIN_DROPOUT_S, min(MAX_DROPOUT_S, duration_s))

        start_s = max(0.0, anchor_s - duration_s) if anchor_s >= duration_s else anchor_s
        end_s = start_s + duration_s
        if max_duration is not None:
            if start_s >= max_duration:
                continue
            end_s = min(end_s, max_duration)
        if end_s - start_s < MIN_DROPOUT_KEEP_S:
            continue
        spans.append((round(start_s, 4), round(end_s, 4)))

    spans.sort()
    merged: List[Tuple[float, float]] = []
    for start_s, end_s in spans:
        if merged and start_s <= merged[-1][1]:
            prev_start, prev_end = merged[-1]
            merged[-1] = (prev_start, max(prev_end, end_s))
        else:
            merged.append((start_s, end_s))
    return merged


def build_bgm_dropout_filter(spans: Sequence[Tuple[float, float]]) -> str:
    """Build an FFmpeg per-frame ``volume`` expression dropping BGM in spans.

    Empty or invalid spans yield ``""`` so callers can leave the BGM chain
    untouched. Negative starts are clamped to zero, inverted or non-positive
    spans are dropped, and valid spans are sorted for a deterministic
    expression.
    """
    clean: List[Tuple[float, float]] = []
    for span in spans or ():
        try:
            raw_start, raw_end = span
        except (TypeError, ValueError):
            continue
        start_s = _finite_float(raw_start)
        end_s = _finite_float(raw_end)
        if start_s is None or end_s is None:
            continue
        start_s = max(0.0, start_s)
        if end_s <= start_s:
            continue
        clean.append((start_s, end_s))
    if not clean:
        return ""
    clean.sort()
    fade_out_s = DROPOUT_FADE_OUT_S
    fade_in_s = DROPOUT_FADE_IN_S
    expr = "1"
    for start_s, end_s in reversed(clean):
        fo_end = round(start_s + fade_out_s, 4)
        fi_start = round(max(fo_end, end_s - fade_in_s), 4)
        fo_expr = f"max(0.005,1-(t-{start_s:.4f})/{fade_out_s:.4f})"
        fi_expr = (
            f"max(0.005,min(1,(t-{fi_start:.4f})/"
            f"{max(0.01, end_s - fi_start):.4f}))"
        )
        inner = (
            f"if(lt(t,{fo_end:.4f}),{fo_expr},"
            f"if(lt(t,{fi_start:.4f}),0.005,{fi_expr}))"
        )
        expr = f"if(between(t,{start_s:.4f},{end_s:.4f}),{inner},{expr})"
    return f"asetnsamples=n=480:p=0,volume='{expr}':eval=frame"


def plan_chapter_transitions(
    segments: Sequence[Tuple[Any, float, bool]],
    *,
    transition_s: float = MAX_CHAPTER_TRANSITION_S,
    min_hard_cut_ratio: float = MIN_HARD_CUT_RATIO,
) -> Dict[str, Any]:
    """Plan hard cuts plus duration-preserving chapter micro-transitions.

    ``segments`` is a sequence of ``(path_or_id, duration_s, chapter_boundary)``
    where ``chapter_boundary`` on segment ``i`` marks the cut before it. Hard
    cuts stay at or above ``min_hard_cut_ratio`` (80% by default) on every
    timeline, transitions are capped at ``MAX_CHAPTER_TRANSITION_S``, and an
    xfade is only planned when both adjacent segments are at least
    ``transition_s`` long.

    Each xfade pads its incoming segment by ``transition_s`` (an ffmpeg
    ``tpad`` stop) and overlaps ``transition_s``, so the expected output
    duration is derived from the simulated chain rather than assumed. Two
    different time axes are reported explicitly: ``segment_boundaries_s`` are
    raw concatenation boundaries (also kept as ``offsets_s`` for existing
    callers), while ``xfade_offsets_s`` are the actual ffmpeg chain offsets
    (chain length before the transition minus ``transition_s``). The chain is
    computed from unrounded values; because each transition pads and overlaps
    by the same ``transition_s``, a correct simulation lands on the raw
    segment sum, so ``duration_delta_s`` checks that chain identity and is
    zero when the simulation holds. It is planner arithmetic, not a
    measurement of any rendered file.

    Explicit choice (Refs #463): the ``min_hard_cut_ratio`` floor (80% by
    default) applies to **every** timeline, including short 3-4 cut timelines.
    The archived #238 compositor's short-chapter exception — allowing one
    micro-transition when ``total_cuts >= 3`` and the floor yields zero — is
    deliberately not ported (``short_chapter_exception: "NOT_APPLIED"``),
    because it would drop a 3-cut or 4-cut timeline to 66.7% / 75% hard cuts,
    below the floor.

    Honesty boundary: ``duration_s`` and ``expected_output_duration_s`` are
    planner arithmetic over the declared segment durations
    (``duration_basis: "planner_simulation_from_declared_segment_durations"``).
    Nothing here renders video, so a measured runtime output duration is not
    produced and is reported as ``measured_output_duration_s: "NOT_RUN"``;
    whether ffmpeg accepts the emitted xfade graph is likewise not exercised
    here.
    """
    raw_transition = _finite_float(transition_s)
    if raw_transition is None:
        raise ValueError("transition_s must be a finite number")
    effective_transition = min(max(0.0, raw_transition), MAX_CHAPTER_TRANSITION_S)
    ratio_guard = _finite_float(min_hard_cut_ratio)
    if ratio_guard is None or not 0.0 <= ratio_guard <= 1.0:
        raise ValueError("min_hard_cut_ratio must be between 0 and 1")

    rows = list(segments or ())
    durations: List[float] = []
    boundaries: List[bool] = []
    for row in rows:
        if not isinstance(row, (tuple, list)) or len(row) < 3:
            raise ValueError("each segment must be (path, duration_s, chapter_boundary)")
        duration = _finite_float(row[1])
        if duration is None or duration < 0.0:
            raise ValueError(f"segment duration must be non-negative: {row[1]!r}")
        durations.append(duration)
        boundaries.append(bool(row[2]))

    total_duration = round(math.fsum(durations), 4)
    plan: Dict[str, Any] = {
        "state": "PLANNED",
        "cuts_total": 0,
        "fade_flags": [],
        "chapter_transitions": 0,
        "hard_cuts": 0,
        "hard_cut_ratio": 1.0,
        "transition_s": effective_transition,
        "pad_s": effective_transition,
        "overlap_s": effective_transition,
        "offsets_s": [],
        "segment_boundaries_s": [],
        "xfade_offsets_s": [],
        "duration_s": total_duration,
        "expected_output_duration_s": total_duration,
        "duration_delta_s": 0.0,
        "duration_preserved": True,
        "duration_basis": "planner_simulation_from_declared_segment_durations",
        "measured_output_duration_s": "NOT_RUN",
        "short_chapter_exception": "NOT_APPLIED",
    }
    if len(durations) <= 1:
        return plan

    total_cuts = len(durations) - 1
    max_xfades = int(total_cuts * (1.0 - ratio_guard) + 1e-9)
    if effective_transition <= 0.0:
        max_xfades = 0

    fade_flags: List[bool] = []
    used_xfades = 0
    for idx in range(total_cuts):
        is_chapter = boundaries[idx + 1]
        segment_long_enough = (
            durations[idx] >= effective_transition
            and durations[idx + 1] >= effective_transition
        )
        fade = bool(is_chapter and segment_long_enough and used_xfades < max_xfades)
        fade_flags.append(fade)
        if fade:
            used_xfades += 1

    # The chain is simulated from unrounded durations so 4-decimal rounding of
    # an intermediate offset cannot make a duration-preserving plan drift.
    segment_boundaries: List[float] = []
    xfade_offsets: List[float] = []
    chain_duration = durations[0]
    raw_boundary = durations[0]
    for idx, fade in enumerate(fade_flags):
        if fade:
            segment_boundaries.append(round(raw_boundary, 4))
            offset = chain_duration - effective_transition
            xfade_offsets.append(round(offset, 4))
            chain_duration = offset + durations[idx + 1] + effective_transition
        else:
            chain_duration += durations[idx + 1]
        raw_boundary += durations[idx + 1]

    hard_cuts = total_cuts - used_xfades
    expected_output = round(chain_duration, 4)
    duration_delta_s = round(expected_output - total_duration, 4)
    plan.update({
        "cuts_total": total_cuts,
        "fade_flags": fade_flags,
        "chapter_transitions": used_xfades,
        "hard_cuts": hard_cuts,
        "hard_cut_ratio": round(hard_cuts / total_cuts, 4) if total_cuts else 1.0,
        "offsets_s": segment_boundaries,
        "segment_boundaries_s": segment_boundaries,
        "xfade_offsets_s": xfade_offsets,
        "expected_output_duration_s": expected_output,
        "duration_delta_s": duration_delta_s,
        "duration_preserved": abs(duration_delta_s) < 1e-9,
    })
    return plan


# ---------------------------------------------------------------------------
# Procedural SFX synthesis (pure stdlib, deterministic, no committed audio)
# ---------------------------------------------------------------------------

def _sfx_normalize_and_edge_fade(
    samples: List[float],
    *,
    fade_in_ms: float = 3.0,
    fade_out_ms: float = 12.0,
    peak: float = SFX_TARGET_PEAK,
) -> List[float]:
    if not samples:
        return samples
    mean = sum(samples) / len(samples)
    centered = [s - mean for s in samples]
    fade_in_n = max(1, int(SFX_SAMPLE_RATE * fade_in_ms / 1000.0))
    fade_out_n = max(1, int(SFX_SAMPLE_RATE * fade_out_ms / 1000.0))
    n = len(centered)
    for i in range(min(fade_in_n, n)):
        centered[i] *= 0.5 * (1.0 - math.cos(math.pi * i / fade_in_n))
    for i in range(min(fade_out_n, n)):
        centered[n - 1 - i] *= 0.5 * (1.0 - math.cos(math.pi * i / fade_out_n))
    max_abs = max((abs(s) for s in centered), default=0.0)
    if max_abs > 1e-9:
        scale = peak / max_abs
        centered = [s * scale for s in centered]
    return centered


def _sfx_biquad_step(
    samples: List[float],
    cutoff_fn: Callable[[int, int], float],
    *,
    mode: str = "lowpass",
    q: float = 0.85,
) -> List[float]:
    out: List[float] = []
    x1 = x2 = y1 = y2 = 0.0
    n = len(samples)
    for idx, x0 in enumerate(samples):
        fc = max(40.0, min(SFX_SAMPLE_RATE * 0.42, cutoff_fn(idx, n)))
        w0 = 2.0 * math.pi * fc / SFX_SAMPLE_RATE
        cos_w0 = math.cos(w0)
        alpha = math.sin(w0) / (2.0 * max(0.2, q))
        if mode == "bandpass":
            b0, b1, b2 = alpha, 0.0, -alpha
        else:
            b0 = (1.0 - cos_w0) * 0.5
            b1 = 1.0 - cos_w0
            b2 = (1.0 - cos_w0) * 0.5
        a0 = 1.0 + alpha
        a1 = -2.0 * cos_w0
        a2 = 1.0 - alpha
        y0 = (b0 * x0 + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2) / a0
        x2, x1 = x1, x0
        y2, y1 = y1, y0
        out.append(y0)
    return out


def _synth_whoosh_soft(
    duration_ms: int = PROCEDURAL_SFX_DURATION_MS["whoosh_soft"]
) -> List[float]:
    """Airy low-pass swept noise for scene beat transitions."""
    rng = random.Random(102401)
    n = int(SFX_SAMPLE_RATE * duration_ms / 1000.0)
    raw = [rng.uniform(-1.0, 1.0) for _ in range(n)]

    def cutoff(i: int, total: int) -> float:
        p = i / max(1, total - 1)
        return 180.0 + 1180.0 * (math.sin(math.pi * p) ** 1.35)

    filtered = _sfx_biquad_step(raw, cutoff, mode="lowpass", q=0.9)
    smoothed = _sfx_biquad_step(filtered, lambda i, total: 1650.0, mode="lowpass", q=0.707)
    env = [smoothed[i] * (math.sin(math.pi * (i / max(1, n - 1))) ** 1.2) for i in range(n)]
    return _sfx_normalize_and_edge_fade(env, fade_in_ms=6.0, fade_out_ms=22.0)


def _synth_camera_whoosh(
    duration_ms: int = PROCEDURAL_SFX_DURATION_MS["camera_whoosh"]
) -> List[float]:
    """Crisp editorial camera pan/zoom whoosh (bandpass + sub body)."""
    rng = random.Random(102411)
    n = int(SFX_SAMPLE_RATE * duration_ms / 1000.0)
    raw = [rng.uniform(-1.0, 1.0) for _ in range(n)]

    def cutoff(i: int, total: int) -> float:
        p = i / max(1, total - 1)
        return 260.0 + 1850.0 * (math.sin(math.pi * p) ** 1.15)

    swept = _sfx_biquad_step(raw, cutoff, mode="bandpass", q=1.15)
    cleaned = _sfx_biquad_step(swept, lambda i, total: 2400.0, mode="lowpass", q=0.707)
    out: List[float] = []
    for i in range(n):
        t = i / SFX_SAMPLE_RATE
        p = i / max(1, n - 1)
        sub = 0.22 * math.sin(2.0 * math.pi * (110.0 - 45.0 * p) * t) * math.sin(math.pi * p)
        out.append(cleaned[i] * (math.sin(math.pi * p) ** 1.1) + sub)
    return _sfx_normalize_and_edge_fade(out, fade_in_ms=5.0, fade_out_ms=20.0)


def _synth_pop_crisp(
    duration_ms: int = PROCEDURAL_SFX_DURATION_MS["pop_crisp"]
) -> List[float]:
    """Crisp woody/bubble upward-settled pop for PiP and evidence spotlights."""
    rng = random.Random(102402)
    n = int(SFX_SAMPLE_RATE * duration_ms / 1000.0)
    samples: List[float] = []
    phase1 = phase2 = 0.0
    for i in range(n):
        t = i / SFX_SAMPLE_RATE
        freq = 290.0 + 350.0 * math.exp(-t / 0.011)
        phase1 += 2.0 * math.pi * freq / SFX_SAMPLE_RATE
        phase2 += 2.0 * math.pi * (freq * 1.92) / SFX_SAMPLE_RATE
        body = math.sin(phase1) * math.exp(-t / 0.019)
        overtone = 0.24 * math.sin(phase2) * math.exp(-t / 0.008)
        knock = 0.12 * rng.uniform(-1.0, 1.0) * math.exp(-t / 0.0022)
        samples.append(body + overtone + knock)
    cleaned = _sfx_biquad_step(samples, lambda i, total: 2400.0, mode="lowpass", q=0.707)
    return _sfx_normalize_and_edge_fade(cleaned, fade_in_ms=1.5, fade_out_ms=14.0)


def _synth_card_pop(
    duration_ms: int = PROCEDURAL_SFX_DURATION_MS["card_pop"]
) -> List[float]:
    """Bright UI card pop with crisp upward pitch settle."""
    rng = random.Random(102412)
    n = int(SFX_SAMPLE_RATE * duration_ms / 1000.0)
    samples: List[float] = []
    phase1 = phase2 = 0.0
    for i in range(n):
        t = i / SFX_SAMPLE_RATE
        freq = 360.0 + 460.0 * math.exp(-t / 0.009)
        phase1 += 2.0 * math.pi * freq / SFX_SAMPLE_RATE
        phase2 += 2.0 * math.pi * (freq * 1.5) / SFX_SAMPLE_RATE
        body = math.sin(phase1) * math.exp(-t / 0.017)
        sparkle = 0.30 * math.sin(phase2) * math.exp(-t / 0.009)
        snap = 0.10 * rng.uniform(-1.0, 1.0) * math.exp(-t / 0.0018)
        samples.append(body + sparkle + snap)
    cleaned = _sfx_biquad_step(samples, lambda i, total: 2800.0, mode="lowpass", q=0.707)
    return _sfx_normalize_and_edge_fade(cleaned, fade_in_ms=1.2, fade_out_ms=12.0)


def _synth_tick_mech(
    duration_ms: int = PROCEDURAL_SFX_DURATION_MS["tick_mech"]
) -> List[float]:
    """Light mechanical shutter / tactile switch tick for numbers and highlights."""
    rng = random.Random(102403)
    n = int(SFX_SAMPLE_RATE * duration_ms / 1000.0)
    noise = [rng.uniform(-1.0, 1.0) * math.exp(-(i / SFX_SAMPLE_RATE) / 0.0025) for i in range(n)]
    click_band = _sfx_biquad_step(noise, lambda i, total: 1750.0, mode="bandpass", q=2.2)
    out: List[float] = []
    for i in range(n):
        t = i / SFX_SAMPLE_RATE
        body = 0.65 * math.sin(2.0 * math.pi * 540.0 * t) * math.exp(-t / 0.009)
        snap = 0.35 * math.sin(2.0 * math.pi * 1120.0 * t) * math.exp(-t / 0.0045)
        out.append(click_band[i] * 0.9 + body + snap)
    cleaned = _sfx_biquad_step(out, lambda i, total: 2900.0, mode="lowpass", q=0.707)
    return _sfx_normalize_and_edge_fade(cleaned, fade_in_ms=1.0, fade_out_ms=12.0)


def _synth_node_tick(
    duration_ms: int = PROCEDURAL_SFX_DURATION_MS["node_tick"]
) -> List[float]:
    """Crisp graph-node / step activation tick."""
    rng = random.Random(102413)
    n = int(SFX_SAMPLE_RATE * duration_ms / 1000.0)
    noise = [rng.uniform(-1.0, 1.0) * math.exp(-(i / SFX_SAMPLE_RATE) / 0.0020) for i in range(n)]
    click = _sfx_biquad_step(noise, lambda i, total: 2100.0, mode="bandpass", q=2.5)
    out: List[float] = []
    for i in range(n):
        t = i / SFX_SAMPLE_RATE
        ping = 0.72 * math.sin(2.0 * math.pi * 680.0 * t) * math.exp(-t / 0.008)
        over = 0.30 * math.sin(2.0 * math.pi * 1360.0 * t) * math.exp(-t / 0.004)
        out.append(click[i] * 0.8 + ping + over)
    cleaned = _sfx_biquad_step(out, lambda i, total: 3200.0, mode="lowpass", q=0.707)
    return _sfx_normalize_and_edge_fade(cleaned, fade_in_ms=1.0, fade_out_ms=10.0)


def _synth_thud_low(
    duration_ms: int = PROCEDURAL_SFX_DURATION_MS["thud_low"]
) -> List[float]:
    """Controlled low-frequency thud for problem / warning beats."""
    n = int(SFX_SAMPLE_RATE * duration_ms / 1000.0)
    samples: List[float] = []
    phase = 0.0
    for i in range(n):
        t = i / SFX_SAMPLE_RATE
        freq = 48.0 + 92.0 * math.exp(-t / 0.022)
        phase += 2.0 * math.pi * freq / SFX_SAMPLE_RATE
        sub = math.sin(phase) * math.exp(-t / 0.048)
        punch = 0.32 * math.sin(2.0 * math.pi * 185.0 * t) * math.exp(-t / 0.011)
        samples.append(math.tanh((sub + punch) * 1.15))
    cleaned = _sfx_biquad_step(samples, lambda i, total: 680.0, mode="lowpass", q=0.707)
    return _sfx_normalize_and_edge_fade(cleaned, fade_in_ms=3.5, fade_out_ms=26.0)


def _synth_alert_buzz(
    duration_ms: int = PROCEDURAL_SFX_DURATION_MS["alert_buzz"]
) -> List[float]:
    """Controlled double-pulse low warning alert (never a harsh buzzer)."""
    n = int(SFX_SAMPLE_RATE * duration_ms / 1000.0)
    samples: List[float] = []
    for i in range(n):
        t = i / SFX_SAMPLE_RATE
        p1 = math.exp(-((t - 0.018) ** 2) / (2 * 0.016 ** 2))
        p2 = 0.85 * math.exp(-((t - 0.095) ** 2) / (2 * 0.022 ** 2))
        env = p1 + p2
        tone = (
            0.70 * math.sin(2.0 * math.pi * 150.0 * t)
            + 0.35 * math.sin(2.0 * math.pi * 225.0 * t)
            + 0.16 * math.sin(2.0 * math.pi * 300.0 * t)
        )
        samples.append(math.tanh(tone * env * 1.25))
    cleaned = _sfx_biquad_step(samples, lambda i, total: 980.0, mode="lowpass", q=0.707)
    return _sfx_normalize_and_edge_fade(cleaned, fade_in_ms=3.0, fade_out_ms=22.0)


def _synth_insight_chime(
    duration_ms: int = PROCEDURAL_SFX_DURATION_MS["insight_chime"]
) -> List[float]:
    """Warm harmonic chime for conclusions and aha insights."""
    n = int(SFX_SAMPLE_RATE * duration_ms / 1000.0)
    samples: List[float] = []
    f1, f2 = 587.33, 880.00
    for i in range(n):
        t = i / SFX_SAMPLE_RATE
        env1 = math.exp(-t / 0.055)
        env2 = math.exp(-max(0.0, t - 0.025) / 0.058) if t >= 0.025 else 0.0
        s1 = 0.65 * math.sin(2.0 * math.pi * f1 * t) * env1
        s2 = 0.55 * math.sin(2.0 * math.pi * f2 * max(0.0, t - 0.025)) * env2
        shimmer = (0.16 * math.sin(2.0 * math.pi * (f2 * 2.0) * max(0.0, t - 0.025))
                   * math.exp(-max(0.0, t - 0.025) / 0.025))
        samples.append(s1 + s2 + shimmer)
    cleaned = _sfx_biquad_step(samples, lambda i, total: 3600.0, mode="lowpass", q=0.707)
    return _sfx_normalize_and_edge_fade(cleaned, fade_in_ms=2.5, fade_out_ms=28.0)


def _synth_counter_rise(
    duration_ms: int = PROCEDURAL_SFX_DURATION_MS["counter_rise"]
) -> List[float]:
    """Ascending tonal micro-glide for numeric rollup metrics."""
    n = int(SFX_SAMPLE_RATE * duration_ms / 1000.0)
    samples: List[float] = []
    phase = 0.0
    for i in range(n):
        p = i / max(1, n - 1)
        freq = 320.0 + 340.0 * (p ** 1.15)
        phase += 2.0 * math.pi * freq / SFX_SAMPLE_RATE
        env = math.sin(math.pi * p) ** 0.85
        samples.append((0.72 * math.sin(phase) + 0.22 * math.sin(phase * 2.0)) * env)
    cleaned = _sfx_biquad_step(samples, lambda i, total: 2600.0, mode="lowpass", q=0.707)
    return _sfx_normalize_and_edge_fade(cleaned, fade_in_ms=4.0, fade_out_ms=24.0)


_PROCEDURAL_SFX_SYNTHS: Dict[str, Callable[[int], List[float]]] = {
    "whoosh_soft": _synth_whoosh_soft,
    "pop_crisp": _synth_pop_crisp,
    "tick_mech": _synth_tick_mech,
    "thud_low": _synth_thud_low,
    "camera_whoosh": _synth_camera_whoosh,
    "card_pop": _synth_card_pop,
    "node_tick": _synth_node_tick,
    "alert_buzz": _synth_alert_buzz,
    "insight_chime": _synth_insight_chime,
    "counter_rise": _synth_counter_rise,
}


def procedural_sfx_samples(name: str, *, duration_ms: Optional[int] = None) -> List[float]:
    """Synthesize one procedural SFX cue as normalized mono float samples."""
    key = str(name or "").strip().lower()
    synth = _PROCEDURAL_SFX_SYNTHS.get(key)
    if synth is None:
        raise ValueError(f"unknown procedural SFX cue: {name!r}")
    milliseconds = PROCEDURAL_SFX_DURATION_MS[key] if duration_ms is None else int(duration_ms)
    if milliseconds <= 0:
        raise ValueError("duration_ms must be positive")
    return synth(milliseconds)


def _write_sfx_wav(path: Path, samples: Sequence[float]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = bytearray()
    for sample in samples:
        clamped = max(-1.0, min(1.0, sample))
        pcm.extend(struct.pack("<h", int(round(clamped * 32767.0))))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SFX_SAMPLE_RATE)
        wf.writeframes(bytes(pcm))


def generate_procedural_sfx(
    out_dir: Path,
    *,
    names: Optional[Sequence[str]] = None,
) -> List[Path]:
    """Write the ten deterministic procedural SFX cues as mono 48 kHz WAVs.

    Pure stdlib (``wave``/``math``/``random``/``struct``): no committed audio,
    no network. Tests generate into a temp directory for hermetic fixtures.
    """
    target_dir = Path(out_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    chosen = [str(n).strip().lower()
              for n in (names if names is not None else PROCEDURAL_SFX_DURATION_MS)]
    written: List[Path] = []
    for key in chosen:
        if key not in _PROCEDURAL_SFX_SYNTHS:
            raise ValueError(f"unknown procedural SFX cue: {key!r}")
        target = target_dir / f"{key}.wav"
        _write_sfx_wav(target, procedural_sfx_samples(key))
        written.append(target)
    return written
