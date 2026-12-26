"""Unified graphic image generator with 3-tier fallback and experiment ledger.

Priority order (operator-approved 2026-12-23):
  1. ``codex``   — local Codex CLI subscription ``image_generation``
  2. ``minimax`` — MiniMax M Plan ``image-01`` (strictly included-plan BillingGuard)
  3. ``html``    — local Playwright bright Editorial x Swiss deterministic fallback

Asset-kind chain rule (operator instruction 2026-12-26):
  - Every kind walks ``codex -> minimax -> html``; nothing is html-direct.
  - Each kind has one skill card that supplies the AI prompt template (codex /
    minimax) and the layout + rule check (html).
  - ``cover`` / ``diagram`` / ``table`` / ``code_card``: AI draws a text-free
    base, then exact Chinese text is overlaid via HTML (left block for cover,
    centred Swiss card for diagram kinds). ``illustration`` / ``scene`` are
    pure visuals and need no overlay.
  - ``cover_art`` stays text-free by definition (no overlay).

Chain enforcement:
  - AI-first asset kinds cannot be shortcut to HTML: ``mode="html"`` and
    ``provider_order`` overrides are ignored for them, and their receipts record
    the full ``requested_order``. ``visual_review_state`` /
    ``chain_policy_state`` flag any receipt whose ``requested_order`` differs
    from the configured chain as ``PROVIDER_CHAIN_BYPASSED`` so delivery gates
    refuse it.

Experiment ledger guard:
  - Strategies marked ``TRIED_REJECTED`` in ``config/platforms/image-strategies.yaml``
    are skipped automatically unless ``allow_rejected=True`` is passed explicitly.
"""

from __future__ import annotations

import copy
import hashlib
import html as _html
import json
import os
import re
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import yaml

# PIL is only needed when an image is actually resized/opened. Importing it at
# module load cost ~45 ms in every graphic CLI and test process that merely
# reads review state or builds a plan, so the three use sites import it locally.

