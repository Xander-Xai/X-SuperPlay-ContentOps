"""Video technical QC: measured facts only.

What this may conclude
----------------------
That a file is an MP4, decodes end to end, runs 4.4 s at 768x1344 and 24 fps,
carries an AAC track, has no black run longer than half a second, and does not
freeze. It may **not** conclude that a shot is cinematic, beautiful or
publishable. Those are human judgements, and an automated gate that reports
"publishable" teaches the pipeline to trust itself.

Tolerances, and why they exist
------------------------------
M2.0 measured real H3 output against its own request:

| Property | Requested | Delivered |
|---|---|---|
| duration | 4.000 s | **4.458 s** |
| dimensions (9:16) | 768x1360 | **768x1344** |
| audio | not requested | **AAC present** |

Every one of those would fail an equality check, and all three are normal
provider behaviour. So duration and aspect are compared with documented
thresholds, and the *requested and actual values are both recorded* so the
deviation stays visible rather than being absorbed into a pass.

Black frames
------------
A frame is black when its mean luma is below ``BLACK_FRAME_LUMA_MAX`` and its
luma spread is below ``BLACK_FRAME_SPREAD_MAX``. Both are needed: a dark but
detailed shot is not a black frame.

An **intentional** short fade must not be failed merely because one frame is dark,
so a black run is only a failure past ``BLACK_RUN_MAX_SECONDS``, and the measured
values are reported either way.

Freeze / stall
--------------
A single linear FFmpeg pass (``-xerror -f null``) measures everything that can
be learned from one full decode: decode integrity, ``blackdetect``,
``freezedetect``, EBU R128 loudness/true peak, ``silencedetect`` and a windowed
stereo-versus-mono phase check. A frozen run whose per-frame difference stays
below the freeze noise for longer than ``FREEZE_RUN_MAX_SECONDS`` is a stall;
an intentional static composition is not automatically defective.

Mono phase cancellation
-----------------------
A stereo track whose channels are anti-phase cancels when a platform folds it to
mono. The same pass measures windowed RMS of the original stereo mix and of
``pan=mono|c0=0.5*FL+0.5*FR``. Active windows (stereo RMS above
``MONO_ACTIVE_RMS_DB``) that lose more than ``MONO_PHASE_LOSS_DB`` are
candidates; only a *sustained* run of at least ``MONO_PHASE_SUSTAINED_SECONDS``
is flagged, so a brief click or a silent gap cannot masquerade as speech that
cancels in mono.
"""

from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from contentops.media.probe import display_geometry, probe_media  # noqa: E402

__all__ = [
    "ASPECT_TOLERANCE",
    "ACTIVE_RMS_DB",
    "AudioDiagnostics",
    "AudioPolicy",
    "BLACK_FRAME_LUMA_MAX",
    "BLACK_FRAME_SPREAD_MAX",
    "BLACK_RUN_MAX_SECONDS",
    "DURATION_TOLERANCE_SECONDS",
    "FREEZE_FRAME_DIFF_MAX",
    "FREEZE_RUN_MAX_SECONDS",
    "HAVE_FFMPEG",
    "HAVE_FFPROBE",
    "MIN_OUTPUT_BYTES",
    "MONO_PHASE_LOSS_DB",
    "MONO_PHASE_WINDOW_SECONDS",
    "MONO_PHASE_SUSTAINED_SECONDS",
    "CONTAINER_PREFERENCE",
    "RESOLUTION_SHORT_EDGE_BANDS",
    "VideoDiagnostics",
    "VideoTechnicalQC",
    "resolution_label_for",
    "measure_video",
    "primary_video_stream",
    "single_pass_scan",
    "video_timeline_check",
    "technical_video_qc",
]

HAVE_FFPROBE = bool(shutil.which("ffprobe"))
HAVE_FFMPEG = bool(shutil.which("ffmpeg"))

#: A generated clip smaller than this is a truncated response, not a render.
MIN_OUTPUT_BYTES = 1024

#: Duration is compared with a tolerance, never for equality. M2.0 measured a
#: 4.000 s request delivered as 4.458 s.
DURATION_TOLERANCE_SECONDS = 1.0

#: Separate from requested-duration tolerance. Allows ordinary export rounding
#: (including two frames at 24 fps) and audio encoder padding, not a sound-only tail.
VIDEO_TIMELINE_TOLERANCE_SECONDS = 0.12

#: Aspect ratio tolerance. M2.0 measured 9:16 requested and 768x1344 delivered,
#: i.e. 0.5647 against 0.5625. Exact equality would reject correct output.
ASPECT_TOLERANCE = 0.02

BLACK_FRAME_LUMA_MAX = 16.0
BLACK_FRAME_SPREAD_MAX = 6.0
#: Below this a black run is an intentional fade rather than a defect.
BLACK_RUN_MAX_SECONDS = 0.5

#: A frame counts as "not moving" when its mean absolute difference from the
#: previous frame is at or below this, on a 0..1 scale.
#:
#: Calibrated by measurement, not guesswork. A 320x568 h264 clip of genuinely
#: moving test content measures a mean per-frame difference around 0.008; a
#: genuinely frozen clip measures exactly 0.0. The threshold therefore sits an
#: order of magnitude below real motion and just above numerical noise. The first
#: value used here, 0.35, was forty times too high and flagged healthy footage as
#: stalled, which is why it is written down as measured rather than chosen.
FREEZE_FRAME_DIFF_MAX = 0.002
#: Duration-aware: a static composition held for a second is not a stall.
FREEZE_RUN_MAX_SECONDS = 1.5

#: Analysis resolution. Full-resolution frame differencing is slow and no more
#: informative than a grid for detecting a frozen render.
ANALYSIS_WIDTH = 160
#: Upper bound on sampled frames, so a long clip stays cheap.
MAX_ANALYSIS_FRAMES = 240
#: Floor on the sampling interval. Must be finer than the freeze threshold, or a
#: frozen run cannot be measured at all.
MIN_SAMPLE_INTERVAL_SECONDS = 0.2

