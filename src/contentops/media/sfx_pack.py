"""Deterministic, rights-cleared local studio SFX pack (T3 / #599).

Five short transition sound effects synthesized from arithmetic alone as
48 kHz mono PCM16 WAV: ``whoosh`` (band-swept shimmer), ``pop``
(pitch-drop), ``click`` (mechanical transient), ``thump`` (low-end impact)
and ``chime`` (two-note editorial chime).

Pure stdlib (``math``/``struct``/``wave``/``pathlib``): the ``random`` module
is never imported, nothing is downloaded and no subprocess is spawned, so the
same catalog name always yields byte-identical audio on every run and every
platform, and the rights claim is unambiguously ``CREATED_BY_OWNER``.

``resolve_sfx_source`` resolves either a project-relative ``path`` cue
(fail-closed against absolute paths, ``..`` traversal and symlink escapes) or
a catalog ``name`` cue (generating the local pack on demand).
"""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

__all__ = [
    "SFX_CATALOG_NAMES",
    "SFX_DEFAULT_VOLUME",
    "SFX_SAMPLE_RATE",
    "SFX_RIGHTS",
    "SFX_DURATIONS_S",
    "sfx_pcm16_bytes",
    "ensure_local_sfx_pack",
    "resolve_sfx_source",
    "sfx_duration_s",
]

#: Catalog order is part of the contract (tests assert this exact tuple).
SFX_CATALOG_NAMES: Tuple[str, ...] = ("whoosh", "pop", "click", "thump", "chime")
#: Default playback gain for a scene cue that declares no ``volume``.
SFX_DEFAULT_VOLUME = 0.32
SFX_SAMPLE_RATE = 48000
#: Every cue is synthesized locally from arithmetic: no third-party rights.
SFX_RIGHTS = "CREATED_BY_OWNER"
#: Nominal cue lengths in seconds.
SFX_DURATIONS_S: Dict[str, float] = dict(
    whoosh=0.32, pop=0.14, click=0.08, thump=0.24, chime=0.45)

#: Short linear edge fade so no file starts or ends on a discontinuity.
_EDGE_FADE_S = 0.004


def _frame_count(name: str, sample_rate: int) -> int:
    return max(1, int(round(SFX_DURATIONS_S[name] * float(sample_rate))))


