"""The X daily-ops application service.

One place that composes the X editorial modules into the operations a person
actually performs each day: *what is today's state, what is the one next action,
is this draft ready, package it, record the real status URL, ingest observed
metrics*. It owns no business rule of its own — every verdict, every refusal and
every number comes from the existing modules:

- ``contentops.publish.x_post``      record loading, validation, verdict, URL shape
- ``contentops.publish.x_editorial`` the editorial gate
- ``contentops.publish.publisher``   MANUAL_ONLY packaging (never publishes)
- ``contentops.publish.metric_windows`` T+24H/T+72H/T+7D window audit
- ``contentops.publish.x_tables``    the CSV mirror's status columns
- ``contentops.x.runtime``           offline workspace verification
- ``scripts/x_post.py``              the one authority for scaffolding and for
                                     recording a publication (invoked as a command,
                                     not re-implemented here)
- ``scripts/editorial_ops.py``       the existing discovery planner, when a
                                     workspace exists

The service is read-only except for :func:`package_post` (writes the existing
package receipt), :func:`record_publish` (delegates to the gate command) and
:func:`ingest_metrics` (appends one observed snapshot row). It never calls the X
API, never reads a credential, never publishes and never estimates a metric.
"""

from __future__ import annotations

import csv
import json


import os

import re
import sys
from contentops.publish.x_account import account_for, declared_account_slug, Refusal
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from contentops.publish import (
    AWAITING,
    PackageBlocked,
    PostFormatError,
    build_package,
    load_post,
    post_verdict,
    valid_status_url,
    validate_post,
)
from contentops.publish import metric_windows, x_editorial, x_tables
from contentops.publish.x_text import contains_han, parts_lengths
from contentops.x import runtime as x_runtime
from contentops.canonical import digest
from contentops.hotspots.adapters import FetchResult
from contentops.routing import hotspot_route
from contentops.routing.account_profile import load_profile
from contentops.routing.models import (
    CONTENT_INTENT_SCHEMA,
    ContentIntent,
    RouteContext,
    RoutingError,
    validate_intent,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
_SCRIPTS = REPO_ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))
from process_utils import hidden_run, python_executable  # noqa: E402

DAILY_SCHEMA = "contentops.x-daily/v1"
REVIEW_SCHEMA = "contentops.x-daily-review/v1"
PACKAGE_SCHEMA = "contentops.x-daily-package/v1"
DISCOVER_SCHEMA = "contentops.x-daily-discover/v1"
RECORD_SCHEMA = "contentops.x-daily-record/v1"
METRIC_SCHEMA = "contentops.x-daily-metric/v1"
TOPIC_SCHEMA = "contentops.x-daily-topic/v1"
DRAFT_SCHEMA = "contentops.x-daily-draft/v1"
REPLY_SCHEMA = "contentops.x-daily-reply-advisory/v1"

#: The account DNA schema the offline router resolves. The X editorial account
#: uses ``contentops.x-account/v1``, which carries no discovery block; discovery
#: therefore reports that honestly instead of inventing sources.
DISCOVERY_DNA_SCHEMA = "contentops.account-dna/v2"

#: Codes that name a missing discovery input rather than a runtime failure.
DISCOVERY_MISSING_CODES = frozenset({
    "DISCOVERY_NOT_DECLARED",
    "ACCOUNT_DNA_MISSING",
    "ACCOUNT_SLUG_MISSING",
    "OFFLINE_SOURCE_CACHE_ABSENT",
    "NO_CANDIDATES",
})

X_ACCOUNT_SCHEMA = "contentops.x-account/v1"

#: Metric columns a caller may hand to :func:`ingest_metrics`. A value is either
#: ``None`` (unobserved, written blank) or a non-negative int (observed).
OBSERVABLE_METRICS = (
    "impressions", "engagements", "likes", "reposts", "replies", "bookmarks",
    "profile_clicks", "link_clicks", "attributed_follows", "qualified_signal_count",
)


class XDailyError(Exception):
    """A named refusal a caller branches on by ``code``, not by prose."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"[{code}] {detail}")
        self.code = code
        self.detail = detail


def _now(as_of: Optional[datetime] = None) -> datetime:
    moment = as_of or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).replace(microsecond=0)


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace(
        "+00:00", "Z")


def _root(repo_root: Optional[Path]) -> Path:
    return Path(repo_root).resolve() if repo_root else REPO_ROOT


def load_account(repo_root: Optional[Path], project: Path) -> Dict[str, Any]:
    """Load and shape-check the project's X account DNA."""
    try:
        return account_for(project, _root(repo_root))
    except Refusal as exc:
        raise XDailyError(exc.code, exc.detail) from None


def _post_ids(project: Path) -> List[str]:
    directory = Path(project) / "posts"
    if not directory.is_dir():
        return []
    return sorted(item.stem for item in directory.glob("*.json"))


def _read_posts_csv(project: Path) -> List[Dict[str, str]]:
    path = Path(project) / "templates" / "posts.csv"
    if not path.is_file():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _has_operating_records(project: Path) -> bool:
    """True only when the project actually contains an operating record.

    An external fixture with header-only CSV templates and no posts/*.json is
    not a real operating queue, even though it lives outside the public repo.
    """
    if _post_ids(project):
        return True
    templates = Path(project) / "templates"
    if not templates.is_dir():
        return False
    for path in sorted(templates.glob("*.csv")):
        try:
            with path.open("r", encoding="utf-8-sig", newline="") as handle:
                reader = csv.reader(handle)
                next(reader, None)
                if any(any(str(cell).strip() for cell in row) for row in reader):
                    return True
        except OSError:
            continue
    return False


def _confirmed_account_handle(account: Dict[str, Any]) -> Optional[str]:
    publication = account.get("publication") or {}
    if not isinstance(publication, dict):
        return None
    handle = str(publication.get("handle") or "").strip().lstrip("@").lower()
    if (publication.get("handle_status") != "CONFIRMED"
            or not re.fullmatch(r"[a-z0-9_]{1,15}", handle)):
        return None
    return handle


def _status_url_handle(url: str) -> Optional[str]:
    match = re.match(
        r"^https://(?:www\.)?(?:x|twitter)\.com/([A-Za-z0-9_]{1,15})/status/[0-9]+/?$",
        str(url or "").strip(), re.IGNORECASE)
    return match.group(1).lower() if match else None


