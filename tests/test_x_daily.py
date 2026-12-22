"""The X daily-ops service: the day's state, one next action, and honest gates.

These tests drive the composition layer over a temporary repository and assert
the properties that matter operationally: a READY draft is reported as READY and
packages to AWAITING_MANUAL_PUBLISH; a row that claims publication without a URL
becomes the next action; an owed metric window is named, and a blank metric is
never turned into zero; nothing here publishes or calls the API.

Run: python tests/test_x_daily.py
"""

from __future__ import annotations

import csv
import json
import shutil
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts", ROOT / "tests"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.publish import AWAITING, metric_windows, x_tables  # noqa: E402
from contentops.workflow import x_daily  # noqa: E402

#: The canonical valid record and its project live in the gate's own suite; reuse
#: them so "READY" means exactly what the gate means by it.
from test_x_post import _post, _project  # noqa: E402

ACCOUNT = ROOT / "config" / "accounts" / "x-superplay-english.json"


def _repo(tmp: str) -> Path:
    repo = Path(tmp) / "repo"
    (repo / "config" / "accounts").mkdir(parents=True)
    shutil.copyfile(ACCOUNT, repo / "config" / "accounts" / "x-superplay-english.json")
    (repo / "scripts").mkdir()
    gate = ROOT / "scripts" / "x_post.py"
    shutil.copyfile(gate, repo / "scripts" / "x_post.py")
    publisher = repo / "src" / "contentops" / "publish" / "publisher.py"
    publisher.parent.mkdir(parents=True)
    publisher.write_text("# presence marker for x_runtime.verify\n", encoding="utf-8")
    (repo / "projects").mkdir()
    project = _project(str(repo / "projects"))
    _write_posts_csv(project, [])
    _write_snapshots_csv(project)
    return repo


def _write_posts_csv(project: Path, rows: List[Dict[str, str]]) -> None:
    path = project / "templates" / "posts.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(x_tables.POSTS_COLUMNS))
        writer.writeheader()
        for row in rows:
            writer.writerow({column: row.get(column, "") for column in x_tables.POSTS_COLUMNS})


def _write_snapshots_csv(project: Path) -> None:
    path = project / "templates" / "x-metric-snapshots.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(",".join(x_tables.METRIC_COLUMNS) + "\n", encoding="utf-8")


def _write_post(project: Path, post: Dict[str, Any]) -> Path:
    path = project / "posts" / f"{post['content_id']}.json"
    path.write_text(json.dumps(post), encoding="utf-8")
    return path


def _raises(code: str, fn) -> None:
    try:
        fn()
    except x_daily.XDailyError as exc:
        assert exc.code == code, f"expected {code}, got {exc.code}: {exc.detail}"
        return
    raise AssertionError(f"expected XDailyError {code}")


def test_status_reports_a_ready_draft_and_packages_it():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = repo / "projects" / "x-growth-en"
        _write_post(project, _post())
        state = x_daily.today_status(repo, project)
        assert state["schema"] == x_daily.DAILY_SCHEMA
        assert state["workspace"]["state"] == "VERIFIED", state["workspace"]
        assert state["drafts"]["READY"] == ["20261030-001"], state["drafts"]
        assert state["publish_authorized"] is False
        assert state["api_used"] is False
        assert state["next_action"]["action"] == "package_post"

        review = x_daily.review_post(repo, project, "20261030-001")
        assert review["verdict"] == "READY", review["issues"]
        assert review["issues"] == []

        package = x_daily.package_post(repo, project, "20261030-001")
        assert package["status"] == AWAITING
        assert package["publish_authorized"] is False
        assert package["package"]["status"] == AWAITING


