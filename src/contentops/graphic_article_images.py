"""Shared rendered-article image selectors; no platform or provider dependencies."""
import re


_ARTICLE_FENCE = re.compile(r" {0,3}```[A-Za-z0-9_+-]*[ \t]*")
_ARTICLE_FENCE_END = re.compile(r" {0,3}```[ \t]*")
_ARTICLE_CODE_SPAN = re.compile(
    r"(?<![`\\])(?P<ticks>`+)(?!`)(?P<literal>.+?)(?<!`)(?P=ticks)(?!`)"
)


def _visible_source(text: str) -> str:
    """Exclude literal examples, not named assets or visible illustrations.

    Only the common closed triple-backtick form and paired single-line code
    spans are excluded. Ambiguous/unclosed markup remains subject to review.
    Path-containment checks independently inspect the original source.
    """
    visible: list[str] = []
    fenced: list[str] = []
    for line in text.splitlines():
        if fenced:
            if _ARTICLE_FENCE_END.fullmatch(line):
                fenced.clear()
                visible.append("")
            else:
                fenced.append(line)
        elif _ARTICLE_FENCE.fullmatch(line):
            fenced.append(line)
        else:
            visible.append(_ARTICLE_CODE_SPAN.sub(" ", line))
    visible.extend(fenced)  # Unclosed fence: do not hide a real reference.
    return "\n".join(visible)


_MD_IMAGE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+[^)]*)?\)")
_HTML_IMAGE = re.compile(r"<img\b[^>]*\bsrc=[\"']([^\"']+)[\"']", flags=re.I)


def markdown_image_items(text: str) -> list[tuple[str, str]]:
    """Visible Markdown alt/path pairs, for the optional generation action."""
    return _MD_IMAGE.findall(_visible_source(text))


def article_image_refs(text: str) -> list[str]:
    """Referenced paths for planning and visual review, including raw HTML."""
    visible = _visible_source(text)
    return [ref for _alt, ref in _MD_IMAGE.findall(visible)] + _HTML_IMAGE.findall(visible)
