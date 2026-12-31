"""Remotion-template Native translation for the HyperFrames v2 master chain.

Translates the visual structure of the repository's Remotion cards
(``extensions/animation-remotion/src/TitleCard.tsx`` and
``AnnotationCard.tsx``) into HyperFrames-native HTML + GSAP statements.
Remotion stays the *template source*; nothing here (or in the render chain)
ever calls ``remotion render``.

Contract honoured by every template in this module (HyperFrames 0.10.84 hard
rules):

- the returned HTML is a **root-level** ``class="clip"`` element with explicit
  ``data-start`` / ``data-duration`` — never nested inside a timed wrapper;
- returned ``js_lines`` are plain ``tl.fromTo(...)`` / ``tl.to(...)`` statement
  strings with absolute second offsets computed in Python; the outer
  assembler places them inside its single ``gsap.timeline``. Templates never
  create their own timeline and never touch ``window.__timelines``;
- only whitelisted properties are tweened (``opacity, x, y, scale, scaleX,
  scaleY, rotation, color, backgroundColor``); growth bars are fixed-size
  blocks animated with ``scaleX``/``scaleY`` and a CSS ``transform-origin``;
- deterministic only: no ``Date.now``, ``Math.random``, ``setTimeout``,
  ``requestAnimationFrame`` or infinite repeats.
"""

from __future__ import annotations

import html as _html

__all__ = [
    "title_card", "annotation_card", "callout_overlay",
    "formula_reveal", "derivation", "measure_text_width_px",
]

_FONT_STACK = '"Noto Sans CJK SC","Microsoft YaHei",sans-serif'
#: Variant for embedding inside double-quoted ``style="..."`` attributes:
#: the font names must use single quotes or they terminate the attribute.
_FONT_STACK_ATTR = "'Noto Sans CJK SC','Microsoft YaHei',sans-serif"
_DEFAULTS = {
    "bg_color": "#101822",
    "text_color": "#F4F7FB",
    "accent_color": "#F2B33D",
    "accent2_color": "#5AB0FF",
    "surface_color": "#1B2836",
    "sub_color": "#9DB2C7",
}


def _esc(value) -> str:
    return _html.escape(str(value if value is not None else ""), quote=True)


def _n(value: float) -> str:
    return repr(round(float(value), 3))


def _props(props: dict, keys: tuple[str, ...]) -> dict:
    out = dict(_DEFAULTS)
    for key in keys:
        value = (props or {}).get(key)
        text = "" if value is None else str(value).strip()
        out[key] = text
    return out


def _clip_open(scene_id: str, start_s: float, duration_s: float, *,
               track: int, style: str) -> str:
    return (
        f'<div class="clip" id="{_esc(scene_id)}" '
        f'data-start="{_n(start_s)}" data-duration="{_n(duration_s)}" '
        f'data-track-index="{track}" style="{style}">'
    )


def _from_to(selector: str, from_state: str, to_state: str,
             duration: float, at: float) -> str:
    return (f'tl.fromTo("{selector}", {{{from_state}}}, '
            f'{{{to_state}, duration:{_n(duration)}, ease:"power2.out"}}, '
            f'{_n(at)});')


def _fit_factor(duration_s: float, span: float) -> float:
    """Shrink tween spans so they never exceed the scene window."""
    budget = float(duration_s) - 0.05
    if budget <= 0:
        budget = 0.05
    return min(1.0, budget / span)


def measure_text_width_px(text: str, font_size_px: int) -> int:
    """Pillow ``getbbox`` text width (``right - left``), never removed ``textsize``.

    Uses Pillow's bundled default FreeType font so measurement needs no host
    font file and behaves identically on Windows and Linux CI. Sub-pixel layout
    differences in a browser font remain subject to visual review.
    """
    from PIL import ImageFont
    font = ImageFont.load_default(size=max(1, int(font_size_px)))
    left, _top, right, _bottom = font.getbbox(str(text or ""))
    return max(0, int(right - left))


