"""Per-platform content audit: the part that is not about length.

Length limits were the only per-platform rule this project had, which meant four
platforms received byte-identical bodies and every one of them carried zero tags.
That is not "optimised per platform", it is one draft shipped four times.

This module adds the checks that actually differ by platform, all offline and
deterministic:

* **Topic coverage** - the title declares the topic; if the body never uses the
  title's own key terms, the article will not rank on that topic. Derived from
  the text itself, so it needs no keyword plan and no LLM.
* **Tag suggestions** - every platform in the spec recommends 2-6 tags and the
  pack reported ``TAGS_BELOW_RECOMMENDED`` for five of them. Tags are extracted
  from the body by n-gram frequency with an explicit stop-word list.
* **Digest** - WeChat and Toutiao want a short summary; the spec carried
  ``summary_max`` but nothing produced one.
* **Code fences** - CSDN and Juejin render fenced blocks with the language
  badge; an unlabelled fence becomes a grey box and breaks the article's
  technical credibility.

Design note: nothing here rewrites the article. It measures, proposes tags and
records findings, because silently rewriting the author's prose is how a
delivery pipeline starts shipping text nobody reviewed.
"""

from __future__ import annotations

import re
from typing import Any, Iterable

# Words that carry no topic signal. Kept small and explicit on purpose: a long
# opaque stop-word list is unreviewable, and for Chinese n-grams the most common
# errors are function words and connectives, which are easy to enumerate.
STOPWORDS: frozenset[str] = frozenset(
    """
    这个 那个 这些 那些 我们 你们 他们 它们 自己 什么 怎么 为什么 因为 所以 但是 如果
    而且 或者 以及 并且 然后 现在 刚才 已经 可以 应该 需要 必须 不是 就是 还是 只是
    非常 特别 十分 比较 更加 最为 一直 始终 总是 经常 有时 偶尔 从未 从来
    通过 关于 对于 由于 根据 按照 依照 基于 针对 除了 包括 例如 比如 就像 如同
    一下 一些 一种 一样 一起 有一点 有点 有些 有的 这样 那样 怎样 如何 是否
    上面 下面 前面 后面 里面 外面 之间 之中 之后 之前 之后 其中 其他 其它
    这里 那里 哪里 每个 各个 任何 所有 全部 整个 部分 大量 少量
    可以 能够 可能 或许 也许 大概 大约 左右 等等 之类 云云
    时候 时间 地方 东西 事情 问题 情况 方面 方式 方法 过程 结果 原因
    the and for that with from this are was were has have had not but you your
    """.split()
)

CJK_RUN = re.compile(r"[\u4e00-\u9fff]{2,}")
LATIN_WORD = re.compile(r"[A-Za-z][A-Za-z0-9_+#.-]{2,}")
CODE_FENCE = re.compile(r"^```([A-Za-z0-9_+-]*)\s*$", re.M)
MD_NOISE = re.compile(r"```.*?```|`[^`]*`|!\[[^\]]*\]\([^)]*\)|\[[^\]]*\]\([^)]*\)", re.S)

# Shared high-frequency AI filler/cliché phrases used across the Chinese graphic
# platforms. Individual platforms compose their own rule list by calling
# ``compose_ai_cliches(extra)`` instead of duplicating this core list.
SHARED_AI_CLICHES: tuple[str, ...] = (
    "综上所述",
    "总而言之",
    "值得注意的是",
    "随着人工智能的飞速发展",
    "赋能",
    "抓手",
)


def compose_ai_cliches(
    extra: Iterable[str] = (),
    *,
    include: Iterable[str] = SHARED_AI_CLICHES,
) -> tuple[str, ...]:
    """Build an order-preserving, deduplicated AI cliché tuple."""
    seen: set[str] = set()
    out: list[str] = []
    for phrase in (*include, *extra):
        if phrase and phrase not in seen:
            seen.add(phrase)
            out.append(phrase)
    return tuple(out)


def find_ai_cliches(
    text: str,
    phrases: Iterable[str] = SHARED_AI_CLICHES,
) -> list[str]:
    """Return all cliché phrases occurring in ``text`` in rule order."""
    haystack = text or ""
    return [phrase for phrase in phrases if phrase in haystack]


