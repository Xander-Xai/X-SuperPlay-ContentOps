"""Master-chain capability contract and single-renderer guard (ADR-026, ADR-029).

Loads ``config/media/video-master-chain.json`` and validates that its declared
episode renderer and HyperFrames pin match both :mod:`hyperframes_runtime`
(``VERSION``) and the npm pin in ``extensions/hyperframes-composer/package.json``.
Any drift or off-chain renderer request fails closed.

The canonical SHA-256 of the validated profile is written into the v2 compose
receipt so downstream audits can prove which master-chain capability contract
produced the bytes.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from contentops.media.hyperframes_runtime import VERSION as HF_VERSION

PROFILE_SCHEMA = "contentops.video-master-chain/v1"
DEFAULT_PROFILE_PATH = (
    Path(__file__).resolve().parents[3] / "config" / "media" / "video-master-chain.json"
)

__all__ = [
    "PROFILE_SCHEMA",
    "DEFAULT_PROFILE_PATH",
    "MasterChainProfileError",
    "load_master_chain_profile",
    "profile_sha256",
    "assert_master_chain_backend",
]


# Re-export nothing else; module keeps only stdlib + hyperframes_runtime pins.


class MasterChainProfileError(ValueError):
    """A master-chain profile or backend request failed validation."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"[{code}] {detail}")
        self.code = code
        self.detail = detail


def _require_mapping(value: Any, name: str) -> dict:
    if not isinstance(value, dict):
        raise MasterChainProfileError(
            "MASTER_CHAIN_PROFILE_INVALID", f"{name} must be an object")
    return value


def _finite_number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise MasterChainProfileError(
            "MASTER_CHAIN_PROFILE_INVALID", f"{name} must be a number")
    f = float(value)
    if f != f or f in (float("inf"), float("-inf")):
        raise MasterChainProfileError(
            "MASTER_CHAIN_PROFILE_INVALID", f"{name} must be finite")
    return f


def _validate_profile(data: Any, repo_root: Path) -> dict:
    p = _require_mapping(data, "profile")
    if p.get("schema") != PROFILE_SCHEMA:
        raise MasterChainProfileError(
            "MASTER_CHAIN_PROFILE_INVALID",
            f"schema must be {PROFILE_SCHEMA!r}, got {p.get('schema')!r}",
        )
    if not str(p.get("contract_version") or "").strip():
        raise MasterChainProfileError(
            "MASTER_CHAIN_PROFILE_INVALID", "contract_version is required")

    mc = _require_mapping(p.get("master_chain"), "master_chain")
    version = mc.get("hyperframes_version")
    if mc.get("renderer") != "hyperframes" or version != HF_VERSION:
        raise MasterChainProfileError(
            "MASTER_CHAIN_PROFILE_PIN_MISMATCH",
            f"master_chain must pin hyperframes {HF_VERSION}, got "
            f"{mc.get('renderer')!r} {version!r}",
        )

    pkg_path = (repo_root / "extensions" / "hyperframes-composer" / "package.json")
    try:
        pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
        deps = _require_mapping(pkg.get("dependencies"), "package.json dependencies")
        npm_pin = deps.get("hyperframes")
    except (OSError, ValueError) as exc:
        raise MasterChainProfileError(
            "MASTER_CHAIN_PROFILE_PIN_MISMATCH",
            f"cannot read pinned hyperframes-composer package.json: {exc}",
        ) from exc
    if npm_pin != HF_VERSION:
        raise MasterChainProfileError(
            "MASTER_CHAIN_PROFILE_PIN_MISMATCH",
            f"package.json pins hyperframes {npm_pin!r}, expected {HF_VERSION}",
        )

    audio = _require_mapping(p.get("audio"), "audio")
    for k in ("integrated_lufs", "true_peak_dbtp", "loudnorm_filter_tp_dbtp", "lra", "tolerance_lu"):
        _finite_number(audio.get(k), f"audio.{k}")
    delivery = _require_mapping(p.get("delivery"), "delivery")
    for k in ("pix_fmt", "color_primaries", "color_transfer", "color_space",
              "video_codec", "video_encoder", "audio_codec", "audio_encoder"):
        if not isinstance(delivery.get(k), str) or not delivery[k].strip():
            raise MasterChainProfileError(
                "MASTER_CHAIN_PROFILE_INVALID", f"delivery.{k} must be a non-empty string")
    if not isinstance(delivery.get("faststart"), bool):
        raise MasterChainProfileError(
            "MASTER_CHAIN_PROFILE_INVALID", "delivery.faststart must be boolean")
    _finite_number(delivery.get("audio_sample_rate"), "delivery.audio_sample_rate")
    if _finite_number(delivery.get("duration_tolerance_s"), "delivery.duration_tolerance_s") <= 0:
        raise MasterChainProfileError(
            "MASTER_CHAIN_PROFILE_INVALID", "delivery.duration_tolerance_s must be positive")
    _require_mapping(p.get("layout"), "layout")
    director = _require_mapping(p.get("director"), "director")
    if set(director.get("camera_moves") or []) != {"push", "pull", "pan", "hold"}:
        raise MasterChainProfileError(
            "MASTER_CHAIN_PROFILE_INVALID", "director.camera_moves must be push/pull/pan/hold")
    vq = _require_mapping(p.get("visual_qc"), "visual_qc")
    if vq.get("source") != "suggested" or not isinstance(vq.get("hard_gate"), bool):
        raise MasterChainProfileError(
            "MASTER_CHAIN_PROFILE_INVALID",
            "visual_qc must declare source='suggested' and boolean hard_gate")
    for k in ("max_static_span_s", "max_single_frame_pops", "max_blue_purple_ratio",
              "min_active_ratio", "static_mad_threshold", "pop_mad_threshold",
              "hard_cut_mad_threshold", "max_hard_cut_rate_per_min"):
        _finite_number(vq.get(k), f"visual_qc.{k}")
    forbidden = p.get("forbidden_off_chain_engines")
    if not isinstance(forbidden, list) or not forbidden:
        raise MasterChainProfileError(
            "MASTER_CHAIN_PROFILE_INVALID",
            "forbidden_off_chain_engines must be a non-empty list")
    return p


