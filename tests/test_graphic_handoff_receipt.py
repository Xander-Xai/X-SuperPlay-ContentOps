"""Offline target/copy/actual rendition checks. No platform calls."""
import json

import pytest

from contentops.platforms import graphic_handoff as handoff


@pytest.mark.parametrize("platform", ["wechat_article", "x", "zhihu", "csdn", "juejin", "toutiao", "weibo"])
def test_inspect_actual_bytes_and_receipt_for_each_target(tmp_path, platform):
    row = {"platform": platform, "content_id": "daily-01", "account": "editor"}
    rend = tmp_path / "article.html"
    rend.write_text("Rendition A", encoding="utf-8")
    upstream = {"ok": True, "copy_review": {"copy_sha256": "copy-a"}}
    p = tmp_path / handoff.receipt_ref(platform, "daily-01")
    p.parent.mkdir(parents=True, exist_ok=True)
    receipt = {"schema": "contentops.%s-deliver/v1" % ("gzh" if platform == "wechat_article" else platform),
               "platform": platform, "account_slug": "editor", "status": "DRY_RUN_READY",
               "published": False, **handoff.binding(tmp_path, row, upstream, rend)}
    if platform == "x":
        receipt.update(executed=True, verdict="READY", handoff_ready=True, status="READY")
    def check(data, version="copy-a"):
        p.write_text(json.dumps(data), encoding="utf-8")
        return handoff.inspect(tmp_path, row, version)
    assert check(receipt)["handoff_kind"] == ("MANUAL_PACKAGE" if platform == "x" else "LOCAL_PREVIEW")
    for field, val in [("status", "UNKNOWN"), ("platform", "another"), ("content_id", "old"),
                       ("published", True), ("schema", "legacy"), ("account_slug", "wrong")]:
        assert check({**receipt, field: val})["stage"] == "RECONCILE_DELIVERY"
    assert check(receipt, "copy-b")["stage"] == "RECONCILE_DELIVERY"
    if platform != "x":
        key = "readback_check" if platform == "zhihu" else "readback"
        draft = dict(receipt, status="DRAFT_CREATED" if platform == "wechat_article" else "DRAFT_VERIFIED")
        assert check(draft)["stage"] == "RECONCILE_DELIVERY"
        assert check({**draft, key: {"ok": True}})["handoff_kind"] == "DRAFT_READBACK"
    rend.write_text("Rendition B", encoding="utf-8")
    assert check(receipt)["reasons"] == ["RENDITION_MISSING_OR_CHANGED"]


def test_metrics_amendment_requires_new_review():
    import graphic_operations as ops
    row = {"platform": "csdn", "account": "editor", "content_id": "daily-01"}
    url = "https://example.org/test"
    observation = {"platform": "csdn", "account_alias": "editor", "content_id": "daily-01",
                   "post_url": url, "views_or_reads": "100"}
    prev = ops.metric_evidence_sha(row, url, [observation])
    changed = ops.metric_evidence_sha(row, url, [dict(observation, views_or_reads="10000")])
    assert prev and changed and prev != changed
    assert ops.metric_evidence_sha(row, url, [{**observation, "post_url": "other"}]) == ""
    windows = {name: "OBSERVATION_ONLY" for name in ops.learning.WINDOW_HOURS}
    row["metrics_review"] = {"post_url": url, "reviewer": "fixture", "windows": windows, "evidence_sha256": prev}
    def stage(sha):
        return ops.target_workflow(None, row, "PUBLISHED_INDEX_RECORDED", windows, url, metrics_sha=sha)["stage"]
    assert stage(prev) == "REVIEWED"
    assert stage(changed) == "AWAITING_METRICS_REVIEW"


def test_body_only_local_image_change_invalidates_handoff(tmp_path):
    pic = tmp_path / "figure.png"
    pic.write_bytes(b"first fixture")
    (tmp_path / "article.md").write_text("![real](figure.png) and `![demo](missing.png)`", encoding="utf-8")
    page = tmp_path / "preview.html"
    page.write_text("Rendered article", encoding="utf-8")
    row = {"platform": "csdn", "content_id": "daily", "account": "editor"}
    scope = handoff.binding(tmp_path, row, {"ok": True, "copy_review": {"copy_sha256": "a"}}, page)
    receipt = {"schema": "contentops.csdn-deliver/v1", "platform": "csdn", "account_slug": "editor",
               "status": "DRY_RUN_READY", "published": False, **scope}
    (tmp_path / handoff.receipt_ref("csdn")).write_text(json.dumps(receipt), encoding="utf-8")
    assert handoff.inspect(tmp_path, row, "a")["handoff_kind"] == "LOCAL_PREVIEW"
    pic.write_bytes(b"replacement fixture")
    assert handoff.inspect(tmp_path, row, "a")["reasons"] == ["RENDITION_MISSING_OR_CHANGED"]
