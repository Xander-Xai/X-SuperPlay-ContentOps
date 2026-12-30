"""TDD tests for OSS-04 (Issue #522): read-only local & dual-draft-box view.

All fixtures are synthetic and redacted. No network, no credentials, no real
account data. The view must never mutate caller inputs, write to state roots,
or allow auto-retry of unknown/conflicting draft states.
"""

from __future__ import annotations

import copy
import json
import sys
import tempfile
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from contentops.platforms import dual_draft_view  # noqa: E402

REQUIRED_ROW_FIELDS = (
    "entry_id",
    "platform",
    "account",
    "content_id",
    "content_version",
    "local_state",
    "remote_state",
    "data_source",
    "timestamp",
    "post_url",
    "conflicts",
    "auto_retry_allowed",
    "next_action",
    "evidence_sources",
)
ALLOWED_DATA_SOURCES = {"manual_backfill", "platform_readback", "cache", "unknown"}


def _assert_row_contract(row: dict) -> None:
    for field in REQUIRED_ROW_FIELDS:
        assert field in row, f"row missing field {field!r}: {row}"
    assert row["data_source"] in ALLOWED_DATA_SOURCES, row["data_source"]
    assert isinstance(row["conflicts"], list) and all(
        isinstance(c, str) for c in row["conflicts"]
    ), row["conflicts"]
    assert isinstance(row["auto_retry_allowed"], bool), row
    assert isinstance(row["next_action"], str) and row["next_action"].strip(), row
    assert isinstance(row["evidence_sources"], list), row


def _find_row(view: dict, entry_id: str) -> dict:
    matches = [r for r in view["rows"] if r["entry_id"] == entry_id]
    assert len(matches) == 1, f"expected 1 row for entry_id={entry_id!r}, got {len(matches)}"
    return matches[0]


def test_schema_and_empty_view() -> None:
    for view in (
        dual_draft_view.build_dual_draft_view(),
        dual_draft_view.build_dual_draft_view(
            local_drafts=[], attempt_records=[], readbacks=[],
            backfills=[], cache_entries=[],
        ),
    ):
        assert view["schema"] == "contentops.dual-draft-view/v1", view
        assert view["read_only"] is True
        assert view["network_called"] is False
        assert view["auto_retry_allowed"] is False
        assert view["rows"] == []
        summary = view["summary"]
        assert summary["total"] == 0
        assert summary["conflicts"] == 0
        assert summary["unknown_receipt"] == 0
        assert summary["reconciliation_required"] == 0
        assert sum(summary["by_data_source"].values()) == 0
        for k in ("total", "conflicts", "unknown_receipt", "reconciliation_required"):
            assert isinstance(summary[k], int)
    print("[ok] empty view schema and zeroed summary")


def test_data_source_provenance_annotation() -> None:
    ts = "2026-12-20T08:00:00+00:00"
    view = dual_draft_view.build_dual_draft_view(
        backfills=[{
            "entry_id": "bf-1", "platform": "wechat_article", "account": "acct-a",
            "content_id": "c-bf", "content_version": "v1", "post_url": "https://example.invalid/bf-1",
            "timestamp": ts, "remote_state": "confirmed",
        }],
        readbacks=[{
            "entry_id": "rb-1", "platform": "zhihu", "account": "acct-a",
            "content_id": "c-rb", "content_version": "v1", "post_url": "https://example.invalid/rb-1",
            "timestamp": ts, "remote_state": "present",
        }],
        cache_entries=[{
            "entry_id": "cache-1", "platform": "x", "account": "acct-a",
            "content_id": "c-cache", "content_version": "v1", "post_url": "https://example.invalid/c-1",
            "timestamp": ts, "cached_at": "2026-12-19T23:30:00+00:00",
            "cache_origin": "readback_snapshot", "remote_state": "present",
        }],
        local_drafts=[{
            "entry_id": "ld-1", "platform": "wechat_article", "account": "acct-a",
            "content_id": "c-local-only", "content_version": "v1", "local_state": "draft_ready",
            "timestamp": ts,
        }],
    )
    assert view["read_only"] is True and view["network_called"] is False
    for row in view["rows"]:
        _assert_row_contract(row)

    bf = _find_row(view, "bf-1")
    assert bf["data_source"] == "manual_backfill"

    rb = _find_row(view, "rb-1")
    assert rb["data_source"] == "platform_readback"

    cache = _find_row(view, "cache-1")
    assert cache["data_source"] == "cache"
    assert cache["cache_origin"] == "readback_snapshot"
    assert cache["cached_at"] == "2026-12-19T23:30:00+00:00"

    local_only = _find_row(view, "ld-1")
    assert local_only["data_source"] == "unknown"
    assert local_only["remote_state"] == "unknown"
    assert "MISSING_RECEIPT" in local_only["conflicts"]
    assert local_only["auto_retry_allowed"] is False
    print("[ok] data_source provenance annotations and missing receipt boundary")