#: Single-pass diagnostics thresholds. ``blackdetect`` and ``freezedetect`` run
#: in the same decode as EBU R128, silencedetect and the stereo/mono phase probe.
BLACKDETECT_DURATION_SECONDS = 0.1
BLACKDETECT_PIXEL_THRESHOLD = 0.10
BLACKDETECT_PICTURE_RATIO = 0.90
FREEZE_NOISE_RATIO = 0.002
FREEZE_MIN_DURATION_SECONDS = 0.5
SILENCEDETECT_NOISE_DB = -50.0
SILENCEDETECT_MIN_DURATION_SECONDS = 0.3
#: A 0.5 s RMS window; a brief click touches at most two windows, while speech
#: and music occupy consecutive windows.
MONO_PHASE_WINDOW_SECONDS = 0.5
MONO_PHASE_LOSS_DB = 6.0
MONO_PHASE_SUSTAINED_SECONDS = 2.0
#: An active window needs real signal; silence windows never vote for phase loss.
ACTIVE_RMS_DB = -50.0
#: An all-zero downmix (astats ``-inf``) is treated as this floor so the loss is
#: reported as a bounded number instead of an unserializable infinity.
MONO_SILENCE_FLOOR_DB = -120.0


class AudioPolicy:
    """Re-exported so QC callers need only import this module."""

    KEEP = "KEEP"
    MUTE = "MUTE"
    REPLACE = "REPLACE"
    ALL = (KEEP, MUTE, REPLACE)


@dataclass
class AudioDiagnostics:
    """Audio facts measured during the single diagnostic decode pass."""

    has_audio: bool = False
    loudness_lufs: Optional[float] = None
    true_peak_dbfs: Optional[float] = None
    audible: bool = False
    silence_intervals: List[tuple] = field(default_factory=list)
    speech_intervals: List[tuple] = field(default_factory=list)
    mono_phase: Dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "has_audio": self.has_audio,
            "loudness_lufs": self.loudness_lufs,
            "true_peak_dbfs": self.true_peak_dbfs,
            "audible": self.audible,
            "silence_intervals": [[round(a, 6), round(b, 6)] for a, b in self.silence_intervals],
            "speech_intervals": [[round(a, 6), round(b, 6)] for a, b in self.speech_intervals],
            "mono_phase": dict(self.mono_phase),
        }


@dataclass
class VideoDiagnostics:
    """Everything one linear FFmpeg diagnostic pass measured."""

    ok: bool = False
    returncode: Optional[int] = None
    error_tail: str = ""
    duration_s: Optional[float] = None
    black_intervals: List[tuple] = field(default_factory=list)
    longest_black_run_s: Optional[float] = None
    black_frame_count: int = 0
    freeze_intervals: List[tuple] = field(default_factory=list)
    longest_freeze_run_s: Optional[float] = None
    frame_count: Optional[int] = None
    audio: AudioDiagnostics = field(default_factory=AudioDiagnostics)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "ok": self.ok,
            "returncode": self.returncode,
            "error_tail": self.error_tail,
            "duration_s": self.duration_s,
            "black_intervals": [[round(a, 6), round(b, 6)] for a, b in self.black_intervals],
            "longest_black_run_s": self.longest_black_run_s,
            "black_frame_count": self.black_frame_count,
            "freeze_intervals": [[round(a, 6), round(b, 6)] for a, b in self.freeze_intervals],
            "longest_freeze_run_s": self.longest_freeze_run_s,
            "frame_count": self.frame_count,
            "audio": self.audio.as_dict(),
        }


def _facts_payload(facts: Any) -> Dict[str, Any]:
    if facts is None:
        return {}
    if isinstance(facts, dict):
        return facts
    as_dict = getattr(facts, "as_dict", None)
    if callable(as_dict):
        return as_dict()
    return {"streams": getattr(facts, "streams", []) or [],
            "format": getattr(facts, "format", {}) or {}}


def _media_bounds(payload: Dict[str, Any]) -> tuple:
    starts: List[float] = []
    ends: List[float] = []
    for stream in payload.get("streams") or []:
        start, end = _stream_span(stream)
        if start is not None and end is not None:
            starts.append(start)
            ends.append(end)
    fmt = payload.get("format") or {}
    fmt_start = _finite(fmt.get("start_time"))
    fmt_duration = _finite(fmt.get("duration"))
    if fmt_start is not None and fmt_duration is not None and fmt_duration > 0:
        starts.append(fmt_start)
        ends.append(fmt_start + fmt_duration)
    if not starts or not ends:
        return None, None
    return min(starts), max(ends)


def _parse_db(value: Optional[str]) -> Optional[float]:
    if value is None:
        return None
    text = value.strip()
    if text in ("-inf", "-Infinity", "inf"):
        return None
    try:
        number = float(text)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _parse_rms_metadata(path: Path) -> List[tuple]:
    """Parse ``ametadata=print`` output into ``(pts_time_seconds, rms_db)``."""
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    windows: List[tuple] = []
    current_time: Optional[float] = None
    for line in lines:
        if line.startswith("frame:"):
            match = re.search(r"pts_time:(-?[\d.]+)", line)
            if match:
                current_time = _finite(match.group(1))
        elif "lavfi.astats.Overall.RMS_level=" in line:
            value = line.split("lavfi.astats.Overall.RMS_level=", 1)[1].strip()
            windows.append((current_time, _parse_db(value)))
    return windows


