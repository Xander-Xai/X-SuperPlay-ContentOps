"""The account decides the pipeline, and the router has to say so out loud.

Two accounts, one unified production chain (ADR-031):

- 1024 is ``EVIDENCE_LED`` and Future Intelligence is ``EXPLANATORY``; their
  account DNA still differs (evidence mode, recording policy, duration window),
  but the full-episode route is the single unified HyperFrames v2 chain:
  ``make_content.py check`` -> ``make_content.py run --mode STRICT`` ->
  ``video_deliver.py pack``.

Before this router existed the mapping lived in the runbook and in whoever
remembered it. These tests pin the two things that were implicit: the account's
evidence mode still resolves through it, and the probe commands must be real
scripts that belong to the one master chain.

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
def test_the_two_accounts_keep_their_own_dna_and_share_one_unified_chain():
    """ADR-031: the account DNA still differs; the full-episode route is one chain."""
    evidence = _route(EVIDENCE_ACCOUNT)
    explanatory = _route(EXPLANATORY_ACCOUNT)
    assert evidence["evidence_mode"] == "EVIDENCE_LED"
    assert explanatory["evidence_mode"] == "EXPLANATORY"
    assert evidence["manual_recording"] == "ALLOWED_CROPPED"
    assert explanatory["manual_recording"] == "ALLOWED_CROPPED"
    assert (evidence["duration_s"], explanatory["duration_s"]) == ([45, 60], [30, 300])
    unified = ["check", "run", "deliver"]
    assert [step["step"] for step in evidence["pipeline"]] == unified
    assert [step["step"] for step in explanatory["pipeline"]] == unified
    print("[ok] 1. the two accounts keep their DNA and share the unified v2 chain")


@test
def test_the_evidence_account_runs_the_unified_v2_chain():
    pipeline = _route(EVIDENCE_ACCOUNT)["pipeline"]
    commands = [step["command"] for step in pipeline]
    assert commands == [
        "python scripts/make_content.py check --project {project}",
        "python scripts/make_content.py run --project {project} --mode STRICT",
        "python scripts/video_deliver.py pack --project {project}",
    ], commands
    print("[ok] 2. the evidence account runs check -> run --mode STRICT -> pack")


@test
def test_the_explanatory_account_never_gets_a_capture_step():
    """The recording policy is still visible: the unified route has no capture step."""
    route = _route(EXPLANATORY_ACCOUNT)
    steps = [step["step"] for step in route["pipeline"]]
    assert steps == ["check", "run", "deliver"], steps
    commands = " ".join(step["command"] for step in route["pipeline"])
    assert "capture" not in commands, commands
    assert "recording_plan" not in commands, commands
    print("[ok] 3. the explanatory account has no capture step")


@test
def test_both_accounts_converge_on_the_same_official_entry_and_delivery():
    """ADR-031: one official entry and one packager for both accounts."""
    for slug in (EVIDENCE_ACCOUNT, EXPLANATORY_ACCOUNT):
        route = _route(slug)
        commands = " ".join(step["command"] for step in route["pipeline"])
        assert "make_content.py check" in commands, (slug, commands)
        assert "make_content.py run" in commands, (slug, commands)
        assert "video_deliver.py pack" in commands, (slug, commands)
        assert route["alternatives"] == [], (slug, route["alternatives"])
        for retired in ("audio_first_plan.py", "build_evidence_package.py",
                        "assemble_easel.py", "final/easel.mp4", "recording_plan.py",
                        "qc_video.py"):
            assert retired not in commands, (slug, retired, commands)
        scripts = " ".join(str(entry.get("script")) for entry in route["skills"])
        assert "assemble_easel" not in scripts, (slug, scripts)
    print("[ok] 4. both accounts converge on the unified v2 chain")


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
        assert "script/script.json" in warnings, warnings
        assert "script/master.md" in warnings, warnings

        (project / "script").mkdir()
        (project / "script" / "script.json").write_text("{}", encoding="utf-8")
        (project / "script" / "master.md").write_text("# master\n", encoding="utf-8")
        route = ar.resolve(project)
        warnings = " ".join(route["warnings"])
        assert "script/script.json" not in warnings, warnings
        assert "script/master.md" not in warnings, warnings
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
    assert route["pipeline"][0]["command"].startswith("python scripts/make_content.py check")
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


@test
def test_retired_video_routes_are_absent_and_never_imported():
    """ADR-031/T5: absorbed routes are physically gone and nothing imports them."""
    import ast

    retired_files = (
        "scripts/produce_video.py",
        "scripts/m5_production.py",
        "scripts/assemble_easel.py",
        "scripts/run_v1.py",
        "scripts/build_evidence_package.py",
        "scripts/audio_first_plan.py",
        "scripts/m45_media_integration.py",
        "scripts/build_golden_variant_ab.py",
        "scripts/avatar_confirm.py",
        "scripts/generate_h3_shot.py",
        "scripts/m5_characterize.py",
        "src/contentops/workflow/m5_pipeline.py",
        "src/contentops/workflow/m5_compose_stage.py",
        "src/contentops/workflow/m5_finalize.py",
        "src/contentops/workflow/m5_narration_stage.py",
        "src/contentops/workflow/m5_script_stage.py",
        "src/contentops/workflow/m5_asr_stage.py",
        "src/contentops/workflow/m5_avatar_stage.py",
        "src/contentops/workflow/m5_bgm_library_stage.py",
        "src/contentops/workflow/m5_bundle_stage.py",
        "src/contentops/workflow/m5_asset_stage.py",
        "src/contentops/workflow/m5_primitives.py",
        "src/contentops/workflow/m5_stage_runner.py",
        "src/contentops/workflow/avatar_confirmation.py",
        "src/contentops/media/cut_qc.py",
        # Residual M5 motion/preflight cluster: same-cluster, test-only or
        # production-dead callers only after ADR-031 (#582/#587 final review).
        "src/contentops/workflow/m5_motion_stage.py",
        "src/contentops/workflow/motion_backend.py",
        "src/contentops/workflow/m5_preflight.py",
        "src/contentops/workflow/m5_account_dna.py",
        "src/contentops/workflow/m5_media_use_stage.py",
    )
    for rel in retired_files:
        assert not (ROOT / rel).exists(), f"{rel} still exists on disk"
        tracked = hidden_run(["git", "ls-files", "--", rel], cwd=str(ROOT), timeout=60)
        assert tracked.returncode == 0, tracked.stderr
        assert not (tracked.stdout or "").strip(), f"{rel} is still tracked"

    retired_modules = frozenset(Path(rel).stem for rel in retired_files) | {"derive_variants"}
    offenders = []
    for root_name in ("scripts", "src"):
        for path in (ROOT / root_name).rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except SyntaxError:
                continue
            names = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names.update(alias.name for alias in node.names)
                elif isinstance(node, ast.ImportFrom):
                    if node.module:
                        names.add(node.module)
                    names.update(alias.name for alias in node.names)
                elif isinstance(node, ast.Call):
                    func = node.func
                    callee = func.id if isinstance(func, ast.Name) else (
                        func.attr if isinstance(func, ast.Attribute) else "")
                    if (callee in ("import_module", "__import__") and node.args
                            and isinstance(node.args[0], ast.Constant)
                            and isinstance(node.args[0].value, str)):
                        names.add(node.args[0].value)
            hits = sorted({name for name in names
                           if name.split(".")[-1] in retired_modules})
            if hits:
                offenders.append(f"{path.relative_to(ROOT).as_posix()}: {hits}")
    assert not offenders, "retired module imports remain: " + "; ".join(offenders)

    retired_commands = (
        "produce_video.py", "m5_production.py", "assemble_easel.py", "run_v1.py",
        "audio_first_plan.py", "build_evidence_package.py", "m45_media_integration.py",
        "build_golden_variant_ab.py", "avatar_confirm.py", "generate_h3_shot.py",
        "m5_characterize.py",
    )
    for slug in (EVIDENCE_ACCOUNT, EXPLANATORY_ACCOUNT):
        payload = json.dumps(_route(slug), ensure_ascii=False)
        for command in retired_commands:
            assert command not in payload, (slug, command)
    from contentops.platforms.registry import workflow_routes
    for route in workflow_routes(ROOT):
        for item in route["commands"]:
            for command in retired_commands:
                assert command not in item["script"], (route["platform_id"], item["script"])
    import media_use_adapter as mua_cli
    assert not hasattr(mua_cli, "cmd_demo"), "media-use demo composition subcommand was deleted"
    try:
        mua_cli.main(["demo"])
    except SystemExit as exc:
        assert exc.code == 2, exc.code
    else:
        raise AssertionError("media-use 'demo' subcommand still parses")
    print("[ok] 12. retired video routes are absent, unimported and unadvertised")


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
