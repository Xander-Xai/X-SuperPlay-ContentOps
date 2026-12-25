"""Zhihu column (专栏) formatting, linting, and desktop preview.

Reuses X-SuperPlay account brand palette from ``wechat_theme.py`` and encodes
Zhihu-specific rules:
- Draft.js-safe Markdown normalization (strip duplicate top H1, resolve local
  image paths to absolute paths for Wechatsync upload, normalize spacing)
- Deterministic quality & de-AI-ification gates (``shuorenhua`` cliché scan,
  paragraph breathing check, inline image/ALT verification, ``ai_assistance``)
- Zhihu desktop-width (690px) HTML preview for Playwright visual inspection
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image

from contentops.graphic.wechat_theme import FONT_STACK, MONO_STACK, THEMES
from contentops.graphic_article_images import MARKDOWN_IMAGE, markdown_alt_text
from contentops.platforms import platform_audit

_FENCE_RE = re.compile(r"^```")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_INLINE_CODE_RE = re.compile(r"`([^`]+)`")
_BOLD_RE = re.compile(r"\*\*([^*]+)\*\*")
_LINK_RE = re.compile(r"(?<!!)\[([^\]]+)\]\((https?://[^)\s]+)\)")

# High-frequency AI filler phrases forbidden by shuorenhua / 1024 editorial DNA.
ZHIHU_EXTRA_AI_CLICHES: tuple[str, ...] = (
    "不言而喻",
    "毋庸置疑",
    "让我们深入探讨",
    "在当今数字化时代",
    "是一把双刃剑",
)
AI_CLICHES: tuple[str, ...] = platform_audit.compose_ai_cliches(ZHIHU_EXTRA_AI_CLICHES)

SUPPORTED_IMAGE_FORMATS = {"PNG", "JPEG", "WEBP"}


@dataclass
class ZhihuLintResult:
    ok: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    stats: dict[str, Any] = field(default_factory=dict)


def extract_markdown_images(md_text: str) -> list[tuple[str, str]]:
    """Select real Markdown images without treating literal examples as media."""
    from contentops.graphic_article_images import markdown_image_items

    return [(alt.strip(), ref.strip()) for alt, ref in markdown_image_items(md_text)]


def strip_leading_duplicate_h1(md_text: str, title: str) -> str:
    """Remove leading ``# Title`` when it duplicates ``brief.title``."""
    lines = md_text.splitlines()
    norm_title = re.sub(r"\s+", " ", title.strip()).casefold()
    out: list[str] = []
    skipped = False
    for line in lines:
        if not skipped:
            stripped = line.strip()
            if not stripped:
                continue
            m = re.match(r"^#\s+(.+?)\s*$", stripped)
            if m and re.sub(r"\s+", " ", m.group(1)).casefold() == norm_title:
                skipped = True
                continue
            skipped = True
        out.append(line)
    return "\n".join(out).strip() + "\n"


def normalize_zhihu_markdown(md_text: str, *, title: str, project_dir: Path) -> str:
    """Normalize Markdown for Zhihu Draft.js import via Wechatsync.

    - Strips duplicate top-level H1 matching ``title``
    - Resolves local relative image paths to absolute paths so ``@wechatsync/cli``
      can upload them regardless of its own cwd
    - Ensures blank lines around headings and image paragraphs
    """
    from contentops.graphic_article_images import substitute_visible_image_refs

    cleaned = strip_leading_duplicate_h1(md_text, title)
    out_lines: list[str] = []
    in_fence = False

    def _resolve_img(match: re.Match[str]) -> str:
        alt = match.group(1).strip()
        src = match.group(2).strip()
        if re.match(r"^https?://", src, re.IGNORECASE) or src.startswith("data:"):
            return match.group(0)
        p = Path(src)
        if not p.is_absolute():
            p = (project_dir / p).resolve()
        return f"![{alt}]({p.as_posix()})"

    for raw in cleaned.splitlines():
        if _FENCE_RE.match(raw.strip()):
            in_fence = not in_fence
            out_lines.append(raw)
            continue
        if in_fence:
            out_lines.append(raw)
            continue

        line = substitute_visible_image_refs(MARKDOWN_IMAGE, _resolve_img, raw)
        is_heading = bool(_HEADING_RE.match(line.strip()))
        is_img = bool(MARKDOWN_IMAGE.fullmatch(line.strip()))
        if (is_heading or is_img) and out_lines and out_lines[-1].strip():
            out_lines.append("")
        out_lines.append(line)
        if is_img:
            out_lines.append("")

    # Collapse 3+ consecutive blank lines into 2
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(out_lines)).strip() + "\n"
    return text


