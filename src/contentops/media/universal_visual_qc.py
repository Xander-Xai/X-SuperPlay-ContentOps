"""Engine-agnostic visual and A/V QC gate (`stage_visual_qc`).

Decoupled from Huashu `film_gate.py`. Verifies:
1. A/V total duration drift <= 100ms
2. No prolonged black frames or dead silence
3. `receipts/narration.json` comes from `minimax_native` with `is_mock == false`
4. No continuous > 4.0s static unchanged visual segment (FFmpeg `freezedetect` + timeline gaps)
5. Contact sheet (`receipts/qa_contact_sheet.png`) at 0%, 20%, 40%, 60%, 80%, 95% labeled
   with exact timestamp and rendering engine name.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from process_utils import hidden_run  # noqa: E402

SAMPLE_PERCENTS = (0, 20, 40, 60, 80, 95)
MAX_AV_DRIFT_MS = 100
MAX_BLACK_SEC = 0.50
MAX_DEAD_SILENCE_SEC = 2.50
MIN_MEAN_VOLUME_DB = -55.0
MAX_STATIC_SEC = 4.00

_BLACK_DUR_RE = re.compile(r"black_duration:([0-9.]+)")
_SILENCE_DUR_RE = re.compile(r"silence_duration:([0-9.]+)")
_MEAN_VOL_RE = re.compile(r"mean_volume:\s*(-?[0-9.]+)\s*dB")
_FREEZE_DUR_RE = re.compile(r"freeze_duration:([0-9.]+)")


def _probe_streams(video_path: Path) -> Dict[str, Any]:
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "stream=codec_type,codec_name,width,height,duration,pix_fmt:format=duration",
        "-of", "json", str(video_path),
    ]
    proc = hidden_run(cmd, cwd=str(ROOT), timeout=60)
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {(proc.stderr or '')[:300]}")
    data = json.loads(proc.stdout or "{}")
    streams = data.get("streams") or []
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    fmt_dur_s = float((data.get("format") or {}).get("duration") or 0.0)
    v_dur_s = float((v_stream or {}).get("duration") or fmt_dur_s or 0.0)
    a_dur_s = float((a_stream or {}).get("duration") or fmt_dur_s or 0.0)
    return {
        "has_video": v_stream is not None,
        "has_audio": a_stream is not None,
        "width": int((v_stream or {}).get("width") or 0),
        "height": int((v_stream or {}).get("height") or 0),
        "pix_fmt": (v_stream or {}).get("pix_fmt"),
        "format_duration_ms": int(round(fmt_dur_s * 1000.0)),
        "video_duration_ms": int(round(v_dur_s * 1000.0)),
        "audio_duration_ms": int(round(a_dur_s * 1000.0)),
    }


def _check_black_freeze_and_audio(video_path: Path, *, max_static_sec: float = MAX_STATIC_SEC) -> Dict[str, Any]:
    cmd = [
        "ffmpeg", "-hide_banner", "-nostdin", "-i", str(video_path),
        "-vf", f"blackdetect=d=0.40:pix_th=0.10,freezedetect=n=-60dB:d={max_static_sec:.2f}",
        "-af", "silencedetect=n=-55dB:d=0.80,volumedetect",
        "-f", "null", "-",
    ]
    proc = hidden_run(cmd, cwd=str(ROOT), timeout=240)
    stderr = proc.stderr or ""
    black_durs = [float(x) for x in _BLACK_DUR_RE.findall(stderr)]
    silence_durs = [float(x) for x in _SILENCE_DUR_RE.findall(stderr)]
    freeze_durs = [float(x) for x in _FREEZE_DUR_RE.findall(stderr)]
    vol_match = _MEAN_VOL_RE.search(stderr)
    mean_vol = float(vol_match.group(1)) if vol_match else -99.0
    return {
        "returncode": proc.returncode,
        "black_intervals": black_durs,
        "max_black_s": max(black_durs, default=0.0),
        "silence_intervals": silence_durs,
        "max_silence_s": max(silence_durs, default=0.0),
        "freeze_intervals": freeze_durs,
        "max_freeze_s": max(freeze_durs, default=0.0),
        "mean_volume_db": mean_vol,
    }


def _engine_for_timestamp(ms: int, routing_doc: Optional[Mapping[str, Any]]) -> str:
    if not isinstance(routing_doc, Mapping):
        return "unknown"
    for row in routing_doc.get("beats") or routing_doc.get("shots") or []:
        if not isinstance(row, Mapping):
            continue
        s = row.get("start_ms")
        e = row.get("end_ms")
        if s is not None and e is not None and int(s) <= ms <= int(e):
            return str(row.get("engine_id") or row.get("backend") or "hyperframes")
    return str(routing_doc.get("default_compositor") or routing_doc.get("primary_engine") or "hyperframes")


def _build_contact_sheet(
    *,
    video_path: Path,
    duration_ms: int,
    out_sheet: Path,
    work_dir: Path,
    routing_doc: Optional[Mapping[str, Any]],
) -> List[Dict[str, Any]]:
    work_dir.mkdir(parents=True, exist_ok=True)
    out_sheet.parent.mkdir(parents=True, exist_ok=True)
    frames_meta: List[Dict[str, Any]] = []
    tiles: List[Image.Image] = []
    tile_w, tile_h = 360, 640
    font = ImageFont.load_default()

    max_safe_s = max(0.0, (duration_ms / 1000.0) - 0.06)
    for pct in SAMPLE_PERCENTS:
        ts_ms = int(round((duration_ms * pct) / 100.0))
        ts_s = min(max_safe_s, ts_ms / 1000.0)
        frame_path = work_dir / f"frame-{pct:02d}.png"
        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-nostdin",
            "-ss", f"{ts_s:.3f}", "-i", str(video_path),
            "-frames:v", "1", "-q:v", "2", str(frame_path),
        ]
        proc = hidden_run(cmd, cwd=str(ROOT), timeout=60)
        engine_name = _engine_for_timestamp(ts_ms, routing_doc)
        if proc.returncode == 0 and frame_path.is_file():
            img = Image.open(frame_path).convert("RGB").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        else:
            img = Image.new("RGB", (tile_w, tile_h), (36, 36, 40))

        draw = ImageDraw.Draw(img)
        label = f"{pct}% | {ts_s:.2f}s | {engine_name}"
        draw.rectangle([(0, 0), (tile_w, 34)], fill=(24, 24, 27))
        draw.text((10, 10), label, fill=(244, 242, 237), font=font)
        tiles.append(img)
        frames_meta.append({
            "percent": pct,
            "timestamp_ms": ts_ms,
            "timestamp_s": round(ts_s, 3),
            "engine_id": engine_name,
            "extracted": frame_path.is_file(),
        })

    cols, rows = 3, 2
    sheet = Image.new("RGB", (tile_w * cols, tile_h * rows), (24, 24, 27))
    for i, tile in enumerate(tiles):
        x = (i % cols) * tile_w
        y = (i // cols) * tile_h
        sheet.paste(tile, (x, y))
    sheet.save(out_sheet, format="PNG")
    return frames_meta


def _check_narration_receipt(project: Path) -> Dict[str, Any]:
    nar_path = project / "receipts" / "narration.json"
    if not nar_path.is_file():
        return {"pass": False, "reason": "receipts/narration.json is missing"}
    try:
        doc = json.loads(nar_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {"pass": False, "reason": f"narration.json invalid JSON: {exc}"}

    provider = str(doc.get("provider") or "").strip()
    engine = str(doc.get("engine") or "").strip()
    is_mock = doc.get("is_mock")
    if is_mock is not False:
        return {
            "pass": False,
            "provider": provider or engine,
            "is_mock": is_mock,
            "reason": f"narration.json must explicitly set is_mock=false (got {is_mock!r})",
        }
    if provider != "minimax_native" and engine != "minimax_speech":
        return {
            "pass": False,
            "provider": provider or engine,
            "is_mock": is_mock,
            "reason": f"narration.json provider must be 'minimax_native' (got {provider!r} / {engine!r})",
        }
    return {
        "pass": True,
        "provider": provider or "minimax_native",
        "engine": engine,
        "is_mock": False,
        "duration_s": doc.get("duration_s"),
    }


def run_universal_visual_qc(
    *,
    project: Path,
    slug: str,
    video_path: Path,
    max_av_drift_ms: int = MAX_AV_DRIFT_MS,
    max_static_sec: float = MAX_STATIC_SEC,
) -> Dict[str, Any]:
    """Run engine-agnostic A/V + freeze + MiniMax gate and generate `qa_contact_sheet.png`."""
    if not video_path.is_file():
        raise RuntimeError(f"final video not found for visual QC: {video_path}")

    streams = _probe_streams(video_path)
    av_stats = _check_black_freeze_and_audio(video_path, max_static_sec=max_static_sec)
    nar_check = _check_narration_receipt(project)

    routing_path = project / "receipts" / "engine_routing.json"
    routing_doc: Optional[Dict[str, Any]] = None
    if routing_path.is_file():
        try:
            routing_doc = json.loads(routing_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            routing_doc = None

    receipts_dir = project / "receipts"
    contact_sheet = receipts_dir / "qa_contact_sheet.png"
    frames_meta = _build_contact_sheet(
        video_path=video_path,
        duration_ms=streams["format_duration_ms"],
        out_sheet=contact_sheet,
        work_dir=project / "work" / "qc-frames",
        routing_doc=routing_doc,
    )
    # Mirror legacy path for existing callers expecting visual-contact-sheet.png
    legacy_sheet = receipts_dir / "visual-contact-sheet.png"
    legacy_sheet.write_bytes(contact_sheet.read_bytes())

    av_drift_ms = abs(streams["video_duration_ms"] - streams["audio_duration_ms"])
    nar_drift_ms = None
    if nar_check.get("duration_s"):
        nar_drift_ms = abs(streams["format_duration_ms"] - int(round(float(nar_check["duration_s"]) * 1000)))

    checks = {
        "av_stream_present": {
            "pass": bool(streams["has_video"] and streams["has_audio"]),
            "has_video": streams["has_video"],
            "has_audio": streams["has_audio"],
        },
        "av_sync_within_100ms": {
            "pass": bool(streams["has_audio"]) and av_drift_ms <= max_av_drift_ms and (nar_drift_ms is None or nar_drift_ms <= max_av_drift_ms),
            "av_drift_ms": av_drift_ms,
            "narration_drift_ms": nar_drift_ms,
            "threshold_ms": max_av_drift_ms,
        },
        "no_black_frames": {
            "pass": av_stats["max_black_s"] <= MAX_BLACK_SEC,
            "max_black_s": round(av_stats["max_black_s"], 3),
            "threshold_s": MAX_BLACK_SEC,
        },
        "no_dead_silence": {
            "pass": av_stats["mean_volume_db"] > MIN_MEAN_VOLUME_DB and av_stats["max_silence_s"] < MAX_DEAD_SILENCE_SEC,
            "mean_volume_db": av_stats["mean_volume_db"],
            "max_silence_s": round(av_stats["max_silence_s"], 3),
        },
        "narration_minimax_native_real": nar_check,
        "no_static_shot_over_4s": {
            "pass": av_stats["max_freeze_s"] <= max_static_sec,
            "max_freeze_s": round(av_stats["max_freeze_s"], 3),
            "threshold_s": max_static_sec,
        },
        "contact_sheet_generated": {
            "pass": contact_sheet.is_file() and all(f.get("extracted") for f in frames_meta),
            "path": "project://receipts/qa_contact_sheet.png",
            "frames": frames_meta,
        },
    }

    failures = [name for name, res in checks.items() if not res.get("pass")]
    state = "PASS" if not failures else "FAIL"
    return {
        "schema": "contentops.visual-gate/v2",
        "gate_engine": "universal_ffmpeg_qc",
        "slug": slug,
        "state": state,
        "gate_light": "GREEN" if state == "PASS" else "RED",
        "failures": failures,
        "reason": None if not failures else f"failed visual QC checks: {', '.join(failures)}",
        "checks": checks,
        "metrics": {
            **streams,
            "av_drift_ms": av_drift_ms,
            "max_freeze_s": av_stats["max_freeze_s"],
            "mean_volume_db": av_stats["mean_volume_db"],
        },
        "contact_sheet": "project://receipts/qa_contact_sheet.png",
        "legacy_contact_sheet": "project://receipts/visual-contact-sheet.png",
        "production_ready": False,
        "publish_authorized": False,
        "human_review": "PENDING_FOUNDER_REVIEW",
    }
