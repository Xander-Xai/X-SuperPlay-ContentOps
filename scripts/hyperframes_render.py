#!/usr/bin/env python3
"""CLI for the controlled HyperFrames render adapter (Issue: hf-0-10-unify).

Runs only the repository-local pinned HyperFrames runtime through
``contentops.media.hyperframes_render``. Never resolves ``npx`` and never
downloads a browser.

``--preview`` forces a ``-preview`` output file name, prints
``STANDALONE_PREVIEW_ONLY`` and never writes into ``final/``: a standalone
preview is a diagnostic artifact only.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _item in (ROOT / "src", ROOT / "scripts"):
    if str(_item) not in sys.path:
        sys.path.insert(0, str(_item))

from contentops.media import hyperframes_render as hr  # noqa: E402
from contentops.media.hyperframes_runtime import VERSION  # noqa: E402


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Controlled HyperFrames render adapter (pinned "
                    f"{VERSION}; never bare npx)."
    )
    parser.add_argument("--composition-dir", required=True,
                        help="composition directory containing index.html")
    parser.add_argument("--out", required=True, help="output .mp4 path")
    parser.add_argument("--quality", default="looks",
                        choices=list(hr.QUALITIES))
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--start", type=float, default=None)
    parser.add_argument("--end", type=float, default=None)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--no-strict", action="store_true",
                        help="omit --strict from the render argv")
    parser.add_argument("--preview", action="store_true",
                        help="standalone preview: output name must carry -preview")
    parser.add_argument("--receipt", default=None,
                        help="receipt path (default: <out>.receipt.json)")
    parser.add_argument("--json", action="store_true",
                        help="print the receipt JSON document")
    parser.add_argument("--allow-final", action="store_true",
                        help="compose-stage only: permit writing into final/")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    out = Path(args.out)
    if args.preview:
        if "-preview" not in out.stem:
            out = out.with_name(f"{out.stem}-preview{out.suffix}")
        args.allow_final = False
    receipt_path = Path(args.receipt) if args.receipt else out.with_name(
        out.name + ".receipt.json"
    )
    try:
        receipt = hr.render_composition(
            Path(args.composition_dir),
            out,
            fps=args.fps,
            quality=args.quality,
            start=args.start,
            end=args.end,
            workers=args.workers,
            strict=not args.no_strict,
            receipt_path=receipt_path,
            allow_final=args.allow_final,
        )
    except hr.RenderError as exc:
        print(f"RENDER_BLOCKED {exc}", file=sys.stderr)
        return 2
    if args.preview:
        print("STANDALONE_PREVIEW_ONLY")
    if args.json:
        print(json.dumps(receipt, ensure_ascii=False, indent=2))
    else:
        print(
            f"rendered {receipt['output']} "
            f"({receipt['width']}x{receipt['height']} "
            f"{receipt['duration_s']}s sha256={receipt['output_sha256'][:16]}...) "
            f"receipt={receipt_path}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
