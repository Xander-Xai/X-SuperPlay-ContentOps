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
from functools import lru_cache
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
    DATA_RENDER_ENVELOPE, delivery_verdict,
    load_longform,
    longform_verdict,
    render_data_chart, review_digest,
    validate_delivery,
    validate_longform,
)
from contentops.publish.x_longform_package import (  # noqa: E402
    LongformPackageBlocked,
    build_package,
)
from contentops.workflow import preresearch  # noqa: E402


@lru_cache(maxsize=12)
def png_bytes(width: int, height: int, label: str = "") -> bytes:
    """A decodable raster; labels distinguish same-size fixture files."""
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    chunk = struct.pack(">I", len(ihdr)) + b"IHDR" + ihdr
    crc = struct.pack(">I", zlib.crc32(b"IHDR" + ihdr) & 0xFFFFFFFF)
    parts = [b"\x89PNG\r\n\x1a\n", chunk, crc]
    if label:
        payload = b"Comment\x00" + label.encode("utf-8")
        parts.append(struct.pack(">I", len(payload)) + b"tEXt" + payload
                     + struct.pack(">I", zlib.crc32(b"tEXt" + payload) & 0xFFFFFFFF))
    row = b"\0" + bytes(3 * width)
    pixels = zlib.compress(row * height, 1)
    parts += [struct.pack(">I", len(pixels)), b"IDAT", pixels,
              struct.pack(">I", zlib.crc32(b"IDAT" + pixels) & 0xffffffff)]
    parts.append(struct.pack(">I", 0) + b"IEND"
                 + struct.pack(">I", zlib.crc32(b"IEND") & 0xFFFFFFFF))
    return b"".join(parts)