def test_gzh_platform_alias_normalized() -> None:
    view = dual_draft_view.build_dual_draft_view(
        local_drafts=[{
            "entry_id": "ld-wx-1", "platform": "wechat_article", "account": "acct-a",
            "content_id": "shared-content-1", "content_version": "v1",
            "local_state": "draft_ready", "timestamp": "2026-12-20T08:00:00+00:00",
        }],
        backfills=[{
            "entry_id": "bf-gzh-1", "platform": "gzh", "account": "acct-a",
            "content_id": "shared-content-1", "content_version": "v1",
            "post_url": "https://example.invalid/merged-1", "timestamp": "2026-12-20T09:00:00+00:00",
        }],
    )
    for row in view["rows"]:
        _assert_row_contract(row)
    matching = [r for r in view["rows"] if r["content_id"] == "shared-content-1"]
    assert len(matching) == 1, f"gzh and wechat_article must merge, got {matching}"
    assert matching[0]["platform"] == "wechat_article"
    assert matching[0]["account"] == "acct-a"
    print("[ok] gzh alias normalized and merged into wechat_article")


def test_unknown_attempt_requires_reconciliation_no_retry() -> None:
    view = dual_draft_view.build_dual_draft_view(
        attempt_records=[{
            "entry_id": "att-unknown-1", "attempt_id": "abcdef1234567890",
            "platform": "wechat_article", "account": "acct-a",
            "content_id": "c-attempt-unknown", "content_version": "v1",
            "outcome": "unknown", "timestamp": "2026-12-20T07:00:00+00:00",
        }],
    )
    assert view["auto_retry_allowed"] is False
    row = _find_row(view, "att-unknown-1")
    _assert_row_contract(row)
    assert row["remote_state"] == "reconciliation_required", row
    assert "READBACK_RECONCILE_REQUIRED" in row["conflicts"], row
    assert row["auto_retry_allowed"] is False
    assert view["summary"]["reconciliation_required"] >= 1
    print("[ok] unknown attempt requires reconciliation and forbids retry")


