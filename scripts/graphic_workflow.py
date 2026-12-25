#!/usr/bin/env python3
"""One entry point for the GZH and X editorial workflows: verify and describe.

Usage:
    python scripts/graphic_workflow.py status --workflow gzh
    python scripts/graphic_workflow.py plan --workflow x --json

GZH is installed by the operator outside this repository and is never
copied into it; X is this repository's own manual-only editorial gate. The
command verifies the workspace and prints the operator operations. It never
executes a workflow step, calls a platform API, starts the Easel host, drafts,
or publishes.

The XHS (Xiaohongshu) graphic workflow was removed on 2026-11-09 by operator
instruction: the whole Xiaohongshu platform belongs to the VIDEO line, so no
graphic workflow, adapter or lock remains in the repository.

For ``x``, ``--root`` means the repository root (default: this checkout) and
``--account`` / ``--project`` override the default account and project paths.

Exit codes: 0 = verified/plan printed, 4 = BLOCKED.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.platforms.registry import load_platforms, workflow_routes  # noqa: E402

_ROUTE = {"gzh": "wechat_article", "x": "x"}


def _module(workflow: str):
    if workflow == "gzh":
        from contentops.gzh import runtime as module
    elif workflow == "x":
        from contentops.x import runtime as module
    else:  # pragma: no cover - argparse restricts the value
        raise SystemExit(f"unknown workflow {workflow!r}")
    return module


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("status", "verify", "plan"))
    parser.add_argument("--workflow", choices=("gzh", "x", "video"), required=True)
    parser.add_argument("--root", default=None,
                        help="workflow root for gzh, or the repository root for x")
    parser.add_argument("--lock", default=None,
                        help="trusted lock (default: runtime/<workflow>-runtime.lock.json)")
    parser.add_argument("--account", default=None, help="x only: account JSON path")
    parser.add_argument("--project", default=None, help="project directory for x, or the finished film for video handoff")
    parser.add_argument("--handoff", action="store_true",
                        help="video only: delegate reviewed local packaging, never an uploader or draft.")
    parser.add_argument("--platform", action="append", default=[], help="video handoff: select a target (repeatable)")
    parser.add_argument("--tid", default="", help="video handoff: chosen Bilibili category")
    parser.add_argument("--thumbnails", action="store_true", help="video handoff: mechanical frame previews")
    parser.add_argument("--variant", choices=("horizontal", "vertical"), help="video handoff: require exact orientation")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if args.workflow == "video":
        known = load_platforms(ROOT)
        routes = [
            item for item in workflow_routes(ROOT)
            if item["platform_id"] in known and known[item["platform_id"]].pipeline == "VIDEO"
        ]
        from contentops.platforms import adaptation, video_specs
        for row in routes:
            if row["platform_id"] == "youtube":
                row.update(account_assignment="NEEDS_OWNER_ACTION", native_slot_support="UNSUPPORTED",
                           native_draft_verified=False, live_platform_verification="NOT_RUN")
        spec_only = [{"platform_id": pid, "registry_row": False,
                      "native_slot_support": "LOCAL_ONLY" if pid in adaptation.CORE_VIDEO else "UNSUPPORTED",
                      "requires_declared_account": True, "primary_command": "scripts/make_content.py",
                      "native_draft_verified": False, "live_platform_verification": "NOT_RUN",
                      "publish_authorized": False}
                     for pid in video_specs.platform_ids() if pid not in known]
        result = {
            "schema": "contentops.video-workflow-status/v1",
            "spec_only_video_targets": spec_only,
            "state": "DESCRIBE_ONLY",
            "routes": routes,
            "publish_authorized": False,
            "production_ready": False,
            "skill_declared": False,
        }
        if args.handoff:
            if not args.project:
                result["state"] = "BLOCKED"
                result["code"] = "PROJECT_REQUIRED"
                result["detail"] = "视频本地交接需要现有项目目录"
                print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else result)
                return 4
            import importlib.util
            spec = importlib.util.spec_from_file_location(
                "video_deliver", ROOT / "scripts" / "video_deliver.py")
            deliver = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(deliver)
            # Legacy entry delegates to one packer. No registry-wide fan-out, no
            # uploader argv and no second attempt if the packer blocks.
            options = ["pack", "--project", args.project]
            if args.platform:
                options.extend(["--platforms", ",".join(args.platform)])
            if args.tid:
                options.extend(["--tid", args.tid])
            if args.variant:
                options.extend(["--variant", args.variant])
            if args.thumbnails:
                options.append("--thumbnails")
            with contextlib.redirect_stdout(io.StringIO()) as output:
                pack_code = deliver.main(options)
            packet = json.loads(output.getvalue())
            result["handoff"] = {"platform_ids": [row["platform_id"] for row in packet.get("platforms", [])],
                                 "package": packet, "pack_exit": pack_code, "execute": False,
                                 "publish_authorized": False, "production_ready": False}
            result["state"] = "LOCAL_HANDOFF_READY" if pack_code == 0 else "BLOCKED"
        print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else result)
        return 0 if result["state"] != "BLOCKED" else 4

    module = _module(args.workflow)
    if args.workflow == "gzh":
        blocked = module.GzhBlocked
    else:
        blocked = module.XBlocked

    lock_path = Path(args.lock) if args.lock else None
    root = Path(args.root) if args.root else None

    try:
        if args.workflow == "x":
            repo_root = root or ROOT
            account = Path(args.account) if args.account else None
            project = Path(args.project) if args.project else None
            if args.command == "status":
                result = module.status(repo_root=repo_root, account=account, project=project)
            elif args.command == "verify":
                result = module.verify(repo_root=repo_root, account=account, project=project)
            else:
                result = module.plan(repo_root=repo_root, account=account, project=project)
        elif args.command == "status":
            result = module.status(root, lock_path=lock_path, repo_root=ROOT)
        elif args.command == "verify":
            result = module.verify(module.locate_root(root, repo_root=ROOT),
                                   module.load_lock(lock_path), repo_root=ROOT)
        else:
            result = module.plan(root, lock_path=lock_path, repo_root=ROOT)
    except blocked as exc:
        result = {"state": "BLOCKED", "code": exc.code, "detail": exc.detail}

    route = workflow_routes(ROOT, _ROUTE[args.workflow])[0]
    result = dict(result)
    result["transport_route"] = route
    result["publish_authorized"] = False
    result["production_ready"] = False

    print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else result)
    return 0 if result.get("state") != "BLOCKED" else 4


if __name__ == "__main__":
    raise SystemExit(main())
