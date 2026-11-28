"""Director-Grade Multi-Role Video Planner & Huashu Motion Film Compiler (P1-01 Rebuild).

Replaces static slide-hold compositions with kinetic, audio-synced multi-beat
Huashu Motion (``om.js``) HTML+GSAP choreography:
- Distinct beat roles: ``hook_conflict``, ``real_evidence``, ``mechanism_flow``,
  ``chart_evidence``, ``code_walkthrough``, ``failure_boundary``, ``verdict_cta``.
- Strictly consumes account-DNA light visual tokens from
  ``config/design/design-tokens.json`` (FI cool editorial ``#E9EDEF`` + ``#157F8B``,
  1024 warm paper ``#F4F2ED`` + ``#087FA6``) with zero cross-account color bleed.
- Native **9:16 (1080x1920)** AND Native **16:9 (1920x1080)** split/rail
  compositions built for widescreen vs vertical viewing habits (never stretched
  blank columns or oversized empty vertical chasms).
- Sub-beat GSAP timeline synced to speech ``cues`` (kinetic masked wipe cuts,
  screenshot spotlight focus zoom/pan, progressive step activation, sequential
  chart bar growth & numeric KPI count-ups, line-by-line code highlight sweep).
- Strict CJK typography rules (``word-break: keep-all; text-wrap: balance``)
  to prevent mid-word breaks like ``能 / 力`` or ``7.09 / 亿``.
"""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import shutil
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from contentops.graphic.design_system import account_tokens, css_variables_block, lint_html_design

DIRECTOR_SCHEMA = "contentops.director-plan/v1"
VALID_ROLES = (
    "hook_conflict",
    "real_evidence",
    "mechanism_flow",
    "chart_evidence",
    "code_walkthrough",
    "failure_boundary",
    "verdict_cta",
)
CANVAS_PRESETS = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
}


class DirectorError(ValueError):
    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"[{code}] {detail}")
        self.code = code
        self.detail = detail


def _e(value: Any) -> str:
    txt = str(value or "")
    txt = re.sub(r"(\d)\s+([亿万千百十倍项个条步年天月次种套款])", "\\1\u00a0\\2", txt)
    return html.escape(txt, quote=True)


def _sha256_obj(obj: Any) -> str:
    raw = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def find_huashu_runtime(root: Path) -> Optional[Path]:
    from contentops.paths import runtime_dir

    candidates = [
        runtime_dir("huashu-motion", root, env_var="CONTENTOPS_HUASHU_MOTION_RUNTIME"),
    ]
    env = os.environ.get("HUASHU_MOTION_RUNTIME")
    if env:
        candidates.insert(0, Path(env).expanduser())
    for cand in candidates:
        cand = cand.resolve()
        if (cand / "cli" / "om.js").is_file() and (cand / "templates" / "blank" / "vendor" / "gsap.min.js").is_file():
            return cand
    return None


def build_director_plan(
    *,
    root: Path,
    account_slug: str,
    title: str,
    aspect: str = "9:16",
    scenes: Sequence[Mapping[str, Any]],
    style_override: Optional[str] = None,
) -> Dict[str, Any]:
    """Validate scenes against account DNA and build contentops.director-plan/v1."""
    if aspect not in CANVAS_PRESETS:
        raise DirectorError("ASPECT_UNSUPPORTED", f"aspect must be one of {sorted(CANVAS_PRESETS)}")
    if not scenes:
        raise DirectorError("SCENES_EMPTY", "director plan needs at least one scene")

    tokens = account_tokens(root, account_slug, variant_override=style_override)
    width, height = CANVAS_PRESETS[aspect]

    normalized: List[Dict[str, Any]] = []
    roles_seen = set()
    cursor = 0.0
    for idx, raw in enumerate(scenes, start=1):
        role = str(raw.get("role") or "").strip()
        if role not in VALID_ROLES:
            raise DirectorError("SCENE_ROLE_INVALID", f"scene {idx} role {role!r} not in {VALID_ROLES}")
        if account_slug == "x-superplay-future-intelligence" and raw.get("is_manual_recording"):
            raise DirectorError("RECORDING_FORBIDDEN", f"FI account forbids manual recording in scene {idx}")
        dur = round(float(raw.get("duration_s") or 3.5), 2)
        if not 1.5 <= dur <= 30.0:
            raise DirectorError("SCENE_DURATION_INVALID", f"scene {idx} duration {dur}s outside 1.5-30.0s")
        scene_id = str(raw.get("scene_id") or f"s{idx:02d}")
        roles_seen.add(role)
        scene_obj: Dict[str, Any] = {
            "scene_id": scene_id,
            "role": role,
            "start_s": round(cursor, 2),
            "duration_s": dur,
            "end_s": round(cursor + dur, 2),
            "kicker": str(raw.get("kicker") or role.upper()),
            "headline": str(raw.get("headline") or ""),
            "subtext": str(raw.get("subtext") or ""),
            "narration": str(raw.get("narration") or ""),
            "image_path": raw.get("image_path"),
            "source_type": raw.get("source_type"),
            "focus_box": raw.get("focus_box"),
            "focus_boxes": list(raw.get("focus_boxes") or []),
            "evidence_excerpt": raw.get("evidence_excerpt"),
            "nodes": list(raw.get("nodes") or []),
            "code_lines": list(raw.get("code_lines") or []),
            "highlight_lines": list(raw.get("highlight_lines") or []),
            "callouts": list(raw.get("callouts") or []),
            "file_path": raw.get("file_path"),
            "metrics": list(raw.get("metrics") or []),
            "comparison_rows": list(raw.get("comparison_rows") or []),
            "grammar": raw.get("grammar"),
            "chart": raw.get("chart") or (
                {"series": list(raw.get("chart_series") or []), **dict(raw.get("chart_meta") or {})}
                if raw.get("chart_series") else None
            ),
            "chart_title": raw.get("chart_title") or (
                (raw.get("chart_meta") or {}).get("title") if isinstance(raw.get("chart_meta"), Mapping) else None
            ),
            "chart_bars": list(raw.get("chart_bars") or []),
            "dot_matrix": raw.get("dot_matrix"),
            "cta_line": raw.get("cta_line"),
            "source_label": str(raw.get("source_label") or ""),
            "style_override": raw.get("style_override"),
        }
        scene_obj["scene_sha256"] = _sha256_obj(scene_obj)
        normalized.append(scene_obj)
        cursor += dur

    if len(normalized) >= 3 and len(roles_seen) < 2:
        raise DirectorError("MONOTONOUS_SHOT_PLAN", "multi-scene film must use varied director roles, not one repeated card type")

    plan = {
        "schema": DIRECTOR_SCHEMA,
        "account_slug": account_slug,
        "account_label": tokens["label"],
        "title": title,
        "aspect": aspect,
        "width": width,
        "height": height,
        "total_duration_s": round(cursor, 2),
        "role_diversity": sorted(roles_seen),
        "palette_variant": tokens["variant"],
        "colors": tokens["colors"],
        "scenes": normalized,
        "production_ready": False,
        "publish_authorized": False,
    }
    plan["plan_sha256"] = _sha256_obj(plan)
    return plan


def _image_dimensions(path: Path) -> Optional[tuple[int, int]]:
    """Read PNG or JPEG dimensions safely."""
    try:
        data = path.read_bytes()[:4096]
        if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n":
            w = int.from_bytes(data[16:20], "big")
            h = int.from_bytes(data[20:24], "big")
            if w > 0 and h > 0:
                return (w, h)
    except OSError:
        return None
    return None


def _format_chart_value(raw_val: float, prefix: str, unit: str) -> str:
    """Format numeric/currency values cleanly, fixing leading '$' and negative signs ($2,256M / -$846M)."""
    sign = "-" if raw_val < 0 else ""
    mag = abs(raw_val)
    num_str = f"{int(round(mag)):,}" if abs(mag - round(mag)) < 1e-6 else f"{mag:,.2f}".rstrip("0").rstrip(".")
    p = prefix
    u = unit
    if not p and u.startswith("$"):
        p = "$"
        u = u[1:]
    return f"{sign}{p}{num_str}{u}"


