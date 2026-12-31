#!/usr/bin/env python3
"""Round 15 (Issue #550): Host-driven ``workbench.py advance`` gaps.

Two real gaps found while running ``workbench.py advance`` on the Round 11 E2E
sandbox project (recorded ``existing`` narration, no Content Bundle):

* a direct ``produce_video.py --mode STRICT`` call — the Host driver's
  produce-video step — ignored the recorded production intent's narration
  choice and fell back to the account narration profile. On the sandbox that
  meant a real MiniMax call for a project whose signed intent recorded
  ``existing`` narration. ``production_gates.recorded_narration_kwargs`` is now
  the single mapping both ``make_content.py run`` and ``produce_video.py`` use;
* the produce-video driver step required ``receipts/bundle-handoff-video.json``
  even when the project declares no ``content_bundle``. The M5 bundle stage
  writes that handoff only for Bundle-bound projects, so the main chain stayed
  "not ready" forever and the advance loop never moved on to QC.

Offline: no provider, no network, no render. Run standalone:

    python tests/test_round15_host_advance.py
"""
from __future__ import annotations

import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import produce_video  # noqa: E402
import production_gates as gates  # noqa: E402
from contentops.easel import driver  # noqa: E402
from contentops.workbench.host import ProjectHost  # noqa: E402