def _apply_edge_fade(samples: List[float], sample_rate: int) -> List[float]:
    total = len(samples)
    if total < 2:
        return samples
    fade = int(round(_EDGE_FADE_S * float(sample_rate)))
    fade = max(1, min(fade, total // 4))
    out = list(samples)
    for index in range(fade):
        gain = index / float(fade)
        out[index] *= gain
        out[total - 1 - index] *= gain
    return out


def _synth_whoosh(sample_rate: int) -> List[float]:
    """Clean modern transition whoosh: swept harmonics + sine envelope."""
    total = _frame_count("whoosh", sample_rate)
    out: List[float] = []
    phase = 0.0
    lowpass = 0.0
    for index in range(total):
        u = index / float(max(1, total - 1))
        arch = math.sin(math.pi * u)
        # Deterministic band sweep: 180 Hz -> ~1680 Hz at the peak -> 180 Hz.
        freq = 180.0 + 1500.0 * (arch ** 1.4)
        phase += 2.0 * math.pi * freq / float(sample_rate)
        shimmer = (
            0.62 * math.sin(phase)
            + 0.24 * math.sin(2.0 * phase + 0.60)
            + 0.14 * math.sin(3.0 * phase + 1.15)
        )
        # One-pole lowpass whose cutoff opens through the middle of the sweep.
        alpha = 0.12 + 0.58 * arch
        lowpass += alpha * (shimmer - lowpass)
        envelope = arch ** 2
        out.append(0.78 * envelope * lowpass)
    return _apply_edge_fade(out, sample_rate)


def _synth_pop(sample_rate: int) -> List[float]:
    """Pitch-drop sine pop (480 Hz -> 180 Hz) with fast exponential decay."""
    total = _frame_count("pop", sample_rate)
    out: List[float] = []
    phase = 0.0
    for index in range(total):
        t = index / float(sample_rate)
        u = index / float(max(1, total - 1))
        freq = 480.0 - 300.0 * u
        phase += 2.0 * math.pi * freq / float(sample_rate)
        attack = min(1.0, t / 0.0025)
        envelope = attack * math.exp(-t / 0.040)
        out.append(0.92 * envelope * math.sin(phase))
    return _apply_edge_fade(out, sample_rate)


def _synth_click(sample_rate: int) -> List[float]:
    """Crisp tactile mechanical click: 2.2 kHz + 4.1 kHz, 12 ms decay."""
    total = _frame_count("click", sample_rate)
    out: List[float] = []
    for index in range(total):
        t = index / float(sample_rate)
        attack = min(1.0, t / 0.00012)
        decay = math.exp(-t / 0.012)
        body = (
            0.60 * math.sin(2.0 * math.pi * 2200.0 * t)
            + 0.40 * math.sin(2.0 * math.pi * 4100.0 * t + 0.45)
        )
        out.append(0.88 * attack * decay * body)
    return _apply_edge_fade(out, sample_rate)


def _synth_thump(sample_rate: int) -> List[float]:
    """Low-end punchy impact (140 Hz -> 52 Hz) with a smooth envelope."""
    total = _frame_count("thump", sample_rate)
    out: List[float] = []
    phase = 0.0
    for index in range(total):
        t = index / float(sample_rate)
        u = index / float(max(1, total - 1))
        freq = 140.0 - 88.0 * (u ** 0.85)
        phase += 2.0 * math.pi * freq / float(sample_rate)
        envelope = min(1.0, t / 0.005) * math.exp(-t / 0.070)
        out.append(0.95 * math.tanh(1.15 * envelope * math.sin(phase)))
    return _apply_edge_fade(out, sample_rate)


def _synth_chime(sample_rate: int) -> List[float]:
    """Warm editorial two-note chime (C6 1046.5 Hz + G6 1567.98 Hz)."""
    total = _frame_count("chime", sample_rate)
    f1, f2 = 1046.50, 1567.98
    second_at = 0.09
    out: List[float] = []
    for index in range(total):
        t = index / float(sample_rate)
        value = 0.55 * math.sin(2.0 * math.pi * f1 * t) * math.exp(-t / 0.20)
        value += 0.09 * math.sin(2.0 * math.pi * 2.0 * f1 * t) * math.exp(-t / 0.10)
        if t >= second_at:
            t2 = t - second_at
            value += 0.45 * math.sin(2.0 * math.pi * f2 * t2) * math.exp(-t2 / 0.17)
        out.append(0.80 * min(1.0, t / 0.004) * value)
    return _apply_edge_fade(out, sample_rate)


_SYNTHS: Dict[str, Callable[[int], List[float]]] = dict(
    whoosh=_synth_whoosh,
    pop=_synth_pop,
    click=_synth_click,
    thump=_synth_thump,
    chime=_synth_chime,
)


def sfx_pcm16_bytes(name: str, *, sample_rate: int = SFX_SAMPLE_RATE) -> bytes:
    """Render one catalog cue as deterministic mono PCM16 little-endian bytes."""
    key = str(name or "").strip().lower()
    synth = _SYNTHS.get(key)
    if synth is None:
        raise ValueError(f"V2_SFX_MISSING: unknown sfx cue {name!r}")
    samples = synth(int(sample_rate))
    pcm = bytearray()
    for value in samples:
        clamped = max(-1.0, min(1.0, float(value)))
        pcm.extend(struct.pack("<h", int(round(clamped * 32767.0))))
    return bytes(pcm)


def _write_sfx_wav(path: Path, name: str) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = sfx_pcm16_bytes(name)
    with wave.open(str(target), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SFX_SAMPLE_RATE)
        handle.writeframes(payload)
    return target


def sfx_duration_s(path: Path) -> float:
    """Return the real duration (seconds) of an SFX WAV from its frame count."""
    target = Path(path)
    if not target.is_file():
        raise ValueError(f"V2_SFX_MISSING: sfx file not found: {target.name or target}")
    try:
        with wave.open(str(target), "rb") as handle:
            rate = handle.getframerate()
            frames = handle.getnframes()
    except (wave.Error, EOFError, OSError) as exc:
        raise ValueError(
            f"V2_SFX_MISSING: sfx WAV {target.name} is unreadable ({exc})") from None
    if rate <= 0 or frames <= 0:
        raise ValueError(f"V2_SFX_MISSING: sfx WAV {target.name} has no audio frames")
    return round(frames / float(rate), 3)


def _is_valid_sfx_wav(path: Path) -> bool:
    if not path.is_file():
        return False
    try:
        with wave.open(str(path), "rb") as handle:
            return (handle.getnchannels() == 1
                    and handle.getsampwidth() == 2
                    and handle.getframerate() > 0
                    and handle.getnframes() > 0)
    except (wave.Error, EOFError, OSError):
        return False


def ensure_local_sfx_pack(out_dir: Path) -> Dict[str, Path]:
    """Materialize the deterministic five-cue pack under ``out_dir``.

    Valid existing PCM16 mono files are reused; missing or corrupt files are
    synthesized locally. Returns a name -> wav path mapping.
    """
    target_dir = Path(out_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    pack: Dict[str, Path] = dict()
    for name in SFX_CATALOG_NAMES:
        path = target_dir / f"{name}.wav"
        if not _is_valid_sfx_wav(path):
            _write_sfx_wav(path, name)
        pack[name] = path
    return pack


def _is_absolute_reference(raw: str) -> bool:
    if raw.startswith("/") or raw.startswith("\\"):
        return True
    if len(raw) >= 2 and raw[1] == ":" and raw[0].isalpha():
        return True
    return Path(raw).is_absolute()


def resolve_sfx_source(
    cue: Mapping[str, Any],
    *,
    sfx_dir: Path,
    project_root: Optional[Path] = None,
) -> Path:
    """Resolve one SFX cue to an existing WAV on disk (fail-closed).

    A cue carrying a ``path`` resolves strictly inside ``project_root``:
    absolute paths, ``..`` traversal and symlink escapes raise
    ``ValueError("V2_SFX_PATH_ESCAPE: ...")``; a missing file raises
    ``ValueError("V2_SFX_MISSING: ...")``. A cue carrying a ``name`` resolves
    against ``sfx_dir`` in the local catalog (generated on demand); unknown
    names raise ``ValueError("V2_SFX_MISSING: ...")``.
    """
    if not isinstance(cue, Mapping):
        raise ValueError(
            f"V2_SFX_INVALID: sfx cue must be an object, got {type(cue).__name__}")

    raw_path = cue.get("path")
    if raw_path is not None and str(raw_path).strip():
        relative = str(raw_path).strip()
        if _is_absolute_reference(relative):
            raise ValueError(
                f"V2_SFX_PATH_ESCAPE: sfx path {relative!r} must be relative "
                "to the project root")
        parts = [p for p in relative.replace("\\", "/").split("/")
                 if p not in ("", ".")]
        if ".." in parts:
            raise ValueError(
                f"V2_SFX_PATH_ESCAPE: sfx path {relative!r} escapes the "
                "project root")
        root = Path(project_root if project_root is not None else Path.cwd())
        root = root.resolve()
        candidate = (root / relative).resolve()
        try:
            candidate.relative_to(root)
        except ValueError:
            raise ValueError(
                f"V2_SFX_PATH_ESCAPE: sfx path {relative!r} resolves outside "
                "the project root") from None
        if not candidate.is_file():
            raise ValueError(f"V2_SFX_MISSING: sfx file not found: {relative}")
        return candidate

    name = str(cue.get("name") or "").strip().lower()
    if name not in SFX_CATALOG_NAMES:
        raise ValueError(f"V2_SFX_MISSING: unknown sfx cue {name!r}")
    target_dir = Path(sfx_dir)
    path = target_dir / f"{name}.wav"
    if not path.is_file():
        ensure_local_sfx_pack(target_dir)
    if not path.is_file():
        raise ValueError(
            f"V2_SFX_MISSING: sfx cue {name!r} could not be generated in "
            f"{target_dir}")
    return path
