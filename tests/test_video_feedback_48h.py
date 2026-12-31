"""Offline 48h feedback loop tests: synthetic operator transcriptions only.

No network, login, scraping or real account data is used here.
Run: python tests/test_video_feedback_48h.py
"""
from __future__ import annotations

import contextlib
import csv
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import platform_learning_loop as learning  # noqa: E402
import video_feedback_48h as feedback  # noqa: E402

PUBLISHED = "2026-11-25T00:00:00+00:00"
OBSERVED = "2026-11-27T00:00:00+00:00"
DOUYIN_ACCOUNT = "x-superplay-1024"
BILIBILI_ACCOUNT = "x-superplay-future-intelligence"


def video_url(platform, video_id):
    return ("https://www.douyin.com/video/" if platform == "douyin"
            else "https://www.bilibili.com/video/") + video_id


def add_index(directory, content_id, video_id, *, platform="douyin", account=None,
              published_at=PUBLISHED, status="reported_published",
              discovery="search", topic="agent", experiment="exp-001",
              content_format="video", post_url=None):
    account = account or (DOUYIN_ACCOUNT if platform == "douyin" else BILIBILI_ACCOUNT)
    row = dict(
        content_id=content_id, platform=platform, account_alias=account,
        content_format=content_format, discovery_source=discovery,
        topic_cluster=topic, experiment_id=experiment,
        post_url=post_url or video_url(platform, video_id),
        published_at=published_at, publish_status=status,
    )
    with (directory / "content-index.csv").open("a", encoding="utf-8", newline="") as handle:
        csv.DictWriter(handle, fieldnames=learning.INDEX_COLUMNS).writerow(row)


def document(content_id, video_id="123456", *, platform="douyin", account=None, **overrides):
    account = account or (DOUYIN_ACCOUNT if platform == "douyin" else BILIBILI_ACCOUNT)
    doc = {
        "schema": feedback.INPUT_SCHEMA,
        "platform": platform,
        "account": account,
        "content_id": content_id,
        "post_url": video_url(platform, video_id),
        "published_at": PUBLISHED,
        "observed_at": OBSERVED,
        "duration_s": 45,
        "metrics": {
            "retention_3s_pct": 62.5,
            "completion_rate_pct": 31.2,
            "avg_play_s": 18.4,
            "plays": 1200,
            "likes": 30,
            "comments": 4,
        },
        "comment_keywords": ["钩子", "节奏", "钩子"],
        "organic": True,
        "source": "creator_center_manual_export",
        "note": "manual transcription fixture",
    }
    doc.update(overrides)
    return doc


def payload(content_id="fixture", video_id="123456", **overrides):
    return json.dumps(document(content_id, video_id, **overrides),
                      ensure_ascii=False).encode("utf-8")


def read_records(directory):
    path = directory / "feedback-48h" / "records.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def all_keys(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from all_keys(item)
    elif isinstance(value, list):
        for item in value:
            yield from all_keys(item)


