"""Read-only M1 single-account readiness preflight for WeChat GZH drafts.

Evaluates whether a single WeChat Official Account content package has met the
offline prerequisites for an authorized M1 ``draft_only`` run (OSS-02, #521).
Strictly read-only: zero network calls, zero credential reads, zero file writes,
and no mutation of caller-supplied inputs. Never authorizes publication or
mass-send, and never generalizes a single-account verdict to other accounts.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path

from contentops.platforms.draft_attempts import pending_reconciliation

SCHEMA = "contentops.gzh-m1-readiness/v1"
PLATFORM = "wechat_article"
PREFLIGHT_ACTION = "gzh_m1_draft_readiness_preflight"
MAX_RUN_ID_LENGTH = 128
ALLOWED_GZH_ACCOUNTS = frozenset({
    "x-superplay-1024",
    "x-superplay-future-intelligence",
})

_EXCLUDED_RIGHTS_TOKENS = (
    "#56",
    "issue-56",
    "issue_56",
    "unresolved",
    "gzh-thinktank",
    "deferred",
)
_PRECOPY_VALID_STATUSES = frozenset({"approved", "confirmed", "signed"})
_GRILL_VALID_STATUSES = frozenset({"confirmed", "approved", "signed"})
_UNRECONCILED_ATTEMPT_STATUSES = frozenset({
    "unknown",
    "reconciliation_required",
    "attempt_state_unavailable",
})
_STAGE_ORDER = ("M1-A", "M1-B", "M1-C", "M1-D", "M1-E")


def _non_empty_str(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _is_strict_bool(value: object, expected: bool) -> bool:
    return isinstance(value, bool) and value is expected


def _add_unique(items: list[str], value: str) -> None:
    if value not in items:
        items.append(value)


def _valid_run_id(value: object) -> bool:
    if not isinstance(value, str) or not value or len(value) > MAX_RUN_ID_LENGTH:
        return False
    for char in value:
        if char in "/\\" or char.isspace():
            return False
        code = ord(char)
        if code < 32 or code == 127:
            return False
    return True


def _valid_commit_sha(value: object) -> bool:
    if not isinstance(value, str) or len(value) != 40:
        return False
    return all(char in "0123456789abcdefABCDEF" for char in value)


def _owner_verdict_summary(owner_verdict: object, status: str) -> object:
    """Return a redacted Owner verdict summary without echoing raw text."""
    if owner_verdict is None:
        return "NOT_RUN"
    if not isinstance(owner_verdict, dict):
        return "INVALID"
    raw_verdict = owner_verdict.get("verdict")
    if raw_verdict == "pass":
        verdict = "pass"
    elif _non_empty_str(raw_verdict):
        verdict = "not_pass"
    else:
        verdict = "missing"
    reviewer = "present" if _non_empty_str(owner_verdict.get("reviewer")) else "missing"
    return {"verdict": verdict, "reviewer": reviewer, "status": status}


def _check_rights_source(
    content_rights_source: object,
    blockers: list[str],
) -> bool:
    """Return True if M1-A is blocked by rights source validation."""
    if content_rights_source is None:
        return False
    if not isinstance(content_rights_source, str):
        _add_unique(blockers, "CONTENT_RIGHTS_SOURCE_INVALID")
        return True
    lowered = content_rights_source.casefold()
    if any(token in lowered for token in _EXCLUDED_RIGHTS_TOKENS):
        _add_unique(blockers, "RIGHTS_UNRESOLVED_ISSUE_56_EXCLUDED")
        return True
    return False


def _check_state_root(
    state_root: object,
    *,
    account: str,
    account_valid: bool,
    blockers: list[str],
) -> bool:
    """Read-only check against an attempt ledger root via os.lstat."""
    if state_root is None:
        return False
    if not isinstance(state_root, (str, Path)) or (
        isinstance(state_root, str) and not state_root.strip()
    ):
        _add_unique(blockers, "STATE_ROOT_INVALID")
        return True
    try:
        st = os.lstat(state_root)
    except OSError:
        _add_unique(blockers, "STATE_ROOT_INVALID")
        return True
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        _add_unique(blockers, "STATE_ROOT_INVALID")
        return True
    if account_valid:
        pending = pending_reconciliation(
            state_root=Path(state_root),
            platform=PLATFORM,
            account=account,
        )
        if pending is not None:
            _add_unique(blockers, "RECONCILIATION_REQUIRED_NO_RETRY")
            return True
    return False


def _evaluate_binding(
    record: dict,
    *,
    account: str,
    account_valid: bool,
    content_version: str,
    version_valid: bool,
    account_blocker: str,
    version_blocker: str,
    blockers: list[str],
) -> bool:
    """Return True if the record matches bound account and content version."""
    ok = True
    if account_valid and record.get("account") != account:
        _add_unique(blockers, account_blocker)
        ok = False
    if version_valid and record.get("content_version") != content_version:
        _add_unique(blockers, version_blocker)
        ok = False
    return ok


def evaluate_m1_readiness(
    account: str,
    content_version: str,
    *,
    content_rights_source: str | None = None,
    precopy_research: dict | None = None,
    creator_grill: dict | None = None,
    media_rights_review: dict | None = None,
    execute_grant: dict | None = None,
    draft_attempt_state: dict | None = None,
    state_root: str | Path | None = None,
    live_readback: dict | None = None,
    replay_check: dict | None = None,
    owner_verdict: dict | None = None,
    run_id: str | None = None,
    commit_sha: str | None = None,
) -> dict:
    """Evaluate offline M1 single-account readiness for a WeChat GZH draft."""
    missing_items: list[str] = []
    blockers: list[str] = []

    run_id_value = "NOT_RUN"
    if run_id is not None:
        if _valid_run_id(run_id):
            run_id_value = run_id
        else:
            _add_unique(blockers, "RUN_ID_INVALID")
    commit_sha_value = "NOT_RUN"
    if commit_sha is not None:
        if _valid_commit_sha(commit_sha):
            commit_sha_value = commit_sha.lower()
        else:
            _add_unique(blockers, "COMMIT_SHA_INVALID")

    account_valid = isinstance(account, str) and account in ALLOWED_GZH_ACCOUNTS
    if not account_valid:
        _add_unique(blockers, "ACCOUNT_NOT_ALLOWED_FOR_M1")

    version_valid = _non_empty_str(content_version)
    if not version_valid:
        _add_unique(blockers, "CONTENT_VERSION_MISSING")

    rights_blocked = _check_rights_source(content_rights_source, blockers)

    # M1-A: pre-copy research sign-off and rights source eligibility
    m1a_missing: list[str] = []
    m1a_blocked = rights_blocked or not account_valid or not version_valid
    if precopy_research is None:
        _add_unique(m1a_missing, "precopy_research")
        _add_unique(missing_items, "precopy_research")
    elif not isinstance(precopy_research, dict):
        _add_unique(blockers, "PRECOPY_RESEARCH_INVALID")
        m1a_blocked = True
    else:
        if not _evaluate_binding(
            precopy_research,
            account=account,
            account_valid=account_valid,
            content_version=content_version,
            version_valid=version_valid,
            account_blocker="PRECOPY_ACCOUNT_MISMATCH",
            version_blocker="PRECOPY_VERSION_MISMATCH",
            blockers=blockers,
        ):
            m1a_blocked = True
        if not _is_strict_bool(precopy_research.get("signed"), True):
            _add_unique(blockers, "PRECOPY_NOT_SIGNED")
            m1a_blocked = True
        if not _non_empty_str(precopy_research.get("reviewer")):
            _add_unique(blockers, "PRECOPY_REVIEWER_MISSING")
            m1a_blocked = True
        if precopy_research.get("status") not in _PRECOPY_VALID_STATUSES:
            _add_unique(blockers, "PRECOPY_STATUS_INVALID")
            m1a_blocked = True

    if m1a_blocked:
        m1a_status = "BLOCKED"
    elif m1a_missing:
        m1a_status = "NOT_RUN"
    else:
        m1a_status = "PASS"

    # M1-B: creator grill and media rights review
    m1b_missing: list[str] = []
    m1b_blocked = not account_valid or not version_valid
    if creator_grill is None:
        _add_unique(m1b_missing, "creator_grill")
        _add_unique(missing_items, "creator_grill")
    elif not isinstance(creator_grill, dict):
        _add_unique(blockers, "CREATOR_GRILL_INVALID")
        m1b_blocked = True
    else:
        if not _evaluate_binding(
            creator_grill,
            account=account,
            account_valid=account_valid,
            content_version=content_version,
            version_valid=version_valid,
            account_blocker="GRILL_ACCOUNT_MISMATCH",
            version_blocker="GRILL_VERSION_MISMATCH",
            blockers=blockers,
        ):
            m1b_blocked = True
        if not _is_strict_bool(creator_grill.get("signed"), True):
            _add_unique(blockers, "GRILL_NOT_SIGNED")
            m1b_blocked = True
        if not _non_empty_str(creator_grill.get("reviewer")):
            _add_unique(blockers, "GRILL_REVIEWER_MISSING")
            m1b_blocked = True
        if creator_grill.get("status") not in _GRILL_VALID_STATUSES:
            _add_unique(blockers, "GRILL_STATUS_INVALID")
            m1b_blocked = True

    if media_rights_review is None:
        _add_unique(m1b_missing, "media_rights_review")
        _add_unique(missing_items, "media_rights_review")
    elif not isinstance(media_rights_review, dict):
        _add_unique(blockers, "MEDIA_RIGHTS_INVALID")
        m1b_blocked = True
    else:
        if not _evaluate_binding(
            media_rights_review,
            account=account,
            account_valid=account_valid,
            content_version=content_version,
            version_valid=version_valid,
            account_blocker="MEDIA_RIGHTS_ACCOUNT_MISMATCH",
            version_blocker="MEDIA_RIGHTS_VERSION_MISMATCH",
            blockers=blockers,
        ):
            m1b_blocked = True
        if media_rights_review.get("status") != "approved":
            _add_unique(blockers, "MEDIA_RIGHTS_STATUS_INVALID")
            m1b_blocked = True
        if not _is_strict_bool(media_rights_review.get("rights_cleared"), True):
            _add_unique(blockers, "MEDIA_RIGHTS_NOT_CLEARED")
            m1b_blocked = True
        if not _non_empty_str(media_rights_review.get("reviewer")):
            _add_unique(blockers, "MEDIA_RIGHTS_REVIEWER_MISSING")
            m1b_blocked = True

    if m1b_blocked:
        m1b_status = "BLOCKED"
    elif m1b_missing:
        m1b_status = "NOT_RUN"
    else:
        m1b_status = "PASS"

    # Anti-replay checks (read-only)
    reconciliation_blocked = False
    if draft_attempt_state is not None:
        if not isinstance(draft_attempt_state, dict):
            _add_unique(blockers, "RECONCILIATION_REQUIRED_NO_RETRY")
            reconciliation_blocked = True
        elif draft_attempt_state.get("status") in _UNRECONCILED_ATTEMPT_STATUSES:
            _add_unique(blockers, "RECONCILIATION_REQUIRED_NO_RETRY")
            reconciliation_blocked = True

    if _check_state_root(
        state_root,
        account=account,
        account_valid=account_valid,
        blockers=blockers,
    ):
        reconciliation_blocked = True

    # M1-C: explicit draft_only execute grant and live readback
    m1c_missing: list[str] = []
    m1c_blocked = reconciliation_blocked or not account_valid or not version_valid
    grant_valid = False
    if execute_grant is None:
        _add_unique(m1c_missing, "execute_grant")
        _add_unique(missing_items, "execute_grant")
    elif not isinstance(execute_grant, dict):
        _add_unique(blockers, "EXECUTE_GRANT_INVALID")
        m1c_blocked = True
    else:
        grant_ok = True
        if not _is_strict_bool(execute_grant.get("authorized"), True):
            _add_unique(blockers, "EXECUTE_GRANT_NOT_AUTHORIZED")
            grant_ok = False
        if execute_grant.get("scope") != "draft_only":
            _add_unique(blockers, "DRAFT_ONLY_SCOPE_REQUIRED")
            grant_ok = False
        if not _is_strict_bool(execute_grant.get("mass_send_allowed"), False):
            _add_unique(blockers, "MASS_SEND_FORBIDDEN")
            grant_ok = False
        if execute_grant.get("platform") != PLATFORM:
            _add_unique(blockers, "EXECUTE_GRANT_PLATFORM_MISMATCH")
            grant_ok = False
        if not _evaluate_binding(
            execute_grant,
            account=account,
            account_valid=account_valid,
            content_version=content_version,
            version_valid=version_valid,
            account_blocker="EXECUTE_GRANT_ACCOUNT_MISMATCH",
            version_blocker="EXECUTE_GRANT_VERSION_MISMATCH",
            blockers=blockers,
        ):
            grant_ok = False
        if not _non_empty_str(execute_grant.get("approved_by")):
            _add_unique(blockers, "EXECUTE_GRANT_APPROVER_MISSING")
            grant_ok = False
        if grant_ok:
            grant_valid = True
        else:
            m1c_blocked = True

    readback_valid = False
    if live_readback is None:
        _add_unique(m1c_missing, "live_readback")
    elif not isinstance(live_readback, dict):
        _add_unique(blockers, "LIVE_READBACK_INVALID")
        m1c_blocked = True
    else:
        rb_ok = True
        if live_readback.get("status") != "verified":
            _add_unique(blockers, "LIVE_READBACK_NOT_VERIFIED")
            rb_ok = False
        if live_readback.get("platform") != PLATFORM:
            _add_unique(blockers, "LIVE_READBACK_PLATFORM_MISMATCH")
            rb_ok = False
        if not _evaluate_binding(
            live_readback,
            account=account,
            account_valid=account_valid,
            content_version=content_version,
            version_valid=version_valid,
            account_blocker="LIVE_READBACK_ACCOUNT_MISMATCH",
            version_blocker="LIVE_READBACK_VERSION_MISMATCH",
            blockers=blockers,
        ):
            rb_ok = False
        if rb_ok:
            readback_valid = True
        else:
            m1c_blocked = True

    if m1c_blocked:
        m1c_status = "BLOCKED"
    elif (
        grant_valid
        and readback_valid
        and m1a_status == "PASS"
        and m1b_status == "PASS"
    ):
        m1c_status = "PASS"
    else:
        m1c_status = "NOT_RUN"

    # M1-D: replay check
    m1d_missing: list[str] = []
    m1d_blocked = False
    if replay_check is None:
        _add_unique(m1d_missing, "replay_check")
    elif not isinstance(replay_check, dict):
        _add_unique(blockers, "REPLAY_CHECK_INVALID")
        m1d_blocked = True
    else:
        if not account_valid or not version_valid:
            m1d_blocked = True
        rc_status = replay_check.get("status")
        if rc_status == "unknown":
            _add_unique(blockers, "OUTCOME_UNKNOWN_MANUAL_RECONCILE")
            m1d_blocked = True
        elif rc_status != "pass":
            _add_unique(blockers, "REPLAY_CHECK_NOT_PASSED")
            m1d_blocked = True
        if not _is_strict_bool(replay_check.get("replayed"), False):
            _add_unique(blockers, "REPLAY_DETECTED")
            m1d_blocked = True
        if not _evaluate_binding(
            replay_check,
            account=account,
            account_valid=account_valid,
            content_version=content_version,
            version_valid=version_valid,
            account_blocker="REPLAY_CHECK_ACCOUNT_MISMATCH",
            version_blocker="REPLAY_CHECK_VERSION_MISMATCH",
            blockers=blockers,
        ):
            m1d_blocked = True

    if m1d_blocked:
        m1d_status = "BLOCKED"
    elif m1d_missing or m1c_status != "PASS":
        m1d_status = "NOT_RUN"
    else:
        m1d_status = "PASS"

    # M1-E: owner single-account verdict
    m1e_missing: list[str] = []
    m1e_blocked = False
    if owner_verdict is None:
        _add_unique(m1e_missing, "owner_verdict")
    elif not isinstance(owner_verdict, dict):
        _add_unique(blockers, "OWNER_VERDICT_INVALID")
        m1e_blocked = True
    else:
        if not account_valid or not version_valid:
            m1e_blocked = True
        if owner_verdict.get("verdict") != "pass":
            _add_unique(blockers, "OWNER_VERDICT_NOT_PASSED")
            m1e_blocked = True
        if not _non_empty_str(owner_verdict.get("reviewer")):
            _add_unique(blockers, "OWNER_VERDICT_REVIEWER_MISSING")
            m1e_blocked = True
        if not _is_strict_bool(owner_verdict.get("single_account_scope_only"), True):
            _add_unique(blockers, "OWNER_VERDICT_SCOPE_INVALID")
            m1e_blocked = True
        if not _evaluate_binding(
            owner_verdict,
            account=account,
            account_valid=account_valid,
            content_version=content_version,
            version_valid=version_valid,
            account_blocker="OWNER_VERDICT_ACCOUNT_MISMATCH",
            version_blocker="OWNER_VERDICT_VERSION_MISMATCH",
            blockers=blockers,
        ):
            m1e_blocked = True

    if m1e_blocked:
        m1e_status = "BLOCKED"
    elif m1e_missing or m1c_status != "PASS" or m1d_status != "PASS":
        m1e_status = "NOT_RUN"
    else:
        m1e_status = "PASS"

    stages = {
        "M1-A": {"status": m1a_status, "missing": m1a_missing},
        "M1-B": {"status": m1b_status, "missing": m1b_missing},
        "M1-C": {"status": m1c_status, "missing": m1c_missing},
        "M1-D": {"status": m1d_status, "missing": m1d_missing},
        "M1-E": {"status": m1e_status, "missing": m1e_missing},
    }

    live_statuses = (m1c_status, m1d_status, m1e_status)
    if any(status == "BLOCKED" for status in live_statuses):
        live_acceptance_status = "BLOCKED"
    elif any(status == "NOT_RUN" for status in live_statuses):
        live_acceptance_status = "NOT_RUN"
    else:
        live_acceptance_status = "PENDING"

    ready_for_execute = (
        m1a_status == "PASS"
        and m1b_status == "PASS"
        and grant_valid
        and not blockers
    )

    if blockers:
        gate_result = "BLOCKED"
    elif ready_for_execute:
        gate_result = "READY_FOR_EXECUTE"
    else:
        gate_result = "NOT_RUN"

    account_value = account if isinstance(account, str) else ""

    return {
        "schema": SCHEMA,
        "platform": PLATFORM,
        "account": account_value,
        "content_version": content_version if isinstance(content_version, str) else "",
        "ready_for_execute": ready_for_execute,
        "live_acceptance_status": live_acceptance_status,
        "stages": stages,
        "missing_items": missing_items,
        "blockers": blockers,
        "evidence": {
            "run_id": run_id_value,
            "commit_sha": commit_sha_value,
            "action": PREFLIGHT_ACTION,
            "gate_result": gate_result,
            "owner_verdict": _owner_verdict_summary(owner_verdict, m1e_status),
            "platform": PLATFORM,
            "account": account_value,
            "redacted": True,
        },
        "read_only": True,
        "network_called": False,
        "publish_authorized": False,
        "production_ready": False,
        "mass_send_allowed": False,
        "single_account_scope_only": True,
        "other_accounts_accepted": False,
    }


def format_readiness(report: dict) -> str:
    """Format an M1 readiness report as concise human-readable text."""
    lines = [
        f"schema: {report.get('schema', SCHEMA)}",
        f"platform: {report.get('platform', PLATFORM)}",
        f"account: {report.get('account', '')}",
        f"content_version: {report.get('content_version', '')}",
        f"ready_for_execute: {report.get('ready_for_execute', False)}",
        f"live_acceptance_status: {report.get('live_acceptance_status', 'NOT_RUN')}",
        "stages:",
    ]
    stages = report.get("stages") or {}
    for stage_id in _STAGE_ORDER:
        entry = stages.get(stage_id) or {}
        status = entry.get("status", "NOT_RUN")
        missing = entry.get("missing") or []
        if missing:
            lines.append(f"  {stage_id}: {status} (missing: {', '.join(missing)})")
        else:
            lines.append(f"  {stage_id}: {status}")
    missing_items = report.get("missing_items") or []
    blockers = report.get("blockers") or []
    lines.append(f"missing_items: {', '.join(missing_items) if missing_items else 'none'}")
    lines.append(f"blockers: {', '.join(blockers) if blockers else 'none'}")
    evidence = report.get("evidence") or {}
    lines.append("evidence:")
    lines.append(f"  run_id: {evidence.get('run_id', 'NOT_RUN')}")
    lines.append(f"  commit_sha: {evidence.get('commit_sha', 'NOT_RUN')}")
    lines.append(f"  action: {evidence.get('action', PREFLIGHT_ACTION)}")
    lines.append(f"  gate_result: {evidence.get('gate_result', 'NOT_RUN')}")
    owner_summary = evidence.get("owner_verdict", "NOT_RUN")
    if isinstance(owner_summary, dict):
        owner_text = (
            f"verdict={owner_summary.get('verdict', 'unknown')}, "
            f"reviewer={owner_summary.get('reviewer', 'unknown')}, "
            f"status={owner_summary.get('status', 'unknown')}"
        )
    else:
        owner_text = str(owner_summary)
    lines.append(f"  owner_verdict: {owner_text}")
    lines.append(f"  platform: {evidence.get('platform', PLATFORM)}")
    lines.append(f"  account: {evidence.get('account', report.get('account', ''))}")
    lines.append(f"  redacted: {evidence.get('redacted', True)}")
    lines.append(
        "guards: read_only=True, network_called=False, publish_authorized=False, "
        "production_ready=False, mass_send_allowed=False, "
        "single_account_scope_only=True, other_accounts_accepted=False"
    )
    return "\n".join(lines)
