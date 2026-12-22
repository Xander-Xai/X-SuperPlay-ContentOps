"""CSDN editorial theme & 16:9 cover renderer.

Uses the selected account palette (#0F1117 base, #38BDF8 accent,
#FFFFFF surface, #18232B ink, github-light code blocks) and produces:
1. A 1600x900 (16:9) Editorial x Swiss cover HTML for Playwright capture.
2. A local desktop preview HTML for pre-sync layout & code-block inspection.
"""

from __future__ import annotations

from contentops.graphic.wechat_theme import THEMES

import html
import re
from typing import Iterable

_FENCE_RE = re.compile(r"```([a-zA-Z0-9_+-]*)\n([\s\S]*?)```", re.MULTILINE)
_IMG_RE = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")
_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
_INLINE_CODE_RE = re.compile(r"`([^`]+)`")
_BOLD_RE = re.compile(r"\*\*([^*]+)\*\*")


def render_csdn_cover_html(
    *,
    title: str,
    account_slug: str = "x-superplay-1024",
    kicker: str = "",
    subtitle: str = "",
    art_uri: str = "",
) -> str:
    """Render a 1600x900 (16:9) dark Editorial x Swiss cover for CSDN."""
    theme = THEMES.get(account_slug, THEMES["x-superplay-1024"])
    kicker = kicker or theme["brand_name"] + " · 工程实测"
    esc_title = html.escape(title)
    esc_kicker = html.escape(kicker)
    esc_sub = html.escape(subtitle)
    art_block = (
        f'<div class="art-panel"><img src="{art_uri}" alt="cover art" /></div>'
        if art_uri
        else '<div class="art-panel art-grid"></div>'
    )
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 1600px; height: 900px; overflow: hidden;
    background: #0F1117; color: #F5F7FA;
    font-family: "PingFang SC", "Microsoft YaHei", "Inter", system-ui, sans-serif;
  }}
  .canvas {{
    position: relative; width: 1600px; height: 900px;
    padding: 76px 84px; display: flex; gap: 56px; align-items: stretch;
    background:
      radial-gradient(circle at 86% 18%, rgba(56, 189, 248, 0.14), transparent 42%),
      linear-gradient(180deg, #0F1117 0%, #121722 100%);
  }}
  .left {{
    flex: 1.25; display: flex; flex-direction: column; justify-content: space-between;
    z-index: 2;
  }}
  .kicker {{
    display: inline-flex; align-items: center; gap: 12px;
    font-size: 22px; font-weight: 600; letter-spacing: 0.08em;
    color: {theme["accent"]}; text-transform: uppercase;
  }}
  .kicker::before {{
    content: ""; width: 28px; height: 3px; background: {theme["accent"]}; display: inline-block;
  }}
  .title {{
    font-size: 62px; line-height: 1.22; font-weight: 800;
    color: #FFFFFF; letter-spacing: -0.02em; margin-top: 28px;
    word-break: break-word;
  }}
  .subtitle {{
    font-size: 28px; line-height: 1.5; color: #9BA6B8;
    margin-top: 24px; max-width: 760px;
  }}
  .footer {{
    display: flex; align-items: center; justify-content: space-between;
    border-top: 1px solid rgba(255,255,255,0.12); padding-top: 24px;
    font-size: 20px; color: #8B95A5;
  }}
  .brand {{ color: #F5F7FA; font-weight: 700; letter-spacing: 0.04em; }}
  .art-panel {{
    flex: 0.92; border-radius: 16px; overflow: hidden;
    border: 1px solid rgba(56, 189, 248, 0.24);
    background: #FFFFFF; padding: 16px;
    display: flex; align-items: center; justify-content: center;
    box-shadow: 0 24px 60px rgba(0, 0, 0, 0.45);
  }}
  .art-panel img {{
    width: 100%; height: 100%; object-fit: contain; display: block;
  }}
  .art-grid {{
    background:
      linear-gradient(rgba(56, 189, 248, 0.08) 1px, transparent 1px),
      linear-gradient(90deg, rgba(56, 189, 248, 0.08) 1px, transparent 1px),
      #161A22;
    background-size: 40px 40px;
  }}
</style>
</head>
<body>
  <div class="canvas">
    <div class="left">
      <div>
        <div class="kicker">{esc_kicker}</div>
        <h1 class="title">{esc_title}</h1>
        {"<p class='subtitle'>" + esc_sub + "</p>" if esc_sub else ""}
      </div>
      <div class="footer">
        <span class="brand">{theme["brand_name"]}</span>
        <span>把未知，玩成结果 · CSDN 技术专栏</span>
      </div>
    </div>
    {art_block}
  </div>
</body>
</html>
"""


def _inline_md(text: str) -> str:
    escaped = html.escape(text)
    escaped = _IMG_RE.sub(
        lambda m: f'<figure class="md-fig"><img src="{html.escape(m.group(2))}" alt="{html.escape(m.group(1))}" /><figcaption>{html.escape(m.group(1))}</figcaption></figure>',
        escaped,
    )
    escaped = _LINK_RE.sub(r'<a href="\2" target="_blank" rel="noopener">\1</a>', escaped)
    escaped = _INLINE_CODE_RE.sub(r"<code>\1</code>", escaped)
    escaped = _BOLD_RE.sub(r"<strong>\1</strong>", escaped)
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
        f'<div class="cover"><img src="{html.escape(cover_src)}" alt="cover" /></div>'
        if cover_src
        else ""
    )
    base_tag = f'<base href="{html.escape(base_href)}" />' if base_href else ""
    body_html = _markdown_to_preview_body(md_text)
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
{base_tag}
<title>{html.escape(title)} · CSDN 预览</title>
<style>
  body {{
    margin: 0; padding: 36px 20px; background: #F4F5F7; color: #222226;
    font-family: "PingFang SC", "Microsoft YaHei", system-ui, sans-serif;
    line-height: 1.75;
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
  .md-fig img {{ max-width: 100%; border-radius: 6px; border: 1px solid #E5E7EB; }}
  .md-fig figcaption {{ font-size: 12px; color: #6B7280; margin-top: 6px; }}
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
