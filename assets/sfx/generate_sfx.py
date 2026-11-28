#!/usr/bin/env python3
"""Procedural SFX synthesizer for HyperFrames motion cues.

Generates 4 clean, royalty-free, zero-network mono 48kHz PCM WAV files (85-190ms):
  - whoosh_soft.wav : swept low-pass filtered noise for beat transitions
  - pop_crisp.wav   : damped wood/bubble pitch-glide pop for PiP / evidence focus
  - tick_mech.wav   : crisp tactile shutter/key tick for counters & keyword highlights
  - thud_low.wav    : controlled low-frequency thud for problem/warning cards
"""

from __future__ import annotations

import math
import random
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
    # Remove DC offset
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
    # Second pass gently trims any residual >2kHz edge
    smoothed = _biquad_step(filtered, lambda i, total: 1650.0, mode="lowpass", q=0.707)
    env = [
        smoothed[i] * (math.sin(math.pi * (i / max(1, n - 1))) ** 1.2)
        for i in range(n)
    ]
    return _normalize_and_edge_fade(env, fade_in_ms=6.0, fade_out_ms=22.0)


def synth_pop_crisp(duration_ms: int = 95) -> List[float]:
    """Crisp woody/bubble upward-settled pop for PiP & evidence spotlights."""
    rng = random.Random(102402)
    n = int(SAMPLE_RATE * duration_ms / 1000.0)
    samples: List[float] = []
    phase1 = 0.0
    phase2 = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        # Pitch glide 640Hz -> 290Hz over ~24ms
        freq = 290.0 + 350.0 * math.exp(-t / 0.011)
        phase1 += 2.0 * math.pi * freq / SAMPLE_RATE
        phase2 += 2.0 * math.pi * (freq * 1.92) / SAMPLE_RATE
        body = math.sin(phase1) * math.exp(-t / 0.019)
        overtone = 0.24 * math.sin(phase2) * math.exp(-t / 0.008)
        knock = 0.12 * rng.uniform(-1.0, 1.0) * math.exp(-t / 0.0022)
        samples.append(body + overtone + knock)
    cleaned = _biquad_step(samples, lambda i, total: 2400.0, mode="lowpass", q=0.707)
    return _normalize_and_edge_fade(cleaned, fade_in_ms=1.5, fade_out_ms=14.0)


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


def generate_all(out_dir: Path) -> List[Path]:
    specs = {
        "whoosh_soft.wav": synth_whoosh_soft(190),
        "pop_crisp.wav": synth_pop_crisp(95),
        "tick_mech.wav": synth_tick_mech(85),
        "thud_low.wav": synth_thud_low(180),
    }
    written: List[Path] = []
    for filename, samples in specs.items():
        target = out_dir / filename
        write_wav(target, samples)
        written.append(target)
    return written


def main() -> int:
    out_dir = Path(__file__).resolve().parent
    written = generate_all(out_dir)
    for p in written:
        print(f"generated {p.name} ({p.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
