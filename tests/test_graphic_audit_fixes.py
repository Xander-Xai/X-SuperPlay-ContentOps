#!/usr/bin/env python3
"""Regression tests for 7-platform graphic workflow audit fixes.

Covers:
1. X Articles shape & style-audit parity in graphic_daily and copy_review.
2. X Articles dry-run real delivery_gate enforcement in x_deliver.
3. Platform compliance matrix, rules_provenance freshness check, and WeChat soft limit.
4. First-release distribution cadence planning and batch_deliver release ordering + manual fallback.
5. Offline read-only channel_health inspection and graphic_operations diagnostics/compliance.

Run: python tests/test_graphic_audit_fixes.py
"""

from __future__ import annotations

import contextlib
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts", ROOT / "tests"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import batch_deliver  # noqa: E402
import copy_review as copy_review_cli  # noqa: E402
import graphic_daily  # noqa: E402
import graphic_operations  # noqa: E402
import x_deliver  # noqa: E402
import x_post  # noqa: E402
from contentops.platforms import channel_health, delivery_gate, graphic_brief, graphic_specs, wcs_bridge  # noqa: E402


def _make_png(path: Path, size: tuple[int, int] = (1600, 900)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color=(248, 250, 252)).save(path, format="PNG")
    return path


class GraphicAuditFixesTests(unittest.TestCase):
    def test_x_article_target_shape_handles_longform_and_brief_without_280_truncation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "x-article"
            _make_png(proj / "assets" / "fig1.png")
            long_prose = "Detailed engineering architecture analysis for X Articles. " * 25
            (proj / "article.md").write_text(
                f"# Agent Boundaries\n\n{long_prose}\n\n![Architecture](assets/fig1.png)\n",
                encoding="utf-8",
            )
            brief = {
                "schema": "contentops.graphic-delivery-brief/v1",
                "platform": "x",
                "account_slug": "x-superplay-future-intelligence",
                "content_id": "20261224-x-art",
                "title": "Agent Boundaries",
                "article_path": "article.md",
                "images": [{"path": "assets/fig1.png", "alt": "Architecture"}],
            }
            row = {"platform": "x", "account": "x-superplay-future-intelligence", "content_id": "20261224-x-art"}
            shape = graphic_daily.target_shape(
                proj, row, brief, require_image_review=False, require_assets=True, root=Path(tmp),
            )
            self.assertEqual(shape["blockers"], [], shape)
            self.assertGreater(shape["body_length"], 280)
            self.assertEqual(shape["inline_images"], 1)

            # Longform JSON record with missing inline image MUST be caught.
            lf_proj = Path(tmp) / "x-longform"
            lf_proj.mkdir()
            longform_meta = {
                "schema": "contentops.x-longform/v1",
                "format": "article",
                "title": "Longform Architecture",
                "account_slug": "x-superplay-future-intelligence",
                "content_id": "20261224-lf",
                "body": {"sections": [{"heading": "Part 1", "body": long_prose}]},
                "media": [{"role": "inline", "path": "assets/missing.png", "alt": "Missing"}],
            }
            lf_shape = graphic_daily.target_shape(
                lf_proj, row, longform_meta, require_image_review=False, require_assets=True, root=Path(tmp),
            )
            self.assertTrue(
                any(b.startswith("INLINE_IMAGE_MISSING:") for b in lf_shape["blockers"]),
                lf_shape,
            )

            # Real native records carry paragraphs / parts, not body/text strings.
            longform_meta["body"] = {"sections": [{"heading": "Part 1", "paragraphs": [long_prose]}]}
            longform_meta["media"] = []
            valid = graphic_daily.target_shape(lf_proj, row, longform_meta,
                                               require_image_review=False, require_assets=False, root=Path(tmp))
            self.assertGreater(valid["body_length"], 280)
            digest_before = graphic_daily.copy_digest(lf_proj, row, longform_meta)
            longform_meta["body"]["sections"][0]["paragraphs"][0] += "changed"
            self.assertNotEqual(digest_before, graphic_daily.copy_digest(lf_proj, row, longform_meta))
            longform_meta.update(format="longer_post", title="", body={"parts": [long_prose]})
            longer = graphic_daily.target_shape(lf_proj, row, longform_meta,
                                                require_image_review=False, require_assets=False, root=Path(tmp))
            self.assertGreater(longer["body_length"], 280)
            self.assertNotIn("TITLE_MISSING", longer["blockers"])

    def test_copy_review_style_audit_inspects_x_longform_articles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "x-lf"
            (proj / "longform").mkdir(parents=True)
            (proj / "longform" / "20261224-lf.json").write_text(
                json.dumps({
                    "schema": "contentops.x-longform/v1",
                    "format": "article",
                    "account_slug": "x-superplay-future-intelligence",
                    "title": "Leak Test",
                    "body": {
                        "sections": [{
                            "heading": "Oops",
                            "body": "Do not leak production_ready: false into public articles.",
                        }]
                    },
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            audit = copy_review_cli._read_style_audit(
                proj, track="graphic", account_slug="x-superplay-future-intelligence",
                platform="x", content_id="20261224-lf",
            )
            self.assertIn("INTERNAL_METADATA_LEAK:production_ready", audit["gate_blockers"])

    def test_x_deliver_article_dry_run_invokes_real_delivery_gate(self) -> None:
        from workflow_fixtures import approve_delivery_copy, prepare_research_and_grill

        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "x"
            proj.mkdir()
            from test_graphic_visual_evidence import signed_asset, raster
            cover = raster(proj, "cover-16x9.png", "navy")
            brief = graphic_brief.build_delivery_brief(
                platform="x",
                account_slug="x-superplay-future-intelligence",
                topic="Gate check",
                title="Gate Check Article",
                digest="Verify real gate call in dry-run.",
                extra={"content_id": "20261224-gate", "cover": "assets/cover-16x9.png"},
            )
            brief["cover_evidence"] = signed_asset(proj, cover, role="cover", origin="deterministic_raster", alt="Fixture cover", synthetic=True)
            (proj / "brief.json").write_text(json.dumps(brief, ensure_ascii=False), encoding="utf-8")
            (proj / "receipts").mkdir(parents=True, exist_ok=True)
            wc = graphic_brief.writing_context_payload("x-superplay-future-intelligence", "x")
            (proj / "receipts" / "writing-context.json").write_text(json.dumps(wc), encoding="utf-8")
            (proj / "article.md").write_text(
                "# Gate Check Article\n\n" + ("Concrete engineering proof for X Articles. " * 6),
                encoding="utf-8",
            )
            prepare_research_and_grill(proj, "x-superplay-future-intelligence")
            approve_delivery_copy(proj)

            refused = delivery_gate.Decision("x", delivery_gate.REFUSED, ("FORCED_TEST_REFUSAL",))
            with patch.object(delivery_gate, "authorize_delivery", return_value=refused) as mocked_gate:
                with self.assertRaises(x_post.Refusal) as ctx:
                    x_deliver.deliver(proj, "20261224-gate", execute=False, sync_article_draft=True)
                self.assertEqual(ctx.exception.code, "DELIVERY_GATE_REFUSED")
                mocked_gate.assert_called_once()

    def test_platform_spec_provenance_compliance_and_wechat_soft_limit(self) -> None:
        wx_rules = graphic_specs.rules("wechat_article")
        self.assertEqual(wx_rules["body_max_hard"], 20000)
        self.assertEqual(wx_rules["body_max_soft"], 5000)

        for pid in graphic_specs.platform_ids():
            comp = graphic_specs.compliance(pid)
            for key in ("ai_disclosure", "originality_claim", "outbound_link_policy",
                        "first_release_sensitive", "daily_cap_recommended", "channel_fit"):
                self.assertIn(key, comp, f"{pid} missing compliance.{key}")
            prov = graphic_specs.rules_provenance(pid)
            self.assertTrue(prov.get("verified_at"), pid)
            self.assertTrue(prov.get("review_due_at"), pid)
            self.assertTrue(prov.get("source_urls"), pid)

        fresh = graphic_specs.check_rule_freshness(as_of="2026-12-24")
        self.assertTrue(fresh["ok"], fresh)
        stale = graphic_specs.check_rule_freshness(as_of="2027-04-01")
        self.assertFalse(stale["ok"], stale)
        self.assertEqual(len(stale["stale"]), 7)

    def test_distribution_first_release_validation_and_batch_fallback(self) -> None:
        manifest = graphic_daily.template("2026-12-24")
        dist = graphic_daily.normalize_distribution(manifest)
        self.assertEqual(dist["first_release_platform"], "")
        self.assertEqual(dist["min_interval_minutes"], 120)

        manifest["distribution"]["first_release_platform"] = "toutiao"
        dist2 = graphic_daily.normalize_distribution(manifest)
        self.assertEqual(dist2["effective_release_order"][0], "toutiao")

        manifest["distribution"]["first_release_platform"] = "nonexistent"
        with self.assertRaisesRegex(ValueError, "first_release_platform"):
            graphic_daily.normalize_distribution(manifest)

        # Legacy root cannot execute; retain the approved manual fallback formatting contract.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            csdn_dir = root / "csdn"
            csdn_dir.mkdir()
            (csdn_dir / "article.md").write_text("# Test\n\nBody\n", encoding="utf-8")

            def _stub(argv, *, session=None):
                return 2 if "--execute" in argv else 0

            fake_pw_mod = types.ModuleType("playwright.sync_api")

            @contextlib.contextmanager
            def _fake_sync_pw():
                yield object()

            fake_pw_mod.sync_playwright = _fake_sync_pw

            @contextlib.contextmanager
            def _fake_bridge(pw, *, open_url="about:blank", refresh_token=False):
                yield {"token": "tok", "ext_id": "ext", "context": object()}

            with patch.object(batch_deliver, "MODULES", {"csdn": types.SimpleNamespace(main=_stub)}), \
                    patch.object(wcs_bridge, "bridge_session", _fake_bridge), \
                    patch.object(wcs_bridge, "ensure_playwright_browsers_path", lambda *a, **k: None), \
                    patch.dict(sys.modules, {"playwright.sync_api": fake_pw_mod}):
                rc = batch_deliver.main(["--root", str(root), "--platforms", "csdn", "--execute"])
            self.assertEqual(rc, 2)
            self.assertFalse((root / "batch-delivery-receipt.json").exists())
            fb = batch_deliver._manual_fallback_hint("csdn", csdn_dir)
            self.assertIsNotNone(fb)
            self.assertEqual(fb["mode"], "MANUAL_FALLBACK")
            self.assertIn("project://article.md", fb["files"])
            self.assertTrue(fb["checklist"]["originality_claim"])

    def test_channel_health_offline_no_secrets_and_honest_flags(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_root = Path(tmp)
            ext_dir = fake_root / ".runtime" / "wechatsync-ext"
            ext_dir.mkdir(parents=True)
            (ext_dir / "manifest.json").write_text(json.dumps({"version": "2.0.11"}), encoding="utf-8")
            tok_file = fake_root / ".runtime" / "wechatsync-token.txt"
            tok_file.write_text("super-secret-token-12345\n", encoding="utf-8")

            report = channel_health.inspect_channels(root=fake_root, as_of="2026-12-24")
            self.assertEqual(report["schema"], channel_health.SCHEMA)
            self.assertFalse(report["network_called"])
            self.assertFalse(report["live_login_verified"])
            self.assertFalse(report["published"])
            self.assertEqual(report["summary"]["total"], 7)
            self.assertTrue(report["summary"]["rules_fresh"])
            serialized = json.dumps(report, ensure_ascii=False)
            self.assertNotIn("super-secret-token-12345", serialized)

    def test_graphic_operations_diagnostic_cues_respect_sample_floor(self) -> None:
        empty = graphic_operations.diagnostic_cues("toutiao", [], "impressions", "comments")
        self.assertEqual(empty["status"], "INSUFFICIENT_DATA")
        low = graphic_operations.diagnostic_cues(
            "toutiao", [{"status": "INSUFFICIENT_DATA", "sample_count": 3}], "impressions", "comments",
        )
        self.assertEqual(low["status"], "INSUFFICIENT_DATA")
        ok = graphic_operations.diagnostic_cues(
            "toutiao", [{"status": "DESCRIPTIVE_ONLY", "sample_count": 6}], "impressions", "comments",
        )
        self.assertEqual(ok["status"], "DESCRIPTIVE_CUES_AVAILABLE")
        self.assertTrue(any("首发" in c for c in ok["cues"]), ok["cues"])


if __name__ == "__main__":
    unittest.main()
