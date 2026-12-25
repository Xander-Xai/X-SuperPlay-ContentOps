"""Whether a packed graphic draft may be handed to an external delivery tool.

Why this is a separate module
-----------------------------
Packing a draft is local and reversible. Handing it to a browser bridge is
neither: the bridge types into a logged-in session and creates a real platform
draft. ``scripts/graphic_deliver.py`` used to print ``NOTE hard blockers present
(仍会尝试投递)`` and then deliver anyway — validation was advisory, so the only
thing standing between a failing draft and a platform was a human reading the
log. This module makes validation a precondition instead of a comment.

What it governs, and what it deliberately does not
--------------------------------------------------
It governs the hand-off to a channel that can create a **draft**. It is not a
publication authority: no branch here authorises a mass send, an API publish or
a direct post.

The registry's ``publish_mode: NOT_IMPLEMENTED`` is a claim that *this
repository* implements no platform publication API. It is not a claim that no
draft channel exists — ``config/platforms/graphic-platforms.yaml`` declares those
channels explicitly, and the CSDN bridge has created real drafts. So the gate
reads the channel declaration for draft capability and reads ``publish_mode``
only to refuse publication modes.

The rules, in order of severity
-------------------------------
1. an unregistered platform is refused — the registry is the only list;
2. a draft whose blockers revoke delivery or external write is refused — delivery
   consumes validation, it never replaces it; a production-only blocker is
   recorded in the decision but does not stop a manual draft;
3. a draft asserting ``publish_authorized: true`` is refused — that is a founder
   decision recorded elsewhere, never something a draft may assert;
4. Douyin is refused unconditionally: delegated publishing is not integrated and
   its official terms add subject eligibility, per-account authorisation,
   user-initiated action and an anti-homogenisation rule this pipeline cannot
   satisfy;
5. any mode other than ``draft`` is refused — a mass send is a different action
   with a different consequence;
6. a platform with no draft-capable channel is refused, naming the channels it
   does have.

A refusal is not an error. It is the recorded answer, with reasons.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

from . import graphic_specs

__all__ = [
    "DRAFT_ONLY",
    "REFUSED",
    "STRUCTURAL_CHECK",
    "DRAFT_PREVIEW",
    "FORMAL_PRODUCTION",
    "PLATFORM_DELIVERY",
    "EXTERNAL_WRITE",
    "PERMISSIONS",
    "Decision",
    "authorize_delivery",
    "blocker_code",
    "blocker_permissions",
    "classify_blockers",
    "revoked_permissions",
    "revokes",
]

DRAFT_ONLY = "DRAFT_ONLY"
REFUSED = "REFUSED"

# X's official Automation Rules (April 2026) prohibit non-API website automation.
# There is no verified/authorized official X Articles writer in this repository.
# Keep this policy independent of account login, owner copy approvals and provider
# availability. The manual editor is not an external automated write.
X_NON_API_AUTOMATION_BLOCKED = "X_NON_API_AUTOMATION_BLOCKED"
X_POLICY_REFUSAL = (X_NON_API_AUTOMATION_BLOCKED + ": X restricts automated website operations; "
                    "use the native editor manually. An authorized official API needs a separate implementation and verification.")


def x_policy_applies(platform_id: str) -> bool:
    return str(platform_id).strip().casefold() in {"x", "twitter", "x.com", "twitter.com"}


#: The permissions a blocker can revoke, weakest first. A blocker never revokes
#: a structural check or a draft preview: those are how a human sees what is
#: wrong. Each known blocker revokes only the permissions it actually governs, so
#: a production-only blocker does not silently stop a manual draft delivery and a
#: delivery blocker does not pretend the content was never produced.
STRUCTURAL_CHECK = "STRUCTURAL_CHECK"
DRAFT_PREVIEW = "DRAFT_PREVIEW"
FORMAL_PRODUCTION = "FORMAL_PRODUCTION"
PLATFORM_DELIVERY = "PLATFORM_DELIVERY"
EXTERNAL_WRITE = "EXTERNAL_WRITE"

PERMISSIONS = (STRUCTURAL_CHECK, DRAFT_PREVIEW, FORMAL_PRODUCTION,
               PLATFORM_DELIVERY, EXTERNAL_WRITE)

#: Every permission a consumer can revoke. An unknown blocker fails closed.
_ALL_ABOVE_PREVIEW = frozenset({FORMAL_PRODUCTION, PLATFORM_DELIVERY, EXTERNAL_WRITE})

#: Blocker code -> the permissions it revokes. Codes are matched before the first
#: ``:`` because shaping blockers carry their measurement there.
BLOCKER_PERMISSIONS: dict[str, frozenset[str]] = {
    # A reshaped body is not the reviewed text: no faithful production or delivery.
    "TITLE_OVER_HARD": _ALL_ABOVE_PREVIEW,
    "TITLE_OVER_HARD_LIMIT": _ALL_ABOVE_PREVIEW,
    "BODY_OVER_HARD": _ALL_ABOVE_PREVIEW,
    "BODY_OVER_HARD_LIMIT": _ALL_ABOVE_PREVIEW,
    "BODY_REWRITTEN": _ALL_ABOVE_PREVIEW,
    # The host's graphic production capability is unproven: formal production
    # stops, but the manual package and a draft delivery are still human actions.
    "HOST_CAPABILITY_UNVERIFIED": frozenset({FORMAL_PRODUCTION}),
    # A PLANNED platform has no executable delivery channel.
    "PLATFORM_PLACEHOLDER": frozenset({PLATFORM_DELIVERY, EXTERNAL_WRITE}),
    "COVER_REQUIRED": _ALL_ABOVE_PREVIEW,
    "CATEGORY_AND_TAG_REQUIRED": frozenset({PLATFORM_DELIVERY, EXTERNAL_WRITE}),
    "AWAITING_FOUNDER_REVIEW": frozenset({PLATFORM_DELIVERY, EXTERNAL_WRITE}),
    "PACKAGE_NOT_IN_MANUAL_REVIEW": frozenset({PLATFORM_DELIVERY, EXTERNAL_WRITE}),
    "HUMAN_REVIEW_STATE_UNEXPECTED": frozenset({PLATFORM_DELIVERY, EXTERNAL_WRITE}),
    "SHARED_COPY_OFFLINE_ONLY": frozenset({PLATFORM_DELIVERY, EXTERNAL_WRITE}),
    "WECHAT_PUBLISH_UNAUTHORIZED": frozenset({EXTERNAL_WRITE}),
    X_NON_API_AUTOMATION_BLOCKED: frozenset({PLATFORM_DELIVERY, EXTERNAL_WRITE}),
    "HTML_VALIDATION_WARNINGS": _ALL_ABOVE_PREVIEW,
}

#: An unknown blocker fails closed: it revokes every permission above preview.
UNKNOWN_BLOCKER_PERMISSIONS = _ALL_ABOVE_PREVIEW


def blocker_code(blocker: Any) -> str:
    """The stable code of a blocker, without its ``:measurement`` suffix."""
    return str(blocker).split(":", 1)[0].strip()


def blocker_permissions(blocker: Any) -> frozenset[str]:
    """The permissions one blocker revokes. Unknown codes fail closed."""
    return BLOCKER_PERMISSIONS.get(blocker_code(blocker), UNKNOWN_BLOCKER_PERMISSIONS)


def revoked_permissions(blockers: Iterable[Any]) -> set[str]:
    """Union of the permissions revoked by every blocker in ``blockers``."""
    revoked: set[str] = set()
    for blocker in blockers or ():
        revoked.update(blocker_permissions(blocker))
    return revoked


def revokes(blockers: Iterable[Any], permission: str) -> bool:
    return permission in revoked_permissions(blockers)


def classify_blockers(blockers: Iterable[Any]) -> dict[str, list[str]]:
    """Map each revoked permission to the blocker codes that revoke it.

    This is the record a receipt carries: the same blocker list, grouped by the
    permission it actually controls instead of one flat severity.
    """
    out: dict[str, list[str]] = {}
    for blocker in blockers or ():
        for permission in blocker_permissions(blocker):
            out.setdefault(permission, []).append(str(blocker))
    return {permission: sorted(set(items)) for permission, items in out.items()}

#: Platforms whose delegated publishing may never be handed to a tool here.
UNCONDITIONALLY_REFUSED = {
    "douyin": (
        "DOUYIN_DELEGATED_PUBLISHING_NOT_INTEGRATED: the official interface is "
        "limited to authorised government, media and enterprise subjects, requires "
        "per-use user initiation, and prohibits homogenised content; this pipeline "
        "cannot satisfy those conditions"
    ),
}


@dataclass(frozen=True)
class Decision:
    """The recorded answer, never a bare boolean."""

    platform_id: str
    outcome: str
    reasons: tuple[str, ...] = field(default_factory=tuple)
    required_conditions: tuple[str, ...] = field(default_factory=tuple)
    channel: str = ""

    @property
    def allowed(self) -> bool:
        return self.outcome != REFUSED

    def to_dict(self) -> dict[str, Any]:
        return {
            "platform_id": self.platform_id,
            "outcome": self.outcome,
            "reasons": list(self.reasons),
            "required_conditions": list(self.required_conditions),
            "channel": self.channel,
        }


def _draft_channel(platform_id: str) -> dict[str, Any] | None:
    """The first declared channel that can create a draft."""
    for channel in graphic_specs.channels(platform_id):
        if channel.get("draft_only"):
            return channel
    return None


def authorize_delivery(
    platform_id: str,
    *,
    blockers: list[str] | tuple[str, ...] = (),
    publish_authorized_claim: bool = False,
    mode: str = "draft",
) -> Decision:
    """Decide whether one packed draft may go to a delivery channel."""
    policy = UNCONDITIONALLY_REFUSED.get(platform_id)
    if policy:
        # Checked before registry membership on purpose: Douyin is not a graphic
        # platform at all, so reporting "unknown platform" would hide the real
        # reason and invite someone to "fix" it by adding a spec row.
        return Decision(platform_id, REFUSED, (policy,))

    try:
        registered = platform_id in graphic_specs.platform_ids()
    except graphic_specs.SpecError:
        registered = False

    if not registered:
        return Decision(platform_id, REFUSED, ("UNKNOWN_PLATFORM: 不在平台规格表内",))

    if str(mode).lower() != "draft":
        return Decision(
            platform_id, REFUSED,
            (f"MODE_NOT_AUTHORIZED: 只允许草稿边界，收到 {mode!r}；群发/直发是另一种动作",),
            ("mode=draft",),
        )

    if publish_authorized_claim:
        return Decision(
            platform_id, REFUSED,
            ("DRAFT_ASSERTS_AUTHORIZATION: publish_authorized 只能由创始人决定，草稿本身无权声明",),
        )

    # Delivery is an external write, so it is refused by a blocker that revokes
    # either permission. A blocker that only revokes formal production is
    # recorded as a condition but does not stop a manual draft delivery; an
    # unknown code fails closed into both permissions.
    delivery_blockers = [
        blocker for blocker in blockers
        if blocker_permissions(blocker) & {PLATFORM_DELIVERY, EXTERNAL_WRITE}
    ]
    if delivery_blockers:
        return Decision(
            platform_id, REFUSED,
            (f"DRAFT_HAS_HARD_BLOCKERS: {len(delivery_blockers)} 项未解决 — "
             + "; ".join(str(b) for b in delivery_blockers),),
            ("resolve-core-blockers",),
        )

    # A production-only blocker is not silently ignored: it is carried into the
    # decision so the receipt still shows that formal production is blocked.
    production_only = [
        blocker for blocker in blockers
        if blocker not in delivery_blockers
        and FORMAL_PRODUCTION in blocker_permissions(blocker)
    ]
    conditions = tuple(f"PRODUCTION_BLOCKED:{blocker}" for blocker in production_only)

    # A local draft can still be prepared and reviewed; this is the external
    # action gate, and no conditional return here enables the historical bridge.
    if x_policy_applies(platform_id):
        return Decision(platform_id, REFUSED, (X_POLICY_REFUSAL,),
                        conditions + ("native_editor_manually",), "wechatsync:x")

    channel = _draft_channel(platform_id)
    if channel is None:
        available = [str(c.get("id")) for c in graphic_specs.channels(platform_id)]
        return Decision(
            platform_id, REFUSED,
            (f"NO_DRAFT_CHANNEL: 该平台没有 draft_only 通道；已声明 {available or '无'}",),
            conditions,
        )

    return Decision(platform_id, DRAFT_ONLY, ("DRAFT_BOUNDARY: 仅创建平台草稿",),
                    conditions, str(channel.get("id")))
