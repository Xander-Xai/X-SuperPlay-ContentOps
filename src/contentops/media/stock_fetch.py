"""Thin orchestration around :mod:`contentops.media.stock_media`.

This module does not reimplement provider parsing, ranking, caching, URL
validation, download safety or manifest registration; it only supplies the
operator-facing gate and wires the pieces together:

* search requires an explicit ``--authorize --granted-by`` record, which is
  turned into a bounded :class:`StockAuthorization` (scope ``search_only``);
* download requires the same explicit record with scope
  ``search_and_download`` and a bounded ``max_downloads`` of one;
* API keys come from the supplied environment mapping only (the CLI passes
  ``os.environ``); values are never echoed or written to disk;
* the real HTTP transport / DNS resolver are supplied only after that gate
  accepts a valid authorization record.  Tests inject an offline transport,
  resolver and environment mapping instead.
"""

from __future__ import annotations

import json
import os
import socket
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

from contentops.media import stock_media as sm

SCHEMA = "contentops.stock-fetch/v1"

STATE_BLOCKED = "BLOCKED"
STATE_NEEDS_CREDENTIALS = "NEEDS_CREDENTIALS"
STATE_INVALID_ARGUMENT = "INVALID_ARGUMENT"
STATE_INVALID_SHORTLIST = "INVALID_SHORTLIST"
STATE_CANDIDATE_NOT_FOUND = "CANDIDATE_NOT_FOUND"
STATE_PROVIDER_ERROR = sm.STATE_PROVIDER_ERROR

MAX_DOWNLOADS_PER_COMMAND = 1

PROVIDER_KEYS = {
    ("image", "pexels"): "pexels_photos",
    ("video", "pexels"): "pexels_videos",
    ("image", "pixabay"): "pixabay_photos",
    ("video", "pixabay"): "pixabay_videos",
}
SEARCH_SUCCESS_STATES = frozenset({sm.STATE_READY})
DOWNLOAD_SUCCESS_STATES = frozenset({
    "RIGHTS_REVIEW_REQUIRED", "REGISTERED_SOURCE_RECHECK_PLACEMENT",
})
ORIENTATIONS = frozenset({"portrait", "landscape", "square", "any"})


def resolve_provider_key(kind: str, provider: str) -> str:
    """Map CLI ``--kind``/``--provider`` to a stock_media provider key."""
    key = PROVIDER_KEYS.get((str(kind).strip().lower(), str(provider).strip().lower()))
    if key is None:
        raise ValueError("kind must be image|video and provider must be pexels|pixabay")
    return key


def real_transport(request: urllib.request.Request,
                   timeout: float = sm.REQUEST_TIMEOUT_S
                   ) -> Tuple[int, Mapping[str, str], bytes]:
    """HTTP transport injected only after an explicit authorization is valid.

    Error messages deliberately contain neither the request URL nor headers:
    Pixabay carries its API key in the query string.
    """
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = int(getattr(response, "status", 200))
            headers = {str(key): str(value) for key, value in response.headers.items()}
            body = response.read(sm.MAX_DOWNLOAD_BYTES + 1)
        return status, headers, body
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read(sm.MAX_DOWNLOAD_BYTES + 1)
        except Exception:
            body = b""
        headers = {str(key): str(value)
                   for key, value in (exc.headers.items() if exc.headers else ())}
        return int(exc.code), headers, body
    except Exception as exc:
        raise sm.StockMediaError("STOCK_TRANSPORT_FAILED: " + type(exc).__name__) from None


def real_resolver(host: str, port: int, **kwargs: Any):
    """Explicit DNS resolver for authorized downloads.

    ``stock_media.validate_download_url`` refuses ``resolver is
    socket.getaddrinfo`` by identity; it expects an explicitly injected
    resolver and still rejects any non-public address it returns.
    """
    return socket.getaddrinfo(host, port, **kwargs)


