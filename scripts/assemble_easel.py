#!/usr/bin/env python3
"""Run upstream Easel's assemble.py for a project, working around its Windows
subtitle-path bug WITHOUT modifying upstream.

Upstream `auto-short-video/scripts/assemble.py` escapes the subtitle path like:

    escaped = str(ass_path).replace("'", "\\\\'").replace(":", "\\\\:")
    _run(["ffmpeg", ..., "-vf", f"subtitles='{escaped}'", ...])

That escapes the drive-letter colon but leaves Windows path separators bare.
ffmpeg's filter parser then eats the backslashes, so
`D:\\Temp\\tmp123\\sub.ass` arrives as `D:Temptmp123sub.ass` and the subtitles
filter aborts:

    [Parsed_subtitles_0] Unable to open D:Temptmp0kbmkti2sub.ass
    [AVFilterGraph] Error initializing filters

Strategy (orchestration only, upstream file untouched):
  1. Run upstream assemble.py with the subtitle field REMOVED from a temp copy
     of the storyboard. Everything upstream does — per-shot composition, padding,
     concat, narration/BGM mixing — runs on the real upstream code path.
  2. Burn the subtitles ourselves in one extra ffmpeg pass. Run ffmpeg in the
     temporary subtitle directory and refer to the fixed relative filename,
     so the filter parser does not have to interpret a Windows absolute path.

The recipe mirrors upstream's own subtitle styling knobs (--sub-font / --sub-size
/ --sub-margin-v default to the same values upstream would have used).
"""

import argparse
import json
import math
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path
from subprocess import TimeoutExpired

from process_utils import hidden_run, python_executable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

DEFAULT_SUB_FONT = "Noto Sans CJK SC"


