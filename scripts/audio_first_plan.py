#!/usr/bin/env python3
"""Historical audio-first planning helpers; the old producer is retired.

The measured cue contract now belongs to canonical M5. The public command
returns LEGACY_VIDEO_ENTRY_RETIRED and never writes a plan/audio or calls a
provider. Use account_route for the current make_content pipeline.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from contentops.media.claim_coverage import composition_policy_errors  # noqa: E402

PLAN_SCHEMA = "contentops.audio-first-plan/v1"
VOICE = "speech-2.8-hd"

#: V2 engineering-cut limits. A view may not stand still past MAX_HOLD, and a
#: key-evidence view may not be shorter than MIN_READING.
MAX_HOLD_MS = 3000
MIN_READING_MS = 2500
TAIL_MS = 400


def _fail(code: str, detail: str) -> None:
    raise SystemExit(json.dumps({"status": "BLOCKED", "code": code,
                                 "reason": detail}, ensure_ascii=False, indent=2))


def _yaml(path: Path) -> Dict[str, str]:
    data = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, _, value = line.partition(":")
        data[key.strip()] = value.strip().strip('"')
    return data




def _account_policy(config: Dict[str, str], lines: Dict[str, Any]) -> Dict[str, Any]:
    """The account owns the evidence mode and the recording policy, not the episode.

    ``lines.json`` used to carry both, and defaulted ``manual_recording`` to
    ``ALLOWED_CROPPED`` -- so an account that forbids recording silently became
    one that allows it as soon as the field was left out, and the
    ``manual_recording_forbidden`` gate stopped applying at the same moment.
    These two fields are account identity: an episode may repeat them, but only
    to agree.

    The composition is per-episode, so ``lines.json`` may declare its own; with
    no declaration the account default applies. Either way it has to satisfy the
    mode that governs it, which is the comparison nothing used to make.
    """
    slug = config.get("account_slug")
    if not slug:
        _fail("ACCOUNT_SLUG_MISSING",
              "project.yaml declares no account_slug, so no account DNA resolves")
    dna_path = ROOT / "config" / "accounts" / f"{slug}.json"
    if not dna_path.is_file():
        _fail("ACCOUNT_DNA_MISSING", str(dna_path))
    dna = json.loads(dna_path.read_text(encoding="utf-8"))
    evidence = dna["evidence"]
    mode = evidence.get("mode")
    recording = evidence.get("manual_recording")
    for field, owned in (("evidence_mode", mode), ("manual_recording", recording)):
        declared = lines.get(field)
        if declared is not None and declared != owned:
            _fail("ACCOUNT_POLICY_OVERRIDE",
                  f"lines.json declares {field}={declared!r} but {slug} owns "
                  f"{owned!r}; fix the DNA or drop the field from lines.json")
    composition = lines.get("composition") or dna["visual"]["composition"]["segments"]
    problems = composition_policy_errors(mode, composition)
    if problems:
        _fail("COMPOSITION_OUT_OF_POLICY", f"{slug}: " + "; ".join(problems))
    return {"evidence_mode": mode, "manual_recording": recording,
            "composition": composition,
            # The account also owns how long an episode runs. It is returned so the
            # plan can say whether the narration it just measured lands inside the
            # contract, rather than silently redefining the contract as its own
            # measured length.
            "duration_s": (dna.get("narrative") or {}).get("target_duration_s")}


def _duration_contract(span: Any, measured_s: float) -> tuple[Any, List[str]]:
    """Grade the measured narration against the account's own length window.

    The planner sizes ``target.duration_ms_range`` from the narration it has just
    synthesised, so the cut's declared window was whatever it happened to be and its
    own duration check could not fail -- a 25-second Future Intelligence prototype
    passed while the account asks for 90--120 s. The account window is the contract.
    A plan outside it is still written, because a prototype is allowed to exist, but
    it is marked non-conforming here and fails ``account_duration`` at QC.
    """
    if not span:
        return None, []
    low_s, high_s = float(span[0]), float(span[1])
    inside = low_s - 0.5 <= measured_s <= high_s + 0.5
    contract = {
        "schema": "contentops.duration-contract/v1",
        "account_range_s": [low_s, high_s],
        "measured_s": round(measured_s, 3),
        "status": "WITHIN_ACCOUNT_WINDOW" if inside else "OUTSIDE_ACCOUNT_WINDOW",
        "conforming": inside,
    }
    warnings = [] if inside else [
        f"measured {measured_s:.1f}s is outside the account window "
        f"{low_s:.0f}-{high_s:.0f}s: this plan cannot pass account_duration at QC. "
        "Add narration or treat the cut as a prototype, not an account-conforming "
        "episode."
    ]
    return contract, warnings


def _crop(crop: Dict[str, int], assets: Dict[str, Any], asset_id: str,
          width: int, height: int) -> Dict[str, int]:
    """Fill source dimensions a card author does not repeat in lines.json."""
    asset = assets.get(asset_id, {})
    source = asset.get("source_dimensions") or {}
    return {
        **crop,
        "source_width": crop.get("source_width")
        or source.get("width") or asset.get("width") or width,
        "source_height": crop.get("source_height")
        or source.get("height") or asset.get("height") or height,
    }




def _window_ms(speech_s: float) -> int:
    needed_ms = (speech_s * 1000.0) + TAIL_MS
    if needed_ms > 6000:
        _fail("LINE_TOO_LONG",
              f"{speech_s:.2f}s of speech needs more than 6.0s; split the line "
              f"instead of holding one view longer")
    window = max(5000, int(math.ceil(needed_ms / 500.0) * 500))
    return window


def main() -> int:
    parser = argparse.ArgumentParser(description="Historical audio-first entry (retired)")
    parser.add_argument("project")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--replan", action="store_true")
    parser.parse_args()
    print(json.dumps({"status":"BLOCKED","code":"LEGACY_VIDEO_ENTRY_RETIRED",
                      "next":"Use account_route.py then make_content.py run --mode STRICT; "
                             "current M5 measures approved narration and cue windows.",
                      "production_ready":False,"publish_authorized":False},ensure_ascii=False))
    return 4


if __name__ == "__main__":
    sys.exit(main())
