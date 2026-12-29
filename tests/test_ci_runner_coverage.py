#!/usr/bin/env python3
"""Guard: every manual-runner test suite executes every top-level ``test_*``.

A suite with its own ``main()`` / ``if __name__ == "__main__"`` runner that
lists test callables explicitly can silently omit one: the file still exits 0
and CI still reports green while the omitted test never ran. This guard
AST-parses every ``tests/test_*.py`` file and fails when a manual-runner suite
omits a top-level ``def test_*`` function. Suites that discover tests through
``unittest.main``, ``pytest.main``, ``globals()``, or ``inspect.getmembers()``
are self-collecting and are not flagged. Suites that use a local registration
decorator are checked per function: decorated ``test_*`` functions are covered
while undecorated ones are flagged.

Run: python tests/test_ci_runner_coverage.py
"""
from __future__ import annotations

import ast
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _top_level_test_functions(
    tree: ast.Module,
) -> list[ast.FunctionDef | ast.AsyncFunctionDef]:
    return [
        node for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name.startswith("test_")
    ]


def _is_main_guard(test: ast.expr) -> bool:
    return (
        isinstance(test, ast.Compare)
        and isinstance(test.left, ast.Name)
        and test.left.id == "__name__"
        and len(test.ops) == 1
        and isinstance(test.ops[0], ast.Eq)
        and len(test.comparators) == 1
        and isinstance(test.comparators[0], ast.Constant)
        and test.comparators[0].value == "__main__"
    )


def _has_manual_runner(tree: ast.Module) -> bool:
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "main":
            return True
        if isinstance(node, ast.If) and _is_main_guard(node.test):
            return True
    return False


def _dotted_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _dotted_name(node.value)
        return f"{base}.{node.attr}" if base else node.attr
    if isinstance(node, ast.Call):
        return _dotted_name(node.func)
    return ""


def _registration_decorators(tree: ast.Module) -> set[str]:
    """Local decorators that append into a collection (decorator registration)."""
    names: set[str] = set()
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef):
            continue
        for inner in ast.walk(node):
            if isinstance(inner, ast.Call):
                func = inner.func
                if isinstance(func, ast.Attribute) and func.attr in {
                    "append", "extend", "add", "insert",
                }:
                    names.add(node.name)
                    break
    return names


def _is_self_collecting(tree: ast.Module) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = _dotted_name(node.func)
            if name in {
                "globals",
                "unittest.main",
                "pytest.main",
                "inspect.getmembers",
            }:
                return True
    return False


def _omitted_tests(source: str) -> list[str]:
    """Top-level ``test_*`` functions a manual runner never references."""
    tree = ast.parse(source)
    tests = _top_level_test_functions(tree)
    if not tests or not _has_manual_runner(tree):
        return []
    if _is_self_collecting(tree):
        return []
    loaded = {
        node.id for node in ast.walk(tree)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
    }
    registering = _registration_decorators(tree)
    return [
        test.name
        for test in tests
        if not (
            test.name in loaded
            or any(_dotted_name(d) in registering for d in test.decorator_list)
        )
    ]


def collect_omissions(tests_dir: Path) -> dict[str, list[str]]:
    omissions: dict[str, list[str]] = {}
    for path in sorted(Path(tests_dir).glob("test_*.py")):
        missing = _omitted_tests(path.read_text(encoding="utf-8"))
        if missing:
            omissions[path.name] = missing
    return omissions


def test_every_manual_runner_suite_references_every_top_level_test():
    omissions = collect_omissions(ROOT / "tests")
    assert omissions == {}, (
        "manual-runner suite(s) omit top-level test functions: "
        + "; ".join(f"{name}: {', '.join(missing)}"
                    for name, missing in omissions.items())
    )
    print("[ok] every manual-runner suite references every top-level test_*")


def test_detector_catches_an_omitted_test():
    source = (
        "def test_one():\n"
        "    assert True\n\n"
        "def test_two():\n"
        "    assert True\n\n"
        "def main():\n"
        "    tests = (test_one,)\n"
        "    for test in tests:\n"
        "        test()\n"
    )
    assert _omitted_tests(source) == ["test_two"], _omitted_tests(source)
    print("[ok] detector catches an omitted test in a manual runner")