def _beat_offsets(n: int, duration_s: float, step_nominal: float,
                  anchor_offsets_s: list | None = None,
                  start_s: float = 0.0) -> tuple[list[float], float]:
    """Return (relative entrance offsets, tween duration) inside the scene budget.

    ``anchor_offsets_s`` carries absolute seconds (e.g. word-level ASR anchors,
    the Motion Canvas ``waitUntil`` semantic); when absent, offsets sit on a
    regular ``step_nominal`` beat grid (``sequence`` semantics). Both are scaled
    together if they would exceed ``duration_s - 0.05``.
    """
    budget = max(0.1, float(duration_s) - 0.05)
    step = float(step_nominal or 0.22)
    if step <= 0:
        step = 0.22
    if anchor_offsets_s and len(anchor_offsets_s) == n:
        rel = []
        for a in anchor_offsets_s:
            try:
                off = float(a) - float(start_s)
            except (TypeError, ValueError):
                off = 0.0
            rel.append(max(0.0, min(budget, off)))
    else:
        rel = [round(i * step, 6) for i in range(max(1, n))]
    max_off = max(rel) if rel else 0.0
    max_allowed = max(0.0, budget - 0.08)
    if max_off > max_allowed and max_off > 0:
        factor = max_allowed / max_off
        rel = [round(r * factor, 6) for r in rel]
        max_off = max(rel)
    d_text = max(0.06, min(0.4, budget - max_off))
    return rel, d_text


# ---------------------------------------------------------------------------
# Title card (translation of TitleCard.tsx)
# ---------------------------------------------------------------------------

def title_card(props: dict, *, scene_id: str, start_s: float,
               duration_s: float) -> tuple[str, list[str]]:
    """Root-level full-screen title clip + staggered entrance statements.

    Props: ``kicker, headline, subline, bg_color, accent_color, text_color``
    (defaults applied). Entry mode 1: vertical rise (``y``) with 0.18s stagger
    plus a fixed-width accent bar growing via ``scaleX``.
    """
    p = _props(props, ("kicker", "headline", "subline"))
    try:
        font_px = max(24, int((props or {}).get("font_size_px") or 66))
    except (TypeError, ValueError):
        font_px = 66
    inner_id = f"{scene_id}"
    kicker_id = f"{scene_id}-kicker"
    headline_id = f"{scene_id}-headline"
    bar_id = f"{scene_id}-bar"
    subline_id = f"{scene_id}-subline"

    first_scene = bool((props or {}).get("first_scene"))
    style = (
        "position:absolute;inset:0;background:" + p["bg_color"] +
        ";color:" + p["text_color"] + ";font-family:" + _FONT_STACK_ATTR +
        ";padding:320px 320px 720px 136px;display:flex;flex-direction:column;"
        "justify-content:flex-start;overflow:hidden"
    )
    parts = [
        _clip_open(inner_id, start_s, duration_s, track=20, style=style),
        f'<div id="{_esc(kicker_id)}" style="font-size:30px;letter-spacing:2px;'
        f'color:{_esc(p["sub_color"])};opacity:0;margin-bottom:36px">'
        f'{_esc(p["kicker"])}</div>',
        f'<div id="{_esc(headline_id)}" style="font-size:{font_px}px;font-weight:700;'
        f'line-height:1.2;opacity:{1 if first_scene else 0};word-break:break-word">'
        f'{_esc(p["headline"])}</div>',
        f'<div id="{_esc(bar_id)}" style="margin-top:36px;height:12px;'
        f'width:360px;background:{_esc(p["accent_color"])};'
        f'transform-origin:left center;transform:scaleX(0)"></div>',
        f'<div id="{_esc(subline_id)}" style="margin-top:40px;font-size:38px;'
        f'line-height:1.4;opacity:0;word-break:break-word">'
        f'{_esc(p["subline"])}</div>',
        "</div>",
    ]
    html = "".join(parts)

    # kicker -> headline -> bar -> subline, staggered 0.18s
    span = 2 * 0.18 + 0.5
    f = _fit_factor(duration_s, span)
    step = 0.18 * f
    d_text = 0.45 * f
    d_bar = 0.5 * f
    t0 = float(start_s)
    end_cap = t0 + float(duration_s) - 0.05
    js = [
        _from_to(f"#{kicker_id}", "opacity:0, y:28", "opacity:1, y:0",
                 d_text, t0),
        _from_to(f"#{headline_id}", "opacity:0, y:28", "opacity:1, y:0",
                 d_text, t0 + step),
        _from_to(f"#{bar_id}", "scaleX:0", "scaleX:1", d_bar, t0 + 2 * step),
        _from_to(f"#{subline_id}", "opacity:0, y:24", "opacity:1, y:0",
                 d_text, t0 + 2 * step),
    ]
    if first_scene:
        js = [line for line in js if f"#{headline_id}" not in line]
    # hard guarantee: nothing spills past the scene window
    assert (t0 + 2 * step) + max(d_text, d_bar) <= end_cap + 1e-6, \
        "title_card tweens exceed the scene window"
    return html, js


