#!/usr/bin/env python3
"""Import a MotionClone generated rebuild (`project.json`) into a sanitized ContentOps MotionPack.

Enforces 6 sequential gates:
  1. Security & micro-module complexity guard (no video/canvas/large rasters; <=12s, <=120 layers unless --allow-complex)
  2. Semantic CSS sanitization & account `brand.palette` mapping (zero gradients/shadows/blur/rotation)
  3. Group-aware Douyin safe-zone re-layout (1080x1920, safe box 856x1440)
  4. Text slot extraction (`{{slot.text_01}}`, ...)
  5. Three-stage phase-anchored retiming (`enter`, `stage_anchors`, `exit`)
  6. Mandatory VISUAL_SUPPORT evidence-boundary metadata

Zero MotionClone source code (.py/.js/.html/.ttf) is ever copied; only structural layer data is consumed.
"""

from __future__ import annotations

import argparse
import colorsys
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
for cand in (ROOT / "src", ROOT / "scripts"):
    if str(cand) not in sys.path:
        sys.path.insert(0, str(cand))

from contentops.accounts import PACK_ID_RE  # noqa: E402
from contentops.media.motion_pack import (  # noqa: E402
    PACK_MANIFEST_SCHEMA,
    PACK_SCHEMA,
    PACKS_ROOT,
    MotionPackError,
    assert_pack_css_safe,
)

HEX_RE = re.compile(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{8}|[0-9a-fA-F]{3})\b")
RGB_RE = re.compile(r"rgba?\(\s*([0-9.]+)\s*,\s*([0-9.]+)\s*,\s*([0-9.]+)(?:\s*,\s*([0-9.]+))?\s*\)", re.I)
GRADIENT_RE = re.compile(r"(repeating-)?(linear|radial)-gradient\s*\(", re.I)
PX_VALUE_RE = re.compile(r"(-?\d+(?:\.\d+)?)px\b", re.I)
MEDIA_REF_RE = re.compile(r"<\s*(?:video|canvas)\b|createElement\(['\"](?:video|canvas)['\"]\)|source\.mp4|input\.bin|reference-\d", re.I)
RASTER_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp"})
VIDEO_EXTS = frozenset({".mp4", ".webm", ".mov", ".gif"})

MAX_MICRO_DURATION_S = 12.0
MAX_MICRO_LAYERS = 120


class ImportGateError(RuntimeError):
    """Fail-closed error raised by any of the 6 MotionClone import gates."""


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_account_palette(account_slug: str) -> Dict[str, str]:
    dna_path = ROOT / "config" / "accounts" / f"{account_slug}.json"
    if not dna_path.is_file():
        raise ImportGateError(f"account DNA not found: {dna_path}")
    dna = json.loads(dna_path.read_text(encoding="utf-8"))
    pal = ((dna.get("brand") or {}).get("palette") or {})
    required = ("base", "surface", "ink", "muted", "accent", "problem")
    missing = [k for k in required if not re.fullmatch(r"#[0-9A-Fa-f]{6}", str(pal.get(k) or ""))]
    if missing:
        raise ImportGateError(f"{account_slug}: brand.palette missing valid hex for {missing}")
    return {k: str(pal[k]).upper() for k in required}


def _load_douyin_safe_zone() -> Dict[str, int]:
    default_sz = {
        "width_px": 1080,
        "height_px": 1920,
        "top_px": 120,
        "left_px": 64,
        "right_px": 160,
        "bottom_px": 360,
    }
    dt_path = ROOT / "config" / "design_tokens.json"
    if not dt_path.is_file():
        return default_sz
    doc = json.loads(dt_path.read_text(encoding="utf-8"))
    sz = dict(((doc.get("safe_zones") or {}).get("douyin")) or {})
    return {k: int(sz.get(k, default_sz[k])) for k in default_sz}