def _write(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")


def _intent(project: Path, **overrides) -> dict:
    payload = {
        "schema": gates.SCHEMA,
        "project": project.name,
        "account": "thinktank",
        "account_slug": "x-superplay-future-intelligence",
        "asset_policy": "local-free",
        "avatar_intro": "no",
        "avatar_outro": "no",
        "avatar_quota_budget": None,
        "narration": "existing",
        "narration_audio": "assets/voice/recorded.wav",
        "narration_receipt": "receipts/recorded-narration.json",
        "motion_backend": "none",
        "bgm_policy": "none",
        "reviewer": "Test Reviewer",
        "opinion": "fixture",
        "production_ready": False,
        "publish_authorized": False,
    }
    payload.update(overrides)
    _write(project / "receipts" / "production-intent.json", payload)
    return payload


class _Base(unittest.TestCase):
    def setUp(self) -> None:
        (ROOT / "projects").mkdir(exist_ok=True)
        self.tmp = Path(tempfile.mkdtemp(prefix="tmp-r15-", dir=ROOT / "projects"))
        self.project = self.tmp / "e2e"
        self.project.mkdir()
        (self.project / "project.yaml").write_text("id: e2e\n", encoding="utf-8")
        self.addCleanup(shutil.rmtree, self.tmp, True)


class RecordedNarrationMappingTests(_Base):
    def test_existing_narration_maps_audio_and_receipt_paths(self):
        _write(self.project / "assets" / "voice" / "recorded.wav", "RIFF")
        _write(self.project / "receipts" / "recorded-narration.json", {"ok": True})
        intent = _intent(self.project)
        kwargs = gates.recorded_narration_kwargs(self.project, intent, root=ROOT)
        self.assertEqual(kwargs["narration_provider"], "existing")
        self.assertEqual(kwargs["narration_audio"],
                         self.project / "assets" / "voice" / "recorded.wav")
        self.assertEqual(kwargs["narration_receipt"],
                         self.project / "receipts" / "recorded-narration.json")

    def test_existing_narration_requires_both_recorded_fields(self):
        intent = _intent(self.project, narration_receipt=None)
        with self.assertRaises(gates.GateError) as caught:
            gates.recorded_narration_kwargs(self.project, intent, root=ROOT)
        self.assertEqual(caught.exception.code, "NARRATION_EXISTING_INPUT_REQUIRED")

    def test_existing_narration_refuses_missing_files(self):
        intent = _intent(self.project)
        with self.assertRaises(gates.GateError) as caught:
            gates.recorded_narration_kwargs(self.project, intent, root=ROOT)
        self.assertEqual(caught.exception.code, "NARRATION_EXISTING_INPUT_MISSING")

    def test_minimax_clone_keeps_audition_labels_and_budget(self):
        intent = _intent(self.project, narration="minimax-clone",
                         narration_voice="Chinese (Mandarin)_News_Anchor",
                         narration_model="speech-2.8-hd",
                         temporary_narration_voice=True, cost_budget_cny=0.0)
        kwargs = gates.recorded_narration_kwargs(self.project, intent, root=ROOT)
        self.assertEqual(kwargs["narration_provider"], "minimax")
        self.assertEqual(kwargs["narration_voice"], "Chinese (Mandarin)_News_Anchor")
        self.assertEqual(kwargs["narration_model"], "speech-2.8-hd")
        self.assertTrue(kwargs["temporary_narration_voice"])
        self.assertEqual(kwargs["cost_budget_cny"], 0.0)
        # No recorded voice -> the clone default, never a system voice.
        plain = _intent(self.project, narration="minimax-clone",
                        narration_voice=None, temporary_narration_voice=False)
        self.assertEqual(
            gates.recorded_narration_kwargs(self.project, plain, root=ROOT)["narration_voice"],
            "founder_primary_v1")

    def test_sapi_is_still_refused_for_an_account_bound_project(self):
        intent = _intent(self.project, narration="sapi")
        with self.assertRaises(gates.GateError) as caught:
            gates.recorded_narration_kwargs(self.project, intent, root=ROOT)
        self.assertEqual(caught.exception.code, "NARRATION_SAPI_DIAGNOSTIC_ONLY")

    def test_unknown_narration_is_refused(self):
        intent = _intent(self.project, narration="cloud-magic")
        with self.assertRaises(gates.GateError) as caught:
            gates.recorded_narration_kwargs(self.project, intent, root=ROOT)
        self.assertEqual(caught.exception.code, "NARRATION_INVALID")


class ProduceVideoRecordedIntentTests(_Base):
    def _run_main(self):
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream), contextlib.redirect_stderr(stream):
            code = produce_video.main(["--project", str(self.project), "--mode", "STRICT"])
        return code, stream.getvalue()

    def test_direct_strict_call_uses_the_recorded_narration_choice(self):
        _write(self.project / "assets" / "voice" / "recorded.wav", "RIFF")
        _write(self.project / "receipts" / "recorded-narration.json", {"ok": True})
        _intent(self.project)
        captured = {}

        def fake_produce(project, **kwargs):
            captured.update(kwargs)
            return {"state": "QC_PASSED", "project": str(project),
                    "human_review": "PENDING_FOUNDER_REVIEW"}

        with mock.patch.object(gates, "runtime_readiness",
                               return_value={"ok": True, "detail": "", "problems": []}), \
                mock.patch.object(produce_video, "produce", side_effect=fake_produce):
            code, output = self._run_main()
        self.assertEqual(code, 0, output[-500:])
        self.assertEqual(captured.get("narration_provider"), "existing")
        self.assertEqual(captured.get("narration_audio"),
                         (self.project / "assets" / "voice" / "recorded.wav").resolve())
        self.assertEqual(captured.get("narration_receipt"),
                         (self.project / "receipts" / "recorded-narration.json").resolve())

    def test_explicit_narration_flag_still_wins_over_the_intent(self):
        _write(self.project / "assets" / "voice" / "recorded.wav", "RIFF")
        _write(self.project / "receipts" / "recorded-narration.json", {"ok": True})
        _intent(self.project)
        captured = {}

        def fake_produce(project, **kwargs):
            captured.update(kwargs)
            return {"state": "QC_PASSED", "project": str(project),
                    "human_review": "PENDING_FOUNDER_REVIEW"}

        stream = io.StringIO()
        with mock.patch.object(gates, "runtime_readiness",
                               return_value={"ok": True, "detail": "", "problems": []}), \
                mock.patch.object(produce_video, "produce", side_effect=fake_produce), \
                contextlib.redirect_stdout(stream), contextlib.redirect_stderr(stream):
            code = produce_video.main([
                "--project", str(self.project), "--mode", "STRICT",
                "--narration-provider", "sapi"])
        self.assertEqual(code, 0, stream.getvalue()[-500:])
        self.assertEqual(captured.get("narration_provider"), "sapi")

    def test_missing_recorded_existing_audio_blocks_before_any_render(self):
        _intent(self.project)  # names files that do not exist
        with mock.patch.object(gates, "runtime_readiness",
                               return_value={"ok": True, "detail": "", "problems": []}), \
                mock.patch.object(produce_video, "produce") as produce_mock:
            code, output = self._run_main()
        self.assertEqual(code, 4)
        produce_mock.assert_not_called()
        self.assertIn("NARRATION_EXISTING_INPUT_MISSING", output)


