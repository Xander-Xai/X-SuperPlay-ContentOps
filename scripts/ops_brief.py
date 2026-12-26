#!/usr/bin/env python3
"""One screen for the day's operations: what needs a decision, and what next.

The operator should not have to remember six CLIs and four paths to learn, on a
given morning, what to do. This reads only what already exists -- the editorial
plan, each project's receipts, the platform registry, the last hotspot capture --
and prints a single briefing with the next action per item. It never approves,
never publishes, never bills, and never invents a status.

Usage:
    python scripts/ops_brief.py                 # today, text
    python scripts/ops_brief.py --html out.html # also write a static page
    python scripts/ops_brief.py --data-dir <dir> --projects <dir>

Exit codes: 0 briefing printed; 2 a required input directory is unreadable.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

DEFAULT_DATA = ROOT / ".local" / "editorial-ops"
DEFAULT_PROJECTS = ROOT / "projects"


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None


def _editorial_queue(data_dir: Path) -> Dict[str, Any]:
    """Reuse the planner; never recompute its rules here."""
    plan_file = data_dir / "editorial-plan.json"
    report = _read_json(plan_file)
    if report is None:
        try:
            import editorial_ops as ops  # noqa: WPS433
            report = ops.plan(data_dir)
        except Exception as exc:  # noqa: BLE001 - reported, not raised
            return {"state": "UNAVAILABLE", "detail": str(exc), "queue": []}
    queue = report.get("queue") or []
    by_decision: Counter = Counter(item.get("decision") for item in queue)
    due = {}
    for item in queue:
        due.setdefault(item.get("planned_date"), 0)
        due[item["planned_date"]] += 1
    return {"state": "OK", "queue": queue, "by_decision": dict(by_decision),
            "calendar": dict(sorted(due.items()))}


def _graphic_stage(receipts: Path) -> tuple[str, str]:
    """Check the local output pair, not current rights or production approval."""
    from contentops.graphic.package import PACKAGE_SCHEMA

    if (receipts.parent / "bundle.json").is_file():
        from contentops.workflow.graphic_studio import status
        step = status(project=receipts.parent)["next_action"]
        return step["action"].upper(), step["why"]
    package = _read_json(receipts / "graphic-package.json")
    try:
        preview = (receipts / "graphic-preview.md").read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError):
        preview = []
    if (isinstance(package, dict) and package.get("schema") == PACKAGE_SCHEMA
            and package.get("status") == "AWAITING_MANUAL_REVIEW"
            and isinstance(package.get("title"), str) and package["title"].strip()
            and preview and preview[0] == "# " + package["title"]):
        return "AWAITING_REVIEW", "open the local graphic preview; validity and rights must still be checked"
    return "GRAPHIC_REVIEW_INCOMPLETE", "inspect or rebuild the local graphic package and preview"


def _project_stage(project: Path, metrics_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Use the same current video authority as the adaptation index and CLI."""
    receipts = project / "receipts"
    final = project / "final"
    has_graphic = (project / "graphic-input.json").is_file() or any((receipts / f).exists()
                      for f in ("bundle-handoff-graphic_text.json", "graphic-package.json", "graphic-preview.md"))
    from contentops.accounts import read_project_config
    from contentops.platforms.adaptation import is_video_slot_project, plan
    try:
        config = read_project_config(project)
    except (OSError, ValueError, TypeError, RuntimeError):
        config = {}
    slot = is_video_slot_project(project, config)
    if not slot and (receipts / "platform-adaptation.json").is_file():
        try:
            adaptation = plan(project, repo_root=ROOT)
            slots = adaptation.get("video_slots") or {}
            if slots:
                return {"project":project.name,"stage":"VIDEO_MOTHER","slot_count":len(slots),
                        "next":"查看各独立平台项目的唯一当前状态；母项目不直接代替子槽交付"}
        except (OSError, ValueError, TypeError):
            pass
    has_video = slot or any((receipts / name).exists() for name in (
        "produce-video.json", "m5-run.json", "video-delivery.json", "human-review.json"))
    has_video = has_video or (final.is_dir() and any(final.glob("*.mp4")))
    if has_video and (slot or not has_graphic):
        from contentops.platforms.video_delivery_ops.inspect import inspect_video_status
        current = inspect_video_status(project, metrics_dir=metrics_dir)
        return {"project":project.name, "stage":current.get("workflow_stage","BLOCKED"),
                "next":current.get("next","核查当前视频阻断"), "kind":"VIDEO",
                "account":current.get("account"), "platform_ids":current.get("platform_ids", []),
                "reason": current.get("reason"), "local_handoff_ready":current.get("local_handoff_ready",False),
                "publication": [{"platform_id":x["platform_id"],"state":x["publication"]["state"],
                                 "live_verified":x["publication"]["live_verified"],
                                 **{key: x["publication"][key] for key in ("url", "published_at")
                                    if key in x["publication"]},
                                 "metrics":x["metrics"]["state"],"windows":x["metrics"].get("windows",{})}
                                for x in current.get("targets",[])],
                "publish_authorized":False}
    if has_graphic:
        stage, next_action = _graphic_stage(receipts)
        return {"project": project.name, "stage": stage, "next": next_action}
    # A metrics file by itself neither identifies a video nor proves publication.
    return {"project": project.name, "stage": "UNKNOWN", "next": "check project layout"}


