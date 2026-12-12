"""The X post record, and everything that refuses it.

One record per intended post, schema ``contentops.x-post/v2``. A ``v1`` file
still loads as legacy evidence, but it is not publishable until it declares the
originality block: a schema string an author controls cannot restore the old
unrestricted draft path. The record is the
unit of review: it carries the copy, the theses, the recovery fields, the review,
optional post-format media and the status, and :func:`validate_post` reports every way it is not
yet a publishable post.

Three rules from the vendored gate are the ones this module exists for:

- a post that says ``published`` without a real ``status/<digits>`` URL is a lie,
  and it is refused rather than corrected;
- a post_format=image requires a real raster image and accurate ALT; a post_format=text must not pretend to include media
  with the right extension and not an SVG;
- a metric that nobody observed is ``null``. ``0`` means "observed, and it was
  zero". The two are never interchangeable.

Nothing here reads the network, and nothing here can publish. This module grades
a record; :mod:`contentops.publish.publisher` packages a passing one for a person.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from contentops.publish import x_editorial, x_image, x_prompts, x_text
from contentops.publish.x_account import (
    ORIGINALITY_AI_ASSISTANCE,
    ORIGINALITY_AI_DECLARERS,
    ORIGINALITY_ELIGIBILITY,
    ORIGINALITY_OWNER_INPUT_KINDS,
    ORIGINALITY_PURPOSES,
)
from contentops.publish.x_paths import ensure_inside, resolve_inside, safe_relative

#: The record's schema. One record, one intended post. v2 requires the
#: originality block so reward-mainline input cannot be omitted; v1 files load
#: as legacy evidence but are held to the same block before packaging.
SCHEMA = "contentops.x-post/v2"
LEGACY_SCHEMA = "contentops.x-post/v1"
ACCEPTED_SCHEMAS = (SCHEMA, LEGACY_SCHEMA)

#: The vendor's post states.
POST_STATUSES = ("draft", "scheduled", "published", "failed")

#: Legacy spellings that still appear in historical rows. Each maps to a real
#: state; a mapped ``published`` still needs its own status URL. The
#: "reported_published_url_pending" CSV state is not an alias: it is a distinct
#: claim (see x_tables.PENDING_STATUS) and must stay distinguishable from a draft.
POST_STATUS_ALIASES = {
    "reported_published": "published",
}

#: The codes that mean "the record is sound; the picture is not there yet".
IMAGE_CODES = frozenset(
    {"IMAGE_ABSENT", "IMAGE_NOT_RASTER", "IMAGE_WRONG_ASPECT", "IMAGE_UNDECODABLE"})

#: A status link, parsed without `urllib`: `https://x.com/<handle>/status/<id>`.
#: Trailing segments (`/photo/1`) are allowed because X's own share links carry
#: them, and the vendored `valid_x_url` accepts them.
_STATUS_URL = re.compile(
    r"^https://(?P<host>[^/\s]+)/(?P<handle>[^/\s?#]+)/status/(?P<id>\d+)"
    r"(?:[/?#]\S*)?$", re.IGNORECASE)
_STATUS_HOSTS = frozenset({"x.com", "www.x.com", "twitter.com", "www.twitter.com"})

#: A URL anywhere in ALT text: the link belongs in the post, not the description.
_ANY_URL = re.compile(r"https?://\S+", re.IGNORECASE)

#: The repository root, for the repo-relative references a record carries.
REPO_ROOT = Path(__file__).resolve().parents[3]


def _check_prompt_ref(post: Dict[str, Any], account: Dict[str, Any]) -> List[Issue]:
    """The prompt a record names must be one this account declares, and be here.

    A prompt is a reference, not a source of copy: this gate never generates
    anything. What it refuses is a record that points at a prompt nobody
    declared, or at a file that is not in this tree.
    """
    name = str(post.get("prompt_ref") or "").strip()
    if not name:
        return []
    prompts = x_prompts.prompt_map(account)
    if name not in prompts:
        return [Issue("PROMPT_REF_UNKNOWN",
                      f"prompt_ref {name!r} is not one of the account's prompts "
                      f"{sorted(prompts)}")]
    path = x_prompts.prompt_path(account, name)
    if path is None or not path.is_file():
        return [Issue("PROMPT_REF_ABSENT",
                      f"prompt_ref {name!r} points at {prompts[name]!r}, which is not "
                      "a file in this tree")]
    return []


def _check_provenance(post: Dict[str, Any]) -> List[Issue]:
    """A record that says where it came from must point at something real.

    ``provenance.source`` is repo-relative (the vendored draft, or a copy of a
    draft imported from a branch). A URL source is accepted as-is: this gate
    does not fetch, so it can only refuse a path it can look at.
    """
    provenance = post.get("provenance")
    if provenance is None:
        return []
    if not isinstance(provenance, dict):
        return [Issue("PROVENANCE_INVALID",
                      f"provenance is a {type(provenance).__name__}, not an object")]
    source = str(provenance.get("source") or "").strip()
    if not source:
        return [Issue("PROVENANCE_INVALID",
                      "provenance has no 'source'; a record that says nothing about "
                      "where it came from cannot be checked against anything")]
    if source.lower().startswith(("http://", "https://")):
        return []
    if safe_relative(source) is None:
        return [Issue("PROVENANCE_PATH_ESCAPE",
                      f"provenance source {source!r} is not a repository-relative path")]
    candidate = resolve_inside(REPO_ROOT, source)
    if candidate is None:
        return [Issue("PROVENANCE_PATH_ESCAPE",
                      f"provenance source {source!r} leaves the repository or arrives "
                      "through a link")]
    if not candidate.exists():
        return [Issue("PROVENANCE_SOURCE_ABSENT",
                      f"provenance source {source!r} is not a path in this tree")]
    return []



def _names_an_assistant(value: str) -> bool:
    """Does this declarer name an assistant rather than a person?

    Token matching, so "AI assistant", "Claude Code" and "ChatGPT-4" are caught
    the same way the bare tokens are. A person's name that merely contains one
    of these letters (`Gail`, `Claudia`) is not matched.
    """
    text = value.strip().lower()
    if not text:
        return False
    tokens = set(re.split(r"[\s_\-./:;,()\[\]{}]+", text))
    if tokens & ORIGINALITY_AI_DECLARERS:
        return True
    if re.search(r"(?<![a-z])(ai|llm|gpt)(?![a-z])", text):
        return True
    return any(marker in text for marker in ("模型", "助手", "自动生成", "人工智能"))


def _originality_defaults(account: Dict[str, Any]) -> Dict[str, Any]:
    policy = account.get("originality") or {}
    rewards = policy.get("rewards_mainline") if isinstance(policy, dict) else None
    rewards = rewards if isinstance(rewards, dict) else {}
    allowed = rewards.get("allowed_ai_assistance")
    kinds = rewards.get("owner_input_kinds")
    return {
        "default_purpose": str(policy.get("default_purpose") or "rewards_mainline")
        if isinstance(policy, dict) else "rewards_mainline",
        "allowed_ai_assistance": set(allowed) if isinstance(allowed, list) and allowed
        else set(ORIGINALITY_AI_ASSISTANCE),
        "owner_input_kinds": set(kinds) if isinstance(kinds, list) and kinds
        else set(ORIGINALITY_OWNER_INPUT_KINDS),
    }


def _check_owner_input(entry: Any, defaults: Dict[str, Any],
                       root: Optional[Path]) -> List[Issue]:
    """The owner's substantial input, declared independently of review and URL.

    A trending link, a human review score, a manual click and a real status URL
    are each a different claim. None of them is evidence that the owner wrote
    the post, so this check never reads them.
    """
    if not isinstance(entry, dict):
        return [Issue(
            "ORIGINALITY_INPUT_MISSING",
            "a rewards-mainline record needs originality.author_input describing "
            "the owner's substantial input; a human review score, a manual click "
            "and a real status URL are not originality evidence")]
    state = str(entry.get("state") or "").strip()
    if state not in ("provided", "none", "unknown"):
        return [Issue(
            "ORIGINALITY_INPUT_INVALID",
            f"originality.author_input.state is {state!r}; expected provided, "
            "none or unknown")]
    if state != "provided":
        return [Issue(
            "ORIGINALITY_INPUT_MISSING",
            "the owner's substantial original input is not recorded; an assistant "
            "may research, verify, suggest structure and give editing feedback, but "
            "the complete publishable rewards-mainline copy must not be generated "
            "without it")]
    issues: List[Issue] = []
    kind = str(entry.get("kind") or "").strip()
    if kind not in defaults["owner_input_kinds"]:
        issues.append(Issue(
            "ORIGINALITY_INPUT_INVALID",
            f"originality.author_input.kind is {kind!r}; expected one of "
            f"{sorted(defaults['owner_input_kinds'])}"))
    ref = str(entry.get("ref") or "").strip()
    if not ref:
        issues.append(Issue(
            "ORIGINALITY_INPUT_ABSENT",
            "originality.author_input.ref is empty; the owner's input must be a "
            "real artifact this tree carries, not a claim that it exists"))
    elif ref.lower().startswith(("http://", "https://")):
        issues.append(Issue(
            "ORIGINALITY_INPUT_ABSENT",
            "originality.author_input.ref is a URL; the owner's original input is "
            "kept as a repository- or project-relative artifact so a reviewer can "
            "read it offline"))
    else:
        candidate = resolve_inside(REPO_ROOT, ref, must_be_file=True)
        if candidate is None and root is not None:
            candidate = resolve_inside(root, ref, must_be_file=True)
        if candidate is None:
            issues.append(Issue(
                "ORIGINALITY_INPUT_ABSENT",
                f"originality.author_input.ref {ref!r} is not a readable file "
                "inside the repository or the project"))
        elif candidate.name in ("project.yaml", "project.yml", "README.md"):
            issues.append(Issue(
                "ORIGINALITY_INPUT_ABSENT",
                f"originality.author_input.ref {ref!r} is a project scaffold file, "
                "not the owner's input"))
        else:
            try:
                empty = candidate.stat().st_size == 0
            except OSError:
                empty = False
            if empty:
                issues.append(Issue(
                    "ORIGINALITY_INPUT_ABSENT",
                    f"originality.author_input.ref {ref!r} is an empty file; the "
                    "owner's input must have content"))
    declared_by = str(entry.get("declared_by") or "").strip()
    if not declared_by:
        issues.append(Issue(
            "ORIGINALITY_DECLARATION_MISSING",
            "originality.author_input.declared_by is empty; a person records this, "
            "not the gate and not an assistant"))
    elif _names_an_assistant(declared_by):
        issues.append(Issue(
            "ORIGINALITY_DECLARATION_MISSING",
            f"originality.author_input.declared_by {declared_by!r} names an "
            "assistant; an assistant may not certify the owner's originality"))
    if not str(entry.get("declared_at") or "").strip():
        issues.append(Issue(
            "ORIGINALITY_DECLARATION_MISSING",
            "originality.author_input.declared_at is empty; the declaration needs "
            "the date it was made"))
    return issues


def _check_originality(post: Dict[str, Any], account: Dict[str, Any],
                       root: Optional[Path]) -> List[Issue]:
    """The rewards-mainline AI/owner boundary, on the record itself.

    Absent on a legacy record: still readable, but it may not claim reward
    eligibility. New records are scaffolded with the block, and the commercial
    default is ``rewards_mainline``. Ordinary ``general_writing`` keeps the
    draft-assistance capability but is a different, explicitly labelled purpose
    that can never be read as reward eligibility.
    """
    defaults = _originality_defaults(account)
    block = post.get("originality")
    if block is None:
        # A missing block is never publishable, on either schema. `load_post`
        # still reads a v1 record as raw legacy evidence, but a schema string the
        # author controls cannot be the thing that restores the old draft path.
        issues: List[Issue] = [Issue(
            "ORIGINALITY_INPUT_MISSING",
            "a record must carry the originality block before it can be packaged; "
            "a legacy v1 file stays readable, but the owner-input declaration "
            "(state provided/none/unknown) has to be made explicitly")]
        if post.get("rewards_eligible") is True:
            issues.append(Issue(
                "ORIGINALITY_SCOPE_CONFUSED",
                "the record claims reward eligibility without an originality "
                "block; eligibility is observed in Creator Studio, never inferred "
                "from a draft record"))
        return issues
    if not isinstance(block, dict):
        return [Issue("ORIGINALITY_INVALID",
                      f"originality is a {type(block).__name__}, not an object")]
    issues: List[Issue] = []
    purpose = str(block.get("purpose") or defaults["default_purpose"]).strip()
    if purpose not in ORIGINALITY_PURPOSES:
        issues.append(Issue(
            "ORIGINALITY_INVALID",
            f"originality.purpose is {purpose!r}; expected one of "
            f"{list(ORIGINALITY_PURPOSES)}"))
    assistance = block.get("ai_assistance")
    if assistance is not None:
        if not isinstance(assistance, list) or any(
                not isinstance(item, str) for item in assistance):
            issues.append(Issue(
                "ORIGINALITY_AI_SCOPE_UNSUPPORTED",
                "originality.ai_assistance must be a list of action names"))
        else:
            unknown = sorted(set(assistance) - defaults["allowed_ai_assistance"])
            if unknown:
                issues.append(Issue(
                    "ORIGINALITY_AI_SCOPE_UNSUPPORTED",
                    f"originality.ai_assistance names actions outside the owner's "
                    f"boundary: {unknown}; generating the complete publishable copy "
                    "is not an allowed assistance action"))
    eligibility = str(block.get("platform_eligibility") or "NOT_ASSESSED")
    if eligibility not in ORIGINALITY_ELIGIBILITY:
        issues.append(Issue(
            "ORIGINALITY_ELIGIBILITY_UNSUPPORTED",
            f"originality.platform_eligibility is {eligibility!r}; a post record "
            f"may only say {list(ORIGINALITY_ELIGIBILITY)} — platform eligibility "
            "is observed in Creator Studio and kept in the eligibility snapshot"))
    if post.get("rewards_eligible") is True:
        issues.append(Issue(
            "ORIGINALITY_SCOPE_CONFUSED",
            "rewards_eligible=true is not a record-level claim this gate can "
            "support; eligibility is a platform observation, not a local flag"))
    if purpose == "rewards_mainline":
        issues.extend(_check_owner_input(block.get("author_input"), defaults, root))
    else:
        if eligibility != "NOT_ASSESSED":
            issues.append(Issue(
                "ORIGINALITY_SCOPE_CONFUSED",
                "a general_writing record may not carry a rewards eligibility "
                "state; the two purposes are distinct"))
    return issues


def check_originality(record: Dict[str, Any], account: Dict[str, Any],
                      root: Optional[Path] = None) -> List[Issue]:
    """Public seam for the originality block, shared with the long-form gate.

    A Longer Post and an Article are graded by :mod:`contentops.publish.x_longform`,
    but the AI/owner boundary is one claim across every X record type. Exposing
    this check keeps a single implementation: a second copy is how two gates
    drift until a long draft passes a rule a short post cannot.
    """
    return _check_originality(record, account, root)


class PostFormatError(ValueError):
    """The file is not a readable ``contentops.x-post/v1`` record."""


@dataclass(frozen=True)
class Issue:
    """One named refusal, in the vendor's code vocabulary."""

    code: str
    detail: str

    def as_dict(self) -> Dict[str, str]:
        return {"code": self.code, "detail": self.detail}

    def __str__(self) -> str:
        return f"{self.code}: {self.detail}"


