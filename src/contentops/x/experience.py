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
  result, and ``self_supported`` needs several comparable own posts whose
  same-age metrics were actually recorded - a well-formed status URL only
  proves that a string looks like a URL.
* Every mutating call takes one cross-process ledger lock. Two Coding Agents
  may work at once; neither may lose the other's write.
* Retrieval orders by applicability first and evidence grade second, so a
  mature but unrelated experience never displaces a highly relevant hypothesis.
  A hypothesis is returned as ``EXPLORATORY_MECHANISM`` with its explicit limit,
  a paused experience as ``HISTORICAL_RESEARCH_ONLY`` (never positive advice).
* An application receipt freezes the evidence stage at application time and
  requires a ``boundary_check``; a later upgrade, pause or edit never rewrites
  that stored state.
"""

from __future__ import annotations

import contextlib
import csv
import hashlib
import json
import os
import re
import statistics
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional
from urllib.parse import urlsplit

LEDGER_SCHEMA = "contentops.x-experience-ledger/v1"
CASE_SCHEMA = "contentops.x-learning-case/v1"
EXPERIENCE_SCHEMA = "contentops.x-writing-experience/v1"
RETRIEVAL_SCHEMA = "contentops.x-experience-retrieval/v1"
APPLICATION_SCHEMA = "contentops.x-experience-application/v1"
FEEDBACK_SCHEMA = "contentops.x-experience-feedback/v1"
STATUS_SCHEMA = "contentops.x-experience-status/v1"

CASES_FILE = "learning-cases.jsonl"
EXPERIENCES_FILE = "writing-experiences.json"
DIGEST_FILE = "experience-digest.md"
RETRIEVALS_FILE = "retrieval-receipts.jsonl"
APPLICATIONS_FILE = "application-receipts.jsonl"
FEEDBACK_FILE = "feedback-receipts.jsonl"
LOCK_FILE = "ledger.lock"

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

#: Evidence semantics. They are claims about evidence, not a scoring meter:
#:
#: * ``external_observed`` - the mechanism was seen in an external case.
#: * ``hypothesis``        - proposed for the owner's account, not yet used.
#: * ``applied``           - used in an own original draft, not published.
#: * ``published``         - an own original post carrying it is published; no
#:   data verdict yet.
#: * ``self_supported``    - several comparable own posts' same-age data
#:   descriptively support it (initial support, not proof).
#: * ``insufficient``      - the evidence cannot support the claim.
#: * ``paused``            - suspended by the owner; never auto-revived.
EVIDENCE_STAGES = ("external_observed", "hypothesis", "applied", "published",
                   "self_supported", "insufficient", "paused")
#: A brand-new experience cannot already have been applied or published.
CREATION_STAGES = ("external_observed", "hypothesis", "insufficient")
#: An anti-pattern is research material; it is never a positive recommendation.
ANTI_PATTERN_STAGES = ("external_observed", "hypothesis", "insufficient", "paused")

#: Derived classification of the evidence behind a mechanism. This is a reading
#: aid, not a score. Applicability (topic, audience, language, purpose) is
#: always judged first; the grade only orders candidates whose applicability is
#: similar. It is deliberately not a global first sort key, so a mature but
#: unrelated experience can never displace a highly relevant hypothesis.
EVIDENCE_GRADE = {
    "self_supported": "mature_own_data",
    "published": "own_published_pending_data",
    "applied": "own_applied_unpublished",
    "external_observed": "external_observation_only",
    "hypothesis": "exploratory_hypothesis",
    "insufficient": "insufficient",
    "paused": "paused",
}
#: Secondary ranking among equally applicable experiences. Applicability comes
#: first; this only breaks ties and is never the primary key.
EVIDENCE_RANK = {
    "self_supported": 4,
    "published": 3,
    "applied": 2,
    "external_observed": 1,
    "hypothesis": 0,
    "insufficient": -1,
    "paused": -2,
}
#: A hypothesis is allowed as an exploratory writing mechanism, never as a
#: mature rule. This limit travels with every hypothesis row, digest entry and
#: application receipt, so the Agent cannot present a guess as own-data support.
HYPOTHESIS_LIMIT = (
    "Exploratory mechanism: not yet supported by the owner's own data; treat "
    "this application as an unverified experiment; it does not guarantee reach "
    "or engagement; do not present it as a mature writing rule.")

SOURCE_KINDS = ("third_party_post", "own_post_comment", "own_reply", "peer_post",
                "screenshot_batch", "search_result")
CHANNELS = ("search", "lists", "hotspot", "timeline", "relationship", "own_post",
            "editorial_inbox", "other")
APPLIES_KEYS = ("audience", "topics", "languages", "purposes")
LANGUAGES = ("zh", "en", "mixed", "any")
POST_FORMATS = ("text", "image", "video", "thread", "longform", "external-link")
SEARCH_FIELDS = ("topic", "audience", "language", "purpose", "post_format")
FEEDBACK_RULE = "same-account-organic-cohort/v1"

FEEDBACK_WINDOWS = ("T+24H", "T+72H", "T+7D")
#: The accepted observation age for each window, matching the existing
#: ``scripts/x_learning_loop.py`` contract. Reused, not re-invented.
FEEDBACK_AGE_HOURS = {"T+24H": (18, 36), "T+72H": (60, 84), "T+7D": (144, 192)}
PUBLISHED_STATES = {"published", "verified_published", "reported_published"}
ORIGINAL_MODES = {"original", "original_post", "post", "source_analysis",
                  "workflow_artifact", "general_interest"}

_STATUS_URL = re.compile(r"^https://(?:x|twitter)\.com/[A-Za-z0-9_]{1,15}/status/\d+$")
_SLUG = re.compile(r"^[a-z0-9][a-z0-9._:-]{0,79}$")
_CONTENT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")
#: Accepted as input and immediately hashed, never written to disk.
_INPUT_ONLY_KEYS = {"source_text"}
#: Never accepted at all: a raw copy or an identity does not belong in the ledger.
_FORBIDDEN_KEYS = {"raw_text", "text", "handle", "author_handle", "copy"}
#: An application names a draft; it never carries the draft's wording.
_FORBIDDEN_APPLICATION_KEYS = {"draft_text", "draft_copy", "raw_text", "text", "copy"}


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
        handle.flush()
        os.fsync(handle.fileno())


@contextlib.contextmanager
def _ledger_lock(directory: Path, timeout: float = 15.0, lock_name: str = LOCK_FILE):
    """One writer at a time across processes, using an OS file lock.

    Windows uses ``msvcrt.locking``; POSIX uses ``fcntl.flock``. Both are
    stdlib. The lock is executable protection, not advice to the operator; a
    second writer waits and then fails with ``LEDGER_BUSY`` instead of losing
    an update. The lock file itself contains one byte and no record.
    ``lock_name`` lets a sibling CSV (posts.csv) share the primitive without
    taking the experience-ledger lock.
    """
    if Path(lock_name).name != lock_name:
        raise LedgerBlocked("LEDGER_BUSY", "lock name must be a single file name")
    directory.mkdir(parents=True, exist_ok=True)
    lock_path = directory / lock_name
    handle = lock_path.open("a+b")
    try:
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b"\0")
            handle.flush()
        handle.seek(0)
        deadline = time.monotonic() + timeout
        while True:
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise LedgerBlocked(
                        "LEDGER_BUSY",
                        f"another writer holds {lock_path}; "
                        "retry after it finishes")
                time.sleep(0.05)
        try:
            yield
        finally:
            try:
                handle.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
    finally:
        handle.close()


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
            "inside the repository, use .local/ or an approved external private directory")
    return resolved


def init(directory: Path) -> Dict[str, Any]:
    """Create the ledger files once; never overwrite existing records."""
    directory = resolve_directory(directory)
    with _ledger_lock(directory):
        created, preserved = [], []
        for name in (CASES_FILE, EXPERIENCES_FILE, RETRIEVALS_FILE, APPLICATIONS_FILE,
                     FEEDBACK_FILE):
            path = directory / name
            if path.exists():
                preserved.append(name)
                continue
            content = "" if name.endswith(".jsonl") else json.dumps(
                {"schema": LEDGER_SCHEMA, "experiences": []}, ensure_ascii=False, indent=2) + "\n"
            _write_atomic(path, content)
            created.append(name)
        digest_path = directory / DIGEST_FILE
        if digest_path.exists():
            preserved.append(DIGEST_FILE)
        else:
            _write_atomic(digest_path, _digest_text([]))
            created.append(DIGEST_FILE)
    return {"schema": STATUS_SCHEMA, "status": "READY", "directory": str(directory),
            "created": created, "existing_preserved": preserved,
            "single_writer": True, "lock_file": LOCK_FILE}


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


def _read_jsonl(path: Path) -> List[Dict[str, Any]]:
    if not path.is_file():
        raise LedgerBlocked("LEDGER_MISSING", f"{path} does not exist; run init first")
    records = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise LedgerBlocked("RECORD_CORRUPT",
                                f"{path.name} line {number} is not valid JSON: {exc}")
        if not isinstance(record, dict):
            raise LedgerBlocked("RECORD_CORRUPT", f"{path.name} line {number} is not an object")
        records.append(record)
    return records


def _load_cases(directory: Path) -> List[Dict[str, Any]]:
    rows = _read_jsonl(directory / CASES_FILE)
    return [row for row in rows if row.get("observation_only") is not True]


def _load_retrievals(directory: Path) -> List[Dict[str, Any]]:
    return _read_jsonl(directory / RETRIEVALS_FILE)


def _load_applications(directory: Path) -> List[Dict[str, Any]]:
    return _read_jsonl(directory / APPLICATIONS_FILE)


def _load_feedback(directory: Path) -> List[Dict[str, Any]]:
    return _read_jsonl(directory / FEEDBACK_FILE)


def _keys(value, allowed, code):
    if not isinstance(value, dict) or set(value) - set(allowed):
        raise LedgerBlocked(code, "unrecognized or invalid fields are not stored")


def _utc(value):
    if not isinstance(value, str):
        raise LedgerBlocked("CASE_FIELD", "observation timestamp must include a timezone")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise LedgerBlocked("CASE_FIELD", "invalid observation timestamp") from exc
    if parsed.utcoffset() is None:
        raise LedgerBlocked("CASE_FIELD", "observation timestamp must include a timezone")
    return parsed.astimezone(timezone.utc)


def _case_status(url):
    if not isinstance(url, str):
        return None
    try:
        parsed = urlsplit(url)
    except ValueError:
        return None
    match = re.fullmatch(r"/([A-Za-z0-9_]{1,15})/status/([0-9]{1,25})/?", parsed.path)
    if parsed.scheme != "https" or parsed.netloc.lower() not in (
            "x.com", "twitter.com", "www.x.com", "www.twitter.com") or not match:
        return None
    return match[1].lower(), match[2]


def _verified_case_id(row):
    if row.get("identity_kind") == "status_id":
        return row.get("identity_sha256")
    status = _case_status(row.get("source_url"))
    return _sha256("status:" + status[1]) if status else None


def _relative_performance(payload):
    value = payload.get("relative_performance")
    if value is None:
        return {"state": "unknown"}
    _keys(value, ("state", "target", "samples", "selection"), "CASE_PERFORMANCE")
    state = value.get("state")
    if state not in ("unknown", "exploratory", "baseline_available"):
        raise LedgerBlocked("CASE_PERFORMANCE", "invalid relative performance state")
    if state != "baseline_available":
        if set(value) != {"state"}:
            raise LedgerBlocked("CASE_PERFORMANCE", "unknown/exploratory accepts only state")
        return {"state": state}

    insufficient = {"state": "exploratory", "reason": "COMPARABLE_BASELINE_UNPROVEN"}
    target, samples = value.get("target"), value.get("samples")
    if (not isinstance(target, dict) or not isinstance(samples, list)
            or not 2 <= len(samples) <= 100 or value.get("selection") != "consecutive"):
        return insufficient
    fields = ("status_url", "published_at", "observed_at", "metric", "value")
    identities = []
    for item in [target, *samples]:
        _keys(item, fields, "CASE_PERFORMANCE")
        identity = _case_status(item.get("status_url"))
        count = item.get("value")
        if (not identity or type(count) is not int or not 0 <= count <= 10**15
                or item.get("metric") not in ("impressions", "views", "likes", "replies", "reposts")):
            return insufficient
        age = (_utc(item.get("observed_at")) - _utc(item.get("published_at"))).total_seconds() / 3600
        window = next((name for name, bounds in FEEDBACK_AGE_HOURS.items()
                       if bounds[0] <= age <= bounds[1]), None)
        if window is None:
            return insufficient
        identities.append((identity, window))
    author, target_id = identities[0][0]
    window = identities[0][1]
    if (_case_status(payload.get("source_url")) != (author, target_id)
            or _utc(target["observed_at"]) != _utc(payload["observed_at"])
            or len({ident[1] for ident, _ in identities}) != len(identities)
            or any(ident[0] != author or band != window for ident, band in identities)
            or any(item["metric"] != target["metric"] for item in samples)):
        return insufficient
    median = statistics.median(item["value"] for item in samples)
    if median <= 0:
        return insufficient
    return {"state": "baseline_available", "window": window, "metric": target["metric"],
            "selection": "reviewer_attested_consecutive", "target_value": target["value"],
            "baseline_median": median, "ratio": target["value"] / median,
            "provenance": "reviewer_supplied_not_platform_verified",
            "sample_evidence": [
                {"status_sha256": _sha256(ident[1]), "value": item["value"],
                 "published_at": _utc(item["published_at"]).isoformat(),
                 "observed_at": _utc(item["observed_at"]).isoformat()}
                for (ident, _), item in zip(identities[1:], samples)]}


def _validate_case(payload: Dict[str, Any]) -> Dict[str, Any]:
    _keys(payload, ("schema", "observed_at", "channel", "source_kind", "language",
                    "topic", "mechanism", "dimensions", "source_text", "source_url",
                    "relative_performance", "transfer", "anti_pattern", "rights_note"), "CASE_PRIVACY")
    _utc(payload.get("observed_at"))
    for name in ("topic", "mechanism", "transfer", "rights_note", "source_text"):
        if name in payload and (not isinstance(payload[name], str) or len(payload[name]) > (16000 if name == "source_text" else 500)):
            raise LedgerBlocked("CASE_FIELD", f"{name} must be bounded text")
    if type(payload.get("anti_pattern", False)) is not bool:
        raise LedgerBlocked("CASE_FIELD", "anti_pattern must be boolean")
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
        _keys(value, ("labels", "unknown", "note"), "CASE_PRIVACY")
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
    if payload.get("source_url") and not _case_status(payload["source_url"]):
        raise LedgerBlocked("CASE_FIELD", "source_url must be an HTTPS X status reference")
    return _relative_performance(payload)


def record_case(directory: Path, payload: Dict[str, Any], *, reviewer: str,
                confirmed: bool) -> Dict[str, Any]:
    """Record one observed case after dropping its raw text."""
    directory = resolve_directory(directory)
    if not confirmed:
        raise LedgerBlocked("CONFIRM_REQUIRED", "recording a case needs explicit confirmation")
    if not _normalize(reviewer):
        raise LedgerBlocked("REVIEWER_REQUIRED", "a named reviewer is required")
    performance = _validate_case(payload)
    fingerprint = _sha256(_normalize(payload["source_text"]))
    observed_at = _utc(payload["observed_at"]).isoformat()
    status = _case_status(payload.get("source_url"))
    # A status ID outlives URL aliases and quote/OCR changes. Without it an
    # exact source hash is only provisional identity, never a verified sample.
    identity = _sha256("status:" + status[1]) if status else fingerprint
    case_id = "XC-" + identity[:12]
    with _ledger_lock(directory):
        rows = _read_jsonl(directory / CASES_FILE)
        existing = []
        for row in rows:
            legacy_status = _case_status(row.get("source_url"))
            if (row.get("identity_sha256") == identity
                    or (status and legacy_status and status[1] == legacy_status[1])
                    or (not status and not legacy_status and not row.get("identity_sha256")
                        and row.get("source_sha256") == fingerprint)):
                existing.append(row)
        if existing:
            case_id = existing[0]["case_id"]
            if any(row.get("observed_at") and
                   _utc(row["observed_at"]).isoformat() == observed_at for row in existing):
                return {"schema": STATUS_SCHEMA, "status": "DUPLICATE", "case_id": case_id,
                        "raw_text_stored": False}
        record = {
            "schema": CASE_SCHEMA,
            "case_id": case_id,
            "observed_at": observed_at,
            "channel": payload["channel"],
            "source_kind": payload["source_kind"],
            "language": payload["language"],
            "topic": _normalize(payload["topic"]).replace(" ", "-"),
            "identity_sha256": identity,
            "identity_kind": "status_id" if status else "unverified_excerpt",
            "observation_only": bool(existing),
            "source_sha256": fingerprint,
            "relative_performance": performance,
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
            "observation_only": bool(existing),
            "relative_performance": performance["state"],
            "unknown_dimensions": [name for name, value in record["dimensions"].items()
                                   if value["unknown"]],
            "raw_text_stored": False}


def _validate_experience(payload: Dict[str, Any], cases: Dict[str, Dict[str, Any]]) -> str:
    """Validate the shared experience fields. Stage legality is decided later.

    Creation and merge have different stage rules, so the caller checks those
    against whether the record already exists.
    """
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
    if (not isinstance(applies, dict) or not set(APPLIES_KEYS).issubset(applies)
            or set(applies) - {*APPLIES_KEYS, "formats"}):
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
        if name == "formats" and any(item not in (*POST_FORMATS, "any") for item in values):
            raise LedgerBlocked("EXPERIENCE_FIELD", "applies_to.formats must name a known format or any")
    stage = payload.get("evidence_stage")
    if stage not in EVIDENCE_STAGES:
        raise LedgerBlocked("EXPERIENCE_FIELD",
                            f"evidence_stage must be one of {', '.join(EVIDENCE_STAGES)}")
    anti_pattern = payload.get("anti_pattern", False)
    if not isinstance(anti_pattern, bool):
        raise LedgerBlocked("EXPERIENCE_FIELD", "anti_pattern must be true or false")
    if anti_pattern:
        if stage not in ANTI_PATTERN_STAGES:
            raise LedgerBlocked(
                "EXPERIENCE_FIELD",
                "an anti-pattern is research material, not a positive mechanism; "
                f"its stage must be one of {', '.join(ANTI_PATTERN_STAGES)}")
        if not str(payload.get("risk_note") or "").strip():
            raise LedgerBlocked("EXPERIENCE_FIELD",
                                "an anti-pattern needs risk_note: what a writer must avoid")
    selected = payload.get("case_ids") or []
    if not isinstance(selected, list) or any(not isinstance(item, str) for item in selected):
        raise LedgerBlocked("EXPERIENCE_FIELD", "case_ids must be a list of case IDs")
    unknown = sorted(set(selected) - set(cases))
    if unknown:
        raise LedgerBlocked("EXPERIENCE_FIELD", "unknown case IDs: " + ", ".join(unknown))
    if stage == "external_observed" and not selected:
        raise LedgerBlocked("EXPERIENCE_FIELD",
                            "external_observed needs at least one observed case")
    if selected and not anti_pattern and all(cases[item].get("anti_pattern") for item in selected):
        raise LedgerBlocked(
            "CASE_KIND_CONFLICT",
            "every referenced case is an anti-pattern; record it as anti_pattern=true "
            "with a risk_note instead of a positive mechanism")
    return key


def _experience_id(key: str) -> str:
    return "XE-" + _sha256(key)[:8]


def _experience_digest(experience: Dict[str, Any]) -> str:
    material = {name: experience.get(name) for name in (
        "experience_id", "mechanism_key", "statement", "applies_to", "transfer",
        "boundary", "evidence_stage", "case_ids", "publications", "anti_pattern",
        "risk_note")}
    return _sha256(json.dumps(material, ensure_ascii=False, sort_keys=True))


def record_experience(directory: Path, payload: Dict[str, Any], *, reviewer: str,
                      confirmed: bool) -> Dict[str, Any]:
    """Create or merge one writing experience; repeats never add a new rule.

    Source-only merges preserve the stage. A reviewed mechanism rewrite starts
    a fresh hypothesis if the old stage depended on own data. Paused stays paused.
    """
    directory = resolve_directory(directory)
    if not confirmed:
        raise LedgerBlocked("CONFIRM_REQUIRED", "recording an experience needs explicit confirmation")
    if not _normalize(reviewer):
        raise LedgerBlocked("REVIEWER_REQUIRED", "a named reviewer is required")
    with _ledger_lock(directory):
        cases = {case["case_id"]: case for case in _load_cases(directory)}
        key = _validate_experience(payload, cases)
        document = _load_experiences(directory)
        experiences = document["experiences"]
        ident = _experience_id(key)
        existing = next((item for item in experiences if item["experience_id"] == ident), None)
        at = _now()
        if existing is None:
            if payload["evidence_stage"] not in CREATION_STAGES:
                raise LedgerBlocked(
                    "STAGE_NOT_DERIVABLE",
                    f"a new experience cannot claim {payload['evidence_stage']!r}; start at "
                    f"{' / '.join(CREATION_STAGES)} and earn the stage through a recorded "
                    "application, a linked publication and same-age data")
            record = {
                "schema": EXPERIENCE_SCHEMA,
                "experience_id": ident,
                "mechanism_key": key,
                "statement": payload["statement"].strip(),
                "applies_to": {name: [_normalize(item).replace(" ", "-")
                                      for item in payload["applies_to"][name]]
                               for name in payload["applies_to"]},
                "transfer": payload["transfer"].strip(),
                "boundary": payload["boundary"].strip(),
                "evidence_stage": payload["evidence_stage"],
                "case_ids": sorted(set(payload.get("case_ids") or [])),
                "publications": [],
                "mechanism_revision": 1,
                "anti_pattern": bool(payload.get("anti_pattern", False)),
                "risk_note": str(payload.get("risk_note") or "").strip(),
                "note": str(payload.get("note") or "").strip(),
                "created_at": at,
                "updated_at": at,
                "history": [{"at": at, "action": "created", "reviewer": reviewer.strip(),
                             "note": str(payload.get("note") or "").strip(),
                             "evidence_stage": payload["evidence_stage"]}],
            }
            experiences.append(record)
            _save_experiences(directory, document)
            _write_atomic(directory / DIGEST_FILE, _digest_text(experiences))
            return {"schema": STATUS_SCHEMA, "status": "CREATED", "experience_id": ident,
                    "mechanism_key": key, "evidence_stage": payload["evidence_stage"]}
        if bool(existing.get("anti_pattern", False)) != bool(payload.get("anti_pattern", False)):
            raise LedgerBlocked(
                "EXPERIENCE_KIND_CONFLICT",
                "a positive experience and an anti-pattern are separate records; "
                "use a different mechanism_key")
        previous_stage = existing["evidence_stage"]
        previous_binding = _mechanism_binding(existing)
        changed: List[str] = []
        merged_cases = sorted(set(existing["case_ids"]) | set(payload.get("case_ids") or []))
        if merged_cases != existing["case_ids"]:
            existing["case_ids"] = merged_cases
            changed.append("case_ids")
        normalized_applies = {name: [_normalize(item).replace(" ", "-")
                                     for item in payload["applies_to"][name]]
                              for name in payload["applies_to"]}
        if "formats" not in normalized_applies and existing["applies_to"].get("formats"):
            # A case-only update is not an instruction to remove a format boundary.
            normalized_applies["formats"] = existing["applies_to"]["formats"]
        if normalized_applies != existing.get("applies_to"):
            existing["applies_to"] = normalized_applies
            changed.append("applies_to")
        for field in ("statement", "transfer", "boundary", "risk_note"):
            incoming = str(payload.get(field) or "").strip()
            if incoming and incoming != str(existing.get(field) or "").strip():
                existing[field] = incoming
                changed.append(field)
        if any(field != "case_ids" for field in changed):
            previous_revision = existing.get("mechanism_revision", 0)
            existing["mechanism_revision"] = previous_revision + 1
            if existing["evidence_stage"] in ("applied", "published", "self_supported"):
                existing["evidence_stage"] = "hypothesis"
                changed.append("evidence_stage")
        stage_note = None
        if payload["evidence_stage"] != existing["evidence_stage"]:
            # Never a stage change through merge; say so instead of pretending.
            stage_note = ("merge cannot set a requested evidence stage; "
                          f"requested {payload['evidence_stage']}, kept "
                          f"{existing['evidence_stage']}; use set-stage")
        existing["updated_at"] = at
        history = {"at": at, "action": "merged", "reviewer": reviewer.strip(),
                   "note": str(payload.get("note") or "").strip(), "changed": changed}
        if previous_binding != _mechanism_binding(existing):
            history.update({"previous_mechanism_sha256": previous_binding,
                            "mechanism_sha256": _mechanism_binding(existing),
                            "previous_evidence_stage": previous_stage,
                            "evidence_stage": existing["evidence_stage"]})
        if stage_note:
            history["stage_update_refused"] = stage_note
        existing.setdefault("history", []).append(history)
        _save_experiences(directory, document)
        _write_atomic(directory / DIGEST_FILE, _digest_text(experiences))
    result = {"schema": STATUS_SCHEMA, "status": "MERGED", "experience_id": ident,
              "mechanism_key": key, "changed": changed, "case_count": len({identity for case_id in merged_cases
                               if (identity := _verified_case_id(cases[case_id]))}),
              "evidence_stage": existing["evidence_stage"],
              "stage_unchanged": "evidence_stage" not in changed}
    if stage_note:
        result["stage_update_refused"] = stage_note
    return result


def _application_records(directory: Path, experience_id: str) -> List[Dict[str, Any]]:
    return [item for item in _load_applications(directory)
            if item.get("experience_id") == experience_id]


def _latest_feedback(directory: Path, experience_id: str) -> Optional[Dict[str, Any]]:
    receipts = [item for item in _load_feedback(directory)
                if item.get("experience_id") == experience_id]
    return receipts[-1] if receipts else None


def _mechanism_binding(experience: Dict[str, Any]) -> str:
    material = {key: experience.get(key) for key in ("statement", "applies_to", "transfer", "boundary", "risk_note", "mechanism_revision")}
    return _sha256(json.dumps(material, ensure_ascii=False, sort_keys=True))


def _current_publications(experience):
    binding = _mechanism_binding(experience)
    return [item for item in experience.get("publications") or []
            if item.get("mechanism_sha256") == binding]


def _publication_binding(experience: Dict[str, Any]) -> str:
    material = [_mechanism_binding(experience), _current_publications(experience)]
    return _sha256(json.dumps(material, ensure_ascii=False, sort_keys=True))


def _comparison_valid(receipt: Optional[Dict[str, Any]]) -> bool:
    return bool(receipt and receipt.get("comparison_rule") == FEEDBACK_RULE
                and receipt.get("data_state") == "COMPARABLE"
                and isinstance(receipt.get("comparable_series"), int)
                and receipt["comparable_series"] >= 2
                and isinstance(receipt.get("baseline_samples"), int)
                and receipt["baseline_samples"] >= 2)


def _latest_directional_feedback(receipts: List[Dict[str, Any]]) -> Dict[tuple, Dict[str, Any]]:
    # A missing snapshot or an inconclusive comparison is not evidence against
    # an earlier counterexample. Keep the most recent directional observation.
    return {(item.get("experience_id"), item.get("mechanism_sha256")): item
            for item in receipts if _comparison_valid(item)
            and item.get("verdict") in ("CONTINUE_OBSERVE", "ADJUST_OR_PAUSE_SUGGESTED")}


def _self_supported_refusal(directory: Path, experience: Dict[str, Any]) -> Optional[str]:
    """Why ``self_supported`` is not yet earned, or ``None`` when it is.

    A URL that merely looks right is not evidence of publication, ownership,
    application or effect. The stage needs several own posts and real same-age
    observations wired through the existing CSV contract.
    """
    publications = _current_publications(experience)
    if len(publications) < 2:
        return ("self_supported needs at least two own published posts; "
                f"this experience has {len(publications)}")
    applications = {item.get("application_id") for item in
                    _application_records(directory, experience["experience_id"])}
    for publication in publications:
        if publication.get("application_id") not in applications:
            return ("each publication must be bound to a recorded application; "
                    f"{publication.get('content_id')} is not")
    receipt = _latest_feedback(directory, experience["experience_id"])
    if receipt is None:
        return ("no same-age feedback receipt exists; run 'feedback' against the "
                "existing metric CSVs before claiming own-data support")
    if receipt.get("data_state") != "COMPARABLE" or int(
            receipt.get("comparable_series") or 0) < 2:
        return ("the feedback receipt does not contain two comparable own posts with "
                f"same-age data ({receipt.get('data_state')}, "
                f"{receipt.get('comparable_series')} comparable)")
    if (not _comparison_valid(receipt)
            or receipt.get("publication_binding_sha256") != _publication_binding(experience)):
        return "current, matched same-age feedback with a comparable baseline is required"
    if receipt.get("verdict") != "CONTINUE_OBSERVE":
        return "the latest comparison does not descriptively support this experience"
    return None


def _use_needs_review(directory: Path, experience: Dict[str, Any],
                      receipt: Optional[Dict[str, Any]]) -> bool:
    if experience["evidence_stage"] == "self_supported":
        return bool(_self_supported_refusal(directory, experience))
    if experience["evidence_stage"] == "hypothesis":
        # A human may explicitly downgrade to an exploratory experiment.
        return False
    return bool(receipt and receipt.get("verdict") == "ADJUST_OR_PAUSE_SUGGESTED")


def _ensure_stage_allowed(directory: Path, experience: Dict[str, Any], stage: str) -> None:
    if stage not in EVIDENCE_STAGES:
        raise LedgerBlocked("EXPERIENCE_FIELD",
                            f"evidence_stage must be one of {', '.join(EVIDENCE_STAGES)}")
    if experience.get("anti_pattern") and stage not in ANTI_PATTERN_STAGES:
        raise LedgerBlocked("EXPERIENCE_FIELD",
                            "an anti-pattern cannot claim an applied/published/supported stage")
    if stage == "applied":
        if experience["evidence_stage"] == "insufficient":
            raise LedgerBlocked(
                "EVIDENCE_INSUFFICIENT",
                "an insufficient experience cannot become applied; collect evidence and "
                "raise it to hypothesis first")
        if not any(item.get("mechanism_sha256") == _mechanism_binding(experience)
                   for item in _application_records(directory, experience["experience_id"])):
            raise LedgerBlocked(
                "EVIDENCE_INSUFFICIENT",
                "applied needs a recorded application receipt naming the draft")
    elif stage == "published":
        if not _current_publications(experience):
            raise LedgerBlocked(
                "EVIDENCE_INSUFFICIENT",
                "published needs at least one linked own post and its application receipt")
    elif stage == "self_supported":
        refusal = _self_supported_refusal(directory, experience)
        if refusal:
            raise LedgerBlocked("EVIDENCE_INSUFFICIENT", refusal)


def set_stage(directory: Path, experience_id: str, stage: str, *, note: str,
              reviewer: str, confirmed: bool) -> Dict[str, Any]:
    """Move an experience between evidence stages, keeping its history.

    This is the only path that raises a stage. ``record_experience`` merges never
    do, and a paused experience is revived only by this explicit call.
    """
    directory = resolve_directory(directory)
    if not confirmed:
        raise LedgerBlocked("CONFIRM_REQUIRED", "changing an evidence stage needs confirmation")
    if not _normalize(reviewer) or not _normalize(note):
        raise LedgerBlocked("REVIEWER_REQUIRED", "a named reviewer and a reason are required")
    with _ledger_lock(directory):
        document = _load_experiences(directory)
        experience = next((item for item in document["experiences"]
                           if item["experience_id"] == experience_id), None)
        if experience is None:
            raise LedgerBlocked("EXPERIENCE_MISSING", experience_id)
        _ensure_stage_allowed(directory, experience, stage)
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


def _publication_index_row(metrics_dir: Path, content_id: str,
                           status_url: str) -> Dict[str, str]:
    """Verify one published original in the existing posts.csv index."""
    try:
        posts = _read_posts(metrics_dir)
    except LedgerBlocked as exc:
        if exc.code == "METRICS_MISSING":
            raise LedgerBlocked(
                "PUBLICATION_INDEX_MISSING",
                "the existing publication index posts.csv is missing") from exc
        raise
    post, state = _feedback_posts(posts).get(content_id, (None, "CONTENT_ID_MISSING"))
    if post is None:
        code = {
            "CONTENT_ID_MISSING": "PUBLICATION_INDEX_MISSING",
            "AMBIGUOUS_POST": "PUBLICATION_INDEX_AMBIGUOUS",
            "NOT_PUBLISHED": "PUBLICATION_NOT_PUBLISHED",
            "NOT_ORIGINAL": "PUBLICATION_NOT_ORIGINAL",
            "UNVERIFIABLE_POST": "PUBLICATION_URL_INVALID",
            "ACCOUNT_URL_MISMATCH": "PUBLICATION_ACCOUNT_MISMATCH",
        }.get(state, "PUBLICATION_INDEX_INVALID")
        raise LedgerBlocked(code, f"publication index rejects content_id {content_id!r}: {state}")
    index_url = str(post.get("x_post_url") or "").strip()
    if index_url != status_url:
        raise LedgerBlocked(
            "URL_CONFLICT",
            f"content_id {content_id!r} is indexed with a different status URL")
    return post


def link_publication(directory: Path, experience_id: str, *, content_id: str,
                     status_url: str, experiment_variable: str, reviewer: str,
                     confirmed: bool, ownership_attested: bool = False,
                     mechanism_applied_attested: bool = False,
                     metrics_dir: Optional[Path] = None,
                     data_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Attach one real published post to the mechanism it tested.

    A status URL proves the string's shape and nothing else. The reviewer must
    attest that it is the owner's own post and that the post actually applied
    this mechanism; the receipt records that attestation rather than turning a
    URL into a machine claim. The post must also be bound to an existing
    application receipt, so "published" cannot be reached without "applied".
    The existing ``posts.csv`` publication index must contain the same
    content_id, an original mode, a published state and the exact status URL.
    """
    directory = resolve_directory(directory)
    if not confirmed:
        raise LedgerBlocked("CONFIRM_REQUIRED", "linking a publication needs confirmation")
    if not _normalize(reviewer) or not _normalize(content_id):
        raise LedgerBlocked("REVIEWER_REQUIRED", "a named reviewer and content_id are required")
    if not (ownership_attested and mechanism_applied_attested):
        raise LedgerBlocked(
            "ATTESTATION_REQUIRED",
            "confirm ownership_attested and mechanism_applied_attested: a well-formed "
            "URL does not prove the post is yours or that it used this mechanism")
    url = str(status_url or "").strip()
    if not _STATUS_URL.match(url):
        raise LedgerBlocked("URL_NOT_STATUS",
                            "a real https://x.com/<handle>/status/<digits> URL is required")
    variable = str(experiment_variable or "").strip()
    if not _normalize(variable):
        raise LedgerBlocked("EXPERIMENT_REQUIRED",
                            "record the one mechanism/variable this post tested")
    if metrics_dir is not None and data_dir is not None:
        if Path(metrics_dir).expanduser().resolve() != Path(data_dir).expanduser().resolve():
            raise LedgerBlocked("PUBLICATION_INDEX_AMBIGUOUS",
                                "metrics_dir and data_dir name different publication indexes")
    index_arg = metrics_dir if metrics_dir is not None else data_dir
    if index_arg is None:
        raise LedgerBlocked(
            "PUBLICATION_INDEX_REQUIRED",
            "link-publication must verify the existing publication index (posts.csv); "
            "pass metrics_dir")
    index_dir = resolve_directory(Path(index_arg))
    with _ledger_lock(directory):
        document = _load_experiences(directory)
        experience = next((item for item in document["experiences"]
                           if item["experience_id"] == experience_id), None)
        if experience is None:
            raise LedgerBlocked("EXPERIENCE_MISSING", experience_id)
        if experience["evidence_stage"] == "paused":
            raise LedgerBlocked("EXPERIENCE_PAUSED",
                                "a paused experience cannot be linked as a live publication")
        if experience.get("anti_pattern"):
            raise LedgerBlocked("ANTI_PATTERN_NOT_APPLICABLE",
                                "an anti-pattern is not a positive mechanism to publish")
        applications = [item for item in _application_records(directory, experience_id)
                        if item.get("content_id") == content_id]
        if not applications:
            raise LedgerBlocked(
                "APPLICATION_REQUIRED",
                "link-publication needs a record-application receipt for this content_id; "
                "published cannot be claimed without applied")
        binding = _mechanism_binding(experience)
        applications = [item for item in applications if item.get("mechanism_sha256") == binding]
        if not applications:
            raise LedgerBlocked("STALE_APPLICATION", "publication needs an application for the current mechanism")
        _publication_index_row(index_dir, content_id.strip(), url)
        prior_content = [item for item in experience.get("publications", [])
                         if item.get("content_id") == content_id.strip()]
        prior_url = [item for item in experience.get("publications", [])
                     if (_status_identity(str(item.get("status_url") or "")) or ("", ""))[1]
                     == _status_identity(url)[1]]
        if prior_content:
            same_url = [item for item in prior_content
                        if str(item.get("status_url") or "").strip() == url]
            if not same_url:
                raise LedgerBlocked(
                    "URL_CONFLICT",
                    "this content_id is already linked to a different status URL")
            prior = same_url[0]
            if prior.get("mechanism_sha256") != binding:
                raise LedgerBlocked("HISTORICAL_PUBLICATION",
                                    "an old post cannot validate a rewritten mechanism")
            if str(prior.get("experiment_variable") or "").strip() != variable:
                raise LedgerBlocked(
                    "PUBLICATION_CONFLICT",
                    "this content_id and status URL are already linked with a different experiment variable")
            return {"schema": STATUS_SCHEMA, "status": "DUPLICATE",
                    "experience_id": experience_id, "content_id": content_id.strip(),
                    "status_url": url}
        if prior_url:
            other = prior_url[0]
            if other.get("content_id") != content_id.strip():
                raise LedgerBlocked(
                    "CONTENT_ID_CONFLICT",
                    "this status URL is already linked to a different content_id")
            if other.get("mechanism_sha256") != binding:
                raise LedgerBlocked("HISTORICAL_PUBLICATION",
                                    "an old post cannot validate a rewritten mechanism")
            return {"schema": STATUS_SCHEMA, "status": "DUPLICATE",
                    "experience_id": experience_id, "content_id": content_id.strip(),
                    "status_url": url}
        at = _now()
        previous_stage = experience["evidence_stage"]
        experience.setdefault("publications", []).append(
            {"content_id": content_id.strip(), "status_url": url,
             "experiment_variable": variable,
             "application_id": applications[-1]["application_id"],
             "mechanism_sha256": binding,
             "ownership": "attested_by_reviewer",
             "mechanism_application": "attested_by_reviewer",
             "linked_at": at, "reviewer": reviewer.strip()})
        experience["updated_at"] = at
        history = [{"at": at, "action": "publication", "reviewer": reviewer.strip(),
                    "note": content_id.strip(),
                    "application_id": applications[-1]["application_id"]}]
        if previous_stage not in ("published", "self_supported"):
            experience["evidence_stage"] = "published"
            history.append({"at": at, "action": "stage", "reviewer": reviewer.strip(),
                            "note": "publication linked; data not yet evaluated",
                            "from": previous_stage, "to": "published"})
        experience.setdefault("history", []).extend(history)
        _save_experiences(directory, document)
        _write_atomic(directory / DIGEST_FILE, _digest_text(document["experiences"]))
    return {"schema": STATUS_SCHEMA, "status": "LINKED", "experience_id": experience_id,
            "content_id": content_id.strip(),
            "publication_count": len(experience["publications"]),
            "evidence_stage": experience["evidence_stage"],
            "url_proof": "format_and_reviewer_attestation_only",
            "data_verdict": "NOT_EVALUATED"}


