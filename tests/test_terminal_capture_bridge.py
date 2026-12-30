#!/usr/bin/env python3
"""Tests for the capture brief -> executable terminal capture plan bridge.

Covers ``contentops.workflow.capture_plan.build_terminal_capture_plan``,
``scripts/build_terminal_capture_plan.py`` and the advisory added to
``scripts/recording_plan.py --check``.

Fully offline: no console, no recorder, no child process. The builder output is
checked against the runner's own ``capture_terminal_evidence.validate_plan``.

Run: python tests/test_terminal_capture_bridge.py
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from contentops.workflow import capture_plan  # noqa: E402
import capture_terminal_evidence as terminal  # noqa: E402
import build_terminal_capture_plan as builder_cli  # noqa: E402
import recording_plan  # noqa: E402

APPROVED_AT = "2026-12-30T00:00:00Z"
APPROVED_BY = "Fixture Reviewer"

BRIEF = capture_plan.plan([{
    "beat_id": "b01",
    "start_ms": 0,
    "end_ms": 4000,
    "evidence_need": "direct_observation",
    "route": "terminal",
    "spoken_text": "run python --version in the terminal",
    "redaction_required": False,
}], account="x-superplay-1024", recording_policy="ALLOWED_CROPPED")


def _capture(**overrides):
    capture = {
        "capture_id": "python-version",
        "command_id": "python-version",
        "argv": ["python", "--version"],
        "expected_result": "success",
        "evidence_class": "EXECUTED",
        "max_seconds": 30,
    }
    capture.update(overrides)
    return capture


def _build(captures, *, approved=True, **overrides):
    kwargs = {
        "brief": BRIEF,
        "project": {"id": "demo"},
        "plan_id": "demo-plan",
        "environment": "local-windows",
        "captures": captures,
    }
    if approved:
        kwargs["approved_by"] = APPROVED_BY
        kwargs["approved_at"] = APPROVED_AT
    kwargs.update(overrides)
    return capture_plan.build_terminal_capture_plan(**kwargs)


def _cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = builder_cli.main(argv)
    return code, out.getvalue(), err.getvalue()


def _project(tmp: Path) -> Path:
    project = tmp / "demo"
    (project / "script").mkdir(parents=True)
    (project / "project.yaml").write_text(
        "id: demo\naccount_slug: x-superplay-1024\n", encoding="utf-8")
    (project / "script" / "capture-plan.json").write_text(
        json.dumps(BRIEF, ensure_ascii=False, indent=2), encoding="utf-8")
    return project


# --- build_terminal_capture_plan ---------------------------------------------

def test_build_draft_without_captures_passes_executable_validator():
    plan = _build([], approved=False)
    assert plan["status"] == "DRAFT", plan
    assert plan["schema"] == terminal.PLAN_SCHEMA, plan
    assert plan["plan_id"] == "demo-plan", plan
    assert plan["project_id"] == "demo", plan
    assert plan["captures"] == [], plan
    terminal.validate_plan(plan)


def test_build_approved_with_capture_passes_executable_validator():
    plan = _build([_capture(cwd=".")])
    assert plan["status"] == "APPROVED", plan
    terminal.validate_plan(plan)
    capture = plan["captures"][0]
    assert capture["read_only"] is True, capture
    assert capture["cwd"] == ".", capture
    assert plan["approved_by"] == APPROVED_BY, plan
    assert plan["approved_at"] == APPROVED_AT, plan
    assert plan["environment"] == {"name": "local-windows"}, plan
    assert plan["preflight"] == {
        **{flag: True for flag in terminal.PREFLIGHT_FLAGS},
        "checked_by": APPROVED_BY,
        "checked_at": APPROVED_AT,
    }, plan["preflight"]


def test_build_accepts_environment_mapping_and_optional_fields():
    plan = _build([_capture(cwd="scripts", env_allow=["PYTHONUTF8"],
                            path_tools=["git"], hold_after_exit_s=2,
                            notes=["demo"])],
                  environment={"name": "fixture-env", "description_digest": "a" * 64})
    terminal.validate_plan(plan)
    capture = plan["captures"][0]
    assert capture["path_tools"] == ["git"], capture
    assert capture["env_allow"] == ["PYTHONUTF8"], capture
    assert capture["hold_after_exit_s"] == 2, capture
    assert plan["environment"]["name"] == "fixture-env", plan


def test_captures_without_approval_are_refused_naming_the_field():
    try:
        _build([_capture()], approved=False)
    except capture_plan.CapturePlanBuildError as exc:
        assert any("captures" in message and "approved_by" in message
                   for message in exc.errors), exc.errors
    else:
        raise AssertionError("unapproved captures produced a plan")


def test_partial_approval_is_refused_naming_the_field():
    cases = (
        {"approved_by": None, "approved_at": APPROVED_AT},
        {"approved_by": APPROVED_BY, "approved_at": None},
        {"approved_by": APPROVED_BY, "approved_at": "2026-12-30 00:00:00"},
    )
    for overrides in cases:
        try:
            _build([_capture()], approved=False, **overrides)
        except capture_plan.CapturePlanBuildError as exc:
            joined = " ".join(exc.errors)
            assert "approved_by" in joined or "approved_at" in joined, exc.errors
        else:
            raise AssertionError(f"invalid approval accepted: {overrides}")


def test_approval_without_captures_is_refused():
    try:
        _build([], approved=True)
    except capture_plan.CapturePlanBuildError as exc:
        assert any("captures" in message for message in exc.errors), exc.errors
    else:
        raise AssertionError("approved plan with no captures was accepted")


def test_invalid_capture_spec_names_the_field():
    cases = (
        ({"argv": None}, "argv"),
        ({"argv": []}, "argv"),
        ({"argv": ["curl", "example.com"]}, "argv"),
        ({"argv": ["python", "-c", "print(1)"]}, "argv"),
        ({"argv": ["powershell", "-Command", "Get-ChildItem"]}, "argv"),
        ({"argv": ["python", "a.py", "|", "b.py"]}, "argv"),
        ({"max_seconds": 4}, "max_seconds"),
        ({"max_seconds": True}, "max_seconds"),
        ({"evidence_class": "GUESS"}, "evidence_class"),
        ({"expected_result": "maybe"}, "expected_result"),
        ({"env_allow": ["API_KEY"]}, "env_allow"),
        ({"path_tools": ["curl"]}, "path_tools"),
        ({"cwd": "../outside"}, "cwd"),
        ({"cwd": "C:/Windows"}, "cwd"),
        ({"cwd": ""}, "cwd"),
        ({"read_only": False}, "read_only"),
        ({"capture_id": ""}, "capture_id"),
        ({"command_id": ""}, "command_id"),
        ({"surprise": True}, "surprise"),
    )
    for overrides, field in cases:
        try:
            _build([_capture(**overrides)])
        except capture_plan.CapturePlanBuildError as exc:
            assert any(field in message for message in exc.errors), (overrides, exc.errors)
        else:
            raise AssertionError(f"invalid capture accepted: {overrides}")


def test_valid_argv_without_override_passes():
    plan = _build([_capture()])
    terminal.validate_plan(plan)
    assert plan["captures"][0]["argv"] == ["python", "--version"]


def test_duplicate_capture_id_is_named():
    try:
        _build([_capture(), _capture()])
    except capture_plan.CapturePlanBuildError as exc:
        assert any("capture_id" in message for message in exc.errors), exc.errors
    else:
        raise AssertionError("duplicate capture_id accepted")


def test_invalid_brief_is_named():
    brief = {"schema": "wrong", "account": "", "recording_policy": "MAYBE", "beats": []}
    try:
        _build([], approved=False, brief=brief)
    except capture_plan.CapturePlanBuildError as exc:
        joined = " ".join(exc.errors)
        assert "brief" in joined and "schema" in joined and "beats" in joined, exc.errors
    else:
        raise AssertionError("invalid brief accepted")


def test_forbidden_recording_policy_cannot_build_terminal_plan():
    brief = capture_plan.plan([{
        "beat_id": "b01", "start_ms": 0, "end_ms": 2000,
        "evidence_need": "explanation", "redaction_required": False,
    }], account="future-intelligence", recording_policy="FORBIDDEN")
    try:
        _build([_capture()], brief=brief)
    except capture_plan.CapturePlanBuildError as exc:
        assert any("FORBIDDEN" in message for message in exc.errors), exc.errors
    else:
        raise AssertionError("FORBIDDEN brief built a terminal capture plan")


def test_builder_constants_mirror_executable_validator():
    assert capture_plan.EXECUTABLE_PREFLIGHT_FLAGS == tuple(terminal.PREFLIGHT_FLAGS)
    assert capture_plan.EXECUTABLE_ALLOWED_EXECUTABLES == frozenset(terminal.ALLOWED_EXECUTABLES)
    assert capture_plan.EXECUTABLE_DENIED_TOKENS == tuple(terminal.DENIED_TOKENS)
    assert capture_plan.EXECUTABLE_ALLOWED_PATH_TOOLS == frozenset(terminal.ALLOWED_PATH_TOOLS)
    assert capture_plan.EXECUTABLE_FORBIDDEN_SHELL_CHARS == tuple(terminal.FORBIDDEN_SHELL_CHARS)
    assert capture_plan.EXECUTABLE_MIN_SECONDS == terminal.MIN_SECONDS
    assert capture_plan.EXECUTABLE_MAX_SECONDS == terminal.MAX_SECONDS
    assert capture_plan.EXECUTABLE_MAX_HOLD_AFTER_EXIT == terminal.MAX_HOLD_AFTER_EXIT


# --- CLI ---------------------------------------------------------------------

def test_cli_writes_approved_plan_and_never_executes():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        project = _project(tmp_path)
        spec = tmp_path / "captures.json"
        spec.write_text(json.dumps([_capture()], ensure_ascii=False), encoding="utf-8")
        with patch.object(terminal, "capture_one",
                          side_effect=AssertionError("capture executed")), \
                patch.object(terminal, "visible_console_popen",
                             side_effect=AssertionError("console opened")):
            code, out, _ = _cli([
                "--project", str(project), "--capture-spec", str(spec),
                "--plan-id", "demo-plan", "--environment", "local-windows",
                "--approve", "--approved-by", APPROVED_BY, "--approved-at", APPROVED_AT,
            ])
        assert code == 0, out
        summary = json.loads(out)
        assert summary["ok"] is True, summary
        assert summary["plan_status"] == "APPROVED", summary
        assert summary["out"] == "script/terminal-capture-plan.json", summary
        assert summary["executed"] is False, summary
        written = json.loads(
            (project / "script" / "terminal-capture-plan.json").read_text(encoding="utf-8"))
        assert written["status"] == "APPROVED", written
        assert written["project_id"] == "demo", written
        terminal.validate_plan(written)


def test_cli_writes_draft_for_empty_capture_list():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        project = _project(tmp_path)
        spec = tmp_path / "captures.json"
        spec.write_text("[]", encoding="utf-8")
        code, out, _ = _cli([
            "--project", str(project), "--capture-spec", str(spec),
            "--plan-id", "demo-plan", "--environment", "local-windows",
        ])
        assert code == 0, out
        summary = json.loads(out)
        assert summary["plan_status"] == "DRAFT", summary
        written = json.loads(
            (project / "script" / "terminal-capture-plan.json").read_text(encoding="utf-8"))
        assert written["status"] == "DRAFT" and written["captures"] == [], written
        terminal.validate_plan(written)


def test_cli_invalid_capture_spec_exits_1_naming_the_field():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        project = _project(tmp_path)
        spec = tmp_path / "captures.json"
        spec.write_text(json.dumps([_capture(max_seconds=1)]), encoding="utf-8")
        code, out, _ = _cli([
            "--project", str(project), "--capture-spec", str(spec),
            "--plan-id", "demo-plan", "--environment", "local-windows",
            "--approve", "--approved-by", APPROVED_BY, "--approved-at", APPROVED_AT,
        ])
        assert code == 1, out
        summary = json.loads(out)
        assert summary["ok"] is False and summary["executed"] is False, summary
        assert any("max_seconds" in message for message in summary["errors"]), summary
        assert not (project / "script" / "terminal-capture-plan.json").exists()


def test_cli_missing_inputs_exit_2():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        project = _project(tmp_path)
        spec = tmp_path / "captures.json"
        spec.write_text("[]", encoding="utf-8")
        code, out, _ = _cli([
            "--project", str(tmp_path / "missing"), "--capture-spec", str(spec),
            "--plan-id", "demo-plan", "--environment", "local-windows",
        ])
        assert code == 2 and json.loads(out)["ok"] is False
        code, out, _ = _cli([
            "--project", str(project), "--capture-spec", str(tmp_path / "absent.json"),
            "--plan-id", "demo-plan", "--environment", "local-windows",
        ])
        assert code == 2 and json.loads(out)["ok"] is False


def test_cli_approve_without_approver_is_a_usage_error():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        project = _project(tmp_path)
        spec = tmp_path / "captures.json"
        spec.write_text("[]", encoding="utf-8")
        try:
            _cli([
                "--project", str(project), "--capture-spec", str(spec),
                "--plan-id", "demo-plan", "--environment", "local-windows", "--approve",
            ])
        except SystemExit as exc:
            assert exc.code == 2, exc.code
        else:
            raise AssertionError("--approve without --approved-by did not fail")


# --- recording_plan --check advisory -----------------------------------------

def test_recording_plan_check_reports_missing_executable_plan_as_advisory():
    with tempfile.TemporaryDirectory() as tmp:
        project = _project(Path(tmp))
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = recording_plan.main([str(project), "--check"])
        text = out.getvalue()
        assert code == 0, text
        assert "[PASS]" in text, text
        assert "[advisory]" in text and "terminal-capture-plan.json" in text, text

        approved = _build([_capture()])
        (project / "script" / "terminal-capture-plan.json").write_text(
            json.dumps(approved, ensure_ascii=False, indent=2), encoding="utf-8")
        out_two = io.StringIO()
        with contextlib.redirect_stdout(out_two), contextlib.redirect_stderr(io.StringIO()):
            code_two = recording_plan.main([str(project), "--check"])
        text_two = out_two.getvalue()
        assert code_two == 0, text_two
        assert "[advisory]" not in text_two, text_two


# --- runner ------------------------------------------------------------------

TESTS = [value for name, value in sorted(globals().items())
         if name.startswith("test_") and callable(value)]


def main() -> int:
    failures = 0
    for test in TESTS:
        try:
            test()
        except Exception as exc:  # noqa: BLE001 - a test runner reports, it does not raise
            failures += 1
            print(f"FAIL {test.__name__}: {type(exc).__name__}: {exc}")
        else:
            print(f"ok   {test.__name__}")
    print(f"{len(TESTS) - failures}/{len(TESTS)} ok")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
