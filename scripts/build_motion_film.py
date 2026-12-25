#!/usr/bin/env python3
"""Historical motion-film result helpers; the old producer is retired.

The prior experiment established clip headroom and decode-before-compose checks.
Current authority is the canonical M5 chain with real storyboard, selected
motion source and QC. Public CLI/build refuse without altering old receipts.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ENGINE = str(ROOT / "scripts" / "huashu_render.py")
PAD_S = 0.4


def _compose_outcome(output: str) -> tuple[bool, dict | None]:
    # The composer emits a complete JSON object after any diagnostic lines.
    # Decode from line boundaries rather than interpreting nested objects as
    # independent results; the final envelope must have no trailing output.
    decoder = json.JSONDecoder()
    for index, char in enumerate(output):
        if char != "{" or (index and output[index - 1] != "\n"):
            continue
        try:
            result, end = decoder.raw_decode(output, index)
        except ValueError:
            continue
        if isinstance(result, dict) and not output[end:].strip():
            return result.get("status") == "OK", result
    return False, None


def _compose_output_matches(project: Path, result: dict) -> bool:
    output = result.get("output")
    if not isinstance(output, dict):
        return False
    ref, expected = output.get("path"), output.get("sha256")
    if not isinstance(ref, str) or not ref.startswith("project://") or not isinstance(expected, str):
        return False
    path = (project / ref[len("project://"):]).resolve()
    if not path.is_relative_to(project.resolve()) or not path.is_file():
        return False
    digest = hashlib.sha256()
    try:
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError:
        return False
    return digest.hexdigest() == expected


def _qc_outcome(proc) -> str:
    if proc.returncode != 0:
        return "FAIL"
    try:
        report = json.loads((proc.stdout or "").strip())
    except (ValueError, TypeError):
        return "FAIL"
    if not isinstance(report, dict):
        return "FAIL"
    return report.get("overall") if report.get("overall") in {"PASS", "WARN"} else "FAIL"


def build(project: Path, *, speed: float, engine: Path, pad: float,
          skip_render: bool = False) -> dict:
    raise RuntimeError("LEGACY_VIDEO_ENTRY_RETIRED: use make_content.py run --mode STRICT")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Retired historical motion film entry")
    parser.add_argument("project")
    parser.add_argument("--speed", type=float, default=1.0,
                        help="atempo factor applied to the recorded narration before splitting")
    parser.add_argument("--engine", default=os.environ.get("HUASHU_ENGINE", DEFAULT_ENGINE))
    parser.add_argument("--pad", type=float, default=PAD_S,
                        help="extra seconds rendered per clip so trim always has headroom")
    parser.add_argument("--skip-render", action="store_true",
                        help="legacy option: renders again until cache provenance is verifiable")
    args = parser.parse_args()

    print(json.dumps({"status":"BLOCKED","code":"LEGACY_VIDEO_ENTRY_RETIRED",
                      "next":"Use account_route.py then make_content.py run --mode STRICT; "
                             "choose current M5 motion placements before production.",
                      "production_ready":False,"publish_authorized":False},ensure_ascii=False))
    return 4


if __name__ == "__main__":
    sys.exit(main())
