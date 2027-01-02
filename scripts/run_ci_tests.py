#!/usr/bin/env python3
"""Offline, deterministic parallel runner for the CI test suites.

Every ``tests/test_*.py`` suite is enumerated in
``config/ci/test-suites.json`` (mode ``standalone`` or ``pytest``; suites that
mutate shared repository state are marked ``serial`` and run one at a time
after the bounded parallel batch). Child processes go through
``process_utils.hidden_run`` -- never a direct process-spawning call and
never a shell invocation.

Reporting is honest: a suite that exits 0 after skipping every test is reported
as ``SKIP``, never as ``PASS``; a run where zero suites executed fails; any
failing suite fails the whole run and its full stdout/stderr is printed (or
included in ``--json``).

Usage:
  python scripts/run_ci_tests.py --verify-coverage            # coverage check only
  python scripts/run_ci_tests.py --verify-coverage --workers 4  # verify, then run
  python scripts/run_ci_tests.py --workers 4                  # run all suites
  python scripts/run_ci_tests.py --only test_basic.py --json  # one suite, JSON
  python scripts/run_ci_tests.py --list                       # list manifest suites

Exit codes: 0 all selected suites passed (and at least one executed); 1 any
failing suite, zero executed suites, a coverage/manifest error or an invalid
argument; 2 argument parser error.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from process_utils import hidden_run, python_executable  # noqa: E402

ROOT = HERE.parent
DEFAULT_MANIFEST = ROOT / "config" / "ci" / "test-suites.json"
DEFAULT_TESTS_DIR = ROOT / "tests"
ISOLATED_PYTEST_CONFIG = ROOT / "config" / "ci" / "pytest-isolated.ini"
DEFAULT_WORKERS = 4
DEFAULT_TIMEOUT_SECONDS = 900

MANIFEST_SCHEMA = "contentops.ci-test-suites/v1"
RUN_SCHEMA = "contentops.ci-test-run/v1"
VALID_MODES = ("standalone", "pytest")
SUITE_FILE_RE = re.compile(r"^test_[A-Za-z0-9_]+\.py$")

_HARNESS_ALL_PASSED = re.compile(
    r"^All (\d+) .*?tests passed \((\d+)/(\d+) executed, 0 skipped\)\.?$")
_HARNESS_PARTIAL = re.compile(
    r"^(\d+) passed, (\d+) skipped, 0 failed \((\d+) of (\d+) executed\)\.?$")
_HARNESS_NOT_RUN = re.compile(r"^NOT_RUN:\s*0 executed")
_HARNESS_FAILED_COUNTS = re.compile(
    r"\((\d+) passed, (\d+) skipped, (\d+) of (\d+) executed\)")
_HARNESS_FAILED_EXECUTED = re.compile(r"(\d+) of (\d+) executed")
_SKIP_LINE = re.compile(r"(?i)^\s*(?:\[\s*skip(?:ped)?\s*\]|skip\b)")
_OK_LINE = re.compile(r"(?i)^\s*(?:\[\s*ok\s*\]|ok\s{2,})")
_BLOCKED_LINE = re.compile(r"(?i)^\s*\[environment_blocked\]")
_PYTEST_PASSED = re.compile(r"(\d+) passed")
_PYTEST_SKIPPED = re.compile(r"(\d+) skipped")
_PYTEST_FAILED = re.compile(r"(\d+) (?:failed|error)")


class ManifestError(ValueError):
    """The CI suite manifest is missing, malformed or inconsistent."""


def _display(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def _resolve(path_text: str, base: Path = ROOT) -> Path:
    path = Path(path_text)
    if path.is_absolute():
        return path
    return base / path


def load_manifest(path: Path) -> dict:
    """Read and validate the suite manifest. Fails closed on any defect."""
    try:
        raw_text = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise ManifestError(f"MANIFEST NOT FOUND: {_display(path)}") from exc
    except OSError as exc:
        raise ManifestError(f"MANIFEST UNREADABLE: {_display(path)}: {exc}") from exc
    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ManifestError(f"MANIFEST INVALID JSON in {_display(path)}: {exc}") from exc
    if not isinstance(data, dict):
        raise ManifestError("MANIFEST ROOT must be a JSON object")
    if data.get("schema") != MANIFEST_SCHEMA:
        raise ManifestError(
            f"MANIFEST SCHEMA MISMATCH: expected {MANIFEST_SCHEMA!r}, "
            f"got {data.get('schema')!r}")
    suites = data.get("suites")
    if not isinstance(suites, list) or not suites:
        raise ManifestError("MANIFEST MUST LIST AT LEAST ONE SUITE")

    default_timeout = data.get("default_timeout_seconds", DEFAULT_TIMEOUT_SECONDS)
    if (not isinstance(default_timeout, (int, float))
            or isinstance(default_timeout, bool) or default_timeout <= 0):
        raise ManifestError("MANIFEST default_timeout_seconds must be a positive number")

    entries: list[dict] = []
    seen: set[str] = set()
    for index, raw in enumerate(suites):
        if not isinstance(raw, dict):
            raise ManifestError(f"MANIFEST ENTRY {index} must be an object")
        file_name = raw.get("file")
        if not isinstance(file_name, str) or not SUITE_FILE_RE.match(file_name):
            raise ManifestError(
                f"MANIFEST ENTRY {index} has an invalid suite file: {file_name!r}")
        if file_name in seen:
            raise ManifestError(f"MANIFEST DUPLICATE SUITE: {file_name}")
        seen.add(file_name)
        mode = raw.get("mode")
        if mode not in VALID_MODES:
            raise ManifestError(
                f"MANIFEST ENTRY {file_name} has an invalid mode: {mode!r} "
                f"(expected one of {', '.join(VALID_MODES)})")
        serial = raw.get("serial", False)
        if not isinstance(serial, bool):
            raise ManifestError(
                f"MANIFEST ENTRY {file_name}: serial must be true or false")
        timeout = raw.get("timeout_seconds", default_timeout)
        if (not isinstance(timeout, (int, float))
                or isinstance(timeout, bool) or timeout <= 0):
            raise ManifestError(
                f"MANIFEST ENTRY {file_name}: timeout_seconds must be positive")
        entries.append({
            "file": file_name,
            "mode": mode,
            "serial": serial,
            "timeout_seconds": float(timeout),
        })

    tests_dir = data.get("tests_dir", "tests")
    if not isinstance(tests_dir, str) or not tests_dir:
        raise ManifestError("MANIFEST tests_dir must be a non-empty string")
    return {"tests_dir": tests_dir, "entries": entries}


def verify_coverage(manifest: dict, tests_dir: Path, manifest_path: Path) -> list[str]:
    """Fail closed unless every tests/test_*.py is enumerated and none is stale."""
    manifest_label = _display(manifest_path)
    tests_label = _display(tests_dir)
    errors: list[str] = []
    if not tests_dir.is_dir():
        return [f"TESTS DIR NOT FOUND: {tests_label}"]
    on_disk = sorted(p.name for p in tests_dir.glob("test_*.py"))
    listed = {entry["file"] for entry in manifest["entries"]}
    for name in on_disk:
        if name not in listed:
            errors.append(
                f"TEST SUITE NOT IN MANIFEST: {tests_label}/{name} — add it to "
                f"{manifest_label} or it never runs")
    for name in sorted(listed - set(on_disk)):
        errors.append(
            f"STALE MANIFEST ENTRY: {tests_label}/{name} (not found on disk)")
    return errors


def _pytest_isolation_args(tests_dir: Path, *,
                           basetemp: Path | None = None) -> list[str]:
    """Keep pytest inside the suite directory and away from shared caches.

    Passing an explicit ``-c`` config file makes pytest skip its ancestor
    config search (``pytest.ini``/``pyproject.toml``/...). Without it a suite
    in ``%TEMP%`` walks up through the shared system temp root, where parallel
    runners are creating and deleting sibling ``tmp*`` directories -- the
    observed Windows race (FileNotFoundError on a deleted sibling). The
    explicit ``--rootdir`` and ``--confcutdir`` bound rootdir and conftest
    discovery to the suite directory, and ``-p no:cacheprovider`` avoids
    writing a shared ``.pytest_cache``.

    When ``basetemp`` is provided, ``--basetemp=<dir>`` pins pytest's
    ``tmp_path`` factory inside a suite-private directory so parallel suites
    never create or delete each other's temp entries.
    """
    suite_root = tests_dir.resolve()
    args = [
        f"--rootdir={suite_root}",
        f"--confcutdir={suite_root}",
        "-c", str(ISOLATED_PYTEST_CONFIG),
        "-p", "no:cacheprovider",
    ]
    if basetemp is not None:
        args.append(f"--basetemp={basetemp}")
    return args


def _command_for(entry: dict, suite_path: Path, tests_dir: Path, *,
                 basetemp: Path | None = None) -> list[str]:
    if entry["mode"] == "pytest":
        resolved_suite = suite_path.resolve()
        cmd = [
            python_executable(), "-m", "pytest", "-q",
            *_pytest_isolation_args(tests_dir, basetemp=basetemp),
            str(resolved_suite),
        ]
        # Fail closed: never launch pytest without the explicit rootdir
        # boundary, the isolated config and the disabled cache provider.
        if (not any(arg.startswith("--rootdir=") for arg in cmd)
                or not any(arg.startswith("--confcutdir=") for arg in cmd)
                or "-c" not in cmd
                or "no:cacheprovider" not in cmd):
            raise RuntimeError("pytest isolation flags missing from runner command")
        return cmd
    return [python_executable(), str(suite_path)]


def classify_result(returncode: int, stdout: str, stderr: str, mode: str) -> dict:
    """Classify one suite outcome honestly (PASS / SKIP / FAIL).

    ``SKIP`` requires zero executed tests; a partially skipped but executing
    suite is ``PASS`` with its skipped count recorded separately. A zero
    return code with an unparseable pytest summary fails closed.
    """
    text = (stdout or "") + "\n" + (stderr or "")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    last = lines[-1] if lines else ""
    executed: int | None = None
    passed = 0
    skipped = 0
    failed = 0
    reason = ""

    if mode == "pytest":
        tail = "\n".join(lines[-10:])
        pass_match = _PYTEST_PASSED.search(tail)
        skip_match = _PYTEST_SKIPPED.search(tail)
        fail_match = _PYTEST_FAILED.search(tail)
        passed = int(pass_match.group(1)) if pass_match else 0
        skipped = int(skip_match.group(1)) if skip_match else 0
        failed = int(fail_match.group(1)) if fail_match else 0
        executed = passed + failed
    else:
        match = _HARNESS_ALL_PASSED.match(last)
        if match:
            passed = int(match.group(1))
            executed = int(match.group(2))
            skipped = 0
        else:
            match = _HARNESS_PARTIAL.match(last)
            if match:
                passed = int(match.group(1))
                skipped = int(match.group(2))
                executed = int(match.group(3))
            elif _HARNESS_NOT_RUN.match(last):
                passed, executed, skipped = 0, 0, 1
                reason = "all declared tests skipped (NOT_RUN)"
            else:
                counts = _HARNESS_FAILED_COUNTS.search(last)
                if counts:
                    passed = int(counts.group(1))
                    skipped = int(counts.group(2))
                    executed = int(counts.group(3))
                else:
                    exec_match = _HARNESS_FAILED_EXECUTED.search(last)
                    if exec_match:
                        executed = int(exec_match.group(1))

    if (mode == "pytest" and returncode == 5 and passed == 0
            and failed == 0 and skipped > 0):
        return {
            "status": "SKIP", "returncode": returncode,
            "executed": 0, "passed": 0, "skipped": skipped, "failed": 0,
            "reason": "pytest exited 5 with only skipped tests",
        }

    if returncode != 0:
        status = "FAIL"
        reason = reason or f"exit code {returncode}"
        if executed is None:
            executed = 1
        return {
            "status": status, "returncode": returncode,
            "executed": executed, "passed": passed,
            "skipped": skipped, "failed": failed or 1, "reason": reason,
        }

    if mode == "pytest":
        if executed == 0 and skipped > 0:
            return {
                "status": "SKIP", "returncode": returncode,
                "executed": 0, "passed": 0,
                "skipped": skipped, "failed": 0,
                "reason": "pytest reported only skipped tests",
            }
        if executed == 0:
            return {
                "status": "FAIL", "returncode": returncode,
                "executed": 0, "passed": 0, "skipped": skipped, "failed": 1,
                "reason": "could not determine executed pytest tests",
            }
        return {
            "status": "PASS", "returncode": returncode,
            "executed": executed, "passed": passed,
            "skipped": skipped, "failed": 0, "reason": "",
        }

    if last and (_HARNESS_ALL_PASSED.match(last) or _HARNESS_PARTIAL.match(last)):
        return {
            "status": "PASS", "returncode": returncode,
            "executed": executed or 0, "passed": passed,
            "skipped": skipped, "failed": 0, "reason": "",
        }
    if last and _HARNESS_NOT_RUN.match(last):
        return {
            "status": "SKIP", "returncode": returncode,
            "executed": 0, "passed": 0, "skipped": skipped, "failed": 0,
            "reason": "all declared tests skipped (NOT_RUN)",
        }

    # Standard unittest output (``Ran N tests`` ... ``OK (skipped=K)``) is not
    # the shared harness format, but an all-skipped unittest suite must still
    # be reported as SKIP rather than PASS.
    ran_total = None
    for line in reversed(lines[-10:]):
        match = re.match(r"^Ran (\d+) tests? in ", line)
        if match:
            ran_total = int(match.group(1))
            break
    if ran_total is not None:
        unittest_skipped = 0
        for line in reversed(lines[-5:]):
            match = re.match(r"^OK \(skipped=(\d+)\)$", line)
            if match:
                unittest_skipped = int(match.group(1))
                break
        unittest_executed = max(0, ran_total - unittest_skipped)
        if unittest_executed == 0 and unittest_skipped > 0:
            return {
                "status": "SKIP", "returncode": returncode,
                "executed": 0, "passed": 0,
                "skipped": unittest_skipped, "failed": 0,
                "reason": "unittest ran only skipped tests",
            }
        return {
            "status": "PASS", "returncode": returncode,
            "executed": unittest_executed, "passed": unittest_executed,
            "skipped": unittest_skipped, "failed": 0, "reason": "",
        }

    has_skip = any(_SKIP_LINE.match(line) for line in lines)
    has_ok = any(_OK_LINE.match(line) for line in lines)
    has_blocked = any(_BLOCKED_LINE.match(line) for line in lines)
    if (has_skip or has_blocked) and not has_ok:
        return {
            "status": "SKIP", "returncode": returncode,
            "executed": 0, "passed": 0, "skipped": skipped or 1,
            "failed": 0, "reason": "only skip/environment-blocked markers",
        }
    return {
        "status": "PASS", "returncode": returncode,
        "executed": executed if executed is not None else 1,
        "passed": passed or 1, "skipped": skipped, "failed": 0, "reason": "",
    }


def run_suite(entry: dict, tests_dir: Path) -> dict:
    suite_path = tests_dir / entry["file"]
    started = time.perf_counter()
    try:
        if entry["mode"] == "pytest":
            # Suite-private temp dir (short neutral prefix to avoid MAX_PATH
            # and test keyword collisions; resolved to avoid Windows 8.3
            # short-path mismatches like RUNNER~1 vs runneradmin): pytest's
            # --basetemp and child TMP/TEMP/TMPDIR live inside it (#581).
            with tempfile.TemporaryDirectory(
                    prefix="pt-",
                    ignore_cleanup_errors=True) as private_tmp:
                resolved_tmp = Path(private_tmp).resolve()
                env = dict(os.environ)
                env["TMP"] = str(resolved_tmp)
                env["TEMP"] = str(resolved_tmp)
                env["TMPDIR"] = str(resolved_tmp)
                cmd = _command_for(
                    entry, suite_path, tests_dir,
                    basetemp=resolved_tmp / "basetemp")
                proc = hidden_run(
                    cmd, cwd=str(ROOT), timeout=entry["timeout_seconds"],
                    env=env)
        else:
            cmd = _command_for(entry, suite_path, tests_dir)
            proc = hidden_run(
                cmd, cwd=str(ROOT), timeout=entry["timeout_seconds"])
        returncode = proc.returncode
        stdout = proc.stdout or ""
        stderr = proc.stderr or ""
    except Exception as exc:  # noqa: BLE001 - timeout and launch failures are FAIL
        returncode = 124 if type(exc).__name__ == "TimeoutExpired" else 1
        stdout = ""
        stderr = f"RUNNER ERROR: {type(exc).__name__}: {exc}"
    duration = max(0.0, time.perf_counter() - started)
    outcome = classify_result(returncode, stdout, stderr, entry["mode"])
    result = {
        "file": entry["file"],
        "mode": entry["mode"],
        "serial": entry["serial"],
        "status": outcome["status"],
        "returncode": returncode,
        "duration_seconds": round(duration, 4),
        "executed": outcome["executed"],
        "passed": outcome["passed"],
        "skipped": outcome["skipped"],
        "failed": outcome["failed"],
        "reason": outcome["reason"],
    }
    if outcome["status"] == "FAIL":
        result["stdout"] = stdout
        result["stderr"] = stderr
    return result


def _render_line(result: dict) -> str:
    line = (f"[{result['status']}] {result['file']} ({result['mode']}) "
            f"{result['duration_seconds']:.2f}s")
    if result["status"] == "SKIP":
        line += f" — 0 executed, {result['skipped']} skipped ({result['reason']})"
    elif result["status"] == "FAIL":
        line += (f" — rc={result['returncode']} ({result['reason']}); "
                 f"{result['passed']} passed, {result['skipped']} skipped, "
                 f"{result['executed']} executed")
    else:
        line += (f" — {result['passed']} passed, {result['skipped']} skipped, "
                 f"{result['executed']} executed")
    return line


def _print_failures(failures: list[dict]) -> None:
    if not failures:
        return
    print("\n=== FAILURES ===")
    for row in failures:
        print(f"\n--- {row['file']} ({row['mode']}, rc={row['returncode']}) ---")
        if row.get("stdout"):
            print(row["stdout"], end="" if row["stdout"].endswith("\n") else "\n")
        if row.get("stderr"):
            print(row["stderr"], end="" if row["stderr"].endswith("\n") else "\n")


def execute_entries(entries: list[dict], tests_dir: Path, workers: int,
                    *, emit) -> list[dict]:
    """Run non-serial entries in bounded parallel workers, then serial ones."""
    parallel = [entry for entry in entries if not entry["serial"]]
    serial = [entry for entry in entries if entry["serial"]]
    by_file: dict[str, dict] = {}

    if parallel:
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            futures = {
                pool.submit(run_suite, entry, tests_dir): entry
                for entry in parallel
            }
            for future in as_completed(futures):
                result = future.result()
                by_file[result["file"]] = result
                emit(result)
    for entry in serial:
        result = run_suite(entry, tests_dir)
        by_file[result["file"]] = result
        emit(result)

    return [by_file[entry["file"]] for entry in entries]


def _select_entries(entries: list[dict], only: str | None) -> list[dict]:
    if not only:
        return entries
    candidate = only.strip().replace("\\", "/")
    if candidate.startswith("tests/"):
        candidate = candidate[len("tests/"):]
    stem = candidate[:-3] if candidate.endswith(".py") else candidate
    selected = [
        entry for entry in entries
        if entry["file"] == candidate or entry["file"] == f"{stem}.py"
        or Path(entry["file"]).stem == stem
    ]
    return selected


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Run the manifest-driven CI test suites in parallel")
    p.add_argument("--manifest", default=None,
                   help="suite manifest (default config/ci/test-suites.json)")
    p.add_argument("--tests-dir", default=None,
                   help="directory holding test_*.py (overrides manifest tests_dir)")
    p.add_argument("--workers", type=int, default=None,
                   help=f"parallel workers (default {DEFAULT_WORKERS}); passing "
                        "--workers with --verify-coverage verifies then runs")
    p.add_argument("--verify-coverage", action="store_true",
                   help="fail closed unless every tests/test_*.py is in the manifest; "
                        "alone it verifies only, with --workers it verifies then runs")
    p.add_argument("--list", action="store_true", help="list manifest suites and exit")
    p.add_argument("--json", action="store_true", help="emit a machine-readable JSON report")
    p.add_argument("--only", default=None, help="run only one suite (name, stem or tests/<name>)")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.workers is not None and args.workers < 1:
        parser.error("--workers must be >= 1")

    manifest_path = _resolve(args.manifest) if args.manifest else DEFAULT_MANIFEST
    try:
        manifest = load_manifest(manifest_path)
    except ManifestError as exc:
        if args.json:
            print(json.dumps({"schema": RUN_SCHEMA, "error": str(exc)}, indent=2))
        else:
            print(f"[FAIL] {exc}")
        return 1

    if args.tests_dir:
        tests_dir = _resolve(args.tests_dir)
    else:
        tests_dir = _resolve(manifest["tests_dir"])
    entries = manifest["entries"]

    if args.list:
        if args.json:
            print(json.dumps({
                "schema": MANIFEST_SCHEMA,
                "manifest": _display(manifest_path),
                "suites": entries,
            }, indent=2))
        else:
            for entry in entries:
                suffix = "\tserial" if entry["serial"] else ""
                print(f"{entry['file']}\t{entry['mode']}{suffix}")
        return 0

    if args.verify_coverage:
        errors = verify_coverage(manifest, tests_dir, manifest_path)
        if errors:
            for error in errors:
                print(f"[FAIL] {error}")
            print(f"\nCI test coverage FAILED: {len(errors)} problem(s)")
            return 1
        on_disk = len(sorted(tests_dir.glob("test_*.py")))
        coverage_line = (
            f"CI test coverage OK: {on_disk}/{on_disk} "
            f"{_display(tests_dir)}/test_*.py suites enumerated in "
            f"{_display(manifest_path)}")
        if args.workers is None:
            print(coverage_line)
            return 0
        if not args.json:
            print(coverage_line)

    selected = _select_entries(entries, args.only)
    if args.only and not selected:
        print(f"[FAIL] --only matched no suite in {_display(manifest_path)}: {args.only}")
        return 1

    if any(entry["mode"] == "pytest" for entry in selected) \
            and not ISOLATED_PYTEST_CONFIG.is_file():
        print(f"[FAIL] pytest isolation config missing: "
              f"{_display(ISOLATED_PYTEST_CONFIG)} — pytest suites are not run "
              f"without its explicit rootdir boundary")
        return 1

    workers = args.workers if args.workers is not None else DEFAULT_WORKERS
    started = time.perf_counter()

    def emit(result: dict) -> None:
        if not args.json:
            print(_render_line(result), flush=True)

    results = execute_entries(selected, tests_dir, workers, emit=emit)
    total_duration = round(max(0.0, time.perf_counter() - started), 4)

    passed = sum(1 for row in results if row["status"] == "PASS")
    skipped = sum(1 for row in results if row["status"] == "SKIP")
    failed_rows = [row for row in results if row["status"] == "FAIL"]
    failed = len(failed_rows)
    executed = passed + failed
    zero_executed = executed == 0

    payload = {
        "schema": RUN_SCHEMA,
        "manifest": _display(manifest_path),
        "workers": workers,
        "total": len(results),
        "passed": passed,
        "skipped": skipped,
        "failed": failed,
        "executed": executed,
        "zero_executed": zero_executed,
        "total_duration_seconds": total_duration,
        "results": results,
    }

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        _print_failures(failed_rows)
        print(
            f"\nSummary: {passed} passed, {skipped} skipped, {failed} failed, "
            f"{executed}/{len(results)} suites executed in "
            f"{total_duration:.2f}s (workers={workers})")
        if zero_executed:
            print("FAILED: 0 suites executed — skips never count as passes.")

    if failed or zero_executed or not results:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
