"""Local-only evidence and named decisions for synthetic Bundle integration tests."""
import hashlib
import json
from pathlib import Path

from contentops.content_kernel.review_evidence import BINDINGS, SCHEMA
from contentops.evidence.claim_ledger import CLAIM_SCHEMA
from contentops.workflow import copy_review, preresearch
from test_precopy_research import _intent, _valid_artifacts


def evidence(project, bundle):
    folder = project / BINDINGS.parent
    folder.mkdir(parents=True, exist_ok=True)
    claim_path = folder / "fixture-claim-ledger.json"
    text = "Fixture quotation from a local synthetic document."
    sources = []
    for index, ref in enumerate(bundle["source"]["source_refs"], 1):
        key = f"fixture-source-{index}"
        path = folder / f"{key}.txt"
        path.write_text(text, encoding="utf-8")
        sources.append({
            "ref": ref, "id": key, "path": path.relative_to(project).as_posix(),
            "type": "document", "title": key, "permission": "CREATED_BY_OWNER",
            "rights_basis": "Test author created this synthetic text; no external asset.",
            "captured_at": "2026-12-18T00:00:00Z",
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        })
    claim_path.write_text(json.dumps({
        "schema": CLAIM_SCHEMA,
        "claims": [{"id": claim, "text": "An explicitly synthetic integration claim.",
                    "artifacts": [sources[0]["id"]], "quotes": [text]}
                   for claim in bundle["source"]["claim_refs"]],
    }), encoding="utf-8")
    (project / BINDINGS).write_text(json.dumps({
        "schema": SCHEMA, "sources": sources,
        "claim_ledger": claim_path.relative_to(project).as_posix(),
    }), encoding="utf-8")


def approve(project, bundle, *, account, fmt, bundle_path=None, root=None, sign_research=True):
    project = Path(project)
    evidence(project, bundle)
    if sign_research:
        _valid_artifacts(project, _intent(target_pipeline=fmt))
        preresearch.approve(project, reviewer="Fixture Reviewer", opinion="Synthetic research only")
    if fmt == "VIDEO":
        master = project / "script" / "master.md"
        master.parent.mkdir(parents=True, exist_ok=True)
        if not master.exists():
            master.write_text("Synthetic approved fixture script.", encoding="utf-8")
    for value in (bundle.get("assets") or {}).values():
        for ref in value:
            if ref.startswith("project://"):
                target = project / ref.removeprefix("project://")
                target.parent.mkdir(parents=True, exist_ok=True)
                if not target.exists():
                    target.write_bytes(b"Synthetic fixture bytes, not real media.")
    return copy_review.decide_bundle(
        project, bundle_path or project / "bundle.json", repo_root=root or project,
        reviewer="Fixture Reviewer", opinion="Synthetic approval for an offline test",
        reviewed_at="2026-12-18T00:00:00Z", account=account, fmt=fmt)
