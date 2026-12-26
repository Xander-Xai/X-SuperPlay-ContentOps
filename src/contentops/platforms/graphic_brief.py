"""One delivery-brief contract and account policy for every graphic writer.

Why this module exists
----------------------
Before Round 2, each of the six draft writers read its own ``brief.json``
(Weibo read ``weibo-post.json``) with ad-hoc field checks. Account scope lived
only in the planner, ``publish_authorized: true`` was ignored by every writer,
and none of them could bind an upstream pre-copy research / copy-review
approval. This module is the single validator they all share:

* schema ``contentops.graphic-delivery-brief/v1`` (legacy ``contentops.gzh-brief/v1``
  and unschema'd legacy fixtures are accepted with an explicit warning);
* account DNA exists, authorises the platform through ``platform_roles`` and is
  inside the canonical ``allowed_accounts(platform)`` scope;
* ``publish_authorized: true`` is refused — a draft may never assert it;
* optional ``upstream`` digest binding and the upstream research + delivery
  copy-review hook used when ``00_preresearch/`` or ``00_brief/brief.json``
  exists (or ``--require-upstream-review`` is passed).

It also owns the Weibo projection between ``brief.json`` and the legacy
``weibo-post.json``. Nothing here starts a browser, calls a network or writes a
platform draft.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
import re
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator

from . import graphic_specs, platform_audit
from contentops.graphic_article_images import article_image_refs

ROOT = Path(__file__).resolve().parents[3]

_SCOPED_CACHE: ContextVar[dict[str, Any] | None] = ContextVar(
    "graphic_brief_scoped_cache", default=None
)


@contextmanager
def scoped_read_cache() -> Iterator[dict[str, Any]]:
    """Request-scoped read cache for one preflight/validation call.

    Never persists across top-level calls so any on-disk edit immediately
    triggers STALE / tamper checks on the next invocation.
    """
    existing = _SCOPED_CACHE.get()
    if existing is not None:
        yield existing
        return
    cache: dict[str, Any] = {
        "copy_text": {},
        "manifests": {},
        "dna": {},
        "writing_payload": {},
    }
    token = _SCOPED_CACHE.set(cache)
    try:
        yield cache
    finally:
        _SCOPED_CACHE.reset(token)


def _read_bytes_and_text(path: Path) -> tuple[bytes, str]:
    raw = Path(path).read_bytes()
    text = raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    return raw, text

DELIVERY_BRIEF_SCHEMA = "contentops.graphic-delivery-brief/v1"
GZH_BRIEF_SCHEMA = "contentops.gzh-brief/v1"
ACCEPTED_BRIEF_SCHEMAS = (DELIVERY_BRIEF_SCHEMA, GZH_BRIEF_SCHEMA)
LEGACY_SCHEMA_WARNING = "LEGACY_UNSCHEMA"

#: DNA role key for a platform when it differs from the platform id.
PLATFORM_ROLE_KEYS = {"wechat_article": "gzh"}
ROLE_STATUSES = frozenset({"ACTIVE", "DERIVED", "EXPERIMENT"})

#: Canonical account scope used until (and unless) ``graphic_specs`` declares
#: ``allowed_accounts(platform)``. The planner and all six writers read this.
FALLBACK_ALLOWED_ACCOUNTS: dict[str, tuple[str, ...]] = {
    "wechat_article": ("x-superplay-future-intelligence", "x-superplay-1024"),
    "zhihu": ("x-superplay-future-intelligence", "x-superplay-1024"),
    "juejin": ("x-superplay-future-intelligence", "x-superplay-1024"),
    "toutiao": ("x-superplay-future-intelligence", "x-superplay-1024"),
    "csdn": ("x-superplay-future-intelligence", "x-superplay-1024"),
    "weibo": ("x-superplay-future-intelligence", "x-superplay-1024"),
    "x": ("x-superplay-english", "x-superplay-1024", "x-superplay-future-intelligence"),
}

DELIVERY_PLATFORMS = ("wechat_article", "zhihu", "juejin", "toutiao", "csdn", "weibo")


class BriefError(ValueError):
    """A delivery brief could not be loaded; ``code`` is the stable refusal."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


class BriefBuildError(ValueError):
    """A brief builder refused an account, pillar or platform."""


@dataclass
class BriefValidation:
    """The recorded answer of the shared brief validator."""

    ok: bool
    platform: str
    account_slug: str
    schema_state: str
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "platform": self.platform,
            "account_slug": self.account_slug,
            "schema_state": self.schema_state,
            "blockers": list(self.blockers),
            "warnings": list(self.warnings),
        }


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _sha_file(path: Path) -> str | None:
    path = Path(path)
    if not path.is_file():
        return None
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def allowed_accounts(platform: str) -> tuple[str, ...]:
    """The canonical account scope for ``platform``.

    Reads ``graphic_specs.allowed_accounts`` when a later revision of the
    platform spec module provides it, otherwise the frozen map above.
    """
    try:
        helper = getattr(graphic_specs, "allowed_accounts", None)
        if callable(helper):
            values = helper(platform)
            if values:
                return tuple(str(value) for value in values)
    except (KeyError, ValueError, AttributeError, graphic_specs.SpecError):
        pass
    return FALLBACK_ALLOWED_ACCOUNTS.get(platform, ())


def load_dna(account_slug: str, root: Path | str = ROOT) -> dict[str, Any] | None:
    slug = str(account_slug).strip()
    base = Path(root).resolve()
    cache = _SCOPED_CACHE.get()
    key = (slug, base)
    if cache is not None and key in cache["dna"]:
        return cache["dna"][key]
    path = base / "config" / "accounts" / f"{slug}.json"
    doc = _read_json(path)
    if cache is not None:
        cache["dna"][key] = doc
    return doc


def _norm_cover(value: Any) -> str:
    if isinstance(value, dict):
        return str(value.get("path") or value.get("cover") or "").strip()
    return str(value or "").strip()


def _norm_images(value: Any) -> list[dict[str, str]]:
    images: list[dict[str, str]] = []
    if isinstance(value, list):
        for item in value:
            if isinstance(item, dict):
                path = str(item.get("path") or "").strip()
                if path:
                    images.append({**item, "path": path, "alt": str(item.get("alt") or "")})
            elif isinstance(item, str) and item.strip():
                images.append({"path": item.strip(), "alt": ""})
    return images


def _norm_red_team(value: Any) -> list[str]:
    return [str(item) for item in value] if isinstance(value, list) else []


def _normalize_weibo_fields(post: dict[str, Any]) -> dict[str, Any]:
    out = dict(post)
    out["platform"] = "weibo"
    out["account_slug"] = str(post.get("account_slug") or "").strip()
    out["title"] = str(post.get("title") or "").strip()
    out["content_id"] = str(post.get("content_id") or "")
    out["lead"] = str(post.get("lead") or "")
    out["feed_post"] = str(post.get("feed_post") or "")
    out["article_path"] = str(post.get("article_path") or "article.md")
    out["cover"] = _norm_cover(post.get("cover"))
    out["images"] = _norm_images(post.get("images"))
    out["red_team"] = _norm_red_team(post.get("red_team"))
    return out


def weibo_post_to_brief(post: dict[str, Any]) -> dict[str, Any]:
    """Project a legacy ``weibo-post.json`` into the delivery-brief shape."""
    out = _normalize_weibo_fields(post)
    out.setdefault("schema", DELIVERY_BRIEF_SCHEMA)
    return out


def brief_to_weibo_post(brief: dict[str, Any]) -> dict[str, Any]:
    """Project the Weibo extension of a delivery brief into ``weibo-post.json``."""
    normalized = _normalize_weibo_fields(brief)
    return {
        **{key: normalized[key]
           for key in ("content_id", "account_slug", "title", "lead", "feed_post",
                       "article_path", "cover", "images", "red_team")},
        **{key: normalized[key]
           for key in ("visual_evidence_required", "cover_evidence") if key in normalized},
    }


def _weibo_disagreement_view(value: dict[str, Any]) -> dict[str, Any]:
    post = brief_to_weibo_post(value)
    post["content_id"] = post["content_id"] or "weibo-001"
    post["publish_authorized"] = bool(value.get("publish_authorized"))
    return post


def load_delivery_brief(project_dir: Path | str, platform: str) -> dict[str, Any]:
    """Load the brief for ``platform`` from ``project_dir``.

    For Weibo, ``brief.json`` is preferred and legacy ``weibo-post.json`` is
    projected. If both exist and disagree the project input is ambiguous and is
    refused with ``AMBIGUOUS_PROJECT_INPUT``.
    """
    project = Path(project_dir)
    brief_path = project / "brief.json"
    if platform == "weibo":
        post_path = project / "weibo-post.json"
        has_brief = brief_path.is_file()
        has_post = post_path.is_file()
        if has_brief and has_post:
            brief = _read_json(brief_path)
            post = _read_json(post_path)
            if brief is None:
                raise BriefError("BRIEF_UNREADABLE", f"{brief_path.name} is not a JSON object")
            if post is None:
                raise BriefError("BRIEF_UNREADABLE", f"{post_path.name} is not a JSON object")
            if _weibo_disagreement_view(brief) != _weibo_disagreement_view(post):
                raise BriefError(
                    "AMBIGUOUS_PROJECT_INPUT",
                    "brief.json and weibo-post.json disagree; keep one source of truth",
                )
            return _normalize_weibo_fields(brief)
        if has_brief:
            brief = _read_json(brief_path)
            if brief is None:
                raise BriefError("BRIEF_UNREADABLE", f"{brief_path.name} is not a JSON object")
            return _normalize_weibo_fields(brief)
        if has_post:
            post = _read_json(post_path)
            if post is None:
                raise BriefError("BRIEF_UNREADABLE", f"{post_path.name} is not a JSON object")
            return _normalize_weibo_fields(post)
        raise BriefError("BRIEF_MISSING", f"Missing brief.json or weibo-post.json in {project}")

    if not brief_path.is_file():
        raise BriefError("BRIEF_MISSING", f"缺少 brief.json: {brief_path}")
    brief = _read_json(brief_path)
    if brief is None:
        raise BriefError("BRIEF_UNREADABLE", f"{brief_path.name} is not a JSON object")
    return brief


