#!/usr/bin/env python3
"""Runtime-safety regressions for Issue #256 AC2-AC5.

* AC2  `easel_engine switch` keeps `active` and `role` coherent and re-derives
       the lock; `easel_host` resolves the active engine's tree instead of the
       rollback tree and refuses a lock/tree mismatch.
* AC3  resolved runtime paths reject symlink/junction aliases, escapes and
       overlap with another declared engine root; the media-use trusted lock
       binds `verb_prefix` to the approved baseline before any spawn.
* AC4  M5 preflight refuses missing/unversioned visual-QC runtimes (including
       Huashu `film_gate.py`) before any high-cost stage or compose runs.
* AC5  the pinned Easel identity stays v0.3.0 @ bb3c8ff with no engine switch
       and no upstream tree modification.

Everything uses isolated temporary roots, synthetic trees and mocked
verification. No test reads ``.runtime/``, downloads, renders or spawns a
provider.

Run: python tests/test_easel_runtime_safety.py
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import easel_engine as engine_tool  # noqa: E402
import m5_production  # noqa: E402
import resolve_easel as rez  # noqa: E402
from contentops.easel import pins  # noqa: E402
from contentops.easel.host import host_status, verify_runtime_bytes  # noqa: E402
from contentops.media import media_use_adapter as mua  # noqa: E402

COMMIT_ROLLBACK = "a" * 40
COMMIT_ACTIVE = "b" * 40
REAL_COMMIT_V030 = "bb3c8ff0463f36c202454d74171682ba6e470cb1"

_REAL_PINS_LOAD = pins.load


# --- shared fixture helpers --------------------------------------------------

def _engine(role: str, tag: str, commit: str, layout: str, root: str) -> dict:
    return {
        "role": role,
        "repo": "https://github.com/ZJU-REAL/Easel.git",
        "tag": tag,
        "commit": commit,
        "layout": layout,
        "skill_root": f"skills/{layout}",
        "root": root,
        "repo_id": "ZJU-REAL/Easel",
    }


def _write_registry(root: Path, *, active: str = "v0.3.0",
                    active_root: str = ".runtime/easel-v030",
                    rollback_root: str = ".runtime/easel",
                    roles: dict | None = None) -> Path:
    roles = roles or {}
    path = root / "runtime" / "easel-pins.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "schema": pins.SCHEMA,
        "note": "synthetic fixture",
        "active": active,
        "workbench_engine": "v0.3.0",
        "engines": {
            "v0.2.1": _engine(roles.get("v0.2.1", "rollback"), "v0.2.1",
                              COMMIT_ROLLBACK, "openclaw", rollback_root),
            "v0.3.0": _engine(roles.get("v0.3.0", "production"), "v0.3.0",
                              COMMIT_ACTIVE, "builtin", active_root),
        },
    }, indent=2), encoding="utf-8")
    return path


def _write_lock(root: Path, *, tag: str = "v0.3.0", commit: str = COMMIT_ACTIVE) -> Path:
    path = root / "runtime" / "easel.lock.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "repo": "https://github.com/ZJU-REAL/Easel.git",
        "tag": tag,
        "commit": commit,
    }, indent=2), encoding="utf-8")
    return path


def _write_provenance(root: Path, engine_id: str, commit: str) -> None:
    runtime = root / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    (runtime / f"easel-runtime-{engine_id}.json").write_text(json.dumps({
        "engine_id": engine_id,
        "expected_commit": commit,
        "acquisition": "release_archive",
        "content_verified": True,
    }), encoding="utf-8")


def _make_engine_tree(path: Path, layout: str) -> None:
    (path / "skills" / layout / "auto-short-video" / "scripts").mkdir(
        parents=True, exist_ok=True)
    (path / "skills" / "shared" / "scripts").mkdir(parents=True, exist_ok=True)
    (path / "pyproject.toml").write_text("[project]\nname = 'easel'\n", encoding="utf-8")
    (path / "skills" / layout / "auto-short-video" / "scripts" / "assemble.py").write_text(
        "# stub\n", encoding="utf-8")
    (path / "skills" / "shared" / "scripts" / "tts.py").write_text(
        "# stub\n", encoding="utf-8")


def _make_host_tree(path: Path) -> None:
    (path / "web").mkdir(parents=True, exist_ok=True)
    (path / "easel").mkdir(parents=True, exist_ok=True)
    (path / "web" / "app.py").write_text("app = None\n", encoding="utf-8")
    (path / "easel" / "cli.py").write_text("", encoding="utf-8")


def _make_alias(link: Path, target: Path) -> None:
    """Create a real symlink, falling back to a Windows directory junction."""
    try:
        os.symlink(target, link, target_is_directory=True)
        return
    except (OSError, NotImplementedError):
        pass
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
        return
    raise AssertionError("could not create a synthetic alias for this fixture")


@contextmanager
def _resolve_root(root: Path):
    def pin_for(_root=None):
        return rez._pin_from_engine(_REAL_PINS_LOAD(root).active)
    with mock.patch.object(rez, "load_pin", pin_for):
        yield


@contextmanager
def _no_host_dependencies():
    import contentops.easel.host as host_mod
    original = host_mod.HOST_IMPORT_MODULES
    host_mod.HOST_IMPORT_MODULES = ()
    try:
        yield
    finally:
        host_mod.HOST_IMPORT_MODULES = original


class _RecordingVerifier:
    def __init__(self) -> None:
        self.calls: list[Path] = []

    def verify(self, runtime_dir):
        self.calls.append(Path(runtime_dir))
        return {"status": "VERIFIED", "matched": 1, "expected_commit": COMMIT_ACTIVE}


# --- AC2: engine switch + host coherence ------------------------------------

class _EngineFixture:
    """Temporary repository root with two engine trees and registry records."""

    def __init__(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "runtime").mkdir()
        self.registry_path = self.root / "runtime" / "easel-pins.json"
        self.lock_path = self.root / "runtime" / "easel.lock.json"
        self.receipt_path = self.root / "runtime" / "easel-engine-switch.json"
        _write_registry(self.root, active_root=".runtime/b", rollback_root=".runtime/a")
        _write_lock(self.root)

    def make_tree(self, relative: str) -> Path:
        path = self.root / relative
        path.mkdir(parents=True, exist_ok=True)
        return path

    def registry(self) -> pins.Registry:
        return _REAL_PINS_LOAD(self.root)

    @contextmanager
    def patched(self):
        def load_any(root=None):
            return _REAL_PINS_LOAD(self.root)

        def get_engine(engine_id, root=None):
            return _REAL_PINS_LOAD(self.root).engines[engine_id]

        def verify(engine):
            return {"status": "VERIFIED", "method": "git_head", "matched": None,
                    "expected_commit": engine.commit}

        with mock.patch.object(engine_tool, "ROOT", self.root), \
             mock.patch.object(engine_tool, "REGISTRY", self.registry_path), \
             mock.patch.object(engine_tool, "LOCK", self.lock_path), \
             mock.patch.object(engine_tool, "SWITCH_RECEIPT", self.receipt_path), \
             mock.patch.object(engine_tool.pins, "load", load_any), \
             mock.patch.object(engine_tool.pins, "get", get_engine), \
             mock.patch.object(engine_tool, "_verify", side_effect=verify):
            yield self

    def close(self) -> None:
        self.tmp.cleanup()


def _args(**kwargs):
    base = {"engine": None, "json": True, "dry_run": False, "source": None}
    base.update(kwargs)
    return mock.Mock(**base)


def test_switch_keeps_active_and_role_coherent_and_lock_derived():
    fx = _EngineFixture()
    try:
        fx.make_tree(".runtime/a")
        fx.make_tree(".runtime/b")
        with fx.patched():
            assert engine_tool.cmd_switch(_args(engine="v0.2.1")) == 0
        registry = fx.registry()
        assert registry.active_id == "v0.2.1", registry.active_id
        assert registry.engines["v0.2.1"].role == "production", registry.engines["v0.2.1"].role
        assert registry.engines["v0.3.0"].role == "rollback", registry.engines["v0.3.0"].role
        lock = json.loads(fx.lock_path.read_text(encoding="utf-8"))
        assert (lock["tag"], lock["commit"]) == ("v0.2.1", COMMIT_ROLLBACK), lock
        saved = json.loads(fx.registry_path.read_text(encoding="utf-8"))
        assert saved["note"] == "synthetic fixture", saved

        with fx.patched():
            assert engine_tool.cmd_switch(_args(engine="v0.3.0")) == 0
        restored = fx.registry()
        assert restored.active_id == "v0.3.0"
        assert restored.engines["v0.3.0"].role == "production"
        assert restored.engines["v0.2.1"].role == "rollback"
        assert json.loads(fx.lock_path.read_text(encoding="utf-8"))["commit"] == COMMIT_ACTIVE
    finally:
        fx.close()


def test_pin_registry_rejects_active_engine_without_production_role():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write_registry(root, roles={"v0.2.1": "production", "v0.3.0": "rollback"})
        try:
            pins.load(root)
        except pins.PinError as exc:
            text = str(exc)
            assert "production" in text and "v0.3.0" in text, text
        else:
            raise AssertionError("incoherent active/role registry was accepted")


def test_host_targets_active_engine_tree_not_rollback():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write_registry(root)
        _write_lock(root)
        _make_host_tree(root / ".runtime" / "easel-v030")
        _make_host_tree(root / ".runtime" / "easel")
        with _no_host_dependencies():
            status = host_status(root)
    assert status["state"] == "HOST_READY", status["blockers"]
    assert status["runtime_tree"] == ".runtime/easel-v030", status
    assert status["app"] == ".runtime/easel-v030/web/app.py", status
    assert status["engine_id"] == "v0.3.0", status
    assert status["pin"] == {"tag": "v0.3.0", "commit": COMMIT_ACTIVE}, status


def test_host_blocks_when_active_tree_is_an_alias_to_rollback():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write_registry(root)
        _write_lock(root)
        rollback = root / ".runtime" / "easel"
        _make_host_tree(rollback)
        _make_alias(root / ".runtime" / "easel-v030", rollback)
        with _no_host_dependencies():
            status = host_status(root)
    assert status["state"] == "HOST_BLOCKED", status
    assert any(item.startswith("HOST_TREE_") for item in status["blockers"]), status["blockers"]


def test_host_blocks_when_lock_disagrees_with_active_engine():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write_registry(root)
        _write_lock(root, tag="v0.2.1", commit=COMMIT_ROLLBACK)
        _make_host_tree(root / ".runtime" / "easel-v030")
        _make_host_tree(root / ".runtime" / "easel")
        with _no_host_dependencies():
            status = host_status(root)
    assert status["state"] == "HOST_BLOCKED", status
    assert "HOST_LOCK_MISMATCH" in status["blockers"], status["blockers"]


def test_host_byte_verification_defaults_to_active_tree():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write_registry(root)
        _write_lock(root)
        _make_host_tree(root / ".runtime" / "easel-v030")
        _make_host_tree(root / ".runtime" / "easel")
        verifier = _RecordingVerifier()
        result = verify_runtime_bytes(root, verifier=verifier)
    assert result["state"] == "VERIFIED", result
    assert verifier.calls == [root / ".runtime" / "easel-v030"], verifier.calls


# --- AC3: path / alias / verb_prefix validation -----------------------------

def test_resolve_accepts_active_root_separate_from_rollback():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write_registry(root)
        _make_engine_tree(root / ".runtime" / "easel-v030", "builtin")
        _make_engine_tree(root / ".runtime" / "easel", "openclaw")
        _write_provenance(root, "v0.3.0", COMMIT_ACTIVE)
        with _resolve_root(root):
            result = rez.resolve_easel(root, live=False)
    assert result["status"] == "OK", result
    assert result["engine_id"] == "v0.3.0", result
    assert Path(result["easel_dir"]) == root / ".runtime" / "easel-v030"


def test_resolve_rejects_active_root_alias_to_rollback():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write_registry(root)
        rollback = root / ".runtime" / "easel"
        _make_engine_tree(rollback, "openclaw")
        _make_alias(root / ".runtime" / "easel-v030", rollback)
        with _resolve_root(root):
            result = rez.resolve_easel(root, live=False)
    assert result["status"] == "BLOCKED", result
    assert any("PATH_ALIAS" in reason for reason in result["reasons"]), result["reasons"]


def test_resolve_rejects_active_root_overlapping_rollback_root():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write_registry(root, active_root=".runtime/easel", rollback_root=".runtime/easel")
        _make_engine_tree(root / ".runtime" / "easel", "builtin")
        _write_provenance(root, "v0.3.0", COMMIT_ACTIVE)
        with _resolve_root(root):
            result = rez.resolve_easel(root, live=False)
    assert result["status"] == "BLOCKED", result
    assert any("PATH_OVERLAP" in reason for reason in result["reasons"]), result["reasons"]


def test_resolve_rejects_linked_parent_directory():
    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        root = base / "repo"
        root.mkdir()
        _write_registry(root)
        external = base / "external-store"
        _make_engine_tree(external / "easel-v030", "builtin")
        _write_provenance(root, "v0.3.0", COMMIT_ACTIVE)
        _make_alias(root / ".runtime", external)
        with _resolve_root(root):
            result = rez.resolve_easel(root, live=False)
    assert result["status"] == "BLOCKED", result
    reasons = " ".join(result["reasons"])
    assert "PATH_ALIAS" in reasons or "PATH_ESCAPE" in reasons, result["reasons"]


def test_resolve_rejects_legacy_checkout_alias_to_another_tree():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write_registry(root)
        rollback = root / ".runtime" / "easel"
        _make_engine_tree(rollback, "openclaw")
        _make_alias(root / "Easel", rollback)
        with _resolve_root(root):
            result = rez.resolve_easel(root, live=False)
    assert result["status"] == "BLOCKED", result
    assert any("PATH_ALIAS" in reason for reason in result["reasons"]), result["reasons"]


def test_engine_switch_refuses_target_root_alias_to_another_engine():
    fx = _EngineFixture()
    try:
        fx.make_tree(".runtime/b")
        _make_alias(fx.root / ".runtime" / "a", fx.root / ".runtime" / "b")
        with fx.patched():
            code = engine_tool.cmd_switch(_args(engine="v0.2.1"))
        assert code == 6, code
        assert fx.registry().active_id == "v0.3.0"
        assert not fx.receipt_path.exists(), "a path refusal must not record a switch"
    finally:
        fx.close()


def _media_fixture(tmp: Path, *, lock_prefix=("media-use",),
                   baseline_prefix=("media-use",), include_lock_prefix: bool = True):
    runtime = tmp / "runtime"
    package = runtime / "node_modules" / "hyperframes"
    (package / "bin").mkdir(parents=True)
    entry = package / "bin" / "hyperframes.mjs"
    entry.write_text("console.log('{}')\n", encoding="utf-8")
    (package / "package.json").write_text(
        json.dumps({"name": "hyperframes", "version": "0.8.222"}), encoding="utf-8")
    node = tmp / "node"
    node.write_text("fake-node", encoding="utf-8")

    def sha(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    files = {
        "node_modules/hyperframes/bin/hyperframes.mjs": sha(entry),
        "node_modules/hyperframes/package.json": sha(package / "package.json"),
    }
    baseline = {
        "schema": "contentops.media-use-runtime-baseline/v1",
        "package": "hyperframes",
        "version": "0.8.222",
        "integrity": "sha512-fixture",
        "dependency_lock_sha256": "0" * 64,
        "package_tree_sha256": mua.package_tree_digest("hyperframes", files),
        "entry": "node_modules/hyperframes/bin/hyperframes.mjs",
        "verb_prefix": list(baseline_prefix),
        "approval": {"status": "approved", "approved_by": "fixture",
                     "approved_at": "2026-10-31"},
    }
    baseline_path = tmp / "baseline.json"
    baseline_path.write_text(json.dumps(baseline), encoding="utf-8")
    lock = {
        "schema": "contentops.media-use-runtime-lock/v2",
        "baseline_sha256": sha(baseline_path),
        "root": str(runtime),
        "entry": "node_modules/hyperframes/bin/hyperframes.mjs",
        "node": str(node),
        "node_sha256": sha(node),
        "package": "hyperframes",
        "version": "0.8.222",
        "integrity": "sha512-fixture",
        "files": files,
        "installed": {"package_lock_sha256": "0" * 64},
    }
    if include_lock_prefix:
        lock["verb_prefix"] = list(lock_prefix)
    lock_path = tmp / "runtime-lock.json"
    lock_path.write_text(json.dumps(lock), encoding="utf-8")
    return lock_path, baseline_path


def test_media_use_lock_rejects_widened_verb_prefix():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        lock_path, baseline_path = _media_fixture(
            tmp, lock_prefix=("media-use", "--allow-paid"))
        runtime = mua.verify_runtime_lock(lock_path, baseline_path=baseline_path)
        adapter = mua.MediaUseAdapter(runtime_lock=lock_path, baseline=baseline_path)
        with mock.patch.object(mua, "hidden_run",
                               side_effect=AssertionError("must not spawn")):
            try:
                adapter.require_available()
            except mua.MediaUseError as exc:
                code = exc.code
            else:
                raise AssertionError("a widened verb_prefix was trusted")
    assert runtime.state == mua.STATE_BASELINE_MISMATCH, runtime
    assert not runtime.trusted
    assert any("verb_prefix" in reason for reason in runtime.reasons), runtime.reasons
    assert code == mua.STATE_BASELINE_MISMATCH, code


def test_media_use_lock_requires_baseline_verb_prefix_match_or_missing():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        lock_path, baseline_path = _media_fixture(tmp, include_lock_prefix=False)
        missing = mua.verify_runtime_lock(lock_path, baseline_path=baseline_path)
    assert missing.state == mua.STATE_BASELINE_MISMATCH, missing
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        lock_path, baseline_path = _media_fixture(tmp, baseline_prefix=())
        invalid = mua.verify_runtime_lock(lock_path, baseline_path=baseline_path)
    assert invalid.state == mua.STATE_BASELINE_MISMATCH, invalid


def test_media_use_lock_uses_approved_verb_prefix_when_equal():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        lock_path, baseline_path = _media_fixture(
            tmp, lock_prefix=("media-use",), baseline_prefix=("media-use",))
        runtime = mua.verify_runtime_lock(lock_path, baseline_path=baseline_path)
    assert runtime.state == mua.STATE_TRUSTED_RUNTIME, runtime
    assert runtime.verb_prefix == ("media-use",), runtime.verb_prefix


# --- AC4: preflight before high-cost stages ---------------------------------

def _fake_huashu(root: Path, *, version="1.2.0", film_gate: bool = True) -> Path:
    (root / "scripts" / "engine").mkdir(parents=True, exist_ok=True)
    lines = ["---", "name: huashu-art-motion"]
    if version is not None:
        lines.extend(["metadata:", f'  version: "{version}"'])
    lines.append("---")
    (root / "SKILL.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (root / "scripts" / "engine" / "render.py").write_text("# renderer\n", encoding="utf-8")
    if film_gate:
        (root / "scripts" / "film_gate.py").write_text("# gate\n", encoding="utf-8")
    return root


def _fake_repo(tmp: Path, *, qc_visual: bool = True, huashu_version="1.2.0",
               film_gate: bool = True) -> tuple[Path, Path]:
    tmp.mkdir(parents=True, exist_ok=True)
    repo = tmp / "repo"
    (repo / "scripts").mkdir(parents=True, exist_ok=True)
    if qc_visual:
        (repo / "scripts" / "qc_visual.py").write_text("# qc\n", encoding="utf-8")
    runtime = _fake_huashu(tmp / "huashu-runtime", version=huashu_version,
                           film_gate=film_gate)
    return repo, runtime


def _huashu_project(tmp: Path, name: str) -> Path:
    project = tmp / name
    project.mkdir(parents=True, exist_ok=True)
    (project / "project.yaml").write_text(
        f"id: {name}\nmotion:\n  backend: huashu-art-motion\n", encoding="utf-8")
    return project


def test_preflight_requires_visual_qc_script_huashu_version_and_film_gate():
    from contentops.workflow import m5_preflight

    easel_ok = lambda: {"status": "OK", "engine_id": "v0.3.0",
                        "tag": "v0.3.0", "commit": COMMIT_ACTIVE}  # noqa: E731
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        # 1. no Huashu runtime at all
        repo = tmp / "repo-missing"
        (repo / "scripts").mkdir(parents=True)
        (repo / "scripts" / "qc_visual.py").write_text("# qc\n", encoding="utf-8")
        missing = m5_preflight.evaluate_preflight(
            repo, project=_huashu_project(tmp, "p-missing"),
            environ={"HUASHU_ART_MOTION_ROOT": str(tmp / "absent")},
            resolve_easel=easel_ok)
        assert missing["state"] == "BLOCKED", missing
        assert any(p.startswith("HUASHU_RUNTIME_MISSING")
                   for p in missing["problems"]), missing["problems"]

        # 2. installed runtime with no declared version
        repo, runtime = _fake_repo(tmp / "case-unversioned", huashu_version=None)
        unversioned = m5_preflight.evaluate_preflight(
            repo, project=_huashu_project(tmp, "p-unversioned"),
            environ={"HUASHU_ART_MOTION_ROOT": str(runtime)},
            resolve_easel=easel_ok)
        assert any(p.startswith("HUASHU_RUNTIME_UNVERSIONED")
                   for p in unversioned["problems"]), unversioned["problems"]

        # 3. versioned runtime without scripts/film_gate.py
        repo, runtime = _fake_repo(tmp / "case-no-gate", film_gate=False)
        no_gate = m5_preflight.evaluate_preflight(
            repo, project=_huashu_project(tmp, "p-no-gate"),
            environ={"HUASHU_ART_MOTION_ROOT": str(runtime)},
            resolve_easel=easel_ok)
        assert any(p.startswith("HUASHU_FILM_GATE_MISSING")
                   for p in no_gate["problems"]), no_gate["problems"]

        # 4. repo framing script missing
        repo, runtime = _fake_repo(tmp / "case-no-qc", qc_visual=False)
        no_script = m5_preflight.evaluate_preflight(
            repo, project=_huashu_project(tmp, "p-no-qc"),
            environ={"HUASHU_ART_MOTION_ROOT": str(runtime)},
            resolve_easel=easel_ok)
        assert any(p.startswith("VISUAL_QC_RUNTIME_MISSING")
                   for p in no_script["problems"]), no_script["problems"]

        # 5. every required runtime present and versioned
        repo, runtime = _fake_repo(tmp / "case-ready")
        ready = m5_preflight.evaluate_preflight(
            repo, project=_huashu_project(tmp, "p-ready"),
            environ={"HUASHU_ART_MOTION_ROOT": str(runtime)},
            resolve_easel=easel_ok)
        assert ready["state"] == "READY", ready
        assert ready["problems"] == [], ready["problems"]
        assert ready["checks"]["huashu_runtime"]["version"] == "1.2.0"
        assert ready["checks"]["huashu_runtime"]["film_gate"] is True
        assert ready["checks"]["visual_qc_script"]["present"] is True
        # The main chain composes with FFmpeg; Easel is no longer probed.
        assert ready["checks"]["composer"]["engine"] == "ffmpeg"
        assert ready["checks"]["composer"]["state"] == "OK"
        assert ready["checks"]["easel_runtime"]["state"] == "NOT_CHECKED"


def test_preflight_uses_the_selected_renderer_and_ffmpeg_composer():
    from contentops.workflow import m5_preflight

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        repo = tmp / "repo"
        (repo / "scripts").mkdir(parents=True)
        (repo / "scripts" / "qc_visual.py").write_text("# qc\n", encoding="utf-8")
        project = tmp / "project"
        project.mkdir()
        (project / "project.yaml").write_text(
            "id: main-chain\nmotion:\n  backend: none\n", encoding="utf-8")

        def forbidden_resolver():
            raise AssertionError("Easel resolver must not be called on the FFmpeg route")

        ready = m5_preflight.evaluate_preflight(
            repo, project=project, resolve_easel=forbidden_resolver,
            environ={"HUASHU_ART_MOTION_ROOT": str(tmp / "absent")})
        assert ready["state"] == "READY", ready
        assert ready["checks"]["huashu_runtime"]["skipped_reason"] == "MOTION_DISABLED"
        assert ready["checks"]["composer"]["engine"] == "ffmpeg"
        assert ready["checks"]["easel_runtime"]["state"] == "NOT_CHECKED"

        # A selected shot-spec renderer is probed through the registry.
        (project / "project.yaml").write_text(
            "id: main-chain\nmotion:\n  backend: pillow-ffmpeg\n", encoding="utf-8")
        with mock.patch("contentops.media.engine_registry.probe",
                        return_value={"available": False, "version": None,
                                      "note": "Pillow and ffmpeg/ffprobe are required on PATH"}):
            blocked = m5_preflight.evaluate_preflight(
                repo, project=project, resolve_easel=forbidden_resolver)
        assert blocked["state"] == "BLOCKED", blocked
        assert any(p.startswith("RENDERER_RUNTIME_MISSING:pillow-ffmpeg")
                   for p in blocked["problems"]), blocked["problems"]
        assert blocked["checks"]["renderer"]["engine"] == "pillow-ffmpeg"

        # An explicit Easel opt-in is the only route that requires Easel.
        (project / "project.yaml").write_text(
            "id: main-chain\nmotion:\n  backend: none\ncompose:\n  engine: easel\n",
            encoding="utf-8")
        easel_blocked = m5_preflight.evaluate_preflight(
            repo, project=project,
            resolve_easel=lambda: {"status": "BLOCKED", "reasons": ["no Easel runtime found"]})
        assert easel_blocked["state"] == "BLOCKED", easel_blocked
        assert any(p.startswith("EASEL_RUNTIME_BLOCKED")
                   for p in easel_blocked["problems"]), easel_blocked["problems"]


class _PreflightBlocked(RuntimeError):
    pass


def test_run_preflight_writes_blocked_receipt_and_raises():
    from contentops.workflow import m5_preflight

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        repo, runtime = _fake_repo(tmp)
        project = tmp / "project"
        project.mkdir()
        (project / "project.yaml").write_text(
            "id: project\nmotion:\n  backend: none\ncompose:\n  engine: easel\n",
            encoding="utf-8")
        try:
            m5_preflight.run_preflight(
                project, repo_root=repo,
                environ={"HUASHU_ART_MOTION_ROOT": str(runtime)},
                resolve_easel=lambda: {"status": "BLOCKED",
                                       "reasons": ["no Easel runtime found"]},
                blocked_error=_PreflightBlocked)
        except _PreflightBlocked as exc:
            assert "EASEL_RUNTIME_BLOCKED" in str(exc), str(exc)
        else:
            raise AssertionError("preflight did not fail closed on a blocked Easel runtime")
        receipt = json.loads(
            (project / "receipts" / "m5-preflight.json").read_text(encoding="utf-8"))
    assert receipt["state"] == "BLOCKED", receipt
    assert any(p.startswith("EASEL_RUNTIME_BLOCKED")
               for p in receipt["problems"]), receipt["problems"]
    assert receipt["production_ready"] is False
    assert receipt["publish_authorized"] is False


def test_m5_build_blocks_on_missing_visual_runtime_before_any_stage():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        project = tmp / "demo"
        project.mkdir()
        (project / "project.yaml").write_text(
            "id: demo\nmotion:\n  backend: huashu-art-motion\n", encoding="utf-8")
        empty_runtime = tmp / "empty-huashu"
        empty_runtime.mkdir()
        called: list[str] = []

        def forbidden(name):
            def _stage(*_args, **_kwargs):
                called.append(name)
                raise AssertionError(f"stage {name} must not run before preflight")
            return _stage

        with mock.patch.dict(os.environ,
                             {"HUASHU_ART_MOTION_ROOT": str(empty_runtime)}), \
             mock.patch.object(m5_production, "stage_bundle", forbidden("bundle")), \
             mock.patch.object(m5_production, "stage_sources", forbidden("sources")), \
             mock.patch.object(m5_production, "stage_media_use", forbidden("media_use")), \
             mock.patch.object(m5_production, "stage_narration", forbidden("narration")), \
             mock.patch.object(m5_production, "stage_compose", forbidden("compose")):
            try:
                m5_production.build(project)
            except m5_production.M5Blocked as exc:
                message = str(exc)
            else:
                raise AssertionError("missing visual QC runtime did not block build")
        receipt = json.loads(
            (project / "receipts" / "m5-preflight.json").read_text(encoding="utf-8"))
    assert "M5 preflight blocked" in message, message
    assert "HUASHU_RUNTIME_MISSING" in message, message
    assert called == [], called
    assert receipt["state"] == "BLOCKED", receipt


# --- AC5: pinned engine + upstream tree untouched ---------------------------

def test_easel_pin_and_lock_remain_frozen_at_v030_bb3c8ff():
    import verify_easel_runtime as verifier

    registry = pins.load()
    active = registry.active
    assert active.engine_id == "v0.3.0"
    assert active.tag == "v0.3.0"
    assert active.commit == REAL_COMMIT_V030
    assert active.root == ".runtime/easel-v030", active.root
    # v0.2.1 (the rollback engine) was retired and removed on 2026-12-31
    # (#550 Round 10): v0.3.0 is the only declared engine.
    assert set(registry.engines) == {"v0.3.0"}, sorted(registry.engines)
    assert "v0.2.1" not in registry.engines
    assert registry.workbench_id == "v0.3.0"

    lock = json.loads((ROOT / "runtime" / "easel.lock.json").read_text(encoding="utf-8"))
    assert lock["tag"] == "v0.3.0"
    assert lock["commit"] == REAL_COMMIT_V030
    assert verifier.PINNED_COMMIT == REAL_COMMIT_V030
    assert verifier.PINNED_TAG == "v0.3.0"
    # The default host must never resolve the rollback root as production.
    status = host_status(ROOT)
    assert status["runtime_tree"] != ".runtime/easel", status
    assert status["runtime_tree"] == ".runtime/easel-v030", status


# --- runner ------------------------------------------------------------------

TESTS = [value for name, value in sorted(globals().items())
         if name.startswith("test_") and callable(value)]


def main() -> int:
    failures = 0
    for test in TESTS:
        try:
            test()
        except Exception as exc:  # noqa: BLE001 - a runner reports, it does not raise
            failures += 1
            print(f"FAIL {test.__name__}: {type(exc).__name__}: {exc}")
        else:
            print(f"ok   {test.__name__}")
    print(f"{len(TESTS) - failures}/{len(TESTS)} ok")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
