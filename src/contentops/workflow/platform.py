"""Platform constraints: local execution limits, not platform authority.

The registry says which platforms exist; it does not say what a cut may look
like on each one. This module supplies the local, conservative execution limits
a project needs before it is rendered: aspect ratio, a maximum sensible
duration, and a caption ceiling. They are **local policy**, not a claim about
what a platform accepts.

An unknown platform fails closed. A target that contradicts the limits is
refused rather than silently coerced.

What is not claimed
-------------------
A passing check does not mean the platform will accept the upload, and it does
not grant posting authority. Publication remains manual and separately
authorized.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, Optional

from .contract import WorkflowError

SCHEMA = "contentops.platform-constraints/v1"

#: Conservative local defaults. These are chosen limits, not platform facts.
# Graphic/editorial reference limits retain their historical policy.
# Video canvas/duration have one owner: video-platforms.yaml plus account DNA.
DEFAULT_CONSTRAINTS: Dict[str, Dict[str, Any]] = {
    "wechat_official_account": {"aspect_ratio": "3:4", "max_duration_s": 600, "caption_max_chars": 2000},
    "wechat_article": {"aspect_ratio": "3:4", "max_duration_s": 600, "caption_max_chars": 2000},
    "zhihu": {"aspect_ratio": "16:9", "max_duration_s": 600, "caption_max_chars": 2000},
    "csdn": {"aspect_ratio": "16:9", "max_duration_s": 600, "caption_max_chars": 2000},
    "x": {"aspect_ratio": "16:9", "max_duration_s": 140, "caption_max_chars": 280},
}
# These are editorial caption budgets, not official platform description limits.
VIDEO_COPY_BUDGETS = {"douyin": 80, "xiaohongshu_video": 1000, "bilibili": 200,
                      "shipinhao": 80, "kuaishou": 80, "youtube": 5000}

#: Registry rows use split ids for a platform with two content forms.
#: Xiaohongshu is video-only since 2026-11-09 (operator instruction); the
#: graphic row and its workflow were removed from the repository.
REGISTRY_ALIASES = {
    "xiaohongshu": ("xiaohongshu_video",),
    "wechat_channels": ("shipinhao",),
    "wechat_official_account": ("wechat_article",),
}

ASPECTS = ("9:16", "3:4", "16:9", "1:1")


def constraints_for(platform: str, registry_path: Optional[Path] = None,
                    *, account: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Use the same local video spec and native-slot geometry as the producer.

    A generic spec remains a planning reference only. A current account must
    explicitly declare the platform; Kuaishou is a spec-only local channel.
    """
    from contentops.platforms import video_package, video_specs
    from contentops.platforms.adaptation import _slot_spec, AdaptationError
    from contentops.accounts import video_duration_range
    key = str(platform or "").strip().lower()
    if not key:
        raise WorkflowError("PLATFORM_MISSING", "a target platform is required")
    pid = video_package.canonical_platform(key)
    if pid:
        rules = video_specs.rules(pid)
        base = {"aspect_ratio": rules["aspect_required"],
                "max_duration_s": rules["max_duration_s"],
                "caption_max_chars": VIDEO_COPY_BUDGETS[pid]}
        if account is not None:
            try:
                slot = _slot_spec(account, pid)
                low, high = video_duration_range(account)
            except (AdaptationError, ValueError, TypeError, KeyError) as exc:
                raise WorkflowError("PLATFORM_ACCOUNT_TARGET", str(exc)) from None
            base.update(aspect_ratio=slot["aspect_ratio"], min_duration_s=low,
                        max_duration_s=min(high, float(base["max_duration_s"])),
                        native_slot_support="LOCAL_ONLY")
        else:
            base["native_slot_support"] = "SPEC_REFERENCE_ONLY"
        # A specification-only video channel cannot be promoted to a registry
        # row or accepted as an actual draft channel by planning it.
        check_registry = video_specs.spec(pid).get("registry_row") is True
    elif key in DEFAULT_CONSTRAINTS:
        if account is not None:
            raise WorkflowError("PLATFORM_ACCOUNT_TARGET", "a VIDEO account design requires a declared video target")
        base = dict(DEFAULT_CONSTRAINTS[key])
        check_registry = True
    else:
        raise WorkflowError("PLATFORM_UNKNOWN", f"{key!r} has no local constraint profile")
    if registry_path is not None and check_registry:
        try:
            data = json.loads(Path(registry_path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = None
        if isinstance(data, dict):
            rows = data.get("platforms") or data.get("entries") or []
            if isinstance(rows, list) and rows:
                ids = {str(row.get("platform_id") or row.get("id") or row.get("platform") or "").lower()
                       for row in rows if isinstance(row, dict)}
                accepted = {pid or key, key} | set(REGISTRY_ALIASES.get(key, ()))
                if not (accepted & ids):
                    raise WorkflowError("PLATFORM_NOT_REGISTERED", f"{key!r} is absent from the registry")
    return {"schema": SCHEMA, "platform": pid or key, **base,
            "authority": "local execution limit only; not platform acceptance or posting authority",
            "production_ready": False, "publish_authorized": False}


def validate_target(target: Dict[str, Any], constraints: Dict[str, Any]) -> Dict[str, Any]:
    """Check a project target against the chosen platform constraints."""
    if not isinstance(target, dict):
        raise WorkflowError("PLATFORM_TARGET", "target must be an object")
    aspect = str(target.get("aspect_ratio") or constraints.get("aspect_ratio"))
    if aspect not in ASPECTS:
        raise WorkflowError("PLATFORM_ASPECT", f"aspect {aspect!r} is not supported locally")
    if aspect != constraints.get("aspect_ratio"):
        raise WorkflowError(
            "PLATFORM_ASPECT_MISMATCH",
            f"target {aspect} does not match the {constraints.get('platform')} profile {constraints.get('aspect_ratio')}",
        )
    try:
        duration = float(target.get("duration_target_sec"))
    except (TypeError, ValueError):
        raise WorkflowError("PLATFORM_DURATION", "duration_target_sec must be numeric")
    if (not math.isfinite(duration) or duration <= 0 or duration < float(constraints.get("min_duration_s", 0))
            or duration > float(constraints.get("max_duration_s"))):
        raise WorkflowError(
            "PLATFORM_DURATION",
            f"{duration}s is outside the local {constraints.get('min_duration_s', 0)}–{constraints.get('max_duration_s')}s range",
        )
    return {"aspect_ratio": aspect, "duration_target_sec": duration}
