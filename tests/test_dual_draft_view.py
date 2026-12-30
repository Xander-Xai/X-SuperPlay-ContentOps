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
from datetime import datetime, timezone
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from contentops.platforms import dual_draft_view  # noqa: E402
from contentops.publish import backfill  # noqa: E402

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


def _assert_raises_value_error(fn, *, contains: str | None = None) -> ValueError:
    try:
        fn()
    except ValueError as exc:
        if contains is not None and contains not in str(exc):
            raise AssertionError(
                f"Expected ValueError containing {contains!r}, got {str(exc)!r}"
            ) from exc
        return exc
    raise AssertionError(
        f"Expected ValueError (contains={contains!r}), but no error was raised"
    )


def _backfill_payload(content_id: str, *, include_source_commit: bool = True) -> dict:
    payload = {
        "schema": backfill.SCHEMA,
        "platform": "gzh",
        "content_id": content_id,
        "post_url": "https://mp.weixin.qq.com/s/syntheticPost001",
        "published_at": "2026-12-20T07:30:00Z",
        "confirmed_by": "owner",
        "account_handle": "x-superplay-1024",
        "artifact_sha256": "a" * 64,
    }
    if include_source_commit:
        payload["source_commit"] = "b" * 40
    return payload


def _record_real_receipt(
    tmp_path: Path,
    content_id: str,
    *,
    include_source_commit: bool = True,
) -> tuple[Path, dict]:
    fixed_utc = datetime(2026, 12, 20, 8, 0, tzinfo=timezone.utc)
    result = backfill.record_backfill(
        _backfill_payload(content_id, include_source_commit=include_source_commit),
        tmp_path / content_id,
        now=fixed_utc,
    )
    receipt_path = Path(result["receipt"])
    return receipt_path, backfill.load_backfill(receipt_path)


def test_publication_receipt_reuse_confirms_row_and_handles_failure() -> None:
    with tempfile.TemporaryDirectory() as td:
        tmp_path = Path(td)
        verified_path, _ = _record_real_receipt(tmp_path, "post-verified-001")
        backfill.verify_readback(
            verified_path,
            method="SCREENSHOT",
            evidence_ref="synthetic-shot",
            now=datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc),
        )
        receipt = backfill.load_backfill(verified_path)
        assert receipt["status"] == "PUBLISHED_VERIFIED", receipt
        assert receipt["readback"]["status"] == "VERIFIED", receipt
        before = copy.deepcopy(receipt)
        converted = dual_draft_view.from_publication_receipt(receipt)
        assert receipt == before, "from_publication_receipt must not mutate the receipt"
        assert converted["platform"] == "wechat_article", converted
        assert converted["account"] == "x-superplay-1024", converted
        assert converted["content_id"] == "post-verified-001", converted
        assert converted["content_version"] == "b" * 40, converted
        assert (
            converted["content_version"]
            == receipt["published_version"]["source_commit"]
        ), converted
        assert converted["remote_state"] == "verified", converted
        assert converted["data_source"] == "platform_readback", converted
        assert converted["post_url"] == receipt["post_url"], converted
        assert converted["timestamp"] == receipt["published_at"], converted

        view = dual_draft_view.build_dual_draft_view(
            backfills=[receipt],
            as_of="2026-12-20T12:00:00+00:00",
        )
        assert receipt == before, "build_dual_draft_view must not mutate raw receipts"
        assert view["read_only"] is True and view["network_called"] is False, view
        row = _find_row(view, converted["entry_id"])
        _assert_row_contract(row)
        assert row["platform"] == "wechat_article", row
        assert row["account"] == "x-superplay-1024", row
        assert row["content_id"] == "post-verified-001", row
        assert row["post_url"] == receipt["post_url"], row
        assert row["content_version"] == "b" * 40, row
        assert row["remote_state"] == "verified", row
        assert row["data_source"] == "platform_readback", row
        assert row["auto_retry_allowed"] is False, row
        assert view["summary"]["by_data_source"]["platform_readback"] == 1, view["summary"]

        artifact_path, _ = _record_real_receipt(
            tmp_path, "post-artifact-only-001", include_source_commit=False
        )
        backfill.verify_readback(
            artifact_path,
            method="PLATFORM_EXPORT",
            evidence_ref="synthetic-export",
            now=datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc),
        )
        artifact_receipt = backfill.load_backfill(artifact_path)
        artifact_converted = dual_draft_view.from_publication_receipt(artifact_receipt)
        assert artifact_converted["content_version"] == "a" * 12, artifact_converted
        assert artifact_converted["remote_state"] == "verified", artifact_converted
        assert artifact_converted["data_source"] == "platform_readback", artifact_converted
    print("[ok] real PUBLISHED_VERIFIED receipt converts to platform_readback with bound version")


