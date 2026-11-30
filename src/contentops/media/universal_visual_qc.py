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
MAX_FPS_DRIFT = 0.5
WARN_BG_RGB_DISTANCE = 8.0
MAX_BG_RGB_DISTANCE = 12.0
FREEZE_CONTENT_TOP_FRAC = 0.10
FREEZE_CONTENT_HEIGHT_FRAC = 0.64

_BLACK_DUR_RE = re.compile(r"black_duration:\s*([0-9.]+)")
_SILENCE_DUR_RE = re.compile(r"silence_duration:\s*([0-9.]+)")
_MEAN_VOL_RE = re.compile(r"mean_volume:\s*(-?[0-9.]+)\s*dB")
_FREEZE_START_RE = re.compile(r"freeze_start:\s*([0-9.]+)")
_FREEZE_DUR_RE = re.compile(r"freeze_duration:\s*([0-9.]+)")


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


def _check_black_freeze_and_audio(
    video_path: Path,
    *,
    max_static_sec: float = MAX_STATIC_SEC,
    has_audio: bool = True,
    duration_s: float = 0.0,
) -> Dict[str, Any]:
    # Crop out top progress track / telemetry strip (~0..10%) and bottom subtitle safe zone (~74%..100%)
    # before running freezedetect so a ticking progress bar or subtitles cannot mask a static center stage.
    crop_expr = (
        f"crop=iw:trunc(ih*{FREEZE_CONTENT_HEIGHT_FRAC:.2f}/2)*2:0:trunc(ih*{FREEZE_CONTENT_TOP_FRAC:.2f}/2)*2"
    )
    filter_parts = [
        "[0:v]split=2[v_black][v_mid]",
        "[v_black]blackdetect=d=0.40:pix_th=0.10[vb]",
        f"[v_mid]{crop_expr},freezedetect=n=-60dB:d={max_static_sec:.2f}[vf]",
    ]
    maps = ["-map", "[vb]", "-map", "[vf]"]
    if has_audio:
        filter_parts.append("[0:a]silencedetect=n=-55dB:d=0.80,volumedetect[ao]")
        maps.extend(["-map", "[ao]"])
    cmd = [
        "ffmpeg", "-hide_banner", "-nostdin", "-i", str(video_path),
        "-filter_complex", ";".join(filter_parts),
        *maps,
        "-f", "null", "-",
    ]
    proc = hidden_run(cmd, cwd=str(ROOT), timeout=240)
    stderr = proc.stderr or ""
    black_durs = [float(x) for x in _BLACK_DUR_RE.findall(stderr)]
    silence_durs = [float(x) for x in _SILENCE_DUR_RE.findall(stderr)]
    freeze_starts = [float(x) for x in _FREEZE_START_RE.findall(stderr)]
    freeze_durs = [float(x) for x in _FREEZE_DUR_RE.findall(stderr)]
    if len(freeze_starts) > len(freeze_durs) and duration_s > 0.0:
        open_dur = round(max(0.0, duration_s - freeze_starts[-1]), 3)
        if open_dur >= max_static_sec:
            freeze_durs.append(open_dur)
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
        "freeze_crop_region": f"y={FREEZE_CONTENT_TOP_FRAC:.2f}*ih..{FREEZE_CONTENT_TOP_FRAC + FREEZE_CONTENT_HEIGHT_FRAC:.2f}*ih",
        "mean_volume_db": mean_vol,
    }


def _engine_for_timestamp(ms: int, routing_doc: Optional[Mapping[str, Any]]) -> str:
    if not isinstance(routing_doc, Mapping):
        return "unknown"
    rows = [r for r in (routing_doc.get("beats") or routing_doc.get("shots") or []) if isinstance(r, Mapping)]
    for row in rows:
        s = row.get("start_ms")
        e = row.get("end_ms")
        if s is not None and e is not None and int(s) <= ms < int(e):
            return str(row.get("engine_id") or row.get("backend") or "hyperframes")
    for row in rows:
        s = row.get("start_ms")
        e = row.get("end_ms")
        if s is not None and e is not None and int(s) <= ms <= int(e):
            return str(row.get("engine_id") or row.get("backend") or "hyperframes")
    return str(routing_doc.get("default_compositor") or routing_doc.get("primary_engine") or "hyperframes")