# ---------------------------------------------------------------------------
# Annotation card (translation of AnnotationCard.tsx)
# ---------------------------------------------------------------------------

def annotation_card(props: dict, *, scene_id: str, start_s: float,
                    duration_s: float) -> tuple[str, list[str]]:
    """Root-level two-card comparison clip; entry mode 2 (horizontal ``x``).

    Props: ``title, left_label, right_label, note`` plus palette overrides.
    The second card enters 0.4s after the first — deliberately a different
    motion pattern from :func:`title_card` so adjacent scenes never repeat the
    same entrance mechanically.
    """
    p = _props(props, ("title", "left_label", "right_label", "note"))
    title_id = f"{scene_id}-title"
    left_id = f"{scene_id}-left"
    right_id = f"{scene_id}-right"
    note_id = f"{scene_id}-note"

    # Vertical 9:16 stack per HyperFrames vertical.md (never side-by-side squeeze)
    card_style = (
        "background:" + p["surface_color"] +
        ";border-radius:20px;padding:24px 28px;"
        "border-left:8px solid ACCENT;word-break:break-word"
    )
    style = (
        "position:absolute;inset:0;background:" + p["bg_color"] +
        ";color:" + p["text_color"] + ";font-family:" + _FONT_STACK_ATTR +
        ";padding:320px 336px 720px 144px;display:flex;flex-direction:column;overflow:hidden"
    )
    first_scene = bool((props or {}).get("first_scene"))
    left_style = card_style.replace("ACCENT", _esc(p["accent2_color"]))
    right_style = card_style.replace("ACCENT", _esc(p["accent_color"]))
    parts = [
        _clip_open(scene_id, start_s, duration_s, track=20, style=style),
        f'<div id="{_esc(title_id)}" style="font-size:46px;font-weight:700;'
        f'line-height:1.2;margin-bottom:32px;opacity:{1 if first_scene else 0}">{_esc(p["title"])}</div>',
        f'<div style="display:flex;flex-direction:column;gap:24px">'
        f'<div id="{_esc(left_id)}" style="{left_style};opacity:0">'
        f'<div style="font-size:28px;color:{_esc(p["sub_color"])};'
        f'margin-bottom:12px">A</div>'
        f'<div style="font-size:38px;font-weight:650;line-height:1.3">'
        f'{_esc(p["left_label"])}</div></div>'
        f'<div id="{_esc(right_id)}" style="{right_style};opacity:0">'
        f'<div style="font-size:28px;color:{_esc(p["sub_color"])};'
        f'margin-bottom:12px">B</div>'
        f'<div style="font-size:38px;font-weight:650;line-height:1.3">'
        f'{_esc(p["right_label"])}</div></div></div>',
    ]
    if p["note"]:
        parts.append(
            f'<div id="{_esc(note_id)}" style="margin-top:32px;font-size:32px;'
            f'line-height:1.4;opacity:0">{_esc(p["note"])}</div>'
        )
    parts.append("</div>")
    html = "".join(parts)

    span = 0.4 + 0.18 + 0.45
    f = _fit_factor(duration_s, span)
    d = 0.45 * f
    t0 = float(start_s)
    js = [
        _from_to(f"#{title_id}", "opacity:0, x:-12", "opacity:1, x:0",
                 d, t0),
        _from_to(f"#{left_id}", "opacity:0, x:-12", "opacity:1, x:0",
                 d, t0),
        _from_to(f"#{right_id}", "opacity:0, x:12", "opacity:1, x:0",
                 d, t0 + 0.4 * f),
        _from_to(f"#{note_id}", "opacity:0, y:18", "opacity:1, y:0",
                 d, t0 + 0.4 * f + 0.18 * f),
    ]
    if not p["note"]:
        js = [line for line in js if f"#{note_id}" not in line]
    if first_scene:
        js = [line for line in js if f"#{title_id}" not in line]
    return html, js


