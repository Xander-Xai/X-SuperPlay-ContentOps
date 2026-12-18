"""Deterministic Markdown → WeChat article HTML for the graphic line.

Why this exists
---------------
The delivery path used to send Markdown through ``graphic_specs._markdown_to_html``
(bare ``<h2>``/``<p>``) and the six platforms received unstyled markup that
WeChat rendered with its default editor styles. The themed validator and the
``gzh-design`` theme were only reachable from a hand-written HTML file that no
pipeline produced.

This module turns the reviewed mother copy into HTML that the pinned
``validate_gzh_html.py`` accepts with **zero warnings**:

* no ``<style>``/``<div>``/``class``/``id``/``@media``/``var()`` — everything is
  inline on ``<section>``/``<p>``/``<span>``;
* every text run is wrapped in ``<span leaf="">``, which is what keeps styles
  after paste into the WeChat editor;
* Chinese text uses full-width punctuation, so the half-width check stays quiet.

It renders only; it never publishes, uploads an image, or approves copy.
"""

from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

CONTAINER = ("font-size:16px;line-height:1.8;color:#2c2c2c;letter-spacing:0.02em;"
             "max-width:677px;margin:0 auto;padding:0 4px;")
H2 = ("font-size:20px;font-weight:700;color:#1f2328;margin:32px 0 14px;"
      "padding-left:10px;border-left:3px solid #2f5d8a;")
P = "margin:0 0 16px;"
UL = "margin:0 0 16px;padding-left:20px;"
LI = "margin:0 0 8px;"
QUOTE = ("margin:0 0 16px;padding:10px 14px;background:#f6f5f2;"
         "border-left:3px solid #dedcd8;color:#5b6169;font-size:15px;")
HR = "border:none;border-top:1px solid #e4e2de;margin:28px 0;"
A = "color:#2f5d8a;text-decoration:none;"
IMG = "max-width:100%;height:auto;display:block;margin:20px auto;border-radius:6px;"
CAPTION = "font-size:13px;color:#8a9099;text-align:center;margin:-10px 0 20px;"
STRONG = "font-weight:600;color:#1f2328;"
CODE = ("font-family:Consolas,monospace;background:#f3f2ef;padding:1px 5px;"
        "border-radius:4px;font-size:14px;")
PRE = ("font-family:Consolas,monospace;background:#f6f5f2;padding:14px 16px;"
       "border-radius:8px;overflow-x:auto;font-size:13px;line-height:1.6;"
       "white-space:pre;")

_INLINE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\))")


def _leaf(text: str) -> str:
    return f'<span leaf="">{html.escape(text)}</span>'


def _inline(text: str) -> str:
    parts: List[str] = []
    for chunk in _INLINE.split(text):
        if not chunk:
            continue
        if chunk.startswith("**") and chunk.endswith("**"):
            parts.append(f'<strong style="{STRONG}">{_leaf(chunk[2:-2])}</strong>')
        elif chunk.startswith("`") and chunk.endswith("`"):
            parts.append(f'<code style="{CODE}">{_leaf(chunk[1:-1])}</code>')
        elif chunk.startswith("["):
            label, _, url = chunk[1:-1].partition("](")
            if not re.match(r"https?://[^\s<>]+$", url, re.I):
                parts.append(_leaf(chunk))
                continue
            href = html.escape(url, quote=True)
            parts.append(f'<a href="{href}" style="{A}">{_leaf(label)}</a>')
        else:
            parts.append(_leaf(chunk))
    return "".join(parts)


def _heading(level: int, text: str) -> str:
    size = {1: 24, 2: 20, 3: 17}.get(level, 17)
    style = H2 if level <= 2 else ("font-size:17px;font-weight:700;color:#1f2328;"
                                   "margin:26px 0 12px;")
    if level == 1:
        style = (f"font-size:{size}px;font-weight:700;color:#1f2328;"
                 "margin:8px 0 20px;")
    return f'<section style="{style}">{_inline(text)}</section>'


