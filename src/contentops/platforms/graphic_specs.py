"""Per-platform graphic delivery specifications.

Loads ``config/platforms/graphic-platforms.yaml`` and turns it into deterministic
shaping rules. Everything here is offline: no network, no credential, no host
startup. The module is deliberately separate from ``multichannel.py`` so that
"which platforms exist" and "what shape each platform wants" have one owner.

Accounting model
----------------
Two limit tiers per platform:

* ``*_hard`` - exceeding it is a **blocker**. The platform will truncate or the
  editor will refuse the body.
* ``*_soft`` - exceeding it is a **warning**. The draft is still valid, it is
  just off this project's editorial convention.

Collapsing those two into a single number is what made the previous
``PLATFORM_RULES`` tuple misleading: it reported a 50000-character WeChat body
limit against a project convention of a 25-character title, as if both had the
same authority. They do not.

Length counting
---------------
``weighted_len`` implements the one platform where plain ``len()`` is wrong: X
charges 2 for a CJK code point and 1 for a Latin code point inside its 280
budget. Every other platform here counts characters.
"""

from __future__ import annotations

import re
import sys
import unicodedata
from datetime import date
from functools import lru_cache
from html import escape, unescape
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlsplit

SPEC_RELATIVE = Path("config") / "platforms" / "graphic-platforms.yaml"
SCHEMA = "contentops.graphic-platforms/v1"

# One native project entrance per graphic platform. Route discovery and
# planning consume this catalog; existence is not live account authorization.
NATIVE_PROJECTS = {
    "wechat_article": ("gzh_deliver.py", "articles"),
    "zhihu": ("zhihu_deliver.py", "articles"),
    "csdn": ("csdn_deliver.py", "articles"),
    "juejin": ("juejin_deliver.py", "articles"),
    "toutiao": ("toutiao_deliver.py", "articles"),
    "weibo": ("weibo_deliver.py", "headline-article+feed"),
    "x": ("x_deliver.py", "short-form"),
}

# Fields a platform record must carry. Missing ones are a spec bug, not a
# runtime surprise, so they are checked once at load time.
REQUIRED_FIELDS = (
    "platform_id",
    "display_name",
    "registry_row",
    "strategy_platform",
    "pipeline",
    "native_format",
    "title_max_hard",
    "body_max_hard",
    "needs_cover",
    "channels",
)


class SpecError(RuntimeError):
    """The platform spec file is missing, malformed or internally inconsistent."""


def _project_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "config" / "registry" / "platforms.json").is_file():
            return parent
    return here.parents[3]


def spec_path() -> Path:
    return _project_root() / SPEC_RELATIVE


