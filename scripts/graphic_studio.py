#!/usr/bin/env python3
"""The unified graphic Studio's read-only status surface.

It composes the existing GRAPHIC_TEXT chain into one answer: what exists, what is
missing, and the one next command. It never approves content, publishes, calls a
provider or writes a receipt.

Usage
-----
    python scripts/graphic_studio.py status --project projects/issue208-graphic-draft
    python scripts/graphic_studio.py status --project projects/issue208-graphic-draft --json

Exit codes: 0 ok, 1 refused (missing inputs), 2 misuse.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.workflow import graphic_studio  # noqa: E402
import console_io  # noqa: E402

EXIT_OK, EXIT_REFUSED, EXIT_MISUSE = 0, 1, 2


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("status",))
    parser.add_argument("--project", required=True,
                        help="graphic project directory under projects/<slug>")
    parser.add_argument("--root", help="repository root (defaults to this checkout)")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def _print_status(state: dict) -> None:
    print(f"Graphic Studio  {state['project']}  (account {state['account']})")
    steps = state["steps"]
    bundle = steps["bundle"]
    print("  bundle      : " + ("none" if not bundle
                                else f"{bundle.get('bundle_id')} [{bundle.get('status')}]"))
    print("  handoff     : " + ("yes" if steps["handoff"] else "no"))
    print("  graphic in  : " + ("yes" if steps["graphic_input"] else "no"))
    print("  copy review : " + str(steps["copy_review"]))
    print("  package     : " + ("yes" if steps["package"] else "no"))
    print("  preview     : " + ("yes" if steps["preview"] else "no"))
    open_stages = [s["id"] for s in steps["workflow"] if s["status"] != "approved"]
    print("  workflow    : " + ("not started" if not steps["workflow"]
                                else f"{len(open_stages)} open stage(s)"))
    print("  packs       : " + (", ".join(steps["packs"]) if steps["packs"] else "none"))
    if steps.get("native"):
        print("  native      : " + str(steps["native"].get("platform") or "-")
              + " [" + str(steps["native"].get("status") or "UNKNOWN") + "]")
    action = state["next_action"]
    print(f"\n  next        : {action['action']} — {action['why']}")
    if action.get("command"):
        print(f"  command     : {action['command']}")
    if action.get("missing_inputs"):
        print(f"  missing     : {', '.join(action['missing_inputs'])}")


def main(argv: Optional[List[str]] = None) -> int:
    console_io.configure_stdio()
    parser = _parser()
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else ROOT
    project = Path(args.project)
    if not project.is_absolute():
        project = root / project
    try:
        state = graphic_studio.status(root, project)
    except Exception as exc:  # noqa: BLE001 - a CLI reports, it does not hide
        print(f"ERROR {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_MISUSE
    if args.json:
        console_io.emit_json(state, indent=2)
    else:
        _print_status(state)
    blocked = bool(state["next_action"].get("missing_inputs"))
    return EXIT_REFUSED if blocked else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
