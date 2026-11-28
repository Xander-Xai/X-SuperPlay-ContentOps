#!/usr/bin/env python3
"""Render a Huashu Motion film to a continuous H.264 MP4 (formal) or stills animatic.

Two honest render tiers (T09):
- ``--mode formal`` (default): runs ``om check`` then ``om render --workers 1``
  through the pinned local Huashu Motion CLI (Chrome CDP continuous frame-by-frame
  rendering). Using ``--workers 1`` avoids the multi-Chrome Windows CDP pipe
  exhaustion that broke default multi-worker renders in PR #231. Optionally muxes
  narration audio (``--audio``) and writes a verifiable ``render-receipt.json``
  tagged ``CONTINUOUS_VIDEO_CANDIDATE``.
- ``--mode animatic``: stitches ``om still`` PNG snapshots via FFmpeg on their
  true timeline durations. Honestly tagged ``ANIMATIC_PREVIEW_ONLY`` — never
  presented as a formal continuous render.

Both modes always keep ``production_ready: false`` and ``publish_authorized: false``.

Usage:
    python scripts/render_film.py --film <film-dir> --out out.mp4 [--mode formal|animatic] [--fps 24]
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import re
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from process_utils import hidden_run  # noqa: E402

DEFAULT_WIDTH, DEFAULT_HEIGHT = 1080, 1920


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _find_om_cli() -> Optional[Path]:
    sys.path.insert(0, str(ROOT / "src"))
    from contentops.paths import runtime_dir

    candidate = runtime_dir("huashu-motion", ROOT, env_var="CONTENTOPS_HUASHU_MOTION_RUNTIME")
    om = candidate / "cli" / "om.js"
    if om.is_file():
        return om.resolve()
    env = os.environ.get("HUASHU_MOTION_RUNTIME")
    if env and (Path(env) / "cli" / "om.js").is_file():
        return (Path(env) / "cli" / "om.js").resolve()
    return None


def _probe_video(path: Path) -> Dict[str, Any]:
    proc = hidden_run([
        "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path),
    ], timeout=60)
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed on {path.name}: {(proc.stderr or '')[-300:]}")
    info = json.loads(proc.stdout or "{}")
    vstream = next((s for s in info.get("streams") or [] if s.get("codec_type") == "video"), None)
    if not vstream:
        raise RuntimeError(f"no video stream in {path.name}")
    astream = next((s for s in info.get("streams") or [] if s.get("codec_type") == "audio"), None)
    return {
        "codec": vstream.get("codec_name"),
        "width": int(vstream.get("width") or 0),
        "height": int(vstream.get("height") or 0),
        "fps": vstream.get("avg_frame_rate"),
        "nb_frames": int(vstream.get("nb_frames") or 0),
        "duration_s": round(float((info.get("format") or {}).get("duration") or 0.0), 3),
        "has_audio": astream is not None,
        "bytes": path.stat().st_size,
    }


def _film_dimensions(film: Path) -> tuple[int, int]:
    text = (film / "index.html").read_text(encoding="utf-8", errors="replace")
    wm = re.search(r'data-width\s*=\s*["\']?(\d+)', text)
    hm = re.search(r'data-height\s*=\s*["\']?(\d+)', text)
    return (int(wm.group(1)) if wm else DEFAULT_WIDTH, int(hm.group(1)) if hm else DEFAULT_HEIGHT)


def _collect(film: Path) -> List[tuple[float, Path]]:
    frames = []
    for path in glob.glob(str(film / "index-*s.png")):
        m = re.search(r"index-([0-9.]+)s\.png", os.path.basename(path))
        if m:
            frames.append((float(m.group(1)), Path(path)))
    frames.sort(key=lambda item: item[0])
    return frames


def _build_animatic(frames: List[tuple[float, Path]], out: Path, fps: int, width: int, height: int) -> None:
    if len(frames) < 2:
        raise SystemExit("need at least two stills; run `om still <film> --at ...` first")
    times = [t for t, _ in frames]
    lines: List[str] = []
    for i, (t, path) in enumerate(frames):
        dur = (times[i + 1] - t) if i + 1 < len(times) else 0.5
        lines.append(f"file '{path.as_posix()}'")
        lines.append(f"duration {dur:.2f}")
    lines.append(f"file '{frames[-1][1].as_posix()}'")
    lst = out.with_suffix(".concat.txt")
    lst.write_text("\n".join(lines) + "\n", encoding="utf-8")
    cmd = [
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
        "-vf", f"scale={width}:{height}:flags=lanczos,fps={fps},format=yuv420p",
        "-c:v", "libx264", "-crf", "20", "-movflags", "+faststart", str(out),
    ]
    proc = hidden_run(cmd, timeout=300)
    lst.unlink(missing_ok=True)
    if proc.returncode != 0:
        raise SystemExit("ffmpeg failed:\n" + (proc.stderr or "")[-600:])


def _probe_duration_s(media_path: Path) -> float:
    proc = hidden_run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(media_path)],
        timeout=20,
    )
    try:
        return max(0.0, float((proc.stdout or "").strip().splitlines()[-1]))
    except (ValueError, IndexError):
        return 0.0


def _hex_to_ass_bgr(hex_color: str, alpha_hex: str = "00") -> str:
    raw = str(hex_color or "").strip().lstrip("#")
    if len(raw) == 6:
        rr, gg, bb = raw[0:2], raw[2:4], raw[4:6]
        return f"&H{alpha_hex}{bb}{gg}{rr}".upper()
    return f"&H{alpha_hex}FFFFFF"


def _two_pass_loudnorm(video_path: Path, mixed_audio_wav: Path, out_path: Path) -> None:
    """Measure mixed track and run linear two-pass EBU R128 loudnorm (-16 LUFS / -1.5 dBTP) into MP4."""
    p1 = hidden_run(
        ["ffmpeg", "-y", "-i", str(mixed_audio_wav), "-af", "loudnorm=I=-16:TP=-1.5:LRA=7:print_format=json", "-f", "null", "-"],
        timeout=120,
    )
    stderr_txt = p1.stderr or ""
    m = re.search(r"\{\s*\"input_i\"[\s\S]*?\}", stderr_txt)
    af = "loudnorm=I=-16:TP=-1.5:LRA=7,alimiter=limit=0.95"
    if m:
        try:
            stats = json.loads(m.group(0))
            af = (
                f"loudnorm=I=-16:TP=-1.5:LRA=7:linear=true:"
                f"measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
                f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
                f"offset={stats['target_offset']},alimiter=limit=0.95"
            )
        except Exception:  # noqa: BLE001
            pass
    proc = hidden_run(
        [
            "ffmpeg", "-y", "-i", str(video_path), "-i", str(mixed_audio_wav),
            "-af", af, "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
            "-movflags", "+faststart", str(out_path),
        ],
        timeout=300,
    )
    if proc.returncode != 0:
        raise RuntimeError("two-pass loudnorm mux failed: " + (proc.stderr or "")[-400:])


def _mix_audio(video_path: Path, audio_path: Path, out_path: Path, *, bgm_path: Optional[Path] = None, bgm_volume: float = 0.14) -> None:
    dur_s = _probe_duration_s(video_path) or _probe_duration_s(audio_path) or 10.0
    fade_out_st = max(0.2, round(dur_s - 1.2, 2))
    mixed_wav = out_path.with_suffix(".mixed_norm.wav")
    try:
        if bgm_path and bgm_path.is_file():
            # Critical fix: use normalize=0 on amix (otherwise FFmpeg halves levels -> -21.6 LUFS!)
            # Duck subtle BGM cleanly under voice and fade out gently on final 1.2s.
            cmd = [
                "ffmpeg", "-y",
                "-i", str(audio_path),
                "-stream_loop", "-1", "-i", str(bgm_path),
                "-filter_complex",
                f"[0:a]aresample=48000,asplit=2[vo][vo_sc];"
                f"[1:a]aresample=48000,volume={bgm_volume:.3f},afade=t=in:st=0:d=0.6,afade=t=out:st={fade_out_st:.2f}:d=1.2[bg_pre];"
                f"[bg_pre][vo_sc]sidechaincompress=threshold=0.020:ratio=7:attack=20:release=280[bg_duck];"
                f"[vo][bg_duck]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]",
                "-map", "[aout]", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(mixed_wav),
            ]
        else:
            cmd = [
                "ffmpeg", "-y", "-i", str(audio_path),
                "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(mixed_wav),
            ]
        proc = hidden_run(cmd, timeout=240)
        if proc.returncode != 0 or not mixed_wav.is_file():
            raise RuntimeError("audio pre-mix failed: " + (proc.stderr or "")[-400:])
        _two_pass_loudnorm(video_path, mixed_wav, out_path)
    finally:
        mixed_wav.unlink(missing_ok=True)


def _film_palette_colors(film: Optional[Path]) -> Dict[str, str]:
    default = {"bg": "#F8F9FA", "surface": "#FFFFFF", "ink": "#18232B", "accent": "#087FA6"}
    if film is None:
        return default
    plan_p = film / "director-plan.json"
    if not plan_p.is_file():
        return default
    try:
        doc = json.loads(plan_p.read_text(encoding="utf-8")) or {}
        colors = doc.get("colors") or {}
        return {k: str(colors.get(k) or v) for k, v in default.items()}
    except Exception:  # noqa: BLE001
        return default


def _burn_subtitles(
    video_path: Path,
    srt_path: Path,
    out_path: Path,
    *,
    width: int = 1080,
    height: int = 1920,
    film: Optional[Path] = None,
) -> None:
    """Burn crisp DNA-matched UTF-8 subtitles inside the bottom safe zone using opaque light plate."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_srt = out_path.parent / "_burn_subtitles_tmp.srt"
    shutil.copy2(srt_path, tmp_srt)
    portrait = width <= height
    font_size = 10 if portrait else 11
    margin_v = 24 if portrait else 14
    margin_x = 42 if portrait else 64
    palette = _film_palette_colors(film)
    ink_ass = _hex_to_ass_bgr(palette["ink"], "00")
    # Opaque light backing pill on light DNA canvas avoids muddy white/black outlines
    plate_ass = _hex_to_ass_bgr(palette["surface"], "18")
    style = (
        f"FontName=Microsoft YaHei,FontSize={font_size},Bold=1,"
        f"PrimaryColour={ink_ass},OutlineColour={plate_ass},BackColour={plate_ass},"
        f"BorderStyle=3,Outline=4.5,Shadow=0,"
        f"Alignment=2,MarginL={margin_x},MarginR={margin_x},MarginV={margin_v}"
    )
    cmd = [
        "ffmpeg", "-y", "-i", str(video_path),
        "-vf", f"subtitles={tmp_srt.name}:charenc=UTF-8:force_style='{style}'",
        "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-c:a", "copy", "-movflags", "+faststart", str(out_path),
    ]
    try:
        proc = hidden_run(cmd, cwd=str(out_path.parent), timeout=600)
    finally:
        tmp_srt.unlink(missing_ok=True)
    if proc.returncode != 0:
        raise RuntimeError("subtitle burn failed: " + (proc.stderr or "")[-500:])