def load_post(path: Path) -> Dict[str, Any]:
    """Read a record. A wrong schema is a format error, not a refusal."""
    path = Path(path)
    try:
        post = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise PostFormatError(f"{path} does not exist") from exc
    except json.JSONDecodeError as exc:
        raise PostFormatError(f"{path} is not valid JSON: {exc}") from exc
    if not isinstance(post, dict):
        raise PostFormatError(f"{path} is a {type(post).__name__}, not an object")
    if post.get("schema") not in ACCEPTED_SCHEMAS:
        raise PostFormatError(
            f"{path} declares schema {post.get('schema')!r}; this gate owns "
            f"{list(ACCEPTED_SCHEMAS)!r}")
    return post


def valid_status_url(url: Any, handle: Optional[str] = None) -> bool:
    """Is this a real X status link, and (when given it) the account's own?

    Agrees with the vendored ``valid_x_url`` on scheme, host, path shape and the
    numeric status id. When ``handle`` is given it must match, because a link to
    somebody else's post is not evidence that this account published.
    """
    text = str(url or "").strip()
    match = _STATUS_URL.match(text)
    if match is None:
        return False
    if match.group("host").lower() not in _STATUS_HOSTS:
        return False
    if handle:
        wanted = str(handle).strip().lstrip("@").lower()
        if wanted and match.group("handle").lower() != wanted:
            return False
    return True


