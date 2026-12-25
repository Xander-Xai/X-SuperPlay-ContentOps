#!/usr/bin/env python3
"""Quality gate for a V1 video project.

Checks:
    - final.mp4 exists, > 100 KB
    - ffprobe parses it
    - 9:16 1080x1920, H.264 + AAC
    - default duration 30–120 sec; Future Intelligence hard ceiling 300 sec
    - storyboard / script / source_refs indicators present
    - no unreferenced AI-generated assets left behind

Emits:
    projects/<slug>/receipts/qc-report.json
    projects/<slug>/receipts/qc-report.md

Status: PASS / WARN / FAIL. FAIL -> final is not production-ready.
"""

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from process_utils import hidden_run

ROOT = Path(__file__).resolve().parents[1]
for _candidate in (ROOT / "src", ROOT / "scripts"):
    if str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

from contentops.media.video_qc import primary_video_stream, video_timeline_check  # noqa: E402
from contentops.media.real_source_duration import (  # noqa: E402
    BLOCKED as RSD_BLOCKED,
    PASS as RSD_PASS,
    check as check_real_source_duration,
)
from contentops.paths import relative_label, resolve_label, resolve_project  # noqa: E402

MIN_FILE_BYTES = 100 * 1024  # 100 KB
MIN_DURATION = 30.0
MAX_DURATION = 120.0
EXPECTED_W, EXPECTED_H = 1080, 1920
# Evidence-first policy: the majority of shots must come from real captured
# assets, not generated visuals.
MIN_REAL_SOURCE_RATIO = 0.70

REAL_SOURCE_TYPES = {"real_screenshot", "real_recording", "diagram", "real_document"}
GENERATED_SOURCE_TYPES = {"generated", "ai_generated", "stock", "title_card"}


def _account_slug(project: Path) -> str:
    from contentops.accounts import project_scalar
    return project_scalar(project, "account_slug")


def duration_check(project: Path, duration: float) -> dict:
    """Grade measured actual media against the account-owned window.

    A project cannot choose its own passing duration by editing target data.
    Legacy unbound samples retain the generic advisory range only.
    """
    import math
    from contentops.accounts import read_project_config, load_named_account, video_duration_range
    known = False
    invalid = False
    lower, upper = MIN_DURATION, MAX_DURATION
    if (project / "project.yaml").exists() or (project / "project.yaml").is_symlink():
        try:
            config = read_project_config(project)
            slug = config.get("account_slug") or config.get("account_id")
            if slug:
                known = True
                if config.get("account_slug") and config.get("account_id") not in (None, "", slug):
                    raise ValueError("ACCOUNT_CONFLICT")
                lower, upper = video_duration_range(load_named_account(ROOT, slug))
        except (OSError, ValueError, RuntimeError, TypeError):
            invalid = True
    finite = isinstance(duration, (int, float)) and not isinstance(duration, bool) and math.isfinite(duration)
    valid = finite and not invalid and lower <= duration <= upper
    return {"id": "duration_range", "ok": valid,
            "severity": "PASS" if valid else "FAIL" if invalid or known or not finite else "WARN",
            "value_sec": round(duration, 2) if finite else None,
            "expected_range_sec": [lower, upper],
            "basis": "account-dna-measured/v1" if known and not invalid else
                     "unresolved" if invalid else "legacy-generic-advisory"}


def _real_source_floor(project: Path) -> tuple[float, str, str]:
    """Resolve the measured capture floor without allowing format labels to weaken DNA.

    Capture-heavy formats always retain the 70% floor. Explanatory formats may
    use verified documents/code/claims instead of recording duration, except when
    the account DNA itself is evidence-led. That distinction keeps 1024's
    evidence-first contract while allowing future-intelligence explainers to use
    animation without pretending it is recorded evidence.
    """
    slug = _account_slug(project)
    content_type = ""
    project_yaml = Path(project) / "project.yaml"
    if project_yaml.is_file():
        try:
            import yaml  # type: ignore
            config = yaml.safe_load(project_yaml.read_text(encoding="utf-8")) or {}
            content_type = str(config.get("content_type") or "").strip().lower()
        except (ImportError, ValueError):
            for line in project_yaml.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.strip().startswith("content_type:"):
                    content_type = line.split(":", 1)[1].strip().strip("\"'").lower()
                    break

    mode = ""
    if slug:
        try:
            from contentops.accounts import load_named_account
            profile = load_named_account(ROOT, slug)
            mode = str((profile.get("evidence") or {}).get("mode") or "").upper()
        except (OSError, ValueError):
            mode = ""

    capture_formats = {"recorded_demo", "screen_recording", "evidence_demo", "field_capture"}
    explanatory_formats = {
        "technical_explainer", "tech_review", "code_walkthrough",
        "product_launch", "motion_explainer",
    }
    if content_type in capture_formats:
        return MIN_REAL_SOURCE_RATIO, "EVIDENCE_LED", content_type
    if content_type in explanatory_formats:
        if mode == "EVIDENCE_LED":
            return MIN_REAL_SOURCE_RATIO, mode, content_type
        if mode in {"EXPLANATORY", "CLAIM_LED"}:
            return 0.0, mode, content_type
        return 0.0, "EXPLANATORY", content_type
    if not slug:
        return MIN_REAL_SOURCE_RATIO, "UNRESOLVED", content_type
    if mode == "EXPLANATORY":
        return 0.0, mode, content_type
    if mode == "EVIDENCE_LED":
        return MIN_REAL_SOURCE_RATIO, mode, content_type
    if mode == "CLAIM_LED":
        return 0.0, mode, content_type
    return MIN_REAL_SOURCE_RATIO, "UNRESOLVED", content_type


