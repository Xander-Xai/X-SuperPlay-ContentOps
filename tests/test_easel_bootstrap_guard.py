#!/usr/bin/env python3
"""Bootstrap rollback-safety tests for scripts/resolve_easel.py (#256 AC1).

Everything here runs against an isolated temporary repository root with a
synthetic pin registry, synthetic trees and synthetic alias paths. Every
acquisition strategy and live content verifier is mocked, so no test inspects
the real ``.runtime/`` tree, downloads an archive or changes an engine.

Run: python tests/test_easel_bootstrap_guard.py
"""

from __future__ import annotations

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

from contentops.easel import pins  # noqa: E402
import resolve_easel as rez  # noqa: E402

_REAL_LOAD = pins.load
COMMIT_ROLLBACK = "a" * 40
COMMIT_ACTIVE = "b" * 40
LEGACY_ROLLBACK_ROOT = ".runtime/easel"
ACTIVE_ROOT = ".runtime/easel-v030"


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


class _Fixture:
    """A temporary repository with two declared engines and synthetic records."""

    def __init__(self, active_root: str = ACTIVE_ROOT,
                 rollback_root: str = LEGACY_ROLLBACK_ROOT) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "runtime").mkdir()
        self.rollback_root = self.root / rollback_root
        self.active_root = self.root / active_root
        self.clone_calls: list[Path] = []
        self.archive_calls: list[Path] = []
        self.verify_result = {"status": "MISMATCH", "reason": "fixture"}
        self._write_registry(active_root, rollback_root)
        self._write_metadata()

    def _write_registry(self, active_root: str, rollback_root: str) -> None:
        pins.registry_path(self.root).write_text(json.dumps({
            "schema": pins.SCHEMA,
            "active": "v0.3.0",
            "workbench_engine": "v0.3.0",
            "engines": {
                "v0.2.1": _engine("rollback", "v0.2.1", COMMIT_ROLLBACK,
                                  "openclaw", rollback_root),
                "v0.3.0": _engine("production", "v0.3.0", COMMIT_ACTIVE,
                                  "builtin", active_root),
            },
        }, indent=2), encoding="utf-8")

    def _write_metadata(self) -> None:
        self.legacy_rollback = {
            "engine_id": "v0.2.1",
            "expected_commit": COMMIT_ROLLBACK,
            "acquisition": "release_archive",
            "content_verified": True,
            "note": "rollback legacy metadata fixture",
        }
        self.per_engine_rollback = {
            "schema": "contentops.easel-runtime-provenance/v1",
            "engine_id": "v0.2.1",
            "expected_commit": COMMIT_ROLLBACK,
            "acquisition": "release_archive",
            "content_verified": True,
            "note": "rollback per-engine metadata fixture",
        }
        (self.root / "runtime" / "easel-runtime.json").write_text(
            json.dumps(self.legacy_rollback, indent=2), encoding="utf-8")
        (self.root / "runtime" / "easel-runtime-v0.2.1.json").write_text(
            json.dumps(self.per_engine_rollback, indent=2), encoding="utf-8")

    def metadata_snapshot(self) -> dict[str, bytes]:
        return {path.name: path.read_bytes() for path in sorted(
            (self.root / "runtime").glob("easel-runtime*.json"))}

    def make_rollback_tree(self) -> Path:
        self.rollback_root.mkdir(parents=True, exist_ok=True)
        (self.rollback_root / "ROLLBACK_MARKER.txt").write_text(
            "rollback assets stay\n", encoding="utf-8")
        return self.rollback_root

    def make_broken_active_tree(self) -> Path:
        self.active_root.mkdir(parents=True, exist_ok=True)
        (self.active_root / "BROKEN_ACTIVE_MARKER.txt").write_text(
            "stale active\n", encoding="utf-8")
        return self.active_root

    def make_valid_active_archive(self) -> Path:
        """Archive layout with the active engine's required paths (no real fetch)."""
        tree = self.active_root
        (tree / "skills" / "builtin" / "auto-short-video" / "scripts").mkdir(
            parents=True, exist_ok=True)
        (tree / "skills" / "shared" / "scripts").mkdir(parents=True, exist_ok=True)
        (tree / "pyproject.toml").write_text(
            '[project]\nversion = "stub"\n', encoding="utf-8")
        (tree / "skills" / "builtin" / "auto-short-video" / "scripts"
         / "assemble.py").write_text("# stub\n", encoding="utf-8")
        (tree / "skills" / "shared" / "scripts" / "tts.py").write_text(
            "# stub\n", encoding="utf-8")
        return tree

    def _clone(self, root: Path, pin: dict, target: Path) -> dict:
        target = Path(target)
        self.clone_calls.append(target)
        target.mkdir(parents=True, exist_ok=True)
        (target / "ACQUIRED_ACTIVE_MARKER.txt").write_text(
            "active acquired\n", encoding="utf-8")
        return {"ok": True, "acquisition": "git_clone", "commit": pin["commit"]}

    def _archive(self, root: Path, pin: dict, target: Path) -> dict:
        self.archive_calls.append(Path(target))
        return {"ok": False, "reason": "fixture archive disabled"}

    @contextmanager
    def patched(self):
        with mock.patch.object(pins, "load",
                               lambda root=None: _REAL_LOAD(self.root)), \
             mock.patch.object(rez, "_strategy_git_clone", self._clone), \
             mock.patch.object(rez, "_strategy_release_archive", self._archive), \
             mock.patch.object(rez, "_verify_content",
                               lambda *a, **k: dict(self.verify_result)), \
             mock.patch.object(rez, "_verify_overlay_content",
                               lambda *a, **k: {"status": "NOT_DECLARED"}):
            yield self

    def rejected_dirs(self) -> list[Path]:
        runtime = self.root / ".runtime"
        if not runtime.is_dir():
            return []
        return [path for path in runtime.iterdir() if ".rejected-" in path.name]

    def close(self) -> None:
        self.tmp.cleanup()


