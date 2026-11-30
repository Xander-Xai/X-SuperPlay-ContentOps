#!/usr/bin/env python3
"""Token-unified Manim scenes for ContentOps (`TokenizedScene` + capability slots).

Every scene inherits :class:`TokenizedScene`, which:
1. Loads ``config/design_tokens.json`` merged with account DNA overrides
   (``config/accounts/<account_slug>.json``) at startup.
2. Enforces the anti-black-background hard constraint: refuses ``#000000`` /
   missing canvas colors and paints the full 1080x1920 9:16 editorial canvas +
   subtle architectural grid matching HyperFrames templates.
3. Enforces Douyin safe-zone margins (top=120px, left=64px, right=160px,
   bottom=360px + subtitle clearance) and unified CJK/Mono typography via Pango.
4. Allocates animation ``run_time`` dynamically from ``duration_ms`` and tracks
   elapsed timeline time so FFprobe drift stays <= 1 frame at 30fps with no
   continuous > 4s static hold.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import manimpango
from manim import (
    DOWN,
    LEFT,
    RIGHT,
    UP,
    Arrow,
    Axes,
    Create,
    Dot,
    FadeIn,
    FadeOut,
    GrowArrow,
    Line,
    Rectangle,
    RoundedRectangle,
    Scene,
    Text,
    VGroup,
    config,
)

ROOT = Path(__file__).resolve().parents[1]
DESIGN_TOKENS_PATH = ROOT / "config" / "design_tokens.json"
ACCOUNTS_DIR = ROOT / "config" / "accounts"

# True 9:16 portrait logical frame matching 1080x1920 pixels.
config.frame_height = 8.0
config.frame_width = 8.0 * (1080.0 / 1920.0)  # 4.5

PROPS_ENV = "CONTENTOPS_MANIM_PROPS"
_FORBIDDEN_BLACK = frozenset({"#000000", "#000", "BLACK", "#010101"})


def _load_props() -> Dict[str, Any]:
    raw = os.environ.get(PROPS_ENV)
    if not raw:
        raise RuntimeError(f"{PROPS_ENV} is not set; refusing to render an unbound scene")
    payload = json.loads(Path(raw).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise RuntimeError("manim props file must contain a JSON object")
    return payload


def _hex(value: Any, fallback: str) -> str:
    text = str(value or "").strip()
    if text.startswith("#") and len(text) == 7:
        return text.upper()
    return fallback.upper()


def resolve_account_design_tokens(
    account_slug: str,
    props: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Load ``config/design_tokens.json`` merged with account DNA overrides."""
    tokens_doc: Dict[str, Any] = {}
    if DESIGN_TOKENS_PATH.is_file():
        tokens_doc = json.loads(DESIGN_TOKENS_PATH.read_text(encoding="utf-8"))

    base_pal = dict(tokens_doc.get("palette") or {})
    acct_override = dict((((tokens_doc.get("account_overrides") or {}).get(account_slug)) or {}).get("palette") or {})
    dna_pal: Dict[str, Any] = {}
    dna_path = ACCOUNTS_DIR / f"{account_slug}.json"
    if dna_path.is_file():
        dna_doc = json.loads(dna_path.read_text(encoding="utf-8"))
        dna_pal = dict(((dna_doc.get("brand") or {}).get("palette")) or {})

    # props["palette"] may come from animation_backend.palette_from_dna (already merged)
    prop_pal = dict((props or {}).get("palette") or {})
    prop_dt = dict((props or {}).get("design_tokens") or {})
    prop_dt_pal = dict(prop_dt.get("palette") or {})
    req_theme = str(prop_dt.get("theme") or (props or {}).get("theme") or "").strip() or None
    if req_theme and req_theme in (tokens_doc.get("themes") or {}):
        theme_pal = dict((tokens_doc["themes"][req_theme].get("palette")) or {})
        bg = _hex(theme_pal.get("base") or theme_pal.get("background"), "#2E2F31")
        if bg in _FORBIDDEN_BLACK:
            raise RuntimeError(f"forbidden pure-black background {bg!r}; TokenizedScene requires non-black design tokens")
        palette = {
            "bg": bg,
            "surface": _hex(theme_pal.get("surface"), "#393B3F"),
            "ink": _hex(theme_pal.get("ink"), "#F8FAFC"),
            "muted": _hex(theme_pal.get("muted"), "#B8C0CC"),
            "accent": _hex(theme_pal.get("accent"), "#FACC15"),
            "accent2": _hex(theme_pal.get("accent2"), "#34D399"),
            "problem": _hex(theme_pal.get("problem"), "#FB7185"),
        }
    else:
        # Precedence: design_tokens base < account_overrides < dna brand.palette < explicit prop overrides
        bg = _hex(
            dna_pal.get("base")
            or acct_override.get("background")
            or prop_dt_pal.get("base")
            or prop_dt_pal.get("background")
            or prop_pal.get("bg")
            or base_pal.get("background"),
            "#E9EDEF",
        )
        if bg in _FORBIDDEN_BLACK:
            raise RuntimeError(f"forbidden pure-black background {bg!r}; TokenizedScene requires non-black design tokens")

        palette = {
            "bg": bg,
            "surface": _hex(acct_override.get("surface") or dna_pal.get("surface") or prop_pal.get("surface") or base_pal.get("surface"), "#FFFFFF"),
            "ink": _hex(acct_override.get("ink") or dna_pal.get("ink") or prop_pal.get("ink") or base_pal.get("ink"), "#18181B"),
            "muted": _hex(acct_override.get("muted") or dna_pal.get("muted") or prop_pal.get("sub") or base_pal.get("muted"), "#5C6970"),
            "accent": _hex(acct_override.get("accent") or dna_pal.get("accent") or prop_pal.get("accent") or base_pal.get("accent"), "#157F8B"),
            "accent2": _hex(acct_override.get("accent2") or dna_pal.get("accent2") or prop_pal.get("accent2") or base_pal.get("accent2"), "#157F8B"),
            "problem": _hex(acct_override.get("problem") or dna_pal.get("problem") or base_pal.get("problem"), "#C84D42"),
        }

    safe_douyin = dict(((tokens_doc.get("safe_zones") or {}).get("douyin")) or {})
    safe_zone = {
        "width_px": int(safe_douyin.get("width_px") or 1080),
        "height_px": int(safe_douyin.get("height_px") or 1920),
        "top_px": int(safe_douyin.get("top_px") or 120),
        "left_px": int(safe_douyin.get("left_px") or 64),
        "right_px": int(safe_douyin.get("right_px") or 160),
        "bottom_px": int(safe_douyin.get("bottom_px") or 360),
        "subtitle_bottom_px": int(safe_douyin.get("subtitle_bottom_px") or 360),
    }

    typography = dict(tokens_doc.get("typography") or {})
    return {
        "account_slug": account_slug,
        "palette": palette,
        "safe_zone": safe_zone,
        "typography": typography,
    }


