"""One technical-QC release rule for every video entry.

``qc_video`` owns the verdict. This module decides whether that verdict may
continue. It never rewrites ``WARN`` or ``FAIL`` into ``PASS``, and it never
grants production or publication authority.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

from contentops.accounts import read_project_config

__all__ = ["judge_technical_qc", "project_is_account_bound"]


def project_is_account_bound(project: Path) -> bool:
    """True when the project names an account, or its config cannot be read.

    An unreadable ``project.yaml`` cannot prove the project is a historical
    sample, so it fails closed. A missing file is the historical case.
    """
    try:
        (project / "project.yaml").lstat()
    except FileNotFoundError:
        return False
    except OSError:
        return True
    try:
        config = read_project_config(project)
    except (OSError, ValueError, TypeError, RuntimeError):
        return True
    return any(value is not None and str(value).strip() not in {"", "null", "None", "~"}
               for value in (config.get("account_slug"), config.get("account_id")))


def judge_technical_qc(
    report: Dict[str, Any],
    *,
    has_audio: bool,
    account_bound: bool,
    graded_target: str,
) -> Dict[str, Any]:
    """Decide whether one canonical QC receipt may continue.

    The returned ``overall`` is the receipt's overall, unchanged. ``blocked``
    is the only release switch. Approval flags are always false.
    """
    overall = report.get("overall")
    decision: Dict[str, Any] = {
        "overall": overall,
        "blocked": True,
        "reason": "QC_NOT_PASS",
        "historical_exception": False,
        "production_ready": False,
        "publish_authorized": False,
    }
    if report.get("graded_target") != graded_target:
        decision["reason"] = "REPORT_TARGET_MISMATCH"
        return decision
    if not has_audio:
        decision["reason"] = "MISSING_AUDIO"
        return decision
    if overall == "FAIL":
        decision["reason"] = "QC_FAIL"
        return decision
    if overall == "WARN" and account_bound:
        decision["reason"] = "QC_WARN_ACCOUNT_BOUND"
        return decision
    if overall == "WARN":
        decision["blocked"] = False
        decision["reason"] = "HISTORICAL_WARN"
        decision["historical_exception"] = True
        return decision
    if overall == "PASS":
        decision["blocked"] = False
        decision["reason"] = None
        return decision
    return decision