def copy_parts(post: Dict[str, Any]) -> List[str]:
    """The post body as parts, from whichever shape the author used.

    ``post_copy.parts`` is canonical; a bare string is one part and a bare list
    is the parts. The gate refuses an empty body either way, so accepting the
    shorter shapes costs no rigour and spares an author a wrapper object.
    """
    copy = post.get("post_copy")
    if isinstance(copy, dict):
        parts = copy.get("parts")
    elif isinstance(copy, (list, tuple)):
        parts = list(copy)
    elif isinstance(copy, str):
        parts = [copy]
    else:
        parts = None
    if not isinstance(parts, (list, tuple)):
        return []
    return [str(part) for part in parts]


def _sentence_count(text: str) -> int:
    return len([part for part in re.split(r"(?<=[.!?])\s+", text.strip()) if part.strip()])


def _check_copy(post: Dict[str, Any], editorial: Dict[str, Any], account: Dict[str, Any]) -> List[Issue]:
    issues: List[Issue] = []
    parts = copy_parts(post)
    language = post.get("language", account.get("default_post_language", "en"))
    allowed = account.get("allowed_languages") or [account.get("language")]
    if language not in allowed:
        issues.append(Issue("LANGUAGE_UNSUPPORTED",
                            f"post language {language!r} is not allowed for this account: {allowed}"))
    if not parts or not any(part.strip() for part in parts):
        return [Issue("COPY_EMPTY", "the record has no post copy to publish")]
    if any(not part.strip() for part in parts):
        issues.append(
            Issue("COPY_EMPTY", "one part of the copy is blank; a thread with an "
                                "empty post in it is not a thread"))
    limit = editorial.get("max_chars_per_post")
    limit = limit if isinstance(limit, int) and limit > 0 else 280
    maximum = editorial.get("max_thread_posts")
    maximum = maximum if isinstance(maximum, int) and maximum > 0 else 3
    if len(parts) > maximum:
        issues.append(
            Issue("TOO_MANY_PARTS", f"the copy is {len(parts)} parts; the account "
                                    f"allows at most {maximum}"))
    for index, (part, length) in enumerate(zip(parts, x_text.parts_lengths(parts)), start=1):
        if length > limit:
            issues.append(
                Issue("COPY_TOO_LONG",
                      f"part {index} weighs {length} characters; the budget is {limit}"))
        if language == "en":
            foreign = x_text.foreign_scripts(part)
            if foreign:
                issues.append(
                    Issue("LANGUAGE_NOT_EN",
                          f"part {index} contains CJK characters ({', '.join(foreign[:4])}); "
                          "label this post 'zh' if writing Chinese"))
        elif language == "zh":
            foreign = x_text.foreign_to_chinese(part)
            if foreign:
                issues.append(
                    Issue("LANGUAGE_NOT_ZH",
                          f"part {index} contains Japanese/Korean script ({', '.join(foreign[:4])})"))
            if not x_text.contains_han(part):
                issues.append(Issue("LANGUAGE_NOT_ZH", f"part {index} contains no Chinese characters"))
    return issues


