#!/usr/bin/env python3
"""Creator POV grill gate: mandatory human-voice alignment after research, before copy.

Both ``VIDEO`` and ``GRAPHIC_TEXT`` tracks share this companion gate right after
``contentops.precopy-research/v1`` and before drafting ``canonical-copy.json``,
``master-article.md`` or ``script/master.md``:

    00_preresearch/creator-grill.md   3-6 research-grounded Q&A with verbatim owner views
    receipts/creator-grill.json       fingerprint-bound human confirmation

Why a companion gate instead of expanding ``precopy-research/v1``'s hash:
historical approved research packages keep their exact SHA-256 fingerprint and
do not silently turn ``STALE``. All new projects pass both gates:

    precopy-research (facts & sources) -> creator-grill (owner POV & lived voice) -> copy
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import preresearch

SCHEMA = "contentops.creator-grill/v1"
CHECK_SCHEMA = "contentops.creator-grill-check/v1"

GRILL_FILE = preresearch.RESEARCH_DIR / "creator-grill.md"
RECEIPT = Path("receipts") / "creator-grill.json"

MIN_ANSWERED_QUESTIONS = 3
MAX_RECOMMENDED_QUESTIONS = 6
MIN_ANSWER_CHARS = 10

DIMENSION_ORDER: Tuple[str, ...] = (
    "stance",
    "experience",
    "tradeoff",
    "emotion_or_hook",
    "boundary",
)

_QUESTION_HEADER_RE = re.compile(r"^#{2,3}\s+(Q\d+)(?:[：:\s—-]+(.*))?$", re.IGNORECASE)
_QUESTION_LINE_RE = re.compile(r"^-\s*\*\*问题\*\*\s*[：:]\s*(.+?)\s*$")
_ANSWER_LINE_RE = re.compile(r"^-\s*\*\*我的回答\*\*\s*[：:]\s*(.*?)\s*$")
_PLACEHOLDER_RE = re.compile(r"\b(?:TODO|TBD|FIXME)\b|待填写|待补充|暂无回答|请填写", re.IGNORECASE)


class CreatorGrillError(RuntimeError):
    """A blocked creator-grill gate; copy drafting must not proceed."""

    def __init__(self, code: str, detail: str, report: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail
        self.report = report


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def compute_grill_sha256(project: Path) -> Optional[str]:
    """Return SHA-256 hex digest of ``00_preresearch/creator-grill.md`` if present."""
    path = project / GRILL_FILE
    if not path.is_file():
        return None
    return _sha256_bytes(path.read_bytes())


def _research_receipt_sha(project: Path, research_project: Optional[Path] = None) -> Optional[str]:
    target = research_project if research_project is not None else project
    # A human may confirm the grill after a complete research check but before
    # research approval is co-signed with the final copy review. Bind to the
    # artifact digest via lightweight fingerprint() instead of full check().
    try:
        artifact_sha = preresearch.fingerprint(target)
        if isinstance(artifact_sha, str) and re.fullmatch(r"[0-9a-f]{64}", artifact_sha):
            return artifact_sha
    except (OSError, RuntimeError, ValueError):
        pass
    receipt = _read_json(target / preresearch.RECEIPT)
    if not receipt:
        return None
    val = receipt.get("artifacts_sha256")
    return str(val).strip() if isinstance(val, str) and val.strip() else None


def _resolve_research_sha(
    project: Path,
    research_root: Path,
    research_sha256: Optional[str],
) -> Optional[str]:
    if isinstance(research_sha256, str) and re.fullmatch(r"[0-9a-f]{64}", research_sha256):
        return research_sha256
    return _research_receipt_sha(project, research_root)


def parse_qa_pairs(md_text: str) -> List[Dict[str, str]]:
    """Extract structured ``Q1..Qn`` blocks from ``creator-grill.md``."""
    entries: List[Dict[str, str]] = []
    cur: Optional[Dict[str, Any]] = None

    def _flush() -> None:
        if cur is None:
            return
        question = str(cur.get("question") or "").strip()
        answer_lines = [ln.strip() for ln in cur.get("answer_lines", []) if ln.strip()]
        answer = "\n".join(answer_lines).strip()
        entries.append({
            "id": str(cur["id"]),
            "label": str(cur.get("label") or "").strip(),
            "question": question,
            "answer": answer,
        })

    for raw in md_text.splitlines():
        stripped = raw.strip()
        hm = _QUESTION_HEADER_RE.match(stripped)
        if hm:
            _flush()
            cur = {
                "id": hm.group(1).upper(),
                "label": (hm.group(2) or "").strip(),
                "question": "",
                "answer_lines": [],
                "in_answer": False,
            }
            continue
        if cur is None:
            continue
        if stripped.startswith("## ") and not hm:
            _flush()
            cur = None
            continue
        qm = _QUESTION_LINE_RE.match(stripped)
        if qm:
            cur["question"] = qm.group(1).strip()
            cur["in_answer"] = False
            continue
        am = _ANSWER_LINE_RE.match(stripped)
        if am:
            cur["in_answer"] = True
            first = am.group(1).strip()
            if first:
                cur["answer_lines"].append(first)
            continue
        if cur.get("in_answer"):
            if stripped.startswith("- **") and "**：" in stripped:
                cur["in_answer"] = False
            elif stripped.startswith(">"):
                cur["answer_lines"].append(stripped.lstrip(">").strip())
            elif stripped:
                cur["answer_lines"].append(stripped)

    _flush()
    return entries


def _is_substantive_answer(text: str) -> bool:
    cleaned = re.sub(r"\s+", "", text or "")
    if len(cleaned) < MIN_ANSWER_CHARS:
        return False
    if _PLACEHOLDER_RE.search(text or ""):
        return False
    return True


def _validate_artifact(md_text: str) -> Tuple[List[Dict[str, str]], List[str]]:
    blockers: List[str] = []
    entries = parse_qa_pairs(md_text)
    if _PLACEHOLDER_RE.search(md_text):
        blockers.append("PLACEHOLDER_MARKER_REMAINING: remove all TODO/待填写 markers before confirming")

    answered: List[Dict[str, str]] = []
    for item in entries:
        if not item["question"] or _PLACEHOLDER_RE.search(item["question"]):
            continue
        if _is_substantive_answer(item["answer"]):
            answered.append(item)

    if len(answered) < MIN_ANSWERED_QUESTIONS:
        blockers.append(
            f"INSUFFICIENT_ANSWERS: need >= {MIN_ANSWERED_QUESTIONS} substantive creator answers, got {len(answered)}"
        )
    return answered, blockers


def check_creator_grill(
    project: Path,
    *,
    research_project: Optional[Path] = None,
    research_sha256: Optional[str] = None,
) -> Dict[str, Any]:
    """Validate ``creator-grill.md`` and its fingerprint-bound confirmation receipt."""
    project = Path(project).resolve()
    research_root = Path(research_project).resolve() if research_project is not None else project
    grill_path = project / GRILL_FILE
    receipt_path = project / RECEIPT

    if not grill_path.is_file():
        return {
            "schema": CHECK_SCHEMA,
            "status": "MISSING",
            "ok": False,
            "blockers": [f"GRILL_MISSING: {GRILL_FILE.as_posix()} not found"],
            "answered_count": 0,
            "grill_sha256": None,
            "research_sha256": _resolve_research_sha(project, research_root, research_sha256),
        }

    raw_bytes = grill_path.read_bytes()
    md_text = raw_bytes.decode("utf-8")
    grill_sha = _sha256_bytes(raw_bytes)
    research_sha = _resolve_research_sha(project, research_root, research_sha256)
    answered, blockers = _validate_artifact(md_text)

    if blockers:
        return {
            "schema": CHECK_SCHEMA,
            "status": "INCOMPLETE",
            "ok": False,
            "blockers": blockers,
            "answered_count": len(answered),
            "grill_sha256": grill_sha,
            "research_sha256": research_sha,
        }

    receipt = _read_json(receipt_path)
    if not receipt:
        return {
            "schema": CHECK_SCHEMA,
            "status": "UNSIGNED",
            "ok": False,
            "blockers": [f"GRILL_UNSIGNED: {RECEIPT.as_posix()} missing; run scripts/creator_grill.py confirm --confirm"],
            "answered_count": len(answered),
            "grill_sha256": grill_sha,
            "research_sha256": research_sha,
        }

    receipt_status = str(receipt.get("status") or "").upper()
    reviewer = str(receipt.get("reviewer") or "").strip()
    confirmed_at = str(receipt.get("confirmed_at") or "").strip()
    bound_grill_sha = str(receipt.get("grill_sha256") or "").strip()
    bound_research_sha = str(receipt.get("research_sha256") or "").strip()

    receipt_blockers: List[str] = []
    if receipt.get("schema") != SCHEMA or receipt_status != "CONFIRMED":
        receipt_blockers.append("GRILL_RECEIPT_INVALID: receipt must have schema contentops.creator-grill/v1 and status CONFIRMED")
    if not reviewer:
        receipt_blockers.append("REVIEWER_MISSING: receipt requires a named reviewer")
    if not confirmed_at:
        receipt_blockers.append("TIMESTAMP_MISSING: receipt requires confirmed_at")
    if bound_grill_sha != grill_sha:
        return {
            "schema": CHECK_SCHEMA,
            "status": "STALE",
            "ok": False,
            "blockers": ["GRILL_STALE: creator-grill.md changed after confirmation; re-confirm with --confirm"],
            "answered_count": len(answered),
            "grill_sha256": grill_sha,
            "bound_grill_sha256": bound_grill_sha,
            "research_sha256": research_sha,
        }
    if research_sha and bound_research_sha != research_sha:
        return {
            "schema": CHECK_SCHEMA,
            "status": "STALE",
            "ok": False,
            "blockers": ["RESEARCH_STALE: precopy-research fingerprint changed since creator-grill confirmation"],
            "answered_count": len(answered),
            "grill_sha256": grill_sha,
            "research_sha256": research_sha,
            "bound_research_sha256": bound_research_sha,
        }
    if receipt_blockers:
        return {
            "schema": CHECK_SCHEMA,
            "status": "UNSIGNED",
            "ok": False,
            "blockers": receipt_blockers,
            "answered_count": len(answered),
            "grill_sha256": grill_sha,
            "research_sha256": research_sha,
        }

    return {
        "schema": CHECK_SCHEMA,
        "status": "CONFIRMED",
        "ok": True,
        "blockers": [],
        "answered_count": len(answered),
        "reviewer": reviewer,
        "confirmed_at": confirmed_at,
        "grill_sha256": grill_sha,
        "research_sha256": research_sha,
    }


def confirm_creator_grill(
    project: Path,
    *,
    reviewer: str,
    opinion: str = "",
    research_project: Optional[Path] = None,
    research_sha256: Optional[str] = None,
) -> Dict[str, Any]:
    """Sign ``00_preresearch/creator-grill.md`` after fail-closed validation."""
    project = Path(project).resolve()
    research_root = Path(research_project).resolve() if research_project is not None else project
    reviewer_clean = (reviewer or "").strip()
    if not reviewer_clean:
        raise CreatorGrillError("REVIEWER_REQUIRED", "a named human reviewer is required to confirm creator grill")

    grill_path = project / GRILL_FILE
    if not grill_path.is_file():
        raise CreatorGrillError("GRILL_MISSING", f"{GRILL_FILE.as_posix()} does not exist")

    raw_bytes = grill_path.read_bytes()
    md_text = raw_bytes.decode("utf-8")
    answered, blockers = _validate_artifact(md_text)
    if blockers:
        raise CreatorGrillError("INCOMPLETE", "; ".join(blockers))

    grill_sha = _sha256_bytes(raw_bytes)
    research_sha = _resolve_research_sha(project, research_root, research_sha256)
    payload: Dict[str, Any] = {
        "schema": SCHEMA,
        "status": "CONFIRMED",
        "reviewer": reviewer_clean,
        "opinion": (opinion or "Confirmed creator POV answers in grill session").strip(),
        "confirmed_at": _now(),
        "answered_count": len(answered),
        "grill_sha256": grill_sha,
        "research_sha256": research_sha or "",
        "production_ready": False,
        "publish_authorized": False,
        "note": "Creator-authored viewpoints only; AI never fabricates lived experience or opinions.",
    }
    receipt_path = project / RECEIPT
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def require_creator_grill(
    project: Path,
    *,
    research_project: Optional[Path] = None,
    research_sha256: Optional[str] = None,
) -> Dict[str, Any]:
    """Raise :class:`CreatorGrillError` unless creator grill is ``CONFIRMED``."""
    report = check_creator_grill(
        project,
        research_project=research_project,
        research_sha256=research_sha256,
    )
    if not report.get("ok"):
        raise CreatorGrillError(str(report.get("status") or "BLOCKED"), "; ".join(report.get("blockers") or []), report)
    return report
