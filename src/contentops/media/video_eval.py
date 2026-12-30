"""Offline rhythm / rhythm-quality evaluator for one video file.

This module measures objective signals and maps them to a structured verdict
(PASS / PARTIAL / FAIL / NOT_RUN). It never edits, transcodes or publishes the
input file, and it never claims aesthetic approval: ``production_ready`` and
``publish_authorized`` are always ``False``.

Measured signals
----------------
* Media facts from ``ffprobe -count_frames``: duration, dimensions, fps, frame
  count, pixel format and colour metadata, plus a full decode with
  ``ffmpeg -xerror``.
* Audio presence and loudness measured by the existing
  :func:`contentops.media.audio.measure_audio` helper (``ebur128`` integrated
  LUFS, true peak, LRA where available).
* Silences from ``silencedetect`` at the rubric's noise floor and minimum
  duration (default -40 dB / 0.30 s): count, longest, total, spans, and a
  "uniform mechanical pauses" flag.
* Motion from 5 fps grayscale sampling: mean absolute difference (MAD) on the
  0..255 scale, active-frame ratio, longest near-static hold and big-cut count.

Thresholds live in ``config/media/video-eval-rubric.json``. Each row carries a
``source`` (``dna`` / ``benchmark`` / ``suggested``) and some are marked
``status: suggested`` (advisory heuristics, never hard failures). Account DNA
values (duration range, ``max_static_hold_s``, fps, canvas) are read from
``config/accounts/<account>.json`` only when ``--account`` is supplied.
"""

from __future__ import annotations

import json
import math
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

SCHEMA = "contentops.video-eval/v1"
RUBRIC_SCHEMA = "contentops.video-eval-rubric/v1"
DEFAULT_RUBRIC_PATH = ROOT / "config" / "media" / "video-eval-rubric.json"
ACCOUNTS_DIR = ROOT / "config" / "accounts"

SOURCE_LABELS = ("dna", "benchmark", "suggested", "founder_adopted")
THRESHOLD_STATUSES = ("active", "suggested")
SEVERITIES = ("hard", "advisory")
RESULTS = ("PASS", "PARTIAL", "FAIL", "NOT_RUN")
VERDICTS = ("PASS", "PARTIAL", "FAIL", "NOT_RUN")

_REQUIRED_ANALYSIS = (
    "sample_fps",
    "sample_width",
    "active_frame_mad",
    "big_cut_mad",
    "silence_noise_db",
    "silence_min_duration_s",
)
_REQUIRED_THRESHOLDS = (
    "duration_range_s",
    "static_hold_limit_s",
    "active_frame_ratio_min",
    "uniform_pause_rule",
    "loudness_advisory",
    "color_metadata",
    "fps_target",
    "canvas_target",
)

_SILENCE_START_RE = re.compile(r"silence_start:\s*(-?\d+(?:\.\d+)?)")
_SILENCE_END_RE = re.compile(
    r"silence_end:\s*(-?\d+(?:\.\d+)?)(?:\s*\|\s*silence_duration:\s*(-?\d+(?:\.\d+)?))?"
)


class VideoEvalError(ValueError):
    """Invalid input, rubric, account or media-tool state."""


def _is_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _run(command: Sequence[str], *, timeout: int = 300, binary: bool = False):
    """Run a media tool through the repository's hidden-window process layer."""
    from process_utils import hidden_run  # noqa: PLC0415

    return hidden_run(command, timeout=timeout, text=not binary)


def tools_available() -> Dict[str, bool]:
    """Return whether ffmpeg and ffprobe are currently on PATH."""
    return {
        "ffmpeg": bool(shutil.which("ffmpeg")),
        "ffprobe": bool(shutil.which("ffprobe")),
    }


# ---------------------------------------------------------------------------
# Rubric loading and validation
# ---------------------------------------------------------------------------


def _validate_source_status(entry: Dict[str, Any], label: str) -> None:
    source = entry.get("source")
    status = entry.get("status")
    if source not in SOURCE_LABELS:
        raise VideoEvalError(
            f"rubric {label}.source must be one of {', '.join(SOURCE_LABELS)}; got {source!r}"
        )
    if status not in THRESHOLD_STATUSES:
        raise VideoEvalError(
            f"rubric {label}.status must be one of {', '.join(THRESHOLD_STATUSES)}; got {status!r}"
        )


def _require_number(entry: Dict[str, Any], key: str, label: str) -> float:
    value = entry.get(key)
    if not _is_number(value):
        raise VideoEvalError(f"rubric {label}.{key} must be a finite number; got {value!r}")
    return float(value)


def validate_rubric(data: Any) -> Dict[str, Any]:
    """Validate the canonical rubric shape and return it unchanged."""
    if not isinstance(data, dict):
        raise VideoEvalError("rubric must be a JSON object")
    if data.get("schema") != RUBRIC_SCHEMA:
        raise VideoEvalError(
            f"rubric schema must be {RUBRIC_SCHEMA!r}; got {data.get('schema')!r}"
        )
    analysis = data.get("analysis")
    thresholds = data.get("thresholds")
    if not isinstance(analysis, dict):
        raise VideoEvalError("rubric.analysis must be an object")
    if not isinstance(thresholds, dict):
        raise VideoEvalError("rubric.thresholds must be an object")

    for key in _REQUIRED_ANALYSIS:
        entry = analysis.get(key)
        if not isinstance(entry, dict):
            raise VideoEvalError(f"rubric.analysis.{key} is missing")
        _validate_source_status(entry, f"analysis.{key}")
        _require_number(entry, "value", f"analysis.{key}")

    if float(analysis["sample_fps"]["value"]) <= 0:
        raise VideoEvalError("rubric analysis.sample_fps.value must be > 0")
    sample_width = float(analysis["sample_width"]["value"])
    if sample_width < 16 or not sample_width.is_integer():
        raise VideoEvalError("rubric analysis.sample_width.value must be an integer >= 16")
    if float(analysis["active_frame_mad"]["value"]) < 0:
        raise VideoEvalError("rubric analysis.active_frame_mad.value must be >= 0")
    if float(analysis["big_cut_mad"]["value"]) < float(analysis["active_frame_mad"]["value"]):
        raise VideoEvalError("rubric analysis.big_cut_mad.value must be >= active_frame_mad.value")
    if float(analysis["silence_noise_db"]["value"]) > 0:
        raise VideoEvalError("rubric analysis.silence_noise_db.value must be <= 0 dB")
    if float(analysis["silence_min_duration_s"]["value"]) <= 0:
        raise VideoEvalError("rubric analysis.silence_min_duration_s.value must be > 0")

    for key in _REQUIRED_THRESHOLDS:
        entry = thresholds.get(key)
        if not isinstance(entry, dict):
            raise VideoEvalError(f"rubric.thresholds.{key} is missing")
        _validate_source_status(entry, f"thresholds.{key}")
        severity = entry.get("severity")
        if severity not in SEVERITIES:
            raise VideoEvalError(
                f"rubric thresholds.{key}.severity must be one of {', '.join(SEVERITIES)}"
            )

    duration = thresholds["duration_range_s"]
    if not isinstance(duration.get("account_key"), str) or not duration["account_key"].strip():
        raise VideoEvalError("rubric thresholds.duration_range_s.account_key must be a non-empty string")
    if duration.get("fallback") is not None:
        raise VideoEvalError("rubric thresholds.duration_range_s.fallback must be null")

    hold = thresholds["static_hold_limit_s"]
    if not isinstance(hold.get("account_key"), str) or not hold["account_key"].strip():
        raise VideoEvalError("rubric thresholds.static_hold_limit_s.account_key must be a non-empty string")
    fallback = hold.get("fallback")
    if fallback is not None:
        if not isinstance(fallback, dict):
            raise VideoEvalError("rubric thresholds.static_hold_limit_s.fallback must be an object or null")
        _validate_source_status(fallback, "thresholds.static_hold_limit_s.fallback")
        if _require_number(fallback, "value", "thresholds.static_hold_limit_s.fallback") <= 0:
            raise VideoEvalError("rubric thresholds.static_hold_limit_s.fallback.value must be > 0")
        if fallback.get("severity") not in SEVERITIES:
            raise VideoEvalError("rubric thresholds.static_hold_limit_s.fallback.severity is invalid")

    ratio_min = _require_number(thresholds["active_frame_ratio_min"], "value", "thresholds.active_frame_ratio_min")
    if not 0 <= ratio_min <= 1:
        raise VideoEvalError("rubric thresholds.active_frame_ratio_min.value must be between 0 and 1")

    uniform = thresholds["uniform_pause_rule"]
    min_count = uniform.get("min_count")
    if isinstance(min_count, bool) or not isinstance(min_count, int) or min_count < 2:
        raise VideoEvalError("rubric thresholds.uniform_pause_rule.min_count must be an integer >= 2")
    spread = _require_number(uniform, "max_duration_spread_s", "thresholds.uniform_pause_rule")
    if spread < 0:
        raise VideoEvalError("rubric thresholds.uniform_pause_rule.max_duration_spread_s must be >= 0")

    loudness = thresholds["loudness_advisory"]
    _require_number(loudness, "integrated_lufs_target", "thresholds.loudness_advisory")
    tolerance = _require_number(loudness, "integrated_lufs_tolerance_lu", "thresholds.loudness_advisory")
    if tolerance < 0:
        raise VideoEvalError("rubric thresholds.loudness_advisory.integrated_lufs_tolerance_lu must be >= 0")
    _require_number(loudness, "true_peak_max_dbtp", "thresholds.loudness_advisory")

    for key in ("fps_target", "canvas_target"):
        account_key = thresholds[key].get("account_key")
        if not isinstance(account_key, str) or not account_key.strip():
            raise VideoEvalError(f"rubric thresholds.{key}.account_key must be a non-empty string")

    return data


