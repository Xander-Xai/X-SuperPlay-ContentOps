"""Self-written delivery and visual-rhythm QC for the v2 master chain.

Implements algorithm ideas absorbed during the 2027-01-01 off-chain engine
research (ADR-026 D3, ADR-029) with original Python code only — no upstream
source or runtime is copied or invoked:

- FFmpeg two-pass ``loudnorm`` argument builder and JSON measurement parser
  (target ``I=-14``, ``TP=-1.5``, ``LRA=11`` from the pinned profile), plus
  ``yuv420p`` / BT.709 / ``+faststart`` delivery flags;
- pure-Python ISO BMFF top-level box offset reader to verify ``moov < mdat``
  (``+faststart``) instead of trusting encoder flags blindly;
- pure-Python frame-series rhythm metrics inspired by Huashu Art Motion's
  anti-slideshow gates, Huashu Motion's ``om qa`` pop/static/curve checks and
  Easel's layout/dup/transition thresholds: active ratio, longest static span,
  isolated single-frame pops, hard cuts, blue-purple background share and a
  per-second motion curve.

Visual rhythm thresholds come from ``profile["visual_qc"]`` and carry
``source: "suggested"``; while ``hard_gate`` is false they produce
``ADVISORY_FAIL`` (never silently upgraded to PASS, never blocking on an
unratified threshold).
"""

from __future__ import annotations

import json
import math
import re
import shutil
from pathlib import Path
from typing import Any

MASTER_QC_SCHEMA = "contentops.master-chain-qc/v1"

__all__ = [
    "MASTER_QC_SCHEMA",
    "MasterChainQcError",
    "parse_loudnorm_measurements",
    "loudnorm_first_pass_args",
    "loudnorm_delivery_args",
    "mp4_atom_offsets",
    "check_delivery_facts",
    "evaluate_loudness",
    "analyze_frame_series",
]

_JSON_BLOCK_RE = re.compile(r"\{[^{}]*\"input_i\"[^{}]*\}", re.DOTALL)
_MEASURE_KEYS = ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")


