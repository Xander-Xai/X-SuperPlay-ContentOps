#!/usr/bin/env python3
"""Generate or validate ``script/material-needs.json`` (#550 T7).

The two real video account DNAs require a material plan before the asset
stage runs; this command derives a first plan from the authored beats and
the capture plan, or checks an existing one. It never acquires media.

    python scripts/material_needs.py generate --project projects/<slug> [--write] [--force] [--json]
    python scripts/material_needs.py check    --project projects/<slug> [--json]

Exit codes: 0 generated/valid (or written), 1 invalid or existing plan
refused, 4 bad project or no beats.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
for _candidate in (ROOT / "src", ROOT / "scripts"):
    if str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

from contentops.paths import trusted_project_root  # noqa: E402
from contentops.workflow import material_needs as needs  # noqa: E402


def _project(value: str) -> Path:
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = ROOT / candidate
    candidate = candidate.resolve()
    if not candidate.is_dir():
        raise ValueError(f"PROJECT_MISSING: {value} is not a directory")
    if trusted_project_root(candidate, ROOT) is None:
        raise ValueError("PROJECT_OUTSIDE_REPO: project must be inside this repository")
    return candidate


def main(argv: Optional[Sequence[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("generate", "check"))
    parser.add_argument("--project", required=True)
    parser.add_argument("--write", action="store_true",
                        help="write script/material-needs.json (default: dry-run)")
    parser.add_argument("--force", action="store_true",
                        help="replace an existing different material-needs.json")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        project = _project(args.project)
        if args.command == "generate":
            document = needs.generate(project)
            result: dict = {"ok": True, "document": document}
            if args.write:
                result["write"] = needs.write_plan(project, document, force=args.force)
        else:
            path = project / needs.MATERIAL_NEEDS_REL
            if not path.is_file():
                raise ValueError("MATERIAL_NEEDS_MISSING: script/material-needs.json does not exist")
            document = json.loads(path.read_text(encoding="utf-8"))
            problems = needs.validate_plan(document)
            result = {"ok": not problems, "problems": problems,
                      "beats": len(document.get("beats") or [])}
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)
              if args.json else str(exc))
        return 4 if "no script" in str(exc).lower() or "PROJECT" in str(exc) else 1
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        if args.command == "generate":
            doc = result["document"]
            counts = {need: sum(1 for b in doc["beats"] if b["material_need"] == need)
                      for need in needs.NEEDS}
            print(f"project   {project.name}")
            print(f"source    {doc['source']} ({len(doc['beats'])} beats)")
            print("needs     " + ", ".join(f"{key}={value}" for key, value in counts.items()))
            write = result.get("write")
            if write:
                print(f"write     {write['state']} {write['path']}")
            else:
                print("write     dry-run (pass --write to record script/material-needs.json)")
        else:
            print(f"project   {project.name}")
            print(f"result    {'OK' if result['ok'] else 'INVALID'} ({result.get('beats', 0)} beats)")
            for problem in result.get("problems") or []:
                print(f"  - {problem}")
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