def post_format_for(post: Dict[str, Any], account: Dict[str, Any]) -> str:
    """The format a record asks for, with backward-compatible inference.

    An explicit ``post_format`` always wins. A legacy record that carries
    image fields but predates the field is an image post: treating it as text
    would block a real card behind TEXT_HAS_MEDIA. Only a record with no media
    fields at all falls back to the account's default (text in V2.0-R1).
    """
    explicit = post.get("post_format")
    if explicit:
        return str(explicit)
    has_media = bool(post.get("image") or post.get("alt_text") or post.get("image_brief"))
    if not has_media and str(post.get("image_status") or "missing") != "missing":
        has_media = True
    if has_media:
        return "image"
    visual = account.get("visual") or {}
    return str(visual.get("default_post_format") or "text")


def _check_post_format(post: Dict[str, Any], account: Dict[str, Any]) -> List[Issue]:
    post_format = post_format_for(post, account)
    accepted = (account.get("visual") or {}).get("post_formats") or ["image"]
    if post_format not in accepted:
        return [Issue("POST_FORMAT_UNKNOWN",
                      f"post_format {post_format!r} is not one of {accepted!r}")]
    return []


def _check_image(post: Dict[str, Any], account: Dict[str, Any],
                 root: Optional[Path]) -> List[Issue]:
    if post_format_for(post, account) == "text":
        return [] if post.get("image") is None else [
            Issue("TEXT_HAS_MEDIA", "post_format=text must have no image; "
                  "choose post_format=image to validate attached media")]
    visual = account.get("visual") or {}
    formats = tuple(str(item).lower() for item in visual.get("formats") or ("png", "jpeg"))
    target = str(visual.get("target") or "1600x900").lower()
    try:
        width, height = (int(piece) for piece in target.split("x", 1))
    except ValueError:
        width, height = 1600, 900

    image = post.get("image")
    if not isinstance(image, dict) or not str(image.get("path") or "").strip():
        return [Issue("IMAGE_ABSENT", "the record names no image; a post without its "
                                      "1600x900 card is not ready")]

    path = Path(str(image["path"]))
    if root is not None and not path.is_absolute():
        path = Path(root) / path
    if root is not None and not ensure_inside(root, path):
        return [Issue("IMAGE_PATH_ESCAPE",
                      f"{image['path']!r} leaves the project directory, or arrives "
                      "through a link; a card is evidence only when it is a file "
                      "this project carries")]
    suffix = path.suffix.lower().lstrip(".")
    if suffix == "svg":
        return [Issue("IMAGE_NOT_RASTER",
                      f"{path.name} is an SVG; X needs a raster upload, and every "
                      "reference card in this repository ships as PNG")]
    if suffix and suffix not in formats:
        return [Issue("IMAGE_NOT_RASTER",
                      f"{path.name} has extension {suffix!r}; the account accepts "
                      f"{', '.join(formats)}")]
    if not path.is_file():
        return [Issue("IMAGE_ABSENT", f"the record points at {path}, which does not exist")]
    try:
        facts = x_image.image_facts(path)
    except x_image.UndecodableImage as exc:
        return [Issue("IMAGE_UNDECODABLE", str(exc))]
    if facts.format not in formats:
        return [Issue("IMAGE_NOT_RASTER",
                      f"{path.name} is {facts.format}; the account accepts "
                      f"{', '.join(formats)}")]
    if (facts.width, facts.height) != (width, height):
        return [Issue("IMAGE_WRONG_ASPECT",
                      f"{path.name} is {facts.width}x{facts.height}; the account "
                      f"canvas is {width}x{height}")]
    return []


