#!/usr/bin/env python3
"""Audio-First HyperFrames timeline builder, guardrail validator, and MP4 renderer.

Pipeline:
    script/beats + word_timestamps.json -> keyword-aligned timeline.json
    -> locked template slot hydration (templates/video/{tech-demo-pip,insight-cards})
    -> script-level aesthetic/motion guardrails
    -> npx hyperframes lint && npx hyperframes check
    -> npx hyperframes render
    -> local FFmpeg -14 LUFS loudness normalization (+ 4-6 dB BGM ducking)
    -> final MP4 + receipts/hyperframes-render.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "scripts", ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from process_utils import hidden_run  # noqa: E402
from contentops.media.audio import measure_audio  # noqa: E402

TIMELINE_SCHEMA = "contentops.audio-first-timeline/v1"
RENDER_RECEIPT_SCHEMA = "contentops.hyperframes-render/v1"
SUPPORTED_TEMPLATES = ("tech-demo-pip", "insight-cards", "motion-pack")
MAX_CAPTION_CHARS = 14
MAX_STATIC_VISUAL_GAP_MS = 6000
OPENING_HOOK_WINDOW_MS = 3000
ALLOWED_MEDIA_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mov", ".webm"})
ALLOWED_MEDIA_FITS = frozenset({"contain", "cover"})
TARGET_VOICE_LUFS = -14.0
TARGET_TRUE_PEAK_DB = -1.5
MIN_BGM_DUCK_DB = 4.0
MAX_BGM_DUCK_DB = 6.0

SFX_DIR = ROOT / "assets" / "sfx"
AUDIO_LIB_SFX_DIR = ROOT / "assets" / "audio_library" / "sfx"
SFX_FILES = {
    "whoosh_soft": "whoosh_soft.wav",
    "pop_crisp": "pop_crisp.wav",
    "tick_mech": "tick_mech.wav",
    "thud_low": "thud_low.wav",
    "camera_whoosh": "camera_whoosh.wav",
    "card_pop": "card_pop.wav",
    "node_tick": "node_tick.wav",
    "alert_buzz": "alert_buzz.wav",
    "insight_chime": "insight_chime.wav",
    "counter_rise": "counter_rise.wav",
}
SFX_DEFAULT_GAIN_DB = {
    "whoosh_soft": -17.0,
    "pop_crisp": -15.5,
    "tick_mech": -18.0,
    "thud_low": -15.5,
    "camera_whoosh": -17.0,
    "card_pop": -15.5,
    "node_tick": -18.0,
    "alert_buzz": -15.5,
    "insight_chime": -15.5,
    "counter_rise": -16.5,
}

DESIGN_TOKENS_PATH = ROOT / "config" / "design_tokens.json"
BEAT_TEMPLATES = (
    "HOOK_FULL",
    "EVIDENCE_STAGE",
    "PIP_OVERLAY",
    "CONCEPT_CARD",
    "KINETIC_CALLOUT",
    "SLOT_MATRIX",
    "LIVE_WORKFLOW",
)

FORBIDDEN_CSS_TOKENS = (
    "@import url(http",
    "@import \"http",
    "@import 'http",
    "javascript:",
    "keyframes blink",
    "text-decoration: blink",
    "text-decoration:blink",
)

FORBIDDEN_CSS_PATTERNS = (
    ("remote_font_import", re.compile(r"@import\s+url\(\s*['\"]?https?://", re.IGNORECASE)),
    ("remote_css_url", re.compile(r"url\(\s*['\"]?https?://", re.IGNORECASE)),
    ("infinite_blink_anim", re.compile(r"animation(?:-name)?\s*:[^;{}]*\bblink\b", re.IGNORECASE)),
    (
        "fullscreen_opaque_blocker",
        re.compile(r"z-index\s*:\s*(?:999|[5-9]\d{2,})[^}]*inset\s*:\s*0[^}]*opacity\s*:\s*1(?:\.0+)?\s*;", re.IGNORECASE | re.DOTALL),
    ),
)

FORBIDDEN_MOTION_TOKENS = frozenset({
    "shake", "bounce", "flash", "sticker",
    "flashy_transition", "blue_purple_gradient",
})

INTERNAL_ENUM_TOKENS = frozenset({
    "HOOK_CARD", "TECH_DEMO_PIP", "UI_CALLOUT", "INSIGHT_CARDS", "KINETIC_CAPTION",
    "HOOK_FULL", "EVIDENCE_STAGE", "PIP_OVERLAY", "CONCEPT_CARD", "KINETIC_CALLOUT",
    "SLOT_MATRIX", "LIVE_WORKFLOW",
    "MOTION-PACK", "MOTION_PACK", "AUDIO-FIRST", "INSIGHT CARDS", "VERIFIED SOURCE",
    "EVIDENCE STAGE", "WORD-BOUND PIP", "WORD_BOUND_PIP",
})

GSAP_CANDIDATES = (
    ROOT / "templates" / "video" / "vendor" / "gsap.min.js",
    ROOT / "node_modules" / "gsap" / "dist" / "gsap.min.js",
    ROOT / "extensions" / "animation-remotion" / "node_modules" / "gsap" / "dist" / "gsap.min.js",
)


class HyperFramesRenderError(RuntimeError):
    """Fail-closed error during timeline validation, lint/check, or render."""


def _sanitize_visible_label(raw: Any, fallback: str = "") -> str:
    """Strip internal engineering enums and raw media filenames from user-visible labels."""
    text = str(raw or "").strip()
    if not text:
        return fallback
    if text.upper() in INTERNAL_ENUM_TOKENS:
        return fallback
    if re.fullmatch(r"[\w.\-/\\]+\.(?:png|jpg|jpeg|webp|mp4|mov|webm|json|py)", text, re.IGNORECASE):
        return fallback
    return text


def _probe_image_dimensions(raw_media: Any, asset_base_dir: Optional[Path]) -> Tuple[Optional[int], Optional[int]]:
    if not raw_media:
        return None, None
    p = _resolve_asset_path(str(raw_media), asset_base_dir or ROOT)
    if not p.is_file() or p.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
        return None, None
    try:
        from PIL import Image

        with Image.open(p) as im:
            return int(im.width), int(im.height)
    except Exception:
        return None, None


def _load_account_brand_short(account_slug: str) -> str:
    dna_path = ROOT / "config" / "accounts" / f"{account_slug}.json"
    if not dna_path.is_file():
        return account_slug
    try:
        dna = json.loads(dna_path.read_text(encoding="utf-8"))
        return str(dna.get("display_brand_short") or dna.get("account") or account_slug).strip() or account_slug
    except (OSError, ValueError):
        return account_slug


def _load_design_tokens(account_slug: str, *, theme: Optional[str] = None) -> Dict[str, Any]:
    """Load config/design_tokens.json merged with optional reference-aligned theme & overrides."""
    default_safe = {
        "width_px": 1080,
        "height_px": 1920,
        "top_px": 120,
        "left_px": 56,
        "right_px": 120,
        "bottom_px": 200,
        "subtitle_bottom_px": 190,
        "subtitle_max_width_px": 904,
    }
    if not DESIGN_TOKENS_PATH.is_file():
        return {
            "theme": None,
            "backdrop": None,
            "palette": _load_account_palette(account_slug),
            "surface_style": {},
            "safe_zone": default_safe,
            "typography": {},
            "restrained_budget": {"max_background_colors": 1, "max_primary_fonts": 1, "max_accent_colors": 1},
        }
    doc = json.loads(DESIGN_TOKENS_PATH.read_text(encoding="utf-8"))
    themes_map = doc.get("themes") or {}
    req_theme = str(theme or "").strip() or None
    if req_theme in ("editorial-warm", "default", ""):
        req_theme = None

    safe_douyin = dict(((doc.get("safe_zones") or {}).get("douyin")) or default_safe)
    if req_theme and req_theme in themes_map:
        t_cfg = themes_map[req_theme]
        t_pal = dict(t_cfg.get("palette") or {})
        if "background" in t_pal and "base" not in t_pal:
            t_pal["base"] = t_pal["background"]
        return {
            "theme": req_theme,
            "is_dark": bool(t_cfg.get("is_dark", False)),
            "backdrop": str(t_cfg.get("backdrop") or "").strip() or None,
            "palette": t_pal,
            "surface_style": dict(t_cfg.get("surface_style") or {}),
            "safe_zone": safe_douyin,
            "typography": dict(doc.get("typography") or {}),
            "restrained_budget": dict(doc.get("restrained_budget") or {}),
        }
    if req_theme and req_theme not in themes_map:
        raise HyperFramesRenderError(f"unsupported theme {req_theme!r}; available: {sorted(themes_map)}")

    base_pal = dict(doc.get("palette") or {})
    override = dict((((doc.get("account_overrides") or {}).get(account_slug)) or {}).get("palette") or {})
    merged_pal = {**base_pal, **override}
    dna_pal = _load_account_palette(account_slug)
    return {
        "theme": None,
        "is_dark": False,
        "backdrop": None,
        "palette": {**dna_pal, **{k: v for k, v in merged_pal.items() if k in ("surface", "ink", "muted", "accent", "problem")}},
        "surface_style": {},
        "safe_zone": safe_douyin,
        "typography": dict(doc.get("typography") or {}),
        "restrained_budget": dict(doc.get("restrained_budget") or {}),
    }


def align_phrase_window_ms(
    words: Sequence[Dict[str, Any]],
    start_keyword: str,
    end_keyword: Optional[str] = None,
    *,
    min_start_ms: int = 0,
    max_end_ms: Optional[int] = None,
) -> Optional[Tuple[int, int]]:
    """Resolve a word-timestamp-locked [start_ms, end_ms] span for a phrase or clause.

    If `end_keyword` is omitted, expands across consecutive word entries until a natural
    sentence boundary (`。！？!?`) or large pause gap (`>= 450ms`), clamped by `max_end_ms`.
    """
    start_span = align_keyword_ms(words, start_keyword, min_start_ms=min_start_ms)
    if start_span is None:
        return None
    s_ms, initial_end_ms = start_span
    if end_keyword:
        end_span = align_keyword_ms(words, end_keyword, min_start_ms=s_ms)
        if end_span is not None:
            e_ms = max(end_span[1], initial_end_ms)
            if max_end_ms is not None and max_end_ms > s_ms:
                e_ms = min(e_ms, max_end_ms)
            return s_ms, max(e_ms, s_ms + 250)

    tokens = [
        (
            str(w.get("word") or ""),
            int(w.get("start_ms", 0)),
            int(w.get("end_ms", 0)),
        )
        for w in words
        if str(w.get("word") or "").strip()
    ]
    e_ms = initial_end_ms
    started = False
    prev_end = initial_end_ms
    for raw_w, w_s, w_e in tokens:
        if w_e <= s_ms:
            continue
        if w_s >= s_ms and not started:
            started = True
        if started:
            if w_s - prev_end >= 450 and prev_end > s_ms + 600:
                break
            e_ms = max(e_ms, w_e)
            prev_end = w_e
            if max_end_ms is not None and e_ms >= max_end_ms:
                e_ms = max_end_ms
                break
            if re.search(r"[。！？!?\.]$", raw_w.strip()) and e_ms >= s_ms + 600:
                break
    return s_ms, max(e_ms, s_ms + 400)


def _infer_beat_type(beat: Dict[str, Any]) -> str:
    raw = str(beat.get("beat_type") or "").strip().upper()
    slots = beat.get("slots") or {}
    if raw in BEAT_TEMPLATES:
        return raw
    alias = {
        "HOOK": "HOOK_FULL",
        "HOOK_CARD": "HOOK_FULL",
        "HOOK_COVER": "HOOK_FULL",
        "TECH_DEMO_PIP": "PIP_OVERLAY",
        "PIP": "PIP_OVERLAY",
        "UI_CALLOUT": "EVIDENCE_STAGE",
        "PROOF": "EVIDENCE_STAGE",
        "POINTS": "CONCEPT_CARD",
        "LIST": "CONCEPT_CARD",
        "INSIGHT": "CONCEPT_CARD",
        "INSIGHT_CARDS": (
            "KINETIC_CALLOUT"
            if (slots.get("counter_to") is not None or slots.get("hero_value") is not None or slots.get("strike_value") or slots.get("hero_stat"))
            else "CONCEPT_CARD"
        ),
        "CALLOUT": "KINETIC_CALLOUT",
        "METRIC": "KINETIC_CALLOUT",
        "METRIC_ZOOM": "KINETIC_CALLOUT",
        "KINETIC_CAPTION": "KINETIC_CALLOUT",
        "SLOT_MATRIX": "SLOT_MATRIX",
        "SLOT_MATRIX_STAGE": "SLOT_MATRIX",
        "LIVE_WORKFLOW": "LIVE_WORKFLOW",
        "LIVE_WORKFLOW_STAGE": "LIVE_WORKFLOW",
    }.get(raw)
    if alias:
        return alias
    if slots.get("slot_matrix"):
        return "SLOT_MATRIX"
    if slots.get("live_workflow"):
        return "LIVE_WORKFLOW"
    if slots.get("strike_value"):
        return "HOOK_FULL"
    if slots.get("counter_to") is not None or slots.get("hero_value") is not None:
        return "KINETIC_CALLOUT"
    if slots.get("points") or slots.get("bullets"):
        return "CONCEPT_CARD"
    if slots.get("media_path"):
        return "EVIDENCE_STAGE"
    return "HOOK_FULL"


def _load_account_palette(account_slug: str) -> Dict[str, str]:
    dna_path = ROOT / "config" / "accounts" / f"{account_slug}.json"
    if not dna_path.is_file():
        raise HyperFramesRenderError(f"account DNA not found: {dna_path}")
    dna = json.loads(dna_path.read_text(encoding="utf-8"))
    palette = ((dna.get("brand") or {}).get("palette") or {})
    required = ("base", "surface", "ink", "muted", "accent", "problem")
    missing = [k for k in required if not re.fullmatch(r"#[0-9A-Fa-f]{6}", str(palette.get(k) or ""))]
    if missing:
        raise HyperFramesRenderError(f"{account_slug}: brand.palette missing valid hex for {missing}")
    out = {k: str(palette[k]) for k in required}
    motion_pal = (((dna.get("visual") or {}).get("motion") or {}).get("motion_profile") or {}).get("palette") or {}
    out["accent2"] = str(motion_pal.get("accent2") or palette["accent"])
    return out


def _visible_char_len(text: str) -> int:
    """Count display characters for the <= 14 Chinese char caption rule."""
    cleaned = re.sub(r"\s+", "", str(text or ""))
    return len(cleaned)


def align_keyword_ms(
    words: Sequence[Dict[str, Any]],
    keyword: str,
    *,
    min_start_ms: int = 0,
) -> Optional[Tuple[int, int]]:
    """Find the millisecond [start_ms, end_ms] span for a spoken keyword."""
    needle = re.sub(r"[\s，。！？、,.!?：:]+", "", str(keyword or "")).casefold()
    if not needle or not words:
        return None
    tokens: List[Tuple[str, int, int]] = []
    for item in words:
        w = re.sub(r"[\s，。！？、,.!?：:]+", "", str(item.get("word") or "")).casefold()
        if not w:
            continue
        tokens.append((w, int(item.get("start_ms", 0)), int(item.get("end_ms", 0))))
    for i in range(len(tokens)):
        if tokens[i][1] < min_start_ms:
            continue
        acc = ""
        spans: List[Tuple[int, int, int, int]] = []
        for j in range(i, min(len(tokens), i + 12)):
            c_start = len(acc)
            acc += tokens[j][0]
            c_end = len(acc)
            spans.append((c_start, c_end, tokens[j][1], tokens[j][2]))
            pos = acc.find(needle)
            if pos != -1:
                match_end_char = pos + len(needle)
                start_tok = next(s for s in spans if s[1] > pos)
                end_tok = next(s for s in reversed(spans) if s[0] < match_end_char)
                return start_tok[2], max(end_tok[3], start_tok[2] + 200)
            if len(acc) > len(needle) + 8:
                break
    return None


def build_captions_from_words(
    words: Sequence[Dict[str, Any]],
    *,
    max_chars: int = MAX_CAPTION_CHARS,
    highlights: Sequence[str] = (),
    duration_ms: int = 0,
) -> List[Dict[str, Any]]:
    """Chunk millisecond word timestamps into short <=14-char caption cues.

    Coalesces per-letter Latin runs (e.g. 'H','y','p','e','r','F','r','a','m','e','s')
    into single tokens so English product names never split mid-word.
    """
    if not words:
        return []

    # Merge consecutive single ASCII-alphanumeric tokens from MiniMax word timestamps
    merged_tokens: List[Dict[str, Any]] = []
    for item in words:
        raw = str(item.get("word") or "").strip()
        if not raw:
            continue
        clean = re.sub(r"\s+", "", raw)
        is_ascii_word = bool(re.fullmatch(r"[A-Za-z0-9_.\-]+", clean))
        if (
            is_ascii_word
            and merged_tokens
            and bool(re.fullmatch(r"[A-Za-z0-9_.\-]+", merged_tokens[-1]["word"]))
            and not clean.startswith(".")
        ):
            # MiniMax emits multi-syllable numbers/versions (e.g. "23.15", "709")
            # once per spoken syllable; extend duration without duplicating text.
            prev_word = merged_tokens[-1]["word"]
            new_word = prev_word if (len(clean) >= 2 and clean == prev_word) else (prev_word + clean)
            merged_tokens[-1] = {
                "word": new_word,
                "start_ms": int(merged_tokens[-1]["start_ms"]),
                "end_ms": max(int(merged_tokens[-1]["end_ms"]), int(item.get("end_ms", 0))),
            }
        else:
            merged_tokens.append({
                "word": clean,
                "start_ms": int(item.get("start_ms", 0)),
                "end_ms": int(item.get("end_ms", 0)),
            })

    cues: List[Dict[str, Any]] = []
    buf_words: List[Dict[str, Any]] = []
    buf_text = ""

    def flush() -> None:
        nonlocal buf_words, buf_text
        if not buf_words:
            return
        text = re.sub(r"[，。！？、；：,\.!?;:]+$", "", buf_text).strip()
        if not text:
            buf_words = []
            buf_text = ""
            return
        start_ms = int(buf_words[0]["start_ms"])
        end_ms = max(int(buf_words[-1]["end_ms"]), start_ms + 250)
        hl = ""
        for cand in highlights:
            if cand and cand in text:
                hl = cand
                break
        cue_words: List[Dict[str, Any]] = []
        last_idx = len(buf_words) - 1
        for w_idx, w_item in enumerate(buf_words):
            w_str = str(w_item["word"])
            if w_idx == last_idx:
                w_str = re.sub(r"[，。！？、；：,\.!?;:]+$", "", w_str).strip()
            if not w_str:
                continue
            w_start = int(w_item["start_ms"])
            w_end = max(int(w_item["end_ms"]), w_start + 40)
            cue_words.append({
                "word": w_str,
                "start_ms": w_start,
                "end_ms": w_end,
            })
        cues.append({
            "start_ms": start_ms,
            "end_ms": end_ms,
            "text": text,
            **({"highlight": hl} if hl else {}),
            "words": cue_words,
        })
        buf_words = []
        buf_text = ""

    for item in merged_tokens:
        clean = str(item["word"])
        is_punct_only = bool(re.fullmatch(r"[，。！？、；：,\.!?;:]+", clean))
        if is_punct_only:
            flush()
            continue
        candidate = buf_text + clean
        ends_sentence = bool(re.search(r"[，。！？、；：,\.!?;:]$", clean))
        clean_stripped = re.sub(r"[，。！？、；：,\.!?;:]+$", "", candidate)
        if buf_words and _visible_char_len(clean_stripped) > max_chars:
            flush()
        buf_words.append(item)
        buf_text += clean
        if ends_sentence or _visible_char_len(re.sub(r"[，。！？、；：,\.!?;:]+$", "", buf_text)) >= max_chars:
            flush()
    flush()

    if duration_ms > 0 and cues:
        cues[-1]["end_ms"] = min(cues[-1]["end_ms"], duration_ms)
    for i in range(len(cues) - 1):
        if cues[i]["end_ms"] > cues[i + 1]["start_ms"]:
            cues[i]["end_ms"] = cues[i + 1]["start_ms"]
    for cue in cues:
        c_end = int(cue["end_ms"])
        for w in cue.get("words") or []:
            if int(w["end_ms"]) > c_end:
                w["end_ms"] = max(int(w["start_ms"]), c_end)
    return cues


def build_timeline(
    *,
    account_slug: str,
    template: str,
    word_timestamps_doc: Dict[str, Any],
    plan_spec: Dict[str, Any],
    audio_path: Path,
    bgm_path: Optional[Path] = None,
    bgm_duck_db: float = 5.0,
    template_pack: Optional[str] = None,
    packs_root: Optional[Path] = None,
    theme: Optional[str] = None,
    asset_base_dir: Optional[Path] = None,
    beat_index_offset: int = 0,
    total_episode_beats: Optional[int] = None,
) -> Dict[str, Any]:
    """Build Audio-First timeline.json by aligning beats/PiPs to word_timestamps."""
    if template not in SUPPORTED_TEMPLATES:
        raise HyperFramesRenderError(f"unsupported template {template!r}; expected one of {SUPPORTED_TEMPLATES}")
    if not audio_path.is_file():
        raise HyperFramesRenderError(f"audio file not found: {audio_path}")

    resolved_theme = str(theme or plan_spec.get("theme") or "").strip() or None
    design_bundle = _load_design_tokens(account_slug, theme=resolved_theme)
    palette = design_bundle["palette"]
    surface_style = design_bundle.get("surface_style") or {}
    safe_zone = design_bundle["safe_zone"]
    typography = design_bundle["typography"]
    words = list(word_timestamps_doc.get("words") or [])
    if not words:
        raise HyperFramesRenderError("word_timestamps.json contains no word entries; Audio-First alignment requires MiniMax word timestamps")

    measured = measure_audio(audio_path)
    duration_ms = int(round((measured.duration_s or 0.0) * 1000)) or int(word_timestamps_doc.get("duration_ms") or 0)
    if duration_ms <= 0:
        raise HyperFramesRenderError(f"invalid audio duration for {audio_path}")

    beats_in = list(plan_spec.get("beats") or [])
    if not beats_in:
        raise HyperFramesRenderError("plan_spec.beats is required")

    total_beats = int(total_episode_beats or len(beats_in))
    beats_out: List[Dict[str, Any]] = []
    cursor_ms = 0
    for idx, beat in enumerate(beats_in):
        trigger = str(beat.get("trigger_keyword") or "").strip()
        if idx == 0:
            start_ms = 0
        elif trigger:
            matched = align_keyword_ms(words, trigger, min_start_ms=cursor_ms)
            if matched is None:
                raise HyperFramesRenderError(f"beat {beat.get('id') or idx}: trigger_keyword {trigger!r} not found in word_timestamps")
            start_ms = matched[0]
        else:
            start_ms = int(beat.get("start_ms") if beat.get("start_ms") is not None else cursor_ms)
        if beats_out and start_ms <= beats_out[-1]["start_ms"]:
            start_ms = beats_out[-1]["start_ms"] + 500
        if beats_out:
            beats_out[-1]["end_ms"] = start_ms
        slots_in = dict(beat.get("slots") or {})
        if "media_fit" in beat and "media_fit" not in slots_in:
            slots_in["media_fit"] = beat["media_fit"]
        if "media_label" in slots_in:
            slots_in["media_label"] = _sanitize_visible_label(slots_in.get("media_label"), "")
        if slots_in.get("media_path") and (not slots_in.get("media_width") or not slots_in.get("media_height")):
            mw, mh = _probe_image_dimensions(slots_in["media_path"], asset_base_dir)
            if mw and mh:
                slots_in["media_width"] = mw
                slots_in["media_height"] = mh
        beat_type = _infer_beat_type(beat)
        row = {
            "id": str(beat.get("id") or f"beat-{idx+1}"),
            "beat_index": int(beat.get("beat_index") or (beat_index_offset + idx + 1)),
            "total_beats": int(beat.get("total_beats") or total_beats),
            "beat_type": beat_type,
            "start_ms": start_ms,
            "end_ms": duration_ms,
            "trigger_keyword": trigger or None,
            "transition": str(beat.get("transition") or ("hard_cut" if idx > 0 else "fade_slide_up")),
            "transition_duration_s": float(beat.get("transition_duration_s", 0.0 if idx > 0 else 0.25)),
            "slots": slots_in,
        }
        if template == "insight-cards":
            row["card_type"] = str(beat.get("card_type") or "hook_cover")
        beat_pack_id = str(beat.get("template_pack") or slots_in.get("template_pack") or template_pack or "").strip()
        if beat_pack_id:
            row["template_pack"] = beat_pack_id
        beats_out.append(row)
        cursor_ms = start_ms

    # Expand sanitized MotionPack layers dynamically against word_timestamps
    if template == "motion-pack" or any(b.get("template_pack") for b in beats_out):
        from contentops.media.motion_pack import (
            MotionPackError,
            expand_pack_for_beat,
            load_motion_pack,
        )

        for beat in beats_out:
            b_pack_id = str(beat.get("template_pack") or template_pack or "").strip()
            if not b_pack_id:
                continue
            b_slots = beat.get("slots") or {}
            # Never let decorative motion packs obscure beats carrying real evidence or hero data visualizations.
            if template != "motion-pack" and (
                b_slots.get("media_path")
                or b_slots.get("strike_value")
                or b_slots.get("counter_to") is not None
                or b_slots.get("points")
            ):
                beat.pop("template_pack", None)
                continue
            try:
                p_doc, p_manifest = load_motion_pack(b_pack_id, packs_root=packs_root)
            except MotionPackError as exc:
                raise HyperFramesRenderError(str(exc)) from None
            beat["slots"]["pack_data"] = expand_pack_for_beat(
                pack_doc=p_doc,
                manifest=p_manifest,
                beat_start_ms=int(beat["start_ms"]),
                beat_end_ms=int(beat["end_ms"]),
                palette=palette,
                beat_slots=beat["slots"],
                words=words,
                align_keyword_fn=align_keyword_ms,
            )

    # Second pass on beats: resolve word-timed bullet reveals, Lucide icons, focus zoom/highlight boxes & clean visible labels
    from contentops.media.icons import infer_icon_for_text, resolve_icon_svg

    accent_hex = str(palette.get("accent") or "#FACC15")
    accent2_hex = str(palette.get("accent2") or accent_hex)
    problem_hex = str(palette.get("problem") or "#FB7185")

    for beat in beats_out:
        b_start = int(beat["start_ms"])
        b_end = int(beat["end_ms"])
        slots = beat["slots"]
        if slots.get("tag") is not None:
            slots["tag"] = _sanitize_visible_label(slots.get("tag"), "实测") or "实测"
        if slots.get("media_label") is not None:
            slots["media_label"] = _sanitize_visible_label(slots.get("media_label"), "")
        hero_icon_name = str(slots.get("icon") or "").strip() or infer_icon_for_text(
            f"{slots.get('tag', '')} {slots.get('headline', '')} {slots.get('unit', '')}",
            fallback=("alert-triangle" if slots.get("status_tone") == "problem" else "zap"),
        )
        try:
            hero_icon_col = problem_hex if slots.get("status_tone") == "problem" else accent_hex
            slots["icon"] = hero_icon_name
            slots["icon_svg"] = resolve_icon_svg(hero_icon_name, color=hero_icon_col, size=32, stroke_width=2.1)
        except FileNotFoundError:
            pass
        pts = slots.get("points") or slots.get("bullets")
        if isinstance(pts, list) and pts:
            resolved_pts = []
            p_cursor = b_start
            n_pts = len(pts)
            for p_idx, item in enumerate(pts):
                if isinstance(item, dict):
                    txt = str(item.get("text") or item.get("label") or "").strip()
                    p_kw = str(item.get("trigger_keyword") or "").strip()
                    detail = str(item.get("detail") or item.get("desc") or "").strip()
                    pt_icon_name = str(item.get("icon") or "").strip()
                else:
                    txt = str(item).strip()
                    p_kw = ""
                    detail = ""
                    pt_icon_name = ""
                if not pt_icon_name:
                    pt_icon_name = infer_icon_for_text(f"{txt} {detail}", fallback=("cpu" if p_idx == 0 else "database"))
                pt_icon_svg = ""
                try:
                    pt_icon_col = accent_hex if (p_idx % 2 == 0) else accent2_hex
                    pt_icon_svg = resolve_icon_svg(pt_icon_name, color=pt_icon_col, size=26, stroke_width=2.1)
                except FileNotFoundError:
                    pt_icon_svg = ""
                reveal_ms: Optional[int] = None
                if p_kw:
                    m_pt = align_keyword_ms(words, p_kw, min_start_ms=p_cursor)
                    if m_pt is not None and m_pt[0] < b_end:
                        reveal_ms = m_pt[0]
                if reveal_ms is None:
                    step_ms = max(250, (b_end - b_start) // max(1, n_pts + 1))
                    reveal_ms = min(b_end - 200, b_start + p_idx * step_ms + 180)
                p_cursor = max(p_cursor, reveal_ms)
                resolved_pts.append({
                    "text": txt,
                    **({"detail": detail} if detail else {}),
                    "icon": pt_icon_name,
                    **({"icon_svg": pt_icon_svg} if pt_icon_svg else {}),
                    "reveal_at_ms": int(reveal_ms),
                })
            slots["points"] = resolved_pts
        for sub_key in ("focus_zoom", "highlight_sweep", "highlight_box"):
            sub_cfg = slots.get(sub_key)
            if isinstance(sub_cfg, dict) and sub_cfg.get("trigger_keyword") and sub_cfg.get("delay_s") is None:
                m_sub = align_keyword_ms(words, str(sub_cfg["trigger_keyword"]), min_start_ms=b_start)
                if m_sub is not None and b_start <= m_sub[0] < b_end:
                    sub_cfg["delay_s"] = round(max(0.0, (m_sub[0] - b_start) / 1000.0), 3)

        def _resolve_sub_ms(cfg: Dict[str, Any], default_ms: int, min_ms: int = b_start) -> int:
            if cfg.get("at_ms") is not None:
                return max(b_start, min(b_end - 80, b_start + int(cfg["at_ms"])))
            kw = str(cfg.get("trigger_keyword") or "").strip()
            if kw:
                m_kw = align_keyword_ms(words, kw, min_start_ms=min_ms)
                if m_kw is not None and b_start <= m_kw[0] < b_end:
                    return int(m_kw[0])
            return max(b_start, min(b_end - 80, int(default_ms)))

        sm_cfg = slots.get("slot_matrix")
        if isinstance(sm_cfg, dict):
            sm = dict(sm_cfg)
            ph_cursor = b_start
            phases_in = [dict(p) for p in (sm.get("phases") or []) if isinstance(p, dict)]
            for ph_i, ph in enumerate(phases_in):
                def_ph = b_start + int((b_end - b_start) * (0.05 if ph_i == 0 else 0.35))
                at_ph = _resolve_sub_ms(ph, def_ph, min_ms=ph_cursor)
                ph["at_ms"] = at_ph
                ph_cursor = max(ph_cursor, at_ph)
            if phases_in:
                sm["phases"] = phases_in

            items_in = [dict(it) for it in (sm.get("items") or sm.get("rows") or []) if isinstance(it, dict)]
            it_cursor = b_start
            n_it = len(items_in)
            for it_i, it in enumerate(items_in):
                def_it = b_start + int((b_end - b_start) * ((it_i + 0.6) / max(1, n_it + 1)))
                rev_ms = _resolve_sub_ms(it, def_it, min_ms=it_cursor)
                it["reveal_at_ms"] = rev_ms
                it_cursor = max(it_cursor, rev_ms)
                ico_name = str(it.get("icon") or "").strip() or infer_icon_for_text(
                    f"{it.get('left_label', '')} {it.get('left_sub', '')} {it.get('badge', '')}",
                    fallback=("alert-triangle" if it.get("tone") == "problem" else "layers"),
                )
                it["icon"] = ico_name
                try:
                    it_col = problem_hex if it.get("tone") == "problem" else (accent_hex if it.get("tone") == "accent" else accent2_hex)
                    it["icon_svg"] = resolve_icon_svg(ico_name, color=it_col, size=22, stroke_width=2.1)
                except FileNotFoundError:
                    pass
            if items_in:
                sm["items"] = items_in

            ov = sm.get("overflow_alert")
            if isinstance(ov, dict):
                ov_copy = dict(ov)
                ov_copy["at_ms"] = _resolve_sub_ms(ov_copy, b_start + int((b_end - b_start) * 0.72), min_ms=it_cursor)
                sm["overflow_alert"] = ov_copy
            if sm.get("counter_trigger_keyword") or sm.get("counter_at_ms") is not None:
                sm["counter_at_ms"] = _resolve_sub_ms(
                    {"trigger_keyword": sm.get("counter_trigger_keyword"), "at_ms": sm.get("counter_at_ms")},
                    b_start + int((b_end - b_start) * 0.75),
                    min_ms=b_start,
                )
            slots["slot_matrix"] = sm

        lw_cfg = slots.get("live_workflow")
        if isinstance(lw_cfg, dict):
            lw = dict(lw_cfg)
            if lw.get("media_path") and (not lw.get("media_width") or not lw.get("media_height")):
                mw, mh = _probe_image_dimensions(lw["media_path"], asset_base_dir)
                if mw and mh:
                    lw["media_width"] = mw
                    lw["media_height"] = mh
            pages_in = [dict(pg) for pg in (lw.get("pages") or []) if isinstance(pg, dict)]
            pg_cursor = b_start
            for pg_i, pg in enumerate(pages_in):
                def_pg = b_start + int((b_end - b_start) * (pg_i / max(1, len(pages_in))))
                at_pg = _resolve_sub_ms(pg, def_pg, min_ms=pg_cursor)
                pg["at_ms"] = at_pg
                pg_cursor = max(pg_cursor, at_pg)
                if pg.get("media_path") and (not pg.get("media_width") or not pg.get("media_height")):
                    mw, mh = _probe_image_dimensions(pg["media_path"], asset_base_dir)
                    if mw and mh:
                        pg["media_width"] = mw
                        pg["media_height"] = mh
            if pages_in:
                lw["pages"] = pages_in

            c_steps = [dict(cs) for cs in (lw.get("cursor_steps") or lw.get("focus_targets") or []) if isinstance(cs, dict)]
            cs_cursor = b_start
            for cs_i, cs in enumerate(c_steps):
                def_cs = b_start + int((b_end - b_start) * ((cs_i + 0.5) / max(1, len(c_steps) + 1)))
                at_cs = _resolve_sub_ms(cs, def_cs, min_ms=cs_cursor)
                cs["at_ms"] = at_cs
                cs_cursor = max(cs_cursor, at_cs)
            if c_steps:
                lw["cursor_steps"] = c_steps

            t_lines = [dict(tl_item) if isinstance(tl_item, dict) else {"text": str(tl_item)} for tl_item in (lw.get("terminal_lines") or [])]
            tl_cursor = b_start
            for tl_i, tl_item in enumerate(t_lines):
                def_tl = b_start + int((b_end - b_start) * ((tl_i + 0.8) / max(1, len(t_lines) + 1.5)))
                at_tl = _resolve_sub_ms(tl_item, def_tl, min_ms=tl_cursor)
                tl_item["at_ms"] = at_tl
                tl_cursor = max(tl_cursor, at_tl)
            if t_lines:
                lw["terminal_lines"] = t_lines
            slots["live_workflow"] = lw

    pips_out: List[Dict[str, Any]] = []
    for idx, pip in enumerate(plan_spec.get("pips") or []):
        trigger = str(pip.get("trigger_keyword") or "").strip()
        if not trigger:
            raise HyperFramesRenderError(f"pip {pip.get('id') or idx}: trigger_keyword is required for Audio-First sync")
        end_trigger = str(pip.get("end_trigger_keyword") or "").strip() or None
        phrase = str(pip.get("phrase") or "").strip()
        span = align_phrase_window_ms(
            words,
            phrase or trigger,
            end_keyword=end_trigger,
            max_end_ms=duration_ms,
        )
        if span is None:
            raise HyperFramesRenderError(f"pip {pip.get('id') or idx}: trigger_keyword {trigger!r} not found in word_timestamps")
        pip_start, word_end_ms = span
        # Word-driven duration: never use hardcoded 3200/3400ms defaults.
        if end_trigger or pip.get("end_ms") is not None or pip.get("phrase"):
            pip_end = int(pip["end_ms"]) if pip.get("end_ms") is not None else word_end_ms
        elif pip.get("duration_ms") is not None and int(pip["duration_ms"]) > 0:
            # Preserve explicit caller override only when no end_trigger_keyword/phrase is supplied.
            pip_end = max(word_end_ms, pip_start + int(pip["duration_ms"]))
        else:
            pip_end = word_end_ms
        pip_end = min(duration_ms, max(pip_start + 500, pip_end))
        pip_kind = str(pip.get("kind") or ("audio_badge" if not pip.get("media_path") and pip.get("waveform") else "media")).strip().lower()
        pip_mw, pip_mh = _probe_image_dimensions(pip.get("media_path"), asset_base_dir)
        pip_row: Dict[str, Any] = {
            "id": str(pip.get("id") or f"pip-{idx+1}"),
            "kind": pip_kind,
            "trigger_keyword": trigger,
            **({"end_trigger_keyword": end_trigger} if end_trigger else {}),
            "matched_word_ms": pip_start,
            "word_span_end_ms": word_end_ms,
            "start_ms": pip_start,
            "end_ms": pip_end,
            "label": _sanitize_visible_label(pip.get("label"), "") or _sanitize_visible_label(trigger, ""),
            "caption": str(pip.get("caption") or ""),
            "media_path": str(pip.get("media_path") or ""),
            **({"media_width": pip_mw, "media_height": pip_mh} if pip_mw and pip_mh else {}),
            "media_fit": str(pip.get("media_fit") or "contain"),
            "position": str(pip.get("position") or "bottom-right"),
            "shape": str(pip.get("shape") or "rounded"),
            "transition_duration_s": float(pip.get("transition_duration_s", 0.25)),
        }
        if pip.get("brand_tag"):
            pip_row["brand_tag"] = str(pip["brand_tag"])
        if pip.get("icon"):
            try:
                pip_row["icon_svg"] = resolve_icon_svg(str(pip["icon"]), color=accent_hex, size=22, stroke_width=2.1)
            except FileNotFoundError:
                pass
        if pip.get("layout"):
            pip_row["layout"] = str(pip["layout"])
        if pip.get("focus_zoom"):
            fz = dict(pip["focus_zoom"])
            if fz.get("trigger_keyword") and fz.get("delay_s") is None:
                m_fz = align_keyword_ms(words, str(fz["trigger_keyword"]), min_start_ms=pip_start)
                if m_fz is not None and pip_start <= m_fz[0] < pip_end:
                    fz["delay_s"] = round(max(0.0, (m_fz[0] - pip_start) / 1000.0), 3)
            pip_row["focus_zoom"] = fz
        if pip.get("highlight_sweep"):
            hs = dict(pip["highlight_sweep"])
            if hs.get("trigger_keyword") and hs.get("delay_s") is None:
                m_hs = align_keyword_ms(words, str(hs["trigger_keyword"]), min_start_ms=pip_start)
                if m_hs is not None and pip_start <= m_hs[0] < pip_end:
                    hs["delay_s"] = round(max(0.0, (m_hs[0] - pip_start) / 1000.0), 3)
            pip_row["highlight_sweep"] = hs
        pips_out.append(pip_row)

    highlights = list(plan_spec.get("caption_highlights") or [])
    if plan_spec.get("captions"):
        captions_out = list(plan_spec["captions"])
    else:
        captions_out = build_captions_from_words(
            words, max_chars=MAX_CAPTION_CHARS, highlights=highlights, duration_ms=duration_ms,
        )

    short_brand = _load_account_brand_short(account_slug)
    raw_hdr = dict(plan_spec.get("header") or {})
    raw_kicker = str(raw_hdr.get("kicker") or "").strip()
    if not raw_kicker or raw_kicker.lower() == account_slug.lower() or len(raw_kicker) > 16:
        kicker_val = short_brand
    else:
        kicker_val = _sanitize_visible_label(raw_kicker, short_brand) or short_brand
    clean_hdr = {
        "kicker": kicker_val,
        "episode_tag": _sanitize_visible_label(raw_hdr.get("episode_tag"), ""),
    }

    timeline: Dict[str, Any] = {
        "schema": TIMELINE_SCHEMA,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "meta": {
            "account_slug": account_slug,
            "display_brand_short": short_brand,
            "template": template,
            **({"theme": design_bundle["theme"], "is_dark": design_bundle.get("is_dark", False)} if design_bundle.get("theme") else {}),
            **({"backdrop": design_bundle["backdrop"]} if design_bundle.get("backdrop") else {}),
            **({"surface_style": surface_style} if surface_style else {}),
            "width": 1080,
            "height": 1920,
            "fps": 30,
            "duration_ms": duration_ms,
            "total_beats": int(total_episode_beats or len(beats_out)),
            "palette": palette,
            "safe_zone": safe_zone,
            "typography": typography,
            "audio_path": audio_path.as_posix(),
            **({"bgm_path": bgm_path.as_posix(), "bgm_duck_db": float(bgm_duck_db)} if bgm_path else {}),
        },
        "header": clean_hdr,
        "beats": beats_out,
        "pips": pips_out,
        "captions": captions_out,
    }
    return timeline


def _collect_visual_events_ms(timeline: Dict[str, Any]) -> List[int]:
    """Return sorted distinct timestamps (ms) where a visual change occurs."""
    duration_ms = int((timeline.get("meta") or {}).get("duration_ms") or 0)
    events: set[int] = {0}
    if duration_ms > 0:
        events.add(duration_ms)
    for beat in timeline.get("beats") or []:
        if beat.get("start_ms") is not None:
            events.add(int(beat["start_ms"]))
        b_slots = beat.get("slots") or {}
        for pt in b_slots.get("points") or []:
            if isinstance(pt, dict) and pt.get("reveal_at_ms") is not None:
                events.add(int(pt["reveal_at_ms"]))
        for sub_key in ("focus_zoom", "highlight_sweep", "highlight_box"):
            sub = b_slots.get(sub_key)
            if isinstance(sub, dict) and sub.get("delay_s") is not None and beat.get("start_ms") is not None:
                events.add(int(beat["start_ms"]) + int(round(float(sub["delay_s"]) * 1000)))
        if (b_slots.get("strike_value") or b_slots.get("counter_to") is not None or b_slots.get("hero_stat")) and beat.get("start_ms") is not None:
            events.add(int(beat["start_ms"]) + 480)
        sm = b_slots.get("slot_matrix")
        if isinstance(sm, dict):
            for ph in sm.get("phases") or []:
                if isinstance(ph, dict) and ph.get("at_ms") is not None:
                    events.add(int(ph["at_ms"]))
            for it in sm.get("items") or []:
                if isinstance(it, dict) and it.get("reveal_at_ms") is not None:
                    events.add(int(it["reveal_at_ms"]))
            if isinstance(sm.get("overflow_alert"), dict) and sm["overflow_alert"].get("at_ms") is not None:
                events.add(int(sm["overflow_alert"]["at_ms"]))
            if sm.get("counter_at_ms") is not None:
                events.add(int(sm["counter_at_ms"]))
        lw = b_slots.get("live_workflow")
        if isinstance(lw, dict):
            for grp_key in ("pages", "cursor_steps", "terminal_lines"):
                for entry in lw.get(grp_key) or []:
                    if isinstance(entry, dict) and entry.get("at_ms") is not None:
                        events.add(int(entry["at_ms"]))
        pack_data = b_slots.get("pack_data")
        if isinstance(pack_data, dict):
            for anchor in pack_data.get("anchors_s") or []:
                if isinstance(anchor, dict) and anchor.get("abs_s") is not None:
                    events.add(int(round(float(anchor["abs_s"]) * 1000.0)))
    for pip in timeline.get("pips") or []:
        if pip.get("start_ms") is not None:
            events.add(int(pip["start_ms"]))
        if pip.get("end_ms") is not None:
            end_ms = int(pip["end_ms"])
            if 0 < end_ms < duration_ms:
                events.add(end_ms)
    for idx_c, cue in enumerate(timeline.get("captions") or []):
        if cue.get("start_ms") is not None and (idx_c > 0 or str(cue.get("highlight") or "").strip()):
            events.add(int(cue["start_ms"]))
    for extra in timeline.get("visual_events_ms") or []:
        events.add(int(extra))
    return sorted(t for t in events if 0 <= t <= max(0, duration_ms))


def validate_timeline(
    timeline: Dict[str, Any],
    *,
    base_dir: Optional[Path] = None,
    enforce_pacing: bool = True,
) -> None:
    """Enforce motion, palette, caption length, visual pacing, and asset rules."""
    if timeline.get("schema") != TIMELINE_SCHEMA:
        raise HyperFramesRenderError(f"invalid timeline schema: {timeline.get('schema')!r}")
    meta = timeline.get("meta") or {}
    template = meta.get("template")
    if template not in SUPPORTED_TEMPLATES:
        raise HyperFramesRenderError(f"unsupported template {template!r}")
    account_slug = str(meta.get("account_slug") or "")
    expected_palette = _load_design_tokens(account_slug, theme=meta.get("theme"))["palette"]
    actual_palette = meta.get("palette") or {}
    for key in ("base", "surface", "ink", "accent", "problem"):
        if str(actual_palette.get(key) or "").upper() != str(expected_palette.get(key) or "").upper():
            raise HyperFramesRenderError(
                f"palette mismatch on {key!r}: got {actual_palette.get(key)!r}, expected {expected_palette.get(key)!r}"
            )
    if meta.get("bgm_path"):
        duck = float(meta.get("bgm_duck_db", 0.0))
        if not (MIN_BGM_DUCK_DB <= duck <= MAX_BGM_DUCK_DB):
            raise HyperFramesRenderError(
                f"bgm_duck_db={duck} outside allowed [{MIN_BGM_DUCK_DB}, {MAX_BGM_DUCK_DB}] dB"
            )

    for beat in timeline.get("beats") or []:
        t_name = str(beat.get("transition") or "fade_slide_up").lower()
        if t_name in FORBIDDEN_MOTION_TOKENS:
            raise HyperFramesRenderError(f"forbidden transition {t_name!r} in beat {beat.get('id')}")
        dur = float(beat.get("transition_duration_s", 0.18))
        if dur != 0.0 and not (0.12 <= dur <= 0.3):
            raise HyperFramesRenderError(
                f"beat {beat.get('id')}: transition_duration_s={dur} must be 0 (hard cut) or within [0.12, 0.3]"
            )
        slots = beat.get("slots") or {}
        fit = str(slots.get("media_fit") or "contain")
        if fit not in ALLOWED_MEDIA_FITS:
            raise HyperFramesRenderError(f"beat {beat.get('id')}: invalid media_fit {fit!r}")
        media = slots.get("media_path")
        if media:
            ext = Path(str(media)).suffix.lower()
            if ext not in ALLOWED_MEDIA_EXTS:
                raise HyperFramesRenderError(
                    f"beat {beat.get('id')}: unsupported media extension {ext!r}; allowed {sorted(ALLOWED_MEDIA_EXTS)}"
                )
        if media and base_dir is not None:
            resolved = _resolve_asset_path(str(media), base_dir)
            if not resolved.is_file():
                raise HyperFramesRenderError(f"beat {beat.get('id')}: media_path not found: {resolved}")
        lw_cfg = slots.get("live_workflow")
        if isinstance(lw_cfg, dict):
            lw_media_list = [lw_cfg.get("media_path")] + [
                pg.get("media_path") for pg in (lw_cfg.get("pages") or []) if isinstance(pg, dict)
            ]
            for lw_m in lw_media_list:
                if not lw_m:
                    continue
                ext = Path(str(lw_m)).suffix.lower()
                if ext not in ALLOWED_MEDIA_EXTS:
                    raise HyperFramesRenderError(
                        f"beat {beat.get('id')}: unsupported live_workflow media extension {ext!r}"
                    )
                if base_dir is not None:
                    resolved = _resolve_asset_path(str(lw_m), base_dir)
                    if not resolved.is_file():
                        raise HyperFramesRenderError(f"beat {beat.get('id')}: live_workflow media_path not found: {resolved}")
        pack_data = slots.get("pack_data")
        if isinstance(pack_data, dict):
            from contentops.media.motion_pack import MotionPackError, assert_pack_css_safe

            try:
                assert_pack_css_safe(pack_data)
            except MotionPackError as exc:
                raise HyperFramesRenderError(f"beat {beat.get('id')}: {exc}") from None

    for pip in timeline.get("pips") or []:
        dur = float(pip.get("transition_duration_s", 0.25))
        if dur != 0.0 and not (0.2 <= dur <= 0.3):
            raise HyperFramesRenderError(
                f"pip {pip.get('id')}: transition_duration_s={dur} must be 0 or within [0.2, 0.3]"
            )
        fit = str(pip.get("media_fit") or "contain")
        if fit not in ALLOWED_MEDIA_FITS:
            raise HyperFramesRenderError(f"pip {pip.get('id')}: invalid media_fit {fit!r}")
        media = pip.get("media_path")
        pip_kind = str(pip.get("kind") or "media").strip().lower()
        if not media:
            if pip_kind == "audio_badge":
                continue
            raise HyperFramesRenderError(f"pip {pip.get('id')}: media_path is required")
        ext = Path(str(media)).suffix.lower()
        if ext not in ALLOWED_MEDIA_EXTS:
            raise HyperFramesRenderError(
                f"pip {pip.get('id')}: unsupported media extension {ext!r}; allowed {sorted(ALLOWED_MEDIA_EXTS)}"
            )
        if base_dir is not None:
            resolved = _resolve_asset_path(str(media), base_dir)
            if not resolved.is_file():
                raise HyperFramesRenderError(f"pip {pip.get('id')}: media_path not found: {resolved}")

    for idx, cue in enumerate(timeline.get("captions") or []):
        text = str(cue.get("text") or "")
        if _visible_char_len(text) > MAX_CAPTION_CHARS:
            raise HyperFramesRenderError(
                f"caption[{idx}] exceeds {MAX_CAPTION_CHARS} Chinese chars ({_visible_char_len(text)}): {text!r}"
            )

    duration_ms = int(meta.get("duration_ms") or 0)
    is_bespoke = bool(meta.get("custom_scene") or meta.get("custom_scene_dir"))
    if enforce_pacing and duration_ms > 0 and not is_bespoke:
        events = _collect_visual_events_ms(timeline)
        if duration_ms > OPENING_HOOK_WINDOW_MS:
            has_opening_hook = any(0 < t <= OPENING_HOOK_WINDOW_MS for t in events if t < duration_ms)
            if not has_opening_hook:
                raise HyperFramesRenderError(
                    f"visual pacing violation: no opening hook visual change within first {OPENING_HOOK_WINDOW_MS}ms"
                )
        for prev_ms, next_ms in zip(events, events[1:]):
            gap = next_ms - prev_ms
            if gap > MAX_STATIC_VISUAL_GAP_MS:
                raise HyperFramesRenderError(
                    f"visual pacing violation: static interval {prev_ms}ms..{next_ms}ms ({gap}ms) "
                    f"exceeds {MAX_STATIC_VISUAL_GAP_MS}ms limit (recommended 3000-5000ms)"
                )


def validate_composition_html(html_text: str) -> None:
    """Reject unsafe CSS/HTML constructs (remote font imports, infinite blink, script injection, fullscreen blockers)."""
    lowered = html_text.casefold()
    for token in FORBIDDEN_CSS_TOKENS:
        if token in lowered:
            raise HyperFramesRenderError(f"forbidden visual CSS/motion token detected in template: {token!r}")
    for rule_name, pattern in FORBIDDEN_CSS_PATTERNS:
        m = pattern.search(html_text)
        if m:
            raise HyperFramesRenderError(
                f"forbidden CSS rule ({rule_name}) detected in template: {m.group(0)!r}"
            )


def _resolve_gsap() -> Path:
    explicit = os.environ.get("CONTENTOPS_GSAP_JS", "").strip()
    if explicit:
        cand = Path(explicit).expanduser()
        if cand.is_file():
            return cand
        raise HyperFramesRenderError(f"CONTENTOPS_GSAP_JS not found: {cand}")
    for cand in GSAP_CANDIDATES:
        if cand.is_file():
            return cand
    raise HyperFramesRenderError(
        "gsap.min.js not found in templates/video/vendor/gsap.min.js or node_modules/gsap"
    )


def _stage_asset(src: Path, assets_dir: Path, used_names: set[str]) -> str:
    name = src.name.lstrip(".") or "asset.bin"
    stem, suffix = Path(name).stem, Path(name).suffix
    counter = 1
    while name in used_names:
        name = f"{stem}-{counter}{suffix}"
        counter += 1
    used_names.add(name)
    dest = assets_dir / name
    shutil.copy2(src, dest)
    return f"assets/{name}"


def _resolve_asset_path(raw: str, asset_base_dir: Path) -> Path:
    p = Path(raw)
    if p.is_absolute():
        return p
    for base in (asset_base_dir, ROOT):
        cand = (base / p).resolve()
        if cand.is_file():
            return cand
    return (asset_base_dir / p).resolve()


def hydrate_composition(
    timeline: Dict[str, Any],
    *,
    work_dir: Path,
    asset_base_dir: Path,
) -> Path:
    """Copy locked template (or project-level bespoke scene) + assets into work_dir and inject timeline JSON."""
    meta = timeline["meta"]
    template = meta["template"]
    custom_scene_dir_raw = str(meta.get("custom_scene_dir") or "").strip()
    custom_scene_dir: Optional[Path] = Path(custom_scene_dir_raw).resolve() if custom_scene_dir_raw else None
    if custom_scene_dir is not None:
        tpl_html = custom_scene_dir / "index.html"
        if not tpl_html.is_file():
            raise HyperFramesRenderError(f"bespoke scene entry missing: {tpl_html}")
    else:
        tpl_html = ROOT / "templates" / "video" / template / "index.html"
        if not tpl_html.is_file():
            raise HyperFramesRenderError(f"locked template missing: {tpl_html}")

    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    if custom_scene_dir is not None:
        for item in custom_scene_dir.iterdir():
            if item.name.startswith(".") or item.name in ("index.html", "timeline.json", "__pycache__"):
                continue
            dest_item = work_dir / item.name
            if item.is_dir():
                shutil.copytree(item, dest_item, dirs_exist_ok=True)
            elif item.is_file():
                shutil.copy2(item, dest_item)
    vendor_dir = work_dir / "vendor"
    vendor_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(_resolve_gsap(), vendor_dir / "gsap.min.js")

    fonts_dir = work_dir / "fonts"
    fonts_dir.mkdir(parents=True, exist_ok=True)
    for font_name in ("msyh.ttc", "consola.ttf"):
        for font_root in (Path("C:/Windows/Fonts"), Path("/usr/share/fonts")):
            candidate = font_root / font_name
            if candidate.is_file():
                shutil.copy2(candidate, fonts_dir / font_name)
                break

    assets_dir = work_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    used_names: set[str] = set()

    staged = json.loads(json.dumps(timeline))
    audio_src = _resolve_asset_path(staged["meta"]["audio_path"], asset_base_dir)
    staged["meta"]["audio_src"] = _stage_asset(audio_src, assets_dir, used_names)

    if staged["meta"].get("backdrop"):
        bd_path = _resolve_asset_path(str(staged["meta"]["backdrop"]), ROOT)
        if bd_path.is_file():
            staged["meta"]["backdrop_src"] = _stage_asset(bd_path, assets_dir, used_names)

    for beat in staged.get("beats") or []:
        slots = beat.get("slots") or {}
        if slots.get("media_path"):
            src = _resolve_asset_path(slots["media_path"], asset_base_dir)
            slots["media_path"] = _stage_asset(src, assets_dir, used_names)
        lw_cfg = slots.get("live_workflow")
        if isinstance(lw_cfg, dict):
            if lw_cfg.get("media_path"):
                src = _resolve_asset_path(lw_cfg["media_path"], asset_base_dir)
                lw_cfg["media_path"] = _stage_asset(src, assets_dir, used_names)
            for pg in lw_cfg.get("pages") or []:
                if isinstance(pg, dict) and pg.get("media_path"):
                    src = _resolve_asset_path(pg["media_path"], asset_base_dir)
                    pg["media_path"] = _stage_asset(src, assets_dir, used_names)

    for pip in staged.get("pips") or []:
        if pip.get("media_path"):
            src = _resolve_asset_path(pip["media_path"], asset_base_dir)
            pip["media_path"] = _stage_asset(src, assets_dir, used_names)

    raw_html = tpl_html.read_text(encoding="utf-8")
    validate_composition_html(raw_html)
    duration_s = max(1.0, float(staged["meta"]["duration_ms"]) / 1000.0)
    injected_json = json.dumps(staged, ensure_ascii=False).replace("</", "<\\/")
    rendered_html = (
        raw_html
        .replace("__DURATION_S__", f"{duration_s:.3f}")
        .replace("__TIMELINE_JSON__", injected_json)
    )
    index_path = work_dir / "index.html"
    index_path.write_text(rendered_html, encoding="utf-8")
    (work_dir / "timeline.json").write_text(
        json.dumps(staged, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    if staged.get("meta", {}).get("word_timestamps") is not None:
        (work_dir / "word_timestamps.json").write_text(
            json.dumps(
                {
                    "schema": "contentops.word-timestamps/v1",
                    "duration_ms": int(staged["meta"]["duration_ms"]),
                    "words": list(staged["meta"]["word_timestamps"]),
                },
                indent=2,
                ensure_ascii=False,
            ) + "\n",
            encoding="utf-8",
        )
    return index_path


def collect_sfx_events(
    timeline: Dict[str, Any],
    *,
    sfx_dir: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Derive millisecond-aligned procedural SFX events from timeline beats, PiPs, and highlights."""
    if timeline.get("sfx_disabled"):
        return []
    base_dir = sfx_dir or SFX_DIR
    duration_ms = int((timeline.get("meta") or {}).get("duration_ms") or 0)
    if duration_ms <= 0:
        return []

    raw_events: List[Dict[str, Any]] = []
    explicit = timeline.get("sfx_events")
    if isinstance(explicit, list) and explicit:
        for item in explicit:
            name = str(item.get("sfx") or "").strip()
            if name not in SFX_FILES:
                continue
            raw_events.append({
                "time_ms": int(item.get("time_ms") or 0),
                "sfx": name,
                "gain_db": float(item.get("gain_db", SFX_DEFAULT_GAIN_DB[name])),
                "reason": str(item.get("reason") or "explicit"),
            })
    else:
        occupied_ms: List[int] = []
        for idx, beat in enumerate(timeline.get("beats") or []):
            start_ms = int(beat.get("start_ms") or 0)
            slots = beat.get("slots") or {}
            is_problem = str(slots.get("status_tone") or "").lower() == "problem"
            if is_problem:
                t_ms = max(20, start_ms)
                raw_events.append({
                    "time_ms": t_ms,
                    "sfx": "thud_low",
                    "gain_db": SFX_DEFAULT_GAIN_DB["thud_low"],
                    "reason": f"beat:{beat.get('id') or idx}:problem",
                })
                occupied_ms.append(t_ms)
            elif idx > 0:
                t_ms = max(0, start_ms - 60)
                raw_events.append({
                    "time_ms": t_ms,
                    "sfx": "whoosh_soft",
                    "gain_db": SFX_DEFAULT_GAIN_DB["whoosh_soft"],
                    "reason": f"beat:{beat.get('id') or idx}:transition",
                })
                occupied_ms.append(t_ms)
            if slots.get("strike_value") or slots.get("counter_to") is not None:
                tick_ms = min(max(0, duration_ms - 120), start_ms + 380)
                raw_events.append({
                    "time_ms": tick_ms,
                    "sfx": "tick_mech",
                    "gain_db": SFX_DEFAULT_GAIN_DB["tick_mech"],
                    "reason": f"beat:{beat.get('id') or idx}:metric",
                })
                occupied_ms.append(tick_ms)

        for idx, pip in enumerate(timeline.get("pips") or []):
            p_ms = max(0, int(pip.get("start_ms") or 0))
            raw_events.append({
                "time_ms": p_ms,
                "sfx": "pop_crisp",
                "gain_db": SFX_DEFAULT_GAIN_DB["pop_crisp"],
                "reason": f"pip:{pip.get('id') or idx}",
            })
            occupied_ms.append(p_ms)

        for idx, cue in enumerate(timeline.get("captions") or []):
            hl = str(cue.get("highlight") or "").strip()
            if not hl:
                continue
            hl_ms = int(cue.get("start_ms") or 0)
            for w in cue.get("words") or []:
                w_txt = str(w.get("word") or "")
                if w_txt and (w_txt in hl or hl in w_txt):
                    hl_ms = int(w.get("start_ms") or hl_ms)
                    break
            if any(abs(hl_ms - prev) < 420 for prev in occupied_ms):
                continue
            raw_events.append({
                "time_ms": hl_ms,
                "sfx": "tick_mech",
                "gain_db": SFX_DEFAULT_GAIN_DB["tick_mech"],
                "reason": f"caption:{idx}:{hl}",
            })
            occupied_ms.append(hl_ms)

    resolved_events: List[Dict[str, Any]] = []
    for ev in raw_events:
        t_ms = int(ev["time_ms"])
        if t_ms < 0 or t_ms >= max(1, duration_ms - 50):
            continue
        fname = SFX_FILES[ev["sfx"]]
        wav_path = (AUDIO_LIB_SFX_DIR / fname) if (sfx_dir is None and (AUDIO_LIB_SFX_DIR / fname).is_file()) else (base_dir / fname)
        if not wav_path.is_file():
            continue
        gain_db = max(-18.0, min(-15.0, float(ev["gain_db"])))
        resolved_events.append({
            "time_ms": t_ms,
            "sfx": ev["sfx"],
            "gain_db": gain_db,
            "path": wav_path,
            "reason": ev["reason"],
        })
    resolved_events.sort(key=lambda r: (r["time_ms"], r["sfx"]))
    return resolved_events


