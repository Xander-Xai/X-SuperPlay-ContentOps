#!/usr/bin/env python3
"""Quality gate for a V1 video project (thin CLI shim).

All grading logic lives in ``contentops.media.grade``. This module preserves the
original CLI flags, exit codes, JSON/Markdown receipt contract and the helper
names older callers import. It adds no second grading path.
"""

import argparse
import json
import sys
from pathlib import Path
from subprocess import TimeoutExpired

ROOT = Path(__file__).resolve().parents[1]
for _candidate in (ROOT / "src", ROOT / "scripts"):
    if str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

from process_utils import hidden_run  # noqa: E402
from contentops.media import grade as _grade  # noqa: E402
from contentops.media.probe import (  # noqa: E402
    display_geometry as _display_geometry,
    probe_media,
    sha256_file as _file_sha256,
)
from contentops.media.video_qc import (  # noqa: E402
    primary_video_stream,
    video_timeline_check,
)
from contentops.paths import resolve_project  # noqa: E402

MIN_FILE_BYTES = _grade.MIN_FILE_BYTES
MIN_DURATION = _grade.MIN_DURATION
MAX_DURATION = _grade.MAX_DURATION
EXPECTED_W, EXPECTED_H = _grade.EXPECTED_W, _grade.EXPECTED_H
MIN_REAL_SOURCE_RATIO = _grade.MIN_REAL_SOURCE_RATIO
REAL_SOURCE_TYPES = _grade.REAL_SOURCE_TYPES
GENERATED_SOURCE_TYPES = _grade.GENERATED_SOURCE_TYPES

duration_check = _grade.duration_check
_account_slug = _grade._account_slug
_real_source_floor = _grade.real_source_floor
current_video_quality_required = _grade.current_video_quality_required
account_composition_checks = _grade.account_composition_checks
account_static_hold = _grade.account_static_hold
audio_is_not_silence = _grade.audio_is_not_silence
mono_phase_check_row = _grade.mono_phase_check_row
native_source_geometry_check = _grade.native_source_geometry_check


def ffprobe_meta(path: Path) -> dict:
    try:
        return probe_media(path, timeout=30).as_dict()
    except (OSError, ValueError, TimeoutExpired):
        return {}


def display_geometry(stream: dict) -> tuple[int, int]:
    """Retain the legacy dimensions-only helper for callers using unspecified SAR."""
    if stream.get("sample_aspect_ratio") == "0:1":
        stream = {**stream, "sample_aspect_ratio": "1:1"}
    width, height, _ = _display_geometry(stream)
    return width, height


def _expected_canvas(project: Path):
    return _grade.expected_canvas(project)


def _canvas_checks(width: int, height: int, expected_w: int, expected_h: int, aspect: str,
                   *, display_aspect: str | None = None):
    return _grade.canvas_checks(width, height, expected_w, expected_h, aspect,
                                display_aspect=display_aspect)


def _native_source_geometry_check(project: Path, storyboard: dict) -> dict:
    return _grade.native_source_geometry_check(project, storyboard, probe=ffprobe_meta)


def _native_full_decode(path: Path, expected_sha: str) -> dict:
    return _grade.native_full_decode(path, expected_sha, run=hidden_run,
                                     sha256=_file_sha256)


def _emit(project: Path, checks: list[dict], target_name: str = "", *, receipts: Path,
          diagnostic: bool, graded_video_sha256: str | None = None) -> dict:
    return _grade.emit(project, checks, target_name, receipts=receipts,
                       diagnostic=diagnostic, graded_video_sha256=graded_video_sha256)


def qc(project: Path, target: str = "") -> dict:
    """Run the shared grading core with this shim's patchable bindings."""
    return _grade.qc(project, target, emit_fn=_emit, probe=ffprobe_meta,
                     quality_required_fn=current_video_quality_required,
                     sha256=_file_sha256, run=hidden_run)


def main() -> int:
    # This CLI emits UTF-8 JSON even when piped from a legacy console.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser()
    p.add_argument("project", help="project dir, e.g. projects/easel-review")
    p.add_argument("--video", default="",
                   help="which render to grade: easel | fallback | <file>.mp4")
    args = p.parse_args()
    project = resolve_project(args.project)
    result = qc(project, target=args.video)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 1 if result.get("state") == "BLOCKED" or result.get("overall") == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