def _resolve_pango_font(preferred: Optional[str] = None, *, mono: bool = False) -> str:
    try:
        installed = set(manimpango.list_fonts())
    except Exception:
        installed = set()
    if mono:
        candidates = ["Cascadia Mono", "Consolas", "JetBrains Mono", "Courier New"]
    else:
        candidates = [
            *( [preferred] if preferred else [] ),
            "Noto Sans SC",
            "Microsoft YaHei",
            "Microsoft YaHei UI",
            "SimHei",
            "PingFang SC",
        ]
    for name in candidates:
        if name and (not installed or name in installed):
            return name
    return "Microsoft YaHei" if not mono else "Consolas"


class TokenizedScene(Scene):
    """Shared base scene binding `design_tokens.json`, safe zones, and exact ms timing."""

    def setup_tokens(self) -> Dict[str, Any]:
        self.props: Dict[str, Any] = _load_props()
        account_slug = str(self.props.get("account_slug") or self.props.get("account_id") or "x-superplay-future-intelligence")
        bundle = resolve_account_design_tokens(account_slug, self.props)
        self.tokens = bundle["palette"]
        self.safe_zone_px = bundle["safe_zone"]
        self.sans_font = _resolve_pango_font(str(self.props.get("font") or "Noto Sans SC"))
        self.mono_font = _resolve_pango_font(mono=True)

        # Convert pixel safe-zone into Manim logical portrait units (4.5 x 8.0)
        px_u = config.frame_height / float(self.safe_zone_px["height_px"])
        self.safe_left_x = -config.frame_width / 2.0 + self.safe_zone_px["left_px"] * px_u
        self.safe_right_x = config.frame_width / 2.0 - self.safe_zone_px["right_px"] * px_u
        self.safe_top_y = config.frame_height / 2.0 - self.safe_zone_px["top_px"] * px_u
        # Keep main visuals cleanly above the burned-in subtitle band (~360px + 130px cue height)
        self.safe_bottom_y = -config.frame_height / 2.0 + (self.safe_zone_px["subtitle_bottom_px"] + 135) * px_u
        self.safe_width = max(2.8, self.safe_right_x - self.safe_left_x)
        self.safe_center_x = (self.safe_left_x + self.safe_right_x) / 2.0

        dur_ms = int(self.props.get("duration_ms") or round(float(self.props.get("duration_s") or 4.0) * 1000.0))
        self.target_duration_s = max(0.5, dur_ms / 1000.0)
        self._elapsed_s = 0.0
        self.words: List[Dict[str, Any]] = list(self.props.get("word_timestamps") or [])

        # Anti-black-background constraint: enforce paper/slate token on camera & full canvas
        bg_hex = self.tokens["bg"]
        if bg_hex in _FORBIDDEN_BLACK:
            raise RuntimeError(f"forbidden pure-black background color: {bg_hex}")
        self.camera.background_color = bg_hex

        canvas = Rectangle(
            width=config.frame_width + 0.04,
            height=config.frame_height + 0.04,
            fill_color=bg_hex,
            fill_opacity=1.0,
            stroke_width=0,
        )
        canvas.set_z_index(-100)
        self.add(canvas)

        # Subtle architectural hairline grid matching HyperFrames .optical-grid-svg
        grid_group = VGroup()
        step = 0.45
        x = -config.frame_width / 2.0
        while x <= config.frame_width / 2.0 + 0.01:
            grid_group.add(Line(
                [x, -config.frame_height / 2.0, 0],
                [x, config.frame_height / 2.0, 0],
                stroke_color=self.tokens["ink"],
                stroke_opacity=0.045,
                stroke_width=0.6,
            ))
            x += step
        y = -config.frame_height / 2.0
        while y <= config.frame_height / 2.0 + 0.01:
            grid_group.add(Line(
                [-config.frame_width / 2.0, y, 0],
                [config.frame_width / 2.0, y, 0],
                stroke_color=self.tokens["ink"],
                stroke_opacity=0.045,
                stroke_width=0.6,
            ))
            y += step
        grid_group.set_z_index(-90)
        self.add(grid_group)

        # Top telemetry progress track + active pulse dot (ensures continuous live feel)
        track_y = self.safe_top_y + 0.14
        self._progress_track = Rectangle(
            width=self.safe_width,
            height=0.03,
            fill_color=self.tokens["ink"],
            fill_opacity=0.10,
            stroke_width=0,
        ).move_to([self.safe_center_x, track_y, 0])
        self._progress_dot = Dot(
            point=[self.safe_left_x + 0.08, track_y + 0.22, 0],
            radius=0.045,
            color=self.tokens["accent"],
        )
        kicker_txt = str(self.props.get("kicker") or account_slug).upper()
        tag_txt = str(self.props.get("tag") or self.props.get("beat_type") or "MANIM").upper()
        tag_is_ascii = all(ord(ch) < 128 for ch in tag_txt)
        tag_lbl = Text(
            tag_txt[:18],
            font=self.mono_font if tag_is_ascii else self.sans_font,
            font_size=12,
            color=self.tokens["accent"],
        )
        max_tag_w = self.safe_width * 0.34
        if tag_lbl.width > max_tag_w and tag_lbl.width > 0:
            tag_lbl.scale(max_tag_w / tag_lbl.width)
        tag_lbl.move_to([self.safe_right_x - tag_lbl.width / 2.0, track_y + 0.22, 0])

        kicker_is_ascii = all(ord(ch) < 128 for ch in kicker_txt)
        kicker_lbl = Text(
            kicker_txt[:28],
            font=self.mono_font if kicker_is_ascii else self.sans_font,
            font_size=11,
            color=self.tokens["muted"],
        )
        max_kicker_w = max(0.8, self.safe_width - tag_lbl.width - 0.36)
        if kicker_lbl.width > max_kicker_w and kicker_lbl.width > 0:
            kicker_lbl.scale(max_kicker_w / kicker_lbl.width)
        kicker_lbl.next_to(self._progress_dot, RIGHT, buff=0.10)
        self.add(self._progress_track, self._progress_dot, kicker_lbl, tag_lbl)

        self._progress_bar = Rectangle(
            width=0.04,
            height=0.035,
            fill_color=self.tokens["accent"],
            fill_opacity=0.95,
            stroke_width=0,
        )
        self._progress_bar.move_to([self.safe_left_x + 0.02, track_y, 0])
        self.add(self._progress_bar)
        return self.props

    def _fit_safe(self, mobject, max_w: Optional[float] = None, max_h: Optional[float] = None):
        w_limit = max_w if max_w is not None else self.safe_width
        if mobject.width > w_limit and mobject.width > 0:
            mobject.scale(w_limit / mobject.width)
        if max_h is not None and mobject.height > max_h and mobject.height > 0:
            mobject.scale(max_h / mobject.height)
        return mobject

    def play_timed(self, *animations, run_time: float) -> None:
        rt = max(0.05, float(run_time))
        remaining = self.target_duration_s - self._elapsed_s
        if remaining <= 0.04:
            return
        if rt > remaining:
            rt = remaining
        self.play(*animations, run_time=rt)
        self._elapsed_s += rt
        frac = min(1.0, max(0.02, self._elapsed_s / self.target_duration_s))
        target_w = max(0.04, self.safe_width * frac)
        self._progress_bar.stretch_to_fit_width(target_w, about_edge=LEFT)
        self._progress_bar.move_to([self.safe_left_x + target_w / 2.0, self._progress_track.get_y(), 0])

    def wait_timed(self, duration_s: float) -> None:
        dt = float(duration_s)
        if dt <= 0.02:
            return
        remaining = self.target_duration_s - self._elapsed_s
        dt = min(dt, remaining)
        if dt <= 0.02:
            return
        self.wait(dt)
        self._elapsed_s += dt

    def _sub_beat_anchors_s(self) -> List[Dict[str, Any]]:
        raw = self.props.get("sub_beats") or []
        out: List[Dict[str, Any]] = []
        for idx, item in enumerate(raw):
            if not isinstance(item, dict):
                continue
            at_ms = item.get("at_ms")
            if at_ms is None:
                continue
            out.append({
                "at_s": max(0.0, float(at_ms) / 1000.0),
                "action": str(item.get("action") or "highlight").lower(),
                "target_index": int(item.get("target_index", idx)),
            })
        out.sort(key=lambda r: r["at_s"])
        return out

    def play_sub_beat_highlights(self, boxes: Sequence[Any], *, base_stroke_width: float = 1.3) -> None:
        """Advance mid-canvas focus/highlight animations at each declared sub_beat time anchor."""
        if not boxes:
            return
        anchors = self._sub_beat_anchors_s()
        if not anchors:
            for idx, box in enumerate(boxes):
                rem = self.target_duration_s - self._elapsed_s
                if rem <= 0.35:
                    break
                walk_dt = min(1.4, max(0.35, rem / max(1, len(boxes) - idx) * 0.72))
                self.play_timed(
                    box.animate.set_stroke(self.tokens["accent"], opacity=1.0, width=2.8),
                    run_time=walk_dt * 0.55,
                )
                if idx < len(boxes) - 1:
                    self.play_timed(
                        box.animate.set_stroke(self.tokens["ink"], opacity=0.22, width=base_stroke_width),
                        run_time=walk_dt * 0.45,
                    )
            return

        for sb in anchors:
            rem = self.target_duration_s - self._elapsed_s
            if rem <= 0.30:
                break
            wait_gap = sb["at_s"] - self._elapsed_s
            if wait_gap > 0.05:
                self.wait_timed(min(wait_gap, max(0.0, rem - 0.35)))
            rem = self.target_duration_s - self._elapsed_s
            if rem <= 0.25:
                break
            t_idx = sb["target_index"] % len(boxes)
            target_box = boxes[t_idx]
            pulse_rt = min(0.85, max(0.28, rem * 0.45))
            anims = [target_box.animate.set_stroke(self.tokens["accent"], opacity=1.0, width=3.0).scale(1.02)]
            for other_i, other_box in enumerate(boxes):
                if other_i != t_idx:
                    anims.append(other_box.animate.set_stroke(self.tokens["ink"], opacity=0.22, width=base_stroke_width))
            self.play_timed(*anims, run_time=pulse_rt * 0.55)
            self.play_timed(target_box.animate.scale(1.0 / 1.02), run_time=pulse_rt * 0.45)

    def finish_to_duration(self) -> None:
        rem = self.target_duration_s - self._elapsed_s
        if rem > 0.02:
            self.wait_timed(rem)

    def word_time_s(self, keyword: str, default_s: float = 0.0, *, min_s: float = 0.0) -> float:
        """Resolve beat-relative timestamp (seconds) for a spoken keyword from word_timestamps."""
        needle = str(keyword or "").strip().lower()
        if not needle or not self.words:
            return max(min_s, float(default_s))
        min_ms = int(round(min_s * 1000.0))
        # Exact/substring single-token match first
        for item in self.words:
            ws = int(item.get("start_ms") or 0)
            w = str(item.get("word") or "").strip().lower()
            if ws >= min_ms and w and (needle in w or w in needle):
                return ws / 1000.0
        # Sliding concatenation match across adjacent words
        buf = ""
        starts: List[int] = []
        for item in self.words:
            ws = int(item.get("start_ms") or 0)
            if ws < min_ms:
                continue
            w = str(item.get("word") or "").strip().lower()
            if not w:
                continue
            start_pos = len(buf)
            buf += w
            starts.extend([ws] * len(w))
            idx = buf.find(needle)
            if idx != -1 and idx < len(starts):
                return starts[idx] / 1000.0
        return max(min_s, float(default_s))

    def wait_until_s(self, target_s: float) -> None:
        """Advance timeline cleanly to ``target_s`` without exceeding total beat duration."""
        gap = min(float(target_s), self.target_duration_s - 0.05) - self._elapsed_s
        if gap > 0.04:
            self.wait_timed(gap)

    @staticmethod
    def ams_tex_template():
        """Return clean AMS TexTemplate (amsmath + amssymb) for fast MathTex rendering."""
        from manim import TexTemplateLibrary

        return TexTemplateLibrary.simple

    def _render_header(self, title_text: str, subtitle_text: str = "") -> float:
        """Render safe-zone title & optional subtitle, returning the y floor below header."""
        y_cursor = self.safe_top_y - 0.34
        title = Text(
            title_text or "原理拆解",
            font=self.sans_font,
            font_size=28,
            weight="BOLD",
            color=self.tokens["ink"],
        )
        self._fit_safe(title, max_w=self.safe_width)
        title.move_to([self.safe_center_x, y_cursor, 0])
        self.play_timed(FadeIn(title, shift=UP * 0.12), run_time=min(0.45, self.target_duration_s * 0.10))
        y_cursor -= (title.height / 2.0 + 0.24)

        if subtitle_text:
            sub = Text(
                subtitle_text[:44],
                font=self.sans_font,
                font_size=17,
                color=self.tokens["muted"],
            )
            self._fit_safe(sub, max_w=self.safe_width)
            sub.move_to([self.safe_center_x, y_cursor, 0])
            self.play_timed(FadeIn(sub), run_time=min(0.32, self.target_duration_s * 0.08))
            y_cursor -= (sub.height / 2.0 + 0.28)
        return y_cursor


