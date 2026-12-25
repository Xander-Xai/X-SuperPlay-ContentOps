#!/usr/bin/env python3
"""Run upstream Easel's assemble.py for a project, working around its Windows
subtitle-path bug WITHOUT modifying upstream.

Upstream `auto-short-video/scripts/assemble.py` escapes the subtitle path like:

    escaped = str(ass_path).replace("'", "\\\\'").replace(":", "\\\\:")
    _run(["ffmpeg", ..., "-vf", f"subtitles='{escaped}'", ...])

That escapes the drive-letter colon but leaves Windows path separators bare.
ffmpeg's filter parser then eats the backslashes, so
`D:\\Temp\\tmp123\\sub.ass` arrives as `D:Temptmp123sub.ass` and the subtitles
filter aborts:

    [Parsed_subtitles_0] Unable to open D:Temptmp0kbmkti2sub.ass
    [AVFilterGraph] Error initializing filters

Strategy (orchestration only, upstream file untouched):
  1. Run upstream assemble.py with the subtitle field REMOVED from a temp copy
     of the storyboard. Everything upstream does — per-shot composition, padding,
     concat, narration/BGM mixing — runs on the real upstream code path.
  2. Burn the subtitles ourselves in one extra ffmpeg pass. Run ffmpeg in the
     temporary subtitle directory and refer to the fixed relative filename,
     so the filter parser does not have to interpret a Windows absolute path.

The recipe mirrors upstream's own subtitle styling knobs (--sub-font / --sub-size
/ --sub-margin-v default to the same values upstream would have used).
"""

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import sys
import tempfile
import uuid
from contextlib import ExitStack
from fractions import Fraction
from pathlib import Path
from subprocess import TimeoutExpired

from process_utils import hidden_run, python_executable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
from contentops.easel.path_safety import is_linklike as _linklike  # noqa: E402

DEFAULT_SUB_FONT = "Noto Sans CJK SC"


def _upstream_assemble(*, workbench_runtime: bool = False) -> Path:
    """Resolve the production composer or an explicitly verified v0.3 candidate.

    Production stays on ``resolve_easel``. The workbench path is opt-in and
    refuses to run unless the upstream-plus-overlay verifier approves it.
    """
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from contentops.easel.skill_paths import resolve_skill_dir
    if workbench_runtime:
        from resolve_easel import resolve_easel_workbench
        resolved = resolve_easel_workbench()
        if resolved["status"] != "OK":
            raise RuntimeError("Easel workbench runtime is not verified: "
                               + "; ".join(resolved.get("reasons", ["unknown"])))
        easel_dir = Path(resolved["easel_dir"])
        return (resolve_skill_dir(easel_dir, "auto-short-video", layout=resolved.get("layout"))
                / "scripts" / "assemble.py")

    from resolve_easel import resolve_easel
    res = resolve_easel(live=False)
    if res["status"] != "OK":
        raise RuntimeError("Easel runtime not usable: "
                           + "; ".join(res.get("reasons", ["unknown"])))
    return (resolve_skill_dir(Path(res["easel_dir"]), "auto-short-video", layout=res.get("layout"))
            / "scripts" / "assemble.py")


def _subtitle_vf(ass_path: Path) -> str:
    # Forward slashes survive ffmpeg's filter parser; the drive colon must be escaped.
    posix = ass_path.resolve().as_posix()
    return f"subtitles=filename='{posix.replace(':', chr(92) + ':')}'"


def _ms(stamp: str) -> int:
    match = re.fullmatch(r"(\d+):(\d{2}):(\d{2})[,.](\d{1,3})", stamp)
    if not match:
        raise ValueError("invalid subtitle timestamp")
    hours, minutes, seconds = (int(value) for value in match.groups()[:3])
    if minutes >= 60 or seconds >= 60:
        raise ValueError("invalid subtitle timestamp")
    millis = int(match.group(4).ljust(3, "0"))
    return hours * 3600000 + minutes * 60000 + seconds * 1000 + millis


def _caption_srt(shots: list, narration: object, destination: Path, *, env: dict) -> list[float]:
    """Create captions with the same per-shot duration rule as Easel v0.3."""
    if not shots or any(not isinstance(shot, dict) for shot in shots):
        raise ValueError("invalid storyboard shots")
    default_duration = 3.0
    if narration and any(not shot.get("duration") for shot in shots):
        probe = hidden_run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "default=nw=1:nk=1", str(narration)],
                           timeout=120, env=env)
        if probe.returncode != 0:
            raise ValueError("could not read narration duration")
        total = float(probe.stdout.strip())
        if not math.isfinite(total) or total <= 0:
            raise ValueError("invalid narration duration")
        default_duration = max(1.0, total / len(shots))
    elapsed = 0.0
    cues = []
    durations = []

    def timestamp(seconds: float) -> str:
        value = int(seconds * 1000)
        hours, value = divmod(value, 3600000)
        minutes, value = divmod(value, 60000)
        seconds, milliseconds = divmod(value, 1000)
        return f"{hours:02d}:{minutes:02d}:{seconds:02d},{milliseconds:03d}"

    for shot in shots:
        if not isinstance(shot, dict):
            raise ValueError("invalid storyboard shot")
        raw_duration = shot.get("duration")
        if isinstance(raw_duration, bool):
            raise ValueError("invalid shot duration")
        duration = float(raw_duration or default_duration)
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError("invalid shot duration")
        durations.append(duration)
        caption = shot.get("caption") or ""
        if not isinstance(caption, str) or "\x00" in caption:
            raise ValueError("invalid shot caption")
        caption = caption.strip().replace("\r\n", "\n").replace("\r", "\n")
        if caption:
            caption = " ".join(caption.splitlines())
            cues.append(f"{len(cues) + 1}\n{timestamp(elapsed)} --> {timestamp(elapsed + duration)}\n{caption}\n")
        elapsed += duration
    if not cues:
        raise ValueError("no captions to burn")
    destination.write_text("\n".join(cues), encoding="utf-8")
    return durations


def _wrap(text: str, width_px: int, font_size: int) -> str:
    """Break a cue into lines of at most width_px, joined with ASS \\N.

    Measured advance widths (libass, CJK face): a full-width glyph advances
    ~font_size px, a latin glyph ~font_size/2 px (ratio 2.02:1 measured at 54).
    """
    cjk_px = font_size
    lat_px = font_size / 2.0

    def px(s: str) -> float:
        return sum(cjk_px if ord(c) > 0x2E80 else lat_px for c in s)

    lines, cur, cur_px = [], "", 0.0
    for ch in text:
        wpx = cjk_px if ord(ch) > 0x2E80 else lat_px
        if cur and cur_px + wpx > width_px:
            lines.append(cur)
            cur, cur_px = "", 0.0
        cur += ch
        cur_px += wpx
    if cur:
        lines.append(cur)
    return lines


def _fit(text: str, width_px: int, font_size: int, max_lines: int = 2,
         *, strict: bool = False) -> tuple[int, str]:
    """Shrink the font until the cue fits in max_lines. Returns (size, body).

    Uses an inline ASS override so each cue can carry its own size; the style's
    default stays at font_size.
    """
    size = font_size
    floor = min(font_size, max(1, 22, int(font_size * 0.6)))
    while size >= floor:
        lines = _wrap(text, width_px, size)
        if len(lines) <= max_lines:
            return size, "\\N".join(lines)
        size -= 2
    lines = _wrap(text, width_px, floor)
    if strict and len(lines) > max_lines:
        raise ValueError("subtitle cue exceeds the supported display area")
    return floor, "\\N".join(lines[:max_lines])