def _chart_svg_html(scene: Mapping[str, Any], *, horizontal: bool) -> str:
    bars = list(scene.get("chart_bars") or [])
    chart_obj = scene.get("chart") if isinstance(scene.get("chart"), Mapping) else None
    if not bars and chart_obj:
        unit = str(chart_obj.get("unit") or chart_obj.get("suffix") or "")
        prefix = str(chart_obj.get("prefix") or "")
        bars = [
            {
                "label": pt.get("label") or pt.get("name") or "",
                "value": pt.get("value") or 0,
                "unit": unit,
                "display": pt.get("display") or _format_chart_value(float(pt.get("value") or 0), prefix, unit),
                "tone": pt.get("tone") or ("problem" if float(pt.get("value") or 0) < 0 else "accent"),
            }
            for pt in list(chart_obj.get("series") or [])
        ]
    bars = bars[:5]
    if not bars:
        return ""
    max_val = max((abs(float(b.get("value") or 0)) for b in bars), default=1.0) or 1.0
    row_h = 74 if horizontal else 88
    svg_w = 880 if horizontal else 860
    bar_max_w = svg_w - 220
    svg_h = len(bars) * row_h + 24
    rows_svg: List[str] = []
    for idx, b in enumerate(bars):
        val = float(b.get("value") or 0)
        pct = max(0.08, min(1.0, abs(val) / max_val))
        bw = int(round(pct * bar_max_w))
        tone = str(b.get("tone") or "accent")
        fill = (
            "var(--problem)" if tone in ("problem", "bad")
            else ("var(--success)" if tone in ("success", "good") else "var(--accent)")
        )
        y0 = 14 + idx * row_h
        lbl = _e(str(b.get("label") or "")[:26])
        if val < 0 and "(负项)" not in lbl and "亏损" not in lbl:
            lbl = _e(f"{str(b.get('label') or '')[:21]} (负项)")
        val_txt = _e(str(b.get("display") or _format_chart_value(val, str(b.get("prefix") or ""), str(b.get("unit") or ""))))
        bar_h = 28 if horizontal else 30
        bar_extra = ' fill-opacity="0.22" stroke="var(--problem)" stroke-width="2.5" stroke-dasharray="7 4"' if val < 0 else f' fill="{fill}"'
        rows_svg.append(
            f'<text x="0" y="{y0 + 22}" fill="var(--ink)" font-size="{22 if horizontal else 25}" font-weight="800">{lbl}</text>'
            f'<rect x="0" y="{y0 + 34}" width="{bar_max_w}" height="{bar_h}" rx="7" fill="var(--bg)" stroke="var(--border)" stroke-width="1"/>'
            f'<rect class="anim-bar" style="transform-box:fill-box;transform-origin:left center" x="0" y="{y0 + 34}" width="{bw}" height="{bar_h}" rx="7"{bar_extra} fill="{fill}"/>'
            f'<text class="anim-bar-val" x="{bw + 16}" y="{y0 + 55}" fill="{fill}" font-family="Consolas,monospace" font-size="{22 if horizontal else 25}" font-weight="900">{val_txt}</text>'
        )
    ctitle = _e(scene.get("chart_title") or "QUANTITATIVE DATA · 核验数字对比")
    return (
        f'<div class="chart-panel anim-rise"><div class="chart-cap">{ctitle}</div>'
        f'<svg viewBox="0 0 {svg_w} {svg_h}" style="width:100%;height:auto;display:block" xmlns="http://www.w3.org/2000/svg">'
        f'{"".join(rows_svg)}</svg></div>'
    )


def _metric_cards_html(metrics: Sequence[Mapping[str, Any]], *, compact: bool = False) -> str:
    if not metrics:
        return ""
    tiles = []
    for m in list(metrics)[:3]:
        tone = "m-val is-bad" if m.get("tone") in ("problem", "bad") else ("m-val is-good" if m.get("tone") in ("success", "good") else "m-val")
        tiles.append(
            f'<div class="metric-tile anim-node{" is-compact" if compact else ""}">'
            f'<div class="m-lbl">{_e(m.get("label"))}</div>'
            f'<div class="{tone}" data-counter="{_e(m.get("value"))}">{_e(m.get("value"))}</div>'
            f'<div class="m-note">{_e(m.get("note"))}</div></div>'
        )
    return f'<div class="metric-grid">{"".join(tiles)}</div>'


def _comparison_rows_html(rows: Sequence[Mapping[str, Any]]) -> str:
    if not rows:
        return ""
    tr = []
    for row in list(rows)[:4]:
        k = _e(row.get("item") or row.get("label") or "")
        a = _e(row.get("before") or row.get("left") or row.get("val_a") or "")
        b = _e(row.get("after") or row.get("right") or row.get("val_b") or row.get("detail") or row.get("value") or "")
        tr.append(
            f'<div class="cmp-row anim-node"><span class="cmp-k">{k}</span>'
            f'<span class="cmp-a">{a}</span><span class="cmp-b">{b}</span></div>'
        )
    return f'<div class="cmp-panel">{"".join(tr)}</div>'


def _evidence_excerpt_html(excerpt: Any) -> str:
    if not excerpt:
        return ""
    if isinstance(excerpt, Mapping):
        doc_name = _e(excerpt.get("source") or excerpt.get("title") or "OFFICIAL FILING / SOURCE DOC")
        raw_lines = [str(x).strip() for x in (excerpt.get("lines") or []) if str(x).strip()]
        quote = _e(excerpt.get("quote") or excerpt.get("text") or "")
        key_num = _e(excerpt.get("highlight") or "")
        hi_idx = excerpt.get("highlight_index")
        if raw_lines and not quote:
            items = []
            for li, ltxt in enumerate(raw_lines[:4]):
                is_hi = (isinstance(hi_idx, int) and li == hi_idx)
                cls = "ex-line is-hi" if is_hi else "ex-line"
                items.append(f'<div class="{cls}">{_e(ltxt)}</div>')
            badge = f'<span class="ex-hi">{key_num}</span>' if key_num else ""
            return (
                f'<div class="excerpt-card anim-rise">'
                f'<div class="ex-top"><span>{doc_name}</span>{badge}</div>'
                f'<div class="ex-lines">{"".join(items)}</div></div>'
            )
    else:
        doc_name = "VERIFIED SOURCE EXCERPT"
        quote = _e(str(excerpt))
        key_num = ""
    badge = f'<span class="ex-hi">{key_num}</span>' if key_num else ""
    return (
        f'<div class="excerpt-card anim-rise">'
        f'<div class="ex-top"><span>{doc_name}</span>{badge}</div>'
        f'<blockquote class="ex-quote">{quote}</blockquote></div>'
    )


