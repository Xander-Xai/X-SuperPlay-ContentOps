"""Unified CSDN (1024) delivery gates, sync preparation, and draft readback."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image

from . import graphic_brief, platform_audit

_MD_IMG_RE = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")
_HTML_IMG_RE = re.compile(r"""<img[^>]+src=["']([^"']+)["']""", re.IGNORECASE)
_H2_RE = re.compile(r"^##\s+\S+", re.MULTILINE)
_LEADING_H1_RE = re.compile(r"^\s*#\s+[^\n]+\n+")

# High-frequency AI boilerplate phrases to block before CSDN delivery.
CSDN_EXTRA_AI_SLOP_PHRASES: tuple[str, ...] = (
    "在当今数字化时代",
    "综上所述，我们可以看出",
    "总而言之，言而总之",
    "让我们一起开启",
    "让我们拭目以待",
    "无疑是一把双刃剑",
)
AI_SLOP_PHRASES: tuple[str, ...] = platform_audit.compose_ai_cliches(CSDN_EXTRA_AI_SLOP_PHRASES)


@dataclass
class CsdnCheckResult:
    ok: bool
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    images: list[str] = field(default_factory=list)
    cover_size: tuple[int, int] | None = None


def extract_image_refs(md_text: str) -> list[str]:
    """Return ordered unique image references from Markdown and inline HTML."""
    seen: set[str] = set()
    refs: list[str] = []
    for pattern in (_MD_IMG_RE, _HTML_IMG_RE):
        for match in pattern.finditer(md_text):
            ref = match.group(1).strip()
            if ref and ref not in seen:
                seen.add(ref)
                refs.append(ref)
    return refs


def validate_csdn_package(
    *,
    project_dir: Path,
    brief: dict[str, Any],
    md_text: str,
    cover_path: Path,
    require_cover: bool = True,
) -> CsdnCheckResult:
    """Run all deterministic CSDN quality, image, cover, and anti-AI-slop gates.

    ``require_cover=False`` lets the caller run the content gates and the
    delivery gate before a ``--regen-cover`` Playwright render; the full check
    with ``require_cover=True`` still runs afterwards.
    """
    blockers: list[str] = []
    warnings: list[str] = []

    title = str(brief.get("title") or "").strip()
    digest = str(brief.get("digest") or "").strip()
    category = str(brief.get("category") or "").strip()
    raw_tags = brief.get("tags") or []
    tags = [str(t).strip() for t in raw_tags if str(t).strip()] if isinstance(raw_tags, list) else []
    evidence = brief.get("evidence") or []

    if not title:
        blockers.append("TITLE_MISSING")
    elif len(title) > 100:
        blockers.append(f"TITLE_OVER_HARD:{len(title)}>100")
    elif len(title) > 60:
        warnings.append(f"TITLE_OVER_SOFT:{len(title)}>60")

    if not digest:
        blockers.append("DIGEST_MISSING")
    elif len(digest) > 120:
        blockers.append(f"DIGEST_OVER_LIMIT:{len(digest)}>120")

    if not category:
        blockers.append("CATEGORY_MISSING")

    if not tags:
        blockers.append("TAGS_MISSING")
    elif len(tags) > 6:
        warnings.append(f"TAGS_OVER_RECOMMENDED:{len(tags)}>6")

    if not isinstance(evidence, list) or not evidence:
        derived = graphic_brief.derive_evidence_from_upstream(project_dir, brief)
        if derived and derived["refs"]:
            warnings.append("EVIDENCE_DERIVED_FROM_UPSTREAM")
        else:
            blockers.append("EVIDENCE_MISSING")

    stripped = md_text.strip()
    if len(stripped) < 800:
        blockers.append(f"BODY_TOO_SHORT:{len(stripped)}<800")

    if len(_H2_RE.findall(stripped)) < 2:
        blockers.append("INSUFFICIENT_H2_STRUCTURE:<2")

    # Keep unlabelled code fences consistent with platform_audit: warning for
    # author/editorial review instead of blocking draft previews.
    bare_fences = platform_audit.unlabelled_code_fences(stripped)
    if bare_fences:
        warnings.append(f"CODE_FENCE_WITHOUT_LANGUAGE:{bare_fences}")

    # Anti-AI-slop advisory: surfaced to human review gate #2 instead of hard-blocking.
    slop_hits = platform_audit.find_ai_cliches(stripped, AI_SLOP_PHRASES)
    if slop_hits:
        warnings.append("AI_SLOP_DETECTED:" + ",".join(slop_hits))

    # Image checks: local files must exist and be readable; external hotlinks blocked.
    refs = extract_image_refs(stripped)
    if not refs:
        warnings.append("NO_INLINE_IMAGES")
    for ref in refs:
        if ref.startswith(("http://", "https://")):
            if "csdnimg.cn" not in ref:
                blockers.append(f"EXTERNAL_HOTLINK_FORBIDDEN:{ref}")
            continue
        if ref.startswith("data:"):
            continue
        img_file = Path(ref) if Path(ref).is_absolute() else (project_dir / ref)
        if not img_file.is_file():
            blockers.append(f"INLINE_IMAGE_MISSING:{ref}")
            continue
        try:
            with Image.open(img_file) as im:
                im.verify()
        except Exception:  # noqa: BLE001
            blockers.append(f"INLINE_IMAGE_CORRUPT:{ref}")

    # 16:9 Cover check.
    cover_size: tuple[int, int] | None = None
    if require_cover and not cover_path.is_file():
        blockers.append(f"COVER_MISSING:{cover_path}")
    elif require_cover:
        try:
            with Image.open(cover_path) as cov:
                cover_size = cov.size
            w, h = cover_size
            ratio = w / max(h, 1)
            if w < 1200:
                blockers.append(f"COVER_TOO_SMALL:{w}x{h}")
            if abs(ratio - (16 / 9)) > 0.08:
                blockers.append(f"COVER_NOT_16_9:{w}x{h}")
        except Exception:  # noqa: BLE001
            blockers.append(f"COVER_CORRUPT:{cover_path}")

    return CsdnCheckResult(
        ok=not blockers,
        blockers=blockers,
        warnings=warnings,
        images=refs,
        cover_size=cover_size,
    )


def prepare_csdn_sync_markdown(
    *,
    project_dir: Path,
    title: str,
    md_text: str,
    out_filename: str = "csdn-sync.md",
) -> Path:
    """Write CSDN-safe Markdown inside ``project_dir`` for @wechatsync/cli.

    Keeping ``csdn-sync.md`` inside ``project_dir`` ensures ``@wechatsync/cli``
    resolves relative ``assets/*.png`` paths and uploads them to CSDN's image host.
    GFM tables are converted to stacked row lists because the bridge's Markdown
    parser does not preserve table structure consistently across CSDN editors.
    """
    cleaned = md_text.lstrip("\ufeff")
    m = _LEADING_H1_RE.match(cleaned)
    if m:
        h1_text = m.group(0).strip().lstrip("#").strip()
        if h1_text == title.strip():
            cleaned = cleaned[m.end():]
    output: list[str] = []
    table_lines: list[str] = []

    def _flush_table() -> None:
        if not table_lines:
            return
        rows: list[list[str]] = []
        for index, row in enumerate(table_lines):
            cells = [cell.strip() for cell in row.strip().strip("|").split("|")]
            if index == 1 and cells and all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells):
                continue
            rows.append(cells)
        if rows:
            headers = rows[0]
            for row_index, row in enumerate(rows[1:], start=1):
                first = row[0] if row else f"第 {row_index} 项"
                lead = f"**{headers[0] if headers else '项目'}：{first}**"
                details = [
                    f"- {headers[col] if col < len(headers) else f'字段 {col + 1}'}：{value}"
                    for col, value in enumerate(row[1:], start=1)
                ]
                output.extend([lead, *details, ""])
        table_lines.clear()

    in_fence = False
    for line in cleaned.splitlines():
        stripped = line.strip()
        if re.match(r"^```[A-Za-z0-9_+-]*\s*$", stripped):
            _flush_table()
            in_fence = not in_fence
            output.append(line)
            continue
        if in_fence:
            output.append(line)
            continue
        if stripped.startswith("|") and "|" in stripped[1:]:
            table_lines.append(stripped)
            continue
        _flush_table()
        output.append(line)
    _flush_table()
    out_path = project_dir / out_filename
    out_path.write_text("\n".join(output).strip() + "\n", encoding="utf-8")
    return out_path


def attach_csdn_cover(page: Any, cover_path: Path) -> dict[str, Any]:
    """Open CSDN's publish settings modal, upload a cover, and save as draft.

    Never clicks the modal's final publish button — only clicks ``保存为草稿``.
    """
    opened = page.evaluate(
        """() => {
          const b = [...document.querySelectorAll('button')]
            .find(e => (e.innerText || '').trim() === '发布文章');
          if (!b) return false;
          b.click();
          return true;
        }"""
    )
    if not opened:
        return {"cover_ok": False, "cover_src": "", "attached": False, "error": "PUBLISH_MODAL_BTN_NOT_FOUND"}
    page.wait_for_timeout(1500)

    def _probe_cover() -> dict[str, Any]:
        return page.evaluate(
            """() => {
              const labels = [...document.querySelectorAll('label.form-entry__label, label, div')];
              const entry = labels.find(e => (e.innerText || '').trim() === '添加封面')?.closest('.form-entry, .form-tag-box');
              const root = entry || document;
              const candidates = [...root.querySelectorAll('img')].filter(img => {
                if (img.classList.contains('select-cover')) return false;
                if (img.classList.contains('vicp-img')) return false;
                if (img.closest('.vicp-wrap, .vicp-preview')) return false;
                const src = img.getAttribute('src') || '';
                const r = img.getBoundingClientRect();
                return src && src.includes('csdnimg.cn') && img.complete && Number(img.naturalWidth || 0) > 0 && r.width > 40;
              });
              if (candidates.length > 0) {
                return { ok: true, src: candidates[0].getAttribute('src') || '' };
              }
              return { ok: false, src: '' };
            }"""
        )

    existing = _probe_cover()
    if existing.get("ok"):
        # Close modal without publishing.
        page.evaluate(
            """() => {
              const b = [...document.querySelectorAll('button')]
                .find(e => (e.innerText || '').trim() === '取消' && e.classList.contains('btn-b-normal'));
              if (b) b.click();
            }"""
        )
        return {"cover_ok": True, "cover_src": existing["src"], "attached": False}

    try:
        inp = page.locator(".el-upload__input").first
        inp.set_input_files(str(cover_path.resolve()), timeout=10_000)
    except Exception as exc:  # noqa: BLE001
        return {"cover_ok": False, "cover_src": "", "attached": False, "error": str(exc)}

    for _ in range(18):
        page.wait_for_timeout(700)
        clicked_crop = page.evaluate(
            """() => {
              const opBtn = document.querySelector('div.vicp-operate-btn');
              if (opBtn) {
                const r = opBtn.getBoundingClientRect();
                if (r.width > 20 && r.height > 15) { opBtn.click(); return true; }
              }
              const candidates = [...document.querySelectorAll('a,button,div.vicp-operate-btn,div[role="button"]')]
                .filter(e => {
                  const t = (e.innerText || '').trim();
                  if (!/^(确认上传|确定上传|确认|确定|完成|裁剪)$/.test(t)) return false;
                  const r = e.getBoundingClientRect();
                  return r.width > 20 && r.height > 15 && !e.disabled;
                });
              const exact = candidates.find(e => (e.innerText || '').trim() === '确认上传') || candidates[0];
              if (exact) { exact.click(); return true; }
              return false;
            }"""
        )
        cur = _probe_cover()
        if cur.get("ok"):
            break
        if clicked_crop:
            page.wait_for_timeout(1500)

    final = _probe_cover()
    if final.get("ok"):
        page.evaluate(
            """() => {
              const b = [...document.querySelectorAll('button')]
                .find(e => (e.innerText || '').trim() === '保存为草稿');
              if (b) b.click();
            }"""
        )
        page.wait_for_timeout(2500)
    return {
        "cover_ok": bool(final.get("ok")),
        "cover_src": str(final.get("src") or ""),
        "attached": bool(final.get("ok")),
    }


def verify_csdn_draft_readback(
    context: Any,
    *,
    draft_url: str,
    expected_title: str,
    screenshot_path: Path,
    expected_min_images: int = 0,
    cover_path: Path | None = None,
) -> dict[str, Any]:
    """Open the synced CSDN draft URL in the same browser context and verify state."""
    page = context.new_page()
    try:
        page.goto(draft_url, timeout=45_000, wait_until="domcontentloaded")
        page.wait_for_timeout(4500)
        current_url = page.url
        if "passport.csdn.net" in current_url or "login" in current_url.lower():
            return {
                "ok": False,
                "reason": "REDIRECTED_TO_LOGIN",
                "current_url": current_url,
            }

        cover_info: dict[str, Any] = {}
        if cover_path is not None and cover_path.is_file():
            cover_info = attach_csdn_cover(page, cover_path)

        # Scroll editor/preview panes so lazy-loaded CSDN CDN images decode before checking.
        page.evaluate(
            """async () => {
              const scrollers = [document.scrollingElement, ...document.querySelectorAll('.editor__inner, .layout__panel--preview, .article-content, .markdown_views')].filter(Boolean);
              for (const el of scrollers) {
                for (let y = 0; y <= (el.scrollHeight || 0); y += 500) {
                  el.scrollTop = y;
                  await new Promise(r => setTimeout(r, 150));
                }
              }
              const imgs = [...document.querySelectorAll('img')].filter(i => {
                const s = i.getAttribute('src') || '';
                return s.includes('csdnimg.cn') || s.startsWith('assets/') || s.startsWith('file://');
              });
              await Promise.all(imgs.map(img => img.complete ? Promise.resolve() : new Promise(res => {
                const t = setTimeout(res, 4000);
                img.addEventListener('load', () => { clearTimeout(t); res(); }, {once: true});
                img.addEventListener('error', () => { clearTimeout(t); res(); }, {once: true});
              })));
            }"""
        )
        page.wait_for_timeout(800)

        probe = page.evaluate(
            """() => {
              const titleInput = document.querySelector('input[placeholder*="标题"], input.article-bar__title, input[maxlength="100"]');
              const titleVal = titleInput ? (titleInput.value || '') : '';
              const selectors = [
                '.markdown_views',
                '.article-content',
                '.article__content',
                '[class*="article_content"]',
                '.editor__inner',
                'main, article',
              ];
              let article = null;
              for (const sel of selectors) {
                const candidate = document.querySelector(sel);
                if (candidate) { article = candidate; break; }
              }
              article = article || document.body;
              const bodyText = article ? (article.innerText || '') : '';
              const imgEls = [...(article ? article.querySelectorAll('img') : [])]
                .filter(i => {
                  const s = i.getAttribute('src') || '';
                  return s && !s.startsWith('chrome-extension://')
                    && !i.closest('.avatar, [class*="avatar" i], .logo, [class*="logo" i]');
                });
              const imgs = imgEls.map(i => i.getAttribute('src') || '');
              const csdnEls = imgEls.filter(i => {
                const src = (i.getAttribute('src') || '').toLowerCase();
                return src.includes('csdnimg.cn') && !src.includes('/static/') && !src.includes('logo');
              });
              const brokenLocal = imgs.filter(s => s.startsWith('assets/') || s.startsWith('file://'));
              const brokenImgs = imgEls
                .filter(i => {
                  const s = i.getAttribute('src') || '';
                  if (s.includes('csdnimg.cn/static') || s.includes('avatar') || s.includes('logo')) return false;
                  return s.includes('csdnimg.cn') || s.startsWith('assets/') || s.startsWith('file://');
                })
                .filter(i => !i.complete || i.naturalWidth === 0)
                .map(i => i.getAttribute('src') || '');
              return {
                titleVal,
                bodyLen: bodyText.length,
                imgCount: imgs.length,
                csdnImgCount: csdnEls.length,
                brokenLocalCount: brokenLocal.length,
                brokenLocal,
                brokenImgCount: brokenImgs.length,
                brokenImgs,
              };
            }"""
        )

        screenshot_path.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(screenshot_path), full_page=False)

        title_ok = bool(probe["titleVal"].strip()) and (
            expected_title[:12] in probe["titleVal"] or probe["titleVal"][:12] in expected_title
        )
        images_ok = (
            probe["brokenLocalCount"] == 0
            and probe["brokenImgCount"] == 0
            and (expected_min_images == 0 or probe["csdnImgCount"] >= expected_min_images)
        )
        cover_ok = True if not cover_info else bool(cover_info.get("cover_ok"))
        ok = title_ok and probe["bodyLen"] > 200 and images_ok and cover_ok
        result = {
            "ok": ok,
            "current_url": current_url,
            "title_readback": probe["titleVal"],
            "title_ok": title_ok,
            "body_len": probe["bodyLen"],
            "img_count": probe["imgCount"],
            "csdn_img_count": probe["csdnImgCount"],
            "broken_local_count": probe["brokenLocalCount"],
            "broken_img_count": probe["brokenImgCount"],
            "broken_imgs": probe["brokenImgs"],
            "images_ok": images_ok,
            "screenshot": str(screenshot_path),
        }
        if cover_info:
            result["cover_ok"] = cover_ok
            result["cover_src"] = str(cover_info.get("cover_src") or "")
            result["cover_attached"] = bool(cover_info.get("attached"))
        return result
    finally:
        page.close()