def build_authorization(granted_by: Optional[str], *, scope: str,
                        max_downloads: int = 0,
                        granted_at: Optional[str] = None
                        ) -> Optional[sm.StockAuthorization]:
    """Build a bounded authorization record or return ``None``."""
    name = (granted_by or "").strip()
    if not name:
        return None
    stamp = granted_at or datetime.now(timezone.utc).isoformat()
    bounded = max(0, min(int(max_downloads), MAX_DOWNLOADS_PER_COMMAND))
    authorization = sm.StockAuthorization(
        granted_by=name, granted_at=stamp, scope=scope, max_downloads=bounded,
    )
    return authorization if authorization.valid() else None


def _auth_summary(authorization: sm.StockAuthorization) -> Dict[str, Any]:
    return {
        "granted_by": authorization.granted_by,
        "granted_at": authorization.granted_at,
        "scope": authorization.scope,
        "max_downloads": authorization.max_downloads,
    }


def _write_out(out_path: Path, payload: Dict[str, Any]) -> None:
    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        temporary = out_path.with_name(out_path.name + ".tmp")
        temporary.write_text(text, encoding="utf-8")
        os.replace(temporary, out_path)
    except OSError as exc:
        payload["out_write_error"] = type(exc).__name__


def _shortlist_row(candidate: sm.Candidate, preview: Mapping[str, Any],
                   search_query: str) -> Dict[str, Any]:
    author = str(preview.get("author") or candidate.author)
    license_id = str(preview.get("license") or candidate.license_id)
    preview_url = preview.get("preview_url")
    source_url = preview.get("source_url")
    return {
        "provider": candidate.provider,
        "provider_id": candidate.provider_id,
        "kind": candidate.kind,
        "source_url": source_url,
        "source_page": source_url,
        "download_url": candidate.download_url,
        "author": author,
        "creator": author,
        "license": license_id,
        "license_id": license_id,
        "width": preview.get("width", candidate.width),
        "height": preview.get("height", candidate.height),
        "duration_s": preview.get("duration_s", round(candidate.duration_s, 3)),
        "description": str(preview.get("description") or candidate.description),
        "preview_url": preview_url,
        "thumbnail_url": preview_url,
        "search_query": search_query,
        "accepted": bool(preview.get("accepted")),
        "score": preview.get("score", round(candidate.score, 3)),
        "reasons": list(preview.get("reasons") or candidate.reasons),
        "evidence_capable": False,
        "visual_role_allowlist": list(sm.BROLL_ROLES),
    }