def test_a_reported_publication_without_a_url_is_the_next_action():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = repo / "projects" / "x-growth-en"
        _write_posts_csv(project, [{
            "content_id": "20261026-001",
            "status": x_tables.PENDING_STATUS,
            "x_post_url": "",
        }])
        state = x_daily.today_status(repo, project)
        assert [item["content_id"] for item in state["pending_publish_url"]] == [
            "20261026-001"]
        assert state["pending_publish_url"][0]["reason"] == "REPORTED_PUBLISHED_URL_PENDING"
        assert state["next_action"]["action"] == "record_publish"
        assert state["next_action"]["content_id"] == "20261026-001"


def test_package_refuses_a_blocked_record_without_claiming_success():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = repo / "projects" / "x-growth-en"
        blocked = _post()
        blocked["review"]["score"] = 23
        _write_post(project, blocked)
        state = x_daily.today_status(repo, project)
        assert state["drafts"].get("READY") is None, state["drafts"]
        _raises("PACKAGE_BLOCKED",
                lambda: x_daily.package_post(repo, project, "20261030-001"))


def test_a_due_metric_window_is_named_and_blank_is_not_zero():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = repo / "projects" / "x-growth-en"
        _write_posts_csv(project, [{
            "content_id": "20261001-001",
            "status": "published",
            "x_post_url": "https://x.com/XanderShi_/status/1234567890",
            "post_published_at": "2026-10-01T00:00:00Z",
        }])
        state = x_daily.today_status(repo, project)
        due = {(item["content_id"], item["window"])
               for item in state["metrics"]["due_missing"]}
        assert ("20261001-001", "T+24H") in due, state["metrics"]
        assert state["next_action"]["action"] == "ingest_metrics"

        _raises("METRIC_MISSING_REASON_REQUIRED",
                lambda: x_daily.ingest_metrics(
                    repo, project, "20261001-001", {"impressions": None},
                    age_window="T+24H", metric_source="x_analytics"))
        _raises("METRIC_NOT_OBSERVED",
                lambda: x_daily.ingest_metrics(
                    repo, project, "20261001-001", {"impressions": -1},
                    age_window="T+24H", metric_source="x_analytics"))
        _raises("AGE_WINDOW_INVALID",
                lambda: x_daily.ingest_metrics(
                    repo, project, "20261001-001", {"impressions": 10},
                    age_window="T+48H", metric_source="x_analytics"))

        result = x_daily.ingest_metrics(
            repo, project, "20261001-001", {"impressions": 0},
            age_window="T+24H", metric_source="x_analytics",
            observed_at="2026-10-02T01:00:00Z")
        assert result["age_window"] == "T+24H"
        rows = metric_windows.read_snapshots_csv(
            project / "templates" / "x-metric-snapshots.csv")
        written = [row for row in rows if row["content_id"] == "20261001-001"]
        assert len(written) == 1
        assert written[0]["impressions"] == "0"

        after = x_daily.today_status(repo, project)
        observed = after["metrics"]["audits"][0]["windows"]["T+24H"]["status"]
        assert observed == metric_windows.OBSERVED, after["metrics"]


def test_record_publish_refuses_a_non_status_url_before_any_side_effect():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = repo / "projects" / "x-growth-en"
        _write_post(project, _post())
        _raises("STATUS_URL_INVALID",
                lambda: x_daily.record_publish(
                    repo, project, "20261030-001", "https://example.com/status/1"))


def test_an_account_without_the_x_schema_is_refused():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = repo / "projects" / "x-growth-en"
        dna = json.loads(ACCOUNT.read_text(encoding="utf-8"))
        dna["schema"] = "contentops.account-dna/v2"
        (repo / "config" / "accounts" / "x-superplay-english.json").write_text(
            json.dumps(dna), encoding="utf-8")
        _raises("ACCOUNT_NOT_X", lambda: x_daily.today_status(repo, project))


def _codes(items: List[Dict[str, Any]]) -> set:
    return {str(item.get("code")) for item in items}


