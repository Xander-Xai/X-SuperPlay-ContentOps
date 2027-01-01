#!/usr/bin/env python3
"""Visual QC: sample frames and generate contact sheet.

Extracts frames at fixed intervals from a video, arranges them into
a contact sheet image for quick visual review. Also checks for
black frames and blank frames.

Output:
  projects/<slug>/receipts/visual-qc.json
  projects/<slug>/receipts/visual-contact-sheet.png (gitignored)

Usage:
  python scripts/qc_visual.py projects/<slug>
  python scripts/qc_visual.py projects/<slug> --video <slug>.mp4
"""

import argparse
import hashlib
import json
import math
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from process_utils import hidden_run

ROOT = Path(__file__).resolve().parents[1]
for _candidate in (ROOT / "src", ROOT / "scripts"):
    if str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

SAMPLE_FRACTIONS = [0.05, 0.15, 0.25, 0.35, 0.45, 0.55, 0.65, 0.75, 0.85, 0.95]
THUMB_LONG_EDGE = 576
# Review thumbnails retain the *display* aspect ratio, not a forced portrait cell.
THUMB_FILTER = (f"scale='if(gte(dar,1),{THUMB_LONG_EDGE},max(1,round({THUMB_LONG_EDGE}*dar)))':"
                f"'if(gte(dar,1),max(1,round({THUMB_LONG_EDGE}/dar)),{THUMB_LONG_EDGE})',setsar=1")
SHOT_SAMPLE_FRACTIONS = (("early", 0.15), ("mid", 0.50), ("late", 0.85))

# TECHNICAL_PASS means only "the media decodes and its A/V parameters are sane".
# Editorial checks (real_evidence_present, real_source_ratio, duration_range,
# voice_quality_declared ...) live in canonical QC's ``overall`` but must never
# downgrade or upgrade this technical verdict.
TECHNICAL_CHECK_IDS = (
    "file_size",
    "ffprobe_parse",
    "resolution",
    "aspect_ratio_9_16",
    "video_codec_h264",
    "audio_present",
    "audio_codec_aac",
    "voice_not_silence",
)


def file_sha256(path: Path) -> str | None:
    """Bind the QC receipt to the exact bytes it graded."""
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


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
    failed = [cid for cid in TECHNICAL_CHECK_IDS
              if cid in by_id and by_id[cid].get("ok") is not True]
    missing = [cid for cid in TECHNICAL_CHECK_IDS if cid not in by_id]
    if failed:
        return "TECHNICAL_FAIL"
    if missing:
        return "TECHNICAL_PENDING"
    return "TECHNICAL_PASS"


def human_review_states(project: Path) -> tuple[str, str]:
    """CONTENT/PUBLICATION layers come only from a real, complete human review.

    An absent, unsigned, unscored or non-approving human-review.json can never
    become PUBLISH_APPROVED, no matter how many technical/visual checks passed.
    """
    path = project / "receipts" / "human-review.json"
    try:
        review = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "CONTENT_REVIEW_PENDING", "PENDING_HUMAN_APPROVAL"
    approved = (
        isinstance(review, dict)
        and review.get("decision") == "APPROVED"
        and review.get("production_ready") is True
        and bool(review.get("reviewer"))
        and bool(review.get("reviewed_at"))
        and review.get("scores") is not None
    )
    if not approved:
        return "CONTENT_REVIEW_PENDING", "PENDING_HUMAN_APPROVAL"
    return "CONTENT_REVIEWED", "PUBLISH_APPROVED"


def ffprobe_duration(path: Path) -> float:
    r = hidden_run(
        ["ffprobe", "-v", "error", "-show_format", "-print_format", "json", str(path)],
        timeout=30,
    )
    try:
        return float(json.loads(r.stdout).get("format", {}).get("duration", 0))
    except Exception:
        return 0.0


def extract_frame(video: Path, timestamp: float, out_png: Path) -> bool:
    r = hidden_run(
        ["ffmpeg", "-y", "-ss", f"{timestamp:.3f}", "-i", str(video),
         "-frames:v", "1", "-vf", THUMB_FILTER,
         str(out_png)],
        timeout=60,
    )
    return r.returncode == 0 and out_png.exists() and out_png.stat().st_size > 0


def check_black_frame(png_path: Path) -> dict:
    """Check if a frame is mostly black (all pixels very dark)."""
    r = hidden_run(
        ["ffmpeg", "-i", str(png_path), "-f", "rawvideo", "-pix_fmt", "gray", "-"],
        timeout=30, text=False,
    )
    data = r.stdout
    if r.returncode or not data:
        return {"is_black": None, "reason": "could not read pixels"}
    dark = sum(1 for b in data if b < 16)
    ratio = dark / len(data)
    return {"is_black": ratio > 0.95, "dark_ratio": round(ratio, 4)}