def _check_alt(post: Dict[str, Any], account: Dict[str, Any]) -> List[Issue]:
    if post_format_for(post, account) == "text":
        if str(post.get("alt_text") or "").strip() or str(post.get("image_brief") or "").strip():
            return [Issue("TEXT_HAS_MEDIA",
                          "text-only posts may not carry image ALT or image brief")]
        return []
    visual = account.get("visual") or {}
    alt = post.get("alt_text")
    if not str(alt or "").strip():
        return [Issue("ALT_MISSING", "the record has no ALT text; a card nobody can "
                                     "describe is a card screen readers cannot carry")]
    text = str(alt).strip()
    bounds = visual.get("alt_sentences") or [1, 2]
    maximum = int(bounds[-1]) if isinstance(bounds, (list, tuple)) and bounds else 2
    issues: List[Issue] = []
    count = _sentence_count(text)
    if count > maximum:
        issues.append(
            Issue("ALT_TOO_LONG", f"the ALT text is {count} sentences; the account "
                                  f"allows at most {maximum}"))
    if _ANY_URL.search(text):
        issues.append(
            Issue("ALT_CONTAINS_URL", "the ALT text contains a URL; the link belongs "
                                      "in the post body, where it is clickable"))
    return issues


def _check_mode(post: Dict[str, Any], account: Dict[str, Any]) -> List[Issue]:
    """A post belongs to one of the account's pillars, or to nothing."""
    pillars = [str(pillar.get("name")) for pillar in account.get("content_pillars") or []
               if isinstance(pillar, dict) and pillar.get("name")]
    mode = str(post.get("mode") or "")
    if not mode:
        return [Issue("MODE_UNKNOWN",
                      f"the record declares no mode; this account publishes "
                      f"{pillars or 'no declared pillars'}")]
    if pillars and mode not in pillars:
        return [Issue("MODE_UNKNOWN",
                      f"mode {mode!r} is not one of the account's pillars {pillars}")]
    return []


