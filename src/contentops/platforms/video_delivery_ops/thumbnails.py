"""Generate digest-bound thumbnails and the optional diagnostic carrier."""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from subprocess import TimeoutExpired
from tempfile import TemporaryDirectory
from typing import Any

from contentops.media.probe import sha256_file as _sha256

from .selection import DeliverySelectionError, _probe

THUMB_RATIOS = {"3:4": 0.75, "4:3": 4.0 / 3.0, "16:9": 16.0 / 9.0}


def _srt_seconds(text: str) -> float | None:
    match = re.match(r"(\d+):(\d+):(\d+)[,.](\d+)", text.strip())
    if not match:
        return None
    hours, minutes, seconds, millis = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + int(seconds) + int(millis) / 1000.0


def _hook_end(project_dir: Path) -> float | None:
    """End of the first subtitle cue: that is when the hook has landed."""
    srt = project_dir / "assets" / "captions" / "default.srt"
    if not srt.is_file():
        return None
    for line in srt.read_text(encoding="utf-8", errors="replace").splitlines():
        if "-->" in line:
            return _srt_seconds(line.split("-->")[1])
    return None


def _horizontal_variant(video: Path, out_dir: Path) -> dict[str, Any]:
    """Derive a 1920x1080 carrier from the vertical film, without re-rendering.

    Why a derived variant and not a real horizontal cut
    ---------------------------------------------------
    ``scripts/huashu_motion_adapter.py`` renders scenes from HTML whose layout is
    authored in absolute pixels for 1080x1920 (``#film{width:1080px;height:1920px}``,
    ``svg viewBox="0 0 1080 1920"``). A genuine 1920x1080 design is a re-layout of
    every scene template, not a parameter. So this produces a *carrier*: the same
    film, full height, centred on a blurred fill.

    It is labelled ``BLUR_PAD_VARIANT`` everywhere it appears, and the receipt
    states the two things a reader must know: the picture is scaled to 56% and
    this is not the account DNA's long-form horizontal edit.
    """
    from process_utils import hidden_run

    if not shutil.which("ffmpeg"):
        return {"state": "BLOCKED", "reason": "FFMPEG_MISSING"}
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{video.stem}-1920x1080.mp4"
    graph = (
        "[0:v]scale=1920:1080:force_original_aspect_ratio=increase,"
        "crop=1920:1080,gblur=sigma=28,eq=brightness=-0.14[bg];"
        "[0:v]scale=-2:1080:force_original_aspect_ratio=decrease[fg];"
        "[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1,format=yuv420p[v]"
    )
    proc = hidden_run(
        ["ffmpeg", "-y", "-i", str(video), "-filter_complex", graph,
         "-map", "[v]", "-map", "0:a", "-c:v", "libx264", "-preset", "medium",
         "-crf", "20", "-c:a", "copy", str(target)],
        capture_output=True, text=True, timeout=900,
    )
    if proc.returncode != 0 or not target.is_file():
        return {"state": "BLOCKED", "reason": (proc.stderr or "")[-300:]}
    probe = _probe(target)
    source = _probe(video)
    return {
        "state": "DERIVED",
        "variant": "BLUR_PAD_VARIANT",
        "path": str(target),
        "width": probe["width"],
        "height": probe["height"],
        "duration_s": probe["duration_s"],
        "size_mb": round(probe["size_bytes"] / (1024 * 1024), 2),
        "sha256": probe["sha256"],
        "scale_of_original": round(1080 / max(source["height"], 1), 3),
        "quality_note": (
            "竖版成片居中 + 高斯模糊填充，画面按 56% 缩放；"
            "这不是账号 DNA 要求的 1920x1080 加长重构版，只是横屏载体"
        ),
        "requires_render_layer_change": (
            "真横版需要重排 huashu_motion_backend 的场景模板（绝对像素布局）"
        ),
    }


def _extract_thumbnails(video: Path, out_dir: Path, at_s: float,
                        media: dict[str, Any]) -> tuple[dict[str, str], dict[str, Any]]:
    """Fresh, content-bound stills; a successful exit without an image proves nothing."""
    from PIL import Image
    from process_utils import hidden_run

    video_sha = media["sha256"]
    evidence = {"state": "UNAVAILABLE", "video_sha256": video_sha, "requested_s": at_s, "images": {}}
    limit = media.get("video_duration_s") or media["duration_s"]
    if not 0 <= at_s < limit:
        evidence["reason"] = "FRAME_OUTSIDE_VIDEO"
        return {}, evidence
    if not shutil.which("ffmpeg"):
        evidence["reason"] = "FFMPEG_UNAVAILABLE"
        return {}, evidence

    out_dir.mkdir(parents=True, exist_ok=True)
    # The entire batch sees a single stable source fingerprint. Keep unrelated
    # renders and requested timestamps as history, not fallback candidates.
    prefix = out_dir / video_sha / f"at-{at_s:.6f}"
    if _sha256(video) != video_sha:
        raise DeliverySelectionError("SELECTED_VIDEO_CHANGED: thumbnail source bytes changed")
    fresh = {}
    with TemporaryDirectory(dir=out_dir) as scratch:
        inputs = [f"[crop{index}]" for index in range(len(THUMB_RATIOS))]
        graph = [f"[0:v:0]split={len(inputs)}{''.join(inputs)}"]
        outputs = []
        staged_paths = {}
        for index, (ratio, value) in enumerate(THUMB_RATIOS.items()):
            label = f"[thumb{index}]"
            staged = Path(scratch) / f"frame-{ratio.replace(':', 'x')}.png"
            staged_paths[ratio] = staged
            graph.append(
                f"{inputs[index]}crop='min(iw,ih*{value:.4f})':'min(ih,iw/{value:.4f})',"
                f"scale=trunc(iw/2)*2:trunc(ih/2)*2{label}"
            )
            outputs.extend([
                "-map", label, "-frames:v", "1", "-threads:v", "1",
                "-f", "image2", "-update", "1", str(staged),
            ])
        try:
            proc = hidden_run(
                ["ffmpeg", "-nostdin", "-y", "-ss", f"{at_s:.6f}", "-i", str(video),
                 "-filter_complex_threads", "1", "-filter_complex", ";".join(graph), *outputs],
                capture_output=True, text=True, timeout=180,
            )
            completed = proc.returncode == 0
        except (OSError, ValueError, TimeoutExpired):
            completed = False
        if completed:
            for ratio, staged in staged_paths.items():
                try:
                    if not staged.is_file() or not staged.stat().st_size:
                        continue
                    with Image.open(staged) as image:
                        image.load()
                        if image.format != "PNG" or min(image.size) <= 0:
                            continue
                        width, height = image.size
                    fresh[ratio] = (staged, _sha256(staged), width, height)
                except (OSError, ValueError):
                    continue
        if _sha256(video) != video_sha:
            raise DeliverySelectionError("SELECTED_VIDEO_CHANGED: thumbnail source bytes changed")
        if not fresh:
            evidence["reason"] = "NO_CURRENT_FRAME"
            return {}, evidence
        prefix.mkdir(parents=True, exist_ok=True)
        written = {}
        for ratio, (staged, digest, width, height) in fresh.items():
            target = prefix / staged.name
            staged.replace(target)
            written[ratio] = str(target)
            evidence["images"][ratio] = {"sha256": digest, "width": width, "height": height}
        evidence["state"] = "CURRENT" if len(fresh) == len(THUMB_RATIOS) else "PARTIAL_CURRENT"
        return written, evidence
