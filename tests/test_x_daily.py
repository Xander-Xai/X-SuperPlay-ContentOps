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
from process_utils import hidden_run  # noqa: E402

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
            "x_post_url": "https://x.com/superplay_en/status/1234567890",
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

        missing = _codes(state["missing_inputs"])
        assert "ACCOUNT_HANDLE_UNCONFIRMED" in missing, state["missing_inputs"]
        assert "EDITORIAL_WORKSPACE_NOT_CONFIGURED" in missing, state["missing_inputs"]
        assert "POSTS_CSV_MISSING" not in missing, state["missing_inputs"]

        # Negative: a genuinely absent input is named, not hidden.
        (project / "templates" / "posts.csv").unlink()
        after = x_daily.today_status(repo, project)
        assert "POSTS_CSV_MISSING" in _codes(after["missing_inputs"])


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


def test_thread_path_still_uses_the_short_post_gate():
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

def test_longform_daily_entry_refuses_guessing_and_resumes_original_record():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = repo / "projects" / "x-growth-en"
        topic = "计费单位如何影响成本"
        cid = "20261218-001"
        _raises("LONGFORM_FORMAT_REQUIRED",
                lambda: x_daily.draft_long_form(repo, project, topic))
        _raises("CONTENT_ID_INVALID",
                lambda: x_daily.draft_long_form(repo, project, topic,
                                                post_format="article",
                                                content_id="../elsewhere"))
        assert not (project / "longform").exists()
        result = x_daily.draft_long_form(
            repo, project, topic, post_format="article", language="zh", content_id=cid,
            purpose="general_writing")
        assert result["intent"]["topic"] == topic
        assert result["intent"]["approval_status"] == "pending"
        brief_path = project / "00_brief" / "brief.json"
        brief_bytes = brief_path.read_bytes()
        assert json.loads(brief_bytes)["intent"] == result["intent"]
        assert result["research_brief"] == "00_brief/brief.json"
        assert result["delivery_verdict"] == "AWAITING_RESEARCH"
        assert result["platform_confirmation"] == "NOT_CONFIRMED"
        assert result["production_ready"] is False and result["publish_authorized"] is False
        path = project / "longform" / f"{cid}.json"
        before = path.read_bytes()
        record = json.loads(before)
        assert record["format"] == "article" and record["body"] == {"sections": []}
        assert record["review"] is None and not (project / "receipts").exists()
        resumed = x_daily.draft_long_form(
            repo, project, topic, post_format="article", language="zh", content_id=cid,
            purpose="general_writing")
        assert resumed["resumed"] is True and path.read_bytes() == before
        assert brief_path.read_bytes() == brief_bytes
        assert resumed["intent_digest"] == result["intent_digest"]
        selected = x_daily.draft_long_form(
            repo, project, topic, post_format="article", language="zh", purpose="general_writing")
        assert selected["resumed"] and selected["content_id"] == cid
        state = x_daily.today_status(repo, project)
        assert state["drafts"]["AWAITING_RESEARCH"] == [cid]
        assert state["queue"]["pending_drafts"] == [cid]
        assert state["next_action"]["action"] == "resume_longform"
        assert state["next_action"]["content_id"] == cid
        assert state["next_action"]["format"] == "article"
        assert list((project / "longform").glob("*.json")) == [path]
        _raises("RESEARCH_BRIEF_SCOPE_CHANGED",
                lambda: x_daily.draft_long_form(repo, project, "different project topic",
                                               post_format="article", content_id="another"))
        assert not (project / "longform" / "another.json").exists()
        _raises("LONGFORM_SCOPE_CHANGED",
                lambda: x_daily.draft_long_form(repo, project, topic + "（修改）",
                                                post_format="article", language="zh",
                                                content_id=cid, purpose="general_writing"))
        _raises("LONGFORM_SCOPE_CHANGED",
                lambda: x_daily.draft_long_form(repo, project, topic,
                                                post_format="longer_post", language="zh",
                                                content_id=cid, purpose="general_writing"))
        _raises("CONTENT_ID_IN_USE",
                lambda: x_daily.draft_post(repo, project, result["intent"], content_id=cid))
        assert x_daily.review_post(repo, project, cid)["delivery_verdict"] == "AWAITING_RESEARCH"
        _raises("PACKAGE_REFUSED", lambda: x_daily.package_post(repo, project, cid))
        assert not (project / "receipts").exists() and path.read_bytes() == before
        # An attached graphics handoff is not a waiver of the approved-Bundle gate.
        (project / "receipts").mkdir()
        handoff = project / "receipts" / "bundle-handoff-graphic_text.json"
        handoff.write_text("{}", encoding="utf-8")
        _raises("GRAPHIC_BUNDLE_BLOCKED", lambda: x_daily.package_post(repo, project, cid))
        assert not list((project / "receipts").glob("x-longform-package-*"))
        _raises("NOT_READY",
                lambda: x_daily.record_publish(repo, project, cid,
                                               "https://x.com/test/status/123"))


