#!/usr/bin/env python3
"""Round 12 (Issue #550 T4): unified project ledger and receipt envelope.

Covers:
* the receipt registry classifies every parallel receipt schema (and fails
  closed on an unknown one);
* the ``contentops.receipt-envelope/v1`` digest/state/hashes/cost wrapper and
  its tamper check;
* ``build_ledger`` is a read-only derivation (stages, review, cost, head);
* ``refresh_ledger`` snapshots into an append-only, hash-chained event log and
  archives every observed receipt version (an overwritten receipt is kept);
* ``verify_ledger`` detects tampering and staleness;
* ``scripts/project_ledger.py`` show/events/refresh/verify.

Offline; fixtures are throwaway projects under ``projects/_local/`` (gitignored).

Run standalone: python tests/test_project_ledger.py
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from process_utils import hidden_run, python_executable  # noqa: E402

from contentops.ledger import (  # noqa: E402
    ARCHIVE_REL,
    ENVELOPE_SCHEMA,
    EVENTS_REL,
    GENESIS,
    LEDGER_SCHEMA,
    LedgerError,
    append_event,
    build_ledger,
    classify,
    envelope,
    payload_sha256,
    read_events,
    refresh_ledger,
    verify_chain,
    verify_envelope,
    verify_ledger,
)
from contentops.ledger import receipts as ledger_receipts  # noqa: E402

LOCAL = ROOT / "projects" / "_local"
CLI = str(ROOT / "scripts" / "project_ledger.py")


def _write(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


M5_RUN = {
    "schema": "contentops.m5-run/v1",
    "project": "projects/_local/x",
    "stages": {"sources": {"state": "OK"}, "compose": {"state": "OK"}},
    "production_ready": False,
    "human_review": "PENDING_FOUNDER_REVIEW",
}
PRODUCE = {
    "schema": "contentops.produce-video/v1",
    "state": "QC_PASSED", "mode": "STRICT", "rendered": True,
    "video_sha256": "a" * 64, "input_sha256": "b" * 64,
    "external_provider_calls": 3, "external_cost": 1.5,
    "external_cost_reason": "local narration only", "finished_at": "2026-12-31T01:00:00Z",
    "production_ready": False, "human_review": "PENDING_FOUNDER_REVIEW",
}
QC = {
    "schema": "contentops.qc-canonical/v1", "currency": "CURRENT", "overall": "PASS",
    "graded_target": "project://final/x.mp4", "graded_video_sha256": "c" * 64,
    "checked_at": "2026-12-31T01:05:00Z",
}
VISUAL_GATE = {
    "schema": "contentops.visual-gate/v1", "state": "WARN",
    "video_sha256": "c" * 64,
}
ENGINE = {
    "schema": "contentops.engine-receipt/v1", "engine": "ffmpeg", "contract": "compose",
    "output": {"file": "x.mp4", "sha256": "d" * 64},
    "inputs_sha256": "e" * 64, "production_ready": False,
}
VIDEO = {
    "schema": "contentops.video-receipt/v1", "status": "TECHNICALLY_CHECKED",
    "engine": "remotion", "output_sha256": "f" * 64,
    "created_at": "2026-12-31T01:02:00Z",
}
MAKE_CONTENT = {
    "schema": "contentops.make-content-run/v1", "producer_state": "QC_PASSED",
    "mode": "STRICT", "production_ready": False,
}
HUMAN_REVIEW = {
    "project": "projects/_local/x", "video_target": "project://final/x.mp4",
    "video_sha256": "c" * 64, "state": "PENDING_FOUNDER_REVIEW",
    "decision": None, "reviewer": None, "reviewed_at": None, "scores": None,
    "production_ready": False,
}


class LedgerFixture(unittest.TestCase):
    def setUp(self) -> None:
        LOCAL.mkdir(parents=True, exist_ok=True)
        self.project = Path(tempfile.mkdtemp(prefix="tmp-ledger-", dir=LOCAL))
        _write(self.project / "project.yaml", "id: ledger-test\n")

    def tearDown(self) -> None:
        shutil.rmtree(self.project, ignore_errors=True)

    def receipt(self, name: str, payload) -> Path:
        path = self.project / "receipts" / name
        _write(path, payload)
        return path

    def populate(self) -> None:
        self.receipt("m5-run.json", M5_RUN)
        self.receipt("produce-video.json", PRODUCE)
        self.receipt("make-content.json", MAKE_CONTENT)
        self.receipt("qc-report-x.json", QC)
        self.receipt("visual-gate.json", VISUAL_GATE)
        self.receipt("human-review.json", HUMAN_REVIEW)
        self.receipt("engine-receipt.json", ENGINE)
        self.receipt("video-receipt.json", VIDEO)


class ReceiptRegistryTests(unittest.TestCase):
    def test_registry_classifies_the_parallel_schemas(self):
        cases = [
            ("contentops.engine-receipt/v1", "engine-receipt", "render"),
            ("contentops.video-receipt/v1", "video-receipt", "render"),
            ("contentops.m5-run/v1", "m5-run", "production"),
            ("contentops.produce-video/v1", "produce-video", "production"),
            ("contentops.make-content-run/v1", "make-content-run", "production"),
            ("contentops.qc-canonical/v1", "qc-canonical", "qc"),
            ("contentops.visual-gate/v1", "visual-gate", "visual_qc"),
        ]
        for schema, kind, stage in cases:
            family = classify("receipts/any.json", {"schema": schema})
            self.assertIsNotNone(family, schema)
            self.assertEqual((family.kind, family.stage), (kind, stage))
        review = classify("receipts/human-review.json", HUMAN_REVIEW)
        self.assertEqual((review.kind, review.stage), ("human-review", "review"))
        compose = classify("receipts/compose.json", {"status": "OK"})
        self.assertEqual(compose.kind, "compose")
        unknown = classify("receipts/mystery.json", {"schema": "made-up/v1"})
        self.assertIsNone(unknown)

    def test_envelope_carries_digest_state_hashes_and_cost(self):
        doc = envelope("receipts/produce-video.json", PRODUCE,
                       project="projects/_local/x")
        self.assertEqual(doc["schema"], ENVELOPE_SCHEMA)
        self.assertEqual(doc["kind"], "produce-video")
        self.assertEqual(doc["state"], "QC_PASSED")
        self.assertIs(doc["ok"], True)
        self.assertEqual(doc["payload_sha256"], payload_sha256(PRODUCE))
        self.assertEqual(doc["hashes"]["video_sha256"], "a" * 64)
        self.assertEqual(doc["cost"]["external_provider_calls"], 3)
        self.assertEqual(doc["cost"]["external_cost"], 1.5)
        self.assertEqual(doc["recorded_at"], "2026-12-31T01:00:00Z")
        self.assertEqual(verify_envelope(doc, PRODUCE), [])
        tampered = dict(PRODUCE, state="BLOCKED")
        self.assertTrue(verify_envelope(doc, tampered))

    def test_unknown_schema_is_not_evidence(self):
        doc = envelope("receipts/mystery.json", {"schema": "made-up/v1"}, project="p")
        self.assertEqual(doc["kind"], "unregistered")
        self.assertIsNone(doc["ok"])
        self.assertIsNone(doc["state"])

    def test_state_and_ok_table(self):
        def ok_for(name, payload):
            doc = envelope(f"receipts/{name}", payload, project="p")
            return doc["state"], doc["ok"]

        self.assertEqual(ok_for("m5-run.json", M5_RUN), ("PENDING_FOUNDER_REVIEW", True))
        self.assertEqual(ok_for("m5-run.json", {**M5_RUN, "production_ready": True}),
                         ("PENDING_FOUNDER_REVIEW", False))
        self.assertEqual(ok_for("produce-video.json", PRODUCE), ("QC_PASSED", True))
        self.assertEqual(ok_for("produce-video.json", {**PRODUCE, "state": "BLOCKED"}),
                         ("BLOCKED", False))
        self.assertEqual(ok_for("make-content.json", MAKE_CONTENT), ("QC_PASSED", True))
        self.assertEqual(ok_for("qc.json", QC), ("PASS", True))
        self.assertEqual(ok_for("qc.json", {**QC, "overall": "FAIL"}), ("FAIL", False))
        self.assertEqual(ok_for("qc.json", {**QC, "currency": "NON_CURRENT_DIAGNOSTIC"}),
                         ("PASS", False))
        self.assertEqual(ok_for("visual-gate.json", VISUAL_GATE), ("WARN", True))
        self.assertEqual(ok_for("visual-gate.json", {**VISUAL_GATE, "state": "BLOCKED"}),
                         ("BLOCKED", False))
        self.assertEqual(ok_for("engine.json", ENGINE), ("COMPOSED", True))
        self.assertEqual(ok_for("engine.json", {**ENGINE, "output": {}}), ("COMPOSED", False))
        self.assertEqual(ok_for("video.json", VIDEO), ("TECHNICALLY_CHECKED", True))
        self.assertEqual(ok_for("human-review.json", HUMAN_REVIEW),
                         ("PENDING_FOUNDER_REVIEW", False))
        approved = {**HUMAN_REVIEW, "state": "APPROVED", "decision": "APPROVE",
                    "reviewer": "Founder"}
        self.assertEqual(ok_for("human-review.json", approved), ("APPROVED", True))

    def test_completion_constants_do_not_drift_from_the_driver(self):
        from contentops.easel import driver

        self.assertEqual(ledger_receipts.M5_DONE_STATES, driver.M5_DONE_STATES)
        self.assertEqual(ledger_receipts.HANDOFF_DONE_STATES, driver.HANDOFF_DONE_STATES)
        self.assertEqual(ledger_receipts.GRAPHIC_DONE_STATES, ("AWAITING_MANUAL_REVIEW",))


class LedgerBuildTests(LedgerFixture):
    def test_build_ledger_is_read_only_and_aggregates_every_receipt(self):
        self.populate()
        ledger = build_ledger(self.project, root=ROOT)
        self.assertEqual(ledger["schema"], LEDGER_SCHEMA)
        self.assertFalse((self.project / "ledger").exists(),
                         "build_ledger must never write")
        self.assertEqual(ledger["stages"]["production"]["state"], "QC_PASSED")
        self.assertTrue(ledger["stages"]["production"]["ok"])
        self.assertEqual(ledger["stages"]["qc"]["state"], "PASS")
        self.assertEqual(ledger["stages"]["visual_qc"]["state"], "WARN")
        # render holds both the engine receipt and the video sidecar receipt;
        # either is a valid primary, and the stage is passing.
        self.assertIn(ledger["stages"]["render"]["state"],
                      ("RENDERED", "COMPOSED", "TECHNICALLY_CHECKED"))
        self.assertTrue(ledger["stages"]["render"]["ok"])
        self.assertEqual(ledger["stages"]["review"]["state"], "PENDING_FOUNDER_REVIEW")
        self.assertFalse(ledger["stages"]["review"]["ok"])
        self.assertFalse(ledger["production_ready"])
        self.assertEqual(ledger["human_review"]["state"], "PENDING_FOUNDER_REVIEW")
        self.assertEqual(ledger["cost"]["external_provider_calls"], 3)
        self.assertEqual(ledger["cost"]["external_cost"], 1.5)
        kinds = {item["kind"] for item in ledger["receipts"]}
        self.assertTrue({"m5-run", "produce-video", "make-content-run", "qc-canonical",
                         "visual-gate", "human-review", "engine-receipt",
                         "video-receipt"} <= kinds)
        # head is stable across calls (generated_at is excluded)
        again = build_ledger(self.project, root=ROOT)
        self.assertEqual(ledger["head_sha256"], again["head_sha256"])

    def test_unreadable_receipt_fails_closed(self):
        (self.project / "receipts").mkdir(exist_ok=True)
        (self.project / "receipts" / "broken.json").write_text("{not json", encoding="utf-8")
        ledger = build_ledger(self.project, root=ROOT)
        broken = next(item for item in ledger["receipts"] if item["source"].endswith("broken.json"))
        self.assertEqual(broken["kind"], "unreadable")
        self.assertIs(broken["ok"], False)


class LedgerRefreshTests(LedgerFixture):
    def test_refresh_archives_receipts_and_appends_only_new_checkpoints(self):
        self.populate()
        first = refresh_ledger(self.project, root=ROOT, actor="test")
        self.assertTrue(first["checkpoint"]["appended"])
        self.assertEqual(first["checkpoint"]["seq"], 1)
        self.assertTrue((self.project / "ledger" / "ledger.json").is_file())
        events = read_events(self.project)
        self.assertEqual([event["kind"] for event in events], ["checkpoint"])
        self.assertTrue(verify_chain(events)["ok"])
        # every receipt version is archived byte-for-byte
        for path in sorted((self.project / "receipts").glob("*.json")):
            digest = _sha(path.read_bytes())
            archived = self.project / ARCHIVE_REL / digest / path.name
            self.assertTrue(archived.is_file(), path.name)
            self.assertEqual(archived.read_bytes(), path.read_bytes())
        # a second refresh with no change is a no-op
        ledger_bytes = (self.project / "ledger" / "ledger.json").read_bytes()
        second = refresh_ledger(self.project, root=ROOT, actor="test")
        self.assertFalse(second["checkpoint"]["appended"])
        self.assertEqual(len(read_events(self.project)), 1)
        self.assertEqual((self.project / "ledger" / "ledger.json").read_bytes(), ledger_bytes)
        self.assertTrue(verify_ledger(self.project, root=ROOT)["ok"])

    def test_overwritten_receipt_is_archived_and_superseded_event_recorded(self):
        self.receipt("qc-report-x.json", QC)
        refresh_ledger(self.project, root=ROOT, actor="test")
        events_before = (self.project / EVENTS_REL).read_bytes()
        old_sha = _sha((self.project / "receipts" / "qc-report-x.json").read_bytes())
        # overwrite the QC receipt with a newer report (FAIL -> archived, not lost)
        failed = {**QC, "overall": "FAIL", "checked_at": "2026-12-31T02:00:00Z"}
        self.receipt("qc-report-x.json", failed)
        new_sha = _sha((self.project / "receipts" / "qc-report-x.json").read_bytes())
        self.assertNotEqual(old_sha, new_sha)
        result = refresh_ledger(self.project, root=ROOT, actor="test")
        self.assertTrue(result["checkpoint"]["appended"])
        events = read_events(self.project)
        self.assertEqual([event["kind"] for event in events],
                         ["checkpoint", "receipt_superseded", "checkpoint"])
        superseded = events[1]["data"]
        self.assertEqual(superseded["previous_sha256"], old_sha)
        self.assertEqual(superseded["current_sha256"], new_sha)
        # the old bytes are still retrievable under their digest
        old_copy = self.project / ARCHIVE_REL / old_sha / "qc-report-x.json"
        new_copy = self.project / ARCHIVE_REL / new_sha / "qc-report-x.json"
        self.assertTrue(old_copy.is_file())
        self.assertTrue(new_copy.is_file())
        self.assertEqual(json.loads(old_copy.read_text(encoding="utf-8"))["overall"], "PASS")
        self.assertEqual(json.loads(new_copy.read_text(encoding="utf-8"))["overall"], "FAIL")
        # append-only: the previous log is a byte-identical prefix
        self.assertTrue((self.project / EVENTS_REL).read_bytes().startswith(events_before))
        # the ledger now reports the new state
        ledger = build_ledger(self.project, root=ROOT)
        self.assertEqual(ledger["stages"]["qc"]["state"], "FAIL")
        self.assertFalse(ledger["stages"]["qc"]["ok"])
        self.assertTrue(verify_ledger(self.project, root=ROOT)["ok"])

    def test_event_chain_detects_tampering_and_corruption(self):
        self.receipt("qc-report-x.json", QC)
        refresh_ledger(self.project, root=ROOT, actor="test")
        append_event(self.project, kind="note", actor="test", command="note",
                     summary="second event")
        events = read_events(self.project)
        self.assertEqual([event["seq"] for event in events], [1, 2])
        self.assertTrue(verify_chain(events)["ok"])
        tampered = [dict(events[0]), dict(events[1], summary="edited")]
        self.assertFalse(verify_chain(tampered)["ok"])
        # corrupting a line fails closed on read
        path = self.project / EVENTS_REL
        path.write_text(path.read_text(encoding="utf-8") + "{broken\n", encoding="utf-8")
        with self.assertRaises(LedgerError) as caught:
            read_events(self.project)
        self.assertEqual(caught.exception.code, "EVENTS_UNREADABLE")

    def test_verify_detects_stale_ledger_and_missing_archive(self):
        self.receipt("qc-report-x.json", QC)
        before = verify_ledger(self.project, root=ROOT)
        self.assertFalse(before["ok"])
        self.assertTrue(any("ledger/ledger.json is missing" in p for p in before["problems"]))
        refresh_ledger(self.project, root=ROOT, actor="test")
        self.assertTrue(verify_ledger(self.project, root=ROOT)["ok"])
        # a receipt changed after the snapshot makes the ledger stale
        self.receipt("qc-report-x.json", {**QC, "overall": "WARN"})
        stale = verify_ledger(self.project, root=ROOT)
        self.assertFalse(stale["ok"])
        self.assertTrue(any("stale" in problem for problem in stale["problems"]))
        self.assertTrue(any("archived copy" in problem for problem in stale["problems"]))

    def test_first_event_chains_from_genesis(self):
        event = append_event(self.project, kind="note", actor="test", command="note",
                             summary="first")
        self.assertEqual(event["seq"], 1)
        self.assertEqual(event["prev_sha256"], GENESIS)


class LedgerCliTests(LedgerFixture):
    def _run(self, *args):
        return hidden_run([python_executable(), CLI, *args], cwd=str(ROOT), timeout=120)

    def test_cli_show_refresh_events_verify(self):
        self.populate()
        shown = self._run("show", "--project", str(self.project), "--json")
        self.assertEqual(shown.returncode, 0, shown.stderr)
        payload = json.loads(shown.stdout)
        self.assertEqual(payload["schema"], LEDGER_SCHEMA)
        self.assertEqual(payload["stages"]["qc"]["state"], "PASS")

        before = self._run("verify", "--project", str(self.project), "--json")
        self.assertEqual(before.returncode, 1)
        self.assertFalse(json.loads(before.stdout)["ok"])

        refreshed = self._run("refresh", "--project", str(self.project), "--json")
        self.assertEqual(refreshed.returncode, 0, refreshed.stderr)
        refreshed_payload = json.loads(refreshed.stdout)
        self.assertTrue(refreshed_payload["checkpoint"]["appended"])

        after = self._run("verify", "--project", str(self.project), "--json")
        self.assertEqual(after.returncode, 0, after.stdout)
        self.assertTrue(json.loads(after.stdout)["ok"])

        events = self._run("events", "--project", str(self.project), "--json")
        self.assertEqual(events.returncode, 0)
        listed = json.loads(events.stdout)["events"]
        self.assertEqual(listed[-1]["kind"], "checkpoint")

    def test_cli_refuses_a_project_outside_the_repository(self):
        with tempfile.TemporaryDirectory() as outside:
            result = self._run("show", "--project", outside)
            self.assertEqual(result.returncode, 4)
            self.assertEqual(json.loads(result.stdout)["error"], "PROJECT_OUTSIDE_REPO")


if __name__ == "__main__":
    unittest.main(verbosity=2)
