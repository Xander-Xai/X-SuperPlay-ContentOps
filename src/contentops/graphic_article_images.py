"""Shared rendered-article image selectors; no platform or provider dependencies."""
import re
from collections.abc import Callable


_ARTICLE_FENCE = re.compile(r" {0,3}(?P<mark>`{3,}|~{3,})(?P<info>.*)")
_ARTICLE_CODE_SPAN = re.compile(
    r"(?<![`\\])(?P<ticks>`+)(?!`)(?P<literal>.+?)(?<!`)(?P=ticks)(?!`)"
)


def _visible_source(text: str) -> str:
    """Exclude literal examples, not named assets or visible illustrations.

    CommonMark-style closed backtick/tilde fences and paired single-line code
    spans are excluded. Ambiguous/unclosed markup remains subject to review.
    Path-containment checks independently inspect the original source.
    """
    visible: list[str] = []
    fenced: list[str] = []
    opening = ""
    for line in text.splitlines():
        if fenced:
            if re.fullmatch(r" {0,3}" + re.escape(opening[0]) + "{" + str(len(opening)) + r",}[ \t]*", line):
                fenced.clear()
                opening = ""
                visible.append("")
            else:
                fenced.append(line)
        else:
            match = _ARTICLE_FENCE.fullmatch(line)
            if match and not (match.group("mark").startswith("`") and "`" in match.group("info")):
                opening = match.group("mark")
                fenced.append(line)
            else:
                visible.append(_ARTICLE_CODE_SPAN.sub(" ", line))
    visible.extend(fenced)  # Unclosed fence: do not hide a real reference.
    return "\n".join(visible)


# CommonMark inline image descriptions may contain balanced literal brackets
# (e.g. the vector [1, 2]) or escaped brackets. Keep this existing bounded
# image-reference grammar, not a second full Markdown parser. Unsupported
# deeper/unclosed forms are still blocked by the current visible-image gate.
_ALT_UNIT = r"(?:\\.|[^\[\]\\\r\n])"
_alt = _ALT_UNIT
for _depth in range(6):
    _alt = rf"(?:{_ALT_UNIT}|\[(?:{_alt})*\])"
MARKDOWN_IMAGE = re.compile(r"!\[(" + _alt + r"*)\]\(([^)\s]+)(?:\s+[^)]*)?\)")
_MD_IMAGE = MARKDOWN_IMAGE


def markdown_alt_text(raw: str) -> str:
    """Visible ALT, not source escapes; preserve original source when rewriting."""
    return re.sub(r"\\([\\\[\]])", r"\1", raw)

_HTML_IMAGE = re.compile(r"<img\b[^>]*\bsrc=[\"']([^\"']+)[\"']", flags=re.I)


def markdown_image_items(text: str) -> list[tuple[str, str]]:
    """Visible Markdown alt/path pairs, for the optional generation action."""
    return [(markdown_alt_text(alt), ref) for alt, ref in MARKDOWN_IMAGE.findall(_visible_source(text))]


def article_image_refs(text: str) -> list[str]:
    """Referenced paths for planning and visual review, including raw HTML."""
    visible = _visible_source(text)
    return [ref for _alt, ref in _MD_IMAGE.findall(visible)] + _HTML_IMAGE.findall(visible)


def substitute_visible_image_refs(
    pattern: re.Pattern[str], replace: Callable[[re.Match[str]], str], line: str,
) -> str:
    """Transform real image syntax on a non-fenced line; leave literal examples byte-for-byte."""
    spans = iter(_ARTICLE_CODE_SPAN.finditer(line))
    active = next(spans, None)

    def guarded(match: re.Match[str]) -> str:
        nonlocal active
        while active is not None and active.end() <= match.start():
            active = next(spans, None)
        if active is not None and active.start() <= match.start() < active.end():
            return match.group(0)
        return replace(match)

    return pattern.sub(guarded, line)
