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
    python scripts/contentops.py extensions [extensions_status args...]
    python scripts/contentops.py diagnostics [diagnostic_bundle args...]
    python scripts/contentops.py breakdown [content_breakdown args...]
    python scripts/contentops.py handoff-audit [easel_handoff_audit args...]
    python scripts/contentops.py gzh-readiness [gzh_m1_readiness args...]
    python scripts/contentops.py status [--json]
    python scripts/contentops.py next --project projects/<slug> [--track auto|graphic|video] [--json]
    python scripts/contentops.py ops [--view brief|dual] [ops args...]

`next` never auto-approves: a human review, copy sign-off, creator grill or
research receipt is only ever reported as present when a named human already
signed it. `publish_authorized` and `production_ready` are always false.
Delegated subcommands run with cwd set to the repository root, so relative
input paths resolve from the repository root.

Exit codes: 0 ok, 2 usage or missing project input, 1 unexpected error.
"""

from __future__ import annotations

import argparse
import hashlib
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

DELEGATED_SUBCOMMANDS = {
    "doctor": "doctor.py",
    "matrix": "platform_matrix.py",
    "extensions": "extensions_status.py",
    "diagnostics": "diagnostic_bundle.py",
    "breakdown": "content_breakdown.py",
    "handoff-audit": "easel_handoff_audit.py",
    "gzh-readiness": "gzh_m1_readiness.py",
}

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
        "diagnostic_bundle.py", "extensions_status.py", "content_breakdown.py",
        "easel_handoff_audit.py", "draft_attempts.py", "paid_lease.py",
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
        return project.resolve().as_posix()


def _quote_arg(value: str) -> str:
    text = str(value)
    if not text:
        return '""'
    if any(char.isspace() or char in "\"'`$&|;<>()[]{}*?!\\" for char in text):
        return '"' + text.replace('"', '\\"') + '"'
    return text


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


def _graphic_brief_doc(project: Path) -> Dict[str, Any]:
    for name in ("brief.json", "weibo-post.json"):
        document = _read_json(project / name)
        if isinstance(document, dict):
            return document
    for folder in ("posts", "longform"):
        directory = project / folder
        if directory.is_dir():
            files = sorted(directory.glob("*.json"))
            if files:
                document = _read_json(files[0])
                if isinstance(document, dict):
                    return document
    return {}


def _graphic_account_slug(project: Path) -> str:
    document = _graphic_brief_doc(project)
    return str(document.get("account_slug") or document.get("account_id") or "").strip()


def _project_content_id(project: Path, platform: str) -> Optional[str]:
    document = _graphic_brief_doc(project)
    content_id = str(document.get("content_id") or "").strip()
    if content_id:
        return content_id
    if platform == "x":
        for folder in ("posts", "longform"):
            directory = project / folder
            if directory.is_dir():
                files = sorted(directory.glob("*.json"))
                if files:
                    return files[0].stem
    return None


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


def _delivery_candidates(project: Path, platform: str,
                         content_id: Optional[str]) -> List[Path]:
    found: Dict[str, Path] = {}

    def add(path: Path) -> None:
        try:
            if path.is_file() and project.resolve() in path.resolve().parents:
                found[path.relative_to(project).as_posix()] = path
        except (OSError, ValueError):
            return

    for path in _delivery_receipts(project):
        add(path)
    if platform:
        prefix = "gzh" if platform == "wechat_article" else platform
        rels: List[str] = []
        if platform == "x":
            if content_id:
                rels = [f"deliveries/{content_id}/x-delivery-receipt.json"]
            elif (project / "deliveries").is_dir():
                rels = [
                    path.relative_to(project).as_posix()
                    for path in sorted((project / "deliveries").glob(
                        "*/x-delivery-receipt.json"))
                ]
        elif platform == "weibo":
            rels = ["receipts/weibo-delivery-receipt.json"]
        elif platform in ("wechat_article", "zhihu", "csdn", "juejin", "toutiao"):
            rels = [f"{prefix}-delivery-receipt.json"]
        for rel in rels:
            stem = rel[:-len(".json")]
            for variant in (rel, f"{stem}-attempt.json", f"{stem}-preview.json"):
                add(project / variant)
    return [found[key] for key in sorted(found)]


def _delivery_state(project: Path, copy_gate: Dict[str, Any], platform: str,
                    content_id: Optional[str]) -> Dict[str, Any]:
    """Reuse the graphic daily handoff validator instead of file existence."""
    import graphic_daily

    candidates = _delivery_candidates(project, platform, content_id)
    names = [path.relative_to(project).as_posix() for path in candidates]
    if not candidates:
        return {"ok": False, "state": "MISSING", "receipts": [],
                "detail": "no delivery receipt exists; run the offline preflight"}
    if not platform:
        return {
            "ok": False, "state": "UNVERIFIABLE", "receipts": names,
            "detail": "project platform cannot be determined, so delivery receipt scope "
                      "cannot be verified; run the platform deliver preflight",
        }
    review = {
        "semantic_sha256": str(copy_gate.get("semantic_sha256") or ""),
        "copy_sha256": str(copy_gate.get("copy_sha256") or ""),
    }
    if not review["semantic_sha256"] or not review["copy_sha256"]:
        return {
            "ok": False, "state": "UNVERIFIABLE", "receipts": names,
            "detail": "copy review fingerprint is missing; run copy_review.py --check",
        }
    account = _graphic_account_slug(project)
    reasons: List[str] = []
    for path in candidates:
        rel = path.relative_to(project).as_posix()
        document = _read_json(path)
        if document is None:
            reasons.append(f"{rel}: unreadable receipt")
            continue
        row = {
            "platform": platform,
            "account": account,
            "content_id": content_id if content_id is not None
            else document.get("content_id"),
        }
        try:
            result = graphic_daily._handoff_receipt_state(
                path, rel, row, review, platform, row["content_id"], project)
        except Exception as exc:  # noqa: BLE001 - report and keep checking
            reasons.append(f"{rel}: {type(exc).__name__}")
            continue
        if result.get("stage") == "CONFIRM_HANDOFF_VERSION":
            return {
                "ok": True,
                "state": str(result.get("handoff_kind") or "VALID_HANDOFF"),
                "receipt": rel,
                "receipts": names,
                "copy_sha256": result.get("copy_sha256"),
                "receipt_sha256": result.get("receipt_sha256"),
                "detail": f"verified {result.get('handoff_kind')} handoff receipt",
            }
        reason_list = result.get("reasons") or [str(result.get("stage") or "INVALID")]
        reasons.append(f"{rel}: " + ", ".join(str(item) for item in reason_list))
    first = reasons[0] if reasons else "no verified handoff receipt"
    return {
        "ok": False, "state": "INVALID", "receipts": names,
        "detail": "existing delivery evidence did not verify as a current handoff "
                  f"({first}); run the authoritative platform preflight",
    }


def _current_final_video(project: Path) -> Optional[Path]:
    produce = _read_json(project / "receipts" / "produce-video.json")
    if isinstance(produce, dict):
        target = produce.get("video")
        if (isinstance(target, str) and target.startswith("project://final/")
                and target.endswith(".mp4")):
            name = target[len("project://final/"):]
            if name and "/" not in name and "\\" not in name and ".." not in name:
                candidate = project / "final" / name
                if candidate.is_file():
                    return candidate
    final = project / "final"
    if final.is_dir():
        for name in (f"{project.name}.mp4", "easel.mp4", "final.mp4"):
            candidate = final / name
            if candidate.is_file():
                return candidate
    return None


def _file_sha256(path: Path) -> Optional[str]:
    try:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
        return digest.hexdigest()
    except OSError:
        return None


def _video_production_state(project: Path, video: Optional[Path]) -> Dict[str, Any]:
    if video is None:
        return {
            "ok": False, "state": "MISSING_ARTIFACT", "receipt": None,
            "detail": "no current final video exists under final/; run make_content.py check",
        }
    target = f"project://final/{video.name}"
    digest = _file_sha256(video)
    receipts = project / "receipts"
    reasons: List[str] = []
    found = False

    produce_path = receipts / "produce-video.json"
    if produce_path.is_file():
        found = True
        produce = _read_json(produce_path)
        if produce is None:
            reasons.append("produce-video.json unreadable")
        else:
            problem = None
            schema = produce.get("schema")
            unified_v2 = schema == "contentops.produce-video/v2"
            if schema not in {"contentops.produce-video/v1",
                              "contentops.produce-video/v2"}:
                problem = "produce-video schema mismatch"
            elif unified_v2 and produce.get("state") != "QC_PASSED":
                problem = f"produce-video state {produce.get('state')!r} is not QC_PASSED"
            elif not unified_v2 and produce.get("state") not in {"QC_PASSED", "QC_WARN_HISTORICAL"}:
                problem = f"produce-video state {produce.get('state')!r} is not complete"
            elif produce.get("rendered") is not True:
                problem = "produce-video rendered is not true"
            elif produce.get("mode") != "STRICT":
                problem = f"produce-video mode {produce.get('mode')!r} is not STRICT"
            elif unified_v2 and produce.get("preview") is True:
                problem = "produce-video is a preview receipt, not formal production"
            elif produce.get("video") != target:
                problem = "produce-video target does not match the current final video"
            elif produce.get("video_sha256") != digest:
                problem = "produce-video video_sha256 does not match current final bytes"
            elif unified_v2:
                # The unified v2 receipt must bind the exact final identity and
                # the current quality evidence; neither is optional.
                from contentops.workflow.m5_transaction import check_final
                from contentops.workflow.m5_review_stage import current_quality_evidence
                identity = produce.get("final_identity")
                quality_doc = produce.get("quality_evidence")
                if not isinstance(identity, dict) or not check_final(project, identity, target):
                    problem = "produce-video final_identity is stale"
                elif not isinstance(quality_doc, dict):
                    problem = "produce-video quality_evidence is missing"
                else:
                    quality = current_quality_evidence(project, target, str(digest))
                    if not quality or quality_doc != quality:
                        problem = "produce-video quality_evidence is stale"
            else:
                if produce.get("final_identity") is not None:
                    from contentops.workflow.m5_transaction import check_final
                    if not check_final(project, produce.get("final_identity"), target):
                        problem = "produce-video final_identity is stale"
                if problem is None and produce.get("quality_evidence") is not None:
                    from contentops.workflow.m5_review_stage import current_quality_evidence
                    quality = current_quality_evidence(project, target, str(digest))
                    if not quality or produce.get("quality_evidence") != quality:
                        problem = "produce-video quality_evidence is stale"
            if problem is None:
                return {
                    "ok": True, "state": str(produce.get("state")),
                    "receipt": "receipts/produce-video.json",
                    "detail": ("current unified v2 production receipt bound to the final bytes"
                               if unified_v2 else
                               "current STRICT production receipt bound to the final bytes"),
                }
            reasons.append(problem)

    compose_path = receipts / "compose.json"
    if compose_path.is_file():
        found = True
        compose = _read_json(compose_path)
        if compose is None:
            reasons.append("compose.json unreadable")
        else:
            problem = None
            if compose.get("status") != "OK":
                problem = f"compose status {compose.get('status')!r} is not OK"
            elif compose.get("video") != target:
                problem = "compose video target does not match the current final video"
            elif compose.get("compose_attempt") is not None:
                from contentops.workflow.m5_transaction import check_final, final_identity
                try:
                    identity = final_identity(project, video.stem, compose)
                    if not check_final(project, identity, target):
                        problem = "compose final identity is stale"
                except Exception:  # noqa: BLE001 - fail closed on unreadable identity
                    problem = "compose final identity is invalid"
            if problem is None:
                return {
                    "ok": True, "state": "COMPOSED",
                    "receipt": "receipts/compose.json",
                    "detail": "current composition receipt bound to the final video",
                }
            reasons.append(problem)

    m5_path = receipts / "m5-run.json"
    if m5_path.is_file():
        found = True
        m5 = _read_json(m5_path)
        if m5 is None:
            reasons.append("m5-run.json unreadable")
        else:
            stages = m5.get("stages") if isinstance(m5.get("stages"), dict) else {}
            compose_stage = (stages.get("compose")
                             if isinstance(stages.get("compose"), dict) else {})
            if (m5.get("schema") != "contentops.m5-run/v1"
                    or compose_stage.get("state") != "OK"
                    or compose_stage.get("video") != target):
                reasons.append("m5-run compose stage does not match the current final video")
            else:
                return {
                    "ok": True, "state": "M5_RUN",
                    "receipt": "receipts/m5-run.json",
                    "detail": "current m5-run receipt binds the composed final video",
                }

    make_path = receipts / "make-content.json"
    if make_path.is_file():
        found = True
        make = _read_json(make_path)
        if (isinstance(make, dict)
                and make.get("schema") == "contentops.make-content-run/v1"
                and make.get("mode") == "STRICT"
                and make.get("producer_state") == "QC_PASSED"):
            return {
                "ok": True, "state": "PRODUCED",
                "receipt": "receipts/make-content.json",
                "detail": "strict production run completed",
            }
        reasons.append("make-content.json is not a completed STRICT production receipt")

    if not found:
        return {
            "ok": False, "state": "MISSING", "receipt": None,
            "detail": "no production receipt exists; run make_content.py run --mode STRICT",
        }
    return {
        "ok": False, "state": "INVALID", "receipt": None,
        "detail": "existing production evidence did not verify (" + "; ".join(reasons[:3]) +
                  "); run make_content.py check (authoritative gate checker)",
    }


def _qc_has_audio(document: Dict[str, Any]) -> bool:
    m5 = document.get("m5_checks")
    if isinstance(m5, dict) and "audio_stream" in m5:
        return m5.get("audio_stream") is True
    for row in document.get("checks") or []:
        if (isinstance(row, dict)
                and row.get("id") in {"audio_present", "audio_stream"}
                and row.get("ok") is True):
            return True
    return False


def _qc_state(project: Path, video: Optional[Path]) -> Dict[str, Any]:
    if video is None:
        return {
            "ok": False, "state": "NO_FINAL_VIDEO", "receipts": [],
            "detail": "no current final video exists; production must run first",
        }
    receipts = project / "receipts"
    if not receipts.is_dir():
        return {
            "ok": False, "state": "MISSING", "receipts": [],
            "detail": "no receipts directory",
        }
    reports = sorted(receipts.glob("qc-report*.json"))
    names = [path.relative_to(project).as_posix() for path in reports]
    if not reports:
        return {
            "ok": False, "state": "MISSING", "receipts": [],
            "detail": "no technical QC receipt exists",
        }
    from contentops.media.qc_canonical import (
        CURRENCY_CURRENT, QC_CANONICAL_SCHEMA, matches_graded_video,
    )
    from contentops.media.qc_verdict import judge_technical_qc, project_is_account_bound

    target = f"project://final/{video.name}"
    reasons: List[str] = []
    for path in reports:
        rel = path.relative_to(project).as_posix()
        document = _read_json(path)
        if document is None:
            reasons.append(f"{rel}: unreadable")
            continue
        if document.get("schema") != QC_CANONICAL_SCHEMA:
            reasons.append(f"{rel}: not a canonical QC receipt")
            continue
        if document.get("currency") != CURRENCY_CURRENT:
            reasons.append(f"{rel}: currency {document.get('currency')!r} is not CURRENT")
            continue
        if document.get("graded_target") != target:
            reasons.append(f"{rel}: graded target does not match {target}")
            continue
        if not matches_graded_video(document, video):
            reasons.append(
                f"{rel}: graded_video_sha256 does not match the current final bytes")
            continue
        decision = judge_technical_qc(
            document,
            has_audio=_qc_has_audio(document),
            account_bound=project_is_account_bound(project),
            graded_target=target,
        )
        if decision.get("blocked"):
            reasons.append(f"{rel}: {decision.get('reason')}")
            continue
        return {
            "ok": True, "state": str(decision.get("overall") or "PASS"),
            "receipt": rel, "receipts": names,
            "detail": f"current canonical QC receipt passed ({decision.get('overall')})",
        }
    first = reasons[0] if reasons else "no usable current QC receipt"
    return {
        "ok": False, "state": "INVALID", "receipts": names,
        "detail": "existing QC evidence did not verify (" + first +
                  "); run qc_video.py on the current final video",
    }


def _human_review_state(project: Path, video: Optional[Path]) -> Dict[str, Any]:
    document = _read_json(project / "receipts" / "human-review.json")
    if document is None:
        return {"ok": False, "state": "MISSING",
                "detail": "receipts/human-review.json is missing"}
    if video is None:
        return {"ok": False, "state": "NO_FINAL_VIDEO",
                "detail": "no current final video exists to bind a review to"}
    target = f"project://final/{video.name}"
    digest = _file_sha256(video)
    receipts = project / "receipts"
    modern = ("quality_evidence" in document or "final_identity" in document
              or any((receipts / name).is_file() for name in (
                  "visual-gate.json", "visual-qc.json", "visual-contact-sheet.png")))
    if modern:
        from contentops.workflow.m5_review_stage import current_human_review
        result = current_human_review(project, ROOT, video=video)
        if result.get("approved") is True:
            return {"ok": True, "state": "APPROVED",
                    "detail": "current human review approved the exact final video"}
        return {
            "ok": False, "state": str(result.get("reason") or "PENDING_HUMAN_REVIEW"),
            "detail": "current-video review predicate refused: " + str(result.get("reason")),
        }
    decision = str(document.get("decision") or "").upper()
    reviewer = str(document.get("reviewer") or "").strip()
    reviewed_at = str(document.get("reviewed_at") or "").strip()
    state = str(document.get("state") or "").upper()
    problems: List[str] = []
    if decision not in {"APPROVE", "APPROVED"}:
        problems.append("decision is not APPROVE/APPROVED")
    if not reviewer:
        problems.append("reviewer is missing")
    if not reviewed_at:
        problems.append("reviewed_at is missing")
    else:
        try:
            stamp = datetime.fromisoformat(reviewed_at.replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                problems.append("reviewed_at is not timezone-aware")
            elif stamp > datetime.now(timezone.utc):
                problems.append("reviewed_at is in the future")
        except ValueError:
            problems.append("reviewed_at is not ISO-8601")
    if state and state not in {"APPROVED", "CONTENT_REVIEWED"}:
        problems.append(f"state {state!r} is not APPROVED/CONTENT_REVIEWED")
    if "production_ready" in document and document.get("production_ready") is not True:
        problems.append("production_ready is not true")
    if document.get("hard_fail") is True:
        problems.append("hard_fail is true")
    if document.get("scores") is None:
        problems.append("scores are missing")
    if document.get("video_target") != target:
        problems.append("video_target does not match the current final video")
    if document.get("video_sha256") != digest:
        problems.append("video_sha256 does not match the current final bytes")
    if problems:
        return {
            "ok": False, "state": "INVALID",
            "detail": "human review did not verify (" + "; ".join(problems[:4]) +
                      "); watch the current video and fill receipts/human-review.json",
        }
    return {"ok": True, "state": state or "APPROVED",
            "detail": f"signed by {reviewer} for the current final bytes"}


def _backfill_state(project: Path, platform: str,
                    content_id: Optional[str]) -> Dict[str, Any]:
    from contentops.publish import backfill as backfill_contract

    folder = project / "receipts" / "publish_backfill"
    files = sorted(folder.glob("backfill-*.json")) if folder.is_dir() else []
    names = [path.relative_to(project).as_posix() for path in files]
    if not files:
        return {"ok": False, "state": "MISSING", "receipts": [],
                "detail": "no publication backfill receipt exists"}
    accepted_platforms = {platform} if platform else set()
    if platform == "wechat_article":
        accepted_platforms.add("gzh")
    reasons: List[str] = []
    for path in files:
        rel = path.relative_to(project).as_posix()
        document = _read_json(path)
        if document is None:
            reasons.append(f"{rel}: unreadable")
            continue
        try:
            validated = backfill_contract.validate_stored_receipt(document)
        except Exception as exc:  # noqa: BLE001 - BackfillError carries the code
            reasons.append(f"{rel}: {exc}")
            continue
        if accepted_platforms and validated.get("platform") not in accepted_platforms:
            reasons.append(
                f"{rel}: platform {validated.get('platform')!r} does not match project")
            continue
        if content_id and validated.get("content_id") != content_id:
            reasons.append(
                f"{rel}: content_id {validated.get('content_id')!r} does not match "
                f"{content_id!r}")
            continue
        return {
            "ok": True,
            "state": str(validated.get("status") or "PUBLISHED_RECORDED"),
            "receipt": rel, "receipts": names,
            "detail": "verified publication backfill receipt",
        }
    first = reasons[0] if reasons else "no valid publication receipt"
    return {
        "ok": False, "state": "INVALID", "receipts": names,
        "detail": "existing publication receipts did not verify (" + first +
                  "); run publish_backfill.py --list (authoritative checker)",
    }


def _safe_check(fn, *args, **kwargs) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    try:
        report = fn(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - fail closed and report, never crash next
        return None, f"{type(exc).__name__}: {exc}"
    if not isinstance(report, dict):
        return None, "check returned a non-object report"
    return report, None


def _preresearch_commands(state: str, label: str,
                          report: Dict[str, Any]) -> Tuple[str, List[str], str]:
    detail = str(report.get("detail") or "")
    arg = _quote_arg(label)
    if state == "NOT_STARTED":
        command = f"python scripts/preresearch.py init --project {arg}"
        return command, [
            command,
            f"python scripts/preresearch.py intent --project {arg}",
        ], detail
    if state == "INCOMPLETE":
        problems = [str(item) for item in report.get("problems") or []]
        if any("content-intent.json" in item for item in problems):
            command = f"python scripts/preresearch.py intent --project {arg}"
        else:
            command = f"python scripts/preresearch.py check --project {arg}"
        return command, [command], detail or "; ".join(problems[:4])
    if state == "AWAITING_APPROVAL":
        command = (
            f'python scripts/preresearch.py approve --project {arg} '
            '--reviewer <name> --opinion "<what you verified>" --confirm'
        )
        return command, [command], detail
    check = f"python scripts/preresearch.py check --project {arg}"
    approve = (
        f'python scripts/preresearch.py approve --project {arg} '
        '--reviewer <name> --opinion "<what you re-verified>" --confirm'
    )
    command = f"{check} && {approve}"
    return command, [command], detail


def _creator_grill_commands(status: str, label: str,
                            report: Dict[str, Any]) -> Tuple[str, str]:
    blockers = "; ".join(str(item) for item in report.get("blockers") or [])
    detail = blockers or f"creator grill status: {status}"
    arg = _quote_arg(label)
    if status == "MISSING":
        command = f"python scripts/creator_grill.py init --project {arg}"
    elif status == "INCOMPLETE":
        command = f"python scripts/creator_grill.py check --project {arg}"
    else:
        command = (
            f'python scripts/creator_grill.py confirm --project {arg} '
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
    arg = _quote_arg(label)
    if gate.get("scope") == "delivery":
        return (
            f'python scripts/copy_review.py {arg} --delivery --approve '
            '--reviewer <name> --opinion "<what you decided>" --confirm'
        )
    return (
        f'python scripts/copy_review.py {arg} --approve '
        '--reviewer <name> --opinion "<what you decided>" --confirm'
    )


def build_next(project: Path, requested_track: str = "auto") -> Dict[str, Any]:
    from contentops.workflow import creator_grill, preresearch

    label = _display_project(project)
    label_arg = _quote_arg(label)
    track = _resolve_track(project, requested_track)

    research, research_error = _safe_check(preresearch.check, project)
    if research is None:
        research = {"ok": False, "state": "ERROR", "detail": research_error, "problems": []}
    grill, grill_error = _safe_check(
        creator_grill.check_creator_grill, project, research_project=project)
    if grill is None:
        grill = {"ok": False, "status": "ERROR", "blockers": [grill_error]}
    copy_gate = _copy_review_gate(project, track, research.get("artifacts_sha256"))

    graphic = track == "graphic"
    platform = _graphic_platform(project) if graphic else ""
    content_id = _project_content_id(project, platform if graphic else "")
    delivery = (
        _delivery_state(project, copy_gate, platform, content_id) if graphic
        else {"ok": False, "state": "NOT_APPLICABLE", "receipts": [], "detail": ""}
    )
    video = _current_final_video(project) if not graphic else None
    production = (
        _video_production_state(project, video) if not graphic
        else {"ok": False, "state": "NOT_APPLICABLE", "receipt": None, "detail": ""}
    )
    qc = (
        _qc_state(project, video) if not graphic
        else {"ok": False, "state": "NOT_APPLICABLE", "receipts": [], "detail": ""}
    )
    human_review = (
        _human_review_state(project, video) if not graphic
        else {"ok": False, "state": "NOT_APPLICABLE", "detail": ""}
    )
    backfill = _backfill_state(project, platform, content_id)

    missing_gates: List[str] = []
    if not research.get("ok"):
        missing_gates.append("precopy-research")
    if not grill.get("ok"):
        missing_gates.append("creator-grill")
    if not copy_gate.get("ok"):
        missing_gates.append("copy-review")
    if graphic:
        if not delivery.get("ok"):
            missing_gates.append("delivery")
    else:
        if not production.get("ok"):
            missing_gates.append("produce")
        if not qc.get("ok"):
            missing_gates.append("qc")
        if not human_review.get("ok"):
            missing_gates.append("human-review")
    if not backfill.get("ok"):
        missing_gates.append("publish-backfill")

    stage = missing_gates[0] if missing_gates else "ops-review"
    next_commands: List[str] = []
    manual_action = ""
    state = ""
    detail = ""
    command = ""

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
        state = str(delivery.get("state") or "AWAITING_DELIVERY")
        if state in {"MISSING", "NOT_APPLICABLE"}:
            state = "AWAITING_DELIVERY"
        script = DELIVER_SCRIPTS.get(platform)
        if script == "x_deliver.py":
            content_value = content_id or _graphic_content_id(project) or "<content-id>"
            command = (f"python scripts/x_deliver.py --project {label_arg} "
                       f"--id {_quote_arg(content_value)}")
        elif script:
            command = f"python scripts/{script} --project {label_arg}"
        else:
            command = "python scripts/batch_deliver.py --manifest <manifest>"
        next_commands = [command]
        detail = (
            "copy review is approved and no verified delivery handoff exists yet; "
            "run the offline preflight first. Draft execution is an external write "
            "and requires explicit prior authorization; nothing here executes or publishes."
        )
        if delivery.get("detail"):
            detail = str(delivery["detail"]) + "; " + detail
        manual_action = (
            "OFFLINE_PREFLIGHT_ONLY: this next command never executes a draft write; "
            "an external draft or handoff write requires explicit prior authorization."
        )
    elif stage == "produce":
        state = str(production.get("state") or "MISSING")
        run_command = f"python scripts/make_content.py run --project {label_arg} --mode STRICT"
        check_command = f"python scripts/make_content.py check --project {label_arg}"
        receipt_names = ("produce-video.json", "compose.json", "m5-run.json",
                         "make-content.json")
        has_receipt = any((project / "receipts" / name).is_file()
                          for name in receipt_names)
        if state in {"MISSING", "MISSING_ARTIFACT"} and video is None and not has_receipt:
            command = run_command
            next_commands = [run_command, check_command]
            detail = (
                "copy review is approved; run the gated production entry before "
                "any render or QC"
            )
        else:
            command = check_command
            next_commands = [check_command, run_command]
            detail = str(
                production.get("detail")
                or "production evidence did not verify; run the authoritative gate checker"
            )
    elif stage == "qc":
        state = str(qc.get("state") or "MISSING")
        command = f"python scripts/qc_video.py {label_arg}"
        next_commands = [command]
        detail = str(
            qc.get("detail")
            or "production artifact exists; grade the current final video with the "
               "technical QC gate"
        )
    elif stage == "human-review":
        state = str(human_review.get("state") or "MISSING")
        command = f"python scripts/qc_visual.py {label_arg}"
        next_commands = [command]
        manual_action = (
            "HUMAN_ONLY: watch the final video, then fill receipts/human-review.json "
            "(decision APPROVE/APPROVED, reviewer, reviewed_at, scores, video_target, "
            "video_sha256 matching the exact final video); no script auto-approves this gate"
        )
        detail = str(human_review.get("detail") or manual_action)
    elif stage == "publish-backfill":
        state = str(backfill.get("state") or "AWAITING_MANUAL_PUBLICATION")
        platform_label = platform or "<platform>"
        content_label = content_id or "<content-id>"
        record_command = (
            f"python scripts/publish_backfill.py --record --project {label_arg} "
            f"--platform {_quote_arg(platform_label)} --id {_quote_arg(content_label)} "
            "--url <real-post-url> --published-at <ISO-8601> --confirmed-by <name> "
            "--artifact-sha256 <sha256>"
        )
        list_command = (
            f"python scripts/publish_backfill.py --list --project {label_arg} --json"
        )
        if state in {"MISSING", "NOT_APPLICABLE"}:
            state = "AWAITING_MANUAL_PUBLICATION"
            command = record_command
            next_commands = [record_command, list_command]
        else:
            command = list_command
            next_commands = [list_command, record_command]
        detail = str(backfill.get("detail") or "")
        if detail:
            detail += "; "
        detail += (
            "a human publishes manually on the platform, then records the real post URL "
            "through publish_backfill.py. Nothing in this CLI publishes."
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
                "ok": bool(delivery.get("ok")),
                "state": delivery.get("state"),
                "receipts": delivery.get("receipts") or [],
                "detail": delivery.get("detail"),
            },
            "production": {
                "ok": bool(production.get("ok")),
                "state": production.get("state"),
                "receipt": production.get("receipt"),
                "detail": production.get("detail"),
            },
            "qc": {
                "ok": bool(qc.get("ok")),
                "state": qc.get("state"),
                "receipts": qc.get("receipts") or [],
                "detail": qc.get("detail"),
            },
            "human_review": {
                "ok": bool(human_review.get("ok")),
                "state": human_review.get("state"),
                "detail": human_review.get("detail"),
            },
            "publish_backfill": {
                "ok": bool(backfill.get("ok")),
                "state": backfill.get("state"),
                "receipts": backfill.get("receipts") or [],
                "detail": backfill.get("detail"),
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
    if tokens and tokens[0] in DELEGATED_SUBCOMMANDS:
        return _delegate(DELEGATED_SUBCOMMANDS[tokens[0]], tokens[1:])
    if tokens and tokens[0] == "ops":
        return _cmd_ops(tokens[1:])

    parser = argparse.ArgumentParser(
        prog="contentops.py",
        description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "doctor         delegate to scripts/doctor.py\n"
            "matrix         delegate to scripts/platform_matrix.py\n"
            "extensions     delegate read-only to scripts/extensions_status.py\n"
            "diagnostics    delegate read-only to scripts/diagnostic_bundle.py\n"
            "breakdown      delegate read-only to scripts/content_breakdown.py\n"
            "handoff-audit  delegate read-only to scripts/easel_handoff_audit.py\n"
            "gzh-readiness  delegate read-only to scripts/gzh_m1_readiness.py\n"
            "status  offline summary of registry, 7 graphic routes and local health\n"
            "next    read-only project stage detector with the next canonical command\n"
            "ops     delegate read-only to scripts/ops_brief.py or scripts/dual_draft_view.py"
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)
    # doctor / matrix / ops / OSS read-only commands are dispatched above so
    # every argument passes through unchanged. These stubs exist so --help
    # lists every subcommand.
    sub.add_parser("doctor", help="Delegate to scripts/doctor.py (arguments forwarded)")
    sub.add_parser("matrix", help="Delegate to scripts/platform_matrix.py (arguments forwarded)")
    sub.add_parser("extensions", help="Delegate read-only to scripts/extensions_status.py (arguments forwarded)")
    sub.add_parser("diagnostics", help="Delegate read-only to scripts/diagnostic_bundle.py (arguments forwarded)")
    sub.add_parser("breakdown", help="Delegate read-only to scripts/content_breakdown.py (arguments forwarded)")
    sub.add_parser("handoff-audit", help="Delegate read-only to scripts/easel_handoff_audit.py (arguments forwarded)")
    sub.add_parser("gzh-readiness", help="Delegate read-only to scripts/gzh_m1_readiness.py (arguments forwarded)")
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
