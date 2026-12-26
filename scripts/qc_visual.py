#!/usr/bin/env python3
"""Visual QC: single-pass frame sampling, contact sheet and shot reuse evidence.

Every sampled frame is decoded in **one** FFmpeg ``select`` pass and analysed in
memory with Pillow (dark-pixel ratio, dHash, content-band delta, contact sheet).
The old per-frame extraction/black-check ffmpeg loops are gone.

Output:
  projects/<slug>/receipts/visual-qc.json
  projects/<slug>/receipts/visual-contact-sheet.png (gitignored)

Usage:
  python scripts/qc_visual.py projects/easel-review
  python scripts/qc_visual.py projects/easel-review --video easel.mp4
"""

import argparse
import json
import os
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from subprocess import TimeoutExpired

from process_utils import hidden_run

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contentops.media import visual_evidence as _visual  # noqa: E402
from contentops.media.probe import probe_media, sha256_file  # noqa: E402

SAMPLE_FRACTIONS = [0.05, 0.15, 0.25, 0.35, 0.45, 0.55, 0.65, 0.75, 0.85, 0.95]
THUMB_W = 320
THUMB_H = 569  # 9:16

# TECHNICAL_PASS means only "the media decodes and its A/V parameters are sane".
# Editorial checks (real_evidence_present, real_source_ratio, duration_range,
# voice_quality_declared ...) live in canonical QC's ``overall`` but must never
# downgrade or upgrade this technical verdict.
TECHNICAL_CHECK_IDS = (
    "file_size",
    "ffprobe_parse",
    "video_timeline_coverage",
    "resolution",
    "aspect_ratio_9_16",
    "video_codec_h264",
    "audio_present",
    "audio_codec_aac",
    "voice_not_silence",
)


def _run_media(argv, *, timeout=120):
    """Route compatibility helpers through the shared subprocess layer."""
    import process_utils  # noqa: PLC0415
    return process_utils.hidden_run(argv, timeout=timeout)


def file_sha256(path: Path) -> str | None:
    """Bind the QC receipt to the exact bytes it graded."""
    if not path.is_file():
        return None
    return sha256_file(path)


def technical_state(canonical_qc: dict) -> str:
    """Derive the technical layer from media checks, not from QC ``overall``.

    A content-evidence WARN (e.g. ``real_evidence_present``) leaves ``overall``
    at WARN even when every decodability check passed. Reporting that file as
    TECHNICAL_PENDING would be wrong; reporting it as editorial approval would
    be dishonest. Missing checks stay PENDING, never a silent pass.
    """
    rows = canonical_qc.get("checks") or []
    by_id = {row.get("id"): row for row in rows if isinstance(row, dict)}
    if not by_id:
        return "TECHNICAL_PENDING"
    required = list(TECHNICAL_CHECK_IDS)
    if "aspect_ratio_16_9" in by_id:
        if "aspect_ratio_9_16" in by_id:
            return "TECHNICAL_FAIL"
        required[required.index("aspect_ratio_9_16")] = "aspect_ratio_16_9"
    failed = [cid for cid in required
              if cid in by_id and by_id[cid].get("ok") is not True]
    missing = [cid for cid in required if cid not in by_id]
    if failed:
        return "TECHNICAL_FAIL"
    if missing:
        return "TECHNICAL_PENDING"
    return "TECHNICAL_PASS"


def human_review_states(project: Path, video: Path | None = None) -> tuple[str, str]:
    """Reuse the same real human-review predicate as video handoff."""
    from contentops.workflow.m5_review_stage import current_human_review
    if video is None or not current_human_review(project, ROOT, video=video)["approved"]:
        return "CONTENT_REVIEW_PENDING", "PENDING_HUMAN_APPROVAL"
    # Even a qualified human content review does not record an external post.
    return "CONTENT_REVIEWED", "PUBLICATION_NOT_RECORDED"


def _probe_facts(path: Path) -> dict:
    try:
        return probe_media(path, timeout=30).as_dict()
    except (OSError, ValueError, TimeoutExpired):
        return {}


def ffprobe_duration(path: Path) -> float:
    try:
        return float(_probe_facts(path).get("format", {}).get("duration", 0))
    except (OSError, TypeError, ValueError, TimeoutExpired):
        return 0.0


def _video_stream(facts: dict) -> dict:
    from contentops.media.video_qc import primary_video_stream
    return primary_video_stream(facts) or {}