def _render_single_om(om_cli: Path, film: Path, *, fps: int, workers: int) -> tuple[Path, bool, float]:
    t0 = time.monotonic()
    chk = hidden_run(["node", str(om_cli), "check", str(film), "--json"], cwd=str(om_cli.parents[1]), timeout=300)
    check_ok = chk.returncode == 0
    proc = hidden_run([
        "node", str(om_cli), "render", str(film),
        "--format", "mp4", "--fps", str(fps), "--workers", str(workers), "--silent",
    ], cwd=str(om_cli.parents[1]), timeout=1800)
    elapsed = round(time.monotonic() - t0, 2)
    combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
    if proc.returncode != 0:
        raise RuntimeError(f"om render failed (exit {proc.returncode}): {combined[-800:].strip()}")

    matches = re.findall(r"(?:[A-Za-z]:[\\/]|/)[^\r\n]*?\.mp4", proc.stdout or "", re.IGNORECASE)
    rendered = Path(matches[-1].strip().strip('"')) if matches else None
    if rendered is None or not rendered.is_file():
        out_candidates = sorted((film / "out").glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
        rendered = out_candidates[0] if out_candidates else None
    if rendered is None or not rendered.is_file():
        raise RuntimeError("om render exited 0 but no MP4 output was found")
    return rendered, check_ok, elapsed


def _render_chunked_scenes(om_cli: Path, film: Path, *, fps: int, workers: int, chunk_size: int) -> tuple[Optional[List[Dict[str, Any]]], Optional[Path], float]:
    """Render long multi-scene Director plans in cached scene-group chunks and concat losslessly."""
    plan_path = film / "director-plan.json"
    if not plan_path.is_file():
        return None, None, 0.0
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    scenes = list(plan.get("scenes") or [])
    if len(scenes) <= chunk_size:
        return None, None, 0.0

    from contentops.media.video_director import build_director_plan, compile_huashu_film

    chunks_dir = film / ".chunks"
    chunks_dir.mkdir(parents=True, exist_ok=True)
    chunk_records: List[Dict[str, Any]] = []
    chunk_mp4s: List[Path] = []
    total_elapsed = 0.0
    aspect = str(plan.get("aspect") or ("16:9" if int(plan.get("width") or 0) > int(plan.get("height") or 0) else "9:16"))
    acc = str(plan.get("account_slug") or "x-superplay-1024")

    for idx in range(0, len(scenes), chunk_size):
        grp = scenes[idx: idx + chunk_size]
        grp_sha = hashlib.sha256(json.dumps({"scenes": grp, "fps": fps, "aspect": aspect, "account": acc}, sort_keys=True).encode("utf-8")).hexdigest()[:12]
        c_dir = chunks_dir / f"chunk-{idx // chunk_size + 1:02d}-{grp_sha}"
        cached_mp4 = c_dir / "rendered.mp4"
        if cached_mp4.is_file() and cached_mp4.stat().st_size > 10_000:
            chunk_records.append({"chunk": c_dir.name, "scenes": [s.get("scene_id") for s in grp], "reused": True, "sha256": _sha256(cached_mp4)})
            chunk_mp4s.append(cached_mp4)
            continue
        sub_plan = build_director_plan(root=ROOT, account_slug=acc, title=str(plan.get("title") or "chunk"), aspect=aspect, scenes=grp)
        compile_huashu_film(sub_plan, root=ROOT, out_dir=c_dir)
        rendered, ok_chk, el = _render_single_om(om_cli, c_dir, fps=fps, workers=workers)
        shutil.copy2(rendered, cached_mp4)
        total_elapsed += el
        chunk_records.append({"chunk": c_dir.name, "scenes": [s.get("scene_id") for s in grp], "reused": False, "om_check_passed": ok_chk, "elapsed_s": el, "sha256": _sha256(cached_mp4)})
        chunk_mp4s.append(cached_mp4)

    concat_list = chunks_dir / "concat.txt"
    concat_list.write_text("\n".join(f"file '{p.as_posix()}'" for p in chunk_mp4s) + "\n", encoding="utf-8")
    merged = chunks_dir / "merged-silent.mp4"
    proc = hidden_run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list),
        "-c", "copy", "-movflags", "+faststart", str(merged),
    ], timeout=300)
    if proc.returncode != 0 or not merged.is_file():
        raise RuntimeError("chunk concat failed: " + (proc.stderr or "")[-400:])
    return chunk_records, merged, round(total_elapsed, 2)


