"""Shared file digests, ffprobe facts and exact display geometry."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
from copy import deepcopy
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from threading import RLock
from typing import Any

BLOCK_SIZE = 1 << 20
# Device, inode and ctime also guard against replacement and metadata changes
# when the filesystem exposes them.
FileKey = tuple[str, int, int, int, int, int]


def file_key(path: Path) -> FileKey:
    resolved = Path(path).resolve()
    info = resolved.stat()
    return (str(resolved), info.st_size, info.st_mtime_ns,
            info.st_dev, info.st_ino, info.st_ctime_ns)


class HashCache:
    """Reuse digests for unchanged files. Optional persistence is project-local."""

    def __init__(self, location: Path | None = None):
        self.location = location
        self._entries: dict[str, tuple[FileKey, str]] = {}
        self._lock = RLock()
        if location is not None:
            self._load(location)

    def _load(self, location: Path) -> None:
        try:
            payload = json.loads(location.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(payload, dict) or payload.get("version") != 1:
            return
        entries = payload.get("entries")
        if not isinstance(entries, list):
            return
        for row in entries:
            if (not isinstance(row, list) or len(row) != 7
                    or not isinstance(row[0], str) or not Path(row[0]).is_absolute()
                    or any(type(value) is not int for value in row[1:6])
                    or not isinstance(row[6], str) or not re.fullmatch("[0-9a-f]{64}", row[6])):
                continue
            self._entries[row[0]] = (tuple(row[:6]), row[6])

    def save(self) -> None:
        """Atomically replace the optional cache file with a complete snapshot."""
        target = self.location
        if target is None:
            return
        with self._lock:
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent,
                                             prefix=".hash-cache-", delete=False) as stream:
                temporary = Path(stream.name)
            try:
                data = {"version": 1, "entries": [
                    [*key, digest] for key, digest in self._entries.values()
                ]}
                temporary.write_text(json.dumps(data) + "\n", encoding="utf-8")
                os.replace(temporary, target)
            finally:
                temporary.unlink(missing_ok=True)

    def sha256_file(self, path: Path) -> str:
        with self._lock:
            key = file_key(path)
            cached = self._entries.get(key[0])
            if cached is not None and cached[0] == key:
                return cached[1]
            digest = hashlib.sha256()
            with Path(key[0]).open("rb") as stream:
                for block in iter(lambda: stream.read(BLOCK_SIZE), b""):
                    digest.update(block)
            if file_key(path) != key:
                raise OSError(f"file changed while hashing: {path}")
            result = digest.hexdigest()
            self._entries[key[0]] = (key, result)
            return result


_DEFAULT_HASH_CACHE = HashCache()


def sha256_file(path: Path, cache: HashCache | None = None) -> str:
    return (cache if cache is not None else _DEFAULT_HASH_CACHE).sha256_file(path)


@dataclass(frozen=True)
class MediaFacts:
    streams: list[dict[str, Any]]
    format: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {"streams": self.streams, "format": self.format}


_PROBES: dict[str, tuple[FileKey, MediaFacts]] = {}
_PROBE_LOCK = RLock()


def probe_media(path: Path, *, timeout: float = 120) -> MediaFacts:
    """Read basic stream and container facts once per file identity."""
    scripts = str(Path(__file__).resolve().parents[3] / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import process_utils

    with _PROBE_LOCK:
        key = file_key(path)
        cached = _PROBES.get(key[0])
        if cached is not None and cached[0] == key:
            return deepcopy(cached[1])
        result = process_utils.hidden_run(
            ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", key[0]],
            timeout=timeout,
        )
        if result.returncode:
            raise ValueError(f"ffprobe could not read {path}: {(result.stderr or '').strip()[-200:]}")
        payload = json.loads(result.stdout)
        if (not isinstance(payload, dict) or not isinstance(payload.get("streams"), list)
                or not all(isinstance(stream, dict) for stream in payload["streams"])
                or not isinstance(payload.get("format"), dict)):
            raise ValueError(f"ffprobe returned unexpected media facts for {path}")
        facts = MediaFacts(payload["streams"], payload["format"])
        if file_key(path) != key:
            raise OSError(f"file changed while probing: {path}")
        _PROBES[key[0]] = (key, facts)
        return deepcopy(facts)


def display_geometry(stream: dict[str, Any]) -> tuple[int, int, str]:
    """Return integer display dimensions and the exact reduced display ratio."""
    try:
        width = Fraction(str(stream["width"]))
        height = Fraction(str(stream["height"]))
        raw_sar = stream.get("sample_aspect_ratio")
        sar = Fraction(1) if raw_sar in (None, "", "N/A") else Fraction(str(raw_sar).replace(":", "/"))
        if min(width, height, sar) <= 0 or width.denominator != 1 or height.denominator != 1:
            raise ValueError("invalid display dimensions or sample aspect ratio")

        matrix_angles = []
        for row in stream.get("side_data_list") or []:
            if "rotation" in row:
                matrix_angles.append(Fraction(str(row["rotation"])) % 360)
            elif row.get("side_data_type") == "Display Matrix":
                raise ValueError("missing display matrix rotation")
        tag = (stream.get("tags") or {}).get("rotate")
        tag_angle = Fraction(str(tag)) % 360 if tag is not None else None
        angle = matrix_angles[0] if matrix_angles else (tag_angle or 0)
        if (any(value != angle for value in matrix_angles)
                or (tag_angle is not None and angle != tag_angle) or angle % 90):
            raise ValueError("conflicting or unsupported display rotation")
        display_w, display_h = width * sar, height
        if angle % 180:
            display_w, display_h = display_h, display_w
        if min(round(display_w), round(display_h)) <= 0:
            raise ValueError("unknown display size")
        ratio = display_w / display_h
        return round(display_w), round(display_h), f"{ratio.numerator}:{ratio.denominator}"
    except (AttributeError, KeyError, TypeError, ZeroDivisionError) as exc:
        raise ValueError("invalid display geometry") from exc
