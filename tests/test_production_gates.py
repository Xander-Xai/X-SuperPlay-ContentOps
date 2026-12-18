#!/usr/bin/env python3
"""Regression tests for the stable production entry and its fail-closed gates.

Run standalone (no pytest): python tests/test_production_gates.py

All fixtures are throwaway temp directories. No provider, no network, no
render and no real project is touched.
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import make_content  # noqa: E402
import production_gates as gates  # noqa: E402
import qc_video  # noqa: E402
from contentops.workflow import copy_review, preresearch  # noqa: E402

INTENT_KW = {
    "account": "explorer",
    "asset_policy": "supplement",
    "avatar_intro": "no",
    "avatar_outro": "no",
    "avatar_quota_budget": None,
    "narration": "minimax-clone",
    "motion_backend": "huashu-art-motion",
    "reviewer": "Test Reviewer",
    "opinion": "gates answered for the regression fixture",
}


def _write(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")


def _seed_intent(project: Path) -> dict:
    """The router-shaped intent this fixture's research is done against."""
    intent = {
        "schema": preresearch.INTENT_SCHEMA,
        "account_id": "x-superplay-1024",
        "account_profile_version": "acc-x-superplay-1024@v3",
        "route_mode": "USER_TOPIC",
        "topic": "Regression fixture topic",
        "evidence_status": "verification_required",
        "approval_status": "pending",
        "target_pipeline": "VIDEO",
        "brief_status": "draft",
        "route_context": {"mode": "USER_TOPIC", "topic_origin": "USER_INPUT"},
        "created_at": "2026-11-12T09:00:00Z",
    }
    folder = project / preresearch.RESEARCH_DIR
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "content-intent.json").write_text(
        json.dumps(intent, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    return intent


def _seed_preresearch(project: Path) -> None:
    """Give a fixture a signed, current pre-copy research package."""
    _seed_intent(project)
    folder = project / preresearch.RESEARCH_DIR
    (folder / "project-reading.md").write_text(
        "# Project read-through\n\n## Files read\n\n"
        "- `docs/RUNBOOK.md` records the stable entry commands and QC.\n"
        "- `scripts/make_content.py` records the gate decisions.\n"
        "- `docs/CONTENT-LIFECYCLE-STAGES.md` records the two production lines.\n\n"
        "## Findings\n\n"
        "- The stable entry is gated and never publishes.\n"
        "- A green QC is not production approval.\n", encoding="utf-8")
    (folder / "outline.md").write_text(
        "# Outline\n\n## Topic\n\n- Fixture outline for the regression run.\n\n"
        "## Video\n\n- One shot with a source citation.\n\n"
        "## Graphic\n\n- One draft with three links.\n\n"
        "## Boundary\n\n- Research only.\n", encoding="utf-8")
    _write(folder / "evidence-list.json", {
        "schema": "contentops.precopy-research-evidence/v1",
        "items": [
            {"id": "S1", "kind": "primary", "title": "LoRA paper",
             "url": "https://arxiv.org/abs/2106.09685"},
            {"id": "S2", "kind": "primary", "title": "QLoRA paper",
             "url": "https://arxiv.org/abs/2305.14314"},
            {"id": "S3", "kind": "official", "title": "Runbook",
             "url": "repo://docs/RUNBOOK.md"},
        ]})
    (folder / "boundary.md").write_text(
        "# Boundary\n\nThis phase does not render or publish.\n"
        "- `production_ready: false`\n- `publish_authorized: false`\n"
        "- Research approval is not copy approval.\n", encoding="utf-8")
    preresearch.approve(project, reviewer="Test Reviewer",
                        opinion="fixture research reviewed")


class FixtureCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name) / "projects" / "demo"
        for folder in ("receipts", "sources", "script", "00_brief", "final"):
            (self.project / folder).mkdir(parents=True, exist_ok=True)
        (self.project / "project.yaml").write_text(
            "id: demo\ntitle: Demo\nstatus: initialized\n", encoding="utf-8")
        _write(self.project / "sources" / "assets.json", {"assets": [
            {"id": "shot_a", "sha256": "a" * 64, "type": "REAL_DOCUMENT",
             "repo_path": "sources/cards/a.png"}]})
        _write(self.project / "script" / "script.json", {"lines": [
            {"id": "l1", "narration": "one beat", "asset_id": "shot_a"}]})
        _write(self.project / "script" / "assets.json",
               {"schema": "contentops.m5-script-assets/v1", "assets": {}})
        _write(self.project / "script" / "claims.json",
               {"schema": "contentops.claim-ledger/v1", "claims": []})
        _write(self.project / "sources" / "source-refs.json",
               {"schema": "contentops.m5-source-refs/v1", "refs": []})
        _write(self.project / "00_brief" / "evidence-pack.json", {"items": [
            {"evidence_id": "E-1", "url": "https://example.org/doc",
             "sha256": "b" * 64, "excerpt": "verbatim source"}]})
        # Decision gates are tested independently of this host's credentials.
        self.env_patch = mock.patch.object(gates, "_env_has", return_value=True)
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        # Host-runtime probes are environment-dependent: CI has neither the
        # Huashu motion runtime nor the gzh-design validator, so the same gate
        # logic must not depend on this host's install state. Stub only the
        # probes; the gate logic itself stays real. The probes are truth-tested
        # directly in HostProbeTests.
        for probe in ("_motion_runtime_present", "_graphic_validator_present"):
            patch = mock.patch.object(gates, probe, return_value=True)
            patch.start()
            self.addCleanup(patch.stop)
        _seed_preresearch(self.project)
        self._approve()

    def tearDown(self):
        self.tmp.cleanup()

    def _approve(self):
        copy_review.decide(
            self.project, status_value="APPROVED", reviewer="Test Reviewer",
            opinion="copy reviewed",
            reviewed_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))

    def _answer(self, **overrides):
        kw = {**INTENT_KW, **overrides}
        intent = gates.write_intent(self.project, **kw, root=ROOT)
        gates.apply_project_config(self.project, intent)
        return intent


