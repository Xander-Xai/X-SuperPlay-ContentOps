#!/usr/bin/env python3
"""Round 12 (Issue #550 T5): Workbench Project Host + CLI.

Covers:
* read-only commands (list_projects / project_status / plan / review / validate)
  never write;
* write commands return operation receipts chained by
  ``previous_operation_sha256`` and append ledger events;
* ``run_stage`` is gated: unknown stage, human-only stage, missing production
  intent, failing gate check and missing final video are refused; an allowlisted
  step runs through the driver and writes its driver receipt;
* ``advance`` runs the next pending stage or reports that it is waiting;
* ``approve`` / ``reject`` are human-only: an agent actor is refused, and a
  human signature requires confirm + reviewer + scores + current evidence, then
  writes the review receipt and a ledger decision;
* ``scripts/workbench.py`` CLI mirrors the Host, and ``agent_drive.py`` is
  marked deprecated while still working.

Offline; fixtures are throwaway projects under ``projects/_local/`` (gitignored).

Run standalone: python tests/test_workbench_host.py
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from process_utils import hidden_run, python_executable  # noqa: E402

from contentops.easel import driver  # noqa: E402
from contentops.ledger import GENESIS, read_events  # noqa: E402
from contentops.workbench import host as host_module  # noqa: E402
from contentops.workbench.host import OPERATION_SCHEMA, ProjectHost  # noqa: E402

LOCAL = ROOT / "projects" / "_local"
CLI = str(ROOT / "scripts" / "workbench.py")


def _write(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _ok_proc(**overrides):
    values = {"returncode": 0, "stdout": "", "stderr": ""}
    values.update(overrides)
    return SimpleNamespace(**values)


def _make_reviewable(project: Path, slug: str) -> dict:
    """A project with a pending, signable human-review receipt and current evidence."""
    from contentops.workflow.m5_review_stage import current_quality_evidence

    target = f"project://final/{slug}.mp4"
    _write(project / "script" / "storyboard.json", {"engine": "ffmpeg", "shots": []})
    story_sha = _sha((project / "script" / "storyboard.json").read_bytes())
    video_bytes = b"final-video-bytes-for-review"
    (project / "final").mkdir(parents=True, exist_ok=True)
    (project / "final" / f"{slug}.mp4").write_bytes(video_bytes)
    video_sha = _sha(video_bytes)
    compose = {"status": "OK", "compose_attempt": {
        "run_id": "a" * 32, "promotion": "PROMOTED",
        "upstream_output_state": "CURRENT_ATTEMPT_FILE", "returncode": 0,
        "output_sha256": video_sha, "storyboard_sha256": story_sha}}
    from contentops.workflow.m5_transaction import final_identity
    identity = final_identity(project, slug, compose)
    contact = b"contact-sheet-png-bytes"
    (project / "receipts").mkdir(exist_ok=True)
    (project / "receipts" / "visual-contact-sheet.png").write_bytes(contact)
    contact_sha = _sha(contact)
    _write(project / "receipts" / "visual-qc.json", {
        "video_sha256": video_sha, "status": "PASS",
        "contact_sheet_sha256": contact_sha,
        "summary": {"extraction_failures": 0}})
    visual_sha = _sha((project / "receipts" / "visual-qc.json").read_bytes())
    _write(project / "receipts" / "visual-gate.json", {
        "schema": "contentops.visual-gate/v1", "state": "PASS",
        "video_sha256": video_sha,
        "contact_sheet": "project://receipts/visual-contact-sheet.png",
        "contact_sheet_sha256": contact_sha,
        "visual_qc_sha256": visual_sha,
        "frame_sampling": "PASS", "frame_sampling_failures": 0})
    _write(project / "receipts" / f"qc-report-{slug}.json", {
        "schema": "contentops.qc-canonical/v1", "currency": "CURRENT",
        "overall": "PASS", "graded_target": target,
        "graded_video_sha256": video_sha,
        "m5_checks": {"blocked": False, "audio_stream": True},
        "checks": []})
    proof = current_quality_evidence(project, target, video_sha)
    assert proof is not None, "fixture quality evidence must be current"
    review = {
        "project": f"projects/_local/{project.name}",
        "video_target": target, "video_sha256": video_sha,
        "final_identity": identity, "quality_evidence": proof,
        "state": "PENDING_FOUNDER_REVIEW", "production_ready": False,
        "decision": None, "reviewer": None, "reviewed_at": None, "scores": None,
        "note": "scores are null until a human fills them; this file is not an approval",
        "auto_qc_result": "PASS", "auto_qc_fails": [], "auto_qc_warns": [],
    }
    _write(project / "receipts" / "human-review.json", review)
    return review


class HostFixture(unittest.TestCase):
    def setUp(self) -> None:
        LOCAL.mkdir(parents=True, exist_ok=True)
        self.project = Path(tempfile.mkdtemp(prefix="tmp-wb-", dir=LOCAL))
        self.slug = self.project.name
        _write(self.project / "project.yaml", f"id: {self.slug}\n")
        self.host = ProjectHost(ROOT)

    def tearDown(self) -> None:
        shutil.rmtree(self.project, ignore_errors=True)

    def ops(self):
        ops_dir = self.project / "ledger" / "operations"
        return sorted(ops_dir.glob("*.json")) if ops_dir.is_dir() else []

    def assert_no_writes(self):
        self.assertFalse((self.project / "ledger").exists(),
                         "read-only Host commands must not create ledger/")

    def read_op(self, path: Path) -> dict:
        return json.loads(path.read_text(encoding="utf-8"))


class ReadOnlyCommandTests(HostFixture):
    def test_list_projects_includes_the_project(self):
        payload = self.host.list_projects()
        self.assertEqual(payload["schema"], "contentops.workbench-host/v1")
        slugs = {item["slug"] for item in payload["projects"]}
        self.assertIn(self.slug, slugs)
        entry = next(item for item in payload["projects"] if item["slug"] == self.slug)
        self.assertEqual(entry["format"], "VIDEO")
        self.assertTrue(entry["sandbox"])
        self.assertFalse(entry["production_ready"])
        self.assert_no_writes()

    def test_project_status_reports_stages_gates_and_next_step(self):
        status = self.host.project_status(self.project)
        self.assertEqual(status["schema"], "contentops.workbench-status/v1")
        self.assertEqual(status["format"], "VIDEO")
        for stage in ("intent", "copy_review", "production", "render", "qc",
                      "visual_qc", "review"):
            self.assertIn(stage, status["stages"])
        self.assertEqual(status["stages"]["production"]["state"], "MISSING")
        self.assertFalse(status["gates"]["production_intent"]["present"])
        self.assertEqual(status["waiting_on"], "produce-video")
        self.assertEqual(status["next_step"]["id"], "produce-video")
        self.assertEqual(status["next_step"]["blockers"][0]["code"],
                         "PRODUCTION_INTENT_MISSING")
        self.assertFalse(status["production_ready"])
        self.assertFalse(status["publish_authorized"])
        self.assert_no_writes()

    def test_plan_is_a_dry_run_that_never_writes(self):
        plan = self.host.plan(self.project)
        self.assertEqual(plan["schema"], "contentops.workbench-plan/v1")
        self.assertTrue(plan["dry_run"])
        self.assertFalse(plan["executed"])
        ids = [step["id"] for step in plan["steps"]]
        self.assertEqual(ids, ["host-status", "preflight-gates", "produce-video",
                               "qc-video", "human-review"])
        self.assertIn("produce-video", plan["blockers"])
        self.assertEqual(plan["blockers"]["produce-video"][0]["code"],
                         "PRODUCTION_INTENT_MISSING")
        self.assert_no_writes()

    def test_review_and_validate_are_read_only(self):
        review = self.host.review(self.project)
        self.assertEqual(review["state"], "MISSING")
        self.assertFalse(review["can_sign"])
        result = self.host.validate(self.project)
        self.assertFalse(result["ok"])
        self.assertTrue(any("ledger/ledger.json is missing" in p
                            for p in result["problems"]))
        self.assert_no_writes()


class RunStageTests(HostFixture):
    def test_human_stage_is_refused_with_an_operation_receipt(self):
        result = self.host.run_stage(self.project, "human-review")
        self.assertEqual(result["status"], "REFUSED")
        self.assertEqual(result["error"]["code"], "HUMAN_SIGNATURE_REQUIRED")
        receipt = result["operation_receipt"]
        self.assertEqual(receipt["schema"], OPERATION_SCHEMA)
        self.assertEqual(receipt["command"], "run_stage")
        self.assertEqual(receipt["stage"], "human-review")
        self.assertEqual(receipt["actor"]["kind"], "agent")
        self.assertEqual(len(receipt["input_digest"]), 64)
        self.assertEqual(receipt["status"], "REFUSED")
        self.assertEqual(receipt["previous_operation_sha256"], GENESIS)
        self.assertFalse(receipt["production_ready"])
        self.assertFalse(receipt["publish_authorized"])
        self.assertTrue(receipt["started_at"] and receipt["finished_at"])
        on_disk = self.read_op(self.project / receipt["receipt"])
        self.assertEqual(on_disk["receipt_sha256"], receipt["receipt_sha256"])
        events = read_events(self.project)
        self.assertEqual([e["kind"] for e in events], ["operation", "checkpoint"])
        self.assertEqual(events[0]["data"]["receipt_sha256"], receipt["receipt_sha256"])

    def test_unknown_stage_is_refused(self):
        result = self.host.run_stage(self.project, "publish-everything")
        self.assertEqual(result["status"], "REFUSED")
        self.assertEqual(result["error"]["code"], "STAGE_UNKNOWN")

    def test_produce_is_gated_by_intent_then_by_the_gate_check(self):
        first = self.host.run_stage(self.project, "produce-video")
        self.assertEqual(first["status"], "REFUSED")
        self.assertEqual(first["error"]["code"], "PRODUCTION_INTENT_MISSING")
        _write(self.project / "receipts" / "production-intent.json",
               {"schema": "contentops.production-intent/v1", "mode": "STRICT"})
        with mock.patch.object(host_module, "_run_command",
                               return_value=_ok_proc(returncode=4, stdout="GATES_FAILED")):
            second = self.host.run_stage(self.project, "produce-video")
        self.assertEqual(second["status"], "REFUSED")
        self.assertEqual(second["error"]["code"], "GATES_BLOCKED")
        self.assertIn("GATES_FAILED", second["error"]["detail"])

    def test_allowlisted_stage_executes_and_operation_receipts_chain(self):
        fake_runner = lambda: (lambda argv, cwd=None, timeout=None: _ok_proc())
        with mock.patch.object(driver, "_runner", fake_runner):
            first = self.host.run_stage(self.project, "host-status", timeout=60)
            second = self.host.run_stage(self.project, "host-status", timeout=60)
        self.assertEqual(first["status"], "OK")
        self.assertTrue(first["executed"])
        self.assertEqual(first["operation_receipt"]["status"], "OK")
        self.assertEqual(first["operation_receipt"]["previous_operation_sha256"], GENESIS)
        self.assertEqual(
            second["operation_receipt"]["previous_operation_sha256"],
            first["operation_receipt"]["receipt_sha256"])
        driver_receipt = self.project / "receipts" / "agent-driver-host-status.json"
        self.assertTrue(driver_receipt.is_file())
        self.assertEqual(self.host.validate(self.project)["ok"], True)

    def test_produce_runs_when_gates_pass_and_driver_is_patched(self):
        _write(self.project / "receipts" / "production-intent.json",
               {"schema": "contentops.production-intent/v1", "mode": "STRICT"})
        fake_runner = lambda: (lambda argv, cwd=None, timeout=None: _ok_proc())
        with mock.patch.object(host_module, "_run_command", return_value=_ok_proc()), \
                mock.patch.object(driver, "_runner", fake_runner):
            result = self.host.run_stage(self.project, "produce-video", timeout=60)
        self.assertEqual(result["status"], "OK")
        self.assertTrue((self.project / "receipts" /
                         "agent-driver-produce-video.json").is_file())
        self.assertEqual(result["operation_receipt"]["status"], "OK")

    def test_qc_stage_requires_the_final_video(self):
        refused = self.host.run_stage(self.project, "qc-video")
        self.assertEqual(refused["status"], "REFUSED")
        self.assertEqual(refused["error"]["code"], "FINAL_VIDEO_MISSING")
        # With the final video and the produce driver receipt present, qc runs.
        (self.project / "final").mkdir(parents=True, exist_ok=True)
        (self.project / "final" / f"{self.slug}.mp4").write_bytes(b"video")
        _write(self.project / "receipts" / "agent-driver-produce-video.json", {
            "schema": "contentops.agent-driver-receipt/v1", "step": "produce-video",
            "project": f"projects/_local/{self.slug}", "executed": True,
            "returncode": 0, "status": "OK", "production_ready": False,
            "publish_authorized": False})
        fake_runner = lambda: (lambda argv, cwd=None, timeout=None: _ok_proc())
        with mock.patch.object(driver, "_runner", fake_runner):
            result = self.host.run_stage(self.project, "qc-video", timeout=60)
        self.assertEqual(result["status"], "OK")

    def test_run_stage_dry_run_writes_nothing(self):
        result = self.host.run_stage(self.project, "host-status", execute=False)
        self.assertEqual(result["status"], "DRY_RUN")
        self.assertFalse(result["executed"])
        self.assert_no_writes()


class AdvanceTests(HostFixture):
    def test_advance_runs_the_next_stage_when_unblocked(self):
        _write(self.project / "receipts" / "production-intent.json",
               {"schema": "contentops.production-intent/v1", "mode": "STRICT"})
        fake_runner = lambda: (lambda argv, cwd=None, timeout=None: _ok_proc())
        with mock.patch.object(host_module, "_run_command", return_value=_ok_proc()), \
                mock.patch.object(driver, "_runner", fake_runner):
            result = self.host.advance(self.project, timeout=60)
        self.assertTrue(result["advanced"])
        self.assertEqual(result["stage"], "produce-video")
        self.assertEqual(result["command"], "advance")
        self.assertEqual(result["operation_receipt"]["command"], "advance")

    def test_advance_refuses_when_the_next_stage_is_gated(self):
        result = self.host.advance(self.project)
        self.assertFalse(result["advanced"])
        self.assertEqual(result["status"], "REFUSED")
        self.assertEqual(result["error"]["code"], "PRODUCTION_INTENT_MISSING")

    def test_advance_reports_waiting_when_nothing_is_pending(self):
        final = self.project / "final" / f"{self.slug}.mp4"
        final.parent.mkdir(parents=True, exist_ok=True)
        final.write_bytes(b"final")
        video_sha = _sha(b"final")
        _write(self.project / "receipts" / "bundle-handoff-video.json",
               {"schema": "contentops.bundle-handoff/v1", "state": "READY_FOR_PRODUCTION"})
        _write(self.project / "receipts" / "m5-run.json",
               {"schema": "contentops.m5-run/v1", "stages": {"compose": {"state": "OK"}},
                "human_review": "PENDING_FOUNDER_REVIEW", "production_ready": False})
        _write(self.project / "receipts" / f"qc-report-{self.slug}.json",
               {"schema": "contentops.qc-canonical/v1", "overall": "PASS",
                "currency": "CURRENT",
                "graded_target": f"project://final/{self.slug}.mp4",
                "graded_video_sha256": video_sha})
        _write(self.project / "receipts" / "human-review.json", {
            "project": f"projects/_local/{self.slug}",
            "video_target": f"project://final/{self.slug}.mp4",
            "video_sha256": video_sha, "state": "PENDING_FOUNDER_REVIEW",
            "production_ready": False, "decision": None, "reviewer": None})
        result = self.host.advance(self.project)
        self.assertFalse(result["advanced"])
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["waiting_on"], "human-review")
        self.assertEqual(result["operation_receipt"]["result"]["reason"],
                         "NO_PENDING_STAGE")


class HumanSignatureTests(HostFixture):
    def setUp(self) -> None:
        super().setUp()
        self.review = _make_reviewable(self.project, self.slug)

    def test_agent_actor_cannot_approve(self):
        before = (self.project / "receipts" / "human-review.json").read_bytes()
        result = self.host.approve(self.project, reviewer="Claude Code",
                                   scores={"hook": 4}, confirm=True)
        self.assertEqual(result["status"], "REFUSED")
        self.assertEqual(result["error"]["code"], "HUMAN_SIGNATURE_REQUIRED")
        self.assertEqual((self.project / "receipts" / "human-review.json").read_bytes(),
                         before, "a refused approval must not touch the review receipt")
        self.assertEqual(result["operation_receipt"]["status"], "REFUSED")
        self.assertEqual(result["operation_receipt"]["actor"]["kind"], "agent")
        self.assertEqual(self.host.review(self.project)["approved"], False)

    def test_signature_requires_confirm_scores_and_current_evidence(self):
        no_confirm = self.host.approve(self.project, reviewer="Alice",
                                       scores={"hook": 4}, confirm=False,
                                       actor_kind="human", actor_name="Alice")
        self.assertEqual(no_confirm["error"]["code"], "CONFIRMATION_REQUIRED")
        no_scores = self.host.approve(self.project, reviewer="Alice", scores={},
                                      confirm=True, actor_kind="human",
                                      actor_name="Alice")
        self.assertEqual(no_scores["error"]["code"], "SCORES_REQUIRED")
        # stale video bytes
        (self.project / "final" / f"{self.slug}.mp4").write_bytes(b"changed")
        stale = self.host.approve(self.project, reviewer="Alice",
                                  scores={"hook": 4}, confirm=True,
                                  actor_kind="human", actor_name="Alice")
        self.assertEqual(stale["error"]["code"], "REVIEW_STALE")
        # current bytes but changed quality evidence
        (self.project / "final" / f"{self.slug}.mp4").write_bytes(
            b"final-video-bytes-for-review")
        qc_path = self.project / "receipts" / f"qc-report-{self.slug}.json"
        qc = json.loads(qc_path.read_text(encoding="utf-8"))
        qc["overall"] = "FAIL"
        _write(qc_path, qc)
        evidence = self.host.approve(self.project, reviewer="Alice",
                                     scores={"hook": 4}, confirm=True,
                                     actor_kind="human", actor_name="Alice")
        self.assertEqual(evidence["error"]["code"], "QUALITY_EVIDENCE_STALE")
        self.assertFalse(self.host.review(self.project)["approved"])

    def test_human_approval_signs_the_review_and_records_a_decision(self):
        old_review_sha = _sha(
            (self.project / "receipts" / "human-review.json").read_bytes())
        result = self.host.approve(self.project, reviewer="Alice",
                                   scores={"hook": 4, "clarity": 5},
                                   note="watched the whole cut",
                                   confirm=True, actor_kind="human",
                                   actor_name="Alice")
        self.assertEqual(result["status"], "OK", result)
        self.assertEqual(result["decision"], "APPROVE")
        self.assertEqual(result["state"], "APPROVED")
        self.assertTrue(result["production_ready"])
        self.assertFalse(result["publish_authorized"])
        signed = json.loads(
            (self.project / "receipts" / "human-review.json").read_text(encoding="utf-8"))
        self.assertEqual(signed["decision"], "APPROVE")
        self.assertEqual(signed["state"], "APPROVED")
        self.assertEqual(signed["reviewer"], "Alice")
        self.assertEqual(signed["scores"], {"hook": 4, "clarity": 5})
        self.assertIs(signed["production_ready"], True)
        self.assertEqual(signed["signed_via"], "workbench-host/v1")
        self.assertEqual(signed["signature"]["previous_review_sha256"], old_review_sha)
        self.assertTrue(signed["reviewed_at"])
        # the existing current-video predicate accepts the signature
        from contentops.workflow.m5_review_stage import current_human_review
        predicate = current_human_review(
            self.project, ROOT, video=self.project / "final" / f"{self.slug}.mp4")
        self.assertTrue(predicate["approved"], predicate)
        review = self.host.review(self.project)
        self.assertTrue(review["approved"])
        self.assertTrue(review["production_ready"])
        self.assertEqual(review["reviewer"], "Alice")
        # the previous pending review bytes are archived, not lost
        archived = (self.project / "ledger" / "archive" / old_review_sha /
                    "human-review.json")
        self.assertTrue(archived.is_file())
        self.assertEqual(_sha(archived.read_bytes()), old_review_sha)
        self.assertIsNone(
            json.loads(archived.read_text(encoding="utf-8"))["decision"])
        # the ledger records the decision and the operation
        events = read_events(self.project)
        decisions = [e for e in events if e["kind"] == "decision"]
        self.assertEqual(len(decisions), 1)
        self.assertEqual(decisions[0]["actor"], "human:Alice")
        self.assertEqual(decisions[0]["data"]["decision"], "APPROVE")
        ledger = self.host.ledger(self.project)
        self.assertEqual(ledger["decisions"][-1]["decision"], "APPROVE")
        self.assertEqual(ledger["decisions"][-1]["reviewer"], "Alice")
        self.assertTrue(ledger["production_ready"])
        self.assertEqual(self.host.validate(self.project)["ok"], True)
        # signing again is refused: the review is no longer pending
        again = self.host.approve(self.project, reviewer="Alice",
                                  scores={"hook": 4}, confirm=True,
                                  actor_kind="human", actor_name="Alice")
        self.assertEqual(again["error"]["code"], "REVIEW_NOT_PENDING")

    def test_human_reject_marks_the_review_rejected(self):
        result = self.host.reject(self.project, reviewer="Bob",
                                  reason="claim 2 is unsupported",
                                  confirm=True, actor_kind="human",
                                  actor_name="Bob")
        self.assertEqual(result["status"], "OK", result)
        signed = json.loads(
            (self.project / "receipts" / "human-review.json").read_text(encoding="utf-8"))
        self.assertEqual(signed["decision"], "REJECT")
        self.assertEqual(signed["state"], "REJECTED")
        self.assertIs(signed["production_ready"], False)
        self.assertEqual(signed["rejection_reason"], "claim 2 is unsupported")
        review = self.host.review(self.project)
        self.assertFalse(review["approved"])
        self.assertFalse(self.host.ledger(self.project)["production_ready"])

    def test_operation_receipts_chain_and_validate_detects_tampering(self):
        first = self.host.approve(self.project, reviewer="Alice", scores={},
                                  confirm=False, actor_kind="human",
                                  actor_name="Alice")["operation_receipt"]
        second = self.host.approve(self.project, reviewer="Alice",
                                   scores={"hook": 4}, confirm=True,
                                   actor_kind="human",
                                   actor_name="Alice")["operation_receipt"]
        self.assertEqual(second["previous_operation_sha256"], first["receipt_sha256"])
        self.assertEqual(self.host.validate(self.project)["ok"], True)
        path = self.project / second["receipt"]
        tampered = json.loads(path.read_text(encoding="utf-8"))
        tampered["status"] = "REFUSED"
        _write(path, tampered)
        result = self.host.validate(self.project)
        self.assertFalse(result["ok"])
        self.assertTrue(any("receipt_sha256 mismatch" in p for p in result["problems"]))


class CliTests(HostFixture):
    def _run(self, *args):
        return hidden_run([python_executable(), CLI, *args], cwd=str(ROOT), timeout=120)

    def test_cli_plan_status_and_validate(self):
        plan = self._run("plan", str(self.project), "--json")
        self.assertEqual(plan.returncode, 0, plan.stderr)
        payload = json.loads(plan.stdout)
        self.assertTrue(payload["dry_run"])
        self.assert_no_writes()
        status = self._run("status", str(self.project), "--json")
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertEqual(json.loads(status.stdout)["schema"],
                         "contentops.workbench-status/v1")
        validated = self._run("validate", str(self.project), "--json")
        self.assertEqual(validated.returncode, 1)

    def test_cli_approve_is_a_human_signature(self):
        _make_reviewable(self.project, self.slug)
        missing_confirm = self._run("approve", str(self.project), "--reviewer", "Alice",
                                    "--score", "hook=4", "--json")
        self.assertEqual(missing_confirm.returncode, 4)
        self.assertEqual(json.loads(missing_confirm.stdout)["error"]["code"],
                         "CONFIRMATION_REQUIRED")
        signed = self._run("approve", str(self.project), "--reviewer", "Alice",
                           "--score", "hook=4", "--note", "ok", "--confirm", "--json")
        self.assertEqual(signed.returncode, 0, signed.stdout)
        payload = json.loads(signed.stdout)
        self.assertEqual(payload["decision"], "APPROVE")
        self.assertEqual(payload["reviewer"], "Alice")
        self.assertTrue(payload["production_ready"])
        status = self._run("status", str(self.project), "--json")
        self.assertTrue(json.loads(status.stdout)["human_review"]["approved"])

    def test_agent_drive_is_deprecated_but_still_works(self):
        result = hidden_run([python_executable(), str(ROOT / "scripts" / "agent_drive.py"),
                             "status"], cwd=str(ROOT), timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("DEPRECATED", result.stderr)
        self.assertIn("scripts/workbench.py", result.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