def _projects(root: Path, limit: int = 40, metrics_dir: Optional[Path] = None) -> List[Dict[str, Any]]:
    from contentops.easel.path_safety import is_linklike
    from contentops.paths import workspace_root
    roots = [root / "_local", root] if root.name == "projects" else [root]
    if root.resolve() == DEFAULT_PROJECTS.resolve():
        roots.insert(0, workspace_root(ROOT))
    seen = set()
    out = []
    for directory in roots:
        if is_linklike(directory) or not directory.is_dir():
            continue
        for child in sorted(directory.iterdir()):
            if (is_linklike(child) or not child.is_dir() or child.name.startswith("_")
                    or not (child / "receipts").is_dir() or child.resolve() in seen):
                continue
            seen.add(child.resolve())
            out.append(_project_stage(child, metrics_dir))
            if len(out) >= limit:
                return out
    return out


def _platforms() -> Dict[str, int]:
    data = _read_json(ROOT / "config" / "registry" / "platforms.json") or {}
    return dict(Counter(str(p.get("status")) for p in (data.get("platforms") or [])))


def _latest_hotspots() -> Dict[str, Any]:
    log = ROOT / ".local" / "content-router" / "observation" / "daily.jsonl"
    if not log.is_file():
        return {"state": "NONE", "detail": "no local hotspot capture yet"}
    last = None
    try:
        for line in log.read_text(encoding="utf-8").splitlines():
            if line.strip():
                last = json.loads(line)
    except (OSError, ValueError):
        return {"state": "UNREADABLE", "detail": str(log)}
    if not last:
        return {"state": "EMPTY"}
    return {"state": "OK", "observed_at": last.get("observed_at") or last.get("date"),
            "fetched": last.get("fetched"), "source": last.get("adapter") or last.get("source")}


def _channel_health() -> Dict[str, Any]:
    """Read-only local readiness of all 7 graphic channels (no network, no secrets)."""
    try:
        from contentops.platforms import channel_health  # noqa: WPS433

        report = channel_health.inspect_channels(root=ROOT)
    except Exception as exc:  # noqa: BLE001 - reported, not raised
        return {"state": "UNAVAILABLE", "detail": str(exc)}
    return {"state": "OK", **report}


def _channel_health_line(brief: Dict[str, Any]) -> str:
    health = brief.get("channel_health") or {}
    if health.get("state") != "OK":
        detail = str(health.get("detail") or "").strip()
        return f"[通道健康] {health.get('state', 'UNAVAILABLE')}" + (f" · {detail}" if detail else "")
    summary = health.get("summary") or {}
    total = summary.get("total", 0)
    ready = summary.get("ready_local", 0)
    fresh = "true" if summary.get("rules_fresh") else "false"
    live = "true" if health.get("live_login_verified") else "false"
    return (f"[通道健康] ready_local={ready}/{total} · rules_fresh={fresh}"
            f" · live_login_verified={live}")


_GRAPHIC_STAGE_ACTIONS = (
    ("AWAITING_COPY_REVIEW", "人工审稿：复核并签署 copy_review"),
    ("CONFIRM_HANDOFF_VERSION", "核对交付回执与 copy_sha256 后确认交接"),
    ("AWAITING_MANUAL_PUBLICATION", "人工发布并按平台登记链接回执"),
    ("AWAITING_METRICS_REVIEW", "复核 T+24H/T+72H/T+7D 指标窗口"),
)
_GRAPHIC_STAGE_ACTION_MAP = dict(_GRAPHIC_STAGE_ACTIONS)


