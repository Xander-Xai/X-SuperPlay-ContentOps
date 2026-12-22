"""Unified Juejin (掘金) editorial delivery module for X-SuperPlay.

Reuses ``platform_audit``, ``graphic_specs``, and the persistent browser
profile under ``.runtime/wechatsync-browser`` to run a deterministic,
fail-closed pipeline:

  brief.json + article.md -> audit & de-AI lint -> 16:9 cover + preview
  -> Playwright draft push (images -> CDN, title, body, category, tags,
     cover, digest) -> reload/API readback verification -> receipt.

Never clicks "确定并发布"; always stops at a verified platform draft.
"""

from __future__ import annotations

from contentops.graphic.wechat_theme import THEMES

import base64
import html
import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from contentops.platforms import graphic_specs, platform_audit

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_PROFILE_DIR = ROOT / ".runtime" / "wechatsync-browser"

JUEJIN_CATEGORIES = (
    "AI 编程",
    "后端",
    "前端",
    "客户端",
    "人工智能",
    "开发工具",
    "代码人生",
    "阅读",
)

JUEJIN_EXTRA_AI_CLICHES: tuple[str, ...] = (
    "不可否认的是",
    "在当今这个快速发展的时代",
    "全链路闭环",
)
AI_CLICHE_PATTERNS: tuple[str, ...] = platform_audit.compose_ai_cliches(JUEJIN_EXTRA_AI_CLICHES)

_MD_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_DRAFT_ID_RE = re.compile(r"/editor/drafts/(\d+)")


@dataclass
class JuejinValidation:
    ok: bool
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    audit: dict[str, Any] = field(default_factory=dict)
    inline_images: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "blockers": self.blockers,
            "warnings": self.warnings,
            "audit": self.audit,
            "inline_images": self.inline_images,
        }


def ensure_playwright_browsers_path() -> str | None:
    """Resolve a Playwright browser cache containing chromium-1223/headless shell."""
    candidates = [
        Path.home() / "AppData" / "Local" / "ms-playwright",
        Path("D:/Caches/playwright"),
    ]
    existing = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if existing:
        p = Path(existing)
        if p.is_dir() and any(p.glob("chromium_headless_shell-1223*")):
            return existing
    for candidate in candidates:
        if candidate.is_dir() and any(candidate.glob("chromium_headless_shell-1223*")):
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(candidate)
            return str(candidate)
    for candidate in candidates:
        if candidate.is_dir() and any(candidate.glob("chromium-*")):
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(candidate)
            return str(candidate)
    return existing


def extract_local_markdown_images(md_text: str) -> list[str]:
    """Return distinct local image references from Markdown ``![alt](path)``."""
    stripped = re.sub(r"^```[^\n]*\n[\s\S]*?^```\s*$", "", md_text or "", flags=re.MULTILINE)
    stripped = re.sub(r"`[^`\n]+`", "", stripped)
    refs: list[str] = []
    for _alt, target in _MD_IMAGE_RE.findall(stripped):
        if target.startswith(("http://", "https://", "data:")):
            continue
        if target not in refs:
            refs.append(target)
    return refs


def find_ai_cliches(text: str) -> list[str]:
    """Detect high-frequency AI template phrases in Chinese technical prose."""
    return platform_audit.find_ai_cliches(text, AI_CLICHE_PATTERNS)


