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
from io import StringIO
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import csdn_deliver  # noqa: E402
import gzh_deliver  # noqa: E402
import juejin_deliver  # noqa: E402
import toutiao_deliver  # noqa: E402
import weibo_deliver  # noqa: E402
import x_deliver  # noqa: E402
import zhihu_deliver  # noqa: E402
from contentops.platforms import wcs_bridge  # noqa: E402

SCHEMA = "contentops.batch-deliver/v1"

NO_EXT_PLATFORMS = ("wechat_article", "x")
WECHATSYNC_PLATFORMS = ("zhihu", "csdn", "toutiao", "weibo")
DIRECT_PW_PLATFORMS = ("juejin",)
ALL_PLATFORMS = (*NO_EXT_PLATFORMS, *WECHATSYNC_PLATFORMS, *DIRECT_PW_PLATFORMS)

MODULES = {
    "wechat_article": gzh_deliver,
    "x": x_deliver,
    "zhihu": zhihu_deliver,
    "csdn": csdn_deliver,
    "toutiao": toutiao_deliver,
    "weibo": weibo_deliver,
    "juejin": juejin_deliver,
}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _stage_of(platform_id: str) -> str:
    if platform_id in NO_EXT_PLATFORMS:
        return "stage2_no_extension"
    if platform_id in WECHATSYNC_PLATFORMS:
        return "stage3_shared_wechatsync"
    return "stage4_direct_playwright"


