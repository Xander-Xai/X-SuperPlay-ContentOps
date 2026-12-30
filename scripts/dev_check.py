#!/usr/bin/env python3
"""Unified developer gate for humans and Claude Code.

Runs before every commit / PR.

Order:
  1. repo_policy_check
  2. repo_secret_hygiene_check
  3. untracked_project_check (read-only: no new experiment dir outside projects/_local/)
  4. subprocess_policy_check
  5. skill_reference_check
  6. check_docs
  7. check_i18n
  8. strategy_sync (strategy/ coverage, docs, 51 unit tests, platform mirror, X account parity)
  9. check_doc_freshness (tracked docs vs git history)
  10. check_branch_registry
  11. check_governance_ledger
  12. test_basic
  13. git diff --check (whitespace)

All must pass. All checks are read-only and deterministic.

Reporting contract: reproducible repository checks are classified apart from
host-specific scans and environment-blocked checks. A skipped host part or an
environment-blocked check is printed as SKIP and is never counted as a pass.

Usage:
  python scripts/dev_check.py          # full check
  python scripts/dev_check.py --quick  # skip repo policy (for speed)
  python scripts/dev_check.py --json   # add a machine-readable summary
"""

import argparse
import json
import sys
import time
from pathlib import Path

from process_utils import hidden_run, python_executable

ROOT = Path(__file__).resolve().parents[1]

# A failing check must be readable, not a UnicodeEncodeError on a Windows console.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass

CHECK_CLASS_REPO = "repo"
CHECK_CLASS_HOST = "host_specific"


def build_checks(quick: bool = False) -> list[dict]:
    """The gate inventory with an explicit classification for every check.

    ``repo`` checks are reproducible against the repository alone. A
    ``host_specific`` check may add a host scan whose absent environment is
    reported as SKIP, never silently promoted to a pass.
    """
    py = python_executable()
    entries: list[tuple[str, list[str], str]] = [
        ("repo_policy", [py, "scripts/check_repo_policy.py"], CHECK_CLASS_REPO),
        ("repo_secrets", [py, "scripts/check_repo_secrets.py"], CHECK_CLASS_REPO),
        ("untracked_projects", [py, "scripts/check_untracked_projects.py"], CHECK_CLASS_REPO),
        ("subprocess_policy", [py, "scripts/check_subprocess_policy.py"], CHECK_CLASS_REPO),
        ("skill_references", [py, "scripts/check_skill_references.py"], CHECK_CLASS_HOST),
        ("docs_check", [py, "scripts/check_docs.py"], CHECK_CLASS_REPO),
        ("i18n_check", [py, "scripts/check_i18n.py"], CHECK_CLASS_REPO),
        ("strategy_sync", [py, "tests/test_strategy_sync.py"], CHECK_CLASS_REPO),
        # Doc drift is invisible to every other check: a status table can describe
        # last month's code and still be valid Markdown with no broken link.
        ("doc_freshness", [py, "scripts/check_doc_freshness.py"], CHECK_CLASS_REPO),
        # Both ran only in CI before; a local gate that skips them lets a stale
        # registry or ledger reach a push. Offline and read-only.
        ("branch_registry", [py, "scripts/check_branch_registry.py"], CHECK_CLASS_REPO),
        ("governance_ledger", [py, "scripts/check_governance_ledger.py"], CHECK_CLASS_REPO),
        ("basic_tests", [py, "scripts/test_basic.py"], CHECK_CLASS_REPO),
        ("whitespace", ["git", "diff", "--check"], CHECK_CLASS_REPO),
    ]
    return [
        {"name": name, "cmd": cmd, "classification": classification}
        for name, cmd, classification in entries
        if not (quick and name == "repo_policy")
    ]


def _marker_lines(text: str, marker: str) -> list[str]:
    details = []
    for line in (text or "").splitlines():
        stripped = line.strip()
        if stripped.upper().startswith(marker):
            details.append(stripped[len(marker):].strip() or marker.strip("[]"))
    return details


