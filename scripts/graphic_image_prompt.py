#!/usr/bin/env python3
"""Show the chosen image channel and, for the manual route, the prompt pack.

    python scripts/graphic_image_prompt.py projects/<slug>
    python scripts/graphic_image_prompt.py projects/<slug> --json

Reads only ``graphic-input.json``. It never calls a provider, never spends quota
and never writes an image. The channel is chosen once per project; the batch
does not ask per picture.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.graphic import images  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project", help="project directory (projects/<slug>)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    project = Path(args.project)
    if not project.is_absolute():
        project = ROOT / project
    try:
        result = images.plan(project)
    except images.ImagePlanError as exc:
        print(f"BLOCKED: {exc.code}: {exc.detail}", file=sys.stderr)
        return 4

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    print(f"channel   {result['channel']}")
    print(f"status    {result['channel_status'].get('note', '')}")
    print(f"declared  {result['declared_images']} image(s), "
          f"{result['image_plan_items']} planned")
    for prompt in result["prompts"]:
        print("\n--- " + prompt["id"] + " ---")
        print(prompt["prompt"])
    if not result["acknowledged"]:
        print("\nBLOCKED: record image_channel in graphic-input.json "
              "(minimax|codex|chatgpt_manual|programmatic|existing)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
