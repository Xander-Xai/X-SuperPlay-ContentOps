from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from contentops.x import experience  # noqa: E402
from process_utils import hidden_run, python_executable  # noqa: E402

DIMENSIONS = ("D01", "D02", "D03", "D04", "D05", "D06", "D07", "D08")
SCRIPT = str(ROOT / "scripts" / "x_experience_ledger.py")


def dimensions(*, known=("D02",), unknown=()):
    values = {}
    for name in DIMENSIONS:
        if name in known:
            values[name] = {"labels": ["contrast", "short_sentence"], "unknown": False}
        else:
            values[name] = {"labels": [], "unknown": True}
    return values


def case_payload(text="A supplied post about recovering an agent run.", **overrides):
    payload = {
        "observed_at": "2026-12-12T10:00:00+08:00",
        "channel": "search",
        "source_kind": "third_party_post",
        "language": "zh",
        "topic": "agent-tools",
        "source_text": text,
        "source_url": "https://x.com/peer/status/" + str(int(experience._sha256(text)[:12], 16)),
        "relative_performance": {"state": "unknown"},
        "dimensions": dimensions(),
        "mechanism": "Open with the failure, then the exact recovery step.",
        "transfer": "Use the same failure-first order on an own verified incident.",
        "anti_pattern": False,
        "rights_note": "public_observation",
    }
    payload.update(overrides)
    return payload


def experience_payload(case_ids, **overrides):
    payload = {
        "mechanism_key": "d02:failure-first-hook",
        "statement": "Lead with the concrete failure before the fix.",
        "applies_to": {"audience": ["developers"], "topics": ["agent-tools"],
                       "languages": ["zh", "en"], "purposes": ["reach"]},
        "transfer": "Pair it with an own incident the owner actually ran.",
        "boundary": "Fails when the failure is not the reader's problem or is unverified.",
        "evidence_stage": "external_observed",
        "case_ids": list(case_ids),
        "publications": [],
        "note": "first observation",
    }
    payload.update(overrides)
    return payload


def application_payload(experience_id, retrieval_id, **overrides):
    payload = {
        "schema": "contentops.x-experience-application/v1",
        "experience_id": experience_id,
        "retrieval_id": retrieval_id,
        "content_id": "20261212-002",
        "purpose": "reach",
        "application_location": "opening line and the first two paragraphs",
        "structure_change": "Moved the failure evidence before the fix and cut the generic preamble.",
        "applied_note": "Used the failure-first opening on the owner's own incident.",
        "fit_reason": "The owner has a concrete verified failure in the same agent-tools scope.",
        "boundary_check": "Fits because the owner has a verified failure; it would fail if the "
                          "failure were unverified or not the reader's problem.",
    }
    payload.update(overrides)
    return payload


class ExperienceLedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = Path(self.tmp.name) / "private" / "x-learning"
        self.metrics = Path(self.tmp.name) / "metrics"
        experience.init(self.data)

    # -- helpers ------------------------------------------------------------

    def add_case(self, **overrides):
        result = experience.record_case(self.data, case_payload(**overrides),
                                        reviewer="Founder", confirmed=True)
        return result["case_id"]

    def add_experience(self, case_ids, **overrides):
        return experience.record_experience(
            self.data, experience_payload(case_ids, **overrides),
            reviewer="Founder", confirmed=True)

    def retrieve(self, **query):
        query = query or {"topic": "agent-tools", "audience": "developers",
                          "language": "zh", "purpose": "reach"}
        return experience.search(self.data, **query)

    def apply(self, ident, retrieval_id, **overrides):
        return experience.record_application(
            self.data, application_payload(ident, retrieval_id, **overrides),
            reviewer="Founder", confirmed=True)

    def _ensure_index_row(self, content_id, url, **overrides):
        import csv
        self.metrics.mkdir(parents=True, exist_ok=True)
        path = self.metrics / "posts.csv"
        fields = ["content_id", "mode", "status", "x_post_url", "account_handle",
                  "post_published_at"]
        rows = []
        if path.is_file():
            with path.open(encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle)
                fields = list(reader.fieldnames or fields)
                rows = list(reader)
        row = next((item for item in rows if item.get("content_id") == content_id), None)
        if row is None:
            row = {name: "" for name in fields}
            rows.append(row)
        defaults = {"content_id": content_id, "mode": "original", "status": "published",
                    "x_post_url": url, "account_handle": "me",
                    "post_published_at": "2026-12-01T00:00:00+00:00"}
        for name, value in defaults.items():
            if not str(row.get(name) or "").strip():
                row[name] = value
        row.update(overrides)
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)

    def publish(self, ident, content_id="20261212-002", url=None, index=None, **overrides):
        url = url or {"20261212-002": "https://x.com/me/status/1111111111"}.get(
            content_id, "https://x.com/me/status/3333333333")
        self._ensure_index_row(content_id, url, **(index or {}))
        return experience.link_publication(
            self.data, ident, content_id=content_id, status_url=url,
            experiment_variable="cw:D02:contrast", reviewer="Founder", confirmed=True,
            ownership_attested=True, mechanism_applied_attested=True,
            metrics_dir=self.metrics, **overrides)

    def published_experience(self):
        """One experience, one application, one linked publication."""
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        retrieval_id = self.retrieve()["retrieval_id"]
        self.apply(ident, retrieval_id)
        self.publish(ident)
        return ident

    # -- init and private placement ---------------------------------------

    def test_init_is_idempotent_and_preserves_existing_records(self):
        path = self.data / experience.CASES_FILE
        path.write_text('{"kept": true}\n', encoding="utf-8")
        result = experience.init(self.data)
        self.assertIn(experience.CASES_FILE, result["existing_preserved"])
        self.assertEqual(path.read_text(encoding="utf-8"), '{"kept": true}\n')
        self.assertTrue(result["single_writer"])

    def test_repository_paths_outside_local_are_refused(self):
        with self.assertRaises(experience.LedgerBlocked) as raised:
            experience.init(ROOT / "projects" / "x-growth-en" / "learning")
        self.assertEqual(raised.exception.code, "PRIVATE_LOCATION_REQUIRED")
        with self.assertRaises(experience.LedgerBlocked):
            experience.search(ROOT / "docs" / "learning", topic="agent-tools")

    # -- L1 case recording -------------------------------------------------

    def test_raw_text_is_hashed_and_never_stored(self):
        case_id = self.add_case(text="Third party wording that must not survive.")
        raw = (self.data / experience.CASES_FILE).read_text(encoding="utf-8")
        self.assertNotIn("Third party wording", raw)
        case = json.loads(raw.splitlines()[0])
        self.assertEqual(case["case_id"], case_id)
        self.assertEqual(len(case["source_sha256"]), 64)
        self.assertEqual(case["source_kind"], "third_party_post")

    def test_same_post_same_day_is_a_duplicate(self):
        first = self.add_case()
        second = experience.record_case(self.data, case_payload(), reviewer="Founder",
                                        confirmed=True)
        self.assertEqual(second["status"], "DUPLICATE")
        self.assertEqual(second["case_id"], first)
        self.assertEqual(len((self.data / experience.CASES_FILE).read_text(encoding="utf-8").splitlines()), 1)

    def test_same_post_later_day_is_a_new_observation(self):
        first = self.add_case()
        later = self.add_case(observed_at="2026-12-13T10:00:00+08:00")
        self.assertEqual(first, later)
        report = experience.verify(self.data)
        self.assertEqual((report["case_count"], report["observation_count"]), (1, 2))

    def test_status_alias_and_changed_excerpt_keep_one_identity(self):
        first = self.add_case(source_url="https://x.com/peer/status/42")
        second = self.add_case(text="Other OCR", source_url="https://twitter.com/PEER/status/42?s=20",
                               observed_at="2026-12-13T10:00:00+08:00")
        self.assertEqual(first, second)
        rows = experience._read_jsonl(self.data / experience.CASES_FILE)
        self.assertTrue(rows[1]["observation_only"])
        self.assertNotIn("source_url", rows[1])

    def test_relative_baseline_requires_comparable_evidence(self):
        target = dict(status_url="https://x.com/peer/status/42",
                      published_at="2026-12-11T10:00:00+08:00",
                      observed_at="2026-12-12T10:00:00+08:00", metric="views", value=30)
        samples = [dict(target, status_url=f"https://x.com/peer/status/{i}", value=i)
                   for i in (10, 20)]
        base = dict(state="baseline_available", target=target, samples=samples,
                    selection="consecutive")
        for evidence, state in [({"state": "baseline_available"}, "exploratory"),
                                (dict(base, samples=[samples[0], samples[0]]), "exploratory"),
                                (dict(base, samples=[samples[0], dict(samples[1], metric="likes")]),
                                 "exploratory"),
                                (base, "baseline_available")]:
            result = experience._relative_performance(case_payload(
                source_url=target["status_url"], relative_performance=evidence))
            self.assertEqual(result["state"], state)
            if state == "baseline_available":
                self.assertEqual(result["ratio"], 2.0)
                self.assertNotIn("status_url", result["sample_evidence"][0])

    def test_rewrite_invalidates_retrieval_and_publication_link(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        old = self.retrieve()["retrieval_id"]
        self.apply(ident, old)
        self.add_experience([case_id], statement="A different mechanism")
        with self.assertRaisesRegex(experience.LedgerBlocked, "STALE_RETRIEVAL"):
            self.apply(ident, old, content_id="next")
        with self.assertRaisesRegex(experience.LedgerBlocked, "STALE_APPLICATION"):
            self.publish(ident)
        self.add_experience([case_id])
        with self.assertRaisesRegex(experience.LedgerBlocked, "STALE_RETRIEVAL"):
            self.apply(ident, old, content_id="next")

    def test_old_publications_and_feedback_do_not_certify_rewrite(self):
        ident, metrics = self._feedback_fixture()
        self._feedback(metrics)
        self._support(ident)
        document = experience._load_experiences(self.data)
        case_ids = document["experiences"][0]["case_ids"]
        merged = self.add_experience(case_ids, statement="A new mechanism")
        self.assertEqual(merged["evidence_stage"], "hypothesis")
        self.assertFalse(merged["stage_unchanged"])
        with self.assertRaises(experience.LedgerBlocked):
            self._support(ident)
        self.assertEqual(len(experience._load_experiences(self.data)["experiences"][0]["publications"]), 2)

    def test_case_needs_all_eight_dimensions(self):
        payload = case_payload()
        payload["dimensions"].pop("D08")
        with self.assertRaisesRegex(experience.LedgerBlocked, "exactly"):
            experience.record_case(self.data, payload, reviewer="Founder", confirmed=True)

    def test_every_dimension_unknown_is_refused(self):
        payload = case_payload(dimensions={name: {"labels": [], "unknown": True}
                                           for name in DIMENSIONS})
        with self.assertRaisesRegex(experience.LedgerBlocked, "nothing to learn"):
            experience.record_case(self.data, payload, reviewer="Founder", confirmed=True)

    def test_anti_pattern_flag_is_persisted_not_dropped(self):
        self.add_case(text="Follow-for-follow bait with a fabricated benchmark.",
                      anti_pattern=True)
        stored = json.loads((self.data / experience.CASES_FILE).read_text(
            encoding="utf-8").splitlines()[0])
        self.assertTrue(stored["anti_pattern"])

    def test_forbidden_identity_or_raw_fields_are_refused(self):
        payload = case_payload()
        payload["handle"] = "@someone"
        with self.assertRaisesRegex(experience.LedgerBlocked, "not stored"):
            experience.record_case(self.data, payload, reviewer="Founder", confirmed=True)

    def test_missing_confirmation_writes_nothing(self):
        with self.assertRaises(experience.LedgerBlocked) as raised:
            experience.record_case(self.data, case_payload(), reviewer="Founder",
                                   confirmed=False)
        self.assertEqual(raised.exception.code, "CONFIRM_REQUIRED")
        self.assertEqual((self.data / experience.CASES_FILE).read_text(encoding="utf-8"), "")

    # -- L2 experience merge and dedupe ------------------------------------

    def test_repeated_mechanism_merges_and_does_not_grow_rules(self):
        first_case = self.add_case()
        second_case = self.add_case(text="Another post, same mechanism at work.")
        created = self.add_experience([first_case])
        merged = self.add_experience([second_case], statement="Rewritten statement",
                                     applies_to={"audience": ["developers"],
                                                 "topics": ["agent-tools", "dev-tools"],
                                                 "languages": ["zh", "en"],
                                                 "purposes": ["reach"]})
        self.assertEqual(created["status"], "CREATED")
        self.assertEqual(merged["status"], "MERGED")
        document = json.loads((self.data / experience.EXPERIENCES_FILE).read_text(encoding="utf-8"))
        self.assertEqual(len(document["experiences"]), 1)
        stored = document["experiences"][0]
        self.assertEqual(stored["statement"], "Rewritten statement")
        self.assertEqual(sorted(stored["case_ids"]), sorted([first_case, second_case]))
        self.assertIn("applies_to", merged["changed"])
        self.assertEqual([item["action"] for item in stored["history"]], ["created", "merged"])

    def test_merge_never_changes_the_evidence_stage(self):
        ident = self.published_experience()
        extra_case = self.add_case(text="A later case repeating the same mechanism.")
        merged = self.add_experience([extra_case], evidence_stage="external_observed")
        self.assertEqual(merged["status"], "MERGED")
        self.assertEqual(merged["evidence_stage"], "published")
        self.assertTrue(merged["stage_unchanged"])
        self.assertIn("stage_update_refused", merged)

    def test_external_observation_requires_a_case(self):
        payload = experience_payload([], evidence_stage="external_observed")
        with self.assertRaisesRegex(experience.LedgerBlocked, "at least one observed case"):
            experience.record_experience(self.data, payload, reviewer="Founder", confirmed=True)

    def test_a_new_experience_cannot_claim_applied_or_supported(self):
        case_id = self.add_case()
        for stage in ("applied", "published", "self_supported"):
            with self.assertRaises(experience.LedgerBlocked) as raised:
                experience.record_experience(
                    self.data, experience_payload([case_id], evidence_stage=stage),
                    reviewer="Founder", confirmed=True)
            self.assertEqual(raised.exception.code, "STAGE_NOT_DERIVABLE")

    def test_unknown_case_reference_is_refused(self):
        with self.assertRaisesRegex(experience.LedgerBlocked, "unknown case IDs"):
            self.add_experience(["XC-doesnotexist"])

    def test_experience_requires_the_full_applies_to_contract(self):
        case_id = self.add_case()
        payload = experience_payload([case_id])
        payload["applies_to"].pop("languages")
        with self.assertRaisesRegex(experience.LedgerBlocked, "applies_to must contain"):
            experience.record_experience(self.data, payload, reviewer="Founder", confirmed=True)

    # -- F01 evidence-stage semantics -------------------------------------

    def test_format_only_url_cannot_unlock_self_supported(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        retrieval_id = self.retrieve()["retrieval_id"]
        self.apply(ident, retrieval_id)
        published = self.publish(ident, url="https://x.com/me/status/9999999999")
        self.assertEqual(published["status"], "LINKED")
        self.assertEqual(published["evidence_stage"], "published")
        self.assertEqual(published["url_proof"], "format_and_reviewer_attestation_only")
        with self.assertRaises(experience.LedgerBlocked) as raised:
            experience.set_stage(self.data, ident, "self_supported",
                                 note="the URL looks real", reviewer="Founder", confirmed=True)
        self.assertEqual(raised.exception.code, "EVIDENCE_INSUFFICIENT")
        self.assertIn("two own published posts", raised.exception.detail)

    def test_publication_link_requires_an_application_receipt(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        with self.assertRaises(experience.LedgerBlocked) as raised:
            self.publish(ident)
        self.assertEqual(raised.exception.code, "APPLICATION_REQUIRED")

    def test_publication_link_requires_reviewer_attestation(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        retrieval_id = self.retrieve()["retrieval_id"]
        self.apply(ident, retrieval_id)
        with self.assertRaises(experience.LedgerBlocked) as raised:
            experience.link_publication(
                self.data, ident, content_id="20261212-002",
                status_url="https://x.com/superplay/status/1234567890",
                experiment_variable="cw:D02:contrast", reviewer="Founder", confirmed=True)
        self.assertEqual(raised.exception.code, "ATTESTATION_REQUIRED")

    def test_publication_requires_a_status_url_shape(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        retrieval_id = self.retrieve()["retrieval_id"]
        self.apply(ident, retrieval_id)
        with self.assertRaises(experience.LedgerBlocked) as raised:
            self.publish(ident, url="https://x.com/superplay/status/not-digits")
        self.assertEqual(raised.exception.code, "URL_NOT_STATUS")

    def test_publication_link_requires_the_existing_publication_index(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        retrieval_id = self.retrieve()["retrieval_id"]
        self.apply(ident, retrieval_id)
        with self.assertRaises(experience.LedgerBlocked) as raised:
            experience.link_publication(
                self.data, ident, content_id="20261212-002",
                status_url="https://x.com/me/status/1111111111",
                experiment_variable="cw:D02:contrast", reviewer="Founder",
                confirmed=True, ownership_attested=True,
                mechanism_applied_attested=True)
        self.assertEqual(raised.exception.code, "PUBLICATION_INDEX_REQUIRED")

    def test_publication_link_verifies_index_originality_identity_and_url(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        retrieval_id = self.retrieve()["retrieval_id"]
        self.apply(ident, retrieval_id)
        url = "https://x.com/me/status/1111111111"
        checks = [
            ({"x_post_url": "https://x.com/me/status/9999999999"}, "URL_CONFLICT"),
            ({"mode": "reply"}, "PUBLICATION_NOT_ORIGINAL"),
            ({"status": "draft"}, "PUBLICATION_NOT_PUBLISHED"),
            ({"account_handle": "other"}, "PUBLICATION_ACCOUNT_MISMATCH"),
        ]
        for index_overrides, expected in checks:
            (self.metrics / "posts.csv").unlink(missing_ok=True)
            self._ensure_index_row("20261212-002", url, **index_overrides)
            with self.assertRaises(experience.LedgerBlocked) as raised:
                self.publish(ident)
            self.assertEqual(raised.exception.code, expected)
        # A content_id absent from the index is refused even if the URL is valid.
        self.metrics.joinpath("posts.csv").write_text(
            "content_id,mode,status,x_post_url,account_handle,post_published_at\n",
            encoding="utf-8")
        with self.assertRaises(experience.LedgerBlocked) as raised:
            experience.link_publication(
                self.data, ident, content_id="20261212-002", status_url=url,
                experiment_variable="cw:D02:contrast", reviewer="Founder",
                confirmed=True, ownership_attested=True,
                mechanism_applied_attested=True, metrics_dir=self.metrics)
        self.assertEqual(raised.exception.code, "PUBLICATION_INDEX_MISSING")

    def test_same_content_id_with_a_different_url_conflicts_and_exact_match_duplicates(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        retrieval_id = self.retrieve()["retrieval_id"]
        self.apply(ident, retrieval_id, content_id="c-one")
        first_url = "https://x.com/me/status/1111111111"
        second_url = "https://x.com/me/status/2222222222"
        self.publish(ident, content_id="c-one", url=first_url)
        self._ensure_index_row("c-one", second_url, x_post_url=second_url)
        with self.assertRaises(experience.LedgerBlocked) as raised:
            self.publish(ident, content_id="c-one", url=second_url)
        self.assertEqual(raised.exception.code, "URL_CONFLICT")
        self._ensure_index_row("c-one", first_url, x_post_url=first_url)
        duplicate = self.publish(ident, content_id="c-one", url=first_url)
        self.assertEqual(duplicate["status"], "DUPLICATE")
        document = json.loads((self.data / experience.EXPERIENCES_FILE).read_text(encoding="utf-8"))
        self.assertEqual(len(document["experiences"][0]["publications"]), 1)

    def test_same_status_url_with_a_different_content_id_conflicts(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        retrieval_id = self.retrieve()["retrieval_id"]
        self.apply(ident, retrieval_id, content_id="c-one")
        self.apply(ident, retrieval_id, content_id="c-two")
        url = "https://x.com/me/status/1111111111"
        self.publish(ident, content_id="c-one", url=url)
        self._ensure_index_row("c-two", url)
        # The publication index itself refuses one status URL under two IDs.
        with self.assertRaises(experience.LedgerBlocked) as raised:
            self.publish(ident, content_id="c-two", url=url)
        self.assertEqual(raised.exception.code, "PUBLICATION_INDEX_AMBIGUOUS")

    def test_applied_stage_needs_an_application_receipt(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        with self.assertRaises(experience.LedgerBlocked) as raised:
            experience.set_stage(self.data, ident, "applied", note="used it",
                                 reviewer="Founder", confirmed=True)
        self.assertEqual(raised.exception.code, "EVIDENCE_INSUFFICIENT")

    def test_applied_then_published_keeps_history(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        retrieval_id = self.retrieve()["retrieval_id"]
        self.apply(ident, retrieval_id)
        applied = experience.set_stage(self.data, ident, "applied",
                                       note="used in the owner draft", reviewer="Founder",
                                       confirmed=True)
        self.assertEqual(applied["to"], "applied")
        linked = self.publish(ident)
        self.assertEqual(linked["evidence_stage"], "published")
        document = json.loads((self.data / experience.EXPERIENCES_FILE).read_text(encoding="utf-8"))
        actions = [item["action"] for item in document["experiences"][0]["history"]]
        self.assertEqual(actions, ["created", "stage", "publication", "stage"])

    def test_single_high_exposure_cannot_support_the_mechanism(self):
        """A lone 100k-impression post is not a comparable series."""
        ident = self.published_experience()
        metrics = Path(self.tmp.name) / "metrics"
        self._write_metrics(metrics, targets=[("20261212-002", 100_000)])
        result = experience.feedback(self.data, data_dir=metrics, window="T+24H")
        receipt = result["receipts"][0]
        self.assertEqual(receipt["comparable_series"], 1)
        self.assertEqual(receipt["verdict"], "INSUFFICIENT_DATA")
        with self.assertRaises(experience.LedgerBlocked):
            experience.set_stage(self.data, ident, "self_supported",
                                 note="it went viral", reviewer="Founder", confirmed=True)

    def test_published_with_missing_data_cannot_be_self_supported(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        retrieval_id = self.retrieve()["retrieval_id"]
        self.apply(ident, retrieval_id, content_id="c-one")
        self.publish(ident, content_id="c-one", url="https://x.com/me/status/1111111111")
        self.apply(ident, retrieval_id, content_id="c-two")
        self.publish(ident, content_id="c-two", url="https://x.com/me/status/2222222222")
        metrics = Path(self.tmp.name) / "metrics"
        self._write_metrics(metrics, targets=[("c-one", 1000), ("c-two", 1200)],
                            include_snapshots=False)
        feedback = experience.feedback(self.data, data_dir=metrics, window="T+24H")
        self.assertEqual(feedback["receipts"][0]["data_state"], "DATA_MISSING")
        with self.assertRaises(experience.LedgerBlocked) as raised:
            experience.set_stage(self.data, ident, "self_supported",
                                 note="two posts exist", reviewer="Founder", confirmed=True)
        self.assertIn("comparable own posts", raised.exception.detail)

    def test_self_supported_is_earned_by_two_comparable_posts(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        retrieval_id = self.retrieve()["retrieval_id"]
        self.apply(ident, retrieval_id, content_id="c-one")
        self.publish(ident, content_id="c-one", url="https://x.com/me/status/1111111111")
        self.apply(ident, retrieval_id, content_id="c-two")
        self.publish(ident, content_id="c-two", url="https://x.com/me/status/2222222222")
        metrics = Path(self.tmp.name) / "metrics"
        self._write_metrics(metrics, targets=[("c-one", 1200), ("c-two", 1500)],
                            baseline=[500, 600, 700])
        feedback = experience.feedback(self.data, data_dir=metrics, window="T+24H")
        self.assertEqual(feedback["receipts"][0]["data_state"], "COMPARABLE")
        self.assertEqual(feedback["receipts"][0]["verdict"], "CONTINUE_OBSERVE")
        self.assertTrue(feedback["owner_confirmation_required"])
        staged = experience.set_stage(self.data, ident, "self_supported",
                                      note="two comparable posts observed at T+24H",
                                      reviewer="Founder", confirmed=True)
        self.assertEqual(staged["to"], "self_supported")

    # -- L4 pause and merge safety -----------------------------------------

    def test_pausing_and_insufficient_are_recorded_not_deleted(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        paused = experience.set_stage(self.data, ident, "paused",
                                      note="contradicted by a later case", reviewer="Founder",
                                      confirmed=True)
        self.assertEqual(paused["status"], "STAGE_UPDATED")
        result = experience.search(self.data, topic="agent-tools")
        self.assertEqual(result["status"], "NO_MATCH")
        included = experience.search(self.data, topic="agent-tools", include_paused=True)
        self.assertEqual(included["status"], "MATCH")

    def test_merge_does_not_revive_a_paused_experience(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        experience.set_stage(self.data, ident, "paused", note="bad boundary",
                             reviewer="Founder", confirmed=True)
        later = self.add_case(text="A new case for the paused mechanism.")
        merged = self.add_experience([later], evidence_stage="external_observed")
        self.assertEqual(merged["status"], "MERGED")
        self.assertEqual(merged["evidence_stage"], "paused")
        self.assertIn("stage_update_refused", merged)
        self.assertEqual(experience.search(self.data, topic="agent-tools")["status"],
                         "NO_MATCH")

    # -- F02 retrieval-bound application receipts ---------------------------

    def test_application_requires_a_real_retrieval(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        with self.assertRaises(experience.LedgerBlocked) as raised:
            self.apply(ident, "XR-doesnotexist")
        self.assertEqual(raised.exception.code, "RETRIEVAL_NOT_FOUND")

    def test_application_must_use_an_experience_the_search_returned(self):
        first = self.add_case()
        second = self.add_case(text="A different case with a different mechanism.",
                               topic="cooking")
        wanted = self.add_experience([first])["experience_id"]
        other = self.add_experience([second], mechanism_key="d04:cooking-order",
                                    applies_to={"audience": ["designers"],
                                                "topics": ["cooking"],
                                                "languages": ["zh"],
                                                "purposes": ["reach"]})["experience_id"]
        retrieval_id = self.retrieve()["retrieval_id"]
        self.assertEqual(self.retrieve()["experiences"][0]["experience_id"], wanted)
        with self.assertRaises(experience.LedgerBlocked) as raised:
            self.apply(other, retrieval_id)
        self.assertEqual(raised.exception.code, "EXPERIENCE_NOT_RETRIEVED")

    def test_application_needs_a_draft_location_and_fit_reason(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        retrieval_id = self.retrieve()["retrieval_id"]
        with self.assertRaises(experience.LedgerBlocked) as raised:
            self.apply(ident, retrieval_id, content_id="", draft_id="")
        self.assertEqual(raised.exception.code, "DRAFT_REQUIRED")
        with self.assertRaisesRegex(experience.LedgerBlocked, "application_location"):
            self.apply(ident, retrieval_id, application_location="")
        with self.assertRaisesRegex(experience.LedgerBlocked, "fit_reason"):
            self.apply(ident, retrieval_id, fit_reason="")
        with self.assertRaisesRegex(experience.LedgerBlocked, "applied_note"):
            self.apply(ident, retrieval_id, applied_note="")

    def test_application_query_must_match_the_retrieval(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        retrieval_id = self.retrieve()["retrieval_id"]
        with self.assertRaises(experience.LedgerBlocked) as raised:
            self.apply(ident, retrieval_id, query={"topic": "cooking"})
        self.assertEqual(raised.exception.code, "QUERY_MISMATCH")

    def test_application_binds_the_experience_version(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        retrieval_id = self.retrieve()["retrieval_id"]
        applied = self.apply(ident, retrieval_id)
        stored = json.loads((self.data / experience.APPLICATIONS_FILE).read_text(
            encoding="utf-8").splitlines()[0])
        document = json.loads((self.data / experience.EXPERIENCES_FILE).read_text(encoding="utf-8"))
        self.assertEqual(stored["experience_sha256"],
                         experience._experience_digest(document["experiences"][0]))
        self.assertEqual(stored["application_id"], applied["application_id"])
        self.assertEqual(stored["receipt_kind"], "PROGRAM_RECORD")
        self.assertEqual(stored["semantic_acceptance"], "NOT_RUN")
        self.assertEqual(applied["semantic_acceptance"], "NOT_RUN")

    def test_application_rejects_a_paused_experience(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        retrieval_id = self.retrieve()["retrieval_id"]
        experience.set_stage(self.data, ident, "paused", note="boundary failed",
                             reviewer="Founder", confirmed=True)
        with self.assertRaises(experience.LedgerBlocked) as raised:
            self.apply(ident, retrieval_id)
        self.assertEqual(raised.exception.code, "EXPERIENCE_PAUSED")

    def test_application_rejects_an_insufficient_experience(self):
        """Insufficient evidence is not a validated mechanism to apply."""
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        retrieval_id = self.retrieve()["retrieval_id"]
        experience.set_stage(self.data, ident, "insufficient",
                             note="one weak observation is not enough", reviewer="Founder",
                             confirmed=True)
        with self.assertRaises(experience.LedgerBlocked) as raised:
            self.apply(ident, retrieval_id)
        self.assertEqual(raised.exception.code, "EVIDENCE_INSUFFICIENT")
        self.assertEqual(experience.search(self.data, topic="agent-tools")["status"],
                         "NO_MATCH")

    def test_insufficient_cannot_jump_to_applied(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id], evidence_stage="insufficient")["experience_id"]
        with self.assertRaises(experience.LedgerBlocked) as raised:
            experience.set_stage(self.data, ident, "applied", note="trying it anyway",
                                 reviewer="Founder", confirmed=True)
        self.assertEqual(raised.exception.code, "EVIDENCE_INSUFFICIENT")

    def test_same_content_and_experience_is_a_duplicate_application(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        retrieval_id = self.retrieve()["retrieval_id"]
        first = self.apply(ident, retrieval_id)
        second = self.apply(ident, retrieval_id)
        self.assertEqual(first["status"], "APPLIED")
        self.assertEqual(second["status"], "DUPLICATE")

    def test_application_records_and_counts_in_verify(self):
        ident = self.published_experience()
        result = experience.verify(self.data)
        self.assertEqual(result["status"], "VERIFIED")
        self.assertEqual(result["application_count"], 1)
        receipts = (self.data / experience.APPLICATIONS_FILE).read_text(
            encoding="utf-8").splitlines()
        stored = json.loads(receipts[0])
        self.assertEqual(stored["experience_id"], ident)
        self.assertIn("failure-first", stored["applied_note"].lower())

    # -- F03 anti-pattern isolation ----------------------------------------

    def test_all_anti_pattern_cases_cannot_become_a_positive_mechanism(self):
        case_id = self.add_case(text="Engagement bait with a fabricated number.",
                                anti_pattern=True)
        with self.assertRaises(experience.LedgerBlocked) as raised:
            self.add_experience([case_id])
        self.assertEqual(raised.exception.code, "CASE_KIND_CONFLICT")

    def test_anti_pattern_needs_a_risk_note_and_a_research_stage(self):
        case_id = self.add_case(text="Bait with a fabricated benchmark.", anti_pattern=True)
        with self.assertRaisesRegex(experience.LedgerBlocked, "risk_note"):
            self.add_experience([case_id], anti_pattern=True,
                                mechanism_key="d02:fabricated-benchmark")
        with self.assertRaises(experience.LedgerBlocked):
            self.add_experience([case_id], anti_pattern=True, risk_note="Do not fabricate data.",
                                mechanism_key="d02:fabricated-benchmark",
                                evidence_stage="self_supported")

    def test_anti_pattern_never_enters_normal_recommendations(self):
        case_id = self.add_case(text="Bait with a fabricated benchmark.", anti_pattern=True)
        ident = self.add_experience(
            [case_id], anti_pattern=True, risk_note="Never fabricate a benchmark.",
            mechanism_key="d02:fabricated-benchmark")["experience_id"]
        normal = experience.search(self.data, topic="agent-tools", audience="developers",
                                   language="zh", purpose="reach")
        self.assertEqual(normal["status"], "NO_MATCH")
        self.assertEqual(normal["withheld"]["anti_pattern"], 1)
        risk = experience.search(self.data, topic="agent-tools", audience="developers",
                                 language="zh", purpose="reach", include_anti_pattern=True)
        self.assertEqual(risk["status"], "MATCH")
        self.assertEqual(risk["experiences"][0]["experience_id"], ident)
        self.assertEqual(risk["experiences"][0]["use"], "RISK_IDENTIFICATION_ONLY")
        self.assertTrue(risk["experiences"][0]["anti_pattern"])
        self.assertIn("Never fabricate", risk["experiences"][0]["risk_note"])
        digest = (self.data / experience.DIGEST_FILE).read_text(encoding="utf-8")
        self.assertIn("risk identification only", digest.lower())

    def test_anti_pattern_cannot_be_applied_or_published(self):
        case_id = self.add_case(text="Bait with a fabricated benchmark.", anti_pattern=True)
        ident = self.add_experience(
            [case_id], anti_pattern=True, risk_note="Never fabricate a benchmark.",
            mechanism_key="d02:fabricated-benchmark")["experience_id"]
        risk = experience.search(self.data, topic="agent-tools", audience="developers",
                                 language="zh", purpose="reach", include_anti_pattern=True)
        with self.assertRaises(experience.LedgerBlocked) as raised:
            self.apply(ident, risk["retrieval_id"])
        self.assertEqual(raised.exception.code, "ANTI_PATTERN_NOT_APPLICABLE")

    # -- F04 retrieval applicability ---------------------------------------

    def test_language_only_match_is_not_applicability(self):
        case_id = self.add_case()
        self.add_experience([case_id])
        result = experience.search(self.data, language="zh")
        self.assertEqual(result["status"], "NO_MATCH")

    def test_purpose_only_match_is_not_applicability(self):
        case_id = self.add_case()
        self.add_experience([case_id])
        result = experience.search(self.data, purpose="reach")
        self.assertEqual(result["status"], "NO_MATCH")

    def test_explicit_language_conflict_is_excluded(self):
        case_id = self.add_case()
        self.add_experience([case_id], applies_to={"audience": ["developers"],
                                                   "topics": ["agent-tools"],
                                                   "languages": ["zh"], "purposes": ["reach"]})
        result = experience.search(self.data, topic="agent-tools", language="en")
        self.assertEqual(result["status"], "NO_MATCH")

    def test_cross_topic_transfer_is_allowed_but_flagged(self):
        case_id = self.add_case()
        self.add_experience([case_id])
        result = experience.search(self.data, topic="hiring", audience="developers",
                                   language="zh", purpose="reach")
        self.assertEqual(result["status"], "MATCH")
        entry = result["experiences"][0]
        self.assertTrue(entry["transfer_required"])
        self.assertIn("cross-topic", entry["fit_reason"])

    def test_audience_conflict_downgrades_without_hiding_a_topic_match(self):
        case_id = self.add_case()
        self.add_experience([case_id])
        result = experience.search(self.data, topic="agent-tools", audience="designers",
                                   language="zh", purpose="reach")
        self.assertEqual(result["status"], "MATCH")
        self.assertIn("audience differs", result["experiences"][0]["fit_reason"])

    def test_scope_revision_is_kept_in_history(self):
        case_id = self.add_case()
        self.add_experience([case_id])
        merged = self.add_experience([case_id], applies_to={
            "audience": ["developers", "technical-founders"], "topics": ["agent-tools"],
            "languages": ["zh", "en"], "purposes": ["reach", "trust"]},
            boundary="Fails when the failure has no verified owner incident.")
        self.assertIn("applies_to", merged["changed"])
        document = json.loads((self.data / experience.EXPERIENCES_FILE).read_text(encoding="utf-8"))
        history = document["experiences"][0]["history"][-1]
        self.assertIn("applies_to", history["changed"])
        result = experience.search(self.data, topic="agent-tools", audience="technical-founders",
                                   language="zh", purpose="trust")
        self.assertEqual(result["status"], "MATCH")

    # -- retrieval ----------------------------------------------------------

    def test_search_matches_and_writes_a_retrieval_receipt(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        result = self.retrieve()
        self.assertEqual(result["status"], "MATCH")
        self.assertEqual(result["experiences"][0]["experience_id"], ident)
        self.assertEqual(set(result["experiences"][0]["matched_on"]),
                         {"topic", "audience", "language", "purpose"})
        receipts = (self.data / experience.RETRIEVALS_FILE).read_text(encoding="utf-8").splitlines()
        stored = json.loads(receipts[0])
        self.assertEqual(stored["returned"], [ident])
        self.assertEqual(stored["retrieval_id"], result["retrieval_id"])

    def test_no_match_is_honest_and_still_receipted(self):
        case_id = self.add_case()
        self.add_experience([case_id])
        result = experience.search(self.data, topic="cooking", purpose="trust")
        self.assertEqual(result["status"], "NO_MATCH")
        self.assertEqual(result["experiences"], [])
        receipts = (self.data / experience.RETRIEVALS_FILE).read_text(encoding="utf-8").splitlines()
        self.assertEqual(json.loads(receipts[0])["status"], "NO_MATCH")

    def test_search_requires_a_query(self):
        with self.assertRaises(experience.LedgerBlocked) as raised:
            experience.search(self.data)
        self.assertEqual(raised.exception.code, "QUERY_REQUIRED")

    # -- digest and read-back ----------------------------------------------

    def test_digest_is_regenerated_and_contains_no_raw_text(self):
        case_id = self.add_case(text="Unstored original wording.")
        ident = self.add_experience([case_id])["experience_id"]
        experience.digest(self.data)
        text = (self.data / experience.DIGEST_FILE).read_text(encoding="utf-8")
        self.assertIn(ident, text)
        self.assertIn("Lead with the concrete failure", text)
        self.assertNotIn("Unstored original wording", text)

    def test_verify_reports_clean_ledger_and_redacted_storage(self):
        case_id = self.add_case()
        self.add_experience([case_id])
        result = experience.verify(self.data)
        self.assertEqual(result["status"], "VERIFIED")
        self.assertEqual(result["case_count"], 1)
        self.assertEqual(result["experience_count"], 1)
        self.assertFalse(result["raw_text_stored"])
        self.assertTrue(result["single_writer"])

    def test_verify_flags_a_dangling_case_reference(self):
        case_id = self.add_case()
        self.add_experience([case_id])
        document = json.loads((self.data / experience.EXPERIENCES_FILE).read_text(encoding="utf-8"))
        document["experiences"][0]["case_ids"].append("XC-missing")
        (self.data / experience.EXPERIENCES_FILE).write_text(
            json.dumps(document, ensure_ascii=False), encoding="utf-8")
        result = experience.verify(self.data)
        self.assertEqual(result["status"], "PROBLEMS")
        self.assertTrue(any("missing cases" in item for item in result["problems"]))

    def test_verify_flags_an_orphan_publication(self):
        ident = self.published_experience()
        document = json.loads((self.data / experience.EXPERIENCES_FILE).read_text(encoding="utf-8"))
        document["experiences"][0]["publications"][0]["application_id"] = "XA-ghost"
        (self.data / experience.EXPERIENCES_FILE).write_text(
            json.dumps(document, ensure_ascii=False), encoding="utf-8")
        experience.digest(self.data)
        result = experience.verify(self.data)
        self.assertEqual(result["status"], "PROBLEMS")
        self.assertTrue(any("no application receipt" in item for item in result["problems"]),
                        result["problems"])

    def test_verify_flags_a_stale_digest_and_an_interrupted_write(self):
        case_id = self.add_case()
        self.add_experience([case_id])
        (self.data / experience.DIGEST_FILE).write_text("stale\n", encoding="utf-8")
        (self.data / "writing-experiences.json.tmp").write_text("partial", encoding="utf-8")
        result = experience.verify(self.data)
        self.assertEqual(result["status"], "PROBLEMS")
        self.assertTrue(any("stale" in item for item in result["problems"]))
        self.assertTrue(any("interrupted write" in item for item in result["problems"]))

    def test_fresh_process_reads_back_the_persisted_ledger(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        run = hidden_run([python_executable(), SCRIPT, "verify", "--data-dir", str(self.data)])
        self.assertEqual(run.returncode, 0, run.stderr)
        payload = json.loads(run.stdout)
        self.assertEqual(payload["status"], "VERIFIED")
        self.assertEqual(payload["experience_count"], 1)
        search = hidden_run([python_executable(), SCRIPT, "search", "--data-dir",
                             str(self.data), "--topic", "agent-tools"])
        self.assertEqual(search.returncode, 0, search.stderr)
        self.assertEqual(json.loads(search.stdout)["experiences"][0]["experience_id"], ident)

    def test_cli_blocks_an_in_repository_directory(self):
        run = hidden_run([python_executable(), SCRIPT, "init", "--data-dir",
                          str(ROOT / "projects" / "x-growth-en" / "l")])
        self.assertEqual(run.returncode, 4)
        self.assertIn("PRIVATE_LOCATION_REQUIRED", run.stderr)

    # -- F07 same-age feedback ---------------------------------------------

    def test_feedback_reports_missing_data_without_inventing_values(self):
        ident = self.published_experience()
        metrics = Path(self.tmp.name) / "metrics"
        self._write_metrics(metrics, targets=[("20261212-002", 1000)],
                            baseline=[500, 600, 700], include_snapshots=False)
        result = experience.feedback(self.data, data_dir=metrics, window="T+24H")
        receipt = result["receipts"][0]
        self.assertEqual(receipt["data_state"], "DATA_MISSING")
        self.assertEqual(receipt["verdict"], "INSUFFICIENT_DATA")
        self.assertEqual(receipt["baseline_samples"], 0)
        self.assertFalse(result["metrics_copied"])
        document = json.loads((self.data / experience.EXPERIENCES_FILE).read_text(encoding="utf-8"))
        self.assertEqual(document["experiences"][0]["evidence_stage"], "published")

    def test_feedback_flags_a_content_id_or_url_mismatch(self):
        ident = self.published_experience()
        metrics = Path(self.tmp.name) / "metrics"
        self._write_metrics(metrics, targets=[("20261212-002", 1000)],
                            baseline=[500, 600, 700], override_url="https://x.com/me/status/7777777777")
        result = experience.feedback(self.data, data_dir=metrics, window="T+24H")
        self.assertEqual(result["receipts"][0]["data_state"], "LINK_MISMATCH")
        self.assertEqual(result["receipts"][0]["entries"][0]["state"], "URL_MISMATCH")

    def test_feedback_flags_an_incomparable_age_window(self):
        ident = self.published_experience()
        metrics = Path(self.tmp.name) / "metrics"
        self._write_metrics(metrics, targets=[("20261212-002", 1000)],
                            baseline=[500, 600, 700], observed_hours=48)
        result = experience.feedback(self.data, data_dir=metrics, window="T+24H")
        self.assertEqual(result["receipts"][0]["data_state"], "DATA_MISSING")
        self.assertEqual(result["receipts"][0]["entries"][0]["state"], "AGE_INCOMPARABLE")

    def test_feedback_flags_mixed_metric_definitions(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        retrieval_id = self.retrieve()["retrieval_id"]
        self.apply(ident, retrieval_id, content_id="c-one")
        self.publish(ident, content_id="c-one", url="https://x.com/me/status/1111111111")
        self.apply(ident, retrieval_id, content_id="c-two")
        self.publish(ident, content_id="c-two", url="https://x.com/me/status/2222222222")
        metrics = Path(self.tmp.name) / "metrics"
        self._write_metrics(metrics, targets=[("c-one", 1000), ("c-two", 1200)],
                            baseline=[500, 600, 700], definitions=("native_v1", "native_v2"))
        result = experience.feedback(self.data, data_dir=metrics, window="T+24H")
        self.assertEqual(result["receipts"][0]["data_state"], "DEFINITION_INCOMPARABLE")

    def test_feedback_suggests_adjustment_when_data_does_not_support(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        retrieval_id = self.retrieve()["retrieval_id"]
        self.apply(ident, retrieval_id, content_id="c-one")
        self.publish(ident, content_id="c-one", url="https://x.com/me/status/1111111111")
        self.apply(ident, retrieval_id, content_id="c-two")
        self.publish(ident, content_id="c-two", url="https://x.com/me/status/2222222222")
        metrics = Path(self.tmp.name) / "metrics"
        self._write_metrics(metrics, targets=[("c-one", 100), ("c-two", 120)],
                            baseline=[1000, 1200, 1500])
        result = experience.feedback(self.data, data_dir=metrics, window="T+24H")
        receipt = result["receipts"][0]
        self.assertEqual(receipt["verdict"], "ADJUST_OR_PAUSE_SUGGESTED")
        self.assertIn("Review the boundary", receipt["proposed_action"])
        self.assertTrue(result["owner_confirmation_required"])
        document = json.loads((self.data / experience.EXPERIENCES_FILE).read_text(encoding="utf-8"))
        self.assertEqual(document["experiences"][0]["evidence_stage"], "published")

    def _feedback_fixture(self, targets=(1200, 1500), baseline=(500, 600)):
        ident = self.add_experience([self.add_case()])["experience_id"]
        retrieval_id = self.retrieve()["retrieval_id"]
        for content_id, digits in (("c-one", "1111111111"), ("c-two", "2222222222")):
            self.apply(ident, retrieval_id, content_id=content_id)
            self.publish(ident, content_id=content_id, url=f"https://x.com/me/status/{digits}")
        metrics = Path(self.tmp.name) / "metrics"
        self._write_metrics(metrics, targets=list(zip(("c-one", "c-two"), targets)), baseline=baseline)
        return ident, metrics

    def _edit_csv_row(self, path, content_id, **updates):
        import csv
        with path.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            fields = list(reader.fieldnames or ())
            rows = list(reader)
        row, = (item for item in rows if item["content_id"] == content_id)
        row.update(updates)
        self.assertTrue(set(updates).issubset(fields))
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)

    def _feedback(self, metrics):
        return experience.feedback(self.data, data_dir=metrics, window="T+24H")["receipts"][0]

    def _support(self, ident):
        return experience.set_stage(self.data, ident, "self_supported",
                                    note="Owner reviewed the TEST_ONLY observations.",
                                    reviewer="Founder", confirmed=True)

    def test_negative_feedback_does_not_earn_own_data_support(self):
        ident, metrics = self._feedback_fixture(targets=(100, 120), baseline=(1000, 1200))
        self.assertEqual(self._feedback(metrics)["verdict"], "ADJUST_OR_PAUSE_SUGGESTED")
        with self.assertRaises(experience.LedgerBlocked) as raised:
            self._support(ident)
        self.assertEqual(raised.exception.code, "EVIDENCE_INSUFFICIENT")

    def test_same_age_without_a_baseline_cannot_earn_support(self):
        ident, metrics = self._feedback_fixture(baseline=())
        self.assertEqual(self._feedback(metrics)["verdict"], "INSUFFICIENT_BASELINE")
        with self.assertRaises(experience.LedgerBlocked):
            self._support(ident)

    def test_feedback_excludes_other_account_and_unmatched_metric_definitions(self):
        ident, metrics = self._feedback_fixture(baseline=(500, 600, 700))
        foreign = "https://x.com/other/status/9000000000"
        self._edit_csv_row(metrics / "posts.csv", "base-0", x_post_url=foreign,
                           account_handle="other")
        self._edit_csv_row(metrics / "x-metric-snapshots.csv", "base-0", x_post_url=foreign)
        self._edit_csv_row(metrics / "x-metric-snapshots.csv", "base-1",
                           metric_definition_version="native_v2")
        receipt = self._feedback(metrics)
        self.assertEqual(receipt["baseline_samples"], 1)
        self.assertEqual(receipt["verdict"], "INSUFFICIENT_BASELINE")
        with self.assertRaises(experience.LedgerBlocked):
            self._support(ident)

    def test_feedback_rejects_mismatched_snapshot_url_and_paid_observation(self):
        ident, metrics = self._feedback_fixture()
        snapshots = metrics / "x-metric-snapshots.csv"
        self._edit_csv_row(snapshots, "c-one", x_post_url="https://x.com/me/status/6500000000")
        self._edit_csv_row(snapshots, "c-two", organic_paid="paid")
        receipt = self._feedback(metrics)
        self.assertEqual(receipt["comparable_series"], 0)
        self.assertEqual(receipt["verdict"], "INSUFFICIENT_DATA")
        with self.assertRaises(experience.LedgerBlocked):
            self._support(ident)

    def test_feedback_uses_the_named_window_and_accepted_age(self):
        _, metrics = self._feedback_fixture()
        snapshots = metrics / "x-metric-snapshots.csv"
        self._edit_csv_row(snapshots, "c-one", observed_at="2026-12-01T20:00:00+00:00")
        self._edit_csv_row(snapshots, "c-two", age_window="T+72H")
        receipt = self._feedback(metrics)
        self.assertEqual(receipt["comparable_series"], 1)
        self.assertEqual(receipt["entries"][0]["age_hours"], 20.0)

    def test_later_comparable_counterevidence_blocks_default_use_without_erasing_history(self):
        ident, metrics = self._feedback_fixture()
        self._feedback(metrics)
        self._support(ident)
        prior = self.retrieve()
        snapshots = metrics / "x-metric-snapshots.csv"
        self._edit_csv_row(snapshots, "c-one", impressions="100")
        self._edit_csv_row(snapshots, "c-two", impressions="120")
        self.assertEqual(self._feedback(metrics)["verdict"], "ADJUST_OR_PAUSE_SUGGESTED")
        self.assertEqual(self.retrieve()["status"], "NO_MATCH")
        with self.assertRaises(experience.LedgerBlocked):
            self.apply(ident, prior["retrieval_id"], content_id="another-draft")
        document = json.loads((self.data / experience.EXPERIENCES_FILE).read_text(encoding="utf-8"))
        self.assertEqual(document["experiences"][0]["evidence_stage"], "self_supported")
        self.assertEqual(experience.verify(self.data)["status"], "PROBLEMS")

    def test_missing_followup_does_not_clear_matched_negative_feedback(self):
        ident, metrics = self._feedback_fixture(targets=(100, 120), baseline=(1000, 1200))
        self.assertEqual(self._feedback(metrics)["verdict"], "ADJUST_OR_PAUSE_SUGGESTED")
        for content_id in ("c-one", "c-two"):
            self._edit_csv_row(metrics / "x-metric-snapshots.csv", content_id, impressions="")
        self.assertEqual(self._feedback(metrics)["verdict"], "INSUFFICIENT_DATA")
        self.assertEqual(self.retrieve()["status"], "NO_MATCH")
        # Named human review can choose to try a new hypothesis, never restore an
        # old verified claim based on a missing snapshot.
        experience.set_stage(self.data, ident, "hypothesis", note="New evidence needed",
                             reviewer="Founder", confirmed=True)
        self.assertEqual(self.retrieve()["experiences"][0]["use"], "EXPLORATORY_MECHANISM")

    def test_verify_cli_has_a_nonzero_exit_for_invalid_supported_stage(self):
        ident, metrics = self._feedback_fixture()
        self._feedback(metrics)
        self._support(ident)
        self._edit_csv_row(metrics / "x-metric-snapshots.csv", "c-one", impressions="")
        self._feedback(metrics)
        run = hidden_run([python_executable(), SCRIPT, "verify", "--data-dir", str(self.data)])
        self.assertEqual(run.returncode, 1)
        self.assertEqual(json.loads(run.stdout)["status"], "PROBLEMS")

    def test_format_specific_experience_does_not_enter_a_different_format(self):
        case_id = self.add_case()
        payload = experience_payload([case_id])
        payload["applies_to"]["formats"] = ["thread"]
        ident = experience.record_experience(self.data, payload, reviewer="Founder",
                                             confirmed=True)["experience_id"]
        self.assertEqual(self.retrieve(topic="agent-tools", post_format="text")["status"], "NO_MATCH")
        self.assertEqual(self.retrieve(topic="agent-tools", post_format="thread")
                         ["experiences"][0]["experience_id"], ident)
        self.assertEqual(self.retrieve(topic="agent-tools")["status"], "NO_MATCH")

    def test_feedback_leaves_missing_or_different_context_out_of_the_baseline(self):
        ident, metrics = self._feedback_fixture(baseline=(550, 650, 750))
        context = metrics / "x-experiment-context.csv"
        self._edit_csv_row(context, "base-0", post_format="image")
        self._edit_csv_row(context, "base-1", language="en")
        receipt = self._feedback(metrics)
        self.assertEqual(receipt["comparable_series"], 2)
        self.assertEqual(receipt["baseline_samples"], 1)
        with self.assertRaises(experience.LedgerBlocked):
            self._support(ident)
        self._edit_csv_row(context, "c-two", post_format="")
        receipt = self._feedback(metrics)
        self.assertEqual(receipt["data_state"], "COHORT_UNVERIFIED_OR_MISMATCHED")
        self.assertEqual(receipt["comparable_series"], 0)

    def test_feedback_rejects_a_public_metrics_directory(self):
        with self.assertRaises(experience.LedgerBlocked) as raised:
            experience.feedback(self.data, data_dir=ROOT / "projects" / "x-growth-en")
        self.assertEqual(raised.exception.code, "PRIVATE_LOCATION_REQUIRED")

    # -- F08 concurrent writers --------------------------------------------

    def test_two_processes_recording_different_experiences_do_not_lose_writes(self):
        case_id = self.add_case()
        worker = Path(self.tmp.name) / "worker-distinct.py"
        worker.write_text(
            "import sys\n"
            "from pathlib import Path\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "from contentops.x import experience\n"
            "data, case_id, label = Path(sys.argv[4]), sys.argv[2], sys.argv[3]\n"
            "base = dict(statement='s', transfer='t', boundary='b',\n"
            "    applies_to={'audience': ['developers'], 'topics': ['agent-tools'],\n"
            "                'languages': ['zh'], 'purposes': ['reach']},\n"
            "    evidence_stage='hypothesis', case_ids=[case_id], note='n')\n"
            "for i in range(5):\n"
            "    payload = dict(base)\n"
            "    payload['mechanism_key'] = 'd0%d:key-%s' % (i, label)\n"
            "    print(experience.record_experience(data, payload,\n"
            "          reviewer='Founder', confirmed=True)['status'])\n",
            encoding="utf-8")
        runs = [hidden_run([python_executable(), str(worker), str(ROOT / "src"), case_id,
                            label, str(self.data)]) for label in ("a", "b")]
        for run in runs:
            self.assertEqual(run.returncode, 0, run.stderr)
        document = json.loads((self.data / experience.EXPERIENCES_FILE).read_text(encoding="utf-8"))
        self.assertEqual(len(document["experiences"]), 10)
        self.assertEqual(experience.verify(self.data)["status"], "VERIFIED")

    def test_two_processes_merging_one_experience_keep_every_case(self):
        cases = [self.add_case(text=f"Case number {index} about the same mechanism.")
                 for index in range(10)]
        first = self.add_experience([cases[0]])["experience_id"]
        worker = Path(self.tmp.name) / "worker-merge.py"
        worker.write_text(
            "import sys\n"
            "from pathlib import Path\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "from contentops.x import experience\n"
            "batch, data = sys.argv[2].split(','), Path(sys.argv[3])\n"
            "base = dict(mechanism_key='d02:failure-first-hook',\n"
            "    statement='Lead with the failure.', transfer='t', boundary='b',\n"
            "    applies_to={'audience': ['developers'], 'topics': ['agent-tools'],\n"
            "                'languages': ['zh'], 'purposes': ['reach']},\n"
            "    evidence_stage='external_observed', note='n')\n"
            "for case in batch:\n"
            "    payload = dict(base)\n"
            "    payload['case_ids'] = [case]\n"
            "    print(experience.record_experience(data, payload,\n"
            "          reviewer='Founder', confirmed=True)['status'])\n",
            encoding="utf-8")
        batches = [",".join(cases[1:6]), ",".join(cases[6:])]
        runs = [hidden_run([python_executable(), str(worker), str(ROOT / "src"), batch,
                            str(self.data)]) for batch in batches]
        for run in runs:
            self.assertEqual(run.returncode, 0, run.stderr)
        document = json.loads((self.data / experience.EXPERIENCES_FILE).read_text(encoding="utf-8"))
        self.assertEqual(len(document["experiences"]), 1)
        self.assertEqual(document["experiences"][0]["experience_id"], first)
        self.assertEqual(sorted(document["experiences"][0]["case_ids"]), sorted(cases))
        self.assertEqual(experience.verify(self.data)["status"], "VERIFIED")

    # -- F09 owner-adjudicated residuals (T04-02 / T04-04 / T04-05 / T02) --

    def test_retrieval_ranks_applicability_before_evidence_grade(self):
        """A highly relevant hypothesis outranks an unrelated mature record.

        The evidence grade must never be a global first sort key: that would let
        a mature but off-scope experience displace a highly relevant guess.
        """
        hyp_case = self.add_case()
        weak_case = self.add_case(text="A weaker-scope case.")
        self.add_experience(
            [weak_case], mechanism_key="d04:weaker-scope",
            applies_to={"audience": ["designers"], "topics": ["agent-tools"],
                        "languages": ["zh"], "purposes": ["trust"]})
        hyp = self.add_experience([hyp_case], evidence_stage="hypothesis")["experience_id"]
        result = self.retrieve()
        self.assertEqual(result["status"], "MATCH")
        self.assertEqual(result["experiences"][0]["experience_id"], hyp)
        first = result["experiences"][0]
        self.assertEqual(first["use"], "EXPLORATORY_MECHANISM")
        self.assertTrue(first["candidate_only"])
        self.assertIn("unverified experiment", first["usage_limit"])
        self.assertEqual(len(result["experiences"]), 2)
        lower = result["experiences"][1]
        self.assertEqual(lower["evidence_grade"], "external_observation_only")
        self.assertGreater(first["applicability"], lower["applicability"])

    def test_retrieval_breaks_applicability_ties_by_evidence_grade(self):
        # The hypothesis id (XE-0a716c92) sorts BEFORE the mature id
        # (XE-1b1b1404). The only thing that puts the mature row first is the
        # evidence_rank tie-breaker: drop it from search()'s sort and this test
        # fails. That keeps the T04-02 tie-break genuinely guarded.
        a_case = self.add_case()
        b_case = self.add_case(text="A second full-scope case.")
        mature = self.add_experience([a_case], mechanism_key="d02:mature-tie")["experience_id"]
        hyp = self.add_experience([b_case], mechanism_key="d02:hyp-tie-6",
                                  evidence_stage="hypothesis")["experience_id"]
        self.assertLess(hyp, mature)
        result = self.retrieve()
        self.assertEqual(len(result["experiences"]), 2)
        self.assertEqual(result["experiences"][0]["experience_id"], mature)
        self.assertEqual(result["experiences"][1]["experience_id"], hyp)
        self.assertEqual(result["experiences"][0]["applicability"],
                         result["experiences"][1]["applicability"])
        self.assertGreater(result["experiences"][0]["evidence_rank"],
                           result["experiences"][1]["evidence_rank"])

    def test_paused_experience_is_historical_only_never_positive(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        experience.set_stage(self.data, ident, "paused", note="boundary failed",
                             reviewer="Founder", confirmed=True)
        normal = experience.search(self.data, topic="agent-tools")
        self.assertEqual(normal["status"], "NO_MATCH")
        self.assertEqual(normal["withheld"]["paused"], 1)
        research = experience.search(self.data, topic="agent-tools", include_paused=True)
        row = research["experiences"][0]
        self.assertEqual(row["use"], "HISTORICAL_RESEARCH_ONLY")
        self.assertNotEqual(row["use"], "POSITIVE_MECHANISM")
        self.assertIn("historical review", research["note"].lower())

    def test_application_requires_a_boundary_check(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        retrieval_id = self.retrieve()["retrieval_id"]
        with self.assertRaises(experience.LedgerBlocked) as raised:
            self.apply(ident, retrieval_id, boundary_check="")
        self.assertEqual(raised.exception.code, "APPLICATION_FIELD")
        self.assertIn("boundary_check", raised.exception.detail)

    def test_hypothesis_application_requires_acknowledgement(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id], evidence_stage="hypothesis")["experience_id"]
        retrieval_id = self.retrieve()["retrieval_id"]
        with self.assertRaises(experience.LedgerBlocked) as raised:
            self.apply(ident, retrieval_id)
        self.assertEqual(raised.exception.code, "EXPLORATORY_ACK_REQUIRED")
        # A JSON string is not a boolean acknowledgement.
        with self.assertRaises(experience.LedgerBlocked) as raised:
            self.apply(ident, retrieval_id, exploratory_acknowledged="false")
        self.assertEqual(raised.exception.code, "EXPLORATORY_ACK_REQUIRED")
        applied = self.apply(ident, retrieval_id, exploratory_acknowledged=True)
        self.assertEqual(applied["status"], "APPLIED")
        self.assertTrue(applied["exploratory_at_application"])
        self.assertEqual(applied["evidence_stage_at_application"], "hypothesis")
        self.assertIn("unverified experiment", applied["usage_limit"])

    def test_application_freezes_the_evidence_stage(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]  # external_observed
        retrieval_id = self.retrieve()["retrieval_id"]
        self.apply(ident, retrieval_id)
        stored = json.loads((self.data / experience.APPLICATIONS_FILE).read_text(
            encoding="utf-8").splitlines()[0])
        self.assertEqual(stored["evidence_stage_at_application"], "external_observed")
        self.assertEqual(stored["evidence_grade_at_application"],
                         "external_observation_only")
        self.assertFalse(stored["exploratory_at_application"])
        self.assertTrue(stored["boundary_check"])

    def test_a_later_stage_change_does_not_rewrite_the_application_receipt(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id], evidence_stage="hypothesis")["experience_id"]
        retrieval_id = self.retrieve()["retrieval_id"]
        self.apply(ident, retrieval_id, exploratory_acknowledged=True)
        experience.set_stage(self.data, ident, "applied", note="used in a draft",
                             reviewer="Founder", confirmed=True)
        stored = json.loads((self.data / experience.APPLICATIONS_FILE).read_text(
            encoding="utf-8").splitlines()[0])
        self.assertEqual(stored["evidence_stage_at_application"], "hypothesis")
        self.assertTrue(stored["exploratory_at_application"])
        document = json.loads((self.data / experience.EXPERIENCES_FILE).read_text(
            encoding="utf-8"))
        self.assertEqual(document["experiences"][0]["evidence_stage"], "applied")

    def test_verify_reports_legacy_application_without_a_frozen_stage(self):
        """A historical receipt is marked unknown, never back-filled."""
        self.published_experience()
        path = self.data / experience.APPLICATIONS_FILE
        record = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
        record.pop("evidence_stage_at_application", None)
        path.write_text(json.dumps(record, ensure_ascii=False) + "\n", encoding="utf-8")
        result = experience.verify(self.data)
        self.assertEqual(result["status"], "VERIFIED")
        self.assertEqual(result["applications_missing_evidence_stage"], 1)

    # -- test fixtures ------------------------------------------------------

    def _write_metrics(self, directory: Path, *, targets, baseline=None,
                       include_snapshots=True, observed_hours=24,
                       override_url=None, definitions=None):
        """Write the existing CSV contracts with synthetic rows in a temp dir."""
        import csv
        directory.mkdir(parents=True, exist_ok=True)
        posts = directory / "posts.csv"
        snapshots = directory / "x-metric-snapshots.csv"
        post_rows = []
        snapshot_rows = []
        definitions = list(definitions or ())
        published = "2026-12-01T00:00:00+00:00"
        for index, (content_id, impressions) in enumerate(targets):
            url = (override_url if override_url and index == 0
                   else {"c-one": "https://x.com/me/status/1111111111",
                         "c-two": "https://x.com/me/status/2222222222"}.get(
                             content_id, f"https://x.com/me/status/{1111111111 + index}"))
            post_rows.append({
                "content_id": content_id, "mode": "original", "status": "published",
                "x_post_url": url, "account_handle": "me", "post_published_at": published,
            })
            if include_snapshots:
                snapshot_rows.append({
                    "content_id": content_id, "x_post_url": url,
                    "observed_at": f"2026-12-{2 if observed_hours <= 24 else 3:02d}T00:00:00+00:00",
                    "age_window": "T+24H", "metric_source": "native_manual",
                    "metric_definition_version": (definitions[index] if index < len(definitions)
                                                  else "native_v1"),
                    "data_access": "available", "organic_paid": "organic",
                    "impressions": str(impressions), "engagements": "10",
                    "qualified_signal_count": "1",
                })
        for index, impressions in enumerate(baseline or []):
            content_id = f"base-{index}"
            url = f"https://x.com/me/status/{9000000000 + index}"
            post_rows.append({
                "content_id": content_id, "mode": "original", "status": "published",
                "x_post_url": url, "account_handle": "me", "post_published_at": published,
            })
            snapshot_rows.append({
                "content_id": content_id, "x_post_url": url,
                "observed_at": "2026-12-02T00:00:00+00:00", "age_window": "T+24H",
                "metric_source": "native_manual", "metric_definition_version": "native_v1",
                "data_access": "available", "organic_paid": "organic",
                "impressions": str(impressions), "engagements": "10",
                "qualified_signal_count": "1",
            })
        with posts.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(post_rows[0].keys()))
            writer.writeheader()
            writer.writerows(post_rows)
        with snapshots.open("w", newline="", encoding="utf-8") as handle:
            fields = ("content_id", "x_post_url", "observed_at", "age_window",
                      "metric_source", "metric_definition_version", "data_access",
                      "organic_paid", "impressions", "engagements", "qualified_signal_count")
            writer = csv.DictWriter(handle, fieldnames=list(fields))
            writer.writeheader()
            writer.writerows(snapshot_rows)
        with (directory / "x-experiment-context.csv").open("w", newline="", encoding="utf-8") as handle:
            fields = ("content_id", "x_post_url", "experiment_id", "topic_cluster", "language",
                      "founder_minutes", "qualified_conversations", "post_format")
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            for row in post_rows:
                writer.writerow({"content_id": row["content_id"], "x_post_url": row["x_post_url"],
                                 "experiment_id": "TEST_ONLY", "topic_cluster": "agents",
                                 "language": "zh", "post_format": "text"})



class ExperienceContractTests(unittest.TestCase):
    """The callable contract an Agent needs: dimensions, CLI and Skill wiring."""

    def test_eight_dimensions_and_forty_observation_elements(self):
        self.assertEqual(len(experience.DIMENSIONS), 8)
        total = sum(len(value["elements"]) for value in experience.DIMENSIONS.values())
        self.assertEqual(total, 40)

    def test_learning_reference_names_every_dimension_and_the_ledger(self):
        reference = (ROOT / "skills" / "x-high-engagement-copywriter" /
                     "references" / "learning-dimensions.md").read_text(encoding="utf-8")
        for name in experience.DIMENSIONS:
            self.assertIn(name, reference)
        self.assertIn("x_experience_ledger.py", reference)
        self.assertIn("record-application", reference)

    def test_both_skills_reference_the_learning_contract(self):
        growth = (ROOT / "skills" / "x-organic-growth-operator" / "SKILL.md").read_text(
            encoding="utf-8")
        copywriter = (ROOT / "skills" / "x-high-engagement-copywriter" / "SKILL.md").read_text(
            encoding="utf-8")
        self.assertIn("learning-dimensions.md", growth)
        self.assertIn("learning-dimensions.md", copywriter)
        self.assertIn("record-application", copywriter)

    def test_cli_exposes_the_contract_commands(self):
        run = hidden_run([python_executable(), SCRIPT, "--help"])
        self.assertEqual(run.returncode, 0, run.stderr)
        for command in ("init", "record-case", "record-experience", "record-application",
                        "search", "link-publication", "set-stage", "feedback", "digest",
                        "verify"):
            self.assertIn(command, run.stdout)


if __name__ == "__main__":
    unittest.main()
