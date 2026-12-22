"""Unified CSDN (1024) delivery gates, sync preparation, and draft readback."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image

from . import platform_audit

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
        blockers.append("EVIDENCE_MISSING")

    stripped = md_text.strip()
    if len(stripped) < 800:
        blockers.append(f"BODY_TOO_SHORT:{len(stripped)}<800")

    if len(_H2_RE.findall(stripped)) < 2:
        blockers.append("INSUFFICIENT_H2_STRUCTURE:<2")

    # Upgrade unlabelled code fences to a hard blocker for CSDN.
    bare_fences = platform_audit.unlabelled_code_fences(stripped)
    if bare_fences:
        blockers.append(f"CODE_FENCE_WITHOUT_LANGUAGE:{bare_fences}")

    # Anti-AI-slop check.
    slop_hits = platform_audit.find_ai_cliches(stripped, AI_SLOP_PHRASES)
    if slop_hits:
        blockers.append("AI_SLOP_DETECTED:" + ",".join(slop_hits))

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
    """Write a clean Markdown file inside ``project_dir`` for @wechatsync/cli.

    Keeping ``csdn-sync.md`` inside ``project_dir`` ensures ``@wechatsync/cli``
    resolves relative ``assets/*.png`` paths and uploads them to CSDN's image host.
    """
    cleaned = md_text.lstrip("\ufeff")
    m = _LEADING_H1_RE.match(cleaned)
    if m:
        h1_text = m.group(0).strip().lstrip("#").strip()
        if h1_text == title.strip():
            cleaned = cleaned[m.end():]
    out_path = project_dir / out_filename
    out_path.write_text(cleaned.strip() + "\n", encoding="utf-8")
    return out_path


def verify_csdn_draft_readback(
    context: Any,
    *,
    draft_url: str,
    expected_title: str,
    screenshot_path: Path,
    expected_min_images: int = 0,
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

        probe = page.evaluate(
            """() => {
              const titleInput = document.querySelector('input[placeholder*="标题"], input.article-bar__title, input[maxlength="100"]');
              const titleVal = titleInput ? (titleInput.value || '') : '';
              const bodyText = document.body ? (document.body.innerText || '') : '';
              const imgs = [...document.querySelectorAll('img')]
                .map(i => i.getAttribute('src') || '')
                .filter(s => s && !s.startsWith('chrome-extension://'));
              const csdnImgs = imgs.filter(s => s.includes('csdnimg.cn'));
              const brokenLocal = imgs.filter(s => s.startsWith('assets/') || s.startsWith('file://'));
              return {
                titleVal,
                bodyLen: bodyText.length,
                imgCount: imgs.length,
                csdnImgCount: csdnImgs.length,
                brokenLocalCount: brokenLocal.length,
                brokenLocal,
              };
            }"""
        )

        screenshot_path.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(screenshot_path), full_page=False)

        title_ok = bool(probe["titleVal"].strip()) and (
            expected_title[:12] in probe["titleVal"] or probe["titleVal"][:12] in expected_title
        )
        images_ok = probe["brokenLocalCount"] == 0 and (
            expected_min_images == 0 or probe["csdnImgCount"] >= expected_min_images
        )
        ok = title_ok and probe["bodyLen"] > 200 and images_ok
        return {
            "ok": ok,
            "current_url": current_url,
            "title_readback": probe["titleVal"],
            "title_ok": title_ok,
            "body_len": probe["bodyLen"],
            "img_count": probe["img_count"],
            "csdn_img_count": probe["csdnImgCount"],
            "broken_local_count": probe["brokenLocalCount"],
            "images_ok": images_ok,
            "screenshot": str(screenshot_path),
        }
    finally:
        page.close()
