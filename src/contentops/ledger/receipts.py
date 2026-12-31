"""One receipt envelope over the parallel receipt schemas.

The repository grew several receipt schemas in parallel (``engine-receipt/v1``,
``video-receipt/v1``, ``m5-run/v1``, ``produce-video/v1``, ``make-content-run/v1``,
``qc-canonical/v1``, ``visual-gate/v1`` plus filename-addressed files such as
``human-review.json`` and ``compose.json``).  Existing writers and existing
tests keep reading those files unchanged; this module converges them at the
*reading* layer instead of rewriting history:

* :func:`classify` maps a receipt to one :class:`ReceiptKind` (schema first,
  filename second) so every reader agrees on what a file *is*;
* :func:`envelope` wraps the exact payload in a ``contentops.receipt-envelope/v1``
  record: kind, stage, owner, state, pass/fail, hashes, cost and the SHA-256 of
  the payload in canonical JSON (plus the raw file SHA-256);
* :func:`wrap_receipt` / :func:`verify_envelope` are the same envelope for new
  receipts and for re-checking a stored one.

An unregistered schema is never treated as evidence: ``kind`` is
``"unregistered"`` and ``ok`` stays ``None`` (fail closed).
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ENVELOPE_SCHEMA = "contentops.receipt-envelope/v1"

#: Completion states. Kept in step with ``contentops.easel.driver``; a test
#: asserts the two never drift apart.
M5_DONE_STATES = ("PENDING_FOUNDER_REVIEW", "REVOKED")
HANDOFF_DONE_STATES = ("READY_FOR_PRODUCTION", "READY_FOR_MANUAL_PACKAGE")
GRAPHIC_DONE_STATES = ("AWAITING_MANUAL_REVIEW",)
QC_OK_STATES = ("PASS", "WARN")
QC_CURRENT = "CURRENT"
PRODUCE_OK_STATES = ("QC_PASSED", "QC_WARN_HISTORICAL")
MAKE_OK_STATES = ("QC_PASSED", "AWAITING_MANUAL_REVIEW")
VIDEO_RECEIPT_OK_STATES = ("TECHNICALLY_CHECKED",)

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_TIME_KEYS = ("finished_at", "reviewed_at", "checked_at", "generated_at",
              "created_at", "recorded_at", "started_at")
_HASH_LIMIT = 24
_HASH_DEPTH = 3


@dataclass(frozen=True)
class ReceiptKind:
    """One receipt family: what it is, which ledger stage owns it, who writes it."""

    kind: str
    stage: str
    owner: str
    schema: Optional[str] = None
    filename: Optional[str] = None


#: Order matters only for documentation; lookup is by schema or filename.
KINDS: Tuple[ReceiptKind, ...] = (
    ReceiptKind("human-review", "review", "contentops.workflow.m5_review_stage",
                filename="human-review.json"),
    ReceiptKind("compose", "production", "contentops.workflow.m5_compose_stage",
                filename="compose.json"),
    ReceiptKind("production-intent", "intent", "scripts/production_gates.py",
                schema="contentops.production-intent/v1"),
    ReceiptKind("copy-review", "copy_review", "contentops.workflow.copy_review",
                schema="contentops.copy-review/v1"),
    ReceiptKind("bundle-handoff", "intent", "contentops.content_kernel.handoff",
                schema="contentops.bundle-handoff/v1"),
    ReceiptKind("make-content-run", "production", "scripts/make_content.py",
                schema="contentops.make-content-run/v1"),
    ReceiptKind("produce-video", "production", "scripts/produce_video.py",
                schema="contentops.produce-video/v1"),
    ReceiptKind("m5-run", "production", "scripts/m5_production.py",
                schema="contentops.m5-run/v1"),
    ReceiptKind("qc-canonical", "qc", "scripts/qc_video.py",
                schema="contentops.qc-canonical/v1"),
    ReceiptKind("visual-gate", "visual_qc", "contentops.media.visual_gate",
                schema="contentops.visual-gate/v1"),
    ReceiptKind("engine-receipt", "render", "contentops.media.engine_registry",
                schema="contentops.engine-receipt/v1"),
    ReceiptKind("video-receipt", "render", "contentops.media.*",
                schema="contentops.video-receipt/v1"),
    ReceiptKind("graphic-package", "production", "scripts/graphic_package.py",
                schema="contentops.graphic-package/v1"),
    # M5 per-stage detail receipts: known, listed under the ``steps`` stage.
    ReceiptKind("m5-preflight", "steps", "contentops.workflow.m5_preflight",
                schema="contentops.m5-preflight/v1"),
    ReceiptKind("m5-sources", "steps", "contentops.workflow.m5_source_stages",
                schema="contentops.m5-sources/v1"),
    ReceiptKind("claim-verification", "steps", "contentops.evidence",
                schema="contentops.claim-verification/v1"),
    ReceiptKind("m5-script-check", "steps", "scripts/m5_production.py",
                schema="contentops.m5-script-check/v1"),
    ReceiptKind("m5-assets-check", "steps", "contentops.workflow.m5_asset_stage",
                schema="contentops.m5-assets-check/v1"),
    ReceiptKind("m5-narration", "steps", "contentops.workflow.m5_narration_stage",
                schema="contentops.m5-narration/v1"),
    ReceiptKind("m5-subtitles", "steps", "contentops.workflow.m5_subtitles_stage",
                schema="contentops.m5-subtitles/v1"),
    ReceiptKind("m5-motion-stage", "steps", "contentops.workflow.m5_motion_stage",
                schema="contentops.m5-motion-stage/v1"),
    ReceiptKind("visual-qc", "visual_qc", "scripts/qc_visual.py",
                filename="visual-qc.json"),
    ReceiptKind("agent-driver-receipt", "operation", "contentops.easel.driver",
                schema="contentops.agent-driver-receipt/v1"),
    # T7 evidence/rights ledger and material closure (Round 13).
    ReceiptKind("evidence-rights-ledger", "steps", "contentops.evidence.rights_ledger",
                schema="contentops.evidence-rights-ledger/v1"),
    ReceiptKind("source-permissions", "steps", "contentops.script.m5_bridge",
                schema="contentops.source-permissions/v1"),
    ReceiptKind("media-rights-review", "steps", "contentops.media.rights_gate",
                schema="contentops.media-rights-review/v1"),
    ReceiptKind("evidence-pack", "steps", "contentops.script.evidence",
                schema="contentops.evidence-pack/v1"),
    ReceiptKind("material-needs", "steps", "contentops.workflow.material_needs",
                schema="contentops.material-needs/v1"),
    ReceiptKind("simulated-recording-source", "steps", "contentops.media.simulated_recording",
                schema="contentops.simulated-recording-source/v1"),
    ReceiptKind("material-plan", "steps", "contentops.workflow.m5_pipeline",
                schema="contentops.material-plan/v1"),
    ReceiptKind("simulated-recording-chain", "steps", "contentops.media.simulated_recording",
                schema="contentops.simulated-recording-chain/v1"),
    # T8 compliance gate (after copy review, before delivery).
    ReceiptKind("compliance-gate", "compliance", "contentops.compliance.gate",
                schema="contentops.compliance-gate/v1"),
    # T9 48h metric feedback: the ANALYSIS report ``scripts/video_feedback_48h.py analyze``
    # writes (INSUFFICIENT_DATA / DESCRIPTIVE_ONLY); informational, never a pass.
    ReceiptKind("video-feedback-48h", "metrics", "scripts/video_feedback_48h.py",
                schema="contentops.video-feedback-48h-analysis/v1"),
    ReceiptKind("operation-receipt", "operation", "contentops.workbench.host",
                schema="contentops.operation-receipt/v1"),
)

KIND_BY_SCHEMA: Dict[str, ReceiptKind] = {
    kind.schema: kind for kind in KINDS if kind.schema}
KIND_BY_FILENAME: Dict[str, ReceiptKind] = {
    kind.filename: kind for kind in KINDS if kind.filename}


def canonical_json(value: Any) -> str:
    """Deterministic JSON used for every digest in the ledger."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def payload_sha256(payload: Any) -> str:
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def classify(path: "str | Path", payload: Any) -> Optional[ReceiptKind]:
    """The receipt family for a file: payload schema first, filename second."""
    if isinstance(payload, dict):
        schema = payload.get("schema")
        if isinstance(schema, str) and schema in KIND_BY_SCHEMA:
            return KIND_BY_SCHEMA[schema]
    name = Path(str(path)).name
    return KIND_BY_FILENAME.get(name)


