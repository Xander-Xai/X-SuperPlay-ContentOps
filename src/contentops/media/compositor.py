"""Engine-agnostic unified master video compositor.

Concatenates `BeatSpec` / `StoryboardSpec` visual segments in deterministic order
(enforcing >=80% hard cuts and <=250ms transitions reserved strictly for chapter
boundaries), mixes MiniMax narration normalized to `-14 LUFS`, auto-ducks BGM
to `-20 dB` under voice, and layers millisecond-aligned Beat SFX.
"""

from __future__ import annotations

import json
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
MAX_CHAPTER_TRANSITION_S = 0.25
MIN_HARD_CUT_RATIO = 0.80
VIDEO_EXTS = frozenset({".mp4", ".mov", ".webm", ".mkv", ".avi"})
IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".bmp"})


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
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color={bg_hex},"
        f"fps={fps},format=yuv420p,setsar=1"
    )
    if ext in IMAGE_EXTS:
        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-nostdin",
            "-loop", "1", "-t", f"{dur:.4f}", "-i", str(src_path),
            "-vf", vf,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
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
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                "-an", str(out_seg),
            ]
        else:
            cmd = [
                "ffmpeg", "-y", "-hide_banner", "-nostdin",
                "-stream_loop", "-1", "-i", str(src_path),
                "-t", f"{dur:.4f}",
                "-vf", vf,
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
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
    """Concatenate normalized video segments with >=80% hard cuts and <=250ms chapter fades."""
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
    # Budget at most 20% transitions on explicit chapter boundaries so hard cuts stay >=80%.
    max_xfades = int(total_cuts * (1.0 - MIN_HARD_CUT_RATIO) + 1e-9)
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
        concat_list = work_dir / "concat-list.txt"
        lines = [f"file '{seg_path.resolve().as_posix()}'" for seg_path, _d, _c in segments]
        concat_list.write_text("\n".join(lines) + "\n", encoding="utf-8")
        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-nostdin",
            "-f", "concat", "-safe", "0", "-i", str(concat_list),
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-pix_fmt", "yuv420p", "-r", "30", "-an", str(out_video),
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

    # Mixed hard cuts + capped <=250ms chapter xfade graph
    inputs: List[str] = []
    for seg_path, _d, _c in segments:
        inputs.extend(["-i", str(seg_path)])

    filter_parts: List[str] = []
    prev_label = "[0:v]"
    accumulated_s = float(segments[0][1])
    for i in range(total_cuts):
        next_label = f"[{i + 1}:v]"
        out_label = "[vout]" if i == total_cuts - 1 else f"[vx{i}]"
        if fade_flags[i]:
            offset = max(0.0, accumulated_s - MAX_CHAPTER_TRANSITION_S)
            filter_parts.append(
                f"{prev_label}{next_label}xfade=transition=fade:duration={MAX_CHAPTER_TRANSITION_S:.2f}:offset={offset:.4f}{out_label}"
            )
            accumulated_s = offset + float(segments[i + 1][1])
        else:
            # Tiny 1-frame-safe cut is exact concat or 0.00s xfade equivalent via trim/concat;
            # keep offset exact via concat two-stream filter so durations remain deterministic.
            filter_parts.append(f"{prev_label}{next_label}concat=n=2:v=1:a=0{out_label}")
            accumulated_s += float(segments[i + 1][1])
        prev_label = out_label

    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-nostdin",
        *inputs,
        "-filter_complex", ";".join(filter_parts),
        "-map", "[vout]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p", "-r", "30", "-an", str(out_video),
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


def _master_audio_and_mux(
    *,
    raw_video: Path,
    narration_wav: Path,
    out_mp4: Path,
    work_dir: Path,
    bgm_path: Optional[Path] = None,
    bgm_duck_db: float = TARGET_BGM_DUCK_DB,
    sfx_events: Sequence[Mapping[str, Any]] = (),
    project: Path = ROOT,
) -> Dict[str, Any]:
    """Loudnorm voice to -14 LUFS, duck BGM (-20dB), overlay Beat SFX, and mux final MP4."""
    if not narration_wav.is_file():
        raise CompositorError(f"narration audio missing: {narration_wav}")

    norm_voice = work_dir / "voice-loudnorm.wav"
    res_norm = hidden_run(
        [
            "ffmpeg", "-y", "-hide_banner", "-nostdin",
            "-i", str(narration_wav),
            "-af", f"loudnorm=I={TARGET_VOICE_LUFS}:TP={TARGET_TRUE_PEAK_DB}:LRA=11",
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            str(norm_voice),
        ],
        cwd=str(ROOT),
        timeout=180,
    )
    if res_norm.returncode != 0 or not norm_voice.is_file():
        raise CompositorError(f"voice loudnorm failed: {(res_norm.stderr or '')[-300:]}")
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

    if has_bgm and bgm_path is not None:
        bgm_idx = 1 + len(extra_inputs)
        extra_inputs.append(bgm_path)
        duck_db = min(-10.0, float(bgm_duck_db))  # default -20.0 dB
        filter_parts.append(
            f"[{bgm_idx}:a]aresample=48000,aformat=channel_layouts=stereo,volume={duck_db:.1f}dB[bgm_base];"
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
    cmd_mux = [
        "ffmpeg", "-y", "-hide_banner", "-nostdin",
        "-i", str(raw_video),
        "-i", str(mixed_wav),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30",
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
        "final_lufs": final_stats.integrated_lufs,
        "bgm_applied": has_bgm,
        "bgm_duck_db": float(bgm_duck_db) if has_bgm else None,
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
    bg_hex: str = "#F4F2ED",
) -> Dict[str, Any]:
    """Assemble final episode MP4 from routed clips/storyboard shots + mastered audio."""
    work = work_dir or (project / "work" / "compositor")
    work.mkdir(parents=True, exist_ok=True)

    narration_wav = _resolve_media_path(storyboard.get("narration") or "assets/voice/narration.wav", project)
    bgm_raw = storyboard.get("bgm")
    bgm_path = _resolve_media_path(bgm_raw, project) if bgm_raw else None
    all_sfx = list(sfx_events if sfx_events is not None else (storyboard.get("sfx") or []))

    raw_video = work / "video-master-silent.mp4"
    cut_stats: Dict[str, Any] = {}
    clip_sources: List[Dict[str, Any]] = []

    if master_video and master_video.is_file():
        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-nostdin",
            "-i", str(master_video),
            "-vf", f"scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color={bg_hex},fps=30,format=yuv420p,setsar=1",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-an",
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

    audio_stats = _master_audio_and_mux(
        raw_video=raw_video,
        narration_wav=narration_wav,
        out_mp4=out_mp4,
        work_dir=work,
        bgm_path=bgm_path,
        bgm_duck_db=TARGET_BGM_DUCK_DB,
        sfx_events=all_sfx,
        project=project,
    )

    return {
        "schema": "contentops.unified-compose/v1",
        "status": "OK",
        "compositor": "unified_ffmpeg_master",
        "video": str(out_mp4),
        "subtitles_burned": bool(master_video and master_video.is_file()),
        "cut_stats": cut_stats,
        "audio_stats": audio_stats,
        "clips": clip_sources,
    }