# An n-gram that starts or ends with one of these is a fragment of a sentence,
# not a term: "管它的边" and "它的边界" are both pieces of "接管它的边界". Observing
# the first real run of this module produced exactly those two as tags.
PARTICLES = "的了和与及或在是有也就都而之为对把被从向于着过很更最又还再"


def _overlaps(a: str, b: str, minimum: int = 3) -> bool:
    """True when ``a`` and ``b`` share a contiguous run of ``minimum`` characters."""
    if a == b:
        return True
    shorter, longer = (a, b) if len(a) <= len(b) else (b, a)
    if shorter in longer:
        return True
    if len(shorter) < minimum:
        return False
    for size in range(len(shorter), minimum - 1, -1):
        for start in range(len(shorter) - size + 1):
            if shorter[start:start + size] in longer:
                return True
    return False


def _is_fragment(gram: str) -> bool:
    """Reject sentence pieces masquerading as terms.

    A particle at either end ("它的边界", "管它的边") marks a cut through a phrase.
    A particle in the middle ("管它的边" -> 的 at index 2) is the same problem seen
    from the other side: real Chinese terms almost never contain 的/了/和
    internally, while sliding n-grams over a sentence almost always do.
    """
    if not gram:
        return False
    if gram[0] in PARTICLES or gram[-1] in PARTICLES:
        return True
    return any(ch in PARTICLES for ch in gram[1:-1])


def _strip_markup(text: str) -> str:
    text = MD_NOISE.sub(" ", text)
    text = re.sub(r"^[#>\-\*\+\d.\s]+", " ", text, flags=re.M)
    return text


def _ngrams(run: str, sizes: Iterable[int] = (2, 3, 4)) -> Iterable[str]:
    for size in sizes:
        if len(run) < size:
            continue
        for start in range(len(run) - size + 1):
            gram = run[start:start + size]
            if gram in STOPWORDS or _is_fragment(gram):
                continue
            yield gram


_COVERED_SUBSTR_MAX_LEN = 16


def _keyword_scores_from_clean(clean: str) -> dict[str, float]:
    counts: dict[str, int] = {}

    for run in CJK_RUN.findall(clean):
        for gram in _ngrams(run):
            counts[gram] = counts.get(gram, 0) + 1
    for word in LATIN_WORD.findall(clean):
        lowered = word.lower()
        if lowered in STOPWORDS:
            continue
        counts[lowered] = counts.get(lowered, 0) + 1

    scored: dict[str, float] = {}
    for gram, count in counts.items():
        if count < 2 and len(gram) < 3:
            # A single occurrence of a 2-gram is noise, not a topic.
            continue
        length = len(gram)
        scored[gram] = count * (1.0 + 0.35 * max(0, length - 2))

    # Drop fragments fully contained in a stronger, longer candidate.
    # Because ``ranked`` is sorted by descending score (then descending length),
    # every already-kept token has ``other_score >= score`` and a distinct key.
    # Containment therefore reduces to O(1) lookup against proper substrings
    # (len >= 2) of kept tokens up to _COVERED_SUBSTR_MAX_LEN, plus a tiny
    # exact fallback list for rare >16-char identifiers.
    ranked = sorted(scored.items(), key=lambda kv: (-kv[1], -len(kv[0])))
    kept: dict[str, float] = {}
    covered_substrings: set[str] = set()
    kept_long: list[str] = []
    for gram, score in ranked:
        if gram in covered_substrings or (
            kept_long and any(gram in other for other in kept_long)
        ):
            continue
        kept[gram] = score
        length = len(gram)
        if length <= _COVERED_SUBSTR_MAX_LEN:
            for size in range(2, length):
                for start in range(length - size + 1):
                    covered_substrings.add(gram[start:start + size])
        else:
            kept_long.append(gram)
    return kept


def keyword_scores(text: str) -> dict[str, float]:
    """Score candidate topic terms in ``text``.

    Longer n-grams win ties because in Chinese a 3- or 4-gram is far more likely
    to be a real term ("混合专家模型") than a 2-gram fragment ("合专"). The score
    therefore multiplies frequency by a mild length bonus.
    """
    return _keyword_scores_from_clean(_strip_markup(text))


