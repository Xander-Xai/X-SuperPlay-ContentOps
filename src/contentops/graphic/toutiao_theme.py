"""Deterministic Markdown-to-Toutiao HTML renderer and editorial quality gate.

Designed for Toutiao's ProseMirror/Draft.js rich-text editor and Wechatsync's
``toutiao`` adapter (which unwraps nested spans and strips data attributes):
- Clean semantic HTML (``<h2>``, ``<h3>``, ``<p>``, ``<strong>``, ``<blockquote>``,
  ``<ul>``/``<ol>``, ``<pre><code>``, ``<figure><img><figcaption>``)
- External Markdown links ``[label](url)`` converted to numbered citations ``[1]``
  plus an end-of-article ``参考资料`` block (no clickable outbound ``<a>`` tags)
- Mobile-first readability & anti-AI-slop deterministic quality gates
"""

from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Any

from contentops.graphic_article_images import MARKDOWN_IMAGE, markdown_alt_text

from contentops.platforms import platform_audit
from contentops.publish import x_image

_INLINE_TOKEN_RE = re.compile(
    r"(`[^`]+`|\*\*[^*]+\*\*|==[^=]+==|\[[^\]]+\]\([^)]+\))"
)

_CALLOUT_MAP = {
    "TIP": "实践建议",
    "NOTE": "背景说明",
    "IMPORTANT": "核心结论",
    "WARNING": "避坑提醒",
}

CLICKBAIT_PATTERNS: tuple[str, ...] = (
    "震惊",
    "惊爆",
    "吓死",
    "传疯了",
    "99%的人不知道",
    "不看后悔",
    "全网疯传",
    "彻底沸腾",
)

TOUTIAO_EXTRA_AI_CLICHES: tuple[str, ...] = (
    "不可否认",
    "在这个快速发展的时代",
    "毫无疑问的是",
    "总而言之，言而总之",
    "让我们一起拭目以待",
    "不仅如此，更重要的是",
    "闭环",
)
AI_CLICHE_PATTERNS: tuple[str, ...] = platform_audit.compose_ai_cliches(TOUTIAO_EXTRA_AI_CLICHES)

_IMG_MD_RE = MARKDOWN_IMAGE
_IMG_HTML_RE = re.compile(r'<img\b[^>]*\bsrc=["\']([^"\']+)["\']', re.IGNORECASE)


def _render_inline(text: str, footnotes: list[tuple[str, str]]) -> str:
    """Render inline bold, highlight, code, and links (collected into footnotes)."""
    parts: list[str] = []
    pos = 0
    for m in _INLINE_TOKEN_RE.finditer(text):
        if m.start() > pos:
            parts.append(html.escape(text[pos:m.start()]))
        tok = m.group(0)
        if tok.startswith("`") and tok.endswith("`"):
            parts.append(f"<code>{html.escape(tok[1:-1])}</code>")
        elif tok.startswith("**") and tok.endswith("**"):
            parts.append(f"<strong>{html.escape(tok[2:-2])}</strong>")
        elif tok.startswith("==") and tok.endswith("=="):
            parts.append(f"<strong>{html.escape(tok[2:-2])}</strong>")
        elif tok.startswith("["):
            lm = re.match(r"^\[([^\]]+)\]\(([^)]+)\)$", tok)
            if lm:
                label, url = lm.group(1), lm.group(2)
                footnotes.append((label, url))
                idx = len(footnotes)
                parts.append(f"{html.escape(label)}[{idx}]")
            else:
                parts.append(html.escape(tok))
        pos = m.end()
    if pos < len(text):
        parts.append(html.escape(text[pos:]))
    return "".join(parts)


