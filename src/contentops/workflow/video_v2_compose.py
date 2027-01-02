"""HyperFrames + Remotion master render chain v2 — the single composition path.

Founder chain decision (2026-12-31), enforced by this module's structure:

- the **only** master timeline and final renderer is HyperFrames ``0.10.84``;
- Remotion is the **visual template source** only: its card designs are
  translated natively (see :mod:`contentops.media.hf_scene_templates`) into
  HyperFrames HTML + GSAP fragments — ``remotion render`` is never called;
- **Easel is fully absent** from this chain: no Easel assembly entry point is
  imported or invoked, and no second subtitle burn happens anywhere;
- narration and ASR use the MiniMax subscription through the absorbed
  ``contentops.media.v2_audio_pipeline``: per-line DNA voice/model TTS
  (``speech-2.8-hd``, cache before billing, ``BillingGuard``) whose measured
  line durations drive scene boundaries, plus human-policy-authorized
  word-level ``asr-1.0`` timestamps; no local offline models;
- captions belong exclusively to the HyperFrames captions track
  (``data-track-kind="captions"``, HTML + GSAP), built from ASR word timing;
- anti-page-flip structure: one continuous narration ``<audio>`` runs through
  the whole piece while scenes cut visually (audio/picture decoupling), every
  scene carries a moving upper layer, and entrance modes alternate so adjacent
  scenes never repeat one mechanical pattern.

Every receipt is explicitly ``production_ready: false`` and
``publish_authorized: false``; a human review is still required.
"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Callable

from contentops.media import hf_scene_templates as _tpl
from contentops.media import caption_track as _ct
from contentops.media import hyperframes_render
from contentops.media import master_chain_qc as _mcq
from contentops.media import v2_audio_pipeline as _audio
from contentops.media import sfx_pack as _sfx
from contentops.media.fingerprint import sha256_file
from contentops.media.master_chain_qc import MasterChainQcError
from contentops.media.master_chain_profile import (
    load_master_chain_profile,
    profile_sha256,
    assert_master_chain_backend,
    MasterChainProfileError,
)
from contentops.media.hyperframes_render import (
    composition_inputs_sha256 as _composition_inputs_sha256,
)
from contentops.media.real_source_duration import (
    NON_REAL_SOURCE_KINDS,
    REAL_SOURCE_KINDS,
    USABLE_PERMISSIONS,
    normalise_source_kind,
)
from contentops.receipt_io import atomic_write_json, rel_path
from contentops.media.hyperframes_runtime import (
    DEFAULT_REPO_ROOT as REPO_ROOT,
    VERSION as ENGINE_VERSION,
)

ENGINE = "hyperframes"
SCHEMA = "contentops.v2-compose/v1"
PLAN_SCHEMA = "contentops.v2-scene-plan/v1"
FPS = 30
MIN_SLOT_S = 0.3
MIN_TOTAL_S = 3.0
DURATION_TOLERANCE_S = 0.5
VIDEO_EXTS = {".mp4", ".mov", ".webm", ".m4v"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
CAMERA_MOVES = ("push", "pull", "pan", "hold")
_AUTO_CAMERA_CYCLE = ("push", "pan", "pull", "hold", "pan", "push", "hold", "pull")

#: Account DNA palette source key per shared template palette prop key.
_DNA_PALETTE_SOURCE_KEYS = {
    "bg_color": "bg",
    "surface_color": "surface",
    "text_color": "ink",
    "sub_color": "sub",
    "accent_color": "accent",
    "accent2_color": "accent2",
}
#: Account DNA palette keys -> card template color props (keys reused from the
#: template module so a new template palette key cannot drift silently).
_DNA_PALETTE_KEYS = tuple(
    (_DNA_PALETTE_SOURCE_KEYS[prop_key], prop_key)
    for prop_key in _tpl.PALETTE_COLOR_KEYS)


def _dna_visual(account_dna: dict | None) -> dict:
    if not isinstance(account_dna, dict):
        return {}
    visual = account_dna.get("visual")
    return visual if isinstance(visual, dict) else {}


def _dna_palette(account_dna: dict | None) -> dict:
    visual = _dna_visual(account_dna)
    motion = visual.get("motion")
    profile = motion.get("motion_profile") if isinstance(motion, dict) else None
    palette = profile.get("palette") if isinstance(profile, dict) else None
    if not isinstance(palette, dict):
        # Account DNAs may declare a flat ``visual.palette`` (same keys).
        palette = visual.get("palette")
    return palette if isinstance(palette, dict) else {}


def dna_palette_colors(account_dna: dict | None) -> dict:
    """Map ``visual.motion.motion_profile.palette`` to card template props.

    ``bg -> bg_color``, ``surface -> surface_color``, ``ink -> text_color``,
    ``sub -> sub_color``, ``accent -> accent_color``, ``accent2 ->
    accent2_color``. When the palette declares no accent (or is absent) the
    accent falls back to ``visual.accent``. Explicit ``overlay_props`` on a
    line override anything returned here.
    """
    visual = _dna_visual(account_dna)
    palette = _dna_palette(account_dna)
    colors: dict[str, str] = {}
    for source_key, prop_key in _DNA_PALETTE_KEYS:
        value = palette.get(source_key)
        if isinstance(value, str) and value.strip():
            colors[prop_key] = value.strip()
    if "accent_color" not in colors:
        accent = visual.get("accent")
        if isinstance(accent, str) and accent.strip():
            colors["accent_color"] = accent.strip()
    return colors


_SCRIPTS_DIR = Path(__file__).resolve().parents[3] / "scripts"

#: Frame background when no account DNA palette supplies ``bg``.
PAGE_BG_DEFAULT = "#0B0F14"
#: Media stage height: the uncropped media band sits above the caption lane
#: (captions render around y in [1040, 1230]) (#585 defect 2).
MEDIA_STAGE_HEIGHT_PX = 980
#: Declarative virtual-camera staging (``media`` scenes only, fail closed).
VIRTUAL_CAMERA_STAGE_STYLES = ("dark-3d", "clean")
VIRTUAL_CAMERA_MIN_ZOOM = 1.0
VIRTUAL_CAMERA_MAX_ZOOM = 2.5
#: Configurable caption themes; ``pill`` is the byte-identical default.
CAPTION_THEMES = ("pill", "stroked-clean", "chalkboard-minimal")
#: Minimal chalkboard caption plate; white text clears WCAG AA over both the
#: ``#FFFFFF`` and ``#000000`` worst-case substrates.
CAPTION_CHALKBOARD_BG = "rgba(15,23,42,0.86)"
#: Light, high-contrast caption pill (readable over both paper cards and media).
CAPTION_BACKGROUND = "rgba(255,255,255,0.92)"
CAPTION_MIN_CONTRAST = 4.5
CAPTION_DEFAULT_TEXT_COLOR = "#18232B"
CAPTION_DEFAULT_FONT_STACK = '"Noto Sans CJK SC","Microsoft YaHei",sans-serif'
CAPTION_DEFAULT_MAX_CHARS_PER_LINE = 18
CAPTION_MIN_FONT_PX = 40
CAPTION_FRAME_HEIGHT_PX = 1920
CAPTION_SAFE_TOP_PX = 288
CAPTION_SAFE_BOTTOM_PX = 1248
CAPTION_PADDING_X_PX = 12
CAPTION_PADDING_Y_PX = 10
#: Text line budget inside the ``left:120px;width:656px`` box (656 - 2*12 - margin).
CAPTION_MAX_TEXT_WIDTH_PX = 616
#: Horizontal 16:9 caption lane geometry (``left:120px;width:1680px;bottom:48px``).
CAPTION_HORIZONTAL_BOX_WIDTH_PX = 1680
CAPTION_HORIZONTAL_MAX_TEXT_WIDTH_PX = 1600
CAPTION_HORIZONTAL_BOTTOM_PX = 48
CAPTION_LEFT_PX = 120
CAPTION_BOX_WIDTH_PX = 656
CAPTION_LINE_HEIGHT = 1.3


def _parse_color(value) -> tuple[int, int, int, float] | None:
    text = str(value or "").strip()
    if text.startswith("#"):
        hexa = text[1:]
        if len(hexa) == 3:
            hexa = "".join(ch * 2 for ch in hexa)
        if len(hexa) == 6 and all(ch in "0123456789abcdefABCDEF" for ch in hexa):
            return int(hexa[0:2], 16), int(hexa[2:4], 16), int(hexa[4:6], 16), 1.0
        return None
    match = re.fullmatch(
        r"rgba?\(\s*([0-9]+)\s*,\s*([0-9]+)\s*,\s*([0-9]+)"
        r"\s*(?:,\s*([0-9.]+)\s*)?\)", text.lower())
    if not match:
        return None
    r, g, b = int(match.group(1)), int(match.group(2)), int(match.group(3))
    alpha = float(match.group(4)) if match.group(4) is not None else 1.0
    if max(r, g, b) > 255:
        return None
    return r, g, b, max(0.0, min(1.0, alpha))


def _hex_from_rgb(rgb) -> str:
    return "#%02X%02X%02X" % tuple(max(0, min(255, int(v))) for v in rgb)


def _flatten_color_to_hex(color, background) -> str | None:
    """Opaque hex for a (possibly translucent) color composited over background."""
    fg = _parse_color(color)
    bg = _parse_color(background) if isinstance(background, str) else background
    if fg is None or bg is None:
        return None
    r, g, b, alpha = fg
    if alpha >= 1.0:
        return _hex_from_rgb((r, g, b))
    br, bgc, bb = bg[0], bg[1], bg[2]
    return _hex_from_rgb((
        round(alpha * r + (1.0 - alpha) * br),
        round(alpha * g + (1.0 - alpha) * bgc),
        round(alpha * b + (1.0 - alpha) * bb),
    ))


def _linear_channel(channel: int) -> float:
    c = max(0, min(255, int(channel))) / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def wcag_relative_luminance(color: str) -> float:
    """WCAG 2.x relative luminance of a hex/rgb/rgba color."""
    parsed = _parse_color(color)
    if parsed is None:
        raise ValueError(f"V2_COLOR_INVALID: {color!r}")
    r, g, b, _alpha = parsed
    return (0.2126 * _linear_channel(r) + 0.7152 * _linear_channel(g)
            + 0.0722 * _linear_channel(b))


def wcag_contrast_ratio(foreground: str, background: str) -> float:
    """WCAG 2.x contrast ratio (1.0 .. 21.0) between two opaque colors."""
    lum_a = wcag_relative_luminance(foreground)
    lum_b = wcag_relative_luminance(background)
    high, low = max(lum_a, lum_b), min(lum_a, lum_b)
    return (high + 0.05) / (low + 0.05)


def caption_substrate_hex(background: str = CAPTION_BACKGROUND,
                          over: str = "#000000") -> str:
    """Worst-case opaque composite of the caption pill over a dark frame."""
    flattened = _flatten_color_to_hex(background, over)
    if flattened is None:
        raise ValueError("V2_COLOR_INVALID: caption substrate needs hex/rgb colors")
    return flattened


def _darken_until_contrast(color: str, background: str,
                           min_ratio: float) -> str | None:
    parsed = _parse_color(color)
    if parsed is None:
        return None
    r, g, b, _alpha = parsed
    for step in range(1, 21):
        factor = 1.0 - step * 0.05
        candidate = _hex_from_rgb((round(r * factor), round(g * factor),
                                   round(b * factor)))
        if wcag_contrast_ratio(candidate, background) >= min_ratio:
            return candidate
    return None


def _pick_contrast_color(candidates, background: str,
                         min_ratio: float = CAPTION_MIN_CONTRAST) -> str:
    """First candidate meeting ``min_ratio`` on ``background``, else darkened."""
    clean: list[str] = []
    for candidate in candidates:
        flat = _flatten_color_to_hex(candidate, background)
        if flat is not None:
            clean.append(flat)
    for candidate in clean:
        if wcag_contrast_ratio(candidate, background) >= min_ratio:
            return candidate
    for candidate in clean:
        adjusted = _darken_until_contrast(candidate, background, min_ratio)
        if adjusted is not None:
            return adjusted
    return "#000000"


def _lighten_until_contrast(color: str, background: str,
                            min_ratio: float) -> str | None:
    """Blend ``color`` toward white until it meets ``min_ratio`` on ``background``."""
    parsed = _parse_color(color)
    if parsed is None:
        return None
    r, g, b, _alpha = parsed
    for step in range(1, 21):
        t = step * 0.05
        candidate = _hex_from_rgb((
            round(r + (255 - r) * t),
            round(g + (255 - g) * t),
            round(b + (255 - b) * t),
        ))
        if wcag_contrast_ratio(candidate, background) >= min_ratio:
            return candidate
    return None


def _pick_contrast_color_for_bg(
        candidates, backgrounds: list[str],
        min_ratio: float = CAPTION_MIN_CONTRAST) -> str:
    """First candidate clearing ``min_ratio`` against EVERY worst-case background.

    Candidates are checked as given first. When none passes, each is lightened
    (dark backgrounds) or darkened (light backgrounds) toward the relevant
    extreme background until the worst-case contrast clears ``min_ratio``.
    Falls back to whichever of ``#FFFFFF`` / ``#000000`` has the higher
    worst-case contrast.
    """
    bgs = [bg for bg in (backgrounds or []) if _parse_color(bg) is not None]
    if not bgs:
        bgs = [PAGE_BG_DEFAULT]

    def worst(color: str) -> float:
        return min(wcag_contrast_ratio(color, bg) for bg in bgs)

    clean: list[str] = []
    for candidate in candidates:
        flat = _flatten_color_to_hex(candidate, bgs[0])
        if flat is not None and flat not in clean:
            clean.append(flat)
    for candidate in clean:
        if worst(candidate) >= min_ratio:
            return candidate
    ordered_bgs = sorted(bgs, key=wcag_relative_luminance)
    darkest, lightest = ordered_bgs[0], ordered_bgs[-1]
    mean_lum = sum(wcag_relative_luminance(bg) for bg in bgs) / len(bgs)
    for candidate in clean:
        if mean_lum < 0.5:
            # Dark stage: lighten against the lightest worst-case substrate.
            adjusted = _lighten_until_contrast(candidate, lightest, min_ratio)
        else:
            # Light stage: darken against the darkest worst-case substrate.
            adjusted = _darken_until_contrast(candidate, darkest, min_ratio)
        if adjusted is not None and worst(adjusted) >= min_ratio:
            return adjusted
    best = "#FFFFFF" if worst("#FFFFFF") >= worst("#000000") else "#000000"
    if worst(best) < min_ratio:
        raise ValueError(
            f"V2_CAPTION_CONTRAST_UNREACHABLE: cannot reach contrast "
            f"{min_ratio} across {bgs}")
    return best


def _dna_caption_style(account_dna: dict | None) -> dict:
    style = _dna_visual(account_dna).get("caption_style")
    return style if isinstance(style, dict) else {}


def resolve_caption_theme(account_dna: dict | None = None,
                          caption_track: dict | None = None) -> str:
    """Resolve the caption theme: track layout > account DNA > ``pill``.

    Any declared theme outside :data:`CAPTION_THEMES` fails closed with
    ``ValueError("V2_CAPTION_THEME_INVALID: ...")``.
    """
    raw = None
    if isinstance(caption_track, dict):
        layout = caption_track.get("layout")
        if isinstance(layout, dict):
            raw = layout.get("caption_theme")
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        raw = _dna_caption_style(account_dna).get("theme")
    if raw is None:
        return "pill"
    token = str(raw).strip().lower()
    if not token:
        return "pill"
    if token not in CAPTION_THEMES:
        raise ValueError(
            f"V2_CAPTION_THEME_INVALID: caption_theme {token!r} not in "
            f"{CAPTION_THEMES}")
    return token


def _css_font_family(font) -> str:
    """Sanitized CSS font-family from ``caption_style.font`` (or the stack)."""
    raw = str(font or "").strip()
    cleaned = "".join(ch for ch in raw
                      if ch.isalnum() or ch in " -_," or ord(ch) >= 0x2E80)
    parts = [part.strip() for part in " ".join(cleaned.split()).split(",")
             if part.strip()]
    families: list[str] = []
    for part in parts:
        part = part.strip("\"'").replace("\"", "").replace("'", "")
        if not part:
            continue
        if part.lower() in ("sans-serif", "serif", "monospace"):
            families.append(part.lower())
        else:
            families.append(f'"{part}"')
    if not families:
        return CAPTION_DEFAULT_FONT_STACK
    if not any(f in ("sans-serif", "serif", "monospace") for f in families):
        families.extend(['"Microsoft YaHei"', "sans-serif"])
    return ",".join(families)


def _positive_int(value, default: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return number if number > 0 else default


def _caption_units(text: str) -> list[str]:
    units: list[str] = []
    run: list[str] = []

    def _flush() -> None:
        if run:
            units.append("".join(run))
            run.clear()

    for ch in str(text or ""):
        if ch.isspace():
            _flush()
            units.append(" ")
        elif ord(ch) >= 0x2E80:
            _flush()
            units.append(ch)
        else:
            run.append(ch)
    _flush()
    return units


def _wrap_caption_lines(text: str, *, font_px: int, max_chars: int,
                        max_width_px: int) -> list[str]:
    """Display lines for a raw cue: ``max_chars`` AND pixel-width bounded."""
    raw = str(text or "").strip()
    if not raw:
        return [""]
    max_chars = max(1, int(max_chars))

    def fits(candidate: str) -> bool:
        return (len(candidate) <= max_chars
                and _tpl.measure_text_width_px(candidate, font_px) <= max_width_px)

    lines: list[str] = []
    current = ""
    for unit in _caption_units(raw):
        if unit == " ":
            if current and fits(current + " "):
                current += " "
            continue
        if fits(current + unit):
            current += unit
            continue
        if current.strip():
            lines.append(current.rstrip())
            current = ""
        if fits(unit):
            current = unit
            continue
        for ch in unit:
            if fits(current + ch):
                current += ch
            else:
                if current:
                    lines.append(current)
                current = ch
    if current.strip():
        lines.append(current.rstrip())
    return lines or [""]


def _fit_caption_font_px(base_font_px: int, texts,
                         max_text_width_px: int = CAPTION_MAX_TEXT_WIDTH_PX) -> int:
    """Shrink only when one glyph exceeds the width budget; never below 40px."""
    font_px = max(CAPTION_MIN_FONT_PX, int(base_font_px))
    chars = {ch for text in texts for ch in str(text or "") if not ch.isspace()}
    while font_px > CAPTION_MIN_FONT_PX:
        widest = max((_tpl.measure_text_width_px(ch, font_px) for ch in chars),
                     default=0)
        if widest <= max_text_width_px:
            break
        shrunk = int(font_px * max_text_width_px / max(1, widest))
        font_px = max(CAPTION_MIN_FONT_PX, min(font_px - 1, shrunk))
    return font_px


def _clamp_caption_bottom(bottom_px: int, box_height_px: float) -> int:
    """Keep the caption box inside the official safe band (y in [288, 1248])."""
    minimum = CAPTION_FRAME_HEIGHT_PX - CAPTION_SAFE_BOTTOM_PX
    maximum = CAPTION_FRAME_HEIGHT_PX - CAPTION_SAFE_TOP_PX - int(math.ceil(box_height_px))
    if maximum < minimum:
        maximum = minimum
    return max(minimum, min(int(bottom_px), maximum))


def _caption_lane_config(account_dna: dict | None, cues: list[dict],
                         base_font_px: int, *,
                         max_text_width_px: int = CAPTION_MAX_TEXT_WIDTH_PX,
                         caption_theme: str = "pill",
                         page_bg: str = PAGE_BG_DEFAULT) -> dict:
    caption_style = _dna_caption_style(account_dna)
    palette = _dna_palette(account_dna)
    theme = str(caption_theme or "pill").strip().lower() or "pill"
    if theme not in CAPTION_THEMES:
        raise ValueError(
            f"V2_CAPTION_THEME_INVALID: caption_theme {theme!r} not in "
            f"{CAPTION_THEMES}")
    page_bg_text = str(page_bg or PAGE_BG_DEFAULT).strip() or PAGE_BG_DEFAULT
    if _parse_color(page_bg_text) is None:
        page_bg_text = PAGE_BG_DEFAULT
    light_page = wcag_relative_luminance(page_bg_text) > 0.4

    if theme == "stroked-clean":
        background_css = "background:transparent;"
        if light_page:
            halo = "rgba(255,255,255,0.92)"
            extra_css = (
                "border-radius:0;text-shadow:"
                f"0 2px 6px {halo},0 0 2px {halo},"
                f"1px 1px 0 {halo},-1px -1px 0 {halo},"
                f"1px -1px 0 {halo},-1px 1px 0 {halo};")
        else:
            extra_css = (
                "border-radius:0;text-shadow:0 2px 6px rgba(11,15,20,0.95),"
                "0 0 2px rgba(11,15,20,0.95),1px 1px 0 #0B0F14,"
                "-1px -1px 0 #0B0F14,1px -1px 0 #0B0F14,-1px 1px 0 #0B0F14;")
        text_color = _pick_contrast_color_for_bg(
            [palette.get("ink"), caption_style.get("primary"),
             CAPTION_DEFAULT_TEXT_COLOR if light_page else "#FFFFFF"],
            [page_bg_text])
        highlight_color = _pick_contrast_color_for_bg(
            [palette.get("accent"), caption_style.get("highlight"),
             "#B45309" if light_page else "#FFD166"],
            [page_bg_text])
    elif theme == "chalkboard-minimal":
        background_css = f"background:{CAPTION_CHALKBOARD_BG};"
        extra_css = "border-radius:8px;border:1px solid rgba(255,255,255,0.12);"
        substrates = [
            caption_substrate_hex(CAPTION_CHALKBOARD_BG, over="#FFFFFF"),
            caption_substrate_hex(CAPTION_CHALKBOARD_BG, over="#000000"),
        ]
        text_color = _pick_contrast_color_for_bg(
            [caption_style.get("primary"), "#F8FAFC"], substrates)
        highlight_color = _pick_contrast_color_for_bg(
            [palette.get("accent"), caption_style.get("highlight"),
             "#38BDF8", "#FBBF24"], substrates)
    else:
        substrate = caption_substrate_hex()
        text_color = _pick_contrast_color(
            [palette.get("ink"), caption_style.get("primary"),
             CAPTION_DEFAULT_TEXT_COLOR], substrate)
        highlight_color = None
        for candidate in (palette.get("accent"), caption_style.get("highlight")):
            flat = _flatten_color_to_hex(candidate, substrate)
            if flat is not None and wcag_contrast_ratio(flat, substrate) >= CAPTION_MIN_CONTRAST:
                highlight_color = flat
                break
        if highlight_color is None:
            for candidate in (palette.get("accent"), caption_style.get("highlight")):
                if _parse_color(candidate) is None:
                    continue
                adjusted = _darken_until_contrast(candidate, substrate,
                                                  CAPTION_MIN_CONTRAST)
                if adjusted is not None:
                    highlight_color = adjusted
                    break
        if highlight_color is None:
            highlight_color = text_color
        background_css = f"background:{CAPTION_BACKGROUND};"
        extra_css = "border-radius:12px;"
    max_chars = _positive_int(caption_style.get("max_chars_per_line"),
                              CAPTION_DEFAULT_MAX_CHARS_PER_LINE)
    if max_text_width_px >= CAPTION_HORIZONTAL_MAX_TEXT_WIDTH_PX:
        max_chars = max(max_chars, 28)
    texts = [str(cue.get("text") or "") for cue in cues]
    font_px = _fit_caption_font_px(base_font_px, texts, max_text_width_px)
    wrapped: dict[str, list[str]] = {}
    max_lines = 0
    for cue in cues:
        lines = _wrap_caption_lines(str(cue.get("text") or ""), font_px=font_px,
                                    max_chars=max_chars,
                                    max_width_px=max_text_width_px)
        wrapped[str(cue.get("id"))] = lines
        max_lines = max(max_lines, len(lines))
    max_box_height = (max(1, max_lines) * font_px * CAPTION_LINE_HEIGHT
                      + 2 * CAPTION_PADDING_Y_PX)
    return {
        "text_color": text_color,
        "highlight_color": highlight_color,
        "background_css": background_css,
        "extra_css": extra_css,
        "caption_theme": theme,
        "font_family": _css_font_family(caption_style.get("font")),
        "max_chars_per_line": max_chars,
        "font_size_px": font_px,
        "wrapped": wrapped,
        "max_box_height_px": max_box_height,
    }


# ---------------------------------------------------------------------------
# scope_caption_track_to_scenes (#585 defect 1: no cross-scene caption bleed)
# ---------------------------------------------------------------------------

def _scene_time_bounds(scenes) -> list[tuple[float, float]]:
    bounds: list[tuple[float, float]] = []
    for scene in _normalize_scenes(scenes):
        if not isinstance(scene, dict):
            continue
        try:
            start = float(scene.get("start_s"))
            end = float(scene.get("end_s"))
        except (TypeError, ValueError):
            continue
        if end > start:
            bounds.append((start, end))
    bounds.sort()
    return bounds


def _scene_index_for_time(bounds: list[tuple[float, float]], t: float) -> int:
    """First scene whose ``[start, end)`` contains ``t``; gaps trail the preceding scene.

    Inside any scene, first-match preserves the historical behaviour for the
    tiny overlap tolerance accepted by ``_timing_values``. A gap (including the
    time after the last scene end) belongs to the last scene whose ``start <= t``
    rather than to the final scene, so a TTS pause between lines never pulls a
    caption token into an unrelated later scene. Before the first start -> 0.
    """
    for index, (start, end) in enumerate(bounds):
        if start <= t < end:
            return index
    if t < bounds[0][0]:
        return 0
    candidate = 0
    for index, (start, _end) in enumerate(bounds):
        if start <= t:
            candidate = index
        else:
            break
    return candidate


def _token_text_slices(text: str, tokens: list[dict],
                       token_scene: list[int]) -> list[tuple[int, str]] | None:
    """Slice ``text`` at ASR token boundaries, attributing chars to scenes."""
    char_scene: list[int] = []
    cursor = 0
    last_scene: int | None = None
    for token, scene_index in zip(tokens, token_scene):
        token_text = str(token.get("text") or "")
        if not token_text:
            continue
        pos = text.find(token_text, cursor)
        if pos < 0:
            return None
        if pos > cursor:
            gap_scene = scene_index if last_scene is None else last_scene
            char_scene.extend([gap_scene] * (pos - cursor))
        char_scene.extend([scene_index] * len(token_text))
        cursor = pos + len(token_text)
        last_scene = scene_index
    if cursor < len(text):
        if last_scene is None:
            return None
        char_scene.extend([last_scene] * (len(text) - cursor))
    if len(char_scene) != len(text):
        return None
    slices: list[tuple[int, str]] = []
    start_pos = 0
    for pos in range(1, len(text) + 1):
        if pos == len(text) or char_scene[pos] != char_scene[start_pos]:
            slices.append((char_scene[start_pos], text[start_pos:pos]))
            start_pos = pos
    return slices


def _proportional_text_slices(text: str, cue_start: float, cue_end: float,
                              bounds: list[tuple[float, float]],
                              overlapping: list[int]) -> list[tuple[int, str]]:
    """Time-proportional character split fallback; never loses characters."""
    length = len(text)
    total = cue_end - cue_start
    slices: list[tuple[int, str]] = []
    prev = 0
    for position, scene_index in enumerate(overlapping):
        if position == len(overlapping) - 1 or total <= 0:
            cut = length
        else:
            frac = max(0.0, min(
                1.0, (min(cue_end, bounds[scene_index][1]) - cue_start) / total))
            cut = int(round(frac * length))
        cut = max(prev, min(length, cut))
        if cut > prev:
            slices.append((scene_index, text[prev:cut]))
            prev = cut
    if prev < length and overlapping:
        scene_index = overlapping[-1]
        if slices and slices[-1][0] == scene_index:
            slices[-1] = (scene_index, slices[-1][1] + text[prev:])
        else:
            slices.append((scene_index, text[prev:]))
    return slices


def scope_caption_track_to_scenes(caption_track: dict, scenes) -> dict:
    """Re-scope caption cues so no cue crosses a scene boundary (pure).

    A cue that crosses a scene boundary is split along the boundary: the text
    is partitioned at ASR token boundaries (falling back to a time-proportional
    character split when token text cannot be aligned), so concatenating the
    output cues in order reproduces the input cue text exactly. Every output
    cue is clamped into one scene's ``[start_s, end_s]`` band (positive
    duration, never overlapping its neighbour), and the track is renumbered
    ``cue-001`` ... while preserving ``schema``/``clock``/``layout``/``render``.
    The input track is never mutated.
    """
    track = dict(caption_track or {})
    raw_cues = [dict(cue) for cue in (track.get("cues") or [])
                if isinstance(cue, dict)]
    bounds = _scene_time_bounds(scenes)
    if not bounds:
        cues = []
        ordered = sorted(raw_cues,
                         key=lambda c: (float(c.get("start") or 0.0),
                                        float(c.get("end") or 0.0)))
        for index, cue in enumerate(ordered, start=1):
            item = dict(cue)
            item["id"] = f"cue-{index:03d}"
            cues.append(item)
        out = dict(track)
        out["cues"] = cues
        out["cue_count"] = len(cues)
        return out

    pieces_by_scene: dict[int, list[dict]] = {i: [] for i in range(len(bounds))}
    for cue in raw_cues:
        try:
            cue_start = float(cue.get("start"))
            cue_end = float(cue.get("end"))
        except (TypeError, ValueError):
            continue
        text = str(cue.get("text") or "")
        tokens = [t for t in (cue.get("tokens") or []) if isinstance(t, dict)]
        overlapping = [i for i, (s, e) in enumerate(bounds)
                       if min(cue_end, e) > max(cue_start, s)]
        if not overlapping:
            overlapping = [_scene_index_for_time(
                bounds, (cue_start + cue_end) / 2.0)]
        token_scene: list[int] = []
        for token in tokens:
            try:
                frm = float(token.get("from"))
                to = float(token.get("to"))
            except (TypeError, ValueError):
                frm = to = (cue_start + cue_end) / 2.0
            token_scene.append(_scene_index_for_time(bounds, (frm + to) / 2.0))
        slices = None
        if (text and tokens and len(token_scene) == len(tokens)
                and all(b >= a for a, b in zip(token_scene, token_scene[1:]))):
            slices = _token_text_slices(text, tokens, token_scene)
        if slices is None or "".join(t for _, t in slices) != text:
            slices = _proportional_text_slices(
                text, cue_start, cue_end, bounds, overlapping)
        order: list[int] = []
        texts: dict[int, list[str]] = {}
        for scene_index, piece_text in slices:
            if scene_index not in texts:
                order.append(scene_index)
                texts[scene_index] = []
            texts[scene_index].append(piece_text)
        for scene_index in order:
            s_lo, s_hi = bounds[scene_index]
            pieces_by_scene[scene_index].append({
                "start": max(cue_start, s_lo),
                "end": min(cue_end, s_hi),
                "text": "".join(texts[scene_index]),
                "tokens": [dict(tok) for tok, si in zip(tokens, token_scene)
                           if si == scene_index],
            })

    staged: list[dict] = []
    for scene_index, (s_lo, s_hi) in enumerate(bounds):
        scene_start_ms = int(round(s_lo * 1000.0))
        scene_end_ms = int(round(s_hi * 1000.0))
        if scene_end_ms <= scene_start_ms:
            scene_end_ms = scene_start_ms + 1
        rows = sorted(pieces_by_scene[scene_index],
                      key=lambda p: (float(p["start"]), float(p["end"])))
        running = scene_start_ms
        accepted: list[dict] = []
        for piece in rows:
            a = max(int(round(piece["start"] * 1000.0)), running, scene_start_ms)
            b = min(int(round(piece["end"] * 1000.0)), scene_end_ms)
            if b <= a:
                if a < scene_end_ms:
                    b = min(scene_end_ms, a + 50)
                elif accepted:
                    # No room left in this scene: fold into the previous cue.
                    accepted[-1]["text"] += piece["text"]
                    accepted[-1]["tokens"].extend(piece["tokens"])
                    continue
                else:
                    a = scene_start_ms
                    b = min(scene_end_ms,
                            max(int(round(piece["end"] * 1000.0)),
                                scene_start_ms + 50))
                    if b <= a:
                        b = scene_end_ms
            accepted.append({
                "start": a,
                "end": b,
                "text": piece["text"],
                "tokens": list(piece["tokens"]),
            })
            running = b
        staged.extend(accepted)

    staged.sort(key=lambda p: (p["start"], p["end"]))
    cues: list[dict] = []
    for index, piece in enumerate(staged, start=1):
        cues.append({
            "id": f"cue-{index:03d}",
            "start": round(piece["start"] / 1000.0, 3),
            "end": round(piece["end"] / 1000.0, 3),
            "text": piece["text"],
            "tokens": piece["tokens"],
        })
    out = dict(track)
    out["cues"] = cues
    out["cue_count"] = len(cues)
    return out


class V2PlanError(ValueError):
    """Fail-closed scene-plan error carrying a machine-readable ``code``."""

    def __init__(self, code: str, detail: str = "") -> None:
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}" if detail else code)


#: Known ``visual_type`` spellings/aliases -> canonical scene kind.
VISUAL_TYPE_ALIASES = {
    "media": "media",
    "title_card": "title_card",
    "title": "title_card",
    "card": "title_card",
    "annotation": "annotation",
    "formula_reveal": "formula_reveal",
    "formula": "formula_reveal",
    "math": "formula_reveal",
    "derivation": "derivation",
    "derive": "derivation",
    "custom_scene": "custom_scene",
    "custom": "custom_scene",
}
#: Card visual -> (source kind, type-inferred evidence need).
_CARD_PROVENANCE = {
    "title_card": ("title_card", "none"),
    "annotation": ("title_card", "explanation"),
    "formula_reveal": ("vector_animation", "explanation"),
    "derivation": ("vector_animation", "explanation"),
    "custom_scene": ("custom_scene", "explanation"),
}
CARD_VISUALS = tuple(_CARD_PROVENANCE)
EVIDENCE_NEEDS = ("direct_observation", "explanation", "none")

#: Allowed composition canvases: vertical 9:16 (default) and horizontal 16:9.
SUPPORTED_CANVASES: tuple[tuple[int, int], ...] = ((1080, 1920), (1920, 1080))
_CANVAS_ALIASES = {
    "16:9": (1920, 1080),
    "1920x1080": (1920, 1080),
    "horizontal": (1920, 1080),
    "9:16": (1080, 1920),
    "1080x1920": (1080, 1920),
    "vertical": (1080, 1920),
}


def _canvas_meta(width: int, height: int) -> dict:
    """Plan metadata for a validated ``(width, height)`` canvas."""
    return {
        "width": int(width),
        "height": int(height),
        "orientation": "horizontal" if width > height else "vertical",
    }


def _strict_int(value) -> int | None:
    """Return ``value`` only when it is an exact integer (never bool/float)."""
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _parse_canvas(value) -> tuple[int, int] | None:
    """Normalise a canvas declaration to one of ``SUPPORTED_CANVASES``."""
    if isinstance(value, str):
        return _CANVAS_ALIASES.get(value.strip().lower())
    if isinstance(value, (list, tuple)) and len(value) == 2:
        w, h = _strict_int(value[0]), _strict_int(value[1])
        if w is None or h is None:
            return None
        pair = (w, h)
        return pair if pair in SUPPORTED_CANVASES else None
    if isinstance(value, dict):
        if value.get("width") is not None or value.get("height") is not None:
            w = _strict_int(value.get("width"))
            h = _strict_int(value.get("height"))
            if w is None or h is None:
                return None
            pair = (w, h)
            return pair if pair in SUPPORTED_CANVASES else None
        orientation = str(value.get("orientation") or "").strip().lower()
        return _CANVAS_ALIASES.get(orientation)
    return None


def resolve_canvas(account_dna: dict | None = None,
                   script_doc: dict | None = None) -> tuple[int, int]:
    """Resolve the composition canvas: script > account DNA > ``1080x1920``.

    A truthy ``script_doc["canvas"]`` wins, then a truthy
    ``account_dna["render"]["canvas"]``, else the vertical default. Any value
    that is not one of :data:`SUPPORTED_CANVASES` fails closed with
    ``V2_CANVAS_INVALID``.
    """
    raw = None
    if isinstance(script_doc, dict) and script_doc.get("canvas"):
        raw = script_doc.get("canvas")
    elif isinstance(account_dna, dict):
        render = account_dna.get("render")
        if isinstance(render, dict) and render.get("canvas"):
            raw = render.get("canvas")
    if not raw:
        return SUPPORTED_CANVASES[0]
    canvas = _parse_canvas(raw)
    if canvas is None:
        raise V2PlanError(
            "V2_CANVAS_INVALID",
            f"unsupported canvas {raw!r}; expected 1080x1920 or 1920x1080")
    return canvas


# ---------------------------------------------------------------------------
# Declarative virtual camera on media scenes (T2 / #598)
# ---------------------------------------------------------------------------

_VIRTUAL_CAMERA_DEFAULT_EASE = "power2.inOut"
_VIRTUAL_CAMERA_EASE_RE = re.compile(
    r"^(?:none|linear|"
    r"(?:power[0-4]|quad|cubic|quart|quint|strong|sine|expo|circ|back)"
    r"\.(?:in|out|inOut))$")


def _vc_finite_number(value, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise V2PlanError(
            "V2_VIRTUAL_CAMERA_INVALID",
            f"{label} must be a finite number, got {value!r}")
    number = float(value)
    if not math.isfinite(number):
        raise V2PlanError(
            "V2_VIRTUAL_CAMERA_INVALID", f"{label} must be finite")
    return number


def _vc_clean_number(value) -> int | float:
    number = float(value)
    if number.is_integer():
        return int(number)
    return round(number, 3)


def _vc_num(value) -> str:
    number = float(value)
    if number.is_integer():
        return str(int(number))
    return repr(round(number, 3))


def _vc_zoom_value(value, label: str):
    if value is None:
        return None
    zoom = _vc_finite_number(value, label)
    if zoom < VIRTUAL_CAMERA_MIN_ZOOM or zoom > VIRTUAL_CAMERA_MAX_ZOOM:
        raise V2PlanError(
            "V2_VIRTUAL_CAMERA_INVALID",
            f"{label} {zoom} outside "
            f"[{VIRTUAL_CAMERA_MIN_ZOOM}, {VIRTUAL_CAMERA_MAX_ZOOM}]")
    return _vc_clean_number(zoom)


def _vc_pan_value(value, label: str) -> dict:
    if isinstance(value, dict):
        if "x" not in value or "y" not in value:
            raise V2PlanError(
                "V2_VIRTUAL_CAMERA_INVALID",
                f"{label} must declare x and y")
        x = _vc_finite_number(value.get("x"), f"{label}.x")
        y = _vc_finite_number(value.get("y"), f"{label}.y")
    elif isinstance(value, (list, tuple)) and len(value) == 2:
        x = _vc_finite_number(value[0], f"{label}[0]")
        y = _vc_finite_number(value[1], f"{label}[1]")
    else:
        raise V2PlanError(
            "V2_VIRTUAL_CAMERA_INVALID",
            f"{label} must be {{x, y}} or [x, y]")
    return {"x": _vc_clean_number(x), "y": _vc_clean_number(y)}


def _vc_origin_value(value, label: str) -> list:
    if value is None:
        return [50, 50]
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise V2PlanError(
            "V2_VIRTUAL_CAMERA_INVALID",
            f"{label} must be [x_pct, y_pct]")
    x = _vc_finite_number(value[0], f"{label}[0]")
    y = _vc_finite_number(value[1], f"{label}[1]")
    if not (0.0 <= x <= 100.0 and 0.0 <= y <= 100.0):
        raise V2PlanError(
            "V2_VIRTUAL_CAMERA_INVALID",
            f"{label} must stay within [0, 100] percent")
    return [_vc_clean_number(x), _vc_clean_number(y)]


def _vc_ease_value(value, label: str) -> str:
    if value is None:
        return _VIRTUAL_CAMERA_DEFAULT_EASE
    if not isinstance(value, str):
        raise V2PlanError(
            "V2_VIRTUAL_CAMERA_INVALID",
            f"{label} must be a GSAP ease token string")
    token = value.strip()
    if not token or not _VIRTUAL_CAMERA_EASE_RE.match(token):
        raise V2PlanError(
            "V2_VIRTUAL_CAMERA_INVALID",
            f"{label} {value!r} is not a safe GSAP ease token")
    return token


def _vc_focus_boxes(raw, label: str, scene_duration_s: float) -> list[dict]:
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple)):
        raise V2PlanError(
            "V2_VIRTUAL_CAMERA_INVALID", f"{label} must be a list")
    boxes: list[dict] = []
    for index, item in enumerate(raw):
        item_label = f"{label}[{index}]"
        if not isinstance(item, dict):
            raise V2PlanError(
                "V2_VIRTUAL_CAMERA_INVALID",
                f"{item_label} must be an object")
        values: dict[str, float] = {}
        for key in ("x", "y", "width", "height"):
            if key not in item:
                raise V2PlanError(
                    "V2_VIRTUAL_CAMERA_INVALID",
                    f"{item_label} must declare {key}")
            values[key] = _vc_finite_number(
                item.get(key), f"{item_label}.{key}")
        if (values["x"] < 0 or values["y"] < 0
                or values["width"] <= 0 or values["height"] <= 0):
            raise V2PlanError(
                "V2_VIRTUAL_CAMERA_INVALID",
                f"{item_label} has a negative origin or non-positive size")
        if (values["x"] + values["width"] > 100
                or values["y"] + values["height"] > 100):
            raise V2PlanError(
                "V2_VIRTUAL_CAMERA_INVALID",
                f"{item_label} overflows the 100% stage")
        color_raw = item.get("color")
        if color_raw is None or (isinstance(color_raw, str) and not color_raw.strip()):
            color_raw = "#FF5A36"
        parsed_color = _parse_color(color_raw)
        if parsed_color is None:
            raise V2PlanError(
                "V2_VIRTUAL_CAMERA_INVALID",
                f"{item_label} color {color_raw!r} is not a valid color")
        color = _hex_from_rgb(parsed_color[:3])
        at_raw = item.get("at_s", 0.0)
        at_s = _vc_finite_number(
            0.0 if at_raw is None else at_raw, f"{item_label}.at_s")
        if at_s < 0 or at_s >= scene_duration_s:
            raise V2PlanError(
                "V2_VIRTUAL_CAMERA_INVALID",
                f"{item_label}.at_s must be in [0, {scene_duration_s})")
        duration_raw = item.get("duration_s")
        remaining = scene_duration_s - at_s
        if duration_raw is None:
            duration_s = remaining
        else:
            duration_s = _vc_finite_number(
                duration_raw, f"{item_label}.duration_s")
            if duration_s <= 0:
                raise V2PlanError(
                    "V2_VIRTUAL_CAMERA_INVALID",
                    f"{item_label}.duration_s must be positive")
            duration_s = min(duration_s, remaining)
        boxes.append({
            "x": _vc_clean_number(values["x"]),
            "y": _vc_clean_number(values["y"]),
            "width": _vc_clean_number(values["width"]),
            "height": _vc_clean_number(values["height"]),
            "color": color,
            "label": str(item.get("label") or ""),
            "at_s": _vc_clean_number(at_s),
            "duration_s": _vc_clean_number(duration_s),
        })
    return boxes


def _vc_step(
    item, index: int, *, scene_duration_s: float,
    default_origin: list, default_ease: str,
) -> dict:
    label = f"virtual_camera.steps[{index}]"
    if not isinstance(item, dict):
        raise V2PlanError(
            "V2_VIRTUAL_CAMERA_INVALID", f"{label} must be an object")
    at_raw = item.get("at_s", 0.0)
    at_s = _vc_finite_number(
        0.0 if at_raw is None else at_raw, f"{label}.at_s")
    if at_s < 0:
        raise V2PlanError(
            "V2_VIRTUAL_CAMERA_INVALID",
            f"{label}.at_s must not be negative")
    duration_raw = item.get("duration_s", scene_duration_s)
    if duration_raw is None:
        duration_raw = scene_duration_s
    duration_s = _vc_finite_number(duration_raw, f"{label}.duration_s")
    if duration_s <= 0:
        raise V2PlanError(
            "V2_VIRTUAL_CAMERA_INVALID",
            f"{label}.duration_s must be positive")
    origin_raw = item.get("origin")
    origin = (default_origin if origin_raw is None
              else _vc_origin_value(origin_raw, f"{label}.origin"))
    ease_raw = item.get("ease")
    ease = (default_ease if ease_raw is None
            else _vc_ease_value(ease_raw, f"{label}.ease"))
    pan_raw = item.get("pan_to")
    pan = None if pan_raw is None else _vc_pan_value(pan_raw, f"{label}.pan_to")
    return {
        "at_s": _vc_clean_number(at_s),
        "duration_s": _vc_clean_number(duration_s),
        "zoom_to": _vc_zoom_value(item.get("zoom_to"), f"{label}.zoom_to"),
        "pan_to": pan,
        "origin": list(origin),
        "ease": ease,
    }


def _parse_virtual_camera(raw, *, visual_type: str,
                          assets_by_id: dict | None,
                          scene_duration_s: float) -> tuple[dict, dict | None]:
    """Validate/normalise a declarative ``virtual_camera`` spec (fail closed).

    Only ``media`` scenes may carry one. Shorthand top-level ``zoom_to`` /
    ``pan_to`` / ``origin`` / ``ease`` is normalised into a single step that
    covers the whole scene; explicit ``steps`` are validated individually.
    Returns ``(normalised_spec, dual_asset_or_None)``.
    """
    if visual_type != "media":
        raise V2PlanError(
            "V2_VIRTUAL_CAMERA_INVALID",
            f"virtual_camera is only allowed on media scenes, not "
            f"{visual_type!r}")
    if not isinstance(raw, dict):
        raise V2PlanError(
            "V2_VIRTUAL_CAMERA_INVALID", "virtual_camera must be an object")
    duration_s = _vc_finite_number(scene_duration_s, "scene_duration_s")
    if duration_s <= 0:
        raise V2PlanError(
            "V2_VIRTUAL_CAMERA_INVALID",
            "scene_duration_s must be positive for virtual_camera")

    stage_style_raw = raw.get("stage_style", "dark-3d")
    if stage_style_raw is None:
        stage_style_raw = "dark-3d"
    if not isinstance(stage_style_raw, str):
        raise V2PlanError(
            "V2_VIRTUAL_CAMERA_INVALID",
            f"stage_style {stage_style_raw!r} must be a string")
    stage_style = stage_style_raw.strip().lower()
    if stage_style not in VIRTUAL_CAMERA_STAGE_STYLES:
        raise V2PlanError(
            "V2_VIRTUAL_CAMERA_INVALID",
            f"stage_style {stage_style!r} not in "
            f"{VIRTUAL_CAMERA_STAGE_STYLES}")

    top_origin = (_vc_origin_value(raw.get("origin"), "virtual_camera.origin")
                  if raw.get("origin") is not None else [50, 50])
    top_ease = (_vc_ease_value(raw.get("ease"), "virtual_camera.ease")
                if raw.get("ease") is not None
                else _VIRTUAL_CAMERA_DEFAULT_EASE)
    top_zoom = _vc_zoom_value(raw.get("zoom_to"), "virtual_camera.zoom_to")
    top_pan = (_vc_pan_value(raw.get("pan_to"), "virtual_camera.pan_to")
               if raw.get("pan_to") is not None else None)

    raw_steps = raw.get("steps")
    steps: list[dict] = []
    if raw_steps is not None:
        if not isinstance(raw_steps, (list, tuple)):
            raise V2PlanError(
                "V2_VIRTUAL_CAMERA_INVALID",
                "virtual_camera.steps must be a list")
        for index, item in enumerate(raw_steps):
            steps.append(_vc_step(
                item, index, scene_duration_s=duration_s,
                default_origin=top_origin, default_ease=top_ease))
    if not steps and (top_zoom is not None or top_pan is not None):
        steps = [{
            "at_s": 0,
            "duration_s": _vc_clean_number(duration_s),
            "zoom_to": top_zoom,
            "pan_to": top_pan,
            "origin": list(top_origin),
            "ease": top_ease,
        }]

    focus_boxes = _vc_focus_boxes(
        raw.get("focus_boxes"), "virtual_camera.focus_boxes", duration_s)

    dual_asset = None
    dual_raw = raw.get("dual_asset_id")
    dual_id = ""
    if dual_raw is not None:
        if not isinstance(dual_raw, str):
            raise V2PlanError(
                "V2_VIRTUAL_CAMERA_INVALID",
                "dual_asset_id must be a string")
        dual_id = dual_raw.strip()
    if dual_id:
        entry = (assets_by_id or {}).get(dual_id)
        if not isinstance(entry, dict) or entry.get("kind") not in ("image", "video"):
            raise V2PlanError(
                "V2_ASSET_MISSING",
                f"virtual_camera dual_asset_id {dual_id!r} is not a "
                "video/image asset in assets_by_id")
        dual_asset = {"id": dual_id, **dict(entry)}

    normalized = {
        "stage_style": stage_style,
        "steps": steps,
        "focus_boxes": focus_boxes,
        "origin": list(top_origin),
        "ease": top_ease,
    }
    if dual_id:
        normalized["dual_asset_id"] = dual_id
    return normalized, dual_asset

#: Non-real declarations; kept explicit alongside the measured ``REAL_SOURCE_KINDS``.
_GENERATED_SOURCE_KINDS = frozenset({
    "generated", "generated_image", "generated_video", "ai_generated",
})
_NON_REAL_DECLARED_KINDS = NON_REAL_SOURCE_KINDS | _GENERATED_SOURCE_KINDS


def _asset_provenance(asset: dict | None) -> dict:
    """Deterministic provenance of one asset entry (never timing-dependent).

    ``type``, ``source_type`` and the ``generated`` flag are normalised and
    judged independently (never a ``source_type or type`` short-circuit). A
    ``generated=True`` flag, a generated/non-real declaration, or a
    real-vs-generated contradiction between ``type`` and ``source_type`` all
    yield ``generated=True`` and ``source_type="generated"``. A capture
    spelling is emitted only when the normalised declaration is itself a
    member of ``real_source_duration.REAL_SOURCE_KINDS`` and the asset is not
    generated, so a plan can never call real what the measurement says is not.
    """
    asset = asset if isinstance(asset, dict) else {}
    declared_type = normalise_source_kind(asset.get("type"))
    declared_source = normalise_source_kind(asset.get("source_type"))
    asset_kind = normalise_source_kind(asset.get("kind"))
    type_real = declared_type in REAL_SOURCE_KINDS
    source_real = declared_source in REAL_SOURCE_KINDS
    type_non_real = declared_type in _NON_REAL_DECLARED_KINDS
    source_non_real = declared_source in _NON_REAL_DECLARED_KINDS
    conflict = (type_real and source_non_real) or (source_real and type_non_real)
    generated = bool(
        asset.get("generated") is True
        or type_non_real
        or source_non_real
        or conflict
    )
    if generated:
        source_type, capture = "generated", False
    else:
        source_type = (declared_source or declared_type or asset_kind
                       or "unclassified")
        capture = source_type in REAL_SOURCE_KINDS
    permission = str(asset.get("permission") or "").strip().upper()
    rights_refused = bool(permission) and permission not in USABLE_PERMISSIONS
    provenance_real = bool(capture and not generated and not rights_refused)
    evidence_capable = bool(
        provenance_real and asset.get("evidence_capable") is not False)
    return {
        "source_type": source_type,
        "generated": bool(generated),
        "evidence_capable": evidence_capable,
        "provenance_real": provenance_real,
        "rights_refused": rights_refused,
    }


def _card_provenance(visual: str) -> dict:
    source_kind = _CARD_PROVENANCE.get(visual, ("title_card", "none"))[0]
    return {
        "source_type": source_kind,
        "generated": True,
        "evidence_capable": False,
        "provenance_real": False,
        "rights_refused": False,
    }



def _run() -> Callable[..., Any]:
    """Repository subprocess layer (never bare ``subprocess``)."""
    if str(_SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(_SCRIPTS_DIR))
    from process_utils import hidden_run  # noqa: E402  (scripts/ import pattern)

    return hidden_run


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------

def _esc(value) -> str:
    import html as _html
    return _html.escape(str(value if value is not None else ""), quote=True)


def _n(value: float) -> str:
    return repr(round(float(value), 3))


def _sha256_file(path: Path) -> str:
    return sha256_file(Path(path))


def _atomic_json(path: Path, payload: dict) -> None:
    atomic_write_json(path, payload)


def _rel(path: Path, root: Path) -> str:
    return rel_path(path, root)


# ---------------------------------------------------------------------------
# ffprobe / ffmpeg facts
# ---------------------------------------------------------------------------

def _ffprobe_json(path: Path) -> dict:
    from contentops.media.transport import ffprobe_json
    return ffprobe_json(Path(path))


def _probe_duration(path: Path) -> float:
    data = _ffprobe_json(path)
    duration = float((data.get("format") or {}).get("duration") or 0.0)
    if duration <= 0:
        raise RuntimeError(f"V2_NARRATION_DURATION_UNKNOWN: {Path(path).name}")
    return round(duration, 3)


def _probe_media_facts(path: Path) -> dict:
    data = _ffprobe_json(path)
    streams = data.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    if video is None:
        raise RuntimeError(f"V2_VIDEO_STREAM_MISSING: {Path(path).name}")
    rate = str(video.get("avg_frame_rate") or "0/1")
    try:
        num, den = rate.split("/")
        fps = float(num) / float(den) if float(den) else 0.0
    except ValueError:
        fps = 0.0
    duration = float((data.get("format") or {}).get("duration") or 0.0)
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    return {
        "width": int(video.get("width") or 0),
        "height": int(video.get("height") or 0),
        "duration_s": round(duration, 3),
        "fps": round(fps, 3),
        "codec": str(video.get("codec_name") or ""),
        "pix_fmt": str(video.get("pix_fmt") or ""),
        "color_space": str(video.get("color_space") or ""),
        "color_primaries": str(video.get("color_primaries") or ""),
        "color_transfer": str(video.get("color_transfer") or ""),
        "has_audio": audio_stream is not None,
        "audio_codec": str(audio_stream.get("codec_name") or "") if audio_stream else "",
        "audio_sample_rate": int(audio_stream.get("sample_rate") or 0) if audio_stream else 0,
    }


def _decode_check_ok(path: Path) -> bool:
    ffmpeg = shutil.which("ffmpeg") or "ffmpeg"
    result = _run()([
        ffmpeg, "-v", "error", "-nostdin", "-i", str(path), "-f", "null", "-",
    ], timeout=600)
    return result.returncode == 0


# ---------------------------------------------------------------------------
# Transcription word normalization (injected ASR test seam only)
# ---------------------------------------------------------------------------

def _norm_segments(raw: list) -> list[dict]:
    """Normalize provider segment dicts to ``{start, end, text}`` seconds."""
    out = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        text = item.get("text") or item.get("word") or ""
        try:
            start = float(item.get("start"))
            end = float(item.get("end"))
        except (TypeError, ValueError):
            continue
        if not str(text).strip():
            continue
        out.append({"start": start, "end": end, "text": str(text)})
    return out


# ---------------------------------------------------------------------------
# plan_scenes (pure)
# ---------------------------------------------------------------------------

def _slot_values(line_slots_s) -> list[float]:
    slots = [float(s) for s in (line_slots_s or [])]
    return slots


def _str_terms(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, (list, tuple, set)):
        return [str(t) for t in value if str(t).strip()]
    return []


def _scene_id(line: dict, index: int) -> str:
    raw = str(line.get("id") or f"sc{index + 1:03d}")
    cleaned = "".join(ch if (ch.isalnum() or ch in "-_") else "_" for ch in raw)
    if not cleaned or cleaned[0].isdigit():
        cleaned = f"sc{index + 1:03d}-{cleaned}"
    return cleaned


def _asset_kind(path_str: str) -> str:
    suffix = Path(str(path_str)).suffix.lower()
    if suffix in VIDEO_EXTS:
        return "video"
    if suffix in IMAGE_EXTS:
        return "image"
    return ""


def _timing_values(line_timings_s, line_count: int,
                   total: float) -> list[tuple[float, float]]:
    """Validate exact per-line ``{start_s, end_s}`` timings for plan_scenes."""
    entries = list(line_timings_s or [])
    if len(entries) != line_count:
        raise ValueError(
            f"V2_LINE_TIMINGS_LENGTH_MISMATCH: {len(entries)} timings for "
            f"{line_count} lines")
    out: list[tuple[float, float]] = []
    prev_end: float | None = None
    for index, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            raise ValueError(
                "V2_LINE_TIMINGS_INVALID: each timing must be an object")
        raw_start = entry.get("start_s")
        raw_end = entry.get("end_s")
        try:
            start = float(raw_start)
            end = float(raw_end)
        except (TypeError, ValueError):
            raise ValueError(
                "V2_LINE_TIMINGS_INVALID: start_s/end_s must be numbers") from None
        if start < 0 or not end > start:
            raise ValueError(
                f"V2_LINE_TIMINGS_INVALID: line {index} has start_s={start} "
                f"end_s={end}")
        if prev_end is not None and start < prev_end - 1e-6:
            raise ValueError(
                f"V2_LINE_TIMINGS_NOT_MONOTONIC: line {index} starts at "
                f"{start} before previous end {prev_end}")
        if end - start <= MIN_SLOT_S:
            raise ValueError(
                f"V2_SLOT_TOO_SHORT: every slot must be > {MIN_SLOT_S}s, "
                f"got {round(end - start, 3)}")
        rounded = (round(start, 3), round(end, 3))
        if not rounded[1] > rounded[0]:
            raise ValueError(
                f"V2_LINE_TIMINGS_INVALID: line {index} is empty after rounding")
        out.append(rounded)
        prev_end = end
    if abs(total - out[-1][1]) > DURATION_TOLERANCE_S:
        raise ValueError(
            f"V2_LINE_TIMINGS_TOTAL_MISMATCH: last line ends at {out[-1][1]}s "
            f"vs total_duration_s={total} (tolerance {DURATION_TOLERANCE_S}s)")
    return out


# ---------------------------------------------------------------------------
# scene-local SFX cues (T3 / #599)
# ---------------------------------------------------------------------------

def _sfx_number(value, *, label: str) -> float:
    """Validate a finite non-bool numeric SFX option (fail-closed)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise V2PlanError(
            "V2_SFX_INVALID", f"{label} must be a finite number, got {value!r}")
    number = float(value)
    if not math.isfinite(number):
        raise V2PlanError(
            "V2_SFX_INVALID", f"{label} must be finite, got {value!r}")
    return number


