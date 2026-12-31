#!/usr/bin/env python3
"""Derive or record the unified Evidence/Rights ledger for one project (#550 T7).

Read-only by default:

    python scripts/evidence_rights_ledger.py show  --project projects/<slug> [--json]
    python scripts/evidence_rights_ledger.py check --project projects/<slug> [--json]

``--write`` records the derivation as ``receipts/evidence-rights-ledger.json``
(``contentops.evidence-rights-ledger/v1``); it still never approves a video and
never publishes. Exit codes: 0 ok, 1 problems, 4 bad project / blocked.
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

from contentops.evidence.rights_ledger import SCHEMA, build_evidence_rights  # noqa: E402
from contentops.paths import trusted_project_root  # noqa: E402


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
    parser.add_argument("command", choices=("show", "check"))
    parser.add_argument("--project", required=True)
    parser.add_argument("--write", action="store_true",
                        help="record receipts/evidence-rights-ledger.json")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        project = _project(args.project)
        ledger = build_evidence_rights(project, root=ROOT)
    except (ValueError, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)
              if args.json else str(exc))
        return 4
    written = None
    if args.write:
        receipt = project / "receipts" / "evidence-rights-ledger.json"
        receipt.parent.mkdir(parents=True, exist_ok=True)
        payload = dict(ledger)
        payload["recorded_by"] = "scripts/evidence_rights_ledger.py"
        receipt.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8", newline="\n")
        written = receipt.relative_to(ROOT).as_posix() if receipt.is_relative_to(ROOT) else receipt.name
    if args.json:
        out = dict(ledger)
        if written:
            out["written"] = written
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        summary = ledger["summary"]
        print(f"project   {ledger['project']}")
        print(f"schema    {SCHEMA}")
        print(f"assets    {summary['assets']} (evidence-capable {summary['evidence_capable_assets']}, "
              f"generated {summary['generated_assets']}, simulated {summary['simulated_recording_assets']})")
        print(f"claims    {summary['claims']} (disclosure-only {summary['disclosure_only_claims']})")
        print(f"result    {'OK' if ledger['ok'] else 'PROBLEMS (' + str(summary['problems']) + ')'}")
        for problem in ledger["problems"][:20]:
            print(f"  - {problem}")
        if written:
            print(f"written   {written}")
    return 0 if ledger["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
