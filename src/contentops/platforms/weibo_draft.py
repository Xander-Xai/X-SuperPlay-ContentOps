"""Weibo Headline Article + companion Feed Post pipeline.

Transport-free core module that validates evidence, de-AI-ifies copy, enforces
Weibo readability and 16:9 visual specs, renders Weibo-native HTML and dual
desktop/mobile previews, and verifies backend readback.
"""

from __future__ import annotations

from contentops.graphic.wechat_theme import THEMES
from contentops.graphic_article_images import MARKDOWN_IMAGE, markdown_alt_text

import hashlib
import html
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from PIL import Image

from contentops.workflow import copy_quality

from . import graphic_brief, platform_audit

SCHEMA = "contentops.weibo-deliver/v1"
PLATFORM_ID = "weibo"
DEFAULT_ACCOUNT_SLUG = "x-superplay-1024"

TITLE_MAX_HARD = 32
TITLE_MAX_SOFT = 24
LEAD_MAX_HARD = 60
LEAD_MAX_SOFT = 44
FEED_MAX_HARD = 2000
FEED_MAX_SOFT = 180
PARA_MAX_CHARS = 180
COVER_MIN_WIDTH = 1000
COVER_ASPECT_MIN = 1.65
COVER_ASPECT_MAX = 1.85

WEIBO_EXTRA_AI_CLICHES: tuple[str, ...] = (
    "众所周知",
    "需要注意的是",
    "毫无疑问",
    "显而易见",
    "值得一提的是",
    "不可否认",
    "在当今时代",
    "降维打击",
    "生态位",
    "不言而喻",
    "换句话说",
)
AI_CLICHE_PHRASES: tuple[str, ...] = platform_audit.compose_ai_cliches(WEIBO_EXTRA_AI_CLICHES)

HASHTAG_RE = re.compile(r"#[^#\s]{2,30}#")
BOLD_MD_RE = re.compile(r"\*\*(.+?)\*\*")
LINK_MD_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)]+)\)")
IMG_MD_RE = MARKDOWN_IMAGE


@dataclass
class GateIssue:
    """Single deterministic gate finding."""

    code: str
    severity: str  # "blocker" | "warning"
    detail: str

    def as_dict(self) -> Dict[str, str]:
        return asdict(self)


@dataclass
class WeiboValidation:
    """Aggregated validation outcome for a Weibo deliverable."""

    ok: bool
    blockers: List[GateIssue] = field(default_factory=list)
    warnings: List[GateIssue] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "ok": self.ok,
            "blockers": [b.as_dict() for b in self.blockers],
            "warnings": [w.as_dict() for w in self.warnings],
            "metrics": self.metrics,
        }


def _digest_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _resolve_project_path(project: Path, raw: str) -> Path:
    p = Path(raw)
    return p if p.is_absolute() else (project / p)


def _image_facts(path: Path) -> Dict[str, Any]:
    with Image.open(path) as img:
        w, h = img.size
        fmt = str(img.format or path.suffix.lstrip(".")).upper()
    return {
        "width": w,
        "height": h,
        "aspect": round(w / h, 3) if h else 0.0,
        "format": fmt,
        "sha256": _digest_file(path),
    }


def _strip_markdown(text: str) -> str:
    text = BOLD_MD_RE.sub(r"\1", text)
    text = LINK_MD_RE.sub(r"\1", text)
    return text.strip()


def _extract_body_lines(markdown_text: str) -> List[str]:
    lines: List[str] = []
    for raw in markdown_text.splitlines():
        s = raw.strip()
        if not s or IMG_MD_RE.fullmatch(s) or s.startswith("---"):
            continue
        s = re.sub(r"^#{1,6}\s+", "", s)
        s = re.sub(r"^>\s*", "", s)
        s = re.sub(r"^[-*]\s+", "", s)
        cleaned = _strip_markdown(s)
        if cleaned:
            lines.append(cleaned)
    return lines


