#!/usr/bin/env python3
"""Cloud multimodal reference video analyzer (`scripts/analyze_reference.py`).

Extracts lightweight CPU telemetry (FFmpeg scene-change cuts, shot stats,
timestamped compact contact sheet, and subtitle timeline) and calls a cloud
multimodal endpoint (Gemini / Hydrogen / OpenAI compatible; or `--mock-vision`
for offline CI tests) to emit a validated `presets/styles/<name>.json` StyleSpec.

Usage:
    python scripts/analyze_reference.py <local_video_or_url> --out presets/styles/<name>.json
    python scripts/analyze_reference.py path/to/video.mp4 --out presets/styles/demo.json --mock-vision
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "scripts", ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.media.credentials import load_local_env_file  # noqa: E402
from contentops.media.style_preset import (  # noqa: E402
    STYLE_PRESET_SCHEMA,
    load_style_preset,
    validate_style_preset,
)
from process_utils import hidden_run, python_executable  # noqa: E402

SCENE_PTS_RE = re.compile(r"pts_time:([\d.]+)")
SRT_TIME_RE = re.compile(
    r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})"
)
VTT_TIME_RE = re.compile(
    r"(?:(\d{1,2}):)?(\d{2}):(\d{2})\.(\d{1,3})\s*-->\s*(?:(\d{1,2}):)?(\d{2}):(\d{2})\.(\d{1,3})"
)
VIDEO_EXTS = frozenset({".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"})


class AnalyzeReferenceError(RuntimeError):
    """Fail-closed error during reference acquisition, preprocessing, or vision analysis."""


def _is_url(value: str) -> bool:
    low = str(value or "").strip().lower()
    return low.startswith("http://") or low.startswith("https://")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _yt_dlp_command() -> List[str]:
    exe = shutil.which("yt-dlp")
    if exe:
        return [exe]
    probe = hidden_run([python_executable(), "-c", "import yt_dlp; print(yt_dlp.__file__)"], timeout=15)
    if probe.returncode == 0:
        return [python_executable(), "-m", "yt_dlp"]
    raise AnalyzeReferenceError(
        "yt-dlp is required to analyze URLs (install yt-dlp or pass a local video path)"
    )


def acquire_reference_media(source: str, work_dir: Path) -> Tuple[Path, List[Path]]:
    """Resolve local video (and sidecar subtitles) or download URL via `yt-dlp` through process_utils."""
    work_dir.mkdir(parents=True, exist_ok=True)
    if _is_url(source):
        cmd_prefix = _yt_dlp_command()
        out_tmpl = str(work_dir / "source.%(ext)s")
        cmd = [
            *cmd_prefix,
            "--no-playlist",
            "--write-subs",
            "--write-auto-subs",
            "--sub-langs", "zh,zh-Hans,zh-CN,en",
            "--convert-subs", "srt",
            "-f", "mp4/bestvideo[ext=mp4]+bestaudio[ext=m4a]/best",
            "-o", out_tmpl,
            source,
        ]
        res = hidden_run(cmd, cwd=str(work_dir), timeout=600)
        if res.returncode != 0:
            raise AnalyzeReferenceError(f"yt-dlp download failed: {(res.stderr or res.stdout or '')[-400:]}")
        video_files = sorted(
            p for p in work_dir.iterdir()
            if p.is_file() and p.stem == "source" and p.suffix.lower() in VIDEO_EXTS
        )
        if not video_files:
            raise AnalyzeReferenceError(f"yt-dlp produced no video file in {work_dir}")
        subs = sorted(p for p in work_dir.iterdir() if p.is_file() and p.suffix.lower() in {".srt", ".vtt"})
        return video_files[0], subs

    cand = Path(source)
    if not cand.is_absolute():
        cand = (Path.cwd() / cand).resolve()
        if not cand.is_file():
            cand = (ROOT / source).resolve()
    if not cand.is_file():
        raise AnalyzeReferenceError(f"reference video not found: {source}")
    subs: List[Path] = []
    for ext in (".srt", ".vtt"):
        for sub_cand in (cand.with_suffix(ext), *sorted(cand.parent.glob(f"{cand.stem}.*{ext}"))):
            if sub_cand.is_file() and sub_cand not in subs:
                subs.append(sub_cand)
    return cand, subs


def probe_video_metadata(video_path: Path) -> Dict[str, Any]:
    """Read stream geometry, duration, fps, and subtitle stream presence via ffprobe."""
    cmd = [
        "ffprobe", "-v", "error", "-show_streams", "-show_format",
        "-of", "json", str(video_path),
    ]
    res = hidden_run(cmd, cwd=str(ROOT), timeout=60)
    if res.returncode != 0:
        raise AnalyzeReferenceError(f"ffprobe failed: {(res.stderr or '')[-300:]}")
    raw = json.loads(res.stdout or "{}")
    streams = raw.get("streams") or []
    vstream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not vstream:
        raise AnalyzeReferenceError(f"no video stream found in {video_path}")
    has_sub_stream = any(s.get("codec_type") == "subtitle" for s in streams)
    fmt = raw.get("format") or {}
    duration_s = float(fmt.get("duration") or vstream.get("duration") or 0.0)
    r_fps = str(vstream.get("r_frame_rate") or "30/1")
    num, _, den = r_fps.partition("/")
    fps = float(num) / max(1.0, float(den or 1.0))
    return {
        "duration_s": round(duration_s, 3),
        "width": int(vstream.get("width") or 0),
        "height": int(vstream.get("height") or 0),
        "fps": round(fps, 3),
        "aspect": "9:16" if int(vstream.get("height") or 0) >= int(vstream.get("width") or 0) else "16:9",
        "has_subtitle_stream": has_sub_stream,
        "sha256": _sha256_file(video_path),
    }


def detect_scene_stats(
    video_path: Path,
    *,
    duration_s: float,
    scene_threshold: float = 0.28,
    max_seconds: Optional[float] = None,
) -> Dict[str, Any]:
    """Run lightweight FFmpeg scene-change detection and compute objective pacing stats."""
    effective_dur = min(duration_s, float(max_seconds)) if (max_seconds is not None and max_seconds > 0) else duration_s
    effective_dur = max(0.1, float(effective_dur))
    cmd = ["ffmpeg", "-hide_banner", "-nostdin"]
    if max_seconds is not None and max_seconds > 0 and duration_s > float(max_seconds):
        cmd.extend(["-t", f"{effective_dur:.3f}"])
    cmd.extend([
        "-i", str(video_path),
        "-filter:v", f"select='gt(scene,{scene_threshold:.3f})',showinfo",
        "-f", "null", "-",
    ])
    res = hidden_run(cmd, cwd=str(ROOT), timeout=240)
    output = (res.stderr or "") + "\n" + (res.stdout or "")
    cuts = sorted({
        round(float(m.group(1)), 3)
        for m in SCENE_PTS_RE.finditer(output)
        if 0.05 < float(m.group(1)) < max(0.1, effective_dur - 0.05)
    })
    boundaries = [0.0, *cuts, effective_dur]
    shot_durs = [round(b - a, 3) for a, b in zip(boundaries, boundaries[1:]) if b - a > 0.01]
    cuts_first_5s = sum(1 for c in cuts if 0.0 < c <= 5.0)
    avg_shot = round(sum(shot_durs) / max(1, len(shot_durs)), 3) if shot_durs else round(effective_dur, 3)
    max_shot = round(max(shot_durs), 3) if shot_durs else round(effective_dur, 3)
    min_shot = round(min(shot_durs), 3) if shot_durs else round(effective_dur, 3)
    stats: Dict[str, Any] = {
        "analyzed_duration_s": round(effective_dur, 3),
        "cuts_first_5s": cuts_first_5s,
        "shot_count": len(shot_durs),
        "avg_shot_sec": avg_shot,
        "max_shot_sec": max_shot,
        "min_shot_sec": min_shot,
        "cut_timestamps_s": cuts,
        "cuts_per_10s": round((len(cuts) / max(1.0, effective_dur)) * 10.0, 2),
    }
    if max_seconds is not None and max_seconds > 0:
        stats["max_seconds"] = float(max_seconds)
    return stats


def _to_sec(h: str, m: str, s: str, ms: str) -> float:
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + int((ms or "0").ljust(3, "0")[:3]) / 1000.0


def _parse_subtitle_file(path: Path) -> List[Dict[str, Any]]:
    text = path.read_text(encoding="utf-8", errors="replace")
    cues: List[Dict[str, Any]] = []
    blocks = re.split(r"\r?\n\s*\r?\n", text.strip())
    for blk in blocks:
        lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        if not lines:
            continue
        time_idx = next((i for i, ln in enumerate(lines) if "-->" in ln), -1)
        if time_idx < 0:
            continue
        tline = lines[time_idx]
        m = SRT_TIME_RE.search(tline)
        if m:
            start_s = _to_sec(m.group(1), m.group(2), m.group(3), m.group(4))
            end_s = _to_sec(m.group(5), m.group(6), m.group(7), m.group(8))
        else:
            m2 = VTT_TIME_RE.search(tline)
            if not m2:
                continue
            start_s = _to_sec(m2.group(1) or "0", m2.group(2), m2.group(3), m2.group(4))
            end_s = _to_sec(m2.group(5) or "0", m2.group(6), m2.group(7), m2.group(8))
        body = " ".join(re.sub(r"<[^>]+>", "", ln) for ln in lines[time_idx + 1:]).strip()
        if body:
            cues.append({"start_s": round(start_s, 3), "end_s": round(end_s, 3), "text": body})
    return cues


def extract_subtitle_timeline(
    video_path: Path,
    sidecar_subs: Sequence[Path],
    *,
    work_dir: Path,
    has_subtitle_stream: bool,
) -> List[Dict[str, Any]]:
    """Extract subtitle cues from downloaded/sidecar SRT/VTT or embedded stream."""
    for sub in sidecar_subs:
        cues = _parse_subtitle_file(sub)
        if cues:
            return cues
    if has_subtitle_stream:
        out_srt = work_dir / "embedded.srt"
        res = hidden_run(
            ["ffmpeg", "-y", "-hide_banner", "-nostdin", "-i", str(video_path), "-map", "0:s:0", str(out_srt)],
            cwd=str(ROOT),
            timeout=60,
        )
        if res.returncode == 0 and out_srt.is_file():
            return _parse_subtitle_file(out_srt)
    return []


def build_keyframe_contact_sheet(
    video_path: Path,
    *,
    work_dir: Path,
    duration_s: float,
    width: int,
    height: int,
    cut_timestamps_s: Sequence[float],
    max_frames: int = 12,
) -> Tuple[Path, List[Dict[str, Any]]]:
    """Sample cut + grid keyframes and stitch one compact timestamp-badged Contact Sheet."""
    frames_dir = work_dir / "keyframes"
    frames_dir.mkdir(parents=True, exist_ok=True)
    cap = max(4, min(16, int(max_frames)))
    safe_end = max(0.1, duration_s - 0.1)

    targets: List[float] = []
    for base_t in (0.2, 1.5, 3.0, 4.5):
        if base_t < safe_end:
            targets.append(round(base_t, 2))
    for cut in cut_timestamps_s:
        if len(targets) >= cap:
            break
        ts = min(safe_end, round(cut + 0.12, 2))
        if all(abs(ts - prev) >= 0.6 for prev in targets):
            targets.append(ts)
    if len(targets) < cap:
        step = max(0.5, safe_end / float(cap))
        cur = 0.5
        while len(targets) < cap and cur < safe_end:
            if all(abs(cur - prev) >= max(0.45, step * 0.45) for prev in targets):
                targets.append(round(cur, 2))
            cur += step
    targets = sorted(targets)[:cap]

    tile_w = 270 if height >= width else 384
    tile_h = int(round(tile_w * (max(1, height) / float(max(1, width)))))
    tile_h = max(140, min(560, tile_h))

    tiles: List[Image.Image] = []
    frames_meta: List[Dict[str, Any]] = []
    font = ImageFont.load_default()
    for idx, ts in enumerate(targets, start=1):
        out_png = frames_dir / f"kf-{idx:02d}.png"
        res = hidden_run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-ss", f"{ts:.3f}", "-i", str(video_path),
                "-frames:v", "1", "-vf", f"scale={tile_w}:{tile_h}:force_original_aspect_ratio=decrease",
                str(out_png),
            ],
            cwd=str(ROOT),
            timeout=60,
        )
        if res.returncode == 0 and out_png.is_file():
            im = Image.open(out_png).convert("RGB").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        else:
            im = Image.new("RGB", (tile_w, tile_h), (32, 32, 38))
        draw = ImageDraw.Draw(im)
        badge = f"#{idx} {ts:.2f}s"
        draw.rectangle([(0, 0), (min(tile_w, 118), 24)], fill=(20, 20, 24))
        draw.text((6, 6), badge, fill=(244, 242, 237), font=font)
        tiles.append(im)
        frames_meta.append({"index": idx, "timestamp_s": ts, "path": out_png.as_posix()})

    cols = min(4, len(tiles))
    rows = (len(tiles) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tile_w, rows * tile_h), (24, 24, 28))
    for idx, tile in enumerate(tiles):
        x = (idx % cols) * tile_w
        y = (idx // cols) * tile_h
        sheet.paste(tile, (x, y))
    sheet_path = work_dir / "contact_sheet.jpg"
    sheet.save(sheet_path, format="JPEG", quality=84)
    return sheet_path, frames_meta


def _sample_sheet_palette(sheet_path: Path) -> Dict[str, str]:
    """Derive fallback background/text/accent tokens from the contact sheet for mock/validation."""
    with Image.open(sheet_path) as im:
        rgb = im.convert("RGB")
        w, h = rgb.size
        px = rgb.load()
        samples = [px[min(w - 1, max(0, x)), min(h - 1, max(0, y))] for x in (12, w - 12) for y in (36, h // 2)]
        avg_r = sum(c[0] for c in samples) // len(samples)
        avg_g = sum(c[1] for c in samples) // len(samples)
        avg_b = sum(c[2] for c in samples) // len(samples)
        is_dark = (0.299 * avg_r + 0.587 * avg_g + 0.114 * avg_b) < 128
        return {
            "background": f"#{avg_r:02X}{avg_g:02X}{avg_b:02X}",
            "text_primary": "#F4F2ED" if is_dark else "#18181B",
            "accent": "#087FA6" if not is_dark else "#38BDF8",
        }


def _mock_vision_analysis(
    *,
    name: str,
    meta: Mapping[str, Any],
    stats: Mapping[str, Any],
    subtitles: Sequence[Mapping[str, Any]],
    sheet_path: Path,
) -> Dict[str, Any]:
    """Deterministic offline StyleSpec grounded in FFmpeg scene telemetry & subtitles."""
    cuts_5s = int(stats.get("cuts_first_5s") or 0)
    avg_shot = float(stats.get("avg_shot_sec") or 3.5)
    max_static = round(min(4.0, max(1.8, avg_shot)), 2)
    density = "high" if cuts_5s >= 2 else ("medium" if cuts_5s == 1 else "low")
    pal = _sample_sheet_palette(sheet_path)

    if subtitles:
        char_counts = [len(re.sub(r"\s+", "", str(c.get("text") or ""))) for c in subtitles]
        avg_chars = round(sum(char_counts) / max(1, len(char_counts)), 1)
    else:
        avg_chars = 16.0

    return {
        "schema": STYLE_PRESET_SCHEMA,
        "name": name,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": {
            "duration_s": meta["duration_s"],
            "width": meta["width"],
            "height": meta["height"],
            "fps": meta["fps"],
            "aspect": meta["aspect"],
            "vision_mode": "mock",
        },
        "objective_stats": dict(stats),
        "pacing": {
            "first_5s_cuts": cuts_5s,
            "first_5s_density": density,
            "max_static_sec": max_static,
            "sfx_density_per_min": round(min(22.0, max(6.0, float(stats.get("cuts_per_10s") or 2.0) * 3.0)), 1),
            "avg_shot_sec": avg_shot,
            "max_shot_sec": float(stats.get("max_shot_sec") or avg_shot),
        },
        "shot_mix": {
            "hook_card": 0.20,
            "tech_demo_pip": 0.35,
            "concept_card": 0.20,
            "formula_derivation": 0.10,
            "kinetic_callout": 0.15,
        },
        "sync_triggers": {
            "numbers": {"action": "zoom", "sfx": "tick_mech"},
            "contrast": {"action": "highlight", "sfx": "whoosh_soft"},
            "proper_nouns": {"action": "pip_in", "sfx": "pop_crisp"},
            "conclusion": {"action": "highlight", "sfx": "thud_low"},
        },
        "visual_tokens": {
            **pal,
            "subtitle_safe_zone": {
                "position": "bottom_safe_zone",
                "top_px": 120,
                "left_px": 64,
                "right_px": 160,
                "bottom_px": 360,
            },
        },
        "copy_rhythm": {
            "avg_chars_per_sentence": avg_chars,
            "hook_0_to_3s_structure": "counter_intuitive_claim_plus_metric",
            "max_spoken_clause_chars": 28,
        },
    }


def _extract_json_object(raw_text: str) -> Dict[str, Any]:
    text = str(raw_text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.DOTALL).strip()
    try:
        return json.loads(text)
    except ValueError:
        m = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if m:
            return json.loads(m.group(0))
        raise


def _call_cloud_multimodal(
    *,
    name: str,
    meta: Mapping[str, Any],
    stats: Mapping[str, Any],
    subtitles: Sequence[Mapping[str, Any]],
    sheet_path: Path,
    model_override: str = "",
) -> Dict[str, Any]:
    """Call Gemini native or OpenAI/Hydrogen-compatible cloud multimodal API."""
    load_local_env_file(ROOT / ".env")
    provider_pref = os.environ.get("CONTENTOPS_MULTIMODAL_PROVIDER", "").strip().lower()
    endpoint = (
        os.environ.get("CONTENTOPS_MULTIMODAL_ENDPOINT")
        or os.environ.get("HYDROGEN_API_BASE")
        or os.environ.get("OPENAI_BASE_URL")
        or ""
    ).strip().rstrip("/")
    openai_key = (
        os.environ.get("CONTENTOPS_MULTIMODAL_API_KEY")
        or os.environ.get("HYDROGEN_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
        or ""
    ).strip()
    gemini_key = (
        os.environ.get("GEMINI_API_KEY")
        or os.environ.get("CONTENTOPS_GEMINI_API_KEY")
        or ""
    ).strip()
    model = (
        model_override
        or os.environ.get("CONTENTOPS_MULTIMODAL_MODEL")
        or "gemini-2.5-flash"
    ).strip()

    use_gemini_native = (
        provider_pref == "gemini"
        or (bool(gemini_key) and not endpoint)
    )
    if not use_gemini_native and (not endpoint or not openai_key):
        if gemini_key:
            use_gemini_native = True
        else:
            raise AnalyzeReferenceError(
                "cloud multimodal API requires GEMINI_API_KEY or "
                "(CONTENTOPS_MULTIMODAL_ENDPOINT/HYDROGEN_API_BASE/OPENAI_BASE_URL + API key); "
                "pass --mock-vision for offline CI tests."
            )

    sub_preview = [
        {"start_s": c["start_s"], "end_s": c["end_s"], "text": str(c["text"])[:60]}
        for c in list(subtitles)[:40]
    ]
    prompt_text = (
        "你是短视频拉片导演。请结合附带的带时间戳关键帧拼图（Contact Sheet）、"
        "FFmpeg 客观镜头统计与字幕时间轴，输出严格的 JSON 对象（不要输出任何 Markdown 之外的多余文字），"
        "禁止复制原视频文案或像素，只抽取结构化风格预设：\n"
        f"视频统计: {json.dumps(stats, ensure_ascii=False)}\n"
        f"字幕时间轴样本: {json.dumps(sub_preview, ensure_ascii=False)}\n"
        "必须包含以下 5 个顶级字段：\n"
        "1. pacing: {first_5s_cuts:int, first_5s_density:'high'|'medium'|'low', max_static_sec:number(<=4.0), sfx_density_per_min:number, avg_shot_sec:number, max_shot_sec:number}\n"
        "2. shot_mix: {hook_card:float, tech_demo_pip:float, concept_card:float, formula_derivation:float, kinetic_callout:float} (五项之和为 1.0)\n"
        "3. sync_triggers: {numbers:{action,sfx}, contrast:{action,sfx}, proper_nouns:{action,sfx}, conclusion:{action,sfx}} (action 仅限 zoom/highlight/pip_in/sfx)\n"
        "4. visual_tokens: {background:'#HEX', text_primary:'#HEX', accent:'#HEX', subtitle_safe_zone:{position,top_px,left_px,right_px,bottom_px}}\n"
        "5. copy_rhythm: {avg_chars_per_sentence:number, hook_0_to_3s_structure:string, max_spoken_clause_chars:int(<=28)}"
    )
    img_b64 = base64.b64encode(sheet_path.read_bytes()).decode("ascii")

    if use_gemini_native:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
        payload = {
            "contents": [{
                "parts": [
                    {"text": prompt_text},
                    {"inline_data": {"mime_type": "image/jpeg", "data": img_b64}},
                ]
            }],
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
            },
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                raw_resp = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            raise AnalyzeReferenceError(f"Gemini vision call failed: {exc}") from None
        parts = (((raw_resp.get("candidates") or [{}])[0]).get("content") or {}).get("parts") or []
        content_txt = "".join(str(p.get("text") or "") for p in parts)
        parsed = _extract_json_object(content_txt)
    else:
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": "Return strict JSON matching the requested StyleSpec schema."},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt_text},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img_b64}"}},
                    ],
                },
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0.2,
        }
        req = urllib.request.Request(
            f"{endpoint}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {openai_key}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                raw_resp = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            raise AnalyzeReferenceError(f"OpenAI/Hydrogen vision call failed: {exc}") from None
        msg = ((((raw_resp.get("choices") or [{}])[0]).get("message") or {}).get("content") or "{}")
        parsed = _extract_json_object(msg)

    parsed["schema"] = STYLE_PRESET_SCHEMA
    parsed["name"] = name
    parsed["generated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    parsed["source"] = {
        "duration_s": meta["duration_s"],
        "width": meta["width"],
        "height": meta["height"],
        "fps": meta["fps"],
        "aspect": meta["aspect"],
        "vision_mode": "cloud",
        "model": model,
    }
    parsed["objective_stats"] = dict(stats)
    return parsed


def _resolve_target_name(source: str, out_path: Optional[Path]) -> Tuple[str, Path]:
    if out_path is not None:
        resolved_out = Path(out_path)
        if not resolved_out.is_absolute():
            resolved_out = (ROOT / resolved_out).resolve()
        return resolved_out.stem, resolved_out
    slug = re.sub(r"[^A-Za-z0-9_-]+", "-", Path(source).stem or "reference").strip("-") or "reference"
    return slug, (ROOT / "presets" / "styles" / f"{slug}.json").resolve()


def extract_reference_telemetry(
    source: str,
    *,
    out_path: Optional[Path] = None,
    work_dir: Optional[Path] = None,
    scene_threshold: float = 0.28,
    max_frames: int = 12,
    max_seconds: Optional[float] = None,
) -> Dict[str, Any]:
    """Run CPU-only FFmpeg telemetry, subtitle extraction, and Contact Sheet generation."""
    name, resolved_out = _resolve_target_name(source, out_path)
    resolved_work = Path(work_dir).resolve() if work_dir else (ROOT / ".verify-tmp" / f"analyze-{name}")
    video_path, sidecar_subs = acquire_reference_media(source, resolved_work)
    meta = probe_video_metadata(video_path)
    stats = detect_scene_stats(
        video_path,
        duration_s=meta["duration_s"],
        scene_threshold=scene_threshold,
        max_seconds=max_seconds,
    )
    analyzed_dur = float(stats.get("analyzed_duration_s") or meta["duration_s"])
    subtitles = extract_subtitle_timeline(
        video_path,
        sidecar_subs,
        work_dir=resolved_work,
        has_subtitle_stream=bool(meta.get("has_subtitle_stream")),
    )
    if max_seconds is not None and max_seconds > 0:
        subtitles = [c for c in subtitles if float(c.get("start_s") or 0.0) < analyzed_dur]
    sheet_path, frames_meta = build_keyframe_contact_sheet(
        video_path,
        work_dir=resolved_work,
        duration_s=analyzed_dur,
        width=meta["width"],
        height=meta["height"],
        cut_timestamps_s=stats["cut_timestamps_s"],
        max_frames=max_frames,
    )
    try:
        sheet_label = sheet_path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        sheet_label = sheet_path.name

    telemetry = {
        "name": name,
        "resolved_out": str(resolved_out),
        "work_dir": str(resolved_work),
        "video_path": str(video_path),
        "meta": meta,
        "objective_stats": stats,
        "subtitles": subtitles,
        "contact_sheet": sheet_label,
        "contact_sheet_abs": str(sheet_path.resolve()),
        "frames_meta": frames_meta,
    }
    stats_file = resolved_work / "extract_stats.json"
    stats_file.write_text(json.dumps(telemetry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    telemetry["stats_path"] = str(stats_file)
    return telemetry


def analyze_reference(
    source: str,
    *,
    out_path: Optional[Path] = None,
    work_dir: Optional[Path] = None,
    scene_threshold: float = 0.28,
    max_frames: int = 12,
    max_seconds: Optional[float] = None,
    mock_vision: bool = False,
    model: str = "",
) -> Dict[str, Any]:
    """Run CPU preprocessing + cloud (or mock) multimodal analysis and write StyleSpec JSON."""
    telemetry = extract_reference_telemetry(
        source,
        out_path=out_path,
        work_dir=work_dir,
        scene_threshold=scene_threshold,
        max_frames=max_frames,
        max_seconds=max_seconds,
    )
    name = telemetry["name"]
    resolved_out = Path(telemetry["resolved_out"])
    meta = telemetry["meta"]
    stats = telemetry["objective_stats"]
    subtitles = telemetry["subtitles"]
    sheet_path = Path(telemetry["contact_sheet_abs"])

    if mock_vision:
        raw_spec = _mock_vision_analysis(
            name=name,
            meta=meta,
            stats=stats,
            subtitles=subtitles,
            sheet_path=sheet_path,
        )
    else:
        raw_spec = _call_cloud_multimodal(
            name=name,
            meta=meta,
            stats=stats,
            subtitles=subtitles,
            sheet_path=sheet_path,
            model_override=model,
        )

    raw_spec["artifacts"] = {
        "contact_sheet": telemetry["contact_sheet"],
        "keyframe_count": len(telemetry["frames_meta"]),
        "subtitle_cues_count": len(subtitles),
    }
    validated = validate_style_preset(raw_spec)
    resolved_out.parent.mkdir(parents=True, exist_ok=True)
    resolved_out.write_text(json.dumps(validated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"out_path": str(resolved_out), "preset": validated}


def _resolve_existing_path(raw: str) -> Path:
    cand = Path(raw)
    if not cand.is_absolute():
        cwd_cand = (Path.cwd() / cand).resolve()
        cand = cwd_cand if cwd_cand.is_file() else (ROOT / cand).resolve()
    return cand


def main(argv: Optional[Sequence[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Analyze a reference video or URL into a StylePreset JSON.")
    parser.add_argument("source", nargs="?", default="", help="Local video path or HTTP/HTTPS URL (via yt-dlp)")
    parser.add_argument("--out", default="", help="Output preset path (default: presets/styles/<name>.json)")
    parser.add_argument("--work-dir", default="", help="Working directory for frames, contact sheet, and downloads")
    parser.add_argument("--scene-threshold", type=float, default=0.28, help="FFmpeg scene detection threshold")
    parser.add_argument("--max-frames", type=int, default=12, help="Maximum keyframes in contact sheet")
    parser.add_argument("--max-seconds", type=float, default=None, help="Limit scene detection and keyframe sampling to the first N seconds")
    parser.add_argument("--extract-only", action="store_true", help="Only extract FFmpeg stats, subtitles, and contact_sheet.jpg without calling external vision APIs")
    parser.add_argument("--validate-only", default="", metavar="PRESET_JSON", help="Validate an existing StylePreset JSON against contentops.style-preset/v1")
    parser.add_argument("--mock-vision", action="store_true", help="Offline deterministic StyleSpec for CI unit tests")
    parser.add_argument("--model", default="", help="Override cloud multimodal model name")
    parser.add_argument("--json", action="store_true", help="Print full JSON result")
    args = parser.parse_args(argv)

    if args.validate_only:
        try:
            preset_path = _resolve_existing_path(args.validate_only)
            validated = load_style_preset(preset_path)
        except Exception as exc:  # noqa: BLE001
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps({"ok": True, "validated": True, "path": str(preset_path), "preset": validated}, ensure_ascii=False, indent=2))
        else:
            print(f"STYLE_PRESET_VALID -> {preset_path}")
        return 0

    if not args.source:
        parser.error("source is required unless --validate-only is specified")

    if args.extract_only:
        try:
            telemetry = extract_reference_telemetry(
                args.source,
                out_path=Path(args.out) if args.out else None,
                work_dir=Path(args.work_dir) if args.work_dir else None,
                scene_threshold=args.scene_threshold,
                max_frames=args.max_frames,
                max_seconds=args.max_seconds,
            )
        except Exception as exc:  # noqa: BLE001
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps({"ok": True, "extract_only": True, **telemetry}, ensure_ascii=False, indent=2))
        else:
            st = telemetry["objective_stats"]
            print(
                f"EXTRACT_OK -> {telemetry['contact_sheet_abs']} | "
                f"cuts_first_5s={st['cuts_first_5s']} avg_shot_sec={st['avg_shot_sec']} "
                f"max_shot_sec={st['max_shot_sec']} stats={telemetry['stats_path']}"
            )
        return 0

    try:
        res = analyze_reference(
            args.source,
            out_path=Path(args.out) if args.out else None,
            work_dir=Path(args.work_dir) if args.work_dir else None,
            scene_threshold=args.scene_threshold,
            max_frames=args.max_frames,
            max_seconds=args.max_seconds,
            mock_vision=bool(args.mock_vision),
            model=args.model,
        )
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps({"ok": True, **res}, ensure_ascii=False, indent=2))
    else:
        p = res["preset"]
        print(
            f"STYLE_PRESET_OK -> {res['out_path']} | "
            f"cuts_5s={p['pacing']['first_5s_cuts']} avg_shot={p['pacing']['avg_shot_sec']}s "
            f"max_static={p['pacing']['max_static_sec']}s"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
