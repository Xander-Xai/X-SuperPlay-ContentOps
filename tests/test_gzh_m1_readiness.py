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
from process_utils import hidden_run, python_executable  # noqa: E402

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


def _full_valid_inputs() -> dict:
    return {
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


def test_evidence_block_defaults_and_valid_binding() -> None:
    expected_action = "gzh_m1_draft_readiness_preflight"
    default_report = m1_readiness.evaluate_m1_readiness(
        account=PRIMARY_ACCOUNT,
        content_version="v1",
    )
    evidence = default_report["evidence"]
    assert isinstance(evidence, dict), default_report
    required = {
        "run_id",
        "commit_sha",
        "action",
        "gate_result",
        "owner_verdict",
        "platform",
        "account",
        "redacted",
    }
    assert required.issubset(evidence.keys()), evidence
    assert evidence["run_id"] == "NOT_RUN", evidence
    assert evidence["commit_sha"] == "NOT_RUN", evidence
    assert evidence["action"] == expected_action, evidence
    assert evidence["gate_result"] == "NOT_RUN", evidence
    assert evidence["owner_verdict"] == "NOT_RUN", evidence
    assert evidence["platform"] == PLATFORM, evidence
    assert evidence["account"] == PRIMARY_ACCOUNT, evidence
    assert evidence["redacted"] is True, evidence

    run_id = "run-20261230-gzh-m1"
    commit_sha = "A1B2C3D4E5F60718293A4B5C6D7E8F9012345678"
    assert len(commit_sha) == 40
    inputs = _full_valid_inputs()
    snapshot = copy.deepcopy(inputs)
    bound_report = m1_readiness.evaluate_m1_readiness(
        account=PRIMARY_ACCOUNT,
        content_version="v1",
        run_id=run_id,
        commit_sha=commit_sha,
        **inputs,
    )
    assert inputs == snapshot, "caller inputs must not be mutated"
    _assert_common_invariants(bound_report, account=PRIMARY_ACCOUNT, content_version="v1")
    assert bound_report["ready_for_execute"] is True, bound_report
    assert bound_report["content_version"] == "v1", bound_report
    bound = bound_report["evidence"]
    assert bound["run_id"] == run_id, bound
    assert bound["commit_sha"] == commit_sha.lower(), bound
    assert bound["action"] == expected_action, bound
    assert bound["gate_result"] == "READY_FOR_EXECUTE", bound
    assert bound["platform"] == bound_report["platform"] == PLATFORM, bound
    assert bound["account"] == bound_report["account"] == PRIMARY_ACCOUNT, bound
    assert bound["redacted"] is True, bound
    owner = bound["owner_verdict"]
    assert isinstance(owner, dict), owner
    assert owner["verdict"] == "pass", owner
    assert owner["reviewer"] == "present", owner
    assert owner["status"] == "PASS", owner

    rendered = m1_readiness.format_readiness(bound_report)
    for token in (
        "evidence",
        "run_id",
        "commit_sha",
        "action",
        "gate_result",
        "owner_verdict",
        "redacted",
        run_id,
        commit_sha.lower(),
        expected_action,
        "READY_FOR_EXECUTE",
    ):
        assert token in rendered, (token, rendered)
    print("[ok] evidence block defaults NOT_RUN and binds valid run/commit values")


def test_evidence_block_blocks_invalid_run_id_and_commit_sha() -> None:
    inputs = _full_valid_inputs()
    valid_sha = "b" * 40
    for bad_run_id in ("", "has space", "a/b", "a\\b", "x" * 129, "line\nbreak", "\tid"):
        report = m1_readiness.evaluate_m1_readiness(
            account=PRIMARY_ACCOUNT,
            content_version="v1",
            run_id=bad_run_id,
            commit_sha=valid_sha,
            **inputs,
        )
        _assert_common_invariants(report, account=PRIMARY_ACCOUNT, content_version="v1")
        assert "RUN_ID_INVALID" in report["blockers"], (bad_run_id, report["blockers"])
        assert report["ready_for_execute"] is False, (bad_run_id, report)
        assert report["evidence"]["gate_result"] == "BLOCKED", (bad_run_id, report["evidence"])
        assert report["evidence"]["run_id"] == "NOT_RUN", (bad_run_id, report["evidence"])
        assert report["evidence"]["commit_sha"] == valid_sha, (bad_run_id, report["evidence"])
        serialized = json.dumps(report, ensure_ascii=False) + "\n" + m1_readiness.format_readiness(report)
        if bad_run_id:
            assert bad_run_id not in serialized, (bad_run_id, serialized)

    max_len_report = m1_readiness.evaluate_m1_readiness(
        account=PRIMARY_ACCOUNT,
        content_version="v1",
        run_id="r" * 128,
        commit_sha=valid_sha,
        **inputs,
    )
    assert max_len_report["ready_for_execute"] is True, max_len_report
    assert max_len_report["evidence"]["run_id"] == "r" * 128, max_len_report["evidence"]

    for bad_commit in (
        "",
        "abc123",
        "g" * 40,
        "a" * 39,
        "a" * 41,
        " " + "a" * 39,
        "a" * 39 + " ",
        "a" * 40 + "\n",
    ):
        report = m1_readiness.evaluate_m1_readiness(
            account=PRIMARY_ACCOUNT,
            content_version="v1",
            run_id="run-ok-1",
            commit_sha=bad_commit,
            **inputs,
        )
        _assert_common_invariants(report, account=PRIMARY_ACCOUNT, content_version="v1")
        assert "COMMIT_SHA_INVALID" in report["blockers"], (bad_commit, report["blockers"])
        assert report["ready_for_execute"] is False, (bad_commit, report)
        assert report["evidence"]["gate_result"] == "BLOCKED", (bad_commit, report["evidence"])
        assert report["evidence"]["commit_sha"] == "NOT_RUN", (bad_commit, report["evidence"])
        assert report["evidence"]["run_id"] == "run-ok-1", (bad_commit, report["evidence"])
        serialized = json.dumps(report, ensure_ascii=False) + "\n" + m1_readiness.format_readiness(report)
        if bad_commit.strip():
            assert bad_commit not in serialized, (bad_commit, serialized)
    print("[ok] invalid run_id/commit_sha add distinct blockers and block evidence binding")


def test_evidence_block_never_echoes_raw_untrusted_owner_verdict() -> None:
    inputs = _full_valid_inputs()
    raw_note = "RAW_UNTRUSTED_OWNER_NOTE_SECRET_565"
    raw_reviewer = "REVIEWER_SECRET_TOKEN_565"
    inputs["owner_verdict"]["reviewer"] = raw_reviewer
    inputs["owner_verdict"]["raw_note"] = raw_note
    report = m1_readiness.evaluate_m1_readiness(
        account=PRIMARY_ACCOUNT,
        content_version="v1",
        run_id="run-redacted-1",
        commit_sha="c" * 40,
        **inputs,
    )
    _assert_common_invariants(report, account=PRIMARY_ACCOUNT, content_version="v1")
    owner = report["evidence"]["owner_verdict"]
    assert isinstance(owner, dict), owner
    assert owner["reviewer"] == "present", owner
    assert owner["verdict"] == "pass", owner
    serialized = json.dumps(report, ensure_ascii=False) + "\n" + m1_readiness.format_readiness(report)
    for secret in (raw_note, raw_reviewer, "sk-", "D:\\\\"):
        assert secret not in serialized, (secret, serialized)
    assert report["publish_authorized"] is False, report
    assert report["production_ready"] is False, report
    assert report["mass_send_allowed"] is False, report
    print("[ok] owner verdict evidence is a redacted summary without raw echo")


def test_cli_binds_run_id_and_commit_sha_read_only() -> None:
    script = str(ROOT / "scripts" / "gzh_m1_readiness.py")
    sha = "d" * 40
    with tempfile.TemporaryDirectory(prefix="gzh-m1-cli-") as tmp:
        tmp_path = Path(tmp)
        input_path = tmp_path / "input.json"
        input_path.write_text(
            json.dumps({"run_id": "run-from-json", "commit_sha": sha}),
            encoding="utf-8",
        )
        before = _snapshot_tree(tmp_path)

        proc = hidden_run(
            [
                python_executable(),
                script,
                "--account",
                PRIMARY_ACCOUNT,
                "--content-version",
                "v1",
                "--input",
                str(input_path),
                "--json",
            ],
            cwd=str(ROOT),
            timeout=120,
        )
        assert proc.returncode == 0, (proc.stdout, proc.stderr)
        assert _snapshot_tree(tmp_path) == before, "CLI must stay read-only on input dir"
        report = json.loads(proc.stdout)
        assert report["evidence"]["run_id"] == "run-from-json", report["evidence"]
        assert report["evidence"]["commit_sha"] == sha, report["evidence"]
        assert report["evidence"]["gate_result"] == "NOT_RUN", report["evidence"]
        assert report["evidence"]["owner_verdict"] == "NOT_RUN", report["evidence"]
        assert report["read_only"] is True, report
        assert report["network_called"] is False, report
        assert report["publish_authorized"] is False, report
        assert report["production_ready"] is False, report
        assert report["mass_send_allowed"] is False, report

        flag_proc = hidden_run(
            [
                python_executable(),
                script,
                "--account",
                PRIMARY_ACCOUNT,
                "--content-version",
                "v1",
                "--run-id",
                "run-from-flag",
                "--commit-sha",
                "E" * 40,
                "--input",
                str(input_path),
                "--json",
            ],
            cwd=str(ROOT),
            timeout=120,
        )
        assert flag_proc.returncode == 0, (flag_proc.stdout, flag_proc.stderr)
        flag_report = json.loads(flag_proc.stdout)
        assert flag_report["evidence"]["run_id"] == "run-from-flag", flag_report["evidence"]
        assert flag_report["evidence"]["commit_sha"] == "e" * 40, flag_report["evidence"]

        text_proc = hidden_run(
            [
                python_executable(),
                script,
                "--account",
                PRIMARY_ACCOUNT,
                "--content-version",
                "v1",
                "--run-id",
                "run-text-mode",
                "--commit-sha",
                sha,
            ],
            cwd=str(ROOT),
            timeout=120,
        )
        assert text_proc.returncode == 0, (text_proc.stdout, text_proc.stderr)
        for token in (
            "evidence:",
            "run_id: run-text-mode",
            "commit_sha: " + sha,
            "action: gzh_m1_draft_readiness_preflight",
            "gate_result: NOT_RUN",
            "owner_verdict: NOT_RUN",
            "redacted: True",
        ):
            assert token in text_proc.stdout, (token, text_proc.stdout)

        bad_proc = hidden_run(
            [
                python_executable(),
                script,
                "--account",
                PRIMARY_ACCOUNT,
                "--content-version",
                "v1",
                "--run-id",
                "../escape/path",
                "--commit-sha",
                "not-a-sha",
                "--json",
            ],
            cwd=str(ROOT),
            timeout=120,
        )
        assert bad_proc.returncode == 0, (bad_proc.stdout, bad_proc.stderr)
        bad_report = json.loads(bad_proc.stdout)
        assert "RUN_ID_INVALID" in bad_report["blockers"], bad_report["blockers"]
        assert "COMMIT_SHA_INVALID" in bad_report["blockers"], bad_report["blockers"]
        assert bad_report["ready_for_execute"] is False, bad_report
        assert bad_report["evidence"]["gate_result"] == "BLOCKED", bad_report["evidence"]
        assert bad_report["evidence"]["run_id"] == "NOT_RUN", bad_report["evidence"]
        assert bad_report["evidence"]["commit_sha"] == "NOT_RUN", bad_report["evidence"]
        combined = bad_proc.stdout + "\n" + bad_proc.stderr
        for leaked in ("../escape/path", "not-a-sha", str(tmp_path)):
            assert leaked not in combined, (leaked, combined)
    print("[ok] CLI accepts run_id/commit_sha read-only and blocks invalid bindings")


def test_cli_input_rejects_duplicate_keys_and_non_finite() -> None:
    script = str(ROOT / "scripts" / "gzh_m1_readiness.py")
    cases = {
        "duplicate_keys": '{"run_id": "first-run", "run_id": "second-run"}',
        "nan_constant": '{"run_id": NaN}',
        "infinity_constant": '{"commit_sha": Infinity}',
    }
    with tempfile.TemporaryDirectory(prefix="gzh-m1-strict-") as tmp:
        tmp_path = Path(tmp)
        for label, raw in cases.items():
            path = tmp_path / f"{label}.json"
            path.write_text(raw, encoding="utf-8")
            proc = hidden_run(
                [
                    python_executable(),
                    script,
                    "--account",
                    PRIMARY_ACCOUNT,
                    "--content-version",
                    "v1",
                    "--input",
                    str(path),
                    "--json",
                ],
                cwd=str(ROOT),
                timeout=120,
            )
            assert proc.returncode == 2, (
                label,
                proc.returncode,
                proc.stdout,
                proc.stderr,
            )
            assert proc.stderr.strip().startswith("error:"), (label, proc.stderr)
            assert "Traceback" not in proc.stderr, (label, proc.stderr)
            assert str(tmp_path) not in proc.stderr, (label, proc.stderr)
            assert label not in proc.stderr, (label, proc.stderr)
            if label == "duplicate_keys":
                assert "duplicate" in proc.stderr.lower(), proc.stderr
    print("[ok] strict CLI input rejects duplicate keys and non-finite JSON")

TESTS = [
    ("test_missing_items_only_without_live_approval", test_missing_items_only_without_live_approval),
    ("test_rejects_unresolved_issue_56_rights_material", test_rejects_unresolved_issue_56_rights_material),
    ("test_rejects_invalid_or_multi_account", test_rejects_invalid_or_multi_account),
    ("test_version_or_account_drift_invalidates_m1_a_and_m1_b", test_version_or_account_drift_invalidates_m1_a_and_m1_b),
    ("test_ready_for_execute_requires_explicit_draft_only_grant_and_blocks_mass_send", test_ready_for_execute_requires_explicit_draft_only_grant_and_blocks_mass_send),
    ("test_unknown_attempt_or_state_root_blocks_replay", test_unknown_attempt_or_state_root_blocks_replay),
    ("test_single_account_scope_never_generalizes_and_format_readiness", test_single_account_scope_never_generalizes_and_format_readiness),
    ("test_evidence_block_defaults_and_valid_binding", test_evidence_block_defaults_and_valid_binding),
    ("test_evidence_block_blocks_invalid_run_id_and_commit_sha", test_evidence_block_blocks_invalid_run_id_and_commit_sha),
    ("test_evidence_block_never_echoes_raw_untrusted_owner_verdict", test_evidence_block_never_echoes_raw_untrusted_owner_verdict),
    ("test_cli_binds_run_id_and_commit_sha_read_only", test_cli_binds_run_id_and_commit_sha_read_only),
    ("test_cli_input_rejects_duplicate_keys_and_non_finite", test_cli_input_rejects_duplicate_keys_and_non_finite),
]


def main() -> int:
    from test_harness import run_suite
    return run_suite(TESTS, "gzh m1 readiness")


if __name__ == "__main__":
    sys.exit(main())