class MathFormulaReveal(TokenizedScene):
    """Reveal a trusted formula term-by-term, then its variable explanations."""

    def construct(self) -> None:
        props = self.setup_tokens()
        pal = self.tokens
        y_top = self._render_header(str(props.get("title") or props.get("headline") or "数学示意"))

        terms: List[str] = [str(t) for t in (props.get("terms") or [])]
        variables: List[Dict[str, Any]] = [
            v for v in (props.get("variables") or []) if isinstance(v, dict)
        ]
        avail = max(1.0, self.target_duration_s - self._elapsed_s - 0.35)
        term_time = (avail * 0.55) / max(1, len(terms))
        var_time = (avail * 0.35) / max(1, len(variables))

        limit = self.safe_width - 0.20
        token_mobs: List[Text] = []
        for index, term in enumerate(terms):
            color = pal["accent"] if index == len(terms) - 1 else pal["ink"]
            token = Text(term, font=self.sans_font, font_size=24, color=color)
            if token.width > limit:
                token.scale(limit / token.width)
            token_mobs.append(token)

        rows: List[List[Text]] = []
        current: List[Text] = []
        current_w = 0.0
        for token in token_mobs:
            added = current_w + token.width + (0.1 if current else 0.0)
            if current and added > limit:
                rows.append(current)
                current, current_w = [], 0.0
                added = token.width
            current.append(token)
            current_w = added
        if current:
            rows.append(current)

        y = y_top - 0.45
        for row in rows:
            row_group = VGroup(*row).arrange(RIGHT, buff=0.1)
            row_group.move_to([self.safe_center_x, y, 0])
            y -= 0.65
        for row in rows:
            for token in row:
                self.play_timed(FadeIn(token, shift=UP * 0.15), run_time=max(0.10, term_time))

        legend = VGroup()
        for item in variables:
            symbol = str(item.get("symbol") or "").strip()
            meaning = str(item.get("meaning") or "").strip()
            line = Text(
                f"{symbol} = {meaning}",
                font=self.sans_font,
                font_size=18,
                color=pal["muted"],
            )
            self._fit_safe(line, max_w=self.safe_width - 0.2)
            if legend:
                line.next_to(legend, DOWN, buff=0.26)
            else:
                line.move_to([self.safe_center_x, max(self.safe_bottom_y + 0.8, -1.2), 0])
            self.play_timed(FadeIn(line), run_time=max(0.10, var_time))
            legend.add(line)

        if props.get("testBanner"):
            banner = Text(str(props["testBanner"]), font=self.sans_font, font_size=15, color=pal["muted"])
            self._fit_safe(banner)
            banner.move_to([self.safe_center_x, self.safe_bottom_y + 0.25, 0])
            self.play_timed(FadeIn(banner), run_time=0.25)

        self.finish_to_duration()


