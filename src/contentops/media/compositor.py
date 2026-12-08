"""Engine-agnostic unified master video compositor.

Concatenates `BeatSpec` / `StoryboardSpec` visual segments in deterministic order
(enforcing >=80% hard cuts and <=250ms transitions reserved strictly for chapter
boundaries), mixes MiniMax narration normalized to `-14 LUFS`, auto-ducks BGM
to `-20 dB` under voice, and layers millisecond-aligned Beat SFX.
"""

from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from contentops.media.audio import measure_audio  # noqa: E402
from process_utils import hidden_run  # noqa: E402

TARGET_VOICE_LUFS = -14.0
TARGET_TRUE_PEAK_DB = -1.5
TARGET_BGM_DUCK_DB = -20.0
MAX_CHAPTER_TRANSITION_S = 0.18
MIN_HARD_CUT_RATIO = 0.80
MIN_DROPOUT_S = 0.35
MAX_DROPOUT_S = 0.45
DEFAULT_DROPOUT_S = 0.40
VIDEO_EXTS = frozenset({".mp4", ".mov", ".webm", ".mkv", ".avi"})
IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".bmp"})
BT709_SETPARAMS = "setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv"
BT709_X264_FLAGS = (
    "-colorspace", "bt709",
    "-color_primaries", "bt709",
    "-color_trc", "bt709",
    "-color_range", "tv",
)
_LOUDNORM_JSON_RE = re.compile(r"\{[^{}]*\"input_i\"[^{}]*\}", re.DOTALL)


def _parse_loudnorm_stats(stderr_text: str) -> Optional[Dict[str, float]]:
    matches = _LOUDNORM_JSON_RE.findall(stderr_text or "")
    if not matches:
        return None
    try:
        raw = json.loads(matches[-1])
    except ValueError:
        return None
    keys = ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")
    parsed: Dict[str, float] = {}
    for k in keys:
        try:
            val = float(raw.get(k))
        except (TypeError, ValueError):
            return None
        if not math.isfinite(val):
            return None
        parsed[k] = val
    return parsed


