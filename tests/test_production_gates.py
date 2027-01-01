#!/usr/bin/env python3
"""Regression tests for the stable production entry and its fail-closed gates.

Run standalone (no pytest): python tests/test_production_gates.py

All fixtures are throwaway temp directories. No provider, no network, no
render and no real project is touched.
"""

from __future__ import annotations

import os
import hashlib
import shutil
import base64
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
from contentops.media import asr_policy  # noqa: E402
from contentops.workflow import copy_review, preresearch  # noqa: E402


def _seed_asr_policy(project: Path, **overrides) -> None:
    """A valid, explicitly named test ASR egress policy in the fixture project."""
    payload = {
        "schema": asr_policy.POLICY_SCHEMA,
        "processor": asr_policy.POLICY_PROCESSOR,
        "purpose": asr_policy.POLICY_PURPOSE,
        "reviewer": "Test Reviewer",
        "approved_at": "2026-12-31T00:00:00Z",
        "expires_at": "2099-01-01T00:00:00Z",
        "cost_scope": {"max_requests": 5,
                       "max_audio_bytes": 50 * 1024 * 1024,
                       "max_cost_units": 600.0},
        "note": "fixture-only test policy; never a production approval",
    }
    payload.update(overrides)
    asr_policy.write_policy(project / asr_policy.POLICY_REL, payload)