def render_formal(
    film: Path,
    out: Path,
    *,
    fps: int = 24,
    workers: int = 1,
    audio: Optional[Path] = None,
    srt: Optional[Path] = None,
    bgm: Optional[Path] = None,
    bgm_volume: float = 0.20,
    chunk_scenes: int = 0,
    auto_sound: bool = True,
) -> Dict[str, Any]:
    om_cli = _find_om_cli()
    if om_cli is None:
        raise RuntimeError("HUASHU_OM_CLI_MISSING: set CONTENTOPS_HUASHU_MOTION_RUNTIME")

    # Auto-detect synced TTS assets inside film directory unless explicitly passed
    if audio is None and (film / "assets" / "voice.wav").is_file():
        audio = film / "assets" / "voice.wav"
    if srt is None and (film / "assets" / "captions.srt").is_file():
        srt = film / "assets" / "captions.srt"

    sound_report: Optional[str] = None
    sound_error: Optional[str] = None
    if auto_sound and bgm is None:
        snd = hidden_run(["node", str(om_cli), "sound", str(film)], cwd=str(om_cli.parents[1]), timeout=120)
        if snd.returncode == 0 and (film / "assets" / "sound.wav").is_file():
            bgm = film / "assets" / "sound.wav"
            sound_report = (snd.stdout or "").strip()[-400:]
        else:
            msg = ((snd.stderr or "") + "\n" + (snd.stdout or "")).strip()
            sound_error = f"exit {snd.returncode}: {msg[-300:]}" if msg else f"exit {snd.returncode}"

    chunks_used = None
    rendered: Optional[Path] = None
    check_ok = True
    elapsed = 0.0
    if chunk_scenes and chunk_scenes > 0:
        chunks_used, rendered, elapsed = _render_chunked_scenes(om_cli, film, fps=fps, workers=workers, chunk_size=chunk_scenes)
    if rendered is None:
        rendered, check_ok, elapsed = _render_single_om(om_cli, film, fps=fps, workers=workers)

    out.parent.mkdir(parents=True, exist_ok=True)
    staged_audio = out.with_suffix(".audio_tmp.mp4")
    if audio and audio.is_file():
        _mix_audio(rendered, audio, staged_audio if (srt and srt.is_file()) else out, bgm_path=bgm, bgm_volume=bgm_volume)
        cur_video = staged_audio if (srt and srt.is_file()) else out
    elif bgm and bgm.is_file():
        shutil.copy2(rendered, staged_audio if (srt and srt.is_file()) else out)
        # No spoken narration, use BGM/SFX as primary audio track
        _mix_audio(rendered, bgm, staged_audio if (srt and srt.is_file()) else out, bgm_path=None)
        cur_video = staged_audio if (srt and srt.is_file()) else out
    else:
        if srt and srt.is_file():
            shutil.copy2(rendered, staged_audio)
            cur_video = staged_audio
        else:
            shutil.copy2(rendered, out)
            cur_video = out

    subtitles_burned = False
    if srt and srt.is_file():
        w, h = _film_dimensions(film)
        _burn_subtitles(cur_video, srt, out, width=w, height=h, film=film)
        subtitles_burned = True
        staged_audio.unlink(missing_ok=True)

    qa_report: Optional[Dict[str, Any]] = None
    qa_proc = hidden_run(["node", str(om_cli), "qa", str(out), "--json"], cwd=str(om_cli.parents[1]), timeout=120)
    if qa_proc.returncode == 0 and (qa_proc.stdout or "").strip():
        try:
            qa_report = json.loads(qa_proc.stdout)
        except Exception:
            qa_report = {"raw": (qa_proc.stdout or "")[-300:]}

    probe = _probe_video(out)
    return {
        "schema": "contentops.film-render/v1",
        "rendered_at": _now(),
        "mode": "formal",
        "render_tier": "CONTINUOUS_VIDEO_CANDIDATE",
        "engine": "huashu-motion-om-render",
        "workers": workers,
        "om_check_passed": check_ok,
        "om_sound": sound_report,
        "om_sound_error": sound_error,
        "om_qa": qa_report,
        "chunked_scenes": chunks_used,
        "audio": audio.name if (audio and audio.is_file()) else None,
        "subtitles_burned": subtitles_burned,
        "srt": srt.name if (srt and subtitles_burned) else None,
        "bgm": bgm.name if (bgm and bgm.is_file()) else None,
        "elapsed_s": elapsed,
        "output": str(out.name),
        "output_sha256": _sha256(out),
        "technical": probe,
        "production_ready": False,
        "publish_authorized": False,
        "human_review": "PENDING_FOUNDER_REVIEW",
    }


