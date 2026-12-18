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
import os
import tempfile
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


def _install_new(path: Path, body: str) -> None:
    """Write the complete file before making it visible and never overwrite an existing file."""
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".bundle-prep-", delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(body.encode("utf-8"))
            handle.flush()
            os.fsync(handle.fileno())
        except Exception:
            handle.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        # The temporary inode is in the same directory. Creating its second link
        # is an atomic, exclusive install; another process may win, never merge.
        os.link(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _create(args: argparse.Namespace, root: Path) -> int:
    project = _resolve(root, args.project).resolve()
    projects = (root / "projects").resolve()
    if projects not in project.parents:
        print("REFUSED draft project must be under the selected root/projects", file=sys.stderr)
        return EXIT_REFUSED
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
        bundle = build_bundle_draft(spec, created_at=args.created_at or _now())
    except DraftError as exc:
        print(json.dumps({"ok": False, "state": "BLOCKED", "error": exc.code,
                          "detail": exc.detail}, ensure_ascii=True, indent=2))
        return EXIT_REFUSED

    packet = project / "bundle-review.md"
    try:
        project.mkdir(parents=True, exist_ok=True)
        if packet.exists() or packet.is_symlink():
            raise FileExistsError("a review scaffold already exists")
        _install_new(dest, json.dumps(bundle, ensure_ascii=False, indent=2) + "\n")
        _install_new(packet, draft_review_markdown(bundle, topic=str(spec.get("topic") or "")))
    except OSError as exc:
        print(f"REFUSED unable to create draft without overwriting local data: {exc}", file=sys.stderr)
        return EXIT_REFUSED

    if args.json:
        print(json.dumps(bundle, ensure_ascii=True, indent=2))
    else:
        print(f"bundle    {bundle['bundle_id']}  [{bundle['status']}]")
        print(f"written   {dest}")
        print(f"packet    {packet}")
        print("next      supply claim/evidence bindings and use bundle_draft.py review for a human decision")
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
    structure_and_status = validate_bundle(document)
    status = str(document.get("status") or "")
    if status != "approved":
        next_action = "approve_bundle (human): not consumable until a person approves it"
    elif structure_and_status:
        next_action = "fix_bundle: approved but structurally invalid"
    else:
        next_action = "read live bundle evidence and verify the named review before a formal handoff"

    result = {
        "bundle_id": document.get("bundle_id"),
        "status": status,
        "structural_ok": not structural,
        "structural_failures": structural,
        "consumable": False,
        "approval_check": "FORMAL_HANDOFF_REQUIRED",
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


def _review(args: argparse.Namespace, root: Path) -> int:
    """Render the live review view; no receipt or approval is written."""
    from contentops.content_kernel.review_evidence import markdown, project_document

    project = _resolve(root, args.project).resolve()
    bundle = Path(args.bundle) if args.bundle else Path("bundle.json")
    if not bundle.is_absolute():
        bundle = project / bundle
    bundle = bundle.resolve()
    try:
        if project not in bundle.parents and root.resolve() not in bundle.parents:
            raise ValueError("Bundle must be inside the project or repository")
        view = project_document(project, load_bundle(bundle))
    except (BundleError, OSError, ValueError, TypeError, KeyError) as exc:
        print(f"REFUSED REVIEW_EVIDENCE_INVALID: {exc}", file=sys.stderr)
        return EXIT_REFUSED
    print(json.dumps(view, ensure_ascii=False, indent=2) if args.json else markdown(view))
    return EXIT_OK


def _contract(args: argparse.Namespace, root: Path) -> int:
    """Compare the public projection to a separately obtained authoritative template."""
    from contentops.content_kernel.draft import TEMPLATE_KEYS

    try:
        import yaml
    except ImportError:
        print("REFUSED PyYAML is needed to compare a YAML template", file=sys.stderr)
        return EXIT_REFUSED
    try:
        body = Path(args.strategy_template).read_bytes()
        authority = yaml.safe_load(body)
        fixture = json.loads((root / "tests/fixtures/content_bundle_strategy_template_v1.json")
                             .read_text(encoding="utf-8"))
        fixture.pop("_provenance", None)
        differences = []

        def compare(expected, actual, location="Bundle"):
            if isinstance(expected, dict):
                if not isinstance(actual, dict) or set(actual) != set(expected):
                    differences.append(location)
                    return
                for key in expected:
                    compare(expected[key], actual[key], location + "." + key)
            elif isinstance(expected, list) and expected and isinstance(expected[0], dict):
                if not isinstance(actual, list) or not actual:
                    differences.append(location)
                else:
                    compare(expected[0], actual[0], location + "[]")

        if not isinstance(authority, dict) or set(authority) != set(TEMPLATE_KEYS):
            differences.append("top-level business keys")
        else:
            compare(authority, fixture)
            for key in ("record_type", "schema_version", "invariants"):
                if authority.get(key) != fixture.get(key):
                    differences.append(key + " values")
        print(json.dumps({"matches": not differences, "business_keys": len(TEMPLATE_KEYS),
                          "differences": differences, "approval": False}))
        return EXIT_OK if not differences else EXIT_STRUCTURAL
    except (yaml.YAMLError, OSError, ValueError, TypeError) as exc:
        print(f"REFUSED authoritative template could not be read: {exc}", file=sys.stderr)
        return EXIT_REFUSED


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

    contract = sub.add_parser("contract", help="compare to the authorized Strategy template copy")
    contract.add_argument("--strategy-template", required=True)
    contract.add_argument("--root")
    review = sub.add_parser("review", help="display verified stories, evidence and rights; read-only")
    review.add_argument("--project", required=True)
    review.add_argument("--bundle")
    review.add_argument("--root")
    review.add_argument("--json", action="store_true")
    check = sub.add_parser("check", help="structurally check an existing bundle.json (draft-aware)")
    check.add_argument("--project", required=True)
    check.add_argument("--root", help="repository root (defaults to this checkout)")
    check.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else ROOT
    return {"create": _create, "check": _check, "review": _review, "contract": _contract}[args.command](args, root)


if __name__ == "__main__":
    sys.exit(main())
