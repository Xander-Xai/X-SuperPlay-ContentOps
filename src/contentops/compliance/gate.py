"""Independent pre-publication compliance gate (Issue #550 / T8).

Runs after copy review and before delivery, as its own gate (never welded to
``copy_review``): a six-step self-check covering script, narration, visuals,
subtitles, comments and publish settings, plus a platform wordlist scan and the
AI-content label field.

The gate combines two kinds of evidence:

* **machine checks** read from project files — script/captions present, claim
  references resolvable, asset rights/labels (via the T7 evidence/rights
  ledger), subtitle/caption track present, and the platform wordlist scan;
* **human attestations** from ``compliance/checklist.json`` — one named, dated
  attestation per step (``attestations.<step>: {by, at, note}``), the
  ``ai_content_label`` field and (when the brief carries no title/cover)
  ``publish_settings``.

Every missing or failing item is a hard blocker. ``state`` is ``PASS`` only
when all six steps pass; the receipt records the exact inputs and their digest
so the decision is reproducible. The gate never publishes and never sets
``production_ready``.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCHEMA = "contentops.compliance-gate/v1"
CHECKLIST_SCHEMA = "contentops.compliance-checklist/v1"
WORDLIST_SCHEMA = "contentops.compliance-wordlists/v1"
CHECKLIST_REL = Path("compliance") / "checklist.json"
BRIEF_REL = Path("00_brief") / "brief.json"
SCRIPT_REL = Path("script") / "script.json"
LINES_REL = Path("script") / "lines.json"
MASTER_REL = Path("script") / "master.md"
CLAIMS_REL = Path("script") / "claims.json"
ASSETS_REL = Path("sources") / "assets.json"
WORDLIST_REL = Path("config") / "compliance" / "platform-wordlists.json"
SUBTITLE_SUFFIXES = (".srt", ".vtt", ".ass")
STEPS = ("script", "narration", "visuals", "subtitles", "comments", "publish_settings")
AI_LABEL_VALUES = ("AI_GENERATED", "AI_ASSISTED", "NOT_AI")
SELF_INTRO_OPENERS = ("大家好", "我是", "欢迎来到", "hello everyone", "hi everyone",
                      "welcome back", "welcome to")


def _root_dir(root: Optional["str | Path"] = None) -> Path:
    return Path(root).resolve() if root is not None else Path(__file__).resolve().parents[3]


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def compliance_scope(project: "str | Path") -> bool:
    """Whether this project must pass the compliance gate.

    Brief-driven projects (``00_brief/brief.json``) are the S0-S11 pipeline and
    are always scoped; a project that carries a ``compliance/checklist.json``
    opts in explicitly. A brief that declares a different schema (for example
    the graphic ``contentops.graphic-brief/v1``) is not this pipeline's brief
    and does not scope the project. Legacy non-brief fixtures keep their
    historical gates.
    """
    project = Path(project)
    brief = _read_json(project / BRIEF_REL)
    if isinstance(brief, dict):
        schema = brief.get("schema")
        if schema in (None, "contentops.content-brief/v1"):
            return True
    return (project / CHECKLIST_REL).is_file()


def _load_wordlists(root: Path) -> Tuple[Dict[str, List[str]], Dict[str, Any]]:
    document = _read_json(root / WORDLIST_REL) or {}
    platforms: Dict[str, List[str]] = {}
    raw = document.get("platforms") if isinstance(document.get("platforms"), dict) else {}
    for name, entry in raw.items():
        terms = entry.get("terms") if isinstance(entry, dict) else None
        platforms[str(name)] = [str(term) for term in terms or [] if isinstance(term, str) and term.strip()]
    info = {
        "schema": document.get("schema"),
        "status": document.get("status") or "MISSING",
        "placeholders": all(not terms for terms in platforms.values()) if platforms else True,
        "platforms": sorted(platforms),
    }
    return platforms, info


def _cover_text(value: Any) -> str:
    """Cover copy as text: a string or the brief's {main_text, conflict_line}."""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        parts = [str(value.get(key) or "").strip() for key in ("main_text", "conflict_line")]
        return " / ".join(part for part in parts if part)
    return ""


