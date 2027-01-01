"""Evaluate native visual-QC sampling results into the visual-gate receipt.

Uses the repository's own ``qc_visual.py`` frame sampling, black-frame and
shot-contact metrics — no external animation-skill runtime is needed. A PASS or
WARN result is still only an automated screen; human review remains separate.
"""
from __future__ import annotations

from typing import Any, Dict, Mapping, Optional


SCHEMA = "contentops.visual-gate/v1"


def evaluate_visual_report(
    visual_qc: Mapping[str, Any],
    *,
    frame_sampling_valid: bool,
) -> Dict[str, Any]:
    """Map native ``qc_visual`` output to a fail-closed visual-gate result."""
    data = visual_qc if isinstance(visual_qc, Mapping) else {}
    summary = data.get("summary") if isinstance(data.get("summary"), Mapping) else {}
    shot_qc = data.get("shot_content_qc") if isinstance(data.get("shot_content_qc"), Mapping) else {}
    status = str(data.get("status") or "").upper()

    def _int(value: Any) -> Optional[int]:
        try:
            return int(value) if value is not None else None
        except (TypeError, ValueError):
            return None

    total_samples = _int(summary.get("total_samples")) or 0
    black_frames = _int(summary.get("black_frames")) or 0
    extraction_failures = _int(summary.get("extraction_failures"))
    metrics = {
        "black_frames": black_frames,
        "black_ratio": round(black_frames / total_samples, 4) if total_samples > 0 else None,
        "extraction_failures": extraction_failures,
        "measurement_failures": _int(summary.get("measurement_failures")),
        "shot_count": shot_qc.get("shot_count"),
        "sampled_shots": shot_qc.get("sampled_shots"),
        "shot_content_state": shot_qc.get("state"),
    }

    reason: Optional[str]
    if not frame_sampling_valid:
        state, gate_light = "BLOCKED", "red"
        reason = "fixed-interval frame sampling or contact sheet is incomplete"
    elif status == "PASS":
        state, gate_light = "PASS", "green"
        reason = None
    elif status == "WARN":
        state, gate_light = "WARN", "yellow"
        reason = str(data.get("reason")) if data.get("reason") else None
    elif status == "FAIL":
        state, gate_light = "FAIL", "red"
        reason = str(data.get("reason")) if data.get("reason") else "visual sampling QC failed"
    else:
        state, gate_light = "BLOCKED", "red"
        reason = str(data.get("reason")) if data.get("reason") else "missing or unrecognized visual QC status"

    return {
        "schema": SCHEMA,
        "engine": "contentops-native-qc-visual",
        "state": state,
        "gate_light": gate_light,
        "metrics": metrics,
        "reason": reason,
        "production_ready": False,
        "publish_authorized": False,
        "human_review": "PENDING_FOUNDER_REVIEW",
    }
