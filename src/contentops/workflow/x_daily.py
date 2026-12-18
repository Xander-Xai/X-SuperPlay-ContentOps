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
- ``scripts/x_longform.py``          native long-form scaffold, review and package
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
import re
import sys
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
from contentops.publish import metric_windows, x_editorial, x_formats, x_posts_table, x_tables
from contentops.publish.x_paths import ContentRecordPathError, content_record_path
from contentops.publish.x_text import contains_han, parts_lengths
from contentops.x import runtime as x_runtime
from contentops.canonical import digest
from contentops.content_kernel import GRAPHIC_TEXT, handoff_filename
from contentops.routing.brief import BRIEF_SCHEMA
from contentops.workflow import preresearch, shared_copy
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
LONGFORM_SCHEMA = "contentops.x-daily-longform/v1"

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


def _read_account_slug(project: Path) -> Optional[str]:
    """The account_slug a project declares, read the same line-oriented way the
    gate reads it — no YAML dependency for a single scalar."""
    manifest = Path(project) / "project.yaml"
    if not manifest.is_file():
        return None
    for line in manifest.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.strip().startswith("account_slug:"):
            value = line.split(":", 1)[1].strip().strip("'\"")
            return value or None
    return None


def load_account(repo_root: Optional[Path], project: Path) -> Dict[str, Any]:
    """Load and shape-check the project's X account DNA."""
    root = _root(repo_root)
    slug = _read_account_slug(project)
    if not slug:
        raise XDailyError("ACCOUNT_SLUG_MISSING",
                          f"{Path(project) / 'project.yaml'} declares no account_slug")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,79}", slug):
        raise XDailyError("ACCOUNT_SLUG_INVALID", "account_slug is not a configured DNA key")
    path = root / "config" / "accounts" / f"{slug}.json"
    if not path.is_file():
        raise XDailyError("ACCOUNT_DNA_MISSING", str(path))
    try:
        dna = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise XDailyError("ACCOUNT_DNA_MALFORMED", f"{path}: {exc}") from None
    if not isinstance(dna, dict) or dna.get("schema") != X_ACCOUNT_SCHEMA:
        raise XDailyError(
            "ACCOUNT_NOT_X",
            f"{path} declares {dna.get('schema') if isinstance(dna, dict) else type(dna).__name__!r}; "
            f"the X daily service owns {X_ACCOUNT_SCHEMA!r}")
    return dna


def _record_ids(project: Path, kind: str) -> List[str]:
    directory = Path(project) / ("posts" if kind == "short" else "longform")
    if directory.is_symlink() or not directory.is_dir():
        return []
    return sorted(item.stem for item in directory.glob("*.json"))


def _post_ids(project: Path) -> List[str]:
    return _record_ids(project, "short")


def _content_path(project: Path, content_id: str, kind: str) -> Path:
    try:
        return content_record_path(project, content_id, kind=kind)
    except ContentRecordPathError as exc:
        raise XDailyError(exc.code, str(exc)) from None


def _read_posts_csv(project: Path) -> List[Dict[str, str]]:
    path = Path(project) / "templates" / "posts.csv"
    if not path.is_file():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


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
        try:
            post = load_post(_content_path(project, content_id, "short"))
        except (PostFormatError, XDailyError, OSError) as exc:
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
    for content_id in _record_ids(project, "longform"):
        try:
            native = _longform_record(project, content_id)
            if native is None:
                continue
            gate = _load_x_gate("x_longform")
            record = gate.load_longform(native)
            checked = gate.action_check(project, account, content_id)
            grades.append({"content_id": content_id, "schema": record.get("schema"),
                           "status": record.get("status"), "post_format": record.get("format"),
                           "verdict": checked["verdict"],
                           "delivery_verdict": checked["delivery_verdict"],
                           "issues": checked["delivery_issues"]})
        except (XDailyError, ValueError, OSError) as exc:
            grades.append({"content_id": content_id, "verdict": "UNREADABLE",
                           "schema": "contentops.x-longform/v1",
                           "issues": [{"code": getattr(exc, "code", "LONGFORM_UNREADABLE"),
                                       "detail": str(exc)}]})
    buckets: Dict[str, List[str]] = {}
    for grade in grades:
        verdict = grade.get("delivery_verdict") or grade["verdict"]
        bucket = "READY" if verdict == "AWAITING_MANUAL_PUBLISH" else verdict
        buckets.setdefault(str(bucket), []).append(str(grade["content_id"]))
    return {"grades": grades, "by_verdict": buckets}


def _native_publication(project: Path, content_id: str, row: Dict[str, str]) -> bool:
    """A matching local native record proves a report exists, not that X published it."""
    try:
        path = _longform_record(project, content_id)
        if path is None:
            return False
        record = json.loads(path.read_text(encoding="utf-8"))
    except (XDailyError, OSError, ValueError):
        return False
    return (isinstance(record, dict) and record.get("content_id") == content_id
            and record.get("schema") == "contentops.x-longform/v1"
            and record.get("status") == x_tables.PENDING_STATUS
            and record.get("publication_evidence") == "USER_REPORTED_UNVERIFIED"
            and row.get("status") == x_tables.PENDING_STATUS
            and record.get("status_url") == row.get("x_post_url")
            and valid_status_url(row.get("x_post_url")))