@lru_cache(maxsize=1)
def load_specs(path: Path | None = None) -> dict[str, Any]:
    """Read and sanity-check the platform spec once per process."""
    try:
        import yaml  # noqa: PLC0415 - optional at import time, required at load
    except ModuleNotFoundError as exc:  # pragma: no cover - environment guard
        raise SpecError(
            "PyYAML 未安装，无法读取平台规格表。请使用项目 venv 运行"
            "（.runtime/gzh-wf-venv/Scripts/python.exe）。"
        ) from exc

    path = path or spec_path()
    if not path.is_file():
        raise SpecError(f"平台规格表缺失：{path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise SpecError("平台规格表根节点必须是映射")
    if raw.get("schema") != SCHEMA:
        raise SpecError(f"平台规格表 schema 必须是 {SCHEMA}，实际 {raw.get('schema')!r}")

    rows = raw.get("platforms")
    if not isinstance(rows, list) or not rows:
        raise SpecError("平台规格表 platforms 必须是非空列表")

    seen: set[str] = set()
    platforms: dict[str, dict[str, Any]] = {}
    for row in rows:
        for field in REQUIRED_FIELDS:
            if field not in row:
                raise SpecError(f"平台记录缺少字段 {field}：{row.get('platform_id')!r}")
        pid = str(row["platform_id"])
        if pid in seen:
            raise SpecError(f"平台记录重复：{pid}")
        seen.add(pid)
        channels = row.get("channels") or []
        if not isinstance(channels, list) or not channels:
            raise SpecError(f"{pid} 没有任何投递通道")
        for ch in channels:
            if not ch.get("id") or not ch.get("kind"):
                raise SpecError(f"{pid} 的通道缺少 id/kind")
            if ch["kind"] not in ("api", "browser_bridge", "manual"):
                raise SpecError(f"{pid} 的通道 kind 只能是 api / browser_bridge / manual")
        platforms[pid] = row

    return {
        "schema": raw["schema"],
        "limits_policy": raw.get("limits_policy") or {},
        "platforms": platforms,
        "excluded": raw.get("excluded") or [],
    }


def platform_ids(*, registry_rows_only: bool = False) -> tuple[str, ...]:
    rows = load_specs()["platforms"]
    if registry_rows_only:
        return tuple(pid for pid, row in rows.items() if row["registry_row"])
    return tuple(rows)


def spec(platform_id: str) -> dict[str, Any]:
    rows = load_specs()["platforms"]
    if platform_id not in rows:
        raise KeyError(platform_id)
    return rows[platform_id]


def is_registry_row(platform_id: str) -> bool:
    return bool(spec(platform_id)["registry_row"])


def allowed_accounts(platform_id: str) -> list[str]:
    """Configured candidates only. X still requires identity resolution."""
    return list(spec(platform_id).get("allowed_accounts", []))


def channels(platform_id: str) -> list[dict[str, Any]]:
    return list(spec(platform_id)["channels"])


def compliance(platform_id: str) -> dict[str, Any]:
    """Return the platform's declared compliance and disclosure rules."""
    raw = spec(platform_id).get("compliance")
    return dict(raw) if isinstance(raw, dict) else {}


def rules_provenance(platform_id: str) -> dict[str, Any]:
    """Return provenance metadata (verified_at, review_due_at, source_urls)."""
    raw = spec(platform_id).get("rules_provenance")
    return dict(raw) if isinstance(raw, dict) else {}


def check_rule_freshness(*, as_of: date | str | None = None) -> dict[str, Any]:
    """Check whether any graphic platform rule entry is missing dates or past review_due_at."""
    today = (
        as_of if isinstance(as_of, date)
        else date.fromisoformat(str(as_of)) if as_of
        else date.today()
    )
    stale: list[dict[str, Any]] = []
    missing: list[str] = []
    entries: list[dict[str, Any]] = []
    for pid in platform_ids():
        prov = rules_provenance(pid)
        verified_at = str(prov.get("verified_at") or "").strip()
        review_due = str(prov.get("review_due_at") or "").strip()
        urls = [str(u) for u in (prov.get("source_urls") or []) if str(u).strip()]
        status = "CURRENT"
        if not verified_at or not review_due:
            status = "MISSING_PROVENANCE"
            missing.append(pid)
        else:
            try:
                due_date = date.fromisoformat(review_due)
                if today > due_date:
                    status = "REVIEW_DUE"
                    stale.append({"platform_id": pid, "verified_at": verified_at, "review_due_at": review_due})
            except ValueError:
                status = "INVALID_DATE"
                missing.append(pid)
        entries.append({
            "platform_id": pid,
            "status": status,
            "verified_at": verified_at,
            "review_due_at": review_due,
            "source_urls": urls,
        })
    return {
        "ok": not stale and not missing,
        "as_of": today.isoformat(),
        "stale": stale,
        "missing": missing,
        "entries": entries,
    }


def primary_channel(platform_id: str) -> str:
    """The channel shown in a receipt: the API path first, else the bridge.

    Receipts record the *intended* channel, never a claim that it was used. The
    dispatch result carries the truth about whether it worked.
    """
    chans = channels(platform_id)
    for ch in chans:
        if ch["kind"] == "manual":
            return str(ch["id"])
    for ch in chans:
        if ch["kind"] == "api":
            return str(ch["id"])
    return str(chans[0]["id"])


def requirements(platform_id: str) -> list[str]:
    """Union of everything any channel of this platform needs, deduplicated."""
    out: list[str] = []
    for ch in channels(platform_id):
        if ch.get("execution_status") in {"POLICY_HOLD", "UNVERIFIED_CANDIDATE"}:
            continue
        for item in ch.get("requires") or []:
            if item not in out:
                out.append(str(item))
    return out


def can_publish_via_api(platform_id: str) -> bool:
    return any(ch["kind"] == "api" and ch.get("execution_status") != "UNVERIFIED_CANDIDATE"
               for ch in channels(platform_id))


def weighted_len(text: str, platform_id: str) -> int:
    """Length as the platform's own counter would see it.

    Only X is weighted here. Every other platform in the spec counts code
    points, so ``len`` is correct and inventing a weight would be noise.
    """
    if platform_id != "x":
        return len(text)
    total = 0
    for ch in text:
        total += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return total


def visible_text_len(value: str) -> int:
    """Count user-visible prose in rendered HTML, ignoring markup and styles."""
    text = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", str(value or ""), flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", "", text)
    return len(unescape(text).strip())


