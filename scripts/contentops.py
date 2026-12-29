#!/usr/bin/env python3
"""Unified read-only creator guide CLI for X-SuperPlay ContentOps.

One guided entry point for the repository's production scripts. It either
delegates to an existing script or inspects local project files/receipts and
prints the exact next canonical command. It never creates files, never writes
receipts, never approves a human gate, never publishes and never calls a paid
provider.

Usage
-----
    python scripts/contentops.py doctor [doctor args...]
    python scripts/contentops.py matrix [platform_matrix args...]
    python scripts/contentops.py status [--json]
    python scripts/contentops.py next --project projects/<slug> [--track auto|graphic|video] [--json]
    python scripts/contentops.py ops [--view brief|dual] [ops args...]

`next` never auto-approves: a human review, copy sign-off, creator grill or
research receipt is only ever reported as present when a named human already
signed it. `publish_authorized` and `production_ready` are always false.

Exit codes: 0 ok, 2 usage or missing project input, 1 unexpected error.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))


# ---------------------------------------------------------------------------
# Package-shadow guard
# ---------------------------------------------------------------------------
# This entry point lives at ``scripts/contentops.py`` (per Issue #539), while
# the business-logic package lives at ``src/contentops/``. Many scripts and
# tests put ``scripts/`` before ``src/`` on ``sys.path``, so ``import
# contentops`` would otherwise resolve to this file as a plain module and break
# ``from contentops... import ...`` everywhere. When this file is imported under
# the name ``contentops`` (never when run as ``python scripts/contentops.py``),
# hand the name back to the real ``src/contentops`` package.
if __name__ != "__main__" and __name__ == "contentops":
    _src_init = Path(__file__).resolve().parents[1] / "src" / "contentops" / "__init__.py"
    if _src_init.is_file():
        import importlib.util as _importlib_util

        _real_spec = _importlib_util.spec_from_file_location(
            "contentops",
            _src_init,
            submodule_search_locations=[str(_src_init.parent)],
        )
        if _real_spec is not None and _real_spec.loader is not None:
            _real_module = _importlib_util.module_from_spec(_real_spec)
            sys.modules["contentops"] = _real_module
            _real_spec.loader.exec_module(_real_module)

import console_io  # noqa: E402
from process_utils import hidden_run, python_executable  # noqa: E402

DELIVER_SCRIPTS = {
    "wechat_article": "gzh_deliver.py",
    "gzh": "gzh_deliver.py",
    "zhihu": "zhihu_deliver.py",
    "juejin": "juejin_deliver.py",
    "csdn": "csdn_deliver.py",
    "toutiao": "toutiao_deliver.py",
    "weibo": "weibo_deliver.py",
    "x": "x_deliver.py",
}

DELIVERY_GLOBS = (
    "receipts/*deliver*.json",
    "receipts/*deliver*.md",
    "receipts/*delivery*.json",
    "receipts/*delivery*.md",
    "receipts/batch-delivery-receipt.json",
    "batch-delivery-receipt.json",
    "deliveries/*/*deliver*.json",
    "deliveries/*/*delivery*.json",
)

NON_DELIVERY_RECEIPTS = {"delivery-copy-review.json", "batch-review.json"}

STATUS_ORDER = ("PRODUCTION_ACCEPTED", "PILOT_READY", "TESTED", "INTEGRATED", "PLANNED")


# ---------------------------------------------------------------------------
# delegation
# ---------------------------------------------------------------------------

def _delegate(script_name: str, args: List[str]) -> int:
    script = ROOT / "scripts" / script_name
    proc = hidden_run(
        [python_executable(), str(script), *args],
        cwd=str(ROOT),
        timeout=300,
    )
    if proc.stdout:
        console_io.emit_text(proc.stdout.rstrip("\n"))
    if proc.stderr:
        console_io.emit_text(proc.stderr.rstrip("\n"), stream=sys.stderr)
    return int(proc.returncode)


def _cmd_ops(args: List[str]) -> int:
    view = "brief"
    passthrough: List[str] = []
    index = 0
    while index < len(args):
        token = args[index]
        if token == "--view" and index + 1 < len(args):
            view = args[index + 1]
            index += 2
            continue
        if token.startswith("--view="):
            view = token.split("=", 1)[1]
            index += 1
            continue
        passthrough.append(token)
        index += 1
    if view not in ("brief", "dual"):
        console_io.emit_text(
            f"error: --view must be 'brief' or 'dual' (got {view!r})", stream=sys.stderr)
        return 2
    script = "dual_draft_view.py" if view == "dual" else "ops_brief.py"
    return _delegate(script, passthrough)


# ---------------------------------------------------------------------------
# status (offline, read-only)
# ---------------------------------------------------------------------------

def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _module_available(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def _registry_summary(root: Path) -> Dict[str, Any]:
    payload = _read_json(root / "config" / "registry" / "platforms.json") or {}
    rows = [row for row in payload.get("platforms") or [] if isinstance(row, dict)]
    counts = Counter(str(row.get("status") or "UNKNOWN") for row in rows)
    summary = " / ".join(f"{counts[name]} {name}" for name in STATUS_ORDER if counts.get(name))
    return {
        "total": len(rows),
        "by_status": {key: counts[key] for key in sorted(counts)},
        "summary": summary,
        "integrated": sorted(str(r.get("platform_id")) for r in rows if r.get("status") == "INTEGRATED"),
        "planned": sorted(str(r.get("platform_id")) for r in rows if r.get("status") == "PLANNED"),
    }


def _graphic_routes(root: Path) -> List[Dict[str, Any]]:
    from contentops.platforms import graphic_specs, registry

    wanted = list(graphic_specs.platform_ids())
    by_id: Dict[str, Dict[str, Any]] = {}
    for route in registry.workflow_routes(root):
        platform_id = route.get("platform_id")
        if platform_id not in wanted:
            continue
        commands = route.get("commands") or []
        primary = next(
            (str(c.get("script")) for c in commands if c.get("role") == "primary"), None)
        by_id[platform_id] = {
            "platform_id": platform_id,
            "status": route.get("status"),
            "publish_mode": route.get("publish_mode"),
            "connected": bool(route.get("connected")),
            "primary_script": primary,
            "commands": [str(c.get("script")) for c in commands if c.get("script")],
            "publish_authorized": False,
            "production_ready": False,
        }
    return [by_id[platform_id] for platform_id in wanted if platform_id in by_id]


def _local_health(root: Path) -> Dict[str, Any]:
    from contentops.platforms import graphic_specs

    packages = {
        "Pillow": "PIL",
        "PyYAML": "yaml",
        "pyJianYingDraft": "pyJianYingDraft",
        "pytest": "pytest",
        "playwright": "playwright",
    }
    dependencies = {name: _module_available(module) for name, module in packages.items()}
    scripts = (
        "doctor.py", "platform_matrix.py", "preresearch.py", "creator_grill.py",
        "copy_review.py", "publish_backfill.py", "ops_brief.py", "dual_draft_view.py",
        "diagnostic_bundle.py", "draft_attempts.py", "paid_lease.py",
        "gzh_m1_readiness.py",
    )
    scripts_present = {name: (root / "scripts" / name).is_file() for name in scripts}
    delivery_scripts = {
        platform_id: {
            "script": script,
            "present": (root / "scripts" / script).is_file(),
        }
        for platform_id, script in graphic_specs.GRAPHIC_DELIVERY_SCRIPTS.items()
    }
    channel_health: Dict[str, Any] = {"state": "UNAVAILABLE"}
    try:
        from contentops.platforms import channel_health as health_mod

        report = health_mod.inspect_channels(root=root)
        channel_health = {
            "state": "OK",
            "summary": report.get("summary"),
            "live_login_verified": bool(report.get("live_login_verified")),
            "note": "local prerequisites only; no login probe",
        }
    except Exception as exc:  # noqa: BLE001 - health is reported, never raised
        channel_health = {"state": "UNAVAILABLE", "detail": type(exc).__name__}
    python_ok = sys.version_info >= (3, 10)
    core_ok = all(dependencies.get(name) for name in ("Pillow", "PyYAML"))
    return {
        "python_version": ".".join(str(part) for part in sys.version_info[:3]),
        "python_ok": python_ok,
        "dependencies": dependencies,
        "core_dependencies_ok": core_ok,
        "scripts_present": scripts_present,
        "delivery_scripts": delivery_scripts,
        "channel_health": channel_health,
        "ok": python_ok and core_ok and all(scripts_present.values()),
    }


def _dual_draft_summary() -> Dict[str, Any]:
    try:
        from contentops.platforms import dual_draft_view

        view = dual_draft_view.build_dual_draft_view()
    except Exception as exc:  # noqa: BLE001 - reported, never raised
        return {"state": "UNAVAILABLE", "detail": type(exc).__name__}
    return {
        "state": "OK",
        "read_only": bool(view.get("read_only", True)),
        "network_called": bool(view.get("network_called", False)),
        "summary": view.get("summary"),
    }


def build_status(root: Path = ROOT) -> Dict[str, Any]:
    return {
        "schema": "contentops.status/v1",
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "offline": True,
        "network_used": False,
        "credentials_read": False,
        "registry": _registry_summary(root),
        "graphic_routes": _graphic_routes(root),
        "local_health": _local_health(root),
        "dual_draft_view": _dual_draft_summary(),
        "production_ready": False,
        "publish_authorized": False,
        "note": "Offline read-only summary. No network call, no credential read, no approval.",
    }


def _render_status(payload: Dict[str, Any]) -> str:
    registry = payload["registry"]
    lines = [
        "ContentOps offline status (read-only; no network, no credential reads)",
        f"registry   {registry['total']} rows — {registry['summary']}",
        "graphic    " + ", ".join(row["platform_id"] for row in payload["graphic_routes"]),
    ]
    health = payload["local_health"]
    lines.append(
        f"local      python={health['python_ok']} core_deps={health['core_dependencies_ok']} "
        f"scripts_ok={all(health['scripts_present'].values())}")
    dual = payload["dual_draft_view"]
    summary = (dual.get("summary") or {}) if dual.get("state") == "OK" else {}
    lines.append(
        f"dual-draft state={dual.get('state')} rows={summary.get('total', 0)} "
        f"conflicts={summary.get('conflicts', 0)}")
    lines.append("next       python scripts/contentops.py next --project projects/<slug>")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# next (strictly read-only stage detector)
# ---------------------------------------------------------------------------

def _display_project(project: Path) -> str:
    try:
        return project.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return str(project)


def _resolve_project(value: str) -> Path:
    raw = Path(value).expanduser()
    if not raw.is_absolute():
        raw = ROOT / raw
    return raw.resolve()


def _resolve_track(project: Path, requested: str) -> str:
    if requested in ("graphic", "video"):
        return requested
    intent = _read_json(project / "00_preresearch" / "content-intent.json")
    if isinstance(intent, dict):
        pipeline = str(intent.get("target_pipeline") or "").upper()
        if pipeline in ("TEXT_ARTICLE", "GRAPHIC_TEXT"):
            return "graphic"
        if pipeline == "VIDEO":
            return "video"
    if any((project / name).exists() for name in (
        "brief.json", "article.md", "weibo-post.json", "graphic-input.json", "draft.md",
        "receipts/graphic-package.json", "receipts/graphic-preview.md",
        "receipts/bundle-handoff-graphic_text.json",
    )):
        return "graphic"
    for folder in ("posts", "longform"):
        directory = project / folder
        if directory.is_dir() and any(directory.glob("*.json")):
            return "graphic"
    script = project / "script"
    if script.is_dir() and any(path.is_file() for path in script.iterdir()):
        return "video"
    if (project / "project.yaml").is_file() or (project / "final").is_dir():
        return "video"
    return "unknown"


def _graphic_platform(project: Path) -> str:
    brief = _read_json(project / "brief.json")
    if isinstance(brief, dict):
        platform = str(brief.get("platform") or "").strip().lower()
        if platform:
            return platform
    if (project / "weibo-post.json").is_file():
        return "weibo"
    for folder in ("posts", "longform"):
        directory = project / folder
        if directory.is_dir() and any(directory.glob("*.json")):
            return "x"
    return ""


def _graphic_content_id(project: Path) -> str:
    brief = _read_json(project / "brief.json") or {}
    content_id = str(brief.get("content_id") or "").strip()
    if content_id:
        return content_id
    for folder in ("posts", "longform"):
        directory = project / folder
        if directory.is_dir():
            files = sorted(directory.glob("*.json"))
            if files:
                return files[0].stem
    return ""


def _is_graphic_package_project(project: Path) -> bool:
    return (project / "graphic-input.json").is_file() or (project / "draft.md").is_file()


def _delivery_receipts(project: Path) -> List[Path]:
    found: Dict[Path, None] = {}
    for pattern in DELIVERY_GLOBS:
        try:
            matches = project.glob(pattern)
        except (OSError, ValueError):
            continue
        for path in matches:
            if not path.is_file() or path.name in NON_DELIVERY_RECEIPTS:
                continue
            found[path] = None
    return sorted(found)


def _video_production_present(project: Path) -> bool:
    for relative in (
        "receipts/make-content.json",
        "receipts/produce-video.json",
        "receipts/m5-run.json",
        "receipts/compose.json",
    ):
        if (project / relative).is_file():
            return True
    final = project / "final"
    return final.is_dir() and any(final.glob("*.mp4"))


def _qc_state(project: Path) -> Dict[str, Any]:
    receipts = project / "receipts"
    if not receipts.is_dir():
        return {"ok": False, "state": "MISSING", "receipts": []}
    reports = sorted(receipts.glob("qc-report*.json"))
    names = [path.relative_to(project).as_posix() for path in reports]
    if not reports:
        return {"ok": False, "state": "MISSING", "receipts": []}
    last_state = "UNREADABLE"
    for path in reports:
        document = _read_json(path)
        overall = str((document or {}).get("overall") or "").upper()
        if overall == "PASS":
            return {"ok": True, "state": "PASS", "receipt": path.relative_to(project).as_posix(),
                    "receipts": names}
        if overall:
            last_state = overall
    return {"ok": False, "state": last_state, "receipts": names}


def _human_review_state(project: Path) -> Dict[str, Any]:
    document = _read_json(project / "receipts" / "human-review.json")
    if document is None:
        return {"ok": False, "state": "MISSING",
                "detail": "receipts/human-review.json is missing"}
    decision = str(document.get("decision") or "").upper()
    reviewer = str(document.get("reviewer") or "").strip()
    state = str(document.get("state") or "").upper()
    if decision in {"APPROVE", "APPROVED"} and reviewer:
        return {"ok": True, "state": state or "APPROVED",
                "detail": f"signed by {reviewer}"}
    return {"ok": False, "state": state or "PENDING_HUMAN_REVIEW",
            "detail": "a named human must fill receipts/human-review.json after watching the video"}


def _backfill_receipts(project: Path) -> List[Path]:
    found: Dict[Path, None] = {}
    receipts = project / "receipts"
    if receipts.is_dir():
        for pattern in ("publish-backfill*.json", "publish_backfill*.json"):
            for path in receipts.glob(pattern):
                if path.is_file():
                    found[path] = None
        nested = receipts / "publish_backfill"
        if nested.is_dir():
            for path in nested.glob("*.json"):
                if path.is_file():
                    found[path] = None
    for path in project.glob("publish-backfill*.json"):
        if path.is_file():
            found[path] = None
    return sorted(found)


def _safe_check(fn, *args, **kwargs) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    try:
        report = fn(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - fail closed and report, never crash next
        return None, f"{type(exc).__name__}: {exc}"
    if not isinstance(report, dict):
        return None, "check returned a non-object report"
    return report, None


def _preresearch_commands(state: str, label: str, report: Dict[str, Any]) -> Tuple[str, List[str], str]:
    detail = str(report.get("detail") or "")
    if state == "NOT_STARTED":
        command = f"python scripts/preresearch.py init --project {label}"
        return command, [
            command,
            f"python scripts/preresearch.py intent --project {label}",
        ], detail
    if state == "INCOMPLETE":
        problems = [str(item) for item in report.get("problems") or []]
        if any("content-intent.json" in item for item in problems):
            command = f"python scripts/preresearch.py intent --project {label}"
        else:
            command = f"python scripts/preresearch.py check --project {label}"
        return command, [command], detail or "; ".join(problems[:4])
    if state == "AWAITING_APPROVAL":
        command = (
            f'python scripts/preresearch.py approve --project {label} '
            '--reviewer <name> --opinion "<what you verified>" --confirm'
        )
        return command, [command], detail
    check = f"python scripts/preresearch.py check --project {label}"
    approve = (
        f'python scripts/preresearch.py approve --project {label} '
        '--reviewer <name> --opinion "<what you re-verified>" --confirm'
    )
    command = f"{check} && {approve}"
    return command, [command], detail


def _creator_grill_commands(status: str, label: str, report: Dict[str, Any]) -> Tuple[str, str]:
    blockers = "; ".join(str(item) for item in report.get("blockers") or [])
    detail = blockers or f"creator grill status: {status}"
    if status == "MISSING":
        command = f"python scripts/creator_grill.py init --project {label}"
    elif status == "INCOMPLETE":
        command = f"python scripts/creator_grill.py check --project {label}"
    else:
        command = (
            f'python scripts/creator_grill.py confirm --project {label} '
            '--reviewer <name> --opinion "<your own answers>" --confirm'
        )
    return command, detail


def _copy_review_gate(project: Path, track: str, research_sha: Optional[str]) -> Dict[str, Any]:
    from contentops.workflow import copy_review

    if track == "graphic" and not _is_graphic_package_project(project):
        gate, error = _safe_check(
            copy_review.delivery_review_status,
            project,
            research_sha256=research_sha,
            root=ROOT,
        )
        if gate is None:
            gate = {"ok": False, "state": "ERROR", "detail": error}
        gate["scope"] = "delivery"
        return gate
    gate, error = _safe_check(copy_review.status, project)
    if gate is None:
        gate = {"ok": False, "state": "ERROR", "detail": error}
    gate["scope"] = "package" if track == "graphic" else "video"
    return gate


def _copy_review_command(label: str, gate: Dict[str, Any]) -> str:
    if gate.get("scope") == "delivery":
        return (
            f'python scripts/copy_review.py {label} --delivery --approve '
            '--reviewer <name> --opinion "<what you decided>" --confirm'
        )
    return (
        f'python scripts/copy_review.py {label} --approve '
        '--reviewer <name> --opinion "<what you decided>" --confirm'
    )


def build_next(project: Path, requested_track: str = "auto") -> Dict[str, Any]:
    from contentops.workflow import creator_grill, preresearch

    label = _display_project(project)
    track = _resolve_track(project, requested_track)

    research, research_error = _safe_check(preresearch.check, project)
    if research is None:
        research = {"ok": False, "state": "ERROR", "detail": research_error, "problems": []}
    grill, grill_error = _safe_check(
        creator_grill.check_creator_grill, project, research_project=project)
    if grill is None:
        grill = {"ok": False, "status": "ERROR", "blockers": [grill_error]}
    copy_gate = _copy_review_gate(project, track, research.get("artifacts_sha256"))

    delivery_receipts = _delivery_receipts(project)
    production_present = _video_production_present(project)
    qc = _qc_state(project)
    human_review = _human_review_state(project)
    backfills = _backfill_receipts(project)

    graphic = track == "graphic"
    missing_gates: List[str] = []
    if not research.get("ok"):
        missing_gates.append("precopy-research")
    if not grill.get("ok"):
        missing_gates.append("creator-grill")
    if not copy_gate.get("ok"):
        missing_gates.append("copy-review")
    if graphic:
        if not delivery_receipts:
            missing_gates.append("delivery")
    else:
        if not production_present:
            missing_gates.append("produce")
        if not qc["ok"]:
            missing_gates.append("qc")
        if not human_review["ok"]:
            missing_gates.append("human-review")
    if not backfills:
        missing_gates.append("publish-backfill")

    stage = missing_gates[0] if missing_gates else "ops-review"
    next_commands: List[str] = []
    manual_action = ""

    if stage == "precopy-research":
        state = str(research.get("state") or "NOT_STARTED")
        command, next_commands, detail = _preresearch_commands(state, label, research)
    elif stage == "creator-grill":
        state = str(grill.get("status") or "MISSING")
        command, detail = _creator_grill_commands(state, label, grill)
        next_commands = [command]
    elif stage == "copy-review":
        state = str(copy_gate.get("state") or "NOT_REVIEWED")
        command = _copy_review_command(label, copy_gate)
        next_commands = [command]
        detail = str(copy_gate.get("detail") or copy_gate.get("remedy") or "")
    elif stage == "delivery":
        state = "AWAITING_DELIVERY"
        platform = _graphic_platform(project)
        script = DELIVER_SCRIPTS.get(platform)
        if script:
            if script == "x_deliver.py":
                content_id = _graphic_content_id(project) or "<content_id>"
                command = f"python scripts/x_deliver.py --project {label} --id {content_id} --execute"
            else:
                command = f"python scripts/{script} --project {label} --execute"
            next_commands = [
                command,
                "python scripts/batch_deliver.py --manifest <manifest> --execute",
            ]
        else:
            command = "python scripts/batch_deliver.py --manifest <manifest> --execute"
            next_commands = [command]
        detail = (
            "copy review is approved and no delivery receipt exists yet; "
            "run the per-platform deliver script (or batch_deliver.py --manifest for "
            "several platforms). A delivery receipt is a draft/handoff package, not publication."
        )
    elif stage == "produce":
        state = "NOT_PRODUCED"
        command = f"python scripts/make_content.py run --project {label} --mode STRICT"
        next_commands = [
            command,
            f"python scripts/make_content.py check --project {label}",
        ]
        detail = "copy review is approved; run the gated production entry before any render or QC"
    elif stage == "qc":
        state = str(qc.get("state") or "MISSING")
        command = f"python scripts/qc_video.py {label}"
        next_commands = [command]
        detail = "production artifact exists; grade the current final video with the technical QC gate"
    elif stage == "human-review":
        state = str(human_review.get("state") or "MISSING")
        command = f"python scripts/qc_visual.py {label}"
        next_commands = [command]
        manual_action = (
            "HUMAN_ONLY: watch the final video, then fill receipts/human-review.json "
            "(decision APPROVE/APPROVED, reviewer, reviewed_at, scores); no script auto-approves this gate"
        )
        detail = manual_action
    elif stage == "publish-backfill":
        state = "AWAITING_MANUAL_PUBLICATION"
        platform = _graphic_platform(project) or "<platform>"
        command = (
            f"python scripts/publish_backfill.py --record --project {label} "
            f"--platform {platform} --id <content-id> --url <real-post-url> "
            "--published-at <ISO-8601> --confirmed-by <name> --artifact-sha256 <sha256>"
        )
        next_commands = [
            command,
            f"python scripts/publish_backfill.py --list --project {label} --json",
        ]
        detail = (
            "the handoff package is ready; a human publishes manually on the platform, "
            "then records the real post URL here. Nothing in this CLI publishes."
        )
    else:
        state = "PUBLISH_RECORDED"
        command = "python scripts/ops_brief.py"
        next_commands = [command, "python scripts/dual_draft_view.py --json"]
        detail = (
            "a publication receipt is recorded; run the read-only operations review "
            "(ops_brief.py) and reconcile local/remote draft state (dual_draft_view.py)"
        )

    payload: Dict[str, Any] = {
        "schema": "contentops.creator-next/v1",
        "ok": True,
        "project": label,
        "project_name": project.name,
        "track": track,
        "stage": stage,
        "gate": stage,
        "state": state,
        "detail": detail,
        "missing_gates": missing_gates,
        "next_command": command,
        "next_commands": next_commands,
        "manual_action": manual_action,
        "read_only": True,
        "auto_approved": False,
        "production_ready": False,
        "publish_authorized": False,
        "checks": {
            "precopy_research": {
                "ok": bool(research.get("ok")),
                "state": research.get("state"),
                "detail": research.get("detail"),
            },
            "creator_grill": {
                "ok": bool(grill.get("ok")),
                "state": grill.get("status"),
                "detail": "; ".join(str(item) for item in grill.get("blockers") or []),
            },
            "copy_review": {
                "ok": bool(copy_gate.get("ok")),
                "state": copy_gate.get("state"),
                "scope": copy_gate.get("scope"),
                "detail": copy_gate.get("detail"),
            },
            "delivery": {
                "ok": bool(delivery_receipts),
                "receipts": [p.relative_to(project).as_posix() for p in delivery_receipts],
            },
            "production": {
                "ok": production_present,
            },
            "qc": {
                "ok": bool(qc.get("ok")),
                "state": qc.get("state"),
                "receipts": qc.get("receipts") or [],
            },
            "human_review": {
                "ok": bool(human_review.get("ok")),
                "state": human_review.get("state"),
                "detail": human_review.get("detail"),
            },
            "publish_backfill": {
                "ok": bool(backfills),
                "receipts": [p.relative_to(project).as_posix() for p in backfills],
            },
        },
    }
    return payload


def _render_next(payload: Dict[str, Any]) -> str:
    lines = [
        f"project   {payload['project']}",
        f"track     {payload['track']}",
        f"stage     {payload['stage']}",
        f"state     {payload['state']}",
    ]
    if payload.get("missing_gates"):
        lines.append("missing   " + ", ".join(payload["missing_gates"]))
    if payload.get("detail"):
        lines.append(f"detail    {payload['detail']}")
    lines.append(f"next      {payload['next_command']}")
    for extra in payload.get("next_commands", [])[1:]:
        lines.append(f"also      {extra}")
    lines.append("read-only: no files modified, nothing auto-approved, nothing published.")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# entry point
# ---------------------------------------------------------------------------

def main(argv: Optional[List[str]] = None) -> int:
    console_io.configure_stdio()
    tokens = list(sys.argv[1:] if argv is None else argv)
    if tokens and tokens[0] in ("doctor", "matrix"):
        script = "doctor.py" if tokens[0] == "doctor" else "platform_matrix.py"
        return _delegate(script, tokens[1:])
    if tokens and tokens[0] == "ops":
        return _cmd_ops(tokens[1:])

    parser = argparse.ArgumentParser(
        prog="contentops.py",
        description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "doctor  delegate to scripts/doctor.py\n"
            "matrix  delegate to scripts/platform_matrix.py\n"
            "status  offline summary of registry, 7 graphic routes and local health\n"
            "next    read-only project stage detector with the next canonical command\n"
            "ops     delegate read-only to scripts/ops_brief.py or scripts/dual_draft_view.py"
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)
    # doctor / matrix / ops are dispatched above so every argument passes
    # through unchanged. These stubs exist so --help lists every subcommand.
    sub.add_parser("doctor", help="Delegate to scripts/doctor.py (arguments forwarded)")
    sub.add_parser("matrix", help="Delegate to scripts/platform_matrix.py (arguments forwarded)")
    status_parser = sub.add_parser("status", help="Offline registry, route and local health summary")
    status_parser.add_argument("--json", action="store_true", help="emit JSON")
    next_parser = sub.add_parser("next", help="Read-only project stage and next command")
    next_parser.add_argument("--project", required=True,
                             help="project directory, e.g. projects/<slug>")
    next_parser.add_argument("--track", choices=("auto", "graphic", "video"), default="auto")
    next_parser.add_argument("--json", action="store_true", help="emit JSON")
    sub.add_parser("ops", help="Delegate read-only to ops_brief.py or dual_draft_view.py")
    args = parser.parse_args(tokens)

    if args.command == "status":
        try:
            payload = build_status()
        except Exception as exc:  # noqa: BLE001 - fail closed with a clear error
            error = {"schema": "contentops.status/v1", "ok": False, "code": "STATUS_FAILED",
                     "detail": f"{type(exc).__name__}: {exc}",
                     "production_ready": False, "publish_authorized": False}
            if args.json:
                console_io.emit_json(error, indent=2)
            console_io.emit_text(f"STATUS_FAILED: {error['detail']}", stream=sys.stderr)
            return 1
        if args.json:
            console_io.emit_json(payload, indent=2)
        else:
            console_io.emit_text(_render_status(payload))
        return 0

    project = _resolve_project(args.project)
    if not project.is_dir():
        error = {
            "schema": "contentops.creator-next/v1",
            "ok": False,
            "code": "PROJECT_MISSING",
            "detail": f"project directory not found: {args.project}",
            "read_only": True,
            "auto_approved": False,
            "production_ready": False,
            "publish_authorized": False,
        }
        if args.json:
            console_io.emit_json(error, indent=2)
        console_io.emit_text(
            f"PROJECT_MISSING: project directory not found: {args.project}", stream=sys.stderr)
        return 2

    try:
        payload = build_next(project, args.track)
    except Exception as exc:  # noqa: BLE001 - fail closed with a clear error
        error = {
            "schema": "contentops.creator-next/v1",
            "ok": False,
            "code": "NEXT_FAILED",
            "detail": f"{type(exc).__name__}: {exc}",
            "read_only": True,
            "auto_approved": False,
            "production_ready": False,
            "publish_authorized": False,
        }
        if args.json:
            console_io.emit_json(error, indent=2)
        console_io.emit_text(f"NEXT_FAILED: {error['detail']}", stream=sys.stderr)
        return 1

    if args.json:
        console_io.emit_json(payload, indent=2)
    else:
        console_io.emit_text(_render_next(payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
