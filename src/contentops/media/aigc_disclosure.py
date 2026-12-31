"""Offline AI-content disclosure manifest for finished video packages.

Built from existing project receipts/storyboard records only — no network, no
credentials, never writes ``human-review.json`` and never publishes.

Official-rule basis (verified 2026-12-31, see QUALITY-STANDARD.md):
- China Interim Measures for AI-Generated Content Labelling (effective
  2025-09-01, CAC Order https://www.cac.gov.cn/2025-03/14/c_1743654684782215.htm):
  explicit label on initial video frame / playback vicinity, implicit metadata
  identifier, and user active declaration via the platform's own label feature;
  users must not maliciously delete, tamper, forge or hide labels (art. 10).
- YouTube synthetic/altered disclosure (answer/14328491) and 2026-05 automatic
  labelling blog: realistic altered/synthetic content disclosure; disclosure
  itself does not limit audience/monetization; unoriginal mass-produced templates
  remain restricted under inauthentic content policy (answer/1311392).
- TikTok community integrity guidelines (2026-08-25): label realistic AI-generated
  or significantly edited content; unoriginal/reused material without anything new
  is ineligible for For You feed distribution.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Mapping

SCHEMA = "contentops.aigc-disclosure/v1"

#: Asset kinds that count as generative or synthetic alteration.
AI_ASSET_KINDS = frozenset({
    "generated_image", "generated_video", "ai_image", "ai_video",
    "ai_generated", "digital_human", "avatar_generated", "synthetic_voice",
})
#: Voice providers whose narration is synthesized rather than human-recorded.
AI_VOICE_PROVIDERS = frozenset({"minimax", "minimax-clone", "minimax_tts", "sapi", "edge-tts", "tts"})

#: Official rule reference URLs (first-party sources only).
RULE_REFERENCES = {
    "china_cac_labelling_measures": "https://www.cac.gov.cn/2025-03/14/c_1743654684782215.htm",
    "youtube_altered_or_synthetic": "https://support.google.com/youtube/answer/14328491",
    "youtube_inauthentic_policy": "https://support.google.com/youtube/answer/1311392",
    "tiktok_integrity_authenticity": "https://www.tiktok.com/community-guidelines/en/integrity-authenticity",
}


def _read_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def classify_disclosure(
    *,
    has_ai_visual: bool,
    has_ai_audio: bool,
    has_digital_human: bool,
    platforms: List[str] | None = None,
) -> Dict[str, Any]:
    """Pure decision function mapping AI involvement to platform checklist items."""
    targets = [p.strip().lower() for p in (platforms or []) if p and p.strip()]
    involves_ai = bool(has_ai_visual or has_ai_audio or has_digital_human)
    # YouTube official exemptions cover non-realistic AI & minor aesthetic edits or
    # own-voice clone dubbing; realistic synthetic scenes / digital humans / foreign-voice
    # or realistic dubbing require checking. We surface a conservative decision flag and
    # leave final human confirmation mandatory (never auto-declare on YouTube Studio).
    youtube_recommendation = (
        "REVIEW_FOR_DISCLOSURE" if (has_ai_visual or has_digital_human) else
        ("CHECK_EXEMPTION_IF_OWN_VOICE_CLONE" if has_ai_audio else "NO_AI_DECLARATION_TRIGGERED")
    )
    china_required = involves_ai  # AIGC video under Measures arts. 3-6, 10
    tiktok_required = involves_ai  # conservative default for realistic synthetic media

    checklist = [
        {
            "id": "preserve_implicit_metadata",
            "required": True,
            "instruction": "Keep file metadata / any provider embedded C2PA or provenance markers; do not strip or re-encode solely to remove implicit labels.",
            "rule_ref": RULE_REFERENCES["china_cac_labelling_measures"],
        },
        {
            "id": "explicit_visual_label",
            "required": china_required,
            "instruction": "Ensure explicit AIGC notice is visible in the opening frame and/or player vicinity when AI-generated visuals/audio are present (China Measures art. 4).",
            "rule_ref": RULE_REFERENCES["china_cac_labelling_measures"],
        },
        {
            "id": "human_platform_declaration",
            "required": involves_ai,
            "instruction": "Human publisher must actively use each platform's native AI-content declaration switch (never automate publication or fabricate a declaration).",
            "rule_ref": RULE_REFERENCES["china_cac_labelling_measures"],
        },
        {
            "id": "originality_non_template_review",
            "required": True,
            "instruction": "Confirm original commentary/judgement is present and this episode is not an interchangeable mass-produced template episode (YouTube inauthentic / TikTok unoriginal).",
            "rule_ref": RULE_REFERENCES["youtube_inauthentic_policy"],
        },
    ]

    per_platform = {
        "douyin": {"declaration_switch": "发布设置中的 AI 生成内容主动声明", "required": china_required},
        "shipinhao": {"declaration_switch": "发表页内容声明中的 AI 技术制作选项", "required": china_required},
        "xiaohongshu_video": {"declaration_switch": "笔记设置-内容类型声明（含 AI 合成内容）", "required": china_required},
        "bilibili": {"declaration_switch": "投稿页创作声明（视频使用人工智能合成技术）", "required": china_required},
        "youtube": {
            "declaration_switch": "YouTube Studio Attributes -> AI use",
            "required": youtube_recommendation == "REVIEW_FOR_DISCLOSURE",
            "human_review_of_exemption": True,
        },
        "tiktok": {"declaration_switch": "AI-generated content creator label", "required": tiktok_required},
    }
    selected = {k: per_platform[k] for k in per_platform if not targets or k in targets}
    return {
        "involves_ai": involves_ai,
        "china_explicit_and_active_declaration_required": china_required,
        "youtube_studio_ai_use": youtube_recommendation,
        "tiktok_ai_label_recommended": tiktok_required,
        "per_platform": selected,
        "checklist": checklist,
        "human_confirmation_required": True,
    }


def _load_valid_object(path: Path) -> bool:
    if not path.is_file():
        return False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(data, dict)


def build_disclosure_manifest(project: Path, *, platforms: List[str] | None = None) -> Dict[str, Any]:
    """Read project-local records and emit a disclosure manifest (read-only)."""
    project = Path(project)
    assets_doc = _read_json(project / "sources" / "assets.json")
    inventory = assets_doc.get("assets") or assets_doc.get("inventory") or []
    items: List[Mapping[str, Any]] = (
        list(inventory.values()) if isinstance(inventory, dict) else list(inventory)
        if isinstance(inventory, list) else []
    )
    ai_asset_ids: List[str] = []
    for item in items:
        if not isinstance(item, Mapping):
            continue
        kind = str(item.get("source_type") or item.get("kind") or item.get("type") or "").lower()
        if item.get("generated") is True or kind in AI_ASSET_KINDS:
            ai_asset_ids.append(str(item.get("id") or item.get("asset_id") or "unknown"))

    narration_doc = _read_json(project / "receipts" / "narration.json")
    provider = str(narration_doc.get("provider") or narration_doc.get("engine") or "").lower()
    has_ai_audio = provider in AI_VOICE_PROVIDERS or provider.startswith("minimax")

    avatar_doc = _read_json(project / "receipts" / "avatar-bookends.json")
    has_digital_human = avatar_doc.get("state") in ("READY", "COMPOSED") or avatar_doc.get("provider") == "minimax-h3"
    has_ai_visual = bool(ai_asset_ids) or has_digital_human

    assets_ok = _load_valid_object(project / "sources" / "assets.json")
    narration_ok = _load_valid_object(project / "receipts" / "narration.json")
    inputs_complete = assets_ok and narration_ok
    decision = classify_disclosure(
        has_ai_visual=has_ai_visual, has_ai_audio=has_ai_audio,
        has_digital_human=has_digital_human, platforms=platforms,
    )
    if not inputs_complete:
        decision["china_explicit_and_active_declaration_required"] = True
        decision["youtube_studio_ai_use"] = "INCOMPLETE_INPUTS_REVIEW_REQUIRED"
        decision["tiktok_ai_label_recommended"] = True
    return {
        "state": "COMPLETE" if inputs_complete else "INCOMPLETE_INPUTS",
        "inputs_complete": inputs_complete,
        "schema": SCHEMA,
        "signals": {
            "has_ai_visual": has_ai_visual,
            "has_ai_audio": has_ai_audio,
            "has_digital_human": has_digital_human,
            "ai_asset_ids": sorted(set(ai_asset_ids)),
            "narration_provider": provider or None,
        },
        **decision,
        "auto_publish": False,
        "production_ready": False,
        "publish_authorized": False,
    }


__all__ = ["SCHEMA", "classify_disclosure", "build_disclosure_manifest"]
