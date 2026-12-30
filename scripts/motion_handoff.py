#!/usr/bin/env python3
"""CLI entrypoint for MotionClone external motion handoff validation.

Validates a ``contentops.motion-handoff/v1`` JSON record against the pinned
MotionClone 2.0.0 / HyperFrames 0.8.33 contract and optional local ffprobe
verification. Never enters the M5 manifest automatically and never authorizes
public reuse or publication.
"""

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

from contentops.media import motion_handoff as handoff  # noqa: E402
from process_utils import hidden_run  # noqa: E402


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, OSError, ValueError):
                pass


def _probe_mp4(path: Path) -> dict[str, Any]:
    proc = hidden_run(
        [
            "ffprobe",
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-f",
            "mov",
            "-show_streams",
            "-of",
            "json",
            str(path),
        ],
        timeout=60,
    )
    if proc.returncode != 0:
        raise handoff.HandoffError(
            "HANDOFF_PROBE",
            f"ffprobe exited {proc.returncode}: {(proc.stderr or '').strip()}",
        )
    data = json.loads(proc.stdout or "{}")
    streams = data.get("streams") or []
    videos = [s for s in streams if s.get("codec_type") == "video"]
    audios = [s for s in streams if s.get("codec_type") == "audio"]
    if len(videos) != 1:
        raise handoff.HandoffError("HANDOFF_PROBE", "expected exactly one video stream")
    v = videos[0]
    return {
        "has_audio": bool(audios),
        "width": v.get("width"),
        "height": v.get("height"),
        "codec_name": v.get("codec_name"),
        "pix_fmt": v.get("pix_fmt"),
        "avg_frame_rate": v.get("avg_frame_rate"),
        "r_frame_rate": v.get("r_frame_rate"),
    }


def _safe_receipt_path(project: Path, rel_path: str) -> Path:
    candidate = Path(rel_path)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise handoff.HandoffError(
            "HANDOFF_RECEIPT_PATH",
            "receipt path must be relative inside project root",
        )
    root = project.resolve()
    resolved = (root / candidate).resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise handoff.HandoffError(
            "HANDOFF_RECEIPT_PATH", "receipt path escapes project root"
        ) from exc
    return resolved


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_val = sub.add_parser("validate", help="Validate a MotionClone handoff JSON record")
    p_val.add_argument("handoff_json", type=Path)
    p_val.add_argument("--project", type=Path, required=True)
    p_val.add_argument("--probe-media", action="store_true", help="Also verify MP4 streams via ffprobe")
    p_val.add_argument(
        "--write-receipt",
        default=None,
        help="Optional project-relative JSON path to persist the validation result",
    )
    p_val.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    as_json = bool(args.json)

    try:
        if not args.handoff_json.is_file():
            raise handoff.HandoffError("HANDOFF_RECORD_MISSING", "handoff JSON file not found")
        payload = json.loads(args.handoff_json.read_text(encoding="utf-8"))
        probe: dict[str, Any] | None = None
        if args.probe_media:
            output = payload.get("output") if isinstance(payload, dict) else {}
            rel_uri = str((output or {}).get("path") or "")
            if not rel_uri.startswith("project://"):
                raise handoff.HandoffError("HANDOFF_PATH_SCHEME", "a motion asset must use project://")
            rel = rel_uri[len("project://"):]
            media_path = (args.project.resolve() / rel).resolve()
            try:
                media_path.relative_to(args.project.resolve())
            except ValueError as exc:
                raise handoff.HandoffError("HANDOFF_PATH_ESCAPE", "asset path escapes project root") from exc
            if not media_path.is_file():
                raise handoff.HandoffError("HANDOFF_FILE_MISSING", "declared motion asset is missing")
            probe = _probe_mp4(media_path)

        result = handoff.validate_handoff(payload, project_root=args.project, probe=probe)
        if args.write_receipt:
            dest = _safe_receipt_path(args.project, args.write_receipt)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        if as_json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(f"{result['state']}: {result['asset_id']} ({result['path']})")
        return 0

    except (handoff.HandoffError, ValueError, OSError) as exc:
        code = exc.code if isinstance(exc, handoff.HandoffError) else "HANDOFF_ERROR"
        detail = exc.detail if isinstance(exc, handoff.HandoffError) else str(exc)
        err_payload = {
            "state": "BLOCKED",
            "code": code,
            "detail": detail,
            "production_ready": False,
            "publish_authorized": False,
        }
        if as_json:
            print(json.dumps(err_payload, ensure_ascii=False, indent=2), file=sys.stderr)
        else:
            print(f"BLOCKED [{code}]: {detail}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