def two_pass_loudnorm_audio(
    src_audio: Path,
    out_wav: Path,
    *,
    target_lufs: float = TARGET_VOICE_LUFS,
    target_tp: float = TARGET_TRUE_PEAK_DB,
    lra: float = 11.0,
    channels: int = 2,
    sample_rate: int = 48000,
) -> Dict[str, Any]:
    """Normalize speech WAV via FFmpeg two-pass loudnorm to hit `-14.0 ± 0.5 LUFS`."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    def _measure_pass1(in_path: Path) -> Optional[Dict[str, float]]:
        pass1_af = f"loudnorm=I={target_lufs}:TP={target_tp}:LRA={lra}:print_format=json"
        res1 = hidden_run(
            ["ffmpeg", "-y", "-hide_banner", "-nostdin", "-i", str(in_path), "-af", pass1_af, "-f", "null", "-"],
            cwd=str(ROOT),
            timeout=180,
        )
        if res1.returncode != 0:
            raise CompositorError(f"voice loudnorm pass-1 failed: {(res1.stderr or '')[-300:]}")
        return _parse_loudnorm_stats(res1.stderr or "")

    def _run_pass2(in_path: Path, target_path: Path, st: Optional[Dict[str, float]], *, linear_mode: bool) -> None:
        if st is not None:
            af = (
                f"loudnorm=I={target_lufs}:TP={target_tp}:LRA={lra}:"
                f"measured_I={st['input_i']:.2f}:measured_TP={st['input_tp']:.2f}:"
                f"measured_LRA={st['input_lra']:.2f}:measured_thresh={st['input_thresh']:.2f}:"
                f"offset={st['target_offset']:.2f}:linear={'true' if linear_mode else 'false'}:"
                "print_format=summary"
            )
        else:
            af = f"loudnorm=I={target_lufs}:TP={target_tp}:LRA={lra}"
        res2 = hidden_run(
            [
                "ffmpeg", "-y", "-hide_banner", "-nostdin",
                "-i", str(in_path),
                "-af", af,
                "-ar", str(sample_rate), "-ac", str(channels), "-c:a", "pcm_s16le",
                str(target_path),
            ],
            cwd=str(ROOT),
            timeout=180,
        )
        if res2.returncode != 0 or not target_path.is_file():
            raise CompositorError(f"voice loudnorm pass-2 failed: {(res2.stderr or '')[-300:]}")

    stats = _measure_pass1(src_audio)
    _run_pass2(src_audio, out_wav, stats, linear_mode=True)
    measured = measure_audio(out_wav)
    # When raw speech is already near TP=-1.5 dB, loudnorm's first linear pass falls back to dynamic
    # (creating ~3 dB true-peak headroom at ~-15 LUFS). A calibrated linear pass on the intermediate
    # WAV then lands cleanly inside -14.0 ± 0.5 LUFS without clipping.
    if (
        stats is not None
        and measured.integrated_lufs is not None
        and math.isfinite(measured.integrated_lufs)
        and abs(measured.integrated_lufs - target_lufs) > 0.35
    ):
        stats2 = _measure_pass1(out_wav)
        if stats2 is not None:
            tmp_wav = out_wav.with_name(out_wav.stem + ".pass2.wav")
            _run_pass2(out_wav, tmp_wav, stats2, linear_mode=True)
            tmp_wav.replace(out_wav)
            measured = measure_audio(out_wav)

    return {
        "two_pass": stats is not None,
        "measured_pass1": stats,
        "integrated_lufs": measured.integrated_lufs,
        "true_peak_db": measured.true_peak_db,
        "duration_s": measured.duration_s,
    }


def _hex_to_ass_bgr(hex_color: str, fallback: str = "&H001B1818") -> str:
    clean = str(hex_color or "").strip().lstrip("#")
    if len(clean) == 6 and all(c in "0123456789abcdefABCDEF" for c in clean):
        r, g, b = clean[0:2], clean[2:4], clean[4:6]
        return f"&H00{b.upper()}{g.upper()}{r.upper()}"
    return fallback


def _ass_time(ms: int) -> str:
    cs_total = max(0, int(round(ms / 10.0)))
    h, rem = divmod(cs_total, 360000)
    m, rem = divmod(rem, 6000)
    s, cs = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _escape_ffmpeg_filter_path(path: Path) -> str:
    text = path.resolve().as_posix()
    # FFmpeg libass filter expects ':' escaped as '\:' on Windows drive letters
    if len(text) >= 2 and text[1] == ":":
        text = text[0] + r"\:" + text[2:]
    return text.replace("'", r"\'")


def build_word_ass_subtitles(
    word_timestamps_doc: Mapping[str, Any],
    out_ass: Path,
    *,
    primary_hex: str = "#18181B",
    highlight_hex: str = "#157F8B",
    bg_hex: str = "#E9EDEF",
    outline_hex: Optional[str] = None,
    font_name: str = "Microsoft YaHei",
    font_size: int = 46,
    margin_v: int = 370,
    margin_l: int = 64,
    margin_r: int = 160,
    highlights: Sequence[str] = (),
) -> Path:
    """Build a unified word-level ASS subtitle file from MiniMax word_timestamps."""
    import render_hyperframes as rh

    words = list(word_timestamps_doc.get("words") or [])
    duration_ms = int(word_timestamps_doc.get("duration_ms") or 0)
    cues = rh.build_captions_from_words(
        words,
        max_chars=14,
        highlights=highlights,
        duration_ms=duration_ms,
    )

    primary_ass = _hex_to_ass_bgr(primary_hex, "&H001B1818")
    accent_ass = _hex_to_ass_bgr(highlight_hex, "&H008B7F15")
    outline_ass = _hex_to_ass_bgr(outline_hex or bg_hex, "&H00EFECE9")

    header = "\n".join([
        "[Script Info]",
        "ScriptType: v4.00+",
        "PlayResX: 1080",
        "PlayResY: 1920",
        "WrapStyle: 1",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Default,{font_name},{font_size},{primary_ass},{accent_ass},{outline_ass},&H00000000,"
        f"-1,0,0,0,100,100,1,0,1,3,0,2,{margin_l},{margin_r},{margin_v},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ])

    events: List[str] = []
    for cue in cues:
        c_start = int(cue.get("start_ms") or 0)
        c_end = max(c_start + 120, int(cue.get("end_ms") or (c_start + 400)))
        cue_words = list(cue.get("words") or [])
        hl_phrase = str(cue.get("highlight") or "")
        if cue_words:
            # Render karaoke-style progressive color sweep across words using \k + explicit accent for keywords
            parts: List[str] = []
            cursor_ms = c_start
            for w_idx, w in enumerate(cue_words):
                w_txt = str(w.get("word") or "")
                if not w_txt:
                    continue
                w_s = max(cursor_ms, int(w.get("start_ms") or cursor_ms))
                w_e = max(w_s + 20, int(w.get("end_ms") or (w_s + 80)))
                gap_cs = max(0, int(round((w_s - cursor_ms) / 10.0)))
                dur_cs = max(1, int(round((w_e - w_s) / 10.0)))
                cursor_ms = w_e
                is_ascii = w_txt.isascii() and w_txt.isalnum()
                pad_txt = f" {w_txt} " if (is_ascii and w_idx > 0) else (f"{w_txt} " if is_ascii else w_txt)
                is_kw = bool(hl_phrase and w_txt in hl_phrase)
                if gap_cs > 0:
                    parts.append(f"{{\\k{gap_cs}}}")
                if is_kw:
                    parts.append(f"{{\\1c{accent_ass}\\kf{dur_cs}}}{pad_txt}{{\\1c{primary_ass}}}")
                else:
                    parts.append(f"{{\\kf{dur_cs}}}{pad_txt}")
            line_text = "".join(parts).strip()
        else:
            line_text = str(cue.get("text") or "").strip()
        if line_text:
            events.append(f"Dialogue: 0,{_ass_time(c_start)},{_ass_time(c_end)},Default,,0,0,0,,{line_text}")

    out_ass.parent.mkdir(parents=True, exist_ok=True)
    out_ass.write_text(header + "\n" + "\n".join(events) + "\n", encoding="utf-8")
    return out_ass


class CompositorError(RuntimeError):
    """Raised when the master compositor fails to assemble video/audio."""


def _resolve_media_path(raw: Any, project: Path) -> Path:
    text = str(raw or "").strip()
    if not text:
        raise CompositorError("empty media source path")
    if text.startswith("project://"):
        return (project / text.removeprefix("project://")).resolve()
    p = Path(text)
    if p.is_absolute():
        return p
    for base in (project, ROOT):
        cand = (base / p).resolve()
        if cand.is_file():
            return cand
    return (project / p).resolve()


def _normalize_segment(
    src_path: Path,
    duration_s: float,
    out_seg: Path,
    *,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
    bg_hex: str = "#F4F2ED",
) -> Path:
    out_seg.parent.mkdir(parents=True, exist_ok=True)
    dur = max(0.25, float(duration_s))
    ext = src_path.suffix.lower()
    if ext not in VIDEO_EXTS and ext not in IMAGE_EXTS:
        raise CompositorError(f"unsupported segment media extension {ext!r}: {src_path}")
    if not src_path.is_file():
        raise CompositorError(f"segment media file not found: {src_path}")

    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"format=rgb24,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color={bg_hex},"
        f"scale=out_color_matrix=bt709:out_range=tv,"
        f"fps={fps},format=yuv420p,setsar=1,{BT709_SETPARAMS}"
    )
    if ext in IMAGE_EXTS:
        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-nostdin",
            "-loop", "1", "-t", f"{dur:.4f}", "-i", str(src_path),
            "-vf", vf,
            "-c:v", "libx264", "-threads", "4", "-preset", "veryfast", "-crf", "18",
            *BT709_X264_FLAGS,
            "-an", str(out_seg),
        ]
    else:
        src_stats = measure_audio(src_path)
        src_dur = float(src_stats.duration_s or 0.0)
        if src_dur > 0.0 and dur > src_dur and (dur - src_dur) <= 1.5:
            pad_s = (dur - src_dur) + 0.5
            cmd = [
                "ffmpeg", "-y", "-hide_banner", "-nostdin",
                "-i", str(src_path),
                "-t", f"{dur:.4f}",
                "-vf", f"tpad=stop_mode=clone:stop_duration={pad_s:.3f},{vf}",
                "-c:v", "libx264", "-threads", "4", "-preset", "veryfast", "-crf", "18",
                *BT709_X264_FLAGS,
                "-an", str(out_seg),
            ]
        else:
            cmd = [
                "ffmpeg", "-y", "-hide_banner", "-nostdin",
                "-stream_loop", "-1", "-i", str(src_path),
                "-t", f"{dur:.4f}",
                "-vf", vf,
                "-c:v", "libx264", "-threads", "4", "-preset", "veryfast", "-crf", "18",
                *BT709_X264_FLAGS,
                "-an", str(out_seg),
            ]
    proc = hidden_run(cmd, cwd=str(ROOT), timeout=300)
    if proc.returncode != 0 or not out_seg.is_file():
        raise CompositorError(f"failed normalizing segment {src_path}: {(proc.stderr or '')[-400:]}")
    return out_seg


def _concat_with_cuts(
    segments: Sequence[Tuple[Path, float, bool]],
    out_video: Path,
    work_dir: Path,
) -> Dict[str, Any]:
    """Concatenate normalized video segments with hard cuts and <=180ms chapter transitions."""
    if not segments:
        raise CompositorError("no video segments to concatenate")
    if len(segments) == 1:
        seg_path, _dur, _ch = segments[0]
        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-nostdin",
            "-i", str(seg_path), "-c", "copy", str(out_video),
        ]
        proc = hidden_run(cmd, cwd=str(ROOT), timeout=300)
        if proc.returncode != 0 or not out_video.is_file():
            raise CompositorError(f"ffmpeg copy single segment failed: {(proc.stderr or '')[-300:]}")
        return {
            "cuts_total": 0,
            "hard_cuts": 0,
            "chapter_transitions": 0,
            "hard_cut_ratio": 1.0,
        }

    total_cuts = len(segments) - 1
    has_chapter = any(bool(segments[idx + 1][2]) for idx in range(total_cuts))
    # Keep hard cuts dominant (>=80% for long timelines, and allow 1 micro-transition on 3-4 cut chapter boundaries)
    max_xfades = int(total_cuts * (1.0 - MIN_HARD_CUT_RATIO) + 1e-9)
    if has_chapter and total_cuts >= 3 and max_xfades == 0:
        max_xfades = 1
    fade_flags: List[bool] = []
    used_xfades = 0
    for idx in range(total_cuts):
        is_chapter = bool(segments[idx + 1][2])
        if is_chapter and used_xfades < max_xfades:
            fade_flags.append(True)
            used_xfades += 1
        else:
            fade_flags.append(False)

    if used_xfades == 0:
        work_dir.mkdir(parents=True, exist_ok=True)
        concat_list = work_dir / "concat-list.txt"
        lines = [f"file '{seg_path.resolve().as_posix()}'" for seg_path, _d, _c in segments]
        concat_list.write_text("\n".join(lines) + "\n", encoding="utf-8")
        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-nostdin",
            "-f", "concat", "-safe", "0", "-i", str(concat_list),
            "-vf", BT709_SETPARAMS,
            "-c:v", "libx264", "-threads", "2", "-preset", "fast", "-crf", "18",
            "-pix_fmt", "yuv420p", *BT709_X264_FLAGS, "-r", "30", "-an", str(out_video),
        ]
        proc = hidden_run(cmd, cwd=str(ROOT), timeout=600)
        if proc.returncode != 0 or not out_video.is_file():
            raise CompositorError(f"ffmpeg concat failed: {(proc.stderr or '')[-400:]}")
        return {
            "cuts_total": total_cuts,
            "hard_cuts": total_cuts,
            "chapter_transitions": 0,
            "hard_cut_ratio": 1.0,
        }

    # Mixed hard cuts + duration-preserving <=180ms chapter xfade graph
    inputs: List[str] = []
    filter_parts: List[str] = []
    for idx_in, (seg_path, _d, _c) in enumerate(segments):
        inputs.extend(["-i", str(seg_path)])
        filter_parts.append(
            f"[{idx_in}:v]fps=30,format=yuv420p,setsar=1,settb=expr=1/30,setpts=PTS-STARTPTS[vin{idx_in}]"
        )

    prev_label = "[vin0]"
    accumulated_s = float(segments[0][1])
    for i in range(total_cuts):
        next_label = f"[vin{i + 1}]"
        out_label = "[vout]" if i == total_cuts - 1 else f"[vx{i}]"
        if fade_flags[i]:
            pad_label = f"[vpad{i}]"
            filter_parts.append(
                f"{prev_label}tpad=stop_mode=clone:stop_duration={MAX_CHAPTER_TRANSITION_S:.3f},settb=expr=1/30,setpts=PTS-STARTPTS{pad_label}"
            )
            offset = max(0.0, accumulated_s)
            filter_parts.append(
                f"{pad_label}{next_label}xfade=transition=fade:duration={MAX_CHAPTER_TRANSITION_S:.2f}:offset={offset:.4f},settb=expr=1/30{out_label}"
            )
            accumulated_s += float(segments[i + 1][1])
        else:
            filter_parts.append(f"{prev_label}{next_label}concat=n=2:v=1:a=0,settb=expr=1/30,setpts=PTS-STARTPTS{out_label}")
            accumulated_s += float(segments[i + 1][1])
        prev_label = out_label

    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-nostdin",
        *inputs,
        "-filter_complex", ";".join(filter_parts) + f";[vout]{BT709_SETPARAMS}[vfinal]",
        "-map", "[vfinal]",
        "-c:v", "libx264", "-threads", "2", "-preset", "fast", "-crf", "18",
        "-pix_fmt", "yuv420p", *BT709_X264_FLAGS, "-r", "30", "-an", str(out_video),
    ]
    proc = hidden_run(cmd, cwd=str(ROOT), timeout=600)
    if proc.returncode != 0 or not out_video.is_file():
        raise CompositorError(f"ffmpeg chapter-transition concat failed: {(proc.stderr or '')[-400:]}")

    hard_cuts = total_cuts - used_xfades
    return {
        "cuts_total": total_cuts,
        "hard_cuts": hard_cuts,
        "chapter_transitions": used_xfades,
        "hard_cut_ratio": round(hard_cuts / max(1, total_cuts), 4),
    }


def normalize_bgm_dropouts(
    dropouts: Sequence[Mapping[str, Any]],
    *,
    max_duration_s: Optional[float] = None,
) -> List[Tuple[float, float]]:
    """Convert ``dropout_ms`` cues into clamped ``[start_s, end_s]`` intervals (0.35s-0.45s)."""
    spans: List[Tuple[float, float]] = []
    for item in dropouts:
        if not isinstance(item, Mapping):
            continue
        raw_ms = item.get("dropout_ms")
        if raw_ms is None:
            raw_ms = item.get("at_ms")
        if raw_ms is None and item.get("at") is not None:
            raw_ms = float(item["at"]) * 1000.0
        if raw_ms is None:
            continue
        dur_raw = item.get("duration_s")
        if dur_raw is None and item.get("duration_ms") is not None:
            dur_raw = float(item["duration_ms"]) / 1000.0
        dur_s = max(MIN_DROPOUT_S, min(MAX_DROPOUT_S, float(dur_raw if dur_raw is not None else DEFAULT_DROPOUT_S)))
        anchor_s = max(0.0, float(raw_ms) / 1000.0)
        start_s = max(0.0, anchor_s - dur_s) if anchor_s >= dur_s else anchor_s
        end_s = start_s + dur_s
        if max_duration_s is not None and max_duration_s > 0.0 and start_s >= max_duration_s:
            continue
        if max_duration_s is not None and max_duration_s > 0.0:
            end_s = min(end_s, max_duration_s)
        if end_s - start_s >= 0.20:
            spans.append((round(start_s, 4), round(end_s, 4)))
    spans.sort()
    return spans


def build_bgm_dropout_filter(spans: Sequence[Tuple[float, float]]) -> str:
    """Build an FFmpeg per-frame ``volume`` expression smoothly dropping BGM to silence in ``spans``."""
    if not spans:
        return ""
    fade_out_s = 0.045
    fade_in_s = 0.065
    expr = "1"
    for start_s, end_s in reversed(list(spans)):
        fo_end = round(start_s + fade_out_s, 4)
        fi_start = round(max(fo_end, end_s - fade_in_s), 4)
        fo_expr = f"max(0.005,1-(t-{start_s:.4f})/{fade_out_s:.4f})"
        fi_expr = f"max(0.005,min(1,(t-{fi_start:.4f})/{max(0.01, end_s - fi_start):.4f}))"
        inner = (
            f"if(lt(t,{fo_end:.4f}),{fo_expr},"
            f"if(lt(t,{fi_start:.4f}),0.005,{fi_expr}))"
        )
        expr = f"if(between(t,{start_s:.4f},{end_s:.4f}),{inner},{expr})"
    return f"asetnsamples=n=480:p=0,volume='{expr}':eval=frame"


def _master_audio_and_mux(
    *,
    raw_video: Path,
    narration_wav: Path,
    out_mp4: Path,
    work_dir: Path,
    bgm_path: Optional[Path] = None,
    bgm_duck_db: float = TARGET_BGM_DUCK_DB,
    sfx_events: Sequence[Mapping[str, Any]] = (),
    bgm_dropouts: Sequence[Mapping[str, Any]] = (),
    project: Path = ROOT,
    subtitle_ass_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Loudnorm voice to -14 LUFS, duck BGM (-20dB), overlay Beat SFX, and mux final MP4."""
    if not narration_wav.is_file():
        raise CompositorError(f"narration audio missing: {narration_wav}")

    norm_voice = work_dir / "voice-loudnorm.wav"
    loudnorm_meta = two_pass_loudnorm_audio(
        narration_wav,
        norm_voice,
        target_lufs=TARGET_VOICE_LUFS,
        target_tp=TARGET_TRUE_PEAK_DB,
        lra=11.0,
        channels=2,
        sample_rate=48000,
    )
    voice_stats = measure_audio(norm_voice)
    voice_dur_s = float(voice_stats.duration_s or 0.0)

    extra_inputs: List[Path] = []
    filter_parts: List[str] = ["[0:a]aresample=48000,aformat=channel_layouts=stereo[voice_raw]"]

    has_bgm = bool(bgm_path and bgm_path.is_file())
    if has_bgm:
        filter_parts.append("[voice_raw]asplit=2[voice][voice_sc]")
        mix_labels = ["[voice]"]
    else:
        filter_parts.append("[voice_raw]acopy[voice]")
        mix_labels = ["[voice]"]

    valid_sfx: List[Dict[str, Any]] = []
    for ev in sfx_events:
        raw_file = ev.get("file") or ev.get("path")
        if not raw_file:
            continue
        sfx_path = _resolve_media_path(raw_file, project)
        if not sfx_path.is_file():
            continue
        at_ms = int(ev.get("time_ms") if ev.get("time_ms") is not None else round(float(ev.get("at") or 0.0) * 1000))
        if at_ms < 0 or (voice_dur_s > 0 and at_ms >= int(voice_dur_s * 1000)):
            continue
        gain_db = float(ev.get("gain_db", -16.0))
        valid_sfx.append({"path": sfx_path, "time_ms": at_ms, "gain_db": gain_db})

    for idx, ev in enumerate(valid_sfx):
        in_idx = 1 + len(extra_inputs)
        extra_inputs.append(ev["path"])
        t_ms = int(ev["time_ms"])
        delay = f"adelay={t_ms}|{t_ms}," if t_ms > 0 else ""
        lbl = f"[sfx_{idx}]"
        filter_parts.append(
            f"[{in_idx}:a]aresample=48000,aformat=channel_layouts=stereo,{delay}volume={ev['gain_db']:.1f}dB{lbl}"
        )
        mix_labels.append(lbl)

    dropout_spans = normalize_bgm_dropouts(bgm_dropouts, max_duration_s=voice_dur_s or None)
    if has_bgm and bgm_path is not None:
        bgm_idx = 1 + len(extra_inputs)
        extra_inputs.append(bgm_path)
        duck_db = min(-10.0, float(bgm_duck_db))  # default -20.0 dB
        dropout_flt = build_bgm_dropout_filter(dropout_spans)
        dropout_chain = f",{dropout_flt}" if dropout_flt else ""
        filter_parts.append(
            f"[{bgm_idx}:a]aresample=48000,aformat=channel_layouts=stereo,volume={duck_db:.1f}dB{dropout_chain}[bgm_base];"
            f"[bgm_base][voice_sc]sidechaincompress=threshold=0.02:ratio=12:attack=25:release=250:level_sc=1[bgm_ducked]"
        )
        mix_labels.append("[bgm_ducked]")

    if len(mix_labels) == 1:
        filter_parts.append("[voice]alimiter=limit=0.841:level=0[aout]")
    else:
        filter_parts.append(
            f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:normalize=0,"
            f"alimiter=limit=0.841:level=0[aout]"
        )

    mixed_wav = work_dir / "master-audio.wav"
    cmd_audio = ["ffmpeg", "-y", "-hide_banner", "-nostdin", "-i", str(norm_voice)]
    for path in extra_inputs:
        if has_bgm and bgm_path is not None and path == bgm_path:
            cmd_audio.extend(["-stream_loop", "-1", "-i", str(path)])
        else:
            cmd_audio.extend(["-i", str(path)])
    cmd_audio.extend([
        "-filter_complex", ";".join(filter_parts),
        "-map", "[aout]",
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
        str(mixed_wav),
    ])
    res_mix = hidden_run(cmd_audio, cwd=str(ROOT), timeout=300)
    if res_mix.returncode != 0 or not mixed_wav.is_file():
        raise CompositorError(f"audio master mix failed: {(res_mix.stderr or '')[-400:]}")

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    vf_chain: List[str] = [BT709_SETPARAMS]
    if subtitle_ass_path and subtitle_ass_path.is_file():
        ass_escaped = _escape_ffmpeg_filter_path(subtitle_ass_path)
        vf_chain.append(f"ass='{ass_escaped}'")
    vf_args = ["-filter_threads", "1", "-filter_complex_threads", "1", "-vf", ",".join(vf_chain)]
    cmd_mux = [
        "ffmpeg", "-y", "-hide_banner", "-nostdin",
        "-i", str(raw_video),
        "-i", str(mixed_wav),
        "-map", "0:v:0", "-map", "1:a:0",
        *vf_args,
        "-c:v", "libx264", "-threads", "1", "-preset", "fast", "-pix_fmt", "yuv420p",
        *BT709_X264_FLAGS, "-r", "30",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-shortest", str(out_mp4),
    ]
    res_mux = hidden_run(cmd_mux, cwd=str(ROOT), timeout=300)
    if res_mux.returncode != 0 or not out_mp4.is_file():
        raise CompositorError(f"final video/audio mux failed: {(res_mux.stderr or '')[-400:]}")

    final_stats = measure_audio(out_mp4)
    return {
        "voice_lufs": voice_stats.integrated_lufs,
        "voice_true_peak_db": voice_stats.true_peak_db,
        "voice_loudnorm_two_pass": bool(loudnorm_meta.get("two_pass")),
        "final_lufs": final_stats.integrated_lufs,
        "bgm_applied": has_bgm,
        "bgm_duck_db": float(bgm_duck_db) if has_bgm else None,
        "bgm_dropout_count": len(dropout_spans) if has_bgm else 0,
        "sfx_count": len(valid_sfx),
    }