def _parse_silence_intervals(stderr: str, audio_start: float, audio_end: float) -> List[tuple]:
    intervals: List[tuple] = []
    open_start: Optional[float] = None
    for line in stderr.splitlines():
        start_match = re.search(r"silence_start:\s*(-?[\d.]+)", line)
        if start_match:
            open_start = _finite(start_match.group(1))
        end_match = re.search(r"silence_end:\s*(-?[\d.]+)", line)
        if end_match and open_start is not None:
            end = _finite(end_match.group(1))
            if end is not None and end > open_start:
                intervals.append((max(audio_start, open_start), min(audio_end, end)))
            open_start = None
    if open_start is not None and audio_end > open_start:
        intervals.append((max(audio_start, open_start), audio_end))
    return [(start, end) for start, end in intervals if end - start > 1e-6]


def _complement_intervals(span: tuple, blocked: List[tuple]) -> List[tuple]:
    start, end = span
    if end <= start:
        return []
    merged = []
    for item_start, item_end in sorted(blocked):
        clipped_start = max(start, item_start)
        clipped_end = min(end, item_end)
        if clipped_end - clipped_start <= 1e-9:
            continue
        if merged and clipped_start <= merged[-1][1] + 1e-9:
            merged[-1] = (merged[-1][0], max(merged[-1][1], clipped_end))
        else:
            merged.append((clipped_start, clipped_end))
    speech: List[tuple] = []
    cursor = start
    for item_start, item_end in merged:
        if item_start > cursor + 1e-6:
            speech.append((cursor, item_start))
        cursor = max(cursor, item_end)
    if cursor < end - 1e-6:
        speech.append((cursor, end))
    return speech


def _parse_loudness(stderr: str) -> tuple:
    integrated = None
    true_peak = None
    for match in re.finditer(r"I:\s*(-?\d+(?:\.\d+)?)\s+LUFS", stderr):
        integrated = _finite(match.group(1))
    for match in re.finditer(r"(?m)^\s*Peak:\s*(-?\d+(?:\.\d+)?)\s+dBFS", stderr):
        true_peak = _finite(match.group(1))
    return integrated, true_peak


def _parse_black_intervals(stderr: str, video_end: Optional[float]) -> List[tuple]:
    intervals: List[tuple] = []
    open_start: Optional[float] = None
    for line in stderr.splitlines():
        start_match = re.search(r"black_start:\s*([\d.]+)", line)
        end_match = re.search(r"black_end:\s*([\d.]+)", line)
        duration_match = re.search(r"black_duration:\s*([\d.]+)", line)
        if start_match:
            open_start = _finite(start_match.group(1))
        if end_match:
            end = _finite(end_match.group(1))
            if end is not None and open_start is not None and end > open_start:
                intervals.append((open_start, end))
            elif duration_match and open_start is not None:
                duration = _finite(duration_match.group(1))
                if duration and duration > 0:
                    intervals.append((open_start, open_start + duration))
            open_start = None
    if open_start is not None:
        end = video_end if video_end is not None and video_end > open_start else open_start
        if end > open_start:
            intervals.append((open_start, end))
    return intervals


def _parse_freeze_intervals(stderr: str, video_end: Optional[float]) -> List[tuple]:
    intervals: List[tuple] = []
    open_start: Optional[float] = None
    pending_duration: Optional[float] = None
    for line in stderr.splitlines():
        start_match = re.search(r"freeze_start:\s*([\d.]+)", line)
        if start_match:
            if open_start is not None:
                end = video_end if video_end is not None and video_end > open_start else open_start
                if end > open_start:
                    intervals.append((open_start, end))
            open_start = _finite(start_match.group(1))
            pending_duration = None
        duration_match = re.search(r"freeze_duration:\s*([\d.]+)", line)
        if duration_match:
            pending_duration = _finite(duration_match.group(1))
        end_match = re.search(r"freeze_end:\s*([\d.]+)", line)
        if end_match and open_start is not None:
            end = _finite(end_match.group(1))
            if end is not None and end > open_start:
                intervals.append((open_start, end))
            elif pending_duration and pending_duration > 0:
                intervals.append((open_start, open_start + pending_duration))
            open_start = None
            pending_duration = None
    if open_start is not None:
        end = open_start + pending_duration if pending_duration else (
            video_end if video_end is not None and video_end > open_start else open_start)
        if end > open_start:
            intervals.append((open_start, end))
    return intervals


def _mono_phase_unavailable(reason: str, *, layout: Optional[str] = None) -> Dict[str, Any]:
    return {
        "available": False,
        "reason": reason,
        "channel_layout": layout,
        "finding": None,
        "sustained_loss": False,
        "longest_loss_db": None,
        "longest_loss_seconds": 0.0,
        "active_windows": 0,
        "active_seconds": 0.0,
        "windows": [],
        "threshold_db": MONO_PHASE_LOSS_DB,
        "sustained_seconds_threshold": MONO_PHASE_SUSTAINED_SECONDS,
        "window_seconds": MONO_PHASE_WINDOW_SECONDS,
        "active_rms_db": ACTIVE_RMS_DB,
    }