class Feedback48HTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.d = self.root / "platform-learning"
        self.input_dir = self.root / "inputs"
        self.input_dir.mkdir()
        learning.initialize(self.d)
        add_index(self.d, "fixture", "123456")

    def import_default(self):
        return feedback.import_feedback(self.d, payload())

    # ---- intake ---------------------------------------------------------

    def test_valid_import_writes_snapshot_row_and_record(self):
        raw = payload()
        result = feedback.import_feedback(self.d, raw)
        self.assertEqual(result["schema"], feedback.IMPORT_SCHEMA)
        self.assertEqual(result["status"], "IMPORTED")
        self.assertEqual(result["window"], "T+48H")
        self.assertTrue(result["organic"])
        self.assertFalse(result["production_authorized"])
        self.assertFalse(result["publish_authorized"])
        self.assertFalse(result["network_used"])
        self.assertEqual(result["input_sha256"], hashlib.sha256(raw).hexdigest())

        rows = learning._load(self.d / "metric-snapshots.csv", learning.SNAPSHOT_COLUMNS)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["metric_snapshot_id"], result["snapshot_id"])
        self.assertEqual(row["window"], "T+48H")
        self.assertEqual(row["metric_definition_version"], "creator_center_48h_v1")
        self.assertEqual(row["metric_source"], "native_manual")
        self.assertEqual(row["data_access"], "available")
        self.assertEqual(row["organic_paid"], "organic")
        self.assertEqual(row["avg_watch_time"], "18.4")
        self.assertEqual(row["completion_or_retention"], "31.2")
        self.assertEqual(row["views_or_reads"], "1200")
        self.assertEqual(row["likes"], "30")
        self.assertEqual(row["comments"], "4")
        self.assertEqual(row["denominator_available"], "yes")
        self.assertIn("sha256:" + result["input_sha256"], row["notes"])
        self.assertNotIn(":\\", row["notes"])

        records = read_records(self.d)
        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(record["schema"], feedback.RECORD_SCHEMA)
        self.assertEqual(record["snapshot_id"], result["snapshot_id"])
        self.assertEqual(record["content_id"], "fixture")
        self.assertEqual(record["duration_s"], 45)
        self.assertEqual(record["retention_3s_pct"], 62.5)
        self.assertEqual(record["completion_rate_pct"], 31.2)
        self.assertEqual(record["avg_play_s"], 18.4)
        self.assertEqual(record["comment_keywords"], ["钩子", "节奏"])
        self.assertEqual(record["source"], "creator_center_manual_export")
        self.assertTrue(record["organic"])
        self.assertEqual(record["input_sha256"], result["input_sha256"])
        self.assertTrue(record["imported_at"])
        self.assertEqual((record["plays"], record["likes"], record["comments"]), (1200, 30, 4))

    def test_identical_replay_is_replayed_without_duplicates(self):
        raw = payload()
        self.assertEqual(feedback.import_feedback(self.d, raw)["status"], "IMPORTED")
        self.assertEqual(feedback.import_feedback(self.d, raw)["status"], "REPLAYED")
        rows = learning._load(self.d / "metric-snapshots.csv", learning.SNAPSHOT_COLUMNS)
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(read_records(self.d)), 1)

    def test_conflicting_record_is_refused(self):
        feedback.import_feedback(self.d, payload())
        changed = document("fixture")
        changed["metrics"]["retention_3s_pct"] = 70.0
        with self.assertRaisesRegex(ValueError, "conflicting"):
            feedback.import_feedback(self.d, json.dumps(changed, ensure_ascii=False).encode())
        rows = learning._load(self.d / "metric-snapshots.csv", learning.SNAPSHOT_COLUMNS)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["completion_or_retention"], "31.2")
        self.assertEqual(len(read_records(self.d)), 1)

    def test_bad_ranges_and_types_are_refused(self):
        base = document("fixture")

        def changed(mutator):
            doc = deepcopy(base)
            mutator(doc)
            return json.dumps(doc, ensure_ascii=False).encode("utf-8")

        cases = [
            ("retention > 100", lambda d: d["metrics"].__setitem__("retention_3s_pct", 100.1)),
            ("completion < 0", lambda d: d["metrics"].__setitem__("completion_rate_pct", -0.1)),
            ("completion > 100", lambda d: d["metrics"].__setitem__("completion_rate_pct", 101)),
            ("avg_play > duration", lambda d: d["metrics"].__setitem__("avg_play_s", 45.1)),
            ("avg_play < 0", lambda d: d["metrics"].__setitem__("avg_play_s", -0.1)),
            ("retention bool as int", lambda d: d["metrics"].__setitem__("retention_3s_pct", True)),
            ("completion bool as int", lambda d: d["metrics"].__setitem__("completion_rate_pct", False)),
            ("plays bool as int", lambda d: d["metrics"].__setitem__("plays", True)),
            ("plays float", lambda d: d["metrics"].__setitem__("plays", 1.5)),
            ("plays negative", lambda d: d["metrics"].__setitem__("plays", -1)),
            ("likes bool as int", lambda d: d["metrics"].__setitem__("likes", True)),
            ("comments negative", lambda d: d["metrics"].__setitem__("comments", -2)),
            ("duration bool as int", lambda d: d.__setitem__("duration_s", True)),
            ("duration zero", lambda d: d.__setitem__("duration_s", 0)),
            ("duration negative", lambda d: d.__setitem__("duration_s", -5)),
            ("duration string", lambda d: d.__setitem__("duration_s", "45")),
            ("duration nan", lambda d: d.__setitem__("duration_s", float("nan"))),
            ("duration inf", lambda d: d.__setitem__("duration_s", float("inf"))),
            ("missing metric", lambda d: d["metrics"].pop("avg_play_s")),
            ("missing metrics", lambda d: d.pop("metrics")),
            ("metrics not object", lambda d: d.__setitem__("metrics", [])),
            ("unexpected metric", lambda d: d["metrics"].__setitem__("shares", 1)),
            ("keywords not list", lambda d: d.__setitem__("comment_keywords", "hook")),
            ("keyword blank", lambda d: d.__setitem__("comment_keywords", ["ok", "   "])),
            ("keyword non-string", lambda d: d.__setitem__("comment_keywords", [1])),
            ("source unknown", lambda d: d.__setitem__("source", "browser_scrape")),
            ("source missing", lambda d: d.pop("source")),
            ("schema wrong", lambda d: d.__setitem__("schema", "other")),
            ("platform unsupported", lambda d: d.__setitem__("platform", "youtube")),
            ("naive observed_at", lambda d: d.__setitem__("observed_at", "2026-11-27T00:00:00")),
            ("naive published_at", lambda d: d.__setitem__("published_at", "2026-11-25T00:00:00")),
            ("note too long", lambda d: d.__setitem__("note", "x" * 501)),
        ]
        for label, mutate in cases:
            with self.subTest(label=label):
                with self.assertRaises(ValueError):
                    feedback.import_feedback(self.d, changed(mutate))
        self.assertEqual(learning._load(self.d / "metric-snapshots.csv",
                                        learning.SNAPSHOT_COLUMNS), [])
        self.assertEqual(read_records(self.d), [])
        with self.assertRaises(ValueError):
            feedback.import_feedback(self.d, b"x" * (feedback.MAX_BYTES + 1))

    def test_missing_or_non_true_organic_is_refused(self):
        for label, value in (("false", False), ("string", "true"), ("int", 1),
                             ("null", None), ("missing", ...)):
            with self.subTest(label=label):
                doc = document("fixture")
                if value is ...:
                    doc.pop("organic")
                else:
                    doc["organic"] = value
                with self.assertRaisesRegex(ValueError, "organic"):
                    feedback.import_feedback(self.d, json.dumps(doc).encode("utf-8"))
        self.assertEqual(read_records(self.d), [])

    def test_outside_48h_window_is_refused(self):
        for observed in ("2026-11-26T11:00:00+00:00",   # 35h
                         "2026-11-26T00:00:00+00:00",   # 24h
                         "2026-11-27T12:06:00+00:00",   # 60.1h
                         "2026-11-20T00:00:00+00:00"):  # before publication
            with self.subTest(observed=observed):
                with self.assertRaisesRegex(ValueError, "T\\+48H"):
                    feedback.import_feedback(self.d, payload(observed_at=observed))
        # Inclusive bounds: 36h and 60h are accepted.
        self.assertEqual(
            feedback.import_feedback(self.d, payload(
                observed_at="2026-11-26T12:00:00+00:00"))["status"], "IMPORTED")
        add_index(self.d, "fixture-60", "654321")
        self.assertEqual(
            feedback.import_feedback(self.d, payload(
                content_id="fixture-60", video_id="654321",
                observed_at="2026-11-27T12:00:00+00:00"))["status"], "IMPORTED")

    def test_account_platform_and_canonical_url_are_checked(self):
        # wrong account-platform combination
        with self.assertRaises(ValueError):
            feedback.import_feedback(self.d, payload(platform="bilibili",
                                                     account=DOUYIN_ACCOUNT))
        with self.assertRaises(ValueError):
            feedback.import_feedback(self.d, payload(account="unknown-account"))
        with self.assertRaises(ValueError):
            feedback.import_feedback(self.d, payload(account="Bad Slug"))
        # non-canonical URLs
        for url in (
            "http://www.douyin.com/video/123456",
            "https://douyin.com/video/123456",
            "https://www.douyin.com/video/123456?from=1",
            "https://www.douyin.com/video/123456#x",
            "https://www.douyin.com/video/123456/extra",
            "https://www.douyin.com/video/abc",
            "https://www.douyin.com/video/1234567890123456789012345",
            "https://evil.example/video/123456",
            "https://www.bilibili.com/video/123456",
            "https://www.douyin.com/video/123456/",
        ):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    feedback.import_feedback(self.d, payload(post_url=url))

    def test_unknown_or_mismatched_index_entry_is_refused(self):
        with self.assertRaisesRegex(ValueError, "index entry"):
            feedback.import_feedback(self.d, payload(content_id="missing"))
        with self.assertRaisesRegex(ValueError, "publication URL"):
            feedback.import_feedback(self.d, payload(content_id="fixture",
                                                     video_id="999999"))
        add_index(self.d, "draft-video", "222222", status="draft")
        with self.assertRaisesRegex(ValueError, "index entry"):
            feedback.import_feedback(self.d, payload(content_id="draft-video",
                                                     video_id="222222"))
        add_index(self.d, "other-format", "333333", content_format="shorts")
        with self.assertRaisesRegex(ValueError, "index entry"):
            feedback.import_feedback(self.d, payload(content_id="other-format",
                                                     video_id="333333"))
        add_index(self.d, "old-published", "444444",
                  published_at="2026-11-24T00:00:00+00:00")
        with self.assertRaisesRegex(ValueError, "published_at differs"):
            feedback.import_feedback(self.d, payload(content_id="old-published",
                                                     video_id="444444"))
        add_index(self.d, "duplicate", "555555")
        add_index(self.d, "duplicate", "555555")
        with self.assertRaisesRegex(ValueError, "index entry"):
            feedback.import_feedback(self.d, payload(content_id="duplicate",
                                                     video_id="555555"))

    def test_bilibili_import_and_canonical_url(self):
        add_index(self.d, "bili-fixture", "BV1234567890", platform="bilibili")
        raw = payload(content_id="bili-fixture", video_id="BV1234567890",
                      platform="bilibili", account=BILIBILI_ACCOUNT)
        result = feedback.import_feedback(self.d, raw)
        self.assertEqual(result["status"], "IMPORTED")
        row, = learning._load(self.d / "metric-snapshots.csv", learning.SNAPSHOT_COLUMNS)
        self.assertEqual((row["platform"], row["account_alias"], row["window"]),
                         ("bilibili", BILIBILI_ACCOUNT, "T+48H"))
        for url in (
            "https://www.bilibili.com/video/BV1234567890?p=1",
            "https://bilibili.com/video/BV1234567890",
            "https://www.bilibili.com/video/BV123456789",
            "https://www.bilibili.com/video/BV12345678901",
        ):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    feedback.import_feedback(self.d, payload(
                        content_id="bili-fixture", video_id="BV1234567890",
                        platform="bilibili", account=BILIBILI_ACCOUNT,
                        post_url=url))

    def test_keyword_dedupe_trim_and_truncation(self):
        keywords = ["  钩子  ", "钩子", "  pace ", "x" * 60] + [f"kw{i}" for i in range(60)]
        result = feedback.import_feedback(self.d, payload(comment_keywords=keywords))
        self.assertEqual(result["status"], "IMPORTED")
        record, = read_records(self.d)
        normalized = record["comment_keywords"]
        self.assertEqual(len(normalized), feedback.MAX_KEYWORDS)
        self.assertEqual(len(set(normalized)), len(normalized))
        self.assertEqual(normalized[0], "钩子")
        self.assertEqual(normalized[1], "pace")
        self.assertEqual(normalized[2], "x" * feedback.MAX_KEYWORD_CHARS)
        self.assertTrue(all(len(word) <= feedback.MAX_KEYWORD_CHARS for word in normalized))

    # ---- analysis -------------------------------------------------------

    def test_analyze_single_record_is_insufficient_with_band_stats(self):
        self.import_default()
        report = feedback.analyze_48h(self.d, platform="douyin", account=DOUYIN_ACCOUNT)
        self.assertEqual(report["schema"], feedback.ANALYSIS_SCHEMA)
        self.assertEqual(report["stage"], "ANALYSIS")
        self.assertEqual(report["status"], "INSUFFICIENT_DATA")
        self.assertEqual(report["data_origin"], "LOCAL_USER_SUPPLIED_UNVERIFIED")
        self.assertFalse(report["network_used"])
        self.assertFalse(report["production_authorized"])
        self.assertFalse(report["publish_authorized"])
        self.assertEqual(len(report["records"]), 1)
        record = report["records"][0]
        self.assertEqual(record["content_id"], "fixture")
        self.assertEqual(record["duration_band"], "31_60s")
        self.assertEqual(record["bands_compared_within"], "31_60s")
        self.assertEqual(record["avg_play_ratio"], round(18.4 / 45, 4))
        self.assertEqual(record["cohort_sample_count"], 1)
        self.assertEqual(record["cohort_status"], "INSUFFICIENT_DATA")
        self.assertIsNone(record["deltas_vs_band_median"])
        band, = report["bands"]
        self.assertEqual(band["duration_band"], "31_60s")
        self.assertEqual(band["sample_count"], 1)
        self.assertEqual(band["status"], "INSUFFICIENT_DATA")
        self.assertEqual(band["median_retention_3s_pct"], 62.5)
        self.assertEqual(band["median_completion_rate_pct"], 31.2)
        self.assertEqual(band["median_avg_play_ratio"], round(18.4 / 45, 4))
        self.assertEqual({item["keyword"] for item in band["top_comment_keywords"]},
                         {"钩子", "节奏"})
        output = self.d / "learning" / "feedback-48h"
        self.assertTrue((output / "latest.json").is_file())
        self.assertTrue((output / "history" / (report["report_id"] + ".json")).is_file())
        self.assertEqual(json.loads((output / "latest.json").read_text(encoding="utf-8")),
                         report)

    def _five_in_band(self):
        specs = [
            ("video-1", 40, 50, 20, 10, ["hook", "pace"]),
            ("video-2", 45, 60, 30, 18, ["hook", "pace"]),
            ("video-3", 50, 70, 40, 25, ["hook"]),
            ("video-4", 55, 80, 50, 33, ["topic"]),
            ("video-5", 60, 90, 60, 42, ["hook"]),
        ]
        for index, (content_id, duration, retention, completion, avg_play, words) in enumerate(specs):
            video_id = str(100001 + index)
            add_index(self.d, content_id, video_id)
            doc = document(content_id, video_id, duration_s=duration,
                           comment_keywords=words)
            doc["metrics"].update(retention_3s_pct=retention,
                                  completion_rate_pct=completion,
                                  avg_play_s=avg_play)
            feedback.import_feedback(self.d, json.dumps(doc, ensure_ascii=False).encode())

    def test_five_same_band_records_give_descriptive_deltas(self):
        self._five_in_band()
        report = feedback.analyze_48h(self.d, platform="douyin", account=DOUYIN_ACCOUNT,
                                      content_id="video-1")
        self.assertEqual(report["status"], "DESCRIPTIVE_ONLY")
        band, = report["bands"]
        self.assertEqual(band["duration_band"], "31_60s")
        self.assertEqual(band["sample_count"], 5)
        self.assertEqual(band["status"], "DESCRIPTIVE_ONLY")
        self.assertEqual(band["median_retention_3s_pct"], 70.0)
        self.assertEqual(band["median_completion_rate_pct"], 40.0)
        self.assertEqual(band["median_avg_play_ratio"], 0.5)
        self.assertEqual(band["median_duration_s"], 50.0)
        top = {item["keyword"]: item["count"] for item in band["top_comment_keywords"]}
        self.assertEqual(top, {"hook": 4, "pace": 2, "topic": 1})
        view, = report["records"]
        self.assertEqual(view["content_id"], "video-1")
        self.assertEqual(view["cohort_sample_count"], 5)
        self.assertEqual(view["cohort_status"], "DESCRIPTIVE_ONLY")
        self.assertEqual(view["deltas_vs_band_median"], {
            "retention_3s_pct": -20.0,
            "completion_rate_pct": -20.0,
            "avg_play_ratio": -0.25,
        })
        # The report is descriptive only: no verdict/threshold keys anywhere.
        for key in all_keys(report):
            lowered = key.lower()
            for forbidden in ("pass", "fail", "verdict", "threshold", "grade", "good", "bad"):
                self.assertNotIn(forbidden, lowered, key)
        self.assertNotIn("decision", report)

        every = feedback.analyze_48h(self.d, platform="douyin", account=DOUYIN_ACCOUNT)
        self.assertEqual(every["status"], "DESCRIPTIVE_ONLY")
        self.assertEqual(len(every["records"]), 5)
        self.assertEqual({view["content_id"] for view in every["records"]},
                         {"video-1", "video-2", "video-3", "video-4", "video-5"})

    def test_records_in_different_bands_are_never_compared(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        directory = Path(temp.name) / "data"
        learning.initialize(directory)
        for index, (duration, retention, completion, avg_play) in enumerate(
                [(40, 50, 20, 10), (45, 60, 30, 18), (50, 70, 40, 25),
                 (55, 80, 50, 33), (60, 90, 60, 42)]):
            content_id = f"short-{index}"
            video_id = str(200001 + index)
            add_index(directory, content_id, video_id)
            doc = document(content_id, video_id, duration_s=duration)
            doc["metrics"].update(retention_3s_pct=retention,
                                  completion_rate_pct=completion,
                                  avg_play_s=avg_play)
            feedback.import_feedback(directory, json.dumps(doc, ensure_ascii=False).encode())
        add_index(directory, "long-1", "200099")
        long_doc = document("long-1", "200099", duration_s=90)
        long_doc["metrics"].update(retention_3s_pct=10, completion_rate_pct=5,
                                   avg_play_s=20)
        feedback.import_feedback(directory, json.dumps(long_doc, ensure_ascii=False).encode())

        long_report = feedback.analyze_48h(directory, platform="douyin",
                                           account=DOUYIN_ACCOUNT, content_id="long-1")
        self.assertEqual(long_report["status"], "INSUFFICIENT_DATA")
        view, = long_report["records"]
        self.assertEqual(view["duration_band"], "61_120s")
        self.assertEqual(view["bands_compared_within"], "61_120s")
        self.assertEqual(view["cohort_sample_count"], 1)
        self.assertEqual(view["cohort_status"], "INSUFFICIENT_DATA")
        self.assertIsNone(view["deltas_vs_band_median"])
        long_band = {b["duration_band"]: b for b in long_report["bands"]}["61_120s"]
        self.assertEqual(long_band["sample_count"], 1)
        self.assertEqual(long_band["median_retention_3s_pct"], 10.0)
        self.assertEqual(long_band["median_completion_rate_pct"], 5.0)
        self.assertEqual(long_band["median_avg_play_ratio"], round(20 / 90, 4))

        short_report = feedback.analyze_48h(directory, platform="douyin",
                                            account=DOUYIN_ACCOUNT, content_id="short-0")
        self.assertEqual(short_report["status"], "DESCRIPTIVE_ONLY")
        view, = short_report["records"]
        self.assertEqual(view["duration_band"], "31_60s")
        self.assertEqual(view["cohort_sample_count"], 5)
        self.assertEqual(view["deltas_vs_band_median"]["retention_3s_pct"], -20.0)
        short_band = {b["duration_band"]: b for b in short_report["bands"]}["31_60s"]
        self.assertEqual(short_band["sample_count"], 5)
        self.assertEqual(short_band["median_retention_3s_pct"], 70.0)

        every = feedback.analyze_48h(directory, platform="douyin", account=DOUYIN_ACCOUNT)
        by_id = {view["content_id"]: view for view in every["records"]}
        self.assertEqual(by_id["long-1"]["cohort_status"], "INSUFFICIENT_DATA")
        self.assertIsNone(by_id["long-1"]["deltas_vs_band_median"])
        self.assertEqual(by_id["short-0"]["cohort_status"], "DESCRIPTIVE_ONLY")
        self.assertIsNotNone(by_id["short-0"]["deltas_vs_band_median"])

    def test_duration_band_boundaries(self):
        cases = [(0.5, "le_30s"), (30, "le_30s"), (30.001, "31_60s"),
                 (60, "31_60s"), (60.001, "61_120s"), (120, "61_120s"),
                 (120.001, "121_300s"), (300, "121_300s"), (300.001, "gt_300s")]
        for duration, expected in cases:
            with self.subTest(duration=duration):
                self.assertEqual(feedback.duration_band(duration), expected)
        for bad in (0, -1, True, "30"):
            with self.assertRaises(ValueError):
                feedback.duration_band(bad)

    def test_analyze_refuses_unknown_content_bad_window_and_repo_paths(self):
        self.import_default()
        with self.assertRaisesRegex(ValueError, "not found"):
            feedback.analyze_48h(self.d, platform="douyin", account=DOUYIN_ACCOUNT,
                                 content_id="missing")
        with self.assertRaisesRegex(ValueError, "T\\+48H"):
            feedback.analyze_48h(self.d, platform="douyin", account=DOUYIN_ACCOUNT,
                                 window="T+24H")
        with self.assertRaises(ValueError):
            feedback.analyze_48h(self.d, platform="bilibili", account=DOUYIN_ACCOUNT)
        with self.assertRaises(ValueError):
            feedback.analyze_48h(self.d, platform="youtube", account=DOUYIN_ACCOUNT)
        with self.assertRaisesRegex(ValueError, "ignored .local"):
            feedback.import_feedback(ROOT / "projects" / "x-growth-en" / "feedback-48h-nope",
                                     payload())
        with self.assertRaisesRegex(ValueError, "ignored .local"):
            feedback.analyze_48h(ROOT / "projects" / "x-growth-en" / "feedback-48h-nope",
                                 platform="douyin", account=DOUYIN_ACCOUNT)

    def test_analyze_empty_directory_is_insufficient_data(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        directory = Path(temp.name) / "empty"
        learning.initialize(directory)
        report = feedback.analyze_48h(directory, platform="douyin", account=DOUYIN_ACCOUNT)
        self.assertEqual(report["status"], "INSUFFICIENT_DATA")
        self.assertEqual(report["records"], [])
        self.assertEqual(report["bands"], [])
        self.assertFalse(report["network_used"])
        self.assertFalse(report["production_authorized"])

    def test_existing_platform_learning_loop_accepts_t48h_window(self):
        self.assertEqual(learning.WINDOW_HOURS["T+48H"], (36, 60))
        self.import_default()
        report = learning.analyze(
            self.d, platform="douyin", account=DOUYIN_ACCOUNT, content_format="video",
            topic_cluster="agent", window="T+48H", metric_name="views_or_reads",
            definition=feedback.METRIC_DEFINITION, interest_metric="saves",
            experiment_id="exp-001")
        self.assertEqual(report["schema"], "contentops.platform-learning/v1")
        self.assertEqual(report["status"], "INSUFFICIENT_DATA")
        self.assertEqual(report["skipped"], {})
        self.assertEqual(report["groups"][0]["sample_count"], 1)
        self.assertEqual(report["groups"][0]["median_primary"], 1200.0)

    # ---- LEARNING_FEEDBACK template ------------------------------------

    def test_template_sections_and_blank_decision(self):
        self._five_in_band()
        report = feedback.analyze_48h(self.d, platform="douyin", account=DOUYIN_ACCOUNT,
                                      content_id="video-1")
        template = feedback.build_feedback_template(report)
        self.assertEqual(template["schema"], feedback.TEMPLATE_SCHEMA)
        self.assertEqual(template["stage"], "LEARNING_FEEDBACK")
        self.assertEqual(template["report_id"], report["report_id"])
        self.assertEqual(template["human_review"], "REQUIRED")
        self.assertFalse(template["production_authorized"])
        self.assertFalse(template["publish_authorized"])
        self.assertFalse(template["network_used"])
        self.assertEqual(template["data_origin"], "LOCAL_USER_SUPPLIED_UNVERIFIED")
        for section in ("observations", "interpretation_hypothesis",
                        "next_single_variable", "guardrails", "decision"):
            self.assertIn(section, template)
        decision = template["decision"]
        self.assertEqual(decision["choice"], "")
        self.assertEqual(decision["reviewer"], "")
        self.assertEqual(decision["date"], "")
        self.assertEqual(decision["allowed_choices"],
                         ["CONTINUE", "ADJUST", "PAUSE", "INCONCLUSIVE"])
        self.assertEqual(template["interpretation_hypothesis"]["response"], "")
        self.assertEqual(template["next_single_variable"]["response"], "")
        self.assertEqual(len(template["observations"]["records"]), 1)
        copied = template["observations"]["records"][0]
        original = report["records"][0]
        for key in ("content_id", "duration_s", "duration_band", "retention_3s_pct",
                    "completion_rate_pct", "avg_play_s", "avg_play_ratio",
                    "comment_keywords", "cohort_sample_count", "cohort_status",
                    "deltas_vs_band_median"):
            self.assertEqual(copied[key], original[key])
        self.assertEqual(template["observations"]["cohorts"][0]["median_retention_3s_pct"],
                         report["bands"][0]["median_retention_3s_pct"])
        guardrails = " ".join(template["guardrails"]).lower()
        for phrase in ("no absolute thresholds", "no claim without evidence",
                       "no auto-publish", "human review required"):
            self.assertIn(phrase, guardrails)

        written = feedback.template_from_dir(self.d)
        self.assertEqual(written["schema"], feedback.TEMPLATE_SCHEMA)
        output = self.d / "learning" / "feedback-48h"
        for name in (report["report_id"] + ".template.json",
                     report["report_id"] + ".template.md",
                     "latest.template.json", "latest.template.md"):
            self.assertTrue((output / name).is_file(), name)
        stored = json.loads((output / "latest.template.json").read_text(encoding="utf-8"))
        self.assertEqual(stored["decision"]["choice"], "")
        markdown = (output / "latest.template.md").read_text(encoding="utf-8")
        for heading in ("## Observations", "## Interpretation hypothesis",
                        "## Next single variable", "## Guardrails", "## Decision"):
            self.assertIn(heading, markdown)
        self.assertIn("Choice (CONTINUE / ADJUST / PAUSE / INCONCLUSIVE): ", markdown)
        self.assertIn("Reviewer: ", markdown)
        self.assertIn("Human review: REQUIRED", markdown)

        # Source drift invalidates the template until analyze runs again.
        with (self.d / "feedback-48h" / "records.jsonl").open("a", encoding="utf-8") as handle:
            handle.write("\n")
        with self.assertRaisesRegex(ValueError, "changed"):
            feedback.template_from_dir(self.d)

    def test_template_requires_analysis_report(self):
        with self.assertRaises(ValueError):
            feedback.build_feedback_template({"schema": "wrong"})
        with self.assertRaisesRegex(ValueError, "analyze first"):
            feedback.template_from_dir(self.d)

    # ---- CLI ------------------------------------------------------------

    def run_cli(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = feedback.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_cli_import_analyze_template_and_blocked_errors(self):
        path = self.input_dir / "video.json"
        path.write_bytes(payload())
        code, out, err = self.run_cli(
            ["import", "--input", str(path), "--data-dir", str(self.d), "--json"])
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["status"], "IMPORTED")
        code, out, err = self.run_cli(
            ["import", "--input", str(path), "--data-dir", str(self.d)])
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["status"], "REPLAYED")

        code, out, err = self.run_cli(
            ["analyze", "--platform", "douyin", "--account", DOUYIN_ACCOUNT,
             "--data-dir", str(self.d)])
        self.assertEqual(code, 0, err)
        report = json.loads(out)
        self.assertEqual(report["schema"], feedback.ANALYSIS_SCHEMA)
        self.assertEqual(report["status"], "INSUFFICIENT_DATA")

        code, out, err = self.run_cli(["template", "--data-dir", str(self.d)])
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["stage"], "LEARNING_FEEDBACK")

        bad_path = self.input_dir / "bad.json"
        bad_path.write_bytes(payload(organic=False))
        code, out, err = self.run_cli(
            ["import", "--input", str(bad_path), "--data-dir", str(self.d)])
        self.assertEqual(code, 2)
        reason = json.loads(err)
        self.assertEqual(reason["status"], "BLOCKED")
        self.assertIn("organic", reason["reason"])
        self.assertFalse(reason["network_used"])

        code, out, err = self.run_cli(
            ["analyze", "--platform", "douyin", "--account", DOUYIN_ACCOUNT,
             "--content-id", "missing", "--data-dir", str(self.d)])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(err)["status"], "BLOCKED")

        code, out, err = self.run_cli(["import", "--data-dir", str(self.d)])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(err)["status"], "BLOCKED")

        code, out, err = self.run_cli(
            ["import", "--input", str(ROOT / "README.md"), "--data-dir", str(self.d)])
        self.assertEqual(code, 2)
        self.assertIn("ignored .local", json.loads(err)["reason"])

    def test_cli_refuses_symlink_input(self):
        path = self.input_dir / "real.json"
        path.write_bytes(payload())
        link = self.input_dir / "link.json"
        try:
            link.symlink_to(path)
        except (OSError, NotImplementedError):
            self.skipTest("symlink creation unavailable on this host")
        code, out, err = self.run_cli(
            ["import", "--input", str(link), "--data-dir", str(self.d)])
        self.assertEqual(code, 2)
        self.assertIn("symlink", json.loads(err)["reason"])
        self.assertEqual(read_records(self.d), [])


if __name__ == "__main__":
    unittest.main()
