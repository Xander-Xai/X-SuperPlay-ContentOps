#!/usr/bin/env python3
"""Generate editorial images using the locally authenticated Codex CLI.

Wraps ``codex exec`` with ``image_generation`` and post-processes the saved PNG
locally (resize/crop) so downstream workflows get deterministic dimensions
without relying on sandboxed shell execution inside Codex.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

_PATH_RE = re.compile(r"([A-Za-z]:\\[^\s<>\"')\]`]+\.png|/[^\s<>\"')\]`]+\.png)")


def _extract_generated_png(text: str) -> Path | None:
    matches = _PATH_RE.findall(text or "")
    for raw in reversed(matches):
        candidate = Path(raw)
        if candidate.is_file():
            return candidate
    return None


def _postprocess(src: Path, out_path: Path, style: str) -> tuple[int, int]:
    with Image.open(src) as img:
        rgb = img.convert("RGB")
        if style in ("x-1600x900", "xiaohei-scenes"):
            target = rgb.resize((1600, 900), Image.Resampling.LANCZOS)
        elif style == "cover-235":
            w, h = rgb.size
            crop_h = min(h, int(round(w / 2.35)))
            top = max(0, (h - crop_h) // 2)
            cropped = rgb.crop((0, top, w, top + crop_h))
            target = cropped.resize((1410, 600), Image.Resampling.LANCZOS)
        else:
            target = rgb
        target.save(out_path, format="PNG")
        return target.size


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--prompt", required=True, help="Image generation brief")
    parser.add_argument("--out", required=True, help="Target PNG output path")
    parser.add_argument("--style", choices=("xiaohei", "xiaohei-scenes", "cover-235", "x-1600x900", "custom"), default="xiaohei")
    parser.add_argument("--workdir", default=".", help="Working directory for codex exec")
    args = parser.parse_args(argv)

    out_path = Path(args.out).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    workdir = Path(args.workdir).expanduser().resolve()
    workdir.mkdir(parents=True, exist_ok=True)

    if args.style == "xiaohei":
        full_prompt = (
            "Use your image_generation tool following the ian-xiaohei-illustrations skill "
            "(16:9 horizontal, pure #FFFFFF white background, black hand-drawn ink line art, "
            "small red/orange/blue Chinese handwritten notes, generous whitespace, NO top-left title, "
            "NOT cute cartoon, NOT PPT). "
            f"{args.prompt} "
            "Do NOT run shell commands; simply reply with the exact generated PNG file path."
        )
    elif args.style == "xiaohei-scenes":
        full_prompt = (
            "Use your image_generation tool to generate one standalone 16:9 horizontal Chinese article illustration "
            "in X•超玩 Scenes 2.0 style.\n"
            "Core visual DNA: Pure seamless #FFFFFF white background. A clean pure-white studio surface. "
            "No off-white, no warm white, no grey vignette, no background gradient, no paper texture. "
            "Real photographed objects naturally integrated with very light contact shadows only. "
            "Hand-drawn X•超玩 (small black solid irregular bean / soft capsule creature with tiny white dot eyes, "
            "thin arms and legs, blank serious expression) interacts physically with the real objects. "
            "Premium, restrained, weird, clear, NOT cute poster, NOT PPT, NOT infographic.\n"
            "Approved proportion: medium-light scene footprint (52%-64% of canvas width, 32%-44% of canvas height), "
            "generous pure-white breathing room, at most 3 short handwritten Chinese labels, sparse small color accents "
            "(cobalt blue tape, lemon yellow tab, tomato-red underline). NO big title, NO workflow chart, NO dark tech background.\n"
            f"{args.prompt}\n"
            "Do NOT run shell commands; simply reply with the exact generated PNG file path."
        )
    elif args.style == "cover-235":
        full_prompt = (
            "Use your image_generation tool to create a wide horizontal 16:9 dark editorial cover "
            "with generous top/bottom #0F1117 negative space ready for a 2.35:1 center crop. "
            f"{args.prompt} "
            "Do NOT run shell commands; simply reply with the exact generated PNG file path."
        )
    elif args.style == "x-1600x900":
        full_prompt = (
            "Use your image_generation tool to create a 16:9 horizontal editorial card/illustration "
            "in the X-SuperPlay dark palette: base #0F1117, surface #161A22, ink #F5F7FA, muted #8B95A5, "
            "single accent #38BDF8 (and #F07167 only if highlighting a real failure). "
            "Clean Swiss editorial typography hierarchy, no gradient text, no glass morphism, no emoji icons, "
            "no stock robot imagery; all labels crisp and legible at 400px width. "
            f"{args.prompt} "
            "Do NOT run shell commands; simply reply with the exact generated PNG file path."
        )
    else:
        full_prompt = (
            f"{args.prompt} "
            "Do NOT run shell commands; simply reply with the exact generated PNG file path."
        )

    codex_bin = shutil.which("codex") or "codex"
    proc = subprocess.run(
        [codex_bin, "exec", "--skip-git-repo-check", "-C", str(workdir), "-"],
        input=full_prompt,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        timeout=240,
    )

    dims: tuple[int, int] | None = None
    if not out_path.is_file():
        src = _extract_generated_png((proc.stdout or "") + "\n" + (proc.stderr or ""))
        if src is not None:
            dims = _postprocess(src, out_path, args.style)
    else:
        with Image.open(out_path) as existing:
            dims = existing.size

    ok = proc.returncode == 0 and out_path.is_file()
    payload: dict[str, object] = {
        "schema": "contentops.codex-imagegen/v1",
        "ok": ok,
        "out": str(out_path),
        "dimensions": list(dims) if dims else None,
        "returncode": proc.returncode,
    }
    if not ok:
        payload["stdout_tail"] = (proc.stdout or "")[-600:]
        payload["stderr_tail"] = (proc.stderr or "")[-600:]
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