def test_publication_receipt_recorded_only_stays_manual_backfill() -> None:
    with tempfile.TemporaryDirectory() as td:
        tmp_path = Path(td)
        _, receipt = _record_real_receipt(tmp_path, "post-recorded-001")
        assert receipt["status"] == "PUBLISHED_RECORDED", receipt
        assert "readback" not in receipt, receipt
        before = copy.deepcopy(receipt)
        converted = dual_draft_view.from_publication_receipt(receipt)
        assert receipt == before, "from_publication_receipt mutated receipt"
        assert converted["platform"] == "wechat_article", converted
        assert converted["account"] == "x-superplay-1024", converted
        assert converted["content_version"] == "b" * 40, converted
        assert converted["remote_state"] == "confirmed", converted
        assert converted["data_source"] == "manual_backfill", converted
        view = dual_draft_view.build_dual_draft_view(
            backfills=[receipt],
            as_of="2026-12-20T12:00:00+00:00",
        )
        row = _find_row(view, converted["entry_id"])
        _assert_row_contract(row)
        assert row["data_source"] == "manual_backfill", row
        assert row["remote_state"] == "confirmed", row
        assert row["auto_retry_allowed"] is False, row
        assert view["summary"]["by_data_source"]["platform_readback"] == 0, view["summary"]
        assert view["summary"]["by_data_source"]["manual_backfill"] == 1, view["summary"]
    print("[ok] PUBLISHED_RECORDED publish_backfill receipt stays manual_backfill")


def test_publication_receipt_rejects_failed_and_invalid_receipts() -> None:
    with tempfile.TemporaryDirectory() as td:
        tmp_path = Path(td)
        failed_path, _ = _record_real_receipt(tmp_path, "post-failed-001")
        backfill.mark_readback_failed(
            failed_path,
            method="MANUAL_INSPECT",
            note="synthetic post missing",
            now=datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc),
        )
        failed_receipt = backfill.load_backfill(failed_path)
        assert failed_receipt["status"] == "PUBLISHED_RECORDED", failed_receipt
        assert failed_receipt["readback"]["status"] == "FAILED", failed_receipt
        failed_exc = _assert_raises_value_error(
            lambda: dual_draft_view.from_publication_receipt(failed_receipt),
            contains="INVALID_PUBLICATION_RECEIPT: READBACK_REQUIRES_RECONCILIATION",
        )
        assert failed_receipt["post_url"] not in str(failed_exc), str(failed_exc)
        _assert_raises_value_error(
            lambda: dual_draft_view.build_dual_draft_view(backfills=[failed_receipt]),
            contains="INVALID_PUBLICATION_RECEIPT",
        )

        _, recorded_receipt = _record_real_receipt(
            tmp_path, "post-unverified-verified-status"
        )
        unverified_status = copy.deepcopy(recorded_receipt)
        unverified_status["status"] = "PUBLISHED_VERIFIED"
        unverified_status.pop("readback", None)
        _assert_raises_value_error(
            lambda: dual_draft_view.from_publication_receipt(unverified_status),
            contains="INVALID_PUBLICATION_RECEIPT: READBACK_VERIFIED_REQUIRED",
        )
        _assert_raises_value_error(
            lambda: dual_draft_view.build_dual_draft_view(backfills=[unverified_status]),
            contains="INVALID_PUBLICATION_RECEIPT: READBACK_VERIFIED_REQUIRED",
        )

        invalid_cases = [
            (
                "non_schema",
                {"platform": "wechat_article", "content_id": "x"},
                "BACKFILL_SCHEMA_UNKNOWN",
            ),
            (
                "invalid_url",
                {
                    **copy.deepcopy(recorded_receipt),
                    "content_id": "post-bad-url",
                    "post_url": "https://example.invalid/not-gzh",
                },
                "POST_URL_INVALID",
            ),
            (
                "missing_confirmed_by",
                {
                    key: value
                    for key, value in copy.deepcopy(recorded_receipt).items()
                    if key != "confirmed_by"
                },
                "CONFIRMED_BY_REQUIRED",
            ),
            (
                "future_published_at",
                {
                    **copy.deepcopy(recorded_receipt),
                    "content_id": "post-future",
                    "published_at": "2099-01-01T00:00:00Z",
                },
                "PUBLISHED_AT_IN_FUTURE",
            ),
        ]
        for label, bad_receipt, code in invalid_cases:
            exc = _assert_raises_value_error(
                lambda item=bad_receipt: dual_draft_view.from_publication_receipt(item),
                contains=f"INVALID_PUBLICATION_RECEIPT: {code}",
            )
            assert "https://" not in str(exc), (label, str(exc))
    print("[ok] FAILED readback and PUBLISHED_VERIFIED-without-VERIFIED receipts fail closed")


