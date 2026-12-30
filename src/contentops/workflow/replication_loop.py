"""Closed-loop join between external creator teardowns and internal experiments.

Read-only advisory analyzer connecting:
  1. External peer outlier observations (`editorial_peers.py`)
  2. External annotated creative patterns (`editorial_peer_patterns.py`)
  3. Internal preregistered experiments (`editorial_experiments.py`)
  4. Internal experiment review outcomes (`experiment-*-review.json`)

Never mutates CSVs, DNA, approvals, or publication state.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SCHEMA_LOOP_SUMMARY = "contentops.replication-loop-summary/v1"


def _load_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file() or path.is_symlink():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def build_loop_summary(data_dir: Path) -> dict[str, Any]:
    """Build an offline closed-loop summary over `.local/editorial-ops/`."""
    import editorial_ops as ops
    import editorial_peer_patterns as peer_patterns
    import editorial_peers as peers

    directory = ops.local_dir(data_dir)
    peer_rows = ops.load(directory, "peers.csv") if (directory / "peers.csv").is_file() else []

    outlier_by_case: dict[str, dict[str, Any]] = {}
    if (directory / "peers.csv").is_file() and (directory / "peer-context.csv").is_file():
        peer_report = peers.analyze(directory)
        for row in peer_report.get("results") or []:
            if row.get("status") == "OBSERVED_OUTLIER":
                outlier_by_case[row["case_id"]] = row

    pattern_by_case: dict[str, dict[str, Any]] = {}
    if (directory / "peer-patterns.csv").is_file():
        for row in peer_patterns.read(directory):
            pattern_by_case[row["case_id"]] = row

    linked_trials: list[dict[str, Any]] = []
    tested_case_ids: set[str] = set()
    reviewed_count = 0

    for exp_file in sorted(directory.glob("experiment-*.json")):
        if exp_file.name.endswith("-review.json"):
            continue
        plan = _load_json(exp_file)
        if not plan or plan.get("schema") != "contentops.bounded-editorial-experiment/v1":
            continue
        src = plan.get("source_pattern")
        if not isinstance(src, dict):
            continue
        exp_id = str(plan.get("experiment_id") or "")
        case_id = src.get("case_id")
        if case_id:
            tested_case_ids.add(str(case_id))

        rev_path = directory / f"experiment-{exp_id}-review.json"
        rev = _load_json(rev_path)
        if rev is not None:
            reviewed_count += 1

        outlier_info = outlier_by_case.get(str(case_id)) if case_id else None
        linked_trials.append(
            {
                "experiment_id": exp_id,
                "account": plan.get("account"),
                "platform": plan.get("platform"),
                "topic": plan.get("topic"),
                "variable": plan.get("variable"),
                "source_pattern": src,
                "external_outlier_ratio": (
                    outlier_info.get("ratio_to_peer_median") if outlier_info else None
                ),
                "arms": plan.get("arms"),
                "review_status": rev.get("status") if rev else "NOT_RUN",
                "observed_priority": rev.get("observed_priority") if rev else None,
                "guardrail_status": (
                    (rev.get("guardrails") or {}).get("status") if rev else "NOT_RUN"
                ),
                "next_action": rev.get("next_action") if rev else "AWAITING_REAL_SAMPLES",
            }
        )

    untested_outlier_patterns: list[dict[str, Any]] = []
    for case_id, outlier in sorted(
        outlier_by_case.items(),
        key=lambda kv: -(kv[1].get("ratio_to_peer_median") or 0.0),
    ):
        if case_id in tested_case_ids:
            continue
        pat = pattern_by_case.get(case_id)
        untested_outlier_patterns.append(
            {
                "case_id": case_id,
                "topic": outlier.get("topic"),
                "platform": (outlier.get("cohort") or {}).get("platform"),
                "peer_alias": (outlier.get("cohort") or {}).get("peer_alias"),
                "ratio_to_peer_median": outlier.get("ratio_to_peer_median"),
                "annotated": pat is not None,
                "patterns": (
                    {k: pat[k] for k in peer_patterns.DIMENSIONS} if pat else None
                ),
                "original_application": pat.get("original_application") if pat else None,
            }
        )

    return {
        "schema": SCHEMA_LOOP_SUMMARY,
        "status": "ADVISORY_ONLY",
        "external_cases_count": len(peer_rows),
        "external_outliers_count": len(outlier_by_case),
        "annotated_patterns_count": len(pattern_by_case),
        "linked_experiments_count": len(linked_trials),
        "reviewed_experiments_count": reviewed_count,
        "linked_trials": linked_trials,
        "untested_outlier_patterns": untested_outlier_patterns,
        "dna_changed": False,
        "production_ready": False,
        "publish_authorized": False,
        "finding": (
            "External teardowns propose hypotheses only; internal cohort reviews "
            "and Founder judgment govern any workflow or DNA update."
        ),
    }
