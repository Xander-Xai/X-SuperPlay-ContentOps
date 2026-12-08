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
import math
import os
import shutil
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import manimpango
import numpy as np
from manim import (
    DOWN,
    LEFT,
    RIGHT,
    UP,
    ArcBetweenPoints,
    Arrow,
    Axes,
    Create,
    CurvedArrow,
    Dot,
    FadeIn,
    FadeOut,
    Flash,
    GrowArrow,
    ImageMobject,
    Indicate,
    Line,
    MathTex,
    MoveAlongPath,
    MovingCameraScene,
    Rectangle,
    ReplacementTransform,
    RoundedRectangle,
    SVGMobject,
    Text,
    TransformMatchingTex,
    VGroup,
    Write,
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
    display_brand_short = ""
    dna_path = ACCOUNTS_DIR / f"{account_slug}.json"
    if dna_path.is_file():
        dna_doc = json.loads(dna_path.read_text(encoding="utf-8"))
        dna_pal = dict(((dna_doc.get("brand") or {}).get("palette")) or {})
        display_brand_short = str(dna_doc.get("display_brand_short") or dna_doc.get("account") or "").strip()

    # props["palette"] may come from animation_backend.palette_from_dna (already merged)
    prop_pal = dict((props or {}).get("palette") or {})
    prop_dt = dict((props or {}).get("design_tokens") or {})
    prop_dt_pal = dict(prop_dt.get("palette") or {})
    req_theme = str(prop_dt.get("theme") or (props or {}).get("theme") or "").strip() or None
    backdrop_rel: Optional[str] = None
    if req_theme and req_theme in (tokens_doc.get("themes") or {}):
        theme_cfg = tokens_doc["themes"][req_theme]
        theme_pal = dict(theme_cfg.get("palette") or {})
        backdrop_rel = str(theme_cfg.get("backdrop") or "").strip() or None
        bg = _hex(theme_pal.get("base") or theme_pal.get("background"), "#111622")
        if bg in _FORBIDDEN_BLACK:
            raise RuntimeError(f"forbidden pure-black background {bg!r}; TokenizedScene requires non-black design tokens")
        palette = {
            "bg": bg,
            "surface": _hex(theme_pal.get("surface"), "#1A2234"),
            "ink": _hex(theme_pal.get("ink"), "#F8FAFC"),
            "muted": _hex(theme_pal.get("muted"), "#9FB0C7"),
            "accent": _hex(theme_pal.get("accent"), "#FACC15"),
            "accent2": _hex(theme_pal.get("accent2"), "#38BDF8"),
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

    backdrop_path: Optional[Path] = None
    if str(prop_dt.get("backdrop") or "").strip():
        cand_bd = Path(str(prop_dt["backdrop"]))
        if not cand_bd.is_absolute():
            cand_bd = (ROOT / cand_bd).resolve()
        if cand_bd.is_file():
            backdrop_path = cand_bd
    if backdrop_path is None and not backdrop_rel:
        acct_def_theme = str(((tokens_doc.get("account_overrides") or {}).get(account_slug) or {}).get("default_theme") or "").strip()
        if acct_def_theme and acct_def_theme in (tokens_doc.get("themes") or {}):
            backdrop_rel = str(tokens_doc["themes"][acct_def_theme].get("backdrop") or "").strip() or None
    if backdrop_path is None and backdrop_rel:
        cand_bd = (ROOT / backdrop_rel).resolve()
        if cand_bd.is_file():
            backdrop_path = cand_bd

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
        "display_brand_short": display_brand_short or account_slug,
        "theme": req_theme,
        "backdrop": str(backdrop_path) if backdrop_path else None,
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


class TokenizedScene(MovingCameraScene):
    """Shared base scene binding `design_tokens.json`, safe zones, camera motion, and exact ms timing."""

    def setup_tokens(self) -> Dict[str, Any]:
        self.props: Dict[str, Any] = _load_props()
        account_slug = str(self.props.get("account_slug") or self.props.get("account_id") or "x-superplay-future-intelligence")
        bundle = resolve_account_design_tokens(account_slug, self.props)
        self.tokens = bundle["palette"]
        self.safe_zone_px = bundle["safe_zone"]
        self.sans_font = _resolve_pango_font(str(self.props.get("font") or "Noto Sans SC"))
        self.mono_font = _resolve_pango_font(mono=True)

        self._base_frame_width = float(config.frame_width)
        self._base_frame_height = float(config.frame_height)
        self._base_frame_center = np.array([0.0, 0.0, 0.0])
        self._active_camera_scale = 1.0
        self.camera.frame.set_width(self._base_frame_width)
        self.camera.frame.move_to(self._base_frame_center)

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

        # Anti-black-background constraint: enforce paper/slate token on camera & oversized canvas
        bg_hex = self.tokens["bg"]
        if bg_hex in _FORBIDDEN_BLACK:
            raise RuntimeError(f"forbidden pure-black background color: {bg_hex}")
        self.camera.background_color = bg_hex

        canvas = Rectangle(
            width=config.frame_width * 2.6,
            height=config.frame_height * 2.6,
            fill_color=bg_hex,
            fill_opacity=1.0,
            stroke_width=0,
        )
        canvas.set_z_index(-100)
        self.add(canvas)

        backdrop_path_str = bundle.get("backdrop")
        self._backdrop_scale = 1.55
        if backdrop_path_str and Path(backdrop_path_str).is_file():
            backdrop_img = ImageMobject(backdrop_path_str)
            backdrop_img.stretch_to_fit_width(config.frame_width * self._backdrop_scale)
            backdrop_img.stretch_to_fit_height(config.frame_height * self._backdrop_scale)
            backdrop_img.move_to([0.0, 0.0, 0.0])
            backdrop_img.set_z_index(-95)
            self.add(backdrop_img)
        else:
            # Subtle architectural hairline grid fallback matching HyperFrames .optical-grid-svg
            grid_group = VGroup()
            step = 0.45
            half_w = config.frame_width * 0.85
            half_h = config.frame_height * 0.85
            x = -half_w
            while x <= half_w + 0.01:
                grid_group.add(Line(
                    [x, -half_h, 0],
                    [x, half_h, 0],
                    stroke_color=self.tokens["ink"],
                    stroke_opacity=0.045,
                    stroke_width=0.6,
                ))
                x += step
            y = -half_h
            while y <= half_h + 0.01:
                grid_group.add(Line(
                    [-half_w, y, 0],
                    [half_w, y, 0],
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
        raw_kicker = str(self.props.get("kicker") or "").strip()
        short_brand = str(bundle.get("display_brand_short") or account_slug).strip()
        if not raw_kicker or raw_kicker.lower() == account_slug.lower() or len(raw_kicker) > 16:
            kicker_txt = short_brand
        else:
            kicker_txt = raw_kicker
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
            kicker_txt.upper() if kicker_is_ascii else kicker_txt,
            font=self.mono_font if kicker_is_ascii else self.sans_font,
            font_size=13 if not kicker_is_ascii else 12,
            weight="BOLD",
            color=self.tokens["muted"],
        )
        max_kicker_w = max(0.8, self.safe_width - tag_lbl.width - 0.36)
        if kicker_lbl.width > max_kicker_w and kicker_lbl.width > 0:
            kicker_lbl.scale(max_kicker_w / kicker_lbl.width)
        kicker_lbl.next_to(self._progress_dot, RIGHT, buff=0.10)
        self._progress_frac = 0.02
        self._hud_z_base = 25

        self._progress_bar = Rectangle(
            width=0.04,
            height=0.035,
            fill_color=self.tokens["accent"],
            fill_opacity=0.95,
            stroke_width=0,
        )
        self._progress_bar.move_to([self.safe_left_x + 0.02, track_y, 0])
        for hud_m in (self._progress_track, self._progress_dot, kicker_lbl, tag_lbl):
            self.pin_hud_mobject(hud_m)
        self._progress_bar.set_z_index(26)

        def _sync_progress_bar(bar_mob: Mobject) -> None:
            s = float(self.camera.frame.width) / max(0.1, self._base_frame_width)
            bar_w = max(0.04 * s, float(self._progress_track.width) * float(self._progress_frac))
            bar_mob.stretch_to_fit_width(bar_w)
            bar_mob.stretch_to_fit_height(0.035 * s)
            left_pt = self._progress_track.get_left()
            bar_mob.move_to([left_pt[0] + bar_w / 2.0, self._progress_track.get_center()[1], 0.0])

        self._progress_bar.add_updater(_sync_progress_bar)
        self.add(self._progress_track, self._progress_dot, kicker_lbl, tag_lbl, self._progress_bar)
        return self.props

    def pin_hud_mobject(self, mob: Mobject, *, z_index: int = 25) -> Mobject:
        """Keep a HUD mobject locked to the MovingCamera viewport without edge clipping."""
        s0 = max(1e-4, float(self.camera.frame.width) / max(0.1, self._base_frame_width))
        base_center = (np.array(mob.get_center(), dtype=float) - np.array(self.camera.frame.get_center(), dtype=float)) / s0
        base_width = max(1e-4, float(mob.width)) / s0
        base_height = max(1e-4, float(mob.height)) / s0
        mob.set_z_index(z_index)

        def _sync_to_camera(m: Mobject) -> None:
            s = float(self.camera.frame.width) / max(0.1, self._base_frame_width)
            if m.width > 1e-4:
                m.stretch_to_fit_width(base_width * s)
            if m.height > 1e-4:
                m.stretch_to_fit_height(base_height * s)
            m.move_to(self.camera.frame.get_center() + base_center * s)

        mob.add_updater(_sync_to_camera)
        return mob

    def icon_mobject(
        self,
        icon_name: str,
        *,
        color: Optional[str] = None,
        height: float = 0.28,
        stroke_width: float = 2.0,
    ) -> Optional[SVGMobject]:
        """Load a Lucide SVG from ``assets/icons/`` as a crisp Manim ``SVGMobject``."""
        src_dir = ROOT / "src"
        import sys as _sys
        if str(src_dir) not in _sys.path:
            _sys.path.insert(0, str(src_dir))
        from contentops.media.icons import resolve_icon_path  # noqa: E402

        path = resolve_icon_path(icon_name)
        if path is None:
            return None
        col = color or self.tokens["accent"]
        mob = SVGMobject(str(path))
        mob.set_fill(opacity=0.0)
        mob.set_stroke(color=col, width=stroke_width, opacity=1.0)
        if mob.height > 0:
            mob.scale_to_fit_height(height)
        return mob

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
        self._progress_frac = min(1.0, max(0.02, self._elapsed_s / self.target_duration_s))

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

    def resolve_cue_time_s(self, cue: Mapping[str, Any], default_s: float, *, min_s: float = 0.0) -> float:
        """Resolve a beat-relative timestamp from ``at_ms`` or ``trigger_keyword`` via ``word_timestamps``."""
        if cue.get("at_ms") is not None:
            return max(float(min_s), float(cue["at_ms"]) / 1000.0)
        kw = str(cue.get("trigger_keyword") or "").strip()
        if kw:
            return self.word_time_s(kw, default_s, min_s=min_s)
        return max(float(min_s), float(default_s))

    def _clamped_camera_center(self, raw_center: Any, target_width: float) -> np.ndarray:
        """Keep zoomed camera viewport cleanly inside the safe stage bounds (zero edge clipping)."""
        pt = np.array(raw_center, dtype=float)
        if pt.shape[0] < 3:
            pt = np.array([pt[0], pt[1], 0.0], dtype=float)
        scale_ratio = float(target_width) / max(0.1, self._base_frame_width)
        target_h = self._base_frame_height * scale_ratio
        max_x = max(0.0, (self._base_frame_width - target_width) * 0.44)
        max_y = max(0.0, (self._base_frame_height - target_h) * 0.44)
        cx = max(-max_x, min(max_x, float(pt[0])))
        cy = max(-max_y, min(max_y, float(pt[1])))
        return np.array([cx, cy, 0.0], dtype=float)

    def camera_focus_on(
        self,
        mobject_or_point: Any,
        *,
        scale: float = 0.65,
        run_time: float = 0.55,
        offset: Optional[Sequence[float]] = None,
    ) -> None:
        """Smoothly push/zoom MovingCamera onto ``mobject_or_point`` without exposing backdrop edges."""
        clamped_scale = max(0.42, min(1.05, float(scale)))
        target_w = self._base_frame_width * clamped_scale
        raw_pt = (
            mobject_or_point.get_center()
            if hasattr(mobject_or_point, "get_center")
            else np.array(mobject_or_point, dtype=float)
        )
        if offset is not None:
            off = np.array([float(offset[0]), float(offset[1]), 0.0], dtype=float)
            raw_pt = raw_pt + off
        center = self._clamped_camera_center(raw_pt, target_w)
        self._active_camera_scale = clamped_scale
        self.play_timed(
            self.camera.frame.animate.set(width=target_w).move_to(center),
            run_time=max(0.18, float(run_time)),
        )

    def camera_pan_to(
        self,
        mobject_or_point: Any,
        *,
        scale: Optional[float] = None,
        run_time: float = 0.55,
    ) -> None:
        """Smoothly pan MovingCamera to ``mobject_or_point``, optionally adjusting zoom scale."""
        clamped_scale = (
            max(0.42, min(1.05, float(scale)))
            if scale is not None
            else getattr(self, "_active_camera_scale", 1.0)
        )
        target_w = self._base_frame_width * clamped_scale
        raw_pt = (
            mobject_or_point.get_center()
            if hasattr(mobject_or_point, "get_center")
            else np.array(mobject_or_point, dtype=float)
        )
        center = self._clamped_camera_center(raw_pt, target_w)
        self._active_camera_scale = clamped_scale
        self.play_timed(
            self.camera.frame.animate.set(width=target_w).move_to(center),
            run_time=max(0.18, float(run_time)),
        )

    def camera_reset(self, *, run_time: float = 0.50) -> None:
        """Restore MovingCamera to the default full 9:16 editorial framing."""
        self._active_camera_scale = 1.0
        self.play_timed(
            self.camera.frame.animate.set(width=self._base_frame_width).move_to(self._base_frame_center),
            run_time=max(0.18, float(run_time)),
        )

    @staticmethod
    def _has_latex_bin() -> bool:
        return bool(shutil.which("latex") or shutil.which("pdflatex") or shutil.which("xelatex"))

    @staticmethod
    def _infer_icon_name(text: str, *, fallback: str = "cpu") -> str:
        src_dir = ROOT / "src"
        import sys as _sys
        if str(src_dir) not in _sys.path:
            _sys.path.insert(0, str(src_dir))
        from contentops.media.icons import infer_icon_for_text  # noqa: E402

        return infer_icon_for_text(text, fallback=fallback)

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
        self.pin_hud_mobject(title)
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
            self.pin_hud_mobject(sub)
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


class FormulaFocusScene(TokenizedScene):
    """Open-canvas MathTex + TransformMatchingTex + MovingCamera focus scene (`formula_derivation`)."""

    def _build_math_or_text(
        self,
        *,
        tex_parts: Optional[Sequence[str]] = None,
        tex: str = "",
        expr: str = "",
        color: str,
        max_w: float,
        max_h: float,
    ) -> Any:
        parts = [str(p).strip() for p in (tex_parts or []) if str(p).strip()]
        tex_str = str(tex or "").strip()
        if (parts or tex_str) and self._has_latex_bin():
            try:
                tpl = self.ams_tex_template()
                mob = (
                    MathTex(*parts, tex_template=tpl, color=color)
                    if parts
                    else MathTex(tex_str, tex_template=tpl, color=color)
                )
                self._fit_safe(mob, max_w=max_w, max_h=max_h)
                return mob
            except Exception:
                pass
        fallback_txt = expr or tex_str or " ".join(parts) or "f(x)"
        is_math = any(c in fallback_txt for c in "=+*/()·√∑{}^_")
        mob = Text(
            fallback_txt[:56],
            font=self.mono_font if is_math else self.sans_font,
            font_size=26,
            weight="BOLD",
            color=color,
        )
        self._fit_safe(mob, max_w=max_w, max_h=max_h)
        return mob

    def _derive_formula_steps(self, props: Dict[str, Any]) -> List[Dict[str, Any]]:
        raw = props.get("formula_steps") or props.get("steps") or []
        out: List[Dict[str, Any]] = []
        for idx, item in enumerate(raw[:4]):
            if isinstance(item, dict):
                out.append({
                    "tex": str(item.get("tex") or item.get("latex") or "").strip(),
                    "tex_parts": list(item.get("tex_parts") or []),
                    "expr": str(item.get("expr") or item.get("formula") or item.get("title") or "").strip(),
                    "note": str(item.get("note") or item.get("desc") or "").strip(),
                    "label": str(item.get("label") or "").strip(),
                    "trigger_keyword": str(item.get("trigger_keyword") or "").strip(),
                    "at_ms": item.get("at_ms"),
                })
            elif str(item).strip():
                out.append({"tex": "", "tex_parts": [], "expr": str(item).strip(), "note": "", "label": ""})
        if not out and (props.get("tex") or props.get("tex_parts") or props.get("terms")):
            out.append({
                "tex": str(props.get("tex") or "").strip(),
                "tex_parts": list(props.get("tex_parts") or []),
                "expr": " ".join(str(t) for t in (props.get("terms") or [])).strip(),
                "note": str(props.get("summary") or "")[:40],
                "label": str(props.get("formula_label") or ""),
            })
        if not out:
            out = [
                {
                    "tex_parts": [r"\text{Score}", r"=", r"\frac{Q K^T}{\sqrt{d_k}}"],
                    "expr": "Score = (Q · K^T) / √d_k",
                    "note": "缩放点积消除方差膨胀",
                    "label": "STEP 1 · ATTENTION SCORE",
                },
                {
                    "tex_parts": [r"\text{Attn}(Q,K,V)", r"=", r"\text{softmax}\!\left(", r"\frac{Q K^T}{\sqrt{d_k}}", r"\right)", r"V"],
                    "expr": "Attn(Q,K,V) = softmax(Q · K^T / √d_k) · V",
                    "note": "归一化权重加权聚合语义",
                    "label": "STEP 2 · WEIGHTED VALUE",
                },
            ]
        return out

    def _derive_focus_terms(self, props: Dict[str, Any], steps: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
        raw = props.get("focus_terms") or props.get("variables") or props.get("annotations") or []
        out: List[Dict[str, Any]] = []
        for idx, item in enumerate(raw[:4]):
            if not isinstance(item, dict):
                continue
            sym = str(item.get("symbol") or item.get("label") or f"T{idx + 1}").strip()
            meaning = str(item.get("meaning") or item.get("note") or item.get("desc") or "").strip()
            out.append({
                "symbol": sym,
                "meaning": meaning,
                "term_index": item.get("term_index"),
                "tone": str(item.get("tone") or ("accent" if idx % 2 == 0 else "accent2")).strip().lower(),
                "icon": str(item.get("icon") or "").strip(),
                "trigger_keyword": str(item.get("trigger_keyword") or "").strip(),
                "at_ms": item.get("at_ms"),
                "zoom": float(item.get("zoom") or 0.68),
            })
        if not out:
            for idx, st in enumerate(steps[:3]):
                note = str(st.get("note") or "").strip()
                lbl = str(st.get("label") or f"Step {idx + 1}").strip()
                if note or lbl:
                    out.append({
                        "symbol": lbl[:14],
                        "meaning": note[:32] or str(st.get("expr") or "")[:28],
                        "term_index": None,
                        "tone": "accent" if idx == len(steps) - 1 else "accent2",
                        "icon": "",
                        "trigger_keyword": str(st.get("trigger_keyword") or "").strip(),
                        "at_ms": st.get("at_ms"),
                        "zoom": 0.72,
                    })
        return out

    def construct(self) -> None:
        props = self.setup_tokens()
        pal = self.tokens
        y_top = self._render_header(
            str(props.get("headline") or props.get("title") or "核心公式聚焦拆解"),
            str(props.get("summary") or "")[:44],
        )

        steps = self._derive_formula_steps(props)
        focus_terms = self._derive_focus_terms(props, steps)
        stage_mid_y = (y_top + self.safe_bottom_y) / 2.0 + 0.30
        formula_y = min(y_top - 1.15, stage_mid_y + 0.75)

        # Open-canvas floating Lucide pill + soft backdrop halo (no rigid 3-box stack)
        badge_icon_name = str(props.get("icon") or self._infer_icon_name(str(props.get("headline") or ""), fallback="cpu"))
        badge_icon = self.icon_mobject(badge_icon_name, color=pal["accent2"], height=0.22)
        badge_txt = Text(
            str(steps[0].get("label") or props.get("tag") or "FORMULA FOCUS")[:28].upper(),
            font=self.mono_font,
            font_size=12,
            color=pal["accent2"],
        )
        badge_pill = VGroup(*( [badge_icon, badge_txt] if badge_icon is not None else [badge_txt] )).arrange(RIGHT, buff=0.10)
        badge_pill.move_to([self.safe_center_x, formula_y + 0.88, 0])

        halo = RoundedRectangle(
            corner_radius=0.22,
            width=self.safe_width * 0.96,
            height=1.55,
            fill_color=pal["surface"],
            fill_opacity=0.84,
            stroke_color=pal["accent"],
            stroke_opacity=0.35,
            stroke_width=1.4,
        ).move_to([self.safe_center_x, formula_y, 0])

        active_eq = self._build_math_or_text(
            tex_parts=steps[0].get("tex_parts"),
            tex=steps[0].get("tex", ""),
            expr=steps[0].get("expr", ""),
            color=pal["ink"],
            max_w=self.safe_width * 0.86,
            max_h=0.95,
        ).move_to([self.safe_center_x, formula_y, 0])

        self.play_timed(
            FadeIn(halo, shift=UP * 0.08),
            FadeIn(badge_pill),
            Write(active_eq),
            run_time=min(1.0, self.target_duration_s * 0.22),
        )

        # Transform through remaining formula steps on the same open canvas using TransformMatchingTex
        step_cursor_s = self._elapsed_s
        for idx in range(1, len(steps)):
            st = steps[idx]
            default_t = step_cursor_s + max(0.55, (self.target_duration_s - step_cursor_s) * 0.25 / max(1, len(steps) - 1))
            t_step = self.resolve_cue_time_s(st, default_t, min_s=self._elapsed_s + 0.1)
            if t_step < self.target_duration_s - 0.8:
                self.wait_until_s(t_step)
            next_eq = self._build_math_or_text(
                tex_parts=st.get("tex_parts"),
                tex=st.get("tex", ""),
                expr=st.get("expr", ""),
                color=pal["ink"],
                max_w=self.safe_width * 0.86,
                max_h=0.95,
            ).move_to(active_eq.get_center())
            next_lbl_str = str(st.get("label") or f"STEP {idx + 1}")[:28].upper()
            next_badge_txt = Text(next_lbl_str, font=self.mono_font, font_size=12, color=pal["accent"]).move_to(badge_txt.get_center())
            can_match_tex = isinstance(active_eq, MathTex) and isinstance(next_eq, MathTex)
            tx_anim = TransformMatchingTex(active_eq, next_eq) if can_match_tex else ReplacementTransform(active_eq, next_eq)
            self.play_timed(
                tx_anim,
                ReplacementTransform(badge_txt, next_badge_txt),
                halo.animate.set_stroke(pal["accent"], opacity=0.78, width=1.9),
                run_time=min(0.95, max(0.35, (self.target_duration_s - self._elapsed_s) * 0.28)),
            )
            active_eq = next_eq
            badge_txt = next_badge_txt
            step_cursor_s = self._elapsed_s

        # Build concise geometric pointer callouts below the hero formula & zoom camera term-by-term
        if focus_terms:
            n_terms = len(focus_terms)
            chip_y = formula_y - 1.48
            row_chips: List[VGroup] = []
            pointers: List[CurvedArrow] = []
            chip_w = min(self.safe_width * 0.92, (self.safe_width - 0.14 * (n_terms - 1)) / max(1, n_terms))
            for idx, item in enumerate(focus_terms):
                tone = item.get("tone", "accent")
                col = pal["problem"] if tone == "problem" else (pal["accent2"] if tone == "accent2" else pal["accent"])
                ico_name = item.get("icon") or self._infer_icon_name(f"{item['symbol']} {item['meaning']}", fallback="zap")
                ico = self.icon_mobject(ico_name, color=col, height=0.20)
                sym_txt = Text(item["symbol"][:12], font=self.mono_font, font_size=15, weight="BOLD", color=col)
                mean_txt = Text(item["meaning"][:22], font=self.sans_font, font_size=13, color=pal["ink"])
                head_row = VGroup(*( [ico, sym_txt] if ico is not None else [sym_txt] )).arrange(RIGHT, buff=0.07)
                body = VGroup(head_row, mean_txt).arrange(DOWN, buff=0.07)
                box_w = max(1.12, min(self.safe_width * 0.45, max(chip_w, body.width + 0.28)))
                box_h = max(0.68, body.height + 0.24)
                card = RoundedRectangle(
                    corner_radius=0.10,
                    width=box_w,
                    height=box_h,
                    fill_color=pal["surface"],
                    fill_opacity=0.95,
                    stroke_color=col,
                    stroke_opacity=0.45,
                    stroke_width=1.3,
                )
                self._fit_safe(body, max_w=box_w - 0.18, max_h=box_h - 0.14)
                body.move_to(card.get_center())
                row_chips.append(VGroup(card, body))

            chips_grp = VGroup(*row_chips).arrange(RIGHT if n_terms <= 2 else DOWN, buff=0.14)
            self._fit_safe(chips_grp, max_w=self.safe_width * 0.96, max_h=max(1.2, (formula_y - self.safe_bottom_y) - 0.95))
            chips_grp.move_to([self.safe_center_x, max(self.safe_bottom_y + chips_grp.height / 2.0 + 0.18, chip_y), 0])

            for idx, item in enumerate(focus_terms):
                chip = row_chips[idx]
                tone = item.get("tone", "accent")
                col = pal["problem"] if tone == "problem" else (pal["accent2"] if tone == "accent2" else pal["accent"])
                # Target sub-mobject of MathTex when term_index is valid, else proportional x along active_eq
                t_idx = item.get("term_index")
                if isinstance(t_idx, int) and hasattr(active_eq, "submobjects") and 0 <= t_idx < len(active_eq.submobjects):
                    target_mob = active_eq.submobjects[t_idx]
                    src_pt = target_mob.get_bottom() + DOWN * 0.08
                else:
                    target_mob = active_eq
                    frac = (idx + 0.5) / max(1, n_terms)
                    src_pt = active_eq.get_left() + RIGHT * (active_eq.width * frac) + DOWN * (active_eq.height * 0.5 + 0.08)
                dst_pt = chip[0].get_top() + UP * 0.06
                arr = CurvedArrow(
                    start_point=src_pt,
                    end_point=dst_pt,
                    angle=0.22 if src_pt[0] <= dst_pt[0] else -0.22,
                    color=col,
                    stroke_width=2.0,
                    tip_length=0.14,
                )
                pointers.append(arr)

                rem = self.target_duration_s - self._elapsed_s
                if rem <= 0.65:
                    self.play_timed(FadeIn(chip), Create(arr), run_time=max(0.18, rem * 0.45))
                    continue

                default_t = self._elapsed_s + max(0.25, (rem - 0.6) / max(1, n_terms - idx) * 0.45)
                t_focus = self.resolve_cue_time_s(item, default_t, min_s=self._elapsed_s + 0.05)
                if t_focus < self.target_duration_s - 0.9:
                    self.wait_until_s(t_focus)

                self.play_timed(FadeIn(chip, shift=UP * 0.08), Create(arr), run_time=min(0.45, max(0.20, (self.target_duration_s - self._elapsed_s) * 0.25)))
                if self.target_duration_s - self._elapsed_s > 1.15:
                    focus_cluster = VGroup(target_mob, chip)
                    self.camera_focus_on(
                        focus_cluster,
                        scale=min(0.84, max(0.60, float(item.get("zoom") or 0.72))),
                        run_time=min(0.55, (self.target_duration_s - self._elapsed_s) * 0.30),
                    )
                    self.play_timed(
                        Indicate(target_mob, color=col, scale_factor=1.08),
                        chip[0].animate.set_stroke(col, opacity=1.0, width=2.4),
                        run_time=min(0.45, max(0.18, (self.target_duration_s - self._elapsed_s) * 0.25)),
                    )

            if self._active_camera_scale < 0.98 and (self.target_duration_s - self._elapsed_s) > 0.45:
                self.camera_reset(run_time=min(0.52, max(0.25, (self.target_duration_s - self._elapsed_s) * 0.55)))

        self.finish_to_duration()


# Backward compatibility alias for older specs/tests importing FormulaDerivationScene
FormulaDerivationScene = FormulaFocusScene


class CycleGraphScene(TokenizedScene):
    """Data-driven directed cycle/branch graph with curved feedback loops, packet flow, and MovingCamera (`cycle_graph`)."""

    @staticmethod
    def _default_nodes() -> List[Dict[str, Any]]:
        return [
            {"id": "think", "label": "Think 推理", "detail": "规划下一步动作", "icon": "brain", "tone": "accent2"},
            {"id": "call", "label": "Call Tool", "detail": "执行外部工具调用", "icon": "terminal", "tone": "accent"},
            {"id": "observe", "label": "Observe 观测", "detail": "读取工具返回结果", "icon": "search", "tone": "accent2"},
            {"id": "error", "label": "Error 报错", "detail": "Schema 失败回流", "icon": "alert-triangle", "tone": "problem"},
        ]

    @staticmethod
    def _default_edges(nodes: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
        if len(nodes) < 2:
            return []
        edges = []
        for idx in range(len(nodes) - 1):
            edges.append({
                "from": nodes[idx]["id"],
                "to": nodes[idx + 1]["id"],
                "kind": "forward",
                "tone": "accent2",
            })
        edges.append({
            "from": nodes[-1]["id"],
            "to": nodes[0]["id"],
            "kind": "feedback",
            "label": "Retry Loop",
            "tone": "problem",
        })
        return edges

    def _compute_node_positions(
        self,
        nodes: Sequence[Dict[str, Any]],
        *,
        layout: str,
        center_y: float,
        stage_h: float,
    ) -> Dict[str, np.ndarray]:
        n = len(nodes)
        cx = self.safe_center_x
        rx = min(0.88, self.safe_width * 0.24)
        ry = min(1.06, stage_h * 0.31)
        positions: Dict[str, np.ndarray] = {}

        if layout == "vertical_loop":
            span_y = min(3.4, stage_h * 0.80)
            top_y = center_y + span_y * 0.44
            step_y = span_y / max(1, n - 1)
            for idx, node in enumerate(nodes):
                positions[node["id"]] = np.array([cx - 0.36, top_y - idx * step_y, 0.0])
        elif layout == "branch" and n >= 3:
            positions[nodes[0]["id"]] = np.array([cx, center_y + ry, 0.0])
            positions[nodes[1]["id"]] = np.array([cx - rx * 0.92, center_y + 0.08, 0.0])
            positions[nodes[2]["id"]] = np.array([cx + rx * 0.92, center_y + 0.08, 0.0])
            for idx in range(3, n):
                off = (idx - 3) * 0.95
                positions[nodes[idx]["id"]] = np.array([cx, center_y - ry + 0.15 - off, 0.0])
        else:
            # Clockwise cycle topology starting from top (12 o'clock)
            for idx, node in enumerate(nodes):
                ang = math.pi / 2.0 - (2.0 * math.pi * idx / max(1, n))
                positions[node["id"]] = np.array([cx + rx * math.cos(ang), center_y + ry * math.sin(ang), 0.0])

        # Allow explicit normalized coordinates pos: [nx, ny] in [-1..1]
        for node in nodes:
            raw_pos = node.get("pos")
            if isinstance(raw_pos, (list, tuple)) and len(raw_pos) >= 2:
                nx = max(-1.0, min(1.0, float(raw_pos[0])))
                ny = max(-1.0, min(1.0, float(raw_pos[1])))
                positions[node["id"]] = np.array([cx + nx * (self.safe_width * 0.36), center_y + ny * (stage_h * 0.38), 0.0])
        return positions

    @staticmethod
    def _boundary_point(center: np.ndarray, toward: np.ndarray, half_w: float, half_h: float) -> np.ndarray:
        diff = toward - center
        dx, dy = float(diff[0]), float(diff[1])
        if abs(dx) < 1e-6 and abs(dy) < 1e-6:
            return center.copy()
        sx = half_w / max(abs(dx), 1e-6)
        sy = half_h / max(abs(dy), 1e-6)
        t = min(sx, sy)
        return center + np.array([dx * t, dy * t, 0.0])

    def _tone_color(self, tone: str) -> str:
        pal = self.tokens
        key = str(tone or "accent2").strip().lower()
        if key in ("problem", "error", "overflow", "red", "danger"):
            return pal["problem"]
        if key in ("accent", "warn", "warning", "gold"):
            return pal["accent"]
        if key in ("muted", "sub"):
            return pal["muted"]
        return pal["accent2"]

    def construct(self) -> None:
        props = self.setup_tokens()
        pal = self.tokens
        y_top = self._render_header(
            str(props.get("headline") or props.get("title") or "循环机制拆解"),
            str(props.get("summary") or "")[:44],
        )

        raw_nodes = [n for n in (props.get("nodes") or []) if isinstance(n, dict)][:6]
        nodes: List[Dict[str, Any]] = []
        for idx, item in enumerate(raw_nodes):
            nid = str(item.get("id") or f"n{idx + 1}").strip()
            lbl = str(item.get("label") or item.get("title") or nid).strip()
            det = str(item.get("detail") or item.get("sublabel") or item.get("desc") or "").strip()
            nodes.append({
                **item,
                "id": nid,
                "label": lbl,
                "detail": det,
                "icon": str(item.get("icon") or self._infer_icon_name(f"{lbl} {det}", fallback="cpu")).strip(),
                "tone": str(item.get("tone") or item.get("status") or "accent2").strip(),
            })
        if not nodes:
            nodes = self._default_nodes()

        node_ids = {n["id"] for n in nodes}
        raw_edges = [
            e for e in (props.get("edges") or [])
            if isinstance(e, dict) and str(e.get("from") or "") in node_ids and str(e.get("to") or "") in node_ids
        ]
        if not raw_edges:
            raw_edges = self._default_edges(nodes)

        layout = str(props.get("layout") or "cycle").strip().lower()
        graph_bottom_y = self.safe_bottom_y + 0.92
        stage_h = max(2.2, y_top - graph_bottom_y - 0.14)
        stage_center_y = (y_top + graph_bottom_y) / 2.0
        pos_map = self._compute_node_positions(nodes, layout=layout, center_y=stage_center_y, stage_h=stage_h)

        # Build node cards (every node MUST carry a Lucide SVGMobject icon)
        card_w = 1.38 if layout != "vertical_loop" else 2.20
        card_h = 0.76 if layout != "vertical_loop" else 0.68
        if len(nodes) >= 5 and layout == "cycle":
            card_w, card_h = 1.30, 0.70

        node_mobs: Dict[str, VGroup] = {}
        node_boxes: Dict[str, RoundedRectangle] = {}
        node_base_col: Dict[str, str] = {}
        for node in nodes:
            nid = node["id"]
            col = self._tone_color(node["tone"])
            node_base_col[nid] = col
            box = RoundedRectangle(
                corner_radius=0.12,
                width=card_w,
                height=card_h,
                fill_color=pal["surface"],
                fill_opacity=0.96,
                stroke_color=col,
                stroke_opacity=0.72,
                stroke_width=1.6,
            )
            ico = self.icon_mobject(node["icon"], color=col, height=0.22)
            lbl = Text(node["label"][:18], font=self.sans_font, font_size=15, weight="BOLD", color=pal["ink"])
            top_row = VGroup(*( [ico, lbl] if ico is not None else [lbl] )).arrange(RIGHT, buff=0.07)
            self._fit_safe(top_row, max_w=card_w - 0.22, max_h=card_h * 0.44)
            if node["detail"]:
                det = Text(node["detail"][:22], font=self.sans_font, font_size=11, color=pal["muted"])
                self._fit_safe(det, max_w=card_w - 0.22, max_h=card_h * 0.28)
                inner = VGroup(top_row, det).arrange(DOWN, buff=0.06)
            else:
                inner = top_row
            inner.move_to(box.get_center())
            grp = VGroup(box, inner).move_to(pos_map[nid])
            grp.set_z_index(4)
            node_mobs[nid] = grp
            node_boxes[nid] = box

        # Build directed edges & curved feedback arcs
        edge_mobs: Dict[Tuple[str, str], CurvedArrow] = {}
        edge_groups: List[VGroup] = []
        for idx, edge in enumerate(raw_edges):
            u, v = str(edge["from"]), str(edge["to"])
            kind = str(edge.get("kind") or "forward").strip().lower()
            is_feedback = kind in ("feedback", "loop", "retry") or bool(edge.get("curved"))
            col = self._tone_color(edge.get("tone") or ("problem" if is_feedback else "accent2"))
            pu, pv = pos_map[u], pos_map[v]
            p_start = self._boundary_point(pu, pv, card_w / 2.0 + 0.06, card_h / 2.0 + 0.06)
            p_end = self._boundary_point(pv, pu, card_w / 2.0 + 0.08, card_h / 2.0 + 0.08)

            if layout == "vertical_loop" and is_feedback:
                p_start = pu + np.array([card_w / 2.0 + 0.06, 0.0, 0.0])
                p_end = pv + np.array([card_w / 2.0 + 0.08, 0.0, 0.0])
                angle = 0.85
            elif is_feedback:
                angle = float(edge.get("angle", -0.58))
            elif layout == "branch":
                angle = 0.20 if pv[0] < pu[0] else -0.20
            else:
                angle = float(edge.get("angle", -0.32))

            arrow = CurvedArrow(
                start_point=p_start,
                end_point=p_end,
                angle=angle,
                color=col,
                stroke_width=2.8 if is_feedback else 2.2,
                tip_length=0.16,
            )
            arrow.set_z_index(2)
            edge_mobs[(u, v)] = arrow

            e_items: List[Any] = [arrow]
            elabel = str(edge.get("label") or "").strip()
            if elabel:
                mid = arrow.point_from_proportion(0.5)
                pill_txt = Text(elabel[:16], font=self.mono_font if elabel.isascii() else self.sans_font, font_size=11, weight="BOLD", color=col)
                pill_bg = RoundedRectangle(
                    corner_radius=0.07,
                    width=max(0.56, pill_txt.width + 0.18),
                    height=max(0.26, pill_txt.height + 0.12),
                    fill_color=pal["bg"],
                    fill_opacity=0.94,
                    stroke_color=col,
                    stroke_opacity=0.75,
                    stroke_width=1.1,
                ).move_to(mid)
                pill_txt.move_to(pill_bg.get_center())
                pill = VGroup(pill_bg, pill_txt).set_z_index(5)
                e_items.append(pill)
            edge_groups.append(VGroup(*e_items))

        # Optional Loop Counter HUD at bottom of stage
        loop_cfg = props.get("loop_counter") if isinstance(props.get("loop_counter"), dict) else {}
        loop_label_prefix = str(loop_cfg.get("label") or "LOOP COUNT").strip()
        loop_badge_txt = Text(f"{loop_label_prefix}: 0", font=self.mono_font, font_size=13, weight="BOLD", color=pal["accent"])
        loop_badge_box = RoundedRectangle(
            corner_radius=0.09,
            width=max(2.05, loop_badge_txt.width + 0.44),
            height=0.38,
            fill_color=pal["surface"],
            fill_opacity=0.96,
            stroke_color=pal["accent"],
            stroke_opacity=0.55,
            stroke_width=1.4,
        )
        loop_badge_box.move_to([self.safe_center_x, self.safe_bottom_y + 0.18, 0])
        loop_badge_txt.move_to(loop_badge_box.get_center())
        self.pin_hud_mobject(loop_badge_box, z_index=25)
        self.pin_hud_mobject(loop_badge_txt, z_index=26)

        # Phase 1: Draw nodes & edges crisply
        build_t = min(1.8, self.target_duration_s * 0.26)
        self.play_timed(
            FadeIn(VGroup(*node_mobs.values()), shift=UP * 0.08, lag_ratio=0.14),
            run_time=build_t * 0.55,
        )
        self.play_timed(
            Create(VGroup(*edge_groups), lag_ratio=0.14),
            FadeIn(loop_badge_box),
            FadeIn(loop_badge_txt),
            run_time=build_t * 0.45,
        )

        # Phase 2: Event choreography (pulse packet along edges, state alerts, camera focus)
        events = [e for e in (props.get("events") or props.get("timeline") or []) if isinstance(e, dict)]
        if not events:
            # Synthesize default cycle walkthrough + feedback loop alert
            events = [
                {"node": n["id"], "edge": f"{n['id']}->{raw_edges[i]['to']}" if i < len(raw_edges) else "", "status": "active"}
                for i, n in enumerate(nodes)
            ]
            if raw_edges:
                fb = raw_edges[-1]
                events.append({
                    "edge": f"{fb['from']}->{fb['to']}",
                    "node": fb["from"],
                    "status": "overflow_red",
                    "camera": "focus",
                    "loop_count": 3,
                    "callout": str(fb.get("label") or "死循环触发"),
                })

        pulse = VGroup(
            Dot(radius=0.11, color=pal["accent"], fill_opacity=0.28),
            Dot(radius=0.055, color=pal["accent"], fill_opacity=1.0),
        ).move_to(pos_map[nodes[0]["id"]]).set_z_index(8)
        self.add(pulse)

        loop_count = 0
        active_callout: Optional[VGroup] = None
        n_ev = len(events)
        for idx, ev in enumerate(events):
            rem = self.target_duration_s - self._elapsed_s
            if rem <= 0.45:
                break
            reserve_reset = 0.55 if self._active_camera_scale < 0.98 else 0.15
            default_t = self._elapsed_s + max(0.08, (rem - reserve_reset) / max(1, n_ev - idx) * 0.25)
            t_ev = self.resolve_cue_time_s(ev, default_t, min_s=self._elapsed_s + 0.04)
            if t_ev < self.target_duration_s - 0.75:
                self.wait_until_s(t_ev)

            rem = self.target_duration_s - self._elapsed_s
            if rem <= 0.35:
                break

            # Travel pulse along edge if specified
            edge_ref = ev.get("edge")
            e_pair: Optional[Tuple[str, str]] = None
            if isinstance(edge_ref, str) and "->" in edge_ref:
                a, b = [s.strip() for s in edge_ref.split("->", 1)]
                e_pair = (a, b)
            elif isinstance(edge_ref, (list, tuple)) and len(edge_ref) >= 2:
                e_pair = (str(edge_ref[0]).strip(), str(edge_ref[1]).strip())

            ev_status = str(ev.get("status") or "active").strip().lower()
            ev_col = self._tone_color("problem" if ev_status in ("loop_warn", "overflow_red", "error") else ("accent" if ev_status == "active" else "accent2"))

            if e_pair and e_pair in edge_mobs:
                path_mob = edge_mobs[e_pair]
                pulse[0].set_color(ev_col)
                pulse[1].set_color(ev_col)
                flow_rt = min(0.65, max(0.24, rem * 0.32))
                self.play_timed(
                    MoveAlongPath(pulse, path_mob),
                    path_mob.animate.set_stroke(ev_col, width=3.4, opacity=1.0),
                    run_time=flow_rt,
                )

            target_nid = str(ev.get("node") or (e_pair[1] if e_pair else "")).strip()
            if target_nid in node_boxes:
                t_box = node_boxes[target_nid]
                t_grp = node_mobs[target_nid]
                state_anims: List[Any] = [
                    t_box.animate.set_stroke(ev_col, width=3.0, opacity=1.0).set_fill(
                        ev_col, opacity=0.20 if ev_status in ("loop_warn", "overflow_red") else 0.12
                    ),
                ]
                for other_id, other_box in node_boxes.items():
                    if other_id != target_nid:
                        other_box.set_fill(pal["surface"], opacity=0.96)
                        state_anims.append(
                            other_box.animate.set_stroke(node_base_col[other_id], width=1.4, opacity=0.42)
                        )
                self.play_timed(*state_anims, run_time=min(0.35, max(0.16, (self.target_duration_s - self._elapsed_s) * 0.25)))

                if ev_status in ("loop_warn", "overflow_red"):
                    self.play_timed(Flash(t_grp, color=pal["problem"], flash_radius=0.55), run_time=min(0.42, max(0.18, (self.target_duration_s - self._elapsed_s) * 0.25)))

                # Dedicated callout banner below graph (never overlaps edge labels/nodes)
                callout_txt_raw = str(ev.get("callout") or ev.get("badge") or "").strip()
                if callout_txt_raw:
                    if active_callout is not None:
                        active_callout.clear_updaters()
                        self.play_timed(FadeOut(active_callout), run_time=0.14)
                    cur_s = float(self.camera.frame.width) / max(0.1, self._base_frame_width)
                    c_lbl = Text(callout_txt_raw[:30], font=self.sans_font, font_size=13, weight="BOLD", color=ev_col)
                    c_box = RoundedRectangle(
                        corner_radius=0.08,
                        width=min(self.safe_width - 0.20, max(1.40, c_lbl.width + 0.32)),
                        height=0.34,
                        fill_color=pal["surface"],
                        fill_opacity=0.96,
                        stroke_color=ev_col,
                        stroke_width=1.5,
                    )
                    c_grp = VGroup(c_box, c_lbl.move_to(c_box.get_center()))
                    c_grp.scale(cur_s).move_to(
                        self.camera.frame.get_center()
                        + np.array([self.safe_center_x, self.safe_bottom_y + 0.58, 0.0]) * cur_s
                    )
                    self.pin_hud_mobject(c_grp, z_index=24)
                    active_callout = c_grp
                    self.play_timed(FadeIn(c_grp, shift=UP * 0.04 * cur_s), run_time=0.20)

                # MovingCamera focus / pan / reset (keep scale >= 0.88 so all 4 cycle nodes stay 100% unclipped)
                cam_mode = str(ev.get("camera") or "").strip().lower()
                if cam_mode == "focus" and (self.target_duration_s - self._elapsed_s) > 0.75:
                    self.camera_focus_on(
                        t_grp,
                        scale=max(0.88, float(ev.get("zoom") or 0.88)),
                        run_time=min(0.55, (self.target_duration_s - self._elapsed_s) * 0.35),
                    )
                elif cam_mode == "pan" and (self.target_duration_s - self._elapsed_s) > 0.60:
                    self.camera_pan_to(
                        t_grp,
                        scale=(max(0.88, float(ev.get("zoom"))) if ev.get("zoom") is not None else None),
                        run_time=min(0.50, (self.target_duration_s - self._elapsed_s) * 0.35),
                    )
                elif cam_mode == "reset" and (self.target_duration_s - self._elapsed_s) > 0.50:
                    self.camera_reset(run_time=0.45)

            if ev.get("loop_count") is not None or ev_status in ("loop_warn", "overflow_red"):
                loop_count = int(ev.get("loop_count")) if ev.get("loop_count") is not None else (loop_count + 1)
                new_col = pal["problem"] if loop_count >= 2 or ev_status == "overflow_red" else pal["accent"]
                new_txt_str = f"{loop_label_prefix}: {loop_count}" if loop_count < 99 else f"{loop_label_prefix}: ∞"
                cur_s = float(self.camera.frame.width) / max(0.1, self._base_frame_width)
                new_txt = Text(new_txt_str, font=self.mono_font, font_size=13, weight="BOLD", color=new_col)
                new_txt.scale(cur_s).move_to(loop_badge_box.get_center()).set_z_index(26)
                loop_badge_txt.clear_updaters()
                self.play_timed(
                    ReplacementTransform(loop_badge_txt, new_txt),
                    loop_badge_box.animate.set_stroke(new_col, opacity=0.95, width=1.8),
                    run_time=min(0.28, max(0.14, (self.target_duration_s - self._elapsed_s) * 0.3)),
                )
                self.pin_hud_mobject(new_txt, z_index=26)
                loop_badge_txt = new_txt

        if self._active_camera_scale < 0.98 and (self.target_duration_s - self._elapsed_s) > 0.40:
            self.camera_reset(run_time=min(0.50, (self.target_duration_s - self._elapsed_s) * 0.55))

        self.play_timed(FadeOut(pulse), run_time=min(0.20, max(0.05, self.target_duration_s - self._elapsed_s)))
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