def _matches(values: Iterable[str], wanted: str) -> bool:
    return any(value == "any" or value == wanted for value in values if value)


def _score(experience: Dict[str, Any], query: Dict[str, str]) -> Optional[Dict[str, Any]]:
    """Judge applicability, or return ``None`` for an explicit conflict.

    Applicability is decided from topic, audience, language and purpose only.
    The evidence grade is a *separate, secondary* dimension: it never decides
    whether an experience is relevant, and it is never a global first sort key,
    so a mature but unrelated experience cannot displace a highly relevant
    hypothesis. Language is a hard conflict; topic is a soft conflict that must
    be explained as a transfer. A language-only or purpose-only match is never
    enough.
    """
    applies = experience["applies_to"]
    matched: List[str] = []
    applicability = 0
    known_format = query.get("post_format", "")
    formats = applies.get("formats") or ()
    if formats and "any" not in formats and known_format not in formats:
        return None
    if known_format:
        if not formats:
            return None  # Unknown applicability is not evidence of a match.
        if known_format in formats:
            applicability += 1
            matched.append("post_format")
    if query["language"]:
        if not _matches(applies["languages"], query["language"]):
            return None
        applicability += 1
        matched.append("language")
    topic_hit = bool(query["topic"]) and _matches(applies["topics"], query["topic"])
    audience_hit = bool(query["audience"]) and _matches(applies["audience"], query["audience"])
    purpose_hit = bool(query["purpose"]) and _matches(applies["purposes"], query["purpose"])
    if topic_hit:
        applicability += 3
        matched.append("topic")
    if audience_hit:
        applicability += 2
        matched.append("audience")
    if purpose_hit:
        applicability += 2
        matched.append("purpose")
    if query["audience"] and not audience_hit:
        applicability -= 1
    if query["purpose"] and not purpose_hit:
        applicability -= 1
    # Eligibility: a topic match stands alone; otherwise both audience and
    # purpose must fit. Language alone never makes an unrelated mechanism fit.
    eligible = topic_hit or (audience_hit and purpose_hit)
    if not eligible:
        return None
    transfer_required = bool(query["topic"]) and not topic_hit
    if transfer_required:
        applicability -= 1
    reason = []
    if matched:
        reason.append("matched " + ", ".join(matched))
    if transfer_required:
        reason.append("topic is a cross-topic transfer; state how the mechanism "
                      "moves to this subject")
    if query["audience"] and not audience_hit:
        reason.append("audience differs; justify the transfer or prefer another experience")
    if query["purpose"] and not purpose_hit:
        reason.append("purpose differs; treat this as a secondary idea")
    stage = experience["evidence_stage"]
    return {"applicability": applicability,
            "evidence_rank": EVIDENCE_RANK[stage],
            "evidence_grade": EVIDENCE_GRADE[stage],
            "matched": matched,
            "transfer_required": transfer_required,
            "fit_reason": "; ".join(reason) or "matched the supplied scope"}