def _snapshot(directory: Path) -> dict[str, bytes]:
    if not directory.exists():
        return {}
    return {
        path.relative_to(directory).as_posix(): path.read_bytes()
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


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


# --- guard must not touch rollback assets -----------------------------------

def test_bootstrap_blocks_when_active_root_equals_rollback_root_before_any_mutation():
    fx = _Fixture(active_root=LEGACY_ROLLBACK_ROOT,
                  rollback_root=LEGACY_ROLLBACK_ROOT)
    try:
        fx.make_rollback_tree()
        before_tree = (fx.rollback_root / "ROLLBACK_MARKER.txt").read_bytes()
        before_meta = fx.metadata_snapshot()
        with fx.patched():
            result = rez.bootstrap(fx.root)
        assert result["status"] == "BLOCKED", result
        assert any("BOOTSTRAP_GUARD" in reason
                   for reason in result.get("reasons", [])), result
        assert fx.clone_calls == [] and fx.archive_calls == []
        assert fx.rollback_root.is_dir(), "rollback runtime was relocated"
        assert (fx.rollback_root / "ROLLBACK_MARKER.txt").read_bytes() == before_tree
        assert fx.rejected_dirs() == [], fx.rejected_dirs()
        assert fx.metadata_snapshot() == before_meta
    finally:
        fx.close()


def test_bootstrap_blocks_when_active_root_is_nested_inside_rollback_root():
    nested_active = f"{LEGACY_ROLLBACK_ROOT}/active-v030"
    fx = _Fixture(active_root=nested_active)
    try:
        fx.make_rollback_tree()
        before_meta = fx.metadata_snapshot()
        with fx.patched():
            result = rez.bootstrap(fx.root)
        assert result["status"] == "BLOCKED", result
        assert any("BOOTSTRAP_GUARD" in reason
                   for reason in result.get("reasons", [])), result
        assert fx.clone_calls == [] and fx.archive_calls == []
        assert (fx.rollback_root / "ROLLBACK_MARKER.txt").is_file()
        assert not (fx.root / nested_active).exists()
        assert fx.rejected_dirs() == [], fx.rejected_dirs()
        assert fx.metadata_snapshot() == before_meta
    finally:
        fx.close()


def test_bootstrap_blocks_when_active_root_alias_addresses_rollback_assets():
    fx = _Fixture()
    try:
        rollback = fx.make_rollback_tree()
        _make_alias(fx.active_root, rollback)
        before_tree = (rollback / "ROLLBACK_MARKER.txt").read_bytes()
        before_meta = fx.metadata_snapshot()
        with fx.patched():
            result = rez.bootstrap(fx.root)
        assert result["status"] == "BLOCKED", result
        assert any("BOOTSTRAP_GUARD" in reason
                   for reason in result.get("reasons", [])), result
        assert fx.clone_calls == [] and fx.archive_calls == []
        assert rollback.is_dir(), "rollback runtime was relocated through an alias"
        assert (rollback / "ROLLBACK_MARKER.txt").read_bytes() == before_tree
        assert fx.active_root.resolve() == rollback.resolve()
        assert fx.rejected_dirs() == [], fx.rejected_dirs()
        assert fx.metadata_snapshot() == before_meta
    finally:
        fx.close()


def test_bootstrap_blocks_when_install_path_traverses_linked_parent_directory():
    fx = _Fixture()
    try:
        real = fx.root / "external-runtime-store"
        (real / "easel").mkdir(parents=True)
        (real / "easel" / "ROLLBACK_MARKER.txt").write_text(
            "rollback via alias\n", encoding="utf-8")
        _make_alias(fx.root / ".runtime", real)
        assert (fx.rollback_root / "ROLLBACK_MARKER.txt").is_file()
        before_meta = fx.metadata_snapshot()
        with fx.patched():
            result = rez.bootstrap(fx.root)
        assert result["status"] == "BLOCKED", result
        assert any("BOOTSTRAP_GUARD" in reason
                   for reason in result.get("reasons", [])), result
        assert fx.clone_calls == [] and fx.archive_calls == []
        assert (real / "easel" / "ROLLBACK_MARKER.txt").read_text(
            encoding="utf-8") == "rollback via alias\n"
        assert not (real / "easel-v030").exists()
        assert not any(".rejected-" in path.name for path in real.iterdir())
        assert fx.metadata_snapshot() == before_meta
    finally:
        fx.close()


def test_bootstrap_blocks_unsafe_or_missing_declared_root_without_mutation():
    escape = "../outside-escape-256-fixture"
    outside = None
    for bad_root in (escape, ""):
        fx = _Fixture(active_root=bad_root)
        try:
            fx.make_rollback_tree()
            outside = fx.root.parent / "outside-escape-256-fixture"
            existed = outside.exists()
            before_meta = fx.metadata_snapshot()
            with fx.patched():
                result = rez.bootstrap(fx.root)
            assert result["status"] == "BLOCKED", result
            assert any("BOOTSTRAP_GUARD" in reason
                       for reason in result.get("reasons", [])), result
            assert fx.clone_calls == [] and fx.archive_calls == []
            assert fx.rollback_root.is_dir(), "rollback runtime was relocated"
            assert fx.rejected_dirs() == [], fx.rejected_dirs()
            assert fx.metadata_snapshot() == before_meta
            assert outside.exists() == existed
        finally:
            fx.close()


# --- active checkout behavior and rollback preservation ---------------------

def test_bootstrap_acquires_declared_active_root_and_keeps_rollback_metadata():
    fx = _Fixture()
    try:
        fx.make_rollback_tree()
        before_tree = (fx.rollback_root / "ROLLBACK_MARKER.txt").read_bytes()
        before_meta = fx.metadata_snapshot()
        with fx.patched():
            result = rez.bootstrap(fx.root)
        assert result["status"] == "OK", result
        assert result["action"] == "acquired", result
        assert result["strategy"] == "git_clone", result
        assert fx.clone_calls == [fx.root / ACTIVE_ROOT], fx.clone_calls
        assert fx.archive_calls == [], fx.archive_calls
        assert Path(result["easel_dir"]) == fx.root / ACTIVE_ROOT, result
        assert result["installed_at"] == ACTIVE_ROOT, result
        assert (fx.root / ACTIVE_ROOT / "ACQUIRED_ACTIVE_MARKER.txt").is_file()
        assert fx.rollback_root.is_dir(), "rollback runtime was relocated"
        assert (fx.rollback_root / "ROLLBACK_MARKER.txt").read_bytes() == before_tree
        assert fx.rejected_dirs() == [], fx.rejected_dirs()
        after_meta = fx.metadata_snapshot()
        assert after_meta["easel-runtime.json"] == before_meta["easel-runtime.json"]
        assert after_meta["easel-runtime-v0.2.1.json"] == before_meta["easel-runtime-v0.2.1.json"]
        active_prov = fx.root / "runtime" / "easel-runtime-v0.3.0.json"
        assert active_prov.is_file(), sorted(p.name for p in (fx.root / "runtime").iterdir())
        data = json.loads(active_prov.read_text(encoding="utf-8"))
        assert data["expected_commit"] == COMMIT_ACTIVE
        assert data["installed_at"] == ACTIVE_ROOT
    finally:
        fx.close()


def test_bootstrap_already_present_leaves_every_tree_and_record_untouched():
    fx = _Fixture()
    try:
        fx.make_valid_active_archive()
        fx.make_rollback_tree()
        fx.verify_result = {"status": "VERIFIED", "matched": 3}
        before_runtime = _snapshot(fx.root / ".runtime")
        before_meta = fx.metadata_snapshot()
        with fx.patched():
            result = rez.bootstrap(fx.root)
        assert result["status"] == "OK", result
        assert result["action"] == "already_present", result
        assert Path(result["easel_dir"]) == fx.root / ACTIVE_ROOT, result
        assert fx.clone_calls == [] and fx.archive_calls == []
        assert _snapshot(fx.root / ".runtime") == before_runtime
        assert fx.metadata_snapshot() == before_meta
    finally:
        fx.close()


def test_bootstrap_moves_only_broken_active_root_aside_and_keeps_rollback():
    fx = _Fixture()
    try:
        fx.make_rollback_tree()
        fx.make_broken_active_tree()
        before_tree = (fx.rollback_root / "ROLLBACK_MARKER.txt").read_bytes()
        before_meta = fx.metadata_snapshot()
        with fx.patched():
            result = rez.bootstrap(fx.root)
        assert result["status"] == "OK", result
        assert result["action"] == "acquired", result
        assert fx.clone_calls == [fx.root / ACTIVE_ROOT], fx.clone_calls
        assert fx.archive_calls == [], fx.archive_calls
        rejected = fx.rejected_dirs()
        assert len(rejected) == 1, rejected
        assert rejected[0].name.startswith("easel-v030.rejected-"), rejected[0].name
        assert (rejected[0] / "BROKEN_ACTIVE_MARKER.txt").is_file()
        assert (fx.root / ACTIVE_ROOT / "ACQUIRED_ACTIVE_MARKER.txt").is_file()
        assert fx.rollback_root.is_dir(), "rollback runtime was relocated"
        assert (fx.rollback_root / "ROLLBACK_MARKER.txt").read_bytes() == before_tree
        assert not any(path.name.startswith("easel.rejected-") for path in rejected)
        after_meta = fx.metadata_snapshot()
        assert after_meta["easel-runtime.json"] == before_meta["easel-runtime.json"]
        assert after_meta["easel-runtime-v0.2.1.json"] == before_meta["easel-runtime-v0.2.1.json"]
    finally:
        fx.close()


TESTS = [value for name, value in sorted(globals().items())
         if name.startswith("test_") and callable(value)]


def main() -> int:
    failures = 0
    for test in TESTS:
        try:
            test()
        except Exception as exc:  # noqa: BLE001 - a test runner reports, it does not raise
            failures += 1
            print(f"FAIL {test.__name__}: {type(exc).__name__}: {exc}")
        else:
            print(f"ok   {test.__name__}")
    print(f"{len(TESTS) - failures}/{len(TESTS)} ok")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
