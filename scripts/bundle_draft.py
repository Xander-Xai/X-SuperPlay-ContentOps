#!/usr/bin/env python3
"""Prepare a draft Strategy Content Bundle from an operator-supplied research spec.

A GRAPHIC_TEXT (or VIDEO) project starts from an approved Bundle. This is the
ContentOps step that turns a topic + account + public sources into a *draft*
Bundle of the Strategy template's exact shape, plus a review packet a person can
read. It never approves, never fetches, never publishes: approval stays a human
action and the handoff still refuses anything not ``approved``.

Usage
-----
    python scripts/bundle_draft.py create --project projects/my-graphic --spec research.json
    python scripts/bundle_draft.py check  --project projects/my-graphic

Exit codes: 0 ok, 1 structural problems, 2 misuse, 4 refused (missing/existing bundle).
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Optional

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.content_kernel import (  # noqa: E402
    BundleError,
    DraftError,
    build_bundle_draft,
    draft_review_markdown,
    load_bundle,
    validate_bundle,
)

EXIT_OK, EXIT_STRUCTURAL, EXIT_MISUSE, EXIT_REFUSED = 0, 1, 2, 4
DRAFT_STATUS = "draft"


def _now() -> str:
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


def _resolve(root: Path, project: str) -> Path:
    path = Path(project)
    return path if path.is_absolute() else root / path


def _create(args: argparse.Namespace, root: Path) -> int:
    project = _resolve(root, args.project)
    spec_path = Path(args.spec)
    if not spec_path.is_file():
        print(f"REFUSED spec not found: {spec_path}", file=sys.stderr)
        return EXIT_REFUSED
    try:
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"REFUSED spec is not valid JSON: {exc}", file=sys.stderr)
        return EXIT_REFUSED

    dest = project / "bundle.json"
    if dest.exists():
        print(f"REFUSED {dest} already exists; a human removes or edits an existing draft",
              file=sys.stderr)
        return EXIT_REFUSED

    try:
        bundle = build_bundle_draft(spec, created_at=args.created_at or _now(), repo_root=root)
    except DraftError as exc:
        print(json.dumps({"ok": False, "state": "BLOCKED", "error": exc.code,
                          "detail": exc.detail}, ensure_ascii=True, indent=2))
        return EXIT_REFUSED

    project.mkdir(parents=True, exist_ok=True)
    try:
        with dest.open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(bundle, ensure_ascii=False, indent=2) + "\n")
    except FileExistsError:
        return EXIT_REFUSED
    packet = project / "bundle-review.md"
    packet.write_text(draft_review_markdown(bundle, topic=str(spec.get("topic") or "")),
                      encoding="utf-8")

    if args.json:
        print(json.dumps(bundle, ensure_ascii=True, indent=2))
    else:
        print(f"bundle    {bundle['bundle_id']}  [{bundle['status']}]")
        print(f"written   {dest}")
        print(f"packet    {packet}")
        print("next      approve_bundle — a human reviews the packet and every source, "
              "then sets status to 'approved' in the Strategy review record")
        print("note      a draft is refused by the handoff and the Studio until approved")
    return EXIT_OK


def _check(args: argparse.Namespace, root: Path) -> int:
    project = _resolve(root, args.project)
    bundle_path = project / "bundle.json"
    try:
        document = load_bundle(bundle_path)
    except BundleError as exc:
        print(json.dumps({"ok": False, "state": "MISSING", "error": exc.code,
                          "detail": exc.detail}, ensure_ascii=True, indent=2))
        return EXIT_REFUSED

    structural = validate_bundle(document, require_approved=False)
    consumable = validate_bundle(document)  # default: approved + valid
    status = str(document.get("status") or "")
    if structural:
        next_action = "fix_bundle: structurally invalid"
    elif status != "approved":
        next_action = "approve_bundle (human): not consumable until a person approves it"
    elif consumable:
        next_action = "fix_bundle: approved but structurally invalid"
    else:
        next_action = "bundle_handoff: approved and structurally valid"

    result = {
        "bundle_id": document.get("bundle_id"),
        "status": status,
        "structural_ok": not structural,
        "structural_failures": structural,
        "consumable": not consumable,
        "next_action": next_action,
    }
    if args.json:
        print(json.dumps(result, ensure_ascii=True, indent=2))
    else:
        print(f"bundle      {result['bundle_id']}  [{status}]")
        print(f"structural  {'OK' if not structural else 'FAIL'}")
        for failure in structural:
            print(f"  FAIL {failure}")
        print(f"consumable  {result['consumable']}")
        print(f"next        {next_action}")
    return EXIT_OK if not structural else EXIT_STRUCTURAL


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    create = sub.add_parser("create", help="build a draft bundle.json from a research spec")
    create.add_argument("--project", required=True, help="project directory under projects/<slug>")
    create.add_argument("--spec", required=True, help="research spec JSON")
    create.add_argument("--created-at", default=None, help="override the created_at timestamp")
    create.add_argument("--root", help="repository root (defaults to this checkout)")
    create.add_argument("--json", action="store_true")

    check = sub.add_parser("check", help="structurally check an existing bundle.json (draft-aware)")
    check.add_argument("--project", required=True)
    check.add_argument("--root", help="repository root (defaults to this checkout)")
    check.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else ROOT
    return _create(args, root) if args.command == "create" else _check(args, root)


if __name__ == "__main__":
    sys.exit(main())
