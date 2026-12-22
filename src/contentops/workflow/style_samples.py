"""Personal expression style-sample store and Few-Shot prompt builder.

Why this module exists
----------------------
Blacklist cliché checks alone catch only surface phrases ("综上所述", "赋能");
without positive Few-Shot examples of how the creator actually talks, LLM drafts
still read like generic AI prose. This module stores categorized real expressions
(openings, pitfalls, verdicts, banned_tones) per account, prefers private
``.local/style-samples/`` over tracked ``config/accounts/style-samples/``, and
renders a concise prompt block for pre-draft injection.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

SCHEMA = "contentops.style-samples/v1"
CATEGORIES = ("openings", "pitfalls", "verdicts", "banned_tones")
ROOT = Path(__file__).resolve().parents[3]


class StyleSampleError(ValueError):
    """Raised when a style-sample file or category is invalid."""


def _empty_doc(account_slug: str) -> Dict[str, Any]:
    return {
        "schema": SCHEMA,
        "account_slug": account_slug,
        "cadence_rules": [
            "短句优先，少用长难复句和空洞过渡段",
            "每段尽量有具体动作、工具名或真实数字",
            "结尾直接下判断或给下一步动作，不强行升华",
        ],
        "samples": {cat: [] for cat in CATEGORIES},
    }


def _validate_doc(data: Any, source: Path) -> Dict[str, Any]:
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise StyleSampleError(f"{source} schema must be {SCHEMA}")
    samples = data.get("samples")
    if not isinstance(samples, dict):
        raise StyleSampleError(f"{source} samples must be an object")
    normalized: Dict[str, List[Dict[str, Any]]] = {}
    for cat in CATEGORIES:
        rows = samples.get(cat, [])
        if not isinstance(rows, list):
            raise StyleSampleError(f"{source} samples.{cat} must be a list")
        normalized[cat] = [dict(item) if isinstance(item, dict) else {"text": str(item), "status": "VERIFIED_OWNER"}
                           for item in rows]
    return {
        "schema": SCHEMA,
        "account_slug": str(data.get("account_slug") or source.stem),
        "cadence_rules": [str(r) for r in (data.get("cadence_rules") or [])],
        "samples": normalized,
    }


def public_path(account_slug: str, root: Path = ROOT) -> Path:
    return Path(root) / "config" / "accounts" / "style-samples" / f"{account_slug}.json"


def local_path(account_slug: str, root: Path = ROOT) -> Path:
    return Path(root) / ".local" / "style-samples" / f"{account_slug}.json"


def load_style_samples(account_slug: str, root: Path = ROOT) -> Dict[str, Any]:
    """Load merged style samples (public baseline + private .local overrides)."""
    merged = _empty_doc(account_slug)
    pub = public_path(account_slug, root)
    loc = local_path(account_slug, root)
    sources: List[str] = []
    for path in (pub, loc):
        if not path.is_file():
            continue
        doc = _validate_doc(json.loads(path.read_text(encoding="utf-8")), path)
        if doc["cadence_rules"]:
            merged["cadence_rules"] = doc["cadence_rules"]
        for cat in CATEGORIES:
            existing_texts = {row.get("text") for row in merged["samples"][cat]}
            for row in doc["samples"][cat]:
                if row.get("text") and row["text"] not in existing_texts:
                    merged["samples"][cat].append(row)
                    existing_texts.add(row["text"])
        sources.append(path.as_posix())
    merged["sources"] = sources
    return merged


def add_sample(
    account_slug: str,
    category: str,
    text: str,
    *,
    source_note: str = "daily_chat",
    public: bool = False,
    root: Path = ROOT,
) -> Path:
    """Append a real expression sample (defaults to private .local/style-samples/)."""
    if category not in CATEGORIES:
        raise StyleSampleError(f"category must be one of {CATEGORIES}, got {category!r}")
    cleaned = str(text or "").strip()
    if not cleaned:
        raise StyleSampleError("sample text must be non-empty")

    target = public_path(account_slug, root) if public else local_path(account_slug, root)
    if target.is_file():
        doc = _validate_doc(json.loads(target.read_text(encoding="utf-8")), target)
    else:
        doc = _empty_doc(account_slug)

    existing = {row.get("text") for row in doc["samples"][category]}
    if cleaned not in existing:
        doc["samples"][category].append({
            "text": cleaned,
            "source": source_note,
            "status": "VERIFIED_OWNER",
        })
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return target


def banned_phrases(account_slug: str, root: Path = ROOT) -> tuple[str, ...]:
    """Return account-specific banned_tones phrases for audit composition."""
    doc = load_style_samples(account_slug, root)
    return tuple(
        str(row.get("text")).strip()
        for row in doc["samples"]["banned_tones"]
        if str(row.get("text") or "").strip()
    )


def render_prompt_block(
    account_slug: str,
    *,
    max_per_category: int = 6,
    root: Path = ROOT,
) -> str:
    """Render a compact Few-Shot style block ready to inject before drafting."""
    doc = load_style_samples(account_slug, root)
    lines: List[str] = [f"## 个人表达风格参考（{account_slug}）"]
    if doc["cadence_rules"]:
        lines.append("### 句式节奏")
        for rule in doc["cadence_rules"]:
            lines.append(f"- {rule}")
    labels = (
        ("openings", "开头切入样本（模仿语气与节奏，不要照抄原句）"),
        ("pitfalls", "踩坑/过程描述样本"),
        ("verdicts", "下判断/收尾样本"),
        ("banned_tones", "绝对禁用的 AI 腔调/词汇"),
    )
    for cat, title in labels:
        rows = [r for r in doc["samples"][cat] if str(r.get("text") or "").strip()]
        if not rows:
            continue
        lines.append(f"### {title}")
        for row in rows[-max_per_category:]:
            lines.append(f"- {row['text']}")
    return "\n".join(lines) + "\n"