def _sfx_path_escapes(raw: str) -> bool:
    """True when ``raw`` is absolute or traverses above the project root."""
    if raw.startswith("/") or raw.startswith("\\"):
        return True
    if len(raw) >= 2 and raw[1] == ":" and raw[0].isalpha():
        return True
    if Path(raw).is_absolute():
        return True
    parts = [p for p in raw.replace("\\", "/").split("/") if p not in ("", ".")]
    return ".." in parts


def _parse_sfx_cues(raw, *, scene_duration_s: float) -> list[dict]:
    """Normalize one narration line's ``sfx`` declaration into cue dicts.

    Accepts ``None`` (no cues), a catalog name, a cue object, or a list/tuple
    of names and objects. Each cue names either a catalog ``name`` or a
    project-relative ``path``, places it at ``at_s`` (default ``0.0``, must
    satisfy ``0.0 <= at_s < scene_duration_s``) and plays it at ``volume``
    (default ``SFX_DEFAULT_VOLUME``, must satisfy ``0.0 < volume <= 1.0``).

    Fail-closed codes: ``V2_SFX_PATH_ESCAPE`` (absolute or ``..`` paths),
    ``V2_SFX_MISSING`` (name not in the local deterministic catalog) and
    ``V2_SFX_INVALID`` (shape, ``at_s`` or ``volume``).
    """
    if raw is None:
        return []
    if isinstance(raw, str):
        entries: list = [raw]
    elif isinstance(raw, dict):
        entries = [raw]
    elif isinstance(raw, (list, tuple)):
        entries = list(raw)
    else:
        raise V2PlanError(
            "V2_SFX_INVALID",
            "sfx must be a name, an object or a list of cues, got "
            f"{type(raw).__name__}")

    duration = float(scene_duration_s)
    cues: list[dict] = []
    for index, entry in enumerate(entries, start=1):
        if isinstance(entry, str):
            entry = {"name": entry}
        elif not isinstance(entry, dict):
            raise V2PlanError(
                "V2_SFX_INVALID",
                f"sfx cue {index} must be a name or an object, got "
                f"{type(entry).__name__}")
        cue: dict = {}
        raw_path = entry.get("path")
        if raw_path is not None and str(raw_path).strip():
            if not isinstance(raw_path, str):
                raise V2PlanError(
                    "V2_SFX_INVALID", f"sfx cue {index} path must be a string")
            path_value = raw_path.strip()
            if _sfx_path_escapes(path_value):
                raise V2PlanError(
                    "V2_SFX_PATH_ESCAPE",
                    f"sfx cue {index} path {path_value!r} escapes the project "
                    "root")
            cue["path"] = path_value
        else:
            raw_name = entry.get("name")
            if raw_name is None:
                raw_name = ""
            if not isinstance(raw_name, str):
                raise V2PlanError(
                    "V2_SFX_INVALID", f"sfx cue {index} name must be a string")
            name = raw_name.strip().lower()
            if name not in _sfx.SFX_CATALOG_NAMES:
                raise V2PlanError(
                    "V2_SFX_MISSING", f"unknown sfx cue {name!r}")
            cue["name"] = name
        raw_at = entry.get("at_s")
        at_s = _sfx_number(
            0.0 if raw_at is None else raw_at, label=f"sfx cue {index} at_s")
        if at_s < 0.0 or not at_s < duration:
            raise V2PlanError(
                "V2_SFX_INVALID",
                f"sfx cue {index} at_s={at_s} must lie within "
                f"0.0..{duration}s of its scene")
        raw_volume = entry.get("volume")
        volume = _sfx_number(
            _sfx.SFX_DEFAULT_VOLUME if raw_volume is None else raw_volume,
            label=f"sfx cue {index} volume")
        if not (0.0 < volume <= 1.0):
            raise V2PlanError(
                "V2_SFX_INVALID",
                f"sfx cue {index} volume={volume} must lie within (0.0, 1.0]")
        cue["at_s"] = at_s
        cue["volume"] = volume
        cues.append(cue)
    return cues


