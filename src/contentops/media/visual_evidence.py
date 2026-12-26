"""Single-pass frame sampling and in-memory visual evidence.

Visual QC used to launch one ``ffmpeg`` process per sampled frame for extraction
and another for black-frame analysis (20 processes for 10 samples). This module
selects every requested frame in **one** FFmpeg ``select`` pass, returns raw
pixels, and computes black-frame luma ratio, dHash, content-band delta and the
contact sheet directly from those pixels with Pillow (or a pure-Python luma
fallback for the black ratio).

The sampler is a measurement helper only: it never approves or publishes media.
Frame selection uses frame indices derived from the reported frame rate, which
is exact for constant-frame-rate renders and a recorded approximation for VFR.
"""

from __future__ import annotations

import math
import os
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Sequence

__all__ = [
    "CONTENT_BAND_BOTTOM",
    "CONTENT_BAND_TOP",
    "SampledFrame",
    "SampledFrames",
    "black_frame_metrics",
    "black_frame_metrics_from_path",
    "content_region_delta_frames",
    "difference_hash_frame",
    "normalise_rate",
    "sample_frames",
    "write_contact_sheet",
]

CONTENT_BAND_TOP = 0.10
CONTENT_BAND_BOTTOM = 0.82
DARK_LUMA = 16
BLACK_RATIO_THRESHOLD = 0.95