def load_rubric(path: Optional[Path] = None) -> Dict[str, Any]:
    """Load and validate the canonical rubric (or an explicit path)."""
    target = Path(path) if path is not None else DEFAULT_RUBRIC_PATH
    if not target.is_file():
        raise VideoEvalError(f"rubric file not found: {target.name}")
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise VideoEvalError(f"rubric could not be read: {exc}") from exc
    return validate_rubric(data)


# ---------------------------------------------------------------------------
# Account DNA lookup
# ---------------------------------------------------------------------------


def resolve_account(account: str, accounts_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Resolve an account alias to its DNA document.

    Accepts the full slug (``x-superplay-1024``) or the short form
    (``1024`` / ``future-intelligence``).
    """
    if not isinstance(account, str) or not account.strip():
        raise VideoEvalError("account name is empty")
    name = account.strip()
    if any(sep in name for sep in ("/", "\\", "..")):
        raise VideoEvalError(f"invalid account name: {account!r}")
    base = Path(accounts_dir) if accounts_dir is not None else ACCOUNTS_DIR
    candidates = [name]
    if not name.startswith("x-superplay-"):
        candidates.append(f"x-superplay-{name}")
    for candidate in candidates:
        path = base / f"{candidate}.json"
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise VideoEvalError(f"account config could not be read: {path.name}: {exc}") from exc
        if not isinstance(data, dict):
            raise VideoEvalError(f"account config is not an object: {path.name}")
        slug = str(data.get("slug") or candidate)
        label = f"config/accounts/{path.name}" if accounts_dir is None else path.name
        return {"slug": slug, "dna": data, "file": label}
    raise VideoEvalError(f"unknown account {account!r}: no matching config/accounts file")


def _nested(mapping: Any, key_path: str) -> Any:
    current = mapping
    for part in key_path.split("."):
        if not isinstance(current, dict):
            return None
        current = current.get(part)
    return current


# ---------------------------------------------------------------------------
# Pure aggregation helpers (unit-testable without ffmpeg)
# ---------------------------------------------------------------------------


def summarize_motion(
    diffs: Iterable[float],
    *,
    sample_fps: float,
    active_threshold_mad: float,
    big_cut_threshold_mad: float,
) -> Dict[str, Any]:
    """Aggregate a sequence of frame-to-frame MAD values.

    ``diffs[i]`` compares sampled frame ``i`` with sampled frame ``i + 1``.
    A comparison is active when ``diffs[i] >= active_threshold_mad`` (MAD on
    the 0..255 grayscale scale). A near-static run of ``k`` consecutive
    inactive comparisons lasts ``k / sample_fps`` seconds and spans from
    sampled frame ``i`` to sampled frame ``i + k``.
    """
    if sample_fps <= 0 or not math.isfinite(float(sample_fps)):
        raise VideoEvalError("sample_fps must be a finite positive number")
    if active_threshold_mad < 0 or big_cut_threshold_mad < 0:
        raise VideoEvalError("MAD thresholds must be >= 0")
    series = [float(value) for value in diffs]
    for value in series:
        if not math.isfinite(value) or value < 0:
            raise VideoEvalError(f"invalid MAD value: {value!r}")

    comparisons = len(series)
    if comparisons == 0:
        return {
            "comparisons": 0,
            "active_comparisons": 0,
            "active_ratio": None,
            "mean_mad": None,
            "max_mad": None,
            "longest_static_hold_s": None,
            "longest_static_hold_span_s": None,
            "big_cut_count": 0,
            "big_cuts": [],
        }

    active = sum(1 for value in series if value >= active_threshold_mad)
    longest_run = 0
    longest_start = None
    current_run = 0
    current_start = 0
    for index, value in enumerate(series):
        if value < active_threshold_mad:
            if current_run == 0:
                current_start = index
            current_run += 1
            if current_run > longest_run:
                longest_run = current_run
                longest_start = current_start
        else:
            current_run = 0

    if longest_run and longest_start is not None:
        longest_s: Optional[float] = round(longest_run / sample_fps, 4)
        span: Optional[List[float]] = [
            round(longest_start / sample_fps, 3),
            round((longest_start + longest_run) / sample_fps, 3),
        ]
    else:
        longest_s = 0.0
        span = None

    big_cuts = [
        {"time_s": round((index + 1) / sample_fps, 3), "mad": round(value, 4)}
        for index, value in enumerate(series)
        if value >= big_cut_threshold_mad
    ]
    return {
        "comparisons": comparisons,
        "active_comparisons": active,
        "active_ratio": round(active / comparisons, 4),
        "mean_mad": round(sum(series) / comparisons, 4),
        "max_mad": round(max(series), 4),
        "longest_static_hold_s": longest_s,
        "longest_static_hold_span_s": span,
        "big_cut_count": len(big_cuts),
        "big_cuts": big_cuts,
    }


def parse_silencedetect(text: str, duration_s: Optional[float] = None) -> List[Dict[str, float]]:
    """Parse ``silencedetect`` stderr into ``{start_s, end_s, duration_s}`` rows."""
    silences: List[Dict[str, float]] = []
    pending_start: Optional[float] = None
    for line in (text or "").splitlines():
        match = _SILENCE_START_RE.search(line)
        if match:
            pending_start = max(0.0, float(match.group(1)))
            continue
        match = _SILENCE_END_RE.search(line)
        if not match:
            continue
        end = float(match.group(1))
        if match.group(2) is not None:
            duration = float(match.group(2))
        elif pending_start is not None:
            duration = end - pending_start
        else:
            duration = 0.0
        start = pending_start if pending_start is not None else max(0.0, end - duration)
        if duration > 0:
            silences.append({
                "start_s": round(start, 4),
                "end_s": round(end, 4),
                "duration_s": round(duration, 4),
            })
        pending_start = None
    if pending_start is not None and duration_s is not None and float(duration_s) > pending_start:
        end = float(duration_s)
        silences.append({
            "start_s": round(pending_start, 4),
            "end_s": round(end, 4),
            "duration_s": round(end - pending_start, 4),
        })
    return silences


def summarize_silences(
    silences: Sequence[Any],
    *,
    uniform_min_count: int = 3,
    uniform_max_spread_s: float = 0.15,
) -> Dict[str, Any]:
    """Aggregate silence rows (dicts or plain durations in seconds)."""
    durations: List[float] = []
    for item in silences:
        if isinstance(item, dict):
            duration = item.get("duration_s")
            if duration is None and item.get("start_s") is not None and item.get("end_s") is not None:
                duration = float(item["end_s"]) - float(item["start_s"])
        else:
            duration = item
        if not _is_number(duration):
            raise VideoEvalError(f"invalid silence duration: {duration!r}")
        durations.append(max(0.0, float(duration)))

    count = len(durations)
    if count == 0:
        return {
            "count": 0,
            "longest_s": 0.0,
            "total_s": 0.0,
            "shortest_s": None,
            "duration_spread_s": None,
            "uniform_mechanical_pauses": False,
        }
    longest = max(durations)
    shortest = min(durations)
    spread = longest - shortest
    uniform = bool(count >= uniform_min_count and spread <= uniform_max_spread_s + 1e-9)
    return {
        "count": count,
        "longest_s": round(longest, 4),
        "total_s": round(sum(durations), 4),
        "shortest_s": round(shortest, 4),
        "duration_spread_s": round(spread, 4),
        "uniform_mechanical_pauses": uniform,
    }


def aggregate_verdict(checks: Sequence[Dict[str, Any]]) -> str:
    """Map check rows to PASS / PARTIAL / FAIL / NOT_RUN."""
    if not checks:
        return "NOT_RUN"
    results = [row.get("result") for row in checks]
    if all(result == "NOT_RUN" for result in results):
        return "NOT_RUN"
    if any(
        row.get("result") == "FAIL" and row.get("severity") == "hard"
        for row in checks
    ):
        return "FAIL"
    if any(result in ("PARTIAL", "FAIL") for result in results):
        return "PARTIAL"
    if any(result == "NOT_RUN" for result in results):
        return "PARTIAL"
    return "PASS"


# ---------------------------------------------------------------------------
# Media measurements
# ---------------------------------------------------------------------------


def _probe(path: Path) -> Dict[str, Any]:
    from contentops.media.transport import ffprobe_json  # noqa: PLC0415

    return ffprobe_json(path, input_args=("-count_frames",))


def _measure_audio(path: Path):
    from contentops.media.audio import measure_audio  # noqa: PLC0415

    return measure_audio(path)


def _parse_rate(value: Optional[str]) -> Optional[float]:
    if not value:
        return None
    numerator, _, denominator = str(value).partition("/")
    try:
        den = float(denominator or 1)
        if den == 0:
            return None
        rate = float(numerator) / den
        return rate if math.isfinite(rate) else None
    except (TypeError, ValueError):
        return None


def _int_or_none(value: Any) -> Optional[int]:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = int(float(value))
    except (TypeError, ValueError, OverflowError):
        return None
    return number


def _round_optional(value: Any, digits: int = 2) -> Optional[float]:
    if not _is_number(value):
        return None
    return round(float(value), digits)


def _normalise_container(format_name: Optional[str]) -> Optional[str]:
    if not format_name:
        return None
    candidates = [token.strip().lower() for token in str(format_name).split(",") if token.strip()]
    for preferred in ("mp4", "matroska", "webm", "mov", "mpegts", "avi", "quicktime"):
        if preferred in candidates:
            return preferred
    return candidates[0] if candidates else None


def measure_facts(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Extract media facts from an ffprobe payload."""
    from contentops.media.video_qc import primary_video_stream  # noqa: PLC0415

    fmt = payload.get("format") or {}
    streams = payload.get("streams") or []
    video = primary_video_stream(payload)
    audio = next((stream for stream in streams if stream.get("codec_type") == "audio"), None)

    duration: Optional[float] = None
    for raw in (fmt.get("duration"), (video or {}).get("duration")):
        try:
            candidate = float(raw)
            if math.isfinite(candidate) and candidate > 0:
                duration = candidate
                break
        except (TypeError, ValueError):
            continue

    facts: Dict[str, Any] = {
        "has_video": video is not None,
        "has_audio": audio is not None,
        "container": _normalise_container(fmt.get("format_name")),
        "duration_s": round(duration, 4) if duration is not None else None,
        "width": None,
        "height": None,
        "fps": None,
        "frame_count": None,
        "pix_fmt": None,
        "color_range": None,
        "color_space": None,
        "color_primaries": None,
        "color_transfer": None,
        "video_codec": None,
        "audio_codec": audio.get("codec_name") if audio else None,
        "audio_sample_rate_hz": _int_or_none(audio.get("sample_rate")) if audio else None,
        "audio_channels": _int_or_none(audio.get("channels")) if audio else None,
    }
    if video is None:
        return facts

    def _text(key: str) -> Optional[str]:
        value = video.get(key)
        return str(value).strip().lower() if value not in (None, "", "unknown") else None

    facts.update({
        "width": _int_or_none(video.get("width")),
        "height": _int_or_none(video.get("height")),
        "fps": _parse_rate(video.get("avg_frame_rate")) or _parse_rate(video.get("r_frame_rate")),
        "frame_count": _int_or_none(video.get("nb_read_frames")) or _int_or_none(video.get("nb_frames")),
        "pix_fmt": _text("pix_fmt"),
        "color_range": _text("color_range"),
        "color_space": _text("color_space"),
        "color_primaries": _text("color_primaries"),
        "color_transfer": _text("color_transfer"),
        "video_codec": video.get("codec_name"),
    })
    if facts["fps"] is not None:
        facts["fps"] = round(float(facts["fps"]), 4)
    return facts


def measure_full_decode(path: Path) -> Dict[str, Any]:
    """Decode all audio/video streams with ``ffmpeg -xerror``."""
    try:
        result = _run(
            [
                "ffmpeg", "-v", "error", "-nostdin", "-xerror",
                "-i", str(path), "-map", "0:v:0", "-map", "0:a?",
                "-f", "null", "-",
            ],
            timeout=600,
        )
    except Exception as exc:  # noqa: BLE001 - a timeout/OS error is a failed decode result
        return {"ok": False, "returncode": None, "detail": f"ffmpeg could not run: {exc}"}
    stderr = (result.stderr or "").strip()
    ok = result.returncode == 0 and not stderr
    return {
        "ok": ok,
        "returncode": result.returncode,
        "detail": stderr[-300:] if stderr else "",
    }


def _scaled_height(width: int, height: int, sample_width: int) -> int:
    if not width or not height:
        return 2
    scaled = int(round(height * sample_width / width))
    scaled -= scaled % 2
    return max(2, scaled)


def measure_motion(
    path: Path,
    *,
    stream_index: int,
    width: int,
    height: int,
    sample_fps: float,
    sample_width: int,
    active_threshold_mad: float,
    big_cut_threshold_mad: float,
) -> Dict[str, Any]:
    """Sample grayscale frames and aggregate frame-to-frame MAD."""
    if not width or not height:
        return {"available": False, "error": "video dimensions unavailable"}
    sample_height = _scaled_height(width, height, sample_width)
    try:
        result = _run(
            [
                "ffmpeg", "-v", "error", "-nostdin", "-i", str(path),
                "-map", f"0:{stream_index}",
                "-vf", f"fps={float(sample_fps):g},scale={int(sample_width)}:{sample_height},format=gray",
                "-f", "rawvideo", "-",
            ],
            timeout=600,
            binary=True,
        )
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "error": f"ffmpeg could not sample frames: {exc}"}
    if result.returncode != 0:
        tail = (result.stderr or b"")
        if isinstance(tail, bytes):
            tail = tail.decode("utf-8", errors="replace")
        return {"available": False, "error": f"frame sampling failed: {str(tail).strip()[-200:]}"}
    frame_size = int(sample_width) * sample_height
    raw = result.stdout or b""
    frames = [
        raw[offset:offset + frame_size]
        for offset in range(0, len(raw) - frame_size + 1, frame_size)
    ]
    if not frames:
        return {"available": False, "error": "no grayscale frames were sampled"}

    diffs: List[float] = []
    previous = frames[0]
    for frame in frames[1:]:
        diffs.append(sum(abs(a - b) for a, b in zip(frame, previous)) / frame_size)
        previous = frame
    summary = summarize_motion(
        diffs,
        sample_fps=float(sample_fps),
        active_threshold_mad=float(active_threshold_mad),
        big_cut_threshold_mad=float(big_cut_threshold_mad),
    )
    return {
        "available": True,
        "sample_fps": float(sample_fps),
        "sample_width": int(sample_width),
        "sample_height": sample_height,
        "sampled_frames": len(frames),
        "active_threshold_mad": float(active_threshold_mad),
        "big_cut_threshold_mad": float(big_cut_threshold_mad),
        **summary,
    }


