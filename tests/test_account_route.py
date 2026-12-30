"""The account decides the pipeline, and the router has to say so out loud.

Two accounts, two production methods:

- 1024 is ``EVIDENCE_LED``: capture contracts, captures, an evidence cut.
- Future Intelligence is ``EXPLANATORY`` and allows cropped manual recording
  (relaxed by Owner 2026-12-30): audio-first planning, then the same packager.

Before this router existed the mapping lived in the runbook and in whoever
remembered it. These tests pin the two things that were implicit: the *mode* is
what chooses the chain, and the probe commands must be real scripts.

The pure function is tested directly so a mode the repository has not implemented
can be refused without inventing a fake account file under ``config/accounts``.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import List

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import account_route as ar  # noqa: E402
from process_utils import hidden_run  # noqa: E402

TESTS: List = []

EVIDENCE_ACCOUNT = "x-superplay-1024"
EXPLANATORY_ACCOUNT = "x-superplay-future-intelligence"


def test(fn):
    TESTS.append(fn)
    return fn


def _route(slug: str):
    return ar.route_for(ar.load_dna(slug))


@test
def test_the_two_accounts_do_not_get_the_same_pipeline():
    """The whole point: asking for the wrong account must not look the same."""
    evidence = _route(EVIDENCE_ACCOUNT)
    explanatory = _route(EXPLANATORY_ACCOUNT)
    assert evidence["evidence_mode"] == "EVIDENCE_LED"
    assert explanatory["evidence_mode"] == "EXPLANATORY"
    assert evidence["manual_recording"] == "ALLOWED_CROPPED"
    assert explanatory["manual_recording"] == "ALLOWED_CROPPED"
    assert (evidence["duration_s"], explanatory["duration_s"]) == ([45, 60], [30, 300])
    assert [step["step"] for step in evidence["pipeline"]] != [
        step["step"] for step in explanatory["pipeline"]]
    print("[ok] 1. the two accounts resolve to different pipelines")


@test
def test_the_evidence_account_plans_captures_before_it_builds():
    steps = [step["step"] for step in _route(EVIDENCE_ACCOUNT)["pipeline"]]
    assert steps == ["cut-plan", "capture-plan", "capture", "build", "qc"], steps
    assert "audio_first_plan.py" in _route(EVIDENCE_ACCOUNT)["pipeline"][0]["command"]
    print("[ok] 2. the evidence account plans its cut, then its captures")


@test
def test_the_explanatory_account_never_gets_a_capture_step():
    """A recording ban that leaves a capture command in the pipeline is decoration."""
    route = _route(EXPLANATORY_ACCOUNT)
    steps = [step["step"] for step in route["pipeline"]]
    assert steps == ["plan", "build", "qc"], steps
    commands = " ".join(step["command"] for step in route["pipeline"])
    assert "capture" not in commands, commands
    assert steps[0] == "plan", steps
    print("[ok] 3. the explanatory account has no capture step")


@test
def test_both_accounts_converge_on_the_same_packager_and_qc():
    """Different producers, one receipt substrate: that is why the gates are shared."""
    for slug in (EVIDENCE_ACCOUNT, EXPLANATORY_ACCOUNT):
        commands = " ".join(step["command"] for step in _route(slug)["pipeline"])
        assert "build_evidence_package.py" in commands, (slug, commands)
        assert "qc_video.py" in commands, (slug, commands)
    print("[ok] 4. both pipelines end at the shared packager and QC")


@test
def test_a_mode_with_no_declared_pipeline_is_refused():
    fake = {"slug": "x-test-sales", "evidence": {"mode": "SALES_PITCH"},
            "narrative": {}, "visual": {}, "skill_route": []}
    try:
        ar.route_for(fake)
    except ar.RouteBlocked as blocked:
        assert blocked.code == "EVIDENCE_MODE_UNMAPPED", blocked.code
        assert "EVIDENCE_LED" in blocked.detail, blocked.detail
    else:
        raise AssertionError("an unimplemented mode produced a pipeline")

    no_mode = {"slug": "x-test-none", "evidence": {}, "narrative": {}, "visual": {}}
    try:
        ar.route_for(no_mode)
    except ar.RouteBlocked as blocked:
        assert blocked.code == "EVIDENCE_MODE_MISSING", blocked.code
    else:
        raise AssertionError("a DNA without an evidence mode produced a pipeline")
    print("[ok] 5. an undeclared or unimplemented mode is refused, not guessed")


@test
def test_every_route_command_names_a_script_that_exists():
    """A route that points at a deleted script is a runbook, not a router."""
    for slug in (EVIDENCE_ACCOUNT, EXPLANATORY_ACCOUNT):
        route = _route(slug)
        for group in ("pipeline", "alternatives"):
            for step in route[group]:
                words = step["command"].split()
                assert words[0] == "python", step["command"]
                script = ROOT / words[1]
                assert script.is_file(), f"{slug}: {step['command']}"
    print("[ok] 6. every route command points at a real script")


@test
def test_a_project_without_an_account_is_refused():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        (project / "project.yaml").write_text("slug: x\n", encoding="utf-8")
        try:
            ar.resolve(project)
        except ar.RouteBlocked as blocked:
            assert blocked.code == "ACCOUNT_SLUG_MISSING", blocked.code
        else:
            raise AssertionError("a project with no account got a pipeline")
    print("[ok] 7. a project that names no account is refused")


@test
def test_a_project_naming_an_unknown_account_is_refused():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        (project / "project.yaml").write_text(
            "slug: x\naccount_slug: x-superplay-nosuch\n", encoding="utf-8")
        try:
            ar.resolve(project)
        except ar.RouteBlocked as blocked:
            assert blocked.code == "ACCOUNT_DNA_MISSING", blocked.code
            assert "x-superplay-nosuch" in blocked.detail, blocked.detail
        else:
            raise AssertionError("an unknown account produced a pipeline")
    print("[ok] 8. a project naming an unknown account is refused")


@test
def test_missing_producer_inputs_are_named_before_anything_runs():
    """A correct route is not a ready project, and the router must not imply it is."""
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        (project / "project.yaml").write_text(
            f"slug: x\naccount_slug: {EVIDENCE_ACCOUNT}\n", encoding="utf-8")
        route = ar.resolve(project)
        warnings = " ".join(route["warnings"])
        assert "script/lines.json" in warnings, warnings
        assert "script/storyboard.json" in warnings, warnings

        (project / "script").mkdir()
        (project / "script" / "lines.json").write_text("{}", encoding="utf-8")
        (project / "script" / "storyboard.json").write_text("{}", encoding="utf-8")
        route = ar.resolve(project)
        warnings = " ".join(route["warnings"])
        assert "script/lines.json" not in warnings, warnings
        assert "script/storyboard.json" not in warnings, warnings
    print("[ok] 9b. inputs the producers need but the router cannot create are named")


@test
def test_the_cli_resolves_a_real_project_and_echoes_the_creative_owners():
    result = hidden_run(
        [sys.executable, str(ROOT / "scripts" / "account_route.py"),
         str(ROOT / "projects" / "easel-fi-audio-first"), "--json"],
        cwd=str(ROOT), timeout=120)
    assert result.returncode == 0, (result.stdout or "") + (result.stderr or "")
    route = json.loads(result.stdout)
    assert route["schema"] == ar.SCHEMA
    assert route["account_slug"] == EXPLANATORY_ACCOUNT
    assert route["pipeline"][0]["command"].endswith("projects/easel-fi-audio-first")
    assert [entry["step"] for entry in route["skills"]][0] == "script"
    assert all(entry["skill"] for entry in route["skills"])
    assert any("30-300" in warning for warning in route["warnings"]), route["warnings"]
    print("[ok] 9. the CLI resolves a real project and echoes its skill owners")


@test
def test_a_legacy_wechat_workspace_routes_to_the_current_graphic_workflow():
    """A historical index stays readable but never picks an account or new project."""
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        index = project / "registry" / "workspace-index.json"
        index.parent.mkdir(parents=True)
        index.write_text('{"history": true}', encoding="utf-8")
        before = {
            path.relative_to(project).as_posix(): path.read_bytes()
            for path in project.rglob("*") if path.is_file()
        }
        route = ar.resolve(project)
        after = {
            path.relative_to(project).as_posix(): path.read_bytes()
            for path in project.rglob("*") if path.is_file()
        }
        assert before == after, "resolving history wrote to the archived workspace"
        assert index.read_text(encoding="utf-8") == '{"history": true}'
    assert route["platform"] == "wechat_article", route
    assert route["evidence_mode"] == "WECHAT_ARTICLE", route
    assert route["account_slug"] is None, route["account_slug"]
    assert route["status"] == "NEEDS_INPUT", route
    assert set(route["missing_inputs"]) == {
        "CONTENTOPS_TARGET_PROJECT", "GRAPHIC_ACCOUNT"}, route["missing_inputs"]
    assert [step["step"] for step in route["pipeline"]] == [
        "plan", "brief", "delivery"], route["pipeline"]
    commands = " ".join(step["command"] for step in route["pipeline"])
    warnings = " ".join(route["warnings"])
    for stale in (
        "vendor/", "gzh-thinktank", "route_content.py", "matrix_init.py",
        "workflow_gate.py", "workspace_audit.py", "GZH_ARTIFACT_ROOT",
    ):
        assert stale not in commands and stale not in warnings, stale
    for step in route["pipeline"]:
        words = step["command"].split()
        assert words[0] == "python", step["command"]
        assert words[1].startswith("scripts/"), step["command"]
        assert (ROOT / words[1]).is_file(), \
            f"route names a script that does not exist: {words[1]}"
    assert "graphic_daily.py template --day " in route["pipeline"][0]["command"]
    assert all(step["command"].endswith(" --help") for step in route["pipeline"][1:])
    assert "graphic_brief.py" in route["pipeline"][1]["command"]
    assert "gzh_deliver.py" in route["pipeline"][2]["command"]
    assert any("Historical WeChat workspace" in warning for warning in route["warnings"]), \
        route["warnings"]
    assert any("account" in warning.lower() for warning in route["warnings"]), \
        route["warnings"]
    assert route["alternatives"] == [] and route["skills"] == [], route
    print("[ok] 10. archived WeChat workspace cannot invent an account or start a second producer")


@test
def test_the_legacy_wechat_workspace_cli_is_read_only_and_names_no_vendor_commands():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        index = project / "registry" / "workspace-index.json"
        index.parent.mkdir(parents=True)
        index.write_text("{}", encoding="utf-8")
        before = {
            path.relative_to(project).as_posix(): path.read_bytes()
            for path in project.rglob("*") if path.is_file()
        }
        json_result = hidden_run(
            [sys.executable, str(ROOT / "scripts" / "account_route.py"),
             str(project), "--json"],
            cwd=str(ROOT), timeout=120)
        text_result = hidden_run(
            [sys.executable, str(ROOT / "scripts" / "account_route.py"), str(project)],
            cwd=str(ROOT), timeout=120)
        after = {
            path.relative_to(project).as_posix(): path.read_bytes()
            for path in project.rglob("*") if path.is_file()
        }
        assert before == after, "the CLI wrote to the archived workspace"
    for result in (json_result, text_result):
        assert result.returncode == 0, (result.stdout or "") + (result.stderr or "")
        output = (result.stdout or "") + (result.stderr or "")
        for stale in (
            "vendor/", "gzh-thinktank", "route_content.py", "matrix_init.py",
            "workflow_gate.py", "workspace_audit.py", "GZH_ARTIFACT_ROOT",
        ):
            assert stale not in output, stale
    route = json.loads(json_result.stdout)
    assert route["account_slug"] is None and route["status"] == "NEEDS_INPUT", route
    for expected in (
        "Needs_Input", "graphic_daily.py", "graphic_brief.py", "gzh_deliver.py",
    ):
        assert expected.lower() in (text_result.stdout or "").lower(), expected
    print("[ok] 10b. legacy workspace CLI is read-only and points at the current flow")


@test
def test_a_directory_without_the_registry_is_not_treated_as_a_wechat_workspace():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        (project / "active").mkdir()
        try:
            ar.resolve(project)
        except ar.RouteBlocked as blocked:
            assert blocked.code == "ACCOUNT_SLUG_MISSING", blocked.code
        else:
            raise AssertionError("an unregistered directory was routed as 公众号")
    print("[ok] 11. only a registered workspace is routed as 公众号")


def main() -> int:
    failures = []
    for fn in TESTS:
        try:
            fn()
        except AssertionError as exc:
            failures.append((fn.__name__, str(exc)))
            print(f"[FAIL] {fn.__name__}: {exc}")
        except Exception as exc:  # noqa: BLE001
            failures.append((fn.__name__, repr(exc)))
            print(f"[ERR ] {fn.__name__}: {exc!r}")
    print()
    if failures:
        print(f"{len(failures)} of {len(TESTS)} test(s) failed")
        return 1
    print(f"All {len(TESTS)} account-route tests passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
