#!/usr/bin/env python3
"""Parameterized Manim scenes for ContentOps short math/attention/graph shots.

These are ``TokenizedScene`` (``MovingCameraScene``-derived) classes rendered by
``scripts/manim_render.py`` from an isolated venv through the official
``python -m manim render`` CLI. They deliberately use ONLY Manim's Pango
``Text`` and vector primitives (Rectangle / VGroup / Arrow):

* No MathTex/LaTeX. On Windows an elevated-privilege LaTeX pass hangs on the
  first ``\\documentclass`` call; Pango Text renders the same symbols in seconds.
* No colour literals. Every colour is resolved at runtime from ``palette`` in the
  props file, which ``animation_backend.palette_from_dna`` derives from
  ``config/accounts/<account>.json`` ``brand.palette``. ``style_variants`` never
  reaches here (plan_clip rejects it).
* No inventing algorithms. Formula ``terms`` / ``variables`` and attention
  ``matrix`` / ``tokens`` are taken verbatim from the trusted spec props. The
  scene animates the supplied values; it does not compute softmax or a formula.
* Every animation is time-budgeted through ``play_timed`` / ``wait_timed`` and
  each scene ends with ``finish_to_duration`` so the total elapsed time never
  exceeds the beat's ``duration_s``; declared ``sub_beats`` anchors are absolute
  beat-clock times that drive when and how highlighted targets animate.

Props are handed to the scene through the ``CONTENTOPS_MANIM_PROPS`` environment
variable, which points to a project-contained JSON file written by the render
entry. There is no network access and no global state.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
from typing import Any, Dict, List, Sequence

from manim import (
    DOWN,
    LEFT,
    RIGHT,
    UP,
    Arrow,
    FadeIn,
    MovingCameraScene,
    Rectangle,
    RoundedRectangle,
    Scene,
    Text,
    VGroup,
    config,
)

# A true 9:16 logical frame. Manim's default frame is 16:9; rendering that at
# 1080x1920 pillarboxes it into black bars. Setting the frame ratio here makes
# the vector frame match the target pixel canvas, so the DNA background fills
# the whole vertical shot. The render entry passes -r 1080,1920 --fps 30.
config.frame_height = 8.0
config.frame_width = 8.0 * (1080.0 / 1920.0)  # 4.5

PROPS_ENV = "CONTENTOPS_MANIM_PROPS"
# Safe content bounds in the 4.5 x 8 portrait frame.
_HALF_W = config.frame_width / 2.0
_HALF_H = config.frame_height / 2.0

# TokenizedScene palette contract: pure-black backgrounds are refused. The DNA
# brand palette is resolved from props at render time; no scene may render on a
# black token, so a malformed or overridden bg never slips through.
_FORBIDDEN_BLACK = frozenset({"#000000", "#000", "BLACK", "#010101"})
# Upper bound for trusted math_graph coordinates; mirrors
# animation_backend.MAX_MANIM_GRAPH_POINTS for defense in depth at render time.
_MAX_MATH_GRAPH_POINTS = 64


def _load_props() -> Dict[str, Any]:
    raw = os.environ.get(PROPS_ENV)
    if not raw:
        raise RuntimeError(f"{PROPS_ENV} is not set; refusing to render an unbound scene")
    payload = json.loads(Path(raw).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise RuntimeError("manim props file must contain a JSON object")
    return payload


def _hex(value: str, fallback: str) -> str:
    text = str(value or "").strip()
    return text if text.startswith("#") and len(text) == 7 else fallback


def _reject_black_token(value: str) -> None:
    if str(value or "").strip().upper() in _FORBIDDEN_BLACK:
        raise RuntimeError(
            f"forbidden pure-black background {value!r}; "
            "TokenizedScene requires non-black design tokens"
        )


def _palette(props: Dict[str, Any]) -> Dict[str, str]:
    palette = props.get("palette") or {}
    if not isinstance(palette, dict):
        palette = {}
    raw_bg = palette.get("bg")
    _reject_black_token(raw_bg)
    # All colours come from brand.palette via the render entry. The fallbacks
    # are only reached if a malformed props file omits a key; they are neutral
    # greys, never a second brand palette.
    resolved = {
        "bg": _hex(raw_bg, "#0F1117"),
        "surface": _hex(palette.get("surface"), "#F9FBFA"),
        "ink": _hex(palette.get("ink"), "#F9FBFA"),
        "accent": _hex(palette.get("accent"), "#38BDF8"),
        "sub": _hex(palette.get("sub"), "#65747A"),
    }
    _reject_black_token(resolved["bg"])
    return resolved


def _font(props: Dict[str, Any]) -> str:
    # DNA caption font; Pango falls back gracefully if the glyph is unavailable.
    return str(props.get("font") or "Noto Sans CJK SC")


def _background(scene: Scene, color: str) -> None:
    """Fill the whole frame with the DNA background colour."""
    scene.camera.background_color = color
    frame = Rectangle(
        width=config.frame_width + 0.02,
        height=config.frame_height + 0.02,
        fill_color=color,
        fill_opacity=1,
        stroke_width=0,
    )
    scene.add(frame)


def _fit_width(mobject, target: float):
    """Scale a group down if it is wider than the safe portrait frame."""
    if mobject.width > target and mobject.width > 0:
        mobject.scale(target / mobject.width)
    return mobject


def _banner(scene: Scene, props: Dict[str, Any], color: str, fg: str) -> None:
    text = str(props.get("testBanner") or "").strip()
    if not text:
        return
    label = Text(text, font=_font(props), font_size=18, color=fg)
    label.to_edge(DOWN, buff=0.35)
    scene.play_timed(FadeIn(label), run_time=0.3)


def _title(scene: Scene, props: Dict[str, Any], palette: Dict[str, str]) -> None:
    text = str(props.get("title") or "数学示意").strip()
    label = Text(text, font=_font(props), font_size=30, color=palette["surface"])
    label.to_edge(UP, buff=0.5)
    scene.play_timed(FadeIn(label), run_time=0.4)


def _trusted_labels(props: Dict[str, Any], *keys: str, limit: int = 6) -> List[str]:
    """Read short display labels from the first trusted list in props."""
    for key in keys:
        raw = props.get(key)
        if not isinstance(raw, list) or not raw:
            continue
        labels: List[str] = []
        for index, item in enumerate(raw[:limit]):
            if isinstance(item, dict):
                text = str(
                    item.get("expr") or item.get("formula") or item.get("label")
                    or item.get("title") or item.get("symbol") or item.get("text") or ""
                ).strip()
            else:
                text = str(item).strip()
            if text:
                labels.append(text[:44])
        if labels:
            return labels
    return []


def _derive_step_cards(props: Dict[str, Any], *keys: str) -> List[Dict[str, str]]:
    """Derive step cards from trusted props; never invent a formula."""
    for key in keys:
        raw = props.get(key)
        if not isinstance(raw, list) or not raw:
            continue
        steps: List[Dict[str, str]] = []
        for item in raw[:5]:
            if isinstance(item, dict):
                expr = str(
                    item.get("expr") or item.get("formula") or item.get("label")
                    or item.get("title") or item.get("symbol") or item.get("text") or ""
                ).strip()
                note = str(
                    item.get("note") or item.get("desc") or item.get("meaning") or ""
                ).strip()
            else:
                expr, note = str(item).strip(), ""
            if expr:
                steps.append({"expr": expr[:44], "note": note[:36]})
        if steps:
            return steps
    return []


def _sub_beat_index(props: Dict[str, Any], index: int, total: int) -> int:
    """Use declared sub_beats anchors to choose the highlighted element."""
    beats = props.get("sub_beats")
    if isinstance(beats, list) and beats and total > 0:
        item = beats[index % len(beats)]
        if isinstance(item, dict) and item.get("target_index") is not None:
            raw_target = item["target_index"]
            if isinstance(raw_target, bool):
                raise RuntimeError("sub_beats target_index must be an integer, not a boolean")
            return int(raw_target) % total
    return index % total


class TokenizedScene(MovingCameraScene):
    """Shared portrait base: DNA palette contract + non-black background guard."""

    def setup_tokens(self) -> Dict[str, Any]:
        props = _load_props()
        palette = _palette(props)
        self.props = props
        self.palette = palette
        self.sub_beats = props.get("sub_beats") if isinstance(props.get("sub_beats"), list) else []
        try:
            duration = float(props.get("duration_s") if props.get("duration_s") is not None else 4.0)
        except (TypeError, ValueError):
            duration = 4.0
        if not math.isfinite(duration) or duration <= 0.0:
            duration = 4.0
        self.target_duration_s = duration
        self._elapsed_s = 0.0
        _background(self, palette["bg"])
        return props

    def _remaining_s(self) -> float:
        return max(0.0, self.target_duration_s - self._elapsed_s)

    def play_timed(self, *animations: Any, run_time: float = 0.2, **kwargs: Any) -> float:
        """Play animations without ever letting elapsed time exceed the beat budget."""
        try:
            rt = float(run_time)
        except (TypeError, ValueError):
            rt = 0.0
        if not math.isfinite(rt) or rt <= 0.0:
            return 0.0
        rt = min(rt, self._remaining_s())
        if rt <= 0.0:
            return 0.0
        self.play(*animations, run_time=rt, **kwargs)
        self._elapsed_s += rt
        return rt

    def wait_timed(self, duration_s: float) -> float:
        """Wait without ever letting elapsed time exceed the beat budget."""
        try:
            dt = float(duration_s)
        except (TypeError, ValueError):
            dt = 0.0
        if not math.isfinite(dt) or dt <= 0.0:
            return 0.0
        dt = min(dt, self._remaining_s())
        if dt <= 0.0:
            return 0.0
        self.wait(dt)
        self._elapsed_s += dt
        return dt

    def finish_to_duration(self) -> None:
        """Hold the final frame until the declared beat duration is reached."""
        remaining = self._remaining_s()
        if remaining > 0.0:
            self.wait_timed(remaining)

    def _sub_beat_anchors_s(self) -> List[Dict[str, Any]]:
        """Normalize declared sub_beats anchors to seconds, preserving action/target."""
        raw = getattr(self, "props", {}).get("sub_beats")
        if not isinstance(raw, list):
            raw = getattr(self, "sub_beats", [])
        anchors: List[Dict[str, Any]] = []
        if not isinstance(raw, list):
            return anchors
        for index, item in enumerate(raw):
            if not isinstance(item, dict):
                continue
            raw_target = item.get("target_index", index)
            if isinstance(raw_target, bool):
                raise RuntimeError("sub_beats target_index must be an integer, not a boolean")
            at_ms = item.get("at_ms")
            if at_ms is None:
                continue
            if isinstance(at_ms, bool):
                raise RuntimeError("sub_beats at_ms must be a number, not a boolean")
            try:
                at_s = float(at_ms) / 1000.0
            except (TypeError, ValueError):
                continue
            if not math.isfinite(at_s):
                continue
            try:
                target_index = int(raw_target)
            except (TypeError, ValueError):
                target_index = index
            anchors.append({
                "at_s": max(0.0, at_s),
                "action": str(item.get("action") or "highlight").strip().lower(),
                "target_index": target_index,
                "label": str(item.get("label") or ""),
                "index": index,
            })
        anchors.sort(key=lambda row: (row["at_s"], row["index"]))
        return anchors

    def _anchor_action(self, target: Any, action: str, run_time: float) -> None:
        """Apply a subtle, bounded motion for one declared sub_beat action."""
        rt = max(0.0, float(run_time))
        if rt <= 0.0:
            return
        accent = self.palette["accent"]
        surface = self.palette["surface"]
        kind = str(action or "highlight").strip().lower()
        if kind == "focus":
            first = rt * 0.6
            self.play_timed(
                target.animate.set_stroke(accent, opacity=1.0, width=3.0).scale(1.04),
                run_time=first,
            )
            self.play_timed(target.animate.scale(1.0 / 1.04), run_time=rt - first)
        elif kind == "expand_node":
            first = rt * 0.55
            self.play_timed(target.animate.scale(1.06), run_time=first)
            self.play_timed(target.animate.scale(1.0 / 1.06), run_time=rt - first)
        elif kind == "trace":
            self.play_timed(
                target.animate.set_stroke(surface, opacity=1.0, width=2.8),
                run_time=rt,
            )
        elif kind == "reveal":
            self.play_timed(
                target.animate.set_stroke(accent, opacity=1.0, width=2.4),
                run_time=rt,
            )
        else:  # highlight / unknown actions degrade to a soft highlight
            self.play_timed(
                target.animate.set_stroke(accent, opacity=1.0, width=2.8),
                run_time=rt,
            )

    def _wait_for_anchor(self, at_s: Any, phase_end: float) -> None:
        """Wait until an absolute anchor time, bounded by the phase end.

        Gaps of at most 20ms are snapped to the current time so sub-frame
        rounding in declared anchors never emits a near-zero wait.
        """
        if at_s is None:
            return
        desired = min(max(float(at_s), self._elapsed_s), phase_end)
        gap = desired - self._elapsed_s
        if gap > 0.02:
            self.wait_timed(gap)

    def _anchor_action_window(
        self, next_at_s: Any, phase_end: float, *, cap_s: float,
    ) -> float:
        """Return a bounded run_time for an anchored action without passing the cap."""
        remaining = max(0.0, phase_end - self._elapsed_s)
        if remaining <= 0.0:
            return 0.0
        window = min(remaining, cap_s)
        if next_at_s is not None:
            gap = float(next_at_s) - self._elapsed_s
            if gap > 1e-6:
                window = min(window, gap)
        return max(0.0, window)

    def run_sub_beat_actions(self, targets: Sequence[Any], *, budget_s: float) -> None:
        """Apply sub_beats actions at their time anchors within the given budget.

        With no declared ``sub_beats`` the targets are highlighted in order, which
        preserves the historical progression for short beats. Declared anchors are
        absolute beat-clock times (``at_ms``): the scene waits until each anchor
        (bounded by the phase end) and executes its action with a bounded run_time.
        An anchor whose time setup has already passed executes immediately.
        """
        if not targets:
            return
        budget = max(0.0, float(budget_s))
        if budget <= 0.0:
            return
        anchors = self._sub_beat_anchors_s()
        phase_start = self._elapsed_s
        phase_end = min(self.target_duration_s, phase_start + budget)
        if not anchors:
            slot = budget / len(targets)
            for order in range(len(targets)):
                remaining_phase = max(0.0, phase_end - self._elapsed_s)
                if remaining_phase <= 0.0:
                    break
                slot_end = min(phase_end, phase_start + slot * (order + 1))
                available = min(max(0.0, slot_end - self._elapsed_s), remaining_phase)
                if available <= 0.0:
                    continue
                target_index = order % len(targets)
                self._anchor_action(targets[target_index], "highlight", available)
            return
        for order, anchor in enumerate(anchors):
            remaining_phase = max(0.0, phase_end - self._elapsed_s)
            if remaining_phase <= 0.0:
                break
            self._wait_for_anchor(anchor.get("at_s"), phase_end)
            remaining_phase = max(0.0, phase_end - self._elapsed_s)
            if remaining_phase <= 0.0:
                break
            next_at = anchors[order + 1].get("at_s") if order + 1 < len(anchors) else None
            available = self._anchor_action_window(next_at, phase_end, cap_s=0.45)
            if available <= 0.0:
                continue
            target_index = int(anchor.get("target_index", order)) % len(targets)
            self._anchor_action(
                targets[target_index],
                str(anchor.get("action") or "highlight"),
                available,
            )


class MathFormulaReveal(TokenizedScene):
    """Reveal a trusted formula term-by-term, then its variable explanations."""

    def construct(self) -> None:
        props = self.setup_tokens()
        palette = self.palette
        _title(self, props, palette)

        terms: List[str] = [str(t) for t in (props.get("terms") or [])]
        variables: List[Dict[str, Any]] = [
            v for v in (props.get("variables") or []) if isinstance(v, dict)
        ]
        # Budget: title ~0.4s already spent; split the rest between terms,
        # variables and an anchor phase for ordered/sub_beats highlights,
        # leaving a short hold for the banner.
        remaining = self._remaining_s()
        banner_s = min(0.3, remaining * 0.1)
        content_budget = max(0.0, remaining - banner_s)
        reveal_budget = content_budget * 0.7 if terms else content_budget
        anchor_budget = content_budget - reveal_budget
        units = max(1, len(terms) + len(variables))
        unit_time = reveal_budget / units

        # Pre-pack terms into rows by measured width, then reveal one by one.
        # Computing the layout first avoids any scratch VGroup reparenting and
        # guarantees no term crosses the safe portrait width.
        limit = config.frame_width - 0.5
        token_mobs: List[Text] = []
        for index, term in enumerate(terms):
            color = palette["accent"] if index == len(terms) - 1 else palette["surface"]
            token = Text(term, font=_font(props), font_size=24, color=color)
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

        y = UP * 1.7
        for row in rows:
            row_group = VGroup(*row).arrange(RIGHT, buff=0.1)
            row_group.move_to(y)
            y += DOWN * 0.7
        for row in rows:
            for token in row:
                self.play_timed(
                    FadeIn(token, shift=UP * 0.2), run_time=max(0.05, unit_time),
                )

        legend = VGroup()
        for item in variables:
            symbol = str(item.get("symbol") or "").strip()
            meaning = str(item.get("meaning") or "").strip()
            line = Text(
                f"{symbol} = {meaning}",
                font=_font(props),
                font_size=20,
                color=palette["sub"],
            )
            _fit_width(line, config.frame_width - 0.4)
            if legend:
                line.next_to(legend, DOWN, buff=0.3)
            else:
                line.move_to(DOWN * 1.4)
            self.play_timed(FadeIn(line), run_time=max(0.05, unit_time))
            legend.add(line)
        legend.move_to(DOWN * 1.6)

        if token_mobs and anchor_budget > 0.0:
            self.run_sub_beat_actions(token_mobs, budget_s=anchor_budget)
        _banner(self, props, palette["accent"], palette["surface"])
        self.finish_to_duration()


class AttentionMatrixFlow(TokenizedScene):
    """Animate a trusted attention matrix and single-direction token flow."""

    def construct(self) -> None:
        props = self.setup_tokens()
        palette = self.palette
        _title(self, props, palette)

        tokens: List[str] = [str(t) for t in (props.get("tokens") or [])]
        matrix: List[List[float]] = [
            [float(cell) for cell in row] for row in (props.get("matrix") or [])
        ]
        labels: List[str] = [str(label) for label in (props.get("labels") or [])]
        remaining = self._remaining_s()
        banner_s = min(0.3, remaining * 0.1)
        content_budget = max(0.0, remaining - banner_s)
        anchors = self._sub_beat_anchors_s()
        reveal_budget = content_budget * (0.65 if anchors else 1.0)
        anchor_budget = content_budget - reveal_budget
        label_budget = reveal_budget * 0.12 if labels else 0.0
        token_budget = (reveal_budget - label_budget) * 0.35
        cell_budget = (reveal_budget - label_budget) * 0.65
        token_time = token_budget / max(1, len(tokens))
        cell_time = cell_budget / max(1, len(matrix) * max(1, len(tokens)))

        # Token row with single-direction arrows (an allowed DNA motion). Sized
        # so that even the maximum of 12 tokens stays inside the portrait frame.
        n_tokens = max(1, len(tokens))
        box_w = min(0.9, (config.frame_width - 0.4 - 0.12 * (n_tokens - 1)) / n_tokens)
        token_group = VGroup()
        token_cells: List[Any] = []
        for index, token in enumerate(tokens):
            box = RoundedRectangle(
                width=box_w, height=0.5, corner_radius=0.08,
                fill_color=palette["bg"], fill_opacity=1,
                stroke_color=palette["accent"], stroke_width=1.5,
            )
            caption = Text(token, font=_font(props), font_size=14, color=palette["surface"])
            # Constrain BOTH axes so a wide CJK glyph never dwarf its box.
            if caption.width > box_w - 0.08:
                caption.scale((box_w - 0.08) / caption.width)
            if caption.height > 0.34:
                caption.scale(0.34 / caption.height)
            cell = VGroup(box, caption)
            if token_group:
                cell.next_to(token_group, RIGHT, buff=0.12)
            else:
                cell.move_to(UP * 2.6)
            self.play_timed(FadeIn(cell), run_time=max(0.05, token_time))
            token_cells.append(cell)
            token_group.add(cell)
        token_group.move_to(UP * 2.6)

        # Matrix cells: cell width derived from token count so N columns always
        # fit the safe frame; opacity is proportional to the trusted weight.
        cell_w = min(0.85, (config.frame_width - 0.4 - 0.1 * (n_tokens - 1)) / n_tokens)
        grid = VGroup()
        flat_max = max((abs(c) for row in matrix for c in row), default=1.0) or 1.0
        for r, row in enumerate(matrix):
            cells = VGroup()
            for c, value in enumerate(row):
                ratio = min(1.0, max(0.0, abs(value) / flat_max))
                rect = Rectangle(
                    width=cell_w, height=0.6,
                    fill_color=palette["accent"], fill_opacity=0.12 + 0.68 * ratio,
                    stroke_color=palette["bg"], stroke_width=1,
                )
                number = Text(
                    f"{value:.2f}", font=_font(props), font_size=13, color=palette["surface"],
                )
                number.scale_to_fit_width(cell_w - 0.04)
                cells.add(VGroup(rect, number))
            cells.arrange(RIGHT, buff=0.1)
            if grid:
                cells.next_to(grid, DOWN, buff=0.16)
            else:
                cells.move_to(DOWN * 0.5)
            for cell in cells:
                self.play_timed(FadeIn(cell), run_time=max(0.04, cell_time))
            grid.add(cells)
        grid.move_to(DOWN * 0.5)

        if labels:
            note = Text(
                "  ".join(labels[:3]),
                font=_font(props), font_size=14, color=palette["sub"],
            )
            _fit_width(note, config.frame_width - 0.3)
            note.to_edge(DOWN, buff=0.6)
            self.play_timed(FadeIn(note), run_time=max(0.05, min(0.3, label_budget)))

        if token_cells and anchor_budget > 0.0:
            self.run_sub_beat_actions(token_cells, budget_s=anchor_budget)
        _banner(self, props, palette["accent"], palette["surface"])
        self.finish_to_duration()


class FormulaDerivationScene(TokenizedScene):
    """Step-by-step derivation of trusted formula cards (`formula_derivation`)."""

    def construct(self) -> None:
        props = self.setup_tokens()
        palette = self.palette
        _title(self, props, palette)
        steps = _derive_step_cards(props, "steps", "formula_steps")
        if not steps:
            terms = _trusted_labels(props, "terms", limit=8)
            if terms:
                steps = [{"expr": " ".join(terms), "note": ""}]
        if not steps:
            raise RuntimeError("formula_derivation needs trusted steps or terms")

        limit = config.frame_width - 0.4
        spacing = 0.98
        y = 2.0
        remaining = self._remaining_s()
        banner_s = min(0.3, remaining * 0.1)
        content_budget = max(0.0, remaining - banner_s)
        reveal_budget = content_budget * 0.65
        anchor_budget = content_budget - reveal_budget
        reveal_units = sum(
            1 + (1 if step["note"] else 0) + (1 if index < len(steps) - 1 else 0)
            for index, step in enumerate(steps)
        )
        unit_time = reveal_budget / max(1, reveal_units)
        boxes: List[RoundedRectangle] = []
        for index, step in enumerate(steps):
            box = RoundedRectangle(
                width=limit, height=0.72, corner_radius=0.1,
                fill_color=palette["bg"], fill_opacity=1,
                stroke_color=palette["accent"] if index == len(steps) - 1 else palette["sub"],
                stroke_width=2.0 if index == len(steps) - 1 else 1.2,
            )
            box.move_to(UP * y)
            expr = Text(step["expr"], font=_font(props), font_size=20, color=palette["surface"])
            _fit_width(expr, limit - 0.5)
            expr.move_to(UP * (y + (0.08 if step["note"] else 0.0)))
            self.play_timed(FadeIn(VGroup(box, expr), shift=UP * 0.12), run_time=unit_time)
            if step["note"]:
                note = Text(step["note"], font=_font(props), font_size=14, color=palette["sub"])
                _fit_width(note, limit - 0.5)
                note.move_to(UP * (y - 0.20))
                self.play_timed(FadeIn(note), run_time=unit_time)
            boxes.append(box)
            if index < len(steps) - 1:
                arrow = Arrow(
                    start=UP * (y - 0.38), end=UP * (y - spacing + 0.38),
                    color=palette["accent"], stroke_width=2, buff=0,
                )
                self.play_timed(FadeIn(arrow), run_time=unit_time)
            y -= spacing
        self.run_sub_beat_actions(boxes, budget_s=anchor_budget)
        _banner(self, props, palette["accent"], palette["surface"])
        self.finish_to_duration()


class FormulaFocusScene(TokenizedScene):
    """MovingCamera zoom across trusted formula steps and focus terms (`formula_focus`)."""

    def construct(self) -> None:
        props = self.setup_tokens()
        palette = self.palette
        _title(self, props, palette)
        steps = _derive_step_cards(props, "steps", "formula_steps")
        if not steps:
            raise RuntimeError("formula_focus needs trusted steps or formula_steps")
        focus = _derive_step_cards(props, "focus_terms")
        if not focus:
            focus = _derive_step_cards(props, "variables")

        limit = config.frame_width - 0.4
        remaining = self._remaining_s()
        banner_s = min(0.3, remaining * 0.1)
        after_banner = max(0.0, remaining - banner_s)
        restore_budget = min(0.2, after_banner * 0.1)
        content_budget = max(0.0, after_banner - restore_budget)
        reveal_budget = content_budget * 0.4
        focus_budget = content_budget - reveal_budget
        reveal_slot = reveal_budget / max(1, len(steps))
        cards: List[VGroup] = []
        for index, step in enumerate(steps):
            center = UP * (1.2 - index * 0.9)
            expr = Text(step["expr"], font=_font(props), font_size=24, color=palette["surface"])
            _fit_width(expr, limit)
            expr.move_to(center)
            card = VGroup(expr)
            if step["note"]:
                note = Text(step["note"], font=_font(props), font_size=14, color=palette["sub"])
                _fit_width(note, limit)
                note.move_to(center + DOWN * 0.35)
                card.add(note)
            self.play_timed(FadeIn(card, shift=UP * 0.1), run_time=reveal_slot)
            cards.append(card)

        anchors = self._sub_beat_anchors_s()
        if anchors:
            plan_steps = anchors
        else:
            plan_steps = [
                {"at_s": None, "action": "focus",
                 "target_index": _sub_beat_index(props, index, len(cards))}
                for index in range(min(4, len(focus)))
            ]
        zoom = 1.0
        phase_start = self._elapsed_s
        phase_end = min(self.target_duration_s, phase_start + focus_budget)
        slot = focus_budget / max(1, len(plan_steps))
        for order, plan_step in enumerate(plan_steps):
            remaining_phase = max(0.0, phase_end - self._elapsed_s)
            if remaining_phase <= 0.0:
                break
            at_s = plan_step.get("at_s")
            if at_s is not None:
                self._wait_for_anchor(at_s, phase_end)
                remaining_phase = max(0.0, phase_end - self._elapsed_s)
                if remaining_phase <= 0.0:
                    break
                next_at = (
                    plan_steps[order + 1].get("at_s")
                    if order + 1 < len(plan_steps) else None
                )
                available = self._anchor_action_window(next_at, phase_end, cap_s=0.6)
            else:
                slot_end = min(phase_end, phase_start + slot * (order + 1))
                available = min(
                    max(0.0, slot_end - self._elapsed_s),
                    remaining_phase,
                )
            if available <= 0.0:
                continue
            target_index = int(plan_step.get("target_index", order)) % len(cards)
            action = str(plan_step.get("action") or "focus")
            item = focus[target_index % len(focus)] if focus else None
            label = None
            if item is not None:
                label = Text(f"{item['expr']}: {item['note']}"[:48], font=_font(props),
                             font_size=15, color=palette["accent"])
                _fit_width(label, limit)
                label.to_edge(DOWN, buff=0.55)
            extra_action = action if (anchors and action != "focus") else None
            if extra_action:
                action_time = available * 0.3
                available_for_focus = available - action_time
                self._anchor_action(cards[target_index], extra_action, action_time)
            else:
                available_for_focus = available
            zoom_time = available_for_focus * (0.5 if label is not None else 1.0)
            zoom = zoom or 1.0
            # scale() is multiplicative: pass the relative factor that yields 0.78.
            self.play_timed(
                self.camera.frame.animate.scale(0.78 / zoom).move_to(UP * (1.2 - target_index * 0.9)),
                run_time=zoom_time,
            )
            zoom = 0.78
            if label is not None:
                self.play_timed(FadeIn(label), run_time=available_for_focus - zoom_time)
        zoom = zoom or 1.0
        self.play_timed(
            self.camera.frame.animate.scale(1.0 / zoom).move_to(UP * 0),
            run_time=restore_budget,
        )
        _banner(self, props, palette["accent"], palette["surface"])
        self.finish_to_duration()


class CycleGraphScene(TokenizedScene):
    """Directed trusted cycle with feedback loop and no camera movement (`cycle_graph`)."""

    def construct(self) -> None:
        props = self.setup_tokens()
        palette = self.palette
        _title(self, props, palette)
        labels = _trusted_labels(props, "nodes", limit=6)
        if len(labels) < 2:
            raise RuntimeError("cycle_graph needs at least two trusted nodes")

        remaining = self._remaining_s()
        banner_s = min(0.3, remaining * 0.1)
        content_budget = max(0.0, remaining - banner_s)
        node_budget = content_budget * 0.45
        edge_budget = content_budget * 0.25
        anchor_budget = content_budget - node_budget - edge_budget
        node_time = node_budget / len(labels)
        edge_time = edge_budget / len(labels)
        radius = min(1.65, 1.1 + 0.1 * len(labels))
        nodes: List[VGroup] = []
        centers: List[Any] = []
        for index, label in enumerate(labels):
            angle = math.pi / 2.0 - 2.0 * math.pi * index / len(labels)
            center = RIGHT * (radius * math.cos(angle)) + UP * (radius * math.sin(angle) + 0.15)
            box = RoundedRectangle(
                width=1.15, height=0.46, corner_radius=0.08,
                fill_color=palette["bg"], fill_opacity=1,
                stroke_color=palette["accent"], stroke_width=1.5,
            )
            caption = Text(label, font=_font(props), font_size=14, color=palette["surface"])
            _fit_width(caption, 1.0)
            node = VGroup(box, caption).move_to(center)
            self.play_timed(FadeIn(node), run_time=node_time)
            nodes.append(node)
            centers.append(center)

        for index in range(len(nodes)):
            src = centers[index]
            dst = centers[(index + 1) % len(nodes)]
            arc = 0.35 if index == len(nodes) - 1 else 0.0
            edge = Arrow(start=src, end=dst, color=palette["accent"],
                         stroke_width=1.8, buff=0.25, path_arc=arc)
            self.play_timed(FadeIn(edge), run_time=edge_time)

        self.run_sub_beat_actions(nodes, budget_s=anchor_budget)
        _banner(self, props, palette["accent"], palette["surface"])
        self.finish_to_duration()


class AlgorithmDiagramScene(TokenizedScene):
    """Single-direction trusted node pipeline (`algorithm_diagram`)."""

    def construct(self) -> None:
        props = self.setup_tokens()
        palette = self.palette
        _title(self, props, palette)
        labels = _trusted_labels(props, "nodes", limit=6)
        if not labels:
            raise RuntimeError("algorithm_diagram needs trusted nodes")

        remaining = self._remaining_s()
        banner_s = min(0.3, remaining * 0.1)
        content_budget = max(0.0, remaining - banner_s)
        reveal_budget = content_budget * 0.65
        anchor_budget = content_budget - reveal_budget
        units = len(labels) + max(0, len(labels) - 1)
        unit_time = reveal_budget / max(1, units)
        limit = config.frame_width - 0.4
        spacing = min(0.95, 5.2 / len(labels))
        y = 2.3
        cards: List[VGroup] = []
        for index, label in enumerate(labels):
            box = RoundedRectangle(
                width=limit, height=0.56, corner_radius=0.09,
                fill_color=palette["bg"], fill_opacity=1,
                stroke_color=palette["accent"] if index == len(labels) - 1 else palette["sub"],
                stroke_width=1.8,
            )
            caption = Text(label, font=_font(props), font_size=18, color=palette["surface"])
            _fit_width(caption, limit - 0.3)
            card = VGroup(box, caption).move_to(UP * y)
            self.play_timed(FadeIn(card, shift=UP * 0.1), run_time=unit_time)
            cards.append(card)
            if index < len(labels) - 1:
                arrow = Arrow(
                    start=UP * (y - 0.30), end=UP * (y - spacing + 0.30),
                    color=palette["accent"], stroke_width=2, buff=0,
                )
                self.play_timed(FadeIn(arrow), run_time=unit_time)
            y -= spacing
        self.run_sub_beat_actions(cards, budget_s=anchor_budget)
        _banner(self, props, palette["accent"], palette["surface"])
        self.finish_to_duration()


class MathGraphScene(TokenizedScene):
    """Axes and polyline from trusted numeric points/series (`math_graph`)."""

    def construct(self) -> None:
        props = self.setup_tokens()
        palette = self.palette
        _title(self, props, palette)
        raw = props.get("points") or props.get("series") or []
        if not isinstance(raw, list) or not raw:
            raise RuntimeError("math_graph needs trusted points or series")
        def _parse_pairs(items: Any) -> List[tuple]:
            parsed: List[tuple] = []
            for item in items:
                if isinstance(item, dict):
                    x, y = item.get("x"), item.get("y")
                elif isinstance(item, (list, tuple)) and len(item) >= 2:
                    x, y = item[0], item[1]
                else:
                    raise RuntimeError("math_graph points must be finite numbers")
                if isinstance(x, bool) or isinstance(y, bool):
                    raise RuntimeError("math_graph points must be finite numbers, not booleans")
                if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
                    raise RuntimeError("math_graph points must be finite numbers")
                fx, fy = float(x), float(y)
                if not (math.isfinite(fx) and math.isfinite(fy)):
                    raise RuntimeError("math_graph points must be finite numbers")
                parsed.append((fx, fy))
            return parsed

        nested = (
            isinstance(raw[0], list) and bool(raw[0])
            and isinstance(raw[0][0], (list, dict))
        )
        if nested:
            pairs: List[tuple] = []
            for series_index, series in enumerate(raw):
                if not isinstance(series, (list, tuple)):
                    raise RuntimeError("math_graph series must be finite numeric points")
                series_pairs = _parse_pairs(series)
                if len(series_pairs) > _MAX_MATH_GRAPH_POINTS:
                    raise RuntimeError(
                        f"math_graph supports at most {_MAX_MATH_GRAPH_POINTS} trusted points"
                    )
                if series_index == 0:
                    pairs = series_pairs
        else:
            pairs = _parse_pairs(raw)
        if len(pairs) > _MAX_MATH_GRAPH_POINTS:
            raise RuntimeError(
                f"math_graph supports at most {_MAX_MATH_GRAPH_POINTS} trusted points"
            )
        if len(pairs) < 2:
            raise RuntimeError("math_graph needs at least two trusted numeric points")

        xs = [p[0] for p in pairs]
        ys = [p[1] for p in pairs]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        span_x = (max_x - min_x) or 1.0
        span_y = (max_y - min_y) or 1.0
        width, height = config.frame_width - 1.0, 3.6
        center_y = -0.2

        def _map(point):
            x, y = point
            return RIGHT * ((x - min_x) / span_x - 0.5) * width + UP * (
                (y - min_y) / span_y - 0.5
            ) * height + UP * center_y

        axis_x = Arrow(
            start=LEFT * (width / 2 + 0.25) + UP * center_y,
            end=RIGHT * (width / 2 + 0.25) + UP * center_y,
            color=palette["sub"], stroke_width=1.2, buff=0,
        )
        axis_y = Arrow(
            start=DOWN * (height / 2 + 0.2) + UP * center_y,
            end=UP * (height / 2 + 0.2) + UP * center_y,
            color=palette["sub"], stroke_width=1.2, buff=0,
        )
        coords = [_map(pair) for pair in pairs]
        remaining = self._remaining_s()
        banner_s = min(0.3, remaining * 0.1)
        content_budget = max(0.0, remaining - banner_s)
        axes_budget = content_budget * 0.08
        reveal_budget = content_budget * 0.62
        anchor_budget = content_budget - axes_budget - reveal_budget
        self.play_timed(FadeIn(VGroup(axis_x, axis_y)), run_time=axes_budget)
        units = len(coords) + max(0, len(coords) - 1)
        unit_time = reveal_budget / max(1, units)
        dots: List[RoundedRectangle] = []
        for index, coord in enumerate(coords):
            dot = RoundedRectangle(
                width=0.12, height=0.12, corner_radius=0.06,
                fill_color=palette["accent"], fill_opacity=1,
                stroke_width=0,
            )
            dot.move_to(coord)
            self.play_timed(FadeIn(dot), run_time=unit_time)
            dots.append(dot)
            if index > 0:
                segment = Arrow(
                    start=coords[index - 1], end=coord,
                    color=palette["surface"], stroke_width=2, buff=0,
                )
                self.play_timed(FadeIn(segment), run_time=unit_time)
        self.run_sub_beat_actions(dots, budget_s=anchor_budget)
        _banner(self, props, palette["accent"], palette["surface"])
        self.finish_to_duration()
