"""Offline Zhihu decisions and native handoff shape; no client, login, or writes."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from contentops.routing.account_profile import load_profile

PROFILE = "x-superplay-zhihu-pilot"
PROFILE_RELATIVE = Path("config/accounts/zhihu") / (PROFILE + ".json")
FORMATS = ("answer", "article", "pin")
FORM_LIMITS = {"answer": None, "article": None, "pin": 350}
ORIGINS = {"owner_manual", "official_operator_export", "authorized_public_excerpt",
           "public_hotspot_export", "public_search_result"}
FIELDS = {"url", "title", "observed_at", "origin", "question_detail",
          "existing_answers", "unanswered", "owner_contribution", "reader_need",
          "owner_fit", "evidence_urls", "risk"}
NATIVE = "contentops.zhihu-native/v1"
QUESTION = re.compile(r"/question/([0-9]{1,30})/?")
ANSWER = re.compile(r"/question/([0-9]{1,30})/answer/([0-9]{1,30})/?")
UNSAFE_BODY = re.compile(r"<[/!A-Za-z]|\]\(\s*(?!https://)|!\[", re.I)
COMMENT_KIND = {"question", "correction", "discussion", "feedback", "spam"}
COMMENT_SCHEMA = "contentops.zhihu-comment-advice/v1"
COMMENT_BATCH_SCHEMA = "contentops.zhihu-comment-batch/v1"
COMMENT_TEXT_MAX = 4000
COMMENT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")
COMMENT_BATCH_FIELDS = {"comment_id", "text", "kind", "question_unsolved",
                        "added_value", "exchange_ended"}
COMMENT_MARKERS = {
    "question": ("？", "?", "怎么", "如何", "为什么", "是否", "能否", "能不能",
                 "请问", "有没有", "哪里", "哪个"),
    "correction": ("不对", "错了", "有误", "纠正", "实际上", "应该是", "并非",
                   "写错", "事实"),
    "discussion": ("同意", "不同意", "我觉得", "我认为", "但是", "不过",
                   "另一种", "补充", "看法"),
    "feedback": ("谢谢", "感谢", "有用", "帮助", "收藏", "点赞", "学到了", "支持"),
    "spam": ("加微信", "加vx", "加v信", "私信我", "代写", "刷单", "返现",
             "免费领取", "点击链接", "vx:", "v信:"),
}
COMMENT_DRAFTS = {
    "question": "谢谢你的问题。关于「{excerpt}」这一点，我先确认：<待本人填写：回答中对应的证据或段落>。"
                "如果方便，请补充<待本人确认的具体情况>，我再给出更具体的判断。",
    "correction": "谢谢指正。我先核对「{excerpt}」提到的这一点；如果确实有误，"
                  "我会在回答中更正并注明依据。",
    "discussion": "你提到的「{excerpt}」值得展开。我的补充是："
                  "<待本人填写：仅引用回答已有证据或本人真实经历>。",
    "feedback": "谢谢反馈。",
}
COMMENT_DRAFTS_WITH_ANSWER = {
    "question": "感谢追问。你提到的「{excerpt}」对应原回答中的「{answer_excerpt}」；"
                "具体请本人核对并补充：<待本人确认：对应证据、条件或更新>。",
    "correction": "谢谢指正。你指出「{excerpt}」；原回答中的相关表述是「{answer_excerpt}」。"
                  "我会先核对<待本人核实来源/事实>，如有错误会更正并注明依据。",
    "discussion": "你提到的「{excerpt}」与原回答中的「{answer_excerpt}」相关。"
                  "我的补充是：<待本人填写：仅引用已有证据或本人真实经历>。",
}
COMMENT_CONTEXT_MAX = 200000
COMMENT_THREAD_MAX = 10
COMMENT_THREAD_ITEM_MAX = 2000
CONTEXT_WORD = re.compile(r"[A-Za-z][A-Za-z0-9+#._-]{1,}")
CONTEXT_CJK = re.compile(r"[\u4e00-\u9fff]+")
CONTEXT_STOP = frozenset({
    "如何", "怎么", "什么", "为什么", "哪个", "哪些", "是否", "能否", "可以", "需要",
    "问题", "回答", "用户", "这个", "那个", "一个", "我们", "你们", "他们", "自己",
    "没有", "不是", "就是", "这些", "那些", "进行", "通过", "关于", "对于", "以及",
    "或者", "如果", "因为", "所以", "但是", "然后", "而且", "并且", "应该", "可能",
    "一定", "已经", "还没", "仍然", "实际", "具体", "相关", "内容", "方面", "时候",
    "情况", "东西", "事情", "大家", "很多", "比较", "非常", "真的", "怎样", "怎样",
    "说明", "一下", "一点", "这里", "那里", "这样", "那样", "有没有", "能不能",
})


def context_terms(value):
    """Transparent local term overlap: ASCII words and CJK bigrams; not semantics."""
    if not isinstance(value, str) or not value:
        return set()
    terms = set()
    for word in CONTEXT_WORD.findall(value.casefold()):
        if len(word) >= 2 and word not in CONTEXT_STOP:
            terms.add(word)
    for run in CONTEXT_CJK.findall(value):
        if len(run) == 1:
            continue
        for index in range(len(run) - 1):
            gram = run[index:index + 2]
            if gram not in CONTEXT_STOP:
                terms.add(gram)
    return terms


def _context_for_comment(clean, answer_text, thread):
    if answer_text:
        answer_text = _bounded_text(answer_text, "answer text", COMMENT_CONTEXT_MAX)
    if thread is None:
        thread = []
    if not isinstance(thread, list) or len(thread) > COMMENT_THREAD_MAX:
        raise ValueError(f"thread must be a list of at most {COMMENT_THREAD_MAX} earlier comments")
    thread = [_bounded_text(item, "thread item", COMMENT_THREAD_ITEM_MAX) for item in thread]
    if not answer_text:
        return {"answer_provided": False, "answer_matched": None,
                "matched_terms": [], "answer_excerpt": None,
                "thread_turns": len(thread), "unknowns": ["answer_not_provided"]}
    paragraphs = []
    for block in re.split(r"\n\s*\n", answer_text):
        lines = [line.strip() for line in block.splitlines()
                 if line.strip() and not line.lstrip().startswith("#")]
        if lines:
            paragraphs.append(" ".join(lines))
    comment_terms = context_terms(clean)
    best, best_shared = None, set()
    for paragraph in paragraphs:
        shared = comment_terms & context_terms(paragraph)
        if len(shared) > len(best_shared):
            best, best_shared = paragraph, shared
    matched = bool(best and best_shared)
    excerpt = " ".join(best.split())[:140] if matched else ""
    return {"answer_provided": True, "answer_matched": matched,
            "matched_terms": sorted(best_shared)[:8],
            "answer_excerpt": excerpt or None, "thread_turns": len(thread),
            "unknowns": [] if matched else ["answer_context_not_matched"]}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def encode(value) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def text(value, name, maximum, *, required=True):
    if not isinstance(value, str) or len(value) > maximum or (required and not value.strip()):
        raise ValueError(f"{name}: expected bounded text")
    if any((ord(c) < 32 and c not in "\n\t") or ord(c) == 127 for c in value):
        raise ValueError(f"{name}: control character")
    return value.strip()


_bounded_text = text


def https(value):
    value = text(value, "source URL", 1000)
    try:
        parsed = urlsplit(value)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
                or parsed.password is not None or parsed.port is not None
                or not re.fullmatch(r"[a-zA-Z0-9.-]+", parsed.netloc)
                or re.search(r"\s|[<>'\"\\]", value)):
            raise ValueError
    except ValueError:
        raise ValueError("use a clean public HTTPS source URL") from None
    return parsed


def question_url(value):
    parsed = https(value)
    match = QUESTION.fullmatch(parsed.path)
    if parsed.hostname not in {"www.zhihu.com", "zhihu.com"} or not match:
        raise ValueError("expected an actual Zhihu question URL, not an article or an answer URL")
    return "https://www.zhihu.com/question/" + match[1]


def answer_url(value, question):
    parsed = https(value)
    match = ANSWER.fullmatch(parsed.path)
    if (parsed.hostname not in {"www.zhihu.com", "zhihu.com"} or not match
            or not question.endswith("/" + match[1])):
        raise ValueError("existing answer must belong to that same Zhihu question")
    return question + "/answer/" + match[2]


def current_profile(root):
    # The standard loader still validates the DNA and its keyword origins, but
    # top-level VIDEO/X account discovery must never classify this local profile.
    profile = load_profile(root, "zhihu/" + PROFILE)
    if (profile.slug != PROFILE or profile.platforms
            or profile.dna.get("text_platforms") != ["zhihu"]
            or set(profile.content_formats) != set(FORMATS)):
        raise ValueError("Zhihu editorial profile cannot enable VIDEO or invent a format")
    return profile, digest((Path(root) / PROFILE_RELATIVE).read_bytes())


def _stamp(value, now):
    try:
        stamp = datetime.fromisoformat(text(value, "observed_at", 50).replace("Z", "+00:00"))
        if stamp.utcoffset() is None:
            raise ValueError
        stamp = stamp.astimezone(timezone.utc)
        if stamp > now:
            raise ValueError
        return stamp
    except (ValueError, OverflowError):
        raise ValueError("observed_at must be a real non-future ISO time with an offset") from None


def candidates(root, raw, *, now=None):
    profile, fingerprint = current_profile(root)
    now = now or datetime.now(timezone.utc)
    if not isinstance(raw, list) or len(raw) > 60:
        raise ValueError("candidate input must be a list with at most 60 observations")
    unique = {}
    for row in raw:
        if not isinstance(row, dict) or not set(row) <= FIELDS or row.get("origin") not in ORIGINS:
            raise ValueError("candidate source or fields not accepted; use sanitized operator data")
        url = question_url(row.get("url"))
        title = text(row.get("title"), "title", 300)
        stamp = _stamp(row.get("observed_at"), now)
        risk = row.get("risk", "unknown")
        if risk not in ("low", "high", "unknown"):
            raise ValueError("risk must be low, high or unknown")
        existing = row.get("existing_answers") or []
        if not isinstance(existing, list) or len(existing) > 20:
            raise ValueError("at most 20 existing answer summaries")
        seen = set()
        compared = []
        for item in existing:
            if not isinstance(item, dict) or set(item) != {"url", "summary"}:
                raise ValueError("answer comparison needs its URL and sanitized source summary")
            ref = answer_url(item["url"], url)
            if ref in seen:
                raise ValueError("duplicated answer observation")
            seen.add(ref)
            compared.append({"url": ref, "summary": text(item["summary"], "summary", 600)})
        blanks = ("unanswered", "owner_contribution")
        notes = {field: text(row.get(field, ""), field, 1200, required=False) for field in blanks}
        context = {
            "question_detail": text(row.get("question_detail", ""), "question_detail", 2000,
                                    required=False),
            "reader_need": text(row.get("reader_need", ""), "reader_need", 800, required=False),
            "owner_fit": text(row.get("owner_fit", ""), "owner_fit", 1200, required=False),
        }
        evidence = row.get("evidence_urls") or []
        if not isinstance(evidence, list) or len(evidence) > 20:
            raise ValueError("evidence_urls: at most 20 public links")
        sources = list(dict.fromkeys(
            https(ref)._replace(query="", fragment="").geturl() for ref in evidence))
        matched = [w.term for w in profile.keywords_positive
                   if w.term.casefold() in title.casefold()]
        excluded = [w.term for w in profile.keywords_negative
                    if w.term.casefold() in title.casefold()]
        missing = []
        if not compared:
            missing.append("existing_answers")
        if not sources:
            missing.append("evidence_urls")
        for field in ("unanswered", "owner_contribution"):
            if not notes[field]:
                missing.append(field)
        if not context["reader_need"]:
            missing.append("reader_need")
        fit_basis = ("owner_fit" if context["owner_fit"] else
                     "keyword_hint" if matched else "none")
        if risk == "high" or excluded:
            decision, reason = "SKIP", "高风险或命中账号排除词，不起草。"
        elif missing or risk != "low":
            gaps = list(missing)
            if risk != "low":
                gaps.append("risk=low")
            decision, reason = "OBSERVE", "需要补充或确认：" + "、".join(gaps) + "。"
        elif not matched and not context["owner_fit"]:
            decision, reason = "OBSERVE", "关键词未命中且未填写 owner_fit（与账号定位、受众和本人真实经验的匹配说明）；关键词仅作提示，需要人工判断。"
        else:
            decision = "ANSWER"
            reason = ("问题、读者需求、已有回答对照、未解之处、本人经验与可查证据齐全；关键词仅作提示；"
                      if fit_basis == "keyword_hint" else
                      "问题、读者需求、已有回答对照、未解之处、本人经验与可查证据齐全，且已说明 owner_fit；关键词仅作提示；")
            reason += "仍需本人选定并签研究。"
        candidate = {"url": url, "title": title, "observed_at": stamp.isoformat(),
                     "origin": row["origin"], "decision": decision, "reason": reason,
                     "risk": risk, "matched_terms": matched, "keyword_hints_only": True,
                     "fit_basis": fit_basis, "missing": missing,
                     "existing_answers": compared, "evidence_urls": sources,
                     **notes, **context}
        previous = unique.get(url)
        if previous is not None and previous["observed_at"] == candidate["observed_at"]:
            if previous != candidate:
                raise ValueError("same observation has conflicting payloads")
        elif previous is None or candidate["observed_at"] > previous["observed_at"]:
            unique[url] = candidate
    return {"platform": "zhihu", "profile": profile.profile_version, "profile_sha256": fingerprint,
            "source_state": "OPERATOR_SUPPLIED" if unique else "NOT_RUN",
            "candidates": sorted(unique.values(), key=lambda c: (
                ("ANSWER", "OBSERVE", "SKIP").index(c["decision"]), c["url"])),
            "external_action": "none", "metrics": "UNKNOWN", "publish_authorized": False}


def native_context(root, form, *, question="", selection=None):
    if form not in FORMATS:
        raise ValueError("unknown native format")
    _, fingerprint = current_profile(root)
    url = question_url(question) if form == "answer" else ""
    if not url and question:
        raise ValueError("only answer has a question target")
    return {"schema": NATIVE, "format": form, "question_url": url,
            "profile_sha256": fingerprint, "attention": selection,
            "ai_assistance": "unknown"}


def validate_context(root, context):
    if not isinstance(context, dict) or set(context) != {
        "schema", "format", "question_url", "profile_sha256", "attention", "ai_assistance"
    } or context.get("schema") != NATIVE:
        raise ValueError("project has no valid bound Zhihu profile/format")
    if context["ai_assistance"] not in ("yes", "no", "unknown"):
        raise ValueError("AI assistance must reflect the actual creation process")
    expected = native_context(root, context["format"], question=context["question_url"])
    if context["profile_sha256"] != expected["profile_sha256"]:
        raise ValueError("STALE_PROFILE: reapply the new Zhihu strategy, then ask for reviews")
    if context["format"] == "answer" and (context["question_url"] != expected["question_url"]
            or not re.fullmatch(r"[0-9a-f]{64}", str(context["attention"]))):
        raise ValueError("answer is not bound to a selected question observation")
    if context["format"] != "answer" and context["attention"] is not None:
        raise ValueError("article or pin cannot carry an answer selection")
    return context


ANSWER_HEADING = re.compile(r"^#{1,3}\s*直接回答\s*$")
ANSWER_PREAMBLE = re.compile(
    r"^(?:背景|前言|介绍|导读|概述|先做背景|先介绍|在回答之前|在开始之前|"
    r"这是一个关于|这是(?:一个)?(?:非常)?(?:好|经典)的?问题|本文|本回答|下面|接下来|"
    r"今天|我们来|让我们|好问题)")
ANSWER_MIN_OPENING = 20


def answer_opening(body):
    """Check that an answer opens with its direct answer, with or without the legacy heading."""
    lines = body.splitlines()
    index = 0
    while index < len(lines) and not lines[index].strip():
        index += 1
    if index < len(lines) and lines[index].startswith("# ") and not lines[index].startswith("## "):
        index += 1
        while index < len(lines) and not lines[index].strip():
            index += 1
    if index >= len(lines):
        return {"ok": False, "mode": "empty", "detail": "answer body is empty"}
    first = lines[index].strip()
    if ANSWER_HEADING.match(first):
        rest = "\n".join(lines[index + 1:]).strip()
        if not rest:
            return {"ok": False, "mode": "empty_direct_heading",
                    "detail": "the 直接回答 heading has no answer content"}
        return {"ok": True, "mode": "direct_heading", "detail": "explicit direct-answer section"}
    if (first.startswith(("#", ">", "```", "|", "- ", "* ", "1. ")) or ANSWER_HEADING.match(first)):
        return {"ok": False, "mode": "preamble_block",
                "detail": "answer begins with a non-answer block before the direct answer"}
    paragraph = []
    while index < len(lines) and lines[index].strip():
        paragraph.append(lines[index].strip())
        index += 1
    opening = " ".join(paragraph).strip()
    if len(opening) < ANSWER_MIN_OPENING:
        return {"ok": False, "mode": "too_short",
                "detail": "the opening paragraph is too short to be a direct answer"}
    if ANSWER_PREAMBLE.match(opening):
        return {"ok": False, "mode": "preamble_text",
                "detail": "answer begins with a background/preamble instead of the direct answer"}
    return {"ok": True, "mode": "direct_paragraph", "detail": "opening paragraph answers directly"}


def native_body(context, package, body):
    form = context["format"]
    body = text(body, "body", 200000)
    if UNSAFE_BODY.search(body):
        raise ValueError("raw HTML, non-HTTPS Markdown links, and inline images are not accepted; use reviewed media")
    if context["ai_assistance"] == "unknown":
        raise ValueError("NEEDS_OWNER_ACTION: record actual AI assistance, then review the exact content again")
    if form == "answer":
        opening = answer_opening(body)
        if not opening["ok"]:
            raise ValueError("answer must begin with a direct answer (直接回答), either as the opening paragraph "
                             "or an explicit ## 直接回答 section; " + opening["detail"])
    if form == "article" and not (package.get("title") and package.get("summary") and package.get("cover")):
        raise ValueError("article requires a reviewed title, summary and explicit cover")
    if form == "pin":
        if (len(body) > FORM_LIMITS["pin"] or len(body.splitlines()) > 9
                or any(line.startswith(("#", "|", ">", "`")) for line in body.splitlines())):
            raise ValueError("pin exceeds project lightweight guidance (350 chars / 9 lines); not an official limit")
    return body


def comment_signals(body):
    """Transparent keyword signals for a manual comment triage; never a verdict."""
    lowered = body.casefold()
    matched = {kind: [marker for marker in markers if marker.casefold() in lowered]
               for kind, markers in COMMENT_MARKERS.items()}
    matched = {kind: hits for kind, hits in matched.items() if hits}
    if "spam" in matched:
        suggested = "spam"
    elif "question" in matched:
        suggested = "question"
    elif "correction" in matched:
        suggested = "correction"
    elif "discussion" in matched:
        suggested = "discussion"
    elif "feedback" in matched:
        suggested = "feedback"
    else:
        suggested = "discussion"
    confidence = "MEDIUM" if any(len(hits) >= 2 for hits in matched.values()) else "LOW"
    return suggested, {"suggested_kind": suggested, "matched": matched,
                       "confidence": confidence, "deterministic": True}


def comment_advice(*, kind, question_unsolved, added_value, exchange_ended,
                   text="", comment_id="", answer_text="", thread=None):
    if any(type(item) is not bool for item in
           (question_unsolved, added_value, exchange_ended)):
        raise ValueError("explicit manual discussion assessment required")
    if kind != "auto" and kind not in COMMENT_KIND:
        raise ValueError("explicit manual discussion assessment required")
    clean = _bounded_text(text, "comment text", COMMENT_TEXT_MAX) if text else ""
    if kind == "auto" and not clean:
        raise ValueError("auto comment kind requires comment text")
    if comment_id:
        clean_id = _bounded_text(comment_id, "comment_id", 80)
        if not COMMENT_ID.fullmatch(clean_id):
            raise ValueError("comment_id must be a short identifier")
    context = _context_for_comment(clean, answer_text, thread)
    signals = comment_signals(clean) if clean else None
    final_kind = signals[1]["suggested_kind"] if kind == "auto" else kind
    if final_kind == "spam":
        action = "SKIP"
    elif exchange_ended or not added_value or not question_unsolved:
        action = "OBSERVE"
    else:
        action = "REPLY_SUGGESTION"
    excerpt = " ".join(clean.split())[:60] if clean else ""
    draft = None
    if action == "REPLY_SUGGESTION" and clean:
        matched_excerpt = context.get("answer_excerpt") if context.get("answer_matched") else None
        templates = COMMENT_DRAFTS_WITH_ANSWER if matched_excerpt else COMMENT_DRAFTS
        if final_kind in templates:
            draft = (templates[final_kind]
                     .replace("{excerpt}", excerpt)
                     .replace("{answer_excerpt}", matched_excerpt or ""))
    result = {
        "schema": COMMENT_SCHEMA, "action": action, "kind": final_kind,
        "manual_only": True, "outbound": False, "validated_demand": False,
        "buyer_verified": False, "production_ready": False, "publish_authorized": False,
        "text_provided": bool(clean), "comment_excerpt": excerpt or None,
        "signals": signals[1] if signals else None,
        "kind_source": "auto_suggestion" if kind == "auto" else "human",
        "human_confirmation_required": True,
        "context": context,
        "correction_verification_required": final_kind == "correction",
        "verification_status": "NOT_VERIFIED" if final_kind == "correction" else None,
        "reply_draft": draft, "draft_requires_human_edit": bool(draft),
        "contains_placeholders": bool(draft and "待本人" in draft),
        "next": "仅在已授权本地 Editorial inbox 留脱敏观察；判断、草稿修改与发布分别由本人确认。",
    }
    if comment_id:
        result["comment_id"] = comment_id
    return result


def comment_batch(root, rows, *, answer_text="", thread=None):
    """Advisory batch over operator-supplied comment rows; no sending, no store."""
    if not isinstance(rows, list) or not 1 <= len(rows) <= 50:
        raise ValueError("comment input must be a list with 1..50 observations")
    items, seen = [], set()
    for index, row in enumerate(rows, start=1):
        if not isinstance(row, dict) or not set(row) <= COMMENT_BATCH_FIELDS:
            raise ValueError(f"comment[{index}] has unsupported fields")
        comment_id = text(row.get("comment_id"), f"comment[{index}].comment_id", 80)
        if not COMMENT_ID.fullmatch(comment_id) or comment_id in seen:
            raise ValueError(f"comment[{index}] needs a unique short comment_id")
        seen.add(comment_id)
        for key in ("question_unsolved", "added_value", "exchange_ended"):
            if type(row.get(key)) is not bool:
                raise ValueError(f"comment[{index}].{key} must be an explicit boolean")
        raw = row.get("text", "")
        if raw is not None and not isinstance(raw, str):
            raise ValueError(f"comment[{index}].text must be text")
        advice = comment_advice(
            kind=row.get("kind") or ("auto" if raw else "question"),
            question_unsolved=row["question_unsolved"],
            added_value=row["added_value"], exchange_ended=row["exchange_ended"],
            text=raw or "", comment_id=comment_id,
            answer_text=answer_text, thread=thread)
        if raw:
            advice["comment_sha256"] = digest(raw.encode("utf-8"))
        items.append(advice)
    return {"schema": COMMENT_BATCH_SCHEMA, "platform": "zhihu", "items": items,
            "count": len(items), "manual_only": True, "outbound": False,
            "validated_demand": False, "external_action": "none",
            "publish_authorized": False, "production_ready": False}
