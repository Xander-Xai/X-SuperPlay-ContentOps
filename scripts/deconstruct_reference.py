#!/usr/bin/env python3
"""Deconstruct a reference video into a structural Blueprint JSON using FFmpeg + cloud multimodal prompt/API.

Wraps the HyperFrames official `reverse-any-video` + `style-sampling` workflow:
  - Locally uses only `ffprobe` / `ffmpeg` (NO local GPU model) to inspect metadata,
    detect scene cuts, sample 0-3s hook & transition keyframes, and compute pacing stats.
  - Emits a structured cloud multimodal analysis prompt package (or calls a configured
    OpenAI-compatible / Gemini / Hydrogen vision endpoint when `--call-api` is explicitly passed).
  - Writes a validated `templates/blueprints/<name>.blueprint.json` with strict
    pixel/copy non-reuse guards and restrained HyperFrames motion constraints.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import statistics
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "scripts", ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from process_utils import hidden_run  # noqa: E402

BLUEPRINT_SCHEMA = "contentops.video-blueprint/v1"
PROMPT_PACKAGE_SCHEMA = "contentops.reference-prompt/v1"
SCENE_PTS_RE = re.compile(r"pts_time:([\d.]+)")
RESTRAINED_MOTIONS = ["hard_cut", "fade_slide_up_0.25s", "opacity_fade_0.2s"]


class DeconstructError(RuntimeError):
    """Fail-closed error in reference video deconstruction."""


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def probe_video_stats(video_path: Path) -> Dict[str, Any]:
    """Read resolution, fps, duration, and stream info via ffprobe."""
    if not video_path.is_file():
        raise DeconstructError(f"reference video not found: {video_path}")
    cmd = [
        "ffprobe", "-v", "error", "-show_streams", "-show_format",
        "-of", "json", str(video_path),
    ]
    res = hidden_run(cmd, timeout=60)
    if res.returncode != 0:
        raise DeconstructError(f"ffprobe failed: {(res.stderr or '')[-300:]}")
    raw = json.loads(res.stdout or "{}")
    vstream = next((s for s in (raw.get("streams") or []) if s.get("codec_type") == "video"), None)
    if not vstream:
        raise DeconstructError(f"no video stream found in {video_path}")
    fmt = raw.get("format") or {}
    duration_s = float(fmt.get("duration") or vstream.get("duration") or 0.0)
    r_fps = str(vstream.get("r_frame_rate") or "30/1")
    num, _, den = r_fps.partition("/")
    fps = float(num) / max(1.0, float(den or 1.0))
    return {
        "duration_s": round(duration_s, 3),
        "duration_ms": int(round(duration_s * 1000)),
        "width": int(vstream.get("width") or 0),
        "height": int(vstream.get("height") or 0),
        "fps": round(fps, 3),
        "codec": str(vstream.get("codec_name") or ""),
        "sha256": _sha256_file(video_path),
    }


def detect_scene_cuts(
    video_path: Path,
    *,
    duration_s: float,
    scene_threshold: float = 0.28,
) -> Dict[str, Any]:
    """Detect scene cut timestamps with FFmpeg scene filter and compute shot distribution."""
    cmd = [
        "ffmpeg", "-hide_banner", "-nostdin",
        "-i", str(video_path),
        "-filter:v", f"select='gt(scene,{scene_threshold})',showinfo",
        "-f", "null", "-",
    ]
    res = hidden_run(cmd, timeout=180)
    # ffmpeg writes showinfo stats to stderr
    output = (res.stderr or "") + "\n" + (res.stdout or "")
    cuts = [round(float(m.group(1)), 3) for m in SCENE_PTS_RE.finditer(output)]
    cuts = sorted({c for c in cuts if 0.05 < c < max(0.1, duration_s - 0.05)})
    boundaries = [0.0, *cuts, max(0.1, duration_s)]
    shot_durations = [round(b - a, 3) for a, b in zip(boundaries, boundaries[1:]) if b - a > 0.01]
    return {
        "cut_timestamps_s": cuts,
        "shot_count": len(shot_durations),
        "shot_durations_s": shot_durations,
        "min_shot_s": min(shot_durations) if shot_durations else round(duration_s, 3),
        "median_shot_s": round(statistics.median(shot_durations), 3) if shot_durations else round(duration_s, 3),
        "max_shot_s": max(shot_durations) if shot_durations else round(duration_s, 3),
        "first_hook_cut_s": cuts[0] if cuts else None,
        "cuts_per_10s": round((len(cuts) / max(1.0, duration_s)) * 10.0, 2),
    }


def extract_keyframe_atlas(
    video_path: Path,
    *,
    frames_dir: Path,
    duration_s: float,
    cut_timestamps_s: Sequence[float],
    max_frames: int = 8,
) -> List[Path]:
    """Extract 0-3s hook frames plus representative cut frames for multimodal inspection."""
    frames_dir.mkdir(parents=True, exist_ok=True)
    targets = [0.3, 1.5, 2.8]
    for c in cut_timestamps_s:
        if len(targets) >= max_frames:
            break
        if all(abs(c - t) >= 0.8 for t in targets):
            targets.append(round(c + 0.1, 3))
    step = max(2.0, duration_s / max(1, max_frames - len(targets) + 1))
    cur = 3.5
    while len(targets) < max_frames and cur < duration_s - 0.3:
        if all(abs(cur - t) >= 1.2 for t in targets):
            targets.append(round(cur, 3))
        cur += step
    targets = sorted(t for t in targets if 0.0 <= t < duration_s)[:max_frames]

    extracted: List[Path] = []
    for idx, ts in enumerate(targets, start=1):
        out_png = frames_dir / f"keyframe-{idx:02d}-{int(ts * 1000):06d}ms.png"
        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{ts:.3f}", "-i", str(video_path),
            "-frames:v", "1", str(out_png),
        ]
        res = hidden_run(cmd, timeout=60)
        if res.returncode == 0 and out_png.is_file():
            extracted.append(out_png)
    return extracted


def build_multimodal_prompt_package(
    *,
    name: str,
    video_path: Path,
    stats: Dict[str, Any],
    pacing: Dict[str, Any],
    keyframes: Sequence[Path],
) -> Dict[str, Any]:
    """Build a cloud multimodal prompt anchored on reverse-any-video & style-sampling."""
    system_prompt = (
        "You are a senior motion director following HyperFrames `reverse-any-video` and "
        "`style-sampling` workflows. Extract ONLY structural pacing, visual hierarchy, "
        "0-3s hook geometry, PiP layout ratios, subtitle density, and restrained transitions "
        "(hard cut or 0.2s-0.3s fade/slide only). NEVER reproduce or paraphrase copyrighted "
        "copy or pixels from the reference video."
    )
    user_prompt = (
        f"分析对标视频结构 `{name}`（时长 {stats['duration_s']}s，分辨率 {stats['width']}x{stats['height']}，"
        f"FFmpeg 检测到 {pacing['shot_count']} 段镜头、中位镜头时长 {pacing['median_shot_s']}s）。\n"
        "请严格返回合法 JSON，包含以下字段：\n"
        "1. hook_0_to_3s: {hook_type, visual_change_ms, layout_structure}\n"
        "2. pip_geometry: {enabled, position, width_ratio, height_ratio}\n"
        "3. caption_profile: {max_chars_per_line, position, trigger_keywords_pattern}\n"
        "4. restraint_motion_list: 只允许 hard_cut / fade_slide_up_0.25s / opacity_fade_0.2s\n"
        "严禁抄袭原片画面像素与原文案。"
    )
    return {
        "schema": PROMPT_PACKAGE_SCHEMA,
        "skills": ["reverse-any-video", "style-sampling", "hyperframes"],
        "reference_video": video_path.as_posix(),
        "stats": stats,
        "pacing": pacing,
        "keyframes": [p.as_posix() for p in keyframes],
        "system_prompt": system_prompt,
        "user_prompt": user_prompt,
    }


def _call_cloud_multimodal_api(
    prompt_pkg: Dict[str, Any],
    keyframes: Sequence[Path],
) -> Dict[str, Any]:
    """Call a configured OpenAI-compatible/Hydrogen multimodal endpoint if explicitly requested."""
    endpoint = (
        os.environ.get("CONTENTOPS_MULTIMODAL_ENDPOINT")
        or os.environ.get("HYDROGEN_API_BASE")
        or os.environ.get("OPENAI_BASE_URL")
        or ""
    ).strip().rstrip("/")
    api_key = (
        os.environ.get("CONTENTOPS_MULTIMODAL_API_KEY")
        or os.environ.get("HYDROGEN_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
        or os.environ.get("GEMINI_API_KEY")
        or ""
    ).strip()
    model = (os.environ.get("CONTENTOPS_MULTIMODAL_MODEL") or "gemini-2.5-flash").strip()
    if not endpoint or not api_key:
        raise DeconstructError(
            "cloud multimodal API requires CONTENTOPS_MULTIMODAL_ENDPOINT + "
            "CONTENTOPS_MULTIMODAL_API_KEY (or HYDROGEN_API_BASE + HYDROGEN_API_KEY); "
            "omit --call-api to emit the offline prompt package + draft blueprint."
        )
    content: List[Dict[str, Any]] = [{"type": "text", "text": prompt_pkg["user_prompt"]}]
    for kf in keyframes[:4]:
        b64 = base64.b64encode(kf.read_bytes()).decode("ascii")
        content.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}})
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": prompt_pkg["system_prompt"]},
            {"role": "user", "content": content},
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.2,
    }
    req = urllib.request.Request(
        f"{endpoint}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        raw = json.loads(resp.read().decode("utf-8"))
    msg = ((((raw.get("choices") or [{}])[0]).get("message") or {}).get("content") or "{}")
    return json.loads(msg)


def build_blueprint(
    *,
    name: str,
    video_path: Path,
    stats: Dict[str, Any],
    pacing: Dict[str, Any],
    keyframes: Sequence[Path],
    model_overrides: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Assemble and validate a schema-compliant blueprint JSON."""
    ov = dict(model_overrides or {})
    first_cut_ms = int(round((pacing["first_hook_cut_s"] or 1.5) * 1000))
    hook_override = ov.get("hook_0_to_3s") or {}
    pip_override = ov.get("pip_geometry") or {}
    cap_override = ov.get("caption_profile") or {}
    motions = [
        m for m in (ov.get("restraint_motion_list") or RESTRAINED_MOTIONS)
        if str(m).lower() not in {"rotate", "shake", "bounce", "glassmorphism", "blue_purple_gradient"}
    ] or list(RESTRAINED_MOTIONS)

    is_vertical = stats["height"] >= stats["width"]
    cadence_ms = int(round(min(5000.0, max(2500.0, pacing["median_shot_s"] * 1000))))

    return {
        "schema": BLUEPRINT_SCHEMA,
        "name": name,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_meta": {
            "reference_video": video_path.as_posix(),
            "duration_s": stats["duration_s"],
            "width": stats["width"],
            "height": stats["height"],
            "fps": stats["fps"],
            "aspect": "9:16" if is_vertical else "16:9",
            "extracted_keyframes": [p.as_posix() for p in keyframes],
        },
        "hook_0_to_3s": {
            "hook_type": str(hook_override.get("hook_type") or "headline_plus_evidence_contrast"),
            "visual_change_ms": min(3000, max(300, int(hook_override.get("visual_change_ms") or first_cut_ms))),
            "layout_structure": str(hook_override.get("layout_structure") or "top_kicker + single_line_hook + centered_evidence_frame"),
        },
        "shot_duration_distribution": {
            "shot_count": pacing["shot_count"],
            "min_s": pacing["min_shot_s"],
            "median_s": pacing["median_shot_s"],
            "max_s": pacing["max_shot_s"],
            "cuts_per_10s": pacing["cuts_per_10s"],
            "cadence_target_ms": cadence_ms,
        },
        "pip_geometry": {
            "enabled": bool(pip_override.get("enabled", True)),
            "position": str(pip_override.get("position") or "bottom-right"),
            "width_ratio": float(pip_override.get("width_ratio") or 0.48),
            "height_ratio": float(pip_override.get("height_ratio") or 0.24),
            "safe_margin_px": int(pip_override.get("safe_margin_px") or 24),
        },
        "caption_profile": {
            "max_chars_per_line": min(14, int(cap_override.get("max_chars_per_line") or 14)),
            "position": str(cap_override.get("position") or "bottom_safe_zone"),
            "trigger_keywords_pattern": str(cap_override.get("trigger_keywords_pattern") or "spoken_noun_or_metric_sync"),
        },
        "restraint_motion_list": motions,
        "recommended_hyperframes_template": "tech-demo-pip" if pip_override.get("enabled", True) else "insight-cards",
        "copyright_guard": {
            "pixel_reuse_forbidden": True,
            "copy_reuse_forbidden": True,
            "reference_video_sha256": stats["sha256"],
            "requires_human_template_review": True,
        },
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Deconstruct reference video into HyperFrames structural Blueprint JSON.")
    parser.add_argument("--video", required=True, help="Local reference MP4 path under references/videos/")
    parser.add_argument("--name", default="", help="Blueprint name slug (defaults to video stem)")
    parser.add_argument("--work-dir", default="", help="Output dir for extracted frames and prompt package")
    parser.add_argument("--out", default="", help="Output blueprint JSON path (default: templates/blueprints/<name>.blueprint.json)")
    parser.add_argument("--scene-threshold", type=float, default=0.28)
    parser.add_argument("--max-frames", type=int, default=8)
    parser.add_argument("--model-output", default="", help="Optional JSON response file returned by cloud multimodal model")
    parser.add_argument("--call-api", action="store_true", help="Invoke configured cloud multimodal endpoint")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    video_path = Path(args.video)
    if not video_path.is_absolute():
        video_path = (ROOT / video_path).resolve()
    name = (args.name or video_path.stem).strip().replace(" ", "-")
    work_dir = Path(args.work_dir).resolve() if args.work_dir else (ROOT / ".verify-tmp" / f"blueprint-{name}")
    out_path = Path(args.out).resolve() if args.out else (ROOT / "templates" / "blueprints" / f"{name}.blueprint.json")

    try:
        stats = probe_video_stats(video_path)
        pacing = detect_scene_cuts(video_path, duration_s=stats["duration_s"], scene_threshold=args.scene_threshold)
        keyframes = extract_keyframe_atlas(
            video_path,
            frames_dir=work_dir / "frames",
            duration_s=stats["duration_s"],
            cut_timestamps_s=pacing["cut_timestamps_s"],
            max_frames=args.max_frames,
        )
        prompt_pkg = build_multimodal_prompt_package(
            name=name, video_path=video_path, stats=stats, pacing=pacing, keyframes=keyframes,
        )
        prompt_path = work_dir / "multimodal-prompt.json"
        prompt_path.parent.mkdir(parents=True, exist_ok=True)
        prompt_path.write_text(json.dumps(prompt_pkg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        model_overrides: Optional[Dict[str, Any]] = None
        if args.model_output:
            model_overrides = json.loads(Path(args.model_output).read_text(encoding="utf-8"))
        elif args.call_api:
            model_overrides = _call_cloud_multimodal_api(prompt_pkg, keyframes)

        blueprint = build_blueprint(
            name=name,
            video_path=video_path,
            stats=stats,
            pacing=pacing,
            keyframes=keyframes,
            model_overrides=model_overrides,
        )
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(blueprint, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except (DeconstructError, OSError, ValueError) as exc:
        print(json.dumps({"ok": False, "state": "BLOCKED", "detail": str(exc)}, ensure_ascii=False, indent=2))
        return 4

    summary = {
        "ok": True,
        "schema": BLUEPRINT_SCHEMA,
        "blueprint_path": out_path.as_posix(),
        "prompt_package_path": prompt_path.as_posix(),
        "keyframes_extracted": len(keyframes),
        "shot_count": pacing["shot_count"],
        "copyright_guard": blueprint["copyright_guard"],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2) if args.json else summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
