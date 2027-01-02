#!/usr/bin/env python3
"""Offline tests for Issue #537: parallel CI test runner and dev_check timings.

Covers:
  * ``scripts/run_ci_tests.py --verify-coverage`` verifies every
    ``tests/test_*.py`` suite is enumerated and fails closed on an omitted or
    stale manifest entry;
  * the parallel runner executes synthetic suites concurrently, counts PASS and
    SKIP separately, never counts a skip as a pass, fails the run on any failing
    suite and prints the failing output, and fails closed on zero executed;
  * ``--list`` and ``--only`` modes;
  * pytest-mode suites run through ``python -m pytest``;
  * ``check_repo_policy`` accepts the manifest only while ``ci.yml`` invokes it;
  * ``scripts/dev_check.py --json`` reports per-check ``duration_seconds`` and
    ``summary.total_duration_seconds``;
  * ``.github/workflows/ci.yml`` enables pip caching and the parallel runner.

Run: python tests/test_ci_parallel_runner.py
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "scripts", ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import check_repo_policy  # noqa: E402
import dev_check  # noqa: E402
import run_ci_tests  # noqa: E402
from process_utils import hidden_run, python_executable  # noqa: E402

RUNNER = ROOT / "scripts" / "run_ci_tests.py"

PASS_SUITE = (
    'print("[ok] 1. synthetic pass")\n'
    'print("All 1 synthetic tests passed (1/1 executed, 0 skipped).")\n'
)
SKIP_SUITE = (
    'print("[skip] 1. synthetic needs a host runtime")\n'
    'print("NOT_RUN: 0 executed, 1 skipped, 0 passed, 0 failed '
    '(1 declared); no pass claim.")\n'
)
FAIL_SUITE = (
    'print("[FAIL] synthetic boom")\n'
    'print("UNIQUE_FAILURE_OUTPUT_MARKER_537")\n'
    'print("1 of 1 synthetic tests failed (0 passed, 0 skipped, '
    '1 of 1 executed).")\n'
    'raise SystemExit(1)\n'
)


def _run_runner(*args: str, cwd: Path = ROOT, timeout: int = 180):
    return hidden_run(
        [python_executable(), str(RUNNER), *args],
        cwd=str(cwd),
        timeout=timeout,
    )


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _write_manifest(path: Path, entries: list[dict], tests_dir: str = "tests") -> Path:
    payload = {
        "schema": "contentops.ci-test-suites/v1",
        "note": "synthetic manifest for tests/test_ci_parallel_runner.py",
        "tests_dir": tests_dir,
        "default_timeout_seconds": 120,
        "suites": entries,
    }
    return _write(path, json.dumps(payload, indent=2))


def _parse_dev_check_json(text: str) -> dict:
    for index, char in enumerate(text):
        if char != "{":
            continue
        try:
            data = json.loads(text[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and "summary" in data and "results" in data:
            return data
    raise AssertionError(f"no dev_check JSON document found in output:\n{text}")


def test_repo_manifest_covers_every_suite():
    suites = sorted(p.name for p in (ROOT / "tests").glob("test_*.py"))
    result = _run_runner("--verify-coverage")
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert f"{len(suites)}/{len(suites)}" in result.stdout, result.stdout
    print("[ok] --verify-coverage accepts the repository manifest")


def test_verify_coverage_fails_closed_on_omitted_or_stale_suite():
    with tempfile.TemporaryDirectory() as td:
        folder = Path(td)
        tests = folder / "tests"
        tests.mkdir()
        _write(tests / "test_a.py", PASS_SUITE)
        _write(tests / "test_b.py", PASS_SUITE)
        manifest = _write_manifest(
            folder / "manifest.json",
            [{"file": "test_a.py", "mode": "standalone"}],
        )
        omitted = _run_runner(
            "--verify-coverage",
            "--manifest", str(manifest),
            "--tests-dir", str(tests),
        )
        assert omitted.returncode != 0, omitted.stdout
        combined = omitted.stdout + omitted.stderr
        assert "test_b.py" in combined and "NOT IN MANIFEST" in combined, combined

        stale_manifest = _write_manifest(
            folder / "stale.json",
            [
                {"file": "test_a.py", "mode": "standalone"},
                {"file": "test_ghost.py", "mode": "standalone"},
            ],
        )
        stale = _run_runner(
            "--verify-coverage",
            "--manifest", str(stale_manifest),
            "--tests-dir", str(tests),
        )
        assert stale.returncode != 0, stale.stdout
        combined = stale.stdout + stale.stderr
        assert "test_ghost.py" in combined and "STALE" in combined, combined
    print("[ok] --verify-coverage fails closed on an omitted or stale suite")


def test_parallel_runner_reports_pass_and_skip_separately():
    with tempfile.TemporaryDirectory() as td:
        folder = Path(td)
        tests = folder / "tests"
        tests.mkdir()
        _write(tests / "test_pass_a.py", PASS_SUITE)
        _write(tests / "test_skip_b.py", SKIP_SUITE)
        manifest = _write_manifest(
            folder / "m.json",
            [
                {"file": "test_pass_a.py", "mode": "standalone"},
                {"file": "test_skip_b.py", "mode": "standalone"},
            ],
        )
        result = _run_runner(
            "--manifest", str(manifest),
            "--tests-dir", str(tests),
            "--workers", "2",
            "--json",
        )
        assert result.returncode == 0, (result.stdout, result.stderr)
        data = json.loads(result.stdout)
        assert data["total"] == 2
        assert data["passed"] == 1
        assert data["skipped"] == 1
        assert data["failed"] == 0
        assert data["executed"] == 1
        by_file = {row["file"]: row for row in data["results"]}
        assert by_file["test_pass_a.py"]["status"] == "PASS"
        assert by_file["test_skip_b.py"]["status"] == "SKIP"
        assert by_file["test_skip_b.py"]["executed"] == 0
        for row in data["results"]:
            assert isinstance(row["duration_seconds"], float)
            assert row["duration_seconds"] >= 0
    print("[ok] parallel runner counts SKIP separately from PASS")


def test_parallel_runner_fails_on_any_failing_suite_and_prints_output():
    with tempfile.TemporaryDirectory() as td:
        folder = Path(td)
        tests = folder / "tests"
        tests.mkdir()
        _write(tests / "test_pass_a.py", PASS_SUITE)
        _write(tests / "test_skip_b.py", SKIP_SUITE)
        _write(tests / "test_fail_c.py", FAIL_SUITE)
        manifest = _write_manifest(
            folder / "m.json",
            [
                {"file": "test_pass_a.py", "mode": "standalone"},
                {"file": "test_skip_b.py", "mode": "standalone"},
                {"file": "test_fail_c.py", "mode": "standalone"},
            ],
        )
        human = _run_runner(
            "--manifest", str(manifest),
            "--tests-dir", str(tests),
            "--workers", "3",
        )
        assert human.returncode != 0, human.stdout
        combined = human.stdout + human.stderr
        assert "UNIQUE_FAILURE_OUTPUT_MARKER_537" in combined, combined
        assert "test_fail_c.py" in combined

        machine = _run_runner(
            "--manifest", str(manifest),
            "--tests-dir", str(tests),
            "--workers", "3",
            "--json",
        )
        assert machine.returncode != 0, machine.stdout
        data = json.loads(machine.stdout)
        assert data["total"] == 3
        assert data["passed"] == 1
        assert data["skipped"] == 1
        assert data["failed"] == 1
        assert data["executed"] == 2
        failing = [row for row in data["results"] if row["status"] == "FAIL"]
        assert len(failing) == 1
        failure_text = failing[0].get("stdout", "") + failing[0].get("stderr", "")
        assert "UNIQUE_FAILURE_OUTPUT_MARKER_537" in failure_text, failing[0]
    print("[ok] parallel runner fails closed and prints failing suite output")


def test_zero_executed_suites_fail_the_run():
    with tempfile.TemporaryDirectory() as td:
        folder = Path(td)
        tests = folder / "tests"
        tests.mkdir()
        _write(tests / "test_skip_only.py", SKIP_SUITE)
        manifest = _write_manifest(
            folder / "m.json",
            [{"file": "test_skip_only.py", "mode": "standalone"}],
        )
        result = _run_runner(
            "--manifest", str(manifest),
            "--tests-dir", str(tests),
            "--json",
        )
        assert result.returncode != 0, result.stdout
        data = json.loads(result.stdout)
        assert data["executed"] == 0
        assert data["passed"] == 0
        assert data["skipped"] == 1
    print("[ok] zero executed suites fail the run")


def test_list_and_only_modes():
    with tempfile.TemporaryDirectory() as td:
        folder = Path(td)
        tests = folder / "tests"
        tests.mkdir()
        _write(tests / "test_pass_a.py", PASS_SUITE)
        _write(tests / "test_fail_c.py", FAIL_SUITE)
        manifest = _write_manifest(
            folder / "m.json",
            [
                {"file": "test_pass_a.py", "mode": "standalone"},
                {"file": "test_fail_c.py", "mode": "standalone", "serial": True},
            ],
        )
        listed = _run_runner(
            "--list",
            "--manifest", str(manifest),
            "--tests-dir", str(tests),
        )
        assert listed.returncode == 0, listed.stdout
        assert "test_pass_a.py" in listed.stdout
        assert "test_fail_c.py" in listed.stdout
        assert "standalone" in listed.stdout

        only = _run_runner(
            "--only", "test_pass_a.py",
            "--manifest", str(manifest),
            "--tests-dir", str(tests),
            "--json",
        )
        assert only.returncode == 0, (only.stdout, only.stderr)
        data = json.loads(only.stdout)
        assert data["total"] == 1
        assert data["passed"] == 1
        assert data["results"][0]["file"] == "test_pass_a.py"
    print("[ok] --list and --only behave as documented")


def test_pytest_mode_runs_through_pytest_and_classifies_skip():
    if importlib.util.find_spec("pytest") is None:
        print("[skip] pytest not installed in this interpreter")
        return
    with tempfile.TemporaryDirectory() as td:
        folder = Path(td)
        tests = folder / "tests"
        tests.mkdir()
        _write(tests / "test_pytest_ok.py", "def test_ok():\n    assert True\n")
        _write(
            tests / "test_pytest_skip.py",
            "import pytest\n\n"
            "pytest.skip('synthetic host absent', allow_module_level=True)\n",
        )
        manifest = _write_manifest(
            folder / "m.json",
            [
                {"file": "test_pytest_ok.py", "mode": "pytest"},
                {"file": "test_pytest_skip.py", "mode": "pytest"},
            ],
        )
        result = _run_runner(
            "--manifest", str(manifest),
            "--tests-dir", str(tests),
            "--workers", "2",
            "--json",
        )
        assert result.returncode == 0, (result.stdout, result.stderr)
        data = json.loads(result.stdout)
        by_file = {row["file"]: row for row in data["results"]}
        assert by_file["test_pytest_ok.py"]["status"] == "PASS", by_file["test_pytest_ok.py"]
        assert by_file["test_pytest_skip.py"]["status"] == "SKIP", by_file["test_pytest_skip.py"]
        assert data["passed"] == 1
        assert data["skipped"] == 1
    print("[ok] pytest mode runs and classifies skips separately")


def _pytest_temp_probe_source(evidence_path: Path) -> str:
    """Synthetic pytest suite that records the temp env it actually received."""
    return (
        "import json\n"
        "import os\n"
        "from pathlib import Path\n"
        "\n"
        "\n"
        "def test_suite_private_temp(tmp_path):\n"
        "    assert os.environ['TMP'] == os.environ['TEMP']\n"
        "    assert os.environ['TMPDIR'] == os.environ['TEMP']\n"
        "    record = {\n"
        "        'tmp': os.environ['TMP'],\n"
        "        'temp': os.environ['TEMP'],\n"
        "        'tmpdir': os.environ['TMPDIR'],\n"
        "        'tmp_path': str(tmp_path),\n"
        "    }\n"
        f"    Path({str(evidence_path)!r}).write_text(\n"
        "        json.dumps(record), encoding='utf-8')\n"
    )


def test_pytest_mode_isolates_basetemp_and_temp_env():
    if importlib.util.find_spec("pytest") is None:
        print("[skip] pytest not installed in this interpreter")
        return
    tests_dir = ROOT / "tests"
    default_args = run_ci_tests._pytest_isolation_args(tests_dir)
    assert not any(a.startswith("--basetemp=") for a in default_args), default_args
    args = run_ci_tests._pytest_isolation_args(
        tests_dir, basetemp=Path("/tmp/x"))
    assert any(a.startswith("--rootdir=") for a in args), args
    assert any(a.startswith("--confcutdir=") for a in args), args
    assert "-c" in args and "no:cacheprovider" in args, args
    assert f"--basetemp={Path('/tmp/x')}" in args, args

    # _command_for must resolve the suite path to match --rootdir= so Windows
    # 8.3 short paths (e.g. RUNNER~1 vs runneradmin) never cause pytest to walk
    # up into %TEMP% looking for a common ancestor (#581).
    sample_suite = tests_dir / "test_ci_parallel_runner.py"
    pytest_cmd = run_ci_tests._command_for(
        {"file": sample_suite.name, "mode": "pytest", "serial": False},
        sample_suite, tests_dir, basetemp=Path("/tmp/x"))
    rootdir_arg = next(a for a in pytest_cmd if a.startswith("--rootdir="))
    rootdir_path = Path(rootdir_arg.split("=", 1)[1])
    suite_arg_path = Path(pytest_cmd[-1])
    assert suite_arg_path == sample_suite.resolve(), pytest_cmd
    assert suite_arg_path.parent == rootdir_path, (suite_arg_path, rootdir_path)

    with tempfile.TemporaryDirectory() as td:
        folder = Path(td)
        tests = folder / "tests"
        tests.mkdir()
        evidence = folder / "evidence"
        evidence.mkdir()
        ev_a = evidence / "a.json"
        ev_b = evidence / "b.json"
        _write(tests / "test_temp_a.py", _pytest_temp_probe_source(ev_a))
        _write(tests / "test_temp_b.py", _pytest_temp_probe_source(ev_b))
        manifest = _write_manifest(
            folder / "m.json",
            [
                {"file": "test_temp_a.py", "mode": "pytest"},
                {"file": "test_temp_b.py", "mode": "pytest"},
            ],
        )
        result = _run_runner(
            "--manifest", str(manifest),
            "--tests-dir", str(tests),
            "--workers", "2",
            "--json",
        )
        assert result.returncode == 0, (result.stdout, result.stderr)
        data = json.loads(result.stdout)
        assert all(row["status"] == "PASS" for row in data["results"]), data
        records = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in (ev_a, ev_b)
        ]
        shared_temp_root = Path(tempfile.gettempdir()).resolve()
        for record in records:
            temp_dir = Path(record["temp"]).resolve()
            assert temp_dir != shared_temp_root, record
            assert temp_dir.parent == shared_temp_root, record
            tmp_path = Path(record["tmp_path"]).resolve()
            assert temp_dir in tmp_path.parents, record
            assert tmp_path.parent != shared_temp_root, record
        assert records[0]["temp"] != records[1]["temp"], records
    print("[ok] pytest mode isolates basetemp and TMP/TEMP/TMPDIR per suite")


def test_runner_uses_process_utils_hidden_run():
    source = RUNNER.read_text(encoding="utf-8")
    assert "from process_utils import" in source
    assert "hidden_run" in source
    assert "ThreadPoolExecutor" in source
    assert "shell=True" not in source
    assert "import subprocess" not in source
    print("[ok] runner uses process_utils.hidden_run, no shell=True and bounded workers")


def test_dev_check_json_reports_per_check_and_total_durations():
    py = python_executable()
    fake_checks = [
        {"name": "fast_check", "cmd": [py, "-c", "print('[ok] fast')"], "classification": "repo"},
        {"name": "slow_check", "cmd": [py, "-c", "import time; time.sleep(0.05); print('[ok] slow')"], "classification": "repo"},
    ]
    original = dev_check.build_checks
    buf = io.StringIO()
    try:
        dev_check.build_checks = lambda quick=False: list(fake_checks)
        with contextlib.redirect_stdout(buf):
            code = dev_check.main(["--json"])
    finally:
        dev_check.build_checks = original
    output = buf.getvalue()
    assert code == 0, output
    data = _parse_dev_check_json(output)
    total = data["summary"]["total_duration_seconds"]
    assert isinstance(total, float) and total >= 0, data["summary"]
    assert len(data["results"]) == 2
    for row in data["results"]:
        assert isinstance(row["duration_seconds"], float), row
        assert row["duration_seconds"] >= 0, row
    slow = next(row for row in data["results"] if row["name"] == "slow_check")
    assert slow["duration_seconds"] >= 0.04, slow
    assert "Total duration" in output, output

    default_result = dev_check.build_result("docs_check", "repo", 0, stdout="", stderr="")
    assert isinstance(default_result["duration_seconds"], float)
    assert default_result["duration_seconds"] >= 0
    summary = dev_check.summarize_results([default_result])
    assert isinstance(summary["total_duration_seconds"], float)
    print("[ok] dev_check --json reports per-check and total duration_seconds")


def test_ci_workflow_enables_pip_cache_and_parallel_runner():
    text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "cache: 'pip'" in text, "ci.yml must enable pip cache in setup-python"
    assert "cache-dependency-path: requirements.txt" in text
    assert "pip install --quiet -r requirements.txt" in text
    assert "scripts/run_ci_tests.py --verify-coverage --workers 4" in text
    assert "python tests/test_" not in text, (
        "per-suite CI steps must be replaced by the manifest-driven runner")
    for required in (
        "scripts/test_basic.py",
        "scripts/check_branch_registry.py",
        "scripts/check_pr_size.py",
        "scripts/check_repo_secrets.py",
        "scripts/check_receipt_secrets.py",
        "scripts/check_subprocess_policy.py",
        "scripts/check_docs.py",
        "scripts/check_i18n.py",
    ):
        assert required in text, f"ci.yml is missing required step: {required}"
    print("[ok] ci.yml enables pip cache and the parallel verified test runner")


def test_repo_policy_accepts_manifest_only_when_ci_invokes_runner():
    with tempfile.TemporaryDirectory() as td:
        fake_root = Path(td)
        (fake_root / "tests").mkdir()
        _write(fake_root / "tests" / "test_a.py", PASS_SUITE)
        workflow = _write(
            fake_root / ".github" / "workflows" / "ci.yml",
            "      - run: python scripts/run_ci_tests.py --verify-coverage --workers 4\n",
        )
        _write_manifest(
            fake_root / "config" / "ci" / "test-suites.json",
            [{"file": "test_a.py", "mode": "standalone"}],
        )
        original = check_repo_policy.ROOT
        try:
            check_repo_policy.ROOT = fake_root
            assert check_repo_policy.check_test_suites_registered_in_ci() == []
            _write(fake_root / "tests" / "test_omitted.py", PASS_SUITE)
            failures = check_repo_policy.check_test_suites_registered_in_ci()
            assert any("test_omitted.py" in f for f in failures), failures
            _write(workflow, "      - run: echo ci without the runner\n")
            failures = check_repo_policy.check_test_suites_registered_in_ci()
            assert failures, "manifest must not be trusted when ci.yml no longer invokes the runner"
            assert any("test_a.py" in f or "test_omitted.py" in f for f in failures), failures
        finally:
            check_repo_policy.ROOT = original
    print("[ok] check_repo_policy accepts the manifest only while ci.yml invokes the runner")


def main() -> int:
    from test_harness import run_suite

    return run_suite([
        test_repo_manifest_covers_every_suite,
        test_verify_coverage_fails_closed_on_omitted_or_stale_suite,
        test_parallel_runner_reports_pass_and_skip_separately,
        test_parallel_runner_fails_on_any_failing_suite_and_prints_output,
        test_zero_executed_suites_fail_the_run,
        test_list_and_only_modes,
        test_pytest_mode_runs_through_pytest_and_classifies_skip,
        test_pytest_mode_isolates_basetemp_and_temp_env,
        test_runner_uses_process_utils_hidden_run,
        test_dev_check_json_reports_per_check_and_total_durations,
        test_ci_workflow_enables_pip_cache_and_parallel_runner,
        test_repo_policy_accepts_manifest_only_when_ci_invokes_runner,
    ], "CI parallel runner")


if __name__ == "__main__":
    sys.exit(main())