def test_forged_backfill_data_source_is_not_trusted() -> None:
    forged = {
        "entry_id": "bf-forged-source",
        "platform": "wechat_article",
        "account": "x-superplay-1024",
        "content_id": "forged-001",
        "content_version": "v1",
        "post_url": "https://example.invalid/forged-1",
        "timestamp": "2026-12-20T08:00:00+00:00",
        "remote_state": "verified",
        "data_source": "platform_readback",
        "declared_data_source": "platform_readback",
    }
    before = copy.deepcopy(forged)
    view = dual_draft_view.build_dual_draft_view(
        backfills=[forged],
        as_of="2026-12-20T12:00:00+00:00",
    )
    assert forged == before, "build_dual_draft_view mutated forged input"
    row = _find_row(view, "bf-forged-source")
    _assert_row_contract(row)
    assert row["data_source"] == "manual_backfill", row
    assert row["auto_retry_allowed"] is False, row
    assert view["summary"]["by_data_source"]["platform_readback"] == 0, view["summary"]
    assert view["summary"]["by_data_source"]["manual_backfill"] == 1, view["summary"]
    print("[ok] forged self-declared data_source on raw backfill is ignored")

def _validated_verified_receipt(tmp_path: Path, content_id: str) -> dict:
    receipt_path, _ = _record_real_receipt(tmp_path, content_id)
    backfill.verify_readback(
        receipt_path,
        method="SCREENSHOT",
        evidence_ref="synthetic-shot",
        now=datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc),
    )
    return backfill.load_backfill(receipt_path)


