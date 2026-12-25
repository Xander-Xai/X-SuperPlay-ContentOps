"""The long-form record: a Longer Post or an X Article, and everything it refuses.

Why this is a separate record
-----------------------------
A short post is one body of at most 280 weighted characters, optionally with one
1600x900 card. A long form is a different artefact: it carries a title or an
ordered section structure, a cover, media placed inside the body, a frozen fact
source that the prose and the charts both read, and a delivery package a person
pastes into an editor. Grading it through :mod:`contentops.publish.x_post`
would mean relaxing the 280/3 check that protects every short post, so the short
gate keeps its authority and this module grades ``contentops.x-longform/v1``.

The rules that actually prevent the failures this repository has already seen
---------------------------------------------------------------------------
Every rule below exists because a real production session hit that failure:

- **A research report is not an article.** The record needs a reader problem, one
  core judgement, counter-evidence and an action, not a dump.
- **A stale number in a picture.** Body and media must both read one frozen fact
  source, every number must name the claim, unit and basis it came from, and the
  number's digits must occur in that claim's own verified quotes. Editing the
  source invalidates the record by digest.
- **Four images became one triptych.** One media entry is one deliverable; a
  composite is refused by name, and two entries may not point at one file.
- **The cover became a price table.** A cover entry may not be a data entry and
  may not carry a price table or a value list.
- **A complete long draft with no owner input.** The originality block is reused
  from the short-post gate, unchanged.
- **The format chosen after the writing.** The format is a field on the record
  and its profile decides which structural rules apply.
- **Prose passed review, pictures did not.** A record is not ready while any
  media entry is missing, truncated, undecodable or unbound to the frozen facts,
  and a review does not survive an edit to the text or the picture set.

What this cannot do
-------------------
It cannot judge whether the writing is good, whether the cover is attractive or
whether X will accept the length. Those are a person's calls and the editor's,
which is why ``production_ready`` stays ``False`` on every receipt and every
long-form profile declares its platform confirmation as ``NOT_CONFIRMED``.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
from decimal import Decimal, DecimalException
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

from contentops.evidence.claim_ledger import ClaimLedger, ClaimLedgerError
from contentops.media.rights_gate import RightsError, validate_request_rights
from contentops.evidence.source_artifact import SourceArtifactError, build_artifacts
from contentops.evidence.text_matching import quote_occurs
from contentops.publish import x_editorial, x_formats, x_image, x_text
from contentops.publish.x_post import Issue, check_originality, valid_status_url
from contentops.publish.x_tables import PENDING_STATUS
from contentops.publish.x_paths import resolve_inside, safe_relative
from contentops.workflow import preresearch
from contentops.publish import x_longform_quantity as quantity

__all__ = [
    "DELIVERY_CODES",
    "MEDIA_CODES",
    "PRODUCTION_KINDS",
    "SCHEMA",
    "LongformFormatError",
    "delivery_verdict",
    "load_longform",
    "longform_verdict",
    "review_digest",
    "validate_delivery",
    "validate_longform",
]

SCHEMA = "contentops.x-longform/v1"
ACCEPTED_SCHEMAS = (SCHEMA,)

#: How a piece of media came to exist. ``generated_support`` is the only kind a
#: model produced, and it can never take a data or evidence role.
PRODUCTION_KINDS = (
    "deterministic_html",
    "deterministic_raster",
    "real_capture",
    "generated_support",
    "existing_licensed",
)

MEDIA_ROLES = ("cover", "data", "evidence", "diagram", "share_card")

#: Roles that assert a measured fact. A generated visual may not take one.
CLAIM_BEARING_ROLES = ("data", "evidence")

#: The codes that mean "the record is sound; a picture is not there yet".
MEDIA_CODES = frozenset({
    "MEDIA_ABSENT",
    "MEDIA_NOT_RASTER",
    "MEDIA_DIGEST_MISMATCH",
    "MEDIA_ALT_MISSING",
    "MEDIA_COUNT_MISMATCH",
    "COVER_MISSING",
})

#: The codes only the delivery gate raises: a record can be a well-formed draft
#: without them, and can never be handed to a person as ready with them.
DELIVERY_CODES = frozenset({
    "RESEARCH_REQUIRED",
    "RESEARCH_STALE",
    "RESEARCH_TOPIC_MISMATCH",
    "RESEARCH_INTENT_UNBOUND",
    "FACTS_ARTIFACTS_MISSING",
    "FACTS_UNVERIFIED",
    "REVIEW_NOT_CURRENT",
})

def _numeric_core(text: str) -> str:
    return quantity.core(text)


def _normalise_topic(text: str) -> str:
    return " ".join(re.sub(r"[^\w一-鿿]+", " ", str(text or "")).lower().split())

#: Structural fields a long form must answer. ``sources_note`` is where the
#: update date and the citation list live, so a reader can tell how old a
#: number is without opening the research tree.
REQUIRED_PROSE_FIELDS = (
    "hook",
    "core_judgment",
    "counter_evidence",
    "action",
    "sources_note",
)

#: Refused: one entry that is really several pictures. The field is named so the
#: refusal points at the exact mistake rather than a generic schema complaint.
COMPOSITE_FLAGS = ("composite_of", "panel_count", "panels")


class LongformFormatError(ValueError):
    """The file is not a readable ``contentops.x-longform/v1`` record."""


def load_longform(path: Path) -> Dict[str, Any]:
    """Read a record. A wrong schema is a format error, not a refusal."""
    path = Path(path)
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise LongformFormatError(f"{path} does not exist") from exc
    except json.JSONDecodeError as exc:
        raise LongformFormatError(f"{path} is not valid JSON: {exc}") from exc
    if not isinstance(record, dict):
        raise LongformFormatError(f"{path} is a {type(record).__name__}, not an object")
    if record.get("schema") not in ACCEPTED_SCHEMAS:
        raise LongformFormatError(
            f"{path} declares schema {record.get('schema')!r}; this gate owns "
            f"{list(ACCEPTED_SCHEMAS)!r}")
    return record


# ---------------------------------------------------------------------------
# small readers
# ---------------------------------------------------------------------------


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _media_entries(record: Mapping[str, Any]) -> List[Dict[str, Any]]:
    media = record.get("media")
    if not isinstance(media, list):
        return []
    return [entry for entry in media if isinstance(entry, dict)]


def _body_text(record: Mapping[str, Any]) -> str:
    """All prose in the record, joined for the editorial and label checks."""
    pieces: List[str] = []
    for field in REQUIRED_PROSE_FIELDS:
        value = record.get(field)
        if isinstance(value, str) and value.strip():
            pieces.append(value)
    body = record.get("body")
    if isinstance(body, dict):
        parts = body.get("parts")
        if isinstance(parts, list):
            pieces.extend(str(part) for part in parts)
        sections = body.get("sections")
        if isinstance(sections, list):
            for section in sections:
                if not isinstance(section, dict):
                    continue
                heading = section.get("heading")
                if isinstance(heading, str):
                    pieces.append(heading)
                paragraphs = section.get("paragraphs")
                if isinstance(paragraphs, list):
                    pieces.extend(str(item) for item in paragraphs)
    return "\n".join(pieces)


def _resolve(root: Optional[Path], ref: Any) -> Optional[Path]:
    """Resolve a repo- or project-relative reference, refusing an escape."""
    text = str(ref or "").strip()
    if not text or safe_relative(text) is None:
        return None
    if root is not None:
        candidate = resolve_inside(Path(root), text)
        if candidate is not None and candidate.exists():
            return candidate
    return resolve_inside(Path(__file__).resolve().parents[3], text)


# ---------------------------------------------------------------------------
# facts: one frozen source, read by prose and pictures alike
# ---------------------------------------------------------------------------


def _resolve_media(root: Optional[Path], ref: Any) -> Optional[Path]:
    """Resolve a media reference inside the project only.

    The package has to name a file a person can find next to the record, and a
    receipt may never carry an absolute host path. A reference that only resolves
    against the repository root is therefore refused here rather than accepted by
    ``--check`` and rejected by ``--package``.
    """
    if root is None:
        return None
    text = str(ref or "").strip()
    if not text or safe_relative(text) is None:
        return None
    return resolve_inside(Path(root), text)


def _verify_ledger_artifacts(facts: Mapping[str, Any], ledger: ClaimLedger,
                             root: Optional[Path]) -> List[Issue]:
    """Prove the ledger is backed by files that exist and still match.

    ``ClaimLedger.load`` parses structure only; it does not check that a quote
    occurs in anything. Without this step a hand-written ledger with invented
    quotes passes every downstream check, which makes the whole frozen-facts
    mechanism decorative. ``facts.artifacts`` is the same source-ref shape the
    video line already uses, so ``build_artifacts`` is the existing verifier, not
    a second one.
    """
    refs = facts.get("artifacts")
    if not refs:
        # A draft may omit it; the delivery gate is what requires it.
        return []
    if not isinstance(refs, list):
        return [Issue("FACTS_UNVERIFIED",
                      "facts.artifacts must be a list of source references; "
                      f"it is a {type(refs).__name__}")]
    if any(not isinstance(ref, dict) or
           not re.fullmatch(r"[0-9a-fA-F]{64}", str(ref.get("sha256") or ""))
           for ref in refs):
        return [Issue("FACTS_UNVERIFIED", "each cited source artifact needs its original frozen SHA-256")]
    base = Path(root) if root is not None else Path(__file__).resolve().parents[3]
    try:
        artifacts = build_artifacts(refs, repo_root=base)
    except (SourceArtifactError, OSError, ValueError) as exc:
        return [Issue("FACTS_UNVERIFIED",
                      f"facts.artifacts does not describe real files under "
                      f"{base.name}: {exc}")]
    problems = ledger.verify(artifacts, base)
    for claim in ledger.claims:
        eligible = [artifacts[aid] for aid in claim.artifacts
                    if aid in artifacts and artifacts[aid].evidence_capable]
        texts = [(a.path, a.text(base) or "") for a in eligible]
        for quote in claim.quotes:
            if not any(quote_occurs(quote, text, path) for path, text in texts):
                problems.append(f"{claim.id}: a declared quote does not occur in its frozen evidence")
    return [Issue("FACTS_UNVERIFIED", problem) for problem in problems]


def _check_facts(record: Mapping[str, Any], root: Optional[Path],
                 media: List[Dict[str, Any]]) -> Tuple[List[Issue], Optional[ClaimLedger], Dict[str, Any]]:
    """Bind the record to one frozen fact source, and refuse a stale binding.

    ``facts.locked_sha256`` is the point. A record proves *which* version of the
    numbers it was written against; editing the ledger afterwards makes the
    record ``FACTS_STALE`` rather than silently re-scoring old prose against new
    data. That is the mechanism behind "after the facts change, the affected
    text and charts re-enter review".
    """
    issues: List[Issue] = []
    facts = record.get("facts")
    if not isinstance(facts, dict):
        return ([Issue("FACTS_MISSING",
                       "the record has no facts block; long-form prose and data "
                       "images must both read one frozen fact source, or the "
                       "number in the picture cannot be checked against the "
                       "number in the text")], None, {})

    ref = str(facts.get("ledger_ref") or "").strip()
    locked = str(facts.get("locked_sha256") or "").strip().lower()
    frozen_at = str(facts.get("frozen_at") or "").strip()
    checked_at = str(facts.get("checked_at") or "").strip()
    if not ref:
        issues.append(Issue("FACTS_MISSING",
                            "facts.ledger_ref is empty; name the claim ledger this "
                            "record was written against"))
    if not locked:
        issues.append(Issue("FACTS_UNLOCKED",
                            "facts.locked_sha256 is empty; without a digest, editing "
                            "the facts later cannot invalidate this record"))
    for name, value in (("frozen_at", frozen_at), ("checked_at", checked_at)):
        if not value:
            issues.append(Issue("FACTS_MISSING",
                                f"facts.{name} is empty; a reader must be able to "
                                "tell when the data was frozen and when it was last "
                                "verified"))
    path = _resolve(root, ref)
    if path is None or not path.is_file():
        issues.append(Issue("FACTS_ABSENT",
                            f"facts.ledger_ref {ref!r} is not a readable file inside "
                            "the repository or the project"))
        return issues, None, {}

    raw = path.read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    if locked and actual.lower() != locked:
        issues.append(Issue("FACTS_STALE",
                            f"facts.ledger_ref {ref!r} is now {actual[:12]}… but the "
                            f"record locked {locked[:12]}…; the data changed after "
                            "this draft was written, so the prose and every data "
                            "image must be re-checked against the new version"))
        return issues, None, {}

    try:
        data = json.loads(raw)
        ledger = ClaimLedger.from_payload(data)
    except ClaimLedgerError as exc:
        issues.append(Issue("FACTS_INVALID", f"{ref!r} is not a claim ledger: {exc}"))
        return issues, None, {}
    except (OSError, ValueError) as exc:
        issues.append(Issue("FACTS_INVALID", f"{ref!r} could not be read: {exc}"))
        return issues, None, {}

    known = set(ledger.by_id())
    issues.extend(_verify_ledger_artifacts(facts, ledger, root))
    declared = [str(item) for item in (facts.get("claims") or [])]
    missing = sorted(set(declared) - known)
    if missing:
        issues.append(Issue("FACTS_CLAIM_UNKNOWN",
                            f"facts.claims names {missing}, which the ledger does not "
                            f"carry; it has {sorted(known)}"))

    # Every data or evidence entry must cite claims that exist in this ledger.
    for entry in media:
        if str(entry.get("role") or "") not in CLAIM_BEARING_ROLES:
            continue
        cited = [str(item) for item in (entry.get("claims") or [])]
        if not cited:
            issues.append(Issue("MEDIA_CLAIMS_MISSING",
                                f"media {entry.get('id')!r} takes role "
                                f"{entry.get('role')!r} but cites no claim; a chart "
                                "or a capture without a bound claim cannot be "
                                "checked against the body"))
            continue
        unknown = sorted(set(cited) - known)
        if unknown:
            issues.append(Issue("FACTS_CLAIM_UNKNOWN",
                                f"media {entry.get('id')!r} cites {unknown}, which the "
                                "frozen ledger does not carry"))
        if str(entry.get("facts_ref") or "").strip() not in ("", ref):
            issues.append(Issue("FACTS_SPLIT_SOURCE",
                                f"media {entry.get('id')!r} names a different fact "
                                f"source ({entry.get('facts_ref')!r}) than the record "
                                f"({ref!r}); the text and the picture would be "
                                "checking different numbers"))
    return issues, ledger, {c["id"]: c.get("quantities", []) for c in data["claims"]}


def _check_sections(record: Mapping[str, Any], ledger: Optional[ClaimLedger]) -> List[Issue]:
    """Each article section cites claims from the frozen ledger, or none."""
    body = record.get("body")
    if not isinstance(body, dict):
        return [Issue("BODY_MISSING", "the record has no body object")]
    sections = body.get("sections")
    if not isinstance(sections, list) or not sections:
        return [Issue("SECTION_MISSING", "an article needs ordered body sections")]
    issues: List[Issue] = []
    seen: List[str] = []
    known = set(ledger.by_id()) if ledger is not None else set()
    for index, section in enumerate(sections, start=1):
        if not isinstance(section, dict):
            issues.append(Issue("SECTION_INVALID", f"section {index} is not an object"))
            continue
        identifier = str(section.get("id") or "").strip()
        if not identifier:
            issues.append(Issue("SECTION_INVALID",
                                f"section {index} has no id; inline media placement "
                                "is expressed against it"))
        elif identifier in seen:
            issues.append(Issue("SECTION_DUPLICATE",
                                f"section id {identifier!r} appears twice; media "
                                "placement would be ambiguous"))
        else:
            seen.append(identifier)
        if not str(section.get("heading") or "").strip():
            issues.append(Issue("SECTION_INVALID", f"section {index} has no heading"))
        paragraphs = section.get("paragraphs")
        if not isinstance(paragraphs, list) or not any(
                str(item or "").strip() for item in paragraphs):
            issues.append(Issue("SECTION_EMPTY",
                                f"section {index} has no prose; a heading with no "
                                "body is a table of contents, not an article"))
        claims = section.get("claims")
        if claims is not None:
            if not isinstance(claims, list):
                issues.append(Issue("SECTION_INVALID",
                                    f"section {index} claims must be a list"))
            else:
                unknown = sorted({str(item) for item in claims} - known)
                if unknown and ledger is not None:
                    issues.append(Issue("FACTS_CLAIM_UNKNOWN",
                                        f"section {index} cites {unknown}, which the "
                                        "frozen ledger does not carry"))
    return issues


def _calculation_matches(fact: dict, known: dict) -> bool:
    """Evaluate a bounded, declarative two-input calculation, never executable text."""
    calc = fact.get("calculation")
    if not isinstance(calc, dict):
        return False
    operands, sources = calc.get("operands"), calc.get("operand_sources")
    if not isinstance(operands, list) or len(operands) != 2 or not isinstance(sources, list) or len(sources) != 2:
        return False
    try:
        a, b = (Decimal(str(x)) for x in operands)
        result = Decimal(str(calc["result"]))
        if not all(x.is_finite() and abs(x.adjusted()) <= 18 for x in (a, b, result)):
            return False
        for value, src in zip((a, b), sources):
            if not isinstance(src, str):
                return False
            if src.startswith("assumption:"):
                excerpt = src.partition(":")[2].strip()
                if not excerpt or not any(excerpt in st for st in fact.get("statements", [])):
                    return False
                text = excerpt
            else:
                if src not in known:
                    return False
                text = " ".join(known[src].quotes)
            values = {Decimal(v.replace(",", "")) for v in re.findall(r"[-+]?\d[\d,]*(?:\.\d+)?", text)}
            if value not in values:
                return False
        operations = {"multiply": lambda: a * b, "divide": lambda: a / b,
                      "subtract": lambda: a - b, "add": lambda: a + b}
        return result == operations[calc["op"]]() == Decimal(_numeric_core(fact["text"]))
    except (ValueError, KeyError, TypeError, DecimalException):
        return False


def _check_numbers(record: Mapping[str, Any], ledger: Optional[ClaimLedger],
                   media: List[Dict[str, Any]], frozen_quantities: Mapping[str, Any]) -> List[Issue]:
    """Every number names its claim, unit and basis.

    A value without a unit is how "3x faster" and "3x the price" end up in the
    same picture. ``theoretical`` is required rather than optional: a derived
    cost and an observed charge are different claims, and only one of them was
    measured.
    """
    numbers = record.get("numbers")
    if numbers is not None and not isinstance(numbers, list):
        return [Issue("NUMBER_INVALID", "numbers must be a list")]
    issues: List[Issue] = []
    known = ledger.by_id() if ledger is not None else {}
    displayed = [*_body_text(record).splitlines(), str(record.get("title") or ""),
                 str(record.get("subtitle") or ""), *(str(m.get("alt") or "") for m in media)]
    body = "\n".join(displayed)
    media_ids = {str(entry.get("id") or "") for entry in media}
    values_by_media: Dict[str, List[str]] = {}
    for entry in media:
        values = entry.get("values")
        if isinstance(values, list):
            values_by_media[str(entry.get("id") or "")] = [str(v) for v in values]

    declared = numbers if isinstance(numbers, list) else []
    bound_cores = {_numeric_core(entry.get("text")) for entry in declared
                   if isinstance(entry, dict)} - {""}

    # Every quantitative token in the prose must be bound. A missing or partial
    # ``numbers`` block used to mean "no check ran", which is exactly how a body
    # number and the chart disagree.
    for token, core in sorted(set(quantity.tokens(body))):
        if core and core not in bound_cores:
            issues.append(Issue("NUMBERS_UNBOUND",
                                f"the body shows {token!r}, which no numbers entry "
                                "binds; a value that is not bound to a claim, unit "
                                "and basis cannot be checked against the source"))

    # A signed claim may approve more than one phrasing (e.g. a translation).
    # Match whole displayed lines, not a numeric substring inside altered prose.
    # Distinct claims can carry the same digits; collect the admissible lines
    # per value and never permit one approved value to justify a different one.
    approved_lines: Dict[str, set] = {}
    for index, number in enumerate(declared, start=1):
        if not isinstance(number, dict):
            issues.append(Issue("NUMBER_INVALID", f"number {index} is not an object"))
            continue
        text = str(number.get("text") or "").strip()
        claim_id = str(number.get("claim_id") or "").strip()
        if not text:
            issues.append(Issue("NUMBER_INVALID",
                                f"number {index} has no text; the exact string shown "
                                "in the body or the picture is what gets checked"))
        claim = known.get(claim_id)
        typed = frozen_quantities.get(claim_id) or []
        matches = [f for f in typed if isinstance(f, dict) and
                   all(f.get(k) == number.get(k) for k in ("text", "unit", "basis", "theoretical"))] if isinstance(typed, list) else []
        binding = matches[0] if len(matches) == 1 else {}
        lines = binding.get("statements")
        is_derived = binding.get("calculation") is not None
        if not binding or not isinstance(lines, list) or not lines or not all(isinstance(line, str) and line.strip() for line in lines):
            issues.append(Issue("NUMBER_CONTEXT_UNVERIFIED",
                                f"{claim_id}: value, unit, basis, theoretical flag and approved wording must match one frozen quantity"))
        else:
            approved_lines.setdefault(_numeric_core(text), set()).update(line.strip() for line in lines)
            if (is_derived or binding.get("theoretical")) and (
                    binding.get("theoretical") is not True
                    or not quantity.labels_estimate(binding, lines)
                    or not _calculation_matches(binding, known)):
                issues.append(Issue("CALCULATION_UNVERIFIED",
                                    f"{claim_id}: calculated figures need reproducible source-bound arithmetic"))
        if claim_id not in known and ledger is not None:
            issues.append(Issue("NUMBER_CLAIM_UNKNOWN",
                                f"number {text or index!r} names claim {claim_id!r}, "
                                "which the frozen ledger does not carry"))
        elif claim is not None and text and not is_derived:
            source_quote = binding.get("source_quote")
            if (not isinstance(source_quote, str) or source_quote not in claim.quotes
                    or not isinstance(lines, list)
                    or not quantity.supports_direct(binding, source_quote, lines)):
                issues.append(Issue("NUMBER_NOT_IN_CLAIM",
                                    f"{claim_id}: require the exact verified source quote and matching "
                                    "value, currency, denominator, scope and evidence basis"))
        for field in ("unit", "basis"):
            if not str(number.get(field) or "").strip():
                issues.append(Issue("NUMBER_UNIT_MISSING",
                                    f"number {text or index!r} has no {field}; a value "
                                    "without a unit or a stated basis cannot be "
                                    "compared with anything"))
        if not isinstance(number.get("theoretical"), bool):
            issues.append(Issue("NUMBER_BASIS_UNSTATED",
                                f"number {text or index!r} must declare "
                                "theoretical: true or false — a derived estimate and "
                                "an observed charge are different claims"))
        image_id = str(number.get("image_id") or "").strip()
        where = text and (text in body or text in " ".join(values_by_media.get(image_id, [])))
        if text and not where:
            issues.append(Issue("NUMBER_UNPLACED",
                                f"number {text!r} appears in neither the body nor "
                                f"media {image_id or '<unspecified>'}; a bound number "
                                "nobody shows is a note, not a claim"))
        if image_id and image_id not in media_ids:
            issues.append(Issue("NUMBER_UNPLACED",
                                f"number {text or index!r} names media {image_id!r}, "
                                "which the record does not carry"))
    # Check each occurrence separately; an accurately stated occurrence must not
    # launder a second occurrence with a different currency or denominator.
    for line in displayed:
        # A known value still needs context if expressed without a currency
        # symbol (including Chinese prose and "2.50 USD"). Do not match the
        # middle of another number.
        cores = {_numeric_core(t) for t in re.findall(r"\d[\d,]*(?:\.\d+)?", line)} | {v for _, v in quantity.tokens(line)}
        for core in cores & approved_lines.keys():
            if core in approved_lines and line.strip() not in approved_lines[core]:
                issues.append(Issue("NUMBER_WORDING_MISMATCH",
                                    f"{core!r} occurs outside its frozen, source-reviewed wording: {line!r}"))
    return issues


# ---------------------------------------------------------------------------
# media
# ---------------------------------------------------------------------------


DATA_RENDER_ENVELOPE = "x-frozen-facts-table/v1"
MAX_FACT_FONT_BYTES = 32 * 1024 * 1024


def render_data_chart(ledger_path: Path, values: list, claim_ids: list, *,
                      font_bytes: Optional[bytes] = None):
    """Replay a local, deterministic fact card. Never trust producer-declared pixels.

    Draw exact text/unit/basis from the frozen ledger. Use the bundled ASCII
    default, or replay with explicitly supplied, project-local font bytes for
    Unicode. No platform-font fallback is allowed. Every row names one claim.

    """
    from PIL import Image, ImageDraw, ImageFont
    ledger = json.loads(Path(ledger_path).read_bytes())
    rows = []
    for value, claim_id in zip(values, claim_ids, strict=True):
        matches = [q for c in ledger["claims"] if c["id"] == claim_id
                   for q in c.get("quantities", []) if q.get("text") == value]
        if len(matches) != 1:
            raise ValueError("a chart row must name exactly one frozen value")
        q = matches[0]
        row = f"{claim_id}: {q['text']} | {q['unit']} | {q['basis']}"
        if not row.isprintable() or len(row) > 70:
            raise ValueError("use compact printable fact-card rows")
        if not row.isascii() and font_bytes is None:
            raise ValueError("Unicode fact-card rows require a locally pinned font")
        rows.append(row)
    if not 1 <= len(rows) <= 8:
        raise ValueError("provide one to eight fact-card rows")
    card = Image.new("RGB", (800, 160 + 56 * len(rows)), "#111b2c")
    draw = ImageDraw.Draw(card)
    if font_bytes is None:
        font = ImageFont.load_default(size=19)
    else:
        if not font_bytes or len(font_bytes) > MAX_FACT_FONT_BYTES:
            raise ValueError("pinned font is empty or oversized")
        # Use exactly the captured binary, not a machine's font search path.
        font = ImageFont.truetype(io.BytesIO(font_bytes), size=19, layout_engine=ImageFont.Layout.BASIC)
        missing = bytes(font.getmask(chr(0x10ffff)))
        symbols = set("FROZEN FACTS / VALUE - UNIT - BASIS".join(rows))
        for char in symbols - {" "}:
            mask = bytes(font.getmask(char))
            if not mask or not any(mask) or mask == missing:
                raise ValueError(f"pinned font does not render U+{ord(char):04X}")
    if any(draw.textlength(row, font=font) > 752 for row in rows):
        raise ValueError("a fact-card row exceeds its usable width")
    draw.text((24, 28), "FROZEN FACTS   /   VALUE - UNIT - BASIS", fill="#b9daff", font=font)
    for index, row in enumerate(rows):
        draw.text((24, 88 + 56 * index), row, fill="white", font=font)
    return card


def _check_render(entry: Mapping[str, Any], identifier: str,
                  root: Optional[Path], record: Mapping[str, Any]) -> List[Issue]:
    """A deterministic chart proves its input and the values it drew.

    Without this, ``production: deterministic_html`` is a claim about a
    process nobody can see, and a chart that says 400 while the body says 40
    passes. The check is deliberately narrow — an input file with a digest and
    the exact strings drawn — because it cannot and should not try to read the
    pixels.
    """
    issues: List[Issue] = []
    render = entry.get("render")
    if not isinstance(render, dict):
        return [Issue("RENDER_INPUT_MISSING",
                      f"data image {identifier!r} declares no render block; a "
                      "deterministic chart records the input file it was rendered "
                      "from and the values it drew")]
    input_ref = str(render.get("input_ref") or "").strip()
    locked = str(render.get("input_sha256") or "").strip().lower()
    facts = record.get("facts") or {}
    if input_ref != facts.get("ledger_ref") or locked != facts.get("locked_sha256"):
        issues.append(Issue("RENDER_INPUT_MISMATCH",
                            f"{identifier}: render directly from the locked claim ledger, not a separately frozen copy"))
    values = render.get("values")
    if not input_ref or not locked:
        issues.append(Issue("RENDER_INPUT_MISSING",
                            f"data image {identifier!r} render block needs "
                            "input_ref and input_sha256"))
    if not isinstance(values, list) or not values:
        issues.append(Issue("RENDER_VALUES_MISSING",
                            f"data image {identifier!r} render block needs the values "
                            "it drew; an unlisted value cannot be compared with the "
                            "body"))
        values = []
    if input_ref and locked:
        path = _resolve_media(root, input_ref)
        if path is None or not path.is_file():
            issues.append(Issue("RENDER_INPUT_MISSING",
                                f"data image {identifier!r} names render input "
                                f"{input_ref!r}, which is not a readable file"))
        else:
            actual = _sha256_file(path)
            if actual != locked:
                issues.append(Issue("RENDER_INPUT_MISMATCH",
                                    f"data image {identifier!r} was rendered from a "
                                    f"file now at {actual[:12]}… but the record locked "
                                    f"{locked[:12]}…; the chart and the body may show "
                                    "different data"))

    drawn = [str(item) for item in values]
    bound = {str(n.get("text") or "") for n in record.get("numbers") or []
             if isinstance(n, dict) and n.get("image_id") == identifier}
    if set(drawn) != bound:
        issues.append(Issue("RENDER_VALUES_MISMATCH",
                            f"{identifier}: every drawn value must match a quantity bound to this chart"))
    declared_values = entry.get("values")
    if isinstance(declared_values, list) and [
            str(item) for item in declared_values] != drawn:
        issues.append(Issue("RENDER_VALUES_MISMATCH",
                            f"data image {identifier!r} lists {declared_values!r} as "
                            f"shown but its render drew {drawn!r}"))

    for number in record.get("numbers") or []:
        if not isinstance(number, dict):
            continue
        if str(number.get("image_id") or "") != identifier:
            continue
        text = str(number.get("text") or "").strip()
        if text and text not in drawn:
            issues.append(Issue("RENDER_VALUES_MISMATCH",
                                f"data image {identifier!r} is bound to number "
                                f"{text!r}, which it does not draw"))
    try:
        from PIL import Image
        if render.get("renderer") != DATA_RENDER_ENVELOPE:
            raise ValueError("data roles require the supported deterministic renderer")
        chart = _resolve_media(root, entry.get("path"))
        source = _resolve_media(root, input_ref)
        bound_rows = [n for n in record.get("numbers") or []
                      if isinstance(n, dict) and n.get("image_id") == identifier]
        keys = [n.get("claim_id") for n in bound_rows]
        if chart is None or source is None or drawn != [n.get("text") for n in bound_rows]:
            raise ValueError("chart rows must bind in order to exactly the declared quantities")
        if set(keys) != set(entry.get("claims") or []):
            raise ValueError("chart scope must match the bound claims")
        font_ref = render.get("font_ref")
        font_sha = render.get("font_sha256")
        font_bytes = None
        if font_ref is not None or font_sha is not None:
            font = _resolve_media(root, font_ref)
            if (font is None or not font.is_file()
                    or font.suffix.lower() not in {".ttf", ".otf", ".ttc"}
                    or font.stat().st_size > MAX_FACT_FONT_BYTES
                    or not isinstance(font_sha, str)
                    or not re.fullmatch(r"[0-9a-f]{64}", font_sha)):
                raise ValueError("pinned font must be a bounded project-local TTF/OTF/TTC plus a SHA-256")
            with font.open("rb") as handle:
                font_bytes = handle.read(MAX_FACT_FONT_BYTES + 1)
            if len(font_bytes) > MAX_FACT_FONT_BYTES or hashlib.sha256(font_bytes).hexdigest() != font_sha:
                raise ValueError("font bytes differ from the pinned fingerprint")
        expected = render_data_chart(source, drawn, keys, font_bytes=font_bytes)
        with Image.open(chart) as actual:
            if actual.format != "PNG" or actual.size != expected.size or actual.n_frames != 1:
                raise ValueError("chart file does not match the canonical raster format/size")
            if actual.convert("RGBA").tobytes() != expected.convert("RGBA").tobytes():
                raise ValueError("chart pixels differ from the frozen-fact replay")
    except (ImportError, ValueError, TypeError, OSError, KeyError, AttributeError) as exc:
        issues.append(Issue("RENDER_PIXELS_UNVERIFIED", f"{identifier}: {exc}"))
    return issues


def _check_media(record: Mapping[str, Any], root: Optional[Path],
                 profile: x_formats.FormatProfile) -> List[Issue]:
    """One entry is one delivered picture, and its role decides how it was made."""
    issues: List[Issue] = []
    media = _media_entries(record)
    raw_media = record.get("media")
    if raw_media is not None and not isinstance(raw_media, list):
        issues.append(Issue("MEDIA_INVALID",
                            f"media is a {type(raw_media).__name__}; it must be a "
                            "list of picture entries"))
        raw_media = []
    if isinstance(raw_media, list):
        for index, entry in enumerate(raw_media, start=1):
            if not isinstance(entry, dict):
                # Silently skipping this used to shrink the deliverable count and
                # let a malformed record look complete.
                issues.append(Issue("MEDIA_INVALID",
                                    f"media entry {index} is a "
                                    f"{type(entry).__name__}, not an object"))
    raw_count = len(raw_media) if isinstance(raw_media, list) else len(media)

    declared = record.get("deliverables")
    if declared is not None:
        if not isinstance(declared, int) or isinstance(declared, bool) or declared < 0:
            issues.append(Issue("DELIVERABLES_INVALID",
                                f"deliverables is {declared!r}; it is the number of "
                                "separate files this record promises"))
        elif declared != raw_count:
            issues.append(Issue("MEDIA_COUNT_MISMATCH",
                                f"deliverables says {declared} but the record carries "
                                f"{raw_count} media entries; a batch of pictures is "
                                "not one composed sheet"))

    if profile.key == x_formats.ARTICLE and not media:
        issues.append(Issue("COVER_MISSING",
                            "an article needs a cover; the editor will not publish "
                            "one without it"))

    seen: List[str] = []
    seen_files: Dict[str, str] = {}
    covers = 0
    section_ids = {
        str(section.get("id") or "")
        for section in ((record.get("body") or {}).get("sections") or [])
        if isinstance(section, dict)
    }
    for index, entry in enumerate(media, start=1):
        identifier = str(entry.get("id") or "").strip()
        if not identifier:
            issues.append(Issue("MEDIA_INVALID", f"media entry {index} has no id"))
        elif identifier in seen:
            issues.append(Issue("MEDIA_DUPLICATE_ID",
                                f"media id {identifier!r} appears twice; a duplicate id "
                                "silently collapses a deliverable"))
        else:
            seen.append(identifier)

        # Two slots pointing at one file is one picture reported as two. The
        # check is on the resolved path and on the bytes, because renaming a copy
        # is the obvious way around a path-only comparison.
        recorded_path = str(entry.get("path") or "").strip()
        if recorded_path:
            previous = seen_files.get(recorded_path)
            if previous and previous != identifier:
                issues.append(Issue("MEDIA_DUPLICATE_FILE",
                                    f"media {identifier or index!r} and {previous!r} "
                                    f"name the same file {recorded_path!r}; one file "
                                    "is one deliverable"))
            else:
                seen_files[recorded_path] = identifier

        for flag in COMPOSITE_FLAGS:
            if flag in entry:
                issues.append(Issue("MEDIA_COMPOSITE_REFUSED",
                                    f"media {identifier or index!r} declares {flag!r}; "
                                    "four requested pictures are four files, not one "
                                    "triptych or grid"))

        role = str(entry.get("role") or "").strip()
        production = str(entry.get("production") or "").strip()
        if role not in MEDIA_ROLES:
            issues.append(Issue("MEDIA_ROLE_UNKNOWN",
                                f"media {identifier or index!r} role {role!r} is not "
                                f"one of {list(MEDIA_ROLES)}"))
        if production not in PRODUCTION_KINDS:
            issues.append(Issue("MEDIA_PRODUCTION_UNKNOWN",
                                f"media {identifier or index!r} production "
                                f"{production!r} is not one of "
                                f"{list(PRODUCTION_KINDS)}"))

        # The two rules that keep a picture from asserting something nobody did.
        if role in CLAIM_BEARING_ROLES and production == "generated_support":
            issues.append(Issue("MEDIA_GENERATED_CLAIM",
                                f"media {identifier or index!r} is a generated image "
                                f"taking the {role!r} role; a model-produced picture "
                                "may illustrate, never measure. Use deterministic "
                                "HTML for data or a real capture for evidence"))
        if role == "data" and production != "deterministic_raster":
            issues.append(Issue("MEDIA_DATA_NOT_DETERMINISTIC",
                                f"media {identifier or index!r}: a data picture must be reproducible from frozen facts"))
        if role == "evidence" and production != "real_capture":
            issues.append(Issue("MEDIA_EVIDENCE_NOT_CAPTURE",
                                f"media {identifier or index!r} claims to be evidence "
                                f"but was produced by {production!r}; evidence is a "
                                "real screenshot or recording, never a render"))

        if role == "cover":
            covers += 1
            if entry.get("contains_price_table") or entry.get("values"):
                issues.append(Issue("COVER_IS_DATA",
                                    f"cover {identifier or index!r} carries a table or "
                                    "value list; the cover states the subject, the "
                                    "body carries the numbers"))
            cover_copy = entry.get("cover_copy") or {}
            if not isinstance(cover_copy, dict) or not str(
                    cover_copy.get("title") or "").strip():
                issues.append(Issue("COVER_COPY_MISSING",
                                    f"cover {identifier or index!r} has no cover_copy."
                                    "title; a cover without its one main line is a "
                                    "texture, not a cover"))
            elif len(str(cover_copy.get("subtitle") or "").splitlines()) > 1:
                issues.append(Issue("COVER_TOO_BUSY",
                                    f"cover {identifier or index!r} subtitle runs over "
                                    "one line; the cover is a title, a short promise "
                                    "and a subject, not a summary"))

        if profile.inline_media and role != "cover":
            placement = str(entry.get("section") or "").strip()
            if not placement:
                issues.append(Issue("MEDIA_PLACEMENT_MISSING",
                                    f"media {identifier or index!r} has no section; an "
                                    "article places media inside the body"))
            elif placement not in section_ids:
                issues.append(Issue("MEDIA_PLACEMENT_UNKNOWN",
                                    f"media {identifier or index!r} is placed in "
                                    f"section {placement!r}, which the body does not "
                                    "carry"))

        if not str(entry.get("alt") or "").strip():
            issues.append(Issue("MEDIA_ALT_MISSING",
                                f"media {identifier or index!r} has no ALT text"))

        # The file itself: present, raster, and the bytes the record locked.
        path = _resolve_media(root, entry.get("path"))
        if path is None:
            issues.append(Issue("MEDIA_ABSENT",
                                f"media {identifier or index!r} path "
                                f"{entry.get('path')!r} is not a project-relative "
                                "file; a delivered picture lives with the record"))
            continue
        if not path.is_file():
            issues.append(Issue("MEDIA_ABSENT",
                                f"media {identifier or index!r} points at {path}, which "
                                "does not exist"))
            continue
        # Local files only. Main's X image door is contentops.graphic.image_router (CLI: scripts/graphic_image.py).
        # An image_task binding would require the second dispatcher this graft
        # refuses to install, so it is rejected rather than silently trusted.
        if entry.get("image_task") is not None:
            issues.append(Issue(
                "MEDIA_TASK_INVALID",
                f"{identifier}: image_task bindings are not accepted on this "
                "chain; place a local raster in the project (graphic_image.py "
                "writes the X card) and lock its sha256"))
            continue
        if path.suffix.lower() == ".svg":
            issues.append(Issue("MEDIA_NOT_RASTER",
                                f"{path.name} is an SVG; an upload needs a raster"))
            continue
        try:
            x_image.image_facts(path)
        except x_image.UndecodableImage as exc:
            issues.append(Issue("MEDIA_NOT_RASTER", str(exc)))
            continue
        if not x_image.is_complete_raster(path):
            # A header-only file decodes its dimensions and is not a picture.
            # Uploading it would fail in the editor, which is exactly the kind of
            # surprise a delivery gate exists to catch first.
            issues.append(Issue("MEDIA_TRUNCATED",
                                f"{path.name} ends before its image data ends; a "
                                "header is not a delivered picture"))
            continue
        locked = str(entry.get("sha256") or "").strip().lower()
        if locked:
            actual = _sha256_file(path)
            if actual != locked:
                issues.append(Issue("MEDIA_DIGEST_MISMATCH",
                                    f"{path.name} is now {actual[:12]}… but the record "
                                    f"locked {locked[:12]}…; the picture changed after "
                                    "review"))
            else:
                previous = seen_files.get(f"sha256:{actual}")
                if previous and previous != identifier:
                    issues.append(Issue("MEDIA_DUPLICATE_FILE",
                                        f"media {identifier or index!r} and "
                                        f"{previous!r} carry the same bytes; two slots "
                                        "cannot claim one file as two deliverables"))
                else:
                    seen_files[f"sha256:{actual}"] = identifier
        else:
            issues.append(Issue("MEDIA_DIGEST_MISMATCH",
                                f"media {identifier or index!r} records no sha256; an "
                                "unsigned picture cannot be shown to be the one that "
                                "was reviewed"))

        # A data picture made by a deterministic render must prove what it was
        # rendered from: a frozen input file whose digest is recorded, plus the
        # exact values shown. That is the only way an offline gate can say the
        # pixels came from this ledger rather than from a different table.
        if role == "data" and production == "deterministic_raster":
            issues.extend(_check_render(entry, identifier or str(index), root, record))

    if profile.needs_cover and covers != 1:
        issues.append(Issue("COVER_MISSING",
                            f"an article needs exactly one cover entry; this record "
                            f"has {covers}"))
    if profile.key == x_formats.LONGER_POST and covers:
        issues.append(Issue("COVER_UNEXPECTED",
                            "a Longer Post has no separate cover; its first attachment "
                            "is the visual, and an article-only field here would "
                            "suggest the author chose the wrong format"))
    return issues


# ---------------------------------------------------------------------------
# the entry points
# ---------------------------------------------------------------------------


def _check_identity(record: Mapping[str, Any], account: Mapping[str, Any],
                    profile: x_formats.FormatProfile) -> List[Issue]:
    issues: List[Issue] = []
    declared = str(record.get("account_slug") or "").strip()
    expected = str(account.get("slug") or "").strip()
    if declared and expected and declared != expected:
        issues.append(Issue("ACCOUNT_MISMATCH",
                            f"record account_slug is {declared!r} but the account is "
                            f"{expected!r}; one account cannot borrow another's gate"))

    language = str(record.get("language") or "")
    allowed = [str(item) for item in account.get("allowed_languages") or []]
    if allowed and language not in allowed:
        issues.append(Issue("LANGUAGE_UNSUPPORTED",
                            f"language {language!r} is not allowed for this account: "
                            f"{allowed}"))

    pillars = [str(pillar.get("name")) for pillar in account.get("content_pillars") or []
               if isinstance(pillar, dict) and pillar.get("name")]
    mode = str(record.get("mode") or "")
    if not mode:
        issues.append(Issue("MODE_UNKNOWN",
                            f"the record declares no mode; this account publishes "
                            f"{pillars or 'no declared pillars'}"))
    elif pillars and mode not in pillars:
        issues.append(Issue("MODE_UNKNOWN",
                            f"mode {mode!r} is not one of the account's pillars "
                            f"{pillars}"))

    title = str(record.get("title") or "").strip()
    if profile.needs_title and not title:
        issues.append(Issue("TITLE_MISSING",
                            "an article needs a title; it is the one line the reader "
                            "sees before deciding to open it"))
    if not profile.needs_title and title:
        issues.append(Issue("TITLE_UNEXPECTED",
                            "a Longer Post has no title field; put the opening line in "
                            "the body instead of giving the form a heading it lacks"))

    status = str(record.get("status") or "")
    if status not in ("draft", "scheduled", "published", "failed", PENDING_STATUS):
        issues.append(Issue("STATUS_INVALID",
                            f"status is {status!r}; expected draft, scheduled, "
                            "published or failed"))
    url = record.get("status_url")
    if status in ("published", PENDING_STATUS):
        publication = account.get("publication") or {}
        handle = str(publication.get("handle") or "").strip()
        if publication.get("requires_status_url", True) and not str(url or "").strip():
            issues.append(Issue("PUBLISHED_WITHOUT_URL",
                                "status is 'published' but there is no status URL; a "
                                "long form is published when the real link exists"))
        elif str(url or "").strip() and not valid_status_url(url):
            issues.append(Issue("PUBLISHED_URL_INVALID",
                                f"status_url {url!r} is not an "
                                "https://x.com/<handle>/status/<id> link"))
        elif handle and not valid_status_url(url, handle=handle):
            # A link to somebody else's post is not evidence that this account
            # published; the short-post gate refuses the same thing.
            issues.append(Issue("PUBLISHED_URL_FOREIGN",
                                f"status_url {url!r} was not posted by @{handle}; a "
                                "different account's post cannot prove this one went "
                                "out"))
    return issues


def validate_longform(record: Dict[str, Any], account: Dict[str, Any],
                      root: Optional[Path] = None) -> List[Issue]:
    """Every reason this long-form record is not ready, in a stable order."""
    issues: List[Issue] = []
    if record.get("schema") not in ACCEPTED_SCHEMAS:
        return [Issue("SCHEMA_UNSUPPORTED",
                      f"record schema is {record.get('schema')!r}; this gate owns "
                      f"{list(ACCEPTED_SCHEMAS)!r}")]

    try:
        profile = x_formats.profile_for(record.get("format"), account)
    except x_formats.UnknownFormat as exc:
        return [Issue("FORMAT_NOT_RECOGNISED", str(exc))]
    if not x_formats.is_long_form(profile.key):
        return [Issue("FORMAT_NOT_LONG_FORM",
                      f"format {profile.key!r} is a short form; it is graded by "
                      "x_post, not by the long-form gate")]

    issues.extend(_check_identity(record, account, profile))
    body = record.get("body")
    if not isinstance(body, dict):
        issues.append(Issue("BODY_MISSING", "the record has no body object"))
        body = {}

    media = _media_entries(record)
    facts_issues, ledger, frozen_quantities = _check_facts(record, root, media)
    issues.extend(facts_issues)

    for field in REQUIRED_PROSE_FIELDS:
        if not str(record.get(field) or "").strip():
            issues.append(Issue("PROSE_FIELD_MISSING",
                                f"the record has no {field!r}; a long form without a "
                                "reader problem, one judgement, its counter-evidence "
                                "and an action is a research report with a title"))

    parts = body.get("parts")
    if profile.key == x_formats.LONGER_POST:
        if not isinstance(parts, list) or not any(str(p or "").strip() for p in parts):
            issues.append(Issue("BODY_MISSING",
                                "a Longer Post needs one body part"))
        elif len(parts) != 1:
            issues.append(Issue("TOO_MANY_PARTS",
                                f"a Longer Post is one part; this record has "
                                f"{len(parts)} — several related short posts are a "
                                "Thread, which is a different format"))
        else:
            budget = profile.weight_budget or x_formats.DEFAULT_LONGER_POST_WEIGHTED
            weight = x_text.x_weighted_length(str(parts[0]))
            if weight > budget:
                issues.append(Issue("COPY_TOO_LONG",
                                    f"the body weighs {weight} weighted characters "
                                    f"against the local budget {budget}; the budget is "
                                    "an operating ceiling, and the composer is still "
                                    "the authority on the real limit"))
    else:
        issues.extend(_check_sections(record, ledger))

    issues.extend(_check_numbers(record, ledger, media, frozen_quantities))
    issues.extend(_check_media(record, root, profile))

    # Reused gates: the originality boundary is the same on both record types.
    issues.extend(check_originality(record, account, root))
    issues.extend(Issue(code, detail) for code, detail in
                  x_editorial.validate_editorial(record, account, _body_text(record)))
    return issues


def longform_verdict(record: Dict[str, Any], account: Dict[str, Any],
                     root: Optional[Path] = None) -> str:
    """One word for the record's state, derived from the same issues.

    ``READY``           every record-level gate passed; a person still has to
                        publish it, and the delivery gate still has to clear
    ``MEDIA_MISSING``   the prose is sound and a picture is not there yet
    ``USER_REPORTED_UNVERIFIED`` a publication was reported; not platform proof
    ``BLOCKED``         something a person has to fix

    This verdict is about the *record*. It deliberately does not know whether
    the project has signed research, because that would make ``--check`` on a
    draft impossible to read. :func:`delivery_verdict` is the one that decides
    whether a person may be handed the package.
    """
    issues = validate_longform(record, account, root=root)
    if not issues:
        # Older offline records also stored "published" from a typed URL.
        # Uplifting that legacy status would manufacture platform verification.
        if record.get("status") in ("published", PENDING_STATUS):
            return "USER_REPORTED_UNVERIFIED"
        return "READY"
    codes = {issue.code for issue in issues}
    if codes & {"PUBLISHED_WITHOUT_URL", "PUBLISHED_URL_INVALID",
                "PUBLISHED_URL_FOREIGN", "STATUS_INVALID"}:
        return "BLOCKED"
    if codes <= MEDIA_CODES:
        return "MEDIA_MISSING"
    if codes <= MEDIA_CODES | {"REVIEW_MISSING"}:
        return "DRAFT"
    return "BLOCKED"


# ---------------------------------------------------------------------------
# delivery: the lifecycle the record inherits from the rest of the repository
# ---------------------------------------------------------------------------


def review_digest(record: Mapping[str, Any]) -> str:
    """A digest of exactly what a human review is claiming to have read.

    The prose, the title fields and the media set - each picture's id, path and
    recorded sha256. Editing any word or swapping a picture changes this digest,
    so a review cannot be carried forward onto different work.
    """
    # This includes facts, rights, ALT, placement, render inputs, numbers and
    # originality evidence, not only the image bytes. Recording publication
    # later is not an edit to what the reviewer actually read.
    mutable = {"review", "status", "status_url", "published_recorded_at",
               "publication_reported_at", "status_url_handle", "publication_evidence",
               "graphic_handoff", "native_publication_binding", "publication_confirmed_by", "published_version"}
    payload = {key: value for key, value in record.items() if key not in mutable}
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False,
                           separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _check_research(record: Mapping[str, Any], project: Path) -> List[Issue]:
    """The long form inherits the signed pre-copy research receipt.

    ``preresearch`` is the existing gate the video and graphic lines already
    require. A long form that reached delivery without it would be a new door
    around the research phase, so the delivery gate calls the same function
    rather than inventing a second approval.
    """
    issues: List[Issue] = []
    report = preresearch.check(Path(project))
    state = str(report.get("state") or "")
    if state != "APPROVED":
        code = "RESEARCH_STALE" if state == "STALE" else "RESEARCH_REQUIRED"
        issues.append(Issue(code,
                            f"pre-copy research is {state}: {report.get('detail', '')}"
                            f". Remedy: {report.get('remedy', '')}"))
        return issues

    research_topic = _normalise_topic(report.get("topic") or "")
    declared_topic = _normalise_topic(record.get("topic") or record.get("title") or "")
    if not research_topic or declared_topic != research_topic:
        issues.append(Issue("RESEARCH_TOPIC_MISMATCH",
                            f"the signed research is for {report.get('topic')!r} but this "
                            f"record is {record.get('topic') or record.get('title')!r}; "
                            "an approval for one topic cannot carry another"))
    try:
        brief = json.loads((project / preresearch.BRIEF_FILE).read_bytes())
        intent = brief.get("intent") or {}
        if (brief.get("schema") != preresearch.BRIEF_SCHEMA
                or report.get("intent_bound_to_brief") is not True
                or intent.get("account_id") != record.get("account_slug")
                or intent.get("target_pipeline") not in {"GRAPHIC_TEXT", "TEXT_ARTICLE"}):
            raise ValueError("require the signed, routed GRAPHIC_TEXT intent for this X account")
    except (OSError, ValueError, AttributeError) as exc:
        issues.append(Issue("RESEARCH_INTENT_UNBOUND", str(exc)))
    return issues


def _attached_graphic_bundle(project: Path):
    """Revalidate a scoped handoff with the existing approved-Bundle contract."""
    from contentops.content_kernel.handoff import GRAPHIC_TEXT, handoff_filename
    from contentops.workflow import shared_copy

    project = Path(project).resolve()
    ref = project / "receipts" / handoff_filename(GRAPHIC_TEXT)
    if not ref.exists() and not ref.is_symlink():
        return None
    root = Path(__file__).resolve().parents[3]
    try:
        handoff, bundle = shared_copy.handoff_for(root, project, GRAPHIC_TEXT)
        if bundle.get("status") != "approved":
            raise ValueError("scoped graphic Bundle is not approved")
        return handoff, bundle
    except (shared_copy.SharedCopyError, OSError, ValueError, KeyError) as exc:
        raise LongformFormatError(str(exc)) from None


def attached_graphic_bundle_digest(project: Path) -> Optional[str]:
    attached = _attached_graphic_bundle(project)
    return str(attached[0]["bundle_sha256"]) if attached else None


def _verify_bundle_scope(record, project: Path) -> None:
    attached = _attached_graphic_bundle(project)
    if not attached:
        if record.get("source_bundle_sha256"):
            raise LongformFormatError("the cited graphic Bundle handoff is missing")
        return
    handoff, bundle = attached
    if str(handoff["bundle_sha256"]) != record.get("source_bundle_sha256"):
        raise LongformFormatError("Article is not bound to the current graphic Bundle")
    source = bundle.get("source") or {}
    topic = _normalise_topic(record.get("topic") or record.get("title"))
    if not topic or topic != _normalise_topic(source.get("topic_thesis")):
        raise LongformFormatError("Article topic differs from the approved graphic Bundle")
    # An approved locator alone proves neither the bytes nor their version.
    captured = {str(ref.get("path") or "").removeprefix("project://"): ref
                for ref in source.get("source_refs", []) if isinstance(ref, dict)}
    facts = record.get("facts") or {}
    for art in facts.get("artifacts") or []:
        path = str(art.get("path") or "")
        ref = captured.get(path)
        if not path or not ref or not ref.get("sha256") or ref["sha256"] != art.get("sha256"):
            raise LongformFormatError(f"Source {path!r} is outside the approved graphic Bundle evidence scope")
    claims = {str(claim) for claim in source.get("claim_refs") or []}
    required = set(facts.get("claims") or [])
    required.update(str(n.get("claim_id") or "") for n in record.get("numbers") or [] if isinstance(n, dict))
    for entry in _media_entries(record):
        required.update(str(claim) for claim in entry.get("claims") or [])
    for section in (record.get("body") or {}).get("sections") or []:
        if isinstance(section, dict):
            required.update(str(claim) for claim in section.get("claims") or [])
    if not required <= claims:
        raise LongformFormatError("Article uses claims outside the approved graphic Bundle")


def _check_delivery(record: Mapping[str, Any], project: Path) -> List[Issue]:
    issues: List[Issue] = []
    try:
        _verify_bundle_scope(record, project)
    except LongformFormatError as exc:
        issues.append(Issue("GRAPHIC_BUNDLE_BLOCKED", str(exc)))
    facts = record.get("facts") if isinstance(record.get("facts"), dict) else {}
    if not facts.get("artifacts"):
        issues.append(Issue("FACTS_ARTIFACTS_MISSING",
                            "facts.artifacts is empty; a delivery needs the source "
                            "references that make the ledger's quotes verifiable"))
    issues.extend(_check_research(record, project))
    for entry in _media_entries(record):
        try:
            rights = validate_request_rights(entry, Path(project))
            if rights["review_evidence_sha256"] != entry["rights"].get("review_evidence_sha256"):
                raise RightsError("the review record differs from the locked rights evidence")
            if entry.get("production") == "generated_support" and not rights["synthetic"]:
                raise RightsError("generated support must be disclosed as synthetic")
            if rights["synthetic"] and entry.get("role") == "evidence":
                raise RightsError("synthetic assets cannot serve as evidence")
        except (RightsError, OSError, ValueError) as exc:
            issues.append(Issue("MEDIA_RIGHTS_UNVERIFIED", f"{entry.get('id')}: {exc}"))


    review = record.get("review")
    if not isinstance(review, dict):
        issues.append(Issue("REVIEW_NOT_CURRENT",
                            "no human review is recorded, so there is nothing a "
                            "person has read"))
    else:
        recorded = str(review.get("copy_sha256") or "").strip().lower()
        actual = review_digest(record)
        if not recorded:
            issues.append(Issue("REVIEW_NOT_CURRENT",
                                "the review records no copy_sha256; without it, the "
                                "prose or a picture can change after approval and "
                                "still look reviewed"))
        elif recorded != actual:
            issues.append(Issue("REVIEW_NOT_CURRENT",
                                f"the recorded copy digest is {recorded[:12]}… but the "
                                f"record now hashes to {actual[:12]}…; the text or a "
                                "picture changed after the review"))
    return issues


def validate_delivery(record: Dict[str, Any], account: Dict[str, Any],
                      project: Path) -> List[Issue]:
    """Everything standing between this record and a person's hands."""
    issues = validate_longform(record, account, root=Path(project))
    issues.extend(_check_delivery(record, Path(project)))
    from contentops.graphic import visual_evidence
    if visual_evidence.required(record):
        from contentops.platforms import graphic_brief
        visuals = graphic_brief.image_review_evidence(project, record)
        issues.extend(Issue(code, "current visual evidence requires review") for code in visuals["blockers"])
    return issues