def load_project_article(project_dir: Path | str, brief: dict[str, Any]) -> str:
    """Read the article text named by the brief (``article.md`` by default)."""
    project = Path(project_dir)
    relative = str(brief.get("article_path") or "article.md")
    path = Path(relative) if Path(relative).is_absolute() else project / relative
    if not path.is_file():
        raise BriefError("ARTICLE_MISSING", f"缺少正文文件: {relative}")
    return path.read_text(encoding="utf-8")


def _contained(project: Path, ref: str) -> bool:
    try:
        base = project.resolve()
        candidate = Path(ref)
        resolved = candidate.resolve() if candidate.is_absolute() else (base / candidate).resolve()
        return resolved == base or base in resolved.parents
    except OSError:
        return False


def _binding_base(project: Path, binding: dict[str, Any], root: Path | str = ROOT) -> Path:
    source = binding.get("source_project")
    if not isinstance(source, str) or not source.strip():
        return project
    name = source.strip()
    if name in (".", project.name):
        return project
    candidate = Path(name)
    repo_root = Path(root).resolve()
    project_resolved = Path(project).resolve()
    in_repo = repo_root == project_resolved or repo_root in project_resolved.parents
    if candidate.is_absolute():
        tries = [candidate]
    else:
        tries = [project_resolved / candidate, project_resolved.parent / candidate, repo_root / candidate]
    # Enforce repo-root containment for real repository projects; for isolated
    # temp-dir test fixtures outside repo_root, still bound relative climbs to
    # at most three parent directories above the target.
    fallback_boundary = project_resolved.parents[min(3, len(project_resolved.parents) - 1)]
    for item in tries:
        try:
            resolved = item.resolve()
            if not resolved.is_dir():
                continue
            if candidate.is_absolute():
                if in_repo and (repo_root in resolved.parents or resolved == repo_root):
                    return resolved
                if not in_repo and (fallback_boundary in resolved.parents or resolved == fallback_boundary):
                    return resolved
                continue
            if in_repo:
                if repo_root in resolved.parents or resolved == repo_root:
                    return resolved
            elif fallback_boundary in resolved.parents or resolved == fallback_boundary:
                return resolved
        except OSError:
            continue
    return project


def resolve_research_project(
    project_dir: Path | str,
    brief: dict[str, Any] | None = None,
    *,
    research_project: Path | str | None = None,
    root: Path | str = ROOT,
) -> Path:
    """Resolve the authoritative ``00_preresearch/`` directory for a target.

    Prefers an explicit ``research_project``, then ``brief.upstream.source_project``,
    and finally ``project_dir`` itself for single-directory layouts.
    """
    project = Path(project_dir).resolve()
    if research_project:
        rp = Path(research_project)
        resolved = rp.resolve() if rp.is_absolute() else (Path(root).resolve() / rp).resolve()
        return resolved
    manifest_research = _research_project_from_daily_manifest(project, root=root)
    if manifest_research is not None:
        return manifest_research
    binding = brief.get("upstream") if isinstance(brief, dict) else None
    if isinstance(binding, dict) and binding.get("source_project"):
        return _binding_base(project, binding, root=root)
    return project


def _ancestor_daily_manifests(
    project: Path,
    root: Path | str = ROOT,
) -> list[tuple[Path, dict[str, Any]]]:
    """Walk ``project.parents`` up to ``root`` once per scoped evaluation."""
    resolved_project = Path(project).resolve()
    repo_root = Path(root).resolve()
    if resolved_project != repo_root and repo_root not in resolved_project.parents:
        return []
    cache = _SCOPED_CACHE.get()
    key = (resolved_project, repo_root)
    if cache is not None and key in cache["manifests"]:
        return cache["manifests"][key]
    found: list[tuple[Path, dict[str, Any]]] = []
    for batch_dir in resolved_project.parents:
        if batch_dir == repo_root or repo_root not in batch_dir.parents:
            break
        manifest_path = batch_dir / "daily-manifest.json"
        if not manifest_path.is_file():
            continue
        manifest = _read_json(manifest_path)
        if isinstance(manifest, dict):
            found.append((batch_dir, manifest))
    if cache is not None:
        cache["manifests"][key] = found
    return found


def _research_project_from_daily_manifest(
    project_dir: Path | str,
    *,
    root: Path | str = ROOT,
) -> Path | None:
    """Resolve the account research project named by a containing daily manifest."""
    project = Path(project_dir).resolve()
    repo_root = Path(root).resolve()
    for _batch_dir, manifest in _ancestor_daily_manifests(project, root=repo_root):
        if manifest.get("schema") != "contentops.graphic-daily/v1":
            continue
        match = None
        for target in manifest.get("targets") or []:
            if not isinstance(target, dict) or not str(target.get("project") or "").strip():
                continue
            raw_target = Path(str(target["project"]))
            resolved_target = raw_target.resolve() if raw_target.is_absolute() else (repo_root / raw_target).resolve()
            if resolved_target == project:
                match = target
                break
        if match is None:
            continue
        account = str(match.get("account") or "")
        editorial = manifest.get("editorial")
        research_ref = str(((editorial or {}).get(account) or {}).get("research_project") or "").strip()
        if not research_ref:
            return None
        research_path = Path(research_ref)
        resolved_research = research_path.resolve() if research_path.is_absolute() else (repo_root / research_path).resolve()
        if resolved_research != repo_root and repo_root not in resolved_research.parents:
            return None
        return resolved_research
    return None


def resolve_shared_master_article(
    project_dir: Path | str,
    brief: dict[str, Any] | None = None,
    *,
    root: Path | str = ROOT,
) -> Path | None:
    """Resolve the shared master article linked by a brief or daily manifest."""
    project = Path(project_dir).resolve()
    repo_root = Path(root).resolve()
    upstream = brief.get("upstream") if isinstance(brief, dict) else None
    explicit = str((upstream or {}).get("master_article") or "").strip() if isinstance(upstream, dict) else ""
    if explicit:
        raw = Path(explicit)
        candidates = [raw] if raw.is_absolute() else [repo_root / raw, project / raw]
        for candidate in candidates:
            resolved = candidate.resolve()
            if (resolved == repo_root or repo_root in resolved.parents) and resolved.is_file():
                return resolved
    for batch_dir, manifest in _ancestor_daily_manifests(project, root=repo_root):
        if manifest.get("schema") != "contentops.graphic-daily/v1":
            continue
        shared_ref = str(manifest.get("shared_assets_project") or "").strip()
        if not shared_ref:
            fallback_master = batch_dir / "shared" / "master-article.md"
            return fallback_master.resolve() if fallback_master.is_file() else None
        try:
            from contentops.workflow import shared_copy

            shared_project = shared_copy.inside(repo_root, shared_ref)
        except (ValueError, OSError):
            return None
        local_root = (repo_root / "projects" / "_local").resolve()
        try:
            if local_root not in shared_project.resolve().parents:
                return None
        except OSError:
            return None
        candidate = shared_project / "shared" / "master-article.md"
        return candidate.resolve() if candidate.is_file() else None
    return None


def shared_master_article_configured(
    project_dir: Path | str,
    brief: dict[str, Any] | None = None,
    *,
    root: Path | str = ROOT,
) -> bool:
    """Tell an absent shared master from an intentionally unconfigured one."""
    project = Path(project_dir).resolve()
    repo_root = Path(root).resolve()
    upstream = brief.get("upstream") if isinstance(brief, dict) else None
    if isinstance(upstream, dict) and str(upstream.get("master_article") or "").strip():
        return True
    for _batch_dir, manifest in _ancestor_daily_manifests(project, root=repo_root):
        if str(manifest.get("shared_assets_project") or "").strip():
            return True
    return False


def delivery_platform(doc: dict[str, Any]) -> str:
    platform = str(doc.get("platform") or "").strip()
    if str(doc.get("schema") or "").startswith(("contentops.x-post/", "contentops.x-longform/")):
        return "x"
    return platform