def _video_rate(facts: dict) -> float | None:
    stream = _video_stream(facts)
    return (_visual.normalise_rate(stream.get("avg_frame_rate"))
            or _visual.normalise_rate(stream.get("r_frame_rate")))


def _nb_frames(facts: dict) -> int | None:
    stream = _video_stream(facts)
    try:
        value = int(stream.get("nb_frames"))
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def extract_frame(video: Path, timestamp: float, out_png: Path,
                  thumb_size: tuple[int, int] = (THUMB_W, THUMB_H)) -> bool:
    """Compatibility helper: extract one frame with a visible-proportion tile."""
    if out_png.exists():
        return False
    facts = _probe_facts(video)
    sampled = _visual.sample_frames(
        video, [float(timestamp)], fps=_video_rate(facts), size=thumb_size,
        pixel_format="rgb24", fit="pad", nb_frames=_nb_frames(facts), timeout=60)
    frame = next((item for item in sampled.frames if item is not None), None)
    if frame is None:
        return False
    return _visual.write_contact_sheet([frame], out_png, thumb_size)


def check_black_frame(png_path: Path) -> dict:
    """Check if a frame is mostly black (all pixels very dark)."""
    return _visual.black_frame_metrics_from_path(Path(png_path))


def difference_hash(png_path: Path) -> str | None:
    """Return a 64-bit difference hash for repeat-frame screening."""
    try:
        from PIL import Image
        with Image.open(png_path) as source:
            pixels = list(source.convert("L").resize((9, 8)).getdata())
    except (OSError, ImportError):
        return None
    value = 0
    for row in range(8):
        offset = row * 9
        for column in range(8):
            value = (value << 1) | (
                1 if pixels[offset + column] > pixels[offset + column + 1] else 0)
    return f"{value:016x}"


def hamming_distance(left: str | None, right: str | None) -> int | None:
    if not left or not right:
        return None
    try:
        return (int(left, 16) ^ int(right, 16)).bit_count()
    except ValueError:
        return None


# The near-duplicate screen is unchanged (3/64 dHash bits). The new release
# evidence below only makes the decision stricter; it never relaxes this gate.
NEAR_DUPLICATE_DHASH_MAX = 3
MIN_CONTENT_HASH_DELTA = 12      # /240 content-band dHash bits
MIN_CONTENT_MAE = 4.0            # mean absolute grayscale delta in content band
CONTENT_BAND_TOP = _visual.CONTENT_BAND_TOP
CONTENT_BAND_BOTTOM = _visual.CONTENT_BAND_BOTTOM


def content_region_delta(left: Path, right: Path) -> tuple[int | None, float | None]:
    """Measure real frame content change, excluding title and caption bands.

    A changed subtitle, a highlight box or a zoom on the same screenshot must
    not be mistaken for new visual content, so only the content band is used.
    """
    try:
        from PIL import Image, ImageChops, ImageStat
        with Image.open(left) as a_raw, Image.open(right) as b_raw:
            a, b = a_raw.convert("L"), b_raw.convert("L")
            width, height = a.size
            box = (0, int(height * CONTENT_BAND_TOP), width,
                   int(height * CONTENT_BAND_BOTTOM))
            a, b = a.crop(box), b.crop(box)
            small_a = list(a.resize((16, 16)).getdata())
            small_b = list(b.resize((16, 16)).getdata())
            bits_a = [1 if small_a[y * 16 + x] > small_a[y * 16 + x + 1] else 0
                      for y in range(16) for x in range(15)]
            bits_b = [1 if small_b[y * 16 + x] > small_b[y * 16 + x + 1] else 0
                      for y in range(16) for x in range(15)]
            delta = sum(x != y for x, y in zip(bits_a, bits_b))
            mae = round(ImageStat.Stat(ImageChops.difference(a, b)).mean[0], 2)
            return delta, mae
    except (OSError, ImportError, ValueError):
        return None, None


def source_asset_ids(receipts: Path) -> dict[str, str]:
    """Read the renderer-recorded source asset for each placement.

    motion-stage.json is written by the renderer, not by copy text, so editing
    a ``variation`` string cannot change this evidence.
    """
    path = receipts / "motion-stage.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    result = {}
    for row in data.get("shots") or []:
        if not isinstance(row, dict):
            continue
        placement, anchor = row.get("placement_id"), row.get("source_asset_id")
        if isinstance(placement, str) and isinstance(anchor, str) and anchor:
            result[placement] = anchor
    return result