def search(directory: Path, *, topic: str = "", audience: str = "", language: str = "",
           purpose: str = "", post_format: str = "", limit: int = 3, include_paused: bool = False,
           include_anti_pattern: bool = False) -> Dict[str, Any]:
    """Return the most relevant positive experiences, or an honest NO_MATCH.

    Anti-patterns never enter the normal creative recommendation list. Ask for
    them explicitly when the task is risk identification; the receipt then
    labels every row ``RISK_IDENTIFICATION_ONLY``.
    """
    directory = resolve_directory(directory)
    query = {name: _normalize(value).replace(" ", "-")
             for name, value in (("topic", topic), ("audience", audience),
                                 ("language", language), ("purpose", purpose), ("post_format", post_format))}
    if not any(query.values()):
        raise LedgerBlocked("QUERY_REQUIRED", "give at least one of topic, audience, language, purpose, post_format")
    if query["post_format"] and query["post_format"] not in POST_FORMATS:
        raise LedgerBlocked("QUERY_FORMAT", "give a known post format")
    with _ledger_lock(directory):
        document = _load_experiences(directory)
        directional = _latest_directional_feedback(_load_feedback(directory))
        results = []
        withheld = {"paused": 0, "anti_pattern": 0, "insufficient": 0,
                    "scope_conflict": 0, "support_needs_review": 0}
        for experience in document["experiences"]:
            anti = bool(experience.get("anti_pattern"))
            if anti and not include_anti_pattern:
                withheld["anti_pattern"] += 1
                continue
            if experience["evidence_stage"] == "paused" and not include_paused:
                withheld["paused"] += 1
                continue
            if experience["evidence_stage"] == "insufficient":
                withheld["insufficient"] += 1
                continue
            relevant_feedback = directional.get((experience["experience_id"], _mechanism_binding(experience)))
            if _use_needs_review(directory, experience, relevant_feedback):
                withheld["support_needs_review"] += 1
                continue
            scored = _score(experience, query)
            if scored is None:
                withheld["scope_conflict"] += 1
                continue
            stage = experience["evidence_stage"]
            exploratory = stage == "hypothesis"
            if anti:
                use = "RISK_IDENTIFICATION_ONLY"
            elif stage == "paused":
                use = "HISTORICAL_RESEARCH_ONLY"
            elif exploratory:
                use = "EXPLORATORY_MECHANISM"
            else:
                use = "POSITIVE_MECHANISM"
            results.append({
                "experience_id": experience["experience_id"],
                "mechanism_key": experience["mechanism_key"],
                "statement": experience["statement"],
                "transfer": experience["transfer"],
                "boundary": experience["boundary"],
                "evidence_stage": stage,
                "evidence_grade": scored["evidence_grade"],
                "candidate_only": exploratory,
                "usage_limit": HYPOTHESIS_LIMIT if exploratory else None,
                "applies_to": experience["applies_to"],
                "publications": len(experience.get("publications") or []),
                "anti_pattern": anti,
                "use": use,
                "risk_note": experience.get("risk_note") or None,
                "matched_on": scored["matched"],
                "transfer_required": scored["transfer_required"],
                "fit_reason": scored["fit_reason"],
                "applicability": scored["applicability"],
                "evidence_rank": scored["evidence_rank"],
            })
        # Applicability first; the evidence grade only orders candidates whose
        # applicability is equal. This is the contract the owner set: a mature
        # but less relevant experience must never outrank a highly relevant
        # exploratory hypothesis.
        results.sort(key=lambda item: (-item["applicability"], -item["evidence_rank"],
                                       item["experience_id"]))
        selected = results[:max(1, min(int(limit), 10))]
        status = "MATCH" if selected else "NO_MATCH"
        at = _now()
        ledger_digest = _sha256((directory / EXPERIENCES_FILE).read_text(encoding="utf-8"))
        retrieval_id = "XR-" + _sha256(json.dumps(
            [at, query, [item["experience_id"] for item in selected], ledger_digest],
            sort_keys=True))[:12]
        receipt = {
            "schema": RETRIEVAL_SCHEMA,
            "retrieval_id": retrieval_id,
            "at": at,
            "query": {name: value for name, value in query.items() if value},
            "status": status,
            "returned": [item["experience_id"] for item in selected],
            "returned_mechanisms": {item["experience_id"]: _mechanism_binding(item)
                                    for item in document["experiences"] if item["experience_id"] in
                                    {row["experience_id"] for row in selected}},
            "returned_grades": {item["experience_id"]: item["evidence_grade"]
                                for item in selected},
            "withheld": withheld,
            "risk_view": bool(include_anti_pattern),
            "ledger_sha256": ledger_digest,
        }
        _append_jsonl(directory / RETRIEVALS_FILE, receipt)
    notes = []
    if status == "NO_MATCH":
        notes.append("No stored positive experience matches; draft from verified input "
                     "without inventing a lesson.")
    else:
        notes.append("Apply at most one primary mechanism and state which one, why it "
                     "fits, and how it becomes the owner's own content.")
        if any(item["candidate_only"] for item in selected):
            notes.append("An EXPLORATORY_MECHANISM is a hypothesis, not own-data support; "
                         "treat this application as an unverified experiment and never "
                         "present it as a mature writing rule.")
        if any(item["use"] == "HISTORICAL_RESEARCH_ONLY" for item in selected):
            notes.append("A paused experience is returned for historical review or risk "
                         "identification only; it is never a positive recommendation.")
    return {"schema": STATUS_SCHEMA, "status": status, "retrieval_id": retrieval_id,
            "query": receipt["query"], "experiences": selected, "withheld": withheld,
            "note": " ".join(notes)}