INTENT_KW = {
    "account": "explorer",
    "asset_policy": "supplement",
    "avatar_intro": "no",
    "avatar_outro": "no",
    "avatar_quota_budget": None,
    "narration": "minimax-clone",
    "motion_backend": "remotion",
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
        # Host-runtime probes are environment-dependent: CI does not install the
        # gzh-design validator, so the same gate logic must not depend on this
        # host's install state. Stub only the probe; gate logic stays real.
        for probe in ("_graphic_validator_present",):
            patch = mock.patch.object(gates, probe, return_value=True)
            patch.start()
            self.addCleanup(patch.stop)
        # The pinned HyperFrames install is host-dependent (CI has no npm ci).
        # Stub only the existence probe; the gate logic stays real and the probe
        # itself is covered by HostProbeTests.
        patch = mock.patch.object(
            gates, "_hyperframes_runtime_present",
            return_value={"ok": True, "problems": [], "version": "0.10.84",
                          "renderer": "hyperframes"})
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
        self.assertIn("backend: remotion", text)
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

    def test_complete_project_blocks_without_asr_policy_and_passes_with_policy(self):
        # Founder-authorized change (2026-12-31): the unconditional
        # ONLINE_ASR_BLOCKED for account projects is replaced by a signed
        # MiniMax subscription ASR policy. Without a policy the run still
        # fails closed on runtime_readiness; with a valid policy (and the
        # provider key this fixture mocks) it is allowed to proceed.
        self._answer()
        report = gates.check(self.project, root=ROOT)
        failed = [row for row in report["gates"] if not row["ok"]]
        self.assertFalse(report["ok"])
        self.assertEqual([row["gate"] for row in failed], ["runtime_readiness"])
        self.assertIn("MINIMAX_ASR_AUTHORIZATION_REQUIRED", failed[0]["detail"])
        self.assertEqual({row["gate"] for row in report["gates"]}, set(gates.GATES))
        self.assertFalse(report["production_ready"])
        self.assertFalse(report["publish_authorized"])

        _seed_asr_policy(self.project)
        authorized = gates.check(self.project, root=ROOT)
        self.assertTrue(authorized["ok"], authorized)
        self.assertFalse(authorized["production_ready"])
        self.assertFalse(authorized["publish_authorized"])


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

    def test_avatar_bookends_are_retired_and_fail_closed_in_the_gate_report(self):
        with self.assertRaises(gates.GateError) as ctx:
            gates.write_intent(self.project, **{**INTENT_KW, "avatar_intro": "",
                                                "avatar_outro": ""}, root=ROOT)
        self.assertEqual(ctx.exception.code, "AVATAR_DECISION_REQUIRED")
        # ADR-031: H3 bookends are retired. The quota preflight is gone and the
        # gate report refuses any non-"no" decision explicitly.
        self._answer(avatar_intro="yes", avatar_quota_budget=None)
        gate = next(row for row in gates.check(self.project, root=ROOT)["gates"]
                    if row["gate"] == "avatar_bookends")
        self.assertFalse(gate["ok"])
        self.assertEqual(gate.get("code"), "AVATAR_BOOKENDS_RETIRED")
        self.assertIn("AVATAR_BOOKENDS_RETIRED", gate["detail"])
        self.assertIn("ADR-031", gate["detail"])

    def test_named_reviewer_and_opinion_are_mandatory(self):
        with self.assertRaises(gates.GateError) as ctx:
            gates.write_intent(self.project, **{**INTENT_KW, "reviewer": ""}, root=ROOT)
        self.assertEqual(ctx.exception.code, "REVIEWER_REQUIRED")


class EntrypointTests(FixtureCase):
    def test_run_refuses_producer_when_a_gate_is_open(self):
        args = SimpleNamespace(project=str(self.project), mode="STRICT", dry_run=False)
        with mock.patch("contentops.workflow.video_production.produce_video_v2") as producer, \
                redirect_stdout(io.StringIO()):
            code = make_content.cmd_run(args)
        self.assertEqual(code, 4)
        producer.assert_not_called()

    def test_video_completion_still_depends_on_its_own_qc_state(self):
        self._answer()
        ready = {"ok": True, "detail": "test seam", "problems": []}
        for state, expected in (("QC_PASSED", 0), ("QC_WARN_HISTORICAL", 1),
                                ("AWAITING_MANUAL_REVIEW", 1)):
            with self.subTest(state=state), mock.patch.object(gates, "runtime_readiness",
                    return_value=ready), mock.patch(
                    "contentops.workflow.video_production.produce_video_v2",
                    return_value={"state": state}), redirect_stdout(io.StringIO()) as out:
                code = make_content.main(["run", "--project", str(self.project)])
            self.assertEqual(code, expected)
            report = json.loads(out.getvalue())
            self.assertEqual(report["producer_state"], state)
            self.assertEqual(report["producer"], "hyperframes-v2")
            self.assertNotIn("package", report)



    def test_blank_interactive_answer_never_changes_existing_voice_to_a_clone(self):
        self._answer(narration="sapi", motion_backend="none")
        saved = self.project / gates.INTENT_FILE
        before = saved.read_bytes()
        command = ["answer", "--interactive", "--project", str(self.project),
                   "--account", "explorer", "--motion", "none", "--bgm", "none",
                   "--avatar-intro", "no", "--avatar-outro", "no",
                   "--asset-policy", "local-free", "--reviewer", "Fixture",
                   "--opinion", "Test only"]
        for tty in (False, True):
            with self.subTest(tty=tty), mock.patch.object(sys.stdin, "isatty", return_value=tty), \
                 mock.patch("builtins.input", return_value=""), redirect_stdout(io.StringIO()):
                self.assertEqual(make_content.main(command), 4)
                self.assertEqual(saved.read_bytes(), before)

    def test_persisted_foreign_voice_cannot_fall_back_to_a_different_voice(self):
        # Simulate opening a project from another branch or an interrupted edit.
        # Only the host readiness probe is stubbed; the CLI and intent gates run.
        ready = {"ok": True, "detail": "fixture runtime only", "problems": []}
        for choice in ("existing", "unknown-voice", None):
            self._answer(narration="sapi", motion_backend="none")
            intent = gates.load_intent(self.project)
            if choice is None:
                intent.pop("narration")
            else:
                intent["narration"] = choice
            _write(self.project / gates.INTENT_FILE, intent)
            for command in (["check"], ["run", "--dry-run"], ["run"]):
                with self.subTest(choice=choice, command=command), \
                     mock.patch.object(gates, "runtime_readiness", return_value=ready), \
                     mock.patch("contentops.workflow.video_production.produce_video_v2",
                                return_value={"state": "QC_PASSED"}) as producer, \
                     redirect_stdout(io.StringIO()) as out:
                    code = make_content.main([*command, "--project", str(self.project)])
                    self.assertEqual(code, 4)
                    self.assertIn("NARRATION_INVALID", out.getvalue())
                    producer.assert_not_called()
                    self.assertFalse((self.project / make_content.RUN_RECEIPT).exists())

    def test_voice_changed_after_preflight_requires_a_new_check(self):
        require = gates.require
        def change_after_check(project, **kwargs):
            report = require(project, **kwargs)
            intent = gates.load_intent(project)
            intent["narration"] = "sapi"
            _write(project / gates.INTENT_FILE, intent)
            return report

        ready = {"ok": True, "detail": "fixture runtime only", "problems": []}
        for command in (["run", "--dry-run"], ["run"]):
            self._answer(narration="minimax-clone", motion_backend="none")
            with self.subTest(command=command), \
                 mock.patch.object(gates, "runtime_readiness", return_value=ready), \
                 mock.patch.object(gates, "require", side_effect=change_after_check), \
                 mock.patch("contentops.workflow.video_production.produce_video_v2",
                            return_value={"state": "QC_PASSED"}) as producer, \
                 redirect_stdout(io.StringIO()) as out:
                self.assertEqual(make_content.main([*command, "--project", str(self.project)]), 4)
            self.assertIn("NARRATION_CHOICE_STALE", out.getvalue())
            producer.assert_not_called()

    def test_supported_voice_choices_are_forwarded_without_substitution(self):
        ready = {"ok": True, "detail": "fixture runtime only", "problems": []}
        self._answer(narration="minimax-clone", motion_backend="none")
        with mock.patch.object(gates, "runtime_readiness", return_value=ready), \
                mock.patch("contentops.workflow.video_production.produce_video_v2",
                           return_value={"state": "QC_PASSED"}) as producer, \
                redirect_stdout(io.StringIO()):
            self.assertEqual(make_content.main(["run", "--project", str(self.project)]), 0)
        # The unified v2 producer resolves the DNA voice/model itself; no M5
        # narration_provider/voice kwargs and never preview/allow_injected.
        self.assertEqual(producer.call_args.kwargs, {"mode": "STRICT"})
        # sapi has no unified v2 narration path; it is refused, never substituted.
        self._answer(narration="sapi", motion_backend="none")
        with mock.patch.object(gates, "runtime_readiness", return_value=ready), \
                mock.patch("contentops.workflow.video_production.produce_video_v2",
                           return_value={"state": "QC_PASSED"}) as refused, \
                redirect_stdout(io.StringIO()) as out:
            self.assertEqual(make_content.main(["run", "--project", str(self.project)]), 4)
            self.assertIn("NARRATION_UNSUPPORTED", out.getvalue())
        refused.assert_not_called()

    def test_run_dry_run_reports_asr_block_before_producer(self):
        self._answer()
        args = SimpleNamespace(project=str(self.project), mode="STRICT", dry_run=True)
        with redirect_stdout(io.StringIO()) as stream:
            code = make_content.cmd_run(args)
        self.assertEqual(code, 4)
        self.assertIn("ONLINE_ASR_BLOCKED", stream.getvalue())

    def test_check_command_exit_code(self):
        args = SimpleNamespace(project=str(self.project))
        with redirect_stdout(io.StringIO()):
            self.assertEqual(make_content.cmd_check(args), 4)
        self._answer()
        with redirect_stdout(io.StringIO()):
            self.assertEqual(make_content.cmd_check(args), 4)


    def test_opted_in_blocked_advice_keeps_original_gate_success_separate(self):
        self._answer()
        args = SimpleNamespace(project=str(self.project), visual_advice=True)
        # Exercise the real original gates; the advisory itself is covered by the S4 CLI suite.
        ready = {"ok": True, "detail": "test seam", "problems": []}
        with mock.patch.object(gates, "runtime_readiness", return_value=ready), \
                mock.patch("contentops.workflow.visual_route.storyboard_advice",
                        return_value={"state": "BLOCKED", "production_ready": False}), \
                redirect_stdout(io.StringIO()) as stream:
            code = make_content.cmd_check(args)
        report = json.loads(stream.getvalue())
        self.assertEqual(code, 4)
        self.assertTrue(report["production_gates_ok"])
        self.assertFalse(report["ok"])
        self.assertFalse(report["publish_authorized"])

    def test_l1_video_refused_before_materialization(self):
        self._answer()
        args = SimpleNamespace(project=str(self.project), mode="STRICT", dry_run=False, lane="L1")
        with mock.patch.object(gates, "ensure_inputs") as materialize, \
                mock.patch("contentops.workflow.video_production.produce_video_v2") as producer, \
                redirect_stdout(io.StringIO()) as stream:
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
        with mock.patch.object(gates, "runtime_readiness",
                               return_value={"ok": True, "detail": "test seam", "problems": []}), \
                redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(make_content.cmd_run(args), 0)
        out = json.loads(stream.getvalue())
        self.assertEqual(out["check"]["editorial_lane"]["lane"], "L2")
        self.assertFalse(out["check"]["editorial_lane"]["publish_authorized"])


class ExternalNarrationAudioTests(FixtureCase):
    """Narration=external-audio is a real, fail-closed recorded-intent path."""

    AUDIO_REL = "assets/voice/narration.wav"

    def _audio(self, data: bytes = b"RIFF....fake-narration") -> Path:
        path = self.project / self.AUDIO_REL
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def test_external_audio_intent_requires_and_persists_the_recorded_path(self):
        intent = self._answer(narration="external-audio",
                              narration_audio=self.AUDIO_REL,
                              motion_backend="none")
        self.assertEqual(intent["narration"], "external-audio")
        self.assertEqual(intent["narration_audio"], self.AUDIO_REL)
        stored = gates.load_intent(self.project)
        self.assertEqual(stored["narration"], "external-audio")
        self.assertEqual(stored["narration_audio"], self.AUDIO_REL)

    def test_external_audio_without_a_path_is_refused(self):
        for value in (None, "", "   "):
            with self.subTest(value=value), self.assertRaises(gates.GateError) as ctx:
                gates.write_intent(
                    self.project,
                    **{**INTENT_KW, "narration": "external-audio",
                       "narration_audio": value},
                    root=ROOT)
            self.assertEqual(ctx.exception.code, "NARRATION_AUDIO_REQUIRED")

    def test_narration_audio_is_refused_for_other_narration_modes(self):
        for mode in ("minimax-clone", "sapi"):
            with self.subTest(mode=mode), self.assertRaises(gates.GateError) as ctx:
                gates.write_intent(
                    self.project,
                    **{**INTENT_KW, "narration": mode,
                       "narration_audio": self.AUDIO_REL},
                    root=ROOT)
            self.assertEqual(ctx.exception.code, "NARRATION_AUDIO_UNEXPECTED")
        # Backwards compatibility: intents recorded before this contract carry
        # no narration_audio key and stay valid for minimax-clone.
        intent = gates.write_intent(self.project, **INTENT_KW, root=ROOT)
        self.assertEqual(intent["narration"], "minimax-clone")
        self.assertNotIn("narration_audio", intent)
        self.assertEqual(gates.load_intent(self.project)["narration"], "minimax-clone")

    def test_check_fails_closed_when_the_recorded_audio_file_is_missing(self):
        self._answer(narration="external-audio", narration_audio=self.AUDIO_REL,
                     motion_backend="none")
        report = gates.check(self.project, root=ROOT)
        self.assertFalse(report["ok"])
        style = next(row for row in report["gates"] if row["gate"] == "style_audio")
        self.assertFalse(style["ok"])
        self.assertIn("NARRATION_AUDIO_INVALID", style["detail"])
        runtime = next(row for row in report["gates"] if row["gate"] == "runtime_readiness")
        self.assertFalse(runtime["ok"])
        self.assertIn("NARRATION_AUDIO_INVALID", runtime["detail"])

    def test_external_audio_present_passes_style_gate_without_a_minimax_key(self):
        self._audio()
        self._answer(narration="external-audio", narration_audio=self.AUDIO_REL,
                     motion_backend="none")
        with mock.patch.object(gates, "_env_has", return_value=False):
            report = gates.check(self.project, root=ROOT)
        style = next(row for row in report["gates"] if row["gate"] == "style_audio")
        self.assertTrue(style["ok"], style)
        runtime = next(row for row in report["gates"] if row["gate"] == "runtime_readiness")
        self.assertFalse(any("narration=external-audio" in p or "NARRATION_AUDIO" in p
                             for p in runtime["problems"]), runtime["problems"])
        self.assertFalse(report["production_ready"])
        self.assertFalse(report["publish_authorized"])

    def test_external_audio_run_forwards_the_resolved_path_to_the_v2_producer(self):
        audio = self._audio()
        self._answer(narration="external-audio", narration_audio=self.AUDIO_REL,
                     motion_backend="none")
        ready = {"ok": True, "detail": "fixture runtime only", "problems": []}
        with mock.patch.object(gates, "runtime_readiness", return_value=ready), \
                mock.patch("contentops.workflow.video_production.produce_video_v2",
                           return_value={"state": "QC_PASSED"}) as producer, \
                redirect_stdout(io.StringIO()):
            code = make_content.main(["run", "--project", str(self.project)])
        self.assertEqual(code, 0)
        self.assertEqual(producer.call_args.kwargs,
                         {"mode": "STRICT", "narration_audio": audio.resolve()})

    def test_external_audio_missing_file_blocks_before_the_producer(self):
        self._answer(narration="external-audio", narration_audio=self.AUDIO_REL,
                     motion_backend="none")
        ready = {"ok": True, "detail": "fixture runtime only", "problems": []}
        with mock.patch.object(gates, "runtime_readiness", return_value=ready), \
                mock.patch("contentops.workflow.video_production.produce_video_v2",
                           return_value={"state": "QC_PASSED"}) as producer, \
                redirect_stdout(io.StringIO()) as out:
            code = make_content.main(["run", "--project", str(self.project)])
        self.assertEqual(code, 4)
        self.assertIn("NARRATION_AUDIO_INVALID", out.getvalue())
        producer.assert_not_called()

    def test_external_audio_removed_after_preflight_blocks_before_the_producer(self):
        audio = self._audio()
        self._answer(narration="external-audio", narration_audio=self.AUDIO_REL,
                     motion_backend="none")
        real_require = gates.require

        def remove_after_check(project, **kwargs):
            report = real_require(project, **kwargs)
            audio.unlink()
            return report

        ready = {"ok": True, "detail": "fixture runtime only", "problems": []}
        with mock.patch.object(gates, "runtime_readiness", return_value=ready), \
                mock.patch.object(gates, "require", side_effect=remove_after_check), \
                mock.patch("contentops.workflow.video_production.produce_video_v2",
                           return_value={"state": "QC_PASSED"}) as producer, \
                redirect_stdout(io.StringIO()) as out:
            code = make_content.main(["run", "--project", str(self.project)])
        self.assertEqual(code, 4)
        self.assertIn("NARRATION_AUDIO_INVALID", out.getvalue())
        producer.assert_not_called()

    def test_answer_cli_records_external_audio_without_inventing_the_file(self):
        command = ["answer", "--project", str(self.project), "--account", "explorer",
                   "--asset-policy", "supplement", "--avatar-intro", "no",
                   "--avatar-outro", "no", "--narration", "external-audio",
                   "--narration-audio", self.AUDIO_REL, "--motion", "none",
                   "--bgm", "none", "--reviewer", "Test Reviewer",
                   "--opinion", "external narration audio recorded for the fixture"]
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(make_content.main(command), 0)
        payload = json.loads(out.getvalue())
        self.assertEqual(payload["state"], "INTENT_RECORDED")
        intent = gates.load_intent(self.project)
        self.assertEqual(intent["narration"], "external-audio")
        self.assertEqual(intent["narration_audio"], self.AUDIO_REL)
        # Recording the path does not fabricate the audio: preflight blocks it.
        style = next(row for row in gates.check(self.project, root=ROOT)["gates"]
                     if row["gate"] == "style_audio")
        self.assertFalse(style["ok"])
        self.assertIn("NARRATION_AUDIO_INVALID", style["detail"])


class AvatarConfirmationReceiptTests(FixtureCase):
    """Issue #254 AC1: non-interactive H3 avatars need an explicit bound receipt."""

    RECEIPT = Path("receipts") / "avatar-confirmation.json"
    FUTURE = "2099-01-01T00:00:00Z"

    def _policy(self):
        from contentops.workflow import avatar_confirmation
        return avatar_confirmation

    def _sign(self, **overrides):
        kwargs = {"reviewer": "Test Reviewer", "expires_at": self.FUTURE}
        kwargs.update(overrides)
        return self._policy().sign_confirmation(self.project, **kwargs)

    def _tampered(self, **changes):
        receipt = self._sign()
        receipt.update(changes)
        _write(self.project / self.RECEIPT, receipt)
        return receipt

    def _run_entrypoint(self):
        ready = {"ok": True, "detail": "test seam", "problems": []}
        args = SimpleNamespace(project=str(self.project), mode="STRICT", dry_run=False)
        with mock.patch.object(gates, "runtime_readiness", return_value=ready), \
                mock.patch("contentops.workflow.video_production.produce_video_v2",
                           return_value={"state": "QC_PASSED"}) as producer, \
                redirect_stdout(io.StringIO()) as stream:
            code = make_content.cmd_run(args)
        return code, json.loads(stream.getvalue()), producer

    def _assert_avatar_retired_block(self, code, report, producer):
        """ADR-031: the H3 bookend call is gone; the gate blocks it, no producer."""
        self.assertEqual(code, 4, report)
        self.assertEqual(report["code"], "PRODUCTION_GATES_BLOCKED")
        gate = next(row for row in report["check"]["gates"]
                    if row["gate"] == "avatar_bookends")
        self.assertFalse(gate["ok"])
        self.assertEqual(gate.get("code"), "AVATAR_BOOKENDS_RETIRED")
        producer.assert_not_called()

    def test_valid_receipt_cannot_reactivate_the_retired_h3_producer(self):
        policy = self._policy()
        self._answer(avatar_intro="yes", avatar_quota_budget="7pp")
        receipt = self._sign()
        self.assertEqual(receipt["status"], policy.STATUS_CONFIRMED)
        check = policy.check_confirmation(self.project, provider="minimax-h3", quota="7pp")
        self.assertTrue(check["ok"], check)
        self.assertEqual(check["status"], "CONFIRMED")
        self.assertEqual(check["reviewer"], "Test Reviewer")
        code, report, producer = self._run_entrypoint()
        self._assert_avatar_retired_block(code, report, producer)

    def test_absent_receipt_cannot_reactivate_retired_h3_bookends(self):
        policy = self._policy()
        self._answer(avatar_intro="yes", avatar_quota_budget="7pp")
        with mock.patch.object(make_content.sys.stdin, "isatty", return_value=True):
            code, report, producer = self._run_entrypoint()
        self._assert_avatar_retired_block(code, report, producer)
        check = policy.check_confirmation(self.project, provider="minimax-h3", quota="7pp")
        self.assertFalse(check["ok"])
        self.assertEqual(check["status"], "ABSENT")

    def test_non_tty_h3_enable_is_blocked_as_retired_bookends(self):
        self._answer(avatar_intro="yes", avatar_quota_budget="7pp")
        with mock.patch.object(make_content.sys.stdin, "isatty", return_value=False):
            code, report, producer = self._run_entrypoint()
        self._assert_avatar_retired_block(code, report, producer)

    def test_malformed_receipt_is_rejected_before_the_producer(self):
        policy = self._policy()
        self._answer(avatar_intro="yes", avatar_quota_budget="7pp")
        base = self._sign()
        cases = (
            ("unreadable-json", "{not json"),
            ("wrong-schema", {**base, "schema": "contentops.avatar-confirmation/v0"}),
            ("wrong-status", {**base, "status": "PENDING"}),
            ("blank-reviewer", {**base, "reviewer": "   "}),
            ("naive-expiry", {**base, "expires_at": "2099-01-01T00:00:00"}),
            ("short-digest", {**base, "intent_digest": "abc123"}),
        )
        for name, payload in cases:
            with self.subTest(case=name):
                target = self.project / self.RECEIPT
                if isinstance(payload, str):
                    target.write_text(payload, encoding="utf-8")
                else:
                    _write(target, payload)
                check = policy.check_confirmation(
                    self.project, provider="minimax-h3", quota="7pp")
                self.assertFalse(check["ok"], check)
                self.assertEqual(check["kind"], policy.AVATAR_CONFIRMATION_MALFORMED)
                code, report, producer = self._run_entrypoint()
                self._assert_avatar_retired_block(code, report, producer)

    def test_expired_receipt_is_rejected_before_the_producer(self):
        policy = self._policy()
        self._answer(avatar_intro="yes", avatar_quota_budget="7pp")
        self._tampered(expires_at="2020-01-01T00:00:00Z")
        check = policy.check_confirmation(self.project, provider="minimax-h3", quota="7pp")
        self.assertFalse(check["ok"], check)
        self.assertEqual(check["kind"], policy.AVATAR_CONFIRMATION_EXPIRED)
        code, report, producer = self._run_entrypoint()
        self._assert_avatar_retired_block(code, report, producer)

    def test_mismatched_receipts_are_rejected_before_the_producer(self):
        policy = self._policy()
        self._answer(avatar_intro="yes", avatar_quota_budget="7pp")
        cases = (
            ("wrong-project", {"project": "projects/some-other-project"},
             policy.AVATAR_CONFIRMATION_PROJECT_MISMATCH),
            ("wrong-intent", {"intent_digest": "0" * 64},
             policy.AVATAR_CONFIRMATION_INTENT_MISMATCH),
            ("wrong-provider", {"provider": "other-avatar-provider"},
             policy.AVATAR_CONFIRMATION_PROVIDER_MISMATCH),
            ("wrong-quota", {"quota": "14pp"},
             policy.AVATAR_CONFIRMATION_QUOTA_MISMATCH),
        )
        for name, change, expected in cases:
            with self.subTest(case=name):
                self._tampered(**change)
                check = policy.check_confirmation(
                    self.project, provider="minimax-h3", quota="7pp")
                self.assertFalse(check["ok"], check)
                self.assertEqual(check["kind"], expected)
                code, report, producer = self._run_entrypoint()
                self._assert_avatar_retired_block(code, report, producer)

    def test_changed_intent_bytes_invalidate_a_previously_valid_receipt(self):
        policy = self._policy()
        self._answer(avatar_intro="yes", avatar_quota_budget="7pp")
        self._sign()
        intent_path = self.project / "receipts" / "production-intent.json"
        intent = json.loads(intent_path.read_text(encoding="utf-8"))
        intent["opinion"] = "Re-answered with a different rationale"
        _write(intent_path, intent)
        check = policy.check_confirmation(self.project, provider="minimax-h3", quota="7pp")
        self.assertFalse(check["ok"], check)
        self.assertEqual(check["kind"], policy.AVATAR_CONFIRMATION_INTENT_MISMATCH)
        code, report, producer = self._run_entrypoint()
        self._assert_avatar_retired_block(code, report, producer)

    def test_signing_is_bound_to_the_recorded_intent_and_a_future_expiry(self):
        policy = self._policy()
        with self.assertRaises(policy.AvatarConfirmationError) as ctx:
            self._sign()
        self.assertEqual(ctx.exception.kind, policy.AVATAR_CONFIRMATION_INTENT_MISSING)

        self._answer(avatar_intro="no", avatar_outro="no")
        with self.assertRaises(policy.AvatarConfirmationError) as ctx:
            self._sign()
        self.assertEqual(ctx.exception.kind, policy.AVATAR_CONFIRMATION_NOT_REQUESTED)

        self._answer(avatar_intro="yes", avatar_quota_budget="7pp")
        cases = (
            ({"reviewer": "  "}, policy.AVATAR_CONFIRMATION_REVIEWER_REQUIRED),
            ({"provider": "other-avatar-provider"}, policy.AVATAR_CONFIRMATION_PROVIDER_MISMATCH),
            ({"quota": "14pp"}, policy.AVATAR_CONFIRMATION_QUOTA_MISMATCH),
            ({"expires_at": "2020-01-01T00:00:00Z"}, policy.AVATAR_CONFIRMATION_EXPIRED),
            ({"expires_at": "not-a-timestamp"}, policy.AVATAR_CONFIRMATION_MALFORMED),
        )
        for overrides, expected in cases:
            with self.subTest(override=sorted(overrides)):
                with self.assertRaises(policy.AvatarConfirmationError) as ctx:
                    self._sign(**overrides)
                self.assertEqual(ctx.exception.kind, expected)
        self.assertFalse((self.project / self.RECEIPT).exists())

    def test_present_but_unreadable_receipt_is_rejected_not_ignored_as_absent(self):
        policy = self._policy()
        self._answer(avatar_intro="yes", avatar_quota_budget="7pp")
        (self.project / self.RECEIPT).mkdir(parents=True, exist_ok=True)
        check = policy.check_confirmation(self.project, provider="minimax-h3", quota="7pp")
        self.assertFalse(check["ok"], check)
        self.assertEqual(check["status"], "REJECTED", check)
        self.assertEqual(check["kind"], policy.AVATAR_CONFIRMATION_MALFORMED)
        code, report, producer = self._run_entrypoint()
        self._assert_avatar_retired_block(code, report, producer)

    def test_receipt_must_match_the_current_intent_content_and_provider(self):
        policy = self._policy()
        self._answer(avatar_intro="yes", avatar_quota_budget="7pp")
        base = self._sign()
        quota_forged = {**base, "quota": "14pp"}
        with self.assertRaises(policy.AvatarConfirmationError) as ctx:
            policy.validate_confirmation(quota_forged, project=self.project,
                                         provider="minimax-h3", quota="14pp")
        self.assertEqual(ctx.exception.kind, policy.AVATAR_CONFIRMATION_QUOTA_MISMATCH)

        provider_forged = {**base, "provider": "other-avatar-provider"}
        with self.assertRaises(policy.AvatarConfirmationError) as ctx:
            policy.validate_confirmation(provider_forged, project=self.project,
                                         provider="other-avatar-provider", quota="7pp")
        self.assertEqual(ctx.exception.kind, policy.AVATAR_CONFIRMATION_PROVIDER_MISMATCH)

        self._answer(avatar_intro="no", avatar_outro="no")
        not_requested = {
            "schema": policy.SCHEMA, "status": policy.STATUS_CONFIRMED,
            "project": policy.project_identity(self.project, ROOT),
            "intent_digest": policy.intent_digest(self.project),
            "reviewer": "Test Reviewer", "provider": "minimax-h3",
            "quota": "7pp", "expires_at": self.FUTURE,
        }
        with self.assertRaises(policy.AvatarConfirmationError) as ctx:
            policy.validate_confirmation(not_requested, project=self.project,
                                         provider="minimax-h3", quota="7pp")
        self.assertEqual(ctx.exception.kind, policy.AVATAR_CONFIRMATION_NOT_REQUESTED)

    def test_outside_repo_receipt_binds_the_full_project_path_not_only_its_name(self):
        """Two external projects with the same basename must not share a receipt."""
        policy = self._policy()
        self._answer(avatar_intro="yes", avatar_quota_budget="7pp")
        receipt = self._sign()
        other_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(other_tmp.cleanup)
        other = Path(other_tmp.name) / "projects" / "demo"
        (other / "receipts").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self.project / "receipts" / "production-intent.json",
                        other / "receipts" / "production-intent.json")
        _write(other / policy.RECEIPT, receipt)
        with self.assertRaises(policy.AvatarConfirmationError) as ctx:
            policy.require_confirmation(other, provider="minimax-h3", quota="7pp",
                                        repo_root=ROOT)
        self.assertEqual(ctx.exception.kind, policy.AVATAR_CONFIRMATION_PROJECT_MISMATCH)


