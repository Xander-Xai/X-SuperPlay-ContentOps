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
import re
import shutil
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from contentops.easel import pins  # noqa: E402
from process_utils import hidden_run  # noqa: E402
import resolve_easel as rez  # noqa: E402

WRAPPER_PS1 = ROOT / "scripts" / "bootstrap.ps1"
WRAPPER_SH = ROOT / "scripts" / "bootstrap.sh"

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


# --- entrypoint wrappers must delegate to the guarded resolver --------------
# These are static text checks plus native parse-only syntax validation. The
# wrappers are never invoked, so nothing here can clone, fetch, checkout, move
# a runtime directory or switch an engine.

def _wrapper_code(path: Path) -> str:
    """Script text with comment-only lines removed (static checks only)."""
    text = path.read_text(encoding="utf-8")
    return "\n".join(
        line for line in text.splitlines()
        if not line.lstrip().startswith("#")
    )


def test_bootstrap_wrappers_delegate_acquisition_to_guarded_resolver():
    cases = (
        (
            WRAPPER_PS1,
            r"&\s*python\s+\$Resolver\s+--bootstrap",
            (r"\$Resolver\s*=\s*Join-Path\s+\$Root\s+'scripts/resolve_easel\.py'",),
            ("Require-Tool git", "Require-Tool ffmpeg", "Require-Tool ffprobe",
             "Require-Tool python", "Require-Tool node",
             "runtime/easel.lock.json", "ConvertFrom-Json"),
        ),
        (
            WRAPPER_SH,
            r'python3\s+"\$RESOLVER"\s+--bootstrap',
            (r'RESOLVER="\$ROOT/scripts/resolve_easel\.py"',),
            ("require_tool git", "require_tool ffmpeg", "require_tool ffprobe",
             "require_tool python3", "require_tool node",
             "runtime/easel.lock.json", "EXPECTED="),
        ),
    )
    for path, invocation, resolver_defs, prerequisites in cases:
        code = _wrapper_code(path)
        inv = re.search(invocation, code, re.MULTILINE)
        assert inv, f"{path.name} does not invoke the guarded resolver"
        for pattern in resolver_defs:
            assert re.search(pattern, code), f"{path.name} missing resolver path {pattern}"
        for forbidden in (
            r"\bgit\s+clone\b", r"\bgit\s+fetch\b", r"\bgit\s+checkout\b",
            r"\bgit\s+rev-parse\b", r"\.runtime(?=[/\\]|$)",
        ):
            assert not re.search(forbidden, code), \
                f"{path.name} still performs its own acquisition/path handling: {forbidden}"
        for prereq in prerequisites:
            idx = code.find(prereq)
            assert idx != -1, f"{path.name} dropped prerequisite/check: {prereq}"
            assert idx < inv.start(), f"{path.name} invokes resolver before {prereq}"
        doctor = code.find("scripts/doctor.py")
        assert doctor != -1 and doctor > inv.start(), \
            f"{path.name} runs doctor before the guarded resolver"


