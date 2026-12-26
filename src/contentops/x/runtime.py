"""X editorial workflow as an in-repository, manual-only adapter.

The X track is ContentOps's own code (``src/contentops/publish/`` and
``scripts/x_post.py``), not an external tree. This adapter reports whether the
local workspace is present and consistent and describes the manual operations.
It never calls the X API, reads a credential, drafts on the platform or
publishes.

A missing account, project or gate code is a named refusal. A verified
workspace still reports ``publish_mode: MANUAL_ONLY``, ``api_used: false`` and
all authority flags false.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from contentops.publish.x_account import resolve_account, Refusal

SCHEMA = "contentops.x-runtime/v1"
STATUS_SCHEMA = "contentops.x-status/v1"
PLAN_SCHEMA = "contentops.x-plan/v1"

DEFAULT_ACCOUNT = Path("config") / "accounts" / "x-superplay-english.json"
DEFAULT_PROJECT = Path("projects") / "x-growth-en"
GATE_CODE = Path("scripts") / "x_post.py"
PUBLISHER_CODE = Path("src") / "contentops" / "publish" / "publisher.py"

#: Both account contracts are real: the X editorial track uses
#: ``contentops.x-account/v1``; the shared content account DNA uses
#: ``contentops.account-dna/v2``.
ACCOUNT_SCHEMAS = ("contentops.x-account/v1", "contentops.account-dna/v2")
VERIFIED = "VERIFIED"
BLOCKED = "BLOCKED"

#: Manual operations only. None is executed here; none publishes through an API.
OPERATIONS = (
    {"name": "new", "authority": "OPERATOR",
     "command": "python scripts/x_post.py <project> --new --id <id> --topic <topic>"},
    {"name": "check", "authority": "READ_ONLY",
     "command": "python scripts/x_post.py <project> --check --id <id>"},
    {"name": "package", "authority": "OPERATOR",
     "command": "python scripts/x_post.py <project> --package --id <id>"},
    {"name": "mark_published", "authority": "OPERATOR",
     "command": "python scripts/x_post.py <project> --mark-published --id <id> --url <url>"},
    {"name": "verify_log", "authority": "READ_ONLY",
     "command": "python scripts/x_post.py <project> --verify-log"},
)


class XBlocked(Exception):
    """The X workspace cannot be used, and this is the named reason."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"[{code}] {detail}")
        self.code = code
        self.detail = detail


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _resolve(repo_root: Optional[Path], relative: Path) -> Path:
    root = Path(repo_root) if repo_root else _repo_root()
    return (root / relative).resolve()