def source_asset_for(shot: dict, shot_id: str, anchors: dict[str, str]) -> str | None:
    """Resolve legacy placement ids (e.g. huashu-P-02 -> P-02) as well."""
    for key in (shot.get("placement_id"), shot_id, shot.get("asset_id")):
        if isinstance(key, str) and key in anchors:
            return anchors[key]
    asset = shot.get("asset_id")
    if isinstance(asset, str) and asset.startswith("huashu-") \
            and asset[len("huashu-"):] in anchors:
        return anchors[asset[len("huashu-"):]]
    return None


def structured_region(shot: dict) -> tuple | None:
    """Accept only numeric crop/ocr regions; prose is never visual evidence."""
    raw = shot.get("crop") or shot.get("ocr_region")
    if isinstance(raw, (list, tuple)) and len(raw) == 4 \
            and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in raw):
        return tuple(round(float(v), 4) for v in raw)
    if isinstance(raw, dict) and all(
            k in raw and isinstance(raw[k], (int, float)) and not isinstance(raw[k], bool)
            for k in ("x", "y", "w", "h")):
        return tuple(round(float(raw[k]), 4) for k in ("x", "y", "w", "h"))
    return None


def _reuse_evidence(previous: dict, current: dict) -> tuple[bool, list[str], list[str]]:
    """Release a repeated placement only on verifiable visual evidence."""
    prev_anchor = previous.get("source_asset_id")
    cur_anchor = current.get("source_asset_id")
    same_anchor = bool(prev_anchor and cur_anchor and prev_anchor == cur_anchor)
    region_changed = bool(previous.get("crop_region") and current.get("crop_region")
                          and previous["crop_region"] != current["crop_region"])
    delta = current.get("content_hamming_delta")
    mae = current.get("content_mae")
    measured_change = (isinstance(delta, int) and not isinstance(delta, bool)
                       and delta >= MIN_CONTENT_HASH_DELTA
                       and isinstance(mae, (int, float)) and not isinstance(mae, bool)
                       and mae >= MIN_CONTENT_MAE)
    basis: list[str] = []
    gaps: list[str] = []
    if prev_anchor and cur_anchor and prev_anchor != cur_anchor:
        basis.append("distinct_source_asset_id")
    elif same_anchor:
        gaps.append("same_source_asset_id")
    else:
        gaps.append("source_asset_id_unavailable")
    if region_changed:
        basis.append("structured_crop_or_ocr_region")
    if measured_change:
        basis.append("measured_frame_content_change")
    else:
        gaps.append("no_measured_frame_content_change")
    if previous.get("evidence_ref") and current.get("evidence_ref") \
            and previous["evidence_ref"] != current["evidence_ref"]:
        basis.append("distinct_evidence_ref")
    # A prose ``variation`` difference is recorded for review but is never
    # sufficient. Same-anchor reuse additionally needs a real structured
    # crop/OCR focus change, not an animation or a rewritten caption.
    allowed = measured_change and (
        (bool(prev_anchor) and bool(cur_anchor) and not same_anchor)
        or region_changed
    )
    return bool(allowed), basis, gaps


def _shot_reuse_issues(rows: list[dict]) -> list[dict]:
    """Flag adjacent repeated assets/frames unless visual change is verifiable."""
    issues = []
    for previous, current in zip(rows, rows[1:]):
        same_source = bool(
            (previous.get("asset_id") and previous.get("asset_id") == current.get("asset_id"))
            or (previous.get("source_sha256")
                and previous.get("source_sha256") == current.get("source_sha256"))
        )
        prev_anchor = previous.get("source_asset_id")
        cur_anchor = current.get("source_asset_id")
        same_anchor = bool(prev_anchor and cur_anchor and prev_anchor == cur_anchor)
        distance = hamming_distance(previous.get("frame_dhash"), current.get("frame_dhash"))
        similar_frame = distance is not None and distance <= NEAR_DUPLICATE_DHASH_MAX
        if not (same_source or same_anchor or similar_frame):
            continue
        allowed, basis, gaps = _reuse_evidence(previous, current)
        issue = {
            "type": "REPEATED_SOURCE_WITHOUT_PURPOSE" if (same_source or same_anchor)
                    else "NEAR_DUPLICATE_FRAME",
            "start_s": current.get("start_s"),
            "end_s": current.get("end_s"),
            "shot_id": current.get("shot_id"),
            "previous_shot_id": previous.get("shot_id"),
            "asset_id": current.get("asset_id"),
            "previous_asset_id": previous.get("asset_id"),
            "source_asset_id": cur_anchor,
            "previous_source_asset_id": prev_anchor,
            "frame_hamming_distance": distance,
            "content_hamming_delta": current.get("content_hamming_delta"),
            "content_mae": current.get("content_mae"),
            "crop_region": current.get("crop_region"),
            "previous_crop_region": previous.get("crop_region"),
            "evidence_basis": basis,
            "evidence_gaps": gaps,
            "state": "ALLOWED_WITH_VERIFIED_VISUAL_EVIDENCE" if allowed else "FAIL",
            "variation": str(current.get("variation") or "").strip() or None,
        }
        issues.append(issue)
    return issues


