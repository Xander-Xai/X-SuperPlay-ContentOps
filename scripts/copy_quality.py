#!/usr/bin/env python3
"""Diagnose the structure of a finished script: opening, ending, body.

This is a read-only tool. It reads narration lines from a project's
``script/script.json`` (or a script file you point it at), measures opening
hook, ending call-to-action, second-person presence, concreteness and filler,
and prints advice. It never edits the script, never touches claims or evidence,
and never gates production.

Examples:
    python scripts/copy_quality.py --project projects/my-episode
    python scripts/copy_quality.py --script projects/my-episode/script/script.json
    python scripts/copy_quality.py --script ... --json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.workflow import copy_quality  # noqa: E402


def _load_lines(path: Path) -> list:
    if path.suffix.lower() in (".md", ".markdown", ".txt"):
        return copy_quality.parse_markdown_lines(path.read_text(encoding="utf-8"))
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        lines = data.get("lines") if data.get("lines") is not None else data.get("beats")
        if lines is None and isinstance(data.get("scenes"), list):
            lines = [
                str(sc.get("narration") or sc.get("headline") or "").strip()
                for sc in data["scenes"]
                if isinstance(sc, dict) and str(sc.get("narration") or sc.get("headline") or "").strip()
            ]
        if lines is None:
            raise SystemExit(f"{path}: no 'lines', 'beats', or 'scenes' in script json")
        return lines
    if isinstance(data, list):
        return data
    raise SystemExit(f"{path}: unsupported script json shape")


def _resolve_script(args: argparse.Namespace) -> Path:
    if args.script:
        p = Path(args.script)
        if not p.is_file():
            raise SystemExit(f"script not found: {p}")
        return p
    if args.target:
        p = Path(args.target)
        if p.is_file():
            return p
        raise SystemExit(f"target file not found: {p}")
    if args.project:
        proj = Path(args.project)
        for cand in (proj / "script" / "script.json", proj / "script" / "lines.json", proj / "draft.md", proj / "02_draft" / "draft.md"):
            if cand.is_file():
                return cand
        raise SystemExit(f"script/draft not found under project: {proj}")
    raise SystemExit("give <target>, --project, or --script")


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Read-only script/article editorial quality diagnosis")
    parser.add_argument("target", nargs="?", default="", help="direct path to script.json or draft.md")
    parser.add_argument("--project", default="", help="project directory containing script/script.json or draft.md")
    parser.add_argument("--script", default="", help="direct path to a script.json or draft.md")
    parser.add_argument("--format", default="video", choices=copy_quality.FORMATS,
                        help="video needs an explicit ask; article may close on an action")
    parser.add_argument("--evidence-basis", default="", help="optional evidence basis to guard first-person claims")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)

    script = _resolve_script(args)
    lines = _load_lines(script)
    report = copy_quality.diagnose(lines, format=args.format, root=ROOT, evidence_basis=args.evidence_basis or None)
    report["source"] = str(script)

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    print(f"copy-quality: {report['score']}/100  ({report['line_count']} lines)  ← {script}")
    print(f"  opening [{report['opening']['status']}] {report['opening']['text']}")
    print(f"          {report['opening']['note']}")
    print(f"  ending  [{report['ending']['status']}] {report['ending']['text']}")
    print(f"          {report['ending']['note']}")
    body = report["body"]
    print(f"  body    sentences={body['sentence_count']}  you={body['person_ratio']}  "
          f"concrete={body['concrete_ratio']}  filler={body['filler_hits'] or 'none'}")
    if report["suggestions"]:
        print("  suggestions:")
        for s in report["suggestions"]:
            print(f"    - {s}")
    print(f"  note: {report['disclaimer']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