def _fixture_adapter():
    """The offline hotspot fixture, with NOW-relative times made real."""
    from contentops.hotspots.adapters import FixtureAdapter
    payload = json.loads(
        (ROOT / "tests" / "fixtures" / "hotspots" / "sample-pool.json")
        .read_text(encoding="utf-8"))
    resolved: Dict[str, List[Dict[str, Any]]] = {}
    now = datetime.now(timezone.utc)
    for source_id, rows in payload.items():
        items: List[Dict[str, Any]] = []
        for row in rows:
            entry = dict(row)
            stamp = entry.get("published_at")
            if isinstance(stamp, str) and stamp.startswith("NOW"):
                hours = float(stamp[3:].rstrip("h"))
                entry["published_at"] = (now + timedelta(hours=hours)).replace(
                    microsecond=0).isoformat().replace("+00:00", "Z")
            items.append(entry)
        resolved[source_id] = items
    return FixtureAdapter(resolved)


# ------------------------------------------------- AC-M1-01: today's state


def test_status_reports_queue_and_missing_inputs_honestly():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = repo / "projects" / "x-growth-en"
        _write_post(project, _post())
        state = x_daily.today_status(repo, project)

        queue = state["queue"]
        assert queue["ready_to_package"] == ["20261030-001"], queue
        assert queue["pending_drafts"] == [], queue
        assert queue["pending_publish_urls"] == [], queue
        assert queue["pending_metrics"] == [], queue
        assert queue["candidates"] == 0, queue
        assert state["candidates"]["count"] == 0, state["candidates"]
        assert state["candidates"]["domains"] == [], state["candidates"]
        assert state["data_source"]["kind"] == "public_template", state
        assert state["data_source"]["is_real_operating_queue"] is False, state
        assert state["project"] == "projects/x-growth-en", state

        missing = _codes(state["missing_inputs"])
        assert "ACCOUNT_HANDLE_UNCONFIRMED" not in missing, state["missing_inputs"]
        assert "EDITORIAL_WORKSPACE_NOT_CONFIGURED" in missing, state["missing_inputs"]
        assert "POSTS_CSV_MISSING" not in missing, state["missing_inputs"]

        # Negative: a genuinely absent input is named, not hidden.
        (project / "templates" / "posts.csv").unlink()
        after = x_daily.today_status(repo, project)
        assert "POSTS_CSV_MISSING" in _codes(after["missing_inputs"])


def test_external_empty_fixture_is_not_a_real_operating_queue_and_path_is_hidden():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = _project(str(Path(tmp) / "outside"))
        _write_posts_csv(project, [])
        _write_snapshots_csv(project)
        state = x_daily.today_status(repo, project)

        assert state["data_source"]["kind"] == "private_fixture", state
        assert state["data_source"]["is_real_operating_queue"] is False, state
        assert state["project"] == "<PRIVATE_ROOT>/x-growth-en", state
        # No response field may carry the real host-local operating path.
        assert str(project) not in json.dumps(state, ensure_ascii=False), state
        assert str(Path(tmp) / "outside") not in json.dumps(state, ensure_ascii=False), state


def test_external_project_with_synthetic_records_is_not_marked_real_and_path_is_hidden():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = _project(str(Path(tmp) / "outside"))
        _write_posts_csv(project, [{
            "content_id": "20261030-001", "mode": "workflow_artifact",
            "status": "draft", "x_post_url": "", "account_handle": ""}])
        _write_snapshots_csv(project)
        _write_post(project, _post())
        state = x_daily.today_status(repo, project)

        # Synthetic records in an external fixture are not a real operating queue.
        assert state["data_source"]["kind"] == "private_fixture", state
        assert state["data_source"]["is_real_operating_queue"] is False, state
        assert state["project"] == "<PRIVATE_ROOT>/x-growth-en", state
        assert str(project) not in json.dumps(state, ensure_ascii=False), state
        assert str(Path(tmp) / "outside") not in json.dumps(state, ensure_ascii=False), state


