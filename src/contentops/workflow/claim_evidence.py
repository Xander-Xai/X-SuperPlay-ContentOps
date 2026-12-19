"""Bind a graphic project's factual claims to frozen, quoted source files.

The video line already proves a claim by pointing at a file whose bytes are
hashed and a quote that occurs verbatim in that file. The standalone graphic
line had only an URL list and an evidence pack, so a mother copy could cite a
page without ever freezing what it read. This module connects the existing
:class:`~contentops.evidence.SourceArtifact` and
:class:`~contentops.evidence.ClaimLedger` contracts to a graphic project.

It adds no new evidence primitives and no new approval system:

    claims/source-refs.json   {"schema":"contentops.source-refs/v1","sources":[...]}
    claims/claim-ledger.json  {"schema":"contentops.claim-ledger/v1","claims":[...]}
    claims/sources/*.txt      verbatim source excerpts, project-relative

``build_artifacts`` hashes the source files and refuses paths outside the
project; ``ClaimLedger.verify`` checks every quote actually occurs in its
source and that only evidence-capable permissions are cited. A missing quote,
a changed source byte or a ``NONE`` permission is an invalid claim set, never a
warning. This module only reads and verifies; a named human still signs the
research and copy review.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List

from contentops.evidence import (
    ClaimLedger,
    ClaimLedgerError,
    SourceArtifactError,
    build_artifacts,
)

SCHEMA = "contentops.graphic-claim-evidence/v1"
SOURCE_REFS_SCHEMA = "contentops.source-refs/v1"
LEDGER_SCHEMA = "contentops.claim-ledger/v1"
CLAIMS_DIR = Path("claims")
SOURCE_REFS = CLAIMS_DIR / "source-refs.json"
LEDGER = CLAIMS_DIR / "claim-ledger.json"
SOURCES_DIR = CLAIMS_DIR / "sources"
MAX_BYTES = 1_000_000
MAX_SOURCES = 100
MAX_CLAIMS = 200


def _digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _read_json(path: Path, label: str) -> Any:
    if path.is_symlink():
        raise ValueError(f"{label} may not be a symlink")
    if path.stat().st_size > MAX_BYTES:
        raise ValueError(f"{label} is too large")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{label} is not readable JSON: {exc}") from None


def _write_once(path: Path, payload: str) -> None:
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(payload)


def _slug(value: Any, label: str) -> str:
    text = str(value or "").strip()
    if not text or len(text) > 80 or any(ch in text for ch in "/\\"):
        raise ValueError(f"{label} must be a short identifier")
    return text


def initialize(project: Path) -> Dict[str, Any]:
    """Create fail-closed claim templates without overwriting existing work.

    One source file is scaffolded per ``00_brief/evidence-pack.json`` item so a
    person can paste the verbatim public text. Permissions start at ``NONE``,
    which is material but cannot back a claim, and the ledger starts empty:
    neither file can pass the gate until the author does real work.
    """
    project = Path(project).resolve()
    if not project.is_dir():
        raise ValueError("project directory is missing")
    created: List[str] = []
    refs_path = project / SOURCE_REFS
    ledger_path = project / LEDGER
    pack_path = project / "00_brief" / "evidence-pack.json"
    items: List[Dict[str, Any]] = []
    if pack_path.is_file() and not pack_path.is_symlink():
        try:
            pack = json.loads(pack_path.read_text(encoding="utf-8"))
            items = [item for item in (pack.get("items") or []) if isinstance(item, dict)]
        except (OSError, ValueError):
            items = []
        items = items[:MAX_SOURCES]

    if not refs_path.exists():
        sources = []
        for index, item in enumerate(items, start=1):
            ident = f"S{index}"
            relative = (SOURCES_DIR / f"s{index}.txt").as_posix()
            title = str(item.get("title") or "").strip() or str(item.get("url") or "").strip()
            url = str(item.get("url") or "").strip()
            sources.append({"id": ident, "type": "public_source", "title": title,
                            "path": relative, "permission": "NONE",
                            "source_url": url,
                            "notes": f"Paste verbatim text from {url}; set permission only when rights are clear"})
            target = project / relative
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("x", encoding="utf-8", newline="\n") as handle:
                    handle.write(f"# source: {url}\n# Paste verbatim source text below; quotes must match exactly.\n\n")
                created.append(relative)
        _write_once(refs_path, json.dumps({"schema": SOURCE_REFS_SCHEMA, "sources": sources},
                                          ensure_ascii=False, indent=2) + "\n")
        created.append(SOURCE_REFS.as_posix())
    if not ledger_path.exists():
        _write_once(ledger_path, json.dumps({"schema": LEDGER_SCHEMA, "claims": []},
                                            ensure_ascii=False, indent=2) + "\n")
        created.append(LEDGER.as_posix())
    return {"schema": SCHEMA, "state": "INITIALIZED", "project": project.name,
            "created": created, "source_template_count": len(items),
            "production_ready": False, "publish_authorized": False}


def check(project: Path) -> Dict[str, Any]:
    """Verify the claim evidence. Never raises for ordinary missing/invalid data."""
    project = Path(project).resolve()
    refs_path, ledger_path = project / SOURCE_REFS, project / LEDGER
    has_refs, has_ledger = refs_path.is_file(), ledger_path.is_file()
    if not has_refs and not has_ledger:
        return {"schema": SCHEMA, "state": "NOT_PROVIDED", "ok": False,
                "detail": "no claims/source-refs.json or claims/claim-ledger.json",
                "claims": 0, "artifacts": 0, "problems": [],
                "production_ready": False, "publish_authorized": False}
    missing = [relative.as_posix() for relative, present in
               ((SOURCE_REFS, has_refs), (LEDGER, has_ledger)) if not present]
    if missing:
        return {"schema": SCHEMA, "state": "INCOMPLETE", "ok": False,
                "detail": "missing: " + ", ".join(missing), "claims": 0,
                "artifacts": 0, "problems": [], "production_ready": False,
                "publish_authorized": False}

    problems: List[str] = []
    try:
        refs_doc = _read_json(refs_path, SOURCE_REFS.as_posix())
    except ValueError as exc:
        refs_doc = None
        problems.append(str(exc))
    try:
        ledger_doc = _read_json(ledger_path, LEDGER.as_posix())
    except ValueError as exc:
        ledger_doc = None
        problems.append(str(exc))

    artifacts: Dict[str, Any] = {}
    if refs_doc is not None:
        if not isinstance(refs_doc, dict) or refs_doc.get("schema") != SOURCE_REFS_SCHEMA:
            problems.append(f"source-refs.json schema must be {SOURCE_REFS_SCHEMA}")
        else:
            refs = refs_doc.get("sources")
            if not isinstance(refs, list) or not refs or len(refs) > MAX_SOURCES:
                problems.append("source-refs.json needs 1..{} sources".format(MAX_SOURCES))
            else:
                try:
                    artifacts = build_artifacts(refs, repo_root=project)
                except (SourceArtifactError, OSError, ValueError, TypeError) as exc:
                    problems.append(f"source artifacts invalid: {exc}")

    ledger = None
    if ledger_doc is not None:
        if not isinstance(ledger_doc, dict) or ledger_doc.get("schema") != LEDGER_SCHEMA:
            problems.append(f"claim-ledger.json schema must be {LEDGER_SCHEMA}")
        else:
            try:
                ledger = ClaimLedger.from_payload(ledger_doc)
            except ClaimLedgerError as exc:
                problems.append(f"claim ledger invalid: {exc}")
            if ledger is not None:
                if not ledger.claims:
                    problems.append("claim ledger has no claims")
                elif len(ledger.claims) > MAX_CLAIMS:
                    problems.append(f"claim ledger has more than {MAX_CLAIMS} claims")

    if ledger is not None and artifacts:
        problems.extend(ledger.verify(artifacts, project))
        for claim in ledger.claims:
            if not claim.quotes:
                problems.append(f"{claim.id}: every claim needs at least one verbatim quote")

    ok = not problems and bool(artifacts) and ledger is not None and bool(ledger.claims)
    return {
        "schema": SCHEMA, "state": "VERIFIED" if ok else "INVALID", "ok": ok,
        "detail": "claims verified against frozen source bytes" if ok else "; ".join(problems[:5]),
        "claims": len(ledger.claims) if ledger is not None else 0,
        "artifacts": len(artifacts),
        "artifact_ids": sorted(artifacts),
        "ledger_sha256": _digest(ledger_path.read_bytes()) if ledger_path.is_file() else None,
        "source_refs_sha256": _digest(refs_path.read_bytes()) if refs_path.is_file() else None,
        "problems": problems, "production_ready": False, "publish_authorized": False,
    }


def _source_file(project: Path, relative: Any):
    text = str(relative or "").strip().replace("\\", "/")
    if not text or text.startswith("/") or ".." in text.split("/"):
        return None
    path = (project / text).resolve()
    try:
        path.relative_to(project.resolve())
    except ValueError:
        return None
    return path


def pin(project: Path) -> Dict[str, Any]:
    """Freeze the current bytes of each claim source into source-refs.json.

    Pinning is a local operator action, not a fact check or approval. It records
    the SHA-256/byte count so a later local snapshot change is detectable by
    ``recheck`` and by ``ClaimLedger.verify``.
    """
    project = Path(project).resolve()
    refs_path = project / SOURCE_REFS
    refs_doc = _read_json(refs_path, SOURCE_REFS.as_posix())
    if not isinstance(refs_doc, dict) or refs_doc.get("schema") != SOURCE_REFS_SCHEMA:
        raise ValueError(f"source-refs.json schema must be {SOURCE_REFS_SCHEMA}")
    sources = refs_doc.get("sources")
    if not isinstance(sources, list) or not sources or len(sources) > MAX_SOURCES:
        raise ValueError(f"source-refs.json needs 1..{MAX_SOURCES} sources")
    pinned = []
    for raw in sources:
        if not isinstance(raw, dict):
            raise ValueError("each source ref must be an object")
        path = _source_file(project, raw.get("path"))
        if path is None or not path.is_file() or path.is_symlink():
            raise ValueError(f"{raw.get('id')}: source file is missing or unsafe")
        raw = dict(raw)
        raw["sha256"] = _digest(path.read_bytes())
        raw["bytes"] = path.stat().st_size
        pinned.append(raw)
    refs_doc["sources"] = pinned
    temp = refs_path.with_name(".source-refs.tmp")
    with temp.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(refs_doc, ensure_ascii=False, indent=2) + "\n")
    try:
        temp.replace(refs_path)
    finally:
        temp.unlink(missing_ok=True)
    return {"schema": SCHEMA, "state": "PINNED", "sources": len(pinned),
            "source_refs_sha256": _digest(refs_path.read_bytes()),
            "network_used": False, "production_ready": False,
            "publish_authorized": False}


def recheck(project: Path) -> Dict[str, Any]:
    """Low-cost local recheck of pinned source snapshots; never fetches URLs."""
    project = Path(project).resolve()
    refs_path = project / SOURCE_REFS
    if not refs_path.is_file():
        return {"schema": SCHEMA, "state": "NOT_PROVIDED", "ok": False,
                "detail": "claims/source-refs.json is missing", "sources": [],
                "network_used": False, "auto_monitor": False,
                "production_ready": False, "publish_authorized": False}
    refs_doc = _read_json(refs_path, SOURCE_REFS.as_posix())
    if not isinstance(refs_doc, dict) or refs_doc.get("schema") != SOURCE_REFS_SCHEMA:
        raise ValueError(f"source-refs.json schema must be {SOURCE_REFS_SCHEMA}")
    items = refs_doc.get("sources")
    if not isinstance(items, list) or not items:
        raise ValueError("source-refs.json has no sources")
    results = []
    counts = {"UNCHANGED": 0, "CHANGED": 0, "UNPINNED": 0, "MISSING": 0, "INVALID": 0}
    for raw in items:
        if not isinstance(raw, dict):
            results.append({"id": None, "state": "INVALID"})
            counts["INVALID"] += 1
            continue
        path = _source_file(project, raw.get("path"))
        declared = str(raw.get("sha256") or "").strip().lower()
        if path is None or not path.is_file() or path.is_symlink():
            state, actual = "MISSING", None
        else:
            actual = _digest(path.read_bytes())
            if not declared:
                state = "UNPINNED"
            elif declared != actual:
                state = "CHANGED"
            else:
                declared_bytes = raw.get("bytes")
                if declared_bytes is not None and str(declared_bytes) != str(path.stat().st_size):
                    state = "CHANGED"
                else:
                    state = "UNCHANGED"
        counts[state] += 1
        results.append({"id": raw.get("id"), "path": raw.get("path"),
                        "source_url": raw.get("source_url"),
                        "state": state, "declared_sha256": declared or None,
                        "actual_sha256": actual})
    if counts["CHANGED"] or counts["MISSING"] or counts["INVALID"]:
        state = "CHANGED"
    elif counts["UNPINNED"]:
        state = "UNPINNED"
    else:
        state = "UNCHANGED"
    return {"schema": SCHEMA, "state": state, "ok": state == "UNCHANGED",
            "counts": counts, "sources": results,
            "note": "Local snapshot recheck only; external web pages are not polled. "
                    "Re-capture the source text, pin it, re-check claims and re-review copy.",
            "network_used": False, "auto_monitor": False,
            "production_ready": False, "publish_authorized": False}


def require(project: Path) -> Dict[str, Any]:
    report = check(project)
    if not report["ok"]:
        raise ValueError(f"CLAIM_EVIDENCE_REQUIRED: {report['state']}: {report['detail']}")
    return report
