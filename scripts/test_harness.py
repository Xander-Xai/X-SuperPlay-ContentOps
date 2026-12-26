#!/usr/bin/env python3
"""Honest summary harness for the standalone test suites.

Every suite prints its own per-check lines (``[ok]``, ``[skip]``). A runner that
only counts failures and then prints ``All N tests passed`` hides skipped checks:
a CI host without ffmpeg or the pinned runtime would look identical to a host
that proved everything. This harness records skipped outcomes separately:

  * a raised unittest.SkipTest is a skip;
  * a check that printed a ``[skip]`` / ``[SKIPPED]`` / leading ``SKIP`` marker
    and no success marker is a skip;
  * executed = passed + failed + errors, and skipped is reported on its own;
  * ``All N ... passed`` is printed only when every declared test actually ran
    and passed. Hidden or zero-executed suites print ``NOT_RUN`` instead.

Stdlib only; read-only outside stdout.
"""

from __future__ import annotations

import contextlib
import io
import re
import sys
import unittest
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, TextIO

_SKIP_RE = re.compile(r"(?i)^\s*(?:\[\s*skip(?:ped)?\s*\]|skip\b)")
_OK_RE = re.compile(r"(?i)^\s*(?:\[\s*ok\s*\]|ok\s{2,})")


class _Tee(io.TextIOBase):
    def __init__(self, stream: TextIO) -> None:
        self._stream = stream
        self.chunks: list[str] = []

    def write(self, text: str) -> int:
        self.chunks.append(text)
        self._stream.write(text)
        return len(text)

    def flush(self) -> None:
        self._stream.flush()

    @property
    def text(self) -> str:
        return "".join(self.chunks)


@dataclass
class Outcome:
    name: str
    status: str  # passed | skipped | failed | error
    detail: str = ""

    def as_dict(self) -> dict[str, str]:
        return {"name": self.name, "status": self.status, "detail": self.detail}


@dataclass
class Summary:
    label: str
    outcomes: list[Outcome] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.outcomes)

    @property
    def passed(self) -> int:
        return sum(1 for row in self.outcomes if row.status == "passed")

    @property
    def skipped(self) -> int:
        return sum(1 for row in self.outcomes if row.status == "skipped")

    @property
    def failed(self) -> int:
        return sum(1 for row in self.outcomes if row.status == "failed")

    @property
    def errors(self) -> int:
        return sum(1 for row in self.outcomes if row.status == "error")

    @property
    def failures(self) -> int:
        return self.failed + self.errors

    @property
    def executed(self) -> int:
        return self.passed + self.failures

    def as_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "total": self.total,
            "passed": self.passed,
            "skipped": self.skipped,
            "failed": self.failed,
            "errors": self.errors,
            "executed": self.executed,
            "outcomes": [row.as_dict() for row in self.outcomes],
        }


def _named(item: Any) -> tuple[str, Callable[[], None]]:
    if isinstance(item, tuple) and len(item) >= 2:
        return str(item[0]), item[1]
    return getattr(item, "__name__", repr(item)), item


def _is_skip_exception(exc: BaseException) -> bool:
    return isinstance(exc, unittest.SkipTest) or type(exc).__name__ == "SkipTest"


def _output_is_skip(output: str) -> bool:
    lines = output.splitlines()
    has_skip = any(_SKIP_RE.search(line) for line in lines)
    has_ok = any(_OK_RE.search(line) for line in lines)
    return has_skip and not has_ok


def run_tests(tests: Iterable[Any], label: str, *, stream: TextIO | None = None) -> Summary:
    """Run each test, teeing its output, and classify it honestly."""
    summary = Summary(label)
    target = stream if stream is not None else sys.stdout
    for item in tests:
        name, fn = _named(item)
        tee = _Tee(target)
        exc: BaseException | None = None
        try:
            with contextlib.redirect_stdout(tee):
                fn()
        except BaseException as caught:  # noqa: BLE001 - classified below
            exc = caught
        if exc is None:
            status = "skipped" if _output_is_skip(tee.text) else "passed"
            summary.outcomes.append(Outcome(name, status))
            continue
        if isinstance(exc, AssertionError):
            detail = str(exc)
            summary.outcomes.append(Outcome(name, "failed", detail))
            target.write(f"[FAIL] {name}: {detail}\n")
        elif _is_skip_exception(exc):
            detail = str(exc)
            summary.outcomes.append(Outcome(name, "skipped", detail))
            if not _SKIP_RE.search(tee.text):
                target.write(f"[SKIP] {name}: {detail}\n")
        else:
            detail = repr(exc)
            summary.outcomes.append(Outcome(name, "error", detail))
            target.write(f"[ERR ] {name}: {detail}\n")
    return summary


def render_summary(summary: Summary) -> str:
    label = summary.label
    total = summary.total
    if total == 0:
        return f"NOT_RUN: 0 {label} tests declared or executed (no pass claim)."
    if summary.failures:
        return (
            f"{summary.failures} of {total} {label} tests failed "
            f"({summary.passed} passed, {summary.skipped} skipped, "
            f"{summary.executed} of {total} executed)."
        )
    if summary.skipped:
        if summary.executed == 0:
            return (
                f"NOT_RUN: 0 executed, {summary.skipped} skipped, "
                f"{summary.passed} passed, 0 failed ({total} declared); "
                f"no pass claim."
            )
        return (
            f"{summary.passed} passed, {summary.skipped} skipped, 0 failed "
            f"({summary.executed} of {total} executed)."
        )
    return (
        f"All {total} {label} tests passed "
        f"({summary.executed}/{total} executed, 0 skipped)."
    )


def exit_code(summary: Summary) -> int:
    if summary.total == 0:
        return 1
    return 1 if summary.failures else 0


def run_suite(tests: Iterable[Any], label: str, *, stream: TextIO | None = None) -> int:
    target = stream if stream is not None else sys.stdout
    summary = run_tests(tests, label, stream=target)
    print()
    print(render_summary(summary))
    return exit_code(summary)


if __name__ == "__main__":
    print("This module is a helper for standalone suites; run a tests/test_*.py file.")
    sys.exit(2)