def compose_episode(
    *,
    project: Path,
    storyboard: Mapping[str, Any],
    out_mp4: Path,
    work_dir: Optional[Path] = None,
    routed_clips: Optional[Sequence[Mapping[str, Any]]] = None,
    master_video: Optional[Path] = None,
    sfx_events: Optional[Sequence[Mapping[str, Any]]] = None,
    bgm_dropouts: Optional[Sequence[Mapping[str, Any]]] = None,
    bg_hex: str = "#F4F2ED",
    word_timestamps_path: Optional[Path] = None,
    subtitle_style: Optional[Mapping[str, Any]] = None,
    burn_unified_subtitles: Optional[bool] = None,
) -> Dict[str, Any]:
    """Assemble final episode MP4 from routed clips/storyboard shots + mastered audio."""
    work = work_dir or (project / "work" / "compositor")
    work.mkdir(parents=True, exist_ok=True)

    narration_wav = _resolve_media_path(storyboard.get("narration") or "assets/voice/narration.wav", project)
    bgm_raw = storyboard.get("bgm")
    bgm_path = _resolve_media_path(bgm_raw, project) if bgm_raw else None
    all_sfx = list(sfx_events if sfx_events is not None else (storyboard.get("sfx") or []))
    all_dropouts: List[Mapping[str, Any]] = list(
        bgm_dropouts if bgm_dropouts is not None else (storyboard.get("bgm_dropouts") or [])
    )
    for shot in (storyboard.get("shots") or []):
        if isinstance(shot, Mapping) and shot.get("dropout_ms") is not None:
            all_dropouts.append({
                "dropout_ms": shot["dropout_ms"],
                **({"duration_ms": shot["dropout_duration_ms"]} if shot.get("dropout_duration_ms") is not None else {}),
            })

    raw_video = work / "video-master-silent.mp4"
    cut_stats: Dict[str, Any] = {}
    clip_sources: List[Dict[str, Any]] = []

    if master_video and master_video.is_file():
        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-nostdin",
            "-i", str(master_video),
            "-vf", (
                f"scale=1080:1920:force_original_aspect_ratio=decrease,format=rgb24,"
                f"pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color={bg_hex},"
                f"scale=out_color_matrix=bt709:out_range=tv,fps=30,format=yuv420p,setsar=1,{BT709_SETPARAMS}"
            ),
            "-c:v", "libx264", "-threads", "2", "-preset", "fast", "-crf", "18",
            *BT709_X264_FLAGS, "-an",
            str(raw_video),
        ]
        proc = hidden_run(cmd, cwd=str(ROOT), timeout=600)
        if proc.returncode != 0 or not raw_video.is_file():
            raise CompositorError(f"failed normalizing master_video {master_video}: {(proc.stderr or '')[-400:]}")
        cut_stats = {"cuts_total": 0, "hard_cuts": 0, "chapter_transitions": 0, "hard_cut_ratio": 1.0, "mode": "single_master"}
        clip_sources.append({"source": str(master_video), "engine_id": "hyperframes", "mode": "single_master"})
    else:
        shots = list(storyboard.get("shots") or [])
        if not shots:
            raise CompositorError("storyboard has zero shots and no master_video supplied")
        clip_by_shot: Dict[str, Path] = {}
        engine_by_shot: Dict[str, str] = {}
        chapter_by_shot: Dict[str, bool] = {}
        for item in routed_clips or ():
            pid = str(item.get("beat_id") or item.get("placement_id") or "")
            cp = item.get("clip_path")
            if pid and cp:
                cand = _resolve_media_path(cp, project)
                if cand.is_file():
                    clip_by_shot[pid] = cand
                    engine_by_shot[pid] = str(item.get("engine_id") or "hyperframes")
                    chapter_by_shot[pid] = bool(item.get("chapter_boundary", False))

        segments: List[Tuple[Path, float, bool]] = []
        for idx, shot in enumerate(shots):
            shot_id = str(shot.get("shot_id") or shot.get("placement_id") or f"shot-{idx+1}")
            seg_id = str(shot.get("segment_id") or "")
            lookup_keys = [k for k in (shot_id, str(shot.get("placement_id") or ""), seg_id) if k]
            matched_key = next((k for k in lookup_keys if k in clip_by_shot), "")
            dur_s = float(shot.get("duration") or 0.0)
            if dur_s <= 0.0:
                raise CompositorError(f"shot {shot_id!r} has non-positive duration {dur_s}")
            src_path = clip_by_shot[matched_key] if matched_key else _resolve_media_path(shot.get("source"), project)
            seg_out = work / f"seg-{idx:03d}-{shot_id}.mp4"
            _normalize_segment(src_path, dur_s, seg_out, bg_hex=bg_hex)
            chapter_boundary = bool(shot.get("chapter_boundary", False) or (chapter_by_shot.get(matched_key, False)))
            segments.append((seg_out, dur_s, chapter_boundary))
            clip_sources.append({
                "shot_id": shot_id,
                "engine_id": engine_by_shot.get(matched_key, "storyboard_asset"),
                "source": str(src_path),
                "duration_s": dur_s,
                "chapter_boundary": chapter_boundary,
            })

        cut_stats = _concat_with_cuts(segments, raw_video, work)

    subtitle_ass: Optional[Path] = None
    engines_in_cut = {str(c.get("engine_id") or "") for c in clip_sources}
    should_burn_ass = (
        burn_unified_subtitles
        if burn_unified_subtitles is not None
        else (not (master_video and master_video.is_file()) and len(engines_in_cut - {"hyperframes"}) > 0)
    )
    wt_cand = word_timestamps_path or (project / "assets" / "voice" / "word_timestamps.json")
    if should_burn_ass and wt_cand.is_file():
        try:
            wt_doc = json.loads(wt_cand.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            wt_doc = {}
        if isinstance(wt_doc, dict) and wt_doc.get("words"):
            st = dict(subtitle_style or {})
            subtitle_ass = build_word_ass_subtitles(
                wt_doc,
                work / "unified-word-captions.ass",
                primary_hex=str(st.get("primary") or "#18181B"),
                highlight_hex=str(st.get("highlight") or "#157F8B"),
                bg_hex=bg_hex,
                outline_hex=str(st.get("outline") or bg_hex),
                font_name=str(st.get("font") or "Microsoft YaHei"),
                font_size=int(st.get("size_px") or 46),
                margin_v=int(st.get("margin_v") or 370),
                margin_l=int(st.get("margin_l") or 64),
                margin_r=int(st.get("margin_r") or 160),
                highlights=list(st.get("highlights") or ()),
            )

    audio_stats = _master_audio_and_mux(
        raw_video=raw_video,
        narration_wav=narration_wav,
        out_mp4=out_mp4,
        work_dir=work,
        bgm_path=bgm_path,
        bgm_duck_db=TARGET_BGM_DUCK_DB,
        sfx_events=all_sfx,
        bgm_dropouts=all_dropouts,
        project=project,
        subtitle_ass_path=subtitle_ass,
    )

    return {
        "schema": "contentops.unified-compose/v1",
        "status": "OK",
        "compositor": "unified_ffmpeg_master",
        "video": str(out_mp4),
        "subtitles_burned": bool((master_video and master_video.is_file()) or (subtitle_ass and subtitle_ass.is_file())),
        "subtitle_mode": (
            "unified_word_ass" if (subtitle_ass and subtitle_ass.is_file())
            else ("hyperframes_master" if (master_video and master_video.is_file()) else "hyperframes_per_clip")
        ),
        "cut_stats": cut_stats,
        "audio_stats": audio_stats,
        "clips": clip_sources,
    }
