"""Deterministic Markdown-to-WeChat HTML renderer for X-SuperPlay accounts.

Converts structured Markdown into WeChat-editor-safe inline-CSS HTML aligned
with the ``x-superplay-future-intelligence`` (or ``x-superplay-1024``) palette:
no ``<div>``, no ``<style>``, no ``class``/``id``, and every text run wrapped
in ``<span leaf="">...</span>`` so ``validate_gzh_html.py`` passes with 0 errors.
"""

from __future__ import annotations

import html
import re
from typing import Any

FONT_STACK = "-apple-system,BlinkMacSystemFont,'PingFang SC','Hiragino Sans GB','Microsoft YaHei',sans-serif"
MONO_STACK = "'SF Mono',Consolas,Monaco,monospace"

THEMES: dict[str, dict[str, str]] = {
    "x-superplay-future-intelligence": {
        "brand_name": "X超玩·未来智能",
        "slogan": "把 AI 做成真正能运行、上线和解决问题的项目",
        "accent": "#157F8B",
        "accent_bright": "#38BDF8",
        "accent_soft": "#EEF6F8",
        "ink": "#202B31",
        "body": "#334147",
        "muted": "#65747A",
        "border": "#DCE4E7",
        "surface": "#F9FBFA",
        "code_bg": "#0F1117",
        "code_header": "#181C24",
    },
    "x-superplay-1024": {
        "brand_name": "X超玩·1024",
        "slogan": "亲自测试 AI 新能力、新玩法和新生意",
        "accent": "#0284C7",
        "accent_bright": "#38BDF8",
        "accent_soft": "#F0F9FF",
        "ink": "#18232B",
        "body": "#33414B",
        "muted": "#5C6970",
        "border": "#DCE4E7",
        "surface": "#FFFFFF",
        "code_bg": "#0F1117",
        "code_header": "#181C24",
    },
}

_INLINE_TOKEN_RE = re.compile(
    r"(`[^`]+`|\*\*[^*]+\*\*|==[^=]+==|\[[^\]]+\]\([^)]+\))"
)


def _theme(account_slug: str) -> dict[str, str]:
    return THEMES.get(account_slug, THEMES["x-superplay-future-intelligence"])


def _render_inline(text: str, t: dict[str, str]) -> str:
    """Render inline bold, highlight, code, and links with WeChat-safe spans."""
    parts: list[str] = []
    pos = 0
    for m in _INLINE_TOKEN_RE.finditer(text):
        if m.start() > pos:
            parts.append(f'<span leaf="">{html.escape(text[pos:m.start()])}</span>')
        tok = m.group(0)
        if tok.startswith("`") and tok.endswith("`"):
            inner = html.escape(tok[1:-1])
            parts.append(
                f'<span style="background:{t["accent_soft"]};color:{t["accent"]};'
                f'padding:2px 6px;border-radius:4px;font-family:{MONO_STACK};font-size:14px;">'
                f'<span leaf="">{inner}</span></span>'
            )
        elif tok.startswith("**") and tok.endswith("**"):
            inner = html.escape(tok[2:-2])
            parts.append(
                f'<span style="border-bottom:2px solid {t["accent"]};font-weight:700;color:{t["ink"]};">'
                f'<span leaf="">{inner}</span></span>'
            )
        elif tok.startswith("==") and tok.endswith("=="):
            inner = html.escape(tok[2:-2])
            parts.append(
                f'<span style="background:{t["accent_soft"]};color:{t["ink"]};'
                f'padding:2px 7px;border-radius:3px;font-weight:700;font-size:14px;">'
                f'<span leaf="">{inner}</span></span>'
            )
        elif tok.startswith("["):
            lm = re.match(r"\[([^\]]+)\]\(([^)]+)\)", tok)
            if lm:
                label = html.escape(lm.group(1))
                parts.append(
                    f'<span style="color:{t["accent"]};font-weight:600;">'
                    f'<span leaf="">{label}</span></span>'
                )
        pos = m.end()
    if pos < len(text):
        parts.append(f'<span leaf="">{html.escape(text[pos:])}</span>')
    return "".join(parts) or f'<span leaf="">{html.escape(text)}</span>'