def validate_juejin_package(
    *,
    title: str,
    body: str,
    category: str,
    tags: list[str],
    digest: str,
    project_dir: Path,
    min_body_chars: int = 800,
) -> JuejinValidation:
    """Run deterministic offline gates for a Juejin article package."""
    rules = graphic_specs.rules("juejin")
    audit_res = platform_audit.audit("juejin", title, body, rules=rules)
    blockers: list[str] = []
    warnings: list[str] = list(audit_res.get("warnings") or [])

    if not title.strip():
        blockers.append("TITLE_MISSING")
    elif len(title.strip()) > int(rules.get("title_max_hard") or 100):
        blockers.append(f"TITLE_OVER_HARD:{len(title.strip())}")
    elif len(title.strip()) > int(rules.get("title_max_soft") or 50):
        warnings.append(f"TITLE_OVER_SOFT:{len(title.strip())}")

    body_stripped = body.strip()
    if len(body_stripped) < min_body_chars:
        blockers.append(f"BODY_TOO_SHORT:{len(body_stripped)}<{min_body_chars}")
    elif len(body_stripped) > int(rules.get("body_max_hard") or 100000):
        blockers.append(f"BODY_OVER_HARD:{len(body_stripped)}")

    if category not in JUEJIN_CATEGORIES:
        blockers.append(f"INVALID_CATEGORY:{category!r}")

    clean_tags = [t.strip() for t in tags if str(t).strip()]
    if not clean_tags:
        blockers.append("TAGS_REQUIRED")
    elif len(clean_tags) > 5:
        blockers.append(f"TOO_MANY_TAGS:{len(clean_tags)}>5")

    digest_clean = digest.strip()
    summary_max = int(rules.get("summary_max") or 100)
    if not digest_clean:
        blockers.append("DIGEST_REQUIRED")
    elif len(digest_clean) > summary_max:
        blockers.append(f"DIGEST_OVER_LIMIT:{len(digest_clean)}>{summary_max}")

    bare_fences = platform_audit.unlabelled_code_fences(body)
    if bare_fences:
        blockers.append(f"CODE_FENCE_WITHOUT_LANGUAGE:{bare_fences}")

    cliches = find_ai_cliches(body)
    if cliches:
        blockers.append("AI_CLICHES_DETECTED:" + ",".join(cliches))

    inline_refs = extract_local_markdown_images(body)
    missing_imgs: list[str] = []
    for ref in inline_refs:
        img_path = Path(ref) if Path(ref).is_absolute() else (project_dir / ref)
        if not img_path.is_file():
            missing_imgs.append(ref)
    if missing_imgs:
        blockers.append("MISSING_INLINE_IMAGES:" + ",".join(missing_imgs))

    return JuejinValidation(
        ok=len(blockers) == 0,
        blockers=blockers,
        warnings=warnings,
        audit=audit_res,
        inline_images=inline_refs,
    )


def render_juejin_cover_html(
    *,
    title: str,
    account_slug: str = "x-superplay-1024",
    kicker: str = "",
    subtitle: str = "",
    art_uri: str = "",
) -> str:
    """Render a 1600x900 (16:9) Swiss-editorial cover for Juejin."""
    theme = THEMES.get(account_slug, THEMES["x-superplay-1024"])
    kicker = kicker or theme["brand_name"] + " · 工程实测"
    bg_art = ""
    if art_uri:
        bg_art = (
            f'<img src="{art_uri}" alt="" '
            'style="position:absolute;right:48px;bottom:48px;width:460px;height:258px;'
            'object-fit:cover;border-radius:12px;border:1px solid rgba(56,189,248,0.28);'
            'box-shadow:0 20px 50px rgba(0,0,0,0.45);"/>'
        )
    sub_block = (
        f'<div style="margin-top:24px;font-size:28px;line-height:1.45;color:#94A3B8;max-width:920px;">'
        f"{html.escape(subtitle)}</div>"
        if subtitle
        else ""
    )
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 1600px; height: 900px; overflow: hidden;
    background: #0F1117; color: #F8FAFC;
    font-family: "PingFang SC", "Microsoft YaHei", "Noto Sans SC", system-ui, sans-serif;
    position: relative;
  }}
  .grid {{
    position: absolute; inset: 0;
    background-image:
      linear-gradient(to right, rgba(56,189,248,0.06) 1px, transparent 1px),
      linear-gradient(to bottom, rgba(56,189,248,0.06) 1px, transparent 1px);
    background-size: 64px 64px;
  }}
  .wrap {{
    position: relative; z-index: 2;
    padding: 88px 96px; height: 100%;
    display: flex; flex-direction: column; justify-content: space-between;
  }}
  .kicker {{
    display: inline-flex; align-items: center; gap: 12px;
    font-size: 24px; font-weight: 600; letter-spacing: 0.08em;
    color: {theme["accent"]};
  }}
  .dot {{ width: 12px; height: 12px; border-radius: 999px; background: {theme["accent"]}; }}
  .title {{
    margin-top: 32px;
    font-size: 72px; font-weight: 800; line-height: 1.18;
    letter-spacing: -0.02em; color: #FFFFFF; max-width: 1020px;
  }}
  .footer {{
    display: flex; align-items: center; gap: 20px;
    font-size: 22px; color: #64748B;
  }}
  .bar {{ width: 48px; height: 4px; background: {theme["accent"]}; border-radius: 2px; }}
