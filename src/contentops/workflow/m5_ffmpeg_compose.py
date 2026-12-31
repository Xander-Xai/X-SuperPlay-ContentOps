"""FFmpeg composer for the engine-neutral M5 main chain (Issue #550 T2).

The storyboard already carries every shot's media path, duration, caption and
the narration / subtitle paths. This module turns that single timeline into the
final MP4 without any third-party compositor:

    per-shot clip (still or video -> WxH@fps, exact duration)
      -> concat (+ subtitle burn unless captions are already drawn in frame)
      -> mux narration (and optional BGM/SFX mix)
      -> final/<slug>.mp4

It returns the same attempt identity fields the M5 compose stage already
verifies, so the transaction rollback, final identity and QC binding keep
working unchanged. It never sets ``production_ready`` or ``publish_authorized``
and records only project/repo-relative paths in receipts.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
BT709_FILTER = ("setparams=color_primaries=bt709:color_trc=bt709:"
                "colorspace=bt709:range=tv")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _resolve_media(value: Any, project: Path, repo_root: Path, label: str) -> Path:
    """Resolve a storyboard media path inside the repository; fail closed."""
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        raise ValueError(f"{label} has no usable media path")
    text = value.removeprefix("project://").strip()
    raw = Path(text)
    candidates = [raw] if raw.is_absolute() else [project / raw, repo_root / raw]
    found: List[Path] = []
    root = repo_root.resolve()
    for candidate in candidates:
        try:
            resolved = candidate.resolve(strict=True)
            resolved.relative_to(root)
        except (OSError, ValueError):
            continue
        if resolved.is_file() and resolved not in found:
            found.append(resolved)
    if len(found) != 1:
        raise ValueError(f"{label} media path is missing, unsafe or ambiguous")
    return found[0]


def _escape_filter_path(path: Path) -> str:
    posix = path.resolve().as_posix()
    return posix.replace(":", "\\:")


def _concat_entry(path: Path) -> str:
    text = path.resolve().as_posix().replace("'", "'\\''")
    return f"file '{text}'\n"


def compose_project(
    project: Path,
    *,
    out_name: str,
    repo_root: Path,
    hidden_run: Callable[..., Any],
    blocked_error: type[Exception],
) -> Dict[str, Any]:
    """Compose ``script/storyboard.json`` into ``final/<out_name>.mp4``."""
    project = Path(project).resolve()
    repo_root = Path(repo_root).resolve()
    slug = out_name
    storyboard_path = project / "script" / "storyboard.json"
    blocked: Dict[str, Any] = {"status": "BLOCKED", "composer": "ffmpeg"}

    try:
        storyboard_bytes = storyboard_path.read_bytes()
        storyboard = json.loads(storyboard_bytes.decode("utf-8"))
    except (OSError, ValueError) as exc:
        return {**blocked, "reason": f"storyboard unreadable: {exc}"}
    if not isinstance(storyboard, dict):
        return {**blocked, "reason": "storyboard must be a JSON object"}
    shots = storyboard.get("shots")
    if not isinstance(shots, list) or not shots:
        return {**blocked, "reason": "storyboard has no shots"}
    match = re.fullmatch(r"(\d+)x(\d+)", str(storyboard.get("size") or "1080x1920"))
    width, height = (int(match.group(1)), int(match.group(2))) if match else (1080, 1920)
    fps = 30

    run_id = uuid.uuid4().hex
    work = project / "work" / "ffmpeg-compose" / run_id
    work.mkdir(parents=True, exist_ok=True)

    plan: Dict[str, Any] = {
        "schema": "contentops.ffmpeg-compose-plan/v1",
        "width": width, "height": height, "fps": fps,
        "shots": [], "audio": None, "bgm": None, "sfx": [],
        "subtitle": None, "subtitles_burned": False, "subtitles_track": False,
    }
    clips: List[Path] = []
    total_duration = 0.0
    frames_emitted = 0
    for index, shot in enumerate(shots):
        if not isinstance(shot, dict):
            return {**blocked, "reason": f"storyboard shot {index + 1} is not an object"}
        try:
            duration = float(shot.get("duration", shot.get("duration_s")))
        except (TypeError, ValueError):
            return {**blocked, "reason": f"storyboard shot {index + 1} has no numeric duration"}
        if not math.isfinite(duration) or duration <= 0:
            return {**blocked, "reason": f"storyboard shot {index + 1} has invalid duration"}
        total_duration += duration
        # Frame-exact cumulative allocation. Rounding each shot's own -t down
        # to a whole frame loses up to one frame per shot, so the concat ends
        # before the last narration/subtitle cue and QC refuses the video
        # ("cue ranges exceed the current video"). Cumulative rounding keeps
        # the total at round(total*fps) frames with every shot >= 1 frame.
        target_frames = int(round(total_duration * fps))
        frames = max(1, target_frames - frames_emitted)
        frames_emitted += frames
        clip_duration = frames / fps
        media_value = shot.get("video") or shot.get("image") or shot.get("source")
        try:
            media = _resolve_media(media_value, project, repo_root,
                                   f"storyboard shot {index + 1} visual")
        except ValueError as exc:
            return {**blocked, "reason": str(exc)}
        clip = work / f"shot-{index:03d}.mp4"
        is_still = media.suffix.lower() in IMAGE_SUFFIXES and not shot.get("video")
        if is_still:
            command = [
                "ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", str(fps),
                "-i", str(media),
                "-vf", f"scale={width}:{height}:force_original_aspect_ratio=increase,"
                       f"crop={width}:{height},fps={fps},{BT709_FILTER},format=yuv420p",
                "-frames:v", str(frames), "-an", "-c:v", "libx264", "-preset", "veryfast",
                "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(fps),
                "-movflags", "+faststart", str(clip),
            ]
        else:
            command = [
                "ffmpeg", "-y", "-v", "error", "-i", str(media),
                "-vf", f"scale={width}:{height}:force_original_aspect_ratio=increase,"
                       f"crop={width}:{height},fps={fps},"
                       f"tpad=stop_mode=clone:stop_duration={clip_duration + 0.1:.3f},{BT709_FILTER},"
                       "format=yuv420p",
                "-frames:v", str(frames), "-an", "-c:v", "libx264", "-preset", "veryfast",
                "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(fps),
                "-movflags", "+faststart", str(clip),
            ]
        proc = hidden_run(command, check=False, timeout=900)
        if proc.returncode != 0 or not clip.is_file() or clip.stat().st_size == 0:
            detail = (proc.stderr or proc.stdout or "").strip()[-300:]
            return {**blocked, "reason": f"shot {index + 1} clip render failed: {detail}"}
        clips.append(clip)
        plan["shots"].append({
            "index": index,
            "shot_id": shot.get("shot_id"),
            "media": media.relative_to(repo_root).as_posix(),
            "kind": "still" if is_still else "video",
            "duration_s": round(clip_duration, 3),
            "nominal_duration_s": round(duration, 4),
            "frames": frames,
            "clip_sha256": _sha256(clip),
        })

    listing = work / "concat.txt"
    listing.write_text("".join(_concat_entry(clip) for clip in clips), encoding="utf-8")

    subtitle_path: Optional[Path] = None
    subtitle_value = storyboard.get("subtitle")
    if subtitle_value:
        try:
            subtitle_path = _resolve_media(subtitle_value, project, repo_root, "subtitle")
        except ValueError as exc:
            return {**blocked, "reason": str(exc)}
        plan["subtitle"] = subtitle_path.relative_to(repo_root).as_posix()

    captions_in_frame = bool(storyboard.get("captions_in_frame"))
    burn_subtitles = bool(subtitle_path is not None and not captions_in_frame)
    embed_subtitles = bool(subtitle_path is not None and captions_in_frame)

    video_only = work / "video.mp4"
    concat_command = ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
                      "-i", str(listing)]
    if burn_subtitles:
        concat_command += ["-vf", f"subtitles=filename='{_escape_filter_path(subtitle_path)}'"]
    else:
        concat_command += ["-vf", BT709_FILTER]
    concat_command += ["-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                       "-pix_fmt", "yuv420p", "-r", str(fps), "-movflags", "+faststart",
                       str(video_only)]
    proc = hidden_run(concat_command, check=False, timeout=1800)
    if proc.returncode != 0 or not video_only.is_file():
        detail = (proc.stderr or proc.stdout or "").strip()[-300:]
        return {**blocked, "reason": f"concat failed: {detail}"}

    audio_value = storyboard.get("narration")
    audio_path: Optional[Path] = None
    if audio_value:
        try:
            audio_path = _resolve_media(audio_value, project, repo_root, "narration")
        except ValueError as exc:
            return {**blocked, "reason": str(exc)}
        plan["audio"] = audio_path.relative_to(repo_root).as_posix()

    bgm_path: Optional[Path] = None
    if storyboard.get("bgm"):
        try:
            bgm_path = _resolve_media(storyboard["bgm"], project, repo_root, "bgm")
        except ValueError as exc:
            return {**blocked, "reason": str(exc)}
        plan["bgm"] = {"path": bgm_path.relative_to(repo_root).as_posix(),
                       "volume": storyboard.get("bgm_volume")}
    sfx_rows: List[Dict[str, Any]] = []
    for index, item in enumerate(storyboard.get("sfx") or []):
        if not isinstance(item, dict) or not item.get("file"):
            return {**blocked, "reason": f"sfx placement {index + 1} has no file"}
        try:
            sfx_path = _resolve_media(item["file"], project, repo_root, f"sfx {index + 1}")
        except ValueError as exc:
            return {**blocked, "reason": str(exc)}
        try:
            at = float(item.get("at", 0.0))
            volume = float(item.get("volume", 1.0))
        except (TypeError, ValueError):
            return {**blocked, "reason": f"sfx placement {index + 1} has invalid timing/volume"}
        if not math.isfinite(at) or at < 0 or not math.isfinite(volume) or volume < 0:
            return {**blocked, "reason": f"sfx placement {index + 1} has invalid timing/volume"}
        sfx_rows.append({"path": sfx_path, "at": at, "volume": volume})
        plan["sfx"].append({"path": sfx_path.relative_to(repo_root).as_posix(),
                            "at": at, "volume": volume})

    candidate = work / f"{slug}.mp4"
    mux = ["ffmpeg", "-y", "-v", "error", "-i", str(video_only)]
    maps: List[str] = ["-map", "0:v:0"]
    filters: List[str] = []
    next_index = 1

    if audio_path is not None:
        mux += ["-i", str(audio_path)]
        audio_index = next_index
        next_index += 1
        bgm_index: Optional[int] = None
        if bgm_path is not None:
            mux += ["-stream_loop", "-1", "-i", str(bgm_path)]
            bgm_index = next_index
            next_index += 1
        sfx_indices: List[tuple[int, Dict[str, Any]]] = []
        for row in sfx_rows:
            mux += ["-i", str(row["path"])]
            sfx_indices.append((next_index, row))
            next_index += 1
        if bgm_index is None and not sfx_indices:
            maps += ["-map", f"{audio_index}:a:0"]
        else:
            filters.append(f"[{audio_index}:a]aresample=async=1[narr0]")
            current = "narr0"
            if bgm_index is not None:
                try:
                    bgm_volume = float(storyboard.get("bgm_volume") or 0.25)
                except (TypeError, ValueError):
                    bgm_volume = 0.25
                if not math.isfinite(bgm_volume) or bgm_volume < 0:
                    return {**blocked, "reason": "bgm volume is invalid"}
                filters.append(
                    f"[{bgm_index}:a]volume={bgm_volume:.4f},atrim=0:{total_duration:.3f},"
                    f"asetpts=PTS-STARTPTS[bgm0]")
                filters.append(
                    f"[{current}][bgm0]amix=inputs=2:duration=first:dropout_transition=0:"
                    "normalize=0[mix0]")
                current = "mix0"
            for order, (index, row) in enumerate(sfx_indices):
                delay_ms = int(round(row["at"] * 1000))
                label = f"sfx{order}"
                filters.append(
                    f"[{index}:a]volume={row['volume']:.4f},"
                    f"adelay={delay_ms}:all=1[{label}]")
                filters.append(
                    f"[{current}][{label}]amix=inputs=2:duration=first:"
                    f"dropout_transition=0:normalize=0[mix{order + 1}]")
                current = f"mix{order + 1}"
            maps += ["-map", f"[{current}]"]
    if embed_subtitles and subtitle_path is not None:
        mux += ["-i", str(subtitle_path)]
        maps += ["-map", f"{next_index}:s:0", "-c:s", "mov_text"]
        next_index += 1

    mux += maps
    if filters:
        mux += ["-filter_complex", ";".join(filters)]
    mux += ["-c:v", "copy"]
    if audio_path is not None:
        mux += ["-c:a", "aac", "-b:a", "160k"]
    mux += ["-movflags", "+faststart"]
    if audio_path is not None:
        mux += ["-shortest"]
    mux += [str(candidate)]
    proc = hidden_run(mux, check=False, timeout=1800)
    if proc.returncode != 0 or not candidate.is_file() or candidate.stat().st_size == 0:
        detail = (proc.stderr or proc.stdout or "").strip()[-300:]
        return {**blocked, "reason": f"final mux failed: {detail}"}

    final = project / "final" / f"{slug}.mp4"
    final.parent.mkdir(parents=True, exist_ok=True)
    os.replace(candidate, final)
    output_sha = _sha256(final)

    plan["subtitles_burned"] = burn_subtitles
    plan["subtitles_track"] = embed_subtitles
    plan_bytes = json.dumps(plan, ensure_ascii=False, sort_keys=True,
                            separators=(",", ":")).encode("utf-8")
    attempt = {
        "run_id": run_id,
        "returncode": 0,
        "upstream_output_state": "CURRENT_ATTEMPT_FILE",
        "promotion": "PROMOTED",
        "storyboard_sha256": hashlib.sha256(storyboard_bytes).hexdigest(),
        "render_plan_sha256": hashlib.sha256(plan_bytes).hexdigest(),
        "upstream_video_sha256": output_sha,
        "output_sha256": output_sha,
    }
    result: Dict[str, Any] = {
        "status": "OK",
        "composer": "ffmpeg",
        "engine": "ffmpeg",
        "video": str(final),
        "subtitles_burned": burn_subtitles,
        "subtitles_track": embed_subtitles,
        "compose_attempt": attempt,
        "plan": plan,
    }
    if burn_subtitles and subtitle_path is not None:
        subtitle_sha = _sha256(subtitle_path)
        result["subtitle_burn_evidence"] = {
            "method": "ffmpeg_srt_burn/v1",
            "srt_sha256": subtitle_sha,
            "source_sha256": subtitle_sha,
            "video_sha256": output_sha,
        }
    return result
