#!/usr/bin/env python3
"""Check (or record) the simulated-recording chain for one project (#550 T7).

    python scripts/simulated_recording.py check --project projects/<slug> [--write] [--json]

The chain is capture plan -> asset manifest -> claims. Simulated material may
travel the formal chain only while every hop says it is simulated and never a
real capture; it stays ``evidence_capable: false`` and the report always says
``real_recording: false``. Exit codes: 0 ok, 1 problems, 4 bad project.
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

from contentops.media import simulated_recording as simulated  # noqa: E402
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
    parser.add_argument("command", choices=("check",))
    parser.add_argument("--project", required=True)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        project = _project(args.project)
        report = simulated.check_chain(project, root=ROOT)
    except (ValueError, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)
              if args.json else str(exc))
        return 4
    written = None
    if args.write:
        written = simulated.write_receipt(project, report)
    if args.json:
        out = dict(report)
        if written is not None:
            out["written"] = written.relative_to(project).as_posix()
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(f"project     {report['project']}")
        print(f"result      {'OK' if report['ok'] else 'PROBLEMS'}")
        print(f"simulated   {len(report['simulated_assets'])} asset(s), "
              f"{len(report['disclosure_claims'])} disclosure claim(s)")
        print(f"real        real_recording={report['real_recording']} "
              f"production_ready={report['production_ready']}")
        for problem in report["problems"]:
            print(f"  - {problem}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
