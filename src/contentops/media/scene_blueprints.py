"""Reusable starter ``custom_scene`` blueprints and reference-plan bridge (T4 / #600).

Produces project-local HyperFrames 0.10.84 ``custom_scene`` JSON fragments
aligned with the Owner-approved six-column editorial plan
(``docs/VIDEO-EDITORIAL-PRODUCTION-PLAN.md``):

- ``explore_hook_25d``: 16:9 ``#03 AI趋势报`` style 2.5D tilted preview card +
  kinetic badge/headline + up to 3 staggered impact stamps on a deep studio
  surface (never faking IDE/SaaS chrome).
- ``build_chalkboard_flow``: 16:9 ``#33/#34 马克的技术工作坊`` style matte
  dark-slate chalkboard (``#0F172A``) with animated SVG pipeline nodes,
  stroke-draw arrows (hidden before reveal so arrowheads never float) and a
  bottom engineering takeaway bar.

All blueprints are pure deterministic HTML/SVG/GSAP templates with zero remote
URLs, zero third-party media bytes, full HTML escaping, WCAG AA >= 4.5 text
contrast, and GSAP tweens targeting strictly inner non-``.clip`` elements.
"""

from __future__ import annotations

import html as _html
import json
import re
from pathlib import Path
from typing import Any, Dict, Mapping, Sequence, Tuple

__all__ = [
    "BLUEPRINT_CATALOG",
    "DEFAULT_CANVAS",
    "render_scene_blueprint",
    "materialize_scene_blueprint",
    "load_blueprint_from_reference_plan",
]

BLUEPRINT_CATALOG: Tuple[str, ...] = (
    "explore_hook_25d",
    "build_chalkboard_flow",
)
DEFAULT_CANVAS: Tuple[int, int] = (1920, 1080)

_HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
_URI_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
_SAFE_FONT = '"Noto Sans CJK SC","Microsoft YaHei",sans-serif'
_MONO_FONT = "monospace"


def _esc(value: Any) -> str:
    return _html.escape(str(value if value is not None else ""), quote=True)


def _rel_luminance(hex_color: str) -> float:
    r, g, b = (int(hex_color[i:i + 2], 16) / 255.0 for i in (1, 3, 5))
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast_ratio(fg: str, bg: str) -> float:
    la, lb = _rel_luminance(fg), _rel_luminance(bg)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def _safe_hex(value: Any, default: str = "#38BDF8",
              *, against_bg: str = "#0F172A", min_contrast: float = 4.5) -> str:
    text = str(value or "").strip()
    if not _HEX_RE.fullmatch(text):
        return default
    if _contrast_ratio(text, against_bg) < min_contrast:
        return default
    return text


def _safe_rel_asset(raw: Any) -> str:
    text = str(raw or "").strip()
    if not text:
        return ""
    norm = text.replace("\\", "/")
    if _URI_SCHEME_RE.match(norm) or norm.startswith("/"):
        raise ValueError(
            f"V2_BLUEPRINT_PATH_ESCAPE: asset {text!r} uses a forbidden path or URI scheme")
    parts = [part for part in norm.split("/") if part and part != "."]
    if not parts or any(part == ".." for part in parts):
        raise ValueError(
            f"V2_BLUEPRINT_PATH_ESCAPE: asset {text!r} escapes the project directory")
    return "/".join(parts)


def _str_list(raw: Any, *, default: Sequence[str], limit: int) -> list[str]:
    if isinstance(raw, (list, tuple)):
        items = [str(item).strip() for item in raw if str(item).strip()]
    elif isinstance(raw, str) and raw.strip():
        items = [raw.strip()]
    else:
        items = []
    return (items or list(default))[:limit]


