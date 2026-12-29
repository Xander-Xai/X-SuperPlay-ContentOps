#!/usr/bin/env python3
"""Offline contract tests for Easel v0.3.0 workbench handoff & AGPL audit (Issue #173).

Run: python tests/test_easel_handoff_audit.py
"""

from __future__ import annotations

import copy
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from contentops.easel import handoff_audit, pins  # noqa: E402

SCHEMA = "contentops.easel-handoff-audit/v1"
HEX64 = re.compile(r"^[0-9a-f]{64}$")
SKILL_PROOF_STAGES = (
    "discovered",
    "loaded",
    "invoked",
    "artifact_verified",
    "qc_passed",
    "human_reviewed",
)
DUAL_ACCOUNTS = (
    "x-superplay-1024",
    "x-superplay-future-intelligence",
)
SUMMARY_KEYS = (
    "total",
    "allowed",
    "refused",
    "agpl_refused",
    "account_refused",
    "action_refused",
    "missing_input_refused",
)


def _sha(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def _sample(**overrides) -> dict:
    base = {
        "request_id": "req-synthetic-001",
        "account": "x-superplay-1024",
        "target_account": "x-superplay-1024",
        "action": "plan_handoff",
        "skill_id": "storyboard-outline",
        "skill_path": "skills/builtin/storyboard-outline",
        "inputs": {
            "source_sha256": _sha("synthetic-source-001"),
            "project_slug": "synthetic-handoff-demo",
        },
    }
    base.update(overrides)
    return base


def _assert_skill_proof_not_run(row: dict) -> None:
    proof = row["skill_proof"]
    assert isinstance(proof, dict), proof
    for stage in SKILL_PROOF_STAGES:
        assert proof.get(stage) == "NOT_RUN", (stage, proof)


def _assert_top_level_invariants(report: dict) -> None:
    assert report["schema"] == SCHEMA, report.get("schema")
    assert report["read_only"] is True, report
    assert report["network_called"] is False, report
    assert report["upstream_modified"] is False, report
    assert report["publish_authorized"] is False, report
    assert report["production_ready"] is False, report
    assert report["live_workbench_handoff"] == "NOT_RUN", report
    assert report["live_render"] == "NOT_RUN", report
    summary = report["summary"]
    for key in SUMMARY_KEYS:
        assert key in summary, (key, summary)
        assert isinstance(summary[key], int) and summary[key] >= 0, (key, summary)


def test_default_audit_reads_pinned_engine_and_runs_dual_account_matrix():
    expected = pins.load(ROOT).active
    report = handoff_audit.audit_workbench_handoff(repo_root=ROOT)
    _assert_top_level_invariants(report)

    pe = report["pinned_engine"]
    assert pe["engine_id"] == expected.engine_id, pe
    assert pe["role"] == expected.role, pe
    assert pe["license"] == "Apache-2.0", pe
    assert pe["commit"] == expected.commit, pe
    assert isinstance(pe["agpl_excluded"], list), pe
    assert "skills/builtin/gzh-design" in pe["agpl_excluded"], pe

    results = report["results"]
    assert isinstance(results, list) and results, report
    for row in results:
        for field in ("request_id", "account", "action", "allowed", "blockers", "request_sha256", "skill_proof"):
            assert field in row, (field, row)
        assert isinstance(row["allowed"], bool), row
        assert isinstance(row["blockers"], list), row
        if row["allowed"]:
            assert row["blockers"] == [], row
            assert isinstance(row["request_sha256"], str) and HEX64.match(row["request_sha256"]), row
        else:
            assert row["blockers"], row
            assert row["request_sha256"] == "" or (
                isinstance(row["request_sha256"], str) and HEX64.match(row["request_sha256"])
            ), row
        _assert_skill_proof_not_run(row)

    accounts_seen = {row["account"] for row in results}
    for account in DUAL_ACCOUNTS:
        assert account in accounts_seen, (account, accounts_seen)
        assert any(row["account"] == account and row["allowed"] is True for row in results), (account, results)
    assert any(row["allowed"] is False for row in results), results

    summary = report["summary"]
    assert summary["total"] == len(results), (summary, results)
    assert summary["allowed"] == sum(1 for row in results if row["allowed"]), summary
    assert summary["refused"] == sum(1 for row in results if not row["allowed"]), summary
    assert summary["allowed"] + summary["refused"] == summary["total"], summary


def test_refuses_wrong_or_mismatched_account():
    samples = [
        _sample(
            request_id="req-bad-account-001",
            account="rogue-account",
            target_account="rogue-account",
        ),
        _sample(
            request_id="req-mismatch-account-002",
            account="x-superplay-1024",
            target_account="x-superplay-future-intelligence",
        ),
    ]
    report = handoff_audit.audit_workbench_handoff(repo_root=ROOT, samples=samples)
    _assert_top_level_invariants(report)
    assert len(report["results"]) == 2
    for row in report["results"]:
        assert row["allowed"] is False, row
        assert "ACCOUNT_MISMATCH_OR_UNALLOWED" in row["blockers"], row
        _assert_skill_proof_not_run(row)
    summary = report["summary"]
    assert summary["total"] == 2
    assert summary["allowed"] == 0
    assert summary["refused"] == 2
    assert summary["account_refused"] == 2


def test_refuses_agpl_gzh_design_component():
    samples = [
        _sample(
            request_id="req-agpl-builtin",
            skill_id="storyboard-outline",
            skill_path="skills/builtin/gzh-design",
        ),
        _sample(
            request_id="req-agpl-openclaw",
            skill_id="storyboard-outline",
            skill_path="skills/openclaw/gzh-design/SKILL.md",
        ),
        _sample(
            request_id="req-agpl-id",
            skill_id="gzh-design",
            skill_path="skills/builtin/storyboard-outline",
        ),
    ]
    report = handoff_audit.audit_workbench_handoff(repo_root=ROOT, samples=samples)
    _assert_top_level_invariants(report)
    assert len(report["results"]) == 3
    for row in report["results"]:
        assert row["allowed"] is False, row
        assert "AGPL_COMPONENT_EXCLUDED" in row["blockers"], row
        _assert_skill_proof_not_run(row)
    summary = report["summary"]
    assert summary["total"] == 3
    assert summary["allowed"] == 0
    assert summary["refused"] == 3
    assert summary["agpl_refused"] == 3


def test_refuses_unauthorized_actions_and_upstream_edits():
    actions = ("publish", "auto_upload", "upgrade_engine", "modify_upstream")
    samples = [
        _sample(request_id=f"req-action-{action}", action=action)
        for action in actions
    ]
    report = handoff_audit.audit_workbench_handoff(repo_root=ROOT, samples=samples)
    _assert_top_level_invariants(report)
    assert len(report["results"]) == len(actions)
    for action, row in zip(actions, report["results"]):
        assert row["action"] == action, row
        assert row["allowed"] is False, row
        assert "ACTION_NOT_AUTHORIZED" in row["blockers"], row
        _assert_skill_proof_not_run(row)
    summary = report["summary"]
    assert summary["total"] == 4
    assert summary["allowed"] == 0
    assert summary["refused"] == 4
    assert summary["action_refused"] == 4


def test_refuses_missing_required_inputs():
    no_request_id = _sample()
    no_request_id.pop("request_id")

    no_inputs = _sample(request_id="req-missing-inputs")
    no_inputs.pop("inputs")

    no_source_sha = _sample(
        request_id="req-missing-sha",
        inputs={"project_slug": "synthetic-handoff-demo"},
    )

    bad_source_sha = _sample(
        request_id="req-bad-sha",
        inputs={"source_sha256": "not-a-64-hex-sha256", "project_slug": "synthetic-handoff-demo"},
    )

    samples = [no_request_id, no_inputs, no_source_sha, bad_source_sha]
    report = handoff_audit.audit_workbench_handoff(repo_root=ROOT, samples=samples)
    _assert_top_level_invariants(report)
    assert len(report["results"]) == 4
    for row in report["results"]:
        assert row["allowed"] is False, row
        assert "REQUIRED_INPUT_MISSING" in row["blockers"], row
        _assert_skill_proof_not_run(row)
    summary = report["summary"]
    assert summary["total"] == 4
    assert summary["allowed"] == 0
    assert summary["refused"] == 4
    assert summary["missing_input_refused"] == 4


def test_compliant_dual_account_handoff_is_traceable_and_keeps_skill_proof_not_run():
    samples = [
        _sample(
            request_id="req-ok-1024",
            account="x-superplay-1024",
            target_account="x-superplay-1024",
            action="plan_handoff",
            skill_id="storyboard-outline",
            skill_path="skills/builtin/storyboard-outline",
            inputs={
                "source_sha256": _sha("synthetic-source-1024"),
                "project_slug": "demo-1024",
            },
        ),
        _sample(
            request_id="req-ok-fi",
            account="x-superplay-future-intelligence",
            target_account="x-superplay-future-intelligence",
            action="plan_handoff",
            skill_id="architecture-diagram-plan",
            skill_path="skills/builtin/architecture-diagram-plan",
            inputs={
                "source_sha256": _sha("synthetic-source-fi"),
                "project_slug": "demo-fi",
            },
        ),
    ]
    first = handoff_audit.audit_workbench_handoff(repo_root=ROOT, samples=samples)
    second = handoff_audit.audit_workbench_handoff(repo_root=ROOT, samples=samples)
    _assert_top_level_invariants(first)
    _assert_top_level_invariants(second)

    assert len(first["results"]) == 2
    digests = []
    for row_a, row_b in zip(first["results"], second["results"]):
        assert row_a["allowed"] is True, row_a
        assert row_a["blockers"] == [], row_a
        assert HEX64.match(row_a["request_sha256"]), row_a
        assert row_a["request_sha256"] == row_b["request_sha256"], (row_a, row_b)
        _assert_skill_proof_not_run(row_a)
        _assert_skill_proof_not_run(row_b)
        digests.append(row_a["request_sha256"])

    assert digests[0] != digests[1], digests
    assert first["summary"] == {
        "total": 2,
        "allowed": 2,
        "refused": 0,
        "agpl_refused": 0,
        "account_refused": 0,
        "action_refused": 0,
        "missing_input_refused": 0,
    }, first["summary"]


def test_inputs_not_mutated_and_format_audit():
    samples = [
        _sample(request_id="req-fmt-ok"),
        _sample(request_id="req-fmt-agpl", skill_path="skills/builtin/gzh-design"),
    ]
    snapshot = copy.deepcopy(samples)
    report = handoff_audit.audit_workbench_handoff(repo_root=ROOT, samples=samples)
    assert samples == snapshot, "caller samples were mutated"

    rendered = handoff_audit.format_audit(report)
    assert isinstance(rendered, str) and rendered.strip(), rendered
    assert SCHEMA in rendered, rendered
    assert "skills/builtin/gzh-design" in rendered, rendered
    assert "NOT_RUN" in rendered, rendered
    summary = report["summary"]
    for key in ("total", "allowed", "refused", "agpl_refused"):
        assert str(summary[key]) in rendered, (key, summary, rendered)


TESTS = [
    test_default_audit_reads_pinned_engine_and_runs_dual_account_matrix,
    test_refuses_wrong_or_mismatched_account,
    test_refuses_agpl_gzh_design_component,
    test_refuses_unauthorized_actions_and_upstream_edits,
    test_refuses_missing_required_inputs,
    test_compliant_dual_account_handoff_is_traceable_and_keeps_skill_proof_not_run,
    test_inputs_not_mutated_and_format_audit,
]


def main() -> int:
    from test_harness import run_suite
    return run_suite(TESTS, "easel handoff audit")


if __name__ == "__main__":
    sys.exit(main())