def _shot_contact(project: Path, video: Path, storyboard_path: Path,
                  receipts: Path, thumb_size: tuple[int, int] = (THUMB_W, THUMB_H)) -> dict:
    """Sample one frame per storyboard placement in one pass and diagnose reuse."""
    try:
        storyboard = json.loads(storyboard_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"state": "UNAVAILABLE", "reason": "storyboard is unreadable", "shots": []}
    shots = storyboard.get("shots")
    if not isinstance(shots, list) or not shots:
        return {"state": "UNAVAILABLE", "reason": "storyboard has no shots", "shots": []}
    rows = []
    frames = []
    sheet_frames = []
    cursor = 0.0
    receipts.mkdir(parents=True, exist_ok=True)
    anchors = source_asset_ids(project / "receipts")
    plan = []
    for index, shot in enumerate(shots):
        if not isinstance(shot, dict):
            continue
        try:
            duration = float(shot.get("duration_s") or shot.get("duration") or 0)
        except (TypeError, ValueError):
            duration = 0.0
        try:
            start = float(shot.get("start", cursor))
        except (TypeError, ValueError):
            start = cursor
        try:
            end = float(shot.get("end", start + duration))
        except (TypeError, ValueError):
            end = start + duration
        if end <= start:
            end = start + duration
        sample_at = start + max(0.01, end - start) / 2
        plan.append((index, shot, start, end, sample_at))
        cursor = end

    facts = _probe_facts(video) if video.is_file() else {}
    sampled = None
    if plan and video.is_file():
        sampled = _visual.sample_frames(
            video, [item[4] for item in plan], fps=_video_rate(facts),
            size=thumb_size, pixel_format="rgb24", fit="pad",
            nb_frames=_nb_frames(facts), timeout=120)

    previous_frame = None
    with tempfile.TemporaryDirectory() as temp:
        temp_path = Path(temp)
        for position, (index, shot, start, end, sample_at) in enumerate(plan):
            frame = None
            if sampled is not None and position < len(sampled.frames):
                frame = sampled.frames[position]
            frame_path = temp_path / f"shot-{index:03d}.png"
            extracted = bool(frame is not None and _visual.write_contact_sheet(
                [frame], frame_path, thumb_size))
            source_ref = str(shot.get("source") or shot.get("image") or shot.get("video") or "")
            if source_ref.startswith("project://"):
                source_path = project / source_ref[len("project://"):]
            else:
                source_path = ROOT / source_ref
            source_digest = file_sha256(source_path)
            shot_id = shot.get("shot_id") or f"shot-{index + 1:03d}"
            content_delta, content_mae = (None, None)
            if extracted and previous_frame is not None and frame is not None:
                content_delta, content_mae = _visual.content_region_delta_frames(
                    previous_frame, frame)
            row = {
                "shot_id": shot_id,
                "segment_id": shot.get("segment_id"),
                "start_s": round(start, 3), "end_s": round(end, 3),
                "asset_id": shot.get("asset_id"),
                "source_asset_id": source_asset_for(shot, shot_id, anchors),
                "visual_role": shot.get("visual_role"),
                "evidence_ref": shot.get("evidence_ref"),
                "variation": shot.get("variation"),
                "crop_region": structured_region(shot),
                "source_sha256": source_digest,
                "frame_dhash": _visual.difference_hash_frame(frame) if extracted and frame else None,
                "content_hamming_delta": content_delta,
                "content_mae": content_mae,
                "frame_extracted": bool(extracted),
            }
            rows.append(row)
            if extracted and frame is not None:
                named = receipts / f"shot-contact-{index + 1:03d}.png"
                named.write_bytes(frame_path.read_bytes())
                frames.append(named)
                sheet_frames.append(frame)
                previous_frame = frame
    issues = _shot_reuse_issues(rows)
    unresolved = [issue for issue in issues if issue["state"] == "FAIL"]
    missing_metadata = [row for row in rows if not row.get("visual_role")
                        or (row.get("visual_role") == "proof" and not row.get("evidence_ref"))]
    contact = receipts / "visual-shot-contact-sheet.png"
    sheet_written = bool(sheet_frames) and _visual.write_contact_sheet(
        sheet_frames, contact, thumb_size)
    complete = sheet_written and len(frames) == len(shots) == len(rows)
    return {
        "state": "VISUAL_FAIL" if unresolved or missing_metadata or not complete else "VISUAL_PASS",
        "shot_count": len(rows),
        "sampled_frames": len(frames),
        "contact_sheet": contact.relative_to(project).as_posix() if sheet_written else None,
        "contact_sheet_sha256": file_sha256(contact) if sheet_written else None,
        "issues": issues,
        "missing_role_or_evidence_metadata": [row["shot_id"] for row in missing_metadata],
        "shots": rows,
    }


