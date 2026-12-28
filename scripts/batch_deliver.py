#!/usr/bin/env python3
"""Four-stage batch delivery orchestrator for all 7 graphic/text platforms.

Runs a project root laid out as ``<root>/<platform_id>/`` with a single
WeChatSync browser lifetime per batch (zero background daemon, zero CDP port,
zero profile lock conflict with Juejin):

  Stage 1: Offline gate/dry-run across selected platforms (no browser booted).
  Stage 2: Non-extension channels (``wechat_article`` API, ``x`` manual card).
  Stage 3: One shared ``bridge_session()`` for ``zhihu -> csdn -> toutiao -> weibo``,
           then immediately closes Chromium to release memory and profile lock.
  Stage 4: Direct Playwright ``juejin`` (runs only after Stage 3 closes).
"""

from __future__ import annotations

import argparse
from contextlib import redirect_stderr, redirect_stdout
import hashlib
from importlib import import_module
from io import StringIO
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import console_io  # noqa: E402
from contentops.graphic import visual_evidence  # noqa: E402
from contentops.platforms import (  # noqa: E402
    account_profiles,
    delivery_gate,
    delivery_runner,
    graphic_brief,
    graphic_specs,
    wcs_bridge,
)

SCHEMA = "contentops.batch-deliver/v1"

NO_EXT_PLATFORMS = ("wechat_article", "x")
WECHATSYNC_PLATFORMS = ("zhihu", "csdn", "toutiao", "weibo")
DIRECT_PW_PLATFORMS = ("juejin",)
ALL_PLATFORMS = (*NO_EXT_PLATFORMS, *WECHATSYNC_PLATFORMS, *DIRECT_PW_PLATFORMS)

MODULES = {
    platform: import_module(Path(script).stem)
    for platform, script in graphic_specs.GRAPHIC_DELIVERY_SCRIPTS.items()
}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _manual_fallback_hint(platform_id: str, project_dir: Path | None, x_id: str = "") -> dict[str, Any]:
    """Return a safe, logical-path manual handoff fallback when automated sync fails."""
    files: list[str] = []
    if project_dir is not None:
        if platform_id == "x":
            for rel in (
                f"deliveries/{x_id}/x-article-sync.md" if x_id else "",
                f"deliveries/{x_id}/x-delivery-card.md" if x_id else "",
                f"deliveries/{x_id}/preview-x.html" if x_id else "",
                "article.md",
            ):
                if rel and (project_dir / rel).is_file():
                    files.append(f"project://{rel}")
        else:
            for rel in ("preview.html", "article.md", "brief.json", "weibo-post.json"):
                if (project_dir / rel).is_file():
                    files.append(f"project://{rel}")
    comp = graphic_specs.compliance(platform_id)
    return {
        "mode": "MANUAL_FALLBACK",
        "platform_id": platform_id,
        "files": files,
        "checklist": {
            "ai_disclosure": comp.get("ai_disclosure", ""),
            "originality_claim": comp.get("originality_claim", ""),
            "outbound_link_policy": comp.get("outbound_link_policy", ""),
        },
        "note": "通道失败时使用本地审定产物手工粘贴到平台编辑器，核对声明与预览后再发布，切勿静默重试未知草稿。",
    }


def _clean_card_error(error: str, project_dir: Path) -> str:
    text = _safe_diagnostic(str(error or ""), project_dir)
    text = re.sub(r"(?i)[a-z]:[\\/][^\s'\",;)\]}]+", "<REDACTED_PATH>", text)
    text = re.sub(r"(?i)/(?:Users|home|tmp|var|mnt)[^\s'\",;)\]}]+", "<REDACTED_PATH>", text)
    first = next((line.strip() for line in text.splitlines() if line.strip()), "")
    return first[:200] if first else "UNKNOWN_ERROR"


def _backfill_command(platform_id: str, x_id: str = "") -> str:
    content_id = x_id if re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,79}", x_id, re.I) else "<content_id>"
    return (
        "python scripts/publish_backfill.py --record --project <project> "
        f"--platform {platform_id} --id {content_id} "
        '--url "<real_url>" --published-at "<ISO-8601>" '
        '--account-handle "<public handle>" '
        '--confirmed-by "<name>" --artifact-sha256 <64 hex>'
    )