def measure_loudness(path: Path) -> Dict[str, Any]:
    """Measure integrated LUFS, true peak and LRA via the shared audio helper."""
    try:
        measured = _measure_audio(path)
    except Exception as exc:  # noqa: BLE001
        return {
            "available": False,
            "integrated_lufs": None,
            "true_peak_dbtp": None,
            "loudness_range_lu": None,
            "error": str(exc)[:200],
        }
    return {
        "available": True,
        "integrated_lufs": _round_optional(measured.integrated_lufs, 2),
        "true_peak_dbtp": _round_optional(measured.true_peak_db, 2),
        "loudness_range_lu": _round_optional(measured.loudness_range_lu, 2),
        "sample_peak_db": _round_optional(measured.peak_db, 2),
        "mean_volume_db": _round_optional(measured.mean_db, 2),
    }


def measure_silences(
    path: Path,
    duration_s: Optional[float],
    *,
    noise_db: float,
    min_duration_s: float,
) -> Dict[str, Any]:
    """Run ``silencedetect`` and aggregate the detected spans."""
    command = [
        "ffmpeg", "-hide_banner", "-nostdin", "-i", str(path), "-vn",
        "-af", f"silencedetect=noise={float(noise_db):g}dB:d={float(min_duration_s):g}",
        "-f", "null", "-",
    ]
    try:
        result = _run(command, timeout=300)
    except Exception as exc:  # noqa: BLE001
        return {
            "available": False,
            "noise_db": float(noise_db),
            "min_duration_s": float(min_duration_s),
            "error": f"silencedetect could not run: {exc}",
            "silences": [],
        }
    if result.returncode != 0:
        return {
            "available": False,
            "noise_db": float(noise_db),
            "min_duration_s": float(min_duration_s),
            "error": f"silencedetect failed: {(result.stderr or '').strip()[-200:]}",
            "silences": [],
        }
    silences = parse_silencedetect(result.stderr or "", duration_s)
    summary = summarize_silences(silences)
    return {
        "available": True,
        "noise_db": float(noise_db),
        "min_duration_s": float(min_duration_s),
        **summary,
        "silences": silences,
    }