def load_weibo_project(project: Path) -> Dict[str, Any]:
    """Load ``brief.json`` (preferred) or legacy ``weibo-post.json`` + article + evidence."""
    project = Path(project).resolve()
    try:
        post = graphic_brief.load_delivery_brief(project, PLATFORM_ID)
    except graphic_brief.BriefError as exc:
        if exc.code == "BRIEF_MISSING":
            raise FileNotFoundError(
                f"Missing brief.json or weibo-post.json in {project}") from None
        raise
    if not post.get("cover") and post.get("cover_path"):
        post["cover"] = str(post["cover_path"])

    article_rel = str(post.get("article_path") or "article.md")
    article_file = _resolve_project_path(project, article_rel)
    if article_file.is_file():
        post["_article_markdown"] = article_file.read_text(encoding="utf-8")
        post["_article_path"] = str(article_file)
    else:
        post["_article_markdown"] = str(post.get("article_markdown") or "")
        post["_article_path"] = ""

    ev_file = project / "evidence" / "evidence-lock.json"
    if ev_file.is_file():
        post["_evidence"] = json.loads(ev_file.read_text(encoding="utf-8"))
        post["_evidence_derived"] = False
    else:
        derived = graphic_brief.derive_evidence_from_upstream(project, post)
        if derived and derived["sources"]:
            post["_evidence"] = {
                "topic": str(post.get("topic") or post.get("title") or ""),
                "sources": derived["sources"],
                "claims": derived["claims"],
            }
            post["_evidence_derived"] = True
        else:
            post["_evidence"] = None
            post["_evidence_derived"] = False
    return post