def search_candidates(*, query: str, kind: str, provider: str, limit: int,
                      out_path: Path | str, authorize: bool = False,
                      granted_by: Optional[str] = None,
                      orientation: str = "portrait", allow_network: bool = False,
                      env: Optional[Mapping[str, str]] = None,
                      transport: Optional[sm.Transport] = None,
                      cache_root: Optional[Path] = None,
                      clock: Optional[Callable[[], datetime]] = None,
                      granted_at: Optional[str] = None) -> Dict[str, Any]:
    """Search one provider and write the candidate shortlist JSON.

    Never downloads.  Without a valid explicit authorization, or without the
    provider's API key in ``env``, the returned payload is a structured
    BLOCKED / NEEDS_CREDENTIALS document and no transport is constructed.
    """
    out = Path(out_path)
    provider_name = str(provider).strip().lower()
    media_kind = str(kind).strip().lower()
    keyword = str(query).strip()
    payload: Dict[str, Any] = {
        "schema": SCHEMA,
        "operation": "search",
        "state": STATE_BLOCKED,
        "reason": "",
        "executed": False,
        "network_performed": False,
        "allow_network": bool(allow_network),
        "provider": provider_name,
        "media_kind": media_kind,
        "search_query": keyword,
        "limit": limit,
        "orientation": orientation,
        "candidates": [],
        "rejected": [],
        "errors": [],
        "requests": 0,
        "cache_hits": 0,
    }
    try:
        provider_key = resolve_provider_key(media_kind, provider_name)
    except ValueError as exc:
        payload.update(state=STATE_INVALID_ARGUMENT, reason=str(exc))
        _write_out(out, payload)
        return payload
    payload["provider_key"] = provider_key

    if not keyword:
        payload.update(state=STATE_INVALID_ARGUMENT,
                       reason="a non-empty --query is required")
        _write_out(out, payload)
        return payload
    if not isinstance(limit, int) or limit < 1 or limit > sm.MAX_CANDIDATES_PER_SEARCH:
        payload.update(
            state=STATE_INVALID_ARGUMENT,
            reason=f"--limit must be an integer between 1 and {sm.MAX_CANDIDATES_PER_SEARCH}",
        )
        _write_out(out, payload)
        return payload
    if orientation not in ORIENTATIONS:
        payload.update(state=STATE_INVALID_ARGUMENT,
                       reason="--orientation must be portrait|landscape|square|any")
        _write_out(out, payload)
        return payload

    if not authorize:
        payload["reason"] = ("explicit --authorize --granted-by is required; "
                             "no network request was made")
        _write_out(out, payload)
        return payload
    authorization = build_authorization(
        granted_by, scope="search_only", max_downloads=0, granted_at=granted_at,
    )
    if authorization is None:
        payload["reason"] = ("authorization invalid: --granted-by must name the grantor; "
                             "no network request was made")
        _write_out(out, payload)
        return payload
    payload["authorization"] = _auth_summary(authorization)

    effective_env = dict(env or {})
    spec = sm.PROVIDERS[provider_key]
    key_env = spec["env"]
    if not str(effective_env.get(key_env) or "").strip():
        payload.update(
            state=STATE_NEEDS_CREDENTIALS,
            reason=f"missing provider credential: set {key_env} in the environment",
            missing_env=[key_env],
        )
        _write_out(out, payload)
        return payload

    stock_query = sm.StockQuery(
        keyword=keyword, kind=media_kind, orientation=orientation,
        per_page=min(limit, sm.MAX_PER_PAGE), providers=(provider_key,),
    )
    payload["query"] = stock_query.as_dict()
    payload["executed"] = True

    use_transport = transport if transport is not None else real_transport
    use_cache = Path(cache_root) if cache_root is not None else sm.cache_dir()
    try:
        result = sm.search(
            stock_query, authorization=authorization, cache_root=use_cache,
            transport=use_transport, env=effective_env, clock=clock,
        )
    except sm.StockMediaError as exc:
        payload.update(state=STATE_PROVIDER_ERROR,
                       reason="search failed: " + str(exc).split(":")[0])
        _write_out(out, payload)
        return payload
    except Exception as exc:
        payload.update(state=STATE_PROVIDER_ERROR,
                       reason="search failed: " + type(exc).__name__)
        _write_out(out, payload)
        return payload

    payload["requests"] = result.requests
    payload["cache_hits"] = result.cache_hits
    payload["errors"] = result.errors
    payload["retry_after_s"] = result.retry_after_s
    payload["network_performed"] = result.requests > 0

    state = result.state
    if state == sm.STATE_NO_CREDENTIALS:
        state = STATE_NEEDS_CREDENTIALS
    payload["state"] = state
    if state == STATE_NEEDS_CREDENTIALS:
        payload["reason"] = "no provider credentials configured"
        payload["missing_env"] = [key_env]
    elif state != sm.STATE_READY:
        reasons = [str(error.get("reason")) for error in result.errors
                   if isinstance(error, Mapping) and error.get("reason")]
        payload["reason"] = "; ".join(reasons) or f"search ended in state {state}"
    else:
        payload["reason"] = ""

    previews = sm.preview_candidates(result)
    accepted: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    for candidate, preview in zip(result.candidates, previews):
        row = _shortlist_row(candidate, preview, keyword)
        if row["accepted"]:
            accepted.append(row)
        else:
            rejected.append(row)
    payload["candidates"] = accepted[:limit]
    payload["rejected"] = rejected
    payload["candidate_count"] = len(payload["candidates"])
    _write_out(out, payload)
    return payload