def _graphic_todos(matrix: Any) -> List[str]:
    """Group pending human steps from distribution warnings and workflow stages."""
    if not isinstance(matrix, dict) or matrix.get("state") != "OK":
        return []
    todos: List[str] = []
    distribution = matrix.get("distribution") if isinstance(matrix.get("distribution"), dict) else {}
    warnings = list(distribution.get("warnings") or matrix.get("distribution_warnings") or [])
    for warning in warnings:
        todos.append(f"[今日待办] 首发/分发提醒：{warning}")
    by_stage: Dict[str, List[str]] = {}
    for row in matrix.get("targets") or []:
        if not isinstance(row, dict):
            continue
        workflow = row.get("workflow") if isinstance(row.get("workflow"), dict) else {}
        stage = str(workflow.get("stage") or "")
        if stage in _GRAPHIC_STAGE_ACTION_MAP:
            by_stage.setdefault(stage, []).append(f"{row.get('platform')}/{row.get('account')}")
    for stage, action in _GRAPHIC_STAGE_ACTIONS:
        items = by_stage.get(stage) or []
        if not items:
            continue
        shown = ", ".join(items[:4]) + (f" 等{len(items)}项" if len(items) > 4 else "")
        todos.append(f"[今日待办] {stage} ×{len(items)}: {shown} — {action}")
    return todos


def _graphic_matrix(manifest=None, metrics_dir=None, feedback_dir=None) -> Dict[str, Any]:
    """Read-only summary of the 7-platform x 2-account graphic daily planner."""
    if manifest is None:
        return {"state": "MANIFEST_REQUIRED", "detail": "用 --graphic-manifest 指定本批清单"}
    try:
        import graphic_daily
        import graphic_operations
        import platform_learning_loop
        from contentops.workflow import shared_copy

        batch = graphic_daily.plan(ROOT, shared_copy.document(graphic_daily.private_path(ROOT, manifest)))
        rows = batch["targets"]
        operations = graphic_operations.load_report(
            batch, metrics_dir or platform_learning_loop.DEFAULT_DATA, feedback_dir,
            datetime.now(timezone.utc).isoformat(), root=ROOT,
        )
    except (ValueError, OSError, KeyError, TypeError, ImportError) as exc:
        return {"state": "UNAVAILABLE", "detail": str(exc)}
    ready = sum(1 for row in rows if row.get("status") == "READY_TO_BUILD")
    distribution = batch.get("distribution") if isinstance(batch.get("distribution"), dict) else {}
    return {
        "state": "OK",
        "total": len(rows),
        "ready": ready,
        "blocked": sum(row["status"] == "BLOCKED" for row in rows),
        "skipped": sum(row["status"] == "SKIPPED" for row in rows),
        "day": batch["day"],
        "targets": operations["targets"],
        "workflow_counts": operations["workflow_counts"],
        "batch_complete": operations["batch_complete"],
        "missing_inputs": operations["missing_inputs"],
        "distribution": distribution,
        "distribution_warnings": list(distribution.get("warnings") or []),
    }


def _style_samples_summary() -> Dict[str, Any]:
    """Count personal expression samples per graphic account."""
    try:
        from contentops.workflow import style_samples  # noqa: WPS433
    except Exception as exc:  # noqa: BLE001
        return {"state": "UNAVAILABLE", "detail": str(exc), "accounts": {}}
    accounts: Dict[str, Any] = {}
    for slug in ("x-superplay-1024", "x-superplay-future-intelligence"):
        doc = style_samples.load_style_samples(slug, root=ROOT)
        samples = doc.get("samples") or {}
        positive = sum(len(samples.get(cat) or []) for cat in ("openings", "pitfalls", "verdicts"))
        accounts[slug] = {
            "positive_samples": positive,
            "banned_tones": len(samples.get("banned_tones") or []),
        }
    return {"state": "OK", "accounts": accounts}