def _sfx_plan_error(exc: Exception) -> V2PlanError:
    """Translate an :mod:`sfx_pack` ``ValueError`` into a coded plan error."""
    message = str(exc)
    code = message.split(":", 1)[0].strip() if ":" in message else ""
    if code not in ("V2_SFX_PATH_ESCAPE", "V2_SFX_MISSING", "V2_SFX_INVALID"):
        code = "V2_SFX_INVALID"
    return V2PlanError(code, message)


def plan_scenes(
    script_lines: list[dict],
    *,
    line_slots_s: list[float] | None = None,
    assets_by_id: dict[str, dict],
    total_duration_s: float,
    transition_style: str = "alternate",
    caption_track: dict | None = None,
    line_timings_s: list | None = None,
    account_dna: dict | None = None,
    strict_assets: bool = True,
    canvas: tuple[int, int] | dict | str | None = None,
) -> dict:
    """Lay narration lines onto a scene timeline (pure function).

    With ``line_timings_s`` (exact measured per-line ``start_s``/``end_s`` from
    :mod:`contentops.media.v2_audio_pipeline`) every scene takes those exact
    bounds instead of proportional slots and records
    ``timing_source="line-duration"``; the last line must end within
    ``DURATION_TOLERANCE_S`` of ``total_duration_s``. Without it, slots are
    length-proportional and the last scene's ``end_s`` is forced to exactly
    ``total_duration_s``. Scene kinds: explicit ``visual_type`` wins; otherwise
    a video/image asset yields ``media`` (background media plus a dynamic
    callout overlay), and a missing asset yields ``title_card``.

    ``account_dna`` supplies the card palette (``motion_profile.palette``) as
    default ``overlay_props`` colors; an explicit ``overlay_props`` on a line
    still wins.

    Evidence routing is fail-closed by default (``strict_assets=True``): an
    unknown explicit ``visual_type`` raises ``V2_VISUAL_TYPE_INVALID``; an
    explicit ``media`` line or ``evidence_need="direct_observation"`` without a
    video/image asset raises ``V2_ASSET_MISSING`` (assets are never borrowed
    from another scene); a direct observation without a rights-cleared,
    non-generated real capture raises ``V2_EVIDENCE_REQUIRED``. Every scene
    records ``evidence_need``, ``generated`` and ``evidence_capable``. With
    ``strict_assets=False`` the same cases degrade to a ``title_card`` without
    borrowing and without raising.

    ``canvas`` declares the composition canvas explicitly (else the account
    DNA ``render.canvas`` applies, else ``1080x1920``); the resolved
    ``{"width", "height", "orientation"}`` is recorded on the plan as
    ``canvas``. A ``custom_scene`` line keeps its project-local
    ``scene_file`` for :func:`load_custom_scene_templates`.
    """
    lines = list(script_lines or [])
    total = round(float(total_duration_s), 3)
    if total <= 0:
        raise ValueError("V2_TOTAL_INVALID: total_duration_s must be positive")
    width, height = resolve_canvas(
        account_dna=account_dna,
        script_doc={"canvas": canvas} if canvas is not None else None)
    timings: list[tuple[float, float]] | None = None
    slots: list[float] = []
    if line_timings_s is not None:
        timings = _timing_values(line_timings_s, len(lines), total)
    else:
        slots = _slot_values(line_slots_s)
        if len(slots) != len(lines):
            raise ValueError(
                f"V2_SLOTS_LENGTH_MISMATCH: {len(slots)} slots for {len(lines)} lines")
        for slot in slots:
            if not slot > MIN_SLOT_S:
                raise ValueError(
                    f"V2_SLOT_TOO_SHORT: every slot must be > {MIN_SLOT_S}s, got {slot}")

    palette_colors = dna_palette_colors(account_dna)
    title_entries = ("rise", "settle")
    scenes: list[dict] = []
    cursor = 0.0
    title_turn = 0
    for index, line in enumerate(lines):
        if timings is not None:
            start, end = timings[index]
            duration = round(end - start, 3)
        else:
            is_last = index == len(lines) - 1
            start = round(cursor, 3)
            if is_last:
                duration = round(total - start, 3)
                if duration <= 0:
                    raise ValueError(
                        "V2_SLOTS_EXCEED_TOTAL: cumulative slots overflow "
                        f"total_duration_s={total}")
            else:
                duration = round(slots[index], 3)
            end = round(start + duration, 3)

        asset_id = line.get("asset_id")
        asset = None
        explicit = normalise_source_kind(line.get("visual_type"))
        if asset_id and asset_id in (assets_by_id or {}):
            asset = {"id": str(asset_id), **dict(assets_by_id[asset_id])}
        legal_media = bool(asset and asset.get("kind") in ("video", "image"))
        declared_need = normalise_source_kind(line.get("evidence_need"))
        if declared_need not in EVIDENCE_NEEDS:
            declared_need = ""
        if explicit:
            mapped = VISUAL_TYPE_ALIASES.get(explicit)
            if mapped is None:
                if strict_assets:
                    raise V2PlanError(
                        "V2_VISUAL_TYPE_INVALID",
                        f"line {index + 1} visual_type {explicit!r} is not a known "
                        "visual type or alias")
                mapped = "title_card"
            visual = mapped
        elif legal_media:
            visual = "media"
        else:
            visual = "title_card"
        if visual == "media" and not legal_media:
            if strict_assets:
                raise V2PlanError(
                    "V2_ASSET_MISSING",
                    f"line {index + 1} declares media but asset_id {asset_id!r} "
                    "is not a video/image asset in assets_by_id")
            visual = "title_card"
        if strict_assets and declared_need == "direct_observation":
            if visual != "media" or not legal_media:
                raise V2PlanError(
                    "V2_EVIDENCE_REQUIRED",
                    f"line {index + 1} needs a direct observation but has no "
                    "rights-cleared real video/image asset")
            if not _asset_provenance(asset)["evidence_capable"]:
                raise V2PlanError(
                    "V2_EVIDENCE_REQUIRED",
                    f"line {index + 1} needs a direct observation but asset "
                    f"{asset_id!r} is generated, unclassified or its rights are "
                    "not usable")
        if visual in CARD_VISUALS:
            provenance = _card_provenance(visual)
        else:
            provenance = _asset_provenance(asset)
        if declared_need:
            evidence_need = declared_need
        elif visual == "media":
            evidence_need = ("direct_observation"
                             if provenance["evidence_capable"] else "none")
        else:
            evidence_need = _CARD_PROVENANCE.get(visual,
                                                 ("title_card", "none"))[1]

        caption = str(line.get("caption") or "").strip()
        narration = str(line.get("narration") or "").strip()
        scene_file = ""
        if visual == "title_card":
            entry = title_entries[title_turn % len(title_entries)]
            title_turn += 1
            props = {
                "kicker": str(line.get("kicker") or ""),
                "headline": caption or narration,
                "subline": str(line.get("subline") or ""),
                "entry": entry,
            }
            entry_mode = f"title-{entry}"
        elif visual == "annotation":
            entry = "slide"
            props = {
                "title": caption or narration,
                "left_label": str(line.get("left_label") or ""),
                "right_label": str(line.get("right_label") or ""),
                "note": str(line.get("note") or ""),
                "entry": entry,
            }
            entry_mode = "annotation-slide"
        elif visual == "formula_reveal":
            raw_terms = line.get("terms") or line.get("formula_terms")
            if isinstance(raw_terms, str):
                terms = raw_terms.split()
            elif isinstance(raw_terms, (list, tuple)) and raw_terms:
                terms = [str(t) for t in raw_terms if str(t).strip()]
            else:
                terms = str(line.get("formula") or caption or narration).split()
            if not terms:
                terms = [caption or narration or "公式"]
            props = {
                "title": caption if caption and caption not in terms else "",
                "terms": terms,
                "highlight_terms": _str_terms(line.get("highlight_terms")),
            }
            if line.get("highlight_indices") is not None:
                props["highlight_indices"] = line["highlight_indices"]
            if line.get("beat_s") is not None:
                props["beat_s"] = float(line["beat_s"])
            if line.get("anchor_offsets_s") is not None:
                props["anchor_offsets_s"] = line["anchor_offsets_s"]
            entry_mode = "formula-lagged-reveal"
        elif visual == "derivation":
            shared = str(line.get("shared") or line.get("formula") or "").strip()
            if not shared and isinstance(line.get("shared_terms"), (list, tuple)):
                shared = " ".join(str(t) for t in line["shared_terms"] if str(t).strip())
            steps = line.get("steps") or line.get("derivation_steps")
            if isinstance(steps, str):
                steps = [steps]
            if not isinstance(steps, (list, tuple)) or not steps:
                steps = [s for s in (caption, narration) if s] or ["推导"]
            props = {
                "title": "" if shared else caption,
                "shared": shared or caption or narration,
                "steps": [str(s) for s in steps],
            }
            if line.get("beat_s") is not None:
                props["beat_s"] = float(line["beat_s"])
            entry_mode = "derivation-transform"
        elif visual == "custom_scene":
            scene_file = str(
                line.get("scene_file") or line.get("custom_scene_file") or ""
            ).strip()
            entry_mode = "custom-scene"
            props = {
                "title": caption or narration,
                "scene_file": scene_file,
                "entry": entry_mode,
            }
        else:
            entry = "callout"
            # The top chip never repeats the bottom caption by default (#585
            # defect 3): only an explicit ``callout_label`` (or an
            # ``overlay_props.label`` override below) renders it.
            props = {
                "label": str(line.get("callout_label") or "").strip(),
                "entry": entry,
            }
            entry_mode = "media-callout"
        for color_key, color_value in palette_colors.items():
            props.setdefault(color_key, color_value)
        override = line.get("overlay_props")
        if isinstance(override, dict):
            props.update(override)

        explicit_cam = line.get("camera_move")
        if explicit_cam is not None and str(explicit_cam).strip():
            cam_token = str(explicit_cam).strip().lower()
            if cam_token not in CAMERA_MOVES:
                raise ValueError(
                    f"V2_CAMERA_MOVE_INVALID: camera_move {cam_token!r} not in {CAMERA_MOVES}")
            move = cam_token
        else:
            move = _AUTO_CAMERA_CYCLE[index % len(_AUTO_CAMERA_CYCLE)]
        prev_moves = [s["camera_move"] for s in scenes[-2:]]
        if move == "push" and len(prev_moves) == 2 and prev_moves == ["push", "push"]:
            move = "pan"

        # Pillow getbbox + CJK floor width measurement + font-size budget (#576)
        if visual == "title_card":
            measure_text, base_font, min_font, max_text_w = props.get("headline") or "", 66, 40, 624
        elif visual == "annotation":
            measure_text, base_font, min_font, max_text_w = props.get("title") or "", 46, 32, 600
        elif visual == "formula_reveal":
            measure_text = " ".join(str(t) for t in props.get("terms") or [])
            n_terms = max(1, len(props.get("terms") or []))
            base_font, min_font, max_text_w = 56, 32, max(120, 600 - 32 * n_terms)
        elif visual == "derivation":
            measure_text, base_font, min_font, max_text_w = str(props.get("shared") or ""), 52, 32, 600
        else:
            measure_text, base_font, min_font, max_text_w = props.get("label") or "", 38, 28, 600
        w_px = _tpl.measure_text_width_px(measure_text, base_font)
        font_px = base_font
        if w_px > max_text_w and measure_text:
            font_px = max(min_font, int(base_font * max_text_w / max(1, w_px)))
        remeasure = _tpl.measure_text_width_px(measure_text, font_px)
        if line.get("font_size_px") and "font_size_px" not in (override or {}):
            try:
                font_px = max(min_font, min(base_font, int(line["font_size_px"])))
                remeasure = _tpl.measure_text_width_px(measure_text, font_px)
            except (TypeError, ValueError):
                pass
        props["font_size_px"] = font_px
        props["first_scene"] = bool(index == 0 and visual != "media")

        # Word-anchor timing (Motion Canvas waitUntil semantic) from caption_track
        anchor_times: list[float] = []
        for cue in (caption_track or {}).get("cues") or []:
            toks = cue.get("tokens") or []
            raw_ts = [t.get("from") for t in toks if t.get("from") is not None]
            if not raw_ts and cue.get("start") is not None:
                raw_ts = [cue.get("start")]
            for tv in raw_ts:
                try:
                    fv = float(tv)
                except (TypeError, ValueError):
                    continue
                if start <= fv < end:
                    anchor_times.append(round(fv, 3))
        anchor_times = sorted(set(anchor_times))
        if anchor_times and "anchor_offsets_s" not in props:
            if visual == "formula_reveal":
                n_items = len(props.get("terms") or [])
            elif visual in ("title_card", "annotation"):
                n_items = 4
            elif visual == "derivation":
                n_items = len(props.get("steps") or [])
            else:
                n_items = 1
            n_items = max(1, n_items)
            props["anchor_offsets_s"] = [
                anchor_times[min(i, len(anchor_times) - 1)] for i in range(n_items)
            ]
        if anchor_times:
            timing_source = "word-anchor"
        elif props.get("beat_s"):
            timing_source = "beat-grid"
        else:
            timing_source = "default-stagger"
        if timings is not None:
            timing_source = "line-duration"

        layout_check = {
            "text_width_px": remeasure,
            "font_size_px": props["font_size_px"],
            "max_text_width_px": max_text_w,
            "safe_width_ok": remeasure <= max_text_w,
            "measure_source": "pillow-getbbox+cjk-1em-floor",
        }

        scene = {
            "id": _scene_id(line, index),
            "start_s": start,
            "end_s": end,
            "duration_s": duration,
            "narration_text": narration,
            "caption": caption,
            "visual_type": visual,
            "asset": asset,
            "overlay_props": props,
            "entry_mode": entry_mode,
            "camera_move": move,
            "timing_source": timing_source,
            "highlight_terms": _str_terms(line.get("highlight_terms")),
            "evidence_need": evidence_need,
            "generated": bool(provenance["generated"]),
            "evidence_capable": bool(provenance["evidence_capable"]),
            "layout_check": layout_check,
        }
        if visual == "custom_scene":
            scene["scene_file"] = scene_file
        raw_virtual_camera = line.get("virtual_camera")
        if raw_virtual_camera is not None:
            normalized_vc, dual_asset = _parse_virtual_camera(
                raw_virtual_camera, visual_type=visual,
                assets_by_id=assets_by_id, scene_duration_s=duration)
            scene["virtual_camera"] = normalized_vc
            if dual_asset is not None:
                scene["dual_asset"] = dual_asset
        sfx_cues: list[dict] = []
        if line.get("transition_sfx") is not None:
            sfx_cues.extend(_parse_sfx_cues(
                line.get("transition_sfx"), scene_duration_s=duration))
        if line.get("sfx") is not None:
            # T3 (#599): scene-local SFX cues, normalized fail-closed.
            sfx_cues.extend(_parse_sfx_cues(
                line.get("sfx"), scene_duration_s=duration))
        if sfx_cues:
            scene["sfx_cues"] = sfx_cues
        scenes.append(scene)
        cursor = end

    return {
        "schema": PLAN_SCHEMA,
        "total_duration_s": total,
        "transition_style": transition_style,
        "canvas": _canvas_meta(width, height),
        "scenes": scenes,
    }