def _check_image_status(post: Dict[str, Any], account: Dict[str, Any]) -> List[Issue]:
    if post_format_for(post, account) == "text":
        return [] if post.get("image_status") in (None, "missing") else [
            Issue("TEXT_HAS_MEDIA",
                  "text-only posts must retain image_status=missing, not generated")]
    enum = [str(item) for item in (account.get("visual") or {}).get("image_status_enum") or []]
    value = post.get("image_status")
    if value is None or not enum:
        return []
    if str(value) not in enum:
        return [Issue("IMAGE_STATUS_INVALID",
                      f"image_status is {value!r}; expected one of {enum}")]
    return []


def _check_metrics(post: Dict[str, Any]) -> List[Issue]:
    """`null` means unobserved. A blank string or a bare zero does not."""
    metrics = post.get("metrics")
    if metrics is None:
        return []
    if not isinstance(metrics, dict):
        return [Issue("METRIC_NOT_OBSERVED",
                      "metrics is not an object; every metric is either a number or null")]
    issues: List[Issue] = []
    for name, value in metrics.items():
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            issues.append(
                Issue("METRIC_NOT_OBSERVED",
                      f"metric {name!r} is {value!r}; an unobserved metric is null, "
                      "never a blank or a string, and 0 means an observed zero"))
        elif value < 0:
            issues.append(
                Issue("METRIC_NOT_OBSERVED", f"metric {name!r} is negative ({value})"))
    return issues


