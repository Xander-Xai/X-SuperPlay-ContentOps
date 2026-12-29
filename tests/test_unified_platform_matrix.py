#!/usr/bin/env python3
"""Offline TDD tests for the unified read-only platform matrix (Issue #520).

Everything here is deterministic and offline: no network, no credentials, no
browser profiles, and no external uploader invocations.

Run: python tests/test_unified_platform_matrix.py
"""

from __future__ import annotations

import contextlib
import copy
import io
import json
import sys
from pathlib import Path
from typing import Any, Callable, List, Tuple

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import platform_matrix  # noqa: E402
from contentops.platforms import unified_matrix  # noqa: E402

VIDEO_IDS = (
    "douyin", "shipinhao", "xiaohongshu_video", "bilibili", "kuaishou", "youtube",
)
IMMEDIATE_VIDEO_IDS = ("douyin", "xiaohongshu_video", "bilibili", "kuaishou", "youtube")
GRAPHIC_ROW_IDS = (
    "wechat_article", "zhihu", "csdn", "x_short_post", "x_article",
    "juejin", "toutiao", "weibo",
)
EXCLUDED_IDS = ("xiaohongshu_image", "tiktok", "instagram_reels", "weibo_video")


def _live_matrix(**kwargs: Any) -> dict:
    return unified_matrix.build_unified_matrix(repo_root=ROOT, **kwargs)


def _by_row_id(matrix: dict) -> dict[str, dict]:
    rows = matrix["rows"]
    assert len({r["row_id"] for r in rows}) == len(rows), [r.get("row_id") for r in rows]
    return {r["row_id"]: r for r in rows}


def _excluded_ids(matrix: dict) -> set[str]:
    return {e.get("platform_id") or e.get("row_id") for e in matrix["excluded"]}


def _collect_basis_values(node: Any) -> list[Any]:
    found: list[Any] = []
    if isinstance(node, dict):
        for key, value in node.items():
            if isinstance(key, str) and "basis" in key:
                found.append(value)
            else:
                found.extend(_collect_basis_values(value))
    elif isinstance(node, list):
        for item in node:
            found.extend(_collect_basis_values(item))
    return found


# --------------------------------------------------------------------- tests


def test_coverage_and_x_split() -> None:
    matrix = _live_matrix()
    assert matrix["schema"] == "contentops.unified-platform-matrix/v1"
    assert matrix["read_only"] is True
    assert matrix["network_called"] is False
    assert matrix["registry_modified"] is False

    by_id = _by_row_id(matrix)
    assert len(matrix["rows"]) == 14, len(matrix["rows"])
    assert set(GRAPHIC_ROW_IDS) <= set(by_id), sorted(by_id)
    assert set(VIDEO_IDS) <= set(by_id), sorted(by_id)

    short = by_id["x_short_post"]
    assert short["platform_id"] == "x"
    assert short["content_kind"] == "X_SHORT_POST"
    assert short["publish_semantics"] == "manual_only"
    assert short["max_allowed_action"] == "manual_package"

    article = by_id["x_article"]
    assert article["platform_id"] == "x"
    assert article["content_kind"] == "X_ARTICLE"
    assert article["publish_semantics"] == "draft_only"
    assert any("wechatsync:x" in ch for ch in article["channels"]), article["channels"]

    assert _excluded_ids(matrix) == set(EXCLUDED_IDS)
    assert len(matrix["excluded"]) == 4


def test_x_article_does_not_leak_to_short_post() -> None:
    by_id = _by_row_id(_live_matrix())
    short = by_id["x_short_post"]
    assert short["channels"] == ["manual_package"], short["channels"]
    assert "wechatsync:x" not in short["channels"]
    assert short["risk_level"] == "LOW"
    assert short["max_allowed_action"] == "manual_package"
    assert "wechatsync:x" in by_id["x_article"]["channels"]


def test_registry_status_not_upgraded_and_unregistered_explicit() -> None:
    matrix = _live_matrix()
    by_id = _by_row_id(matrix)

    assert by_id["x_short_post"]["registry_status"] == "INTEGRATED"
    assert by_id["x_article"]["registry_status"] == "INTEGRATED"
    assert by_id["x_short_post"]["registry_row_present"] is True
    assert by_id["x_article"]["registry_row_present"] is True

    registered_non_x = [
        "wechat_article", "zhihu", "csdn",
        "douyin", "shipinhao", "xiaohongshu_video", "bilibili", "youtube",
    ]
    for row_id in registered_non_x:
        assert by_id[row_id]["registry_row_present"] is True, row_id
        assert by_id[row_id]["registry_status"] == "PLANNED", (row_id, by_id[row_id]["registry_status"])

    for row_id in ("juejin", "kuaishou"):
        row = by_id[row_id]
        assert row["registry_status"] == "UNREGISTERED", row
        assert row["registry_row_present"] is False, row
        assert "UNREGISTERED_PLATFORM" in row["blocker_codes"], row