def _build_audio_mix_graph(
    *,
    sfx_events: Sequence[Dict[str, Any]],
    has_bgm: bool,
    bgm_duck_db: float,
) -> Tuple[List[Path], str]:
    """Construct FFmpeg inputs (beyond norm_voice) and filter_complex graph for voice + SFX + optional BGM."""
    extra_inputs: List[Path] = []
    filter_parts: List[str] = ["[0:a]aresample=48000,aformat=channel_layouts=stereo[voice]"]
    mix_labels: List[str] = ["[voice]"]

    if sfx_events:
        grouped: Dict[Path, List[Dict[str, Any]]] = {}
        for ev in sfx_events:
            p = Path(ev["path"])
            grouped.setdefault(p, []).append(ev)

        sfx_branches: List[str] = []
        for sfx_path, events in grouped.items():
            input_idx = 1 + len(extra_inputs)
            extra_inputs.append(sfx_path)
            if len(events) == 1:
                ev = events[0]
                t_ms = int(ev["time_ms"])
                delay_seg = f"adelay={t_ms}|{t_ms}," if t_ms > 0 else ""
                lbl = f"[sfx_{len(sfx_branches)}]"
                filter_parts.append(
                    f"[{input_idx}:a]aresample=48000,aformat=channel_layouts=stereo,"
                    f"{delay_seg}volume={ev['gain_db']:.1f}dB{lbl}"
                )
                sfx_branches.append(lbl)
            else:
                split_labels = [f"[s_{input_idx}_{j}]" for j in range(len(events))]
                filter_parts.append(
                    f"[{input_idx}:a]aresample=48000,aformat=channel_layouts=stereo,"
                    f"asplit={len(events)}{''.join(split_labels)}"
                )
                for j, ev in enumerate(events):
                    t_ms = int(ev["time_ms"])
                    delay_seg = f"adelay={t_ms}|{t_ms}," if t_ms > 0 else ""
                    lbl = f"[sfx_{len(sfx_branches)}]"
                    filter_parts.append(
                        f"{split_labels[j]}{delay_seg}volume={ev['gain_db']:.1f}dB{lbl}"
                    )
                    sfx_branches.append(lbl)

        if len(sfx_branches) == 1:
            mix_labels.append(sfx_branches[0])
        else:
            filter_parts.append(
                f"{''.join(sfx_branches)}amix=inputs={len(sfx_branches)}:duration=longest:dropout_transition=0:normalize=0[sfx_bus]"
            )
            mix_labels.append("[sfx_bus]")

    if has_bgm:
        bgm_idx = 1 + len(extra_inputs)
        duck_factor_db = -abs(float(bgm_duck_db))
        filter_parts.append(f"[{bgm_idx}:a]aresample=48000,aformat=channel_layouts=stereo,volume=-18dB[bgm_base]")
        filter_parts.append(
            f"[bgm_base][voice]sidechaincompress=threshold=0.02:ratio=6:attack=20:release=250,"
            f"volume={duck_factor_db}dB[bgm_ducked]"
        )
        mix_labels.append("[bgm_ducked]")

    if len(mix_labels) == 1:
        filter_parts.append("[voice]alimiter=limit=0.841:level=0[aout]")
    elif has_bgm:
        filter_parts.append(
            f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0:normalize=0,"
            f"loudnorm=I={TARGET_VOICE_LUFS}:TP={TARGET_TRUE_PEAK_DB}:LRA=11[aout]"
        )
    else:
        filter_parts.append(
            f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0:normalize=0,"
            f"alimiter=limit=0.841:level=0[aout]"
        )
    return extra_inputs, ";".join(filter_parts)


