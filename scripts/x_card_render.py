#!/usr/bin/env python3
"""Deterministic Swiss-Editorial 1600x900 X card renderer (zero imagegen quota).

Inspired by ``op7418/guizang-social-card-skill`` and ``nexu-io/html-anything``:
renders crisp, agency-grade 1600x900 PNG cards via HTML/CSS + Playwright instead
of wasting LLM image-generation quota on text-heavy box slides.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional


def _ensure_playwright_browsers_path() -> None:
    if not os.environ.get("PLAYWRIGHT_BROWSERS_PATH"):
        candidate = Path.home() / "AppData" / "Local" / "ms-playwright"
        if candidate.is_dir():
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(candidate)


def render_card_html(spec: Dict[str, Any]) -> str:
    kicker = str(spec.get("kicker") or "X超玩 · 1024")
    tag = str(spec.get("tag") or "OBSERVATION")
    headline = str(spec.get("headline") or "")
    lead = str(spec.get("lead") or "")
    items: List[Dict[str, str]] = spec.get("items") or []
    footer_left = str(spec.get("footer_left") or "@I_am_oil_oil 访谈观察")
    footer_right = str(spec.get("footer_right") or "x-superplay-1024")
    theme = str(spec.get("theme") or "obsidian")

    if theme == "paper":
        bg = "#F6F5F1"
        surface = "#FFFFFF"
        ink = "#141619"
        muted = "#5F6672"
        border = "rgba(20, 22, 25, 0.10)"
        accent = "#0EA5E9"
        glow = "rgba(14, 165, 233, 0.06)"
    else:
        bg = "#0B0E14"
        surface = "rgba(255, 255, 255, 0.025)"
        ink = "#F4F6FA"
        muted = "#8B95A7"
        border = "rgba(255, 255, 255, 0.09)"
        accent = "#38BDF8"
        glow = "rgba(56, 189, 248, 0.09)"

    cards_html = []
    for idx, item in enumerate(items[:3], start=1):
        title = html.escape(str(item.get("title") or ""))
        desc = html.escape(str(item.get("desc") or ""))
        num = f"0{idx}"
        cards_html.append(
            f'<div class="point-row">'
            f'<div class="point-num">{num}</div>'
            f'<div class="point-body">'
            f'<div class="point-title">{title}</div>'
            f'<div class="point-desc">{desc}</div>'
            f"</div>"
            f"</div>"
        )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 1600px; height: 900px; overflow: hidden;
    background: {bg};
    color: {ink};
    font-family: "Microsoft YaHei UI", "PingFang SC", "Noto Sans CJK SC", "Segoe UI", sans-serif;
    -webkit-font-smoothing: antialiased;
  }}
  .canvas {{
    position: relative;
    width: 1600px; height: 900px;
    padding: 72px 88px 60px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    background:
      radial-gradient(900px 520px at 85% 12%, {glow}, transparent 70%),
      radial-gradient(700px 440px at 12% 92%, {glow}, transparent 70%),
      {bg};
  }}
  .topbar {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding-bottom: 24px;
    border-bottom: 1px solid {border};
  }}
  .kicker {{
    display: flex; align-items: center; gap: 14px;
    font-size: 22px; font-weight: 500; letter-spacing: 0.04em; color: {muted};
  }}
  .dot {{
    width: 10px; height: 10px; border-radius: 50%; background: {accent};
  }}
  .tag {{
    font-family: "JetBrains Mono", "Consolas", monospace;
    font-size: 16px; letter-spacing: 0.14em; color: {accent};
    padding: 7px 16px; border-radius: 999px;
    border: 1px solid {border}; background: {surface};
  }}
  .main {{
    display: grid;
    grid-template-columns: 1.08fr 0.92fr;
    gap: 72px;
    align-items: center;
    flex: 1;
    padding: 28px 0;
  }}
  .left {{
    display: flex; flex-direction: column; gap: 28px;
  }}
  h1 {{
    font-size: 62px;
    line-height: 1.18;
    font-weight: 600;
    letter-spacing: -0.02em;
    color: {ink};
  }}
  .lead {{
    font-size: 26px;
    line-height: 1.55;
    color: {muted};
    font-weight: 400;
    max-width: 680px;
  }}
  .right {{
    display: flex;
    flex-direction: column;
    gap: 20px;
  }}
  .point-row {{
    display: flex;
    align-items: flex-start;
    gap: 22px;
    padding: 24px 28px;
    border-radius: 18px;
    background: {surface};
    border: 1px solid {border};
  }}
  .point-num {{
    font-family: "JetBrains Mono", "Consolas", monospace;
    font-size: 20px;
    font-weight: 600;
    color: {accent};
    padding-top: 3px;
    flex-shrink: 0;
  }}
  .point-title {{
    font-size: 25px;
    font-weight: 600;
    color: {ink};
    margin-bottom: 6px;
    line-height: 1.3;
  }}
  .point-desc {{
    font-size: 19px;
    line-height: 1.5;
    color: {muted};
  }}
  .footer {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding-top: 20px;
    border-top: 1px solid {border};
    font-family: "JetBrains Mono", "Consolas", "Microsoft YaHei UI", sans-serif;
    font-size: 18px;
    color: {muted};
  }}
</style>
</head>
<body>
  <div class="canvas">
    <div class="topbar">
      <div class="kicker"><span class="dot"></span><span>{html.escape(kicker)}</span></div>
      <div class="tag">{html.escape(tag)}</div>
    </div>
    <div class="main">
      <div class="left">
        <h1>{html.escape(headline)}</h1>
        <div class="lead">{html.escape(lead)}</div>
      </div>
      <div class="right">
        {''.join(cards_html)}
      </div>
    </div>
    <div class="footer">
      <span>{html.escape(footer_left)}</span>
      <span>{html.escape(footer_right)}</span>
    </div>
  </div>
</body>
</html>
"""


def render_png(spec: Dict[str, Any], out_path: Path) -> Path:
    _ensure_playwright_browsers_path()
    from playwright.sync_api import sync_playwright  # type: ignore

    out_path = Path(out_path).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    html_str = render_card_html(spec)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1600, "height": 900}, device_scale_factor=1)
        page.set_content(html_str, wait_until="load")
        page.screenshot(path=str(out_path), type="png")
        browser.close()
    return out_path


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--spec", required=True, help="JSON file describing the card")
    parser.add_argument("--out", required=True, help="Output 1600x900 PNG path")
    args = parser.parse_args(argv)

    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    saved = render_png(spec, Path(args.out))
    print(json.dumps({"schema": "contentops.x-card-render/v1", "ok": True, "out": str(saved), "dimensions": [1600, 900]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