def _render_quote(lines: list[str], t: dict[str, str], *, is_opening: bool = False) -> str:
    joined = " ".join(line.strip() for line in lines if line.strip())
    if is_opening:
        return (
            f'<section style="margin:8px 10px 32px;padding:24px 22px 20px;'
            f'border-top:2px solid {t["accent"]};border-bottom:1px solid {t["border"]};'
            f'background:{t["surface"]};">'
            f'<p style="font-size:11px;color:{t["accent"]};letter-spacing:2px;margin:0 0 12px;font-weight:700;">'
            f'<span leaf="">CORE INSIGHT</span></p>'
            f'<p style="font-size:16px;font-weight:700;color:{t["ink"]};margin:0;line-height:1.7;">'
            f'{_render_inline(joined, t)}</p></section>'
        )
    return (
        f'<section style="border-left:3px solid {t["accent"]};background:{t["surface"]};'
        f'padding:14px 18px;margin:0 10px 24px;border-radius:0 6px 6px 0;">'
        f'<p style="font-size:15px;color:{t["ink"]};margin:0;line-height:1.75;">'
        f'{_render_inline(joined, t)}</p></section>'
    )


def _render_code(lang: str, code_lines: list[str], t: dict[str, str]) -> str:
    lang_label = html.escape(lang.strip() or "text")
    rows: list[str] = []
    for raw in code_lines:
        expanded = raw.replace("\t", "    ")
        leading = len(expanded) - len(expanded.lstrip(" "))
        # Use full-width spaces for indentation so WeChat editor keeps alignment without white-space:pre
        safe_line = ("　" * (leading // 2)) + html.escape(expanded.lstrip(" "))
        if not safe_line:
            safe_line = "<br>"
        rows.append(
            f'<p style="margin:0;font-family:{MONO_STACK};font-size:13px;line-height:1.65;color:#E2E8F0;">'
            f'<span leaf="">{safe_line}</span></p>'
        )
    return (
        f'<section style="margin:0 10px 24px;border-radius:8px;overflow:hidden;'
        f'background:{t["code_bg"]};box-shadow:0 4px 16px -8px rgba(15,23,42,0.45);">'
        f'<section style="display:flex;align-items:center;padding:9px 14px;background:{t["code_header"]};">'
        f'<span style="display:inline-block;width:10px;height:10px;border-radius:50%;background:#FF5F56;margin-right:7px;font-size:0;line-height:0;overflow:hidden;">.</span>'
        f'<span style="display:inline-block;width:10px;height:10px;border-radius:50%;background:#FFBD2E;margin-right:7px;font-size:0;line-height:0;overflow:hidden;">.</span>'
        f'<span style="display:inline-block;width:10px;height:10px;border-radius:50%;background:#27C93F;margin-right:7px;font-size:0;line-height:0;overflow:hidden;">.</span>'
        f'<span style="margin-left:10px;font-size:12px;color:#94A3B8;font-family:{MONO_STACK};letter-spacing:1px;">'
        f'<span leaf="">{lang_label}</span></span></section>'
        f'<section style="padding:12px 14px;">{"".join(rows)}</section></section>'
    )


def _render_image(alt: str, src: str, t: dict[str, str]) -> str:
    caption = ""
    if alt.strip():
        caption = (
            f'<p style="font-size:12px;color:{t["muted"]};text-align:center;margin:8px 10px 24px;">'
            f'<span leaf="">— {html.escape(alt.strip())}</span></p>'
        )
    mb = "8px" if caption else "24px"
    return (
        f'<section style="background:#FFFFFF;border-radius:10px;padding:6px;border:1px solid {t["border"]};'
        f'box-shadow:0 4px 12px -2px rgba(15,23,42,0.06);margin:0 10px {mb};">'
        f'<section style="margin:0;border-radius:6px;overflow:hidden;">'
        f'<span leaf=""><img src="{html.escape(src.strip())}" '
        f'style="max-width:100%;height:auto;display:block;margin:0 auto;"></span>'
        f'</section></section>{caption}'
    )


def _render_table(table_lines: list[str], t: dict[str, str]) -> str:
    rows = []
    for idx, line in enumerate(table_lines):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if idx == 1 and all(set(c) <= set("-: ") for c in cells):
            continue
        rows.append((idx == 0, cells))
    if not rows:
        return ""
    body_html: list[str] = []
    for is_header, cells in rows:
        bg = t["code_bg"] if is_header else "#FFFFFF"
        fg = "#F8FAFC" if is_header else t["body"]
        fw = "700" if is_header else "400"
        cell_html = "".join(
            f'<section style="flex:1;padding:10px 10px;font-size:13px;font-weight:{fw};'
            f'color:{fg};line-height:1.5;border-right:1px solid {t["border"]};">'
            + (_render_inline(c, t) if not is_header else f'<span leaf="">{html.escape(c)}</span>')
            + "</section>"
            for c in cells
        )
        body_html.append(
            f'<section style="display:flex;background:{bg};border-bottom:1px solid {t["border"]};">{cell_html}</section>'
        )
    return (
        f'<section style="margin:0 10px 24px;border:1px solid {t["border"]};'
        f'border-radius:8px;overflow:hidden;">{"".join(body_html)}</section>'
    )


def _render_list(items: list[tuple[str, str]], t: dict[str, str]) -> str:
    blocks: list[str] = []
    for marker, text in items:
        blocks.append(
            f'<section style="display:flex;align-items:flex-start;margin:0 10px 12px;">'
            f'<span style="min-width:22px;font-size:14px;font-weight:700;color:{t["accent"]};'
            f'line-height:1.8;"><span leaf="">{html.escape(marker)}</span></span>'
            f'<p style="flex:1;margin:0;font-size:15px;line-height:1.8;color:{t["body"]};text-align:justify;">'
            f'{_render_inline(text, t)}</p></section>'
        )
    return "".join(blocks)


def render_markdown_to_wechat_html(
    markdown_text: str,
    *,
    account_slug: str = "x-superplay-future-intelligence",
    highlights: list[str] | None = None,
) -> str:
    """Render clean Markdown into WeChat-compatible tech-theme HTML."""
    t = _theme(account_slug)
    lines = markdown_text.replace("\r\n", "\n").splitlines()
    blocks: list[str] = []

    if highlights:
        cards = "".join(
            f'<section style="flex:1;background:{t["surface"]};border-top:2px solid {t["accent"]};'
            f'padding:14px 10px;margin-right:{0 if idx == len(highlights) - 1 else 8}px;">'
            f'<p style="font-size:11px;color:{t["accent"]};font-weight:700;margin:0 0 6px;letter-spacing:1px;">'
            f'<span leaf="">0{idx + 1}</span></p>'
            f'<p style="font-size:13px;font-weight:700;color:{t["ink"]};margin:0;line-height:1.5;">'
            f'<span leaf="">{html.escape(item)}</span></p></section>'
            for idx, item in enumerate(highlights[:3])
        )
        blocks.append(
            f'<section style="padding:0 10px 28px;">'
            f'<p style="font-size:11px;color:{t["muted"]};margin:0 0 12px;letter-spacing:2px;font-weight:600;">'
            f'<span leaf="">本文核心看点</span></p>'
            f'<section style="display:flex;justify-content:space-between;">{cards}</section></section>'
        )

    i = 0
    chapter_no = 0
    seen_first_content = False

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # Skip top-level H1 title (WeChat displays title in article metadata)
        if stripped.startswith("# ") and not stripped.startswith("## "):
            i += 1
            continue

        # Horizontal rule
        if stripped in ("---", "***"):
            blocks.append(
                f'<section style="padding:8px 10px 24px;">'
                f'<section style="height:1px;background:{t["border"]};margin:0;">'
                f'<span leaf=""><br></span></section></section>'
            )
            i += 1
            continue

        # Fenced code block
        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            code_lines: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            blocks.append(_render_code(lang, code_lines, t))
            seen_first_content = True
            i += 1
            continue

        # H2 section header -> numbered tech header
        if stripped.startswith("## "):
            chapter_no += 1
            title_text = stripped[3:].strip()
            mt = "16px" if chapter_no == 1 else "44px"
            num_label = f"{chapter_no:02d}"
            blocks.append(
                f'<section style="margin-top:{mt};margin-bottom:24px;padding:0 10px;">'
                f'<section style="padding-bottom:14px;border-bottom:1px solid {t["border"]};">'
                f'<p style="font-size:12px;font-weight:700;color:{t["accent"]};margin:0 0 6px;letter-spacing:2px;">'
                f'<span leaf="">SECTION {num_label}</span></p>'
                f'<h3 style="font-size:20px;font-weight:800;color:{t["ink"]};margin:0;line-height:1.4;">'
                f'<span leaf="">{html.escape(title_text)}</span></h3></section></section>'
            )
            seen_first_content = True
            i += 1
            continue

        # H3 subsection -> cyan-teal left-bar subheading
        if stripped.startswith("### "):
            sub_text = stripped[4:].strip()
            blocks.append(
                f'<p style="font-size:16px;font-weight:800;color:{t["ink"]};margin:26px 10px 14px;'
                f'padding-left:12px;border-left:3px solid {t["accent"]};line-height:1.45;">'
                f'<span leaf="">{html.escape(sub_text)}</span></p>'
            )
            seen_first_content = True
            i += 1
            continue

        # Blockquote
        if stripped.startswith(">"):
            q_lines: list[str] = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                q_lines.append(lines[i].strip().lstrip(">").strip())
                i += 1
            blocks.append(_render_quote(q_lines, t, is_opening=not seen_first_content))
            seen_first_content = True
            continue

        # Image line ![alt](src)
        img_m = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", stripped)
        if img_m:
            blocks.append(_render_image(img_m.group(1), img_m.group(2), t))
            seen_first_content = True
            i += 1
            continue

        # Markdown table
        if stripped.startswith("|") and i + 1 < len(lines) and "|" in lines[i + 1]:
            tbl_lines: list[str] = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                tbl_lines.append(lines[i])
                i += 1
            blocks.append(_render_table(tbl_lines, t))
            seen_first_content = True
            continue

        # Bullet / numbered list
        if re.match(r"^([-*]|\d+\.)\s+", stripped):
            list_items: list[tuple[str, str]] = []
            while i < len(lines):
                s = lines[i].strip()
                bm = re.match(r"^[-*]\s+(.+)$", s)
                nm = re.match(r"^(\d+\.)\s+(.+)$", s)
                if bm:
                    list_items.append(("▪", bm.group(1)))
                elif nm:
                    list_items.append((nm.group(1), nm.group(2)))
                else:
                    break
                i += 1
            blocks.append(_render_list(list_items, t))
            seen_first_content = True
            continue

        # Paragraph (join consecutive non-empty plain lines)
        para_lines: list[str] = [stripped]
        i += 1
        while i < len(lines):
            nxt = lines[i].strip()
            if (
                not nxt
                or nxt.startswith(("#", ">", "```", "|", "---", "***", "!["))
                or re.match(r"^([-*]|\d+\.)\s+", nxt)
            ):
                break
            para_lines.append(nxt)
            i += 1
        para_text = " ".join(para_lines)
        blocks.append(
            f'<p style="margin:0 10px 20px;font-size:15px;line-height:1.85;'
            f'text-align:justify;color:{t["body"]};letter-spacing:0.3px;">'
            f'{_render_inline(para_text, t)}</p>'
        )
        seen_first_content = True

    footer = (
        f'<section style="margin-top:40px;padding:24px 10px 32px;border-top:1px solid {t["border"]};text-align:center;">'
        f'<p style="font-size:13px;font-weight:700;color:{t["ink"]};letter-spacing:2px;margin:0 0 6px;">'
        f'<span leaf="">{html.escape(t["brand_name"])}</span></p>'
        f'<p style="font-size:12px;color:{t["muted"]};margin:0;">'
        f'<span leaf="">{html.escape(t["slogan"])}</span></p></section>'
    )

    return (
        f'<section style="max-width:677px;margin:0 auto;background:#FFFFFF;font-family:{FONT_STACK};'
        f'color:{t["body"]};line-height:1.8;letter-spacing:0.3px;overflow-x:hidden;">'
        f'{"".join(blocks)}{footer}</section>'
    )