def _render_explore_hook_25d(params: Mapping[str, Any]) -> Dict[str, Any]:
    badge = str(params.get("badge") or "AI 实测").strip()
    headline = str(params.get("headline") or "真实能力边界实测").strip()
    subline = str(params.get("subline") or "用真实运行结果说话，拒绝假界面").strip()
    stamps = _str_list(
        params.get("stamps"),
        default=("16:9 原生", "真实证据", "结论前置"),
        limit=3,
    )
    accent = _safe_hex(params.get("accent_color"), "#38BDF8")
    preview_rel = _safe_rel_asset(params.get("preview_asset"))
    assets = [preview_rel] if preview_rel else []

    stamp_html_parts: list[str] = []
    for idx, label in enumerate(stamps):
        stamp_html_parts.append(
            f'<div id="{{{{scene_id}}}}-stamp-{idx}" '
            'style="display:inline-flex;align-items:center;padding:12px 22px;'
            'border-radius:10px;background:#16202E;'
            f'border:2px solid {accent};color:#F8FAFC;font-size:26px;'
            f'font-weight:700;font-family:{_SAFE_FONT};opacity:0;">'
            f'{_esc(label)}</div>'
        )
    stamps_html = "".join(stamp_html_parts)

    if preview_rel:
        card_inner = (
            f'<img src="{_esc(preview_rel)}" '
            'style="width:100%;height:100%;object-fit:contain;display:block;'
            'border-radius:14px;">'
        )
    else:
        card_inner = (
            '<div style="width:100%;height:100%;display:flex;flex-direction:column;'
            'justify-content:center;align-items:flex-start;padding:48px;gap:20px;'
            f'font-family:{_SAFE_FONT};">'
            f'<div style="font-size:22px;letter-spacing:2px;color:{accent};'
            f'font-family:{_MONO_FONT};font-weight:700;">VERIFIED BENCHMARK</div>'
            f'<div style="font-size:42px;line-height:1.25;font-weight:800;'
            f'color:#F8FAFC;">{_esc(headline)}</div>'
            f'<div style="font-size:24px;line-height:1.4;color:#C2CEDB;">'
            f'{_esc(subline)}</div>'
            '</div>'
        )

    html = (
        '<div class="clip" id="{{scene_id}}" data-start="{{start_s}}" '
        'data-duration="{{duration_s}}" data-track-index="10" '
        'style="position:absolute;inset:0;width:1920px;height:1080px;'
        'overflow:hidden;background:radial-gradient(circle at 75% 42%, '
        '#172336 0%, #0B0F14 68%);">'
        '<div style="position:absolute;left:96px;top:156px;width:880px;'
        f'display:flex;flex-direction:column;gap:26px;font-family:{_SAFE_FONT};">'
        '<div id="{{scene_id}}-badge" '
        f'style="align-self:flex-start;padding:10px 22px;border-radius:999px;'
        f'background:{accent};color:#0B0F14;font-size:24px;font-weight:800;'
        f'letter-spacing:1px;opacity:0;">{_esc(badge)}</div>'
        '<div id="{{scene_id}}-headline" '
        'style="font-size:64px;line-height:1.18;font-weight:800;color:#F8FAFC;'
        f'opacity:0;">{_esc(headline)}</div>'
        '<div id="{{scene_id}}-subline" '
        'style="font-size:30px;line-height:1.45;font-weight:500;color:#C2CEDB;'
        f'opacity:0;">{_esc(subline)}</div>'
        '<div style="display:flex;flex-wrap:wrap;gap:16px;margin-top:12px;">'
        f'{stamps_html}</div>'
        '</div>'
        '<div style="position:absolute;right:84px;top:164px;width:780px;'
        'height:620px;perspective:1400px;">'
        '<div id="{{scene_id}}-card" '
        'style="width:100%;height:100%;padding:18px;border-radius:20px;'
        'background:#111827;border:2px solid rgba(148,163,184,0.28);'
        'box-shadow:0 28px 68px rgba(0,0,0,0.58);opacity:0;">'
        f'{card_inner}</div>'
        '</div>'
        '</div>'
    )

    js = [
        'tl.fromTo("#{{scene_id}}-badge", {opacity:0, y:18}, '
        '{opacity:1, y:0, duration:0.28, ease:"power2.out"}, {{start_s}});',
        'tl.fromTo("#{{scene_id}}-headline", {opacity:0, y:26}, '
        '{opacity:1, y:0, duration:0.38, ease:"power2.out"}, {{start_s}} + 0.12);',
        'tl.fromTo("#{{scene_id}}-subline", {opacity:0, y:18}, '
        '{opacity:1, y:0, duration:0.32, ease:"power2.out"}, {{start_s}} + 0.28);',
        'tl.fromTo("#{{scene_id}}-card", {opacity:0, rotateY:-18, rotateX:6, x:48}, '
        '{opacity:1, rotateY:-9, rotateX:3, x:0, duration:0.55, ease:"power2.out"}, '
        '{{start_s}} + 0.16);',
    ]
    for idx in range(len(stamps)):
        offset = round(0.45 + idx * 0.22, 2)
        js.append(
            f'tl.fromTo("#{{{{scene_id}}}}-stamp-{idx}", '
            '{opacity:0, scale:0.88, y:14}, '
            '{opacity:1, scale:1, y:0, duration:0.26, ease:"power2.out"}, '
            f'{{{{start_s}}}} + {offset});'
        )

    return {"html": html, "js": js, "css": "", "assets": assets}