def lint_zhihu_article(
    brief: dict[str, Any],
    md_text: str,
    *,
    project_dir: Path,
) -> ZhihuLintResult:
    """Validate brief metadata, de-AI-ification, breathing, and image assets."""
    errors: list[str] = []
    warnings: list[str] = []

    title = str(brief.get("title") or "").strip()
    digest = str(brief.get("digest") or "").strip()
    tags = brief.get("tags") or []
    ai_assistance = str(brief.get("ai_assistance") or "").strip().lower()

    if not title:
        errors.append("brief.json 缺少 title")
    elif len(title) > 100:
        errors.append(f"标题超过知乎硬上限 100 字（当前 {len(title)} 字）")
    elif len(title) > 60:
        warnings.append(f"标题超过软建议 60 字（当前 {len(title)} 字），移动端可能折叠")

    if not digest:
        errors.append("brief.json 缺少 digest（摘要，建议 <=120 字）")
    elif len(digest) > 120:
        errors.append(f"digest 超过 120 字上限（当前 {len(digest)} 字）")

    if not isinstance(tags, list) or not (1 <= len(tags) <= 5):
        errors.append("brief.json 需要 1-5 个 tags（知乎话题标签）")

    if ai_assistance not in ("yes", "no"):
        errors.append("brief.json 必须显式声明 ai_assistance 为 'yes' 或 'no'（知乎创作者规范）")

    body_stripped = strip_leading_duplicate_h1(md_text, title).strip()
    char_count = len(re.sub(r"\s+", "", body_stripped))
    if char_count < 600:
        errors.append(f"正文有效字符过少（{char_count} < 600），禁止用短文/占位稿充数")
    elif char_count > 100000:
        errors.append(f"正文超过知乎硬上限 100000 字（当前 {char_count} 字）")

    # Scan prose outside code fences for AI clichés & giant paragraphs
    in_fence = False
    prose_lines: list[str] = []
    long_paras: list[int] = []
    para_buf: list[str] = []

    def _flush_para(idx: int) -> None:
        if not para_buf:
            return
        joined = "".join(para_buf).strip()
        if joined and not joined.startswith(("#", ">", "|", "-", "*", "1.", "!")):
            if len(joined) > 450:
                long_paras.append(idx)
        para_buf.clear()

    for idx, line in enumerate(body_stripped.splitlines(), start=1):
        if _FENCE_RE.match(line.strip()):
            _flush_para(idx)
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if not line.strip():
            _flush_para(idx)
            continue
        para_buf.append(line.strip())
        prose_lines.append(line)
    _flush_para(len(body_stripped.splitlines()))

    if long_paras:
        warnings.append(f"存在超长段落（>450字，行号 {long_paras[:5]}），建议按 3-4 行拆分提升移动端完读率")

    prose_blob = "\n".join(prose_lines)
    cliche_hits = platform_audit.find_ai_cliches(prose_blob, AI_CLICHES)
    if cliche_hits:
        warnings.append(f"AI 套话提示（{', '.join(cliche_hits)}），建议在终审时按 shuorenhua 规则改写")

    images = extract_markdown_images(body_stripped)
    if not images:
        errors.append("长文至少需要 1 张正文配图（建议每 800-1000 字 1 张）")

    checked_images: list[dict[str, Any]] = []
    for alt, src in images:
        if not alt:
            errors.append(f"正文图片缺少 ALT/图注说明: {src}")
        if re.match(r"^https?://", src, re.IGNORECASE):
            checked_images.append({"src": src, "alt": alt, "kind": "remote"})
            continue
        img_path = Path(src) if Path(src).is_absolute() else (project_dir / src)
        if not img_path.is_file():
            errors.append(f"正文插图文件不存在: {src}")
            continue
        try:
            with Image.open(img_path) as im:
                fmt = (im.format or "").upper()
                w, h = im.size
            if fmt not in SUPPORTED_IMAGE_FORMATS:
                errors.append(f"不支持的图片格式 {fmt}: {src}")
            checked_images.append({"src": str(img_path), "alt": alt, "width": w, "height": h, "format": fmt})
        except Exception as exc:  # noqa: BLE001
            errors.append(f"图片无法解析 ({exc}): {src}")

    return ZhihuLintResult(
        ok=not errors,
        errors=errors,
        warnings=warnings,
        stats={
            "title_len": len(title),
            "digest_len": len(digest),
            "char_count": char_count,
            "image_count": len(images),
            "cliche_hits": cliche_hits,
            "long_paragraphs": long_paras,
            "images": checked_images,
        },
    )