class RetiredAvatarBookendEntrypointTests(FixtureCase):
    """ADR-031: the official entry refuses avatar bookends before any producer."""

    def test_one_sided_avatar_bookends_also_fail_closed(self):
        for intro, outro in (("no", "yes"), ("yes", "no"), ("yes", "yes")):
            with self.subTest(intro=intro, outro=outro):
                self._answer(avatar_intro=intro, avatar_outro=outro,
                             avatar_quota_budget="7pp")
                args = SimpleNamespace(project=str(self.project), mode="STRICT",
                                       dry_run=False)
                ready = {"ok": True, "detail": "test seam", "problems": []}
                with mock.patch.object(gates, "runtime_readiness", return_value=ready), \
                        mock.patch("contentops.workflow.video_production.produce_video_v2",
                                   return_value={"state": "QC_PASSED"}) as producer, \
                        redirect_stdout(io.StringIO()) as stream:
                    code = make_content.cmd_run(args)
                report = json.loads(stream.getvalue())
                self.assertEqual(code, 4, report)
                gate = next(row for row in report["check"]["gates"]
                            if row["gate"] == "avatar_bookends")
                self.assertEqual(gate.get("code"), "AVATAR_BOOKENDS_RETIRED")
                producer.assert_not_called()


class AvatarConfirmCliTests(FixtureCase):
    """The offline sign/check CLI must keep the same fail-closed contract."""

    FUTURE = "2099-01-01T00:00:00Z"

    def _run(self, *argv):
        import avatar_confirm
        with redirect_stdout(io.StringIO()) as stream:
            code = avatar_confirm.main(list(argv))
        return code, json.loads(stream.getvalue())

    def test_cli_signs_checks_and_rejects_after_tampering(self):
        from contentops.workflow import avatar_confirmation as policy
        self._answer(avatar_intro="yes", avatar_quota_budget="7pp")
        receipt_path = self.project / policy.RECEIPT

        code, report = self._run("check", "--project", str(self.project))
        self.assertEqual(code, 4, report)
        self.assertEqual(report["status"], "ABSENT")

        code, report = self._run(
            "sign", "--project", str(self.project), "--reviewer", "Test Reviewer",
            "--expires-at", self.FUTURE)
        self.assertEqual(code, 2, report)
        self.assertEqual(report["status"], "CONFIRM_FLAG_REQUIRED")
        self.assertFalse(receipt_path.exists())

        code, report = self._run(
            "sign", "--project", str(self.project), "--reviewer", "Test Reviewer",
            "--expires-at", self.FUTURE, "--confirm")
        self.assertEqual(code, 0, report)
        self.assertEqual(report["receipt"]["quota"], "7pp")
        self.assertTrue(receipt_path.is_file())

        code, report = self._run("check", "--project", str(self.project))
        self.assertEqual(code, 0, report)
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["status"], "CONFIRMED")
        self.assertEqual(report["reviewer"], "Test Reviewer")

        tampered = json.loads(receipt_path.read_text(encoding="utf-8"))
        tampered["quota"] = "14pp"
        _write(receipt_path, tampered)
        code, report = self._run("check", "--project", str(self.project))
        self.assertEqual(code, 4, report)
        self.assertEqual(report["status"], "REJECTED")
        self.assertEqual(report["kind"], policy.AVATAR_CONFIRMATION_QUOTA_MISMATCH)

    def test_cli_sign_refuses_mismatched_quota_and_missing_project(self):
        from contentops.workflow import avatar_confirmation as policy
        self._answer(avatar_intro="yes", avatar_quota_budget="7pp")
        code, report = self._run(
            "sign", "--project", str(self.project), "--reviewer", "Test Reviewer",
            "--expires-at", self.FUTURE, "--quota", "14pp", "--confirm")
        self.assertEqual(code, 4, report)
        self.assertEqual(report["status"], policy.AVATAR_CONFIRMATION_QUOTA_MISMATCH)
        self.assertFalse((self.project / policy.RECEIPT).exists())

        missing = Path(self.tmp.name) / "projects" / "does-not-exist"
        code, report = self._run("check", "--project", str(missing))
        self.assertEqual(code, 4, report)
        self.assertEqual(report["status"], "PROJECT_MISSING")

    def test_produce_video_cli_exposes_the_confirmation_receipt_flag(self):
        import produce_video
        from contentops.workflow import avatar_confirmation as policy
        self._answer(avatar_intro="yes", avatar_quota_budget="7pp")
        receipt_path = self.project / policy.RECEIPT
        with mock.patch.object(produce_video, "produce",
                               return_value={"state": "QC_PASSED", "project": "demo"}) as produce, \
                redirect_stdout(io.StringIO()):
            code = produce_video.main([
                "--project", str(self.project), "--mode", "STRICT", "--diagnostic",
                "--avatar-provider", "minimax-h3", "--avatar-quota-budget", "7pp",
                "--avatar-confirmation-receipt", str(receipt_path),
            ])
        self.assertEqual(code, 0)
        self.assertEqual(
            Path(produce.call_args.kwargs["avatar_confirmation_receipt"]).resolve(),
            receipt_path.resolve())

    def test_produce_video_cli_resolves_relative_receipt_against_project_not_cwd(self):
        import produce_video
        from contentops.workflow import avatar_confirmation as policy
        self._answer(avatar_intro="yes", avatar_quota_budget="7pp")
        relative = policy.RECEIPT.as_posix()
        with mock.patch.object(produce_video, "produce",
                               return_value={"state": "QC_PASSED", "project": "demo"}) as produce, \
                redirect_stdout(io.StringIO()):
            code = produce_video.main([
                "--project", str(self.project), "--mode", "STRICT", "--diagnostic",
                "--avatar-provider", "minimax-h3", "--avatar-quota-budget", "7pp",
                "--avatar-confirmation-receipt", relative,
            ])
        self.assertEqual(code, 0)
        passed = Path(produce.call_args.kwargs["avatar_confirmation_receipt"])
        resolved = passed if passed.is_absolute() else self.project / passed
        self.assertEqual(resolved.resolve(), (self.project / policy.RECEIPT).resolve())
        self.assertNotEqual((Path.cwd() / relative).resolve(), resolved.resolve())

    def test_supplied_receipt_without_h3_provider_fails_closed(self):
        import produce_video
        from contentops.workflow import avatar_confirmation as policy
        with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
            project = Path(tmp)
            (project / "receipts").mkdir()
            (project / "project.yaml").write_text("id: receipt-no-provider\n", encoding="utf-8")
            _write(project / policy.INTENT_FILE, {
                "schema": policy.INTENT_SCHEMA,
                "account_slug": "x-superplay-future-intelligence",
                "avatar_intro": "yes", "avatar_outro": "no",
                "avatar_quota_budget": "7pp", "motion_backend": "none",
            })
            receipt_path = project / policy.RECEIPT
            policy.sign_confirmation(
                project, reviewer="Test Reviewer", expires_at=self.FUTURE,
                repo_root=ROOT)
            with mock.patch.object(produce_video, "_guard_checkout", return_value={}), \
                    mock.patch.object(produce_video, "_prepare_brief_inputs") as prepare, \
                    mock.patch.object(produce_video.m5_production, "build") as build:
                with self.assertRaises(produce_video.m5_production.M5Blocked) as ctx:
                    produce_video.produce(project, avatar_confirmation_receipt=receipt_path)
            self.assertIn(policy.AVATAR_CONFIRMATION_PROVIDER_MISMATCH, str(ctx.exception))
            build.assert_not_called()
            prepare.assert_not_called()


