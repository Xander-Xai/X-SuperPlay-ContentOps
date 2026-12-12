"""Offline tests for the X long-form record and its manual package.

CI runs this file directly: ``python tests/test_x_longform.py``. No network, no
provider, no renderer. Fixtures are a few bytes of a real PNG header plus a small
claim ledger under a temporary project.

What these tests are actually protecting
----------------------------------------
The compiler of this repository's rules is the *refusal*. A test that only shows
a good record passing would let every rule decay into a comment, so most cases
below assert the named code that must fire.
"""

from __future__ import annotations

import hashlib
import json
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.publish import x_formats, x_post  # noqa: E402
from contentops.publish.x_longform import (  # noqa: E402
    load_longform,
    longform_verdict,
    validate_longform,
)
from contentops.publish.x_longform_package import (  # noqa: E402
    LongformPackageBlocked,
    build_package,
)


def png_bytes(width: int, height: int) -> bytes:
    """A decodable PNG header, enough for container and dimension sniffing.

    ``x_image.image_facts`` reads the IHDR chunk and nothing else, which is the
    point: the long-form gate must measure a file without a Pillow dependency.
    """
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    chunk = struct.pack(">I", len(ihdr)) + b"IHDR" + ihdr
    crc = struct.pack(">I", zlib.crc32(b"IHDR" + ihdr) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk + crc


def write_png(path: Path, width: int, height: int) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = png_bytes(width, height)
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def account_dna() -> dict:
    return {
        "slug": "x-superplay-english",
        "allowed_languages": ["zh", "en"],
        "content_pillars": [
            {"name": "workflow_artifact"},
            {"name": "source_analysis"},
            {"name": "general_interest"},
        ],
        "publication": {
            "mode": "MANUAL_ONLY",
            "requires_status_url": True,
            "handle": None,
            "handle_status": "UNKNOWN",
        },
        "editorial": {
            "max_chars_per_post": 280,
            "max_thread_posts": 3,
            "hook_chars": 160,
            "theses_required": 3,
            "red_team_questions": 3,
            "review_dimensions": [
                {"id": name, "max": 5} for name in
                ("novelty", "evidence", "mechanism", "audience_decision",
                 "falsifiable", "tension")
            ],
            "score_floor": 24,
            "dimension_floor": 4,
            "dimension_floor_required": ["novelty", "evidence", "mechanism"],
            "recovery_fields": ["audience_job", "proof_grade",
                                "unique_artifact_ref", "experiment_variable"],
            "source_analysis_label": "SOURCE_ANALYSIS",
        },
    }


def theses() -> list:
    return [
        {"thesis": "Runtime cost tracks output tokens rather than seats",
         "evidence": "published per-million rate card",
         "counterexample": "flat enterprise agreements exist",
         "reader_action": "price the next build per output token"},
        {"thesis": "Cheaper tiers shift the bottleneck to latency",
         "evidence": "tier comparison table",
         "counterexample": "batch jobs tolerate delay fine",
         "reader_action": "split interactive from batch workloads"},
        {"thesis": "Subscription plans hide the marginal picture cost",
         "evidence": "plan quotas published as percentages",
         "counterexample": "hard monthly caps on the entry tier",
         "reader_action": "log observed allowance before scaling output"},
    ]


def review() -> dict:
    dimensions = {name: 4 for name in
                  ("novelty", "evidence", "mechanism", "audience_decision",
                   "falsifiable", "tension")}
    return {"reviewer": "Xander", "reviewed_at": "2026-12-12",
            "dimensions": dimensions, "score": sum(dimensions.values())}


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.project = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        (self.project / "notes").mkdir()
        (self.project / "notes" / "topic.md").write_text(
            "owner notes: build the pricing comparison\n", encoding="utf-8")
        self.ledger_rel = "facts/claims.json"
        ledger = {
            "schema": "contentops.claim-ledger/v1",
            "claims": [
                {"id": "C1", "text": "Output tokens are billed per million",
                 "artifacts": ["rate-card"], "quotes": ["per 1M output tokens"]},
                {"id": "C2", "text": "The dashboard shows the monthly total",
                 "artifacts": ["dashboard"], "quotes": ["monthly total"]},
            ],
        }
        ledger_path = self.project / self.ledger_rel
        ledger_path.parent.mkdir(parents=True)
        ledger_path.write_text(json.dumps(ledger), encoding="utf-8")
        self.ledger_sha = hashlib.sha256(ledger_path.read_bytes()).hexdigest()

    # -- fixtures ---------------------------------------------------------

    def media_entries(self) -> list:
        cover = write_png(self.project / "assets" / "cover.png", 1500, 600)
        data = write_png(self.project / "assets" / "price.png", 1600, 900)
        shot = write_png(self.project / "assets" / "dashboard.png", 1600, 900)
        return [
            {"id": "cover", "role": "cover", "production": "generated_support",
             "path": "assets/cover.png", "alt": "Two servos facing a price tag",
             "sha256": cover,
             "cover_copy": {"title": "What a model actually costs",
                            "subtitle": "Pricing, in one chart"}},
            {"id": "price", "role": "data", "production": "deterministic_html",
             "path": "assets/price.png", "alt": "Bar chart of output price",
             "sha256": data, "claims": ["C1"], "section": "s1",
             "facts_ref": self.ledger_rel},
            {"id": "dash", "role": "evidence", "production": "real_capture",
             "path": "assets/dashboard.png", "alt": "Billing dashboard total",
             "sha256": shot, "claims": ["C2"], "section": "s2",
             "facts_ref": self.ledger_rel},
        ]

    def article(self, **overrides) -> dict:
        record = {
            "schema": "contentops.x-longform/v1",
            "account_slug": "x-superplay-english",
            "content_id": "20261212-001",
            "format": "article",
            "language": "en",
            "mode": "source_analysis",
            "status": "draft",
            "status_url": None,
            "title": "What a model actually costs",
            "subtitle": "Pricing, in one chart",
            "hook": "Every per-seat comparison hides the number that matters.",
            "core_judgment": "Cost tracks output tokens, not seats.",
            "counter_evidence": "Flat enterprise agreements still exist.",
            "action": "Price your next build per output token.",
            "sources_note": "Rate card read 2026-12-12; prices current as of that date.",
            "body": {"sections": [
                {"id": "s1", "heading": "The rate", "claims": ["C1"],
                 "paragraphs": ["Output is $2.50 per 1M tokens."]},
                {"id": "s2", "heading": "What the bill shows", "claims": ["C2"],
                 "paragraphs": ["The dashboard reports a monthly total."]},
            ]},
            "facts": {
                "ledger_ref": self.ledger_rel,
                "locked_sha256": self.ledger_sha,
                "frozen_at": "2026-12-12",
                "checked_at": "2026-12-12",
                "claims": ["C1", "C2"],
            },
            "numbers": [
                {"text": "$2.50", "claim_id": "C1",
                 "unit": "USD per 1M output tokens",
                 "basis": "published list price", "theoretical": False,
                 "image_id": "price"},
            ],
            "media": self.media_entries(),
            "deliverables": 3,
            "audience_job": "Decide which plan to buy",
            "proof_grade": "P1",
            "unique_artifact_ref": "assets/price.png",
            "experiment_variable": "format",
            "theses": theses(),
            "red_team": ["Could a flat plan beat this?", "Is the unit right?",
                         "Does the chart match the text?"],
            "review": review(),
            "originality": {
                "purpose": "rewards_mainline",
                "ai_assistance": ["research", "fact_check"],
                "platform_eligibility": "NOT_ASSESSED",
                "author_input": {"state": "provided", "kind": "owner_notes",
                                 "ref": "notes/topic.md", "declared_by": "Xander",
                                 "declared_at": "2026-12-12"},
            },
        }
        record.update(overrides)
        return record

    def longer_post(self) -> dict:
        return {
            "schema": "contentops.x-longform/v1",
            "account_slug": "x-superplay-english",
            "content_id": "20261212-002",
            "format": "longer_post",
            "language": "en",
            "mode": "source_analysis",
            "status": "draft",
            "status_url": None,
            "hook": "The price list finally explains the plan.",
            "core_judgment": "Output tokens are the real unit of cost.",
            "counter_evidence": "Flat agreements blunt the curve.",
            "action": "Re-price one build this week.",
            "sources_note": "Rate card read 2026-12-12.",
            "body": {"parts": ["Output is $2.50 per 1M tokens, and the dashboard "
                               "reports a monthly total. That is the whole story."]},
            "facts": {
                "ledger_ref": self.ledger_rel,
                "locked_sha256": self.ledger_sha,
                "frozen_at": "2026-12-12",
                "checked_at": "2026-12-12",
                "claims": ["C1", "C2"],
            },
            "numbers": [
                {"text": "$2.50", "claim_id": "C1",
                 "unit": "USD per 1M output tokens",
                 "basis": "published list price", "theoretical": False},
            ],
            "media": [],
            "deliverables": 0,
            "audience_job": "Decide which plan to buy",
            "proof_grade": "P1",
            "unique_artifact_ref": "notes/topic.md",
            "experiment_variable": "format",
            "theses": theses(),
            "red_team": ["Could a flat plan beat this?", "Is the unit right?",
                         "Does the chart match the text?"],
            "review": review(),
            "originality": {
                "purpose": "rewards_mainline",
                "ai_assistance": ["research"],
                "platform_eligibility": "NOT_ASSESSED",
                "author_input": {"state": "provided", "kind": "owner_notes",
                                 "ref": "notes/topic.md", "declared_by": "Xander",
                                 "declared_at": "2026-12-12"},
            },
        }

    # -- helpers ----------------------------------------------------------

    def codes(self, record: dict) -> set:
        return {issue.code for issue in
                validate_longform(record, account_dna(), root=self.project)}

    def assertCode(self, record: dict, code: str) -> None:
        codes = self.codes(record)
        self.assertIn(code, codes, f"expected {code}, got {sorted(codes)}")


class CatalogTest(unittest.TestCase):
    def test_short_and_thread_read_the_account_not_a_second_number(self):
        dna = account_dna()
        profiles = x_formats.profiles(dna)
        self.assertEqual(profiles[x_formats.SHORT_POST].weight_budget, 280)
        self.assertEqual(profiles[x_formats.SHORT_POST].parts, (1, 1))
        self.assertEqual(profiles[x_formats.THREAD].parts, (2, 3))

    def test_thread_ceiling_follows_the_account(self):
        dna = account_dna()
        dna["editorial"]["max_thread_posts"] = 2
        self.assertEqual(x_formats.profiles(dna)[x_formats.THREAD].parts, (2, 2))

    def test_longer_post_does_not_inherit_the_short_budget(self):
        profile = x_formats.profiles(account_dna())[x_formats.LONGER_POST]
        self.assertNotEqual(profile.weight_budget, 280)
        self.assertEqual(profile.platform_confirmation, "NOT_CONFIRMED")

    def test_article_declares_its_structural_requirements(self):
        profile = x_formats.profiles(account_dna())[x_formats.ARTICLE]
        self.assertTrue(profile.needs_title)
        self.assertTrue(profile.needs_cover)
        self.assertTrue(profile.inline_media)
        self.assertIsNone(profile.weight_budget)
        self.assertTrue(profile.platform_confirmation, "NOT_CONFIRMED")

    def test_unknown_format_is_refused(self):
        with self.assertRaises(x_formats.UnknownFormat):
            x_formats.profile_for("longerpost", account_dna())

    def test_a_long_form_is_not_a_post_format_value(self):
        dna = account_dna()
        self.assertTrue(x_formats.is_long_form("article"))
        self.assertFalse(x_formats.is_long_form("image"))


class ShortPostRegressionTest(unittest.TestCase):
    """The 280/3 contract must not move because a long form now exists."""

    def test_account_dna_still_pins_the_short_contract(self):
        dna = json.loads((ROOT / "config" / "accounts" /
                          "x-superplay-english.json").read_text(encoding="utf-8"))
        self.assertEqual(dna["editorial"]["max_chars_per_post"], 280)
        self.assertEqual(dna["editorial"]["max_thread_posts"], 3)
        self.assertEqual(dna["visual"]["post_formats"], ["text", "image"])

    def test_the_short_gate_refuses_a_long_form_format(self):
        dna = account_dna()
        dna["visual"] = {
            "post_formats": ["text", "image"], "default_post_format": "text",
            "target": "1600x900", "formats": ["png", "jpeg"],
            "alt_sentences": [1, 2],
        }
        record = {
            "schema": "contentops.x-post/v2",
            "account_slug": "x-superplay-english",
            "content_id": "20261212-009",
            "post_format": "longer_post",
            "language": "en",
            "mode": "source_analysis",
            "status": "draft",
            "post_copy": {"parts": ["hello"]},
        }
        codes = {issue.code for issue in x_post.validate_post(record, dna)}
        self.assertIn("POST_FORMAT_UNKNOWN", codes)


class LongformValidationTest(Base):
    def test_a_complete_article_is_ready(self):
        record = self.article()
        self.assertEqual(self.codes(record), set())
        self.assertEqual(longform_verdict(record, account_dna(), root=self.project),
                         "READY")

    def test_a_complete_longer_post_is_ready(self):
        record = self.longer_post()
        self.assertEqual(self.codes(record), set())

    def test_a_short_form_format_is_refused_by_this_gate(self):
        record = self.article()
        record["format"] = "short_post"
        self.assertCode(record, "FORMAT_NOT_LONG_FORM")

    def test_an_unknown_format_is_refused(self):
        record = self.article()
        record["format"] = "blog"
        self.assertCode(record, "FORMAT_NOT_RECOGNISED")

    def test_article_without_a_title_is_refused(self):
        record = self.article(title="")
        self.assertCode(record, "TITLE_MISSING")

    def test_longer_post_may_not_carry_a_title(self):
        record = self.longer_post()
        record["title"] = "A heading it does not have"
        self.assertCode(record, "TITLE_UNEXPECTED")

    def test_a_longer_post_with_two_parts_is_a_thread(self):
        record = self.longer_post()
        record["body"] = {"parts": ["first", "second"]}
        self.assertCode(record, "TOO_MANY_PARTS")

    def test_longer_post_over_budget_is_refused_but_not_at_280(self):
        record = self.longer_post()
        record["body"] = {"parts": ["x" * 3000]}
        self.assertNotIn("COPY_TOO_LONG", self.codes(record))
        record["body"] = {"parts": ["x" * 4100]}
        self.assertCode(record, "COPY_TOO_LONG")

    def test_missing_prose_fields_are_named(self):
        record = self.article(core_judgment="")
        self.assertCode(record, "PROSE_FIELD_MISSING")

    def test_missing_facts_block_is_refused(self):
        record = self.article()
        del record["facts"]
        self.assertCode(record, "FACTS_MISSING")

    def test_unlocked_facts_are_refused(self):
        record = self.article()
        record["facts"]["locked_sha256"] = ""
        self.assertCode(record, "FACTS_UNLOCKED")

    def test_editing_the_ledger_makes_the_record_stale(self):
        record = self.article()
        path = self.project / self.ledger_rel
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["claims"][0]["text"] = "Output is billed per thousand"
        path.write_text(json.dumps(payload), encoding="utf-8")
        self.assertCode(record, "FACTS_STALE")

    def test_a_claim_the_ledger_does_not_carry_is_refused(self):
        record = self.article()
        record["facts"]["claims"] = ["C9"]
        self.assertCode(record, "FACTS_CLAIM_UNKNOWN")

    def test_a_data_image_may_not_be_generated(self):
        record = self.article()
        record["media"][1]["production"] = "generated_support"
        self.assertCode(record, "MEDIA_GENERATED_CLAIM")

    def test_evidence_must_be_a_real_capture(self):
        record = self.article()
        record["media"][2]["production"] = "deterministic_html"
        self.assertCode(record, "MEDIA_EVIDENCE_NOT_CAPTURE")

    def test_a_data_picture_may_not_be_a_screenshot(self):
        record = self.article()
        record["media"][1]["production"] = "real_capture"
        self.assertCode(record, "MEDIA_DATA_NOT_DETERMINISTIC")

    def test_four_pictures_folded_into_one_sheet_is_refused(self):
        record = self.article()
        record["media"][1]["panel_count"] = 3
        self.assertCode(record, "MEDIA_COMPOSITE_REFUSED")

    def test_promised_deliverables_must_match_the_files(self):
        record = self.article()
        record["deliverables"] = 1
        self.assertCode(record, "MEDIA_COUNT_MISMATCH")

    def test_a_cover_may_not_be_a_price_table(self):
        record = self.article()
        record["media"][0]["values"] = ["$2.50", "$9.00"]
        self.assertCode(record, "COVER_IS_DATA")

    def test_a_cover_needs_its_one_main_line(self):
        record = self.article()
        record["media"][0]["cover_copy"] = {}
        self.assertCode(record, "COVER_COPY_MISSING")

    def test_a_longer_post_has_no_separate_cover(self):
        record = self.longer_post()
        record["media"] = [self.article()["media"][0]]
        record["deliverables"] = 1
        self.assertCode(record, "COVER_UNEXPECTED")

    def test_an_article_needs_a_cover(self):
        record = self.article()
        record["media"] = [entry for entry in record["media"]
                           if entry["role"] != "cover"]
        record["deliverables"] = 2
        self.assertCode(record, "COVER_MISSING")

    def test_inline_media_must_name_a_real_section(self):
        record = self.article()
        record["media"][1]["section"] = "s9"
        self.assertCode(record, "MEDIA_PLACEMENT_UNKNOWN")

    def test_alt_is_required(self):
        record = self.article()
        record["media"][1]["alt"] = ""
        self.assertCode(record, "MEDIA_ALT_MISSING")

    def test_a_replaced_file_is_not_the_reviewed_one(self):
        record = self.article()
        record["media"][1]["sha256"] = "0" * 64
        self.assertCode(record, "MEDIA_DIGEST_MISMATCH")

    def test_a_missing_file_leaves_the_record_in_media_missing(self):
        record = self.article()
        (self.project / "assets" / "price.png").unlink()
        self.assertEqual(
            longform_verdict(record, account_dna(), root=self.project),
            "MEDIA_MISSING")

    def test_a_number_needs_a_unit_and_a_basis(self):
        record = self.article()
        record["numbers"][0]["unit"] = ""
        self.assertCode(record, "NUMBER_UNIT_MISSING")

    def test_a_number_must_state_whether_it_is_theoretical(self):
        record = self.article()
        del record["numbers"][0]["theoretical"]
        self.assertCode(record, "NUMBER_BASIS_UNSTATED")

    def test_a_bound_number_nobody_shows_is_refused(self):
        record = self.article()
        record["numbers"][0]["text"] = "$99.99"
        record["numbers"][0]["image_id"] = ""
        self.assertCode(record, "NUMBER_UNPLACED")

    def test_a_number_naming_an_unknown_claim_is_refused(self):
        record = self.article()
        record["numbers"][0]["claim_id"] = "C7"
        self.assertCode(record, "NUMBER_CLAIM_UNKNOWN")

    def test_published_without_a_url_is_refused(self):
        record = self.article(status="published", status_url=None)
        self.assertCode(record, "PUBLISHED_WITHOUT_URL")

    def test_a_status_url_must_be_a_real_post_link(self):
        record = self.article(status="published",
                              status_url="https://example.com/post/1")
        self.assertCode(record, "PUBLISHED_URL_INVALID")

    def test_a_rewards_record_without_owner_input_is_refused(self):
        record = self.article()
        record["originality"]["author_input"] = {"state": "none"}
        self.assertCode(record, "ORIGINALITY_INPUT_MISSING")

    def test_an_assistant_may_not_declare_the_owner_input(self):
        record = self.article()
        record["originality"]["author_input"]["declared_by"] = "Claude Code"
        self.assertCode(record, "ORIGINALITY_DECLARATION_MISSING")

    def test_the_review_still_needs_every_dimension(self):
        record = self.article()
        record["review"]["dimensions"]["mechanism"] = 1
        self.assertCode(record, "REVIEW_DIMENSION_LOW")


class PackageTest(Base):
    def test_a_ready_article_packages_as_a_manual_handoff(self):
        package = build_package(self.article(), account_dna(), self.project)
        self.assertEqual(package["status"], "AWAITING_MANUAL_PUBLISH")
        self.assertFalse(package["production_ready"])
        self.assertFalse(package["publish_authorized"])
        self.assertEqual(package["format"], "article")
        self.assertEqual(len(package["media"]), 3)
        self.assertEqual(package["facts"]["locked_sha256"], self.ledger_sha)

    def test_the_cover_keeps_its_title_and_is_not_a_data_entry(self):
        package = build_package(self.article(), account_dna(), self.project)
        cover = next(item for item in package["media"] if item["role"] == "cover")
        self.assertEqual(cover["cover_copy"]["title"], "What a model actually costs")
        self.assertFalse(cover["evidence_capable"])

    def test_each_inline_picture_lands_in_its_section(self):
        package = build_package(self.article(), account_dna(), self.project)
        sections = {section["id"]: section for section in package["body"]["sections"]}
        self.assertEqual([item["id"] for item in sections["s1"]["media"]], ["price"])
        self.assertEqual([item["id"] for item in sections["s2"]["media"]], ["dash"])

    def test_a_generated_picture_is_labelled_generated_in_the_package(self):
        package = build_package(self.article(), account_dna(), self.project)
        cover = next(item for item in package["media"] if item["id"] == "cover")
        self.assertTrue(cover["generated"])
        self.assertFalse(cover["evidence_capable"])

    def test_a_blocked_record_is_not_packaged(self):
        record = self.article(title="")
        with self.assertRaises(LongformPackageBlocked):
            build_package(record, account_dna(), self.project)

    def test_a_longer_post_packages_one_body(self):
        package = build_package(self.longer_post(), account_dna(), self.project)
        self.assertEqual(package["format"], "longer_post")
        self.assertEqual(len(package["body"]["parts"]), 1)
        self.assertIsNone(package["title"])


class LoadTest(Base):
    def test_a_wrong_schema_is_a_format_error(self):
        path = self.project / "bad.json"
        path.write_text(json.dumps({"schema": "contentops.x-post/v2"}),
                        encoding="utf-8")
        with self.assertRaises(Exception):
            load_longform(path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