def delivery_verdict(record: Dict[str, Any], account: Dict[str, Any],
                     project: Path) -> str:
    """The state a delivery package may be built from.

    ``AWAITING_MANUAL_PUBLISH`` every gate, including research and review, is
    current; a person may now publish by hand.
    ``AWAITING_RESEARCH``       signed pre-copy research is missing or stale.
    ``AWAITING_REVIEW``         a human review is missing or no longer matches.
    ``AWAITING_MEDIA``          the prose is sound and a picture is not there.
    ``BLOCKED``                 something a person has to fix.
    """
    codes = {issue.code for issue in validate_delivery(record, account, project)}
    if "GRAPHIC_BUNDLE_BLOCKED" in codes:
        return "BLOCKED"
    if not codes:
        if record.get("status") in (PENDING_STATUS, "published"):
            return "PUBLICATION_ALREADY_REPORTED"
        return "AWAITING_MANUAL_PUBLISH"
    if codes & {"RESEARCH_REQUIRED", "RESEARCH_STALE", "RESEARCH_TOPIC_MISMATCH",
                "RESEARCH_INTENT_UNBOUND"}:
        return "AWAITING_RESEARCH"
    if codes & {"REVIEW_NOT_CURRENT", "REVIEW_MISSING"}:
        return "AWAITING_REVIEW"
    if codes <= MEDIA_CODES | {"FACTS_ARTIFACTS_MISSING"}:
        return "AWAITING_MEDIA"
    return "BLOCKED"
