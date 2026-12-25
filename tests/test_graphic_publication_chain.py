"""Offline acceptance using real current native artifacts and synthetic operator data.

No network, actual account, publishing, or actual performance evidence.
"""
from datetime import datetime, timedelta, timezone
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import pytest

from test_batch_authority import current
import graphic_daily as daily
import graphic_operations as operations
import platform_learning_loop as learning


ROOT = Path(__file__).resolve().parents[1]


def write_json(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def cli(script, *args):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / script), *map(str, args)],
                          cwd=ROOT, text=True, encoding="utf-8", errors="replace",
                          capture_output=True, timeout=45)


def selected(manifest, meta):
    return next(row for row in manifest["targets"] if row["content_id"] == meta["content_id"])


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_named_handoff_and_ops_use_the_same_receipt(current):
    batch, project, manifest, meta, _ = current
    row = selected(manifest, meta)
    mpath = batch / "daily-manifest.json"
    receipt_path = daily.delivery_receipt_path(project, row)
    current_receipt = load(receipt_path)
    original_review = row.pop("handoff_review")
    write_json(mpath, manifest)
    def workflow():
        plan = daily.plan(ROOT, load(mpath))
        out = operations.report(plan, [], [], [], datetime.now(timezone.utc).isoformat(), root=ROOT)
        return selected(out, meta)["workflow"]["stage"]
    assert workflow() == "CONFIRM_HANDOFF_VERSION"
    for changed in (
        {**current_receipt, "content_id": "wrong-content"},
        {**current_receipt, "status": "BLOCKED"},
        {**current_receipt, "schema": "unrelated-schema"},
        {**current_receipt, "visual_binding": None},
    ):
        write_json(receipt_path, changed)
        response = cli("graphic_daily.py", "handoff-review", "--manifest", mpath,
                       "--platform", "csdn", "--account", row["account"], "--reviewer", "Fixture Human", "--confirm")
        assert response.returncode == 4, response.stdout + response.stderr
        assert "handoff_review" not in selected(load(mpath), meta)
        assert workflow() in {"AWAITING_DELIVERY", "RECONCILE_DELIVERY"}
    write_json(receipt_path, current_receipt)
    response = cli("graphic_daily.py", "handoff-review", "--manifest", mpath,
                   "--platform", "csdn", "--account", row["account"], "--reviewer", "Fixture Human", "--confirm")
    assert response.returncode == 0, response.stdout + response.stderr
    assert workflow() == "AWAITING_PLATFORM_HANDOFF"
    edited = load(mpath)
    selected(edited, meta)["platform_account"] = "different-handle"
    write_json(mpath, edited)
    assert workflow() == "CONFIRM_HANDOFF_VERSION"