def record_application(directory: Path, payload: Dict[str, Any], *, reviewer: str,
                       confirmed: bool) -> Dict[str, Any]:
    """Record that one original draft actually used a retrieved experience.

    The receipt is the verifiable link between retrieval and creation. It must
    name the retrieval that returned the experience, the draft, the experience
    version, where the draft changed, and why the mechanism fit. It is a
    program record only: an independent Agent's semantic judgement stays
    ``NOT_RUN`` until a separate top-level session is observed.
    """
    directory = resolve_directory(directory)
    if not confirmed:
        raise LedgerBlocked("CONFIRM_REQUIRED", "recording an application needs confirmation")
    if not _normalize(reviewer):
        raise LedgerBlocked("REVIEWER_REQUIRED", "a named reviewer is required")
    if payload.get("schema") not in (None, APPLICATION_SCHEMA):
        raise LedgerBlocked("APPLICATION_SCHEMA", f"schema must be {APPLICATION_SCHEMA}")
    _keys(payload, ("schema", "experience_id", "retrieval_id", "applied_note",
                    "application_location", "structure_change", "fit_reason", "boundary_check",
                    "content_id", "draft_id", "purpose", "query", "exploratory_acknowledged"),
          "APPLICATION_PRIVACY")
    for key in _FORBIDDEN_APPLICATION_KEYS:
        if key in payload:
            raise LedgerBlocked("APPLICATION_PRIVACY",
                                f"{key} is not stored; cite a content_id or draft_id only")
    experience_id = str(payload.get("experience_id") or "").strip()
    retrieval_id = str(payload.get("retrieval_id") or "").strip()
    applied_note = str(payload.get("applied_note") or "").strip()
    location = str(payload.get("application_location") or "").strip()
    structure = str(payload.get("structure_change") or "").strip()
    fit_reason = str(payload.get("fit_reason") or "").strip()
    boundary_check = str(payload.get("boundary_check") or "").strip()
    content_id = str(payload.get("content_id") or "").strip()
    draft_id = str(payload.get("draft_id") or "").strip()
    if not experience_id:
        raise LedgerBlocked("APPLICATION_FIELD", "experience_id is required")
    if not retrieval_id:
        raise LedgerBlocked("APPLICATION_FIELD",
                            "retrieval_id is required: an application must name the search "
                            "that returned the experience")
    if not (content_id or draft_id):
        raise LedgerBlocked("DRAFT_REQUIRED",
                            "content_id or draft_id is required; without a real draft this "
                            "is not a semantic application")
    if not applied_note or len(applied_note) > 600:
        raise LedgerBlocked("APPLICATION_FIELD",
                            "applied_note must say how the draft used the experience (<=600 chars)")
    if not location or len(location) > 200:
        raise LedgerBlocked("APPLICATION_FIELD",
                            "application_location must name where the draft changed (<=200 chars)")
    if len(structure) > 400:
        raise LedgerBlocked("APPLICATION_FIELD", "structure_change must be <=400 characters")
    if not fit_reason or len(fit_reason) > 400:
        raise LedgerBlocked("APPLICATION_FIELD",
                            "fit_reason must explain why the experience fits (<=400 chars)")
    if not boundary_check or len(boundary_check) > 400:
        raise LedgerBlocked(
            "APPLICATION_FIELD",
            "boundary_check must state how the experience's boundary and counter-evidence "
            "were considered before applying it (<=400 chars); the semantic judgement is "
            "the Agent's, the program only requires that it was made")
    with _ledger_lock(directory):
        retrievals = _load_retrievals(directory)
        retrieval = next((item for item in retrievals
                          if item.get("retrieval_id") == retrieval_id), None)
        if retrieval is None:
            raise LedgerBlocked("RETRIEVAL_NOT_FOUND", retrieval_id)
        if experience_id not in (retrieval.get("returned") or []):
            raise LedgerBlocked(
                "EXPERIENCE_NOT_RETRIEVED",
                f"{experience_id} was not returned by {retrieval_id}; apply only what the "
                "search actually returned")
        query = payload.get("query") or retrieval.get("query") or {}
        _keys(query, SEARCH_FIELDS, "APPLICATION_FIELD")
        normalized_query = {name: _normalize(query.get(name)).replace(" ", "-")
                            for name in SEARCH_FIELDS}
        supplied = {name: value for name, value in normalized_query.items() if value}
        if supplied and supplied != retrieval.get("query"):
            raise LedgerBlocked(
                "QUERY_MISMATCH",
                "the application query must match the recorded retrieval; run search again "
                "with the real brief")
        document = _load_experiences(directory)
        experience = next((item for item in document["experiences"]
                           if item["experience_id"] == experience_id), None)
        if experience is None:
            raise LedgerBlocked("EXPERIENCE_MISSING", experience_id)
        if experience["evidence_stage"] == "paused":
            raise LedgerBlocked("EXPERIENCE_PAUSED",
                                "a paused experience cannot be applied as a live mechanism")
        if experience["evidence_stage"] == "insufficient":
            raise LedgerBlocked(
                "EVIDENCE_INSUFFICIENT",
                "an insufficient experience is not a validated mechanism to apply; "
                "keep it as a hypothesis until the evidence improves")
        if experience.get("anti_pattern"):
            raise LedgerBlocked("ANTI_PATTERN_NOT_APPLICABLE",
                                "an anti-pattern is used to avoid a mechanism, not to apply it")
        binding = _mechanism_binding(experience)
        if (retrieval.get("returned_mechanisms") or {}).get(experience_id) != binding:
            raise LedgerBlocked("STALE_RETRIEVAL", "retrieve the current mechanism again")
        directional = _latest_directional_feedback(_load_feedback(directory))
        if _use_needs_review(directory, experience, directional.get((experience_id, _mechanism_binding(experience)))):
            raise LedgerBlocked("SUPPORT_REVIEW_REQUIRED",
                                "same-age evidence needs review; do not apply as a live mechanism")
        if (query.get("post_format") or experience["applies_to"].get("formats")) and _score(
                experience, normalized_query) is None:
            raise LedgerBlocked("FORMAT_SCOPE_CHANGED", "retrieve again for the actual post format")
        stage_at_application = experience["evidence_stage"]
        exploratory = stage_at_application == "hypothesis"
        if exploratory:
            # ``is not True`` rejects a JSON string "false", "no", "0" or any
            # other truthy non-boolean; only an explicit boolean true is an
            # acknowledgement.
            if payload.get("exploratory_acknowledged") is not True:
                raise LedgerBlocked(
                    "EXPLORATORY_ACK_REQUIRED",
                    "a hypothesis is an unverified experiment: set exploratory_acknowledged "
                    "to the boolean true (not a string) and do not present it as a mature "
                    "writing rule")
        key = (experience_id, content_id or draft_id, binding)
        if any((item.get("experience_id"), item.get("content_id") or item.get("draft_id"),
                item.get("mechanism_sha256")) == key
               for item in _load_applications(directory)):
            return {"schema": STATUS_SCHEMA, "status": "DUPLICATE",
                    "experience_id": experience_id, "content_id": content_id or None,
                    "draft_id": draft_id or None}
        at = _now()
        ident = "XA-" + _sha256(experience_id + "|" + (content_id or draft_id) + "|" + at)[:12]
        digest = _experience_digest(experience)
        receipt = {
            "schema": APPLICATION_SCHEMA,
            "application_id": ident,
            "retrieval_id": retrieval_id,
            "experience_id": experience_id,
            "mechanism_key": experience["mechanism_key"],
            "mechanism_sha256": binding,
            "experience_sha256": digest,
            "experience_updated_at": experience.get("updated_at"),
            # The evidence state *at application time*, frozen into the receipt.
            # Later upgrades, pauses or edits never rewrite this; ``verify``
            # reports the current snapshot separately.
            "evidence_stage_at_application": stage_at_application,
            "evidence_grade_at_application": EVIDENCE_GRADE[stage_at_application],
            "exploratory_at_application": exploratory,
            "usage_limit": HYPOTHESIS_LIMIT if exploratory else None,
            "content_id": content_id or None,
            "draft_id": draft_id or None,
            "purpose": (payload.get("purpose") or None),
            "application_location": location,
            "structure_change": structure or None,
            "applied_note": applied_note,
            "fit_reason": fit_reason,
            "boundary_check": boundary_check,
            "query": retrieval.get("query") or {},
            "reviewer": reviewer.strip(),
            "at": at,
            "receipt_kind": "PROGRAM_RECORD",
            "semantic_acceptance": "NOT_RUN",
        }
        _append_jsonl(directory / APPLICATIONS_FILE, receipt)
    return {"schema": STATUS_SCHEMA, "status": "APPLIED", "application_id": ident,
            "experience_id": experience_id, "content_id": content_id or None,
            "draft_id": draft_id or None, "retrieval_id": retrieval_id,
            "experience_sha256": digest,
            "evidence_stage_at_application": stage_at_application,
            "exploratory_at_application": exploratory,
            "usage_limit": HYPOTHESIS_LIMIT if exploratory else None,
            "semantic_acceptance": "NOT_RUN"}