def difference_hash(png_path: Path) -> str | None:
    """Return a 64-bit difference hash for repeat-frame screening."""
    try:
        from PIL import Image
        with Image.open(png_path) as source:
            pixels = list(source.convert("L").resize((9, 8)).getdata())
    except (OSError, ImportError):
        return None
    bits = []
    for row in range(8):
        offset = row * 9
        bits.extend(1 if pixels[offset + column] > pixels[offset + column + 1] else 0
                    for column in range(8))
    value = 0
    for bit in bits:
        value = (value << 1) | bit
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
CONTENT_BAND_TOP = 0.10
CONTENT_BAND_BOTTOM = 0.82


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
                  receipts: Path, *, offset_s: float = 0.0) -> dict:
    """Sample early/mid/late frames on the current final timeline.

    Reuse evidence still compares midpoints. Phase samples are review aids,
    not a claim that a motion transition or narrative has passed.
    """
    try:
        storyboard = json.loads(storyboard_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"state": "UNAVAILABLE", "reason": "storyboard is unreadable", "shots": []}
    shots = storyboard.get("shots")
    if not isinstance(shots, list) or not shots:
        return {"state": "UNAVAILABLE", "reason": "storyboard has no shots", "shots": []}
    rows = []
    frames = []
    cursor = 0.0
    incomplete_shots = []
    receipts.mkdir(parents=True, exist_ok=True)
    anchors = source_asset_ids(receipts)
    previous_frame: Path | None = None
    source_digests: dict[Path, str | None] = {}
    with tempfile.TemporaryDirectory() as temp:
        temp_path = Path(temp)
        for index, shot in enumerate(shots):
            if not isinstance(shot, dict):
                incomplete_shots.append(f"shot-{index+1:03d}")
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
            shot_id = shot.get("shot_id") or f"shot-{index + 1:03d}"
            if not (math.isfinite(start) and math.isfinite(end) and start >= 0.0 and end > start):
                incomplete_shots.append(shot_id)
                continue
            samples = []
            mid_frame = None
            for phase, fraction in SHOT_SAMPLE_FRACTIONS:
                timestamp = offset_s + start + (end - start) * fraction
                phase_frame = temp_path / f"shot-{index:03d}-{phase}.png"
                extracted = extract_frame(video, timestamp, phase_frame)
                black = check_black_frame(phase_frame) if extracted else {}
                measured = extracted and isinstance(black.get("is_black"), bool)
                samples.append({"phase": phase, "timestamp_sec": round(timestamp, 3),
                                "extracted": bool(extracted), "black_frame": black.get("is_black"),
                                "dark_ratio": black.get("dark_ratio"), "measured": bool(measured)})
                if extracted:
                    frame_bytes = phase_frame.read_bytes()
                    named = receipts / f"shot-contact-{index + 1:03d}-{phase}.png"
                    named.write_bytes(frame_bytes)
                    frames.append(named)
                    samples[-1].update({"frame": named.relative_to(project).as_posix(),
                                        "sha256": file_sha256(named), "sheet_position": len(frames)})
                    if phase == "mid":
                        mid_frame = phase_frame
                        # Preserve the historical midpoint path for existing review readers.
                        (receipts / f"shot-contact-{index + 1:03d}.png").write_bytes(
                            frame_bytes)
            if not all(sample["measured"] for sample in samples):
                incomplete_shots.append(shot_id)
            extracted = mid_frame is not None
            frame = mid_frame
            source_ref = str(shot.get("source") or shot.get("image") or shot.get("video") or "")
            if source_ref.startswith("project://"):
                source_path = project / source_ref[len("project://"):]
            else:
                source_path = ROOT / source_ref
            source_digest = None
            if source_path.is_file():
                try:
                    source_key = source_path.resolve()
                except (OSError, RuntimeError):
                    source_key = source_path
                if source_key not in source_digests:
                    source_digests[source_key] = file_sha256(source_path)
                source_digest = source_digests[source_key]
            content_delta, content_mae = (None, None)
            if extracted and previous_frame is not None:
                content_delta, content_mae = content_region_delta(previous_frame, frame)
            row = {
                "shot_id": shot_id,
                "segment_id": shot.get("segment_id"),
                "start_s": round(start, 3), "end_s": round(end, 3),
                "final_start_s": round(start + offset_s, 3), "final_end_s": round(end + offset_s, 3),
                "samples": samples,
                "asset_id": shot.get("asset_id"),
                "source_asset_id": source_asset_for(shot, shot_id, anchors),
                "visual_role": shot.get("visual_role"),
                "evidence_ref": shot.get("evidence_ref"),
                "variation": shot.get("variation"),
                "crop_region": structured_region(shot),
                "source_sha256": source_digest,
                "frame_dhash": difference_hash(frame) if extracted else None,
                "content_hamming_delta": content_delta,
                "content_mae": content_mae,
                "frame_extracted": bool(extracted),
            }
            rows.append(row)
            previous_frame = frame if extracted else None
            cursor = end
    issues = _shot_reuse_issues(rows)
    unresolved = [issue for issue in issues if issue["state"] == "FAIL"]
    missing_metadata = [row for row in rows if not row.get("visual_role")
                        or (row.get("visual_role") == "proof" and not row.get("evidence_ref"))]
    contact = receipts / "visual-shot-contact-sheet.png"
    sheet_written = build_contact_sheet(frames, contact, columns=3) if frames else False
    return {
        "state": ("VISUAL_BLOCKED" if incomplete_shots or not sheet_written else
                  "VISUAL_FAIL" if unresolved or missing_metadata else "VISUAL_PASS"),
        "timeline_offset_s": offset_s,
        "sample_phases": [phase for phase, _ in SHOT_SAMPLE_FRACTIONS],
        "incomplete_shots": incomplete_shots,
        "sampled_shots": sum(all(s["measured"] for s in row["samples"]) for row in rows),
        "shot_count": len(rows),
        "sampled_frames": len(frames),
        "contact_sheet": contact.relative_to(project).as_posix() if sheet_written else None,
        "contact_sheet_sha256": file_sha256(contact) if sheet_written else None,
        "issues": issues,
        "missing_role_or_evidence_metadata": [row["shot_id"] for row in missing_metadata],
        "shots": rows,
    }


