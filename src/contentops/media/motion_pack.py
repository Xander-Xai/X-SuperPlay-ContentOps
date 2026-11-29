"""Shared sanitization, validation, and dynamic word-timestamp expansion for MotionPack micro-modules.

Only consumes structural layer/keyframe JSON data from external tools; renders exclusively
through ContentOps's self-authored HyperFrames 0.9.104 `motion-pack` composition.
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[3]
PACKS_ROOT = ROOT / "templates" / "video" / "packs"
PACK_SCHEMA = "contentops.motion-pack/v1"
PACK_MANIFEST_SCHEMA = "contentops.motion-pack-manifest/v1"

FORBIDDEN_CSS_TOKENS_CHECK = (
    "backdrop-filter",
    "linear-gradient",
    "radial-gradient",
    "text-shadow",
    "-webkit-text-stroke",
    "box-shadow",
    "filter: blur(",
    "filter:blur(",
    "rotate(",
    "keyframes shake",
    "keyframes bounce",
)

FORBIDDEN_CSS_PATTERNS_CHECK = (
    ("filter_blur", re.compile(r"filter\s*:\s*[^;{}]*blur\s*\(", re.IGNORECASE)),
    ("filter_drop_shadow", re.compile(r"filter\s*:\s*[^;{}]*drop-shadow\s*\(", re.IGNORECASE)),
    ("box_shadow", re.compile(r"box-shadow\s*:\s*[^;{}]+", re.IGNORECASE)),
    ("backdrop_filter", re.compile(r"backdrop-filter\s*:\s*[^;{}]+", re.IGNORECASE)),
    ("css_gradient", re.compile(r"(linear|radial)-gradient\s*\(", re.IGNORECASE)),
    ("css_var_blur_decl", re.compile(r"--[a-z0-9_-]*blur[a-z0-9_-]*\s*:", re.IGNORECASE)),
)

BEAT_TYPE_ALIASES: Dict[str, Tuple[str, ...]] = {
    "HOOK_FULL": ("HOOK_FULL", "HOOK", "HOOK_COVER", "hook_card"),
    "HOOK_CARD": ("HOOK_FULL", "HOOK", "HOOK_COVER", "hook_card"),
    "EVIDENCE_STAGE": ("EVIDENCE_STAGE", "UI_CALLOUT", "PROOF", "ui_callout"),
    "UI_CALLOUT": ("EVIDENCE_STAGE", "UI_CALLOUT", "PROOF", "ui_callout"),
    "PIP_OVERLAY": ("PIP_OVERLAY", "TECH_DEMO_PIP", "PIP", "tech_demo_pip"),
    "TECH_DEMO_PIP": ("PIP_OVERLAY", "TECH_DEMO_PIP", "PIP", "tech_demo_pip"),
    "CONCEPT_CARD": ("CONCEPT_CARD", "INSIGHT_CARDS", "POINTS", "LIST", "INSIGHT", "insight_cards"),
    "INSIGHT_CARDS": ("CONCEPT_CARD", "INSIGHT_CARDS", "POINTS", "LIST", "INSIGHT", "insight_cards"),
    "KINETIC_CALLOUT": ("KINETIC_CALLOUT", "KINETIC_CAPTION", "CALLOUT", "METRIC", "METRIC_ZOOM", "kinetic_caption"),
    "KINETIC_CAPTION": ("KINETIC_CALLOUT", "KINETIC_CAPTION", "CALLOUT", "METRIC", "METRIC_ZOOM", "kinetic_caption"),
}

SLOT_PLACEHOLDER_RE = re.compile(r"^\{\{slot\.([a-zA-Z0-9_-]+)\}\}$")


class MotionPackError(ValueError):
    """Raised when a motion pack fails schema, security, CSS, or evidence checks."""


def canonical_beat_family(beat_type: str) -> str:
    raw = str(beat_type or "").strip().upper()
    for family, aliases in BEAT_TYPE_ALIASES.items():
        if raw == family or raw in {a.upper() for a in aliases}:
            if family in ("HOOK_FULL", "HOOK_CARD"):
                return "HOOK_FULL"
            if family in ("EVIDENCE_STAGE", "UI_CALLOUT"):
                return "EVIDENCE_STAGE"
            if family in ("PIP_OVERLAY", "TECH_DEMO_PIP"):
                return "PIP_OVERLAY"
            if family in ("CONCEPT_CARD", "INSIGHT_CARDS"):
                return "CONCEPT_CARD"
            if family in ("KINETIC_CALLOUT", "KINETIC_CAPTION"):
                return "KINETIC_CALLOUT"
    return raw


def pack_supports_beat_type(manifest: Mapping[str, Any], beat_type: str) -> bool:
    declared = str(manifest.get("beat_type") or "").strip()
    if not declared:
        return False
    if declared == "*":
        return True
    supported_list = manifest.get("supported_beat_types")
    candidates = [declared]
    if isinstance(supported_list, list):
        candidates.extend(str(x).strip() for x in supported_list if str(x).strip())
    req_family = canonical_beat_family(beat_type)
    for cand in candidates:
        if cand.upper() == str(beat_type or "").strip().upper():
            return True
        if canonical_beat_family(cand) == req_family:
            return True
    return False


def assert_pack_css_safe(pack_doc: Mapping[str, Any]) -> None:
    """Verify no forbidden CSS tokens or unsafe URL/media constructs exist in a pack."""
    for layer in pack_doc.get("layers") or []:
        if not isinstance(layer, Mapping):
            continue
        kind = str(layer.get("kind") or "")
        if kind in ("video", "image", "canvas"):
            raise MotionPackError(f"forbidden raster/video layer kind {kind!r} in motion pack")
        style = layer.get("style") or {}
        if not isinstance(style, Mapping):
            continue
        for k, v in style.items():
            k_str = str(k)
            v_str = str(v)
            k_low = k_str.casefold()
            if k_low in ("boxshadow", "box-shadow", "textshadow", "text-shadow", "backdropfilter", "backdrop-filter", "filter"):
                raise MotionPackError(f"forbidden style key {k_str!r} in layer {layer.get('id')!r}")
            css_line = f"{k_str}: {v_str};"
            low_line = css_line.casefold()
            for tok in FORBIDDEN_CSS_TOKENS_CHECK:
                if tok in low_line:
                    raise MotionPackError(f"forbidden CSS token {tok!r} in layer {layer.get('id')!r}")
            for rule_name, rx in FORBIDDEN_CSS_PATTERNS_CHECK:
                if rx.search(css_line):
                    raise MotionPackError(f"forbidden CSS pattern {rule_name!r} in layer {layer.get('id')!r}")
            if re.search(r"url\s*\(|javascript:|<script|<video|<canvas", v_str, re.IGNORECASE):
                raise MotionPackError(f"unsafe style value in layer {layer.get('id')!r}: {v_str!r}")
        for frame in layer.get("frames") or []:
            if isinstance(frame, Mapping) and abs(float(frame.get("rotation") or 0.0)) > 1e-6:
                raise MotionPackError(f"non-zero rotation detected in layer {layer.get('id')!r}")


def load_motion_pack(pack_id: str, *, packs_root: Optional[Path] = None) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Load and validate `pack.json` and `pack_manifest.json` for `pack_id`."""
    base = Path(packs_root or PACKS_ROOT)
    pack_dir = (base / str(pack_id).strip()).resolve()
    try:
        pack_dir.relative_to(base.resolve())
    except ValueError:
        raise MotionPackError(f"invalid pack_id path traversal: {pack_id!r}") from None
    pack_path = pack_dir / "pack.json"
    manifest_path = pack_dir / "pack_manifest.json"
    if not pack_path.is_file() or not manifest_path.is_file():
        raise MotionPackError(f"motion pack {pack_id!r} missing pack.json or pack_manifest.json under {pack_dir}")
    pack_doc = json.loads(pack_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if pack_doc.get("schema") != PACK_SCHEMA:
        raise MotionPackError(f"pack.json schema must be {PACK_SCHEMA!r}, got {pack_doc.get('schema')!r}")
    if manifest.get("schema") != PACK_MANIFEST_SCHEMA:
        raise MotionPackError(f"pack_manifest.json schema must be {PACK_MANIFEST_SCHEMA!r}")
    if manifest.get("generated") is not True or manifest.get("evidence_capable") is not False or manifest.get("use") != "VISUAL_SUPPORT":
        raise MotionPackError(f"pack {pack_id!r} violates VISUAL_SUPPORT evidence boundary")
    assert_pack_css_safe(pack_doc)
    return pack_doc, manifest


def _resolve_palette_color(role: Optional[str], fallback: str, palette: Mapping[str, str]) -> str:
    if role and role in palette and str(palette[role]).strip():
        return str(palette[role]).strip()
    return fallback


def _fill_slot_text(raw_text: str, slot_values: Mapping[str, Any], slot_defaults: Mapping[str, str]) -> str:
    m = SLOT_PLACEHOLDER_RE.fullmatch(str(raw_text or "").strip())
    if not m:
        return str(raw_text or "")
    slot_id = m.group(1)
    if slot_id in slot_values and str(slot_values[slot_id]).strip():
        return str(slot_values[slot_id])
    if slot_id in slot_defaults:
        return str(slot_defaults[slot_id])
    return ""


def _build_default_slot_map(
    manifest: Mapping[str, Any],
    beat_slots: Mapping[str, Any],
) -> Dict[str, str]:
    """Build slot substitution mapping from explicit `slot_values` + Beat headline/summary/points."""
    out: Dict[str, str] = {}
    explicit = beat_slots.get("slot_values")
    if isinstance(explicit, Mapping):
        for k, v in explicit.items():
            if v is not None:
                out[str(k)] = str(v)

    declared_slots = [s for s in (manifest.get("slots") or []) if isinstance(s, Mapping)]
    headline = str(beat_slots.get("headline") or "").strip()
    summary = str(beat_slots.get("summary") or "").strip()
    tag = str(beat_slots.get("tag") or "").strip()
    points = [
        str(p.get("text") if isinstance(p, Mapping) else p).strip()
        for p in (beat_slots.get("points") or [])
        if str(p.get("text") if isinstance(p, Mapping) else p).strip()
    ]

    pt_cursor = 0
    for idx, slot_meta in enumerate(declared_slots):
        sid = str(slot_meta.get("slot_id") or "")
        if not sid or sid in out:
            continue
        role = str(slot_meta.get("role_guess") or "")
        orig = str(slot_meta.get("original_text") or "")
        if role == "decorative":
            out[sid] = tag or orig[:16]
        elif idx == 0 and headline:
            out[sid] = headline
        elif role == "headline" and headline:
            out[sid] = headline
        elif role in ("subhead", "body") and summary:
            out[sid] = summary
        elif pt_cursor < len(points):
            out[sid] = points[pt_cursor]
            pt_cursor += 1
        elif idx == 1 and summary:
            out[sid] = summary
        else:
            out[sid] = orig
    return out


def expand_pack_for_beat(
    *,
    pack_doc: Mapping[str, Any],
    manifest: Mapping[str, Any],
    beat_start_ms: int,
    beat_end_ms: int,
    palette: Mapping[str, str],
    beat_slots: Mapping[str, Any],
    words: Sequence[Mapping[str, Any]] = (),
    align_keyword_fn: Any = None,
) -> Dict[str, Any]:
    """Expand normalized 3-phase pack timing & slots into beat-local absolute seconds."""
    dur_ms = max(400, int(beat_end_ms) - int(beat_start_ms))
    beat_start_s = float(beat_start_ms) / 1000.0
    beat_end_s = float(beat_end_ms) / 1000.0
    dur_s = max(0.4, beat_end_s - beat_start_s)

    timing_cfg = dict(pack_doc.get("timing_contract") or {})
    enter_ms = max(200, min(300, int(timing_cfg.get("enter_ms") or 260)))
    exit_ms = max(200, min(300, int(timing_cfg.get("exit_ms") or 240)))
    if enter_ms + exit_ms >= dur_ms:
        enter_ms = min(200, dur_ms // 3)
        exit_ms = min(200, dur_ms // 3)

    anchors_in = [dict(a) for a in (timing_cfg.get("stage_anchors") or []) if isinstance(a, Mapping)]
    anchor_pairs: List[Tuple[float, float]] = [(0.0, 0.0)]
    keyword_map = dict(beat_slots.get("anchor_keywords") or {}) if isinstance(beat_slots.get("anchor_keywords"), Mapping) else {}
    min_cursor_ms = int(beat_start_ms) + enter_ms
    body_end_ms = int(beat_end_ms) - exit_ms

    for row in sorted(anchors_in, key=lambda r: float(r.get("norm_t", 0.0))):
        nt = max(0.0, min(1.0, float(row.get("norm_t", 0.0))))
        if nt <= 0.001 or nt >= 0.999:
            continue
        default_ms = int(beat_start_ms) + int(round(nt * dur_ms))
        target_ms = default_ms
        slot_key = str(row.get("trigger_slot") or "")
        kw = str(keyword_map.get(slot_key) or row.get("default_keyword") or "").strip()
        if kw and callable(align_keyword_fn) and words:
            matched = align_keyword_fn(words, kw, min_start_ms=min_cursor_ms)
            if matched is not None and int(beat_start_ms) <= matched[0] <= body_end_ms:
                target_ms = int(matched[0])
        target_ms = max(min_cursor_ms, min(body_end_ms, target_ms))
        if target_ms <= anchor_pairs[-1][1] * 1000.0 + int(beat_start_ms):
            target_ms = min(body_end_ms, int(round(anchor_pairs[-1][1] * 1000.0 + int(beat_start_ms) + 80)))
        rel_s = max(0.0, min(dur_s, (target_ms - int(beat_start_ms)) / 1000.0))
        if nt > anchor_pairs[-1][0]:
            anchor_pairs.append((nt, rel_s))
            min_cursor_ms = target_ms

    if anchor_pairs[-1][0] < 1.0:
        anchor_pairs.append((1.0, dur_s))

    def warp_local_s(norm_t: float) -> float:
        t = max(0.0, min(1.0, float(norm_t)))
        for (n0, s0), (n1, s1) in zip(anchor_pairs, anchor_pairs[1:]):
            if t <= n1 or n1 == 1.0:
                span = max(1e-6, n1 - n0)
                q = max(0.0, min(1.0, (t - n0) / span))
                return round(s0 + (s1 - s0) * q, 4)
        return round(dur_s, 4)

    slot_defaults: Dict[str, str] = {}
    for s_meta in manifest.get("slots") or []:
        if isinstance(s_meta, Mapping) and s_meta.get("slot_id"):
            slot_defaults[str(s_meta["slot_id"])] = str(s_meta.get("original_text") or "")
    slot_values = _build_default_slot_map(manifest, beat_slots)

    expanded_layers: List[Dict[str, Any]] = []
    for raw_layer in pack_doc.get("layers") or []:
        layer = copy.deepcopy(dict(raw_layer))
        roles = dict(layer.pop("palette_roles", None) or {})
        style = dict(layer.get("style") or {})
        for css_key, role in roles.items():
            resolved = _resolve_palette_color(role, str(style.get(css_key) or ""), palette)
            if css_key == "borderColor":
                style["border"] = f"1px solid {resolved}"
            elif css_key == "borderHairline":
                # Subtle hairline border derived from ink/muted at low alpha
                style["border"] = f"1px solid rgba(24, 24, 27, 0.14)"
            elif resolved:
                style[css_key] = resolved
        layer["style"] = style

        if layer.get("kind") == "text":
            layer["text"] = _fill_slot_text(str(layer.get("text") or ""), slot_values, slot_defaults)

        ns = float(layer.pop("norm_start", 0.0))
        ne = float(layer.pop("norm_end", 1.0))
        l_start_s = warp_local_s(ns)
        l_end_s = max(l_start_s + 0.05, warp_local_s(ne))
        layer["start"] = round(beat_start_s + l_start_s, 4)
        layer["end"] = round(min(beat_end_s, beat_start_s + l_end_s), 4)
        if layer["end"] <= layer["start"]:
            layer["end"] = round(min(beat_end_s, layer["start"] + 0.05), 4)

        new_frames: List[Dict[str, Any]] = []
        for fr in layer.get("frames") or []:
            f_copy = dict(fr)
            nt = float(f_copy.pop("norm_t", ns))
            f_copy["t"] = round(beat_start_s + warp_local_s(nt), 4)
            f_copy["rotation"] = 0.0
            new_frames.append(f_copy)
        new_frames.sort(key=lambda r: r["t"])
        layer["frames"] = new_frames
        expanded_layers.append(layer)

    return {
        "pack_id": pack_doc.get("pack_id"),
        "width": 1080,
        "height": 1920,
        "enter_ms": enter_ms,
        "exit_ms": exit_ms,
        "beat_start_s": round(beat_start_s, 4),
        "beat_end_s": round(beat_end_s, 4),
        "duration_s": round(dur_s, 4),
        "anchors_s": [{"norm_t": nt, "local_s": round(ls, 4), "abs_s": round(beat_start_s + ls, 4)} for nt, ls in anchor_pairs],
        "layers": expanded_layers,
    }
