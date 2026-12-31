"""Pluggable video-engine registry (Issue #550 decoupling).

The video chain no longer picks an engine from account DNA. Engines are
entries in this registry, each with the same three-verb contract:

    probe(engine)                -> {available, version, runtime_facts, note}
    render(shot_spec, out_dir)   -> receipt (contentops.engine-receipt/v1)
    compose(clips, audio, subs)  -> receipt (contentops.engine-receipt/v1)

The registry is the only authority for whether an engine name is known. An
unknown name raises ``ENGINE_UNKNOWN``; it is never refused because an account
profile names a different engine.

Extending the registry needs no change to this module: call
``register_engine()`` or drop a JSON declaration into ``config/engines/`` (a
host- or experiment-specific plug-in). Nothing here grants execution or
publication authorisation: no engine may set ``production_ready``.
"""
from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

REGISTRY_SCHEMA = "contentops.engine-registry/v1"
RECEIPT_SCHEMA = "contentops.engine-receipt/v1"
PROBE_SCHEMA = "contentops.engine-probe/v1"
EXTERNAL_DECLARATION_DIR = Path("config") / "engines"

#: Contracts an engine can declare.
CONTRACTS = ("clip", "shot-spec", "compose")

_ALIASES = {
    "art-motion": "huashu-art-motion",
    "motion": "huashu-motion",
    "remotion-skills": "remotion",
    "pillow": "pillow-ffmpeg",
    "pillow+ffmpeg": "pillow-ffmpeg",
    "ffmpeg-pillow": "pillow-ffmpeg",
    "hf": "hyperframes",
}