def _analyse_mono_phase(stereo_windows: List[tuple], mono_windows: List[tuple],
                        audio_end: float) -> Dict[str, Any]:
    if not stereo_windows or not mono_windows:
        return _mono_phase_unavailable("phase_windows_unavailable", layout="stereo")
    count = min(len(stereo_windows), len(mono_windows))
    rows: List[Dict[str, Any]] = []
    active_windows = 0
    active_seconds = 0.0
    longest_loss_db: Optional[float] = None
    best_run_seconds = 0.0
    best_run_db: Optional[float] = None
    current_run_seconds = 0.0
    current_run_db: Optional[float] = None
    for index in range(count):
        start = stereo_windows[index][0]
        stereo_db = stereo_windows[index][1]
        mono_db = mono_windows[index][1]
        next_start = stereo_windows[index + 1][0] if index + 1 < count else audio_end
        if start is None:
            continue
        end = next_start if next_start is not None else audio_end
        try:
            duration = float(end) - float(start)
        except (TypeError, ValueError):
            duration = 0.0
        if duration <= 1e-6:
            continue
        active = (stereo_db is not None and stereo_db >= ACTIVE_RMS_DB)
        loss_db: Optional[float] = None
        if active:
            effective_mono = mono_db if mono_db is not None else MONO_SILENCE_FLOOR_DB
            loss_db = stereo_db - effective_mono
            if loss_db > 120.0:
                loss_db = 120.0
            active_windows += 1
            active_seconds += duration
            if longest_loss_db is None or loss_db > longest_loss_db:
                longest_loss_db = loss_db
        exceeds = bool(active and loss_db is not None and loss_db > MONO_PHASE_LOSS_DB)
        if exceeds:
            current_run_seconds += duration
            current_run_db = loss_db if current_run_db is None else max(current_run_db, loss_db)
            if current_run_seconds > best_run_seconds:
                best_run_seconds = current_run_seconds
                best_run_db = current_run_db
        else:
            current_run_seconds = 0.0
            current_run_db = None
        rows.append({
            "start_s": round(float(start), 4),
            "end_s": round(float(end), 4),
            "stereo_rms_db": None if stereo_db is None else round(stereo_db, 3),
            "mono_rms_db": None if mono_db is None else round(mono_db, 3),
            "loss_db": None if loss_db is None else round(loss_db, 3),
            "active": active,
            "exceeds_threshold": exceeds,
        })
    sustained = best_run_seconds + 1e-9 >= MONO_PHASE_SUSTAINED_SECONDS
    if active_windows == 0:
        status = "NO_ACTIVE_AUDIO"
    elif sustained:
        status = "FLAGGED"
    else:
        status = "CLEAR"
    return {
        "available": True,
        "reason": None,
        "status": status,
        "channel_layout": "stereo",
        "finding": "sustained_mono_cancellation" if sustained else None,
        "sustained_loss": bool(sustained),
        "longest_loss_db": None if best_run_db is None else round(best_run_db, 3),
        "longest_loss_seconds": round(best_run_seconds, 4),
        "peak_window_loss_db": None if longest_loss_db is None else round(longest_loss_db, 3),
        "active_windows": active_windows,
        "active_seconds": round(active_seconds, 4),
        "windows": rows,
        "threshold_db": MONO_PHASE_LOSS_DB,
        "sustained_seconds_threshold": MONO_PHASE_SUSTAINED_SECONDS,
        "window_seconds": MONO_PHASE_WINDOW_SECONDS,
        "active_rms_db": ACTIVE_RMS_DB,
    }


def _diagnostic_filtergraph(video_index: Optional[int], audio: Optional[Dict[str, Any]],
                            *, stereo: bool, mono_audio: bool, sample_rate: Optional[float],
                            window_frames: Optional[int], include_video: bool = True) -> tuple:
    """Build one linear filtergraph plus its ``-map`` arguments."""
    chains: List[str] = []
    maps: List[str] = []
    if include_video:
        video_spec = "[0:V:0]" if video_index is None else f"[0:{video_index}]"
        chains.append(
            f"{video_spec}blackdetect=d={BLACKDETECT_DURATION_SECONDS}:"
            f"pix_th={BLACKDETECT_PIXEL_THRESHOLD}:pic_th={BLACKDETECT_PICTURE_RATIO},"
            f"freezedetect=n={FREEZE_NOISE_RATIO}:d={FREEZE_MIN_DURATION_SECONDS}[vout]"
        )
        maps += ["-map", "[vout]"]
    if audio is not None:
        audio_main = (
            f"[0:a:0]ebur128=peak=true,silencedetect=noise={SILENCEDETECT_NOISE_DB}dB:"
            f"d={SILENCEDETECT_MIN_DURATION_SECONDS}[aout]"
        )
        if stereo and window_frames is not None:
            chains.append("[0:a:0]asplit=3[a_main][a_st][a_mo]")
            chains.append(
                "[a_main]ebur128=peak=true,"
                f"silencedetect=noise={SILENCEDETECT_NOISE_DB}dB:"
                f"d={SILENCEDETECT_MIN_DURATION_SECONDS}[aout]"
            )
            chains.append(
                f"[a_st]asetnsamples=n={window_frames}:p=0,astats=metadata=1:reset=1,"
                "ametadata=mode=print:key=lavfi.astats.Overall.RMS_level:file=stereo.txt[stout]"
            )
            chains.append(
                f"[a_mo]pan=mono|c0=0.5*FL+0.5*FR,asetnsamples=n={window_frames}:p=0,"
                "astats=metadata=1:reset=1,"
                "ametadata=mode=print:key=lavfi.astats.Overall.RMS_level:file=mono.txt[monoout]"
            )
            maps += ["-map", "[aout]", "-map", "[stout]", "-map", "[monoout]"]
        else:
            chains.append(audio_main)
            maps += ["-map", "[aout]"]
    return ";".join(chains), maps