# ---------------------------------------------------------------------------
# build_storyboard_from_plan (pure)
# ---------------------------------------------------------------------------

STORYBOARD_SCHEMA = "contentops.v2-storyboard/v1"
STORYBOARD_SIZE = "1080x1920"


def build_storyboard_from_plan(
    plan: dict,
    *,
    account_dna: dict | None = None,
    total_duration_s: float,
    narration_rel: str = "",
) -> dict:
    """Turn a scene plan into ``script/storyboard.json`` content (pure, no I/O).

    Contract with :mod:`contentops.media.real_source_duration` and
    :mod:`contentops.workflow.copy_review`:

    - one shot per plan scene, carrying measured ``start``/``end`` and
      ``duration_s`` (never ``duration``, so re-timed builds do not change
      ``copy_fingerprint``);
    - ``narration`` on the storyboard is the continuous narration path
      (``qc_video`` voice-required detection) and per-shot ``narration`` is the
      scene's spoken line;
    - ``source_type`` is derived only from static asset provenance: a
      capture spelling (``real_source_duration.REAL_SOURCE_KINDS``) for a
      non-generated, rights-usable real capture, a ``NON_REAL_SOURCE_KINDS``
      spelling for cards (``title_card``/``vector_animation``) and generated
      media. A card or generated visual is never marked real;
    - ``copy_review.COPY_FIELDS`` that are written here (``unit``,
      ``narration``, ``caption``, ``source``, ``source_type``,
      ``designed_card``, ``placement``) are timing-independent.
    """
    if not isinstance(plan, dict):
        raise V2PlanError("V2_STORYBOARD_INVALID", "plan must be an object")
    try:
        total = float(total_duration_s)
    except (TypeError, ValueError):
        raise V2PlanError(
            "V2_STORYBOARD_INVALID",
            "total_duration_s must be a number") from None
    if not math.isfinite(total) or total <= 0:
        raise V2PlanError("V2_STORYBOARD_INVALID",
                          "total_duration_s must be positive")
    width, height = 1080, 1920
    plan_canvas = plan.get("canvas")
    if isinstance(plan_canvas, dict):
        try:
            canvas_w = int(plan_canvas.get("width"))
            canvas_h = int(plan_canvas.get("height"))
        except (TypeError, ValueError):
            canvas_w = canvas_h = 0
        if canvas_w > 0 and canvas_h > 0:
            width, height = canvas_w, canvas_h
    scenes = list(plan.get("scenes") or [])
    if not scenes:
        raise V2PlanError("V2_STORYBOARD_EMPTY", "the plan declares no scenes")
    narration_text = str(narration_rel or "").strip()
    shots: list[dict] = []
    for index, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            raise V2PlanError("V2_STORYBOARD_INVALID",
                              f"scene {index} is not an object")
        scene_id = str(scene.get("id") or f"sc{index + 1:03d}")
        visual = str(scene.get("visual_type") or "title_card")
        try:
            start = round(float(scene.get("start_s")), 3)
            end = round(float(scene.get("end_s")), 3)
            duration = round(float(scene.get("duration_s", end - start)), 3)
        except (TypeError, ValueError):
            raise V2PlanError(
                "V2_STORYBOARD_INVALID",
                f"scene {index} has invalid timing") from None
        if not math.isfinite(start) or not math.isfinite(end) or not end > start \
                or not duration > 0:
            raise V2PlanError(
                "V2_STORYBOARD_INVALID",
                f"scene {index} has a non-positive timeline interval")
        asset = scene.get("asset") if isinstance(scene.get("asset"), dict) else {}
        if visual in CARD_VISUALS:
            provenance = _card_provenance(visual)
            if visual == "custom_scene":
                scene_file = str(scene.get("scene_file") or "").strip()
                source = f"custom:{scene_file or scene_id}"
            else:
                source = f"card:{provenance['source_type']}"
        else:
            provenance = _asset_provenance(asset)
            source = str(asset.get("repo_path") or asset.get("origin")
                         or asset.get("path") or "").strip()
            if not source:
                source = f"asset:{asset.get('id') or 'missing'}"
        shot = {
            "id": scene_id,
            "shot_id": scene_id,
            "unit": scene_id,
            "placement": scene_id,
            "start": start,
            "end": end,
            "duration_s": duration,
            "visual_type": visual,
            "narration": str(scene.get("narration_text") or ""),
            "caption": str(scene.get("caption") or ""),
            "source": source,
            "source_type": provenance["source_type"],
            "generated": bool(provenance["generated"]),
            "evidence_capable": bool(provenance["evidence_capable"]),
            "evidence_need": str(scene.get("evidence_need") or "none"),
            "designed_card": bool(visual in CARD_VISUALS),
            "timing_source": str(scene.get("timing_source") or ""),
            # Canonical visual QC (qc_visual._shot_contact) requires a role on
            # every shot and an evidence reference for proof shots. Neither key
            # is in copy_review.COPY_FIELDS, so the fingerprint stays stable.
            "visual_role": "proof" if provenance["evidence_capable"] else "explain",
        }
        if provenance["evidence_capable"]:
            shot["evidence_ref"] = source
        shots.append(shot)
    provenance_doc = {
        "producer": "video_v2_compose.build_storyboard_from_plan",
        "plan_schema": str(plan.get("schema") or PLAN_SCHEMA),
        "scene_count": len(shots),
        "engine": ENGINE,
        "total_duration_s": round(total, 3),
    }
    if isinstance(account_dna, dict) and account_dna.get("slug"):
        provenance_doc["account_slug"] = str(account_dna.get("slug"))
    return {
        "schema": STORYBOARD_SCHEMA,
        "engine": ENGINE,
        "size": f"{width}x{height}",
        "narration": narration_text,
        "total_duration_s": round(total, 3),
        "shots": shots,
        "provenance": provenance_doc,
    }