def render_markdown_to_toutiao_html(md_text: str) -> str:
    """Convert Markdown to clean, Toutiao-editor-native semantic HTML."""
    lines = md_text.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    footnotes: list[tuple[str, str]] = []

    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # Skip top-level H1 (Toutiao uses a separate title field)
        if stripped.startswith("# ") and not stripped.startswith("## "):
            i += 1
            continue

        # Fenced code block
        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            i += 1
            code_lines: list[str] = []
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            if i < n:
                i += 1
            cls = f' class="language-{html.escape(lang)}"' if lang else ""
            out.append(f"<pre><code{cls}>{html.escape(chr(10).join(code_lines))}</code></pre>")
            continue

        # Image: ![caption](path)
        im = _IMG_MD_RE.fullmatch(stripped)
        if im:
            alt = html.escape(markdown_alt_text(im.group(1)).strip())
            src = html.escape(im.group(2).strip())
            if alt:
                out.append(
                    f'<figure><img src="{src}" alt="{alt}" />'
                    f"<figcaption>{alt}</figcaption></figure>"
                )
            else:
                out.append(f'<p><img src="{src}" alt="" /></p>')
            i += 1
            continue

        # Horizontal rule
        if stripped in ("---", "***", "___"):
            out.append("<hr />")
            i += 1
            continue

        # Headings H2 / H3
        if stripped.startswith("## "):
            out.append(f"<h2>{_render_inline(stripped[3:].strip(), footnotes)}</h2>")
            i += 1
            continue
        if stripped.startswith("### "):
            out.append(f"<h3>{_render_inline(stripped[4:].strip(), footnotes)}</h3>")
            i += 1
            continue

        # Markdown table -> clean bullet/paragraph summary (Toutiao editor strips complex tables)
        if stripped.startswith("|") and i + 1 < n and set(lines[i + 1].strip()) <= set("|-: "):
            headers = [c.strip() for c in stripped.strip("|").split("|")]
            i += 2
            rows: list[list[str]] = []
            while i < n and lines[i].strip().startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            items = []
            for row in rows:
                pairs = [
                    f"<strong>{html.escape(h)}</strong>：{html.escape(v)}"
                    for h, v in zip(headers, row)
                    if v
                ]
                items.append(f"<li>{'；'.join(pairs)}</li>")
            if items:
                out.append(f"<ul>{''.join(items)}</ul>")
            continue

        # Blockquote / Callout
        if stripped.startswith(">"):
            quote_lines: list[str] = []
            while i < n and lines[i].strip().startswith(">"):
                quote_lines.append(lines[i].strip().lstrip(">").strip())
                i += 1
            callout_match = re.match(r"^\[!(TIP|NOTE|IMPORTANT|WARNING)\]\s*(.*)$", quote_lines[0]) if quote_lines else None
            if callout_match:
                label = _CALLOUT_MAP[callout_match.group(1)]
                rest = [callout_match.group(2), *quote_lines[1:]]
                body = " ".join(x for x in rest if x).strip()
                out.append(
                    f"<blockquote><p><strong>【{label}】</strong>"
                    f"{_render_inline(body, footnotes)}</p></blockquote>"
                )
            else:
                body = " ".join(x for x in quote_lines if x).strip()
                out.append(f"<blockquote><p>{_render_inline(body, footnotes)}</p></blockquote>")
            continue

        # Unordered list
        if re.match(r"^[-*+]\s+", stripped):
            items: list[str] = []
            while i < n and re.match(r"^[-*+]\s+", lines[i].strip()):
                item_text = re.sub(r"^[-*+]\s+", "", lines[i].strip())
                items.append(f"<li>{_render_inline(item_text, footnotes)}</li>")
                i += 1
            out.append(f"<ul>{''.join(items)}</ul>")
            continue

        # Ordered list
        if re.match(r"^\d+\.\s+", stripped):
            items = []
            while i < n and re.match(r"^\d+\.\s+", lines[i].strip()):
                item_text = re.sub(r"^\d+\.\s+", "", lines[i].strip())
                items.append(f"<li>{_render_inline(item_text, footnotes)}</li>")
                i += 1
            out.append(f"<ol>{''.join(items)}</ol>")
            continue

        # Normal paragraph (keep contiguous lines until blank or block boundary)
        para_lines: list[str] = [stripped]
        i += 1
        while i < n:
            nxt = lines[i].strip()
            if (
                not nxt
                or nxt.startswith(("#", ">", "```", "|", "---", "***", "___"))
                or _IMG_MD_RE.fullmatch(nxt)
                or re.match(r"^[-*+]\s+", nxt)
                or re.match(r"^\d+\.\s+", nxt)
            ):
                break
            para_lines.append(nxt)
            i += 1
        out.append(f"<p>{_render_inline(' '.join(para_lines), footnotes)}</p>")

    if footnotes:
        out.append("<h3>参考资料</h3>")
        ref_items = [
            f"<li>[{idx}] {html.escape(label)}：{html.escape(url)}</li>"
            for idx, (label, url) in enumerate(footnotes, start=1)
        ]
        out.append(f"<ol>{''.join(ref_items)}</ol>")

    return "\n".join(out) + "\n"


