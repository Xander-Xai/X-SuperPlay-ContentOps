#!/usr/bin/env python3
"""Pack one finished film into per-platform delivery sets, and hand them over."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.platforms import video_delivery, video_package, video_specs  # noqa: E402
from contentops.platforms.video_delivery_ops import pack as _pack_ops  # noqa: E402
from contentops.platforms.video_delivery_ops.inspect import (  # noqa: E402
    _NEXT_ACTIONS, _inspect_locked, _status_step, inspect_video_status,
)
from contentops.platforms.video_delivery_ops.pack import (  # noqa: E402
    DELIVERY_DIR, DISPATCH_REFUSED_EXIT, DISPATCH_SUCCESS, SAU_ROOT, SAU_VENV_BIN,
    _caption_package_reference, _category_sources, _delivery_summary, _load_or_pack,
    _package_ref, _project_platform_copy, _resolve_tid, _resolve_uploader, _stamp,
    _stored_delivery, _verify_package_captions, _verify_thumbnails, _write,
    dispatch_exit_code, pack,
)
from contentops.platforms.video_delivery_ops.record import (  # noqa: E402
    _metric_windows, _publication_status, record,
)
from contentops.platforms.video_delivery_ops.selection import (  # noqa: E402
    DeliverySelectionError, _account_for, _apply_review_state, _local_package_path,
    _named_final, _probe, _production_selection, _project_yaml, _requested_targets,
    _selected_probe, _selection_record, _sha256, _stream_duration, _strict_display_geometry,
    _validate_requested_variant,
)
from contentops.platforms.video_delivery_ops.thumbnails import (  # noqa: E402
    THUMB_RATIOS, _extract_thumbnails, _hook_end, _horizontal_variant, _srt_seconds,
)
from process_utils import hidden_run, interactive_run  # noqa: E402


def dispatch(project_dir: Path, package: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    return _pack_ops.dispatch(project_dir, package, args, run=hidden_run, resolve_uploader=_resolve_uploader)


def login(platform_id: str, account: str, args: argparse.Namespace) -> dict[str, Any]:
    return _pack_ops.login(platform_id, account, args, run=interactive_run, resolve_uploader=_resolve_uploader)


def check(platform_id: str, account: str, args: argparse.Namespace) -> dict[str, Any]:
    return _pack_ops.check(platform_id, account, args, run=hidden_run, resolve_uploader=_resolve_uploader)


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass


def _emit(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "command",
        choices=("plan", "pack", "status", "dispatch", "login", "check", "record"),
    )
    parser.add_argument("--project", required=True, help="project directory")
    parser.add_argument("--diagnostic-video", default="", metavar="FILE.mp4",
                        help="plan only: inspect this filename in final/ without QC or handoff")
    parser.add_argument("--thumbnails", action="store_true",
                        help="extract mechanical frame stills per ratio (ffmpeg)")
    parser.add_argument("--horizontal", action="store_true",
                        help="derive a 1920x1080 blurred-pad carrier (labelled variant)")
    parser.add_argument("--variant", choices=("vertical", "horizontal"),
                        help="require this orientation on the selected output; never choose an alternate file")
    parser.add_argument("--tid", default="", help="bilibili category id (human supplied)")
    parser.add_argument("--platforms", default="", help="comma separated subset")
    parser.add_argument("--platform", default="", help="single platform (login/check/record)")
    parser.add_argument("--url", default="", help="real published URL (record)")
    parser.add_argument("--metrics", default="", help="deprecated: use existing metric intake separately")
    parser.add_argument("--metrics-dir", type=Path, help="explicit authorized local metric index for status")
    parser.add_argument("--confirmed-by", default="", help="named human who actually published (record)")
    parser.add_argument("--published-at", default="", help="actual timezone-aware observed publication time (record)")
    parser.add_argument("--artifact-sha256", default="", help="exact published video digest (record)")
    parser.add_argument("--account-handle", default="", help="optional actual account handle (record)")
    parser.add_argument("--confirm", action="store_true", help="operator assertion that publication really occurred")
    parser.add_argument("--account", default="", help="uploader account name (cookie file stem)")
    parser.add_argument("--sau-cmd", default="sau", help="uploader executable name")
    parser.add_argument("--grant", default="", help="operator grant json path")
    parser.add_argument("--execute", action="store_true", help="actually run the uploader")
    parser.add_argument("--draft", action="store_true", help="use --draft where supported")
    parser.add_argument("--headed", action="store_true",
                        help="run the uploader with a visible browser (no headless-shell needed)")
    parser.add_argument("--timeout", type=int, default=1800)
    args = parser.parse_args(argv)

    project_dir = Path(args.project).resolve()
    if not project_dir.is_dir():
        _emit({"status": "BLOCKED", "reason": f"项目目录不存在：{project_dir}"})
        return 1

    if args.command in ("login", "check"):
        platform = args.platform or args.platforms.split(",")[0].strip()
        if platform not in video_specs.platform_ids():
            _emit({"status": "BLOCKED", "reason": f"UNKNOWN_PLATFORM: {platform!r}"})
            return 1
        payload = (login if args.command == "login" else check)(platform, args.account or "default", args)
        _emit(payload)
        return 0 if payload.get("status", "").endswith(("RECORDED", "VALID")) else 2

    if args.command == "status":
        if args.diagnostic_video:
            _emit({"state":"BLOCKED","reason":"DIAGNOSTIC_ONLY: use plan", "publish_authorized":False})
            return 2
        payload = inspect_video_status(project_dir, platforms=args.platforms, variant=args.variant,
                                       tid=args.tid, metrics_dir=args.metrics_dir)
        _emit(payload)
        return 0 if payload.get("local_handoff_ready") or payload.get("workflow_stage") in {
            "PUBLICATION_RECORDED", "METRICS_REVIEW_AVAILABLE"} else 2

    from contentops.workflow.m5_transaction import packaging, VideoTransactionError
    try:
        with packaging(project_dir, write=args.command != "plan"):
            if args.command == "record":
                if args.platform not in video_specs.platform_ids():
                    raise DeliverySelectionError("UNKNOWN_PLATFORM")
                payload = record(project_dir, args)
                _emit(payload)
                return 0
            if args.diagnostic_video and args.command != "plan":
                raise DeliverySelectionError("DIAGNOSTIC_ONLY: an unreviewed video is only available in plan")
            package = _load_or_pack(project_dir, args)
            if args.command == "dispatch":
                if package.get("video_review") != "APPROVED_CURRENT_VIDEO":
                    raise DeliverySelectionError("VIDEO_REVIEW_REQUIRED: approve this exact output before handoff")
                current = _stored_delivery(project_dir, package)
                for item in current["platforms"]:
                    if _publication_status(project_dir, item["platform_id"], current)["state"] != "NOT_RECORDED":
                        raise DeliverySelectionError("VIDEO_PUBLICATION_RECONCILE: do not retry a published/unknown result")
            if args.command == "plan":
                advisory = {
                    "project": package.get("project"),
                    "account": package.get("account"),
                    "state": package.get("state"),
                    "production_ready": False, "publish_authorized": False,
                    "media": package.get("media"),
                    "caption_source": package.get("caption_source"),
                    "video_selection": package.get("video_selection"),
                    "variant_selection": package.get("variant_selection"),
                    "video_review": package.get("video_review"),
                    "hook_s": package.get("hook_s"),
                    "platforms": [
                        {"platform_id": e["platform_id"], "state": e["state"],
                         "issues": [i["code"] for i in e["issues"]],
                         "delivery_mode": "LOCAL_MANUAL_HANDOFF_ONLY",
                         "native_draft_verified": False, "live_platform_verification": "NOT_RUN",
                         "publish_authorized": False, "uploader": e["uploader"]}
                        for e in package.get("platforms") or []
                    ],
                    "blockers": package.get("blockers"),
                    "note": "plan 不写文件；落盘请用 pack",
                }

            else:
                if args.command == "pack":
                    summary = _write(project_dir, package)
                    _emit(summary)
                    return 0 if summary["state"] == video_package.STATE_READY else 2

                try:
                    payload = dispatch(project_dir, package, args)
                except DeliverySelectionError as exc:
                    _emit({"state": "BLOCKED", "reason": str(exc),
                           "publish_authorized": False, "production_ready": False})
                    return DISPATCH_REFUSED_EXIT
                _emit(payload)
                return dispatch_exit_code(payload, bool(args.execute))
        _emit(advisory)
        return 0
    except (VideoTransactionError, DeliverySelectionError) as exc:
        _emit({"state": "BLOCKED", "reason": str(exc),
               "publish_authorized": False, "production_ready": False})
        return DISPATCH_REFUSED_EXIT


if __name__ == "__main__":
    raise SystemExit(main())
