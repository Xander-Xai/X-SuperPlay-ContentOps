import json
import sys
import csv
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import graphic_daily as daily
import graphic_operations as operations
import platform_learning_loop as learning
import editorial_inbox
import ops_brief

STAMP = "2026-12-21T12:00:00+08:00"
PUBLISHED = "2026-12-20T12:00:00+08:00"
URLS = {
    "wechat_article": "https://mp.weixin.qq.com/s/test-99",
    "zhihu": "https://zhuanlan.zhihu.com/p/99",
    "csdn": "https://blog.csdn.net/test/article/details/99",
    "juejin": "https://juejin.cn/post/99",
    "toutiao": "https://www.toutiao.com/article/99",
    "weibo": "https://weibo.com/ttarticle/p/show?id=99",
    "x": "https://x.com/review_test/status/99",
}


def batch():
    item = daily.template("2026-12-21")
    item.update(publish_authorized=False, external_action="none")
    for target in item["targets"]:
        target["status"] = "AWAITING_CONTENT_REVIEW"
    return item


def post(platform, account, ident="fixture-1", suffix=99):
    return dict.fromkeys(learning.INDEX_COLUMNS, "") | {
        "platform": platform, "account_alias": account, "content_id": ident, "content_format": "article",
        "topic_cluster": "agent", "experiment_id": "exp-one", "post_url": URLS[platform].replace("99", str(suffix)),
        "published_at": PUBLISHED, "publish_status": "verified_published",
    }


def snapshot(item, **overrides):
    keys = ("platform", "account_alias", "content_id", "post_url", "content_format", "experiment_id", "published_at")
    primary, interest = operations.KPI[item["platform"]]
    return dict.fromkeys(learning.SNAPSHOT_COLUMNS, "") | {key: item[key] for key in keys} | {
        "window": "T+24H", "observed_at": STAMP, "metric_definition_version": "v1", "metric_source": "native_export",
        "organic_paid": "organic", "data_access": "available", "denominator_available": "true",
        primary: "100", interest: "3",
    } | overrides