def _recorded_at(payload: Any) -> Optional[str]:
    if not isinstance(payload, dict):
        return None
    for key in _TIME_KEYS:
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return None


def _collect_hashes(payload: Any, *, prefix: str = "", depth: int = 0,
                    found: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """Every ``*_sha256``/``sha256`` string under the payload, by dotted path."""
    if found is None:
        found = {}
    if depth > _HASH_DEPTH or len(found) >= _HASH_LIMIT:
        return found
    if isinstance(payload, dict):
        for key in sorted(payload):
            value = payload[key]
            dotted = f"{prefix}{key}"
            if (isinstance(value, str) and _SHA256.match(value)
                    and (key.endswith("_sha256") or key == "sha256")):
                found[dotted] = value
                if len(found) >= _HASH_LIMIT:
                    break
            elif isinstance(value, dict):
                _collect_hashes(value, prefix=dotted + ".", depth=depth + 1,
                                found=found)
    return found


def _collect_cost(payload: Any) -> Dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    cost: Dict[str, Any] = {}
    calls = payload.get("external_provider_calls")
    if isinstance(calls, int) and not isinstance(calls, bool):
        cost["external_provider_calls"] = calls
    amount = payload.get("external_cost")
    if isinstance(amount, (int, float)) and not isinstance(amount, bool):
        cost["external_cost"] = float(amount)
    reason = payload.get("external_cost_reason")
    if isinstance(reason, str) and reason.strip():
        cost["external_cost_reason"] = reason
    return cost


def _state_and_ok(kind: ReceiptKind, payload: Any) -> Tuple[Optional[str], Optional[bool]]:
    """What state the receipt reports and whether it passes its own contract."""
    if not isinstance(payload, dict):
        return None, None
    name = kind.kind
    if name == "m5-run":
        state = payload.get("human_review")
        stages = payload.get("stages")
        ok = (isinstance(stages, dict) and bool(stages)
              and state in M5_DONE_STATES
              and payload.get("production_ready") is False)
        return state if isinstance(state, str) else None, bool(ok)
    if name == "produce-video":
        state = payload.get("state")
        return (state if isinstance(state, str) else None,
                state in PRODUCE_OK_STATES)
    if name == "make-content-run":
        state = payload.get("producer_state")
        return (state if isinstance(state, str) else None,
                state in MAKE_OK_STATES)
    if name == "qc-canonical":
        state = payload.get("overall")
        ok = state in QC_OK_STATES and payload.get("currency") == QC_CURRENT
        return state if isinstance(state, str) else None, bool(ok)
    if name == "visual-gate":
        state = payload.get("state")
        return (state if isinstance(state, str) else None,
                state in QC_OK_STATES)
    if name == "engine-receipt":
        contract = payload.get("contract")
        output = payload.get("output") if isinstance(payload.get("output"), dict) else {}
        digest = output.get("sha256")
        state = {"render": "RENDERED", "compose": "COMPOSED"}.get(contract)
        ok = isinstance(digest, str) and bool(_SHA256.match(digest))
        return state or (contract if isinstance(contract, str) else None), bool(ok)
    if name == "video-receipt":
        state = payload.get("status")
        return (state if isinstance(state, str) else None,
                state in VIDEO_RECEIPT_OK_STATES)
    if name == "bundle-handoff":
        state = payload.get("state")
        return (state if isinstance(state, str) else None,
                state in HANDOFF_DONE_STATES)
    if name == "graphic-package":
        state = payload.get("status")
        return (state if isinstance(state, str) else None,
                state in GRAPHIC_DONE_STATES)
    if name == "copy-review":
        state = payload.get("status")
        return (state if isinstance(state, str) else None, state == "APPROVED")
    if name == "production-intent":
        return "PRESENT", True
    if name == "agent-driver-receipt":
        state = payload.get("status")
        ok = state == "OK" and payload.get("returncode") == 0
        return (state if isinstance(state, str) else None, bool(ok))
    if name == "operation-receipt":
        state = payload.get("status")
        return (state if isinstance(state, str) else None, state == "OK")
    if name == "human-review":
        state = payload.get("state")
        decision = str(payload.get("decision") or "").upper()
        reviewer = payload.get("reviewer")
        ok = (state in ("APPROVED", "CONTENT_REVIEWED")
              and decision in ("APPROVE", "APPROVED")
              and isinstance(reviewer, str) and bool(reviewer.strip()))
        return (state if isinstance(state, str) else None, bool(ok))
    if name == "compose":
        state = payload.get("status")
        return (state if isinstance(state, str) else None, state == "OK")
    if name == "m5-preflight":
        state = payload.get("state")
        return (state if isinstance(state, str) else None, state == "READY")
    if name in ("m5-assets-check", "claim-verification", "m5-script-check"):
        flag = payload.get("ok")
        if not isinstance(flag, bool):
            return None, None
        return ("OK" if flag else "FAIL"), flag
    if name == "m5-motion-stage":
        state = payload.get("state")
        return (state if isinstance(state, str) else None, state == "OK")
    if name == "visual-qc":
        state = payload.get("status")
        return (state if isinstance(state, str) else None, state in QC_OK_STATES)
    if name in ("m5-sources", "m5-narration", "m5-subtitles"):
        # Informational stage receipts without a pass/fail verdict.
        return None, None
    if name == "evidence-rights-ledger":
        flag = payload.get("ok")
        if not isinstance(flag, bool):
            return None, None
        return ("OK" if flag else "PROBLEMS"), flag
    if name == "compliance-gate":
        state = payload.get("state")
        return (state if isinstance(state, str) else None, state == "PASS")
    if name == "material-needs":
        beats = payload.get("beats")
        ok = (payload.get("schema") == "contentops.material-needs/v1"
              and isinstance(beats, list) and bool(beats))
        return ("PRESENT" if ok else "INVALID"), bool(ok)
    if name == "video-feedback-48h":
        # An ANALYSIS report (descriptive or insufficient data), never a verdict.
        state = payload.get("status")
        return (state if isinstance(state, str) else None, None)
    if name == "material-plan":
        if payload.get("present") is not True:
            return "MISSING", False
        satisfied = payload.get("satisfied")
        unsatisfied = payload.get("unsatisfied")
        numbers = all(isinstance(v, int) and not isinstance(v, bool) for v in (satisfied, unsatisfied))
        ok = numbers and unsatisfied == 0
        return ("SATISFIED" if ok else "UNSATISFIED"), bool(ok)
    if name == "simulated-recording-chain":
        flag = payload.get("ok")
        if not isinstance(flag, bool):
            return None, None
        # Simulated material stays non-evidence: ok only describes the labels.
        return ("OK" if flag else "PROBLEMS"), flag
    if name in ("source-permissions", "media-rights-review", "evidence-pack",
                "simulated-recording-source"):
        return None, None
    return None, None


def envelope(source: str, payload: Any, *, project: str,
             raw_bytes: Optional[bytes] = None,
             mtime: Optional[str] = None,
             kind: Optional[str] = None) -> Dict[str, Any]:
    """Wrap one receipt payload in the unified ``contentops.receipt-envelope/v1``.

    ``source`` is the project-relative receipt path (``receipts/m5-run.json``).
    ``raw_bytes`` carries the exact on-disk bytes so the envelope records both
    the semantic payload digest and the file digest the archive is keyed by.
    """
    family = classify(source, payload)
    if family is None and kind is not None:
        family = next((item for item in KINDS if item.kind == kind), None)
    if family is not None and family.kind == "unregistered":
        family = None
    state, ok = _state_and_ok(family, payload) if family is not None else (None, None)
    production_ready = payload.get("production_ready") if isinstance(payload, dict) else None
    human_review = payload.get("human_review") if isinstance(payload, dict) else None
    return {
        "schema": ENVELOPE_SCHEMA,
        "kind": family.kind if family is not None else "unregistered",
        "stage": family.stage if family is not None else None,
        "owner": family.owner if family is not None else None,
        "payload_schema": (payload.get("schema")
                           if isinstance(payload, dict)
                           and isinstance(payload.get("schema"), str) else None),
        "source": source,
        "payload_sha256": payload_sha256(payload),
        "file_sha256": (hashlib.sha256(raw_bytes).hexdigest()
                        if raw_bytes is not None else None),
        "state": state,
        "ok": ok,
        "recorded_at": _recorded_at(payload),
        "modified_at": mtime,
        "hashes": _collect_hashes(payload),
        "cost": _collect_cost(payload),
        "production_ready": production_ready if isinstance(production_ready, bool) else None,
        "human_review": human_review if isinstance(human_review, str) else None,
    }


def wrap_receipt(payload: Dict[str, Any], *, source: str, project: str,
                 kind: Optional[str] = None) -> Dict[str, Any]:
    """Envelope for a receipt that has not been written to disk yet."""
    return envelope(source, payload, project=project, kind=kind)


def verify_envelope(document: Dict[str, Any], payload: Any) -> List[str]:
    """Re-check a stored envelope against the payload it claims to describe."""
    problems: List[str] = []
    if not isinstance(document, dict):
        return ["envelope is not an object"]
    if document.get("schema") != ENVELOPE_SCHEMA:
        problems.append("envelope schema is not contentops.receipt-envelope/v1")
    try:
        digest = payload_sha256(payload)
    except (TypeError, ValueError) as exc:  # non-canonical JSON value
        problems.append(f"payload is not canonical JSON: {exc}")
        return problems
    if document.get("payload_sha256") != digest:
        problems.append("payload_sha256 does not match the payload")
    family = classify(document.get("source") or "", payload)
    expected_kind = family.kind if family is not None else "unregistered"
    if document.get("kind") != expected_kind:
        problems.append(f"kind {document.get('kind')!r} does not match {expected_kind!r}")
    if isinstance(payload, dict):
        schema = payload.get("schema")
        if (isinstance(schema, str)
                and document.get("payload_schema") != schema):
            problems.append("payload_schema does not match the payload")
    return problems