def _read_posts(data_dir: Path) -> List[Dict[str, str]]:
    path = data_dir / "posts.csv"
    if not path.is_file():
        raise LedgerBlocked("METRICS_MISSING", f"{path} does not exist")
    required = {"content_id", "mode", "status", "x_post_url", "account_handle",
                "post_published_at"}
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        fields = set(reader.fieldnames or [])
        if not required.issubset(fields):
            raise LedgerBlocked("METRICS_COLUMNS",
                                f"posts.csv lacks {sorted(required - fields)}")
        return list(reader)


def _status_identity(url: str) -> Optional[tuple[str, str]]:
    if not _STATUS_URL.fullmatch(url):
        return None
    handle, _, item = url.split("/")[-3:]
    return handle.lower(), item


def _cohort_context(data_dir: Path) -> Dict[tuple[str, str], Optional[Dict[str, str]]]:
    """Read the existing optional experiment sheet. Never assume absent scope."""
    path = data_dir / "x-experiment-context.csv"
    if not path.is_file():
        return {}
    index: Dict[tuple[str, str], Optional[Dict[str, str]]] = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"content_id", "x_post_url", "experiment_id", "topic_cluster", "language"}
        if not required.issubset(reader.fieldnames or ()):
            raise LedgerBlocked("METRICS_COLUMNS", "experiment context is missing cohort columns")
        for row in reader:
            key = (str(row.get("content_id") or "").strip(), str(row.get("x_post_url") or "").strip())
            index[key] = None if key in index else row
    return index


