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
import math
import os
import sys
from subprocess import TimeoutExpired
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
    """The account a project declares, or ``""`` when it declares none.

    The measured duration gate is a hard failure for an A/B project and a
    warning for the historical samples, so this value decides a severity. A
    missing YAML parser must not silently turn the gate into a pass, so there is
    a single-line fallback for the one scalar this needs.
    """
    path = Path(project) / "project.yaml"
    if not path.is_file():
        return ""
    try:
        import yaml  # type: ignore

        document = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return str(document.get("account_slug") or "").strip()
    except ImportError:
        pass
    except ValueError:
        return ""
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.strip().startswith("account_slug:"):
            return line.split(":", 1)[1].strip().strip('"').strip("'")
    return ""


def duration_check(project: Path, duration: float) -> dict:
    """Use measured ffprobe duration, not a caller-supplied target."""
    import math
    slug = _account_slug(project)
    upper = 300.0 if slug == "x-superplay-future-intelligence" else MAX_DURATION
    valid = math.isfinite(duration) and MIN_DURATION <= duration <= upper
    severity = "PASS" if valid else "WARN"
    if not math.isfinite(duration) or (slug == "x-superplay-future-intelligence" and duration > upper):
        severity = "FAIL"
    return {"id": "duration_range", "ok": valid, "severity": severity,
            "value_sec": round(duration, 2) if math.isfinite(duration) else None,
            "expected_range_sec": [MIN_DURATION, upper]}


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
            profile = json.loads((ROOT / "config" / "accounts" / f"{slug}.json")
                                 .read_text(encoding="utf-8"))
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


def _audio_windows(path: Path) -> list[tuple[float, float]]:
    """Decode the first audio stream to fixed 100ms stereo/mono energy windows."""
    from array import array
    from math import log10
    from tempfile import TemporaryDirectory

    def db(power: float) -> float:
        return 10 * log10(max(power, 1e-12))

    result = []
    with TemporaryDirectory() as temp:
        pcm = Path(temp) / "audio.raw"
        decoded = hidden_run(
            ["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(path), "-map", "0:a:0",
             "-ac", "2", "-ar", "8000", "-f", "f32le", str(pcm)], timeout=120,
        )
        if decoded.returncode or not pcm.is_file():
            return []
        with pcm.open("rb") as stream:
            for raw in iter(lambda: stream.read(6400), b""):
                if len(raw) < 6400:
                    break
                samples = array("f")
                samples.frombytes(raw)
                if sys.byteorder != "little":
                    samples.byteswap()
                pairs = list(zip(samples[::2], samples[1::2]))
                stereo = sum((l*l+r*r)/2 for l, r in pairs) / len(pairs)
                mono = sum(((l+r)/2)**2 for l, r in pairs) / len(pairs)
                result.append((db(stereo), db(mono)))
    return result


def _sustained(indices: list[int]) -> list[int]:
    """At least three consecutive energetic windows, not a click or peak."""
    from itertools import groupby
    groups = (list(run) for _, run in groupby(enumerate(indices), lambda pair: pair[1] - pair[0]))
    return [value for run in groups if len(run) >= 3 for _, value in run]