def build_contact_sheet(frames: list[Path], out_png: Path, *, columns: int = 5) -> bool:
    """Arrange sampled pixels unchanged with neutral padding between cells.

    The extracted PNGs already fit the local review scale. Reusing Pillow
    (also used by frame content measurements) avoids a second lossy resize.
    """
    if not frames:
        return False
    try:
        from PIL import Image
        dims = []
        for frame in frames:
            with Image.open(frame) as source:
                dims.append(source.size)
        cell_w = max(w for w, _ in dims)
        cell_h = max(h for _, h in dims)
        cols = min(columns, len(frames))
        rows = (len(frames) + cols - 1) // cols
        sheet = Image.new("RGB", (cell_w * cols, cell_h * rows), (15, 17, 23))
        for index, frame in enumerate(frames):
            with Image.open(frame) as source:
                thumb = source.convert("RGB")
                sheet.paste(thumb, ((index % cols) * cell_w + (cell_w - thumb.width)//2,
                                    (index // cols) * cell_h + (cell_h - thumb.height)//2))
        # A failed decode/encode cannot turn an earlier sheet into fresh proof.
        with tempfile.NamedTemporaryFile(suffix=".png", dir=out_png.parent, delete=False) as stream:
            staging = Path(stream.name)
        try:
            sheet.save(staging, format="PNG", optimize=True)
            staging.replace(out_png)
        finally:
            staging.unlink(missing_ok=True)
        return out_png.is_file() and out_png.stat().st_size > 0
    except (OSError, ImportError, ValueError):
        return False


def _bound_intro_offset(project: Path, video_sha256: str | None) -> float:
    """Read a current composite's intro duration, never a historical receipt.

    Ordinary and main-only diagnostic videos have no matching composite and
    retain the native storyboard clock.
    """
    path = project / "receipts" / "avatar-bookends.json"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0.0
    composite = doc.get("composite") if isinstance(doc, dict) else None
    if (not video_sha256 or not isinstance(composite, dict)
            or composite.get("state") != "COMPOSED"
            or composite.get("video_sha256") != video_sha256):
        return 0.0
    value = composite.get("intro_duration_s")
    if (type(value) not in (int, float) or not math.isfinite(value) or value <= 0):
        raise ValueError("current avatar intro duration is unavailable")
    return float(value)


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

    duration = ffprobe_duration(video)
    result["duration_sec"] = round(duration, 2)

    if duration < 1:
        result["status"] = "FAIL"
        result["reason"] = "video too short to sample"
        return result

    frames_data = []
    extracted = []
    sheet_ok = False
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        for i, frac in enumerate(SAMPLE_FRACTIONS):
            ts = duration * frac
            frame_png = td_path / f"frame_{i:02d}.png"
            ok = extract_frame(video, ts, frame_png)
            if ok:
                extracted.append(frame_png)
                black = check_black_frame(frame_png)
                frames_data.append({
                    "index": i,
                    "timestamp_sec": round(ts, 2),
                    "fraction": frac,
                    "black_frame": black.get("is_black"),
                    "dark_ratio": black.get("dark_ratio"),
                    **({"error": "pixel measurement failed"}
                       if not isinstance(black.get("is_black"), bool) else {}),
                })
            else:
                frames_data.append({
                    "index": i,
                    "timestamp_sec": round(ts, 2),
                    "fraction": frac,
                    "error": "extraction failed",
                })

        result["frames"] = frames_data

        # Build contact sheet
        sheet_path = receipts / "visual-contact-sheet.png"
        if extracted:
            sheet_ok = build_contact_sheet(extracted, sheet_path)
            result["contact_sheet"] = str(sheet_path) if sheet_ok else None
            result["contact_sheet_sha256"] = file_sha256(sheet_path) if sheet_ok else None

    # Summary
    black_count = sum(1 for f in frames_data if f.get("black_frame") is True)
    extract_fail = sum(f.get("error") == "extraction failed" for f in frames_data)
    measurement_fail = sum(f.get("error") == "pixel measurement failed" for f in frames_data)
    result["summary"] = {
        "total_samples": len(SAMPLE_FRACTIONS),
        "extracted": len(extracted),
        "black_frames": black_count,
        "extraction_failures": extract_fail,
        "measurement_failures": measurement_fail,
    }

    # The classified storyboard: v2 writes work/v2-storyboard.json (declared in
    # receipts/compose-v2.json), legacy projects keep script/storyboard.json.
    # A declared-but-unusable storyboard is UNAVAILABLE (fail-closed), never a
    # silent fallback to some other stale file (#585).
    from contentops.media.real_source_duration import project_storyboard_path
    try:
        storyboard_path = project_storyboard_path(project)
    except (OSError, ValueError):
        storyboard_path = None
    try:
        offset = _bound_intro_offset(project, result["video_sha256"])
        shot_content = (_shot_contact(project, video, storyboard_path, receipts, offset_s=offset)
                        if storyboard_path is not None and storyboard_path.is_file()
                        else {"state": "UNAVAILABLE", "reason": "storyboard not found"})
    except ValueError:
        shot_content = {"state": "VISUAL_BLOCKED", "reason": "unavailable final timeline offset"}
    result["shot_content_qc"] = shot_content
    if not sheet_ok:
        result["status"] = "BLOCKED"
        result["reason"] = "no current contact sheet"
    elif shot_content.get("state") == "VISUAL_FAIL":
        result["status"] = "FAIL"
    elif (shot_content.get("state") == "VISUAL_BLOCKED"
          or (shot_content.get("state") != "VISUAL_PASS" and not diagnostic)):
        result.update({"status": "BLOCKED", "reason": "storyboard frame evidence is incomplete"})
    elif (extract_fail or measurement_fail) and not diagnostic:
        result.update({"status": "BLOCKED", "reason": "fixed-interval frame sampling is incomplete"})
    elif black_count > 2 or extract_fail > 3 or measurement_fail:
        result["status"] = "WARN"
    else:
        result["status"] = "PASS"

    canonical_qc = receipts / f"qc-report-{video.stem}.json"
    try:
        canonical = json.loads(canonical_qc.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        canonical = {}
    if (canonical.get("graded_video_sha256") != result["video_sha256"]
            or canonical.get("graded_target") != f"project://final/{video.name}"):
        canonical = {}
    technical = technical_state(canonical)
    content, publication = human_review_states(project)
    if result["video_sha256"] != file_sha256(video):
        result.update({"status": "BLOCKED", "reason": "visual QC input changed"})
    result["quality_states"] = {
        "technical": technical,
        "visual": shot_content.get("state", "VISUAL_PENDING"),
        "content": content,
        "publication": publication,
    }
    result["quality_state_basis"] = {
        "technical_check_ids": list(TECHNICAL_CHECK_IDS),
        "technical_source": "canonical qc-report checks (media decodability only; not overall)",
        "publication_source": "receipts/human-review.json (real reviewer, timestamp, scores and APPROVED required)",
        "canonical_qc_overall": canonical.get("overall"),
    }

    # Write JSON receipt
    out_json = receipts / "visual-qc.json"
    out_json.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

    return result


def main():
    p = argparse.ArgumentParser(description="Visual QC: frame sampling and contact sheet")
    p.add_argument("project", help="project dir, e.g. projects/<slug>")
    p.add_argument("--video", default="",
                   help="which render: <slug>.mp4 or <file> "
                        "(legacy names easel.mp4, fallback.mp4 still resolve)")
    args = p.parse_args()
    project = Path(args.project)
    if not project.is_absolute():
        project = (ROOT / args.project).resolve()
    result = qc_visual(project, target=args.video)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result.get("status") in ("PASS", "WARN") else 1


if __name__ == "__main__":
    sys.exit(main())