def test_external_project_with_confirmed_account_config_and_unrelated_csv_is_not_a_private_ledger():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        account_path = repo / "config" / "accounts" / "x-superplay-english.json"
        account = json.loads(account_path.read_text(encoding="utf-8"))
        account["publication"]["handle"] = "me"
        account["publication"]["handle_status"] = "CONFIRMED"
        account_path.write_text(json.dumps(account), encoding="utf-8")
        project = _project(str(Path(tmp) / "outside"))
        _write_posts_csv(project, [{
            "content_id": "20261030-001", "mode": "workflow_artifact",
            "status": "draft", "x_post_url": "", "account_handle": ""}])
        _write_snapshots_csv(project)
        (project / "templates" / "unrelated.csv").write_text(
            "foo,bar\n1,2\n", encoding="utf-8")
        state = x_daily.today_status(repo, project)

        # A confirmed account identity does not prove this directory is its queue.
        assert state["data_source"]["kind"] == "private_fixture", state
        assert state["data_source"]["is_real_operating_queue"] is False, state
        assert state["project"] == "<PRIVATE_ROOT>/x-growth-en", state
        assert str(project) not in json.dumps(state, ensure_ascii=False), state
        assert str(Path(tmp) / "outside") not in json.dumps(state, ensure_ascii=False), state


def test_external_project_with_confirmed_account_config_and_directory_record_is_a_private_ledger():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        account_path = repo / "config" / "accounts" / "x-superplay-english.json"
        account = json.loads(account_path.read_text(encoding="utf-8"))
        account["publication"]["handle"] = "me"
        account["publication"]["handle_status"] = "CONFIRMED"
        account_path.write_text(json.dumps(account), encoding="utf-8")
        project = _project(str(Path(tmp) / "outside"))
        url = "https://x.com/me/status/1234567890"
        post = _post()
        post.update(status="published", status_url=url)
        _write_post(project, post)
        _write_posts_csv(project, [{
            "content_id": post["content_id"], "mode": post["mode"],
            "status": "published", "x_post_url": url, "account_handle": "me"}])
        _write_snapshots_csv(project)
        state = x_daily.today_status(repo, project)

        assert state["data_source"]["kind"] == "private_ledger", state
        assert state["data_source"]["is_real_operating_queue"] is True, state
        assert state["data_source"]["basis"] == "account_dna_confirmed_handle", state
        assert state["project"] == "<PRIVATE_ROOT>/x-growth-en", state
        assert str(project) not in json.dumps(state, ensure_ascii=False), state
        assert str(Path(tmp) / "outside") not in json.dumps(state, ensure_ascii=False), state


def test_external_project_with_verified_publication_receipt_is_a_private_ledger():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = _project(str(Path(tmp) / "outside"))
        url = "https://x.com/XanderShi_/status/1234567890"
        post = _post()
        post.update(status="published", status_url=url)
        _write_post(project, post)
        _write_posts_csv(project, [{
            "content_id": post["content_id"], "mode": post["mode"],
            "status": "published", "x_post_url": url, "account_handle": "XanderShi_"}])
        _write_snapshots_csv(project)
        receipts = project / "receipts"
        receipts.mkdir(exist_ok=True)
        (receipts / ("x-publish-" + post["content_id"] + ".json")).write_text(json.dumps({
            "schema": "contentops.x-post-gate/v1", "action": "mark-published",
            "content_id": post["content_id"], "status_url": url, "handle": "XanderShi_",
            "handle_status": "CONFIRMED_BY_STATUS_URL"}), encoding="utf-8")
        state = x_daily.today_status(repo, project)

        assert state["data_source"]["kind"] == "private_ledger", state
        assert state["data_source"]["is_real_operating_queue"] is True, state
        assert state["data_source"]["basis"] == "verified_publication_receipt", state
        assert state["project"] == "<PRIVATE_ROOT>/x-growth-en", state
        assert str(project) not in json.dumps(state, ensure_ascii=False), state
        assert str(Path(tmp) / "outside") not in json.dumps(state, ensure_ascii=False), state