def audio_is_not_silence(path: Path, project: Path | None = None,
                         final_sha256: str | None = None) -> dict:
    """Reject physical audio failures; never identify speech from energy alone."""
    minimum_db = -48.0
    max_mono_loss_db = 15.0

    def report(state, *, ok=False, **extra):
        return {"ok": ok, "state": state, "human_listen": "PENDING_FOUNDER_REVIEW",
                "window_ms": 100, "technical_floor_dbfs": minimum_db, **extra}

    try:
        final_sha = final_sha256 or _file_sha256(path)
        final = _audio_windows(path)
        live = _sustained([n for n, (stereo, _) in enumerate(final) if stereo >= minimum_db])
        audible = _sustained([n for n, (stereo, mono) in enumerate(final)
                              if mono >= minimum_db and stereo - mono <= max_mono_loss_db])
        if not live:
            return report("NO_SUSTAINED_AUDIO", video_sha256=final_sha)
        if not audible:
            return report("MONO_CANCELLATION_OR_SILENCE", video_sha256=final_sha)

        # An absent receipt is a legacy/non-M5 storyboard, not evidence of a
        # broken mix. Sustained, mono-compatible audio is still a verified
        # physical signal; only narration provenance stays unverified. A receipt
        # that IS present must still verify or fail closed below.
        receipt_path = project / "receipts" / "narration.json" if project is not None else None
        if receipt_path is None or not receipt_path.is_file():
            return report("SIGNAL_OK_PROVENANCE_UNVERIFIED", ok=True,
                          provenance_state="PROVENANCE_UNVERIFIED",
                          video_sha256=final_sha,
                          note=("sustained mono-compatible audio verified; M5 narration "
                                "receipt absent, so words and sync need human listening"))
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        if not isinstance(receipt, dict) or receipt.get("schema") != "contentops.m5-narration/v1":
            return report("NARRATION_UNVERIFIED", video_sha256=final_sha)
        reference = receipt.get("audio")
        if not isinstance(reference, str) or not reference:
            return report("NARRATION_UNVERIFIED", video_sha256=final_sha)
        source = (project / reference.removeprefix("project://")).resolve()
        if (not source.is_relative_to(project.resolve()) or not source.is_file()
                or _file_sha256(source) != receipt.get("sha256")):
            return report("NARRATION_UNVERIFIED", video_sha256=final_sha)

        # Current bookend composites already bind their observed intro to final bytes.
        offset = 0.0
        bookend = project / "receipts" / "avatar-bookends.json"
        if bookend.is_file():
            composition = json.loads(bookend.read_text(encoding="utf-8")).get("composite") or {}
            if composition and composition.get("state") == "COMPOSED":
                if composition.get("video_sha256") != final_sha:
                    return report("NARRATION_ALIGNMENT_UNVERIFIED", video_sha256=final_sha)
                offset = float(composition["intro_duration_s"])
                if not (0 <= offset <= len(final) / 10):
                    return report("NARRATION_ALIGNMENT_UNVERIFIED", video_sha256=final_sha)
        source_windows = _audio_windows(source)
        lines = receipt.get("lines")
        if not isinstance(lines, list) or not lines:
            return report("NARRATION_ALIGNMENT_UNVERIFIED", video_sha256=final_sha)
        wanted = set()
        previous = 0.0
        for row in lines:
            start = float(row["start"])
            end = start + float(row["duration"])
            if not previous <= start < end <= len(source_windows) / 10 + 0.11:
                return report("NARRATION_ALIGNMENT_UNVERIFIED", video_sha256=final_sha)
            previous = end
            wanted.update(i for i in range(round(start * 10), round(end * 10))
                          if i < len(source_windows))
        expected = _sustained([i for i, (_, mono) in enumerate(source_windows)
                               if i in wanted and mono >= minimum_db])
        if not expected:
            return report("NARRATION_SOURCE_NOT_SUSTAINED", video_sha256=final_sha)
        offset_windows = round(offset * 10)
        available = set(audible)
        retained = sum((i + offset_windows) in available for i in expected)
        ratio = retained / len(expected)
        if _file_sha256(source) != receipt["sha256"] or _file_sha256(path) != final_sha:
            return report("AUDIO_INPUT_CHANGED")
        return report("SIGNAL_OK_LISTEN_REQUIRED" if ratio >= 0.8 else "NARRATION_WINDOWS_MISSING",
                      ok=ratio >= 0.8, coverage_ratio=round(ratio, 3),
                      reference_active_windows=len(expected), matched_windows=retained,
                      video_sha256=final_sha, narration_sha256=receipt["sha256"])
    except (OSError, ValueError, TypeError, KeyError, AttributeError, TimeoutExpired):
        return report("NARRATION_UNVERIFIED")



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
        import yaml  # type: ignore

        document = yaml.safe_load(manifest.read_text(encoding="utf-8")) or {}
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