def _verified_publication_source(project: Path, account: Dict[str, Any]) -> bool:
    """A real x_post.py mark-published receipt paired with its record or row."""
    confirmed = _confirmed_account_handle(account)
    receipts = Path(project) / "receipts"
    if not receipts.is_dir():
        return False
    rows = _read_posts_csv(project)
    for path in sorted(receipts.glob("x-publish-*.json")):
        try:
            receipt = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if (not isinstance(receipt, dict)
                or receipt.get("schema") != "contentops.x-post-gate/v1"
                or receipt.get("action") != "mark-published"
                or receipt.get("handle_status") != "CONFIRMED_BY_STATUS_URL"):
            continue
        url = str(receipt.get("status_url") or "").strip()
        handle = _status_url_handle(url)
        content_id = str(receipt.get("content_id") or "").strip()
        if not handle or not content_id or (confirmed and handle != confirmed):
            continue
        row = _row_for(rows, content_id)
        row_matches = bool(
            row and str(row.get("status") or "").strip().lower()
            in ("published", "verified_published", "reported_published")
            and str(row.get("x_post_url") or "").strip() == url)
        post_path = Path(project) / "posts" / f"{content_id}.json"
        post_matches = False
        if post_path.is_file():
            try:
                post = json.loads(post_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                post = {}
            post_matches = bool(
                isinstance(post, dict) and post.get("status") == "published"
                and str(post.get("status_url") or "").strip() == url)
        if row_matches or post_matches:
            return True
    return False


def _confirmed_account_record_source(project: Path, account: Dict[str, Any]) -> bool:
    """A directory record tied to the confirmed handle, not just account identity.

    The account DNA confirms who the account is; it does not prove that an
    arbitrary external directory is that account's operating queue.  Require a
    published row or post record in this directory whose status URL belongs to
    the confirmed handle.  An arbitrary non-empty CSV therefore cannot make the
    directory a real queue.
    """
    confirmed = _confirmed_account_handle(account)
    if not confirmed:
        return False
    for row in _read_posts_csv(project):
        content_id = str(row.get("content_id") or "").strip()
        status = str(row.get("status") or "").strip().lower()
        url = str(row.get("x_post_url") or "").strip()
        account_handle = str(row.get("account_handle") or "").strip().lstrip("@").lower()
        if (content_id and status in ("published", "verified_published", "reported_published")
                and _status_url_handle(url) == confirmed and account_handle == confirmed):
            return True
    for content_id in _post_ids(project):
        path = Path(project) / "posts" / f"{content_id}.json"
        try:
            post = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if (not isinstance(post, dict) or post.get("status") != "published"
                or str(post.get("account_slug") or "").strip() != str(account.get("slug") or "")):
            continue
        if _status_url_handle(str(post.get("status_url") or "").strip()) == confirmed:
            return True
    return False


def _queue_authorization(project: Path, account: Dict[str, Any]) -> Optional[str]:
    """Return the authorization basis for a real private queue, or None.

    A confirmed account handle alone is account identity, not evidence that
    this external directory is the operating ledger.  Accept either a verified
    publication receipt paired with its record, or a directory record tied to
    the confirmed handle.
    """
    if not _has_operating_records(project):
        return None
    if _verified_publication_source(project, account):
        return "verified_publication_receipt"
    if _confirmed_account_record_source(project, account):
        return "account_dna_confirmed_handle"
    return None


def _row_for(rows: List[Dict[str, str]], content_id: str) -> Optional[Dict[str, str]]:
    for row in rows:
        if str(row.get("content_id") or "").strip() == content_id:
            return row
    return None


def _budget(account: Dict[str, Any]) -> Dict[str, Any]:
    targets = account.get("experiment_targets") or {}
    cadence = account.get("cadence") or {}
    originals = targets.get("originals_per_day") or {}
    interaction = targets.get("interaction_count_reference") or {}
    return {
        "human_minutes_per_day_max": targets.get("human_minutes_per_day_max"),
        "originals_per_day_target": originals.get("target"),
        "originals_per_day_range": originals.get("range"),
        "minutes_per_original_post": originals.get("minutes_per_original_post"),
        "interaction_minutes_per_day": targets.get("interaction_minutes_per_day"),
        "interaction_expected": [interaction.get("expected_low"),
                                 interaction.get("expected_high")],
        "interaction_hard_cap": interaction.get("hard_cap"),
        "max_original_posts_per_day": cadence.get("max_original_posts_per_day"),
    }


def _draft_state(repo_root: Optional[Path], project: Path,
                 account: Dict[str, Any]) -> Dict[str, Any]:
    """Grade every record on disk and bucket it by verdict."""
    grades: List[Dict[str, Any]] = []
    for content_id in _post_ids(project):
        path = Path(project) / "posts" / f"{content_id}.json"
        try:
            post = load_post(path)
        except PostFormatError as exc:
            grades.append({"content_id": content_id, "verdict": "UNREADABLE",
                          "schema": None, "issues": [{"code": "POST_UNREADABLE",
                                                      "detail": str(exc)}]})
            continue
        issues = validate_post(post, account, root=project)
        grades.append({
            "content_id": content_id,
            "schema": post.get("schema"),
            "status": post.get("status"),
            "post_format": post.get("post_format"),
            "verdict": post_verdict(post, account, root=project),
            "issues": [issue.as_dict() for issue in issues],
        })
    buckets: Dict[str, List[str]] = {}
    for grade in grades:
        buckets.setdefault(str(grade["verdict"]), []).append(str(grade["content_id"]))
    return {"grades": grades, "by_verdict": buckets}


def _pending_publish_urls(repo_root: Optional[Path], project: Path,
                          account: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Rows that claim publication but carry no verifiable status URL."""
    publication = account.get("publication") or {}
    handle = publication.get("handle") if publication.get("handle_status") == "CONFIRMED" else None
    pending: List[Dict[str, Any]] = []
    for row in _read_posts_csv(project):
        content_id = str(row.get("content_id") or "").strip()
        if not content_id:
            continue
        status = str(row.get("status") or "").strip()
        url = str(row.get("x_post_url") or "").strip()
        if status == x_tables.PENDING_STATUS:
            pending.append({"content_id": content_id, "reason": "REPORTED_PUBLISHED_URL_PENDING",
                            "x_post_url": url or None})
            continue
        if status in ("published", "reported_published") and not valid_status_url(url, handle=handle):
            pending.append({"content_id": content_id, "reason": "PUBLISHED_URL_INVALID_OR_MISSING",
                            "x_post_url": url or None})
    return pending


def _pending_metrics(repo_root: Optional[Path], project: Path,
                     as_of: datetime) -> Dict[str, Any]:
    """Which published content still owes a T+24H/T+72H/T+7D observation."""
    rows = _read_posts_csv(project)
    snapshot_path = Path(project) / "templates" / "x-metric-snapshots.csv"
    snapshot_problem: Optional[Dict[str, str]] = None
    try:
        snapshots = metric_windows.read_snapshots_csv(snapshot_path)
    except metric_windows.WindowAuditError as exc:
        snapshots = []
        snapshot_problem = {
            "code": ("SNAPSHOTS_CSV_MISSING" if not snapshot_path.is_file()
                     else "SNAPSHOTS_CSV_UNREADABLE"),
            "detail": f"{snapshot_path}: {exc}",
        }
    audits: List[Dict[str, Any]] = []
    published_at_missing: List[str] = []
    for row in rows:
        content_id = str(row.get("content_id") or "").strip()
        status = str(row.get("status") or "").strip()
        url = str(row.get("x_post_url") or "").strip()
        if not content_id or status not in ("published", "reported_published"):
            continue
        published_at = str(row.get("post_published_at") or "").strip()
        if not published_at:
            published_at_missing.append(content_id)
            continue
        try:
            audit = metric_windows.audit_content(
                content_id, published_at, snapshots, now=as_of)
        except metric_windows.WindowAuditError as exc:
            published_at_missing.append(content_id)
            continue
        audit["x_post_url"] = url or None
        audits.append(audit)
    due = [
        {"content_id": audit["content_id"], "window": name}
        for audit in audits
        for name, entry in (audit.get("windows") or {}).items()
        if entry.get("status") == metric_windows.DUE_MISSING
    ]
    return {
        "summary": metric_windows.summarize(audits),
        "due_missing": due,
        "published_at_missing": published_at_missing,
        "audits": audits,
        "snapshot_problem": snapshot_problem,
    }


def _next_action(state: Dict[str, Any]) -> Dict[str, Any]:
    """The single most valuable next step, with the exact existing command.

    Priority is fixed so the answer is stable: prove publication first, then send
    something ready, then review a draft, then close an owed metric window, then
    discover. Nothing here publishes or spends.
    """
    if state["pending_publish_url"]:
        item = state["pending_publish_url"][0]
        return {
            "action": "record_publish",
            "why": "a row claims publication without a verifiable status URL",
            "content_id": item["content_id"],
            "command": (
                f"python scripts/x_daily.py publish --project {state['project']} "
                f"--id {item['content_id']} "
                "--url <https://x.com/<handle>/status/<digits>> --reviewer <name>"),
            "missing_inputs": ["REAL_STATUS_URL", "REVIEWER_NAME"],
        }
    ready = state["drafts"].get("READY") or []
    if ready:
        return {
            "action": "package_post",
            "why": "a draft passed every gate and is waiting for a person",
            "content_id": ready[0],
            "command": f"python scripts/x_daily.py package --project {state['project']} "
                       f"--id {ready[0]}",
        }
    blocked = state["drafts"].get("BLOCKED") or []
    draft = state["drafts"].get("DRAFT") or []
    image_missing = state["drafts"].get("IMAGE_MISSING") or []
    reviewable = draft + blocked + image_missing
    if reviewable:
        target = reviewable[0]
        return {
            "action": "review_post",
            "why": "a draft still has open editorial or format findings",
            "content_id": target,
            "command": f"python scripts/x_daily.py review --project {state['project']} "
                       f"--id {target}",
        }
    unreadable = state["drafts"].get("UNREADABLE") or []
    if unreadable:
        target = unreadable[0]
        return {
            "action": "repair_record",
            "why": "a record cannot be parsed; repair it before review or packaging",
            "content_id": target,
            "command": f"python scripts/x_daily.py review --project {state['project']} "
                       f"--id {target}",
            "missing_inputs": ["READABLE_POST_RECORD"],
        }
    if state["metrics"]["due_missing"]:
        item = state["metrics"]["due_missing"][0]
        return {
            "action": "ingest_metrics",
            "why": f"{item['window']} closed with no observation recorded",
            "content_id": item["content_id"],
            "command": f"python scripts/x_daily.py metrics --project {state['project']} "
                       f"--id {item['content_id']} --age-window {item['window']} "
                       "--source <where observed>",
            "missing_inputs": ["METRIC_SOURCE"],
        }
    if state["discovery"]["available"]:
        return {"action": "discover", "why": "no drafts or owed metrics; find a topic",
                "command": f"python scripts/x_daily.py discover --project {state['project']}"}
    return {
        "action": "start_topic",
        "why": "nothing in flight; start a subject",
        "command": f"python scripts/x_daily.py draft --project {state['project']} "
                   "--topic <topic>",
        "missing_inputs": ["TOPIC"],
    }


class _OfflineDisabledAdapter:
    """An adapter that refuses a network source in the daily path.

    The daily path is MANUAL_ONLY and must never reach the network. This adapter
    makes that refusal explicit and recorded, rather than silently returning an
    empty list that reads like "no topics matched".
    """

    def __init__(self, code: str, detail: str) -> None:
        self.code = code
        self.detail = detail

    def fetch(self, source, *, limit: int, timeout: float = 12.0,
              query=None) -> FetchResult:
        return FetchResult(source.source_id, False, error_code=self.code,
                           error_detail=self.detail, query=query, requested=limit)


def _offline_adapters(plan: Dict[str, Any], *, trendradar_db: Optional[str] = None,
                      provided: Optional[Dict[str, Any]] = None
                      ) -> Dict[str, Any]:
    """Adapters for a plan that only read local state.

    A caller may inject adapters (the tests do). Anything not injected and not a
    local TrendRadar database is disabled by name, so ``collect`` can never fall
    through to ``adapter_for`` and contact a network source.
    """
    from contentops.hotspots.adapters import TrendRadarSqliteAdapter
    from contentops.hotspots.source_registry import SOURCES, TRENDRADAR_SQLITE

    adapters: Dict[str, Any] = {}
    for entry in plan.get("sources") or []:
        source_id = str(entry.get("source_id") or "")
        if provided and source_id in provided:
            adapters[source_id] = provided[source_id]
            continue
        source = SOURCES.get(source_id)
        if source is not None and source.adapter == TRENDRADAR_SQLITE and trendradar_db:
            adapters[source_id] = TrendRadarSqliteAdapter(trendradar_db)
            continue
        if source is not None and source.adapter == TRENDRADAR_SQLITE:
            adapters[source_id] = _OfflineDisabledAdapter(
                "OFFLINE_SOURCE_CACHE_ABSENT",
                "no local TrendRadar database is configured; the daily path does "
                "not deploy or download one")
            continue
        adapters[source_id] = _OfflineDisabledAdapter(
            "OFFLINE_DISCOVERY_NETWORK_DISABLED",
            "the daily path never contacts a network source; only a local cache "
            "or an injected offline adapter is read")
    return adapters



def _protected_path(directory: Path, root: Optional[Path] = None) -> str:
    """Display an external path without leaking its host-local root."""
    base = Path(root).resolve() if root is not None else REPO_ROOT.resolve()
    try:
        Path(directory).resolve().relative_to(base)
    except ValueError:
        return "<PRIVATE_ROOT>/editorial-ops"
    return str(directory)


def _display_project(project: Path, root: Path) -> str:
    """Project path relative to the checkout, or a redacted private label."""
    try:
        return Path(project).resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return "<PRIVATE_ROOT>/x-growth-en"


def _error_path(path: Path, root: Optional[Path] = None) -> str:
    """A refusal detail that never exposes an external private path."""
    base = Path(root).resolve() if root is not None else REPO_ROOT.resolve()
    try:
        return Path(path).resolve().relative_to(base).as_posix()
    except ValueError:
        return "<PRIVATE_ROOT>/x-growth-en/" + "/".join(Path(path).parts[-3:])

def default_trendradar_db(repo_root: Optional[Path] = None) -> Optional[str]:
    """Resolve a local TrendRadar deployment without touching the network.

    Order: ``TRENDRADAR_DB_PATH``, then the newest day file under
    ``.runtime/trendradar/*/output/news/``. A missing deployment returns None so
    discovery names it instead of pretending there are no topics.
    """
    configured = os.environ.get("TRENDRADAR_DB_PATH", "").strip()
    if configured:
        return configured
    base = _root(repo_root) / ".runtime" / "trendradar"
    if not base.is_dir():
        return None
    candidates = sorted(base.glob("*/output/news/*.db"))
    return str(candidates[-1]) if candidates else None



def _discovery(repo_root: Optional[Path], editorial_dir: Optional[Path] = None,
               *, project: Optional[Path] = None,
               account: Optional[Dict[str, Any]] = None,
               account_slug: Optional[str] = None,
               adapters: Optional[Dict[str, Any]] = None,
               trendradar_db: Optional[str] = None) -> Dict[str, Any]:
    """Compose the existing offline discovery, with no network and no fake data.

    Two local paths are composed: the editable editorial planner when a
    workspace is supplied, and the account-scoped hotspot router when the
    account declares a discovery block. The hotspot path builds the search plan
    (pure arithmetic) and collects only from local or injected adapters; every
    other source is recorded as refused by name. When the account or a source is
    absent, the result says so in ``missing_inputs`` rather than padding a list.
    """
    root = _root(repo_root)
    project_path = Path(project) if project else root / x_runtime.DEFAULT_PROJECT
    result: Dict[str, Any] = {
        "available": False,
        "mode": None,
        "publish_authorized": False,
        "external_action": "none",
        "queue": [],
        "candidates": [],
        "count": 0,
        "domains": [],
        "sources_planned": [],
        "collection": None,
        "missing_inputs": [],
    }

    if editorial_dir is None:
        result["missing_inputs"].append({
            "code": "EDITORIAL_WORKSPACE_NOT_CONFIGURED",
            "detail": "pass editorial_dir to compose the local editorial planner",
        })
    else:
        directory = Path(editorial_dir)
        if not directory.is_dir():
            result["missing_inputs"].append({
                "code": "EDITORIAL_WORKSPACE_MISSING",
                "detail": _protected_path(directory, root)})
        else:
            try:
                plan = _load_editorial_ops(root).plan(directory)
            except Exception as exc:  # planner is advisory; a failure is reported
                detail = f"{type(exc).__name__}: {exc}"
                for secret in (str(directory), str(directory.resolve())):
                    detail = detail.replace(secret, "<PRIVATE_ROOT>/editorial-ops")
                result["missing_inputs"].append({
                    "code": "EDITORIAL_PLAN_FAILED",
                    "detail": detail})
            else:
                queue = plan.get("queue") or []
                result["mode"] = "editorial_workspace"
                result["workspace"] = _protected_path(directory, root)
                result["queue"] = queue
                result["publish_authorized"] = bool(plan.get("publish_authorized"))
                result["external_action"] = plan.get("external_action")
                result["available"] = bool(queue)

    slug = (account_slug or (account or {}).get("slug")
            or declared_account_slug(project_path))
    if not slug:
        result["missing_inputs"].append({
            "code": "ACCOUNT_SLUG_MISSING",
            "detail": "no account slug could be resolved for discovery"})
        return result

    dna_path = root / "config" / "accounts" / f"{slug}.json"
    dna_schema = None
    if dna_path.is_file():
        try:
            dna_schema = json.loads(dna_path.read_text(encoding="utf-8")).get("schema")
        except (OSError, ValueError):
            dna_schema = None
    if dna_schema != DISCOVERY_DNA_SCHEMA:
        result["missing_inputs"].append({
            "code": "DISCOVERY_NOT_DECLARED",
            "detail": f"account {slug!r} declares {dna_schema!r}; it has no "
                      f"{DISCOVERY_DNA_SCHEMA!r} discovery block, so no source may "
                      "be contacted"})
        return result

    try:
        profile = load_profile(root, slug)
    except RoutingError as exc:
        result["missing_inputs"].append({"code": exc.code, "detail": exc.detail})
        return result

    plan = hotspot_route.make_plan(profile)
    result["sources_planned"] = [str(entry.get("source_id"))
                                 for entry in plan.get("sources") or []]
    resolved = _offline_adapters(plan, trendradar_db=trendradar_db,
                                 provided=adapters)
    collection = hotspot_route.collect(profile, plan, adapters=resolved,
                                       prior_appearances=None, quality_fetcher=None)
    candidates = collection.candidates
    result["candidates"] = candidates
    result["count"] = len(candidates)
    result["domains"] = sorted({str(item.get("category")) for item in candidates
                                if item.get("category")})
    result["collection"] = collection.to_dict()
    result["mode"] = ("offline_hotspot" if result["mode"] is None
                      else result["mode"] + "+offline_hotspot")
    result["available"] = result["available"] or bool(candidates)
    if not candidates:
        if not trendradar_db:
            result["missing_inputs"].append({
                "code": "OFFLINE_SOURCE_CACHE_ABSENT",
                "detail": "no local source cache is configured and the daily path "
                          "does not use the network, so no candidate can be produced"})
        else:
            rejected = (collection.to_dict().get("rejected_by_reason") or {})
            if rejected and set(rejected) == {"STALE_SOURCE"}:
                result["missing_inputs"].append({
                    "code": "LOCAL_SOURCE_STALE",
                    "detail": "the local TrendRadar day is older than the account's "
                              "freshness window; refresh the local crawl (this path "
                              "never uses the network)"})
            else:
                result["missing_inputs"].append({
                    "code": "NO_CANDIDATES",
                    "detail": "the local sources returned no item matching the "
                              "account's declared terms"})
    return result


def _load_editorial_ops(root: Optional[Path] = None):
    """Import the existing planner without shadowing ``contentops.publish``."""
    import importlib.util

    base = Path(root).resolve() if root is not None else _root(None)
    path = base / "scripts" / "editorial_ops.py"
    if not path.is_file():
        path = _root(None) / "scripts" / "editorial_ops.py"
    if not path.is_file():
        raise FileNotFoundError(str(path))
    spec = importlib.util.spec_from_file_location("_x_daily_editorial_ops", path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def _queue_summary(drafts: Dict[str, List[str]],
                   pending_urls: List[Dict[str, Any]],
                   metrics: Dict[str, Any],
                   discovery: Dict[str, Any]) -> Dict[str, Any]:
    """Summarise what is in flight, from the data already computed.

    Nothing here is estimated: each list is the same set of content ids the
    detailed fields carry, so a UI can show counts without re-deriving them.
    """
    pending: List[str] = []
    for verdict in ("DRAFT", "BLOCKED", "IMAGE_MISSING", "UNREADABLE"):
        pending.extend(drafts.get(verdict) or [])
    return {
        "pending_drafts": sorted(pending),
        "ready_to_package": list(drafts.get("READY") or []),
        "pending_publish_urls": [item["content_id"] for item in pending_urls],
        "pending_metrics": [
            {"content_id": item["content_id"], "window": item["window"]}
            for item in metrics.get("due_missing") or []
        ],
        "candidates": int(discovery.get("count") or 0),
    }


def _missing_inputs(project: Path, account: Dict[str, Any],
                    discovery: Dict[str, Any]) -> List[Dict[str, str]]:
    """Name exactly what is absent. Empty means nothing is missing.

    Discovery owns its own missing inputs (workspace, account DNA, source
    cache); this adds the two facts today's state needs from the project and
    the account itself. Nothing is inferred.
    """
    missing = list(discovery.get("missing_inputs") or [])
    if not (Path(project) / "templates" / "posts.csv").is_file():
        missing.append({
            "code": "POSTS_CSV_MISSING",
            "detail": "templates/posts.csv is absent; drafts and published rows "
                      "cannot be tracked"})
    publication = account.get("publication") or {}
    if (publication.get("handle_status") != "CONFIRMED"
            or not publication.get("handle")):
        missing.append({
            "code": "ACCOUNT_HANDLE_UNCONFIRMED",
            "detail": "the account DNA has no CONFIRMED handle; a status URL cannot "
                      "be verified against it yet"})
    return missing


def today_status(repo_root: Optional[Path] = None, project: Optional[Path] = None,
                 *, as_of: Optional[datetime] = None,
                 editorial_dir: Optional[Path] = None,
                 trendradar_db: Optional[str] = None) -> Dict[str, Any]:
    """Aggregate the day: budget, drafts, owed URLs, owed metrics, one next action."""
    root = _root(repo_root)
    project_path = Path(project) if project else root / x_runtime.DEFAULT_PROJECT
    moment = _now(as_of)
    account = load_account(root, project_path)
    account_path = root / "config" / "accounts" / f"{account.get('slug')}.json"
    workspace = x_runtime.status(repo_root=root, account=account_path,
                                 project=project_path)

    drafts = _draft_state(root, project_path, account)
    pending_urls = _pending_publish_urls(root, project_path, account)
    metrics = _pending_metrics(root, project_path, moment)
    discovery = _discovery(root, editorial_dir, project=project_path,
                           account=account, trendradar_db=trendradar_db)
    try:
        display = project_path.resolve().relative_to(root).as_posix()
        data_source = {
            "kind": "public_template",
            "is_real_operating_queue": False,
            "note": "project is inside the public repo; queues describe "
                    "templates/fixtures, not the private operating ledger",
        }
    except ValueError:
        # Never leak the host-local private path (2026-12-18 boundary).
        display = "<PRIVATE_ROOT>/x-growth-en"
        basis = _queue_authorization(project_path, account)
        if basis:
            data_source = {
                "kind": "private_ledger",
                "is_real_operating_queue": True,
                "basis": basis,
                "note": "project is outside the public repo, contains operating "
                        "records, and is identified by a verified publication "
                        "source or a directory record tied to the confirmed "
                        "account handle",
            }
        else:
            data_source = {
                "kind": "private_fixture",
                "is_real_operating_queue": False,
                "basis": "no_project_record_tied_to_confirmed_account_or_verified_publication_source",
                "note": "project is outside the public repo but is not identified "
                        "as an authorized operating queue; treat its records as "
                        "fixture data, not the real operating queue",
            }
    state: Dict[str, Any] = {
        "schema": DAILY_SCHEMA,
        "as_of": _iso(moment),
        "project": display,
        "data_source": data_source,
        "account_slug": account.get("slug"),
        "publish_mode": "MANUAL_ONLY",
        "api_used": False,
        "publish_authorized": False,
        "production_ready": False,
        "workspace": {"state": workspace.get("state"), "code": workspace.get("code")},
        "budget": _budget(account),
        "drafts": drafts["by_verdict"],
        "draft_grades": drafts["grades"],
        "pending_publish_url": pending_urls,
        "metrics": metrics,
        "discovery": discovery,
    }
    state["queue"] = _queue_summary(drafts["by_verdict"], pending_urls, metrics,
                                    discovery)
    state["candidates"] = {
        "available": bool(discovery.get("candidates")),
        "count": int(discovery.get("count") or 0),
        "domains": list(discovery.get("domains") or []),
    }
    state["missing_inputs"] = _missing_inputs(project_path, account, discovery)
    snapshot_problem = metrics.get("snapshot_problem")
    if snapshot_problem:
        state["missing_inputs"].append(snapshot_problem)
    state["next_action"] = _next_action(state)
    return state


def _account_profile_version(account: Dict[str, Any]) -> str:
    """A stable profile version for the intent, derived from the account DNA."""
    return f"x-account/{digest(account)[:12]}"


def _intent_for_topic(account: Dict[str, Any], topic: str, *,
                      route_mode: str = "USER_TOPIC",
                      candidate_id: Optional[str] = None,
                      content_angle: Optional[str] = None,
                      sources: Optional[List[str]] = None) -> ContentIntent:
    """Build a ``ContentIntent`` bound to the exact topic, or refuse.

    The intent is the same object the router produces, so a draft made here and
    a draft made through ``content_route.py`` carry the same contract. Its
    digest is what an approval is bound to; a changed topic is a different
    digest.
    """
    if route_mode not in ("USER_TOPIC", "HOTSPOT_DISCOVERY"):
        raise XDailyError("ROUTE_INVALID",
                          f"route_mode {route_mode!r} is not USER_TOPIC or "
                          "HOTSPOT_DISCOVERY")
    text = str(topic or "").strip()
    if not text:
        raise XDailyError("TOPIC_REQUIRED",
                          "start_topic needs the user's own topic; an empty subject "
                          "gates nothing")
    origin = "USER_INPUT" if route_mode == "USER_TOPIC" else "HOTSPOT_SELECTION"
    detail: Dict[str, Any] = {"source": "x_daily.start_topic"}
    if candidate_id:
        detail["candidate_id"] = candidate_id
    if content_angle:
        detail["content_angle"] = content_angle
    if sources:
        detail["source_urls"] = list(sources)
    intent = ContentIntent(
        account_id=str(account.get("slug") or ""),
        account_profile_version=_account_profile_version(account),
        route_mode=route_mode,
        topic=text,
        content_angle=content_angle,
        source_artifact_refs=list(sources or []),
        evidence_status="verification_required",
        approval_status="pending",
        target_pipeline="TEXT_ARTICLE",
        brief_status="draft",
        route_context=RouteContext(
            mode=route_mode,
            candidate_id=candidate_id,
            topic_origin=origin,
            user_input=text,
            selected_by="account owner",
            detail=detail,
        ),
    )
    failures = validate_intent(intent.to_dict())
    if failures:
        raise XDailyError("INTENT_INVALID", "; ".join(failures))
    return intent


def start_topic(repo_root: Optional[Path] = None, project: Optional[Path] = None,
                topic: Optional[str] = None, *, route_mode: str = "USER_TOPIC",
                candidate_id: Optional[str] = None,
                content_angle: Optional[str] = None,
                sources: Optional[List[str]] = None) -> Dict[str, Any]:
    """Bind a topic to a ``ContentIntent``. Nothing is written and nothing is approved."""
    root = _root(repo_root)
    project_path = Path(project) if project else root / x_runtime.DEFAULT_PROJECT
    account = load_account(root, project_path)
    intent = _intent_for_topic(account, topic or "", route_mode=route_mode,
                               candidate_id=candidate_id,
                               content_angle=content_angle, sources=sources)
    payload = intent.to_dict()
    return {
        "schema": TOPIC_SCHEMA,
        "intent": payload,
        "intent_id": intent.intent_id(),
        "intent_digest": digest(payload),
        "topic": intent.topic,
        "route_mode": intent.route_mode,
        "account_slug": account.get("slug"),
        "publish_authorized": False,
        "production_ready": False,
        "next": "draft_post",
    }


def _load_x_post_gate():
    """Load ``scripts/x_post.py`` from this checkout as the one scaffold authority."""
    import importlib.util

    path = _root(None) / "scripts" / "x_post.py"
    if not path.is_file():
        raise XDailyError("GATE_CODE_MISSING", str(path))
    spec = importlib.util.spec_from_file_location("_x_daily_x_post_gate", path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def _write_post_json(path: Path, post: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(post, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8")


def _next_content_id(project: Path) -> str:
    today = datetime.now(timezone.utc).strftime("%Y%m%d")
    taken = set(_post_ids(project))
    sequence = 1
    while f"{today}-{sequence:03d}" in taken:
        sequence += 1
    return f"{today}-{sequence:03d}"


def _validate_parts(account: Dict[str, Any], parts: List[str]) -> List[str]:
    """Check a post's parts against the account's declared thread budget."""
    editorial = account.get("editorial") or {}
    maximum = editorial.get("max_thread_posts")
    maximum = maximum if isinstance(maximum, int) and maximum > 0 else 3
    if not parts:
        raise XDailyError("PARTS_REQUIRED", "a post needs at least one part")
    text_parts = [str(part) for part in parts]
    if any(not part.strip() for part in text_parts):
        raise XDailyError("PART_EMPTY", "one part is blank; a thread with an empty "
                                        "post in it is not a thread")
    if len(text_parts) > maximum:
        raise XDailyError("THREAD_TOO_LONG",
                          f"the copy is {len(text_parts)} parts; the account allows "
                          f"at most {maximum}")
    limit = editorial.get("max_chars_per_post")
    limit = limit if isinstance(limit, int) and limit > 0 else 280
    for index, length in enumerate(parts_lengths(text_parts), start=1):
        if length > limit:
            raise XDailyError("PART_TOO_LONG",
                              f"part {index} weighs {length} characters; the budget "
                              f"is {limit}")
    return text_parts


def _existing_binding(path: Path) -> Dict[str, Any]:
    """The intent an existing record is bound to, and whether it carries a review."""
    try:
        post = load_post(path)
    except PostFormatError as exc:
        raise XDailyError("POST_UNREADABLE", str(exc)) from None
    intent = post.get("intent") if isinstance(post.get("intent"), dict) else {}
    review = post.get("review")
    has_approval = isinstance(review, dict) and bool(review)
    return {"post": post, "digest": intent.get("digest"),
            "approval_status": intent.get("approval_status"),
            "has_approval": has_approval}


def draft_post(repo_root: Optional[Path] = None, project: Optional[Path] = None,
               intent: Optional[Dict[str, Any]] = None, *,
               content_id: Optional[str] = None, post_format: str = "text",
               language: str = "", mode: str = "",
               parts: Optional[List[str]] = None,
               purpose: str = "rewards_mainline",
               sources: Optional[List[str]] = None) -> Dict[str, Any]:
    """Scaffold an ``x-post/v2`` record bound to a ``ContentIntent``.

    The record is produced by the existing gate (``scripts/x_post.py``), so its
    shape is the shape every other X record has. This adds one structured
    ``intent`` block carrying the topic and digest. An existing record whose
    review was approved for a different intent is refused, not overwritten.
    """
    root = _root(repo_root)
    project_path = Path(project) if project else root / x_runtime.DEFAULT_PROJECT
    if not isinstance(intent, dict) or intent.get("schema") != CONTENT_INTENT_SCHEMA:
        raise XDailyError("INTENT_REQUIRED",
                          "draft_post needs a ContentIntent from start_topic")
    topic = str(intent.get("topic") or "").strip()
    if not topic:
        raise XDailyError("TOPIC_REQUIRED", "the intent carries no topic")
    bound = ContentIntent.from_dict(intent)
    intent_digest = digest(intent)
    account = load_account(root, project_path)

    content_id = content_id or _next_content_id(project_path)
    path = project_path / "posts" / f"{content_id}.json"
    if path.is_file():
        existing = _existing_binding(path)
        if existing["has_approval"]:
            if not existing["digest"]:
                raise XDailyError(
                    "INTENT_APPROVAL_UNBOUND",
                    f"{content_id} carries a review but no intent digest, so it "
                    "cannot be shown to approve this topic; create a new draft")
            if existing["digest"] != intent_digest:
                raise XDailyError(
                    "INTENT_APPROVAL_MISMATCH",
                    f"{content_id} was reviewed for a different intent "
                    f"({str(existing['digest'])[:12]}, now {intent_digest[:12]}); "
                    "a changed topic cannot reuse that approval")
        raise XDailyError("POST_EXISTS",
                          f"{path} already exists; create a new id for a new draft")

    text_parts = _validate_parts(account, parts) if parts is not None else None
    gate = _load_x_post_gate()
    try:
        gate.action_new(project_path, content_id, topic,
                        list(sources or intent.get("source_artifact_refs") or []),
                        mode, "", language, post_format, purpose, "", "")
    except gate.Refusal as exc:
        raise XDailyError(exc.code, exc.detail) from None

    post = load_post(path)
    post["intent"] = {
        "schema": CONTENT_INTENT_SCHEMA,
        "intent_id": bound.intent_id(),
        "digest": intent_digest,
        "topic": topic,
        "route_mode": intent.get("route_mode"),
        "approval_status": "pending",
    }
    if text_parts is not None:
        post["post_copy"] = {"parts": text_parts}
    _write_post_json(path, post)
    # Re-grade the patched record through the gate, which also writes the
    # ``x-check-<id>.json`` receipt for the record as it now stands.
    try:
        checked = gate.action_check(project_path, content_id)
        verdict = str(checked.get("verdict") or "")
    except gate.Refusal as exc:
        raise XDailyError(exc.code, exc.detail) from None
    if not verdict:
        verdict = post_verdict(post, account, root=project_path)

    return {
        "schema": DRAFT_SCHEMA,
        "content_id": content_id,
        "intent_id": bound.intent_id(),
        "intent_digest": intent_digest,
        "topic": topic,
        "post_format": post_format,
        "parts": len(text_parts) if text_parts is not None else 0,
        "verdict": verdict,
        "post": path.relative_to(project_path).as_posix(),
        "publish_authorized": False,
        "production_ready": False,
        "api_used": False,
    }


#: A first-person result claim ("I tested/measured/ran …") is evidence-bearing;
#: an advisory reply may carry it only when the operator names the observation.
_FIRST_PERSON_CLAIM = re.compile(
    r"(我(?:测试|实测|测过|跑过|跑分)|i (?:tested|measured|benchmarked|ran)\b)",
    re.IGNORECASE)


def draft_reply(repo_root: Optional[Path] = None, project: Optional[Path] = None,
                reply_text: Optional[str] = None, *, source_text: str = "",
                language: Optional[str] = None,
                evidence: str = "") -> Dict[str, Any]:
    """Return one advisory reply draft. It is never a post and never published.

    The operator supplies the one draft; this path does not generate copy and
    does not write ``posts/`` or ``posts.csv``. There is no promotion function:
    a reply becomes a post only by a separate ``start_topic``/``draft_post``.
    """
    root = _root(repo_root)
    project_path = Path(project) if project else root / x_runtime.DEFAULT_PROJECT
    account = load_account(root, project_path)
    text = str(reply_text or "").strip()
    if not text:
        raise XDailyError("REPLY_TEXT_REQUIRED",
                          "an advisory reply is the operator's own one draft; no "
                          "text was supplied and none is invented here")
    allowed = account.get("allowed_languages") or [account.get("language")]
    if language is None:
        language = "zh" if contains_han(text) else "en"
    if language not in allowed:
        raise XDailyError("LANGUAGE_UNSUPPORTED",
                          f"reply language {language!r} is not allowed for this "
                          f"account: {allowed}")
    limit = (account.get("editorial") or {}).get("max_chars_per_post") or 280
    length = parts_lengths([text])[0]
    if length > limit:
        raise XDailyError("REPLY_TOO_LONG",
                          f"the reply weighs {length} characters; the budget is {limit}")
    if _FIRST_PERSON_CLAIM.search(text) and not str(evidence or "").strip():
        raise XDailyError(
            "REPLY_CLAIM_UNVERIFIED",
            "the reply states a first-person test result but names no evidence; "
            "pass --evidence with the observation, or remove the claim")
    return {
        "schema": REPLY_SCHEMA,
        "advisory": True,
        "triage": "REPLY_DRAFT",
        "language": language,
        "parts": [text],
        "source_text": str(source_text or ""),
        "content_id": None,
        "posted": False,
        "promoted_to_post": False,
        "publish_authorized": False,
        "production_ready": False,
        "note": "A person may copy this. Nothing here posts or comments, and it is "
                "not written to posts/ or posts.csv.",
        "cannot": "an advisory reply is never silently promoted; a post needs a "
                  "separate start_topic and draft_post",
    }


def draft_long_form(repo_root: Optional[Path] = None,
                    project: Optional[Path] = None,
                    topic: Optional[str] = None) -> Dict[str, Any]:
    """Refuse long-form explicitly when the account DNA does not declare it."""
    root = _root(repo_root)
    project_path = Path(project) if project else root / x_runtime.DEFAULT_PROJECT
    account = load_account(root, project_path)
    capability = account.get("long_form") or (account.get("editorial") or {}).get(
        "long_form")
    if not capability:
        raise XDailyError(
            "NOT_SUPPORTED",
            "the account DNA declares no long-form/article format; refusing to "
            "fake one")
    raise XDailyError(
        "NOT_SUPPORTED",
        "the account declares a long-form format but this branch has no renderer "
        "for it; refusing to fake one")


def review_post(repo_root: Optional[Path] = None, project: Optional[Path] = None,
                content_id: Optional[str] = None) -> Dict[str, Any]:
    """Grade one record and name every open finding, with the editorial rules."""
    root = _root(repo_root)
    project_path = Path(project) if project else root / x_runtime.DEFAULT_PROJECT
    if not content_id:
        raise XDailyError("CONTENT_ID_REQUIRED", "review needs a content id")
    account = load_account(root, project_path)
    path = project_path / "posts" / f"{content_id}.json"
    if not path.is_file():
        raise XDailyError("POST_MISSING", _error_path(path, root))
    try:
        post = load_post(path)
    except PostFormatError as exc:
        raise XDailyError("POST_UNREADABLE", str(exc)) from None
    issues = validate_post(post, account, root=project_path)
    rules = x_editorial.editorial_rules(account, post)
    return {
        "schema": REVIEW_SCHEMA,
        "content_id": content_id,
        "project": _display_project(project_path, root),
        "account_slug": account.get("slug"),
        "post_schema": post.get("schema"),
        "post_status": post.get("status"),
        "post_format": post.get("post_format"),
        "verdict": post_verdict(post, account, root=project_path),
        "issues": [issue.as_dict() for issue in issues],
        "editorial": rules,
        "publish_authorized": False,
        "production_ready": False,
        "note": "fields named here are research/review aids for complex analysis; a short "
                "post or reply is not required to render every structure to pass",
    }


def package_post(repo_root: Optional[Path] = None, project: Optional[Path] = None,
                 content_id: Optional[str] = None) -> Dict[str, Any]:
    """Package a READY record for manual publish; never publishes."""
    root = _root(repo_root)
    project_path = Path(project) if project else root / x_runtime.DEFAULT_PROJECT
    if not content_id:
        raise XDailyError("CONTENT_ID_REQUIRED", "package needs a content id")
    account = load_account(root, project_path)
    path = project_path / "posts" / f"{content_id}.json"
    if not path.is_file():
        raise XDailyError("POST_MISSING", _error_path(path, root))
    post = load_post(path)
    try:
        package = build_package(post, account, project_path)
    except PackageBlocked as exc:
        raise XDailyError("PACKAGE_BLOCKED", str(exc)) from None
    return {
        "schema": PACKAGE_SCHEMA,
        "content_id": content_id,
        "status": AWAITING,
        "package": package,
        "publish_authorized": False,
        "production_ready": False,
        "api_used": False,
    }


def record_publish(repo_root: Optional[Path] = None, project: Optional[Path] = None,
                   content_id: Optional[str] = None, status_url: Optional[str] = None,
                   *, reviewer: Optional[str] = None,
                   opinion: Optional[str] = None) -> Dict[str, Any]:
    """Record a real status URL, delegating to the one authority (the gate).

    Refuses a URL that is not an ``https://x.com/<handle>/status/<digits>`` link
    before invoking the gate. The gate remains the only writer of the record and
    the CSV row, so this service does not duplicate that rule.
    """
    root = _root(repo_root)
    project_path = Path(project) if project else root / x_runtime.DEFAULT_PROJECT
    if not content_id:
        raise XDailyError("CONTENT_ID_REQUIRED", "record_publish needs a content id")
    if not valid_status_url(status_url):
        raise XDailyError("STATUS_URL_INVALID",
                          f"{status_url!r} is not an https://x.com/<handle>/status/<digits> link")
    gate = root / "scripts" / "x_post.py"
    if not gate.is_file():
        raise XDailyError("GATE_CODE_MISSING", str(gate))
    argv = [python_executable(), str(gate), str(project_path), "--mark-published",
            "--id", content_id, "--url", status_url]
    if reviewer:
        argv += ["--reviewer", reviewer]
    if opinion:
        argv += ["--opinion", opinion]
    argv.append("--json")
    completed = hidden_run(argv, cwd=str(root), timeout=120)
    if completed.returncode != 0:
        raise XDailyError("PUBLISH_RECORD_REFUSED",
                          (completed.stderr or completed.stdout or "gate refused").strip())
    try:
        payload = json.loads(completed.stdout or "{}")
    except ValueError:
        payload = {"raw": completed.stdout}
    return {
        "schema": RECORD_SCHEMA,
        "content_id": content_id,
        "status_url": status_url,
        "delegated_to": "scripts/x_post.py --mark-published",
        "gate_result": payload,
        "publish_authorized": False,
        "production_ready": False,
    }


def ingest_metrics(repo_root: Optional[Path] = None, project: Optional[Path] = None,
                   content_id: Optional[str] = None,
                   observed: Optional[Dict[str, Any]] = None, *,
                   age_window: Optional[str] = None,
                   observed_at: Optional[str] = None,
                   metric_source: Optional[str] = None,
                   missing_reason: Optional[str] = None) -> Dict[str, Any]:
    """Append one observed snapshot row. Null is unobserved; 0 is an observed zero.

    Refuses a blank metric with no ``missing_reason`` (the CSV contract), an unknown
    age window, and a negative value. Does not impute anything.
    """
    root = _root(repo_root)
    project_path = Path(project) if project else root / x_runtime.DEFAULT_PROJECT
    if not content_id:
        raise XDailyError("CONTENT_ID_REQUIRED", "ingest_metrics needs a content id")
    observed = observed or {}
    if age_window not in x_tables.AGE_WINDOWS:
        raise XDailyError("AGE_WINDOW_INVALID",
                          f"{age_window!r} is not one of {list(x_tables.AGE_WINDOWS)}")
    if not metric_source:
        raise XDailyError("METRIC_SOURCE_REQUIRED",
                          "an observed snapshot must say where the numbers came from")
    row: Dict[str, str] = {column: "" for column in x_tables.METRIC_COLUMNS}
    row["content_id"] = content_id
    row["metric_snapshot_id"] = f"{content_id}-{age_window}-{observed_at or _iso(_now())}"
    row["observed_at"] = observed_at or _iso(_now())
    row["age_window"] = age_window
    row["metric_source"] = metric_source
    observed_any = False
    for name in OBSERVABLE_METRICS:
        value = observed.get(name)
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise XDailyError("METRIC_NOT_OBSERVED",
                              f"{name}={value!r}; an observed metric is a non-negative "
                              "integer, and an unobserved metric is null")
        row[name] = str(value)
        observed_any = True
    if not observed_any and not missing_reason:
        raise XDailyError("METRIC_MISSING_REASON_REQUIRED",
                          "no metric observed and no missing_reason; blank is unobserved "
                          "and unobserved needs a reason")
    if missing_reason:
        row["missing_reason"] = missing_reason
    path = project_path / "templates" / "x-metric-snapshots.csv"
    if not path.is_file():
        raise XDailyError("SNAPSHOTS_CSV_MISSING", str(path))
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        header = list(csv.DictReader(handle).fieldnames or [])
    absent = [field for field in metric_windows.SNAPSHOT_FIELDS if field not in header]
    if absent:
        raise XDailyError("SNAPSHOTS_CSV_COLUMNS",
                          f"{path} lacks columns: {', '.join(absent)}")
    absent = [name for name in OBSERVABLE_METRICS if name not in header]
    if absent:
        raise XDailyError("SNAPSHOTS_CSV_COLUMNS",
                          f"{path} cannot record: {', '.join(absent)}")
    complete = {column: row.get(column, "") for column in header}
    with path.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=header)
        writer.writerow(complete)
    return {
        "schema": METRIC_SCHEMA,
        "content_id": content_id,
        "snapshot_id": row["metric_snapshot_id"],
        "observed_at": row["observed_at"],
        "age_window": age_window,
        "written_to": _error_path(path, root),
        "publish_authorized": False,
        "production_ready": False,
    }