class AccountTests(FixtureCase):
    def test_bundle_role_maps_to_verified_dna_slug(self):
        self.assertEqual(gates.resolve_account("explorer", ROOT), "x-superplay-1024")
        self.assertEqual(gates.resolve_account("thinktank", ROOT),
                         "x-superplay-future-intelligence")
        self.assertEqual(gates.resolve_account("x-superplay-1024", ROOT),
                         "x-superplay-1024")

    def test_unknown_account_fails_closed(self):
        with self.assertRaises(gates.GateError) as ctx:
            gates.resolve_account("not-an-account", ROOT)
        self.assertEqual(ctx.exception.code, "ACCOUNT_DNA_MISSING")


class IntentTests(FixtureCase):
    def test_check_blocks_without_intent(self):
        report = gates.check(self.project, root=ROOT)
        self.assertFalse(report["ok"])
        self.assertIn("intent", [row["gate"] for row in report["gates"]])

    def test_answer_writes_load_bearing_blocks(self):
        self._answer()
        intent = gates.load_intent(self.project)
        self.assertIsNotNone(intent)
        self.assertEqual(intent["account_slug"], "x-superplay-1024")
        text = (self.project / "project.yaml").read_text(encoding="utf-8")
        self.assertIn("account_slug: x-superplay-1024", text)
        self.assertIn("backend: huashu-art-motion", text)
        self.assertTrue((self.project / gates.BACKUP_FILE).is_file())

    def test_answer_is_idempotent(self):
        self._answer()
        first = (self.project / "project.yaml").read_text(encoding="utf-8")
        self._answer()
        self.assertEqual((self.project / "project.yaml").read_text(encoding="utf-8"), first)

    def test_conflicting_account_slug_refused(self):
        (self.project / "project.yaml").write_text(
            "id: demo\naccount_slug: x-superplay-future-intelligence\n", encoding="utf-8")
        with self.assertRaises(gates.GateError) as ctx:
            self._answer()
        self.assertEqual(ctx.exception.code, "ACCOUNT_CONFLICT")

    def test_all_gates_pass_on_a_complete_project(self):
        self._answer()
        report = gates.check(self.project, root=ROOT)
        failed = [row for row in report["gates"] if not row["ok"]]
        self.assertTrue(report["ok"], f"unexpected gate failures: {failed}")
        self.assertEqual({row["gate"] for row in report["gates"]}, set(gates.GATES))
        self.assertFalse(report["production_ready"])
        self.assertFalse(report["publish_authorized"])