def test_bootstrap_wrappers_use_safe_root_and_propagate_exit_code():
    ps_code = _wrapper_code(WRAPPER_PS1)
    for pattern in (
        r"\$ScriptDir\s*=\s*Split-Path -Parent \$MyInvocation\.MyCommand\.Path",
        r"Resolve-Path -LiteralPath \(Join-Path \$ScriptDir '\.\.'\)",
        r"\[System\.IO\.Path\]::IsPathRooted\(\$Root\)",
        r"\[System\.IO\.Path\]::GetPathRoot\(\$Root\)",
        r"Test-Path -LiteralPath \$Resolver -PathType Leaf",
        r"Get-Content -LiteralPath \$Lock -Raw",
        r"\$resolverExit\s*=\s*\$LASTEXITCODE",
        r"exit \$resolverExit",
    ):
        assert re.search(pattern, ps_code), \
            f"bootstrap.ps1 missing safe-root/exit rule: {pattern}"
    ps_inv = re.search(r"&\s*python\s+\$Resolver\s+--bootstrap", ps_code)
    ps_cap = re.search(r"\$resolverExit\s*=\s*\$LASTEXITCODE", ps_code)
    ps_exit = re.search(r"exit \$resolverExit", ps_code)
    assert ps_inv and ps_cap and ps_exit
    assert ps_inv.end() < ps_cap.start() < ps_exit.start()
    assert not re.search(r"&\s*python\s+['\"]?scripts[\\/]", ps_code)

    sh_code = _wrapper_code(WRAPPER_SH)
    for pattern in (
        r'SCRIPT_DIR=.*BASH_SOURCE\[0\]',
        r'ROOT=.*\$SCRIPT_DIR/\.\.',
        r'-z "\$ROOT"',
        r'"\$ROOT" == "/"',
        r'-f "\$RESOLVER"',
        r"python3 -c .*sys\.argv\[1\]",
        r"\bstatus=\$\?",
        r'exit "\$status"',
    ):
        assert re.search(pattern, sh_code), \
            f"bootstrap.sh missing safe-root/exit rule: {pattern}"
    sh_inv = re.search(r'python3\s+"\$RESOLVER"\s+--bootstrap', sh_code)
    sh_else = re.search(r'else\s*\n\s*status=\$\?', sh_code)
    sh_exit = re.search(r'exit "\$status"', sh_code)
    assert sh_inv and sh_else and sh_exit
    assert sh_inv.end() < sh_else.start() < sh_exit.start()
    assert not re.search(r'(?m)^\s*python3?\s+["\']?scripts/', sh_code)
    assert "'$LOCK'" not in sh_code, \
        "bootstrap.sh must pass the lock path as an argument, not interpolate it into Python"


def _find_native(name: str) -> str | None:
    exe = shutil.which(name)
    if exe:
        return exe
    if os.name == "nt" and name == "bash":
        for candidate in (r"C:\Program Files\Git\bin\bash.exe",
                          r"C:\Program Files\Git\usr\bin\bash.exe"):
            if Path(candidate).is_file():
                return candidate
    return None


def test_bootstrap_wrappers_parse_with_native_syntax_only():
    parsed = []
    bash_exe = _find_native("bash")
    if bash_exe:
        # `bash -n` parses without executing any command in the script. Feed the
        # source through stdin so native Windows Bash, Git Bash and WSL Bash all
        # receive the same bytes without translating an absolute Windows path
        # into their own filesystem namespace. Send raw LF bytes with text=False:
        # text-mode stdin would translate \n to \r\n on Windows and break bash -n.
        sh_source = WRAPPER_SH.read_text(encoding="utf-8").replace("\r\n", "\n")
        result = hidden_run([bash_exe, "-n"], input=sh_source.encode("utf-8"),
                            text=False, timeout=30)
        assert result.returncode == 0, \
            f"bash -n failed: {result.stderr or result.stdout}"
        invalid = hidden_run([bash_exe, "-n"], input=b"if then\n",
                             text=False, timeout=30)
        assert invalid.returncode != 0, \
            "bash -n accepted invalid syntax fed over the same LF stdin transport"
        parsed.append("bash")

    ps_exe = _find_native("pwsh") or _find_native("powershell")
    if ps_exe:
        # Parser.ParseFile only parses the AST; it never runs the script.
        script_path = str(WRAPPER_PS1).replace("'", "''")
        command = (
            "$tokens=$null;$errors=$null;"
            f"[void][System.Management.Automation.Language.Parser]::ParseFile('{script_path}',"
            "[ref]$tokens,[ref]$errors);"
            "if($errors -and $errors.Count -gt 0){"
            "$errors | ForEach-Object { Write-Output $_.Message }; exit 1 }"
        )
        result = hidden_run([ps_exe, "-NoLogo", "-NoProfile", "-NonInteractive",
                             "-Command", command], timeout=60)
        assert result.returncode == 0, \
            f"PowerShell parser failed: {result.stdout or result.stderr}"
        parsed.append("powershell")

    if not parsed:
        print("  native syntax parse: SKIPPED (neither bash nor PowerShell available)")
    else:
        print(f"  native syntax parse: {', '.join(parsed)}")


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
