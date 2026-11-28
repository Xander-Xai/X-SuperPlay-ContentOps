"""Structured Value-Brief to Video Script & Multi-Platform Native Graphic Editorial Builder.

Turns a verified ``value-brief.json`` + grounded findings into:
1. Spoken-rhythm video scenes & narration (``x-superplay-1024`` evidence/stakes
   vs ``x-superplay-future-intelligence`` mechanism/code).
2. Genuine platform-differentiated graphic article packages (``wechat_article``,
   ``zhihu``, ``csdn``, ``x``) — never mechanical copy-paste across platforms.
3. Structured multi-template ``graphic-spec.json`` using the 7 light templates.

Nothing here invents numbers or fabricates first-person runs; all claims trace
to explicit ``source_ref`` entries and keep ``production_ready: false``.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Sequence

from contentops.workflow import content_value


def _clean_text(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def split_spoken_captions(text: str, *, max_chars: int = 18) -> List[str]:
    """Split natural Chinese/mixed prose into punchy 9:16 caption chunks (no mid-word breaks or tiny orphans)."""
    raw = _clean_text(text)
    if not raw:
        return []
    clauses = [c.strip() for c in re.split(r"[。！？；;!\?]+", raw) if c.strip()]
    out: List[str] = []
    for cl in clauses:
        subparts = [s.strip() for s in re.split(r"[，,、：:]+", cl) if s.strip()]
        clause_chunks: List[str] = []
        for part in subparts:
            if len(part) <= max_chars:
                clause_chunks.append(part)
                continue
            # Keep CJK+ASCII mixed tokens intact; split on spaces and only hyphenated slugs if huge
            tokens = [tok for tok in part.split(" ") if tok]
            buf = ""
            for tok in tokens:
                candidate = f"{buf} {tok}".strip() if buf else tok
                if len(candidate) <= max_chars:
                    buf = candidate
                else:
                    if buf:
                        clause_chunks.append(buf)
                    if len(tok) > max_chars + 10 and "-" in tok:
                        # Break long CLI flags/slugs cleanly on hyphens, never mid-identifier characters
                        sub_toks = [p for p in re.split(r"(-)", tok) if p]
                        h_buf = ""
                        for st in sub_toks:
                            if len(h_buf + st) <= max_chars + 4 or not h_buf:
                                h_buf += st
                            else:
                                clause_chunks.append(h_buf)
                                h_buf = st
                        buf = h_buf
                    else:
                        buf = tok
            if buf:
                clause_chunks.append(buf)
        # Merge ultra-short orphan tail chunks (e.g. '亿', '成本', '代码') into neighbor in the same clause
        merged: List[str] = []
        for ch in clause_chunks:
            if merged and len(re.sub(r"\s+", "", ch)) <= 3 and len(merged[-1]) + len(ch) <= max_chars + 6:
                merged[-1] = f"{merged[-1]} {ch}" if merged[-1][-1].isascii() and ch[0].isascii() else f"{merged[-1]}{ch}"
            else:
                merged.append(ch)
        out.extend(merged)
    return [line for line in out if line]


def estimate_spoken_seconds(text: str, *, rate_zh_cps: float = 4.2, min_s: float = 3.0) -> float:
    cleaned = _clean_text(text)
    if not cleaned:
        return min_s
    cjk = len(re.findall(r"[\u4e00-\u9fff]", cleaned))
    non_cjk_chars = max(0, len(cleaned) - cjk)
    secs = cjk / rate_zh_cps + non_cjk_chars / 12.0 + 0.65
    return round(max(min_s, secs), 2)


def build_video_draft_from_value_brief(
    value_brief: Mapping[str, Any],
    *,
    account_slug: str,
    title: str,
    evidence_pack: Optional[Mapping[str, Any]] = None,
    chart_series: Optional[Sequence[Mapping[str, Any]]] = None,
    chart_meta: Optional[Mapping[str, Any]] = None,
    code_excerpt: Optional[Mapping[str, Any]] = None,
    comparison_rows: Optional[Sequence[Mapping[str, Any]]] = None,
    evidence_images: Optional[Sequence[Mapping[str, Any]]] = None,
) -> Dict[str, Any]:
    """Build a multi-role, spoken-cadence video director spec & full script from a Value Brief."""
    is_1024 = account_slug == "x-superplay-1024"
    findings = [f for f in (value_brief.get("real_findings") or []) if isinstance(f, dict)]
    viewer_problem = _clean_text(value_brief.get("viewer_problem"))
    info_delta = _clean_text(value_brief.get("info_delta"))
    judgment = _clean_text(value_brief.get("creator_judgment"))
    limits = _clean_text(value_brief.get("applicability_and_limits"))
    takeaway = _clean_text(value_brief.get("actionable_takeaway"))
    hook_override = _clean_text(value_brief.get("hook_line"))
    source_summary = _clean_text(value_brief.get("primary_source_label") or "Verified Public Source")

    scenes: List[Dict[str, Any]] = []

    # Scene 1: 0-4s Sharp Conflict / Counter-Intuitive Hook
    if hook_override:
        s1_narr = hook_override
    else:
        s1_narr = (
            f"{viewer_problem}"
            if viewer_problem.endswith(("？", "?"))
            else f"{viewer_problem}——先看账本里的硬数字。" if is_1024 else f"{viewer_problem}。先拆开它的底层前提。"
        )
        if is_1024 and judgment:
            s1_narr = f"{s1_narr} {judgment.split('。')[0]}。"
    s1_narration = _clean_text(s1_narr)
    s1_img = evidence_images[0] if evidence_images else None
    s1_excerpt = value_brief.get("hook_excerpt") or (
        {"source": source_summary, "quote": findings[0].get("observation"), "highlight": findings[0].get("label")}
        if findings else None
    )
    scenes.append({
        "scene_id": "s01",
        "role": "hook_conflict",
        "duration_s": max(4.2, estimate_spoken_seconds(s1_narration)),
        "kicker": "X超玩·1024 · 商业与算力拆解" if is_1024 else "X超玩·未来智能 · 工程机制拆解",
        "headline": _clean_text(value_brief.get("hook_headline") or title),
        "subtext": info_delta or viewer_problem,
        "metrics": list(value_brief.get("hook_metrics") or value_brief.get("metrics") or [])[:3],
        "comparison_rows": list(comparison_rows or [])[:3],
        "evidence_excerpt": s1_excerpt,
        "narration": s1_narration,
        "captions": split_spoken_captions(s1_narration),
        "image_path": s1_img.get("path") if isinstance(s1_img, dict) else None,
        "source_type": s1_img.get("source_type") if isinstance(s1_img, dict) else None,
        "focus_box": s1_img.get("focus_box") if isinstance(s1_img, dict) else None,
        "source_label": source_summary,
    })

    # Scene 2: Quant Chart OR First Real Evidence Scene
    if chart_series:
        cmeta = dict(chart_meta or {})
        f0 = findings[0] if findings else {}
        s2_narr = _clean_text(
            cmeta.get("narration")
            or f"{f0.get('observation', '')} 这组对比直接决定后面的判断：{info_delta}"
        )
        scenes.append({
            "scene_id": "s02",
            "role": "chart_evidence",
            "grammar": "t3_finance_chart",
            "duration_s": max(6.0, estimate_spoken_seconds(s2_narr)),
            "kicker": _clean_text(cmeta.get("kicker") or "CORE NUMBERS · 核心数据核对"),
            "headline": _clean_text(cmeta.get("title") or title),
            "subtext": _clean_text(cmeta.get("summary") or f0.get("observation") or cmeta.get("unit") or ""),
            "metrics": list(value_brief.get("metrics") or [])[:3],
            "comparison_rows": list(comparison_rows or [])[:4],
            "evidence_excerpt": value_brief.get("chart_excerpt"),
            "chart_title": _clean_text(cmeta.get("chart_title") or cmeta.get("unit") or "VERIFIED METRICS"),
            "chart": {
                "kind": str(cmeta.get("kind") or "bar"),
                "unit": str(cmeta.get("unit") or ""),
                "prefix": str(cmeta.get("prefix") or ""),
                "suffix": str(cmeta.get("suffix") or ""),
                "decimals": int(cmeta.get("decimals") if cmeta.get("decimals") is not None else 1),
                "series": [dict(pt) for pt in chart_series],
                "highlight_index": cmeta.get("highlight_index"),
                "highlight_text": str(cmeta.get("highlight_text") or ""),
                "highlight_sub": str(cmeta.get("highlight_sub") or ""),
            },
            "narration": s2_narr,
            "captions": split_spoken_captions(s2_narr),
            "source_label": _clean_text(f0.get("source_ref") or source_summary),
        })
    elif len(evidence_images or []) >= 2:
        img2 = evidence_images[1]
        f0 = findings[0] if findings else {}
        s2_narr = _clean_text(f0.get("observation") or info_delta)
        scenes.append({
            "scene_id": "s02",
            "role": "real_evidence",
            "duration_s": max(5.5, estimate_spoken_seconds(s2_narr)),
            "kicker": "VERIFIED EVIDENCE · 一手文档/页面实证",
            "headline": _clean_text(img2.get("headline") or f0.get("label") or "关键实证对照"),
            "subtext": _clean_text(f0.get("observation") or ""),
            "evidence_excerpt": img2.get("excerpt") or ({"source": f0.get("source_ref"), "quote": f0.get("observation")} if f0 else None),
            "narration": s2_narr,
            "captions": split_spoken_captions(s2_narr),
            "image_path": img2.get("path"),
            "source_type": img2.get("source_type"),
            "focus_box": img2.get("focus_box"),
            "source_label": _clean_text(f0.get("source_ref") or source_summary),
        })

    # Scene 3: Mechanism Flow OR Financial / Structural Breakdown
    flow_nodes = list(value_brief.get("mechanism_nodes") or [])
    if not flow_nodes and findings:
        flow_nodes = [
            {
                "label": _clean_text(f.get("label") or f"关键发现 0{i}"),
                "detail": _clean_text(f.get("observation") or ""),
                "artifact": _clean_text(f.get("source_ref") or "source"),
                "status": "failure" if f.get("is_risk") else "ok",
            }
            for i, f in enumerate(findings[:4], start=1)
        ]
    if flow_nodes:
        f_mid = findings[1] if len(findings) > 1 else (findings[0] if findings else {})
        f_mid_lbl = _clean_text(f_mid.get("label") or "")
        default_mech_narr = (
            f"把{f_mid_lbl}摆进整条资金和算力链里看：{f_mid.get('observation', '')} {judgment}"
            if (is_1024 and f_mid_lbl)
            else f"{f_mid.get('observation', '')} 这背后的因果链很直接：{judgment}"
        )
        s3_narr = _clean_text(value_brief.get("mechanism_narration") or default_mech_narr)
        scenes.append({
            "scene_id": "s{0:02d}".format(len(scenes) + 1),
            "role": "mechanism_flow",
            "duration_s": max(6.5, estimate_spoken_seconds(s3_narr)),
            "kicker": "UNIT ECONOMICS & CHAIN" if is_1024 else "MECHANISM & ROOT CAUSE",
            "headline": _clean_text(value_brief.get("mechanism_headline") or "底层机制与关键链条拆解"),
            "nodes": flow_nodes[:4],
            "evidence_excerpt": value_brief.get("mechanism_excerpt"),
            "subtext": judgment,
            "narration": s3_narr,
            "captions": split_spoken_captions(s3_narr),
            "source_label": _clean_text(f_mid.get("source_ref") or source_summary),
        })

    # Scene 4: Code Walkthrough (for engineering topics / FI) OR Comparison Metrics
    if code_excerpt and code_excerpt.get("code_lines"):
        c_narr = _clean_text(
            code_excerpt.get("narration")
            or f"看 {code_excerpt.get('file_path') or '这段代码'} 的高亮行，关键改动就把原来的手写状态收进了原生边界。"
        )
        scenes.append({
            "scene_id": f"s{len(scenes)+1:02d}",
            "role": "code_walkthrough",
            "duration_s": max(6.0, estimate_spoken_seconds(c_narr)),
            "kicker": _clean_text(code_excerpt.get("kicker") or "CODE COMPARISON · 关键代码对照"),
            "headline": _clean_text(code_excerpt.get("headline") or "新旧写法核心差异"),
            "file_path": str(code_excerpt.get("file_path") or "example.html"),
            "code_lines": list(code_excerpt.get("code_lines") or [])[:10],
            "highlight_lines": list(code_excerpt.get("highlight_lines") or []),
            "callouts": list(code_excerpt.get("callouts") or []),
            "image_path": code_excerpt.get("image_path"),
            "source_type": code_excerpt.get("source_type"),
            "subtext": _clean_text(code_excerpt.get("subtext") or ""),
            "narration": c_narr,
            "captions": split_spoken_captions(c_narr),
            "source_label": _clean_text(code_excerpt.get("source_label") or source_summary),
        })

    # Scene 5: Failure Boundary / Cost & Risk
    metrics_tiles = list(value_brief.get("metrics") or [])
    if not metrics_tiles and comparison_rows:
        metrics_tiles = [
            {
                "label": _clean_text(r.get("item")),
                "value": _clean_text(r.get("measured")),
                "note": _clean_text(r.get("boundary") or ""),
                "tone": "problem" if str(r.get("status", "")).upper() in ("FAIL", "RISK", "WARN") else "success",
            }
            for r in list(comparison_rows)[:3]
        ]
    default_boundary_narr = (
        f"最后看硬约束与边界：{limits}"
        if is_1024
        else f"这套方案能成立，取决于一个前置条件：{limits}"
    )
    s5_narr = _clean_text(value_brief.get("boundary_narration") or default_boundary_narr)
    scenes.append({
        "scene_id": f"s{len(scenes)+1:02d}",
        "role": "failure_boundary",
        "duration_s": max(5.5, estimate_spoken_seconds(s5_narr)),
        "kicker": "COST & RISK BOUNDARY" if is_1024 else "LIMITS & FAILURE MODES",
        "headline": _clean_text(value_brief.get("boundary_headline") or "边界、成本与适用前提"),
        "metrics": metrics_tiles[:3],
        "comparison_rows": list(comparison_rows or [])[:4],
        "subtext": limits,
        "narration": s5_narr,
        "captions": split_spoken_captions(s5_narr),
        "source_label": "APPLICABILITY & LIMITS",
    })

    # Scene 6: Verdict & Actionable CTA
    default_verdict_narr = (
        f"落在行动上只看这一条：{takeaway}"
        if is_1024
        else f"工程落地时优先核对这步：{takeaway}"
    )
    s6_narr = _clean_text(value_brief.get("verdict_narration") or default_verdict_narr)
    scenes.append({
        "scene_id": f"s{len(scenes)+1:02d}",
        "role": "verdict_cta",
        "duration_s": max(4.8, estimate_spoken_seconds(s6_narr)),
        "kicker": "VERDICT · 结论与下一步",
        "headline": _clean_text(value_brief.get("verdict_headline") or "落地判断与可核对动作"),
        "subtext": takeaway,
        "cta_line": _clean_text(value_brief.get("cta_line") or takeaway),
        "narration": s6_narr,
        "captions": split_spoken_captions(s6_narr),
        "source_label": f"{'1024' if is_1024 else 'FI'} · VERIFIED EDITORIAL DRAFT",
    })

    full_narration = "\n".join(s["narration"] for s in scenes)
    total_dur = round(sum(float(s["duration_s"]) for s in scenes), 2)
    return {
        "schema": "contentops.director-spec/v1",
        "account": account_slug,
        "title": title,
        "total_duration_s": total_dur,
        "scenes": scenes,
        "full_narration": full_narration,
        "production_ready": False,
        "publish_authorized": False,
    }


def build_native_graphic_pack(
    value_brief: Mapping[str, Any],
    *,
    account_slug: str,
    title: str,
    platforms: Sequence[str] = ("wechat_article", "zhihu", "csdn", "x"),
    cards: Sequence[Mapping[str, Any]] = (),
    sections: Sequence[Mapping[str, Any]] = (),
    sources: Sequence[str] = (),
    tags: Sequence[str] = (),
    code_lang: str = "bash",
) -> Dict[str, Any]:
    """Construct platform-differentiated editorial payloads for WeChat, Zhihu, CSDN, and X."""
    viewer_problem = _clean_text(value_brief.get("viewer_problem"))
    info_delta = _clean_text(value_brief.get("info_delta"))
    judgment = _clean_text(value_brief.get("creator_judgment"))
    limits = _clean_text(value_brief.get("applicability_and_limits"))
    takeaway = _clean_text(value_brief.get("actionable_takeaway"))
    findings = [f for f in (value_brief.get("real_findings") or []) if isinstance(f, dict)]

    base_sections = list(sections)
    if not base_sections:
        base_sections = []
        for idx, f in enumerate(findings, start=1):
            paras: List[str] = []
            obs = _clean_text(f.get("observation"))
            if obs:
                paras.append(obs)
            mech = _clean_text(f.get("mechanism") or f.get("context") or f.get("detail") or "")
            if mech:
                paras.append(mech)
            imp = _clean_text(f.get("implication") or f.get("impact") or "")
            if imp:
                paras.append(imp)
            claim_tag = str(f.get("claim_kind") or "").strip().lower()
            prefix_tag = {"fact": "已披露事实", "inference": "结构推论", "opinion": "编辑判断"}.get(claim_tag, "来源核验")
            base_sections.append({
                "heading": _clean_text(f.get("label") or f"关键拆解 0{idx}"),
                "paragraphs": paras,
                "code": str(f.get("code") or ""),
                "code_lang": str(f.get("code_lang") or code_lang or "text"),
                "callout": _clean_text(f.get("callout") or f"{prefix_tag}：{f.get('source_ref', '见文末')}"),
            })

    def _weighted_len(txt: str) -> int:
        return sum(2 if ord(ch) > 127 else 1 for ch in txt)

    def _clip_clean(txt: str, limit: int, *, weighted: bool = False) -> str:
        t = txt.strip()
        measure = _weighted_len if weighted else len
        if measure(t) <= limit:
            return t
        # Trim conservatively until under limit without breaking ASCII words
        lo, hi = 1, len(t)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if measure(t[:mid]) <= max(10, limit - 2):
                lo = mid
            else:
                hi = mid - 1
        cut = t[:lo]
        for sep in ("。", "；", "！", "，", " "):
            idx_s = cut.rfind(sep)
            if idx_s >= int(len(cut) * 0.55):
                return cut[:idx_s].rstrip("，； ") + "。"
        if cut and cut[-1].isascii() and cut[-1].isalnum():
            sp = cut.rfind(" ")
            if sp >= int(len(cut) * 0.4):
                return cut[:sp].rstrip("，； ") + "…"
        return cut.rstrip("，； ") + "…"

    def _sent(txt: str) -> str:
        t = txt.strip()
        return t if (not t or t.endswith(("。", "！", "？", ".", "!", "?"))) else f"{t}。"

    def _join_title_suffix(base: str, suffix: str) -> str:
        clean_base = str(base or "").strip().rstrip("？?!！。.:： ")
        if not suffix:
            return clean_base
        sep = "｜" if ("：" in clean_base or ":" in clean_base) else "："
        return f"{clean_base}{sep}{suffix}"

    has_code = any(str(sec.get("code") or "").strip() for sec in base_sections)

    # Genuine platform differentiation (not cloned headlines, prefixes, or copy-pasted bodies)
    default_zh_suffix = "架构对比、适用边界与选型清单" if has_code else "公开数字背后的结构性取舍"
    zhihu_title = str(value_brief.get("zhihu_title") or _join_title_suffix(title, default_zh_suffix))
    zhihu_lead = (
        f"**核心判断**：{_sent(judgment)} "
        f"围绕「{viewer_problem}」，本文直接对照公开一手依据，按「机制/事实 → 结构对比 → 失效边界」拆清：{_sent(info_delta)}"
    )
    zhihu_sections = [
        {
            "heading": f"问题拆解 {idx}：{_clean_text(sec.get('heading'))}",
            "paragraphs": [
                _sent(p if p_i > 0 else f"从依据上看，{p}")
                for p_i, p in enumerate(sec.get("paragraphs") or [])
                if _clean_text(p)
            ] + (
                [f"边界核对：{_sent(sec.get('callout'))}"] if sec.get("callout") else []
            ),
            "code": sec.get("code"),
            "code_lang": sec.get("code_lang") or code_lang,
            "callout": f"适用界限：{_sent(limits)}" if idx == len(base_sections) else "",
        }
        for idx, sec in enumerate(base_sections, start=1)
    ] + [
        {
            "heading": "什么时候这套结论会失效？",
            "paragraphs": [
                f"前提约束：{_sent(limits)}",
                f"建议核对动作：{_sent(takeaway)}",
            ],
        }
    ]

    if has_code:
        csdn_title = str(value_brief.get("csdn_title") or f"【工程实录】{_join_title_suffix(title, '实战代码、运行步骤与避坑清单')}")
        csdn_lead = f"面向日常开发与 Agent 工程配置：围绕「{viewer_problem}」，整理可直接核对的命令、代码写法与兼容性回退点。**实践结论**：{_sent(judgment)}"
        csdn_close_heading = "上线前必查的兼容性与避坑清单"
    else:
        csdn_title = str(value_brief.get("csdn_title") or f"【数据拆解】{_join_title_suffix(title, '核心指标、口径核对与风险边界')}")
        csdn_lead = f"面向技术基础设施与算力成本评估：围绕「{viewer_problem}」，结合一手公开披露逐项核对会计口径、杠杆比与现金支出边界。**分析结论**：{_sent(judgment)}"
        csdn_close_heading = "评估算力架构前必查的风险边界"

    csdn_sections = [
        {
            "heading": sec.get("heading"),
            "paragraphs": [
                _sent(f"【要点 {idx}.{p_i + 1}】{p}")
                for p_i, p in enumerate(sec.get("paragraphs") or [])
                if _clean_text(p)
            ],
            "code": sec.get("code"),
            "code_lang": sec.get("code_lang") or code_lang,
            "callout": sec.get("callout"),
        }
        for idx, sec in enumerate(base_sections, start=1)
    ] + [
        {
            "heading": csdn_close_heading,
            "paragraphs": [
                f"- **边界约束**：{_sent(limits)}",
                f"- **可执行核对**：{_sent(takeaway)}",
            ],
        }
    ]

    wechat_sections = [
        {
            "heading": sec.get("heading"),
            "paragraphs": [_sent(p) for p in (sec.get("paragraphs") or []) if _clean_text(p)],
            "code": sec.get("code"),
            "code_lang": sec.get("code_lang") or code_lang,
            "callout": sec.get("callout") or "",
        }
        for sec in base_sections
    ] + [
        {
            "heading": "把结论放回实际场景：适用条件与核对清单",
            "paragraphs": [
                f"需要留意的是，{_sent(limits)}",
                f"落地时的第一步建议：{takeaway.rstrip('。')}——欢迎结合你手头正在评估的项目对照这项边界。",
            ],
            "callout": f"核心边界：{limits}",
        }
    ]

    figure_refs = [
        {
            "id": str(c.get("id")),
            "src": f"../cards/{c.get('id')}.png",
            "caption": _clean_text((c.get("data") or {}).get("title") or c.get("id")),
        }
        for c in list(cards or [])
        if isinstance(c, Mapping) and c.get("id") and "gzh-cover" not in str(c.get("id"))
    ]

    wechat_lead = f"{_sent(viewer_problem)} {_sent(info_delta)} 先给判断：{_sent(judgment)}"
    x_posts = [
        _clip_clean(f"{title}\n\n{_clip_clean(judgment, 130, weighted=True)}\n\n核心公开依据与关键拆解（Thread）：", 265, weighted=True),
    ]
    for idx, f in enumerate(findings[:3], start=1):
        obs = _clean_text(f.get("observation") or "")
        src = _clean_text(f.get("source_ref") or "")
        x_posts.append(_clip_clean(f"{idx}/ {obs} ({src})", 265, weighted=True))
    x_posts.append(_clip_clean(f"适用边界：{_sent(limits)} 下一步：{takeaway}", 265, weighted=True))

    return {
        "schema": "contentops.graphic-spec/v1",
        "account": account_slug,
        "platforms": [p for p in platforms if "xiaohongshu" not in p.casefold()],
        "cards": list(cards),
        "article": {
            "title": title,
            "lead": wechat_lead,
            "code_lang": code_lang,
            "figure_refs": figure_refs,
            "sections": wechat_sections,
            "sources": list(sources),
            "tags": list(tags),
            "platform_variants": {
                "zhihu": {"title": zhihu_title, "lead": zhihu_lead, "sections": zhihu_sections},
                "csdn": {"title": csdn_title, "lead": csdn_lead, "sections": csdn_sections},
                "x_thread": x_posts,
            },
        },
    }