def test_url_conflict_cross_account_detected_without_leak() -> None:
    shared_url = "https://example.invalid/shared-draft-url-777"
    b_secret_id = "b-private-content-4d91"
    b_secret_title = "SECRET_B_TITLE_55aa"
    b_secret_notes = "SECRET_B_NOTES_66bb"
    backfills = [
        {
            "entry_id": "bf-acct-a", "platform": "wechat_article", "account": "acct-a",
            "content_id": "a-content-111", "content_version": "v1",
            "post_url": shared_url, "title": "a-title", "timestamp": "2026-12-20T08:00:00+00:00",
        },
        {
            "entry_id": "bf-acct-b", "platform": "wechat_article", "account": "acct-b",
            "content_id": b_secret_id, "content_version": "v1",
            "post_url": shared_url, "title": b_secret_title, "notes": b_secret_notes,
            "timestamp": "2026-12-20T08:05:00+00:00",
        },
    ]
    full = dual_draft_view.build_dual_draft_view(backfills=backfills)
    for entry_id in ("bf-acct-a", "bf-acct-b"):
        row = _find_row(full, entry_id)
        assert "URL_CONFLICT_CROSS_TARGET" in row["conflicts"], row
        assert row["auto_retry_allowed"] is False

    filtered = dual_draft_view.build_dual_draft_view(backfills=backfills, account="acct-a")
    assert filtered["rows"], "acct-a row must be present when filtering account=acct-a"
    assert all(r["account"] == "acct-a" for r in filtered["rows"]), filtered["rows"]
    a_rows = [r for r in filtered["rows"] if r["entry_id"] == "bf-acct-a"]
    assert len(a_rows) == 1 and "URL_CONFLICT_CROSS_TARGET" in a_rows[0]["conflicts"]

    serialized = json.dumps(filtered, ensure_ascii=False) + "\n" + dual_draft_view.format_view(filtered)
    for secret in ("acct-b", b_secret_id, b_secret_title, b_secret_notes, "bf-acct-b"):
        assert secret not in serialized, f"filtered view leaked {secret!r} from acct-b"
    print("[ok] cross-account URL conflict flagged and filtered view has no cross-account leak")


def test_version_mismatch_flagged() -> None:
    view = dual_draft_view.build_dual_draft_view(
        local_drafts=[{
            "entry_id": "ld-ver", "platform": "wechat_article", "account": "acct-a",
            "content_id": "c-versioned", "content_version": "v2",
            "local_state": "draft_ready", "timestamp": "2026-12-20T10:00:00+00:00",
        }],
        readbacks=[{
            "entry_id": "rb-ver", "platform": "wechat_article", "account": "acct-a",
            "content_id": "c-versioned", "content_version": "v1",
            "post_url": "https://example.invalid/ver-1", "remote_state": "present",
            "timestamp": "2026-12-20T09:00:00+00:00",
        }],
    )
    matches = [r for r in view["rows"] if r["content_id"] == "c-versioned"]
    assert matches, view
    for row in matches:
        assert "VERSION_MISMATCH" in row["conflicts"], row
        assert row["auto_retry_allowed"] is False
    print("[ok] content_version mismatch flagged without auto retry")


def test_cache_without_origin_flagged() -> None:
    view = dual_draft_view.build_dual_draft_view(
        cache_entries=[
            {
                "entry_id": "cache-no-origin", "platform": "wechat_article", "account": "acct-a",
                "content_id": "c-cache-no-origin", "content_version": "v1",
                "cached_at": "2026-12-20T08:00:00+00:00", "timestamp": "2026-12-20T08:00:00+00:00",
                "remote_state": "present",
            },
            {
                "entry_id": "cache-no-cached-at", "platform": "wechat_article", "account": "acct-a",
                "content_id": "c-cache-no-time", "content_version": "v1",
                "cache_origin": "manual_export", "timestamp": "2026-12-20T08:10:00+00:00",
                "remote_state": "present",
            },
        ],
    )
    for entry_id in ("cache-no-origin", "cache-no-cached-at"):
        row = _find_row(view, entry_id)
        _assert_row_contract(row)
        assert row["data_source"] == "cache"
        assert "CACHE_ORIGIN_UNKNOWN" in row["conflicts"], row
    print("[ok] cache entries missing origin or cached_at flagged")