def _run(argv: Sequence[str], *, timeout: float = 120, run=None):
    if run is not None:
        return run(list(argv), timeout=timeout)
    scripts = str(Path(__file__).resolve().parents[3] / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import process_utils
    return process_utils.hidden_run(list(argv), timeout=timeout, text=False)


def normalise_rate(value: Any) -> float | None:
    """Parse ffprobe's rational frame rate (``24000/1001``) to FPS."""
    if value in (None, "", "N/A"):
        return None
    numerator, _, denominator = str(value).partition("/")
    try:
        den = float(denominator or 1)
        num = float(numerator)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(den) or den == 0 or not math.isfinite(num) or num <= 0:
        return None
    rate = num / den
    return rate if math.isfinite(rate) and rate > 0 else None


@dataclass
class SampledFrame:
    """One decoded frame as raw bytes in its requested pixel format."""

    index: int
    timestamp_s: float
    width: int
    height: int
    pixel_format: str
    data: bytes = field(repr=False)

    @property
    def channels(self) -> int:
        return 3 if self.pixel_format == "rgb24" else 1

    def to_pil(self):
        from PIL import Image  # noqa: PLC0415
        mode = "RGB" if self.pixel_format == "rgb24" else "L"
        return Image.frombytes(mode, (self.width, self.height), self.data)

    def luma_bytes(self) -> bytes:
        if self.pixel_format == "gray":
            return self.data
        try:
            return self.to_pil().convert("L").tobytes()
        except ImportError:  # pragma: no cover - CI installs Pillow
            red, green, blue = self.data[0::3], self.data[1::3], self.data[2::3]
            return bytes((r * 299 + g * 587 + b * 114) // 1000
                         for r, g, b in zip(red, green, blue))


@dataclass
class SampledFrames:
    """Result of one select pass; ``frames`` aligns positionally with input timestamps."""

    timestamps: list[float]
    selected_indices: list[int]
    frames: list[SampledFrame | None]
    returncode: int | None = None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.returncode == 0 and self.error is None

    def extracted(self) -> list[SampledFrame]:
        return [frame for frame in self.frames if frame is not None]


def _frame_indices(timestamps: Sequence[float], fps: float,
                   nb_frames: int | None) -> list[int]:
    indices: list[int] = []
    previous = -1
    for timestamp in timestamps:
        number = int(round(float(timestamp) * fps))
        if number < 0:
            number = 0
        if nb_frames is not None and nb_frames > 0:
            number = min(number, nb_frames - 1)
        if number <= previous:
            number = previous + 1
        if nb_frames is not None and nb_frames > 0 and number >= nb_frames:
            number = nb_frames - 1
            if number <= previous:
                indices.append(-1)
                previous = number
                continue
        indices.append(number)
        previous = number
    return indices


def sample_frames(video: Path, timestamps: Sequence[float], *, fps: float | None,
                  size: tuple[int, int], pixel_format: str = "rgb24",
                  fit: str = "pad", nb_frames: int | None = None,
                  timeout: float = 120, run=None) -> SampledFrames:
    """Decode the requested timestamps in one FFmpeg ``select`` pass.

    ``fit="pad"`` keeps source proportions inside ``size`` (letter/pillarbox);
    ``fit="stretch"`` scales directly to ``size`` (used when ``size`` already is
    the display geometry).
    """
    target = Path(video)
    width, height = int(size[0]), int(size[1])
    if width <= 0 or height <= 0 or pixel_format not in {"rgb24", "gray"}:
        return SampledFrames(list(timestamps), [], [None] * len(timestamps),
                             returncode=None, error="INVALID_SAMPLER_ARGUMENTS")
    if fps is None or not math.isfinite(fps) or fps <= 0 or not timestamps:
        return SampledFrames(list(timestamps), [], [None] * len(timestamps),
                             returncode=None, error="FPS_UNAVAILABLE")
    indices = _frame_indices(timestamps, fps, nb_frames)
    valid = sorted({number for number in indices if number >= 0})
    if not valid:
        return SampledFrames(list(timestamps), indices, [None] * len(timestamps),
                             returncode=0, error=None)
    expression = "+".join(f"eq(n,{number})" for number in valid)
    if fit == "pad":
        scale = (f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
                 f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,format={pixel_format}")
    else:
        scale = f"scale={width}:{height},setsar=1,format={pixel_format}"
    vf = f"select='{expression}',{scale}"
    command = ["ffmpeg", "-nostdin", "-v", "error", "-i", str(target),
               "-map", "0:V:0", "-vf", vf, "-vsync", "0",
               "-f", "rawvideo", "-"]
    frame_bytes = width * height * (3 if pixel_format == "rgb24" else 1)
    try:
        completed = _run(command, timeout=timeout, run=run)
    except Exception as exc:  # noqa: BLE001 - sampler reports, never raises
        return SampledFrames(list(timestamps), indices, [None] * len(timestamps),
                             returncode=None, error=type(exc).__name__)
    raw = completed.stdout if isinstance(completed.stdout, (bytes, bytearray)) else b""
    if completed.returncode != 0:
        tail = completed.stderr if isinstance(completed.stderr, str) else ""
        return SampledFrames(list(timestamps), indices, [None] * len(timestamps),
                             returncode=completed.returncode, error=tail[-200:])
    count = len(raw) // frame_bytes if frame_bytes else 0
    decoded = [
        SampledFrame(index=number, timestamp_s=0.0, width=width, height=height,
                     pixel_format=pixel_format,
                     data=bytes(raw[position * frame_bytes:(position + 1) * frame_bytes]))
        for position, number in enumerate(valid[:count])
    ]
    by_index = {frame.index: frame for frame in decoded}
    frames: list[SampledFrame | None] = []
    for timestamp, number in zip(timestamps, indices):
        frame = by_index.get(number)
        if frame is not None:
            frame = SampledFrame(index=frame.index, timestamp_s=float(timestamp),
                                 width=frame.width, height=frame.height,
                                 pixel_format=frame.pixel_format, data=frame.data)
        frames.append(frame)
    return SampledFrames(list(timestamps), indices, frames,
                         returncode=completed.returncode, error=None)


def black_frame_metrics(frame: SampledFrame) -> dict:
    """Dark-pixel ratio and the >95% black-frame verdict for one frame."""
    luma = frame.luma_bytes()
    if not luma:
        return {"is_black": None, "dark_ratio": None, "reason": "no pixels"}
    dark = sum(1 for value in luma if value < DARK_LUMA)
    ratio = dark / len(luma)
    return {"is_black": ratio > BLACK_RATIO_THRESHOLD, "dark_ratio": round(ratio, 4)}


def black_frame_metrics_from_path(path: Path) -> dict:
    """Compatibility helper: black metrics for a saved image file."""
    try:
        from PIL import Image  # noqa: PLC0415
        with Image.open(path) as source:
            luma = source.convert("L").tobytes()
    except (OSError, ImportError):
        return {"is_black": None, "dark_ratio": None, "reason": "could not read pixels"}
    if not luma:
        return {"is_black": None, "dark_ratio": None, "reason": "no pixels"}
    dark = sum(1 for value in luma if value < DARK_LUMA)
    ratio = dark / len(luma)
    return {"is_black": ratio > BLACK_RATIO_THRESHOLD, "dark_ratio": round(ratio, 4)}


def difference_hash_frame(frame: SampledFrame) -> str | None:
    """64-bit difference hash computed from the in-memory luma image."""
    try:
        from PIL import Image  # noqa: PLC0415
        if frame.pixel_format == "rgb24":
            image = frame.to_pil().convert("L")
        else:
            image = Image.frombytes("L", (frame.width, frame.height), frame.data)
        pixels = list(image.resize((9, 8)).getdata())
    except (OSError, ImportError, ValueError):
        return None
    value = 0
    for row in range(8):
        offset = row * 9
        for column in range(8):
            value = (value << 1) | (
                1 if pixels[offset + column] > pixels[offset + column + 1] else 0)
    return f"{value:016x}"


def content_region_delta_frames(left: SampledFrame, right: SampledFrame) -> tuple[int | None, float | None]:
    """Content-band dHash delta and MAE between two in-memory frames."""
    try:
        from PIL import ImageChops, ImageStat  # noqa: PLC0415
        a = left.to_pil().convert("L")
        b = right.to_pil().convert("L")
        if a.size != b.size:
            b = b.resize(a.size)
        width, height = a.size
        box = (0, int(height * CONTENT_BAND_TOP), width, int(height * CONTENT_BAND_BOTTOM))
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


def _grid_paste(images: list[Any], tile_size: tuple[int, int]):
    from PIL import Image  # noqa: PLC0415
    tile_w, tile_h = int(tile_size[0]), int(tile_size[1])
    cols = min(5, len(images))
    rows = (len(images) + cols - 1) // cols
    sheet = Image.new("RGB", (tile_w * cols, tile_h * rows), (15, 17, 23))
    for index, image in enumerate(images):
        tile = image.convert("RGB")
        if tile.size != (tile_w, tile_h):
            tile = tile.resize((tile_w, tile_h))
        sheet.paste(tile, ((index % cols) * tile_w, (index // cols) * tile_h))
    return sheet


def write_contact_sheet(frames: Iterable[SampledFrame | Path], out_png: Path,
                        tile_size: tuple[int, int]) -> bool:
    """Write an atomic PNG contact sheet straight from in-memory or saved frames."""
    from PIL import Image  # noqa: PLC0415
    images = []
    for frame in frames:
        if isinstance(frame, SampledFrame):
            images.append(frame.to_pil())
        else:
            try:
                with Image.open(frame) as source:
                    images.append(source.convert("RGB"))
            except OSError:
                return False
    if not images:
        return False
    target = Path(out_png)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        sheet = _grid_paste(images, tile_size)
        handle = tempfile.NamedTemporaryFile(
            mode="wb", dir=target.parent, prefix=".contact-", suffix=".png", delete=False)
        temporary = Path(handle.name)
        handle.close()
        try:
            sheet.save(temporary, format="PNG", optimize=True)
            if not temporary.is_file() or temporary.stat().st_size <= 8:
                return False
            with temporary.open("rb") as source:
                if source.read(8) != b"\x89PNG\r\n\x1a\n":
                    return False
            os.replace(temporary, target)
            return True
        finally:
            temporary.unlink(missing_ok=True)
    except (OSError, ImportError, ValueError):
        return False
