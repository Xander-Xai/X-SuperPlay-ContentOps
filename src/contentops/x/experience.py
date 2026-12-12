"""Interaction-to-creation writing experience, stored locally only.

This module owns the *learning* half of the X loop, separate from the
interaction decision (``REPLY_DRAFT`` / ``OBSERVE`` / ``SKIP``) owned by the
Growth Operator Skill. It turns one observed case into a reusable writing
mechanism, merges repeats instead of growing new rules, and returns the
experiences worth applying to the next original draft.

Boundaries, all enforced here:

* Records are written to an operator-supplied private directory. Paths inside
  the repository are refused unless they are under ``.local/`` (gitignored),
  so real observations never reach public Git by accident.
* A supplied post's full text is hashed and dropped. Only the digest, the
  derived labels and the reviewer's own words are stored.
* Nothing is fetched, posted, liked or followed. There is no network client and
  no platform action in this module.
* Missing observations stay ``unknown``. A single case is never a verified
  result, and ``self_supported`` requires a real published status URL.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

LEDGER_SCHEMA = "contentops.x-experience-ledger/v1"
CASE_SCHEMA = "contentops.x-learning-case/v1"
EXPERIENCE_SCHEMA = "contentops.x-writing-experience/v1"
RETRIEVAL_SCHEMA = "contentops.x-experience-retrieval/v1"
APPLICATION_SCHEMA = "contentops.x-experience-application/v1"
STATUS_SCHEMA = "contentops.x-experience-status/v1"

CASES_FILE = "learning-cases.jsonl"
EXPERIENCES_FILE = "writing-experiences.json"
DIGEST_FILE = "experience-digest.md"
RETRIEVALS_FILE = "retrieval-receipts.jsonl"
APPLICATIONS_FILE = "application-receipts.jsonl"

#: The eight analysis dimensions. They are an observation lens, not a form and
#: not a score; an Agent fills only the dimensions that genuinely explain a
#: mechanism and marks the rest unknown.
DIMENSIONS: Dict[str, Dict[str, Any]] = {
    "D01": {"name": "topic and market", "elements": (
        "hot_topic", "reader_pain", "target_audience", "information_gap", "timeliness")},
    "D02": {"name": "hook design", "elements": (
        "counterintuitive", "number_impact", "suspense", "emotion_entry", "value_promise")},
    "D03": {"name": "writing style", "elements": (
        "colloquial", "personal_signature", "emotional_intensity", "humor_irony",
        "expertise_plainness")},
    "D04": {"name": "content structure", "elements": (
        "paragraphs_layout", "narrative_order", "information_density", "argument_logic",
        "ending_design")},
    "D05": {"name": "writing angle", "elements": (
        "technical_mechanism", "business_value", "personal_experience", "critique_reflection",
        "life_social_observation")},
    "D06": {"name": "psychology and spread", "elements": (
        "identity", "emotional_resonance", "practical_value", "cognitive_conflict",
        "share_motive")},
    "D07": {"name": "content format", "elements": (
        "text_only", "image_text", "video", "long_thread", "external_link")},
    "D08": {"name": "environment and feedback", "elements": (
        "author_influence", "posting_time", "exposure_engagement", "comment_demand",
        "deviation_from_baseline")},
}

EVIDENCE_STAGES = ("external_observed", "hypothesis", "self_supported", "insufficient", "paused")
SOURCE_KINDS = ("third_party_post", "own_post_comment", "own_reply", "peer_post",
                "screenshot_batch", "search_result")
CHANNELS = ("search", "lists", "hotspot", "timeline", "relationship", "own_post",
            "editorial_inbox", "other")
APPLIES_KEYS = ("audience", "topics", "languages", "purposes")
LANGUAGES = ("zh", "en", "mixed", "any")

_STATUS_URL = re.compile(r"^https://(?:x|twitter)\.com/[A-Za-z0-9_]{1,15}/status/\d+$")
_SLUG = re.compile(r"^[a-z0-9][a-z0-9._:-]{0,79}$")
#: Accepted as input and immediately hashed, never written to disk.
_INPUT_ONLY_KEYS = {"source_text"}
#: Never accepted at all: a raw copy or an identity does not belong in the ledger.
_FORBIDDEN_KEYS = {"raw_text", "text", "handle", "author_handle", "copy"}


class LedgerBlocked(Exception):
    """The ledger cannot act, and this is the named reason."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"[{code}] {detail}")
        self.code = code
        self.detail = detail


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _normalize(text: str) -> str:
    return " ".join(str(text or "").split()).strip().lower()


