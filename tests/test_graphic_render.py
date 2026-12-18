#!/usr/bin/env python3
"""The WeChat renderer produces paste-safe HTML, not bare Markdown.

Before this renderer, the delivery body was bare ``<h2>``/``<p>`` markup that
WeChat displayed with default editor styles; the themed, validator-clean HTML
only existed as a hand-written file no pipeline produced. These tests pin the
three properties the pinned ``validate_gzh_html.py`` enforces, without needing
the upstream runtime present:

* no ``<style>``/``<div>``/``class``/``id``/``@media``/``var()``;
* every Chinese text node sits inside ``<span leaf="">``;
* Chinese text carries no bare half-width punctuation or ASCII quotes.

Run: python tests/test_graphic_render.py
"""

from __future__ import annotations

import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable, List, Tuple

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.graphic import render  # noqa: E402

CJK = re.compile(r"[一-鿿㐀-䶿]")
HALF = re.compile(r"[一-鿿㐀-䶿][,;!?]")


class _Checker(HTMLParser):
    SKIP = {"head", "title", "style", "script"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.leaf = 0
        self.depth = 0
        self.skip = 0
        self.unwrapped = []
        self.bad_punct = []

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        if tag == "span":
            if "leaf" in dict(attrs):
                self.leaf += 1
                self.depth += 1
            else:
                self.depth += 1

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip > 0:
            self.skip -= 1
        if tag == "span" and self.depth > 0:
            self.depth -= 1

    def handle_data(self, data):
        text = data.strip()
        if self.skip or not text or not CJK.search(text):
            return
        if self.depth == 0:
            self.unwrapped.append(text[:20])
        if HALF.search(text) or '"' in text or "'" in text:
            self.bad_punct.append(text[:20])


def _check(markdown: str, title: str = "标题") -> str:
    html = render.render(markdown, title=title)
    low = html.lower()
    for forbidden in ("<style", "<div", "class=", " id=", "@media", "var(--", "float:"):
        assert forbidden not in low, forbidden
    assert "<section" in low
    checker = _Checker()
    checker.feed(html)
    assert checker.leaf > 0
    assert not checker.unwrapped, checker.unwrapped
    assert not checker.bad_punct, checker.bad_punct
    return html


def test_a_paragraph_is_wrapped_and_escaped() -> None:
    html = _check("正文里有一个小于号 < 和一个 & 符号。")
    assert "&lt;" in html and "&amp;" in html


def test_headings_lists_and_quotes_render_as_sections() -> None:
    html = _check("# 标题\n\n## 小节\n\n- 第一条\n- 第二条\n\n> 引用一句。\n")
    assert html.count("<section") >= 3
    assert "<li" in html and "<blockquote" in html


def test_inline_bold_link_and_code_keep_leaf_wrapping() -> None:
    html = _check("看 [来源](https://example.com)，以及 **重点** 和 `code`。\n")
    assert 'href="https://example.com"' in html
    assert "<strong" in html and "<code" in html
    assert "span leaf" in html


def test_the_title_is_rendered_once() -> None:
    html = _check("正文。\n", title="唯一的标题")
    body = html.split("</head>", 1)[1]
    assert body.count("唯一的标题") == 1


def test_a_body_h1_matching_the_title_is_not_duplicated() -> None:
    # The real mother copy starts with "# <title>". Rendering that H1 in
    # addition to the prepended title block shipped the title twice.
    html = _check("# 唯一的标题\n\n正文。\n", title="唯一的标题")
    body = html.split("</head>", 1)[1]
    assert body.count("唯一的标题") == 1


def test_half_width_punctuation_is_the_authors_job_not_silently_fixed() -> None:
    # The renderer must not "fix" copy; it should stay quiet only because the
    # author wrote full-width punctuation. A half-width mark is flagged here so
    # the test documents the contract rather than hiding it.
    html = render.render("中文,错误标点。", title="标题")
    checker = _Checker()
    checker.feed(html)
    assert checker.bad_punct  # the renderer preserves what the author wrote


def test_an_image_after_a_heading_is_placed_and_alt_kept() -> None:
    html = render.render("# 标题\n\n## 问题\n\n正文。\n", title="标题",
                         images=[{"src": "../images/a.png", "alt": "说明图",
                                  "after_heading": "问题"}])
    assert 'src="../images/a.png"' in html
    assert 'alt="说明图"' in html


TESTS: List[Tuple[str, Callable[[], None]]] = [
    (name, obj) for name, obj in sorted(globals().items())
    if name.startswith("test_") and callable(obj)
]


def main() -> int:
    failures: List[Tuple[str, str]] = []
    for name, fn in TESTS:
        try:
            fn()
            print(f"[ OK ] {name}")
        except Exception as exc:  # noqa: BLE001
            failures.append((name, repr(exc)))
            print(f"[FAIL] {name}: {exc!r}")
    if failures:
        print(f"\n{len(failures)} test(s) failed")
        return 1
    print(f"\nAll {len(TESTS)} graphic render tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