class AttentionMatrixFlow(TokenizedScene):
    """Animate a trusted attention matrix and single-direction token flow."""

    def construct(self) -> None:
        props = self.setup_tokens()
        pal = self.tokens
        y_top = self._render_header(str(props.get("title") or props.get("headline") or "注意力权重矩阵"))

        tokens: List[str] = [str(t) for t in (props.get("tokens") or [])]
        matrix: List[List[float]] = [
            [float(cell) for cell in row] for row in (props.get("matrix") or [])
        ]
        labels: List[str] = [str(label) for label in (props.get("labels") or [])]
        avail = max(1.0, self.target_duration_s - self._elapsed_s - 0.35)
        token_time = (avail * 0.30) / max(1, len(tokens))
        cell_time = (avail * 0.55) / max(1, len(matrix) * max(1, len(tokens)))

        n_tokens = max(1, len(tokens))
        box_w = min(0.85, (self.safe_width - 0.16 - 0.10 * (n_tokens - 1)) / n_tokens)
        token_group = VGroup()
        for token in tokens:
            box = RoundedRectangle(
                width=box_w, height=0.48, corner_radius=0.08,
                fill_color=pal["surface"], fill_opacity=1.0,
                stroke_color=pal["accent"], stroke_width=1.5,
            )
            caption = Text(token, font=self.sans_font, font_size=14, color=pal["ink"])
            if caption.width > box_w - 0.08:
                caption.scale((box_w - 0.08) / caption.width)
            if caption.height > 0.32:
                caption.scale(0.32 / caption.height)
            cell = VGroup(box, caption)
            token_group.add(cell)
        token_group.arrange(RIGHT, buff=0.10)
        token_group.move_to([self.safe_center_x, y_top - 0.45, 0])
        for cell in token_group:
            self.play_timed(FadeIn(cell), run_time=max(0.08, token_time))

        cell_w = min(0.80, (self.safe_width - 0.16 - 0.10 * (n_tokens - 1)) / n_tokens)
        grid = VGroup()
        flat_max = max((abs(c) for row in matrix for c in row), default=1.0) or 1.0
        for row in matrix:
            cells = VGroup()
            for value in row:
                ratio = min(1.0, max(0.0, abs(value) / flat_max))
                rect = Rectangle(
                    width=cell_w, height=0.56,
                    fill_color=pal["accent"], fill_opacity=0.14 + 0.66 * ratio,
                    stroke_color=pal["bg"], stroke_width=1,
                )
                txt_color = pal["surface"] if ratio > 0.55 else pal["ink"]
                number = Text(f"{value:.2f}", font=self.mono_font, font_size=12, color=txt_color)
                if number.width > cell_w - 0.06:
                    number.scale((cell_w - 0.06) / number.width)
                cells.add(VGroup(rect, number))
            cells.arrange(RIGHT, buff=0.10)
            grid.add(cells)
        grid.arrange(DOWN, buff=0.12)
        grid.move_to([self.safe_center_x, y_top - 2.25, 0])
        for row_cells in grid:
            for cell in row_cells:
                self.play_timed(FadeIn(cell), run_time=max(0.06, cell_time))

        if labels:
            note = Text("  ".join(labels[:3]), font=self.sans_font, font_size=14, color=pal["muted"])
            self._fit_safe(note)
            note.move_to([self.safe_center_x, self.safe_bottom_y + 0.45, 0])
            self.play_timed(FadeIn(note), run_time=0.25)

        self.finish_to_duration()