def test_reported_article_uses_existing_sourced_same_age_metrics_without_verification():
    from contentops.x_growth_metrics import build_weekly_report
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = repo / "projects" / "x-growth-en"
        cid = "20261201-001"
        account_path = repo / "config" / "accounts" / "x-superplay-english.json"
        dna = json.loads(account_path.read_text(encoding="utf-8"))
        dna["publication"].update(handle="test", handle_status="CONFIRMED")
        account_path.write_text(json.dumps(dna), encoding="utf-8")
        x_daily.draft_long_form(repo, project, "a real question", post_format="article", content_id=cid)
        url = "https://x.com/test/status/123"
        pub, obs = "2026-12-01T09:00:00Z", "2026-12-02T09:10:00Z"
        kw = {"published_at": pub, "observed_at": obs, "age_window": "T+24H",
              "metric_source": "owner screenshot of native analytics"}
        _raises("NATIVE_PUBLICATION_REPORT_REQUIRED",
                lambda: x_daily.ingest_metrics(repo, project, cid, {"impressions": 0}, **kw))
        # Isolated receipt fixture covers the subsequent metrics transition only;
        # the full native report acceptance is exercised in the longform suite.
        record_path = project / "longform" / f"{cid}.json"
        record = json.loads(record_path.read_text(encoding="utf-8"))
        record.update(status=x_tables.PENDING_STATUS, status_url=url,
                      publication_evidence="USER_REPORTED_UNVERIFIED")
        record_path.write_text(json.dumps(record), encoding="utf-8")
        _write_posts_csv(project, [{"content_id": cid, "status": x_tables.PENDING_STATUS,
                                   "x_post_url": url, "account_handle": "test"}])
        after_report = x_daily.today_status(repo, project)
        assert not after_report["pending_publish_url"]
        assert after_report["queue"]["pending_observations"] == [cid]
        _raises("NATIVE_OBSERVATION_TIME_REQUIRED",
                lambda: x_daily.ingest_metrics(repo, project, cid, {"impressions": 0},
                                              **{**kw, "observed_at": "2026-12-02T09:10:00"}))
        _raises("NATIVE_WINDOW_MISMATCH",
                lambda: x_daily.ingest_metrics(repo, project, cid, {"impressions": 0},
                                              **{**kw, "observed_at": "2026-12-02T08:59:00Z"}))
        written = x_daily.ingest_metrics(repo, project, cid, {"impressions": 0}, **kw)
        assert written["publication_evidence"] == "USER_REPORTED_UNVERIFIED"
        assert written["verified"] is False
        _raises("METRIC_ALREADY_RECORDED",
                lambda: x_daily.ingest_metrics(repo, project, cid, {"impressions": 0}, **kw))
        _raises("NATIVE_PUBLICATION_TIME_CONFLICT",
                lambda: x_daily.ingest_metrics(repo, project, cid, {"impressions": 0},
                                              **{**kw, "published_at": "2026-12-01T08:00:00Z"}))
        state = x_daily.today_status(repo, project, as_of=datetime(2026, 12, 10, tzinfo=timezone.utc))
        assert not state["queue"]["pending_observations"]
        audit = state["metrics"]["audits"][0]
        assert audit["publication_evidence"] == "USER_REPORTED_UNVERIFIED"
        assert audit["windows"]["T+24H"]["impressions"] == 0
        assert audit["windows"]["T+72H"]["status"] == metric_windows.DUE_MISSING
        snapshots = project / "templates" / "x-metric-snapshots.csv"
        assert not x_tables.verify_metric_table(snapshots)
        receipt = build_weekly_report({"fixture": True, "account_id": "test", "week_start": "2026-12-01",
                          "week_end": "2026-12-07", "posts_csv": (project / "templates/posts.csv").read_text(),
                          "metric_snapshots_csv": snapshots.read_text(), "account_snapshots_csv": [],
                          "next_experiment": "keep format", "stop_condition": "limited evidence"})
        report = receipt.get("report") or {}
        assert report.get("owner_reported_observation_count") == 1, receipt
        assert report["publication_evidence"] == "USER_REPORTED_UNVERIFIED"
        assert report["top_content"]["T+24H"]["metrics"]["impressions"][0]["value"] == 0
        assert json.loads(record_path.read_text())["status"] == x_tables.PENDING_STATUS


