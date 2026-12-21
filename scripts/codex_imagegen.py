#!/usr/bin/env python3
"""Generate editorial images using the locally authenticated Codex CLI.

Wraps ``codex exec`` with the ``ian-xiaohei-illustrations`` style or custom
prompts so downstream workflows can generate assets without depending on
exhausted MiniMax quotas.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from process_utils import hidden_run  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--prompt", required=True, help="Image generation brief")
    parser.add_argument("--out", required=True, help="Target PNG output path")
    parser.add_argument("--style", choices=("xiaohei", "cover-235", "custom"), default="xiaohei")
    parser.add_argument("--workdir", default=".", help="Working directory for codex exec")
    args = parser.parse_args(argv)

    out_path = Path(args.out).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    workdir = Path(args.workdir).expanduser().resolve()

    if args.style == "xiaohei":
        full_prompt = (
            "Use your image_generation tool following the ian-xiaohei-illustrations skill "
            "(16:9 horizontal, pure #FFFFFF white background, black hand-drawn ink line art, "
            "small red/orange/blue Chinese handwritten notes, generous whitespace, NO top-left title, "
            "NOT cute cartoon, NOT PPT). "
            f"{args.prompt} "
            f"Save the final #FFFFFF-normalized 16:9 PNG to {out_path} and reply with the exact saved path."
        )
    elif args.style == "cover-235":
        full_prompt = (
            "Use your image_generation tool to create a wide horizontal 16:9 dark editorial cover "
            "with generous top/bottom #0F1117 negative space ready for a 2.35:1 center crop. "
            f"{args.prompt} "
            f"Save the final 2.35:1 cropped PNG (e.g. 1410x600) to {out_path} and reply with the exact saved path."
        )
    else:
        full_prompt = f"{args.prompt} Save the generated PNG to {out_path} and reply with the exact saved path."

    proc = hidden_run(
        ["codex", "exec", "--skip-git-repo-check", "-C", str(workdir), "-"],
        input=full_prompt,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        timeout=240,
    )
    ok = proc.returncode == 0 and out_path.is_file()
    print(json.dumps({
        "schema": "contentops.codex-imagegen/v1",
        "ok": ok,
        "out": str(out_path),
        "returncode": proc.returncode,
    }, ensure_ascii=False, indent=2))
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