def _parse_rgb_first(expr: str) -> Optional[Tuple[int, int, int, float]]:
    m_hex = HEX_RE.search(expr)
    if m_hex:
        raw = m_hex.group(1)
        if len(raw) == 3:
            r, g, b = (int(c * 2, 16) for c in raw)
            return r, g, b, 1.0
        if len(raw) >= 6:
            r = int(raw[0:2], 16)
            g = int(raw[2:4], 16)
            b = int(raw[4:6], 16)
            a = int(raw[6:8], 16) / 255.0 if len(raw) == 8 else 1.0
            return r, g, b, a
    m_rgb = RGB_RE.search(expr)
    if m_rgb:
        r = max(0, min(255, int(round(float(m_rgb.group(1))))))
        g = max(0, min(255, int(round(float(m_rgb.group(2))))))
        b = max(0, min(255, int(round(float(m_rgb.group(3))))))
        a = float(m_rgb.group(4)) if m_rgb.group(4) is not None else 1.0
        return r, g, b, max(0.0, min(1.0, a))
    if "white" in expr.casefold():
        return 255, 255, 255, 1.0
    if "black" in expr.casefold():
        return 0, 0, 0, 1.0
    return None


def _luminance(rgb: Tuple[int, int, int]) -> float:
    return (0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]) / 255.0


def _classify_color_role(
    rgba: Tuple[int, int, int, float],
    *,
    layer_kind: str,
    css_key: str,
    bg_luma: float,
) -> str:
    r, g, b, _a = rgba
    h, s, _v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    luma = _luminance((r, g, b))
    deg = h * 360.0

    # Chromatic colors first: red/crimson -> problem, other saturated hues -> accent
    if s >= 0.24:
        if deg <= 22.0 or deg >= 332.0:
            return "problem"
        return "accent"

    dark_source = bg_luma < 0.45
    contrast = abs(luma - bg_luma)

    if layer_kind == "text" and css_key == "color":
        if contrast >= 0.38:
            return "ink"
        return "muted"

    if css_key in ("stroke", "borderColor"):
        return "muted"

    if css_key in ("background", "backgroundColor", "fill"):
        if contrast < 0.04:
            return "base"
        if dark_source:
            # Dark cards / light neutral badges on dark bg
            if luma >= 0.72:
                return "ink" if layer_kind == "path" else "surface"
            if luma >= 0.35:
                return "muted"
            return "surface"
        # Light source bg
        if luma >= 0.86:
            return "surface"
        if luma <= 0.28:
            return "ink"
        return "muted"

    return "ink" if contrast >= 0.45 else "muted"


def _scale_px_string(val: str, scale: float, *, min_px: Optional[float] = None) -> str:
    def _repl(match: re.Match[str]) -> str:
        num = float(match.group(1))
        scaled = num * scale
        if min_px is not None and num > 0:
            scaled = max(min_px, scaled)
        if abs(scaled - round(scaled)) < 0.05:
            return f"{int(round(scaled))}px"
        return f"{scaled:.2f}px"

    return PX_VALUE_RE.sub(_repl, val)


def _guess_text_role(text: str, font_size_px: float, opacity_val: float) -> str:
    if opacity_val <= 0.25 or text.count("\n") >= 3:
        return "decorative"
    if font_size_px >= 42.0:
        return "headline"
    if len(text.strip()) <= 12 and font_size_px >= 28.0:
        return "label"
    if any(ch.isdigit() for ch in text) and len(text.strip()) <= 18:
        return "metric"
    return "subhead" if font_size_px >= 26.0 else "body"


