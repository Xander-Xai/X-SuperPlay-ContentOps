"""External B-roll discovery for the production chain, deliberately narrow in scope.

This module adds the missing ``search -> rank -> preview -> authorize ->
download -> register -> reuse`` layer for Pexels and Pixabay. It is NOT a new
asset registry: registered rows go into the existing ``sources/assets.json``
manifest and are checked by the existing :mod:`contentops.media.rights_gate`.

Hard boundaries:

* Stock material is illustrative B-roll only. It can never become factual
  evidence, and its allowed visual roles are ``context`` / ``transition``.
* No network request happens without an explicit, per-call
  :class:`StockAuthorization`. Missing credentials are a normal, non-fatal
  state so the local-only pipeline still completes.
* Downloaded bytes are never marked rights-reviewed. The rights review record
  is emitted with an empty reviewer and ``PENDING_HUMAN_REVIEW``; the real
  Rights Gate then refuses it. That refusal is the correct outcome, not a
  failure to be worked around.
* Every provider interaction goes through an injectable transport, so parsing,
  ranking, caching, 429 handling and refusal paths are fully testable offline.

Inspired by MoneyPrinterTurbo's search/cache shape; no MoviePy chain, no
systematic scraping, no unbounded downloads.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import math
import tempfile
import os
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from contentops.media.rights_gate import (
    RightsError,
    license_policy,
    validate_declared_asset,
)

SCHEMA = "contentops.stock-media/v1"
RIGHTS_REVIEW_SCHEMA = "contentops.media-rights-review/v1"
MANIFEST_SCHEMA = "contentops.m5-assets/v1"

CACHE_TTL_S = 24 * 60 * 60
MAX_CANDIDATES_PER_SEARCH = 30
MAX_PER_PAGE = 15
MAX_DOWNLOAD_BYTES = 50 * 1024 * 1024
MAX_VIDEO_DURATION_S = 60.0
REQUEST_TIMEOUT_S = 20.0

STATE_READY = "READY"


def cache_dir() -> Path:
    """Where the stock-media cache lives.

    It follows the scratch root, which moves out of the checkout when an
    output root is configured. Resolved per call rather than at import time,
    because the operator's ``.env`` is loaded by the entry point, not by the
    package.
    """
    from contentops.paths import tmp_root

    return tmp_root() / "stock-media-cache"
STATE_NEEDS_ASSET = "NEEDS_ASSET"
STATE_NO_CREDENTIALS = "NO_CREDENTIALS"
STATE_NOT_AUTHORIZED = "NETWORK_NOT_AUTHORIZED"
STATE_RATE_LIMITED = "RATE_LIMITED"
STATE_PROVIDER_ERROR = "PROVIDER_ERROR"

BROLL_ROLES = ("context", "transition")
IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp")
VIDEO_SUFFIXES = (".mp4", ".mov", ".webm")

PROVIDERS: Dict[str, Dict[str, str]] = {
    "pexels_photos": {
        "url": "https://api.pexels.com/v1/search",
        "env": "PEXELS_API_KEY",
        "license": "Pexels-License",
        "kind": "image",
        "auth": "header",
    },
    "pexels_videos": {
        "url": "https://api.pexels.com/v1/videos/search",
        "env": "PEXELS_API_KEY",
        "license": "Pexels-License",
        "kind": "video",
        "auth": "header",
    },
    "pixabay_photos": {
        "url": "https://pixabay.com/api/",
        "env": "PIXABAY_API_KEY",
        "license": "Pixabay-Content-License",
        "kind": "image",
        "auth": "query",
    },
    "pixabay_videos": {
        "url": "https://pixabay.com/api/videos/",
        "env": "PIXABAY_API_KEY",
        "license": "Pixabay-Content-License",
        "kind": "video",
        "auth": "query",
    },
}

API_HOSTS = ("api.pexels.com", "pixabay.com")
DOWNLOAD_HOSTS = (
    "images.pexels.com", "videos.pexels.com", "www.pexels.com",
    "cdn.pixabay.com", "pixabay.com",
)

# Magic bytes for the formats we accept. A renamed .exe must not be importable.
_MAGIC = {
    "image": (b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n", b"RIFF"),
    "video": (b"\x00\x00\x00\x18ftyp", b"\x00\x00\x00\x20ftyp", b"\x00\x00\x00\x1cftyp"),
}


class StockMediaError(ValueError):
    """A stock-media request cannot be satisfied safely."""


@dataclass(frozen=True)
class StockQuery:
    keyword: str
    kind: str = "image"                 # "image" | "video"
    orientation: str = "portrait"      # "portrait" | "landscape" | "square" | "any"
    min_duration_s: float = 0.0
    max_duration_s: float = MAX_VIDEO_DURATION_S
    min_width: int = 720
    min_height: int = 1280
    page: int = 1
    per_page: int = 10
    providers: Tuple[str, ...] = ()

    def cache_key(self) -> str:
        body = json.dumps(self.as_dict(), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(body.encode("utf-8")).hexdigest()[:24]

    def as_dict(self) -> Dict[str, Any]:
        return {
            "keyword": self.keyword.strip(), "kind": self.kind,
            "orientation": self.orientation,
            "min_duration_s": self.min_duration_s,
            "max_duration_s": self.max_duration_s,
            "min_width": self.min_width, "min_height": self.min_height,
            "page": self.page, "per_page": self.per_page,
            "providers": list(self.providers),
        }

    def active_providers(self) -> List[str]:
        if self.providers:
            unknown = [p for p in self.providers if p not in PROVIDERS]
            if unknown:
                raise StockMediaError(f"unknown stock providers: {unknown}")
            return [p for p in self.providers if PROVIDERS[p]["kind"] == self.kind]
        return [name for name, spec in PROVIDERS.items() if spec["kind"] == self.kind]


@dataclass(frozen=True)
class StockAuthorization:
    """A separate, explicit grant for a single network operation.

    ``search_only`` never permits a download. There is no ambient or implicit
    authorization: a caller must construct this with a real grantor identity.
    """

    granted_by: str
    granted_at: str
    scope: str = "search_only"          # "search_only" | "search_and_download"
    max_downloads: int = 1

    def valid(self) -> bool:
        try:
            stamp=datetime.fromisoformat(self.granted_at.replace("Z","+00:00"))
            if stamp.tzinfo is None:
                stamp=stamp.replace(tzinfo=timezone.utc)
            return (bool(self.granted_by.strip()) and stamp<=datetime.now(timezone.utc)
                    and self.scope in {"search_only","search_and_download"}
                    and type(self.max_downloads) is int and self.max_downloads>=0)
        except (ValueError,TypeError,AttributeError):
            return False

    def allows_download(self) -> bool:
        return self.valid() and self.scope == "search_and_download" and self.max_downloads > 0


@dataclass
class Candidate:
    provider: str
    kind: str
    provider_id: str
    download_url: str
    page_url: str
    author: str
    license_id: str
    width: int = 0
    height: int = 0
    duration_s: float = 0.0
    description: str = ""
    preview_url: str = ""
    accepted: bool = False
    score: float = 0.0
    reasons: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        row = {
            "provider": self.provider, "kind": self.kind,
            "provider_id": self.provider_id, "download_url": self.download_url,
            "page_url": self.page_url, "author": self.author,
            "license_id": self.license_id, "width": self.width,
            "height": self.height, "duration_s": round(self.duration_s, 3),
            "description": self.description, "preview_url": self.preview_url,
            "visual_role_allowlist": list(BROLL_ROLES),
            "evidence_capable": False,
        }
        return row


@dataclass
class SearchResult:
    state: str
    candidates: List[Candidate] = field(default_factory=list)
    requests: int = 0
    cache_hits: int = 0
    errors: List[Dict[str, Any]] = field(default_factory=list)
    retry_after_s: Optional[int] = None

    def as_dict(self) -> Dict[str, Any]:
        return {
            "schema": SCHEMA, "state": self.state,
            "candidates": [c.as_dict() | {"accepted": c.accepted,
                                          "score": round(c.score, 3),
                                          "reasons": c.reasons}
                           for c in self.candidates],
            "requests": self.requests, "cache_hits": self.cache_hits,
            "errors": self.errors, "retry_after_s": self.retry_after_s,
        }


# ---------------------------------------------------------------------------
# Response parsing (pure, offline-testable)
# ---------------------------------------------------------------------------

def _int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _float(value: Any) -> float:
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _licensed(provider: str) -> str:
    return PROVIDERS[provider]["license"]


def _bounded_image_dimension(item: Mapping[str,Any], axis: str, cap: int) -> int:
    w,h=_int(item.get("imageWidth")),_int(item.get("imageHeight"))
    if min(w,h)<=0:
        return 0
    dimension=w if axis=="width" else h
    return min(dimension,round(dimension*cap/max(w,h)))


def source_identity(provider: str, provider_id: str, source_url: str,
                    author: str, license_id: str, kind: str) -> dict:
    """Identify a clean public media page, not an arbitrary URL or API grant."""
    spec=PROVIDERS.get(provider)
    if (not spec or spec["kind"]!=kind or spec["license"]!=license_id
            or not isinstance(provider_id,str) or not re.fullmatch(r"[1-9][0-9]{0,19}",provider_id)
            or not isinstance(author,str) or not author.strip() or len(author)>200
            or any(ord(ch)<32 for ch in author)):
        raise StockMediaError("STOCK_SOURCE_IDENTITY_INVALID")
    try:
        url=urllib.parse.urlsplit(source_url)
        allowed={"pexels.com","www.pexels.com"} if provider.startswith("pexels") else {"pixabay.com","www.pixabay.com"}
        if (url.scheme!="https" or url.hostname not in allowed or url.username or url.password
                or url.port not in (None,443) or url.query or url.fragment
                or "\\" in source_url or "%" in url.path or
                not re.search(r"(?:/|-)"+re.escape(provider_id)+r"/?$",url.path)):
            raise ValueError("source page")
    except (ValueError,TypeError,AttributeError):
        raise StockMediaError("STOCK_SOURCE_PAGE_MISMATCH") from None
    # Official pages are localized, with photo/image or video path segments.
    kind_words={"image":{"photo","photos","images","illustrations","vectors"},
                "video":{"video","videos"}}
    if not kind_words[kind].intersection(url.path.strip("/").split("/")):
        raise StockMediaError("STOCK_SOURCE_PAGE_KIND_MISMATCH")
    return {"provider":provider,"provider_id":provider_id,"source_url":source_url,
            "author":author.strip(),"license_id":license_id,"kind":kind}


def parse_response(provider: str, payload: Mapping[str, Any]) -> List[Candidate]:
    """Turn one provider JSON response into normalised candidates.

    Malformed items are skipped with a reason rather than crashing the search;
    a provider changing its schema must not take the local pipeline down.
    """
    if provider not in PROVIDERS:
        raise StockMediaError(f"unknown stock provider {provider!r}; refusing to parse")
    out: List[Candidate] = []
    license_id = _licensed(provider)
    if provider == "pexels_photos":
        for item in payload.get("photos") or []:
            if not isinstance(item, Mapping):
                continue
            src = item.get("src") or {}
            url = src.get("original") or src.get("large") or ""
            if not url:
                continue
            out.append(Candidate(
                provider=provider, kind="image", provider_id=str(item.get("id") or ""),
                download_url=str(url), page_url=str(item.get("url") or ""),
                author=str(item.get("photographer") or ""), license_id=license_id,
                width=_int(item.get("width")), height=_int(item.get("height")),
                description=str(item.get("alt") or ""),
                preview_url=str(src.get("portrait") or src.get("medium") or ""),
            ))
    elif provider == "pexels_videos":
        for item in payload.get("videos") or []:
            if not isinstance(item, Mapping):
                continue
            files = [f for f in (item.get("video_files") or [])
                     if isinstance(f, Mapping) and str(f.get("file_type") or "").startswith("video/")]
            user = item.get("user") or {}
            for variant in files:
                if not variant.get("link"):
                    continue
                out.append(Candidate(
                    provider=provider, kind="video", provider_id=str(item.get("id") or ""),
                    download_url=str(variant["link"]), page_url=str(item.get("url") or ""),
                    author=str(user.get("name") or "") if isinstance(user, Mapping) else "",
                    license_id=license_id, width=_int(variant.get("width")),
                    height=_int(variant.get("height")), duration_s=_float(item.get("duration")),
                    description=str(item.get("title") or ""),
                    preview_url=str(item.get("image") or ""),
                ))
    elif provider == "pixabay_photos":
        for item in payload.get("hits") or []:
            if not isinstance(item, Mapping):
                continue
            url = item.get("largeImageURL") or item.get("webformatURL") or ""
            if not url:
                continue
            out.append(Candidate(
                provider=provider, kind="image", provider_id=str(item.get("id") or ""),
                download_url=str(url), page_url=str(item.get("pageURL") or ""),
                author=str(item.get("user") or ""), license_id=license_id,
                # Pixabay returns original dimensions against a different
                # download size. Prefer the actual named webformat geometry;
                # largeImageURL is capped and remains a provisional estimate.
                width=_bounded_image_dimension(item,"width",1280 if item.get("largeImageURL") else 640),
                height=_bounded_image_dimension(item,"height",1280 if item.get("largeImageURL") else 640),
                description=str(item.get("tags") or ""),
                preview_url=str(item.get("previewURL") or ""),
            ))
    elif provider == "pixabay_videos":
        for item in payload.get("hits") or []:
            if not isinstance(item, Mapping):
                continue
            videos = item.get("videos") or {}
            for variant in (videos.values() if isinstance(videos,Mapping) else []):
                if not isinstance(variant,Mapping) or not variant.get("url"):
                    continue
                out.append(Candidate(
                    provider=provider, kind="video", provider_id=str(item.get("id") or ""),
                    download_url=str(variant["url"]), page_url=str(item.get("pageURL") or ""),
                    author=str(item.get("user") or ""), license_id=license_id,
                    width=_int(variant.get("width")), height=_int(variant.get("height")),
                    duration_s=_float(item.get("duration")), description=str(item.get("tags") or ""),
                    preview_url=str(item.get("picture_id") or ""),
                ))
    return out[:MAX_CANDIDATES_PER_SEARCH]


def rank_candidates(candidates: Sequence[Candidate], query: StockQuery) -> List[Candidate]:
    """Score and accept/reject candidates using declared, explainable criteria.

    Every candidate keeps its reasons, so a rejected item is auditable rather
    than silently disappearing. Nothing here upgrades stock material to proof.
    """
    tokens=[token for token in re.split(r"[^\w]+",query.keyword.lower()) if token]
    ranked=[]
    for cand in candidates:
        c=Candidate(**dict(cand.__dict__))
        c.accepted=False;c.score=0.;c.reasons=[]
        def reject(reason):
            c.reasons.append("reject: "+reason);ranked.append(c)
        if c.kind!=query.kind or c.provider not in query.active_providers():
            reject("candidate kind/provider does not match query");continue
        try:
            url=urllib.parse.urlsplit(c.download_url)
            host=url.hostname or ""
            if (url.scheme!="https" or url.username or url.password or url.port not in (None,443)
                    or not any(host==h or host.endswith("."+h) for h in DOWNLOAD_HOSTS)):
                raise ValueError("download host/TLS invalid")
        except (ValueError,TypeError,AttributeError):
            reject("download host/TLS invalid");continue
        if (type(c.width) is not int or type(c.height) is not int or min(c.width,c.height)<=0):
            reject("missing resolution metadata");continue
        ratio=c.width/c.height
        wanted={"portrait":(.45,.75),"landscape":(1.3,2.2),"square":(.85,1.2)}.get(query.orientation)
        if wanted and not wanted[0]<=ratio<=wanted[1]:
            reject(f"aspect ratio {ratio:.2f} does not fit {query.orientation}");continue
        min_w,min_h=query.min_width,query.min_height
        if query.orientation=="landscape" and min_w<min_h:
            min_w,min_h=min_h,min_w
        if c.width<min_w or c.height<min_h:
            reject(f"resolution {c.width}x{c.height} below {min_w}x{min_h}");continue
        if c.kind=="video":
            if (type(c.duration_s) not in (float,int) or not math.isfinite(c.duration_s)
                    or not query.min_duration_s<=c.duration_s<=query.max_duration_s or c.duration_s<=0):
                reject(f"duration outside [{query.min_duration_s},{query.max_duration_s}]s");continue
        try:
            source_identity(c.provider,c.provider_id,c.page_url,c.author,c.license_id,c.kind)
            license_policy(c.license_id)
        except (StockMediaError,RightsError,ValueError,KeyError,TypeError) as exc:
            reject(str(exc));continue
        overlap=sum(1 for token in tokens if token in c.description.lower())
        if tokens and not overlap:
            reject("relevance unverified from provider metadata; preview manually, never auto-select");continue
        c.score=2.*overlap+min(2.,(c.width*c.height)/(1280*720))+(1. if c.kind=="video" else 0.)
        c.accepted=True
        c.reasons.append(f"provisional keyword overlap {overlap}/{len(tokens)}; actual media and named placement review required")
        ranked.append(c)
    ranked.sort(key=lambda c:(not c.accepted,-c.score,c.provider,c.provider_id,c.download_url))
    return ranked


# ---------------------------------------------------------------------------
# Search cache (>= 24h) and transport
# ---------------------------------------------------------------------------

def default_transport(request: urllib.request.Request,
                      timeout: float = REQUEST_TIMEOUT_S) -> Tuple[int, Mapping[str, str], bytes]:
    """Real stock API transport is intentionally not activated in ContentOps.

    The public helper refuses instead of guessing account/network permission.
    Tests may supply an explicit offline transport with synthetic responses.
    """
    raise StockMediaError("STOCK_REAL_NETWORK_DISABLED")


Transport = Callable[[urllib.request.Request], Tuple[int, Mapping[str, str], bytes]]


class SearchCache:
    """Filesystem cache of raw search responses, valid for at least 24 hours."""

    def __init__(self, root: Path, *, clock: Callable[[], datetime] | None = None,
                 ttl_s: int = CACHE_TTL_S):
        self.root = Path(root)
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.ttl_s = ttl_s

    def path_for(self, provider: str, query: StockQuery) -> Path:
        digest = hashlib.sha256(f"{provider}:{query.cache_key()}".encode()).hexdigest()[:24]
        return self.root / f"{digest}.json"

    def get(self, provider: str, query: StockQuery) -> Optional[Mapping[str, Any]]:
        path = self.path_for(provider, query)
        from contentops.easel.path_safety import is_linklike
        if not path.is_file() or is_linklike(path) or is_linklike(self.root):
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if (payload.get("schema")!=SCHEMA or payload.get("provider")!=provider
                    or payload.get("query")!=query.as_dict()
                    or not isinstance(payload.get("response"),Mapping)):
                return None
            fetched = datetime.fromisoformat(payload["fetched_at"])
            if fetched.tzinfo is None:
                fetched = fetched.replace(tzinfo=timezone.utc)
            age = (self.clock() - fetched).total_seconds()
            if age < 0 or age > self.ttl_s:
                return None
            return payload.get("response")
        except (OSError, ValueError, KeyError):
            return None

    def put(self, provider: str, query: StockQuery, response: Mapping[str, Any]) -> None:
        path = self.path_for(provider, query)
        path.parent.mkdir(parents=True, exist_ok=True)
        from contentops.easel.path_safety import is_linklike
        from contentops.workflow.m5_transaction import _atomic_json
        if is_linklike(path) or is_linklike(self.root):
            raise StockMediaError("STOCK_CACHE_PATH_INVALID")
        _atomic_json(path,{"schema":SCHEMA,"provider":provider,"query":query.as_dict(),
                          "fetched_at":self.clock().isoformat(),"ttl_s":self.ttl_s,"response":response})


def _request_for(provider: str, query: StockQuery, key: str) -> urllib.request.Request:
    spec = PROVIDERS[provider]
    params: Dict[str, str] = {"query" if provider.startswith("pexels") else "q": query.keyword,
                              "page": str(max(1, query.page)),
                              "per_page": str(max(1, min(query.per_page, MAX_PER_PAGE)))}
    if provider.startswith("pexels"):
        if query.orientation!="any":
            params["orientation"]=query.orientation
        # Video-search has no min/max duration query; rank locally.
    else:
        params["key"]=key
        params["per_page"]=str(max(3,int(params["per_page"])))
        params["q"]=query.keyword[:100]
        params["safesearch"]="true"
        if provider=="pixabay_photos":
            params["orientation"]={"portrait":"vertical","landscape":"horizontal"}.get(query.orientation,"all")
        # Pixabay video search has no orientation filter. Rank actual variants.
    url = f"{spec['url']}?{urllib.parse.urlencode(params)}"
    headers = {"Accept": "application/json", "User-Agent": "X-SuperPlay-ContentOps/1.0"}
    if spec["auth"] == "header":
        headers["Authorization"] = key
    return urllib.request.Request(url, headers=headers, method="GET")


def _header(headers: Mapping[str, str], name: str) -> str:
    lowered = name.lower()
    for key, value in headers.items():
        if str(key).lower() == lowered:
            return str(value)
    return ""


def search(query: StockQuery, *, authorization: Optional[StockAuthorization],
           cache_root: Path, transport: Optional[Transport] = None,
           env: Optional[Mapping[str, str]] = None,
           clock: Optional[Callable[[], datetime]] = None) -> SearchResult:
    """Search, rank and preview. Never downloads, never spends without a grant."""
    if not query.keyword.strip():
        raise StockMediaError("a non-empty search keyword is required")
    if authorization is None or not authorization.valid():
        return SearchResult(state=STATE_NOT_AUTHORIZED,
                            errors=[{"reason": "an explicit StockAuthorization is required"}])
    if transport is None or transport is default_transport or env is None:
        return SearchResult(state=STATE_NOT_AUTHORIZED,errors=[{"reason":"real stock API grant path not enabled; use local/cache-only plan"}])
    environ = env
    cache = SearchCache(cache_root, clock=clock)
    send = transport or default_transport
    result = SearchResult(state=STATE_NEEDS_ASSET)
    all_candidates: List[Candidate] = []
    missing_keys: List[str] = []

    for provider in query.active_providers():
        spec = PROVIDERS[provider]
        key = str(environ.get(spec["env"]) or "").strip()
        if not key:
            missing_keys.append(spec["env"])
            continue
        payload = cache.get(provider, query)
        if payload is not None:
            result.cache_hits += 1
        else:
            result.requests += 1
            status, headers, body = send(_request_for(provider, query, key))
            if status == 429:
                raw_retry = _header(headers, "Retry-After")
                result.retry_after_s = int(raw_retry) if raw_retry.isdigit() else None
                result.state = STATE_RATE_LIMITED
                result.errors.append({"provider": provider, "status": 429,
                                      "retry_after_s": result.retry_after_s,
                                      "reason": "provider rate limit; no automatic re-submit"})
                continue
            if status != 200:
                result.state = STATE_PROVIDER_ERROR
                result.errors.append({"provider": provider, "status": status,
                                      "reason": "non-200 search response"})
                continue
            try:
                payload = json.loads(body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                result.state = STATE_PROVIDER_ERROR
                result.errors.append({"provider": provider,
                                      "reason": f"unparseable response: {exc}"})
                continue
            if not isinstance(payload, Mapping):
                result.state = STATE_PROVIDER_ERROR
                result.errors.append({"provider": provider, "reason": "response is not an object"})
                continue
            cache.put(provider, query, payload)
        all_candidates.extend(parse_response(provider, payload))

    result.candidates = rank_candidates(all_candidates, query)
    accepted = [c for c in result.candidates if c.accepted]
    # A failure in one provider must not erase usable candidates returned by
    # another; every failure stays visible in ``errors`` and ``retry_after_s``.
    if accepted:
        result.state = STATE_READY
    elif result.state == STATE_RATE_LIMITED:
        pass
    elif any(error.get("status") not in (None, 429)
             or "unparseable" in str(error.get("reason"))
             or "not an object" in str(error.get("reason"))
             for error in result.errors):
        result.state = STATE_PROVIDER_ERROR
    elif missing_keys and not result.requests and not result.cache_hits:
        result.state = STATE_NO_CREDENTIALS
        result.errors.append({"reason": "no provider credentials configured; "
                                        "the local-only asset library remains usable",
                              "missing_env": sorted(set(missing_keys))})
    else:
        result.state = STATE_NEEDS_ASSET
        result.errors.append({"reason": "no candidate passed keyword, ratio, "
                                        "duration, resolution and licence checks"})
    return result


def preview_candidates(result: SearchResult) -> List[Dict[str, Any]]:
    """Local preview metadata with traceable source page, never an automatic fetch."""
    rows=[]
    for c in result.candidates:
        try:
            origin=source_identity(c.provider,c.provider_id,c.page_url,c.author,c.license_id,c.kind)
            page=origin["source_url"]
        except (ValueError,TypeError):
            page=None
        preview=None
        if page:
            try:
                url=urllib.parse.urlsplit(c.preview_url)
                if (url.scheme=="https" and not url.username and not url.password and url.port in (None,443)
                        and any((url.hostname or "")==h or (url.hostname or "").endswith("."+h) for h in DOWNLOAD_HOSTS)):
                    preview=urllib.parse.urlunsplit((url.scheme,url.netloc,url.path,"",""))
            except (TypeError,ValueError):
                pass
        rows.append({"provider":c.provider,"id":c.provider_id,"author":c.author,"license":c.license_id,
                     "source_url":page,"description":c.description,"width":c.width,"height":c.height,
                     "duration_s":c.duration_s,"preview_url":preview,"accepted":c.accepted and page is not None,
                     "score":round(c.score,3),"reasons":c.reasons})
    return rows


# ---------------------------------------------------------------------------
# Safe download and registration
# ---------------------------------------------------------------------------

def _safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "-", value)[:60] or "asset"


def validate_download_url(url: str, *,
                          resolver: Optional[Callable[..., Any]] = None) -> str:
    """Refuse non-TLS, non-CDN, credential-bearing and private-network targets."""
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError as exc:
        raise StockMediaError(f"malformed download URL: {exc}") from exc
    if parts.scheme != "https":
        raise StockMediaError("download URL must use https")
    if parts.username or parts.password:
        raise StockMediaError("download URL must not carry credentials")
    if parts.port not in (None, 443):
        raise StockMediaError("download URL must use the default TLS port")
    host = parts.hostname or ""
    if not any(host == h or host.endswith("." + h) for h in DOWNLOAD_HOSTS):
        raise StockMediaError(f"download host {host!r} is not an approved CDN")
    if "%" in url or "\\" in url:
        raise StockMediaError("download URL contains suspicious escaping")
    if resolver is None or resolver is socket.getaddrinfo:
        raise StockMediaError("STOCK_REAL_DNS_DISABLED")
    try:
        infos = resolver(host, 443, proto=socket.IPPROTO_TCP)
    except OSError as exc:
        raise StockMediaError(f"download host cannot be resolved safely: {exc}") from exc
    for info in infos:
        try:
            address = ipaddress.ip_address(info[4][0])
        except (ValueError, IndexError, TypeError):
            raise StockMediaError("download host returned an unparseable address")
        if (address.is_private or address.is_loopback or address.is_link_local
                or address.is_reserved or address.is_multicast or address.is_unspecified):
            raise StockMediaError(f"download host resolves to a non-public address {address}")
    return url


def _suffix_for(url: str, kind: str) -> str:
    path = urllib.parse.urlsplit(url).path.lower()
    allowed = IMAGE_SUFFIXES if kind == "image" else VIDEO_SUFFIXES
    for suffix in allowed:
        if path.endswith(suffix):
            return suffix
    return ".jpg" if kind == "image" else ".mp4"


def _check_magic(data: bytes, kind: str) -> None:
    if not data:
        raise StockMediaError("downloaded asset is empty")
    # MP4 ftyp boxes vary in length; accept any leading box that declares ftyp.
    looks_mp4 = len(data) >= 12 and data[4:8] == b"ftyp"
    valid = looks_mp4 if kind == "video" else any(data.startswith(m) for m in _MAGIC["image"])
    if not valid:
        raise StockMediaError(f"downloaded bytes do not look like a {kind} asset")


def download(candidate: Candidate, *, authorization: Optional[StockAuthorization],
             project_dir: Path, transport: Optional[Transport] = None,
             resolver: Optional[Callable[..., Any]] = None,
             max_bytes: int = MAX_DOWNLOAD_BYTES) -> Dict[str, Any]:
    """Download one authorized candidate, with hard size/URL/content limits."""
    if authorization is None or not authorization.allows_download():
        return {"state": "BLOCKED", "reason": "an explicit search_and_download "
                                              "authorization is required"}
    if transport is None or transport is default_transport or resolver is None or resolver is socket.getaddrinfo:
        return {"state":"BLOCKED","reason":"real stock download grant path not enabled; use authorized local assets"}
    if not candidate.accepted:
        return {"state": "BLOCKED", "reason": "candidate was not accepted by ranking"}
    project = Path(project_dir).resolve()
    try:
        url = validate_download_url(candidate.download_url, resolver=resolver)
    except StockMediaError as exc:
        return {"state": "INVALID_ASSET", "reason": str(exc)}

    send = transport or default_transport
    status, headers, body = send(urllib.request.Request(url, method="GET"))
    if status == 429:
        raw = _header(headers, "Retry-After")
        return {"state": STATE_RATE_LIMITED, "retry_after_s": int(raw) if raw.isdigit() else None,
                "reason": "provider rate limit; no automatic re-submit"}
    if status != 200:
        return {"state": STATE_PROVIDER_ERROR, "status": status,
                "reason": "download did not return 200"}
    declared = _header(headers, "Content-Length")
    if declared.isdigit() and int(declared) > max_bytes:
        return {"state": "INVALID_ASSET", "reason": "declared size exceeds download cap"}
    if len(body) > max_bytes:
        return {"state": "INVALID_ASSET", "reason": "downloaded bytes exceed download cap"}
    try:
        _check_magic(body, candidate.kind)
    except StockMediaError as exc:
        return {"state": "INVALID_ASSET", "reason": str(exc)}

    digest = hashlib.sha256(body).hexdigest()
    suffix = _suffix_for(url, candidate.kind)
    from contentops.workflow.m5_transaction import motion_import, _dir, _safe
    with motion_import(project):
        folder = _dir(project,Path("assets/imported/stock"))
        target = _safe(project,Path("assets/imported/stock")/f"{digest[:16]}-{_safe_name(candidate.provider_id)}{suffix}")
        if target.exists():
            if hashlib.sha256(target.read_bytes()).hexdigest()!=digest:
                return {"state":"INVALID_ASSET","reason":"STOCK_DOWNLOAD_ID_COLLISION"}
            state="REUSED"
        else:
            with target.open("xb") as stream:
                stream.write(body)
            state="DOWNLOADED"
    return {
        "state": state, "sha256": digest, "bytes": len(body),
        "path": target.relative_to(project).as_posix(),
        "provider": candidate.provider, "provider_id": candidate.provider_id,
        "source_url": candidate.page_url or url, "download_url": url,
        "author": candidate.author, "license_id": candidate.license_id,
        "kind": candidate.kind, "visual_role_allowlist": list(BROLL_ROLES),
        "evidence_capable": False,
    }


STOCK_DIR=Path("assets/imported/stock")
MANIFEST=Path("sources/assets.json")
PENDING_PERMISSION="EXTERNAL_BROLL_PENDING_RIGHTS"
STOCK_SCOPE="REVIEWED_STOCK_BROLL"


def sha_file(path: Path) -> str:
    digest=hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda:stream.read(1<<20),b""):
            digest.update(block)
    return digest.hexdigest()


def is_stock(asset: Mapping[str, Any]) -> bool:
    return (str(asset.get("origin") or "").upper() == "STOCK_PROVIDER"
            or str(asset.get("type") or "").upper().startswith("EXTERNAL_BROLL_")
            or str(asset.get("id") or "").casefold().startswith("stock-")
            or bool(asset.get("stock_provider_id")))


def is_pending_stock(asset: Mapping[str,Any]) -> bool:
    return (is_stock(asset) and asset.get("permission")==PENDING_PERMISSION
            and asset.get("usage_scope")=="LOCAL_PREVIEW_ONLY"
            and asset.get("distribution_authorized") is False
            and asset.get("evidence_capable") is False)


def stock_reference(label: Any) -> bool:
    from pathlib import PurePosixPath
    if not isinstance(label,str):
        return False
    # Normalize single Windows separators, redundant slashes and dot segments
    # before deciding whether even a rejected label is stock-controlled.
    text=label.replace("\\","/").casefold().removeprefix("project://").removeprefix("repo://")
    parts=PurePosixPath(text).parts
    return any(list(parts[i:i+3])==["assets","imported","stock"] for i in range(len(parts)-2))


def stock_path(path: Path) -> bool:
    return stock_reference(path.resolve().as_posix())


def load_manifest(project: Path) -> tuple[dict,dict]:
    from contentops.workflow.m5_transaction import _safe
    path=_safe(project,MANIFEST)
    if not path.is_file():
        return {"schema":MANIFEST_SCHEMA,"assets":[]},{}
    doc=json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(doc,dict) or doc.get("schema")!=MANIFEST_SCHEMA
            or not isinstance(doc.get("assets"),list)
            or any(not isinstance(row,dict) or not row.get("id") for row in doc["assets"])):
        raise StockMediaError("STOCK_ASSET_MANIFEST_INVALID")
    rows={row["id"]:row for row in doc["assets"]}
    if len(rows)!=len(doc["assets"]):
        raise StockMediaError("STOCK_ASSET_MANIFEST_DUPLICATE")
    return doc,rows


def _source_from_row(row: Mapping[str,Any]) -> dict:
    return source_identity(row.get("provider"),row.get("provider_id"),row.get("source_url"),
                           row.get("author"),row.get("license_id"),row.get("kind"))


def registered_source(project: Path, root: Path, asset: Mapping[str,Any]) -> tuple[Path,dict,Path]:
    """Verify original provider identity plus same project-local bytes/sidecar."""
    from contentops.media.media_paths import checked_asset_path
    from contentops.workflow.m5_transaction import _safe
    ident=asset.get("id")
    digest=asset.get("sha256")
    if (not isinstance(digest,str) or not re.fullmatch(r"[a-f0-9]{64}",digest)
            or ident!="stock-"+digest[:16] or asset.get("origin")!="STOCK_PROVIDER"
            or asset.get("type") not in {"EXTERNAL_BROLL_IMAGE","EXTERNAL_BROLL_VIDEO"}):
        raise StockMediaError("STOCK_IDENTITY_INVALID")
    path=checked_asset_path(asset["repo_path"],repo_root=root,project_root=project)
    if not path.resolve().is_relative_to((project/STOCK_DIR).resolve()) or sha_file(path)!=digest:
        raise StockMediaError("STOCK_LOCAL_BYTES_CHANGED")
    if asset.get("source_provenance")!=(STOCK_DIR/(ident+".source.json")).as_posix():
        raise StockMediaError("STOCK_PROVENANCE_PATH_INVALID")
    sidecar=_safe(project,asset["source_provenance"])
    provenance=json.loads(sidecar.read_text(encoding="utf-8"))
    identity=_source_from_row(provenance)
    expected={"provider":asset.get("stock_provider"),"provider_id":asset.get("stock_provider_id"),
              "source_url":asset.get("source_url"),"author":asset.get("author"),
              "license_id":asset.get("license"),
              "kind":"image" if asset.get("type")=="EXTERNAL_BROLL_IMAGE" else "video"}
    if (identity!=expected or provenance.get("schema")!=f"{SCHEMA}/provenance"
            or provenance.get("asset_id")!=ident or provenance.get("sha256")!=digest
            or provenance.get("bytes")!=path.stat().st_size
            or provenance.get("evidence_capable") is not False
            or provenance.get("visual_role_allowlist")!=list(BROLL_ROLES)
            or sha_file(sidecar)!=asset.get("source_provenance_sha256")
            or asset.get("evidence_capable") is not False
            or asset.get("visual_role_allowlist")!=list(BROLL_ROLES)):
        raise StockMediaError("STOCK_PROVENANCE_CHANGED")
    return path,provenance,sidecar


def find_reusable(row: Mapping[str,Any], project_dir: Path,
                  manifest_path: Optional[Path]=None) -> Optional[Dict[str,Any]]:
    """Byte reuse with the exact source identity; no implied rights reuse."""
    project=Path(project_dir).resolve()
    if manifest_path is not None and Path(manifest_path).resolve()!=(project/MANIFEST).resolve():
        return None
    try:
        identity=_source_from_row(row)
        _,assets=load_manifest(project)
        asset=assets.get("stock-"+str(row.get("sha256",""))[:16])
        if not asset or asset.get("sha256")!=row.get("sha256"):
            return None
        _,provenance,_=registered_source(project,project.parent.parent,asset)
        if _source_from_row(provenance)!=identity:
            return None
        return {"state":"REUSED","asset_id":asset["id"],"sha256":asset["sha256"],
                "path":asset["repo_path"],"rights_readiness":"REVIEW_REQUIRED_FOR_CURRENT_PLACEMENT"}
    except (OSError,ValueError,RuntimeError,KeyError,TypeError):
        return None


def _result(asset: dict, *, reused: bool) -> dict:
    return {"schema":f"{SCHEMA}/registration","state":"RIGHTS_REVIEW_REQUIRED" if is_pending_stock(asset) else "REGISTERED_SOURCE_RECHECK_PLACEMENT",
            "asset_id":asset["id"],"sha256":asset["sha256"],
            "provenance":asset["source_provenance"],
            "rights_review":asset["rights"]["review_evidence"],
            "distribution_authorized":False,"evidence_capable":False,
            "visual_role_allowlist":list(BROLL_ROLES),"human_rights_review":"PENDING" if is_pending_stock(asset) else "RECHECK_CURRENT",
            "reused":reused,"publish_authorized":False}


def register_unlocked(row: Mapping[str,Any], *, project: Path, root: Path,
                      downloaded_at: Optional[str]=None) -> dict:
    """The only candidate-registration writer; callers hold the video project lock."""
    from contentops.media.media_paths import checked_asset_path
    from contentops.workflow.m5_transaction import _safe,_dir,_atomic_json
    if row.get("state") not in {"DOWNLOADED","REUSED","LOCAL_SUPPLIED"}:
        raise StockMediaError("STOCK_NOT_LOCAL")
    identity=_source_from_row(row)
    digest=row.get("sha256")
    if not isinstance(digest,str) or not re.fullmatch(r"[a-f0-9]{64}",digest):
        raise StockMediaError("STOCK_HASH_INVALID")
    relative=str(row.get("path") or "")
    asset_file=checked_asset_path(relative if relative.startswith("project://") else "project://"+relative,
                                 repo_root=root,project_root=project)
    if (not asset_file.resolve().is_relative_to((project/STOCK_DIR).resolve())
            or sha_file(asset_file)!=digest or asset_file.stat().st_size>MAX_DOWNLOAD_BYTES):
        raise StockMediaError("STOCK_REGISTER_PATH_OR_BYTES_INVALID")
    manifest, by_id=load_manifest(project)
    asset_id="stock-"+digest[:16]
    existing=by_id.get(asset_id)
    if existing:
        _,provenance,_=registered_source(project,root,existing)
        if existing["sha256"]!=digest or _source_from_row(provenance)!=identity:
            raise StockMediaError("STOCK_PROVENANCE_CONFLICT")
        # DO NOT rewrite any existing evidence or reviewer record on reuse.
        return _result(existing,reused=True)
    stamp=downloaded_at or datetime.now(timezone.utc).date().isoformat()
    try:
        day=datetime.fromisoformat(stamp.replace("Z","+00:00"))
        if day.date()>datetime.now(timezone.utc).date():
            raise ValueError("future")
    except (ValueError,AttributeError):
        raise StockMediaError("STOCK_ACQUISITION_DATE_INVALID") from None
    prov_rel=STOCK_DIR/(asset_id+".source.json")
    rights_rel=Path("assets")/(asset_id+".rights.json")
    prov_path=_safe(project,prov_rel);review_path=_safe(project,rights_rel)
    provenance={"schema":f"{SCHEMA}/provenance","asset_id":asset_id,**identity,
                "downloaded_at":stamp,"sha256":digest,"bytes":asset_file.stat().st_size,
                "acquisition":"OWNER_SUPPLIED_LOCAL" if row["state"]=="LOCAL_SUPPLIED" else "PRIOR_REGISTERED_DOWNLOAD",
                "visual_role_allowlist":list(BROLL_ROLES),"evidence_capable":False,
                "note":"illustrative B-roll only; not factual evidence"}
    review={"schema":RIGHTS_REVIEW_SCHEMA,"state":"PENDING_HUMAN_REVIEW",
            "license_id":identity["license_id"],"source_url":identity["source_url"],"reviewed_by":"","reviewed_at":"",
            "attribution":identity["author"],"synthetic":False,
            "note":"Candidate only. Complete a separate current placement review before selecting."
    }
    # A crash may have left a candidate sidecar ahead of manifest. Preserve it;
    # never replace a different source or existing reviewer file.
    if prov_path.exists():
        prior=json.loads(prov_path.read_text(encoding="utf-8"))
        if any(prior.get(key)!=value for key,value in provenance.items() if key not in ("downloaded_at","acquisition")):
            raise StockMediaError("STOCK_PROVENANCE_CONFLICT")
    else:
        _atomic_json(prov_path,provenance)
    if not review_path.exists():
        _atomic_json(review_path,review)
    asset={"id":asset_id,"sha256":digest,
           "type":"EXTERNAL_BROLL_IMAGE" if identity["kind"]=="image" else "EXTERNAL_BROLL_VIDEO",
           "origin":"STOCK_PROVIDER","permission":PENDING_PERMISSION,"usage_scope":"LOCAL_PREVIEW_ONLY",
           "distribution_authorized":False,"evidence_capable":False,"visual_role_allowlist":list(BROLL_ROLES),
           "repo_path":"project://"+asset_file.relative_to(project).as_posix(),
           "repo_relative_path":asset_file.relative_to(project).as_posix(),
           "stock_provider":identity["provider"],"stock_provider_id":identity["provider_id"],
           "source_url":identity["source_url"],"author":identity["author"],"license":identity["license_id"],
           "downloaded_at":stamp,"source_provenance":prov_rel.as_posix(),
           "source_provenance_sha256":sha_file(prov_path),
           "rights":{"schema":"contentops.media-rights/v1","license_id":identity["license_id"],
                     "source_url":identity["source_url"],"reviewed_by":"","reviewed_at":"",
                     "review_evidence":rights_rel.as_posix(),"attribution":identity["author"],"synthetic":False}}
    manifest["assets"].append(asset)
    _dir(project,MANIFEST.parent)
    _atomic_json(_safe(project,MANIFEST),manifest)
    return _result(asset,reused=False)


def register(row: Mapping[str,Any], *, project_dir: Path,
             repo_root: Optional[Path]=None, downloaded_at: Optional[str]=None) -> Dict[str,Any]:
    """Admit a candidate only; preserve older provenance and human review."""
    from contentops.paths import trusted_project_root
    from contentops.workflow.m5_transaction import motion_import
    project=Path(project_dir).resolve()
    root=Path(repo_root).resolve() if repo_root is not None else project.parent.parent
    try:
        if trusted_project_root(project,root) is None:
            raise StockMediaError("STOCK_PROJECT_OUTSIDE_ROOT")
        with motion_import(project):
            return register_unlocked(row,project=project,root=root,downloaded_at=downloaded_at)
    except (OSError,ValueError,RuntimeError,KeyError,TypeError) as exc:
        return {"state":"REGISTRATION_REFUSED","reason":str(exc).split(":")[0],"publish_authorized":False}