def _manual_fallback_card(
    platform_id: str,
    project_dir: Path,
    *,
    error: str = "",
    account: str = "",
    x_id: str = "",
    fallback: dict[str, Any] | None = None,
) -> Path:
    """Write a logical-path-only manual handoff card for one failed target."""
    fb = fallback if isinstance(fallback, dict) else _manual_fallback_hint(platform_id, project_dir, x_id)
    comp = graphic_specs.compliance(platform_id)
    checklist = fb.get("checklist") if isinstance(fb.get("checklist"), dict) else {}
    rel = f"receipts/manual-fallback-{platform_id}.md"
    lines = [
        f"# 人工降级交付卡片 — {platform_id}",
        "",
        "- 状态: MANUAL_FALLBACK（未投递 / publish_authorized: false / production_ready: false）",
        f"- 平台: {platform_id}",
        f"- 账号: {account or '未指定'}",
        f"- 失败代码: `{_clean_card_error(error, project_dir)}`",
        f"- 卡片位置: `project://{rel}`",
        "",
        "## 本地审定产物（仅 project:// 逻辑路径）",
    ]
    files = [str(item) for item in (fb.get("files") or []) if str(item).startswith("project://")]
    if files:
        lines.extend(f"- {item}" for item in files)
    else:
        lines.append("- 无可用本地文件；请先从审定项目复制稿件与素材")
    lines.extend(["", "## 合规清单（按平台规则核对）"])
    for key in ("ai_disclosure", "originality_claim", "outbound_link_policy"):
        value = str(comp.get(key) or checklist.get(key) or "见项目规则").strip()
        lines.append(f"- {key}: {value}")
    if platform_id == "toutiao":
        lines.extend([
            "",
            "## 头条交付专项核查（TOUTIAO-1024-DELIVERY.md）",
            "- 正文外链一律转为文末 [1] 编号参考资料，禁止可点击站外 `<a>` 跳转。",
            "- 标题禁用标题党词（震惊/惊爆/吓死/传疯了/99%的人不知道/不看后悔/全网疯传/彻底沸腾）。",
            "- 封面须为 16:9 实图且宽度 >= 800；内文图片宽度 >= 600。",
            "- 单图封面需手工确认，避免误设封面类型导致读回失败。",
        ])
    lines.extend([
        "",
        "## 人工发布后回填命令（仅由本人执行）",
        f"- `{_backfill_command(platform_id, x_id)}`",
        "- 有对应的目标交付回执时，可加 `--package-receipt <project-relative-path>` 绑定回执。",
        "- 状态未知时，先到平台后台人工核对原草稿，再决定下一步。",
        "",
        "> 本卡片不自动投递、不重试未知草稿、不写入 published_url；仅记录人工降级交接。",
    ])
    target = project_dir / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def _x_uses_wechatsync(platform_dir: Path, x_id: str) -> bool:
    """Return True when an X target is an X Article eligible for wechatsync:x draft sync."""
    pdir = Path(platform_dir)
    if x_id and (pdir / "longform" / f"{x_id}.json").is_file():
        return True
    has_post = bool(x_id and (pdir / "posts" / f"{x_id}.json").is_file())
    return (not has_post) and (pdir / "brief.json").is_file() and (pdir / "article.md").is_file()


def _stage_of(platform_id: str, *, x_article_sync: bool = False, wechat_bridge: bool = False) -> str:
    if platform_id == "x" and x_article_sync:
        return "stage3_shared_wechatsync"
    if platform_id == "wechat_article" and wechat_bridge:
        return "stage3_shared_wechatsync"
    if platform_id in NO_EXT_PLATFORMS:
        return "stage2_no_extension"
    if platform_id in WECHATSYNC_PLATFORMS:
        return "stage3_shared_wechatsync"
    return "stage4_direct_playwright"


def _receipt_path(platform_id: str, project_dir: Path, x_id: str = "") -> Path:
    return delivery_runner.canonical_receipt_path(platform_id, project_dir, content_id=x_id)


def _safe_diagnostic(raw: str, project_dir: Path) -> str:
    text = raw or ""
    for value in (str(ROOT), ROOT.as_posix(), str(project_dir), project_dir.as_posix()):
        if value:
            text = text.replace(value, "<PROJECT>")
    text = re.sub(r"(?i)(token from cache\s+)[^\s]+", r"\1<redacted>", text)
    text = re.sub(
        r"(?i)(appid|secret|token|authorization|cookie|password|credential)([\"']?\s*[:=]\s*[\"']?)([^,\s\"'}]+)",
        r"\1\2<redacted>", text,
    )
    text = re.sub(r"(https?://[^\s?]+)\?[^\s]+", r"\1?<redacted>", text)
    return text[-2400:]


def _sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _current_metadata(entry: dict[str, Any]) -> dict[str, Any]:
    """Read the selected target's actual current record (brief or X post)."""
    import graphic_daily
    from contentops.workflow import shared_copy
    project = Path(entry["project_dir"])
    content_id = str(entry.get("content_id") or entry.get("x_id") or "")
    row = {"platform": entry["platform_id"], "account": entry.get("account", ""),
           "content_id": content_id}
    try:
        return shared_copy.document(graphic_daily.target_metadata(project, row))
    except (ValueError, OSError, KeyError, TypeError):
        raise delivery_gate.DraftAuthorityError("TARGET_COPY_UNREADABLE") from None


def _formal_authority(entry: dict[str, Any], context: dict[str, Any], *, preview_required=True):
    """Delegate to the sole current manifest authority (no batch-only bypass)."""
    return delivery_gate._current_formal_stamp(ROOT, entry, context, preview_required=preview_required)


def _native_readback_locator(pid: str, receipt: dict[str, Any]) -> bool:
    if pid == "wechat_article":
        return bool(isinstance(receipt.get("media_id"), str) and receipt["media_id"].strip())
    try:
        parsed = urlsplit(str(receipt.get("draft_url") or ""))
    except ValueError:
        return False
    domain = {"zhihu": "zhihu.com", "csdn": "csdn.net", "juejin": "juejin.cn",
              "toutiao": "toutiao.com", "weibo": "weibo.com"}.get(pid, "")
    host = (parsed.hostname or "").casefold()
    return bool(domain and parsed.scheme == "https" and not parsed.username and not parsed.password
                and parsed.path not in {"", "/"} and (host == domain or host.endswith("." + domain)))


def _execution_receipt_kind(entry: dict[str, Any], metadata: dict[str, Any],
                            receipt: dict[str, Any]) -> str | None:
    pid = entry["platform_id"]
    row = {"platform": pid, "account": metadata.get("account_slug"),
           "content_id": entry.get("content_id") or entry.get("x_id")}
    if (receipt.get("platform") != pid or receipt.get("account_slug") != row["account"]
            or receipt.get("content_id") != row["content_id"]):
        return None
    if not visual_evidence.required(metadata):
        return None
    kind = visual_evidence.current_receipt_kind(Path(entry["project_dir"]), metadata, receipt, row)
    return kind if kind == "DRAFT_READBACK" and _native_readback_locator(pid, receipt) else None


def _failure_result(entry: dict[str, Any], code: str, *, stage: str) -> dict[str, Any]:
    return {"target": entry.get("key") or f"{entry['platform_id']}:{entry.get('account', '')}",
            "platform_id": entry["platform_id"], "stage": stage, "ok": False, "returncode": 2,
            "duration_s": 0.0, "error": code}


