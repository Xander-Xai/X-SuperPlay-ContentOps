"""Single authority for the effective M5 motion backend (Issue #254 AC2, #550).

Issue #550 decoupled the video chain from any engine. The backend is an
explicit, registered engine name:

    explicit ``motion:none`` > explicit project backend > explicit intent
    backend > unset

Account DNA no longer selects an engine and can neither override nor block an
explicit choice. When nothing is chosen the resolver returns ``unset`` and the
pipeline does not pick for the operator. An unknown name is refused as
``ENGINE_UNKNOWN`` by the engine registry, not as a DNA conflict.

The backend is resolved once in preflight, recorded with a digest of its inputs
in ``receipts/m5-preflight.json``, and consumed as that record by the motion
stage. The stage never re-decides the backend, and a stale preflight record
blocks before any render or spend.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

from . import m5_account_dna

SCHEMA = "contentops.motion-backend/v1"
PREFLIGHT_RECEIPT = Path("receipts") / "m5-preflight.json"
MOTION_DISABLED_TOKENS = m5_account_dna.MOTION_DISABLED_TOKENS


def _token(value: Any) -> Optional[str]:
    """Normalize a ``motion`` string or ``{backend: ...}`` block to a token."""
    return m5_account_dna._motion_backend_token(value)


def _safe_project_file(
    project: Path,
    relative: Path,
    *,
    label: str,
    blocked_error: type[Exception],
) -> Path:
    """Return a project-local regular file path, refusing links/reparse points."""
    from contentops.easel.path_safety import is_linklike, linked_component

    base = Path(project).absolute()
    path = base / relative
    if (is_linklike(base) or linked_component(base, path) is not None
            or (path.exists() and not path.is_file())):
        raise blocked_error(
            f"MOTION_UNSAFE_PATH: {label} must be a project-local regular file")
    try:
        path.resolve().relative_to(base.resolve())
    except (OSError, ValueError, RuntimeError):
        raise blocked_error(
            f"MOTION_UNSAFE_PATH: {label} must be a project-local regular file") from None
    return path


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _read_intent(project: Path, *, blocked_error: type[Exception]) -> Dict[str, Any]:
    path = _safe_project_file(
        project, Path("receipts") / "production-intent.json",
        label="production intent", blocked_error=blocked_error)
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, RuntimeError):
        raise blocked_error(
            "MOTION_INTENT_UNREADABLE: production-intent.json is malformed") from None
    if not isinstance(payload, dict):
        raise blocked_error(
            "MOTION_INTENT_UNREADABLE: production-intent.json is malformed")
    return payload


def _project_yaml(project: Path, *, blocked_error: type[Exception] = ValueError) -> Dict[str, Any]:
    import yaml

    path = _safe_project_file(project, Path("project.yaml"), label="project.yaml",
                              blocked_error=blocked_error)
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise blocked_error(f"project.yaml is unreadable: {exc}") from None
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise blocked_error(f"project.yaml is invalid: {exc}") from None
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise blocked_error("project.yaml is invalid: top-level must be a mapping")
    return data


def _dna_backend(slug: str, repo_root: Path) -> Optional[str]:
    if not slug:
        return None
    payload = _read_json(Path(repo_root) / "config" / "accounts" / f"{slug}.json")
    if not isinstance(payload, dict) or (payload.get("pipeline") or "M5") != "M5":
        return None
    visual = payload.get("visual") or {}
    if not isinstance(visual, dict):
        return None
    motion = visual.get("motion") or {}
    profile = (motion.get("motion_profile") if isinstance(motion, dict) else None) or visual.get("motion_profile")
    return _token(profile.get("backend")) if isinstance(profile, dict) else None


def resolve_motion_backend(
    project: Path,
    repo_root: Path,
    *,
    config: Optional[Mapping[str, Any]] = None,
    intent: Optional[Mapping[str, Any]] = None,
    blocked_error: type[Exception] = ValueError,
) -> Dict[str, Any]:
    """Resolve the effective backend once, with a digest binding its inputs.

    Priority: explicit ``none`` (immutable human decision) > explicit project
    backend > explicit intent backend > unset. Account DNA is recorded for
    traceability only: it never selects, overrides or blocks an engine.
    Unknown names fail closed as ``ENGINE_UNKNOWN`` from the engine registry.
    """
    from contentops.media.animation_backend import normalize_backend
    from contentops.media.engine_registry import is_registered

    project = Path(project)
    yaml_data = _project_yaml(project, blocked_error=blocked_error)
    if intent is not None:
        if not isinstance(intent, Mapping):
            raise blocked_error("production intent must be an object")
        intent_data = dict(intent)
    else:
        intent_data = _read_intent(project, blocked_error=blocked_error)
    config_data = config if config is not None else yaml_data

    project_motion = _token(config_data.get("motion")) or _token(yaml_data.get("motion"))
    intent_motion = _token(intent_data.get("motion_backend"))
    slug = str(config_data.get("account_slug") or config_data.get("account_id")
               or intent_data.get("account_slug") or intent_data.get("account_id")
               or yaml_data.get("account_slug") or "")
    dna_motion = _dna_backend(slug, repo_root)

    # dna_motion is informational: it stays in the digest inputs so a receipt
    # shows what the account profile carried, but it no longer picks a backend.
    inputs = {
        "project_motion": project_motion,
        "intent_motion": intent_motion,
        "account_slug": slug,
        "dna_motion": dna_motion,
    }
    digest = hashlib.sha256(json.dumps(inputs, sort_keys=True, ensure_ascii=False,
                                       separators=(",", ":")).encode("utf-8")).hexdigest()
    base: Dict[str, Any] = {
        "schema": SCHEMA, "state": "READY", "effective_backend": None,
        "disabled": False, "source": "unset", "inputs_sha256": digest,
        "problems": [],
    }

    if MOTION_DISABLED_TOKENS.intersection(
            {token for token in (project_motion, intent_motion) if token}):
        return {**base, "disabled": True, "source": "explicit_none",
                "reason": "motion:none is an explicit human decision"}

    # Issue #550: account DNA no longer selects an engine. It is recorded so a
    # receipt still shows what the account profile said, and nothing more.
    base["dna_motion_recorded"] = dna_motion

    selected = project_motion
    source = "project_config"
    if not selected and intent_motion:
        selected, source = intent_motion, "intent"
    if not selected:
        return base

    normalized = normalize_backend(selected)
    if not normalized or not is_registered(normalized, repo_root):
        raise blocked_error(f"ENGINE_UNKNOWN: unsupported motion backend {selected!r}")
    return {**base, "effective_backend": normalized, "source": source,
            "dna_motion_recorded": dna_motion}


def load_preflight_backend(
    project: Path,
    repo_root: Path,
    *,
    config: Optional[Mapping[str, Any]] = None,
    intent: Optional[Mapping[str, Any]] = None,
    blocked_error: type[Exception] = ValueError,
) -> Optional[Dict[str, Any]]:
    """Return the preflight-recorded backend, or None when no preflight ran.

    A malformed, blocked or stale preflight receipt fails closed; the stage
    must never silently re-resolve a different backend after preflight
    approved one.
    """
    from contentops.media.engine_registry import is_registered

    path = _safe_project_file(project, PREFLIGHT_RECEIPT, label="preflight receipt",
                              blocked_error=blocked_error)
    if not path.exists():
        return None
    payload = _read_json(path)
    if payload is None:
        raise blocked_error("MOTION_PREFLIGHT_BLOCKED: preflight receipt is malformed")
    from contentops.workflow.m5_preflight import PREFLIGHT_SCHEMA

    if payload.get("schema") != PREFLIGHT_SCHEMA:
        raise blocked_error(
            "MOTION_PREFLIGHT_BLOCKED: preflight receipt schema is unsupported")
    if payload.get("problems"):
        raise blocked_error(
            "MOTION_PREFLIGHT_BLOCKED: preflight receipt records unresolved problems")
    checks = payload.get("checks")
    decision = checks.get("motion_backend") if isinstance(checks, dict) else None
    if payload.get("state") != "READY" or not isinstance(decision, dict) or decision.get("state") != "READY":
        raise blocked_error("MOTION_PREFLIGHT_BLOCKED: preflight did not approve a motion backend")
    effective = decision.get("effective_backend")
    if effective is not None and (not isinstance(effective, str)
                                  or not is_registered(effective, repo_root)):
        raise blocked_error(
            "MOTION_PREFLIGHT_BLOCKED: preflight recorded an unregistered motion engine")
    current = resolve_motion_backend(project, repo_root, config=config,
                                     intent=intent, blocked_error=blocked_error)
    if decision.get("inputs_sha256") != current["inputs_sha256"] or any(
            decision.get(field) != current.get(field)
            for field in ("schema", "disabled", "effective_backend", "source")):
        raise blocked_error(
            "MOTION_PREFLIGHT_STALE: motion decision changed after preflight; "
            "re-run preflight before rendering")
    return decision


def require_preflight_backend(
    project: Path,
    repo_root: Path,
    *,
    config: Optional[Mapping[str, Any]] = None,
    intent: Optional[Mapping[str, Any]] = None,
    blocked_error: type[Exception] = ValueError,
) -> Dict[str, Any]:
    """Fail closed when the preflight-recorded backend is missing or stale."""
    decision = load_preflight_backend(project, repo_root, config=config,
                                      intent=intent, blocked_error=blocked_error)
    if decision is None:
        raise blocked_error("MOTION_PREFLIGHT_REQUIRED: run M5 preflight before the motion stage")
    return decision
