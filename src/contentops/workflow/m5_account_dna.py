"""Account-DNA profile and policy helpers for M5 production.

These helpers read the repository's ``config/accounts/<slug>.json`` DNA through
an explicit ``repo_root`` and enforce the motion/bookend policies that must not
be silently re-enabled from account defaults. They carry no stage state and
perform no memoization, synthesis, or network access.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional


def _load_digital_presenter_profile(project_config: Dict[str, Any], *,
                                    repo_root: Path) -> Dict[str, Any]:
    """Load the enabled account avatar defaults without reading private media."""
    account_slug = str(project_config.get("account_slug") or project_config.get("account_id") or "")
    if not account_slug:
        return {}
    path = Path(repo_root) / "config" / "accounts" / f"{account_slug}.json"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    audio = payload.get("audio") if isinstance(payload, dict) else None
    profile = audio.get("digital_presenter") if isinstance(audio, dict) else None
    return profile if isinstance(profile, dict) and profile.get("enabled") is True else {}


#: Tokens that explicitly disable motion. A human answered ``motion: none``;
#: that decision is authoritative and account DNA must not re-enable it.
MOTION_DISABLED_TOKENS = frozenset({"none", "off", "disabled", "static"})


def _motion_backend_token(motion: Any) -> Optional[str]:
    """The backend token in a ``motion`` block, or the block itself as a string."""
    if isinstance(motion, str):
        return motion.strip().lower() or None
    if isinstance(motion, dict):
        value = str(motion.get("backend") or "").strip().lower()
        return value or None
    return None


def _declared_motion_none(project: Path, motion: Any) -> bool:
    """Whether motion was explicitly disabled in project.yaml or the intent.

    ``motion: none`` is a human decision, not a missing value. It is honoured
    both as ``motion: none`` and as ``motion: {backend: none}``, and the signed
    production intent carries the same authority when project.yaml has not
    materialised the block yet.
    """
    if _motion_backend_token(motion) in MOTION_DISABLED_TOKENS:
        return True
    try:
        intent = json.loads(
            (Path(project) / "receipts" / "production-intent.json")
            .read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return (str((intent or {}).get("motion_backend") or "").strip().lower()
            in MOTION_DISABLED_TOKENS)


def require_bookend_decision(profile: Optional[Dict[str, Any]], *,
                             provider: Optional[str] = None,
                             confirmed: bool = False,
                             confirmation: Optional[Dict[str, Any]] = None,
                             blocked_error: type[Exception] = RuntimeError) -> None:
    """Fail closed when a declared or requested digital-human bookend is unresolved.

    The account DNA is the authority: if it enables the presenter, a rejected
    or undecided bookend decision is a failed run, not a silently skipped
    opening. A caller that never asked for bookends (no DNA profile and no
    explicit provider) is unaffected.
    """
    declared = isinstance(profile, dict) and bool(profile)
    if not declared and provider != "minimax-h3":
        return
    if confirmed is True:
        return
    decision = str((confirmation or {}).get("decision") or "UNDECIDED")
    raise blocked_error(
        f"digital-human bookend decision {decision}: the account declares MiniMax H3 "
        "bookends, so the run cannot continue without an explicit CONFIRMED decision")


def _load_narration_profile(project_config: Dict[str, Any], *,
                            repo_root: Path) -> Dict[str, Any]:
    """Read the account's declared voice route and alias for M5 defaults."""
    account_slug = str(project_config.get("account_slug") or project_config.get("account_id") or "")
    if not account_slug:
        return {}
    path = Path(repo_root) / "config" / "accounts" / f"{account_slug}.json"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    audio = payload.get("audio") if isinstance(payload, dict) else None
    voice = audio.get("voice") if isinstance(audio, dict) else None
    return voice if isinstance(voice, dict) else {}


def _resolve_narration_defaults(project_config: Dict[str, Any], *,
                                repo_root: Path) -> Dict[str, Optional[str]]:
    """Translate account DNA provider hints into the normal M5 provider contract."""
    voice = _load_narration_profile(project_config, repo_root=repo_root)
    hint = str(voice.get("provider_hint") or "").strip()
    if not hint:
        return {"provider": None, "voice": None, "model": None}
    provider, _, model = hint.partition("/")
    provider = provider.strip().casefold()
    if provider in {"minimax_m_plan", "minimax", "minimax-speech"}:
        return {
            "provider": "minimax",
            "voice": str(voice.get("voice_alias") or "founder_primary_v1"),
            "model": model.strip() or "speech-2.8-hd",
        }
    return {"provider": provider, "voice": None, "model": model.strip() or None}


def _select_motion_backend(shot: Dict[str, Any], default: Optional[str], *,
                           blocked_error: type[Exception] = RuntimeError) -> Optional[str]:
    """Resolve per-shot MotionBackend without silently changing an explicit request."""
    from contentops.media.animation_backend import CLIP_BACKENDS, HUASHU_BACKENDS, normalize_backend
    selected = shot.get("motion_backend") or shot.get("backend") or default
    if selected is None:
        return None
    selected = normalize_backend(str(selected))
    allowed = set(HUASHU_BACKENDS) | set(CLIP_BACKENDS)
    if selected not in allowed:
        raise blocked_error(f"unsupported motion backend {selected!r}")
    return selected