def rules(platform_id: str) -> dict[str, Any]:
    """Normalised shaping rules, with defaults filled in."""
    row = spec(platform_id)
    return {
        "native_format": row["native_format"],
        "title_max_hard": int(row.get("title_max_hard") or 0),
        "title_max_soft": int(row.get("title_max_soft") or 0),
        "body_max_hard": int(row.get("body_max_hard") or 0),
        "body_max_soft": int(row.get("body_max_soft") or 0),
        "summary_max": int(row.get("summary_max") or 0),
        "needs_cover": bool(row.get("needs_cover")),
        "cover_ratio": str(row.get("cover_ratio") or "none"),
        "recommended_tags": int(row.get("recommended_tags") or 0),
    }


def shape(
    platform_id: str,
    title: str,
    body: str,
    *,
    use_pack_projection: bool = True,
) -> dict[str, Any]:
    """Shape one article into a platform's native form.

    Three conversions happen here, all deterministic and offline:

    1. **Format.** A ``markdown`` source is rendered to ``html`` for the
       platforms whose editor expects HTML, and flattened to plain text for the
       short-post platforms. Shipping raw Markdown to a platform declared as
       ``html`` was the old behaviour and it was simply wrong: the editor would
       show ``## heading`` as literal characters.
    2. **Title folding.** Short-post platforms have no title field, so the title
       is folded into the body head instead of being dropped.
    3. **Budget.** Over the hard limit the body is *condensed by sentence*, not
       cut mid-character. A post that ends in the middle of a sentence is a
       delivered defect, so the method used is reported back.

    Blocks are never silently swallowed: every rewording lands in ``blockers``
    or ``warnings`` so a human can see why the delivered text differs from the
    reviewed text.
    """
    r = rules(platform_id)
    fmt = (spec(platform_id).get("pack_projection") if use_pack_projection else None) or r["native_format"]
    blockers: list[str] = []
    warnings: list[str] = []

    title = (title or "").strip()
    body = (body or "").strip()
    source_format = _detect_format(body)

    if fmt == "text":
        # Short-post platforms have no title field at all. Fold the title into
        # the body head so the meaning survives, then drop the title.
        body = _to_plain_text(body, source_format, blockers)
        if title and not body.startswith(title):
            body = f"{title} {body}".strip() if body else title
        title = ""
    elif fmt == "html" and source_format == "markdown":
        body = _markdown_to_html(body, warnings, report_native_links=(platform_id == "wechat_article"))
    elif fmt == "markdown" and source_format == "html":
        warnings.append("HTML_SOURCE_FOR_MARKDOWN_TARGET:未做反向转换，保留原文")

    title_len = weighted_len(title, platform_id)
    if r["title_max_hard"] and title_len > r["title_max_hard"]:
        blockers.append(f"TITLE_OVER_HARD:{title_len}>{r['title_max_hard']}")
    elif r["title_max_soft"] and title_len > r["title_max_soft"]:
        warnings.append(f"TITLE_OVER_SOFT:{title_len}>{r['title_max_soft']}")

    method = "as_is"
    body_len = visible_text_len(body) if platform_id == "wechat_article" else weighted_len(body, platform_id)
    if r["body_max_hard"] and body_len > r["body_max_hard"]:
        condensed, method = _condense(body, r["body_max_hard"], platform_id)
        blockers.append(
            f"BODY_OVER_HARD:{body_len}>{r['body_max_hard']}"
        )
        blockers.append(f"BODY_REWRITTEN:{method}:{body_len}->{weighted_len(condensed, platform_id)}")
        body = condensed
        body_len = visible_text_len(body) if platform_id == "wechat_article" else weighted_len(body, platform_id)
    elif r["body_max_soft"] and body_len > r["body_max_soft"]:
        warnings.append(f"BODY_OVER_SOFT:{body_len}>{r['body_max_soft']}")

    return {
        "platform_id": platform_id,
        "native_format": fmt,
        "source_format": source_format,
        "title": title,
        "body": body,
        "title_len": title_len,
        "body_len": body_len,
        "budget_method": method,
        "blockers": blockers,
        "warnings": warnings,
    }