def test_state_root_reads_attempt_markers_readonly() -> None:
    from contentops.platforms import draft_attempts

    key = "0123456789abcdef" * 4
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp) / "draft_attempts"
        marker_dir = tmp_path / key
        marker_dir.mkdir(parents=True)
        meta = {
            "schema": draft_attempts.ATTEMPT_META_SCHEMA,
            "platform": "wechat_article",
            "account": "acct-a",
            "attempt_sha256": key,
        }
        meta_file = marker_dir / "attempt.json"
        meta_file.write_text(json.dumps(meta, sort_keys=True), encoding="utf-8")

        def snapshot() -> dict:
            return {
                str(p.relative_to(tmp_path)): (
                    p.is_dir(),
                    None if p.is_dir() else (p.read_bytes(), p.stat().st_mtime_ns),
                )
                for p in tmp_path.rglob("*")
            } | {"": (True, None)}

        before = snapshot()
        view = dual_draft_view.build_dual_draft_view(state_root=tmp_path)
        after = snapshot()

        assert before == after, "state_root files were added or modified"
        assert meta_file.exists()
        reconciling = [
            r for r in view["rows"]
            if r["remote_state"] == "reconciliation_required"
            and "READBACK_RECONCILE_REQUIRED" in r["conflicts"]
        ]
        assert reconciling, f"marker not surfaced as reconciliation_required: {view['rows']}"
        assert all(r["auto_retry_allowed"] is False for r in reconciling)
    print("[ok] state_root draft_attempts marker surfaced read-only without filesystem writes")


def test_inputs_not_mutated_and_format_view() -> None:
    local_drafts = [{
        "entry_id": "ld-keep", "platform": "wechat_article", "account": "acct-a",
        "content_id": "c-keep-local", "content_version": "v1", "local_state": "draft_ready",
        "tags": ["synthetic", "redacted"], "timestamp": "2026-12-20T08:00:00+00:00",
    }]
    attempt_records = [{
        "entry_id": "att-keep", "platform": "wechat_article", "account": "acct-a",
        "content_id": "c-keep-att", "content_version": "v1", "outcome": "unknown",
        "timestamp": "2026-12-20T08:01:00+00:00",
    }]
    readbacks = [{
        "entry_id": "rb-keep", "platform": "zhihu", "account": "acct-a",
        "content_id": "c-keep-rb", "content_version": "v1", "remote_state": "present",
        "post_url": "https://example.invalid/rb-keep", "timestamp": "2026-12-20T08:02:00+00:00",
    }]
    backfills = [{
        "entry_id": "bf-keep", "platform": "wechat_article", "account": "acct-a",
        "content_id": "c-keep-bf", "content_version": "v1", "remote_state": "confirmed",
        "post_url": "https://example.invalid/bf-keep", "timestamp": "2026-12-20T08:03:00+00:00",
    }]
    cache_entries = [{
        "entry_id": "cache-keep", "platform": "wechat_article", "account": "acct-a",
        "content_id": "c-keep-cache", "content_version": "v1", "remote_state": "present",
        "cache_origin": "readback_snapshot", "cached_at": "2026-12-20T08:04:00+00:00",
        "timestamp": "2026-12-20T08:04:00+00:00",
    }]
    inputs = (local_drafts, attempt_records, readbacks, backfills, cache_entries)
    before = copy.deepcopy(inputs)

    view = dual_draft_view.build_dual_draft_view(
        local_drafts=local_drafts,
        attempt_records=attempt_records,
        readbacks=readbacks,
        backfills=backfills,
        cache_entries=cache_entries,
        as_of="2026-12-20T12:00:00+00:00",
    )
    after = (local_drafts, attempt_records, readbacks, backfills, cache_entries)
    assert before == after, "caller input lists/dicts were mutated"

    assert view["schema"] == "contentops.dual-draft-view/v1"
    for row in view["rows"]:
        _assert_row_contract(row)
    summary = view["summary"]
    rows = view["rows"]
    assert summary["total"] == len(rows)
    assert summary["conflicts"] == sum(1 for r in rows if r["conflicts"]) or summary["conflicts"] == sum(
        len(r["conflicts"]) for r in rows
    )
    for source in ALLOWED_DATA_SOURCES:
        expected = sum(1 for r in rows if r["data_source"] == source)
        assert summary["by_data_source"].get(source, 0) == expected

    rendered = dual_draft_view.format_view(view)
    assert isinstance(rendered, str) and rendered.strip()
    sample = rows[0]
    for token in (sample["entry_id"], sample["data_source"], sample["remote_state"]):
        assert str(token) in rendered, f"{token!r} missing from format_view output"
    assert "next_action" in rendered or sample["next_action"] in rendered
    assert "conflict" in rendered.lower() or any(c in rendered for r in rows for c in r["conflicts"])
    print("[ok] inputs unmutated, summary matches rows, format_view carries row fields")