def test_unknown_metadata_stays_unknown() -> None:
    live = _live_matrix()
    live_by_id = _by_row_id(live)
    for row in live["rows"]:
        assert row["rate_limit"] == "unknown", (row["row_id"], row.get("rate_limit"))
    for vid in VIDEO_IDS:
        assert live_by_id[vid]["verified_at"] == "unknown", live_by_id[vid]

    graphic_rows = [{
        "platform_id": "zhihu",
        "display_name": "Synthetic Zhihu",
        "registry_row": True,
        "native_format": "markdown",
        "title_max_hard": 100,
        "body_max_hard": 100000,
        "channels": ["wechatsync:zhihu"],
        "api_publish_path": False,
        "api_draft_path": True,
        "rules_provenance": {},
        "allowed_accounts": ["acct-synth"],
        # Deliberately omit title_max_hard_basis, body_max_hard_basis, rate_limit.
    }]
    video_rows = [{
        "platform_id": "douyin",
        "display_name": "Synthetic Douyin",
        "registry_row": True,
        "aspect": "9:16",
        "title_hard": 55,
        "uploader": "sau:douyin:upload-video",
    }]
    video_raw_specs = {
        "douyin": {"platform_id": "douyin", "publish_semantics": "immediate"},
    }
    registry_rows = {
        "zhihu": {"platform_id": "zhihu", "status": "PLANNED", "accounts": [], "publish_mode": "DRAFT_ONLY"},
        "douyin": {"platform_id": "douyin", "status": "PLANNED", "accounts": [], "publish_mode": "NOT_IMPLEMENTED"},
    }
    matrix = unified_matrix.build_unified_matrix(
        repo_root=ROOT,
        graphic_rows=graphic_rows,
        video_rows=video_rows,
        video_raw_specs=video_raw_specs,
        registry_rows=registry_rows,
    )
    by_id = _by_row_id(matrix)
    zhihu = by_id["zhihu"]
    assert zhihu["verified_at"] == "unknown", zhihu
    assert zhihu["review_due_at"] == "unknown", zhihu
    assert zhihu["rate_limit"] == "unknown", zhihu

    douyin = by_id["douyin"]
    assert douyin["verified_at"] == "unknown", douyin
    assert douyin["review_due_at"] == "unknown", douyin
    assert douyin["rate_limit"] == "unknown", douyin

    basis_values = _collect_basis_values(zhihu) + _collect_basis_values(douyin)
    assert basis_values, (zhihu, douyin)
    assert all(v == "unknown" for v in basis_values), basis_values


def test_video_immediate_publish_risk_and_draft_grant_block() -> None:
    by_id = _by_row_id(_live_matrix(grant_scope="draft_only"))
    for vid in IMMEDIATE_VIDEO_IDS:
        row = by_id[vid]
        assert row["publish_semantics"] == "immediate", (vid, row)
        assert row["risk_level"] == "HIGH", (vid, row)
        assert row["draft_grant_blocked"] is True, (vid, row)
        assert row["max_allowed_action"] == "local_package_only", (vid, row)
        assert "IMMEDIATE_PUBLISH_RISK" in row["blocker_codes"], (vid, row)
        assert "DRAFT_GRANT_FORBIDS_IMMEDIATE_PUBLISH" in row["blocker_codes"], (vid, row)
        assert row["auto_retry_allowed"] is False, (vid, row)


def test_shipinhao_draft_blocked_while_unverified() -> None:
    row = _by_row_id(_live_matrix())["shipinhao"]
    assert row["publish_semantics"] == "immediate_or_draft", row
    assert row["draft_grant_blocked"] is True, row
    assert row["max_allowed_action"] == "local_package_only", row
    assert "PLATFORM_DRAFT_NOT_VERIFIED" in row["blocker_codes"], row


def test_wechat_article_draft_only_requires_m1_auth() -> None:
    row = _by_row_id(_live_matrix())["wechat_article"]
    assert row["registry_status"] == "PLANNED", row
    assert row["publish_semantics"] == "draft_only", row
    assert row["max_allowed_action"] == "draft_only", row
    assert "M1_AUTHORIZATION_REQUIRED" in row["blocker_codes"], row
    assert row["evidence_state"] == "NOT_RUN", row


