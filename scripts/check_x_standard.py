#!/usr/bin/env python3
"""Fail when an active X surface restates cadence or revives a legacy quota.

The only files allowed to state cadence numbers are the two authority files:
the project standard and the account DNA. Every other operational surface links
to them. Old V1.2/V1.3/V1.4 numbers live only under research/archive/.

Read-only and stdlib-only. Exit 0 when clean, 1 on any finding.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import List, Tuple

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.publish.x_account import check_x_account  # noqa: E402

DNA = Path("config/accounts/x-superplay-english.json")

#: These two files own the current numbers. Everything else links here.
AUTHORITY_FILES = {
    "config/accounts/x-superplay-english.json",
    "projects/x-growth-en/README.md",
}

#: The active X surfaces a person or an agent reads while operating the account.
OPERATIONAL_SURFACES = (
    "config/accounts/prompts/x-superplay-english.prompt.md",
    "docs/X-DISCUSSION-CANDIDATES.md",
    "docs/X-LOCAL-LEARNING-LOOP.md",
    "projects/x-growth-en/README.md",
    "projects/x-growth-en/original-content-rewards-90d.md",
    "projects/x-growth-en/project.yaml",
    "projects/x-growth-en/templates/x-rewards-weekly-review.md",
    "skills/x-high-engagement-copywriter/SKILL.md",
    "skills/x-organic-growth-operator/SKILL.md",
)

#: Numbers that are current per-post gate values, not cadence. Strip before scanning.
TECHNICAL_ALLOWLIST = (
    r"24\s*/\s*30",
    r"20\s*/\s*30",
    r"1600\s*[x×]\s*900",
    r"T\s*\+\s*2[47]\s*[HhDd]",
    r"T\s*\+\s*7\s*[Dd]",
    r"7\s*/\s*14",
    r"280",
    r"160\s*(?:weighted\s+characters|字符|character)",
    r"168\s*h(?:ours)?",
    r"24\s*/\s*7",
    r"400\s*px",
)

LEGACY_RULES: Tuple[Tuple[str, str], ...] = (
    ("legacy_a40", r"\bA40\b"),
    ("legacy_b40", r"\bB40\b"),
    ("legacy_c80", r"\bC80\b"),
    ("legacy_zh20", r"\bzh\s*20\b"),
    ("legacy_en4", r"\ben\s*4\b"),
    ("legacy_version", r"\bV1\.[0-9]\b"),
    ("legacy_160_replies", r"160\s*(?:条|回复|replies|reply)"),
    ("legacy_24_originals", r"24\s*(?:条原创|原创|originals?)"),
    ("legacy_168_week", r"168\s*(?:条|/|per\s+week|week|周)"),
    ("legacy_100_replies", r"100\s*(?:条|回复|replies|reply)"),
    ("legacy_28_week", r"28\s*/\s*week"),
    ("legacy_4_day", r"\b4\s*/\s*day\b"),
)

CADENCE_RULES: Tuple[Tuple[str, str], ...] = (
    ("cadence_originals", r"(?:每日|每天|约|about)?\s*2\s*(?:条原创|original\s+posts?)"),
    ("cadence_range", r"\b0\s*[-–]\s*3\s*(?:条|range)"),
    ("cadence_interaction_minutes", r"\b25\s*(?:分钟|minutes)"),
    ("cadence_reference_range", r"\b5\s*[-–]\s*15\b"),
    ("cadence_human_minutes", r"\b120\s*(?:分钟|minutes)"),
    ("cadence_interaction_cap", r"\b20\s*(?:条|次|interactions?)\b"),
)


def _clean(line: str) -> str:
    cleaned = line
    for pattern in TECHNICAL_ALLOWLIST:
        cleaned = re.sub(pattern, " ", cleaned, flags=re.IGNORECASE)
    return cleaned


def _scan(rel: str) -> List[str]:
    path = ROOT / rel
    if not path.is_file():
        return [f"{rel}: MISSING (operational surface is not in this tree)"]
    failures: List[str] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        cleaned = _clean(line)
        for rule, pattern in LEGACY_RULES:
            if re.search(pattern, cleaned, flags=re.IGNORECASE):
                failures.append(f"{rel}:{number}: [{rule}] {line.strip()[:160]}")
        if rel not in AUTHORITY_FILES:
            for rule, pattern in CADENCE_RULES:
                if re.search(pattern, cleaned, flags=re.IGNORECASE):
                    failures.append(f"{rel}:{number}: [{rule}] {line.strip()[:160]}")
    return failures


def check() -> List[str]:
    failures: List[str] = []
    dna_path = ROOT / DNA
    if not dna_path.is_file():
        return [f"{DNA.as_posix()}: MISSING"]
    dna = json.loads(dna_path.read_text(encoding="utf-8"))
    failures.extend(f"{DNA.as_posix()}: {item}" for item in check_x_account(dna, ROOT))
    for rel in OPERATIONAL_SURFACES:
        failures.extend(_scan(rel))
    return failures


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    failures = check()
    if args.json:
        print(json.dumps({
            "schema": "contentops.x-standard-check/v1",
            "verdict": "PASS" if not failures else "FAIL",
            "failures": failures,
        }, ensure_ascii=False, indent=2))
    else:
        if failures:
            print(f"{len(failures)} X standard finding(s):")
            for item in failures:
                print(f"  [FAIL] {item}")
        else:
            print("X standard check passed: one authority, no legacy quota on active surfaces.")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
