#!/usr/bin/env python3
"""Validate that the three platform-coverage sources agree on the canonical ID set.

Checks, with no network calls and no third-party dependencies:
  1. Platform-Repository-Registry.yaml  platform_coverage.canonical_ids
  2. Platform-Portfolio-Canonical-20261025.yaml  platforms + candidates
  3. Platform-Operating-Matrix.md  table rows

All three must contain exactly the same 20 platform IDs, split 10 adopted / 10 candidate.

This is a format-convention guard, not a YAML or Markdown parser: adding,
removing or reclassifying a canonical platform requires updating this script,
its tests, and the cross-repository mirror on purpose.
"""
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "03-Execution/Platform-Repository-Registry.yaml"
PORTFOLIO = ROOT / "03-Execution/Platform-Portfolio-Canonical-20261025.yaml"
MATRIX = ROOT / "03-Execution/Platform-Operating-Matrix.md"

ADOPTED = {
    "douyin": "抖音",
    "xiaohongshu": "小红书",
    "bilibili": "B站",
    "wechat_channels": "视频号",
    "wechat_official_account": "公众号",
    "zhihu": "知乎",
    "csdn": "CSDN",
    "youtube": "YouTube",
    "x": "X",
    "github": "GitHub",
}
CANDIDATES = {
    "juejin": "稀土掘金",
    "linkedin": "LinkedIn",
    "reddit": "Reddit",
    "tiktok": "TikTok",
    "kuaishou": "快手",
    "weibo": "微博",
    "toutiao": "头条号",
    "threads": "Threads",
    "instagram": "Instagram",
    "facebook": "Facebook",
}
EXPECTED = {**ADOPTED, **CANDIDATES}


class FormatError(Exception):
    """Raised when an input file no longer matches the expected textual shape."""


def registry_ids(text):
    block = text.split("canonical_ids:", 1)
    if len(block) != 2:
        raise FormatError("registry has no platform_coverage.canonical_ids block")
    body = re.split(r"^  \w", block[1], maxsplit=1, flags=re.M)[0]
    return re.findall(r"^    - ([a-z_]+)$", body, re.M)


def portfolio_ids(text):
    if "\ncandidates:" not in text:
        raise FormatError("portfolio has no candidates: block")
    adopted_text, candidates_text = text.split("\ncandidates:", 1)
    adopted = re.findall(r"^  - \{id: ([a-z_]+), name: ", adopted_text, re.M)
    candidates = re.findall(r"^  - \{id: ([a-z_]+), name: ", candidates_text, re.M)
    return adopted, candidates


def matrix_names(text):
    names = []
    for line in text.splitlines():
        if not line.startswith("| "):
            continue
        first = line.split("|")[1].strip()
        if first in {"平台", ""} or set(first) <= {"-"}:
            continue
        names.append(first)
    return names


def registry_execution_repos(text):
    """Map bound canonical platform id -> execution repo declared in platform_repositories.

    Only platforms present in the `platform_repositories` block are returned; a
    platform absent from that block is unbound here and its portfolio entry must
    be null.
    """
    if "platform_repositories:" not in text:
        raise FormatError("registry has no platform_repositories block")
    block = text.split("platform_repositories:", 1)[1]
    block = re.split(r"^[a-z_]+:", block, maxsplit=1, flags=re.M)[0]
    repos = {}
    current = None
    for line in block.splitlines():
        entry = re.match(r"^  ([a-z_]+):\s*$", line)
        if entry:
            current = entry.group(1)
            continue
        repo = re.match(r"^    repo:\s*(\S+)\s*$", line)
        if repo and current:
            repos[current] = repo.group(1)
    return repos


def portfolio_execution_repos(text):
    """Map canonical platform id -> execution repo declared in the platform list."""
    repos = {}
    for match in re.finditer(
        r"^  - \{id: ([a-z_]+), name: .*?, execution_repo: ([^},]+)\}", text, re.M
    ):
        repos[match.group(1)] = match.group(2).strip()
    return repos


def normalize_repo(repo):
    """`null` and missing both mean 'no execution repository'."""
    if repo is None:
        return None
    return None if repo in {"null", "None", "~"} else repo


def compare_execution_repos(registry_text, portfolio_text):
    """Registry and the machine-readable portfolio must name the same repo per platform."""
    failures = []
    try:
        registry_repos = registry_execution_repos(registry_text)
    except FormatError as exc:
        return [str(exc)]
    portfolio_repos = portfolio_execution_repos(portfolio_text)

    for platform_id, registry_repo in sorted(registry_repos.items()):
        if platform_id not in portfolio_repos:
            failures.append(
                f"execution repo mismatch for {platform_id}: "
                f"registry={registry_repo} portfolio=<missing entry>"
            )
            continue
        if normalize_repo(registry_repo) != normalize_repo(portfolio_repos[platform_id]):
            failures.append(
                f"execution repo mismatch for {platform_id}: "
                f"registry={registry_repo} portfolio={portfolio_repos[platform_id]}"
            )

    for platform_id, portfolio_repo in sorted(portfolio_repos.items()):
        if platform_id in registry_repos:
            continue
        if normalize_repo(portfolio_repo) is not None:
            failures.append(
                f"execution repo mismatch for {platform_id}: "
                f"registry=<unbound> portfolio={portfolio_repo}"
            )
    return failures


def compare(registry_text, portfolio_text, matrix_text):
    """Return a list of human-readable failures for the given file contents."""
    failures = []

    try:
        reg = registry_ids(registry_text)
    except FormatError as exc:
        reg = []
        failures.append(str(exc))
    try:
        adopted, candidates = portfolio_ids(portfolio_text)
    except FormatError as exc:
        adopted, candidates = [], []
        failures.append(str(exc))
    matrix = matrix_names(matrix_text)

    for label, got, expected in (
        ("registry canonical_ids", reg, EXPECTED),
        ("portfolio platforms", adopted, ADOPTED),
        ("portfolio candidates", candidates, CANDIDATES),
        ("matrix platform names", matrix, set(EXPECTED.values())),
    ):
        got_set = set(got)
        if len(got) != len(got_set):
            failures.append(f"{label}: duplicate entries in {sorted(got)}")
        if got_set != set(expected):
            missing = sorted(set(expected) - got_set)
            extra = sorted(got_set - set(expected))
            failures.append(f"{label}: missing={missing} unexpected={extra}")

    if len(reg) != 20:
        failures.append(f"registry must list 20 canonical ids, got {len(reg)}")
    if len(adopted) != 10 or len(candidates) != 10:
        failures.append(
            f"portfolio split must be 10 adopted / 10 candidate, "
            f"got {len(adopted)}/{len(candidates)}"
        )
    failures.extend(compare_execution_repos(registry_text, portfolio_text))
    return failures


def read(path):
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise FormatError(f"cannot read {path}: {exc}") from exc


def main():
    try:
        failures = compare(read(REGISTRY), read(PORTFOLIO), read(MATRIX))
    except FormatError as exc:
        sys.exit(f"FAIL: {exc}")
    if failures:
        sys.exit("FAIL: " + " ; ".join(failures))
    print(
        "PASS: registry, portfolio and operating matrix agree on "
        "20 canonical platforms (10 adopted / 10 candidate)"
    )


if __name__ == "__main__":
    main()