def build(data_dir: Path, projects_root: Path, *, graphic_manifest=None,
          graphic_metrics_dir=None, graphic_feedback_dir=None, video_metrics_dir=None) -> Dict[str, Any]:
    return {
        "schema": "contentops.ops-brief/v1",
        "date": date.today().isoformat(),
        "editorial": _editorial_queue(data_dir),
        "projects": _projects(projects_root, metrics_dir=video_metrics_dir),
        "platforms": _platforms(),
        "graphic_matrix": _graphic_matrix(graphic_manifest, graphic_metrics_dir, graphic_feedback_dir),
        "channel_health": _channel_health(),
        "style_samples": _style_samples_summary(),
        "hotspots": _latest_hotspots(),
        "external_action": "none",
        "publish_authorized": False,
    }


def _next_steps(brief: Dict[str, Any]) -> List[str]:
    steps = []
    ed = brief["editorial"]
    for decision, hint in (("NEEDS_SCORING", "score it: editorial_ops score --candidate <id> ..."),
                           ("NEEDS_EVIDENCE", "add a source_url, then score"),
                           ("CANDIDATE", "research + copy review, then make_content.py")):
        items = [q for q in ed.get("queue", []) if q.get("decision") == decision]
        for item in items[:3]:
            steps.append(f"[{decision}] {item.get('topic')} — {hint}")
    for project in brief["projects"]:
        if project.get("kind") == "VIDEO" or project["stage"] in (
                "AWAITING_REVIEW", "GRAPHIC_REVIEW_INCOMPLETE", "RENDERED", "APPROVED"):
            steps.append(f"[{project['stage']}] {project['project']} — {project['next']}")
    for todo in _graphic_todos(brief.get("graphic_matrix") or {}):
        steps.append(todo)
    if brief["hotspots"].get("state") != "OK":
        steps.append(f"[HOTSPOTS] {brief['hotspots'].get('state')} — run router_schedule or content_route")
    style = brief.get("style_samples") or {}
    if style.get("state") == "OK":
        empty_accounts = [
            slug for slug, counts in (style.get("accounts") or {}).items()
            if counts.get("positive_samples", 0) == 0
        ]
        if empty_accounts:
            steps.append(
                f"[STYLE] {', '.join(empty_accounts)} has 0 personal samples — "
                "run collect_style_sample.py add to reduce AI flavor"
            )
    if not steps:
        steps.append("nothing waiting: import hotspots or create a topic with editorial_ops quick-create")
    return steps


def _video_publication_line(project: Dict[str, Any]) -> str:
    return " · ".join(f"{row['platform_id']} {row['state']}" for row in project.get("publication", []))


def render_text(brief: Dict[str, Any]) -> str:
    ed = brief["editorial"]
    lines = [f"=== ContentOps 今日运营简报 · {brief['date']} ===", ""]
    if ed.get("state") == "UNAVAILABLE":
        lines.append(f"[选题] 无法读取账本：{ed.get('detail')}")
    else:
        counts = ed.get("by_decision") or {}
        lines.append("[选题] " + (" · ".join(f"{k}={v}" for k, v in sorted(counts.items())) or "空"))
        for item in ed.get("queue", [])[:5]:
            lines.append(f"  - {item.get('decision'):<16} {item.get('topic')}  ({item.get('next_gate')})")
        if ed.get("calendar"):
            lines.append("[排期] " + " · ".join(f"{d}:{n}" for d, n in ed["calendar"].items()))
    projects = brief["projects"]
    lines.append(f"[项目] {len(projects)} 个")
    for project in projects[:10]:
        lines.append(f"  - {project['project']:<34} {project['stage']:<16} next: {project['next']}")
        publication = _video_publication_line(project)
        if publication:
            lines.append(f"    发布记录 {publication}")
    lines.append("[平台] " + " · ".join(f"{k}={v}" for k, v in sorted(brief["platforms"].items())))
    lines.append(_channel_health_line(brief))
    lines.extend(_graphic_lines(brief["graphic_matrix"]))
    style = brief.get("style_samples") or {}
    if style.get("state") == "OK":
        summary = " · ".join(
            f"{slug}: {counts.get('positive_samples', 0)} 条语料/{counts.get('banned_tones', 0)} 条禁用词"
            for slug, counts in sorted((style.get("accounts") or {}).items())
        )
        lines.append(f"[语感样本] {summary}")
    hot = brief["hotspots"]
    if hot.get("state") == "OK":
        lines.append(f"[热点] 最新采集 {hot.get('observed_at')} · {hot.get('fetched')} 条 · {hot.get('source')}")
    else:
        lines.append(f"[热点] {hot.get('state')} · {hot.get('detail', '')}")
    lines.append("")
    lines.append("[下一步]")
    for i, step in enumerate(_next_steps(brief), 1):
        lines.append(f"  {i}. {step}")
    lines.append("")
    lines.append("（只读简报：不审批、不发布、不产生付费调用）")
    return "\n".join(lines)


