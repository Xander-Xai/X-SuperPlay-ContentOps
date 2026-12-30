"""Compare adjacent-frame grayscale change at matched frame indices in two local MP4s."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from contentops.media.fingerprint import sha256_file
from process_utils import hidden_run


def _dimensions(path: Path) -> tuple[int, int]:
    result = hidden_run([
        "ffprobe", "-v", "error", "-protocol_whitelist", "file", "-f", "mov",
        "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "json", str(path),
    ], check=True, timeout=30)
    streams = json.loads(result.stdout).get("streams", [])
    if not streams or not streams[0].get("width") or not streams[0].get("height"):
        raise ValueError("missing video dimensions")
    return streams[0]["width"], streams[0]["height"]


def _samples(path: Path, frame: int, crop: tuple[int, int, int, int], size: tuple[int, int]) -> bytes:
    x, y, width, height = crop
    sample_w, sample_h = size
    filters = (f"select='between(n,{frame - 1},{frame})',crop={width}:{height}:{x}:{y}:exact=1,"
               f"scale={sample_w}:{sample_h}:flags=area,format=gray")
    result = hidden_run([
        "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file", "-f", "mov",
        "-i", str(path), "-map", "0:v:0", "-an", "-vf", filters, "-fps_mode", "passthrough",
        "-frames:v", "2", "-f", "rawvideo", "-",
    ], text=False, check=True, timeout=90)
    return result.stdout


def compare(first: Path, second: Path, frames: tuple[int, ...], crop: tuple[int, int, int, int] | None,
            size: tuple[int, int] | None) -> dict:
    if not frames or any(frame < 1 for frame in frames) or len(set(frames)) != len(frames):
        raise ValueError("provide distinct positive zero-based boundary frames")
    if any(path.suffix.lower() != ".mp4" or not path.is_file() for path in (first, second)):
        raise ValueError("both inputs must be local MP4 files")
    first, second = first.resolve(strict=True), second.resolve(strict=True)
    digests = sha256_file(first), sha256_file(second)
    width, height = _dimensions(first)
    if _dimensions(second) != (width, height):
        raise ValueError("input dimensions differ")
    crop = crop if crop is not None else (0, 0, width, height)
    x, y, crop_w, crop_h = crop
    if min(x, y) < 0 or min(crop_w, crop_h) < 1 or x + crop_w > width or y + crop_h > height:
        raise ValueError("crop must fit inside both videos")
    size = size if size is not None else (min(228, crop_w), min(194, crop_h))
    if not 1 <= size[0] <= crop_w or not 1 <= size[1] <= crop_h:
        raise ValueError("sample size must fit inside the crop")
    pixels = size[0] * size[1]
    boundaries = []
    for frame in frames:
        row = {"frame": frame}
        for label, path in (("first", first), ("second", second)):
            raw = _samples(path, frame, crop, size)
            if len(raw) != 2 * pixels:
                raise ValueError(f"{label} input at frame {frame}: expected two frames")
            row[label] = round(sum(abs(a - b) for a, b in zip(raw[:pixels], raw[pixels:])) / pixels, 4)
        boundaries.append(row)
    if digests != (sha256_file(first), sha256_file(second)):
        raise ValueError("input changed during measurement")
    return {"method": "mean absolute 8-bit grayscale difference, frame N-1 versus N",
            "first_sha256": digests[0], "second_sha256": digests[1], "source_wh": [width, height],
            "crop_xywh": list(crop), "sample_wh": list(size), "boundaries": boundaries}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    parser.add_argument("--frame", action="append", required=True, type=int,
                        help="zero-based boundary frame, compared with the preceding frame; repeat for more boundaries")
    parser.add_argument("--crop", nargs=4, type=int, metavar=("X", "Y", "WIDTH", "HEIGHT"))
    parser.add_argument("--sample", nargs=2, type=int, metavar=("WIDTH", "HEIGHT"))
    args = parser.parse_args(argv)
    try:
        result = compare(args.first, args.second, tuple(args.frame),
                         tuple(args.crop) if args.crop else None, tuple(args.sample) if args.sample else None)
    except subprocess.CalledProcessError as exc:
        print(f"Measurement failed: decoder or probe exited {exc.returncode}", file=sys.stderr)
        return 1
    except subprocess.TimeoutExpired:
        print("Measurement failed: decoder or probe timed out", file=sys.stderr)
        return 1
    except (OSError, ValueError) as exc:
        print(f"Measurement failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