def _gate1_security_and_complexity(
    source_dir: Path,
    *,
    allow_complex: bool,
) -> Tuple[Dict[str, Any], str]:
    if not source_dir.is_dir():
        raise ImportGateError(f"source directory not found: {source_dir}")
    project_json_path = source_dir / "project.json"
    if not project_json_path.is_file():
        raise ImportGateError(f"missing project.json in {source_dir}")

    raw_project_text = project_json_path.read_text(encoding="utf-8")
    try:
        project_doc = json.loads(raw_project_text)
    except ValueError as exc:
        raise ImportGateError(f"invalid project.json: {exc}") from None

    if not isinstance(project_doc, dict) or not isinstance(project_doc.get("layers"), list):
        raise ImportGateError("project.json must be an object containing a `layers` list")

    # Reject pseudo-rebuilds referencing source video/canvas/reference frames
    if MEDIA_REF_RE.search(raw_project_text):
        raise ImportGateError("pseudo-rebuild rejected: project.json references video/canvas/source media")
    index_html_path = source_dir / "index.html"
    if index_html_path.is_file():
        html_text = index_html_path.read_text(encoding="utf-8", errors="replace")
        if MEDIA_REF_RE.search(html_text):
            raise ImportGateError("pseudo-rebuild rejected: index.html references video/canvas/source media")

    src_w = int(project_doc.get("width") or 0)
    src_h = int(project_doc.get("height") or 0)
    if src_w <= 0 or src_h <= 0:
        raise ImportGateError(f"invalid canvas dimensions in project.json: {src_w}x{src_h}")

    assets_dir = source_dir / "assets"
    if assets_dir.is_dir():
        raster_count = 0
        for item in assets_dir.iterdir():
            if not item.is_file():
                continue
            name_low = item.name.casefold()
            # Explicitly ignore MotionClone's retained audio and bundled Agbalumo font
            if name_low == "audio.m4a" or name_low.startswith("agbalumo"):
                continue
            ext = item.suffix.casefold()
            if ext in VIDEO_EXTS:
                raise ImportGateError(f"pseudo-rebuild rejected: video asset {item.name!r} present in assets/")
            if ext in RASTER_EXTS:
                raster_count += 1
                with Image.open(item) as im:
                    if im.width * im.height > src_w * src_h * 0.12:
                        raise ImportGateError(
                            f"pseudo-rebuild rejected: raster asset {item.name!r} ({im.width}x{im.height}) exceeds 12% frame area"
                        )
        if raster_count > 12:
            raise ImportGateError(f"pseudo-rebuild rejected: too many raster assets ({raster_count} > 12)")

    layers = list(project_doc.get("layers") or [])
    duration_s = float(project_doc.get("duration") or 0.0)
    if duration_s <= 0.0 and layers:
        duration_s = max(float(l.get("end") or 0.0) for l in layers)

    if not allow_complex:
        if duration_s > MAX_MICRO_DURATION_S or len(layers) > MAX_MICRO_LAYERS:
            raise ImportGateError(
                f"请先在 MotionClone 切分为 3–8 秒单机制微模块（或显式传入 --allow-complex）；"
                f"当前 duration={duration_s:.2f}s (limit {MAX_MICRO_DURATION_S}s), layers={len(layers)} (limit {MAX_MICRO_LAYERS})"
            )

    return project_doc, _sha256_file(project_json_path)


