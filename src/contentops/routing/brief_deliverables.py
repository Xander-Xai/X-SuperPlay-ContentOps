"""S0 deliverables every brief must carry: hook formula, title and cover copy (#550 T8).

Why this exists
---------------
The Brief is where the episode is decided, and the two things a viewer sees
first — the title and the cover — used to be written long after the brief, if
at all. This module makes them part of the brief package itself, so a brief
that names no hook formula, no title and no cover copy is not a usable brief.

``hook_formula``
    One of the six hook formulas the repository's hook generator defines
    (``skill-hook-generator/references/hook-formulas.md`` in the pinned Easel
    v0.3.0 bundle, read-only reference). The ids are stable; the Chinese
    labels are the names used in that reference:

    ==========================  ==================  ==============================
    id                          label               English
    ==========================  ==================  ==============================
    ``number_led``              数字领衔            Number-led
    ``contrarian``              逆向认知            Contrarian
    ``personal_transformation`` 个人蜕变            Personal transformation
    ``authority_steal``         权威借势            Authority steal
    ``admission``               自我坦白            Admission
    ``future_shock``            未来冲击            Future shock
    ==========================  ==================  ==============================

    Each formula produces two lines: an opening (a concrete, unexpected
    fact, no question) and a reversal that contradicts or reframes it.

``title``
    The episode title: a non-empty single-line string, at most
    ``TITLE_MAX_CHARS`` characters.

``cover``
    ``{"main_text": "...", "conflict_line": "..."}``. ``main_text`` is the
    single-line cover headline (required, at most ``COVER_MAIN_MAX_CHARS``);
    ``conflict_line`` is the optional bottom conflict line (at most
    ``COVER_CONFLICT_MAX_CHARS``). This matches the account DNA cover rule
    "封面留白 ≥30%，单行主标题，底部一行冲突句".

What this module does not do
----------------------------
It does not write the hook, title or cover for you, and it does not invent a
seventh formula. A brief missing these fields fails validation with a named
code; ``validate_brief_package`` and ``handoff.check`` both refuse it, and the
router refuses to write it.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Tuple

#: The six hook formulas, in the order the reference lists them.
HOOK_FORMULAS: Dict[str, Dict[str, str]] = {
    "number_led": {
        "label": "数字领衔",
        "label_en": "Number-led",
        "formula": "[数字] + [具体成果/现象] → [出乎意料的方法/代价]",
    },
    "contrarian": {
        "label": "逆向认知",
        "label_en": "Contrarian",
        "formula": "大家都说 [常识] → [我发现恰恰相反]",
    },
    "personal_transformation": {
        "label": "个人蜕变",
        "label_en": "Personal transformation",
        "formula": "[过去状态 + 数字] → [现在状态 + 数字]",
    },
    "authority_steal": {
        "label": "权威借势",
        "label_en": "Authority steal",
        "formula": "[权威名/品牌/工具] + [关联行为] → [我从中获得的具体结果]",
    },
    "admission": {
        "label": "自我坦白",
        "label_en": "Admission",
        "formula": "我 [犯了什么错/亏了多少] → [但由此获得了什么]",
    },
    "future_shock": {
        "label": "未来冲击",
        "label_en": "Future shock",
        "formula": "[某事即将发生/正在改变] → [大多数人还没意识到]",
    },
}

#: The stable six-element enum. Do not extend without updating the reference.
HOOK_FORMULA_IDS: Tuple[str, ...] = tuple(HOOK_FORMULAS)

#: Where the six formulas come from (repo-relative reference, not a host path).
HOOK_FORMULA_SOURCE = (
    "Easel v0.3.0 bundled skill skill-hook-generator, "
    "references/hook-formulas.md (6 formulas)")

#: Field names this module owns at the top level of a brief package.
DELIVERABLES_FIELDS: Tuple[str, ...] = ("hook_formula", "title", "cover")

TITLE_MAX_CHARS = 100
COVER_MAIN_MAX_CHARS = 40
COVER_CONFLICT_MAX_CHARS = 60

_ALLOWED = ", ".join(HOOK_FORMULA_IDS)


def hook_formula_label(value: str) -> Optional[str]:
    """The Chinese label of a formula id, or ``None`` when unknown."""
    entry = HOOK_FORMULAS.get(value)
    return entry["label"] if entry else None


def _normalize_cover(cover: Any) -> Any:
    if not isinstance(cover, Mapping):
        return cover
    normalized = dict(cover)
    for key in ("main_text", "conflict_line"):
        if isinstance(normalized.get(key), str):
            normalized[key] = normalized[key].strip()
    return normalized


def compose_deliverables(*, hook_formula: Optional[str] = None,
                         title: Optional[str] = None,
                         cover: Optional[Mapping[str, Any]] = None,
                         extra: Optional[Mapping[str, Any]] = None
                         ) -> Dict[str, Any]:
    """Merge explicit deliverables over any carried by ``extra``.

    Explicit keyword arguments win. Values are only trimmed, never invented:
    an absent field stays absent so validation can name it. Any other keys
    already present in ``extra`` are ignored here (the caller keeps them).
    """
    result: Dict[str, Any] = {}
    if isinstance(extra, Mapping):
        for key in DELIVERABLES_FIELDS:
            if key in extra:
                result[key] = extra[key]
    if hook_formula is not None:
        result["hook_formula"] = hook_formula
    if title is not None:
        result["title"] = title
    if cover is not None:
        result["cover"] = cover
    if isinstance(result.get("hook_formula"), str):
        result["hook_formula"] = result["hook_formula"].strip()
    if isinstance(result.get("title"), str):
        result["title"] = result["title"].strip()
    if "cover" in result:
        result["cover"] = _normalize_cover(result["cover"])
    return result


def _single_line_length_failures(value: Any, *, code_prefix: str,
                                 field: str, max_chars: int,
                                 required: bool) -> List[str]:
    if value is None:
        if required:
            return [f"{code_prefix}_MISSING: {field} is required and must be a "
                    f"non-empty single-line string (max {max_chars} characters)"]
        return []
    if not isinstance(value, str):
        return [f"{code_prefix}_INVALID: {field} must be a string"]
    text = value.strip()
    if not text:
        if required:
            return [f"{code_prefix}_MISSING: {field} is required and must be a "
                    f"non-empty single-line string (max {max_chars} characters)"]
        return []
    if "\n" in text or "\r" in text:
        return [f"{code_prefix}_MULTILINE: {field} must be a single line"]
    if len(text) > max_chars:
        return [f"{code_prefix}_TOO_LONG: {field} is {len(text)} characters "
                f"(max {max_chars})"]
    return []


def validate_deliverables(package: Any) -> List[str]:
    """The S0 deliverable failures of a brief package (empty list when valid).

    Messages start with a stable code, e.g. ``HOOK_FORMULA_MISSING: ...``.
    """
    if not isinstance(package, Mapping):
        return ["DELIVERABLES_INVALID: the brief must be a JSON object"]
    failures: List[str] = []

    if "hook_formula" not in package or package.get("hook_formula") in (None, ""):
        failures.append(
            f"HOOK_FORMULA_MISSING: hook_formula is required; choose one of: {_ALLOWED}")
    elif not isinstance(package.get("hook_formula"), str):
        failures.append(
            f"HOOK_FORMULA_INVALID: hook_formula must be a string; choose one of: {_ALLOWED}")
    else:
        value = package["hook_formula"].strip()
        if not value:
            failures.append(
                f"HOOK_FORMULA_MISSING: hook_formula is required; choose one of: {_ALLOWED}")
        elif value not in HOOK_FORMULAS:
            failures.append(
                f"HOOK_FORMULA_UNKNOWN: {value!r} is not one of the six formulas: {_ALLOWED}")

    if "title" not in package or package.get("title") is None:
        failures.append(
            f"TITLE_MISSING: title is required and must be a non-empty single-line "
            f"string (max {TITLE_MAX_CHARS} characters)")
    else:
        failures.extend(_single_line_length_failures(
            package.get("title"), code_prefix="TITLE", field="title",
            max_chars=TITLE_MAX_CHARS, required=True))

    if "cover" not in package or package.get("cover") is None:
        failures.append(
            "COVER_MISSING: cover is required as "
            "{main_text, conflict_line}; main_text is the single-line cover headline")
        return failures
    cover = package.get("cover")
    if not isinstance(cover, Mapping):
        failures.append("COVER_INVALID: cover must be an object {main_text, conflict_line}")
        return failures
    if "main_text" not in cover or cover.get("main_text") is None:
        failures.append(
            f"COVER_MAIN_TEXT_MISSING: cover.main_text is required and must be a "
            f"non-empty single-line string (max {COVER_MAIN_MAX_CHARS} characters)")
    else:
        failures.extend(_single_line_length_failures(
            cover.get("main_text"), code_prefix="COVER_MAIN_TEXT",
            field="cover.main_text", max_chars=COVER_MAIN_MAX_CHARS, required=True))
    if "conflict_line" in cover and cover.get("conflict_line") is not None:
        failures.extend(_single_line_length_failures(
            cover.get("conflict_line"), code_prefix="COVER_CONFLICT_LINE",
            field="cover.conflict_line", max_chars=COVER_CONFLICT_MAX_CHARS,
            required=False))
    return failures