def test_discovery_workspace_outside_repo_is_redacted():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = repo / "projects" / "x-growth-en"
        sys.path.insert(0, str(ROOT / "scripts"))
        import editorial_ops as ops
        workspace = ops.init(Path(tmp) / "external-editorial")
        result = x_daily._discovery(repo, workspace, project=project)
        assert result.get("workspace") == "<PRIVATE_ROOT>/editorial-ops", result
        assert str(workspace) not in json.dumps(result, ensure_ascii=False), result

        missing = x_daily._discovery(repo, Path(tmp) / "missing-editorial", project=project)
        detail = next(item["detail"] for item in missing["missing_inputs"]
                      if item["code"] == "EDITORIAL_WORKSPACE_MISSING")
        assert detail == "<PRIVATE_ROOT>/editorial-ops", missing
        assert str(Path(tmp) / "missing-editorial") not in json.dumps(missing, ensure_ascii=False)


def test_external_review_and_metric_outputs_do_not_expose_private_paths():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = _project(str(Path(tmp) / "outside"))
        _write_posts_csv(project, [])
        _write_snapshots_csv(project)
        _write_post(project, _post())
        review = x_daily.review_post(repo, project, "20261030-001")
        assert review["project"] == "<PRIVATE_ROOT>/x-growth-en", review
        assert str(project) not in json.dumps(review, ensure_ascii=False), review
        _raises("POST_MISSING", lambda: x_daily.review_post(repo, project, "missing-id"))
        result = x_daily.ingest_metrics(
            repo, project, "20261030-001", {"impressions": 10}, age_window="T+24H",
            metric_source="synthetic")
        assert result["written_to"].startswith("<PRIVATE_ROOT>/x-growth-en/"), result
        assert str(project) not in json.dumps(result, ensure_ascii=False), result


def test_start_topic_preserves_candidate_and_source_metadata():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = repo / "projects" / "x-growth-en"
        context = x_daily.start_topic(
            repo, project, "a supplied candidate topic", candidate_id="cand-123",
            content_angle="a supplied angle", sources=["https://example.org/source"])
        intent = context["intent"]
        assert intent["route_mode"] == "USER_TOPIC"
        assert intent["approval_status"] == "pending"
        assert intent["source_artifact_refs"] == ["https://example.org/source"]
        assert intent["content_angle"] == "a supplied angle"
        assert intent["route_context"]["candidate_id"] == "cand-123"
        assert intent["route_context"]["topic_origin"] == "USER_INPUT"
        assert intent["route_context"]["detail"] == {
            "source": "x_daily.start_topic", "candidate_id": "cand-123",
            "content_angle": "a supplied angle", "source_urls": ["https://example.org/source"]}
        assert context["publish_authorized"] is False
        assert context["production_ready"] is False


# ---------------------------------------------- AC-M1-02: offline discovery


def test_offline_discovery_is_honest_when_the_account_declares_none():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = repo / "projects" / "x-growth-en"
        result = x_daily._discovery(repo, None, project=project)
        assert result["available"] is False
        assert result["candidates"] == []
        assert "DISCOVERY_NOT_DECLARED" in _codes(result["missing_inputs"]), result


def test_offline_discovery_uses_injected_local_adapters_without_network():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = repo / "projects" / "x-growth-en"
        shutil.copyfile(ROOT / "config" / "accounts" / "x-superplay-1024.json",
                        repo / "config" / "accounts" / "x-superplay-1024.json")
        adapter = _fixture_adapter()
        provided = {source_id: adapter for source_id in adapter.fixtures}
        result = x_daily._discovery(repo, None, project=project,
                                    account_slug="x-superplay-1024",
                                    adapters=provided)
        assert result["available"] is True, result["missing_inputs"]
        assert result["count"] >= 1, result["collection"]
        assert len(result["domains"]) >= 3, result["domains"]
        for candidate in result["candidates"]:
            assert candidate["url"], candidate
            assert candidate["published_at"], candidate
            assert candidate["verification_status"], candidate
            assert isinstance(candidate["angles"], list), candidate
        assert result["domains"] == sorted(
            {candidate["category"] for candidate in result["candidates"]})


