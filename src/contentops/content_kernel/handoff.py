"""Turn one Strategy Content Bundle into a form-specific production handoff.

A Bundle says what the content is about and which account treatment it serves.
It does not say that a video or an article has been produced. This module creates
the small, hash-bound record that lets one Bundle enter either production line,
and records the platform as a delivery placeholder rather than an executable
capability.

Nothing here publishes, renders, spends or approves. A handoff is a plan.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .bundle import BundleError, load_bundle, validate_bundle

HANDOFF_SCHEMA = "contentops.bundle-handoff/v1"
VIDEO = "VIDEO"
GRAPHIC_TEXT = "GRAPHIC_TEXT"
FORMATS: Tuple[str, ...] = (VIDEO, GRAPHIC_TEXT)
READY_VIDEO = "READY_FOR_PRODUCTION"
READY_GRAPHIC = "READY_FOR_MANUAL_PACKAGE"
SLUG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$")
IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,120}$")
#: A host capability is either unproven or proven by a separate approval. This
#: module accepts only the first, so a caller cannot promote itself with a string.
HOST_CAPABILITIES = ("UNVERIFIED",)


class HandoffError(ValueError):
    """A Bundle cannot enter a production line, with a stable reason code."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"[{code}] {detail}")
        self.code = code
        self.detail = detail


def _canonical(value: Any) -> str:
    if isinstance(value, dict):
        value = {key: value[key] for key in sorted(value)}
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def bundle_digest(document: Dict[str, Any]) -> str:
    return hashlib.sha256(_canonical(document).encode("utf-8")).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _safe_slug(value: Any) -> str:
    slug = str(value or "").strip()
    if not SLUG.match(slug):
        raise HandoffError("PROJECT_SLUG_INVALID",
                           "project_slug must be a relative slug (letters, digits, . _ -)")
    return slug


def _source_map(value: Any) -> Dict[str, str]:
    if not isinstance(value, dict) or not value:
        raise HandoffError("SOURCE_MAP_REQUIRED",
                           "source_map must map Strategy source ids to ContentOps source ids")
    result: Dict[str, str] = {}
    for key, item in value.items():
        key_text = str(key or "").strip()
        item_text = str(item or "").strip()
        if not key_text or not item_text:
            raise HandoffError("SOURCE_MAP_INVALID", "source_map keys and values must be non-empty")
        if not _identifier_ok(key_text) or not _identifier_ok(item_text):
            raise HandoffError("SOURCE_MAP_INVALID",
                               f"{key_text!r} -> {item_text!r} must be identifiers, not paths")
        result[key_text] = item_text
    return result


def _identifier_ok(value: str) -> bool:
    return bool(IDENTIFIER.match(value))


def _bind_bundle(bundle: Dict[str, Any], path: Any, repo_root: Optional[Path],
                 project_dir: Optional[Path]) -> Tuple[str, str]:
    """Record where the Bundle bytes live, and prove they are the bytes read.

    Only a logical, scope-tagged path is stored: a receipt must never carry an
    absolute host path. The digest is recomputed from the file, so a caller that
    loaded and then mutated a dict cannot bind it.
    """
    if path is None:
        raise HandoffError("BUNDLE_PATH_REQUIRED",
                           "a handoff must name the Bundle file it was built from")
    candidate = Path(path)
    if not candidate.is_absolute():
        for base in (project_dir, repo_root):
            if base is not None and (Path(base) / candidate).is_file():
                candidate = Path(base) / candidate
                break
    candidate = candidate.resolve()

    scope = ""
    relative = ""
    for name, base in (("project", project_dir), ("repo", repo_root)):
        if base is None:
            continue
        try:
            relative = candidate.relative_to(Path(base).resolve()).as_posix()
            scope = name
            break
        except ValueError:
            continue
    if not scope:
        raise HandoffError("BUNDLE_PATH_INVALID",
                           "the Bundle must live inside the project or the repository")

    try:
        current = load_bundle(candidate)
    except BundleError as exc:
        raise HandoffError("BUNDLE_MISSING", f"{relative}: {exc.detail}") from None
    if bundle_digest(current) != bundle_digest(bundle):
        raise HandoffError("BUNDLE_CHANGED",
                           "the Bundle file changed after it was read; rebuild the handoff")
    return relative, scope


