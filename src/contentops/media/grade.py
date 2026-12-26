"""Video QC grading core: measured facts, account DNA and receipt emission.

``scripts/qc_video.py`` is a thin CLI shim over this module. Business thresholds
live here so M5 stages, standalone diagnostics and tests share one grader.

Nothing here approves or publishes a render: ``production_ready`` and
``publish_authorized`` stay false unless a human writes the review receipt.
"""

from __future__ import annotations

import json
import math
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from subprocess import TimeoutExpired
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
for _candidate in (ROOT / "src", ROOT / "scripts"):
    if str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

from contentops.media import subtitles as _subtitles  # noqa: E402
from contentops.media import video_qc as _video_qc  # noqa: E402
from contentops.media import visual_evidence as _visual  # noqa: E402
from contentops.media.probe import (  # noqa: E402
    display_geometry as _display_geometry,
    probe_media,
    sha256_file as _default_sha256,
)
from contentops.media.video_qc import (  # noqa: E402
    MAX_ANALYSIS_FRAMES,
    MIN_SAMPLE_INTERVAL_SECONDS,
    MONO_PHASE_LOSS_DB,
    MONO_PHASE_SUSTAINED_SECONDS,
    primary_video_stream,
    single_pass_scan,
)

MIN_FILE_BYTES = 100 * 1024  # 100 KB
MIN_DURATION = 30.0
MAX_DURATION = 120.0
EXPECTED_W, EXPECTED_H = 1080, 1920
#: Evidence-first policy: the majority of shots must come from real captured
#: assets, not generated visuals.
MIN_REAL_SOURCE_RATIO = 0.70

REAL_SOURCE_TYPES = {"real_screenshot", "real_recording", "diagram", "real_document"}
GENERATED_SOURCE_TYPES = {"generated", "ai_generated", "stock", "title_card"}

_UNSET = object()


def ffprobe_meta(path: Path) -> dict:
    try:
        return probe_media(path, timeout=30).as_dict()
    except (OSError, ValueError, TimeoutExpired):
        return {}


def display_geometry(stream: dict) -> tuple[int, int]:
    """Retain the legacy dimensions-only helper for callers using unspecified SAR."""
    if stream.get("sample_aspect_ratio") == "0:1":
        stream = {**stream, "sample_aspect_ratio": "1:1"}
    width, height, _ = _display_geometry(stream)
    return width, height


def _parse_rate(value: Any) -> float | None:
    return _visual.normalise_rate(value)


def _read_config(project: Path) -> dict:
    manifest = Path(project) / "project.yaml"
    if not (manifest.exists() or manifest.is_symlink()):
        return {}
    from contentops.accounts import read_project_config
    return read_project_config(project)


def _account_slug(project: Path, *, config: Any = _UNSET) -> str:
    if config is _UNSET or config is None:
        try:
            config = _read_config(project)
        except (OSError, ValueError, RuntimeError, TypeError):
            return ""
    value = config.get("account_slug") if isinstance(config, dict) else None
    return value if isinstance(value, str) else ""


def duration_check(project: Path, duration: float, *, config: Any = None,
                   config_present: bool | None = None) -> dict:
    """Grade measured actual media against the account-owned window.

    A project cannot choose its own passing duration by editing target data.
    Legacy unbound samples retain the generic advisory range only.
    """
    from contentops.accounts import load_named_account, read_project_config, video_duration_range
    known = False
    invalid = False
    lower, upper = MIN_DURATION, MAX_DURATION
    if config is None:
        manifest = Path(project) / "project.yaml"
        present = manifest.exists() or manifest.is_symlink()
        if present:
            try:
                config = read_project_config(project)
            except (OSError, ValueError, RuntimeError, TypeError):
                invalid = True
                config = {}
        else:
            config = {}
    else:
        present = True if config_present is None else bool(config_present)
    if present and not invalid:
        try:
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