def test_offline_discovery_never_contacts_a_network_source():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = repo / "projects" / "x-growth-en"
        shutil.copyfile(ROOT / "config" / "accounts" / "x-superplay-1024.json",
                        repo / "config" / "accounts" / "x-superplay-1024.json")
        result = x_daily._discovery(repo, None, project=project,
                                    account_slug="x-superplay-1024")
        assert result["candidates"] == []
        assert "OFFLINE_SOURCE_CACHE_ABSENT" in _codes(result["missing_inputs"])
        sources = result["collection"]["sources"]
        assert sources and all(not source["ok"] for source in sources)
        assert all(source["error_code"].startswith("OFFLINE_") for source in sources)


# -------------------------------------------- AC-M1-03: intent-bound draft


def test_start_topic_binds_intent_and_draft_post_records_it():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = repo / "projects" / "x-growth-en"
        context = x_daily.start_topic(repo, project, "verification before completion")
        assert context["intent"]["schema"] == "contentops.content-intent/v1"
        assert context["topic"] == "verification before completion"
        assert context["publish_authorized"] is False
        assert context["production_ready"] is False

        result = x_daily.draft_post(repo, project, context["intent"],
                                    content_id="20261211-001")
        assert result["intent_digest"] == context["intent_digest"]
        post = json.loads((project / "posts" / "20261211-001.json").read_text(
            encoding="utf-8"))
        assert post["schema"] == "contentops.x-post/v2"
        assert post["intent"]["digest"] == context["intent_digest"]
        assert post["intent"]["topic"] == "verification before completion"


def test_draft_post_refuses_to_reuse_an_approval_for_a_changed_topic():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = repo / "projects" / "x-growth-en"
        first = x_daily.start_topic(repo, project, "topic one")
        x_daily.draft_post(repo, project, first["intent"], content_id="20261211-002")
        path = project / "posts" / "20261211-002.json"
        post = json.loads(path.read_text(encoding="utf-8"))
        post["review"] = {"reviewer": "Owner", "reviewed_at": "2026-12-11",
                          "dimensions": {}, "score": 24}
        path.write_text(json.dumps(post), encoding="utf-8")

        second = x_daily.start_topic(repo, project, "topic two")
        _raises("INTENT_APPROVAL_MISMATCH",
                lambda: x_daily.draft_post(repo, project, second["intent"],
                                           content_id="20261211-002"))
        # Even the same topic cannot overwrite an approved record silently.
        _raises("POST_EXISTS",
                lambda: x_daily.draft_post(repo, project, first["intent"],
                                           content_id="20261211-002"))


# --------------------------------- AC-M1-05: reply advisory and thread path


def test_reply_advisory_is_not_a_post_and_cannot_be_promoted():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = repo / "projects" / "x-growth-en"
        before = len(x_daily._read_posts_csv(project))
        advisory = x_daily.draft_reply(
            repo, project, "Agreed - the retry loop was the real bug.")
        assert advisory["advisory"] is True
        assert advisory["triage"] == "REPLY_DRAFT"
        assert advisory["parts"] == ["Agreed - the retry loop was the real bug."]
        assert advisory["language"] == "en"
        assert advisory["posted"] is False
        assert advisory["promoted_to_post"] is False
        assert advisory["publish_authorized"] is False
        assert list((project / "posts").glob("*.json")) == []
        assert len(x_daily._read_posts_csv(project)) == before

        _raises("REPLY_TEXT_REQUIRED", lambda: x_daily.draft_reply(repo, project, "  "))
        zh = x_daily.draft_reply(repo, project, "同意，真正的问题是重试循环。")
        assert zh["language"] == "zh"
        # An advisory is not an intent; it cannot be silently promoted.
        _raises("INTENT_REQUIRED", lambda: x_daily.draft_post(repo, project, advisory))


