#!/usr/bin/env python3
"""Offline static repo-wide secret and host-path hygiene gate.

Scans only git-tracked text files (never untracked host-local files) and reports
file path, line number and rule name. Matched values are never printed in text
or JSON output.

Receipts under ``projects/*/receipts/`` and ``research/providers/receipts/`` are
governed separately by ``scripts/check_receipt_secrets.py`` (diff-relative
baseline); they are skipped here on purpose instead of duplicated.

Usage:
    python scripts/check_repo_secrets.py
    python scripts/check_repo_secrets.py --root <dir>
    python scripts/check_repo_secrets.py --json

Exit 0 = clean, exit 1 = unallowlisted match or git ls-files failure.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from process_utils import hidden_run  # noqa: E402

SCHEMA = "contentops.repo-secret-check/v1"

# Directories that are vendored/upstream or host-local scratch. They are never
# part of the public source surface this gate protects.
_EXCLUDED_PARTS = frozenset({
    ".runtime",
    ".git",
    "node_modules",
    ".venv",
    "__pycache__",
    ".verify-tmp",
})
_EXCLUDED_ROOT_DIRS = frozenset({"Easel"})

# Synthetic credential shapes. Keep these aligned with the receipt checker so a
# literal cannot slip between the two gates.
_URL_TOKEN_CHARS = r"[A-Za-z0-9._~%+\-]"
_URL_CREDENTIAL = re.compile(
    r"[A-Za-z][A-Za-z0-9+.\-]*://[^/\s:@<>]+:[^/\s@<>]+@"
    r"|[A-Za-z][A-Za-z0-9+.\-]*://"
    rf"(?={_URL_TOKEN_CHARS}{{20,}}@)(?={_URL_TOKEN_CHARS}*[0-9])"
    rf"(?={_URL_TOKEN_CHARS}*[A-Za-z]){_URL_TOKEN_CHARS}{{20,}}@"
    r"|[?&](?:token|access_token|id_token|refresh_token|api_key|apikey|secret"
    r"|password|sig|signature|X-Amz-Signature|X-Amz-Credential"
    r"|X-Amz-Security-Token|AWSAccessKeyId|GoogleAccessId)=[^&\s\"']+",
    re.IGNORECASE,
)

RULES: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("openai_sk_key", re.compile(r"(?<![A-Za-z0-9_-])sk-[A-Za-z0-9_-]{16,}")),
    ("github_ghp_token", re.compile(r"(?<![A-Za-z0-9_])ghp_[A-Za-z0-9]{20,}")),
    ("github_pat_token", re.compile(
        r"(?<![A-Za-z0-9_])github_pat_[A-Za-z0-9_]{20,}")),
    ("aws_access_key_id", re.compile(
        r"(?<![A-Z0-9])AKIA[0-9A-Z]{16}(?![0-9A-Z])")),
    ("private_key_block", re.compile(
        r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----")),
    ("credential_url", _URL_CREDENTIAL),
    ("hardcoded_appsecret", re.compile(
        r"(?i)\b[A-Z0-9_]*APPSECRET\s*[:=]\s*[\"']?[A-Za-z0-9_\-]{8,}")),
    ("windows_user_path", re.compile(
        r"(?<![A-Za-z0-9])[A-Za-z]:\\Users\\[^\\\s\"'<>|]+\\")),
    ("windows_project_path", re.compile(
        r"(?i)(?<![A-Za-z0-9])[A-Za-z]:\\"
        r"(?:Projects|AI-Outputs|Workspace|Workspaces|Dev|Source|Repos)\\"
        r"[^\\\s\"'<>|]+")),
    ("unix_home_path", re.compile(
        r"(?<![\w.])/(?:Users|home)/[^/\s\"'`<>]+/")),
)

# Cheap literal prefilters: a rule's regex is only run on lines that contain at
# least one of its hints. This keeps the full-repo scan well under 3 seconds
# without changing what each regex matches. Hints for case-insensitive rules
# are lowercase and compared against a lowercased line.
_RULE_HINTS: Dict[str, Tuple[Tuple[str, ...], bool]] = {
    "openai_sk_key": (("sk-",), False),
    "github_ghp_token": (("ghp_",), False),
    "github_pat_token": (("github_pat_",), False),
    "aws_access_key_id": (("AKIA",), False),
    "private_key_block": (("private key",), True),
    "credential_url": ((
        "://", "?token=", "&token=", "access_token=", "id_token=",
        "refresh_token=", "api_key=", "apikey=", "secret=", "password=",
        "?sig=", "&sig=", "signature=", "x-amz-", "awsaccesskeyid=",
        "googleaccessid=",
    ), True),
    "hardcoded_appsecret": (("appsecret",), True),
    "windows_user_path": ((r"\users" + "\\",), True),
    "windows_project_path": (tuple(
        "\\" + root + "\\"
        for root in (
            "projects", "ai-outputs", "workspace", "workspaces",
            "dev", "source", "repos",
        )
    ), True),
    "unix_home_path": (("/users/", "/home/"), True),
}


@dataclass(frozen=True)
class AllowlistEntry:
    """One reviewed exception, scoped to a repo-relative path, rule and line.

    ``line`` is required: a file-level exception would also hide a real value
    added beside a documented placeholder. If the file shifts, the check fails
    and asks for a deliberate update rather than silently widening.
    """

    path: str
    rule: str
    line: int
    reason: str


def _entries(
    path: str,
    rule: str,
    lines: Sequence[int],
    reason: str,
) -> Tuple[AllowlistEntry, ...]:
    """Expand one reviewed path/rule grouping into exact per-line entries."""
    return tuple(
        AllowlistEntry(path=path, rule=rule, line=line, reason=reason)
        for line in lines
    )


# Minimal, reviewed allowlist. Each entry names a tracked fixture, placeholder
# or already-public historical mention that deliberately contains a
# secret-shaped or host-path-shaped string for documentation or tests.
#
# Entries are pinned to an exact path, rule and line number. A new match on any
# other line -- including a line shifted by an edit above it -- is a violation,
# so this cannot silently widen to future leaks. Do not add an entry without
# confirming the matched line is synthetic, a placeholder, or already public
# history; never copy a real credential or a private host path into this list.
ALLOWLIST: Tuple[AllowlistEntry, ...] = (
    *_entries(".gitignore", "windows_project_path", (337, 357), "documented placeholder/example path in existing docs"),
    *_entries("AGENTS.md", "windows_project_path", (256,), "documented placeholder/example path in existing docs"),
    *_entries("docs/CONVERGENCE-REQUIREMENTS-2026-11-01.md", "windows_project_path", (58,), "documented placeholder/example path in existing docs"),
    *_entries("docs/EASEL-CAPABILITY-INVENTORY.md", "windows_project_path", (101,), "documented placeholder/example path in existing docs"),
    *_entries("docs/FILE-PLACEMENT-POLICY.md", "windows_project_path", (203,), "documented placeholder/example path in existing docs"),
    *_entries("docs/FILE-PLACEMENT-POLICY.zh-CN.md", "windows_project_path", (93,), "documented placeholder/example path in existing docs"),
    *_entries("docs/MEDIA-PROVIDER-CONTRACT.md", "windows_project_path", (1147,), "documented placeholder/example path in existing docs"),
    *_entries("docs/PLATFORM-LOCAL-LEARNING-LOOP.md", "windows_project_path", (24,), "documented placeholder/example path in existing docs"),
    *_entries("docs/PRD-EASEL-V030-FOUNDATION.en.md", "windows_project_path", (110, 111), "documented placeholder/example path in existing docs"),
    *_entries("docs/PRD-EASEL-V030-FOUNDATION.md", "windows_project_path", (108, 109), "documented placeholder/example path in existing docs"),
    *_entries("docs/PRD-RECORDING-TO-PLATFORM.en.md", "windows_project_path", (54,), "documented placeholder/example path in existing docs"),
    *_entries("docs/PRD-RECORDING-TO-PLATFORM.md", "windows_project_path", (50,), "documented placeholder/example path in existing docs"),
    *_entries("docs/QUALITY-STANDARD.md", "windows_project_path", (312,), "documented placeholder/example path in existing docs"),
    *_entries("docs/UPSTREAM-EASEL.md", "windows_project_path", (239, 240), "documented placeholder/example path in existing docs"),
    *_entries("docs/UPSTREAM-EASEL.zh-CN.md", "windows_project_path", (167, 168, 197, 198), "documented placeholder/example path in existing docs"),
    *_entries("docs/audits/windows-subprocess-audit.md", "windows_project_path", (311,), "documented placeholder/example path in existing docs"),
    *_entries("docs/audits/windows-subprocess-audit.zh-CN.md", "windows_project_path", (299,), "documented placeholder/example path in existing docs"),
    *_entries("reports/audits/contentops-phase2-security-and-unblock-2026-10-31.md", "credential_url", (45,), "historical audit record; already-public path/pattern mention"),
    *_entries("reports/audits/contentops-phase3-p0-convergence-2026-10-31.md", "credential_url", (49,), "historical audit record; already-public path/pattern mention"),
    *_entries("reports/audits/easel-legacy-clone-retirement-2026-11-16.md", "windows_project_path", (11, 57), "historical audit record; already-public path/pattern mention"),
    *_entries("reports/audits/github-governance-2026-10-31.md", "windows_project_path", (17,), "historical audit record; already-public path/pattern mention"),
    *_entries("reports/audits/graphic-workflow-remediation-2026-12-24.md", "windows_project_path", (4,), "historical audit record; already-public path/pattern mention"),
    *_entries("reports/audits/motion-recovery-inventory-2026-11-01.md", "windows_user_path", (68,), "historical audit record; already-public path/pattern mention"),
    *_entries("scripts/check_receipt_secrets.py", "credential_url", (60,), "detector comment describing the pattern it matches"),
    *_entries("src/contentops/platforms/multichannel.py", "unix_home_path", (149,), "source regex or comment describing the detection pattern"),
    *_entries("src/contentops/workflow/m5_bundle_stage.py", "windows_user_path", (75,), "source regex or comment describing the detection pattern"),
    *_entries("tests/test_agent_driver.py", "openai_sk_key", (381, 383), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_asr_siliconflow.py", "openai_sk_key", (46, 57, 67, 237), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_diagnostic_bundle.py", "credential_url", (207,), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_diagnostic_bundle.py", "unix_home_path", (256, 257, 258, 427), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_editorial_feeds.py", "credential_url", (30, 32), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_editorial_inbox.py", "credential_url", (42, 43), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_editorial_ops.py", "credential_url", (178,), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_enhanced_golden.py", "unix_home_path", (820,), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_execution_gate.py", "unix_home_path", (294,), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_graphic_workflow.py", "windows_project_path", (1094,), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_gzh_bridge_channel.py", "credential_url", (31,), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_host_binding_audit.py", "openai_sk_key", (158,), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_hyperframes_import.py", "credential_url", (636,), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_m5_asr_boundary.py", "openai_sk_key", (81,), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_media_convergence.py", "unix_home_path", (1832, 1833, 2719), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_media_convergence.py", "windows_user_path", (2033, 2034), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_media_use_adapter.py", "credential_url", (400, 420, 438, 460, 484), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_minimax_clone_route.py", "openai_sk_key", (213, 560, 563), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_minimax_h3.py", "openai_sk_key", (116, 667, 683), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_minimax_image.py", "openai_sk_key", (109, 1148, 1149, 1243, 1277), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_minimax_native_tts.py", "openai_sk_key", (78,), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_minimax_speech.py", "openai_sk_key", (110, 139, 207, 1025, 1872, 1873, 2019, 2040, 2113, 2159), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_phase2_extensions.py", "windows_project_path", (644,), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_receipt_secrets.py", "credential_url", (220, 230, 308), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_repo_secrets.py", "hardcoded_appsecret", (68, 69), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_repo_secrets.py", "unix_home_path", (119,), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_repo_secrets.py", "windows_project_path", (118,), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_repo_secrets.py", "windows_user_path", (117,), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_stock_selection.py", "credential_url", (341,), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_wechat_draft.py", "hardcoded_appsecret", (388,), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_wechat_theme.py", "hardcoded_appsecret", (249,), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_x_growth_contract.py", "credential_url", (77,), "synthetic test fixture in an existing suite"),
    *_entries("tests/test_x_organic_growth.py", "credential_url", (148,), "synthetic test fixture in an existing suite"),
)


class CheckError(Exception):
    """A refusal that is not a violation (for example git ls-files failed)."""


def _tracked_files(root: Path) -> List[str]:
    try:
        result = hidden_run(
            ["git", "ls-files", "-z"],
            cwd=str(root),
            text=False,
            timeout=60,
        )
    except Exception as exc:  # noqa: BLE001 - a gate that cannot run git fails closed
        raise CheckError(f"cannot list tracked files: {exc}") from exc
    if result.returncode != 0:
        raise CheckError("cannot list tracked files")
    paths: List[str] = []
    for raw in (result.stdout or b"").split(b"\0"):
        if not raw:
            continue
        rel = raw.decode("utf-8", errors="replace").replace("\\", "/")
        if rel:
            paths.append(rel)
    return sorted(paths)


def _is_excluded(rel: str) -> bool:
    parts = rel.split("/")
    if parts and parts[0] in _EXCLUDED_ROOT_DIRS:
        return True
    if any(part in _EXCLUDED_PARTS for part in parts):
        return True
    if rel.startswith("research/providers/receipts/"):
        return True
    if rel.startswith("projects/") and "/receipts/" in rel:
        return True
    return False


def _is_binary(raw: bytes) -> bool:
    return b"\x00" in raw[:8192]


def _is_allowlisted(rel: str, rule: str, line: int) -> bool:
    return any(
        entry.path == rel and entry.rule == rule and entry.line == line
        for entry in ALLOWLIST
    )


def check(root: Path = ROOT) -> Dict[str, Any]:
    tracked = _tracked_files(root)
    violations: set[Tuple[str, int, str]] = set()
    allowlisted = 0
    scanned = 0
    for rel in tracked:
        if _is_excluded(rel):
            continue
        path = root / rel
        try:
            raw = path.read_bytes()
        except OSError:
            continue
        if _is_binary(raw):
            continue
        scanned += 1
        text = raw.decode("utf-8", errors="replace")
        lowered = text.lower()
        active = [
            (rule, pattern, hints, casefold)
            for rule, pattern in RULES
            for hints, casefold in (_RULE_HINTS[rule],)
            if any(hint in (lowered if casefold else text) for hint in hints)
        ]
        if not active:
            continue
        for line_no, line in enumerate(text.splitlines(), 1):
            line_lower: Optional[str] = None
            for rule, pattern, hints, casefold in active:
                if casefold:
                    if line_lower is None:
                        line_lower = line.lower()
                    haystack = line_lower
                else:
                    haystack = line
                if not any(hint in haystack for hint in hints):
                    continue
                for _match in pattern.finditer(line):
                    if _is_allowlisted(rel, rule, line_no):
                        allowlisted += 1
                    else:
                        violations.add((rel, line_no, rule))
    ordered = [
        {"file": rel, "line": line, "rule": rule}
        for rel, line, rule in sorted(violations)
    ]
    return {
        "schema": SCHEMA,
        "ok": not ordered,
        "tracked_files": scanned,
        "allowlisted": allowlisted,
        "violations": ordered,
    }


def scan(root: Path = ROOT) -> List[Dict[str, Any]]:
    return check(root)["violations"]


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--json", action="store_true",
                        help="emit machine-readable structured output")
    args = parser.parse_args(argv)
    try:
        result = check(args.root)
    except CheckError as exc:
        if args.json:
            print(json.dumps({
                "schema": SCHEMA,
                "ok": False,
                "error": str(exc),
                "violations": [],
            }, ensure_ascii=False, indent=2))
        else:
            print(f"repo-secrets REFUSED: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif result["ok"]:
        print(
            f"repo-secrets PASS: {result['tracked_files']} tracked text files scanned, "
            f"0 violations, {result['allowlisted']} allowlisted"
        )
    else:
        print(
            f"repo-secrets FAILED: {len(result['violations'])} unallowlisted "
            f"match(es); values are redacted"
        )
        for item in result["violations"]:
            print(f"  {item['file']}:{item['line']}: {item['rule']}")
        print("Do not paste the matched value into an issue or commit message.")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