def _script_text(project: Path) -> Tuple[List[Dict[str, Any]], str, Optional[str]]:
    """Authored lines (id, narration, caption, claim) and combined text."""
    script = _read_json(project / SCRIPT_REL)
    if script and isinstance(script.get("lines"), list):
        rows = []
        parts: List[str] = []
        for row in script["lines"]:
            if not isinstance(row, dict):
                continue
            narration = str(row.get("narration") or "")
            caption = str(row.get("caption") or "")
            rows.append({"id": str(row.get("id") or ""), "narration": narration,
                         "caption": caption, "claim": row.get("claim")})
            parts.extend(part for part in (narration, caption) if part)
        return rows, "\n".join(parts), SCRIPT_REL.as_posix()
    lines_doc = _read_json(project / LINES_REL)
    if lines_doc and isinstance(lines_doc.get("beats"), list):
        rows = []
        parts = []
        for row in lines_doc["beats"]:
            if not isinstance(row, dict):
                continue
            text = str(row.get("text") or "")
            rows.append({"id": str(row.get("placement_id") or row.get("id") or ""),
                         "narration": text, "caption": text, "claim": row.get("claim_id")})
            if text:
                parts.append(text)
        return rows, "\n".join(parts), LINES_REL.as_posix()
    master = project / MASTER_REL
    if master.is_file():
        try:
            text = master.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            text = ""
        return [], text, MASTER_REL.as_posix()
    return [], "", None


def _subtitle_files(project: Path) -> List[Path]:
    found: List[Path] = []
    for folder in ("script", "assets", "work", "final", "subtitles"):
        base = project / folder
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if path.is_file() and path.suffix.lower() in SUBTITLE_SUFFIXES:
                found.append(path)
    return found


def _scan_words(text: str, platforms: Dict[str, List[str]],
                selected: List[str]) -> List[Dict[str, str]]:
    hits: List[Dict[str, str]] = []
    lowered = text.casefold()
    for platform in selected:
        for term in platforms.get(platform, []):
            if term and term.casefold() in lowered:
                hits.append({"platform": platform, "term": term})
    return hits


def _attestation(checklist: Dict[str, Any], step: str) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    raw = checklist.get("attestations")
    entry = raw.get(step) if isinstance(raw, dict) else None
    if not isinstance(entry, dict):
        return None, [f"ATTESTATION_MISSING:{step}: compliance/checklist.json needs "
                      f"attestations.{step} {{by, at}}"]
    problems: List[str] = []
    by = entry.get("by")
    if not isinstance(by, str) or not by.strip():
        problems.append(f"ATTESTATION_UNSIGNED:{step}: attestations.{step}.by must name a human")
    at = entry.get("at")
    if not isinstance(at, str) or not at.strip():
        problems.append(f"ATTESTATION_UNDATED:{step}: attestations.{step}.at must be an ISO date")
    else:
        try:
            parsed = date.fromisoformat(at[:10])
            if parsed > date.today():
                problems.append(f"ATTESTATION_FUTURE:{step}: attestations.{step}.at is in the future")
        except ValueError:
            problems.append(f"ATTESTATION_BAD_DATE:{step}: attestations.{step}.at must be YYYY-MM-DD")
    return entry, problems