def current_video_quality_required(project: Path) -> bool:
    """New account production, not old standalone diagnostic shots."""
    return bool(_account_slug(project)) and any((project / path).is_file() for path in (
        "receipts/production-intent.json", "00_brief/brief.json", "receipts/narration.json"))


def account_composition_checks(project: Path, sb: dict, measured: dict, picture_s: float, *,
                               profile: dict) -> list[dict]:
    """Grade actual selected visible intervals, not a plan's advertised percentages.

    Role classes must be explicitly authored, and match real selected media.
    The inherited evidence floor is hard. Other ±8pp mix departures invite
    a separately recorded human editorial reason, rather than forcing every
    subject into the same look; they never count as an exact DNA mix pass.
    """
    import math
    from contentops.media.claim_coverage import composition_policy_errors, CAPTURE_SPELLINGS
    from contentops.workflow.replication import COMPOSITION_TOLERANCE_PCT
    mode = (profile.get("evidence") or {}).get("mode")
    expected = (profile.get("visual") or {}).get("composition") or {}
    targets = {row.get("role"):row.get("pct") for row in expected.get("segments") or [] if isinstance(row, dict)}
    rows = sb.get("shots") or []
    intervals = measured.get("intervals") or []
    proven_recordings = set(measured.get("reviewed_recording_shots") or [])
    reasons = composition_policy_errors(mode, expected.get("segments") or [])
    if not (math.isfinite(picture_s) and picture_s > 0 and len(rows) == len(intervals) and rows):
        reasons.append("actual selected shot intervals are unavailable")
    if sb.get("ab_roll_policy") != "CURRENT_EXPLICIT":
        reasons.append("current typed A/B placements required")
    totals = {key:0.0 for key in targets}
    unknown = 0.0
    recording_seconds = 0.0
    prior = 0.0
    for row, iv in zip(rows, intervals):
        shot_id, role = row.get("shot_id"), row.get("dna_role")
        start, end = iv.get("start"), iv.get("end")
        if (iv.get("shot_id") != shot_id or not all(type(v) in (int,float) and math.isfinite(v) for v in (start,end))
                or start < prior - .002 or end <= start or end > picture_s + .002):
            reasons.append("selected intervals overlap or do not bind the current picture")
            continue
        prior = end
        seconds = end - start
        kind = str(iv.get("kind") or "").lower()
        actual_recording = (shot_id in proven_recordings and iv.get("real") is True and row.get("motion_mode") == "SOURCE"
                            and (row.get("source_window") or {}).get("kind") == "VIDEO" and row.get("audio_mode") == "dub")
        if actual_recording:
            recording_seconds += seconds
        is_video = bool(row.get("video")) and (row.get("source_window") or {}).get("kind") == "VIDEO"
        is_still = bool(row.get("image")) and not row.get("video")
        role_matches = {
            "screen_recording_evidence": actual_recording,
            "vector_animation": is_video and bool(row.get("generated") or kind in {"generated_video", "motion", "vector_animation"})
                                and kind != "stock" and row.get("visual_role") in {"explain", "context", "transition"},
            "code_snapshot": is_still and iv.get("real") is True and kind in CAPTURE_SPELLINGS and bool(row.get("evidence_ref")),
            "metric_chart": (is_still or is_video) and bool(row.get("claim") and row.get("evidence_ref"))
                            and kind not in {"stock", "real_recording"} and row.get("visual_role") in {"proof", "explain"},
            "comparison_card": is_still and kind != "stock" and row.get("visual_role") == "explain",
        }
        if role not in targets or not role_matches.get(role, False):
            unknown += seconds
            reasons.append(f"{shot_id}: missing or incompatible dna_role")
        else:
            totals[role] += seconds
    # Bookends/undeclared time never count as a verified recording or role.
    shares = {key:round(seconds / picture_s * 100, 2) for key,seconds in totals.items()} if picture_s>0 else {}
    unknown += max(0.0, picture_s - sum(totals.values()) - unknown) if picture_s>0 else 0.0
    role_ok = not reasons
    capture_target = float(targets.get("screen_recording_evidence") or 0) / 100.0
    recording_ok = (mode != "EVIDENCE_LED" or capture_target <= 0 or recording_seconds + .001 >= picture_s * capture_target)
    drift = [key for key,pct in targets.items() if type(pct) in (int,float) and abs(shares.get(key,0)-pct)>COMPOSITION_TOLERANCE_PCT]
    return [{"id":"account_dna_roles", "ok":role_ok,"severity":"PASS" if role_ok else "FAIL",
             "detail":"actual source class, authored role and visible span; semantic meaning still needs review",
             "problems":reasons,"unclassified_s":round(unknown,3)},
            {"id":"account_verified_recording_duration", "ok":recording_ok,"severity":"PASS" if recording_ok else "FAIL",
             "measured_seconds":round(recording_seconds,3),"picture_seconds":round(picture_s,3),
             "required_seconds":round(picture_s*capture_target,3),"applicable":mode=="EVIDENCE_LED" and capture_target>0,
             "detail":"only actual approved recording derivatives count; screenshots and generated motion cannot fill this allocation"},
            {"id":"account_composition_mix", "ok":role_ok and not drift,"severity":"INFO", "actual_pct":shares,
             "target_pct":targets,"tolerance_pp":COMPOSITION_TOLERANCE_PCT,"drift":drift,
             "editorial_review_required":bool(drift),"detail":"dynamic content may depart from default mix only through current named editorial review"}]