def _suggest_tags_from_scores(
    title_scores: dict[str, float],
    body_scores: dict[str, float],
    limit: int,
) -> list[str]:
    merged: dict[str, float] = {}
    for gram, score in body_scores.items():
        merged[gram] = score
    for gram, score in title_scores.items():
        # A term the author put in the title is a deliberate topic signal.
        merged[gram] = merged.get(gram, 0.0) + score * 2.0

    ranked = sorted(merged.items(), key=lambda kv: (-kv[1], -len(kv[0])))
    tags: list[str] = []
    for gram, _score in ranked:
        # Reject fragments of a term already kept, and anything sharing a long
        # run with it. Without this, "接管它的边界" yields both "管它的边" and
        # "它的边界" as separate tags.
        if any(_overlaps(gram, existing) for existing in tags):
            continue
        tags.append(gram)
        if len(tags) >= limit:
            break
    return tags


def suggest_tags(title: str, body: str, limit: int) -> list[str]:
    """Pick up to ``limit`` topic tags, title terms first."""
    return _suggest_tags_from_scores(keyword_scores(title), keyword_scores(body), limit)


def _build_digest_from_clean(plain_stripped: str, max_chars: int) -> str:
    if max_chars <= 0:
        return ""
    plain = " ".join(plain_stripped.split())
    if len(plain) <= max_chars:
        return plain
    cut = plain[:max_chars]
    for sep in ("。", "！", "？", "；", ".", "!", "?", ";"):
        pos = cut.rfind(sep)
        if pos >= max_chars * 0.5:
            return cut[: pos + 1]
    return cut.rstrip() + "…"


def build_digest(body: str, max_chars: int) -> str:
    """First sentences of the lede, trimmed to ``max_chars``."""
    if max_chars <= 0:
        return ""
    return _build_digest_from_clean(_strip_markup(body), max_chars)


def unlabelled_code_fences(body: str) -> int:
    """Count opening fenced code blocks that carry no language tag."""
    in_fence = False
    bare = 0
    for match in CODE_FENCE.finditer(body):
        if not in_fence:
            in_fence = True
            if not match.group(1).strip():
                bare += 1
        else:
            in_fence = False
    return bare


def _title_terms_missing_from_clean(
    title_scores: dict[str, float],
    body_clean: str,
    limit: int = 3,
) -> list[str]:
    body_lower = body_clean.lower()
    missing: list[str] = []
    for term, _score in sorted(
        title_scores.items(), key=lambda kv: (-kv[1], -len(kv[0]))
    ):
        if term.lower() not in body_lower:
            missing.append(term)
        if len(missing) >= limit:
            break
    return missing


def title_terms_missing_from_body(title: str, body: str, limit: int = 3) -> list[str]:
    """Title terms the body never uses again.

    Case-insensitive on purpose: the first real run reported ``easel`` missing
    from a body that says ``Easel`` four times. A check that fires on casing is
    noise, and noise in a warning list trains people to ignore the list.
    """
    return _title_terms_missing_from_clean(keyword_scores(title), _strip_markup(body), limit)


#: Machine-readable governance fields / enums that belong strictly in JSON
#: receipts and internal gates — never in reader-facing article prose.
INTERNAL_METADATA_BLOCKER_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("production_ready", re.compile(r"\bproduction_ready\s*[:=]\s*(?:true|false)\b", re.IGNORECASE)),
    ("publish_authorized", re.compile(r"\bpublish_authorized\s*[:=]\s*(?:true|false)\b", re.IGNORECASE)),
    ("contentops_schema", re.compile(r"\bcontentops\.[a-z0-9._-]+/v\d+\b", re.IGNORECASE)),
    ("internal_gate_enum", re.compile(r"\b(?:DRAFT_ONLY|MANUAL_ONLY|STATIC_VERIFIED|BODY_OVER_HARD_LIMIT)\b")),
    ("host_windows_path", re.compile(r"(?<!\w)[A-Za-z]:\\(?:Projects|Users|Caches|Toolchains)\\")),
)