class FormulaDerivationScene(TokenizedScene):
    """Step-by-step formula derivation scene (`formula_derivation`)."""

    def _derive_steps(self, props: Dict[str, Any]) -> List[Dict[str, str]]:
        raw_steps = props.get("steps") or []
        out: List[Dict[str, str]] = []
        for idx, item in enumerate(raw_steps[:5]):
            if isinstance(item, dict):
                expr = str(item.get("expr") or item.get("formula") or item.get("title") or f"Step {idx + 1}").strip()
                note = str(item.get("note") or item.get("desc") or "").strip()
                out.append({"expr": expr, "note": note})
            elif str(item).strip():
                out.append({"expr": str(item).strip(), "note": ""})
        if not out and props.get("terms"):
            out.append({"expr": " ".join(str(t) for t in props["terms"]), "note": str(props.get("summary") or "")[:40]})
        if not out and props.get("points"):
            for pt in props["points"][:4]:
                txt = pt.get("text") if isinstance(pt, dict) else str(pt)
                det = pt.get("detail", "") if isinstance(pt, dict) else ""
                if str(txt).strip():
                    out.append({"expr": str(txt).strip(), "note": str(det).strip()})
        if not out:
            out = [
                {"expr": str(props.get("headline") or "核心公式推导"), "note": "输入向量映射"},
                {"expr": "Score = (Q · K^T) / √d_k", "note": "缩放点积消除方差膨胀"},
                {"expr": "Output = softmax(Score) · V", "note": "加权聚合输出语义"},
            ]
        return out

    def construct(self) -> None:
        props = self.setup_tokens()
        pal = self.tokens
        y_top = self._render_header(
            str(props.get("headline") or props.get("title") or "公式分步推导"),
            str(props.get("summary") or "")[:42],
        )

        steps = self._derive_steps(props)
        variables = [v for v in (props.get("variables") or []) if isinstance(v, dict)]
        n_steps = len(steps)
        avail = max(1.2, self.target_duration_s - self._elapsed_s - 0.35)
        # Budget 65% for step cards + arrows, 20% for active highlight walk, 15% for variables/hold
        step_budget = avail * (0.62 if variables else 0.72)
        per_step = step_budget / max(1, n_steps)

        usable_h = max(2.2, (y_top - (self.safe_bottom_y + (0.95 if variables else 0.35))))
        card_h = min(1.02, (usable_h - 0.24 * max(0, n_steps - 1)) / max(1, n_steps))
        card_w = self.safe_width - 0.08
        cards: List[VGroup] = []
        boxes: List[RoundedRectangle] = []

        y_pos = y_top - card_h / 2.0 - 0.12
        for idx, step in enumerate(steps):
            is_final = idx == n_steps - 1
            box = RoundedRectangle(
                width=card_w,
                height=card_h,
                corner_radius=0.12,
                fill_color=pal["surface"],
                fill_opacity=1.0,
                stroke_color=pal["accent"] if is_final else pal["ink"],
                stroke_opacity=1.0 if is_final else 0.20,
                stroke_width=2.2 if is_final else 1.2,
            )
            box.move_to([self.safe_center_x, y_pos, 0])

            badge = Text(
                f"0{idx + 1}",
                font=self.mono_font,
                font_size=13,
                color=pal["accent"],
            )
            badge.move_to([self.safe_left_x + 0.26, y_pos + card_h * 0.22, 0])

            expr = Text(
                step["expr"][:44],
                font=self.mono_font if any(c in step["expr"] for c in "=+*/()·√∑") else self.sans_font,
                font_size=20,
                weight="BOLD",
                color=pal["ink"],
            )
            self._fit_safe(expr, max_w=card_w - 0.72, max_h=card_h * 0.48)
            expr.move_to([self.safe_center_x + 0.10, y_pos + (0.08 if step["note"] else 0.0), 0])

            items = [box, badge, expr]
            if step["note"]:
                note = Text(step["note"][:36], font=self.sans_font, font_size=14, color=pal["muted"])
                self._fit_safe(note, max_w=card_w - 0.72, max_h=card_h * 0.28)
                note.move_to([self.safe_center_x + 0.10, y_pos - card_h * 0.24, 0])
                items.append(note)

            grp = VGroup(*items)
            cards.append(grp)
            boxes.append(box)

            self.play_timed(FadeIn(grp, shift=UP * 0.10), run_time=max(0.25, per_step * 0.68))
            if idx < n_steps - 1:
                arrow = Arrow(
                    start=[self.safe_center_x, y_pos - card_h / 2.0 - 0.02, 0],
                    end=[self.safe_center_x, y_pos - card_h / 2.0 - 0.24, 0],
                    color=pal["accent"],
                    stroke_width=2.5,
                    buff=0,
                    max_tip_length_to_length_ratio=0.35,
                )
                self.play_timed(GrowArrow(arrow), run_time=max(0.15, per_step * 0.32))
            y_pos -= (card_h + 0.26)

        if variables:
            var_line = "   ".join(f"{v.get('symbol', '')}: {v.get('meaning', '')}" for v in variables[:3])
            v_lbl = Text(var_line[:52], font=self.sans_font, font_size=15, color=pal["muted"])
            self._fit_safe(v_lbl)
            v_lbl.move_to([self.safe_center_x, self.safe_bottom_y + 0.42, 0])
            self.play_timed(FadeIn(v_lbl), run_time=min(0.45, avail * 0.10))

        # Walk highlight / sub_beats across steps so long formula segments stay dynamic in main stage
        self.play_sub_beat_highlights(boxes, base_stroke_width=1.2)

        self.finish_to_duration()