def _inline_md_to_html(text: str) -> str:
    escaped = html.escape(text)
    escaped = _INLINE_CODE_RE.sub(lambda m: f"<code>{m.group(1)}</code>", escaped)
    escaped = _BOLD_RE.sub(lambda m: f"<strong>{m.group(1)}</strong>", escaped)
    escaped = _LINK_RE.sub(lambda m: f'<a href="{m.group(2)}" target="_blank" rel="noopener">{m.group(1)}</a>', escaped)
    return escaped


def render_zhihu_sync_html(
    *,
    title: str,
    md_text: str,
    project_dir: Path,
) -> str:
    """Render clean semantic HTML for ``wechatsync:zhihu`` import.

    Why HTML instead of Markdown: ``@wechatsync/cli``'s built-in
    ``markdownToHtml()`` has no table parser. GFM tables are rendered as stacked
    paragraphs and lists because Zhihu's mobile editor does not reliably display
    native HTML tables.
    Local image paths remain absolute filesystem paths so the CLI uploads them
    to ``zhimg.com``.
    """
    cleaned = strip_leading_duplicate_h1(md_text, title)
    blocks: list[str] = []
    in_fence = False
    fence_lang = ""
    fence_lines: list[str] = []
    table_lines: list[str] = []
    list_kind: str | None = None
    list_items: list[str] = []

    def _flush_list() -> None:
        nonlocal list_kind
        if not list_kind or not list_items:
            list_kind = None
            list_items.clear()
            return
        inner = "".join(f"<li>{item}</li>" for item in list_items)
        blocks.append(f"<{list_kind}>{inner}</{list_kind}>")
        list_kind = None
        list_items.clear()

    def _flush_table() -> None:
        if not table_lines:
            return
        rows: list[list[str]] = []
        for idx, row_line in enumerate(table_lines):
            cells = [c.strip() for c in row_line.strip().strip("|").split("|")]
            if idx == 1 and cells and all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
                continue
            rows.append(cells)
        if rows:
            headers = rows[0]
            for row_index, row in enumerate(rows[1:], start=1):
                lead = row[0] if row else f"第 {row_index} 项"
                lead_header = headers[0] if headers else "项目"
                details = "".join(
                    "<li><strong>" + _inline_md_to_html(headers[col] if col < len(headers) else f"字段 {col + 1}")
                    + "：</strong>" + _inline_md_to_html(value) + "</li>"
                    for col, value in enumerate(row[1:], start=1)
                )
                blocks.append(
                    f"<p><strong>{_inline_md_to_html(lead_header)}：{_inline_md_to_html(lead)}</strong></p>"
                )
                if details:
                    blocks.append(f"<ul>{details}</ul>")
        table_lines.clear()

    for raw in cleaned.splitlines():
        stripped = raw.strip()
        fence_m = re.match(r"^```([a-zA-Z0-9_+-]*)\s*$", stripped)
        if fence_m:
            _flush_list()
            _flush_table()
            if in_fence:
                cls = f' class="language-{html.escape(fence_lang)}"' if fence_lang else ""
                blocks.append(f"<pre><code{cls}>{html.escape(chr(10).join(fence_lines))}</code></pre>")
                fence_lines.clear()
                fence_lang = ""
                in_fence = False
            else:
                in_fence = True
                fence_lang = fence_m.group(1)
            continue
        if in_fence:
            fence_lines.append(raw)
            continue

        if stripped.startswith("|") and "|" in stripped[1:]:
            _flush_list()
            table_lines.append(stripped)
            continue
        _flush_table()

        if not stripped:
            _flush_list()
            continue

        img_m = MARKDOWN_IMAGE.fullmatch(stripped)
        if img_m:
            _flush_list()
            alt, src = markdown_alt_text(img_m.group(1)).strip(), img_m.group(2).strip()
            if re.match(r"^https?://", src, re.IGNORECASE) or src.startswith("data:"):
                img_src = src
            else:
                p = Path(src)
                if not p.is_absolute():
                    p = (project_dir / p).resolve()
                img_src = p.as_posix()
            blocks.append(f'<p><img src="{html.escape(img_src)}" alt="{html.escape(alt)}" /></p>')
            continue

        if re.fullmatch(r"-{3,}", stripped):
            _flush_list()
            blocks.append("<hr />")
            continue

        hm = _HEADING_RE.match(stripped)
        if hm:
            _flush_list()
            lvl = min(4, max(2, len(hm.group(1))))
            blocks.append(f"<h{lvl}>{_inline_md_to_html(hm.group(2))}</h{lvl}>")
            continue

        if stripped.startswith(">"):
            _flush_list()
            blocks.append(f"<blockquote>{_inline_md_to_html(stripped.lstrip('> '))}</blockquote>")
            continue

        ol_m = re.match(r"^\d+\.\s+(.+)$", stripped)
        if ol_m:
            if list_kind != "ol":
                _flush_list()
                list_kind = "ol"
            list_items.append(_inline_md_to_html(ol_m.group(1).strip()))
            continue

        if stripped.startswith(("- ", "* ")):
            if list_kind != "ul":
                _flush_list()
                list_kind = "ul"
            list_items.append(_inline_md_to_html(stripped[2:].strip()))
            continue

        _flush_list()
        blocks.append(f"<p>{_inline_md_to_html(stripped)}</p>")

    _flush_list()
    _flush_table()
    return (
        "<!DOCTYPE html>\n"
        '<html lang="zh-CN">\n<head>\n<meta charset="utf-8" />\n'
        f"<title>{html.escape(title.strip())}</title>\n</head>\n<body>\n"
        + "\n".join(blocks)
        + "\n</body>\n</html>\n"
    )