def _build_argv(
    platform_id: str,
    platform_dir: Path,
    *,
    execute: bool,
    x_id: str,
    require_upstream_review: bool,
) -> list[str]:
    argv = ["--project", str(platform_dir)]
    if platform_id == "x":
        argv.extend(["--id", x_id])
    if require_upstream_review:
        argv.append("--require-upstream-review")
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
    session: dict[str, Any] | None = None,
) -> dict[str, Any]:
    mod = MODULES[platform_id]
    argv = _build_argv(
        platform_id,
        platform_dir,
        execute=execute,
        x_id=x_id,
        require_upstream_review=require_upstream_review,
    )
    t0 = time.monotonic()
    try:
        # Platform CLIs print full receipts and diagnostics. Keep that chatter
        # inside the sub-run so batch stdout remains one parseable JSON object.
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            if session is not None and platform_id in WECHATSYNC_PLATFORMS:
                rc = int(mod.main(argv, session=session))
            else:
                rc = int(mod.main(argv))
        return {
            "platform_id": platform_id,
            "stage": _stage_of(platform_id),
            "ok": rc == 0,
            "returncode": rc,
            "duration_s": round(time.monotonic() - t0, 2),
            "error": "" if rc == 0 else f"EXIT_{rc}",
        }
    except Exception as exc:  # noqa: BLE001 - isolate platform errors within a batch
        return {
            "platform_id": platform_id,
            "stage": _stage_of(platform_id),
            "ok": False,
            "returncode": 2,
            "duration_s": round(time.monotonic() - t0, 2),
            "error": f"{type(exc).__name__}: {exc}",
        }


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--root", help="Batch project root containing <platform_id>/ subdirs")
    source.add_argument("--manifest", help="daily-manifest.json created by graphic_daily.py")
    parser.add_argument("--platforms", default="", help="Comma-separated platform ids (default: all 7)")
    parser.add_argument("--x-id", default="", help="Required to include platform 'x' (passed to x_deliver --id)")
    parser.add_argument("--require-upstream-review", action="store_true",
                        help="Forward --require-upstream-review to every platform deliverer")
    parser.add_argument("--refresh-token", action="store_true",
                        help="Force refreshing the WeChatSync bridge token from extension popup")
    parser.add_argument("--execute", action="store_true",
                        help="Run all 4 stages; without this flag only Stage 1 offline checks run")
    parser.add_argument("--output", default="", help="Receipt output path (default: <root>/batch-delivery-receipt.json)")
    args = parser.parse_args(argv)

    requested = [p.strip() for p in args.platforms.split(",") if p.strip()] if args.platforms.strip() else []
    unknown = [p for p in requested if p not in MODULES]
    if unknown:
        print(json.dumps({"schema": SCHEMA, "status": "BLOCKED", "reason": "UNKNOWN_PLATFORM", "unknown": unknown},
                         ensure_ascii=False, indent=2))
        return 2

    target_entries: list[dict[str, Any]] = []
    if args.manifest:
        manifest_path = Path(args.manifest).expanduser().resolve()
        try:
            manifest_path.relative_to(ROOT.resolve())
        except ValueError:
            print(json.dumps({"schema": SCHEMA, "status": "BLOCKED", "reason": "MANIFEST_OUTSIDE_REPO"},
                             ensure_ascii=False, indent=2))
            return 2
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            import graphic_daily

            rows = graphic_daily.validate(ROOT, manifest)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            print(json.dumps({"schema": SCHEMA, "status": "BLOCKED", "reason": "MANIFEST_INVALID",
                              "detail": str(exc)}, ensure_ascii=False, indent=2))
            return 2
        for row in rows:
            pid = str(row["platform"])
            if requested and pid not in requested:
                continue
            account = str(row["account"])
            key = f"{pid}:{account}"
            project_dir = graphic_daily.private_path(ROOT, str(row["project"])) if row.get("project") else None
            target_entries.append({
                "key": key,
                "platform_id": pid,
                "project_dir": project_dir,
                "x_id": str(row.get("content_id") or "") if pid == "x" else "",
                "account": account,
                "skip_reason": str(row.get("skip_reason") or ""),
            })
        root_dir = manifest_path.parent
        output_default = manifest_path.parent / "batch-delivery-receipt.json"
    else:
        root_dir = Path(args.root).expanduser().resolve()
        selected_platforms = requested or list(ALL_PLATFORMS)
        target_entries = [{
            "key": pid,
            "platform_id": pid,
            "project_dir": root_dir / pid,
            "x_id": args.x_id.strip() if pid == "x" else "",
            "account": "",
            "skip_reason": "",
        } for pid in selected_platforms]
        output_default = root_dir / "batch-delivery-receipt.json"

    if not target_entries:
        print(json.dumps({"schema": SCHEMA, "status": "BLOCKED", "reason": "NO_TARGETS_SELECTED"},
                         ensure_ascii=False, indent=2))
        return 2
    selected = [entry["key"] for entry in target_entries]

    # Stage 1: offline gate / dry-run across every selected platform.
    stage1_results: dict[str, dict[str, Any]] = {}
    ready: list[str] = []
    entry_by_key = {entry["key"]: entry for entry in target_entries}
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
        res = _invoke_platform(
            pid, Path(pdir), execute=False, x_id=x_id,
            require_upstream_review=args.require_upstream_review,
        )
        res["stage"] = "stage1_offline_gate"
        res["target"] = key
        stage1_results[key] = res
        if res["ok"]:
            ready.append(key)

    exec_results: dict[str, dict[str, Any]] = {}
    bridge_sessions_opened = 0

    if args.execute:
        # Stage 2: non-extension channels (official API / manual card).
        for key in ready:
            entry = entry_by_key[key]
            pid = str(entry["platform_id"])
            if pid in NO_EXT_PLATFORMS:
                exec_results[key] = _invoke_platform(
                    pid, Path(entry["project_dir"]), execute=True,
                    x_id=str(entry.get("x_id") or args.x_id or "").strip(),
                    require_upstream_review=args.require_upstream_review,
                )

        # Stage 3: single shared WeChatSync Chromium session for up to 4 platforms.
        wcs_ready = [key for key in ready if entry_by_key[key]["platform_id"] in WECHATSYNC_PLATFORMS]
        if wcs_ready:
            try:
                from playwright.sync_api import sync_playwright

                wcs_bridge.ensure_playwright_browsers_path()
                with sync_playwright() as pw:
                    bridge_sessions_opened += 1
                    with wcs_bridge.bridge_session(
                        pw, open_url="about:blank", refresh_token=args.refresh_token
                    ) as session:
                        for key in wcs_ready:
                            entry = entry_by_key[key]
                            pid = str(entry["platform_id"])
                            exec_results[key] = _invoke_platform(
                                pid, Path(entry["project_dir"]), execute=True,
                                x_id=str(entry.get("x_id") or args.x_id or "").strip(),
                                require_upstream_review=args.require_upstream_review,
                                session=session,
                            )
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
        for key in ready:
            entry = entry_by_key[key]
            pid = str(entry["platform_id"])
            if pid in DIRECT_PW_PLATFORMS:
                exec_results[key] = _invoke_platform(
                    pid, Path(entry["project_dir"]), execute=True,
                    x_id=str(entry.get("x_id") or args.x_id or "").strip(),
                    require_upstream_review=args.require_upstream_review,
                )

    final_results = []
    for key in selected:
        s1 = stage1_results[key]
        ex = exec_results.get(key)
        final_results.append({
            "target": key,
            "platform_id": entry_by_key[key]["platform_id"],
            "project": str(entry_by_key[key].get("project_dir") or ""),
            "stage1": s1,
            "execute": ex,
            "ok": bool(ex["ok"]) if (args.execute and ex is not None) else bool(s1["ok"] and not s1.get("skipped")),
            "skipped": bool(s1.get("skipped") or entry_by_key[key].get("skip_reason")),
        })

    non_skipped = [r for r in final_results if not r["skipped"]]
    succeeded = sum(1 for r in non_skipped if r["ok"])
    all_ok = bool(non_skipped) and succeeded == len(non_skipped)

    payload = {
        "schema": SCHEMA,
        "generated_at": _now(),
        "root": str(root_dir),
        "mode": "execute" if args.execute else "dry_run",
        "selected": selected,
        "ready_after_stage1": ready,
        "bridge_sessions_opened": bridge_sessions_opened,
        "succeeded": succeeded,
        "failed": len(non_skipped) - succeeded,
        "skipped": sum(1 for r in final_results if r["skipped"]),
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
