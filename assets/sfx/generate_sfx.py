#!/usr/bin/env python3
"""Procedural SFX synthesizer for ContentOps / HyperFrames motion cues.

Generates crisp, royalty-free, zero-network mono 48kHz PCM WAV files (75-210ms):
  Legacy 4 cues (kept for backward compatibility):
    - whoosh_soft.wav   : swept low-pass filtered noise for beat transitions
    - pop_crisp.wav     : damped wood/bubble pitch-glide pop for PiP / evidence focus
    - tick_mech.wav     : crisp tactile shutter/key tick for counters & keyword highlights
    - thud_low.wav      : controlled low-frequency thud for problem/warning cards

  V3-A 6 semantic cues:
    - camera_whoosh.wav : airy wide-band camera sweep (180ms)
    - card_pop.wav      : bright crisp UI card pop (90ms)
    - node_tick.wav     : precision mechanical node tick (75ms)
    - alert_buzz.wav    : controlled dual-pulse warning alert (190ms)
    - insight_chime.wav : warm harmonic insight chime for conclusions (210ms)
    - counter_rise.wav  : ascending clean tonal rise for hero metrics (200ms)
"""

from __future__ import annotations

import math
import random
import shutil
import struct
import wave
from pathlib import Path
from typing import Callable, List

SAMPLE_RATE = 48000
TARGET_PEAK = 0.708  # -3.0 dBFS


def _normalize_and_edge_fade(
    samples: List[float],
    *,
    fade_in_ms: float = 3.0,
    fade_out_ms: float = 12.0,
    peak: float = TARGET_PEAK,
) -> List[float]:
    if not samples:
        return samples
    mean = sum(samples) / len(samples)
    centered = [s - mean for s in samples]

    fade_in_n = max(1, int(SAMPLE_RATE * fade_in_ms / 1000.0))
    fade_out_n = max(1, int(SAMPLE_RATE * fade_out_ms / 1000.0))
    n = len(centered)
    for i in range(min(fade_in_n, n)):
        w = 0.5 * (1.0 - math.cos(math.pi * i / fade_in_n))
        centered[i] *= w
    for i in range(min(fade_out_n, n)):
        w = 0.5 * (1.0 - math.cos(math.pi * i / fade_out_n))
        centered[n - 1 - i] *= w

    max_abs = max((abs(s) for s in centered), default=0.0)
    if max_abs > 1e-9:
        scale = peak / max_abs
        centered = [s * scale for s in centered]
    return centered


def _biquad_step(
    samples: List[float],
    cutoff_fn: Callable[[int, int], float],
    *,
    mode: str = "lowpass",
    q: float = 0.85,
) -> List[float]:
    out: List[float] = []
    x1 = x2 = y1 = y2 = 0.0
    n = len(samples)
    for idx, x0 in enumerate(samples):
        fc = max(40.0, min(SAMPLE_RATE * 0.42, cutoff_fn(idx, n)))
        w0 = 2.0 * math.pi * fc / SAMPLE_RATE
        cos_w0 = math.cos(w0)
        alpha = math.sin(w0) / (2.0 * max(0.2, q))
        if mode == "bandpass":
            b0 = alpha
            b1 = 0.0
            b2 = -alpha
        else:
            b0 = (1.0 - cos_w0) * 0.5
            b1 = 1.0 - cos_w0
            b2 = (1.0 - cos_w0) * 0.5
        a0 = 1.0 + alpha
        a1 = -2.0 * cos_w0
        a2 = 1.0 - alpha

        y0 = (b0 * x0 + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2) / a0
        x2, x1 = x1, x0
        y2, y1 = y1, y0
        out.append(y0)
    return out


