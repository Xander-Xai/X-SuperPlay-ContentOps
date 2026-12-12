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

- **R01/R02** — a research report is not an article. The record needs a reader
  problem, one core judgement, counter-evidence and an action, not a dump.
- **R03/R08** — a stale number in a picture. Body and media must both read one
  frozen fact source, and every number must name the claim, unit and basis it
  came from. Editing that source invalidates the record by digest.
- **R04** — four images became one triptych. One media entry is one deliverable;
  a composite is refused by name.
- **R06** — the cover became a price table. A cover entry may not be a data
  entry and may not carry a price table or a value list.
- **R09** — a complete long draft with no owner input. The originality block is
  reused from the short-post gate, unchanged.
- **R11** — Longer Post and Article chosen after the writing. The format is a
  field on the record and its profile decides which structural rules apply.
- **R12** — prose passed review, pictures did not. A record is not ``READY``
  while any media entry is missing, undecodable or unbound to the frozen facts.

What this cannot do
-------------------
It cannot judge whether the writing is good, whether the cover is attractive or
whether X will accept the length. Those are a person's calls and the editor's,
which is why ``production_ready`` stays ``False`` on every receipt and every
long-form profile declares its platform confirmation as ``NOT_CONFIRMED``.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

from contentops.evidence.claim_ledger import ClaimLedger, ClaimLedgerError
from contentops.publish import x_editorial, x_formats, x_image, x_text
from contentops.publish.x_post import Issue, check_originality, valid_status_url
from contentops.publish.x_paths import resolve_inside, safe_relative

__all__ = [
    "MEDIA_CODES",
    "PRODUCTION_KINDS",
    "SCHEMA",
    "LongformFormatError",
    "load_longform",
    "longform_verdict",
    "validate_longform",
]

SCHEMA = "contentops.x-longform/v1"
ACCEPTED_SCHEMAS = (SCHEMA,)

#: How a piece of media came to exist. ``generated_support`` is the only kind a
#: model produced, and it can never take a data or evidence role.
PRODUCTION_KINDS = (
    "deterministic_html",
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


def _check_facts(record: Mapping[str, Any], root: Optional[Path],
                 media: List[Dict[str, Any]]) -> Tuple[List[Issue], Optional[ClaimLedger], str]:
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
                       "number in the text")], None, "")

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
        return issues, None, ref

    actual = _sha256_file(path)
    if locked and actual.lower() != locked:
        issues.append(Issue("FACTS_STALE",
                            f"facts.ledger_ref {ref!r} is now {actual[:12]}… but the "
                            f"record locked {locked[:12]}…; the data changed after "
                            "this draft was written, so the prose and every data "
                            "image must be re-checked against the new version"))
        return issues, None, ref

    try:
        ledger = ClaimLedger.load(path)
    except ClaimLedgerError as exc:
        issues.append(Issue("FACTS_INVALID", f"{ref!r} is not a claim ledger: {exc}"))
        return issues, None, ref
    except (OSError, ValueError) as exc:
        issues.append(Issue("FACTS_INVALID", f"{ref!r} could not be read: {exc}"))
        return issues, None, ref

    known = set(ledger.by_id())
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
    return issues, ledger, ref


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


def _check_numbers(record: Mapping[str, Any], ledger: Optional[ClaimLedger],
                   media: List[Dict[str, Any]]) -> List[Issue]:
    """Every number names its claim, unit and basis.

    A value without a unit is how "3x faster" and "3x the price" end up in the
    same picture. ``theoretical`` is required rather than optional: a derived
    cost and an observed charge are different claims, and only one of them was
    measured.
    """
    numbers = record.get("numbers")
    if numbers is None:
        return []
    if not isinstance(numbers, list):
        return [Issue("NUMBER_INVALID", "numbers must be a list")]
    issues: List[Issue] = []
    known = set(ledger.by_id()) if ledger is not None else set()
    body = _body_text(record)
    media_ids = {str(entry.get("id") or "") for entry in media}
    values_by_media: Dict[str, List[str]] = {}
    for entry in media:
        values = entry.get("values")
        if isinstance(values, list):
            values_by_media[str(entry.get("id") or "")] = [str(v) for v in values]

    for index, number in enumerate(numbers, start=1):
        if not isinstance(number, dict):
            issues.append(Issue("NUMBER_INVALID", f"number {index} is not an object"))
            continue
        text = str(number.get("text") or "").strip()
        claim_id = str(number.get("claim_id") or "").strip()
        if not text:
            issues.append(Issue("NUMBER_INVALID",
                                f"number {index} has no text; the exact string shown "
                                "in the body or the picture is what gets checked"))
        if claim_id not in known and ledger is not None:
            issues.append(Issue("NUMBER_CLAIM_UNKNOWN",
                                f"number {text or index!r} names claim {claim_id!r}, "
                                "which the frozen ledger does not carry"))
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
    return issues


