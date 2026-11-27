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
    """Split natural Chinese/mixed prose into punchy 9:16 caption chunks (no mid-word breaks)."""
    raw = _clean_text(text)
    if not raw:
        return []
    clauses = [c.strip() for c in re.split(r"[。！？；;!\?]+", raw) if c.strip()]
    out: List[str] = []
    for cl in clauses:
        subparts = [s.strip() for s in re.split(r"[，,、：:]+", cl) if s.strip()]
        for part in subparts:
            if len(part) <= max_chars:
                out.append(part)
                continue
            # Split cleanly on whitespace/ASCII boundaries when possible
            words = part.split(" ")
            buf = ""
            for w in words:
                candidate = f"{buf} {w}".strip() if buf else w
                if len(candidate) <= max_chars:
                    buf = candidate
                else:
                    if buf:
                        out.append(buf)
                    while len(w) > max_chars:
                        out.append(w[:max_chars])
                        w = w[max_chars:]
                    buf = w
            if buf:
                out.append(buf)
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
            f"你有没有想过：{viewer_problem}"
            if not viewer_problem.endswith("？") and not viewer_problem.endswith("?")
            else viewer_problem
        )
        if is_1024 and judgment:
            s1_narr = f"{s1_narr} {judgment.split('。')[0]}。"
    s1_narration = _clean_text(s1_narr)
    s1_img = evidence_images[0] if evidence_images else None
    scenes.append({
        "scene_id": "s01",
        "role": "hook_conflict",
        "duration_s": max(4.2, estimate_spoken_seconds(s1_narration)),
        "kicker": "X超玩·1024 · 商业与算力拆解" if is_1024 else "X超玩·未来智能 · 工程机制拆解",
        "headline": _clean_text(value_brief.get("hook_headline") or title),
        "subtext": info_delta or viewer_problem,
        "metrics": list(value_brief.get("hook_metrics") or value_brief.get("metrics") or [])[:3],
        "narration": s1_narration,
        "captions": split_spoken_captions(s1_narration),
        "image_path": s1_img.get("path") if isinstance(s1_img, dict) else None,
        "focus_box": s1_img.get("focus_box") if isinstance(s1_img, dict) else None,
        "source_label": source_summary,
    })

    # Scene 2: Quant Chart OR First Real Evidence Scene
    if chart_series:
        cmeta = dict(chart_meta or {})
        f0 = findings[0] if findings else {}
        s2_narr = _clean_text(
            cmeta.get("narration")
            or f"{f0.get('observation', '')} 这组数字背后，{info_delta}"
        )
        scenes.append({
            "scene_id": "s02",
            "role": "chart_evidence",
            "grammar": "t3_finance_chart",
            "duration_s": max(6.0, estimate_spoken_seconds(s2_narr)),
            "kicker": _clean_text(cmeta.get("kicker") or "CORE NUMBERS · 核心数据核对"),
            "headline": _clean_text(cmeta.get("title") or title),
            "subtext": _clean_text(cmeta.get("unit") or f0.get("observation") or ""),
            "metrics": list(value_brief.get("metrics") or [])[:3],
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
            "narration": s2_narr,
            "captions": split_spoken_captions(s2_narr),
            "image_path": img2.get("path"),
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
        s3_narr = _clean_text(
            value_brief.get("mechanism_narration")
            or f"拆开底层账本和机制来看：{f_mid.get('observation', '')} {judgment}"
        )
        scenes.append({
            "scene_id": f"s{len(scenes)+1:02d}",
            "role": "mechanism_flow",
            "duration_s": max(6.5, estimate_spoken_seconds(s3_narr)),
            "kicker": "UNIT ECONOMICS & CHAIN" if is_1024 else "MECHANISM & ROOT CAUSE",
            "headline": _clean_text(value_brief.get("mechanism_headline") or "底层机制与关键链条拆解"),
            "nodes": flow_nodes[:4],
            "subtext": judgment,
            "narration": s3_narr,
            "captions": split_spoken_captions(s3_narr),
            "source_label": _clean_text(f_mid.get("source_ref") or source_summary),
        })

    # Scene 4: Code Walkthrough (for engineering topics / FI) OR Comparison Metrics
    if code_excerpt and code_excerpt.get("code_lines"):
        c_narr = _clean_text(code_excerpt.get("narration") or "看这段核心实现，一行写法直接决定上限和可维护性。")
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
    s5_narr = _clean_text(
        value_brief.get("boundary_narration")
        or f"不过这里有两条硬限制必须说清楚：{limits}"
    )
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
    s6_narr = _clean_text(
        value_brief.get("verdict_narration")
        or f"给你一条可以直接拿去对照的建议：{takeaway} 你在实际项目里更看重这一步里的哪个取舍？评论区说说你的场景。"
    )
    scenes.append({
        "scene_id": f"s{len(scenes)+1:02d}",
        "role": "verdict_cta",
        "duration_s": max(4.8, estimate_spoken_seconds(s6_narr)),
        "kicker": "VERDICT · 结论与下一步",
        "headline": _clean_text(value_brief.get("verdict_headline") or "看完怎么用：两条可验证动作"),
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
        base_sections = [
            {
                "heading": _clean_text(f.get("label") or f"核心事实与拆解 0{idx}"),
                "paragraphs": [_clean_text(f.get("observation"))],
                "code": str(f.get("code") or ""),
                "callout": _clean_text(f.get("callout") or f"来源核验：{f.get('source_ref', '见文末')}"),
            }
            for idx, f in enumerate(findings, start=1)
        ]

    # Genuine platform differentiation (not cloned prefixes)
    zhihu_title = str(value_brief.get("zhihu_title") or f"{title}（附一手数据与边界拆解）")
    zhihu_lead = f"**核心判断**：{judgment} 针对读者常见困惑（{viewer_problem}），本文逐项拆解：{info_delta}"
    zhihu_sections = [
        {
            "heading": sec.get("heading"),
            "paragraphs": list(sec.get("paragraphs") or []),
            "code": sec.get("code"),
            "callout": sec.get("callout") or f"边界条件：{limits}",
        }
        for sec in base_sections
    ] + [
        {
            "heading": "什么时候这套逻辑会失效？",
            "paragraphs": [limits, f"给决策者的可验证建议：{takeaway}"],
        }
    ]

    csdn_title = str(value_brief.get("csdn_title") or f"【工程实录】{title}：核心配置、对照代码与避坑清单")
    csdn_lead = f"本文针对 `{viewer_problem}` 问题，基于一手公开资料整理可复现步骤与关键对照。**结论速览**：{judgment}"
    csdn_sections = list(base_sections) + [
        {
            "heading": "上线前必查的边界与避坑清单",
            "paragraphs": [limits, f"推荐下一步验证动作：{takeaway}"],
        }
    ]

    wechat_lead = f"{viewer_problem} {info_delta} 先说一个可核验的判断：{judgment}"
    x_posts = [
        f"{title}\n\n{judgment[:120]}\n\n以下 3 条关键事实，全部来自可核验公开记录：",
    ]
    for idx, f in enumerate(findings[:3], start=1):
        obs = _clean_text(f.get("observation") or "")
        src = _clean_text(f.get("source_ref") or "")
        x_posts.append(f"{idx}/ {obs[:160]} ({src})")
    x_posts.append(f"适用边界：{limits[:140]}\n下一步：{takeaway[:120]}")

    return {
        "schema": "contentops.graphic-spec/v1",
        "account": account_slug,
        "platforms": [p for p in platforms if "xiaohongshu" not in p.casefold()],
        "cards": list(cards),
        "article": {
            "title": title,
            "lead": wechat_lead,
            "code_lang": code_lang,
            "sections": base_sections + [
                {
                    "heading": "适用范围、代价与下一步动作",
                    "paragraphs": [limits, takeaway],
                    "callout": f"核心判断汇总：{judgment}",
                }
            ],
            "sources": list(sources),
            "tags": list(tags),
            "platform_variants": {
                "zhihu": {"title": zhihu_title, "lead": zhihu_lead, "sections": zhihu_sections},
                "csdn": {"title": csdn_title, "lead": csdn_lead, "sections": csdn_sections},
                "x_thread": x_posts,
            },
        },
    }