def test_publication_receipt_rejects_invalid_nested_published_version() -> None:
    valid_sha = "a" * 64
    invalid_versions = [
        (
            "non_hex_source_commit",
            {"source_commit": "v1", "artifact_sha256": valid_sha},
        ),
        ("bad_source_commit_chars", {"source_commit": "z" * 12}),
        ("bad_artifact_sha256", {"artifact_sha256": "not-a-sha"}),
        ("short_artifact_sha256", {"artifact_sha256": "a" * 32}),
        ("ascii_string", "v1"),
        ("list_value", ["v1"]),
        ("none_value", None),
        ("empty_mapping", {}),
        ("unrelated_mapping", {"note": "v1"}),
    ]
    with tempfile.TemporaryDirectory() as td:
        tmp_path = Path(td)
        for label, bad_version in invalid_versions:
            base = _validated_verified_receipt(
                tmp_path, f"post-bad-version-{label}"
            )
            tampered = copy.deepcopy(base)
            tampered["published_version"] = copy.deepcopy(bad_version)
            exc = _assert_raises_value_error(
                lambda item=tampered: dual_draft_view.from_publication_receipt(item),
                contains="INVALID_PUBLICATION_RECEIPT: PUBLISHED_VERSION_INVALID",
            )
            if isinstance(bad_version, str):
                assert bad_version not in str(exc), (label, str(exc))
            assert "https://" not in str(exc), (label, str(exc))
            assert tampered["post_url"] not in str(exc), (label, str(exc))
            local_draft = {
                "entry_id": f"ld-{label}",
                "platform": "wechat_article",
                "account": "x-superplay-1024",
                "content_id": tampered["content_id"],
                "content_version": "v1",
                "local_state": "draft_ready",
                "timestamp": "2026-12-20T08:00:00+00:00",
            }
            _assert_raises_value_error(
                lambda item=tampered, local=local_draft: dual_draft_view.build_dual_draft_view(
                    local_drafts=[local],
                    backfills=[item],
                ),
                contains="INVALID_PUBLICATION_RECEIPT: PUBLISHED_VERSION_INVALID",
            )

        legacy = copy.deepcopy(
            _validated_verified_receipt(tmp_path, "post-legacy-artifact")
        )
        legacy.pop("published_version", None)
        legacy.pop("readback", None)
        legacy["status"] = "PUBLISHED_RECORDED"
        legacy["artifact_sha256"] = "c" * 64
        legacy_converted = dual_draft_view.from_publication_receipt(legacy)
        assert legacy_converted["content_version"] == "c" * 12, legacy_converted
        assert legacy_converted["data_source"] == "manual_backfill", legacy_converted
    print("[ok] invalid nested published_version fails closed before version comparison")


def test_converted_display_record_round_trip_stays_manual_backfill() -> None:
    with tempfile.TemporaryDirectory() as td:
        tmp_path = Path(td)
        receipt = _validated_verified_receipt(tmp_path, "post-round-trip-001")
        converted = dual_draft_view.from_publication_receipt(receipt)
        assert converted["data_source"] == "platform_readback", converted
        assert "schema" not in converted, converted

        raw_view = dual_draft_view.build_dual_draft_view(
            backfills=[receipt],
            as_of="2026-12-20T12:00:00+00:00",
        )
        raw_row = _find_row(raw_view, converted["entry_id"])
        _assert_row_contract(raw_row)
        assert raw_row["data_source"] == "platform_readback", raw_row
        assert raw_row["remote_state"] == "verified", raw_row

        converted_view = dual_draft_view.build_dual_draft_view(
            backfills=[converted],
            as_of="2026-12-20T12:00:00+00:00",
        )
        converted_row = _find_row(converted_view, converted["entry_id"])
        _assert_row_contract(converted_row)
        assert converted_row["data_source"] == "manual_backfill", converted_row
        assert converted_view["summary"]["by_data_source"]["platform_readback"] == 0, converted_view["summary"]
        assert converted_view["summary"]["by_data_source"]["manual_backfill"] == 1, converted_view["summary"]
    print("[ok] converted from_publication_receipt records are display-only and under-claim provenance")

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
    ("test_publication_receipt_rejects_failed_and_invalid_receipts", test_publication_receipt_rejects_failed_and_invalid_receipts),
    ("test_forged_backfill_data_source_is_not_trusted", test_forged_backfill_data_source_is_not_trusted),
    ("test_publication_receipt_rejects_invalid_nested_published_version", test_publication_receipt_rejects_invalid_nested_published_version),
    ("test_converted_display_record_round_trip_stays_manual_backfill", test_converted_display_record_round_trip_stays_manual_backfill),
]


def main() -> int:
    from test_harness import run_suite
    return run_suite(TESTS, 'dual draft view')


if __name__ == "__main__":
    sys.exit(main())