def _candidate_from_row(row: Mapping[str, Any]) -> sm.Candidate:
    return sm.Candidate(
        provider=str(row.get("provider") or ""),
        kind=str(row.get("kind") or ""),
        provider_id=str(row.get("provider_id") or ""),
        download_url=str(row.get("download_url") or ""),
        page_url=str(row.get("source_url") or row.get("source_page") or ""),
        author=str(row.get("author") or row.get("creator") or ""),
        license_id=str(row.get("license_id") or row.get("license") or ""),
        width=int(row.get("width") or 0),
        height=int(row.get("height") or 0),
        duration_s=float(row.get("duration_s") or 0.0),
        description=str(row.get("description") or ""),
        preview_url=str(row.get("preview_url") or row.get("thumbnail_url") or ""),
    )


def _query_from_shortlist(doc: Mapping[str, Any],
                          row: Mapping[str, Any]) -> sm.StockQuery:
    raw = doc.get("query") if isinstance(doc.get("query"), Mapping) else {}
    keyword = str(raw.get("keyword") or row.get("search_query") or "").strip()
    kind = str(raw.get("kind") or row.get("kind") or "").strip()
    if not keyword:
        raise ValueError("shortlist is missing search_query")
    providers = raw.get("providers") or ()
    if not isinstance(providers, (list, tuple)):
        raise ValueError("shortlist query providers are invalid")
    return sm.StockQuery(
        keyword=keyword,
        kind=kind,
        orientation=str(raw.get("orientation") or "portrait"),
        min_duration_s=float(raw.get("min_duration_s", 0.0)),
        max_duration_s=float(raw.get("max_duration_s", sm.MAX_VIDEO_DURATION_S)),
        min_width=int(raw.get("min_width", 720)),
        min_height=int(raw.get("min_height", 1280)),
        page=int(raw.get("page", 1)),
        per_page=int(raw.get("per_page", 10)),
        providers=tuple(str(item) for item in providers),
    )


def _find_candidate(rows: Any, candidate_id: str) -> Optional[Mapping[str, Any]]:
    wanted = str(candidate_id).strip()
    if not wanted or not isinstance(rows, list):
        return None
    matches: List[Mapping[str, Any]] = []
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        provider_id = str(row.get("provider_id") or "")
        provider = str(row.get("provider") or "")
        if provider_id and wanted in {provider_id, f"{provider}:{provider_id}"}:
            matches.append(row)
    if not matches:
        return None
    for row in matches:
        if row.get("accepted") is True:
            return row
    return matches[0]


