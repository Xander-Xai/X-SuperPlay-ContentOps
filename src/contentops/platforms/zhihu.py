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
ORIGINS = {"owner_manual", "official_operator_export", "authorized_public_excerpt"}
FIELDS = {"url", "title", "observed_at", "origin", "existing_answers",
          "unanswered", "owner_contribution", "evidence_urls", "risk"}
NATIVE = "contentops.zhihu-native/v1"
QUESTION = re.compile(r"/question/([0-9]{1,30})/?")
ANSWER = re.compile(r"/question/([0-9]{1,30})/answer/([0-9]{1,30})/?")
UNSAFE_BODY = re.compile(r"<[/!A-Za-z]|\]\(\s*(?!https://)|!\[", re.I)
COMMENT_KIND = {"question", "correction", "discussion", "feedback", "spam"}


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
        evidence = row.get("evidence_urls") or []
        if not isinstance(evidence, list) or len(evidence) > 20:
            raise ValueError("evidence_urls: at most 20 public links")
        sources = list(dict.fromkeys(
            https(ref)._replace(query="", fragment="").geturl() for ref in evidence))
        matched = [w.term for w in profile.keywords_positive
                   if w.term.casefold() in title.casefold()]
        excluded = [w.term for w in profile.keywords_negative
                    if w.term.casefold() in title.casefold()]
        if risk == "high" or excluded:
            decision, reason = "SKIP", "高风险或命中账号排除词，不起草。"
        elif not matched:
            decision, reason = "OBSERVE", "账号主题的直接匹配未证实，需要人工判断。"
        elif risk != "low" or not (compared and sources and all(notes.values())):
            decision, reason = "OBSERVE", "需要已知风险、现有回答对照、作者增量和可查证据。"
        else:
            decision, reason = "ANSWER", "有题目、对照和本人可核增量；仍需本人选定并签研究。"
        candidate = {"url": url, "title": title, "observed_at": stamp.isoformat(),
                     "origin": row["origin"], "decision": decision, "reason": reason,
                     "matched_terms": matched, "existing_answers": compared,
                     "evidence_urls": sources, **notes}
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


def native_body(context, package, body):
    form = context["format"]
    body = text(body, "body", 200000)
    if UNSAFE_BODY.search(body):
        raise ValueError("raw HTML, non-HTTPS Markdown links, and inline images are not accepted; use reviewed media")
    if context["ai_assistance"] == "unknown":
        raise ValueError("NEEDS_OWNER_ACTION: record actual AI assistance, then review the exact content again")
    if form == "answer":
        if not body.startswith("## 直接回答\n") or len(body.partition("\n\n")[0].strip()) <= len("## 直接回答"):
            raise ValueError("answer begins with ## 直接回答 followed immediately by the direct answer")
    if form == "article" and not (package.get("title") and package.get("summary") and package.get("cover")):
        raise ValueError("article requires a reviewed title, summary and explicit cover")
    if form == "pin":
        if (len(body) > FORM_LIMITS["pin"] or len(body.splitlines()) > 9
                or any(line.startswith(("#", "|", ">", "`")) for line in body.splitlines())):
            raise ValueError("pin exceeds project lightweight guidance (350 chars / 9 lines); not an official limit")
    return body


def comment_advice(*, kind, question_unsolved, added_value, exchange_ended):
    if kind not in COMMENT_KIND or any(type(item) is not bool for item in
                                       (question_unsolved, added_value, exchange_ended)):
        raise ValueError("explicit manual discussion assessment required")
    if kind == "spam":
        action = "SKIP"
    elif exchange_ended or not added_value or not question_unsolved:
        action = "OBSERVE"
    else:
        action = "REPLY_SUGGESTION"
    return {"action": action, "kind": kind, "manual_only": True, "outbound": False,
            "validated_demand": False,
            "next": "仅在已授权本地 Editorial inbox 留脱敏观察；判断与发布分别由本人确认。"}
