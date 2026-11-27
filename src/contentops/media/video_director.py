"""Director-Grade Multi-Role Video Planner & Huashu Motion Film Compiler (T08).

Replaces the historical "14/14 flat explain black-text-card" pattern with an
explicit Director Plan (``contentops.director-plan/v1``) that compiles into a
real, continuous-animation Huashu Motion (``om.js``) HTML+GSAP composition.

Key capabilities:
- Distinct beat roles: ``hook_conflict``, ``real_evidence``, ``mechanism_flow``,
  ``code_walkthrough``, ``failure_boundary``, ``verdict_cta``.
- Strictly consumes account-DNA light visual tokens from
  ``config/design/design-tokens.json`` (FI soft-engineering ``#E9EDEF``,
  1024 warm-editorial ``#F4F2ED``); never copies dark ``#0F1117`` onto body scenes.
- Enforces account hard boundaries (FI refuses ``recording`` scenes; generated
  visuals stay ``evidence_capable: false``).
- Native **9:16 (1080×1920)** AND Native **16:9 (1920×1080)** layouts with true
  horizontal grid reflow (not blurred pillarboxes).
- Per-scene content hash (``scene_sha256``) for partial-shot editing verification.
"""

from __future__ import annotations

import hashlib
import html
import json
import os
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
    return html.escape(str(value or ""), quote=True)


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
            "focus_box": raw.get("focus_box"),
            "nodes": list(raw.get("nodes") or []),
            "code_lines": list(raw.get("code_lines") or []),
            "highlight_lines": list(raw.get("highlight_lines") or []),
            "callouts": list(raw.get("callouts") or []),
            "file_path": raw.get("file_path"),
            "metrics": list(raw.get("metrics") or []),
            "grammar": raw.get("grammar"),
            "chart": raw.get("chart"),
            "chart_title": raw.get("chart_title"),
            "chart_bars": list(raw.get("chart_bars") or []),
            "dot_matrix": raw.get("dot_matrix"),
            "cta_line": raw.get("cta_line"),
            "source_label": str(raw.get("source_label") or ""),
            "style_override": raw.get("style_override"),
        }
        scene_obj["scene_sha256"] = _sha256_obj(scene_obj)
        normalized.append(scene_obj)
        cursor += dur

    # Reject homogeneous all-same-role plans when >=3 scenes exist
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
    """Read PNG width/height from IHDR header without external dependencies."""
    try:
        head = path.read_bytes()[:24]
        if len(head) >= 24 and head[:8] == b"\x89PNG\r\n\x1a\n":
            w = int.from_bytes(head[16:20], "big")
            h = int.from_bytes(head[20:24], "big")
            if w > 0 and h > 0:
                return (w, h)
    except OSError:
        return None
    return None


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
                "display": pt.get("display") or f"{prefix}{pt.get('value')}{unit}",
                "tone": pt.get("tone") or ("problem" if float(pt.get("value") or 0) < 0 else "accent"),
            }
            for pt in list(chart_obj.get("series") or [])
        ]
    bars = bars[:5]
    if not bars:
        return ""
    max_val = max((abs(float(b.get("value") or 0)) for b in bars), default=1.0) or 1.0
    row_h = 68 if horizontal else 94
    svg_w = 880 if horizontal else 860
    bar_max_w = 540 if horizontal else 520
    svg_h = len(bars) * row_h + 24
    rows_svg: List[str] = []
    for idx, b in enumerate(bars):
        val = float(b.get("value") or 0)
        pct = max(0.06, min(1.0, abs(val) / max_val))
        bw = int(round(pct * bar_max_w))
        tone = str(b.get("tone") or "accent")
        fill = "var(--problem)" if tone == "problem" else ("var(--success)" if tone == "success" else "var(--accent)")
        y0 = 16 + idx * row_h
        lbl = _e(str(b.get("label") or "")[:24])
        val_txt = _e(str(b.get("display") or f"{val:g}{b.get('unit') or ''}"))
        bar_h = 26 if horizontal else 30
        rows_svg.append(
            f'<text x="0" y="{y0 + 22}" fill="var(--ink)" font-size="{22 if horizontal else 26}" font-weight="800">{lbl}</text>'
            f'<rect x="0" y="{y0 + 34}" width="{svg_w - 180}" height="{bar_h}" rx="7" fill="var(--bg)"/>'
            f'<rect class="anim-bar" style="transform-box:fill-box;transform-origin:left center" x="0" y="{y0 + 34}" width="{bw}" height="{bar_h}" rx="7" fill="{fill}"/>'
            f'<text x="{bw + 16}" y="{y0 + 55}" fill="{fill}" font-family="monospace" font-size="{22 if horizontal else 25}" font-weight="900">{val_txt}</text>'
        )
    ctitle = _e(scene.get("chart_title") or "QUANTITATIVE DATA · 核验数字对比")
    return (
        f'<div class="chart-panel anim-rise"><div class="chart-cap">{ctitle}</div>'
        f'<svg viewBox="0 0 {svg_w} {svg_h}" style="width:100%;height:auto;display:block" xmlns="http://www.w3.org/2000/svg">'
        f'{"".join(rows_svg)}</svg></div>'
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
    focus_html = ""
    if isinstance(scene.get("focus_box"), list) and len(scene["focus_box"]) == 4:
        l, t, w, h = scene["focus_box"]
        focus_html = f'<div class="focus-rect anim-focus" style="left:{l}%;top:{t}%;width:{w}%;height:{h}%"></div>'

    if role == "hook_conflict":
        hook_chart = _chart_svg_html(scene, horizontal=horizontal)
        hook_metrics = list(scene.get("metrics") or [])[:3]
        if copied_img:
            img_block = (
                f'<div class="evidence-frame anim-rise">'
                f'<div class="evidence-stage"{stage_style}><img src="assets/{_e(copied_img)}" alt="real evidence">{focus_html}</div>'
                f'</div>'
            )
        elif hook_chart:
            img_block = hook_chart
        elif hook_metrics:
            m_cards = "".join(
                f'<div class="metric-tile anim-node"><div class="m-lbl">{_e(m.get("label"))}</div>'
                f'<div class="{"m-val is-bad" if m.get("tone") == "problem" else ("m-val is-good" if m.get("tone") == "success" else "m-val")}">{_e(m.get("value"))}</div>'
                f'<div class="m-note">{_e(m.get("note"))}</div></div>'
                for m in hook_metrics
            )
            img_block = f'<div class="metric-grid">{m_cards}</div>'
        else:
            img_block = f'<div class="caption-strip anim-rise">{_e(scene.get("narration") or subtext)}</div>'
        inner = (
            f'<div class="scene-head"><div class="kicker anim-kicker"><span class="dot"></span>{kicker}</div>'
            f'<h1 class="hero-h1 anim-title">{headline}</h1>'
            f'<p class="hero-sub anim-sub">{subtext}</p></div>'
            f'{img_block}'
            f'<div class="scene-foot"><span>{src_lbl}</span><span class="brand-tag"><b>X</b> · {_e(account_label)}</span></div>'
        )
    elif role == "real_evidence":
        ev_chart = _chart_svg_html(scene, horizontal=horizontal)
        if copied_img:
            img_block = f'<div class="evidence-frame tall anim-rise"><div class="evidence-stage"{stage_style}><img src="assets/{_e(copied_img)}" alt="verified screenshot">{focus_html}</div></div>'
        elif ev_chart:
            img_block = ev_chart
        else:
            img_block = f'<div class="caption-strip anim-rise">{_e(scene.get("narration") or subtext)}</div>'
        inner = (
            f'<div class="scene-head"><div class="kicker anim-kicker"><span class="dot"></span>{kicker}</div>'
            f'<h2 class="sec-h2 anim-title">{headline}</h2></div>'
            f'{img_block}'
            f'<div class="caption-strip anim-sub">{subtext}</div>'
            f'<div class="scene-foot"><span>{src_lbl}</span><span class="brand-tag">REAL EVIDENCE</span></div>'
        )
    elif role == "mechanism_flow":
        nodes = scene.get("nodes") or []
        node_cards = []
        arrow = "→" if horizontal else "↓"
        for n_idx, node in enumerate(nodes[:4], start=1):
            st_cls = "flow-node is-alert" if node.get("status") == "failure" else "flow-node"
            node_cards.append(
                f'<div class="{st_cls} anim-node">'
                f'<div class="fn-idx">0{n_idx}</div>'
                f'<div class="fn-title">{_e(node.get("label"))}</div>'
                f'<div class="fn-desc">{_e(node.get("detail"))}</div>'
                '</div>'
            )
            if n_idx < len(nodes[:4]):
                node_cards.append(f'<div class="flow-arrow anim-arrow">{arrow}</div>')
        inner = (
            f'<div class="scene-head"><div class="kicker anim-kicker"><span class="dot"></span>{kicker}</div>'
            f'<h2 class="sec-h2 anim-title">{headline}</h2></div>'
            f'<div class="flow-grid {"is-row" if horizontal else "is-col"}">{"".join(node_cards)}</div>'
            f'<div class="caption-strip anim-sub">{subtext}</div>'
            f'<div class="scene-foot"><span>{src_lbl}</span><span class="brand-tag">EXPLANATORY FLOW</span></div>'
        )
    elif role == "chart_evidence":
        metrics = scene.get("metrics") or []
        m_cards = []
        for m in metrics[:3]:
            tone = "m-val is-bad" if m.get("tone") == "problem" else ("m-val is-good" if m.get("tone") == "success" else "m-val")
            m_cards.append(
                f'<div class="metric-tile anim-node"><div class="m-lbl">{_e(m.get("label"))}</div>'
                f'<div class="{tone}">{_e(m.get("value"))}</div><div class="m-note">{_e(m.get("note"))}</div></div>'
            )
        chart_svg = _chart_svg_html(scene, horizontal=horizontal)
        inner = (
            f'<div class="scene-head"><div class="kicker anim-kicker"><span class="dot"></span>{kicker}</div>'
            f'<h2 class="sec-h2 anim-title">{headline}</h2></div>'
            + (f'<div class="metric-grid">{"".join(m_cards)}</div>' if m_cards else "")
            + chart_svg
            + f'<div class="caption-strip anim-sub">{subtext}</div>'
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
            callouts = [{"line_ref": "KEY TAKEAWAY", "title": "关键设计约束", "detail": scene.get("subtext") or ""}]
        co_html = ""
        if callouts:
            co_cards = "".join(
                f'<div class="code-callout anim-node"><b>{_e(c.get("line_ref") or "KEY LINE")} · {_e(c.get("title"))}</b><span>{_e(c.get("detail"))}</span></div>'
                for c in callouts
            )
            co_html = f'<div class="code-callouts-row {"is-col" if horizontal else "is-col"}">{co_cards}</div>'
        inner = (
            f'<div class="scene-head"><div class="kicker anim-kicker"><span class="dot"></span>{kicker}</div>'
            f'<h2 class="sec-h2 anim-title">{headline}</h2></div>'
            f'<div class="code-stage {"is-split" if (horizontal and co_html) else ""}">'
            f'<div class="code-box anim-rise"><div class="code-top"><span>{fname}</span><span>github-light · FOCUSED</span></div>'
            f'<div class="code-lines">{"".join(rows)}</div></div>'
            f'{co_html}'
            f'</div>'
            f'<div class="scene-foot"><span>{src_lbl}</span><span class="brand-tag">CODE EXCERPT</span></div>'
        )
    elif role == "failure_boundary":
        metrics = scene.get("metrics") or []
        m_cards = []
        for m in metrics[:3]:
            tone = "m-val is-bad" if m.get("tone") == "problem" else ("m-val is-good" if m.get("tone") == "success" else "m-val")
            m_cards.append(
                f'<div class="metric-tile anim-node"><div class="m-lbl">{_e(m.get("label"))}</div>'
                f'<div class="{tone}">{_e(m.get("value"))}</div><div class="m-note">{_e(m.get("note"))}</div></div>'
            )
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
            dm_html = f'<div class="dm-wrap"><div class="dm-label">{_e(dm.get("label") or "")}</div><div class="dm-grid" style="grid-template-columns:repeat({cols},minmax(0,96px))">{dots}</div></div>'
        inner = (
            f'<div class="scene-head"><div class="kicker is-problem anim-kicker"><span class="dot"></span>{kicker}</div>'
            f'<h2 class="sec-h2 anim-title">{headline}</h2></div>'
            f'<div class="metric-grid">{"".join(m_cards)}</div>'
            f'{_chart_svg_html(scene, horizontal=horizontal)}'
            f'{dm_html}'
            f'<div class="problem-strip anim-sub">{subtext}</div>'
            f'<div class="scene-foot"><span>{src_lbl}</span><span class="brand-tag">HONEST LIMITS</span></div>'
        )
    else:  # verdict_cta
        cta = _e(scene.get("cta_line") or "")
        inner = (
            f'<div class="close-wrap">'
            f'<div class="close-card anim-rise">'
            f'<div class="kicker anim-kicker"><span class="dot"></span>{kicker}</div>'
            f'<h1 class="close-h1 anim-title">{headline}</h1>'
            f'<div class="close-rule anim-rule"></div>'
            f'<p class="close-sub anim-sub">{subtext}</p>'
            + (f'<div class="close-cta anim-node">{cta}</div>' if cta else "")
            + f'</div>'
            + f'<div class="scene-foot" style="width:100%"><span>{src_lbl}</span><span class="brand-tag large anim-sub"><b>X</b> · {_e(account_label)}</span></div>'
            f'</div>'
        )

    opacity = "1" if idx == 0 else "0"
    style_attr = f"opacity:{opacity};{extra_vars}" if extra_vars else f"opacity:{opacity}"
    return (
        f'<section class="scene role-{_e(role)}" id="{sid}" data-scene-role="{_e(role)}" style="{style_attr}">\n'
        f'<div class="scene-ambient" id="{sid}-amb"></div>\n'
        f'<div class="scene-progress" id="{sid}-prog"></div>\n'
        f'<div class="scene-body" id="{sid}-body">\n{inner}\n</div>\n'
        f'</section>'
    )


def compile_huashu_film(
    plan: Mapping[str, Any],
    *,
    root: Path,
    out_dir: Path,
    cues: Optional[Sequence[Mapping[str, Any]]] = None,
    has_voice_wav: bool = False,
) -> Dict[str, Any]:
    """Compile a validated Director Plan into an om.js-ready film directory."""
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

    materials = ["# Director Film Materials", "", f"- Account: `{plan['account_slug']}` ({plan['palette_variant']})", f"- Canvas: `{width}x{height}` ({plan['aspect']})"]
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
        fade_out_at = round(t0 + max(0.8, dur - 0.35), 3)
        is_last = idx == len(plan["scenes"]) - 1

        if idx == 0:
            sfx_hits.append({"name": "pop", "at": round(t0 + 0.12, 2), "gain": 0.55})
        elif role == "verdict_cta":
            sfx_hits.append({"name": "chime", "at": round(t0 + 0.15, 2), "gain": 0.55})
        elif role == "chart_evidence":
            sfx_hits.append({"name": "ding", "at": round(t0 + 0.25, 2), "gain": 0.45})
        else:
            sfx_hits.append({"name": "whoosh", "at": round(t0, 2), "gain": 0.45})

        block = [f"tl.addLabel('scene:{sid}', {t0:.2f});"]
        if idx > 0:
            block.append(f"tl.set('#{sid}', {{ opacity: 1 }}, {t0:.2f});")
            block.append(f"tl.fromTo('#{sid}-body', {{ x: 48 }}, {{ x: 0, duration: 0.34, ease: 'power3.out' }}, {t0:.2f});")
            block.append(f"tl.fromTo('#{sid} .anim-kicker', {{ x: -24, opacity: 0 }}, {{ x: 0, opacity: 1, duration: 0.35 }}, {t0:.2f});")
            block.append(f"tl.fromTo('#{sid} .anim-title', {{ y: 26, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.45 }}, {t0 + 0.08:.2f});")
        else:
            block.append(f"tl.fromTo('#{sid} .anim-kicker', {{ x: -28 }}, {{ x: 0, duration: 0.45 }}, 0);")
            block.append(f"tl.fromTo('#{sid} .anim-title', {{ y: 26 }}, {{ y: 0, duration: 0.55 }}, 0);")
            block.append(f"tl.fromTo('#{sid}-body', {{ scale: 1.03 }}, {{ scale: 1.0, duration: 0.65, ease: 'power3.out' }}, 0);")

        # Continuous editorial progress rail + subtle camera drift + ambient wash
        block.append(f"tl.fromTo('#{sid}-prog', {{ scaleX: 0 }}, {{ scaleX: 1, duration: {max(0.8, dur - 0.15):.2f}, ease: 'none' }}, {t0:.2f});")
        block.append(f"tl.fromTo('#{sid}-amb', {{ xPercent: -10, yPercent: -8, opacity: 0.65 }}, {{ xPercent: 10, yPercent: 8, opacity: 1.0, duration: {max(1.0, dur):.2f}, ease: 'sine.inOut' }}, {t0:.2f});")
        block.append(f"tl.fromTo('#{sid}-body', {{ scale: 1.0, y: 8 }}, {{ scale: 1.045, y: -10, duration: {max(1.0, dur):.2f}, ease: 'none' }}, {t0:.2f});")

        # Paced progressive reveals distributed across scene duration (no 1-second dump + freeze)
        block.append(f"if (document.querySelector('#{sid} .evidence-stage img')) tl.fromTo('#{sid} .evidence-stage img', {{ scale: 1.07 }}, {{ scale: 1.0, duration: {min(2.0, dur * 0.38):.2f}, ease: 'power2.out' }}, {t0:.2f});")
        block.append(f"if (document.querySelector('#{sid} .evidence-stage img')) tl.to('#{sid} .evidence-stage img', {{ scale: 1.11, yPercent: -3.0, duration: {max(1.2, dur * 0.56):.2f}, ease: 'sine.inOut' }}, {t0 + min(2.0, dur * 0.38):.2f});")
        block.append(f"if (document.querySelector('#{sid} .anim-bar')) tl.fromTo('#{sid} .anim-bar', {{ scaleX: 0.04 }}, {{ scaleX: 1.0, duration: 0.72, stagger: {max(0.28, min(0.95, dur * 0.16)):.2f}, ease: 'power3.out' }}, {t0 + 0.25:.2f});")
        block.append(f"if (document.querySelector('#{sid} .anim-rise')) tl.fromTo('#{sid} .anim-rise', {{ y: 24, opacity: {0.92 if idx == 0 else 0} }}, {{ y: 0, opacity: 1, duration: 0.52 }}, {t0 + 0.12:.2f});")
        block.append(f"if (document.querySelector('#{sid} .anim-node')) {{ const _nodes = document.querySelectorAll('#{sid} .anim-node'); const _span = Math.max(0.45, Math.min(1.35, ({dur:.2f} * 0.60) / Math.max(1, _nodes.length))); tl.fromTo('#{sid} .anim-node', {{ y: 24, opacity: {0.88 if idx == 0 else 0} }}, {{ y: 0, opacity: 1, duration: 0.45, stagger: _span }}, {t0 + 0.26:.2f}); }}")
        block.append(f"if (document.querySelector('#{sid} .anim-arrow')) {{ const _arrs = document.querySelectorAll('#{sid} .anim-arrow'); const _aspan = Math.max(0.4, Math.min(1.25, ({dur:.2f} * 0.52) / Math.max(1, _arrs.length))); tl.fromTo('#{sid} .anim-arrow', {{ scale: 0.5, opacity: 0 }}, {{ scale: 1, opacity: 1, duration: 0.28, stagger: _aspan }}, {t0 + 0.48:.2f}); }}")
        block.append(f"if (document.querySelector('#{sid} .anim-hl')) {{ const _hls = document.querySelectorAll('#{sid} .anim-hl'); const _hspan = Math.max(0.45, Math.min(1.25, ({dur:.2f} * 0.45) / Math.max(1, _hls.length))); tl.fromTo('#{sid} .anim-hl', {{ x: -16, opacity: 0.55 }}, {{ x: 0, opacity: 1, duration: 0.45, stagger: _hspan }}, {t0 + max(0.55, dur * 0.26):.2f}); }}")
        block.append(f"if (document.querySelector('#{sid} .anim-focus')) tl.fromTo('#{sid} .anim-focus', {{ opacity: 0, scale: 0.88 }}, {{ opacity: 1, scale: 1, duration: 0.72, ease: 'power3.out' }}, {t0 + min(0.9, dur * 0.20):.2f});")
        block.append(f"if (document.querySelector('#{sid} .anim-dot')) tl.fromTo('#{sid} .anim-dot', {{ scale: 0, opacity: 0 }}, {{ scale: 1, opacity: 1, duration: 0.26, stagger: {max(0.06, min(0.18, dur * 0.025)):.2f} }}, {t0 + max(0.5, dur * 0.32):.2f});")
        block.append(f"if (document.querySelector('#{sid} .anim-rule')) tl.fromTo('#{sid} .anim-rule', {{ scaleX: 0 }}, {{ scaleX: 1, duration: 0.65 }}, {t0 + 0.35:.2f});")
        sub_at = round(t0 + (0.45 if idx == 0 else min(1.4, max(0.55, dur * 0.24))), 2)
        block.append(f"if (document.querySelector('#{sid} .anim-sub')) tl.fromTo('#{sid} .anim-sub', {{ y: 16, opacity: {0.9 if idx == 0 else 0} }}, {{ y: 0, opacity: 1, duration: 0.5 }}, {sub_at:.2f});")
        if not is_last:
            block.append(f"tl.set('#{sid}', {{ opacity: 0 }}, {t0 + dur:.2f});")
        else:
            block.append(f"tl.to({{}}, {{ duration: 0.2 }}, {t0 + dur - 0.2:.2f});")
        js_blocks.append("\n  ".join(block))

    pad_top = 56 if horizontal else 104
    pad_side = 80 if horizontal else 64
    pad_bot = 88 if horizontal else 336  # Explicit safe zone for burned subtitles (no HUD overlap)
    css = (
        '@font-face{font-family:"Noto Sans SC";src:url("assets/fonts/NotoSansSC-500.woff");font-weight:400 600}\n'
        '@font-face{font-family:"Noto Sans SC";src:url("assets/fonts/NotoSansSC-700.woff");font-weight:700 900}\n'
        + css_variables_block(tokens)
        + f"""
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; padding: 0; width: 100%; height: 100%; overflow: hidden; background: var(--bg); color: var(--ink); font-family: "Noto Sans SC", var(--font-sans); }}
#film {{ position: relative; width: {width}px; height: {height}px; overflow: hidden; background: var(--bg); color: var(--ink); }}
.scene {{ position: absolute; inset: 0; overflow: hidden; background: var(--bg); color: var(--ink); }}
.scene-ambient {{ position: absolute; inset: -32%; pointer-events: none; background: radial-gradient(circle at 28% 26%, var(--accent-soft) 0%, transparent 50%), radial-gradient(circle at 74% 74%, rgba(21,127,139,0.12) 0%, transparent 48%); will-change: transform, opacity; }}
.scene-body {{ position: relative; z-index: 1; width: 100%; height: 100%; padding: {pad_top}px {pad_side}px {pad_bot}px {pad_side}px; display: flex; flex-direction: column; justify-content: space-between; gap: {20 if horizontal else 24}px; transform-origin: center center; }}
.scene-progress {{ position: absolute; top: 0; left: 0; right: 0; height: 10px; background: var(--accent); transform-origin: left center; opacity: 0.94; z-index: 3; }}
.scene-head {{ display: flex; flex-direction: column; gap: 12px; }}
.kicker {{ font: 700 {19 if horizontal else 23}px/1.2 var(--font-mono); letter-spacing: 0.14em; color: var(--accent); display: flex; align-items: center; gap: 12px; }}
.kicker .dot {{ width: 11px; height: 11px; border-radius: 50%; background: var(--accent); display: inline-block; }}
.kicker.is-problem {{ color: var(--problem); }}
.kicker.is-problem .dot {{ background: var(--problem); }}
.hero-h1 {{ margin: 0; font-size: {56 if horizontal else 62}px; line-height: 1.15; font-weight: 900; letter-spacing: -0.02em; text-wrap: balance; }}
.hero-sub {{ margin: 0; font-size: {24 if horizontal else 29}px; line-height: 1.48; color: var(--sub); }}
.sec-h2 {{ margin: 0; font-size: {44 if horizontal else 50}px; line-height: 1.18; font-weight: 800; letter-spacing: -0.02em; text-wrap: balance; }}
.evidence-frame {{ position: relative; flex: 1; min-height: 0; background: var(--surface); border: 1.5px solid var(--border); border-radius: 16px; padding: 16px; display: flex; align-items: center; justify-content: center; overflow: hidden; box-shadow: 0 18px 46px rgba(24,35,43,0.08); }}
.evidence-stage {{ position: relative; max-width: 100%; max-height: 100%; height: 100%; display: flex; align-items: center; justify-content: center; overflow: hidden; border-radius: 8px; box-shadow: 0 6px 24px rgba(15,17,23,0.10); }}
.evidence-stage img {{ width: 100%; height: 100%; object-fit: contain; display: block; }}
.focus-rect {{ position: absolute; border: 4px solid var(--accent); border-radius: 8px; box-shadow: 0 0 0 9999px rgba(15,17,23,0.20); pointer-events: none; }}
.chart-panel {{ background: var(--surface); border: 1.5px solid var(--border); border-radius: 14px; padding: 22px 26px; display: flex; flex-direction: column; gap: 14px; }}
.chart-cap {{ font: 700 18px/1.2 var(--font-mono); color: var(--sub); letter-spacing: 0.08em; }}
.caption-strip {{ background: var(--surface); border: 1px solid var(--border); border-left: 6px solid var(--accent); border-radius: 10px; padding: 16px 22px; font-size: {22 if horizontal else 27}px; line-height: 1.48; color: var(--ink); font-weight: 500; }}
.problem-strip {{ background: var(--problem-soft); border: 1px solid var(--problem); border-left: 6px solid var(--problem); border-radius: 10px; padding: 16px 22px; font-size: {22 if horizontal else 27}px; line-height: 1.48; color: var(--ink); font-weight: 600; }}
.flow-grid {{ flex: 1; display: flex; gap: 14px; align-items: stretch; justify-content: space-between; min-height: 0; }}
.flow-grid.is-row {{ flex-direction: row; }}
.flow-grid.is-col {{ flex-direction: column; }}
.flow-node {{ flex: 1; background: var(--surface); border: 1.5px solid var(--border); border-top: 6px solid var(--accent); border-radius: 14px; padding: 20px 24px; display: flex; flex-direction: column; justify-content: center; gap: 8px; }}
.flow-node.is-alert {{ border-top-color: var(--problem); background: var(--problem-soft); }}
.fn-idx {{ font: 800 19px/1 var(--font-mono); color: var(--accent); }}
.flow-node.is-alert .fn-idx {{ color: var(--problem); }}
.fn-title {{ font-size: {26 if horizontal else 33}px; font-weight: 800; color: var(--ink); }}
.fn-desc {{ font-size: {20 if horizontal else 24}px; line-height: 1.45; color: var(--sub); }}
.flow-arrow {{ flex: 0 0 32px; display: flex; align-items: center; justify-content: center; font-size: 32px; font-weight: 900; color: var(--accent); }}
.code-stage {{ flex: 1; display: flex; flex-direction: column; justify-content: center; gap: 22px; min-height: 0; }}
.code-stage.is-split {{ display: grid; grid-template-columns: 1.38fr 0.82fr; align-items: center; gap: 24px; }}
.code-box {{ background: var(--surface); border: 1.5px solid var(--border); border-radius: 14px; overflow: hidden; display: flex; flex-direction: column; box-shadow: 0 12px 32px rgba(24,35,43,0.06); }}
.code-top {{ background: var(--surface-alt); padding: 14px 22px; border-bottom: 1px solid var(--border); font: 700 18px/1 var(--font-mono); color: var(--sub); display: flex; justify-content: space-between; }}
.code-lines {{ padding: {12 if horizontal else 18}px 0; display: flex; flex-direction: column; gap: {4 if horizontal else 8}px; }}
.code-ln {{ display: flex; gap: 16px; padding: {7 if horizontal else 10}px 20px; font: 500 {19 if horizontal else 26}px/1.45 var(--font-mono); border-left: 5px solid transparent; }}
.code-ln.is-hl {{ background: var(--accent-soft); border-left-color: var(--accent); font-weight: 700; }}
.code-ln i {{ font-style: normal; color: var(--sub); min-width: 34px; text-align: right; }}
.code-ln code {{ white-space: pre-wrap; word-break: break-word; color: var(--ink); }}
.code-callouts-row {{ display: flex; gap: 14px; }}
.code-callouts-row.is-row {{ flex-direction: row; }}
.code-callouts-row.is-col {{ flex-direction: column; }}
.code-callout {{ flex: 1; background: var(--surface); border: 1.5px solid var(--border); border-left: 6px solid var(--accent); border-radius: 12px; padding: 18px 22px; display: flex; flex-direction: column; gap: 6px; }}
.code-callout b {{ font-size: {21 if horizontal else 25}px; color: var(--ink); }}
.code-callout span {{ font-size: {19 if horizontal else 22}px; color: var(--sub); line-height: 1.48; }}
.metric-grid {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }}
.metric-tile {{ background: var(--surface); border: 1.5px solid var(--border); border-radius: 14px; padding: 18px 20px; min-width: 0; }}
.m-lbl {{ font: 700 16px/1.2 var(--font-mono); color: var(--sub); letter-spacing: 0.08em; }}
.m-val {{ font-size: {50 if horizontal else 56}px; font-weight: 900; color: var(--accent); margin: 8px 0 4px; line-height: 1.05; font-variant-numeric: tabular-nums; }}
.m-val.is-bad {{ color: var(--problem); }}
.m-val.is-good {{ color: var(--success); }}
.m-note {{ font-size: 18px; line-height: 1.38; color: var(--sub); overflow-wrap: anywhere; }}
.dm-wrap {{ background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 18px 22px; display: flex; flex-direction: column; gap: 12px; }}
.dm-label {{ font: 700 18px/1.2 var(--font-mono); color: var(--ink); }}
.dm-grid {{ display: grid; grid-template-columns: repeat(12, 1fr); gap: 10px; }}
.dm-cell {{ aspect-ratio: 1; border-radius: 6px; background: var(--success-soft); border: 1.5px solid var(--success); }}
.dm-cell.on {{ background: var(--problem); border-color: var(--problem); }}
.close-wrap {{ flex: 1; display: flex; flex-direction: column; justify-content: space-between; align-items: stretch; gap: 24px; }}
.close-card {{ margin: auto 0; background: var(--surface); border: 1.5px solid var(--border); border-left: 8px solid var(--accent); border-radius: 18px; padding: {38 if horizontal else 44}px {40 if horizontal else 38}px; display: flex; flex-direction: column; align-items: flex-start; gap: 24px; box-shadow: 0 18px 46px rgba(24,35,43,0.07); }}
.close-h1 {{ margin: 0; font-size: {56 if horizontal else 62}px; line-height: 1.18; font-weight: 900; }}
.close-rule {{ width: 220px; height: 8px; background: var(--accent); transform-origin: left; border-radius: 4px; }}
.close-sub {{ margin: 0; font-size: {24 if horizontal else 29}px; line-height: 1.52; color: var(--sub); max-width: 96%; }}
.close-cta {{ background: var(--accent-soft); border: 1.5px solid var(--accent); border-radius: 10px; padding: 18px 24px; font-size: {21 if horizontal else 25}px; font-weight: 700; color: var(--ink); width: 100%; }}
.scene-foot {{ display: flex; justify-content: space-between; align-items: center; padding-top: 12px; border-top: 1px solid var(--border); font: 600 17px/1.2 var(--font-mono); color: var(--sub); }}
.brand-tag {{ background: var(--brand-dark); color: #F9FBFA; padding: 8px 16px; border-radius: 6px; font: 700 16px/1 var(--font-mono); letter-spacing: 0.08em; }}
.brand-tag b {{ color: var(--brand-cyan); }}
.brand-tag.large {{ font-size: 20px; padding: 10px 20px; }}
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