def duration_policy_check(actual_duration_s: float,
                          account_dna: dict | None = None) -> dict:
    """Compare the measured duration with ``narrative.target_duration_s``.

    Advisory only — never a blocking gate. States: ``PASS`` inside the declared
    window, ``ADVISORY`` outside it (the policy is ``PER_VIDEO_FLEXIBLE``
    unless the DNA declares another ``duration_policy``) and ``NOT_DECLARED``
    when the DNA declares no target window.
    """
    try:
        actual = round(float(actual_duration_s), 3)
    except (TypeError, ValueError):
        actual = 0.0
    narrative = account_dna.get("narrative") if isinstance(account_dna, dict) else None
    narrative = narrative if isinstance(narrative, dict) else {}
    raw_policy = str(narrative.get("duration_policy") or "").strip()
    policy = raw_policy or "PER_VIDEO_FLEXIBLE"
    window = narrative.get("target_duration_s")
    low = high = None
    if isinstance(window, (list, tuple)) and len(window) == 2:
        try:
            first, second = float(window[0]), float(window[1])
        except (TypeError, ValueError):
            first = second = None
        if (first is not None and second is not None
                and math.isfinite(first) and math.isfinite(second)):
            low, high = sorted((first, second))
    base = {
        "schema": "contentops.v2-duration-policy/v1",
        "actual_duration_s": actual,
        "duration_policy": policy,
        "blocking": False,
    }
    if low is None or high is None:
        return {**base, "state": "NOT_DECLARED", "target_window_s": None,
                "in_window": None}
    in_window = low - 1e-9 <= actual <= high + 1e-9

    def _num(value: float):
        return int(value) if float(value).is_integer() else float(value)

    return {
        **base,
        "state": "PASS" if in_window else "ADVISORY",
        "target_window_s": [_num(low), _num(high)],
        "in_window": bool(in_window),
    }


# ---------------------------------------------------------------------------
# build_composition
# ---------------------------------------------------------------------------

def _vendor_gsap_path(repo_root: Path) -> Path:
    package_dir = Path(repo_root) / "extensions" / "hyperframes-composer" / \
        "node_modules" / "hyperframes"
    candidates = sorted(package_dir.glob("dist/vendor/npm/gsap@*/dist/gsap.min.js"))
    if not candidates:
        raise RuntimeError(
            "V2_GSAP_VENDOR_MISSING: local gsap.min.js not found in the pinned "
            "HyperFrames runtime vendor directory")
    return candidates[-1]


def _normalize_scenes(scenes) -> list[dict]:
    if isinstance(scenes, dict):
        return list(scenes.get("scenes") or [])
    return list(scenes or [])


def _copy_into_assets(src: Path, assets_dir: Path, desired: str) -> str:
    """Copy a file into ``assets/`` under a collision-free normalized name."""
    assets_dir.mkdir(parents=True, exist_ok=True)
    name = desired
    counter = 1
    while (assets_dir / name).exists():
        stem, dot, ext = desired.rpartition(".")
        name = f"{stem or desired}-{counter}{dot}{ext}" if dot else f"{desired}-{counter}"
        counter += 1
    shutil.copy2(src, assets_dir / name)
    return name


def _scene_media_path(scene: dict, asset_map: dict | None,
                      work_assets_src_dir: Path | None,
                      out_dir: Path) -> Path | None:
    asset = scene.get("asset") or {}
    asset_id = str(asset.get("id") or scene.get("asset_id") or "")
    if asset_map and asset_id in asset_map:
        candidate = Path(asset_map[asset_id])
        if candidate.is_file():
            return candidate
    raw = asset.get("path") or asset.get("repo_path")
    if not raw:
        return None
    path = Path(str(raw))
    if path.is_absolute():
        return path if path.is_file() else None
    for base in (work_assets_src_dir, out_dir.parent, REPO_ROOT):
        if base is None:
            continue
        candidate = Path(base) / path
        if candidate.is_file():
            return candidate
    return None


def _media_block(scene: dict, src_name: str, kind: str,
                 bg_color: str | None = None, *,
                 width: int = 1080,
                 height: int = MEDIA_STAGE_HEIGHT_PX) -> str:
    """Root media element shown uncropped on the upper stage (#585 defect 2).

    The media fills the ``1080 x MEDIA_STAGE_HEIGHT_PX`` band above the
    caption lane (vertical) or the full ``1920 x 1080`` canvas (horizontal)
    with ``object-fit:contain`` so wide screenshots are never cropped, and the
    letterbox uses the page/DNA background color.
    """
    start = _n(scene["start_s"])
    duration = _n(scene["duration_s"])
    bg = _esc(str(bg_color or "").strip() or PAGE_BG_DEFAULT)
    style = (f"position:absolute;left:0;top:0;width:{width}px;"
             f"height:{height}px;object-fit:contain;"
             f"background:{bg}")
    if kind == "video":
        return (f'<video id="v-{_esc(scene["id"])}" muted playsinline '
                f'src="assets/{_esc(src_name)}" data-start="{start}" '
                f'data-duration="{duration}" data-track-index="0" '
                f'style="{style}"></video>')
    return (f'<img class="clip" id="img-{_esc(scene["id"])}" '
            f'src="assets/{_esc(src_name)}" data-start="{start}" '
            f'data-duration="{duration}" data-track-index="0" '
            f'style="{style}">')


def _vc_media_element(src_rel: str, kind: str, style: str, *,
                      start_s: float = 0.0, duration_s: float = 0.0) -> str:
    """Real media element for the virtual-camera stage (never cropped)."""
    if kind == "video":
        return (f'<video src="{_esc(src_rel)}" muted playsinline '
                f'data-start="{_n(start_s)}" data-duration="{_n(duration_s)}" '
                f'style="{style}"></video>')
    return f'<img src="{_esc(src_rel)}" style="{style}">'


def _virtual_camera_tween_lines(scene: dict, vc_spec: dict) -> list[str]:
    """Deterministic GSAP tweens for a virtual-camera scene (inner stage only).

    The outer ``.clip`` wrapper is never animated; the inner ``#vc-stage-*``
    carries zoom/pan and each focus box owns its own opacity/scale tween.
    """
    sid = _esc(scene.get("id"))
    try:
        scene_start = float(scene["start_s"])
        scene_end = float(scene["end_s"])
    except (KeyError, TypeError, ValueError):
        return []
    lines: list[str] = []
    for step in vc_spec.get("steps") or []:
        if not isinstance(step, dict):
            continue
        at_s = float(step.get("at_s") or 0.0)
        step_dur = float(step.get("duration_s") or 0.0)
        start = min(max(scene_start + at_s, scene_start), scene_end)
        remaining = scene_end - start
        if remaining <= 0.001 or step_dur <= 0.0:
            continue
        step_dur = min(step_dur, remaining)
        if step_dur <= 0.001:
            continue
        zoom = step.get("zoom_to")
        scale = 1.0 if zoom is None else float(zoom)
        pan = step.get("pan_to") if isinstance(step.get("pan_to"), dict) else {}
        px = pan.get("x", 0)
        py = pan.get("y", 0)
        origin = step.get("origin")
        if not isinstance(origin, (list, tuple)) or len(origin) != 2:
            origin = [50, 50]
        ease = str(step.get("ease") or _VIRTUAL_CAMERA_DEFAULT_EASE)
        lines.append(
            f'tl.to("#vc-stage-{sid}", '
            f'{{scale:{_vc_num(scale)}, x:{_vc_num(px)}, y:{_vc_num(py)}, '
            f'transformOrigin:"{_vc_num(origin[0])}% {_vc_num(origin[1])}%", '
            f'duration:{_n(step_dur)}, ease:"{_esc(ease)}"}}, {_n(start)});')
    for index, box in enumerate(vc_spec.get("focus_boxes") or []):
        if not isinstance(box, dict):
            continue
        at_s = float(box.get("at_s") or 0.0)
        fb_start = min(max(scene_start + at_s, scene_start), scene_end)
        dur_raw = box.get("duration_s")
        if dur_raw is None:
            fb_dur = max(0.0, scene_end - fb_start)
        else:
            fb_dur = float(dur_raw)
        fb_end = min(fb_start + max(fb_dur, 0.0), scene_end)
        if fb_end <= fb_start:
            fb_end = min(scene_end, fb_start + 0.05)
        sel = f"#vc-focus-{sid}-{index}"
        lines.append(f'tl.set("{sel}", {{opacity:0}}, 0);')
        lines.append(
            f'tl.fromTo("{sel}", {{opacity:0, scale:0.96}}, '
            f'{{opacity:1, scale:1, duration:0.25, ease:"power2.out"}}, '
            f'{_n(fb_start)});')
        lines.append(f'tl.set("{sel}", {{opacity:0}}, {_n(fb_end)});')
    return lines


_CAMERA_TWEENS = {
    "push": ("scale:1.0", "scale:1.04"),
    "pull": ("scale:1.05", "scale:1.0"),
    "pan": ("scale:1.03, x:-10", "scale:1.03, x:10"),
}


def _camera_js(scene: dict, media_kind: str | None = None) -> str | None:
    """Camera move tween on the scene's own visual root (never on overlays)."""
    visual = scene.get("visual_type")
    sid = _esc(scene.get("id"))
    if visual == "media":
        sel = f"#img-{sid}" if media_kind == "image" else f"#v-{sid}"
    else:
        sel = f"#{sid}"
    move = scene.get("camera_move")
    spec = _CAMERA_TWEENS.get(str(move or ""))
    if not spec:
        return None
    start = _n(scene["start_s"])
    dur = _n(scene["duration_s"])
    return (f'tl.fromTo("{sel}", {{{spec[0]}}}, '
            f'{{{spec[1]}, duration:{dur}, ease:"none"}}, {start});')


def _caption_line_html(line: str, terms: list[str],
                       highlight_color: str) -> str:
    raw = str(line or "")
    if not terms:
        return _esc(raw)
    parts: list[str] = []
    pos = 0
    while pos < len(raw):
        best_pos, best_term = -1, ""
        for term in terms:
            idx = raw.find(term, pos)
            if idx >= 0 and (best_pos < 0 or idx < best_pos):
                best_pos, best_term = idx, term
        if best_pos < 0:
            parts.append(_esc(raw[pos:]))
            break
        if best_pos > pos:
            parts.append(_esc(raw[pos:best_pos]))
        parts.append(
            f'<span style="color:{_esc(highlight_color)};font-weight:800">'
            f'{_esc(best_term)}</span>')
        pos = best_pos + len(best_term)
    return "".join(parts)


def _caption_html(text: str, terms: list[str] | None, *,
                  lines: list[str] | None = None,
                  highlight_color: str = "#F2B33D") -> str:
    """Escape the raw cue text, highlight terms, then join display lines."""
    clean = sorted({str(t) for t in (terms or []) if str(t)}, key=len,
                   reverse=True)
    display = list(lines) if lines is not None else [str(text or "")]
    return "<br>".join(_caption_line_html(line, clean, highlight_color)
                       for line in display)


def build_bgm_duck_schedule(
    segments: list[dict],
    duration_s: float,
    *,
    base_volume: float = 0.2,
    duck_volume: float = 0.08,
    min_gap_s: float = 0.35,
) -> list[dict]:
    """Deterministic sidechain-like BGM volume envelope from speech intervals.

    Speech intervals closer than ``min_gap_s`` merge into one active span so BGM
    does not pump on every syllable pause. Returns contiguous, non-overlapping
    ``{start_s, end_s, volume}`` rows covering ``[0, duration_s]``.
    """
    total = round(float(duration_s), 3)
    if total <= 0:
        return []
    clean: list[tuple[float, float]] = []
    for seg in segments or []:
        try:
            a = max(0.0, float(seg.get("start")))
            b = min(total, float(seg.get("end")))
        except (TypeError, ValueError):
            continue
        if b > a:
            clean.append((a, b))
    clean.sort(key=lambda ab: (ab[0], ab[1]))
    spans: list[tuple[float, float]] = []
    for a, b in clean:
        if spans and a - spans[-1][1] < float(min_gap_s):
            spans[-1] = (spans[-1][0], max(spans[-1][1], b))
        else:
            spans.append((a, b))
    cuts = {0.0, total}
    for a, b in spans:
        cuts.add(round(a, 3))
        cuts.add(round(b, 3))
    pts = sorted(c for c in cuts if 0.0 <= c <= total)
    rows: list[dict] = []
    for a, b in zip(pts, pts[1:]):
        if b - a < 0.005:
            continue
        mid = (a + b) / 2.0
        vol = duck_volume if any(s <= mid <= e for s, e in spans) else base_volume
        if rows and abs(rows[-1]["volume"] - vol) < 1e-9:
            rows[-1]["end_s"] = round(b, 3)
        else:
            rows.append({"start_s": round(a, 3), "end_s": round(b, 3),
                         "volume": round(float(vol), 3)})
    if rows:
        rows[-1]["end_s"] = total
    return rows