class IndividualGateTests(FixtureCase):
    def test_unapproved_copy_review_blocks(self):
        self._answer()
        (self.project / "receipts" / "script-review.json").unlink()
        report = gates.check(self.project, root=ROOT)
        gate = next(row for row in report["gates"] if row["gate"] == "copy_review")
        self.assertFalse(gate["ok"])
        self.assertFalse(report["ok"])

    def test_stale_copy_review_blocks(self):
        self._answer()
        _write(self.project / "script" / "script.json", {"lines": [
            {"id": "l1", "narration": "changed after approval", "asset_id": "shot_a"}]})
        report = gates.check(self.project, root=ROOT)
        gate = next(row for row in report["gates"] if row["gate"] == "copy_review")
        self.assertFalse(gate["ok"])

    def test_missing_evidence_link_blocks(self):
        self._answer()
        _write(self.project / "00_brief" / "evidence-pack.json", {"items": [
            {"evidence_id": "E-1", "sha256": "b" * 64}]})
        gate = next(row for row in gates.check(self.project, root=ROOT)["gates"]
                    if row["gate"] == "evidence_links")
        self.assertFalse(gate["ok"])

    def test_insufficient_assets_require_an_explicit_policy(self):
        intent = self._answer(asset_policy="supplement")
        _write(self.project / "script" / "script.json", {"lines": [
            {"id": "l1", "asset_id": "shot_a"}, {"id": "l2", "asset_id": "shot_b"}]})
        self._approve()
        report = gates.check(self.project, root=ROOT)
        gate = next(row for row in report["gates"] if row["gate"] == "asset_sufficiency")
        self.assertFalse(gate["ok"])
        self.assertIn("policy=supplement", gate["detail"])
        self.assertEqual(intent["asset_policy"], "supplement")

    def test_minimax_consent_is_refused_up_front_not_a_dead_end(self):
        # Recording an option that can never pass was the old dead end. The
        # answer step now refuses it and names both ways to make it real.
        with self.assertRaises(gates.GateError) as ctx:
            self._answer(asset_policy="minimax-authorized")
        self.assertEqual(ctx.exception.code, "MINIMAX_NOT_AVAILABLE")
        self.assertIn("ADR-014", ctx.exception.detail)

    def test_avatar_bookends_need_explicit_yes_no_and_quota(self):
        with self.assertRaises(gates.GateError) as ctx:
            gates.write_intent(self.project, **{**INTENT_KW, "avatar_intro": "",
                                                "avatar_outro": ""}, root=ROOT)
        self.assertEqual(ctx.exception.code, "AVATAR_DECISION_REQUIRED")
        with self.assertRaises(gates.GateError) as ctx:
            gates.write_intent(self.project, **{**INTENT_KW, "avatar_intro": "yes",
                                                "avatar_quota_budget": None}, root=ROOT)
        self.assertEqual(ctx.exception.code, "AVATAR_QUOTA_REQUIRED")

    def test_named_reviewer_and_opinion_are_mandatory(self):
        with self.assertRaises(gates.GateError) as ctx:
            gates.write_intent(self.project, **{**INTENT_KW, "reviewer": ""}, root=ROOT)
        self.assertEqual(ctx.exception.code, "REVIEWER_REQUIRED")