def _build_argv(
    platform_id: str,
    platform_dir: Path,
    *,
    execute: bool,
    x_id: str,
    require_upstream_review: bool,
    require_ready: bool = False,
    x_article_sync: bool = False,
    profile_dir: Path | None = None,
    wechat_channel: str = "api",
) -> list[str]:
    argv = ["--project", str(platform_dir)]
    if platform_id == "x":
        argv.extend(["--id", x_id])
        if x_article_sync:
            argv.append("--sync-article-draft")
    elif platform_id == "toutiao":
        # The native HTML is the reviewed artifact. Optional browser screenshots
        # are separately requested, not an implicit batch dependency.
        argv.append("--skip-preview-png")
    if platform_id == "juejin" and profile_dir is not None:
        argv.extend(["--profile", str(profile_dir)])
    if platform_id == "wechat_article" and wechat_channel == "wechatsync":
        argv.extend(["--channel", "wechatsync"])
    if require_upstream_review:
        argv.append("--require-upstream-review")
    if platform_id == "x" and require_ready:
        argv.append("--require-ready")
    if execute:
        argv.append("--execute")
    return argv


def _invoke_platform(
    platform_id: str,
    platform_dir: Path,
    *,
    execute: bool,
    x_id: str,
    require_upstream_review: bool,
    require_ready: bool = False,
    session: dict[str, Any] | None = None,
    profile_dir: Path | None = None,
    wechat_channel: str = "api",
) -> dict[str, Any]:
    mod = MODULES[platform_id]
    pdir = Path(platform_dir).resolve()
    use_x_sync = platform_id == "x" and _x_uses_wechatsync(pdir, x_id)
    wechat_bridge = platform_id == "wechat_article" and wechat_channel == "wechatsync"
    stage_name = _stage_of(platform_id, x_article_sync=use_x_sync, wechat_bridge=wechat_bridge)
    active_session = (
        session
        if session is not None and (platform_id in WECHATSYNC_PLATFORMS or use_x_sync or wechat_bridge)
        else None
    )
    t0 = time.monotonic()

    # Primary seam: invoke the platform module's structured Python runner interface
    # directly (no synthetic CLI argv construction or stdout JSON scraping).
    if callable(getattr(mod, "run_delivery", None)):
        request = delivery_runner.DeliveryRequest(
            platform=platform_id,
            project_dir=pdir,
            execute=execute,
            require_upstream_review=require_upstream_review,
            require_ready=require_ready,
            content_id=x_id,
            x_article_sync=use_x_sync,
            session=active_session,
            profile_dir=profile_dir,
            wechat_channel=wechat_channel,
            emit=False,
        )
        try:
            result = delivery_runner.run_platform_delivery(mod, request)
            assert result is not None
            rc = int(result.returncode)
            receipt_file = result.receipt_path
            if receipt_file is None:
                base_receipt = _receipt_path(platform_id, pdir, x_id)
                receipt_file = (
                    graphic_brief.delivery_receipt_destination(base_receipt, result.receipt)
                    if isinstance(result.receipt, dict)
                    else base_receipt
                )
            else:
                receipt_file = Path(receipt_file)
            try:
                receipt_ref = receipt_file.resolve().relative_to(pdir).as_posix()
            except ValueError:
                receipt_ref = receipt_file.name
            diagnostics: dict[str, Any] = {
                "receipt_ref": receipt_ref,
                "receipt_sha256": hashlib.sha256(receipt_file.read_bytes()).hexdigest()
                if receipt_file.is_file() else None,
            }
            if rc != 0:
                if result.failed_stage:
                    diagnostics["failed_stage"] = str(result.failed_stage)
                if result.reason:
                    diagnostics["reason"] = _safe_diagnostic(str(result.reason), pdir)
                if result.stdout:
                    diagnostics["stdout_tail"] = _safe_diagnostic(result.stdout, pdir)
                if result.stderr:
                    diagnostics["stderr_tail"] = _safe_diagnostic(result.stderr, pdir)
                if not any(k in diagnostics for k in ("failed_stage", "reason", "stdout_tail", "stderr_tail")):
                    diagnostics["message"] = f"platform returned {rc} without a diagnostic"
            return {
                "platform_id": platform_id,
                "stage": stage_name,
                "ok": rc == 0,
                "returncode": rc,
                "duration_s": round(time.monotonic() - t0, 2),
                "error": "" if rc == 0 else f"EXIT_{rc}",
                "diagnostics": diagnostics,
            }
        except Exception as exc:  # noqa: BLE001 - isolate platform errors within a batch
            return {
                "platform_id": platform_id,
                "stage": stage_name,
                "ok": False,
                "returncode": 2,
                "duration_s": round(time.monotonic() - t0, 2),
                "error": f"{type(exc).__name__}: {exc}",
                "diagnostics": {
                    "stdout_tail": "",
                    "stderr_tail": "",
                },
            }

    # Compatibility fallback for legacy / test-monkeypatched stubs exposing only .main(argv).
    argv = _build_argv(
        platform_id,
        pdir,
        execute=execute,
        x_id=x_id,
        require_upstream_review=require_upstream_review,
        require_ready=require_ready,
        x_article_sync=use_x_sync,
        profile_dir=profile_dir,
        wechat_channel=wechat_channel,
    )
    stdout_buffer, stderr_buffer = StringIO(), StringIO()
    try:
        # Platform CLIs print full receipts and diagnostics. Keep that chatter
        # inside the sub-run so batch stdout remains one parseable JSON object.
        with redirect_stdout(stdout_buffer), redirect_stderr(stderr_buffer):
            if active_session is not None:
                rc = int(mod.main(argv, session=active_session))
            else:
                rc = int(mod.main(argv))
        receipt_file = _receipt_path(platform_id, pdir, x_id)
        output = stdout_buffer.getvalue()
        for line_no, char in enumerate(output):
            if char != "{" or (line_no and output[line_no - 1] != "\n"):
                continue
            try:
                candidate, _ = json.JSONDecoder().raw_decode(output[line_no:])
            except ValueError:
                continue
            if isinstance(candidate, dict) and candidate.get("platform") == platform_id:
                receipt_file = graphic_brief.delivery_receipt_destination(receipt_file, candidate)
        diagnostics = {
            "receipt_ref": receipt_file.relative_to(pdir).as_posix(),
            "receipt_sha256": hashlib.sha256(receipt_file.read_bytes()).hexdigest()
            if receipt_file.is_file() else None,
        }
        if rc != 0:
            diagnostics["stdout_tail"] = _safe_diagnostic(stdout_buffer.getvalue(), pdir)
            diagnostics["stderr_tail"] = _safe_diagnostic(stderr_buffer.getvalue(), pdir)
            if not diagnostics["stderr_tail"] and not diagnostics["stdout_tail"]:
                diagnostics["message"] = f"platform returned {rc} without a diagnostic"
        return {
            "platform_id": platform_id,
            "stage": stage_name,
            "ok": rc == 0,
            "returncode": rc,
            "duration_s": round(time.monotonic() - t0, 2),
            "error": "" if rc == 0 else f"EXIT_{rc}",
            "diagnostics": diagnostics,
        }
    except Exception as exc:  # noqa: BLE001 - isolate platform errors within a batch
        return {
            "platform_id": platform_id,
            "stage": stage_name,
            "ok": False,
            "returncode": 2,
            "duration_s": round(time.monotonic() - t0, 2),
            "error": f"{type(exc).__name__}: {exc}",
            "diagnostics": {
                "stdout_tail": _safe_diagnostic(stdout_buffer.getvalue(), pdir),
                "stderr_tail": _safe_diagnostic(stderr_buffer.getvalue(), pdir),
            },
        }