def write_png(path: Path, width: int, height: int, label: str = "") -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = png_bytes(width, height, label)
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
                {"id": "C1",
                 "text": "Output tokens are billed per million at $2.50",
                 "artifacts": ["rate-card"],
                 "quotes": ["Published list price: $2.50 per 1M output tokens"],

                 "quantities": [{"text": "$2.50", "unit": "USD per 1M output tokens",
                                 "basis": "published list price", "theoretical": False,
                                 "source_quote": "Published list price: $2.50 per 1M output tokens",
                                 "statements": ["Output is $2.50 per 1M tokens.",
                                                "Output is $2.50 per 1M tokens, and the dashboard reports a monthly total. That is the whole story."]}]},
                {"id": "C2", "text": "The dashboard shows the monthly total",
                 "artifacts": ["dashboard"], "quotes": ["monthly total"]},
            ],
        }
        ledger_path = self.project / self.ledger_rel
        ledger_path.parent.mkdir(parents=True)
        ledger_path.write_text(json.dumps(ledger), encoding="utf-8")
        self.ledger_sha = hashlib.sha256(ledger_path.read_bytes()).hexdigest()

        # The sources the ledger's quotes are verified against. A ledger whose
        # quotes occur nowhere is an assertion, and the gate now says so.
        sources = {
            "sources/rate-card.md":
                "# Rate card\n\nPublished list price: $2.50 per 1M output "
                "tokens.\n",
            "sources/dashboard.md":
                "# Dashboard\n\nThe billing page shows a monthly total.\n",
        }
        for relative, text in sources.items():
            path = self.project / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

        # An unrelated input is available to test that a separately hashed file is refused.
        prices = self.project / "data" / "prices.csv"
        prices.parent.mkdir()
        prices.write_text("item,price\noutput tokens,2.50\n", encoding="utf-8")
        self.render_sha = hashlib.sha256(prices.read_bytes()).hexdigest()

        self.sign_research()

    # -- research ---------------------------------------------------------

    def artifact_refs(self) -> list:
        refs = [
            {"id": "rate-card", "type": "document", "title": "Published rate card",
             "path": "sources/rate-card.md", "permission": "OWNED"},
            {"id": "dashboard", "type": "document", "title": "Billing dashboard",
             "path": "sources/dashboard.md", "permission": "OWNED"},
        ]

        return [ref | {"sha256": hashlib.sha256((self.project / ref["path"]).read_bytes()).hexdigest()} for ref in refs]

    def sign_research(self, topic: str = "What a model actually costs", account="x-superplay-english") -> None:
        """Write the five research artifacts and a named human approval."""
        research = self.project / "00_preresearch"
        research.mkdir(exist_ok=True)
        (research / "content-intent.json").write_text(json.dumps({
            "schema": "contentops.content-intent/v1",
            "route_mode": "USER_TOPIC",
            "topic": topic,
            "account_id": account, "target_pipeline": "TEXT_ARTICLE",
            "account_profile_version": "v1",
            "route_context": {"topic_origin": "USER_INPUT", "mode": "USER_TOPIC"},
        }), encoding="utf-8")
        (research / "project-reading.md").write_text(
            "# Project reading\n\n"
            "Read `scripts/x_post.py` for the short gate, "
            "`src/contentops/publish/x_longform.py` for the long-form record and "
            "`docs/QUALITY-STANDARD.md` for the review rule. The two gates share "
            "one originality boundary and one research phase, and this read-through "
            "records what each of them already refuses before anything is written "
            "for a reader.\n", encoding="utf-8")
        (research / "outline.md").write_text(
            "# Outline\n\n- What the reader is trying to decide\n"
            "- The rate card and the unit it uses\n"
            "- What the dashboard actually shows\n"
            "- The judgement and its limits\n", encoding="utf-8")
        (research / "evidence-list.json").write_text(json.dumps({"items": [
            {"url": "https://example.com/rate-card", "kind": "official",
             "title": "Published rate card"},
            {"url": "https://example.com/dashboard", "kind": "primary",
             "title": "Billing dashboard"},
            {"url": "repo://docs/QUALITY-STANDARD.md", "kind": "interpretation",
             "title": "Repository quality standard"},
        ]}), encoding="utf-8")
        (research / "boundary.md").write_text(
            "# Boundary\n\nThis piece reads published prices on one date. It does "
            "not measure a bill, and it does not generalize to negotiated "
            "agreements.\n\nproduction_ready: false\npublish_authorized: false\n",
            encoding="utf-8")
        brief = self.project / "00_brief" / "brief.json"
        brief.parent.mkdir(exist_ok=True)
        brief.write_text(json.dumps({"schema": preresearch.BRIEF_SCHEMA, "intent": json.loads((research / "content-intent.json").read_text())}),
                         encoding="utf-8")
        preresearch.approve(self.project, reviewer="Xander",
                            opinion="Read the rate card and the dashboard myself.",
                            reviewed_at="2026-12-12T09:00:00Z")

    # -- fixtures ---------------------------------------------------------

    def media_entries(self) -> list:
        cover = write_png(self.project / "assets" / "cover.png", 1500, 600, "cover")
        chart = self.project / "assets" / "price.png"
        render_data_chart(self.project / self.ledger_rel, ["$2.50"], ["C1"]).save(chart)
        data = hashlib.sha256(chart.read_bytes()).hexdigest()
        shot = write_png(self.project / "assets" / "dashboard.png", 1600, 900,
                         "dashboard")
        entries = [
            {"id": "cover", "role": "cover", "production": "generated_support",
             "path": "assets/cover.png", "alt": "Two servos facing a price tag",
             "sha256": cover,
             "cover_copy": {"title": "What a model actually costs",
                            "subtitle": "Pricing, in one chart"}},
            {"id": "price", "role": "data", "production": "deterministic_raster",
             "path": "assets/price.png", "alt": "Bar chart of output price",
             "sha256": data, "claims": ["C1"], "section": "s1",
             "facts_ref": self.ledger_rel, "values": ["$2.50"],
             "render": {"renderer": DATA_RENDER_ENVELOPE, "input_ref": self.ledger_rel,
                        "input_sha256": self.ledger_sha,
                        "values": ["$2.50"]}},
            {"id": "dash", "role": "evidence", "production": "real_capture",
             "path": "assets/dashboard.png", "alt": "Billing dashboard total",
             "sha256": shot, "claims": ["C2"], "section": "s2",
             "facts_ref": self.ledger_rel},
        ]

        for entry in entries:
            # Synthetic local fixture evidence, never a real owner signoff.
            synthetic = entry["production"] == "generated_support"
            review = {"schema": "contentops.media-rights-review/v1",
                      "license_id": "OWNED-GENERATED-LOCAL" if synthetic else "OWNED-BY-OPERATOR",
                      "source_url": "fixture:" + entry["id"], "synthetic": synthetic,
                      "reviewed_by": "test reviewer", "reviewed_at": "2020-01-01",
                      "attribution": ""}
            ref = f"receipts/test-rights-{entry['id']}.json"
            path = self.project / ref
            path.write_text(json.dumps(review), encoding="utf-8")
            entry["rights"] = {k: v for k, v in review.items() if k != "schema"}
            entry["rights"].update(review_evidence=ref, review_evidence_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        return entries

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
                "artifacts": self.artifact_refs(),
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
        self._bind_review(record)
        return record

    @staticmethod
    def _bind_review(record: dict) -> None:
        """A review covers this exact prose and this exact picture set."""
        if isinstance(record.get("review"), dict):
            record["review"]["copy_sha256"] = review_digest(record)

    def longer_post(self) -> dict:
        record = {
            "schema": "contentops.x-longform/v1",
            "account_slug": "x-superplay-english",
            "content_id": "20261212-002",
            "format": "longer_post",
            "topic": "What a model actually costs",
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
                "artifacts": self.artifact_refs(),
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
        self._bind_review(record)
        return record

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

    def test_same_frozen_research_serves_two_native_formats(self):
        article = build_package(self.article(), account_dna(), self.project)
        longer = build_package(self.longer_post(), account_dna(), self.project)
        self.assertEqual(article["facts"]["locked_sha256"], longer["facts"]["locked_sha256"])
        self.assertEqual(article["facts"]["ledger_ref"], longer["facts"]["ledger_ref"])
        self.assertEqual((article["format"], longer["format"]), ("article", "longer_post"))
        self.assertTrue(article["media"])
        self.assertFalse(longer["media"])
        for package in (article, longer):
            self.assertFalse(package["publish_authorized"])

    def test_package_is_portable_copy_with_reviewed_bytes_alt_and_order(self):
        import zipfile
        from contentops.publish.x_longform_package import write_package
        result = write_package(self.project, self.article(), account_dna())
        archive = self.project / result["portable_path"]
        self.assertEqual(hashlib.sha256(archive.read_bytes()).hexdigest(), result["portable_sha256"])
        with zipfile.ZipFile(archive) as z:
            manifest = json.loads(z.read("media-manifest.json"))
            article = z.read("article.md").decode()
            self.assertFalse(manifest["publish_authorized"])
            self.assertIn("## The rate", article)
            self.assertFalse(any(n.startswith(("facts/", "sources/", "notes/")) for n in z.namelist()))
            for item in manifest["media"]:
                self.assertEqual(hashlib.sha256(z.read(item["file"])).hexdigest(), item["sha256"])
                self.assertTrue(item["alt"])
                if item["section"]:
                    self.assertIn(item["file"], article)
            self.assertEqual(manifest["media"][0]["role"], "cover")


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


class NumberCounterexampleTest(Base):
    """The failures the review found: a number nobody bound, and 40 vs 400."""

    def test_a_body_number_with_no_numbers_block_is_refused(self):
        record = self.article(numbers=None)
        record["body"]["sections"][0]["paragraphs"] = ["Output is $2.50 per 1M."]
        self.assertCode(record, "NUMBERS_UNBOUND")

    def test_an_empty_numbers_block_still_checks_the_body(self):
        record = self.article(numbers=[])
        self.assertCode(record, "NUMBERS_UNBOUND")

    def test_a_body_number_that_disagrees_with_the_ledger_is_refused(self):
        # The ledger quote says 2.50; the body would say 4.00.
        record = self.article()
        record["body"]["sections"][0]["paragraphs"] = ["Output is $4.00 per 1M."]
        record["numbers"][0]["text"] = "$4.00"
        record["media"][1]["render"]["values"] = ["$4.00"]
        record["media"][1]["values"] = ["$4.00"]
        self.assertCode(record, "NUMBER_NOT_IN_CLAIM")

    def test_a_number_bound_to_the_wrong_claim_is_refused(self):
        record = self.article()
        record["numbers"][0]["claim_id"] = "C2"
        self.assertCode(record, "NUMBER_NOT_IN_CLAIM")


class MediaCounterexampleTest(Base):
    def test_two_slots_may_not_share_one_file(self):
        record = self.article()
        record["media"][2]["path"] = record["media"][1]["path"]
        record["media"][2]["sha256"] = record["media"][1]["sha256"]
        self.assertCode(record, "MEDIA_DUPLICATE_FILE")

    def test_a_header_only_png_is_not_a_delivered_picture(self):
        record = self.article()
        header = png_bytes(1600, 900)[:33]
        path = self.project / "assets" / "truncated.png"
        path.write_bytes(header)
        record["media"][1]["path"] = "assets/truncated.png"
        record["media"][1]["sha256"] = hashlib.sha256(header).hexdigest()
        self.assertCode(record, "MEDIA_TRUNCATED")

    def test_a_non_object_media_entry_is_refused(self):
        record = self.article()
        record["media"].append("assets/extra.png")
        record["deliverables"] = 4
        self.assertCode(record, "MEDIA_INVALID")

    def test_a_relabelled_unrelated_raster_is_refused(self):
        record = self.article()
        chart = self.project / record["media"][1]["path"]
        record["media"][1]["sha256"] = write_png(chart, 800, 216, "unrelated but valid")
        self._bind_review(record)
        self.assertCode(record, "RENDER_PIXELS_UNVERIFIED")

    def test_a_licensed_but_nonreproducible_chart_is_refused(self):
        record = self.article()
        record["media"][1]["production"] = "existing_licensed"
        self.assertCode(record, "MEDIA_DATA_NOT_DETERMINISTIC")

    def test_chart_font_is_relative_and_hash_bound(self):
        record = self.article()
        render = record["media"][1]["render"]
        render.update(font_ref="../font.ttf", font_sha256="0" * 64)
        self.assertCode(record, "RENDER_PIXELS_UNVERIFIED")
        font = self.project / "assets" / "local.ttf"
        font.write_bytes(b"not the pinned font")
        render["font_ref"] = "assets/local.ttf"
        self.assertCode(record, "RENDER_PIXELS_UNVERIFIED")

    def test_chinese_chart_replay_through_a_pinned_local_font(self):
        cjk = Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
        if not cjk.is_file() and sys.platform == "win32":
            cjk = Path("C:/Windows/Fonts/msyh.ttc")
        if not cjk.is_file():
            self.skipTest("optional host CJK font is not installed")
        record = self.article()
        ledger = self.project / self.ledger_rel
        captures = self.project / "sources" / "rate-card.md"
        quote = "公布费率：每百万个输出 token 二点五美元"
        captures.write_text(quote, encoding="utf-8")
        facts = json.loads(ledger.read_text())
        claim = facts["claims"][0]
        claim["quotes"] = [quote]
        row = claim["quantities"][0]
        row.update(text="二点五美元", unit="美元每百万个输出 token", basis="公布费率",
                   source_quote=quote, statements=[quote])
        ledger.write_text(json.dumps(facts, ensure_ascii=False), encoding="utf-8")
        record["body"]["sections"][0]["paragraphs"] = [quote]
        record["facts"]["artifacts"] = self.artifact_refs()
        record["facts"]["locked_sha256"] = hashlib.sha256(ledger.read_bytes()).hexdigest()
        record["numbers"][0].update({key: row[key] for key in ["text", "unit", "basis"]})
        image = record["media"][1]
        image["values"] = [row["text"]]
        font = cjk.read_bytes()
        ref = "assets/local-font.ttc"
        (self.project / ref).write_bytes(font)
        chart = self.project / image["path"]
        render_data_chart(ledger, image["values"], ["C1"], font_bytes=font).save(chart)
        image["sha256"] = hashlib.sha256(chart.read_bytes()).hexdigest()
        image["render"].update(input_sha256=record["facts"]["locked_sha256"], values=image["values"],
                               font_ref=ref, font_sha256=hashlib.sha256(font).hexdigest())
        self.assertFalse(self.codes(record), self.codes(record))
        image["render"]["font_sha256"] = "0" * 64
        self.assertCode(record, "RENDER_PIXELS_UNVERIFIED")

    def test_a_data_picture_must_prove_its_render_input(self):
        record = self.article()
        del record["media"][1]["render"]
        self.assertCode(record, "RENDER_INPUT_MISSING")

    def test_a_changed_render_input_is_refused(self):
        record = self.article()
        record["media"][1]["render"].update(input_ref="data/prices.csv", input_sha256=self.render_sha)
        self.assertCode(record, "RENDER_INPUT_MISMATCH")

    def test_a_chart_must_draw_the_number_it_is_bound_to(self):
        record = self.article()
        record["media"][1]["render"]["values"] = ["$9.99"]
        record["media"][1]["values"] = ["$9.99"]
        self.assertCode(record, "RENDER_VALUES_MISMATCH")


class FactsVerificationTest(Base):
    def test_source_bytes_cannot_drift_while_quote_stays_the_same(self):
        record = self.article()
        path = self.project / record["facts"]["artifacts"][0]["path"]
        path.write_text(path.read_text() + "\nUnapproved source version", encoding="utf-8")
        self.assertCode(record, "FACTS_UNVERIFIED")
        del record["facts"]["artifacts"][0]["sha256"]
        self.assertCode(record, "FACTS_UNVERIFIED")

    def test_a_fabricated_quote_is_refused(self):
        record = self.article()
        ledger = {
            "schema": "contentops.claim-ledger/v1",
            "claims": [
                {"id": "C1", "text": "Output tokens are billed per million at $2.50",
                 "artifacts": ["rate-card"],
                 "quotes": ["$2.50 per 1M output tokens"]},
                {"id": "C2", "text": "A quote nobody wrote",
                 "artifacts": ["dashboard"], "quotes": ["an invented sentence"]},
            ],
        }
        path = self.project / "facts" / "claims.json"
        path.write_text(json.dumps(ledger), encoding="utf-8")
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        record["facts"]["locked_sha256"] = sha
        self.assertCode(record, "FACTS_UNVERIFIED")


class DeliveryLifecycleTest(Base):
    def test_delivery_requires_signed_precopy_research(self):
        (self.project / "receipts" / "precopy-research.json").unlink()
        record = self.article()
        self.assertIn("RESEARCH_REQUIRED",
                      {issue.code for issue in
                       validate_delivery(record, account_dna(), self.project)})

    def test_stale_research_blocks_delivery(self):
        (self.project / "00_preresearch" / "boundary.md").write_text(
            "# Boundary\n\nChanged after sign-off.\n\nproduction_ready: false\n"
            "publish_authorized: false\n", encoding="utf-8")
        record = self.article()
        codes = {issue.code for issue in
                 validate_delivery(record, account_dna(), self.project)}
        self.assertTrue({"RESEARCH_STALE", "RESEARCH_REQUIRED"} & codes, codes)

    def test_research_for_another_topic_blocks_delivery(self):
        self.sign_research(topic="A completely different subject")
        record = self.article()
        codes = {issue.code for issue in
                 validate_delivery(record, account_dna(), self.project)}
        self.assertIn("RESEARCH_TOPIC_MISMATCH", codes)

    def test_signed_intent_cannot_be_transferred_to_another_x_account(self):
        self.sign_research(account="different-account")
        record = self.article()
        self.assertIn("RESEARCH_INTENT_UNBOUND",
                      {i.code for i in validate_delivery(record, account_dna(), self.project)})

    def test_scoped_bundle_checks_topic_evidence_and_claims(self):
        from unittest.mock import patch
        record = self.article(source_bundle_sha256="synthetic-locked-bundle")
        facts = record["facts"]
        source = {"topic_thesis": record["title"],
                  "source_refs": list(facts["artifacts"]), "claim_refs": list(facts["claims"])}
        with patch("contentops.publish.x_longform._attached_graphic_bundle",
                   return_value=({"bundle_sha256": record["source_bundle_sha256"]},
                                 {"source": source})):
            self.assertEqual(delivery_verdict(record, account_dna(), self.project), "AWAITING_MANUAL_PUBLISH")
            for key, other in (("topic_thesis", "different approved topic"),
                               ("claim_refs", ["C1"]),
                               ("source_refs", [facts["artifacts"][0]["path"]])):
                original = source[key]
                source[key] = other
                self.assertIn("GRAPHIC_BUNDLE_BLOCKED",
                              {i.code for i in validate_delivery(record, account_dna(), self.project)})
                source[key] = original

    def test_a_review_does_not_survive_a_body_edit(self):
        record = self.article()
        record["body"]["sections"][0]["paragraphs"] = [
            "Output is $2.50 per 1M tokens, plus a sentence nobody reviewed."]
        self.assertIn("REVIEW_NOT_CURRENT",
                      {issue.code for issue in
                       validate_delivery(record, account_dna(), self.project)})

    def test_a_review_without_a_digest_is_not_current(self):
        record = self.article()
        del record["review"]["copy_sha256"]
        self.assertIn("REVIEW_NOT_CURRENT",
                      {issue.code for issue in
                       validate_delivery(record, account_dna(), self.project)})

    def test_missing_artifacts_block_delivery(self):
        record = self.article()
        record["facts"]["artifacts"] = []
        self.assertIn("FACTS_ARTIFACTS_MISSING",
                      {issue.code for issue in
                       validate_delivery(record, account_dna(), self.project)})

    def test_a_current_record_is_awaiting_manual_publish(self):
        record = self.article()
        self.assertEqual(delivery_verdict(record, account_dna(), self.project),
                         "AWAITING_MANUAL_PUBLISH")

    def test_native_package_refuses_forged_graphic_handoff(self):
        record = self.article()
        (self.project / "receipts" / "bundle-handoff-graphic_text.json").write_text("{}", encoding="utf-8")
        self.assertIn("GRAPHIC_BUNDLE_BLOCKED",
                      {x.code for x in validate_delivery(record, account_dna(), self.project)})
        with self.assertRaises(LongformPackageBlocked):
            build_package(record, account_dna(), self.project)

    def test_provider_task_binding_is_refused(self):
        record = self.article()
        entry = record["media"][2]
        entry["image_task"] = {"task_id": "t", "image_id": "i"}
        self.assertIn("MEDIA_TASK_INVALID",
                      {x.code for x in validate_longform(record, account_dna(), root=self.project)})

    def test_package_is_refused_without_signed_research(self):
        (self.project / "receipts" / "precopy-research.json").unlink()
        with self.assertRaises(LongformPackageBlocked):
            build_package(self.article(), account_dna(), self.project)

    def test_a_status_url_from_another_account_is_refused(self):
        account = account_dna()
        account["publication"]["handle"] = "xsuperplay"
        record = self.article(status="published",
                              status_url="https://x.com/someoneelse/status/123")
        self.assertIn("PUBLISHED_URL_FOREIGN",
                      {issue.code for issue in
                       validate_longform(record, account, root=self.project)})


class QuantityAndDeliveryRegression(Base):
    def test_unit_currency_source_and_measurement_basis_are_bound(self):
        for key, value in (("unit", "USD per thousand input tokens"),
                           ("unit", "CNY per 1M output tokens"),
                           ("basis", "monthly subscription"), ("theoretical", True)):
            with self.subTest(key=key, value=value):
                record = self.article()
                record["numbers"][0][key] = value
                self.assertCode(record, "NUMBER_CONTEXT_UNVERIFIED")

    def test_same_number_repeated_with_wrong_semantics_is_rejected(self):
        for drift in ("Output is $2.50 per thousand tokens.",
                      "Input is $2.50 per 1M tokens.",
                      "We paid $2.50 in a real run.",
                      "Output is €2.50 per 1M tokens.",
                      "每千个输入 token 的实测成本是 2.50 元。",
                      "Output was billed at 2.50 USD per thousand tokens."):
            with self.subTest(drift=drift):
                record = self.article()
                record["body"]["sections"][0]["paragraphs"].append(drift)
                self.assertCode(record, "NUMBER_WORDING_MISMATCH")

    def test_new_natural_chinese_amount_cannot_hide_without_registered_claim(self):
        record = self.article()
        for statement in ("每千个输出 token 只要二点五美元。", "实测效率提升百分之五十。"):
            record["body"]["sections"][1]["paragraphs"] = [statement]
            self.assertTrue({"NUMBERS_UNBOUND", "NUMBER_WORDING_MISMATCH"} & self.codes(record))

    def test_natural_chinese_quantity_with_frozen_source_passes(self):
        from contentops.publish.x_longform_quantity import supports_direct, tokens
        quote = "公布费率：每百万个输出 token 二点五美元"
        fact = {"text": "二点五美元", "unit": "USD per 1M output tokens", "basis": "published list price"}
        self.assertEqual(list(tokens(quote)), [("二点五美元", "2.5")])
        self.assertTrue(supports_direct(fact, quote, ["每百万个输出 token 的公布费率为二点五美元。"]))

    def test_named_model_scope_cannot_drift_at_the_same_rate(self):
        from contentops.publish.x_longform_quantity import supports_direct
        quote = "GPT-4 published list price: $2.50 per 1M output tokens"
        fact = {"text": "$2.50", "unit": "USD per 1M output tokens", "basis": "published list price"}
        self.assertTrue(supports_direct(fact, quote, ["GPT-4 output is $2.50 per 1M tokens."]))
        self.assertFalse(supports_direct(fact, quote, ["GPT-5 output is $2.50 per 1M tokens."]))

    def test_relocked_ledger_cannot_override_the_original_currency_and_scope(self):
        path = self.project / self.ledger_rel
        record = self.longer_post()
        ledger = json.loads(path.read_text())
        q = ledger["claims"][0]["quantities"][0]
        q.update(text="二点五元", unit="CNY per 1k input tokens", basis="observed charge",
                 statements=["每千个输入 token 的实测花费是二点五元。"])
        record["numbers"] = [{k: q[k] for k in ("text", "unit", "basis", "theoretical")} | {"claim_id":"C1"}]
        record["body"]["parts"] = q["statements"]
        path.write_text(json.dumps(ledger), encoding="utf-8")
        record["facts"]["locked_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        self.assertCode(record, "NUMBER_NOT_IN_CLAIM")

    def test_derived_result_is_recomputed_and_not_an_observation(self):
        path = self.project / self.ledger_rel
        ledger = json.loads(path.read_text())
        fact = {"text": "$5.00", "unit": "USD per scenario",
                "basis": "estimated output spend", "theoretical": True,
                "statements": ["Assume 2 batches. The estimated cost is $5.00."],
                "calculation": {"op": "multiply", "operands": ["2.50", "2"],
                                "operand_sources": ["C1", "assumption:Assume 2 batches"],
                                "result": "5.00"}}
        ledger["claims"][0]["quantities"].append(fact)
        record = self.article()
        record["numbers"].append({k: fact[k] for k in ("text", "unit", "basis", "theoretical")} | {"claim_id": "C1"})
        record["body"]["sections"][0]["paragraphs"].extend(fact["statements"])
        def freeze():
            path.write_text(json.dumps(ledger), encoding="utf-8")
            record["facts"]["locked_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
            record["media"][1]["render"]["input_sha256"] = record["facts"]["locked_sha256"]
        freeze()
        self.assertFalse(self.codes(record), self.codes(record))
        fact["calculation"]["result"] = "6.00"
        freeze()
        self.assertCode(record, "CALCULATION_UNVERIFIED")

    def test_corrupt_pixel_stream_with_intact_header_tail_fails(self):
        record = self.article()
        entry = record["media"][0]
        path = self.project / entry["path"]
        data = bytearray(path.read_bytes())
        data[data.index(b"IDAT") + 4] ^= 0xff
        path.write_bytes(data)
        entry["sha256"] = hashlib.sha256(data).hexdigest()
        self.assertCode(record, "MEDIA_TRUNCATED")

    def test_refreezing_facts_or_editing_alt_requires_new_review(self):
        for target in ("facts", "alt"):
            record = self.article()
            if target == "facts":
                record["facts"]["checked_at"] = "2026-12-13"
            else:
                record["media"][0]["alt"] = "Changed caption."
            self.assertEqual(delivery_verdict(record, account_dna(), self.project), "AWAITING_REVIEW")

    def test_missing_or_changed_rights_document_blocks_delivery(self):
        record = self.article()
        path = self.project / record["media"][0]["rights"]["review_evidence"]
        path.write_text(path.read_text(encoding="utf-8") + " ", encoding="utf-8")
        self.assertIn("MEDIA_RIGHTS_UNVERIFIED", {i.code for i in validate_delivery(record, account_dna(), self.project)})
        with self.assertRaises(LongformPackageBlocked):
            build_package(record, account_dna(), self.project)

    def test_current_standalone_longform_report_retains_named_package_version(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        from x_longform import action_mark_published, record_path
        from x_post import Refusal
        from contentops.publish.x_longform_package import write_package
        account = account_dna()
        account["publication"]["handle"] = "testaccount"
        account["publication"]["handle_status"] = "CONFIRMED"
        record = self.longer_post()
        record["visual_evidence_required"] = True
        self._bind_review(record)
        path = record_path(self.project, record["content_id"])
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(record), encoding="utf-8")
        url = "https://x.com/testaccount/status/1"
        with self.assertRaises(Refusal) as caught:
            action_mark_published(self.project, account, record["content_id"], url, reviewer="Fixture Human")
        self.assertIn("CURRENT_NATIVE_MANUAL_PACKAGE_REQUIRED", caught.exception.detail)
        package = write_package(self.project, record, account)
        archive = self.project / package["portable_path"]
        raw = archive.read_bytes()
        archive.write_bytes(raw + b"fixture stale bytes")
        with self.assertRaises(Refusal) as caught:
            action_mark_published(self.project, account, record["content_id"], url, reviewer="Fixture Human")
        self.assertIn("CURRENT_NATIVE_MANUAL_ARCHIVE_STALE", caught.exception.detail)
        archive.write_bytes(raw)
        result = action_mark_published(self.project, account, record["content_id"], url, reviewer="Fixture Human")
        self.assertFalse(result["verified"])
        saved = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(saved["published_version"]["artifact_sha256"], package["portable_sha256"])
        self.assertEqual(saved["review"]["copy_sha256"], review_digest(saved))
        self.assertEqual(saved["native_publication_binding"]["platform_verification"], "HUMAN_REPORTED_ONLY")

    def test_url_is_a_report_not_platform_evidence(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        from x_longform import action_mark_published, record_path
        from contentops.publish.x_posts_table import row_for
        from contentops.publish.x_tables import PENDING_STATUS
        account = account_dna()
        account["publication"]["handle"] = "testaccount"
        record = self.article()
        path = record_path(self.project, record["content_id"])
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(record), encoding="utf-8")
        from x_post import Refusal
        account["publication"]["handle_status"] = "UNKNOWN"
        with self.assertRaises(Refusal) as caught:
            action_mark_published(self.project, account, record["content_id"],
                                  "https://x.com/testaccount/status/1")
        self.assertEqual(caught.exception.code, "HANDLE_UNCONFIRMED")
        account["publication"]["handle_status"] = "CONFIRMED"
        result = action_mark_published(self.project, account, record["content_id"],
                                       "https://x.com/testaccount/status/1")
        self.assertTrue(result["account_handle_matches"])
        self.assertFalse(result["verified"])
        self.assertEqual(result["publication_evidence"], "USER_REPORTED_UNVERIFIED")
        self.assertEqual(json.loads(path.read_text())["status"], PENDING_STATUS)
        row = row_for(self.project, record["content_id"])
        self.assertEqual(row["status"], PENDING_STATUS)
        # Repeat after an interrupted table write. No new timestamp or implicit
        # platform proof (even if a legacy record had stored "published").
        prior = json.loads(path.read_text())["publication_reported_at"]
        ledger = self.project / result["posts_table"]
        ledger.unlink()
        repeated = action_mark_published(self.project, account, record["content_id"], "https://x.com/testaccount/status/1")
        self.assertFalse(repeated["verified"])
        self.assertEqual(prior, json.loads(path.read_text())["publication_reported_at"])
        legacy = self.article(status="published", status_url="https://x.com/testaccount/status/1")
        self.assertEqual(longform_verdict(legacy, account, root=self.project), "USER_REPORTED_UNVERIFIED")
        from contentops.publish.x_tables import verify_posts_table
        self.assertFalse(verify_posts_table(self.project / result["posts_table"], [record["content_id"]]))
        for key in ("post_published_at", "impressions", "post_count", "bookmarks"):
            self.assertEqual(row[key], "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
