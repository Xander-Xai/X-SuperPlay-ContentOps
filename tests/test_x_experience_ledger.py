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
        "source_url": "https://x.com/peer/status/1234567890",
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


def application_payload(experience_id, **overrides):
    payload = {
        "schema": "contentops.x-experience-application/v1",
        "experience_id": experience_id,
        "content_id": "20261212-002",
        "purpose": "reach",
        "applied_note": "Used the failure-first opening on the owner's own incident.",
        "query": {"topic": "agent-tools", "audience": "developers",
                  "language": "zh", "purpose": "reach"},
    }
    payload.update(overrides)
    return payload


class ExperienceLedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = Path(self.tmp.name) / "private" / "x-learning"
        experience.init(self.data)

    def add_case(self, **overrides):
        result = experience.record_case(self.data, case_payload(**overrides),
                                        reviewer="Founder", confirmed=True)
        return result["case_id"]

    def add_experience(self, case_ids, **overrides):
        return experience.record_experience(
            self.data, experience_payload(case_ids, **overrides),
            reviewer="Founder", confirmed=True)

    # -- init and private placement ---------------------------------------

    def test_init_is_idempotent_and_preserves_existing_records(self):
        path = self.data / experience.CASES_FILE
        path.write_text('{"kept": true}\n', encoding="utf-8")
        result = experience.init(self.data)
        self.assertIn(experience.CASES_FILE, result["existing_preserved"])
        self.assertEqual(path.read_text(encoding="utf-8"), '{"kept": true}\n')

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
        self.assertNotEqual(first, later)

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
        merged = self.add_experience([second_case], statement="Rewritten statement")
        self.assertEqual(created["status"], "CREATED")
        self.assertEqual(merged["status"], "MERGED")
        document = json.loads((self.data / experience.EXPERIENCES_FILE).read_text(encoding="utf-8"))
        self.assertEqual(len(document["experiences"]), 1)
        stored = document["experiences"][0]
        self.assertEqual(stored["statement"], "Lead with the concrete failure before the fix.")
        self.assertEqual(sorted(stored["case_ids"]), sorted([first_case, second_case]))
        self.assertEqual([item["action"] for item in stored["history"]], ["created", "merged"])

    def test_external_observation_requires_a_case(self):
        payload = experience_payload([], evidence_stage="external_observed")
        with self.assertRaisesRegex(experience.LedgerBlocked, "at least one observed case"):
            experience.record_experience(self.data, payload, reviewer="Founder", confirmed=True)

    def test_self_supported_needs_a_real_publication(self):
        case_id = self.add_case()
        payload = experience_payload([case_id], evidence_stage="self_supported")
        with self.assertRaisesRegex(experience.LedgerBlocked, "published status URL"):
            experience.record_experience(self.data, payload, reviewer="Founder", confirmed=True)

    def test_unknown_case_reference_is_refused(self):
        with self.assertRaisesRegex(experience.LedgerBlocked, "unknown case IDs"):
            self.add_experience(["XC-doesnotexist"])

    def test_experience_requires_the_full_applies_to_contract(self):
        case_id = self.add_case()
        payload = experience_payload([case_id])
        payload["applies_to"].pop("languages")
        with self.assertRaisesRegex(experience.LedgerBlocked, "applies_to must contain"):
            experience.record_experience(self.data, payload, reviewer="Founder", confirmed=True)

    # -- L4 publication link and evidence stage ----------------------------

    def test_publication_requires_a_status_url(self):
        case_id = self.add_case()
        created = self.add_experience([case_id])
        with self.assertRaises(experience.LedgerBlocked) as raised:
            experience.link_publication(
                self.data, created["experience_id"], content_id="20261212-001",
                status_url="https://x.com/superplay/status/not-digits",
                experiment_variable="cw:D02:contrast", reviewer="Founder", confirmed=True)
        self.assertEqual(raised.exception.code, "URL_NOT_STATUS")

    def test_publication_link_unlocks_self_supported_and_keeps_history(self):
        case_id = self.add_case()
        created = self.add_experience([case_id])
        ident = created["experience_id"]
        linked = experience.link_publication(
            self.data, ident, content_id="20261212-001",
            status_url="https://x.com/superplay/status/1234567890",
            experiment_variable="cw:D02:contrast", reviewer="Founder", confirmed=True)
        self.assertEqual(linked["status"], "LINKED")
        duplicate = experience.link_publication(
            self.data, ident, content_id="20261212-001",
            status_url="https://x.com/superplay/status/1234567890",
            experiment_variable="cw:D02:contrast", reviewer="Founder", confirmed=True)
        self.assertEqual(duplicate["status"], "DUPLICATE")
        staged = experience.set_stage(self.data, ident, "self_supported",
                                      note="one own post used the hook", reviewer="Founder",
                                      confirmed=True)
        self.assertEqual(staged["to"], "self_supported")
        document = json.loads((self.data / experience.EXPERIENCES_FILE).read_text(encoding="utf-8"))
        actions = [item["action"] for item in document["experiences"][0]["history"]]
        self.assertEqual(actions, ["created", "publication", "stage"])

    def test_stage_cannot_jump_without_a_publication(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        with self.assertRaisesRegex(experience.LedgerBlocked, "published status URL"):
            experience.set_stage(self.data, ident, "self_supported", note="trust me",
                                 reviewer="Founder", confirmed=True)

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

    # -- retrieval ----------------------------------------------------------

    def test_search_matches_and_writes_a_retrieval_receipt(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        result = experience.search(self.data, topic="agent-tools", audience="developers",
                                   language="zh", purpose="reach")
        self.assertEqual(result["status"], "MATCH")
        self.assertEqual(result["experiences"][0]["experience_id"], ident)
        self.assertEqual(set(result["experiences"][0]["matched_on"]), {"topic", "audience",
                                                                      "language", "purpose"})
        receipts = (self.data / experience.RETRIEVALS_FILE).read_text(encoding="utf-8").splitlines()
        self.assertEqual(json.loads(receipts[0])["returned"], [ident])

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

    def test_language_mismatch_does_not_match(self):
        case_id = self.add_case()
        self.add_experience([case_id])
        result = experience.search(self.data, language="mixed")
        # "zh"/"en" do not claim a mixed-language post; no other field matches.
        self.assertEqual(result["status"], "NO_MATCH")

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

    def test_verify_flags_a_dangling_case_reference(self):
        case_id = self.add_case()
        self.add_experience([case_id])
        document = json.loads((self.data / experience.EXPERIENCES_FILE).read_text(encoding="utf-8"))
        document["experiences"][0]["case_ids"].append("XC-missing")
        (self.data / experience.EXPERIENCES_FILE).write_text(
            json.dumps(document, ensure_ascii=False), encoding="utf-8")
        result = experience.verify(self.data)
        self.assertEqual(result["status"], "PROBLEMS")
        self.assertIn("missing cases", result["problems"][0])

    def test_a_fresh_process_reads_back_the_persisted_ledger(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        run = hidden_run([python_executable(),
                          str(ROOT / "scripts" / "x_experience_ledger.py"),
                          "verify", "--data-dir", str(self.data)])
        self.assertEqual(run.returncode, 0, run.stderr)
        payload = json.loads(run.stdout)
        self.assertEqual(payload["status"], "VERIFIED")
        self.assertEqual(payload["experience_count"], 1)
        search = hidden_run([python_executable(),
                             str(ROOT / "scripts" / "x_experience_ledger.py"),
                             "search", "--data-dir", str(self.data),
                             "--topic", "agent-tools"])
        self.assertEqual(search.returncode, 0, search.stderr)
        self.assertEqual(json.loads(search.stdout)["experiences"][0]["experience_id"], ident)

    def test_cli_blocks_an_in_repository_directory(self):
        run = hidden_run([python_executable(),
                          str(ROOT / "scripts" / "x_experience_ledger.py"),
                          "init", "--data-dir", str(ROOT / "projects" / "x-growth-en" / "l")])
        self.assertEqual(run.returncode, 4)
        self.assertIn("PRIVATE_LOCATION_REQUIRED", run.stderr)

    # -- creation-stage application receipts --------------------------------

    def test_application_requires_an_existing_experience(self):
        with self.assertRaises(experience.LedgerBlocked) as raised:
            experience.record_application(self.data, application_payload("XE-missing"),
                                          reviewer="Founder", confirmed=True)
        self.assertEqual(raised.exception.code, "EXPERIENCE_MISSING")

    def test_application_needs_a_query_and_an_applied_note(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        with self.assertRaisesRegex(experience.LedgerBlocked, "query needs"):
            experience.record_application(
                self.data, application_payload(ident, query={}),
                reviewer="Founder", confirmed=True)
        with self.assertRaisesRegex(experience.LedgerBlocked, "applied_note"):
            experience.record_application(
                self.data, application_payload(ident, applied_note=""),
                reviewer="Founder", confirmed=True)

    def test_application_records_and_counts_in_verify(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        applied = experience.record_application(
            self.data, application_payload(ident), reviewer="Founder", confirmed=True)
        self.assertEqual(applied["status"], "APPLIED")
        self.assertEqual(applied["experience_id"], ident)
        result = experience.verify(self.data)
        self.assertEqual(result["status"], "VERIFIED")
        self.assertEqual(result["application_count"], 1)
        receipts = (self.data / experience.APPLICATIONS_FILE).read_text(encoding="utf-8").splitlines()
        stored = json.loads(receipts[0])
        self.assertEqual(stored["experience_id"], ident)
        self.assertIn("failure-first", stored["applied_note"].lower())

    def test_same_content_and_experience_is_a_duplicate_application(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        first = experience.record_application(
            self.data, application_payload(ident), reviewer="Founder", confirmed=True)
        second = experience.record_application(
            self.data, application_payload(ident), reviewer="Founder", confirmed=True)
        self.assertEqual(first["status"], "APPLIED")
        self.assertEqual(second["status"], "DUPLICATE")

    def test_verify_flags_an_application_to_a_missing_experience(self):
        case_id = self.add_case()
        self.add_experience([case_id])
        (self.data / experience.APPLICATIONS_FILE).write_text(
            json.dumps({"application_id": "XA-ghost", "experience_id": "XE-missing"}) + "\n",
            encoding="utf-8")
        result = experience.verify(self.data)
        self.assertEqual(result["status"], "PROBLEMS")
        self.assertIn("missing experience", result["problems"][0])

    def test_case_to_application_round_trip_across_fresh_processes(self):
        case_id = self.add_case()
        ident = self.add_experience([case_id])["experience_id"]
        script = str(ROOT / "scripts" / "x_experience_ledger.py")
        search = hidden_run([python_executable(), script, "search",
                             "--data-dir", str(self.data), "--topic", "agent-tools",
                             "--audience", "developers", "--purpose", "reach"])
        self.assertEqual(search.returncode, 0, search.stderr)
        self.assertEqual(json.loads(search.stdout)["experiences"][0]["experience_id"], ident)
        application_file = Path(self.tmp.name) / "application.json"
        application_file.write_text(json.dumps(application_payload(ident)),
                                    encoding="utf-8")
        applied = hidden_run([python_executable(), script, "record-application",
                              "--data-dir", str(self.data),
                              "--application", str(application_file),
                              "--reviewer", "Founder", "--confirm"])
        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertEqual(json.loads(applied.stdout)["status"], "APPLIED")
        verify = hidden_run([python_executable(), script, "verify",
                             "--data-dir", str(self.data)])
        self.assertEqual(verify.returncode, 0, verify.stderr)
        payload = json.loads(verify.stdout)
        self.assertEqual(payload["status"], "VERIFIED")
        self.assertEqual(payload["application_count"], 1)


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
        run = hidden_run([python_executable(),
                          str(ROOT / "scripts" / "x_experience_ledger.py"), "--help"])
        self.assertEqual(run.returncode, 0, run.stderr)
        for command in ("init", "record-case", "record-experience", "record-application",
                        "search", "link-publication", "set-stage", "verify"):
            self.assertIn(command, run.stdout)


if __name__ == "__main__":
    unittest.main()