def render(markdown: str, *, title: str = "", images: Optional[Sequence[Dict[str, Any]]] = None,
           cover: Optional[Dict[str, Any]] = None) -> str:
    """Return a complete, validator-clean WeChat article HTML document."""
    image_rows = list(images or [])
    by_heading: Dict[str, list] = {}
    for row in image_rows:
        by_heading.setdefault(str(row.get("after_heading") or ""), []).append(row)
    shown = set()

    blocks: List[str] = []
    para: List[str] = []
    list_items: List[str] = []
    list_ordered = False
    quote: List[str] = []
    in_code = False
    code_lines: List[str] = []

    def insert_image(row):
        src = str(row["src"])
        if src in shown:
            return
        shown.add(src)
        blocks.append(f'<img src="{html.escape(src, quote=True)}" '
                      f'alt="{html.escape(str(row.get("alt") or ""), quote=True)}" '
                      f'style="{IMG}">')
        if row.get("caption"):
            blocks.append(f'<p style="{CAPTION}">{_leaf(str(row["caption"]))}</p>')

    def flush_para():
        if para:
            blocks.append(f'<p style="{P}">{_inline(" ".join(para))}</p>')
            para.clear()

    def flush_list():
        nonlocal list_ordered
        if list_items:
            tag = "ol" if list_ordered else "ul"
            items = "".join(f'<li style="{LI}">{_inline(item)}</li>'
                            for item in list_items)
            blocks.append(f'<{tag} style="{UL}">{items}</{tag}>')
            list_items.clear()
            list_ordered = False

    def flush_quote():
        if quote:
            blocks.append(f'<blockquote style="{QUOTE}">{_inline(" ".join(quote))}'
                          "</blockquote>")
            quote.clear()

    def flush_all():
        flush_para()
        flush_list()
        flush_quote()

    for raw in markdown.splitlines():
        line = raw.rstrip()
        if line.startswith("```"):
            if in_code:
                blocks.append(f'<pre style="{PRE}">{_leaf(chr(10).join(code_lines))}</pre>')
                code_lines.clear()
                in_code = False
            else:
                flush_all()
                in_code = True
            continue
        if in_code:
            code_lines.append(raw)
            continue
        if not line.strip():
            flush_all()
            continue
        if line.startswith("#"):
            flush_all()
            level = len(line) - len(line.lstrip("#"))
            text = line[level:].strip()
            # The mother copy usually opens with "# <title>". A title block is
            # also prepended below, so rendering that first H1 as well shipped
            # the article title twice (once above the cover, once below it).
            if level == 1 and title and not blocks and text.strip() == title.strip():
                continue
            blocks.append(_heading(level, text))
            for row in by_heading.get(text, ()):
                insert_image(row)
            continue
        if re.fullmatch(r"-{3,}", line.strip()):
            flush_all()
            blocks.append(f'<hr style="{HR}">')
            continue
        if line.startswith(">"):
            flush_para()
            flush_list()
            quote.append(line[1:].strip())
            continue
        if re.match(r"^\s*[-*]\s+", line):
            flush_para()
            flush_quote()
            list_items.append(re.sub(r"^\s*[-*]\s+", "", line))
            continue
        if re.match(r"^\s*\d+\.\s+", line):
            flush_para()
            flush_quote()
            if list_items and not list_ordered:
                flush_list()
            list_ordered = True
            list_items.append(re.sub(r"^\s*\d+\.\s+", "", line))
            continue
        flush_list()
        flush_quote()
        para.append(line.strip())

    flush_all()

    for row in image_rows:
        if not cover or str(cover.get("src")) != str(row.get("src")):
            insert_image(row)

    header = ""
    if cover:
        header = (f'<img src="{html.escape(str(cover["src"]), quote=True)}" '
                  f'alt="{html.escape(str(cover.get("alt") or ""), quote=True)}" '
                  f'style="{IMG}">')
    title_block = (f'<section style="font-size:22px;font-weight:700;color:#1f2328;'
                   f'margin:0 0 20px;">{_leaf(title)}</section>' if title else "")
    body = "\n".join(blocks)
    return (
        '<!DOCTYPE html>\n<html lang="zh-CN">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width,initial-scale=1">\n'
        f"<title>{html.escape(title)}</title>\n</head>\n<body>\n"
        f'<section style="{CONTAINER}">\n{title_block}\n{header}\n{body}\n</section>\n'
        "</body>\n</html>\n"
    )


def render_project(project: Path, output: Optional[Path] = None) -> Path:
    """Render ``draft.md`` + ``graphic-input.json`` into ``assets/article/``."""
    import json

    project = Path(project).resolve()
    data = json.loads((project / "graphic-input.json").read_text(encoding="utf-8"))
    from contentops.graphic.package import _inside
    repo = Path(__file__).resolve().parents[3]
    draft_path, _ = _inside(project, data.get("draft") or "draft.md", "draft", repo)
    draft = draft_path.read_text(encoding="utf-8")
    target = output or project / "assets" / "article" / "article-gzh.html"
    target.parent.mkdir(parents=True, exist_ok=True)

    images = []
    for item in data.get("images") or []:
        asset, _ = _inside(project, item["path"], "image", repo)
        images.append({"src": _relative_src(target.parent, asset),
                       "alt": item.get("alt") or "",
                       "after_heading": item.get("after_heading") or "",
                       "caption": item.get("caption") or ""})
    cover = None
    if isinstance(data.get("cover"), dict) and data["cover"].get("path"):
        asset, _ = _inside(project, data["cover"]["path"], "cover", repo)
        cover = {"src": _relative_src(target.parent, asset),
                 "alt": data["cover"].get("alt") or ""}
    target.write_text(render(draft, title=str(data.get("title") or ""),
                             images=images, cover=cover), encoding="utf-8")
    return target


def _relative_src(from_dir: Path, image: Path) -> str:
    import os

    return os.path.relpath(image.resolve(), from_dir.resolve()).replace("\\", "/")