def _require_local_graphic_review(bundle: Dict[str, Any], *, path: Path,
                                  project_dir: Optional[Path], repo_root: Optional[Path],
                                  account: str, project_slug: str) -> None:
    # Cross-repository approved Bundles and existing VIDEO/shared-copy
    # contracts keep their own provenance; the new local entry cannot promote
    # a scaffold simply by changing status or substituting a different Bundle.
    project = Path(project_dir).resolve() if project_dir else path.parent.resolve()
    brief = project / "00_brief" / "brief.json"
    local_bundle = project / "bundle.json"
    is_local_graphic = ((project / "graphic-input.json").is_file()
                        and local_bundle.is_file() and brief.is_file())
    if not is_local_graphic:
        return
    if local_bundle.is_symlink() or path.resolve() != local_bundle:
        raise HandoffError("GRAPHIC_BUNDLE_SCOPE_MISMATCH",
                           "a local graphic project may hand off only its own Bundle")
    from contentops.workflow.copy_review import CopyReviewRequired, require_graphic_bundle

    try:
        require_graphic_bundle(project, bundle, account=account,
                               project_slug=project_slug, repo_root=repo_root or project)
    except (CopyReviewRequired, ValueError, OSError, TypeError, KeyError) as exc:
        raise HandoffError("GRAPHIC_BUNDLE_REVIEW_REQUIRED", str(exc)) from None