def _cohort_key(post: Dict[str, str], context: Optional[Dict[str, str]], observation: Dict[str, Any]):
    if not context:
        return None
    experiment = _normalize(context.get("experiment_id"))
    topic = _normalize(context.get("topic_cluster"))
    language = _normalize(context.get("language"))
    row_format = _normalize(post.get("post_format"))
    context_format = _normalize(context.get("post_format"))
    if row_format and context_format and row_format != context_format:
        return None
    post_format = row_format or context_format
    if (not experiment or experiment == "unknown" or not topic or topic == "unknown"
            or language not in ("en", "zh", "mixed") or post_format not in POST_FORMATS):
        return None
    handle, _ = _status_identity(str(post.get("x_post_url") or "").strip())
    return (handle, experiment, topic, language, post_format,
            observation["metric_definition_version"], observation["metric_source"])


def _window_observation(post: Dict[str, str], rows: List[Dict[str, Any]],
                        window: str) -> Dict[str, Any]:
    """Exact post + URL + named window. Missing and incompatible are not zero."""
    from contentops.publish import metric_windows

    url = str(post.get("x_post_url") or "").strip()
    result: Dict[str, Any] = {"state": None, "impressions": None, "observed_at": None,
                              "metric_definition_version": None, "metric_source": None,
                              "age_hours": None}
    try:
        published = metric_windows.parse_timestamp(post.get("post_published_at"))
    except metric_windows.WindowAuditError:
        return {**result, "state": "PUBLICATION_TIME_UNKNOWN"}
    match = [row for row in rows if str(row.get("x_post_url") or "").strip() == url]
    if len(match) != len(rows):
        return {**result, "state": "SNAPSHOT_URL_MISMATCH"}
    if len(match) > 1:
        return {**result, "state": "DUPLICATE_SNAPSHOT"}
    if not match:
        due = published + timedelta(hours=dict(metric_windows.WINDOWS)[window])
        return {**result, "state": metric_windows.DUE_MISSING if datetime.now(timezone.utc) >= due
                else metric_windows.NOT_DUE}
    row = match[0]
    source = _normalize(row.get("metric_source"))
    definition = str(row.get("metric_definition_version") or "").strip()
    if (row.get("organic_paid") != "organic" or row.get("data_access") not in ("available", "partial")
            or not source or source == "unknown" or not definition or definition.lower() == "unknown"):
        return {**result, "state": "METRIC_PROVENANCE_UNKNOWN_OR_PAID"}
    try:
        observed = metric_windows.parse_timestamp(row.get("observed_at"))
        snapshot_publication_time = str(row.get("post_published_at") or "").strip()
        if snapshot_publication_time and metric_windows.parse_timestamp(snapshot_publication_time) != published:
            return {**result, "state": "SNAPSHOT_PUBLICATION_TIME_MISMATCH"}
    except metric_windows.WindowAuditError:
        return {**result, "state": "SNAPSHOT_TIME_UNKNOWN"}
    age = (observed - published).total_seconds() / 3600
    low, high = FEEDBACK_AGE_HOURS[window]
    result.update(observed_at=observed.isoformat(), age_hours=round(age, 2),
                  metric_definition_version=definition, metric_source=source)
    if not low <= age <= high:
        return {**result, "state": "AGE_INCOMPARABLE"}
    count = str(row.get("impressions") or "").strip()
    if not re.fullmatch(r"[0-9]+", count) or len(count) > 18:
        return {**result, "state": "DATA_MISSING"}
    return {**result, "state": metric_windows.OBSERVED, "impressions": int(count)}