def _srt_to_ass(srt_path: Path, ass_path: Path, w: int, h: int,
                font: str, font_size: int, margin_v: int, *, strict: bool = False, single_line: bool = False) -> None:
    """Mirror upstream _srt_to_ass styling (bottom-centre, wrapped at 2 lines)."""
    def ts(ms: int) -> str:
        h_, rem = divmod(ms, 3600000)
        m_, rem = divmod(rem, 60000)
        s_, ms_ = divmod(rem, 1000)
        # ASS wants centiseconds (2 digits); libass reads a 3-digit fraction as
        # cs*10, which stretches every cue and makes neighbours overlap.
        return f"{h_}:{m_:02d}:{s_:02d}.{ms_ // 10:02d}"

    cues = []
    blocks = srt_path.read_text(encoding="utf-8-sig").strip().split("\n\n")
    for b in blocks:
        lines = [l.strip() for l in b.splitlines() if l.strip()]
        if len(lines) >= 2 and "-->" in lines[1]:
            idx = lines[0]
            start, _, end = lines[1].partition("-->")
            if single_line and len(lines) != 3:
                raise ValueError("single-line subtitle must have exactly one physical text line")
            text = " ".join(lines[2:])
            if (strict or single_line) and ("{" in text or "}" in text or "\\" in text):
                raise ValueError("subtitle contains unsupported ASS control characters")
            raw_start, raw_end = _ms(start.strip()), _ms(end.strip())
            if single_line and (raw_end <= raw_start or (raw_end // 10) <= (raw_start // 10)
                                or (cues and raw_start < cues[-1][3])):
                raise ValueError("single-line subtitle timestamps overlap or collapse")
            cues.append((ts(raw_start), ts(raw_end), text, raw_end))
        elif strict and lines:
            raise ValueError("subtitle contains an invalid cue")

    if strict and (not cues or any(not text.strip() for _, _, text, _raw_end in cues)):
        raise ValueError("subtitle has no usable text cues")

    # edge-tts emits cues that can overlap by a few hundred ms; clamp so two
    # lines never render stacked on top of each other.
    fixed = []
    for i, (s, e, t, _raw_end) in enumerate(cues):
        start, end = _ms(s), _ms(e)
        if fixed and start < _ms(fixed[-1][1]):
            start = _ms(fixed[-1][1])
        if end <= start:
            if strict:
                raise ValueError("subtitle cue has no visible duration after overlap adjustment")
            end = start + 600
        fixed.append((ts(start), ts(end), t))

    # WrapStyle 2 disables libass auto-wrap, so the wrap width is fully
    # determined here: 86% of frame width leaves a clear side margin.
    width_px = int(w * 0.86)
    body = ""
    for s, e, t in fixed:
        if single_line:
            from contentops.workflow.m5_subtitles_stage import single_line_fits
            if not single_line_fits(t, w, font_size):
                raise ValueError("single-line subtitle exceeds display width; shorten or split cue before rendering")
            size, text = font_size, t
        else:
            size, text = _fit(t, width_px, font_size, strict=strict)
        override = "" if size == font_size else f"{{\\fs{size}}}"
        body += f"Dialogue: 0,{s},{e},D,,0,0,0,,{override}{text}\n"

    head = (
        "[Script Info]\nScriptType: v4.00+\n"
        f"PlayResX: {w}\nPlayResY: {h}\n"
        "ScaledBorderAndShadow: yes\nWrapStyle: 2\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, "
        "ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding\n"
        f"Style: D,{font},{font_size},&H00FFFFFF,&H00FFFFFF,&H00000000,"
        f"&H80000000,0,0,0,0,100,100,0,0,1,{max(2, font_size // 12)},0,2,"
        f"0,0,{margin_v},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, "
        "Effect, Text\n"
    )
    ass_path.write_text(head + body, encoding="utf-8")


# Small AAC encoder padding/export rounding, not permission to lose a music tail.
BGM_TIMELINE_TOLERANCE_SEC = 0.12


def _looped_bgm_span(path: Path, *, env: dict, picture: dict | None = None) -> dict:
    """Check the staged picture and audio spans for an explicitly looping bed.

    This does not claim the audio contains the right music, or that it is
    non-silent, mastered or approved. Never backfill an already-short mix.
    """
    r = {"ok": False, "code": "BGM_TIMELINE_UNVERIFIABLE",
         "tolerance_s": BGM_TIMELINE_TOLERANCE_SEC}
    try:
        probe = hidden_run(
            ["ffprobe", "-v", "error", "-show_entries",
             "stream=index,codec_type,start_time,start_pts,duration,duration_ts,time_base,sample_rate:"
             "stream_disposition=attached_pic,timed_thumbnails",
             "-of", "json", str(path)],
            timeout=30, env=env,
        )
        if probe.returncode != 0 or (probe.stderr or "").strip():
            return r
        streams = json.loads(probe.stdout or "{}")["streams"]
        video = next((s for s in streams if s.get("codec_type") == "video"
                      and not any((s.get("disposition") or {}).get(k) in (1, "1")
                                  for k in ("attached_pic", "timed_thumbnails"))), None)
        audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
        if audio is None:
            return {**r, "code": "BGM_AUDIO_STREAM_MISSING"}
        if video is None:
            return {**r, "code": "BGM_PICTURE_STREAM_MISSING"}

        def seconds(stream, secs, ticks):
            raw = stream.get(secs)
            if raw not in (None, "N/A"):
                return float(raw)
            unit = Fraction(str(stream["time_base"]))
            if unit <= 0:
                raise ValueError("invalid stream time base")
            return float(int(stream[ticks]) * unit)

        if picture is None:
            from contentops.media.video_qc import video_timeline_check, _probe
            picture = video_timeline_check(path, _probe(path))
        if not picture.get("ok"):
            return {**r, "code": "BGM_PICTURE_TIMELINE_UNVERIFIED"}
        start_v, end_v = picture["video_start_s"], picture["video_end_s"]
        start_a = seconds(audio, "start_time", "start_pts")
        duration = seconds(audio, "duration", "duration_ts")
        end_a = start_a + duration
        if (not all(math.isfinite(x) for x in (start_v, end_v, start_a, end_a)) or
                end_a <= start_a or end_v <= start_v):
            return r
        # FFprobe headers cannot establish that samples actually exist near
        # the end. Read the timed decoded frames of the primary audio track.
        actual = hidden_run(
            ["ffprobe", "-v", "error", "-select_streams", str(audio["index"]),
             "-show_frames", "-show_entries", "frame=best_effort_timestamp,pts,nb_samples",
             "-of", "json", str(path)], timeout=300, env=env)
        if actual.returncode or (actual.stderr or "").strip():
            return {**r, "code": "BGM_AUDIO_DECODE_FAILED"}
        unit = Fraction(str(audio["time_base"]))
        rate = int(audio["sample_rate"])
        boundaries = []
        if rate <= 0 or unit <= 0:
            return r
        for frame in json.loads(actual.stdout or "{}").get("frames") or []:
            stamp = int(frame.get("best_effort_timestamp", frame.get("pts")))
            count = int(frame["nb_samples"])
            if count <= 0:
                return r
            begin = Fraction(stamp) * unit
            boundaries.append((begin, begin + Fraction(count, rate)))
        if not boundaries:
            return {**r, "code": "BGM_AUDIO_DECODE_FAILED"}
        # Header edit lists bound AAC priming/padding; use the intersection with
        # actually decoded coverage, never extend a short track from its header.
        start_a = max(start_a, float(min(x[0] for x in boundaries)))
        end_a = min(end_a, float(max(x[1] for x in boundaries)))
        if end_a <= start_a:
            return r
    except (OSError, TimeoutExpired, RuntimeError, KeyError, ValueError, TypeError, AttributeError,
            OverflowError, ZeroDivisionError):
        return r

    head, tail = max(0.0, start_a - start_v), max(0.0, end_v - end_a)
    # Interior discontinuities in an explicitly continuous bed are not
    # intentional silence (actual zero-valued samples have contiguous PTS).
    current = start_a
    gap = 0.0
    for begin, finish in sorted(boundaries):
        begin, finish = float(begin), min(end_a, float(finish))
        gap = max(gap, max(0.0, min(begin, end_v) - max(current, start_v)))
        current = max(current, finish)
    ok = max(head, tail, gap) <= BGM_TIMELINE_TOLERANCE_SEC + 1e-6
    return {**r, "ok": ok, "code": "BGM_AUDIO_SPAN_OK" if ok else "BGM_AUDIO_SPAN_INCOMPLETE",
            "picture_start_s": round(start_v, 6), "picture_end_s": round(end_v, 6),
            "audio_start_s": round(start_a, 6), "audio_end_s": round(end_a, 6),
            "missing_head_s": round(head, 6), "missing_tail_s": round(tail, 6),
            "missing_internal_s": round(gap, 6)}

def _active_mix_effects(storyboard: dict) -> list:
    """Keep only real effects; unrelated author modes retain the pinned route."""
    return [item for item in (storyboard.get("sfx") or [])
            if isinstance(item, dict) and item.get("file")
            and not (type(item.get("volume")) in (int, float) and item["volume"] == 0)]


def _needs_native_tail_mix(storyboard: dict, fixed_v030: bool) -> bool:
    shots = storyboard.get("shots") or []
    return (fixed_v030 and bool(storyboard.get("narration"))
            and any(shot.get("audio_mode") == "native" for shot in shots)
            and all(type(shot.get("duration")) in (int, float)
                    and math.isfinite(shot["duration"]) and shot["duration"] > 0 for shot in shots)
            and bool(storyboard.get("bgm") or _active_mix_effects(storyboard)))


def _declared_audio_span(storyboard: dict) -> bool:
    # Intent only, never called to synthesize a bed. Preserve explicit silence.
    muted = type(storyboard.get("bgm_volume")) in (int, float) and storyboard["bgm_volume"] == 0
    if muted:
        storyboard = {key: value for key, value in storyboard.items() if key != "bgm"}
    return bool(storyboard.get("bgm")) or _needs_native_tail_mix(storyboard, True)


def _native_mix_file(value: str) -> Path:
    item = Path(value)
    path = item if item.is_absolute() else ROOT / item
    if not path.is_file():
        raise ValueError("declared audio input is not available")
    return path.resolve()


def _ffmpeg_mix_graph(inputs: list, graph: list, output: Path, args: list, *, env: dict) -> None:
    process = hidden_run(
        ["ffmpeg", "-nostdin", "-v", "error", "-filter_complex_threads", "1",
         *inputs, "-filter_complex", ";".join(graph), *args, str(output)],
        cwd=str(ROOT), env=env, timeout=900,
    )
    if process.returncode or not output.is_file() or output.stat().st_size <= 0:
        raise ValueError("local FFmpeg audio stage failed")


def _mix_native_tail(base: Path, output: Path, storyboard: dict, *, env: dict) -> dict:
    """Keep Easel's rendered picture and native bed, but mix explicit audio buses.

    Do not run accompaniment as amix's first/duration anchor. Normalize ducking
    inputs without EOF at the cutoff, bound the output to the exact picture
    samples and check its own length. No already-mixed output is silence-padded.
    """
    inspection = _looped_bgm_span(base, env=env)
    if not inspection["ok"]:
        raise ValueError("pinned Easel native picture/bed span could not be verified")
    rate = 48000
    # The candidate's cue origin is zero; keep duration measured from picture,
    # not container/voice. Preserve AAC rounding tolerance at final verification.
    duration = inspection["picture_end_s"] - inspection["picture_start_s"]
    samples = round(duration * rate)
    if samples <= 0:
        raise ValueError("invalid native timeline duration")
    grain = 1024
    normal = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
    # Separate ducking from the final mix. The normalized buffer grain and
    # bounded guard prevent a short key's EOF from cutting the native bed.
    duck_src = f"{normal},asetpts=N/SR/TB,apad,asetnsamples=n={grain}:p=1"
    voice = _native_mix_file(storyboard["narration"])
    ducked = output.with_name("native-ducked.wav")
    _ffmpeg_mix_graph(
        ["-i", str(base), "-i", str(voice)],
        [f"[0:a:0]{duck_src}[native]", f"[1:a:0]{duck_src}[key]",
         "[native][key]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=300,"
         f"atrim=end_sample={samples}[ducked]"],
        ducked, ["-map", "[ducked]", "-t", f"{samples / rate:.9f}",
                 "-c:a", "pcm_f32le"], env=env,
    )
    check = hidden_run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
         "stream=duration_ts,time_base", "-of", "json", str(ducked)],
        env=env, timeout=120,
    )
    if check.returncode:
        raise ValueError("could not read separated native audio")
    try:
        stem = json.loads(check.stdout)["streams"][0]
        precise = Fraction(stem["time_base"]) * int(stem["duration_ts"])
    except (IndexError, KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
        raise ValueError("could not read separated native audio") from exc
    if precise != Fraction(samples, rate):
        raise ValueError("separated native audio does not cover the picture")

    inputs = ["-i", str(base), "-i", str(ducked), "-i", str(voice)]
    graph = [f"[1:a:0]{normal}[native]", f"[2:a:0]{normal},atrim=end_sample={samples}[voice]"]
    mix = ["[native]", "[voice]"]
    if storyboard.get("bgm"):
        i = len(mix) + 1
        bgm = _native_mix_file(storyboard["bgm"])
        volume = float(storyboard.get("bgm_volume") or 0.25)
        if not math.isfinite(volume) or volume < 0:
            raise ValueError("invalid music gain")
        inputs.extend(["-stream_loop", "-1", "-i", str(bgm)])
        graph.append(f"[{i}:a:0]{normal},volume={volume},atrim=end_sample={samples}[music]")
        mix.append("[music]")
    for item in _active_mix_effects(storyboard):
        i = len(mix) + 1
        delay = float(item.get("at") or 0.0)
        volume = float(item.get("volume") if item.get("volume") is not None else 0.9)
        if not math.isfinite(delay) or delay < 0 or not math.isfinite(volume) or volume < 0:
            raise ValueError("invalid sound effect time or gain")
        effect = _native_mix_file(item["file"])
        milliseconds = round(delay * 1000)
        if milliseconds >= samples * 1000 / rate:
            continue  # explicit cue outside the rendered video, as on the pinned route
        inputs.extend(["-i", str(effect)])
        graph.append(f"[{i}:a:0]{normal},volume={volume},adelay={milliseconds}:all=1,"
                     f"atrim=end_sample={samples}[sfx{i}]")
        mix.append(f"[sfx{i}]")
    graph.append(f"{''.join(mix)}amix=inputs={len(mix)}:duration=longest:normalize=0,"
                 f"atrim=end_sample={samples}[mix]")
    _ffmpeg_mix_graph(inputs, graph, output,
                      ["-map", "0:v:0", "-map", "[mix]", "-c:v", "copy", "-c:a", "aac"],
                      env=env)
    return {"mode": "PINNED_NATIVE_BED_LOCAL_MIX", "sample_rate": rate, "samples": samples}




def _render_inputs(storyboard: dict, original: dict, project: Path) -> list[tuple[str, Path, str]]:
    """Fingerprint only the media this existing composer will actually consume.

    File paths are kept in memory; receipts store logical input slots and digests
    rather than absolute host locations. The caller already chose these inputs.
    """
    items: list[tuple[str, object, bool]] = []
    for index, shot in enumerate(storyboard.get("shots") or []):
        field = "video" if shot.get("video") else "image"
        if shot.get(field):
            items.append((f"shot:{index}:{field}", shot[field], False))
    for field in ("narration", "bgm"):
        if storyboard.get(field):
            items.append((field, storyboard[field], False))
    for index, item in enumerate(storyboard.get("sfx") or []):
        if isinstance(item, dict) and item.get("file"):
            items.append((f"sfx:{index}", item["file"], False))
    if original.get("subtitle"):
        items.append(("subtitle", original["subtitle"], True))
    bound = []
    for slot, value, is_subtitle in items:
        if not isinstance(value, str) or not value:
            raise ValueError("invalid declared media input")
        raw = Path(value)
        options = ([raw] if raw.is_absolute() else
                   [project / raw, ROOT / raw] if is_subtitle else [ROOT / raw])
        selected = next((p for p in options if p.is_file()), None)
        if selected is None or _linklike(selected):
            raise ValueError("declared media input missing or linked")
        bound.append((slot, selected, _hash_file(selected)))
    return bound


def _inputs_unchanged(inputs: list[tuple[str, Path, str]]) -> bool:
    try:
        return all(not _linklike(path) and path.is_file() and _hash_file(path) == sha
                   for _, path, sha in inputs)
    except OSError:
        return False


def _promote_render(candidate: Path, final: Path, *, env: dict,
                    require_audio_span: bool = False, measured: dict | None = None,
                    input_identities: list[tuple[str, Path, str]] | None = None) -> dict | None:
    """Decode a newly generated file completely before atomically replacing final."""
    try:
        if (_linklike(candidate) or not candidate.is_file() or not candidate.stat().st_size):
            return {"status": "BLOCKED", "stage": "output_validation", "reason": "composition produced no safe video"}
        graded_sha = _hash_file(candidate)
        decoded = hidden_run(
            ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(candidate),
             "-map", "0:V:0", "-map", "0:a?", "-abort_on", "empty_output_stream",
             "-f", "null", "-"],
            timeout=900, env=env,
        )
        if decoded.returncode != 0:
            return {"status": "BLOCKED", "stage": "output_validation",
                    "reason": "composition video failed full decode"}
        # The shared picture gate also rejects short decoded tracks in otherwise
        # decodable files, before committing a replacement.
        from contentops.media.video_qc import video_timeline_check, _probe
        timeline = video_timeline_check(candidate, _probe(candidate))
        if not timeline["ok"]:
            return {"status": "BLOCKED", "stage": "output_validation",
                    "reason": timeline["code"], "video_timeline": timeline}
        if measured is not None:
            measured["video_timeline"] = timeline
        if require_audio_span:
            span = _looped_bgm_span(candidate, env=env, picture=timeline)
            if measured is not None:
                measured["audio_span"] = span
            if not span["ok"]:
                return {"status": "BLOCKED", "stage": "looped_audio_timeline",
                        "reason": span["code"], "audio_timeline": span}
        if _linklike(candidate) or _hash_file(candidate) != graded_sha:
            return {"status": "BLOCKED", "stage": "output_validation",
                    "reason": "COMPOSE_OUTPUT_CHANGED"}
        if input_identities is not None and not _inputs_unchanged(input_identities):
            return {"status": "BLOCKED", "stage": "output_validation",
                    "reason": "COMPOSE_INPUT_CHANGED"}
    except (OSError, TimeoutExpired, ValueError, RuntimeError, KeyError, TypeError):
        return {"status": "BLOCKED", "stage": "output_validation",
                "reason": "composition video could not be validated"}
    try:
        os.replace(candidate, final)
    except OSError:
        return {"status": "BLOCKED", "stage": "output_promotion",
                "reason": "validated composition could not replace the final video"}
    if measured is not None:
        measured["promoted_video_sha256"] = graded_sha
    return None


