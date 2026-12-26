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
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any, Iterable
import hashlib
import html
import json
import os
import re
import secrets
from urllib.parse import unquote, urlsplit
from urllib.request import url2pathname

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

# The actual external execution boundary is process-local and shared by the
# batch, native entrypoints and transport. A CLI flag, token, legacy receipt or
# a caller-supplied boolean cannot grant this scope. Operators can still use
# local native previews without a scope; this never authorizes public posting.
class DraftAuthorityError(RuntimeError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


_LOCK = ContextVar("graphic_batch_lock", default=None)
_SCOPE = ContextVar("graphic_draft_execution_scope", default=None)
_SCOPE_ATTESTATION = "active-scope.json"
_SCOPE_ATTESTATION_SCHEMA = "contentops.formal-draft-scope/v1"


@contextmanager
def graphic_batch_lock(root: Path):
    """Serialize all previews and sends; a crashed lock is a reconcile blocker."""
    root = Path(root).resolve()
    runtime = root / ".runtime"
    if runtime.is_symlink() or (runtime.exists() and not runtime.is_dir()):
        raise DraftAuthorityError("BATCH_LOCK_PATH_INVALID")
    runtime.mkdir(parents=True, exist_ok=True)
    lock = runtime / "graphic-batch-execution.lock"
    try:
        lock.mkdir(mode=0o700)
    except FileExistsError:
        raise DraftAuthorityError("BATCH_EXTERNAL_EXECUTION_BUSY") from None
    stat = lock.stat()
    token = _LOCK.set((root, lock, stat.st_dev, stat.st_ino))
    try:
        yield
    finally:
        _LOCK.reset(token)
        lock.rmdir()


def _assert_lock(root: Path):
    active = _LOCK.get()
    if active is None or active[0] != root:
        raise DraftAuthorityError("FORMAL_DRAFT_BATCH_LOCK_REQUIRED")
    lock = active[1]
    try:
        stat = lock.stat()
        if lock.is_symlink() or not lock.is_dir() or (stat.st_dev, stat.st_ino) != active[2:]:
            raise DraftAuthorityError("FORMAL_DRAFT_BATCH_LOCK_REQUIRED")
    except OSError:
        raise DraftAuthorityError("FORMAL_DRAFT_BATCH_LOCK_REQUIRED") from None


@dataclass
class DraftExecutionScope:
    root: Path
    project: Path
    platform: str
    context: dict
    entry: dict
    stamp: dict
    _derived: dict = field(default_factory=dict)
    _uploads: dict = field(default_factory=dict)
    _attestation_nonce: str = ""


def _current_formal_stamp(root, entry, context, *, preview_required):
    # Lazy: this shared library is also used by non-writing offline adapters.
    import graphic_daily as daily
    try:
        return daily.formal_draft_authority(
            root, context["path"], context["manifest_sha256"], platform=entry["platform_id"],
            account=entry["account"], project=entry["project_dir"], content_id=entry["content_id"],
            confirmed_by=context["confirmed_by"], observed_handle=context["observed"][entry["platform_id"]],
            preview_required=preview_required)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        code = str(exc)
        if not re.fullmatch(r"[A-Z][A-Z0-9_]{3,100}", code):
            code = "CURRENT_TARGET_AUTHORITY_UNREADABLE"
        raise DraftAuthorityError(code) from None


def scope_upload_binding(scope) -> tuple[str, str]:
    """Return the project ref and per-scope nonce for the internal child transport."""
    root = getattr(scope, "root", None)
    project = getattr(scope, "project", None)
    if root is None or project is None:
        raise DraftAuthorityError("FORMAL_DRAFT_SCOPE_PROJECT_INVALID")
    try:
        project_ref = Path(project).resolve().relative_to(Path(root).resolve()).as_posix()
    except ValueError:
        raise DraftAuthorityError("FORMAL_DRAFT_SCOPE_PROJECT_INVALID") from None
    nonce = getattr(scope, "_attestation_nonce", "")
    if not isinstance(nonce, str) or not nonce:
        raise DraftAuthorityError("FORMAL_DRAFT_AUTHORITY_REQUIRED")
    return project_ref, nonce


def _write_scope_attestation(scope: "DraftExecutionScope") -> Path:
    """Publish the reviewed visual bytes to the internal child transport.

    The child process cannot see this process's ``ContextVar``. This short-lived
    file inside the already-exclusive batch lock is the only bridge-side record
    of an active revision; it stores only a digest of a per-scope nonce that the
    parent hands to its own child, is bound to this process id so a crashed
    scope does not authorize an upload, and is removed when the scope exits.
    This is a normal-path boundary inside the gate's existing local trust model,
    not an OS security boundary against a local writer forging gate state.
    """
    active = _LOCK.get()
    if active is None:
        raise DraftAuthorityError("FORMAL_DRAFT_BATCH_LOCK_REQUIRED")
    scope._attestation_nonce = secrets.token_hex(32)
    project, nonce = scope_upload_binding(scope)
    path = active[1] / _SCOPE_ATTESTATION
    payload = {
        "schema": _SCOPE_ATTESTATION_SCHEMA,
        "platform": scope.platform,
        "project": project,
        "pid": os.getpid(),
        "nonce_sha256": hashlib.sha256(nonce.encode("ascii")).hexdigest(),
        "visual_sha256": dict(scope.stamp["reviewed_visual_sha256"]),
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    return path


@contextmanager
def reviewed_draft_execution(root, entry, context, expected_stamp):
    """Enter only a real selected manifest target within the held batch lock."""
    root = Path(root).resolve()
    _assert_lock(root)
    if _SCOPE.get() is not None:
        raise DraftAuthorityError("NESTED_FORMAL_DRAFT_SCOPE_REFUSED")
    # Deep-copy input data; do not share a caller-owned mutable stamp.
    snapshot, selected = dict(context), dict(entry)
    snapshot["observed"] = dict(context["observed"])
    stamp, _ = _current_formal_stamp(root, selected, snapshot, preview_required=True)
    if stamp != expected_stamp:
        raise DraftAuthorityError("CURRENT_AUTHORITY_CHANGED")
    scope = DraftExecutionScope(root, Path(entry["project_dir"]).resolve(), entry["platform_id"],
                                snapshot, selected, stamp)
    token = _SCOPE.set(scope)
    attestation: Path | None = None
    try:
        attestation = _write_scope_attestation(scope)
        yield scope
    finally:
        scope._attestation_nonce = ""
        if attestation is not None:
            try:
                attestation.unlink()
            except OSError:
                pass
        _SCOPE.reset(token)


def require_formal_draft(platform_id, project=None):
    """Recheck the *actual* current reviewed source and signed local artifact."""
    scope = _SCOPE.get()
    if (scope is None or scope.platform != platform_id
            or (project is not None and Path(project).resolve() != scope.project)):
        raise DraftAuthorityError("FORMAL_DRAFT_AUTHORITY_REQUIRED")
    _assert_lock(scope.root)
    stamp, _ = _current_formal_stamp(scope.root, scope.entry, scope.context, preview_required=True)
    if stamp != scope.stamp:
        raise DraftAuthorityError("CURRENT_AUTHORITY_CHANGED")
    return scope


def _actual_project_file(scope, file):
    p = Path(file)
    lexical = p.absolute() if p.is_absolute() else (scope.project / p).absolute()
    path = lexical.resolve()
    if path != lexical or scope.project not in path.parents or not path.is_file():
        raise DraftAuthorityError("FORMAL_DRAFT_FILE_OUTSIDE_SELECTION")
    return path, path.relative_to(scope.project).as_posix()


def _sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(128 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _approved_digest(scope, rel, *, visual=False, source=False):
    if visual:
        return scope.stamp["reviewed_visual_sha256"].get(rel)
    if source:
        return scope.stamp["reviewed_source_sha256"].get(rel)
    return scope.stamp["reviewed_rendition_sha256"].get(rel) or scope._derived.get(rel)


def require_transport_file(platform_id, file, *, visual=False, source=False):
    """This exact local file was reviewed, or is a bound CDN-only derivative."""
    scope = require_formal_draft(platform_id)
    path, rel = _actual_project_file(scope, file)
    approved = _approved_digest(scope, rel, visual=visual, source=source)
    if not approved or _sha256_file(path) != approved:
        raise DraftAuthorityError("FORMAL_DRAFT_FILE_NOT_CURRENT_REVIEWED_ARTIFACT")
    return path


def read_transport_file(platform_id, file, *, visual=False, source=False):
    """Verify and return the exact reviewed bytes in one read.

    Transport code must upload the bytes it verified, not re-open a path later.
    """
    scope = require_formal_draft(platform_id)
    path, rel = _actual_project_file(scope, file)
    approved = _approved_digest(scope, rel, visual=visual, source=source)
    if not approved:
        raise DraftAuthorityError("FORMAL_DRAFT_FILE_NOT_CURRENT_REVIEWED_ARTIFACT")
    try:
        data = path.read_bytes()
    except OSError:
        raise DraftAuthorityError("FORMAL_DRAFT_FILE_NOT_CURRENT_REVIEWED_ARTIFACT") from None
    if hashlib.sha256(data).hexdigest() != approved:
        raise DraftAuthorityError("FORMAL_DRAFT_FILE_NOT_CURRENT_REVIEWED_ARTIFACT")
    return path, rel, data


def register_uploaded_url(platform_id, source, url):
    scope = require_formal_draft(platform_id)
    path = require_transport_file(platform_id, source, visual=True)
    parsed = urlsplit(str(url))
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
            or any(char.isspace() for char in str(url))):
        raise DraftAuthorityError("FORMAL_DRAFT_UPLOAD_URL_INVALID")
    scope._uploads.setdefault(str(url), set()).add(path.relative_to(scope.project).as_posix())


def require_uploaded_url(platform_id, url, *, source=None):
    scope = require_formal_draft(platform_id)
    refs = scope._uploads.get(str(url)) or set()
    if not refs or (source is not None and require_transport_file(platform_id, source, visual=True)
                    .relative_to(scope.project).as_posix() not in refs):
        raise DraftAuthorityError("FORMAL_DRAFT_UPLOAD_URL_NOT_APPROVED")
    return str(url)


def require_cover_file(platform_id, value):
    scope = require_formal_draft(platform_id)
    ref = scope.stamp.get("reviewed_cover_ref")
    if not ref:
        raise DraftAuthorityError("FORMAL_DRAFT_COVER_NOT_CURRENT")
    source = scope.project / ref
    if str(value).startswith(("https://", "http://")):
        return require_uploaded_url(platform_id, value, source=source)
    path = require_transport_file(platform_id, value, visual=True)
    if path != source:
        raise DraftAuthorityError("FORMAL_DRAFT_COVER_NOT_CURRENT")
    return path


def require_transport_title(platform_id, title):
    scope = require_formal_draft(platform_id)
    if hashlib.sha256(str(title).strip().encode("utf-8")).hexdigest() != scope.stamp["title_sha256"]:
        raise DraftAuthorityError("FORMAL_DRAFT_TITLE_NOT_CURRENT")


def _validated_substitutions(platform_id, substitutions):
    if not isinstance(substitutions, (list, tuple)):
        raise DraftAuthorityError("FORMAL_DRAFT_DERIVATIVE_INVALID")
    validated = []
    for item in substitutions:
        try:
            old, new = item
        except (TypeError, ValueError):
            raise DraftAuthorityError("FORMAL_DRAFT_DERIVATIVE_INVALID") from None
        match = None
        for prefix, suffix in (('src="', '"'), ("src='", "'"), ("](", ")")):
            if (isinstance(old, str) and isinstance(new, str)
                    and old.startswith(prefix) and old.endswith(suffix)
                    and new.startswith(prefix) and new.endswith(suffix)):
                match = (html.unescape(old[len(prefix):-len(suffix)]),
                         html.unescape(new[len(prefix):-len(suffix)]))
                break
        if not match:
            raise DraftAuthorityError("FORMAL_DRAFT_DERIVATIVE_INVALID")
        old_ref, url = match
        if old_ref.startswith("file:"):
            ref_path = Path(url2pathname(urlsplit(old_ref).path))
        else:
            ref_path = Path(unquote(old_ref))
        source_image = require_transport_file(platform_id, ref_path, visual=True)
        require_uploaded_url(platform_id, url, source=source_image)
        validated.append((old, new))
    return validated


def _expected_derivative_text(platform_id, original, substitutions):
    expected = original.read_text(encoding="utf-8")
    for old, new in _validated_substitutions(platform_id, substitutions):
        expected = expected.replace(old, new)
    return expected


def register_transport_file(platform_id, source, output, substitutions):
    """Prove an in-process derivative differs only by approved CDN URL rewrites."""
    scope = require_formal_draft(platform_id)
    original = require_transport_file(platform_id, source)
    derived, rel = _actual_project_file(scope, output)
    if rel in scope.stamp["reviewed_rendition_sha256"] or original == derived:
        raise DraftAuthorityError("FORMAL_DRAFT_CANNOT_REPLACE_REVIEWED_RENDITION")
    expected = _expected_derivative_text(platform_id, original, substitutions)
    if derived.read_text(encoding="utf-8") != expected:
        raise DraftAuthorityError("FORMAL_DRAFT_DERIVATIVE_CHANGED")
    scope._derived[rel] = _sha256_file(derived)
    return derived


def require_transport_derivative(platform_id, source, content, substitutions):
    """Verify an in-memory derivative differs only by approved CDN URL rewrites.

    This is the same reviewed-source binding as ``register_transport_file`` for
    transports whose draft payload is built in memory rather than written to a
    fourth project file (for example the WeChat official API path).
    """
    require_formal_draft(platform_id)
    original = require_transport_file(platform_id, source)
    if not isinstance(content, str):
        raise DraftAuthorityError("FORMAL_DRAFT_DERIVATIVE_INVALID")
    if content != _expected_derivative_text(platform_id, original, substitutions):
        raise DraftAuthorityError("FORMAL_DRAFT_DERIVATIVE_CHANGED")
    return content


def refuse_unreviewed_execute(platform_id, project, *, regenerate=False):
    """CLI friendly early refusal: no source, credentials, receipt or provider touched."""
    try:
        require_formal_draft(platform_id, project)
        if regenerate:
            raise DraftAuthorityError("CURRENT_REVIEWED_ASSET_REGENERATION_REFUSED")
    except DraftAuthorityError as exc:
        print(json.dumps({"schema": "contentops.formal-draft-boundary/v1", "platform": platform_id,
                          "status": "BLOCKED", "reason": exc.code, "published": False,
                          "publish_authorized": False, "external_action": "none",
                          "remedy": "Prepare a real local preview, obtain a named handoff review and run the current batch manifest."},
                         ensure_ascii=False))
        return True
    return False
