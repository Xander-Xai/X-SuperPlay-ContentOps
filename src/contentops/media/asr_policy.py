"""Project-level online ASR authorization policy and per-audio grants.

A named human signs one project-level policy
(``receipts/asr-egress-authorization.json``, schema
``contentops.asr-egress-policy/v1``) with explicit expiry and cost ceilings.
Because the audio digest changes on every re-render, single-use grants are
**derived** from the policy at run time via :func:`derive_grant`, then
validated by :mod:`asr_egress_auth` like any other grant. This module never
reads credentials, ``.env`` files or the network, and every check fails
closed.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional

from contentops.media import asr_egress_auth

__all__ = [
    "POLICY_REL",
    "POLICY_SCHEMA",
    "POLICY_PROCESSOR",
    "POLICY_PURPOSE",
    "AsrPolicyError",
    "derive_grant",
    "load_and_verify_policy",
    "write_policy",
]

POLICY_REL = Path("receipts") / "asr-egress-authorization.json"
POLICY_SCHEMA = "contentops.asr-egress-policy/v1"
POLICY_PROCESSOR = "minimax"
POLICY_PURPOSE = "narration-backcheck"

_HEX64 = re.compile(r"^[0-9a-f]{64}$")

_FORBIDDEN_REVIEWERS = frozenset({"agent", "auto", "ai", "automation", "system"})

POLICY_MISSING = "POLICY_MISSING"
POLICY_INVALID = "POLICY_INVALID"
POLICY_EXPIRED = "POLICY_EXPIRED"
REVIEWER_REQUIRED = "REVIEWER_REQUIRED"
POLICY_CONFIRM_REQUIRED = "POLICY_CONFIRM_REQUIRED"
SCRIPT_SHA_MISMATCH = "SCRIPT_SHA_MISMATCH"


class AsrPolicyError(RuntimeError):
    """A policy was missing, malformed, expired or otherwise unusable."""

    def __init__(self, code: str, detail: str) -> None:
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}")


def _normalise_reviewer(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise AsrPolicyError(REVIEWER_REQUIRED, "policy reviewer must be a named human")
    reviewer = value.strip()
    if reviewer.lower() in _FORBIDDEN_REVIEWERS:
        raise AsrPolicyError(
            REVIEWER_REQUIRED,
            f"policy reviewer {reviewer!r} is not a named human reviewer",
        )
    return reviewer


def _validate_policy(payload: Any, *, now: Optional[Any] = None) -> Dict[str, Any]:
    if not isinstance(payload, dict):
        raise AsrPolicyError(POLICY_INVALID, "policy file must be a JSON object")
    if payload.get("schema") != POLICY_SCHEMA:
        raise AsrPolicyError(
            POLICY_INVALID, f"policy schema must be {POLICY_SCHEMA}"
        )
    if payload.get("processor") != POLICY_PROCESSOR:
        raise AsrPolicyError(
            POLICY_INVALID, f"policy processor must be {POLICY_PROCESSOR!r}"
        )
    if payload.get("purpose") != POLICY_PURPOSE:
        raise AsrPolicyError(
            POLICY_INVALID, f"policy purpose must be {POLICY_PURPOSE!r}"
        )
    reviewer = _normalise_reviewer(payload.get("reviewer"))
    for field in ("approved_at", "expires_at"):
        try:
            asr_egress_auth._parse_utc(
                payload.get(field), field=field, require_aware=True
            )
        except asr_egress_auth.EgressAuthorizationError as exc:
            raise AsrPolicyError(POLICY_INVALID, exc.detail) from None
    try:
        scope = asr_egress_auth._normalise_cost_scope(payload.get("cost_scope"))
    except asr_egress_auth.EgressAuthorizationError as exc:
        raise AsrPolicyError(POLICY_INVALID, exc.detail) from None
    script_sha = payload.get("script_sha256")
    if script_sha is not None:
        if not isinstance(script_sha, str) or not _HEX64.match(script_sha.strip().lower()):
            raise AsrPolicyError(
                POLICY_INVALID, "script_sha256 must be a 64-character hex digest"
            )
    from datetime import datetime, timezone

    try:
        current = (
            asr_egress_auth._parse_utc(now, field="now")
            if now is not None else datetime.now(timezone.utc)
        )
        expires = asr_egress_auth._parse_utc(
            payload.get("expires_at"), field="expires_at", require_aware=True
        )
    except asr_egress_auth.EgressAuthorizationError as exc:
        raise AsrPolicyError(POLICY_INVALID, exc.detail) from None
    if current >= expires:
        raise AsrPolicyError(
            POLICY_EXPIRED,
            "policy expired at "
            + expires.isoformat()
            + "; ask a named human to re-authorize",
        )
    return {
        "schema": POLICY_SCHEMA,
        "processor": POLICY_PROCESSOR,
        "purpose": POLICY_PURPOSE,
        "reviewer": reviewer,
        "approved_at": payload["approved_at"],
        "expires_at": payload["expires_at"],
        "cost_scope": scope,
        "script_sha256": (
            script_sha.strip().lower() if isinstance(script_sha, str) else None
        ),
        "note": payload.get("note") or "",
    }


def write_policy(path: Path, policy: Dict[str, Any], *, now: Optional[Any] = None) -> Path:
    """Validate then atomically persist a project ASR authorization policy."""
    verified = _validate_policy(policy, now=now)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, delete=False, suffix=".tmp"
    )
    try:
        with handle:
            json.dump(verified, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(handle.name, path)
    except BaseException:
        try:
            os.unlink(handle.name)
        except OSError:
            pass
        raise
    return path


def load_and_verify_policy(project: Path, *, now: Optional[Any] = None) -> Dict[str, Any]:
    """Load the project policy and verify schema, reviewer and validity window.

    Raises :class:`AsrPolicyError` (never reads credentials or the network).
    """
    path = Path(project) / POLICY_REL
    if not path.is_file():
        raise AsrPolicyError(
            POLICY_MISSING,
            f"no ASR egress authorization policy at {path.as_posix()}; "
            "run scripts/asr_authorize.py --confirm first",
        )
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise AsrPolicyError(POLICY_INVALID, f"unreadable policy file: {exc}") from None
    return _validate_policy(payload, now=now)


def derive_grant(
    policy: Dict[str, Any],
    audio_sha256: str,
    audio_bytes: int,
    *,
    max_requests_cap: int = 20,
    now: Optional[Any] = None,
    script_sha256: Optional[str] = None,
) -> Dict[str, Any]:
    """Derive a per-audio single-run grant from the project policy.

    ``max_audio_bytes`` deliberately keeps the policy ceiling instead of
    shrinking to this run's file size: ``validate_grant``'s byte-ceiling
    semantics then stay "never above the authorized maximum", independent of
    which audio the grant was derived for. ``policy_reviewer`` is carried as
    audit information; :func:`asr_egress_auth.grant_id_for` ignores unknown
    extra fields, so the ``grant_id`` digest stays stable over the five bound
    fields.
    """
    if not isinstance(policy, dict):
        raise AsrPolicyError(POLICY_INVALID, "policy must be a verified object")
    verified = _validate_policy(policy, now=now)
    declared = verified.get("script_sha256")
    if declared:
        provided = (script_sha256 or "").strip().lower()
        if not provided:
            raise AsrPolicyError(
                SCRIPT_SHA_MISMATCH,
                "policy binds a script_sha256; derive_grant requires a matching value",
            )
        if provided != declared:
            raise AsrPolicyError(
                SCRIPT_SHA_MISMATCH,
                "script_sha256 does not match the policy-bound script fingerprint",
            )
    try:
        scope = asr_egress_auth._normalise_cost_scope(verified.get("cost_scope"))
    except asr_egress_auth.EgressAuthorizationError as exc:
        raise AsrPolicyError(POLICY_INVALID, exc.detail) from None
    cap = int(max_requests_cap) if max_requests_cap else 20
    grant_scope: Dict[str, Any] = {
        "max_requests": min(cap, scope["max_requests"]),
        # Kept at the policy ceiling on purpose (see docstring).
        "max_audio_bytes": scope["max_audio_bytes"],
    }
    if "max_cost_units" in scope:
        grant_scope["max_cost_units"] = scope["max_cost_units"]
    grant: Dict[str, Any] = {
        "schema": asr_egress_auth.AUTH_SCHEMA,
        "audio_sha256": str(audio_sha256 or "").strip().lower(),
        "processor": verified["processor"],
        "purpose": verified["purpose"],
        "expires_at": verified["expires_at"],
        "cost_scope": grant_scope,
        "policy_reviewer": verified["reviewer"],
        "policy_schema": POLICY_SCHEMA,
    }
    return grant