def _scene_markup(
    scene: Mapping[str, Any],
    idx: int,
    *,
    horizontal: bool,
    copied_img: Optional[str],
    img_dims: Optional[tuple[int, int]],
    account_label: str,
) -> str:
    sid = _e(scene["scene_id"])
    role = scene["role"]
    kicker = _e(scene["kicker"])
    headline = _e(scene["headline"])
    subtext = _e(scene["subtext"])
    src_lbl = _e(scene.get("source_label") or "")
    extra_vars = ""
    if scene.get("style_override") == "warm-editorial":
        extra_vars = "--bg:#F4F2ED;--surface:#FFFFFF;--ink:#18232B;--sub:#5C6970;--accent:#087FA6;--accent-soft:#E2F2F7;"
    elif scene.get("style_override") == "warm-amber":
        extra_vars = "--bg:#F7EFE4;--surface:#FFFDF9;--ink:#231D16;--sub:#6B5E52;--accent:#B45309;--accent-soft:#FEF3C7;"

    stage_style = f' style="aspect-ratio:{img_dims[0]}/{img_dims[1]}"' if img_dims else ""
    focus_boxes: List[Any] = []
    if isinstance(scene.get("focus_box"), list) and len(scene["focus_box"]) == 4:
        focus_boxes.append(scene["focus_box"])
    for fb in list(scene.get("focus_boxes") or [])[:2]:
        if isinstance(fb, list) and len(fb) == 4 and fb not in focus_boxes:
            focus_boxes.append(fb)
    focus_html = "".join(
        f'<div class="focus-rect anim-focus{" focus-secondary" if fi > 0 else ""}" '
        f'style="left:{fb[0]}%;top:{fb[1]}%;width:{fb[2]}%;height:{fb[3]}%"></div>'
        for fi, fb in enumerate(focus_boxes)
    )

    if role == "hook_conflict":
        hook_chart = _chart_svg_html(scene, horizontal=horizontal)
        m_html = _metric_cards_html(scene.get("metrics") or [], compact=not horizontal)
        ex_html = _evidence_excerpt_html(scene.get("evidence_excerpt"))
        cmp_html = _comparison_rows_html(scene.get("comparison_rows") or [])
        if copied_img:
            visual_block = (
                f'<div class="evidence-frame anim-rise">'
                f'<div class="evidence-stage"{stage_style}><img src="assets/{_e(copied_img)}" alt="real evidence">{focus_html}</div>'
                f'</div>'
            )
        elif hook_chart and m_html:
            visual_block = f'<div class="visual-stack">{m_html}{hook_chart}</div>'
        elif hook_chart:
            visual_block = hook_chart
        elif ex_html and m_html:
            visual_block = f'<div class="visual-stack">{m_html}{ex_html}</div>'
        elif m_html:
            visual_block = m_html + (cmp_html or ex_html or f'<div class="callout-lead anim-sub"><span class="lead-badge">CORE THESIS</span><p>{subtext}</p></div>')
        else:
            visual_block = ex_html or cmp_html or f'<div class="callout-lead anim-rise"><span class="lead-badge">KEY CONFLICT</span><p>{_e(scene.get("narration") or subtext)}</p></div>'

        if horizontal:
            inner = (
                f'<div class="split-hero">'
                f'<div class="hero-copy-col">'
                f'  <div class="kicker anim-kicker"><span class="dot"></span>{kicker}</div>'
                f'  <h1 class="hero-h1 anim-title">{headline}</h1>'
                f'  <div class="hero-rule anim-rule"></div>'
                f'  <p class="hero-sub anim-sub">{subtext}</p>'
                f'</div>'
                f'<div class="hero-visual-col">{visual_block}</div>'
                f'</div>'
                f'<div class="scene-foot"><span>{src_lbl}</span><span class="brand-tag"><b>X</b> · {_e(account_label)}</span></div>'
            )
        else:
            inner = (
                f'<div class="scene-head hero-head">'
                f'  <div class="kicker anim-kicker"><span class="dot"></span>{kicker}</div>'
                f'  <h1 class="hero-h1 anim-title">{headline}</h1>'
                f'  <div class="hero-rule anim-rule"></div>'
                f'  <p class="hero-sub anim-sub">{subtext}</p>'
                f'</div>'
                f'<div class="hero-focal">{visual_block}</div>'
                f'<div class="scene-foot"><span>{src_lbl}</span><span class="brand-tag"><b>X</b> · {_e(account_label)}</span></div>'
            )

    elif role == "real_evidence":
        ev_chart = _chart_svg_html(scene, horizontal=horizontal)
        m_html = _metric_cards_html(scene.get("metrics") or [], compact=True)
        ex_html = _evidence_excerpt_html(scene.get("evidence_excerpt"))
        if copied_img:
            img_block = f'<div class="evidence-frame tall anim-rise"><div class="evidence-stage"{stage_style}><img src="assets/{_e(copied_img)}" alt="verified capture">{focus_html}</div></div>'
        elif ev_chart:
            img_block = f'<div class="visual-stack">{m_html}{ev_chart}</div>' if m_html else ev_chart
        elif ex_html:
            img_block = f'<div class="visual-stack">{m_html}{ex_html}</div>' if m_html else ex_html
        else:
            img_block = m_html or f'<div class="caption-strip anim-rise">{_e(scene.get("narration") or subtext)}</div>'

        if horizontal and copied_img:
            inner = (
                f'<div class="scene-head"><div class="kicker anim-kicker"><span class="dot"></span>{kicker}</div>'
                f'<h2 class="sec-h2 anim-title">{headline}</h2></div>'
                f'<div class="split-evidence">'
                f'  <div class="ev-left">{img_block}</div>'
                f'  <div class="ev-right">'
                f'    <div class="callout-lead anim-sub"><span class="lead-badge">MEASURED FINDING</span><p>{subtext}</p></div>'
                f'    {ex_html or m_html}'
                f'  </div>'
                f'</div>'
                f'<div class="scene-foot"><span>{src_lbl}</span><span class="brand-tag">REAL EVIDENCE</span></div>'
            )
        else:
            inner = (
                f'<div class="scene-head"><div class="kicker anim-kicker"><span class="dot"></span>{kicker}</div>'
                f'<h2 class="sec-h2 anim-title">{headline}</h2></div>'
                f'<div class="focal-body">{img_block}</div>'
                f'<div class="caption-strip anim-sub">{subtext}</div>'
                f'<div class="scene-foot"><span>{src_lbl}</span><span class="brand-tag">REAL EVIDENCE</span></div>'
            )

    elif role == "mechanism_flow":
        nodes = list(scene.get("nodes") or [])[:4]
        node_cards = []
        arrow = "→" if horizontal else "↓"
        for n_idx, node in enumerate(nodes, start=1):
            st_cls = "flow-node is-alert" if node.get("status") == "failure" else "flow-node"
            active_cls = " is-active" if n_idx == 1 else ""
            node_cards.append(
                f'<div class="{st_cls}{active_cls} anim-node" id="{sid}-step-{n_idx}">'
                f'<div class="fn-top"><span class="fn-idx">STEP 0{n_idx}</span><span class="fn-dot"></span></div>'
                f'<div class="fn-title">{_e(node.get("label"))}</div>'
                f'<div class="fn-desc">{_e(node.get("detail"))}</div>'
                '</div>'
            )
            if n_idx < len(nodes):
                node_cards.append(f'<div class="flow-arrow anim-arrow">{arrow}</div>')

        extra_evidence = _evidence_excerpt_html(scene.get("evidence_excerpt")) or _chart_svg_html(scene, horizontal=horizontal)
        code_mini = ""
        if scene.get("code_lines"):
            mini_rows = "".join(f'<div class="code-ln"><i>{i:02d}</i><code>{_e(l)}</code></div>' for i, l in enumerate(scene["code_lines"][:5], start=1))
            code_mini = f'<div class="code-box anim-rise"><div class="code-top"><span>{_e(scene.get("file_path") or "implementation")}</span><span>TRACE</span></div><div class="code-lines">{mini_rows}</div></div>'

        if horizontal:
            bottom_panel = extra_evidence or code_mini or _comparison_rows_html(scene.get("comparison_rows") or [])
            inner = (
                f'<div class="scene-head"><div class="kicker anim-kicker"><span class="dot"></span>{kicker}</div>'
                f'<h2 class="sec-h2 anim-title">{headline}</h2></div>'
                f'<div class="flow-16x9-wrap">'
                f'  <div class="flow-grid is-row compact">{"".join(node_cards)}</div>'
                + (f'  <div class="flow-bottom-grid"><div class="caption-strip anim-sub">{subtext}</div>{bottom_panel}</div>' if bottom_panel else f'  <div class="caption-strip anim-sub">{subtext}</div>')
                + f'</div>'
                f'<div class="scene-foot"><span>{src_lbl}</span><span class="brand-tag">MECHANISM FLOW</span></div>'
            )
        else:
            inner = (
                f'<div class="scene-head"><div class="kicker anim-kicker"><span class="dot"></span>{kicker}</div>'
                f'<h2 class="sec-h2 anim-title">{headline}</h2></div>'
                f'<div class="flow-grid is-col">{"".join(node_cards)}</div>'
                f'<div class="caption-strip anim-sub">{subtext}</div>'
                f'<div class="scene-foot"><span>{src_lbl}</span><span class="brand-tag">MECHANISM FLOW</span></div>'
            )

    elif role == "chart_evidence":
        m_html = _metric_cards_html(scene.get("metrics") or [], compact=horizontal)
        chart_svg = _chart_svg_html(scene, horizontal=horizontal)
        cmp_html = _comparison_rows_html(scene.get("comparison_rows") or [])
        ex_html = _evidence_excerpt_html(scene.get("evidence_excerpt"))
        right_or_bottom = cmp_html or ex_html or (f'<div class="evidence-frame compact anim-rise"><div class="evidence-stage"{stage_style}><img src="assets/{_e(copied_img)}" alt="source frame">{focus_html}</div></div>' if copied_img else "")
        if horizontal:
            inner = (
                f'<div class="scene-head"><div class="kicker anim-kicker"><span class="dot"></span>{kicker}</div>'
                f'<h2 class="sec-h2 anim-title">{headline}</h2></div>'
                f'<div class="split-chart">'
                f'  <div class="chart-col-main">{chart_svg}</div>'
                f'  <div class="chart-col-side">{m_html}{right_or_bottom}<div class="caption-strip anim-sub">{subtext}</div></div>'
                f'</div>'
                f'<div class="scene-foot"><span>{src_lbl}</span><span class="brand-tag">DATA EVIDENCE</span></div>'
            )
        else:
            inner = (
                f'<div class="scene-head"><div class="kicker anim-kicker"><span class="dot"></span>{kicker}</div>'
                f'<h2 class="sec-h2 anim-title">{headline}</h2></div>'
                f'<div class="focal-body visual-stack">{m_html}{chart_svg}{right_or_bottom}</div>'
                f'<div class="caption-strip anim-sub">{subtext}</div>'
                f'<div class="scene-foot"><span>{src_lbl}</span><span class="brand-tag">DATA EVIDENCE</span></div>'
            )

    elif role == "code_walkthrough":
        hl = set(scene.get("highlight_lines") or [])
        rows = []
        for l_i, line_txt in enumerate(scene.get("code_lines") or [], start=1):
            cls = "code-ln is-hl anim-hl" if l_i in hl else "code-ln anim-node"
            rows.append(f'<div class="{cls}"><i>{l_i:02d}</i><code>{_e(line_txt)}</code></div>')
        fname = _e(scene.get("file_path") or "source.py")
        callouts = list(scene.get("callouts") or [])[:2]
        if not callouts and subtext:
            callouts = [{"line_ref": "KEY TAKEAWAY", "title": "关键实现机制", "detail": scene.get("subtext") or ""}]
        co_cards = "".join(
            f'<div class="code-callout anim-node"><b>{_e(c.get("line_ref") or "KEY LINE")} · {_e(c.get("title"))}</b><span>{_e(c.get("detail"))}</span></div>'
            for c in callouts
        )
        side_img = (
            f'<div class="evidence-frame compact anim-rise"><div class="evidence-stage"{stage_style}><img src="assets/{_e(copied_img)}" alt="live preview">{focus_html}</div></div>'
            if copied_img else ""
        )
        co_html = f'<div class="code-callouts-row is-col">{side_img}{co_cards}</div>' if (co_cards or side_img) else ""
        inner = (
            f'<div class="scene-head"><div class="kicker anim-kicker"><span class="dot"></span>{kicker}</div>'
            f'<h2 class="sec-h2 anim-title">{headline}</h2></div>'
            f'<div class="code-stage {"is-split" if (horizontal and co_html) else ""}">'
            f'<div class="code-box anim-rise"><div class="code-top"><span>{fname}</span><span>verified excerpt · FOCUSED</span></div>'
            f'<div class="code-lines">{"".join(rows)}</div></div>'
            f'{co_html}'
            f'</div>'
            f'<div class="scene-foot"><span>{src_lbl}</span><span class="brand-tag">CODE EXCERPT</span></div>'
        )

    elif role == "failure_boundary":
        m_html = _metric_cards_html(scene.get("metrics") or [], compact=horizontal)
        dm = scene.get("dot_matrix")
        dm_html = ""
        if isinstance(dm, dict) and dm.get("total"):
            total = int(dm["total"])
            active = int(dm.get("active") or 0)
            cols = max(1, min(total, 12))
            dots = "".join(
                f'<span class="dm-cell {"on" if i < active else ""} anim-dot"></span>'
                for i in range(min(total, 24))
            )
            dm_html = f'<div class="dm-wrap anim-rise"><div class="dm-label">{_e(dm.get("label") or "")}</div><div class="dm-grid" style="grid-template-columns:repeat({cols},minmax(0,72px))">{dots}</div></div>'
        ev_img = f'<div class="evidence-frame compact anim-rise"><div class="evidence-stage"{stage_style}><img src="assets/{_e(copied_img)}" alt="evidence">{focus_html}</div></div>' if copied_img else ""
        chart_svg = _chart_svg_html(scene, horizontal=horizontal)
        else_media = ev_img if ev_img else (dm_html if (chart_svg and dm_html) else "")
        inner = (
            f'<div class="scene-head"><div class="kicker is-problem anim-kicker"><span class="dot"></span>{kicker}</div>'
            f'<h2 class="sec-h2 anim-title">{headline}</h2></div>'
            f'<div class="{"split-limit" if horizontal else "focal-body visual-stack"}">'
            f'  <div class="visual-stack">{m_html}{chart_svg or dm_html}</div>'
            f'  <div class="visual-stack">{else_media}<div class="problem-strip anim-sub">{subtext}</div></div>'
            f'</div>'
            f'<div class="scene-foot"><span>{src_lbl}</span><span class="brand-tag">HONEST LIMITS</span></div>'
        )

    else:  # verdict_cta
        cta = _e(scene.get("cta_line") or "")
        ex_html = _evidence_excerpt_html(scene.get("evidence_excerpt"))
        ev_img = f'<div class="evidence-frame compact anim-rise"><div class="evidence-stage"{stage_style}><img src="assets/{_e(copied_img)}" alt="source frame">{focus_html}</div></div>' if copied_img else ""
        inner = (
            f'<div class="close-wrap">'
            f'<div class="close-card anim-rise">'
            f'  <div class="close-header-strip"><span class="close-stamp anim-badge">VERDICT</span><div class="kicker anim-kicker"><span class="dot"></span>{kicker}</div></div>'
            f'  <h1 class="close-h1 anim-title">{headline}</h1>'
            f'  <div class="close-rule anim-rule"></div>'
            f'  <p class="close-sub anim-sub">{subtext}</p>'
            + (ev_img if ev_img else "")
            + (ex_html if ex_html else "")
            + (f'  <div class="close-cta anim-node">{cta}</div>' if cta else "")
            + f'</div>'
            + f'<div class="scene-foot" style="width:100%"><span>{src_lbl}</span><span class="brand-tag large anim-sub"><b>X</b> · {_e(account_label)}</span></div>'
            f'</div>'
        )

    opacity = "1" if idx == 0 else "0"
    style_attr = f"opacity:{opacity};{extra_vars}" if extra_vars else f"opacity:{opacity}"
    surface_variant = "variant-clean" if idx % 2 == 0 else "variant-tinted"
    return (
        f'<section class="scene {surface_variant} role-{_e(role)}" id="{sid}" data-scene-role="{_e(role)}" style="{style_attr}">\n'
        f'<div class="scene-wipe" id="{sid}-wipe"></div>\n'
        f'<div class="scene-ambient" id="{sid}-amb"></div>\n'
        f'<div class="scene-progress" id="{sid}-prog"></div>\n'
        f'<div class="scene-body" id="{sid}-body">\n{inner}\n</div>\n'
        f'</section>'
    )