def _graphic_lines(matrix):
    if matrix["state"] != "OK":
        return [f"[图文矩阵] {matrix['state']} · {matrix['detail']}"]
    summary = (f"[图文矩阵] {matrix['day']} · {matrix['total']} 个目标"
               f" · 计划就绪 {matrix['ready']} · 阻断 {matrix['blocked']} · 跳过 {matrix['skipped']}")
    return [summary, *(["  缺少运营输入 · " + ", ".join(matrix["missing_inputs"])]
                      if matrix["missing_inputs"] else []), *(
        f"  - {row['platform']} / {row['account']}: {row['workflow']['stage']}"
        + (f" · {', '.join(row['workflow']['reasons'])}" if row["workflow"]["reasons"] else "")
        for row in matrix["targets"]
    ), *_graphic_todos(matrix)]


def render_html(brief: Dict[str, Any]) -> str:
    from html import escape
    rows = "".join(
        f"<tr><td>{escape(p['project'])}</td><td>{escape(p['stage'])}</td>"
        f"<td>{escape(_video_publication_line(p))}</td>"
        f"<td>{escape(p['next'])}</td></tr>" for p in brief["projects"])
    steps = "".join(f"<li>{escape(s)}</li>" for s in _next_steps(brief))
    channel_health = escape(_channel_health_line(brief))
    graphic = escape("\n".join(_graphic_lines(brief["graphic_matrix"])))
    qrows = "".join(
        f"<tr><td>{escape(str(q.get('topic')))}</td><td>{escape(str(q.get('decision')))}</td>"
        f"<td>{escape(str(q.get('next_gate')))}</td></tr>"
        for q in brief["editorial"].get("queue", []))
    return f"""<!DOCTYPE html><html lang="zh-CN"><meta charset="utf-8">
<title>ContentOps 今日运营简报 {escape(brief['date'])}</title>
<style>body{{font:15px system-ui;margin:2rem;color:#202b31;background:#f7f9fc}}
h1{{font-size:22px}}table{{border-collapse:collapse;width:100%;background:#fff;margin:.6rem 0}}
td,th{{padding:.55rem;border:1px solid #dde3ea;text-align:left}}th{{background:#eef2f7}}</style>
<h1>ContentOps 今日运营简报 · {escape(brief['date'])}</h1>
<p>只读总览：不审批、不发布、不产生付费调用。</p>
<h2>选题队列</h2><table><tr><th>Topic</th><th>Decision</th><th>Next</th></tr>{qrows}</table>
<h2>项目阶段</h2><table><tr><th>项目</th><th>阶段</th><th>视频发布记录</th><th>下一步</th></tr>{rows}</table>
<h2>通道健康</h2><p>{channel_health}</p>
<h2>图文目标</h2><pre>{graphic}</pre>
<h2>下一步</h2><ol>{steps}</ol></html>"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only daily operations briefing")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--projects", type=Path, default=DEFAULT_PROJECTS)
    parser.add_argument("--graphic-manifest", help="daily manifest under projects/_local")
    parser.add_argument("--graphic-metrics-dir", type=Path)
    parser.add_argument("--graphic-feedback-dir", type=Path)
    parser.add_argument("--video-metrics-dir", type=Path, help="explicit authorized same-age video metrics directory")
    parser.add_argument("--html", default="", help="also write a static html page")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass
    brief = build(args.data_dir, args.projects, graphic_manifest=args.graphic_manifest,
                  graphic_metrics_dir=args.graphic_metrics_dir, graphic_feedback_dir=args.graphic_feedback_dir,
                  video_metrics_dir=args.video_metrics_dir)
    if args.json:
        print(json.dumps(brief, ensure_ascii=False, indent=2))
    else:
        print(render_text(brief))
    if args.html:
        Path(args.html).write_text(render_html(brief), encoding="utf-8")
        print(f"\nHTML: {args.html}", file=sys.stderr)
    return 2 if args.graphic_manifest and brief["graphic_matrix"]["state"] != "OK" else 0


if __name__ == "__main__":
    sys.exit(main())