class EntrypointTests(FixtureCase):
    def test_run_refuses_producer_when_a_gate_is_open(self):
        args = SimpleNamespace(project=str(self.project), mode="STRICT", dry_run=False)
        with mock.patch("produce_video.produce") as producer, redirect_stdout(io.StringIO()):
            code = make_content.cmd_run(args)
        self.assertEqual(code, 4)
        producer.assert_not_called()

    def test_run_dry_run_passes_when_gates_are_closed(self):
        self._answer()
        args = SimpleNamespace(project=str(self.project), mode="STRICT", dry_run=True)
        with redirect_stdout(io.StringIO()) as stream:
            code = make_content.cmd_run(args)
        self.assertEqual(code, 0)
        self.assertIn("PREFLIGHT_PASS_DRY_RUN", stream.getvalue())

    def test_check_command_exit_code(self):
        args = SimpleNamespace(project=str(self.project))
        with redirect_stdout(io.StringIO()):
            self.assertEqual(make_content.cmd_check(args), 4)
        self._answer()
        with redirect_stdout(io.StringIO()):
            self.assertEqual(make_content.cmd_check(args), 0)


    def test_l1_video_refused_before_materialization(self):
        self._answer()
        args = SimpleNamespace(project=str(self.project), mode="STRICT", dry_run=False, lane="L1")
        with mock.patch.object(gates, "ensure_inputs") as materialize, \
                mock.patch("produce_video.produce") as producer, redirect_stdout(io.StringIO()) as stream:
            code = make_content.cmd_run(args)
        self.assertEqual(code, 4)
        self.assertIn("EDITORIAL_LANE_FORMAT", stream.getvalue())
        materialize.assert_not_called()
        producer.assert_not_called()

    def test_l2_refuses_h3_and_l3_keeps_existing_gates(self):
        self._answer(avatar_intro="yes", avatar_quota_budget="7")
        args = SimpleNamespace(project=str(self.project), mode="STRICT", dry_run=False, lane="L2")
        with mock.patch.object(gates, "ensure_inputs") as materialize, redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(make_content.cmd_run(args), 4)
        self.assertIn("EDITORIAL_LANE_MEDIA_SCOPE", stream.getvalue())
        materialize.assert_not_called()
        self.assertEqual(make_content.require_editorial_lane(self.project, "L3")["lane"], "L3")

    def test_l2_still_uses_existing_preflight(self):
        self._answer()
        args = SimpleNamespace(project=str(self.project), mode="STRICT", dry_run=True, lane="L2")
        with redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(make_content.cmd_run(args), 0)
        out = json.loads(stream.getvalue())
        self.assertEqual(out["check"]["editorial_lane"]["lane"], "L2")
        self.assertFalse(out["check"]["editorial_lane"]["publish_authorized"])


class RuntimeReadinessTests(FixtureCase):
    def test_missing_provider_keys_block_before_render(self):
        self._answer()
        with mock.patch.object(gates, "_env_has", return_value=False):
            report = gates.check(self.project, root=ROOT)
        gate = next(r for r in report["gates"] if r["gate"] == "runtime_readiness")
        self.assertFalse(gate["ok"])
        joined = " ".join(gate["problems"])
        self.assertIn("MINIMAX", joined)
        self.assertIn("SILICONFLOW", joined)
        self.assertFalse(report["ok"])

    def test_motion_without_source_refs_is_not_executable(self):
        self._answer()
        (self.project / "sources" / "source-refs.json").unlink()
        gate = next(r for r in gates.check(self.project, root=ROOT)["gates"]
                    if r["gate"] == "runtime_readiness")
        self.assertFalse(gate["ok"])
        self.assertTrue(any("source-refs.json" in p for p in gate["problems"]))

    def test_graphic_line_gets_its_own_gate_set(self):
        self._answer()
        (self.project / "script" / "script.json").unlink()
        _write(self.project / "graphic-input.json", {"title": "graphic", "images": []})
        report = gates.check(self.project, root=ROOT)
        self.assertFalse(report["ok"])
        self.assertEqual(report.get("format"), "GRAPHIC_TEXT")
        seen = [row["gate"] for row in report["gates"]]
        self.assertIn("asset_rights", seen)
        self.assertNotIn("format", seen)