def delivery_copy_metadata(
    project: Path, *, platform: str = "", content_id: str = "",
) -> dict[str, Any]:
    """Load the same target that its delivery entry point consumes."""
    project = project.resolve()
    brief = _read_json(project / "brief.json") or {}
    platform = platform or delivery_platform(brief)
    if platform == "weibo" or (not brief and (project / "weibo-post.json").is_file()):
        return load_delivery_brief(project, "weibo")
    if platform in {"", "x"}:
        if content_id and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", content_id):
            raise BriefError("INVALID_CONTENT_ID", "Use the X post or article identifier")
        if content_id:
            candidates = [project / folder / f"{content_id}.json" for folder in ("posts", "longform")]
        else:
            candidates = [file for folder in ("posts", "longform")
                          for file in sorted((project / folder).glob("*.json")) if file.is_file()]
            if len(candidates) > 1:
                raise BriefError("CONTENT_ID_REQUIRED", "Select one X post or article with --id")
        for candidate in candidates:
            if not candidate.is_file():
                continue
            if not _contained(project, str(candidate)):
                raise BriefError("REF_ESCAPES_PROJECT", "X target JSON must stay within its project")
            doc = _read_json(candidate)
            if doc is None:
                raise BriefError("BRIEF_UNREADABLE", f"Invalid X record: {candidate.name}")
            return {**doc, "platform": "x"}
        if content_id and (not brief or brief.get("content_id") not in (None, "", content_id)):
            raise BriefError("TARGET_COPY_UNREADABLE", f"No X record for {content_id}")
    return brief


def delivery_copy_text(project: Path, doc: dict[str, Any]) -> str:
    """Resolve the copy body from a target record or its declared article file."""
    post = doc.get("post_copy")
    body = doc.get("body")
    if isinstance(post, dict) and isinstance(post.get("parts"), list):
        return "\n".join(str(part) for part in post["parts"])
    if isinstance(body, dict) and isinstance(body.get("sections"), list):
        from contentops.graphic import visual_evidence
        if any(isinstance(section, dict) and isinstance(section.get("paragraphs"), list)
               for section in body["sections"]):
            return ("\n\n".join(
                [visual_evidence.body_text(project, doc), str(doc.get("sources_note") or "")]
            )).strip()
        sections = [
            f"{section.get('heading') or section.get('title') or ''}\n"
            f"{section.get('body') or section.get('text') or ''}".strip()
            for section in body["sections"] if isinstance(section, dict)
        ]
        return "\n\n".join([*sections, str(doc.get("sources_note") or "")]).strip()
    if isinstance(body, dict) and isinstance(body.get("parts"), list):
        return "\n".join(str(part) for part in body["parts"])
    relative = str(doc.get("article_path") or "article.md")
    if not _contained(project, relative):
        return ""
    project_resolved = Path(project).resolve()
    cache = _SCOPED_CACHE.get()
    key = (project_resolved, relative)
    if cache is not None and key in cache["copy_text"]:
        return cache["copy_text"][key]
    candidate = project_resolved / relative
    text = candidate.read_text(encoding="utf-8", errors="replace") if candidate.is_file() else ""
    if cache is not None:
        cache["copy_text"][key] = text
    return text