_SENTENCE_END = "。！？!?；;…\n"


def _split_sentences(text: str) -> list[str]:
    """Split on sentence terminators, keeping the terminator with its sentence."""
    out: list[str] = []
    buf: list[str] = []
    for ch in text:
        buf.append(ch)
        if ch in _SENTENCE_END:
            sentence = "".join(buf).strip()
            if sentence:
                out.append(sentence)
            buf = []
    tail = "".join(buf).strip()
    if tail:
        out.append(tail)
    return out


def _condense(body: str, budget: int, platform_id: str) -> tuple[str, str]:
    """Fit ``body`` into ``budget`` by whole sentences, then hard-cut as a last resort.

    Whole-sentence condensation is the difference between an X post that reads
    like a summary and one that stops mid-word. If not even the first sentence
    fits, there is nothing to condense and a character cut is the only honest
    option, so that is reported as its own method.
    """
    sentences = _split_sentences(body)
    if not sentences:
        return "", "empty"

    kept: list[str] = []
    used = 0
    for sentence in sentences:
        cost = weighted_len(sentence, platform_id)
        separator = 1 if kept else 0
        if used + separator + cost > budget:
            break
        kept.append(sentence)
        used += separator + cost

    if kept:
        out = " ".join(kept)
        if len(kept) < len(sentences):
            ellipsis = "…"
            if weighted_len(out, platform_id) + weighted_len(ellipsis, platform_id) <= budget:
                out += ellipsis
        return out, "sentence_condense"

    return _truncate(body, budget, platform_id), "char_truncate"


def _truncate(body: str, budget: int, platform_id: str) -> str:
    out: list[str] = []
    used = 0
    for ch in body:
        cost = weighted_len(ch, platform_id)
        if used + cost > budget:
            break
        out.append(ch)
        used += cost
    return "".join(out)


# re.M is required: these patterns are used both with .match() per line and with
# .sub() over the whole body. Without it, .sub() only rewrote the first line, so
# a flattened Weibo post still carried literal "## " markers and repeated its
# own title. Found by running the real bundle, not by reading the code.
_MD_HEADING = re.compile(r"^(#{1,6})\s+(.*)$", re.M)
_MD_BULLET = re.compile(r"^\s*[-*+]\s+(.*)$", re.M)
_MD_ORDERED = re.compile(r"^\s*\d+[.)]\s+(.*)$", re.M)
_MD_CODE_FENCE = re.compile(r"^```(.*)$")
_MD_INLINE_CODE = re.compile(r"`([^`]+)`")