def test_publication_receipt_reuse_confirms_row_and_handles_failure() -> None:
    artifact_sha = "a" * 64
    receipt = {
        "schema": "contentops.publish-backfill/v1",
        "platform": "gzh",
        "account": "x-superplay-1024",
        "content_id": "post-20261220-001",
        "post_url": "https://mp.weixin.qq.com/s/syntheticPost001",
        "published_at": "2026-12-20T08:00:00Z",
        "artifact_sha256": artifact_sha,
        "readback": {
            "status": "VERIFIED",
            "method": "SCREENSHOT",
            "checked_at": "2026-12-20T09:00:00Z",
            "evidence_ref": "synthetic-screenshot",
        },
    }
    before = copy.deepcopy(receipt)
    converted = dual_draft_view.from_publication_receipt(receipt)
    assert receipt == before, "from_publication_receipt must not mutate the receipt"
    assert converted["platform"] == "wechat_article", converted
    assert converted["account"] == "x-superplay-1024", converted
    assert converted["content_id"] == "post-20261220-001", converted
    assert converted["post_url"] == receipt["post_url"], converted
    assert converted["content_version"] == artifact_sha[:12], converted
    assert converted["remote_state"] == "confirmed", converted
    assert converted["data_source"] == "platform_readback", converted

    view = dual_draft_view.build_dual_draft_view(
        backfills=[converted],
        as_of="2026-12-20T12:00:00+00:00",
    )
    assert view["read_only"] is True and view["network_called"] is False, view
    row = _find_row(view, converted["entry_id"])
    _assert_row_contract(row)
    assert row["platform"] == "wechat_article", row
    assert row["account"] == "x-superplay-1024", row
    assert row["content_id"] == "post-20261220-001", row
    assert row["post_url"] == receipt["post_url"], row
    assert row["remote_state"] == "confirmed", row
    assert row["data_source"] == "platform_readback", row
    assert row["auto_retry_allowed"] is False, row
    assert view["summary"]["by_data_source"]["platform_readback"] == 1, view["summary"]

    failed = copy.deepcopy(receipt)
    failed["content_id"] = "post-failed-002"
    failed["readback"]["status"] = "FAILED"
    failed["readback"]["note"] = "synthetic post missing"
    converted_failed = dual_draft_view.from_publication_receipt(failed)
    assert converted_failed["remote_state"] == "reconciliation_required", converted_failed
    assert converted_failed["data_source"] == "manual_backfill", converted_failed
    failed_view = dual_draft_view.build_dual_draft_view(backfills=[converted_failed])
    failed_row = _find_row(failed_view, converted_failed["entry_id"])
    _assert_row_contract(failed_row)
    assert failed_row["remote_state"] == "reconciliation_required", failed_row
    assert failed_row["data_source"] == "manual_backfill", failed_row
    assert failed_row["auto_retry_allowed"] is False, failed_row
    assert "do not auto-retry" in failed_row["next_action"], failed_row
    assert failed_view["summary"]["reconciliation_required"] == 1, failed_view["summary"]

    missing_url = copy.deepcopy(receipt)
    missing_url.pop("post_url")
    missing_url["content_id"] = "post-missing-url-003"
    converted_missing = dual_draft_view.from_publication_receipt(missing_url)
    assert converted_missing["post_url"] == "", converted_missing
    assert converted_missing["remote_state"] == "unknown", converted_missing
    missing_view = dual_draft_view.build_dual_draft_view(backfills=[converted_missing])
    missing_row = _find_row(missing_view, converted_missing["entry_id"])
    _assert_row_contract(missing_row)
    assert missing_row["remote_state"] == "unknown", missing_row
    assert missing_row["post_url"] == "", missing_row
    assert missing_row["auto_retry_allowed"] is False, missing_row
    print("[ok] publication receipt reuse yields confirmed platform_readback rows and preserves failure/unknown states")


