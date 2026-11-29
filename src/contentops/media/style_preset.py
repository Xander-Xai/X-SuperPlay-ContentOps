"""StylePreset (`contentops.style-preset/v1`) validation and production planning helpers."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

STYLE_PRESET_SCHEMA = "contentops.style-preset/v1"
REQUIRED_TOP_KEYS = ("schema", "name", "pacing", "shot_mix", "sync_triggers", "visual_tokens", "copy_rhythm")
SHOT_MIX_SLOTS = ("hook_card", "tech_demo_pip", "concept_card", "formula_derivation", "kinetic_callout")
SYNC_CATEGORIES = ("numbers", "contrast", "proper_nouns", "conclusion")
VALID_SYNC_ACTIONS = frozenset({"zoom", "highlight", "pip_in", "sfx"})
HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?%?")
_CONTRAST_RE = re.compile(r"(但是|然而|却|反而|对比|区别|不过|不是.*而是)")
_PROPER_NOUN_RE = re.compile(r"\b[A-Za-z][A-Za-z0-9_.\-]{1,}\b")
_CONCLUSION_RE = re.compile(r"(所以|结论|直接|最终|实测下来|一句话)")


class StylePresetError(ValueError):
    """Raised when a StylePreset JSON fails schema or invariant validation."""


def validate_style_preset(doc: Mapping[str, Any]) -> Dict[str, Any]:
    """Validate and normalize a `StyleSpec` (`contentops.style-preset/v1`) payload."""
    if not isinstance(doc, Mapping):
        raise StylePresetError("style preset must be a JSON object")
    missing = [k for k in REQUIRED_TOP_KEYS if k not in doc]
    if missing:
        raise StylePresetError(f"style preset missing required keys: {missing}")
    if doc.get("schema") != STYLE_PRESET_SCHEMA:
        raise StylePresetError(f"style preset schema must be {STYLE_PRESET_SCHEMA!r}, got {doc.get('schema')!r}")

    pacing = dict(doc.get("pacing") or {})
    max_static_sec = float(pacing.get("max_static_sec") or 3.5)
    if max_static_sec <= 0.4 or max_static_sec > 4.0:
        max_static_sec = max(1.0, min(4.0, max_static_sec))
    pacing["max_static_sec"] = round(max_static_sec, 2)
    pacing["first_5s_cuts"] = max(0, int(pacing.get("first_5s_cuts") or 0))
    pacing["sfx_density_per_min"] = max(0.0, float(pacing.get("sfx_density_per_min") or 8.0))

    raw_mix = dict(doc.get("shot_mix") or {})
    shot_mix: Dict[str, float] = {}
    total = 0.0
    for slot in SHOT_MIX_SLOTS:
        val = max(0.0, float(raw_mix.get(slot) or 0.0))
        shot_mix[slot] = val
        total += val
    if total <= 0.0:
        shot_mix = {
            "hook_card": 0.20,
            "tech_demo_pip": 0.35,
            "concept_card": 0.20,
            "formula_derivation": 0.10,
            "kinetic_callout": 0.15,
        }
    else:
        shot_mix = {k: round(v / total, 4) for k, v in shot_mix.items()}

    raw_sync = dict(doc.get("sync_triggers") or {})
    sync_triggers: Dict[str, Dict[str, Any]] = {}
    default_sync = {
        "numbers": {"action": "zoom", "sfx": "tick_mech"},
        "contrast": {"action": "highlight", "sfx": "whoosh_soft"},
        "proper_nouns": {"action": "pip_in", "sfx": "pop_crisp"},
        "conclusion": {"action": "highlight", "sfx": "thud_low"},
    }
    for cat in SYNC_CATEGORIES:
        entry = raw_sync.get(cat)
        if isinstance(entry, Mapping):
            action = str(entry.get("action") or default_sync[cat]["action"]).strip().lower()
            if action not in VALID_SYNC_ACTIONS:
                action = default_sync[cat]["action"]
            sfx = str(entry.get("sfx") or default_sync[cat]["sfx"]).strip()
            sync_triggers[cat] = {"action": action, "sfx": sfx}
        else:
            sync_triggers[cat] = dict(default_sync[cat])

    vt = dict(doc.get("visual_tokens") or {})
    for color_key, fallback in (("background", "#F4F2ED"), ("text_primary", "#18181B"), ("accent", "#087FA6")):
        val = str(vt.get(color_key) or fallback).strip()
        vt[color_key] = val.upper() if HEX_RE.match(val) else fallback
    if not isinstance(vt.get("subtitle_safe_zone"), Mapping):
        vt["subtitle_safe_zone"] = {
            "position": "bottom_safe_zone",
            "top_px": 120,
            "left_px": 64,
            "right_px": 160,
            "bottom_px": 360,
        }

    cr = dict(doc.get("copy_rhythm") or {})
    cr["avg_chars_per_sentence"] = round(max(4.0, float(cr.get("avg_chars_per_sentence") or 16.0)), 1)
    cr["hook_0_to_3s_structure"] = str(cr.get("hook_0_to_3s_structure") or "counter_intuitive_claim_plus_metric")
    cr["max_spoken_clause_chars"] = min(28, max(10, int(cr.get("max_spoken_clause_chars") or 28)))

    out = dict(doc)
    out["pacing"] = pacing
    out["shot_mix"] = shot_mix
    out["sync_triggers"] = sync_triggers
    out["visual_tokens"] = vt
    out["copy_rhythm"] = cr
    return out


def load_style_preset(path: Path) -> Dict[str, Any]:
    """Load and validate a StylePreset JSON file from disk."""
    p = Path(path)
    if not p.is_file():
        raise StylePresetError(f"style preset not found: {p}")
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise StylePresetError(f"invalid style preset JSON {p}: {exc}") from None
    return validate_style_preset(raw)


def _slot_to_account_beat(slot: str, allowed_slots: Mapping[str, Any]) -> str:
    """Map StylePreset shot_mix slot onto an account DNA's declared beat_routing slot."""
    if slot in allowed_slots:
        return slot
    aliases = {
        "hook_card": ("hook_card", "ui_callout"),
        "tech_demo_pip": ("tech_demo_pip", "ui_callout", "hook_card"),
        "concept_card": ("insight_cards", "concept_card", "ui_callout", "kinetic_caption"),
        "formula_derivation": ("formula_derivation", "algorithm_diagram", "math_graph", "insight_cards"),
        "kinetic_callout": ("kinetic_caption", "ui_callout", "hook_card"),
    }
    for cand in aliases.get(slot, ()):
        if cand in allowed_slots:
            return cand
    return next(iter(allowed_slots), "tech_demo_pip")