def _write_atomic(path: Path, content: str) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(content, encoding="utf-8", newline="\n")
    temporary.replace(path)


def _append_jsonl(path: Path, record: Dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def resolve_directory(directory: Path) -> Path:
    """Resolve the data directory and refuse public repository locations."""
    resolved = Path(directory).expanduser().resolve()
    root = _repo_root()
    try:
        relative = resolved.relative_to(root)
    except ValueError:
        return resolved
    if not relative.parts or relative.parts[0] != ".local":
        raise LedgerBlocked(
            "PRIVATE_LOCATION_REQUIRED",
            f"{resolved} is inside the repository; use .local/ or a directory outside it")
    return resolved


def init(directory: Path) -> Dict[str, Any]:
    """Create the ledger files once; never overwrite existing records."""
    directory = resolve_directory(directory)
    directory.mkdir(parents=True, exist_ok=True)
    created, preserved = [], []
    for name in (CASES_FILE, EXPERIENCES_FILE, RETRIEVALS_FILE, APPLICATIONS_FILE):
        path = directory / name
        if path.exists():
            preserved.append(name)
            continue
        content = "" if name.endswith(".jsonl") else json.dumps(
            {"schema": LEDGER_SCHEMA, "experiences": []}, ensure_ascii=False, indent=2) + "\n"
        _write_atomic(path, content)
        created.append(name)
    digest = directory / DIGEST_FILE
    if digest.exists():
        preserved.append(DIGEST_FILE)
    else:
        _write_atomic(digest, _digest_text([]))
        created.append(DIGEST_FILE)
    return {"schema": STATUS_SCHEMA, "status": "READY", "directory": str(directory),
            "created": created, "existing_preserved": preserved}


def _load_experiences(directory: Path) -> Dict[str, Any]:
    path = directory / EXPERIENCES_FILE
    if not path.is_file():
        raise LedgerBlocked("LEDGER_MISSING", f"{path} does not exist; run init first")
    document = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict) or document.get("schema") != LEDGER_SCHEMA:
        raise LedgerBlocked("LEDGER_SCHEMA", f"{path} is not {LEDGER_SCHEMA}")
    experiences = document.get("experiences")
    if not isinstance(experiences, list):
        raise LedgerBlocked("LEDGER_SCHEMA", f"{path} has no experiences list")
    return document