def render_toutiao_preview_html(
    *,
    title: str,
    digest: str,
    tags: list[str],
    account_name: str,
    cover_rel_src: str,
    article_html: str,
) -> str:
    """Wrap semantic Toutiao HTML in a mobile-first local preview shell."""
    tag_badges = "".join(
        f'<span class="tag">#{html.escape(t)}</span>' for t in tags
    )
    cover_block = (
        f'<div class="cover-wrap"><img src="{html.escape(cover_rel_src)}" alt="cover" /></div>'
        if cover_rel_src
        else ""
    )
    digest_block = (
        f'<div class="digest">{html.escape(digest)}</div>' if digest else ""
    )
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>{html.escape(title)} - 今日头条预览</title>
<style>
  body {{ margin:0; padding:24px 12px; background:#f4f5f7; color:#1f2329;
         font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif; }}
  .phone {{ max-width:680px; margin:0 auto; background:#ffffff; border-radius:12px;
            box-shadow:0 6px 24px rgba(15,17,23,0.08); padding:28px 26px 40px; }}
  .meta {{ font-size:13px; color:#646a73; margin-bottom:10px; display:flex; gap:10px; align-items:center; }}
  .badge {{ background:#fff1f0; color:#d93025; padding:2px 8px; border-radius:4px; font-weight:600; font-size:12px; }}
  h1.title {{ font-size:24px; line-height:1.38; margin:0 0 14px; font-weight:700; color:#111827; }}
  .digest {{ font-size:14px; color:#4e5969; background:#f7f8fa; border-left:3px solid #d93025;
             padding:10px 12px; margin-bottom:18px; border-radius:4px; }}
  .cover-wrap {{ margin:0 0 20px; border-radius:8px; overflow:hidden; }}
  .cover-wrap img {{ width:100%; display:block; aspect-ratio:16/9; object-fit:cover; }}
  .article h2 {{ font-size:19px; margin:26px 0 10px; padding-left:10px; border-left:4px solid #d93025; color:#111827; }}
  .article h3 {{ font-size:16.5px; margin:20px 0 8px; color:#1f2329; }}
  .article p {{ font-size:16px; line-height:1.78; margin:0 0 14px; color:#222222; }}
  .article blockquote {{ margin:16px 0; padding:12px 14px; background:#f7f8fa; border-left:3px solid #38bdf8; color:#374151; }}
  .article blockquote p {{ margin:0; font-size:15px; }}
  .article ul, .article ol {{ margin:10px 0 16px; padding-left:22px; line-height:1.75; font-size:15.5px; }}
  .article figure {{ margin:18px 0; text-align:center; }}
  .article figure img {{ max-width:100%; border-radius:8px; display:block; margin:0 auto; }}
  .article figcaption {{ font-size:12.5px; color:#86909c; margin-top:6px; }}
  .article pre {{ background:#0f1117; color:#e5e7eb; padding:12px 14px; border-radius:8px; overflow-x:auto; font-size:13px; }}
  .article code {{ font-family:'SF Mono',Consolas,monospace; background:#f2f3f5; padding:1px 5px; border-radius:3px; font-size:14px; }}
  .article pre code {{ background:none; padding:0; }}
  .tags {{ margin-top:24px; padding-top:14px; border-top:1px solid #eef0f3; display:flex; flex-wrap:wrap; gap:8px; }}
  .tag {{ font-size:12.5px; color:#4e5969; background:#f2f3f5; padding:4px 10px; border-radius:999px; }}
</style>
</head>
<body>
  <div class="phone">
    <div class="meta"><span class="badge">头条号草稿预览</span><span>{html.escape(account_name)}</span></div>
    <h1 class="title">{html.escape(title)}</h1>
    {digest_block}
    {cover_block}
    <div class="article">{article_html}</div>
    <div class="tags">{tag_badges}</div>
  </div>
</body>
</html>
"""


def extract_image_refs(html_text: str) -> list[str]:
    """Return all ``<img src="...">`` references in document order."""
    return [m.group(1).strip() for m in _IMG_HTML_RE.finditer(html_text) if m.group(1).strip()]


def inspect_raster_image(path: Path, *, min_width: int, require_16_9: bool = False) -> dict[str, Any]:
    """Verify an image file is a real raster PNG/JPEG meeting Toutiao dimensions."""
    if not path.is_file():
        return {"ok": False, "code": "IMAGE_ABSENT", "path": str(path)}
    raw = path.read_bytes()
    fmt = x_image.sniff(raw)
    if fmt not in ("png", "jpeg"):
        return {"ok": False, "code": "IMAGE_NOT_RASTER", "path": str(path), "format": fmt}
    try:
        facts = x_image.image_facts_from_bytes(raw, path.name)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "code": "IMAGE_UNDECODABLE", "path": str(path), "error": str(exc)}
    if facts.width < min_width:
        return {"ok": False, "code": "IMAGE_TOO_NARROW", **facts.as_dict(), "min_width": min_width}
    if require_16_9:
        ratio = facts.width / max(1, facts.height)
        if not (1.55 <= ratio <= 1.95):
            return {"ok": False, "code": "IMAGE_WRONG_ASPECT", **facts.as_dict(), "ratio": round(ratio, 3)}
    return {"ok": True, **facts.as_dict(), "bytes": len(raw)}


def audit_toutiao_article(
    *,
    title: str,
    md_text: str,
    html_text: str,
    project_dir: Path,
    cover_path: Path,
    digest: str = "",
    tags: list[str] | None = None,
) -> dict[str, Any]:
    """Run deterministic Toutiao editorial, anti-AI-slop, and media hard gates."""
    blockers: list[str] = []
    warnings: list[str] = []

    t = title.strip()
    if not t:
        blockers.append("TITLE_EMPTY")
    elif len(t) > 30:
        blockers.append(f"TITLE_OVER_HARD:{len(t)}>30")
    elif len(t) > 24:
        warnings.append(f"TITLE_OVER_SOFT:{len(t)}>24")

    clickbait_hits = [kw for kw in CLICKBAIT_PATTERNS if kw in t]
    if clickbait_hits:
        blockers.append(f"TITLE_CLICKBAIT:{','.join(clickbait_hits)}")

    plain = re.sub(r"<[^>]+>", " ", html_text)
    plain_compact = re.sub(r"\s+", "", plain)
    body_len = len(plain_compact)
    if body_len < 600:
        blockers.append(f"BODY_TOO_SHORT:{body_len}<600")
    elif body_len > 50000:
        blockers.append(f"BODY_OVER_HARD:{body_len}>50000")

    h2_count = len(re.findall(r"<h[23]\b", html_text))
    if h2_count < 2:
        blockers.append(f"SUBHEADINGS_TOO_FEW:{h2_count}<2")

    paragraphs = [re.sub(r"<[^>]+>", "", p).strip() for p in re.findall(r"<p>(.*?)</p>", html_text, re.S)]
    text_paras = [p for p in paragraphs if p]
    long_paras = [len(p) for p in text_paras if len(p) > 260]
    if long_paras:
        warnings.append(f"PARAGRAPH_WALL_OF_TEXT:count={len(long_paras)},max={max(long_paras)}>260")

    ai_hits = platform_audit.find_ai_cliches(md_text, AI_CLICHE_PATTERNS)
    if len(ai_hits) >= 3:
        warnings.append(f"AI_CLICHE_EXCESS:{','.join(ai_hits)}")
    elif ai_hits:
        warnings.append(f"AI_CLICHE_MINOR:{','.join(ai_hits)}")

    if re.search(r'<a\s+href=["\']https?://', html_text, re.I):
        blockers.append("OUTBOUND_ANCHOR_FORBIDDEN")

    cover_info = inspect_raster_image(cover_path, min_width=800, require_16_9=True)
    if not cover_info["ok"]:
        blockers.append(f"COVER_{cover_info['code']}")

    img_refs = extract_image_refs(html_text)
    if not img_refs:
        blockers.append("INLINE_IMAGES_ABSENT")
    elif len(img_refs) < 3:
        warnings.append(f"INLINE_IMAGES_BELOW_3:{len(img_refs)}")

    inline_checks: list[dict[str, Any]] = []
    for ref in img_refs:
        p = Path(ref) if Path(ref).is_absolute() else (project_dir / ref)
        info = inspect_raster_image(p, min_width=600, require_16_9=False)
        inline_checks.append({"ref": ref, **info})
        if not info["ok"]:
            blockers.append(f"INLINE_IMAGE_{info['code']}:{ref}")

    body_for_digest = "\n".join(
        line for line in md_text.splitlines() if not line.strip().startswith("#")
    )
    resolved_digest = digest.strip() or platform_audit.build_digest(body_for_digest, 100)
    if len(resolved_digest) > 100:
        blockers.append(f"DIGEST_OVER_100:{len(resolved_digest)}")

    resolved_tags = [str(x).strip() for x in (tags or []) if str(x).strip()][:5]
    if len(resolved_tags) < 3:
        auto_tags = platform_audit.suggest_tags(t, md_text, 5)
        for tag in auto_tags:
            if tag not in resolved_tags and len(resolved_tags) < 5:
                resolved_tags.append(tag)

    missing_terms = platform_audit.title_terms_missing_from_body(t, md_text)
    if missing_terms:
        warnings.append(f"TOPIC_COVERAGE_LOW:{','.join(missing_terms)}")

    return {
        "ok": len(blockers) == 0,
        "blockers": blockers,
        "warnings": warnings,
        "metrics": {
            "title_len": len(t),
            "body_chars": body_len,
            "headings": h2_count,
            "paragraphs": len(text_paras),
            "inline_images": len(img_refs),
            "digest_len": len(resolved_digest),
            "tags_count": len(resolved_tags),
        },
        "digest": resolved_digest,
        "tags": resolved_tags,
        "cover": cover_info,
        "inline_images": inline_checks,
    }
