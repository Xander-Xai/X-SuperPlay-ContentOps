#!/usr/bin/env python3
"""Validate that the three platform-coverage sources agree on the canonical ID set.

Checks, with no network calls and no third-party dependencies:
  1. Platform-Repository-Registry.yaml  platform_coverage.canonical_ids
  2. Platform-Portfolio-Canonical-20261025.yaml  platforms + candidates
  3. Platform-Operating-Matrix.md  table rows

All three must contain exactly the same 14 platform IDs, split 10 adopted / 4 candidate.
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
}
EXPECTED = {**ADOPTED, **CANDIDATES}


def registry_ids(text):
    block = text.split("canonical_ids:", 1)
    if len(block) != 2:
        sys.exit("FAIL: registry has no platform_coverage.canonical_ids block")
    body = re.split(r"^  \w", block[1], maxsplit=1, flags=re.M)[0]
    return re.findall(r"^    - ([a-z_]+)$", body, re.M)


def portfolio_ids(text):
    adopted = re.findall(r"^  - \{id: ([a-z_]+), name: ", text.split("\ncandidates:", 1)[0], re.M)
    candidates = re.findall(r"^  - \{id: ([a-z_]+), name: ", text.split("\ncandidates:", 1)[1], re.M)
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


failures = []

reg = registry_ids(REGISTRY.read_text(encoding="utf-8"))
adopted, candidates = portfolio_ids(PORTFOLIO.read_text(encoding="utf-8"))
matrix = matrix_names(MATRIX.read_text(encoding="utf-8"))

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

if len(reg) != 14:
    failures.append(f"registry must list 14 canonical ids, got {len(reg)}")
if len(adopted) != 10 or len(candidates) != 4:
    failures.append(f"portfolio split must be 10 adopted / 4 candidate, got {len(adopted)}/{len(candidates)}")

if failures:
    sys.exit("FAIL: " + " ; ".join(failures))
print("PASS: registry, portfolio and operating matrix agree on 14 canonical platforms (10 adopted / 4 candidate)")
