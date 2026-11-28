"""DNA-driven multi-engine routing and registry authority (SSOT).

Every coding agent and pipeline stage resolves video composition and per-beat
scene rendering through :class:`EngineRouter` against
``config/engine_registry.json`` and an account DNA's ``render.engine_policy``.
Deprecated engines are rejected fail-closed rather than silently substituted.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_REGISTRY_PATH = ROOT / "config" / "engine_registry.json"
DEFAULT_ACCOUNTS_DIR = ROOT / "config" / "accounts"
REGISTRY_SCHEMA = "contentops.engine-registry/v1"


class EngineRouteError(ValueError):
    """Raised when engine registry, account policy, or beat routing is invalid."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"[{code}] {detail}")
        self.code = code
        self.detail = detail


def load_engine_registry(path: Optional[Path] = None) -> Dict[str, Any]:
    """Load and validate ``config/engine_registry.json``."""
    target = Path(path or DEFAULT_REGISTRY_PATH)
    if not target.is_file():
        raise EngineRouteError("REGISTRY_MISSING", f"engine registry not found: {target}")
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise EngineRouteError("REGISTRY_INVALID", f"invalid engine registry JSON: {exc}") from None
    if not isinstance(payload, dict) or payload.get("schema") != REGISTRY_SCHEMA:
        raise EngineRouteError(
            "REGISTRY_SCHEMA",
            f"engine registry schema must be {REGISTRY_SCHEMA!r}",
        )
    engines = payload.get("engines")
    if not isinstance(engines, dict) or not engines:
        raise EngineRouteError("REGISTRY_EMPTY", "engine registry must declare non-empty 'engines' map")
    for eng_id, entry in engines.items():
        if not isinstance(entry, dict):
            raise EngineRouteError("REGISTRY_INVALID", f"engine {eng_id!r} must be an object")
        if entry.get("status") not in ("active", "deprecated"):
            raise EngineRouteError(
                "REGISTRY_INVALID",
                f"engine {eng_id!r} status must be 'active' or 'deprecated'",
            )
        tags = entry.get("capability_tags")
        if not isinstance(tags, list):
            raise EngineRouteError(
                "REGISTRY_INVALID",
                f"engine {eng_id!r} must declare capability_tags list",
            )
    return payload


