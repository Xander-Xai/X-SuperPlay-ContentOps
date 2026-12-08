#!/usr/bin/env python3
"""Deterministic generator for 1080x1920 editorial & technical backdrop PNGs.

Produces 4 zero-network, reproducible theme backdrops under ``assets/backdrops/``:
  - slate-editorial.png  : Deep slate blue-grey (#111622 -> #1D2638 spotlight + cool cyan/teal glow + hairline grid)
  - obsidian-studio.png  : Deep obsidian charcoal (#0E1116 -> #171D26 spotlight + amber/cyan ambient glow + grid)
  - warm-paper.png       : Editorial warm paper (#F3F1EC -> #FAF9F5 top-center light + fine paper fiber + grid)
  - pixel-grid.png       : 8-bit retro engineering grid (#191A24 -> #232636 center + 32px pixel grid + scanline)

Both HyperFrames and Manim (TokenizedScene) mount the exact same backdrop PNG so
multi-engine cuts have zero background color or texture jump.
"""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict, Tuple

import numpy as np
from PIL import Image

WIDTH = 1080
HEIGHT = 1920


def _hex_rgb(hex_str: str) -> Tuple[float, float, float]:
    s = hex_str.strip().lstrip("#")
    return float(int(s[0:2], 16)), float(int(s[2:4], 16)), float(int(s[4:6], 16))


def _make_base_gradient(
    base_hex: str,
    center_hex: str,
    *,
    cx: float = 0.50,
    cy: float = 0.42,
    rx: float = 0.62,
    ry: float = 0.50,
    power: float = 1.6,
) -> np.ndarray:
    """Create smooth radial spotlight interpolation between edge base and center lift."""
    ys = np.linspace(0.0, 1.0, HEIGHT, dtype=np.float32)[:, None]
    xs = np.linspace(0.0, 1.0, WIDTH, dtype=np.float32)[None, :]
    dist2 = ((xs - cx) / rx) ** 2 + ((ys - cy) / ry) ** 2
    falloff = np.exp(-np.power(np.clip(dist2, 0.0, 8.0), power * 0.5))[:, :, None]

    base = np.array(_hex_rgb(base_hex), dtype=np.float32)[None, None, :]
    center = np.array(_hex_rgb(center_hex), dtype=np.float32)[None, None, :]
    return base + (center - base) * falloff


def _add_glow_orb(
    canvas: np.ndarray,
    color_hex: str,
    *,
    cx: float,
    cy: float,
    radius: float,
    strength: float,
) -> np.ndarray:
    ys = np.linspace(0.0, float(HEIGHT) / WIDTH, HEIGHT, dtype=np.float32)[:, None]
    xs = np.linspace(0.0, 1.0, WIDTH, dtype=np.float32)[None, :]
    d2 = ((xs - cx) ** 2 + (ys - cy * (HEIGHT / WIDTH)) ** 2) / max(1e-4, radius ** 2)
    mask = np.exp(-d2 * 2.4)[:, :, None] * float(strength)
    orb = np.array(_hex_rgb(color_hex), dtype=np.float32)[None, None, :]
    return canvas + (orb - canvas) * np.clip(mask, 0.0, 1.0)


def _add_engineering_grid(
    canvas: np.ndarray,
    line_hex: str,
    line_alpha: float,
    dot_hex: str,
    dot_alpha: float,
    *,
    step_px: int = 72,
    major_every: int = 4,
) -> np.ndarray:
    line_col = np.array(_hex_rgb(line_hex), dtype=np.float32)
    dot_col = np.array(_hex_rgb(dot_hex), dtype=np.float32)

    ys = np.arange(HEIGHT, dtype=np.int32)
    xs = np.arange(WIDTH, dtype=np.int32)
    x_mod = xs % step_px == 0
    y_mod = ys % step_px == 0
    x_maj = xs % (step_px * major_every) == 0
    y_maj = ys % (step_px * major_every) == 0

    grid_mask = np.zeros((HEIGHT, WIDTH), dtype=np.float32)
    grid_mask[y_mod, :] = line_alpha
    grid_mask[:, x_mod] = np.maximum(grid_mask[:, x_mod], line_alpha)
    grid_mask[y_maj, :] = np.maximum(grid_mask[y_maj, :], line_alpha * 1.75)
    grid_mask[:, x_maj] = np.maximum(grid_mask[:, x_maj], line_alpha * 1.75)

    # Fade grid slightly near outer vertical borders so safe-margin color stays calm
    edge_x = np.minimum(xs, WIDTH - 1 - xs) / 48.0
    edge_atten = np.clip(edge_x, 0.25, 1.0)[None, :]
    grid_mask = (grid_mask * edge_atten)[:, :, None]
    out = canvas * (1.0 - grid_mask) + line_col[None, None, :] * grid_mask

    # Crisp 3x3 intersection ticks on major intersections
    dot_mask = np.zeros((HEIGHT, WIDTH), dtype=np.float32)
    for yy in range(0, HEIGHT, step_px):
        for xx in range(0, WIDTH, step_px):
            if xx < 36 or xx > WIDTH - 36:
                continue
            y0, y1 = max(0, yy - 1), min(HEIGHT, yy + 2)
            x0, x1 = max(0, xx - 1), min(WIDTH, xx + 2)
            mult = 1.4 if (yy % (step_px * major_every) == 0 and xx % (step_px * major_every) == 0) else 0.75
            dot_mask[y0:y1, x0:x1] = np.maximum(dot_mask[y0:y1, x0:x1], dot_alpha * mult)
    dm = dot_mask[:, :, None]
    return out * (1.0 - dm) + dot_col[None, None, :] * dm