# This is the existing lightweight shaper, not a CommonMark implementation.
# Accept ordinary inline Markdown citations, including one nested URL pair.
_LINK = r"(?<![!\\])\[(?P<label>[^\[\]\n]+)\]\((?P<dest>[^()\n]*(?:\([^()\n]*\)[^()\n]*)*)\)"
_AUTOLINK = r"<(?P<auto>https?://[^<>\s]+)>"
_INLINE = re.compile(r"\x60(?P<code>[^\x60]+)\x60|\*\*(?P<bold>[^*\n]+)\*\*|" + _LINK + "|" + _AUTOLINK, re.I)
_LINK_LIKE = re.compile(r"(?<![!\\])\[[^\]\n]+\]\(")
# Match well-formed, known presentation tags only. A less-than sign in
# prose (1<2, x<y), not an HTML token, must never start a destructive span.
_TAG_NAME = r"(?:p|div|h[1-6]|ul|ol|li|br|b|strong|i|em|span|code|pre|a|blockquote|table|thead|tbody|tr|th|td|hr|img|del|s|sub|sup|figure|figcaption)"
_TAG = re.compile(r"</?(?P<tag>" + _TAG_NAME
                  + r""")(?=[\s/>])(?:\s+[A-Za-z_:][-\w.:]*\s*=\s*(?:"[^"]*"|'[^']*'|[^\s"'=<>]+))*\s*/?>""",
                  re.I)
_NON_TEXT_HTML = re.compile(r"<(script|style)(?=[\s>])[^>]*>.*?(?:</\1\s*>|\Z)", re.I | re.S)
_MATH_BLOCK = re.compile(r"^\s*\$\$|\\\[|\\begin\{|<math(?:\s|>)", re.M | re.I)


def _detect_format(body: str) -> str:
    if re.search(r"^#{1,6}\s", body, re.M) or re.search(r"^\x60{3}", body, re.M):
        return "markdown"
    if re.search(r"<(p|div|h[1-6]|ul|ol|li|br)\b", body, re.I):
        return "html"
    if _LINK_LIKE.search(body) or re.search(_AUTOLINK, body, re.I):
        return "markdown"
    return "text"


def _escape_html(text: str) -> str:
    return escape(text, quote=False)


def _link_destination(destination: str) -> str | None:
    url = unescape(destination.strip())
    if url.startswith("<") and url.endswith(">"):
        url = url[1:-1]
    if not url or any(c.isspace() or ord(c) < 32 or ord(c) == 127 or c in '<>"\\'
                      for c in url):
        return None
    try:
        parsed = urlsplit(url)
        parsed.port  # Reject malformed explicit ports as well.
    except ValueError:
        return None
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname
            or parsed.username is not None or parsed.password is not None):
        return None
    return url


def _inline(text: str, warnings: list[str], *, report_native_links: bool) -> str:
    parts: list[str] = []
    offset = 0

    def emit_text(segment: str) -> None:
        if _LINK_LIKE.search(segment):
            warnings.append("HTML_LINK_DEGRADED:复杂引用保留为文本，需编辑复核")
        parts.append(_escape_html(segment))

    for match in _INLINE.finditer(text):
        emit_text(text[offset:match.start()])
        if match.group("code") is not None:
            parts.append(f"<code>{_escape_html(match.group('code'))}</code>")
        elif match.group("bold") is not None:
            inner = _inline(match.group("bold"), warnings, report_native_links=report_native_links)
            parts.append(f"<strong>{inner}</strong>")
        else:
            auto = match.group("auto")
            label = _escape_html(unescape(auto or match.group("label")))
            url = _link_destination(auto or match.group("dest"))
            if url is None:
                warnings.append("HTML_LINK_DEGRADED:无效、非公开网页或不支持的来源链接未激活")
                parts.append(f"{label}（来源链接未激活，请核对原稿）")
            else:
                parts.append(f'<a href="{escape(url, quote=True)}">{label}</a>')
                if report_native_links:
                    # A file can preserve an offline citation while the
                    # native editor can still remove or refuse an outer link.
                    warnings.append("WECHAT_NATIVE_LINKS_UNVERIFIED:仅本地可点，原生外链需人工复核")
                    if auto is None:
                        parts.append(f" <span>（来源：{_escape_html(url)}）</span>")
        offset = match.end()
    emit_text(text[offset:])
    return "".join(parts)


