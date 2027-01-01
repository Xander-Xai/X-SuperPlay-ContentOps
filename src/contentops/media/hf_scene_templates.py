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
from functools import lru_cache

__all__ = [
    "title_card", "annotation_card", "callout_overlay",
    "formula_reveal", "derivation", "measure_text_width_px",
    "PALETTE_COLOR_KEYS",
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


#: Palette keys a caller (account DNA / overlay_props override) may supply.
PALETTE_COLOR_KEYS = tuple(_DEFAULTS)


def _props(props: dict, keys: tuple[str, ...]) -> dict:
    out = dict(_DEFAULTS)
    for key in PALETTE_COLOR_KEYS:
        value = (props or {}).get(key)
        text = "" if value is None else str(value).strip()
        if text:
            out[key] = text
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


def _str_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, (list, tuple, set)):
        return [str(t) for t in value if str(t).strip()]
    return []


@lru_cache(maxsize=32)
def _default_font(size: int):
    """Default Pillow font for ``size``; read-only measurements reuse it."""
    from PIL import ImageFont
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


def measure_text_width_px(text: str, font_size_px: int) -> int:
    """Pillow ``getbbox`` width with a 1.0em-per-CJK-glyph lower bound.

    Bundled ``load_default`` has no CJK glyphs (renders ~0.55em tofu boxes),
    which under-measured Chinese text; every full-width codepoint (>= U+2E80)
    therefore contributes at least ``1.0 * font_size_px`` while contiguous
    Latin runs keep exact ``getbbox`` kerning widths.
    """
    size = max(1, int(font_size_px))
    font = _default_font(size)
    s = str(text or "")
    if not s:
        return 0
    total = 0.0
    run: list[str] = []

    def _flush() -> None:
        nonlocal total
        if run:
            left, _top, right, _bottom = font.getbbox("".join(run))
            total += max(0, right - left)
            run.clear()

    for ch in s:
        if ord(ch) >= 0x2E80:
            _flush()
            total += size
        else:
            run.append(ch)
    _flush()
    return max(0, int(round(total)))