def main(argv: list[str] | None = None) -> int:
    console_io.configure_stdio()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--root", help="Batch project root containing <platform_id>/ subdirs")
    source.add_argument("--manifest", help="daily-manifest.json created by graphic_daily.py")
    parser.add_argument("--platforms", default="", help="Comma-separated platform ids (default: all 7)")
    parser.add_argument("--account", action="append", default=[],
                        help="Manifest account slug to include; repeatable for dry-run")
    parser.add_argument("--confirm-account", action="append", default=[],
                        help="Confirm the observed login as platform:actual_handle (manifest alias or registered identity)")
    parser.add_argument("--x-id", default="", help="Required to include platform 'x' (passed to x_deliver --id)")
    parser.add_argument("--require-upstream-review", action="store_true",
                        help="Forward --require-upstream-review to every platform deliverer")
    parser.add_argument("--refresh-token", action="store_true",
                        help="Force refreshing the WeChatSync bridge token from extension popup")
    parser.add_argument("--wechat-channel", choices=("api", "wechatsync"), default="api",
                        help="WeChat Official Account draft channel: official API (default) or WeChatSync browser bridge (weixin)")
    parser.add_argument("--confirmed-by", default="",
                        help="Named human asserting the formal draft confirmation already recorded by graphic_daily.py draft-confirm (required for non-X execute; must match the recorded reviewer)")
    parser.add_argument("--execute", action="store_true",
                        help="Run all 4 stages; without this flag only Stage 1 offline checks run")
    parser.add_argument("--output", default="", help="Receipt output path (default: <root>/batch-delivery-receipt.json)")
    args = parser.parse_args(argv)
    try:
        with delivery_gate.graphic_batch_lock(ROOT):
            return _run(args)
    except delivery_gate.DraftAuthorityError as exc:
        print(json.dumps({"schema": SCHEMA, "status": "BLOCKED", "reason": exc.code,
                          "remedy": "Use the current daily manifest, reviewed local preview and named account confirmation; reconcile existing receipts without retry."},
                         ensure_ascii=False, indent=2))
        return 2


