"""Read-only local operations and dual-draft-box reconciliation view (OSS-04).

Combines caller-supplied redacted records and an optional read-only scan of a
``draft_attempts`` state directory into a single normalized snapshot. This
module performs no network calls, reads no credentials, writes no files, and
never mutates caller inputs.

Upstream integration
--------------------
Callers such as ``scripts/graphic_operations.py`` or ``ops_brief`` should keep
this module decoupled from their own imports. Pass RAW
``contentops.publish-backfill/v1`` receipt dicts directly in
``build_dual_draft_view(backfills=[...], ...)`` so provenance is validated
through :func:`from_publication_receipt`; records returned by
:func:`from_publication_receipt` are display-only and must not be fed back into
``backfills`` for provenance (they carry no receipt schema and therefore yield
``manual_backfill``, never ``platform_readback``). Rows claim
``platform_readback`` provenance only for a validated raw ``PUBLISHED_VERIFIED``
receipt with a ``VERIFIED`` readback.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from contentops.platforms import draft_attempts
from contentops.publish import backfill as backfill_contract

SCHEMA = "contentops.dual-draft-view/v1"
ALLOWED_DATA_SOURCES = ("manual_backfill", "platform_readback", "cache", "unknown")

_PLATFORM_ALIASES = {"gzh": "wechat_article"}
_ENTRY_ID_PRECEDENCE = ("local_draft", "attempt", "readback", "backfill", "cache")
_REMOTE_STATE_PRECEDENCE = ("backfill", "readback", "cache", "attempt", "local_draft")
_POST_URL_PRECEDENCE = ("backfill", "readback", "cache", "attempt", "local_draft")
_VERSION_PRECEDENCE = ("local_draft", "attempt", "readback", "backfill", "cache")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_DEFAULT_PORTS = {"http": 80, "https": 443}
_RECEIPT_STATUS_MAP = {
    "PUBLISHED_VERIFIED": "verified",
    "PUBLISHED_RECORDED": "confirmed",
    "VERIFIED_PUBLISHED": "verified",
    "REPORTED_PUBLISHED": "confirmed",
}


def _clean_str(value: object) -> str:
    if not isinstance(value, str):
        return ""
    return value.strip()


def _normalize_platform(value: object) -> str:
    raw = _clean_str(value).lower()
    return _PLATFORM_ALIASES.get(raw, raw)


def _normalize_url(url: str) -> str:
    """Normalize a URL for conflict comparison without altering emitted URLs."""
    raw = _clean_str(url)
    if not raw:
        return ""
    parts = urlsplit(raw)
    scheme = parts.scheme.lower()
    hostname = (parts.hostname or "").lower()
    if ":" in hostname and not hostname.startswith("["):
        hostname = f"[{hostname}]"
    try:
        port = parts.port
    except ValueError:
        netloc = parts.netloc.lower()
    else:
        userinfo = ""
        if parts.username is not None:
            userinfo = parts.username
            if parts.password is not None:
                userinfo = f"{userinfo}:{parts.password}"
            userinfo = f"{userinfo}@"
        if port is not None and port != _DEFAULT_PORTS.get(scheme):
            netloc = f"{userinfo}{hostname}:{port}"
        elif hostname:
            netloc = f"{userinfo}{hostname}"
        else:
            netloc = parts.netloc.lower()
    path = parts.path.rstrip("/") or "/" if (scheme or netloc) else parts.path.rstrip("/")
    query = (
        urlencode(sorted(parse_qsl(parts.query, keep_blank_values=True)))
        if parts.query
        else ""
    )
    return urlunsplit((scheme, netloc, path, query, ""))


def _parse_ts(raw: str) -> datetime | None:
    """Parse an ISO-8601 timestamp string for comparison; naive assumes UTC."""
    text = _clean_str(raw)
    if not text or text.lower() == "unknown":
        return None
    if text[-1:] in ("Z", "z"):
        text = f"{text[:-1]}+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _select_latest_timestamp(timestamps: list[str]) -> str:
    """Return the original string for the latest parsed ISO-8601 timestamp."""
    if not timestamps:
        return "unknown"
    parsed: list[tuple[datetime, str]] = []
    for raw in timestamps:
        dt = _parse_ts(raw)
        if dt is not None:
            parsed.append((dt, raw))
    if parsed:
        return max(parsed, key=lambda pair: pair[0])[1]
    return max(timestamps)


def _sanitize_cell(value: object) -> str:
    """Escape delimiters and strip C0 control characters for table rendering."""
    text = str(value)
    text = text.replace("\r", " ").replace("\n", " ").replace("\t", " ")
    text = text.replace("|", "/")
    return _CONTROL_CHARS_RE.sub("", text)


def _content_version_from_receipt(
    receipt: dict[str, Any],
    validated: dict[str, Any],
) -> str:
    if "published_version" in receipt:
        version = receipt.get("published_version")
        if not isinstance(version, dict):
            raise ValueError(
                "INVALID_PUBLICATION_RECEIPT: PUBLISHED_VERSION_INVALID"
            )
        source_commit = version.get("source_commit")
        artifact_sha = version.get("artifact_sha256")
        if "source_commit" in version:
            if not isinstance(source_commit, str) or not (
                backfill_contract._COMMIT.fullmatch(source_commit)
            ):
                raise ValueError(
                    "INVALID_PUBLICATION_RECEIPT: PUBLISHED_VERSION_INVALID"
                )
        if "artifact_sha256" in version:
            if not isinstance(artifact_sha, str) or not (
                backfill_contract._SHA256.fullmatch(artifact_sha)
            ):
                raise ValueError(
                    "INVALID_PUBLICATION_RECEIPT: PUBLISHED_VERSION_INVALID"
                )
        if "source_commit" in version:
            return source_commit
        if "artifact_sha256" in version:
            return artifact_sha[:12]
        raise ValueError(
            "INVALID_PUBLICATION_RECEIPT: PUBLISHED_VERSION_INVALID"
        )

    legacy_version = validated.get("published_version")
    legacy_version = legacy_version if isinstance(legacy_version, dict) else {}
    return (
        _clean_str(legacy_version.get("source_commit"))
        or _clean_str(legacy_version.get("artifact_sha256"))[:12]
        or _clean_str(receipt.get("artifact_sha256"))[:12]
        or "unknown"
    )


def from_publication_receipt(receipt: dict[str, Any]) -> dict[str, str]:
    """Convert a validated ``publish_backfill`` receipt dict for display only.

    Reuses the existing ``contentops.publish.backfill`` authority so invalid,
    contradictory, FAILED/UNAVAILABLE-readback, or unverified
    ``PUBLISHED_VERIFIED`` receipts fail closed with a code-only ``ValueError``.
    Only a validated ``PUBLISHED_VERIFIED`` receipt with a ``VERIFIED``
    readback claims ``platform_readback`` provenance; recorded-only receipts
    stay ``manual_backfill``. Nested ``published_version`` fields are validated
    against the backfill commit-hash and SHA-256 rules before use.

    The returned record is display-only: it is not a
    ``contentops.publish-backfill/v1`` receipt, so feeding it back into
    ``build_dual_draft_view(backfills=[...])`` yields ``manual_backfill`` (safe
    under-claim), never ``platform_readback``. Pass the RAW receipt to
    ``build_dual_draft_view`` for provenance validation.
    """
    try:
        validated = backfill_contract.validate_stored_receipt(receipt)
    except backfill_contract.BackfillError as exc:
        raise ValueError(f"INVALID_PUBLICATION_RECEIPT: {exc.code}") from None

    platform = _normalize_platform(validated.get("platform")) or "unknown"
    account = (
        _clean_str(validated.get("account_handle"))
        or _clean_str(receipt.get("account"))
        or "unknown"
    )
    content_id = _clean_str(validated.get("content_id")) or "unknown"
    content_version = _content_version_from_receipt(receipt, validated)
    post_url = _clean_str(validated.get("post_url"))
    readback = validated.get("readback")
    readback = readback if isinstance(readback, dict) else {}
    timestamp = (
        _clean_str(validated.get("published_at"))
        or _clean_str(validated.get("confirmed_at"))
        or _clean_str(readback.get("checked_at"))
        or "unknown"
    )
    entry_id = (
        _clean_str(receipt.get("entry_id"))
        or f"backfill:{platform}:{content_id}"
    )
    status = _clean_str(validated.get("status")).upper()
    remote_state = _RECEIPT_STATUS_MAP.get(
        status,
        "confirmed" if post_url else "unknown",
    )
    data_source = (
        "platform_readback"
        if status == "PUBLISHED_VERIFIED"
        else "manual_backfill"
    )
    return {
        "entry_id": entry_id,
        "platform": platform,
        "account": account,
        "content_id": content_id,
        "content_version": content_version,
        "post_url": post_url,
        "remote_state": remote_state,
        "timestamp": timestamp,
        "data_source": data_source,
    }


def _scan_state_root(state_root: Path | str | None) -> list[dict[str, Any]]:
    """Read-only scan of ``<64-hex>`` attempt markers under ``state_root``.

    Never creates, modifies, or deletes any directory or file. Unreadable,
    unsafe, or unresolved markers are surfaced with ``outcome="unknown"``.
    Raises ``ValueError`` when a non-None ``state_root`` is invalid or
    unreadable (fail closed).
    """
    if state_root is None:
        return []
    if isinstance(state_root, Path):
        if _clean_str(str(state_root)) == "":
            raise ValueError("INVALID_STATE_ROOT: state_root must not be blank")
        root = state_root
    elif isinstance(state_root, str):
        if _clean_str(state_root) == "":
            raise ValueError("INVALID_STATE_ROOT: state_root must not be blank")
        root = Path(state_root)
    else:
        raise ValueError("INVALID_STATE_ROOT: state_root must be a path or string")

    try:
        if root.is_symlink():
            raise ValueError("INVALID_STATE_ROOT: state_root must not be a symlink")
        if not root.exists():
            raise ValueError("INVALID_STATE_ROOT: state_root does not exist")
        if not root.is_dir():
            raise ValueError("INVALID_STATE_ROOT: state_root must be a directory")
        markers = sorted(
            (
                entry
                for entry in root.iterdir()
                if entry.is_dir()
                and not entry.is_symlink()
                and _HEX64_RE.fullmatch(entry.name)
            ),
            key=lambda entry: entry.name,
        )
    except OSError as exc:
        raise ValueError("INVALID_STATE_ROOT: unable to read state_root") from exc

    records: list[dict[str, Any]] = []
    for marker in markers:
        short_id = marker.name[:16]
        if draft_attempts._retry_ledger_unsafe(marker):
            records.append(
                {
                    "entry_id": f"attempt:{short_id}",
                    "attempt_id": short_id,
                    "platform": "unknown",
                    "account": "unknown",
                    "content_id": short_id,
                    "content_version": "unknown",
                    "outcome": "unknown",
                    "timestamp": "unknown",
                }
            )
            continue

        current, _authorized_retry_pending = draft_attempts._active_attempt_dir(marker)
        meta_state, meta = draft_attempts._read_attempt_meta(current)
        if meta_state == "absent" and current != marker:
            meta_state, meta = draft_attempts._read_attempt_meta(marker)
        if meta_state != "ok" or not isinstance(meta, dict):
            records.append(
                {
                    "entry_id": f"attempt:{short_id}",
                    "attempt_id": short_id,
                    "platform": "unknown",
                    "account": "unknown",
                    "content_id": short_id,
                    "content_version": "unknown",
                    "outcome": "unknown",
                    "timestamp": "unknown",
                }
            )
            continue

        attempt_sha = _clean_str(meta.get("attempt_sha256"))
        platform = _normalize_platform(meta.get("platform")) or "unknown"
        account = _clean_str(meta.get("account")) or "unknown"
        content_id = (attempt_sha or marker.name)[:16]

        if attempt_sha != marker.name:
            records.append(
                {
                    "entry_id": f"attempt:{short_id}",
                    "attempt_id": short_id,
                    "platform": platform,
                    "account": account,
                    "content_id": content_id,
                    "content_version": "unknown",
                    "outcome": "unknown",
                    "timestamp": "unknown",
                }
            )
            continue

        outcome = draft_attempts._marker_outcome_state(current, marker.name)
        if outcome == "unknown":
            records.append(
                {
                    "entry_id": f"attempt:{short_id}",
                    "attempt_id": short_id,
                    "platform": platform,
                    "account": account,
                    "content_id": content_id,
                    "content_version": "unknown",
                    "outcome": "unknown",
                    "timestamp": "unknown",
                }
            )
    return records


def _extract_record(source_kind: str, raw: dict[str, Any]) -> dict[str, str]:
    platform = _normalize_platform(raw.get("platform")) or "unknown"
    account = _clean_str(raw.get("account")) or "unknown"
    entry_id = _clean_str(raw.get("entry_id"))
    attempt_id = _clean_str(raw.get("attempt_id"))
    content_id = _clean_str(raw.get("content_id"))
    if not content_id:
        content_id = attempt_id[:16] if attempt_id else (entry_id or "unknown")
    return {
        "source_kind": source_kind,
        "entry_id": entry_id,
        "attempt_id": attempt_id,
        "platform": platform,
        "account": account,
        "content_id": content_id,
        "content_version": _clean_str(raw.get("content_version")),
        "local_state": _clean_str(raw.get("local_state")),
        "remote_state": _clean_str(raw.get("remote_state")),
        "outcome": _clean_str(raw.get("outcome")),
        "timestamp": _clean_str(raw.get("timestamp")),
        "post_url": _clean_str(raw.get("post_url")),
        "cache_origin": _clean_str(raw.get("cache_origin")),
        "cached_at": _clean_str(raw.get("cached_at")),
    }


def _first_field(
    by_kind: dict[str, list[dict[str, str]]],
    precedence: tuple[str, ...],
    field: str,
) -> str:
    for kind in precedence:
        for item in by_kind.get(kind, ()):
            value = item.get(field, "")
            if value:
                return value
    return ""


def _add_conflict(conflicts: list[str], code: str) -> None:
    if code not in conflicts:
        conflicts.append(code)


def _derive_next_action(
    conflicts: list[str],
    remote_state: str,
    data_source: str,
) -> str:
    if "READBACK_RECONCILE_REQUIRED" in conflicts:
        return (
            "Reconcile unknown draft attempt against platform draft box manually; "
            "do not auto-retry."
        )
    if "URL_CONFLICT_CROSS_TARGET" in conflicts:
        return "Resolve cross-target URL conflict manually before any retry or delivery."
    if "URL_CONFLICT_SAME_TARGET" in conflicts:
        return "Resolve conflicting post URLs for the same target manually."
    if "STATE_CONFLICT_BACKFILL_READBACK" in conflicts:
        return "Reconcile disagreeing backfill and readback remote states manually."
    if "VERSION_MISMATCH" in conflicts:
        return (
            "Verify local content version against remote draft version before "
            "updating or retrying."
        )
    if "CACHE_ORIGIN_UNKNOWN" in conflicts:
        return "Verify cache origin and cached timestamp or perform a fresh readback."
    if "MISSING_RECEIPT" in conflicts:
        return "Obtain a platform readback or manual backfill receipt; do not auto-retry."
    if remote_state in {"unknown", "reconciliation_required"}:
        return "Verify remote draft state manually; do not auto-retry."
    if data_source == "cache":
        return "Cached snapshot only; refresh with readback or manual confirmation if stale."
    return "No conflict detected; keep read-only record for operator review."


def build_dual_draft_view(
    *,
    local_drafts: Iterable[dict[str, Any]] | None = None,
    attempt_records: Iterable[dict[str, Any]] | None = None,
    readbacks: Iterable[dict[str, Any]] | None = None,
    backfills: Iterable[dict[str, Any]] | None = None,
    cache_entries: Iterable[dict[str, Any]] | None = None,
    account: str | None = None,
    as_of: str | None = None,
    state_root: Path | str | None = None,
) -> dict[str, Any]:
    """Build a normalized, read-only local & dual-draft-box view.

    ``backfills`` accepts RAW ``contentops.publish-backfill/v1`` receipts, which
    are validated (fail closed) through :func:`from_publication_receipt`.
    Records already converted by :func:`from_publication_receipt` are
    display-only: fed back here they carry no receipt schema and yield
    ``manual_backfill``, never ``platform_readback``. Any backfill record
    without that schema is ``manual_backfill`` regardless of self-declared
    ``data_source`` fields.

    All conflict checks (including cross-account URL conflicts) are evaluated
    across every supplied record before the optional ``account`` filter is
    applied. Filtered views contain no fields, identifiers, titles, notes, or
    counts from other accounts.
    """
    account_filter: str | None = None
    if account is not None:
        if not isinstance(account, str) or not account.strip():
            raise ValueError(
                "INVALID_ACCOUNT_FILTER: account must be a non-empty string"
            )
        account_filter = account.strip()

    source_batches: list[tuple[str, Iterable[dict[str, Any]] | None]] = [
        ("local_draft", local_drafts),
        ("attempt", attempt_records),
        ("attempt", _scan_state_root(state_root)),
        ("readback", readbacks),
        ("backfill", backfills),
        ("cache", cache_entries),
    ]

    grouped: dict[tuple[str, str, str], dict[str, list[dict[str, str]]]] = {}
    for source_kind, batch in source_batches:
        if not batch:
            continue
        for raw in batch:
            if not isinstance(raw, dict):
                continue
            trusted_data_source = ""
            if source_kind == "backfill" and raw.get("schema") == backfill_contract.SCHEMA:
                converted = from_publication_receipt(raw)
                trusted_data_source = converted["data_source"]
                raw = converted
            item = _extract_record(source_kind, raw)
            item["declared_data_source"] = trusted_data_source
            key = (item["platform"], item["account"], item["content_id"])
            grouped.setdefault(key, {}).setdefault(source_kind, []).append(item)

    rows: list[dict[str, Any]] = []
    urls_by_key: dict[tuple[str, str, str], set[str]] = {}
    targets_by_platform_url: dict[tuple[str, str], set[tuple[str, str]]] = {}

    for key, by_kind in grouped.items():
        platform, acct, content_id = key
        kinds_present = set(by_kind.keys())

        entry_id = _first_field(by_kind, _ENTRY_ID_PRECEDENCE, "entry_id")
        if not entry_id:
            entry_id = f"{platform}:{acct}:{content_id}"

        if "backfill" in kinds_present:
            backfill_items = by_kind.get("backfill", [])
            if backfill_items and all(
                item.get("declared_data_source") == "platform_readback"
                for item in backfill_items
            ):
                data_source = "platform_readback"
            else:
                data_source = "manual_backfill"
        elif "readback" in kinds_present:
            data_source = "platform_readback"
        elif "cache" in kinds_present:
            data_source = "cache"
        else:
            data_source = "unknown"

        conflicts: list[str] = []

        cache_origin = ""
        cached_at = ""
        if data_source == "cache":
            cache_items = by_kind.get("cache", [])
            cache_origin = next(
                (i["cache_origin"] for i in cache_items if i["cache_origin"]),
                "",
            )
            cached_at = next(
                (i["cached_at"] for i in cache_items if i["cached_at"]),
                "",
            )
            if not cache_origin or not cached_at:
                _add_conflict(conflicts, "CACHE_ORIGIN_UNKNOWN")

        has_unknown_attempt = any(
            item["outcome"].lower() == "unknown"
            for item in by_kind.get("attempt", ())
        )
        has_receipt = bool(kinds_present & {"backfill", "readback", "cache"})

        local_state = _first_field(
            by_kind,
            ("local_draft", "attempt", "readback", "backfill", "cache"),
            "local_state",
        ) or "unknown"

        if has_unknown_attempt:
            remote_state = "reconciliation_required"
            _add_conflict(conflicts, "READBACK_RECONCILE_REQUIRED")
        elif not has_receipt:
            remote_state = "unknown"
            _add_conflict(conflicts, "MISSING_RECEIPT")
        else:
            remote_state = (
                _first_field(by_kind, _REMOTE_STATE_PRECEDENCE, "remote_state")
                or "unknown"
            )

        backfill_states = {
            item["remote_state"].lower()
            for item in by_kind.get("backfill", ())
            if item["remote_state"]
        }
        readback_states = {
            item["remote_state"].lower()
            for item in by_kind.get("readback", ())
            if item["remote_state"]
        }
        if (
            backfill_states
            and readback_states
            and len(backfill_states | readback_states) > 1
        ):
            _add_conflict(conflicts, "STATE_CONFLICT_BACKFILL_READBACK")

        distinct_versions = {
            item["content_version"]
            for items in by_kind.values()
            for item in items
            if item["content_version"] and item["content_version"].lower() != "unknown"
        }
        if len(distinct_versions) > 1:
            _add_conflict(conflicts, "VERSION_MISMATCH")

        content_version = (
            _first_field(by_kind, _VERSION_PRECEDENCE, "content_version") or "unknown"
        )

        post_url = _first_field(by_kind, _POST_URL_PRECEDENCE, "post_url")
        all_norm_urls = {
            norm
            for items in by_kind.values()
            for item in items
            if item["post_url"] and (norm := _normalize_url(item["post_url"]))
        }
        if len(all_norm_urls) > 1:
            _add_conflict(conflicts, "URL_CONFLICT_SAME_TARGET")
        urls_by_key[key] = all_norm_urls
        for norm_url in all_norm_urls:
            targets_by_platform_url.setdefault((platform, norm_url), set()).add(
                (acct, content_id)
            )

        timestamps = [
            item["timestamp"]
            for items in by_kind.values()
            for item in items
            if item["timestamp"] and item["timestamp"].lower() != "unknown"
        ]
        timestamp = _select_latest_timestamp(timestamps)

        evidence_sources: list[str] = []
        for kind in _ENTRY_ID_PRECEDENCE:
            for item in by_kind.get(kind, ()):
                label = f"{kind}:{item['entry_id']}" if item["entry_id"] else kind
                if label not in evidence_sources:
                    evidence_sources.append(label)

        row: dict[str, Any] = {
            "entry_id": entry_id,
            "platform": platform,
            "account": acct,
            "content_id": content_id,
            "content_version": content_version,
            "local_state": local_state,
            "remote_state": remote_state,
            "data_source": data_source,
            "timestamp": timestamp,
            "post_url": post_url,
            "conflicts": conflicts,
            "auto_retry_allowed": False,
            "next_action": "",
            "evidence_sources": evidence_sources,
        }
        if data_source == "cache":
            row["cache_origin"] = cache_origin
            row["cached_at"] = cached_at
        rows.append(row)

    # Cross-target URL conflict detection runs BEFORE any account filter,
    # without recording any other target's identifiers or private fields.
    for row in rows:
        key = (row["platform"], row["account"], row["content_id"])
        for url in urls_by_key.get(key, ()):
            if len(targets_by_platform_url.get((row["platform"], url), ())) > 1:
                _add_conflict(row["conflicts"], "URL_CONFLICT_CROSS_TARGET")
                break
        row["auto_retry_allowed"] = False
        row["next_action"] = _derive_next_action(
            row["conflicts"], row["remote_state"], row["data_source"]
        )

    if account_filter is not None:
        rows = [row for row in rows if row["account"] == account_filter]

    rows.sort(
        key=lambda r: (r["platform"], r["account"], r["content_id"], r["entry_id"])
    )

    summary = {
        "total": len(rows),
        "conflicts": sum(1 for r in rows if r["conflicts"]),
        "unknown_receipt": sum(
            1
            for r in rows
            if "MISSING_RECEIPT" in r["conflicts"] or r["remote_state"] == "unknown"
        ),
        "reconciliation_required": sum(
            1 for r in rows if r["remote_state"] == "reconciliation_required"
        ),
        "by_data_source": {
            src: sum(1 for r in rows if r["data_source"] == src)
            for src in ALLOWED_DATA_SOURCES
        },
    }

    return {
        "schema": SCHEMA,
        "read_only": True,
        "network_called": False,
        "auto_retry_allowed": False,
        "as_of": _clean_str(as_of) or "unknown",
        "summary": summary,
        "rows": rows,
    }


def format_view(view: dict[str, Any]) -> str:
    """Render a dual-draft-box view as a plain-text, human-readable table."""
    summary = view.get("summary", {})
    by_src = summary.get("by_data_source", {})
    lines = [
        (
            f"schema={view.get('schema', SCHEMA)} "
            f"as_of={view.get('as_of', 'unknown')} "
            f"read_only={view.get('read_only', True)} "
            f"network_called={view.get('network_called', False)} "
            f"auto_retry_allowed={view.get('auto_retry_allowed', False)}"
        ),
        (
            f"summary: total={summary.get('total', 0)} "
            f"conflicts={summary.get('conflicts', 0)} "
            f"unknown_receipt={summary.get('unknown_receipt', 0)} "
            f"reconciliation_required={summary.get('reconciliation_required', 0)} "
            f"by_data_source="
            + ",".join(f"{src}:{by_src.get(src, 0)}" for src in ALLOWED_DATA_SOURCES)
        ),
    ]

    headers = (
        "entry_id",
        "platform",
        "account",
        "content_version",
        "data_source",
        "local_state",
        "remote_state",
        "timestamp",
        "conflicts",
        "next_action",
    )
    rows = view.get("rows", [])
    table_rows = [
        (
            _sanitize_cell(r.get("entry_id", "")),
            _sanitize_cell(r.get("platform", "")),
            _sanitize_cell(r.get("account", "")),
            _sanitize_cell(r.get("content_version", "")),
            _sanitize_cell(r.get("data_source", "")),
            _sanitize_cell(r.get("local_state", "")),
            _sanitize_cell(r.get("remote_state", "")),
            _sanitize_cell(r.get("timestamp", "")),
            _sanitize_cell(",".join(r.get("conflicts", [])) or "-"),
            _sanitize_cell(r.get("next_action", "")),
        )
        for r in rows
    ]

    widths = [len(h) for h in headers]
    for trow in table_rows:
        for idx, cell in enumerate(trow):
            if len(cell) > widths[idx]:
                widths[idx] = len(cell)

    def _fmt(cells: tuple[str, ...]) -> str:
        return " | ".join(cell.ljust(widths[i]) for i, cell in enumerate(cells))

    lines.append(_fmt(headers))
    lines.append("-+-".join("-" * w for w in widths))
    if not table_rows:
        lines.append("(no rows)")
    else:
        for trow in table_rows:
            lines.append(_fmt(trow))
    return "\n".join(lines)
