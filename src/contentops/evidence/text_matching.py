"""Text matching helpers for quote verification against pinned evidence."""

from __future__ import annotations

import re
from pathlib import PurePosixPath


def markdown_quote_key(text: str) -> str:
    """Remove Markdown presentation syntax without changing quote words."""
    value = str(text or "")
    value = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", value)
    value = re.sub(r"^\s{0,3}#{1,6}\s*", "", value, flags=re.MULTILINE)
    value = re.sub(r"^\s*>\s?", "", value, flags=re.MULTILINE)
    value = re.sub(r"^\s*[-+*]\s+", "", value, flags=re.MULTILINE)
    value = re.sub(r"^\s*\|?\s*:?-{3,}.*$", " ", value, flags=re.MULTILINE)
    value = re.sub(r"\|\s*:?-{3,}:?\s*(?=\|)", " ", value)
    value = value.replace("|", " ")
    value = re.sub(r"[*_`]{1,3}", "", value)
    return " ".join(value.split())


def is_markdown(path: str) -> bool:
    return PurePosixPath(str(path).replace("\\", "/")).suffix.casefold() in (".md", ".markdown")


def quote_occurs(quote: str, text: str, path: str = "", *,
                 normalized_markdown: str | None = None) -> bool:
    """Check a literal quote, or a Markdown-rendered quote in a Markdown file."""
    if not quote or not text:
        return False
    if quote in text:
        return True
    if not is_markdown(path):
        return False
    if normalized_markdown is None:
        normalized_markdown = markdown_quote_key(text)
    return markdown_quote_key(quote) in normalized_markdown