def main(argv: Optional[List[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Render Huashu film to continuous MP4 or animatic preview")
    parser.add_argument("--film", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--mode", choices=("formal", "animatic"), default="animatic")
    parser.add_argument("--fps", type=int, default=24)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--audio", type=Path, default=None)
    parser.add_argument("--srt", type=Path, default=None)
    parser.add_argument("--bgm", type=Path, default=None)
    parser.add_argument("--bgm-volume", type=float, default=0.20)
    parser.add_argument("--no-sound", action="store_true", help="disable automatic om sound BGM/SFX generation")
    parser.add_argument("--chunk-scenes", type=int, default=0, help="render in cached N-scene chunks before concat")
    parser.add_argument("--receipt", type=Path, default=None)
    args = parser.parse_args(argv)

    film = args.film.resolve()
    if not (film / "index.html").exists():
        raise SystemExit(f"not a film dir (no index.html): {film}")

    out = args.out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    if args.mode == "formal":
        try:
            receipt = render_formal(
                film, out, fps=args.fps, workers=args.workers,
                audio=args.audio, srt=args.srt, bgm=args.bgm,
                bgm_volume=args.bgm_volume, chunk_scenes=args.chunk_scenes,
                auto_sound=not bool(args.no_sound),
            )
        except Exception as exc:
            print(json.dumps({"state": "BLOCKED", "mode": "formal", "error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
            return 2
    else:
        frames = _collect(film)
        if not frames:
            raise SystemExit(
                f"no index-<t>s.png stills in {film}; sample them first:\n"
                f"  om still {film} --at 0,2,5,8,11"
            )
        w, h = _film_dimensions(film)
        _build_animatic(frames, out, args.fps, w, h)
        probe = _probe_video(out)
        receipt = {
            "schema": "contentops.film-render/v1",
            "rendered_at": _now(),
            "mode": "animatic",
            "render_tier": "ANIMATIC_PREVIEW_ONLY",
            "engine": "om-still-ffmpeg-concat",
            "still_count": len(frames),
            "output": str(out.name),
            "output_sha256": _sha256(out),
            "technical": probe,
            "production_ready": False,
            "publish_authorized": False,
            "note": "Animatic from sampled stills, not a frame-accurate continuous render.",
        }

    receipt_path = args.receipt or out.with_suffix(".render-receipt.json")
    receipt_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
