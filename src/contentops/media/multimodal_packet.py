"""Build immutable review evidence for one rendered video."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from contentops.media.probe import HashCache, display_geometry, file_key, probe_media, sha256_file
from contentops.media.subtitles import (
    HUD_PROFILES,
    Cue,
    caption_boxes_from_ass,
    check_hud_collisions,
    parse_srt,
    subtitle_coverage,
)
from contentops.media.video_qc import primary_video_stream, single_pass_scan
from contentops.media.visual_evidence import (
    SampledFrame,
    normalise_rate,
    sample_frames,
    write_contact_sheet,
)

SCHEMA = "contentops.multimodal-packet/v1"
HUD_STAMP = "HUD_HYPOTHESIS_UNVERIFIED"
HOOK_TIMES = tuple(index / 2 for index in range(7))
CRITERIA = ("hook_clarity", "claim_visual_truth", "motion_av_sync", "captions_readability", "audio_finish")
VERDICTS = ("PASS", "FAIL", "REVIEW_REQUIRED", "NOT_OBSERVED")
SRT_SEARCH_AREA = (0.0, 0.65, 1.0, 1.0)
_SHOWINFO_PTS = re.compile(rb"\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:\s*(\S+)")
_STANDARD_ASS_EVENTS = re.compile(
    r"(?im)^Format:\s*Layer,\s*Start,\s*End,\s*Style,\s*Name,\s*MarginL,\s*MarginR,\s*MarginV,\s*Effect,\s*Text[ \t]*$")


@dataclass(frozen=True)
class _Timeline:
    fps: float
    frames: int
    duration: float

    def frame_at(self, time_s: float) -> int:
        return min(self.frames - 1, max(0, round(time_s * self.fps)))

    def frames_in(self, start: float, end: float) -> tuple[int, int]:
        first = min(self.frames - 1, math.ceil(start * self.fps - 1e-8))
        last = min(self.frames - 1, math.ceil(end * self.fps - 1e-8) - 1)
        return first, last


def _number(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _timeline(stream: dict, container: dict) -> _Timeline:
    fps = normalise_rate(stream.get("avg_frame_rate")) or normalise_rate(stream.get("r_frame_rate"))
    duration = _number(stream.get("duration")) or _number(container.get("duration"))
    if not fps or duration is None or duration <= 0:
        raise ValueError("packet requires a video frame rate and positive duration")
    count = _number(stream.get("nb_frames"))
    frames = int(count) if count and count >= 1 else max(1, math.ceil(duration * fps - 1e-5))
    return _Timeline(fps, frames, duration)


def _shot_plan(storyboard: Path | None, timeline: _Timeline) -> tuple[list[dict], list[dict]]:
    if storyboard is None:
        indices = sorted({round(index * (timeline.frames - 1) / 8) for index in range(9)})
        return [], [{"shot_id": None, "position": "timeline", "frame_index": index} for index in indices]

    data = json.loads(storyboard.read_text(encoding="utf-8-sig"))
    rows = data.get("shots") if isinstance(data, dict) else None
    if not isinstance(rows, list) or not rows:
        raise ValueError("storyboard requires a nonempty shots list")
    shots, samples = [], []
    cursor = 0.0
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError(f"storyboard shot {index} must be an object")
        shot_id = str(row.get("shot_id") or row.get("placement_id") or f"shot-{index:03d}")
        start = _number(row.get("start_s", row.get("start", cursor)))
        duration = _number(row.get("duration_s", row.get("duration")))
        end = _number(row.get("end_s", row.get("end")))
        if end is None and start is not None and duration is not None:
            end = start + duration
        if start is None or end is None or not 0 <= start < min(end, timeline.duration):
            raise ValueError(f"storyboard shot {shot_id} has no usable video interval")
        cursor = end
        end = min(end, timeline.duration)
        first, last = timeline.frames_in(start, end)
        if first > last:
            first = last = timeline.frame_at((start + end) / 2)
        claim_ids = row.get("claim_ids") or ([row["claim_id"]] if row.get("claim_id") else [])
        if not isinstance(claim_ids, list):
            raise ValueError(f"storyboard shot {shot_id} claim_ids must be an array")
        shots.append({"shot_id": shot_id, "start_s": start, "end_s": end,
                      "claim_ids": [str(claim_id) for claim_id in claim_ids],
                      "evidence_ref": row.get("evidence_ref")})
        for position, frame_index in (("start", first), ("mid", (first + last + 1) // 2), ("end", last)):
            samples.append({"shot_id": shot_id, "position": position, "frame_index": frame_index})
    return shots, samples


def _subtitle_summary(captions: Path | None, size: tuple[int, int], shots: list[dict],
                      platforms: list[str], timeline: _Timeline, speech: list[tuple]) -> dict:
    suffix = captions.suffix.lower() if captions else None
    text = captions.read_text(encoding="utf-8-sig") if captions else ""
    if suffix == ".ass":
        # The shared parser's default Event layout preserves commas in the text
        # field, including commas in ASS override arguments.
        boxes = caption_boxes_from_ass(_STANDARD_ASS_EVENTS.sub("", text), *size)
        source = [Cue(box["start_s"], box["end_s"], box["text"]) for box in boxes]
        geometry = "ASS_STYLE_ESTIMATE"
    elif suffix == ".srt":
        source = parse_srt(text)
        boxes = [{} for _ in source]
        geometry = "SRT_LAYOUT_UNSPECIFIED"
    elif captions is None:
        source, boxes = [], []
        geometry = None
    else:
        raise ValueError("captions must be an SRT or ASS file")
    if captions and not source:
        raise ValueError("caption file contains no usable cues")

    cues, cue_table = [], []
    paired = sorted(zip(source, boxes), key=lambda item: (item[0].start_s is None, item[0].start_s or 0))
    for index, (cue, box) in enumerate(paired, 1):
        start, end = cue.start_s, cue.end_s
        cues.append(Cue(start, end, cue.text, index=index))
        matched = [shot for shot in shots if start is not None and end is not None
                   and max(start, shot["start_s"]) < min(end, shot["end_s"])]
        cue_table.append({
            "cue_id": index, "start_s": start, "end_s": end, "text": cue.text,
            "geometry": geometry, "box": box.get("box"),
            "shot_ids": [shot["shot_id"] for shot in matched],
            "claim_ids": list(dict.fromkeys(claim_id for shot in matched for claim_id in shot["claim_ids"])),
            "flags": ["DENSE_OR_MULTILINE"] if len(cue.text) > 70 or "\n" in cue.text else [],
            "crop_path": None,
        })
    coverage = subtitle_coverage(cues, speech)
    for finding in coverage["incomplete_cues"]:
        cue_id = finding["index"] + 1 if finding["reason"] == "invalid_interval" else finding["index"]
        cue_table[cue_id - 1]["flags"].append(finding["reason"])
    for row in cue_table:
        if row["start_s"] is not None and row["end_s"] is not None and (
                row["start_s"] < 0 or row["end_s"] > timeline.duration + 0.05):
            row["flags"].append("CUE_OUTSIDE_VIDEO")

    located = [row for row in cue_table if row["box"] is not None]
    hud = {platform: check_hud_collisions(platform, located) for platform in platforms}
    for finding in hud.values():
        if not located:
            finding.update(safe=None, ok=None, code="CAPTION_GEOMETRY_NOT_OBSERVED")
        for collision in finding["collisions"]:
            flags = cue_table[collision["cue_id"] - 1]["flags"]
            if "HUD_SAFE_ZONE_COLLISION" not in flags:
                flags.append("HUD_SAFE_ZONE_COLLISION")
    return {"caption_format": suffix, "hud_stamp": HUD_STAMP,
            "geometry_basis": "ASS style estimates exclude inline placement and clipping; SRT uses a search area",
            "coverage_basis": "FFmpeg non-silent audio intervals; speech content is unverified",
            "coverage": coverage, "cues": cue_table, "hud_collisions": hud}


def _crop_plan(cues: list[dict], timeline: _Timeline) -> dict[int, int]:
    active = [row for row in cues if row["start_s"] is not None and row["end_s"] is not None
              and max(0, row["start_s"]) < min(timeline.duration, row["end_s"]) and row["text"].strip()]
    if not active:
        return {}
    sample_ids = {active[0]["cue_id"], active[len(active) // 2]["cue_id"]}
    plan = {}
    for row in active:
        if row["cue_id"] not in sample_ids and not row["flags"]:
            continue
        start, end = max(0, row["start_s"]), min(timeline.duration, row["end_s"])
        first, last = timeline.frames_in(start, end)
        index = timeline.frame_at((start + end) / 2)
        plan[row["cue_id"]] = min(last, max(first, index)) if first <= last else index
    return plan


def _sample(video: Path, indices: set[int], timeline: _Timeline,
            size: tuple[int, int]) -> dict[int, SampledFrame]:
    """Ask the shared select pass for the decoded frame timestamps via showinfo."""
    from process_utils import hidden_run

    ordered = sorted(indices)
    pts: list[float] = []
    stderr_tail = ""

    def with_pts(argv: list[str], *, timeout: float):
        nonlocal stderr_tail
        argv[argv.index("-v") + 1] = "info"
        argv[argv.index("-vf") + 1] += ",showinfo=checksum=0"
        result = hidden_run(argv, timeout=timeout, text=False)
        pts.extend(float(value) for value in _SHOWINFO_PTS.findall(result.stderr or b""))
        if result.returncode:
            stderr_tail = (result.stderr or b"").decode(errors="replace")[-300:].strip()
        return result

    result = sample_frames(video, [index / timeline.fps for index in ordered], fps=timeline.fps,
                           size=size, fit="stretch", nb_frames=timeline.frames, run=with_pts)
    if not result.ok or len(pts) != len(ordered) or any(frame is None for frame in result.frames):
        reason = stderr_tail or result.error or "missing frames/PTS"
        raise ValueError(f"FFmpeg could not sample all packet frames with PTS ({reason})")
    frames = {}
    for index, frame, timestamp in zip(ordered, result.frames, pts):
        frame.timestamp_s = timestamp
        frames[index] = frame
    return frames


def _pillow():
    """Import Pillow lazily so headless imports fail with a clear message."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as exc:
        raise ValueError("Pillow is required to build multimodal acceptance packets") from exc
    return Image, ImageDraw, ImageFont