# PyYAML's libyaml binding parses ~8x faster than the pure-Python loader; the
# pure-Python loader stays as the fallback for builds without libyaml.
_YAML_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)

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
    if not sidecar.is_file():
        return None
    try:
        receipt = json.loads(sidecar.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"ok": False, "status": "GENERATION_RECEIPT_UNREADABLE", "image": image.name}
    if not image.is_file() or not isinstance(receipt, dict):
        return {"ok": False, "status": "GENERATION_RECEIPT_INVALID", "image": image.name}
    digest = _sha256(image)
    if (receipt.get("schema") != RECEIPT_SCHEMA or receipt.get("ok") is not True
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
    policy = chain_policy_state(receipt)
    approved = valid_review and status == "APPROVED"
    if approved and not policy.get("ok"):
        status = str(policy.get("status") or "PROVIDER_CHAIN_BYPASSED")
    return {
        "ok": approved and bool(policy.get("ok")),
        "status": status,
        "image": image.name,
        "image_sha256": digest,
        "provider_used": receipt.get("provider_used"),
        "strategy_id": receipt.get("strategy_id"),
        "generation_receipt": sidecar.name,
        "review_receipt": review_path.name if valid_review else None,
        "reviewer": review.get("reviewer") if valid_review else None,
        "chain_policy": policy,
    }


def record_visual_review(
    image_path: Path | str,
    *,
    reviewer: str,
    opinion: str,
    status: str = "APPROVED",
) -> Dict[str, Any]:
    """Write an append-only visual decision bound to one generated image digest."""
    if status not in {"APPROVED", "CHANGES_REQUESTED"}:
        raise ValueError("visual review status must be APPROVED or CHANGES_REQUESTED")
    if not str(reviewer or "").strip() or not str(opinion or "").strip():
        raise ValueError("visual review requires a named reviewer and written opinion")
    image = Path(image_path).expanduser().resolve()
    if not image.is_file():
        raise ValueError("image file is missing")
    state = visual_review_state(image)
    if state is None:
        raise ValueError("image has no current image_router generation receipt")
    if state.get("status") in {"GENERATION_RECEIPT_UNREADABLE", "GENERATION_RECEIPT_INVALID",
                                "GENERATION_RECEIPT_STALE", "PROVIDER_CHAIN_BYPASSED",
                                "PROVIDER_CHAIN_UNVERIFIABLE"}:
        raise ValueError(str(state.get("status")))
    digest = str(state.get("image_sha256") or "") or _sha256(image)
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
    doc_lines = doc.read_text(encoding="utf-8").splitlines()
    problems: list[str] = []
    for strategy_id, entry in sorted((cfg.get("strategies") or {}).items()):
        lines = [line for line in doc_lines if strategy_id in line]
        if not lines:
            problems.append(f"STRATEGY_NOT_DOCUMENTED:{strategy_id}")
            continue
        status = str((entry or {}).get("status") or "")
        if status and not any(status in line for line in lines):
            problems.append(f"STRATEGY_STATUS_DRIFT:{strategy_id}:{status}")
    return {"ok": not problems, "strategies": len(cfg.get("strategies") or {}),
            "document": doc.name, "blockers": problems}


# Parsed strategy config keyed by resolved path: (mtime_ns, size) -> document.
# graphic_daily.plan asks for this config once per target and once per reviewed
# image (32+ times in one 7-platform dry run); each uncached call reparsed the
# whole YAML. The file stamp invalidates the entry when the config changes.
_STRATEGY_CONFIG_CACHE: Dict[str, Tuple[Tuple[int, int], Dict[str, Any]]] = {}


def _strategy_config_stamp(cfg_path: Path) -> Tuple[int, int]:
    stat = cfg_path.stat()
    return stat.st_mtime_ns, stat.st_size


def load_strategy_config(path: Path | None = None) -> Dict[str, Any]:
    cfg_path = (Path(path) if path else CONFIG_PATH).resolve()
    key = str(cfg_path)
    stamp = _strategy_config_stamp(cfg_path)
    cached = _STRATEGY_CONFIG_CACHE.get(key)
    if cached is None or cached[0] != stamp:
        data = yaml.load(cfg_path.read_text(encoding="utf-8"), Loader=_YAML_LOADER)
        if not isinstance(data, dict) or data.get("schema") != "contentops.image-strategies/v1":
            raise ValueError(f"Invalid image strategies config: {cfg_path}")
        _STRATEGY_CONFIG_CACHE[key] = (stamp, data)
    else:
        data = cached[1]
    # Callers mutate the document they read (record_experiment_outcome); hand
    # each of them its own copy so the cached template stays pristine.
    return copy.deepcopy(data)


def save_strategy_config(data: Dict[str, Any], path: Path | None = None) -> None:
    cfg_path = Path(path) if path else CONFIG_PATH
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(
        yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    # The file stamp normally invalidates the cache, but a same-tick rewrite
    # of identical size can keep it; drop the entry explicitly after a write.
    _STRATEGY_CONFIG_CACHE.pop(str(cfg_path.resolve()), None)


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
    from PIL import Image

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


AI_FIRST_PROVIDERS = ("codex", "minimax")


def expected_provider_order(asset_kind: str, config: Dict[str, Any]) -> List[str]:
    """Return the operator-configured provider order for an asset kind.

    This is the baseline the routing policy is enforced against: ``cover`` /
    ``cover_art`` / ``illustration`` / ``scene`` walk ``codex -> minimax -> html``;
    ``diagram`` / ``table`` / ``code_card`` use ``html`` directly.
    """
    routing = config.get("asset_routing") or {}
    rule = routing.get(asset_kind) or {}
    order = rule.get("order")
    if isinstance(order, list) and order:
        return [str(p).strip().lower() for p in order if str(p).strip()]
    return [str(p).strip().lower() for p in (config.get("default_provider_order") or ["codex", "minimax", "html"])
            if str(p).strip()]


def is_ai_first_order(order: Sequence[str]) -> bool:
    return any(str(p).strip().lower() in AI_FIRST_PROVIDERS for p in order)


def resolve_provider_order(
    asset_kind: str,
    config: Dict[str, Any],
    *,
    mode: str = "auto",
    provider_order: Optional[Sequence[str]] = None,
) -> List[str]:
    expected = expected_provider_order(asset_kind, config)
    if is_ai_first_order(expected):
        # Operator-mandated chain is not bypassable: --mode html / --order cannot
        # skip the AI tiers. HTML is still reached automatically when the earlier
        # tiers fail or are skipped.
        return expected
    if provider_order:
        return [str(p).strip().lower() for p in provider_order if str(p).strip()]
    mode_norm = str(mode or "auto").strip().lower()
    if mode_norm == "html":
        return ["html"]
    if mode_norm == "pure-ai":
        return [str(p).strip().lower() for p in (config.get("default_provider_order") or ["codex", "minimax", "html"])]
    return expected


def chain_policy_state(receipt: Dict[str, Any], config: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """Check a generation receipt against the configured provider chain.

    AI-first asset kinds must show the exact configured order in
    ``requested_order``; anything shorter (e.g. ``["html"]``) is a bypass.
    HTML-first kinds (diagrams/tables/code cards) pass as NOT_REQUIRED.
    """
    cfg = config if isinstance(config, dict) else load_strategy_config()
    expected = expected_provider_order(str(receipt.get("asset_kind") or ""), cfg)
    if not is_ai_first_order(expected):
        return {"ok": True, "status": "NOT_REQUIRED", "expected_order": expected}
    raw = receipt.get("requested_order")
    requested = [str(p).strip().lower() for p in raw if str(p).strip()] if isinstance(raw, list) else []
    if not requested:
        return {"ok": False, "status": "PROVIDER_CHAIN_UNVERIFIABLE",
                "expected_order": expected, "requested_order": None}
    if requested != expected:
        return {"ok": False, "status": "PROVIDER_CHAIN_BYPASSED",
                "expected_order": expected, "requested_order": requested}
    return {"ok": True, "status": "SATISFIED", "expected_order": expected, "requested_order": requested}


def _load_skill_hint(skill_id: str, config: Dict[str, Any]) -> str:
    skills = config.get("skills") or {}
    entry = skills.get(skill_id) if skill_id else None
    if not isinstance(entry, dict) or not entry.get("path"):
        return ""
    p = ROOT / str(entry["path"])
    if not p.is_file():
        return ""
    text = p.read_text(encoding="utf-8").strip()
    # Full skill card: truncating at 600 chars cut off the cover card's
    # "AI 无字底图 Prompt 模板" section (starts ~char 630), so the model never
    # saw the skill's generation instructions.
    return text[:8000]


def _skill_rel_path(skill_id: str, config: Dict[str, Any]) -> Optional[str]:
    entry = (config.get("skills") or {}).get(skill_id) if skill_id else None
    return str(entry.get("path")) if isinstance(entry, dict) and entry.get("path") else None


def _skill_sha256(skill_id: str, config: Dict[str, Any]) -> Optional[str]:
    rel = _skill_rel_path(skill_id, config)
    if not rel:
        return None
    p = ROOT / rel
    if not p.is_file():
        return None
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _skill_references(skill_id: str, config: Dict[str, Any]) -> Dict[str, Any]:
    """Load the vendored upstream reference files and compiled directives for a skill.

    The references are real files committed under ``config/graphic/skills/references``
    (see ``manifest.json`` for upstream repo, commit and licence). Every generation
    loads them, records their sha256 in the receipt, and injects the compiled
    directive block into the provider prompt.
    """
    entry = (config.get("skills") or {}).get(skill_id) if skill_id else None
    if not isinstance(entry, dict):
        return {"files": [], "rules_file": None, "rules_sha256": None, "directives": ""}
    root_rel = str(entry.get("reference_root") or "config/graphic/skills/references")
    root = ROOT / root_rel
    files = []
    for rel in entry.get("references") or []:
        p = root / str(rel)
        if p.is_file():
            data = p.read_bytes()
            files.append({
                "path": f"{root_rel}/{rel}",
                "sha256": hashlib.sha256(data).hexdigest(),
                "bytes": len(data),
            })
    rules_rel = entry.get("rules_file")
    directives = ""
    rules_sha = None
    if rules_rel:
        rp = ROOT / str(rules_rel)
        if rp.is_file():
            data = rp.read_bytes()
            directives = data.decode("utf-8").strip()
            rules_sha = hashlib.sha256(data).hexdigest()
    return {
        "files": files,
        "rules_file": str(rules_rel) if rules_rel else None,
        "rules_sha256": rules_sha,
        "directives": directives,
    }


def _compose_skill_prompt(*, template: str, prompt: str, directives: str = "",
                          extra: str = "", limit: Optional[int] = None,
                          style_text: str = "", layout_text: str = "") -> str:
    """Fill the skill template, style/layout slots, and reference directives."""
    base = _apply_skill_template(template, prompt).strip() if template else prompt.strip()
    if base:
        if "{{STYLE}}" in base:
            base = base.replace("{{STYLE}}", style_text or "").replace("  ", " ").strip()
        elif style_text:
            base = f"{base} {style_text}".strip()
        if "{{LAYOUT}}" in base:
            base = base.replace("{{LAYOUT}}", layout_text or "").replace("  ", " ").strip()
        elif layout_text:
            base = f"{base} {layout_text}".strip()
    parts = [base]
    if directives:
        parts.append(directives.strip())
    if extra:
        parts.append(extra.strip())
    text = " ".join(p for p in parts if p)
    if limit and len(text) > limit:
        # Drop the directive block first; the template itself is the skill contract.
        text = " ".join(p for p in (base, extra.strip()) if p)
    if limit and len(text) > limit:
        text = text[: limit - 1].rstrip()
    return text


def _render_rule_check(page: Any) -> List[str]:
    """DOM-measure the rendered canvas against the skill's layout rules."""
    try:
        issues = page.evaluate(
            """() => {
              const W = window.innerWidth, H = window.innerHeight;
              const doc = document.documentElement;
              const issues = [];
              if (doc.scrollWidth > W + 1 || doc.scrollHeight > H + 1) {
                issues.push('overflow:' + doc.scrollWidth + 'x' + doc.scrollHeight);
              }
              const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
              let n;
              while ((n = walker.nextNode())) {
                const t = (n.textContent || '').trim();
                if (!t) continue;
                const el = n.parentElement;
                if (!el) continue;
                const cs = getComputedStyle(el);
                if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity || '1') === 0) continue;
                const r = el.getBoundingClientRect();
                if (r.width === 0 || r.height === 0) continue;
                if (r.left < -1 || r.top < -1 || r.right > W + 1 || r.bottom > H + 1) {
                  issues.push('text-out-of-canvas:' + t.slice(0, 18));
                }
                const fs = parseFloat(cs.fontSize || '0');
                if (fs > 0 && fs < 10) issues.push('font-too-small:' + t.slice(0, 18) + ':' + fs);
              }
              return issues.slice(0, 8);
            }"""
        )
        return [str(x) for x in (issues or [])]
    except Exception as exc:  # noqa: BLE001
        return [f"rule-check-failed:{type(exc).__name__}"]


def _skill_prompt_template(skill_id: str, config: Dict[str, Any]) -> str:
    """Extract the fenced prompt template from a skill card, if it has one.

    The cover card defines the AI base-art prompt (text-free, negative space on
    the left for the headline overlay). Using that template verbatim is what
    makes the skill actually govern the image model call.
    """
    skills = config.get("skills") or {}
    entry = skills.get(skill_id) if skill_id else None
    if not isinstance(entry, dict) or not entry.get("path"):
        return ""
    p = ROOT / str(entry["path"])
    if not p.is_file():
        return ""
    text = p.read_text(encoding="utf-8")
    match = re.search(r"```[A-Za-z]*\s*\n(.*?)```", text, re.DOTALL)
    return match.group(1).strip() if match else ""


def _apply_skill_template(template: str, prompt: str) -> str:
    """Fill the skill template's placeholder(s) with the concrete brief prompt."""
    filled = re.sub(r"<[^<>\n]*>", prompt, template)
    if filled == template and prompt not in filled:
        filled = f"{template}\nTopic: {prompt}"
    return filled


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
            sdesc_html = f'<div class="sdesc">{_html.escape(desc)}</div>' if desc else ""
            layer_parts.append(
                f'<div class="slayer {layer_classes[idx % 3]}">'
                f'<div class="stag">{_html.escape(tag)}</div>'
                f'<div class="sname">{_html.escape(name)}</div>'
                f'{sdesc_html}'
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
    skill_prompt: str = "",
    reference_directives: str = "",
    style_text: str = "",
    layout_text: str = "",
) -> Dict[str, Any]:
    codex_bin = shutil.which("codex")
    if not codex_bin:
        return {"ok": False, "code": "CODEX_CLI_MISSING", "detail": "codex CLI not found on PATH"}
    from process_utils import hidden_run  # noqa: E402

    script = ROOT / "scripts" / "codex_imagegen.py"
    if not script.is_file():
        return {"ok": False, "code": "CODEX_SCRIPT_MISSING", "detail": str(script)}
    overlay_guidance = ""
    if asset_kind in ("cover", "cover_art"):
        overlay_guidance = (
            "Leave generous clean negative space on the LEFT third for a Chinese headline "
            "overlay (the title is added afterwards by an exact-text renderer). "
            "Do NOT render any text, letters, numbers, logos or captions in the artwork. "
        )
    if skill_prompt:
        # The skill template already carries the no-text / negative-space rules;
        # keep the extra guidance only if the template lacks it, so the reference
        # directives always fit inside the prompt budget.
        _tpl_low = skill_prompt.lower()
        _overlay = "" if ("no text" in _tpl_low and "negative space" in _tpl_low) else overlay_guidance
        composed_prompt = _compose_skill_prompt(
            template=skill_prompt,
            prompt=prompt,
            directives=reference_directives,
            extra=f"{_overlay}Canvas target: {width}x{height} ({asset_kind}).",
            style_text=style_text,
            layout_text=layout_text,
        )
    else:
        composed_prompt = (
            "Bright, airy, daylight-clean editorial visual on pure #FFFFFF or #F8FAFC background; "
            "restrained cobalt blue (#0284C7) accent; crisp composition; NO dark tech glow, "
            "NO neon cyberpunk particles, NO plastic stock sheen. "
            f"{overlay_guidance}"
            f"Canvas target: {width}x{height} ({asset_kind}). "
            f"{('Skill guidance: ' + skill_hint + ' ') if skill_hint else ''}"
            f"{style_text} {layout_text} "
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
        return {"ok": True, "dimensions": list(dims), "billing": "subscription_included",
                "prompt_used": composed_prompt,
                "reference_directives_applied": bool(reference_directives)
                and reference_directives[:40] in composed_prompt}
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
    asset_kind: str = "cover",
    skill_prompt: str = "",
    reference_directives: str = "",
    style_text: str = "",
    layout_text: str = "",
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
    overlay_guidance = ""
    if asset_kind in ("cover", "cover_art"):
        overlay_guidance = (
            "Leave generous clean negative space on the LEFT third for a Chinese headline overlay; "
            "do NOT render any text, letters, numbers, logos or captions in the artwork. "
        )
    if skill_prompt:
        _tpl_low = skill_prompt.lower()
        _overlay = "" if ("no text" in _tpl_low and "negative space" in _tpl_low) else overlay_guidance
        composed = _compose_skill_prompt(
            template=skill_prompt,
            prompt=prompt,
            directives=reference_directives,
            extra=_overlay,
            limit=1450,
            style_text=style_text,
            layout_text=layout_text,
        )
    else:
        composed = (
            "Bright clean daylight editorial illustration, white #FFFFFF background, subtle slate/sky accents, "
            "high breathing room, zero dark glow, zero neon particles. "
            f"{overlay_guidance}"
            f"{('Guidance: ' + skill_hint + ' ') if skill_hint else ''}"
            f"{style_text} {layout_text} {prompt}"
        )
    # generate_image.py owns a --out-dir contract (never --out; argparse would
    # abbreviate it onto --out-dir and turn the file path into a directory).
    tmp_dir = Path(tempfile.mkdtemp(prefix=".mmx-tmp-", dir=str(out_path.parent)))
    try:
        proc = hidden_run(
            [sys.executable, str(script), "--prompt", composed, "--width", str(mw),
             "--height", str(mh), "--out-dir", str(tmp_dir)],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
        )
        if proc.returncode != 0:
            return {"ok": False, "code": "MINIMAX_FAILED", "detail": (proc.stdout or proc.stderr or "")[-400:]}
        src: Path | None = None
        try:
            payload = json.loads((proc.stdout or "").strip().splitlines()[-1] if (proc.stdout or "").strip() else "{}")
        except ValueError:
            payload = {}
        if isinstance(payload, dict) and payload.get("canonical_path"):
            candidate = Path(str(payload["canonical_path"]))
            if candidate.is_file():
                src = candidate
        if src is None:
            for pattern in ("image-*.png", "image-*.jpg", "image-*.jpeg", "image-*.webp"):
                matches = sorted(tmp_dir.glob(pattern))
                if matches:
                    src = matches[0]
                    break
        if src is None:
            return {"ok": False, "code": "MINIMAX_FAILED", "detail": (proc.stdout or proc.stderr or "")[-400:]}
        dims = _resize_cover(src, out_path, width, height)
        return {"ok": True, "dimensions": list(dims), "billing": "minimax_mplan_included_only",
                "prompt_used": composed,
                "reference_directives_applied": bool(reference_directives)
                and reference_directives[:40] in composed}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "code": "MINIMAX_EXCEPTION", "detail": str(exc)}
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


class HtmlRenderSession:
    """Scoped headless Chromium session reused across multi-image HTML renders.

    Lazily boots a single headless Chromium browser on the first HTML render,
    opens and closes an isolated fresh page for each image, and tears down the
    browser on context exit. If no HTML render occurs inside the context,
    Chromium is never launched.
    """

    def __init__(self) -> None:
        self._pw_cm: Any = None
        self._pw: Any = None
        self._browser: Any = None

    def __enter__(self) -> "HtmlRenderSession":
        return self

    def _ensure_browser(self) -> Any:
        if self._browser is None:
            from playwright.sync_api import sync_playwright
            from contentops.graphic.browser_runtime import launch_chromium

            pw_cm = sync_playwright()
            pw = pw_cm.__enter__()
            try:
                browser = launch_chromium(pw, headless=True)
            except Exception:
                try:
                    pw_cm.__exit__(None, None, None)
                except Exception:  # noqa: BLE001
                    pass
                raise
            self._pw_cm = pw_cm
            self._pw = pw
            self._browser = browser
        return self._browser

    def render_html_to_file(
        self,
        *,
        html_doc: str,
        out_path: Path,
        width: int,
        height: int,
        rule_violation_code: str = "HTML_SKILL_RULE_VIOLATION",
    ) -> Dict[str, Any]:
        browser = self._ensure_browser()
        page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
        try:
            page.set_content(html_doc, wait_until="load")
            issues = _render_rule_check(page)
            if issues:
                return {"ok": False, "code": rule_violation_code, "detail": "; ".join(issues)}
            page.screenshot(path=str(out_path))
        finally:
            page.close()
        from PIL import Image

        with Image.open(out_path) as im:
            dims = list(im.size)
        return {"ok": True, "dimensions": dims, "rule_check": "PASSED"}

    def close(self) -> None:
        browser, self._browser = self._browser, None
        pw_cm, self._pw_cm = self._pw_cm, None
        self._pw = None
        try:
            if browser is not None:
                browser.close()
        finally:
            if pw_cm is not None:
                pw_cm.__exit__(None, None, None)

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()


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
    tags: Sequence[str] = (),
    stack_layers: Sequence[Tuple[str, str, str]] = (),
    html_session: Optional[HtmlRenderSession] = None,
) -> Dict[str, Any]:
    html_doc = _render_editorial_light_html(
        title=title, subtitle=subtitle, kicker=kicker, prompt=prompt,
        width=width, height=height, visual=visual, asset_kind=asset_kind,
        skill_hint=skill_hint, skill_id=skill_id, tags=tags, stack_layers=stack_layers,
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
        if html_session is not None:
            rendered = html_session.render_html_to_file(
                html_doc=html_doc, out_path=out_path, width=width, height=height,
                rule_violation_code="HTML_SKILL_RULE_VIOLATION",
            )
        else:
            with HtmlRenderSession() as single_session:
                rendered = single_session.render_html_to_file(
                    html_doc=html_doc, out_path=out_path, width=width, height=height,
                    rule_violation_code="HTML_SKILL_RULE_VIOLATION",
                )
        if not rendered.get("ok"):
            return rendered
        return {"ok": True, "dimensions": rendered["dimensions"], "billing": "local_zero_cost",
                "rule_check": rendered.get("rule_check", "PASSED")}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "code": "HTML_RENDER_FAILED", "detail": str(exc)}


def _render_cover_overlay_html(
    *,
    image_data_uri: str,
    title: str,
    subtitle: str,
    kicker: str,
    width: int,
    height: int,
    visual: Dict[str, Any],
    skill_hint: str = "",
    asset_kind: str = "cover",
) -> str:
    """Exact-text layer over an AI-generated, text-free base image.

    cover: left-aligned editorial headline block over a left veil.
    diagram / table / code_card: centered Swiss card (title + subtitle).
    """
    if asset_kind in ("diagram", "table", "code_card"):
        return _render_diagram_overlay_html(
            image_data_uri=image_data_uri, title=title, subtitle=subtitle, kicker=kicker,
            width=width, height=height, visual=visual, skill_hint=skill_hint,
        )
    tokens = _apply_skill_visual_tokens(visual, skill_hint)
    ink = str(tokens.get("ink") or "#0F172A")
    muted = str(tokens.get("muted") or "#475569")
    accent = str(tokens.get("accent") or "#0284C7")
    accent2 = str(tokens.get("accent_secondary") or "#0D9488")
    wide = width / max(height, 1) >= 2.0
    esc_title = _html.escape(title)
    esc_sub = _html.escape(subtitle or "")
    esc_kicker = _html.escape(kicker or "")
    pill = f'<div class="pill"><span class="dot"></span>{esc_kicker}</div>' if esc_kicker else ""
    sub_html = f'<div class="sub">{esc_sub}</div>' if esc_sub else ""
    h_size = (46 if len(title) >= 9 else 52) if wide else (62 if len(title) >= 10 else 70)
    sub_size = 20 if wide else 26
    veil_stop = "rgba(255,255,255,0.97) 0%, rgba(255,255,255,0.92) 36%, rgba(255,255,255,0.55) 56%, rgba(255,255,255,0) 76%" if wide \
        else "rgba(255,255,255,0.97) 0%, rgba(255,255,255,0.92) 40%, rgba(255,255,255,0.55) 60%, rgba(255,255,255,0) 80%"
    pad_h = 72 if wide else 84
    max_w = "58%" if wide else "54%"
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"/>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: {width}px; height: {height}px; overflow: hidden; position: relative;
    background: #FFFFFF; color: {ink};
    font-family: "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", -apple-system, sans-serif;
  }}
  .art {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }}
  .veil {{
    position: absolute; inset: 0;
    background: linear-gradient(90deg, {veil_stop});
  }}
  .accent-rule {{ position: absolute; left: 0; top: 0; bottom: 0; width: 12px; background: {accent}; z-index: 2; }}
  .copy {{
    position: absolute; z-index: 2; left: {pad_h}px; top: 0; bottom: 0;
    max-width: {max_w}; display: flex; flex-direction: column; justify-content: center;
  }}
  .pill {{
    display: inline-flex; align-items: center; gap: 8px; align-self: flex-start;
    background: #F0F9FF; color: {accent}; border: 1.5px solid #BAE6FD;
    padding: 8px 18px; border-radius: 999px; font-size: {16 if wide else 20}px;
    font-weight: 700; letter-spacing: 0.04em; margin-bottom: {22 if wide else 28}px;
  }}
  .dot {{ width: 8px; height: 8px; border-radius: 999px; background: {accent}; }}
  .rule {{ width: 56px; height: 5px; background: {accent2}; border-radius: 999px; margin-bottom: {18 if wide else 24}px; }}
  h1 {{ font-size: {h_size}px; line-height: 1.22; font-weight: 900; color: {ink}; letter-spacing: -0.025em; text-wrap: balance; }}
  .sub {{ margin-top: {14 if wide else 22}px; font-size: {sub_size}px; line-height: 1.46; color: {muted}; font-weight: 500; }}