class EngineError(RuntimeError):
    """A refused engine operation; ``code`` is the machine-readable reason."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class EngineSpec:
    """One engine entry. ``probe_key`` selects a built-in probe implementation."""

    name: str
    kind: str            # clip | film | inline | compose
    family: str          # huashu | clip | html | native | compose | external
    contract: str        # clip | shot-spec | compose
    entry: Optional[str] = None
    version: Optional[str] = None
    probe_key: Optional[str] = None
    source: str = "builtin"
    notes: str = ""
    metadata: Mapping[str, Any] = field(default_factory=dict)


_BUILTIN: Tuple[EngineSpec, ...] = (
    EngineSpec("huashu-art-motion", "clip", "huashu", "clip",
               "scripts/huashu_motion_adapter.py", "1.2.0", "huashu_art_motion"),
    EngineSpec("huashu-motion", "film", "huashu", "clip",
               "scripts/huashu_motion_backend.py", "0.3.1", "huashu_motion"),
    EngineSpec("remotion", "clip", "clip", "clip",
               "scripts/animation_render.py", "4.0.551", "remotion"),
    EngineSpec("manim", "clip", "clip", "clip",
               "scripts/manim_render.py", "0.22.1", "manim"),
    EngineSpec("motion-canvas", "clip", "clip", "clip",
               "scripts/motion_canvas_adapter.py", "3.17.2", "motion_canvas"),
    EngineSpec("hyperframes", "film", "html", "shot-spec",
               "scripts/engine_render.py", None, "hyperframes",
               metadata={"adapter": "hyperframes"}),
    # Remotion as a shot-spec film engine. The ``remotion`` entry above stays
    # the clip-plan template engine (animation_backend); this entry is the
    # same runtime driving the engine-neutral shot spec (scripts/engine_render).
    EngineSpec("remotion-film", "film", "clip", "shot-spec",
               "scripts/engine_render.py", "4.0.551", "remotion",
               metadata={"adapter": "remotion-film"}),
    EngineSpec("pillow-ffmpeg", "inline", "native", "shot-spec",
               "scripts/engine_render.py", None, "pillow_ffmpeg",
               metadata={"adapter": "pillow-ffmpeg"}),
    EngineSpec("easel", "compose", "compose", "compose",
               "scripts/assemble_easel.py", "0.3.0", "easel",
               metadata={"adapter": "easel"}),
    EngineSpec("ffmpeg", "compose", "compose", "compose",
               "scripts/engine_render.py", None, "ffmpeg",
               metadata={"adapter": "ffmpeg"}),
)

_REGISTRY: Dict[str, EngineSpec] = {spec.name: spec for spec in _BUILTIN}
_EXTERNAL_LOADED_FOR: set[str] = set()


def normalize_engine(value: Optional[str]) -> Optional[str]:
    """Lower-case an engine token and resolve the historical short aliases."""
    if value is None:
        return None
    text = str(value).strip().lower()
    if not text:
        return None
    return _ALIASES.get(text, text)


def register_engine(spec: EngineSpec, *, replace: bool = False) -> EngineSpec:
    """Add an engine to the registry (extension point for new/external engines)."""
    if not isinstance(spec, EngineSpec) or not spec.name:
        raise EngineError("ENGINE_INVALID", "an engine spec needs a name")
    name = normalize_engine(spec.name) or ""
    if spec.contract not in CONTRACTS:
        raise EngineError("ENGINE_INVALID", f"{name}: unknown contract {spec.contract!r}")
    if name in _REGISTRY and not replace:
        raise EngineError("ENGINE_DUPLICATE", f"engine {name!r} is already registered")
    stored = EngineSpec(**{**spec.__dict__, "name": name})
    _REGISTRY[name] = stored
    return stored


def unregister_engine(name: str) -> Optional[EngineSpec]:
    """Remove an engine (used by tests and by experiment plug-ins)."""
    return _REGISTRY.pop(normalize_engine(name) or "", None)


def _declaration_to_spec(payload: Mapping[str, Any], origin: Path) -> EngineSpec:
    name = normalize_engine(payload.get("name")) or ""
    contract = str(payload.get("contract") or "").strip().lower()
    if not name or contract not in CONTRACTS:
        raise EngineError("ENGINE_INVALID",
                          f"{origin.name}: engine declaration needs name and contract")
    return EngineSpec(
        name=name,
        kind=str(payload.get("kind") or "clip"),
        family=str(payload.get("family") or "external"),
        contract=contract,
        entry=payload.get("entry"),
        version=payload.get("version"),
        probe_key=str(payload.get("probe_key") or "external"),
        source=f"declaration:{origin.name}",
        notes=str(payload.get("notes") or ""),
        metadata={k: v for k, v in payload.items()
                  if k not in {"name", "kind", "family", "contract", "entry",
                               "version", "notes"}},
    )


def load_external_engines(repo_root: Optional[Path | str] = None) -> List[EngineSpec]:
    """Load ``config/engines/*.json`` declarations once per root.

    A declaration is data only: it registers the engine's identity, contract
    and entry script. It cannot change any gate (paid provider, publication,
    human review, rights).
    """
    root = Path(repo_root) if repo_root is not None else Path(__file__).resolve().parents[3]
    key = str(root.resolve())
    if key in _EXTERNAL_LOADED_FOR:
        return []
    _EXTERNAL_LOADED_FOR.add(key)
    loaded: List[EngineSpec] = []
    folder = root / EXTERNAL_DECLARATION_DIR
    if not folder.is_dir():
        return loaded
    for path in sorted(folder.glob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(payload, dict):
            continue
        try:
            spec = _declaration_to_spec(payload, path)
        except EngineError:
            continue
        if spec.name in _REGISTRY:
            continue
        _REGISTRY[spec.name] = spec
        loaded.append(spec)
    return loaded


def registered_engines(repo_root: Optional[Path | str] = None) -> Tuple[EngineSpec, ...]:
    if repo_root is not None:
        load_external_engines(repo_root)
    return tuple(_REGISTRY.values())


def registered_names(repo_root: Optional[Path | str] = None) -> Tuple[str, ...]:
    return tuple(spec.name for spec in registered_engines(repo_root))


def clip_contract_names(repo_root: Optional[Path | str] = None) -> Tuple[str, ...]:
    """Names whose contract is the legacy clip-plan (``animation_backend``)."""
    return tuple(spec.name for spec in registered_engines(repo_root)
                 if spec.contract == "clip")


def get_engine(name: Optional[str], repo_root: Optional[Path | str] = None) -> Optional[EngineSpec]:
    if name is None:
        return None
    if repo_root is not None:
        load_external_engines(repo_root)
    return _REGISTRY.get(normalize_engine(name) or "")


def is_registered(name: Optional[str], repo_root: Optional[Path | str] = None) -> bool:
    return get_engine(name, repo_root) is not None


def require_engine(name: Optional[str], repo_root: Optional[Path | str] = None) -> EngineSpec:
    spec = get_engine(name, repo_root)
    if spec is None:
        raise EngineError(
            "ENGINE_UNKNOWN",
            f"unsupported motion backend {name!r}: not in the engine registry "
            f"({', '.join(registered_names(repo_root))})")
    return spec


# ---------------------------------------------------------------- probes ----

def _env_path(*names: str) -> Optional[Path]:
    for name in names:
        value = os.environ.get(name)
        if value and Path(value).exists():
            return Path(value)
    return None


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _package_version_beside(entry: Path) -> Optional[str]:
    """Walk up from a package entry looking for its package.json version."""
    for parent in [entry, *entry.parents][:6]:
        payload = _read_json(parent / "package.json")
        if payload and isinstance(payload.get("version"), str):
            return str(payload["version"])
    return None


def _probe_pillow_ffmpeg(repo_root: Path) -> Dict[str, Any]:
    facts: Dict[str, Any] = {}
    try:
        import PIL  # noqa: F401
        facts["pillow"] = getattr(PIL, "__version__", "unknown")
        pillow = True
    except Exception:  # noqa: BLE001 - an import probe reports absence, not a crash
        facts["pillow"] = None
        pillow = False
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    facts["ffmpeg"] = bool(ffmpeg)
    facts["ffprobe"] = bool(ffprobe)
    available = bool(pillow and ffmpeg and ffprobe)
    return {
        "available": available,
        "version": facts.get("pillow"),
        "runtime_facts": facts,
        "note": "" if available else "Pillow and ffmpeg/ffprobe are required on PATH",
    }


def _probe_ffmpeg(repo_root: Path) -> Dict[str, Any]:
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    available = bool(ffmpeg and ffprobe)
    return {
        "available": available,
        "version": None,
        "runtime_facts": {"ffmpeg_on_path": bool(ffmpeg), "ffprobe_on_path": bool(ffprobe)},
        "note": "" if available else "ffmpeg/ffprobe not found on PATH",
    }


def _probe_hyperframes(repo_root: Path) -> Dict[str, Any]:
    cli = _env_path("CONTENTOPS_HYPERFRAMES_CLI", "HYPERFRAMES_CLI")
    facts: Dict[str, Any] = {"cli_from_env": bool(cli)}
    version = None
    if cli is not None:
        version = _package_version_beside(cli)
        facts["cli_package_version"] = version
    facts["node_on_path"] = bool(shutil.which("node"))
    facts["browser_from_env"] = bool(os.environ.get("CONTENTOPS_HYPERFRAMES_BROWSER")
                                     or os.environ.get("HYPERFRAMES_BROWSER_PATH"))
    gsap = os.environ.get("CONTENTOPS_GSAP_FILE")
    facts["gsap_file_present"] = bool(gsap and Path(gsap).is_file())
    font = os.environ.get("CONTENTOPS_FONT_FILE")
    font_path = Path(font) if font else (Path(os.environ.get("WINDIR", "C:/Windows"))
                                         / "Fonts" / "NotoSansSC-VF.ttf")
    facts["font_file_present"] = bool(font_path.is_file())
    # The renderer needs the CLI, node, the GSAP timeline library and a CJK
    # font. The Round 2 probe ignored GSAP, so preflight said available and the
    # render failed later with RUNTIME_MISSING (Audit 2).
    missing = []
    if not cli:
        missing.append("CONTENTOPS_HYPERFRAMES_CLI")
    if not facts["node_on_path"]:
        missing.append("node")
    if not facts["gsap_file_present"]:
        missing.append("CONTENTOPS_GSAP_FILE")
    if not facts["font_file_present"]:
        missing.append("CONTENTOPS_FONT_FILE")
    available = not missing
    return {
        "available": available,
        "version": version,
        "runtime_facts": facts,
        "note": ("HyperFrames runtime ready (CLI, node, GSAP, font)"
                 if available else
                 "HyperFrames is missing required dependencies: " + ", ".join(missing)),
    }


def _probe_remotion(repo_root: Path) -> Dict[str, Any]:
    root = _env_path("CONTENTOPS_REMOTION_ROOT")
    facts: Dict[str, Any] = {"root_from_env": bool(root)}
    version = None
    entry = None
    if root is not None:
        facts["node_modules"] = (root / "node_modules").is_dir()
        payload = _read_json(root / "package.json")
        if payload:
            deps = payload.get("dependencies") or {}
            version = (deps.get("remotion") or deps.get("@remotion/cli"))
        cli = root / "node_modules" / "@remotion" / "cli" / "remotion-cli.js"
        entry = cli.is_file()
        facts["cli_present"] = entry
    facts["node_on_path"] = bool(shutil.which("node"))
    available = bool(root and facts.get("node_modules") and entry and facts["node_on_path"])
    return {
        "available": available,
        "version": version,
        "runtime_facts": facts,
        "note": ("remotion runtime root from CONTENTOPS_REMOTION_ROOT" if available
                 else "set CONTENTOPS_REMOTION_ROOT to an installed Remotion 4.0.551 tree"),
    }


def _probe_manim(repo_root: Path) -> Dict[str, Any]:
    python = _env_path("CONTENTOPS_MANIM_PYTHON")
    facts: Dict[str, Any] = {"venv_python_from_env": bool(python)}
    version = None
    if python is not None:
        for info in sorted((python.parent.parent / "Lib" / "site-packages").glob("manim-*.dist-info")):
            stem = info.name[:-len(".dist-info")] if info.name.endswith(".dist-info") else info.name
            version = stem.partition("-")[2] or None
            break
        facts["manim_metadata"] = version
    return {
        "available": bool(python),
        "version": version,
        "runtime_facts": facts,
        "note": ("isolated manim venv from CONTENTOPS_MANIM_PYTHON" if python
                 else "set CONTENTOPS_MANIM_PYTHON to the isolated Manim venv interpreter"),
    }


def _probe_motion_canvas(repo_root: Path) -> Dict[str, Any]:
    root = _env_path("CONTENTOPS_MOTION_CANVAS_ROOT")
    facts: Dict[str, Any] = {"root_from_env": bool(root),
                             "export_mode": "EDITOR_EXPORT_REQUIRED"}
    return {
        "available": False,
        "version": "3.17.2" if root else None,
        "runtime_facts": facts,
        "note": "Motion Canvas has no headless CLI; video export requires the editor",
    }


def _probe_huashu_art_motion(repo_root: Path) -> Dict[str, Any]:
    found = None
    version = None
    try:
        import sys
        src = repo_root / "src"
        if str(src) not in sys.path:
            sys.path.insert(0, str(src))
        from contentops.media.huashu_runtime import find_runtime
        found = find_runtime(repo_root)
        skill = Path(found) / "SKILL.md"
        if skill.is_file():
            for line in skill.read_text(encoding="utf-8", errors="ignore").splitlines()[:60]:
                if line.strip().lower().startswith("version:"):
                    version = line.split(":", 1)[1].strip().strip("\"'")
                    break
    except Exception:  # noqa: BLE001 - probe reports absence
        found = None
    facts = {"runtime_found": bool(found), "required_version": "1.2.0"}
    available = bool(found) and version == "1.2.0"
    return {
        "available": available,
        "version": version,
        "runtime_facts": facts,
        "note": "" if available else "Huashu Art Motion 1.2.0 runtime not discoverable",
    }


def _probe_huashu_motion(repo_root: Path) -> Dict[str, Any]:
    root = _env_path("CONTENTOPS_HUASHU_MOTION_ROOT")
    facts: Dict[str, Any] = {"root_from_env": bool(root)}
    version = None
    if root is not None:
        payload = _read_json(root / "package.json")
        version = (payload or {}).get("version")
    available = False  # the in-repo adapter requires a manual authorisation step
    return {
        "available": available,
        "version": version,
        "runtime_facts": facts,
        "note": "Huashu Motion runs only through its documented manual film authorisation",
    }


def _probe_easel(repo_root: Path) -> Dict[str, Any]:
    facts: Dict[str, Any] = {"pinned_version": "0.3.0"}
    runtime = repo_root / ".runtime" / "easel-v030"
    facts["runtime_tree_present"] = runtime.is_dir()
    available = runtime.is_dir()
    return {
        "available": available,
        "version": "0.3.0" if available else None,
        "runtime_facts": facts,
        "note": "" if available else "pinned Easel v0.3.0 runtime tree is not installed here",
    }


_ADAPTER_PROBES = {
    "pillow-ffmpeg": "pillow_ffmpeg",
    "hyperframes": "hyperframes",
    "remotion-film": "remotion",
    "easel": "easel",
    "ffmpeg": "ffmpeg",
}


def _probe_external(spec: EngineSpec, repo_root: Path) -> Dict[str, Any]:
    entry = spec.entry or ""
    present = bool(entry) and (repo_root / entry).is_file()
    adapter = str((spec.metadata or {}).get("adapter") or "")
    facts: Dict[str, Any] = {"entry": entry, "entry_present": present, "adapter": adapter or None}
    if not present:
        return {"available": False, "version": spec.version, "runtime_facts": facts,
                "note": "declared engine entry is missing"}
    if spec.contract == "shot-spec":
        probe_key = _ADAPTER_PROBES.get(adapter)
        if probe_key is None:
            return {"available": False, "version": spec.version, "runtime_facts": facts,
                    "note": f"shot-spec engine needs a known adapter; got {adapter or 'none'!r}"}
        adapter_probe = _PROBES.get(probe_key)
        if adapter_probe is None:
            return {"available": False, "version": spec.version, "runtime_facts": facts,
                    "note": f"no probe implementation for adapter {adapter}"}
        payload = adapter_probe(repo_root)
        return {"available": bool(payload.get("available")),
                "version": spec.version or payload.get("version"),
                "runtime_facts": {**facts, "adapter_version": payload.get("version"),
                                  **{"adapter_" + k: v for k, v in
                                     (payload.get("runtime_facts") or {}).items()}},
                "note": payload.get("note") or ""}
    return {"available": True, "version": spec.version, "runtime_facts": facts, "note": ""}


_PROBES = {
    "pillow_ffmpeg": _probe_pillow_ffmpeg,
    "ffmpeg": _probe_ffmpeg,
    "hyperframes": _probe_hyperframes,
    "remotion": _probe_remotion,
    "manim": _probe_manim,
    "motion_canvas": _probe_motion_canvas,
    "huashu_art_motion": _probe_huashu_art_motion,
    "huashu_motion": _probe_huashu_motion,
    "easel": _probe_easel,
}


def probe(name: str, repo_root: Optional[Path | str] = None) -> Dict[str, Any]:
    """Return ``{engine, available, version, runtime_facts, note}``.

    Never raises for a missing runtime: absence is data, not an exception.
    An unknown engine name does raise ``ENGINE_UNKNOWN``.
    """
    root = Path(repo_root) if repo_root is not None else Path(__file__).resolve().parents[3]
    spec = require_engine(name, root)
    if spec.probe_key == "external" or spec.source.startswith("declaration"):
        payload = _probe_external(spec, root)
    else:
        probe_fn = _PROBES.get(spec.probe_key or "")
        if probe_fn is None:
            payload = {"available": False, "version": spec.version, "runtime_facts": {},
                       "note": f"no probe implementation for {spec.name}"}
        else:
            payload = probe_fn(root)
    return {
        "schema": PROBE_SCHEMA,
        "engine": spec.name,
        "contract": spec.contract,
        "kind": spec.kind,
        "available": bool(payload.get("available")),
        "version": payload.get("version"),
        "runtime_facts": payload.get("runtime_facts") or {},
        "note": payload.get("note") or "",
    }


def probe_all(repo_root: Optional[Path | str] = None) -> List[Dict[str, Any]]:
    return [probe(spec.name, repo_root) for spec in registered_engines(repo_root)]