def test_thread_path_is_exercised_and_long_form_is_not_supported():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = repo / "projects" / "x-growth-en"
        context = x_daily.start_topic(repo, project, "thread topic")
        result = x_daily.draft_post(
            repo, project, context["intent"], content_id="20261211-003",
            parts=["first part", "second part", "third part"])
        assert result["parts"] == 3
        post = json.loads((project / "posts" / "20261211-003.json").read_text(
            encoding="utf-8"))
        assert post["post_copy"]["parts"] == ["first part", "second part",
                                              "third part"]

        _raises("THREAD_TOO_LONG",
                lambda: x_daily.draft_post(repo, project, context["intent"],
                                           content_id="20261211-004",
                                           parts=["a", "b", "c", "d"]))
        _raises("PART_EMPTY",
                lambda: x_daily.draft_post(repo, project, context["intent"],
                                           content_id="20261211-005",
                                           parts=["a", " "]))
        _raises("NOT_SUPPORTED",
                lambda: x_daily.draft_long_form(repo, project, "a long article"))


# --------------------------------------------- AC-M1-07: UI shares the service


def test_workspace_and_cli_share_the_service_and_error_codes():
    import editorial_workspace

    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = repo / "projects" / "x-growth-en"
        _write_post(project, _post())
        directory = editorial_workspace.ops.init(Path(tmp) / "ops")
        before = editorial_workspace.revision(directory)
        page = editorial_workspace.render(directory, "fixture",
                                          x_repo_root=repo, x_project=project)
        assert "X daily" in page
        assert "MANUAL_ONLY" in page
        assert "package_post" in page
        assert "Data source: public_template" in page, page
        assert "real_operating_queue=false" in page, page
        assert "projects/x-growth-en" in page, page
        assert editorial_workspace.revision(directory) == before

        # A service refusal is rendered by its code, never as a success state.
        (repo / "config" / "accounts" / "x-superplay-english.json").unlink()
        error_page = editorial_workspace.render(directory, "fixture",
                                                x_repo_root=repo, x_project=project)
        assert "ACCOUNT_DNA_MISSING" in error_page


# ------------------------------------- AC-M1-01/02/07: recovery and real inputs


def test_missing_snapshots_csv_is_named_not_silently_empty():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = repo / "projects" / "x-growth-en"
        (project / "templates" / "x-metric-snapshots.csv").unlink()
        _write_posts_csv(project, [{
            "content_id": "20261001-001",
            "status": "published",
            "x_post_url": "https://x.com/XanderShi_/status/1234567890",
            "post_published_at": "2026-10-01T00:00:00Z",
        }])
        state = x_daily.today_status(repo, project)
        assert "SNAPSHOTS_CSV_MISSING" in _codes(state["missing_inputs"]), \
            state["missing_inputs"]
        assert state["metrics"]["snapshot_problem"]["code"] == "SNAPSHOTS_CSV_MISSING"
        assert state["next_action"]["action"] == "ingest_metrics"
        assert "--source" in state["next_action"]["command"], state["next_action"]
        assert "METRIC_SOURCE" in state["next_action"]["missing_inputs"]


def test_next_action_covers_unreadable_and_image_missing_drafts():
    base = {"pending_publish_url": [], "metrics": {"due_missing": []},
            "discovery": {"available": False}, "project": "p"}
    unreadable = dict(base, drafts={"UNREADABLE": ["20261211-999"]})
    action = x_daily._next_action(unreadable)
    assert action["action"] == "repair_record", action
    assert action["content_id"] == "20261211-999"
    assert "READABLE_POST_RECORD" in action["missing_inputs"]

    image = dict(base, drafts={"IMAGE_MISSING": ["20261211-998"]})
    action = x_daily._next_action(image)
    assert action["action"] == "review_post", action

    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = repo / "projects" / "x-growth-en"
        (project / "posts").mkdir(parents=True, exist_ok=True)
        (project / "posts" / "20261211-999.json").write_text("not json",
                                                             encoding="utf-8")
        state = x_daily.today_status(repo, project)
        assert "20261211-999" in state["queue"]["pending_drafts"], state["queue"]
        assert state["next_action"]["action"] == "repair_record", state["next_action"]