class HostProbeTests(unittest.TestCase):
    """The host-runtime probes must report absence truthfully.

    These are the seams every other test stubs out; testing them here keeps the
    "gate logic is hermetic, probes are environment checks" contract honest.
    """

    def test_motion_probe_is_false_when_discovery_raises(self):
        import types

        fake = types.ModuleType("contentops.media.huashu_runtime")

        def _raise(root=None):
            raise RuntimeError("runtime absent")

        fake.find_runtime = _raise
        with mock.patch.dict(sys.modules, {"contentops.media.huashu_runtime": fake}):
            self.assertFalse(gates._motion_runtime_present(ROOT))

    def _write_pin_registry(self, root: Path, *, active: str = "v0.3.0") -> None:
        import json

        (root / "runtime").mkdir(parents=True, exist_ok=True)
        (root / "runtime" / "easel-pins.json").write_text(json.dumps({
            "schema": "contentops.easel-pins/v1",
            "active": active,
            "engines": {
                "v0.3.0": {
                    "role": "production",
                    "repo": "https://github.com/ZJU-REAL/Easel.git",
                    "tag": "v0.3.0",
                    "commit": "bb3c8ff0463f36c202454d74171682ba6e470cb1",
                    "layout": "builtin",
                    "skill_root": "skills/builtin",
                    "root": ".runtime/easel-v030",
                    "installed": True,
                    "license": "Apache-2.0",
                    "repo_id": "ZJU-REAL/Easel",
                },
                "v0.2.1": {
                    "role": "rollback",
                    "repo": "https://github.com/ZJU-REAL/Easel.git",
                    "tag": "v0.2.1",
                    "commit": "3fe2d9904c1619281ef57f81d9ee0b7854998399",
                    "layout": "openclaw",
                    "skill_root": "skills/openclaw",
                    "root": ".runtime/easel",
                    "installed": True,
                    "license": "Apache-2.0",
                    "repo_id": "ZJU-REAL/Easel",
                },
            },
        }), encoding="utf-8")

    def test_graphic_validator_probe_resolves_the_active_pin(self):
        # The probe used to test .runtime/easel/skills/openclaw — the rollback
        # tree — which is exactly why a green gate could not prove the v0.3.0
        # production engine existed. It must follow the active pin now.
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            self._write_pin_registry(root, active="v0.3.0")
            self.assertFalse(gates._graphic_validator_present(root))

            rollback = (root / ".runtime" / "easel" / "skills" / "openclaw"
                        / "gzh-design" / "scripts" / "validate_gzh_html.py")
            rollback.parent.mkdir(parents=True)
            rollback.write_text("# rollback stub\n", encoding="utf-8")
            self.assertFalse(
                gates._graphic_validator_present(root),
                "the v0.2.1 rollback tree must not satisfy the graphic runtime gate",
            )

            production = (root / ".runtime" / "easel-v030" / "skills" / "builtin"
                          / "gzh-design" / "scripts" / "validate_gzh_html.py")
            production.parent.mkdir(parents=True)
            production.write_text("# production stub\n", encoding="utf-8")
            self.assertTrue(gates._graphic_validator_present(root))

            self.assertEqual(
                gates._graphic_runtime(root),
                (root / ".runtime" / "easel-v030", "builtin"),
            )

    def test_graphic_validator_probe_fails_closed_without_a_pin(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            validator = (root / ".runtime" / "easel-v030" / "skills" / "builtin"
                         / "gzh-design" / "scripts" / "validate_gzh_html.py")
            validator.parent.mkdir(parents=True)
            validator.write_text("# unregistered engine\n", encoding="utf-8")
            self.assertFalse(
                gates._graphic_validator_present(root),
                "an engine directory without a pin registry is not a resolved runtime",
            )

    def test_graphic_validator_probe_ignores_a_mismatched_layout(self):
        # The pin says builtin; a gzh-design sitting only in openclaw must not
        # satisfy it, or the gate and the renderer resolve different layers.
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            self._write_pin_registry(root, active="v0.3.0")
            wrong_layer = (root / ".runtime" / "easel-v030" / "skills" / "openclaw"
                           / "gzh-design" / "scripts" / "validate_gzh_html.py")
            wrong_layer.parent.mkdir(parents=True)
            wrong_layer.write_text("# wrong layout\n", encoding="utf-8")
            self.assertFalse(gates._graphic_validator_present(root))


class GraphicLineTests(FixtureCase):
    def setUp(self):
        super().setUp()
        (self.project / "script" / "script.json").unlink()
        (self.project / "script" / "claims.json").unlink()
        (self.project / "sources" / "assets.json").unlink()
        (self.project / "assets" / "images").mkdir(parents=True)
        (self.project / "assets" / "images" / "a.png").write_bytes(b"png")
        _write(self.project / "assets" / "a.rights.json",
               {"schema": "contentops.media-rights-review/v1",
                "license_id": "OWNED-BY-OPERATOR", "source_url": "OWNED",
                "reviewed_by": "Test", "reviewed_at": "2026-11-12"})
        (self.project / "draft.md").write_text(
            "# Draft\n\n[LoRA](https://arxiv.org/abs/2106.09685)\n"
            "[QLoRA](https://arxiv.org/abs/2305.14314)\n"
            "[Rules](https://github.com/Xander-Xai/X-SuperPlay-ContentOps)\n",
            encoding="utf-8")
        _write(self.project / "graphic-input.json", {
            "title": "Graphic", "platform_id": "wechat_article",
            "draft": "draft.md", "images": [{
                "asset_id": "a", "path": "assets/images/a.png", "alt": "alt text",
                "rights": {"license_id": "OWNED-BY-OPERATOR",
                           "source_url": "OWNED", "reviewed_by": "Test",
                           "reviewed_at": "2026-11-12",
                           "review_evidence": "assets/a.rights.json"}}]})
        self._approve()

    def test_same_rights_cleared_visual_reaches_graphic_and_video_without_provider(self):
        from PIL import Image, ImageDraw
        from hashlib import sha256
        from contentops.graphic.package import _images
        from contentops.media.rights_gate import RightsError, validate_request_rights
        from contentops.workflow.m5_asset_stage import stage_assets

        fixture = json.loads((self.project / "graphic-input.json").read_text(encoding="utf-8"))["images"][0]
        image = self.project / fixture["path"]
        raster = Image.new("RGB", (128, 72), "white")
        ImageDraw.Draw(raster).rectangle((0, 0, 63, 71), fill="navy")
        raster.save(image)
        graphic = _images(self.project, [fixture])[0]
        _write(self.project / "sources" / "assets.json", {"assets": [{
            "id": graphic["asset_id"], "repo_path": graphic["path"], "sha256": graphic["sha256"],
            "permission": "OWNED", "rights": fixture["rights"],
        }]})
        video = stage_assets(self.project, repo_root=self.project,
                             blocked_error=ValueError, file_sha=lambda p: sha256(p.read_bytes()).hexdigest(),
                             validate_rights=validate_request_rights, rights_error_type=RightsError,
                             write_json=_write)
        self.assertEqual(video["a"]["verified_sha256"], graphic["sha256"])
        self.assertEqual(graphic["alt"], fixture["alt"])

    def test_graphic_default_batch_does_not_include_opt_in_x(self):
        import graphic_offline
        from contentops.platforms import graphic_specs

        targets = graphic_specs.DELIVERY_GRAPHIC_IDS
        self.assertEqual(len(targets), 6)
        self.assertNotIn("x", targets)
        self.assertEqual(graphic_specs.spec("x")["production_line"], "GRAPHIC_TEXT")
        with mock.patch.object(graphic_offline, "build", return_value={}) as export, redirect_stdout(io.StringIO()):
            self.assertEqual(graphic_offline.main(["--project", str(self.project)]), 0)
        self.assertEqual(export.call_args.args[2], targets)

    def test_graphic_all_gates_pass(self):
        self._answer()
        report = gates.check(self.project, root=ROOT)
        failed = [row for row in report["gates"] if not row["ok"]]
        self.assertTrue(report["ok"], f"unexpected: {failed}")
        self.assertEqual(report["format"], "GRAPHIC_TEXT")

    def test_graphic_answer_never_asks_for_or_writes_video_parameters(self):
        # A 图文 project has no avatar, narration, motion backend or BGM. An
        # operator must be able to record the intent with only the answers the
        # graphic line actually consumes.
        out = io.StringIO()
        with redirect_stdout(out):
            code = make_content.main([
                "answer", "--project", str(self.project),
                "--account", "explorer", "--asset-policy", "supplement",
                "--reviewer", "Reviewer", "--opinion", "graphic answer"])
        self.assertEqual(code, 0, out.getvalue())
        intent = gates.load_intent(self.project)
        self.assertEqual(intent["motion_backend"], "none")
        self.assertEqual(intent["narration"], "sapi")
        self.assertEqual(intent["avatar_intro"], "no")
        self.assertEqual(intent["avatar_outro"], "no")
        self.assertIsNone(intent["avatar_quota_budget"])
        self.assertNotIn("motion:",
                         (self.project / "project.yaml").read_text(encoding="utf-8"))

    def test_graphic_copy_review_binds_to_the_draft(self):
        self._answer()
        (self.project / "draft.md").write_text("# Draft changed\n", encoding="utf-8")
        report = gates.check(self.project, root=ROOT)
        gate = next(row for row in report["gates"] if row["gate"] == "copy_review")
        self.assertFalse(gate["ok"])

    def test_graphic_needs_alt_and_rights(self):
        self._answer()
        _write(self.project / "graphic-input.json", {
            "title": "Graphic", "images": [{"asset_id": "a", "path": "assets/images/a.png"}]})
        report = gates.check(self.project, root=ROOT)
        gate = next(row for row in report["gates"] if row["gate"] == "asset_rights")
        self.assertFalse(gate["ok"])

    def test_run_routes_to_the_graphic_producer_not_m5(self):
        # The 2026-11-12 acceptance bug: five green graphic gates, then
        # produce_video blocked the run at M5's brief gate.
        self._answer()
        args = SimpleNamespace(project=str(self.project), mode="STRICT", dry_run=False)
        with mock.patch.object(
                make_content, "_produce_graphic",
                return_value={"state": "AWAITING_MANUAL_REVIEW",
                              "package": "receipts/graphic-package.json"}) as graphic, \
                mock.patch("produce_video.produce") as producer, \
                redirect_stdout(io.StringIO()):
            code = make_content.cmd_run(args)
        graphic.assert_called_once()
        producer.assert_not_called()
        self.assertEqual(code, 0)  # The local package completed; human review is still pending.

    def test_produce_graphic_builds_the_manual_package(self):
        handoff = self.project / "receipts" / "bundle-handoff-graphic_text.json"
        _write(handoff, {"schema": "contentops.bundle-handoff/v1",
                         "bundle_id": "CB-TEST", "bundle_sha256": "0" * 64,
                         "bundle_path": "bundle.json", "bundle_scope": "repo",
                         "content_format": "GRAPHIC_TEXT",
                         "project_slug": self.project.name,
                         "state": "READY_FOR_MANUAL_PACKAGE", "blockers": [],
                         "production_ready": False, "publish_authorized": False})
        (self.project / "bundle.json").write_text("{}", encoding="utf-8")
        with mock.patch("contentops.graphic.build_package",
                        return_value={"status": "AWAITING_MANUAL_REVIEW"}) as build, \
                mock.patch("contentops.graphic.write_package") as write:
            result = make_content._produce_graphic(self.project, {})
        build.assert_called_once()
        write.assert_called_once()
        self.assertEqual(result["state"], "AWAITING_MANUAL_REVIEW")


class QcReceiptProtectionTests(FixtureCase):
    def _current_pass_receipt(self):
        _write(self.project / "receipts" / "qc-report-demo.json", {
            "schema": "contentops.qc-canonical/v1", "currency": "CURRENT",
            "overall": "PASS", "graded_target": "project://final/demo.mp4",
            "checks": [{"id": "file_size", "ok": True},
                       {"id": "resolution", "ok": True},
                       {"id": "audio_present", "ok": True}]})

    def test_bare_slug_refused_without_writing_a_receipt(self):
        self._current_pass_receipt()
        before = (self.project / "receipts" / "qc-report-demo.json").read_bytes()
        with redirect_stdout(io.StringIO()):
            result = qc_video.qc(self.project, target="demo")
        self.assertEqual(result["state"], "BLOCKED")
        self.assertIn("QC_TARGET_INVALID", result["reason"])
        self.assertEqual((self.project / "receipts" / "qc-report-demo.json").read_bytes(),
                         before)

    def test_missing_render_cannot_overwrite_current_pass(self):
        self._current_pass_receipt()
        before = (self.project / "receipts" / "qc-report-demo.json").read_bytes()
        with redirect_stdout(io.StringIO()):
            result = qc_video.qc(self.project, target="demo.mp4")
        self.assertEqual(result["state"], "BLOCKED")
        self.assertIn("QC_RECEIPT_PROTECTED", result["reason"])
        self.assertEqual((self.project / "receipts" / "qc-report-demo.json").read_bytes(),
                         before)

    def test_engine_name_resolves_to_mp4(self):
        self._current_pass_receipt()
        with mock.patch.object(qc_video, "_emit",
                               return_value={"state": "OK"}) as emit, \
                redirect_stdout(io.StringIO()):
            result = qc_video.qc(self.project, target="easel")
        self.assertNotIn("QC_TARGET_INVALID", result.get("reason", ""))
        graded_path = emit.call_args[0][1][0]["path"]
        self.assertTrue(graded_path.endswith("easel.mp4"), graded_path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