def download_candidate(*, candidates_path: Path | str, candidate_id: str,
                       project_dir: Path | str, authorize: bool = False,
                       granted_by: Optional[str] = None,
                       allow_network: bool = False,
                       env: Optional[Mapping[str, str]] = None,
                       transport: Optional[sm.Transport] = None,
                       resolver: Optional[Callable[..., Any]] = None,
                       downloaded_at: Optional[str] = None,
                       granted_at: Optional[str] = None) -> Dict[str, Any]:
    """Download one accepted shortlist candidate and register it.

    Registration goes through ``stock_media.register`` (which holds the
    project lock and calls ``register_unlocked``), so the resulting asset is
    always an illustrative STOCK_PROVIDER row with ``evidence_capable=false``
    and a pending human rights review.  Existing assets are never overwritten.
    """
    payload: Dict[str, Any] = {
        "schema": SCHEMA,
        "operation": "download",
        "state": STATE_BLOCKED,
        "reason": "",
        "executed": False,
        "network_performed": False,
        "allow_network": bool(allow_network),
        "candidate_id": str(candidate_id),
        "evidence_capable": False,
        "distribution_authorized": False,
        "publish_authorized": False,
        "visual_role_allowlist": list(sm.BROLL_ROLES),
    }
    if not authorize:
        payload["reason"] = ("explicit --authorize --granted-by is required; "
                             "no network request was made")
        return payload
    authorization = build_authorization(
        granted_by, scope="search_and_download",
        max_downloads=MAX_DOWNLOADS_PER_COMMAND, granted_at=granted_at,
    )
    if authorization is None or not authorization.allows_download():
        payload["reason"] = ("authorization invalid: --granted-by must name the grantor; "
                             "scope search_and_download needs a bounded positive grant")
        return payload
    payload["authorization"] = _auth_summary(authorization)

    try:
        doc = json.loads(Path(candidates_path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        payload.update(state=STATE_INVALID_SHORTLIST,
                       reason="candidates file unreadable: " + type(exc).__name__)
        return payload
    if (not isinstance(doc, Mapping) or doc.get("schema") != SCHEMA
            or not isinstance(doc.get("candidates"), list)):
        payload.update(state=STATE_INVALID_SHORTLIST,
                       reason="candidates file is not a stock-fetch shortlist")
        return payload

    row = _find_candidate(doc.get("candidates"), str(candidate_id))
    if row is None:
        payload.update(state=STATE_CANDIDATE_NOT_FOUND,
                       reason="candidate id not found in shortlist")
        return payload
    if row.get("accepted") is not True:
        payload.update(state=STATE_BLOCKED,
                       reason="candidate is not accepted in the shortlist")
        return payload
    try:
        query = _query_from_shortlist(doc, row)
        candidate = _candidate_from_row(row)
        ranked = sm.rank_candidates([candidate], query)
    except (ValueError, TypeError, KeyError) as exc:
        payload.update(state=STATE_INVALID_SHORTLIST,
                       reason="candidate or shortlist invalid: " + type(exc).__name__)
        return payload
    if not ranked or not ranked[0].accepted:
        reasons = "; ".join(ranked[0].reasons) if ranked else "no ranked candidate"
        payload.update(state=STATE_BLOCKED,
                       reason="candidate failed stock ranking: " + reasons)
        return payload
    candidate = ranked[0]

    effective_env = dict(env or {})
    spec = sm.PROVIDERS.get(candidate.provider)
    if spec is None:
        payload.update(state=STATE_INVALID_SHORTLIST,
                       reason="candidate provider is unknown")
        return payload
    key_env = spec["env"]
    if not str(effective_env.get(key_env) or "").strip():
        payload.update(
            state=STATE_NEEDS_CREDENTIALS,
            reason=f"missing provider credential: set {key_env} in the environment",
            missing_env=[key_env],
        )
        return payload

    project = Path(project_dir)
    use_transport = transport if transport is not None else real_transport
    use_resolver = resolver if resolver is not None else real_resolver
    payload["executed"] = True
    payload["provider_key"] = candidate.provider
    payload["candidate"] = {
        "provider": candidate.provider,
        "provider_id": candidate.provider_id,
        "kind": candidate.kind,
        "author": candidate.author,
        "license_id": candidate.license_id,
        "source_url": candidate.page_url,
    }
    try:
        downloaded = sm.download(
            candidate, authorization=authorization, project_dir=project,
            transport=use_transport, resolver=use_resolver,
        )
    except sm.StockMediaError as exc:
        payload.update(state=STATE_PROVIDER_ERROR,
                       reason="download failed: " + str(exc).split(":")[0])
        return payload
    except Exception as exc:
        payload.update(state=STATE_PROVIDER_ERROR,
                       reason="download failed: " + type(exc).__name__)
        return payload

    payload["download"] = downloaded
    if downloaded.get("state") not in {"DOWNLOADED", "REUSED"}:
        payload.update(
            state=str(downloaded.get("state") or STATE_BLOCKED),
            reason=str(downloaded.get("reason") or "download did not complete"),
        )
        return payload
    payload["network_performed"] = True

    try:
        registered = sm.register(downloaded, project_dir=project,
                                 downloaded_at=downloaded_at)
    except Exception as exc:
        registered = {"state": "REGISTRATION_REFUSED", "reason": type(exc).__name__}
    payload["state"] = str(registered.get("state") or "REGISTRATION_REFUSED")
    payload["reason"] = str(registered.get("reason") or "")
    for key in ("asset_id", "sha256", "provenance", "rights_review",
                "human_rights_review", "reused"):
        if key in registered:
            payload[key] = registered[key]
    payload["evidence_capable"] = False
    payload["distribution_authorized"] = False
    payload["publish_authorized"] = False
    payload["visual_role_allowlist"] = list(sm.BROLL_ROLES)
    return payload