def _render_build_chalkboard_flow(params: Mapping[str, Any]) -> Dict[str, Any]:
    title = str(params.get("title") or "工程核心链路拆解").strip()
    nodes = _str_list(
        params.get("nodes"),
        default=("Input", "Retrieve", "Verify", "Output"),
        limit=5,
    )
    if len(nodes) < 2:
        nodes = [nodes[0], "Result"]
    takeaway = str(
        params.get("takeaway") or "每一步都有清晰边界与可复现验证指标"
    ).strip()
    accent = _safe_hex(params.get("accent_color"), "#38BDF8")

    count = len(nodes)
    svg_w = 1680
    node_w = 270 if count <= 4 else 235
    node_h = 136
    gap = (svg_w - count * node_w) // max(1, count - 1) if count > 1 else 0
    gap = min(gap, 140)
    total_w = count * node_w + (count - 1) * gap
    start_x = (svg_w - total_w) // 2
    node_y = 140

    svg_parts: list[str] = [
        '<defs>'
        '<pattern id="{{scene_id}}-grid" width="48" height="48" '
        'patternUnits="userSpaceOnUse">'
        '<path d="M 48 0 L 0 0 0 48" fill="none" '
        'stroke="rgba(148,163,184,0.08)" stroke-width="1"/>'
        '</pattern>'
        f'<marker id="{{{{scene_id}}}}-ah" markerWidth="12" markerHeight="10" '
        'refX="10" refY="5" orient="auto">'
        f'<polygon points="0 0, 12 5, 0 10" fill="{accent}"/>'
        '</marker>'
        '</defs>'
        '<rect x="0" y="0" width="1680" height="420" '
        'fill="url(#{{scene_id}}-grid)"/>'
    ]
    js: list[str] = [
        'tl.fromTo("#{{scene_id}}-title", {opacity:0, y:18}, '
        '{opacity:1, y:0, duration:0.35, ease:"power2.out"}, {{start_s}});',
    ]

    for idx, label in enumerate(nodes):
        x = start_x + idx * (node_w + gap)
        cx = x + node_w / 2.0
        cy = node_y + node_h / 2.0
        stroke = accent if idx in (0, count - 1) else "#94A3B8"
        svg_parts.append(
            f'<g id="{{{{scene_id}}}}-node-{idx}" style="opacity:0;">'
            f'<rect x="{x}" y="{node_y}" width="{node_w}" height="{node_h}" '
            f'rx="16" fill="#1E293B" stroke="{stroke}" stroke-width="3"/>'
            f'<text x="{cx:.1f}" y="{node_y + 38}" text-anchor="middle" '
            f'fill="{accent}" font-size="20" font-weight="700" '
            f'font-family="{_MONO_FONT}">STEP 0{idx + 1}</text>'
            f'<text x="{cx:.1f}" y="{cy + 22:.1f}" text-anchor="middle" '
            f'fill="#F8FAFC" font-size="28" font-weight="700" '
            f'font-family="{_SAFE_FONT}">{_esc(label)}</text>'
            '</g>'
        )
        t_node = round(0.28 + idx * 0.32, 2)
        js.append(
            f'tl.fromTo("#{{{{scene_id}}}}-node-{idx}", {{opacity:0, y:16}}, '
            f'{{opacity:1, y:0, duration:0.3, ease:"power2.out"}}, '
            f'{{{{start_s}}}} + {t_node});'
        )
        if idx < count - 1:
            x1 = x + node_w + 8
            x2 = x + node_w + gap - 10
            ay = node_y + node_h / 2.0
            length = max(16, int(x2 - x1))
            svg_parts.append(
                f'<line id="{{{{scene_id}}}}-arrow-{idx}" '
                f'x1="{x1}" y1="{ay:.1f}" x2="{x2}" y2="{ay:.1f}" '
                f'stroke="{accent}" stroke-width="4" '
                f'stroke-dasharray="{length}" stroke-dashoffset="{length}" '
                'marker-end="url(#{{scene_id}}-ah)" style="opacity:0;"/>'
            )
            t_arrow = round(t_node + 0.16, 2)
            js.append(
                f'tl.fromTo("#{{{{scene_id}}}}-arrow-{idx}", '
                f'{{opacity:0, strokeDashoffset:{length}}}, '
                '{opacity:1, strokeDashoffset:0, duration:0.26, ease:"power1.out"}, '
                f'{{{{start_s}}}} + {t_arrow});'
            )

    t_takeaway = round(0.35 + count * 0.32, 2)
    js.append(
        'tl.fromTo("#{{scene_id}}-takeaway", {opacity:0, y:14}, '
        '{opacity:1, y:0, duration:0.32, ease:"power2.out"}, '
        f'{{{{start_s}}}} + {t_takeaway});'
    )

    html = (
        '<div class="clip" id="{{scene_id}}" data-start="{{start_s}}" '
        'data-duration="{{duration_s}}" data-track-index="10" '
        'style="position:absolute;inset:0;width:1920px;height:1080px;'
        'overflow:hidden;background:#0F172A;">'
        '<div id="{{scene_id}}-title" '
        f'style="position:absolute;left:120px;top:92px;width:1680px;'
        f'font-family:{_SAFE_FONT};opacity:0;">'
        f'<div style="font-size:52px;font-weight:800;color:#F8FAFC;'
        f'line-height:1.2;">{_esc(title)}</div>'
        f'<div style="width:120px;height:5px;border-radius:3px;'
        f'background:{accent};margin-top:16px;"></div>'
        '</div>'
        '<svg viewBox="0 0 1680 420" width="1680" height="420" '
        'style="position:absolute;left:120px;top:235px;display:block;">'
        + "".join(svg_parts) +
        '</svg>'
        '<div id="{{scene_id}}-takeaway" '
        'style="position:absolute;left:120px;bottom:235px;width:1680px;'
        'padding:20px 28px;border-radius:12px;background:#1E293B;'
        f'border-left:6px solid {accent};color:#E2E8F0;font-size:28px;'
        f'font-weight:600;line-height:1.4;font-family:{_SAFE_FONT};opacity:0;">'
        f'{_esc(takeaway)}</div>'
        '</div>'
    )
    return {"html": html, "js": js, "css": "", "assets": []}