def _feedback_posts(posts: List[Dict[str, str]]) -> Dict[str, tuple[Optional[Dict[str, str]], str]]:
    """One trustworthy input row per id and status; never count repeated posts."""
    from collections import Counter
    ids = Counter(str(row.get("content_id") or "").strip() for row in posts)
    statuses = Counter(_status_identity(str(row.get("x_post_url") or "").strip()) for row in posts)
    index = {}
    for row in posts:
        ident = str(row.get("content_id") or "").strip()
        if not _CONTENT_ID.fullmatch(ident):
            continue
        identity = _status_identity(str(row.get("x_post_url") or "").strip())
        if ids[ident] != 1 or (identity and statuses[identity] != 1):
            index[ident] = (None, "AMBIGUOUS_POST")
        elif (row.get("status") or "").strip().lower() not in PUBLISHED_STATES:
            index[ident] = (None, "NOT_PUBLISHED")
        elif (row.get("mode") or "").strip().lower() not in ORIGINAL_MODES:
            index[ident] = (None, "NOT_ORIGINAL")
        elif not identity:
            index[ident] = (None, "UNVERIFIABLE_POST")
        elif str(row.get("account_handle") or "").strip().lstrip("@").lower() != identity[0]:
            index[ident] = (None, "ACCOUNT_URL_MISMATCH")
        else:
            index[ident] = (row, "PUBLISHED")
    return index


def _baseline(post_index, observations, contexts, applied_ids, window, cohort):
    from contentops.publish import metric_windows

    impressions = []
    for content_id, (post, _) in post_index.items():
        if not post or content_id in applied_ids:
            continue
        observed = _window_observation(post, observations.get(content_id, []), window)
        scope = _cohort_key(post, contexts.get((content_id, (post.get("x_post_url") or "").strip())),
                            observed)
        if observed["state"] == metric_windows.OBSERVED and scope == cohort:
            impressions.append(observed["impressions"])
    return impressions


def feedback(directory: Path, *, data_dir: Path, window: str = "T+24H",
             experience_id: str = "", reviewer: str = "") -> Dict[str, Any]:
    """Join experience -> application -> publication -> same-age metrics.

    This is a read-only adapter over the existing ``posts.csv`` and
    ``x-metric-snapshots.csv`` contracts; it copies no metric table. It writes
    one derived feedback receipt and never changes a stage. A suggestion to
    continue, adjust or pause is descriptive and needs the owner's confirmation.
    """
    directory = resolve_directory(directory)
    metrics_dir = resolve_directory(data_dir)
    if window not in FEEDBACK_WINDOWS:
        raise LedgerBlocked("WINDOW_INVALID", f"window must be one of {', '.join(FEEDBACK_WINDOWS)}")
    post_index = _feedback_posts(_read_posts(metrics_dir))
    contexts = _cohort_context(metrics_dir)
    from contentops.publish import metric_windows
    try:
        snapshots = metric_windows.read_snapshots_csv(metrics_dir / "x-metric-snapshots.csv")
    except metric_windows.WindowAuditError as exc:
        raise LedgerBlocked(exc.code, exc.detail)
    observations: Dict[str, List[Dict[str, Any]]] = {}
    for row in snapshots:
        if str(row.get("age_window") or "").strip().upper() == window:
            observations.setdefault(str(row.get("content_id") or "").strip(), []).append(row)
    all_receipts = []
    with _ledger_lock(directory):
        document = _load_experiences(directory)
        applications = _load_applications(directory)
        experiences = [item for item in document["experiences"]
                       if not experience_id or item["experience_id"] == experience_id]
        if experience_id and not experiences:
            raise LedgerBlocked("EXPERIENCE_MISSING", experience_id)
        for experience in experiences:
            ident = experience["experience_id"]
            applied = [item for item in applications if item.get("experience_id") == ident
                       and item.get("mechanism_sha256") == _mechanism_binding(experience)]
            historical_ids = {item.get("content_id") for item in applications
                              if item.get("experience_id") == ident}
            applied_ids = {item.get("content_id") for item in applied if item.get("content_id")}
            publications = {item.get("content_id"): item
                            for item in _current_publications(experience)}
            entries = []
            series = []
            cohort_keys = set()
            live_variables = set()
            for content_id in sorted(applied_ids | set(publications)):
                publication = publications.get(content_id)
                post, state = post_index.get(content_id, (None, "CONTENT_ID_MISSING"))
                entry = {"content_id": content_id, "state": state, "impressions": None,
                         "observed_at": None, "metric_definition_version": None,
                         "metric_source": None, "age_hours": None}
                if post is None:
                    pass  # Keep the named reason from the post index.
                elif publication is None:
                    entry["state"] = "PUBLICATION_NOT_LINKED"
                elif str(post.get("x_post_url") or "").strip() != str(
                        publication.get("status_url") or "").strip():
                    entry["state"] = "URL_MISMATCH"
                else:
                    observed = _window_observation(post, observations.get(content_id, []), window)
                    entry.update(observed)
                    if observed["state"] == metric_windows.OBSERVED:
                        context = contexts.get((content_id, (post.get("x_post_url") or "").strip()))
                        cohort_keys.add(_cohort_key(post, context, observed))
                        live_variables.add(_normalize(publication.get("experiment_variable")))
                        series.append(entry)
                entries.append(entry)
            states = {entry["state"] for entry in entries}
            definitions = {item["metric_definition_version"] for item in series}
            if len(definitions) > 1:
                data_state = "DEFINITION_INCOMPARABLE"
            elif len(series) >= 2 and (None in cohort_keys or len(cohort_keys) != 1
                                        or len(live_variables) != 1 or "" in live_variables):
                data_state = "COHORT_UNVERIFIED_OR_MISMATCHED"
            elif len(series) >= 2:
                data_state = "COMPARABLE"
            elif {"URL_MISMATCH", "CONTENT_ID_MISSING", "SNAPSHOT_URL_MISMATCH",
                  "ACCOUNT_URL_MISMATCH", "AMBIGUOUS_POST"} & states:
                data_state = "LINK_MISMATCH"
            elif series:
                data_state = "INSUFFICIENT_SERIES"
            elif states - {"NOT_PUBLISHED", "PUBLICATION_NOT_LINKED"}:
                data_state = "DATA_MISSING"
            else:
                data_state = "NOT_PUBLISHED"
            baseline_values = (_baseline(post_index, observations, contexts,
                                         historical_ids | applied_ids | set(publications), window, next(iter(cohort_keys)))
                               if data_state == "COMPARABLE" else [])
            baseline_samples = len(baseline_values)
            comparable_count = (len(series) if len(cohort_keys) == 1 and None not in cohort_keys
                                and len(live_variables) == 1 and "" not in live_variables else 0)
            if data_state != "COMPARABLE":
                verdict = "INSUFFICIENT_DATA"
            elif baseline_samples < 2:
                verdict = "INSUFFICIENT_BASELINE"
            else:
                baseline_median = statistics.median(baseline_values)
                own_median = statistics.median(item["impressions"] for item in series)
                if baseline_median > 0 and own_median >= baseline_median * 1.2:
                    verdict = "CONTINUE_OBSERVE"
                elif baseline_median > 0 and own_median <= baseline_median * 0.8:
                    verdict = "ADJUST_OR_PAUSE_SUGGESTED"
                else:
                    verdict = "INCONCLUSIVE_SIGNAL"
            at = _now()
            feedback_id = "XF-" + _sha256(f"{ident}|{window}|{time.time_ns()}")[:12]
            receipt = {
                "schema": FEEDBACK_SCHEMA,
                "feedback_id": feedback_id,
                "at": at,
                "experience_id": ident,
                "window": window,
                "data_state": data_state,
                "comparable_series": comparable_count,
                "observed_series": len(series),
                "comparison_rule": FEEDBACK_RULE,
                "mechanism_sha256": _mechanism_binding(experience),
                "publication_binding_sha256": _publication_binding(experience),
                "baseline_samples": baseline_samples,
                "metric_definitions": sorted(definitions),
                "entries": entries,
                "verdict": verdict,
                "proposed_action": (
                    "Initial descriptive support only. Review it with the owner; keep observing, no causal claim."
                    if verdict == "CONTINUE_OBSERVE" else
                    "Review the boundary or the writing approach with the owner."
                    if verdict == "ADJUST_OR_PAUSE_SUGGESTED" else
                    "Run no permanent change; collect comparable same-age observations."
                    if verdict in ("INSUFFICIENT_DATA", "INSUFFICIENT_BASELINE") else
                    "Signal is mixed; keep observing without a permanent change."),
                "owner_confirmation_required": True,
                "production_status": "NOT_AUTHORIZED",
                "attribution": "DESCRIPTIVE_ONLY",
                "source": "USER_SUPPLIED_LOCAL_CSV_UNVERIFIED",
                "reviewer": reviewer.strip() or None,
                "network_used": False,
                "metrics_copied": False,
            }
            _append_jsonl(directory / FEEDBACK_FILE, receipt)
            all_receipts.append({"feedback_id": feedback_id, "experience_id": ident,
                                 "window": window, "data_state": data_state,
                                 "comparable_series": comparable_count,
                                 "observed_series": len(series),
                                 "baseline_samples": baseline_samples, "verdict": verdict,
                                 "proposed_action": receipt["proposed_action"],
                                 "owner_confirmation_required": True,
                                 "entries": entries})
    return {"schema": STATUS_SCHEMA, "status": "FEEDBACK_RECORDED",
            "window": window, "experience_count": len(experiences),
            "receipts": all_receipts, "metrics_copied": False,
            "owner_confirmation_required": True}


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
    positive = [item for item in experiences if not item.get("anti_pattern")]
    anti = [item for item in experiences if item.get("anti_pattern")]
    if not experiences:
        return "\n".join(lines + ["No experience recorded yet.", ""]) + "\n"
    order = {stage: index for index, stage in enumerate(EVIDENCE_STAGES)}

    def render(experience: Dict[str, Any]) -> List[str]:
        applies = experience["applies_to"]
        stage = experience["evidence_stage"]
        grade = EVIDENCE_GRADE[stage]
        rows = [
            f"## {experience['experience_id']} — {experience['mechanism_key']}",
            "",
            f"- Stage: `{stage}` ({grade}); cases: {len(experience['case_ids'])}; "
            f"publications: {len(experience.get('publications') or [])}",
            f"- Applies to: topics={', '.join(applies['topics'])}; "
            f"audience={', '.join(applies['audience'])}; "
            f"languages={', '.join(applies['languages'])}; "
            f"purposes={', '.join(applies['purposes'])}; "
            f"formats={', '.join(applies.get('formats') or ['unknown'])}",
            f"- Mechanism: {experience['statement']}",
            f"- Transfer: {experience['transfer']}",
            f"- Boundary / counter-evidence: {experience['boundary']}",
        ]
        if stage == "hypothesis":
            rows.append(f"- Usage limit: {HYPOTHESIS_LIMIT}")
        elif stage == "paused":
            rows.append("- Historical review only: paused; never apply as a positive mechanism.")
        elif stage == "insufficient":
            rows.append("- Not recommended: insufficient evidence; keep as research only.")
        if experience.get("anti_pattern"):
            rows.append(f"- Risk to avoid: {experience.get('risk_note') or 'unspecified'}")
        rows.append("")
        return rows

    for experience in sorted(positive, key=lambda item: (
            order.get(item["evidence_stage"], 99), item["experience_id"])):
        lines += render(experience)
    if anti:
        lines += ["## Anti-patterns — risk identification only, never recommendations", ""]
        for experience in sorted(anti, key=lambda item: item["experience_id"]):
            lines += render(experience)
    return "\n".join(lines) + "\n"