def test_account_mismatch_blocks_row() -> None:
    live_by_id = _by_row_id(_live_matrix(account="wrong-account-slug"))
    assert "ACCOUNT_MISMATCH" in live_by_id["wechat_article"]["blocker_codes"]
    assert live_by_id["wechat_article"]["max_allowed_action"] == "blocked"

    graphic_rows = [
        {
            "platform_id": "wechat_article",
            "display_name": "WeChat synthetic",
            "registry_row": True,
            "channels": ["wechatpy:draft"],
            "api_draft_path": True,
            "allowed_accounts": ["acct-allowed"],
        },
        {
            "platform_id": "zhihu",
            "display_name": "Zhihu synthetic",
            "registry_row": True,
            "channels": ["wechatsync:zhihu"],
            "api_draft_path": True,
            "allowed_accounts": [],
        },
    ]
    registry_rows = {
        "wechat_article": {
            "platform_id": "wechat_article", "status": "PLANNED", "accounts": [], "publish_mode": "DRAFT_ONLY",
        },
        "zhihu": {
            "platform_id": "zhihu", "status": "PLANNED",
            "accounts": ["registry-bound-acct"], "publish_mode": "DRAFT_ONLY",
        },
    }
    mismatch = unified_matrix.build_unified_matrix(
        repo_root=ROOT,
        graphic_rows=graphic_rows,
        video_rows=[],
        registry_rows=registry_rows,
        account="other-acct",
    )
    m_by_id = _by_row_id(mismatch)
    for row_id in ("wechat_article", "zhihu"):
        row = m_by_id[row_id]
        assert "ACCOUNT_MISMATCH" in row["blocker_codes"], row
        assert row["max_allowed_action"] == "blocked", row

    allowed = unified_matrix.build_unified_matrix(
        repo_root=ROOT,
        graphic_rows=graphic_rows,
        video_rows=[],
        registry_rows=registry_rows,
        account="acct-allowed",
    )
    assert "ACCOUNT_MISMATCH" not in _by_row_id(allowed)["wechat_article"]["blocker_codes"]


def test_unknown_remote_outcome_no_auto_retry() -> None:
    row = _by_row_id(_live_matrix(live_outcomes={"wechat_article": "unknown"}))["wechat_article"]
    assert row["outcome_state"] == "unknown", row
    assert "OUTCOME_UNKNOWN_MANUAL_RECONCILE" in row["blocker_codes"], row
    assert row["auto_retry_allowed"] is False, row
    assert row["fallback_action"] and str(row["fallback_action"]).strip(), row


def test_synthetic_inputs_do_not_mutate_and_format_table() -> None:
    graphic_rows = [{
        "platform_id": "csdn",
        "display_name": "CSDN synthetic",
        "registry_row": True,
        "channels": ["wechatsync:csdn"],
        "api_draft_path": True,
        "allowed_accounts": ["acct-a"],
        "rules_provenance": {"verified_at": "2026-12-24"},
    }]
    video_rows = [{
        "platform_id": "bilibili",
        "display_name": "Bilibili synthetic",
        "registry_row": True,
        "uploader": "sau:bilibili:upload-video",
    }]
    video_raw_specs = {
        "bilibili": {"platform_id": "bilibili", "publish_semantics": "immediate"},
    }
    graphic_excluded = [{"platform_id": "xiaohongshu_image", "reason": "synthetic exclusion"}]
    video_excluded = [{"platform_id": "tiktok", "reason": "synthetic exclusion"}]
    registry_rows = {
        "csdn": {"platform_id": "csdn", "status": "PLANNED", "accounts": [], "publish_mode": "DRAFT_ONLY"},
        "bilibili": {"platform_id": "bilibili", "status": "PLANNED", "accounts": [], "publish_mode": "NOT_IMPLEMENTED"},
    }
    live_outcomes = {"csdn": "unknown"}

    inputs = {
        "graphic_rows": graphic_rows,
        "video_rows": video_rows,
        "video_raw_specs": video_raw_specs,
        "graphic_excluded": graphic_excluded,
        "video_excluded": video_excluded,
        "registry_rows": registry_rows,
        "live_outcomes": live_outcomes,
    }
    snapshot = copy.deepcopy(inputs)
    matrix = unified_matrix.build_unified_matrix(repo_root=ROOT, **inputs)
    assert inputs == snapshot, "synthetic inputs were mutated in place"

    assert isinstance(matrix["summary"], dict), matrix.get("summary")
    summary = matrix["summary"]
    total_count = summary.get("total", summary.get("rows"))
    assert total_count == len(matrix["rows"]), summary
    assert summary["excluded"] == len(matrix["excluded"]), summary

    table = unified_matrix.format_table(matrix)
    assert isinstance(table, str) and table.strip(), table
    for token in ("row_id", "registry_status", "risk_level", "evidence_state", "excluded"):
        assert token in table, (token, table)