def _postprocess_audio_mux(
    *,
    raw_video: Path,
    voice_wav: Path,
    out_mp4: Path,
    bgm_path: Optional[Path] = None,
    bgm_duck_db: float = 5.0,
    sfx_events: Optional[Sequence[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Normalize narration to -14 LUFS (two-pass), mix procedural SFX (-18..-15 dB) and optional ducked BGM."""
    from contentops.media.compositor import BT709_SETPARAMS, BT709_X264_FLAGS, two_pass_loudnorm_audio

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    norm_voice = out_mp4.parent / f".{out_mp4.stem}-voice-14lufs.wav"
    two_pass_loudnorm_audio(
        voice_wav,
        norm_voice,
        target_lufs=TARGET_VOICE_LUFS,
        target_tp=TARGET_TRUE_PEAK_DB,
        lra=11.0,
        channels=1,
        sample_rate=48000,
    )

    voice_stats = measure_audio(norm_voice)
    mixed_audio = norm_voice
    active_sfx = list(sfx_events or [])
    has_bgm = bgm_path is not None and bgm_path.is_file()

    if active_sfx or has_bgm:
        mixed_wav = out_mp4.parent / f".{out_mp4.stem}-mixed.wav"
        sfx_inputs, filter_complex = _build_audio_mix_graph(
            sfx_events=active_sfx,
            has_bgm=has_bgm,
            bgm_duck_db=bgm_duck_db,
        )
        cmd_mix: List[str] = ["ffmpeg", "-y", "-hide_banner", "-nostdin", "-i", str(norm_voice)]
        for sfx_p in sfx_inputs:
            cmd_mix.extend(["-i", str(sfx_p)])
        if has_bgm and bgm_path is not None:
            cmd_mix.extend(["-stream_loop", "-1", "-i", str(bgm_path)])
        cmd_mix.extend([
            "-filter_complex", filter_complex,
            "-map", "[aout]", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            str(mixed_wav),
        ])
        res_mix = hidden_run(cmd_mix, timeout=180)
        if res_mix.returncode != 0 or not mixed_wav.is_file():
            raise HyperFramesRenderError(f"ffmpeg SFX/BGM audio mix failed: {(res_mix.stderr or '')[-400:]}")
        mixed_audio = mixed_wav

    cmd_mux = [
        "ffmpeg", "-y", "-hide_banner", "-nostdin",
        "-i", str(raw_video),
        "-i", str(mixed_audio),
        "-map", "0:v:0", "-map", "1:a:0",
        "-vf", f"scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,{BT709_SETPARAMS}",
        "-c:v", "libx264", "-preset", "fast", "-threads", "2", "-pix_fmt", "yuv420p",
        *BT709_X264_FLAGS, "-r", "30",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-shortest", str(out_mp4),
    ]
    res_mux = hidden_run(cmd_mux, timeout=300)
    if res_mux.returncode != 0 or not out_mp4.is_file():
        raise HyperFramesRenderError(f"ffmpeg mux failed: {(res_mux.stderr or '')[-400:]}")

    final_audio_stats = measure_audio(out_mp4)
    return {
        "voice_lufs_after_norm": voice_stats.integrated_lufs,
        "voice_true_peak_db": voice_stats.true_peak_db,
        "final_lufs": final_audio_stats.integrated_lufs,
        "final_true_peak_db": final_audio_stats.true_peak_db,
        "bgm_applied": has_bgm,
        "bgm_duck_db": float(bgm_duck_db) if has_bgm else None,
        "sfx_applied": bool(active_sfx),
        "sfx_count": len(active_sfx),
        "sfx_events": [
            {"time_ms": ev["time_ms"], "sfx": ev["sfx"], "gain_db": ev["gain_db"], "reason": ev["reason"]}
            for ev in active_sfx
        ],
    }


def _resolve_hyperframes_prefix(env: Mapping[str, str]) -> List[str]:
    """Prefer cached Node CLI entry to avoid double-Node npx commit overhead on Windows."""
    node_bin = shutil.which("node")
    if node_bin:
        candidates: List[Path] = []
        cli_override = str(env.get("HYPERFRAMES_CLI_JS") or "").strip()
        if cli_override:
            candidates.append(Path(cli_override))
        cache_roots: List[Path] = []
        for raw_root in (
            env.get("npm_config_cache"),
            env.get("LOCALAPPDATA") and str(Path(env["LOCALAPPDATA"]) / "npm-cache"),
            env.get("APPDATA") and str(Path(env["APPDATA"]) / "npm-cache"),
            r"D:\Caches\npm-cache",
        ):
            if raw_root:
                p = Path(str(raw_root))
                if p.is_dir() and p not in cache_roots:
                    cache_roots.append(p)
        for cache_root in cache_roots:
            npx_dir = cache_root / "_npx"
            if npx_dir.is_dir():
                for found in sorted(npx_dir.glob("*/node_modules/hyperframes/dist/cli.js"), reverse=True):
                    candidates.append(found)
        for cand in candidates:
            if cand.is_file():
                cmd = [node_bin]
                if os.name == "nt":
                    cmd.append("--max-semi-space-size=8")
                cmd.append(str(cand))
                return cmd

    npx_bin = shutil.which("npx")
    if not npx_bin:
        raise HyperFramesRenderError("npx not found on PATH; HyperFrames CLI is required")
    return [npx_bin, "--yes", "hyperframes"]


def render_from_timeline(
    timeline: Dict[str, Any],
    *,
    work_dir: Path,
    out_mp4: Path,
    asset_base_dir: Path,
    receipt_out: Optional[Path] = None,
    quality: str = "high",
    skip_render: bool = False,
    workers: Optional[int] = None,
) -> Dict[str, Any]:
    """Validate, lint/check with HyperFrames, render, and normalize loudness."""
    validate_timeline(timeline, base_dir=asset_base_dir)
    index_path = hydrate_composition(timeline, work_dir=work_dir, asset_base_dir=asset_base_dir)

    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    if not env.get("HYPERFRAMES_BROWSER_PATH"):
        local_app = env.get("LOCALAPPDATA", "")
        if local_app:
            pw_root = Path(local_app) / "ms-playwright"
            if pw_root.is_dir():
                for shell_dir in sorted(pw_root.glob("chromium_headless_shell-*"), reverse=True):
                    cand = shell_dir / "chrome-headless-shell-win64" / "chrome-headless-shell.exe"
                    if cand.is_file():
                        env["HYPERFRAMES_BROWSER_PATH"] = str(cand)
                        break

    hf_prefix = _resolve_hyperframes_prefix(env)
    lint_res = hidden_run([*hf_prefix, "lint", str(work_dir)], cwd=str(ROOT), env=env, timeout=180)
    if lint_res.returncode != 0:
        raise HyperFramesRenderError(
            f"hyperframes lint failed (exit {lint_res.returncode}): {(lint_res.stdout or '') + (lint_res.stderr or '')}"
        )

    browser_env = dict(env)
    use_swiftshader_flag = (
        os.name == "nt"
        and str(browser_env.get("PRODUCER_BROWSER_GPU_MODE", "")).strip().lower() != "hardware"
    )
    if use_swiftshader_flag:
        # Windows headless ANGLE D3D11 can intermittently fail Page.captureScreenshot; default to SwiftShader unless hardware is explicitly requested.
        browser_env.setdefault("PRODUCER_BROWSER_GPU_MODE", "swiftshader")

    check_cmd = [*hf_prefix, "check", str(work_dir), "--samples", "3", "--json"]
    if use_swiftshader_flag:
        check_cmd.append("--no-browser-gpu")
    check_res = hidden_run(check_cmd, cwd=str(ROOT), env=browser_env, timeout=240)
    if check_res.returncode != 0:
        raise HyperFramesRenderError(
            f"hyperframes check failed (exit {check_res.returncode}): {(check_res.stdout or '') + (check_res.stderr or '')}"
        )

    raw_mp4 = work_dir / "raw-render.mp4"
    audio_stats: Dict[str, Any] = {}
    if not skip_render:
        render_env = dict(browser_env)
        if os.name == "nt":
            render_env.setdefault("HF_SEGMENTED_CAPTURE", "true")
        render_cmd = [
            *hf_prefix, "render", str(work_dir),
            "--quality", quality,
            "--output", str(raw_mp4),
        ]
        if use_swiftshader_flag:
            render_cmd.append("--no-browser-gpu")
        if workers is not None:
            render_cmd.extend(["--workers", str(max(1, int(workers)))])
        elif os.name == "nt":
            render_cmd.append("--low-memory-mode")
        render_res = hidden_run(render_cmd, cwd=str(ROOT), env=render_env, timeout=900)
        if render_res.returncode != 0 or not raw_mp4.is_file():
            raise HyperFramesRenderError(
                f"hyperframes render failed (exit {render_res.returncode}): {(render_res.stdout or '') + (render_res.stderr or '')}"
            )
        expected_s = float(timeline["meta"]["duration_ms"]) / 1000.0
        raw_stats = measure_audio(raw_mp4)
        if raw_stats.duration_s is None or abs(raw_stats.duration_s - expected_s) > 0.6:
            raise HyperFramesRenderError(
                f"rendered raw video duration {raw_stats.duration_s}s disagrees with timeline duration {expected_s:.3f}s"
            )
        voice_wav = Path(timeline["meta"]["audio_path"])
        if not voice_wav.is_absolute():
            voice_wav = asset_base_dir / voice_wav
        bgm_raw = timeline["meta"].get("bgm_path")
        bgm_path = None
        if bgm_raw:
            bgm_path = Path(bgm_raw) if Path(bgm_raw).is_absolute() else (asset_base_dir / bgm_raw)
        sfx_events = collect_sfx_events(timeline)
        audio_stats = _postprocess_audio_mux(
            raw_video=raw_mp4,
            voice_wav=voice_wav,
            out_mp4=out_mp4,
            bgm_path=bgm_path,
            bgm_duck_db=float(timeline["meta"].get("bgm_duck_db") or 5.0),
            sfx_events=sfx_events,
        )

    receipt = {
        "schema": RENDER_RECEIPT_SCHEMA,
        "engine": "hyperframes",
        "template": timeline["meta"]["template"],
        "account_slug": timeline["meta"]["account_slug"],
        "composition_html": str(index_path),
        "lint_ok": True,
        "check_ok": True,
        "rendered": not skip_render,
        "output_mp4": str(out_mp4) if not skip_render else None,
        "duration_ms": timeline["meta"]["duration_ms"],
        "beats_count": len(timeline.get("beats") or []),
        "pips_count": len(timeline.get("pips") or []),
        "captions_count": len(timeline.get("captions") or []),
        "audio_postprocess": audio_stats,
        "human_review": "PENDING_FOUNDER_REVIEW",
        "production_ready": False,
        "publish_authorized": False,
    }
    if receipt_out is not None:
        receipt_out.parent.mkdir(parents=True, exist_ok=True)
        receipt_out.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return receipt


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Build Audio-First timeline and render via HyperFrames.")
    parser.add_argument("--timeline", default="", help="existing timeline.json to render")
    parser.add_argument("--plan", default="", help="beat/PiP plan JSON (used with --word-timestamps to build timeline.json)")
    parser.add_argument("--word-timestamps", default="", help="MiniMax word_timestamps.json")
    parser.add_argument("--audio", default="", help="narration WAV path")
    parser.add_argument("--bgm", default="", help="optional BGM audio path")
    parser.add_argument("--bgm-duck-db", type=float, default=5.0, help="BGM ducking dB (4..6)")
    parser.add_argument("--account", default="x-superplay-1024", help="account slug for palette DNA")
    parser.add_argument("--template", default="tech-demo-pip", choices=SUPPORTED_TEMPLATES)
    parser.add_argument("--theme", default="", help="Optional theme from config/design_tokens.json (dark-studio, clean-product, chalkboard-lab, pixel-hud)")
    parser.add_argument("--template-pack", default="", help="Optional sanitized MotionPack ID for motion-pack template")
    parser.add_argument("--timeline-out", default="", help="where to save generated timeline.json")
    parser.add_argument("--work-dir", required=True, help="HyperFrames composition staging directory")
    parser.add_argument("--out", required=True, help="final output MP4 path")
    parser.add_argument("--receipt", default="", help="write render receipt JSON here")
    parser.add_argument("--asset-base", default="", help="base directory for relative media paths")
    parser.add_argument("--quality", default="high", choices=("draft", "standard", "high"))
    parser.add_argument("--skip-render", action="store_true", help="run build/validate/lint/check only")
    args = parser.parse_args(argv)

    asset_base = Path(args.asset_base).resolve() if args.asset_base else ROOT
    try:
        if args.timeline:
            timeline = json.loads(Path(args.timeline).read_text(encoding="utf-8"))
        else:
            if not args.plan or not args.word_timestamps or not args.audio:
                parser.error("either --timeline or (--plan, --word-timestamps, --audio) is required")
            plan_spec = json.loads(Path(args.plan).read_text(encoding="utf-8"))
            wt_doc = json.loads(Path(args.word_timestamps).read_text(encoding="utf-8"))
            timeline = build_timeline(
                account_slug=args.account,
                template=args.template,
                word_timestamps_doc=wt_doc,
                plan_spec=plan_spec,
                audio_path=Path(args.audio),
                bgm_path=Path(args.bgm) if args.bgm else None,
                bgm_duck_db=args.bgm_duck_db,
                template_pack=(args.template_pack.strip() or None),
                theme=(args.theme.strip() or None),
                asset_base_dir=asset_base,
            )
            if args.timeline_out:
                t_out = Path(args.timeline_out)
                t_out.parent.mkdir(parents=True, exist_ok=True)
                t_out.write_text(json.dumps(timeline, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        receipt = render_from_timeline(
            timeline,
            work_dir=Path(args.work_dir).resolve(),
            out_mp4=Path(args.out).resolve(),
            asset_base_dir=asset_base,
            receipt_out=Path(args.receipt).resolve() if args.receipt else None,
            quality=args.quality,
            skip_render=args.skip_render,
        )
    except HyperFramesRenderError as exc:
        print(json.dumps({"ok": False, "state": "BLOCKED", "reason": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 4
    print(json.dumps({"ok": True, **receipt}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