def single_pass_scan(path: Path, *, facts: Any = None, run=None,
                     timeout: float = 900) -> VideoDiagnostics:
    """Measure decode integrity, black/freeze runs, loudness, silence and mono phase.

    One linear FFmpeg decode (``-xerror -f null``) carries every filter. The
    result never approves media; callers apply their own thresholds.
    """
    target = Path(path)
    payload = _facts_payload(facts)
    if not payload:
        try:
            payload = probe_media(target).as_dict()
        except Exception:  # noqa: BLE001 - ffmpeg still reports the decode failure
            payload = {}
    streams = payload.get("streams") or []
    video = primary_video_stream(payload)
    video_index = video.get("index") if isinstance(video, dict) else None
    audio_stream = next((stream for stream in streams
                         if isinstance(stream, dict) and stream.get("codec_type") == "audio"), None)
    media_start, media_end = _media_bounds(payload)
    duration = None if media_start is None else round(media_end - media_start, 6)
    fps = None
    if isinstance(video, dict):
        fps = _parse_rate(video.get("avg_frame_rate")) or _parse_rate(video.get("r_frame_rate"))
    video_end = None
    if isinstance(video, dict):
        _, span_end = _stream_span(video)
        video_end = span_end
    if video_end is None:
        video_end = media_end

    channels = 0
    layout = None
    sample_rate = None
    audio_start, audio_end = media_start, media_end
    if audio_stream is not None:
        try:
            channels = int(audio_stream.get("channels") or 0)
        except (TypeError, ValueError):
            channels = 0
        layout = str(audio_stream.get("channel_layout") or "").strip().lower() or None
        sample_rate = _finite(audio_stream.get("sample_rate"))
        stream_start, stream_end = _stream_span(audio_stream)
        audio_start = stream_start if stream_start is not None else (media_start or 0.0)
        audio_end = stream_end if stream_end is not None else (media_end or audio_start)
    stereo = bool(audio_stream is not None and channels == 2 and layout == "stereo")
    window_frames = None
    if stereo and sample_rate is not None and sample_rate > 0:
        window_frames = max(256, int(round(sample_rate * MONO_PHASE_WINDOW_SECONDS)))

    graph, maps = _diagnostic_filtergraph(
        video_index, audio_stream, stereo=stereo, mono_audio=(channels == 1),
        sample_rate=sample_rate, window_frames=window_frames,
        include_video=(not payload or isinstance(video, dict)))
    if not graph:
        return VideoDiagnostics(ok=False, returncode=None, error_tail="NO_MEDIA_STREAMS",
                                duration_s=duration,
                                audio=AudioDiagnostics(has_audio=False,
                                                       mono_phase=_mono_phase_unavailable("no_audio")))

    command = ["ffmpeg", "-nostdin", "-v", "info", "-xerror", "-i", str(target),
               "-filter_complex", graph, *maps, "-f", "null", "-"]

    with tempfile.TemporaryDirectory(prefix="video-scan-") as temporary:
        try:
            if run is not None:
                completed = run(command, timeout=timeout, cwd=temporary)
            else:
                from process_utils import hidden_run  # noqa: PLC0415
                completed = hidden_run(command, timeout=timeout, cwd=temporary)
            returncode = completed.returncode
            stderr = completed.stderr or "" if isinstance(completed.stderr, str) else ""
        except Exception as exc:  # noqa: BLE001 - timeouts and tool failures are measurements
            return VideoDiagnostics(ok=False, returncode=None,
                                    error_tail=f"{type(exc).__name__}: {str(exc)[:160]}",
                                    duration_s=duration,
                                    audio=AudioDiagnostics(
                                        has_audio=audio_stream is not None,
                                        mono_phase=_mono_phase_unavailable("scan_unavailable")))
        stereo_windows = _parse_rms_metadata(Path(temporary) / "stereo.txt") if stereo else []
        mono_windows = _parse_rms_metadata(Path(temporary) / "mono.txt") if stereo else []

    ok = returncode == 0
    error_tail = ""
    if not ok:
        error_lines = [line for line in stderr.splitlines()
                       if any(word in line.lower() for word in ("error", "invalid", "failed", "could not"))]
        error_tail = (error_lines[-1] if error_lines else stderr.strip()[-200:])[:200]

    black_intervals = _parse_black_intervals(stderr, video_end)
    freeze_intervals = _parse_freeze_intervals(stderr, video_end)
    longest_black = round(max((end - start for start, end in black_intervals), default=0.0), 4)
    longest_freeze = round(max((end - start for start, end in freeze_intervals), default=0.0), 4)
    total_black = sum(end - start for start, end in black_intervals)
    if fps and total_black > 0:
        black_frame_count = int(round(total_black * fps))
    else:
        black_frame_count = len(black_intervals)

    audio_diag = AudioDiagnostics(has_audio=audio_stream is not None)
    if audio_stream is not None:
        audio_diag.loudness_lufs, audio_diag.true_peak_dbfs = _parse_loudness(stderr)
        audio_diag.audible = bool(audio_diag.true_peak_dbfs is not None
                                  and audio_diag.true_peak_dbfs > -50.0)
        audio_diag.silence_intervals = _parse_silence_intervals(
            stderr, float(audio_start or 0.0), float(audio_end or 0.0))
        audio_diag.speech_intervals = _complement_intervals(
            (float(audio_start or 0.0), float(audio_end or 0.0)),
            audio_diag.silence_intervals)
        if channels == 1:
            audio_diag.mono_phase = _mono_phase_unavailable("mono_input", layout=layout or "mono")
        elif stereo:
            if window_frames is not None:
                audio_diag.mono_phase = _analyse_mono_phase(
                    stereo_windows, mono_windows, float(audio_end or 0.0))
            else:
                audio_diag.mono_phase = _mono_phase_unavailable(
                    "sample_rate_unknown", layout=layout)
        else:
            audio_diag.mono_phase = _mono_phase_unavailable(
                "unsupported_channel_layout", layout=layout or f"{channels}ch")
    else:
        audio_diag.mono_phase = _mono_phase_unavailable("no_audio")

    frame_count = None
    if isinstance(video, dict):
        try:
            candidate = int(video.get("nb_frames"))
            frame_count = candidate if candidate > 0 else None
        except (TypeError, ValueError):
            frame_count = None

    return VideoDiagnostics(
        ok=ok,
        returncode=returncode,
        error_tail=error_tail,
        duration_s=duration,
        black_intervals=black_intervals,
        longest_black_run_s=longest_black,
        black_frame_count=black_frame_count,
        freeze_intervals=freeze_intervals,
        longest_freeze_run_s=longest_freeze,
        frame_count=frame_count,
        audio=audio_diag,
    )