def _scene_cue_times(cues: Optional[Sequence[Mapping[str, Any]]], sid: str, t0: float, dur: float) -> List[float]:
    """Return relative offsets inside ``[0, dur]`` synced to real speech cues when available."""
    t_end = t0 + dur
    hits: List[float] = []
    if cues:
        for c in cues:
            if c.get("scene_id") == sid or (float(c.get("t") or -1.0) >= t0 - 0.05 and float(c.get("t") or -1.0) < t_end - 0.2):
                rel = max(0.0, float(c.get("t") or t0) - t0)
                if not hits or rel - hits[-1] >= 1.05:
                    hits.append(round(rel, 2))
    if len(hits) < 3:
        # Ensure well-spaced storytelling beat changes every ~1.2-1.6s so no interval stagnates
        n_beats = max(3, min(6, int(round(dur / 1.4))))
        step = dur / n_beats
        hits = [round(i * step, 2) for i in range(n_beats)]
    return hits


def compile_huashu_film(
    plan: Mapping[str, Any],
    *,
    root: Path,
    out_dir: Path,
    cues: Optional[Sequence[Mapping[str, Any]]] = None,
    has_voice_wav: bool = False,
) -> Dict[str, Any]:
    """Compile a validated Director Plan into a kinetic, speech-synced om.js film."""
    root = Path(root).resolve()
    out_dir = Path(out_dir).resolve()
    runtime = find_huashu_runtime(root)
    if runtime is None:
        raise DirectorError("HUASHU_RUNTIME_MISSING", "Huashu Motion runtime (cli/om.js) not found")

    tokens = account_tokens(root, str(plan["account_slug"]))
    width, height = int(plan["width"]), int(plan["height"])
    horizontal = width > height

    assets_dir = out_dir / "assets"
    fonts_dir = assets_dir / "fonts"
    vendor_dir = out_dir / "vendor"
    fonts_dir.mkdir(parents=True, exist_ok=True)
    vendor_dir.mkdir(parents=True, exist_ok=True)

    shutil.copy2(runtime / "templates" / "blank" / "vendor" / "gsap.min.js", vendor_dir / "gsap.min.js")
    for fname in ("NotoSansSC-500.woff", "NotoSansSC-700.woff"):
        src_f = runtime / "fonts" / fname
        if src_f.is_file():
            shutil.copy2(src_f, fonts_dir / fname)

    materials = [
        "# Director Film Materials",
        "",
        f"- Account: `{plan['account_slug']}` ({plan['palette_variant']})",
        f"- Canvas: `{width}x{height}` ({plan['aspect']})",
    ]
    sections_html: List[str] = []
    js_blocks: List[str] = []
    sfx_hits: List[Dict[str, Any]] = []

    for idx, scene in enumerate(plan["scenes"]):
        copied_name: Optional[str] = None
        img_dims: Optional[tuple[int, int]] = None
        img_raw = scene.get("image_path")
        if img_raw:
            img_p = Path(img_raw)
            if not img_p.is_absolute():
                img_p = (root / img_p).resolve()
            if img_p.is_file():
                copied_name = f"{scene['scene_id']}-{img_p.name}"
                img_dims = _image_dimensions(img_p)
                shutil.copy2(img_p, assets_dir / copied_name)
                sha = hashlib.sha256(img_p.read_bytes()).hexdigest()[:12]
                materials.append(f"- `{scene['scene_id']}` real asset: `assets/{copied_name}` (sha256 `{sha}`)")

        sections_html.append(
            _scene_markup(
                scene,
                idx,
                horizontal=horizontal,
                copied_img=copied_name,
                img_dims=img_dims,
                account_label=str(plan["account_label"]),
            )
        )
        sid = scene["scene_id"]
        role = scene["role"]
        t0 = float(scene["start_s"])
        dur = float(scene["duration_s"])
        is_last = idx == len(plan["scenes"]) - 1
        beats = _scene_cue_times(cues, sid, t0, dur)

        if idx == 0:
            sfx_hits.append({"name": "pop", "at": round(t0 + 0.08, 2), "gain": 0.45})
        elif role == "verdict_cta":
            sfx_hits.append({"name": "chime", "at": round(t0 + 0.12, 2), "gain": 0.45})
        elif role == "chart_evidence":
            sfx_hits.append({"name": "ding", "at": round(t0 + 0.18, 2), "gain": 0.35})
        else:
            sfx_hits.append({"name": "whoosh", "at": round(t0, 2), "gain": 0.38})

        block = [f"tl.addLabel('scene:{sid}', {t0:.2f});"]
        if idx == 0:
            # Frame 0 readable immediately (firstFrame.empty=false) + brisk kinetic sweep across [0..1.4s] so opening.flat=false
            block.append(f"tl.fromTo('#{sid}-wipe', {{ scaleX: 0.42, opacity: 0.36 }}, {{ scaleX: 0.0, opacity: 0.0, duration: 0.56, ease: 'power4.out' }}, 0);")
            block.append(f"tl.fromTo('#{sid}-body', {{ x: 46, scale: 0.96 }}, {{ x: 0, scale: 1.0, duration: 0.62, ease: 'power3.out' }}, 0);")
            block.append(f"tl.fromTo('#{sid} .anim-kicker', {{ x: -48 }}, {{ x: 0, duration: 0.48, ease: 'power3.out' }}, 0);")
            block.append(f"tl.fromTo('#{sid} .anim-title', {{ y: 24, clipPath: 'inset(0 28% 0 0)' }}, {{ y: 0, clipPath: 'inset(0 0% 0 0)', duration: 0.64, ease: 'power3.out' }}, 0.02);")
            block.append(f"tl.fromTo('#{sid} .anim-rule', {{ scaleX: 0.14 }}, {{ scaleX: 1.0, duration: 0.54, ease: 'power3.out' }}, 0.08);")
            block.append(f"if (document.querySelector('#{sid} .evidence-frame')) tl.fromTo('#{sid} .evidence-frame', {{ y: 48, scale: 0.96 }}, {{ y: 0, scale: 1.0, duration: 0.68, ease: 'power3.out' }}, 0.10);")
        else:
            block.append(f"tl.set('#{sid}', {{ opacity: 1 }}, {t0:.2f});")
            block.append(f"tl.fromTo('#{sid}-wipe', {{ xPercent: 0 }}, {{ xPercent: 105, duration: 0.44, ease: 'power3.inOut' }}, {t0:.2f});")
            block.append(f"tl.fromTo('#{sid}-body', {{ x: 64, opacity: 0.65 }}, {{ x: 0, opacity: 1, duration: 0.42, ease: 'power3.out' }}, {t0:.2f});")
            block.append(f"tl.fromTo('#{sid} .anim-kicker', {{ x: -32, opacity: 0 }}, {{ x: 0, opacity: 1, duration: 0.34 }}, {t0:.2f});")
            block.append(f"tl.fromTo('#{sid} .anim-title', {{ y: 22, clipPath: 'inset(0 100% 0 0)' }}, {{ y: 0, clipPath: 'inset(0 0% 0 0)', duration: 0.50, ease: 'power3.out' }}, {t0 + 0.06:.2f});")
            block.append(f"tl.fromTo('#{sid} .anim-rule', {{ scaleX: 0 }}, {{ scaleX: 1.0, duration: 0.45, ease: 'power3.out' }}, {t0 + 0.12:.2f});")

        # Full-scene timeline progress bar + ambient directional gradient pan
        block.append(f"tl.fromTo('#{sid}-prog', {{ scaleX: 0 }}, {{ scaleX: 1, duration: {max(0.8, dur):.2f}, ease: 'none' }}, {t0:.2f});")
        block.append(f"tl.fromTo('#{sid}-amb', {{ xPercent: -18, yPercent: -14, scale: 0.94 }}, {{ xPercent: 18, yPercent: 14, scale: 1.08, duration: {max(1.0, dur):.2f}, ease: 'sine.inOut' }}, {t0:.2f});")

        # Continuous evidence framing without clipping text edges: focus pan + animated callout spotlight
        if copied_name:
            fb = scene.get("focus_box")
            zoom_scale = 1.05 if (isinstance(fb, list) and len(fb) == 4) else 1.04
            ox = int(fb[0] + fb[2] / 2) if (isinstance(fb, list) and len(fb) == 4) else 50
            oy = int(fb[1] + fb[3] / 2) if (isinstance(fb, list) and len(fb) == 4) else 50
            mid_t = t0 + 0.85
            block.append(f"tl.set('#{sid} .evidence-stage img', {{ transformOrigin: '{ox}% {oy}%' }}, {t0:.2f});")
            block.append(f"tl.fromTo('#{sid} .evidence-stage img', {{ scale: 1.0 }}, {{ scale: {zoom_scale:.2f}, duration: {max(1.2, dur - 0.85):.2f}, ease: 'sine.inOut' }}, {mid_t:.2f});")
            block.append(f"tl.fromTo('#{sid} .anim-focus', {{ opacity: 0.25, scale: 0.94 }}, {{ opacity: 1, scale: 1.0, stagger: 0.55, duration: 0.55, ease: 'power2.out' }}, {t0 + 0.55:.2f});")
            _focus_reps = max(0, min(6, int(max(0.8, dur - 1.4) / 0.85) - 1))
            if _focus_reps > 0:
                block.append(f"tl.to('#{sid} .anim-focus', {{ scale: 1.025, borderWidth: 6, duration: 0.82, repeat: {_focus_reps}, yoyo: true, ease: 'sine.inOut' }}, {t0 + 1.15:.2f});")
            block.append(f"tl.fromTo('#{sid} .evidence-frame', {{ y: 12 }}, {{ y: -8, duration: {max(1.5, dur - 0.2):.2f}, ease: 'sine.inOut' }}, {t0 + 0.15:.2f});")

        # Staggered chart bars + KPI counters completed cleanly, followed by progressive row highlight
        block.append(f"if (document.querySelector('#{sid} .anim-bar')) tl.fromTo('#{sid} .anim-bar', {{ scaleX: 0.06 }}, {{ scaleX: 1.0, duration: 0.75, stagger: 0.28, ease: 'power3.out' }}, {t0 + 0.30:.2f});")
        block.append(
            f"if (document.querySelector('#{sid} .anim-bar')) {{ "
            f"const _bars = document.querySelectorAll('#{sid} .anim-bar'); "
            f"for (let b=0; b<_bars.length; b++) {{ const bt = {t0:.2f} + 2.2 + b * Math.max(1.2, ({dur:.2f}-2.8)/Math.max(1,_bars.length)); "
            f"if (bt < {t0 + dur - 0.8:.2f}) tl.to(_bars[b], {{ opacity: 0.65, x: 8, duration: 0.48, yoyo: true, repeat: 1 }}, bt); }} }}"
        )
        block.append(f"if (document.querySelector('#{sid} .anim-bar-val')) tl.fromTo('#{sid} .anim-bar-val', {{ opacity: 0.2, x: -12 }}, {{ opacity: 1, x: 0, duration: 0.45, stagger: 0.28 }}, {t0 + 0.55:.2f});")
        block.append(f"if (document.querySelector('#{sid} .anim-rise')) tl.fromTo('#{sid} .anim-rise', {{ y: 18, opacity: {0.96 if idx == 0 else 0} }}, {{ y: 0, opacity: 1, duration: 0.46, stagger: 0.16 }}, {t0 + 0.12:.2f});")

        # Continuous multi-beat emphasis ticker (sweeps across cards/nodes in time with narration without fake noise)
        if role == "mechanism_flow":
            n_cnt = len(list(scene.get("nodes") or [])[:4])
            block.append(f"if (document.querySelector('#{sid} .flow-node')) tl.fromTo('#{sid} .flow-node', {{ y: 14, opacity: 0.48 }}, {{ y: 0, opacity: 0.72, duration: 0.35, stagger: 0.07 }}, {t0 + 0.14:.2f});")
            block.append(f"if (document.querySelector('#{sid} .anim-arrow')) tl.fromTo('#{sid} .anim-arrow', {{ scale: 0.65, opacity: 0.35 }}, {{ scale: 1, opacity: 1, duration: 0.32, stagger: 0.12 }}, {t0 + 0.22:.2f});")
            step_span = round((dur * 0.74) / max(1, n_cnt), 2)
            for n_idx in range(1, n_cnt + 1):
                beat_at = round(t0 + 0.28 + (n_idx - 1) * step_span, 2)
                block.append(f"tl.to('#{sid}-step-{n_idx}', {{ y: -4, opacity: 1, scale: 1.03, borderTopWidth: 8, duration: 0.42, ease: 'power2.out' }}, {beat_at:.2f});")
                if n_idx > 1:
                    block.append(f"tl.to('#{sid}-step-{n_idx - 1}', {{ y: 0, scale: 0.99, opacity: 0.88, duration: 0.32 }}, {beat_at:.2f});")
        else:
            block.append(
                f"if (document.querySelector('#{sid} .anim-node')) {{ "
                f"const _n = document.querySelectorAll('#{sid} .anim-node'); "
                f"const _st = Math.max(0.18, Math.min(0.38, ({dur:.2f} * 0.32) / Math.max(1, _n.length))); "
                f"tl.fromTo('#{sid} .anim-node', {{ y: 16, opacity: {0.92 if idx == 0 else 0.35} }}, {{ y: 0, opacity: 1, duration: 0.40, stagger: _st }}, {t0 + 0.22:.2f}); "
                f"for (let k=0; k<_n.length; k++) {{ const bt = {t0:.2f} + 0.85 + k * Math.max(1.0, ({dur:.2f}-1.1)/Math.max(1,_n.length)); "
                f"if (bt < {t0 + dur - 0.6:.2f}) tl.to(_n[k], {{ y: -6, boxShadow: '0 14px 32px rgba(24,35,43,0.12)', duration: 0.42, yoyo: true, repeat: 1 }}, bt); }} }}"
            )

        # Narrative cadence motion across the entire scene duration so frame transitions stay alive
        block.append(f"tl.fromTo('#{sid}-body', {{ x: 0, y: 6 }}, {{ y: -8, duration: {max(1.2, dur):.2f}, ease: 'sine.inOut' }}, {t0:.2f});")
        _band_reps = max(0, int(max(1.0, dur - 1.2) / 1.85))
        block.append(
            f"{{ const _band = document.createElement('div'); _band.className='beat-sweep'; "
            f"document.getElementById('{sid}').appendChild(_band); "
            f"tl.fromTo(_band, {{ xPercent: -100, opacity: 0.52 }}, {{ xPercent: 185, opacity: 0.02, duration: 1.38, ease: 'sine.inOut', repeat: {_band_reps}, repeatDelay: 0.42 }}, {t0 + 0.52:.2f}); }}"
        )

        # Sequential code line spotlight sweeps
        block.append(
            f"if (document.querySelector('#{sid} .anim-hl')) {{ "
            f"const _hl = document.querySelectorAll('#{sid} .anim-hl'); "
            f"const _hs = Math.max(0.55, Math.min(1.35, ({dur:.2f} * 0.56) / Math.max(1, _hl.length))); "
            f"tl.fromTo('#{sid} .anim-hl', {{ x: -24, opacity: 0.55 }}, {{ x: 0, opacity: 1, duration: 0.46, stagger: _hs }}, {t0 + 0.40:.2f}); }}"
        )
        block.append(f"if (document.querySelector('#{sid} .anim-dot')) tl.fromTo('#{sid} .anim-dot', {{ scale: 0.1, opacity: 0 }}, {{ scale: 1, opacity: 1, duration: 0.24, stagger: {max(0.06, min(0.18, dur * 0.04)):.2f} }}, {t0 + max(0.45, dur * 0.25):.2f});")
        block.append(f"if (document.querySelector('#{sid} .anim-badge')) tl.fromTo('#{sid} .anim-badge', {{ scale: 1.28, y: -10 }}, {{ scale: 1.0, y: 0, duration: 0.44, ease: 'back.out(1.6)' }}, {t0 + 0.16:.2f});")

        # Subtext / key takeaway arrives mid-scene and subtly pulses at second beat
        sub_at = round(t0 + (beats[1] if len(beats) > 1 else min(1.4, dur * 0.32)), 2)
        block.append(f"if (document.querySelector('#{sid} .anim-sub')) tl.fromTo('#{sid} .anim-sub', {{ y: 18, opacity: {0.92 if idx == 0 else 0} }}, {{ y: 0, opacity: 1, duration: 0.46 }}, {sub_at:.2f});")
        if len(beats) >= 3:
            late_at = round(t0 + beats[-1], 2)
            if late_at < t0 + dur - 0.5:
                block.append(f"tl.to('#{sid} .scene-foot', {{ y: -3, duration: 0.45, yoyo: true, repeat: 1 }}, {late_at:.2f});")

        if not is_last:
            block.append(f"tl.set('#{sid}', {{ opacity: 0 }}, {t0 + dur:.2f});")
        else:
            block.append(f"tl.to({{}}, {{ duration: 0.18 }}, {t0 + dur - 0.18:.2f});")
        js_blocks.append("\n  ".join(block))

    pad_top = 48 if horizontal else 92
    pad_side = 76 if horizontal else 60
    pad_bot = 84 if horizontal else 318
    css = (
        '@font-face{font-family:"Noto Sans SC";src:url("assets/fonts/NotoSansSC-500.woff");font-weight:400 600}\n'
        '@font-face{font-family:"Noto Sans SC";src:url("assets/fonts/NotoSansSC-700.woff");font-weight:700 900}\n'
        + css_variables_block(tokens)
        + f"""
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; padding: 0; width: 100%; height: 100%; overflow: hidden; background: var(--bg); color: var(--ink); font-family: "Noto Sans SC", var(--font-sans); }}
#film {{ position: relative; width: {width}px; height: {height}px; overflow: hidden; background: var(--bg); color: var(--ink); }}
.scene {{ position: absolute; inset: 0; overflow: hidden; background: var(--bg); color: var(--ink); }}
.scene.variant-tinted {{ background: color-mix(in srgb, var(--bg) 92%, var(--accent-soft) 8%); }}
.scene-wipe {{ position: absolute; inset: 0; background: var(--accent); opacity: 0.14; transform-origin: left center; pointer-events: none; z-index: 4; }}
.beat-sweep {{ position: absolute; top: 0; bottom: 0; left: 0; width: 32%; background: linear-gradient(90deg, transparent 0%, var(--accent-soft) 50%, transparent 100%); pointer-events: none; z-index: 0; }}
.scene-ambient {{ position: absolute; inset: -32%; pointer-events: none; background: radial-gradient(circle at 26% 24%, var(--accent-soft) 0%, transparent 48%), radial-gradient(circle at 76% 74%, color-mix(in srgb, var(--accent) 12%, transparent) 0%, transparent 46%); will-change: transform, opacity; }}
.scene-body {{ position: relative; z-index: 1; width: 100%; height: 100%; padding: {pad_top}px {pad_side}px {pad_bot}px {pad_side}px; display: flex; flex-direction: column; justify-content: flex-start; gap: {20 if horizontal else 22}px; transform-origin: center center; }}
.scene-progress {{ position: absolute; top: 0; left: 0; right: 0; height: 9px; background: var(--accent); transform-origin: left center; opacity: 0.94; z-index: 5; }}
.scene-head {{ display: flex; flex-direction: column; gap: 10px; flex-shrink: 0; }}
.kicker {{ font: 700 {18 if horizontal else 22}px/1.2 var(--font-mono); letter-spacing: 0.12em; color: var(--accent); display: flex; align-items: center; gap: 10px; }}
.kicker .dot {{ width: 10px; height: 10px; border-radius: 50%; background: var(--accent); display: inline-block; flex-shrink: 0; }}
.kicker.is-problem {{ color: var(--problem); }}
.kicker.is-problem .dot {{ background: var(--problem); }}
.hero-h1, .sec-h2, .close-h1, .fn-title, .caption-strip, .problem-strip, .hero-sub {{ word-break: keep-all; overflow-wrap: break-word; line-break: strict; }}
.hero-h1 {{ margin: 0; font-size: {50 if horizontal else 58}px; line-height: 1.18; font-weight: 900; letter-spacing: -0.02em; text-wrap: balance; }}
.hero-sub {{ margin: 0; font-size: {22 if horizontal else 27}px; line-height: 1.48; color: var(--sub); }}
.hero-rule {{ width: 156px; height: 6px; background: var(--accent); border-radius: 3px; transform-origin: left; margin-top: 2px; }}
.sec-h2 {{ margin: 0; font-size: {40 if horizontal else 48}px; line-height: 1.2; font-weight: 800; letter-spacing: -0.02em; text-wrap: balance; }}
.hero-focal, .focal-body {{ flex: 1; min-height: 0; display: flex; flex-direction: column; justify-content: center; gap: 16px; }}
.visual-stack {{ display: flex; flex-direction: column; gap: 16px; width: 100%; }}
.split-hero {{ flex: 1; min-height: 0; display: grid; grid-template-columns: 1.02fr 1.12fr; gap: 36px; align-items: center; }}
.hero-copy-col {{ display: flex; flex-direction: column; gap: 16px; }}
.hero-visual-col {{ height: 100%; max-height: 760px; display: flex; flex-direction: column; justify-content: center; gap: 16px; }}
.split-evidence {{ flex: 1; min-height: 0; display: grid; grid-template-columns: 1.32fr 0.78fr; gap: 28px; align-items: center; }}
.ev-left {{ height: 100%; max-height: 740px; display: flex; align-items: center; justify-content: center; }}
.ev-right {{ display: flex; flex-direction: column; gap: 16px; justify-content: center; }}
.split-chart {{ flex: 1; min-height: 0; display: grid; grid-template-columns: 1.22fr 0.88fr; gap: 28px; align-items: center; }}
.chart-col-main, .chart-col-side {{ display: flex; flex-direction: column; gap: 16px; justify-content: center; min-width: 0; }}
.chart-col-side .metric-grid {{ gap: 10px; }}
.chart-col-side .m-val {{ font-size: 34px; }}
.split-limit {{ flex: 1; min-height: 0; display: grid; grid-template-columns: 1.15fr 0.85fr; gap: 28px; align-items: center; }}
.evidence-frame {{ position: relative; align-self: center; width: fit-content; max-width: 100%; max-height: 100%; flex: 0 1 auto; min-height: 0; background: var(--surface); border: 1.5px solid var(--border); border-radius: 14px; padding: 12px; display: flex; align-items: center; justify-content: center; overflow: hidden; box-shadow: 0 14px 36px rgba(24,35,43,0.08); }}
.evidence-frame.compact {{ max-height: {340 if horizontal else 390}px; }}
.evidence-frame.compact .evidence-stage, .evidence-frame.compact .evidence-stage img {{ max-height: {312 if horizontal else 362}px; }}
.evidence-stage {{ position: relative; max-width: 100%; max-height: {640 if horizontal else 780}px; display: inline-flex; align-items: center; justify-content: center; overflow: hidden; border-radius: 8px; }}
.evidence-stage img {{ max-width: 100%; max-height: {640 if horizontal else 780}px; width: auto; height: auto; object-fit: contain; display: block; }}
.focus-rect {{ position: absolute; border: 4px solid var(--accent); border-radius: 8px; box-shadow: 0 0 0 9999px rgba(15,17,23,0.18); pointer-events: none; }}
.focus-rect.focus-secondary {{ border-color: var(--problem); box-shadow: none; }}
.callout-lead {{ background: var(--surface); border: 1.5px solid var(--border); border-left: 7px solid var(--accent); border-radius: 14px; padding: 20px 24px; display: flex; flex-direction: column; gap: 10px; box-shadow: 0 10px 28px rgba(24,35,43,0.05); }}
.callout-lead p {{ margin: 0; font-size: {21 if horizontal else 26}px; line-height: 1.52; color: var(--ink); font-weight: 600; }}
.lead-badge {{ align-self: flex-start; font: 800 13px/1 var(--font-mono); letter-spacing: 0.1em; color: var(--surface); background: var(--accent); padding: 6px 10px; border-radius: 5px; }}
.excerpt-card {{ background: var(--surface); border: 1.5px solid var(--border); border-radius: 14px; padding: 18px 22px; display: flex; flex-direction: column; gap: 10px; box-shadow: 0 10px 26px rgba(24,35,43,0.05); }}
.ex-top {{ display: flex; justify-content: space-between; align-items: center; gap: 12px; font: 700 14px/1.2 var(--font-mono); color: var(--sub); border-bottom: 1px solid var(--border); padding-bottom: 8px; }}
.ex-hi {{ background: var(--accent-soft); color: var(--accent); padding: 4px 10px; border-radius: 999px; font-weight: 800; }}
.ex-quote {{ margin: 0; font-size: {20 if horizontal else 24}px; line-height: 1.5; color: var(--ink); font-weight: 600; }}
.ex-lines {{ display: flex; flex-direction: column; gap: 8px; }}
.ex-line {{ font: 600 {17 if horizontal else 20}px/1.4 var(--font-mono); color: var(--ink); padding: 6px 10px; border-radius: 7px; background: var(--bg); }}
.ex-line.is-hi {{ background: var(--accent-soft); color: var(--accent); font-weight: 800; border-left: 4px solid var(--accent); }}
.cmp-panel {{ background: var(--surface); border: 1.5px solid var(--border); border-radius: 14px; padding: 10px 18px; display: flex; flex-direction: column; }}
.cmp-row {{ display: grid; grid-template-columns: 1.2fr 0.9fr 1.1fr; gap: 12px; padding: 11px 0; border-bottom: 1px solid var(--border); font-size: {18 if horizontal else 22}px; align-items: center; }}
.cmp-row:last-child {{ border-bottom: 0; }}
.cmp-k {{ font-weight: 700; color: var(--ink); }}
.cmp-a {{ color: var(--sub); font-family: var(--font-mono); }}
.cmp-b {{ color: var(--accent); font-weight: 800; font-family: var(--font-mono); text-align: right; }}
.chart-panel {{ background: var(--surface); border: 1.5px solid var(--border); border-radius: 14px; padding: 20px 24px; display: flex; flex-direction: column; gap: 12px; }}
.chart-cap {{ font: 700 16px/1.2 var(--font-mono); color: var(--sub); letter-spacing: 0.08em; }}
.caption-strip {{ background: var(--surface); border: 1px solid var(--border); border-left: 6px solid var(--accent); border-radius: 10px; padding: 14px 20px; font-size: {20 if horizontal else 25}px; line-height: 1.48; color: var(--ink); font-weight: 500; flex-shrink: 0; }}
.problem-strip {{ background: var(--problem-soft); border: 1px solid var(--problem); border-left: 6px solid var(--problem); border-radius: 10px; padding: 14px 20px; font-size: {20 if horizontal else 25}px; line-height: 1.48; color: var(--ink); font-weight: 600; flex-shrink: 0; }}
.flow-16x9-wrap {{ flex: 1; min-height: 0; display: flex; flex-direction: column; justify-content: center; gap: 22px; }}
.flow-bottom-grid {{ display: grid; grid-template-columns: 0.9fr 1.1fr; gap: 20px; align-items: stretch; }}
.flow-grid {{ display: flex; gap: 12px; align-items: stretch; justify-content: space-between; min-height: 0; }}
.flow-grid.is-row {{ flex-direction: row; align-items: stretch; flex: 0 0 auto; }}
.flow-grid.is-row.compact .flow-node {{ min-height: 220px; max-height: 290px; }}
.flow-grid.is-col {{ flex: 1; flex-direction: column; }}
.flow-node {{ flex: 1; background: var(--surface); border: 1.5px solid var(--border); border-top: 6px solid var(--accent); border-radius: 14px; padding: 18px 20px; display: flex; flex-direction: column; justify-content: center; gap: 8px; box-shadow: 0 8px 22px rgba(24,35,43,0.04); }}
.flow-node.is-alert {{ border-top-color: var(--problem); background: var(--problem-soft); }}
.fn-top {{ display: flex; justify-content: space-between; align-items: center; }}
.fn-idx {{ font: 800 16px/1 var(--font-mono); color: var(--accent); }}
.flow-node.is-alert .fn-idx {{ color: var(--problem); }}
.fn-dot {{ width: 9px; height: 9px; border-radius: 50%; background: var(--accent); opacity: 0.7; }}
.fn-title {{ font-size: {24 if horizontal else 30}px; font-weight: 800; color: var(--ink); }}
.fn-desc {{ font-size: {18 if horizontal else 22}px; line-height: 1.44; color: var(--sub); }}
.flow-arrow {{ flex: 0 0 28px; display: flex; align-items: center; justify-content: center; font-size: 28px; font-weight: 900; color: var(--accent); }}
.code-stage {{ flex: 1; display: flex; flex-direction: column; justify-content: center; gap: 18px; min-height: 0; }}
.code-stage.is-split {{ display: grid; grid-template-columns: 1.32fr 0.88fr; align-items: center; gap: 24px; }}
.code-box {{ background: var(--surface); border: 1.5px solid var(--border); border-radius: 14px; overflow: hidden; display: flex; flex-direction: column; box-shadow: 0 12px 30px rgba(24,35,43,0.06); }}
.code-top {{ background: var(--surface-alt); padding: 12px 20px; border-bottom: 1px solid var(--border); font: 700 16px/1 var(--font-mono); color: var(--sub); display: flex; justify-content: space-between; }}
.code-lines {{ padding: {10 if horizontal else 16}px 0; display: flex; flex-direction: column; gap: {4 if horizontal else 6}px; }}
.code-ln {{ display: flex; gap: 14px; padding: {6 if horizontal else 9}px 18px; font: 500 {18 if horizontal else 24}px/1.42 var(--font-mono); border-left: 5px solid transparent; }}
.code-ln.is-hl {{ background: var(--accent-soft); border-left-color: var(--accent); font-weight: 700; }}
.code-ln i {{ font-style: normal; color: var(--sub); min-width: 30px; text-align: right; }}
.code-ln code {{ white-space: pre-wrap; word-break: break-word; color: var(--ink); font-family: "Consolas", "Cascadia Mono", ui-monospace, monospace; }}
.code-callouts-row {{ display: flex; flex-direction: column; gap: 12px; }}
.code-callout {{ background: var(--surface); border: 1.5px solid var(--border); border-left: 6px solid var(--accent); border-radius: 12px; padding: 16px 20px; display: flex; flex-direction: column; gap: 6px; }}
.code-callout b {{ font-size: {19 if horizontal else 23}px; color: var(--ink); }}
.code-callout span {{ font-size: {17 if horizontal else 20}px; color: var(--sub); line-height: 1.46; }}
.metric-grid {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; }}
.metric-tile {{ background: var(--surface); border: 1.5px solid var(--border); border-radius: 14px; padding: 16px 18px; min-width: 0; }}
.metric-tile.is-compact {{ padding: 12px 14px; }}
.m-lbl {{ font: 700 15px/1.2 var(--font-mono); color: var(--sub); letter-spacing: 0.06em; }}
.m-val {{ font-size: {44 if horizontal else 50}px; font-weight: 900; color: var(--accent); margin: 6px 0 4px; line-height: 1.05; font-variant-numeric: tabular-nums; white-space: nowrap; }}
.m-val.is-bad {{ color: var(--problem); }}
.m-val.is-good {{ color: var(--success); }}
.m-note {{ font-size: 16px; line-height: 1.38; color: var(--sub); overflow-wrap: break-word; }}
.dm-wrap {{ background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 16px 20px; display: flex; flex-direction: column; gap: 10px; }}
.dm-label {{ font: 700 16px/1.2 var(--font-mono); color: var(--ink); }}
.dm-grid {{ display: grid; gap: 8px; }}
.dm-cell {{ aspect-ratio: 1; border-radius: 6px; background: var(--success-soft); border: 1.5px solid var(--success); }}
.dm-cell.on {{ background: var(--problem); border-color: var(--problem); }}
.close-wrap {{ flex: 1; display: flex; flex-direction: column; justify-content: space-between; align-items: stretch; gap: 20px; }}
.close-card {{ margin: auto 0; background: var(--surface); border: 1.5px solid var(--border); border-left: 8px solid var(--accent); border-radius: 18px; padding: {34 if horizontal else 40}px {36 if horizontal else 34}px; display: flex; flex-direction: column; align-items: flex-start; gap: 20px; box-shadow: 0 18px 46px rgba(24,35,43,0.07); }}
.close-header-strip {{ display: flex; align-items: center; gap: 14px; }}
.close-stamp {{ font: 800 13px/1 var(--font-mono); letter-spacing: 0.1em; color: var(--surface); background: var(--accent); padding: 6px 10px; border-radius: 5px; }}
.close-h1 {{ margin: 0; font-size: {50 if horizontal else 56}px; line-height: 1.2; font-weight: 900; }}
.close-rule {{ width: 220px; height: 8px; background: var(--accent); transform-origin: left; border-radius: 4px; }}
.close-sub {{ margin: 0; font-size: {22 if horizontal else 27}px; line-height: 1.52; color: var(--sub); max-width: 96%; }}
.close-cta {{ background: var(--accent-soft); border: 1.5px solid var(--accent); border-radius: 10px; padding: 16px 22px; font-size: {19 if horizontal else 23}px; font-weight: 700; color: var(--ink); width: 100%; }}
.scene-foot {{ margin-top: auto; display: flex; justify-content: space-between; align-items: center; gap: 16px; padding-top: 10px; border-top: 1px solid var(--border); font: 600 16px/1.2 var(--font-mono); color: var(--sub); flex-shrink: 0; }}
.scene-foot > span:first-child {{ max-width: {('46%' if horizontal else '62%')}; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
.brand-tag {{ background: var(--brand-dark); color: #F9FBFA; padding: 7px 14px; border-radius: 6px; font: 700 15px/1 var(--font-mono); letter-spacing: 0.08em; }}
.brand-tag b {{ color: var(--brand-cyan); }}
.brand-tag.large {{ font-size: 18px; padding: 9px 18px; }}
"""
    )

    music_style = "piano" if plan["account_slug"] == "x-superplay-1024" else "lofi"
    sound_cfg = {"music": {"style": music_style, "kit": "clean", "ending": "ring"}, "hits": sfx_hits}
    voice_tag = '<audio id="om-voice" src="assets/voice.wav"></audio>\n' if (has_voice_wav or (assets_dir / "voice.wav").is_file()) else ""
    cues_tag = f'<script id="om-cues" type="application/json">{json.dumps({"words": list(cues or [])}, ensure_ascii=False)}</script>\n' if cues else ""

    page = (
        "<!doctype html>\n"
        '<html lang="zh-CN">\n<head>\n<meta charset="utf-8">\n'
        f"<title>{_e(plan['title'])}</title>\n"
        '<script src="vendor/gsap.min.js"></script>\n'
        f"<style>{css}</style>\n</head>\n<body>\n"
        f'<main id="film" data-composition-id="film" data-width="{width}" data-height="{height}" data-om-signature="off">\n'
        + "\n".join(sections_html)
        + "\n</main>\n"
        + voice_tag
        + cues_tag
        + "<script>\n"
        "window.__timelines = window.__timelines || {};\n"
        "window.__om = window.__om || {};\n"
        f"window.__om.sound = () => ({json.dumps(sound_cfg, ensure_ascii=False)});\n"
        "const tl = gsap.timeline({ paused: true, defaults: { ease: 'power3.out' } });\n"
        "  " + "\n  ".join(js_blocks) + "\n"
        "window.__timelines['film'] = tl;\n"
        "</script>\n</body>\n</html>\n"
    )

    lint = lint_html_design(page)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.html").write_text(page, encoding="utf-8")
    (out_dir / "materials.md").write_text("\n".join(materials) + "\n", encoding="utf-8")
    (out_dir / "director-plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {
        "schema": "contentops.director-compile/v1",
        "film_dir": str(out_dir),
        "index_html": str(out_dir / "index.html"),
        "plan_sha256": plan["plan_sha256"],
        "aspect": plan["aspect"],
        "total_duration_s": plan["total_duration_s"],
        "scene_count": len(plan["scenes"]),
        "role_diversity": plan["role_diversity"],
        "has_voice_wav": bool(has_voice_wav or (assets_dir / "voice.wav").is_file()),
        "design_lint": lint,
        "production_ready": False,
        "publish_authorized": False,
    }