def account_static_hold(path: Path, *, profile: dict, picture_s: float) -> dict:
    """Use the existing visual measurement, not clip-engine stall limits."""
    import math
    from contentops.media.video_qc import measure_video, MIN_SAMPLE_INTERVAL_SECONDS, MAX_ANALYSIS_FRAMES
    limit = (profile.get("retention") or {}).get("max_static_hold_s")
    result = measure_video(path)
    value = result.longest_freeze_run_s
    interval = max(MIN_SAMPLE_INTERVAL_SECONDS, picture_s / MAX_ANALYSIS_FRAMES)
    # A sample interval is the uncertainty around the measured same-frame run.
    valid = (type(limit) in (int,float) and math.isfinite(limit) and limit > 0
             and type(value) in (int,float) and math.isfinite(value) and result.analysed_frames >= 2
             and result.decodable is True and result.duration_s is not None and abs(result.duration_s - picture_s) <= .15)
    ok = bool(valid and value + interval <= limit + .002)
    return {"id":"account_static_hold", "ok":ok, "severity":"PASS" if ok else "FAIL",
            "estimated_longest_s":value, "sampling_interval_s":round(interval,4), "max_s":limit,
            "sampled_frames":result.analysed_frames,
            "detail":"measured retained-frame estimate, not a subjective quality verdict or generic 1.5s stall rule"}


def audio_is_not_silence(path: Path) -> dict:
    """Measure loudness so a silent track can't pass as 'has voice'."""
    r = hidden_run(
        ["ffmpeg", "-nostdin", "-v", "info", "-xerror", "-i", str(path), "-map", "0:a:0", "-af", "volumedetect",
         "-f", "null", "-"],
        timeout=120,
    )
    text = r.stderr or ""
    mean = None
    peak = None
    for line in text.splitlines():
        if "mean_volume:" in line:
            mean = line.split("mean_volume:")[1].strip()
        if "max_volume:" in line:
            peak = line.split("max_volume:")[1].strip()
    def _db(v):
        try:
            return float(v.replace("dB", "").strip())
        except Exception:
            return None
    mean_db, peak_db = _db(mean or ""), _db(peak or "")
    ok = r.returncode == 0 and peak_db is not None and peak_db > -50.0
    return {"ok": ok, "mean_volume_db": mean, "max_volume_db": peak,
            "threshold_db": -50.0}


def ffprobe_meta(path: Path) -> dict:
    out = hidden_run(
        ["ffprobe", "-v", "error", "-print_format", "json",
         "-show_format", "-show_streams", str(path)],
        timeout=30,
    )
    if out.returncode != 0:
        return {}
    try:
        return json.loads(out.stdout)
    except Exception:
        return {}


def parse_yaml(path: Path) -> dict:
    data = {}
    current_section = None
    list_section = None
    list_item = None
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.rstrip()
        if not line or line.lstrip().startswith("#"):
            continue
        if line.startswith("  - ") and list_section is not None:
            kv = line[4:]
            if ":" in kv:
                k, _, v = kv.partition(":")
                list_item = {k.strip(): v.strip().strip('"')}
                list_section.append(list_item)
                current_section = None
            continue
        if line.startswith("  ") and list_item is not None and ":" in line:
            kv = line.strip()
            k, _, v = kv.partition(":")
            list_item[k.strip()] = v.strip().strip('"')
            continue
        if line.startswith("    ") and list_item is not None and ":" in line:
            kv = line.strip()
            k, _, v = kv.partition(":")
            list_item[k.strip()] = v.strip().strip('"')
            continue
        if line.startswith("  ") and current_section is not None:
            kv = line.strip()
            if ":" in kv:
                k, _, v = kv.partition(":")
                current_section[k.strip()] = v.strip().strip('"')
            continue
        if ":" in line:
            k, _, v = line.partition(":")
            k = k.strip()
            v = v.strip().strip('"')
            list_item = None
            if v == "":
                # detect list section (next lines start with "  -")
                list_section = []
                data[k] = list_section
                current_section = None
            else:
                data[k] = v
                current_section = None
                list_section = None
    return data