def build_style_plan(
    script: Mapping[str, Any],
    preset: Mapping[str, Any],
    *,
    account_dna: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Derive storyboard slot assignments, pacing limits, and sync triggers from a StylePreset."""
    validated = validate_style_preset(preset)
    pacing = validated["pacing"]
    shot_mix = validated["shot_mix"]
    sync_triggers = validated["sync_triggers"]

    policy = ((account_dna or {}).get("render") or {}).get("engine_policy") or {}
    routing_map = dict(policy.get("beat_routing") or {
        "hook_card": "hyperframes",
        "tech_demo_pip": "hyperframes",
        "insight_cards": "hyperframes",
        "ui_callout": "hyperframes",
        "kinetic_caption": "hyperframes",
    })

    lines = [dict(row) for row in (script.get("lines") or []) if isinstance(row, Mapping)]
    n_lines = max(1, len(lines))

    # Build weighted slot schedule matching shot_mix proportions
    ranked_slots = sorted(shot_mix.items(), key=lambda kv: (-kv[1], kv[0]))
    active_slots = [s for s, w in ranked_slots if w > 0.0] or ["hook_card", "tech_demo_pip", "kinetic_callout"]
    slot_pool: List[str] = []
    for slot, weight in ranked_slots:
        cnt = max(0, int(round(weight * n_lines)))
        slot_pool.extend([slot] * cnt)
    while len(slot_pool) < n_lines:
        slot_pool.append(active_slots[len(slot_pool) % len(active_slots)])
    slot_pool = slot_pool[:n_lines]

    highlights: List[str] = list(script.get("caption_highlights") or [])
    planned_beats: List[Dict[str, Any]] = []
    for idx, line in enumerate(lines):
        nar = str(line.get("narration") or "")
        preset_slot = "hook_card" if idx == 0 else slot_pool[idx]
        explicit_slot = str(line.get("beat_type") or "").strip()
        resolved_slot = explicit_slot if (explicit_slot and explicit_slot in routing_map) else _slot_to_account_beat(preset_slot, routing_map)

        matched_triggers: List[Dict[str, Any]] = []
        if _NUMBER_RE.search(nar):
            matched_triggers.append({"category": "numbers", **sync_triggers["numbers"]})
            for m in _NUMBER_RE.findall(nar)[:2]:
                if m not in highlights:
                    highlights.append(m)
        if _CONTRAST_RE.search(nar):
            matched_triggers.append({"category": "contrast", **sync_triggers["contrast"]})
        if _PROPER_NOUN_RE.search(nar):
            matched_triggers.append({"category": "proper_nouns", **sync_triggers["proper_nouns"]})
            for m in _PROPER_NOUN_RE.findall(nar)[:2]:
                if m not in highlights:
                    highlights.append(m)
        if _CONCLUSION_RE.search(nar):
            matched_triggers.append({"category": "conclusion", **sync_triggers["conclusion"]})

        planned_beats.append({
            "id": str(line.get("id") or f"b{idx + 1}"),
            "preset_slot": preset_slot,
            "beat_type": resolved_slot,
            "engine_id": routing_map.get(resolved_slot, policy.get("primary_engine") or "hyperframes"),
            "max_static_sec": pacing["max_static_sec"],
            "sync_triggers": matched_triggers,
        })

    return {
        "schema": "contentops.style-plan/v1",
        "preset_name": validated.get("name"),
        "max_static_sec": pacing["max_static_sec"],
        "first_5s_cuts": pacing["first_5s_cuts"],
        "sfx_density_per_min": pacing["sfx_density_per_min"],
        "shot_mix": shot_mix,
        "caption_highlights": highlights[:12],
        "beats": planned_beats,
    }
