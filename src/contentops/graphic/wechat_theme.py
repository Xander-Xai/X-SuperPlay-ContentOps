"""Deterministic Markdown-to-WeChat HTML renderer for X-SuperPlay accounts.

Implements GitHub ``doocs/md`` and ``wenyan`` WeChat formatting best practices:
- Inline CSS only on ``<section>`` / ``<p>`` / ``<span>`` (no ``<div>``, no ``<style>``, no ``class``)
- Every text run wrapped in ``<span leaf="">...</span>`` so ``validate_gzh_html.py`` passes
- External Markdown links ``[label](url)`` automatically converted into numbered
  inline citations ``[1]`` plus an end-of-article ``参考资料`` footnote block
- Callout blocks (``> [!TIP]``, ``> [!WARNING]``, ``> [!NOTE]``, ``> [!IMPORTANT]``)
- Mobile-friendly dark Mac code blocks with ``overflow-x:auto`` and full-width indent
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
        "ink": "#1E293B",
        "body": "#334155",
        "muted": "#64748B",
        "border": "#E2E8F0",
        "surface": "#F8FAFC",
        "code_bg": "#0F1117",
        "code_header": "#181C24",
        "warn": "#B45309",
        "warn_bg": "#FFFBEB",
        "tip": "#0F766E",
        "tip_bg": "#F0FDFA",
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
        "border": "#E2E8F0",
        "surface": "#FFFFFF",
        "code_bg": "#0F1117",
        "code_header": "#181C24",
        "warn": "#B45309",
        "warn_bg": "#FFFBEB",
        "tip": "#0284C7",
        "tip_bg": "#F0F9FF",
    },
}

_INLINE_TOKEN_RE = re.compile(
    r"(`[^`]+`|\*\*[^*]+\*\*|==[^=]+==|\[[^\]]+\]\([^)]+\))"
)

_CALLOUT_MAP = {
    "TIP": ("实践建议", "tip", "tip_bg"),
    "NOTE": ("背景说明", "accent", "accent_soft"),
    "IMPORTANT": ("核心结论", "accent", "accent_soft"),
    "WARNING": ("避坑提醒", "warn", "warn_bg"),
}


def _theme(account_slug: str) -> dict[str, str]:
    return THEMES.get(account_slug, THEMES["x-superplay-future-intelligence"])


def _render_inline(
    text: str,
    t: dict[str, str],
    footnotes: list[tuple[str, str]],
) -> str:
    """Render inline bold, highlight, code, and links (collected into footnotes)."""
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
                f'padding:2px 6px;border-radius:4px;font-family:{MONO_STACK};font-size:13.5px;">'
                f'<span leaf="">{inner}</span></span>'
            )
        elif tok.startswith("**") and tok.endswith("**"):
            inner = html.escape(tok[2:-2])
            parts.append(
                f'<span style="font-weight:700;color:{t["ink"]};">'
                f'<span leaf="">{inner}</span></span>'
            )
        elif tok.startswith("==") and tok.endswith("=="):
            inner = html.escape(tok[2:-2])
            parts.append(
                f'<span style="background:{t["accent_soft"]};color:{t["ink"]};'
                f'border-bottom:2px solid {t["accent"]};padding:1px 5px;font-weight:700;">'
                f'<span leaf="">{inner}</span></span>'
            )
        elif tok.startswith("["):
            lm = re.match(r"\[([^\]]+)\]\(([^)]+)\)", tok)
            if lm:
                label, url = lm.group(1).strip(), lm.group(2).strip()
                if url.startswith(("http://", "https://")):
                    idx = next((i + 1 for i, (_, u) in enumerate(footnotes) if u == url), None)
                    if idx is None:
                        footnotes.append((label, url))
                        idx = len(footnotes)
                    parts.append(
                        f'<span style="color:{t["accent"]};font-weight:600;">'
                        f'<span leaf="">{html.escape(label)}[{idx}]</span></span>'
                    )
                else:
                    parts.append(
                        f'<span style="color:{t["accent"]};font-weight:600;">'
                        f'<span leaf="">{html.escape(label)}</span></span>'
                    )
        pos = m.end()
    if pos < len(text):
        parts.append(f'<span leaf="">{html.escape(text[pos:])}</span>')
    return "".join(parts) or f'<span leaf="">{html.escape(text)}</span>'


def _render_quote(
    lines: list[str],
    t: dict[str, str],
    footnotes: list[tuple[str, str]],
    *,
    is_opening: bool = False,
) -> str:
    if lines:
        cm = re.match(r"^\[!(TIP|NOTE|IMPORTANT|WARNING)\]\s*(.*)$", lines[0].strip(), re.IGNORECASE)
        if cm:
            kind = cm.group(1).upper()
            title_label, color_key, bg_key = _CALLOUT_MAP[kind]
            rest = [cm.group(2)] if cm.group(2).strip() else []
            body_text = " ".join([*rest, *(l.strip() for l in lines[1:] if l.strip())])
            return (
                f'<section style="margin:0 12px 24px;padding:16px 18px;border-left:4px solid {t[color_key]};'
                f'background:{t[bg_key]};border-radius:0 8px 8px 0;">'
                f'<p style="font-size:12px;font-weight:700;color:{t[color_key]};letter-spacing:1.5px;margin:0 0 6px;">'
                f'<span leaf="">{title_label}</span></p>'
                f'<p style="font-size:14.5px;color:{t["ink"]};margin:0;line-height:1.75;">'
                f'{_render_inline(body_text, t, footnotes)}</p></section>'
            )

    joined = " ".join(line.strip() for line in lines if line.strip())
    if is_opening:
        return (
            f'<section style="margin:10px 12px 30px;padding:22px 20px;border-top:2px solid {t["accent"]};'
            f'border-bottom:1px solid {t["border"]};background:{t["surface"]};">'
            f'<p style="font-size:15.5px;font-weight:600;color:{t["ink"]};margin:0;line-height:1.8;">'
            f'{_render_inline(joined, t, footnotes)}</p></section>'
        )
    return (
        f'<section style="border-left:3px solid {t["accent"]};background:{t["surface"]};'
        f'padding:14px 18px;margin:0 12px 24px;border-radius:0 6px 6px 0;">'
        f'<p style="font-size:15px;color:{t["ink"]};margin:0;line-height:1.8;">'
        f'{_render_inline(joined, t, footnotes)}</p></section>'
    )


def _render_code(lang: str, code_lines: list[str], t: dict[str, str]) -> str:
    lang_label = html.escape(lang.strip() or "text")
    rows: list[str] = []
    for raw in code_lines:
        expanded = raw.replace("\t", "    ")
        leading = len(expanded) - len(expanded.lstrip(" "))
        safe_line = ("　" * (leading // 2)) + html.escape(expanded.lstrip(" "))
        if not safe_line:
            safe_line = "<br>"
        rows.append(
            f'<p style="margin:0;font-family:{MONO_STACK};font-size:12.5px;line-height:1.65;color:#E2E8F0;white-space:nowrap;">'
            f'<span leaf="">{safe_line}</span></p>'
        )
    return (
        f'<section style="margin:0 12px 24px;border-radius:8px;overflow:hidden;'
        f'background:{t["code_bg"]};box-shadow:0 4px 16px -8px rgba(15,23,42,0.45);">'
        f'<section style="display:flex;align-items:center;padding:8px 14px;background:{t["code_header"]};">'
        f'<span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:#FF5F56;margin-right:6px;font-size:0;line-height:0;overflow:hidden;">.</span>'
        f'<span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:#FFBD2E;margin-right:6px;font-size:0;line-height:0;overflow:hidden;">.</span>'
        f'<span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:#27C93F;margin-right:6px;font-size:0;line-height:0;overflow:hidden;">.</span>'
        f'<span style="margin-left:8px;font-size:11.5px;color:#94A3B8;font-family:{MONO_STACK};letter-spacing:1px;">'
        f'<span leaf="">{lang_label}</span></span></section>'
        f'<section style="padding:12px 14px;overflow-x:auto;">{"".join(rows)}</section></section>'
    )


def _render_image(alt: str, src: str, t: dict[str, str]) -> str:
    caption = ""
    if alt.strip():
        caption = (
            f'<p style="font-size:12px;color:{t["muted"]};text-align:center;margin:8px 12px 24px;">'
            f'<span leaf="">▲ {html.escape(alt.strip())}</span></p>'
        )
    mb = "8px" if caption else "24px"
    return (
        f'<section style="background:#FFFFFF;border-radius:10px;padding:6px;border:1px solid {t["border"]};'
        f'margin:0 12px {mb};">'
        f'<section style="margin:0;border-radius:6px;overflow:hidden;">'
        f'<span leaf=""><img src="{html.escape(src.strip())}" '
        f'style="max-width:100%;height:auto;display:block;margin:0 auto;"></span>'
        f'</section></section>{caption}'
    )


def _render_table(table_lines: list[str], t: dict[str, str], footnotes: list[tuple[str, str]]) -> str:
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
            f'<section style="flex:1;padding:10px;font-size:13px;font-weight:{fw};'
            f'color:{fg};line-height:1.5;border-right:1px solid {t["border"]};">'
            + (_render_inline(c, t, footnotes) if not is_header else f'<span leaf="">{html.escape(c)}</span>')
            + "</section>"
            for c in cells
        )
        body_html.append(
            f'<section style="display:flex;background:{bg};border-bottom:1px solid {t["border"]};">{cell_html}</section>'
        )
    return (
        f'<section style="margin:0 12px 24px;border:1px solid {t["border"]};'
        f'border-radius:8px;overflow:hidden;">{"".join(body_html)}</section>'
    )


def _render_list(items: list[tuple[str, str]], t: dict[str, str], footnotes: list[tuple[str, str]]) -> str:
    blocks: list[str] = []
    for marker, text in items:
        blocks.append(
            f'<section style="display:flex;align-items:flex-start;margin:0 12px 12px;">'
            f'<span style="min-width:22px;font-size:14px;font-weight:700;color:{t["accent"]};'
            f'line-height:1.8;"><span leaf="">{html.escape(marker)}</span></span>'
            f'<p style="flex:1;margin:0;font-size:15px;line-height:1.8;color:{t["body"]};text-align:justify;">'
            f'{_render_inline(text, t, footnotes)}</p></section>'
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
    footnotes: list[tuple[str, str]] = []

    if highlights:
        cards = "".join(
            f'<section style="display:flex;align-items:flex-start;padding:10px 14px;'
            f'background:{t["surface"]};border-left:3px solid {t["accent"]};'
            f'margin-bottom:{0 if idx == len(highlights) - 1 else 8}px;border-radius:0 6px 6px 0;">'
            f'<span style="min-width:26px;font-size:12px;color:{t["accent"]};font-weight:800;line-height:1.6;">'
            f'<span leaf="">0{idx + 1}</span></span>'
            f'<p style="flex:1;font-size:14px;font-weight:700;color:{t["ink"]};margin:0;line-height:1.55;">'
            f'<span leaf="">{html.escape(item)}</span></p></section>'
            for idx, item in enumerate(highlights[:3])
        )
        blocks.append(
            f'<section style="padding:0 12px 26px;">'
            f'<p style="font-size:11.5px;color:{t["muted"]};margin:0 0 10px;letter-spacing:2px;font-weight:700;">'
            f'<span leaf="">本文核心看点</span></p>'
            f'<section>{cards}</section></section>'
        )

    i = 0
    chapter_no = 0
    seen_first_content = False

    while i < len(lines):
        stripped = lines[i].strip()
        if not stripped:
            i += 1
            continue
        if stripped.startswith("# ") and not stripped.startswith("## "):
            i += 1
            continue
        if stripped in ("---", "***"):
            blocks.append(
                f'<section style="padding:6px 12px 22px;">'
                f'<section style="height:1px;background:{t["border"]};margin:0;">'
                f'<span leaf=""><br></span></section></section>'
            )
            i += 1
            continue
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
        if stripped.startswith("## "):
            chapter_no += 1
            title_text = re.sub(r"^\d+[\s.、:：]+", "", stripped[3:].strip())
            mt = "14px" if chapter_no == 1 else "40px"
            blocks.append(
                f'<section style="margin-top:{mt};margin-bottom:22px;padding:0 12px;">'
                f'<section style="padding-bottom:12px;border-bottom:1px solid {t["border"]};">'
                f'<p style="font-size:11.5px;font-weight:700;color:{t["accent"]};margin:0 0 5px;letter-spacing:2px;">'
                f'<span leaf="">SECTION {chapter_no:02d}</span></p>'
                f'<h3 style="font-size:19px;font-weight:800;color:{t["ink"]};margin:0;line-height:1.4;">'
                f'<span leaf="">{html.escape(title_text)}</span></h3></section></section>'
            )
            seen_first_content = True
            i += 1
            continue
        if stripped.startswith("### "):
            sub_text = stripped[4:].strip()
            blocks.append(
                f'<p style="font-size:16px;font-weight:800;color:{t["ink"]};margin:24px 12px 12px;'
                f'padding-left:10px;border-left:3px solid {t["accent"]};line-height:1.45;">'
                f'<span leaf="">{html.escape(sub_text)}</span></p>'
            )
            seen_first_content = True
            i += 1
            continue
        if stripped.startswith(">"):
            q_lines: list[str] = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                q_lines.append(lines[i].strip().lstrip(">").strip())
                i += 1
            blocks.append(_render_quote(q_lines, t, footnotes, is_opening=not seen_first_content))
            seen_first_content = True
            continue
        img_m = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", stripped)
        if img_m:
            blocks.append(_render_image(img_m.group(1), img_m.group(2), t))
            seen_first_content = True
            i += 1
            continue
        if stripped.startswith("|") and i + 1 < len(lines) and "|" in lines[i + 1]:
            tbl_lines: list[str] = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                tbl_lines.append(lines[i])
                i += 1
            blocks.append(_render_table(tbl_lines, t, footnotes))
            seen_first_content = True
            continue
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
            blocks.append(_render_list(list_items, t, footnotes))
            seen_first_content = True
            continue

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
            f'<p style="margin:0 12px 18px;font-size:15px;line-height:1.85;'
            f'text-align:justify;color:{t["body"]};letter-spacing:0.3px;">'
            f'{_render_inline(para_text, t, footnotes)}</p>'
        )
        seen_first_content = True

    footnote_html = ""
    if footnotes:
        fn_rows = "".join(
            f'<p style="font-size:12px;color:{t["muted"]};margin:0 0 6px;line-height:1.6;word-break:break-all;">'
            f'<span leaf="">[{idx}] {html.escape(label)}: {html.escape(url)}</span></p>'
            for idx, (label, url) in enumerate(footnotes, start=1)
        )
        footnote_html = (
            f'<section style="margin:32px 12px 0;padding:16px 16px 12px;background:{t["surface"]};'
            f'border-top:1px solid {t["border"]};border-radius:6px;">'
            f'<p style="font-size:12px;font-weight:700;color:{t["ink"]};margin:0 0 10px;letter-spacing:1px;">'
            f'<span leaf="">参考资料</span></p>{fn_rows}</section>'
        )

    footer = (
        f'<section style="margin-top:36px;padding:24px 12px 32px;border-top:1px solid {t["border"]};text-align:center;">'
        f'<p style="font-size:13px;font-weight:700;color:{t["ink"]};letter-spacing:2px;margin:0 0 6px;">'
        f'<span leaf="">{html.escape(t["brand_name"])}</span></p>'
        f'<p style="font-size:12px;color:{t["muted"]};margin:0;">'
        f'<span leaf="">{html.escape(t["slogan"])}</span></p></section>'
    )

    return (
        f'<section style="max-width:677px;margin:0 auto;background:#FFFFFF;font-family:{FONT_STACK};'
        f'color:{t["body"]};line-height:1.8;letter-spacing:0.3px;overflow-x:hidden;">'
        f'{"".join(blocks)}{footnote_html}{footer}</section>'
    )


def render_wechat_cover_html(
    *,
    title: str,
    kicker: str = "AI ENGINEERING · NO.01",
    subtitle: str = "",
    account_slug: str = "x-superplay-future-intelligence",
    art_uri: str = "",
) -> str:
    """Render an Editorial x Swiss 1800x766 (2.35:1) WeChat cover with a 1:1 (766x766) safe zone.

    Uses warm editorial paper (#F5F4F0), crisp Swiss grid rules, a short
    conflict hook (never repeating the full article title), and optional
    multiply-blended X-SuperPlay hand-drawn ink art inside the 1:1 safe zone.
    """
    t = _theme(account_slug)
    safe_kicker = html.escape(kicker.strip() or "AI ENGINEERING · NO.01")
    raw_title = title.strip()
    if "\n" in raw_title:
        lines_html = "<br>".join(html.escape(part.strip()) for part in raw_title.splitlines() if part.strip())
    elif "：" in raw_title:
        head, tail = raw_title.split("：", 1)
        lines_html = f"{html.escape(head)}<br>{html.escape(tail)}"
    elif len(raw_title) > 7:
        mid = len(raw_title) // 2
        lines_html = f"{html.escape(raw_title[:mid])}<br>{html.escape(raw_title[mid:])}"
    else:
        lines_html = html.escape(raw_title)

    sub_html = (
        f'<div style="margin-top:20px;font-size:21px;color:#52525B;line-height:1.5;font-weight:500;">'
        f'{html.escape(subtitle.strip())}</div>'
        if subtitle.strip()
        else ""
    )

    art_html = (
        f'<img src="{html.escape(art_uri)}" '
        f'style="position:absolute;right:8px;bottom:4px;width:360px;height:auto;'
        f'mix-blend-mode:multiply;opacity:0.94;pointer-events:none;">'
        if art_uri
        else ""
    )

    return f"""<!doctype html>
<html>
<head><meta charset="utf-8"></head>
<body style="margin:0;width:1800px;height:766px;background:#F5F4F0;font-family:{FONT_STACK};overflow:hidden;position:relative;color:#18181B;">
  <!-- Subtle Swiss editorial paper grid -->
  <div style="position:absolute;inset:0;background-image:linear-gradient(#E8E6DF 1px,transparent 1px),linear-gradient(90deg,#E8E6DF 1px,transparent 1px);background-size:64px 64px;"></div>

  <!-- Left & right editorial wings outside the 766x766 center safe zone -->
  <div style="position:absolute;left:72px;top:72px;bottom:72px;width:360px;border-top:1px solid #D4D0C5;border-bottom:1px solid #D4D0C5;padding:24px 0;display:flex;flex-direction:column;justify-content:space-between;">
    <div style="font-family:{MONO_STACK};font-size:13px;color:#8C887D;letter-spacing:2px;">EDITORIAL<br>EDITION</div>
    <div style="font-family:{MONO_STACK};font-size:13px;color:#8C887D;letter-spacing:2px;">2.35 : 1 FEED<br>1 : 1 SAFE ZONE</div>
  </div>
  <div style="position:absolute;right:72px;top:72px;bottom:72px;width:360px;border-top:1px solid #D4D0C5;border-bottom:1px solid #D4D0C5;padding:24px 0;display:flex;flex-direction:column;justify-content:space-between;align-items:flex-end;text-align:right;">
    <div style="font-family:{MONO_STACK};font-size:13px;color:#8C887D;letter-spacing:2px;">ONE SOURCE<br>MULTI-PLATFORM</div>
    <div style="font-family:{MONO_STACK};font-size:13px;color:#8C887D;letter-spacing:2px;">BUILD<br>DELIVERABLE</div>
  </div>

  <!-- Strict 1:1 center safe zone (766x766) -->
  <div style="position:absolute;left:517px;top:0;width:766px;height:766px;padding:64px 56px;box-sizing:border-box;display:flex;flex-direction:column;justify-content:space-between;background:rgba(245,244,240,0.85);border-left:1px solid #E2DFD7;border-right:1px solid #E2DFD7;">
    <div>
      <div style="display:flex;justify-content:space-between;align-items:center;padding-bottom:18px;border-bottom:2.5px solid #18181B;">
        <span style="font-size:18px;font-weight:800;letter-spacing:1.5px;color:#18181B;">{html.escape(t["brand_name"])}</span>
        <span style="font-family:{MONO_STACK};font-size:14px;font-weight:700;letter-spacing:1.5px;color:{t["accent"]};">{safe_kicker}</span>
      </div>
      <div style="margin-top:44px;font-size:66px;font-weight:900;color:#18181B;line-height:1.18;letter-spacing:-0.5px;">
        {lines_html}
      </div>
      <div style="width:72px;height:6px;background:{t["accent"]};margin-top:26px;"></div>
      {sub_html}
    </div>

    <div style="position:relative;height:210px;">
      <div style="position:absolute;left:0;bottom:24px;font-family:{MONO_STACK};font-size:14px;color:#71717A;letter-spacing:1.5px;line-height:1.7;">
        NO PROMPT-ONLY CHAOS<br>
        GATED CONTENTOPS
      </div>
      {art_html}
    </div>
  </div>
</body>
</html>"""