def _expected_canvas(project: Path) -> tuple[int, int, str]:
    """Resolve QC geometry from the M5 project, never by guessing from the MP4.

    Legacy projects stay 1080x1920. An explicitly authored Bilibili native
    relayout may opt into 1920x1080; merely padding/cropping an old vertical
    output is not evidence of native layout or founder approval.
    """
    manifest = project / "project.yaml"
    if not manifest.is_file():
        return EXPECTED_W, EXPECTED_H, "9:16"
    try:
        from contentops.accounts import read_project_config
        document = read_project_config(project)
        if not isinstance(document, dict):
            raise ValueError("project.yaml must be a mapping")
        target = document.get("target") or {}
        if not isinstance(target, dict):
            raise ValueError("target must be a mapping")
        resolution = str(target.get("resolution") or f"{EXPECTED_W}x{EXPECTED_H}").lower()
        if resolution == f"{EXPECTED_W}x{EXPECTED_H}":
            return EXPECTED_W, EXPECTED_H, "9:16"
        if resolution != "1920x1080":
            raise ValueError(f"unsupported QC canvas {resolution!r}")
        if target.get("platform") != "bilibili" or target.get("native_relayout") is not True:
            raise ValueError(
                "1920x1080 requires target.platform=bilibili and "
                "target.native_relayout=true; padded vertical carriers are not native")
        storyboard_path = project / "script" / "storyboard.json"
        storyboard = json.loads(storyboard_path.read_text(encoding="utf-8"))
        if not isinstance(storyboard, dict) or storyboard.get("size") != "1920x1080":
            raise ValueError("Bilibili native storyboard must declare size=1920x1080")
        return 1920, 1080, "16:9"
    except (OSError, ValueError, TypeError) as exc:
        raise ValueError(f"NATIVE_CANVAS_UNVERIFIED: {exc}") from None


def display_geometry(stream: dict) -> tuple[int, int]:
    """Return the width/height a player shows, not the coded frame size.

    Portrait phone video is normally stored landscape-coded with a 90-degree
    display matrix, so coded dimensions alone would accept the exact portrait
    source a 16:9 gate must reject. Non-square pixels are honoured too.
    """
    width = int(stream.get("width") or 0)
    height = int(stream.get("height") or 0)
    rotation = 0
    for side in stream.get("side_data_list") or []:
        if "rotation" not in side:
            continue
        try:
            rotation = int(float(side["rotation"]))
        except (TypeError, ValueError):
            pass
    if not rotation:
        try:
            rotation = int(float((stream.get("tags") or {}).get("rotate") or 0))
        except (TypeError, ValueError):
            pass
    if rotation % 180:
        width, height = height, width
    numerator, _, denominator = str(stream.get("sample_aspect_ratio") or "1:1").partition(":")
    try:
        sar = float(numerator) / float(denominator)
    except (TypeError, ValueError, ZeroDivisionError):
        sar = 1.0
    if sar > 0 and sar != 1.0:
        width = int(round(width * sar))
    return width, height


def _native_source_geometry_check(project: Path, storyboard: dict) -> dict:
    """Require every native horizontal storyboard shot to source 16:9 media.

    Output dimensions alone cannot distinguish an authored landscape scene from
    a portrait asset padded into a landscape carrier. The actual per-shot input
    must therefore be present, probeable and landscape too.
    """
    shots = storyboard.get("shots") if isinstance(storyboard, dict) else None
    failed = []
    checked = 0
    if not isinstance(shots, list) or not shots:
        failed.append(-1)
        shots = []

    for index, shot in enumerate(shots):
        if not isinstance(shot, dict):
            failed.append(index)
            continue
        label = shot.get("video") or shot.get("image") or shot.get("source")
        if not isinstance(label, str) or not label.strip():
            failed.append(index)
            continue
        label = label.strip()
        if label.startswith("project://"):
            source_path = project / label[len("project://"):]
        else:
            candidate = Path(label)
            if candidate.is_absolute():
                source_path = candidate
            else:
                source_path = resolve_label(label, repo_root=ROOT)
                if not source_path.is_file():
                    source_path = project / candidate
        if not source_path.is_file():
            failed.append(index)
            continue
        meta = ffprobe_meta(source_path)
        stream = next((row for row in meta.get("streams", [])
                       if row.get("codec_type") == "video"), {})
        width, height = display_geometry(stream)
        checked += 1
        if width <= 0 or height <= 0 or abs(width * 9 - height * 16) > 2:
            failed.append(index)

    ok = checked == len(shots) and not failed
    return {
        "id": "native_storyboard_source_geometry",
        "ok": ok,
        "severity": "PASS" if ok else "FAIL",
        "checked_shots": checked,
        "failed_shot_indices": failed,
        "expected_aspect": "16:9",
    }


def _canvas_checks(width: int, height: int, expected_w: int,
                   expected_h: int, aspect: str) -> list[dict]:
    """Exact dimensions and aspect are separate failure checks."""
    resolved = width == expected_w and height == expected_h
    if aspect == "16:9":
        aspect_ok = width > 0 and height > 0 and abs(width * 9 - height * 16) <= 2
        aspect_id = "aspect_ratio_16_9"
    else:
        aspect_ok = width > 0 and height > 0 and abs(width * 16 - height * 9) <= 2
        aspect_id = "aspect_ratio_9_16"
    return [
        {"id": "resolution", "ok": resolved,
         "severity": "PASS" if resolved else "FAIL",
         "value": f"{width}x{height}", "expected": f"{expected_w}x{expected_h}"},
        {"id": aspect_id, "ok": aspect_ok,
         "severity": "PASS" if aspect_ok else "FAIL",
         "value": f"{width}:{height}"},
    ]