def color_metadata_check(video: dict) -> dict:
    """Inspect pixel format, color range and BT.709 VUI metadata.

    Full-range ``pc`` / ``yuvj420p`` causes washed-out or crushed playback on
    mobile players and returns ``WARN`` (blocking account-bound M5 runs).
    Standard ``yuv420p`` with an incomplete BT.709 triad reports ``INFO`` so
    missing VUI tags stay visible without breaking legacy fixtures.
    """
    pix_fmt = str(video.get("pix_fmt") or "").strip().lower() or None
    color_range = str(video.get("color_range") or "").strip().lower() or None
    color_space = str(video.get("color_space") or "").strip().lower() or None
    color_primaries = str(video.get("color_primaries") or "").strip().lower() or None
    color_transfer = str(video.get("color_transfer") or "").strip().lower() or None
    triad_complete = (
        pix_fmt == "yuv420p"
        and color_range == "tv"
        and color_space == "bt709"
        and color_primaries == "bt709"
        and color_transfer == "bt709"
    )
    is_full_range_or_yuvj = (pix_fmt == "yuvj420p") or (color_range == "pc")
    if is_full_range_or_yuvj:
        ok, severity, code = False, "WARN", "FULL_RANGE_OR_YUVJ"
    elif triad_complete:
        ok, severity, code = True, "PASS", "BT709_LIMITED_COMPLETE"
    else:
        ok, severity, code = True, "INFO", "BT709_METADATA_INCOMPLETE"
    return {
        "id": "color_metadata",
        "ok": ok,
        "severity": severity,
        "code": code,
        "bt709_triad_complete": triad_complete,
        "pix_fmt": pix_fmt,
        "color_range": color_range,
        "color_space": color_space,
        "color_primaries": color_primaries,
        "color_transfer": color_transfer,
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


# --- founder-adopted rhythm checks (E10) -----------------------------------

_RHYTHM_ANALYSIS_DEFAULTS = {
    "sample_fps": 5.0,
    "sample_width": 90,
    "active_frame_mad": 0.35,
    "big_cut_mad": 10.0,
    "silence_noise_db": -40.0,
    "silence_min_duration_s": 0.30,
}

_RHYTHM_THRESHOLD_DEFAULTS = {
    "rhythm_active_frame_ratio": {"value": 0.50, "comparator": ">="},
    "rhythm_static_hold": {"account_key": "retention.max_static_hold_s", "comparator": "<="},
    "rhythm_pause_uniformity": {"min_count": 3, "max_duration_spread_s": 0.15},
    "rhythm_total_silence": {"value": 0.15, "comparator": "<="},
}


def _rhythm_config() -> tuple[dict, dict]:
    """Sampling values and founder-adopted threshold entries from the rubric.

    An entry is enforced (may contribute FAIL) only when the rubric entry sets
    ``enforced: true``; otherwise a violation is reported as WARN.
    """
    analysis = dict(_RHYTHM_ANALYSIS_DEFAULTS)
    thresholds = {
        key: {**defaults, "source": "founder_adopted", "enforced": False}
        for key, defaults in _RHYTHM_THRESHOLD_DEFAULTS.items()
    }
    try:
        from contentops.media.video_eval import load_rubric
        rubric = load_rubric()
    except (ImportError, OSError, ValueError, TypeError):
        return analysis, thresholds
    for key in list(analysis):
        entry = (rubric.get("analysis") or {}).get(key)
        value = entry.get("value") if isinstance(entry, dict) else None
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            analysis[key] = float(value)
    for key in list(thresholds):
        entry = (rubric.get("thresholds") or {}).get(key)
        if isinstance(entry, dict):
            thresholds[key] = {
                **thresholds[key], **entry,
                "enforced": entry.get("enforced") is True,
            }
    return analysis, thresholds


def _rhythm_not_run(check_id: str, entry: dict, reason: str) -> dict:
    return {
        "id": check_id,
        "ok": False,
        "severity": "INFO",
        "state": "NOT_RUN",
        "source": entry.get("source", "founder_adopted"),
        "enforced": entry.get("enforced") is True,
        "reason": reason,
    }


def _rhythm_outcome(ok: bool, enforced: bool) -> str:
    if ok:
        return "PASS"
    return "FAIL" if enforced else "WARN"


def rhythm_checks(final: Path, project: Path, duration: float, video: dict,
                  has_audio: bool) -> list[dict]:
    """Founder-adopted E10 rhythm checks measured through ``video_eval``.

    Measured values come from the same 5 fps grayscale MAD and silencedetect
    helpers the standalone evaluator uses. Missing tools or inputs yield
    ``NOT_RUN`` (severity INFO), never a failure.
    """
    from contentops.media import video_eval

    analysis, thresholds = _rhythm_config()
    check_ids = list(thresholds)
    tools = video_eval.tools_available()
    if not (tools.get("ffmpeg") and tools.get("ffprobe")):
        missing = ", ".join(name for name, present in tools.items() if not present)
        return [
            _rhythm_not_run(check_id, thresholds[check_id],
                            f"missing media tools: {missing or 'ffmpeg/ffprobe'}")
            for check_id in check_ids
        ]

    results: list[dict] = []
    motion: dict = {}
    motion_error = ""
    try:
        motion = video_eval.measure_motion(
            final,
            stream_index=int(video.get("index", 0) or 0),
            width=int(video.get("width", 0) or 0),
            height=int(video.get("height", 0) or 0),
            sample_fps=float(analysis["sample_fps"]),
            sample_width=int(analysis["sample_width"]),
            active_threshold_mad=float(analysis["active_frame_mad"]),
            big_cut_threshold_mad=float(analysis["big_cut_mad"]),
        )
        if not motion.get("available"):
            motion_error = motion.get("error") or "motion sampling unavailable"
    except Exception as exc:  # noqa: BLE001 - measurement failure is reported, not raised
        motion = {"available": False}
        motion_error = f"motion sampling failed: {type(exc).__name__}"

    # 1) active-frame ratio ---------------------------------------------------
    entry = thresholds["rhythm_active_frame_ratio"]
    enforced = entry.get("enforced") is True
    if not motion.get("available") or motion.get("active_ratio") is None:
        results.append(_rhythm_not_run("rhythm_active_frame_ratio", entry,
                                       motion_error or "no frame comparisons"))
    else:
        ratio = float(motion["active_ratio"])
        minimum = float(entry.get("value", 0.50))
        ok = ratio >= minimum
        results.append({
            "id": "rhythm_active_frame_ratio",
            "ok": ok,
            "severity": _rhythm_outcome(ok, enforced),
            "value": round(ratio, 4),
            "min": minimum,
            "active_comparisons": motion.get("active_comparisons"),
            "comparisons": motion.get("comparisons"),
            "sample_fps": motion.get("sample_fps"),
            "active_threshold_mad": motion.get("active_threshold_mad"),
            "source": entry.get("source", "founder_adopted"),
            "enforced": enforced,
            "note": entry.get("note", ""),
        })

    # 2) longest static hold vs account DNA ----------------------------------
    entry = thresholds["rhythm_static_hold"]
    enforced = entry.get("enforced") is True
    account = _account_slug(project)
    hold = motion.get("longest_static_hold_s") if motion.get("available") else None
    if hold is None:
        results.append(_rhythm_not_run("rhythm_static_hold", entry,
                                       motion_error or "no frame comparisons"))
    elif not account:
        results.append(_rhythm_not_run(
            "rhythm_static_hold", entry,
            "no account_slug declared; account DNA static hold limit unavailable"))
    else:
        limit = None
        account_slug = account
        try:
            resolved = video_eval.resolve_account(account)
            account_slug = resolved["slug"]
            key_path = str(entry.get("account_key", "retention.max_static_hold_s"))
            node = resolved["dna"]
            for part in key_path.split("."):
                node = node.get(part) if isinstance(node, dict) else None
            if (isinstance(node, (int, float)) and not isinstance(node, bool)
                    and math.isfinite(float(node))):
                limit = float(node)
        except (video_eval.VideoEvalError, TypeError, ValueError):
            limit = None
        if limit is None:
            results.append(_rhythm_not_run(
                "rhythm_static_hold", entry,
                f"account {account} declares no numeric {entry.get('account_key')}"))
        else:
            ok = float(hold) <= limit
            results.append({
                "id": "rhythm_static_hold",
                "ok": ok,
                "severity": _rhythm_outcome(ok, enforced),
                "value": round(float(hold), 4),
                "max": limit,
                "account": account_slug,
                "source": entry.get("source", "founder_adopted"),
                "enforced": enforced,
                "note": entry.get("note", ""),
            })

    # 3-4) silence: uniform mechanical pauses and total silence ratio -------
    pause_entry = thresholds["rhythm_pause_uniformity"]
    silence_entry = thresholds["rhythm_total_silence"]
    if not has_audio:
        reason = "no audio stream; silences were not measured"
        results.append(_rhythm_not_run("rhythm_pause_uniformity", pause_entry, reason))
        results.append(_rhythm_not_run("rhythm_total_silence", silence_entry, reason))
        return results

    duration_s = (
        float(duration)
        if isinstance(duration, (int, float))
        and math.isfinite(float(duration))
        and float(duration) > 0
        else None
    )
    silence: dict = {}
    silence_error = ""
    try:
        silence = video_eval.measure_silences(
            final,
            duration_s,
            noise_db=float(analysis["silence_noise_db"]),
            min_duration_s=float(analysis["silence_min_duration_s"]),
        )
        if not silence.get("available"):
            silence_error = silence.get("error") or "silencedetect unavailable"
    except Exception as exc:  # noqa: BLE001
        silence = {"available": False}
        silence_error = f"silencedetect failed: {type(exc).__name__}"

    if not silence.get("available"):
        results.append(_rhythm_not_run("rhythm_pause_uniformity", pause_entry,
                                       silence_error))
        results.append(_rhythm_not_run("rhythm_total_silence", silence_entry,
                                       silence_error))
        return results

    summary = video_eval.summarize_silences(
        silence.get("silences") or [],
        uniform_min_count=int(pause_entry.get("min_count", 3)),
        uniform_max_spread_s=float(pause_entry.get("max_duration_spread_s", 0.15)),
    )
    enforced = pause_entry.get("enforced") is True and bool(account)
    flagged = bool(summary["uniform_mechanical_pauses"])
    ok = not flagged
    results.append({
        "id": "rhythm_pause_uniformity",
        "ok": ok,
        "severity": _rhythm_outcome(ok, enforced),
        "pause_count": summary["count"],
        "shortest_s": summary["shortest_s"],
        "longest_s": summary["longest_s"],
        "duration_spread_s": summary["duration_spread_s"],
        "min_count": int(pause_entry.get("min_count", 3)),
        "max_duration_spread_s": float(pause_entry.get("max_duration_spread_s", 0.15)),
        "uniform_mechanical_pauses": flagged,
        "noise_db": silence.get("noise_db"),
        "min_duration_s": silence.get("min_duration_s"),
        "source": pause_entry.get("source", "founder_adopted"),
        "enforced": enforced,
        "note": pause_entry.get("note", ""),
    })

    enforced = silence_entry.get("enforced") is True and bool(account)
    if duration_s is None:
        results.append(_rhythm_not_run("rhythm_total_silence", silence_entry,
                                       "video duration unavailable"))
    else:
        ratio = round(float(summary["total_s"]) / duration_s, 4)
        maximum = float(silence_entry.get("value", 0.15))
        ok = ratio <= maximum
        results.append({
            "id": "rhythm_total_silence",
            "ok": ok,
            "severity": _rhythm_outcome(ok, enforced),
            "value": ratio,
            "max": maximum,
            "total_silence_s": summary["total_s"],
            "duration_s": round(duration_s, 4),
            "pause_count": summary["count"],
            "noise_db": silence.get("noise_db"),
            "min_duration_s": silence.get("min_duration_s"),
            "source": silence_entry.get("source", "founder_adopted"),
            "enforced": enforced,
            "note": silence_entry.get("note", ""),
        })
    return results


def _subtitles_burned(video: Path, sb: dict, project: Path | None = None) -> dict:
    """Treat decoded matching cues or version-bound Easel burn evidence as proof."""
    from contentops.media.jianying_handoff import HandoffError, parse_srt
    from contentops.paths import resolve_label

    declared = sb.get("subtitle")
    if not isinstance(declared, str) or not declared or project is None:
        return {"ok": False, "method": "subtitle_unverified", "note": "current subtitle source not declared"}
    project = project.resolve()
    declared = declared.removeprefix("project://")
    expected = next((path for candidate in (project / declared, resolve_label(declared, ROOT))
                     if (path := candidate.resolve()).is_relative_to(project) and path.is_file()), None)
    if expected is None or expected.suffix.lower() not in {".srt", ".ass"}:
        return {"ok": False, "method": "subtitle_unverified",
                "note": "current project subtitle unavailable"}
    kind = expected.suffix.lower()
    try:
        source_bytes = expected.read_bytes()
    except OSError:
        return {"ok": False, "method": "subtitle_unverified",
                "note": "current project subtitle unavailable"}

    expected_cues = None
    meta = None
    if kind == ".srt":
        try:
            expected_cues = parse_srt(source_bytes.decode("utf-8-sig"))
            if any(a["start"] > b["start"] for a, b in zip(expected_cues, expected_cues[1:])):
                raise ValueError
        except (UnicodeError, ValueError, HandoffError):
            return {"ok": False, "method": "subtitle_unverified",
                    "note": "current source has invalid cues"}

        meta = ffprobe_meta(video)
        source_video = next((stream for stream in meta.get("streams", [])
                             if stream.get("codec_type") == "video"), {})
        try:
            playable = float(source_video.get("duration") or meta.get("format", {}).get("duration") or 0)
            if (not (0 < playable < float("inf"))
                    or any(cue["start"] < 0 or cue["end"] > playable + 0.02 for cue in expected_cues)):
                raise ValueError
        except (ValueError, TypeError):
            return {"ok": False, "method": "subtitle_unverified",
                    "note": "cue ranges exceed the current video"}
    elif not source_bytes:
        return {"ok": False, "method": "subtitle_unverified",
                "note": "current source has invalid cues"}

    source_digest = hashlib.sha256(source_bytes).hexdigest()
    try:
        video_digest = _file_sha256(video)
    except OSError:
        video_digest = None

    def proof_matches(proof: object) -> bool:
        if not isinstance(proof, dict):
            return False
        if kind == ".srt":
            allowed_methods = {"easel_ffmpeg_srt_burn/v1", "ffmpeg_srt_burn/v1"}
            typed_digest = proof.get("srt_sha256")
        else:
            allowed_methods = {"easel_ffmpeg_ass_burn/v1", "easel_ffmpeg_srt_burn/v1"}
            typed_digest = proof.get("ass_sha256")
        if proof.get("method") not in allowed_methods:
            return False
        declared_digest = proof.get("source_sha256")
        if typed_digest is None and declared_digest is None:
            return False
        if typed_digest is not None and typed_digest != source_digest:
            return False
        if declared_digest is not None and declared_digest != source_digest:
            return False
        return bool(video_digest) and proof.get("video_sha256") == video_digest

    try:
        record = json.loads((project / "receipts" / "compose.json").read_text(encoding="utf-8"))
        if record.get("status") == "OK" and proof_matches(record.get("subtitle_burn_evidence")):
            return {"ok": True, "method": "easel_burn_bound_to_current_bytes",
                    "note": "composition evidence, not human visual or sync review",
                    "layout_advice": record["subtitle_burn_evidence"].get("layout_advice")}
    except (OSError, ValueError, AttributeError):
        pass

    sidecar = video.with_suffix(video.suffix + ".subtitle-burn.json")
    try:
        record = json.loads(sidecar.read_text(encoding="utf-8"))
        proof = record.get("subtitle_burn_evidence") if isinstance(record, dict) else None
        bound_video = record.get("video") if isinstance(record, dict) else None
        if (isinstance(record, dict)
                and record.get("status", "OK") == "OK"
                and isinstance(bound_video, str)
                and Path(bound_video).resolve() == video.resolve()
                and record.get("video_sha256") in (None, video_digest)
                and proof_matches(proof)):
            return {"ok": True, "method": "easel_burn_bound_to_current_bytes",
                    "note": "output-bound sidecar evidence, not human visual or sync review",
                    "layout_advice": proof.get("layout_advice")}
    except (OSError, ValueError, AttributeError):
        pass

    if kind == ".srt":
        for offset, _ in enumerate(s for s in (meta or {}).get("streams", [])
                                   if s.get("codec_type") == "subtitle"):
            try:
                decoded = hidden_run(
                    ["ffmpeg", "-nostdin", "-v", "error", "-i", str(video),
                     "-map", f"0:s:{offset}", "-f", "srt", "-"],
                    capture_output=True, text=True, encoding="utf-8", timeout=30,
                )
                if decoded.returncode != 0:
                    continue
                cues = parse_srt(decoded.stdout)
            except (OSError, ValueError, HandoffError, TimeoutExpired):
                continue
            if len(cues) == len(expected_cues) and all(
                    actual["text"] == wanted["text"]
                    and abs(actual["start"] - wanted["start"]) <= 0.02
                    and abs(actual["end"] - wanted["end"]) <= 0.02
                    for actual, wanted in zip(cues, expected_cues)):
                return {"ok": True, "method": "decoded_matching_subtitle_track",
                        "note": "matching text and times; player visibility and spoken sync still need review"}
    return {"ok": False, "method": "subtitle_unverified",
            "note": "no matching decoded track or current burn evidence; brightness is not proof"}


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
    if "media_end_s" not in coverage:
        return emit(checks)

    width = video.get("width", 0)
    height = video.get("height", 0)
    duration = coverage["media_end_s"] - coverage["media_start_s"]

    # 4–5) native resolution and aspect, based on an explicit project target.
    checks.extend(_canvas_checks(
        int(width or 0), int(height or 0), expected_w, expected_h, expected_aspect))

    # 6) duration
    checks.append(duration_check(project, duration))

    # 7) video codec & color metadata
    vcodec = video.get("codec_name", "")
    checks.append({
        "id": "video_codec_h264", "ok": vcodec in ("h264", "libx264"),
        "severity": "WARN" if vcodec not in ("h264", "libx264") else "PASS",
        "value": vcodec,
    })
    checks.append(color_metadata_check(video))

    # 8) audio present
    has_audio = bool(audio)
    checks.append({
        "id": "audio_present", "ok": has_audio,
        "severity": "WARN" if not has_audio else "PASS",
    })

    # 9) audio codec
    acodec = audio.get("codec_name", "")
    checks.append({
        "id": "audio_codec_aac", "ok": acodec in ("aac",),
        "severity": "WARN" if acodec not in ("aac",) else "PASS",
        "value": acodec,
    })

    # 9b) founder-adopted rhythm checks (E10), measured via video_eval
    try:
        checks.extend(rhythm_checks(final, project, duration, video, has_audio))
    except Exception as exc:  # noqa: BLE001 - QC must report, not crash
        checks.append({"id": "rhythm_checks", "ok": False, "severity": "INFO",
                       "state": "NOT_RUN",
                       "reason": f"rhythm checks unavailable: {type(exc).__name__}"})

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
    measured = check_real_source_duration(project, output_duration_s=duration,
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

    # Physical signal evidence is separate from human speech/listening approval.
    if final.exists():
        vol = audio_is_not_silence(final, project, input_sha)
        required_voice = bool(sb.get("narration") or (project / "receipts/narration.json").is_file())
        checks.append({
            **vol, "id": "voice_not_silence",
            "severity": "PASS" if vol["ok"] else ("FAIL" if required_voice else "WARN"),
        })
        if required_voice:
            note = "Listen to the current final export; energy is not speech or sync evidence"
            if vol.get("provenance_state") == "PROVENANCE_UNVERIFIED":
                note = ("M5 narration receipt is absent, so narration provenance is "
                        "unverified; sustained mono-compatible audio is proven, but "
                        "listen to the current final export for words and sync")
            checks.append({"id": "narration_intelligibility", "ok": False,
                           "severity": "INFO", "state": "NEEDS_HUMAN", "note": note})


    # --- subtitles are burned in ---------------------------------------------
    burned = _subtitles_burned(final, sb, project)
    subtitle_required = bool(sb.get("subtitle") or any(
        isinstance(shot, dict) and (shot.get("caption") or shot.get("subtitle"))
        for shot in sb.get("shots") or []
    ))
    checks.append({
        "id": "subtitle_burned_or_track", "ok": burned["ok"],
        "severity": "PASS" if burned["ok"] else ("FAIL" if subtitle_required else "INFO"),
        "method": burned["method"],
        "note": burned.get("note", ""),
        "layout_advice": burned.get("layout_advice"),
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
                target = (ROOT / rel) if rel else (project / str(asset.get("path") or ""))
                if rel or asset.get("path"):
                    if target.is_file():
                        declared += 1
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
          graded_video_sha256: str | None = None,
          receipts: Path | None = None, diagnostic: bool = False) -> dict:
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

    receipts = Path(receipts) if receipts is not None else project / "receipts"
    receipts.mkdir(parents=True, exist_ok=True)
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
