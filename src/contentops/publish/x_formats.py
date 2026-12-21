"""The X native format catalog: one authority for what shape a piece takes.

Why a catalog instead of more members on ``post_format``
-------------------------------------------------------
:mod:`contentops.publish.x_post` grades a *post*: 280 weighted characters, at
most three parts, one 1600x900 card, ALT, an originality block and a real status
URL. ``check_x_account`` pins that contract on purpose
(``visual.post_formats == ["text", "image"]``, ``max_chars_per_post == 280``,
``max_thread_posts`` in 1..3), because a short post is the thing that must never
silently grow.

A **Longer Post** and an **X Article** are not short posts. They have a title or
no title, a cover or no cover, inline media or attachment media, and a length
budget that has nothing to do with 280. Adding them to ``post_format`` would
mean relaxing the check that protects every existing short post, so that gate
stays exactly as it is and long forms get their own record type here.

What this module is, and is not
-------------------------------
It is the *shape* authority: which formats exist, which record schema owns each,
whether a title or cover is required, how many parts are allowed and what local
budget applies. It is not a validator — ``x_post`` grades short posts,
:mod:`contentops.publish.x_longform` grades long forms.

The budgets for long forms are **local operating budgets**, not platform facts.
X's published limits and account eligibility for Articles change, and none of
them has been confirmed against a signed-in editor here. Every long-form profile
therefore carries ``platform_confirmation: "NOT_CONFIRMED"`` and says so in its
``notes``. A person confirms the real limit in the composer; a record that
assumes a number this repository cannot prove is how a piece gets rejected at
paste time.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional

__all__ = [
    "ARTICLE",
    "FORMATS",
    "LONG_FORM_FORMATS",
    "LONG_RECORD_SCHEMA",
    "LONGER_POST",
    "SHORT_FORM_FORMATS",
    "SHORT_POST",
    "SHORT_RECORD_SCHEMA",
    "THREAD",
    "FormatProfile",
    "UnknownFormat",
    "describe",
    "is_long_form",
    "profile_for",
    "profiles",
]

#: The catalog's own schema. A record that names a format does not need to embed
#: this; the catalog is code, and code wins over a copied table.
SCHEMA = "contentops.x-formats/v1"

#: Short forms. Their authority stays ``x-post/v2`` plus the account DNA.
SHORT_POST = "short_post"
THREAD = "thread"

#: Long forms. A separate record type, deliberately not a ``post_format``.
LONGER_POST = "longer_post"
ARTICLE = "article"

SHORT_FORM_FORMATS = (SHORT_POST, THREAD)
LONG_FORM_FORMATS = (LONGER_POST, ARTICLE)
FORMATS = SHORT_FORM_FORMATS + LONG_FORM_FORMATS

SHORT_RECORD_SCHEMA = "contentops.x-post/v2"
LONG_RECORD_SCHEMA = "contentops.x-longform/v1"

#: The default local budget for a Longer Post when the account declares none.
#: This is an operating ceiling chosen so a draft stays readable in the composer,
#: not a claim about X's published maximum.
DEFAULT_LONGER_POST_WEIGHTED = 4000

#: The aspect candidates this repository will *offer* for an Article cover. Both
#: are design candidates: the editor's real crop and safe area have not been
#: confirmed, so a record must still name its own exact canvas.
COVER_ASPECT_CANDIDATES = ("5:2", "16:9")


class UnknownFormat(ValueError):
    """The name is not one of the catalog's formats."""


@dataclass(frozen=True)
class FormatProfile:
    """One native format, described well enough to validate a record against it.

    ``parts`` is ``(min, max)``; a Longer Post is one long part, a Thread is two
    or more short ones. ``weight_budget`` is the per-part weighted ceiling and is
    ``None`` for a form that is not measured in weighted characters (an Article
    is rich text). ``platform_confirmation`` is deliberately a string rather than
    a boolean so the reason survives into a receipt.
    """

    key: str
    label: str
    record_schema: str
    parts: tuple
    weight_budget: Optional[int]
    needs_title: bool
    needs_cover: bool
    inline_media: bool
    limits_source: str
    platform_confirmation: str
    notes: str
    extra: Dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "record_schema": self.record_schema,
            "parts_min": self.parts[0],
            "parts_max": self.parts[1],
            "weight_budget": self.weight_budget,
            "needs_title": self.needs_title,
            "needs_cover": self.needs_cover,
            "inline_media": self.inline_media,
            "limits_source": self.limits_source,
            "platform_confirmation": self.platform_confirmation,
            "notes": self.notes,
            "extra": dict(self.extra),
        }


def _int_or(value: Any, fallback: int) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else fallback


def _short_budget(account: Mapping[str, Any]) -> int:
    editorial = account.get("editorial") or {}
    if not isinstance(editorial, Mapping):
        return 280
    return _int_or(editorial.get("max_chars_per_post"), 280)