def render_zhihu_preview_html(
    *,
    brief: dict[str, Any],
    md_text: str,
    cover_uri: str,
    project_dir: Path,
) -> str:
    """Render a Zhihu-column-faithful 690px desktop preview HTML."""
    brand = THEMES.get(brief.get("account_slug"), THEMES["x-superplay-1024"])["brand_name"]
    title = str(brief.get("title") or "").strip()
    digest = str(brief.get("digest") or "").strip()
    tags = [str(t) for t in (brief.get("tags") or [])]
    ai_flag = str(brief.get("ai_assistance") or "unknown").strip().lower()
    cleaned = strip_leading_duplicate_h1(md_text, title)

    blocks: list[str] = []
    in_fence = False
    fence_lines: list[str] = []
    table_lines: list[str] = []

    def _flush_table() -> None:
        if not table_lines:
            return
        rows = []
        for idx, row_line in enumerate(table_lines):
            cells = [c.strip() for c in row_line.strip().strip("|").split("|")]
            if idx == 1 and all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
                continue
            tag = "th" if idx == 0 else "td"
            rows.append("<tr>" + "".join(f"<{tag}>{_inline_md_to_html(c)}</{tag}>" for c in cells) + "</tr>")
        blocks.append(f"<table>{''.join(rows)}</table>")
        table_lines.clear()

    for line in cleaned.splitlines():
        if _FENCE_RE.match(line.strip()):
            _flush_table()
            if in_fence:
                blocks.append(f"<pre><code>{html.escape(chr(10).join(fence_lines))}</code></pre>")
                fence_lines.clear()
                in_fence = False
            else:
                in_fence = True
            continue
        if in_fence:
            fence_lines.append(line)
            continue

        stripped = line.strip()
        if stripped.startswith("|") and "|" in stripped[1:]:
            table_lines.append(stripped)
            continue
        _flush_table()

        if not stripped:
            continue

        img_m = MARKDOWN_IMAGE.fullmatch(stripped)
        if img_m:
            alt, src = markdown_alt_text(img_m.group(1)).strip(), img_m.group(2).strip()
            img_src = src
            if not re.match(r"^https?://", src, re.IGNORECASE):
                p = Path(src) if Path(src).is_absolute() else (project_dir / src)
                img_src = p.resolve().as_uri()
            blocks.append(
                f'<figure><img src="{html.escape(img_src)}" alt="{html.escape(alt)}" />'
                f'<figcaption>{html.escape(alt)}</figcaption></figure>'
            )
            continue

        hm = _HEADING_RE.match(stripped)
        if hm:
            lvl = min(4, max(2, len(hm.group(1))))
            blocks.append(f"<h{lvl}>{_inline_md_to_html(hm.group(2))}</h{lvl}>")
            continue

        if stripped.startswith(">"):
            blocks.append(f"<blockquote>{_inline_md_to_html(stripped.lstrip('> '))}</blockquote>")
            continue

        if stripped.startswith(("- ", "* ")):
            blocks.append(f"<p class='li'>• {_inline_md_to_html(stripped[2:].strip())}</p>")
            continue

        blocks.append(f"<p>{_inline_md_to_html(stripped)}</p>")

    _flush_table()
    tag_pills = "".join(f'<span class="tag">{html.escape(t)}</span>' for t in tags)
    ai_badge = {
        "yes": "已声明 AI 辅助创作",
        "no": "人工独立创作",
    }.get(ai_flag, "AI 辅助情况待作者核对")

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{html.escape(title)} · 知乎专栏预览</title>
<style>
  body {{ margin: 0; background: #F6F6F6; color: #121212; font-family: {FONT_STACK}; overflow-wrap: anywhere; }}
  .topbar {{ background: #FFFFFF; border-bottom: 1px solid #EBEBEB; padding: 14px 24px; font-size: 14px; color: #8590A6; }}
  .wrap {{ max-width: 690px; margin: 24px auto 64px; background: #FFFFFF; padding: 32px 36px 48px; border-radius: 4px; box-shadow: 0 1px 3px rgba(18,18,18,0.08); }}
  .cover {{ width: 100%; aspect-ratio: 16 / 9; object-fit: cover; border-radius: 4px; margin-bottom: 24px; }}
  h1 {{ font-size: 26px; line-height: 1.38; font-weight: 700; margin: 0 0 14px; color: #121212; }}
  .meta {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 20px; font-size: 13px; color: #8590A6; }}
  .tag {{ background: #F6F6F6; color: #056DE8; padding: 3px 10px; border-radius: 999px; }}
  .ai-badge {{ background: #F0F9FF; color: #0284C7; padding: 3px 10px; border-radius: 4px; }}
  .digest {{ background: #F8FAFC; border-left: 3px solid #056DE8; padding: 10px 14px; color: #444; font-size: 14px; margin-bottom: 24px; line-height: 1.6; }}
  h2 {{ font-size: 20px; font-weight: 700; margin: 28px 0 12px; color: #121212; border-bottom: 1px solid #F0F0F0; padding-bottom: 6px; }}
  h3 {{ font-size: 17px; font-weight: 700; margin: 22px 0 10px; color: #1A1A1A; }}
  p {{ font-size: 16px; line-height: 1.75; margin: 0 0 16px; color: #121212; }}
  p.li {{ padding-left: 8px; margin-bottom: 10px; }}
  blockquote {{ margin: 16px 0; padding: 10px 14px; border-left: 3px solid #D3D3D3; color: #646464; background: #FAFAFA; font-size: 15px; line-height: 1.7; }}
  pre {{ background: #0F1117; color: #E2E8F0; padding: 14px 16px; border-radius: 6px; overflow-x: auto; font-family: {MONO_STACK}; font-size: 13.5px; line-height: 1.6; margin: 16px 0; }}
  code {{ font-family: {MONO_STACK}; background: #F6F6F6; padding: 2px 5px; border-radius: 3px; font-size: 0.9em; }}
  pre code {{ background: transparent; padding: 0; }}
  figure {{ margin: 20px 0; text-align: center; }}
  figure img {{ box-sizing: border-box; max-width: 100%; border-radius: 4px; border: 1px solid #EBEBEB; }}
  figcaption {{ font-size: 13px; color: #596577; margin-top: 8px; }}
  table {{ width: 100%; border-collapse: collapse; margin: 18px 0; font-size: 14px; }}
  th, td {{ border: 1px solid #E5E7EB; padding: 8px 10px; text-align: left; }}
  th {{ background: #F8FAFC; font-weight: 600; }}
  @media (max-width: 600px) {{
    .topbar {{ padding: 12px 16px; }}
    .wrap {{ margin: 0; padding: 24px 16px 40px; border-radius: 0; }}
    h1 {{ font-size: 25px; }}
    pre {{ white-space: pre; overflow-wrap: normal; font-size: 13px; }}
    table {{ display: block; overflow-x: auto; }}
  }}
</style>
</head>
<body>
  <div class="topbar">知乎专栏预览 · {brand} · 桌面端 690px 模拟视图</div>
  <div class="wrap">
    <img class="cover" src="{html.escape(cover_uri)}" alt="{html.escape("封面：" + title)}" />
    <h1>{html.escape(title)}</h1>
    <div class="meta">
      <span>作者：{brand}</span>
      <span class="ai-badge">{ai_badge}</span>
      {tag_pills}
    </div>
    <div class="digest">摘要：{html.escape(digest)}</div>
    {''.join(blocks)}
  </div>
</body>
</html>
"""