def _ai_label(checklist: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    label = checklist.get("ai_content_label")
    if not isinstance(label, dict):
        return None, ["AI_CONTENT_LABEL_MISSING: compliance/checklist.json needs an "
                      "ai_content_label object {declared: true, value, label_text}"]
    problems: List[str] = []
    if label.get("declared") is not True:
        problems.append("AI_CONTENT_LABEL_UNDECLARED: ai_content_label.declared must be true")
    value = str(label.get("value") or "")
    if value not in AI_LABEL_VALUES:
        problems.append(f"AI_CONTENT_LABEL_INVALID: value must be one of {list(AI_LABEL_VALUES)}")
    text = str(label.get("label_text") or "").strip()
    if value in AI_LABEL_VALUES and value != "NOT_AI" and not text:
        problems.append("AI_CONTENT_LABEL_TEXT_MISSING: a declared AI-generated/assisted video "
                        "needs label_text (the label shown on the platform)")
    return label, problems


def evaluate(project: "str | Path", *, root: Optional["str | Path"] = None) -> Dict[str, Any]:
    """Run the six-step compliance check. Read-only; returns the full report."""
    project = Path(project).resolve()
    repo_root = _root_dir(root)
    checklist = _read_json(project / CHECKLIST_REL) or {}
    if checklist and checklist.get("schema") not in (None, CHECKLIST_SCHEMA):
        checklist = {}
    brief = _read_json(project / BRIEF_REL) or {}
    wordlists, wordlist_info = _load_wordlists(repo_root)
    selected = checklist.get("platforms") if isinstance(checklist.get("platforms"), list) else None
    if not selected:
        selected = [str(name) for name in (brief.get("platforms") or []) if isinstance(name, str)]
    if not selected:
        selected = list(wordlists)
    publish = checklist.get("publish_settings") if isinstance(checklist.get("publish_settings"), dict) else {}
    title = str(publish.get("title") or brief.get("title") or "").strip()
    cover_copy = (_cover_text(publish.get("cover_copy") or publish.get("cover"))
                  or _cover_text(brief.get("cover_copy") or brief.get("cover")))
    hook_formula = publish.get("hook_formula") or brief.get("hook_formula")

    lines, script_text, script_source = _script_text(project)
    steps: List[Dict[str, Any]] = []

    # 1. Script: copy exists; no self-introduction opening; wordlist scan.
    script_blockers: List[str] = []
    evidence: Dict[str, Any] = {"source": script_source, "lines": len(lines),
                                "title": title or None}
    if not script_source or not script_text.strip():
        script_blockers.append("SCRIPT_MISSING: no script/script.json, lines.json or master.md copy")
    if lines:
        first = next((row["narration"].strip() for row in lines if row["narration"].strip()), "")
        opening = first.casefold()
        if opening and any(opening.startswith(marker) for marker in SELF_INTRO_OPENERS):
            script_blockers.append("SCRIPT_SELF_INTRODUCTION: the first line introduces the "
                                   "account instead of a 3-second hook")
    if not hook_formula:
        script_blockers.append("HOOK_FORMULA_MISSING: no hook_formula on the brief or publish_settings")
    hits = _scan_words(" ".join([title, cover_copy, script_text]), wordlists, selected)
    if hits:
        script_blockers.append("WORDLIST_HIT: " + ", ".join(
            f"{hit['platform']}:{hit['term']}" for hit in hits[:5]))
    _, attestation_problems = _attestation(checklist, "script")
    script_blockers.extend(attestation_problems)
    steps.append({"step": "script", "ok": not script_blockers, "blockers": script_blockers,
                  "evidence": evidence, "wordlist_hits": hits,
                  "attestation": checklist.get("attestations", {}).get("script")
                  if isinstance(checklist.get("attestations"), dict) else None})

    # 2. Narration: every line has narration text; claim references resolve.
    narration_blockers: List[str] = []
    if not lines:
        narration_blockers.append("NARRATION_MISSING: no authored narration lines found")
    else:
        missing_text = [row["id"] or f"line-{index}" for index, row in enumerate(lines, 1)
                        if not row["narration"].strip()]
        if missing_text:
            narration_blockers.append("NARRATION_EMPTY: lines without narration: "
                                      + ", ".join(missing_text[:5]))
    claims_doc = _read_json(project / CLAIMS_REL)
    claim_ids = set()
    if claims_doc and isinstance(claims_doc.get("claims"), list):
        for claim in claims_doc["claims"]:
            if isinstance(claim, dict) and (claim.get("id") or claim.get("claim_id")):
                claim_ids.add(str(claim.get("id") or claim.get("claim_id")))
    unknown_claims = sorted({str(row["claim"]) for row in lines
                             if row.get("claim") and str(row["claim"]) not in claim_ids})
    if unknown_claims:
        narration_blockers.append("NARRATION_CLAIM_UNKNOWN: lines reference claims not in "
                                  "script/claims.json: " + ", ".join(unknown_claims[:5]))
    narration_hits = _scan_words(script_text, wordlists, selected)
    if narration_hits:
        narration_blockers.append("WORDLIST_HIT: " + ", ".join(
            f"{hit['platform']}:{hit['term']}" for hit in narration_hits[:5]))
    _, attestation_problems = _attestation(checklist, "narration")
    narration_blockers.extend(attestation_problems)
    steps.append({"step": "narration", "ok": not narration_blockers,
                  "blockers": narration_blockers,
                  "evidence": {"lines": len(lines), "claims_known": len(claim_ids),
                               "claims_referenced": sorted({str(row["claim"]) for row in lines if row.get("claim")})},
                  "attestation": checklist.get("attestations", {}).get("narration")
                  if isinstance(checklist.get("attestations"), dict) else None})

    # 3. Visuals: rights ledger (T7) + generated/simulated labels.
    from contentops.evidence.rights_ledger import build_evidence_rights
    rights = build_evidence_rights(project, root=repo_root)
    visual_blockers = list(rights.get("problems") or [])
    if not (project / ASSETS_REL).is_file():
        visual_blockers.append("ASSETS_MISSING: sources/assets.json does not exist")
    _, attestation_problems = _attestation(checklist, "visuals")
    visual_blockers.extend(attestation_problems)
    steps.append({"step": "visuals", "ok": not visual_blockers,
                  "blockers": visual_blockers,
                  "evidence": {"rights_ok": rights.get("ok"),
                               "summary": rights.get("summary"),
                               "generated_assets": rights.get("generated_assets"),
                               "simulated_recording_assets": rights.get("simulated_recording_assets")},
                  "attestation": checklist.get("attestations", {}).get("visuals")
                  if isinstance(checklist.get("attestations"), dict) else None})

    # 4. Subtitles: caption text on every line or a subtitle file; wordlist scan.
    subtitle_blockers: List[str] = []
    files = _subtitle_files(project)
    caption_missing = [row["id"] or f"line-{index}" for index, row in enumerate(lines, 1)
                       if not row["caption"].strip()] if lines else []
    if not files and not lines:
        subtitle_blockers.append("SUBTITLES_MISSING: no subtitle file and no caption lines")
    elif lines and caption_missing:
        subtitle_blockers.append("SUBTITLES_CAPTION_EMPTY: lines without caption: "
                                 + ", ".join(caption_missing[:5]))
    if files:
        for path in files:
            try:
                content = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                subtitle_blockers.append(f"SUBTITLES_UNREADABLE: {path.name}")
                continue
            if not content.strip():
                subtitle_blockers.append(f"SUBTITLES_EMPTY: {path.name}")
            hits = _scan_words(content, wordlists, selected)
            if hits:
                subtitle_blockers.append("WORDLIST_HIT: " + ", ".join(
                    f"{hit['platform']}:{hit['term']}" for hit in hits[:5]))
    _, attestation_problems = _attestation(checklist, "subtitles")
    subtitle_blockers.extend(attestation_problems)
    steps.append({"step": "subtitles", "ok": not subtitle_blockers,
                  "blockers": subtitle_blockers,
                  "evidence": {"files": [path.name for path in files],
                               "caption_lines": len(lines)},
                  "attestation": checklist.get("attestations", {}).get("subtitles")
                  if isinstance(checklist.get("attestations"), dict) else None})

    # 5. Comments: comment guidance declared and reviewed; wordlist scan.
    comment_blockers: List[str] = []
    guidance = str(publish.get("comment_guidance") or checklist.get("comment_guidance") or "").strip()
    if not guidance:
        comment_blockers.append("COMMENTS_GUIDANCE_MISSING: declare comment_guidance in "
                                "compliance/checklist.json publish_settings (pinned comment / "
                                "reply policy) before publication")
    hits = _scan_words(guidance, wordlists, selected)
    if hits:
        comment_blockers.append("WORDLIST_HIT: " + ", ".join(
            f"{hit['platform']}:{hit['term']}" for hit in hits[:5]))
    _, attestation_problems = _attestation(checklist, "comments")
    comment_blockers.extend(attestation_problems)
    steps.append({"step": "comments", "ok": not comment_blockers,
                  "blockers": comment_blockers,
                  "evidence": {"comment_guidance": guidance or None},
                  "attestation": checklist.get("attestations", {}).get("comments")
                  if isinstance(checklist.get("attestations"), dict) else None})

    # 6. Publish settings: title, cover copy, AI content label, platform list.
    publish_blockers: List[str] = []
    if not title:
        publish_blockers.append("TITLE_MISSING: brief.title or publish_settings.title is required")
    if not cover_copy:
        publish_blockers.append("COVER_COPY_MISSING: brief.cover ({main_text, conflict_line}) or "
                                "publish_settings.cover_copy is required")
    label, label_problems = _ai_label(checklist)
    publish_blockers.extend(label_problems)
    if not selected:
        publish_blockers.append("PLATFORMS_MISSING: declare the target platforms")
    _, attestation_problems = _attestation(checklist, "publish_settings")
    publish_blockers.extend(attestation_problems)
    steps.append({"step": "publish_settings", "ok": not publish_blockers,
                  "blockers": publish_blockers,
                  "evidence": {"title": title or None, "cover_copy": cover_copy or None,
                               "hook_formula": hook_formula,
                               "ai_content_label": label,
                               "platforms": selected},
                  "attestation": checklist.get("attestations", {}).get("publish_settings")
                  if isinstance(checklist.get("attestations"), dict) else None})

    blockers = [f"{item['step']}: {blocker}" for item in steps for blocker in item["blockers"]]
    inputs = {
        "checklist_sha256": _sha(project / CHECKLIST_REL),
        "brief_sha256": _sha(project / BRIEF_REL),
        "script_sha256": _sha(project / script_source) if script_source else None,
        "claims_sha256": _sha(project / CLAIMS_REL),
        "assets_sha256": _sha(project / ASSETS_REL),
        "wordlist_sha256": _sha(repo_root / WORDLIST_REL),
        "platforms": selected,
    }
    input_sha256 = hashlib.sha256(
        json.dumps(inputs, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    ok = all(step["ok"] for step in steps)
    return {
        "schema": SCHEMA,
        "project": project.name,
        "checked_at": date.today().isoformat(),
        "state": "PASS" if ok else "FAIL",
        "ok": ok,
        "steps": steps,
        "step_summary": {step["step"]: step["ok"] for step in steps},
        "blockers": blockers,
        "wordlist": wordlist_info,
        "ai_content_label": label,
        "platforms": selected,
        "inputs": inputs,
        "input_sha256": input_sha256,
        "checklist_present": bool(checklist),
        "production_ready": False,
        "publish_authorized": False,
        "note": ("Independent pre-publication compliance gate; a PASS is a "
                 "checklist result, not publication authorization."),
    }


def _sha(path: Path) -> Optional[str]:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def write_receipt(project: "str | Path", report: Dict[str, Any]) -> Path:
    project = Path(project)
    target = project / "receipts" / "compliance-gate.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = dict(report)
    payload["recorded_by"] = "scripts/compliance_check.py"
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                      encoding="utf-8", newline="\n")
    return target


__all__ = ["SCHEMA", "STEPS", "AI_LABEL_VALUES", "CHECKLIST_REL", "compliance_scope",
           "evaluate", "write_receipt"]