class GraphicOperationsTest(unittest.TestCase):
    def test_x_native_receipt_does_not_invent_publish_time(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            plan = batch()
            row = next(r for r in plan["targets"] if r["platform"] == "x")
            row.update(project="projects/_local/x", content_id="x-test")
            project = root / row["project"]
            (project / "receipts").mkdir(parents=True)
            (project / "posts").mkdir()
            (project / "receipts/x-publish-x-test.json").write_text(json.dumps({
                "schema": "contentops.x-post-gate/v1", "action": "mark-published",
                "content_id": "x-test", "recorded_at": PUBLISHED, "status_url": URLS["x"],
            }), encoding="utf-8")
            (project / "posts/x-test.json").write_text(json.dumps({
                "status": "published", "status_url": URLS["x"],
            }), encoding="utf-8")
            with patch.object(operations.x_account, "account_for", return_value={
                "slug": row["account"], "publication": {"handle": "review_test"},
            }):
                result = operations.report(plan, [], [], [], STAMP, root=root)
            target = next(t for t in result["targets"] if t["content_id"] == "x-test")
            self.assertEqual(target["publication_status"], "PUBLISHED_RECEIPT_RECORDED")
            self.assertEqual(target["workflow"]["stage"], "AWAITING_PUBLISHED_AT")
            self.assertEqual(target["metric_windows"], {})

    def test_x_longform_report_and_timed_backfill_reconcile(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            plan = batch()
            row = next(r for r in plan["targets"] if r["platform"] == "x")
            row.update(project="projects/_local/batch/x", content_id="x-unit", content_format="article")
            project = root / row["project"]
            native = project / "longform/x-unit.json"
            native.parent.mkdir(parents=True)
            native_record = {"content_id": row["content_id"], "account_slug": row["account"],
                             "status": operations.x_tables.PENDING_STATUS, "status_url": URLS["x"],
                             "publication_reported_at": STAMP, "publication_evidence": "USER_REPORTED_UNVERIFIED"}
            native.write_text(json.dumps(native_record), encoding="utf-8")
            with patch.object(operations.x_account, "account_for", return_value={
                "slug": row["account"], "publication": {"handle": "review_test"},
            }):
                target = lambda report: next(t for t in report["targets"] if t["content_id"] == "x-unit")
                pending = target(operations.report(plan, [], [], [], STAMP, root=root))
                self.assertEqual(pending["workflow"]["stage"], "AWAITING_PUBLISHED_AT")
                operations.backfill.record_backfill({
                    "platform": "x", "content_id": row["content_id"], "account_handle": "review_test",
                    "post_url": URLS["x"], "confirmed_by": "Fixture", "published_at": PUBLISHED,
                }, project / "receipts/publish_backfill", now=learning._date(STAMP))
                timed = target(operations.report(plan, [], [], [], STAMP, root=root))
                self.assertEqual(timed["workflow"]["stage"], "AWAITING_METRICS")
                native_record["status_url"] = URLS["x"].replace("99", "222")
                native.write_text(json.dumps(native_record), encoding="utf-8")
                conflict = target(operations.report(plan, [], [], [], STAMP, root=root))
                self.assertEqual(conflict["workflow"]["stage"], "RECONCILE_PUBLICATION")

    def test_manifest_daily_brief_reconciles_receipt_and_keeps_blockers(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            plan = batch()
            first, second, third = plan["targets"][:3]
            image_blocker = "IMAGE_VISUAL_REVIEW_REQUIRED:assets/cover.png:NOT_REVIEWED"
            first.update(content_id="fixture-1", project="projects/_local/published",
                         status="BLOCKED", blockers=[image_blocker])
            second.update(status="BLOCKED", blockers=["AWAITING_TARGET_COPY"])
            third.update(status="SKIPPED", skip_reason="Not suited to this topic")
            receipt_dir = root / first["project"] / "receipts/publish_backfill"
            operations.backfill.record_backfill({
                "platform": first["platform"], "content_id": first["content_id"],
                "account_handle": first["platform_account"], "post_url": URLS[first["platform"]],
                "confirmed_by": "Operator", "published_at": PUBLISHED,
            }, receipt_dir, now=learning._date(STAMP))
            manifest = root / "projects/_local/manifest.json"
            manifest.write_text(json.dumps(plan), encoding="utf-8")
            with (
                patch.object(ops_brief, "ROOT", root),
                patch.object(daily, "plan", return_value=plan),
                patch.object(ops_brief, "datetime") as mock_dt,
            ):
                mock_dt.now.return_value = learning._date(STAMP)
                matrix = ops_brief._graphic_matrix(
                    "projects/_local/manifest.json", root / ".local/metrics")
            self.assertEqual(matrix["state"], "OK", matrix)
            self.assertEqual(matrix["total"], 14)
            self.assertEqual(matrix["targets"][0]["publication_status"], "PUBLISHED_RECEIPT_RECORDED")
            self.assertEqual(matrix["targets"][0]["production_status"], "BLOCKED")
            self.assertEqual(matrix["targets"][0]["workflow"],
                             {"stage": "AWAITING_METRICS", "reasons": [image_blocker]})
            self.assertEqual(set(matrix["targets"][0]["metric_windows"]), set(learning.WINDOW_HOURS))
            self.assertEqual(matrix["targets"][1]["workflow"]["stage"], "BLOCKED")
            self.assertEqual(matrix["targets"][2]["workflow"]["stage"], "SKIPPED")
            self.assertFalse(matrix["batch_complete"])
            self.assertIn("content-index.csv", matrix["missing_inputs"])
            self.assertFalse((root / ".local").exists())
            self.assertEqual(len(ops_brief._graphic_lines(matrix)), 16)

            exported = post(first["platform"], first["account"], first["content_id"], suffix=199)
            conflict = operations.report(plan, [exported], [], [], STAMP, root=root)
            self.assertEqual(conflict["targets"][0]["workflow"]["stage"], "RECONCILE_PUBLICATION")

    def test_stale_copy_review_blocks_handoff(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            target = batch()["targets"][0]
            target.update(content_id="fixture-1", project="projects/_local/stale", status="READY_TO_BUILD")
            with (
                patch.object(operations.graphic_brief, "load_delivery_brief", return_value={}),
                patch.object(operations.graphic_brief, "upstream_review_state",
                             return_value={"ok": False, "blockers": ["COPY_REVIEW_STALE"]}),
            ):
                result = operations.target_workflow(root, target, "AWAITING_PUBLICATION_RECORD", {}, None)
            self.assertEqual(result, {"stage": "AWAITING_COPY_REVIEW", "reasons": ["COPY_REVIEW_STALE"]})

    def test_draft_receipt_never_establishes_publication(self):
        plan = batch()
        for target in plan["targets"]:
            target.update(status="DRAFT_VERIFIED", content_id="draft", media_id="fixture")
        result = operations.report(plan, [], [], [], STAMP)
        self.assertEqual(result["coverage"]["publication"], {"AWAITING_PUBLICATION_RECORD": 14})

    def test_uncertain_draft_requires_reconciliation(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            row = next(target for target in batch()["targets"] if target["platform"] == "toutiao")
            row.update(project="projects/_local/draft", content_id="draft", status="READY_TO_BUILD")
            project = root / row["project"]
            project.mkdir(parents=True)
            path = project / "toutiao-delivery-receipt.json"
            with (
                patch.object(operations.graphic_brief, "load_delivery_brief", return_value={}),
                patch.object(operations.graphic_brief, "upstream_review_state", return_value={
                    "ok": True, "copy_review": {"copy_sha256": "current"},
                }),
            ):
                for result, expected in (
                    ({"attempt": {"status": "unknown_outcome"}}, "RECONCILE_DELIVERY"),
                    ({"failed_stage": "draft_readback"}, "RECONCILE_DELIVERY"),
                    ({"failed_stage": "image_preupload"}, "AWAITING_DELIVERY"),
                ):
                    with self.subTest(result=result):
                        path.write_text(json.dumps({"account_slug": row["account"], "published": False,
                                                    "status": "BLOCKED", **result}), encoding="utf-8")
                        status = operations.target_workflow(root, row, "AWAITING_PUBLICATION_RECORD", {}, None)
                        self.assertEqual(status["stage"], expected)

    def test_full_fourteen_target_cycle(self):
        plan = batch()
        index, metrics, feedback = [], [], []
        for i, target in enumerate(plan["targets"]):
            ident = f"fixture-{i}"
            target["content_id"] = ident
            p = post(target["platform"], target["account"], ident, 9900 + i)
            index.append(p)
            metrics.append(snapshot(p))
            feedback.append({"platform": target["platform"], "account": target["account"],
                             "source_url": p["post_url"], "topic": "agent", "category": "question",
                             "feedback_id": ident, "observation": "Synthetic review", "observed_at": STAMP})
        result = operations.report(plan, index, metrics, feedback, STAMP)
        self.assertFalse(result["publish_authorized"])
        self.assertEqual(len(result["targets"]), 14)
        for target in result["targets"]:
            self.assertEqual(target["publication_status"], "PUBLISHED_INDEX_RECORDED")
            self.assertEqual(len(target["feedback_review"]["candidates"]), 1)
            windows = target["publication_tasks"][0]["windows"]
            self.assertEqual(windows, {"T+24H": "ORGANIC_OBSERVATION_RECORDED", "T+48H": "NOT_DUE", "T+72H": "NOT_DUE", "T+7D": "NOT_DUE"})
            self.assertEqual(target["metrics"]["groups"][0]["interest_per_1000_median"], 30)
            self.assertEqual(target["metrics"]["groups"][0]["status"], "INSUFFICIENT_DATA")

    def test_draft_forged_same_url_and_missing_denominator(self):
        plan = batch()
        # Template now assigns stable content_ids; clear the one under test to
        # exercise the missing-ID state the assertion documents.
        for target in plan["targets"]:
            if (target["platform"], target["account"]) == ("zhihu", daily.ACCOUNTS[0]):
                target["content_id"] = ""
        own = post("zhihu", daily.ACCOUNTS[0])
        alias_copy = own | {"account_alias": daily.ACCOUNTS[1]}
        draft = post("zhihu", daily.ACCOUNTS[0], "draft", 991) | {"publish_status": "draft"}
        real = post("zhihu", daily.ACCOUNTS[0], "real", 992)
        cross_platform = post("csdn", daily.ACCOUNTS[0], "bad") | {"post_url": real["post_url"]}
        result = operations.report(plan, [own, alias_copy, draft, real, cross_platform],
                                   [snapshot(real, denominator_available="")], [], STAMP)
        zhihu = next(x for x in result["targets"] if (x["platform"], x["account"]) == ("zhihu", daily.ACCOUNTS[0]))
        self.assertEqual(zhihu["rejected_index_rows"], {"DUPLICATE_PUBLICATION": 1, "NOT_PUBLISHED": 1})
        self.assertEqual(zhihu["metrics"]["groups"][0]["primary_median"], 100)
        self.assertIsNone(zhihu["metrics"]["groups"][0]["interest_per_1000_median"])
        self.assertEqual(zhihu["publication_status"], "AWAITING_CONTENT_ID")

    def test_does_not_compare_mixed_definitions_or_future_snapshots(self):
        p = post("x", daily.ACCOUNTS[0])
        current = snapshot(p)
        other = snapshot(p, metric_definition_version="v2")
        lifecycle, samples = operations.analyze_post(p, [current, other], learning._date(STAMP), *operations.KPI["x"])
        self.assertEqual(lifecycle["windows"]["T+24H"], "DEFINITION_REVIEW")
        self.assertEqual(samples, [])
        lifecycle, samples = operations.analyze_post(
            p, [snapshot(p, observed_at="2026-12-21T13:00:00+08:00")], learning._date(STAMP), *operations.KPI["x"])
        self.assertEqual(lifecycle["windows"]["T+24H"], "INVALID_SNAPSHOT")
        self.assertEqual(samples, [])

    def test_metrics_review_binds_backfill_scope_and_current_observations(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            plan = batch()
            row = plan["targets"][0]
            row.update(project="projects/_local/batch/target", content_id="fixture-1",
                       content_format="article", experiment_id="exp-one")
            manifest = root / "projects/_local/batch/daily-manifest.json"
            receipt_root = root / row["project"] / "receipts/publish_backfill"
            operation = post(row["platform"], row["account"], row["content_id"])
            operations.backfill.record_backfill({
                "platform": row["platform"], "content_id": row["content_id"],
                "account_handle": row["platform_account"], "post_url": operation["post_url"],
                "confirmed_by": "Fixture", "published_at": operation["published_at"],
            }, receipt_root, now=learning._date(STAMP))
            manifest.write_text(json.dumps(plan), encoding="utf-8")
            directory = root / ".local/native-metrics"
            directory.mkdir(parents=True)
            readings = snapshot(operation)

            def write_readings():
                with (directory / "metric-snapshots.csv").open("w", newline="", encoding="utf-8") as stream:
                    writer = csv.DictWriter(stream, fieldnames=learning.SNAPSHOT_COLUMNS)
                    writer.writeheader()
                    writer.writerow(readings)

            write_readings()
            later = (learning._date(STAMP) + timedelta(days=9)).isoformat()
            pending = operations.load_report(plan, directory, None, later, root=root)["targets"][0]
            self.assertEqual(pending["metric_windows"], {
                "T+24H": "ORGANIC_OBSERVATION_RECORDED", "T+48H": "WINDOW_MISSED",
                "T+72H": "WINDOW_MISSED", "T+7D": "WINDOW_MISSED",
            })
            self.assertEqual(pending["workflow"]["stage"], "AWAITING_METRICS_REVIEW")
            self.assertEqual(pending["metrics"]["groups"][0]["sample_count"], 1)
            with patch.object(daily, "plan", return_value=plan):
                with self.assertRaisesRegex(ValueError, "does not match"):
                    daily.metrics_review(root, manifest, row["platform"], row["account"], "Fixture",
                                         "https://example.org/wrong", pending["metric_windows"],
                                         metrics_dir=directory, as_of=later, confirm=True)
                daily.metrics_review(root, manifest, row["platform"], row["account"], "Fixture",
                                     operation["post_url"], pending["metric_windows"],
                                     metrics_dir=directory, as_of=later, confirm=True)
            recorded = json.loads(manifest.read_text(encoding="utf-8"))
            verified = operations.load_report(recorded, directory, None, later, root=root)["targets"][0]
            self.assertEqual(verified["workflow"]["stage"], "REVIEWED")
            readings["views_or_reads"] = "150"
            write_readings()
            revised = operations.load_report(recorded, directory, None, later, root=root)["targets"][0]
            self.assertEqual(revised["metric_windows"], pending["metric_windows"])
            self.assertEqual(revised["workflow"]["stage"], "AWAITING_METRICS_REVIEW")

    def test_weibo_comment_source_accepts_public_id_query_only(self):
        row = {"account": daily.ACCOUNTS[0], "platform": "weibo", "topic": "agent", "reviewer": "fixture",
               "source_url": URLS["weibo"], "observed_at": STAMP, "observation": "example", "category": "question"}
        row["feedback_id"] = editorial_inbox.identity(row)
        editorial_inbox.validate(row, account_check=editorial_inbox.graphic_account_allows)
        row["source_url"] += "&private=fixture"
        row["feedback_id"] = editorial_inbox.identity(row)
        with self.assertRaisesRegex(ValueError, "without query"):
            editorial_inbox.validate(row, account_check=editorial_inbox.graphic_account_allows)

    def test_report_indexes_history_once_and_avoids_duplicate_analyze_post(self):
        class CountingIndex(list):
            def __init__(self, items):
                super().__init__(items)
                self.iterations = 0

            def __iter__(self):
                self.iterations += 1
                return super().__iter__()

        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            plan = batch()
            account = daily.ACCOUNTS[0]
            selected_platforms = ("wechat_article", "zhihu", "juejin", "toutiao")
            rows_by_platform = {}
            for plat in selected_platforms:
                row = next(r for r in plan["targets"] if r["platform"] == plat and r["account"] == account)
                row.update(project=f"projects/_local/{plat}", content_id=f"cur-{plat}")
                rows_by_platform[plat] = row
                operations.backfill.record_backfill({
                    "platform": plat,
                    "content_id": row["content_id"],
                    "account_handle": row["platform_account"],
                    "post_url": URLS[plat].replace("99", "501"),
                    "confirmed_by": "Operator",
                    "published_at": PUBLISHED,
                }, root / row["project"] / "receipts/publish_backfill", now=learning._date(STAMP))

            raw_index = []
            # 1) wechat_article matches via legacy "gzh" alias in index
            gzh_row = post("wechat_article", account, "cur-wechat_article", 501) | {"platform": "gzh"}
            raw_index.append(gzh_row)
            # 2) zhihu matches directly in index
            zhihu_row = post("zhihu", account, "cur-zhihu", 501)
            raw_index.append(zhihu_row)
            # 3) juejin has a conflicting URL in index vs backfill receipt
            juejin_conflict = post("juejin", account, "cur-juejin", 999)
            raw_index.append(juejin_conflict)
            # 4) toutiao is receipt-only (absent from index) -> PUBLISHED_RECEIPT_RECORDED

            # Multi-row historical index + rejected draft rows
            for idx in range(30):
                plat = selected_platforms[idx % len(selected_platforms)]
                raw_index.append(post(plat, account, f"hist-{idx}", 1000 + idx))
            raw_index.append(post("zhihu", account, "draft-ignored", 2000) | {"publish_status": "draft"})

            metrics = [
                snapshot(gzh_row | {"platform": "wechat_article"}),
                snapshot(zhihu_row),
            ]
            counting_index = CountingIndex(raw_index)

            with patch.object(operations, "analyze_post", wraps=operations.analyze_post) as spy_analyze:
                result = operations.report(plan, counting_index, metrics, [], STAMP, root=root)

            targets = {(t["platform"], t["account"]): t for t in result["targets"]}
            self.assertEqual(targets["wechat_article", account]["publication_status"], "PUBLISHED_INDEX_RECORDED")
            self.assertEqual(
                targets["wechat_article", account]["metric_windows"]["T+24H"],
                "ORGANIC_OBSERVATION_RECORDED",
            )
            self.assertIsNotNone(targets["wechat_article", account]["metrics_review_input"])
            self.assertEqual(targets["zhihu", account]["publication_status"], "PUBLISHED_INDEX_RECORDED")
            self.assertEqual(targets["juejin", account]["publication_status"], "PUBLICATION_RECONCILIATION_REQUIRED")
            self.assertEqual(targets["juejin", account]["workflow"]["stage"], "RECONCILE_PUBLICATION")
            self.assertEqual(targets["toutiao", account]["publication_status"], "PUBLISHED_RECEIPT_RECORDED")
            self.assertEqual(set(targets["toutiao", account]["metric_windows"]), set(learning.WINDOW_HOURS))

            # Efficiency invariants: O(R + I) index scan (no per-target index scan)
            # and single analyze_post() call per valid post (30 historical + 2 matched + 1 conflict + 1 receipt-only = 34).
            self.assertLessEqual(
                counting_index.iterations,
                2,
                f"expected at most 2 passes over index, got {counting_index.iterations}",
            )
            self.assertEqual(
                spy_analyze.call_count,
                34,
                f"expected analyze_post once per valid post (34), got {spy_analyze.call_count}",
            )


if __name__ == "__main__":
    unittest.main()