def validate_weibo_post(post: Dict[str, Any], project: Path) -> WeiboValidation:
    """Run all deterministic quality, de-AI-ification, visual, and evidence gates."""
    project = Path(project).resolve()
    blockers: List[GateIssue] = []
    warnings: List[GateIssue] = []

    account_slug = str(post.get("account_slug") or "").strip()
    allowed = graphic_brief.allowed_accounts(PLATFORM_ID)
    if account_slug not in allowed:
        blockers.append(GateIssue(
            "ACCOUNT_MISMATCH", "blocker",
            f"Expected account_slug in {list(allowed)}, got {account_slug!r}",
        ))
    if post.get("publish_authorized"):
        blockers.append(GateIssue(
            "PUBLISH_AUTHORIZED_CLAIM_REFUSED", "blocker",
            "草稿/简报无权声明 publish_authorized",
        ))

    # 1. Evidence lock gate
    ev = post.get("_evidence")
    if not isinstance(ev, dict):
        blockers.append(GateIssue("EVIDENCE_MISSING", "blocker", "Missing evidence/evidence-lock.json"))
    else:
        if post.get("_evidence_derived"):
            warnings.append(GateIssue(
                "EVIDENCE_DERIVED_FROM_UPSTREAM", "warning",
                "Evidence derived automatically from upstream 00_preresearch/evidence-list.json",
            ))
        sources = ev.get("sources") or []
        claims = ev.get("claims") or []
        if not sources:
            blockers.append(GateIssue("EVIDENCE_NO_SOURCES", "blocker", "evidence-lock.json has no sources"))
        if not claims:
            blockers.append(GateIssue("EVIDENCE_NO_CLAIMS", "blocker", "evidence-lock.json has no claims"))

    # 2. Title & Lead gates
    title = str(post.get("title") or "").strip()
    if not title:
        blockers.append(GateIssue("TITLE_EMPTY", "blocker", "Weibo Headline Article requires a title"))
    elif len(title) > TITLE_MAX_HARD:
        blockers.append(GateIssue(
            "TITLE_OVER_HARD", "blocker",
            f"Title length {len(title)} exceeds hard limit {TITLE_MAX_HARD}",
        ))
    elif len(title) > TITLE_MAX_SOFT:
        warnings.append(GateIssue(
            "TITLE_OVER_SOFT", "warning",
            f"Title length {len(title)} exceeds recommended {TITLE_MAX_SOFT} chars",
        ))

    lead = str(post.get("lead") or "").strip()
    if not lead:
        blockers.append(GateIssue("LEAD_EMPTY", "blocker", "Golden lead (导语) is required"))
    elif len(lead) > LEAD_MAX_HARD:
        blockers.append(GateIssue(
            "LEAD_OVER_HARD", "blocker",
            f"Lead length {len(lead)} exceeds {LEAD_MAX_HARD} chars",
        ))
    elif len(lead) > LEAD_MAX_SOFT:
        warnings.append(GateIssue(
            "LEAD_OVER_SOFT", "warning",
            f"Lead length {len(lead)} exceeds Weibo feed preview sweet spot ({LEAD_MAX_SOFT} chars)",
        ))

    # 3. Companion Feed Post gate
    feed_post = str(post.get("feed_post") or "").strip()
    hashtags = HASHTAG_RE.findall(feed_post)
    if not feed_post:
        blockers.append(GateIssue("FEED_POST_EMPTY", "blocker", "Companion feed_post copy is required"))
    elif len(feed_post) > FEED_MAX_HARD:
        blockers.append(GateIssue(
            "FEED_OVER_HARD", "blocker",
            f"feed_post length {len(feed_post)} exceeds {FEED_MAX_HARD}",
        ))
    elif len(feed_post) > FEED_MAX_SOFT:
        warnings.append(GateIssue(
            "FEED_OVER_SOFT", "warning",
            f"feed_post length {len(feed_post)} exceeds {FEED_MAX_SOFT} chars",
        ))
    if not hashtags:
        blockers.append(GateIssue("HASHTAGS_MISSING", "blocker", "feed_post must include at least one #话题# tag"))

    # 4. Article body, de-AI-ification & readability gates
    md = str(post.get("_article_markdown") or "").strip()
    body_lines = _extract_body_lines(md)
    if len(md) < 300 or len(body_lines) < 5:
        blockers.append(GateIssue(
            "BODY_TOO_SHORT", "blocker",
            f"Article body too thin ({len(md)} chars, {len(body_lines)} lines); placeholder copy is forbidden",
        ))

    long_paras = [ln for ln in body_lines if len(ln) > PARA_MAX_CHARS]
    if long_paras:
        blockers.append(GateIssue(
            "WALL_OF_TEXT", "blocker",
            f"{len(long_paras)} paragraph(s) exceed {PARA_MAX_CHARS} chars; split for mobile readability",
        ))

    full_text = f"{title}\n{lead}\n{feed_post}\n{md}"
    cliche_hits = platform_audit.find_ai_cliches(full_text, AI_CLICHE_PHRASES)
    if cliche_hits:
        warnings.append(GateIssue(
            "AI_CLICHE_DETECTED", "warning",
            f"AI-style cliché(s) found: {', '.join(cliche_hits)}",
        ))

    cq_report = copy_quality.diagnose(body_lines, format="article") if body_lines else {"score": 0}
    if cq_report.get("opening", {}).get("status") == "TEMPLATE":
        blockers.append(GateIssue(
            "TEMPLATE_OPENING", "blocker",
            f"Template opening detected: {cq_report['opening'].get('text', '')}",
        ))
    if cq_report.get("body", {}).get("concrete_ratio", 0) < 0.2:
        warnings.append(GateIssue(
            "LOW_CONCRETE_RATIO", "warning",
            f"Low concrete evidence ratio ({cq_report.get('body', {}).get('concrete_ratio')}); add more numbers/paths/tools",
        ))

    # 5. Cover & Inline Image gates
    cover_rel = str(post.get("cover") or "").strip()
    cover_facts: Optional[Dict[str, Any]] = None
    if not cover_rel:
        blockers.append(GateIssue("COVER_MISSING", "blocker", "16:9 cover image is required for Weibo Headline Article"))
    else:
        cover_path = _resolve_project_path(project, cover_rel)
        if not cover_path.is_file():
            blockers.append(GateIssue("COVER_NOT_FOUND", "blocker", f"Cover image not found: {cover_path}"))
        else:
            cover_facts = _image_facts(cover_path)
            if cover_facts["width"] < COVER_MIN_WIDTH:
                blockers.append(GateIssue(
                    "COVER_TOO_SMALL", "blocker",
                    f"Cover width {cover_facts['width']}px < {COVER_MIN_WIDTH}px",
                ))
            if not (COVER_ASPECT_MIN <= cover_facts["aspect"] <= COVER_ASPECT_MAX):
                blockers.append(GateIssue(
                    "COVER_BAD_ASPECT", "blocker",
                    f"Cover aspect {cover_facts['aspect']} outside 16:9 range [{COVER_ASPECT_MIN}, {COVER_ASPECT_MAX}]",
                ))

    images = post.get("images") or []
    verified_images: List[Dict[str, Any]] = []
    if not images:
        blockers.append(GateIssue("INLINE_IMAGES_MISSING", "blocker", "At least 1 inline illustration/card is required"))
    for item in images:
        rel = str(item.get("path") or "").strip()
        if not rel:
            blockers.append(GateIssue("IMAGE_PATH_EMPTY", "blocker", "Inline image entry missing path"))
            continue
        img_path = _resolve_project_path(project, rel)
        if not img_path.is_file():
            blockers.append(GateIssue("IMAGE_NOT_FOUND", "blocker", f"Inline image not found: {img_path}"))
            continue
        facts = _image_facts(img_path)
        facts["path"] = rel
        facts["abs_path"] = str(img_path.resolve())
        facts["alt"] = str(item.get("alt") or "")
        verified_images.append(facts)

    metrics = {
        "title_len": len(title),
        "lead_len": len(lead),
        "feed_post_len": len(feed_post),
        "hashtags": hashtags,
        "article_chars": len(md),
        "article_lines": len(body_lines),
        "copy_quality_score": cq_report.get("score", 0),
        "cover": cover_facts,
        "inline_images_count": len(verified_images),
    }
    return WeiboValidation(
        ok=not blockers,
        blockers=blockers,
        warnings=warnings,
        metrics=metrics,
    )