def _current_audio_and_rolls(project: Path, board: dict, out_name: str) -> dict | None:
    """Actual composer may not reinterpret the approved cue or audio identity.

    Explicit silent diagnostics can still inspect visual-only sources. They
    never qualify as the canonical spoken production or a platform handoff.
    """
    from contentops.accounts import read_project_config
    from contentops.workflow.m5_transaction import _safe
    from contentops.media.storyboard_adapter import (
        validate_dub_audio_strategy, validate_roll_plan, current_roll_authority,
    )
    from contentops.workflow.m5_media_use_stage import current_project_audio_path, current_support_audio
    config_path=project/"project.yaml"
    config=read_project_config(project) if config_path.exists() or _linklike(config_path) else {}
    validate_dub_audio_strategy(config)
    account=config.get("account_slug") or config.get("account_id")
    source=_safe(project,"script/script.json")
    script=json.loads(source.read_text(encoding="utf-8")) if source.is_file() else None
    typed=board.get("ab_roll_policy")=="CURRENT_EXPLICIT" or any(
        shot.get("roll") or shot.get("motion_mode") for shot in board.get("shots") or [])
    planned=isinstance(script,dict) and validate_roll_plan(script.get("lines") or [],script.get("visual_shots"))
    if not (typed or planned or account or config.get("video_slot")):
        return None  # historical unbound diagnostic adapter
    if any(shot.get("audio_mode") not in (None,"dub") or (shot.get("video") and shot.get("audio_mode")!="dub")
           for shot in board.get("shots") or []):
        raise ValueError("NATIVE_AROLL_UNSUPPORTED")
    if board.get("audio_strategy") not in (None,"DUB_NARRATION"):
        raise ValueError("NATIVE_AROLL_UNSUPPORTED")
    diagnostic=(out_name=="diagnostic" and project.name!=out_name and not any(
        board.get(k) for k in ("narration","subtitle","bgm","sfx"))
        and not any(shot.get("caption") for shot in board.get("shots") or []))
    if (planned or board.get("ab_roll_policy")=="CURRENT_EXPLICIT"):
        if not planned or json.loads(_safe(project,"script/storyboard.json").read_text(encoding="utf-8"))!=board:
            raise ValueError("AB_ROLL_CURRENT_STORYBOARD_CHANGED")
        rolls=current_roll_authority(project,ROOT,script)
        if not rolls:
            raise ValueError("AB_ROLL_CURRENT_STORYBOARD_REQUIRED")
    elif not diagnostic and (typed or config.get("video_slot")):
        raise ValueError("AB_ROLL_CURRENT_STORYBOARD_REQUIRED")
    else:
        rolls=None
    if diagnostic:
        settings=config.get("media_use")
        if isinstance(settings,dict) and settings.get("enabled") is True and any(
                isinstance(row,dict) and row.get("kind") in {"bgm","sfx"} for row in settings.get("requests",[])):
            raise ValueError("CURRENT_SUPPORT_AUDIO_SELECTION_CHANGED")
        return {"scope":"SILENT_DIAGNOSTIC_ONLY","rolls":rolls}
    if not isinstance(account,str) or not isinstance(script,dict):
        raise ValueError("CURRENT_LOCAL_NARRATION_REQUIRED")
    from contentops.accounts import validate_video_identity
    validate_video_identity(project,account,formal=True)
    audio=current_project_audio_path(project,ROOT,board.get("narration"),"assets/voice/narration.wav")
    from contentops.media.asr_local import current_authority
    asr=current_authority(project,script,account)
    # The exact subtitle track must correspond to this same script and cue clock.
    subtitle=current_project_audio_path(project,ROOT,board.get("subtitle"),"assets/captions/default.srt")
    from contentops.workflow.m5_subtitles_stage import current_caption_authority
    captions=current_caption_authority(project,script,_hash_file)
    if captions is not None and board.get("subtitle_policy")!="BILINGUAL_SINGLE_LINE":
        raise ValueError("CURRENT_BILINGUAL_SUBTITLE_POLICY_REQUIRED")
    support=current_support_audio(project,ROOT,config,board)
    return {"scope":"DUB_NARRATION","rolls":rolls,"asr":asr,
            "narration_sha256":_hash_file(audio),"subtitle_sha256":_hash_file(subtitle),
            "captions":captions,"support":support}


