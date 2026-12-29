"""TDD tests for OSS-02 (Issue #521): WeChat GZH M1 single-account readiness preflight.

All fixtures are synthetic and redacted. Zero network, zero credentials, zero
real accounts. Preflight evaluation is strictly read-only, never authorizes
publication or mass-send, and never generalizes a single-account verdict to
other accounts.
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

from contentops.gzh import m1_readiness  # noqa: E402
from contentops.platforms import draft_attempts  # noqa: E402

SCHEMA = "contentops.gzh-m1-readiness/v1"
PLATFORM = "wechat_article"
PRIMARY_ACCOUNT = "x-superplay-1024"
OTHER_ACCOUNT = "x-superplay-future-intelligence"
REQUIRED_STAGES = ("M1-A", "M1-B", "M1-C", "M1-D", "M1-E")
ALLOWED_STAGE_STATUSES = {"PASS", "BLOCKED", "NOT_RUN"}


def _valid_precopy(account: str = PRIMARY_ACCOUNT, version: str = "v1") -> dict:
    return {
        "status": "approved",
        "signed": True,
        "reviewer": "owner",
        "account": account,
        "content_version": version,
        "research_sha256": "a" * 64,
    }


def _valid_grill(account: str = PRIMARY_ACCOUNT, version: str = "v1") -> dict:
    return {
        "status": "confirmed",
        "signed": True,
        "reviewer": "owner",
        "account": account,
        "content_version": version,
        "research_sha256": "a" * 64,
    }


def _valid_media_rights(account: str = PRIMARY_ACCOUNT, version: str = "v1") -> dict:
    return {
        "status": "approved",
        "reviewed": True,
        "reviewer": "owner",
        "account": account,
        "content_version": version,
        "rights_cleared": True,
    }


def _valid_execute_grant(account: str = PRIMARY_ACCOUNT, version: str = "v1") -> dict:
    return {
        "authorized": True,
        "scope": "draft_only",
        "platform": PLATFORM,
        "account": account,
        "content_version": version,
        "approved_by": "owner",
        "mass_send_allowed": False,
    }


def _assert_common_invariants(report: dict, *, account: str, content_version: str) -> None:
    assert report["schema"] == SCHEMA, report
    assert report["platform"] == PLATFORM, report
    assert report["account"] == account, report
    assert report["content_version"] == content_version, report
    assert report["read_only"] is True, report
    assert report["network_called"] is False, report
    assert report["publish_authorized"] is False, report
    assert report["production_ready"] is False, report
    assert report["mass_send_allowed"] is False, report
    assert report["single_account_scope_only"] is True, report
    assert report["other_accounts_accepted"] is False, report
    assert isinstance(report["ready_for_execute"], bool), report
    assert report["live_acceptance_status"] in {"NOT_RUN", "PENDING", "BLOCKED"}, report
    assert isinstance(report["missing_items"], list), report
    assert isinstance(report["blockers"], list), report

    stages = report["stages"]
    assert isinstance(stages, dict) and set(stages.keys()) == set(REQUIRED_STAGES), stages
    for stage_id in REQUIRED_STAGES:
        entry = stages[stage_id]
        assert entry["status"] in ALLOWED_STAGE_STATUSES, (stage_id, entry)
        assert isinstance(entry["missing"], list), (stage_id, entry)


def _snapshot_tree(root: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(root)): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_missing_items_only_without_live_approval() -> None:
    report = m1_readiness.evaluate_m1_readiness(
        account=PRIMARY_ACCOUNT,
        content_version="v1",
    )
    _assert_common_invariants(report, account=PRIMARY_ACCOUNT, content_version="v1")
    assert report["ready_for_execute"] is False, report
    assert report["live_acceptance_status"] == "NOT_RUN", report
    assert report["stages"]["M1-C"]["status"] in {"BLOCKED", "NOT_RUN"}, report["stages"]
    assert report["stages"]["M1-D"]["status"] == "NOT_RUN", report["stages"]
    assert report["stages"]["M1-E"]["status"] == "NOT_RUN", report["stages"]

    missing_joined = " | ".join(report["missing_items"]).casefold()
    assert report["missing_items"], report
    assert "precopy" in missing_joined, report["missing_items"]
    assert "grill" in missing_joined, report["missing_items"]
    assert ("media" in missing_joined or "rights" in missing_joined), report["missing_items"]
    assert "grant" in missing_joined, report["missing_items"]
    print("[ok] missing items reported without live approval")


def test_rejects_unresolved_issue_56_rights_material() -> None:
    report = m1_readiness.evaluate_m1_readiness(
        account=PRIMARY_ACCOUNT,
        content_version="v1",
        content_rights_source="issue-56-gzh-thinktank-unresolved",
        precopy_research=_valid_precopy(),
        creator_grill=_valid_grill(),
        media_rights_review=_valid_media_rights(),
        execute_grant=_valid_execute_grant(),
    )
    _assert_common_invariants(report, account=PRIMARY_ACCOUNT, content_version="v1")
    assert "RIGHTS_UNRESOLVED_ISSUE_56_EXCLUDED" in report["blockers"], report["blockers"]
    assert report["stages"]["M1-A"]["status"] == "BLOCKED", report["stages"]["M1-A"]
    assert report["ready_for_execute"] is False, report
    print("[ok] unresolved Issue #56 rights material blocked")


def test_rejects_invalid_or_multi_account() -> None:
    for bad_account in ("", "unknown-acct", f"{PRIMARY_ACCOUNT},{OTHER_ACCOUNT}"):
        report = m1_readiness.evaluate_m1_readiness(
            account=bad_account,
            content_version="v1",
            precopy_research=_valid_precopy(),
            creator_grill=_valid_grill(),
            media_rights_review=_valid_media_rights(),
            execute_grant=_valid_execute_grant(),
        )
        _assert_common_invariants(report, account=bad_account, content_version="v1")
        assert "ACCOUNT_NOT_ALLOWED_FOR_M1" in report["blockers"], (bad_account, report["blockers"])
        assert report["ready_for_execute"] is False, (bad_account, report)
    print("[ok] invalid and multi-account targets rejected")


def test_version_or_account_drift_invalidates_m1_a_and_m1_b() -> None:
    version_drift = m1_readiness.evaluate_m1_readiness(
        account=PRIMARY_ACCOUNT,
        content_version="v2",
        precopy_research=_valid_precopy(account=PRIMARY_ACCOUNT, version="v1"),
        creator_grill=_valid_grill(account=PRIMARY_ACCOUNT, version="v1"),
        media_rights_review=_valid_media_rights(account=PRIMARY_ACCOUNT, version="v1"),
        execute_grant=_valid_execute_grant(account=PRIMARY_ACCOUNT, version="v2"),
    )
    _assert_common_invariants(version_drift, account=PRIMARY_ACCOUNT, content_version="v2")
    assert version_drift["ready_for_execute"] is False, version_drift
    assert any("VERSION" in b and "MISMATCH" in b for b in version_drift["blockers"]), version_drift["blockers"]
    assert version_drift["stages"]["M1-A"]["status"] == "BLOCKED", version_drift["stages"]
    assert version_drift["stages"]["M1-B"]["status"] == "BLOCKED", version_drift["stages"]

    account_drift = m1_readiness.evaluate_m1_readiness(
        account=OTHER_ACCOUNT,
        content_version="v1",
        precopy_research=_valid_precopy(account=PRIMARY_ACCOUNT, version="v1"),
        creator_grill=_valid_grill(account=PRIMARY_ACCOUNT, version="v1"),
        media_rights_review=_valid_media_rights(account=PRIMARY_ACCOUNT, version="v1"),
        execute_grant=_valid_execute_grant(account=OTHER_ACCOUNT, version="v1"),
    )
    _assert_common_invariants(account_drift, account=OTHER_ACCOUNT, content_version="v1")
    assert account_drift["ready_for_execute"] is False, account_drift
    assert any("ACCOUNT" in b and "MISMATCH" in b for b in account_drift["blockers"]), account_drift["blockers"]
    assert account_drift["stages"]["M1-A"]["status"] == "BLOCKED", account_drift["stages"]
    assert account_drift["stages"]["M1-B"]["status"] == "BLOCKED", account_drift["stages"]
    print("[ok] version and account drift invalidate M1-A and M1-B")


def test_ready_for_execute_requires_explicit_draft_only_grant_and_blocks_mass_send() -> None:
    publish_grant = _valid_execute_grant()
    publish_grant["scope"] = "publish"
    publish_report = m1_readiness.evaluate_m1_readiness(
        account=PRIMARY_ACCOUNT,
        content_version="v1",
        precopy_research=_valid_precopy(),
        creator_grill=_valid_grill(),
        media_rights_review=_valid_media_rights(),
        execute_grant=publish_grant,
    )
    _assert_common_invariants(publish_report, account=PRIMARY_ACCOUNT, content_version="v1")
    assert "DRAFT_ONLY_SCOPE_REQUIRED" in publish_report["blockers"], publish_report["blockers"]
    assert publish_report["ready_for_execute"] is False, publish_report

    mass_send_grant = _valid_execute_grant()
    mass_send_grant["mass_send_allowed"] = True
    mass_send_report = m1_readiness.evaluate_m1_readiness(
        account=PRIMARY_ACCOUNT,
        content_version="v1",
        precopy_research=_valid_precopy(),
        creator_grill=_valid_grill(),
        media_rights_review=_valid_media_rights(),
        execute_grant=mass_send_grant,
    )
    _assert_common_invariants(mass_send_report, account=PRIMARY_ACCOUNT, content_version="v1")
    assert "MASS_SEND_FORBIDDEN" in mass_send_report["blockers"], mass_send_report["blockers"]
    assert mass_send_report["ready_for_execute"] is False, mass_send_report

    ready_report = m1_readiness.evaluate_m1_readiness(
        account=PRIMARY_ACCOUNT,
        content_version="v1",
        precopy_research=_valid_precopy(),
        creator_grill=_valid_grill(),
        media_rights_review=_valid_media_rights(),
        execute_grant=_valid_execute_grant(),
    )
    _assert_common_invariants(ready_report, account=PRIMARY_ACCOUNT, content_version="v1")
    assert ready_report["ready_for_execute"] is True, ready_report
    assert ready_report["live_acceptance_status"] == "NOT_RUN", ready_report
    assert ready_report["publish_authorized"] is False, ready_report
    assert ready_report["other_accounts_accepted"] is False, ready_report
    assert ready_report["stages"]["M1-A"]["status"] == "PASS", ready_report["stages"]
    assert ready_report["stages"]["M1-B"]["status"] == "PASS", ready_report["stages"]
    print("[ok] explicit draft_only grant required; mass-send and publish refused")


def test_unknown_attempt_or_state_root_blocks_replay() -> None:
    unknown_state_report = m1_readiness.evaluate_m1_readiness(
        account=PRIMARY_ACCOUNT,
        content_version="v1",
        precopy_research=_valid_precopy(),
        creator_grill=_valid_grill(),
        media_rights_review=_valid_media_rights(),
        execute_grant=_valid_execute_grant(),
        draft_attempt_state={"status": "unknown"},
    )
    _assert_common_invariants(unknown_state_report, account=PRIMARY_ACCOUNT, content_version="v1")
    assert "RECONCILIATION_REQUIRED_NO_RETRY" in unknown_state_report["blockers"], unknown_state_report["blockers"]
    assert unknown_state_report["ready_for_execute"] is False, unknown_state_report

    with tempfile.TemporaryDirectory(prefix="gzh-m1-state-") as tmp:
        state_root = Path(tmp) / "attempts"
        digest = "c" * 64
        marker = state_root / digest
        marker.mkdir(parents=True)
        meta = {
            "schema": draft_attempts.ATTEMPT_META_SCHEMA,
            "platform": PLATFORM,
            "account": PRIMARY_ACCOUNT,
            "attempt_sha256": digest,
        }
        (marker / draft_attempts.ATTEMPT_META_FILE).write_text(
            json.dumps(meta, sort_keys=True),
            encoding="utf-8",
        )
        before = _snapshot_tree(state_root)

        state_root_report = m1_readiness.evaluate_m1_readiness(
            account=PRIMARY_ACCOUNT,
            content_version="v1",
            precopy_research=_valid_precopy(),
            creator_grill=_valid_grill(),
            media_rights_review=_valid_media_rights(),
            execute_grant=_valid_execute_grant(),
            state_root=state_root,
        )
        after = _snapshot_tree(state_root)

        assert after == before, "state_root must remain strictly read-only"
        _assert_common_invariants(state_root_report, account=PRIMARY_ACCOUNT, content_version="v1")
        assert "RECONCILIATION_REQUIRED_NO_RETRY" in state_root_report["blockers"], state_root_report["blockers"]
        assert state_root_report["ready_for_execute"] is False, state_root_report
    print("[ok] unknown attempt and unreconciled state_root block replay read-only")


def test_single_account_scope_never_generalizes_and_format_readiness() -> None:
    unrun_report = m1_readiness.evaluate_m1_readiness(
        account=PRIMARY_ACCOUNT,
        content_version="v1",
    )
    unrun_text = m1_readiness.format_readiness(unrun_report)
    assert isinstance(unrun_text, str) and unrun_text.strip()
    for token in (SCHEMA, "M1-A", "M1-E", "NOT_RUN", PRIMARY_ACCOUNT):
        assert token in unrun_text, (token, unrun_text)

    inputs = {
        "precopy_research": _valid_precopy(),
        "creator_grill": _valid_grill(),
        "media_rights_review": _valid_media_rights(),
        "execute_grant": _valid_execute_grant(),
        "live_readback": {
            "status": "verified",
            "platform": PLATFORM,
            "account": PRIMARY_ACCOUNT,
            "content_version": "v1",
            "draft_id_sha256": "d" * 64,
        },
        "replay_check": {
            "status": "pass",
            "replayed": False,
            "account": PRIMARY_ACCOUNT,
            "content_version": "v1",
        },
        "owner_verdict": {
            "verdict": "pass",
            "reviewer": "owner",
            "account": PRIMARY_ACCOUNT,
            "content_version": "v1",
            "single_account_scope_only": True,
        },
    }
    snapshot = copy.deepcopy(inputs)

    full_report = m1_readiness.evaluate_m1_readiness(
        account=PRIMARY_ACCOUNT,
        content_version="v1",
        **inputs,
    )
    assert inputs == snapshot, "caller inputs must not be mutated"
    _assert_common_invariants(full_report, account=PRIMARY_ACCOUNT, content_version="v1")
    assert full_report["single_account_scope_only"] is True, full_report
    assert full_report["other_accounts_accepted"] is False, full_report
    assert full_report["publish_authorized"] is False, full_report

    rendered = m1_readiness.format_readiness(full_report)
    assert isinstance(rendered, str) and rendered.strip()
    for token in (SCHEMA, "M1-A", "M1-E", PRIMARY_ACCOUNT):
        assert token in rendered, (token, rendered)
    print("[ok] single-account scope preserved, inputs unmutated, format_readiness complete")


TESTS = [
    ("test_missing_items_only_without_live_approval", test_missing_items_only_without_live_approval),
    ("test_rejects_unresolved_issue_56_rights_material", test_rejects_unresolved_issue_56_rights_material),
    ("test_rejects_invalid_or_multi_account", test_rejects_invalid_or_multi_account),
    ("test_version_or_account_drift_invalidates_m1_a_and_m1_b", test_version_or_account_drift_invalidates_m1_a_and_m1_b),
    ("test_ready_for_execute_requires_explicit_draft_only_grant_and_blocks_mass_send", test_ready_for_execute_requires_explicit_draft_only_grant_and_blocks_mass_send),
    ("test_unknown_attempt_or_state_root_blocks_replay", test_unknown_attempt_or_state_root_blocks_replay),
    ("test_single_account_scope_never_generalizes_and_format_readiness", test_single_account_scope_never_generalizes_and_format_readiness),
]


def main() -> int:
    from test_harness import run_suite
    return run_suite(TESTS, "gzh m1 readiness")


if __name__ == "__main__":
    sys.exit(main())
