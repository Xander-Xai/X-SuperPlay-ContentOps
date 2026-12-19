"""Local Zhihu ↔ X asset reuse: index authorized X records and record provenance.

This is a bridge, not a second X or Zhihu workflow. It reads an operator-named
local X project directory without network, login or private defaults, indexes
the existing record shapes (``posts/*.json``, ``longform/*.json``, ``assets/``
and ``sources/``), and can copy one selected record into a Zhihu project's
ignored research folder with a SHA-256 manifest. Imported X material is a
citation or adaptation input, never a verbatim Zhihu post. The reverse direction
writes a portable X topic candidate from a real Zhihu question/project; it never
mutates X records or routes a topic on X's behalf.

No file under a caller-supplied X directory is modified. No output contains an
absolute host path. Every result states ``publish_authorized: false`` and
``external_action: none``.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import urlsplit

from contentops.content_kernel.bundle import load_bundle
from contentops.content_kernel.handoff import bundle_digest
from contentops.platforms import zhihu

INDEX_SCHEMA = "contentops.zhihu-x-asset-index/v1"
IMPORT_SCHEMA = "contentops.zhihu-x-asset-import/v1"
MANIFEST_SCHEMA = "contentops.zhihu-x-asset-manifest/v1"
TOPIC_SCHEMA = "contentops.zhihu-to-x-topic/v1"
MAX_FILES = 1000
MAX_JSON_BYTES = 2_000_000
MAX_NOTE_BYTES = 1_000_000
MAX_TEXT_SCAN = 4000
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
NOTE_SUFFIXES = {".md", ".txt", ".json"}
SHORT_SCHEMAS = {"contentops.x-post/v1", "contentops.x-post/v2"}
LONGFORM_SCHEMA = "contentops.x-longform/v1"
SAFE_ID = re.compile(r"[^A-Za-z0-9._-]+")


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _relative(root: Path, path: Path) -> Optional[str]:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except (ValueError, OSError):
        return None


def _short(value: Any, label: str, limit: int, *, required: bool = False) -> str:
    text = " ".join(str(value or "").split())
    if required and not text:
        raise ValueError(f"{label} is required")
    if len(text) > limit:
        raise ValueError(f"{label} is too long")
    return text


def _json(path: Path) -> Dict[str, Any]:
    if path.is_symlink() or path.stat().st_size > MAX_JSON_BYTES:
        raise ValueError(f"unsafe or oversized JSON: {path.name}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path.name} must contain one object")
    return payload


def _strings(value: Any, out: List[str]) -> None:
    if len(out) >= 200:
        return
    if isinstance(value, str):
        out.append(value[:MAX_TEXT_SCAN])
    elif isinstance(value, list):
        for item in value[:100]:
            _strings(item, out)
    elif isinstance(value, dict):
        for item in list(value.values())[:100]:
            _strings(item, out)


def _matches(query: str, fields: Iterable[str]) -> List[str]:
    if not query:
        return []
    needle = query.casefold()
    return [name for name, value in fields if value and needle in str(value).casefold()]


def _collect(x_root: Path) -> List[Dict[str, Any]]:
    root = Path(x_root).resolve()
    if not root.is_dir():
        raise ValueError("X project directory does not exist")
    if root.is_symlink():
        raise ValueError("X project root may not be a symlink")
    entries: List[Dict[str, Any]] = []
    scanned = 0

    def budget() -> bool:
        nonlocal scanned
        scanned += 1
        return scanned <= MAX_FILES

    def add(path: Path, kind: str, asset_id: str, fields: Dict[str, Any],
            search_text: str, title: str) -> None:
        relative = _relative(root, path)
        if relative is None or not budget():
            return
        try:
            size = path.stat().st_size
            sha = _sha_file(path)
        except OSError:
            return
        entries.append({
            "asset_id": asset_id, "kind": kind, "title": title,
            "path": relative, "sha256": sha, "bytes": size, "fields": fields,
            "search_text": search_text[:MAX_TEXT_SCAN],
        })

    posts = root / "posts"
    if posts.is_dir():
        for path in sorted(posts.glob("*.json")):
            if path.is_symlink() or not budget():
                continue
            try:
                record = _json(path)
            except (OSError, ValueError, json.JSONDecodeError):
                continue
            if record.get("schema") not in SHORT_SCHEMAS:
                continue
            content_id = str(record.get("content_id") or path.stem)
            texts: List[str] = []
            _strings([record.get("theses"), record.get("post_copy"),
                      record.get("audience_job"), record.get("label")], texts)
            title = _short(record.get("topic") or content_id, "topic", 200)
            add(path, "short_post", f"short:{content_id}", {
                "content_id": content_id,
                "topic": title,
                "language": record.get("language"),
                "post_format": record.get("post_format"),
                "mode": record.get("mode"),
                "status": record.get("status"),
                "status_url": record.get("status_url"),
                "sources": list(record.get("sources") or [])[:20],
            }, " ".join([title, str(record.get("audience_job") or ""),
                         str(record.get("label") or ""), *texts]), title)

    longform = root / "longform"
    if longform.is_dir():
        for path in sorted(longform.glob("*.json")):
            if path.is_symlink() or not budget():
                continue
            try:
                record = _json(path)
            except (OSError, ValueError, json.JSONDecodeError):
                continue
            if record.get("schema") != LONGFORM_SCHEMA:
                continue
            content_id = str(record.get("content_id") or path.stem)
            texts: List[str] = []
            _strings([record.get("body"), record.get("theses")], texts)
            title = _short(record.get("title") or record.get("topic") or content_id,
                           "title", 200)
            add(path, "longform", f"longform:{content_id}", {
                "content_id": content_id,
                "topic": record.get("topic"),
                "title": record.get("title"),
                "format": record.get("format"),
                "language": record.get("language"),
                "mode": record.get("mode"),
                "status": record.get("status"),
                "status_url": record.get("status_url"),
            }, " ".join([title, str(record.get("topic") or ""),
                         str(record.get("core_judgment") or ""), *texts]), title)

    assets = root / "assets"
    if assets.is_dir():
        for path in sorted(assets.rglob("*")):
            if not path.is_file() or path.is_symlink() or path.suffix.lower() not in IMAGE_SUFFIXES:
                continue
            relative = _relative(root, path)
            if relative is None or not budget():
                continue
            add(path, "media", f"media:{relative}", {
                "media_type": "image", "filename": path.name,
            }, path.name, path.name)

    sources = root / "sources"
    if sources.is_dir():
        for path in sorted(sources.rglob("*")):
            if not path.is_file() or path.is_symlink() or path.suffix.lower() not in NOTE_SUFFIXES:
                continue
            try:
                if path.stat().st_size > MAX_NOTE_BYTES:
                    continue
                text = path.read_text(encoding="utf-8", errors="replace")[:MAX_TEXT_SCAN]
            except OSError:
                continue
            relative = _relative(root, path)
            if relative is None or not budget():
                continue
            add(path, "research_note", f"research:{relative}", {
                "note_type": path.suffix.lower().lstrip("."), "filename": path.name,
            }, text, path.name)

    return entries


def index_x_assets(x_root: Path, *, query: str = "", limit: int = 100) -> Dict[str, Any]:
    """Read-only index of existing X records under an operator-named local root."""
    if not isinstance(query, str) or len(query) > 120:
        raise ValueError("query must be bounded text")
    if not isinstance(limit, int) or not 1 <= limit <= 500:
        raise ValueError("limit must be 1..500")
    root = Path(x_root)
    if not root.is_dir():
        raise ValueError("X project directory does not exist")
    query = query.strip()
    matched = []
    for entry in _collect(root):
        fields = [("title", entry["title"]),
                  ("kind", entry["kind"]),
                  ("asset_id", entry["asset_id"]),
                  ("path", entry["path"]),
                  ("search_text", entry["search_text"])]
        hits = _matches(query, fields)
        if query and not hits:
            continue
        matched.append({
            "asset_id": entry["asset_id"], "kind": entry["kind"],
            "title": entry["title"], "path": entry["path"],
            "sha256": entry["sha256"], "bytes": entry["bytes"],
            "fields": entry["fields"], "matched_in": hits,
        })
    matched.sort(key=lambda item: (item["kind"], item["asset_id"]))
    return {
        "schema": INDEX_SCHEMA, "source": "LOCAL_OPERATOR_PATH",
        "root_label": Path(root).resolve().name, "query": query,
        "total": len(matched), "items": matched[:limit],
        "truncated": len(matched) > limit, "read_only": True,
        "network_used": False, "external_action": "none",
        "publish_authorized": False, "production_ready": False,
    }


def _write_bundle(path: Path, payload: Dict[str, Any]) -> None:
    temp = path.with_name(".bundle-x-asset.tmp")
    with temp.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def import_x_asset(project: Path, repo_root: Path, x_root: Path, asset_id: str, *,
                   confirmed: bool, owner_attested: bool) -> Dict[str, Any]:
    """Freeze one selected X record into a Zhihu project and bind it in its draft Bundle."""
    if not confirmed or not owner_attested:
        raise ValueError("explicit confirmation and owner rights attestation are required")
    project, repo_root, x_root = Path(project).resolve(), Path(repo_root).resolve(), Path(x_root).resolve()
    if not (project / "graphic-input.json").is_file():
        raise ValueError("target Zhihu project is missing graphic-input.json")
    project_rel = _relative(repo_root, project)
    if project_rel is None:
        raise ValueError("Zhihu project must live inside the repository for source binding")
    asset_id = _short(asset_id, "asset_id", 300, required=True)
    chosen = next((entry for entry in _collect(x_root) if entry["asset_id"] == asset_id), None)
    if chosen is None:
        raise ValueError("selected X asset was not found in the supplied local X project")
    source = x_root / chosen["path"]
    raw = source.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if sha != chosen["sha256"]:
        raise ValueError("X asset changed while it was being indexed; retry")
    suffix = source.suffix.lower() if source.suffix.lower() in {".json", ".md", ".txt"} else ".bin"
    safe = SAFE_ID.sub("_", asset_id)[:80]
    directory = project / "00_research" / "x-assets"
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / f"{safe}-{sha[:12]}{suffix}"
    if destination.exists():
        if destination.read_bytes() != raw:
            raise ValueError("existing imported X asset differs; reconcile manually")
    else:
        with destination.open("xb") as handle:
            handle.write(raw)
    manifest_path = directory / "manifest.json"
    manifest: Dict[str, Any] = {"schema": MANIFEST_SCHEMA, "assets": []}
    if manifest_path.is_file():
        if manifest_path.is_symlink():
            raise ValueError("X asset manifest may not be a symlink")
        loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
        if (not isinstance(loaded, dict) or loaded.get("schema") != MANIFEST_SCHEMA
                or not isinstance(loaded.get("assets"), list)):
            raise ValueError("X asset manifest is invalid")
        manifest = loaded
        existing = [item for item in manifest["assets"]
                    if isinstance(item, dict) and item.get("asset_id") == asset_id]
        if existing:
            if existing[0].get("sha256") != sha:
                raise ValueError("conflicting replay for this X asset; a newer version needs a new review")
            return {"schema": IMPORT_SCHEMA, "status": "DUPLICATE", "asset_id": asset_id,
                    "sha256": sha, "imported_path": existing[0].get("imported_path"),
                    "manifest": "00_research/x-assets/manifest.json",
                    "owner_attested": True, "copy_verbatim_forbidden": True,
                    "external_action": "none", "publish_authorized": False,
                    "production_ready": False}
    bundle_path = project / "bundle.json"
    bundle = load_bundle(bundle_path)
    if bundle.get("status") != "draft":
        raise ValueError("Bundle is no longer draft; import X material before copy review")
    imported_rel = (directory / destination.name).relative_to(project).as_posix()
    bundle_ref = f"repo://{project_rel}/{imported_rel}"
    source_block = bundle.get("source") or {}
    refs = list(source_block.get("source_refs") or [])
    permissions = list(source_block.get("permission_refs") or [])
    claims = list(source_block.get("claim_refs") or [])
    if bundle_ref not in refs:
        refs.append(bundle_ref)
        permissions.append(bundle_ref + "#citation-only")
        claim_id = f"XC-{len(claims) + 1}"
        claims.append(claim_id)
        source_block["source_refs"] = refs
        source_block["permission_refs"] = permissions
        source_block["claim_refs"] = claims
        bundle["source"] = source_block
        for treatment in (bundle.get("account_treatments") or {}).values():
            if isinstance(treatment, dict) and isinstance(treatment.get("key_claims"), list):
                if claim_id not in treatment["key_claims"]:
                    treatment["key_claims"].append(claim_id)
        _write_bundle(bundle_path, bundle)
    else:
        claim_id = None
    entry = {
        "asset_id": asset_id, "kind": chosen["kind"], "title": chosen["title"],
        "source_ref": f"x-project:{x_root.name}/{chosen['path']}",
        "imported_path": imported_rel, "bundle_ref": bundle_ref,
        "claim_id": claim_id, "sha256": sha, "bytes": len(raw),
        "imported_at": _now(), "owner_attested": True,
        "usage": "research_reference_only", "copy_verbatim_forbidden": True,
    }
    manifest["assets"].append(entry)
    temp = manifest_path.with_name(".manifest.tmp")
    with temp.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    try:
        temp.replace(manifest_path)
    finally:
        temp.unlink(missing_ok=True)
    return {"schema": IMPORT_SCHEMA, "status": "IMPORTED", "asset_id": asset_id,
            "sha256": sha, "imported_path": imported_rel, "bundle_ref": bundle_ref,
            "manifest": "00_research/x-assets/manifest.json",
            "owner_attested": True, "copy_verbatim_forbidden": True,
            "requires_adaptation": True, "external_action": "none",
            "publish_authorized": False, "production_ready": False}


def _zhihu_stamp(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("observed_at is required")
    try:
        stamp = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        if stamp.utcoffset() is None:
            raise ValueError
        stamp = stamp.astimezone(timezone.utc)
        if stamp > datetime.now(timezone.utc):
            raise ValueError
        return stamp.isoformat()
    except (ValueError, OverflowError):
        raise ValueError("observed_at must be a real non-future ISO time with an offset") from None


def _public_zhihu_url(value: str) -> str:
    parsed = zhihu.https(value)
    host = (parsed.hostname or "").lower()
    if host != "zhihu.com" and not host.endswith(".zhihu.com"):
        raise ValueError("source_url must be a public zhihu.com URL")
    if parsed.query or parsed.fragment:
        raise ValueError("use the canonical public URL without query or fragment")
    return parsed._replace(path=parsed.path.rstrip("/") or "/").geturl()


def zhihu_to_x_topic(root: Path, project: Path, *, source_url: str = "",
                     observed_at: str = "", insight: str = "") -> Dict[str, Any]:
    """Write a portable X topic candidate from a real Zhihu project/question."""
    root, project = Path(root).resolve(), Path(project).resolve()
    item_path = project / "graphic-input.json"
    if not item_path.is_file():
        raise ValueError("Zhihu project is missing graphic-input.json")
    item = json.loads(item_path.read_text(encoding="utf-8"))
    ctx = zhihu.validate_context(root, item.get("zhihu_native"))
    if ctx["format"] == "answer" and not source_url:
        url = ctx["question_url"]
    else:
        if not source_url:
            raise ValueError("article/pin need the real published public Zhihu URL")
        url = _public_zhihu_url(source_url)
    stamp = _zhihu_stamp(observed_at) if observed_at else _now()
    note = _short(insight, "insight", 500) if insight else ""
    bundle_path = project / "bundle.json"
    bundle = load_bundle(bundle_path)
    payload = {
        "schema": TOPIC_SCHEMA, "status": "CANDIDATE_FOR_X_HUMAN_ROUTING",
        "source_platform": "zhihu", "source_format": ctx["format"],
        "source_url": url, "source_project": project.name,
        "topic": _short(item.get("topic") or item.get("title"), "topic", 300, required=True),
        "thesis": _short(item.get("core_thesis") or item.get("title"), "thesis", 1000, required=True),
        "insight": note or None, "observed_at": stamp,
        "bundle_sha256": bundle_digest(bundle),
        "evidence_refs": list((bundle.get("source") or {}).get("source_refs") or []),
        "known_limitations": [
            "Requires human topic selection through the existing X entry",
            "Write original X copy; do not copy or mechanically translate the Zhihu text",
        ],
        "copy_verbatim_forbidden": True, "mechanical_translation_forbidden": True,
        "requires_human_topic_selection": True, "external_action": "none",
        "network_used": False, "publish_authorized": False, "production_ready": False,
    }
    target = project / "handoff" / "x-topic-candidate.json"
    raw = zhihu.encode(payload)
    if target.exists():
        if target.read_bytes() != raw:
            raise ValueError("an X topic candidate already exists with different content; review it first")
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as handle:
            handle.write(raw)
    return {**payload, "artifact": "handoff/x-topic-candidate.json"}