</style>
</head>
<body>
  <div class="grid"></div>
  {bg_art}
  <div class="wrap">
    <div>
      <div class="kicker"><span class="dot"></span><span>{html.escape(kicker)}</span></div>
      <div class="title">{html.escape(title)}</div>
      {sub_block}
    </div>
    <div class="footer">
      <span class="bar"></span>
      <span>{theme["brand_name"]} · {theme["slogan"]}</span>
    </div>
  </div>
</body>
</html>"""


def render_juejin_cover_png(
    *,
    out_path: Path,
    title: str,
    account_slug: str = "x-superplay-1024",
    kicker: str = "",
    subtitle: str = "",
    art_path: Path | None = None,
) -> Path:
    """Render the 1600x900 Juejin cover PNG using Playwright."""
    ensure_playwright_browsers_path()
    from playwright.sync_api import sync_playwright

    art_uri = ""
    if art_path and art_path.is_file():
        art_uri = "data:image/png;base64," + base64.b64encode(art_path.read_bytes()).decode("ascii")
    cover_html = render_juejin_cover_html(
        account_slug=account_slug,
        title=title,
        kicker=kicker,
        subtitle=subtitle,
        art_uri=art_uri,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1600, "height": 900}, device_scale_factor=1)
        page.set_content(cover_html)
        page.screenshot(path=str(out_path))
        browser.close()
    return out_path


def _render_inline_md(text: str) -> str:
    """Escape HTML and render basic inline Markdown (**bold** and `code`)."""
    escaped = html.escape(text)
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    return escaped


def render_juejin_preview_html(
    *,
    title: str,
    body_md: str,
    category: str,
    tags: list[str],
    digest: str,
    cover_path: Path | None,
    project_dir: Path,
) -> str:
    """Render a local Juejin-style HTML preview for visual layout verification."""
    body_lines: list[str] = []
    in_code = False
    code_lang = ""
    code_buf: list[str] = []
    for raw_line in body_md.splitlines():
        if raw_line.startswith("```"):
            if not in_code:
                in_code = True
                code_lang = raw_line[3:].strip() or "text"
                code_buf = []
            else:
                in_code = False
                escaped_code = html.escape("\n".join(code_buf))
                body_lines.append(
                    f'<pre><div class="code-lang">{html.escape(code_lang)}</div>'
                    f"<code>{escaped_code}</code></pre>"
                )
            continue
        if in_code:
            code_buf.append(raw_line)
            continue
        m_img = _MD_IMAGE_RE.fullmatch(raw_line.strip())
        if m_img:
            alt, ref = m_img.group(1), m_img.group(2)
            src = ref
            if not ref.startswith(("http://", "https://", "data:")):
                img_file = Path(ref) if Path(ref).is_absolute() else (project_dir / ref)
                if img_file.is_file():
                    src = "data:image/png;base64," + base64.b64encode(img_file.read_bytes()).decode("ascii")
            body_lines.append(
                f'<figure><img src="{src}" alt="{html.escape(alt)}"/><figcaption>{html.escape(alt)}</figcaption></figure>'
            )
            continue
        if raw_line.startswith("### "):
            body_lines.append(f"<h3>{_render_inline_md(raw_line[4:])}</h3>")
        elif raw_line.startswith("## "):
            body_lines.append(f"<h2>{_render_inline_md(raw_line[3:])}</h2>")
        elif raw_line.startswith("# "):
            body_lines.append(f"<h1>{_render_inline_md(raw_line[2:])}</h1>")
        elif raw_line.startswith("> "):
            body_lines.append(f"<blockquote>{_render_inline_md(raw_line[2:])}</blockquote>")
        elif raw_line.startswith(("- ", "* ")):
            body_lines.append(f"<li>{_render_inline_md(raw_line[2:])}</li>")
        elif raw_line.strip():
            body_lines.append(f"<p>{_render_inline_md(raw_line)}</p>")

    cover_html = ""
    if cover_path and cover_path.is_file():
        c_uri = "data:image/png;base64," + base64.b64encode(cover_path.read_bytes()).decode("ascii")
        cover_html = f'<img class="cover" src="{c_uri}" alt="cover"/>'

    tags_html = "".join(f'<span class="tag">{html.escape(t)}</span>' for t in tags)
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<title>{html.escape(title)} - 掘金预览</title>
<style>
  body {{ background: #F4F5F5; color: #252933; font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", sans-serif; margin: 0; padding: 32px 16px; }}
  .article {{ max-width: 820px; margin: 0 auto; background: #FFF; border-radius: 8px; padding: 36px 40px; box-shadow: 0 2px 12px rgba(0,0,0,0.06); }}
  .cover {{ width: 100%; border-radius: 6px; margin-bottom: 24px; }}
  h1.title {{ font-size: 32px; line-height: 1.35; margin: 0 0 14px; color: #1D2129; }}
  .meta {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 18px; font-size: 13px; }}
  .cat {{ background: #E8F3FF; color: #1E80FF; padding: 3px 10px; border-radius: 4px; font-weight: 600; }}
  .tag {{ background: #F2F3F5; color: #4E5969; padding: 3px 10px; border-radius: 4px; }}
  .digest {{ background: #F7F8FA; border-left: 4px solid #1E80FF; padding: 12px 16px; margin-bottom: 24px; color: #4E5969; font-size: 14px; line-height: 1.6; }}
  h2 {{ font-size: 22px; margin: 28px 0 12px; padding-bottom: 6px; border-bottom: 1px solid #E5E6EB; }}
  h3 {{ font-size: 18px; margin: 20px 0 10px; }}
  p, li {{ font-size: 16px; line-height: 1.8; margin: 10px 0; }}
  blockquote {{ margin: 14px 0; padding: 10px 16px; background: #F7F8FA; border-left: 4px solid #C9CDD4; color: #4E5969; }}
  pre {{ background: #F6F8FA; border: 1px solid #E5E6EB; border-radius: 6px; padding: 14px 16px; overflow-x: auto; font-size: 13.5px; line-height: 1.55; }}
  .code-lang {{ font-size: 11px; color: #86909C; text-transform: uppercase; margin-bottom: 6px; }}
  figure {{ margin: 22px 0; text-align: center; }}
  figure img {{ max-width: 100%; border-radius: 6px; border: 1px solid #E5E6EB; }}
  figcaption {{ font-size: 13px; color: #86909C; margin-top: 6px; }}
</style>
</head>
<body>
  <article class="article">
    {cover_html}
    <h1 class="title">{html.escape(title)}</h1>
    <div class="meta">
      <span class="cat">{html.escape(category)}</span>
      {tags_html}
    </div>
    <div class="digest">{html.escape(digest)}</div>
    {"".join(body_lines)}
  </article>
</body>
</html>"""