#: Legal/audit disclaimer phrasing that hurts reader experience in technical
#: learning articles. Surface as warnings so writers replace or drop them.
INTERNAL_DISCLAIMER_WARNING_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("static_verification_note", re.compile(r"源码静态核验编写")),
    ("no_production_claim", re.compile(r"未宣称真实生产环境")),
    ("online_sla_disclaimer", re.compile(r"线上\s*SLA", re.IGNORECASE)),
    ("no_external_call_note", re.compile(r"未触发真实外部模型调用")),
    ("local_only_reference", re.compile(r"(?:我本地的|本地.{0,20}(?:源码|仓库|项目))")),
)

_URL_RE = re.compile(r"https?://[^\s)\]>\"'`]+")


def _extract_urls(text: str) -> list[str]:
    seen: list[str] = []
    for raw in _URL_RE.findall(text or ""):
        cleaned = raw.rstrip(".,;:。，；：")
        if cleaned and cleaned not in seen:
            seen.append(cleaned)
    return seen


def audit_reference_link_parity(master_text: str, target_text: str) -> dict[str, Any]:
    """Check that authoritative URLs present in the master article are kept in adaptations.

    Prevents platform rewrites from silently dropping source links readers rely on.
    """
    master_urls = _extract_urls(master_text)
    target_urls = set(_extract_urls(target_text))
    missing = [u for u in master_urls if u not in target_urls]
    return {
        "master_urls": master_urls,
        "missing_urls": missing,
        "ok": not missing,
    }


def find_internal_metadata_leaks(text: str) -> dict[str, list[str]]:
    """Detect internal governance fields or legal disclaimers leaked into copy.

    Returns ``{"blockers": [...], "warnings": [...]}`` with stable codes.
    """
    src = text or ""
    blockers: list[str] = []
    warnings: list[str] = []
    for label, pattern in INTERNAL_METADATA_BLOCKER_PATTERNS:
        if pattern.search(src):
            blockers.append(f"INTERNAL_METADATA_LEAK:{label}")
    for label, pattern in INTERNAL_DISCLAIMER_WARNING_PATTERNS:
        if pattern.search(src):
            warnings.append(f"INTERNAL_DISCLAIMER_TONE:{label}")
    return {"blockers": blockers, "warnings": warnings}


def audit(platform_id: str, title: str, body: str, *, rules: dict[str, Any]) -> dict[str, Any]:
    """Run every per-platform content check and return findings.

    ``rules`` is the normalised dict from ``graphic_specs.rules()`` so this
    module never re-reads the spec file and stays a pure function of its inputs.
    """
    blockers: list[str] = []
    warnings: list[str] = []

    recommended = int(rules.get("recommended_tags") or 0)
    summary_max = int(rules.get("summary_max") or 0)

    need_body_clean = bool(recommended or summary_max or title)
    body_clean = _strip_markup(body) if need_body_clean else ""
    title_scores = keyword_scores(title) if title else {}

    if recommended:
        body_scores = _keyword_scores_from_clean(body_clean)
        tags = _suggest_tags_from_scores(title_scores, body_scores, recommended)
        if len(tags) < recommended:
            warnings.append(f"TAGS_EXTRACTED_BELOW_RECOMMENDED:{len(tags)}<{recommended}")
    else:
        tags = []

    digest = _build_digest_from_clean(body_clean, summary_max) if summary_max else ""

    if title:
        missing = _title_terms_missing_from_clean(title_scores, body_clean)
        if missing:
            warnings.append("TITLE_TERM_ABSENT_FROM_BODY:" + ",".join(missing))

    if platform_id in ("csdn", "juejin"):
        bare = unlabelled_code_fences(body)
        if bare:
            warnings.append(f"CODE_FENCE_WITHOUT_LANGUAGE:{bare}")

    # Juejin requires a category and at least one tag before an article can be
    # submitted at all; the bridge CLI has no flag for either, so this must be a
    # pre-flight finding rather than a silent gap.
    if platform_id == "juejin" and len(tags) < 1:
        blockers.append("CATEGORY_AND_TAG_REQUIRED")

    leaks = find_internal_metadata_leaks(body)
    blockers.extend(leaks["blockers"])
    warnings.extend(leaks["warnings"])

    return {
        "platform_id": platform_id,
        "suggested_tags": tags,
        "digest": digest,
        "digest_len": len(digest),
        "blockers": blockers,
        "warnings": warnings,
    }


