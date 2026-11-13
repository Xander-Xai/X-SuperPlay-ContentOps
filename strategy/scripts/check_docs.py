#!/usr/bin/env python3
"""Check local Markdown links, heading anchors and required documentation entry points.

Offline and standard-library-only. External URLs and links inside fenced code
blocks are intentionally ignored. Heading anchors are validated for local
Markdown targets using GitHub's slug rules; HTML anchors and external link
availability are not checked.
"""
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
INLINE_LINK = re.compile(r"(?<!!)\[[^\]]*\]\(\s*(?:<([^>]+)>|([^\s)]+))(?:\s+[^)]*)?\s*\)")
REFERENCE = re.compile(r"^\s*\[[^\]]+\]:\s*(?:<([^>]+)>|(\S+))", re.M)
HEADING = re.compile(r"^#{1,6}\s+(.*?)\s*#*\s*$", re.M)
INLINE_MD = re.compile(r"\[([^\]]*)\]\([^)]*\)")
CODE_SPAN = re.compile(r"`([^`]*)`")
REQUIRED = (
    "README.md",
    "AGENTS.md",
    "CLAUDE.md",
    ".github/copilot-instructions.md",
    "01-Strategy/Sustainable-Creation-and-Platform-Compliance-20261113.md",
    "00-Governance/README.md",
    "03-Execution/README.md",
    "03-Execution/Platform-Repository-Registry.yaml",
    "03-Execution/Platform-Verification-Register.yaml",
    "04-Research/README.md",
    "04-Research/External-Link-Health-20261112.md",
    "90-Templates/README.md",
    "90-Templates/platform-verification-register.yaml",
    "scripts/check_docs.py",
    "scripts/check_platform_coverage.py",
    "scripts/check_external_links.py",
    "scripts/check_repo_refs.py",
)


def without_fenced_code(text):
    lines = []
    fence = None
    for line in text.splitlines():
        match = re.match(r"^\s*(```+|~~~+)", line)
        if match:
            marker = match.group(1)[0]
            if fence is None:
                fence = marker
            elif marker == fence:
                fence = None
            continue
        if fence is None:
            lines.append(line)
    return "\n".join(lines)


def slugify(heading):
    text = INLINE_MD.sub(r"\1", heading)
    text = CODE_SPAN.sub(r"\1", text).strip().lower()
    return "".join(ch for ch in text if ch.isalnum() or ch in " -_").replace(" ", "-")


def heading_anchors(text):
    """Return GitHub-style anchors for ATX headings, with duplicate suffixes."""
    anchors = set()
    seen = {}
    for match in HEADING.finditer(without_fenced_code(text)):
        base = slugify(match.group(1))
        if base in seen:
            seen[base] += 1
            anchors.add(f"{base}-{seen[base]}")
        else:
            seen[base] = 0
            anchors.add(base)
    return anchors


def local_targets(text):
    text = without_fenced_code(text)
    for match in INLINE_LINK.finditer(text):
        yield match.group(1) or match.group(2)
    for match in REFERENCE.finditer(text):
        yield match.group(1) or match.group(2)


def read_text(path):
    return path.read_text(encoding="utf-8")


def check(root=None):
    root = Path(root or ROOT).resolve()
    errors = []
    for required in REQUIRED:
        if not (root / required).is_file():
            errors.append(f"required documentation entry point missing: {required}")
    markdown_files = sorted(root.rglob("*.md"))
    anchor_cache = {}
    for source in markdown_files:
        try:
            text = read_text(source)
        except (OSError, UnicodeError) as exc:
            errors.append(f"cannot read {source.relative_to(root)}: {exc}")
            continue
        for raw_target in local_targets(text):
            target = raw_target.strip()
            if not target:
                continue
            parsed = urlsplit(target)
            if parsed.scheme or parsed.netloc:
                continue
            path = unquote(parsed.path)
            fragment = unquote(parsed.fragment)
            resolved = source if not path else (source.parent / path).resolve()
            if not resolved.exists():
                if path:
                    errors.append(
                        f"{source.relative_to(root)}: local link target missing: {target}"
                    )
                continue
            if not fragment or resolved.suffix.lower() != ".md" or not resolved.is_file():
                continue
            if resolved not in anchor_cache:
                try:
                    anchor_cache[resolved] = heading_anchors(read_text(resolved))
                except (OSError, UnicodeError) as exc:
                    errors.append(f"cannot read {resolved.relative_to(root)}: {exc}")
                    anchor_cache[resolved] = set()
            if fragment not in anchor_cache[resolved]:
                errors.append(
                    f"{source.relative_to(root)}: anchor not found: {target}"
                )
    return errors, len(markdown_files)


def main():
    errors, count = check()
    if errors:
        print("FAIL: documentation checks found issues")
        for error in errors:
            print(f"- {error}")
        return 1
    print(
        f"PASS: required entry points exist; checked links and anchors "
        f"in {count} Markdown files"
    )
    print("NOTE: external URL availability and semantic freshness are not checked")
    return 0


if __name__ == "__main__":
    sys.exit(main())