</style></head>
<body>
  <img class="art" src="{image_data_uri}" alt=""/>
  <div class="veil"></div>
  <div class="accent-rule"></div>
  <div class="copy">
    {pill}
    <div class="rule"></div>
    <h1>{esc_title}</h1>
    {sub_html}
  </div>
</body></html>"""


def _render_diagram_overlay_html(
    *,
    image_data_uri: str,
    title: str,
    subtitle: str,
    kicker: str,
    width: int,
    height: int,
    visual: Dict[str, Any],
    skill_hint: str = "",
) -> str:
    """Centered Swiss diagram card (exact title + subtitle) over AI base art."""
    tokens = _apply_skill_visual_tokens(visual, skill_hint)
    ink = str(tokens.get("ink") or "#0F172A")
    muted = str(tokens.get("muted") or "#475569")
    accent = str(tokens.get("accent") or "#0284C7")
    accent2 = str(tokens.get("accent_secondary") or "#0D9488")
    esc_title = _html.escape(title)
    esc_sub = _html.escape(subtitle or "")
    esc_kicker = _html.escape(kicker or "")
    pill = f'<div class="pill">{esc_kicker}</div>' if esc_kicker else ""
    sub_html = f'<div class="sub">{esc_sub}</div>' if esc_sub else ""
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"/>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: {width}px; height: {height}px; overflow: hidden; position: relative;
    background: #F8FAFC; color: {ink};
    font-family: "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", -apple-system, sans-serif;
  }}
  .art {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }}
  .veil {{ position: absolute; inset: 0; background: rgba(248,250,252,0.78); }}
  .bar {{ position: absolute; left: 0; top: 0; bottom: 0; width: 12px; background: {accent}; z-index: 2; }}
  .grid {{
    position: absolute; inset: 0; z-index: 1;
    background-image:
      linear-gradient(to right, #E2E8F0 1px, transparent 1px),
      linear-gradient(to bottom, #E2E8F0 1px, transparent 1px);
    background-size: 64px 64px; opacity: 0.35;
  }}
  .wrap {{
    position: absolute; inset: 0; z-index: 2; padding: 56px 84px;
    display: flex; flex-direction: column; justify-content: space-between;
  }}
  .pill {{
    display: inline-flex; align-items: center; align-self: flex-start;
    background: #F0F9FF; color: {accent}; border: 1.5px solid #BAE6FD;
    padding: 8px 18px; border-radius: 999px; font-size: 20px; font-weight: 700;
    letter-spacing: 0.04em;
  }}
  .card {{
    background: rgba(255,255,255,0.95); border: 2px solid #CBD5E1; border-left: 8px solid {accent2};
    border-radius: 16px; padding: 40px 46px; max-width: 100%;
    box-shadow: 0 4px 16px rgba(15, 23, 42, 0.05);
  }}
  h1 {{ font-size: 62px; line-height: 1.24; font-weight: 800; color: {ink}; letter-spacing: -0.01em; text-wrap: balance; }}
  .sub {{ margin-top: 20px; font-size: 26px; line-height: 1.5; color: {muted}; }}
  .foot {{
    border-top: 1.5px solid #E2E8F0; padding-top: 18px;
    display: flex; align-items: center; font-size: 20px; color: #64748B;
  }}
</style></head>
<body>
  <img class="art" src="{image_data_uri}" alt=""/>
  <div class="veil"></div>
  <div class="grid"></div>
  <div class="bar"></div>
  <div class="wrap">
    {pill}
    <div class="card">
      <h1>{esc_title}</h1>
      {sub_html}
    </div>
    <div class="foot"><span><strong>X·超玩</strong></span></div>
  </div>
</body></html>"""