def _run(args) -> int:
    requested = [p.strip() for p in args.platforms.split(",") if p.strip()] if args.platforms.strip() else []
    unknown = [p for p in requested if p not in MODULES]
    if unknown:
        print(json.dumps({"schema": SCHEMA, "status": "BLOCKED", "reason": "UNKNOWN_PLATFORM", "unknown": unknown},
                         ensure_ascii=False, indent=2))
        return 2

    target_entries: list[dict[str, Any]] = []
    distribution_plan: dict[str, Any] | None = None
    manifest_path: Path | None = None
    manifest_sha256 = ""
    if args.manifest:
        manifest_path = Path(args.manifest).expanduser().resolve()
        try:
            manifest_rel = manifest_path.relative_to(ROOT.resolve()).as_posix()
            import graphic_daily

            graphic_daily.private_path(ROOT, manifest_rel)
            if manifest_path.name != "daily-manifest.json":
                raise ValueError("manifest must be named daily-manifest.json")
        except (ValueError, OSError):
            print(json.dumps({"schema": SCHEMA, "status": "BLOCKED", "reason": "MANIFEST_OUTSIDE_REPO"},
                             ensure_ascii=False, indent=2))
            return 2
        try:
            manifest_bytes = manifest_path.read_bytes()
            manifest_sha256 = hashlib.sha256(manifest_bytes).hexdigest()
            manifest = json.loads(manifest_bytes.decode("utf-8"))
            rows = graphic_daily.validate(ROOT, manifest)
            graphic_daily.validate_batch_layout(ROOT, manifest_path, rows)
            planned = graphic_daily.plan(ROOT, manifest)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            print(json.dumps({"schema": SCHEMA, "status": "BLOCKED", "reason": "MANIFEST_INVALID",
                              "detail": str(exc)}, ensure_ascii=False, indent=2))
            return 2
        plan_by_key = {
            (str(item.get("platform") or ""), str(item.get("account") or "")): item
            for item in planned.get("targets") or []
        }
        distribution_plan = planned.get("distribution") if isinstance(planned.get("distribution"), dict) else None
        selected_accounts = set(args.account)
        for row in rows:
            pid = str(row["platform"])
            if requested and pid not in requested:
                continue
            account = str(row["account"])
            if selected_accounts and account not in selected_accounts:
                continue
            key = f"{pid}:{account}"
            plan_row = plan_by_key.get((pid, account), {})
            if not row.get("skip_reason"):
                state = str(plan_row.get("status") or "BLOCKED")
                blockers = list(plan_row.get("blockers") or [])
                if state == "BLOCKED" or state == "SKIPPED":
                    print(json.dumps({
                        "schema": SCHEMA, "status": "BLOCKED", "reason": "DAILY_PLAN_BLOCKED",
                        "target": key, "blockers": blockers or [state],
                    }, ensure_ascii=False, indent=2))
                    return 2
                if state == "READY_FOR_COPY_REVIEW":
                    print(json.dumps({
                        "schema": SCHEMA, "status": "BLOCKED", "reason": "COPY_REVIEW_REQUIRED",
                        "target": key, "blockers": blockers,
                    }, ensure_ascii=False, indent=2))
                    return 2
            project_dir = graphic_daily.private_path(ROOT, str(row["project"])) if row.get("project") else None
            target_entries.append({
                "key": key,
                "platform_id": pid,
                "project_dir": project_dir,
                "x_id": str(row.get("content_id") or "") if pid == "x" else "",
                "content_id": str(row.get("content_id") or ""),
                "account": account,
                "platform_account": str(row.get("platform_account") or ""),
                "plan_status": str(plan_row.get("status") or "SKIPPED"),
                "research_project": str((manifest.get("editorial", {}).get(account) or {}).get("research_project") or ""),
                "skip_reason": str(row.get("skip_reason") or ""),
            })
        root_dir = manifest_path.parent
        output_default = manifest_path.parent / ("batch-delivery-receipt.json" if args.execute else "batch-delivery-preview.json")
    else:
        root_dir = Path(args.root).expanduser().resolve()
        selected_platforms = requested or list(ALL_PLATFORMS)
        target_entries = [{
            "key": pid,
            "platform_id": pid,
            "project_dir": root_dir / pid,
            "x_id": args.x_id.strip() if pid == "x" else "",
            "content_id": args.x_id.strip() if pid == "x" else "",
            "account": "",
            "skip_reason": "",
        } for pid in selected_platforms]
        output_default = root_dir / "batch-delivery-receipt.json"

    if not target_entries:
        print(json.dumps({"schema": SCHEMA, "status": "BLOCKED", "reason": "NO_TARGETS_SELECTED"},
                         ensure_ascii=False, indent=2))
        return 2
    account_slugs = {str(entry.get("account") or "") for entry in target_entries
                     if not entry.get("skip_reason") and entry.get("account")}
    if args.execute and args.manifest and len(account_slugs) != 1:
        print(json.dumps({
            "schema": SCHEMA, "status": "BLOCKED", "reason": "MULTIPLE_ACCOUNTS_PER_EXECUTION",
            "detail": "执行批次必须只选一个 account；同一浏览器会话不得交付多个账号。",
            "accounts": sorted(account_slugs),
            "remedy": "按账号分别运行 --account <slug>，并为每个平台传入 --confirm-account platform:actual_handle。",
        }, ensure_ascii=False, indent=2))
        return 2
    observed_by_platform: dict[str, str] = {}
    expected_by_platform: dict[str, str] = {}
    execution_account = next(iter(account_slugs)) if len(account_slugs) == 1 else ""
    machine_identity: dict[str, dict[str, Any]] = {}
    if args.execute and args.manifest:
        expected_by_platform = {
            str(entry["platform_id"]): str(entry.get("platform_account") or "").strip()
            for entry in target_entries if not entry.get("skip_reason")
        }
        malformed_confirmations = []
        for value in args.confirm_account:
            raw = str(value).strip()
            platform_id, separator, handle = raw.partition(":")
            if not separator or not platform_id.strip() or not handle.strip():
                malformed_confirmations.append(raw or "<empty>")
                continue
            observed_by_platform[platform_id.strip()] = handle.strip()
        mismatches = [
            {"platform": platform_id, "expected": expected, "observed": observed_by_platform.get(platform_id)}
            for platform_id, expected in expected_by_platform.items()
            if not expected or not account_profiles.identity_matches_confirmed(
                execution_account, platform_id, expected, observed_by_platform.get(platform_id, ""),
            )
        ]
        if mismatches or malformed_confirmations:
            print(json.dumps({
                "schema": SCHEMA, "status": "BLOCKED", "reason": "PLATFORM_ACCOUNT_IDENTITY_MISMATCH",
                "mismatches": mismatches, "malformed_confirmations": malformed_confirmations,
                "detail": "执行前人工读取各平台当前登录 handle；必须匹配清单账号或该账号已登记的身份。",
            }, ensure_ascii=False, indent=2))
            return 2
    selected = [entry["key"] for entry in target_entries]
    context: dict[str, Any] | None = None
    if args.manifest and manifest_path is not None:
        context = {"path": manifest_path, "manifest_sha256": manifest_sha256,
                   "confirmed_by": str(args.confirmed_by or ""),
                   "observed": dict(observed_by_platform)}

    # Stage 1: offline gate / dry-run across every selected platform.
    stage1_results: dict[str, dict[str, Any]] = {}
    ready: list[str] = []
    authority_by_key: dict[str, dict[str, Any]] = {}
    entry_by_key = {entry["key"]: entry for entry in target_entries}
    require_upstream_review = bool(args.require_upstream_review or args.manifest)
    for key in selected:
        entry = entry_by_key[key]
        pid = str(entry["platform_id"])
        pdir = entry.get("project_dir")
        if entry.get("skip_reason"):
            stage1_results[key] = {
                "target": key, "platform_id": pid, "stage": "stage1_offline_gate", "ok": False,
                "skipped": True, "returncode": 0, "duration_s": 0.0,
                "error": str(entry["skip_reason"]),
            }
            continue
        if pdir is None or not Path(pdir).is_dir():
            stage1_results[key] = {
                "target": key, "platform_id": pid, "stage": "stage1_offline_gate", "ok": False,
                "returncode": 2, "duration_s": 0.0, "error": "PLATFORM_DIR_MISSING",
            }
            continue
        x_id = str(entry.get("x_id") or args.x_id or "").strip() if pid == "x" else ""
        if pid == "x" and not x_id:
            stage1_results[key] = {
                "target": key, "platform_id": pid, "stage": "stage1_offline_gate", "ok": False,
                "skipped": True, "returncode": 0, "duration_s": 0.0,
                "error": "X_CONTENT_ID_NOT_PROVIDED",
            }
            continue
        if (args.execute and not args.manifest and pid != "x"
                and callable(getattr(MODULES[pid], "run_delivery", None))):
            # The structured run_delivery seam bypasses each native CLI's own
            # refuse_unreviewed_execute() entry guard. A legacy --root execute
            # has no manifest authority, so refuse before preview, login probe
            # or transport and never report an external attempt.
            with redirect_stdout(StringIO()):
                refused = delivery_gate.refuse_unreviewed_execute(pid, Path(pdir))
            if refused:
                stage1_results[key] = {
                    "target": key, "platform_id": pid, "stage": "stage1_offline_gate",
                    "ok": False, "returncode": 2, "duration_s": 0.0,
                    "error": "FORMAL_DRAFT_AUTHORITY_REQUIRED",
                    "refused": "LEGACY_ROOT_EXECUTE_REQUIRES_CURRENT_MANIFEST",
                }
                continue
        if args.execute and args.manifest and pid != "x":
            # Formal execute consumes the EXISTING human-reviewed actual
            # preview; re-rendering here would invalidate its signature.
            try:
                stamp, _ = _formal_authority(entry, context, preview_required=True)
            except delivery_gate.DraftAuthorityError as exc:
                stage1_results[key] = {
                    "target": key, "platform_id": pid, "stage": "stage1_offline_gate",
                    "ok": False, "returncode": 2, "duration_s": 0.0, "error": exc.code,
                }
                continue
            authority_by_key[key] = stamp
            stage1_results[key] = {
                "target": key, "platform_id": pid, "stage": "stage1_offline_gate",
                "ok": True, "returncode": 0, "duration_s": 0.0, "error": "",
                "evidence_kind": "REVIEWED_LOCAL_PREVIEW",
                "receipt_sha256": stamp["handoff_receipt_sha256"],
            }
            ready.append(key)
            continue
        res = _invoke_platform(
            pid, Path(pdir), execute=False, x_id=x_id,
            require_upstream_review=require_upstream_review,
            require_ready=bool(args.manifest),
        )
        res["stage"] = "stage1_offline_gate"
        res["target"] = key
        stage1_results[key] = res
        if res["ok"]:
            ready.append(key)

    exec_results: dict[str, dict[str, Any]] = {}
    bridge_sessions_opened = 0

    def _authority_error(key: str, *, preview_required: bool = True) -> str | None:
        entry = entry_by_key[key]
        if entry["platform_id"] == "x" or not args.manifest:
            return None
        try:
            stamp, _ = _formal_authority(entry, context, preview_required=preview_required)
        except delivery_gate.DraftAuthorityError as exc:
            return exc.code
        if stamp != authority_by_key.get(key):
            return "CURRENT_AUTHORITY_CHANGED"
        return None

    def _invoke_execute(key: str, *, session: dict[str, Any] | None = None,
                        profile_dir: Path | None = None) -> dict[str, Any]:
        entry = entry_by_key[key]
        pid = str(entry["platform_id"])
        x_id = str(entry.get("x_id") or args.x_id or "").strip()
        pdir = Path(entry["project_dir"])
        stage = _stage_of(pid, x_article_sync=pid == "x" and _x_uses_wechatsync(pdir, x_id),
                          wechat_bridge=pid == "wechat_article" and args.wechat_channel == "wechatsync")
        common = dict(execute=True, x_id=x_id, require_upstream_review=require_upstream_review,
                      require_ready=bool(args.manifest), session=session, profile_dir=profile_dir,
                      wechat_channel=args.wechat_channel)
        if pid == "x" or not args.manifest:
            if (not args.manifest and pid != "x"
                    and callable(getattr(MODULES[pid], "run_delivery", None))):
                return {**_failure_result(entry, "FORMAL_DRAFT_AUTHORITY_REQUIRED", stage=stage),
                        "external_attempted": False}
            return _invoke_platform(pid, pdir, **common)
        code = _authority_error(key)
        if code:
            return _failure_result(entry, code, stage=stage)
        try:
            with delivery_gate.reviewed_draft_execution(ROOT, entry, context, authority_by_key[key]):
                res = _invoke_platform(pid, pdir, **common)
        except delivery_gate.DraftAuthorityError as exc:
            return {**_failure_result(entry, exc.code, stage=stage), "external_attempted": False}
        # The adapter has replaced its preview receipt with a terminal result.
        # The independent signed source/rendition and current manifest still
        # must agree; never pretend a stale approval remains current.
        if _authority_error(key, preview_required=False):
            return {**_failure_result(entry, "RECONCILIATION_REQUIRED_AUTHORITY_CHANGED", stage=stage),
                    "external_attempted": True}
        if res.get("ok"):
            receipt_path = _receipt_path(pid, pdir, x_id)
            new_doc = None
            if receipt_path.is_file():
                try:
                    loaded = json.loads(receipt_path.read_text(encoding="utf-8"))
                    new_doc = loaded if isinstance(loaded, dict) else None
                except (OSError, ValueError):
                    new_doc = None
            kind = _execution_receipt_kind(entry, _current_metadata(entry), new_doc or {})
            if kind is None or not new_doc:
                return {**_failure_result(entry, "CURRENT_HANDOFF_RECEIPT_REQUIRED", stage=stage),
                        "external_attempted": True}
            res["evidence_kind"] = kind
        res["external_attempted"] = True
        res["authority"] = authority_by_key.get(key)
        return res

    if args.execute:
        def _release_rank(key: str) -> int:
            pid = str(entry_by_key[key]["platform_id"])
            order = (distribution_plan or {}).get("effective_release_order") or list(ALL_PLATFORMS)
            return order.index(pid) if pid in order else len(order)

        ordered_ready = sorted(ready, key=_release_rank)

        def _uses_wcs(key: str) -> bool:
            entry = entry_by_key[key]
            pid = str(entry["platform_id"])
            if pid in WECHATSYNC_PLATFORMS:
                return True
            if pid == "wechat_article":
                return args.wechat_channel == "wechatsync"
            if pid == "x":
                return _x_uses_wechatsync(
                    Path(entry["project_dir"]),
                    str(entry.get("x_id") or args.x_id or "").strip(),
                )
            return False

        # Stage 2: non-extension channels (official API / manual X short-post card).
        for key in ordered_ready:
            entry = entry_by_key[key]
            pid = str(entry["platform_id"])
            if pid in NO_EXT_PLATFORMS and not _uses_wcs(key):
                exec_results[key] = _invoke_execute(key)

        # Stage 3: single shared WeChatSync Chromium session for bridge platforms (including X Articles).
        wcs_ready = [key for key in ordered_ready if _uses_wcs(key)]
        if wcs_ready:
            try:
                from playwright.sync_api import sync_playwright

                wcs_bridge.ensure_playwright_browsers_path()
                with sync_playwright() as pw:
                    bridge_sessions_opened += 1
                    bridge_profile = (
                        account_profiles.wechatsync_profile_dir(execution_account)
                        if args.manifest and execution_account else None
                    )
                    with wcs_bridge.bridge_session(
                        pw, open_url="about:blank", refresh_token=args.refresh_token,
                        profile_dir=bridge_profile,
                    ) as session:
                        bridge_checks: dict[str, dict[str, Any]] = {}
                        bridge_probe_error = ""
                        bridge_expected = {
                            entry_by_key[key]["platform_id"]:
                                expected_by_platform[entry_by_key[key]["platform_id"]]
                            for key in wcs_ready
                            if entry_by_key[key]["platform_id"] in expected_by_platform
                            and entry_by_key[key]["platform_id"] != "wechat_article"
                        }
                        if "x" in bridge_expected:
                            bridge_expected["x"] = account_profiles.expected_identity(execution_account, "x")

                        if bridge_expected:
                            session["_expected_accounts"] = bridge_expected
                            try:
                                observed_accounts = wcs_bridge.session_accounts(session)
                                verification = account_profiles.verify_logged_in_identity(
                                    expected_by_platform=bridge_expected,
                                    observed=observed_accounts,
                                    account_slug=execution_account,
                                )
                                bridge_checks = verification["platforms"]
                            except Exception as exc:  # noqa: BLE001
                                bridge_probe_error = f"ACCOUNT_IDENTITY_PROBE_FAILED: {type(exc).__name__}"
                        for key in wcs_ready:
                            entry = entry_by_key[key]
                            pid = str(entry["platform_id"])
                            if pid in bridge_expected:
                                check = bridge_checks.get(pid)
                                if bridge_probe_error or not check or not check.get("ok"):
                                    observed = (check or {}).get("observed") or ""
                                    reason = (check or {}).get("reason") or bridge_probe_error or "ACCOUNT_MISMATCH"
                                    machine_identity[pid] = {
                                        "ok": False,
                                        "expected": bridge_expected.get(pid, ""),
                                        "observed": observed,
                                        "reason": reason,
                                        "method": "wechatsync_popup_probe",
                                        "machine_verified": False,
                                    }
                                    exec_results[key] = {
                                        "target": key,
                                        "platform_id": pid,
                                        "stage": "stage3_shared_wechatsync",
                                        "ok": False,
                                        "returncode": 2,
                                        "duration_s": 0.0,
                                        "error": (
                                            f"ACCOUNT_IDENTITY_MISMATCH: expected={bridge_expected.get(pid)!r} "
                                            f"observed={observed!r} reason={reason}"
                                        ),
                                        "identity": machine_identity[pid],
                                    }
                                    continue
                                machine_identity[pid] = {
                                    "ok": True,
                                    "expected": bridge_expected.get(pid, ""),
                                    "observed": check.get("observed") or "",
                                    "reason": "MATCHED",
                                    "method": "wechatsync_popup_probe",
                                    "machine_verified": True,
                                }
                            exec_results[key] = _invoke_execute(key, session=session)
            except Exception as exc:  # noqa: BLE001 - report bridge failure cleanly
                for key in wcs_ready:
                    if key not in exec_results:
                        exec_results[key] = {
                            "target": key,
                            "platform_id": entry_by_key[key]["platform_id"],
                            "stage": "stage3_shared_wechatsync",
                            "ok": False,
                            "returncode": 2,
                            "duration_s": 0.0,
                            "error": f"BRIDGE_SESSION_ERROR: {type(exc).__name__}: {exc}",
                        }

        # Stage 4: direct Playwright channel (profile lock already released by Stage 3).
        for key in ordered_ready:
            entry = entry_by_key[key]
            pid = str(entry["platform_id"])
            if pid in DIRECT_PW_PLATFORMS:
                juejin_profile = (
                    account_profiles.juejin_profile_dir(execution_account)
                    if args.manifest and execution_account else None
                )
                expected_alias = expected_by_platform.get(pid, "")
                if juejin_profile is not None and expected_alias:
                    try:
                        from contentops.platforms import juejin_delivery

                        probe = juejin_delivery.probe_juejin_login(juejin_profile)
                    except Exception as exc:  # noqa: BLE001
                        probe = {"ok": False, "reason": f"PROBE_FAILED:{type(exc).__name__}"}
                    observed_name = str((probe or {}).get("user_name") or "")
                    matched = account_profiles.juejin_identity_matches(
                        execution_account, expected_alias, probe)
                    machine_identity[pid] = {
                        "ok": matched,
                        "expected": expected_alias,
                        "observed": observed_name,
                        "reason": ("MATCHED" if matched else (
                            "ACCOUNT_MISMATCH" if (probe or {}).get("ok")
                            else str((probe or {}).get("reason") or "NOT_LOGGED_IN"))),
                        "method": "juejin_api_probe",
                        "machine_verified": matched,
                    }
                    if not matched:
                        exec_results[key] = {
                            "target": key,
                            "platform_id": pid,
                            "stage": "stage4_direct_playwright",
                            "ok": False,
                            "returncode": 2,
                            "duration_s": 0.0,
                            "error": (
                                f"ACCOUNT_IDENTITY_MISMATCH: expected={expected_alias!r} "
                                f"observed={observed_name!r} reason={machine_identity[pid]['reason']}"
                            ),
                            "identity": machine_identity[pid],
                        }
                        continue
                exec_results[key] = _invoke_execute(key, profile_dir=juejin_profile)

    final_results = []
    for key in selected:
        s1 = stage1_results[key]
        ex = exec_results.get(key)
        entry = entry_by_key[key]
        is_ok = bool(ex["ok"]) if (args.execute and ex is not None) else bool(s1["ok"] and not s1.get("skipped"))
        is_skipped = bool(s1.get("skipped") or entry.get("skip_reason"))
        fallback = (
            _manual_fallback_hint(
                str(entry["platform_id"]),
                Path(entry["project_dir"]) if entry.get("project_dir") else None,
                str(entry.get("x_id") or args.x_id or "").strip(),
            )
            if (args.execute and ex is not None and not ex.get("ok") and not is_skipped)
            else None
        )
        if fallback is not None and entry.get("project_dir"):
            project_dir = Path(entry["project_dir"])
            if project_dir.is_dir():
                try:
                    _manual_fallback_card(
                        str(entry["platform_id"]),
                        project_dir,
                        error=str((ex or {}).get("error") or ""),
                        account=str(entry.get("account") or entry.get("platform_account") or ""),
                        x_id=str(entry.get("x_id") or args.x_id or "").strip(),
                        fallback=fallback,
                    )
                    fallback["fallback_card"] = (
                        f"project://receipts/manual-fallback-{entry['platform_id']}.md"
                    )
                except OSError:
                    pass
        final_results.append({
            "target": key,
            "platform_id": entry["platform_id"],
            "project": str(entry.get("project_dir") or ""),
            "account": entry.get("account", ""),
            "platform_account": entry.get("platform_account", ""),
            "account_confirmation": ({
                "expected_handle": entry.get("platform_account") or "",
                "observed_handle": (
                    machine_identity[str(entry["platform_id"])].get("observed")
                    if str(entry["platform_id"]) in machine_identity
                    else observed_by_platform.get(str(entry["platform_id"]))
                ),
                "method": (
                    machine_identity[str(entry["platform_id"])].get("method")
                    if str(entry["platform_id"]) in machine_identity
                    else "operator_attestation"
                ),
                "machine_verified": bool(
                    machine_identity.get(str(entry["platform_id"]), {}).get("machine_verified")
                ),
            } if args.execute and args.manifest else None),
            "account_confirmed": bool(
                args.execute and args.manifest
                and bool(entry.get("platform_account"))
                and account_profiles.identity_matches_confirmed(
                    execution_account, str(entry["platform_id"]), str(entry["platform_account"]),
                    observed_by_platform.get(str(entry["platform_id"]), ""),
                )
                and (
                    str(entry["platform_id"]) not in machine_identity
                    or machine_identity[str(entry["platform_id"])].get("ok") is True
                )
            ),
            "stage1": s1,
            "execute": ex,
            "manual_fallback": fallback,
            "ok": is_ok,
            "skipped": is_skipped,
        })

    non_skipped = [r for r in final_results if not r["skipped"]]
    succeeded = sum(1 for r in non_skipped if r["ok"])
    all_ok = bool(non_skipped) and succeeded == len(non_skipped)

    payload = {
        "schema": SCHEMA,
        "generated_at": _now(),
        "root": str(root_dir),
        "mode": "execute" if args.execute else "dry_run",
        "required_gates": {"upstream_review": require_upstream_review, "x_ready": bool(args.manifest)},
        "distribution": distribution_plan,
        "selected": selected,
        "ready_after_stage1": ready,
        "bridge_sessions_opened": bridge_sessions_opened,
        "succeeded": succeeded,
        "failed": len(non_skipped) - succeeded,
        "skipped": sum(1 for r in final_results if r["skipped"]),
        "verified_draft_readbacks": sum(
            1 for r in final_results if (r.get("execute") or {}).get("evidence_kind") == "DRAFT_READBACK"
        ),
        "status": (
            ("BATCH_VERIFIED" if all_ok else "BATCH_PARTIAL_OR_FAILED")
            if args.execute
            else ("DRY_RUN_READY" if all_ok else "DRY_RUN_BLOCKED")
        ),
        "results": final_results,
    }

    out_path = Path(args.output).expanduser().resolve() if args.output else output_default
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2), flush=True)
    return 0 if all_ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
