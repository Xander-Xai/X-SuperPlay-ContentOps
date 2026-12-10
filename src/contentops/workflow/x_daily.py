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
from contentops.publish import metric_windows, x_editorial, x_tables
from contentops.x import runtime as x_runtime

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
    try:
        snapshots = metric_windows.read_snapshots_csv(snapshot_path)
    except metric_windows.WindowAuditError:
        snapshots = []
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
                f"python scripts/x_post.py {state['project']} --mark-published "
                f"--id {item['content_id']} --url <https://x.com/<handle>/status/<digits>>"),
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
    if draft or blocked:
        target = (draft or blocked)[0]
        return {
            "action": "review_post",
            "why": "a draft still has open editorial or format findings",
            "content_id": target,
            "command": f"python scripts/x_daily.py review --project {state['project']} "
                       f"--id {target}",
        }
    if state["metrics"]["due_missing"]:
        item = state["metrics"]["due_missing"][0]
        return {
            "action": "ingest_metrics",
            "why": f"{item['window']} closed with no observation recorded",
            "content_id": item["content_id"],
            "command": f"python scripts/x_daily.py metrics --project {state['project']} "
                       f"--id {item['content_id']} --age-window {item['window']}",
        }
    if state["discovery"]["available"]:
        return {"action": "discover", "why": "no drafts or owed metrics; find a topic",
                "command": f"python scripts/x_daily.py discover --project {state['project']}"}
    return {
        "action": "start_topic",
        "why": "nothing in flight; start a subject",
        "command": f"python scripts/x_post.py {state['project']} --new --id <new-id> "
                   "--topic <topic>",
    }


def _discovery(repo_root: Optional[Path], editorial_dir: Optional[Path]) -> Dict[str, Any]:
    """Compose the existing editorial planner when a workspace is available."""
    if editorial_dir is None:
        return {"available": False,
                "reason": "NO_EDITORIAL_WORKSPACE",
                "note": "pass editorial_dir to compose scripts/editorial_ops.plan"}
    directory = Path(editorial_dir)
    if not directory.is_dir():
        return {"available": False, "reason": "EDITORIAL_WORKSPACE_MISSING",
                "path": str(directory)}
    try:
        plan = _load_editorial_ops().plan(directory)
    except Exception as exc:  # planner is advisory; a failure is reported, not raised
        return {"available": False, "reason": "EDITORIAL_PLAN_FAILED",
                "detail": f"{type(exc).__name__}: {exc}"}
    queue = plan.get("queue") or []
    return {
        "available": True,
        "workspace": str(directory),
        "publish_authorized": bool(plan.get("publish_authorized")),
        "external_action": plan.get("external_action"),
        "queue": queue,
        "count": len(queue),
    }


def _load_editorial_ops():
    """Import the existing planner without shadowing ``contentops.publish``."""
    import importlib.util

    path = _root(None) / "scripts" / "editorial_ops.py"
    if not path.is_file():
        raise FileNotFoundError(str(path))
    spec = importlib.util.spec_from_file_location("_x_daily_editorial_ops", path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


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
        "drafts": drafts["by_verdict"],
        "draft_grades": drafts["grades"],
        "pending_publish_url": _pending_publish_urls(root, project_path, account),
        "metrics": _pending_metrics(root, project_path, moment),
        "discovery": _discovery(root, editorial_dir),
    }
    state["next_action"] = _next_action(state)
    return state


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
    path = project_path / "posts" / f"{content_id}.json"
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
        "written_to": str(path),
        "publish_authorized": False,
        "production_ready": False,
    }
