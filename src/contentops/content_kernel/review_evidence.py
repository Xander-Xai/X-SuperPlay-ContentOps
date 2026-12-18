"""Review view over existing SourceArtifact and ClaimLedger records.

This is a binding, not a new evidence ledger or a grant of rights. The operator
must supply the existing claim ledger and the pinned source files. A reviewer
sees the claim text, matched excerpts and stated rights before signing.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any, Dict

from contentops.evidence.claim_ledger import ClaimLedger
from contentops.evidence.source_artifact import EVIDENCE_CAPABLE_PERMISSIONS, SourceArtifact
from contentops.evidence.text_matching import quote_occurs

BINDINGS = Path("00_preresearch/bundle-evidence.json")
SCHEMA = "contentops.bundle-evidence-bindings/v1"


def inside(root: Path, value: Any, *, required: bool = True) -> Path:
    """Return a scoped local file; never normalize a foreign path into a safe one."""
    if not isinstance(value, str) or not value or "\\" in value or ":" in value:
        raise ValueError("review evidence needs a project-relative file")
    relative = PurePosixPath(value)
    if relative.is_absolute() or ".." in relative.parts or not relative.parts:
        raise ValueError("review evidence file lies outside the project")
    base = root.resolve()
    target = (base / relative).resolve()
    if base not in target.parents:
        raise ValueError("review evidence file lies outside the project")
    if required and not target.is_file():
        raise ValueError(f"missing review evidence file: {relative}")
    return target


def _text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} is required")
    return value.strip()


def _time(value: Any, label: str) -> str:
    result = _text(value, label)
    instant = datetime.fromisoformat(result.replace("Z", "+00:00"))
    if instant.tzinfo is None:
        raise ValueError(f"{label} must include a time zone")
    return result


def _nonempty_list(value: Any, label: str) -> list:
    if not isinstance(value, list) or not value:
        raise ValueError(f"{label} must be a non-empty list")
    return value


def project_document(project: Path, bundle: Dict[str, Any]) -> Dict[str, Any]:
    """Compute the current reviewable evidence; no crawling, downloads or writes."""
    project = Path(project).resolve()
    path = inside(project, BINDINGS.as_posix())
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or raw.get("schema") != SCHEMA:
        raise ValueError("invalid bundle evidence bindings schema")
    source = bundle.get("source") or {}
    expected_refs = _nonempty_list(source.get("source_refs"), "Bundle source_refs")
    expected_claims = _nonempty_list(source.get("claim_refs"), "Bundle claim_refs")
    if (any(not isinstance(x, str) or not x.strip() for x in expected_refs + expected_claims)
            or len(set(expected_refs)) != len(expected_refs)
            or len(set(expected_claims)) != len(expected_claims)):
        raise ValueError("Bundle references must be unique, non-empty strings")

    sources = {}
    reference = {}
    for entry in _nonempty_list(raw.get("sources"), "source bindings"):
        if not isinstance(entry, dict):
            raise ValueError("source bindings must be objects")
        ref = _text(entry.get("ref"), "source ref")
        key = _text(entry.get("id"), "SourceArtifact id")
        if ref not in expected_refs or ref in reference or key in sources:
            raise ValueError("each source binding must name one unique Bundle reference and Artifact")
        relative = _text(entry.get("path"), "source path")
        permission = _text(entry.get("permission"), "evidence permission")
        if permission not in EVIDENCE_CAPABLE_PERMISSIONS:
            raise ValueError(f"source {key} lacks a recognized evidence permission")
        rights = _text(entry.get("rights_basis"), "actual rights basis for review")
        captured = _time(entry.get("captured_at"), "source capture time")
        artifact = SourceArtifact.from_path(
            id=key, source_type=_text(entry.get("type"), "SourceArtifact type"),
            title=_text(entry.get("title"), "SourceArtifact title"), path=inside(project, relative),
            repo_root=project, permission=permission, notes=rights, captured_at=captured,
        )
        if artifact.sha256 != _text(entry.get("sha256"), "pinned source digest"):
            raise ValueError(f"source {key} no longer matches the pinned bytes")
        sources[key] = artifact
        reference[ref] = key
    if set(reference) != set(expected_refs):
        raise ValueError("every Bundle source needs an evidence and rights binding")

    ledger_path = inside(project, raw.get("claim_ledger"))
    ledger = ClaimLedger.load(ledger_path)
    claims = ledger.by_id()
    if set(claims) != set(expected_claims):
        raise ValueError("ClaimLedger must cover exactly the Bundle claims")
    problems = ledger.verify(sources, project)
    if problems:
        raise ValueError("; ".join(problems))

    by_id = {key: ref for ref, key in reference.items()}
    rows = []
    for key in expected_claims:
        claim = claims[key]
        links = []
        for ident in claim.artifacts:
            artifact = sources[ident]
            text = artifact.text(project)
            matches = [q for q in claim.quotes if quote_occurs(q, text or "", artifact.path)]
            if (text is not None and not matches) or (text is None and not claim.locator):
                raise ValueError(f"claim {key} lacks a matched quote or locator for {ident}")
            links.append({"source_ref": by_id[ident], "source": artifact.as_dict(),
                          "matched_quotes": matches, "locator": claim.locator})
        rows.append({"claim_id": key, "text": claim.text, "evidence": links})
    questions = raw.get("owner_questions")
    if questions is not None and not isinstance(questions, list):
        raise ValueError("owner_questions must be a list")
    return {
        "bundle_id": bundle.get("bundle_id"),
        "topic_thesis": source.get("topic_thesis"),
        "claim_ledger_sha256": hashlib.sha256(ledger_path.read_bytes()).hexdigest(),
        "claims": rows,
        "sources": [{"ref": ref, "source": sources[reference[ref]].as_dict()}
                    for ref in expected_refs],
        "owner_questions": [_text(x, "owner question") for x in (
            questions or [
                "Do the cited excerpts support each assertion, and are the review and usage rights valid?",
                "Is the copy appropriate for both the intended audience and the selected content format?",
            ])],
    }


def markdown(view: Dict[str, Any]) -> str:
    """Show the exact decision inputs; assertions and sources remain operator data."""
    lines = [f"# Bundle evidence review: {view['bundle_id']}", "",
             "Read-only review material; not an approval or publication grant.", "",
             str(view.get("topic_thesis") or ""), "", "## Claims and evidence", ""]
    for claim in view["claims"]:
        lines.extend((f"### {claim['claim_id']}", "", claim["text"], ""))
        for link in claim["evidence"]:
            src = link["source"]
            lines.append(f"- {link['source_ref']} · {src['title']} · {src['captured_at']}")
            lines.append(f"  - Permission: {src['permission']}; stated rights basis: {src['notes']}")
            lines.append(f"  - Artifact: {src['id']} · SHA-256 `{src['sha256']}`")
            lines.extend(f"  - Matched excerpt: {quote}" for quote in link["matched_quotes"])
            if link["locator"]:
                lines.append(f"  - Locator: {link['locator']}")
        lines.append("")
    lines.extend(("", "## Human decisions still required", ""))
    lines.extend(f"- {question}" for question in view["owner_questions"])
    return "\n".join(lines) + "\n"
