"""Where the pinned production engine actually lives, and in which layout.

Why this module exists
----------------------
Four call sites independently hardcoded ``.runtime/easel``: the graphic gate in
``scripts/production_gates.py``, ``make_content._render_article``,
``render_article.py`` and ``render_cards.py``. When the active engine moved to
``.runtime/easel-v030`` (layout ``skills/builtin``), that hardcoded path kept
pointing at the v0.2.1 rollback tree. A green graphic gate then proved the
*rollback* was installed, and the article renderer validated WeChat HTML with
the *rollback* ``gzh-design`` — the gate and the renderer could disagree about
which engine produced the artifact.

This module is the single decision: read the active pin, join its
repository-relative ``root`` onto the checkout, and carry the engine's
``layout`` so callers pass it to ``resolve_skill_dir`` instead of falling back
to "try openclaw, then builtin".

What it does not do
-------------------
It neither verifies bytes nor downloads anything. ``verify_easel_runtime.py``
proves content; this only says which directory production *should* use and
fails closed when the registry cannot decide.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from . import pins

DEFAULT_ROOT = Path(__file__).resolve().parents[3]


class RuntimeUnavailable(RuntimeError):
    """The active engine cannot be resolved to an on-disk directory."""


@dataclass(frozen=True)
class EngineRuntime:
    """The active engine's directory plus the skill layout it uses."""

    root: Path
    layout: str
    engine: pins.Engine

    def skill_scripts(self, skill_name: str) -> Path:
        """``<root>/skills/<layout>/<skill>/scripts`` for the active engine."""
        from .skill_paths import resolve_skill_dir

        return resolve_skill_dir(self.root, skill_name, layout=self.layout) / "scripts"


def resolve(root: Path | str | None = None) -> EngineRuntime:
    """Resolve the active engine for a checkout, or raise :class:`RuntimeUnavailable`."""
    base = Path(root) if root is not None else DEFAULT_ROOT
    try:
        engine = pins.active(base)
    except pins.PinError as exc:
        raise RuntimeUnavailable(str(exc)) from exc
    if not engine.root:
        raise RuntimeUnavailable(
            f"active engine {engine.engine_id!r} records no repository-relative root"
        )
    return EngineRuntime(root=(base / engine.root), layout=engine.layout, engine=engine)


def skill_scripts(skill_name: str, root: Path | str | None = None) -> Path:
    """Convenience: the scripts directory for one skill in the active engine."""
    return resolve(root).skill_scripts(skill_name)
