#!/usr/bin/env python3
"""Prepare or register a reviewed cropped/trimmed/silent recording derivative.

Thin ops entry point over ``contentops.media.recording_derivative``: the module
owns crop, trim, redaction, claim binding, rights review and manifest writes.

Exit codes: 0 success, 1 refused/blocked by the module, 2 usage error.
``--dry-run`` validates the CLI arguments and the project location only. The
module has no dry-run path (``prepare`` renders the clip and writes its receipt
whenever no matching derivative exists), so dry-run never calls it and never
writes anything.

Examples
--------
    python scripts/prepare_recording_derivative.py --project projects/my-video \\
        --raw-id rec-0123456789abcdef --crop 0,120,1080,1200 \\
        --in-ms 0 --out-ms 4000 --redaction 40,40,120,60 --claim C07

    python scripts/prepare_recording_derivative.py --project projects/my-video \\
        --register --asset-id rec-cut-0123456789abcdef01234567 \\
        --review-ref receipts/recording-derivatives/rec-cut-0123456789abcdef01234567.review.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT / "src", ROOT / "scripts"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from contentops.media.recording_derivative import (  # noqa: E402
    RecordingDerivativeError,
    prepare,
    register_reviewed,
)
from contentops.paths import trusted_project_root  # noqa: E402
from contentops.workflow.m5_transaction import VideoTransactionError  # noqa: E402


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError):
            pass


def _rect(text: str) -> dict:
    parts = [part.strip() for part in text.replace(" ", ",").split(",") if part.strip()]
    if len(parts) != 4:
        raise argparse.ArgumentTypeError("需要 4 个整数：x,y,width,height")
    try:
        x, y, width, height = (int(part) for part in parts)
    except ValueError:
        raise argparse.ArgumentTypeError("x、y、width、height 都必须是整数") from None
    return {"x": x, "y": y, "width": width, "height": height}


def _emit_payload(payload: dict, *, as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for key in ("state", "asset_id", "output_path", "transform_receipt",
                    "suggested_review_path", "reused"):
            if key in payload:
                print(f"{key}: {payload[key]}")
        authority = payload.get("authority")
        if isinstance(authority, dict) and authority.get("output_sha256"):
            print(f"output_sha256: {authority['output_sha256']}")
    state = payload.get("state", "UNKNOWN")
    print(f"state: {state}", file=sys.stderr)


def _emit_refusal(operation: str, error: str, *, as_json: bool, dry_run: bool) -> int:
    print(f"refused: {error}", file=sys.stderr)
    if as_json:
        print(json.dumps({
            "state": "REFUSED",
            "operation": operation,
            "error": error,
            "dry_run": dry_run,
            "production_ready": False,
            "publish_authorized": False,
        }, ensure_ascii=False, indent=2))
    else:
        print(f"state: REFUSED\noperation: {operation}\nerror: {error}")
    return 1


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(
        description="Prepare or register a cropped/trimmed/silent recording derivative "
                    "for named human review.")
    parser.add_argument("--project", required=True, help="项目目录")
    parser.add_argument("--root", default=str(ROOT),
                        help="repository root (defaults to this checkout)")
    parser.add_argument("--raw-id", default=None, help="已入场的原始录屏 asset id (rec-...)")
    parser.add_argument("--crop", type=_rect, default=None,
                        help="裁切矩形 x,y,width,height（偶数像素，必须在入场裁切范围内）")
    parser.add_argument("--in-ms", type=int, default=None, help="片段起点（毫秒）")
    parser.add_argument("--out-ms", type=int, default=None, help="片段终点（毫秒）")
    parser.add_argument("--redaction", type=_rect, action="append", default=None,
                        help="不透明遮盖矩形 x,y,width,height（相对裁切框），可重复")
    parser.add_argument("--claim", action="append", default=None,
                        help="绑定的 claim_id，可重复；省略时沿用原始录屏的 claim_ids")
    parser.add_argument("--register", action="store_true",
                        help="登记一份已存在派生片段的具名隐私与权利审片")
    parser.add_argument("--asset-id", default=None, help="派生片段 asset id (rec-cut-...)")
    parser.add_argument("--review-ref", default=None,
                        help="项目内审片 JSON 的相对路径")
    parser.add_argument("--dry-run", action="store_true",
                        help="只校验参数与项目位置，不调用模块、不渲染、不写入")
    parser.add_argument("--json", action="store_true", help="输出机器可读 JSON")
    args = parser.parse_args(argv)

    prepare_options = any(value is not None for value in (
        args.raw_id, args.crop, args.in_ms, args.out_ms, args.redaction, args.claim))
    if args.register:
        if not args.asset_id or not args.review_ref:
            parser.error("--register 需要同时提供 --asset-id 和 --review-ref")
        if prepare_options:
            parser.error("--register 不能与 --raw-id/--crop/--in-ms/--out-ms/--redaction/--claim 同用")
        operation = "register"
    else:
        if not args.raw_id:
            parser.error("未指定 --register 时必须提供 --raw-id")
        if args.asset_id or args.review_ref:
            parser.error("--asset-id 和 --review-ref 只能与 --register 同用")
        operation = "prepare"

    project = Path(args.project).expanduser()
    if not project.is_dir():
        print(f"项目目录不存在：{project}", file=sys.stderr)
        return 2
    root = Path(args.root).expanduser()
    if not root.is_dir():
        print(f"仓库根目录不存在：{root}", file=sys.stderr)
        return 2

    if args.dry_run:
        if trusted_project_root(project, root) is None:
            return _emit_refusal(operation, "RECORDING_PROJECT_OUTSIDE_ROOT",
                                 as_json=args.json, dry_run=True)
        planned = {"raw_id": args.raw_id, "crop": args.crop,
                   "in_ms": args.in_ms, "out_ms": args.out_ms,
                   "redactions": args.redaction, "claim_ids": args.claim} \
            if operation == "prepare" else \
            {"asset_id": args.asset_id, "review_ref": args.review_ref}
        payload = {
            "state": "DRY_RUN_ARGUMENTS_VALIDATED",
            "operation": operation,
            "project": project.name,
            "planned": planned,
            "module_dry_run_supported": False,
            "wrote": False,
            "note": "recording_derivative has no dry-run path; nothing was rendered or written",
            "production_ready": False,
            "publish_authorized": False,
        }
        _emit_payload(payload, as_json=args.json)
        return 0

    try:
        if operation == "register":
            payload = register_reviewed(project, root, args.asset_id, args.review_ref)
        else:
            payload = prepare(project, root, args.raw_id, crop=args.crop,
                              in_ms=args.in_ms, out_ms=args.out_ms,
                              redactions=args.redaction, claim_ids=args.claim)
    except (RecordingDerivativeError, VideoTransactionError, ValueError, OSError) as exc:
        error = str(exc).strip() or type(exc).__name__
        return _emit_refusal(operation, error, as_json=args.json, dry_run=False)

    _emit_payload(payload, as_json=args.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
