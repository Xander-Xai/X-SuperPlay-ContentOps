"""CSDN local preview theme renderer.

Cover and inline images are produced by ``contentops.graphic.image_router``;
this module only builds the local desktop preview HTML for pre-sync layout
and code-block inspection.
"""

from __future__ import annotations

from contentops.graphic.wechat_theme import THEMES
from contentops.graphic_article_images import MARKDOWN_IMAGE, markdown_alt_text, substitute_visible_image_refs

import html
import re
from typing import Iterable

_FENCE_RE = re.compile(r"```([a-zA-Z0-9_+-]*)\n([\s\S]*?)```", re.MULTILINE)
_LINK_RE = re.compile(r"(?<!!)\[([^\]]+)\]\((https?://[^)\s]+)\)")
_INLINE_CODE_RE = re.compile(r"`([^`]+)`")
_BOLD_RE = re.compile(r"\*\*([^*]+)\*\*")


def _image_tag(match: re.Match[str]) -> tuple[str, str]:
    alt = html.escape(markdown_alt_text(match.group(1)))
    src = html.escape(match.group(2))
    return f'<img src="{src}" alt="{alt}" />', alt


def _inline_md(text: str) -> str:
    # Keep literal code examples literal. Stash visible images before escaping
    # so an ALT containing vector brackets, & or Markdown punctuation remains
    # the exact accessible text rather than being parsed as a second token.
    images: list[str] = []
    token_prefix = "@@CSDN_IMAGE_"
    while token_prefix in text:
        token_prefix += "_"

    def stash(match: re.Match[str]) -> str:
        image, _ = _image_tag(match)
        chip = f"{token_prefix}{len(images)}@@"
        images.append(image)
        return chip

    text = substitute_visible_image_refs(MARKDOWN_IMAGE, stash, text)
    escaped = html.escape(text)
    escaped = _LINK_RE.sub(r'<a href="\2" target="_blank" rel="noopener">\1</a>', escaped)
    escaped = _INLINE_CODE_RE.sub(r"<code>\1</code>", escaped)
    escaped = _BOLD_RE.sub(r"<strong>\1</strong>", escaped)
    for index, image in enumerate(images):
        escaped = escaped.replace(f"{token_prefix}{index}@@", image)
    return escaped