def audit_copy_style(
    text: str,
    *,
    account_slug: str = "",
    extra_cliches: Iterable[str] = (),
    copy_format: str = "article",
    root: Any = None,
) -> dict[str, Any]:
    """Unified copy-style & de-AI diagnostic across all 7 graphic platforms.

    Combines ``SHARED_AI_CLICHES``, account-level ``banned_tones`` from
    ``style_samples``, ``copy_quality.diagnose(format=copy_format)``, and
    ``find_internal_metadata_leaks``. Read-only advisory output; never rewrites
    user copy or approves delivery.
    """
    from contentops.workflow import copy_quality
    from contentops.workflow.style_samples import banned_phrases

    account_banned = (
        banned_phrases(account_slug, root=root)
        if account_slug and root is not None
        else banned_phrases(account_slug) if account_slug else ()
    )
    phrases = compose_ai_cliches((*extra_cliches, *account_banned))
    cliche_hits = find_ai_cliches(text, phrases)
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    cq = copy_quality.diagnose(lines, format=copy_format) if lines else {"score": 0, "findings": []}
    leaks = find_internal_metadata_leaks(text)
    return {
        "schema": "contentops.copy-style-audit/v1",
        "account_slug": account_slug or None,
        "copy_quality_score": cq.get("score", 0),
        "cliche_hits": cliche_hits,
        "findings": cq.get("findings", []),
        "internal_leak_blockers": leaks["blockers"],
        "internal_leak_warnings": leaks["warnings"],
        "production_ready": False,
    }


# ---------------------------------------------------------------------------
# Pre-publish platform compliance audit (AC-08)
# ---------------------------------------------------------------------------

#: Superlative / absolutist marketing wording that gets flagged as an
#: advisory warning (platform rules call these out as 盯导流/标题党 risk).
EXTREME_MARKETING_TERMS: tuple[str, ...] = (
    "全网第一",
    "绝对不能错过",
    "史上最强",
    "100%有效",
    "稳赚",
)

#: Outbound contact / QR / hard-redirect solicitation patterns. These are
#: blockers: platforms penalise or reject articles carrying contact funnels.
CONTACT_SOLICITATION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("wechat_add", re.compile(r"加(?:我)?微信")),
    ("qr_group", re.compile(r"扫码(?:加|进)群")),
    ("wechat_id", re.compile(r"微信号\s*[:：]")),
    ("wx_handle", re.compile(r"(?<![A-Za-z])(?:WX|VX|wx|vx)\s*[:：]", re.IGNORECASE)),
)

#: Markdown image with empty alt text: ``![](path)``.
EMPTY_ALT_IMAGE = re.compile(r"!\[[ \t]*\]\([^)]*\)")

#: Platforms whose compliance rules require outbound links to be converted
#: into numbered footnotes rather than clickable links in the body.
FOOTNOTE_LINK_PLATFORMS: tuple[str, ...] = ("wechat_article", "toutiao")

#: Platforms whose article structure expects at least two section headings.
LONGFORM_STRUCTURE_PLATFORMS: tuple[str, ...] = (
    "wechat_article",
    "zhihu",
    "csdn",
    "juejin",
    "toutiao",
)

#: Markdown level-2/level-3 headings (``##`` and ``###``).
MARKDOWN_HEADING = re.compile(r"^#{2,3}\s+\S", re.M)


def _declared_truthy(value: Any) -> bool:
    """Interpret a metadata declaration value deterministically.

    Strings such as ``"no"`` / ``"false"`` / ``"否"`` are negative; explicit
    affirmative values and other non-empty descriptions are positive.
    """
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    if not text:
        return False
    return text not in {"no", "false", "0", "n", "none", "null", "否", "无", "没有", "不"}


