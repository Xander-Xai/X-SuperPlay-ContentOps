#!/usr/bin/env python3
"""Round 13 (Issue #550 T8): compliance gate and platform safe-zone floor.

Covers:
* the six-step compliance gate (script / narration / visuals / subtitles /
  comments / publish settings), platform wordlist scan, AI-content label field
  and the PASS/FAIL receipt;
* hard blockers: missing checklist attestation, self-introduction opening,
  missing AI label, wordlist hit, missing title/cover;
* ``compliance_scope``: only brief-driven / checklist-scoped projects are gated;
  ``production_gates.check`` adds the independent ``compliance`` gate right
  after ``copy_review`` for a scoped project;
* the platform safe-zone floor: account DNA carries bottom 480 px (25% of 1920)
  and top 240 px (12.5%), shot-spec validation refuses a DNA-styled spec that
  shrinks below the configured floor, and the config file is the source.

Run standalone: python tests/test_compliance_gate.py
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

VIDEO_SLUGS = ("x-superplay-1024", "x-superplay-future-intelligence")


def _write(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")


def _attestations() -> dict:
    return {step: {"by": "Founder", "at": "2026-12-31"}
            for step in ("script", "narration", "visuals", "subtitles",
                         "comments", "publish_settings")}


def _checklist(**overrides) -> dict:
    document = {
        "schema": "contentops.compliance-checklist/v1",
        "platforms": ["douyin"],
        "ai_content_label": {"declared": True, "value": "AI_GENERATED",
                             "label_text": "内容由 AI 辅助制作"},
        "attestations": _attestations(),
        "publish_settings": {"comment_guidance": "置顶一条补充来源与方法，不引导站外交易"},
    }
    document.update(overrides)
    return document


def _brief(**overrides) -> dict:
    document = {
        "schema": "contentops.content-brief/v1",
        "hook_formula": "contrarian",
        "title": "同一段动画为什么看起来在翻页",
        "cover": {"main_text": "黄色二号去哪了", "conflict_line": "切构图就找不到"},
    }
    document.update(overrides)
    return document


class _Fixture:
    def __init__(self, temp: str) -> None:
        self.root = Path(temp) / "repo"
        self.project = self.root / "projects" / "demo"
        for folder in ("script", "sources", "00_brief", "compliance", "receipts"):
            (self.project / folder).mkdir(parents=True)
        _write(self.project / "project.yaml", "id: demo\naccount_slug: x-superplay-1024\n")
        _write(self.project / "00_brief" / "brief.json", _brief())
        _write(self.project / "script" / "script.json", {
            "schema": "contentops.m5-script/v1",
            "lines": [{"id": "l1", "narration": "同一段动画看起来在翻页，其实只改了构图。",
                       "caption": "同源动画，只改构图", "asset_id": "proof"}]})
        _write(self.project / "script" / "claims.json",
               {"schema": "contentops.claim-ledger/v1", "claims": []})
        proof = self.project / "sources" / "proof.txt"
        proof.write_bytes(b"measured frames\n")
        import hashlib
        _write(self.project / "sources" / "assets.json", {
            "schema": "contentops.m5-assets/v1", "assets": [{
                "id": "proof", "repo_path": "projects/demo/sources/proof.txt",
                "sha256": hashlib.sha256(proof.read_bytes()).hexdigest(),
                "type": "REAL_DOCUMENT", "permission": "CREATED_BY_OWNER",
                "generated": False, "evidence_capable": True}]})
        _write(self.project / "compliance" / "checklist.json", _checklist())

    def wordlist_repo(self, term: str) -> Path:
        _write(self.root / "config" / "compliance" / "platform-wordlists.json", {
            "schema": "contentops.compliance-wordlists/v1", "status": "PLACEHOLDER",
            "platforms": {"douyin": {"terms": [term]}}})
        return self.root


class ComplianceGateTests(unittest.TestCase):
    def test_complete_project_passes_all_six_steps(self):
        from contentops.compliance import gate

        with tempfile.TemporaryDirectory() as temp:
            fx = _Fixture(temp)
            report = gate.evaluate(fx.project, root=fx.root)
            self.assertTrue(report["ok"], report["blockers"])
            self.assertEqual(report["state"], "PASS")
            self.assertEqual([step["step"] for step in report["steps"]],
                             ["script", "narration", "visuals", "subtitles",
                              "comments", "publish_settings"])
            self.assertTrue(all(step["ok"] for step in report["steps"]))
            self.assertEqual(report["wordlist"]["status"], "MISSING")
            self.assertFalse(report["production_ready"])
            self.assertFalse(report["publish_authorized"])
            self.assertEqual(len(report["input_sha256"]), 64)

    def test_scope_requires_brief_or_checklist(self):
        from contentops.compliance import gate

        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / "plain"
            project.mkdir()
            self.assertFalse(gate.compliance_scope(project))
            _write(project / "00_brief" / "brief.json", _brief())
            self.assertTrue(gate.compliance_scope(project))

    def test_missing_checklist_attestations_and_ai_label_fail(self):
        from contentops.compliance import gate

        with tempfile.TemporaryDirectory() as temp:
            fx = _Fixture(temp)
            checklist = _checklist()
            checklist["attestations"].pop("comments")
            checklist.pop("ai_content_label")
            _write(fx.project / "compliance" / "checklist.json", checklist)
            report = gate.evaluate(fx.project, root=fx.root)
            self.assertFalse(report["ok"])
            joined = " ".join(report["blockers"])
            self.assertIn("ATTESTATION_MISSING:comments", joined)
            self.assertIn("AI_CONTENT_LABEL_MISSING", joined)
            self.assertEqual(report["state"], "FAIL")

    def test_self_introduction_opening_is_a_blocker(self):
        from contentops.compliance import gate

        with tempfile.TemporaryDirectory() as temp:
            fx = _Fixture(temp)
            _write(fx.project / "script" / "script.json", {
                "schema": "contentops.m5-script/v1",
                "lines": [{"id": "l1", "narration": "大家好，我是超玩，今天聊聊动画。",
                           "caption": "大家好", "asset_id": "proof"}]})
            report = gate.evaluate(fx.project, root=fx.root)
            self.assertFalse(report["ok"])
            self.assertTrue(any("SCRIPT_SELF_INTRODUCTION" in blocker
                                for blocker in report["blockers"]))

    def test_platform_wordlist_hit_blocks(self):
        from contentops.compliance import gate

        with tempfile.TemporaryDirectory() as temp:
            fx = _Fixture(temp)
            root = fx.wordlist_repo("翻页")
            report = gate.evaluate(fx.project, root=root)
            self.assertFalse(report["ok"])
            self.assertTrue(any("WORDLIST_HIT" in blocker for blocker in report["blockers"]))
            self.assertEqual(report["wordlist"]["status"], "PLACEHOLDER")
            self.assertFalse(report["wordlist"]["placeholders"])

    def test_missing_title_and_cover_block_publish_settings(self):
        from contentops.compliance import gate

        with tempfile.TemporaryDirectory() as temp:
            fx = _Fixture(temp)
            _write(fx.project / "00_brief" / "brief.json",
                   _brief(title="", cover={}, hook_formula=None))
            report = gate.evaluate(fx.project, root=fx.root)
            self.assertFalse(report["ok"])
            joined = " ".join(report["blockers"])
            self.assertIn("TITLE_MISSING", joined)
            self.assertIn("COVER_COPY_MISSING", joined)
            self.assertIn("HOOK_FORMULA_MISSING", joined)

    def test_generated_asset_marked_evidence_blocks_visuals(self):
        from contentops.compliance import gate

        with tempfile.TemporaryDirectory() as temp:
            fx = _Fixture(temp)
            manifest = json.loads((fx.project / "sources" / "assets.json")
                                  .read_text(encoding="utf-8"))
            manifest["assets"].append({
                "id": "ai", "repo_path": "projects/demo/sources/proof.txt",
                "sha256": manifest["assets"][0]["sha256"], "type": "GENERATED_VIDEO",
                "permission": "CREATED_BY_OWNER", "generated": True,
                "evidence_capable": True})
            _write(fx.project / "sources" / "assets.json", manifest)
            report = gate.evaluate(fx.project, root=fx.root)
            self.assertFalse(report["ok"])
            self.assertTrue(any("evidence_capable" in blocker for blocker in report["blockers"]))

    def test_cli_writes_receipt_and_ledger_classifies_it(self):
        import compliance_check
        from contentops.ledger.receipts import classify

        with tempfile.TemporaryDirectory() as temp:
            project = ROOT / "projects" / "_local" / f"tmp-compliance-{Path(temp).name[:8]}"
            try:
                (project / "script").mkdir(parents=True)
                (project / "sources").mkdir()
                (project / "00_brief").mkdir()
                (project / "compliance").mkdir()
                _write(project / "00_brief" / "brief.json", _brief())
                _write(project / "script" / "script.json", {
                    "schema": "contentops.m5-script/v1",
                    "lines": [{"id": "l1", "narration": "反常识结论先说出来。",
                               "caption": "反常识结论先说出来。", "asset_id": "proof"}]})
                (project / "sources" / "proof.txt").write_bytes(b"doc\n")
                import hashlib
                _write(project / "sources" / "assets.json", {
                    "schema": "contentops.m5-assets/v1", "assets": [{
                        "id": "proof",
                        "repo_path": project.resolve().relative_to(ROOT).as_posix() + "/sources/proof.txt",
                        "sha256": hashlib.sha256(b"doc\n").hexdigest(),
                        "type": "REAL_DOCUMENT", "permission": "CREATED_BY_OWNER",
                        "generated": False, "evidence_capable": True}]})
                _write(project / "compliance" / "checklist.json", _checklist())
                code = compliance_check.main(["--project", str(project), "--write", "--json"])
                self.assertEqual(code, 0)
                receipt = json.loads((project / "receipts" / "compliance-gate.json")
                                     .read_text(encoding="utf-8"))
                self.assertEqual(receipt["state"], "PASS")
                family = classify("receipts/compliance-gate.json", receipt)
                self.assertEqual((family.kind, family.stage), ("compliance-gate", "compliance"))
            finally:
                import shutil
                shutil.rmtree(project, ignore_errors=True)

    def test_production_gates_runs_compliance_after_copy_review_when_scoped(self):
        import production_gates as gates

        with tempfile.TemporaryDirectory() as temp:
            fx = _Fixture(temp)
            _write(fx.project / "receipts" / "production-intent.json", {
                "schema": "contentops.production-intent/v1", "account": "1024",
                "account_slug": "x-superplay-1024", "asset_policy": "supplement",
                "avatar_intro": "no", "avatar_outro": "no", "narration": "existing",
                "motion_backend": "none"})
            report = gates.check(fx.project, root=ROOT)
            names = [row["gate"] for row in report["gates"]]
            self.assertIn("compliance", names)
            self.assertEqual(names.index("compliance"), names.index("copy_review") + 1)
            compliance = next(row for row in report["gates"] if row["gate"] == "compliance")
            self.assertFalse(compliance["ok"])  # checklist fixture is present but copy review is not
            # A non-scoped project gets no compliance gate row at all.
            plain = Path(temp) / "plain"
            plain.mkdir()
            _write(plain / "receipts" / "production-intent.json", {
                "schema": "contentops.production-intent/v1", "account": "1024",
                "account_slug": "x-superplay-1024", "asset_policy": "supplement",
                "avatar_intro": "no", "avatar_outro": "no", "narration": "existing",
                "motion_backend": "none"})
            _write(plain / "project.yaml", "id: plain\naccount_slug: x-superplay-1024\n")
            plain_report = gates.check(plain, root=ROOT)
            self.assertNotIn("compliance", [row["gate"] for row in plain_report["gates"]])

    def test_host_compliance_command_is_read_only(self):
        from contentops.workbench.host import ProjectHost

        with tempfile.TemporaryDirectory() as temp:
            fx = _Fixture(temp)
            host = ProjectHost(fx.root)
            report = host.compliance(fx.project)
            self.assertEqual(report["state"], "PASS")
            self.assertTrue(report["scoped"])
            self.assertFalse((fx.project / "receipts" / "compliance-gate.json").exists())


class SafeZoneFloorTests(unittest.TestCase):
    def test_account_dna_carries_the_platform_overlay_floor(self):
        from contentops import accounts
        from contentops.media import shot_engine as se

        for slug in VIDEO_SLUGS:
            dna = accounts.load_account(accounts.accounts_dir(ROOT) / f"{slug}.json")
            zone = dna["visual"]["caption_style"]["safe_zone"]
            self.assertEqual(zone["margin_v_px"], 480, slug)
            self.assertEqual(zone["top_margin_px"], 240, slug)
            self.assertAlmostEqual(zone["side_margin_ratio"], 0.1667, places=4)
            style = se.style_from_account_dna(dna)
            self.assertAlmostEqual(style["safe_area"]["bottom_pct"], 25.0, places=3)
            self.assertAlmostEqual(style["safe_area"]["top_pct"], 240 / 1920 * 100, places=3)
            self.assertAlmostEqual(style["safe_area"]["left_pct"], 16.67, places=3)
            self.assertEqual(style["provenance"]["safe_area.top_pct"],
                             "visual.caption_style.safe_zone.top_margin_px / height")

    def test_config_profile_is_the_floor_source(self):
        from contentops.media import shot_engine as se

        profile = se.safe_zone_profile(ROOT)
        self.assertTrue(profile["present"])
        self.assertEqual(profile["source"], "config/platforms/video-safe-zone.json")
        self.assertEqual(profile["min_bottom_pct"], 25.0)
        self.assertEqual(profile["min_top_pct"], 12.5)
        self.assertEqual(profile["min_side_pct"], 16.67)
        self.assertEqual(profile["max_bottom_pct"], 35.0)
        self.assertEqual(profile["verification_status"], "DESK_RESEARCH")
        raw = json.loads((ROOT / "config" / "platforms" / "video-safe-zone.json")
                         .read_text(encoding="utf-8"))
        self.assertEqual(raw["vertical"]["bottom_px_range"], [480, 672])
        self.assertEqual(raw["by_platform"]["douyin"]["min_bottom_pct"], 25.0)

    def test_dna_styled_spec_below_the_floor_is_refused(self):
        from contentops import accounts
        from contentops.media import shot_engine as se
        from contentops.media.engine_registry import EngineError

        dna = accounts.load_account(accounts.accounts_dir(ROOT) / "x-superplay-1024.json")
        raw = {
            "shot_id": "floor-unit", "duration_ms": 3000, "width": 1080, "height": 1920,
            "fps": 30, "text": {"headline": "安全区测试"},
            "caption_events": [{"start_ms": 0, "end_ms": 1200, "text": "第一句"}],
            "visual_goal": "unit", "evidence_refs": [],
        }
        styled = se.apply_account_dna(raw, dna, account="x-superplay-1024")
        self.assertEqual(se.validate_shot_spec(styled)["safe_area"]["bottom_pct"], 25.0)
        tampered = json.loads(json.dumps(styled))
        tampered["safe_area"]["bottom_pct"] = 10.0
        with self.assertRaises(EngineError) as ctx:
            se.validate_shot_spec(tampered)
        self.assertEqual(ctx.exception.code, "SHOT_SPEC_SAFE_ZONE_FLOOR")
        # The style checker still reports a named mismatch instead of raising.
        report = se.check_account_dna_style(tampered, dna)
        self.assertFalse(report["ok"])
        self.assertIn("safe_area.bottom_pct",
                      [row["field"] for row in report["mismatches"]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