def _upstream_assemble() -> Path:
    """Resolve the single pinned production composer (v0.3.0)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from contentops.easel.skill_paths import resolve_skill_dir
    from resolve_easel import resolve_easel
    res = resolve_easel(live=False)
    if res["status"] != "OK":
        raise RuntimeError("Easel runtime not usable: "
                           + "; ".join(res.get("reasons", ["unknown"])))
    return (resolve_skill_dir(Path(res["easel_dir"]), "auto-short-video", layout=res.get("layout"))
            / "scripts" / "assemble.py")


def _subtitle_vf(ass_path: Path) -> str:
    # Forward slashes survive ffmpeg's filter parser; the drive colon must be escaped.
    posix = ass_path.resolve().as_posix()
    return f"subtitles=filename='{posix.replace(':', chr(92) + ':')}'"


def _ms(stamp: str) -> int:
    match = re.fullmatch(r"(\d+):(\d{2}):(\d{2})[,.](\d{1,3})", stamp)
    if not match:
        raise ValueError("invalid subtitle timestamp")
    hours, minutes, seconds = (int(value) for value in match.groups()[:3])
    if minutes >= 60 or seconds >= 60:
        raise ValueError("invalid subtitle timestamp")
    millis = int(match.group(4).ljust(3, "0"))
    return hours * 3600000 + minutes * 60000 + seconds * 1000 + millis


def _caption_srt(shots: list, narration: object, destination: Path, *, env: dict) -> list[float]:
    """Create captions with the same per-shot duration rule as Easel v0.3."""
    if not shots or any(not isinstance(shot, dict) for shot in shots):
        raise ValueError("invalid storyboard shots")
    default_duration = 3.0
    if narration and any(not shot.get("duration") for shot in shots):
        probe = hidden_run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "default=nw=1:nk=1", str(narration)],
                           timeout=120, env=env)
        if probe.returncode != 0:
            raise ValueError("could not read narration duration")
        total = float(probe.stdout.strip())
        if not math.isfinite(total) or total <= 0:
            raise ValueError("invalid narration duration")
        default_duration = max(1.0, total / len(shots))
    elapsed = 0.0
    cues = []
    durations = []

    def timestamp(seconds: float) -> str:
        value = int(seconds * 1000)
        hours, value = divmod(value, 3600000)
        minutes, value = divmod(value, 60000)
        seconds, milliseconds = divmod(value, 1000)
        return f"{hours:02d}:{minutes:02d}:{seconds:02d},{milliseconds:03d}"

    for shot in shots:
        if not isinstance(shot, dict):
            raise ValueError("invalid storyboard shot")
        raw_duration = shot.get("duration")
        if isinstance(raw_duration, bool):
            raise ValueError("invalid shot duration")
        duration = float(raw_duration or default_duration)
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError("invalid shot duration")
        durations.append(duration)
        caption = shot.get("caption") or ""
        if not isinstance(caption, str) or "\x00" in caption:
            raise ValueError("invalid shot caption")
        caption = caption.strip().replace("\r\n", "\n").replace("\r", "\n")
        if caption:
            caption = " ".join(caption.splitlines())
            cues.append(f"{len(cues) + 1}\n{timestamp(elapsed)} --> {timestamp(elapsed + duration)}\n{caption}\n")
        elapsed += duration
    if not cues:
        raise ValueError("no captions to burn")
    destination.write_text("\n".join(cues), encoding="utf-8")
    return durations


def _wrap(text: str, width_px: int, font_size: int) -> str:
    """Break a cue into lines of at most width_px, joined with ASS \\N.

    Measured advance widths (libass, CJK face): a full-width glyph advances
    ~font_size px, a latin glyph ~font_size/2 px (ratio 2.02:1 measured at 54).
    """
    cjk_px = font_size
    lat_px = font_size / 2.0

    def px(s: str) -> float:
        return sum(cjk_px if ord(c) > 0x2E80 else lat_px for c in s)

    lines, cur, cur_px = [], "", 0.0
    for ch in text:
        wpx = cjk_px if ord(ch) > 0x2E80 else lat_px
        if cur and cur_px + wpx > width_px:
            lines.append(cur)
            cur, cur_px = "", 0.0
        cur += ch
        cur_px += wpx
    if cur:
        lines.append(cur)
    return lines


def _fit(text: str, width_px: int, font_size: int, max_lines: int = 2,
         *, strict: bool = False) -> tuple[int, str]:
    """Shrink the font until the cue fits in max_lines. Returns (size, body).

    Uses an inline ASS override so each cue can carry its own size; the style's
    default stays at font_size.
    """
    size = font_size
    floor = min(font_size, max(1, 22, int(font_size * 0.6)))
    while size >= floor:
        lines = _wrap(text, width_px, size)
        if len(lines) <= max_lines:
            return size, "\\N".join(lines)
        size -= 2
    lines = _wrap(text, width_px, floor)
    if strict and len(lines) > max_lines:
        raise ValueError("subtitle cue exceeds the supported display area")
    return floor, "\\N".join(lines[:max_lines])


def _srt_to_ass(srt_path: Path, ass_path: Path, w: int, h: int,
                font: str, font_size: int, margin_v: int, *, strict: bool = False) -> None:
    """Mirror upstream _srt_to_ass styling (bottom-centre, wrapped at 2 lines)."""
    def ts(ms: int) -> str:
        h_, rem = divmod(ms, 3600000)
        m_, rem = divmod(rem, 60000)
        s_, ms_ = divmod(rem, 1000)
        # ASS wants centiseconds (2 digits); libass reads a 3-digit fraction as
        # cs*10, which stretches every cue and makes neighbours overlap.
        return f"{h_}:{m_:02d}:{s_:02d}.{ms_ // 10:02d}"

    cues = []
    blocks = srt_path.read_text(encoding="utf-8-sig").strip().split("\n\n")
    for b in blocks:
        lines = [l.strip() for l in b.splitlines() if l.strip()]
        if len(lines) >= 2 and "-->" in lines[1]:
            idx = lines[0]
            start, _, end = lines[1].partition("-->")
            text = " ".join(lines[2:])
            if strict and ("{" in text or "}" in text or "\\" in text):
                raise ValueError("subtitle contains unsupported ASS control characters")
            cues.append((ts(_ms(start.strip())), ts(_ms(end.strip())), text))
        elif strict and lines:
            raise ValueError("subtitle contains an invalid cue")

    if strict and (not cues or any(not text.strip() for _, _, text in cues)):
        raise ValueError("subtitle has no usable text cues")

    # edge-tts emits cues that can overlap by a few hundred ms; clamp so two
    # lines never render stacked on top of each other.
    fixed = []
    for i, (s, e, t) in enumerate(cues):
        start, end = _ms(s), _ms(e)
        if fixed and start < _ms(fixed[-1][1]):
            start = _ms(fixed[-1][1])
        if end <= start:
            if strict:
                raise ValueError("subtitle cue has no visible duration after overlap adjustment")
            end = start + 600
        fixed.append((ts(start), ts(end), t))

    # WrapStyle 2 disables libass auto-wrap, so the wrap width is fully
    # determined here: 86% of frame width leaves a clear side margin.
    width_px = int(w * 0.86)
    body = ""
    for s, e, t in fixed:
        size, text = _fit(t, width_px, font_size, strict=strict)
        override = "" if size == font_size else f"{{\\fs{size}}}"
        body += f"Dialogue: 0,{s},{e},D,,0,0,0,,{override}{text}\n"

    head = (
        "[Script Info]\nScriptType: v4.00+\n"
        f"PlayResX: {w}\nPlayResY: {h}\n"
        "ScaledBorderAndShadow: yes\nWrapStyle: 2\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, "
        "ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding\n"
        f"Style: D,{font},{font_size},&H00FFFFFF,&H00FFFFFF,&H00000000,"
        f"&H80000000,0,0,0,0,100,100,0,0,1,{max(2, font_size // 12)},0,2,"
        f"0,0,{margin_v},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, "
        "Effect, Text\n"
    )
    ass_path.write_text(head + body, encoding="utf-8")


def _run_impl(project: Path, out_name: str = "easel") -> dict:
    project = project.resolve()
    storyboard = project / "script" / "storyboard.json"
    if not storyboard.exists():
        return {"status": "BLOCKED", "reason": f"storyboard missing: {storyboard}"}
    try:
        upstream_assemble = _upstream_assemble()
    except RuntimeError as e:
        return {"status": "BLOCKED", "reason": str(e)}

    sb = json.loads(storyboard.read_text(encoding="utf-8"))
    sub_rel = sb.get("subtitle")
    has_captions = any(isinstance(shot, dict) and shot.get("caption")
                       for shot in sb.get("shots", []))
    size = sb.get("size") or "1080x1920"
    try:
        w, h = (int(x) for x in str(size).lower().split("x"))
        if w <= 0 or h <= 0:
            raise ValueError("dimensions must be positive")
    except (TypeError, ValueError):
        return {"status": "BLOCKED", "stage": "storyboard",
                "reason": "invalid video size; expected positive WIDTHxHEIGHT"}

    # Upstream requires the output to live under outputs/<topic>/; keep it there,
    # then copy into the project so the project owns its deliverable.
    # v0.3.0 is the single runtime layout (skills/builtin).
    easel_dir = upstream_assemble.parents[4]
    topic_out = easel_dir / "outputs" / project.name
    topic_out.mkdir(parents=True, exist_ok=True)
    upstream_out = topic_out / "final.mp4"

    with tempfile.TemporaryDirectory() as td:
        tmp_sb = Path(td) / "storyboard.json"
        # Strip BOTH the explicit subtitle and the per-shot captions: upstream
        # falls back to auto-generating a subtitle from `caption`
        # (assemble.py: `elif any(s.get("caption")...)`), which would re-enter the
        # same broken burn. We do that step ourselves, correctly, below.
        no_sub = dict(sb)
        no_sub.pop("subtitle", None)
        no_sub["shots"] = [
            {k: v for k, v in shot.items() if k != "caption"}
            for shot in no_sub.get("shots", [])
        ]
        env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        generated_subtitle = None
        if not sub_rel and has_captions:
            generated_subtitle = Path(td) / "shot-captions.srt"
            try:
                durations = _caption_srt(sb["shots"], sb.get("narration"), generated_subtitle, env=env)
            except (OSError, TypeError, ValueError, OverflowError) as exc:
                return {"status": "BLOCKED", "reason": f"caption timing invalid: {exc}"}
            for shot, duration in zip(no_sub["shots"], durations):
                shot["duration"] = duration
        tmp_sb.write_text(json.dumps(no_sub, ensure_ascii=False), encoding="utf-8")
        try:
            proc = hidden_run(
                [python_executable(), str(upstream_assemble), "assemble",
                 "--storyboard", str(tmp_sb), "-o", str(upstream_out)],
                cwd=str(ROOT), env=env, timeout=1800,
            )
        except TimeoutExpired:
            return {"status": "BLOCKED", "stage": "upstream_assemble",
                    "reason": "upstream composition timed out"}
        except OSError:
            return {"status": "BLOCKED", "stage": "upstream_assemble",
                    "reason": "upstream composer could not be started"}
        if proc.returncode != 0 or not upstream_out.exists():
            return {"status": "BLOCKED", "stage": "upstream_assemble",
                    "reason": (proc.stderr or proc.stdout or "")[-800:]}

        final_dir = project / "final"
        final_dir.mkdir(parents=True, exist_ok=True)
        out_mp4 = final_dir / f"{out_name}.mp4"

        if not sub_rel and not has_captions:
            shutil.copyfile(upstream_out, out_mp4)
            return {"status": "OK", "video": str(out_mp4), "subtitles_burned": False,
                    "upstream": str(upstream_assemble)}

        # --- our one extra pass: burn subtitles (upstream's step that breaks on Windows)
        if sub_rel:
            raw = Path(sub_rel)
            candidates = [raw] if raw.is_absolute() else [project / raw, ROOT / raw]
            sub_path = next((c for c in candidates if c.is_file()), None)
            if sub_path is None:
                return {"status": "BLOCKED", "reason": f"subtitle not found: {sub_rel}"}
        else:
            sub_path = generated_subtitle

        ass_path = Path(td) / "sub.ass"
        try:
            if sub_path.suffix.lower() == ".ass":
                # Upstream accepts authored ASS directly. Keep its styles and
                # still use a relative filename for Windows FFmpeg escaping.
                shutil.copyfile(sub_path, ass_path)
            else:
                _srt_to_ass(sub_path, ass_path, w, h, DEFAULT_SUB_FONT,
                            max(1, int(min(w, h) * 0.05)), int(h * 0.07), strict=True)
        except (OSError, UnicodeError, ValueError, OverflowError) as exc:
            return {"status": "BLOCKED", "stage": "subtitle_conversion",
                    "reason": f"subtitle conversion failed: {str(exc)[:300]}"}

        try:
            burn = hidden_run(
                ["ffmpeg", "-y", "-i", str(upstream_out),
                 "-vf", "subtitles=filename='sub.ass'", "-c:a", "copy", str(out_mp4)],
                cwd=td, timeout=900, env=env,
            )
        except TimeoutExpired:
            return {"status": "BLOCKED", "stage": "subtitle_burn", "reason": "subtitle burn timed out"}
        except OSError:
            return {"status": "BLOCKED", "stage": "subtitle_burn", "reason": "ffmpeg could not be started"}
        if burn.returncode != 0 or not out_mp4.exists():
            return {"status": "BLOCKED", "stage": "subtitle_burn",
                    "reason": (burn.stderr or "")[-800:]}

    return {
        "status": "OK",
        "video": str(out_mp4),
        "subtitles_burned": True,
        "upstream": str(upstream_assemble),
        "upstream_intermediate": str(upstream_out),
    }


def _engine_block() -> dict:
    """Identity of the engine that will render, read from the pin registry.

    Attached to every result so a caller writing a receipt does not have to ask
    a second component which engine ran — the answer travels with the output.
    """
    try:
        from contentops.easel import pins

        engine = pins.active()
        return {"engine_id": engine.engine_id, "tag": engine.tag,
                "commit": engine.commit, "tree_sha256": engine.tree_sha256,
                "layout": engine.layout}
    except Exception:  # noqa: BLE001 - never block a render over a receipt field
        return {}


def run(project: Path, out_name: str = "easel") -> dict:
    """Render through the single pinned Easel runtime and attach its identity."""
    result = _run_impl(project, out_name=out_name)
    block = _engine_block()
    if block and isinstance(result, dict):
        result["easel"] = block
    return result


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser()
    p.add_argument("project", help="project dir, e.g. projects/easel-review")
    p.add_argument("--out-name", default="easel", help="final/<name>.mp4")
    args = p.parse_args()
    proj = Path(args.project)
    if not proj.is_absolute():
        proj = ROOT / proj
    res = run(proj, out_name=args.out_name)
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res.get("status") == "OK" else 4


if __name__ == "__main__":
    sys.exit(main())
