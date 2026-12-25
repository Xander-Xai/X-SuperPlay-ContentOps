"""Unified graphic image generator with 3-tier fallback and experiment ledger.

Priority order (operator-approved 2026-12-23):
  1. ``codex``   — local Codex CLI subscription ``image_generation``
  2. ``minimax`` — MiniMax M Plan ``image-01`` (strictly included-plan BillingGuard)
  3. ``html``    — local Playwright bright Editorial x Swiss deterministic fallback

Asset-kind hybrid rule:
  - ``illustration`` / ``scene`` / ``cover_art`` / ``cover`` walk ``codex -> minimax -> html``
  - ``diagram`` / ``table`` / ``code_card`` default to ``html`` directly so AI
    models never misspell code identifiers or tiny Chinese labels (can still be
    overridden with ``mode="pure-ai"`` or explicit ``provider_order``).

Experiment ledger guard:
  - Strategies marked ``TRIED_REJECTED`` in ``config/platforms/image-strategies.yaml``
    are skipped automatically unless ``allow_rejected=True`` is passed explicitly.
"""

from __future__ import annotations

import hashlib
import html as _html
import json
import os
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import yaml
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

CONFIG_PATH = ROOT / "config" / "platforms" / "image-strategies.yaml"
RECEIPT_SCHEMA = "contentops.graphic-image-receipt/v1"
VISUAL_REVIEW_SCHEMA = "contentops.graphic-image-visual-review/v1"
VALID_STATUSES = ("ADOPTED", "CANDIDATE", "TRIED_PARTIAL", "TRIED_REJECTED", "DEFAULT")


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inline_requirements(platform: str, config: Dict[str, Any] | None = None) -> Dict[str, int]:
    """Return the configured minimum and recommended inline image counts."""
    data = config if isinstance(config, dict) else load_strategy_config()
    row = (data.get("platforms") or {}).get(platform) or {}
    return {
        "minimum": int(row.get("min_inline_images") or 0),
        "recommended": int(row.get("recommended_inline_images") or 0),
    }