def _subtitles_burned(video: Path, sb: dict) -> dict:
    """Decide whether subtitles are visible: a real subtitle stream, or burned in.

    A subtitle file existing next to the video is NOT evidence that anything is
    visible. When the storyboard declares a subtitle, sample a frame from the
    middle of the video and check whether bright pixels appeared in the lower
    band (the subtitle zone) compared with the source frames' own brightness.
    """
    meta = ffprobe_meta(video)
    for s in meta.get("streams", []):
        if s.get("codec_type") == "subtitle":
            return {"ok": True, "method": "subtitle_stream"}

    declared = sb.get("subtitle")
    if not declared:
        return {"ok": False, "method": "none",
                "note": "no subtitle declared and none present"}

    import tempfile
    dur = float(meta.get("format", {}).get("duration", "0") or 0)
    if dur <= 2:
        return {"ok": False, "method": "unknown",
                "note": "video too short to sample"}

    # Sample several points, not just the midpoint: a single frame can land in a
    # gap between cues and wrongly report "no subtitles".
    # Examine the actual decoded canvas: a 16:9 source is not a 9:16 byte grid.
    video_stream = next((stream for stream in meta.get("streams", [])
                         if stream.get("codec_type") == "video"), {})
    frame_w = int(video_stream.get("width") or 0)
    frame_h = int(video_stream.get("height") or 0)
    if frame_w <= 0 or frame_h <= 0:
        return {"ok": False, "method": "unknown", "note": "video geometry unavailable"}
    band_start = int(frame_h * 0.82) * frame_w
    expected = frame_w * frame_h
    best, samples = 0.0, 0
    with tempfile.TemporaryDirectory() as td:
        for frac in (0.15, 0.3, 0.45, 0.6, 0.75, 0.9):
            out = Path(td) / f"f{frac}.png"
            r = hidden_run(
                ["ffmpeg", "-y", "-ss", f"{dur * frac:.2f}", "-i", str(video),
                 "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", str(out)],
                timeout=120,
            )
            if r.returncode != 0 or not out.exists():
                continue
            data = out.read_bytes()
            if len(data) < expected:
                continue
            samples += 1
            band = data[band_start:expected]
            bright = sum(1 for b in band if b > 200)
            best = max(best, bright / max(len(band), 1))
    ok = best > 0.002
    return {"ok": ok, "method": "burned_in_scan",
            "note": f"max bright-pixel ratio across {samples} samples = {best:.5f}"}


def _file_sha256(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            sha.update(block)
    return sha.hexdigest()


def _native_full_decode(path: Path, expected_sha: str) -> dict:
    """Verify the entire actual video/audio and bind QC to stable file bytes."""
    row = {"id": "native_full_decode", "ok": False, "severity": "FAIL"}
    try:
        if not expected_sha or _file_sha256(path) != expected_sha:
            return {**row, "code": "MEDIA_CHANGED_BEFORE_DECODE"}
        result = hidden_run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(path),
                             "-map", "0:V:0", "-map", "0:a?", "-f", "null", "-"],
                            capture_output=True, timeout=900)
        if result.returncode != 0:
            return {**row, "code": "FULL_DECODE_FAILED", "returncode": result.returncode}
        if _file_sha256(path) != expected_sha:
            return {**row, "code": "MEDIA_CHANGED_DURING_DECODE"}
        return {**row, "ok": True, "severity": "PASS", "sha256": expected_sha,
                "returncode": 0}
    except Exception as exc:
        # Do not leak absolute paths or tool stderr into the canonical receipt.
        return {**row, "code": "FULL_DECODE_UNAVAILABLE", "error_type": type(exc).__name__}


def qc(project: Path, target: str = "") -> dict:
    """Use the same grading core in M5 and in the standalone diagnostic CLI."""
    from contentops.workflow.m5_transaction import quality, VideoTransactionError

    try:
        with quality(project, target) as (video, receipts, diagnostic):
            return _qc(project.resolve(), video, receipts, diagnostic)
    except (VideoTransactionError, OSError) as exc:
        return {"state": "BLOCKED", "overall": "FAIL", "reason": str(exc),
                "production_ready": False, "publish_authorized": False}