# ---------------------------------------------------------------------------
# Callout overlay (media-scene upper layer; never a static bare background)
# ---------------------------------------------------------------------------

def callout_overlay(props: dict, *, scene_id: str, start_s: float,
                    duration_s: float) -> tuple[str, list[str]]:
    """Root-level transparent overlay clip with a semi-opaque label chip.

    Used on ``media`` scenes so every scene has a dynamic upper layer above
    the (slowly moving) background media. Props: ``label`` plus palette
    overrides. Entry mode 3: chip slides up-left with a ``scaleX`` accent bar.
    """
    p = _props(props, ("label",))
    overlay_id = f"overlay-{scene_id}"
    chip_id = f"{overlay_id}-chip"
    bar_id = f"{overlay_id}-bar"

    style = "position:absolute;inset:0;pointer-events:none;background:transparent"
    parts = [
        _clip_open(overlay_id, start_s, duration_s, track=15, style=style),
        f'<div id="{_esc(chip_id)}" style="position:absolute;left:120px;top:300px;'
        f'display:flex;align-items:center;gap:16px;opacity:0">'
        f'<div id="{_esc(bar_id)}" style="width:10px;height:52px;'
        f'background:{_esc(p["accent_color"])};transform-origin:top center;'
        f'transform:scaleY(0)"></div>'
        f'<div style="background:rgba(6,10,16,0.62);padding:16px 28px;'
        f'border-radius:14px;font-size:38px;font-weight:600;color:#FFFFFF;'
        f'font-family:{_FONT_STACK_ATTR};word-break:break-word;max-width:620px">'
        f'{_esc(p["label"])}</div></div>',
        "</div>",
    ]
    html = "".join(parts)

    f = _fit_factor(duration_s, 0.3 + 0.35)
    d = 0.3 * f
    t0 = float(start_s)
    js = [
        _from_to(f"#{chip_id}", "opacity:0, x:-40", "opacity:1, x:0",
                 d, t0),
        _from_to(f"#{bar_id}", "scaleY:0", "scaleY:1", 0.35 * f, t0 + 0.05),
    ]
    return html, js


# ---------------------------------------------------------------------------
# Manim recipe Native translations (#576): LaggedStart/Write reveal + continuity
# ---------------------------------------------------------------------------

def _term_list(props: dict) -> list[str]:
    raw = (props or {}).get("terms")
    if isinstance(raw, str) and raw.strip():
        terms = raw.split()
    elif isinstance(raw, (list, tuple)):
        terms = [str(t) for t in raw if str(t).strip()]
    else:
        terms = []
    if not terms:
        fsrc = str((props or {}).get("formula") or "").strip()
        terms = fsrc.split() if fsrc else []
    if not terms:
        fallback = str((props or {}).get("headline") or (props or {}).get("title") or "公式")
        terms = [fallback]
    return terms