class RuntimeReadinessTests(FixtureCase):
    def test_missing_provider_keys_block_before_render(self):
        self._answer()
        with mock.patch.object(gates, "_env_has", return_value=False):
            report = gates.check(self.project, root=ROOT)
        gate = next(r for r in report["gates"] if r["gate"] == "runtime_readiness")
        self.assertFalse(gate["ok"])
        joined = " ".join(gate["problems"])
        self.assertIn("MINIMAX", joined)
        self.assertIn("ONLINE_ASR_BLOCKED", joined)
        self.assertFalse(report["ok"])

    def test_unused_m5_source_refs_no_longer_block_the_v2_runtime(self):
        """ADR-031: source/source-refs.json is an M5 clip-motion input only."""
        _seed_asr_policy(self.project)
        self._answer()
        (self.project / "sources" / "source-refs.json").unlink()
        gate = next(r for r in gates.check(self.project, root=ROOT)["gates"]
                    if r["gate"] == "runtime_readiness")
        self.assertTrue(gate["ok"], gate)
        self.assertFalse(any("source-refs.json" in p for p in gate["problems"]))

    def test_missing_hyperframes_runtime_blocks_runtime_readiness(self):
        _seed_asr_policy(self.project)
        self._answer()
        missing = {"ok": False, "problems": [
            "HYPERFRAMES_RUNTIME_NOT_INSTALLED: pinned HyperFrames 0.10.84 is not installed"],
            "version": "0.10.84", "renderer": "hyperframes"}
        with mock.patch.object(gates, "_hyperframes_runtime_present", return_value=missing):
            gate = next(r for r in gates.check(self.project, root=ROOT)["gates"]
                        if r["gate"] == "runtime_readiness")
        self.assertFalse(gate["ok"])
        self.assertTrue(any("HYPERFRAMES_RUNTIME_NOT_INSTALLED" in p
                            for p in gate["problems"]), gate)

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

    def test_motion_choices_only_offer_remotion_or_none(self):
        self.assertEqual(gates.MOTION_CHOICES, ("remotion", "none"))
        self.assertFalse(hasattr(gates, "_motion_runtime_present"))

    def test_hyperframes_runtime_probe_tracks_pin_and_installation(self):
        """Existence-only probe: pinned package.json + CLI, never a render."""
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            self.assertFalse(gates._hyperframes_runtime_present(root)["ok"])
            profile = ROOT / "config" / "media" / "video-master-chain.json"
            (root / "config" / "media").mkdir(parents=True)
            (root / "config" / "media" / "video-master-chain.json").write_bytes(
                profile.read_bytes())
            pkg_dir = root / "extensions" / "hyperframes-composer"
            pkg_dir.mkdir(parents=True)
            (pkg_dir / "package.json").write_text(
                (ROOT / "extensions" / "hyperframes-composer" / "package.json")
                .read_text(encoding="utf-8"), encoding="utf-8")
            installed = pkg_dir / "node_modules" / "hyperframes"
            (installed / "bin").mkdir(parents=True)
            (installed / "package.json").write_text(
                json.dumps({"version": "0.10.83"}), encoding="utf-8")
            (installed / "bin" / "hyperframes.mjs").write_text(
                "// fixture only\n", encoding="utf-8")
            mismatched = gates._hyperframes_runtime_present(root)
            self.assertFalse(mismatched["ok"], mismatched)
            self.assertTrue(any("HYPERFRAMES_RUNTIME_VERSION_MISMATCH" in p
                                for p in mismatched["problems"]), mismatched)
            (installed / "package.json").write_text(
                json.dumps({"version": "0.10.84"}), encoding="utf-8")
            ready = gates._hyperframes_runtime_present(root)
            self.assertTrue(ready["ok"], ready)
            self.assertEqual(ready["version"], "0.10.84")
            self.assertEqual(ready["renderer"], "hyperframes")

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
    QUOTES = (("a", "First excerpt"), ("b", "Second excerpt"))

    def _evidence(self, root, source, quotes=None):
        import hashlib

        quotes = quotes or self.QUOTES
        rel = source.relative_to(root).as_posix()
        _write(self.project / "sources/source-refs.json", {
            "schema": "contentops.m5-source-refs/v1",
            "refs": [{"id": "source", "path": rel, "type": "repo_doc",
                      "title": "Fixture", "permission": "CREATED_BY_OWNER",
                      "url": "https://example.org/source"}],
        })
        _write(self.project / "script/claims.json", {
            "schema": "contentops.claim-ledger/v1",
            "claims": [{"id": claim, "text": "Fixture", "artifacts": ["source"], "quotes": [quote]}
                       for claim, quote in quotes],
        })
        _write(self.project / "script/script.json", {"lines": [
            {"id": "l1", "claim": quotes[0][0], "asset_id": "shot_a"},
            {"id": "l2", "claim": quotes[1][0], "asset_id": "shot_a"}]})
        (self.project / "script/master.md").write_text(
            "[a](https://example.org/source) [b](https://example.org/source)", encoding="utf-8")
        pack = {"items": [{"evidence_id": "source", "url": "https://example.org/source",
                           "sha256": hashlib.sha256(source.read_bytes()).hexdigest()}]}
        _write(self.project / "00_brief/evidence-pack.json", pack)
        # The current contract binds the reviewed copy and pack; the review must
        # be current before the source-byte check can be the deciding gate.
        self._approve()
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
        self.assertEqual(gates.evidence_links(self.project, root=root)["state"], "EVIDENCE_SOURCE_MISSING")
        pack["items"][0]["sha256"] = "invalid"
        _write(self.project / "00_brief/evidence-pack.json", pack)
        self.assertEqual(gates.evidence_links(self.project, root=root)["state"], "EVIDENCE_SOURCE_INVALID")
        sidecar = self.project / "sources/source-refs.json"
        sidecar.unlink()
        self.assertEqual(gates.evidence_links(self.project, root=root)["state"], "EVIDENCE_SOURCE_MISSING")
        archive = copy_review.status(self.project)
        self.assertNotIn("EVIDENCE_SOURCE_MISSING", str(archive))

    def _pinned_refs(self, digest, size):
        sidecar = self.project / "sources/source-refs.json"
        ref = json.loads(sidecar.read_text(encoding="utf-8"))["refs"][0]
        ref["sha256"] = digest
        ref["bytes"] = size
        _write(sidecar, {"schema": "contentops.m5-source-refs/v1", "refs": [ref]})

    def test_pinned_source_ref_digest_and_byte_drift_report_stale(self):
        root = Path(self.tmp.name)
        source = root / "synthetic-pinned.md"
        source.write_text("First excerpt. Second excerpt.", encoding="utf-8")
        pack = self._evidence(root, source)
        original = source.read_bytes()
        self._pinned_refs(hashlib.sha256(original).hexdigest(), len(original))
        self.assertTrue(gates.evidence_links(self.project, root=root)["ok"])
        # Same size, different digest: the pinned sha256 drifted on disk.
        same_size = original.replace(b"First excerpt.", b"First excerpt!")
        self.assertEqual(len(same_size), len(original))
        source.write_bytes(same_size)
        pack["items"][0]["sha256"] = hashlib.sha256(same_size).hexdigest()
        _write(self.project / "00_brief/evidence-pack.json", pack)
        self._approve()
        self.assertEqual(gates.evidence_links(self.project, root=root)["state"], "EVIDENCE_SOURCE_STALE")
        # Pack and digest pin both follow the new bytes; only the pinned byte
        # count is left behind, so that pin must also report STALE.
        revised = same_size + b" Revised."
        source.write_bytes(revised)
        new_digest = hashlib.sha256(revised).hexdigest()
        self._pinned_refs(new_digest, len(original))
        pack["items"][0]["sha256"] = new_digest
        _write(self.project / "00_brief/evidence-pack.json", pack)
        self._approve()
        self.assertEqual(gates.evidence_links(self.project, root=root)["state"], "EVIDENCE_SOURCE_STALE")

    def test_evidence_pack_digest_case_is_normalized(self):
        root = Path(self.tmp.name)
        source = root / "synthetic-case.md"
        source.write_text("First excerpt. Second excerpt.", encoding="utf-8")
        pack = self._evidence(root, source)
        digest = hashlib.sha256(source.read_bytes()).hexdigest().upper()
        pack["items"][0]["sha256"] = digest
        _write(self.project / "00_brief/evidence-pack.json", pack)
        self._pinned_refs(digest, source.stat().st_size)
        self._approve()
        self.assertTrue(gates.evidence_links(self.project, root=root)["ok"])

    def test_actual_content_check_blocks_stale_video_source_even_after_fixture_copy_review(self):
        from process_utils import hidden_run

        pack = self._evidence(ROOT, ROOT / "docs/RUNBOOK.md", quotes=(
            ("a", "Real executable commands. Derived from actual script behavior, not assumptions."),
            ("b", "Checks: Python \u22653.10, Node \u226522, FFmpeg, ffprobe, git, Easel checkout "
                  "(v0.3.0 active; v0.2.1 rollback), repo layout."),
        ))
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
        self._approve()
        code, report = content_check()
        self.assertEqual(code, 4, report)
        self.assertIn("EVIDENCE_SOURCE_STALE", json.dumps(report))
        self.assertEqual(copy_review.status(self.project)["state"], "APPROVED")