def test_publication_receipt_recorded_only_stays_manual_backfill() -> None:
    base_receipt = {
        "schema": "contentops.publish-backfill/v1",
        "platform": "gzh",
        "account": "x-superplay-1024",
        "content_id": "post-recorded-001",
        "post_url": "https://mp.weixin.qq.com/s/syntheticRecorded001",
        "published_at": "2026-12-20T08:00:00Z",
        "artifact_sha256": "b" * 64,
    }
    recorded_cases = {
        "no_readback": copy.deepcopy(base_receipt),
        "explicit_recorded_status": {
            **copy.deepcopy(base_receipt),
            "content_id": "post-recorded-002",
            "status": "PUBLISHED_RECORDED",
        },
        "unavailable_readback": {
            **copy.deepcopy(base_receipt),
            "content_id": "post-recorded-003",
            "readback": {
                "status": "UNAVAILABLE",
                "method": "MANUAL_INSPECT",
                "checked_at": "2026-12-20T09:00:00Z",
            },
        },
    }
    for label, receipt in recorded_cases.items():
        before = copy.deepcopy(receipt)
        converted = dual_draft_view.from_publication_receipt(receipt)
        assert receipt == before, f"{label}: from_publication_receipt mutated receipt"
        assert converted["platform"] == "wechat_article", (label, converted)
        assert converted["post_url"] == receipt["post_url"], (label, converted)
        assert converted["data_source"] == "manual_backfill", (label, converted)
        view = dual_draft_view.build_dual_draft_view(
            backfills=[converted],
            as_of="2026-12-20T12:00:00+00:00",
        )
        row = _find_row(view, converted["entry_id"])
        _assert_row_contract(row)
        assert row["data_source"] == "manual_backfill", (label, row)
        assert row["remote_state"] in {"confirmed", "reconciliation_required"}, (label, row)
        assert row["auto_retry_allowed"] is False, (label, row)
        assert view["summary"]["by_data_source"]["platform_readback"] == 0, (label, view["summary"])
        assert view["summary"]["by_data_source"]["manual_backfill"] == 1, (label, view["summary"])
    print("[ok] recorded-only and failed/unavailable publication receipts stay manual_backfill")


TESTS = [
    ("test_schema_and_empty_view", test_schema_and_empty_view),
    ("test_data_source_provenance_annotation", test_data_source_provenance_annotation),
    ("test_gzh_platform_alias_normalized", test_gzh_platform_alias_normalized),
    ("test_unknown_attempt_requires_reconciliation_no_retry", test_unknown_attempt_requires_reconciliation_no_retry),
    ("test_url_conflict_cross_account_detected_without_leak", test_url_conflict_cross_account_detected_without_leak),
    ("test_version_mismatch_flagged", test_version_mismatch_flagged),
    ("test_cache_without_origin_flagged", test_cache_without_origin_flagged),
    ("test_state_root_reads_attempt_markers_readonly", test_state_root_reads_attempt_markers_readonly),
    ("test_inputs_not_mutated_and_format_view", test_inputs_not_mutated_and_format_view),
    ("test_publication_receipt_reuse_confirms_row_and_handles_failure", test_publication_receipt_reuse_confirms_row_and_handles_failure),
    ("test_publication_receipt_recorded_only_stays_manual_backfill", test_publication_receipt_recorded_only_stays_manual_backfill),
]


def main() -> int:
    from test_harness import run_suite
    return run_suite(TESTS, 'dual draft view')


if __name__ == "__main__":
    sys.exit(main())