def load_master_chain_profile(
    path: Path | str | None = None,
    *,
    repo_root: Path | str | None = None,
) -> dict:
    """Load and validate the master-chain profile; never returns a cached dict."""
    target = Path(path) if path is not None else DEFAULT_PROFILE_PATH
    if repo_root is None:
        root = DEFAULT_PROFILE_PATH.parents[2]
    else:
        root = Path(repo_root).resolve()
        if path is None:
            target = root / "config" / "media" / "video-master-chain.json"
    try:
        raw = target.read_text(encoding="utf-8")
        data = json.loads(raw)
    except (OSError, ValueError) as exc:
        raise MasterChainProfileError(
            "MASTER_CHAIN_PROFILE_INVALID",
            f"cannot read {target.name}: {exc}",
        ) from exc
    return _validate_profile(data, Path(root).resolve())


def profile_sha256(profile: dict) -> str:
    """Canonical SHA-256 over sorted, compact UTF-8 JSON of the profile."""
    if not isinstance(profile, dict):
        raise MasterChainProfileError(
            "MASTER_CHAIN_PROFILE_INVALID", "profile must be a dict")
    payload = json.dumps(
        profile, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def assert_master_chain_backend(
    backend: str,
    *,
    version: str | None = None,
) -> str:
    """Allow only the pinned HyperFrames episode renderer; else raise.

    Raises :class:`MasterChainProfileError` with ``code == 'OFF_MAIN_CHAIN_ENGINE'``
    for every off-chain renderer (Manim, Motion Canvas, Huashu, Remotion-as-renderer,
    Easel assembly, Pillow-FFmpeg renderers, unknown engines) and for an
    unpinned HyperFrames version.
    """
    token = str(backend or "").strip().lower()
    if token != "hyperframes" or (version is not None and version != HF_VERSION):
        raise MasterChainProfileError(
            "OFF_MAIN_CHAIN_ENGINE",
            f"backend {backend!r} (version={version!r}) is not the master chain; "
            f"sole episode renderer is hyperframes {HF_VERSION}",
        )
    return token