def _inline_md_to_html(text: str) -> str:
    escaped = html.escape(text)
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    escaped = BOLD_MD_RE.sub(r"<strong>\1</strong>", escaped)
    escaped = LINK_MD_RE.sub(r'<a href="\2">\1</a>', escaped)
    return escaped


def render_weibo_html(post: Dict[str, Any], project: Path, *, for_preview: bool = False) -> str:
    """Convert article markdown into clean Weibo Headline Article HTML."""
    project = Path(project).resolve()
    title = str(post.get("title") or "").strip()
    lead = str(post.get("lead") or "").strip()
    md = str(post.get("_article_markdown") or "").strip()

    blocks: List[str] = []
    if lead:
        blocks.append(f"<blockquote><p><strong>导语：</strong>{html.escape(lead)}</p></blockquote>")

    list_items: List[str] = []
    table_lines: List[str] = []
    in_fence = False
    fence_lang = ""
    fence_lines: List[str] = []

    def _flush_list() -> None:
        if list_items:
            blocks.append("<ul>" + "".join(f"<li>{item}</li>" for item in list_items) + "</ul>")
            list_items.clear()

    def _flush_table() -> None:
        if not table_lines:
            return
        rows: List[List[str]] = []
        for index, raw_row in enumerate(table_lines):
            cells = [cell.strip() for cell in raw_row.strip().strip("|").split("|")]
            if index == 1 and cells and all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells):
                continue
            rows.append(cells)
        if rows:
            header = rows[0]
            body = rows[1:]
            blocks.append(
                "<table><thead><tr>"
                + "".join(f"<th>{_inline_md_to_html(cell)}</th>" for cell in header)
                + "</tr></thead><tbody>"
                + "".join(
                    "<tr>" + "".join(f"<td>{_inline_md_to_html(cell)}</td>" for cell in row) + "</tr>"
                    for row in body
                )
                + "</tbody></table>"
            )
        table_lines.clear()

    for raw in md.splitlines():
        line = raw.strip()
        fence_match = re.fullmatch(r"```([A-Za-z0-9_+-]*)\s*", line)
        if fence_match:
            _flush_list()
            _flush_table()
            if in_fence:
                lang = re.sub(r"[^A-Za-z0-9_+-]", "", fence_lang)
                language_attr = f' class="language-{html.escape(lang)}"' if lang else ""
                code = html.escape("\n".join(fence_lines))
                blocks.append(f"<pre><code{language_attr}>{code}</code></pre>")
                fence_lines.clear()
                fence_lang = ""
                in_fence = False
            else:
                in_fence = True
                fence_lang = fence_match.group(1)
            continue
        if in_fence:
            fence_lines.append(raw)
            continue
        if line.startswith("|") and "|" in line[1:]:
            _flush_list()
            table_lines.append(line)
            continue
        _flush_table()
        if not line:
            _flush_list()
            continue
        if line == "---":
            _flush_list()
            blocks.append("<hr />")
            continue
        img_m = IMG_MD_RE.fullmatch(line)
        if img_m:
            _flush_list()
            alt_text = html.escape(markdown_alt_text(img_m.group(1)).strip())
            src_raw = img_m.group(2).strip()
            src_path = _resolve_project_path(project, src_raw)
            src_val = src_path.resolve().as_uri() if for_preview else str(src_path.resolve())
            caption_html = f"<figcaption>{alt_text}</figcaption>" if alt_text else ""
            blocks.append(f'<figure><img src="{html.escape(src_val)}" alt="{alt_text}" />{caption_html}</figure>')
            continue
        if line.startswith("## "):
            _flush_list()
            blocks.append(f"<h2>{_inline_md_to_html(line[3:].strip())}</h2>")
            continue
        if line.startswith("### "):
            _flush_list()
            blocks.append(f"<h3>{_inline_md_to_html(line[4:].strip())}</h3>")
            continue
        if line.startswith("# "):
            _flush_list()
            blocks.append(f"<h1>{_inline_md_to_html(line[2:].strip())}</h1>")
            continue
        if line.startswith("> "):
            _flush_list()
            blocks.append(f"<blockquote><p>{_inline_md_to_html(line[2:].strip())}</p></blockquote>")
            continue
        if line.startswith(("- ", "* ")):
            list_items.append(_inline_md_to_html(line[2:].strip()))
            continue
        _flush_list()
        blocks.append(f"<p>{_inline_md_to_html(line)}</p>")

    _flush_list()
    _flush_table()
    if in_fence:
        lang = re.sub(r"[^A-Za-z0-9_+-]", "", fence_lang)
        language_attr = f' class="language-{html.escape(lang)}"' if lang else ""
        blocks.append(f"<pre><code{language_attr}>{html.escape(chr(10).join(fence_lines))}</code></pre>")
    body_html = "\n".join(blocks)
    if for_preview:
        return body_html
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>{html.escape(title)}</title>
</head>
<body>
{body_html}
</body>
</html>
"""


def render_preview_html(
    post: Dict[str, Any],
    project: Path,
    validation: WeiboValidation,
) -> str:
    """Render dual Weibo Feed Card + Headline Article preview for human/visual QA."""
    project = Path(project).resolve()
    title = str(post.get("title") or "")
    lead = str(post.get("lead") or "")
    feed_post = str(post.get("feed_post") or "")
    cover_path = _resolve_project_path(project, str(post.get("cover") or ""))
    cover_uri = cover_path.resolve().as_uri() if cover_path.is_file() else ""
    article_body_html = render_weibo_html(post, project, for_preview=True)
    m = validation.metrics
    red_team = post.get("red_team") or []
    red_items = "".join(f"<li>{html.escape(str(r))}</li>" for r in red_team)
    warnings_html = "".join(
        f"<li>[{html.escape(w.code)}] {html.escape(w.detail)}</li>" for w in validation.warnings
    ) or "<li>None</li>"

    brand = html.escape(THEMES.get(post.get("account_slug"), THEMES[DEFAULT_ACCOUNT_SLUG])["brand_name"])
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Weibo {brand} Preview · {html.escape(str(post.get('content_id') or ''))}</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 32px; background: #0F1117; color: #F5F7FA;
    font-family: "Microsoft YaHei UI", "PingFang SC", "Noto Sans CJK SC", sans-serif;
  }}
  .wrap {{ max-width: 960px; margin: 0 auto; display: grid; grid-template-columns: minmax(0, 380px) minmax(0, 1fr); gap: 24px; }}
  .card {{ background: #161A22; border: 1px solid #262C38; border-radius: 16px; padding: 20px; }}
  .tag {{ display: inline-block; font-size: 12px; color: #38BDF8; border: 1px solid #38BDF8;
          padding: 2px 10px; border-radius: 999px; margin-bottom: 12px; }}
  .feed-head {{ display: flex; align-items: center; gap: 10px; margin-bottom: 12px; }}
  .avatar {{ width: 40px; height: 40px; border-radius: 50%; background: #38BDF8; color: #0F1117;
             display: flex; align-items: center; justify-content: center; font-weight: 800; }}
  .nick {{ font-weight: 700; font-size: 15px; }}
  .sub {{ font-size: 12px; color: #8B95A5; }}
  .feed-text {{ font-size: 14px; line-height: 1.65; white-space: pre-wrap; margin-bottom: 14px; }}
  .article-card {{ border: 1px solid #2B3342; border-radius: 12px; overflow: hidden; background: #0F1117; }}
  .article-card img {{ width: 100%; display: block; aspect-ratio: 16 / 9; object-fit: cover; }}
  .article-card-meta {{ padding: 12px 14px; }}
  .article-card-title {{ font-size: 15px; font-weight: 700; margin-bottom: 6px; }}
  .article-card-lead {{ font-size: 12px; color: #8B95A5; line-height: 1.5; }}
  .article-surface {{ background: #FFFFFF; color: #18232B; border-radius: 16px; padding: 32px 36px; }}
  .article-surface h1 {{ font-size: 26px; line-height: 1.35; margin: 0 0 18px 0; }}
  .article-surface h2 {{ font-size: 19px; margin: 26px 0 12px 0; padding-left: 10px; border-left: 4px solid #38BDF8; }}
  .article-surface p {{ font-size: 16px; line-height: 1.8; margin: 0 0 14px 0; }}
  .article-surface blockquote {{ margin: 16px 0; padding: 12px 16px; background: #F4F7FA;
                                 border-left: 4px solid #38BDF8; color: #334155; }}
  .article-surface figure {{ margin: 22px 0; text-align: center; }}
  .article-surface figure img {{ max-width: 100%; border-radius: 8px; border: 1px solid #E2E8F0; }}
  .article-surface figcaption {{ font-size: 12px; color: #64748B; margin-top: 6px; }}
  .wrap > * {{ min-width: 0; overflow-wrap: anywhere; }}
  .avatar {{ flex: 0 0 40px; }}
  .article-surface pre, .article-surface table {{ max-width: 100%; overflow-x: auto; }}
  .article-surface table {{ display: block; }}
  .article-surface img {{ height: auto; }}
  @media (max-width: 760px) {{
    body {{ padding: 12px; }}
    .wrap {{ grid-template-columns: minmax(0, 1fr); gap: 12px; }}
    .card, .article-surface {{ padding: 16px; }}
    .article-surface h1 {{ font-size: 23px; }}
    .feed-text {{ font-size: 16px; }}
  }}
  .panel {{ margin-top: 16px; font-size: 13px; color: #8B95A5; }}
  .panel h3 {{ margin: 0 0 8px 0; font-size: 13px; color: #38BDF8; }}
  .panel ul {{ margin: 0; padding-left: 18px; }}
  .panel li {{ margin-bottom: 6px; color: #E2E8F0; }}
</style>
</head>
<body>
<div class="wrap">
  <div>
    <div class="card">
      <div class="tag">微博信息流预览 · {brand}</div>
      <div class="feed-head">
        <div class="avatar" aria-hidden="true">{brand[:1]}</div>
        <div>
          <div class="nick">{brand}</div>
          <div class="sub">刚刚 · 来自 微博网页版</div>
        </div>
      </div>
      <div class="feed-text">{html.escape(feed_post)}</div>
      <div class="article-card">
        <img src="{html.escape(cover_uri)}" alt="{html.escape(title, quote=True)}" />
        <div class="article-card-meta">
          <div class="article-card-title">{html.escape(title)}</div>
          <div class="article-card-lead">{html.escape(lead)}</div>
        </div>
      </div>
      <div class="panel">
        <h3>门禁指标</h3>
        <ul>
          <li>Copy Quality: {m.get('copy_quality_score')}/100</li>
          <li>Title: {m.get('title_len')}/{TITLE_MAX_HARD} | Lead: {m.get('lead_len')}/{LEAD_MAX_SOFT}</li>
          <li>Feed: {m.get('feed_post_len')}/{FEED_MAX_SOFT} | Body: {m.get('article_chars')} chars</li>
        </ul>
      </div>
      <div class="panel">
        <h3>Warnings</h3>
        <ul>{warnings_html}</ul>
      </div>
      <div class="panel">
        <h3>Red-Team Checks</h3>
        <ul>{red_items}</ul>
      </div>
    </div>
  </div>
  <div class="article-surface">
    <h1>{html.escape(title)}</h1>
    {article_body_html}
  </div>
</div>
</body>
</html>
"""


def readback_check(sent_title: str, editor_state: Dict[str, Any]) -> Dict[str, Any]:
    """Compare what we sent against what Weibo's editor actually holds."""
    url = str(editor_state.get("url") or "")
    observed_title = str(editor_state.get("title") or "").strip()
    body_len = int(editor_state.get("body_len") or 0)
    ok = bool(
        "card.weibo.com/article" in url
        and not editor_state.get("is_login_page")
        and (not observed_title or sent_title[:12] in observed_title)
        and body_len >= 100
    )
    return {
        "ok": ok,
        "url": url,
        "sent_title": sent_title,
        "observed_title": observed_title,
        "body_len": body_len,
        "has_cover": bool(editor_state.get("has_cover")),
        "cover_src": str(editor_state.get("cover_src") or ""),
        "img_count": int(editor_state.get("img_count") or 0),
    }