def digest(directory: Path) -> Dict[str, Any]:
    """Regenerate the human/Agent-readable digest from the JSON ledger."""
    directory = resolve_directory(directory)
    with _ledger_lock(directory):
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
    retrievals = _load_retrievals(directory)
    feedbacks = _load_feedback(directory)
    case_ids = {case["case_id"] for case in cases}
    experience_ids = {experience["experience_id"] for experience in document["experiences"]}
    retrieval_ids = {item.get("retrieval_id") for item in retrievals}
    application_ids = {item.get("application_id") for item in applications}
    problems: List[str] = []
    stale_snapshots = 0
    legacy_stage_unknown = 0
    seen_keys = set()
    seen_cases = set()
    publication_urls = 0
    for case in cases:
        if case.get("case_id") in seen_cases:
            problems.append("duplicate case_id: " + str(case.get("case_id")))
        seen_cases.add(case.get("case_id"))
    for experience in document["experiences"]:
        if experience["mechanism_key"] in seen_keys:
            problems.append("duplicate mechanism_key: " + experience["mechanism_key"])
        seen_keys.add(experience["mechanism_key"])
        missing = sorted(set(experience["case_ids"]) - case_ids)
        if missing:
            problems.append(f"{experience['experience_id']} references missing cases: "
                            + ", ".join(missing))
        if experience.get("anti_pattern") and not experience.get("risk_note"):
            problems.append(f"{experience['experience_id']} is an anti-pattern without risk_note")
        for publication in experience.get("publications") or []:
            if _STATUS_URL.match(str(publication.get("status_url") or "")):
                publication_urls += 1
            if publication.get("application_id") not in application_ids:
                problems.append(
                    f"{experience['experience_id']} publication "
                    f"{publication.get('content_id')} has no application receipt")
        if experience["evidence_stage"] == "self_supported":
            refusal = _self_supported_refusal(directory, experience)
            if refusal:
                problems.append(f"{experience['experience_id']} claims self_supported: {refusal}")
    for case in cases:
        for key in _FORBIDDEN_KEYS | _INPUT_ONLY_KEYS:
            if key in case:
                problems.append(f"{case['case_id']} stores forbidden field {key}")
    for application in applications:
        if application.get("experience_id") not in experience_ids:
            problems.append(f"{application.get('application_id')} references missing experience: "
                            + str(application.get("experience_id")))
        if application.get("retrieval_id") not in retrieval_ids:
            problems.append(f"{application.get('application_id')} has no retrieval receipt")
        else:
            retrieval = next(item for item in retrievals
                             if item.get("retrieval_id") == application.get("retrieval_id"))
            if application.get("experience_id") not in (retrieval.get("returned") or []):
                problems.append(
                    f"{application.get('application_id')} applies an experience its retrieval "
                    "did not return")
        experience = next((item for item in document["experiences"]
                           if item["experience_id"] == application.get("experience_id")), None)
        if not application.get("evidence_stage_at_application"):
            # A historical receipt written before the stage was recorded. It is
            # reported as unknown, never back-filled with the current stage.
            legacy_stage_unknown += 1
        if experience is not None and application.get("experience_sha256"):
            if application["experience_sha256"] != _experience_digest(experience):
                stale_snapshots += 1
    for receipt in feedbacks:
        if receipt.get("experience_id") not in experience_ids:
            problems.append(f"{receipt.get('feedback_id')} references missing experience: "
                            + str(receipt.get("experience_id")))
    digest_path = directory / DIGEST_FILE
    if not digest_path.is_file():
        problems.append("experience-digest.md is missing")
    else:
        expected = _digest_text(document["experiences"])
        if digest_path.read_text(encoding="utf-8") != expected:
            problems.append("experience-digest.md is stale; run 'digest'")
    interrupted = sorted(path.name for path in directory.glob("*.tmp"))
    if interrupted:
        problems.append("interrupted write left temporary files: " + ", ".join(interrupted))
    files = {}
    for name in (CASES_FILE, EXPERIENCES_FILE, DIGEST_FILE, APPLICATIONS_FILE,
                 FEEDBACK_FILE):
        path = directory / name
        files[name] = _sha256(path.read_text(encoding="utf-8")) if path.exists() else None
    return {
        "schema": STATUS_SCHEMA,
        "status": "VERIFIED" if not problems else "PROBLEMS",
        "case_count": len({identity for case in cases if (identity := _verified_case_id(case))}),
        "unverified_case_count": sum(_verified_case_id(case) is None for case in cases),
        "observation_count": len(_read_jsonl(directory / CASES_FILE)),
        "experience_count": len(document["experiences"]),
        "application_count": len(applications),
        "feedback_count": len(feedbacks),
        "evidence_stages": {stage: sum(1 for item in document["experiences"]
                                       if item["evidence_stage"] == stage)
                            for stage in EVIDENCE_STAGES},
        "anti_pattern_count": sum(1 for item in document["experiences"]
                                  if item.get("anti_pattern")),
        "publications_with_status_url": publication_urls,
        "stale_application_snapshots": stale_snapshots,
        "applications_missing_evidence_stage": legacy_stage_unknown,
        "single_writer": True,
        "lock_file": LOCK_FILE,
        "raw_text_stored": False,
        "files": files,
        "problems": problems,
    }