class AlgorithmDiagramScene(TokenizedScene):
    """Animated node-and-edge algorithm/architecture pipeline (`algorithm_diagram`)."""

    def _derive_nodes(self, props: Dict[str, Any]) -> List[Dict[str, str]]:
        raw = props.get("nodes") or props.get("steps") or props.get("points") or []
        out: List[Dict[str, str]] = []
        for idx, item in enumerate(raw[:5]):
            if isinstance(item, dict):
                label = str(item.get("label") or item.get("title") or item.get("text") or item.get("id") or f"Node {idx + 1}").strip()
                detail = str(item.get("detail") or item.get("desc") or item.get("note") or "").strip()
                out.append({"label": label, "detail": detail})
            elif str(item).strip():
                out.append({"label": str(item).strip(), "detail": ""})
        if not out:
            out = [
                {"label": "Query 输入向量", "detail": "Token 编码与投影"},
                {"label": "EngineRouter 校验", "detail": "按账号 DNA 锁定路由"},
                {"label": "确定性输出", "detail": "对齐时间轴与安全区"},
            ]
        return out

    def construct(self) -> None:
        props = self.setup_tokens()
        pal = self.tokens
        y_top = self._render_header(
            str(props.get("headline") or props.get("title") or "算法链路拆解"),
            str(props.get("summary") or "")[:44],
        )

        nodes = self._derive_nodes(props)
        n_nodes = len(nodes)
        avail = max(1.2, self.target_duration_s - self._elapsed_s - 0.35)
        build_budget = avail * 0.50
        per_node = build_budget / max(1, n_nodes)

        usable_h = max(2.2, y_top - (self.safe_bottom_y + 0.35))
        box_h = min(0.95, (usable_h - 0.34 * max(0, n_nodes - 1)) / max(1, n_nodes))
        box_w = self.safe_width - 0.12

        node_groups: List[VGroup] = []
        node_boxes: List[RoundedRectangle] = []
        arrows: List[Arrow] = []

        y_pos = y_top - box_h / 2.0 - 0.14
        for idx, node in enumerate(nodes):
            box = RoundedRectangle(
                width=box_w,
                height=box_h,
                corner_radius=0.14,
                fill_color=pal["surface"],
                fill_opacity=1.0,
                stroke_color=pal["ink"],
                stroke_opacity=0.22,
                stroke_width=1.4,
            )
            box.move_to([self.safe_center_x, y_pos, 0])

            pill = RoundedRectangle(
                width=0.46, height=0.30, corner_radius=0.06,
                fill_color=pal["accent"], fill_opacity=0.14,
                stroke_color=pal["accent"], stroke_width=1.0,
            )
            pill.move_to([self.safe_left_x + 0.36, y_pos, 0])
            num_txt = Text(f"N{idx + 1}", font=self.mono_font, font_size=12, color=pal["accent"]).move_to(pill.get_center())

            lbl = Text(node["label"][:30], font=self.sans_font, font_size=19, weight="BOLD", color=pal["ink"])
            self._fit_safe(lbl, max_w=box_w - 0.92, max_h=box_h * 0.44)
            lbl.move_to([self.safe_center_x + 0.22, y_pos + (0.12 if node["detail"] else 0.0), 0])

            parts = [box, pill, num_txt, lbl]
            if node["detail"]:
                det = Text(node["detail"][:36], font=self.sans_font, font_size=14, color=pal["muted"])
                self._fit_safe(det, max_w=box_w - 0.92, max_h=box_h * 0.30)
                det.move_to([self.safe_center_x + 0.22, y_pos - 0.18, 0])
                parts.append(det)

            grp = VGroup(*parts)
            node_groups.append(grp)
            node_boxes.append(box)
            self.play_timed(FadeIn(grp, shift=UP * 0.10), run_time=max(0.22, per_node * 0.68))

            if idx < n_nodes - 1:
                arr = Arrow(
                    start=[self.safe_center_x, y_pos - box_h / 2.0 - 0.02, 0],
                    end=[self.safe_center_x, y_pos - box_h / 2.0 - 0.32, 0],
                    color=pal["accent"],
                    stroke_width=2.6,
                    buff=0,
                    max_tip_length_to_length_ratio=0.32,
                )
                arrows.append(arr)
                self.play_timed(GrowArrow(arr), run_time=max(0.14, per_node * 0.32))
            y_pos -= (box_h + 0.34)

        # Sequential node highlight switch + signal pulse along edges (respecting sub_beats anchors)
        signal = Dot(radius=0.07, color=pal["accent"]).move_to(node_boxes[0].get_center())
        self.add(signal)
        anchors = self._sub_beat_anchors_s()
        if anchors:
            for sb in anchors:
                rem = self.target_duration_s - self._elapsed_s
                if rem <= 0.35:
                    break
                wait_gap = sb["at_s"] - self._elapsed_s
                if wait_gap > 0.05:
                    self.wait_timed(min(wait_gap, max(0.0, rem - 0.45)))
                rem = self.target_duration_s - self._elapsed_s
                if rem <= 0.30:
                    break
                t_idx = sb["target_index"] % max(1, n_nodes)
                step_t = min(1.4, max(0.32, rem * 0.48))
                anims = [
                    signal.animate.move_to(node_boxes[t_idx].get_center()),
                    node_boxes[t_idx].animate.set_stroke(pal["accent"], opacity=1.0, width=3.0),
                ]
                for other_i, other_box in enumerate(node_boxes):
                    if other_i != t_idx:
                        anims.append(other_box.animate.set_stroke(pal["ink"], opacity=0.22, width=1.4))
                self.play_timed(*anims, run_time=step_t)
        else:
            for idx, box in enumerate(node_boxes):
                rem = self.target_duration_s - self._elapsed_s
                if rem <= 0.35:
                    break
                step_t = min(1.6, max(0.35, rem / max(1, n_nodes - idx) * 0.85))
                self.play_timed(
                    box.animate.set_stroke(pal["accent"], opacity=1.0, width=3.0),
                    run_time=step_t * 0.45,
                )
                if idx < len(arrows):
                    self.play_timed(
                        signal.animate.move_to(node_boxes[idx + 1].get_center()),
                        box.animate.set_stroke(pal["ink"], opacity=0.22, width=1.4),
                        run_time=step_t * 0.55,
                    )

        self.play_timed(FadeOut(signal), run_time=min(0.25, max(0.05, self.target_duration_s - self._elapsed_s)))
        self.finish_to_duration()


