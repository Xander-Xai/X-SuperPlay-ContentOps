#!/usr/bin/env python3
"""Regression tests for the stable production entry and its fail-closed gates.

Run standalone (no pytest): python tests/test_production_gates.py

All fixtures are throwaway temp directories. No provider, no network, no
render and no real project is touched.
"""

from __future__ import annotations

import base64
import io
import json
import os
import hashlib
import shutil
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


def _seed_intent(project: Path, pipeline: str = "VIDEO") -> dict:
    """The router-shaped intent this fixture's research is done against."""
    intent = {
        "schema": preresearch.INTENT_SCHEMA,
        "account_id": "x-superplay-1024",
        "account_profile_version": "acc-x-superplay-1024@v3",
        "route_mode": "USER_TOPIC",
        "topic": "Regression fixture topic",
        "evidence_status": "verification_required",
        "approval_status": "pending",
        "target_pipeline": pipeline,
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


def _seed_preresearch(project: Path, pipeline: str = "VIDEO") -> None:
    """Give a fixture a signed, current pre-copy research package."""
    _seed_intent(project, pipeline)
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
    (project / preresearch.AUTHOR_DIRECTION).write_text(json.dumps({
        "schema": preresearch.AUTHOR_SCHEMA, "audience": "Synthetic fixture audience",
        "thesis": "Synthetic statement for a test", "basis": "Fixture inputs only",
        "boundary": "No real operating claims", "confirmed_by_author": True,
        "intent_sha256": hashlib.sha256((project / preresearch.INTENT_FILE).read_bytes()).hexdigest(),
    }), encoding="utf-8")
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

    def test_video_completion_still_depends_on_its_own_qc_state(self):
        self._answer()
        for state, expected in (("QC_PASSED", 0), ("QC_WARN_HISTORICAL", 1),
                                ("AWAITING_MANUAL_REVIEW", 1)):
            with self.subTest(state=state), mock.patch("produce_video.produce",
                    return_value={"state": state}), redirect_stdout(io.StringIO()) as out:
                code = make_content.main(["run", "--project", str(self.project)])
            self.assertEqual(code, expected)
            report = json.loads(out.getvalue())
            self.assertEqual(report["producer_state"], state)
            self.assertNotIn("package", report)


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


class ContentFirstTests(FixtureCase):
    def _run(self):
        return make_content.cmd_run(SimpleNamespace(
            project=str(self.project), mode="STRICT", dry_run=False))

    def _check(self):
        # Use the real command parser and dispatch, with no provider credentials.
        with redirect_stdout(io.StringIO()) as stream:
            status = make_content.main(["content-check", "--project", str(self.project)])
        return status, json.loads(stream.getvalue())

    def test_research_gate_short_circuits_copy_and_writes(self):
        (self.project / preresearch.RECEIPT).unlink()
        with mock.patch.object(gates, "_copy_review_state") as copy, \
                mock.patch.object(gates, "ensure_inputs") as bootstrap, \
                mock.patch("produce_video.produce") as producer, \
                redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(self._run(), 4)
        result = json.loads(stream.getvalue())
        self.assertEqual(result["state"], "AWAITING_APPROVAL")
        self.assertEqual([r["stage"] for r in result["stages"]], ["precopy_research"])
        copy.assert_not_called()
        bootstrap.assert_not_called()
        producer.assert_not_called()
        self.assertFalse((self.project / "receipts" / "inputs-bootstrap.json").exists())

    def test_stale_research_or_copy_blocks_even_with_a_production_intent(self):
        self._answer()
        changes = (self.project / preresearch.RESEARCH_DIR / "outline.md",
                   self.project / "script" / "script.json")
        for path in changes:
            with self.subTest(path=path.name):
                before = path.read_bytes()
                path.write_bytes(before + b"\n ")
                try:
                    with mock.patch.object(gates, "ensure_inputs") as bootstrap, \
                            mock.patch("produce_video.produce") as producer, \
                            redirect_stdout(io.StringIO()) as stream:
                        self.assertEqual(self._run(), 4)
                    report = json.loads(stream.getvalue())
                    self.assertEqual(report["state"], "STALE")
                    bootstrap.assert_not_called()
                    producer.assert_not_called()
                finally:
                    path.write_bytes(before)

    def test_missing_copy_cannot_be_approved_from_empty_scaffold(self):
        (self.project / "script" / "script.json").unlink()
        self._approve()
        code, report = self._check()
        self.assertEqual(code, 4)
        self.assertEqual(report["state"], "COPY_MISSING")
        self.assertFalse(report["publish_authorized"])

    def test_content_check_is_read_only_without_media_runtime_or_intent(self):
        before = {p.relative_to(self.project): p.read_bytes()
                  for p in self.project.rglob("*") if p.is_file()}
        with mock.patch.object(gates, "runtime_readiness") as runtime, \
                mock.patch.object(gates, "ensure_inputs") as bootstrap:
            code, report = self._check()
        self.assertEqual(code, 0)
        self.assertEqual(report["state"], "CONTENT_APPROVED")
        self.assertEqual([r["stage"] for r in report["stages"]],
                         ["precopy_research", "copy_input", "evidence_links", "copy_review"])
        self.assertFalse(report["production_ready"] or report["publish_authorized"])
        runtime.assert_not_called()
        bootstrap.assert_not_called()
        after = {p.relative_to(self.project): p.read_bytes()
                 for p in self.project.rglob("*") if p.is_file()}
        self.assertEqual(before, after)

    def test_missing_evidence_allows_only_legacy_bootstrap_after_copy_is_approved(self):
        self._answer()
        (self.project / "00_brief" / "evidence-pack.json").unlink()
        code, report = self._check()
        self.assertEqual(code, 4)
        self.assertEqual(report["state"], "EVIDENCE_PACK_MISSING")
        self.assertFalse(report["bootstrap_allowed"])
        pending = gates.check_content(self.project, before_bootstrap=True)
        self.assertFalse(pending["ok"])
        self.assertTrue(pending["bootstrap_allowed"])
        self.assertEqual(pending["stages"][2]["state"], "PENDING_BOOTSTRAP")
        # An unsigned draft cannot even reach legacy bootstrap.
        (self.project / copy_review.RECORD).unlink()
        with mock.patch.object(gates, "ensure_inputs") as bootstrap, \
                mock.patch("produce_video.produce") as producer, redirect_stdout(io.StringIO()):
            self.assertEqual(self._run(), 4)
        bootstrap.assert_not_called()
        producer.assert_not_called()
        # With signed content, bootstrap is allowed but still cannot render
        # without the citations that the full production gate requires.
        self._approve()
        with mock.patch.object(gates, "ensure_inputs", wraps=gates.ensure_inputs) as bootstrap, \
                mock.patch("produce_video.produce") as producer, redirect_stdout(io.StringIO()):
            self.assertEqual(self._run(), 4)
        bootstrap.assert_called_once()
        producer.assert_not_called()

    def test_malformed_evidence_item_returns_blocker_not_exception(self):
        _write(self.project / "00_brief" / "evidence-pack.json", {"items": [42]})
        code, report = self._check()
        self.assertEqual(code, 4)
        self.assertEqual(report["state"], "EVIDENCE_INCOMPLETE")
        self.assertFalse(report["bootstrap_allowed"])


class RehearsalTests(FixtureCase):
    def setUp(self):
        super().setUp()
        # Exercise the real trusted project resolver using the sandbox layout.
        configured = Path(self.tmp.name) / "workspace" / "demo"
        configured.parent.mkdir()
        self.project.rename(configured)
        self.project = configured
        env = mock.patch.dict("os.environ", {"CONTENTOPS_OUTPUT_ROOT": self.tmp.name})
        env.start()
        self.addCleanup(env.stop)
        self.master = self.project / "script" / "master.md"
        self.master.write_text(
            "# Self-attention\n\n取第一个 token 的查询，与两个键做点积，"
            "除以根号 d_k。对该行做 softmax，再用这组权重加权两个 value。\n",
            encoding="utf-8")

    def _cli(self, command="rehearse", *flags, note=""):
        with mock.patch("sys.stdin", io.StringIO(note)), redirect_stdout(io.StringIO()) as stream:
            code = make_content.main([command, "--project", str(self.project), *flags])
        return code, json.loads(stream.getvalue())

    def _files(self):
        return {p.relative_to(self.project): p.read_bytes()
                for p in self.project.rglob("*") if p.is_file()}

    def test_video_rehearsal_is_read_only_and_unsigned_copy_cannot_produce(self):
        (self.project / copy_review.RECORD).unlink()
        self._answer()
        before = self._files()
        with mock.patch.object(gates, "ensure_inputs") as bootstrap, \
                mock.patch.object(gates, "runtime_readiness") as runtime, \
                mock.patch("produce_video.produce") as producer:
            code, preview = self._cli()
            self.assertEqual(code, 0)
            self.assertEqual(preview["state"], "REHEARSAL_LOCAL_ONLY")
            self.assertEqual(preview["format"], "VIDEO")
            self.assertIn("对该行做 softmax", preview["excerpt"])
            self.assertFalse(preview["production_ready"] or preview["publish_authorized"])
            self.assertEqual(self._files(), before)
            result, report = self._cli("run")
            self.assertEqual((result, report["state"]), (4, "NOT_REVIEWED"))
        bootstrap.assert_not_called()
        runtime.assert_not_called()
        producer.assert_not_called()

    def test_feedback_revision_invalidates_previous_review_and_preview(self):
        self._answer()
        self._approve()
        self.assertEqual(self._cli("content-check")[0], 0)
        _, preview = self._cli()
        before = self._files()
        code, feedback = self._cli(
            "rehearse", "--for-preview", preview["preview_id"],
            note="先说明 Q·K 是匹配分，不是权重。")
        self.assertEqual((code, feedback["state"]), (0, "REHEARSAL_FEEDBACK_LOCAL"))
        self.assertIn("不是权重", feedback["feedback"])
        self.assertEqual(self._files(), before)
        self.master.write_text(self.master.read_text(encoding="utf-8").replace(
            "与两个键做点积，", "与两个键做点积，得到的是匹配分，不是权重。然后"),
            encoding="utf-8")
        stale, report = self._cli("rehearse", "--for-preview", preview["preview_id"],
                                  note="不要将旧反馈绑定到新稿")
        self.assertEqual((stale, report["code"]), (4, "REHEARSAL_STALE"))
        self.assertNotIn("excerpt", report)
        with mock.patch.object(gates, "ensure_inputs") as bootstrap, \
                mock.patch("produce_video.produce") as producer:
            code, report = self._cli("run")
        self.assertEqual((code, report["state"]), (4, "STALE"))
        bootstrap.assert_not_called()
        producer.assert_not_called()
        self._approve()  # Test fixture's simulated reviewer, not real authorization.
        self.assertEqual(self._cli("content-check")[0], 0)

    def test_graphic_tool_demo_has_local_preview_before_materialization(self):
        _seed_preresearch(self.project, "TEXT_ARTICLE")
        (self.project / "script" / "script.json").unlink()
        (self.project / "00_brief" / "evidence-pack.json").unlink()
        (self.project / copy_review.RECORD).unlink()
        draft = self.project / "draft.md"
        draft.write_text("# Git 工具演示\n\n在一次性仓库里先创建 readme.txt；"
                         "git status --short 在未跟踪时显示 ??，"
                         "把对应规则写入 .gitignore 后，用 git check-ignore -v 看是哪里生效。\n",
                         encoding="utf-8")
        before = self._files()
        with mock.patch.object(make_content, "_produce_graphic") as producer:
            code, preview = self._cli()
        self.assertEqual((code, preview["format"]), (0, "GRAPHIC_TEXT"))
        self.assertEqual(preview["source"], "draft.md")
        self.assertIn("git check-ignore -v", preview["excerpt"])
        self.assertEqual(self._files(), before)
        producer.assert_not_called()

    def test_rehearsal_blocks_changed_research_even_after_previous_preview(self):
        _, preview = self._cli()
        outline = self.project / preresearch.OUTLINE_FILE
        outline.write_text(outline.read_text(encoding="utf-8") + "\n- narrow the claim\n",
                           encoding="utf-8")
        code, report = self._cli()
        self.assertEqual((code, report["code"]), (4, "REHEARSAL_RESEARCH_REQUIRED"))
        self.assertNotIn("excerpt", report)
        preresearch.approve(self.project, reviewer="Test", opinion="changed scope in fixture")
        code, report = self._cli("rehearse", "--for-preview", preview["preview_id"],
                                 note="prior research review")
        self.assertEqual((code, report["code"]), (4, "REHEARSAL_STALE"))

    def test_notes_cannot_cross_matching_projects_or_concurrent_edits(self):
        _, preview = self._cli()
        duplicate = self.project.parent / "other-project"
        shutil.copytree(self.project, duplicate)
        with redirect_stdout(io.StringIO()) as stream:
            code = make_content.main(["rehearse", "--project", str(duplicate),
                                      "--for-preview", preview["preview_id"]])
        self.assertEqual((code, json.loads(stream.getvalue())["code"]),
                         (4, "REHEARSAL_STALE"))
        def change_while_reading(_):
            with self.master.open("a", encoding="utf-8") as out:
                out.write("\nThe copy changed before stdin completed.")
            return "late feedback"
        with mock.patch("sys.stdin") as stdin, redirect_stdout(io.StringIO()) as stream:
            stdin.read.side_effect = change_while_reading
            code = make_content.main(["rehearse", "--project", str(self.project),
                                      "--for-preview", preview["preview_id"]])
        report = json.loads(stream.getvalue())
        self.assertEqual((code, report["code"]), (4, "REHEARSAL_STALE"))
        self.assertNotIn("feedback", report)

    def test_project_input_symlink_does_not_expose_unrelated_file(self):
        other = Path(self.tmp.name) / "unrelated.txt"
        other.write_text("fixture content outside the project", encoding="utf-8")
        self.master.unlink()
        try:
            self.master.symlink_to(other)
        except OSError as exc:
            self.skipTest(f"host does not permit symlinks: {exc}")
        code, report = self._cli()
        self.assertEqual((code, report["code"]), (4, "REHEARSAL_LOCAL_FILES_ONLY"))
        self.assertNotIn("excerpt", report)

    def test_blank_draft_outside_project_and_truncated_feedback_are_not_accepted(self):
        code, preview = self._cli()
        self.assertEqual(code, 0)
        code, report = self._cli("rehearse", "--for-preview", preview["preview_id"], note=" " * 601 + "long note")
        self.assertEqual((code, report["code"]), (4, "REHEARSAL_FEEDBACK_REQUIRED"))
        self.master.write_text("# Heading only\n", encoding="utf-8")
        code, report = self._cli()
        self.assertEqual((code, report["code"]), (4, "REHEARSAL_COPY_REQUIRED"))
        with redirect_stdout(io.StringIO()) as stream:
            code = make_content.main(["rehearse", "--project", self.tmp.name])
        self.assertEqual((code, json.loads(stream.getvalue())["code"]),
                         (4, "REHEARSAL_PROJECT_REQUIRED"))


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
        _seed_preresearch(self.project, "TEXT_ARTICLE")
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

    def test_graphic_validator_probe_tracks_file_presence(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            self.assertFalse(gates._graphic_validator_present(root))
            validator = (root / ".runtime" / "easel" / "skills" / "openclaw"
                         / "gzh-design" / "scripts" / "validate_gzh_html.py")
            validator.parent.mkdir(parents=True, exist_ok=True)
            validator.write_text("# stub validator\n", encoding="utf-8")
            self.assertFalse(gates._graphic_validator_present(root))
            for name in ("wrap_preview.py", "component_lint.py"):
                (validator.parent / name).write_text("# fixture only\n", encoding="utf-8")
            self.assertTrue(gates._graphic_validator_present(root))


class VideoSourceBytesTests(FixtureCase):
    def _evidence(self, root, source):
        import hashlib

        rel = source.relative_to(root).as_posix()
        _write(self.project / "sources/source-refs.json", {
            "schema": "contentops.m5-source-refs/v1",
            "refs": [{"id": "source", "path": rel, "type": "repo_doc",
                      "title": "Fixture", "permission": "CREATED_BY_OWNER"}],
        })
        _write(self.project / "script/claims.json", {
            "schema": "contentops.claim-ledger/v1",
            "claims": [{"id": claim, "text": "Fixture", "artifacts": ["source"], "quotes": [quote]}
                       for claim, quote in (("a", "First excerpt"), ("b", "Second excerpt"))],
        })
        (self.project / "script/master.md").write_text(
            "[a](https://example.org/source) [b](https://example.org/source)", encoding="utf-8")
        pack = {"items": [{"evidence_id": "source", "url": "https://example.org/source",
                           "sha256": hashlib.sha256(source.read_bytes()).hexdigest()}]}
        _write(self.project / "00_brief/evidence-pack.json", pack)
        return pack

    def test_factual_video_source_bytes_valid_stale_missing_and_unresolved(self):
        root = Path(self.tmp.name)
        source = root / "synthetic-source.md"
        source.write_text("First excerpt. Second excerpt.", encoding="utf-8")
        pack = self._evidence(root, source)
        self.assertTrue(gates.evidence_links(self.project, root=root)["ok"])
        source.write_text("First excerpt. Second excerpt. Revised.", encoding="utf-8")
        self.assertEqual(gates.evidence_links(self.project, root=root)["state"], "EVIDENCE_SOURCE_STALE")
        source.unlink()
        self.assertEqual(gates.evidence_links(self.project, root=root)["state"], "EVIDENCE_SOURCE_INVALID")
        pack["items"][0]["sha256"] = "invalid"
        _write(self.project / "00_brief/evidence-pack.json", pack)
        self.assertEqual(gates.evidence_links(self.project, root=root)["state"], "EVIDENCE_SOURCE_INVALID")
        sidecar = self.project / "sources/source-refs.json"
        sidecar.unlink()
        self.assertEqual(gates.evidence_links(self.project, root=root)["state"], "EVIDENCE_SOURCE_MISSING")
        archive = copy_review.status(self.project)
        self.assertNotIn("EVIDENCE_SOURCE_MISSING", str(archive))

    def test_actual_content_check_blocks_stale_video_source_even_after_fixture_copy_review(self):
        from process_utils import hidden_run

        pack = self._evidence(ROOT, ROOT / "docs/RUNBOOK.md")
        self._answer()
        self._approve()

        def content_check():
            result = hidden_run([sys.executable, str(ROOT / "scripts/make_content.py"),
                                 "check", "--project", str(self.project)],
                                capture_output=True, text=True, encoding="utf-8", timeout=45)
            self.assertTrue(result.stdout, result.stderr)
            return result.returncode, json.loads(result.stdout)

        _, report = content_check()
        evidence = next(row for row in report["gates"] if row["gate"] == "evidence_links")
        self.assertTrue(evidence["ok"], report)
        pack["items"][0]["sha256"] = "a" * 64
        _write(self.project / "00_brief/evidence-pack.json", pack)
        code, report = content_check()
        self.assertEqual(code, 4, report)
        self.assertIn("EVIDENCE_SOURCE_STALE", json.dumps(report))
        self.assertEqual(copy_review.status(self.project)["state"], "APPROVED")


class GraphicLineTests(FixtureCase):
    def setUp(self):
        super().setUp()
        _seed_preresearch(self.project, "TEXT_ARTICLE")
        (self.project / "script" / "script.json").unlink()
        (self.project / "script" / "claims.json").unlink()
        (self.project / "sources" / "assets.json").unlink()
        (self.project / "assets" / "images").mkdir(parents=True)
        (self.project / "assets" / "images" / "a.png").write_bytes(base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
            "YAAAAAYAAjCB0C8AAAAASUVORK5CYII="))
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
            "title": "图文审阅", "platform_id": "wechat_article",
            "draft": "draft.md", "images": [{
                "asset_id": "a", "path": "assets/images/a.png", "alt": "alt text",
                "rights": {"license_id": "OWNED-BY-OPERATOR",
                           "source_url": "OWNED", "reviewed_by": "Test",
                           "reviewed_at": "2026-11-12",
                           "review_evidence": "assets/a.rights.json"}}]})
        self._approve()

    def test_signed_graphic_route_before_output_and_after_conflicting_video_file(self):
        (self.project / "draft.md").unlink()
        (self.project / "graphic-input.json").unlink()
        first = gates.check_content(self.project)
        self.assertEqual((first["format"], first["state"]), ("GRAPHIC_TEXT", "COPY_MISSING"))
        _write(self.project / "script/script.json", {"lines": []})
        second = gates.check_content(self.project, before_bootstrap=True)
        self.assertEqual(second["state"], "CONTENT_ROUTE_CONFLICT")
        self.assertFalse(second["bootstrap_allowed"])

    def test_run_route_conflict_never_bootstraps_or_dispatches_a_producer(self):
        self._answer()
        _write(self.project / "script/script.json", {"lines": []})
        with mock.patch.object(gates, "ensure_inputs") as bootstrap, \
                mock.patch.object(make_content, "_produce_graphic") as graphic, \
                mock.patch("produce_video.produce") as video, redirect_stdout(io.StringIO()) as stream:
            code = make_content.main(["run", "--project", str(self.project)])
        report = json.loads(stream.getvalue())
        self.assertEqual((code, report["state"]), (4, "CONTENT_ROUTE_CONFLICT"))
        bootstrap.assert_not_called()
        graphic.assert_not_called()
        video.assert_not_called()

    def test_legacy_projects_retain_historical_graphic_route_fallback(self):
        (self.project / preresearch.RECEIPT).unlink()
        (self.project / preresearch.AUTHOR_DIRECTION).unlink()
        self.assertTrue(gates._is_graphic_line(self.project))

    def test_content_check_does_not_require_graphic_assets(self):
        (self.project / "graphic-input.json").unlink()
        self._approve()
        with mock.patch.object(gates, "_graphic_validator_present") as runtime, \
                redirect_stdout(io.StringIO()) as stream:
            code = make_content.main(["content-check", "--project", str(self.project)])
        report = json.loads(stream.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual(report["format"], "GRAPHIC_TEXT")
        self.assertEqual(report["state"], "CONTENT_APPROVED")
        runtime.assert_not_called()

    def test_x_longform_review_only_outputs_current_signed_text_and_editor_choice(self):
        from process_utils import hidden_run, python_executable
        workspace = Path(self.tmp.name) / "workspace"
        workspace.mkdir(exist_ok=True)
        renamed = workspace / "review draft"
        self.project.rename(renamed)
        self.project = renamed
        _write(self.project / preresearch.BRIEF_FILE, {
            "intent": json.loads((self.project / preresearch.INTENT_FILE).read_bytes()),
        })
        _write(self.project / copy_review.ASSET_MAP, {"assets": {}})
        target = self.project / "graphic-input.json"
        record = {"platform_id": "x", "x_format": "article", "draft": "draft.md",
                  "title": "离线文章审阅", "images": []}
        def cli():
            proc = hidden_run([python_executable(), str(ROOT / "scripts/make_content.py"),
                               "x-longform-review", "--project", str(self.project)],
                              capture_output=True, text=False, timeout=45,
                              env=dict(os.environ, PYTHONIOENCODING="cp1252", CONTENTOPS_OUTPUT_ROOT=self.tmp.name))
            return proc.returncode, json.loads(proc.stdout)
        _write(target, record)
        self.assertEqual(cli()[1]["code"], "X_CURRENT_CONTENT_REVIEW_REQUIRED")
        self._approve()
        code, article = cli()
        self.assertEqual((code, article.get("editor")), (0, "X_ARTICLES_EDITOR"), article)
        self.assertEqual(article["title"], record["title"])
        self.assertEqual(article["body"].encode("utf-8"), (self.project / "draft.md").read_bytes())
        self.assertEqual(article["state"], "LOCAL_AUTHOR_REVIEW")
        self.assertFalse(article["native_handoff_ready"] or article["publish_authorized"])
        self.assertEqual(article["editor_eligibility"], "UNKNOWN")
        self.assertNotIn(str(self.project), json.dumps(article))
        _write(target, {**record, "title": "Changed signed title"})
        self.assertEqual(cli()[1]["code"], "X_CURRENT_CONTENT_REVIEW_REQUIRED")
        longer = {**record, "title": None, "x_format": "longer_post"}
        draft = self.project / "draft.md"
        draft.write_bytes(draft.read_bytes() + ("\n" + "Longer synthetic words. " * 18).encode("utf-8"))
        _write(target, longer)
        self._approve()
        code, post = cli()
        self.assertEqual((code, post["editor"], post["title"]), (0, "STANDARD_POST_COMPOSER", None))
        self.assertIn("https://arxiv.org", post["body"])
        _write(target, {**longer, "images": [{"path": "assets/images/a.png"}]})
        self._approve()
        self.assertEqual(cli()[1]["code"], "X_ONLY_TEXT_SUPPORTED")
        _write(target, longer)
        draft = self.project / "draft.md"
        draft.write_text(draft.read_text(encoding="utf-8") + "\n![cover](assets/images/a.png)", encoding="utf-8")
        self._approve()
        self.assertEqual(cli()[1]["code"], "X_ONLY_TEXT_SUPPORTED")
        draft.write_text("中" * 3000, encoding="utf-8")
        self._approve()
        self.assertEqual(cli()[1]["code"], "X_LONGER_POST_LOCAL_BOUNDARY")

    def test_actual_graphic_check_and_run_reject_stale_snapshot(self):
        import hashlib
        from process_utils import hidden_run

        source = self.project / "sources" / "fixture.md"
        original = b"One source. More detail."
        source.write_bytes(original)
        pack = self.project / "00_brief" / "evidence-pack.json"
        _write(pack, {"items": [{"evidence_id": "s", "url": "https://example.org/s",
                                "document": "sources/fixture.md",
                                "sha256": hashlib.sha256(original).hexdigest()}]})
        self._answer()
        self._approve()
        recorded = pack.read_bytes()
        for current, expected in ((original, True), (original + b" ", False),
                                  (None, False), (original, True)):
            if current is None:
                source.unlink()
            else:
                source.write_bytes(current)
            result = hidden_run([sys.executable, str(ROOT / "scripts/make_content.py"),
                                 "check", "--project", str(self.project)],
                                capture_output=True, text=True, encoding="utf-8", timeout=30)
            report = json.loads(result.stdout)
            gate = next(g for g in report["gates"] if g["gate"] == "evidence_links")
            self.assertIs(gate["ok"], expected, report)
            self.assertFalse(report["publish_authorized"])
            if not expected:
                self.assertIn("EVIDENCE_SOURCE_STALE", gate["detail"])
                retry = hidden_run([sys.executable, str(ROOT / "scripts/make_content.py"),
                                    "run", "--project", str(self.project)],
                                   capture_output=True, text=True, encoding="utf-8", timeout=30)
                self.assertEqual(retry.returncode, 4)
                self.assertIn("EVIDENCE_SOURCE_STALE", retry.stdout)
            self.assertEqual(pack.read_bytes(), recorded)
            self.assertEqual(copy_review.status(self.project)["state"], "APPROVED")
        self.assertFalse((self.project / "receipts/graphic-package.json").exists())

    def test_graphic_all_gates_pass(self):
        self._answer()
        report = gates.check(self.project, root=ROOT)
        failed = [row for row in report["gates"] if not row["ok"]]
        self.assertTrue(report["ok"], f"unexpected: {failed}")
        self.assertEqual(report["format"], "GRAPHIC_TEXT")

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

    def _make_graphic_handoff(self):
        from contentops.content_kernel.handoff import bundle_digest
        bundle = {"status": "approved", "bundle_id": "CB-TEST"}
        _write(self.project / "bundle.json", bundle)
        _write(self.project / "receipts" / "bundle-handoff-graphic_text.json", {
            "schema": "contentops.bundle-handoff/v1",
            "bundle_id": bundle["bundle_id"], "bundle_sha256": bundle_digest(bundle),
            "bundle_path": "bundle.json", "bundle_scope": "project",
            "content_format": "GRAPHIC_TEXT", "state": "READY_FOR_MANUAL_PACKAGE",
            "project_slug": "demo", "blockers": [], "production_ready": False,
            "publish_authorized": False,
        })

    def _run_cli(self):
        with redirect_stdout(io.StringIO()) as out:
            code = make_content.main(["run", "--project", str(self.project)])
        return code, json.loads(out.getvalue())

    def test_run_graphic_cli_opens_the_real_package_and_needs_human_review(self):
        self._answer()
        self._make_graphic_handoff()
        unicode_project = self.project.with_name("审阅 稿")
        self.project.rename(unicode_project)
        self.project = unicode_project
        with mock.patch("produce_video.produce") as video:
            code, report = self._run_cli()
        video.assert_not_called()
        self.assertEqual(code, 0, report)
        self.assertEqual(report["producer_state"], "AWAITING_MANUAL_REVIEW")
        self.assertEqual(report["human_review"], "PENDING_FOUNDER_REVIEW")
        self.assertFalse(report["publish_authorized"] or report["production_ready"])
        package = json.loads((self.project / report["package"]).read_text(encoding="utf-8"))
        preview = (self.project / report["preview"]).read_text(encoding="utf-8")
        self.assertEqual(package["status"], "AWAITING_MANUAL_REVIEW")
        self.assertIn("PLATFORM_PLACEHOLDER", package["blockers"])
        self.assertIn("图文审阅", preview)
        self.assertIn("[LoRA]", preview)
        self.assertEqual(report, json.loads((self.project / make_content.RUN_RECEIPT)
                                          .read_text(encoding="utf-8")))

    def test_graphic_process_stdout_is_utf8_even_under_cp1252(self):
        from process_utils import hidden_run

        self._answer()
        self._make_graphic_handoff()
        unicode_project = self.project.with_name("中文 审阅")
        self.project.rename(unicode_project)
        project = unicode_project
        run = hidden_run([sys.executable, str(ROOT / "scripts/make_content.py"),
                          "run", "--project", str(project)], capture_output=True, text=False,
                         env=dict(os.environ, PYTHONIOENCODING="cp1252"),
                         timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        report = json.loads(run.stdout.decode("utf-8"))
        self.assertEqual(report["project"], "中文 审阅")
        self.assertFalse(report["publish_authorized"])
        self.assertTrue((project / report["preview"]).is_file())

    def test_run_graphic_cli_keeps_real_pack_failure_nonzero(self):
        self._answer()
        code, report = self._run_cli()
        self.assertEqual((code, report["code"]), (4, "HANDOFF_MISSING"))
        self._make_graphic_handoff()
        (self.project / "bundle.json").unlink()
        code, report = self._run_cli()
        self.assertEqual((code, report["code"]), (4, "GRAPHIC_PACKAGE_BLOCKED"))

    def test_run_graphic_cli_requires_output_files_and_attempted_article_to_work(self):
        from contentops.graphic import write_package
        self._answer()
        self._make_graphic_handoff()

        def missing_preview(*args, **kwargs):
            paths = write_package(*args, **kwargs)
            paths["preview"].unlink()
            return paths

        with mock.patch("contentops.graphic.write_package", side_effect=missing_preview):
            code, report = self._run_cli()
        self.assertEqual((code, report["code"]), (4, "GRAPHIC_PACKAGE_INCOMPLETE"))
        article = self.project / "assets" / "article" / "article-gzh.html"
        article.parent.mkdir(parents=True)
        article.write_text("<section>本地测试</section>", encoding="utf-8")
        graphic = self.project / "graphic-input.json"
        payload = json.loads(graphic.read_text(encoding="utf-8"))
        _write(graphic, {**payload, "delivery_format": "gzh-html"})
        self._approve()
        with mock.patch.object(make_content, "_render_article", return_value="BLOCKED:ARTICLE_VALIDATION_FAILED"):
            code, report = self._run_cli()
        self.assertEqual((code, report["code"]), (4, "GRAPHIC_ARTICLE_BLOCKED"), report)
        self.assertTrue((self.project / report["check"]["package"]).is_file())
        self.assertTrue((self.project / report["check"]["preview"]).is_file())


    def test_graphic_target_controls_actual_cli_check_dry_run_and_run(self):
        from process_utils import hidden_run, python_executable

        self._answer()
        self._make_graphic_handoff()
        graphic = self.project / "graphic-input.json"
        payload = json.loads(graphic.read_text(encoding="utf-8"))
        article = self.project / "assets/article/article-gzh.html"
        article.parent.mkdir(parents=True)
        article.write_text("<section>旧稿，不是本轮目标</section>", encoding="utf-8")
        _write(graphic, {**payload, "platform_id": "zhihu"})
        self._approve()

        def cli(command, *extra):
            proc = hidden_run(
                [python_executable(), str(ROOT / "scripts/make_content.py"),
                 command, "--project", str(self.project), *extra], capture_output=True, text=False,
                env=dict(os.environ, PYTHONIOENCODING="cp1252"), timeout=60)
            return proc.returncode, json.loads(proc.stdout.decode("utf-8"))

        checked_code, checked = cli("check")
        dry_run_code, dry_run = cli("run", "--dry-run")
        run_code, result = cli("run")
        self.assertEqual((checked_code, dry_run_code, run_code), (0, 0, 0), (checked, dry_run, result))
        target = {"platform_id": "zhihu", "format": "markdown", "article": None}
        self.assertEqual(checked["graphic_delivery"], target)
        self.assertEqual(dry_run["check"]["graphic_delivery"], target)
        self.assertEqual(result["graphic_delivery"], target)
        self.assertIsNone(result["article"])
        self.assertFalse((self.project / "receipts/gzh-article.json").exists())
        self.assertIn("图文审阅", (self.project / result["preview"]).read_text(encoding="utf-8"))

        # Optional downstream shaping uses the existing offline adapter, not another renderer.
        output = self.project / "offline-native"
        packed = hidden_run(
            [python_executable(), str(ROOT / "scripts/platform_delivery.py"), "pack",
             "--package", str(self.project / result["package"]), "--platforms", "zhihu", "--out", str(output)],
            capture_output=True, text=False, env=dict(os.environ, PYTHONIOENCODING="cp1252"), timeout=60)
        self.assertEqual(packed.returncode, 0, packed.stderr)
        draft = json.loads((output / "zhihu.draft.json").read_text(encoding="utf-8"))
        self.assertEqual(draft["native_format"], "markdown")
        self.assertIn("[LoRA]", draft["body"])
        self.assertIn("旧稿", article.read_text(encoding="utf-8"))

        # Explicit HTML cannot silently degrade to the successful Markdown pack.
        _write(graphic, {**payload, "delivery_format": "gzh-html"})
        self._approve()
        self.assertEqual(gates.check(self.project, root=ROOT)["graphic_delivery"]["article"],
                         "assets/article/article-gzh.html")
        # In CI and a fresh checkout there is no pinned runtime. Developers
        # with it installed still exercise the independent missing-HTML branch.
        from contentops.graphic.articles import ArticleError, ArticleTools
        try:
            ArticleTools.resolve(ROOT / ".runtime/easel")
        except ArticleError:
            blocked_code, blocked = cli("run")
            self.assertEqual(blocked_code, 4, blocked)
            runtime = next(row for row in blocked["check"]["gates"] if row["gate"] == "runtime_readiness")
            self.assertEqual(runtime["code"], "ARTICLE_UPSTREAM_TOOL_MISSING")
        article.unlink()
        for command in ("check", "run"):
            code, blocked = cli(command)
            runtime = next(row for row in blocked.get("check", blocked)["gates"] if row["gate"] == "runtime_readiness")
            self.assertEqual((code, runtime["code"]), (4, "ARTICLE_HTML_MISSING"))

        _write(graphic, {**payload, "delivery_format": ["markdown", "gzh-html"]})
        self._approve()
        code, blocked = cli("check")
        runtime = next(row for row in blocked["gates"] if row["gate"] == "runtime_readiness")
        self.assertEqual((code, runtime["code"]), (4, "GRAPHIC_DELIVERY_UNSUPPORTED"))

    def test_graphic_legacy_article_declaration_is_opt_in_only_for_wechat(self):
        from contentops.graphic.articles import INPUT_SCHEMA
        from contentops.graphic.package import plan_delivery

        graphic = self.project / "graphic-input.json"
        payload = json.loads(graphic.read_text(encoding="utf-8"))
        article = self.project / "assets/article/variant.html"
        article.parent.mkdir(parents=True)
        article.write_text("<section>本地样例</section>", encoding="utf-8")
        _write(self.project / "article-input.json", {"schema": INPUT_SCHEMA, "html": "assets/article/variant.html"})
        self.assertEqual(plan_delivery(self.project, ROOT)["article"], "assets/article/variant.html")
        _write(graphic, {**payload, "platform_id": "zhihu"})
        self._approve()
        self.assertIsNone(plan_delivery(self.project, ROOT)["article"])
        _write(graphic, {**payload, "delivery_format": "markdown"})
        self.assertIsNone(plan_delivery(self.project, ROOT)["article"])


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