def verify_bundle_unchanged(handoff: Dict[str, Any], *,
                            repo_root: Optional[Path] = None,
                            project_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Re-read the Bundle a handoff names and refuse if its bytes moved.

    The digest recorded in a handoff is only useful if something checks it. This
    is that check: a handoff whose Bundle changed is stale, and a stale handoff
    must not produce a package or an approval.
    """
    relative = handoff.get("bundle_path")
    scope = handoff.get("bundle_scope")
    if not isinstance(relative, str) or not relative or scope not in ("repo", "project"):
        raise HandoffError("HANDOFF_UNBOUND",
                           "the handoff does not name the Bundle bytes it was built from")
    if relative.startswith("/") or ".." in relative.split("/"):
        raise HandoffError("BUNDLE_PATH_INVALID", f"{relative!r} must be a safe relative path")
    base = repo_root if scope == "repo" else project_dir
    if base is None:
        raise HandoffError("BUNDLE_PATH_INVALID",
                           f"cannot resolve a {scope}-scoped Bundle without its root")
    path = (Path(base) / relative).resolve()
    root = Path(base).resolve()
    if root not in path.parents:
        raise HandoffError("BUNDLE_PATH_INVALID", f"{relative!r} resolves outside {scope} root")
    try:
        bundle = load_bundle(path)
    except BundleError as exc:
        raise HandoffError("BUNDLE_MISSING", f"{relative}: {exc.detail}") from None
    if bundle_digest(bundle) != handoff.get("bundle_sha256"):
        raise HandoffError("BUNDLE_CHANGED",
                           f"{relative} changed after this handoff was written; "
                           "rebuild the handoff before producing anything")
    if handoff.get("content_format") == GRAPHIC_TEXT:
        _require_local_graphic_review(
            bundle, path=path, project_dir=project_dir, repo_root=repo_root,
            account=handoff.get("account"), project_slug=handoff.get("project_slug"))
    return bundle


def _is_delivery_only_graphic(platform_id: str) -> bool:
    """True for a spec'd graphic delivery target with no registry row."""
    try:
        from contentops.platforms import graphic_specs

        return (platform_id in graphic_specs.DELIVERY_GRAPHIC_IDS
                and not graphic_specs.is_registry_row(platform_id))
    except Exception:  # noqa: BLE001 - unreadable spec means "not proven"
        return False


def _platform(registry_root: Optional[Path], platform_id: Optional[str],
              content_format: str) -> Optional[Dict[str, Any]]:
    if not platform_id:
        return None
    if registry_root is None:
        return {"platform_id": platform_id, "status": "UNVERIFIED", "delivery": "UNVERIFIED"}
    # Imported lazily so a Bundle handoff does not require the registry on every
    # use, and so the registry remains the only platform source.
    from contentops.platforms import RegistryError, load_platforms

    try:
        entries = load_platforms(Path(registry_root))
    except RegistryError as exc:
        raise HandoffError("PLATFORM_REGISTRY_INVALID", exc.detail) from None
    entry = entries.get(platform_id)
    if entry is None:
        # Three of the six graphic targets (juejin / toutiao / weibo) are
        # delivery-only: they have a spec row and a browser-bridge channel but no
        # `config/registry/platforms.json` row. A GRAPHIC_TEXT handoff must be
        # able to name them, with the same "delivery is a plan, not a capability"
        # honesty the registry rows carry, instead of failing PLATFORM_UNKNOWN.
        if content_format == GRAPHIC_TEXT and _is_delivery_only_graphic(platform_id):
            return {
                "platform_id": platform_id,
                "strategy_platform": platform_id,
                "pipeline": "ARTICLE_EDITORIAL",
                "status": "UNVERIFIED",
                "delivery": "MANUAL_PACKAGE_ONLY",
                "not_claimed": ["delivery-only platform: no registry row, no proven draft"],
            }
        raise HandoffError("PLATFORM_UNKNOWN", f"{platform_id!r} is not registered")
    expected = "VIDEO" if content_format == VIDEO else "EDITORIAL"
    if expected == "VIDEO" and entry.pipeline != "VIDEO":
        raise HandoffError("PLATFORM_FORMAT_MISMATCH",
                           f"{platform_id} serves {entry.pipeline}, not VIDEO")
    if expected == "EDITORIAL" and entry.pipeline == "VIDEO":
        raise HandoffError("PLATFORM_FORMAT_MISMATCH",
                           f"{platform_id} serves VIDEO, not graphic text")
    return {
        "platform_id": entry.platform_id,
        "strategy_platform": entry.strategy_platform,
        "pipeline": entry.pipeline,
        "status": entry.status,
        "delivery": "PLACEHOLDER" if entry.status == "PLANNED" else "MANUAL_PACKAGE_ONLY",
        "not_claimed": entry.not_claimed,
    }


def build_handoff(
    bundle: Dict[str, Any],
    account: str,
    content_format: str,
    *,
    project_slug: str,
    source_map: Dict[str, str],
    bundle_path: Path,
    repo_root: Optional[Path] = None,
    project_dir: Optional[Path] = None,
    platform_id: Optional[str] = None,
    registry_root: Optional[Path] = None,
    host_capability: str = "UNVERIFIED",
) -> Dict[str, Any]:
    """Validate a Bundle and return a form-specific handoff record."""
    if not isinstance(bundle, dict):
        raise HandoffError("BUNDLE_INVALID", "bundle: document must be a mapping")
    if bundle.get("status") != "approved":
        # A draft or archived Bundle is not consumable. Checked before the
        # structural rules so the caller sees the approval reason, not a generic
        # invalid-record error, and so no structural detail can mask it.
        raise HandoffError(
            "BUNDLE_NOT_APPROVED",
            f"bundle.status={bundle.get('status')!r}; only an approved Bundle may "
            "be consumed by a production handoff",
        )
    failures = validate_bundle(bundle)
    if failures:
        raise HandoffError("BUNDLE_INVALID", "; ".join(failures))
    if content_format not in FORMATS:
        raise HandoffError("FORMAT_UNKNOWN", f"{content_format!r} is not one of {list(FORMATS)}")
    if host_capability not in HOST_CAPABILITIES:
        raise HandoffError(
            "HOST_CAPABILITY_UNSUPPORTED",
            f"{host_capability!r} is a self-assertion; only {list(HOST_CAPABILITIES)} "
            "is accepted until a separate host verification is recorded",
        )
    treatments = bundle.get("account_treatments") or {}
    treatment = treatments.get(account)
    if not isinstance(treatment, dict):
        raise HandoffError("ACCOUNT_TREATMENT_MISSING",
                           f"{account!r} is not an account treatment in this Bundle")
    mapping = _source_map(source_map)
    source = bundle.get("source") or {}
    source_id = str(source.get("source_id") or "")
    if source_id not in mapping:
        raise HandoffError("SOURCE_MAP_INCOMPLETE",
                           f"source_map must include the Bundle source {source_id!r}")
    slug = _safe_slug(project_slug)
    bundle_relative, bundle_scope = _bind_bundle(bundle, bundle_path, repo_root, project_dir)
    if content_format == GRAPHIC_TEXT:
        base = repo_root if bundle_scope == "repo" else project_dir
        _require_local_graphic_review(
            bundle, path=(Path(base) / bundle_relative), project_dir=project_dir,
            repo_root=repo_root, account=account, project_slug=slug)
    platform = _platform(registry_root, platform_id, content_format)

    blockers: List[str] = []
    if platform and platform.get("delivery") == "PLACEHOLDER":
        blockers.append("PLATFORM_PLACEHOLDER")
    if content_format == GRAPHIC_TEXT and host_capability == "UNVERIFIED":
        blockers.append("HOST_CAPABILITY_UNVERIFIED")

    state = READY_VIDEO if content_format == VIDEO else READY_GRAPHIC
    return {
        "schema": HANDOFF_SCHEMA,
        "bundle_id": bundle.get("bundle_id"),
        "bundle_sha256": bundle_digest(bundle),
        "bundle_path": bundle_relative,
        "bundle_scope": bundle_scope,
        "source_id": source_id,
        "source_map": {key: mapping[key] for key in sorted(mapping)},
        "account": account,
        "role": treatment.get("role"),
        "production_lane": treatment.get("production_lane"),
        "execution_profile_hint": treatment.get("execution_profile_hint", "default"),
        "content_format": content_format,
        "project_slug": slug,
        "platform": platform,
        "host_capability": host_capability,
        "state": state,
        "blockers": blockers,
        "production_ready": False,
        "human_review": "NOT_STARTED",
        "publish_authorized": False,
        "created_at": _now(),
        "note": "A handoff is a plan. It is not a produced work, a review or a publication.",
    }


def handoff_filename(content_format: str) -> str:
    if content_format not in FORMATS:
        raise HandoffError("FORMAT_UNKNOWN", f"{content_format!r} is not one of {list(FORMATS)}")
    return f"bundle-handoff-{content_format.lower()}.json"


def _review_digest(handoff: Dict[str, Any], bundle: Dict[str, Any],
                   project: Path, repo_root: Optional[Path]) -> str:
    from contentops.workflow.copy_review import RECORD, CopyReviewRequired, require_bundle

    try:
        if handoff.get("project_slug") != project.name:
            raise ValueError("handoff and review must name the same project")
        require_bundle(project, bundle, repo_root=repo_root or project,
                       account=handoff.get("account"), fmt=handoff.get("content_format"))
        receipt = (project / RECORD).resolve()
        if project.resolve() not in receipt.parents:
            raise ValueError("review receipt must be inside the project")
        context = {key: handoff.get(key) for key in (
            "account", "content_format", "project_slug", "platform", "host_capability",
            "bundle_path", "bundle_scope", "bundle_sha256", "source_map", "state", "blockers",
        )}
        return hashlib.sha256(receipt.read_bytes() + b"\0" +
                              _canonical(context).encode("utf-8")).hexdigest()
    except (CopyReviewRequired, ValueError, OSError, RuntimeError,
            TypeError, KeyError, PermissionError) as exc:
        raise HandoffError("BUNDLE_PRODUCTION_REVIEW_REQUIRED", str(exc)) from None


def verify_production_handoff(handoff: Dict[str, Any], *, project_dir: Path,
                               repo_root: Optional[Path] = None) -> Dict[str, Any]:
    """Revalidate approved inputs at the consumption boundary, not just when written."""
    project = Path(project_dir).resolve()
    if not handoff.get("bundle_path") or not handoff.get("bundle_scope"):
        raise HandoffError("HANDOFF_UNBOUND", "the handoff does not name its reviewed Bundle")
    expected = {VIDEO: READY_VIDEO, GRAPHIC_TEXT: READY_GRAPHIC}.get(handoff.get("content_format"))
    if (not expected or handoff.get("schema") != HANDOFF_SCHEMA or handoff.get("state") != expected
            or handoff.get("publish_authorized") is not False
            or handoff.get("production_ready") is not False):
        raise HandoffError("BUNDLE_NOT_CONSUMABLE", "a read-only plan or elevated handoff cannot produce")
    bundle = verify_bundle_unchanged(handoff, repo_root=repo_root, project_dir=project)
    problems = validate_bundle(bundle)
    if problems:
        raise HandoffError("BUNDLE_NOT_CONSUMABLE", "; ".join(problems))
    digest = _review_digest(handoff, bundle, project, repo_root)
    if digest != handoff.get("bundle_review_sha256"):
        raise HandoffError("BUNDLE_REVIEW_CHANGED", "rebuild the handoff from the current named review")
    if handoff.get("content_format") == VIDEO and handoff.get("blockers"):
        raise HandoffError("BUNDLE_PRODUCTION_BLOCKED", "the video handoff has production blockers")
    return bundle


def _write_record(project: Path, name: str, data: Dict[str, Any]) -> Path:
    from contentops.workflow.copy_review import _persist

    try:
        target = project / "receipts" / name
        _persist(target, data, project)
    except (OSError, ValueError) as exc:
        raise HandoffError("HANDOFF_WRITE_REFUSED", str(exc)) from None
    return target


def write_handoff(project_dir: Path, handoff: Dict[str, Any], *,
                  repo_root: Optional[Path] = None) -> Path:
    """Write the authoritative handoff only after the shared named review."""
    project = Path(project_dir).resolve()
    if handoff.get("schema") != HANDOFF_SCHEMA:
        raise HandoffError("HANDOFF_SCHEMA_INVALID", f"expected {HANDOFF_SCHEMA}")
    bundle = verify_bundle_unchanged(handoff, repo_root=repo_root, project_dir=project)
    problems = validate_bundle(bundle)
    if problems:
        raise HandoffError("BUNDLE_NOT_CONSUMABLE", "; ".join(problems))
    if handoff.get("content_format") == VIDEO and handoff.get("blockers"):
        raise HandoffError("BUNDLE_PRODUCTION_BLOCKED", "the video handoff has production blockers")
    digest = _review_digest(handoff, bundle, project, repo_root)
    return _write_record(project, handoff_filename(handoff.get("content_format")),
                         {**handoff, "bundle_review_sha256": digest})


def plan_filename(content_format: str) -> str:
    return handoff_filename(content_format).replace("bundle-handoff-", "bundle-plan-")


def write_review_plan(project_dir: Path, plan: Dict[str, Any], *,
                      repo_root: Optional[Path] = None) -> Path:
    """Persist a non-consumable plan for shared-copy preparation; separate path and state."""
    project = Path(project_dir).resolve()
    if plan.get("schema") != HANDOFF_SCHEMA or plan.get("project_slug") != project.name:
        raise HandoffError("HANDOFF_SCHEMA_INVALID", "plan must identify its target project")
    verify_bundle_unchanged(plan, repo_root=repo_root, project_dir=project)
    return _write_record(project, plan_filename(plan.get("content_format")), {
        **plan, "state": "REVIEW_PLAN_ONLY", "production_ready": False,
        "publish_authorized": False, "bundle_review_sha256": None,
    })


def load_bundle_for_handoff(path: Path) -> Dict[str, Any]:
    try:
        return load_bundle(Path(path))
    except BundleError as exc:
        raise HandoffError(exc.code, exc.detail) from None