# ---------------------------------------------------------------------------
# media
# ---------------------------------------------------------------------------


def _check_media(record: Mapping[str, Any], root: Optional[Path],
                 profile: x_formats.FormatProfile) -> List[Issue]:
    """One entry is one delivered picture, and its role decides how it was made."""
    issues: List[Issue] = []
    media = _media_entries(record)

    declared = record.get("deliverables")
    if declared is not None:
        if not isinstance(declared, int) or isinstance(declared, bool) or declared < 0:
            issues.append(Issue("DELIVERABLES_INVALID",
                                f"deliverables is {declared!r}; it is the number of "
                                "separate files this record promises"))
        elif declared != len(media):
            issues.append(Issue("MEDIA_COUNT_MISMATCH",
                                f"deliverables says {declared} but the record carries "
                                f"{len(media)} media entries; a batch of pictures is "
                                "not one composed sheet"))

    if profile.key == x_formats.ARTICLE and not media:
        issues.append(Issue("COVER_MISSING",
                            "an article needs a cover; the editor will not publish "
                            "one without it"))

    seen: List[str] = []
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
        if role == "data" and production == "real_capture":
            issues.append(Issue("MEDIA_DATA_NOT_DETERMINISTIC",
                                f"media {identifier or index!r} is a data picture made "
                                "by capture; exact text, numbers and units belong in "
                                "a deterministic HTML render, not in a screenshot"))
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
        path = _resolve(root, entry.get("path"))
        if path is None:
            issues.append(Issue("MEDIA_ABSENT",
                                f"media {identifier or index!r} path "
                                f"{entry.get('path')!r} is not a repository- or "
                                "project-relative file"))
            continue
        if not path.is_file():
            issues.append(Issue("MEDIA_ABSENT",
                                f"media {identifier or index!r} points at {path}, which "
                                "does not exist"))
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
        locked = str(entry.get("sha256") or "").strip().lower()
        if locked:
            actual = _sha256_file(path)
            if actual != locked:
                issues.append(Issue("MEDIA_DIGEST_MISMATCH",
                                    f"{path.name} is now {actual[:12]}… but the record "
                                    f"locked {locked[:12]}…; the picture changed after "
                                    "review"))
        else:
            issues.append(Issue("MEDIA_DIGEST_MISMATCH",
                                f"media {identifier or index!r} records no sha256; an "
                                "unsigned picture cannot be shown to be the one that "
                                "was reviewed"))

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
    if status not in ("draft", "scheduled", "published", "failed"):
        issues.append(Issue("STATUS_INVALID",
                            f"status is {status!r}; expected draft, scheduled, "
                            "published or failed"))
    url = record.get("status_url")
    if status == "published":
        publication = account.get("publication") or {}
        if publication.get("requires_status_url", True) and not str(url or "").strip():
            issues.append(Issue("PUBLISHED_WITHOUT_URL",
                                "status is 'published' but there is no status URL; a "
                                "long form is published when the real link exists"))
        elif str(url or "").strip() and not valid_status_url(url):
            issues.append(Issue("PUBLISHED_URL_INVALID",
                                f"status_url {url!r} is not an "
                                "https://x.com/<handle>/status/<id> link"))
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
    facts_issues, ledger, _ref = _check_facts(record, root, media)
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

    issues.extend(_check_numbers(record, ledger, media))
    issues.extend(_check_media(record, root, profile))

    # Reused gates: the originality boundary is the same on both record types.
    issues.extend(check_originality(record, account, root))
    issues.extend(Issue(code, detail) for code, detail in
                  x_editorial.validate_editorial(record, account, _body_text(record)))
    return issues


def longform_verdict(record: Dict[str, Any], account: Dict[str, Any],
                     root: Optional[Path] = None) -> str:
    """One word for the record's state, derived from the same issues.

    ``READY``           every gate passed; a person still has to publish it
    ``MEDIA_MISSING``   the prose is sound and a picture is not there yet
    ``PUBLISHED``       published, with a real status URL
    ``BLOCKED``         something a person has to fix
    """
    issues = validate_longform(record, account, root=root)
    if not issues:
        return "PUBLISHED" if record.get("status") == "published" else "READY"
    codes = {issue.code for issue in issues}
    if codes & {"PUBLISHED_WITHOUT_URL", "PUBLISHED_URL_INVALID", "STATUS_INVALID"}:
        return "BLOCKED"
    if codes <= MEDIA_CODES:
        return "MEDIA_MISSING"
    if codes <= MEDIA_CODES | {"REVIEW_MISSING"}:
        return "DRAFT"
    return "BLOCKED"
