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

__all__ = ["title_card", "annotation_card", "callout_overlay"]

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
    inner_id = f"{scene_id}"
    kicker_id = f"{scene_id}-kicker"
    headline_id = f"{scene_id}-headline"
    bar_id = f"{scene_id}-bar"
    subline_id = f"{scene_id}-subline"

    style = (
        "position:absolute;inset:0;background:" + p["bg_color"] +
        ";color:" + p["text_color"] + ";font-family:" + _FONT_STACK_ATTR +
        ";padding:120px 88px;display:flex;flex-direction:column;"
        "justify-content:center;overflow:hidden"
    )
    parts = [
        _clip_open(inner_id, start_s, duration_s, track=20, style=style),
        f'<div id="{_esc(kicker_id)}" style="font-size:30px;letter-spacing:2px;'
        f'color:{_esc(p["sub_color"])};opacity:0;margin-bottom:48px">'
        f'{_esc(p["kicker"])}</div>',
        f'<div id="{_esc(headline_id)}" style="font-size:66px;font-weight:700;'
        f'line-height:1.18;opacity:0;word-break:break-word">'
        f'{_esc(p["headline"])}</div>',
        f'<div id="{_esc(bar_id)}" style="margin-top:44px;height:12px;'
        f'width:420px;background:{_esc(p["accent_color"])};'
        f'transform-origin:left center;transform:scaleX(0)"></div>',
        f'<div id="{_esc(subline_id)}" style="margin-top:56px;font-size:42px;'
        f'line-height:1.5;opacity:0;word-break:break-word">'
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

    card_style = (
        "flex:1;background:" + p["surface_color"] +
        ";border-radius:20px;padding:36px;min-height:420px;"
        "border-top:8px solid ACCENT;word-break:break-word"
    )
    style = (
        "position:absolute;inset:0;background:" + p["bg_color"] +
        ";color:" + p["text_color"] + ";font-family:" + _FONT_STACK_ATTR +
        ";padding:96px 80px;display:flex;flex-direction:column;overflow:hidden"
    )
    left_style = card_style.replace("ACCENT", _esc(p["accent2_color"]))
    right_style = card_style.replace("ACCENT", _esc(p["accent_color"]))
    parts = [
        _clip_open(scene_id, start_s, duration_s, track=20, style=style),
        f'<div id="{_esc(title_id)}" style="font-size:60px;font-weight:700;'
        f'line-height:1.2;opacity:0">{_esc(p["title"])}</div>',
        f'<div style="display:flex;gap:28px;margin-top:64px">'
        f'<div id="{_esc(left_id)}" style="{left_style};opacity:0">'
        f'<div style="font-size:28px;color:{_esc(p["sub_color"])};'
        f'margin-bottom:24px">A</div>'
        f'<div style="font-size:44px;font-weight:650;line-height:1.3">'
        f'{_esc(p["left_label"])}</div></div>'
        f'<div id="{_esc(right_id)}" style="{right_style};opacity:0">'
        f'<div style="font-size:28px;color:{_esc(p["sub_color"])};'
        f'margin-bottom:24px">B</div>'
        f'<div style="font-size:44px;font-weight:650;line-height:1.3">'
        f'{_esc(p["right_label"])}</div></div></div>',
        f'<div id="{_esc(note_id)}" style="margin-top:56px;font-size:36px;'
        f'line-height:1.45;opacity:0">{_esc(p["note"])}</div>',
        "</div>",
    ]
    html = "".join(parts)

    span = 0.4 + 0.45
    f = _fit_factor(duration_s, span)
    d = 0.45 * f
    t0 = float(start_s)
    js = [
        _from_to(f"#{title_id}", "opacity:0, x:-24", "opacity:1, x:0",
                 d, t0),
        _from_to(f"#{left_id}", "opacity:0, x:-60", "opacity:1, x:0",
                 d, t0),
        _from_to(f"#{right_id}", "opacity:0, x:60", "opacity:1, x:0",
                 d, t0 + 0.4 * f),
        _from_to(f"#{note_id}", "opacity:0, y:18", "opacity:1, y:0",
                 d, t0 + 0.4 * f + 0.18 * f),
    ]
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
        f'<div id="{_esc(chip_id)}" style="position:absolute;left:80px;top:170px;'
        f'display:flex;align-items:center;gap:16px;opacity:0">'
        f'<div id="{_esc(bar_id)}" style="width:10px;height:52px;'
        f'background:{_esc(p["accent_color"])};transform-origin:top center;'
        f'transform:scaleY(0)"></div>'
        f'<div style="background:rgba(6,10,16,0.62);padding:16px 28px;'
        f'border-radius:14px;font-size:40px;font-weight:600;color:#FFFFFF;'
        f'font-family:{_FONT_STACK_ATTR};word-break:break-word;max-width:860px">'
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
