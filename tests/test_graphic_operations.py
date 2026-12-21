import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import graphic_daily as daily
import graphic_operations as operations
import platform_learning_loop as learning
import editorial_inbox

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
    def test_draft_receipt_never_establishes_publication(self):
        plan = batch()
        for target in plan["targets"]:
            target.update(status="DRAFT_VERIFIED", content_id="draft", media_id="fixture")
        result = operations.report(plan, [], [], [], STAMP)
        self.assertEqual(result["coverage"]["publication"], {"AWAITING_PUBLICATION_RECORD": 14})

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