def synth_whoosh_soft(duration_ms: int = 190) -> List[float]:
    """Airy low-pass swept white noise for scene beat transitions."""
    rng = random.Random(102401)
    n = int(SAMPLE_RATE * duration_ms / 1000.0)
    raw = [rng.uniform(-1.0, 1.0) for _ in range(n)]

    def cutoff(i: int, total: int) -> float:
        p = i / max(1, total - 1)
        bell = math.sin(math.pi * p) ** 1.35
        return 180.0 + 1180.0 * bell

    filtered = _biquad_step(raw, cutoff, mode="lowpass", q=0.9)
    smoothed = _biquad_step(filtered, lambda i, total: 1650.0, mode="lowpass", q=0.707)
    env = [
        smoothed[i] * (math.sin(math.pi * (i / max(1, n - 1))) ** 1.2)
        for i in range(n)
    ]
    return _normalize_and_edge_fade(env, fade_in_ms=6.0, fade_out_ms=22.0)


def synth_camera_whoosh(duration_ms: int = 180) -> List[float]:
    """Crisp editorial camera pan/zoom whoosh (bandpass + sub body)."""
    rng = random.Random(102411)
    n = int(SAMPLE_RATE * duration_ms / 1000.0)
    raw = [rng.uniform(-1.0, 1.0) for _ in range(n)]

    def cutoff(i: int, total: int) -> float:
        p = i / max(1, total - 1)
        return 260.0 + 1850.0 * (math.sin(math.pi * p) ** 1.15)

    swept = _biquad_step(raw, cutoff, mode="bandpass", q=1.15)
    cleaned = _biquad_step(swept, lambda i, total: 2400.0, mode="lowpass", q=0.707)
    out = []
    for i in range(n):
        t = i / SAMPLE_RATE
        p = i / max(1, n - 1)
        sub = 0.22 * math.sin(2.0 * math.pi * (110.0 - 45.0 * p) * t) * math.sin(math.pi * p)
        out.append(cleaned[i] * (math.sin(math.pi * p) ** 1.1) + sub)
    return _normalize_and_edge_fade(out, fade_in_ms=5.0, fade_out_ms=20.0)


def synth_pop_crisp(duration_ms: int = 95) -> List[float]:
    """Crisp woody/bubble upward-settled pop for PiP & evidence spotlights."""
    rng = random.Random(102402)
    n = int(SAMPLE_RATE * duration_ms / 1000.0)
    samples: List[float] = []
    phase1 = 0.0
    phase2 = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        freq = 290.0 + 350.0 * math.exp(-t / 0.011)
        phase1 += 2.0 * math.pi * freq / SAMPLE_RATE
        phase2 += 2.0 * math.pi * (freq * 1.92) / SAMPLE_RATE
        body = math.sin(phase1) * math.exp(-t / 0.019)
        overtone = 0.24 * math.sin(phase2) * math.exp(-t / 0.008)
        knock = 0.12 * rng.uniform(-1.0, 1.0) * math.exp(-t / 0.0022)
        samples.append(body + overtone + knock)
    cleaned = _biquad_step(samples, lambda i, total: 2400.0, mode="lowpass", q=0.707)
    return _normalize_and_edge_fade(cleaned, fade_in_ms=1.5, fade_out_ms=14.0)


def synth_card_pop(duration_ms: int = 90) -> List[float]:
    """Bright UI card pop with crisp upward pitch settle."""
    rng = random.Random(102412)
    n = int(SAMPLE_RATE * duration_ms / 1000.0)
    samples: List[float] = []
    phase1 = 0.0
    phase2 = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        freq = 360.0 + 460.0 * math.exp(-t / 0.009)
        phase1 += 2.0 * math.pi * freq / SAMPLE_RATE
        phase2 += 2.0 * math.pi * (freq * 1.5) / SAMPLE_RATE
        body = math.sin(phase1) * math.exp(-t / 0.017)
        sparkle = 0.30 * math.sin(phase2) * math.exp(-t / 0.009)
        snap = 0.10 * rng.uniform(-1.0, 1.0) * math.exp(-t / 0.0018)
        samples.append(body + sparkle + snap)
    cleaned = _biquad_step(samples, lambda i, total: 2800.0, mode="lowpass", q=0.707)
    return _normalize_and_edge_fade(cleaned, fade_in_ms=1.2, fade_out_ms=12.0)