def build_contact_sheet(frames: list[Path], out_png: Path,
                        thumb_size: tuple[int, int] = (THUMB_W, THUMB_H)) -> bool:
    """Build only from current extracted frames; an exit-0/empty write is not a sheet."""
    if not frames:
        return False
    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".contact-", dir=out_png.parent) as temporary:
        candidate = Path(temporary) / "current.png"
        if not _build_contact_sheet(frames, candidate, thumb_size):
            return False
        if not candidate.is_file() or candidate.stat().st_size <= 8:
            return False
        with candidate.open("rb") as source:
            if source.read(8) != b"\x89PNG\r\n\x1a\n":
                return False
        checked = _run_media(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i",
                              str(candidate), "-frames:v", "1", "-f", "null", "-"], timeout=30)
        if checked.returncode != 0:
            return False
        os.replace(candidate, out_png)
        return True


def _build_contact_sheet(frames: list[Path], out_png: Path, thumb_size: tuple[int, int]) -> bool:
    """Arrange frames into a grid contact sheet directly with Pillow."""
    if not frames:
        return False
    return _visual.write_contact_sheet(frames, out_png, thumb_size)


def qc_visual(project: Path, target: str = "") -> dict:
    """Share the producer's project lock, without granting a standalone approval."""
    from contentops.workflow.m5_transaction import quality, VideoTransactionError
    try:
        with quality(project, target) as (video, receipts, diagnostic):
            return _qc_visual(project.resolve(), video, receipts, diagnostic)
    except (VideoTransactionError, OSError) as exc:
        return {"status": "BLOCKED", "reason": str(exc),
                "production_ready": False, "publish_authorized": False}