def _run_impl(project: Path, out_name: str = "easel", *,
              workbench_runtime: bool = False, candidate_dir: Path | None = None,
              candidate_storyboard: dict | None = None) -> dict:
    project = project.resolve()
    storyboard = project / "script" / "storyboard.json"
    if not storyboard.exists():
        return {"status": "BLOCKED", "reason": f"storyboard missing: {storyboard}"}
    try:
        upstream_assemble = _upstream_assemble(workbench_runtime=workbench_runtime)
    except RuntimeError as e:
        return {"status": "BLOCKED", "reason": str(e)}

    if _linklike(storyboard):
        return {"status": "BLOCKED", "stage": "storyboard", "reason": "storyboard is linked"}
    try:
        source_bytes = storyboard.read_bytes()
        source_digest = hashlib.sha256(source_bytes).hexdigest()
        sb = (candidate_storyboard if candidate_storyboard is not None
              else json.loads(source_bytes.decode("utf-8")))
        if not isinstance(sb, dict):
            raise ValueError("storyboard must be an object")
    except (OSError, UnicodeError, ValueError, TypeError):
        return {"status": "BLOCKED", "stage": "storyboard", "reason": "storyboard is unreadable"}
    authored_board=json.loads(source_bytes.decode("utf-8"))
    from contentops.media.storyboard_adapter import StoryboardContractError
    try:
        audio_authority=_current_audio_and_rolls(project,authored_board,out_name)
    except (OSError, ValueError, RuntimeError, TypeError, KeyError, AttributeError, StoryboardContractError) as exc:
        code=str(exc).split(":",1)[0]
        return {"status":"BLOCKED","stage":"current_audio_timeline",
                "reason":code if re.fullmatch(r"[A-Z][A-Z0-9_]{4,100}",code)
                else "CURRENT_A_B_TIMELINE_OR_AUDIO_UNVERIFIED"}
    # Keep valid Chinese output names but never let an output name escape final/.
    if (not isinstance(out_name, str) or not out_name
            or any(item in out_name for item in ("/", "\\", ":", "\0"))
            or out_name in (".", "..")):
        return {"status": "BLOCKED", "stage": "output_staging", "reason": "invalid output name"}
    sub_rel = sb.get("subtitle")
    has_captions = any(isinstance(shot, dict) and shot.get("caption")
                       for shot in sb.get("shots", []))
    size = sb.get("size") or "1080x1920"
    try:
        w, h = (int(x) for x in str(size).lower().split("x"))
        if w <= 0 or h <= 0:
            raise ValueError("dimensions must be positive")
    except (TypeError, ValueError):
        return {"status": "BLOCKED", "stage": "storyboard",
                "reason": "invalid video size; expected positive WIDTHxHEIGHT"}

    # Upstream requires the output to live under outputs/<topic>/; keep it there,
    # then copy into the project so the project owns its deliverable.
    # The shared resolver supports both v0.2 openclaw and v0.3 builtin layouts.
    easel_dir = upstream_assemble.parents[4]
    output_root = (candidate_dir if candidate_dir is not None else easel_dir) / "outputs"
    topic_out = output_root / project.name
    run_id = uuid.uuid4().hex
    run = {"run_id": run_id, "storyboard_sha256": source_digest,
           "upstream_output_state": "NOT_RUN", "promotion": "NOT_RUN", "intermediate_retained": False}
    if audio_authority is not None:
        run["audio_scope"]=audio_authority["scope"]
        run["audio_timeline_sha256"]=hashlib.sha256(json.dumps(audio_authority,
            sort_keys=True,ensure_ascii=False,separators=(",",":")).encode("utf-8")).hexdigest()
    with tempfile.TemporaryDirectory(dir=candidate_dir) as td, ExitStack() as output_cleanup:
        # Never read the legacy fixed final.mp4, even on exit 0. Each invocation
        # gets an exclusively allocated directory, for both runtime paths and
        # equal project names. Remove only this run's own transient files.
        try:
            if _linklike(output_root) or _linklike(topic_out):
                raise ValueError("upstream output directory is linked")
            topic_out.mkdir(parents=True, exist_ok=True)
            private = Path(output_cleanup.enter_context(tempfile.TemporaryDirectory(
                prefix=f"run-{run_id}-", dir=topic_out)))
            if _linklike(private) or private.resolve().parent != topic_out.resolve():
                raise ValueError("unsafe upstream attempt directory")
            upstream_out = private / "final.mp4"
            if upstream_out.exists() or _linklike(upstream_out):
                raise ValueError("upstream output already exists")
        except (OSError, ValueError):
            return {"status": "BLOCKED", "stage": "upstream_staging",
                    "reason": "UPSTREAM_ATTEMPT_DIRECTORY_UNSAFE", "compose_attempt": run}
        tmp_sb = Path(td) / "storyboard.json"
        # Strip BOTH the explicit subtitle and the per-shot captions: upstream
        # falls back to auto-generating a subtitle from `caption`
        # (assemble.py: `elif any(s.get("caption")...)`), which would re-enter the
        # same broken burn. We do that step ourselves, correctly, below.
        no_sub = dict(sb)
        no_sub.pop("subtitle", None)
        volume = no_sub.get("bgm_volume")
        if type(volume) in (int, float) and volume == 0:
            no_sub.pop("bgm", None)
        no_sub["shots"] = [
            {k: v for k, v in shot.items() if k != "caption"}
            for shot in no_sub.get("shots", [])
        ]
        # Only a reviewed physical recording derivative may enter the pinned
        # composer. Project-local logical paths become host paths in the
        # ephemeral execution plan, never in the authored storyboard/receipt.
        from contentops.media.recording_derivative import verify_selected_shot
        from contentops.media.stock_selection import verify_selected_shot as verify_stock_shot, verify_board as verify_stock_board
        from contentops.media.media_paths import checked_asset_path, is_logical_path
        try:
            if audio_authority and candidate_storyboard is not None:
                # Candidate-path normalization must not change shot order,
                # timing, audio mode, selected media, or canvas settings.
                from contentops.media.media_paths import checked_asset_path
                skip={"narration","bgm","bgm_volume","sfx","subtitle","shots"}
                if ({k:v for k,v in sb.items() if k not in skip}!=
                        {k:v for k,v in authored_board.items() if k not in skip}
                        or len(sb.get("shots",[]))!=len(authored_board.get("shots",[]))):
                    raise ValueError("CURRENT_CANDIDATE_PLAN_CHANGED")
                for index,(authored,rendered) in enumerate(zip(authored_board["shots"],sb["shots"])):
                    if ({k:v for k,v in authored.items() if k not in {"video","image"}}!=
                            {k:v for k,v in rendered.items() if k not in {"video","image"}}):
                        raise ValueError("CURRENT_CANDIDATE_SHOT_CHANGED")
                    # The composer prefers video over image. Comparing only
                    # the authored primary field would permit adding an
                    # unapproved alternative and silently switch media kinds.
                    for key in ("video","image"):
                        if (key in authored)!=(key in rendered):
                            raise ValueError("CURRENT_CANDIDATE_SOURCE_CHANGED")
                        if not authored.get(key):
                            if authored.get(key)!=rendered.get(key):
                                raise ValueError("CURRENT_CANDIDATE_SOURCE_CHANGED")
                            continue
                        actual=checked_asset_path(authored[key],repo_root=ROOT,project_root=project)
                        value=rendered[key]
                        if (value!=authored[key] and (not isinstance(value,str) or not Path(value).is_absolute()
                                                    or Path(value).resolve()!=actual.resolve())):
                            raise ValueError("CURRENT_CANDIDATE_SOURCE_CHANGED")
                        no_sub["shots"][index][key]=str(actual)
            if audio_authority:
                for key in ("narration","bgm","bgm_volume","sfx"):
                    no_sub.pop(key,None)
            if audio_authority and audio_authority["scope"]=="SILENT_DIAGNOSTIC_ONLY":
                sub_rel=None
            if audio_authority and audio_authority["scope"]=="DUB_NARRATION":
                no_sub["narration"]=str(project/"assets/voice/narration.wav")
                sub_rel=str(project/"assets/captions/default.srt")
                # Use the exact verified local audio tracks, not user-supplied
                # absolute paths from an execution or candidate board.
                from contentops.workflow.m5_transaction import _safe
                sfx=[]
                for track in (audio_authority.get("support") or {}).get("tracks",[]):
                    actual=str(_safe(project,track["path"].removeprefix("project://")))
                    if track["kind"]=="bgm":
                        no_sub["bgm"],no_sub["bgm_volume"]=actual,track["volume"]
                    else:
                        sfx.append({"file":actual,"at":track["at"],"volume":track["volume"]})
                if sfx:
                    no_sub["sfx"]=sfx
            contains_stock=verify_stock_board(project,ROOT,authored_board)
            if contains_stock and not sub_rel and has_captions:
                raise ValueError("STOCK_REVIEWED_TIMELINE_CAPTION_TRACK_REQUIRED")
            for authored,rendered in zip(authored_board.get("shots",[]),no_sub["shots"]):
                verify_selected_shot(project,ROOT,authored)
                verify_stock_shot(project,ROOT,authored)
                key = "video" if rendered.get("video") else "image"
                value = rendered.get(key)
                if isinstance(value,str) and is_logical_path(value):
                    actual = checked_asset_path(value,repo_root=ROOT,project_root=project)
                    rendered[key] = str(actual)
                    if key == "video" and rendered.get("image") == value:
                        rendered["image"] = str(actual)
        except (ValueError,OSError,RuntimeError,KeyError,TypeError):
            return {"status":"BLOCKED","stage":"visual_source_review",
                    "reason":"SELECTED_RECORDING_OR_STOCK_UNVERIFIED","compose_attempt":run}
        if candidate_dir is None:
            env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        else:
            # A composer does not need the host's provider keys or sessions.
            names = ("PATH", "SystemRoot", "WINDIR", "COMSPEC", "PATHEXT", "LANG")
            env = {name: os.environ[name] for name in names if name in os.environ}
            env.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8", TEMP=td, TMP=td)
            # v0.3 treats a native-audio shot without an audio stream as a
            # silent shot. Refuse that degradation before invoking upstream.
            for index, shot in enumerate(sb.get("shots", []), start=1):
                if shot.get("audio_mode") != "native":
                    continue
                source = shot.get("video")
                if not source:
                    return {"status": "BLOCKED", "stage": "native_audio",
                            "reason": f"shot {index} requests native audio without video"}
                try:
                    probe = hidden_run(
                        ["ffprobe", "-v", "error", "-select_streams", "a:0",
                         "-show_entries", "stream=index", "-of", "csv=p=0", str(source)],
                        timeout=120, env=env,
                    )
                except (OSError, TimeoutExpired):
                    return {"status": "BLOCKED", "stage": "native_audio",
                            "reason": f"shot {index} native audio could not be inspected"}
                if probe.returncode != 0 or not probe.stdout.strip():
                    return {"status": "BLOCKED", "stage": "native_audio",
                            "reason": f"shot {index} requests native audio but no audio stream was found"}
        try:
            bound = [("storyboard", storyboard, source_digest), *_render_inputs(no_sub, {**sb,"subtitle":sub_rel}, project)]
        except (OSError, ValueError, TypeError, AttributeError):
            return {"status": "BLOCKED", "stage": "input_binding",
                    "reason": "COMPOSE_INPUT_UNVERIFIED", "compose_attempt": run}
        run["input_media"] = [{"slot": slot, "sha256": sha} for slot, _, sha in bound]
        generated_subtitle = None
        if audio_authority is not None and not sub_rel and has_captions:
            return {"status":"BLOCKED","stage":"current_audio_timeline",
                    "reason":"CURRENT_EXPLICIT_CAPTION_TRACK_REQUIRED","compose_attempt":run}
        if not sub_rel and has_captions:
            generated_subtitle = Path(td) / "shot-captions.srt"
            try:
                durations = _caption_srt(sb["shots"], sb.get("narration"), generated_subtitle, env=env)
            except (OSError, TypeError, ValueError, OverflowError) as exc:
                return {"status": "BLOCKED", "reason": f"caption timing invalid: {exc}"}
            for shot, duration in zip(no_sub["shots"], durations):
                shot["duration"] = duration
        remix = _needs_native_tail_mix(
            no_sub, workbench_runtime or _engine_block().get("tag") == "v0.3.0",
        )
        render_plan = ({k: v for k, v in no_sub.items() if k not in
                        {"narration", "bgm", "bgm_volume", "sfx"}} if remix else no_sub)
        plan_bytes = json.dumps(render_plan, ensure_ascii=False).encode("utf-8")
        tmp_sb.write_bytes(plan_bytes)
        run["render_plan_sha256"] = hashlib.sha256(plan_bytes).hexdigest()
        run["upstream_output_state"] = "RUNNING"
        try:
            proc = hidden_run(
                [python_executable(), str(upstream_assemble), "assemble",
                 "--storyboard", str(tmp_sb), "-o", str(upstream_out)],
                cwd=str(ROOT), env=env, timeout=1800,
            )
        except TimeoutExpired:
            run["upstream_output_state"] = "TIMEOUT"
            return {"status": "BLOCKED", "stage": "upstream_assemble",
                    "reason": "upstream composition timed out", "compose_attempt": run}
        except OSError:
            run["upstream_output_state"] = "START_FAILED"
            return {"status": "BLOCKED", "stage": "upstream_assemble",
                    "reason": "upstream composer could not be started", "compose_attempt": run}
        run["returncode"] = proc.returncode
        if proc.returncode != 0:
            run["upstream_output_state"] = "FAILED"
            return {"status": "BLOCKED", "stage": "upstream_assemble",
                    "reason": (proc.stderr or proc.stdout or "")[-800:], "compose_attempt": run}
        try:
            if (_linklike(private) or _linklike(upstream_out)
                    or not upstream_out.is_file() or not upstream_out.stat().st_size
                    or upstream_out.resolve().parent != private.resolve()):
                raise ValueError("missing or unsafe output")
            run["upstream_video_sha256"] = _hash_file(upstream_out)
        except (OSError, ValueError):
            run["upstream_output_state"] = "MISSING_OR_UNSAFE"
            return {"status": "BLOCKED", "stage": "upstream_assemble",
                    "reason": "UPSTREAM_CURRENT_RUN_OUTPUT_REQUIRED", "compose_attempt": run}
        run["upstream_output_state"] = "CURRENT_ATTEMPT_FILE"

        media = upstream_out
        audio_mix = None
        if remix:
            media = Path(td) / "native-mix.mp4"
            try:
                audio_mix = _mix_native_tail(upstream_out, media, no_sub, env=env)
            except (OSError, TimeoutExpired, TypeError, ValueError, OverflowError):
                return {"status": "BLOCKED", "stage": "native_tail_mix",
                        "reason": "separate native audio mix could not be verified", "compose_attempt": run}
        require_audio_span = bool(no_sub.get("bgm")) or remix
        measured = {}
        def promote(staged: Path, final: Path):
            try:
                current_upstream = (not _linklike(upstream_out)
                                    and _hash_file(upstream_out) == run["upstream_video_sha256"])
            except OSError:
                current_upstream = False
            if not current_upstream:
                return {"status": "BLOCKED", "stage": "output_validation",
                        "reason": "UPSTREAM_ATTEMPT_OUTPUT_CHANGED", "compose_attempt": run}
            try:
                current_audio=_current_audio_and_rolls(project,authored_board,out_name)
                if current_audio!=audio_authority:
                    raise ValueError("audio or cue context changed")
            except (OSError, ValueError, RuntimeError, TypeError, KeyError, AttributeError, StoryboardContractError):
                return {"status":"BLOCKED","stage":"current_audio_timeline",
                        "reason":"CURRENT_A_B_TIMELINE_OR_AUDIO_CHANGED","compose_attempt":run}
            refusal = _promote_render(staged, final, env=env, require_audio_span=require_audio_span,
                                      measured=measured, input_identities=bound)
            run["promotion"] = "BLOCKED" if refusal else "PROMOTED"
            run["output_sha256"] = measured.get("promoted_video_sha256")
            if no_sub.get("bgm") and measured.get("audio_span") is not None:
                measured["bgm_timeline"] = measured["audio_span"]
            if audio_mix is not None and measured.get("audio_span") is not None:
                audio_mix["timeline"] = {**measured["audio_span"],
                    "code": measured["audio_span"]["code"].replace("BGM_", "MIX_", 1)}
                measured["audio_mix"] = audio_mix
            if refusal:
                return {**refusal, **{k: v for k, v in measured.items() if k != "audio_span"},
                        "compose_attempt": run}
            return None

        final_dir = (candidate_dir / "final") if candidate_dir is not None else (project / "final")
        out_mp4 = final_dir / f"{out_name}.mp4"
        try:
            if _linklike(final_dir) or _linklike(out_mp4):
                raise OSError("unsafe final path")
            final_dir.mkdir(parents=True, exist_ok=True)
            staging_dir = output_cleanup.enter_context(
                tempfile.TemporaryDirectory(prefix=".compose-", dir=final_dir)
            )
        except OSError:
            return {"status": "BLOCKED", "stage": "output_staging",
                    "reason": "could not create composition staging directory", "compose_attempt": run}
        staged_mp4 = Path(staging_dir) / "candidate.mp4"

        if not sub_rel and not has_captions:
            try:
                shutil.copyfile(media, staged_mp4)
            except OSError:
                return {"status": "BLOCKED", "stage": "output_staging",
                        "reason": "could not stage the composed video", "compose_attempt": run}
            refused = promote(staged_mp4, out_mp4)
            if refused:
                return refused
            return {"status": "OK", "video": str(out_mp4), "subtitles_burned": False,
                    "upstream": str(upstream_assemble), "compose_attempt": run,
                    **{k: v for k, v in measured.items() if k != "audio_span"}}

        # --- our one extra pass: burn subtitles (upstream's step that breaks on Windows)
        if sub_rel:
            raw = Path(sub_rel)
            candidates = [raw] if raw.is_absolute() else [project / raw, ROOT / raw]
            sub_path = next((c for c in candidates if c.is_file()), None)
            if sub_path is None:
                return {"status": "BLOCKED", "reason": "subtitle not found", "compose_attempt": run}
        else:
            sub_path = generated_subtitle

        ass_path = Path(td) / "sub.ass"
        try:
            single_line = sb.get("subtitle_policy") == "BILINGUAL_SINGLE_LINE"
            if single_line and (sub_path.suffix.lower() != ".srt" or not sub_rel):
                raise ValueError("bilingual single-line requires the current explicit M5 SRT")
            if sub_path.suffix.lower() == ".ass":
                # Upstream accepts authored ASS directly. Keep its styles and
                # still use a relative filename for Windows FFmpeg escaping.
                shutil.copyfile(sub_path, ass_path)
            else:
                _srt_to_ass(sub_path, ass_path, w, h, DEFAULT_SUB_FONT,
                            max(1, int(min(w, h) * 0.05)), int(h * 0.07), strict=True, single_line=single_line)
        except (OSError, UnicodeError, ValueError, OverflowError) as exc:
            return {"status": "BLOCKED", "stage": "subtitle_conversion",
                    "reason": f"subtitle conversion failed: {str(exc)[:300]}", "compose_attempt": run}

        try:
            burn = hidden_run(
                ["ffmpeg", "-y", "-i", str(media),
                 "-vf", "subtitles=filename='sub.ass'", "-c:a", "copy", str(staged_mp4)],
                cwd=td, timeout=900, env=env,
            )
        except TimeoutExpired:
            return {"status": "BLOCKED", "stage": "subtitle_burn", "reason": "subtitle burn timed out", "compose_attempt": run}
        except OSError:
            return {"status": "BLOCKED", "stage": "subtitle_burn", "reason": "ffmpeg could not be started", "compose_attempt": run}
        if burn.returncode != 0 or not staged_mp4.exists():
            return {"status": "BLOCKED", "stage": "subtitle_burn",
                    "reason": (burn.stderr or "")[-800:], "compose_attempt": run}

        refused = promote(staged_mp4, out_mp4)
        if refused:
            return refused

    return {
        "status": "OK",
        "video": str(out_mp4),
        "subtitles_burned": True,
        "upstream": str(upstream_assemble),
        "compose_attempt": run,
        **{k: v for k, v in measured.items() if k != "audio_span"},
    }