def probe_juejin_login(profile_dir: Path = DEFAULT_PROFILE_DIR) -> dict[str, Any]:
    """Check whether the persistent Playwright profile has an active Juejin login."""
    ensure_playwright_browsers_path()
    from playwright.sync_api import sync_playwright

    if not profile_dir.is_dir():
        return {"ok": False, "reason": f"PROFILE_DIR_MISSING:{profile_dir}"}

    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            str(profile_dir),
            headless=True,
            viewport={"width": 1440, "height": 900},
        )
        try:
            page = ctx.new_page()
            page.goto("https://juejin.cn/", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(1200)
            page.goto("https://juejin.cn/editor/drafts/new", wait_until="networkidle", timeout=30000)
            page.wait_for_timeout(1500)
            user_resp = page.evaluate(
                """async () => {
                    const r = await fetch('https://api.juejin.cn/user_api/v1/user/get', {credentials: 'include'});
                    return await r.json();
                }"""
            )
            data = (user_resp or {}).get("data") or {}
            has_cm = bool(page.evaluate("() => Boolean(document.querySelector('.CodeMirror'))"))
            ok = bool(data.get("user_id")) and has_cm and "/editor/drafts/" in page.url
            return {
                "ok": ok,
                "user_id": data.get("user_id"),
                "user_name": data.get("user_name"),
                "editor_url": page.url,
                "has_codemirror": has_cm,
            }
        finally:
            ctx.close()


def _upload_editor_inline_image(page, img_path: Path) -> str:
    """Upload a local image via ByteMD's '图片' toolbar icon and return CDN URL."""
    before_val = page.evaluate(
        "() => { const cm = document.querySelector('.CodeMirror'); return cm && cm.CodeMirror ? cm.CodeMirror.getValue() : ''; }"
    )
    icons = page.locator(".bytemd-toolbar-icon")
    image_icon = icons.nth(5)
    # Verify dynamically in case toolbar order shifts
    for idx in range(min(icons.count(), 12)):
        icons.nth(idx).hover()
        page.wait_for_timeout(150)
        tip = page.evaluate(
            "() => [...document.querySelectorAll('.tippy-content')].map(e => e.innerText.trim()).join('|')"
        )
        if "图片" in tip:
            image_icon = icons.nth(idx)
            break

    with page.expect_file_chooser(timeout=10000) as fc_info:
        image_icon.click()
    fc_info.value.set_files(str(img_path))

    for _ in range(30):
        page.wait_for_timeout(600)
        after_val = page.evaluate(
            "() => { const cm = document.querySelector('.CodeMirror'); return cm && cm.CodeMirror ? cm.CodeMirror.getValue() : ''; }"
        )
        if after_val != before_val:
            urls = re.findall(r"https?://[^\s)\"'>]+", after_val)
            for url in reversed(urls):
                if url not in before_val and ("byteimg.com" in url or "juejin" in url):
                    return url
    raise RuntimeError(f"JUEJIN_INLINE_IMAGE_UPLOAD_TIMEOUT:{img_path.name}")


def push_juejin_draft(
    *,
    title: str,
    body_md: str,
    category: str,
    tags: list[str],
    digest: str,
    cover_path: Path,
    project_dir: Path,
    profile_dir: Path = DEFAULT_PROFILE_DIR,
    readback_screenshot: Path | None = None,
) -> dict[str, Any]:
    """Push a complete article draft to Juejin and verify via readback.

    Never clicks the final publish confirmation button ("确定并发布").
    """
    ensure_playwright_browsers_path()
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            str(profile_dir),
            headless=True,
            viewport={"width": 1440, "height": 900},
        )
        try:
            page = ctx.new_page()
            page.goto("https://juejin.cn/", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(1200)
            page.goto("https://juejin.cn/editor/drafts/new", wait_until="networkidle", timeout=30000)
            page.wait_for_timeout(1500)
            if "/editor/drafts/" not in page.url:
                raise RuntimeError(f"JUEJIN_LOGIN_REQUIRED:{page.url}")

            # 1. Upload local inline images to Juejin CDN and rewrite Markdown references
            uploaded_images: list[dict[str, str]] = []
            rewritten_md = body_md
            for ref in extract_local_markdown_images(body_md):
                local_img = Path(ref) if Path(ref).is_absolute() else (project_dir / ref)
                cdn_url = _upload_editor_inline_image(page, local_img)
                rewritten_md = rewritten_md.replace(f"]({ref})", f"]({cdn_url})")
                uploaded_images.append({"local": ref, "cdn_url": cdn_url})

            # 2. Fill title and inject full Markdown into CodeMirror
            title_input = page.locator("input.title-input").first
            title_input.fill(title)
            page.wait_for_timeout(400)
            ok_cm = page.evaluate(
                """(md) => {
                    const cm = document.querySelector('.CodeMirror');
                    if (!cm || !cm.CodeMirror) return false;
                    cm.CodeMirror.setValue(md);
                    if (typeof cm.CodeMirror.save === 'function') cm.CodeMirror.save();
                    return true;
                }""",
                rewritten_md,
            )
            if not ok_cm:
                raise RuntimeError("JUEJIN_CODEMIRROR_NOT_FOUND")

            # Wait for draft_id in URL before opening metadata panel
            draft_id = ""
            for _ in range(25):
                m = _DRAFT_ID_RE.search(page.url)
                if m:
                    draft_id = m.group(1)
                    break
                page.wait_for_timeout(500)
            if not draft_id:
                raise RuntimeError(f"JUEJIN_DRAFT_ID_MISSING:{page.url}")

            # 3. Open publish metadata popover (to set category, tags, cover, digest — NEVER click 确定并发布)
            page.locator("button:has-text('发布')").first.click()
            page.wait_for_timeout(1200)

            # Category
            cat_loc = page.locator(f".category-list .item:has-text('{category}')").first
            cat_loc.click()
            page.wait_for_timeout(500)

            # Tags (select up to 5 from .byte-select-option dropdown)
            tag_input = page.locator(".panel input.byte-select__input").first
            for tag in tags[:5]:
                tag_input.click(force=True)
                page.wait_for_timeout(200)
                tag_input.fill("")
                tag_input.fill(tag)
                page.wait_for_timeout(1000)
                option = page.locator(".byte-select-option:not(.byte-select-option--selected)").filter(has_text=tag).first
                if option.count() == 0:
                    option = page.locator(".byte-select-option:not(.byte-select-option--selected)").first
                if option.count() > 0 and option.is_visible():
                    option.click()
                    page.wait_for_timeout(500)

            # Cover upload via '上传封面' button + file chooser
            cover_btn = page.locator("button:has-text('上传封面')").first
            with page.expect_file_chooser(timeout=10000) as fc_cover:
                cover_btn.click()
            fc_cover.value.set_files(str(cover_path))
            page.wait_for_timeout(2500)
            confirm_crop = page.locator("button:has-text('确定')").filter(has_not_text="发布")
            if confirm_crop.count() > 0 and confirm_crop.first.is_visible():
                confirm_crop.first.click()
                page.wait_for_timeout(1500)

            # Digest (0/100)
            digest_box = page.locator("textarea.byte-input__textarea[maxlength='100']").first
            digest_box.fill(digest)
            digest_box.blur()
            page.wait_for_timeout(2000)

            # 4. Readback verification: reload the draft URL and inspect via Juejin draft API + DOM
            draft_url = f"https://juejin.cn/editor/drafts/{draft_id}"
            page.goto(draft_url, wait_until="networkidle", timeout=30000)
            page.wait_for_timeout(2000)

            readback = page.evaluate(
                """async (did) => {
                    const r = await fetch('https://api.juejin.cn/content_api/v1/article_draft/detail', {
                        method: 'POST',
                        headers: {'content-type': 'application/json'},
                        credentials: 'include',
                        body: JSON.stringify({draft_id: did})
                    });
                    const j = await r.json();
                    const d = (j && j.data) || {};
                    const ad = d.article_draft || {};
                    const cm = document.querySelector('.CodeMirror');
                    const domTitle = (document.querySelector('input.title-input') || {}).value || '';
                    const domMd = cm && cm.CodeMirror ? cm.CodeMirror.getValue() : '';
                    return {
                        api_err: j ? j.err_no : -1,
                        title: ad.title || domTitle,
                        brief_content: ad.brief_content || '',
                        cover_image: ad.cover_image || '',
                        category_id: ad.category_id || '',
                        category_name: (d.category || {}).category_name || '',
                        tag_ids: ad.tag_ids || [],
                        tag_names: (d.tags || []).map(t => t.tag_name),
                        mark_content_len: (ad.mark_content || domMd || '').length,
                        dom_title: domTitle,
                        dom_md_len: domMd.length,
                    };
                }""",
                draft_id,
            )

            if readback_screenshot is not None:
                readback_screenshot.parent.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(readback_screenshot), full_page=False)

            readback_ok = (
                readback.get("title") == title
                and int(readback.get("dom_md_len") or 0) >= len(rewritten_md) - 20
                and bool(readback.get("cover_image"))
                and bool(readback.get("brief_content"))
                and bool(readback.get("category_id"))
                and len(readback.get("tag_ids") or []) >= 1
            )
            return {
                "schema": "contentops.juejin-draft-push/v1",
                "ok": readback_ok,
                "draft_id": draft_id,
                "draft_url": draft_url,
                "published": False,
                "uploaded_images": uploaded_images,
                "readback": readback,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        finally:
            ctx.close()