# ---------------------------------------------------------------------------
# load_custom_scene_templates (project-local, fail closed)
# ---------------------------------------------------------------------------

#: Forbidden constructs in a project-local custom scene fragment. A custom
#: scene may never fetch remote code, inject a script tag, or animate
#: non-deterministically across renders.
_CUSTOM_SCENE_UNSAFE_TOKENS = (
    "http://", "https://", "<script", "javascript:", "math.random",
    "date.now", "settimeout", "requestanimationframe",
)
_CUSTOM_SCENE_UNSAFE_PATTERNS = (re.compile(r"repeat\s*:\s*-1"),)
_CUSTOM_SCENE_PLACEHOLDER_RE = re.compile(r"\{\{\s*(\w+)\s*\}\}")


def _custom_scene_js_lines(value) -> list[str]:
    """Normalise a ``js`` declaration (list or text) to non-empty source lines."""
    if value is None:
        return []
    if isinstance(value, str):
        return [line for line in value.splitlines() if line.strip()]
    if isinstance(value, (list, tuple)):
        lines: list[str] = []
        for item in value:
            lines.extend(
                line for line in str(item).splitlines() if line.strip())
        return lines
    return []


def _resolve_custom_scene_file(project_root: Path, raw: str, *,
                               label: str) -> Path:
    """Resolve ``raw`` strictly inside ``project_root`` (fail closed)."""
    text = str(raw or "").strip()
    candidate = Path(text)
    if not text or candidate.is_absolute() or ".." in candidate.parts:
        raise V2PlanError(
            "V2_CUSTOM_SCENE_PATH_ESCAPE",
            f"{label} {text!r} escapes the project directory")
    resolved = (project_root / candidate).resolve()
    if not resolved.is_relative_to(project_root):
        raise V2PlanError(
            "V2_CUSTOM_SCENE_PATH_ESCAPE",
            f"{label} {text!r} escapes the project directory")
    if not resolved.is_file():
        raise V2PlanError(
            "V2_CUSTOM_SCENE_MISSING",
            f"{label} {text!r} is not a file in the project")
    return resolved


def _assert_custom_scene_safe(text: str, scene_id: str) -> None:
    """Refuse remote URLs, script tags and non-deterministic JS/CSS."""
    lowered = text.lower()
    for token in _CUSTOM_SCENE_UNSAFE_TOKENS:
        if token in lowered:
            raise V2PlanError(
                "V2_CUSTOM_SCENE_UNSAFE",
                f"custom scene {scene_id!r} contains forbidden construct "
                f"{token!r}")
    for pattern in _CUSTOM_SCENE_UNSAFE_PATTERNS:
        if pattern.search(text):
            raise V2PlanError(
                "V2_CUSTOM_SCENE_UNSAFE",
                f"custom scene {scene_id!r} declares a non-deterministic "
                "infinite repeat")


def load_custom_scene_templates(project: Path, plan: dict, *,
                                repo_root: Path = REPO_ROOT) -> dict[str, dict]:
    """Load and validate every project-local ``custom_scene`` fragment.

    Each ``custom_scene`` plan scene names a ``scene_file`` that is resolved
    strictly inside ``project`` (absolute paths, ``..`` traversal and resolved
    paths outside the project root raise ``V2_CUSTOM_SCENE_PATH_ESCAPE``; a
    missing file raises ``V2_CUSTOM_SCENE_MISSING``). ``.json`` fragments
    carry ``html`` plus optional ``js``/``css``/``assets``; ``.html``
    fragments read optional sibling ``.js``/``.css`` files. The documented
    placeholders ``{{scene_id}}``, ``{{start_s}}``, ``{{duration_s}}`` and
    ``{{end_s}}`` are substituted in every part, then the combined fragment is
    refused with ``V2_CUSTOM_SCENE_UNSAFE`` when it contains a remote URL, a
    ``<script`` tag, ``Math.random``/``Date.now``/``setTimeout``/
    ``requestAnimationFrame`` or an infinite ``repeat: -1`` loop. Declared
    assets must also stay inside the project.

    Returns ``{scene_id: {"html", "js", "css", "asset_paths"}}``.
    """
    project_root = Path(project).resolve()
    if isinstance(plan, dict):
        raw_scenes = plan.get("scenes")
    else:
        raw_scenes = plan
    templates: dict[str, dict] = {}
    for index, scene in enumerate(list(raw_scenes or [])):
        if not isinstance(scene, dict):
            continue
        if scene.get("visual_type") != "custom_scene":
            continue
        scene_id = str(scene.get("id") or f"sc{index + 1:03d}")
        scene_file = str(scene.get("scene_file") or "").strip()
        if not scene_file:
            raise V2PlanError(
                "V2_CUSTOM_SCENE_MISSING",
                f"custom scene {scene_id!r} must declare scene_file")
        path = _resolve_custom_scene_file(
            project_root, scene_file,
            label=f"scene {scene_id!r} scene_file")
        assets_raw: list[str] = []
        suffix = path.suffix.lower()
        if suffix == ".json":
            try:
                doc = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise V2PlanError(
                    "V2_CUSTOM_SCENE_INVALID",
                    f"custom scene {scene_id!r} JSON is unreadable: {exc}"
                ) from None
            if not isinstance(doc, dict):
                raise V2PlanError(
                    "V2_CUSTOM_SCENE_INVALID",
                    f"custom scene {scene_id!r} JSON must be an object")
            html_text = str(doc.get("html") or "")
            js_lines = _custom_scene_js_lines(doc.get("js"))
            css_text = str(doc.get("css") or "")
            raw_assets = doc.get("assets")
            if isinstance(raw_assets, str):
                assets_raw = [raw_assets]
            elif isinstance(raw_assets, (list, tuple)):
                assets_raw = [str(item) for item in raw_assets]
        elif suffix == ".html":
            try:
                html_text = path.read_text(encoding="utf-8")
            except OSError as exc:
                raise V2PlanError(
                    "V2_CUSTOM_SCENE_MISSING",
                    f"custom scene {scene_id!r} is unreadable: {exc}"
                ) from None

            def _read_optional_sibling(ext: str) -> str:
                sibling = path.with_suffix(ext)
                if not sibling.exists() and not sibling.is_symlink():
                    return ""
                resolved_sib = sibling.resolve()
                if not resolved_sib.is_relative_to(project_root):
                    raise V2PlanError(
                        "V2_CUSTOM_SCENE_PATH_ESCAPE",
                        f"scene {scene_id!r} paired {ext} escapes the project")
                if not resolved_sib.is_file():
                    raise V2PlanError(
                        "V2_CUSTOM_SCENE_MISSING",
                        f"scene {scene_id!r} paired {ext} is not a file")
                return resolved_sib.read_text(encoding="utf-8")

            js_lines = _custom_scene_js_lines(_read_optional_sibling(".js"))
            css_text = _read_optional_sibling(".css")
        else:
            raise V2PlanError(
                "V2_CUSTOM_SCENE_INVALID",
                f"custom scene {scene_id!r} must be a .json or .html fragment")

        try:
            start_s = float(scene.get("start_s") or 0.0)
            duration_s = float(scene.get("duration_s") or 0.0)
            end_s = float(
                scene.get("end_s") if scene.get("end_s") is not None
                else start_s + duration_s)
        except (TypeError, ValueError):
            raise V2PlanError(
                "V2_CUSTOM_SCENE_INVALID",
                f"custom scene {scene_id!r} has invalid timing") from None
        values = {
            "scene_id": scene_id,
            "start_s": _n(start_s),
            "duration_s": _n(duration_s),
            "end_s": _n(end_s),
        }

        def _fill(text: str, _values=values) -> str:
            return _CUSTOM_SCENE_PLACEHOLDER_RE.sub(
                lambda match: _values.get(match.group(1), match.group(0)),
                text)

        html_text = _fill(html_text)
        js_lines = [_fill(line) for line in js_lines]
        css_text = _fill(css_text)
        _assert_custom_scene_safe(
            "\n".join([html_text, *js_lines, css_text]), scene_id)
        asset_refs = [
            (
                str(asset).strip(),
                _resolve_custom_scene_file(
                    project_root, asset,
                    label=f"scene {scene_id!r} asset"),
            )
            for asset in assets_raw
        ]
        asset_paths = [resolved for _orig, resolved in asset_refs]
        templates[scene_id] = {
            "html": html_text,
            "js": js_lines,
            "css": css_text,
            "asset_paths": asset_paths,
            "asset_refs": asset_refs,
        }
    return templates