def verify(*, repo_root: Optional[Path] = None,
           account: Optional[Path] = None,
           project: Optional[Path] = None) -> Dict[str, Any]:
    """Verify the local X workspace; never call the platform."""
    root = (Path(repo_root) if repo_root else _repo_root()).resolve()
    account_path = Path(account) if account else _resolve(root, DEFAULT_ACCOUNT)
    project_path = Path(project) if project else _resolve(root, DEFAULT_PROJECT)

    if not account_path.is_file():
        raise XBlocked("ACCOUNT_MISSING", str(account_path))
    try:
        document = json.loads(account_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise XBlocked("ACCOUNT_SCHEMA", f"{account_path}: {exc}") from None
    if not isinstance(document, dict) or document.get("schema") not in ACCOUNT_SCHEMAS:
        raise XBlocked("ACCOUNT_SCHEMA",
                       f"{account_path} must declare one of {', '.join(ACCOUNT_SCHEMAS)}")
    try:
        document = resolve_account(document, identity_only=True)
    except Refusal as exc:
        raise XBlocked(exc.code, exc.detail) from None
    slug = str(document.get("slug") or "").strip()
    if not slug:
        raise XBlocked("ACCOUNT_SCHEMA", f"{account_path} has no slug")

    if not project_path.is_dir() or not (project_path / "project.yaml").is_file():
        raise XBlocked("PROJECT_MISSING", str(project_path))

    gate = _resolve(root, GATE_CODE)
    publisher = _resolve(root, PUBLISHER_CODE)
    if not gate.is_file():
        raise XBlocked("GATE_CODE_MISSING", str(gate))
    if not publisher.is_file():
        raise XBlocked("GATE_CODE_MISSING", str(publisher))

    return {
        "schema": STATUS_SCHEMA,
        "state": VERIFIED,
        "workflow_id": "x-editorial",
        "account_slug": slug,
        "account_path": str(account_path),
        "project": str(project_path),
        "publish_mode": "MANUAL_ONLY",
        "api_used": False,
        "execution_authorized": False,
        "publish_authorized": False,
        "production_ready": False,
        "note": "offline editorial gate only; a real status URL is recorded manually after publication",
    }


def status(*, repo_root: Optional[Path] = None,
           account: Optional[Path] = None,
           project: Optional[Path] = None) -> Dict[str, Any]:
    """Verify or return a BLOCKED result; never raise for a missing workspace."""
    try:
        return verify(repo_root=repo_root, account=account, project=project)
    except XBlocked as blocked:
        return {"schema": STATUS_SCHEMA, "state": BLOCKED,
                "code": blocked.code, "detail": blocked.detail}


IDENTITY_SCHEMA = "contentops.x-account-identity/v1"
HANDLE_CONFIRMED = "CONFIRMED"


def _normalize_handle(value: Any) -> str:
    return str(value or "").strip().lstrip("@").lower()


def confirmed_handle(document: Dict[str, Any]) -> Optional[str]:
    """The real X handle only when a DNA explicitly confirms one.

    Owner confirmation and a real publication receipt are independent.
    a null or unconfirmed handle is unknown, never guessed.
    """
    publication = document.get("publication")
    if not isinstance(publication, dict):
        return None
    if not isinstance(publication.get("handle"), str):
        return None
    handle = _normalize_handle(publication["handle"])
    if publication.get("handle_status") == HANDLE_CONFIRMED and re.fullmatch(r"[a-z0-9_]{1,15}", handle):
        return publication["handle"].strip().lstrip("@")
    return None


def resolve_analysis_identity(account: str, *,
                              accounts_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Resolve one analysis identifier to one authorized slug and one real handle.

    The internal ``slug`` is the configuration/authorization key. The real X
    ``handle`` is the operational key written to ``posts.csv.account_handle``.
    The only approved association between them is a DNA record whose
    ``publication.handle_status`` is ``CONFIRMED``. Matching is exact after
    stripping ``@`` and folding case (X handles are case-insensitive); there is
    no fuzzy match, no adoption of an unregistered handle, and no write-back.

    States:
    ``RESOLVED`` — a registered slug or its confirmed handle was supplied;
    ``SLUG_WITHOUT_CONFIRMED_HANDLE`` — a registered slug whose real handle is
    not yet confirmed, so it cannot be an operational key on its own;
    ``UNKNOWN_IDENTITY`` — the input matched no slug and no confirmed handle;
    ``CONFLICTING_IDENTITY`` — unrelated DNAs confirm the same handle.
    """
    value = str(account or "").strip()
    root = _repo_root()
    directory = Path(accounts_dir) if accounts_dir else (root / "config" / "accounts")
    records: List[Dict[str, Any]] = []
    if directory.is_dir():
        for path in sorted(directory.glob("*.json")):
            try:
                document = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(document, dict) or document.get("schema") not in ACCOUNT_SCHEMAS:
                continue
            slug = str(document.get("slug") or "").strip()
            platforms = document.get("platforms")
            if document.get("schema") == "contentops.account-dna/v2":
                try:
                    document = resolve_account(document, identity_only=True)
                except Refusal:
                    continue
                if not isinstance(platforms, list):
                    platforms = []
                if "x" not in platforms:
                    platforms = [*platforms, "x"]
            if not slug or not isinstance(platforms, list) or "x" not in platforms:
                continue
            records.append({
                "path": str(path),
                "slug": slug,
                "handle": confirmed_handle(document),
                "alias_of": document.get("legacy_alias_of"),
                "platforms": platforms,
            })

    def _result(*, kind: str, state: str, slug: Optional[str], handle: Optional[str],
                platforms: List[str], source: Optional[str],
                candidates: Optional[List[str]] = None) -> Dict[str, Any]:
        return {"schema": IDENTITY_SCHEMA, "input": value, "kind": kind,
                "state": state, "slug": slug, "handle": handle,
                "platforms": platforms, "source": source,
                "candidates": candidates or []}

    def owners_for(handle: Optional[str]) -> List[Dict[str, Any]]:
        """Collapse only direct aliases within one confirmed handle group."""
        key = _normalize_handle(handle)
        matches = [r for r in records if key and _normalize_handle(r["handle"]) == key]
        primary = [r for r in matches if not r["alias_of"]]
        if len(primary) == 1 and all(
            r is primary[0] or (r["slug"] != primary[0]["slug"]
                                and r["alias_of"] == primary[0]["slug"])
            for r in matches
        ):
            return primary
        return matches

    slug_matches = [record for record in records if record["slug"] == value]
    if len(slug_matches) > 1:
        return _result(kind="slug", state="CONFLICTING_IDENTITY", slug=None, handle=None,
                       platforms=[], source=None, candidates=sorted(item["slug"] for item in slug_matches))
    if slug_matches:
        match = slug_matches[0]
        owners = [record["slug"] for record in owners_for(match["handle"])]
        if len(owners) > 1:
            return _result(kind="slug", state="CONFLICTING_IDENTITY", slug=None,
                           handle=match["handle"], platforms=[], source=None, candidates=sorted(owners))
        return _result(kind="slug",
                       state="RESOLVED" if match["handle"] else "SLUG_WITHOUT_CONFIRMED_HANDLE",
                       slug=match["slug"], handle=match["handle"], platforms=match["platforms"],
                       source=match["path"])

    wanted = _normalize_handle(value)
    handle_matches = owners_for(wanted)
    if len(handle_matches) == 1:
        match = handle_matches[0]
        return _result(kind="handle", state="RESOLVED", slug=match["slug"],
                       handle=match["handle"], platforms=match["platforms"],
                       source=match["path"])
    if len(handle_matches) > 1:
        return _result(kind="handle", state="CONFLICTING_IDENTITY", slug=None,
                       handle=wanted, platforms=[], source=None,
                       candidates=sorted(record["slug"] for record in handle_matches))
    return _result(kind="handle", state="UNKNOWN_IDENTITY", slug=None,
                   handle=wanted or None, platforms=[], source=None)


def plan(*, repo_root: Optional[Path] = None,
         account: Optional[Path] = None,
         project: Optional[Path] = None) -> Dict[str, Any]:
    """Describe the manual operations; grant nothing."""
    result = status(repo_root=repo_root, account=account, project=project)
    return {
        "schema": PLAN_SCHEMA,
        "state": result["state"],
        "workflow_id": "x-editorial",
        "account_slug": result.get("account_slug"),
        "project": result.get("project"),
        "publish_mode": "MANUAL_ONLY",
        "api_used": False,
        "operations": [dict(item) for item in OPERATIONS],
        "execution_authorized": False,
        "publish_authorized": False,
        "production_ready": False,
        "code": result.get("code"),
        "detail": result.get("detail"),
    }