def _pending_publish_urls(repo_root: Optional[Path], project: Path,
                          account: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Find genuinely missing URLs, not longforms already reported by the owner."""
    publication = account.get("publication") or {}
    handle = publication.get("handle") if publication.get("handle_status") == "CONFIRMED" else None
    pending: List[Dict[str, Any]] = []
    for row in _read_posts_csv(project):
        content_id = str(row.get("content_id") or "").strip()
        if not content_id:
            continue
        status = str(row.get("status") or "").strip()
        url = str(row.get("x_post_url") or "").strip()
        try:
            native = _longform_record(project, content_id)
        except XDailyError as exc:
            pending.append({"content_id": content_id, "reason": exc.code,
                            "x_post_url": url or None, "blocked": True})
            continue
        if _native_publication(project, content_id, row) and valid_status_url(url, handle=handle):
            continue
        if status == x_tables.PENDING_STATUS or (
                status in ("published", "reported_published")
                and not valid_status_url(url, handle=handle)):
            pending.append({"content_id": content_id,
                            "reason": ("REPORTED_PUBLISHED_URL_PENDING" if status == x_tables.PENDING_STATUS
                                       else "PUBLISHED_URL_INVALID_OR_MISSING"),
                            "x_post_url": url or None, "record_kind": "longform" if native else "short"})
    return pending


def _native_snapshots(snapshots: List[Dict[str, Any]], content_id: str,
                      url: str, as_of: datetime) -> List[Dict[str, Any]]:
    return [item for item in snapshots
            if x_tables.is_native_owner_observation(item, content_id, url, as_of=as_of)]


def _pending_metrics(repo_root: Optional[Path], project: Path,
                     as_of: datetime) -> Dict[str, Any]:
    """Which published content still owes a T+24H/T+72H/T+7D observation."""
    rows = _read_posts_csv(project)
    snapshot_path = Path(project) / "templates" / "x-metric-snapshots.csv"
    try:
        snapshots = metric_windows.read_snapshots_csv(snapshot_path)
    except metric_windows.WindowAuditError:
        snapshots = []
    audits: List[Dict[str, Any]] = []
    published_at_missing: List[str] = []
    native_awaiting_observation: List[str] = []
    for row in rows:
        content_id = str(row.get("content_id") or "").strip()
        status = str(row.get("status") or "").strip()
        url = str(row.get("x_post_url") or "").strip()
        native = _native_publication(project, content_id, row)
        if not content_id or (not native and status not in ("published", "reported_published")):
            continue
        observations = _native_snapshots(snapshots, content_id, url, as_of) if native else snapshots
        if native:
            times = {x_tables.native_observation_time(item["post_published_at"]) for item in observations}
            published_at = next(iter(times)) if len(times) == 1 else None
        else:
            published_at = str(row.get("post_published_at") or "").strip()
        if not published_at:
            published_at_missing.append(content_id)
            if native:
                native_awaiting_observation.append(content_id)
            continue
        try:
            audit = metric_windows.audit_content(
                content_id, _iso(published_at) if native else published_at,
                observations, now=as_of, match_named_window=native)
        except metric_windows.WindowAuditError:
            published_at_missing.append(content_id)
            continue
        audit["x_post_url"] = url or None
        if native:
            audit["publication_evidence"] = "USER_REPORTED_UNVERIFIED"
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
        "native_awaiting_observation": native_awaiting_observation,
        "audits": audits,
    }


def _next_action(state: Dict[str, Any]) -> Dict[str, Any]:
    """The single most valuable next step, with the exact existing command.

    Priority is fixed so the answer is stable: prove publication first, then send
    something ready, then review a draft, then close an owed metric window, then
    discover. Nothing here publishes or spends.
    """
    if state["pending_publish_url"]:
        item = state["pending_publish_url"][0]
        if item.get("blocked"):
            return {"action": "resolve_record_conflict", "why": item["reason"],
                    "content_id": item["content_id"], "command": "Resolve the conflicting local record first."}
        project = state["project"]
        command = (f'python scripts/x_daily.py publish --project "{project}" '
                   if item.get("record_kind") == "longform"
                   else f'python scripts/x_post.py "{project}" --mark-published ')
        return {"action": "record_publish",
                "why": "a publication report needs a valid URL; recording it is not verification",
                "content_id": item["content_id"],
                "command": command + f'--id {item["content_id"]} --url <status-URL>'}
    ready = state["drafts"].get("READY") or []
    if ready:
        return {
            "action": "package_post",
            "why": "a draft passed every gate and is waiting for a person",
            "content_id": ready[0],
            "command": f"python scripts/x_daily.py package --project {state['project']} "
                       f"--id {ready[0]}",
        }
    stage_priority = ("AWAITING_RESEARCH", "AWAITING_REVIEW", "AWAITING_MEDIA", "BLOCKED")
    for stage in stage_priority:
        item = next((g for g in state["draft_grades"] if g.get("delivery_verdict") == stage), None)
        if item:
            cmd = f'python scripts/x_daily.py review --project "{state["project"]}" --id {item["content_id"]}'
            return {"action": "resume_longform", "why": stage, "format": item["post_format"],
                    "content_id": item["content_id"], "command": cmd}
    blocked = state["drafts"].get("BLOCKED") or []
    draft = state["drafts"].get("DRAFT") or []
    if draft or blocked:
        target = (draft or blocked)[0]
        return {
            "action": "review_post",
            "why": "a draft still has open editorial or format findings",
            "content_id": target,
            "command": f"python scripts/x_daily.py review --project {state['project']} "
                       f"--id {target}",
        }
    if state["metrics"]["native_awaiting_observation"]:
        content_id = state["metrics"]["native_awaiting_observation"][0]
        return {"action": "record_observation", "content_id": content_id,
                "why": "A publication was reported; use only an actually observed time and source.",
                "command": (f'python scripts/x_daily.py metrics --project "{state["project"]}" '
                            f'--id {content_id} --published-at <actual-published-time> '
                            '--observed-at <actual-observation-time> --source <source> '
                            '--age-window <window> <observed-metric-or-missing-reason>')}
    if state["metrics"]["due_missing"]:
        item = state["metrics"]["due_missing"][0]
        return {
            "action": "ingest_metrics",
            "why": f"{item['window']} closed with no observation recorded",
            "content_id": item["content_id"],
            "command": f"python scripts/x_daily.py metrics --project {state['project']} "
                       f"--id {item['content_id']} --age-window {item['window']}",
        }
    for candidate in state["discovery"].get("queue") or []:
        route_state = candidate.get("local_route_state")
        if route_state in {"RESUMABLE", "NEEDS_ROUTE_REVIEW"}:
            return {"action": "resume_candidate" if route_state == "RESUMABLE" else "review_candidate_route",
                    "candidate_id": candidate["id"],
                    "why": ("resume the named local selection" if route_state == "RESUMABLE"
                            else "the local candidate route already exists and must be reviewed"),
                    "command": (f'python scripts/x_daily.py resume --project "{state["project"]}" '
                                f'--editorial-dir <local-workspace> --candidate {candidate["id"]}')}
        if candidate.get("decision") in {"CANDIDATE", "LOW_COST_VALIDATION"} and candidate.get("source_urls"):
            return {"action": "select_candidate", "candidate_id": candidate["id"],
                    "why": "a scored local X candidate has a source and needs a named selection",
                    "command": (f'python scripts/x_daily.py select --project "{state["project"]}" '
                                f'--editorial-dir <local-workspace> --candidate {candidate["id"]} '
                                '--selected-by <name> --confirm')}
    if state["discovery"]["available"]:
        return {"action": "discover", "why": "no drafts or owed metrics; find a topic",
                "command": f"python scripts/x_daily.py discover --project {state['project']}"}
    return {
        "action": "start_topic",
        "why": "nothing in flight; start a subject",
        "command": f"python scripts/x_post.py {state['project']} --new --id <new-id> "
                   "--topic <topic>",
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
                "code": "EDITORIAL_WORKSPACE_MISSING", "detail": str(directory)})
        else:
            try:
                ops = _load_editorial_ops(root)
                plan = ops.plan(directory)
            except Exception as exc:  # planner is advisory; a failure is reported
                result["missing_inputs"].append({
                    "code": "EDITORIAL_PLAN_FAILED",
                    "detail": f"{type(exc).__name__}: {exc}"})
            else:
                x_slug = account_slug or (account or {}).get("slug") or _read_account_slug(project_path)
                queue = []
                for item in plan.get("queue") or []:
                    if item.get("platform") != "x" or item.get("account") != x_slug:
                        continue
                    route_path = ops.safe_file(
                        directory, f"route-{item['id']}.json")
                    route_state = "UNSELECTED"
                    if route_path.is_file():
                        try:
                            previous = json.loads(route_path.read_text(encoding="utf-8"))
                            route_state = ("RESUMABLE" if previous["route"] == "X_NATIVE_MANUAL_ONLY"
                                           and previous["plan_sha256"] == digest(item)
                                           and previous["status"] == "ROUTED_FOR_HUMAN_REVIEW"
                                           else "NEEDS_ROUTE_REVIEW")
                        except (OSError, ValueError, KeyError, TypeError):
                            route_state = "NEEDS_ROUTE_REVIEW"
                    queue.append({**item, "local_route_state": route_state})
                result["mode"] = "editorial_workspace"
                result["workspace"] = str(directory)
                result["queue"] = queue
                result["publish_authorized"] = bool(plan.get("publish_authorized"))
                result["external_action"] = plan.get("external_action")
                result["available"] = bool(queue)

    slug = (account_slug or (account or {}).get("slug")
            or _read_account_slug(project_path))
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
            result["missing_inputs"].append({
                "code": "NO_CANDIDATES",
                "detail": "the local sources returned no item matching the account's "
                          "declared terms"})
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
    for verdict in ("DRAFT", "BLOCKED", "IMAGE_MISSING", "UNREADABLE", "AWAITING_RESEARCH",
                    "AWAITING_REVIEW", "AWAITING_MEDIA"):
        pending.extend(drafts.get(verdict) or [])
    return {
        "pending_drafts": sorted(pending),
        "ready_to_package": list(drafts.get("READY") or []),
        "pending_publish_urls": [item["content_id"] for item in pending_urls],
        "pending_observations": list(metrics.get("native_awaiting_observation") or []),
        "pending_metrics": [
            {"content_id": item["content_id"], "window": item["window"]}
            for item in metrics.get("due_missing") or []
        ],
        "candidates": int(discovery.get("count") or 0) + len(discovery.get("queue") or []),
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
                 editorial_dir: Optional[Path] = None) -> Dict[str, Any]:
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
                           account=account)
    try:
        display = project_path.resolve().relative_to(root).as_posix()
    except ValueError:
        display = str(project_path)
    state: Dict[str, Any] = {
        "schema": DAILY_SCHEMA,
        "as_of": _iso(moment),
        "project": display,
        "account_slug": account.get("slug"),
        "publish_mode": "MANUAL_ONLY",
        "api_used": False,
        "publish_authorized": False,
        "production_ready": False,
        "workspace": {"state": workspace.get("state"), "code": workspace.get("code")},
        "budget": _budget(account),
        "longform_formats": [x_formats.profile_for(fmt, account).as_dict()
                             for fmt in x_formats.LONG_FORM_FORMATS],
        "drafts": drafts["by_verdict"],
        "draft_grades": drafts["grades"],
        "pending_publish_url": pending_urls,
        "metrics": metrics,
        "discovery": discovery,
    }
    state["queue"] = _queue_summary(drafts["by_verdict"], pending_urls, metrics,
                                    discovery)
    state["candidates"] = {
        "available": bool(discovery.get("candidates") or discovery.get("queue")),
        "count": state["queue"]["candidates"],
        "domains": list(discovery.get("domains") or []),
    }
    state["missing_inputs"] = _missing_inputs(project_path, account, discovery)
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
            detail={"source": "x_daily.start_topic"},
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


def select_editorial_candidate(repo_root: Optional[Path], project: Optional[Path],
                               directory: Path, candidate: str, *,
                               selected_by: str = "", confirm: bool = False,
                               resume: bool = False) -> Dict[str, Any]:
    """Reuse local Editorial Ops queue and route receipts for the native X project.

    This binds a sourced operator selection to the existing ContentIntent. It
    cannot fetch, post, approve, or start a video pipeline. Resuming with
    changed evidence or account DNA refuses rather than switching topics.
    """
    root = _root(repo_root)
    project = Path(project) if project else root / x_runtime.DEFAULT_PROJECT
    account = load_account(root, project)
    if not re.fullmatch(r"[0-9a-f]{16}", candidate or ""):
        raise XDailyError("CANDIDATE_REQUIRED", "use one existing Editorial Ops candidate ID")
    if not resume and not (confirm and selected_by.strip()):
        raise XDailyError("CANDIDATE_SELECTION_CONFIRM_REQUIRED",
                          "a named operator must explicitly confirm the candidate")
    ops = _load_editorial_ops(root)
    try:
        report = ops.plan(directory)
        rows = [row for row in report["queue"] if row["id"] == candidate]
        if len(rows) != 1 or rows[0].get("platform") != "x" or rows[0].get("account") != account["slug"]:
            raise XDailyError("CANDIDATE_X_SCOPE_MISMATCH",
                              "the candidate must belong to this X account and platform")
        row = rows[0]
        if row["decision"] not in {"CANDIDATE", "LOW_COST_VALIDATION"} or not row["source_urls"]:
            raise XDailyError("CANDIDATE_NOT_READY", "complete source evidence and human scoring first")
        path = ops.safe_file(ops.local_dir(directory), f"route-{candidate}.json")
        bound = start_topic(root, project, row["angle"], content_angle=row["angle"],
                            sources=row["source_urls"])
        expected = {
            "schema": "contentops.editorial-route/v1",
            "route": "X_NATIVE_MANUAL_ONLY",
            "status": "ROUTED_FOR_HUMAN_REVIEW", "candidate_id": candidate,
            "plan_sha256": digest(row),
            "intent_digest": bound["intent_digest"], "intent": bound["intent"],
            "production_ready": False, "publish_authorized": False,
        }
        if path.exists():
            record = json.loads(path.read_text(encoding="utf-8"))
            if (not isinstance(record, dict) or not isinstance(record.get("reviewer"), str)
                    or not record["reviewer"].strip()
                    or any(record.get(k) != value for k, value in expected.items())):
                raise XDailyError("CANDIDATE_ROUTE_REVIEW_REQUIRED",
                                  "a route already exists or its inputs changed; review before starting a new route")
            if not resume and record["reviewer"] != selected_by.strip():
                raise XDailyError("CANDIDATE_ALREADY_SELECTED",
                                  "resume the already named selection; only its recorded reviewer is authoritative")
        elif resume:
            raise XDailyError("CANDIDATE_NOT_SELECTED", "make a named candidate selection first")
        else:
            record = {**expected, "reviewer": selected_by.strip()}
            with path.open("x", encoding="utf-8") as stream:
                stream.write(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
    except XDailyError:
        raise
    except (OSError, ValueError, TypeError, KeyError) as exc:
        # Raw file paths and workspace data do not belong in a status reply.
        raise XDailyError("EDITORIAL_ROUTE_UNAVAILABLE",
                          f"the local editorial data could not be read or updated: {type(exc).__name__}") from None
    return {**record, "next": "review the ContentIntent and prepare the appropriate native draft"}


def _load_x_gate(name: str):
    """Load an existing gate from this checkout, without reimplementing it."""
    import importlib.util

    path = _root(None) / "scripts" / f"{name}.py"
    if not path.is_file():
        raise XDailyError("GATE_CODE_MISSING", str(path))
    spec = importlib.util.spec_from_file_location(f"_x_daily_{name}_gate", path)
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
    taken.update(_record_ids(project, "longform"))
    taken.update(row.get("content_id") for row in _read_posts_csv(project))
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
               language: str = "en", mode: str = "workflow_artifact",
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
    path = _content_path(project_path, content_id, "short")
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
    gate = _load_x_gate("x_post")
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


def draft_reply(repo_root: Optional[Path] = None, project: Optional[Path] = None,
                reply_text: Optional[str] = None, *, source_text: str = "",
                language: Optional[str] = None) -> Dict[str, Any]:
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


def _longform_record(project: Path, content_id: str) -> Optional[Path]:
    try:
        path = _content_path(project, content_id, "longform")
    except XDailyError as exc:
        if exc.code == "CONTENT_ID_IN_USE":
            return None  # valid short-only record; caller falls back to its own gate
        raise
    return path if path.is_file() else None


def _matching_longform(project: Path, topic: str, post_format: str,
                       language: str, purpose: str) -> Optional[str]:
    matches = []
    gate = _load_x_gate("x_longform")
    for content_id in _record_ids(project, "longform"):
        path = _longform_record(project, content_id)
        if path is None:
            continue
        try:
            record = gate.load_longform(path)
        except (gate.LongformFormatError, OSError) as exc:
            raise XDailyError("LONGFORM_UNREADABLE", str(exc)) from None
        if record.get("status") in ("published", "failed", x_tables.PENDING_STATUS):
            continue
        if (record.get("topic"), record.get("format"), record.get("language"),
                (record.get("originality") or {}).get("purpose")) == (
                topic, post_format, language, purpose):
            matches.append(content_id)
    if len(matches) > 1:
        raise XDailyError("LONGFORM_RESUME_AMBIGUOUS",
                          "multiple drafts share this scope; choose one of: " + ", ".join(matches))
    return matches[0] if matches else None


def _bind_longform_pre_copy_brief(project: Path, routed: Dict[str, Any]) -> Dict[str, Any]:
    """Persist the existing USER_TOPIC intent without granting production."""
    path = project / preresearch.BRIEF_FILE
    if path.is_symlink() or project.resolve() not in path.resolve().parents:
        raise XDailyError("RESEARCH_BRIEF_PATH_INVALID", "the brief must stay in its project")

    def read_current() -> Dict[str, Any]:
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise XDailyError("RESEARCH_BRIEF_UNREADABLE", str(exc)) from None
        existing = document.get("intent") if isinstance(document, dict) else None
        if (not isinstance(existing, dict) or document.get("schema") != BRIEF_SCHEMA
                or validate_intent(existing)):
            raise XDailyError(
                "RESEARCH_BRIEF_INCOMPATIBLE",
                "the existing brief is not a routed content brief; do not replace a "
                "graphic or video brief to start an X draft, use a separate X project")
        scope = ("topic", "account_id", "route_mode", "target_pipeline")
        current = existing.get("route_context") or {}
        wanted = routed.get("route_context") or {}
        context = ("mode", "topic_origin", "user_input")
        if (any(existing.get(k) != routed.get(k) for k in scope)
                or any(current.get(k) != wanted.get(k) for k in context)):
            raise XDailyError("RESEARCH_BRIEF_SCOPE_CHANGED",
                              "this project already carries research for a different "
                              "topic, account or route; use a separate X project")
        return existing

    if path.exists():
        return read_current()

    old_receipt = project / preresearch.RECEIPT
    if old_receipt.exists() or old_receipt.is_symlink():
        raise XDailyError("UNBOUND_RESEARCH_RECEIPT",
                          "a research receipt exists without its original brief; "
                          "restore the original binding or start in a separate project")
    # A pre-copy envelope, not a production brief: no forecast, evidence
    # decision, publication permission or artificial human approval.
    brief = {
        "schema": BRIEF_SCHEMA,
        "intent": routed,
        "adapter": "x-longform-precopy",
        "production_ready": False,
        "publish_authorized": False,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(brief, ensure_ascii=False, indent=2) + "\n")
    except FileExistsError:
        return read_current()
    except OSError as exc:
        raise XDailyError("RESEARCH_BRIEF_WRITE_FAILED", str(exc)) from None
    return routed


def draft_long_form(repo_root: Optional[Path] = None,
                    project: Optional[Path] = None,
                    topic: Optional[str] = None, *,
                    post_format: Optional[str] = None,
                    content_id: Optional[str] = None,
                    language: str = "en",
                    purpose: str = "rewards_mainline",
                    original_input: str = "",
                    declared_by: str = "") -> Dict[str, Any]:
    """Start or resume an empty native scaffold; never write copy or approve it."""
    if post_format not in x_formats.LONG_FORM_FORMATS:
        raise XDailyError("LONGFORM_FORMAT_REQUIRED",
                          "select article or longer_post; these are distinct formats")
    if language not in ("en", "zh"):
        raise XDailyError("LANGUAGE_INVALID", "choose en or zh")
    if purpose not in ("rewards_mainline", "general_writing"):
        raise XDailyError("PURPOSE_INVALID", "choose rewards_mainline or general_writing")
    if original_input and not declared_by.strip():
        raise XDailyError("ORIGINAL_INPUT_DECLARER_REQUIRED",
                          "record who declared the actual owner artifact")
    root = _root(repo_root)
    project_path = Path(project) if project else root / x_runtime.DEFAULT_PROJECT
    account = load_account(root, project_path)
    route = start_topic(root, project_path, topic)
    content_id = (content_id or _matching_longform(project_path, route["topic"], post_format,
                                                    language, purpose)
                  or _next_content_id(project_path))
    _content_path(project_path, content_id, "longform")
    gate = _load_x_gate("x_longform")
    existing = _longform_record(project_path, content_id)
    try:
        if existing:
            record = gate.load_longform(existing)
            originality = record.get("originality") or {}
            if (record.get("topic"), record.get("format"), record.get("language"),
                    originality.get("purpose")) != (
                    route["topic"], post_format, language, purpose):
                raise XDailyError("LONGFORM_SCOPE_CHANGED",
                                  "do not reuse a record for a changed topic, format, "
                                  "language or originality purpose; use a new id")
            owner = originality.get("author_input") or {}
            if original_input and (owner.get("ref"), owner.get("declared_by")) != (
                    original_input, declared_by):
                raise XDailyError("LONGFORM_ORIGINAL_INPUT_CHANGED",
                                  "resume without rewriting owner evidence; update "
                                  "and re-review it through the existing long-form gate")
        bound_intent = _bind_longform_pre_copy_brief(project_path, route["intent"])
        if not existing:
            gate.action_new(project_path, account, content_id, post_format, language,
                            "source_analysis", purpose, original_input, declared_by,
                            route["topic"])
        checked = gate.action_check(project_path, account, content_id)
    except gate.Refusal as exc:
        raise XDailyError(exc.code, exc.detail) from None
    except gate.LongformFormatError as exc:
        raise XDailyError("LONGFORM_UNREADABLE", str(exc)) from None

    state = checked["delivery_verdict"]
    if state == "AWAITING_RESEARCH":
        next_action = ("Use preresearch.py init and intent to prepare research for this "
                       "brief. Complete evidence and named pre-copy research approval "
                       "before writing. Keep any applicable approved Bundle requirement.")
    elif state == "AWAITING_MANUAL_PUBLISH":
        next_action = "Build the manual package through x_daily.py package."
    else:
        next_action = "Resolve the listed findings and re-check; do not bypass a human gate."
    return {
        "schema": LONGFORM_SCHEMA,
        "content_id": content_id,
        "format": post_format,
        "topic": route["topic"],
        "intent": bound_intent,
        "intent_digest": digest(bound_intent),
        "research_brief": preresearch.BRIEF_FILE.as_posix(),
        "record": str(gate.record_path(project_path, content_id)),
        "resumed": bool(existing),
        "verdict": checked["verdict"],
        "delivery_verdict": state,
        "issues": checked["delivery_issues"],
        "platform_confirmation": x_formats.profile_for(post_format, account).platform_confirmation,
        "publish_authorized": False,
        "production_ready": False,
        "api_used": False,
        "next": next_action,
    }


def review_post(repo_root: Optional[Path] = None, project: Optional[Path] = None,
                content_id: Optional[str] = None) -> Dict[str, Any]:
    """Grade one record and name every open finding, with the editorial rules."""
    root = _root(repo_root)
    project_path = Path(project) if project else root / x_runtime.DEFAULT_PROJECT
    if not content_id:
        raise XDailyError("CONTENT_ID_REQUIRED", "review needs a content id")
    account = load_account(root, project_path)
    longform_path = _longform_record(project_path, content_id)
    if longform_path:
        gate = _load_x_gate("x_longform")
        try:
            record = gate.load_longform(longform_path)
            check = gate.action_check(project_path, account, content_id)
        except gate.LongformFormatError as exc:
            raise XDailyError("LONGFORM_UNREADABLE", str(exc)) from None
        return {
            "schema": REVIEW_SCHEMA,
            "content_id": content_id,
            "project": str(project_path),
            "account_slug": account.get("slug"),
            "post_schema": record.get("schema"),
            "post_status": record.get("status"),
            "post_format": record.get("format"),
            "verdict": check["verdict"],
            "delivery_verdict": check["delivery_verdict"],
            "issues": check["delivery_issues"],
            "publish_authorized": False,
            "production_ready": False,
        }
    path = _content_path(project_path, content_id, "short")
    if not path.is_file():
        raise XDailyError("POST_MISSING", str(path))
    try:
        post = load_post(path)
    except PostFormatError as exc:
        raise XDailyError("POST_UNREADABLE", str(exc)) from None
    issues = validate_post(post, account, root=project_path)
    rules = x_editorial.editorial_rules(account, post)
    return {
        "schema": REVIEW_SCHEMA,
        "content_id": content_id,
        "project": str(project_path),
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
    if _longform_record(project_path, content_id):
        handoff = project_path / "receipts" / handoff_filename(GRAPHIC_TEXT)
        if handoff.exists() or handoff.is_symlink():
            try:
                shared_copy.handoff_for(root, project_path, GRAPHIC_TEXT)
            except (shared_copy.SharedCopyError, OSError, ValueError) as exc:
                raise XDailyError("GRAPHIC_BUNDLE_BLOCKED", str(exc)) from None
        gate = _load_x_gate("x_longform")
        try:
            packaged = gate.action_package(project_path, account, content_id)
        except gate.Refusal as exc:
            raise XDailyError(exc.code, exc.detail) from None
        except (gate.LongformFormatError, gate.LongformPackageBlocked) as exc:
            raise XDailyError("PACKAGE_BLOCKED", str(exc)) from None
        return {
            "schema": PACKAGE_SCHEMA,
            "content_id": content_id,
            "status": packaged["status"],
            "format": packaged["format"],
            "receipt": packaged["receipt"],
            "portable_path": packaged["portable_path"],
            "publish_authorized": False,
            "production_ready": False,
            "api_used": False,
        }
    path = _content_path(project_path, content_id, "short")
    if not path.is_file():
        raise XDailyError("POST_MISSING", str(path))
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
    is_native = bool(_longform_record(project_path, content_id))
    if not valid_status_url(status_url):
        raise XDailyError("STATUS_URL_INVALID",
                          f"{status_url!r} is not an https://x.com/<handle>/status/<digits> link")
    if is_native:
        module = _load_x_gate("x_longform")
        try:
            payload = module.action_mark_published(project_path, load_account(root, project_path),
                                                   content_id, status_url)
        except module.Refusal as exc:
            raise XDailyError(exc.code, exc.detail) from None
        except (module.LongformFormatError, OSError, ValueError) as exc:
            raise XDailyError("PUBLISH_RECORD_REFUSED", str(exc)) from None
        return {"schema": RECORD_SCHEMA, "content_id": content_id, "status_url": status_url,
                "delegated_to": "scripts/x_longform.py --mark-published", "gate_result": payload,
                "publication_evidence": "USER_REPORTED_UNVERIFIED", "verified": False,
                "publish_authorized": False, "production_ready": False}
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
                   published_at: Optional[str] = None,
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
    try:
        with x_posts_table.locked_x_csv(project_path, "x-metric-snapshots.csv"):
            return _ingest_metrics_locked(root, project_path, content_id, observed,
                                          age_window=age_window, observed_at=observed_at,
                                          published_at=published_at, metric_source=metric_source,
                                          missing_reason=missing_reason)
    except x_posts_table.TableError as exc:
        raise XDailyError("SNAPSHOTS_WRITE_BLOCKED", str(exc)) from None


def _ingest_metrics_locked(root: Path, project_path: Path, content_id: str,
                           observed: Optional[Dict[str, Any]], *,
                           age_window: Optional[str], observed_at: Optional[str],
                           published_at: Optional[str], metric_source: Optional[str],
                           missing_reason: Optional[str]) -> Dict[str, Any]:
    observed = observed or {}
    if age_window not in x_tables.AGE_WINDOWS:
        raise XDailyError("AGE_WINDOW_INVALID",
                          f"{age_window!r} is not one of {list(x_tables.AGE_WINDOWS)}")
    if not isinstance(metric_source, str) or not metric_source.strip():
        raise XDailyError("METRIC_SOURCE_REQUIRED",
                          "an observed snapshot must say where the numbers came from")
    row: Dict[str, str] = {column: "" for column in x_tables.METRIC_COLUMNS}
    row["content_id"] = content_id
    row["metric_snapshot_id"] = f"{content_id}-{age_window}-{observed_at or _iso(_now())}"
    row["observed_at"] = observed_at or _iso(_now())
    row["age_window"] = age_window
    row["metric_source"] = metric_source.strip()
    row["data_access"] = "owner_supplied"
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
    posts_row = _row_for(_read_posts_csv(project_path), content_id) or {}
    native = _longform_record(project_path, content_id)
    if native:
        if not _native_publication(project_path, content_id, posts_row):
            raise XDailyError("NATIVE_PUBLICATION_REPORT_REQUIRED",
                              "record the person's URL through the native gate before metric intake")
        account = load_account(root, project_path)
        publication = account.get("publication") or {}
        url = posts_row.get("x_post_url")
        if not valid_status_url(url, handle=publication.get("handle")):
            raise XDailyError("STATUS_URL_INVALID", "the report must match this X account")
        row["x_post_url"] = url
        row["notes"] = x_tables.NATIVE_OWNER_OBSERVATION
        path = project_path / "templates" / "x-metric-snapshots.csv"
        try:
            existing = (_native_snapshots(metric_windows.read_snapshots_csv(path), content_id, url, _now())
                        if path.is_file() else [])
        except metric_windows.WindowAuditError as exc:
            raise XDailyError(exc.code, exc.detail) from None
        known_times = {x_tables.native_observation_time(item["post_published_at"]) for item in existing}
        observed_time = x_tables.native_observation_time(observed_at)
        published_time = (x_tables.native_observation_time(published_at) if published_at is not None
                          else (next(iter(known_times)) if len(known_times) == 1 else None))
        if observed_time is None or published_time is None:
            raise XDailyError("NATIVE_OBSERVATION_TIME_REQUIRED",
                              "use actual publication and observation times with an explicit timezone")
        if any(value != published_time for value in known_times):
            raise XDailyError("NATIVE_PUBLICATION_TIME_CONFLICT",
                              "do not silently replace an earlier source-backed publication time")
        row["observed_at"], row["post_published_at"] = _iso(observed_time), _iso(published_time)
        row["metric_snapshot_id"] = f"{content_id}-{age_window}-{row['observed_at']}"
        if not x_tables.is_native_owner_observation(row, content_id, url, as_of=_now()):
            raise XDailyError("NATIVE_WINDOW_MISMATCH",
                              "timestamps must be in the named age interval and not in the future")
    elif posts_row.get("status") in ("published", "reported_published"):
        row["x_post_url"] = posts_row.get("x_post_url", "")
        row["post_published_at"] = posts_row.get("post_published_at", "")
    else:
        raise XDailyError("PUBLICATION_REPORT_REQUIRED",
                          "a metric snapshot needs an existing publication report")
    path = project_path / "templates" / "x-metric-snapshots.csv"
    if not path.is_file():
        raise XDailyError("SNAPSHOTS_CSV_MISSING", str(path))
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        header = list(reader.fieldnames or [])
        rows = list(reader)
        if native and any(row["metric_snapshot_id"] == old.get("metric_snapshot_id") for old in rows):
            raise XDailyError("METRIC_ALREADY_RECORDED", "the same snapshot already exists")
    required = set(metric_windows.SNAPSHOT_FIELDS)
    if native:
        required.update({"x_post_url", "post_published_at", "data_access", "notes",
                         "metric_snapshot_id", "missing_reason"})
    absent = sorted(required.difference(header))
    if absent:
        raise XDailyError("SNAPSHOTS_CSV_COLUMNS",
                          f"{path} lacks columns: {', '.join(absent)}")
    absent = [name for name in OBSERVABLE_METRICS if name not in header]
    if absent:
        raise XDailyError("SNAPSHOTS_CSV_COLUMNS",
                          f"{path} cannot record: {', '.join(absent)}")
    complete = {column: row.get(column, "") for column in header}
    x_posts_table.write_rows(path, header, [*rows, complete])
    return {
        "schema": METRIC_SCHEMA,
        "content_id": content_id,
        "snapshot_id": row["metric_snapshot_id"],
        "observed_at": row["observed_at"],
        "age_window": age_window,
        "written_to": str(path),
        **({"publication_evidence": "USER_REPORTED_UNVERIFIED", "verified": False}
           if native else {}),
        "publish_authorized": False,
        "production_ready": False,
    }