def test_x_daily_cli_runs_both_native_formats_without_publishing():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = repo / "projects" / "x-growth-en"
        cli = [sys.executable, str(ROOT / "scripts" / "x_daily.py")]
        common = ["--root", str(repo), "--project", str(project), "--json"]

        def run(command, *args):
            completed = hidden_run([*cli, command, *common, *args], cwd=str(ROOT))
            return completed.returncode, json.loads(completed.stdout)

        for i, fmt in enumerate(("article", "longer_post"), start=1):
            cid = f"20261218-{i:03d}"
            flags = ["--id", cid, "--topic", "Check the billing claim", "--format", fmt]
            rc, first = run("longform", *flags)
            assert rc == 0 and first["format"] == fmt and first["resumed"] is False
            rc, second = run("longform", *flags)
            assert rc == 0 and second["resumed"] is True
            rc, review = run("review", "--id", cid)
            assert rc == 0 and review["delivery_verdict"] == "AWAITING_RESEARCH"
            rc, refused = run("package", "--id", cid)
            assert rc == 1 and refused["error"] == "PACKAGE_REFUSED"
        canonical = ROOT / "scripts" / "preresearch.py"
        bound = hidden_run([sys.executable, str(canonical), "intent", "--project",
                            str(project)], cwd=str(ROOT))
        assert bound.returncode == 0 and json.loads(bound.stdout)["state"] == "INTENT_BOUND"
        research = project / "00_preresearch" / "content-intent.json"
        assert json.loads(research.read_bytes())["topic"] == "Check the billing claim"
        assert not list((project / "posts").glob("*.json"))
        assert not x_daily._read_posts_csv(project)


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
        assert editorial_workspace.revision(directory) == before

        started = x_daily.draft_long_form(
            repo, project, "native format", post_format="article")
        long_view = editorial_workspace.render(
            directory, "fixture", x_repo_root=repo, x_project=project,
            x_review_id=None)
        assert "AWAITING_RESEARCH" in long_view and started["content_id"] in long_view
        assert "Longer Post" in long_view and "X Article" in long_view

        # A service refusal is rendered by its code, never as a success state.
        (repo / "config" / "accounts" / "x-superplay-english.json").unlink()
        error_page = editorial_workspace.render(directory, "fixture",
                                                x_repo_root=repo, x_project=project)
        assert "ACCOUNT_DNA_MISSING" in error_page


def test_local_editorial_candidate_uses_existing_queue_and_can_resume():
    import editorial_ops as ops
    with tempfile.TemporaryDirectory() as tmp:
        repo = _repo(tmp)
        project = repo / "projects" / "x-growth-en"
        directory = Path(tmp) / "editorial"
        ops.init(directory)
        created = ops.quick_create(
            directory, topic="Evidence in AI workflows", account="x-superplay-english",
            platform="x", format="article", source_url="https://example.invalid/evidence",
            angle="What a production receipt can prove")
        candidate = ops.plan(directory)["queue"][0]["id"]
        assert created["external_action"] == "none"
        ops.score(directory, candidate, {k: 9 for k in ops.WEIGHTS})
        queued = x_daily.today_status(repo, project, editorial_dir=directory)
        assert queued["queue"]["candidates"] == 1
        assert queued["next_action"]["candidate_id"] == candidate
        chosen = x_daily.select_editorial_candidate(repo, project, directory, candidate,
                                                     selected_by="Fixture", confirm=True)
        again = x_daily.select_editorial_candidate(repo, project, directory, candidate, resume=True)
        assert chosen == again
        status = x_daily.today_status(repo, project, editorial_dir=directory)
        assert status["next_action"]["action"] == "resume_candidate"
        assert status["next_action"]["candidate_id"] == candidate
        assert chosen["intent"]["source_artifact_refs"] == ["https://example.invalid/evidence"]
        assert chosen["publish_authorized"] is False
        assert not list((project / "posts").glob("*.json"))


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