def real_source_floor(project: Path, *, config: Any = _UNSET) -> tuple[float, str, str]:
    """Resolve the measured capture floor without allowing format labels to weaken DNA.

    Capture-heavy formats always retain the 70% floor. Explanatory formats may
    use verified documents/code/claims instead of recording duration, except when
    the account DNA itself is evidence-led. That distinction keeps 1024's
    evidence-first contract while allowing future-intelligence explainers to use
    animation without pretending it is recorded evidence.
    """
    slug = _account_slug(project, config=config)
    if config is _UNSET or config is None:
        try:
            config = _read_config(project)
        except (OSError, ValueError, RuntimeError, TypeError):
            config = {}
    content_type = str((config or {}).get("content_type") or "").strip().lower() if isinstance(config, dict) else ""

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


def current_video_quality_required(project: Path, *, config: Any = _UNSET) -> bool:
    """New account production, not old standalone diagnostic shots."""
    return bool(_account_slug(project, config=config)) and any((project / path).is_file() for path in (
        "receipts/production-intent.json", "00_brief/brief.json", "receipts/narration.json"))


def account_composition_checks(project: Path, sb: dict, measured: dict, picture_s: float, *,
                               profile: dict) -> list[dict]:
    """Grade actual selected visible intervals, not a plan's advertised percentages.

    Role classes must be explicitly authored, and match real selected media.
    The inherited evidence floor is hard. Other ±8pp mix departures invite
    a separately recorded human editorial reason, rather than forcing every
    subject into the same look; they never count as an exact DNA mix pass.
    """
    from contentops.media.claim_coverage import composition_policy_errors, CAPTURE_SPELLINGS
    from contentops.workflow.replication import COMPOSITION_TOLERANCE_PCT
    mode = (profile.get("evidence") or {}).get("mode")
    expected = (profile.get("visual") or {}).get("composition") or {}
    targets = {row.get("role"): row.get("pct") for row in expected.get("segments") or [] if isinstance(row, dict)}
    rows = sb.get("shots") or []
    intervals = measured.get("intervals") or []
    proven_recordings = set(measured.get("reviewed_recording_shots") or [])
    reasons = composition_policy_errors(mode, expected.get("segments") or [])
    if not (math.isfinite(picture_s) and picture_s > 0 and len(rows) == len(intervals) and rows):
        reasons.append("actual selected shot intervals are unavailable")
    if sb.get("ab_roll_policy") != "CURRENT_EXPLICIT":
        reasons.append("current typed A/B placements required")
    totals = {key: 0.0 for key in targets}
    unknown = 0.0
    recording_seconds = 0.0
    prior = 0.0
    for row, iv in zip(rows, intervals):
        shot_id, role = row.get("shot_id"), row.get("dna_role")
        start, end = iv.get("start"), iv.get("end")
        if (iv.get("shot_id") != shot_id or not all(type(v) in (int, float) and math.isfinite(v) for v in (start, end))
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
    shares = {key: round(seconds / picture_s * 100, 2) for key, seconds in totals.items()} if picture_s > 0 else {}
    unknown += max(0.0, picture_s - sum(totals.values()) - unknown) if picture_s > 0 else 0.0
    role_ok = not reasons
    capture_target = float(targets.get("screen_recording_evidence") or 0) / 100.0
    recording_ok = (mode != "EVIDENCE_LED" or capture_target <= 0 or recording_seconds + .001 >= picture_s * capture_target)
    drift = [key for key, pct in targets.items() if type(pct) in (int, float) and abs(shares.get(key, 0) - pct) > COMPOSITION_TOLERANCE_PCT]
    return [{"id": "account_dna_roles", "ok": role_ok, "severity": "PASS" if role_ok else "FAIL",
             "detail": "actual source class, authored role and visible span; semantic meaning still needs review",
             "problems": reasons, "unclassified_s": round(unknown, 3)},
            {"id": "account_verified_recording_duration", "ok": recording_ok, "severity": "PASS" if recording_ok else "FAIL",
             "measured_seconds": round(recording_seconds, 3), "picture_seconds": round(picture_s, 3),
             "required_seconds": round(picture_s * capture_target, 3),
             "applicable": mode == "EVIDENCE_LED" and capture_target > 0,
             "detail": "only actual approved recording derivatives count; screenshots and generated motion cannot fill this allocation"},
            {"id": "account_composition_mix", "ok": role_ok and not drift, "severity": "INFO", "actual_pct": shares,
             "target_pct": targets, "tolerance_pp": COMPOSITION_TOLERANCE_PCT, "drift": drift,
             "editorial_review_required": bool(drift),
             "detail": "dynamic content may depart from default mix only through current named editorial review"}]


def account_static_hold(path: Path, *, profile: dict, picture_s: float,
                        diagnostics: Any = None, analysed_frames: int | None = None) -> dict:
    """Use the measured freeze run, not clip-engine stall limits."""
    limit = (profile.get("retention") or {}).get("max_static_hold_s")
    if diagnostics is None:
        measured = _video_qc.measure_video(path)
        value = measured.longest_freeze_run_s
        frames = measured.analysed_frames
        decodable = measured.decodable
        duration_s = measured.duration_s
    else:
        value = diagnostics.longest_freeze_run_s
        frames = analysed_frames if analysed_frames is not None else (diagnostics.frame_count or 0)
        decodable = diagnostics.ok
        duration_s = diagnostics.duration_s
    interval = max(MIN_SAMPLE_INTERVAL_SECONDS, picture_s / MAX_ANALYSIS_FRAMES)
    # A sample interval is the uncertainty around the measured same-frame run.
    valid = (type(limit) in (int, float) and math.isfinite(limit) and limit > 0
             and type(value) in (int, float) and math.isfinite(value) and frames >= 2
             and decodable is True and duration_s is not None and abs(duration_s - picture_s) <= .15)
    ok = bool(valid and value + interval <= limit + .002)
    return {"id": "account_static_hold", "ok": ok, "severity": "PASS" if ok else "FAIL",
            "estimated_longest_s": value, "sampling_interval_s": round(interval, 4), "max_s": limit,
            "sampled_frames": frames,
            "detail": "measured retained-frame estimate, not a subjective quality verdict or generic 1.5s stall rule"}


def audio_is_not_silence(path: Path, *, diagnostics: Any = None) -> dict:
    """Measure loudness/true peak in the single diagnostic pass so silence fails."""
    scan = diagnostics if diagnostics is not None else single_pass_scan(Path(path))
    audio = scan.audio
    ok = bool(scan.ok and audio.has_audio and audio.true_peak_dbfs is not None
              and audio.true_peak_dbfs > -50.0)
    return {
        "ok": ok,
        "mean_volume_db": None if audio.loudness_lufs is None else f"{audio.loudness_lufs:.1f} dB",
        "max_volume_db": None if audio.true_peak_dbfs is None else f"{audio.true_peak_dbfs:.1f} dB",
        "loudness_lufs": audio.loudness_lufs,
        "true_peak_dbfs": audio.true_peak_dbfs,
        "threshold_db": -50.0,
        "method": "single_pass_ebur128",
    }


def mono_phase_check_row(diagnostics: Any, *, required: bool = False) -> dict:
    """Grade windowed stereo-versus-mono cancellation from the diagnostic scan."""
    phase = diagnostics.audio.mono_phase or {}
    available = bool(phase.get("available"))
    sustained = bool(phase.get("sustained_loss") or phase.get("finding") == "sustained_mono_cancellation")
    if not available:
        ok = True
        severity = "INFO"
    else:
        ok = not sustained
        severity = "PASS" if ok else ("FAIL" if required else "WARN")
    return {
        "id": "audio_mono_phase",
        "ok": ok,
        "severity": severity,
        "available": available,
        "status": phase.get("status") or ("UNAVAILABLE" if not available else None),
        "reason": phase.get("reason"),
        "finding": phase.get("finding"),
        "longest_loss_db": phase.get("longest_loss_db"),
        "longest_loss_seconds": phase.get("longest_loss_seconds"),
        "active_windows": phase.get("active_windows"),
        "threshold_db": phase.get("threshold_db", MONO_PHASE_LOSS_DB),
        "sustained_seconds": phase.get("sustained_seconds_threshold", MONO_PHASE_SUSTAINED_SECONDS),
        "detail": "windowed stereo RMS versus mono downmix pan=mono|c0=0.5*FL+0.5*FR; "
                  "only sustained loss on active audio windows is flagged",
    }


def expected_canvas(project: Path, *, config: Any = None) -> tuple[int, int, str]:
    """Resolve QC geometry from the M5 project, never by guessing from the MP4.

    Legacy projects stay 1080x1920. An explicitly authored Bilibili native
    relayout may opt into 1920x1080; merely padding/cropping an old vertical
    output is not evidence of native layout or founder approval.
    """
    manifest = project / "project.yaml"
    if not manifest.is_file():
        return EXPECTED_W, EXPECTED_H, "9:16"
    try:
        if config is None:
            from contentops.accounts import read_project_config
            document = read_project_config(project)
        else:
            document = config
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


def native_source_geometry_check(project: Path, storyboard: dict, *, probe=None) -> dict:
    """Require every native horizontal storyboard shot to source 16:9 media.

    Output dimensions alone cannot distinguish an authored landscape scene from
    a portrait asset padded into a landscape carrier. The actual per-shot input
    must therefore be present, probeable and landscape too.
    """
    from contentops.paths import resolve_label
    probe_fn = probe or ffprobe_meta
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
        meta = probe_fn(source_path)
        stream = next((row for row in meta.get("streams", [])
                       if row.get("codec_type") == "video"), {})
        checked += 1
        try:
            _, _, aspect = _display_geometry(stream)
        except ValueError:
            aspect = None
        if aspect != "16:9":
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


def canvas_checks(width: int, height: int, expected_w: int,
                  expected_h: int, aspect: str, *, display_aspect: str | None = None) -> list[dict]:
    """Exact dimensions and aspect are separate failure checks."""
    resolved = width == expected_w and height == expected_h
    if aspect == "16:9":
        aspect_ok = width > 0 and height > 0 and abs(width * 9 - height * 16) <= 2
        aspect_id = "aspect_ratio_16_9"
    else:
        aspect_ok = width > 0 and height > 0 and abs(width * 16 - height * 9) <= 2
        aspect_id = "aspect_ratio_9_16"
    if display_aspect is not None:
        aspect_ok = display_aspect == aspect
    return [
        {"id": "resolution", "ok": resolved,
         "severity": "PASS" if resolved else "FAIL",
         "value": f"{width}x{height}", "expected": f"{expected_w}x{expected_h}"},
        {"id": aspect_id, "ok": aspect_ok,
         "severity": "PASS" if aspect_ok else "FAIL",
         "value": f"{width}:{height}"},
    ]


def subtitles_burned(video: Path, sb: dict, meta: dict, *, run=None) -> dict:
    """Decide whether subtitles are visible: a real subtitle stream, or burned in.

    A subtitle file existing next to the video is NOT evidence that anything is
    visible, and brightness alone is not evidence either: a blank warm-white
    frame is flat. A declared subtitle is therefore sampled in one FFmpeg select
    pass and must show caption-like stroke structure in the lower band.
    """
    for s in meta.get("streams", []):
        if s.get("codec_type") == "subtitle":
            return {"ok": True, "method": "subtitle_stream"}

    declared = sb.get("subtitle")
    if not declared:
        return {"ok": False, "method": "none",
                "note": "no subtitle declared and none present"}

    dur = float(meta.get("format", {}).get("duration", "0") or 0)
    if dur <= 2:
        return {"ok": False, "method": "unknown",
                "note": "video too short to sample"}

    video_stream = primary_video_stream(meta) or {}
    try:
        frame_w, frame_h, _ = _display_geometry(video_stream)
    except ValueError:
        return {"ok": False, "method": "unknown", "note": "video geometry unavailable"}
    fps = _parse_rate(video_stream.get("avg_frame_rate")) or _parse_rate(video_stream.get("r_frame_rate"))
    if fps is None:
        return {"ok": False, "method": "unknown", "note": "video frame rate unavailable"}
    nb_frames = None
    try:
        candidate = int(video_stream.get("nb_frames"))
        nb_frames = candidate if candidate > 0 else None
    except (TypeError, ValueError):
        nb_frames = None
    scale_w = 360
    scale_h = max(2, int(round(scale_w * frame_h / frame_w / 2.0)) * 2)
    timestamps = [dur * fraction for fraction in (0.15, 0.3, 0.45, 0.6, 0.75, 0.9)]
    sampled = _visual.sample_frames(
        video, timestamps, fps=fps, size=(scale_w, scale_h), pixel_format="gray",
        fit="stretch", nb_frames=nb_frames, run=run, timeout=120)
    best = 0.0
    samples = 0
    visible = 0
    for frame in sampled.extracted():
        report = _subtitles.subtitle_band_report(frame.data, frame.width, frame.height)
        samples += 1
        best = max(best, float(report.get("edge_density", 0.0)))
        if report.get("visible"):
            visible += 1
    return {
        "ok": visible > 0,
        "method": "burned_in_scan",
        "note": (f"{visible}/{samples} sampled lower-band frames show caption stroke "
                 f"structure (max edge density {best:.5f}); flat brightness never passes"),
        "samples": samples,
        "visible_samples": visible,
        "edge_density_max": round(best, 6),
    }


def native_full_decode(path: Path, expected_sha: str, *, run=None, sha256=None) -> dict:
    """Verify the entire actual video/audio and bind QC to stable file bytes."""
    row = {"id": "native_full_decode", "ok": False, "severity": "FAIL"}
    sha_fn = sha256 or _default_sha256
    if run is None:
        from process_utils import hidden_run
        run_fn = hidden_run
    else:
        run_fn = run
    try:
        if not expected_sha or sha_fn(path) != expected_sha:
            return {**row, "code": "MEDIA_CHANGED_BEFORE_DECODE"}
        result = run_fn(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(path),
                         "-map", "0:V:0", "-map", "0:a?", "-f", "null", "-"],
                        capture_output=True, timeout=900)
        if result.returncode != 0:
            return {**row, "code": "FULL_DECODE_FAILED", "returncode": result.returncode}
        if sha_fn(path) != expected_sha:
            return {**row, "code": "MEDIA_CHANGED_DURING_DECODE"}
        return {**row, "ok": True, "severity": "PASS", "sha256": expected_sha,
                "returncode": 0}
    except Exception as exc:
        # Do not leak absolute paths or tool stderr into the canonical receipt.
        return {**row, "code": "FULL_DECODE_UNAVAILABLE", "error_type": type(exc).__name__}