def _hex_to_rgb(hex_color: str) -> Optional[Tuple[int, int, int]]:
    clean = str(hex_color or "").strip().lstrip("#")
    if len(clean) == 6 and all(c in "0123456789abcdefABCDEF" for c in clean):
        return int(clean[0:2], 16), int(clean[2:4], 16), int(clean[4:6], 16)
    return None


def _rgb_to_hex(rgb: Tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"


def _rgb_distance(a: Tuple[int, int, int], b: Tuple[int, int, int]) -> float:
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** 0.5


def _expected_bg_rgb(account_slug: Optional[str], *, theme: Optional[str] = None) -> Optional[Tuple[int, int, int]]:
    dt_path = ROOT / "config" / "design_tokens.json"
    if theme and dt_path.is_file():
        try:
            dt = json.loads(dt_path.read_text(encoding="utf-8"))
            t_cfg = (dt.get("themes") or {}).get(str(theme).strip()) or {}
            t_pal = t_cfg.get("palette") or {}
            rgb = _hex_to_rgb(str(t_pal.get("base") or t_pal.get("background") or ""))
            if rgb is not None:
                return rgb
        except (OSError, ValueError):
            pass
    if account_slug:
        dna_path = ROOT / "config" / "accounts" / f"{account_slug}.json"
        if dna_path.is_file():
            try:
                dna = json.loads(dna_path.read_text(encoding="utf-8"))
                base_hex = ((dna.get("brand") or {}).get("palette") or {}).get("base")
                rgb = _hex_to_rgb(str(base_hex or ""))
                if rgb is not None:
                    return rgb
            except (OSError, ValueError):
                pass
    if dt_path.is_file():
        try:
            dt = json.loads(dt_path.read_text(encoding="utf-8"))
            if account_slug:
                ov = (((dt.get("account_overrides") or {}).get(account_slug)) or {}).get("palette") or {}
                rgb = _hex_to_rgb(str(ov.get("background") or ""))
                if rgb is not None:
                    return rgb
            rgb = _hex_to_rgb(str((dt.get("palette") or {}).get("background") or ""))
            if rgb is not None:
                return rgb
        except (OSError, ValueError):
            pass
    return None


def _resolve_clip_path(raw: Any, project: Path) -> Path:
    text = str(raw or "").strip()
    if text.startswith("project://"):
        return (project / text.removeprefix("project://")).resolve()
    p = Path(text)
    return p if p.is_absolute() else (project / p).resolve()


def _probe_clip_stream_and_bg(clip_path: Path, frame_out: Path, *, sample_s_override: Optional[float] = None) -> Dict[str, Any]:
    cmd = [
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate:format=duration",
        "-of", "json", str(clip_path),
    ]
    proc = hidden_run(cmd, cwd=str(ROOT), timeout=60)
    if proc.returncode != 0:
        return {"ok": False, "reason": f"ffprobe failed: {(proc.stderr or '')[:200]}"}
    data = json.loads(proc.stdout or "{}")
    stream0 = (data.get("streams") or [{}])[0]
    w = int(stream0.get("width") or 0)
    h = int(stream0.get("height") or 0)
    rate_raw = str(stream0.get("r_frame_rate") or "30/1")
    fps = 30.0
    if "/" in rate_raw:
        num, den = rate_raw.split("/", 1)
        if float(den or 1) > 0:
            fps = float(num or 30) / float(den or 1)
    elif rate_raw:
        fps = float(rate_raw)
    dur_s = float((data.get("format") or {}).get("duration") or 0.0)

    sample_s = sample_s_override if sample_s_override is not None else max(0.05, dur_s * 0.50)
    sample_s = max(0.05, min(max(0.05, dur_s - 0.05), sample_s))
    frame_out.parent.mkdir(parents=True, exist_ok=True)
    ext_proc = hidden_run(
        ["ffmpeg", "-y", "-hide_banner", "-nostdin", "-ss", f"{sample_s:.3f}",
         "-i", str(clip_path), "-frames:v", "1", str(frame_out)],
        cwd=str(ROOT), timeout=60,
    )
    bg_rgb: Optional[Tuple[int, int, int]] = None
    if ext_proc.returncode == 0 and frame_out.is_file():
        with Image.open(frame_out) as im:
            rgb_im = im.convert("RGB")
            iw, ih = rgb_im.size
            # Sample outer left/right margin strips away from center cards, header, and bottom captions
            samples: List[Tuple[int, int, int]] = []
            x_coords = [max(4, min(iw - 5, x)) for x in (14, 24, 36, iw - 36, iw - 24, iw - 14)]
            y_coords = [max(4, min(ih - 5, int(ih * frac))) for frac in (0.18, 0.28, 0.38, 0.48, 0.58, 0.68)]
            px = rgb_im.load()
            for x in x_coords:
                for y in y_coords:
                    samples.append(px[x, y][:3])
            if samples:
                rs = sorted(c[0] for c in samples)
                gs = sorted(c[1] for c in samples)
                bs = sorted(c[2] for c in samples)
                mid = len(samples) // 2
                bg_rgb = (rs[mid], gs[mid], bs[mid])
    return {
        "ok": True,
        "width": w,
        "height": h,
        "fps": round(fps, 3),
        "duration_s": round(dur_s, 3),
        "bg_rgb": bg_rgb,
        "bg_hex": _rgb_to_hex(bg_rgb) if bg_rgb else None,
    }


def _check_multi_engine_consistency(
    *,
    project: Path,
    routing_doc: Optional[Mapping[str, Any]],
    streams: Mapping[str, Any],
    work_dir: Path,
) -> Dict[str, Any]:
    """Verify resolution, FPS, and dominant background color across routed/adjacent clips."""
    if not isinstance(routing_doc, Mapping) or not (routing_doc.get("beats") or []):
        return {
            "pass": True,
            "checked_clips": 0,
            "note": "no engine_routing beats present; final stream geometry verified",
        }
    beats = [b for b in (routing_doc.get("beats") or []) if isinstance(b, Mapping)]
    clip_beats = [b for b in beats if b.get("clip_path") and _resolve_clip_path(b["clip_path"], project).is_file()]
    if not clip_beats:
        return {
            "pass": True,
            "checked_clips": 0,
            "note": "routed beats carry no clip_path files on disk; final stream geometry verified",
        }

    expected_w = int(streams.get("width") or 1080)
    expected_h = int(streams.get("height") or 1920)
    theme_name = str(routing_doc.get("theme") or "").strip() or None
    expected_bg = _expected_bg_rgb(
        str(routing_doc.get("account_slug") or "").strip() or None,
        theme=theme_name,
    )
    # Atmospheric multi-theme canvases (dark-studio / clean-product / chalkboard-lab)
    # apply subtle radial edge spotlight glows; allow <= 24 RGB delta from flat base while keeping strict inter-beat continuity.
    token_bg_ceiling = 24.0 if theme_name else MAX_BG_RGB_DISTANCE

    clip_reports: List[Dict[str, Any]] = []
    issues: List[str] = []
    warnings: List[str] = []
    is_shared_master = len({_resolve_clip_path(b["clip_path"], project) for b in clip_beats}) == 1 and len(clip_beats) > 1
    for idx, beat in enumerate(clip_beats):
        bid = str(beat.get("beat_id") or f"b{idx + 1}")
        eng = str(beat.get("engine_id") or "unknown")
        cpath = _resolve_clip_path(beat["clip_path"], project)
        sample_override = None
        if is_shared_master and beat.get("start_ms") is not None and beat.get("end_ms") is not None:
            sample_override = (float(beat["start_ms"]) + float(beat["end_ms"])) / 2000.0
        info = _probe_clip_stream_and_bg(cpath, work_dir / f"seg-{idx:02d}-{bid}-{eng}.png", sample_s_override=sample_override)
        if not info.get("ok"):
            issues.append(f"{bid}({eng}): {info.get('reason')}")
            continue
        if info["width"] != expected_w or info["height"] != expected_h:
            issues.append(f"{bid}({eng}) resolution {info['width']}x{info['height']} != {expected_w}x{expected_h}")
        if abs(float(info["fps"]) - 30.0) > MAX_FPS_DRIFT:
            issues.append(f"{bid}({eng}) fps {info['fps']} != 30")
        token_dist = None
        if expected_bg is not None and info.get("bg_rgb") is not None:
            token_dist = round(_rgb_distance(info["bg_rgb"], expected_bg), 2)
            if token_dist > token_bg_ceiling:
                issues.append(
                    f"{bid}({eng}) background {info['bg_hex']} drifts {token_dist} from token "
                    f"{_rgb_to_hex(expected_bg)} (> {token_bg_ceiling}; check bt709/tv lock or canvas overlays)"
                )
            elif token_dist > WARN_BG_RGB_DISTANCE and not theme_name:
                warnings.append(
                    f"{bid}({eng}) background {info['bg_hex']} drifts {token_dist} from token "
                    f"{_rgb_to_hex(expected_bg)} (target <= {WARN_BG_RGB_DISTANCE})"
                )
        clip_reports.append({
            "beat_id": bid,
            "engine_id": eng,
            "width": info["width"],
            "height": info["height"],
            "fps": info["fps"],
            "bg_hex": info.get("bg_hex"),
            "bg_rgb": list(info["bg_rgb"]) if info.get("bg_rgb") else None,
            "token_bg_distance": token_dist,
        })

    adjacent_transitions: List[Dict[str, Any]] = []
    for left, right in zip(clip_reports, clip_reports[1:]):
        if left["engine_id"] == right["engine_id"]:
            continue
        delta = None
        if left.get("bg_rgb") and right.get("bg_rgb"):
            delta = round(_rgb_distance(tuple(left["bg_rgb"]), tuple(right["bg_rgb"])), 2)
            if delta > MAX_BG_RGB_DISTANCE:
                issues.append(
                    f"adjacent transition {left['beat_id']}({left['engine_id']} {left['bg_hex']}) -> "
                    f"{right['beat_id']}({right['engine_id']} {right['bg_hex']}) RGB delta {delta} > {MAX_BG_RGB_DISTANCE} "
                    f"(check bt709/tv colorspace lock or HyperFrames vignette/orb overlays)"
                )
            elif delta > WARN_BG_RGB_DISTANCE:
                warnings.append(
                    f"adjacent transition {left['beat_id']}({left['engine_id']}) -> "
                    f"{right['beat_id']}({right['engine_id']}) RGB delta {delta} > {WARN_BG_RGB_DISTANCE} target"
                )
        adjacent_transitions.append({
            "from": f"{left['beat_id']}:{left['engine_id']}",
            "to": f"{right['beat_id']}:{right['engine_id']}",
            "same_resolution": (left["width"], left["height"]) == (right["width"], right["height"]),
            "fps_delta": round(abs(left["fps"] - right["fps"]), 3),
            "bg_rgb_delta": delta,
        })

    return {
        "pass": not issues,
        "checked_clips": len(clip_reports),
        "expected_resolution": f"{expected_w}x{expected_h}",
        "expected_bg_hex": _rgb_to_hex(expected_bg) if expected_bg else None,
        "warn_bg_rgb_distance": WARN_BG_RGB_DISTANCE,
        "max_bg_rgb_distance": MAX_BG_RGB_DISTANCE,
        "clips": clip_reports,
        "adjacent_transitions": adjacent_transitions,
        "warnings": warnings,
        "issues": issues,
    }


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
    av_stats = _check_black_freeze_and_audio(
        video_path,
        max_static_sec=max_static_sec,
        has_audio=bool(streams.get("has_audio")),
        duration_s=float(streams.get("format_duration_ms") or 0) / 1000.0,
    )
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
    consistency_check = _check_multi_engine_consistency(
        project=project,
        routing_doc=routing_doc,
        streams=streams,
        work_dir=project / "work" / "qc-segments",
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
            "crop_region": av_stats.get("freeze_crop_region"),
        },
        "multi_engine_consistency": consistency_check,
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