def delivery_copy_audit(
    project: Path,
    doc: dict[str, Any],
    *,
    root: Path | str = ROOT,
    copy_text: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    text = copy_text if copy_text is not None else delivery_copy_text(project, doc)
    platform = delivery_platform(doc)
    reader_text = "\n\n".join(str(value) for value in (
        doc.get("lead"), doc.get("feed_post"), doc.get("digest"), doc.get("subtitle"), text,
    ) if value)
    title = str(doc.get("title") or "")
    style = platform_audit.audit_copy_style(
        reader_text, account_slug=str(doc.get("account_slug") or ""),
        copy_format="text" if platform == "x" and isinstance(doc.get("post_copy"), dict) else "article",
        root=root,
    )
    title_leaks = platform_audit.find_internal_metadata_leaks(title)["blockers"]
    style["internal_leak_blockers"] = list(dict.fromkeys([*style["internal_leak_blockers"], *title_leaks]))
    nested = doc.get("metadata") if isinstance(doc.get("metadata"), dict) else {}
    compliance = platform_audit.audit_platform_compliance(
        platform, title, reader_text, metadata={**nested, **doc},
    )
    return style, compliance


def derive_evidence_from_upstream(
    project_dir: Path | str,
    brief: dict[str, Any] | None = None,
    *,
    research_project: Path | str | None = None,
    root: Path | str = ROOT,
) -> dict[str, Any] | None:
    """Read ``00_preresearch/evidence-list.json`` from the bound upstream project.

    Returns ``None`` when no upstream evidence list exists so callers keep
    strict standalone ``EVIDENCE_MISSING`` behaviour.
    """
    base = resolve_research_project(project_dir, brief, research_project=research_project, root=root)
    ev_path = base / "00_preresearch" / "evidence-list.json"
    if not ev_path.is_file():
        return None
    doc = _read_json(ev_path)
    items = doc.get("items") if isinstance(doc, dict) else None
    if not isinstance(items, list) or not items:
        return None
    return {
        "source_project": base.name,
        "items": items,
        "refs": [str(it.get("url") or it.get("title") or "").strip() for it in items if isinstance(it, dict) and (it.get("url") or it.get("title"))],
        "sources": [
            {"id": f"S{i}", "title": str(it.get("title") or it.get("url") or f"source-{i}"), "ref": str(it.get("url") or ""), "kind": str(it.get("kind") or "primary")}
            for i, it in enumerate(items, start=1) if isinstance(it, dict)
        ],
        "claims": [
            {"id": f"C{i}", "text": str(it.get("note") or it.get("claim") or it.get("title") or "").strip(), "source": f"S{i}"}
            for i, it in enumerate(items, start=1)
            if isinstance(it, dict) and str(it.get("note") or it.get("claim") or it.get("title") or "").strip()
        ],
    }


def _binding_copy_fingerprint(base: Path) -> str:
    """Fingerprint the copy bytes the upstream project actually carries.

    Works for a routed/graphic project (``02_draft/draft.md`` or ``draft.md``
    plus ``graphic-input.json``) and for a video project (``script/``), without
    depending on delivery-only ``article.md`` so writing the projected brief
    beside the upstream files cannot make the binding stale by itself.
    """
    parts: list[bytes] = []
    for relative in (Path("draft.md"), Path("02_draft") / "draft.md",
                     Path("graphic-input.json")):
        source = base / relative
        if source.is_file():
            parts.append(b"upstream\0" + relative.as_posix().encode("utf-8")
                         + b"\0" + source.read_bytes())
    if parts:
        return hashlib.sha256(b"\n".join(parts)).hexdigest()
    if (base / "script").is_dir():
        from contentops.workflow import copy_review
        return copy_review.copy_fingerprint(base)
    return hashlib.sha256(b"").hexdigest()


def upstream_binding_blockers(
    project_dir: Path | str,
    brief: dict[str, Any],
    *,
    root: Path | str = ROOT,
    precomputed_research_sha: dict[Path, str | None] | None = None,
) -> list[str]:
    """Recompute the optional ``upstream`` digest block; mismatch is STALE."""
    binding = brief.get("upstream") if isinstance(brief, dict) else None
    if not isinstance(binding, dict) or not binding:
        return []
    base = _binding_base(Path(project_dir), binding, root=root)
    base_resolved = base.resolve()
    blockers: list[str] = []

    def _actual(field_name: str) -> str | None:
        if field_name == "route_brief_sha256":
            return _sha_file(base / "00_brief" / "brief.json")
        if field_name == "research_receipt_sha256":
            return _sha_file(base / "receipts" / "precopy-research.json")
        if field_name == "research_artifacts_sha256":
            if precomputed_research_sha and base_resolved in precomputed_research_sha:
                return precomputed_research_sha[base_resolved]
            from contentops.workflow import preresearch

            return preresearch.fingerprint(base)
        if field_name == "copy_review_sha256":
            return (
                _sha_file(base / "receipts" / "script-review.json")
                or _sha_file(base / "receipts" / "delivery-copy-review.json")
            )
        if field_name == "copy_sha256":
            return _binding_copy_fingerprint(base)
        return None

    for field_name in (
        "route_brief_sha256",
        "research_receipt_sha256",
        "research_artifacts_sha256",
        "copy_review_sha256",
        "copy_sha256",
    ):
        if field_name in binding and binding.get(field_name) is not None:
            if binding.get(field_name) != _actual(field_name):
                blockers.append(f"UPSTREAM_BINDING_STALE:{field_name}")
    return blockers


def image_review_evidence(
    project_dir: Path | str,
    brief: dict[str, Any] | None = None,
    *,
    root: Path | str = ROOT,
    copy_text: str | None = None,
    extra_refs: Iterable[str] = (),
    actual_cover: Path | None = None,
) -> dict[str, Any]:
    """Enforce the current visual evidence contract or retain historic review semantics."""
    from contentops.graphic import image_router

    project = Path(project_dir).resolve()
    doc = brief if isinstance(brief, dict) else (
        _read_json(project / "brief.json") or _read_json(project / "weibo-post.json") or {}
    )
    if not doc:
        posts = sorted((project / "posts").glob("*.json")) if (project / "posts").is_dir() else []
        if len(posts) == 1:
            doc = _read_json(posts[0]) or {}
    if not doc:
        doc = _read_json(project / "receipts" / "graphic-package.json") or {}
    from contentops.graphic import visual_evidence
    if visual_evidence.required(doc):
        derived = derive_evidence_from_upstream(project, doc, root=root) or {}
        sources = {row["id"]: row["ref"] for row in derived.get("sources") or []}
        proof_sources = {row["id"]: sources.get(row["source"]) for row in derived.get("claims") or []}
        return visual_evidence.check(
            project, doc, root=root, proof_sources=proof_sources, actual_cover=actual_cover,
        )
    evidence: list[dict[str, Any]] = []
    seen: set[Path] = set()
    refs = [*delivery_image_refs(project, doc, copy_text=copy_text), *extra_refs]
    for ref in refs:
        if ref.startswith(("http://", "https://", "data:", "#")):
            continue
        raw = Path(ref)
        candidate = raw if raw.is_absolute() else project / raw
        try:
            image = candidate.resolve()
            if project not in image.parents or image in seen:
                continue
            seen.add(image)
        except OSError:
            continue
        state = image_router.visual_review_state(image)
        if state is not None:
            evidence.append({"path": image.relative_to(project).as_posix(), **state})
    blockers = [
        f"IMAGE_VISUAL_REVIEW_REQUIRED:{item['path']}:{item.get('status') or 'BLOCKED'}"
        for item in evidence if item.get("ok") is not True
    ]
    return {
        "status": "BLOCKED" if blockers else "APPROVED" if evidence else "NOT_APPLICABLE",
        "ok": not blockers,
        "images": evidence,
        "blockers": blockers,
    }


def delivery_image_refs(
    project: Path,
    doc: dict[str, Any],
    *,
    copy_text: str | None = None,
) -> list[str]:
    """Collect declared and inline visual inputs in every delivery layout."""
    cover = [_norm_cover(doc.get(field)) for field in ("cover_art", "cover", "cover_path")]
    media = doc.get("media") if isinstance(doc.get("media"), list) else []
    if not any(cover) and not any(isinstance(item, dict) and item.get("role") == "cover" for item in media):
        cover.extend(ref for ref in ("assets/cover-235.png", "assets/cover-16x9.png", "assets/cover-169.png")
                     if (project / ref).is_file())
    refs = [*cover, _norm_cover(doc.get("image"))]
    refs.extend(item["path"] for item in _norm_images(doc.get("images")))
    refs.extend(item["path"] for item in _norm_images(media))
    text = copy_text if copy_text is not None else delivery_copy_text(project, doc)
    refs.extend(article_image_refs(text))
    return list(dict.fromkeys(ref for ref in refs if ref))


def validate_delivery_brief(
    brief: dict[str, Any],
    platform: str,
    project_dir: Path | str | None = None,
    root: Path | str = ROOT,
    *,
    check_writing_context: bool = True,
    precomputed_copy_text: str | None = None,
    precomputed_image_evidence: dict[str, Any] | None = None,
    precomputed_writing_context: dict[str, Any] | None = None,
    precomputed_style_audit: dict[str, Any] | None = None,
    precomputed_compliance: dict[str, Any] | None = None,
    precomputed_parity: dict[str, Any] | None = None,
    precomputed_master_missing: bool | None = None,
    precomputed_upstream_blockers: list[str] | None = None,
) -> BriefValidation:
    """Validate one delivery brief against schema, DNA, account scope and refs."""
    with scoped_read_cache():
        blockers: list[str] = []
        warnings: list[str] = []

        if not isinstance(brief, dict):
            return BriefValidation(False, platform, "", "UNREADABLE",
                                   ["BRIEF_UNREADABLE"], warnings)

        schema = brief.get("schema")
        if schema in ACCEPTED_BRIEF_SCHEMAS:
            schema_state = "VALID"
        elif schema in (None, ""):
            schema_state = "LEGACY_UNSCHEMA"
            warnings.append(LEGACY_SCHEMA_WARNING)
        else:
            schema_state = "UNSUPPORTED"
            blockers.append(f"BRIEF_SCHEMA_UNSUPPORTED:{schema}")

        declared_platform = str(brief.get("platform") or "").strip()
        if declared_platform and declared_platform != platform:
            blockers.append(f"PLATFORM_MISMATCH:expected={platform},got={declared_platform}")

        slug = str(brief.get("account_slug") or "").strip()
        if not slug:
            blockers.append("ACCOUNT_REQUIRED")
        else:
            allowed = allowed_accounts(platform)
            if allowed and slug not in allowed:
                blockers.append(
                    f"ACCOUNT_NOT_ALLOWED:{platform}:{slug}:allowed={','.join(allowed)}")
            dna = load_dna(slug, root)
            if dna is None:
                blockers.append(f"ACCOUNT_DNA_MISSING:{slug}")
            else:
                roles = dna.get("platform_roles") if isinstance(dna.get("platform_roles"), dict) else {}
                role = roles.get(PLATFORM_ROLE_KEYS.get(platform, platform))
                authorised = (
                    isinstance(role, dict)
                    and isinstance(role.get("role"), str) and bool(role["role"].strip())
                    and role.get("status") in ROLE_STATUSES
                )
                if not authorised:
                    blockers.append(f"PLATFORM_NOT_AUTHORIZED:{platform}:{slug}")
                pillars = [
                    str(item.get("name")).strip()
                    for item in (dna.get("content_pillars") or [])
                    if isinstance(item, dict) and str(item.get("name") or "").strip()
                ]
                pillar = str(brief.get("pillar") or "").strip()
                if pillar and pillars and pillar not in pillars:
                    if schema_state == "VALID":
                        blockers.append(f"PILLAR_NOT_IN_DNA:{pillar}")
                    else:
                        warnings.append(f"PILLAR_NOT_IN_DNA:{pillar}")

        if brief.get("publish_authorized"):
            blockers.append(
                "PUBLISH_AUTHORIZED_CLAIM_REFUSED:草稿/简报无权声明 publish_authorized")

        if not str(brief.get("title") or "").strip():
            blockers.append("TITLE_MISSING")

        if project_dir is not None:
            project = Path(project_dir)
            refs: list[tuple[str, str]] = []
            if brief.get("article_path"):
                refs.append(("article_path", str(brief["article_path"])))
            cover = brief.get("cover")
            cover_ref = _norm_cover(cover)
            if cover_ref:
                refs.append(("cover", cover_ref))
            if brief.get("cover_art"):
                refs.append(("cover_art", str(brief["cover_art"])))
            for index, item in enumerate(brief.get("images") or []):
                if isinstance(item, dict) and item.get("path"):
                    refs.append((f"images[{index}].path", str(item["path"])))
            for field_name, ref in refs:
                if not _contained(project, ref):
                    blockers.append(f"REF_ESCAPES_PROJECT:{field_name}:{ref}")

            audit_doc = {**brief, "platform": platform}
            delivery_text = (
                precomputed_copy_text
                if precomputed_copy_text is not None
                else delivery_copy_text(project, audit_doc)
            )

            declared_images = [
                str(item.get("path") or "") for item in brief.get("images") or []
                if isinstance(item, dict) and str(item.get("path") or "").strip()
            ]
            has_inline_json_body = (
                (isinstance(brief.get("post_copy"), dict) and isinstance(brief["post_copy"].get("parts"), list))
                or (isinstance(brief.get("body"), dict) and (
                    isinstance(brief["body"].get("sections"), list)
                    or isinstance(brief["body"].get("parts"), list)
                ))
            )
            article_rel = str(brief.get("article_path") or "article.md")
            if not has_inline_json_body:
                article_text = delivery_text
            else:
                article_candidate = (project / article_rel).resolve()
                article_text = (
                    article_candidate.read_text(encoding="utf-8", errors="replace")
                    if article_candidate.is_file() and project.resolve() in article_candidate.parents
                    else ""
                )
            if article_text:
                declared_images.extend(article_image_refs(article_text))
            for image_ref in declared_images:
                cleaned = image_ref.strip()
                if not cleaned or cleaned.startswith(("http://", "https://", "//", "data:", "#")):
                    continue
                if not _contained(project, cleaned):
                    blockers.append(f"REF_ESCAPES_PROJECT:image:{cleaned}")

            is_x_article = (
                platform == "x"
                and (
                    str(brief.get("format") or "").strip().lower() == "article"
                    or (project / article_rel).is_file()
                )
            )
            if delivery_text.strip() and not is_x_article:
                shape = graphic_specs.shape(
                    platform, str(brief.get("title") or ""), delivery_text,
                    use_pack_projection=False,
                )
                blockers.extend(shape.get("blockers") or [])
                warnings.extend(shape.get("warnings") or [])
            if isinstance(brief.get("upstream"), dict) and brief["upstream"]:
                if precomputed_upstream_blockers is not None:
                    blockers.extend(precomputed_upstream_blockers)
                else:
                    blockers.extend(upstream_binding_blockers(project, brief, root=root))

            image_review = (
                precomputed_image_evidence
                if precomputed_image_evidence is not None
                else image_review_evidence(project, brief, root=root, copy_text=delivery_text)
            )
            blockers.extend(image_review["blockers"])
            if check_writing_context:
                if precomputed_writing_context is not None:
                    writing_context = precomputed_writing_context
                else:
                    writing_doc = dict(brief)
                    writing_doc.setdefault("platform", platform)
                    writing_context = writing_context_state(
                        project, writing_doc, root=root,
                    )
                blockers.extend(writing_context.get("blockers") or [])

            if precomputed_style_audit is not None and precomputed_compliance is not None:
                style_audit, compliance = precomputed_style_audit, precomputed_compliance
            else:
                style_audit, compliance = delivery_copy_audit(
                    project, audit_doc, root=root, copy_text=delivery_text,
                )
            blockers.extend(str(leak) for leak in style_audit.get("internal_leak_blockers") or [])
            blockers.extend(compliance["blockers"])

            if precomputed_parity is not None:
                if precomputed_master_missing:
                    blockers.append("SHARED_MASTER_ARTICLE_MISSING")
                if not precomputed_parity.get("ok") and precomputed_parity.get("state") == "CHECKED":
                    blockers.append(
                        f"REFERENCE_LINKS_MISSING:{len(precomputed_parity.get('missing_urls') or [])}"
                    )
            else:
                master_article = resolve_shared_master_article(project, brief, root=root)
                master_configured = shared_master_article_configured(project, brief, root=root)
                if master_configured and master_article is None:
                    blockers.append("SHARED_MASTER_ARTICLE_MISSING")
                if master_article is not None and platform != "x" and delivery_text:
                    parity = platform_audit.audit_reference_link_parity(
                        master_article.read_text(encoding="utf-8", errors="replace"), delivery_text
                    )
                    parity["state"] = "CHECKED"
                    if not parity.get("ok"):
                        blockers.append(
                            f"REFERENCE_LINKS_MISSING:{len(parity.get('missing_urls') or [])}"
                        )

        blockers = list(dict.fromkeys(blockers))
        warnings = list(dict.fromkeys(warnings))
        return BriefValidation(
            ok=not blockers,
            platform=platform,
            account_slug=slug,
            schema_state=schema_state,
            blockers=blockers,
            warnings=warnings,
        )


def upstream_enabled(
    project_dir: Path | str,
    brief: dict[str, Any] | None = None,
    *,
    root: Path | str = ROOT,
) -> bool:
    project = Path(project_dir)
    doc = brief if isinstance(brief, dict) else delivery_copy_metadata(project)
    if isinstance(doc, dict):
        if doc.get("upstream_review_required") is True:
            return True
        if doc.get("creator_grill_required") is True:
            return True
        gates = doc.get("required_gates")
        if isinstance(gates, list) and any(gate in gates for gate in ("upstream_review", "creator_grill")):
            return True
        if doc.get("schema") == DELIVERY_BRIEF_SCHEMA:
            return True
    binding = doc.get("upstream") if isinstance(doc, dict) else None
    if isinstance(binding, dict) and bool(str(binding.get("source_project") or "").strip()):
        return True
    return (project / "00_preresearch").is_dir() or _research_project_from_daily_manifest(project, root=root) is not None


def requires_creator_grill(
    project_dir: Path | str,
    brief: dict[str, Any] | None = None,
    *,
    root: Path | str = ROOT,
) -> bool:
    """Enable the companion gate for explicitly versioned/new workflows.

    Existing signed projects keep their prior delivery eligibility. New brief
    and daily-manifest generators mark the requirement explicitly; an already
    present grill is also validated so edits cannot silently stale it.
    """
    project = Path(project_dir).resolve()
    doc = brief if isinstance(brief, dict) else _read_json(project / "brief.json")
    if isinstance(doc, dict):
        if doc.get("creator_grill_required") is True:
            return True
        required = doc.get("required_gates")
        if isinstance(required, list) and "creator_grill" in required:
            return True
    handoff = _read_json(project / "receipts" / "bundle-handoff-graphic_text.json")
    if isinstance(handoff, dict) and (
        handoff.get("creator_grill_required") is True
        or "creator_grill" in (handoff.get("required_gates") or [])
    ):
        return True
    for _ancestor, manifest in _ancestor_daily_manifests(project, root=root):
        required = manifest.get("required_gates")
        if isinstance(required, list) and "creator_grill" in required:
            return True
    from contentops.workflow import creator_grill

    return ((project / creator_grill.GRILL_FILE).is_file()
            or (project / creator_grill.RECEIPT).is_file())


def upstream_review_state(
    project_dir: Path | str,
    brief: dict[str, Any] | None = None,
    *,
    require: bool = False,
    research_project: Path | str | None = None,
    root: Path | str = ROOT,
    precomputed_copy_text: str | None = None,
    precomputed_image_evidence: dict[str, Any] | None = None,
    precomputed_writing_context: dict[str, Any] | None = None,
    precomputed_style_audit: dict[str, Any] | None = None,
    precomputed_compliance: dict[str, Any] | None = None,
    precomputed_parity: dict[str, Any] | None = None,
    precomputed_master_missing: bool | None = None,
    precomputed_upstream_blockers: list[str] | None = None,
) -> dict[str, Any]:
    """Evaluate the upstream research + delivery copy-review hook.

    Current delivery briefs, required gates, upstream bindings, local research,
    and matched daily targets enable review. Callers can require it explicitly.
    A standalone legacy layout without any of those signals keeps its previous
    ``NOT_CONFIGURED`` state.
    Enabled => research in the resolved ``research_project`` must be current and
    approved, the delivery copy review (local or batch-level) must be current and
    approved, and any ``upstream`` digest block must still match.
    """
    with scoped_read_cache():
        project = Path(project_dir)
        doc = brief if isinstance(brief, dict) else delivery_copy_metadata(project)
        auto = upstream_enabled(project, doc, root=root) or bool(research_project)
        if not require and not auto:
            return {
                "status": "NOT_CONFIGURED",
                "state": "NOT_CONFIGURED",
                "upstream_gate": "NOT_CONFIGURED",
                "ok": True,
                "required": False,
                "auto_enabled": False,
                "blockers": [],
                "warnings": [],
                "research": None,
                "creator_grill": None,
                "copy_review": None,
            }

        from contentops.workflow import copy_review, creator_grill, preresearch

        research_base = resolve_research_project(
            project, doc, research_project=research_project, root=root)
        blockers: list[str] = []
        try:
            research = preresearch.check(research_base)
        except Exception as exc:  # noqa: BLE001 - a broken research gate blocks
            research = {"ok": False, "state": "UNREADABLE", "detail": str(exc)}
        if not research.get("ok"):
            state = str(research.get("state") or "UNKNOWN")
            code = ("PRECOPY_RESEARCH_STALE" if state == "STALE"
                    else f"PRECOPY_RESEARCH_REQUIRED:{state}")
            blockers.append(code)

        research_sha = research.get("artifacts_sha256")
        grill = None
        if requires_creator_grill(project, doc, root=root):
            try:
                grill = creator_grill.check_creator_grill(
                    research_base,
                    research_project=research_base,
                    research_sha256=research_sha,
                )
            except Exception as exc:  # noqa: BLE001 - a broken human-signature gate blocks
                grill = {"ok": False, "status": "UNREADABLE", "blockers": [str(exc)]}
            if not grill.get("ok"):
                blockers.append(f"CREATOR_GRILL_REQUIRED:{str(grill.get('status') or 'BLOCKED')}")

        try:
            copy_status = copy_review.delivery_review_status(
                project, brief=doc, research_sha256=research_sha, root=root,
            )
        except Exception as exc:  # noqa: BLE001
            copy_status = {"schema": "contentops.copy-gate/v1", "ok": False,
                           "state": "UNREADABLE", "detail": str(exc)}
        if not copy_status.get("ok"):
            state = str(copy_status.get("state") or "NOT_REVIEWED")
            code = {
                "NOT_REVIEWED": "COPY_REVIEW_REQUIRED",
                "STALE": "COPY_REVIEW_STALE",
                "CHANGES_REQUESTED": "COPY_REVIEW_CHANGES_REQUESTED",
                "INVALID_RECORD": "COPY_REVIEW_INVALID",
            }.get(state, f"COPY_REVIEW_REQUIRED:{state}")
            blockers.append(code)

        if precomputed_upstream_blockers is not None:
            blockers.extend(precomputed_upstream_blockers)
        else:
            blockers.extend(
                upstream_binding_blockers(
                    project,
                    doc,
                    root=root,
                    precomputed_research_sha={research_base.resolve(): research_sha},
                )
            )

        copy_text = (
            precomputed_copy_text
            if precomputed_copy_text is not None
            else delivery_copy_text(project, doc)
        )
        if precomputed_style_audit is not None and precomputed_compliance is not None:
            style_audit, compliance = precomputed_style_audit, precomputed_compliance
        else:
            style_audit, compliance = delivery_copy_audit(
                project, doc, root=root, copy_text=copy_text,
            )
        blockers.extend(str(leak) for leak in style_audit.get("internal_leak_blockers") or [])
        blockers.extend(compliance["blockers"])

        if precomputed_parity is not None:
            parity = precomputed_parity
            if precomputed_master_missing:
                blockers.append("SHARED_MASTER_ARTICLE_MISSING")
            if not parity.get("ok") and parity.get("state") == "CHECKED":
                blockers.append(
                    f"REFERENCE_LINKS_MISSING:{len(parity.get('missing_urls') or [])}"
                )
        else:
            master_article = resolve_shared_master_article(project, doc, root=root)
            master_configured = shared_master_article_configured(project, doc, root=root)
            parity = {"state": "NOT_CONFIGURED", "ok": True, "missing_urls": []}
            if master_configured and master_article is None:
                blockers.append("SHARED_MASTER_ARTICLE_MISSING")
                parity = {"state": "MISSING", "ok": False, "missing_urls": []}
            if master_article is not None and delivery_platform(doc) != "x" and copy_text:
                parity = platform_audit.audit_reference_link_parity(
                    master_article.read_text(encoding="utf-8", errors="replace"), copy_text
                )
                parity["state"] = "CHECKED"
                if not parity.get("ok"):
                    blockers.append(
                        f"REFERENCE_LINKS_MISSING:{len(parity.get('missing_urls') or [])}"
                    )

        image_evidence = (
            precomputed_image_evidence
            if precomputed_image_evidence is not None
            else image_review_evidence(project, doc, root=root, copy_text=copy_text)
        )
        blockers.extend(image_evidence["blockers"])
        writing_context = (
            precomputed_writing_context
            if precomputed_writing_context is not None
            else writing_context_state(project, doc, root=root)
        )
        blockers.extend(writing_context.get("blockers") or [])

        blockers = list(dict.fromkeys(blockers))
        ok = not blockers
        status = "APPROVED" if ok else "BLOCKED"
        return {
            "status": status,
            "state": status,
            "upstream_gate": status,
            "ok": ok,
            "required": True,
            "auto_enabled": auto,
            "research_project": relative_ref(research_base, project) if research_base != project else ".",
            "blockers": blockers,
            "warnings": [],
            "research": {
                "ok": research.get("ok"),
                "state": research.get("state"),
                "artifacts_sha256": research_sha,
            },
            "creator_grill": grill,
            "copy_review": copy_status,
            "image_evidence": image_evidence,
            "writing_context": writing_context,
            "copy_style_audit": style_audit,
            "platform_compliance": compliance,
            "reference_link_parity": parity,
        }


def _platform_from_name(value: Any) -> str:
    aliases = {
        "wechat": "wechat_article",
        "wechat_article": "wechat_article",
        "gzh": "wechat_article",
        "zhihu": "zhihu",
        "juejin": "juejin",
        "toutiao": "toutiao",
        "csdn": "csdn",
        "weibo": "weibo",
        "x": "x",
    }
    return aliases.get(str(value or "").strip().lower(), "")


def _check_build_authority(platform: str, account_slug: str, dna: dict[str, Any]) -> None:
    allowed = allowed_accounts(platform)
    if platform not in FALLBACK_ALLOWED_ACCOUNTS and not allowed:
        raise BriefBuildError(f"BLOCKED: 未知平台 {platform!r}")
    if allowed and account_slug not in allowed:
        raise BriefBuildError(
            f"BLOCKED: 账号 {account_slug} 不在平台 {platform} 的 allowed_accounts "
            f"{list(allowed)} 中 (ACCOUNT_NOT_ALLOWED)")
    roles = dna.get("platform_roles") if isinstance(dna.get("platform_roles"), dict) else {}
    role = roles.get(PLATFORM_ROLE_KEYS.get(platform, platform))
    if not (isinstance(role, dict)
            and isinstance(role.get("role"), str) and role["role"].strip()
            and role.get("status") in ROLE_STATUSES):
        raise BriefBuildError(
            f"BLOCKED: 账号 {account_slug} 的 DNA platform_roles 未授权平台 "
            f"{platform} (PLATFORM_NOT_AUTHORIZED)")


def build_delivery_brief(
    *,
    platform: str,
    account_slug: str,
    topic: str = "",
    pillar: str = "",
    title: str = "",
    digest: str = "",
    cover_hook: str = "",
    cover_subtitle: str = "",
    cover_art: str = "",
    highlights: list[str] | None = None,
    extra: dict[str, Any] | None = None,
    schema: str = DELIVERY_BRIEF_SCHEMA,
    root: Path | str = ROOT,
) -> dict[str, Any]:
    """Build a DNA-bound delivery brief. Refuses unauthorised pillar/account."""
    platform = str(platform or "").strip()
    account_slug = str(account_slug or "").strip()
    if not platform:
        raise BriefBuildError("BLOCKED: platform 必填")
    if not account_slug:
        raise BriefBuildError("BLOCKED: account_slug 必填")
    dna_path = Path(root) / "config" / "accounts" / f"{account_slug}.json"
    dna = load_dna(account_slug, root)
    if dna is None:
        raise BriefBuildError(f"BLOCKED: 账号 DNA 不存在 {dna_path}")
    _check_build_authority(platform, account_slug, dna)
    declared_pillars = [
        str(item.get("name")).strip()
        for item in (dna.get("content_pillars") or [])
        if isinstance(item, dict) and str(item.get("name") or "").strip()
    ]
    resolved_pillar = pillar.strip()
    if not resolved_pillar and declared_pillars:
        resolved_pillar = declared_pillars[0]
    if declared_pillars and resolved_pillar not in declared_pillars:
        raise BriefBuildError(
            f"BLOCKED: pillar {resolved_pillar!r} 不在账号 {account_slug} 的 "
            f"content_pillars {declared_pillars} 中")
    writing_context_sha = writing_context_payload(
        account_slug, platform, root=Path(root)
    )["context_sha256"]
    brief: dict[str, Any] = {
        "schema": schema,
        "platform": platform,
        "account_slug": account_slug,
        "account_name": dna.get("account", account_slug),
        "role": dna.get("role", ""),
        "promise": dna.get("promise", ""),
        "pillar": resolved_pillar,
        "topic": topic.strip(),
        "audience": list(dna.get("audience") or [])[:4],
        "forbidden": list((dna.get("brand") or {}).get("forbidden_effects") or []),
        "title": (title or topic).strip(),
        "digest": digest.strip(),
        "cover_title": (cover_hook or title or topic).strip(),
        "cover_kicker": f"{resolved_pillar} · NO.01",
        "cover_subtitle": cover_subtitle.strip(),
        "cover_art": cover_art.strip(),
        "highlights": list(highlights or []),
        "article_path": "article.md",
        "upstream_review_required": True,
        "creator_grill_required": True,
        "writing_context_required": True,
        "writing_context_sha256": writing_context_sha,
    }
    if extra:
        brief.update(extra)
    brief["creator_grill_required"] = True
    brief["upstream_review_required"] = True
    brief["writing_context_required"] = True
    brief["writing_context_sha256"] = writing_context_sha
    return brief


def project_from_upstream(
    upstream_project: Path | str,
    *,
    platform: str | None = None,
    account_slug: str | None = None,
    pillar: str | None = None,
    title: str | None = None,
    digest: str | None = None,
    root: Path | str = ROOT,
) -> dict[str, Any]:
    """Project an approved upstream project into a delivery brief.

    Reads ``00_brief/brief.json`` (router package), ``00_brief/graphic-brief.json``,
    ``02_draft/draft.md`` or ``draft.md`` and ``receipts/graphic-package.json``
    when present, and records the ``upstream`` digest binding so later edits are
    detected as ``UPSTREAM_BINDING_STALE``.
    """
    upstream = Path(upstream_project).resolve()
    if not upstream.is_dir():
        raise BriefBuildError(f"BLOCKED: 上游项目不存在 {upstream}")
    route_brief_path = upstream / "00_brief" / "brief.json"
    route_brief = _read_json(route_brief_path) or {}
    graphic_brief = _read_json(upstream / "00_brief" / "graphic-brief.json") or {}
    package = (_read_json(upstream / "receipts" / "graphic-package.json")
               or _read_json(upstream / "graphic-package.json") or {})

    intent = route_brief.get("intent") if isinstance(route_brief.get("intent"), dict) else {}
    resolved_platform = _platform_from_name(
        platform or graphic_brief.get("platform") or package.get("platform") or "")
    if not resolved_platform:
        raise BriefBuildError(
            "BLOCKED: 无法从上游确定平台，请显式传入 --platform")
    resolved_account = str(
        account_slug or intent.get("account_id") or route_brief.get("account_id")
        or graphic_brief.get("account_slug") or package.get("account_slug") or ""
    ).strip()
    if not resolved_account:
        raise BriefBuildError(
            "BLOCKED: 上游项目无法确定 account_slug (intent.account_id)")

    draft_text = ""
    for relative in (Path("02_draft") / "draft.md", Path("draft.md")):
        candidate = upstream / relative
        if candidate.is_file():
            draft_text = candidate.read_text(encoding="utf-8")
            break
    heading = next(
        (line.lstrip("#").strip() for line in draft_text.splitlines()
         if line.lstrip().startswith("#")), "")
    topic = str(intent.get("topic") or route_brief.get("topic")
                or graphic_brief.get("title") or package.get("title") or "").strip()
    resolved_title = str(
        title or graphic_brief.get("title") or package.get("title") or heading or topic
    ).strip()
    candidate = route_brief.get("candidate") if isinstance(route_brief.get("candidate"), dict) else {}
    resolved_digest = str(digest or candidate.get("thesis") or "").strip()
    if not resolved_digest and draft_text:
        for block in draft_text.split("\n\n"):
            text = " ".join(
                line.strip() for line in block.splitlines()
                if line.strip() and not line.lstrip().startswith(("#", "!", "`", "-", "*", "|"))
            ).strip()
            if text:
                resolved_digest = text[:120]
                break

    brief = build_delivery_brief(
        platform=resolved_platform,
        account_slug=resolved_account,
        topic=topic or resolved_title,
        pillar=pillar or "",
        title=resolved_title,
        digest=resolved_digest,
        root=root,
    )

    from contentops.workflow import preresearch

    try:
        source_project_ref = upstream.relative_to(Path(root).resolve()).as_posix()
    except ValueError as exc:
        raise BriefBuildError(
            "BLOCKED: upstream project must be inside the configured repository root"
        ) from exc
    binding: dict[str, Any] = {
        "source_project": source_project_ref,
        "source_project_ref_schema": "repo-relative/v1",
    }
    route_sha = _sha_file(route_brief_path)
    if route_sha:
        binding["route_brief_sha256"] = route_sha
    receipt_sha = _sha_file(upstream / "receipts" / "precopy-research.json")
    if receipt_sha:
        binding["research_receipt_sha256"] = receipt_sha
    research_sha = preresearch.fingerprint(upstream)
    if research_sha:
        binding["research_artifacts_sha256"] = research_sha
    copy_record = upstream / "receipts" / "script-review.json"
    if not copy_record.is_file():
        copy_record = upstream / "receipts" / "delivery-copy-review.json"
    copy_review_sha = _sha_file(copy_record)
    if copy_review_sha:
        binding["copy_review_sha256"] = copy_review_sha
    binding["copy_sha256"] = _binding_copy_fingerprint(upstream)
    brief["upstream"] = binding
    return brief


# ---------------------------------------------------------------------------
# Receipt helpers shared by the six writers
# ---------------------------------------------------------------------------


def now_iso() -> str:
    return _now()


def relative_ref(path: Path | str | None, project_dir: Path | str) -> str | None:
    """A project-relative logical ref, never an absolute host path."""
    if path is None or str(path) == "":
        return None
    candidate = Path(path)
    try:
        base = Path(project_dir).resolve()
        resolved = candidate.resolve()
        return "project://" + resolved.relative_to(base).as_posix()
    except (ValueError, OSError):
        return "external/" + candidate.name


def sanitize_receipt(
    value: Any,
    project_dir: Path | str,
    *,
    root: Path | str = ROOT,
    preflight: Any = None,
    image_evidence: dict[str, Any] | None = None,
    writing_context: dict[str, Any] | None = None,
    content_id: str | None = None,
    pure: bool = False,
) -> Any:
    """Recursively replace absolute project/repo paths with logical refs.

    Receipts may be shared or copied; an absolute host path would leak the
    machine layout and break reproducibility. Project paths become
    ``project://...`` and repository paths become ``repo://...``.

    When ``pure=True``, ``preflight`` is supplied, or all gate fields are
    already present on ``value``, this function performs zero disk reads.
    Legacy callers omitting those arguments still receive the full
    ``image_evidence`` / ``writing_context`` enrichment for backward
    compatibility.
    """
    visual_doc: dict[str, Any] | None = None
    visual_ok: bool | None = None
    if isinstance(value, dict):
        value = dict(value)
        if preflight is not None:
            pf_image = (
                preflight.get("image_evidence")
                if isinstance(preflight, dict)
                else getattr(preflight, "image_evidence", None)
            )
            pf_wc = (
                preflight.get("writing_context")
                if isinstance(preflight, dict)
                else getattr(preflight, "writing_context", None)
            )
            pf_brief = (
                preflight.get("brief")
                if isinstance(preflight, dict)
                else getattr(preflight, "brief", None)
            )
            if image_evidence is None and isinstance(pf_image, dict):
                image_evidence = pf_image
            if writing_context is None and isinstance(pf_wc, dict):
                writing_context = pf_wc
            if content_id is None and isinstance(pf_brief, dict):
                pf_cid = str(pf_brief.get("content_id") or "").strip()
                if pf_cid:
                    content_id = pf_cid
            if isinstance(pf_brief, dict):
                visual_doc = pf_brief
                visual_ok = pf_image.get("ok") is True if isinstance(pf_image, dict) else None
        if content_id:
            value.setdefault("content_id", content_id)
        if isinstance(image_evidence, dict):
            value.setdefault("image_evidence", image_evidence.get("images", []))
            value.setdefault("image_review_gate", image_evidence.get("status"))
        if isinstance(writing_context, dict):
            value.setdefault("writing_context_gate", writing_context.get("status"))
            value.setdefault("writing_context_sha256", writing_context.get("context_sha256"))

        need_image = "image_evidence" not in value or "image_review_gate" not in value
        need_wc = "writing_context_gate" not in value or "writing_context_sha256" not in value
        if not pure and preflight is None and (need_image or need_wc):
            project = Path(project_dir)
            receipt_doc = _read_json(project / "brief.json") or _read_json(project / "weibo-post.json") or {}
            cid = str(value.get("content_id") or "").strip()
            if cid:
                receipt_doc = _read_json(project / "posts" / f"{cid}.json") or receipt_doc
            receipt_content_id = str(receipt_doc.get("content_id") or "").strip() if isinstance(receipt_doc, dict) else ""
            if receipt_content_id:
                value.setdefault("content_id", receipt_content_id)
            if need_image:
                evidence = image_review_evidence(project_dir, receipt_doc, root=root)
                value.setdefault("image_evidence", evidence["images"])
                value.setdefault("image_review_gate", evidence["status"])
                visual_doc = receipt_doc
                visual_ok = evidence.get("ok") is True
            if need_wc:
                wc_state = writing_context_state(project_dir, receipt_doc, root=root)
                value.setdefault("writing_context_gate", wc_state["status"])
                value.setdefault("writing_context_sha256", wc_state.get("context_sha256"))
    from contentops.media.media_paths import logical_prefix_map, sanitize_embedded_paths

    # Resolve the roots once per receipt, not once per string.
    prefix_map = logical_prefix_map(repo_root=root, project_root=project_dir)

    def clean(item: Any) -> Any:
        if isinstance(item, str):
            # Reuse the repository sanitizer so every spelling of a root is
            # recognised, including Windows 8.3 short temp paths that differ
            # from their resolved form.
            return sanitize_embedded_paths(
                item,
                repo_root=root,
                project_root=project_dir,
                prefix_map=prefix_map,
            )
        if isinstance(item, dict):
            return {key: clean(val) for key, val in item.items()}
        if isinstance(item, list):
            return [clean(val) for val in item]
        if isinstance(item, tuple):
            return tuple(clean(val) for val in item)
        return item

    payload = clean(value)
    if isinstance(payload, dict) and isinstance(visual_doc, dict):
        from contentops.graphic import visual_evidence
        if visual_evidence.required(visual_doc):
            ok = visual_ok
            if ok is None:
                ok = bool(image_review_evidence(project_dir, visual_doc, root=root).get("ok"))
            if ok:
                binding = visual_evidence.receipt_binding(Path(project_dir), visual_doc, payload)
                if binding:
                    payload["visual_binding"] = binding
    return payload


def _load_and_render_style_samples(
    account_slug: str,
    *,
    root: Path,
    max_per_category: int,
    track: str = "graphic",
) -> tuple[str, dict[str, str]]:
    from contentops.workflow import style_samples

    if track not in style_samples.TRACKS:
        raise style_samples.StyleSampleError(
            f"track must be one of {style_samples.TRACKS}, got {track!r}"
        )
    merged = style_samples._empty_doc(account_slug)
    pub = style_samples.public_path(account_slug, root)
    loc = style_samples.local_path(account_slug, root)
    source_digests: dict[str, str] = {}
    source_index = 0
    for path in (pub, loc):
        if not path.is_file():
            continue
        raw, text = _read_bytes_and_text(path)
        doc = style_samples._validate_doc(json.loads(text), path)
        if doc["cadence_rules"]:
            merged["cadence_rules"] = doc["cadence_rules"]
        for cat in style_samples.CATEGORIES:
            existing_texts = {row.get("text") for row in merged["samples"][cat]}
            for row in doc["samples"][cat]:
                if row.get("text") and row["text"] not in existing_texts:
                    merged["samples"][cat].append(row)
                    existing_texts.add(row["text"])
        digest = hashlib.sha256(raw).hexdigest()
        role = "public-style-sample" if "style-samples" in path.parts else "local-style-sample"
        source_digests[f"{role}/{account_slug}/{source_index}"] = digest
        source_index += 1

    title_suffix = f" · {track}" if track != "both" else ""
    lines: list[str] = [f"## 个人表达风格参考（{account_slug}{title_suffix}）"]
    if track in style_samples._TRACK_REGISTER_HINTS:
        lines.append("### 语体轨道")
        lines.append(f"- {style_samples._TRACK_REGISTER_HINTS[track]}")
    if merged["cadence_rules"]:
        lines.append("### 句式节奏")
        for rule in merged["cadence_rules"]:
            lines.append(f"- {rule}")
    labels = (
        ("openings", "开头切入样本（模仿语气与节奏，不要照抄原句）"),
        ("pitfalls", "踩坑/过程描述样本"),
        ("verdicts", "下判断/收尾样本"),
        ("banned_tones", "绝对禁用的 AI 腔调/词汇"),
    )
    for cat, title in labels:
        selected = (
            [r for r in merged["samples"][cat] if str(r.get("text") or "").strip()][-max_per_category:]
            if cat == "banned_tones"
            else style_samples._select_rows_for_track(merged["samples"][cat], track, max_per_category)
        )
        if not selected:
            continue
        lines.append(f"### {title}")
        for row in selected:
            lines.append(f"- {row['text']}")
    return "\n".join(lines) + "\n", source_digests


def _render_writing_context_and_sources(
    account_slug: str,
    platform_id: str = "",
    *,
    root: Path = ROOT,
    max_per_category: int = 4,
    include_sources: bool = True,
) -> tuple[str, dict[str, str]]:
    """Read each graphic prompt, copy-skill card, and style-sample file once as bytes."""
    base = Path(root).resolve()
    sections: list[str] = []
    sources: dict[str, str] = {}

    prompt_file = base / "config" / "accounts" / "prompts" / "graphic" / f"{account_slug}.prompt.md"
    if prompt_file.is_file():
        raw, text = _read_bytes_and_text(prompt_file)
        sections.append(text.strip())
        if include_sources:
            sources[f"graphic-prompt/{account_slug}"] = hashlib.sha256(raw).hexdigest()

    adapt_file = base / "config" / "accounts" / "prompts" / "graphic" / "platform-adaptations.md"
    if adapt_file.is_file() and (platform_id or include_sources):
        raw, adapt_text = _read_bytes_and_text(adapt_file)
        if include_sources:
            sources["graphic-platform-adaptations"] = hashlib.sha256(raw).hexdigest()
        if platform_id:
            needle = f"`{platform_id}`"
            blocks = adapt_text.split("\n## ")
            for block in blocks[1:]:
                heading = block.splitlines()[0]
                if needle in heading:
                    sections.append("## " + block.strip())
                    break

    copy_skill_dir = base / "config" / "accounts" / "copy-skills"
    skill_sections: list[str] = ["## Shared narrative cards · graphic register"]
    for name in ("ade-judgment-card.md", "tension-narrative-arc.md",
                 "cognition-list-card.md", "register-guide.md"):
        path = copy_skill_dir / name
        if not path.is_file():
            raise BriefBuildError(f"BLOCKED: required copy skill card missing: {name}")
        raw, text = _read_bytes_and_text(path)
        skill_sections.append(f"### {name}\n{text.strip()}")
        if include_sources:
            sources[f"copy-skill/{name}"] = hashlib.sha256(raw).hexdigest()
    sections.append("\n\n".join(skill_sections))

    sample_block, sample_digests = _load_and_render_style_samples(
        account_slug, root=base, max_per_category=max_per_category, track="graphic",
    )
    sections.append(sample_block.strip())
    if include_sources:
        sources.update(sample_digests)

    context = "\n\n---\n\n".join(s for s in sections if s) + "\n"
    return context, sources


def writing_context_payload(
    account_slug: str,
    platform_id: str,
    *,
    root: Path | str = ROOT,
    max_per_category: int = 4,
) -> dict[str, Any]:
    """Fingerprint the full graphic prompt, shared narrative cards and style samples."""
    base = Path(root).resolve()
    cache = _SCOPED_CACHE.get()
    cache_key = (account_slug, platform_id, base, max_per_category)
    if cache is not None and cache_key in cache["writing_payload"]:
        cached = cache["writing_payload"][cache_key]
        return {**cached, "sources": dict(cached["sources"])}

    context, sources = _render_writing_context_and_sources(
        account_slug,
        platform_id,
        root=base,
        max_per_category=max_per_category,
        include_sources=True,
    )
    payload = {
        "schema": "contentops.graphic-writing-context/v1",
        "account_slug": account_slug,
        "platform": platform_id,
        "context_sha256": hashlib.sha256(context.encode("utf-8")).hexdigest(),
        "sources": sources,
    }
    if cache is not None:
        cache["writing_payload"][cache_key] = payload
    return payload


def record_writing_context(
    project_dir: Path | str,
    account_slug: str,
    platform_id: str,
    *,
    root: Path | str = ROOT,
) -> dict[str, Any]:
    """Save a project-local receipt proving the canonical prompt block was rendered."""
    project = Path(project_dir).resolve()
    repo_root = Path(root).resolve()
    if repo_root not in project.parents:
        raise BriefBuildError("BLOCKED: writing-context project must be repository-local")
    payload = writing_context_payload(account_slug, platform_id, root=repo_root)
    payload["rendered_at"] = _now()
    target = project / "receipts" / "writing-context.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def writing_context_state(
    project_dir: Path | str,
    brief: dict[str, Any] | None = None,
    *,
    root: Path | str = ROOT,
    required_override: bool = False,
) -> dict[str, Any]:
    """Check that the recorded prompt context matches current source bytes."""
    project = Path(project_dir).resolve()
    doc = brief if isinstance(brief, dict) else (
        _read_json(project / "brief.json") or _read_json(project / "weibo-post.json") or {}
    )
    if not doc:
        posts = sorted((project / "posts").glob("*.json")) if (project / "posts").is_dir() else []
        if len(posts) == 1:
            doc = _read_json(posts[0]) or {}
    required = required_override or doc.get("writing_context_required") is True or (
        isinstance(doc.get("required_gates"), list)
        and "writing_context" in doc.get("required_gates")
    )
    repo_root = Path(root).resolve()
    if not required:
        for _ancestor, manifest in _ancestor_daily_manifests(project, root=repo_root):
            gates = manifest.get("required_gates")
            if isinstance(gates, list) and "writing_context" in gates:
                required = True
                break
    path = project / "receipts" / "writing-context.json"
    if not required and path.is_file():
        required = True
    if not required:
        return {"ok": True, "status": "NOT_REQUIRED", "context_sha256": None}
    platform = delivery_platform(doc) or ("x" if (project / "posts").is_dir() else "")
    if not path.is_file():
        return {"ok": False, "status": "WRITING_CONTEXT_REQUIRED",
                "blockers": ["WRITING_CONTEXT_REQUIRED"]}
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        current = writing_context_payload(
            str(doc.get("account_slug") or ""), platform, root=root,
        )
    except (OSError, ValueError, BriefBuildError) as exc:
        return {"ok": False, "status": "WRITING_CONTEXT_UNREADABLE",
                "blockers": [f"WRITING_CONTEXT_UNREADABLE:{type(exc).__name__}"]}
    expected = str(doc.get("writing_context_sha256") or current["context_sha256"])
    valid = (
        isinstance(record, dict)
        and record.get("schema") == current["schema"]
        and record.get("account_slug") == doc.get("account_slug")
        and record.get("platform") == platform
        and record.get("context_sha256") == current["context_sha256"] == expected
        and record.get("sources") == current["sources"]
    )
    return {"ok": valid, "status": "READY" if valid else "WRITING_CONTEXT_STALE",
            "context_sha256": current["context_sha256"],
            "blockers": [] if valid else ["WRITING_CONTEXT_STALE"],
            "source_count": len(current["sources"])}