def build_composition(
    scenes,
    *,
    caption_track: dict,
    narration_rel: str,
    total_duration_s: float,
    out_dir: Path,
    repo_root: Path,
    bgm_rel: str | None = None,
    work_assets_src_dir: Path | None = None,
    asset_map: dict[str, Path] | None = None,
    scene_templates_map: dict[str, dict] | None = None,
    highlight_terms: list[str] | None = None,
    account_dna: dict | None = None,
    sfx_dir: Path | None = None,
    project_dir: Path | None = None,
) -> Path:
    """Assemble the single-master-timeline composition directory.

    Writes ``index.html``, copies all referenced local media plus the local
    vendor ``gsap.min.js`` into ``assets/`` and emits ``caption-track.json`` +
    ``scenes.json`` for audit. All animation statements land inside **one**
    ``gsap.timeline`` registered as ``window.__timelines["episode"]``.

    ``account_dna`` drives the caption lane: a light high-contrast pill
    (``rgba(255,255,255,0.92)``, ``border-radius:12px``) with ``palette.ink``
    or ``caption_style.primary`` text, a WCAG >= 4.5 highlight color from
    ``palette.accent`` (darkened only when needed) and display lines wrapped at
    ``caption_style.max_chars_per_line`` inside the fixed
    ``left:120px;width:656px`` safe box, clamped into the official
    ``y in [288, 1248]`` band. A horizontal canvas (``1920x1080``) widens the
    caption lane to ``left:120px;width:1680px;bottom:48px`` (wrap width
    ``1600px``) and fills the media stage with the full canvas.

    Scene ``sfx_cues`` (T3 / #599) resolve against the deterministic local
    ``sfx_pack`` catalog (or a project-relative ``path``) and are emitted as
    timeline ``<audio id="sfx-...">`` clips inside ``#root``; their assets are
    copied into ``assets/`` and the temporary ``_sfx_cache`` directory is
    removed so ``out_dir`` keeps only its composition files.
    """
    scene_list = _normalize_scenes(scenes)
    if not scene_list:
        raise ValueError("V2_SCENES_EMPTY: no scenes to compose")
    total = round(float(total_duration_s), 3)
    out_dir = Path(out_dir)
    assets_dir = out_dir / "assets"
    plan_canvas = scenes.get("canvas") if isinstance(scenes, dict) else None
    width, height = resolve_canvas(
        account_dna=account_dna,
        script_doc={"canvas": plan_canvas} if plan_canvas is not None else None)
    horizontal = width > height
    stage_w, stage_h = ((width, height) if horizontal
                        else (1080, MEDIA_STAGE_HEIGHT_PX))

    narration_src = Path(narration_rel)
    if not narration_src.is_file():
        for base in (work_assets_src_dir, out_dir.parent, REPO_ROOT):
            if base and (Path(base) / narration_rel).is_file():
                narration_src = Path(base) / narration_rel
                break
    if not narration_src.is_file():
        raise RuntimeError(f"V2_NARRATION_MISSING: {narration_rel}")

    html: list[str] = []
    js: list[str] = []

    page_bg = str(dna_palette_colors(account_dna).get("bg_color") or "").strip()
    if not page_bg:
        for scene in scene_list:
            candidate = (scene.get("overlay_props") or {}).get("bg_color")
            if isinstance(candidate, str) and candidate.strip():
                page_bg = candidate.strip()
                break
    page_bg = page_bg or PAGE_BG_DEFAULT

    html.append(
        f'<div id="root" data-composition-id="episode" data-width="{width}" '
        f'data-height="{height}" data-start="0" data-duration="{_n(total)}" '
        f'style="width:{width}px;height:{height}px;position:relative;'
        'overflow:hidden;'
        f'background:{_esc(page_bg)}">'
        '<style>* { box-sizing: border-box; }</style>'
    )

    used_names: set[str] = set()

    def _asset_name(src: Path, scene_id: str) -> str:
        base = src.name
        name = base if base not in used_names else f"{scene_id}-{base}"
        used_names.add(name)
        return _copy_into_assets(src, assets_dir, name)

    card_renderers = {
        "title_card": _tpl.title_card,
        "annotation": _tpl.annotation_card,
        "formula_reveal": _tpl.formula_reveal,
        "derivation": _tpl.derivation,
    }
    for index, scene in enumerate(scene_list):
        visual = scene.get("visual_type")
        props = dict(scene.get("overlay_props") or {})
        override = (scene_templates_map or {}).get(scene.get("id"))
        if isinstance(override, dict) and override.get("html"):
            scene_id = str(scene.get("id"))
            html_frag = str(override["html"])
            css_text = str(override.get("css") or "")
            asset_refs = list(override.get("asset_refs") or [])
            if asset_refs:
                for orig_ref, asset_src in asset_refs:
                    src = Path(asset_src)
                    if src.is_file():
                        copied = _asset_name(src, scene_id)
                        dest_rel = f"assets/{copied}"
                        norm_ref = orig_ref.replace("\\", "/")
                        for needle in (f"./{norm_ref}", norm_ref):
                            if needle:
                                html_frag = html_frag.replace(needle, dest_rel)
                                css_text = css_text.replace(needle, dest_rel)
            else:
                for asset_src in override.get("asset_paths") or []:
                    src = Path(asset_src)
                    if src.is_file():
                        _asset_name(src, scene_id)
            if css_text:
                html.append(f"<style>{css_text}</style>")
            html.append(html_frag)
            js.extend(str(line) for line in (override.get("js") or []))
            continue
        if visual == "custom_scene":
            raise V2PlanError(
                "V2_CUSTOM_SCENE_MISSING",
                f"custom scene {scene.get('id')!r} has no loaded template")
        media_kind = None
        vc_active = False
        if visual == "media":
            src = _scene_media_path(scene, asset_map, work_assets_src_dir, out_dir)
            if src is None:
                raise RuntimeError(
                    f"V2_MEDIA_MISSING: scene {scene.get('id')} has no media file")
            kind = _asset_kind(src.name) or "image"
            media_kind = kind
            name = _asset_name(src, str(scene.get("id")))
            vc_spec = scene.get("virtual_camera")
            if isinstance(vc_spec, dict):
                vc_active = True
                sid = _esc(scene.get("id"))
                stage_style_name = str(
                    vc_spec.get("stage_style") or "dark-3d")
                dark_stage = stage_style_name != "clean"
                if dark_stage:
                    clip_bg_css = (
                        "background:radial-gradient(circle at 50% 40%,"
                        "#111827 0%,#070B12 100%);perspective:1400px;")
                    stage_padding = "padding:32px;"
                else:
                    stage_bg = _esc(str(
                        props.get("bg_color") or page_bg or PAGE_BG_DEFAULT))
                    clip_bg_css = f"background:{stage_bg};"
                    stage_padding = "padding:0;"
                steps = [s for s in (vc_spec.get("steps") or [])
                         if isinstance(s, dict)]
                first_origin = ((steps[0].get("origin") if steps else None)
                                or vc_spec.get("origin") or [50, 50])
                if (not isinstance(first_origin, (list, tuple))
                        or len(first_origin) != 2):
                    first_origin = [50, 50]
                dual_asset = scene.get("dual_asset")
                has_dual = (isinstance(dual_asset, dict)
                            and bool(dual_asset.get("id")))
                stage_style_css = (
                    "position:absolute;inset:0;width:100%;height:100%;"
                    "object-fit:contain;"
                    f"transform-origin:{_vc_num(first_origin[0])}% "
                    f"{_vc_num(first_origin[1])}%;"
                    "display:flex;align-items:center;justify-content:center;"
                    + ("gap:3%;" if has_dual else "")
                    + stage_padding)
                inner_parts: list[str] = []
                if has_dual:
                    dual_src = _scene_media_path(
                        {"asset": dual_asset}, asset_map,
                        work_assets_src_dir, out_dir)
                    if dual_src is None:
                        raise RuntimeError(
                            f"V2_MEDIA_MISSING: scene {scene.get('id')} "
                            "dual asset has no media file")
                    dual_kind = _asset_kind(dual_src.name) or "image"
                    dual_name = _asset_name(dual_src, str(scene.get("id")))
                    for rel_name, rel_kind in ((name, kind),
                                               (dual_name, dual_kind)):
                        media_style = (
                            "width:100%;height:100%;object-fit:contain;"
                            "display:block")
                        inner_parts.append(
                            '<div style="width:46%;height:100%;display:flex;'
                            'align-items:center;justify-content:center;'
                            'border-radius:12px;overflow:hidden;'
                            'box-shadow:0 18px 48px rgba(0,0,0,0.45);'
                            'background:rgba(255,255,255,0.04);">'
                            + _vc_media_element(
                                f"assets/{rel_name}", rel_kind, media_style,
                                start_s=scene["start_s"],
                                duration_s=scene["duration_s"])
                            + '</div>')
                else:
                    media_style = (
                        "width:100%;height:100%;object-fit:contain;"
                        "display:block;border-radius:12px;"
                        "box-shadow:0 18px 48px rgba(0,0,0,0.45);")
                    inner_parts.append(_vc_media_element(
                        f"assets/{name}", kind, media_style,
                        start_s=scene["start_s"],
                        duration_s=scene["duration_s"]))
                for fb_index, box in enumerate(
                        vc_spec.get("focus_boxes") or []):
                    if not isinstance(box, dict):
                        continue
                    bcolor = _esc(str(box.get("color") or "#FF5A36"))
                    label_text = str(box.get("label") or "").strip()
                    label_html = ""
                    if label_text:
                        label_html = (
                            '<span style="position:absolute;left:0;top:-10px;'
                            'transform:translateY(-100%);'
                            f'background:{bcolor};color:#0B0F14;'
                            'font-weight:700;font-size:20px;line-height:1.2;'
                            'padding:4px 10px;border-radius:6px;'
                            f'white-space:nowrap;">{_esc(label_text)}</span>')
                    inner_parts.append(
                        f'<div id="vc-focus-{sid}-{fb_index}" '
                        f'style="position:absolute;'
                        f'left:{_vc_num(box.get("x", 0))}%;'
                        f'top:{_vc_num(box.get("y", 0))}%;'
                        f'width:{_vc_num(box.get("width", 0))}%;'
                        f'height:{_vc_num(box.get("height", 0))}%;'
                        f'border:3px solid {bcolor};border-radius:10px;'
                        f'box-shadow:0 0 24px {bcolor}55;'
                        'opacity:0;pointer-events:none">'
                        f'{label_html}</div>')
                html.append(
                    f'<div class="clip" id="vc-clip-{sid}" '
                    f'data-start="{_n(scene["start_s"])}" '
                    f'data-duration="{_n(scene["duration_s"])}" '
                    f'data-track-index="0" style="position:absolute;'
                    f'left:0;top:0;width:{stage_w}px;height:{stage_h}px;'
                    f'overflow:hidden;{clip_bg_css}">'
                    f'<div id="vc-stage-{sid}" style="{stage_style_css}">'
                    + "".join(inner_parts) + "</div></div>")
                js.extend(_virtual_camera_tween_lines(scene, vc_spec))
            else:
                html.append(_media_block(scene, name, kind,
                                         props.get("bg_color") or page_bg,
                                         width=stage_w, height=stage_h))
                if kind == "image" and scene.get("camera_move") in (None, "hold"):
                    zoom_in = index % 2 == 0
                    from_scale, to_scale = ("1.0", "1.05") if zoom_in else ("1.06", "1.0")
                    js.append(
                        f'tl.fromTo("#img-{_esc(scene["id"])}", '
                        f'{{scale:{from_scale}}}, {{scale:{to_scale}, '
                        f'duration:{_n(scene["duration_s"])}, ease:"none"}}, '
                        f'{_n(scene["start_s"])});')
            if str(props.get("label") or "").strip():
                overlay_html, overlay_js = _tpl.callout_overlay(
                    props, scene_id=str(scene.get("id")),
                    start_s=scene["start_s"], duration_s=scene["duration_s"])
                html.append(overlay_html)
                js.extend(overlay_js)
        else:
            renderer = card_renderers.get(visual) or _tpl.title_card
            card_html, card_js = renderer(
                props, scene_id=str(scene.get("id")),
                start_s=scene["start_s"], duration_s=scene["duration_s"])
            html.append(card_html)
            js.extend(card_js)
        cam_line = None if vc_active else _camera_js(scene, media_kind=media_kind)
        if cam_line:
            js.append(cam_line)

    # --- captions track: the only subtitle lane (no ASS/SRT anywhere) -------
    layout = caption_track.get("layout") or {}
    base_bottom_px = int(layout.get("bottom_px") or 680)
    base_font_px = int(layout.get("font_size_px") or 76)
    cues = list(caption_track.get("cues") or [])
    caption_theme = resolve_caption_theme(account_dna, caption_track)
    if horizontal:
        lane = _caption_lane_config(
            account_dna, cues, base_font_px,
            max_text_width_px=CAPTION_HORIZONTAL_MAX_TEXT_WIDTH_PX,
            caption_theme=caption_theme, page_bg=page_bg)
        bottom_px = CAPTION_HORIZONTAL_BOTTOM_PX
        cap_box_css = (f"left:{CAPTION_LEFT_PX}px;"
                       f"width:{CAPTION_HORIZONTAL_BOX_WIDTH_PX}px;"
                       f"bottom:{bottom_px}px;")
    else:
        lane = _caption_lane_config(
            account_dna, cues, base_font_px,
            caption_theme=caption_theme, page_bg=page_bg)
        bottom_px = _clamp_caption_bottom(base_bottom_px,
                                          lane["max_box_height_px"])
        cap_box_css = (f"bottom:{bottom_px}px;left:{CAPTION_LEFT_PX}px;"
                       f"width:{CAPTION_BOX_WIDTH_PX}px;")
    font_px = lane["font_size_px"]
    cue_selectors = ", ".join(f"#caption-cue-{_esc(c['id'])}" for c in cues)
    scrim_html = ""
    if caption_theme == "stroked-clean":
        bg_lum = wcag_relative_luminance(
            _flatten_color_to_hex(page_bg, PAGE_BG_DEFAULT) or PAGE_BG_DEFAULT)
        if bg_lum > 0.4:
            scrim_grad = ("linear-gradient(to top, rgba(248,246,241,0.82) 0%, "
                          "rgba(248,246,241,0.45) 55%, rgba(248,246,241,0) 100%)")
        else:
            scrim_grad = ("linear-gradient(to top, rgba(11,15,20,0.78) 0%, "
                          "rgba(11,15,20,0.42) 55%, rgba(11,15,20,0) 100%)")
        scrim_html = (
            f'<div id="caption-scrim" style="position:absolute;left:0;right:0;'
            f'bottom:0;height:210px;background:{scrim_grad};'
            'pointer-events:none"></div>')
    html.append(
        f'<div id="episode-captions" class="clip" data-start="0" '
        f'data-duration="{_n(total)}" data-track-index="30" '
        'data-track-kind="captions" style="position:absolute;inset:0;'
        'pointer-events:none">'
        f'<style>.cap {{ position:absolute;{cap_box_css}'
        f'text-align:center;font-size:{font_px}px;font-weight:700;'
        f'color:{lane["text_color"]};{lane["background_css"]}'
        f'{lane["extra_css"]}'
        f'padding:{CAPTION_PADDING_Y_PX}px {CAPTION_PADDING_X_PX}px;'
        f'line-height:{CAPTION_LINE_HEIGHT};font-family:{lane["font_family"]};'
        'opacity:0; }'
        '</style>'
        f'{scrim_html}'
    )
    global_hl = _str_terms(highlight_terms)
    for cue in cues:
        end = min(round(float(cue["end"]), 3), total)
        c_start = float(cue.get("start") or 0.0)
        cue_terms = list(global_hl)
        for sc in scene_list:
            if float(sc["start_s"]) < float(cue.get("end", end)) and float(sc["end_s"]) > c_start:
                for term in _str_terms(sc.get("highlight_terms")):
                    if term not in cue_terms:
                        cue_terms.append(term)
        lines = lane["wrapped"].get(str(cue.get("id")))
        html.append(
            f'<div class="cap" id="caption-cue-{_esc(cue["id"])}">'
            f'{_caption_html(cue.get("text") or "", cue_terms or None, lines=lines, highlight_color=lane["highlight_color"])}</div>'
        )
        js.append(
            f'tl.fromTo("#caption-cue-{_esc(cue["id"])}", '
            '{opacity:0, y:14}, {opacity:1, y:0, duration:0.12, '
            f'ease:"power2.out"}}, {_n(cue["start"])});')
        fade_out = max(round(float(cue["start"]) + 0.05, 3), round(end - 0.1, 3))
        js.append(
            f'tl.to("#caption-cue-{_esc(cue["id"])}", '
            f'{{opacity:0, duration:0.1}}, {_n(fade_out)});')
        js.append(
            f'tl.set("#caption-cue-{_esc(cue["id"])}", '
            f'{{opacity:0}}, {_n(end)});')
    if cue_selectors:
        js.append(
            f'tl.set("{cue_selectors}", '
            '{opacity:0}, 0);')
    html.append("</div>")

    # --- continuous narration audio (audio/picture decoupling) --------------
    narration_name = _asset_name(narration_src, "narration")
    html.append(
        f'<audio id="vo-narration" src="assets/{_esc(narration_name)}" '
        f'data-start="0" data-duration="{_n(total)}" data-volume="1"></audio>'
    )

    if bgm_rel:
        bgm_src = Path(bgm_rel)
        if not bgm_src.is_file():
            raise RuntimeError(f"V2_BGM_MISSING: {bgm_rel}")
        bgm_name = _asset_name(bgm_src, "bgm")
        fade_start = max(0.0, round(total - 0.8, 3))
        schedule = build_bgm_duck_schedule(
            [{"start": c.get("start"), "end": c.get("end")} for c in cues],
            max(0.1, fade_start))
        first_vol = schedule[0]["volume"] if schedule else 0.2
        html.append(
            f'<audio id="bgm-audio" src="assets/{_esc(bgm_name)}" '
            f'data-start="0" data-duration="{_n(total)}" '
            f'data-volume="{_n(first_vol)}"></audio>'
        )
        for row in schedule:
            dur_s = round(row["end_s"] - row["start_s"], 3)
            if dur_s <= 0.01:
                continue
            ramp = min(0.12, dur_s)
            js.append(
                f'tl.to("#bgm-audio", {{volume:{_n(row["volume"])}, '
                f'duration:{_n(ramp)}, ease:"none"}}, {_n(row["start_s"])});')
        js.append(
            'tl.to("#bgm-audio", {volume:0, duration:0.8, ease:"none"}, '
            f'{_n(fade_start)});')

    # --- scene-local SFX cues (T3 / #599) ----------------------------------
    sfx_plan: list[tuple[dict, list[dict]]] = []
    for scene in scene_list:
        scene_cues = [cue for cue in (scene.get("sfx_cues") or [])
                      if isinstance(cue, dict)]
        if scene_cues:
            sfx_plan.append((scene, scene_cues))
    if sfx_plan:
        # The default catalog lives in a temporary cache under out_dir and is
        # always removed afterwards so out_dir keeps only composition files.
        created_sfx_cache = sfx_dir is None
        resolved_sfx_dir = (out_dir / "_sfx_cache") if created_sfx_cache \
            else Path(sfx_dir)
        project_root = Path(project_dir) if project_dir is not None \
            else out_dir.parent
        try:
            for scene, scene_cues in sfx_plan:
                sid = str(scene.get("id"))
                scene_start = float(scene.get("start_s") or 0.0)
                for cue_index, cue in enumerate(scene_cues):
                    try:
                        sfx_src = _sfx.resolve_sfx_source(
                            cue, sfx_dir=resolved_sfx_dir,
                            project_root=project_root)
                    except ValueError as exc:
                        raise _sfx_plan_error(exc) from None
                    abs_start = round(
                        scene_start + float(cue.get("at_s") or 0.0), 3)
                    if abs_start >= total:
                        continue
                    try:
                        sfx_dur = float(_sfx.sfx_duration_s(sfx_src))
                    except ValueError as exc:
                        raise _sfx_plan_error(exc) from None
                    room_s = round(total - abs_start, 3)
                    cue_dur = round(min(sfx_dur, room_s), 3)
                    if cue_dur < 0.05 and room_s >= 0.05:
                        cue_dur = 0.05
                    copied_name = _asset_name(sfx_src, f"sfx-{sid}")
                    cue_volume = float(
                        cue.get("volume", _sfx.SFX_DEFAULT_VOLUME))
                    html.append(
                        f'<audio id="sfx-{_esc(sid)}-{cue_index}" '
                        f'src="assets/{_esc(copied_name)}" '
                        f'data-start="{_n(abs_start)}" '
                        f'data-duration="{_n(cue_dur)}" '
                        f'data-volume="{_n(cue_volume)}"></audio>')
        finally:
            if created_sfx_cache and resolved_sfx_dir.exists():
                shutil.rmtree(resolved_sfx_dir, ignore_errors=True)

    html.append("</div>")  # close #root

    gsap_path = _vendor_gsap_path(Path(repo_root))
    shutil.copy2(gsap_path, assets_dir / "gsap.min.js")

    script_block = [
        '<script src="./assets/gsap.min.js"></script>',
        "<script>",
        "const tl = gsap.timeline({ paused: true });",
        *js,
        'window.__timelines = window.__timelines || {};',
        'window.__timelines["episode"] = tl;',
        "</script>",
    ]
    document = (
        "<!DOCTYPE html>\n<html><head><meta charset=\"utf-8\">"
        "<title>episode</title></head><body>\n"
        + "\n".join(html) + "\n" + "\n".join(script_block) + "\n</body></html>\n"
    )

    _validate_html(document, cue_count=len(cues))

    _atomic_json(out_dir / "caption-track.json", {
        **caption_track,
        "layout": {**(layout if isinstance(layout, dict) else {}),
                   "caption_theme": caption_theme},
    })
    _atomic_json(out_dir / "scenes.json", {
        "schema": PLAN_SCHEMA,
        "total_duration_s": total,
        "scenes": scene_list,
    })
    (out_dir / "index.html").write_text(document, encoding="utf-8")
    return out_dir / "index.html"


def _validate_html(document: str, *, cue_count: int) -> None:
    if document.count("gsap.timeline(") != 1:
        raise RuntimeError("V2_HTML_INVALID: expected exactly one gsap.timeline")
    if 'window.__timelines["episode"]' not in document:
        raise RuntimeError("V2_HTML_INVALID: timeline not registered as episode")
    if "https://cdn.jsdelivr" in document:
        raise RuntimeError("V2_HTML_INVALID: remote script source is forbidden")
    if document.count("<script") != 2 or document.count("</script>") != 2:
        raise RuntimeError(
            "V2_HTML_INVALID: unexpected script tag count (injection?)")
    if cue_count and 'class="cap"' not in document:
        raise RuntimeError("V2_HTML_INVALID: caption cues missing")


# ---------------------------------------------------------------------------
# compose_project_v2 — the full pipeline
# ---------------------------------------------------------------------------

def _load_assets_doc(project: Path) -> dict:
    for candidate in (project / "sources" / "assets.json",
                      project / "script" / "assets.json"):
        if candidate.is_file():
            try:
                return json.loads(candidate.read_text(encoding="utf-8"))
            except ValueError:
                continue
    return {}


#: Manifest provenance carried from ``sources/assets.json`` into scene plans
#: (deterministic; consumed by ``_asset_provenance`` / storyboards).
_ASSET_PROVENANCE_KEYS = ("type", "source_type", "generated", "permission",
                          "origin", "repo_path", "evidence_capable")


def _resolve_assets(project: Path, assets_dir: Path | None) -> tuple[dict, dict]:
    doc = _load_assets_doc(project)
    assets_by_id: dict[str, dict] = {}
    asset_map: dict[str, Path] = {}
    for entry in doc.get("assets") or []:
        if not isinstance(entry, dict):
            continue
        asset_id = str(entry.get("id") or "")
        if not asset_id:
            continue
        path = _resolve_asset_file(project, entry, assets_dir, asset_id)
        if path is None:
            continue
        kind = _asset_kind(path.name)
        info: dict = {"kind": kind, "path": _rel(path, project)}
        for key in _ASSET_PROVENANCE_KEYS:
            if key in entry and entry[key] is not None:
                info[key] = entry[key]
        assets_by_id[asset_id] = info
        asset_map[asset_id] = path
    if assets_dir:
        for media in sorted(Path(assets_dir).iterdir()):
            if media.is_file() and _asset_kind(media.name):
                asset_id = media.stem
                if asset_id not in asset_map:
                    assets_by_id[asset_id] = {
                        "kind": _asset_kind(media.name),
                        "path": _rel(media, project),
                    }
                    asset_map[asset_id] = media
    return assets_by_id, asset_map


def _resolve_asset_file(project: Path, entry: dict,
                        assets_dir: Path | None, asset_id: str) -> Path | None:
    for key in ("repo_path", "path", "origin", "file"):
        raw = entry.get(key)
        if not raw or not str(raw).endswith(
                tuple(VIDEO_EXTS | IMAGE_EXTS)):
            continue
        path = Path(str(raw))
        for base in (project, REPO_ROOT):
            candidate = path if path.is_absolute() else Path(base) / path
            if candidate.is_file():
                return candidate
    if assets_dir:
        for ext in sorted(VIDEO_EXTS | IMAGE_EXTS):
            candidate = Path(assets_dir) / f"{asset_id}{ext}"
            if candidate.is_file():
                return candidate
    return None


def _slots_by_length(lines: list[dict], total: float) -> list[float]:
    weights = [max(1, len(str(line.get("narration") or ""))) for line in lines]
    weight_sum = float(sum(weights))
    slots = [round(total * w / weight_sum, 3) for w in weights]
    drift = round(total - sum(slots), 3)
    slots[-1] = round(slots[-1] + drift, 3)
    return slots


def _overall_candidate_state(audio_qc: dict, delivery_qc: dict,
                             visual_qc: dict) -> str:
    """Aggregate candidate QC states; never treat missing (NOT_RUN) QC as PASS."""
    vq_state = visual_qc.get("state")
    if vq_state not in ("PASS", "ADVISORY_FAIL"):
        return "FAIL"
    if visual_qc.get("hard_gate") and vq_state != "PASS":
        return "FAIL"
    if audio_qc.get("state") != "PASS" or delivery_qc.get("state") != "PASS":
        return "FAIL"
    return "PASS"


def _ebur128_summary(path: Path) -> dict:
    """Canonical ebur128 measurement via ``contentops.media.audio.measure_audio``."""
    from contentops.media.audio import measure_audio
    m = measure_audio(Path(path))
    return {"integrated_lufs": m.integrated_lufs, "true_peak_db": m.true_peak_db}


