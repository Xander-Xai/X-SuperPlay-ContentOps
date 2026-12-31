#!/usr/bin/env python3
"""Run or record the pre-publication compliance gate (#550 T8).

    python scripts/compliance_check.py --project projects/<slug> [--write] [--json]

Six independent steps (script, narration, visuals, subtitles, comments,
publish settings) + platform wordlist scan + AI-content label. A failing step
hard-blocks delivery. ``--write`` records ``receipts/compliance-gate.json``.
Exit codes: 0 PASS, 1 FAIL, 4 bad project.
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

from contentops.compliance import gate  # noqa: E402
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
    parser.add_argument("--project", required=True)
    parser.add_argument("--write", action="store_true",
                        help="record receipts/compliance-gate.json")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        project = _project(args.project)
        report = gate.evaluate(project, root=ROOT)
    except (ValueError, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)
              if args.json else str(exc))
        return 4
    written = None
    if args.write:
        written = gate.write_receipt(project, report)
    if args.json:
        out = dict(report)
        if written is not None:
            out["written"] = written.relative_to(project).as_posix()
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(f"project  {report['project']}")
        print(f"state    {report['state']} (scoped={gate.compliance_scope(project)})")
        for step in report["steps"]:
            print(f"  [{'PASS' if step['ok'] else 'FAIL'}] {step['step']}")
            for blocker in step["blockers"][:6]:
                print(f"      - {blocker}")
        print(f"wordlist {report['wordlist'].get('status')} "
              f"(placeholders={report['wordlist'].get('placeholders')})")
        if written is not None:
            print(f"written  {written.relative_to(project).as_posix()}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