def import_motionclone_pack(
    *,
    source_dir: Path,
    account_slug: str,
    pack_id: str,
    beat_type: str,
    allow_complex: bool = False,
    packs_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Run all 6 gates on `source_dir` and write `pack.json` + `pack_manifest.json`."""
    if not PACK_ID_RE.fullmatch(pack_id):
        raise ImportGateError(f"invalid pack_id {pack_id!r}; expected lowercase slug matching ^[a-z0-9][a-z0-9_-]{{0,63}}$")

    palette = _load_account_palette(account_slug)
    safe_zone = _load_douyin_safe_zone()
    project_doc, project_sha256 = _gate1_security_and_complexity(source_dir, allow_complex=allow_complex)

    src_w = float(project_doc.get("width") or 1080.0)
    src_h = float(project_doc.get("height") or 1920.0)
    layers_in: List[Dict[str, Any]] = [dict(l) for l in (project_doc.get("layers") or [])]
    duration_s = float(project_doc.get("duration") or max((float(l.get("end") or 0.0) for l in layers_in), default=5.0))

    safe_left = float(safe_zone["left_px"])
    safe_top = float(safe_zone["top_px"])
    safe_w = float(safe_zone["width_px"] - safe_zone["left_px"] - safe_zone["right_px"])
    safe_h = float(safe_zone["height_px"] - safe_zone["top_px"] - safe_zone["bottom_px"])
    scale = min(safe_w / src_w, safe_h / src_h)
    offset_x = safe_left + (safe_w - src_w * scale) / 2.0
    offset_y = safe_top + (safe_h - src_h * scale) / 2.0

    root_bg_rgba = _parse_rgb_first(str(project_doc.get("background") or "#101923")) or (16, 25, 35, 1.0)
    root_bg_luma = _luminance(root_bg_rgba[:3])

    report: Dict[str, int] = {
        "background_layers_stripped": 0,
        "gradients_downgraded": 0,
        "box_shadows_downgraded": 0,
        "text_shadows_stripped": 0,
        "filters_stripped": 0,
        "rotations_zeroed": 0,
        "fonts_mapped": 0,
        "colors_mapped_to_palette": 0,
        "slots_extracted": 0,
        "forbidden_css_hits_remaining": 0,
    }

    layers_out: List[Dict[str, Any]] = []
    slots_manifest: List[Dict[str, Any]] = []
    dropped_group_ids: set[str] = set()
    kept_ids: set[str] = set()
    visual_change_norm_times: set[float] = {0.0, 1.0}

    for layer in layers_in:
        lid = str(layer.get("id") or "")
        parent = str(layer.get("parent") or "")
        kind = str(layer.get("kind") or "rect")
        style_in = dict(layer.get("style") or {})
        frames_in = [dict(f) for f in (layer.get("frames") or [])]
        if not frames_in or parent in dropped_group_ids:
            continue

        # Detect full-canvas background / gradient texture plates
        f0 = frames_in[0]
        is_full_canvas = (
            parent == ""
            and kind == "rect"
            and float(f0.get("x", 0.0)) <= 6.0
            and float(f0.get("y", 0.0)) <= 6.0
            and float(f0.get("w", 0.0)) >= src_w * 0.94
            and float(f0.get("h", 0.0)) >= src_h * 0.94
        )
        bg_raw = str(style_in.get("background") or style_in.get("backgroundImage") or style_in.get("backgroundColor") or "")
        if lid.endswith("___background") or (is_full_canvas and ("backgroundtexture" in lid.casefold() or GRADIENT_RE.search(bg_raw) or not style_in.get("border"))):
            report["background_layers_stripped"] += 1
            if GRADIENT_RE.search(bg_raw):
                report["gradients_downgraded"] += 1
            continue

        # Gate 2: Sanitize styles & map to account palette
        style_out: Dict[str, str] = {}
        palette_roles: Dict[str, str] = {}
        had_box_shadow = False

        for k, raw_v in style_in.items():
            k_str = str(k)
            v_str = str(raw_v)
            k_low = k_str.casefold()

            if k_low in ("boxshadow", "box-shadow"):
                report["box_shadows_downgraded"] += 1
                had_box_shadow = True
                continue
            if k_low in ("textshadow", "text-shadow"):
                report["text_shadows_stripped"] += 1
                continue
            if k_low in ("filter", "backdropfilter", "backdrop-filter"):
                report["filters_stripped"] += 1
                continue
            if k_low in ("fontfamily", "font-family"):
                report["fonts_mapped"] += 1
                low_font = v_str.casefold()
                if any(tok in low_font for tok in ("consolas", "courier", "mono")):
                    style_out["fontFamily"] = '"ContentOpsMono", "Consolas", monospace'
                else:
                    style_out["fontFamily"] = '"ContentOpsSans", "Microsoft YaHei", sans-serif'
                continue

            if k_low in ("background", "backgroundimage", "backgroundcolor"):
                target_key = "background"
                if GRADIENT_RE.search(v_str):
                    report["gradients_downgraded"] += 1
                parsed = _parse_rgb_first(v_str)
                if parsed is not None:
                    role = _classify_color_role(parsed, layer_kind=kind, css_key=target_key, bg_luma=root_bg_luma)
                    report["colors_mapped_to_palette"] += 1
                    palette_roles[target_key] = role
                    if parsed[3] < 0.85 and role != "accent":
                        rgb_hex = palette[role].lstrip("#")
                        rr, gg, bb = int(rgb_hex[0:2], 16), int(rgb_hex[2:4], 16), int(rgb_hex[4:6], 16)
                        style_out[target_key] = f"rgba({rr}, {gg}, {bb}, {parsed[3]:.3f})"
                        palette_roles.pop(target_key, None)
                    else:
                        style_out[target_key] = palette[role]
                elif "transparent" in v_str.casefold() or v_str.strip().lower() == "none":
                    style_out[target_key] = "transparent"
                continue

            if k_low in ("color", "fill", "stroke"):
                parsed = _parse_rgb_first(v_str)
                if parsed is not None:
                    role = _classify_color_role(parsed, layer_kind=kind, css_key=k_str, bg_luma=root_bg_luma)
                    report["colors_mapped_to_palette"] += 1
                    palette_roles[k_str] = role
                    style_out[k_str] = palette[role]
                elif v_str.strip().lower() == "none":
                    style_out[k_str] = "none"
                continue

            if k_low in ("border", "bordertop", "borderright", "borderbottom", "borderleft"):
                scaled_border = _scale_px_string(v_str, scale, min_px=1.0)
                parsed = _parse_rgb_first(scaled_border)
                if parsed is not None:
                    role = _classify_color_role(parsed, layer_kind=kind, css_key="borderColor", bg_luma=root_bg_luma)
                    report["colors_mapped_to_palette"] += 1
                    if parsed[3] < 0.65:
                        ink_hex = palette["ink"].lstrip("#")
                        rr, gg, bb = int(ink_hex[0:2], 16), int(ink_hex[2:4], 16), int(ink_hex[4:6], 16)
                        scaled_border = HEX_RE.sub(f"rgba({rr}, {gg}, {bb}, {parsed[3]:.3f})", scaled_border, count=1)
                    else:
                        scaled_border = HEX_RE.sub(palette[role], scaled_border, count=1)
                        scaled_border = RGB_RE.sub(palette[role], scaled_border, count=1)
                style_out[k_str] = scaled_border
                continue

            if k_low in ("fontsize", "lineheight", "borderradius", "letterspacing", "padding", "strokewidth", "clippath"):
                min_px = 14.0 if (k_low == "fontsize" and parent == "") else None
                style_out[k_str] = _scale_px_string(v_str, scale, min_px=min_px)
                continue

            style_out[k_str] = v_str

        if had_box_shadow and not any(k.casefold().startswith("border") for k in style_out):
            style_out["border"] = "1px solid rgba(24, 24, 27, 0.14)"
            palette_roles["borderHairline"] = "muted"

        if kind == "text" and "fontFamily" not in style_out:
            report["fonts_mapped"] += 1
            style_out["fontFamily"] = '"ContentOpsSans", "Microsoft YaHei", sans-serif'

        # Gate 3: Group-aware Douyin safe-zone coordinate mapping
        frames_out: List[Dict[str, Any]] = []
        is_child = bool(parent)
        for fr in frames_in:
            rot = float(fr.get("rotation") or 0.0)
            if abs(rot) > 1e-6:
                report["rotations_zeroed"] += 1
            x_val = float(fr.get("x") or 0.0) * scale + (0.0 if is_child else offset_x)
            y_val = float(fr.get("y") or 0.0) * scale + (0.0 if is_child else offset_y)
            w_val = max(1.0, float(fr.get("w") or 1.0) * scale)
            h_val = max(1.0, float(fr.get("h") or 1.0) * scale)
            t_sec = max(0.0, min(duration_s, float(fr.get("t") or 0.0)))
            norm_t = round(t_sec / max(0.001, duration_s), 5)
            frames_out.append({
                "norm_t": norm_t,
                "x": round(x_val, 2),
                "y": round(y_val, 2),
                "w": round(w_val, 2),
                "h": round(h_val, 2),
                "opacity": round(max(0.0, min(1.0, float(fr.get("opacity", 1.0)))), 4),
                "rotation": 0.0,
                "reveal": round(max(0.0, min(1.0, float(fr.get("reveal", 1.0)))), 4),
            })

        # Gate 4: Text slot extraction
        layer_text = str(layer.get("text") or "")
        if kind == "text":
            report["slots_extracted"] += 1
            slot_id = f"text_{report['slots_extracted']:02d}"
            fs_match = PX_VALUE_RE.search(str(style_out.get("fontSize") or "32px"))
            fs_px = float(fs_match.group(1)) if fs_match else 32.0
            op_val = float(style_out.get("opacity") or frames_out[0]["opacity"])
            box_w = float(frames_out[0]["w"])
            max_chars = max(2, min(36, int(round(box_w / max(18.0, fs_px * 0.95)))))
            slots_manifest.append({
                "slot_id": slot_id,
                "layer_id": lid,
                "original_text": layer_text,
                "original_char_count": len(re.sub(r"\s+", "", layer_text)),
                "suggested_max_zh_chars": max_chars,
                "role_guess": _guess_text_role(layer_text, fs_px, op_val),
            })
            layer_text = f"{{{{slot.{slot_id}}}}}"

        # Gate 5: Normalized layer timing + anchor extraction
        l_start_s = max(0.0, min(duration_s, float(layer.get("start") or 0.0)))
        l_end_s = max(l_start_s + 0.05, min(duration_s, float(layer.get("end") or duration_s)))
        norm_start = round(l_start_s / max(0.001, duration_s), 5)
        norm_end = round(l_end_s / max(0.001, duration_s), 5)

        if 0.02 <= norm_start <= 0.96:
            visual_change_norm_times.add(round(norm_start, 3))
        if 0.05 <= norm_end <= 0.96:
            visual_change_norm_times.add(round(norm_end, 3))
        for fa, fb in zip(frames_out, frames_out[1:]):
            delta = max(
                abs(fb["x"] - fa["x"]),
                abs(fb["y"] - fa["y"]),
                abs(fb["w"] - fa["w"]),
                abs(fb["h"] - fa["h"]),
                abs(fb["opacity"] - fa["opacity"]) * 100.0,
                abs(fb["reveal"] - fa["reveal"]) * 100.0,
            )
            if delta >= 12.0 and 0.02 <= fb["norm_t"] <= 0.96:
                visual_change_norm_times.add(round(fb["norm_t"], 3))

        layers_out.append({
            "id": lid,
            "parent": parent,
            "kind": kind,
            "text": layer_text,
            "path": str(layer.get("path") or ""),
            "style": style_out,
            **({"palette_roles": palette_roles} if palette_roles else {}),
            "norm_start": norm_start,
            "norm_end": norm_end,
            "frames": frames_out,
        })
        kept_ids.add(lid)

    # Filter out orphan children if parent was stripped
    layers_out = [l for l in layers_out if not l["parent"] or l["parent"] in kept_ids]

    # Consolidate 3-stage anchors: ensure opening <=0.35 and max normalized gap <=0.40
    sorted_t = sorted(visual_change_norm_times)
    if not any(0.04 <= t <= 0.35 for t in sorted_t):
        sorted_t.append(0.24)
        sorted_t.sort()
    filled_t: List[float] = [sorted_t[0]]
    for nt in sorted_t[1:]:
        while nt - filled_t[-1] > 0.40:
            filled_t.append(round(filled_t[-1] + 0.34, 3))
        if nt - filled_t[-1] >= 0.08 or nt == 1.0:
            filled_t.append(nt)
    if filled_t[-1] < 1.0:
        filled_t.append(1.0)

    stage_anchors: List[Dict[str, Any]] = []
    for idx, nt in enumerate(filled_t):
        if nt <= 0.001:
            lbl = "enter_start"
        elif nt >= 0.999:
            lbl = "exit_end"
        else:
            lbl = f"stage_{idx:02d}"
        stage_anchors.append({
            "id": f"anchor_{idx + 1:02d}",
            "norm_t": round(nt, 4),
            "label": lbl,
            "trigger_slot": f"kw_{idx + 1:02d}",
        })

    pack_doc: Dict[str, Any] = {
        "schema": PACK_SCHEMA,
        "pack_id": pack_id,
        "account_slug": account_slug,
        "beat_type": beat_type,
        "canvas": {"width": safe_zone["width_px"], "height": safe_zone["height_px"], "fps": 30},
        "timing_contract": {
            "source_duration_s": round(duration_s, 4),
            "enter_ms": 260,
            "exit_ms": 240,
            "min_duration_ms": 1500,
            "recommended_duration_ms": [3000, 9000],
            "max_static_gap_ms": 4000,
            "opening_change_within_ms": 3000,
            "stage_anchors": stage_anchors,
        },
        "layers": layers_out,
    }

    # Final Gate 2 CSS self-audit
    try:
        assert_pack_css_safe(pack_doc)
    except MotionPackError as exc:
        report["forbidden_css_hits_remaining"] += 1
        raise ImportGateError(f"sanitized pack still failed CSS safety audit: {exc}") from None

    # Gate 6: Mandatory VISUAL_SUPPORT manifest
    manifest_doc: Dict[str, Any] = {
        "schema": PACK_MANIFEST_SCHEMA,
        "pack_id": pack_id,
        "imported_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "account_slug": account_slug,
        "beat_type": beat_type,
        "supported_beat_types": [beat_type],
        "source_type": "motionclone_sanitized_pack",
        "generated": True,
        "evidence_capable": False,
        "use": "VISUAL_SUPPORT",
        "production_ready": False,
        "publish_authorized": False,
        "source_metadata": {
            "source_width": int(src_w),
            "source_height": int(src_h),
            "source_duration_s": round(duration_s, 4),
            "source_layers_count": len(layers_in),
            "exported_layers_count": len(layers_out),
            "source_project_sha256": project_sha256,
        },
        "safe_zone_transform": {
            "target_width": safe_zone["width_px"],
            "target_height": safe_zone["height_px"],
            "safe_box": {
                "left": int(safe_left),
                "top": int(safe_top),
                "width": int(safe_w),
                "height": int(safe_h),
            },
            "scale": round(scale, 6),
            "offset_x": round(offset_x, 2),
            "offset_y": round(offset_y, 2),
        },
        "sanitization_report": report,
        "slots": slots_manifest,
        "timing_contract": pack_doc["timing_contract"],
    }

    dest_dir = Path(packs_root or PACKS_ROOT) / pack_id
    dest_dir.mkdir(parents=True, exist_ok=True)
    pack_path = dest_dir / "pack.json"
    manifest_path = dest_dir / "pack_manifest.json"
    pack_path.write_text(json.dumps(pack_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    manifest_path.write_text(json.dumps(manifest_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    return {
        "ok": True,
        "pack_id": pack_id,
        "account_slug": account_slug,
        "beat_type": beat_type,
        "pack_path": pack_path.as_posix(),
        "manifest_path": manifest_path.as_posix(),
        "sanitization_report": report,
        "slots_count": len(slots_manifest),
        "exported_layers": len(layers_out),
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Import MotionClone rebuild project.json into a sanitized MotionPack.")
    parser.add_argument("--source", required=True, help="External MotionClone rebuild directory containing project.json")
    parser.add_argument("--account", required=True, help="Target account slug (e.g. x-superplay-1024)")
    parser.add_argument("--pack-id", required=True, help="Output template pack ID under templates/video/packs/<pack_id>")
    parser.add_argument("--beat-type", required=True, help="Target beat_type slot (e.g. CONCEPT_CARD, HOOK_FULL, PIP_OVERLAY)")
    parser.add_argument("--allow-complex", action="store_true", help="Allow clips >12s or >120 layers")
    parser.add_argument("--packs-root", default="", help="Optional override output packs directory")
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        res = import_motionclone_pack(
            source_dir=Path(args.source).resolve(),
            account_slug=args.account,
            pack_id=args.pack_id,
            beat_type=args.beat_type,
            allow_complex=bool(args.allow_complex),
            packs_root=Path(args.packs_root).resolve() if args.packs_root else None,
        )
    except ImportGateError as exc:
        print(json.dumps({"ok": False, "state": "BLOCKED", "reason": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 4
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