class MathGraphScene(TokenizedScene):
    """Coordinate axes & mathematical curve animation (`math_graph`)."""

    def construct(self) -> None:
        props = self.setup_tokens()
        pal = self.tokens
        y_top = self._render_header(
            str(props.get("headline") or props.get("title") or "数学函数与指标曲线"),
            str(props.get("summary") or "")[:44],
        )

        plot_h = max(2.2, y_top - self.safe_bottom_y - 0.85)
        plot_w = self.safe_width - 0.45
        axes = Axes(
            x_range=[0, 10, 2],
            y_range=[0, 1.2, 0.2],
            x_length=plot_w,
            y_length=min(3.4, plot_h),
            axis_config={"color": pal["ink"], "stroke_width": 1.6, "include_tip": True},
        )
        axes.move_to([self.safe_center_x, (y_top + self.safe_bottom_y) / 2.0, 0])
        self.play_timed(Create(axes), run_time=min(0.8, self.target_duration_s * 0.22))

        raw_points = props.get("series") or props.get("points") or [
            [0.0, 0.12], [2.0, 0.28], [4.0, 0.55], [6.0, 0.78], [8.0, 0.94], [10.0, 1.02],
        ]
        pts: List[Tuple[float, float]] = []
        for idx, pt in enumerate(raw_points):
            if isinstance(pt, (list, tuple)) and len(pt) >= 2:
                pts.append((float(pt[0]), float(pt[1])))
            elif isinstance(pt, dict) and "x" in pt and "y" in pt:
                pts.append((float(pt["x"]), float(pt["y"])))
        if len(pts) < 2:
            pts = [(0.0, 0.1), (3.0, 0.4), (6.0, 0.8), (10.0, 1.0)]

        graph = axes.plot_line_graph(
            x_values=[p[0] for p in pts],
            y_values=[p[1] for p in pts],
            line_color=pal["accent"],
            vertex_dot_style={"radius": 0.05, "color": pal["accent"]},
            stroke_width=3.2,
        )
        self.play_timed(Create(graph), run_time=min(1.6, max(0.4, (self.target_duration_s - self._elapsed_s) * 0.55)))

        tracer = Dot(axes.c2p(*pts[0]), radius=0.08, color=pal["problem"])
        self.add(tracer)
        anchors = self._sub_beat_anchors_s()
        if anchors:
            for sb in anchors:
                rem = self.target_duration_s - self._elapsed_s
                if rem <= 0.30:
                    break
                wait_gap = sb["at_s"] - self._elapsed_s
                if wait_gap > 0.05:
                    self.wait_timed(min(wait_gap, max(0.0, rem - 0.35)))
                rem = self.target_duration_s - self._elapsed_s
                if rem <= 0.25:
                    break
                t_idx = sb["target_index"] % len(pts)
                self.play_timed(tracer.animate.move_to(axes.c2p(*pts[t_idx])), run_time=min(0.85, rem * 0.5))
        else:
            for p in pts[1:]:
                rem = self.target_duration_s - self._elapsed_s
                if rem <= 0.30:
                    break
                self.play_timed(tracer.animate.move_to(axes.c2p(*p)), run_time=min(0.65, rem * 0.5))

        self.finish_to_duration()
