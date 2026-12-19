"""Advisory local quality review for Zhihu answer/article/pin drafts.

This is a *pre-human-review* set of deterministic checks over the actual draft,
the selected question observation and the frozen claim evidence. It is not a
grammar of good writing and it never marks content quality as passed: every
result keeps ``content_quality_passed: false`` and
``human_review_required: true``. Its purpose is to catch concrete failures
before the named copy review: an answer that does not open with a direct answer
or never addresses the question, a factual-sounding sentence without a visible
source, a draft that mostly repeats an existing answer, or an article missing
its audience, argument, structure or applicability boundary.

All checks are local and transparent (term overlap and explicit markers). They
read project files only; no network, provider or platform action happens here.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from contentops.platforms import zhihu
from contentops.workflow import claim_evidence

SCHEMA = "contentops.zhihu-draft-review/v1"
MAX_DRAFT_BYTES = 200_000
LINK = re.compile(r"https://[^\s)\]>'\"]+")
CLAIM_REF = re.compile(r"\bC[0-9]{1,4}\b")
HEADING = re.compile(r"^#{1,3}\s+\S")
SENTENCE_SPLIT = re.compile(r"[。！？!?\n]+")
FACTUAL_CLAIM = re.compile(
    r"(研究表明|研究显示|数据显示|统计显示|报告显示|实验表明|实验证明|调查显示|"
    r"据[^，。；]{0,16}(?:研究|报告|统计|数据)|"
    r"[0-9]+(?:\.[0-9]+)?\s*%|(?:提升|降低|增长|下降)了?\s*[0-9]+(?:\.[0-9]+)?)"
)
BOUNDARY_MARKERS = (
    "边界", "局限", "限制", "不适用", "适用范围", "前提", "风险", "不足",
    "失效", "何时", "什么时候不", "谨慎", "无法", "尚未", "并非", "不能保证",
)
ARTICLE_FIELDS = ("title", "summary", "topic", "audience", "content_value", "core_thesis")


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _load_json(path: Path, label: str) -> Dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} is missing or is a symlink")
    if path.stat().st_size > 2_000_000:
        raise ValueError(f"{label} is too large")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{label} is not readable JSON: {exc}") from None
    if not isinstance(data, dict):
        raise ValueError(f"{label} must contain an object")
    return data


def _inside(project: Path, relative: Any) -> Optional[Path]:
    text = str(relative or "").strip().replace("\\", "/")
    if not text or text.startswith("/") or ".." in text.split("/"):
        return None
    path = (project / text).resolve()
    try:
        path.relative_to(project.resolve())
    except ValueError:
        return None
    return path


def _excerpt(text: str, limit: int = 100) -> str:
    return " ".join(str(text).split())[:limit]


def _sentence_findings(draft: str, add) -> None:
    for sentence in SENTENCE_SPLIT.split(draft):
        claim = sentence.strip()
        if not claim or not FACTUAL_CLAIM.search(claim):
            continue
        if "https://" in claim or CLAIM_REF.search(claim):
            continue
        add("UNSUPPORTED_CLAIM_SIGNAL", "review_required",
            "possible unsupported factual sentence: no visible HTTPS source or claim id "
            "(heuristic only; personal experience or a paraphrase may need human judgement)",
            _excerpt(claim, 140))


def _answer_checks(project: Path, data: Dict[str, Any], draft: str, add) -> Dict[str, Any]:
    context_path = project / "00_brief" / "zhihu-question.json"
    question: Dict[str, Any] = {}
    if context_path.is_file() and not context_path.is_symlink():
        try:
            question = _load_json(context_path, "00_brief/zhihu-question.json")
        except ValueError as exc:
            add("QUESTION_CONTEXT_INVALID", "blocking", str(exc))
    else:
        add("QUESTION_CONTEXT_MISSING", "blocking",
            "answer project is missing 00_brief/zhihu-question.json")
    attention = (data.get("zhihu_native") or {}).get("attention")
    if context_path.is_file() and attention:
        try:
            if _sha(context_path.read_bytes()) != attention:
                add("QUESTION_CONTEXT_CHANGED", "blocking",
                    "stored question observation no longer matches the bound selection digest")
        except OSError:
            add("QUESTION_CONTEXT_INVALID", "blocking", "stored question observation is unreadable")
    opening = zhihu.answer_opening(draft)
    if not opening["ok"]:
        add("NO_DIRECT_ANSWER", "blocking",
            "answer must open with a direct answer, not a preamble or empty heading",
            opening["detail"])
    question_text = " ".join(str(question.get(key) or "")
                             for key in ("title", "reader_need", "question_detail"))
    q_terms = zhihu.context_terms(question_text)
    d_terms = zhihu.context_terms(draft)
    shared = sorted(q_terms & d_terms)
    if q_terms and not shared:
        add("OFF_TOPIC_SIGNAL", "review_required",
            "possible off-topic signal: draft shares no meaningful term with the question "
            "title, reader need or detail (term overlap is not semantic proof)",
            _excerpt(question_text, 120))
    for answer in question.get("existing_answers") or []:
        if not isinstance(answer, dict):
            continue
        summary = str(answer.get("summary") or "")
        s_terms = zhihu.context_terms(summary)
        if len(summary) >= 20 and s_terms:
            ratio = len(s_terms & d_terms) / len(s_terms)
            if ratio >= 0.8:
                add("REPETITION_SIGNAL", "review_required",
                    "possible low-value repetition of an existing answer summary "
                    f"({answer.get('url')}); quoting for correction is a legitimate reason to review",
                    _excerpt(summary, 120))
    contribution = str(question.get("owner_contribution") or "")
    c_terms = zhihu.context_terms(contribution)
    if contribution.strip() and c_terms and not (c_terms & d_terms):
        add("ORIGINAL_INCREMENT_MISSING", "review_required",
            "draft does not visibly reflect the owner's stated contribution/experience",
            _excerpt(contribution, 120))
    return {"question_title": question.get("title"), "question_terms_shared": shared[:12],
            "opening": opening}


def _article_checks(data: Dict[str, Any], draft: str, add) -> Dict[str, Any]:
    missing = [field for field in ARTICLE_FIELDS
               if not str(data.get(field) or "").strip()]
    if not data.get("cover"):
        missing.append("cover")
    if missing:
        add("ARTICLE_METADATA_MISSING", "blocking",
            "article needs reviewed metadata: " + ", ".join(missing))
    lines = draft.splitlines()
    headings = [line for line in lines if HEADING.match(line.strip())]
    blocks = [block.strip() for block in re.split(r"\n\s*\n", draft) if block.strip()]
    paragraphs = [block for block in blocks
                  if not all(line.lstrip().startswith("#") for line in block.splitlines())]
    if len(headings) < 2 or len(paragraphs) < 2:
        add("ARTICLE_STRUCTURE_WEAK", "review_required",
            f"article has {len(headings)} heading(s) and {len(paragraphs)} paragraph(s); "
            "check topic/argument structure before review")
    thesis_terms = zhihu.context_terms(str(data.get("core_thesis") or ""))
    draft_terms = zhihu.context_terms(draft)
    if thesis_terms and not (thesis_terms & draft_terms):
        add("ARTICLE_THESIS_MISSING", "review_required",
            "draft does not visibly reflect the core thesis")
    boundary_hits = [marker for marker in BOUNDARY_MARKERS if marker in draft]
    if not boundary_hits:
        add("ARTICLE_BOUNDARY_MISSING", "review_required",
            "article does not state limitations or applicability boundaries")
    return {"headings": len(headings), "paragraphs": len(paragraphs),
            "boundary_markers": boundary_hits,
            "thesis_terms_shared": sorted(thesis_terms & draft_terms)[:12]}


def review_project(project: Path) -> Dict[str, Any]:
    """Return a deterministic review report; never raises for ordinary draft gaps."""
    project = Path(project).resolve()
    findings: List[Dict[str, str]] = []

    def add(code: str, severity: str, message: str, excerpt: str = "") -> None:
        item = {"code": code, "severity": severity, "message": message}
        if excerpt:
            item["excerpt"] = excerpt
        findings.append(item)

    data = _load_json(project / "graphic-input.json", "graphic-input.json")
    ctx = data.get("zhihu_native") or {}
    form = ctx.get("format")
    if form not in zhihu.FORMATS:
        add("NATIVE_FORMAT_INVALID", "blocking", "project has no valid Zhihu native format")
    draft_path = _inside(project, data.get("draft") or "draft.md")
    draft = ""
    if draft_path is None or not draft_path.is_file() or draft_path.is_symlink():
        add("DRAFT_MISSING", "blocking", "draft file is missing")
    else:
        if draft_path.stat().st_size > MAX_DRAFT_BYTES:
            add("DRAFT_TOO_LARGE", "blocking", "draft exceeds the bounded review size")
        else:
            try:
                draft = draft_path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                add("DRAFT_UNREADABLE", "blocking", f"draft is unreadable: {exc}")
    if draft:
        links = sorted(set(LINK.findall(draft)))
        if not links and form in ("answer", "article"):
            add("NO_VISIBLE_EVIDENCE", "blocking",
                "draft contains no visible HTTPS source link")
        _sentence_findings(draft, add)
    else:
        links = []
    details: Dict[str, Any] = {"links": links[:20], "link_count": len(links)}
    if form == "answer":
        details["answer"] = _answer_checks(project, data, draft, add)
    elif form == "article":
        details["article"] = _article_checks(data, draft, add)
    elif form == "pin":
        if not draft.strip():
            add("PIN_EMPTY", "blocking", "pin body is empty")
    claims = claim_evidence.check(project)
    if form in ("answer", "article") and claims["state"] != "VERIFIED":
        add("CLAIM_EVIDENCE_NOT_VERIFIED", "blocking",
            f"claim evidence is {claims['state']}: {claims['detail']}")
    blocking = [item for item in findings if item["severity"] == "blocking"]
    review_required = [item for item in findings if item["severity"] == "review_required"]
    return {
        "schema": SCHEMA, "project": project.name, "format": form,
        "ok": not blocking, "status": "READY_FOR_HUMAN_REVIEW" if not blocking else "NEEDS_REVISION",
        "blocking": blocking, "review_required": review_required, "findings": findings,
        "draft_sha256": _sha(draft.encode("utf-8")) if draft else None,
        "question_sha256": (_sha((project / "00_brief" / "zhihu-question.json").read_bytes())
                            if (project / "00_brief" / "zhihu-question.json").is_file() else None),
        "claim_evidence": {"state": claims["state"], "claims": claims["claims"]},
        "details": details,
        "heuristic_only": True,
        "limitations": [
            "Term overlap and markers cannot prove semantic relevance, factual truth or originality.",
            "Mentioning keywords can pass relevance checks; any HTTPS link can satisfy visible-evidence presence.",
            "Paraphrased repetition and qualitative unsupported statements may not be detected.",
        ],
        "human_review_required": True,
        "content_quality_passed": False,
        "production_ready": False, "publish_authorized": False,
        "network_used": False, "external_action": "none",
    }


def require(project: Path) -> Dict[str, Any]:
    report = review_project(project)
    if not report["ok"]:
        codes = ", ".join(item["code"] for item in report["blocking"])
        raise ValueError(f"ZHIHU_DRAFT_REVIEW_REQUIRED: {codes}")
    return report