def synth_tick_mech(duration_ms: int = 85) -> List[float]:
    """Light mechanical shutter / tactile switch tick for numbers & highlights."""
    rng = random.Random(102403)
    n = int(SAMPLE_RATE * duration_ms / 1000.0)
    noise = [rng.uniform(-1.0, 1.0) * math.exp(-(i / SAMPLE_RATE) / 0.0025) for i in range(n)]
    click_band = _biquad_step(noise, lambda i, total: 1750.0, mode="bandpass", q=2.2)

    out: List[float] = []
    for i in range(n):
        t = i / SAMPLE_RATE
        body = 0.65 * math.sin(2.0 * math.pi * 540.0 * t) * math.exp(-t / 0.009)
        snap = 0.35 * math.sin(2.0 * math.pi * 1120.0 * t) * math.exp(-t / 0.0045)
        out.append(click_band[i] * 0.9 + body + snap)
    cleaned = _biquad_step(out, lambda i, total: 2900.0, mode="lowpass", q=0.707)
    return _normalize_and_edge_fade(cleaned, fade_in_ms=1.0, fade_out_ms=12.0)


def synth_node_tick(duration_ms: int = 75) -> List[float]:
    """Crisp graph-node / step activation tick."""
    rng = random.Random(102413)
    n = int(SAMPLE_RATE * duration_ms / 1000.0)
    noise = [rng.uniform(-1.0, 1.0) * math.exp(-(i / SAMPLE_RATE) / 0.0020) for i in range(n)]
    click = _biquad_step(noise, lambda i, total: 2100.0, mode="bandpass", q=2.5)
    out = []
    for i in range(n):
        t = i / SAMPLE_RATE
        ping = 0.72 * math.sin(2.0 * math.pi * 680.0 * t) * math.exp(-t / 0.008)
        over = 0.30 * math.sin(2.0 * math.pi * 1360.0 * t) * math.exp(-t / 0.004)
        out.append(click[i] * 0.8 + ping + over)
    cleaned = _biquad_step(out, lambda i, total: 3200.0, mode="lowpass", q=0.707)
    return _normalize_and_edge_fade(cleaned, fade_in_ms=1.0, fade_out_ms=10.0)


def synth_thud_low(duration_ms: int = 180) -> List[float]:
    """Controlled low-frequency thud for problem / warning beats."""
    n = int(SAMPLE_RATE * duration_ms / 1000.0)
    samples: List[float] = []
    phase = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        freq = 48.0 + 92.0 * math.exp(-t / 0.022)
        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        sub = math.sin(phase) * math.exp(-t / 0.048)
        punch = 0.32 * math.sin(2.0 * math.pi * 185.0 * t) * math.exp(-t / 0.011)
        samples.append(math.tanh((sub + punch) * 1.15))
    cleaned = _biquad_step(samples, lambda i, total: 680.0, mode="lowpass", q=0.707)
    return _normalize_and_edge_fade(cleaned, fade_in_ms=3.5, fade_out_ms=26.0)


def synth_alert_buzz(duration_ms: int = 190) -> List[float]:
    """Controlled double-pulse low warning alert (never harsh buzzer)."""
    n = int(SAMPLE_RATE * duration_ms / 1000.0)
    samples: List[float] = []
    for i in range(n):
        t = i / SAMPLE_RATE
        p1 = math.exp(-((t - 0.018) ** 2) / (2 * 0.016 ** 2))
        p2 = 0.85 * math.exp(-((t - 0.095) ** 2) / (2 * 0.022 ** 2))
        env = p1 + p2
        tone = (
            0.70 * math.sin(2.0 * math.pi * 150.0 * t)
            + 0.35 * math.sin(2.0 * math.pi * 225.0 * t)
            + 0.16 * math.sin(2.0 * math.pi * 300.0 * t)
        )
        samples.append(math.tanh(tone * env * 1.25))
    cleaned = _biquad_step(samples, lambda i, total: 980.0, mode="lowpass", q=0.707)
    return _normalize_and_edge_fade(cleaned, fade_in_ms=3.0, fade_out_ms=22.0)