class VideoEvidenceBindingTests(FixtureCase):
    def setUp(self):
        super().setUp()
        self.evidence_root = Path(self.tmp.name)
        refs = []
        for i, quote in [(1, "Alpha measures water."), (2, "Beta measures light.")]:
            path = f"evidence-{i}.md"
            (self.evidence_root / path).write_text(quote, encoding="utf-8")
            refs.append({"id": f"e{i}", "title": f"Report {i}", "path": path,
                         "type": "repo_doc", "permission": "CREATED_BY_OWNER",
                         "url": f"https://example.org/e{i}"})
        _write(self.project / "sources" / "source-refs.json",
               {"schema": "contentops.m5-source-refs/v1", "refs": refs})
        _write(self.project / "script" / "claims.json",
               {"schema": "contentops.claim-ledger/v1", "claims": [
                   {"id": "alpha", "text": "Alpha monitors water", "artifacts": ["e1"],
                    "quotes": ["Alpha measures water."]},
                   {"id": "beta", "text": "Beta monitors light", "artifacts": ["e2"],
                    "quotes": ["Beta measures light."]}]})
        _write(self.project / "script" / "script.json", {"lines": [
            {"id": "l1", "claim": "alpha", "asset_id": "shot_a"},
            {"id": "l2", "claim": "beta", "asset_id": "shot_a"}]})
        self.master = self.project / "script" / "master.md"
        self.master.write_text("[alpha](<https://example.org/e1>) [beta](https://example.org/e2)",
                               encoding="utf-8")
        import hashlib
        _write(self.project / "00_brief" / "evidence-pack.json", {"items": [
            {"evidence_id": ref["id"], "url": ref["url"],
             "sha256": hashlib.sha256((self.evidence_root / ref["path"]).read_bytes()).hexdigest()}
            for ref in refs]})
        self._approve()

    def test_matching_reviewed_claims_pass_then_unrelated_links_fail(self):
        self.assertTrue(gates.evidence_links(self.project, self.evidence_root)["ok"])
        self.master.write_text("[other](https://example.org/other) [extra](https://example.org/extra)",
                               encoding="utf-8")
        self._approve()
        self.assertEqual(gates.evidence_links(self.project, self.evidence_root)["state"],
                         "EVIDENCE_SOURCE_MISMATCH")

    def test_duplicate_source_for_unrelated_claim_does_not_verify(self):
        path = self.project / "script" / "claims.json"
        document = json.loads(path.read_text(encoding="utf-8"))
        document["claims"][1]["artifacts"] = ["e1"]
        _write(path, document)
        self._approve()
        self.assertEqual(gates.evidence_links(self.project, self.evidence_root)["state"],
                         "EVIDENCE_QUOTE_MISMATCH")

    def test_same_quote_in_changed_source_bytes_requires_recollection(self):
        (self.evidence_root / "evidence-1.md").write_text("Alpha measures water. Revised report.",
                                                       encoding="utf-8")
        self.assertEqual(gates.evidence_links(self.project, self.evidence_root)["state"],
                         "EVIDENCE_SOURCE_STALE")

    def test_edited_claim_or_pack_cannot_keep_previous_review(self):
        path = self.project / "script" / "claims.json"
        document = json.loads(path.read_text(encoding="utf-8"))
        document["claims"][1]["text"] = "Beta measures moonlight"
        _write(path, document)
        self.assertEqual(gates.evidence_links(self.project, self.evidence_root)["state"],
                         "EVIDENCE_REVIEW_STALE")
        self._approve()
        pack_path = self.project / "00_brief" / "evidence-pack.json"
        pack = json.loads(pack_path.read_text(encoding="utf-8"))
        pack["items"][1]["title"] = "Changed evidence entry"
        _write(pack_path, pack)
        self.assertEqual(copy_review.status(self.project)["state"], "STALE")
        with self.assertRaises(copy_review.CopyReviewRequired):
            copy_review.require_approved(self.project)
        self.assertEqual(gates.evidence_links(self.project, self.evidence_root)["state"],
                         "EVIDENCE_REVIEW_STALE")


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
        (self.project / "00_brief" / "evidence-pack.json").unlink()
        gates.ensure_evidence_pack(self.project, ROOT)
        self._approve()

    def test_actual_graphic_check_and_run_reject_stale_snapshot(self):
        import hashlib
        from process_utils import hidden_run

        source = self.project / "sources" / "fixture.md"
        original = b"One source. More detail."
        source.write_bytes(original)
        pack = self.project / "00_brief" / "evidence-pack.json"
        data = json.loads(pack.read_bytes())
        data["items"][0].update(document="sources/fixture.md", sha256=hashlib.sha256(original).hexdigest())
        _write(pack, data)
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

    def test_changed_graphic_sources_drop_stale_binding_until_human_reapproval(self):
        self._answer()
        pack_path = self.project / "00_brief" / "evidence-pack.json"
        previous = pack_path.read_bytes()
        self.assertFalse(gates.ensure_evidence_pack(self.project, ROOT)["changed"])
        draft = self.project / "draft.md"
        draft.write_text("[one](https://example.org/a) [two](https://example.org/b) "
                         "[three](https://example.org/c)", encoding="utf-8")
        self.assertEqual(gates.evidence_links(self.project, ROOT, graphic=True)["state"],
                         "EVIDENCE_SOURCE_MISMATCH")
        self.assertTrue(gates.ensure_evidence_pack(self.project, ROOT)["changed"])
        self.assertNotEqual(pack_path.read_bytes(), previous)
        self.assertEqual(gates.evidence_links(self.project, ROOT, graphic=True)["state"],
                         "EVIDENCE_REVIEW_STALE")
        self._approve()
        self.assertTrue(gates.evidence_links(self.project, ROOT, graphic=True)["ok"])
        self.assertEqual(gates.check(self.project, root=ROOT)["format"], "GRAPHIC_TEXT")

    def test_manual_pack_is_not_overwritten_and_three_duplicate_links_do_not_count(self):
        pack_path = self.project / "00_brief" / "evidence-pack.json"
        pack = json.loads(pack_path.read_text(encoding="utf-8"))
        pack["items"][0]["excerpt"] = "Reviewer kept a real source excerpt here."
        _write(pack_path, pack)
        previous = pack_path.read_bytes()
        source = pack["items"][0]["url"]
        (self.project / "draft.md").write_text(f"[a]({source}) [b]({source}) [c]({source})",
                                                   encoding="utf-8")
        self.assertEqual(gates.ensure_evidence_pack(self.project, ROOT)["state"],
                         "PRESERVED_EXTERNAL_PACK")
        self.assertEqual(pack_path.read_bytes(), previous)
        self._approve()
        self.assertEqual(gates.evidence_links(self.project, ROOT, graphic=True)["state"],
                         "EVIDENCE_SOURCE_MISMATCH")

    def test_same_graphic_sources_different_claim_require_current_review(self):
        draft = self.project / "draft.md"
        draft.write_text(draft.read_text(encoding="utf-8") + "\nAnother assertion.",
                         encoding="utf-8")
        self.assertFalse(gates.ensure_evidence_pack(self.project, ROOT)["changed"])
        self.assertEqual(gates.evidence_links(self.project, ROOT, graphic=True)["state"],
                         "EVIDENCE_REVIEW_STALE")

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