def _thread_max(account: Mapping[str, Any]) -> int:
    editorial = account.get("editorial") or {}
    if not isinstance(editorial, Mapping):
        return 3
    # A thread is at least two posts by definition, so a declared ceiling below
    # two would describe a form that cannot exist. Keep the model honest instead
    # of producing a profile with min > max.
    return max(2, _int_or(editorial.get("max_thread_posts"), 3))


def _longer_post_budget(account: Mapping[str, Any]) -> int:
    """The local Longer Post budget, or the conservative default.

    The account may tighten or raise this, but it never inherits the 280 budget:
    a long form that quietly measured itself against a short post would refuse
    every real long draft and teach an author to bypass the gate.
    """
    block = account.get("long_form") or {}
    if isinstance(block, Mapping):
        return _int_or(block.get("longer_post_max_weighted"), DEFAULT_LONGER_POST_WEIGHTED)
    return DEFAULT_LONGER_POST_WEIGHTED


def profiles(account: Optional[Mapping[str, Any]] = None) -> Dict[str, FormatProfile]:
    """Every profile for one account, keyed by format name.

    The short-form entries read the account's own editorial block rather than
    restating 280/3, so this catalog can never disagree with the gate that
    actually enforces them.
    """
    account = account or {}
    short_budget = _short_budget(account)
    thread_max = _thread_max(account)
    longer_budget = _longer_post_budget(account)
    return {
        SHORT_POST: FormatProfile(
            key=SHORT_POST,
            label="Short Post",
            record_schema=SHORT_RECORD_SCHEMA,
            parts=(1, 1),
            weight_budget=short_budget,
            needs_title=False,
            needs_cover=False,
            inline_media=False,
            limits_source="account.editorial.max_chars_per_post",
            platform_confirmation="DOCUMENTED_IN_ACCOUNT_DNA",
            notes=(
                "One post body. The authoritative check is x_post; this entry only "
                "names the same budget so a caller cannot read a different number "
                "off the catalog."
            ),
            extra={"post_format_values": ["text", "image"]},
        ),
        THREAD: FormatProfile(
            key=THREAD,
            label="Thread",
            record_schema=SHORT_RECORD_SCHEMA,
            parts=(2, thread_max),
            weight_budget=short_budget,
            needs_title=False,
            needs_cover=False,
            inline_media=False,
            limits_source="account.editorial.max_thread_posts",
            platform_confirmation="DOCUMENTED_IN_ACCOUNT_DNA",
            notes=(
                "Related posts, each within the short-post budget. The account's "
                "three-part ceiling is an internal constraint kept on purpose "
                "until a real need argues for more."
            ),
        ),
        LONGER_POST: FormatProfile(
            key=LONGER_POST,
            label="Longer Post",
            record_schema=LONG_RECORD_SCHEMA,
            parts=(1, 1),
            weight_budget=longer_budget,
            needs_title=False,
            needs_cover=False,
            inline_media=False,
            limits_source="account.long_form.longer_post_max_weighted (local budget)",
            platform_confirmation="NOT_CONFIRMED",
            notes=(
                "One long body with attachment media, no title and no cover. The "
                "weighted budget is a local operating ceiling; X's real limit has "
                "not been confirmed in a signed-in editor here, so a length "
                "verdict is an estimate and the composer remains the authority."
            ),
        ),
        ARTICLE: FormatProfile(
            key=ARTICLE,
            label="X Article",
            record_schema=LONG_RECORD_SCHEMA,
            parts=(1, 1),
            weight_budget=None,
            needs_title=True,
            needs_cover=True,
            inline_media=True,
            limits_source="editor (not reproducible offline)",
            platform_confirmation="NOT_CONFIRMED",
            notes=(
                "Rich-text article: title, subtitle, cover, ordered body sections "
                "and media placed inside the body. Account eligibility and the "
                "editor's real crop/safe area are unverified; a record names its "
                "own exact canvas and a person confirms it in the editor."
            ),
            extra={"cover_aspect_candidates": list(COVER_ASPECT_CANDIDATES)},
        ),
    }


def profile_for(name: Any, account: Optional[Mapping[str, Any]] = None) -> FormatProfile:
    """The profile for ``name``, or :class:`UnknownFormat`.

    Accepting a near-miss spelling would be worse than refusing: ``longerpost``
    silently becoming something else is how a long draft gets graded as a short
    post.
    """
    key = str(name or "").strip()
    table = profiles(account)
    if key not in table:
        raise UnknownFormat(
            f"format {key!r} is not one of {list(FORMATS)}; a long form is not a "
            "value of post_format"
        )
    return table[key]


def is_long_form(name: Any) -> bool:
    return str(name or "").strip() in LONG_FORM_FORMATS


def describe(account: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """A serializable view, for a CLI ``--formats`` and for a receipt."""
    table = profiles(account)
    return {
        "schema": SCHEMA,
        "formats": [table[key].as_dict() for key in FORMATS],
        "note": (
            "short_post and thread keep their authority in x_post and the account "
            "DNA; longer_post and article are a separate record type. Long-form "
            "limits are local budgets whose platform confirmation is NOT_CONFIRMED."
        ),
    }