def build_result(
    name: str,
    classification: str,
    returncode: int,
    stdout: str = "",
    stderr: str = "",
    duration_seconds: float = 0.0,
) -> dict:
    combined = (stdout or "") + "\n" + (stderr or "")
    skipped_parts = _marker_lines(combined, "[SKIP]")
    environment_blocked = _marker_lines(combined, "[ENVIRONMENT_BLOCKED]")
    if returncode != 0:
        status = "FAIL"
    elif environment_blocked:
        status = "SKIP"
    else:
        status = "PASS"
    return {
        "name": name,
        "classification": classification,
        "status": status,
        "returncode": returncode,
        "environment_blocked": bool(environment_blocked),
        "skipped_parts": skipped_parts,
        "executed": status != "SKIP",
        "duration_seconds": round(max(0.0, float(duration_seconds or 0.0)), 4),
    }


def summarize_results(results: list[dict]) -> dict:
    passed = sum(1 for row in results if row["status"] == "PASS")
    failed = sum(1 for row in results if row["status"] == "FAIL")
    skipped = sum(1 for row in results if row["status"] == "SKIP")
    return {
        "total": len(results),
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "executed": passed + failed,
        "with_skipped_parts": sum(
            1 for row in results
            if row["status"] == "PASS" and row.get("skipped_parts")
        ),
        "total_duration_seconds": round(sum(
            float(row.get("duration_seconds") or 0.0) for row in results
        ), 4),
    }


def render_result_line(result: dict) -> str:
    status = result["status"]
    duration = float(result.get("duration_seconds") or 0.0)
    line = (f"[{status}] {result['name']} ({result['classification']}) "
            f"{duration:.2f}s")
    if result.get("skipped_parts"):
        line += " [SKIP " + "; ".join(result["skipped_parts"]) + "]"
    if status == "SKIP":
        line += " — environment-blocked, not counted as a pass"
    return line


def render_results(results: list[dict], summary: dict | None = None) -> str:
    if summary is None:
        summary = summarize_results(results)
    lines = [render_result_line(row) for row in results]
    if summary["failed"]:
        lines.append(
            f"SOME CHECKS FAILED ({summary['failed']} of {summary['total']}; "
            f"{summary['passed']} passed, {summary['failed']} failed, "
            f"{summary['skipped']} environment-blocked skipped, "
            f"{summary['with_skipped_parts']} with SKIPPED host parts; "
            f"{summary['executed']}/{summary['total']} executed)"
        )
    elif summary["skipped"]:
        lines.append(
            f"REPO CHECKS PASSED; {summary['skipped']} environment-blocked/host-specific "
            f"check(s) SKIPPED and not counted as passes "
            f"({summary['passed']} passed, 0 failed, "
            f"{summary['executed']}/{summary['total']} executed)"
        )
    elif summary["with_skipped_parts"]:
        lines.append(
            f"REPO CHECKS PASSED ({summary['passed']} passed, 0 failed, "
            f"0 skipped; {summary['executed']}/{summary['total']} checks executed, "
            f"{summary['with_skipped_parts']} host/environment-blocked sub-check(s) "
            f"SKIPPED and not counted as passes)"
        )
    else:
        lines.append(
            f"ALL CHECKS PASSED ({summary['passed']} passed, 0 failed, "
            f"0 skipped; {summary['executed']}/{summary['total']} executed)"
        )
    lines.append(f"Total duration: {summary['total_duration_seconds']:.2f}s")
    return "\n".join(lines)


def run_check(check: dict) -> dict:
    name = check["name"]
    print(f"\n=== {name} ===")
    started = time.perf_counter()
    r = hidden_run(check["cmd"], cwd=str(ROOT), timeout=300)
    duration = max(0.0, time.perf_counter() - started)
    if r.stdout:
        print(r.stdout[:2000])
    if r.returncode != 0 and r.stderr:
        print(r.stderr[:1000])
    result = build_result(
        name, check["classification"], r.returncode,
        stdout=r.stdout, stderr=r.stderr, duration_seconds=duration,
    )
    print(render_result_line(result))
    return result


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Unified developer gate")
    p.add_argument("--quick", action="store_true", help="Skip repo policy check")
    p.add_argument("--json", action="store_true", help="Print machine-readable summary")
    args = p.parse_args(argv)

    started = time.perf_counter()
    results = [run_check(check) for check in build_checks(quick=args.quick)]
    total_duration = round(max(0.0, time.perf_counter() - started), 4)

    print("\n" + "=" * 50)
    summary = summarize_results(results)
    summary["total_duration_seconds"] = total_duration
    print(render_results(results, summary=summary))
    if args.json:
        print(json.dumps({"summary": summary, "results": results},
                         ensure_ascii=False, indent=2))
    return 1 if summary["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