def _check_account(post: Dict[str, Any], account: Dict[str, Any]) -> List[Issue]:
    """A record may only claim the account its project resolved.

    ``validate_post`` is called with one DNA. If the record names a different
    slug, the two disagree about whose post this is, and grading it against this
    account would silently lend one account's review to another's copy.
    """
    declared = str(post.get("account_slug") or "").strip()
    expected = str(account.get("slug") or "").strip()
    if declared and expected and declared != expected:
        return [Issue("ACCOUNT_MISMATCH",
                      f"record account_slug is {declared!r} but the project's account "
                      f"is {expected!r}; one record cannot borrow another account's gate")]
    return []


def _check_status(post: Dict[str, Any], account: Dict[str, Any]) -> List[Issue]:
    publication = account.get("publication") or {}
    issues: List[Issue] = []
    status = str(post.get("status") or "")
    if status not in POST_STATUSES:
        return [Issue("STATUS_INVALID",
                      f"status is {status!r}; expected one of {list(POST_STATUSES)}")]

    url = post.get("status_url")
    if status == "published":
        if publication.get("requires_status_url", True) and not str(url or "").strip():
            issues.append(
                Issue("PUBLISHED_WITHOUT_URL",
                      "status is 'published' but the record has no status URL; a "
                      "post is published when the real link exists, not when the "
                      "author intended it"))
        if str(url or "").strip():
            known = publication.get("handle")
            handle = known if publication.get("handle_status") == "CONFIRMED" else None
            if not valid_status_url(url):
                issues.append(
                    Issue("PUBLISHED_URL_INVALID",
                          f"status_url {url!r} is not an https://x.com/<handle>/status/<id> link"))
            elif handle and not valid_status_url(url, handle=handle):
                issues.append(
                    Issue("HANDLE_MISMATCH",
                          f"status_url {url!r} is not posted by @{handle}; the account "
                          "owns neither the post nor the evidence"))
    return issues