class DriverReadinessTests(_Base):
    def _write_m5_run(self) -> None:
        _write(self.project / "receipts" / "m5-run.json", {
            "schema": "contentops.m5-run/v1", "project": None,
            "stages": {"preflight": {"state": "READY"}, "compose": {"state": "OK"}},
            "human_review": "PENDING_FOUNDER_REVIEW", "production_ready": False})

    def _produce_step(self):
        plan = driver.build_plan(self.project, ROOT)
        return next(step for step in plan["steps"] if step["id"] == "produce-video")

    def test_main_chain_project_is_ready_on_m5_run_without_a_bundle_handoff(self):
        self._write_m5_run()
        self.assertFalse((self.project / "receipts" / "bundle-handoff-video.json").exists())
        self.assertTrue(self._produce_step()["ready"])
        plan = driver.build_plan(self.project, ROOT)
        upcoming = driver.next_step(plan)
        self.assertIsNotNone(upcoming)

    def test_bundle_project_still_owes_the_bundle_handoff(self):
        (self.project / "project.yaml").write_text(
            "id: e2e\ncontent_bundle:\n  path: bundle.json\n  account: explorer\n"
            "  source_map:\n    S-1: R-1\n", encoding="utf-8")
        self._write_m5_run()
        self.assertFalse(self._produce_step()["ready"])
        _write(self.project / "receipts" / "bundle-handoff-video.json", {
            "schema": "contentops.bundle-handoff/v1",
            "state": "READY_FOR_PRODUCTION", "bundle_sha256": "a" * 64})
        self.assertTrue(self._produce_step()["ready"])

    def test_advance_moves_on_to_qc_after_the_m5_run_lands(self):
        _write(self.project / "receipts" / "production-intent.json", {
            "schema": gates.SCHEMA, "mode": "STRICT"})
        self._write_m5_run()
        rel = self.project.relative_to(ROOT).as_posix()
        _write(self.project / "receipts" / "agent-driver-produce-video.json", {
            "schema": "contentops.agent-driver-receipt/v1", "step": "produce-video",
            "project": rel, "argv": ["python", "x"], "cwd": ".", "executed": True,
            "returncode": 0, "status": "OK", "production_ready": False,
            "publish_authorized": False})
        (self.project / "final").mkdir(exist_ok=True)
        (self.project / "final" / "e2e.mp4").write_bytes(b"final")
        host = ProjectHost(ROOT)
        ok_proc = type("P", (), {"returncode": 0, "stdout": "", "stderr": ""})()
        fake_runner = lambda: (lambda argv, cwd=None, timeout=None: ok_proc)  # noqa: E731
        with mock.patch("contentops.workbench.host._run_command", return_value=ok_proc), \
                mock.patch.object(driver, "_runner", fake_runner):
            result = host.advance(self.project, timeout=60)
        self.assertTrue(result["advanced"], result)
        self.assertEqual(result["stage"], "qc-video")
        self.assertEqual(result["command"], "advance")
        self.assertEqual(result["operation_receipt"]["command"], "advance")


if __name__ == "__main__":
    unittest.main(verbosity=2)