def visual_review_state(image_path: Path | str) -> Dict[str, Any] | None:
    """Return a generated-image receipt and digest-bound human visual review."""
    image = Path(image_path).expanduser().resolve()
    sidecar = image.with_suffix(image.suffix + ".receipt.json")
    try:
        receipt = json.loads(sidecar.read_text(encoding="utf-8")) if sidecar.is_file() else None
    except (OSError, ValueError):
        return {"ok": False, "status": "GENERATION_RECEIPT_UNREADABLE", "image": image.name}
    if not image.is_file() and not sidecar.is_file():
        return None
    if not image.is_file() or (sidecar.is_file() and not isinstance(receipt, dict)):
        return {"ok": False, "status": "GENERATION_RECEIPT_INVALID", "image": image.name}
    digest = _sha256(image)
    if receipt is not None and (receipt.get("schema") != RECEIPT_SCHEMA or receipt.get("ok") is not True
            or receipt.get("sha256") != digest):
        return {"ok": False, "status": "GENERATION_RECEIPT_STALE", "image": image.name,
                "sha256": digest}
    review_path = image.with_suffix(image.suffix + f".review-{digest}.json")
    review = None
    if review_path.is_file():
        try:
            review = json.loads(review_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            review = None
    if receipt is None and review is None:
        return None  # An untouched legacy image has no visual review record.
    valid_review = (
        isinstance(review, dict)
        and review.get("schema") == VISUAL_REVIEW_SCHEMA
        and review.get("image_sha256") == digest
        and review.get("status") in {"APPROVED", "CHANGES_REQUESTED"}
        and bool(str(review.get("reviewer") or "").strip())
        and bool(str(review.get("opinion") or "").strip())
        and bool(str(review.get("reviewed_at") or "").strip())
    )
    status = str(review.get("status")) if valid_review else "NOT_REVIEWED"
    return {
        "ok": valid_review and status == "APPROVED",
        "status": status,
        "image": image.name,
        "image_sha256": digest,
        "provider_used": receipt.get("provider_used") if receipt else None,
        "strategy_id": receipt.get("strategy_id") if receipt else None,
        "generation_receipt": sidecar.name if receipt else None,
        "review_receipt": review_path.name if valid_review else None,
        "reviewer": review.get("reviewer") if valid_review else None,
    }


def record_visual_review(
    image_path: Path | str,
    *,
    reviewer: str,
    opinion: str,
    status: str = "APPROVED",
) -> Dict[str, Any]:
    """Write an append-only visual decision bound to generated or imported raster bytes."""
    if status not in {"APPROVED", "CHANGES_REQUESTED"}:
        raise ValueError("visual review status must be APPROVED or CHANGES_REQUESTED")
    if not str(reviewer or "").strip() or not str(opinion or "").strip():
        raise ValueError("visual review requires a named reviewer and written opinion")
    image = Path(image_path).expanduser().resolve()
    if not image.is_file():
        raise ValueError("image file is missing")
    state = visual_review_state(image)
    if state is not None and state.get("status") in {"GENERATION_RECEIPT_UNREADABLE", "GENERATION_RECEIPT_INVALID",
                                "GENERATION_RECEIPT_STALE"}:
        raise ValueError(str(state.get("status")))
    digest = _sha256(image)
    target = image.with_suffix(image.suffix + f".review-{digest}.json")
    payload = {
        "schema": VISUAL_REVIEW_SCHEMA,
        "status": status,
        "image_sha256": digest,
        "reviewer": str(reviewer).strip(),
        "opinion": str(opinion).strip(),
        "reviewed_at": _now(),
    }
    with target.open("x", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    return {**payload, "review_receipt": target.name}


def audit_strategy_ledger(doc_path: Path | str | None = None,
                          config_path: Path | None = None) -> Dict[str, Any]:
    """Check that each configured experiment strategy and state is in the narrative ledger."""
    doc = Path(doc_path) if doc_path else ROOT / "docs" / "IMAGE-STRATEGY-AND-EXPERIMENT-LEDGER.zh-CN.md"
    cfg = load_strategy_config(config_path)
    text = doc.read_text(encoding="utf-8")
    problems: list[str] = []
    for strategy_id, entry in sorted((cfg.get("strategies") or {}).items()):
        lines = [line for line in text.splitlines() if strategy_id in line]
        if not lines:
            problems.append(f"STRATEGY_NOT_DOCUMENTED:{strategy_id}")
            continue
        status = str((entry or {}).get("status") or "")
        if status and not any(status in line for line in lines):
            problems.append(f"STRATEGY_STATUS_DRIFT:{strategy_id}:{status}")
    return {"ok": not problems, "strategies": len(cfg.get("strategies") or {}),
            "document": doc.name, "blockers": problems}


def load_strategy_config(path: Path | None = None) -> Dict[str, Any]:
    cfg_path = Path(path) if path else CONFIG_PATH
    data = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema") != "contentops.image-strategies/v1":
        raise ValueError(f"Invalid image strategies config: {cfg_path}")
    return data


def save_strategy_config(data: Dict[str, Any], path: Path | None = None) -> None:
    cfg_path = Path(path) if path else CONFIG_PATH
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(
        yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )


def record_experiment_outcome(
    strategy_id: str,
    *,
    status: str,
    reason: str,
    config_path: Path | None = None,
) -> Dict[str, Any]:
    """Update a strategy's experiment status in ``image-strategies.yaml``."""
    norm_status = str(status or "").strip().upper()
    if norm_status not in VALID_STATUSES:
        raise ValueError(f"status must be one of {VALID_STATUSES}, got {status!r}")
    if not str(reason or "").strip():
        raise ValueError("reason is required when recording an experiment outcome")
    data = load_strategy_config(config_path)
    strategies = data.setdefault("strategies", {})
    if strategy_id not in strategies:
        raise KeyError(f"Unknown strategy_id: {strategy_id!r}")
    entry = dict(strategies[strategy_id])
    entry["status"] = norm_status
    entry["reason"] = reason.strip()
    entry["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    strategies[strategy_id] = entry
    save_strategy_config(data, config_path)
    return {"strategy_id": strategy_id, **entry}


def target_canvas(platform: str, asset_kind: str, config: Dict[str, Any]) -> Tuple[int, int]:
    plats = config.get("platforms") or {}
    row = plats.get(platform) or plats.get("zhihu") or {}
    key = "cover_size" if asset_kind in ("cover", "cover_art") else "inline_size"
    raw = row.get(key) or [1600, 900]
    return int(raw[0]), int(raw[1])


def _minimax_dimensions(width: int, height: int) -> Tuple[int, int]:
    """Clamp requested canvas to MiniMax image-01 constraints ([512, 2048], mult of 8)."""
    def _snap(val: float) -> int:
        clamped = max(512, min(2048, int(round(val))))
        return max(512, min(2048, (clamped // 8) * 8))

    ratio = width / max(height, 1)
    if width >= height:
        w = _snap(min(width, 1600))
        h = _snap(w / ratio)
    else:
        h = _snap(min(height, 1600))
        w = _snap(h * ratio)
    return w, h


def _resize_cover(src: Path, out_path: Path, width: int, height: int) -> Tuple[int, int]:
    """Center-crop and resize raster output to exact deterministic dimensions."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as img:
        rgb = img.convert("RGB")
        sw, sh = rgb.size
        target_ratio = width / max(height, 1)
        src_ratio = sw / max(sh, 1)
        if src_ratio > target_ratio:
            crop_w = int(round(sh * target_ratio))
            left = max(0, (sw - crop_w) // 2)
            rgb = rgb.crop((left, 0, left + crop_w, sh))
        elif src_ratio < target_ratio:
            crop_h = int(round(sw / target_ratio))
            top = max(0, (sh - crop_h) // 2)
            rgb = rgb.crop((0, top, sw, top + crop_h))
        final = rgb.resize((width, height), Image.Resampling.LANCZOS)
        final.save(out_path, format="PNG")
        return final.size


def _pick_strategy_for_provider(
    provider: str,
    asset_kind: str,
    config: Dict[str, Any],
    *,
    requested_strategy: Optional[str] = None,
    allow_rejected: bool = False,
) -> Tuple[Optional[str], Optional[Dict[str, Any]], Optional[str]]:
    strategies = config.get("strategies") or {}
    if requested_strategy:
        entry = strategies.get(requested_strategy)
        if not isinstance(entry, dict) or entry.get("provider") != provider:
            return None, None, f"STRATEGY_NOT_FOR_PROVIDER:{requested_strategy}:{provider}"
        if entry.get("status") == "TRIED_REJECTED" and not allow_rejected:
            return None, None, f"STRATEGY_REJECTED:{requested_strategy}:{entry.get('reason', '')}"
        return requested_strategy, entry, None

    candidates = [
        (sid, entry)
        for sid, entry in strategies.items()
        if isinstance(entry, dict)
        and entry.get("provider") == provider
        and asset_kind in (entry.get("asset_kinds") or [])
    ]
    if not candidates:
        return provider, {"provider": provider, "skill": "", "status": "DEFAULT"}, None
    non_rejected = [c for c in candidates if c[1].get("status") != "TRIED_REJECTED"]
    if non_rejected:
        # Prefer ADOPTED > DEFAULT > CANDIDATE > TRIED_PARTIAL
        rank = {"ADOPTED": 0, "DEFAULT": 1, "CANDIDATE": 2, "TRIED_PARTIAL": 3}
        non_rejected.sort(key=lambda item: rank.get(str(item[1].get("status")), 9))
        return non_rejected[0][0], non_rejected[0][1], None
    if allow_rejected:
        return candidates[0][0], candidates[0][1], None
    first_id, first_entry = candidates[0]
    return None, None, f"ALL_STRATEGIES_REJECTED:{first_id}:{first_entry.get('reason', '')}"


def resolve_provider_order(
    asset_kind: str,
    config: Dict[str, Any],
    *,
    mode: str = "auto",
    provider_order: Optional[Sequence[str]] = None,
) -> List[str]:
    if provider_order:
        return [str(p).strip().lower() for p in provider_order if str(p).strip()]
    mode_norm = str(mode or "auto").strip().lower()
    if mode_norm == "html":
        return ["html"]
    if mode_norm == "pure-ai":
        return list(config.get("default_provider_order") or ["codex", "minimax", "html"])
    routing = config.get("asset_routing") or {}
    rule = routing.get(asset_kind) or {}
    order = rule.get("order")
    if isinstance(order, list) and order:
        return [str(p).strip().lower() for p in order]
    return list(config.get("default_provider_order") or ["codex", "minimax", "html"])


def _load_skill_hint(skill_id: str, config: Dict[str, Any]) -> str:
    skills = config.get("skills") or {}
    entry = skills.get(skill_id) if skill_id else None
    if not isinstance(entry, dict) or not entry.get("path"):
        return ""
    p = ROOT / str(entry["path"])
    if not p.is_file():
        return ""
    text = p.read_text(encoding="utf-8").strip()
    return text[:600]


#: Debug / internal governance strings that must never be rendered onto
#: reader-facing images (covers, illustrations, diagrams, cards).
FORBIDDEN_IMAGE_TEXT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("safe_zone_debug", re.compile(r"1\s*:\s*1\s*safe", re.IGNORECASE)),
    ("fallback_label", re.compile(r"\bfallback\b", re.IGNORECASE)),
    ("resolution_watermark", re.compile(r"\b\d{3,4}\s*[×x]\s*\d{3,4}\b")),
    ("production_ready", re.compile(r"\bproduction_ready\b", re.IGNORECASE)),
    ("publish_authorized", re.compile(r"\bpublish_authorized\b", re.IGNORECASE)),
    ("contentops_schema", re.compile(r"\bcontentops\.[a-z0-9._-]+", re.IGNORECASE)),
    ("internal_gate_enum", re.compile(r"\b(?:DRAFT_ONLY|MANUAL_ONLY|STATIC_VERIFIED)\b")),
)


def find_forbidden_image_labels(html_doc: str) -> List[str]:
    """Extract visible text from rendered HTML and flag leaked debug/internal text."""
    stripped = re.sub(r"<(style|script)\b[^>]*>.*?</\1>", " ", html_doc or "", flags=re.IGNORECASE | re.DOTALL)
    visible = _html.unescape(re.sub(r"<[^>]+>", " ", stripped))
    hits: List[str] = []
    for label, pattern in FORBIDDEN_IMAGE_TEXT_PATTERNS:
        if pattern.search(visible):
            hits.append(label)
    return hits


def _skill_for_html_asset(asset_kind: str, strategy_skill: str, config: Dict[str, Any]) -> str:
    """Resolve the governing skill card for HTML generation by asset_kind."""
    routing = (config.get("asset_routing") or {}).get(asset_kind) or {}
    routed_skill = str(routing.get("default_skill") or "").strip()
    if routed_skill:
        return routed_skill
    return strategy_skill or "tech-diagram-card"


def _apply_skill_visual_tokens(visual: Dict[str, Any], skill_hint: str) -> Dict[str, Any]:
    """Derive safe bright-editorial palette defaults from a skill card hint.

    Ensures the HTML fallback follows the same skill card rules as AI prompts
    (no dark #0F1117 glow background, consistent Swiss light tokens).
    """
    merged = dict(visual or {})
    hint = skill_hint or ""
    if "#FFFFFF" in hint and not merged.get("background"):
        merged["background"] = "#FFFFFF"
    if "#F8FAFC" in hint and not merged.get("surface"):
        merged["surface"] = "#F8FAFC"
    if "#0F172A" in hint and not merged.get("ink"):
        merged["ink"] = "#0F172A"
    if "#0284C7" in hint and not merged.get("accent"):
        merged["accent"] = "#0284C7"
    if "#0D9488" in hint and not merged.get("accent_secondary"):
        merged["accent_secondary"] = "#0D9488"
    return merged


def _render_editorial_light_html(
    *,
    title: str,
    subtitle: str,
    kicker: str,
    prompt: str,
    width: int,
    height: int,
    visual: Dict[str, Any],
    asset_kind: str,
    skill_hint: str = "",
    skill_id: str = "",
    tags: Sequence[str] = (),
    stack_layers: Sequence[Tuple[str, str, str]] = (),
) -> str:
    tokens = _apply_skill_visual_tokens(visual, skill_hint)
    bg = str(tokens.get("background") or "#FFFFFF")
    surface = str(tokens.get("surface") or "#F8FAFC")
    ink = str(tokens.get("ink") or "#0F172A")
    muted = str(tokens.get("muted") or "#475569")
    accent = str(tokens.get("accent") or "#0284C7")
    accent2 = str(tokens.get("accent_secondary") or "#0D9488")

    esc_title = _html.escape(title or prompt[:42] or "X·超玩")
    esc_sub = _html.escape(subtitle or (prompt if title else ""))
    esc_kicker = _html.escape(kicker or "")
    pill_html = f'<div class="pill">{esc_kicker}</div>' if esc_kicker else '<div></div>'
    effective_skill = skill_id or (
        "editorial-light-cover" if asset_kind in ("cover", "cover_art") else
        "article-illustrator-rules" if asset_kind in ("illustration", "scene") else
        "tech-diagram-card"
    )

    if effective_skill == "editorial-light-cover":
        # Guided by config/graphic/skills/editorial-light-cover.md + tech-diagram-card.md:
        # Seamless bright #FFFFFF canvas, subtle Swiss grid, bold editorial typography,
        # rich architectural stack diagram (not bare empty boxes), >=60px margin,
        # and silent centered 1:1 safe zone for wide 2.35:1 covers.
        wide_cover = width / max(height, 1) >= 2.0
        safe_w = height if wide_cover else width - 140
        pad_v = 56 if wide_cover else 64
        pad_h = 72
        h_size = (46 if len(title) >= 9 else 52) if wide_cover else (62 if len(title) >= 10 else 70)
        diagram_w = 240 if wide_cover else 460
        gap_w = 34 if wide_cover else 56
        layer_pad = "12px 14px" if wide_cover else "20px 24px"
        layer_title_sz = 15 if wide_cover else 22
        layer_sub_sz = 11 if wide_cover else 16
        effective_layers = list(stack_layers) or [
            ("LAYER 03", "编排与策略", "目标 · 分解 · 边界"),
            ("LAYER 02", "组件与治理", "适配 · 校验 · 限流"),
            ("LAYER 01", "底座与运行", "状态 · 证据 · 回执"),
        ]
        layer_classes = ("sl3", "sl2", "sl1")
        layer_parts: List[str] = []
        for idx, (tag, name, desc) in enumerate(effective_layers[:3]):
            if idx:
                layer_parts.append('<div class="conn"></div>')
            layer_parts.append(
                f'<div class="slayer {layer_classes[idx % 3]}">'
                f'<div class="stag">{_html.escape(tag)}</div>'
                f'<div class="sname">{_html.escape(name)}</div>'
                f'<div class="sdesc">{_html.escape(desc)}</div>'
                f'</div>'
            )
        motif_html = f'<div class="stack" aria-hidden="true">{"".join(layer_parts)}</div>'
        tags_html = "".join(
            f'<span class="tag">{_html.escape(t)}</span>'
            for t in (list(tags)[:3] if tags else [])
        )
        tags_block = f'<div class="tags">{tags_html}</div>' if tags_html else ""
        return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"/>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: {width}px; height: {height}px; overflow: hidden;
    background: {bg}; color: {ink};
    font-family: "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", -apple-system, sans-serif;
    position: relative;
  }}
  .grid {{
    position: absolute; inset: 0;
    background-image:
      linear-gradient(to right, #E2E8F0 1px, transparent 1px),
      linear-gradient(to bottom, #E2E8F0 1px, transparent 1px);
    background-size: 56px 56px; opacity: 0.42;
  }}
  .accent-rule {{ position: absolute; left: 0; top: 0; bottom: 0; width: 12px; background: {accent}; }}
  .corner-wash {{
    position: absolute; right: 0; top: 0; width: 42%; height: 100%;
    background: linear-gradient(135deg, rgba(240,249,255,0) 0%, rgba(240,249,255,0.85) 100%);
  }}
  .wrap {{
    position: relative; z-index: 1; width: 100%; height: 100%;
    padding: {pad_v}px {pad_h}px;
    display: flex; justify-content: center;
  }}
  .safe {{
    width: 100%; height: 100%; max-width: {safe_w}px;
    display: flex; flex-direction: column; justify-content: space-between;
  }}
  .topbar {{ display: flex; align-items: center; justify-content: space-between; }}
  .pill {{
    display: inline-flex; align-items: center; gap: 8px;
    background: #F0F9FF; color: {accent}; border: 1.5px solid #BAE6FD;
    padding: 8px 18px; border-radius: 999px; font-size: {16 if wide_cover else 20}px;
    font-weight: 700; letter-spacing: 0.04em;
  }}
  .dot {{ width: 8px; height: 8px; border-radius: 999px; background: {accent}; }}
  .main {{
    display: flex; align-items: center; justify-content: space-between; gap: {gap_w}px;
  }}
  .copy {{ flex: 1; min-width: 0; }}
  .rule {{ width: 56px; height: 5px; background: {accent2}; border-radius: 999px; margin-bottom: 20px; }}
  h1 {{ font-size: {h_size}px; line-height: 1.22; font-weight: 900; color: {ink}; letter-spacing: -0.025em; text-wrap: balance; }}
  .sub {{ margin-top: {16 if wide_cover else 22}px; font-size: {20 if wide_cover else 26}px; line-height: 1.48; color: {muted}; font-weight: 500; }}
  .tags {{ margin-top: {20 if wide_cover else 30}px; display: flex; flex-wrap: wrap; gap: 10px; }}
  .tag {{
    font-size: {13 if wide_cover else 16}px; font-weight: 600; color: #334155;
    background: #F8FAFC; border: 1.5px solid #CBD5E1; border-radius: 8px;
    padding: {5 if wide_cover else 7}px {11 if wide_cover else 14}px;
  }}
  .stack {{
    width: {diagram_w}px; flex-shrink: 0;
    display: flex; flex-direction: column; align-items: stretch;
  }}
  .slayer {{
    background: #FFFFFF; border: 2px solid #CBD5E1; border-radius: 14px;
    padding: {layer_pad}; box-shadow: 0 6px 18px rgba(15, 23, 42, 0.05);
  }}
  .sl3 {{ border-left: 7px solid {ink}; background: #FFFFFF; }}
  .sl2 {{ border-left: 7px solid {accent2}; background: #F0FDFA; }}
  .sl1 {{ border-left: 7px solid {accent}; background: #F0F9FF; }}
  .stag {{ font-size: {10 if wide_cover else 12}px; font-weight: 800; letter-spacing: 0.14em; color: #64748B; }}
  .sname {{ font-size: {layer_title_sz}px; font-weight: 800; color: {ink}; margin-top: 2px; }}
  .sdesc {{ font-size: {layer_sub_sz}px; color: {muted}; margin-top: 3px; }}
  .conn {{ width: 2px; height: {10 if wide_cover else 16}px; background: #94A3B8; align-self: center; }}
  .foot {{
    border-top: 1.5px solid #E2E8F0; padding-top: 14px;
    display: flex; align-items: center; justify-content: space-between;
    font-size: {16 if wide_cover else 19}px; color: #64748B; letter-spacing: 0.03em;
  }}
</style></head>
<body>
  <div class="grid"></div><div class="corner-wash"></div><div class="accent-rule"></div>
  <div class="wrap">
    <div class="safe">
      <div class="topbar">{f'<div class="pill"><span class="dot"></span>{esc_kicker}</div>' if esc_kicker else '<div></div>'}</div>
      <div class="main">
        <div class="copy">
          <div class="rule"></div>
          <h1>{esc_title}</h1>
          {f'<div class="sub">{esc_sub}</div>' if esc_sub else ''}
          {tags_block}
        </div>
        {motif_html}
      </div>
      <div class="foot"><span><strong>X超玩</strong></span></div>
    </div>
  </div>
</body></html>"""

    pad_v = 56 if height >= 850 else 48
    pad_h = 84
    h_size = 64 if height >= 850 else 56
    safe_w = width - 2 * pad_h
    card_border = "#CBD5E1" if effective_skill == "tech-diagram-card" else "#E2E8F0"
    card_bg = surface if effective_skill == "tech-diagram-card" else bg

    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"/>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: {width}px; height: {height}px; overflow: hidden;
    background: {bg}; color: {ink};
    font-family: "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", -apple-system, sans-serif;
    position: relative;
  }}
  .grid {{
    position: absolute; inset: 0;
    background-image:
      linear-gradient(to right, #E2E8F0 1px, transparent 1px),
      linear-gradient(to bottom, #E2E8F0 1px, transparent 1px);
    background-size: 64px 64px; opacity: 0.42;
  }}
  .bar {{ position: absolute; left: 0; top: 0; bottom: 0; width: 12px; background: {accent}; }}
  .wrap {{
    position: relative; z-index: 1; width: 100%; height: 100%;
    padding: {pad_v}px {pad_h}px;
    display: flex; justify-content: center;
  }}
  .safe {{
    width: 100%; height: 100%; max-width: {safe_w}px;
    display: flex; flex-direction: column; justify-content: space-between;
  }}
  .pill {{
    display: inline-flex; align-items: center;
    background: #F0F9FF; color: {accent}; border: 1.5px solid #BAE6FD;
    padding: 8px 18px; border-radius: 999px; font-size: 20px; font-weight: 700;
    letter-spacing: 0.04em; align-self: flex-start;
  }}
  .card {{
    background: {card_bg}; border: 2px solid {card_border}; border-left: 8px solid {accent2};
    border-radius: 16px; padding: 40px 46px; max-width: 100%;
    box-shadow: 0 4px 16px rgba(15, 23, 42, 0.04);
  }}
  h1 {{ font-size: {h_size}px; line-height: 1.24; font-weight: 800; color: {ink}; letter-spacing: -0.01em; }}
  .sub {{ margin-top: 20px; font-size: 26px; line-height: 1.5; color: {muted}; }}
  .foot {{
    border-top: 1.5px solid #E2E8F0; padding-top: 18px;
    display: flex; align-items: center; font-size: 20px; color: #64748B;
  }}
</style></head>
<body>
  <div class="grid"></div><div class="bar"></div>
  <div class="wrap">
    <div class="safe">
      {pill_html}
      <div class="card">
        <h1>{esc_title}</h1>
        {f'<div class="sub">{esc_sub}</div>' if esc_sub else ''}
      </div>
      <div class="foot">
        <span><strong>X·超玩</strong></span>
      </div>
    </div>
  </div>
</body></html>"""


def _run_codex_provider(
    *,
    prompt: str,
    out_path: Path,
    width: int,
    height: int,
    skill_hint: str,
    asset_kind: str,
) -> Dict[str, Any]:
    codex_bin = shutil.which("codex")
    if not codex_bin:
        return {"ok": False, "code": "CODEX_CLI_MISSING", "detail": "codex CLI not found on PATH"}
    from process_utils import hidden_run  # noqa: E402

    script = ROOT / "scripts" / "codex_imagegen.py"
    if not script.is_file():
        return {"ok": False, "code": "CODEX_SCRIPT_MISSING", "detail": str(script)}
    composed_prompt = (
        "Bright, airy, daylight-clean editorial visual on pure #FFFFFF or #F8FAFC background; "
        "restrained cobalt blue (#0284C7) accent; crisp composition; NO dark tech glow, "
        "NO neon cyberpunk particles, NO plastic stock sheen. "
        f"Canvas target: {width}x{height} ({asset_kind}). "
        f"{('Skill guidance: ' + skill_hint + ' ') if skill_hint else ''}"
        f"Brief: {prompt}"
    )
    style = "cover-235" if (asset_kind in ("cover", "cover_art") and width / max(height, 1) > 2.0) else "custom"
    tmp_out = out_path.with_suffix(".codex-tmp.png")
    try:
        proc = hidden_run(
            [sys.executable, str(script), "--prompt", composed_prompt, "--out", str(tmp_out), "--style", style],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240,
        )
        if proc.returncode != 0 or not tmp_out.is_file():
            return {"ok": False, "code": "CODEX_FAILED", "detail": (proc.stdout or proc.stderr or "")[-400:]}
        dims = _resize_cover(tmp_out, out_path, width, height)
        return {"ok": True, "dimensions": list(dims), "billing": "subscription_included"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "code": "CODEX_EXCEPTION", "detail": str(exc)}
    finally:
        if tmp_out.is_file():
            try:
                tmp_out.unlink()
            except OSError:
                pass


def _run_minimax_provider(
    *,
    prompt: str,
    out_path: Path,
    width: int,
    height: int,
    skill_hint: str,
) -> Dict[str, Any]:
    if not (os.environ.get("MINIMAX_SUBSCRIPTION_KEY") or os.environ.get("MINIMAX_API_KEY")):
        return {"ok": False, "code": "MINIMAX_KEY_MISSING", "detail": "MINIMAX_SUBSCRIPTION_KEY / MINIMAX_API_KEY not set"}
    if not shutil.which("mmx"):
        return {"ok": False, "code": "MMX_CLI_MISSING", "detail": "mmx CLI not found on PATH"}
    from process_utils import hidden_run  # noqa: E402

    script = ROOT / "scripts" / "generate_image.py"
    if not script.is_file():
        return {"ok": False, "code": "MINIMAX_SCRIPT_MISSING", "detail": str(script)}
    mw, mh = _minimax_dimensions(width, height)
    tmp_out = out_path.with_suffix(".mmx-tmp.png")
    composed = (
        "Bright clean daylight editorial illustration, white #FFFFFF background, subtle slate/sky accents, "
        "high breathing room, zero dark glow, zero neon particles. "
        f"{('Guidance: ' + skill_hint[:240] + ' ') if skill_hint else ''}{prompt}"
    )
    try:
        proc = hidden_run(
            [sys.executable, str(script), "--prompt", composed, "--width", str(mw), "--height", str(mh), "--out", str(tmp_out)],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
        )
        if proc.returncode != 0 or not tmp_out.is_file():
            return {"ok": False, "code": "MINIMAX_FAILED", "detail": (proc.stdout or proc.stderr or "")[-400:]}
        dims = _resize_cover(tmp_out, out_path, width, height)
        return {"ok": True, "dimensions": list(dims), "billing": "minimax_mplan_included_only"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "code": "MINIMAX_EXCEPTION", "detail": str(exc)}
    finally:
        if tmp_out.is_file():
            try:
                tmp_out.unlink()
            except OSError:
                pass


def _run_html_provider(
    *,
    prompt: str,
    title: str,
    subtitle: str,
    kicker: str,
    out_path: Path,
    width: int,
    height: int,
    asset_kind: str,
    visual: Dict[str, Any],
    skill_hint: str = "",
    skill_id: str = "",
) -> Dict[str, Any]:
    html_doc = _render_editorial_light_html(
        title=title, subtitle=subtitle, kicker=kicker, prompt=prompt,
        width=width, height=height, visual=visual, asset_kind=asset_kind,
        skill_hint=skill_hint, skill_id=skill_id,
    )
    leaked = find_forbidden_image_labels(html_doc)
    if leaked:
        return {
            "ok": False,
            "code": "IMAGE_INTERNAL_TEXT_LEAK",
            "detail": f"Refused to render image with internal/debug text: {', '.join(leaked)}",
        }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        from playwright.sync_api import sync_playwright
        from contentops.graphic.browser_runtime import launch_chromium

        with sync_playwright() as pw:
            browser = launch_chromium(pw, headless=True)
            try:
                page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
                page.set_content(html_doc, wait_until="load")
                page.screenshot(path=str(out_path))
            finally:
                browser.close()
        with Image.open(out_path) as im:
            dims = list(im.size)
        return {"ok": True, "dimensions": dims, "billing": "local_zero_cost"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "code": "HTML_RENDER_FAILED", "detail": str(exc)}


def provider_health() -> Dict[str, Any]:
    """Read-only availability probe for all three image tiers (no billing call)."""
    from contentops.graphic.browser_runtime import resolve_chromium_executable

    codex_bin = shutil.which("codex")
    mmx_bin = shutil.which("mmx")
    has_mm_key = bool(os.environ.get("MINIMAX_SUBSCRIPTION_KEY") or os.environ.get("MINIMAX_API_KEY"))
    chrome = resolve_chromium_executable()
    return {
        "codex": {"available": bool(codex_bin), "binary": codex_bin},
        "minimax": {"available": bool(mmx_bin and has_mm_key), "binary": mmx_bin, "key_present": has_mm_key},
        "html": {"available": bool(chrome), "chromium": chrome},
    }


def generate_graphic_image(
    *,
    platform: str,
    asset_kind: str,
    prompt: str,
    out_path: Path | str,
    title: str = "",
    subtitle: str = "",
    kicker: str = "",
    mode: str = "auto",
    provider_order: Optional[Sequence[str]] = None,
    strategy_id: Optional[str] = None,
    allow_rejected: bool = False,
    config_path: Optional[Path] = None,
    runners: Optional[Dict[str, Callable[..., Dict[str, Any]]]] = None,
    write_receipt: bool = True,
) -> Dict[str, Any]:
    """Generate one graphic asset following the ordered fallback chain."""
    config = load_strategy_config(config_path)
    out = Path(out_path).expanduser().resolve()
    width, height = target_canvas(platform, asset_kind, config)
    order = resolve_provider_order(asset_kind, config, mode=mode, provider_order=provider_order)
    visual = config.get("visual_defaults") or {}

    attempts: List[Dict[str, Any]] = []
    chosen: Optional[Dict[str, Any]] = None
    for provider in order:
        sid, entry, skip_reason = _pick_strategy_for_provider(
            provider, asset_kind, config,
            requested_strategy=strategy_id if (strategy_id and (config.get("strategies") or {}).get(strategy_id, {}).get("provider") == provider) else None,
            allow_rejected=allow_rejected,
        )
        if skip_reason:
            attempts.append({"provider": provider, "skipped": True, "code": skip_reason.split(":", 1)[0], "detail": skip_reason})
            continue
        skill_id = str((entry or {}).get("skill") or "")
        if provider == "html":
            skill_id = _skill_for_html_asset(asset_kind, skill_id, config)
        skill_hint = _load_skill_hint(skill_id, config)

        if runners and provider in runners:
            res = runners[provider](
                prompt=prompt, title=title, subtitle=subtitle, kicker=kicker,
                out_path=out, width=width, height=height, asset_kind=asset_kind,
                skill_hint=skill_hint, visual=visual,
            )
        elif provider == "codex":
            res = _run_codex_provider(
                prompt=prompt, out_path=out, width=width, height=height,
                skill_hint=skill_hint, asset_kind=asset_kind,
            )
        elif provider == "minimax":
            res = _run_minimax_provider(
                prompt=prompt, out_path=out, width=width, height=height,
                skill_hint=skill_hint,
            )
        elif provider == "html":
            res = _run_html_provider(
                prompt=prompt, title=title, subtitle=subtitle, kicker=kicker,
                out_path=out, width=width, height=height, asset_kind=asset_kind,
                visual=visual, skill_hint=skill_hint, skill_id=skill_id,
            )
        else:
            res = {"ok": False, "code": "UNKNOWN_PROVIDER", "detail": provider}

        attempt_rec = {
            "provider": provider,
            "strategy_id": sid,
            "skill_id": skill_id or None,
            "ok": bool(res.get("ok")),
            "code": res.get("code"),
            "detail": res.get("detail"),
        }
        attempts.append(attempt_rec)
        if res.get("ok"):
            chosen = {
                "provider": provider,
                "strategy_id": sid,
                "skill_id": skill_id or None,
                "dimensions": res.get("dimensions") or [width, height],
                "billing": res.get("billing"),
            }
            break

    ok = chosen is not None and out.is_file()
    receipt: Dict[str, Any] = {
        "schema": RECEIPT_SCHEMA,
        "generated_at": _now(),
        "ok": ok,
        "platform": platform,
        "asset_kind": asset_kind,
        "mode": mode,
        "requested_order": order,
        "provider_used": chosen["provider"] if chosen else None,
        "strategy_id": chosen["strategy_id"] if chosen else None,
        "skill_id": chosen["skill_id"] if chosen else None,
        "billing": chosen["billing"] if chosen else None,
        "fallback_triggered": bool(chosen and chosen["provider"] != order[0]),
        "attempts": attempts,
        "out": str(out.name),
        "dimensions": chosen["dimensions"] if chosen else None,
        "sha256": _sha256(out) if (ok and out.is_file()) else None,
        "production_ready": False,
        "note": "Generated images always await human visual review.",
    }
    if write_receipt:
        sidecar = out.with_suffix(out.suffix + ".receipt.json")
        sidecar.parent.mkdir(parents=True, exist_ok=True)
        sidecar.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return receipt


_DIAGRAM_HINT_WORDS = (
    "架构", "流程", "对比", "选型", "矩阵", "表", "代码", "状态图",
    "diagram", "flow", "arch", "matrix", "table", "chart", "code", "state",
)


def _infer_inline_kind(alt: str, ref: str) -> str:
    hay = f"{alt} {ref}".lower()
    if any(tok in hay for tok in _DIAGRAM_HINT_WORDS):
        return "diagram"
    return "illustration"


def ensure_cover(
    platform: str,
    *,
    project_dir: Path | str,
    brief: Dict[str, Any],
    cover_path: Path | str,
    regen: bool = False,
    mode: str = "auto",
    asset_kind: str = "cover",
    config_path: Optional[Path] = None,
    runners: Optional[Dict[str, Callable[..., Dict[str, Any]]]] = None,
    write_receipt: bool = True,
) -> Optional[Dict[str, Any]]:
    """Ensure a platform cover exists via the single unified fallback pipeline.

    Returns the generation receipt dict when a cover was generated, or ``None``
    when the existing file was kept (``not regen and cover.is_file()``).
    """
    target = Path(cover_path).expanduser().resolve()
    if not regen and target.is_file():
        return None
    title = str(brief.get("cover_title") or brief.get("title") or "").strip()
    subtitle = str(brief.get("cover_subtitle") or brief.get("digest") or "").strip()
    kicker = str(brief.get("cover_kicker") or brief.get("pillar") or f"{platform.upper()}").strip()
    prompt = str(brief.get("cover_prompt") or brief.get("image_brief") or title or subtitle or platform).strip()
    return generate_graphic_image(
        platform=platform,
        asset_kind=asset_kind,
        prompt=prompt,
        title=title,
        subtitle=subtitle,
        kicker=kicker,
        out_path=target,
        mode=mode,
        config_path=config_path,
        runners=runners,
        write_receipt=write_receipt,
    )


def ensure_inline_images(
    platform: str,
    *,
    project_dir: Path | str,
    brief: Dict[str, Any],
    md_text: str,
    regen: bool = False,
    mode: str = "auto",
    config_path: Optional[Path] = None,
    runners: Optional[Dict[str, Callable[..., Dict[str, Any]]]] = None,
    write_receipt: bool = True,
) -> List[Dict[str, Any]]:
    """Ensure local Markdown inline images exist via the unified fallback pipeline."""
    from contentops.graphic_article_images import markdown_image_items

    project = Path(project_dir).resolve()
    receipts: List[Dict[str, Any]] = []
    seen: set[Path] = set()
    from contentops.graphic.visual_evidence import required
    protected = {str(row.get("path")) for row in brief.get("images") or []
                 if isinstance(row, dict) and row.get("role") in {"evidence", "data"}}
    for alt, ref in markdown_image_items(md_text or ""):
        alt, ref = alt.strip(), ref.strip()
        if required(brief) and ref in protected:
            # Real proof or deterministic figures need their existing source
            # pipeline. Never synthesize substitute evidence from ALT alone.
            continue
        if not ref or ref.startswith(("http://", "https://", "data:")):
            continue
        target = (Path(ref) if Path(ref).is_absolute() else (project / ref)).resolve()
        if target in seen or not (project == target or project in target.parents):
            continue
        seen.add(target)
        if not regen and target.is_file():
            continue
        kind = _infer_inline_kind(alt, ref)
        rec = generate_graphic_image(
            platform=platform,
            asset_kind=kind,
            prompt=alt or str(brief.get("title") or platform),
            title=alt or str(brief.get("title") or ""),
            subtitle=str(brief.get("digest") or "")[:90],
            kicker=f"{platform.upper()} · {kind.upper()}",
            out_path=target,
            mode=mode,
            config_path=config_path,
            runners=runners,
            write_receipt=write_receipt,
        )
        receipts.append(rec)
    return receipts