def validate_post(post: Dict[str, Any], account: Dict[str, Any],
                  root: Optional[Path] = None) -> List[Issue]:
    """Every reason this record is not publishable, in a stable order."""
    editorial = x_editorial.editorial_rules(account, post)
    issues: List[Issue] = []
    issues.extend(_check_account(post, account))
    issues.extend(_check_mode(post, account))
    issues.extend(_check_post_format(post, account))
    issues.extend(_check_copy(post, editorial, account))
    issues.extend(_check_status(post, account))
    issues.extend(_check_alt(post, account))
    issues.extend(_check_image(post, account, root))
    issues.extend(_check_image_status(post, account))
    issues.extend(_check_prompt_ref(post, account))
    issues.extend(_check_provenance(post))
    issues.extend(_check_originality(post, account, root))
    # `x_editorial` reports `(code, detail)` pairs; the record's surface is `Issue`.
    issues.extend(Issue(code, detail) for code, detail in x_editorial.validate_editorial(
        post, account, "\n".join(copy_parts(post))))
    issues.extend(_check_metrics(post))
    return issues


def post_verdict(post: Dict[str, Any], account: Dict[str, Any],
                 root: Optional[Path] = None) -> str:
    """One word for the record's state, derived from the same issues.

    ``DRAFT``        nothing is reviewed yet, so nothing is being claimed
    ``IMAGE_MISSING`` reviewed image-format post whose required card does not exist
    ``READY``        every gate passed and the post is waiting for a person
    ``PUBLISHED``    published, with a real status URL to prove it
    ``BLOCKED``      something is wrong that a person has to fix
    """
    issues = validate_post(post, account, root=root)
    if not issues:
        return "PUBLISHED" if post.get("status") == "published" else "READY"
    codes = {issue.code for issue in issues}
    if codes & {"PUBLISHED_WITHOUT_URL", "PUBLISHED_URL_INVALID", "HANDLE_MISMATCH",
                "STATUS_INVALID"}:
        return "BLOCKED"
    if codes <= IMAGE_CODES:
        return "IMAGE_MISSING"
    if codes <= IMAGE_CODES | {"REVIEW_MISSING"}:
        return "DRAFT"
    return "BLOCKED"