def write_csv(path, columns, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def test_manual_publication_and_metrics_review_revoke_on_data_change(current):
    batch, project, manifest, meta, _ = current
    row = selected(manifest, meta)
    mpath = batch / "daily-manifest.json"
    # Historical synthetic dates only; do not recast test artifacts as real use.
    now = datetime.now(timezone.utc).replace(microsecond=0)
    published = now - timedelta(days=8)
    row["handoff_review"]["reviewed_at"] = (published - timedelta(hours=1)).isoformat()
    write_json(mpath, manifest)
    artifact = next(iter(row["handoff_review"]["visual_binding"]["rendition_sha256"].values()))
    url = "https://blog.csdn.net/fixture-csdn/article/details/123456789"
    account, ident = row["account"], row["content_id"]
    args = ["--record", "--project", project, "--platform", "csdn", "--id", ident,
            "--url", url, "--account-handle", row["platform_account"], "--confirmed-by", "Fixture Human",
            "--published-at", published.isoformat()]
    out = cli("publish_backfill.py", *args)
    assert out.returncode != 0 and "PUBLISHED_ARTIFACT_MUST_MATCH_REVIEWED_RENDITION" in out.stderr
    out = cli("publish_backfill.py", *args, "--manifest", mpath, "--artifact-sha256", "0"*64)
    assert out.returncode != 0 and "PUBLISHED_ARTIFACT_MUST_MATCH_REVIEWED_RENDITION" in out.stderr
    receipt_path = project / "receipts/publish_backfill" / f"backfill-csdn-{ident}.json"
    assert not receipt_path.exists()
    out = cli("publish_backfill.py", *args, "--manifest", mpath, "--artifact-sha256", artifact)
    assert out.returncode == 0, out.stdout + out.stderr
    doc = load(receipt_path)
    assert doc["status"] == "PUBLISHED_RECORDED"
    assert doc["graphic_handoff"]["artifact_sha256"] == artifact
    assert doc["graphic_handoff"]["platform_verification"] == "HUMAN_REPORTED_ONLY"
    assert not doc.get("readback")
    now = datetime.now(timezone.utc).replace(microsecond=0)
    ix = dict.fromkeys(learning.INDEX_COLUMNS, "") | {
        "platform": "csdn", "account_alias": account, "content_id": ident,
        "content_format": "article", "topic_cluster": "fixture",
        "post_url": url, "published_at": published.isoformat(), "publish_status": "reported_published"}
    snapshots = []
    for win, hours in (("T+24H", 24), ("T+72H", 72), ("T+7D", 168)):
        snapshots.append(dict.fromkeys(learning.SNAPSHOT_COLUMNS, "") | {
            **{key: ix[key] for key in ("platform", "account_alias", "content_id", "content_format", "post_url", "published_at")},
            "window": win, "observed_at": (published + timedelta(hours=hours)).isoformat(),
            "metric_definition_version": "fixture-native-v1", "metric_source": "native_export",
            "data_access": "available", "organic_paid": "organic", "denominator_available": "true",
            "views_or_reads": "100", "saves": "3"})
    with tempfile.TemporaryDirectory(prefix="graphic-op-fixture-", dir=ROOT / ".local") as data:
        data = Path(data)
        write_csv(data / "content-index.csv", learning.INDEX_COLUMNS, [ix])
        write_csv(data / "metric-snapshots.csv", learning.SNAPSHOT_COLUMNS, snapshots)
        plan = daily.plan(ROOT, load(mpath))
        def target():
            report = operations.load_report(daily.plan(ROOT, load(mpath)), data, None,
                                            now.isoformat(), root=ROOT)
            return selected(report, meta)
        state = target()
        assert state["workflow"]["stage"] == "AWAITING_METRICS_REVIEW", state
        assert state["publication_evidence"]["version_scope"] == "HUMAN_REPORTED_REVIEWED_RENDITION"
        windows = state["metric_windows"]
        review_args = ["metrics-review", "--manifest", mpath, "--platform", "csdn", "--account", account,
                       "--post-url", url, "--reviewer", "Fixture Human", "--data-dir", data,
                       "--as-of", now.isoformat(), "--confirm"]
        result = cli("graphic_daily.py", *review_args, "--windows-json", json.dumps({**windows, "T+7D":"DATA_UNAVAILABLE"}))
        assert result.returncode == 4, result.stdout + result.stderr
        result = cli("graphic_daily.py", *review_args, "--windows-json", json.dumps(windows))
        assert result.returncode == 0, result.stdout + result.stderr
        assert target()["workflow"]["stage"] == "REVIEWED"
        before = target()["metrics_review_evidence"]["observations_sha256"]
        # Same availability/state labels, materially different KPI data.
        snapshots[0]["views_or_reads"] = "10000"
        write_csv(data / "metric-snapshots.csv", learning.SNAPSHOT_COLUMNS, snapshots)
        assert target()["workflow"]["stage"] == "AWAITING_METRICS_REVIEW"
        assert target()["metrics_review_evidence"]["observations_sha256"] != before
        # Unknown is not zero; record missing reason or it cannot be reviewed.
        snapshots[0]["data_access"] = "unavailable"
        snapshots[0]["views_or_reads"] = "UNKNOWN"
        snapshots[0]["saves"] = ""
        write_csv(data / "metric-snapshots.csv", learning.SNAPSHOT_COLUMNS, snapshots)
        assert target()["workflow"]["stage"] == "METRIC_EVIDENCE_RECONCILIATION_REQUIRED"
        snapshots[0]["missing_reason"] = "fixture data not supplied"
        write_csv(data / "metric-snapshots.csv", learning.SNAPSHOT_COLUMNS, snapshots)
        assert target()["workflow"]["stage"] == "AWAITING_METRICS_REVIEW"
        assert target()["metric_windows"]["T+24H"] == "DATA_UNAVAILABLE"
        # A local index alone or mutated publication receipt isn't a current publication claim.
        receipt_path.unlink()
        assert target()["workflow"]["stage"] == "RECONCILE_PUBLICATION"
        doc["published_version"]["artifact_sha256"] = "0"*64
        write_json(receipt_path, doc)
        assert target()["workflow"]["stage"] == "RECONCILE_PUBLICATION"



def test_standalone_x_native_package_does_not_require_fake_manifest():
    from test_x_post import _project, _mutated
    with tempfile.TemporaryDirectory(prefix="standalone-x-fixture-") as tmp:
        project = _project(tmp, image=False)
        ident = "fixture-text"
        post = _mutated(post_format="text", image=None, image_brief="", image_status="missing",
                        alt_text="", content_id=ident, language="zh", platform="x",
                        visual_evidence_required=True,
                        post_copy={"parts": ["这里的例子只是验证文本交付，不代表真实账号发表。"]})
        path = project / "posts" / f"{ident}.json"
        write_json(path, post)
        args = [project, "--mark-published", "--id", ident, "--reviewer", "Fixture Human",
                "--url", "https://x.com/XanderShi_/status/123456789", "--json"]
        out = cli("x_post.py", *args)
        assert out.returncode != 0 and "CURRENT_NATIVE_MANUAL_PACKAGE_REQUIRED" in out.stdout + out.stderr
        out = cli("x_post.py", project, "--package", "--id", ident, "--json")
        assert out.returncode == 0, out.stdout + out.stderr
        package_path = project / "receipts" / f"x-package-{ident}.json"
        package = load(package_path)
        assert package["semantic_sha256"]
        changed = load(package_path)
        changed["copy"]["parts"][0]["text"] = "wrong body"
        write_json(package_path, changed)
        out = cli("x_post.py", *args)
        assert out.returncode != 0 and "CURRENT_NATIVE_MANUAL_PACKAGE_STALE" in out.stdout + out.stderr
        assert load(path)["status"] == "draft"
        write_json(package_path, package)
        out = cli("x_post.py", *args)
        assert out.returncode == 0, out.stdout + out.stderr
        receipt = load(project / "receipts" / f"x-publish-{ident}.json")
        assert receipt["native_publication_binding"]["platform_verification"] == "HUMAN_REPORTED_ONLY"
        assert receipt["published_version"]["artifact_sha256"] == receipt["native_publication_binding"]["receipt_sha256"]
        assert not (project / "daily-manifest.json").exists()



def test_explicit_selection_does_not_silently_drop_requested_platform(current):
    batch, project, manifest, meta, _ = current
    row = selected(manifest, meta)
    mpath = batch / "daily-manifest.json"
    manifest["selection_mode"] = "EXPLICIT"
    skipped = {"platform": "x", "account": row["account"], "platform_account": "",
               "content_id": "old-unselected", "project": "../../outside-repository",
               "skip_reason": "fixture skipped target"}
    manifest["targets"] = [row, skipped]
    manifest["editorial"] = {row["account"]: manifest["editorial"][row["account"]]}
    write_json(mpath, manifest)
    plan = daily.plan(ROOT, manifest)
    assert len(plan["targets"]) == 2 and len(plan["not_selected_targets"]) == 12
    assert not plan["targets"][1]["blockers"]
    report = operations.report(plan, [], [], [], datetime.now(timezone.utc).isoformat(), root=ROOT)
    assert len(report["targets"]) == 2 and len(report["not_selected_targets"]) == 12
    assert report["targets"][1]["workflow"]["stage"] == "SKIPPED"
    studio = cli("graphic_studio.py", "status", "--project", project, "--json")
    assert studio.returncode == 0, studio.stdout + studio.stderr
    assert json.loads(studio.stdout)["next_action"]["action"] != "repair_native_manifest"
    result = cli("batch_deliver.py", "--manifest", mpath, "--account", row["account"],
                 "--platforms", "csdn,juejin")
    assert result.returncode == 2 and "PLATFORM_NOT_SELECTED_IN_MANIFEST" in result.stdout
    result = cli("batch_deliver.py", "--manifest", mpath, "--account", row["account"], "--platforms", "x")
    result_doc = json.loads(result.stdout)
    assert result.returncode == 2 and result_doc["status"] == "NO_ACTIVE_TARGETS"
    assert result_doc["skipped"] == 1 and result_doc["failed"] == 0
    assert result_doc["bridge_sessions_opened"] == 0 and result_doc["results"][0]["project"] == ""