def _hash_file(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            sha.update(block)
    return sha.hexdigest()


def _candidate_input_path(value: str, project: Path, *, allow_declared_project_asset: bool = False) -> Path:
    if not isinstance(value, str) or not value or "\x00" in value:
        raise ValueError("empty or invalid media path")
    text = value.removeprefix("project://")
    raw = Path(text)
    if ".." in raw.parts:
        raise ValueError("media path contains parent traversal")
    candidates = [raw] if raw.is_absolute() else [project / raw, ROOT / raw]
    found = []
    root = ROOT.resolve()
    project_prefix = project.relative_to(root).parts
    for candidate in candidates:
        try:
            resolved = candidate.resolve(strict=True)
            relative = resolved.relative_to(root)
            same_project = relative.parts[:len(project_prefix)] == project_prefix
            hidden_index = len(project_prefix)
            allowed_hidden = (same_project and len(relative.parts) > hidden_index
                              and relative.parts[hidden_index] == ".media")
            if (len(relative.parts) < 3 or relative.parts[0] != "projects"
                    or (not same_project and not allow_declared_project_asset)
                    or any(part.startswith(".") and not (allowed_hidden and index == hidden_index)
                           for index, part in enumerate(relative.parts))):
                continue
            current = root
            for part in candidate.absolute().relative_to(root).parts:
                current = current / part
                if _linklike(current):
                    raise ValueError("linked media path")
            if resolved.is_file() and resolved not in found:
                found.append(resolved)
        except (OSError, ValueError):
            continue
    if len(found) != 1:
        raise ValueError("media path is missing, unsafe or ambiguous")
    return found[0]


def _candidate_inputs(project: Path) -> tuple[dict, list[dict], str]:
    """Bind candidate media to the existing project asset and rights contracts."""
    sys.path.insert(0, str(ROOT / "src"))
    from contentops.media.rights_gate import RightsError, validate_declared_asset
    from contentops.media.local_assets import is_valid_local_preview_asset

    storyboard_path = project / "script" / "storyboard.json"
    manifest_path = project / "sources" / "assets.json"
    for path in (storyboard_path, storyboard_path.parent, manifest_path, manifest_path.parent):
        if _linklike(path):
            raise ValueError("linked storyboard or asset manifest")
    storyboard_bytes = storyboard_path.read_bytes()
    storyboard = json.loads(storyboard_bytes.decode("utf-8"))
    manifest_bytes = manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes.decode("utf-8"))
    if not isinstance(storyboard, dict) or not isinstance(manifest, dict):
        raise ValueError("storyboard and asset manifest must be objects")
    assets = manifest.get("assets")
    if not isinstance(assets, list):
        raise ValueError("asset manifest is invalid")
    shots = storyboard.get("shots")
    if not isinstance(shots, list) or not shots:
        raise ValueError("storyboard has no shots")
    media_values = []
    for shot in shots:
        if not isinstance(shot, dict):
            raise ValueError("invalid storyboard shot")
        # Older M5 storyboards wrote duration_s only. Easel reads duration,
        # otherwise it silently redistributes timing against the narration.
        duration = shot.get("duration")
        legacy_duration = shot.get("duration_s")
        for value in (duration, legacy_duration):
            if value is not None and (type(value) not in (int, float)
                                      or not math.isfinite(value) or value <= 0):
                raise ValueError("shot duration must be a finite positive number")
        if duration is not None and legacy_duration is not None and abs(duration - legacy_duration) > 0.001:
            raise ValueError("shot duration and duration_s disagree")
        if duration is None and legacy_duration is not None:
            shot["duration"] = legacy_duration
        media_values.append(shot.get("video") or shot.get("image"))
    if storyboard.get("bgm"):
        media_values.append(storyboard["bgm"])
    for item in storyboard.get("sfx") or []:
        if not isinstance(item, dict) or not item.get("file"):
            raise ValueError("sound effect entry has no file")
        media_values.append(item["file"])
    needed_paths = {_candidate_input_path(value, project, allow_declared_project_asset=True)
                    for value in media_values}
    by_path = {}
    for asset in assets:
        if not isinstance(asset, dict) or not asset.get("repo_path"):
            continue
        try:
            path = _candidate_input_path(asset["repo_path"], project, allow_declared_project_asset=True)
        except (OSError, ValueError):
            continue
        if path not in needed_paths:
            continue
        if path in by_path:
            raise ValueError("duplicate asset path")
        by_path[path] = asset
    media_receipt = project / "receipts" / "media-use-stage.json"
    stage_bytes = None
    if media_receipt.is_file() and not _linklike(media_receipt) and not _linklike(media_receipt.parent):
        stage_bytes = media_receipt.read_bytes()
        stage = json.loads(stage_bytes.decode("utf-8"))
        if (not isinstance(stage, dict) or stage.get("schema") != "contentops.m5-media-use/v1"
                or not isinstance(stage.get("results"), list)):
            raise ValueError("media-use stage receipt is invalid")
        for item in stage["results"]:
            if not isinstance(item, dict) or item.get("state") != "IMPORTED":
                continue
            try:
                path = _candidate_input_path(item.get("path"), project)
            except (OSError, ValueError):
                continue
            if path not in needed_paths:
                continue
            if path in by_path:
                raise ValueError("asset path has multiple declarations")
            if item.get("kind") not in {"image", "icon", "logo", "bgm", "sfx"}:
                raise ValueError("media-use kind is invalid")
            receipt = _candidate_input_path(item.get("receipt_ref"), project)
            sidecar = path.with_name(path.name + ".receipt.json")
            if _linklike(sidecar) or not sidecar.is_file():
                raise ValueError("media-use import sidecar is missing or unsafe")
            receipt_bytes = receipt.read_bytes()
            if sidecar.read_bytes() != receipt_bytes:
                raise ValueError("media-use import receipts differ")
            imported = json.loads(receipt_bytes.decode("utf-8"))
            relative = path.relative_to(project).as_posix()
            if (not isinstance(imported, dict) or imported.get("schema") != "contentops.media-import/v1"
                    or imported.get("output_sha256") != item.get("sha256")
                    or imported.get("project_relative_path") != relative
                    or imported.get("imported_kind") != item.get("kind")
                    or imported.get("license") != item.get("license")):
                raise ValueError("media-use import receipt does not match asset")
            by_path[path] = {"id": item.get("id"), "repo_path": str(path),
                             "sha256": item.get("sha256"), "permission": "LICENSED",
                             "license": item.get("license"), "rights": item.get("rights"),
                             "candidate_kind": item.get("kind"),
                             "candidate_receipt": receipt, "candidate_sidecar": sidecar,
                             "candidate_receipt_sha256": hashlib.sha256(receipt_bytes).hexdigest()}
    evidence = []
    evidence.append({"kind": "asset_manifest",
                     "path": manifest_path.relative_to(ROOT.resolve()).as_posix(),
                     "sha256": hashlib.sha256(manifest_bytes).hexdigest()})
    if any("candidate_receipt" in asset for asset in by_path.values()):
        evidence.append({"kind": "media_use_stage_receipt",
                         "path": media_receipt.relative_to(ROOT.resolve()).as_posix(),
                         "sha256": hashlib.sha256(stage_bytes).hexdigest()})

    def resolve_media(value, kind):
        path = _candidate_input_path(value, project, allow_declared_project_asset=True)
        asset = by_path.get(path)
        if asset is None:
            raise ValueError(f"{kind} is not in the project asset manifest")
        recorded_kind = asset.get("candidate_kind")
        if recorded_kind and not (recorded_kind == kind or
                                  (kind == "visual" and recorded_kind in {"image", "icon", "logo"})):
            raise ValueError(f"{kind} does not match the media-use import kind")
        digest = _hash_file(path)
        if digest != asset.get("sha256"):
            raise ValueError(f"{kind} asset digest mismatch")
        preview = is_valid_local_preview_asset(asset, project, ROOT)
        rights = {}
        if not preview:
            if asset.get("permission") not in {"OWNED", "CREATED_BY_OWNER", "LICENSED"}:
                raise ValueError(f"{kind} asset permission is missing")
            try:
                rights = validate_declared_asset(asset, project)
            except RightsError:
                raise ValueError(f"{kind} rights could not be established") from None
            if rights.get("evidence_only") or rights.get("media_use_authorized") is False:
                raise ValueError(f"{kind} is restricted to evidence-only use")
            if rights.get("review_evidence"):
                rights_path = _candidate_input_path(rights["review_evidence"], project)
                rights_digest = _hash_file(rights_path)
                if rights_digest != rights.get("review_evidence_sha256"):
                    raise ValueError(f"{kind} rights review changed")
                evidence.append({"kind": "rights_review", "path": rights_path.relative_to(ROOT.resolve()).as_posix(),
                                 "sha256": rights_digest})
        for key in ("candidate_receipt", "candidate_sidecar"):
            if key in asset:
                receipt_path = asset[key]
                evidence.append({"kind": "media_use_import_receipt",
                                 "path": receipt_path.relative_to(ROOT.resolve()).as_posix(),
                                 "sha256": asset["candidate_receipt_sha256"]})
        evidence.append({"kind": kind, "asset_id": asset.get("id"),
                         "path": path.relative_to(ROOT.resolve()).as_posix(), "sha256": digest,
                         "rights_review_sha256": rights.get("review_evidence_sha256"),
                         "rights_basis": "LOCAL_PREVIEW" if preview else rights.get("license_id")})
        return str(path)

    from contentops.media.recording_derivative import verify_selected_shot
    from contentops.media.stock_selection import verify_selected_shot as verify_stock_shot, verify_board as verify_stock_board
    verify_stock_board(project,ROOT,storyboard)
    for shot in shots:
        verify_selected_shot(project,ROOT,shot)
        verify_stock_shot(project,ROOT,shot)
        # Upstream prefers video when both fields are present.
        media_key = "video" if shot.get("video") else "image"
        shot[media_key] = resolve_media(shot.get(media_key), "visual")
    if storyboard.get("bgm"):
        storyboard["bgm"] = resolve_media(storyboard["bgm"], "bgm")
        volume = storyboard.get("bgm_volume")
        # Easel v0.3 uses `value or 0.25`, which silently makes zero audible.
        # Omit an explicitly muted track while keeping it in the input receipt.
        if type(volume) in (int, float) and volume == 0:
            evidence[-1]["mix_state"] = "MUTED"
            storyboard.pop("bgm")
        elif volume is not None and (type(volume) not in (int, float)
                                     or not math.isfinite(volume) or volume < 0):
            raise ValueError("bgm volume must be a finite nonnegative number")
    audible_sfx = []
    for item in storyboard.get("sfx") or []:
        if not isinstance(item, dict) or not item.get("file"):
            raise ValueError("sound effect entry has no file")
        at = item.get("at")
        if at is not None and (type(at) not in (int, float)
                               or not math.isfinite(at) or at < 0):
            raise ValueError("sound effect time must be a finite nonnegative number")
        item["file"] = resolve_media(item["file"], "sfx")
        volume = item.get("volume")
        if type(volume) in (int, float) and volume == 0:
            evidence[-1]["mix_state"] = "MUTED"
            continue
        if volume is not None and (type(volume) not in (int, float)
                                   or not math.isfinite(volume) or volume < 0):
            raise ValueError("sound effect volume must be a finite nonnegative number")
        audible_sfx.append(item)
    if "sfx" in storyboard:
        storyboard["sfx"] = audible_sfx
    if storyboard.get("narration"):
        audio = _candidate_input_path(storyboard["narration"], project)
        receipt = project / "receipts" / "narration.json"
        if _linklike(receipt) or not receipt.is_file():
            raise ValueError("narration receipt missing or unsafe")
        receipt_bytes = receipt.read_bytes()
        data = json.loads(receipt_bytes.decode("utf-8"))
        digest = _hash_file(audio)
        if (not isinstance(data, dict) or data.get("schema") != "contentops.m5-narration/v1"
                or data.get("sha256") != digest
                or (project / str(data.get("audio") or "")).resolve() != audio):
            raise ValueError("narration does not match its receipt")
        evidence.append({"kind": "narration_receipt",
                         "path": receipt.relative_to(ROOT.resolve()).as_posix(),
                         "sha256": hashlib.sha256(receipt_bytes).hexdigest()})
        storyboard["narration"] = str(audio)
        evidence.append({"kind": "narration", "path": audio.relative_to(ROOT.resolve()).as_posix(),
                         "sha256": digest})
    if storyboard.get("subtitle"):
        subtitle = _candidate_input_path(storyboard["subtitle"], project)
        storyboard["subtitle"] = str(subtitle)
        evidence.append({"kind": "subtitle", "path": subtitle.relative_to(ROOT.resolve()).as_posix(),
                         "sha256": _hash_file(subtitle)})
    return storyboard, evidence, hashlib.sha256(storyboard_bytes).hexdigest()


