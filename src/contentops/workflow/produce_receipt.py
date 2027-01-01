"""Shared acceptance predicate for ``contentops.produce-video`` receipts.

Three consumers judge the same ``receipts/produce-video.json`` with slightly
different rules:

- ``contentops.easel.driver._produce_video_receipt_ok`` (strict v2 driver gate);
- ``scripts/contentops.py::_video_production_state`` (read-only guide/status);
- ``scripts/video_deliver.py::_production_selection`` (hand-off selection).

The rules overlap but are intentionally not identical; collapsing them would
weaken or tighten a gate. This module owns the overlapping validation logic and
takes every consumer difference as an explicit flag from the caller. The three
consumers stay thin adapters that translate a failure code into their own
existing return shape (bool, reason string or ``DeliverySelectionError`` code).

Import safety: ``contentops.easel.__init__`` imports the driver, and
``contentops.workflow.m5_transaction`` imports ``contentops.easel.path_safety``
(which runs ``easel.__init__``). This module therefore keeps the
``m5_transaction`` / ``m5_review_stage`` imports deferred inside the helper
functions that need them, so it is safe to import from the driver.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

from contentops.media.fingerprint import sha256_file
from contentops.media.qc_canonical import (
    CURRENCY_CURRENT,
    QC_CANONICAL_SCHEMA,
    matches_graded_video,
)

PRODUCE_SCHEMA_V1 = "contentops.produce-video/v1"
PRODUCE_SCHEMA_V2 = "contentops.produce-video/v2"
#: Current unified producer receipt schema.
PRODUCE_SCHEMA = PRODUCE_SCHEMA_V2
M5_RUN_SCHEMA = "contentops.m5-run/v1"
MAKE_CONTENT_SCHEMA = "contentops.make-content-run/v1"

PRODUCE_RECEIPT_NAME = "produce-video.json"
PRODUCE_RECEIPT_REL = "receipts/produce-video.json"
RECEIPTS_DIR = "receipts"
FINAL_DIR = "final"
FINAL_TARGET_PREFIX = "project://final/"

STATE_QC_PASSED = "QC_PASSED"
STATE_QC_WARN_HISTORICAL = "QC_WARN_HISTORICAL"
MODE_STRICT = "STRICT"

#: Target rules for the three consumers (see ``evaluate_produce_receipt``).
TARGET_EQUALS_CURRENT = "equals_current"
TARGET_NAMED_FINAL = "named_final"
TARGET_STRICT_FINAL = "strict_final"

#: Preview rules: contentops/delivery reject only literal ``true`` on v2;
#: the driver requires the literal ``false`` value.
PREVIEW_REJECT_TRUE_V2 = "v2_reject_true"
PREVIEW_REQUIRE_FALSE = "require_false"

_SHA256_FULL = re.compile(r"[0-9a-f]{64}")

__all__ = [
    "FINAL_DIR",
    "FINAL_TARGET_PREFIX",
    "MAKE_CONTENT_SCHEMA",
    "M5_RUN_SCHEMA",
    "MODE_STRICT",
    "PREVIEW_REJECT_TRUE_V2",
    "PREVIEW_REQUIRE_FALSE",
    "PRODUCE_RECEIPT_NAME",
    "PRODUCE_RECEIPT_REL",
    "PRODUCE_SCHEMA",
    "PRODUCE_SCHEMA_V1",
    "PRODUCE_SCHEMA_V2",
    "ProduceReceiptVerdict",
    "QC_CANONICAL_SCHEMA",
    "RECEIPTS_DIR",
    "STATE_QC_PASSED",
    "STATE_QC_WARN_HISTORICAL",
    "TARGET_EQUALS_CURRENT",
    "TARGET_NAMED_FINAL",
    "TARGET_STRICT_FINAL",
    "evaluate_produce_receipt",
    "valid_final_name",
]


@dataclass(frozen=True)
class ProduceReceiptVerdict:
    """Result of :func:`evaluate_produce_receipt`.

    ``failure`` is ``None`` when ``ok`` is true, otherwise a stable symbolic
    code the consuming adapter maps onto its own error surface.
    """

    ok: bool
    failure: Optional[str]
    unified_v2: bool
    schema: Any
    target: Any
    video: Optional[Path]
    digest: Any
    qc_receipt_name: Optional[str]


def valid_final_name(
    name: Any,
    *,
    case_insensitive_suffix: bool,
    reject_colon: bool,
    reject_parent_ref: bool,
) -> bool:
    """Whether ``name`` is a single MP4 filename directly inside ``final/``.

    The three callers historically validated slightly different shapes:

    - driver: case-sensitive ``.mp4`` suffix, rejects ``/``, ``\\`` and ``..``;
    - delivery: case-insensitive ``.mp4`` suffix, rejects ``/``, ``\\`` and ``:``;
    - contentops selects the file from ``final/`` before comparing the target.
    """
    if not isinstance(name, str) or not name:
        return False
    suffix_ok = (name.lower().endswith(".mp4") if case_insensitive_suffix
                 else name.endswith(".mp4"))
    if not suffix_ok:
        return False
    if "/" in name or "\\" in name:
        return False
    if reject_colon and ":" in name:
        return False
    if reject_parent_ref and ".." in name:
        return False
    return True


def _read_json_dict(path: Path) -> Optional[Dict[str, Any]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _check_final(project_dir: Path, identity: Any, target: str) -> bool:
    from contentops.workflow.m5_transaction import check_final  # noqa: PLC0415
    return bool(check_final(project_dir, identity, target))


def _current_quality_evidence(project_dir: Path, target: str, digest: Any) -> Optional[dict]:
    from contentops.workflow.m5_review_stage import current_quality_evidence  # noqa: PLC0415
    return current_quality_evidence(project_dir, target, digest)


def evaluate_produce_receipt(
    project_dir: Path,
    data: Dict[str, Any],
    *,
    accept_v1: bool,
    allow_v1_historical_warn: bool,
    require_rendered: bool,
    preview_rule: str,
    require_production_ready_false: bool,
    target_rule: str,
    expected_target: Optional[str] = None,
    expected_digest: Optional[str] = None,
    quality_digest: Any = None,
    project: Optional[str] = None,
    verify_receipt_path: bool = False,
    receipt_path: Optional[Path] = None,
    verify_project_field: bool = False,
    verify_qc_receipt: bool = False,
    allow_missing_qc_receipt_v2: bool = False,
    verify_qc_report: bool = False,
    verify_v2_bindings: bool = True,
    verify_optional_v1_bindings: bool = True,
) -> ProduceReceiptVerdict:
    """Evaluate one ``produce-video`` receipt with explicit per-consumer flags.

    The canonical check order matches all three consumers: schema, state,
    rendered, mode, preview, production_ready, target/digest, receipt path,
    project field, video bytes, QC receipt/report (delivery), final identity,
    quality evidence.

    Differences preserved through the flags:

    1. ``accept_v1``: driver accepts v2 only; contentops/delivery accept v1+v2.
    2. ``allow_v1_historical_warn``: contentops accepts v1 state
       ``QC_WARN_HISTORICAL``; delivery requires ``QC_PASSED``.
    3. ``preview_rule``: driver requires literal ``false``; contentops/delivery
       reject only literal ``true`` on v2 (missing is accepted).
    4. ``require_production_ready_false``: only the driver.
    5. ``require_rendered``: contentops and driver; delivery skips it.
    6. ``verify_qc_report``: delivery requires the canonical QC report with
       ``overall == "PASS"``; contentops/driver accept ``WARN`` through
       ``current_quality_evidence``.
    7. ``verify_qc_receipt`` / ``allow_missing_qc_receipt_v2``: only delivery.
    8. ``verify_project_field`` / ``verify_receipt_path``: only the driver.
    9. ``target_rule``: contentops compares the receipt target to the current
       final; delivery validates ``named_final``; the driver validates the
       strict final name plus digest format.
    10. ``quality_digest``: contentops passes ``str(file_digest)``; delivery and
        the driver pass the receipt ``video_sha256``. Hash equality uses
        :func:`contentops.media.fingerprint.sha256_file` streaming bytes.
    11. The return is a structured verdict; each adapter maps ``failure`` to its
        existing bool/reason/error-code surface.
    """
    project_dir = Path(project_dir)
    schema = data.get("schema")
    unified_v2 = schema == PRODUCE_SCHEMA_V2
    target_value = data.get("video")
    digest_value = data.get("video_sha256")
    video_path: Optional[Path] = None
    target_name: Optional[str] = None
    qc_name: Optional[str] = None
    effective_target: Any = target_value

    def verdict(failure: Optional[str]) -> ProduceReceiptVerdict:
        return ProduceReceiptVerdict(
            ok=failure is None,
            failure=failure,
            unified_v2=unified_v2,
            schema=schema,
            target=effective_target,
            video=video_path,
            digest=digest_value,
            qc_receipt_name=qc_name,
        )

    accepted = ({PRODUCE_SCHEMA_V1, PRODUCE_SCHEMA_V2} if accept_v1
                else {PRODUCE_SCHEMA_V2})
    if schema not in accepted:
        return verdict("SCHEMA")
    if unified_v2:
        if data.get("state") != STATE_QC_PASSED:
            return verdict("STATE_V2")
    else:
        allowed_states = ({STATE_QC_PASSED, STATE_QC_WARN_HISTORICAL}
                          if allow_v1_historical_warn else {STATE_QC_PASSED})
        if data.get("state") not in allowed_states:
            return verdict("STATE_V1")
    if require_rendered and data.get("rendered") is not True:
        return verdict("RENDERED")
    if data.get("mode") != MODE_STRICT:
        return verdict("MODE")
    if preview_rule == PREVIEW_REQUIRE_FALSE:
        if data.get("preview") is not False:
            return verdict("PREVIEW")
    elif preview_rule == PREVIEW_REJECT_TRUE_V2:
        if unified_v2 and data.get("preview") is True:
            return verdict("PREVIEW")
    else:
        raise ValueError(f"unknown preview_rule: {preview_rule!r}")
    if require_production_ready_false and data.get("production_ready") is not False:
        return verdict("PRODUCTION_READY")

    if target_rule == TARGET_EQUALS_CURRENT:
        if target_value != expected_target:
            return verdict("TARGET_MISMATCH")
        if digest_value != expected_digest:
            return verdict("DIGEST_MISMATCH")
        effective_target = expected_target
    elif target_rule == TARGET_NAMED_FINAL:
        if not isinstance(target_value, str) or not target_value.startswith(FINAL_TARGET_PREFIX):
            return verdict("TARGET_MISSING")
        target_name = target_value[len(FINAL_TARGET_PREFIX):]
        if not valid_final_name(target_name, case_insensitive_suffix=True,
                                reject_colon=True, reject_parent_ref=False):
            return verdict("TARGET_INVALID")
        final_dir = project_dir / FINAL_DIR
        candidate = final_dir / target_name
        if not candidate.is_file():
            return verdict("VIDEO_MISSING")
        try:
            local = candidate.resolve().is_relative_to(final_dir.resolve())
        except (OSError, RuntimeError):
            local = False
        if not local:
            return verdict("VIDEO_INVALID")
        video_path = candidate
        effective_target = target_value
    elif target_rule == TARGET_STRICT_FINAL:
        name = (target_value[len(FINAL_TARGET_PREFIX):]
                if isinstance(target_value, str) and target_value.startswith(FINAL_TARGET_PREFIX)
                else "")
        if not valid_final_name(name, case_insensitive_suffix=False,
                                reject_colon=False, reject_parent_ref=True):
            return verdict("TARGET_INVALID")
        if not isinstance(digest_value, str) or not _SHA256_FULL.fullmatch(digest_value):
            return verdict("DIGEST_FORMAT")
        if verify_receipt_path and (
                receipt_path is None or receipt_path.name != PRODUCE_RECEIPT_NAME
                or receipt_path.parent.name != RECEIPTS_DIR):
            return verdict("PATH_BINDING")
        if verify_project_field and project is not None:
            recorded = str(data.get("project") or "").replace("\\", "/")
            if recorded and recorded not in {project, project_dir.name}:
                return verdict("PROJECT_BINDING")
        try:
            final_root = (project_dir / FINAL_DIR).resolve()
            video = (final_root / name).resolve()
            if not video.is_relative_to(final_root) or video.parent != final_root:
                return verdict("VIDEO_INVALID")
            if sha256_file(video) != digest_value:
                return verdict("DIGEST_MISMATCH")
        except (OSError, RuntimeError, ValueError):
            return verdict("VIDEO_INVALID")
        target_name = name
        video_path = video
        effective_target = target_value
    else:
        raise ValueError(f"unknown target_rule: {target_rule!r}")

    if target_rule == TARGET_NAMED_FINAL:
        qc_name = f"qc-report-{Path(target_name).stem}.json"
        if verify_qc_receipt:
            recorded_qc = data.get("qc_receipt")
            if recorded_qc != qc_name and not (
                    unified_v2 and allow_missing_qc_receipt_v2 and recorded_qc is None):
                return verdict("QC_RECEIPT")
        if verify_qc_report:
            report = _read_json_dict(project_dir / RECEIPTS_DIR / qc_name)
            if report is None:
                return verdict("QC_REPORT_UNREADABLE")
            if (report.get("schema") != QC_CANONICAL_SCHEMA
                    or report.get("currency") != CURRENCY_CURRENT
                    or report.get("overall") != "PASS"
                    or report.get("graded_target") != effective_target
                    or report.get("graded_video_sha256") != digest_value):
                return verdict("QC_REPORT_MISMATCH")
            if not matches_graded_video(report, video_path):
                return verdict("VIDEO_CHANGED")

    if unified_v2 and verify_v2_bindings:
        identity = data.get("final_identity")
        if not isinstance(identity, dict) or not _check_final(
                project_dir, identity, effective_target):
            return verdict("IDENTITY")
        quality_doc = data.get("quality_evidence")
        if not isinstance(quality_doc, dict):
            return verdict("QUALITY_MISSING")
        current = _current_quality_evidence(project_dir, effective_target, quality_digest)
        if not current or quality_doc != current:
            return verdict("QUALITY")
    elif not unified_v2 and verify_optional_v1_bindings:
        identity = data.get("final_identity")
        if identity is not None and (
                not isinstance(identity, dict)
                or not _check_final(project_dir, identity, effective_target)):
            return verdict("IDENTITY")
        quality_doc = data.get("quality_evidence")
        if quality_doc is not None:
            current = _current_quality_evidence(project_dir, effective_target, quality_digest)
            if not current or quality_doc != current:
                return verdict("QUALITY")

    return verdict(None)
