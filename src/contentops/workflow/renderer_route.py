"""Which renderer/composer the project route selects (Issue #550 T2).

The M5 pipeline no longer assumes Easel. The main chain is the engine-neutral
shot spec rendered by the selected shot-spec engine (HyperFrames 0.10.75 with
Pillow 12.3.0 + FFmpeg as the equivalent fallback) and composed by FFmpeg.
Easel v0.3.0 remains a registered optional composer and is used only when the
project opts in explicitly::

    compose:
      engine: easel

This module only resolves the route label; it grants no execution authority
and changes no gate. An unknown compose engine fails closed.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Mapping, Optional

COMPOSE_ENGINES = ("ffmpeg", "easel")
DEFAULT_COMPOSE_ENGINE = "ffmpeg"


class RendererRouteError(ValueError):
    """The project declares a renderer route this checkout cannot execute."""


def _read_config(project: Path, config: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    if isinstance(config, Mapping):
        return dict(config)
    try:
        import yaml

        path = Path(project) / "project.yaml"
        data = yaml.safe_load(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except Exception:  # noqa: BLE001 - unreadable config uses the default route
        data = {}
    return dict(data) if isinstance(data, Mapping) else {}


def resolve_compose_engine(project: Path, *, config: Optional[Mapping[str, Any]] = None,
                           blocked_error: type[Exception] = RendererRouteError) -> str:
    """Return ``ffmpeg`` (main chain default) or an explicit ``easel`` opt-in."""
    data = _read_config(project, config)
    compose = data.get("compose")
    if isinstance(compose, Mapping):
        value = compose.get("engine") or compose.get("compositor")
        if value is not None:
            name = str(value).strip().lower()
            if name not in COMPOSE_ENGINES:
                raise blocked_error(
                    f"COMPOSE_ENGINE_UNSUPPORTED: {value!r}; choose one of "
                    f"{', '.join(COMPOSE_ENGINES)}")
            return name
    return DEFAULT_COMPOSE_ENGINE


def recorded_renderer(project: Path, repo_root: Path, *,
                      config: Optional[Mapping[str, Any]] = None,
                      intent: Optional[Mapping[str, Any]] = None) -> str:
    """The engine name a storyboard/review receipt records.

    The effective motion backend when the operator selected one; otherwise the
    composer that builds the film from stills (``ffmpeg`` by default).
    """
    effective: Optional[str] = None
    try:
        from contentops.workflow import motion_backend

        decision = motion_backend.resolve_motion_backend(
            Path(project), Path(repo_root), config=config, intent=intent)
        if not decision.get("disabled"):
            effective = decision.get("effective_backend")
    except Exception:  # noqa: BLE001 - a receipt label never blocks the stage
        effective = None
    if effective:
        return str(effective)
    try:
        return resolve_compose_engine(Path(project), config=config)
    except Exception:  # noqa: BLE001 - fall back to the main-chain composer label
        return DEFAULT_COMPOSE_ENGINE