def _engine_block() -> dict:
    """Identity of the engine that will render, read from the pin registry.

    Attached to every result so a caller writing a receipt does not have to ask
    a second component which engine ran — the answer travels with the output.
    """
    try:
        from contentops.easel import pins

        engine = pins.active()
        return {"engine_id": engine.engine_id, "tag": engine.tag,
                "commit": engine.commit, "tree_sha256": engine.tree_sha256,
                "layout": engine.layout}
    except Exception:  # noqa: BLE001 - never block a render over a receipt field
        return {}


def run(project: Path, out_name: str = "easel", *,
        workbench_runtime: bool = False) -> dict:
    """Use the production adapter or create a separate, receipted candidate run."""
    if not workbench_runtime:
        from contentops.workflow.m5_transaction import production, VideoTransactionError
        if not Path(project).is_dir():
            return {"status": "BLOCKED", "reason": "project missing"}
        try:
            with production(Path(project), slugs=(out_name,)) as transaction:
                result = _run_impl(project, out_name=out_name)
                block = _engine_block()
                if block and isinstance(result, dict):
                    result["easel"] = block
                if result.get("status") != "OK":
                    transaction["failed"] = True
                return result
        except VideoTransactionError as exc:
            return {"status": "BLOCKED", "reason": str(exc)}
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", out_name):
        return {"status": "BLOCKED", "reason": "invalid candidate output name"}
    project = Path(project)
    if not project.is_absolute():
        project = ROOT / project
    projects = ROOT / "projects"
    local_projects = projects / "_local"
    allowed_parent = project.parent in (projects, local_projects)
    if (not allowed_parent or _linklike(projects) or _linklike(project)
            or (project.parent == local_projects and _linklike(local_projects))
            or not project.is_dir() or project.resolve().parent != project.parent.resolve()):
        return {"status": "BLOCKED", "reason": "candidate project must be a non-linked projects or projects/_local child"}
    project = project.resolve()
    for name in ("work", "receipts"):
        directory = project / name
        if _linklike(directory):
            return {"status": "BLOCKED", "reason": f"{name} directory is linked"}
        directory.mkdir(exist_ok=True)
        if not directory.is_dir() or directory.resolve().parent != project:
            return {"status": "BLOCKED", "reason": f"unsafe {name} directory"}
    candidate_root = project / "work" / "easel-v030-candidate"
    if _linklike(candidate_root):
        return {"status": "BLOCKED", "reason": "candidate directory is linked"}
    candidate_root.mkdir(exist_ok=True)
    if not candidate_root.is_dir() or candidate_root.resolve().parent != (project / "work").resolve():
        return {"status": "BLOCKED", "reason": "unsafe candidate directory"}
    run_id = str(uuid.uuid4())
    candidate_dir = candidate_root / run_id
    candidate_dir.mkdir()
    inputs = []
    input_storyboard_digest = None
    overlay_file = ROOT / "runtime" / "easel-workbench-overlay.json"
    candidate_commit, overlay_digest = None, None
    try:
        if _linklike(overlay_file) or _linklike(overlay_file.parent):
            raise ValueError("candidate overlay record is linked")
        overlay_bytes = overlay_file.read_bytes()
        overlay = json.loads(overlay_bytes.decode("utf-8"))
        candidate_commit = (overlay.get("upstream") or {}).get("commit")
        if not isinstance(candidate_commit, str) or not re.fullmatch(r"[0-9a-f]{40}", candidate_commit):
            raise ValueError("candidate commit is invalid")
        overlay_digest = hashlib.sha256(overlay_bytes).hexdigest()
        candidate_storyboard, inputs, input_storyboard_digest = _candidate_inputs(project)
        result = _run_impl(project, out_name=out_name, workbench_runtime=True,
                           candidate_dir=candidate_dir, candidate_storyboard=candidate_storyboard)
        if (_hash_file(project / "script" / "storyboard.json") != input_storyboard_digest
                or any(_hash_file(ROOT / item["path"]) != item["sha256"] for item in inputs)
                or _linklike(overlay_file) or _hash_file(overlay_file) != overlay_digest):
            result = {"status": "BLOCKED", "reason": "candidate input changed during composition"}
    except (OSError, ValueError, TypeError, KeyError) as exc:
        result = {"status": "BLOCKED", "reason": f"candidate inputs invalid: {str(exc)[:300]}"}
    except Exception as exc:  # noqa: BLE001 - preserve a failure receipt
        result = {"status": "BLOCKED", "reason": f"candidate execution failed: {type(exc).__name__}"}
    video = Path(result["video"]) if result.get("video") else None
    digest = None
    expected_video = candidate_dir / "final" / f"{out_name}.mp4"
    if video is not None and (video != expected_video or _linklike(candidate_dir / "final")
                              or _linklike(video)):
        result = {"status": "BLOCKED", "stage": "candidate_output",
                  "reason": "candidate output path is unexpected or linked"}
        video = None
    if video is not None and video.is_file():
        try:
            sha = hashlib.sha256()
            with video.open("rb") as source:
                for block in iter(lambda: source.read(1024 * 1024), b""):
                    sha.update(block)
            digest = sha.hexdigest()
        except OSError:
            result = {"status": "BLOCKED", "reason": "candidate output could not be hashed"}
    if result.get("status") == "OK" and digest is None:
        result = {"status": "BLOCKED", "reason": "candidate output is missing or unsafe"}
    record = {
        "schema": "contentops.easel-candidate-compose/v1",
        "run_id": run_id, "project": project.name,
        "requested_runtime": "easel-v0.3.0-candidate",
        "candidate_commit": candidate_commit,
        "overlay_record_sha256": overlay_digest,
        "storyboard_sha256": input_storyboard_digest,
        "inputs": inputs,
        "status": result.get("status", "BLOCKED"),
        "output": video.relative_to(project).as_posix() if video is not None and digest else None,
        "output_sha256": digest,
        "subtitles_burned": result.get("subtitles_burned"),
        "failure_stage": result.get("stage") if result.get("status") != "OK" else None,
        "failure_reason": result.get("reason") if result.get("status") != "OK" else None,
        "production_ready": False, "publish_authorized": False,
        "human_review": "PENDING", "qc": "NOT_RUN",
    }
    for key in ("video_timeline", "bgm_timeline", "audio_mix", "compose_attempt"):
        if result.get(key) is not None:
            record[key] = result[key]
    receipt = project / "receipts" / f"build-easel-v030-{run_id}.json"
    try:
        with receipt.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(record, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    except OSError:
        return {"status": "BLOCKED", "run_id": run_id,
                "reason": "candidate receipt could not be written",
                "production_ready": False, "publish_authorized": False,
                "human_review": "PENDING"}
    return {**result, "run_id": run_id, "receipt": str(receipt),
            "production_ready": False, "publish_authorized": False,
            "human_review": "PENDING"}


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser()
    p.add_argument("project", help="project dir, e.g. projects/easel-review")
    p.add_argument("--out-name", default="easel", help="final/<name>.mp4")
    p.add_argument("--workbench-runtime", action="store_true",
                   help="use the v0.3 candidate only after upstream+overlay verification")
    args = p.parse_args()
    proj = Path(args.project)
    if not proj.is_absolute():
        proj = ROOT / proj
    res = run(proj, out_name=args.out_name,
              workbench_runtime=args.workbench_runtime)
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res.get("status") == "OK" else 4


if __name__ == "__main__":
    sys.exit(main())