def _save_experiences(directory: Path, document: Dict[str, Any]) -> None:
    _write_atomic(directory / EXPERIENCES_FILE,
                  json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def _load_cases(directory: Path) -> List[Dict[str, Any]]:
    path = directory / CASES_FILE
    if not path.is_file():
        raise LedgerBlocked("LEDGER_MISSING", f"{path} does not exist; run init first")
    cases = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            cases.append(json.loads(line))
    return cases


def _validate_case(payload: Dict[str, Any]) -> Dict[str, Any]:
    if payload.get("schema") not in (None, CASE_SCHEMA):
        raise LedgerBlocked("CASE_SCHEMA", f"schema must be {CASE_SCHEMA}")
    for key in ("observed_at", "channel", "source_kind", "language", "topic",
                "mechanism", "dimensions"):
        if not str(payload.get(key) or "").strip():
            raise LedgerBlocked("CASE_FIELD", f"missing required field: {key}")
    if payload["channel"] not in CHANNELS:
        raise LedgerBlocked("CASE_FIELD", f"channel must be one of {', '.join(CHANNELS)}")
    if payload["source_kind"] not in SOURCE_KINDS:
        raise LedgerBlocked("CASE_FIELD",
                            f"source_kind must be one of {', '.join(SOURCE_KINDS)}")
    if payload["language"] not in LANGUAGES:
        raise LedgerBlocked("CASE_FIELD", f"language must be one of {', '.join(LANGUAGES)}")
    dimensions = payload["dimensions"]
    if not isinstance(dimensions, dict) or set(dimensions) != set(DIMENSIONS):
        raise LedgerBlocked("CASE_DIMENSIONS",
                            "dimensions must contain exactly " + ", ".join(DIMENSIONS))
    labels_total = 0
    for name, value in dimensions.items():
        if not isinstance(value, dict):
            raise LedgerBlocked("CASE_DIMENSIONS", f"{name} must be an object")
        labels = value.get("labels", [])
        unknown = value.get("unknown", False)
        if not isinstance(labels, list) or len(labels) > 6:
            raise LedgerBlocked("CASE_DIMENSIONS", f"{name}.labels must be a list of <=6 items")
        if not isinstance(unknown, bool):
            raise LedgerBlocked("CASE_DIMENSIONS", f"{name}.unknown must be true or false")
        if not labels and not unknown:
            raise LedgerBlocked("CASE_DIMENSIONS",
                                f"{name} needs at least one label or unknown=true")
        for label in labels:
            if not isinstance(label, str) or not _normalize(label) or len(label) > 40:
                raise LedgerBlocked("CASE_DIMENSIONS",
                                    f"{name} has an empty, non-string or oversized label")
        note = value.get("note", "")
        if note and (not isinstance(note, str) or len(note) > 300):
            raise LedgerBlocked("CASE_DIMENSIONS", f"{name}.note must be a short string")
        labels_total += len(labels)
    if not labels_total:
        raise LedgerBlocked("CASE_DIMENSIONS", "every dimension is unknown; nothing to learn")
    if len(str(payload["mechanism"])) > 500:
        raise LedgerBlocked("CASE_FIELD", "mechanism must be <=500 characters")
    for key in _FORBIDDEN_KEYS:
        if key in payload:
            raise LedgerBlocked("CASE_PRIVACY", f"{key} is not stored; pass source_text only")
    if not str(payload.get("source_text") or "").strip():
        raise LedgerBlocked("CASE_FIELD", "source_text is required to deduplicate the case")
    url = str(payload.get("source_url") or "").strip()
    if url and not url.startswith("https://"):
        raise LedgerBlocked("CASE_FIELD", "source_url must be https")
    performance = payload.get("relative_performance") or {"state": "unknown"}
    if not isinstance(performance, dict) or performance.get("state") not in (
            "unknown", "exploratory", "baseline_available"):
        raise LedgerBlocked("CASE_FIELD",
                            "relative_performance.state must be unknown, exploratory or baseline_available")
    return payload


def record_case(directory: Path, payload: Dict[str, Any], *, reviewer: str,
                confirmed: bool) -> Dict[str, Any]:
    """Record one observed case after dropping its raw text."""
    directory = resolve_directory(directory)
    if not confirmed:
        raise LedgerBlocked("CONFIRM_REQUIRED", "recording a case needs explicit confirmation")
    if not _normalize(reviewer):
        raise LedgerBlocked("REVIEWER_REQUIRED", "a named reviewer is required")
    _validate_case(payload)
    source_text = str(payload["source_text"])
    fingerprint = _sha256(_normalize(source_text))
    observed_at = str(payload["observed_at"]).strip()
    day = observed_at[:10]
    case_id = "XC-" + _sha256(fingerprint + day)[:12]
    existing = {case["case_id"]: case for case in _load_cases(directory)}
    if case_id in existing:
        return {"schema": STATUS_SCHEMA, "status": "DUPLICATE", "case_id": case_id,
                "detail": "same post already recorded for this observation day",
                "raw_text_stored": False}
    record = {
        "schema": CASE_SCHEMA,
        "case_id": case_id,
        "observed_at": observed_at,
        "channel": payload["channel"],
        "source_kind": payload["source_kind"],
        "language": payload["language"],
        "topic": _normalize(payload["topic"]).replace(" ", "-"),
        "source_url": str(payload.get("source_url") or "").strip() or None,
        "source_sha256": fingerprint,
        "relative_performance": payload.get("relative_performance") or {"state": "unknown"},
        "dimensions": {name: {
            "labels": [str(label).strip() for label in value.get("labels", [])],
            "unknown": bool(value.get("unknown", False)),
            "note": str(value.get("note", "")).strip(),
        } for name, value in payload["dimensions"].items()},
        "mechanism": str(payload["mechanism"]).strip(),
        "transfer": str(payload.get("transfer") or "").strip(),
        "anti_pattern": bool(payload.get("anti_pattern", False)),
        "rights_note": str(payload.get("rights_note") or "unknown").strip(),
        "reviewer": reviewer.strip(),
        "recorded_at": _now(),
    }
    _append_jsonl(directory / CASES_FILE, record)
    return {"schema": STATUS_SCHEMA, "status": "RECORDED", "case_id": case_id,
            "unknown_dimensions": [name for name, value in record["dimensions"].items()
                                   if value["unknown"]],
            "raw_text_stored": False}


def _validate_experience(payload: Dict[str, Any], case_ids: Iterable[str]) -> str:
    if payload.get("schema") not in (None, EXPERIENCE_SCHEMA):
        raise LedgerBlocked("EXPERIENCE_SCHEMA", f"schema must be {EXPERIENCE_SCHEMA}")
    key = _normalize(payload.get("mechanism_key") or "")
    if not _SLUG.match(key):
        raise LedgerBlocked("EXPERIENCE_FIELD",
                            "mechanism_key must be a lowercase slug (a-z 0-9 . _ : -)")
    for field in ("statement", "transfer", "boundary"):
        value = payload.get(field)
        if not isinstance(value, str) or not value.strip():
            raise LedgerBlocked("EXPERIENCE_FIELD", f"missing required field: {field}")
        if len(value) > 800:
            raise LedgerBlocked("EXPERIENCE_FIELD", f"{field} must be <=800 characters")
    applies = payload.get("applies_to")
    if not isinstance(applies, dict) or set(applies) != set(APPLIES_KEYS):
        raise LedgerBlocked("EXPERIENCE_FIELD", "applies_to must contain " + ", ".join(APPLIES_KEYS))
    for name, values in applies.items():
        if not isinstance(values, list) or not values:
            raise LedgerBlocked("EXPERIENCE_FIELD", f"applies_to.{name} must be a non-empty list")
        if any(not isinstance(item, str) or not _normalize(item) or len(item) > 60
               for item in values):
            raise LedgerBlocked("EXPERIENCE_FIELD", f"applies_to.{name} has an invalid item")
        if name == "languages" and any(item not in LANGUAGES for item in values):
            raise LedgerBlocked("EXPERIENCE_FIELD",
                                f"applies_to.languages must use {', '.join(LANGUAGES)}")
    stage = payload.get("evidence_stage")
    if stage not in EVIDENCE_STAGES:
        raise LedgerBlocked("EXPERIENCE_FIELD",
                            f"evidence_stage must be one of {', '.join(EVIDENCE_STAGES)}")
    known_cases = set(case_ids)
    selected = payload.get("case_ids") or []
    if not isinstance(selected, list) or any(not isinstance(item, str) for item in selected):
        raise LedgerBlocked("EXPERIENCE_FIELD", "case_ids must be a list of case IDs")
    unknown = sorted(set(selected) - known_cases)
    if unknown:
        raise LedgerBlocked("EXPERIENCE_FIELD", "unknown case IDs: " + ", ".join(unknown))
    if stage == "external_observed" and not selected:
        raise LedgerBlocked("EXPERIENCE_FIELD",
                            "external_observed needs at least one observed case")
    if stage == "self_supported":
        publications = payload.get("publications") or []
        if not publications or not all(
                isinstance(item, dict) and _STATUS_URL.match(str(item.get("status_url") or ""))
                for item in publications):
            raise LedgerBlocked("EXPERIENCE_FIELD",
                                "self_supported requires at least one real published status URL")
    return key


def _experience_id(key: str) -> str:
    return "XE-" + _sha256(key)[:8]


def record_experience(directory: Path, payload: Dict[str, Any], *, reviewer: str,
                      confirmed: bool) -> Dict[str, Any]:
    """Create or merge one writing experience; repeats never add a new rule."""
    directory = resolve_directory(directory)
    if not confirmed:
        raise LedgerBlocked("CONFIRM_REQUIRED", "recording an experience needs explicit confirmation")
    if not _normalize(reviewer):
        raise LedgerBlocked("REVIEWER_REQUIRED", "a named reviewer is required")
    case_ids = {case["case_id"] for case in _load_cases(directory)}
    key = _validate_experience(payload, case_ids)
    document = _load_experiences(directory)
    experiences = document["experiences"]
    ident = _experience_id(key)
    existing = next((item for item in experiences if item["experience_id"] == ident), None)
    at = _now()
    if existing is None:
        record = {
            "schema": EXPERIENCE_SCHEMA,
            "experience_id": ident,
            "mechanism_key": key,
            "statement": payload["statement"].strip(),
            "applies_to": {name: [_normalize(item).replace(" ", "-")
                                  for item in payload["applies_to"][name]]
                           for name in APPLIES_KEYS},
            "transfer": payload["transfer"].strip(),
            "boundary": payload["boundary"].strip(),
            "evidence_stage": payload["evidence_stage"],
            "case_ids": sorted(set(payload.get("case_ids") or [])),
            "publications": [dict(item) for item in payload.get("publications") or []],
            "note": str(payload.get("note") or "").strip(),
            "created_at": at,
            "updated_at": at,
            "history": [{"at": at, "action": "created", "reviewer": reviewer.strip(),
                         "note": str(payload.get("note") or "").strip()}],
        }
        experiences.append(record)
        _save_experiences(directory, document)
        _write_atomic(directory / DIGEST_FILE, _digest_text(experiences))
        return {"schema": STATUS_SCHEMA, "status": "CREATED", "experience_id": ident,
                "mechanism_key": key}
    merged_cases = sorted(set(existing["case_ids"]) | set(payload.get("case_ids") or []))
    existing["case_ids"] = merged_cases
    changed = ["case_ids"]
    for field in ("statement", "transfer", "boundary"):
        if not str(existing.get(field) or "").strip():
            existing[field] = payload[field].strip()
            changed.append(field)
    if payload["evidence_stage"] != existing["evidence_stage"]:
        _ensure_stage_allowed(existing, payload["evidence_stage"])
        existing["evidence_stage"] = payload["evidence_stage"]
        changed.append("evidence_stage")
    existing["updated_at"] = at
    existing.setdefault("history", []).append(
        {"at": at, "action": "merged", "reviewer": reviewer.strip(),
         "note": str(payload.get("note") or "").strip(), "changed": changed})
    _save_experiences(directory, document)
    _write_atomic(directory / DIGEST_FILE, _digest_text(experiences))
    return {"schema": STATUS_SCHEMA, "status": "MERGED", "experience_id": ident,
            "mechanism_key": key, "changed": changed, "case_count": len(merged_cases)}


def _ensure_stage_allowed(experience: Dict[str, Any], stage: str) -> None:
    if stage not in EVIDENCE_STAGES:
        raise LedgerBlocked("EXPERIENCE_FIELD",
                            f"evidence_stage must be one of {', '.join(EVIDENCE_STAGES)}")
    if stage == "self_supported":
        publications = experience.get("publications") or []
        if not any(_STATUS_URL.match(str(item.get("status_url") or "")) for item in publications):
            raise LedgerBlocked(
                "EVIDENCE_INSUFFICIENT",
                "self_supported needs a real published status URL linked to this experience")


def set_stage(directory: Path, experience_id: str, stage: str, *, note: str,
              reviewer: str, confirmed: bool) -> Dict[str, Any]:
    """Move an experience between evidence stages, keeping its history."""
    directory = resolve_directory(directory)
    if not confirmed:
        raise LedgerBlocked("CONFIRM_REQUIRED", "changing an evidence stage needs confirmation")
    if not _normalize(reviewer) or not _normalize(note):
        raise LedgerBlocked("REVIEWER_REQUIRED", "a named reviewer and a reason are required")
    document = _load_experiences(directory)
    experience = next((item for item in document["experiences"]
                       if item["experience_id"] == experience_id), None)
    if experience is None:
        raise LedgerBlocked("EXPERIENCE_MISSING", experience_id)
    _ensure_stage_allowed(experience, stage)
    previous = experience["evidence_stage"]
    if previous == stage:
        return {"schema": STATUS_SCHEMA, "status": "UNCHANGED",
                "experience_id": experience_id, "evidence_stage": stage}
    experience["evidence_stage"] = stage
    experience["updated_at"] = _now()
    experience.setdefault("history", []).append(
        {"at": experience["updated_at"], "action": "stage", "reviewer": reviewer.strip(),
         "note": note.strip(), "from": previous, "to": stage})
    _save_experiences(directory, document)
    _write_atomic(directory / DIGEST_FILE, _digest_text(document["experiences"]))
    return {"schema": STATUS_SCHEMA, "status": "STAGE_UPDATED", "experience_id": experience_id,
            "from": previous, "to": stage}


def link_publication(directory: Path, experience_id: str, *, content_id: str,
                     status_url: str, experiment_variable: str, reviewer: str,
                     confirmed: bool) -> Dict[str, Any]:
    """Attach one real published post to the mechanism it tested."""
    directory = resolve_directory(directory)
    if not confirmed:
        raise LedgerBlocked("CONFIRM_REQUIRED", "linking a publication needs confirmation")
    if not _normalize(reviewer) or not _normalize(content_id):
        raise LedgerBlocked("REVIEWER_REQUIRED", "a named reviewer and content_id are required")
    url = str(status_url or "").strip()
    if not _STATUS_URL.match(url):
        raise LedgerBlocked("URL_NOT_STATUS",
                            "a real https://x.com/<handle>/status/<digits> URL is required")
    variable = str(experiment_variable or "").strip()
    if not _normalize(variable):
        raise LedgerBlocked("EXPERIMENT_REQUIRED",
                            "record the one mechanism/variable this post tested")
    document = _load_experiences(directory)
    experience = next((item for item in document["experiences"]
                       if item["experience_id"] == experience_id), None)
    if experience is None:
        raise LedgerBlocked("EXPERIENCE_MISSING", experience_id)
    if any(item.get("content_id") == content_id for item in experience.get("publications", [])):
        return {"schema": STATUS_SCHEMA, "status": "DUPLICATE", "experience_id": experience_id,
                "content_id": content_id}
    at = _now()
    experience.setdefault("publications", []).append(
        {"content_id": content_id.strip(), "status_url": url,
         "experiment_variable": variable, "linked_at": at, "reviewer": reviewer.strip()})
    experience["updated_at"] = at
    experience.setdefault("history", []).append(
        {"at": at, "action": "publication", "reviewer": reviewer.strip(),
         "note": content_id.strip()})
    _save_experiences(directory, document)
    _write_atomic(directory / DIGEST_FILE, _digest_text(document["experiences"]))
    return {"schema": STATUS_SCHEMA, "status": "LINKED", "experience_id": experience_id,
            "content_id": content_id.strip(), "publication_count": len(experience["publications"])}


def _score(experience: Dict[str, Any], query: Dict[str, str]) -> Dict[str, Any]:
    applies = experience["applies_to"]
    matched: List[str] = []
    score = 0

    def hit(values: List[str], wanted: str) -> bool:
        return any(value == "any" or value == wanted or wanted in value
                   for value in values if value)

    if query["topic"] and hit(applies["topics"], query["topic"]):
        score += 3
        matched.append("topic")
    if query["audience"] and hit(applies["audience"], query["audience"]):
        score += 2
        matched.append("audience")
    if query["language"] and hit(applies["languages"], query["language"]):
        score += 2
        matched.append("language")
    if query["purpose"] and hit(applies["purposes"], query["purpose"]):
        score += 2
        matched.append("purpose")
    score += {"self_supported": 3, "external_observed": 2, "hypothesis": 2,
              "insufficient": 0, "paused": -5}.get(experience["evidence_stage"], 0)
    return {"score": score, "matched": matched}


def search(directory: Path, *, topic: str = "", audience: str = "", language: str = "",
           purpose: str = "", limit: int = 3,
           include_paused: bool = False) -> Dict[str, Any]:
    """Return the most relevant experiences, or an honest NO_MATCH."""
    directory = resolve_directory(directory)
    query = {name: _normalize(value).replace(" ", "-")
             for name, value in (("topic", topic), ("audience", audience),
                                 ("language", language), ("purpose", purpose))}
    if not any(query.values()):
        raise LedgerBlocked("QUERY_REQUIRED", "give at least one of topic, audience, language, purpose")
    document = _load_experiences(directory)
    results = []
    for experience in document["experiences"]:
        if experience["evidence_stage"] == "paused" and not include_paused:
            continue
        scored = _score(experience, query)
        if not scored["matched"]:
            continue
        results.append({
            "experience_id": experience["experience_id"],
            "mechanism_key": experience["mechanism_key"],
            "statement": experience["statement"],
            "transfer": experience["transfer"],
            "boundary": experience["boundary"],
            "evidence_stage": experience["evidence_stage"],
            "applies_to": experience["applies_to"],
            "publications": len(experience.get("publications") or []),
            "matched_on": scored["matched"],
            "score": scored["score"],
        })
    results.sort(key=lambda item: (-item["score"], item["experience_id"]))
    selected = results[:max(1, min(int(limit), 10))]
    status = "MATCH" if selected else "NO_MATCH"
    receipt = {
        "schema": RETRIEVAL_SCHEMA,
        "at": _now(),
        "query": {name: value for name, value in query.items() if value},
        "status": status,
        "returned": [item["experience_id"] for item in selected],
        "ledger_sha256": _sha256((directory / EXPERIENCES_FILE).read_text(encoding="utf-8")),
    }
    _append_jsonl(directory / RETRIEVALS_FILE, receipt)
    return {"schema": STATUS_SCHEMA, "status": status, "query": receipt["query"],
            "experiences": selected,
            "note": ("No stored experience matches; draft from verified input without "
                     "inventing a lesson." if status == "NO_MATCH" else
                     "Apply at most one primary mechanism and say which one.")}


def _load_applications(directory: Path) -> List[Dict[str, Any]]:
    path = directory / APPLICATIONS_FILE
    if not path.is_file():
        raise LedgerBlocked("LEDGER_MISSING", f"{path} does not exist; run init first")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def record_application(directory: Path, payload: Dict[str, Any], *, reviewer: str,
                       confirmed: bool) -> Dict[str, Any]:
    """Record that one original draft actually used a retrieved experience.

    The receipt is the verifiable link between retrieval and creation: it names
    the experience, the draft it was transferred into, the query that retrieved
    it, and why it fit. It does not publish, score or judge the draft.
    """
    directory = resolve_directory(directory)
    if not confirmed:
        raise LedgerBlocked("CONFIRM_REQUIRED", "recording an application needs confirmation")
    if not _normalize(reviewer):
        raise LedgerBlocked("REVIEWER_REQUIRED", "a named reviewer is required")
    if payload.get("schema") not in (None, APPLICATION_SCHEMA):
        raise LedgerBlocked("APPLICATION_SCHEMA", f"schema must be {APPLICATION_SCHEMA}")
    experience_id = str(payload.get("experience_id") or "").strip()
    applied_note = str(payload.get("applied_note") or "").strip()
    purpose = str(payload.get("purpose") or "").strip()
    content_id = str(payload.get("content_id") or "").strip()
    if not experience_id:
        raise LedgerBlocked("APPLICATION_FIELD", "experience_id is required")
    if not applied_note or len(applied_note) > 600:
        raise LedgerBlocked("APPLICATION_FIELD",
                            "applied_note must say how the draft used the experience (<=600 chars)")
    query = payload.get("query") or {}
    if not isinstance(query, dict):
        raise LedgerBlocked("APPLICATION_FIELD", "query must be an object")
    normalized_query = {name: _normalize(query.get(name)).replace(" ", "-")
                        for name in ("topic", "audience", "language", "purpose")}
    if not any(normalized_query.values()):
        raise LedgerBlocked("APPLICATION_FIELD",
                            "query needs at least one of topic, audience, language, purpose")
    document = _load_experiences(directory)
    experience = next((item for item in document["experiences"]
                       if item["experience_id"] == experience_id), None)
    if experience is None:
        raise LedgerBlocked("EXPERIENCE_MISSING", experience_id)
    if content_id and any(
            item.get("content_id") == content_id and item.get("experience_id") == experience_id
            for item in _load_applications(directory)):
        return {"schema": STATUS_SCHEMA, "status": "DUPLICATE", "experience_id": experience_id,
                "content_id": content_id}
    at = _now()
    ident = "XA-" + _sha256(experience_id + "|" + content_id + "|" + at)[:12]
    receipt = {
        "schema": APPLICATION_SCHEMA,
        "application_id": ident,
        "experience_id": experience_id,
        "mechanism_key": experience["mechanism_key"],
        "content_id": content_id or None,
        "purpose": purpose or None,
        "applied_note": applied_note,
        "query": {name: value for name, value in normalized_query.items() if value},
        "reviewer": reviewer.strip(),
        "at": at,
    }
    _append_jsonl(directory / APPLICATIONS_FILE, receipt)
    return {"schema": STATUS_SCHEMA, "status": "APPLIED", "application_id": ident,
            "experience_id": experience_id, "content_id": content_id or None}


def _digest_text(experiences: List[Dict[str, Any]]) -> str:
    lines = [
        "# X writing experience digest (local, private)",
        "",
        "> Generated from the local ledger. No third-party full text, handle or raw",
        "> metric dump is stored here. A stage is a claim about evidence, not reach.",
        "",
        "Read this before an original draft. Apply at most one primary mechanism and",
        "state which experience was used and why it fits.",
        "",
    ]
    if not experiences:
        lines += ["No experience recorded yet.", ""]
        return "\n".join(lines) + "\n"
    order = {stage: index for index, stage in enumerate(EVIDENCE_STAGES)}
    for experience in sorted(experiences, key=lambda item: (
            order.get(item["evidence_stage"], 99), item["experience_id"])):
        applies = experience["applies_to"]
        lines += [
            f"## {experience['experience_id']} — {experience['mechanism_key']}",
            "",
            f"- Stage: `{experience['evidence_stage']}`; cases: {len(experience['case_ids'])}; "
            f"publications: {len(experience.get('publications') or [])}",
            f"- Applies to: topics={', '.join(applies['topics'])}; "
            f"audience={', '.join(applies['audience'])}; "
            f"languages={', '.join(applies['languages'])}; "
            f"purposes={', '.join(applies['purposes'])}",
            f"- Mechanism: {experience['statement']}",
            f"- Transfer: {experience['transfer']}",
            f"- Boundary / counter-evidence: {experience['boundary']}",
            "",
        ]
    return "\n".join(lines) + "\n"


def digest(directory: Path) -> Dict[str, Any]:
    """Regenerate the human/Agent-readable digest from the JSON ledger."""
    directory = resolve_directory(directory)
    document = _load_experiences(directory)
    _write_atomic(directory / DIGEST_FILE, _digest_text(document["experiences"]))
    return {"schema": STATUS_SCHEMA, "status": "READY",
            "path": str(directory / DIGEST_FILE),
            "experience_count": len(document["experiences"])}


def verify(directory: Path) -> Dict[str, Any]:
    """Read the ledger back from disk and report what is actually stored."""
    directory = resolve_directory(directory)
    document = _load_experiences(directory)
    cases = _load_cases(directory)
    applications = _load_applications(directory)
    case_ids = {case["case_id"] for case in cases}
    experience_ids = {experience["experience_id"] for experience in document["experiences"]}
    problems: List[str] = []
    seen_keys = set()
    publication_urls = 0
    for experience in document["experiences"]:
        if experience["mechanism_key"] in seen_keys:
            problems.append("duplicate mechanism_key: " + experience["mechanism_key"])
        seen_keys.add(experience["mechanism_key"])
        missing = sorted(set(experience["case_ids"]) - case_ids)
        if missing:
            problems.append(f"{experience['experience_id']} references missing cases: "
                            + ", ".join(missing))
        publication_urls += sum(1 for item in experience.get("publications") or []
                                if _STATUS_URL.match(str(item.get("status_url") or "")))
    for case in cases:
        for key in _FORBIDDEN_KEYS | _INPUT_ONLY_KEYS:
            if key in case:
                problems.append(f"{case['case_id']} stores forbidden field {key}")
    for application in applications:
        if application.get("experience_id") not in experience_ids:
            problems.append(f"{application.get('application_id')} references missing experience: "
                            + str(application.get("experience_id")))
    files = {}
    for name in (CASES_FILE, EXPERIENCES_FILE, DIGEST_FILE, APPLICATIONS_FILE):
        path = directory / name
        files[name] = _sha256(path.read_text(encoding="utf-8")) if path.exists() else None
    return {
        "schema": STATUS_SCHEMA,
        "status": "VERIFIED" if not problems else "PROBLEMS",
        "directory": str(directory),
        "case_count": len(cases),
        "experience_count": len(document["experiences"]),
        "application_count": len(applications),
        "evidence_stages": {stage: sum(1 for item in document["experiences"]
                                       if item["evidence_stage"] == stage)
                            for stage in EVIDENCE_STAGES},
        "publications_with_status_url": publication_urls,
        "raw_text_stored": False,
        "files": files,
        "problems": problems,
    }