# Citation syntax/destination policy from #337; not a full Markdown parser.
_LINK = r"(?<![!\\])\[(?P<label>[^\[\]\n]+)\]\((?P<dest>[^()\n]*(?:\([^()\n]*\)[^()\n]*)*)\)"
_AUTOLINK = r"<(?P<auto>https?://[^<>\s]+)>"
_CITATION_TOKEN = re.compile(
    r"(?<!`)(?P<ticks>`+)(?!`)(?P<code>[^\n]*?)(?<!`)(?P=ticks)(?!`)|" + _LINK + "|" + _AUTOLINK,
    re.I,
)
_CITATION_START = re.compile(r"(?<![!\\])\[[^\]\n]+\]\(")


def render_inline_citations(text: str, warnings: list[str], *, platform_id: str) -> str:
    """Render just citations in an already bounded text line, never raw HTML."""
    parts: list[str] = []
    offset = 0

    def emit_text(segment: str) -> None:
        if _CITATION_START.search(segment):
            warnings.append("HTML_LINK_DEGRADED:复杂来源引用保留为文本，请编辑复核")
        parts.append(escape(segment))

    for match in _CITATION_TOKEN.finditer(text):
        emit_text(text[offset:match.start()])
        if match.group("code") is not None:
            parts.append(escape(match.group()))
        else:
            auto = match.group("auto")
            label = escape(unescape(auto or match.group("label")))
            url = _link_destination(auto or match.group("dest"))
            if url is None:
                # Preserve the original reference so the editor can correct it.
                parts.append(escape(match.group()))
                warnings.append("HTML_LINK_DEGRADED:不支持的来源引用保留为文本，未生成可点击链接")
            else:
                parts.append(f'<a href="{escape(url)}">{label}</a>')
                if platform_id == "wechat_article":
                    warnings.append("WECHAT_NATIVE_LINKS_UNVERIFIED:本地可点；请在公众号编辑器复核外链")
                    if auto is None:
                        parts.append(f" <span>（来源：{escape(url)}）</span>")
                elif platform_id == "toutiao":
                    warnings.append(
                        "TOUTIAO_NATIVE_LINKS_UNVERIFIED:站内文章链接与扩展外链须在头条编辑器分别核对"
                    )
        offset = match.end()
    emit_text(text[offset:])
    return "".join(parts)


def html_source_fence(lines: list[str], start: int) -> tuple[int, str] | None:
    """Return the inclusive closing index (or end of input) and fence info."""
    opening = re.fullmatch(r" {0,3}(`{3,}|~{3,})(.*)", lines[start].removesuffix("\r"))
    if opening is None:
        return None
    marker, info = opening.groups()
    closing = re.compile(r" {0,3}" + marker[0] + r"{" + str(len(marker)) + r",}[ \t]*")
    end = start + 1
    while end < len(lines) and not closing.fullmatch(lines[end].removesuffix("\r")):
        end += 1
    return end, info


_SOURCE_QUOTE = re.compile(r" {0,3}>[ \t]?(.*)")


