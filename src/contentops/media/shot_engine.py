"""Engine-neutral shot spec and renderer adapters (Issue #550).

A shot spec is the one input every registered shot-spec engine accepts:

    shot_id, start_ms, duration_ms, width, height, fps, text, data, assets,
    caption_events, palette, safe_area, visual_goal, evidence_refs

Nothing in the spec names an engine, a template, a font file or a host path.
Two adapters ship in Round 1: ``pillow-ffmpeg`` (inline frames + ffmpeg) and
``hyperframes`` (HTML composition + CLI). Both return the same receipt shape
(``contentops.engine-receipt/v1``) so two engines can be compared with one
measurement path. No adapter sets ``production_ready`` or ``publish_authorized``.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from .engine_registry import RECEIPT_SCHEMA, EngineError

SHOT_SPEC_SCHEMA = "contentops.shot-spec/v1"

DEFAULT_PALETTE = {
    "bg": "#0F1117", "surface": "#161B26", "ink": "#F1F5F9",
    "sub": "#94A3B8", "accent": "#38BDF8", "accent2": "#1E293B",
}
DEFAULT_SAFE_AREA = {"top_pct": 6, "bottom_pct": 14, "left_pct": 8, "right_pct": 8}
_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
_HOST_PATH = re.compile(r"^(?:[A-Za-z]:[\\/]|\\\\|/(?!/))")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _int(value: Any, name: str, *, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise EngineError("SHOT_SPEC_INVALID", f"{name} must be a number")
    number = int(value)
    if number < minimum:
        raise EngineError("SHOT_SPEC_INVALID", f"{name} must be >= {minimum}")
    return number


def validate_shot_spec(payload: Mapping[str, Any]) -> Dict[str, Any]:
    """Return a normalized shot spec or raise ``SHOT_SPEC_INVALID``."""
    if not isinstance(payload, Mapping):
        raise EngineError("SHOT_SPEC_INVALID", "shot spec must be an object")
    spec = dict(payload)
    if spec.get("schema") not in (None, SHOT_SPEC_SCHEMA):
        raise EngineError("SHOT_SPEC_INVALID", f"unsupported schema {spec.get('schema')!r}")
    shot_id = spec.get("shot_id")
    if not isinstance(shot_id, str) or not shot_id.strip():
        raise EngineError("SHOT_SPEC_INVALID", "shot_id is required")
    duration_ms = _int(spec.get("duration_ms"), "duration_ms", minimum=200)
    start_ms = _int(spec.get("start_ms", 0), "start_ms")
    width = _int(spec.get("width", 1080), "width", minimum=64)
    height = _int(spec.get("height", 1920), "height", minimum=64)
    fps = _int(spec.get("fps", 30), "fps", minimum=1)
    if spec.get("duration_ms") is None:
        raise EngineError("SHOT_SPEC_INVALID", "duration_ms is required")

    text = spec.get("text")
    if isinstance(text, str):
        text = {"headline": text}
    if not isinstance(text, dict) or not str(text.get("headline") or "").strip():
        raise EngineError("SHOT_SPEC_INVALID", "text.headline is required")

    palette = dict(DEFAULT_PALETTE)
    for key, value in (spec.get("palette") or {}).items():
        if key not in palette or not isinstance(value, str) or not _HEX.match(value):
            raise EngineError("SHOT_SPEC_INVALID", f"palette.{key} must be #RRGGBB")
        palette[key] = value.upper()

    safe_area = dict(DEFAULT_SAFE_AREA)
    for key, value in (spec.get("safe_area") or {}).items():
        if key not in safe_area or isinstance(value, bool) or not isinstance(value, (int, float)):
            raise EngineError("SHOT_SPEC_INVALID", f"safe_area.{key} must be a number")
        if not 0 <= float(value) < 100:
            raise EngineError("SHOT_SPEC_INVALID", f"safe_area.{key} must be a percentage")
        safe_area[key] = float(value)

    events = spec.get("caption_events") or []
    if not isinstance(events, list):
        raise EngineError("SHOT_SPEC_INVALID", "caption_events must be a list")
    normalized_events: List[Dict[str, Any]] = []
    for index, event in enumerate(events):
        if not isinstance(event, Mapping):
            raise EngineError("SHOT_SPEC_INVALID", f"caption_events[{index}] must be an object")
        begin = _int(event.get("start_ms"), f"caption_events[{index}].start_ms")
        end = _int(event.get("end_ms"), f"caption_events[{index}].end_ms")
        if end <= begin or end > duration_ms:
            raise EngineError("SHOT_SPEC_INVALID",
                              f"caption_events[{index}] must lie inside the shot")
        if not str(event.get("text") or "").strip():
            raise EngineError("SHOT_SPEC_INVALID", f"caption_events[{index}].text is empty")
        normalized_events.append({"start_ms": begin, "end_ms": end,
                                  "text": str(event["text"])})

    assets = spec.get("assets") or []
    if not isinstance(assets, list):
        raise EngineError("SHOT_SPEC_INVALID", "assets must be a list")
    for asset in assets:
        if not isinstance(asset, Mapping) or not str(asset.get("id") or "").strip():
            raise EngineError("SHOT_SPEC_INVALID", "each asset needs an id")
        path = str(asset.get("path") or "")
        if _HOST_PATH.match(path):
            raise EngineError("SHOT_SPEC_INVALID",
                              "assets.path must be project-relative, not a host path")

    data = spec.get("data") or {}
    if not isinstance(data, dict):
        raise EngineError("SHOT_SPEC_INVALID", "data must be an object")
    evidence_refs = spec.get("evidence_refs") or []
    if not isinstance(evidence_refs, list):
        raise EngineError("SHOT_SPEC_INVALID", "evidence_refs must be a list")

    return {
        "schema": SHOT_SPEC_SCHEMA,
        "shot_id": shot_id.strip(),
        "start_ms": start_ms,
        "duration_ms": duration_ms,
        "width": width,
        "height": height,
        "fps": fps,
        "text": {"kicker": str(text.get("kicker") or ""),
                 "headline": str(text["headline"]),
                 "subtext": str(text.get("subtext") or "")},
        "data": data,
        "assets": [dict(asset) for asset in assets],
        "caption_events": normalized_events,
        "palette": palette,
        "safe_area": safe_area,
        "visual_goal": str(spec.get("visual_goal") or ""),
        "evidence_refs": [str(item) for item in evidence_refs],
    }


def load_shot_spec(path: Path | str) -> Dict[str, Any]:
    path = Path(path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise EngineError("SHOT_SPEC_INVALID", f"cannot read shot spec: {exc}") from None
    return validate_shot_spec(payload)


def inputs_sha256(engine: str, spec: Mapping[str, Any]) -> str:
    payload = {"engine": engine, "shot_spec": spec}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def logical_command(argv: Sequence[str]) -> List[str]:
    """Replace host paths in a recorded command with a logical placeholder."""
    cleaned: List[str] = []
    for arg in argv:
        text = str(arg)
        if _HOST_PATH.match(text):
            cleaned.append("<HOST_PATH>/" + Path(text).name)
        else:
            cleaned.append(text)
    return cleaned


def build_receipt(*, engine: str, engine_version: Optional[str], contract: str,
                  spec: Mapping[str, Any], output_file: str, output_sha256: str,
                  frames: int, duration_ms: int, width: int, height: int, fps: int,
                  command: Sequence[str], elapsed_s: float,
                  warnings: Optional[Sequence[str]] = None,
                  extra: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    receipt: Dict[str, Any] = {
        "schema": RECEIPT_SCHEMA,
        "engine": engine,
        "engine_version": engine_version,
        "contract": contract,
        "shot_id": spec["shot_id"],
        "inputs_sha256": inputs_sha256(engine, spec),
        "output": {
            "file": output_file,
            "sha256": output_sha256,
            "frames": int(frames),
            "duration_ms": int(duration_ms),
            "width": int(width),
            "height": int(height),
            "fps": int(fps),
        },
        "command": logical_command(command),
        "timing": {"elapsed_s": round(float(elapsed_s), 3)},
        "warnings": list(warnings or ()),
        "human_review": "NOT_RUN",
        "production_ready": False,
        "publish_authorized": False,
        "execution_authorized": False,
    }
    if extra:
        receipt.update(dict(extra))
    return receipt


def _wrap(text: str, chars_per_line: int) -> List[str]:
    text = str(text or "").strip()
    if not text:
        return []
    lines: List[str] = []
    for paragraph in text.splitlines():
        while len(paragraph) > chars_per_line:
            lines.append(paragraph[:chars_per_line])
            paragraph = paragraph[chars_per_line:]
        if paragraph:
            lines.append(paragraph)
    return lines


def _active_caption(spec: Mapping[str, Any], t_ms: float) -> str:
    for event in spec["caption_events"]:
        if event["start_ms"] <= t_ms < event["end_ms"]:
            return event["text"]
    return ""


def _bar_values(data: Mapping[str, Any]) -> List[Dict[str, Any]]:
    bars = data.get("bars") or []
    result = []
    for index, bar in enumerate(bars):
        if not isinstance(bar, Mapping):
            continue
        try:
            value = float(bar.get("value") or 0)
        except (TypeError, ValueError):
            value = 0.0
        result.append({"label": str(bar.get("label") or ""), "value": value,
                       "tone": str(bar.get("tone") or ("accent" if index % 2 == 0 else "accent2"))})
    return result


def pillow_static_layout(spec: Mapping[str, Any]) -> Dict[str, Any]:
    """Layout constants shared by the Pillow adapter and its tests."""
    width, height = spec["width"], spec["height"]
    safe = spec["safe_area"]
    margin_x = int(width * safe["left_pct"] / 100)
    top = int(height * safe["top_pct"] / 100)
    bottom = int(height * (100 - safe["bottom_pct"]) / 100)
    headline_px = 86 if width >= 720 else 56
    caption_px = 52 if width >= 720 else 34
    caption_top = bottom - int(caption_px * 3.1)
    return {"width": width, "height": height, "margin_x": margin_x, "top": top,
            "bottom": bottom, "headline_px": headline_px, "caption_px": caption_px,
            "caption_top": caption_top}


def pillow_font_path() -> Optional[str]:
    import os
    env = os.environ.get("CONTENTOPS_FONT_FILE")
    if env and Path(env).is_file():
        return env
    for candidate in (Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / name
                      for name in ("NotoSansSC-VF.ttf", "msyh.ttc", "simhei.ttf", "arial.ttf")):
        if candidate.is_file():
            return str(candidate)
    return None


def _pillow_font(size: int):
    from PIL import ImageFont
    path = pillow_font_path()
    try:
        return ImageFont.truetype(path, size) if path else ImageFont.load_default()
    except OSError:
        return ImageFont.load_default()


def pillow_base_image(spec: Mapping[str, Any]):
    """The static half of the shot: background, title block and evidence panel.

    Built once per render; captions, bars and the progress rail are drawn on a
    copy per frame so nothing from an earlier frame can be baked into it.
    """
    from PIL import Image, ImageDraw

    layout = pillow_static_layout(spec)
    width, height = layout["width"], layout["height"]
    palette = spec["palette"]
    base = Image.new("RGB", (width, height), palette["bg"])
    draw = ImageDraw.Draw(base)
    margin = layout["margin_x"]
    top = layout["top"]
    inner = width - 2 * margin
    kicker = spec["text"].get("kicker") or ""
    if kicker:
        draw.text((margin, top), kicker, font=_pillow_font(38), fill=palette["accent"])
    headline_px = layout["headline_px"]
    chars = max(6, inner // headline_px)
    headline_lines = _wrap(spec["text"]["headline"], chars)[:2]
    y = top + 60
    for line in headline_lines:
        draw.text((margin, y), line, font=_pillow_font(headline_px), fill=palette["ink"])
        y += int(headline_px * 1.22)
    subtext = spec["text"].get("subtext") or ""
    y += 8
    if subtext:
        draw.text((margin, y), subtext[:34], font=_pillow_font(40), fill=palette["sub"])
        y += 72
    # Surface panel with up to three evidence rows from data.rows
    panel_top = y + 30
    rows = spec["data"].get("rows") or []
    panel_h = 150 + 92 * max(0, min(3, len(rows)))
    draw.rounded_rectangle((margin, panel_top, width - margin, panel_top + panel_h),
                           radius=28, fill=palette["surface"], outline=palette["accent2"], width=3)
    draw.text((margin + 44, panel_top + 34), str(spec["data"].get("panel_title") or "证据"),
              font=_pillow_font(40), fill=palette["accent"])
    for index, row in enumerate(rows[:3]):
        key, value = (list(row) + ["", ""])[:2] if isinstance(row, (list, tuple)) else ("", str(row))
        row_y = panel_top + 118 + index * 92
        draw.text((margin + 44, row_y), str(key)[:14], font=_pillow_font(44), fill=palette["sub"])
        draw.text((margin + 44 + int(inner * 0.46), row_y), str(value)[:22],
                  font=_pillow_font(52), fill=palette["ink"])
    # Caption band
    cap_top = layout["caption_top"]
    draw.rounded_rectangle((margin - 16, cap_top, width - margin + 16, layout["bottom"]),
                           radius=20, fill=palette["surface"])
    return base


def render_pillow_frame(spec: Mapping[str, Any], t_ms: float, base=None):
    """Draw one 1080x1920 frame of the shot spec as a Pillow image.

    Frames are deterministic from the spec and the time offset; a moving
    progress rail and the active caption keep the picture alive between beats.
    """
    from PIL import ImageDraw

    layout = pillow_static_layout(spec)
    width = layout["width"]
    palette = spec["palette"]
    if base is None:
        base = pillow_base_image(spec)
    image = base.copy()
    draw = ImageDraw.Draw(image)
    def font(size: int):
        return _pillow_font(size)
    palette = spec["palette"]
    margin = layout["margin_x"]
    inner = width - 2 * margin
    # Progress rail across the shot
    rail_y = layout["top"] - 30
    draw.rectangle((margin, rail_y, width - margin, rail_y + 8), fill=palette["accent2"])
    progress = max(0.0, min(1.0, t_ms / spec["duration_ms"]))
    draw.rectangle((margin, rail_y, margin + int(inner * progress), rail_y + 8),
                   fill=palette["accent"])
    # Walking caret marks the current observation point
    caret_x = margin + int(inner * progress)
    draw.rectangle((caret_x - 5, rail_y - 12, caret_x + 5, rail_y + 20), fill=palette["accent"])
    # Bars that grow from zero across the first 60% of the shot
    bars = _bar_values(spec["data"])
    if bars:
        grow = min(1.0, max(0.02, t_ms / (spec["duration_ms"] * 0.6)))
        bar_right = width - margin
        bar_y = layout["caption_top"] - 78
        bar_h = 30
        span = max(1.0, max(b["value"] for b in bars))
        for index, bar in enumerate(bars):
            row_y = bar_y - index * 52
            bar_len = int(inner * 0.52 * (bar["value"] / span) * grow)
            color = palette["accent"] if bar["tone"] == "accent" else palette["accent2"]
            draw.rectangle((margin, row_y, margin + max(6, bar_len), row_y + bar_h), fill=color)
            draw.text((margin + max(6, bar_len) + 16, row_y + (bar_h - 46) // 2), bar["label"][:14],
                      font=font(38), fill=palette["sub"])
    caption = _active_caption(spec, t_ms)
    if caption:
        lines = _wrap(caption, 20)[:2]
        line_h = int(layout["caption_px"] * 1.38)
        start_y = layout["caption_top"] + int((layout["bottom"] - layout["caption_top"]
                                                - len(lines) * line_h) / 2)
        for index, line in enumerate(lines):
            text_w = draw.textlength(line, font=font(layout["caption_px"]))
            draw.text(((width - text_w) / 2, start_y + index * line_h), line,
                      font=font(layout["caption_px"]), fill=palette["ink"])
    return image


def build_hyperframes_html(spec: Mapping[str, Any], *, gsap_src: str = "gsap.min.js",
                           font_family: str = "NotoLocal") -> str:
    """Generate a deterministic HyperFrames composition for one shot spec.

    The timeline stays paused (HyperFrames drives it per frame). The document
    keeps the same data-* contract the previous round used successfully.
    """
    width, height = spec["width"], spec["height"]
    duration_s = spec["duration_ms"] / 1000.0
    palette = spec["palette"]
    safe = spec["safe_area"]
    margin_x = int(width * safe["left_pct"] / 100)
    top = int(height * safe["top_pct"] / 100)
    bottom = int(height * (100 - safe["bottom_pct"]) / 100)
    headline_px = 82 if width >= 720 else 54
    cap_px = 50 if width >= 720 else 34
    cap_top = bottom - int(cap_px * 3.0)
    title = (spec["text"]["headline"] or "")[:18].replace("<", "&lt;")
    kicker = (spec["text"].get("kicker") or "").replace("<", "&lt;")
    subtext = (spec["text"].get("subtext") or "")[:34].replace("<", "&lt;")
    rows = spec["data"].get("rows") or []
    rows_html = "".join(
        f'<div class="row" id="row-{i}"><span>{str(r[0])[:14]}</span><b>{str(r[1])[:22]}</b></div>'
        for i, r in enumerate(rows[:3]) if isinstance(r, (list, tuple)) and len(r) >= 2)
    bars = _bar_values(spec["data"])
    max_value = max([b["value"] for b in bars] + [1.0])
    bars_html = "".join(
        f'<div class="bar" id="bar-{i}" style="top:{i*46}px;width:0px;background:'
        f'{palette["accent"] if b["tone"] == "accent" else palette["accent2"]}"></div>'
        for i, b in enumerate(bars))
    captions_html = "".join(
        f'<span id="cap-{i}">{ev["text"].replace("<", "&lt;")}</span>'
        for i, ev in enumerate(spec["caption_events"]))
    timeline: List[str] = []
    begin = 0.0
    for i, ev in enumerate(spec["caption_events"]):
        timeline.append(f'tl.set("#cap-{i}", {{opacity:1}}, {ev["start_ms"] / 1000:.3f});')
        timeline.append(f'tl.set("#cap-{i}", {{opacity:0}}, {ev["end_ms"] / 1000:.3f});')
    for i, bar in enumerate(bars):
        grow_at = 0.25 + i * 0.25
        target = f"#bar-{i}"
        px = max(8, int((width - 2 * margin_x) * 0.52 * (bar["value"] / max_value)))
        timeline.append(f'tl.fromTo("{target}", {{width:0}}, {{width:{px}, duration:0.4, '
                        f'ease:"power2.out"}}, {grow_at:.3f});')
    for i in range(len(rows[:3])):
        timeline.append(f'tl.fromTo("#row-{i}", {{opacity:0, x:-18}}, '
                        f'{{opacity:1, x:0, duration:0.28}}, {0.5 + i * 0.7:.3f});')
    timeline.append(f'tl.fromTo(".caret", {{x:0}}, {{x:{width - 2 * margin_x - 12}, '
                    f'duration:{max(0.2, duration_s - 0.1):.3f}, ease:"none"}}, 0.05);')
    timeline.append(f'tl.set({{}}, {{}}, {duration_s:.3f});')
    timeline_js = "\n".join(timeline)
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<meta charset="utf-8">
<style>
@font-face {{font-family: {font_family}; src:url(font.ttf); font-weight:100 900}}
* {{box-sizing:border-box}}
body {{margin:0; font:44px {font_family},sans-serif; color:{palette["ink"]}; background:{palette["bg"]}}}
#shot {{width:{width}px;height:{height}px;position:relative;padding:{top}px {margin_x}px 0 {margin_x}px;overflow:hidden;background:{palette["bg"]}}}
#kicker {{color:{palette["accent"]};font-size:38px;font-weight:650}}
#headline {{font-size:{headline_px}px;line-height:1.18;font-weight:760;margin-top:18px}}
#subtext {{color:{palette["sub"]};font-size:40px;margin-top:14px}}
#panel {{position:absolute;left:{margin_x}px;right:{margin_x}px;top:{top + 330}px;padding:28px 36px;border:2px solid {palette["accent2"]};border-radius:26px;background:{palette["surface"]}}}
#panel h2 {{margin:0 0 12px 0;color:{palette["accent"]};font-size:38px;font-weight:650}}
.row {{display:grid;grid-template-columns:46% 1fr;align-items:center;font-size:44px;line-height:84px}}
.row span {{color:{palette["sub"]}}}
.row b {{color:{palette["ink"]};font-weight:700}}
#bars {{position:absolute;left:{margin_x}px;right:{margin_x}px;top:{cap_top - 170}px;height:150px}}
.bar {{position:absolute;left:0;height:30px;border-radius:0 8px 8px 0}}
#rail {{position:absolute;left:{margin_x}px;right:{margin_x}px;top:{top - 34}px;height:8px;background:{palette["accent2"]}}}
.caret {{position:absolute;left:0;top:-10px;width:10px;height:28px;background:{palette["accent"]}}}
#caption {{position:absolute;left:{margin_x - 12}px;right:{margin_x - 12}px;top:{cap_top}px;bottom:{height - bottom}px;
  background:{palette["surface"]};border-radius:20px;font-size:{cap_px}px;font-weight:730}}
#caption span {{position:absolute;left:20px;right:20px;top:28px;text-align:center;opacity:0;line-height:1.25}}
</style>
<main id="shot" data-composition-id="shot" data-start="0" data-duration="{duration_s:.3f}" data-width="{width}" data-height="{height}">
  <div id="rail"><div class="caret"></div></div>
  <header id="kicker">{kicker}</header>
  <h1 id="headline">{title}</h1>
  <div id="subtext">{subtext}</div>
  <section id="panel"><h2>{str(spec["data"].get("panel_title") or "证据")[:24]}</h2>{rows_html}</section>
  <section id="bars">{bars_html}</section>
  <section id="caption">{captions_html}</section>
</main>
<script src="{gsap_src}"></script>
<script>
const tl = gsap.timeline({{paused: true}});
window.__timelines = {{shot: tl}};
tl.set("#row-0, #row-1, #row-2", {{opacity:0}}, 0);
{timeline_js}
</script>
</html>
"""
