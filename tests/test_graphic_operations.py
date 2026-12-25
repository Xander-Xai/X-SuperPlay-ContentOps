import json
import sys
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
                "content_id": "x-test", "status": "published", "status_url": URLS["x"],
            }), encoding="utf-8")
            with patch.object(operations.x_account, "account_for", return_value={
                "slug": row["account"], "publication": {"handle": "review_test"},
            }):
                result = operations.report(plan, [], [], [], STAMP, root=root)
            target = next(t for t in result["targets"] if t["content_id"] == "x-test")
            self.assertEqual(target["publication_status"], "PUBLISHED_RECEIPT_RECORDED")
            self.assertEqual(target["workflow"]["stage"], "AWAITING_PUBLISHED_AT")
            self.assertEqual(target["metric_windows"], {})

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
            with patch.object(ops_brief, "ROOT", root), patch.object(daily, "plan", return_value=plan):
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
            self.assertEqual(windows, {"T+24H": "ORGANIC_OBSERVATION_RECORDED", "T+72H": "NOT_DUE", "T+7D": "NOT_DUE"})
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

    def test_weibo_comment_source_accepts_public_id_query_only(self):
        row = {"account": daily.ACCOUNTS[0], "platform": "weibo", "topic": "agent", "reviewer": "fixture",
               "source_url": URLS["weibo"], "observed_at": STAMP, "observation": "example", "category": "question"}
        row["feedback_id"] = editorial_inbox.identity(row)
        editorial_inbox.validate(row, account_check=editorial_inbox.graphic_account_allows)
        row["source_url"] += "&private=fixture"
        row["feedback_id"] = editorial_inbox.identity(row)
        with self.assertRaisesRegex(ValueError, "without query"):
            editorial_inbox.validate(row, account_check=editorial_inbox.graphic_account_allows)


if __name__ == "__main__":
    unittest.main()