def html_source_quote(lines: list[str], start: int) -> tuple[int, list[str], bool] | None:
    """Identify consecutive quote lines; flag nested quotes and quoted fences."""
    end, quoted = start, []
    while end < len(lines):
        match = _SOURCE_QUOTE.fullmatch(lines[end])
        if not match:
            break
        quoted.append(match.group(1))
        end += 1
    if not quoted:
        return None
    complex_quote = any(line.startswith(("    ", "\t")) or
                        re.match(r"\s*(?:>|`{3,}|~{3,})", line) for line in quoted)
    return end, quoted, complex_quote


def render_author_html_claim(text: str, warnings: list[str], *, platform_id: str) -> str:
    """Preserve the author review's exact claim layout while making citations reviewable."""
    first_source_line = next((line for line in text.split("\n") if line.strip()), "")
    lines = text.strip().split("\n")
    parts: list[str] = []
    i = 0
    while i < len(lines):
        # Keep the historically trimmed boundary, but don't turn an indented
        # sample on the first source line into an active citation after trim.
        original_line = first_source_line if i == 0 else lines[i]
        if original_line.startswith(("    ", "\t")):
            parts.append(escape(lines[i]))
            i += 1
            continue
        fence = html_source_fence(lines, i)
        if fence is not None:
            end, _ = fence
            parts.extend(map(escape, lines[i:end + 1]))
            i = end + 1
            continue
        quote = html_source_quote(lines, i)
        end, complex_quote = (quote[0], quote[2]) if quote else (i + 1, False)
        for line in lines[i:end]:
            parts.append(escape(line) if complex_quote else
                         render_inline_citations(line, warnings, platform_id=platform_id))
        i = end
    return "<p>" + "<br>".join(parts) + "</p>"


def _markdown_to_html(body: str, warnings: list[str], *, report_native_links: bool = False) -> str:
    """Render the existing narrow Markdown subset plus safe inline citations."""
    lines = body.splitlines()
    out: list[str] = []
    list_kind: str | None = None
    in_code = False
    inline_warnings: list[str] = []

    def inline(text: str) -> str:
        return _inline(text, inline_warnings, report_native_links=report_native_links)

    def close_list() -> None:
        nonlocal list_kind
        if list_kind:
            out.append(f"</{list_kind}>")
            list_kind = None

    for raw in lines:
        fence = _MD_CODE_FENCE.match(raw.strip())
        if fence:
            if in_code:
                out.append("</code></pre>")
                in_code = False
            else:
                close_list()
                lang = fence.group(1).strip()
                cls = f' class="language-{lang}"' if re.fullmatch(r"[A-Za-z0-9_+-]{1,32}", lang) else ""
                out.append(f"<pre><code{cls}>")
                in_code = True
            continue
        if in_code:
            out.append(_escape_html(raw))
            continue

        if not raw.strip():
            close_list()
            continue

        heading = _MD_HEADING.match(raw)
        if heading:
            close_list()
            level = len(heading.group(1))
            out.append(f"<h{level}>{inline(heading.group(2).strip())}</h{level}>")
            continue

        bullet = _MD_BULLET.match(raw)
        ordered = _MD_ORDERED.match(raw)
        if bullet or ordered:
            want = "ul" if bullet else "ol"
            if list_kind != want:
                close_list()
                out.append(f"<{want}>")
                list_kind = want
            text = (bullet or ordered).group(1).strip()
            out.append(f"<li>{inline(text)}</li>")
            continue

        close_list()
        out.append(f"<p>{inline(raw.strip())}</p>")

    close_list()
    if in_code:
        out.append("</code></pre>")
    warnings.extend(dict.fromkeys(inline_warnings))
    return "\n".join(out)


