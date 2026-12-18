"""Shared review across both production forms; entirely synthetic local evidence."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import bundle_draft as cli
from contentops.content_kernel.handoff import (
    GRAPHIC_TEXT, VIDEO, HandoffError, build_handoff, verify_production_handoff,
    write_handoff, write_review_plan,
)
from contentops.content_kernel import review_evidence
from contentops.workflow import copy_review
from bundle_review_fixture import approve, evidence
from test_bundle_two_formats import _bundle
from test_graphic_workflow import _input, _project


class BundleEvidenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name)
        self.bundle = _bundle()
        self.path = self.project / "bundle.json"
        self.path.write_text(json.dumps(self.bundle), encoding="utf-8")

    def plan(self, fmt=VIDEO):
        return build_handoff(
            self.bundle, "explorer", fmt, project_slug=self.project.name,
            source_map={self.bundle["source"]["source_id"]: "SYNTHETIC-LOCAL"},
            bundle_path=self.path, project_dir=self.project)

    def test_live_review_displays_exact_fact_source_and_rights(self):
        evidence(self.project, self.bundle)
        with contextlib.redirect_stdout(io.StringIO()) as output:
            result = cli.main(["review", "--project", str(self.project)])
        self.assertEqual(result, 0)
        self.assertIn("An explicitly synthetic integration claim.", output.getvalue())
        self.assertIn("CREATED_BY_OWNER", output.getvalue())
        self.assertIn("Matched excerpt", output.getvalue())
        self.assertIn("Human decisions still required", output.getvalue())
        self.assertFalse((self.project / copy_review.RECORD).exists())

    def test_explicit_plan_is_not_a_production_receipt(self):
        path = write_review_plan(self.project, self.plan())
        record = json.loads(path.read_text())
        self.assertEqual(record["state"], "REVIEW_PLAN_ONLY")
        self.assertIsNone(record["bundle_review_sha256"])
        with self.assertRaisesRegex(HandoffError, "BUNDLE_NOT_CONSUMABLE"):
            verify_production_handoff(record, project_dir=self.project)

    def test_video_and_graphic_reviews_bind_different_inputs(self):
        for fmt in (VIDEO, GRAPHIC_TEXT):
            with self.subTest(fmt=fmt):
                if fmt == GRAPHIC_TEXT:
                    _project(self.project)
                    (self.project / "graphic-input.json").write_bytes(_input(self.project).read_bytes())
                approve(self.project, self.bundle, account="explorer", fmt=fmt)
                handoff = write_handoff(self.project, self.plan(fmt))
                record = json.loads(handoff.read_text())
                self.assertIs(verify_production_handoff(record, project_dir=self.project)["status"] == "approved", True)
                changed = self.project / "00_preresearch" / "fixture-source-1.txt"
                changed.write_text("A revised fixture with different data.", encoding="utf-8")
                with self.assertRaisesRegex(HandoffError, "BUNDLE_PRODUCTION_REVIEW_REQUIRED"):
                    verify_production_handoff(record, project_dir=self.project)

    def test_review_cannot_proceed_without_rights_and_a_real_source_excerpt(self):
        evidence(self.project, self.bundle)
        path = self.project / review_evidence.BINDINGS
        payload = json.loads(path.read_text())
        payload["sources"][0]["rights_basis"] = ""
        path.write_text(json.dumps(payload))
        with self.assertRaisesRegex(ValueError, "rights basis"):
            review_evidence.project_document(self.project, self.bundle)
        evidence(self.project, self.bundle)
        ledger_path = self.project / payload["claim_ledger"]
        ledger = json.loads(ledger_path.read_text())
        ledger["claims"][0]["quotes"] = ["a quotation not present in the material"]
        ledger_path.write_text(json.dumps(ledger))
        with self.assertRaisesRegex(ValueError, "no quote occurs"):
            review_evidence.project_document(self.project, self.bundle)


if __name__ == "__main__":
    unittest.main()