def _beat_offsets(n: int, duration_s: float, step_nominal: float,
                  anchor_offsets_s: list | None = None,
                  start_s: float = 0.0) -> tuple[list[float], float]:
    """Return (relative entrance offsets, tween duration) inside the scene budget.

    ``anchor_offsets_s`` carries ``n`` absolute seconds (word-level anchors);
    when given with a length mismatch or non-numeric entry it raises
    ``ValueError`` rather than silently falling back. Otherwise offsets sit on
    a ``step_nominal`` beat grid. Both scale together to fit ``duration_s``.
    """
    n = max(1, int(n))
    budget = max(0.1, float(duration_s) - 0.05)
    step = float(step_nominal or 0.22)
    if step <= 0:
        step = 0.22
    if anchor_offsets_s is not None:
        anchors = list(anchor_offsets_s)
        if len(anchors) != n:
            raise ValueError(
                f"anchor_offsets_s length {len(anchors)} does not match item count {n}")
        rel = []
        for a in anchors:
            try:
                off = float(a) - float(start_s)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"anchor_offsets_s entry not numeric: {a!r}") from exc
            rel.append(max(0.0, min(budget, off)))
    else:
        rel = [round(i * step, 6) for i in range(n)]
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
        ";padding:360px 320px 720px 136px;display:flex;flex-direction:column;"
        "justify-content:flex-start;overflow:hidden"
    )
    parts = [_clip_open(inner_id, start_s, duration_s, track=20, style=style)]
    if p["kicker"]:
        parts.append(
            f'<div id="{_esc(kicker_id)}" style="font-size:30px;letter-spacing:2px;'
            f'color:{_esc(p["sub_color"])};opacity:0;margin-bottom:36px">'
            f'{_esc(p["kicker"])}</div>'
        )
    parts.append(
        f'<div id="{_esc(headline_id)}" style="font-size:{font_px}px;font-weight:700;'
        f'line-height:1.2;opacity:{1 if first_scene else 0};word-break:break-word">'
        f'{_esc(p["headline"])}</div>'
    )
    parts.append(
        f'<div id="{_esc(bar_id)}" style="margin-top:36px;height:12px;'
        f'width:360px;background:{_esc(p["accent_color"])};'
        f'transform-origin:left center;transform:scaleX(0)"></div>'
    )
    if p["subline"]:
        parts.append(
            f'<div id="{_esc(subline_id)}" style="margin-top:40px;font-size:38px;'
            f'line-height:1.4;opacity:0;word-break:break-word">'
            f'{_esc(p["subline"])}</div>'
        )
    parts.append("</div>")
    html = "".join(parts)

    # kicker -> headline -> bar -> subline, staggered 0.18s (or word-anchor/beat overrides)
    span = 2 * 0.18 + 0.5
    f = _fit_factor(duration_s, span)
    step = 0.18 * f
    d_text = 0.45 * f
    d_bar = 0.5 * f
    t0 = float(start_s)
    budget = max(0.1, float(duration_s) - 0.05)
    rel = [0.0, step, 2 * step, 2 * step]
    if (props or {}).get("anchor_offsets_s") is not None or (props or {}).get("beat_s"):
        rel, d_fit = _beat_offsets(
            4, duration_s, float((props or {}).get("beat_s") or 0.18),
            (props or {}).get("anchor_offsets_s"), start_s)
        d_text = min(d_text, d_fit)
    d_bar = min(d_bar, d_text)
    offs = [t0 + r for r in rel]
    d_items = [
        min(d_text, max(0.05, budget - rel[0])),
        min(d_text, max(0.05, budget - rel[1])),
        min(d_bar, max(0.05, budget - rel[2])),
        min(d_text, max(0.05, budget - rel[3])),
    ]
    js = [
        _from_to(f"#{kicker_id}", "opacity:0, y:28", "opacity:1, y:0", d_items[0], offs[0]),
        _from_to(f"#{headline_id}", "opacity:0, y:28", "opacity:1, y:0", d_items[1], offs[1]),
        _from_to(f"#{bar_id}", "scaleX:0", "scaleX:1", d_items[2], offs[2]),
        _from_to(f"#{subline_id}", "opacity:0, y:24", "opacity:1, y:0", d_items[3], offs[3]),
    ]
    if first_scene:
        js = [line for line in js if f"#{headline_id}" not in line]
    if not p["kicker"]:
        js = [line for line in js if f"#{kicker_id}" not in line]
    if not p["subline"]:
        js = [line for line in js if f"#{subline_id}" not in line]
    for at, d in zip(offs, d_items):
        assert at + d <= t0 + budget + 1e-6, "title_card tweens exceed the scene window"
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
        ";padding:360px 336px 720px 144px;display:flex;flex-direction:column;overflow:hidden"
    )
    first_scene = bool((props or {}).get("first_scene"))
    left_style = card_style.replace("ACCENT", _esc(p["accent2_color"]))
    right_style = card_style.replace("ACCENT", _esc(p["accent_color"]))
    try:
        title_px = max(28, int((props or {}).get("font_size_px") or 46))
    except (TypeError, ValueError):
        title_px = 46
    parts = [
        _clip_open(scene_id, start_s, duration_s, track=20, style=style),
        f'<div id="{_esc(title_id)}" style="font-size:{title_px}px;font-weight:700;'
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
    budget = max(0.1, float(duration_s) - 0.05)
    if (props or {}).get("anchor_offsets_s") is not None:
        rel, d_fit = _beat_offsets(
            4, duration_s, 0.3, (props or {}).get("anchor_offsets_s"), start_s)
        offs = [t0 + r for r in rel]
        d_use = min(d, d_fit)
        d_items = [min(d_use, max(0.05, budget - r)) for r in rel]
    else:
        offs = [t0, t0, t0 + 0.4 * f, t0 + 0.4 * f + 0.18 * f]
        d_items = [min(d, max(0.05, budget - o + t0)) for o in offs]
    js = [
        _from_to(f"#{title_id}", "opacity:0, x:-12", "opacity:1, x:0", d_items[0], offs[0]),
        _from_to(f"#{left_id}", "opacity:0, x:-12", "opacity:1, x:0", d_items[1], offs[1]),
        _from_to(f"#{right_id}", "opacity:0, x:12", "opacity:1, x:0", d_items[2], offs[2]),
        _from_to(f"#{note_id}", "opacity:0, y:18", "opacity:1, y:0", d_items[3], offs[3]),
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

    try:
        label_px = max(28, int((props or {}).get("font_size_px") or 38))
    except (TypeError, ValueError):
        label_px = 38
    style = "position:absolute;inset:0;pointer-events:none;background:transparent"
    parts = [
        _clip_open(overlay_id, start_s, duration_s, track=15, style=style),
        f'<div id="{_esc(chip_id)}" style="position:absolute;left:120px;top:300px;'
        f'display:flex;align-items:center;gap:16px;opacity:0">'
        f'<div id="{_esc(bar_id)}" style="width:10px;height:52px;'
        f'background:{_esc(p["accent_color"])};transform-origin:top center;'
        f'transform:scaleY(0)"></div>'
        f'<div style="background:{_esc(p["surface_color"])};padding:16px 28px;'
        f'border-radius:14px;font-size:{label_px}px;font-weight:600;'
        f'color:{_esc(p["text_color"])};'
        f'font-family:{_FONT_STACK_ATTR};word-break:break-word;max-width:600px">'
        f'{_esc(p["label"])}</div></div>',
        "</div>",
    ]
    html = "".join(parts)

    f = _fit_factor(duration_s, 0.3 + 0.35)
    d = 0.3 * f
    t0 = float(start_s)
    chip_at = t0
    raw_anchors = (props or {}).get("anchor_offsets_s")
    if isinstance(raw_anchors, (list, tuple)) and raw_anchors:
        chip_at = t0 + max(0.0, min(max(0.0, float(duration_s) - 0.4),
                                    float(raw_anchors[0]) - t0))
    js = [
        _from_to(f"#{chip_id}", "opacity:0, x:-40", "opacity:1, x:0",
                 min(d, max(0.05, float(duration_s) - (chip_at - t0) - 0.05)), chip_at),
        _from_to(f"#{bar_id}", "scaleY:0", "scaleY:1", 0.35 * f, chip_at + 0.05),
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
    raw_hi = (props or {}).get("highlight_indices")
    hi_list = [raw_hi] if isinstance(raw_hi, int) and not isinstance(raw_hi, bool) else (raw_hi or [])
    if not isinstance(hi_list, (list, tuple, set)):
        hi_list = [hi_list]
    for x in hi_list:
        try:
            iv = int(x)
            if 0 <= iv < len(terms):
                hi.add(iv)
        except (TypeError, ValueError):
            continue
    hterms = _str_list((props or {}).get("highlight_terms"))
    try:
        term_px = max(28, int((props or {}).get("font_size_px") or 56))
    except (TypeError, ValueError):
        term_px = 56
    for i, term in enumerate(terms):
        if any(h in term for h in hterms):
            hi.add(i)

    title_id = f"{scene_id}-ftitle"
    style = (
        "position:absolute;inset:0;background:" + p["bg_color"] +
        ";color:" + p["text_color"] + ";font-family:" + _FONT_STACK_ATTR +
        ";padding:360px 336px 720px 144px;display:flex;flex-direction:column;"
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
            f'font-size:{term_px}px;font-weight:700;line-height:1.3;color:{_esc(color)};'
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
    below it in staggered beats so labels never overlap in-place. With
    ``retain_steps: true`` each step occupies its own normal-flow row and stays
    visible after the second step appears. Supply exactly two populated steps. The default
    single shared slot crossfades earlier steps out.
    """
    p = _props(props, ())
    retain_steps = (props or {}).get("retain_steps") is True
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
    if retain_steps and len(steps) != 2:
        raise ValueError(
            f"retain_steps requires exactly two populated steps, got {len(steps)}")
    if not steps:
        steps = [str(props.get("note") or props.get("caption") or shared or "推导")]

    title_id = f"{scene_id}-dtitle"
    shared_id = f"{scene_id}-shared"
    title_text = str(props.get("title") or props.get("kicker") or "")
    style = (
        "position:absolute;inset:0;background:" + p["bg_color"] +
        ";color:" + p["text_color"] + ";font-family:" + _FONT_STACK_ATTR +
        ";padding:360px 336px 720px 144px;display:flex;flex-direction:column;"
        "justify-content:flex-start;overflow:hidden"
    )
    parts = [_clip_open(scene_id, start_s, duration_s, track=20, style=style)]
    if title_text:
        parts.append(
            f'<div id="{_esc(title_id)}" style="font-size:34px;color:'
            f'{_esc(p["sub_color"])};margin-bottom:40px">{_esc(title_text)}</div>'
        )
    try:
        shared_px = max(28, int((props or {}).get("font_size_px") or 52))
    except (TypeError, ValueError):
        shared_px = 52
    parts.append(
        f'<div id="{_esc(shared_id)}" style="font-size:{shared_px}px;font-weight:700;'
        f'line-height:1.3;color:{_esc(p["accent_color"])};padding:24px 28px;'
        f'background:{_esc(p["surface_color"])};border-radius:20px;'
        f'border-left:10px solid {_esc(p["accent_color"])};word-break:break-word;'
        f'margin-bottom:36px">{_esc(shared)}</div>'
    )
    if retain_steps:
        parts.append(
            '<div style="display:flex;flex-direction:column;gap:24px;width:600px">')
    else:
        parts.append('<div style="position:relative;width:600px;height:210px">')
    slot_pos = "" if retain_steps else "position:absolute;left:0;top:0;"
    for i, step in enumerate(steps):
        parts.append(
            f'<div id="{_esc(scene_id)}-step-{i}" style="{slot_pos}'
            f'width:600px;font-size:38px;line-height:1.35;padding:20px 24px;'
            f'background:{_esc(p["surface_color"])};border-radius:16px;'
            f'opacity:0;word-break:break-word">{_esc(step)}</div>'
        )
    parts.extend(["</div>", "</div>"])
    html = "".join(parts)

    # Transform semantics: one focus slot; previous step crossfades OUT while the
    # next crossfades IN on the same anchor; the final step stays on screen.
    budget = max(0.1, float(duration_s) - 0.05)
    step_nominal = float(props.get("beat_s") or 0.3)
    if step_nominal <= 0:
        step_nominal = 0.3
    n_steps = len(steps)
    if n_steps > 1:
        if (props or {}).get("anchor_offsets_s") is not None:
            rel, _ = _beat_offsets(
                n_steps, duration_s, step_nominal,
                (props or {}).get("anchor_offsets_s"), start_s)
            # Enforce strictly increasing offsets so crossfade slots never collide
            floor_step = (budget * 0.75) / (n_steps - 1)
            fixed = [rel[0]]
            for i in range(1, n_steps):
                fixed.append(round(max(rel[i], fixed[-1] + floor_step * 0.5), 6))
            mx = max(fixed)
            cap_max = max(0.1, budget * 0.75)
            if mx > cap_max and mx > 0:
                scale = cap_max / mx
                rel = [round(v * scale, 6) for v in fixed]
            else:
                rel = fixed
        else:
            nominal_span = (n_steps - 1) * step_nominal
            span = min(max(nominal_span, budget * 0.65), budget * 0.8)
            rel = [round(0.1 + span * i / (n_steps - 1), 6) for i in range(n_steps)]
    else:
        rel = [0.0]
    max_off = max(rel)
    max_allowed = max(0.0, budget - 0.3)
    if max_off > max_allowed and max_off > 0:
        rel = [round(r * (max_allowed / max_off), 6) for r in rel]
        max_off = max(rel)
    gaps = [rel[i + 1] - rel[i] for i in range(n_steps - 1)]
    min_gap = min(gaps) if gaps else max(0.2, budget / 2)
    d_base = max(0.06, min(0.28, min_gap * 0.35))
    t0 = float(start_s)
    js = []
    for i, r in enumerate(rel):
        eat_abs = round(t0 + r, 3)
        if i < n_steps - 1:
            next_eat_abs = round(t0 + rel[i + 1], 3)
            d_exit_q = round(min(d_base, max(0.06, (next_eat_abs - eat_abs) * 0.4)), 3)
            x_at = round(next_eat_abs - d_exit_q, 3)
            d_exit_q = round(next_eat_abs - x_at, 3)
            d_enter = round(min(d_base, max(0.03, x_at - eat_abs - 0.002)), 3)
        else:
            d_enter = round(min(d_base, max(0.05, budget - r)), 3)
            x_at = None
            d_exit_q = 0.0
        js.append(_from_to(f"#{scene_id}-step-{i}", "opacity:0, y:18",
                           "opacity:1, y:0", d_enter, eat_abs))
        if not retain_steps and i < n_steps - 1 and x_at is not None:
            js.append(
                f'tl.to("#{scene_id}-step-{i}", '
                f'{{opacity:0, y:-14, duration:{_n(d_exit_q)}, ease:"power2.in"}}, '
                f'{_n(x_at)});'
            )
    return html, js