def _to_plain_text(body: str, source_format: str, blockers: list[str]) -> str:
    """Flatten presentation without interpreting comparison operators as tags."""
    lines: list[str] = []
    in_fence = False
    for line in body.splitlines():
        if _MD_CODE_FENCE.match(line.strip()) and line.strip().startswith("\x60\x60\x60"):
            if not in_fence:
                if "PLAIN_TEXT_CODE_REMOVED:代码段需编辑确认或等义改写" not in blockers:
                    blockers.append("PLAIN_TEXT_CODE_REMOVED:代码段需编辑确认或等义改写")
            in_fence = not in_fence
        elif not in_fence:
            lines.append(line)
    text = "\n".join(lines)
    if _MATH_BLOCK.search(text):
        blockers.append("PLAIN_TEXT_MATH_REVIEW:公式未原生渲染，请核对或提供等义表达")
    text = _MD_HEADING.sub(lambda m: m.group(2).strip(), text)
    text = _MD_BULLET.sub(lambda m: m.group(1).strip(), text)
    text = _MD_ORDERED.sub(lambda m: m.group(1).strip(), text)

    def flatten(chunk: str) -> str:
        chunk, removed = _NON_TEXT_HTML.subn(" ", chunk)
        block = "PLAIN_TEXT_HTML_BLOCK_REVIEW:原 HTML 块的结构或素材需编辑确认"
        if removed and block not in blockers:
            blockers.append(block)
        closed = {m.group("tag").casefold() for m in _TAG.finditer(chunk)
                  if m.group().startswith("</")}

        def remove_tag(match: re.Match[str]) -> str:
            tag = match.group("tag").casefold()
            if source_format == "html" or tag in closed or tag in {"br", "hr", "img"}:
                if tag in {"pre", "table", "img"}:
                    if block not in blockers:
                        blockers.append(block)
                return " " if tag in {"p", "div", "br", "li", "hr", "tr"} else ""
            return match.group()

        stripped = _TAG.sub(remove_tag, chunk).replace("**", "")
        return unescape(stripped) if source_format == "html" else stripped

    # Protect literal code spans (< tokens are data in this context).
    text = "".join(part if i % 2 else flatten(part)
                   for i, part in enumerate(_MD_INLINE_CODE.split(text)))
    text = text.replace("\x60", "")
    parts = [p.strip() for p in re.split(r"\s{2,}|\n+", text) if p.strip()]
    return " ".join(parts)


def capability_matrix() -> list[dict[str, Any]]:
    """One row per graphic platform: shape, channels, what it still needs."""
    rows: list[dict[str, Any]] = []
    for pid in platform_ids():
        row = spec(pid)
        r = rules(pid)
        rows.append(
            {
                "platform_id": pid,
                "display_name": row["display_name"],
                "registry_row": row["registry_row"],
                "native_format": r["native_format"],
                "title_max_hard": r["title_max_hard"],
                "body_max_hard": r["body_max_hard"],
                "needs_cover": r["needs_cover"],
                "cover_ratio": r["cover_ratio"],
                "recommended_tags": r["recommended_tags"],
                "channels": [ch["id"] for ch in channels(pid)],
                "api_publish_path": can_publish_via_api(pid),
                "external_draft_supported": any(ch.get("draft_only") for ch in channels(pid)),
                "primary_channel": primary_channel(pid),
                "requires": requirements(pid),
                "compliance": compliance(pid),
                "rules_provenance": rules_provenance(pid),
                "note": str(row.get("note") or ""),
            }
        )
    return rows


def main(argv: Iterable[str] | None = None) -> int:
    """Tiny operator entry point: ``python -m ... graphic_specs [--json]``."""
    import json

    args = list(argv or sys.argv[1:])
    as_json = "--json" in args
    matrix = capability_matrix()
    if as_json:
        print(json.dumps({"platforms": matrix, "excluded": load_specs()["excluded"]},
                         ensure_ascii=False, indent=2))
        return 0
    print(f"{'platform':16} {'reg':4} {'fmt':9} {'title':>6} {'body':>7} {'cover':>6}  channels")
    for row in matrix:
        print(
            f"{row['platform_id']:16} {'Y' if row['registry_row'] else '-':4}"
            f" {row['native_format']:9} {row['title_max_hard']:>6} {row['body_max_hard']:>7}"
            f" {row['cover_ratio']:>6}  {', '.join(row['channels'])}"
        )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