def _markdown_to_preview_body(md_text: str) -> str:
    """Lightweight deterministic Markdown -> HTML renderer for local visual QA."""
    placeholders: list[str] = []

    def _stash_code(match: re.Match[str]) -> str:
        lang = html.escape(match.group(1) or "text")
        code = html.escape(match.group(2))
        idx = len(placeholders)
        placeholders.append(
            f'<div class="code-wrap"><div class="code-lang">{lang}</div><pre><code>{code}</code></pre></div>'
        )
        return f"@@CODE_BLOCK_{idx}@@"

    body = _FENCE_RE.sub(_stash_code, md_text)
    out: list[str] = []
    in_list = False

    for raw_line in body.splitlines():
        line = raw_line.rstrip()
        stripped = line.strip()
        if not stripped:
            if in_list:
                out.append("</ul>")
                in_list = False
            continue
        if stripped.startswith("@@CODE_BLOCK_") and stripped.endswith("@@"):
            if in_list:
                out.append("</ul>")
                in_list = False
            idx = int(stripped[len("@@CODE_BLOCK_"):-2])
            out.append(placeholders[idx])
            continue
        if stripped.startswith("### "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<h3>{_inline_md(stripped[4:])}</h3>")
        elif stripped.startswith("## "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<h2>{_inline_md(stripped[3:])}</h2>")
        elif stripped.startswith("# "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<h1>{_inline_md(stripped[2:])}</h1>")
        elif stripped.startswith("> "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<blockquote>{_inline_md(stripped[2:])}</blockquote>")
        elif stripped.startswith(("- ", "* ")):
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{_inline_md(stripped[2:])}</li>")
        elif stripped == "---":
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append("<hr />")
        else:
            if in_list:
                out.append("</ul>")
                in_list = False
            image_match = MARKDOWN_IMAGE.fullmatch(stripped)
            if image_match:
                image, alt = _image_tag(image_match)
                out.append(f'<figure class="md-fig">{image}<figcaption>{alt}</figcaption></figure>')
            else:
                out.append(f"<p>{_inline_md(stripped)}</p>")

    if in_list:
        out.append("</ul>")
    return "\n".join(out)


def render_csdn_preview_html(
    *,
    title: str,
    digest: str,
    tags: Iterable[str],
    category: str,
    md_text: str,
    cover_src: str = "",
    account_slug: str = "x-superplay-1024",
    base_href: str = "",
) -> str:
    """Render a clean CSDN-like desktop preview page for local visual self-check."""
    theme = THEMES.get(account_slug, THEMES["x-superplay-1024"])
    tags_html = "".join(f'<span class="tag">{html.escape(t)}</span>' for t in tags)
    cover_html = (
        f'<div class="cover"><img src="{html.escape(cover_src)}" alt="{html.escape("封面：" + title)}" /></div>'
        if cover_src
        else ""
    )
    base_tag = f'<base href="{html.escape(base_href)}" />' if base_href else ""
    body_html = _markdown_to_preview_body(md_text)
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
{base_tag}
<title>{html.escape(title)} · CSDN 预览</title>
<style>
  body {{
    margin: 0; padding: 36px 20px; background: #F4F5F7; color: #222226;
    font-family: "PingFang SC", "Microsoft YaHei", system-ui, sans-serif;
    line-height: 1.75; font-size: 16px; overflow-wrap: anywhere;
  }}
  .page {{
    max-width: 860px; margin: 0 auto; background: #FFFFFF;
    border-radius: 10px; padding: 36px 44px;
    box-shadow: 0 2px 12px rgba(0,0,0,0.06);
  }}
  .meta {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 14px; font-size: 13px; color: #555666; }}
  .cat {{ background: #EEF6FF; color: #0969DA; padding: 2px 10px; border-radius: 4px; font-weight: 600; }}
  .tag {{ background: #F5F6F7; color: #555666; padding: 2px 10px; border-radius: 4px; }}
  h1.article-title {{ font-size: 28px; line-height: 1.35; margin: 0 0 16px; color: #18232B; }}
  .digest {{
    background: #F6F8FA; border-left: 4px solid #38BDF8; padding: 12px 16px;
    margin-bottom: 24px; color: #4A5568; font-size: 14px;
  }}
  .cover img {{ width: 100%; border-radius: 8px; margin-bottom: 24px; display: block; }}
  h2 {{ font-size: 21px; margin: 28px 0 12px; padding-bottom: 6px; border-bottom: 1px solid #EAECEF; color: #18232B; }}
  h3 {{ font-size: 17px; margin: 20px 0 8px; color: #18232B; }}
  p {{ margin: 0 0 14px; }}
  ul {{ margin: 0 0 14px 22px; }}
  blockquote {{ margin: 14px 0; padding: 10px 16px; background: #F8FAFC; border-left: 4px solid #CBD5E1; color: #475569; }}
  code {{ background: #F3F4F6; padding: 2px 6px; border-radius: 4px; font-family: Consolas, monospace; font-size: 0.9em; }}
  .code-wrap {{ margin: 16px 0; border: 1px solid #E1E4E8; border-radius: 8px; overflow: hidden; background: #F6F8FA; }}
  .code-lang {{ font-size: 12px; font-family: Consolas, monospace; color: #57606A; padding: 4px 12px; background: #EAECEF; border-bottom: 1px solid #E1E4E8; }}
  pre {{ margin: 0; padding: 14px 16px; overflow-x: auto; font-family: Consolas, monospace; font-size: 13px; line-height: 1.55; }}
  pre code {{ background: transparent; padding: 0; }}
  .md-fig {{ margin: 20px 0; text-align: center; }}
  .md-fig img, p img, li img {{ box-sizing: border-box; max-width: 100%; border-radius: 6px; border: 1px solid #E5E7EB; }}
  .md-fig figcaption {{ font-size: 13px; color: #596577; margin-top: 6px; }}
  @media (max-width: 600px) {{
    body {{ padding: 0; }}
    .page {{ padding: 24px 16px 40px; border-radius: 0; }}
    h1.article-title {{ font-size: 25px; }}
    .cover img {{ margin-bottom: 18px; }}
    pre {{ white-space: pre; overflow-wrap: normal; font-size: 13px; }}
  }}
</style>
</head>
<body>
  <article class="page">
    <div class="meta"><span class="cat">{html.escape(category)}</span>{tags_html}</div>
    <h1 class="article-title">{html.escape(title)}</h1>
    <div class="digest"><strong>摘要：</strong>{html.escape(digest)}</div>
    {cover_html}
    {body_html}
  </article>
</body>
</html>
"""