def test_row_contract_fields_and_supports_draft() -> None:
    live = _live_matrix()
    by_id = _by_row_id(live)
    for row in live["rows"]:
        rid = row["row_id"]
        assert isinstance(row.get("rollback_note"), str) and row["rollback_note"].strip(), row
        assert isinstance(row.get("source_refs"), list) and row["source_refs"], row
        has_registry_ref = "config/registry/platforms.json" in row["source_refs"]
        assert has_registry_ref == (row["registry_row_present"] is True), row
        assert isinstance(row.get("requires"), list), row
        assert isinstance(row.get("registry_accounts"), list), row
        assert isinstance(row.get("supports_draft"), bool), (rid, row)

    assert by_id["shipinhao"]["supports_draft"] is True
    assert by_id["douyin"]["supports_draft"] is False
    assert by_id["x_short_post"]["supports_draft"] is False
    for row in live["rows"]:
        if row["track"] == "VIDEO":
            assert "rules_provenance" not in row, row


def test_x_article_limits_unknown_and_null_limits_normalized() -> None:
    live_by_id = _by_row_id(_live_matrix())
    article_limits = live_by_id["x_article"]["limits"]
    assert article_limits, article_limits
    assert all(v == "unknown" for v in article_limits.values()), article_limits

    matrix = unified_matrix.build_unified_matrix(
        repo_root=ROOT,
        graphic_rows=[{
            "platform_id": "zhihu",
            "display_name": "Synthetic Zhihu",
            "channels": ["wechatsync:zhihu"],
            "title_max_hard": None,
        }],
        video_rows=[{
            "platform_id": "douyin",
            "display_name": "Synthetic Douyin",
            "uploader": "sau:douyin:upload-video",
        }],
        video_raw_specs={
            "douyin": {
                "platform_id": "douyin",
                "publish_semantics": "immediate",
                "max_duration_s": None,
            },
        },
        registry_rows={},
    )
    by_id = _by_row_id(matrix)
    zhihu_limits = by_id["zhihu"]["limits"]
    douyin_limits = by_id["douyin"]["limits"]
    assert zhihu_limits["title_max_hard"] == "unknown", zhihu_limits
    assert douyin_limits["max_duration_s"] == "unknown", douyin_limits
    assert all(v is not None for v in zhihu_limits.values()), zhihu_limits
    assert all(v is not None for v in douyin_limits.values()), douyin_limits


def test_unverified_outcome_claim_cannot_override_evidence_state() -> None:
    row = _by_row_id(_live_matrix(live_outcomes={"wechat_article": "PUBLISHED"}))["wechat_article"]
    assert row["evidence_state"] == "NOT_RUN", row
    assert row["outcome_state"] == "unverified_claim_ignored", row
    assert "UNVERIFIED_OUTCOME_CLAIM" in row["blocker_codes"], row
    assert row["auto_retry_allowed"] is False, row


def test_wechat_readback_and_account_binding_flags() -> None:
    wechat = _by_row_id(_live_matrix())["wechat_article"]
    assert "M1_READBACK_REQUIRED" in wechat["blocker_codes"], wechat
    assert "readback" in wechat["fallback_action"], wechat

    by_id = _by_row_id(_live_matrix(account="x-superplay-1024"))
    assert "REGISTRY_ACCOUNT_NOT_BOUND" in by_id["x_article"]["blocker_codes"], by_id["x_article"]
    assert "ACCOUNT_ALLOWLIST_UNDECLARED" in by_id["douyin"]["blocker_codes"], by_id["douyin"]


def test_cli_filtered_summary_and_table_columns() -> None:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = platform_matrix.main(["--track", "video", "--platform", "douyin", "--json"])
    assert rc == 0, rc
    payload = json.loads(buf.getvalue())
    assert payload["summary"] == {
        "total": 1,
        "graphic": 0,
        "video": 1,
        "excluded": 3,
        "unregistered": 0,
        "immediate_publish_risk": 1,
        "draft_blocked": 1,
    }, payload["summary"]

    table = unified_matrix.format_table(_live_matrix())
    assert "publish_semantics" in table, table
    assert "rollback_note" in table, table


TESTS: List[Tuple[str, Callable[[], None]]] = [
    (name, obj) for name, obj in sorted(globals().items())
    if name.startswith("test_") and callable(obj)
]


def main() -> int:
    from test_harness import run_suite
    return run_suite(TESTS, 'unified platform matrix')


if __name__ == "__main__":
    sys.exit(main())