class EngineRouter:
    """Resolve and validate video engines from capability slots and account DNA."""

    def __init__(
        self,
        *,
        registry_path: Optional[Path] = None,
        accounts_dir: Optional[Path] = None,
        root: Optional[Path] = None,
    ) -> None:
        self.root = Path(root or ROOT)
        self.registry_path = Path(registry_path or (self.root / "config" / "engine_registry.json"))
        self.accounts_dir = Path(accounts_dir or (self.root / "config" / "accounts"))
        self.registry = load_engine_registry(self.registry_path)
        self.engines: Dict[str, Dict[str, Any]] = dict(self.registry["engines"])

    def active_engines(self) -> Dict[str, Dict[str, Any]]:
        return {k: v for k, v in self.engines.items() if v.get("status") == "active"}

    def deprecated_engines(self) -> Dict[str, Dict[str, Any]]:
        return {k: v for k, v in self.engines.items() if v.get("status") == "deprecated"}

    def get_engine(self, engine_id: str) -> Dict[str, Any]:
        key = str(engine_id or "").strip()
        if key not in self.engines:
            raise EngineRouteError("UNKNOWN_ENGINE", f"engine {key!r} is not in {self.registry_path.name}")
        return self.engines[key]

    def load_account_dna(self, account_or_dna: str | Mapping[str, Any]) -> Dict[str, Any]:
        if isinstance(account_or_dna, Mapping):
            return dict(account_or_dna)
        slug = str(account_or_dna or "").strip()
        if not slug:
            raise EngineRouteError("ACCOUNT_REQUIRED", "account slug or DNA mapping is required")
        path = self.accounts_dir / f"{slug}.json"
        if not path.is_file():
            raise EngineRouteError("ACCOUNT_MISSING", f"account DNA not found: {path}")
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise EngineRouteError("ACCOUNT_INVALID", f"invalid account DNA {slug!r}: {exc}") from None
        if not isinstance(payload, dict):
            raise EngineRouteError("ACCOUNT_INVALID", f"account DNA {slug!r} must be a JSON object")
        return payload

    def validate_engine_policy(self, dna: Mapping[str, Any]) -> List[str]:
        """Return a list of schema/SSOT violations for one video account DNA."""
        failures: List[str] = []
        render = dna.get("render")
        if not isinstance(render, dict):
            return ["render block is missing"]
        policy = render.get("engine_policy")
        if not isinstance(policy, dict):
            return ["render.engine_policy is missing (legacy single 'render.engine' is forbidden)"]

        for req_key in ("default_compositor", "primary_engine"):
            eng_id = str(policy.get(req_key) or "").strip()
            if not eng_id:
                failures.append(f"render.engine_policy.{req_key} is missing")
                continue
            entry = self.engines.get(eng_id)
            if entry is None:
                failures.append(
                    f"render.engine_policy.{req_key} references unknown engine {eng_id!r}"
                )
            elif entry.get("status") != "active":
                failures.append(
                    f"render.engine_policy.{req_key} uses deprecated engine {eng_id!r} "
                    f"(superseded by {entry.get('superseded_by')!r})"
                )
            elif req_key == "default_compositor" and entry.get("role") != "compositor":
                failures.append(
                    f"render.engine_policy.default_compositor {eng_id!r} does not have role 'compositor'"
                )

        beat_routing = policy.get("beat_routing")
        if not isinstance(beat_routing, dict) or not beat_routing:
            failures.append("render.engine_policy.beat_routing must be a non-empty mapping")
            return failures

        for beat_type, target in beat_routing.items():
            beat = str(beat_type or "").strip()
            eng_id = str(target or "").strip()
            if not beat or not eng_id:
                failures.append(f"invalid beat_routing entry {beat_type!r}: {target!r}")
                continue
            entry = self.engines.get(eng_id)
            if entry is None:
                failures.append(f"beat_routing[{beat!r}] names unknown engine {eng_id!r}")
                continue
            if entry.get("status") != "active":
                failures.append(
                    f"beat_routing[{beat!r}] routes to deprecated engine {eng_id!r}"
                )
                continue
            tags = set(entry.get("capability_tags") or [])
            if beat not in tags:
                failures.append(
                    f"beat_routing[{beat!r}] -> {eng_id!r} has no matching capability slot "
                    f"(supported: {sorted(tags)})"
                )
        return failures

    def resolve_compositor(self, account_or_dna: str | Mapping[str, Any]) -> Dict[str, Any]:
        dna = self.load_account_dna(account_or_dna)
        failures = self.validate_engine_policy(dna)
        if failures:
            raise EngineRouteError("ENGINE_POLICY_INVALID", "; ".join(failures))
        eng_id = dna["render"]["engine_policy"]["default_compositor"]
        entry = self.get_engine(eng_id)
        return {
            "account_slug": dna.get("slug"),
            "engine_id": eng_id,
            "adapter_script": entry.get("adapter_script"),
            "capability_tags": list(entry.get("capability_tags") or []),
        }

    def resolve_engine(
        self,
        account_or_dna: str | Mapping[str, Any],
        *,
        beat_type: Optional[str] = None,
        explicit_engine: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Resolve which active engine owns a beat or account default."""
        dna = self.load_account_dna(account_or_dna)
        failures = self.validate_engine_policy(dna)
        if failures:
            raise EngineRouteError("ENGINE_POLICY_INVALID", "; ".join(failures))

        policy = dna["render"]["engine_policy"]
        beat_routing = policy["beat_routing"]

        if beat_type:
            if beat_type not in beat_routing:
                raise EngineRouteError(
                    "BEAT_UNMAPPED",
                    f"account {dna.get('slug')!r} has no beat_routing rule for beat_type={beat_type!r}; "
                    f"declared beats: {sorted(beat_routing)}",
                )
            routed_id = beat_routing[beat_type]
        else:
            routed_id = policy["primary_engine"]

        if explicit_engine:
            req = str(explicit_engine).strip()
            entry = self.get_engine(req)
            if entry.get("status") != "active":
                raise EngineRouteError(
                    "ENGINE_DEPRECATED",
                    f"explicit engine {req!r} is deprecated (superseded by {entry.get('superseded_by')!r}); "
                    "silent fallback is forbidden",
                )
            if beat_type and beat_type not in (entry.get("capability_tags") or []):
                raise EngineRouteError(
                    "CAPABILITY_MISMATCH",
                    f"engine {req!r} does not declare capability slot {beat_type!r}",
                )
            if beat_type and req != routed_id:
                raise EngineRouteError(
                    "ENGINE_POLICY_CONFLICT",
                    f"account {dna.get('slug')!r} routes {beat_type!r} to {routed_id!r}, "
                    f"not {req!r}; override forbidden without updating account DNA",
                )
            selected_id = req
        else:
            selected_id = routed_id

        entry = self.get_engine(selected_id)
        return {
            "account_slug": dna.get("slug"),
            "beat_type": beat_type,
            "engine_id": selected_id,
            "role": entry.get("role"),
            "adapter_script": entry.get("adapter_script"),
            "runtime_lock": entry.get("runtime_lock"),
            "capability_tags": list(entry.get("capability_tags") or []),
        }


def _resolve_manim_python(root: Path, probe_cfg: Mapping[str, Any]) -> tuple[Optional[Path], str]:
    """Resolve the isolated Python interpreter for Manim.

    Priority:
      1. Environment variable (``CONTENTOPS_MANIM_PYTHON``)
      2. Explicit config ``probe.python_path`` or ``runtime/manim.lock.json`` ``venv_python``
      3. Isolated ``.venv-manim`` under repo root (``venv_candidates``)
      4. Current Python interpreter (``sys.executable``)
    """
    env_name = str(probe_cfg.get("env_var") or "CONTENTOPS_MANIM_PYTHON")
    env_val = os.environ.get(env_name, "").strip()
    if env_val:
        p = Path(env_val).expanduser()
        return (p if p.is_file() else None), f"env:{env_name}"

    cfg_py = str(probe_cfg.get("python_path") or "").strip()
    if cfg_py:
        raw_p = Path(cfg_py).expanduser()
        p = raw_p if raw_p.is_absolute() else (root / raw_p)
        if p.is_file():
            return p, "config:engine_registry.python_path"

    lock_rel = str(probe_cfg.get("lock_file") or "runtime/manim.lock.json")
    lock_path = root / lock_rel
    if lock_path.is_file():
        try:
            lock_doc = json.loads(lock_path.read_text(encoding="utf-8"))
            vp = str(lock_doc.get("venv_python") or "").strip()
            if vp:
                raw_p = Path(vp).expanduser()
                p = raw_p if raw_p.is_absolute() else (root / raw_p)
                if p.is_file():
                    return p, f"lock:{lock_rel}"
        except (OSError, ValueError):
            pass

    venv_candidates = probe_cfg.get("venv_candidates")
    if not isinstance(venv_candidates, (list, tuple)) or not venv_candidates:
        venv_candidates = (".venv-manim/Scripts/python.exe", ".venv-manim/bin/python")
    for rel in venv_candidates:
        cand = Path(str(rel)).expanduser()
        if not cand.is_absolute():
            cand = root / cand
        if cand.is_file():
            return cand, f"venv:{str(rel).split('/')[0]}"

    import sys

    return Path(sys.executable), "current_python"


def probe_active_engines(
    *,
    root: Optional[Path] = None,
    router: Optional[EngineRouter] = None,
    runner: Optional[Callable[..., Any]] = None,
) -> Dict[str, Any]:
    """Probe all active engines declared in ``config/engine_registry.json``."""
    base = Path(root or ROOT)
    r = router or EngineRouter(root=base)
    if runner is None:
        from process_utils import hidden_run  # type: ignore

        runner = hidden_run

    results: List[Dict[str, Any]] = []
    for eng_id, entry in r.active_engines().items():
        probe = entry.get("probe") or {}
        kind = str(probe.get("kind") or "")
        item: Dict[str, Any] = {
            "id": eng_id,
            "name": entry.get("name", eng_id),
            "status": "active",
            "role": entry.get("role"),
            "capability_tags": list(entry.get("capability_tags") or []),
            "adapter_script": entry.get("adapter_script"),
        }
        if kind == "npx_cli":
            npx_path = shutil.which("npx")
            if not npx_path:
                item.update({"ok": False, "path": None, "reason": "npx not found in PATH"})
            else:
                pkg = str(probe.get("package") or eng_id)
                args = [str(a) for a in (probe.get("args") or ["--version"])]
                try:
                    proc = runner([npx_path, "--yes", pkg, *args], timeout=30)
                    lines = [ln.strip() for ln in (proc.stdout or "").splitlines() if ln.strip()]
                    ver = lines[-1] if lines else ""
                    item.update({
                        "ok": proc.returncode == 0 and bool(ver),
                        "path": npx_path,
                        "version": ver or "unknown",
                    })
                    if not item["ok"]:
                        item["reason"] = (proc.stderr or proc.stdout or "probe failed")[-240:]
                except Exception as exc:  # noqa: BLE001
                    item.update({"ok": False, "path": npx_path, "reason": str(exc)})
        elif kind == "python_module":
            mod = str(probe.get("module") or eng_id)
            py_path, source = _resolve_manim_python(base, probe)
            if py_path is None:
                item.update({
                    "ok": False,
                    "path": None,
                    "source": source,
                    "reason": f"configured Python for {eng_id} not found",
                })
            else:
                try:
                    if mod == "manim":
                        check_code = (
                            "import manim, manimpango, cairo; "
                            "print(manim.__version__)"
                        )
                        proc = runner([str(py_path), "-c", check_code], timeout=30)
                        latex_bin = shutil.which("latex") or shutil.which("pdflatex") or shutil.which("xelatex")
                        dvisvgm_bin = shutil.which("dvisvgm")
                        mathtex_ok = bool(latex_bin and dvisvgm_bin)
                    else:
                        proc = runner([str(py_path), "-m", mod, "--version"], timeout=20)
                        mathtex_ok = False
                    out = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
                    ver = [ln.strip() for ln in (proc.stdout or "").splitlines() if ln.strip()]
                    ver_str = ver[-1] if ver else (out.splitlines()[0] if out else "")
                    ok = proc.returncode == 0
                    item.update({
                        "ok": ok,
                        "path": str(py_path),
                        "source": source,
                        "version": ver_str if ok else None,
                    })
                    if mod == "manim":
                        item["text_vector_ready"] = ok
                        item["mathtex_latex_available"] = mathtex_ok
                        item["latex_required"] = not bool(probe.get("latex_optional", True))
                        item["render_capabilities"] = (
                            ["text_vector_animation", "mathtex_latex"]
                            if ok and mathtex_ok
                            else (["text_vector_animation"] if ok else [])
                        )
                    if not ok:
                        item["reason"] = out[-240:] or f"{mod} module unavailable in {py_path}"
                except Exception as exc:  # noqa: BLE001
                    item.update({"ok": False, "path": str(py_path), "source": source, "reason": str(exc)})
        else:
            item.update({"ok": False, "reason": f"unsupported probe kind {kind!r}"})
        results.append(item)

    deprecated = [
        {
            "id": eng_id,
            "status": "deprecated",
            "superseded_by": entry.get("superseded_by"),
            "retention_advice": entry.get("retention_advice"),
        }
        for eng_id, entry in r.deprecated_engines().items()
    ]
    return {"active": results, "deprecated": deprecated}