def formula_reveal(props: dict, *, scene_id: str, start_s: float,
                   duration_s: float) -> tuple[str, list[str]]:
    """Manim ``LaggedStart`` + ``Write``-style staged reveal as HTML + GSAP.

    Props: ``terms`` (or ``formula``), ``title`` (optional), ``highlight_indices``
    / ``highlight_terms``, ``beat_s`` (beat grid step seconds), and optional
    ``anchor_offsets_s`` (absolute word-anchor seconds). Only whitelisted
    ``opacity, y, scaleX`` properties are tweened.
    """
    terms = _term_list(props)
    p = _props(props, ("title",))
    hi: set[int] = set()
    for x in (props.get("highlight_indices") or []):
        try:
            iv = int(x)
            if 0 <= iv < len(terms):
                hi.add(iv)
        except (TypeError, ValueError):
            continue
    hterms = [str(t) for t in (props.get("highlight_terms") or []) if str(t)]
    for i, term in enumerate(terms):
        if any(h in term for h in hterms):
            hi.add(i)

    title_id = f"{scene_id}-ftitle"
    style = (
        "position:absolute;inset:0;background:" + p["bg_color"] +
        ";color:" + p["text_color"] + ";font-family:" + _FONT_STACK_ATTR +
        ";padding:320px 336px 720px 144px;display:flex;flex-direction:column;"
        "justify-content:flex-start;overflow:hidden"
    )
    parts = [_clip_open(scene_id, start_s, duration_s, track=20, style=style)]
    if p["title"]:
        parts.append(
            f'<div id="{_esc(title_id)}" style="font-size:34px;color:'
            f'{_esc(p["sub_color"])};margin-bottom:56px;opacity:0">'
            f'{_esc(p["title"])}</div>'
        )
    parts.append('<div style="display:flex;flex-wrap:wrap;align-items:center;'
                 'justify-content:center;gap:0;row-gap:36px">')
    first_scene = bool((props or {}).get("first_scene"))
    for i, term in enumerate(terms):
        color = p["accent_color"] if i in hi else p["text_color"]
        term_op = 1 if (first_scene and i == 0) else 0
        parts.append(
            f'<div style="display:inline-flex;flex-direction:column;align-items:center;'
            f'margin:0 16px 24px 16px">'
            f'<span id="{_esc(scene_id)}-term-{i}" style="display:inline-block;'
            f'font-size:56px;font-weight:700;line-height:1.3;color:{_esc(color)};'
            f'max-width:600px;overflow-wrap:anywhere;opacity:{term_op};white-space:pre-wrap">'
            f'{_esc(term)}</span>'
        )
        if i in hi:
            parts.append(
                f'<div id="{_esc(scene_id)}-bar-{i}" style="margin-top:16px;'
                f'width:100%;height:8px;background:{_esc(p["accent_color"])};'
                f'transform-origin:left center;transform:scaleX(0)"></div>'
            )
        parts.append("</div>")
    parts.extend(["</div>", "</div>"])
    html = "".join(parts)

    budget = max(0.1, float(duration_s) - 0.05)
    rel, d_text = _beat_offsets(
        len(terms), duration_s, float(props.get("beat_s") or 0.22),
        props.get("anchor_offsets_s"), start_s)
    t0 = float(start_s)
    js: list[str] = []
    if p["title"]:
        td = min(0.3, budget)
        js.append(_from_to(f"#{title_id}", "opacity:0, y:16", "opacity:1, y:0", td, t0))
    for i, r in enumerate(rel):
        at = t0 + r
        d = min(d_text, max(0.06, budget - r))
        if first_scene and i == 0:
            continue
        js.append(_from_to(f"#{scene_id}-term-{i}", "opacity:0, y:20",
                           "opacity:1, y:0", d, at))
        if i in hi:
            b_rel = min(max(0.0, budget - 0.06), r + d * 0.6)
            b_d = min(0.25, max(0.05, budget - b_rel))
            js.append(_from_to(f"#{scene_id}-bar-{i}", "scaleX:0", "scaleX:1",
                               b_d, t0 + b_rel))
    return html, js