def _compose_cover_overlay(
    *,
    out_path: Path,
    title: str,
    subtitle: str,
    kicker: str,
    width: int,
    height: int,
    visual: Dict[str, Any],
    skill_hint: str = "",
    asset_kind: str = "cover",
    html_session: Optional[HtmlRenderSession] = None,
) -> Dict[str, Any]:
    """Render the exact-text layer over the AI base art in-place."""
    import base64

    try:
        suffix = out_path.suffix.lower()
        mime = "image/png" if suffix == ".png" else "image/jpeg" if suffix in (".jpg", ".jpeg") else "image/webp"
        data_uri = f"data:{mime};base64," + base64.b64encode(out_path.read_bytes()).decode("ascii")
    except OSError as exc:
        return {"ok": False, "code": "COVER_OVERLAY_INPUT_MISSING", "detail": str(exc)}
    html_doc = _render_cover_overlay_html(
        image_data_uri=data_uri, title=title, subtitle=subtitle, kicker=kicker,
        width=width, height=height, visual=visual, skill_hint=skill_hint,
        asset_kind=asset_kind,
    )
    leaked = find_forbidden_image_labels(html_doc)
    if leaked:
        return {"ok": False, "code": "IMAGE_INTERNAL_TEXT_LEAK",
                "detail": f"Refused to overlay internal/debug text: {', '.join(leaked)}"}
    try:
        if html_session is not None:
            return html_session.render_html_to_file(
                html_doc=html_doc, out_path=out_path, width=width, height=height,
                rule_violation_code="COVER_OVERLAY_RULE_VIOLATION",
            )
        with HtmlRenderSession() as single_session:
            return single_session.render_html_to_file(
                html_doc=html_doc, out_path=out_path, width=width, height=height,
                rule_violation_code="COVER_OVERLAY_RULE_VIOLATION",
            )
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "code": "COVER_OVERLAY_FAILED", "detail": str(exc)}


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
    tags: Optional[Sequence[str]] = None,
    stack_layers: Optional[Sequence[Tuple[str, str, str]]] = None,
    style: str = "",
    layout: str = "",
    html_session: Optional[HtmlRenderSession] = None,
) -> Dict[str, Any]:
    """Generate one graphic asset following the ordered fallback chain.

    ``style`` / ``layout`` optionally pick one entry from ``style_catalog`` /
    ``layout_catalog`` (defaults come from the asset kind's routing entry).
    They are substituted into the skill template's ``{{STYLE}}`` / ``{{LAYOUT}}``
    slots so the chosen style/layout drives the AI prompt, and recorded in the
    receipt.
    """
    config = load_strategy_config(config_path)
    out = Path(out_path).expanduser().resolve()
    routing_cfg = (config.get("asset_routing") or {}).get(asset_kind) or {}
    style_catalog = config.get("style_catalog") or {}
    layout_catalog = config.get("layout_catalog") or {}
    style_requested = str(style or "").strip().lower()
    layout_requested = str(layout or "").strip().lower()
    style_id = style_requested or str(routing_cfg.get("default_style") or "").strip().lower()
    layout_id = layout_requested or str(routing_cfg.get("default_layout") or "").strip().lower()
    if style_requested and style_requested not in style_catalog:
        return {"ok": False, "code": "UNKNOWN_STYLE",
                "detail": f"style {style_requested!r} not in style_catalog; choose one of {sorted(style_catalog)}"}
    if layout_requested and layout_requested not in layout_catalog:
        return {"ok": False, "code": "UNKNOWN_LAYOUT",
                "detail": f"layout {layout_requested!r} not in layout_catalog; choose one of {sorted(layout_catalog)}"}
    style_entry = style_catalog.get(style_id) or {}
    layout_entry = layout_catalog.get(layout_id) or {}
    style_text = (f"Visual style — {style_entry.get('label') or style_id}: {style_entry['prompt']}"
                  if style_entry.get("prompt") else "")
    layout_text = (f"Layout — {layout_entry.get('label') or layout_id}: {layout_entry['prompt']}"
                   if layout_entry.get("prompt") else "")
    width, height = target_canvas(platform, asset_kind, config)
    expected = expected_provider_order(asset_kind, config)
    override_requested = bool(provider_order) or str(mode or "auto").strip().lower() in {"html", "pure-ai"}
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
        skill_id = _skill_for_html_asset(asset_kind, str((entry or {}).get("skill") or ""), config)
        skill_hint = _load_skill_hint(skill_id, config)
        skill_prompt = _skill_prompt_template(skill_id, config)
        skill_refs = _skill_references(skill_id, config)
        reference_directives = str(skill_refs.get("directives") or "")
        skill_ref_paths = [f["path"] for f in (skill_refs.get("files") or [])]

        if runners and provider in runners:
            res = runners[provider](
                prompt=prompt, title=title, subtitle=subtitle, kicker=kicker,
                out_path=out, width=width, height=height, asset_kind=asset_kind,
                skill_hint=skill_hint, visual=visual,
            )
        elif provider == "codex":
            res = _run_codex_provider(
                prompt=prompt, out_path=out, width=width, height=height,
                skill_hint=skill_hint, asset_kind=asset_kind, skill_prompt=skill_prompt,
                reference_directives=reference_directives,
                style_text=style_text, layout_text=layout_text,
            )
        elif provider == "minimax":
            res = _run_minimax_provider(
                prompt=prompt, out_path=out, width=width, height=height,
                skill_hint=skill_hint, asset_kind=asset_kind, skill_prompt=skill_prompt,
                reference_directives=reference_directives,
                style_text=style_text, layout_text=layout_text,
            )
        elif provider == "html":
            res = _run_html_provider(
                prompt=prompt, title=title, subtitle=subtitle, kicker=kicker,
                out_path=out, width=width, height=height, asset_kind=asset_kind,
                visual=visual, skill_hint=skill_hint, skill_id=skill_id,
                tags=tags or (), stack_layers=stack_layers or (),
                html_session=html_session,
            )
        else:
            res = {"ok": False, "code": "UNKNOWN_PROVIDER", "detail": provider}

        # All text-bearing kinds (cover / diagram / table / code_card): AI tiers
        # produce a text-free base; exact Chinese text is overlaid deterministically
        # (left editorial block for cover, centered Swiss card for diagram kinds).
        title_overlay = False
        if (res.get("ok") and provider in ("codex", "minimax")
                and asset_kind in ("cover", "diagram", "table", "code_card")
                and (title or subtitle or kicker) and not (runners and provider in runners)):
            ov = _compose_cover_overlay(
                out_path=out, title=title, subtitle=subtitle, kicker=kicker,
                width=width, height=height, visual=visual, skill_hint=skill_hint,
                asset_kind=asset_kind, html_session=html_session,
            )
            if ov.get("ok"):
                title_overlay = True
                res = {**res, "dimensions": ov.get("dimensions") or res.get("dimensions")}
            else:
                res = {"ok": False, "code": ov.get("code") or "COVER_OVERLAY_FAILED",
                       "detail": ov.get("detail")}

        attempt_rec = {
            "provider": provider,
            "strategy_id": sid,
            "skill_id": skill_id or None,
            "ok": bool(res.get("ok")),
            "code": res.get("code"),
            "detail": res.get("detail"),
            "title_overlay": title_overlay or None,
            "prompt_sha256": (hashlib.sha256(str(res.get("prompt_used")).encode("utf-8")).hexdigest()
                              if res.get("prompt_used") else None),
            "reference_directives_applied": (res.get("reference_directives_applied")
                                             if provider in ("codex", "minimax") else None),
        }
        attempts.append(attempt_rec)
        if res.get("ok"):
            chosen = {
                "provider": provider,
                "strategy_id": sid,
                "skill_id": skill_id or None,
                "dimensions": res.get("dimensions") or [width, height],
                "billing": res.get("billing"),
                "title_overlay": title_overlay,
                "skill_path": _skill_rel_path(skill_id, config),
                "skill_sha256": _skill_sha256(skill_id, config),
                "prompt_used": res.get("prompt_used"),
                "skill_references": skill_refs.get("files") or [],
                "skill_reference_rules_file": skill_refs.get("rules_file"),
                "skill_reference_rules_sha256": skill_refs.get("rules_sha256"),
                "reference_directives_applied": (res.get("reference_directives_applied")
                                                 if provider in ("codex", "minimax") else None),
                "html_rule_check": res.get("rule_check"),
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
        "style": style_id or None,
        "layout": layout_id or None,
        "style_explicit": bool(style_requested),
        "layout_explicit": bool(layout_requested),
        "requested_order": order,
        "expected_order": expected,
        "override_requested": override_requested,
        "override_applied": order != expected,
        "provider_used": chosen["provider"] if chosen else None,
        "strategy_id": chosen["strategy_id"] if chosen else None,
        "skill_id": chosen["skill_id"] if chosen else None,
        "skill_path": chosen.get("skill_path") if chosen else None,
        "skill_sha256": chosen.get("skill_sha256") if chosen else None,
        "skill_template_applied": bool(chosen.get("prompt_used")) if chosen else False,
        "skill_references": chosen.get("skill_references") if chosen else [],
        "skill_reference_rules_file": chosen.get("skill_reference_rules_file") if chosen else None,
        "skill_reference_rules_sha256": chosen.get("skill_reference_rules_sha256") if chosen else None,
        "reference_directives_applied": chosen.get("reference_directives_applied") if chosen else None,
        "html_rule_check": chosen.get("html_rule_check") if chosen else None,
        "prompt_used": chosen.get("prompt_used") if chosen else None,
        "billing": chosen["billing"] if chosen else None,
        "title_overlay": bool(chosen.get("title_overlay")) if chosen else False,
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
    # The cover skill forbids hard-coded business words in the HTML fallback:
    # feed the brief's highlights as the right-side layer cards.
    highlights = [str(h).strip() for h in (brief.get("highlights") or []) if str(h).strip()][:3]
    layers = [(f"关键点 0{i + 1}", text, "") for i, text in enumerate(highlights)] or None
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
        stack_layers=layers,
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
    project = Path(project_dir).resolve()
    receipts: List[Dict[str, Any]] = []
    seen: set[Path] = set()
    with HtmlRenderSession() as html_session:
        for match in re.finditer(r"!\[([^\]]*)\]\(([^)]+)\)", md_text or ""):
            alt = match.group(1).strip()
            ref = match.group(2).strip()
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
                html_session=html_session,
            )
            receipts.append(rec)
    return receipts