def test_next_action_commands_go_through_the_service():
    base = {"drafts": {}, "metrics": {"due_missing": []},
            "discovery": {"available": False}, "project": "p"}
    publish = x_daily._next_action(dict(
        base, pending_publish_url=[{"content_id": "x"}]))
    assert "x_daily.py publish" in publish["command"], publish
    assert "--reviewer" in publish["command"], publish
    start = x_daily._next_action(dict(base, pending_publish_url=[]))
    assert start["action"] == "start_topic"
    assert "x_daily.py draft" in start["command"], start
    assert "TOPIC" in start["missing_inputs"]


def test_draft_cli_creates_an_intent_bound_record():
    import contextlib
    import importlib.util
    import io

    spec = importlib.util.spec_from_file_location(
        "_x_daily_cli_under_test", ROOT / "scripts" / "x_daily.py")
    cli = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(cli)

    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = repo / "projects" / "x-growth-en"
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(["draft", "--root", str(repo), "--project", str(project),
                             "--topic", "Why local-first tools win", "--json"])
        assert code == 0, out.getvalue()
        posts = list((project / "posts").glob("*.json"))
        assert len(posts) == 1, posts
        post = json.loads(posts[0].read_text(encoding="utf-8"))
        assert post["intent"]["topic"] == "Why local-first tools win"
        assert post["intent"]["digest"], post["intent"]


def test_reply_first_person_claim_requires_named_evidence():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = repo / "projects" / "x-growth-en"
        _raises("REPLY_CLAIM_UNVERIFIED",
                lambda: x_daily.draft_reply(repo, project,
                                            "I tested it and it works"))
        _raises("REPLY_CLAIM_UNVERIFIED",
                lambda: x_daily.draft_reply(repo, project, "我实测了，确实更快"))
        result = x_daily.draft_reply(
            repo, project, "I tested it and it works",
            evidence="ran 3 trials on 2026-12-13; 3/3 passed")
        assert result["advisory"] is True
        assert result["promoted_to_post"] is False


def test_default_trendradar_db_reads_the_newest_local_day():
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "repo"
        repo.mkdir()
        assert x_daily.default_trendradar_db(repo) is None
        news = repo / ".runtime" / "trendradar" / "v6.11.0" / "output" / "news"
        news.mkdir(parents=True)
        (news / "2026-12-01.db").write_bytes(b"")
        (news / "2026-12-02.db").write_bytes(b"")
        resolved = x_daily.default_trendradar_db(repo)
        assert resolved is not None and resolved.endswith("2026-12-02.db"), resolved


def test_v2_daily_account():
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp)
        for slug in ("x-superplay-1024", "x-superplay-future-intelligence"):
            (project / "project.yaml").write_text("account_slug: " + slug)
            assert x_daily.load_account(ROOT, project)["slug"] == slug
            assert x_daily.today_status(ROOT, project)
            account = x_daily.load_account(ROOT, project)
            intent = x_daily.start_topic(ROOT, project, "A local experiment")["intent"]
            result = x_daily.draft_post(ROOT, project, intent)
            post = json.loads((project / "posts" / (result["content_id"] + ".json")).read_text(encoding="utf8"))
            assert post["mode"] == account["content_pillars"][0]["name"]
            assert post["language"] == account["default_post_language"]


TESTS = [value for name, value in sorted(globals().items())
         if name.startswith("test_") and callable(value)]


def main() -> int:
    failures = 0
    for test in TESTS:
        try:
            test()
            print(f"ok   {test.__name__}")
        except Exception as exc:  # noqa: BLE001 - a runner reports, it does not hide
            failures += 1
            print(f"FAIL {test.__name__}: {exc}")
    total = len(TESTS)
    print(f"{total - failures}/{total} ok")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
