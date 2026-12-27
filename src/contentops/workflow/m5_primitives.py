"""Shared value, IO and ffprobe primitives for the M5 production chain.

Behavior-preserving extraction from ``scripts/m5_production.py`` (Issue #459,
parent #140). The same thirteen helpers move here with identical behavior;
``m5_production`` keeps module-level re-exports and facades so existing
callers, receipts and ``mock.patch`` seams (``_read_yaml``, ``_has_audio``,
``_write_json``, ...) keep working.

The seam inputs are explicit: the subprocess runner, the repository root and the
blocked error type are passed in by the facade instead of being imported. No
timeout, JSON formatting, receipt schema or message text changes here.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Callable, Dict, Optional


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _file_sha256(path: Path) -> str:
    """Same chunked digest as ``_sha256`` at a 1 MiB read size."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _payload_sha256(value: Dict[str, Any]) -> str:
    """Stable digest for the in-memory script passed between M5 stages."""
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _read_json_or_none(path: Path) -> Optional[Dict[str, Any]]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _read_yaml(path: Path, *, blocked_error: type[Exception]) -> Dict[str, Any]:
    """Read the small subset of YAML these projects use, without a dependency."""
    try:
        import yaml  # type: ignore
    except ImportError:
        raise blocked_error("PyYAML is required to read project.yaml")
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _duration(path: Path, *, hidden_run: Callable[..., Any],
              blocked_error: type[Exception]) -> float:
    proc = hidden_run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        timeout=60,
    )
    try:
        return float((proc.stdout or "").strip())
    except ValueError:
        raise blocked_error(f"cannot measure duration of {path}")


def _audio_sample_rate(path: Path, *, hidden_run: Callable[..., Any],
                       blocked_error: type[Exception]) -> int:
    proc = hidden_run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0",
         "-show_entries", "stream=sample_rate", "-of", "default=nw=1:nk=1", str(path)],
        timeout=60,
    )
    try:
        rate = int((proc.stdout or "").strip())
    except ValueError:
        rate = 0
    if rate <= 0:
        raise blocked_error(f"cannot read audio sample rate of {path}")
    return rate


def _has_audio(video: Path, *, hidden_run: Callable[..., Any]) -> bool:
    proc = hidden_run(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
         "stream=codec_type", "-of", "csv=p=0", str(video)],
        timeout=60,
    )
    return "audio" in (proc.stdout or "")


def _srt_time(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _text_sha(text: str) -> str:
    """Delegate to the narration stage digest so only one formula is canonical."""
    from contentops.workflow.m5_narration_stage import text_sha
    return text_sha(text)


def _logical_path(path: Any, project: Path, *, repo_root: Path) -> Optional[str]:
    """Repo- or project-relative spelling for a receipt; never an absolute path."""
    if not path:
        return None
    resolved = Path(str(path)).resolve()
    for root, prefix in ((project.resolve(), "project://"), (Path(repo_root).resolve(), "")):
        try:
            return prefix + resolved.relative_to(root).as_posix()
        except ValueError:
            continue
    return None


#: Where a media-use import receipt is mirrored so a clone can read it.
TRACKED_RECEIPT_DIR = Path("receipts") / "media-use"


def _mirror_import_receipt(project: Path, imported: Any, *,
                           tracked_dir: Optional[Path] = None) -> str:
    """Copy an adapter import receipt to a repository-tracked path.

    The adapter writes each receipt beside the asset it describes. For audio the
    skill resolves from the pinned runtime, that is ``.media/``, which this
    repository ignores — so the receipt carrying the licence and attribution could
    not be checked from a clone. The mirror keeps the same bytes (the adapter
    redacts them before writing) under ``receipts/media-use/``. The original stays
    where it is, so ``.media/manifest.jsonl`` and the adapter's own lookup are not
    disturbed, and nothing here is a second registry: these are the same receipts
    at a path this repository tracks.
    """
    source = getattr(imported, "receipt_path", None)
    reference = str(getattr(imported, "receipt_ref", "") or "")
    if not source:
        return reference
    source = Path(str(source))
    if not source.is_file():
        return reference
    relative = TRACKED_RECEIPT_DIR if tracked_dir is None else Path(str(tracked_dir))
    if relative.is_absolute():
        raise ValueError("tracked receipt directory must be repository-relative")
    directory = Path(project) / relative
    directory.mkdir(parents=True, exist_ok=True)
    (directory / source.name).write_bytes(source.read_bytes())
    return (relative / source.name).as_posix()
