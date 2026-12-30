#!/usr/bin/env python3
"""Render one engine-neutral shot spec with any registered engine (#550).

    python scripts/engine_render.py --list
    python scripts/engine_render.py --probe <engine>
    python scripts/engine_render.py --engine <name> --spec <shot.json> --out-dir <dir>
    python scripts/engine_render.py --compose --clips a.mp4,b.mp4 --audio a.wav \
        --subtitles captions.srt --out composed.mp4

Every render writes an ``contentops.engine-receipt/v1`` receipt next to its
output with engine, version, inputs hash, command, timing, frame count and
SHA-256. The command is identical for every engine: switching engines is the
``--engine`` value, not a code change. A missing runtime or an unimplemented
adapter is a BLOCKED receipt, never a silent substitution.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from contentops.media import engine_registry  # noqa: E402
from contentops.media import shot_engine  # noqa: E402
from contentops.media.engine_registry import EngineError  # noqa: E402
from process_utils import hidden_popen, hidden_run  # noqa: E402


def _emit(payload: Dict[str, Any], as_json: bool) -> None:
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    print(text if as_json else json.dumps(payload, ensure_ascii=False))


def _ffprobe(path: Path) -> Dict[str, Any]:
    proc = hidden_run(["ffprobe", "-v", "error", "-count_frames", "-show_streams",
                       "-show_format", "-of", "json", str(path)], check=False, timeout=300)
    try:
        return json.loads(proc.stdout or "{}")
    except ValueError:
        return {}


def _video_stream(info: Dict[str, Any]) -> Dict[str, Any]:
    for stream in info.get("streams") or []:
        if stream.get("codec_type") == "video":
            return stream
    return {}


def _sha256(path: Path) -> str:
    return shot_engine._sha256_file(path)


def _blocked(code: str, detail: str) -> Dict[str, Any]:
    return {"execution": {"state": "BLOCKED", "reused": False, "error": f"{code}: {detail}"},
            "receipt": None,
            "decision": {"state": "BLOCKED", "detail": f"{code}: {detail}"}}


# ---------------------------------------------------------- renderers ------

def render_pillow_ffmpeg(spec: Dict[str, Any], out_dir: Path, out_file: Path,
                         *, fps: int) -> Dict[str, Any]:
    from PIL import Image  # noqa: F401 - probe before spawning ffmpeg

    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        raise EngineError("RUNTIME_MISSING", "ffmpeg/ffprobe not found on PATH")
    frames = max(1, round(spec["duration_ms"] * fps / 1000))
    out_dir.mkdir(parents=True, exist_ok=True)
    # setparams stamps the complete BT.709 VUI on this ffmpeg build; the
    # -color_primaries/-color_trc output flags alone left primaries/transfer
    # unset (measured 2026-12-31).
    command = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{spec['width']}x{spec['height']}", "-r", str(fps), "-i", "-",
               "-vf", "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv",
               "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
               str(out_file)]
    started = time.monotonic()
    proc = hidden_popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                        stderr=subprocess.PIPE, text=False)
    static = shot_engine.pillow_base_image(spec)
    try:
        for index in range(frames):
            t_ms = index * 1000.0 / fps
            image = shot_engine.render_pillow_frame(spec, t_ms, base=static)
            proc.stdin.write(image.tobytes())
        proc.stdin.close()
        stderr = proc.stderr.read()
        if isinstance(stderr, bytes):
            stderr = stderr.decode("utf-8", "ignore")
        code = proc.wait(timeout=1200)
    finally:
        if proc.poll() is None:
            proc.kill()
    elapsed = time.monotonic() - started
    if code != 0:
        raise EngineError("RENDER_FAILED", f"ffmpeg exited {code}: {stderr[-400:]}")
    return {"command": command + ["(rawvideo frames on stdin)"], "elapsed_s": elapsed,
            "frames": frames, "warnings": [], "version": None}


def render_hyperframes(spec: Dict[str, Any], out_dir: Path, out_file: Path,
                       *, fps: int) -> Dict[str, Any]:
    cli_value = os.environ.get("CONTENTOPS_HYPERFRAMES_CLI") or os.environ.get("HYPERFRAMES_CLI")
    if not cli_value or not Path(cli_value).is_file():
        raise EngineError("RUNTIME_MISSING",
                          "set CONTENTOPS_HYPERFRAMES_CLI to the hyperframes CLI entry")
    if not shutil.which("node"):
        raise EngineError("RUNTIME_MISSING", "node is not on PATH")
    font = shot_engine.pillow_font_path()
    gsap = os.environ.get("CONTENTOPS_GSAP_FILE")
    if not font or not Path(font).is_file():
        raise EngineError("RUNTIME_MISSING", "set CONTENTOPS_FONT_FILE to a CJK TTF/OTF")
    if not gsap or not Path(gsap).is_file():
        raise EngineError("RUNTIME_MISSING", "set CONTENTOPS_GSAP_FILE to gsap.min.js")
    composition = out_dir / "hyperframes" / spec["shot_id"]
    composition.mkdir(parents=True, exist_ok=False)
    (composition / "index.html").write_text(
        shot_engine.build_hyperframes_html(spec), encoding="utf-8")
    shutil.copyfile(gsap, composition / "gsap.min.js")
    shutil.copyfile(font, composition / "font.ttf")
    env = {**os.environ, "HYPERFRAMES_NO_TELEMETRY": "1"}
    browser = os.environ.get("CONTENTOPS_HYPERFRAMES_BROWSER")
    if browser:
        env["HYPERFRAMES_BROWSER_PATH"] = browser
        env["PUPPETEER_EXECUTABLE_PATH"] = browser
    cli = ["node", str(cli_value)]
    version_proc = hidden_run([*cli, "--version"], env=env, check=False, timeout=120)
    version = (version_proc.stdout or "").strip() or None
    started = time.monotonic()
    proc = hidden_run([*cli, "render", str(composition), "--output", str(out_file),
                       "--fps", str(fps), "--workers", "2", "--frames-cache-dir", "off"],
                      env=env, check=False, timeout=1800)
    elapsed = time.monotonic() - started
    if proc.returncode != 0 or not out_file.is_file():
        detail = (proc.stderr or proc.stdout or "")[-500:]
        raise EngineError("RENDER_FAILED", f"hyperframes exited {proc.returncode}: {detail}")
    warnings: List[str] = []
    info = _ffprobe(out_file)
    video = _video_stream(info)
    frames = int(video.get("nb_read_frames") or 0)
    expected = max(1, round(spec["duration_ms"] * fps / 1000))
    if frames != expected:
        warnings.append(f"frame count {frames} differs from expected {expected}")
    for key in ("color_primaries", "color_transfer", "color_space"):
        if video.get(key) != "bt709":
            warnings.append(f"{key}={video.get(key)!r} (expected bt709)")
    command = ["node", "<HYPERFRAMES_CLI>", "render", "<composition>", "--output",
               out_file.name, "--fps", str(fps), "--workers", "2", "--frames-cache-dir", "off"]
    return {"command": command, "elapsed_s": elapsed, "frames": frames,
            "warnings": warnings, "version": version}


_RENDERERS = {"pillow-ffmpeg": render_pillow_ffmpeg, "hyperframes": render_hyperframes}


def render_engine(engine: str, spec: Dict[str, Any], out_dir: Path,
                  *, output_name: Optional[str] = None) -> Dict[str, Any]:
    spec_info = engine_registry.require_engine(engine, ROOT)
    if spec_info.contract != "shot-spec":
        raise EngineError("ENGINE_NO_SHOT_RENDERER",
                          f"{engine} uses the {spec_info.contract!r} contract, not shot-spec")
    renderer = _RENDERERS.get(spec_info.name)
    if renderer is None:
        raise EngineError("ENGINE_RENDER_UNSUPPORTED",
                          f"{engine} is registered but has no shot-spec renderer in this checkout")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / (output_name or f"{spec['shot_id']}-{spec_info.name}.mp4")
    probe_result = engine_registry.probe(spec_info.name, ROOT)
    if not probe_result["available"]:
        raise EngineError("RUNTIME_MISSING", probe_result.get("note") or f"{engine} unavailable")
    result = renderer(spec, out_dir, out_file, fps=spec["fps"])
    info = _ffprobe(out_file)
    video = _video_stream(info)
    receipt = shot_engine.build_receipt(
        engine=spec_info.name, engine_version=result.get("version") or probe_result.get("version"),
        contract=spec_info.contract, spec=spec, output_file=out_file.name,
        output_sha256=_sha256(out_file), frames=result["frames"],
        duration_ms=spec["duration_ms"], width=spec["width"], height=spec["height"],
        fps=spec["fps"], command=result["command"], elapsed_s=result["elapsed_s"],
        warnings=result.get("warnings"),
        extra={"probe": {"available": probe_result["available"],
                         "version": probe_result.get("version")},
               "ffprobe": {"codec": video.get("codec_name"), "pix_fmt": video.get("pix_fmt"),
                           "color_space": video.get("color_space"),
                           "nb_read_frames": video.get("nb_read_frames")}})
    receipt_path = out_dir / f"{out_file.stem}.receipt.json"
    receipt_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
    return {"execution": {"state": "EXECUTED", "reused": False},
            "receipt": receipt, "receipt_path": str(receipt_path)}


# ----------------------------------------------------------- compose -------

def compose_ffmpeg(clips: Sequence[Path], audio: Optional[Path], subtitles: Optional[Path],
                   out: Path, *, width: int = 1080, height: int = 1920, fps: int = 30
                   ) -> Dict[str, Any]:
    if not clips:
        raise EngineError("COMPOSE_INVALID", "at least one clip is required")
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        raise EngineError("RUNTIME_MISSING", "ffmpeg/ffprobe not found on PATH")
    out.parent.mkdir(parents=True, exist_ok=True)
    listing = out.parent / f".{out.stem}.concat.txt"
    listing.write_text("".join(f"file '{clip.resolve().as_posix()}'\n" for clip in clips),
                       encoding="utf-8")
    command = ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(listing)]
    index = 1
    if audio is not None:
        command += ["-i", str(audio)]
    filters: List[str] = []
    if subtitles is not None:
        escaped = str(subtitles.resolve()).replace("\\", "/").replace(":", "\\:")
        filters.append(f"[0:v:0]subtitles='{escaped}'[vsub]")
    command += ["-map", "[vsub]" if subtitles is not None else "0:v:0"]
    if audio is not None:
        command += ["-map", f"{index}:a:0"]
    command += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(fps),
                "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out)]
    if subtitles is not None:
        command += ["-filter_complex", ";".join(filters)]
    else:
        command += ["-vf", "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv"]
    started = time.monotonic()
    proc = hidden_run(command, check=False, timeout=1800)
    elapsed = time.monotonic() - started
    if proc.returncode != 0 or not out.is_file():
        raise EngineError("COMPOSE_FAILED", (proc.stderr or "")[-500:])
    info = _ffprobe(out)
    video = _video_stream(info)
    receipt = {
        "schema": engine_registry.RECEIPT_SCHEMA, "engine": "ffmpeg", "engine_version": None,
        "contract": "compose", "shot_id": None,
        "inputs_sha256": shot_engine.inputs_sha256("ffmpeg-compose", {
            "clips": [{"file": clip.name, "sha256": _sha256(clip)} for clip in clips],
            "audio": _sha256(audio) if audio else None,
            "subtitles": _sha256(subtitles) if subtitles else None}),
        "output": {"file": out.name, "sha256": _sha256(out),
                   "frames": int(video.get("nb_read_frames") or 0),
                   "duration_ms": int(round(float(info.get("format", {}).get("duration") or 0) * 1000)),
                   "width": video.get("width"), "height": video.get("height"),
                   "fps": video.get("avg_frame_rate")},
        "command": shot_engine.logical_command(command), "timing": {"elapsed_s": round(elapsed, 3)},
        "warnings": [], "human_review": "NOT_RUN", "production_ready": False,
        "publish_authorized": False, "execution_authorized": False,
    }
    (out.parent / f"{out.stem}.receipt.json").write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"execution": {"state": "EXECUTED", "reused": False}, "receipt": receipt}


# -------------------------------------------------------------- CLI --------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="list registered engines with probes")
    parser.add_argument("--probe", metavar="ENGINE", help="probe one engine")
    parser.add_argument("--engine", help="registered engine name")
    parser.add_argument("--spec", help="engine-neutral shot spec JSON")
    parser.add_argument("--out-dir", help="output directory for the render")
    parser.add_argument("--output", help="output file name")
    parser.add_argument("--compose", action="store_true", help="compose clips into an episode")
    parser.add_argument("--clips", help="comma-separated clip paths")
    parser.add_argument("--audio", help="narration audio path")
    parser.add_argument("--subtitles", help="SRT path")
    parser.add_argument("--out", help="composed output path")
    parser.add_argument("--json", action="store_true")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    if args.list:
        _emit({"registry": engine_registry.REGISTRY_SCHEMA,
               "engines": engine_registry.probe_all(ROOT)}, args.json)
        return 0
    if args.probe:
        try:
            _emit(engine_registry.probe(args.probe, ROOT), args.json)
            return 0
        except EngineError as exc:
            _emit(_blocked(exc.code, exc.detail), args.json)
            return 2
    if args.compose:
        try:
            clips = [Path(item) for item in (args.clips or "").split(",") if item]
            result = compose_ffmpeg(clips, Path(args.audio) if args.audio else None,
                                    Path(args.subtitles) if args.subtitles else None,
                                    Path(args.out))
            _emit(result, args.json)
            return 0
        except EngineError as exc:
            _emit(_blocked(exc.code, exc.detail), args.json)
            return 2
    if not (args.engine and args.spec and args.out_dir):
        _emit(_blocked("USAGE", "--engine, --spec and --out-dir are required"), args.json)
        return 2
    try:
        spec = shot_engine.load_shot_spec(args.spec)
        result = render_engine(args.engine, spec, Path(args.out_dir),
                               output_name=args.output)
        _emit(result, args.json)
        return 0
    except EngineError as exc:
        _emit(_blocked(exc.code, exc.detail), args.json)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