def receipt_envelope(
    platform: str,
    *,
    schema: str,
    status: str,
    account_slug: str = "",
    gate: dict[str, Any] | None = None,
    upstream_gate: str | None = None,
    failed_stage: str | None = None,
    reason: str | None = None,
    warnings: Iterable[Any] | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The common receipt envelope every draft writer emits."""
    payload: dict[str, Any] = {
        "schema": schema,
        "platform": platform,
        "status": status,
        "published": False,
        "publish_authorized": False,
        "production_ready": False,
        "generated_at": _now(),
        "mode": "draft",
        "account_slug": account_slug,
        "gate": gate,
        "upstream_gate": upstream_gate or "NOT_CONFIGURED",
    }
    if failed_stage:
        payload["failed_stage"] = failed_stage
    if reason:
        payload["reason"] = reason
    if warnings is not None:
        payload["warnings"] = list(warnings)
    if extra:
        payload.update(extra)
    return payload


def render_writing_brief_context(
    account_slug: str,
    platform_id: str = "",
    *,
    root: Path = ROOT,
    max_per_category: int = 4,
) -> str:
    """Compose the single canonical graphic writing prompt for an account/platform.

    Keeps the graphic track strictly separate from video storyboard prompts:
      1. ``config/accounts/prompts/graphic/<account>.prompt.md``
      2. matching section in ``config/accounts/prompts/graphic/platform-adaptations.md``
      3. ``style_samples.render_prompt_block(account_slug, track="graphic")``
    """
    context, _ = _render_writing_context_and_sources(
        account_slug,
        platform_id,
        root=Path(root),
        max_per_category=max_per_category,
        include_sources=False,
    )
    return context


def delivery_handoff_kind(receipt: dict[str, Any]) -> str | None:
    """Classify the persisted output eligible for explicit human handoff."""
    if receipt.get("published") is not False or receipt.get("publish_authorized") is not False:
        return None
    readback = receipt.get("readback")
    check = receipt.get("readback_check")
    readback_ok = isinstance(readback, dict) and (
        readback.get("ok") is True
        or (isinstance(check, dict) and check.get("ok") is True)
    )
    if (receipt.get("status") in {"DRAFT_CREATED", "DRAFT_VERIFIED"}
            and readback_ok and not readback.get("skipped")):
        return "DRAFT_READBACK"
    if (receipt.get("schema") == "contentops.x-deliver/v1"
            and receipt.get("executed") is True and receipt.get("status") == "READY"
            and receipt.get("verdict") == "READY" and receipt.get("package_receipt")):
        return "MANUAL_PACKAGE"
    return None


def delivery_receipt_destination(path: Path, receipt: dict[str, Any]) -> Path:
    if delivery_handoff_kind(receipt):
        return path
    label = "preview" if not receipt.get("executed") and receipt.get("status") in {
        "DRY_RUN_READY", "PREVIEW_ONLY", "READY_LOCAL", "READY",
    } else "attempt"
    return path.with_name(f"{path.stem}-{label}{path.suffix}")


def write_delivery_receipt(path: Path, receipt: dict[str, Any]) -> Path:
    """Keep verified drafts and manual packages intact across preflight/replay."""
    target = delivery_receipt_destination(path, receipt)
    content = json.dumps(receipt, ensure_ascii=False, indent=2) + "\n"
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=target.parent, delete=False,
        prefix=".delivery-receipt-", suffix=".tmp",
    ) as stream:
        temp = Path(stream.name)
        stream.write(content)
    try:
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)
    return target


def reviewed_semantic_sha256(upstream: dict[str, Any]) -> str | None:
    review = upstream.get("copy_review") or {}
    return review.get("semantic_sha256") if review.get("ok") is True else None