def subtitle_coverage_check_row(project: Path, *, diagnostics: Any,
                                quality_required: bool) -> dict | None:
    """Measure actual SRT cue coverage over measured narration/speech windows."""
    srt = project / "assets" / "captions" / "default.srt"
    if not srt.is_file() or not diagnostics.audio.has_audio:
        return None
    try:
        cues = _subtitles.parse_srt(srt.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    speech: list[tuple[float, float]] = []
    expected = None
    narration_path = project / "receipts" / "narration.json"
    script_path = project / "script" / "script.json"
    narration = None
    try:
        if narration_path.is_file():
            narration = json.loads(narration_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        narration = None
    script = None
    try:
        if script_path.is_file():
            script = json.loads(script_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        script = None
    if isinstance(narration, dict) and isinstance(narration.get("lines"), list):
        speech = _subtitles.merge_intervals(
            (row.get("start"), (row.get("start") or 0) + (row.get("duration") or 0))
            for row in narration["lines"] if isinstance(row, dict))
        expected = _subtitles.cues_from_narration(narration, script if isinstance(script, dict) else None)
    if not speech:
        speech = diagnostics.audio.speech_intervals
    if not speech:
        return None
    report = _subtitles.subtitle_coverage(cues, speech, expected_cues=expected)
    ok = bool(report["ok"])
    return {
        "id": "subtitle_coverage",
        "ok": ok,
        "severity": "PASS" if ok else ("FAIL" if quality_required else "WARN"),
        "coverage_ratio": report["coverage_ratio"],
        "speech_duration_s": report["speech_duration_s"],
        "covered_duration_s": report["covered_duration_s"],
        "min_ratio": report["min_ratio"],
        "cue_count": report["cue_count"],
        "nonempty_cues": report["nonempty_cues"],
        "truncated_cues": len(report["truncated_cues"]),
        "code": report["reason"],
        "method": report["method"],
    }


def _hud_platform_key(cfg: dict, aspect: str) -> str | None:
    target = cfg.get("target") if isinstance(cfg.get("target"), dict) else {}
    platform = str(target.get("platform") or cfg.get("platform") or "").strip().lower()
    aliases = {
        "xiaohongshu": "xiaohongshu_video", "xhs": "xiaohongshu_video",
        "weixin": "shipinhao", "wechat_channels": "shipinhao",
    }
    platform = aliases.get(platform, platform)
    if platform == "bilibili":
        return "bilibili_horizontal" if aspect == "16:9" else "bilibili_vertical"
    return platform if platform in _subtitles.HUD_SAFE_ZONE_PROFILES else None


def hud_safe_zone_check_row(project: Path, cfg: dict, *, expected_w: int, expected_h: int,
                            expected_aspect: str, storyboard: dict,
                            quality_required: bool) -> dict | None:
    """Check ASS caption boxes against an explicitly *hypothesized* HUD profile."""
    platform_key = _hud_platform_key(cfg, expected_aspect)
    if platform_key is None:
        return None
    candidates = [project / "assets" / "captions" / "default.ass"]
    declared = storyboard.get("subtitle") if isinstance(storyboard, dict) else None
    if isinstance(declared, str) and declared.strip().lower().endswith(".ass"):
        label = declared.strip()
        if label.startswith("project://"):
            label = label[len("project://"):]
        rel = Path(label)
        if not rel.is_absolute() and ".." not in rel.parts:
            candidates.append(project / rel)
    ass_path = next((path for path in candidates if path.is_file()), None)
    if ass_path is None:
        return None
    try:
        ass_text = ass_path.read_text(encoding="utf-8")
    except OSError:
        return None
    boxes = _subtitles.caption_boxes_from_ass(ass_text, expected_w, expected_h)
    report = _subtitles.check_hud_collisions(platform_key, boxes)
    if report.get("code") == "UNKNOWN_HUD_PROFILE":
        return None
    ok = bool(report["safe"])
    return {
        "id": "hud_safe_zone",
        "ok": ok,
        "severity": "PASS" if ok else ("FAIL" if quality_required else "WARN"),
        "platform": platform_key,
        "profile_status": report["profile_status"],
        "boxes_checked": report["boxes_checked"],
        "collisions": len(report["collisions"]),
        "regions": sorted({row.get("region") for row in report["collisions"]}),
        "code": report.get("code"),
        "method": "normalized_forbidden_polygons/v1",
        "detail": "hypothesized HUD geometry (UNVERIFIED_HYPOTHESIS); device-measure before trusting",
    }


def qc(project: Path, target: str = "", *, emit_fn=None, probe=None,
       quality_required_fn=None, sha256=None, run=None) -> dict:
    """Use the same grading core in M5 and in the standalone diagnostic CLI."""
    from contentops.workflow.m5_transaction import quality, VideoTransactionError

    emit_callable = emit_fn or emit
    probe_callable = probe or ffprobe_meta
    quality_required_callable = quality_required_fn or current_video_quality_required
    sha_callable = sha256 or _default_sha256
    try:
        with quality(project, target) as (video, receipts, diagnostic):
            return _qc(project.resolve(), video, receipts, diagnostic,
                       emit_fn=emit_callable, probe=probe_callable,
                       quality_required_fn=quality_required_callable,
                       sha256=sha_callable, run=run)
    except (VideoTransactionError, OSError) as exc:
        return {"state": "BLOCKED", "overall": "FAIL", "reason": str(exc),
                "production_ready": False, "publish_authorized": False}


def _qc(project: Path, final: Path, receipts: Path, diagnostic: bool, *,
        emit_fn, probe, quality_required_fn, sha256, run) -> dict:
    from contentops.accounts import read_project_config
    project_yaml = project / "project.yaml"
    config_present = project_yaml.exists() or project_yaml.is_symlink()
    cfg: dict = {}
    if config_present:
        try:
            cfg = read_project_config(project)
        except (OSError, ValueError, RuntimeError, TypeError) as exc:
            return {"state": "BLOCKED", "overall": "FAIL",
                    "reason": f"NATIVE_CANVAS_UNVERIFIED: {exc}"}
    try:
        expected_w, expected_h, expected_aspect = expected_canvas(project, config=cfg)
    except ValueError as exc:
        return {"state": "BLOCKED", "overall": "FAIL", "reason": str(exc)}
    target_name = final.stem

    def emit_checks(checks, *, graded_video_sha256=None):
        return emit_fn(project, checks, target_name, receipts=receipts,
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
        return emit_checks(checks)

    # 2) file size
    try:
        input_sha = sha256(final)
        size = final.stat().st_size
    except OSError:
        checks.append({"id": "graded_video_identity", "ok": False, "severity": "FAIL"})
        return emit_checks(checks)
    checks.append({
        "id": "file_size", "ok": size >= MIN_FILE_BYTES,
        "severity": "FAIL" if size < MIN_FILE_BYTES else "PASS",
        "value_bytes": size,
        "min_bytes": MIN_FILE_BYTES,
    })

    # 3) ffprobe parse
    meta = probe(final)
    parse_ok = bool(meta)
    checks.append({
        "id": "ffprobe_parse", "ok": parse_ok,
        "severity": "FAIL" if not parse_ok else "PASS",
    })
    if not parse_ok:
        return emit_checks(checks)

    streams = meta.get("streams", [])
    video = primary_video_stream(meta) or {}
    audio = next((s for s in streams if s.get("codec_type") == "audio"), {})
    coverage = _video_qc.video_timeline_check(final, meta)
    checks.append(coverage)
    if not coverage["ok"]:
        return emit_checks(checks)

    # One linear FFmpeg decode measures decode integrity, black/freeze runs,
    # loudness, silence and mono phase. Every later check reuses it.
    try:
        decode_before_ok = sha256(final) == input_sha
    except OSError:
        decode_before_ok = False
    if decode_before_ok:
        scan = single_pass_scan(final, facts=meta, run=run, timeout=900)
    else:
        scan = _video_qc.VideoDiagnostics(ok=False, returncode=None,
                                          error_tail="MEDIA_CHANGED_BEFORE_DECODE")
    try:
        after_scan_sha = sha256(final)
    except OSError:
        after_scan_sha = ""

    try:
        width, height, display_aspect = _display_geometry(video)
    except ValueError:
        width, height, display_aspect = 0, 0, None
    duration = coverage["media_end_s"] - coverage["media_start_s"]
    picture_duration = coverage["video_end_s"] - coverage["video_start_s"]

    # 4–5) native resolution and aspect, based on an explicit project target.
    checks.extend(canvas_checks(
        width, height, expected_w, expected_h, expected_aspect, display_aspect=display_aspect))

    # 6) duration
    checks.append(duration_check(project, picture_duration, config=cfg,
                                 config_present=config_present))

    # 7) video codec
    vcodec = video.get("codec_name", "")
    checks.append({
        "id": "video_codec_h264", "ok": vcodec in ("h264", "libx264"),
        "severity": "WARN" if vcodec not in ("h264", "libx264") else "PASS",
        "value": vcodec,
    })

    # 8) current account production needs one actual audible mixed track.
    quality_required = bool(quality_required_fn(project, config=cfg))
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

    # 10) script / storyboard / source_refs (one config parse per run)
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
        checks.append(native_source_geometry_check(project, sb, probe=probe))

    shots = sb.get("shots", []) or []
    real_floor, evidence_mode, content_type = real_source_floor(project, config=cfg)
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
    from contentops.media.real_source_duration import (
        PASS as RSD_PASS, check as check_real_source_duration)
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
            profile = load_named_account(ROOT, _account_slug(project, config=cfg))
            script_data = json.loads((project / "script/script.json").read_text(encoding="utf-8"))
            if not current_roll_authority(project, ROOT, script_data):
                raise ValueError("CURRENT_AB_ROLL_REQUIRED")
            checks.extend(account_composition_checks(project, sb, measured, picture_duration, profile=profile))
            checks.append(account_static_hold(
                final, profile=profile, picture_s=picture_duration,
                diagnostics=scan, analysed_frames=int(coverage.get("decoded_frames") or 0)))
        except (OSError, ValueError, RuntimeError, TypeError, KeyError, AttributeError):
            checks.append({"id": "account_dna_roles", "ok": False, "severity": "FAIL",
                           "detail": "current account and actual typed storyboard evidence required"})
        from assemble_easel import _looped_bgm_span
        audio_span = (_looped_bgm_span(final, env=dict(os.environ), picture=coverage)
                      if has_audio else {"ok": False, "code": "NARRATION_AUDIO_STREAM_REQUIRED"})
        checks.append({**audio_span, "id": "narration_audio_timeline",
                       "severity": "PASS" if audio_span.get("ok") else "FAIL"})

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
    vol = audio_is_not_silence(final, diagnostics=scan)
    checks.append({
        "id": "voice_not_silence", "ok": vol["ok"],
        "severity": ("FAIL" if quality_required else "WARN") if not vol["ok"] else "PASS",
        "max_volume_db": vol["max_volume_db"],
        "mean_volume_db": vol["mean_volume_db"],
    })
    checks.append(mono_phase_check_row(scan, required=quality_required))

    # --- subtitles are burned in and cover the measured speech ----------------
    burned = subtitles_burned(final, sb, meta, run=run)
    checks.append({
        "id": "subtitle_burned_or_track", "ok": burned["ok"],
        "severity": "WARN" if not burned["ok"] else "PASS",
        "method": burned["method"],
        "note": burned.get("note", ""),
    })
    coverage_row = subtitle_coverage_check_row(project, diagnostics=scan,
                                               quality_required=quality_required)
    if coverage_row is not None:
        checks.append(coverage_row)
    hud_row = hud_safe_zone_check_row(project, cfg, expected_w=expected_w,
                                      expected_h=expected_h, expected_aspect=expected_aspect,
                                      storyboard=sb, quality_required=quality_required)
    if hud_row is not None:
        checks.append(hud_row)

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
                    target = (checked_asset_path(rel, repo_root=ROOT, project_root=project)
                              if rel else project / str(asset.get("path") or ""))
                    if derivative_recording(asset):
                        verify_registered(project, ROOT, asset, require_ledger=True)
                    elif recording_path(target, project):
                        continue
                    if (rel or asset.get("path")) and target.is_file():
                        declared += 1
                except (OSError, ValueError, RuntimeError, KeyError, TypeError):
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

    # Full-stream decode integrity bound to the graded file bytes.
    decode_row = {"id": "native_full_decode", "ok": False, "severity": "FAIL"}
    if not decode_before_ok:
        decode_row["code"] = "MEDIA_CHANGED_BEFORE_DECODE"
    elif not scan.ok:
        decode_row.update({"code": "FULL_DECODE_FAILED", "returncode": scan.returncode})
    elif after_scan_sha != input_sha:
        decode_row["code"] = "MEDIA_CHANGED_DURING_DECODE"
    else:
        decode_row.update({"ok": True, "severity": "PASS",
                           "sha256": input_sha, "returncode": 0})
    checks.append(decode_row)

    try:
        current = sha256(final) == input_sha
    except OSError:
        current = False
    if not current:
        checks.append({"id": "graded_video_identity", "ok": False, "severity": "FAIL",
                       "code": "MEDIA_CHANGED_DURING_QC"})
    return emit_checks(checks, graded_video_sha256=input_sha if current else None)


def emit(project: Path, checks: list[dict], target_name: str = "", *,
         receipts: Path, diagnostic: bool, graded_video_sha256: str | None = None) -> dict:
    from contentops.media.qc_canonical import canonical_qc_report
    from contentops.paths import relative_label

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
    from contentops.paths import relative_label
    if isinstance(value, str):
        for base in (project, ROOT):
            base_str = str(base)
            if value.startswith(base_str + os.sep) or value == base_str:
                try:
                    return relative_label(Path(value))
                except Exception:  # noqa: BLE001 - a label must never fail a receipt
                    return value
    return value