def _qc_visual(project: Path, video: Path, receipts: Path, diagnostic: bool) -> dict:
    result = {
        "project": str(project),
        "video": str(video),
        "video_sha256": file_sha256(video),
        "checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "frames": [],
    }

    if diagnostic:
        result.update({"diagnostic_only": True, "production_ready": False,
                       "publish_authorized": False,
                       "receipt_scope": "project://" + receipts.relative_to(project).as_posix()})

    if not video.exists():
        result["status"] = "FAIL"
        result["reason"] = f"video not found: {video}"
        return result

    from qc_video import _expected_canvas
    try:
        width, height, _ = _expected_canvas(project)
    except ValueError as exc:
        result.update(status="BLOCKED", reason=str(exc))
        return result
    thumb_size = (568, 320) if width > height else (THUMB_W, THUMB_H)
    result["sample_tile_size"] = list(thumb_size)
    facts = _probe_facts(video)
    try:
        duration = float(facts.get("format", {}).get("duration", 0))
    except (TypeError, ValueError):
        duration = 0.0
    result["duration_sec"] = round(duration, 2)

    if duration < 1:
        result["status"] = "FAIL"
        result["reason"] = "video too short to sample"
        return result

    timestamps = [duration * fraction for fraction in SAMPLE_FRACTIONS]
    sampled = _visual.sample_frames(
        video, timestamps, fps=_video_rate(facts), size=thumb_size,
        pixel_format="rgb24", fit="pad", nb_frames=_nb_frames(facts), timeout=120)
    frames_data = []
    extracted_frames = []
    sheet_ok = False
    for index, fraction in enumerate(SAMPLE_FRACTIONS):
        timestamp = duration * fraction
        frame = sampled.frames[index] if index < len(sampled.frames) else None
        if frame is not None:
            black = _visual.black_frame_metrics(frame)
            extracted_frames.append(frame)
            frames_data.append({
                "index": index,
                "timestamp_sec": round(timestamp, 2),
                "fraction": fraction,
                "black_frame": black.get("is_black"),
                "dark_ratio": black.get("dark_ratio"),
            })
        else:
            frames_data.append({
                "index": index,
                "timestamp_sec": round(timestamp, 2),
                "fraction": fraction,
                "error": "extraction failed",
            })

    result["frames"] = frames_data

    sheet_path = receipts / "visual-contact-sheet.png"
    if extracted_frames:
        sheet_ok = _visual.write_contact_sheet(extracted_frames, sheet_path, thumb_size)
        result["contact_sheet"] = str(sheet_path) if sheet_ok else None
        result["contact_sheet_sha256"] = file_sha256(sheet_path) if sheet_ok else None

    # Summary
    black_count = sum(1 for f in frames_data if f.get("black_frame") is True)
    extract_fail = sum(1 for f in frames_data if "error" in f)
    result["summary"] = {
        "total_samples": len(SAMPLE_FRACTIONS),
        "extracted": len(SAMPLE_FRACTIONS) - extract_fail,
        "black_frames": black_count,
        "extraction_failures": extract_fail,
    }

    storyboard_path = project / "script" / "storyboard.json"
    if storyboard_path.is_file():
        # Keep each attempt's optional per-shot images: the old reviewed
        # storyboard contact sheet must remain intact even on a failed attempt.
        from contentops.workflow.m5_transaction import _dir, STATE_DIR
        shot_dir = _dir(project, STATE_DIR / "visual-shots" / uuid.uuid4().hex)
        shot_content = _shot_contact(project, video, storyboard_path, shot_dir, thumb_size)
    else:
        shot_content = {"state": "UNAVAILABLE", "reason": "storyboard not found"}
    result["shot_content_qc"] = shot_content
    if not sheet_ok:
        result.update(status="BLOCKED", reason="no current contact sheet")
    elif shot_content.get("state") == "VISUAL_FAIL":
        result["status"] = "FAIL"
    elif black_count > 2 or extract_fail > 3:
        result["status"] = "WARN"
    else:
        result["status"] = "PASS"

    canonical_qc = project / "receipts" / f"qc-report-{video.stem}.json"
    try:
        canonical = json.loads(canonical_qc.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        canonical = {}
    if (canonical.get("graded_video_sha256") != result["video_sha256"]
            or canonical.get("graded_target") != f"project://final/{video.name}"):
        canonical = {}
    technical = technical_state(canonical)
    content, publication = human_review_states(project, video)
    # A changed input or a retained report is never a fresh sampling result.
    if result["video_sha256"] != file_sha256(video):
        result.update({"status": "BLOCKED", "reason": "visual QC input changed"})
        content, publication = "CONTENT_REVIEW_PENDING", "PENDING_HUMAN_APPROVAL"
    result["quality_states"] = {
        "technical": technical,
        "visual": shot_content.get("state", "VISUAL_PENDING"),
        "content": content,
        "publication": publication,
    }
    result["quality_state_basis"] = {
        "technical_check_ids": [
            ("aspect_ratio_16_9" if check == "aspect_ratio_9_16"
             and any(c.get("id") == "aspect_ratio_16_9" for c in canonical.get("checks", []))
             else check) for check in TECHNICAL_CHECK_IDS],
        "technical_source": "canonical qc-report checks (media decodability only; not overall)",
        "publication_source": "current target, file, Bundle, storyboard and named scored human review; never an upload grant",
        "canonical_qc_overall": canonical.get("overall"),
    }

    # Write JSON receipt
    out_json = receipts / "visual-qc.json"
    out_json.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

    return result


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description="Visual QC: frame sampling and contact sheet")
    p.add_argument("project", help="project dir, e.g. projects/easel-review")
    p.add_argument("--video", default="", help="which render: easel.mp4 | fallback.mp4 | <file>")
    args = p.parse_args()
    project = Path(args.project)
    if not project.is_absolute():
        project = (ROOT / args.project).resolve()
    result = qc_visual(project, target=args.video)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result.get("status") in ("PASS", "WARN") else 1


if __name__ == "__main__":
    sys.exit(main())
