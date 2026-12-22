from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
from x_learning_loop import analyze, initialize, FILES, CONTEXT_FILE  # noqa: E402
from contentops.x import runtime  # noqa: E402


def append(path, **fields):
    with path.open("r", newline="", encoding="utf-8") as handle:
        columns = next(csv.reader(handle))
    with path.open("a", newline="", encoding="utf-8") as handle:
        csv.DictWriter(handle, fieldnames=columns).writerow(fields)


class XLocalLearningTests(unittest.TestCase):
    def test_unconfirmed_v2_slug(self):
        from contentops.x.runtime import resolve_analysis_identity
        for slug in ("x-superplay-1024", "x-superplay-future-intelligence"):
            cfg = {"enabled": True}
            dna = {"schema": "contentops.account-dna/v2", "slug": slug, "x_editorial": cfg}
            accounts = self._accounts(extra={slug: dna}, directory=Path(self.tmp.name) / slug)
            result = resolve_analysis_identity(slug, accounts_dir=accounts)
            self.assertEqual(result["state"], "SLUG_WITHOUT_CONFIRMED_HANDLE")
            cfg["publication"] = {"handle_status": "CONFIRMED", "handle": "OwnHandle"}
            accounts = self._accounts(extra={slug: dna}, directory=Path(self.tmp.name) / slug)
            self.assertEqual(resolve_analysis_identity("@OwnHandle", accounts_dir=accounts)["slug"], slug)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = Path(self.tmp.name) / "private"
        initialize(self.data)
        fixture_root = Path(self.tmp.name) / "fixture"
        self._accounts(handle="TestOperator", status="CONFIRMED",
                       directory=fixture_root / "config" / "accounts")
        root_patch = patch.object(runtime, "_repo_root", return_value=fixture_root)
        root_patch.start()
        self.addCleanup(root_patch.stop)

    def _post(self, number, group, account="TestOperator", mode="reply"):
        cid = f"test-{number}"
        url = f"https://x.com/test/status/{number}"
        append(self.data / FILES[0], content_id=cid, mode=mode, status="published",
               x_post_url=url, account_handle=account,
               experiment_variable=f"source:{group}",
               post_published_at="2026-11-12T10:00:00+08:00")
        return cid, url

    def _context(self, cid, url, *, topic="ai_agent", language="en", exp="CEXP-20261113-001", minutes="10", quality="3"):
        append(self.data / CONTEXT_FILE, content_id=cid, x_post_url=url,
               experiment_id=exp, topic_cluster=topic, language=language,
               founder_minutes=minutes, qualified_conversations=quality)

    def _metric(self, cid, url, impressions=100, clicks=2, window="T+24H",
                access="available", paid="organic", definition="native_v1"):
        append(self.data / FILES[1], metric_snapshot_id=f"sample-{cid}-{window}",
               content_id=cid, x_post_url=url, age_window=window,
               observed_at="2026-11-13T10:00:00+08:00", metric_source="native_manual",
               data_access=access, organic_paid=paid,
               metric_definition_version=definition, impressions=impressions,
               profile_clicks=clicks)

    def test_init_is_idempotent_and_does_not_overwrite(self):
        path = self.data / FILES[0]
        path.write_text("original private content", encoding="utf-8")
        result = initialize(self.data)
        self.assertEqual(path.read_text(encoding="utf-8"), "original private content")
        self.assertIn(FILES[0], result["existing_preserved"])

    def test_missing_metrics_are_not_treated_as_zero(self):
        cid, url = self._post(1, "inspiration_ai")
        self._metric(cid, url, clicks="")
        result = analyze(self.data, "x-superplay-english", "T+24H")
        group = next(g for g in result["groups"] if g["source"] == "inspiration_ai")
        self.assertEqual(group["sample_count"], 1)
        self.assertIsNone(group["profile_clicks_per_1000_impressions"])
        self.assertEqual(group["profile_clicks_missing"], 1)
        self.assertEqual(result["status"], "EXPLORATORY_ONLY")

    def test_unmatched_handle_is_a_loud_diagnostic_not_a_silent_zero(self):
        # The real handle lives in posts.csv.account_handle; the internal slug is
        # not an analysis key. Passing the slug must say so instead of returning
        # an empty report that reads like a real zero.
        cid, url = self._post(1, "inspiration_ai", account="RealHandle")
        self._metric(cid, url)
        result = analyze(self.data, "x-superplay-english", "T+24H", accounts_dir=self._accounts())
        self.assertEqual(result["input_coverage"]["posts_read"], 1)
        self.assertEqual(result["input_coverage"]["posts_for_account"], 0)
        self.assertEqual(result["input_coverage"]["eligible_posts"], 0)
        self.assertTrue(result["warnings"])
        self.assertIn("real X handle", result["warnings"][0])
        self.assertIn("RealHandle", result["warnings"][0])

    def test_matched_handle_has_no_handle_warning(self):
        cid, url = self._post(1, "inspiration_ai")
        self._metric(cid, url)
        result = analyze(self.data, "x-superplay-english", "T+24H")
        self.assertEqual(result["input_coverage"]["posts_for_account"], 1)
        self.assertEqual(result["input_coverage"]["eligible_posts"], 1)
        self.assertFalse(any("real X handle" in warning for warning in result["warnings"]))

    def test_compare_requires_scope_and_not_just_aggregate(self):
        with self.assertRaisesRegex(ValueError, "requires valid"):
            analyze(self.data, "x-superplay-english", "T+24H", compare=True)
        self.assertEqual(analyze(self.data, "x-superplay-english", "T+24H")["status"],
                         "EXPLORATORY_ONLY")

    def test_compare_excludes_other_topics_languages_and_versions(self):
        for i in range(1, 6):
            cid, url = self._post(i, "inspiration_ai")
            self._context(cid, url, topic="gaming" if i < 3 else "ai_agent",
                          language="zh" if i == 3 else "en")
            self._metric(cid, url, definition="native_v2" if i == 4 else "native_v1")
        for i in range(6, 11):
            cid, url = self._post(i, "timeline_ai")
            self._context(cid, url)
            self._metric(cid, url)
        result = analyze(self.data, "x-superplay-english", "T+24H",
                         experiment_id="CEXP-20261113-001", topic_cluster="ai_agent",
                         language="en", definition="native_v1", compare=True)
        self.assertEqual(result["status"], "INSUFFICIENT_DATA")
        self.assertEqual(result["skipped"]["metric_definition_mismatch"], 1)

    def test_zh_comparison_uses_same_account_without_mixing_en(self):
        for i in range(1, 11):
            cid, url = self._post(i, "inspiration_ai" if i <= 5 else "timeline_ai")
            self._context(cid, url, language="zh")
            self._metric(cid, url)
        result = analyze(self.data, "x-superplay-english", "T+24H",
                         experiment_id="CEXP-20261113-001", topic_cluster="ai_agent",
                         language="zh", definition="native_v1", compare=True)
        self.assertEqual(result["status"], "DESCRIPTIVE_ONLY")
        self.assertEqual(result["scope"]["language"], "zh")

    def test_median_rate_and_pooled_rate_can_diverge(self):
        for i, views in enumerate((10, 10, 10000, 10, 10), 1):
            cid, url = self._post(i, "inspiration_ai")
            self._context(cid, url, minutes="10", quality="2")
            self._metric(cid, url, impressions=views, clicks=1 if views != 10000 else 0)
        for i in range(6, 11):
            cid, url = self._post(i, "timeline_ai")
            self._context(cid, url, minutes="10", quality="2")
            self._metric(cid, url, impressions=100, clicks=4)
        result = analyze(self.data, "x-superplay-english", "T+24H",
                         experiment_id="CEXP-20261113-001", topic_cluster="ai_agent",
                         language="en", definition="native_v1", compare=True)
        by_source = {g["source"]: g for g in result["groups"]}
        self.assertEqual(result["status"], "DESCRIPTIVE_ONLY")
        self.assertEqual(by_source["inspiration_ai"]["median_profile_clicks_per_1000"], 100)
        self.assertLess(by_source["inspiration_ai"]["profile_clicks_per_1000_impressions"], 1)
        self.assertEqual(by_source["timeline_ai"]["quality_per_founder_hour"], 12)
        self.assertIn("inspiration_ai", result["next_experiment"]["recommendation"])

    def test_only_broad_and_ai_is_not_valid_BC_comparison(self):
        for i in range(1, 6):
            cid, url = self._post(i, "inspiration_ai")
            self._context(cid, url)
            self._metric(cid, url)
        for i in range(6, 11):
            cid, url = self._post(i, "inspiration_broad")
            self._context(cid, url)
            self._metric(cid, url)
        result = analyze(self.data, "x-superplay-english", "T+24H",
                         experiment_id="CEXP-20261113-001", topic_cluster="ai_agent",
                         language="en", definition="native_v1", compare=True)
        self.assertEqual(result["status"], "INSUFFICIENT_DATA")

    def test_group_comparison_is_descriptive_only(self):
        for i in range(1, 6):
            cid, url = self._post(i, "inspiration_ai")
            self._metric(cid, url, impressions=1000, clicks=2)
            self._context(cid, url)
        for i in range(6, 11):
            cid, url = self._post(i, "timeline_ai")
            self._metric(cid, url, impressions=100, clicks=3)
            self._context(cid, url)
        result = analyze(self.data, "x-superplay-english", "T+24H",
                         experiment_id="CEXP-20261113-001", topic_cluster="ai_agent",
                         language="en", definition="native_v1", compare=True)
        self.assertEqual(result["status"], "DESCRIPTIVE_ONLY")
        self.assertEqual(result["next_experiment"]["approval"], "FOUNDER_REVIEW_REQUIRED")
        self.assertEqual(result["next_experiment"]["proposed_topic"], None)
        values = {g["source"]: g for g in result["groups"]}
        self.assertEqual(values["inspiration_ai"]["median_impressions"], 1000)
        self.assertEqual(values["inspiration_ai"]["profile_clicks_per_1000_impressions"], 2)
        self.assertEqual(values["timeline_ai"]["profile_clicks_per_1000_impressions"], 30)

    def test_mixed_account_and_paid_are_excluded(self):
        cid, url = self._post(1, "timeline_ai", account="other-account")
        self._metric(cid, url, impressions=5000)
        cid, url = self._post(2, "timeline_ai")
        self._metric(cid, url, impressions=3000, paid="paid")
        result = analyze(self.data, "x-superplay-english", "T+24H")
        self.assertEqual(sum(g["sample_count"] for g in result["groups"]), 0)
        self.assertEqual(result["skipped"]["invalid_provenance_or_paid"], 1)

    def test_duplicate_snapshot_does_not_double_count(self):
        cid, url = self._post(1, "inspiration_broad")
        self._metric(cid, url)
        self._metric(cid, url, impressions=900)
        result = analyze(self.data, "x-superplay-english", "T+24H")
        self.assertEqual(result["skipped"]["duplicate_snapshot_window"], 1)
        self.assertEqual(sum(g["sample_count"] for g in result["groups"]), 0)

    def test_draft_and_bad_url_not_mistaken_for_publication(self):
        cid, url = self._post(1, "timeline_ai")
        self._metric(cid, url)
        append(self.data / FILES[0], content_id="d-1", mode="reply", status="draft",
               x_post_url="https://x.com/a/status/22", account_handle="TestOperator",
               experiment_variable="source:timeline_ai",
               post_published_at="2026-11-12T10:00:00+08:00")
        append(self.data / FILES[0], content_id="d-2", mode="reply", status="published",
               x_post_url="https://example.com/status/23", account_handle="TestOperator",
               experiment_variable="source:timeline_ai",
               post_published_at="2026-11-12T10:00:00+08:00")
        result = analyze(self.data, "x-superplay-english", "T+24H")
        self.assertEqual(sum(g["sample_count"] for g in result["groups"]), 1)
        self.assertEqual(result["skipped"]["unpublished_or_unverified_state"], 1)
        self.assertEqual(result["skipped"]["invalid_post_url_or_time"], 1)

    def test_wrong_snapshot_age_is_excluded(self):
        cid, url = self._post(1, "timeline_ai")
        self._metric(cid, url, window="T+72H")
        result = analyze(self.data, "x-superplay-english", "T+72H")
        self.assertEqual(result["skipped"]["snapshot_age_mismatch"], 1)
        self.assertEqual(sum(g["sample_count"] for g in result["groups"]), 0)

    def test_history_persists_scoped_report_and_route_carries_source(self):
        import json
        from types import SimpleNamespace
        from unittest.mock import patch
        from x_learning_loop import main
        for i in range(1, 6):
            cid, url = self._post(i, "inspiration_ai")
            self._context(cid, url)
            self._metric(cid, url)
        for i in range(6, 11):
            cid, url = self._post(i, "timeline_ai")
            self._context(cid, url)
            self._metric(cid, url)
        common = ["--data-dir", str(self.data), "--account", "x-superplay-english"]
        self.assertEqual(main(["analyze", *common, "--compare",
                               "--experiment-id", "CEXP-20261113-001",
                               "--topic-cluster", "ai_agent", "--language", "en",
                               "--definition", "native_v1"]), 0)
        report = json.loads((self.data / "learning" / "latest.json").read_text(encoding="utf-8"))
        self.assertTrue((self.data / "learning" / "history" /
                         (report["report_id"] + ".json")).exists())
        intent = {
            "schema": "contentops.content-intent/v1",
            "account_id": "x-superplay-english", "route_mode": "USER_TOPIC",
            "topic": "Agent failure recovery", "content_angle": "CONTINUE",
            "source_artifact_refs": ["https://docs.example.org/source"],
            "approval_status": "pending",
            "route_context": {"mode": "USER_TOPIC", "candidate_id": None,
                              "topic_origin": "USER_INPUT",
                              "detail": {"source": "x_daily.start_topic"}},
        }
        payload = {"schema": "contentops.x-daily-topic/v1", "intent": intent,
                   "intent_id": "INTENT-FIXTURE", "intent_digest": "digest-fixture",
                   "route_mode": "USER_TOPIC", "account_slug": "x-superplay-english"}
        with patch("x_learning_loop.hidden_run",
                   return_value=SimpleNamespace(returncode=0,
                                                stdout=json.dumps(payload), stderr="")) as runner:
            self.assertEqual(main(["route", *common, "--report-id", report["report_id"],
                                   "--decision", "CONTINUE", "--reviewer", "Founder",
                                   "--topic", "Agent failure recovery",
                                   "--evidence-url", "https://docs.example.org/source",
                                   "--confirm"]), 0)
            cmd = runner.call_args.args[0]
            self.assertIn("x_daily.py", cmd[1])
            self.assertIn("start-topic", cmd)
            self.assertIn("--source-url", cmd)
            self.assertIn("https://docs.example.org/source", cmd)
            self.assertIn("--topic", cmd)
            receipt_path = self.data / "learning" / "handoffs" / (report["report_id"] + "-CONTINUE.json")
            self.assertTrue(receipt_path.is_file())
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            self.assertFalse(receipt["publication_authorized"])
            self.assertEqual(receipt["evidence_url"], "https://docs.example.org/source")
            self.assertEqual(receipt["router_intent_id"], "INTENT-FIXTURE")
            self.assertEqual(receipt["content_intent"]["source_artifact_refs"],
                             ["https://docs.example.org/source"])
            self.assertEqual(receipt["content_intent"]["approval_status"], "pending")

    def test_route_rejects_a_mismatched_x_user_topic_result(self):
        import json
        from types import SimpleNamespace
        from unittest.mock import patch
        from x_learning_loop import main
        for i in range(1, 6):
            cid, url = self._post(i, "inspiration_ai")
            self._context(cid, url)
            self._metric(cid, url)
        for i in range(6, 11):
            cid, url = self._post(i, "timeline_ai")
            self._context(cid, url)
            self._metric(cid, url)
        common = ["--data-dir", str(self.data), "--account", "x-superplay-english"]
        self.assertEqual(main(["analyze", *common, "--compare",
                               "--experiment-id", "CEXP-20261113-001",
                               "--topic-cluster", "ai_agent", "--language", "en",
                               "--definition", "native_v1"]), 0)
        report = json.loads((self.data / "learning" / "latest.json").read_text(encoding="utf-8"))
        payload = {"schema": "contentops.x-daily-topic/v1",
                   "intent": {"schema": "contentops.content-intent/v1",
                              "account_id": "x-superplay-english",
                              "route_mode": "USER_TOPIC",
                              "topic": "different topic", "content_angle": "ADJUST",
                              "source_artifact_refs": ["https://docs.example.org/source"],
                              "approval_status": "pending",
                              "route_context": {"mode": "USER_TOPIC",
                                                "topic_origin": "USER_INPUT"}},
                   "intent_id": "INTENT-WRONG", "intent_digest": "wrong",
                   "route_mode": "USER_TOPIC", "account_slug": "x-superplay-english"}
        with patch("x_learning_loop.hidden_run",
                   return_value=SimpleNamespace(returncode=0, stdout=json.dumps(payload), stderr="")):
            code = main(["route", *common, "--report-id", report["report_id"],
                         "--decision", "ADJUST", "--reviewer", "Founder",
                         "--topic", "Evidence-backed Agent recovery",
                         "--evidence-url", "https://docs.example.org/source", "--confirm"])
        self.assertNotEqual(code, 0)
        receipt = json.loads((self.data / "learning" / "handoffs" /
                              (report["report_id"] + "-ADJUST.json")).read_text(encoding="utf-8"))
        self.assertEqual(receipt["status"], "ROUTE_BLOCKED")
        self.assertIsNone(receipt["router_intent_id"])
        self.assertFalse(receipt["publication_authorized"])

    def test_changed_source_blocks_past_report_route(self):
        import json
        from x_learning_loop import main
        for i in range(1, 6):
            cid, url = self._post(i, "inspiration_ai")
            self._context(cid, url)
            self._metric(cid, url)
        for i in range(6, 11):
            cid, url = self._post(i, "timeline_ai")
            self._context(cid, url)
            self._metric(cid, url)
        args = ["--data-dir", str(self.data), "--account", "x-superplay-english"]
        self.assertEqual(main(["analyze", *args, "--compare", "--experiment-id",
                               "CEXP-20261113-001", "--topic-cluster", "ai_agent",
                               "--language", "en", "--definition", "native_v1"]), 0)
        latest = json.loads((self.data / "learning" / "latest.json").read_text(encoding="utf-8"))
        with (self.data / CONTEXT_FILE).open("a", encoding="utf-8") as file:
            file.write("\n")
        self.assertEqual(main(["route", *args, "--report-id", latest["report_id"],
                               "--decision", "CONTINUE", "--reviewer", "Founder",
                               "--topic", "New Agent topic",
                               "--evidence-url", "https://docs.example.org/agent",
                               "--confirm"]), 2)

    def test_route_rejects_stale_report_identity(self):
        import json
        from x_learning_loop import main
        result = analyze(self.data, "x-superplay-english", "T+24H")
        folder = self.data / "learning"
        folder.mkdir()
        (folder / "latest.json").write_text(json.dumps(result), encoding="utf-8")
        code = main(["route", "--data-dir", str(self.data), "--account",
                     "x-superplay-english", "--report-id", "XL-bad",
                     "--decision", "CONTINUE", "--reviewer", "Founder",
                     "--topic", "Agent failure recovery",
                     "--evidence-url", "https://docs.example.org/source", "--confirm"])
        self.assertEqual(code, 2)

    def test_private_storage_guard_rejects_tracked_directory(self):
        from x_learning_loop import initialize
        with self.assertRaisesRegex(ValueError, "ignored .local"):
            initialize(ROOT / "projects" / "x-growth-en" / "metrics")

    def test_account_snapshot_is_context_not_post_attribution(self):
        append(self.data / FILES[2], snapshot_id="s1", account_handle="TestOperator",
               observed_at="2026-11-13T05:03:00+08:00",
               observation_source="native_manual_screenshot",
               account_impressions="2711", account_profile_visits="67")
        result = analyze(self.data, "x-superplay-english", "T+24H")
        self.assertEqual(result["account_context"]["account_impressions"], 2711)
        self.assertEqual(result["account_context"]["attribution"], "ACCOUNT_LEVEL_ONLY")


    def _test_only_post(self, number, group, mode, *, url=None,
                        published="2026-11-12T10:00:00+08:00"):
        cid = f"test-only-{number}"
        if url is None:
            url = f"https://x.com/test/status/{number}"
        append(self.data / FILES[0], content_id=cid, mode=mode, status="published",
               x_post_url=url, account_handle="TestOperator",
               experiment_variable=f"source:{group}", post_published_at=published)
        return cid, url

    def test_general_interest_original_counts_as_original_group(self):
        cid, url = self._test_only_post(1, "original", "general_interest")
        self._metric(cid, url, impressions=100, clicks=2)
        result = analyze(self.data, "x-superplay-english", "T+24H")
        group = next(g for g in result["groups"] if g["source"] == "original")
        self.assertEqual(group["sample_count"], 1)
        self.assertEqual(group["median_impressions"], 100)
        self.assertEqual(group["profile_clicks_per_1000_impressions"], 20)
        self.assertNotIn("mode_source_mismatch", result["skipped"])

    def test_general_interest_without_url_or_time_is_not_counted(self):
        self._test_only_post(1, "original", "general_interest", url="")
        self._test_only_post(2, "original", "general_interest", published="")
        result = analyze(self.data, "x-superplay-english", "T+24H")
        group = next(g for g in result["groups"] if g["source"] == "original")
        self.assertEqual(group["sample_count"], 0)
        self.assertEqual(result["skipped"]["invalid_post_url_or_time"], 2)

    def test_reply_is_not_counted_as_original(self):
        cid, url = self._test_only_post(1, "original", "reply")
        self._metric(cid, url)
        result = analyze(self.data, "x-superplay-english", "T+24H")
        group = next(g for g in result["groups"] if g["source"] == "original")
        self.assertEqual(group["sample_count"], 0)
        self.assertEqual(result["skipped"]["mode_source_mismatch"], 1)

    def test_existing_original_modes_still_count(self):
        modes = ("workflow_artifact", "source_analysis", "original", "original_post", "post")
        for number, mode in enumerate(modes, 1):
            cid, url = self._test_only_post(number, "original", mode)
            self._metric(cid, url)
        result = analyze(self.data, "x-superplay-english", "T+24H")
        group = next(g for g in result["groups"] if g["source"] == "original")
        self.assertEqual(group["sample_count"], len(modes))
        self.assertNotIn("mode_source_mismatch", result["skipped"])

    def test_original_missing_clicks_stay_unknown_but_zero_is_zero(self):
        cid, url = self._test_only_post(1, "original", "general_interest")
        self._metric(cid, url, impressions=100, clicks="")
        cid, url = self._test_only_post(2, "original", "general_interest")
        self._metric(cid, url, impressions=100, clicks="0")
        result = analyze(self.data, "x-superplay-english", "T+24H")
        group = next(g for g in result["groups"] if g["source"] == "original")
        self.assertEqual(group["sample_count"], 2)
        self.assertEqual(group["profile_clicks_missing"], 1)
        self.assertEqual(group["profile_clicks_per_1000_impressions"], 0)

    # -- slug <-> real handle identity contract -----------------------------

    def _accounts(self, *, handle=None, status="UNKNOWN", extra=None, directory=None):
        directory = directory or Path(self.tmp.name) / "accounts"
        directory.mkdir(parents=True, exist_ok=True)
        document = {"schema": "contentops.x-account/v1",
                    "slug": "x-superplay-english", "platforms": ["x"],
                    "allowed_languages": ["en", "zh"],
                    "publication": {"handle": handle, "handle_status": status}}
        (directory / "x-superplay-english.json").write_text(
            json.dumps(document), encoding="utf-8")
        for name, payload in (extra or {}).items():
            (directory / f"{name}.json").write_text(json.dumps(payload), encoding="utf-8")
        return directory

    def test_resolver_maps_slug_to_confirmed_handle_and_back(self):
        accounts = self._accounts(handle="RealHandle", status="CONFIRMED")
        by_slug = runtime.resolve_analysis_identity("x-superplay-english", accounts_dir=accounts)
        self.assertEqual(by_slug["state"], "RESOLVED")
        self.assertEqual(by_slug["kind"], "slug")
        self.assertEqual(by_slug["handle"], "RealHandle")
        by_handle = runtime.resolve_analysis_identity("@RealHandle", accounts_dir=accounts)
        self.assertEqual(by_handle["state"], "RESOLVED")
        self.assertEqual(by_handle["kind"], "handle")
        self.assertEqual(by_handle["slug"], "x-superplay-english")
        self.assertEqual(runtime.resolve_analysis_identity("real", accounts_dir=accounts)["state"],
                         "UNKNOWN_IDENTITY")

    def test_slug_resolves_to_confirmed_handle_and_matches_real_rows(self):
        accounts = self._accounts(handle="RealHandle", status="CONFIRMED")
        cid, url = self._post(1, "inspiration_ai", account="RealHandle")
        self._metric(cid, url)
        result = analyze(self.data, "x-superplay-english", "T+24H", accounts_dir=accounts)
        self.assertEqual(result["identity"]["state"], "RESOLVED")
        self.assertEqual(result["account_slug"], "x-superplay-english")
        self.assertEqual(result["analysis_key"], "realhandle")
        self.assertEqual(result["input_coverage"]["posts_for_account"], 1)
        self.assertEqual(result["input_coverage"]["eligible_posts"], 1)
        self.assertFalse(any("real X handle" in warning for warning in result["warnings"]))

    def test_real_handle_input_matches_through_the_registered_slug(self):
        accounts = self._accounts(handle="RealHandle", status="CONFIRMED")
        cid, url = self._post(1, "inspiration_ai", account="RealHandle")
        self._metric(cid, url)
        result = analyze(self.data, "@RealHandle", "T+24H", accounts_dir=accounts)
        self.assertEqual(result["identity"]["slug"], "x-superplay-english")
        self.assertEqual(result["input_coverage"]["posts_for_account"], 1)
        self.assertEqual(result["input_coverage"]["eligible_posts"], 1)

    def test_unconfirmed_slug_never_adopts_a_handle_or_rewrites_data(self):
        accounts = self._accounts(handle=None, status="UNKNOWN")
        cid, url = self._post(1, "inspiration_ai", account="RealHandle")
        self._metric(cid, url)
        before = (self.data / FILES[0]).read_bytes()
        result = analyze(self.data, "x-superplay-english", "T+24H", accounts_dir=accounts)
        self.assertEqual(result["identity"]["state"], "SLUG_WITHOUT_CONFIRMED_HANDLE")
        self.assertEqual(result["input_coverage"]["posts_for_account"], 0)
        self.assertIn("real X handle", result["warnings"][0])
        self.assertIn("RealHandle", result["warnings"][0])
        self.assertEqual((self.data / FILES[0]).read_bytes(), before)

    def test_unregistered_handle_is_a_named_warning_not_authority(self):
        accounts = self._accounts(handle=None, status="UNKNOWN")
        cid, url = self._post(1, "inspiration_ai", account="RealHandle")
        self._metric(cid, url)
        result = analyze(self.data, "SomeOtherHandle", "T+24H", accounts_dir=accounts)
        self.assertEqual(result["identity"]["state"], "UNKNOWN_IDENTITY")
        self.assertEqual(result["input_coverage"]["posts_for_account"], 0)
        self.assertTrue(any("no registered DNA confirms handle" in warning
                            for warning in result["warnings"]))

    def test_conflicting_handle_mapping_is_refused(self):
        accounts = self._accounts(
            handle="RealHandle", status="CONFIRMED",
            extra={"x-other": {"schema": "contentops.x-account/v1", "slug": "x-other",
                               "platforms": ["x"],
                               "publication": {"handle": "RealHandle",
                                               "handle_status": "CONFIRMED"}}})
        with self.assertRaisesRegex(ValueError, "more than one registered DNA"):
            analyze(self.data, "RealHandle", "T+24H", accounts_dir=accounts)

    def test_conflicting_handle_also_blocks_the_slug_path(self):
        accounts = self._accounts(
            handle="RealHandle", status="CONFIRMED",
            extra={"x-other": {"schema": "contentops.x-account/v1", "slug": "x-other",
                               "platforms": ["x"],
                               "publication": {"handle": "REALHANDLE",
                                               "handle_status": "CONFIRMED"}}})
        with self.assertRaisesRegex(ValueError, "more than one registered DNA"):
            analyze(self.data, "x-superplay-english", "T+24H", accounts_dir=accounts)

    def test_unconfirmed_identity_is_visible_in_saved_markdown_even_without_rows(self):
        from x_learning_loop import main
        self._accounts(directory=runtime._repo_root() / "config" / "accounts")
        self.assertEqual(main(["analyze", "--data-dir", str(self.data),
                               "--account", "x-superplay-english"]), 0)
        report = (self.data / "learning" / "latest.md").read_text(encoding="utf-8")
        self.assertIn("## Input warnings", report)
        self.assertIn("CONFIRMED", report)

    def test_controlled_compare_requires_a_registered_identity(self):
        accounts = self._accounts(handle=None, status="UNKNOWN")
        with self.assertRaisesRegex(ValueError, "registered X account DNA"):
            analyze(self.data, "UnregisteredHandle", "T+24H", compare=True,
                    experiment_id="CEXP-20261113-001", topic_cluster="ai_agent",
                    language="en", definition="native_v1", accounts_dir=accounts)

    def test_unconfirmed_slug_cannot_authorize_controlled_comparison(self):
        accounts = self._accounts()
        with self.assertRaisesRegex(ValueError, "CONFIRMED handle"):
            analyze(self.data, "x-superplay-english", "T+24H", compare=True,
                    experiment_id="CEXP-20261113-001", topic_cluster="ai_agent",
                    language="en", definition="native_v1", accounts_dir=accounts)

    def test_partial_legacy_store_still_allows_descriptive_review_with_unknown_effort(self):
        (self.data / CONTEXT_FILE).unlink()
        cid, url = self._post(42, "original", mode="general_interest")
        self._metric(cid, url)
        result = analyze(self.data, "x-superplay-english", "T+24H")
        original = next(row for row in result["groups"] if row["source"] == "original")
        self.assertEqual(original["sample_count"], 1)
        self.assertIsNone(original["quality_per_founder_hour"])
        self.assertTrue(any("context is missing" in warning for warning in result["warnings"]))

    def test_controlled_compare_matches_by_confirmed_handle(self):
        accounts = self._accounts(handle="RealHandle", status="CONFIRMED")
        for i in range(1, 6):
            cid, url = self._post(i, "inspiration_ai", account="RealHandle")
            self._context(cid, url)
            self._metric(cid, url)
        for i in range(6, 11):
            cid, url = self._post(i, "timeline_ai", account="RealHandle")
            self._context(cid, url)
            self._metric(cid, url)
        result = analyze(self.data, "x-superplay-english", "T+24H",
                         experiment_id="CEXP-20261113-001", topic_cluster="ai_agent",
                         language="en", definition="native_v1", compare=True,
                         accounts_dir=accounts)
        self.assertEqual(result["status"], "DESCRIPTIVE_ONLY")
        self.assertEqual(result["input_coverage"]["posts_for_account"], 10)

    def test_cross_account_rows_are_excluded_and_counted(self):
        accounts = self._accounts(handle="RealHandle", status="CONFIRMED")
        cid, url = self._post(1, "inspiration_ai", account="RealHandle")
        self._metric(cid, url)
        cid, url = self._post(2, "inspiration_ai", account="OtherHandle")
        self._metric(cid, url)
        result = analyze(self.data, "x-superplay-english", "T+24H", accounts_dir=accounts)
        self.assertEqual(result["input_coverage"]["posts_read"], 2)
        self.assertEqual(result["input_coverage"]["posts_for_account"], 1)
        self.assertEqual(result["input_coverage"]["eligible_posts"], 1)

    def test_confirmed_identity_drives_account_context(self):
        accounts = self._accounts(handle="RealHandle", status="CONFIRMED")
        append(self.data / FILES[2], snapshot_id="s1", account_handle="RealHandle",
               observed_at="2026-11-13T05:03:00+08:00",
               observation_source="native_manual_screenshot",
               account_impressions="2711", account_profile_visits="67")
        result = analyze(self.data, "x-superplay-english", "T+24H", accounts_dir=accounts)
        self.assertEqual(result["account_context"]["account_impressions"], 2711)

    # -- original-content diagnosis composition -----------------------------

    def test_exploratory_original_chooses_its_variable_humanly(self):
        cid, url = self._post(1, "original", mode="original")
        self._context(cid, url, minutes="10", quality="3")
        self._metric(cid, url)
        result = analyze(self.data, "x-superplay-english", "T+24H")
        self.assertIsNone(result["next_experiment"]["primary_variable"])
        self.assertIn("weekly review", result["next_experiment"]["recommendation"])
        group = next(g for g in result["groups"] if g["source"] == "original")
        self.assertEqual(group["quality_per_founder_hour"], 18)

    def test_controlled_comparison_keeps_the_discovery_variable(self):
        for i in range(1, 6):
            cid, url = self._post(i, "inspiration_ai")
            self._context(cid, url)
            self._metric(cid, url)
        for i in range(6, 11):
            cid, url = self._post(i, "timeline_ai")
            self._context(cid, url)
            self._metric(cid, url)
        result = analyze(self.data, "x-superplay-english", "T+24H",
                         experiment_id="CEXP-20261113-001", topic_cluster="ai_agent",
                         language="en", definition="native_v1", compare=True)
        self.assertEqual(result["next_experiment"]["primary_variable"], "discovery_source")


if __name__ == "__main__":
    unittest.main()
