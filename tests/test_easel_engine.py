#!/usr/bin/env python3
"""Tests for the single-engine Easel tool: show/verify/install refuse safely.

Everything runs against a temporary repository root; nothing here touches the
real `runtime/easel-pins.json`, and no network call is made.

Run: python tests/test_easel_engine.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import easel_engine as engine_tool  # noqa: E402
from contentops.easel import pins  # noqa: E402

COMMIT_A = "a" * 40
_REAL_LOAD = pins.load


def _engine() -> pins.Engine:
    return pins.Engine(
        engine_id="v0.3.0", role="production", repo="https://github.com/ZJU-REAL/Easel.git",
        tag="v0.3.0", commit=COMMIT_A, layout="builtin", skill_root="skills/builtin",
        root=".runtime/easel-v030", installed=True, tree_sha256="b" * 64,
        blob_count=1073, blob_count_basis="fixture", license_spdx="Apache-2.0",
        repo_id="ZJU-REAL/Easel", agpl_vendored=(), note="", raw={},
    )


class _Fixture:
    """A temporary workspace with one declared engine."""

    def __init__(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "runtime").mkdir()
        self.engine = _engine()
        self.registry_path = self.root / "runtime" / "easel-pins.json"
        self.lock_path = self.root / "runtime" / "easel.lock.json"
        self.registry_path.write_text(json.dumps({
            "schema": pins.SCHEMA,
            "active": "v0.3.0",
            "workbench_engine": "v0.3.0",
            "engines": {"v0.3.0": {
                "role": self.engine.role, "repo": self.engine.repo, "tag": self.engine.tag,
                "commit": self.engine.commit, "layout": self.engine.layout,
                "skill_root": self.engine.skill_root, "root": self.engine.root,
                "repo_id": self.engine.repo_id,
            }},
        }, indent=2), encoding="utf-8")
        self.lock_path.write_text(json.dumps({
            "repo": self.engine.repo, "tag": self.engine.tag, "commit": self.engine.commit,
            "derived_from": "runtime/easel-pins.json",
        }, indent=2), encoding="utf-8")

    def make_tree(self) -> None:
        (self.root / self.engine.root).mkdir(parents=True, exist_ok=True)

    def patched(self):
        fixture = self

        class _Ctx:
            def __enter__(self):
                self._stack = []
                for target, attr, value in [
                    (engine_tool, "ROOT", fixture.root),
                    (engine_tool, "REGISTRY", fixture.registry_path),
                    (engine_tool, "LOCK", fixture.lock_path),
                    (engine_tool.pins, "load",
                     lambda root=None: _REAL_LOAD(fixture.root)),
                    (engine_tool.pins, "get",
                     lambda engine_id, root=None: _REAL_LOAD(fixture.root).engines[engine_id]),
                ]:
                    patcher = mock.patch.object(target, attr, value)
                    patcher.start()
                    self._stack.append(patcher)
                return fixture

            def __exit__(self, *exc):
                for patcher in reversed(self._stack):
                    patcher.stop()
                return False

        return _Ctx()

    def close(self) -> None:
        self.tmp.cleanup()


def _args(**kwargs):
    base = {"engine": None, "json": True, "source": None}
    base.update(kwargs)
    return mock.Mock(**base)


def test_verify_not_installed_refuses_without_a_record():
    fixture = _Fixture()
    try:
        with fixture.patched():
            code = engine_tool.cmd_verify(_args(engine="v0.3.0"))
        assert code == 3, code
        assert not (fixture.root / "runtime" / "easel-runtime.json").exists()
    finally:
        fixture.close()


def test_verify_records_the_single_provenance_file():
    fixture = _Fixture()
    try:
        fixture.make_tree()
        with fixture.patched(), mock.patch.object(
                engine_tool, "_verify",
                return_value={"status": "VERIFIED",
                              "method": "upstream_overlay_and_generated_profiles",
                              "matched": 1071, "expected_commit": COMMIT_A}):
            code = engine_tool.cmd_verify(_args(engine="v0.3.0"))
        assert code == 0, code
        record = json.loads(
            (fixture.root / "runtime" / "easel-runtime.json").read_text(encoding="utf-8"))
        assert record["engine_id"] == "v0.3.0", record
        assert record["verified"] is True, record
        assert record["content_verified_files"] == 1071, record
        assert not (fixture.root / "runtime" / "easel-runtime-v0.3.0.json").exists()
    finally:
        fixture.close()


def test_install_refuses_a_non_empty_target():
    fixture = _Fixture()
    try:
        tree = fixture.root / fixture.engine.root
        tree.mkdir(parents=True)
        (tree / "pyproject.toml").write_text("existing", encoding="utf-8")
        with fixture.patched():
            code = engine_tool.cmd_install(
                _args(engine="v0.3.0", source=str(fixture.root)))
        assert code == 4, code
        assert (tree / "pyproject.toml").read_text(encoding="utf-8") == "existing"
    finally:
        fixture.close()


def test_install_refuses_a_source_that_does_not_match_the_index():
    fixture = _Fixture()
    try:
        source = fixture.root / "source"
        source.mkdir()
        (source / "pyproject.toml").write_text("different bytes", encoding="utf-8")
        index = {"commit": COMMIT_A, "files": {"pyproject.toml": "0" * 40}}
        (fixture.root / "runtime" / "easel-workbench-upstream-tree.json").write_text(
            json.dumps(index), encoding="utf-8")
        with fixture.patched():
            code = engine_tool.cmd_install(
                _args(engine="v0.3.0", source=str(source)))
        assert code == 5, code
        assert not (fixture.root / fixture.engine.root).exists(), "a refusal must not half-install"
    finally:
        fixture.close()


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