# ---------------------------------------------------------------------------
# Check construction and verdict
# ---------------------------------------------------------------------------


def _check(
    check_id: str,
    result: str,
    *,
    severity: str,
    source: str,
    threshold_status: str,
    measured: Any = None,
    threshold: Any = None,
    detail: str = "",
    reference: Optional[str] = None,
    note: Optional[str] = None,
) -> Dict[str, Any]:
    row: Dict[str, Any] = {
        "id": check_id,
        "result": result,
        "severity": severity,
        "source": source,
        "threshold_status": threshold_status,
        "measured": measured,
        "threshold": threshold,
        "detail": detail,
    }
    if reference:
        row["reference"] = reference
    if note:
        row["note"] = note
    return row


def _advisory_or_hard(severity: str, passed: bool) -> str:
    if passed:
        return "PASS"
    return "FAIL" if severity == "hard" else "PARTIAL"


def _account_values(account: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not account:
        return {"slug": None, "dna": {}}
    if isinstance(account, dict) and "dna" in account:
        return {"slug": account.get("slug"), "dna": account.get("dna") or {}}
    return {"slug": account.get("slug") if isinstance(account, dict) else None, "dna": account}


def build_checks(
    metrics: Dict[str, Any],
    rubric: Dict[str, Any],
    *,
    account: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Build check rows from measured metrics, rubric and optional account DNA."""
    media = metrics.get("media") or {}
    audio = metrics.get("audio") or {}
    silence = metrics.get("silence") or {}
    motion = metrics.get("motion") or {}
    thresholds = rubric["thresholds"]
    analysis = rubric["analysis"]
    profile = _account_values(account)
    dna = profile["dna"]
    slug = profile["slug"]

    checks: List[Dict[str, Any]] = []

    # 1. Full decode ---------------------------------------------------------
    full = media.get("full_decode") or {}
    decode_ok = bool(full.get("ok"))
    checks.append(_check(
        "full_decode",
        "PASS" if decode_ok else "FAIL",
        severity="hard",
        source="dna",
        threshold_status="active",
        measured={
            "ok": decode_ok,
            "returncode": full.get("returncode"),
            "detail": full.get("detail") or "",
        },
        threshold="ffmpeg -xerror exits 0 with empty error output",
        detail=(
            "full decode succeeded with ffmpeg -xerror"
            if decode_ok
            else f"full decode failed (returncode={full.get('returncode')})"
            + (f": {full.get('detail')}" if full.get("detail") else "")
        ),
        reference="src/contentops/media/video_qc.py (end-to-end decode gate)",
    ))

    # 2. Audio present -------------------------------------------------------
    has_audio = bool(media.get("has_audio"))
    checks.append(_check(
        "audio_present",
        "PASS" if has_audio else "FAIL",
        severity="hard",
        source="dna",
        threshold_status="active",
        measured={"has_audio": has_audio, "audio_codec": media.get("audio_codec")},
        threshold="at least one audio stream",
        detail=(
            f"audio stream present ({media.get('audio_codec')})"
            if has_audio
            else "no audio stream found"
        ),
        reference="config/accounts/<account>.json render.qc_checks; scripts/qc_video.py",
    ))

    # 3. Duration range (account DNA; NOT_RUN without an account) -----------
    duration_cfg = thresholds["duration_range_s"]
    duration_s = media.get("duration_s")
    window = _nested(dna, "narrative.target_duration_s")
    low = high = None
    if isinstance(window, (list, tuple)) and len(window) >= 2:
        if _is_number(window[0]) and _is_number(window[-1]):
            low, high = float(window[0]), float(window[-1])
    if low is None or high is None or low > high:
        checks.append(_check(
            "duration_range",
            "NOT_RUN",
            severity=duration_cfg["severity"],
            source=duration_cfg["source"],
            threshold_status=duration_cfg["status"],
            measured={"duration_s": duration_s},
            threshold=None,
            detail=(
                "no --account profile supplied; DNA duration range unavailable"
                if not slug
                else f"account {slug} declares no numeric narrative.target_duration_s"
            ),
            reference=duration_cfg.get("reference"),
            note=duration_cfg.get("note"),
        ))
    else:
        duration_ok = duration_s is not None and low <= float(duration_s) <= high
        checks.append(_check(
            "duration_range",
            "PASS" if duration_ok else "FAIL",
            severity=duration_cfg["severity"],
            source=duration_cfg["source"],
            threshold_status=duration_cfg["status"],
            measured={"duration_s": duration_s},
            threshold={"min_s": low, "max_s": high},
            detail=(
                f"duration {duration_s}s is within DNA range [{low:g}, {high:g}] s"
                if duration_ok
                else f"duration {duration_s}s is outside DNA range [{low:g}, {high:g}] s"
            ),
            reference=f"config/accounts/{slug}.json#narrative.target_duration_s",
        ))

    # 4. Longest near-static hold -------------------------------------------
    hold_value = motion.get("longest_static_hold_s")
    hold_cfg = thresholds["static_hold_limit_s"]
    account_hold = _nested(dna, "retention.max_static_hold_s")
    if not _is_number(account_hold):
        account_hold = None
    if hold_value is None:
        checks.append(_check(
            "static_hold_limit",
            "NOT_RUN",
            severity=hold_cfg["severity"],
            source=hold_cfg["source"],
            threshold_status=hold_cfg["status"],
            measured={"longest_static_hold_s": None},
            threshold=None,
            detail=motion.get("error") or "motion sampling produced no frame comparisons",
            reference=hold_cfg.get("reference"),
            note=hold_cfg.get("note"),
        ))
    else:
        if account_hold is not None:
            limit = float(account_hold)
            source, status, severity = "dna", "active", hold_cfg["severity"]
            reference = f"config/accounts/{slug}.json#retention.max_static_hold_s"
            basis = "account DNA"
        else:
            fallback = hold_cfg.get("fallback")
            if isinstance(fallback, dict) and _is_number(fallback.get("value")):
                limit = float(fallback["value"])
                source = fallback.get("source", "suggested")
                status = fallback.get("status", "suggested")
                severity = fallback.get("severity", "advisory")
                reference = fallback.get("reference")
                basis = "suggested fallback (no --account)"
            else:
                limit = None
                source, status, severity = "suggested", "suggested", "advisory"
                reference = hold_cfg.get("reference")
                basis = "unavailable"
        if limit is None:
            checks.append(_check(
                "static_hold_limit",
                "NOT_RUN",
                severity=severity,
                source=source,
                threshold_status=status,
                measured={"longest_static_hold_s": hold_value},
                threshold=None,
                detail="no static hold threshold available",
                reference=reference,
            ))
        else:
            passed = float(hold_value) <= limit
            checks.append(_check(
                "static_hold_limit",
                _advisory_or_hard(severity, passed),
                severity=severity,
                source=source,
                threshold_status=status,
                measured={
                    "longest_static_hold_s": hold_value,
                    "span_s": motion.get("longest_static_hold_span_s"),
                },
                threshold={"max_s": limit, "basis": basis},
                detail=(
                    f"longest near-static hold {hold_value:.2f}s "
                    + ("within" if passed else "exceeds")
                    + f" {limit:g}s ({basis})"
                ),
                reference=reference,
            ))

    # 5. Active frame ratio --------------------------------------------------
    ratio_cfg = thresholds["active_frame_ratio_min"]
    ratio = motion.get("active_ratio")
    if ratio is None:
        checks.append(_check(
            "active_frame_ratio",
            "NOT_RUN",
            severity=ratio_cfg["severity"],
            source=ratio_cfg["source"],
            threshold_status=ratio_cfg["status"],
            measured={"active_ratio": None},
            threshold={"min_ratio": float(ratio_cfg["value"])},
            detail=motion.get("error") or "motion sampling produced no frame comparisons",
            reference=ratio_cfg.get("reference"),
            note=ratio_cfg.get("note"),
        ))
    else:
        min_ratio = float(ratio_cfg["value"])
        passed = float(ratio) >= min_ratio
        severity = ratio_cfg["severity"]
        checks.append(_check(
            "active_frame_ratio",
            _advisory_or_hard(severity, passed),
            severity=severity,
            source=ratio_cfg["source"],
            threshold_status=ratio_cfg["status"],
            measured={
                "active_ratio": ratio,
                "active_comparisons": motion.get("active_comparisons"),
                "comparisons": motion.get("comparisons"),
                "mean_mad": motion.get("mean_mad"),
                "max_mad": motion.get("max_mad"),
                "active_threshold_mad": motion.get("active_threshold_mad"),
            },
            threshold={
                "min_ratio": min_ratio,
                "active_frame_mad": float(analysis["active_frame_mad"]["value"]),
                "active_frame_mad_status": analysis["active_frame_mad"]["status"],
            },
            detail=(
                f"{float(ratio):.1%} of {motion.get('comparisons')} 5 fps comparisons are active "
                f"(MAD >= {float(analysis['active_frame_mad']['value']):g}); "
                f"advisory suggested floor {min_ratio:.0%}"
            ),
            reference=ratio_cfg.get("reference"),
            note=ratio_cfg.get("note"),
        ))

    # 6. Uniform mechanical pauses ------------------------------------------
    uniform_cfg = thresholds["uniform_pause_rule"]
    if not has_audio or not silence.get("available", False):
        checks.append(_check(
            "uniform_mechanical_pauses",
            "NOT_RUN",
            severity=uniform_cfg["severity"],
            source=uniform_cfg["source"],
            threshold_status=uniform_cfg["status"],
            measured={"available": False},
            threshold={
                "min_count": uniform_cfg["min_count"],
                "max_duration_spread_s": float(uniform_cfg["max_duration_spread_s"]),
            },
            detail=(
                "no audio stream, so silences were not evaluated"
                if not has_audio
                else silence.get("error") or "silencedetect measurement unavailable"
            ),
            reference=uniform_cfg.get("reference"),
            note=uniform_cfg.get("note"),
        ))
    else:
        uniform = bool(silence.get("uniform_mechanical_pauses"))
        passed = not uniform
        severity = uniform_cfg["severity"]
        count = silence.get("count", 0)
        spread = silence.get("duration_spread_s")
        if uniform:
            detail = (
                f"{count} pauses with {float(spread):.3f}s duration spread "
                f"(<= {float(uniform_cfg['max_duration_spread_s']):g}s) flagged as uniform mechanical pauses"
            )
        elif count == 0:
            detail = "no silences detected at configured threshold"
        elif count < int(uniform_cfg["min_count"]):
            detail = f"{count} pause(s); fewer than {uniform_cfg['min_count']} so uniform pause flag is off"
        else:
            detail = (
                f"{count} pauses with {float(spread):.3f}s duration spread "
                f"(> {float(uniform_cfg['max_duration_spread_s']):g}s); not uniform"
            )
        checks.append(_check(
            "uniform_mechanical_pauses",
            _advisory_or_hard(severity, passed),
            severity=severity,
            source=uniform_cfg["source"],
            threshold_status=uniform_cfg["status"],
            measured={
                "count": count,
                "shortest_s": silence.get("shortest_s"),
                "longest_s": silence.get("longest_s"),
                "duration_spread_s": spread,
                "uniform_mechanical_pauses": uniform,
            },
            threshold={
                "min_count": uniform_cfg["min_count"],
                "max_duration_spread_s": float(uniform_cfg["max_duration_spread_s"]),
            },
            detail=detail,
            reference=uniform_cfg.get("reference"),
            note=uniform_cfg.get("note"),
        ))

    # 7. Loudness measured / available --------------------------------------
    if not has_audio:
        checks.append(_check(
            "audio_loudness",
            "NOT_RUN",
            severity="advisory",
            source="dna",
            threshold_status="active",
            measured={"available": False},
            threshold="ebur128 integrated LUFS (true peak where available)",
            detail="no audio stream, so loudness was not measured",
            reference="src/contentops/media/audio.py#measure_audio",
        ))
    else:
        integrated = audio.get("integrated_lufs")
        measured_ok = integrated is not None
        checks.append(_check(
            "audio_loudness",
            "PASS" if measured_ok else "PARTIAL",
            severity="advisory",
            source="dna",
            threshold_status="active",
            measured={
                "available": bool(audio.get("available")),
                "integrated_lufs": integrated,
                "true_peak_dbtp": audio.get("true_peak_dbtp"),
                "loudness_range_lu": audio.get("loudness_range_lu"),
            },
            threshold="ebur128 integrated LUFS (true peak where available)",
            detail=(
                f"{integrated} LUFS, true peak {audio.get('true_peak_dbtp')} dBTP, "
                f"LRA {audio.get('loudness_range_lu')} LU"
                if measured_ok
                else audio.get("error") or "ebur128 did not report integrated loudness"
            ),
            reference="src/contentops/media/audio.py#measure_audio",
        ))

    # 8. Loudness advisory reference ----------------------------------------
    loud_cfg = thresholds["loudness_advisory"]
    integrated = audio.get("integrated_lufs")
    if not has_audio or integrated is None:
        checks.append(_check(
            "loudness_advisory",
            "NOT_RUN",
            severity=loud_cfg["severity"],
            source=loud_cfg["source"],
            threshold_status=loud_cfg["status"],
            measured={"integrated_lufs": integrated},
            threshold={
                "integrated_lufs_target": float(loud_cfg["integrated_lufs_target"]),
                "tolerance_lu": float(loud_cfg["integrated_lufs_tolerance_lu"]),
                "true_peak_max_dbtp": float(loud_cfg["true_peak_max_dbtp"]),
            },
            detail=(
                "no audio stream"
                if not has_audio
                else "integrated loudness unavailable"
            ),
            reference=loud_cfg.get("reference"),
            note=loud_cfg.get("note"),
        ))
    else:
        target = float(loud_cfg["integrated_lufs_target"])
        tolerance = float(loud_cfg["integrated_lufs_tolerance_lu"])
        peak_max = float(loud_cfg["true_peak_max_dbtp"])
        in_range = abs(float(integrated) - target) <= tolerance + 1e-9
        true_peak = audio.get("true_peak_dbtp")
        peak_ok = True if true_peak is None else float(true_peak) <= peak_max + 1e-9
        passed = in_range and peak_ok
        reasons = []
        if not in_range:
            reasons.append(f"{integrated} LUFS outside {target:g}+/-{tolerance:g} LUFS")
        if not peak_ok:
            reasons.append(f"true peak {true_peak} dBTP above {peak_max:g} dBTP")
        checks.append(_check(
            "loudness_advisory",
            "PASS" if passed else "PARTIAL",
            severity=loud_cfg["severity"],
            source=loud_cfg["source"],
            threshold_status=loud_cfg["status"],
            measured={
                "integrated_lufs": integrated,
                "true_peak_dbtp": true_peak,
                "loudness_range_lu": audio.get("loudness_range_lu"),
            },
            threshold={
                "integrated_lufs_target": target,
                "tolerance_lu": tolerance,
                "true_peak_max_dbtp": peak_max,
            },
            detail=(
                f"within advisory {target:g}+/-{tolerance:g} LUFS and <= {peak_max:g} dBTP"
                if passed
                else "; ".join(reasons)
            ),
            reference=loud_cfg.get("reference"),
            note=loud_cfg.get("note"),
        ))

    # 9. Colour metadata (mirrors qc_video.color_metadata_check) ------------
    color_cfg = thresholds["color_metadata"]
    pix_fmt = media.get("pix_fmt")
    color_range = media.get("color_range")
    color_space = media.get("color_space")
    primaries = media.get("color_primaries")
    transfer = media.get("color_transfer")
    triad_complete = (
        pix_fmt == "yuv420p"
        and color_range == "tv"
        and color_space == "bt709"
        and primaries == "bt709"
        and transfer == "bt709"
    )
    full_range_or_yuvj = pix_fmt == "yuvj420p" or color_range == "pc"
    if full_range_or_yuvj:
        color_result = "PARTIAL" if color_cfg["severity"] != "hard" else "FAIL"
        color_code = "FULL_RANGE_OR_YUVJ"
        color_detail = "full-range colour metadata (yuvj420p or color_range=pc) detected"
    elif triad_complete:
        color_result = "PASS"
        color_code = "BT709_LIMITED_COMPLETE"
        color_detail = "complete BT.709 limited-range triad"
    else:
        color_result = "PASS"
        color_code = "BT709_METADATA_INCOMPLETE"
        color_detail = "BT.709 VUI triad incomplete; recorded for visibility"
    checks.append(_check(
        "color_metadata",
        color_result,
        severity=color_cfg["severity"],
        source=color_cfg["source"],
        threshold_status=color_cfg["status"],
        measured={
            "pix_fmt": pix_fmt,
            "color_range": color_range,
            "color_space": color_space,
            "color_primaries": primaries,
            "color_transfer": transfer,
            "code": color_code,
            "bt709_triad_complete": triad_complete,
        },
        threshold="yuv420p / tv / bt709 triad (qc_video.color_metadata_check)",
        detail=color_detail,
        reference=color_cfg.get("reference"),
        note=color_cfg.get("note"),
    ))

    # 10. FPS target (account DNA, advisory) --------------------------------
    fps_cfg = thresholds["fps_target"]
    if not slug:
        checks.append(_check(
            "fps_target",
            "NOT_RUN",
            severity=fps_cfg["severity"],
            source=fps_cfg["source"],
            threshold_status=fps_cfg["status"],
            measured={"fps": media.get("fps")},
            threshold=None,
            detail="no --account profile supplied; account fps target unavailable",
            reference=fps_cfg.get("reference"),
        ))
    else:
        target_fps = _nested(dna, "render.fps")
        if not _is_number(target_fps):
            checks.append(_check(
                "fps_target",
                "NOT_RUN",
                severity=fps_cfg["severity"],
                source=fps_cfg["source"],
                threshold_status=fps_cfg["status"],
                measured={"fps": media.get("fps")},
                threshold=None,
                detail=f"account {slug} declares no numeric render.fps",
                reference=fps_cfg.get("reference"),
            ))
        else:
            observed_fps = media.get("fps")
            passed = observed_fps is not None and abs(float(observed_fps) - float(target_fps)) <= 0.01
            checks.append(_check(
                "fps_target",
                _advisory_or_hard(fps_cfg["severity"], passed),
                severity=fps_cfg["severity"],
                source=fps_cfg["source"],
                threshold_status=fps_cfg["status"],
                measured={"fps": observed_fps},
                threshold={"fps": float(target_fps)},
                detail=(
                    f"fps {observed_fps:g} matches account target {float(target_fps):g}"
                    if passed and observed_fps is not None
                    else f"fps {observed_fps} differs from account target {float(target_fps):g}"
                ),
                reference=f"config/accounts/{slug}.json#render.fps",
            ))

    # 11. Canvas target (account DNA, advisory) -----------------------------
    canvas_cfg = thresholds["canvas_target"]
    if not slug:
        checks.append(_check(
            "canvas_target",
            "NOT_RUN",
            severity=canvas_cfg["severity"],
            source=canvas_cfg["source"],
            threshold_status=canvas_cfg["status"],
            measured={"width": media.get("width"), "height": media.get("height")},
            threshold=None,
            detail="no --account profile supplied; account canvas target unavailable",
            reference=canvas_cfg.get("reference"),
        ))
    else:
        canvas = _nested(dna, "render.canvas")
        target_w = canvas.get("width") if isinstance(canvas, dict) else None
        target_h = canvas.get("height") if isinstance(canvas, dict) else None
        if not (_is_number(target_w) and _is_number(target_h)):
            checks.append(_check(
                "canvas_target",
                "NOT_RUN",
                severity=canvas_cfg["severity"],
                source=canvas_cfg["source"],
                threshold_status=canvas_cfg["status"],
                measured={"width": media.get("width"), "height": media.get("height")},
                threshold=None,
                detail=f"account {slug} declares no numeric render.canvas",
                reference=canvas_cfg.get("reference"),
            ))
        else:
            passed = (
                media.get("width") == int(target_w)
                and media.get("height") == int(target_h)
            )
            checks.append(_check(
                "canvas_target",
                _advisory_or_hard(canvas_cfg["severity"], passed),
                severity=canvas_cfg["severity"],
                source=canvas_cfg["source"],
                threshold_status=canvas_cfg["status"],
                measured={"width": media.get("width"), "height": media.get("height")},
                threshold={"width": int(target_w), "height": int(target_h)},
                detail=(
                    f"canvas {media.get('width')}x{media.get('height')} matches account target"
                    if passed
                    else f"canvas {media.get('width')}x{media.get('height')} differs from account target {int(target_w)}x{int(target_h)}"
                ),
                reference=f"config/accounts/{slug}.json#render.canvas",
            ))

    return checks


def exit_code_for(result: Dict[str, Any]) -> int:
    """CLI exit code: 0 pass/partial, 1 hard failure, 2 missing tools."""
    verdict = result.get("verdict")
    if verdict == "FAIL":
        return 1
    if verdict == "NOT_RUN" and result.get("reason") == "MISSING_MEDIA_TOOLS":
        return 2
    return 0


# ---------------------------------------------------------------------------
# End-to-end evaluation
# ---------------------------------------------------------------------------


def _result_summary(checks: Sequence[Dict[str, Any]], verdict: str) -> Dict[str, Any]:
    counts = {name: 0 for name in RESULTS}
    for row in checks:
        counts[row.get("result", "NOT_RUN")] = counts.get(row.get("result", "NOT_RUN"), 0) + 1
    return {
        "verdict": verdict,
        "checks_total": len(checks),
        "pass": counts.get("PASS", 0),
        "partial": counts.get("PARTIAL", 0),
        "fail": counts.get("FAIL", 0),
        "not_run": counts.get("NOT_RUN", 0),
    }


def evaluate_video(
    path: Any,
    *,
    account: Optional[str] = None,
    rubric: Optional[Dict[str, Any]] = None,
    rubric_path: Optional[Path] = None,
    accounts_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Measure one local video and return the structured evaluation payload."""
    target = Path(path)
    if not target.is_file():
        raise VideoEvalError(f"video file not found: {target.name}")
    data = validate_rubric(rubric) if rubric is not None else load_rubric(rubric_path)
    account_meta = resolve_account(account, accounts_dir) if account else None
    rubric_label = (
        "config/media/video-eval-rubric.json"
        if rubric_path is None and rubric is None
        else Path(rubric_path).name if rubric_path is not None else "inline-rubric"
    )
    base: Dict[str, Any] = {
        "schema": SCHEMA,
        "rubric": {
            "schema": data["schema"],
            "version": data.get("version"),
            "source": rubric_label,
        },
        "account": account_meta["slug"] if account_meta else None,
        "account_file": account_meta["file"] if account_meta else None,
        "input": {
            "name": target.name,
            "bytes": target.stat().st_size,
            "sha256": None,
        },
        "production_ready": False,
        "publish_authorized": False,
        "note": "Objective measurements only; production_ready and publish_authorized remain false and human review is still required.",
    }

    tools = tools_available()
    if not (tools["ffmpeg"] and tools["ffprobe"]):
        missing = [name for name, present in tools.items() if not present]
        check = _check(
            "media_tools",
            "NOT_RUN",
            severity="hard",
            source="dna",
            threshold_status="active",
            measured=tools,
            threshold="ffmpeg and ffprobe available on PATH",
            detail=f"missing required media tools: {', '.join(missing)}",
            reference="scripts/process_utils.py",
        )
        checks = [check]
        return {
            **base,
            "verdict": "NOT_RUN",
            "reason": "MISSING_MEDIA_TOOLS",
            "tools": tools,
            "metrics": None,
            "checks": checks,
            "summary": _result_summary(checks, "NOT_RUN"),
        }

    try:
        from contentops.media.fingerprint import sha256_file  # noqa: PLC0415

        base["input"]["sha256"] = sha256_file(target)
    except Exception:  # noqa: BLE001 - hashing is informative; never mask measurement
        base["input"]["sha256"] = None

    try:
        payload = _probe(target)
    except Exception as exc:  # noqa: BLE001 - unreadable media is a failed evaluation, not a traceback
        check = _check(
            "media_probe",
            "FAIL",
            severity="hard",
            source="dna",
            threshold_status="active",
            measured={"error": str(exc)[:300]},
            threshold="ffprobe parses file, streams and frame count",
            detail=f"ffprobe could not read the file: {str(exc)[:200]}",
            reference="src/contentops/media/transport.py#ffprobe_json",
        )
        checks = [check]
        return {
            **base,
            "verdict": "FAIL",
            "reason": "MEDIA_PROBE_FAILED",
            "tools": tools,
            "metrics": None,
            "checks": checks,
            "summary": _result_summary(checks, "FAIL"),
        }

    facts = measure_facts(payload)
    if not facts.get("has_video"):
        facts["full_decode"] = {"ok": False, "returncode": None, "detail": "no display video stream"}
        metrics = {
            "media": facts,
            "audio": {
                "available": False,
                "present": bool(facts.get("has_audio")),
                "integrated_lufs": None,
                "true_peak_dbtp": None,
                "loudness_range_lu": None,
            },
            "silence": {
                "available": False,
                "noise_db": float(data["analysis"]["silence_noise_db"]["value"]),
                "min_duration_s": float(data["analysis"]["silence_min_duration_s"]["value"]),
                "count": 0,
                "longest_s": None,
                "total_s": 0.0,
                "shortest_s": None,
                "duration_spread_s": None,
                "uniform_mechanical_pauses": False,
                "silences": [],
            },
            "motion": {"available": False, "error": "no display video stream"},
        }
        check = _check(
            "video_stream",
            "FAIL",
            severity="hard",
            source="dna",
            threshold_status="active",
            measured={"has_video": False},
            threshold="at least one display video stream",
            detail="file contains no display video stream",
            reference="src/contentops/media/video_qc.py#primary_video_stream",
        )
        return {
            **base,
            "verdict": "FAIL",
            "reason": "NO_VIDEO_STREAM",
            "tools": tools,
            "metrics": metrics,
            "checks": [check],
            "summary": _result_summary([check], "FAIL"),
        }

    # Full decode with -xerror.
    facts["full_decode"] = measure_full_decode(target)

    # Audio loudness and silences.
    analysis = data["analysis"]
    has_audio = bool(facts.get("has_audio"))
    if has_audio:
        audio = {"present": True, **measure_loudness(target)}
        silence = {
            "present": True,
            **measure_silences(
                target,
                facts.get("duration_s"),
                noise_db=float(analysis["silence_noise_db"]["value"]),
                min_duration_s=float(analysis["silence_min_duration_s"]["value"]),
            ),
        }
    else:
        audio = {
            "present": False,
            "available": False,
            "integrated_lufs": None,
            "true_peak_dbtp": None,
            "loudness_range_lu": None,
        }
        silence = {
            "present": False,
            "available": False,
            "noise_db": float(analysis["silence_noise_db"]["value"]),
            "min_duration_s": float(analysis["silence_min_duration_s"]["value"]),
            "count": 0,
            "longest_s": None,
            "total_s": 0.0,
            "shortest_s": None,
            "duration_spread_s": None,
            "uniform_mechanical_pauses": False,
            "silences": [],
        }

    # Frame motion sampling.
    stream_index = None
    for stream in payload.get("streams") or []:
        if stream.get("codec_type") == "video":
            flags = stream.get("disposition") or {}
            if not any(flags.get(flag) in (1, "1") for flag in ("attached_pic", "timed_thumbnails")):
                stream_index = stream.get("index")
                break
    if stream_index is None:
        stream_index = 0
    motion = measure_motion(
        target,
        stream_index=stream_index,
        width=int(facts.get("width") or 0),
        height=int(facts.get("height") or 0),
        sample_fps=float(analysis["sample_fps"]["value"]),
        sample_width=int(float(analysis["sample_width"]["value"])),
        active_threshold_mad=float(analysis["active_frame_mad"]["value"]),
        big_cut_threshold_mad=float(analysis["big_cut_mad"]["value"]),
    )

    metrics = {
        "media": facts,
        "audio": audio,
        "silence": silence,
        "motion": motion,
    }
    checks = build_checks(metrics, data, account=account_meta)
    verdict = aggregate_verdict(checks)
    return {
        **base,
        "verdict": verdict,
        "tools": tools,
        "metrics": metrics,
        "checks": checks,
        "summary": _result_summary(checks, verdict),
    }


# ---------------------------------------------------------------------------
# Markdown summary
# ---------------------------------------------------------------------------


def _md_value(value: Any, limit: int = 140) -> str:
    if value is None:
        return "-"
    if isinstance(value, (dict, list)):
        text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    else:
        text = str(value)
    text = text.replace("|", "\\|").replace("\n", " ")
    if len(text) > limit:
        text = text[: limit - 3] + "..."
    return text


def render_markdown(result: Dict[str, Any]) -> str:
    """Render a short human-readable markdown summary of an evaluation payload."""
    name = (result.get("input") or {}).get("name") or "unknown"
    verdict = result.get("verdict")
    lines = [
        f"# Video Eval: {name}",
        "",
        f"**Verdict: {verdict}**",
        "",
        f"- Account: {result.get('account') or 'none'}",
        f"- Rubric: {result.get('rubric', {}).get('source')} "
        f"({result.get('rubric', {}).get('schema')}, v{result.get('rubric', {}).get('version')})",
        f"- Input: {name}; sha256 {(result.get('input', {}).get('sha256') or 'unknown')[:16]}; "
        f"{(result.get('input') or {}).get('bytes')} bytes",
    ]
    if result.get("reason"):
        lines.append(f"- Reason: {result['reason']}")
    lines.append("- production_ready: false; publish_authorized: false")

    metrics = result.get("metrics")
    if isinstance(metrics, dict):
        media = metrics.get("media") or {}
        audio = metrics.get("audio") or {}
        silence = metrics.get("silence") or {}
        motion = metrics.get("motion") or {}
        lines.append(
            f"- Media: {_md_value(media.get('duration_s'))}s; "
            f"{_md_value(media.get('width'))}x{_md_value(media.get('height'))} @ "
            f"{_md_value(media.get('fps'))} fps; {_md_value(media.get('frame_count'))} frames; "
            f"{_md_value(media.get('pix_fmt'))}; range={_md_value(media.get('color_range'))} "
            f"primaries={_md_value(media.get('color_primaries'))} "
            f"transfer={_md_value(media.get('color_transfer'))} "
            f"space={_md_value(media.get('color_space'))}; "
            f"decode={'PASS' if (media.get('full_decode') or {}).get('ok') else 'FAIL'}"
        )
        if audio.get("present"):
            lines.append(
                f"- Audio: present ({_md_value(media.get('audio_codec'))}); "
                f"integrated {_md_value(audio.get('integrated_lufs'))} LUFS; "
                f"true peak {_md_value(audio.get('true_peak_dbtp'))} dBTP; "
                f"LRA {_md_value(audio.get('loudness_range_lu'))} LU"
            )
        else:
            lines.append("- Audio: absent")
        lines.append(
            f"- Silences ({_md_value(silence.get('noise_db'))} dB, >= "
            f"{_md_value(silence.get('min_duration_s'))}s): count={_md_value(silence.get('count'))}, "
            f"longest={_md_value(silence.get('longest_s'))}s, "
            f"total={_md_value(silence.get('total_s'))}s, "
            f"uniform_mechanical_pauses={_md_value(silence.get('uniform_mechanical_pauses'))}"
        )
        if motion.get("available"):
            lines.append(
                f"- Motion ({_md_value(motion.get('sample_fps'))} fps, "
                f"MAD>={_md_value(motion.get('active_threshold_mad'))}): "
                f"active {_md_value(motion.get('active_comparisons'))}/"
                f"{_md_value(motion.get('comparisons'))} "
                f"({float(motion.get('active_ratio') or 0):.1%}); "
                f"mean MAD {_md_value(motion.get('mean_mad'))}; "
                f"longest static hold {_md_value(motion.get('longest_static_hold_s'))}s; "
                f"big cuts (MAD>={_md_value(motion.get('big_cut_threshold_mad'))}): "
                f"{_md_value(motion.get('big_cut_count'))}"
            )
        else:
            lines.append(f"- Motion: NOT_RUN ({_md_value(motion.get('error'))})")

    checks = result.get("checks") or []
    if checks:
        lines.extend([
            "",
            "## Checks",
            "",
            "| id | result | severity | source | threshold_status | measured | threshold | detail |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |",
        ])
        for row in checks:
            lines.append(
                "| {id} | {result} | {severity} | {source} | {threshold_status} | {measured} | "
                "{threshold} | {detail} |".format(
                    id=_md_value(row.get("id")),
                    result=_md_value(row.get("result")),
                    severity=_md_value(row.get("severity")),
                    source=_md_value(row.get("source")),
                    threshold_status=_md_value(row.get("threshold_status")),
                    measured=_md_value(row.get("measured")),
                    threshold=_md_value(row.get("threshold")),
                    detail=_md_value(row.get("detail")),
                )
            )
    lines.extend([
        "",
        "Objective measurements only. `production_ready` and `publish_authorized` stay false; human review remains required.",
    ])
    return "\n".join(lines) + "\n"