def _qc(project: Path, final: Path, receipts: Path, diagnostic: bool) -> dict:
    try:
        expected_w, expected_h, expected_aspect = _expected_canvas(project)
    except ValueError as exc:
        return {"state": "BLOCKED", "overall": "FAIL", "reason": str(exc)}
    target_name = final.stem

    def emit(checks, *, graded_video_sha256=None):
        return _emit(project, checks, target_name, receipts=receipts,
                     diagnostic=diagnostic, graded_video_sha256=graded_video_sha256)

    checks = [{"id": "_video", "ok": True, "severity": "INFO", "path": str(final)}]

    # 1) final.mp4 exists
    if not final.exists():
        prior_path = receipts / f"qc-report-{target_name}.json"
        try:
            prior = json.loads(prior_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            prior = {}
        if (prior.get("currency") == "CURRENT"
                and prior.get("overall") == "PASS"
                and len(prior.get("checks") or []) > 2):
            return {"state": "BLOCKED", "overall": prior["overall"],
                    "reason": ("QC_RECEIPT_PROTECTED: target file is missing but a "
                               "CURRENT PASS receipt already exists; refusing to "
                               "overwrite it with a degraded FAIL. Pass an explicit "
                               ".mp4 filename to grade a different render."),
                    "preserved_report": str(prior_path)}
        checks.append({
            "id": "final_exists", "ok": False,
            "severity": "FAIL",
            "msg": f"final.mp4 not found at {final}",
        })
        return emit(checks)

    # 2) file size
    try:
        input_sha = _file_sha256(final)
        size = final.stat().st_size
    except OSError:
        checks.append({"id": "graded_video_identity", "ok": False, "severity": "FAIL"})
        return emit(checks)
    checks.append({
        "id": "file_size", "ok": size >= MIN_FILE_BYTES,
        "severity": "FAIL" if size < MIN_FILE_BYTES else "PASS",
        "value_bytes": size,
        "min_bytes": MIN_FILE_BYTES,
    })

    # 3) ffprobe parse
    meta = ffprobe_meta(final)
    parse_ok = bool(meta)
    checks.append({
        "id": "ffprobe_parse", "ok": parse_ok,
        "severity": "FAIL" if not parse_ok else "PASS",
    })
    if not parse_ok:
        return emit(checks)

    streams = meta.get("streams", [])
    video = primary_video_stream(meta) or {}
    audio = next((s for s in streams if s.get("codec_type") == "audio"), {})
    coverage = video_timeline_check(final, meta)
    checks.append(coverage)
    if not coverage["ok"]:
        return emit(checks)

    width = video.get("width", 0)
    height = video.get("height", 0)
    duration = coverage["media_end_s"] - coverage["media_start_s"]
    picture_duration = coverage["video_end_s"] - coverage["video_start_s"]

    # 4–5) native resolution and aspect, based on an explicit project target.
    checks.extend(_canvas_checks(
        int(width or 0), int(height or 0), expected_w, expected_h, expected_aspect))

    # 6) duration
    checks.append(duration_check(project, picture_duration))

    # 7) video codec
    vcodec = video.get("codec_name", "")
    checks.append({
        "id": "video_codec_h264", "ok": vcodec in ("h264", "libx264"),
        "severity": "WARN" if vcodec not in ("h264", "libx264") else "PASS",
        "value": vcodec,
    })

    # 8) current account production needs one actual audible mixed track.
    quality_required = current_video_quality_required(project)
    has_audio = bool(audio) and (not quality_required or sum(s.get("codec_type") == "audio" for s in streams) == 1)
    checks.append({
        "id": "audio_present", "ok": has_audio,
        "severity": ("FAIL" if quality_required else "WARN") if not has_audio else "PASS",
    })

    # 9) audio codec
    acodec = audio.get("codec_name", "")
    checks.append({
        "id": "audio_codec_aac", "ok": acodec in ("aac",),
        "severity": "WARN" if acodec not in ("aac",) else "PASS",
        "value": acodec,
    })

    # 10) script / storyboard / source_refs
    project_yaml = project / "project.yaml"
    cfg = parse_yaml(project_yaml) if project_yaml.exists() else {}
    source_refs = cfg.get("source_refs", [])
    checks.append({
        "id": "project_yaml", "ok": bool(cfg),
        "severity": "WARN" if not cfg else "PASS",
    })
    checks.append({
        "id": "source_refs_recorded", "ok": isinstance(source_refs, list),
        "severity": "WARN" if not isinstance(source_refs, list) else "PASS",
        "value_count": len(source_refs) if isinstance(source_refs, list) else 0,
    })

    srt = project / "assets" / "captions" / "default.srt"
    checks.append({
        "id": "caption_srt_present", "ok": srt.exists(),
        "severity": "WARN" if not srt.exists() else "PASS",
        "path": str(srt),
    })

    # --- evidence-first checks -------------------------------------------------
    script_md = project / "script" / "master.md"
    checks.append({
        "id": "script_exists", "ok": script_md.exists() and script_md.stat().st_size > 0,
        "severity": "FAIL" if not script_md.exists() else "PASS",
        "path": str(script_md),
    })

    storyboard = project / "script" / "storyboard.json"
    sb = {}
    if storyboard.exists():
        try:
            sb = json.loads(storyboard.read_text(encoding="utf-8"))
        except Exception as e:
            sb = {}
            checks.append({
                "id": "storyboard_parses", "ok": False, "severity": "FAIL",
                "msg": f"invalid JSON: {e}",
            })
    checks.append({
        "id": "storyboard_exists", "ok": bool(sb.get("shots")),
        "severity": "FAIL" if not sb.get("shots") else "PASS",
        "shot_count": len(sb.get("shots", []) or []),
    })
    if expected_aspect == "16:9":
        checks.append(_native_source_geometry_check(project, sb))

    shots = sb.get("shots", []) or []
    real_floor, evidence_mode, content_type = _real_source_floor(project)
    real_n = sum(1 for s in shots if s.get("source_type") in REAL_SOURCE_TYPES)
    gen_n = sum(1 for s in shots if s.get("source_type") in GENERATED_SOURCE_TYPES)
    declared_n = real_n + gen_n
    ratio = (real_n / declared_n) if declared_n else 0.0
    checks.append({
        "id": "real_source_ratio", "ok": ratio >= real_floor,
        "severity": "WARN" if ratio < real_floor else "PASS",
        "value": round(ratio, 3),
        "min": real_floor,
        "evidence_mode": evidence_mode,
        "content_type": content_type or "UNDECLARED",
        "real_shots": real_n, "generated_shots": gen_n,
        "note": "historical shot-count diagnostic, kept for comparison; the gate is "
                "real_source_duration_ratio",
    })

    # The measured gate. Shot count can pass while one long diagram fills the
    # cut, so the ratio is over visible seconds of the rendered file. It is a
    # hard failure for a project that declares an account (A/B) and a warning
    # for the historical samples, which predate the rule and are not re-graded
    # retroactively.
    measured = check_real_source_duration(project, output_duration_s=picture_duration,
                                          min_ratio=real_floor)
    required = evidence_mode in {"EXPLANATORY", "EVIDENCE_LED"}
    if measured["state"] == RSD_PASS:
        severity = "PASS"
    elif required:
        severity = "FAIL"
    else:
        severity = "WARN"
    checks.append({
        "id": "real_source_duration_ratio",
        "ok": measured["state"] == RSD_PASS,
        "severity": severity,
        "state": measured["state"],
        "required": required,
        "value": measured.get("real_source_duration_ratio"),
        "min": measured.get("min"),
        "real_seconds": measured.get("real_seconds"),
        "required_seconds": measured.get("required_seconds"),
        "undeclared_tail_s": measured.get("undeclared_tail_s"),
        "code": measured.get("code"),
        "detail": measured.get("detail"),
        "note": ("capture duration is format-specific; verified claims and source "
                 "provenance remain separately required"),
    })

    if quality_required:
        from contentops.accounts import load_named_account
        from contentops.media.storyboard_adapter import current_roll_authority
        try:
            profile = load_named_account(ROOT, _account_slug(project))
            script_data = json.loads((project / "script/script.json").read_text(encoding="utf-8"))
            if not current_roll_authority(project, ROOT, script_data):
                raise ValueError("CURRENT_AB_ROLL_REQUIRED")
            checks.extend(account_composition_checks(project,sb,measured,picture_duration,profile=profile))
            checks.append(account_static_hold(final, profile=profile, picture_s=picture_duration))
        except (OSError, ValueError, RuntimeError, TypeError, KeyError, AttributeError):
            checks.append({"id":"account_dna_roles", "ok":False,"severity":"FAIL",
                           "detail":"current account and actual typed storyboard evidence required"})
        from assemble_easel import _looped_bgm_span
        audio_span = _looped_bgm_span(final, env=dict(os.environ), picture=coverage) if has_audio else {"ok":False,"code":"NARRATION_AUDIO_STREAM_REQUIRED"}
        checks.append({**audio_span,"id":"narration_audio_timeline", "severity":"PASS" if audio_span.get("ok") else "FAIL"})

    missing_prov = [i for i, s in enumerate(shots)
                    if not s.get("source") or not s.get("source_type")]
    checks.append({
        "id": "source_provenance_complete", "ok": not missing_prov,
        "severity": "WARN" if missing_prov else "PASS",
        "missing_shot_indices": missing_prov,
    })

    engine = (sb.get("engine") or cfg.get("engine") or "").strip()
    checks.append({
        "id": "engine_recorded", "ok": bool(engine),
        "severity": "WARN" if not engine else "PASS",
        "value": engine or "unrecorded",
    })

    # --- voice is actually audible --------------------------------------------
    if final.exists():
        vol = audio_is_not_silence(final)
        checks.append({
            "id": "voice_not_silence", "ok": vol["ok"],
            "severity": ("FAIL" if quality_required else "WARN") if not vol["ok"] else "PASS",
            "max_volume_db": vol["max_volume_db"],
            "mean_volume_db": vol["mean_volume_db"],
        })

    # --- subtitles are burned in ---------------------------------------------
    burned = _subtitles_burned(final, sb)
    checks.append({
        "id": "subtitle_burned_or_track", "ok": burned["ok"],
        "severity": "WARN" if not burned["ok"] else "PASS",
        "method": burned["method"],
        "note": burned.get("note", ""),
    })

    # 11) no unreferenced AI-generated assets: count real vs generated
    real = []
    for sub in ("sources/screenshots", "sources/diagrams", "sources/recordings"):
        d = project / sub
        if d.exists():
            for pat in ("*.png", "*.jpg", "*.jpeg"):
                real.extend(d.glob(pat))
    # A project may cite tracked evidence owned by another project instead of
    # copying it. Its declared manifest counts, but only for entries whose file
    # exists and whose type is a real capture.
    declared = 0
    manifest = project / "sources" / "assets.json"
    if manifest.is_file():
        try:
            for asset in (json.loads(manifest.read_text(encoding="utf-8")).get("assets") or []):
                if str(asset.get("type") or "").lower() not in REAL_SOURCE_TYPES:
                    continue
                rel = asset.get("repo_path")
                from contentops.media.recording_derivative import (raw_recording, recording_path,
                                                                   derivative_recording, verify_registered)
                from contentops.media.media_paths import checked_asset_path
                if raw_recording(asset):
                    continue
                try:
                    target = checked_asset_path(rel,repo_root=ROOT,project_root=project) if rel else project / str(asset.get("path") or "")
                    if derivative_recording(asset):
                        verify_registered(project,ROOT,asset,require_ledger=True)
                    elif recording_path(target,project):
                        continue
                    if (rel or asset.get("path")) and target.is_file():
                        declared += 1
                except (OSError,ValueError,RuntimeError,KeyError,TypeError):
                    continue
        except (OSError, ValueError):
            declared = 0
    checks.append({
        "id": "real_evidence_present", "ok": (len(real) + declared) > 0,
        "severity": "WARN" if (len(real) + declared) == 0 else "PASS",
        "value_count": len(real) + declared,
        "from_manifest": declared,
    })

    # 12) voice provenance. Prefer the storyboard's recorded provider — it is
    # what actually produced THIS render. project.yaml's voice_quality reflects
    # whichever engine ran last (usually the fallback) and must not be
    # attributed to an Easel render.
    sb_provider = (sb.get("voice_provider") or "").strip()
    yaml_voice = (cfg.get("voice_quality") or "").strip()
    provider = sb_provider or yaml_voice or "unknown"
    low = provider.lower()
    if "edge" in low:
        vq, warn = "edge_tts_fallback", True
    elif "sapi" in low or "silence" in low or low == "fallback":
        vq, warn = "fallback", True
    elif provider == "unknown":
        vq, warn = "unknown", True
    else:
        vq, warn = "configured_provider", False
    checks.append({
        "id": "voice_quality_declared", "ok": True,
        "severity": "INFO",
        "voice_provider": provider,
        "voice_quality": vq,
        "production_quality_warning": warn,
        "note": "mechanical/fallback voice keeps the render at READY_FOR_HUMAN_REVIEW; "
                "only a human can accept it as production (V1 spec §11)",
    })

    if expected_aspect == "16:9":
        checks.append(_native_full_decode(final, input_sha))
    try:
        current = _file_sha256(final) == input_sha
    except OSError:
        current = False
    if not current:
        checks.append({"id": "graded_video_identity", "ok": False, "severity": "FAIL",
                       "code": "MEDIA_CHANGED_DURING_QC"})
    return emit(checks, graded_video_sha256=input_sha if current else None)


def _emit(project: Path, checks: list[dict], target_name: str = "", *,
          receipts: Path, diagnostic: bool, graded_video_sha256: str | None = None) -> dict:
    severity_rank = {"FAIL": 3, "WARN": 2, "INFO": 1, "PASS": 0}
    overall = "PASS"
    for c in checks:
        sev = c.get("severity", "PASS")
        if sev == "INFO":
            continue  # informational only, doesn't affect PASS/WARN/FAIL rollup
        if severity_rank.get(sev, 0) > severity_rank.get(overall, 0):
            overall = sev
        if not c.get("ok"):
            if sev == "FAIL":
                overall = "FAIL"
                break
            if sev == "WARN" and overall == "PASS":
                overall = "WARN"

    out = {
        "project": str(project),
        "checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "video": checks[0].get("_video", "") if checks else "",
        "overall": overall,
        "graded_video_sha256": graded_video_sha256,
        "checks": [{k: v for k, v in c.items() if not k.startswith("_")} for c in checks],
    }

    # Canonical receipt (contentops.qc-canonical/v1): the runtime result is
    # preserved verbatim inside the canonical envelope — sanitizing paths
    # must never change a verdict. The driver's completion gate consumes the
    # canonical schema, so the producing step and its consumer share one
    # contract instead of two vocabularies for the same verdict.
    from contentops.media.qc_canonical import canonical_qc_report

    graded_video = Path(checks[0]["path"]).name if checks and checks[0].get("path") else f"{target_name}.mp4"
    canonical = canonical_qc_report(
        out,
        repo_root=ROOT,
        project_root=project,
        graded_target=f"project://final/{graded_video}",
    )
    canonical["project"] = (str(project.relative_to(ROOT))
                         if project.is_relative_to(ROOT)
                         else relative_label(project))
    out = canonical

    if diagnostic:
        out.update({"diagnostic_only": True, "production_ready": False,
                    "publish_authorized": False,
                    "receipt_scope": "project://" + receipts.relative_to(project).as_posix()})
    suffix = f"-{target_name}" if target_name else ""
    json_path = receipts / f"qc-report{suffix}.json"
    md_path = receipts / f"qc-report{suffix}.md"
    json_path.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    lines = [f"# QC Report — {project.name}", "", f"**Video**: `{target_name}`", "", f"**Overall**: `{overall}`", ""]
    lines.append(f"**Checked at**: {out['checked_at']}")
    if out.get("graded_video_sha256"):
        lines.append(f"**Graded video SHA-256**: `{out['graded_video_sha256']}`")
    lines.append("")
    lines.append("| Check | Status | Severity | Detail |")
    lines.append("|---|---|---|---|")
    for c in checks:
        status = "OK" if c.get("ok") else "FAIL"
        sev = c.get("severity", "PASS")
        detail = ", ".join(f"{k}={_md_value(v, project)}"
                           for k, v in c.items() if k not in ("id", "ok", "severity"))
        lines.append(f"| {c['id']} | {status} | {sev} | {detail} |")
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return out


def _md_value(value, project: Path):
    """Render one detail value for the markdown receipt.

    The JSON goes through the canonical envelope, which sanitizes paths; the
    markdown used to be written from the raw checks and leaked machine paths
    into a file whose own header claims `no absolute paths`. Any value that
    points inside the repository is written repo-relative instead.
    """
    if isinstance(value, str):
        for base in (project, ROOT):
            base_str = str(base)
            if value.startswith(base_str + os.sep) or value == base_str:
                try:
                    return relative_label(Path(value))
                except Exception:  # noqa: BLE001 - a label must never fail a receipt
                    return value
    return value


def main() -> int:
    # This CLI emits UTF-8 JSON even when piped from a legacy console.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser()
    p.add_argument("project", help="project dir, e.g. projects/easel-review")
    p.add_argument("--video", default="",
                   help="which render to grade: easel | fallback | <file>.mp4")
    args = p.parse_args()
    project = resolve_project(args.project)
    result = qc(project, target=args.video)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 1 if result.get("state") == "BLOCKED" or result.get("overall") == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