def _add_micro_grain(canvas: np.ndarray, *, seed: int, amplitude: float) -> np.ndarray:
    rng = np.random.default_rng(seed)
    grain = rng.normal(0.0, amplitude, size=(HEIGHT, WIDTH, 1)).astype(np.float32)
    return canvas + grain


def build_slate_editorial() -> Image.Image:
    # Base #111622, centered radial spotlight #1D2638 + cool cyan/teal ambient glow
    c = _make_base_gradient("#111622", "#1D2638", cx=0.50, cy=0.40, rx=0.64, ry=0.48, power=1.55)
    c = _add_glow_orb(c, "#38BDF8", cx=0.80, cy=0.22, radius=0.52, strength=0.075)
    c = _add_glow_orb(c, "#157F8B", cx=0.20, cy=0.76, radius=0.58, strength=0.070)
    c = _add_engineering_grid(c, "#94A3B8", 0.055, "#38BDF8", 0.16, step_px=72, major_every=4)
    c = _add_micro_grain(c, seed=202601, amplitude=2.2)
    return Image.fromarray(np.clip(np.round(c), 0, 255).astype(np.uint8), mode="RGB")


def build_obsidian_studio() -> Image.Image:
    # Base #0E1116, center #171D26 + cool cyan & warm amber studio lights
    c = _make_base_gradient("#0E1116", "#171D26", cx=0.50, cy=0.42, rx=0.62, ry=0.46, power=1.6)
    c = _add_glow_orb(c, "#22D3EE", cx=0.82, cy=0.20, radius=0.50, strength=0.085)
    c = _add_glow_orb(c, "#F59E0B", cx=0.18, cy=0.78, radius=0.55, strength=0.055)
    c = _add_engineering_grid(c, "#CBD5E1", 0.045, "#22D3EE", 0.15, step_px=72, major_every=4)
    c = _add_micro_grain(c, seed=202602, amplitude=2.1)
    return Image.fromarray(np.clip(np.round(c), 0, 255).astype(np.uint8), mode="RGB")


def build_warm_paper() -> Image.Image:
    # Base #F3F1EC, soft top-center warm highlight #FAF9F5 + subtle warm-cool fiber
    c = _make_base_gradient("#F3F1EC", "#FAF9F5", cx=0.50, cy=0.34, rx=0.68, ry=0.50, power=1.45)
    c = _add_glow_orb(c, "#087FA6", cx=0.84, cy=0.18, radius=0.52, strength=0.045)
    c = _add_glow_orb(c, "#D6C9B4", cx=0.18, cy=0.80, radius=0.56, strength=0.075)
    c = _add_engineering_grid(c, "#18181B", 0.040, "#087FA6", 0.12, step_px=72, major_every=4)
    c = _add_micro_grain(c, seed=202603, amplitude=1.8)
    return Image.fromarray(np.clip(np.round(c), 0, 255).astype(np.uint8), mode="RGB")


def build_pixel_grid() -> Image.Image:
    # 8-bit retro engineering grid (#191A24 -> #232636 + 32px pixel grid + subtle scanline)
    c = _make_base_gradient("#191A24", "#232636", cx=0.50, cy=0.44, rx=0.65, ry=0.50, power=1.5)
    c = _add_glow_orb(c, "#FB923C", cx=0.82, cy=0.22, radius=0.46, strength=0.045)
    c = _add_glow_orb(c, "#4ADE80", cx=0.20, cy=0.76, radius=0.48, strength=0.040)
    c = _add_engineering_grid(c, "#E2E8F0", 0.052, "#FB923C", 0.18, step_px=32, major_every=4)
    # Subtle 4px CRT scanline modulation (gentle, zero flicker)
    scan = np.ones((HEIGHT, 1, 1), dtype=np.float32)
    scan[1::4, 0, 0] = 0.965
    c = c * scan
    c = _add_micro_grain(c, seed=202604, amplitude=1.6)
    return Image.fromarray(np.clip(np.round(c), 0, 255).astype(np.uint8), mode="RGB")


BUILDERS: Dict[str, callable] = {
    "slate-editorial.png": build_slate_editorial,
    "obsidian-studio.png": build_obsidian_studio,
    "warm-paper.png": build_warm_paper,
    "pixel-grid.png": build_pixel_grid,
}


def generate_all(out_dir: Path) -> Dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written: Dict[str, Path] = {}
    for fname, builder in BUILDERS.items():
        img = builder()
        target = out_dir / fname
        img.save(target, format="PNG", optimize=True)
        written[fname] = target
    return written


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate 4 deterministic 1080x1920 backdrop PNGs.")
    parser.add_argument("--out-dir", default="", help="Output directory (defaults to script parent)")
    args = parser.parse_args()
    out_dir = Path(args.out_dir).resolve() if args.out_dir else Path(__file__).resolve().parent
    written = generate_all(out_dir)
    for name, path in written.items():
        print(f"generated {name}: {path.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
