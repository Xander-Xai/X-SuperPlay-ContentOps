#!/usr/bin/env python3
"""Unified developer gate for humans and Claude Code.

Runs before every commit / PR.

Order:
  1. repo_policy_check
  2. untracked_project_check (read-only: no new experiment dir outside projects/_local/)
  3. subprocess_policy_check
  4. skill_reference_check
  5. check_docs
  6. check_i18n
  7. check_doc_freshness (tracked docs vs git history)
  8. check_branch_registry
  9. check_governance_ledger
  10. test_basic
  11. git diff --check (whitespace)

All must pass. All checks are read-only and deterministic.

Usage:
  python scripts/dev_check.py          # full check
  python scripts/dev_check.py --quick  # skip repo policy (for speed)
"""

import argparse
import sys
from pathlib import Path

from process_utils import hidden_run, python_executable

ROOT = Path(__file__).resolve().parents[1]

# A failing check must be readable, not a UnicodeEncodeError on a Windows console.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass


def run_check(name: str, cmd: list[str]) -> bool:
    print(f"\n=== {name} ===")
    r = hidden_run(cmd, cwd=str(ROOT), timeout=300)
    if r.stdout:
        print(r.stdout[:2000])
    if r.returncode != 0 and r.stderr:
        print(r.stderr[:1000])
    ok = r.returncode == 0
    print(f"[{'PASS' if ok else 'FAIL'}] {name}")
    return ok


def main():
    p = argparse.ArgumentParser(description="Unified developer gate")
    p.add_argument("--quick", action="store_true", help="Skip repo policy check")
    args = p.parse_args()

    py = python_executable()
    checks = [
        ("repo_policy", [py, "scripts/check_repo_policy.py"]) if not args.quick else None,
        ("untracked_projects", [py, "scripts/check_untracked_projects.py"]),
        ("subprocess_policy", [py, "scripts/check_subprocess_policy.py"]),
        ("skill_references", [py, "scripts/check_skill_references.py"]),
        ("docs_check",  [py, "scripts/check_docs.py"]),
        # One current X standard: no legacy quota may reappear on an active surface.
        ("x_standard", [py, "scripts/check_x_standard.py"]),
        ("i18n_check",  [py, "scripts/check_i18n.py"]),
        # Doc drift is invisible to every other check: a status table can describe
        # last month's code and still be valid Markdown with no broken link.
        ("doc_freshness", [py, "scripts/check_doc_freshness.py"]),
        # Both ran only in CI before; a local gate that skips them lets a stale
        # registry or ledger reach a push. Offline and read-only.
        ("branch_registry", [py, "scripts/check_branch_registry.py"]),
        ("governance_ledger", [py, "scripts/check_governance_ledger.py"]),
        ("basic_tests", [py, "scripts/test_basic.py"]),
        ("whitespace",  ["git", "diff", "--check"]),
    ]

    results = []
    for entry in checks:
        if entry is None:
            continue
        name, cmd = entry
        results.append(run_check(name, cmd))

    print("\n" + "=" * 50)
    if all(results):
        print("ALL CHECKS PASSED")
        return 0
    else:
        print(f"SOME CHECKS FAILED ({sum(1 for r in results if not r)} of {len(results)})")
        return 1


if __name__ == "__main__":
    sys.exit(main())
