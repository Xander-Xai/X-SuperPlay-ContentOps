"""Single authority for the effective M5 motion backend (Issue #254 AC2).

Explicit ``motion:none`` is a human decision, not a missing value: it dominates
account DNA and defaults. The backend is resolved once in preflight, recorded
with a digest of its inputs in ``receipts/m5-preflight.json``, and consumed as
that record by the motion stage. The stage never re-decides the backend from
account DNA, and a stale preflight record blocks before any render or spend.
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


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _project_yaml(project: Path, *, blocked_error: type[Exception] = ValueError) -> Dict[str, Any]:
    import yaml

    try:
        data = yaml.safe_load((Path(project) / "project.yaml").read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise blocked_error(f"project.yaml is invalid: {exc}") from None
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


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
    backend > account DNA > intent backend > unset. Unsupported backends and
    ad-hoc Huashu engine swaps fail closed.
    """
    from contentops.media.animation_backend import (
        CLIP_BACKENDS,
        HUASHU_BACKENDS,
        normalize_backend,
    )

    project = Path(project)
    yaml_data = _project_yaml(project, blocked_error=blocked_error)
    intent_data = intent if intent is not None else (
        _read_json(project / "receipts" / "production-intent.json") or {})
    config_data = config if config is not None else yaml_data

    project_motion = _token(config_data.get("motion")) or _token(yaml_data.get("motion"))
    intent_motion = _token(intent_data.get("motion_backend"))
    slug = str(config_data.get("account_slug") or config_data.get("account_id")
               or intent_data.get("account_slug") or intent_data.get("account_id")
               or yaml_data.get("account_slug") or "")
    dna_motion = _dna_backend(slug, repo_root)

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

    selected = project_motion
    source = "project_config"
    if not selected and dna_motion:
        selected, source = dna_motion, "account_dna"
    if not selected and intent_motion:
        selected, source = intent_motion, "intent"
    if not selected:
        return base

    allowed = set(HUASHU_BACKENDS) | set(CLIP_BACKENDS)
    normalized = normalize_backend(selected)
    if normalized not in allowed:
        raise blocked_error(f"unsupported motion backend {selected!r}")
    dna_norm = normalize_backend(dna_motion) if dna_motion else None
    if normalized in HUASHU_BACKENDS and dna_norm in HUASHU_BACKENDS:
        if normalized != dna_norm:
            raise blocked_error(
                f"MOTION_DNA_CONFLICT: project motion backend {selected!r} "
                f"does not match account DNA {dna_motion!r}")
    return {**base, "effective_backend": normalized, "source": source}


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
    from contentops.media.animation_backend import CLIP_BACKENDS, HUASHU_BACKENDS

    path = Path(project) / PREFLIGHT_RECEIPT
    if not path.exists():
        return None
    payload = _read_json(path)
    if payload is None:
        raise blocked_error("MOTION_PREFLIGHT_BLOCKED: preflight receipt is malformed")
    checks = payload.get("checks")
    decision = checks.get("motion_backend") if isinstance(checks, dict) else None
    if payload.get("state") != "READY" or not isinstance(decision, dict) or decision.get("state") != "READY":
        raise blocked_error("MOTION_PREFLIGHT_BLOCKED: preflight did not approve a motion backend")
    allowed = set(HUASHU_BACKENDS) | set(CLIP_BACKENDS)
    effective = decision.get("effective_backend")
    if effective is not None and (not isinstance(effective, str) or effective not in allowed):
        raise blocked_error(
            "MOTION_PREFLIGHT_BLOCKED: preflight recorded an unsupported motion backend")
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