def normalize_and_qc_candidate(
    candidate: Path,
    *,
    work_dir: Path,
    total_duration_s: float,
    profile: dict,
) -> dict:
    """Normalize loudness and verify delivery + rhythm on the exact file bytes.

    Order (ADR-029 / #577):
    pre full-decode + ffprobe + duration tolerance -> loudnorm pass 1 params ->
    loudnorm pass 2 linear delivery encode -> ebur128 post-measure + ffprobe +
    atom + post full-decode + duration check -> 5fps RGB frame rhythm metrics.
    Mutates ``candidate`` atomically via ``os.replace`` with the pass-2 file and
    writes ``work_dir / 'candidate-qc.json'``. Returns ``state: PASS|FAIL``.
    """
    candidate = Path(candidate)
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    run = _run()
    dur_tol = float(profile["delivery"].get("duration_tolerance_s", DURATION_TOLERANCE_S))

    def _check_duration(facts: dict, phase: str) -> float:
        if facts.get("width", 0) <= 0 or facts.get("height", 0) <= 0 or facts.get("duration_s", 0) <= 0:
            raise MasterChainQcError("V2_PROBE_INVALID", f"{phase} facts invalid: {facts}")
        d = round(abs(float(facts["duration_s"]) - float(total_duration_s)), 3)
        if d > dur_tol:
            raise MasterChainQcError(
                "V2_DURATION_MISMATCH",
                f"{phase} duration {facts['duration_s']}s vs expected {total_duration_s}s (delta {d}s)")
        return d

    if not _decode_check_ok(candidate):
        raise MasterChainQcError("V2_DECODE_FAILED", "pre-normalize full-stream decode failed")
    facts_pre = _probe_media_facts(candidate)
    delta_pre = _check_duration(facts_pre, "pre-normalize")

    before_eb = _ebur128_summary(candidate)
    argv1 = _mcq.loudnorm_first_pass_args(candidate, profile)
    r1 = run(argv1, timeout=300)
    if r1.returncode != 0:
        raise MasterChainQcError(
            "V2_LOUDNESS_MEASURE_FAILED",
            f"first loudnorm pass exit {r1.returncode}: {str(r1.stderr or '')[-400:]}")
    pass1_params = _mcq.parse_loudnorm_measurements(
        str(r1.stderr or "") + "\n" + str(r1.stdout or ""))

    norm_candidate = candidate.parent / f"{candidate.stem}.norm-{os.getpid()}.mp4"
    argv2 = _mcq.loudnorm_delivery_args(candidate, norm_candidate, pass1_params, profile)
    r2 = run(argv2, timeout=900)
    if r2.returncode != 0 or not norm_candidate.is_file():
        if norm_candidate.exists():
            try:
                norm_candidate.unlink()
            except OSError:
                pass
        raise MasterChainQcError(
            "V2_LOUDNESS_NORM_FAILED",
            f"delivery loudnorm pass exit {r2.returncode}: {str(r2.stderr or '')[-400:]}")
    os.replace(norm_candidate, candidate)

    after_eb = _ebur128_summary(candidate)
    ev = _mcq.evaluate_loudness(after_eb, profile)
    audio_qc = {
        "meter": "ebur128 (contentops.media.audio.measure_audio)",
        "target_i_lufs": ev["target_i_lufs"],
        "tolerance_lu": ev["tolerance_lu"],
        "tp_max_dbtp": ev["tp_max_dbtp"],
        "before": before_eb,
        "after": after_eb,
        "pass1_loudnorm_params": pass1_params,
        "state": ev["state"],
    }

    post_decode_ok = _decode_check_ok(candidate)
    facts = _probe_media_facts(candidate)
    delta_post = _check_duration(facts, "post-normalize")
    atoms = _mcq.mp4_atom_offsets(candidate)
    delivery_qc = _mcq.check_delivery_facts(facts, after_eb, atoms, profile)
    delivery_qc["faststart_atoms"] = atoms
    delivery_qc["post_norm_full_decode"] = bool(post_decode_ok)
    delivery_qc["duration_delta_s"] = delta_post
    if not post_decode_ok:
        delivery_qc["state"] = "FAIL"

    hard_vq = bool(profile["visual_qc"]["hard_gate"])
    if facts["width"] > facts["height"]:
        sample_w, sample_h = 320, 180
    else:
        sample_w, sample_h = 180, 320
    fcmd = [
        shutil.which("ffmpeg") or "ffmpeg",
        "-v", "error", "-nostdin", "-i", str(candidate),
        "-vf", f"fps=5,scale={sample_w}:{sample_h}:flags=area",
        "-pix_fmt", "rgb24", "-f", "rawvideo", "-",
    ]
    rf = run(fcmd, timeout=180, text=False)
    visual_qc = None
    if rf.returncode == 0 and isinstance(rf.stdout, (bytes, bytearray)) and rf.stdout:
        frame_sz = sample_w * sample_h * 3
        raw_bytes = bytes(rf.stdout)
        n_frames = min(len(raw_bytes) // frame_sz, 1500)
        frames = [raw_bytes[i * frame_sz:(i + 1) * frame_sz] for i in range(n_frames)]
        times = [round(i / 5.0, 3) for i in range(len(frames))]
        if n_frames >= 2:
            visual_qc = _mcq.analyze_frame_series(
                frames, sample_w, sample_h, times, profile, channels=3)
    if visual_qc is None:
        visual_qc = {
            "state": "NOT_RUN", "hard_gate": hard_vq, "metrics": None,
            "reason": f"frame sampling produced no measurable series rc={rf.returncode}",
        }

    report = {
        "schema": "contentops.v2-candidate-qc/v1",
        "state": _overall_candidate_state(audio_qc, delivery_qc, visual_qc),
        "facts": facts,
        "pre_duration_delta_s": delta_pre,
        "duration_delta_s": delta_post,
        "audio_qc": audio_qc,
        "delivery_qc": delivery_qc,
        "visual_qc": visual_qc,
    }
    _atomic_json(work_dir / "candidate-qc.json", report)
    return report


def load_account_dna_for_project(project: Path) -> dict | None:
    """Account DNA named by ``project.yaml`` ``account_slug`` (read-only).

    Parses ``project.yaml`` without requiring PyYAML (scalar line scan fallback),
    then loads ``config/accounts/<slug>.json``. Returns ``None`` when the
    project declares no valid known account slug.
    """
    path = Path(project) / "project.yaml"
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8", errors="replace")
    slug = ""
    try:
        import yaml

        document = yaml.safe_load(text)
        if isinstance(document, dict):
            slug = str(
                document.get("account_slug") or document.get("account_id") or ""
            ).strip()
    except Exception:  # noqa: BLE001 - fall back to the scalar line scan
        slug = ""
    if not slug:
        for line in text.splitlines():
            if line.strip().startswith("account_slug:"):
                slug = line.split(":", 1)[1].strip().strip("'\"")
                break
    if not slug or "/" in slug or "\\" in slug or slug.startswith("."):
        return None
    dna_path = REPO_ROOT / "config" / "accounts" / f"{slug}.json"
    if not dna_path.is_file():
        return None
    try:
        payload = json.loads(dna_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _render_v2_candidate(
    project: Path,
    *,
    slug: str,
    script_path: Path | None = None,
    assets_dir: Path | None = None,
    narration_audio: Path | None = None,
    narration_fn=None,
    asr_fn=None,
    bgm_audio: Path | None = None,
    workers: int = 2,
    quality: str = "looks",
    allow_short_for_smoke: bool = False,
    voice: str | None = None,
    narration_model: str | None = None,
    allow_temporary_voice: bool = False,
    allow_unaligned_slots: bool = False,
    asr_credential_loader=None,
    asr_transport_opener=None,
) -> dict:
    """Script -> narration -> ASR -> plan -> composition -> HyperFrames check -> render.

    Work-directory stage only: the rendered candidate lands at
    ``work/v2-candidate.mp4``. It never writes ``final/`` and never writes the
    final compose receipt.
    """
    project = Path(project)
    profile = load_master_chain_profile()
    assert_master_chain_backend(ENGINE, version=ENGINE_VERSION)
    script_file = Path(script_path) if script_path else project / "script" / "script.json"
    script_doc = json.loads(script_file.read_text(encoding="utf-8"))
    lines = list(script_doc.get("lines") or [])
    if not lines:
        raise RuntimeError(f"V2_SCRIPT_EMPTY: {script_file}")

    assets_by_id, asset_map = _resolve_assets(project, assets_dir)
    account_dna = load_account_dna_for_project(project)
    canvas = resolve_canvas(account_dna=account_dna, script_doc=script_doc)

    work_dir = project / "work" / "narration-v2"
    line_timings_s = None
    timing_source = None
    temporary_voice = False
    resolved_voice = (str(voice).strip() or None) if voice else None
    resolved_model = (
        (str(narration_model).strip() or None) if narration_model else None)
    if narration_audio:
        narration = Path(narration_audio)
        tts_source = "given"
        total = _probe_duration(narration)
    elif narration_fn is not None:
        narration = Path(narration_fn(lines, work_dir))
        tts_source = "injected"
        total = _probe_duration(narration)
    else:
        dna_voice, dna_model = _audio.resolve_dna_voice(account_dna or {})
        resolved_voice = resolved_voice or dna_voice
        resolved_model = resolved_model or dna_model
        narrated = _audio.build_line_narration(
            lines, voice=resolved_voice, model=resolved_model,
            work_dir=work_dir, allow_temporary_voice=allow_temporary_voice)
        narration = Path(narrated["narration_path"])
        total = float(narrated["total_duration_s"])
        line_timings_s = list(narrated["line_timings"])
        timing_source = "line-duration"
        temporary_voice = bool(narrated.get("temporary_voice"))
        tts_source = str(narrated.get("source") or "minimax-mplan-per-line")
    if total < MIN_TOTAL_S and not allow_short_for_smoke:
        raise RuntimeError(
            f"V2_NARRATION_TOO_SHORT: {total}s < {MIN_TOTAL_S}s minimum")

    if asr_fn is not None:
        segments = _norm_segments(asr_fn(narration))
        asr_source = "injected"
    else:
        segments = _audio.transcribe_words_authorized(
            project, narration,
            credential_loader=asr_credential_loader,
            transport_opener=asr_transport_opener,
            allow_live_transport=True,
        )
        asr_source = "minimax-asr-1.0-policy-authorized"
    raw_caption = _ct.build_caption_track(segments)

    if line_timings_s is None:
        try:
            line_timings_s = _audio.align_lines_to_words(
                lines, segments, total_duration_s=total)
            timing_source = "asr-aligned"
        except Exception as exc:  # noqa: BLE001 - only alignment failure falls back
            if (getattr(exc, "code", None) != "V2_ASR_LINE_ALIGN_FAILED"
                    or not allow_unaligned_slots):
                raise
            line_timings_s = None
            timing_source = "length-ratio-fallback"

    if line_timings_s is not None:
        plan = plan_scenes(lines, line_slots_s=None, assets_by_id=assets_by_id,
                           total_duration_s=total, caption_track=raw_caption,
                           line_timings_s=line_timings_s,
                           account_dna=account_dna, canvas=canvas)
    else:
        slots = _slots_by_length(lines, total)
        plan = plan_scenes(lines, line_slots_s=slots, assets_by_id=assets_by_id,
                           total_duration_s=total, caption_track=raw_caption,
                           account_dna=account_dna, canvas=canvas)
    # Scope cues to scene boundaries so no cue bleeds across adjacent shots;
    # the same object feeds build_composition and caption-track.json (#585).
    caption = scope_caption_track_to_scenes(raw_caption, plan["scenes"])
    timing_summary = [
        {"start_s": s["start_s"], "end_s": s["end_s"], "duration_s": s["duration_s"]}
        for s in plan["scenes"]
    ]
    custom_templates = load_custom_scene_templates(project, plan)
    comp_dir = project / "work" / "v2-composition"
    build_composition(
        plan, caption_track=caption, narration_rel=str(narration),
        total_duration_s=total, out_dir=comp_dir, repo_root=REPO_ROOT,
        bgm_rel=str(bgm_audio) if bgm_audio else None,
        work_assets_src_dir=project, asset_map=asset_map,
        scene_templates_map=custom_templates or None,
        account_dna=account_dna,
        project_dir=project,
    )

    check = hyperframes_render.run_check(comp_dir, repo_root=REPO_ROOT)
    if check.get("state") != "OK":
        _atomic_json(project / "receipts" / "compose-v2-check.json", check)
        findings = check.get("findings") or check.get("output_tail") or ""
        raise RuntimeError(f"HF_CHECK_BLOCKED: {str(findings)[-500:]}")

    candidate = project / "work" / "v2-candidate.mp4"
    render_receipt = hyperframes_render.render_composition(
        comp_dir, candidate, repo_root=REPO_ROOT, fps=FPS, quality=quality,
        workers=workers, allow_final=False, timeout=1200,
    )
    return {
        "profile": profile,
        "script_doc": script_doc,
        "narration": narration,
        "tts_source": tts_source,
        "asr_source": asr_source,
        "timing_source": timing_source,
        "line_timings_s": timing_summary,
        "voice": resolved_voice,
        "narration_model": resolved_model,
        "temporary_voice": bool(temporary_voice),
        "total": total,
        "plan": plan,
        "caption": caption,
        "comp_dir": comp_dir,
        "account_dna": account_dna,
        "candidate": candidate,
        "render_receipt": render_receipt,
    }


def prepare_v2_candidate(
    project: Path,
    *,
    slug: str | None = None,
    script_path: Path | None = None,
    assets_dir: Path | None = None,
    narration_audio: Path | None = None,
    narration_fn=None,
    asr_fn=None,
    bgm_audio: Path | None = None,
    workers: int = 2,
    quality: str = "looks",
    allow_short_for_smoke: bool = False,
    voice: str | None = None,
    narration_model: str | None = None,
    allow_temporary_voice: bool = False,
    allow_unaligned_slots: bool = False,
    asr_credential_loader=None,
    asr_transport_opener=None,
    output: Path | None = None,
) -> dict:
    """Render and master-chain-QC a v2 candidate on an exact work/ staging file.

    The staged file is byte-identical to what a caller may later promote. When
    ``output`` is given the staged file lands there (e.g.
    ``work/v2-preview/<slug>.mp4``); otherwise it is
    ``work/v2-qc/.staging-<pid>.mp4``. This function never writes ``final/``
    and never writes ``receipts/compose-v2.json``. It returns the staged
    candidate path, the built storyboard document and the compose receipt draft.
    """
    project = Path(project)
    slug = slug or project.name
    built = _render_v2_candidate(
        project, slug=slug, script_path=script_path, assets_dir=assets_dir,
        narration_audio=narration_audio, narration_fn=narration_fn, asr_fn=asr_fn,
        bgm_audio=bgm_audio, workers=workers, quality=quality,
        allow_short_for_smoke=allow_short_for_smoke, voice=voice,
        narration_model=narration_model, allow_temporary_voice=allow_temporary_voice,
        allow_unaligned_slots=allow_unaligned_slots,
        asr_credential_loader=asr_credential_loader,
        asr_transport_opener=asr_transport_opener,
    )
    profile = built["profile"]
    total = built["total"]
    staged = (Path(output) if output is not None
              else project / "work" / "v2-qc" / f".staging-{os.getpid()}.mp4")
    staged.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(built["candidate"], staged)
    try:
        qc_report = normalize_and_qc_candidate(
            staged, work_dir=staged.parent, total_duration_s=total, profile=profile)
        if qc_report.get("state") != "PASS":
            raise RuntimeError(
                "V2_MASTER_QC_BLOCKED: "
                + json.dumps(qc_report.get("delivery_qc") or qc_report,
                             ensure_ascii=False)[:500])
        facts = qc_report.get("facts") or _probe_media_facts(staged)
        delta = round(abs(float(facts["duration_s"]) - total), 3)
        if delta > float(profile["delivery"].get("duration_tolerance_s", DURATION_TOLERANCE_S)):
            raise RuntimeError(f"V2_DURATION_MISMATCH: delta {delta}s")
        # Re-validate profile right before promotion + receipt write (#575)
        fresh_profile = load_master_chain_profile()
        if profile_sha256(fresh_profile) != profile_sha256(profile):
            raise MasterChainProfileError(
                "MASTER_CHAIN_PROFILE_STALE",
                "master_chain profile changed during compose; refusing promotion")
        staged_sha = _sha256_file(staged)
    except Exception as exc:
        if staged.exists() and staged != built["candidate"]:
            try:
                staged.unlink()
            except OSError:
                pass
        _atomic_json(project / "receipts" / "compose-v2-qc-failed.json", {
            "schema": "contentops.v2-qc-failed/v1",
            "state": "FAILED",
            "error": f"{type(exc).__name__}: {exc}",
            "output": _rel(staged, project),
            "promoted": False,
            "production_ready": False,
            "publish_authorized": False,
        })
        raise

    storyboard = build_storyboard_from_plan(
        built["plan"], account_dna=built["account_dna"], total_duration_s=total,
        narration_rel=_rel(built["narration"], project))
    comp_dir = built["comp_dir"]
    receipt = {
        "schema": SCHEMA,
        "engine": ENGINE,
        "engine_version": ENGINE_VERSION,
        "master_chain_schema": profile["schema"],
        "master_chain_contract_version": profile["contract_version"],
        "master_chain_profile_sha256": profile_sha256(profile),
        "project": project.name,
        "slug": slug,
        "narration": _rel(built["narration"], project),
        "tts_source": built["tts_source"],
        "asr_source": built["asr_source"],
        "timing_source": built["timing_source"],
        "line_timings_s": built["line_timings_s"],
        "voice": built["voice"],
        "narration_model": built["narration_model"],
        "temporary_voice": bool(built["temporary_voice"]),
        "total_duration_s": total,
        "scene_count": len(built["plan"]["scenes"]),
        "caption_cue_count": built["caption"]["cue_count"],
        "composition_dir": _rel(comp_dir, project),
        "composition_inputs_sha256": _composition_inputs_sha256(comp_dir),
        "output": None,
        "output_sha256": staged_sha,
        "staged_qc_sha256": staged_sha,
        "width": facts["width"],
        "height": facts["height"],
        "duration_s": facts["duration_s"],
        "duration_delta_s": delta,
        "fps": FPS,
        "video": {
            "codec": facts.get("codec"),
            "pix_fmt": facts.get("pix_fmt"),
            "color_space": facts.get("color_space"),
            "color_primaries": facts.get("color_primaries"),
            "color_transfer": facts.get("color_transfer"),
            "has_audio": bool(facts.get("has_audio")),
        },
        "audio_qc": qc_report.get("audio_qc"),
        "delivery_qc": qc_report.get("delivery_qc"),
        "visual_qc": qc_report.get("visual_qc"),
        "render": {
            "pre_normalization_output_sha256": built["render_receipt"].get("output_sha256"),
            **{k: built["render_receipt"].get(k) for k in ("duration_s", "quality", "workers")},
        },
        "production_ready": False,
        "publish_authorized": False,
        "duration_policy_check": duration_policy_check(total, built["account_dna"]),
        "easel_used": False,
        "ass_subtitle_burn_used": False,
        "human_review": "PENDING_HUMAN_REVIEW",
    }
    return {
        "slug": slug,
        "candidate": staged,
        "staged_sha256": staged_sha,
        "storyboard": storyboard,
        "plan": built["plan"],
        "receipt": receipt,
        "facts": facts,
        "total_duration_s": total,
        "profile_sha256": profile_sha256(profile),
        "account_dna": built["account_dna"],
        "narration": built["narration"],
    }


def compose_project_v2(
    project: Path,
    *,
    slug: str | None = None,
    script_path: Path | None = None,
    assets_dir: Path | None = None,
    narration_audio: Path | None = None,
    narration_fn=None,
    asr_fn=None,
    bgm_audio: Path | None = None,
    workers: int = 2,
    quality: str = "looks",
    allow_short_for_smoke: bool = False,
    voice: str | None = None,
    narration_model: str | None = None,
    allow_temporary_voice: bool = False,
    allow_unaligned_slots: bool = False,
    asr_credential_loader=None,
    asr_transport_opener=None,
    output: Path | None = None,
) -> dict:
    """Prepare one v2 master-chain candidate under ``work/`` (candidate-only).

    Candidate-only; formal ``final/`` promotion is exclusively
    :func:`contentops.workflow.video_production.produce_video_v2` inside the
    transaction lock. This function never writes or replaces anything under
    ``final/`` and never writes ``receipts/compose-v2.json`` (the formal
    compose receipt is written only by the unified producer).

    Order: script -> narration (given / injected / per-line subscription TTS
    using the DNA voice and model) -> measured line timings (exact for TTS,
    ASR-word aligned for given/injected audio; proportional fallback only with
    ``allow_unaligned_slots=True``) -> ASR word timestamps (injected or
    policy-authorized subscription ``asr-1.0``; ``asr_credential_loader`` and
    ``asr_transport_opener`` pass test seams straight through to
    :func:`contentops.media.v2_audio_pipeline.transcribe_words_authorized`,
    which only uses them after the signed policy and grant succeed) ->
    caption track -> scene plan -> composition build -> pinned HyperFrames
    ``check`` gate (fail closed) -> render candidate -> full-decode + ffprobe
    validation and master-chain QC on the staged candidate.

    The returned candidate receipt carries ``output`` (staging path relative to
    the project, ``work/v2-candidates/<slug>-candidate.mp4`` by default),
    ``candidate_sha256``/``output_sha256``, ``composition_inputs_sha256``,
    ``storyboard``, ``plan``, ``line_timings_s``, ``promoted: false`` and
    ``state: "CANDIDATE_PREPARED"``; ``production_ready`` and
    ``publish_authorized`` are always false.
    """
    project = Path(project)
    slug = slug or project.name
    candidate = (Path(output) if output is not None else
                 project / "work" / "v2-candidates" / f"{slug}-candidate.mp4")
    prepared = prepare_v2_candidate(
        project, slug=slug, script_path=script_path, assets_dir=assets_dir,
        narration_audio=narration_audio, narration_fn=narration_fn, asr_fn=asr_fn,
        bgm_audio=bgm_audio, workers=workers, quality=quality,
        allow_short_for_smoke=allow_short_for_smoke, voice=voice,
        narration_model=narration_model, allow_temporary_voice=allow_temporary_voice,
        allow_unaligned_slots=allow_unaligned_slots,
        asr_credential_loader=asr_credential_loader,
        asr_transport_opener=asr_transport_opener,
        output=candidate,
    )
    staged = prepared["candidate"]
    staged_sha = prepared["staged_sha256"]
    return {
        **prepared["receipt"],
        "output": _rel(staged, project),
        "output_sha256": staged_sha,
        "candidate_sha256": staged_sha,
        "storyboard": prepared["storyboard"],
        "plan": prepared["plan"],
        "promoted": False,
        "state": "CANDIDATE_PREPARED",
        "production_ready": False,
        "publish_authorized": False,
    }
