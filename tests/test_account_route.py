"""The account decides the pipeline, and the router has to say so out loud.

Two accounts have different evidence requirements but a single supported
production entry. Old producers must refuse, not be mistaken for a route.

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
    assert explanatory["manual_recording"] == "FORBIDDEN"
    assert (evidence["duration_s"], explanatory["duration_s"]) == ([45, 60], [30, 300])
    assert [step["step"] for step in evidence["pipeline"]] == [
        step["step"] for step in explanatory["pipeline"]]
    assert evidence["account_preparation"] != explanatory["account_preparation"]
    print("[ok] 1. distinct account obligations use the same supported producer")


@test
def test_the_evidence_account_plans_captures_before_it_builds():
    steps = [step["step"] for step in _route(EVIDENCE_ACCOUNT)["pipeline"]]
    assert steps == ["research-check", "creator-grill-check", "intent", "preflight", "build", "delivery-status"], steps
    assert "70%" in " ".join(_route(EVIDENCE_ACCOUNT)["account_preparation"])
    assert "ingest_recording.py" in " ".join(_route(EVIDENCE_ACCOUNT)["account_preparation"])
    print("[ok] 2. real/cropped/source evidence remains the 1024 prerequisite")


@test
def test_the_explanatory_account_never_gets_a_capture_step():
    """A recording ban that leaves a capture command in the pipeline is decoration."""
    route = _route(EXPLANATORY_ACCOUNT)
    steps = [step["step"] for step in route["pipeline"]]
    assert "build" in steps
    commands = " ".join(step["command"] for step in route["pipeline"])
    assert "capture" not in commands, commands
    assert "manual recording is forbidden" in " ".join(route["account_preparation"])
    print("[ok] 3. the explanatory account has no capture step")


@test
def test_both_accounts_converge_on_the_same_packager_and_qc():
    """Different producers, one receipt substrate: that is why the gates are shared."""
    for slug in (EVIDENCE_ACCOUNT, EXPLANATORY_ACCOUNT):
        commands = " ".join(step["command"] for step in _route(slug)["pipeline"])
        assert "make_content.py run" in commands and "--mode STRICT" in commands, (slug, commands)
        assert "make_content.py check" in commands and "video_deliver.py status" in commands
        assert not any(old in commands for old in ("build_evidence_package.py", "audio_first_plan.py", "build_motion_film.py"))
    print("[ok] 4. only the canonical formal pipeline is actionable")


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
        assert "script/asset-map.json" in warnings, warnings

        (project / "script").mkdir()
        (project / "script" / "lines.json").write_text("{}", encoding="utf-8")
        (project / "script" / "asset-map.json").write_text("{}", encoding="utf-8")
        route = ar.resolve(project)
        warnings = " ".join(route["warnings"])
        assert "script/lines.json" not in warnings, warnings
        assert "script/asset-map.json" not in warnings, warnings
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
    assert route["pipeline"][0]["argv"][-1].endswith("projects/easel-fi-audio-first")
    assert [entry["step"] for entry in route["skills"]][0] == "script"
    assert all(entry["skill"] for entry in route["skills"])
    assert any("30-300" in warning for warning in route["warnings"]), route["warnings"]
    print("[ok] 9. the CLI resolves a real project and echoes its skill owners")


@test
def test_a_wechat_workspace_routes_to_the_vendored_workflow():
    """The 公众号 track has no account DNA; its registry is what identifies it."""
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        (project / "registry").mkdir(parents=True)
        (project / "registry" / "workspace-index.json").write_text("{}", encoding="utf-8")
        route = ar.resolve(project)
    assert route["platform"] == "wechat_article", route
    assert route["evidence_mode"] == "WECHAT_ARTICLE", route
    assert [step["step"] for step in route["pipeline"]] == [
        "workspace", "init", "gate", "audit"], route["pipeline"]
    for step in route["pipeline"]:
        words = step["command"].split()
        assert words[0] == "python", step["command"]
        assert (ROOT / words[1]).is_file() or Path(words[1]).name.endswith(".py"), \
            f"route names a script that does not exist: {words[1]}"
    assert any("GZH_ARTIFACT_ROOT" in warning for warning in route["warnings"]), \
        route["warnings"]
    print("[ok] 10. a 公众号 workspace routes to the vendored workflow")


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


@test
def test_legacy_cli_commands_refuse_before_any_files_or_provider_work():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp) / "synthetic project"
        project.mkdir()
        cfg = project / "project.yaml"
        cfg.write_text(f"account_slug: {EVIDENCE_ACCOUNT}\n", encoding="utf-8")
        for script, flags in (("audio_first_plan.py", ["--force"]),
                              ("build_evidence_package.py", ["--variants"]),
                              ("build_evidence_package.py", ["--skip-build"]),
                              ("build_motion_film.py", ["--speed", "1.1"])):
            result = hidden_run([sys.executable, str(ROOT / "scripts" / script),
                                 str(project), *flags], timeout=20)
            assert result.returncode == 4, result
            assert json.loads(result.stdout)["code"] == "LEGACY_VIDEO_ENTRY_RETIRED"
            assert list(project.iterdir()) == [cfg]
        for script, flags in (("produce_video.py",["--project",str(project),"--mode","STRICT"]),
                              ("produce_video.py",["--project",str(project),"--mode","STRICT","--diagnostic"]),
                              ("m5_production.py",[str(project),"--skip-compose"])):
            result = hidden_run([sys.executable, str(ROOT / "scripts" / script),*flags],timeout=20)
            assert result.returncode==4,(result.stdout,result.stderr)
            assert "ENTRY_REQUIRED" in (result.stdout+result.stderr) or "M5_INTERNAL_STAGE_ONLY" in result.stdout
            assert list(project.iterdir())==[cfg]


@test
def test_duplicate_wrong_account_and_quoted_project_configs():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)/"space route";project.mkdir()
        config=project/"project.yaml"
        config.write_text(f"account_slug: {EVIDENCE_ACCOUNT}\naccount_slug: {EXPLANATORY_ACCOUNT}\n")
        try:
            ar.resolve(project)
        except ar.RouteBlocked as blocked:
            assert blocked.code=="ACCOUNT_CONFIG_INVALID",blocked.code
        else:
            raise AssertionError("duplicate account resolved")
        config.write_text(f'account_slug: "{EVIDENCE_ACCOUNT}" # identity\n')
        route=ar.resolve(project)
        assert route["account_slug"]==EVIDENCE_ACCOUNT
        assert all(str(project.as_posix()) in step["argv"] for step in route["pipeline"])
        assert any(row["platform_id"]=="kuaishou" and row["native_slot_support"]=="LOCAL_ONLY"
                   for row in route["video_targets"])
        assert any(row["platform_id"]=="youtube" and row["state"]=="NEEDS_OWNER_ACTION"
                   for row in route["role_only_video_targets"])
        config.write_text(f"account_slug: {EXPLANATORY_ACCOUNT}\n")
        assert "kuaishou" not in [row["platform_id"] for row in ar.resolve(project)["video_targets"]]
        (project/"00_brief").mkdir()
        (project/"00_brief/brief.json").write_text(json.dumps({"intent":{
            "account_id":EVIDENCE_ACCOUNT,"target_pipeline":"VIDEO"}}))
        try:
            ar.resolve(project)
        except ar.RouteBlocked as blocked:
            assert blocked.code=="BRIEF_ACCOUNT_OR_LINE_MISMATCH"
        else:
            raise AssertionError("the wrong brief account reached route")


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
