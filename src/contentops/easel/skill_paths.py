"""Resolve Easel skills from the single v0.3 builtin layout."""

from pathlib import Path

#: Only v0.3.0 is declared now; its bundled skills live under ``skills/builtin``.
#: The retired v0.2.1 ``skills/openclaw`` layer is no longer resolved.
LAYERS = ("builtin",)


def resolve_skill_dir(runtime_root: Path, skill_name: str, *, layout: str | None = None) -> Path:
    """Return a skill directory from the declared Easel layout, without escaping root."""
    root = Path(runtime_root).resolve()
    if not skill_name or Path(skill_name).name != skill_name or skill_name in {".", ".."}:
        raise ValueError("invalid Easel skill name")
    if layout is not None and layout not in LAYERS:
        raise ValueError(f"unknown Easel skill layout {layout!r}; expected one of {LAYERS}")
    layers = (layout,) if layout else LAYERS
    for layer in layers:
        candidate = root / "skills" / layer / skill_name
        if candidate.is_dir() and candidate.resolve().is_relative_to(root):
            return candidate
    tried = ", ".join(f"skills/{layer}" for layer in layers)
    raise FileNotFoundError(f"Easel skill {skill_name!r} not found under {tried} in {root}")