@dataclass
class VideoTechnicalQC:
    """Measured facts about one video file."""

    approved: bool = False
    reasons: List[str] = field(default_factory=list)
    container: Optional[str] = None
    codec: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None
    duration_s: Optional[float] = None
    fps: Optional[float] = None
    has_audio: bool = False
    audio_codec: Optional[str] = None
    file_bytes: int = 0
    aspect_ratio: Optional[float] = None
    decodable: bool = False
    video_timeline: Optional[Dict[str, Any]] = None
    #: Informational observations that are **not** failures. Kept separate from
    #: ``reasons`` so a note can never quietly turn ``approved`` false.
    notes: List[str] = field(default_factory=list)
    longest_black_run_s: Optional[float] = None
    black_frame_count: int = 0
    longest_freeze_run_s: Optional[float] = None
    max_frame_diff: Optional[float] = None
    mean_frame_diff: Optional[float] = None
    analysed_frames: int = 0

    def as_dict(self) -> Dict[str, Any]:
        return {
            "approved": self.approved,
            "reasons": list(self.reasons),
            "container": self.container,
            "codec": self.codec,
            "width": self.width,
            "height": self.height,
            "duration_s": self.duration_s,
            "fps": self.fps,
            "has_audio": self.has_audio,
            "audio_codec": self.audio_codec,
            "file_bytes": self.file_bytes,
            "aspect_ratio": self.aspect_ratio,
            "notes": list(self.notes),
            "decodable": self.decodable,
            "video_timeline": self.video_timeline,
            "longest_black_run_s": self.longest_black_run_s,
            "black_frame_count": self.black_frame_count,
            "longest_freeze_run_s": self.longest_freeze_run_s,
            "max_frame_diff": self.max_frame_diff,
            "mean_frame_diff": self.mean_frame_diff,
            "analysed_frames": self.analysed_frames,
        }


def _run(
    command: List[str], timeout: int = 300, binary: bool = False
) -> subprocess.CompletedProcess:
    """Run a media tool with no console window.

    Routed through process_utils, because a direct subprocess here would both
    violate the repository's subprocess policy and flash a console on Windows.

    ``binary=True`` is required for ffmpeg ``rawvideo`` output: the default text
    mode would hand back a ``str``, and a frame buffer is bytes.
    """
    from process_utils import hidden_run  # noqa: PLC0415

    return hidden_run(command, timeout=timeout, text=not binary)


def _probe(path: Path) -> Dict[str, Any]:
    return probe_media(path).as_dict()


#: ffprobe reports a comma-separated family, not one container. An MP4 written by
#: ffmpeg comes back as "mov,mp4,m4a,3gp,3g2,mj2", so taking the first token would
#: label every MP4 as "mov". Preference order picks the container an operator would
#: name.
CONTAINER_PREFERENCE: tuple = ("mp4", "matroska", "webm", "mov", "mpegts", "avi", "quicktime")


def _normalise_container(format_name: Optional[str]) -> Optional[str]:
    """Pick the container a human would name from ffprobe's format family."""
    if not format_name:
        return None
    candidates = [token.strip().lower() for token in str(format_name).split(",") if token.strip()]
    for preferred in CONTAINER_PREFERENCE:
        if preferred in candidates:
            return preferred
    return candidates[0] if candidates else None


def _parse_rate(value: Optional[str]) -> Optional[float]:
    if not value:
        return None
    numerator, _, denominator = str(value).partition("/")
    try:
        den = float(denominator or 1)
        if den == 0:
            return None
        return float(numerator) / den
    except (TypeError, ValueError):
        return None