_RENDERERS = {
    "explore_hook_25d": _render_explore_hook_25d,
    "build_chalkboard_flow": _render_build_chalkboard_flow,
}


def render_scene_blueprint(
    name: str, params: Mapping[str, Any] | None = None
) -> Dict[str, Any]:
    """Render a starter ``custom_scene`` fragment dict (`html/js/css/assets`)."""
    key = str(name or "").strip()
    renderer = _RENDERERS.get(key)
    if renderer is None:
        raise ValueError(
            f"V2_BLUEPRINT_UNKNOWN: blueprint {key!r} not in {BLUEPRINT_CATALOG}")
    return renderer(dict(params or {}))


def materialize_scene_blueprint(
    project_dir: Path,
    scene_rel: str,
    name: str,
    params: Mapping[str, Any] | None = None,
) -> Path:
    """Write a starter blueprint JSON strictly inside ``project_dir``."""
    project_root = Path(project_dir).resolve()
    rel_norm = _safe_rel_asset(scene_rel)
    if not rel_norm:
        raise ValueError("V2_BLUEPRINT_PATH_ESCAPE: scene_rel must not be empty")
    rel_path = Path(*rel_norm.split("/"))
    probe = project_root
    for part in rel_path.parts:
        probe = probe / part
        if probe.is_symlink():
            raise ValueError(
                f"V2_BLUEPRINT_PATH_ESCAPE: symlink segment in {scene_rel!r}")
    target = (project_root / rel_path).resolve()
    if not target.is_relative_to(project_root):
        raise ValueError(
            f"V2_BLUEPRINT_PATH_ESCAPE: scene_rel {scene_rel!r} escapes project")
    fragment = render_scene_blueprint(name, params)
    for asset_rel in fragment.get("assets") or []:
        resolved_asset = (project_root / Path(*asset_rel.split("/"))).resolve()
        if not resolved_asset.is_relative_to(project_root):
            raise ValueError(
                f"V2_BLUEPRINT_PATH_ESCAPE: asset {asset_rel!r} escapes project")
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.parent / f".{target.name}.tmp"
    tmp_path.write_text(
        json.dumps(fragment, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    tmp_path.replace(target)
    return target


_BUILD_BENCHMARK_HINTS = ("马克", "小白", "林爻", "mark", "chalkboard")
_BUILD_BEAT_ROLES = frozenset({
    "architecture", "flow", "mechanism", "derivation", "explain", "pipeline",
})
_ALLOWED_PARAM_KEYS = frozenset({
    "badge", "headline", "subline", "stamps", "accent_color", "preview_asset",
    "title", "nodes", "takeaway",
})


def load_blueprint_from_reference_plan(plan_doc: Mapping[str, Any]) -> Dict[str, Any]:
    """Map reference teardown/plan metadata to a starter blueprint (no media copy).

    Third-party source video/audio paths are stripped so only structural style
    decisions and user-authored copy reach the blueprint renderer.
    """
    doc = dict(plan_doc or {})
    slug = str(doc.get("account_slug") or "").strip().lower()
    benchmark = str(doc.get("benchmark") or "").strip().lower()
    beat_role = str(doc.get("beat_role") or "").strip().lower()

    is_build = (
        slug == "x-superplay-future-intelligence"
        or any(hint in benchmark for hint in _BUILD_BENCHMARK_HINTS)
        or beat_role in _BUILD_BEAT_ROLES
    )
    if is_build:
        blueprint = "build_chalkboard_flow"
        caption_theme = "chalkboard-minimal"
    else:
        blueprint = "explore_hook_25d"
        caption_theme = "stroked-clean"

    safe_params = {
        key: doc[key]
        for key in _ALLOWED_PARAM_KEYS
        if key in doc and doc[key] is not None
    }
    return {
        "blueprint": blueprint,
        "caption_theme": caption_theme,
        "canvas": DEFAULT_CANVAS,
        "params": safe_params,
    }