def test_detector_ignores_self_collecting_suites():
    decorated = (
        "TESTS = []\n\n"
        "def register(fn):\n"
        "    TESTS.append(fn)\n"
        "    return fn\n\n"
        "@register\n"
        "def test_one():\n"
        "    assert True\n\n"
        "def main():\n"
        "    for fn in TESTS:\n"
        "        fn()\n"
    )
    globals_runner = (
        "def test_one():\n"
        "    assert True\n\n"
        "def main():\n"
        "    tests = [v for k, v in globals().items() if k.startswith('test_')]\n"
        "    for fn in tests:\n"
        "        fn()\n"
    )
    unittest_runner = (
        "import unittest\n\n"
        "class TestOne(unittest.TestCase):\n"
        "    def test_one(self):\n"
        "        self.assertTrue(True)\n\n"
        "if __name__ == '__main__':\n"
        "    unittest.main()\n"
    )
    pytest_runner = (
        "import pytest\n\n"
        "def test_one():\n"
        "    assert True\n\n"
        "if __name__ == '__main__':\n"
        "    sys.exit(pytest.main([__file__]))\n"
    )
    for label, source in (
        ("decorator", decorated),
        ("globals", globals_runner),
        ("unittest", unittest_runner),
        ("pytest", pytest_runner),
    ):
        assert _omitted_tests(source) == [], (label, _omitted_tests(source))
    print("[ok] detector ignores decorator/unittest/pytest/globals suites")


def test_collect_omissions_reports_only_the_broken_suite():
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        (folder / "test_good.py").write_text(
            "def test_a():\n    assert True\n\n"
            "def main():\n    tests = (test_a,)\n    tests[0]()\n",
            encoding="utf-8")
        (folder / "test_bad.py").write_text(
            "def test_a():\n    assert True\n\n"
            "def test_b():\n    assert True\n\n"
            "def main():\n    tests = (test_a,)\n    tests[0]()\n",
            encoding="utf-8")
        omissions = collect_omissions(folder)
    assert omissions == {"test_bad.py": ["test_b"]}, omissions
    print("[ok] collect_omissions reports only the broken suite")


def test_detector_distinguishes_inspect_signature_from_getmembers():
    signature_runner = (
        "import inspect\n"
        "import tempfile\n"
        "from pathlib import Path\n\n"
        "def test_one(tmp_path):\n"
        "    assert tmp_path.exists()\n\n"
        "def test_omitted():\n"
        "    assert True\n\n"
        "def main():\n"
        "    for fn in (test_one,):\n"
        "        if 'tmp_path' in inspect.signature(fn).parameters:\n"
        "            with tempfile.TemporaryDirectory() as td:\n"
        "                fn(Path(td))\n"
        "        else:\n"
        "            fn()\n"
    )
    getmembers_runner = (
        "import inspect\n"
        "import sys\n\n"
        "def test_one():\n"
        "    assert True\n\n"
        "def main():\n"
        "    for name, fn in inspect.getmembers(sys.modules[__name__], inspect.isfunction):\n"
        "        if name.startswith('test_'):\n"
        "            fn()\n"
    )
    assert _omitted_tests(signature_runner) == ["test_omitted"], _omitted_tests(signature_runner)
    assert _omitted_tests(getmembers_runner) == [], _omitted_tests(getmembers_runner)
    print("[ok] detector checks inspect.signature runners and ignores inspect.getmembers suites")


def test_detector_catches_undecorated_test_in_decorator_suite():
    source = (
        "TESTS = []\n\n"
        "def register(fn):\n"
        "    TESTS.append(fn)\n"
        "    return fn\n\n"
        "@register\n"
        "def test_decorated():\n"
        "    assert True\n\n"
        "def test_forgotten():\n"
        "    assert True\n\n"
        "def main():\n"
        "    for fn in TESTS:\n"
        "        fn()\n"
    )
    assert _omitted_tests(source) == ["test_forgotten"], _omitted_tests(source)
    print("[ok] detector catches an undecorated test_* in a decorator-registered suite")


def main() -> int:
    tests = (
        test_every_manual_runner_suite_references_every_top_level_test,
        test_detector_catches_an_omitted_test,
        test_detector_ignores_self_collecting_suites,
        test_collect_omissions_reports_only_the_broken_suite,
        test_detector_distinguishes_inspect_signature_from_getmembers,
        test_detector_catches_undecorated_test_in_decorator_suite,
    )
    for test in tests:
        test()
    print(f"All {len(tests)} CI runner coverage tests passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