def derivation(props: dict, *, scene_id: str, start_s: float,
               duration_s: float) -> tuple[str, list[str]]:
    """Manim ``Transform`` continuity: shared anchor stays put, steps evolve.

    The ``shared`` expression is rendered persistently and never tweened (no
    clear-screen reset and no shared-term flicker). Successive ``steps`` reveal
    below it in staggered beats so labels never overlap in-place.
    """
    p = _props(props, ())
    raw_shared = (props or {}).get("shared")
    if raw_shared is None:
        st = (props or {}).get("shared_terms")
        if isinstance(st, (list, tuple)):
            raw_shared = " ".join(str(s) for s in st if str(s).strip())
    shared = str(raw_shared or props.get("formula") or props.get("title") or "")
    raw_steps = (props or {}).get("steps")
    if isinstance(raw_steps, str) and raw_steps.strip():
        steps = [raw_steps]
    elif isinstance(raw_steps, (list, tuple)):
        steps = [str(s) for s in raw_steps if str(s).strip()]
    else:
        steps = []
    if not steps:
        steps = [str(props.get("note") or props.get("caption") or shared or "推导")]

    title_id = f"{scene_id}-dtitle"
    shared_id = f"{scene_id}-shared"
    title_text = str(props.get("title") or props.get("kicker") or "")
    style = (
        "position:absolute;inset:0;background:" + p["bg_color"] +
        ";color:" + p["text_color"] + ";font-family:" + _FONT_STACK_ATTR +
        ";padding:320px 336px 720px 144px;display:flex;flex-direction:column;"
        "justify-content:flex-start;overflow:hidden"
    )
    parts = [_clip_open(scene_id, start_s, duration_s, track=20, style=style)]
    if title_text:
        parts.append(
            f'<div id="{_esc(title_id)}" style="font-size:34px;color:'
            f'{_esc(p["sub_color"])};margin-bottom:40px">{_esc(title_text)}</div>'
        )
    parts.append(
        f'<div id="{_esc(shared_id)}" style="font-size:52px;font-weight:700;'
        f'line-height:1.3;color:{_esc(p["accent_color"])};padding:24px 28px;'
        f'background:{_esc(p["surface_color"])};border-radius:20px;'
        f'border-left:10px solid {_esc(p["accent_color"])};word-break:break-word;'
        f'margin-bottom:36px">{_esc(shared)}</div>'
    )
    for i, step in enumerate(steps):
        parts.append(
            f'<div id="{_esc(scene_id)}-step-{i}" style="font-size:38px;'
            f'line-height:1.35;padding:16px 24px;margin-bottom:18px;'
            f'background:{_esc(p["surface_color"])};border-radius:16px;'
            f'opacity:0;word-break:break-word">{_esc(step)}</div>'
        )
    parts.append("</div>")
    html = "".join(parts)

    budget = max(0.1, float(duration_s) - 0.05)
    step_nominal = float(props.get("beat_s") or 0.3)
    if step_nominal <= 0:
        step_nominal = 0.3
    n_steps = len(steps)
    if n_steps > 1:
        nominal_span = (n_steps - 1) * step_nominal
        span = min(max(nominal_span, budget * 0.65), budget * 0.8)
        rel = [round(0.1 + span * i / (n_steps - 1), 6) for i in range(n_steps)]
    else:
        rel = [0.0]
    max_off = max(rel)
    max_allowed = max(0.0, budget - 0.08)
    if max_off > max_allowed and max_off > 0:
        rel = [round(r * (max_allowed / max_off), 6) for r in rel]
        max_off = max(rel)
    d_text = max(0.06, min(0.35, budget - max_off))
    t0 = float(start_s)
    js = []
    for i, r in enumerate(rel):
        d = min(d_text, max(0.06, budget - r))
        js.append(_from_to(f"#{scene_id}-step-{i}", "opacity:0, x:-24",
                           "opacity:1, x:0", d, t0 + r))
    return html, js