def _badge(draw, xy: tuple[int, int], text: str, size: int) -> None:
    _, _, ImageFont = _pillow()
    font = ImageFont.load_default(size=size)
    x, y = xy
    _, _, right, bottom = draw.textbbox(xy, text, font=font)
    draw.rectangle((x - 4, y - 2, right + 4, bottom + 3), fill="#10141c")
    draw.text(xy, text, fill="white", font=font)


def _tile(frame: SampledFrame, size: tuple[int, int], title: str, timing: str):
    Image, ImageDraw, _ = _pillow()
    image = Image.new("RGB", size, "#10141c")
    thumbnail = frame.to_pil()
    thumbnail.thumbnail((size[0], size[1] - 42), Image.Resampling.LANCZOS)
    image.paste(thumbnail, ((size[0] - thumbnail.width) // 2, 0))
    draw = ImageDraw.Draw(image)
    _badge(draw, (8, size[1] - 40), title, 14)
    _badge(draw, (8, size[1] - 21), timing, 14)
    return image


def _write_sheets(out: Path, frames: dict[int, SampledFrame], contact: list[dict], hooks: list[dict]) -> None:
    Image, _, _ = _pillow()
    example = next(iter(frames.values()))
    vertical = example.height > example.width
    tile_size = (220, 402) if vertical else (320, 222)
    tiles = []
    for row in contact:
        frame = frames[row["frame_index"]]
        title = f"{row['shot_id'] or 'Timeline'} / {row['position']}"
        tile = _tile(frame, tile_size, title, f"PTS {frame.timestamp_s:.3f} s")
        tiles.append(SampledFrame(frame.index, frame.timestamp_s, *tile_size, "rgb24", tile.tobytes()))
    if not write_contact_sheet(tiles, out / "contact-sheet.png", tile_size):
        raise OSError("could not write the packet contact sheet")

    tile_size = (170, 330) if vertical else (230, 172)
    strip = Image.new("RGB", (tile_size[0] * len(hooks), tile_size[1]), "#10141c")
    for index, row in enumerate(hooks):
        frame = frames[row["frame_index"]]
        tile = _tile(frame, tile_size, f"Hook {row['requested_s']:.1f} s", f"PTS {frame.timestamp_s:.3f} s")
        strip.paste(tile, (index * tile_size[0], 0))
    strip.save(out / "hook-strip.png")


def _pixel_box(box, size: tuple[int, int], pad: int = 0) -> tuple[int, int, int, int]:
    width, height = size
    x0, y0, x1, y1 = box
    return (max(0, math.floor(x0 * width) - pad), max(0, math.floor(y0 * height) - pad),
            min(width, math.ceil(x1 * width) + pad), min(height, math.ceil(y1 * height) + pad))


def _overlay(frame: SampledFrame, platform: str, cues: list[dict], colliding: set[int], path: Path) -> None:
    Image, ImageDraw, _ = _pillow()
    image = frame.to_pil().convert("RGBA")
    layer = Image.new("RGBA", image.size)
    draw = ImageDraw.Draw(layer)
    width, height = image.size
    for region in HUD_PROFILES[platform]["forbidden_regions"]:
        color = (255, 163, 57) if region["name"].startswith("top_") else (255, 62, 79)
        polygon = [(round(x * (width - 1)), round(y * (height - 1))) for x, y in region["polygon"]]
        draw.polygon(polygon, fill=(*color, 72), outline=(*color, 235), width=max(1, width // 360))
    for row in cues:
        if row["start_s"] is None or row["end_s"] is None or not row["start_s"] <= frame.timestamp_s < row["end_s"]:
            continue
        box = _pixel_box(row["box"] or SRT_SEARCH_AREA, image.size)
        color = "#ff525f" if row["cue_id"] in colliding else "#66fcda"
        draw.rectangle(box, outline=color, width=max(2, width // 220))
        label = "ASS estimate" if row["box"] else "SRT search area"
        _badge(draw, (box[0] + 5, box[1] - 19), f"Cue {row['cue_id']} / {label}", max(11, width // 68))
    image = Image.alpha_composite(image, layer).convert("RGB")
    draw = ImageDraw.Draw(image)
    _badge(draw, (8, 5), HUD_STAMP, max(9, min(34, width // 21)))
    _badge(draw, (8, max(24, width // 18)), f"{platform} / PTS {frame.timestamp_s:.3f} s", max(10, width // 60))
    image.save(path)


def build_multimodal_packet(video: Path, out_dir: Path, *, storyboard: Path | None = None,
                            captions: Path | None = None, platforms: list[str] | None = None) -> dict:
    """Build a packet in a new or empty directory. Existing evidence is preserved."""
    _pillow()
    video = Path(video).resolve(strict=True)
    out = Path(out_dir).absolute()
    storyboard = Path(storyboard).resolve(strict=True) if storyboard is not None else None
    captions = Path(captions).resolve(strict=True) if captions is not None else None
    if out.is_symlink() or (out.exists() and (not out.is_dir() or any(out.iterdir()))):
        raise FileExistsError(f"packet output must be a new or empty directory: {out}")
    inputs = [path for path in (video, storyboard, captions) if path is not None]
    input_keys = {path: file_key(path) for path in inputs}
    cache = HashCache()
    video_sha = sha256_file(video, cache)
    facts = probe_media(video)
    media_facts = facts.as_dict()
    stream = primary_video_stream(media_facts)
    if stream is None:
        raise ValueError("packet requires a video stream")
    width, height, ratio = display_geometry(stream)
    size = (width, height)
    timeline = _timeline(stream, facts.format)
    orientation = "vertical" if height > width else "horizontal"
    targets = list(dict.fromkeys(platforms)) if platforms is not None else [
        key for key, profile in HUD_PROFILES.items() if profile["orientation"] == orientation]
    if not targets or any(platform not in HUD_PROFILES for platform in targets):
        raise ValueError(f"unknown or empty HUD platform list: {targets}")

    shot_rows, contact = _shot_plan(storyboard, timeline)
    scan = single_pass_scan(video, facts=facts)
    if not scan.ok:
        raise ValueError(f"FFmpeg diagnostic scan failed: {scan.error_tail}")
    summary = _subtitle_summary(captions, size, shot_rows, targets, timeline, scan.audio.speech_intervals)
    cue_rows = summary["cues"]
    crops = _crop_plan(cue_rows, timeline)
    hooks = [{"requested_s": time_s, "frame_index": timeline.frame_at(time_s)} for time_s in HOOK_TIMES]
    representative = next(iter(crops.values()), timeline.frame_at(timeline.duration / 2))
    overlay_indices = {}
    for platform, finding in summary["hud_collisions"].items():
        overlay_indices[platform] = next(
            (crops[row["cue_id"]] for row in finding["collisions"] if row["cue_id"] in crops), representative)
    indices = {row["frame_index"] for row in contact + hooks} | set(crops.values()) | set(overlay_indices.values())
    frames = _sample(video, indices, timeline, size)
    for row in contact + hooks:
        row["pts_s"] = frames[row["frame_index"]].timestamp_s

    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".multimodal-", dir=out.parent) as staging:
        target = Path(staging) / "packet"
        crop_dir = target / "subtitle-crops"
        crop_dir.mkdir(parents=True)
        _write_sheets(target, frames, contact, hooks)
        for platform, index in overlay_indices.items():
            finding = summary["hud_collisions"][platform]
            colliding = {row["cue_id"] for row in finding["collisions"]}
            finding["overlay_pts_s"] = frames[index].timestamp_s
            _overlay(frames[index], platform, cue_rows, colliding, target / f"hud-overlay-{platform}.png")
        for cue_id, index in crops.items():
            row = cue_rows[cue_id - 1]
            frame = frames[index]
            box = _pixel_box(row["box"] or SRT_SEARCH_AREA, size, pad=max(8, min(size) // 24))
            crop = crop_dir / f"cue-{cue_id:04d}.png"
            frame.to_pil().crop(box).save(crop)
            row.update(crop_path=crop.relative_to(target).as_posix(), crop_box_px=box,
                       crop_pts_s=frame.timestamp_s)
            if not row["start_s"] <= frame.timestamp_s < row["end_s"]:
                row["flags"].append("CROP_PTS_OUTSIDE_CUE")

        phase = scan.audio.mono_phase
        media_facts["format"]["filename"] = video.name
        packet = {
            "schema": SCHEMA, "video_sha256": video_sha, "media_facts": media_facts,
            "storyboard_sha256": sha256_file(storyboard, cache) if storyboard else None,
            "captions_sha256": sha256_file(captions, cache) if captions else None,
            "display": {"width": width, "height": height, "aspect_ratio": ratio}, "platforms": targets,
            "sample_clock": "frame-index selection using ffprobe FPS; labels show decoded FFmpeg PTS",
            "contact_samples": contact, "hook_samples": hooks, "shots": shot_rows,
            "audio_telemetry": {
                "has_audio": scan.audio.has_audio, "lufs_i": scan.audio.loudness_lufs,
                "true_peak_dbtp": scan.audio.true_peak_dbfs,
                "mono_loss_db": phase.get("peak_window_loss_db"),
                "mono_cancellation_flagged": phase.get("sustained_loss") if phase.get("available") else None,
                "mono_phase_status": phase.get("status") or phase.get("reason"),
                "silence_windows": scan.audio.silence_intervals,
            },
            "video_diagnostics": {"black_windows": scan.black_intervals, "freeze_windows": scan.freeze_intervals},
            "subtitle_summary": summary,
            "artifacts": [{"path": path.relative_to(target).as_posix(), "sha256": sha256_file(path, cache)}
                          for path in sorted(target.rglob("*.png"))],
            "rubric_template": {
                "criteria": {criterion: {"verdict": "NOT_OBSERVED", "allowed_verdicts": VERDICTS,
                                         "evidence": []} for criterion in CRITERIA},
                "production_ready": False, "publish_authorized": False,
            },
        }
        if any(file_key(path) != input_keys[path] for path in inputs):
            raise OSError("packet input changed during generation")
        (target / "packet.json").write_text(json.dumps(packet, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                                            encoding="utf-8")
        if out.is_dir() and not out.is_symlink():
            out.rmdir()  # Windows rename requires an absent target. rmdir refuses nonempty directories.
        target.rename(out)
    return packet