def synth_insight_chime(duration_ms: int = 210) -> List[float]:
    """Warm harmonic chime for conclusions & aha insights."""
    n = int(SAMPLE_RATE * duration_ms / 1000.0)
    samples: List[float] = []
    for i in range(n):
        t = i / SAMPLE_RATE
        # Perfect fifth harmonic interval (587.33 Hz D5 + 880 Hz A5)
        f1 = 587.33
        f2 = 880.00
        env1 = math.exp(-t / 0.055)
        env2 = math.exp(-max(0.0, t - 0.025) / 0.058) if t >= 0.025 else 0.0
        s1 = 0.65 * math.sin(2.0 * math.pi * f1 * t) * env1
        s2 = 0.55 * math.sin(2.0 * math.pi * f2 * max(0.0, t - 0.025)) * env2
        shimmer = 0.16 * math.sin(2.0 * math.pi * (f2 * 2.0) * max(0.0, t - 0.025)) * math.exp(-max(0.0, t - 0.025) / 0.025)
        samples.append(s1 + s2 + shimmer)
    cleaned = _biquad_step(samples, lambda i, total: 3600.0, mode="lowpass", q=0.707)
    return _normalize_and_edge_fade(cleaned, fade_in_ms=2.5, fade_out_ms=28.0)


def synth_counter_rise(duration_ms: int = 200) -> List[float]:
    """Ascending tonal micro-glide for numeric rollup metrics."""
    n = int(SAMPLE_RATE * duration_ms / 1000.0)
    samples: List[float] = []
    phase = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        p = i / max(1, n - 1)
        freq = 320.0 + 340.0 * (p ** 1.15)
        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        env = math.sin(math.pi * p) ** 0.85
        val = (0.72 * math.sin(phase) + 0.22 * math.sin(phase * 2.0)) * env
        samples.append(val)
    cleaned = _biquad_step(samples, lambda i, total: 2600.0, mode="lowpass", q=0.707)
    return _normalize_and_edge_fade(cleaned, fade_in_ms=4.0, fade_out_ms=24.0)


def write_wav(path: Path, samples: List[float]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = bytearray()
    for s in samples:
        clamped = max(-1.0, min(1.0, s))
        pcm.extend(struct.pack("<h", int(round(clamped * 32767.0))))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(bytes(pcm))


def generate_all(out_dir: Path, *, audio_lib_sfx_dir: Path | None = None) -> List[Path]:
    specs = {
        "whoosh_soft.wav": synth_whoosh_soft(190),
        "pop_crisp.wav": synth_pop_crisp(95),
        "tick_mech.wav": synth_tick_mech(85),
        "thud_low.wav": synth_thud_low(180),
        "camera_whoosh.wav": synth_camera_whoosh(180),
        "card_pop.wav": synth_card_pop(90),
        "node_tick.wav": synth_node_tick(75),
        "alert_buzz.wav": synth_alert_buzz(190),
        "insight_chime.wav": synth_insight_chime(210),
        "counter_rise.wav": synth_counter_rise(200),
    }
    written: List[Path] = []
    for filename, samples in specs.items():
        target = out_dir / filename
        write_wav(target, samples)
        written.append(target)
        if audio_lib_sfx_dir is not None:
            lib_target = audio_lib_sfx_dir / filename
            lib_target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, lib_target)
    return written


def main() -> int:
    out_dir = Path(__file__).resolve().parent
    audio_lib_sfx = out_dir.parent / "audio_library" / "sfx"
    written = generate_all(out_dir, audio_lib_sfx_dir=audio_lib_sfx)
    for p in written:
        print(f"generated {p.name} ({p.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
