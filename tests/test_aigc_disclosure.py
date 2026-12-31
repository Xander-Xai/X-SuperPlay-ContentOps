#!/usr/bin/env python3
"""Offline tests for AI-content disclosure manifest (official rules mapping)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.media import aigc_disclosure as ad  # noqa: E402


class AigcDisclosureTests(unittest.TestCase):
    def test_pure_real_footage_and_human_voice_needs_no_aigc_label(self):
        d = ad.classify_disclosure(has_ai_visual=False, has_ai_audio=False, has_digital_human=False)
        self.assertFalse(d["involves_ai"])
        self.assertFalse(d["china_explicit_and_active_declaration_required"])
        self.assertEqual(d["youtube_studio_ai_use"], "NO_AI_DECLARATION_TRIGGERED")
        self.assertTrue(d["human_confirmation_required"])
        self.assertTrue(d["checklist"][0]["required"])

    def test_china_measures_requires_explicit_and_declaration_for_synthetic_voice(self):
        d = ad.classify_disclosure(has_ai_visual=False, has_ai_audio=True, has_digital_human=False, platforms=["douyin"])
        self.assertTrue(d["china_explicit_and_active_declaration_required"])
        self.assertTrue(d["per_platform"]["douyin"]["required"])
        ids = {c["id"] for c in d["checklist"] if c["required"]}
        self.assertIn("explicit_visual_label", ids)
        self.assertIn("human_platform_declaration", ids)
        self.assertIn("preserve_implicit_metadata", ids)

    def test_youtube_human_confirmation_and_exemption_flag_for_voice_only(self):
        d = ad.classify_disclosure(has_ai_visual=False, has_ai_audio=True, has_digital_human=False, platforms=["youtube"])
        self.assertEqual(d["youtube_studio_ai_use"], "CHECK_EXEMPTION_IF_OWN_VOICE_CLONE")
        self.assertTrue(d["per_platform"]["youtube"]["human_review_of_exemption"])

    def test_digital_human_triggers_youtube_review_and_tiktok(self):
        d = ad.classify_disclosure(has_ai_visual=False, has_ai_audio=False, has_digital_human=True)
        self.assertTrue(d["involves_ai"])
        self.assertEqual(d["youtube_studio_ai_use"], "REVIEW_FOR_DISCLOSURE")
        self.assertTrue(d["tiktok_ai_label_recommended"])

    def test_manifest_from_project_records_is_read_only_and_never_authorizes_publish(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            (project / "sources").mkdir()
            (project / "receipts").mkdir()
            (project / "sources" / "assets.json").write_text(json.dumps({
                "assets": [
                    {"id": "real-1", "source_type": "screen_recording"},
                    {"id": "gen-1", "generated": True, "kind": "generated_image"},
                ]
            }), encoding="utf-8")
            (project / "receipts" / "narration.json").write_text(
                json.dumps({"provider": "minimax-clone"}), encoding="utf-8")
            before = sorted(p.name for p in (project / "receipts").iterdir())
            m = ad.build_disclosure_manifest(project, platforms=["bilibili", "youtube"])
            after = sorted(p.name for p in (project / "receipts").iterdir())
            self.assertEqual(before, after, "manifest builder must not write receipts")
            self.assertEqual(m["schema"], ad.SCHEMA)
            self.assertEqual(m["signals"]["ai_asset_ids"], ["gen-1"])
            self.assertTrue(m["signals"]["has_ai_audio"])
            self.assertEqual(list(m["per_platform"].keys()), ["bilibili", "youtube"])
            self.assertFalse(m["auto_publish"])
            self.assertFalse(m["production_ready"])
            self.assertFalse(m["publish_authorized"])

    def test_rule_references_are_https_official_domains(self):
        for url in ad.RULE_REFERENCES.values():
            self.assertTrue(url.startswith("https://"))
            self.assertTrue(any(dom in url for dom in ("cac.gov.cn", "support.google.com", "tiktok.com")))


class DisclosureCompletenessRegressionTests(unittest.TestCase):
    def test_missing_records_never_claim_no_ai_triggered(self):
        with tempfile.TemporaryDirectory() as tmp:
            m = ad.build_disclosure_manifest(Path(tmp))
            self.assertFalse(m["inputs_complete"])
            self.assertNotEqual(m["youtube_studio_ai_use"], "NO_AI_DECLARATION_TRIGGERED")
            self.assertTrue(m["human_confirmation_required"])

    def test_corrupt_assets_json_is_incomplete(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            (project / "sources").mkdir()
            (project / "receipts").mkdir()
            (project / "sources" / "assets.json").write_text("{not json", encoding="utf-8")
            (project / "receipts" / "narration.json").write_text("{}", encoding="utf-8")
            m = ad.build_disclosure_manifest(project)
            self.assertFalse(m["inputs_complete"])


if __name__ == "__main__":
    unittest.main()
