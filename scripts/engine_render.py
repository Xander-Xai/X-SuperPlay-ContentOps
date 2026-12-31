#!/usr/bin/env python3
"""Render one engine-neutral shot spec with any registered engine (#550).

    python scripts/engine_render.py --list
    python scripts/engine_render.py --probe <engine>
    python scripts/engine_render.py --engine <name> --spec <shot.json> --out-dir <dir>
    python scripts/engine_render.py --engine <name> --spec <shot.json> --out-dir <dir> \
        --project <project dir> --placement-id <id> --asset-id <id>
    python scripts/engine_render.py --compose --clips a.mp4 --audio a.wav \
        [--compositor ffmpeg] --out composed.mp4

Every render writes an ``contentops.engine-receipt/v1`` receipt next to its
output with engine, version, inputs hash, command, timing, frame count and
SHA-256. The command is identical for every engine: switching engines is the
``--engine`` value, not a code change. A missing runtime or an unimplemented
adapter is a BLOCKED receipt, never a silent substitution.

With ``--project`` the render is written into the M5 project as
``assets/generated/<engine>/<asset_id>.mp4`` and registered through
``contentops.media.generated_clip`` exactly like a clip-engine render, so the
storyboard stage can consume it. Without it the render is a standalone sample.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from contentops.media import engine_registry  # noqa: E402
from contentops.media import shot_engine  # noqa: E402
from contentops.media.engine_registry import EngineError  # noqa: E402
from process_utils import hidden_popen, hidden_run  # noqa: E402


def _emit(payload: Dict[str, Any], as_json: bool) -> None:
    # Receipts carry CJK labels and badges. Emit UTF-8 regardless of the host
    # console code page (cp1252 on Windows) so piped JSON stays valid.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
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


# ------------------------------------------------------------ media prep ----

class MediaSource:
    """Decode the source windows a shot spec declares into canvas frames.

    ``active(t_ms)`` returns ``[(segment, PIL.Image | None)]`` for the Pillow
    adapter. Frozen frames (rate 0) decode one frame; playing windows
    (rate 1) decode the window at the output fps into a raw file that is
    memory-mapped frame by frame. The same decoded stills and copied source
    files are what the HTML and React adapters receive, so all engines show
    the same source frame at the same output time.
    """

    def __init__(self, spec: Dict[str, Any], repo_root: Path, work_dir: Path,
                 asset_paths: Dict[str, Path]) -> None:
        self.spec = spec
        self.repo_root = repo_root
        self.work_dir = work_dir
        self.geo = shot_engine.resolve_layout(spec)
        self.fps = int(spec["fps"])
        self.segments: Dict[str, Dict[str, Any]] = {}
        self._maps: Dict[str, Any] = {}
        self.stills: Dict[str, Path] = {}
        self._evidence: List[Dict[str, Any]] = []
        self._asset_sha: Dict[str, str] = {}
        self._extract(spec, asset_paths)

    def evidence(self) -> List[Dict[str, Any]]:
        """What was actually decoded: source frame, PTS, bytes and still hash."""
        return [dict(row) for row in self._evidence]

    def _media_rect(self, seg: Dict[str, Any]) -> Dict[str, int]:
        return shot_engine._media_rect(self.geo, seg)

    def _run_ffmpeg(self, args: List[str]) -> None:
        proc = hidden_run(args, check=False, timeout=900)
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "")[-400:]
            raise EngineError("MEDIA_DECODE_FAILED", f"ffmpeg exited {proc.returncode}: {detail}")

    def _asset_sha256(self, path: Path) -> str:
        key = str(path)
        if key not in self._asset_sha:
            self._asset_sha[key] = _sha256(path)
        return self._asset_sha[key]

    def _extract(self, spec: Dict[str, Any], asset_paths: Dict[str, Path]) -> None:
        for index, seg in enumerate(spec.get("media") or []):
            source = asset_paths.get(seg["asset"])
            if source is None or not source.is_file():
                raise EngineError("MEDIA_DECODE_FAILED", f"asset {seg['asset']} has no file")
            rect = self._media_rect(seg)
            rw, rh = rect["w"], rect["h"]
            cx, cy, cw, ch = seg["crop_xywh"]
            filt = (f"crop={cw}:{ch}:{cx}:{cy}:exact=1,"
                    f"scale={rw}:{rh}:flags=lanczos")
            stem = f"seg-{index}-{seg['id']}"
            source_fps = float(seg.get("source_fps") or self.fps)
            if seg["rate"] == 0:
                if seg.get("source_frame") is None:
                    raise EngineError("SHOT_SPEC_INVALID",
                                      f"{seg['id']}: a frozen frame needs an explicit source_frame")
                frame_no = int(seg["source_frame"])
                raw = self.work_dir / f"{stem}.rgb"
                # Decode by exact frame index: a rounded millisecond seek read
                # frame 126 when 125 was declared (Audit 2, 1024 evidence).
                self._run_ffmpeg(["ffmpeg", "-v", "error", "-y", "-i", str(source),
                                  "-vf", f"select=eq(n\\,{frame_no}),{filt}",
                                  "-fps_mode", "passthrough", "-frames:v", "1",
                                  "-f", "rawvideo", "-pix_fmt", "rgb24", str(raw)])
                self.segments[seg["id"]] = {"kind": "still", "raw": raw, "w": rw, "h": rh,
                                            "frames": 1, "source_frame": frame_no}
            else:
                frames = max(1, int(round((seg["to_ms"] - seg["from_ms"]) * self.fps / 1000.0)))
                start_frame = seg.get("source_start_frame")
                if start_frame is None:
                    start_frame = int(round((seg.get("source_start_ms") or 0) * source_fps / 1000.0))
                start_frame = int(start_frame)
                needed = max(frames, int(round((seg["to_ms"] - seg["from_ms"]) * source_fps / 1000.0)))
                raw = self.work_dir / f"{stem}.rgb"
                self._run_ffmpeg(["ffmpeg", "-v", "error", "-y", "-i", str(source),
                                  "-vf", (f"select=between(n\\,{start_frame}\\,{start_frame + needed - 1}),"
                                          f"fps={self.fps},{filt}"),
                                  "-fps_mode", "passthrough", "-frames:v", str(frames),
                                  "-f", "rawvideo", "-pix_fmt", "rgb24", str(raw)])
                self.segments[seg["id"]] = {"kind": "play", "raw": raw, "w": rw, "h": rh,
                                            "frames": frames, "source_start_frame": start_frame}
            info = self.segments[seg["id"]]
            expected = info["frames"] * rw * rh * 3
            actual = info["raw"].stat().st_size if info["raw"].is_file() else 0
            if actual < expected:
                raise EngineError(
                    "MEDIA_DECODE_FAILED",
                    f"{seg['id']}: decoded {actual} bytes, expected {expected} "
                    f"(source {source.name}, frame {seg.get('source_frame', seg.get('source_start_frame'))})")
            info["raw"].write_bytes(info["raw"].read_bytes()[:expected])
            rgb_sha = hashlib.sha256(info["raw"].read_bytes()[:expected]).hexdigest()
            info["rgb_sha256"] = rgb_sha
            entry: Dict[str, Any] = {
                "id": seg["id"], "asset": seg["asset"],
                "asset_sha256": self._asset_sha256(source),
                "rate": seg["rate"], "crop_xywh": list(seg["crop_xywh"]),
                "source_fps": source_fps, "rect": rect, "frames": info["frames"],
                "decoded_rgb_sha256": rgb_sha,
                "badge": seg.get("badge") or "",
            }
            if seg["rate"] == 0:
                entry["source_frame"] = info["source_frame"]
                entry["pts_ms"] = int(round(info["source_frame"] * 1000.0 / source_fps))
            else:
                entry["source_start_frame"] = info["source_start_frame"]
                entry["pts_ms"] = int(round(info["source_start_frame"] * 1000.0 / source_fps))
            self._evidence.append(entry)

    def _image(self, info: Dict[str, Any], frame: int):
        from PIL import Image
        data = info["raw"].read_bytes() if info["kind"] == "still" else None
        size = info["w"] * info["h"] * 3
        if data is not None:
            return Image.frombuffer("RGB", (info["w"], info["h"]), data, "raw", "RGB", 0, 1).copy()
        import mmap
        key = str(info["raw"])
        if key not in self._maps:
            handle = open(info["raw"], "rb")
            self._maps[key] = (handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ))
        mm = self._maps[key][1]
        offset = (max(0, min(info["frames"] - 1, frame))) * size
        return Image.frombuffer("RGB", (info["w"], info["h"]), mm[offset:offset + size],
                                "raw", "RGB", 0, 1).copy()

    def active(self, t_ms: float):
        result = []
        frame_no = int(round(t_ms * self.fps / 1000.0))
        for seg in self.spec.get("media") or []:
            begin = int(seg.get("from_frame", int(round(seg["from_ms"] * self.fps / 1000.0))))
            end = int(seg.get("to_frame", int(round(seg["to_ms"] * self.fps / 1000.0))))
            if not (begin <= frame_no < end):
                continue
            info = self.segments.get(seg["id"])
            if info is None:
                continue
            if info["kind"] == "still":
                result.append((seg, self._image(info, 0)))
            else:
                result.append((seg, self._image(info, frame_no - begin)))
        return result

    def write_still_png(self, seg_id: str, target: Path) -> None:
        info = self.segments[seg_id]
        image = self._image(info, 0)
        target.parent.mkdir(parents=True, exist_ok=True)
        image.save(target)
        for row in self._evidence:
            if row["id"] == seg_id:
                row["decoded_png_sha256"] = _sha256(target)

    def close(self) -> None:
        for handle, mm in self._maps.values():
            try:
                mm.close()
            except (BufferError, ValueError):
                pass
            handle.close()
        self._maps.clear()


def _asset_paths(spec: Dict[str, Any], repo_root: Path) -> Dict[str, Path]:
    paths: Dict[str, Path] = {}
    root = Path(repo_root).resolve()
    for asset in spec.get("assets") or []:
        if asset.get("path"):
            paths[asset["id"]] = (root / str(asset["path"]).replace("\\", "/")).resolve()
    return paths


# ---------------------------------------------------------- renderers ------

def render_pillow_ffmpeg(spec: Dict[str, Any], out_dir: Path, out_file: Path,
                         *, fps: int, repo_root: Path = ROOT,
                         work_dir: Optional[Path] = None) -> Dict[str, Any]:
    from PIL import Image  # noqa: F401 - probe before spawning ffmpeg

    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        raise EngineError("RUNTIME_MISSING", "ffmpeg/ffprobe not found on PATH")
    frames = max(1, round(spec["duration_ms"] * fps / 1000))
    out_dir.mkdir(parents=True, exist_ok=True)
    work = Path(work_dir) if work_dir else out_dir / f".pillow-{spec['shot_id']}"
    work.mkdir(parents=True, exist_ok=True)
    source = None
    if spec.get("media"):
        source = MediaSource(spec, repo_root, work, _asset_paths(spec, repo_root))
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
    media_evidence: List[Dict[str, Any]] = []
    try:
        for index in range(frames):
            t_ms = index * 1000.0 / fps
            image = shot_engine.render_pillow_frame(spec, t_ms, base=static, media=source)
            proc.stdin.write(image.tobytes())
        proc.stdin.close()
        stderr = proc.stderr.read()
        if isinstance(stderr, bytes):
            stderr = stderr.decode("utf-8", "ignore")
        code = proc.wait(timeout=3600)
    finally:
        if proc.poll() is None:
            proc.kill()
        if source is not None:
            media_evidence = source.evidence()
            source.close()
        if work_dir is None:
            shutil.rmtree(work, ignore_errors=True)
    elapsed = time.monotonic() - started
    if code != 0:
        raise EngineError("RENDER_FAILED", f"ffmpeg exited {code}: {stderr[-400:]}")
    return {"command": command + ["(rawvideo frames on stdin)"], "elapsed_s": elapsed,
            "frames": frames, "warnings": [], "version": None,
            "media_evidence": media_evidence}


def render_hyperframes(spec: Dict[str, Any], out_dir: Path, out_file: Path,
                       *, fps: int, repo_root: Path = ROOT,
                       work_dir: Optional[Path] = None) -> Dict[str, Any]:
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
    if composition.exists():
        shutil.rmtree(composition)
    composition.mkdir(parents=True)
    frames_rel: Dict[str, str] = {}
    media_rel: Dict[str, str] = {}
    source = None
    media_evidence: List[Dict[str, Any]] = []
    try:
        if spec.get("media"):
            work = Path(work_dir) if work_dir else composition / ".src"
            work.mkdir(parents=True, exist_ok=True)
            source = MediaSource(spec, repo_root, work, _asset_paths(spec, repo_root))
            for seg in spec["media"]:
                if seg["rate"] == 0:
                    rel = f"frames/{seg['id']}.png"
                    source.write_still_png(seg["id"], composition / rel)
                    frames_rel[seg["id"]] = rel
                else:
                    src = _asset_paths(spec, repo_root)[seg["asset"]]
                    rel = f"media/{seg['asset']}{src.suffix.lower() or '.mp4'}"
                    (composition / rel).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(src, composition / rel)
                    media_rel[seg["asset"]] = rel
        (composition / "index.html").write_text(
            shot_engine.build_hyperframes_html(spec, frames=frames_rel, media_files=media_rel),
            encoding="utf-8")
    finally:
        if source is not None:
            media_evidence = source.evidence()
            source.close()
        if source is not None and work_dir is None:
            shutil.rmtree(composition / ".src", ignore_errors=True)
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
                      env=env, check=False, timeout=3600)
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
            "warnings": warnings, "version": version, "media_evidence": media_evidence}


def _normalize_bt709(raw: Path, target: Path) -> None:
    """Re-encode a renderer's full-range output into BT.709 limited yuv420p."""
    proc = hidden_run(["ffmpeg", "-y", "-v", "error", "-i", str(raw),
                       "-vf", "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv,"
                              "scale=in_range=pc:out_range=tv,format=yuv420p",
                       "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                       "-movflags", "+faststart", str(target)], check=False, timeout=3600)
    if proc.returncode != 0 or not target.is_file():
        raise EngineError("RENDER_FAILED", f"normalize failed: {(proc.stderr or '')[-300:]}")


def render_remotion(spec: Dict[str, Any], out_dir: Path, out_file: Path,
                    *, fps: int, repo_root: Path = ROOT,
                    work_dir: Optional[Path] = None) -> Dict[str, Any]:
    root_value = os.environ.get("CONTENTOPS_REMOTION_ROOT")
    if not root_value or not Path(root_value).is_dir():
        raise EngineError("RUNTIME_MISSING",
                          "set CONTENTOPS_REMOTION_ROOT to an installed Remotion 4.0.551 tree")
    cli = Path(root_value) / "node_modules" / "@remotion" / "cli" / "remotion-cli.js"
    if not cli.is_file():
        raise EngineError("RUNTIME_MISSING", f"Remotion CLI missing under {root_value}")
    if not shutil.which("node"):
        raise EngineError("RUNTIME_MISSING", "node is not on PATH")
    project = out_dir / "remotion" / spec["shot_id"]
    if project.exists():
        shutil.rmtree(project)
    (project / "src").mkdir(parents=True)
    (project / "public").mkdir(parents=True)
    (project / "src" / "index.tsx").write_text(shot_engine._REMOTION_INDEX_TSX, encoding="utf-8")
    frames_rel: Dict[str, str] = {}
    media_rel: Dict[str, str] = {}
    source = None
    media_evidence: List[Dict[str, Any]] = []
    try:
        if spec.get("media"):
            work = Path(work_dir) if work_dir else project / ".src"
            work.mkdir(parents=True, exist_ok=True)
            source = MediaSource(spec, repo_root, work, _asset_paths(spec, repo_root))
            for seg in spec["media"]:
                if seg["rate"] == 0:
                    rel = f"frames/{seg['id']}.png"
                    source.write_still_png(seg["id"], project / "public" / rel)
                    frames_rel[seg["id"]] = rel
                else:
                    src = _asset_paths(spec, repo_root)[seg["asset"]]
                    rel = f"media/{seg['asset']}{src.suffix.lower() or '.mp4'}"
                    (project / "public" / rel).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(src, project / "public" / rel)
                    media_rel[seg["asset"]] = rel
    finally:
        if source is not None:
            media_evidence = source.evidence()
            source.close()
        if source is not None and work_dir is None:
            shutil.rmtree(project / ".src", ignore_errors=True)
    props = shot_engine.remotion_props(spec, frames=frames_rel, media_files=media_rel)
    (project / "props.json").write_text(json.dumps(props, ensure_ascii=False), encoding="utf-8")
    raw = (project / "raw.mp4").resolve()
    out_file = Path(out_file).resolve()
    command = ["node", str(cli), "render", "src/index.tsx", "ShotFilm", str(raw),
               "--props", "props.json", "--codec", "h264", "--pixel-format", "yuv420p",
               "--muted", "--overwrite"]
    browser = os.environ.get("CONTENTOPS_REMOTION_BROWSER")
    if browser and Path(browser).is_file():
        command += ["--browser-executable", browser, "--gl", "angle"]
    version_proc = hidden_run(["node", "-e",
                               f"console.log(require('{str(root_value).replace(chr(92), '/')}"
                               f"/node_modules/remotion/package.json').version)"],
                              check=False, timeout=60)
    version = (version_proc.stdout or "").strip() or None
    started = time.monotonic()
    proc = hidden_run(command, cwd=str(project), check=False, timeout=5400)
    elapsed = time.monotonic() - started
    (project / "render.log").write_text((proc.stdout or "") + "\n" + (proc.stderr or ""),
                                        encoding="utf-8")
    if proc.returncode != 0 or not raw.is_file():
        detail = (proc.stderr or proc.stdout or "")[-500:]
        raise EngineError("RENDER_FAILED", f"remotion exited {proc.returncode}: {detail}")
    _normalize_bt709(raw, out_file)
    warnings: List[str] = []
    info = _ffprobe(out_file)
    video = _video_stream(info)
    frames = int(video.get("nb_read_frames") or 0)
    expected = max(1, round(spec["duration_ms"] * fps / 1000))
    if frames != expected:
        warnings.append(f"frame count {frames} differs from expected {expected}")
    command_log = ["node", "<REMOTION_CLI>", "render", "src/index.tsx", "ShotFilm", "<out.mp4>",
                   "--props", "props.json", "--codec", "h264", "--pixel-format", "yuv420p",
                   "--muted", "--overwrite"]
    return {"command": command_log, "elapsed_s": elapsed, "frames": frames,
            "warnings": warnings, "version": version, "project": str(project.name),
            "media_evidence": media_evidence}


_RENDERERS = {"pillow-ffmpeg": render_pillow_ffmpeg, "hyperframes": render_hyperframes,
              "remotion-film": render_remotion}


def render_engine(engine: str, spec: Dict[str, Any], out_dir: Path,
                  *, output_name: Optional[str] = None,
                  repo_root: Path = ROOT, project: Optional[Path] = None,
                  placement_id: Optional[str] = None, asset_id: Optional[str] = None
                  ) -> Dict[str, Any]:
    spec_info = engine_registry.require_engine(engine, repo_root)
    if spec_info.contract != "shot-spec":
        raise EngineError("ENGINE_NO_SHOT_RENDERER",
                          f"{engine} uses the {spec_info.contract!r} contract, not shot-spec")
    adapter_name = str((spec_info.metadata or {}).get("adapter") or spec_info.name)
    renderer = _RENDERERS.get(adapter_name)
    if renderer is None:
        raise EngineError("ENGINE_RENDER_UNSUPPORTED",
                          f"{engine} is registered but has no shot-spec renderer in this checkout")
    evidence = shot_engine.validate_evidence(spec, repo_root)
    probe_result = engine_registry.probe(spec_info.name, repo_root)
    if not probe_result["available"]:
        raise EngineError("RUNTIME_MISSING", probe_result.get("note") or f"{engine} unavailable")
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    if project is not None:
        if not placement_id or not asset_id:
            raise EngineError("USAGE", "--project needs --placement-id and --asset-id")
        project = Path(project).resolve()
        logical_dir = project / "assets" / "generated" / spec_info.name
        out_file = logical_dir / f"{asset_id}.mp4"
    else:
        out_file = out_dir / (output_name or f"{spec['shot_id']}-{spec_info.name}.mp4")
    out_file.parent.mkdir(parents=True, exist_ok=True)
    result = renderer(spec, out_dir, out_file, fps=spec["fps"], repo_root=repo_root)
    declared_media = {row["id"]: row for row in evidence.get("media") or []}
    observed: Dict[str, Dict[str, Any]] = {}
    for obs in result.get("media_evidence") or []:
        planned = declared_media.get(str(obs.get("id")))
        if planned is None:
            raise EngineError("EVIDENCE_MISMATCH",
                              f"media segment {obs.get('id')} was decoded but is not evidence-bound")
        rate = float(planned.get("rate", 0.0))
        if rate == 0.0:
            mismatch = (int(obs.get("source_frame", -1)) != int(planned["source_frame"]))
        else:
            mismatch = (int(obs.get("source_start_frame", -1)) != int(planned["source_start_frame"]))
        if (mismatch
                or obs.get("asset_sha256") != planned.get("asset_sha256")
                or int(obs.get("pts_ms", -1)) != int(planned.get("pts_ms", -2))
                or list(obs.get("crop_xywh") or []) != list(planned.get("crop_xywh") or [])
                or str(obs.get("badge") or "") != str(planned.get("badge") or "")):
            raise EngineError("EVIDENCE_MISMATCH",
                              f"decoded media segment {obs.get('id')} does not match its verified binding")
        observed[str(obs["id"])] = {**planned, **obs,
                                    "reading": planned.get("reading"),
                                    "boundary_frame": planned.get("boundary_frame")}
    for seg_id in declared_media:
        if seg_id not in observed:
            raise EngineError("EVIDENCE_MISMATCH",
                              f"declared media segment {seg_id} was not decoded by {engine}")
    if declared_media:
        evidence = {**evidence, "media": [observed[seg_id] for seg_id in declared_media]}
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
               "browser": (os.environ.get("CONTENTOPS_REMOTION_BROWSER") if spec_info.name == "remotion-film"
                           else os.environ.get("CONTENTOPS_HYPERFRAMES_BROWSER")),
               # Basename only: the receipt is committed and must not carry a
               # host-specific absolute font path.
               "font": (Path(shot_engine.pillow_font_path()).name
                        if shot_engine.pillow_font_path() else None),
               "adapter": adapter_name,
               "caption_events": len(spec.get("caption_events") or []),
               **({"placement_id": placement_id, "asset_id": asset_id} if project is not None else {}),
               "evidence": evidence,
               "pure_picture": {"file": out_file.name, "sha256": _sha256(out_file),
                                "note": "composed output may add narration only"},
               "ffprobe": {"codec": video.get("codec_name"), "pix_fmt": video.get("pix_fmt"),
                           "color_space": video.get("color_space"),
                           "color_transfer": video.get("color_transfer"),
                           "color_primaries": video.get("color_primaries"),
                           "color_range": video.get("color_range"),
                           "nb_read_frames": video.get("nb_read_frames")}})
    receipt_path = out_dir / f"{out_file.stem}.receipt.json"
    receipt_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
    payload: Dict[str, Any] = {"execution": {"state": "EXECUTED", "reused": False},
                               "receipt": receipt, "receipt_path": str(receipt_path)}
    if project is not None:
        from contentops.media.generated_clip import register_generated_clip, restore_clip_files_on_error
        # The asset gate validates a VIDEO receipt as a sibling of the MP4
        # (contentops.video-receipt/v1); the unified engine receipt is the
        # project-side record and is cross-referenced from it.
        sidecar_name = f"{asset_id}.mp4.receipt.json"
        sidecar_asset = out_file.with_name(sidecar_name)
        fingerprint = shot_engine.inputs_sha256(spec_info.name, spec)
        logical = "project://" + out_file.resolve().relative_to(project).as_posix()
        receipt["output"]["path"] = logical
        receipt["output"]["repo_path"] = out_file.resolve().relative_to(project).as_posix()
        receipt["output_sha256"] = receipt["output"]["sha256"]
        receipt["sha256"] = receipt["output"]["sha256"]
        sidecar_payload = {
            "schema": "contentops.video-receipt/v1",
            "run_id": f"{project.name}-{asset_id}-{fingerprint[:12]}",
            "engine": spec_info.name,
            "backend_version": receipt.get("engine_version"),
            "placement_id": placement_id,
            "asset_id": asset_id,
            "fingerprint": fingerprint,
            "source_rights": "GENERATED_LOCAL_NO_COMMERCIAL_CLEARANCE",
            "output_sha256": receipt["output"]["sha256"],
            "output": {"path": logical, "repo_path": out_file.resolve().relative_to(project).as_posix(),
                       "output_sha256": receipt["output"]["sha256"]},
            "generated": True,
            "evidence_capable": False,
            "technical_qc": {"approved": True, "reasons": [],
                             "probe": {key: value for key, value in receipt["ffprobe"].items()
                                       if key != "frame_timestamps"}},
            "human_review": "PENDING_FOUNDER_REVIEW",
            "production_ready": False,
            "publish_authorized": False,
            "engine_receipt": "project://receipts/" + f"{spec_info.name}-{asset_id}.json",
        }
        # Same-project engine switching replaces the same asset id. Every file
        # a failed registration could touch is snapshotted and restored
        # together, so a refused render never leaves a half-switched pointer.
        manifest_dir = project / "work" / "m45"
        guarded: List[Path] = [
            out_file, sidecar_asset,
            project / "receipts" / f"{spec_info.name}-{asset_id}.json",
            project / "sources" / "assets.json", project / "script" / "assets.json",
        ]
        if manifest_dir.is_dir():
            guarded.extend(sorted(manifest_dir.glob("*-media-manifest.json")))
        try:
            with restore_clip_files_on_error(project, guarded):
                sidecar_asset.write_text(
                    json.dumps(sidecar_payload, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
                registration = register_generated_clip(
                    project=project, repo_root=Path(repo_root),
                    asset_id=asset_id, placement_id=placement_id, output=out_file,
                    sha256=receipt["output"]["sha256"], fingerprint=fingerprint,
                    backend=spec_info.name, receipt_name=sidecar_name)
                receipt["asset_registration"] = registration
                project_receipt = project / "receipts" / f"{spec_info.name}-{asset_id}.json"
                project_receipt.parent.mkdir(parents=True, exist_ok=True)
                project_receipt.write_text(
                    json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except (ValueError, OSError) as exc:
            raise EngineError("REGISTRATION_FAILED", str(exc)) from None
        payload["execution"]["adapter_receipt"] = (
            "project://receipts/" + f"{spec_info.name}-{asset_id}.json")
        payload["registration"] = registration
    return payload


# ----------------------------------------------------------- compose -------

def _ffmpeg_version() -> Optional[str]:
    proc = hidden_run(["ffmpeg", "-version"], check=False, timeout=60)
    line = (proc.stdout or "").splitlines()[0] if (proc.stdout or "").strip() else ""
    parts = line.split()
    return parts[2] if len(parts) > 2 and parts[0].lower().startswith("ffmpeg") else None


def compose_ffmpeg(clips: Sequence[Path], audio: Optional[Path], subtitles: Optional[Path],
                   out: Path, *, width: int = 1080, height: int = 1920, fps: int = 30
                   ) -> Dict[str, Any]:
    if not clips:
        raise EngineError("COMPOSE_INVALID", "at least one clip is required")
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        raise EngineError("RUNTIME_MISSING", "ffmpeg/ffprobe not found on PATH")
    for clip in clips:
        if not clip.is_file():
            raise EngineError("COMPOSE_INVALID", f"clip is missing: {clip.name}")
    out.parent.mkdir(parents=True, exist_ok=True)
    listing = out.parent / f".{out.stem}.concat.txt"
    listing.write_text("".join(f"file '{clip.resolve().as_posix()}'\n" for clip in clips),
                       encoding="utf-8")
    command = ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(listing)]
    index = 1
    if audio is not None:
        if not audio.is_file():
            raise EngineError("COMPOSE_INVALID", "audio file is missing")
        command += ["-i", str(audio)]
    filters: List[str] = []
    if subtitles is not None:
        escaped = str(subtitles.resolve()).replace("\\", "/").replace(":", "\\:")
        filters.append(f"[0:v:0]subtitles='{escaped}'[vsub]")
    command += ["-map", "[vsub]" if subtitles is not None else "0:v:0"]
    if audio is not None:
        command += ["-map", f"{index}:a:0"]
    if subtitles is not None:
        command += ["-filter_complex", ";".join(filters)]
    else:
        # Output options must come before the output path: ffmpeg silently
        # ignores a trailing -vf, so a clip that carries no colour tags (for
        # example a Huashu Art Motion render) stayed untagged after compose.
        command += ["-vf", "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv"]
    command += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(fps),
                "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out)]
    started = time.monotonic()
    proc = hidden_run(command, check=False, timeout=3600)
    elapsed = time.monotonic() - started
    if proc.returncode != 0 or not out.is_file():
        raise EngineError("COMPOSE_FAILED", (proc.stderr or "")[-500:])
    info = _ffprobe(out)
    video = _video_stream(info)
    receipt = {
        "schema": engine_registry.RECEIPT_SCHEMA, "engine": "ffmpeg", "compositor": "ffmpeg",
        "engine_version": _ffmpeg_version(),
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
    parser.add_argument("--project", help="M5 project directory to register the render into")
    parser.add_argument("--placement-id", help="M5 placement id for the registration")
    parser.add_argument("--asset-id", help="M5 asset id for the registration")
    parser.add_argument("--compose", action="store_true", help="compose clips into an episode")
    parser.add_argument("--compositor", default="ffmpeg", choices=("ffmpeg", "easel"),
                        help="explicit compositor for --compose (default ffmpeg)")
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
            if args.compositor != "ffmpeg":
                raise EngineError("COMPOSITOR_UNAVAILABLE",
                                  f"{args.compositor} is not implemented as an experimental compositor; "
                                  "the production Easel decision belongs to ADR-023")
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
                               output_name=args.output, repo_root=ROOT,
                               project=Path(args.project) if args.project else None,
                               placement_id=args.placement_id, asset_id=args.asset_id)
        _emit(result, args.json)
        return 0
    except EngineError as exc:
        _emit(_blocked(exc.code, exc.detail), args.json)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