class MasterChainQcError(RuntimeError):
    """A delivery QC measurement or verification failed closed."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"[{code}] {detail}")
        self.code = code
        self.detail = detail


def _fmt(value: Any) -> str:
    f = float(value)
    s = f"{f:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def parse_loudnorm_measurements(text: str) -> dict[str, float]:
    """Extract the last ``loudnorm`` ``print_format=json`` object from ffmpeg output."""
    matches = _JSON_BLOCK_RE.findall(str(text or ""))
    if not matches:
        raise MasterChainQcError(
            "V2_LOUDNESS_MEASURE_FAILED", "no loudnorm JSON block found in ffmpeg output")
    try:
        obj = json.loads(matches[-1])
        out = {k: float(obj[k]) for k in _MEASURE_KEYS}
    except (KeyError, TypeError, ValueError) as exc:
        raise MasterChainQcError(
            "V2_LOUDNESS_MEASURE_FAILED", f"malformed loudnorm JSON: {exc}") from exc
    if not all(math.isfinite(v) for v in out.values()):
        raise MasterChainQcError(
            "V2_LOUDNESS_MEASURE_FAILED",
            f"non-finite loudnorm measurements (silence/invalid audio?): {out}")
    return out


def loudnorm_first_pass_args(src: Path | str, profile: dict) -> list[str]:
    """Measurement-only pass 1 argv (``-f null -``), parse stderr for JSON."""
    a = profile["audio"]
    af = (
        f"loudnorm=I={_fmt(a['integrated_lufs'])}:TP={_fmt(a['true_peak_dbtp'])}"
        f":LRA={_fmt(a['lra'])}:print_format=json"
    )
    return [
        shutil.which("ffmpeg") or "ffmpeg",
        "-hide_banner", "-nostats", "-nostdin",
        "-i", str(src), "-vn", "-af", af, "-f", "null", "-",
    ]


def loudnorm_delivery_args(src: Path | str, dst: Path | str,
                           measurements: dict, profile: dict) -> list[str]:
    """Pass 2 ``linear=true`` loudnorm + pinned delivery video/container flags."""
    a = profile["audio"]
    d = profile["delivery"]
    sr = int(d.get("audio_sample_rate") or 48000)
    filter_tp = a.get("loudnorm_filter_tp_dbtp", a["true_peak_dbtp"])
    af = (
        f"loudnorm=I={_fmt(a['integrated_lufs'])}:TP={_fmt(filter_tp)}"
        f":LRA={_fmt(a['lra'])}"
        f":measured_I={_fmt(measurements['input_i'])}"
        f":measured_TP={_fmt(measurements['input_tp'])}"
        f":measured_LRA={_fmt(measurements['input_lra'])}"
        f":measured_thresh={_fmt(measurements['input_thresh'])}"
        f":offset={_fmt(measurements['target_offset'])}"
        f":linear=true:print_format=summary,aresample={sr}"
    )
    vf = (
        f"setparams=color_primaries={d['color_primaries']}"
        f":color_trc={d['color_transfer']}:colorspace={d['color_space']}:range=tv"
    )
    argv = [
        shutil.which("ffmpeg") or "ffmpeg",
        "-y", "-hide_banner", "-nostdin",
        "-i", str(src),
        "-af", af,
        "-vf", vf,
        "-c:v", str(d.get("video_encoder") or "libx264"), "-preset", "medium", "-crf", "19",
        "-pix_fmt", str(d["pix_fmt"]),
        "-color_primaries", str(d["color_primaries"]),
        "-color_trc", str(d["color_transfer"]),
        "-colorspace", str(d["color_space"]),
        "-c:a", str(d.get("audio_encoder") or "aac"), "-b:a", "192k", "-ar", str(sr),
    ]
    if d.get("faststart", True):
        argv += ["-movflags", "+faststart"]
    argv.append(str(dst))
    return argv


def mp4_atom_offsets(path: Path | str) -> dict[str, Any]:
    """Return top-level ``moov`` / ``mdat`` byte offsets and ``faststart`` bool.

    Reads ISO BMFF 32-bit and 64-bit box sizes; stops safely on a malformed box.
    ``faststart`` is true only when both atoms are present and ``moov < mdat``.
    """
    p = Path(path)
    moov: int | None = None
    mdat: int | None = None
    off = 0
    try:
        with open(p, "rb") as fh:
            fh.seek(0, 2)
            total = fh.tell()
            fh.seek(0)
            while off + 8 <= total:
                hdr = fh.read(8)
                if len(hdr) < 8:
                    break
                size32 = int.from_bytes(hdr[:4], "big")
                box_type = hdr[4:8]
                header = 8
                size = size32
                if size32 == 1:
                    if off + 16 > total:
                        break
                    ext = fh.read(8)
                    if len(ext) < 8:
                        break
                    size = int.from_bytes(ext, "big")
                    header = 16
                elif size32 == 0:
                    size = total - off
                if size < header:
                    break
                if box_type == b"moov" and moov is None:
                    moov = off
                elif box_type == b"mdat" and mdat is None:
                    mdat = off
                off += size
                fh.seek(off)
    except OSError as exc:
        raise MasterChainQcError("V2_MP4_LAYOUT_INVALID", f"cannot read {p.name}: {exc}") from exc
    return {
        "moov": moov,
        "mdat": mdat,
        "faststart": bool(moov is not None and mdat is not None and moov < mdat),
    }


def evaluate_loudness(measurements: dict, profile: dict) -> dict:
    """Evaluate canonical ebur128 measurements against the pinned audio target.

    ``measurements`` uses keys ``integrated_lufs`` and ``true_peak_db`` (from
    ``contentops.media.audio.measure_audio``). True-peak ceiling is exact
    ``true_peak_dbtp`` with no silent margin widening.
    """
    a = profile["audio"]
    target_i = float(a["integrated_lufs"])
    tol = float(a["tolerance_lu"])
    tp_max = float(a["true_peak_dbtp"])
    raw_i = measurements.get("integrated_lufs")
    raw_tp = measurements.get("true_peak_db")

    def _valid_num(v: Any) -> bool:
        return (v is not None and not isinstance(v, bool)
                and isinstance(v, (int, float)) and math.isfinite(float(v)))

    i_ok = _valid_num(raw_i) and abs(float(raw_i) - target_i) <= tol + 1e-9
    tp_ok = _valid_num(raw_tp) and -70.0 < float(raw_tp) <= tp_max
    checks = [
        {"name": "integrated_lufs_within_tolerance",
         "expected": f"{_fmt(target_i)}±{_fmt(tol)}",
         "actual": raw_i, "ok": bool(i_ok)},
        {"name": "true_peak_db_below_limit",
         "expected": f"<={_fmt(tp_max)}",
         "actual": raw_tp, "ok": bool(tp_ok)},
    ]
    return {
        "state": "PASS" if (i_ok and tp_ok) else "FAIL",
        "integrated_lufs": raw_i,
        "true_peak_db": raw_tp,
        "target_i_lufs": target_i,
        "tolerance_lu": tol,
        "tp_max_dbtp": tp_max,
        "checks": checks,
    }


def check_delivery_facts(facts: dict, after_measurements: dict,
                         atom_offsets: dict, profile: dict) -> dict:
    """Hard delivery gate on measured container/stream facts and post-norm loudness."""
    d = profile["delivery"]
    ev = evaluate_loudness(after_measurements, profile)
    moov = atom_offsets.get("moov")
    mdat = atom_offsets.get("mdat")
    moov_before_mdat = (moov is not None and mdat is not None and moov < mdat)

    checks = [
        {"name": "codec", "expected": d["video_codec"],
         "actual": facts.get("codec"), "ok": facts.get("codec") == d["video_codec"]},
        {"name": "pix_fmt", "expected": d["pix_fmt"],
         "actual": facts.get("pix_fmt"), "ok": facts.get("pix_fmt") == d["pix_fmt"]},
        {"name": "color_space", "expected": d["color_space"],
         "actual": facts.get("color_space"),
         "ok": facts.get("color_space") == d["color_space"]},
        {"name": "color_primaries", "expected": d["color_primaries"],
         "actual": facts.get("color_primaries"),
         "ok": facts.get("color_primaries") == d["color_primaries"]},
        {"name": "color_transfer", "expected": d["color_transfer"],
         "actual": facts.get("color_transfer"),
         "ok": facts.get("color_transfer") == d["color_transfer"]},
        {"name": "has_audio", "expected": True,
         "actual": bool(facts.get("has_audio")), "ok": bool(facts.get("has_audio"))},
        {"name": "faststart_moov_before_mdat", "expected": True,
         "actual": moov_before_mdat,
         "ok": bool(atom_offsets.get("faststart")) and moov_before_mdat},
    ]
    if facts.get("audio_codec"):
        checks.append({"name": "audio_codec", "expected": d["audio_codec"],
                       "actual": facts.get("audio_codec"),
                       "ok": facts.get("audio_codec") == d["audio_codec"]})
    if facts.get("audio_sample_rate"):
        checks.append({"name": "audio_sample_rate", "expected": d["audio_sample_rate"],
                       "actual": facts.get("audio_sample_rate"),
                       "ok": int(facts.get("audio_sample_rate")) == int(d["audio_sample_rate"])})
    checks.extend(ev["checks"])
    ok = ev["state"] == "PASS" and all(c["ok"] for c in checks if "ok" in c)
    return {
        "schema": MASTER_QC_SCHEMA,
        "state": "PASS" if ok else "FAIL",
        "checks": checks,
    }


def analyze_frame_series(frames: list[bytes], width: int, height: int,
                         times: list[float], profile: dict,
                         channels: int | None = None) -> dict[str, Any]:
    """Compute anti-slideshow rhythm metrics over packed pixel frames.

    ``frames[k]`` holds ``width * height * channels`` bytes (RGB when
    ``channels=3``, grayscale when ``channels=1``); ``times[k]`` is its second
    offset. Metrics are computed on a deterministic pixel sample stride.
    """
    vq = profile["visual_qc"]
    hard_gate = bool(vq.get("hard_gate"))
    bad_label = "FAIL" if hard_gate else "ADVISORY_FAIL"
    n_frames = len(frames)
    if n_frames != len(times):
        raise ValueError("frames and times length mismatch")
    if n_frames < 2:
        return {
            "schema": MASTER_QC_SCHEMA,
            "state": "NOT_RUN",
            "hard_gate": hard_gate,
            "reason": "fewer than 2 sampled frames",
            "frame_count": n_frames,
        }

    if channels is None:
        ch = 1 if len(frames[0]) == width * height else 3
    else:
        ch = max(1, int(channels))
    expected_bytes = width * height * ch
    if any(len(f) < expected_bytes for f in frames):
        raise ValueError(
            f"frame buffer shorter than {expected_bytes} bytes for width={width} height={height} ch={ch}")

    stride = max(1, (width * height) // 6000)
    offsets = [p * ch for p in range(0, width * height, stride)]
    lums: list[list[float]] = []
    bp_hits = 0
    bp_total = 0
    for f in frames:
        row: list[float] = []
        for o in offsets:
            r = f[o]
            if ch >= 3:
                g, b = f[o + 1], f[o + 2]
            else:
                g = b = r
            row.append((r + g + b) / 3.0)
            if ch >= 3:
                bp_total += 1
                if b > 60 and (b - r) > 30 and (b - g) > 25:
                    bp_hits += 1
        lums.append(row)

    n_samples = max(1, len(lums[0]))
    mads: list[float] = []
    for k in range(n_frames - 1):
        a, b = lums[k], lums[k + 1]
        mads.append(sum(abs(x - y) for x, y in zip(a, b)) / n_samples)

    static_thr = float(vq.get("static_mad_threshold", 2.0))
    pop_thr = float(vq.get("pop_mad_threshold", 30.0))
    cut_thr = float(vq.get("hard_cut_mad_threshold", 35.0))
    is_static = [m <= static_thr for m in mads]

    max_span = 0.0
    i = 0
    n_int = len(mads)
    while i < n_int:
        if is_static[i]:
            j = i
            while j < n_int and is_static[j]:
                j += 1
            span = float(times[j]) - float(times[i])
            max_span = max(max_span, span)
            i = j
        else:
            i += 1

    pops = 0
    pop_transitions: set[int] = set()
    for idx in range(1, n_frames - 1):
        if mads[idx - 1] > pop_thr and mads[idx] > pop_thr:
            prev_next = sum(abs(x - y) for x, y in zip(lums[idx - 1], lums[idx + 1])) / n_samples
            if prev_next <= max(static_thr * 3.0, pop_thr * 0.25):
                pops += 1
                pop_transitions.add(idx - 1)
                pop_transitions.add(idx)

    hard_cuts = sum(
        1 for k, m in enumerate(mads) if m >= cut_thr and k not in pop_transitions
    )
    active_ratio = sum(1 for m in mads if m > static_thr) / max(1, n_int)
    bp_ratio = (bp_hits / bp_total) if bp_total else 0.0

    by_second: dict[int, list[float]] = {}
    for k, m in enumerate(mads):
        sec = int(float(times[k]))
        by_second.setdefault(sec, []).append(m)
    motion_curve = [
        {"second": s, "mean_mad": round(sum(vals) / len(vals), 3)}
        for s, vals in sorted(by_second.items())
    ]

    min_active = float(vq.get("min_active_ratio", 0.25))
    max_static = float(vq.get("max_static_span_s", 2.5))
    max_pops = int(vq.get("max_single_frame_pops", 2))
    max_bp = float(vq.get("max_blue_purple_ratio", 0.3))

    span_s = max(0.1, float(times[-1]) - float(times[0]))
    cut_rate_per_min = hard_cuts / (span_s / 60.0)
    max_cut_rate = float(vq.get("max_hard_cut_rate_per_min", 24))

    checks = [
        {"name": "active_ratio", "value": round(active_ratio, 4),
         "threshold": min_active, "rule": ">=",
         "state": "PASS" if active_ratio >= min_active else bad_label},
        {"name": "max_static_span_s", "value": round(max_span, 3),
         "threshold": max_static, "rule": "<=",
         "state": "PASS" if max_span <= max_static + 1e-6 else bad_label},
        {"name": "single_frame_pops", "value": pops,
         "threshold": max_pops, "rule": "<=",
         "state": "PASS" if pops <= max_pops else bad_label},
        {"name": "blue_purple_ratio", "value": round(bp_ratio, 4),
         "threshold": max_bp, "rule": "<=",
         "state": "PASS" if bp_ratio <= max_bp else bad_label},
        {"name": "hard_cut_rate_per_min", "value": round(cut_rate_per_min, 3),
         "threshold": max_cut_rate, "rule": "<=",
         "state": "PASS" if cut_rate_per_min <= max_cut_rate + 1e-6 else bad_label},
    ]
    state = "PASS" if all(c["state"] == "PASS" for c in checks) else bad_label
    return {
        "schema": MASTER_QC_SCHEMA,
        "state": state,
        "hard_gate": hard_gate,
        "source": vq.get("source", "suggested"),
        "advisory_only": not hard_gate,
        "frame_count": n_frames,
        "metrics": {
            "active_ratio": round(active_ratio, 4),
            "max_static_span_s": round(max_span, 3),
            "single_frame_pops": pops,
            "hard_cuts": hard_cuts,
            "hard_cut_rate_per_min": round(cut_rate_per_min, 3),
            "blue_purple_ratio": round(bp_ratio, 4),
            "mean_mad": round(sum(mads) / max(1, len(mads)), 3),
        },
        "motion_curve": motion_curve,
        "checks": checks,
    }