def primary_video_stream(payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """One display stream, matching FFmpeg's `V` instead of its cover-inclusive `v`."""
    for stream in payload.get("streams") or []:
        flags = stream.get("disposition") or {}
        if stream.get("codec_type") == "video" and not any(
            flags.get(flag) in (1, "1") for flag in ("attached_pic", "timed_thumbnails")
        ):
            return stream
    return None


def _finite(value: Any) -> Optional[float]:
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _stream_span(stream: Dict[str, Any]) -> tuple:
    unit = _parse_rate(stream.get("time_base"))
    start = _finite(stream.get("start_time"))
    duration = _finite(stream.get("duration"))
    if unit is not None and math.isfinite(unit) and unit > 0:
        start_ts = _finite(stream.get("start_pts"))
        duration_ts = _finite(stream.get("duration_ts"))
        start = start if start is not None else (start_ts * unit if start_ts is not None else None)
        duration = duration if duration is not None else (
            duration_ts * unit if duration_ts is not None else None
        )
    if start is None or duration is None or duration <= 0:
        return None, None
    return start, start + duration


def video_timeline_check(path: Path, payload: Dict[str, Any], *,
                         input_args: tuple[str, ...] = ()) -> Dict[str, Any]:
    """Compare picture packet PTS against the presentation's head and tail.

    Packet timestamps are read with ``ffprobe -show_packets`` (demux only), so
    the coverage boundary check no longer decodes every frame into a huge JSON
    document. ``decoded_frames`` reports the number of selected picture packets.
    A variable-rate/still frame may lawfully hold until the next frame. Assess
    that timeline, not motion, frame count times FPS, nor container duration
    as proof that a picture track exists. Only the final packet's own explicit
    duration extends its PTS; otherwise its PTS is the proven boundary.
    """
    row = {"id": "video_timeline_coverage", "ok": False, "severity": "FAIL",
           "tolerance_s": VIDEO_TIMELINE_TOLERANCE_SECONDS}
    video = primary_video_stream(payload)
    if video is None:
        return {**row, "code": "NO_DISPLAY_VIDEO"}
    index = video.get("index")
    unit = _parse_rate(video.get("time_base"))
    if (type(index) is not int or index < 0 or unit is None
            or not math.isfinite(unit) or unit <= 0):
        return {**row, "code": "VIDEO_TIMEBASE_UNAVAILABLE"}

    try:
        # Packet timestamps carry the presentation boundaries without decoding
        # every frame into a multi-megabyte ``-show_frames`` JSON document.
        probe = _run([
            "ffprobe", "-v", "error", "-select_streams", str(index),
            "-show_packets", "-show_entries",
            "packet=pts,duration",
            "-of", "json", *input_args, str(path),
        ], timeout=300)
        if probe.returncode != 0 or (probe.stderr or "").strip():
            return {**row, "code": "VIDEO_FRAME_DECODE_FAILED"}
        frames = json.loads(probe.stdout or "{}").get("packets") or []
        boundary = []
        for frame in frames:
            stamp = _finite(frame.get("pts"))
            if stamp is None:
                return {**row, "code": "VIDEO_FRAME_TIMESTAMP_MISSING"}
            duration = _finite(frame.get("duration"))
            boundary.append((stamp, max(0.0, duration or 0.0)))
    except (OSError, TypeError, ValueError, AttributeError, subprocess.TimeoutExpired):
        return {**row, "code": "VIDEO_FRAME_PROBE_UNAVAILABLE"}
    if not boundary:
        return {**row, "code": "NO_DECODED_VIDEO_FRAMES"}

    first = min(frame[0] for frame in boundary) * unit
    last_pts, last_duration = max(boundary)
    last = (last_pts + last_duration) * unit

    # Use container presentation span when known, not as proof of picture.
    # A reported audio stream span is also a lower bound on the media extent.
    audio = [s for s in payload.get("streams") or [] if s.get("codec_type") == "audio"]
    video_span, audio_spans = _stream_span(video), [_stream_span(s) for s in audio]
    fmt = payload.get("format") or {}
    container_start = _finite(fmt.get("start_time"))
    if container_start is None:
        # Some demuxers omit format.start_time. Reuse known stream origins, or
        # the first decoded PTS if the file has no independent earlier timeline.
        known_starts = [x[0] for x in [video_span, *audio_spans] if x[0] is not None]
        container_start = min(known_starts) if known_starts else first
    duration = _finite(fmt.get("duration"))
    if duration is not None and duration > 0:
        container_end = container_start + duration
        # FFmpeg Matroska muxer writes DURATION as an end timestamp including
        # output_ts_offset. MP4 duration is relative even with the same start.
        # Do not subtract the origin from all containers: require every relevant
        # stream's matching Matroska end tag as corroboration.
        if "matroska" in str(fmt.get("format_name") or "").split(",") and container_start > 0:
            endpoints = []
            for stream in (video, *audio):
                tag = (stream.get("tags") or {}).get("DURATION")
                try:
                    hh, mm, ss = str(tag).split(":")
                    endpoint = float(hh) * 3600 + float(mm) * 60 + float(ss)
                except (ValueError, TypeError):
                    break
                if not math.isfinite(endpoint) or endpoint <= container_start:
                    break
                endpoints.append(endpoint)
            if len(endpoints) == 1 + len(audio) and abs(max(endpoints) - duration) <= 0.001:
                container_end = max(endpoints)
            else:
                return {**row, "code": "MEDIA_TIMELINE_UNAVAILABLE"}
    elif video_span[1] is not None and all(x[1] is not None for x in audio_spans):
        container_end = video_span[1]
    elif not audio and last_duration > 0:
        container_end = last
    else:
        return {**row, "code": "MEDIA_TIMELINE_UNAVAILABLE"}
    start = min([container_start, *[x[0] for x in audio_spans if x[0] is not None]])
    end = max([container_end, *[x[1] for x in audio_spans if x[1] is not None]])
    if not all(math.isfinite(n) for n in (first, last, start, end)) or end <= start:
        return {**row, "code": "MEDIA_TIMELINE_UNAVAILABLE"}
    lead = max(0.0, first - start)
    tail = max(0.0, end - last)
    ok = max(lead, tail) <= VIDEO_TIMELINE_TOLERANCE_SECONDS + 1e-6
    return {**row, "ok": ok, "severity": "PASS" if ok else "FAIL",
            "code": "VIDEO_COVERS_MEDIA" if ok else "VIDEO_TIMELINE_INCOMPLETE",
            "stream_index": index, "decoded_frames": len(boundary),
            "media_start_s": round(start, 6), "media_end_s": round(end, 6),
            "video_start_s": round(first, 6), "video_end_s": round(last, 6),
            "uncovered_head_s": round(lead, 6), "uncovered_tail_s": round(tail, 6)}


def measure_video(path) -> VideoTechnicalQC:
    """Measure one video file. Never raises for a merely-bad video.

    Every problem is reported in ``reasons`` so the caller gets one object
    describing everything wrong, rather than an exception on the first fault.
    """
    result = VideoTechnicalQC()
    target = Path(path)

    if not target.is_file():
        result.reasons.append(f"file does not exist: {target}")
        return result
    size = target.stat().st_size
    result.file_bytes = size
    if size == 0:
        result.reasons.append("file is empty")
        return result
    if size < MIN_OUTPUT_BYTES:
        result.reasons.append(
            f"file is only {size} bytes; treating it as a truncated response "
            f"rather than a render"
        )
    if not HAVE_FFPROBE:
        result.reasons.append("ffprobe is unavailable, so the file cannot be measured")
        return result

    try:
        payload = _probe(target)
    except Exception as exc:  # noqa: BLE001
        result.reasons.append(f"file could not be probed: {exc}")
        return result

    fmt = payload.get("format") or {}
    result.container = _normalise_container(fmt.get("format_name"))
    streams = payload.get("streams") or []
    video = primary_video_stream(payload)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if video is None:
        result.reasons.append("file contains no video stream")
        return result
    result.codec = video.get("codec_name")
    try:
        result.width, result.height, ratio = display_geometry(video)
    except ValueError:
        result.reasons.append("decoded video display geometry is unavailable or conflicting")
        return result
    result.aspect_ratio = round(float(Fraction(ratio.replace(":", "/"))), 6)
    result.fps = _parse_rate(video.get("avg_frame_rate"))
    result.has_audio = audio is not None
    result.audio_codec = audio.get("codec_name") if audio else None
    duration = fmt.get("duration")
    try:
        result.duration_s = float(duration) if duration not in (None, "N/A") else None
    except (TypeError, ValueError):
        result.duration_s = None
    if result.duration_s is None and video.get("duration"):
        try:
            result.duration_s = float(video["duration"])
        except (TypeError, ValueError):
            result.duration_s = None
    result.video_timeline = video_timeline_check(target, payload)
    if not result.video_timeline["ok"]:
        result.reasons.append(f"video timeline coverage failed: {result.video_timeline['code']}")
        return result
    result.duration_s = (result.video_timeline["media_end_s"]
                         - result.video_timeline["media_start_s"])

    # Full decodability + black/freeze measurement in one linear FFmpeg pass.
    if HAVE_FFMPEG:
        diagnostics = single_pass_scan(target, facts=payload, timeout=600)
        result.decodable = diagnostics.ok
        result.analysed_frames = int(result.video_timeline.get("decoded_frames") or 0) or int(
            diagnostics.frame_count or 0)
        if not diagnostics.ok:
            detail = diagnostics.error_tail or "ffmpeg reported errors"
            result.reasons.append(
                f"video does not decode end to end: {detail}"
            )
        else:
            result.longest_black_run_s = diagnostics.longest_black_run_s
            result.black_frame_count = diagnostics.black_frame_count
            result.longest_freeze_run_s = diagnostics.longest_freeze_run_s
            if (diagnostics.longest_black_run_s or 0.0) > BLACK_RUN_MAX_SECONDS:
                result.reasons.append(
                    f"black run of {diagnostics.longest_black_run_s:.2f}s exceeds "
                    f"{BLACK_RUN_MAX_SECONDS}s; a short dark run would be an "
                    f"intentional fade"
                )
            if (diagnostics.longest_freeze_run_s or 0.0) > FREEZE_RUN_MAX_SECONDS:
                result.reasons.append(
                    f"frozen run of {diagnostics.longest_freeze_run_s:.2f}s exceeds "
                    f"{FREEZE_RUN_MAX_SECONDS}s; the render appears stalled"
                )
    else:
        # Not a soft degradation. Without ffmpeg there is no end-to-end decode and
        # no black/freeze analysis, and a truncated clip with readable headers would
        # otherwise pass a gate that claims to have measured both. FAIL is FAIL: an
        # unverifiable file is not an approved file.
        result.reasons.append(
            "ffmpeg is unavailable, so end-to-end decodability and black/freeze "
            "analysis could not be measured; this file is unverified, not approved"
        )
    result.approved = not result.reasons
    return result


def technical_video_qc(
    path,
    *,
    expected_duration_s: Optional[int] = None,
    duration_tolerance_s: float = DURATION_TOLERANCE_SECONDS,
    expected_ratio: Optional[str] = None,
    aspect_tolerance: float = ASPECT_TOLERANCE,
    expected_resolution: Optional[str] = None,
    audio_policy: str = AudioPolicy.REPLACE,
) -> VideoTechnicalQC:
    """Measure a video and check it against what was requested.

    Args:
        expected_duration_s: requested duration, compared with a tolerance.
        expected_ratio: requested ratio such as ``"9:16"``, compared with a
            tolerance. Never exact equality.
        expected_resolution: requested resolution label, recorded for comparison.
        audio_policy: what will happen to the generated audio track. Recorded in
            the result so the decision travels with the measurement.

    Returns:
        A :class:`VideoTechnicalQC`. ``approved`` means technically sound; it never
        means publishable.
    """
    result = measure_video(path)
    result.reasons = list(result.reasons)

    if expected_duration_s is not None and result.duration_s is not None:
        delta = abs(result.duration_s - float(expected_duration_s))
        if delta > duration_tolerance_s:
            result.reasons.append(
                f"duration {result.duration_s:.3f}s differs from the requested "
                f"{expected_duration_s}s by {delta:.3f}s, beyond the "
                f"{duration_tolerance_s}s tolerance"
            )

    if expected_ratio:
        wanted = _ratio_to_float(expected_ratio)
        if wanted and result.aspect_ratio:
            deviation = abs(result.aspect_ratio - wanted) / wanted
            if deviation > aspect_tolerance:
                result.reasons.append(
                    f"aspect ratio {result.aspect_ratio} deviates from the "
                    f"requested {expected_ratio} ({wanted}) by "
                    f"{deviation:.4f}, beyond the {aspect_tolerance} tolerance"
                )

    if expected_resolution and result.width and result.height:
        actual_label = resolution_label_for(result.height)
        if actual_label and actual_label != expected_resolution:
            # A note, never a failure. M2.0 already showed a 768P request
            # arriving as 768x1344, so the short edge is what the provider
            # actually controls and the label is a request, not a guarantee.
            result.notes.append(
                f"resolution label: requested {expected_resolution}, short edge "
                f"({min(result.width, result.height)}px) implies {actual_label}"
            )

    if audio_policy not in AudioPolicy.ALL:
        result.reasons.append(
            f"unknown audio policy {audio_policy!r}; expected one of "
            f"{', '.join(AudioPolicy.ALL)}"
        )

    result.approved = not result.reasons
    return result


def _ratio_to_float(ratio: str) -> Optional[float]:
    try:
        if ":" in ratio:
            width, _, height = ratio.partition(":")
            return float(width) / float(height)
        return float(ratio)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


#: Short-edge thresholds for the documented resolution labels. The provider picks
#: the exact dimensions, so the label is inferred from the short edge and treated
#: as a note rather than a guarantee.
RESOLUTION_SHORT_EDGE_BANDS: tuple = (
    (480, "480P"),
    (768, "768P"),
)


def resolution_label_for(short_edge: int) -> Optional[str]:
    """Infer the provider's resolution label from the short edge.

    ``2K`` has no reliable short edge, because a 2K portrait frame is 2560x1440
    while a 2K landscape frame is 2560x1440 as well; only the labels that map
    cleanly onto a short edge are inferred.
    """
    for threshold, label in RESOLUTION_SHORT_EDGE_BANDS:
        if short_edge <= threshold + 64:
            return label
    return None