def _declares_ai(metadata: dict[str, Any]) -> bool:
    """True when metadata declares AI generation or AI assistance."""
    if _declared_truthy(metadata.get("ai_generated")):
        return True
    if _declared_truthy(metadata.get("ai_assisted")):
        return True
    if "ai_assistance" in metadata:
        raw = metadata.get("ai_assistance")
        if isinstance(raw, bool):
            return raw
        text = str(raw or "").strip().lower()
        return text in {
            "yes", "y", "true", "1", "ai", "assisted", "ai_assisted", "ai-assisted", "是", "有",
        }
    return False


def _declares_originality(metadata: dict[str, Any]) -> bool:
    """True when metadata claims originality or original-first publishing."""
    for key in ("originality_claim", "claim_original", "original_claim"):
        if key in metadata and _declared_truthy(metadata.get(key)):
            return True
    return False


def _has_explicit_ai_assistance(metadata: dict[str, Any]) -> bool:
    raw = metadata.get("ai_assistance")
    if raw is None:
        return False
    if isinstance(raw, bool):
        return True
    return bool(str(raw).strip())


def audit_platform_compliance(
    platform_id: str,
    title: str,
    body: str,
    *,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Offline, deterministic pre-publish compliance audit (AC-08).

    Loads the platform's declared compliance checklist from
    ``graphic_specs.compliance()`` and checks the deterministic issues that can
    be decided without a network or a model:

    * **Blockers**
      - ``TOUTIAO_AI_ORIGINAL_CONFLICT``: Toutiao declares both AI assistance
        / generation and an originality claim (platform rules forbid an AI
        article from claiming originality).
      - ``OUTBOUND_CONTACT_SOLICITATION``: body carries contact / QR / private
        account solicitation.
    * **Warnings**
      - ``EXTREME_MARKETING_WORDING:<term>``: absolutist marketing wording.
      - ``IMAGE_ALT_MISSING:<count>``: Markdown images with empty alt text.
      - ``ZHIHU_AI_ASSISTANCE_MISSING``: Zhihu brief metadata omits
        ``ai_assistance``.
      - ``OUTBOUND_LINKS_NEED_FOOTNOTE:<count>``: raw clickable URLs in a
        WeChat / Toutiao body that should become numbered footnotes.

    Returns ``{"platform_id", "ok", "blockers", "warnings", "checklist"}``.
    Never rewrites copy and never approves delivery.
    """
    try:
        from contentops.platforms import graphic_specs

        checklist = graphic_specs.compliance(platform_id)
        known = True
    except KeyError:
        checklist = {}
        known = False

    body_text = body or ""
    meta = metadata if isinstance(metadata, dict) else {}
    blockers: list[str] = []
    warnings: list[str] = []

    if not known:
        warnings.append(f"UNKNOWN_PLATFORM:{platform_id}")

    if platform_id == "toutiao" and _declares_ai(meta) and _declares_originality(meta):
        blockers.append("TOUTIAO_AI_ORIGINAL_CONFLICT")

    if any(pattern.search(body_text) for _label, pattern in CONTACT_SOLICITATION_PATTERNS):
        blockers.append("OUTBOUND_CONTACT_SOLICITATION")

    for term in EXTREME_MARKETING_TERMS:
        if term in (title or "") or term in body_text:
            warnings.append(f"EXTREME_MARKETING_WORDING:{term}")

    empty_alt = len(EMPTY_ALT_IMAGE.findall(body_text))
    if empty_alt:
        warnings.append(f"IMAGE_ALT_MISSING:{empty_alt}")

    if (
        platform_id == "zhihu"
        and metadata is not None
        and not _has_explicit_ai_assistance(meta)
    ):
        warnings.append("ZHIHU_AI_ASSISTANCE_MISSING")

    if platform_id in FOOTNOTE_LINK_PLATFORMS:
        raw_urls = len(_extract_urls(body_text))
        if raw_urls:
            warnings.append(f"OUTBOUND_LINKS_NEED_FOOTNOTE:{raw_urls}")

    return {
        "platform_id": platform_id,
        "ok": not blockers,
        "blockers": blockers,
        "warnings": warnings,
        "checklist": checklist,
    }


# ---------------------------------------------------------------------------
# Search / keyword SEO readiness check (AC-09)
# ---------------------------------------------------------------------------

def _normalise_keywords(keywords: Iterable[str] | str | None) -> list[str]:
    if keywords is None:
        return []
    if isinstance(keywords, str):
        raw_terms: Iterable[Any] = re.split(r"[,，、;；\s]+", keywords)
    else:
        raw_terms = keywords
    out: list[str] = []
    seen: set[str] = set()
    for raw in raw_terms:
        term = str(raw).strip()
        if not term:
            continue
        key = term.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(term)
    return out


def audit_search_readiness(
    platform_id: str,
    title: str,
    body: str,
    *,
    keywords: Iterable[str] | str | None = None,
) -> dict[str, Any]:
    """Offline search / keyword SEO readiness check (AC-09).

    Advisory only: returns measured fields plus warnings, never blockers. When
    ``keywords`` is omitted, the top 3-5 candidate terms are derived from the
    title and body via :func:`keyword_scores` / :func:`suggest_tags`.

    Measured fields:
    * ``title_front_loaded``: primary keyword appears in the first 20 chars of
      the title.
    * ``lead_200_covered``: primary keyword appears naturally in the first 200
      visible chars of the body.
    * ``heading_count`` / ``structure_ok``: count of ``##`` / ``###`` headings;
      long-form platforms need at least 2 headings.
    * ``missing_keywords``: target keywords absent from the body.
    """
    title_text = title or ""
    body_text = body or ""
    body_clean = _strip_markup(body_text)
    supplied = _normalise_keywords(keywords)
    if supplied:
        effective = supplied
        source = "supplied"
    else:
        title_scores = keyword_scores(title_text) if title_text else {}
        body_scores = _keyword_scores_from_clean(body_clean)
        effective = _suggest_tags_from_scores(title_scores, body_scores, 5)
        if not effective:
            # Fall back to title terms if the body has no repeated candidates.
            effective = list(title_scores)[:5]
        source = "derived"

    primary = effective[0] if effective else ""
    primary_lower = primary.lower()

    title_front_loaded = bool(primary_lower) and primary_lower in title_text[:20].lower()
    visible_lead = " ".join(body_clean.split())[:200]
    lead_200_covered = bool(primary_lower) and primary_lower in visible_lead.lower()

    heading_count = len(MARKDOWN_HEADING.findall(body_text))
    longform = platform_id in LONGFORM_STRUCTURE_PLATFORMS
    structure_ok = heading_count >= 2 if longform else True

    body_lower = body_text.lower()
    missing_keywords = [kw for kw in effective if kw.lower() not in body_lower]

    warnings: list[str] = []
    if not effective:
        warnings.append("NO_KEYWORD_CANDIDATES")
    else:
        if not title_front_loaded:
            warnings.append(f"PRIMARY_KEYWORD_NOT_IN_TITLE_FRONT:{primary}")
        if not lead_200_covered:
            warnings.append(f"PRIMARY_KEYWORD_NOT_IN_LEAD_200:{primary}")
    if longform and not structure_ok:
        warnings.append(f"HEADING_STRUCTURE_BELOW_MIN:{heading_count}<2")
    for kw in missing_keywords:
        warnings.append(f"TARGET_KEYWORD_MISSING:{kw}")

    score = 0
    if title_front_loaded:
        score += 30
    if lead_200_covered:
        score += 30
    if structure_ok:
        score += 20
    if effective:
        covered = len(effective) - len(missing_keywords)
        score += round(20 * covered / len(effective))

    return {
        "platform_id": platform_id,
        "advisory_only": True,
        "blockers": [],
        "keywords_source": source,
        "target_keywords": effective,
        "primary_keyword": primary or None,
        "title_front_loaded": title_front_loaded,
        "lead_200_covered": lead_200_covered,
        "heading_count": heading_count,
        "structure_ok": structure_ok,
        "missing_keywords": missing_keywords,
        "search_coverage_score": score,
        "warnings": warnings,
    }
