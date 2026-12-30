#!/usr/bin/env python3
"""Offline CLI for external reference ingestion, VIDEO.md teardown parsing, and observation drafting."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import editorial_ops as ops  # noqa: E402
from contentops.workflow import reference_ingest as ingest  # noqa: E402
from contentops.workflow import replication as repl  # noqa: E402


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, OSError, ValueError):
                pass


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_scan = sub.add_parser("scan", help="Scan a local download directory (douyin/shipinhao/yt-dlp/generic)")
    p_scan.add_argument("download_dir", type=Path)
    p_scan.add_argument("--platform", default=None)
    p_scan.add_argument("--out", type=Path, default=None)
    p_scan.add_argument("--json", action="store_true")

    p_imp = sub.add_parser("import-peers", help="Import scanned downloads into .local/editorial-ops/peers.csv")
    p_imp.add_argument("download_dir", type=Path)
    p_imp.add_argument("--topic", required=True)
    p_imp.add_argument("--platform", default=None)
    p_imp.add_argument("--data-dir", type=Path, default=ops.DEFAULT)
    p_imp.add_argument("--observed-at", default=None)
    p_imp.add_argument("--window", default="T+24H")
    p_imp.add_argument("--definition", default="native_v1")
    p_imp.add_argument("--organic-paid", default="unknown", choices=("organic", "paid", "unknown"))
    p_imp.add_argument("--json", action="store_true")

    p_parse = sub.add_parser("parse-video-md", help="Parse a VIDEO.md shot breakdown")
    p_parse.add_argument("video_md", type=Path)
    p_parse.add_argument("--json", action="store_true")

    p_fb = sub.add_parser("fallback-video-md", help="Build offline fallback VIDEO.md from scenes + SRT")
    p_fb.add_argument("--source-id", required=True)
    p_fb.add_argument("--duration-s", type=float, required=True)
    p_fb.add_argument("--scenes", type=Path, default=None, help="Optional scene-candidates.json from scene_detect.py")
    p_fb.add_argument("--srt", type=Path, default=None, help="Optional UTF-8 .srt transcript")
    p_fb.add_argument("--out", type=Path, default=None)

    p_bd = sub.add_parser(
        "breakdown",
        help="Offline L1 content breakdown from a local .srt or a scanned download item",
    )
    p_bd.add_argument("--srt", type=Path, default=None, help="Local UTF-8 .srt transcript")
    p_bd.add_argument(
        "--download-dir", type=Path, default=None, help="Local download folder to scan for a .srt"
    )
    p_bd.add_argument(
        "--case-id", default=None, help="Which scanned item to break down (default: the only one)"
    )
    p_bd.add_argument("--source-id", default=None)
    p_bd.add_argument("--duration-ms", type=int, default=None)
    p_bd.add_argument("--language", default="unknown")
    p_bd.add_argument("--out", type=Path, default=None)
    p_bd.add_argument("--json", action="store_true")

    p_obs = sub.add_parser("to-observation", help="Convert VIDEO.md into reference/observation.json draft")
    p_obs.add_argument("video_md", type=Path)
    p_obs.add_argument("--project", type=Path, required=True)
    p_obs.add_argument("--reference", required=True, help="Project-relative reference MP4 path")
    p_obs.add_argument("--account", required=True)
    p_obs.add_argument("--duration-s", type=float, required=True)
    p_obs.add_argument("--observer", required=True)
    p_obs.add_argument("--case-id", default="reference-case")
    p_obs.add_argument("--cleared-by", default="")
    p_obs.add_argument("--decided-at", default="")
    p_obs.add_argument("--scope", default="study_only", choices=repl.RIGHTS_SCOPES)
    p_obs.add_argument("--extract-frames", action="store_true")
    p_obs.add_argument("--write", action="store_true")
    p_obs.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    try:
        if args.command == "scan":
            result = ingest.scan_downloads(args.download_dir, platform_hint=args.platform)
            if args.out:
                args.out.parent.mkdir(parents=True, exist_ok=True)
                args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else f"SCANNED: {result['item_count']} items")
            return 0

        if args.command == "import-peers":
            scanned = ingest.scan_downloads(args.download_dir, platform_hint=args.platform)
            res = ingest.import_to_editorial_peers(
                scanned["items"],
                args.data_dir,
                topic=args.topic,
                observed_at=args.observed_at,
                window=args.window,
                definition=args.definition,
                organic_paid=args.organic_paid,
            )
            print(json.dumps(res, ensure_ascii=False, indent=2) if args.json else f"IMPORTED: {res['imported']}")
            return 0

        if args.command == "parse-video-md":
            parsed = ingest.parse_video_md(
                args.video_md.read_text(encoding="utf-8-sig"), base_dir=args.video_md.parent
            )
            print(json.dumps(parsed, ensure_ascii=False, indent=2) if args.json else f"SHOTS: {parsed['shot_count']}")
            return 0

        if args.command == "fallback-video-md":
            scenes_list: list[dict[str, Any]] | None = None
            if args.scenes is not None:
                raw_scenes = json.loads(args.scenes.read_text(encoding="utf-8"))
                scenes_list = raw_scenes.get("scenes") if isinstance(raw_scenes, dict) else raw_scenes
            srt_text = args.srt.read_text(encoding="utf-8") if args.srt is not None else None
            md = ingest.build_fallback_video_md(
                source_id=args.source_id,
                duration_s=args.duration_s,
                scenes=scenes_list,
                srt_text=srt_text,
            )
            if args.out is not None:
                args.out.parent.mkdir(parents=True, exist_ok=True)
                args.out.write_text(md, encoding="utf-8")
            else:
                print(md, end="")
            return 0

        if args.command == "breakdown":
            result = ingest.run_content_breakdown(
                srt_path=args.srt,
                download_dir=args.download_dir,
                case_id=args.case_id,
                source_id=args.source_id,
                duration_ms=args.duration_ms,
                language=args.language,
            )
            if args.out is not None:
                args.out.parent.mkdir(parents=True, exist_ok=True)
                args.out.write_text(
                    json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
                )
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                print(
                    f"BREAKDOWN: {result['extraction_method']} "
                    f"({len(result.get('spoken_transcript') or [])} segments)"
                )
            return 0

        if args.command == "to-observation":
            project = args.project.resolve()
            ref_path = (project / args.reference).resolve()
            try:
                ref_path.relative_to(project)
            except ValueError as exc:
                raise ValueError("reference path escapes project root") from exc
            if not ref_path.is_file():
                raise ValueError(f"reference video not found inside project: {args.reference}")
            parsed = ingest.parse_video_md(
                args.video_md.read_text(encoding="utf-8-sig"), base_dir=args.video_md.parent
            )
            obs, candidate = ingest.build_observation_draft(
                parsed,
                account_slug=args.account,
                reference_rel_path=Path(args.reference).as_posix(),
                reference_sha256=_file_sha256(ref_path),
                duration_s=args.duration_s,
                observer=args.observer,
                case_id=args.case_id,
                rights_cleared_by=args.cleared_by,
                rights_decided_at=args.decided_at,
                rights_scope=args.scope,
            )
            frame_errors: list[str] = []
            if args.write:
                out_obs = project / repl.OBSERVATION
                out_obs.parent.mkdir(parents=True, exist_ok=True)
                out_obs.write_text(json.dumps(obs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                if args.extract_frames:
                    frame_errors = repl.extract_frames(project)
            payload = {
                "observation": obs,
                "peer_pattern_candidate": candidate,
                "frame_errors": frame_errors,
                "production_ready": False,
                "publish_authorized": False,
            }
            print(json.dumps(payload, ensure_ascii=False, indent=2) if args.json else f"OBSERVATION_DRAFT: {len(obs['shots'])} shots")
            return 0 if not frame_errors else 2

    except (ValueError, OSError, KeyError) as exc:
        print(json.dumps({"status": "BLOCKED", "error": str(exc), "production_ready": False}, ensure_ascii=False), file=sys.stderr)
        return 2

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
