"""Engine-neutral shot spec and renderer adapters (Issue #550).

A shot spec is the one input every registered shot-spec engine accepts:

    shot_id, start_ms, duration_ms, width, height, fps, text, data, assets,
    caption_events, palette, safe_area, visual_goal, evidence_refs

Nothing in the spec names an engine, a template, a font file or a host path.
Adapters ship for ``pillow-ffmpeg`` (inline frames + ffmpeg), ``hyperframes``
(HTML composition + CLI) and ``remotion`` (React composition + CLI). All three
return the same receipt shape (``contentops.engine-receipt/v1``) so engines can
be compared with one measurement path. No adapter sets ``production_ready`` or
``publish_authorized``.

Issue #550 Round 2 adds three optional, engine-neutral sections that every
adapter honours identically:

* ``typography`` - explicit pixel font sizes (no per-adapter font table).
* ``stage`` - timed objects (queue chips) with keyframes, a tick ruler, an
  arrival marker, a progress rail and text events: the state model a card
  film never had.
* ``media`` - source-video windows placed on the canvas: either a playing
  window (rate 1, from ``source_start_ms``) or a frozen frame (rate 0).

``safe_area`` applies all four sides independently; ``data.measurement`` binds
an evidence reading to the exact crop, sample scale and frame indices, and
``validate_evidence()`` refuses a spec whose displayed numbers do not match the
measurement record.

Caption word-level style (T5): a ``caption_events[i].text`` may wrap words in
``<hl>...</hl>`` markup, and/or the event may list explicit ``highlights``
character ranges. ``validate_shot_spec`` stores the plain text plus ``spans``
(``start``, ``end``, ``color``); the Pillow, HyperFrames and Remotion adapters
draw each span in its colour (``highlight_color`` or ``palette.accent`` by
default). Unclosed/nested/empty markup and overlapping ranges are refused.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .engine_registry import RECEIPT_SCHEMA, EngineError

SHOT_SPEC_SCHEMA = "contentops.shot-spec/v1"

DEFAULT_PALETTE = {
    "bg": "#0F1117", "surface": "#161B26", "ink": "#F1F5F9",
    "sub": "#94A3B8", "accent": "#38BDF8", "accent2": "#1E293B",
}
DEFAULT_SAFE_AREA = {"top_pct": 6, "bottom_pct": 14, "left_pct": 8, "right_pct": 8}
DEFAULT_TYPOGRAPHY = {
    "kicker_px": 38, "headline_px": 82, "subtext_px": 40, "panel_title_px": 38,
    "row_px": 42, "bar_label_px": 34, "caption_px": 50, "chip_px": 46,
    "stage_label_px": 30, "badge_px": 30,
}
TONE_KEYS = ("accent", "accent2", "ink", "sub")
SAFE_ZONE_PROFILE_REL = Path("config") / "platforms" / "video-safe-zone.json"
SAFE_ZONE_PROFILE_SCHEMA = "contentops.video-safe-zone/v1"
_SAFE_ZONE_PROFILE_CACHE: Optional[Dict[str, Any]] = None


def safe_zone_profile(root: Optional[Path] = None) -> Dict[str, Any]:
    """The configured vertical platform-overlay safe-zone floor (T8).

    Read from ``config/platforms/video-safe-zone.json`` relative to the repo
    root; never hard-coded here. A missing or unreadable profile leaves the
    floor empty (validation falls back to the DNA values only).
    """
    global _SAFE_ZONE_PROFILE_CACHE
    if root is None and _SAFE_ZONE_PROFILE_CACHE is not None:
        return _SAFE_ZONE_PROFILE_CACHE
    base = Path(root) if root is not None else Path(__file__).resolve().parents[3]
    path = base / SAFE_ZONE_PROFILE_REL
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        payload = {}
    if not isinstance(payload, dict) or payload.get("schema") != SAFE_ZONE_PROFILE_SCHEMA:
        payload = {}
    vertical = payload.get("vertical") if isinstance(payload.get("vertical"), dict) else {}
    profile = {
        "schema": SAFE_ZONE_PROFILE_SCHEMA,
        "present": bool(payload),
        "source": SAFE_ZONE_PROFILE_REL.as_posix(),
        "verification_status": payload.get("verification_status"),
        "min_bottom_pct": vertical.get("min_bottom_pct"),
        "min_top_pct": vertical.get("min_top_pct"),
        "min_side_pct": vertical.get("min_side_pct"),
        "max_bottom_pct": vertical.get("max_bottom_pct"),
    }
    if root is None:
        _SAFE_ZONE_PROFILE_CACHE = profile
    return profile
_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
_HOST_PATH = re.compile(r"^(?:[A-Za-z]:[\\/]|\\\\|/(?!/))")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _int(value: Any, name: str, *, minimum: int = 0, maximum: Optional[int] = None) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise EngineError("SHOT_SPEC_INVALID", f"{name} must be a number")
    number = int(value)
    if number < minimum:
        raise EngineError("SHOT_SPEC_INVALID", f"{name} must be >= {minimum}")
    if maximum is not None and number > maximum:
        raise EngineError("SHOT_SPEC_INVALID", f"{name} must be <= {maximum}")
    return number


def _float(value: Any, name: str, *, lo: Optional[float] = None,
           hi: Optional[float] = None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise EngineError("SHOT_SPEC_INVALID", f"{name} must be a number")
    number = float(value)
    if not math.isfinite(number):
        raise EngineError("SHOT_SPEC_INVALID", f"{name} must be finite")
    if lo is not None and number < lo:
        raise EngineError("SHOT_SPEC_INVALID", f"{name} must be >= {lo}")
    if hi is not None and number > hi:
        raise EngineError("SHOT_SPEC_INVALID", f"{name} must be <= {hi}")
    return number


def _rect_pct(value: Any, name: str) -> List[float]:
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        raise EngineError("SHOT_SPEC_INVALID", f"{name} must be [x, y, w, h] percentages")
    rect = [_float(item, f"{name}[{index}]", lo=0, hi=100) for index, item in enumerate(value)]
    if rect[0] + rect[2] > 100.001 or rect[1] + rect[3] > 100.001:
        raise EngineError("SHOT_SPEC_INVALID", f"{name} must stay inside the canvas")
    return rect


def _normalize_stage(stage: Any, duration_ms: int) -> Dict[str, Any]:
    if not isinstance(stage, Mapping):
        raise EngineError("SHOT_SPEC_INVALID", "stage must be an object")
    rect = _rect_pct(stage.get("rect_pct"), "stage.rect_pct") if stage.get("rect_pct") is not None else None
    lanes_in = stage.get("lanes") or []
    if not isinstance(lanes_in, list):
        raise EngineError("SHOT_SPEC_INVALID", "stage.lanes must be a list")
    lanes: List[Dict[str, Any]] = []
    for index, lane in enumerate(lanes_in):
        if isinstance(lane, str):
            lanes.append({"label": lane, "y": round(0.25 if index == 0 else 0.75, 3)})
            continue
        if not isinstance(lane, Mapping):
            raise EngineError("SHOT_SPEC_INVALID", f"stage.lanes[{index}] is not an object")
        lanes.append({"label": str(lane.get("label") or ""),
                      "y": _float(lane.get("y", 0.25 if index == 0 else 0.75),
                                  f"stage.lanes[{index}].y", lo=0, hi=1)})
    ticks = None
    if stage.get("ticks") is not None:
        raw = stage["ticks"]
        if not isinstance(raw, Mapping):
            raise EngineError("SHOT_SPEC_INVALID", "stage.ticks must be an object")
        begin = _int(raw.get("from_ms"), "stage.ticks.from_ms")
        end = _int(raw.get("to_ms"), "stage.ticks.to_ms")
        step = _int(raw.get("step_ms"), "stage.ticks.step_ms", minimum=1)
        if end <= begin:
            raise EngineError("SHOT_SPEC_INVALID", "stage.ticks.to_ms must exceed from_ms")
        ticks = {"from_ms": begin, "to_ms": end, "step_ms": step}
    arrival = stage.get("arrival_ms")
    if arrival is not None:
        arrival = _int(arrival, "stage.arrival_ms", maximum=duration_ms)
    progress = []
    for index, row in enumerate(stage.get("progress") or []):
        if not isinstance(row, Mapping):
            raise EngineError("SHOT_SPEC_INVALID", f"stage.progress[{index}] must be an object")
        progress.append({"t_ms": _int(row.get("t_ms"), f"stage.progress[{index}].t_ms", maximum=duration_ms),
                         "value": _float(row.get("value"), f"stage.progress[{index}].value", lo=0, hi=1)})
    progress.sort(key=lambda item: item["t_ms"])
    objects: List[Dict[str, Any]] = []
    seen: set = set()
    for index, obj in enumerate(stage.get("objects") or []):
        if not isinstance(obj, Mapping):
            raise EngineError("SHOT_SPEC_INVALID", f"stage.objects[{index}] must be an object")
        oid = str(obj.get("id") or "").strip()
        if not oid or oid in seen:
            raise EngineError("SHOT_SPEC_INVALID", f"stage.objects[{index}].id must be unique")
        seen.add(oid)
        tone = str(obj.get("tone") or "accent")
        if tone not in TONE_KEYS:
            raise EngineError("SHOT_SPEC_INVALID", f"stage.objects[{index}].tone must be one of {TONE_KEYS}")
        keys = []
        for kindex, key in enumerate(obj.get("keys") or []):
            if not isinstance(key, Mapping):
                raise EngineError("SHOT_SPEC_INVALID", f"stage.objects[{index}].keys[{kindex}] must be an object")
            keys.append({
                "t_ms": _int(key.get("t_ms"), f"stage.objects[{index}].keys[{kindex}].t_ms", maximum=duration_ms),
                "x": _float(key.get("x"), f"stage.objects[{index}].keys[{kindex}].x", lo=-0.5, hi=1.5),
                "y": _float(key.get("y"), f"stage.objects[{index}].keys[{kindex}].y", lo=-0.5, hi=1.5),
                "opacity": _float(key.get("opacity", 1), f"stage.objects[{index}].keys[{kindex}].opacity", lo=0, hi=1),
            })
        if not keys:
            raise EngineError("SHOT_SPEC_INVALID", f"stage.objects[{index}] needs at least one key")
        keys.sort(key=lambda item: item["t_ms"])
        objects.append({
            "id": oid,
            "label": str(obj.get("label") or oid),
            "tone": tone,
            "w": _float(obj.get("w", 0.16), f"stage.objects[{index}].w", lo=0.01, hi=1),
            "h": _float(obj.get("h", 0.19), f"stage.objects[{index}].h", lo=0.01, hi=1),
            "keys": keys,
        })
    text_events = []
    for index, row in enumerate(stage.get("text_events") or []):
        if not isinstance(row, Mapping) or not str(row.get("text") or "").strip():
            raise EngineError("SHOT_SPEC_INVALID", f"stage.text_events[{index}] needs text")
        text_events.append({"t_ms": _int(row.get("t_ms"), f"stage.text_events[{index}].t_ms", maximum=duration_ms),
                            "text": str(row["text"])})
    text_events.sort(key=lambda item: item["t_ms"])
    return {"rect_pct": rect, "lanes": lanes, "ticks": ticks, "arrival_ms": arrival,
            "progress": progress, "objects": objects, "text_events": text_events}


def _normalize_media(media: Any, duration_ms: int, asset_ids: Sequence[str],
                     fps: int = 30) -> List[Dict[str, Any]]:
    """Normalize media windows with explicit source frame numbers.

    A frozen segment (``rate: 0``) names ``source_frame``; a playing window
    names ``source_start_frame`` (or ``source_start_ms`` converted at
    ``source_fps``). The frame number is the authoritative decode index:
    every adapter decodes exactly that frame instead of rounding a millisecond
    seek, which is what made frame 125 read as 126 in Round 2.
    """
    if not isinstance(media, list):
        raise EngineError("SHOT_SPEC_INVALID", "media must be a list")
    segments: List[Dict[str, Any]] = []
    seen: set = set()
    for index, item in enumerate(media):
        if not isinstance(item, Mapping):
            raise EngineError("SHOT_SPEC_INVALID", f"media[{index}] must be an object")
        mid = str(item.get("id") or "").strip()
        if not mid or mid in seen:
            raise EngineError("SHOT_SPEC_INVALID", f"media[{index}].id must be unique")
        seen.add(mid)
        asset = str(item.get("asset") or "").strip()
        if asset not in asset_ids:
            raise EngineError("SHOT_SPEC_INVALID", f"media[{index}].asset {asset!r} is not in assets")
        begin = _int(item.get("from_ms"), f"media[{index}].from_ms", maximum=duration_ms)
        end = _int(item.get("to_ms"), f"media[{index}].to_ms", maximum=duration_ms)
        if end <= begin:
            raise EngineError("SHOT_SPEC_INVALID", f"media[{index}] must end after it starts")
        from_frame = int(round(begin * fps / 1000.0))
        to_frame = int(round(end * fps / 1000.0))
        if to_frame <= from_frame:
            raise EngineError("SHOT_SPEC_INVALID",
                              f"media[{index}] must span at least one output frame")
        rate = _float(item.get("rate", 1.0), f"media[{index}].rate", lo=0, hi=1)
        if rate not in (0.0, 1.0):
            raise EngineError("SHOT_SPEC_INVALID",
                              f"media[{index}].rate must be 0 (frozen frame) or 1 (play)")
        crop = item.get("crop_xywh")
        if not isinstance(crop, (list, tuple)) or len(crop) != 4:
            raise EngineError("SHOT_SPEC_INVALID", f"media[{index}].crop_xywh must be [x, y, w, h]")
        crop = [_int(value, f"media[{index}].crop_xywh[{pos}]") for pos, value in enumerate(crop)]
        if crop[2] < 1 or crop[3] < 1:
            raise EngineError("SHOT_SPEC_INVALID", f"media[{index}].crop_xywh needs a positive size")
        source_fps = _float(item.get("source_fps", fps), f"media[{index}].source_fps",
                            lo=0.001, hi=240.0)
        source_start_ms = item.get("source_start_ms")
        source_frame = item.get("source_frame")
        source_start_frame = item.get("source_start_frame")
        if source_frame is not None:
            source_frame = _int(source_frame, f"media[{index}].source_frame")
        if source_start_frame is not None:
            source_start_frame = _int(source_start_frame, f"media[{index}].source_start_frame")
        if source_start_ms is not None:
            source_start_ms = _int(source_start_ms, f"media[{index}].source_start_ms")
        if rate == 0.0:
            if source_frame is None:
                if source_start_ms is None:
                    raise EngineError("SHOT_SPEC_INVALID",
                                      f"media[{index}] frozen frame needs source_frame or source_start_ms")
                source_frame = int(round(source_start_ms * source_fps / 1000.0))
            pts_ms = int(round(source_frame * 1000.0 / source_fps))
            if source_start_ms is None:
                source_start_ms = pts_ms
        else:
            if source_start_frame is None:
                source_start_frame = int(round((source_start_ms or 0) * source_fps / 1000.0))
            if source_start_ms is None:
                source_start_ms = int(round(source_start_frame * 1000.0 / source_fps))
            pts_ms = int(round(source_start_frame * 1000.0 / source_fps))
            source_frame = None
        segments.append({
            "id": mid, "asset": asset, "from_ms": begin, "to_ms": end,
            "from_frame": from_frame, "to_frame": to_frame,
            "source_fps": source_fps,
            "source_start_ms": source_start_ms,
            "source_frame": source_frame,
            "source_start_frame": source_start_frame,
            "pts_ms": pts_ms,
            "rate": rate,
            "crop_xywh": crop,
            "rect_pct": _rect_pct(item.get("rect_pct"), f"media[{index}].rect_pct"),
            "badge": str(item.get("badge") or ""),
            "border": bool(item.get("border", False)),
        })
    segments.sort(key=lambda seg: (seg["from_ms"], seg["to_ms"]))
    return segments


def validate_shot_spec(payload: Mapping[str, Any], *,
                       enforce_safe_zone_floor: bool = True) -> Dict[str, Any]:
    """Return a normalized shot spec or raise ``SHOT_SPEC_INVALID``.

    ``enforce_safe_zone_floor=False`` is for the DNA style *checker*, which
    compares each field against the DNA and names mismatches instead of raising.
    """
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
    # T8: a DNA-styled spec must clear the configured platform-overlay floor
    # (bottom >= 25% of the vertical canvas by default). Legacy/hand-written
    # specs without a DNA provenance block keep the historical check; an
    # explicit account-styled spec cannot silently shrink below the floor.
    if (enforce_safe_zone_floor and isinstance(spec.get("dna"), Mapping)
            and spec["dna"].get("schema") == DNA_STYLE_SCHEMA):
        floor = safe_zone_profile()
        if floor.get("present") and int(height) > int(width):
            problems: List[str] = []
            if floor.get("min_bottom_pct") is not None and safe_area["bottom_pct"] + 1e-9 < float(floor["min_bottom_pct"]):
                problems.append(f"bottom_pct {safe_area['bottom_pct']} < floor {floor['min_bottom_pct']}")
            if floor.get("min_top_pct") is not None and safe_area["top_pct"] + 1e-9 < float(floor["min_top_pct"]):
                problems.append(f"top_pct {safe_area['top_pct']} < floor {floor['min_top_pct']}")
            if floor.get("min_side_pct") is not None and (
                    safe_area["left_pct"] + 1e-9 < float(floor["min_side_pct"])
                    or safe_area["right_pct"] + 1e-9 < float(floor["min_side_pct"])):
                problems.append(f"left/right {safe_area['left_pct']}/{safe_area['right_pct']} < floor {floor['min_side_pct']}")
            if problems:
                raise EngineError("SHOT_SPEC_SAFE_ZONE_FLOOR",
                                  "DNA-styled spec is inside the platform overlay safe zone: "
                                  + "; ".join(problems)
                                  + f" (source: {floor.get('source')})")

    typography = dict(DEFAULT_TYPOGRAPHY)
    for key, value in (spec.get("typography") or {}).items():
        if key not in typography:
            raise EngineError("SHOT_SPEC_INVALID", f"typography.{key} is not a known size")
        typography[key] = _int(value, f"typography.{key}", minimum=8, maximum=400)

    layout = {}
    for key, value in (spec.get("layout") or {}).items():
        if key in ("header_pct", "panel_pct", "bars_pct"):
            if key == "header_pct":
                if not isinstance(value, (list, tuple)) or len(value) != 3:
                    raise EngineError("SHOT_SPEC_INVALID", "layout.header_pct must be [x, y, w]")
                layout[key] = [_float(item, f"layout.{key}[{i}]", lo=0, hi=100) for i, item in enumerate(value)]
            else:
                layout[key] = _rect_pct(value, f"layout.{key}")
        elif key in ("caption_top_pct", "rail_y_pct"):
            layout[key] = _float(value, f"layout.{key}", lo=0, hi=100)
        else:
            raise EngineError("SHOT_SPEC_INVALID", f"layout.{key} is not a known layout key")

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
        raw_text = str(event.get("text") or "")
        plain_text, markup_ranges = _parse_caption_markup(raw_text)
        if not plain_text.strip():
            raise EngineError("SHOT_SPEC_INVALID", f"caption_events[{index}].text is empty")
        color = event.get("highlight_color")
        if color is None:
            color = palette.get("accent", DEFAULT_PALETTE["accent"])
        elif not isinstance(color, str) or not _HEX.match(color):
            raise EngineError("SHOT_SPEC_INVALID",
                              f"caption_events[{index}].highlight_color must be #RRGGBB")
        color = str(color).upper()
        spans: List[Dict[str, Any]] = [
            {"start": start, "end": stop, "color": color} for start, stop in markup_ranges]
        explicit = event.get("highlights") or []
        if not isinstance(explicit, list):
            raise EngineError("SHOT_SPEC_INVALID",
                              f"caption_events[{index}].highlights must be a list")
        for h_index, item in enumerate(explicit):
            name = f"caption_events[{index}].highlights[{h_index}]"
            if not isinstance(item, Mapping):
                raise EngineError("SHOT_SPEC_INVALID", f"{name} must be an object")
            start = _int(item.get("start"), f"{name}.start")
            stop = _int(item.get("end"), f"{name}.end")
            if stop <= start or stop > len(plain_text):
                raise EngineError("SHOT_SPEC_INVALID",
                                  f"{name} must lie inside the caption text")
            h_color = item.get("color", color)
            if not isinstance(h_color, str) or not _HEX.match(h_color):
                raise EngineError("SHOT_SPEC_INVALID", f"{name}.color must be #RRGGBB")
            spans.append({"start": start, "end": stop, "color": h_color.upper()})
        spans.sort(key=lambda span: (span["start"], span["end"]))
        for left, right in zip(spans, spans[1:]):
            if right["start"] < left["end"]:
                raise EngineError("SHOT_SPEC_INVALID",
                                  f"caption_events[{index}] highlight spans must not overlap")
        entry: Dict[str, Any] = {"start_ms": begin, "end_ms": end, "text": plain_text}
        if spans:
            entry["spans"] = spans
        normalized_events.append(entry)

    assets = spec.get("assets") or []
    if not isinstance(assets, list):
        raise EngineError("SHOT_SPEC_INVALID", "assets must be a list")
    normalized_assets: List[Dict[str, Any]] = []
    for asset in assets:
        if not isinstance(asset, Mapping) or not str(asset.get("id") or "").strip():
            raise EngineError("SHOT_SPEC_INVALID", "each asset needs an id")
        path = str(asset.get("path") or "")
        if _HOST_PATH.match(path):
            raise EngineError("SHOT_SPEC_INVALID",
                              "assets.path must be project-relative, not a host path")
        digest = str(asset.get("sha256") or "")
        if digest and not _SHA256.match(digest):
            raise EngineError("SHOT_SPEC_INVALID", f"assets[{asset['id']}].sha256 must be hex")
        normalized_assets.append({"id": str(asset["id"]), "path": path,
                                  **({"sha256": digest} if digest else {}),
                                  **({"kind": str(asset["kind"])} if asset.get("kind") else {}),
                                  **({"label": str(asset["label"])} if asset.get("label") else {}),
                                  **({"short": str(asset["short"])} if asset.get("short") else {})})

    data = spec.get("data") or {}
    if not isinstance(data, dict):
        raise EngineError("SHOT_SPEC_INVALID", "data must be an object")
    evidence_refs = spec.get("evidence_refs") or []
    if not isinstance(evidence_refs, list):
        raise EngineError("SHOT_SPEC_INVALID", "evidence_refs must be a list")

    stage = _normalize_stage(spec["stage"], duration_ms) if spec.get("stage") is not None else None
    media = _normalize_media(spec.get("media") or [], duration_ms,
                             [item["id"] for item in normalized_assets], fps) if spec.get("media") is not None else []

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
        "assets": normalized_assets,
        "media": media,
        "stage": stage,
        "typography": typography,
        "layout": layout,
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


# ------------------------------------------------------- account DNA style ---

DNA_ACCOUNT_SCHEMA = "contentops.account-dna/v2"
DNA_STYLE_SCHEMA = "contentops.dna-style/v1"


def _dna_visual(dna: Mapping[str, Any]) -> Dict[str, Any]:
    if not isinstance(dna, Mapping):
        raise EngineError("ACCOUNT_DNA_INVALID", "account DNA must be an object")
    if dna.get("schema") != DNA_ACCOUNT_SCHEMA:
        raise EngineError("ACCOUNT_DNA_INVALID",
                          "expected an account DNA with schema " + DNA_ACCOUNT_SCHEMA)
    visual = dna.get("visual")
    if not isinstance(visual, Mapping):
        raise EngineError("ACCOUNT_DNA_INVALID", "account DNA has no visual section")
    return dict(visual)


def style_from_account_dna(dna: Mapping[str, Any], height: int = 1920) -> Dict[str, Any]:
    """Derive the shot-spec style block the account DNA owns.

    The DNA is the single source for three style fields:

    * ``palette`` - ``visual.motion.motion_profile.palette`` (bg, surface, ink,
      sub, accent). ``accent2`` is the DNA ``ink`` token: a shot spec draws
      panel outlines and secondary bars with accent2 on ``surface``, and the
      DNA accent2 is a background tint that disappears there. No colour is
      invented; the token comes from the same DNA file.
    * ``safe_area`` - ``visual.caption_style.safe_zone``: ``margin_v_px``
      becomes ``bottom_pct`` for this canvas height, ``side_margin_ratio``
      becomes both ``left_pct`` and ``right_pct``, and ``top_margin_px``
      (when present) becomes ``top_pct``. The profile floor lives in
      ``config/platforms/video-safe-zone.json`` (T8).
    * ``typography.caption_px`` - ``visual.caption_style.size_px``.

    Everything else in a spec (the rest of the type scale, header/panel
    rectangles, the caption band top ``layout.caption_top_pct``) is a layout
    decision per shot and is not exported. When the DNA carries no
    ``top_margin_px``, ``top_pct`` stays a spec layout choice.
    """
    visual = _dna_visual(dna)
    if isinstance(height, bool) or not isinstance(height, (int, float)) or height <= 0:
        raise EngineError("ACCOUNT_DNA_INVALID", "height must be a positive number")
    motion = visual.get("motion") if isinstance(visual.get("motion"), Mapping) else {}
    profile = motion.get("motion_profile") if isinstance(motion.get("motion_profile"), Mapping) else {}
    palette = profile.get("palette")
    if not isinstance(palette, Mapping):
        raise EngineError("ACCOUNT_DNA_INVALID",
                          "account DNA has no visual.motion.motion_profile.palette")
    caption = visual.get("caption_style")
    if not isinstance(caption, Mapping):
        raise EngineError("ACCOUNT_DNA_INVALID", "account DNA has no visual.caption_style")
    safe_zone = caption.get("safe_zone")
    if not isinstance(safe_zone, Mapping):
        raise EngineError("ACCOUNT_DNA_INVALID",
                          "account DNA has no visual.caption_style.safe_zone")
    resolved: Dict[str, str] = {}
    for key in ("bg", "surface", "ink", "sub", "accent"):
        value = str(palette.get(key) or "").upper()
        if not _HEX.match(value):
            raise EngineError("ACCOUNT_DNA_INVALID",
                              f"motion_profile.palette.{key} must be #RRGGBB")
        resolved[key] = value
    resolved["accent2"] = resolved["ink"]
    try:
        margin_v = float(safe_zone.get("margin_v_px"))
        side = float(safe_zone.get("side_margin_ratio"))
        size_px = int(caption.get("size_px"))
        top_margin = (float(safe_zone.get("top_margin_px"))
                      if safe_zone.get("top_margin_px") is not None else None)
    except (TypeError, ValueError):
        raise EngineError("ACCOUNT_DNA_INVALID",
                          "caption_style.size_px and safe_zone values must be numeric") from None
    if not 0 <= margin_v < height or not 0 <= side < 0.5 or not 8 <= size_px <= 400:
        raise EngineError("ACCOUNT_DNA_INVALID",
                          "caption_style.size_px or safe_zone is out of range")
    if top_margin is not None and not 0 <= top_margin < height:
        raise EngineError("ACCOUNT_DNA_INVALID", "caption_style.safe_zone.top_margin_px is out of range")
    bottom_pct = round(margin_v / float(height) * 100.0, 4)
    side_pct = round(side * 100.0, 4)
    safe_area = {"bottom_pct": bottom_pct, "left_pct": side_pct, "right_pct": side_pct}
    provenance_safe = {
        "safe_area.bottom_pct": "visual.caption_style.safe_zone.margin_v_px / height",
        "safe_area.left_pct": "visual.caption_style.safe_zone.side_margin_ratio",
        "safe_area.right_pct": "visual.caption_style.safe_zone.side_margin_ratio",
    }
    if top_margin is not None:
        safe_area["top_pct"] = round(top_margin / float(height) * 100.0, 4)
        provenance_safe["safe_area.top_pct"] = "visual.caption_style.safe_zone.top_margin_px / height"
    consistency: Dict[str, str] = {}
    primary = str(caption.get("primary") or "").upper()
    highlight = str(caption.get("highlight") or "").upper()
    if primary and primary != resolved["ink"]:
        consistency["caption_style.primary"] = (
            f"{primary} differs from motion_profile.palette.ink {resolved['ink']}")
    if highlight and highlight != resolved["accent"]:
        consistency["caption_style.highlight"] = (
            f"{highlight} differs from motion_profile.palette.accent {resolved['accent']}")
    accent2 = str(palette.get("accent2") or "").upper()
    if accent2 and accent2 != resolved["accent2"]:
        consistency["motion_profile.palette.accent2"] = (
            f"{accent2} is a background tint; the spec accent2 slot uses the DNA ink token")
    provenance = {
        "palette.bg": "visual.motion.motion_profile.palette.bg",
        "palette.surface": "visual.motion.motion_profile.palette.surface",
        "palette.ink": "visual.motion.motion_profile.palette.ink",
        "palette.sub": "visual.motion.motion_profile.palette.sub",
        "palette.accent": "visual.motion.motion_profile.palette.accent",
        "palette.accent2": "visual.motion.motion_profile.palette.ink (surface-legible token)",
        **provenance_safe,
        "typography.caption_px": "visual.caption_style.size_px",
    }
    return {
        "palette": resolved,
        "safe_area": safe_area,
        "typography": {"caption_px": size_px},
        "provenance": provenance,
        "consistency": consistency,
    }


def apply_account_dna(spec: Mapping[str, Any], dna: Mapping[str, Any], *,
                      account: Optional[str] = None) -> Dict[str, Any]:
    """Write the DNA-owned palette, safe area and caption size into a raw spec.

    Works on the raw payload (before validation), so a builder can keep a spec
    template free of hand-copied DNA numbers and export them at build time.
    Missing ``typography`` / ``safe_area`` blocks are created; existing keys
    the DNA does not own (``safe_area.top_pct``, the rest of ``typography``,
    ``layout``) are preserved. A ``dna`` provenance block records the source.
    """
    if not isinstance(spec, Mapping):
        raise EngineError("SHOT_SPEC_INVALID", "shot spec must be an object")
    height = spec.get("height", 1920)
    if isinstance(height, bool) or not isinstance(height, (int, float)) or height <= 0:
        height = 1920
    style = style_from_account_dna(dna, height=height)
    result = copy.deepcopy(dict(spec))
    result["palette"] = dict(style["palette"])
    safe = dict(result.get("safe_area") or {})
    safe.update(style["safe_area"])
    result["safe_area"] = safe
    typography = dict(result.get("typography") or {})
    typography.update(style["typography"])
    result["typography"] = typography
    provenance = {"schema": DNA_STYLE_SCHEMA, "account": account or dna.get("slug"),
                  "provenance": style["provenance"]}
    if style["consistency"]:
        provenance["consistency"] = style["consistency"]
    result["dna"] = provenance
    return result


def check_account_dna_style(spec: Mapping[str, Any], dna: Mapping[str, Any]) -> Dict[str, Any]:
    """Report every DNA-owned style field where a shot spec disagrees with the DNA."""
    normalized = validate_shot_spec(spec, enforce_safe_zone_floor=False)
    style = style_from_account_dna(dna, height=normalized["height"])
    mismatches: List[Dict[str, Any]] = []
    for key, expected in style["palette"].items():
        actual = normalized["palette"].get(key)
        if str(actual).upper() != expected:
            mismatches.append({"field": f"palette.{key}", "expected": expected,
                               "actual": actual, "source": style["provenance"][f"palette.{key}"]})
    for key, expected in style["safe_area"].items():
        actual = normalized["safe_area"].get(key)
        if actual is None or abs(float(actual) - expected) > 0.01:
            mismatches.append({"field": f"safe_area.{key}", "expected": expected,
                               "actual": actual, "source": style["provenance"][f"safe_area.{key}"]})
    expected_caption = style["typography"]["caption_px"]
    actual_caption = normalized["typography"].get("caption_px")
    if actual_caption != expected_caption:
        mismatches.append({"field": "typography.caption_px", "expected": expected_caption,
                           "actual": actual_caption,
                           "source": style["provenance"]["typography.caption_px"]})
    return {"ok": not mismatches, "mismatches": mismatches,
            "expected": {"palette": style["palette"], "safe_area": style["safe_area"],
                         "typography": style["typography"]},
            "consistency": style["consistency"]}


# --------------------------------------------------------------- evidence ---

def resolve_project_ref(ref: str, repo_root: Path) -> Path:
    """Resolve a ``project://...`` reference inside the repository root."""
    text = str(ref or "").strip()
    if not text.startswith("project://"):
        raise EngineError("EVIDENCE_REF_INVALID",
                          f"evidence reference must be project://, got {text!r}")
    relative = text.removeprefix("project://").replace("\\", "/")
    if not relative or ".." in Path(relative).parts:
        raise EngineError("EVIDENCE_REF_INVALID", f"evidence reference escapes the repository: {text!r}")
    return (Path(repo_root) / relative).resolve()


def validate_evidence(spec: Mapping[str, Any], repo_root: Path) -> Dict[str, Any]:
    """Fail closed when a declared evidence file is missing or disagrees.

    Returns ``{"refs", "assets", "measurement", "display", "media"}``.
    ``display`` holds the table rows and media badges regenerated from the
    verified measurement record; the spec's declared rows and badges must
    equal them or the render never starts. ``media`` lists every frozen
    segment with its authoritative source frame, PTS and reading so the
    render receipt can bind what was actually decoded.
    """
    root = Path(repo_root).resolve()
    refs: Dict[str, str] = {}
    for ref in spec.get("evidence_refs") or []:
        path = resolve_project_ref(ref, root)
        if not path.is_file():
            raise EngineError("EVIDENCE_MISSING", f"{ref} does not resolve to a file")
        refs[ref] = _sha256_file(path)
    assets = []
    for asset in spec.get("assets") or []:
        if not asset.get("path"):
            continue
        path = (root / str(asset["path"]).replace("\\", "/")).resolve()
        if not path.is_file():
            raise EngineError("EVIDENCE_MISSING", f"asset {asset['id']} path is missing: {asset['path']}")
        digest = _sha256_file(path)
        if asset.get("sha256") and asset["sha256"] != digest:
            raise EngineError("EVIDENCE_MISMATCH",
                              f"asset {asset['id']} sha256 differs from the file on disk")
        assets.append({"id": asset["id"], "path": str(asset["path"]).replace("\\", "/"),
                       "sha256": digest, "label": asset.get("label") or asset["id"],
                       "short": asset.get("short") or asset["id"]})
    by_asset = {row["id"]: row for row in assets}
    measurement = None
    display: Dict[str, Any] = {"rows": [], "badges": {}}
    media_binding: List[Dict[str, Any]] = []
    declared = (spec.get("data") or {}).get("measurement")
    if declared is not None:
        if not isinstance(declared, Mapping) or not str(declared.get("ref") or "").startswith("project://"):
            raise EngineError("EVIDENCE_MISMATCH", "data.measurement.ref must be a project:// reference")
        path = resolve_project_ref(str(declared["ref"]), root)
        if not path.is_file():
            raise EngineError("EVIDENCE_MISSING", f"{declared['ref']} does not resolve to a file")
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise EngineError("EVIDENCE_MISMATCH", f"measurement record is unreadable: {exc}") from None
        record_crop = list(record.get("crop_xywh") or [])
        record_sample = list(record.get("sample_wh") or [])
        if list(declared.get("crop_xywh") or []) != record_crop:
            raise EngineError("EVIDENCE_MISMATCH", "declared crop_xywh differs from the measurement record")
        if list(declared.get("sample_wh") or []) != record_sample:
            raise EngineError("EVIDENCE_MISMATCH", "declared sample_wh differs from the measurement record")
        by_frame = {int(row.get("frame")): row for row in (record.get("boundaries") or [])
                    if isinstance(row, Mapping) and row.get("frame") is not None}
        declared_frames = declared.get("boundaries") or []
        if not declared_frames:
            raise EngineError("EVIDENCE_MISMATCH", "data.measurement has no boundaries")
        for row in declared_frames:
            frame = int(row.get("frame"))
            actual = by_frame.get(frame)
            if actual is None:
                raise EngineError("EVIDENCE_MISMATCH", f"frame {frame} is not in the measurement record")
            for key in ("first", "second"):
                if abs(float(row.get(key)) - float(actual.get(key))) > 5e-4:
                    raise EngineError(
                        "EVIDENCE_MISMATCH",
                        f"frame {frame} {key}: spec {row.get(key)} != record {actual.get(key)}")

        record_first = record.get("first_sha256")
        record_second = record.get("second_sha256")
        first_id = declared.get("first_asset")
        second_id = declared.get("second_asset")
        if record_first or record_second:
            if first_id is None:
                first_id = next((row["id"] for row in assets if row["sha256"] == record_first), None)
            if second_id is None:
                second_id = next((row["id"] for row in assets if row["sha256"] == record_second), None)
            if first_id not in by_asset or by_asset[first_id]["sha256"] != record_first:
                raise EngineError("EVIDENCE_MISMATCH",
                                  "first comparison asset is not bound to the record's first_sha256")
            if second_id not in by_asset or by_asset[second_id]["sha256"] != record_second:
                raise EngineError("EVIDENCE_MISMATCH",
                                  "second comparison asset is not bound to the record's second_sha256")
        if declared.get("source_fps") is not None:
            source_fps = float(declared["source_fps"])
            if source_fps <= 0:
                raise EngineError("EVIDENCE_MISMATCH", "data.measurement.source_fps must be positive")
        else:
            source_fps = float(spec.get("fps") or 30)
        order = [row["frame"] for row in declared_frames]
        rows: List[List[str]] = []
        for row in declared_frames:
            frame = int(row["frame"])
            actual = by_frame[frame]
            first_short = by_asset[first_id]["short"] if first_id in by_asset else "first"
            second_short = by_asset[second_id]["short"] if second_id in by_asset else "second"
            rows.append([
                f"{frame / source_fps:05.2f}s · 帧 {frame}",
                f"{first_short} {float(actual['first']):.2f} · {second_short} {float(actual['second']):.2f}",
            ])
        declared_rows = [[str(cell) for cell in (list(row) + ["", ""])[:2]]
                         for row in ((spec.get("data") or {}).get("rows") or [])]
        if (first_id is not None and second_id is not None) or declared_rows:
            if declared_rows != rows:
                raise EngineError("EVIDENCE_MISMATCH",
                                  "display rows do not match the verified measurement record")
        display["rows"] = rows
        for seg in spec.get("media") or []:
            if seg.get("rate") != 0.0:
                continue
            asset_id = seg["asset"]
            if asset_id not in (first_id, second_id):
                raise EngineError("EVIDENCE_MISMATCH",
                                  f"frozen segment {seg['id']} uses an asset outside the measurement pair")
            frame = seg.get("source_frame")
            boundary = next((item for item in order
                             if frame in (item - 1, item)), None)
            if boundary is None:
                raise EngineError("EVIDENCE_MISMATCH",
                                  f"frozen segment {seg['id']} frame {frame} is not adjacent to a declared boundary")
            if list(seg.get("crop_xywh") or []) != record_crop:
                raise EngineError("EVIDENCE_MISMATCH",
                                  f"frozen segment {seg['id']} crop differs from the measurement record")
            stage = "切前" if frame == boundary - 1 else "切后"
            expected_badge = f"{by_asset[asset_id]['label']} · {stage} · 第 {frame} 帧"
            if str(seg.get("badge") or "") != expected_badge:
                raise EngineError("EVIDENCE_MISMATCH",
                                  f"frozen segment {seg['id']} badge {seg.get('badge')!r} "
                                  f"!= verified label {expected_badge!r}")
            display["badges"][seg["id"]] = expected_badge
            actual = by_frame[boundary]
            media_binding.append({
                "id": seg["id"], "asset": asset_id, "asset_sha256": by_asset[asset_id]["sha256"],
                "rate": 0.0,
                "source_frame": frame, "pts_ms": seg.get("pts_ms"),
                "crop_xywh": list(seg["crop_xywh"]), "badge": expected_badge,
                "boundary_frame": boundary,
                "reading": {"first": float(actual["first"]), "second": float(actual["second"])},
            })
        measurement = {"ref": str(declared["ref"]), "sha256": _sha256_file(path),
                       "frames": [int(row["frame"]) for row in declared_frames],
                       "first_asset": first_id, "second_asset": second_id,
                       "source_fps": source_fps,
                       "values": {str(row["frame"]): {"first": float(row["first"]),
                                                      "second": float(row["second"])}
                                  for row in declared_frames},
                       "source_sha256": {k: record.get(k) for k in ("first_sha256", "second_sha256")}}
    bound_ids = {row["id"] for row in media_binding}
    for seg in spec.get("media") or []:
        if seg["id"] in bound_ids:
            continue
        asset_row = by_asset.get(seg["asset"]) or {}
        row = {
            "id": seg["id"], "asset": seg["asset"],
            "asset_sha256": asset_row.get("sha256"),
            "rate": seg["rate"],
            "crop_xywh": list(seg["crop_xywh"]), "badge": seg.get("badge") or "",
            "pts_ms": seg.get("pts_ms"),
        }
        if seg["rate"] == 0:
            row["source_frame"] = seg.get("source_frame")
        else:
            row["source_start_frame"] = seg.get("source_start_frame")
        media_binding.append(row)
    return {"refs": refs, "assets": assets, "measurement": measurement,
            "display": display, "media": media_binding}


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


# ----------------------------------------------------------------- layout ---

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


_HL_OPEN = "<hl>"
_HL_CLOSE = "</hl>"


def _parse_caption_markup(raw: str) -> Tuple[str, List[Tuple[int, int]]]:
    """Strip ``<hl>`` markup and return ``(plain_text, [(start, end), ...])``."""
    plain: List[str] = []
    ranges: List[Tuple[int, int]] = []
    out_len = 0
    open_at: Optional[int] = None
    pos = 0
    while pos < len(raw):
        next_open = raw.find(_HL_OPEN, pos)
        next_close = raw.find(_HL_CLOSE, pos)
        marks = [value for value in (next_open, next_close) if value != -1]
        at = min(marks) if marks else -1
        if at == -1:
            chunk = raw[pos:]
            plain.append(chunk)
            out_len += len(chunk)
            break
        chunk = raw[pos:at]
        plain.append(chunk)
        out_len += len(chunk)
        if at == next_open:
            if open_at is not None:
                raise EngineError("SHOT_SPEC_INVALID",
                                  "caption_events text has nested <hl> markup")
            open_at = out_len
            pos = at + len(_HL_OPEN)
        else:
            if open_at is None:
                raise EngineError("SHOT_SPEC_INVALID",
                                  "caption_events text has a closing </hl> without <hl>")
            if out_len == open_at:
                raise EngineError("SHOT_SPEC_INVALID",
                                  "caption_events <hl> markup must wrap at least one character")
            ranges.append((open_at, out_len))
            open_at = None
            pos = at + len(_HL_CLOSE)
    if open_at is not None:
        raise EngineError("SHOT_SPEC_INVALID", "caption_events text has an unclosed <hl>")
    return "".join(plain), ranges


def _wrap_with_offsets(text: str, chars_per_line: int) -> List[Tuple[int, str]]:
    """Same wrapping as ``_wrap`` but keeps each line's start offset in ``text``."""
    raw = str(text or "")
    stripped = raw.strip()
    if not stripped:
        return []
    offset = raw.index(stripped)
    lines: List[Tuple[int, str]] = []
    for paragraph in stripped.splitlines(keepends=True):
        content = paragraph.rstrip("\r\n")
        pos = 0
        while len(content) - pos > chars_per_line:
            lines.append((offset + pos, content[pos:pos + chars_per_line]))
            pos += chars_per_line
        if pos < len(content):
            lines.append((offset + pos, content[pos:]))
        offset += len(paragraph)
    return lines


def _caption_line_runs(line: str, line_start: int,
                       spans: Sequence[Mapping[str, Any]]) -> List[Tuple[str, Optional[str]]]:
    """Split one wrapped caption line into ``(text, color | None)`` runs."""
    if not spans:
        return [(line, None)]
    line_end = line_start + len(line)
    runs: List[Tuple[str, Optional[str]]] = []
    cursor = 0
    for span in spans:
        begin = max(int(span["start"]), line_start)
        end = min(int(span["end"]), line_end)
        if end <= begin:
            continue
        if begin > line_start + cursor:
            runs.append((line[cursor:begin - line_start], None))
        runs.append((line[begin - line_start:end - line_start], str(span["color"])))
        cursor = end - line_start
    if cursor < len(line):
        runs.append((line[cursor:], None))
    return runs


def _active_caption_event(spec: Mapping[str, Any], t_ms: float) -> Optional[Dict[str, Any]]:
    for event in spec["caption_events"]:
        if event["start_ms"] <= t_ms < event["end_ms"]:
            return event
    return None


def _active_caption(spec: Mapping[str, Any], t_ms: float) -> str:
    event = _active_caption_event(spec, t_ms)
    return event["text"] if event else ""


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
                       "tone": str(bar.get("tone") or ("accent" if index % 2 == 0 else "accent2")),
                       "at_ms": int(bar.get("at_ms") or 0),
                       "format": str(bar.get("format") or (f"{value:.2f}" if value % 1 else f"{value:.0f}"))})
    return result


def resolve_layout(spec: Mapping[str, Any]) -> Dict[str, Any]:
    """Pixel geometry shared by every adapter so text does not drift by engine."""
    width, height = spec["width"], spec["height"]
    safe = spec["safe_area"]
    typo = spec["typography"]
    layout = spec.get("layout") or {}
    margin_left = int(round(width * safe["left_pct"] / 100))
    margin_right = int(round(width * safe["right_pct"] / 100))
    top = int(round(height * safe["top_pct"] / 100))
    bottom = int(round(height * (100 - safe["bottom_pct"]) / 100))
    inner_w = width - margin_left - margin_right
    if layout.get("header_pct"):
        hx, hy, hw = layout["header_pct"]
        header = {"x": int(round(width * hx / 100)), "y": int(round(height * hy / 100)),
                  "w": int(round(width * hw / 100))}
    else:
        header = {"x": margin_left, "y": top, "w": inner_w}
    headline_chars = max(4, int(header["w"] // max(1, typo["headline_px"] * 1.0)))
    headline_lines = _wrap(spec["text"]["headline"], headline_chars)[:2]
    y = header["y"]
    kicker_y = y
    if spec["text"].get("kicker"):
        y += int(round(typo["kicker_px"] * 1.6))
    headline_y = y + int(round(typo["headline_px"] * 0.15))
    headline_dy = int(round(typo["headline_px"] * 1.22))
    subtext_y = headline_y + headline_dy * max(1, len(headline_lines)) + int(round(typo["subtext_px"] * 0.2))
    header_bottom = subtext_y + (int(round(typo["subtext_px"] * 1.4)) if spec["text"].get("subtext") else 0)
    # The progress rail sits ``top - 30`` px by default (above the declared
    # safe-area top). A spec that wants it inside the safe area sets
    # ``layout.rail_y_pct`` explicitly (Round 15 safe-zone re-layout, #550).
    if layout.get("rail_y_pct") is not None:
        rail_y = int(round(height * layout["rail_y_pct"] / 100))
    else:
        rail_y = top - 30
    caption_px = typo["caption_px"]
    if layout.get("caption_top_pct") is not None:
        caption_top = int(round(height * layout["caption_top_pct"] / 100))
    else:
        caption_top = int(round(bottom - caption_px * 3.1))
    rows = (spec.get("data") or {}).get("rows") or []
    row_count = max(0, min(3, len(rows)))
    panel_h = 150 + 92 * row_count
    if layout.get("panel_pct"):
        px, py, pw, ph = layout["panel_pct"]
        panel = {"x": int(round(width * px / 100)), "y": int(round(height * py / 100)),
                 "w": int(round(width * pw / 100)), "h": int(round(height * ph / 100))}
    else:
        panel = {"x": margin_left, "y": header_bottom + 30, "w": inner_w, "h": panel_h}
    bars = _bar_values(spec.get("data") or {})
    if layout.get("bars_pct"):
        bx, by, bw, bh = layout["bars_pct"]
        bars_rect = {"x": int(round(width * bx / 100)), "y": int(round(height * by / 100)),
                     "w": int(round(width * bw / 100)), "h": int(round(height * bh / 100))}
    else:
        bars_rect = {"x": margin_left, "y": caption_top - 78 - 52 * max(0, len(bars) - 1),
                     "w": inner_w, "h": 30 + 52 * max(0, len(bars) - 1)}
    return {"width": width, "height": height, "margin_left": margin_left, "margin_right": margin_right,
            "top": top, "bottom": bottom, "inner_w": inner_w, "header": header, "rail_y": rail_y,
            "kicker_y": kicker_y, "headline_y": headline_y, "headline_dy": headline_dy,
            "headline_lines": headline_lines, "subtext_y": subtext_y,
            "caption_top": caption_top, "caption_px": caption_px,
            "caption_chars": max(4, int(inner_w // max(1, caption_px * 1.0))),
            "panel": panel, "bars": bars_rect, "bar_items": bars,
            "typography": typo}


def pillow_static_layout(spec: Mapping[str, Any]) -> Dict[str, Any]:
    """Backward-compatible flat view used by the Pillow adapter and tests."""
    geo = resolve_layout(spec)
    return {"width": geo["width"], "height": geo["height"], "margin_x": geo["margin_left"],
            "margin_right": geo["margin_right"], "top": geo["top"], "bottom": geo["bottom"],
            "inner_w": geo["inner_w"], "headline_px": geo["typography"]["headline_px"],
            "caption_px": geo["caption_px"], "caption_top": geo["caption_top"],
            "headline_lines": geo["headline_lines"], "geo": geo}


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


_FONT_CACHE: Dict[Tuple[str, int, int], Any] = {}


def _pillow_font(size: int, weight: int = 400):
    """One cached Pillow font at the same size and weight the HTML uses.

    Noto Sans SC is a variable font; without ``set_variation_by_axes`` Pillow
    drew every weight at the default instance, which is why the Pillow render
    looked thinner and moved less than the HTML/Remotion renders.
    """
    from PIL import ImageFont
    path = pillow_font_path() or ""
    key = (path, int(size), int(weight))
    cached = _FONT_CACHE.get(key)
    if cached is not None:
        return cached
    try:
        font = ImageFont.truetype(path, size) if path else ImageFont.load_default()
    except OSError:
        font = ImageFont.load_default()
    if path:
        try:
            axes = font.get_variation_axes()
            values = []
            for axis in axes:
                # Pillow 12 returns the axis name as bytes (b"Weight"); a plain
                # str() made every weight miss and drew the thin default 100.
                raw_name = axis.get("name") or ""
                if isinstance(raw_name, bytes):
                    raw_name = raw_name.decode("utf-8", "replace")
                name = str(raw_name).lower()
                if name in ("weight", "wght"):
                    values.append(max(int(axis.get("minimum", 100)),
                                      min(int(axis.get("maximum", 900)), int(weight))))
                else:
                    values.append(axis.get("default", axis.get("minimum", 0)))
            if values:
                font.set_variation_by_axes(values)
        except Exception:  # noqa: BLE001 - a static font has no variation axes
            pass
    _FONT_CACHE[key] = font
    return font


def _hex_rgb(value: str) -> Tuple[int, int, int]:
    value = str(value).lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def _mix(color: str, background: str, opacity: float) -> Tuple[int, int, int]:
    fg, bg = _hex_rgb(color), _hex_rgb(background)
    return tuple(int(round(bg[i] + (fg[i] - bg[i]) * opacity)) for i in range(3))  # type: ignore[return-value]


def _obj_state(obj: Mapping[str, Any], t_ms: float) -> Tuple[float, float, float]:
    keys = obj["keys"]
    if t_ms <= keys[0]["t_ms"]:
        first = keys[0]
        return first["x"], first["y"], first["opacity"] if t_ms == first["t_ms"] else (0.0 if first["opacity"] == 0 else first["opacity"])
    if t_ms >= keys[-1]["t_ms"]:
        last = keys[-1]
        return last["x"], last["y"], last["opacity"]
    for left, right in zip(keys, keys[1:]):
        if left["t_ms"] <= t_ms <= right["t_ms"]:
            span = max(1, right["t_ms"] - left["t_ms"])
            ratio = (t_ms - left["t_ms"]) / span
            return (left["x"] + (right["x"] - left["x"]) * ratio,
                    left["y"] + (right["y"] - left["y"]) * ratio,
                    left["opacity"] + (right["opacity"] - left["opacity"]) * ratio)
    last = keys[-1]
    return last["x"], last["y"], last["opacity"]


def _stage_text(stage: Mapping[str, Any], t_ms: float) -> str:
    text = ""
    for row in stage["text_events"]:
        if row["t_ms"] <= t_ms:
            text = row["text"]
    return text


def _progress_value(stage: Mapping[str, Any], t_ms: float) -> float:
    rows = stage["progress"]
    if not rows:
        return 0.0
    if t_ms <= rows[0]["t_ms"]:
        return rows[0]["value"]
    if t_ms >= rows[-1]["t_ms"]:
        return rows[-1]["value"]
    for left, right in zip(rows, rows[1:]):
        if left["t_ms"] <= t_ms <= right["t_ms"]:
            span = max(1, right["t_ms"] - left["t_ms"])
            return left["value"] + (right["value"] - left["value"]) * (t_ms - left["t_ms"]) / span
    return rows[-1]["value"]


def _stage_rect(geo: Mapping[str, Any], stage: Mapping[str, Any]) -> Dict[str, int]:
    rect = stage.get("rect_pct") or [geo["margin_left"] / geo["width"] * 100,
                                     geo["top"] / geo["height"] * 100,
                                     geo["inner_w"] / geo["width"] * 100, 20]
    return {"x": int(round(geo["width"] * rect[0] / 100)), "y": int(round(geo["height"] * rect[1] / 100)),
            "w": int(round(geo["width"] * rect[2] / 100)), "h": int(round(geo["height"] * rect[3] / 100))}


def _media_rect(geo: Mapping[str, Any], seg: Mapping[str, Any]) -> Dict[str, int]:
    rect = seg["rect_pct"]
    return {"x": int(round(geo["width"] * rect[0] / 100)), "y": int(round(geo["height"] * rect[1] / 100)),
            "w": int(round(geo["width"] * rect[2] / 100)), "h": int(round(geo["height"] * rect[3] / 100))}


# ----------------------------------------------------------- pillow frames ---

def pillow_base_image(spec: Mapping[str, Any]):
    """The static half of the shot: background, title block, panel, caption band."""
    from PIL import Image, ImageDraw

    geo = resolve_layout(spec)
    width, height = geo["width"], geo["height"]
    palette = spec["palette"]
    typo = geo["typography"]
    base = Image.new("RGB", (width, height), palette["bg"])
    draw = ImageDraw.Draw(base)
    header = geo["header"]
    kicker = spec["text"].get("kicker") or ""
    if kicker:
        draw.text((header["x"], geo["kicker_y"]), kicker,
                  font=_pillow_font(typo["kicker_px"], 650), fill=palette["accent"])
    for index, line in enumerate(geo["headline_lines"]):
        draw.text((header["x"], geo["headline_y"] + index * geo["headline_dy"]), line,
                  font=_pillow_font(typo["headline_px"], 760), fill=palette["ink"])
    if spec["text"].get("subtext"):
        draw.text((header["x"], geo["subtext_y"]), spec["text"]["subtext"][:34],
                  font=_pillow_font(typo["subtext_px"], 400), fill=palette["sub"])
    panel = geo["panel"]
    rows = spec["data"].get("rows") or []
    draw.rounded_rectangle((panel["x"], panel["y"], panel["x"] + panel["w"], panel["y"] + panel["h"]),
                           radius=28, fill=palette["surface"], outline=palette["accent2"], width=3)
    draw.text((panel["x"] + 44, panel["y"] + 34), str(spec["data"].get("panel_title") or "证据"),
              font=_pillow_font(typo["panel_title_px"], 400), fill=palette["accent"])
    for index, row in enumerate(rows[:3]):
        key, value = (list(row) + ["", ""])[:2] if isinstance(row, (list, tuple)) else ("", str(row))
        row_y = panel["y"] + 118 + index * 92
        draw.text((panel["x"] + 44, row_y), str(key)[:16], font=_pillow_font(typo["row_px"], 400),
                  fill=palette["sub"])
        draw.text((panel["x"] + 44 + int(panel["w"] * 0.46), row_y), str(value)[:24],
                  font=_pillow_font(typo["row_px"], 700), fill=palette["ink"])
    if spec["data"].get("trace"):
        trace_y = panel["y"] + panel["h"] + 16
        draw.text((panel["x"], trace_y), str(spec["data"]["trace"])[:64],
                  font=_pillow_font(typo["stage_label_px"], 400), fill=palette["sub"])
    for extra_key, extra_fill in (("verdict", palette["accent"]),):
        if spec["data"].get(extra_key):
            verdict_y = geo["caption_top"] - int(typo["row_px"] * 1.6)
            draw.text((geo["margin_left"], verdict_y), str(spec["data"][extra_key])[:30],
                      font=_pillow_font(int(typo["row_px"] * 1.15), 700), fill=extra_fill)
    cap_top = geo["caption_top"]
    draw.rounded_rectangle((geo["margin_left"] - 16, cap_top, width - geo["margin_right"] + 16, geo["bottom"]),
                           radius=20, fill=palette["surface"])
    return base


def render_pillow_frame(spec: Mapping[str, Any], t_ms: float, base=None, media=None):
    """Draw one frame of the shot spec as a Pillow image.

    ``media`` (optional) exposes ``active(t_ms)`` -> [(segment, PIL.Image)].
    Frames are deterministic from the spec and the time offset.
    """
    from PIL import ImageDraw

    geo = resolve_layout(spec)
    width, height = geo["width"], geo["height"]
    palette = spec["palette"]
    typo = geo["typography"]
    if base is None:
        base = pillow_base_image(spec)
    image = base.copy()
    draw = ImageDraw.Draw(image)

    def font(size: int, weight: int = 400):
        return _pillow_font(size, weight)

    # Stage block (state objects, ruler, arrival marker, progress rail, text)
    stage = spec.get("stage")
    if stage:
        srect = _stage_rect(geo, stage)
        sx, sy, sw, sh = srect["x"], srect["y"], srect["w"], srect["h"]
        draw.rounded_rectangle((sx, sy, sx + sw, sy + sh), radius=24, fill=palette["surface"],
                               outline=palette["accent2"], width=2)
        for lane in stage["lanes"]:
            lane_y = sy + int(sh * 0.5) + int((lane["y"] - 0.5) * sh) + int(typo["chip_px"] * 0.9)
            draw.text((sx + 14, lane_y - int(typo["stage_label_px"] * 1.5)), lane["label"],
                      font=font(typo["stage_label_px"]), fill=palette["sub"])
        ticks = stage.get("ticks")
        if ticks:
            ruler_y = sy + int(sh * 0.5)
            draw.rectangle((sx + 8, ruler_y - 2, sx + sw - 8, ruler_y + 2), fill=palette["accent2"])
            span = ticks["to_ms"] - ticks["from_ms"]
            for value in range(ticks["from_ms"], ticks["to_ms"] + 1, ticks["step_ms"]):
                x = sx + 8 + int((sw - 16) * (value - ticks["from_ms"]) / span)
                draw.rectangle((x - 1, ruler_y - 8, x + 1, ruler_y + 8), fill=palette["sub"])
                draw.text((x - 12, ruler_y + 12), f"{value // 1000}s",
                          font=font(int(typo["stage_label_px"] * 0.9)), fill=palette["sub"])
        if stage.get("arrival_ms") is not None and ticks:
            span = ticks["to_ms"] - ticks["from_ms"]
            ax = sx + 8 + int((sw - 16) * (stage["arrival_ms"] - ticks["from_ms"]) / span)
            draw.rectangle((ax - 2, sy + 8, ax + 2, sy + sh - 8), fill=palette["accent"])
        progress_rows = stage.get("progress") or []
        if progress_rows:
            value = _progress_value(stage, t_ms)
            rail_y = sy + int(sh * 0.5) + 34
            draw.rounded_rectangle((sx + 8, rail_y, sx + sw - 8, rail_y + 9), radius=4,
                                   fill=palette["accent2"])
            draw.rounded_rectangle((sx + 8, rail_y, sx + 8 + int((sw - 16) * value), rail_y + 9),
                                   radius=4, fill=palette["accent"])
        for obj in stage["objects"]:
            x_frac, y_frac, opacity = _obj_state(obj, t_ms)
            if opacity <= 0.02:
                continue
            cw, ch = int(sw * obj["w"]), int(sh * obj["h"])
            cx = sx + int(sw * x_frac) - cw // 2
            cy = sy + int(sh * y_frac) - ch // 2
            fill = _mix(palette.get(obj["tone"], palette["accent"]), palette["surface"], opacity)
            draw.rounded_rectangle((cx, cy, cx + cw, cy + ch), radius=17, fill=fill)
            label = obj["label"]
            text_w = draw.textlength(label, font=font(typo["chip_px"], 800))
            draw.text((cx + (cw - text_w) / 2, cy + (ch - typo["chip_px"]) / 2 - 2), label,
                      font=font(typo["chip_px"], 800), fill=_mix(palette["bg"], palette["surface"], opacity))
        stage_text = _stage_text(stage, t_ms)
        if stage_text:
            draw.text((sx + 12, sy + sh - int(typo["stage_label_px"] * 1.7)), stage_text[:40],
                      font=font(typo["stage_label_px"]), fill=palette["accent"])

    # Media windows
    if media is not None:
        for seg, frame_image in media.active(t_ms):
            rect = _media_rect(geo, seg)
            if frame_image is None:
                continue
            image.paste(frame_image, (rect["x"], rect["y"]))
            if seg.get("border"):
                draw.rectangle((rect["x"], rect["y"], rect["x"] + rect["w"] - 1,
                                rect["y"] + rect["h"] - 1), outline=palette["accent"], width=4)
            if seg.get("badge"):
                draw.text((rect["x"], max(0, rect["y"] - int(typo["badge_px"] * 1.5))),
                          seg["badge"][:36], font=font(typo["badge_px"], 400), fill=palette["accent"])

    # Progress rail across the whole shot
    rail_y = geo["rail_y"]
    draw.rectangle((geo["margin_left"], rail_y, width - geo["margin_right"], rail_y + 8),
                   fill=palette["accent2"])
    progress = max(0.0, min(1.0, t_ms / spec["duration_ms"]))
    draw.rectangle((geo["margin_left"], rail_y,
                    geo["margin_left"] + int(geo["inner_w"] * progress), rail_y + 8),
                   fill=palette["accent"])

    # Bars with explicit labels (a zero value keeps a visible stub and "0.00")
    bars = geo["bar_items"]
    if bars:
        bars_rect = geo["bars"]
        span = max(1.0, max(abs(b["value"]) for b in bars))
        for index, bar in enumerate(bars):
            row_y = bars_rect["y"] + index * 52
            elapsed = max(0.0, t_ms - bar["at_ms"])
            grow = min(1.0, max(0.0, elapsed / 1200.0))
            if t_ms < bar["at_ms"]:
                grow = 0.0
            length = int(bars_rect["w"] * 0.52 * (abs(bar["value"]) / span) * grow)
            color = palette["accent"] if bar["tone"] == "accent" else palette["accent2"]
            stub = max(8, length) if grow > 0.02 else 0
            if stub:
                draw.rectangle((bars_rect["x"], row_y, bars_rect["x"] + stub, row_y + 30), fill=color)
            label = f"{bar['label']} {bar['format']}"
            label_x = bars_rect["x"] + stub + 16
            if grow <= 0.02:
                label_x = bars_rect["x"] + 16
                if abs(bar["value"]) < 1e-9:
                    label = f"{bar['label']} 0.00"
            draw.text((label_x, row_y - 4), label[:22], font=font(typo["bar_label_px"], 400),
                      fill=palette["ink"] if grow > 0.02 else palette["sub"])

    event = _active_caption_event(spec, t_ms)
    if event:
        caption_spans = event.get("spans") or []
        lines = _wrap_with_offsets(event["text"], geo["caption_chars"])[:2]
        line_h = int(geo["caption_px"] * 1.38)
        start_y = geo["caption_top"] + int((geo["bottom"] - geo["caption_top"] - len(lines) * line_h) / 2)
        caption_font = font(geo["caption_px"], 730)
        for index, (line_start, line) in enumerate(lines):
            y = start_y + index * line_h
            if not caption_spans:
                text_w = draw.textlength(line, font=caption_font)
                draw.text(((width - text_w) / 2, y), line, font=caption_font, fill=palette["ink"])
                continue
            line_w = draw.textlength(line, font=caption_font)
            x0 = (width - line_w) / 2
            cursor = 0
            for run_text, run_color in _caption_line_runs(line, line_start, caption_spans):
                x = x0 + draw.textlength(line[:cursor], font=caption_font)
                draw.text((x, y), run_text, font=caption_font,
                          fill=run_color or palette["ink"])
                cursor += len(run_text)
    return image


# ----------------------------------------------------------- hyperframes -----

def _esc(text: Any) -> str:
    return (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def build_hyperframes_html(spec: Mapping[str, Any], *, gsap_src: str = "gsap.min.js",
                           font_family: str = "NotoLocal",
                           frames: Optional[Mapping[str, str]] = None,
                           media_files: Optional[Mapping[str, str]] = None) -> str:
    """Generate a deterministic HyperFrames composition for one shot spec.

    ``frames`` maps a frozen media segment id to a relative PNG path inside the
    composition; ``media_files`` maps an asset id to a relative video path.
    The timeline stays paused (HyperFrames drives it per frame).
    """
    frames = frames or {}
    media_files = media_files or {}
    geo = resolve_layout(spec)
    width, height = geo["width"], geo["height"]
    duration_s = spec["duration_ms"] / 1000.0
    palette = spec["palette"]
    typo = geo["typography"]
    header = geo["header"]

    css: List[str] = []
    body: List[str] = []
    timeline: List[str] = []

    # rail + caret
    body.append(f'<div id="rail" style="position:absolute;left:{geo["margin_left"]}px;top:{geo["rail_y"]}px;'
                f'width:{geo["inner_w"]}px;height:8px;background:{palette["accent2"]}">'
                f'<div id="caret" style="position:absolute;left:0;top:-10px;width:10px;height:28px;'
                f'background:{palette["accent"]}"></div></div>')
    timeline.append(f'tl.fromTo("#caret", {{x:0}}, {{x:{geo["inner_w"] - 10}, duration:{max(0.2, duration_s - 0.05):.3f}, ease:"none"}}, 0);')

    if spec["text"].get("kicker"):
        body.append(f'<div id="kicker" style="position:absolute;left:{header["x"]}px;top:{geo["kicker_y"]}px;'
                    f'font-size:{typo["kicker_px"]}px;font-weight:650;color:{palette["accent"]};white-space:nowrap">'
                    f'{_esc(spec["text"]["kicker"])}</div>')
    for index, line in enumerate(geo["headline_lines"]):
        body.append(f'<div id="hl-{index}" style="position:absolute;left:{header["x"]}px;'
                    f'top:{geo["headline_y"] + index * geo["headline_dy"]}px;font-size:{typo["headline_px"]}px;'
                    f'line-height:1.18;font-weight:760;white-space:nowrap;color:{palette["ink"]}">{_esc(line)}</div>')
    if spec["text"].get("subtext"):
        body.append(f'<div id="subtext" style="position:absolute;left:{header["x"]}px;top:{geo["subtext_y"]}px;'
                    f'font-size:{typo["subtext_px"]}px;color:{palette["sub"]};white-space:nowrap">'
                    f'{_esc(spec["text"]["subtext"][:34])}</div>')

    panel = geo["panel"]
    rows_html = []
    for index, row in enumerate((spec["data"].get("rows") or [])[:3]):
        key, value = (list(row) + ["", ""])[:2] if isinstance(row, (list, tuple)) else ("", str(row))
        row_y = 118 + index * 92 - 34
        rows_html.append(
            f'<div class="row" id="row-{index}" style="position:absolute;left:44px;top:{row_y}px;'
            f'width:{panel["w"] - 88}px;font-size:{typo["row_px"]}px;line-height:92px">'
            f'<span style="display:inline-block;width:46%;color:{palette["sub"]};white-space:nowrap">{_esc(str(key)[:16])}</span>'
            f'<b style="color:{palette["ink"]};font-weight:700;white-space:nowrap">{_esc(str(value)[:24])}</b></div>')
    trace_html = ""
    if spec["data"].get("trace"):
        trace_html = (f'<div id="trace" style="position:absolute;left:0;top:{panel["h"] + 16}px;'
                      f'font-size:{typo["stage_label_px"]}px;color:{palette["sub"]};white-space:nowrap">'
                      f'{_esc(str(spec["data"]["trace"])[:64])}</div>')
    body.append(f'<section id="panel" style="position:absolute;left:{panel["x"]}px;top:{panel["y"]}px;'
                f'width:{panel["w"]}px;height:{panel["h"]}px;border:3px solid {palette["accent2"]};'
                f'border-radius:28px;background:{palette["surface"]}">'
                f'<div style="position:absolute;left:44px;top:34px;font-size:{typo["panel_title_px"]}px;'
                f'color:{palette["accent"]}">{_esc(str(spec["data"].get("panel_title") or "证据"))}</div>'
                f'{"".join(rows_html)}{trace_html}</section>')
    if spec["data"].get("verdict"):
        body.append(f'<div id="verdict" style="position:absolute;left:{geo["margin_left"]}px;'
                    f'top:{geo["caption_top"] - int(typo["row_px"] * 1.6)}px;'
                    f'font-size:{int(typo["row_px"] * 1.15)}px;font-weight:700;color:{palette["accent"]};'
                    f'white-space:nowrap">{_esc(str(spec["data"]["verdict"])[:30])}</div>')

    # bars
    bars = geo["bar_items"]
    if bars:
        bars_rect = geo["bars"]
        span = max(1.0, max(abs(b["value"]) for b in bars))
        bar_parts = []
        for index, bar in enumerate(bars):
            top = index * 52
            target = max(8, int(bars_rect["w"] * 0.52 * (abs(bar["value"]) / span)))
            color = palette["accent"] if bar["tone"] == "accent" else palette["accent2"]
            label = f"{bar['label']} {bar['format']}"
            bar_parts.append(f'<div id="bar-{index}" style="position:absolute;left:0;top:{top}px;height:30px;'
                             f'width:0px;background:{color};border-radius:0 8px 8px 0"></div>')
            bar_parts.append(f'<div id="barlabel-{index}" style="position:absolute;left:0;top:{top - 6}px;'
                             f'font-size:{typo["bar_label_px"]}px;color:{palette["ink"]};white-space:nowrap;opacity:0">'
                             f'{_esc(label[:22])}</div>')
            at = bar["at_ms"] / 1000.0
            timeline.append(f'tl.set("#barlabel-{index}", {{opacity:1}}, {at:.3f});')
            timeline.append(f'tl.fromTo("#bar-{index}", {{width:0}}, {{width:{target}, duration:1.2, ease:"power2.out"}}, {at:.3f});')
            timeline.append(f'tl.fromTo("#barlabel-{index}", {{x:16}}, {{x:{target + 16}, duration:1.2, ease:"power2.out"}}, {at:.3f});')
        body.append(f'<section id="bars" style="position:absolute;left:{bars_rect["x"]}px;top:{bars_rect["y"]}px;'
                    f'width:{bars_rect["w"]}px;height:{bars_rect["h"]}px">{"".join(bar_parts)}</section>')

    # stage
    stage = spec.get("stage")
    if stage:
        srect = _stage_rect(geo, stage)
        sx, sy, sw, sh = srect["x"], srect["y"], srect["w"], srect["h"]
        parts = [f'<section id="stage" style="position:absolute;left:{sx}px;top:{sy}px;width:{sw}px;height:{sh}px;'
                 f'border:2px solid {palette["accent2"]};border-radius:24px;background:{palette["surface"]}">']
        for lane in stage["lanes"]:
            lane_y = int(sh * lane["y"]) - int(typo["stage_label_px"] * 2.2)
            parts.append(f'<div style="position:absolute;left:14px;top:{max(0, lane_y)}px;'
                         f'font-size:{typo["stage_label_px"]}px;color:{palette["sub"]}">{_esc(lane["label"])}</div>')
        ticks = stage.get("ticks")
        if ticks:
            ruler_y = int(sh * 0.5)
            parts.append(f'<div style="position:absolute;left:8px;top:{ruler_y - 2}px;width:{sw - 16}px;'
                         f'height:4px;background:{palette["accent2"]}"></div>')
            span = ticks["to_ms"] - ticks["from_ms"]
            for value in range(ticks["from_ms"], ticks["to_ms"] + 1, ticks["step_ms"]):
                x = 8 + int((sw - 16) * (value - ticks["from_ms"]) / span)
                parts.append(f'<div style="position:absolute;left:{x - 1}px;top:{ruler_y - 8}px;width:2px;'
                             f'height:16px;background:{palette["sub"]}"></div>')
                parts.append(f'<div style="position:absolute;left:{x - 12}px;top:{ruler_y + 12}px;'
                             f'font-size:{int(typo["stage_label_px"] * 0.9)}px;color:{palette["sub"]}">'
                             f'{value // 1000}s</div>')
        if stage.get("arrival_ms") is not None and ticks:
            span = ticks["to_ms"] - ticks["from_ms"]
            ax = 8 + int((sw - 16) * (stage["arrival_ms"] - ticks["from_ms"]) / span)
            parts.append(f'<div style="position:absolute;left:{ax - 2}px;top:8px;width:4px;height:{sh - 16}px;'
                         f'background:{palette["accent"]}"></div>')
        if stage.get("progress"):
            rail_y = int(sh * 0.5) + 34
            parts.append(f'<div style="position:absolute;left:8px;top:{rail_y}px;width:{sw - 16}px;height:9px;'
                         f'background:{palette["accent2"]};border-radius:4px"></div>')
            parts.append(f'<div id="stageprogress" style="position:absolute;left:8px;top:{rail_y}px;'
                         f'width:{sw - 16}px;height:9px;background:{palette["accent"]};border-radius:4px;'
                         f'transform-origin:left;transform:scaleX(0)"></div>')
            progress_rows = stage["progress"]
            timeline.append(f'tl.set("#stageprogress", {{scaleX:{progress_rows[0]["value"]:.4f}}}, '
                            f'{progress_rows[0]["t_ms"] / 1000:.3f});')
            for left, right in zip(progress_rows, progress_rows[1:]):
                duration = max(0.001, (right["t_ms"] - left["t_ms"]) / 1000.0)
                timeline.append(f'tl.to("#stageprogress", {{scaleX:{right["value"]:.4f}, '
                                f'duration:{duration:.3f}, ease:"none"}}, {left["t_ms"] / 1000:.3f});')
        for index, obj in enumerate(stage["objects"]):
            cw, ch = int(sw * obj["w"]), int(sh * obj["h"])
            color = palette.get(obj["tone"], palette["accent"])
            parts.append(f'<div id="obj-{index}" style="position:absolute;left:0;top:0;width:{cw}px;height:{ch}px;'
                         f'border-radius:17px;background:{color};color:{palette["bg"]};font-size:{typo["chip_px"]}px;'
                         f'font-weight:800;display:grid;place-items:center;opacity:0">{_esc(obj["label"])}</div>')
            keys = obj["keys"]
            first = keys[0]
            timeline.append(f'tl.set("#obj-{index}", {{x:{first["x"] * sw - cw / 2:.1f}, y:{first["y"] * sh - ch / 2:.1f}, '
                            f'opacity:{first["opacity"]:.3f}}}, {first["t_ms"] / 1000:.3f});')
            for left, right in zip(keys, keys[1:]):
                duration = max(0.001, (right["t_ms"] - left["t_ms"]) / 1000.0)
                timeline.append(f'tl.to("#obj-{index}", {{x:{right["x"] * sw - cw / 2:.1f}, '
                                f'y:{right["y"] * sh - ch / 2:.1f}, opacity:{right["opacity"]:.3f}, duration:{duration:.3f}, '
                                f'ease:"none"}}, {left["t_ms"] / 1000:.3f});')
        for index, row in enumerate(stage["text_events"]):
            parts.append(f'<div id="stext-{index}" style="position:absolute;left:12px;bottom:6px;'
                         f'font-size:{typo["stage_label_px"]}px;color:{palette["accent"]};opacity:0;white-space:nowrap">'
                         f'{_esc(row["text"][:40])}</div>')
            timeline.append(f'tl.set("#stext-{index}", {{opacity:1}}, {row["t_ms"] / 1000:.3f});')
            if index + 1 < len(stage["text_events"]):
                timeline.append(f'tl.set("#stext-{index}", {{opacity:0}}, '
                                f'{stage["text_events"][index + 1]["t_ms"] / 1000:.3f});')
        parts.append("</section>")
        body.extend(parts)

    # media windows
    media_segments = list(spec.get("media") or [])
    track_base = 4 + len(media_segments)
    for index, seg in enumerate(media_segments):
        rect = _media_rect(geo, seg)
        fps = spec["fps"]
        from_frame = int(seg.get("from_frame", int(round(seg["from_ms"] * fps / 1000.0))))
        to_frame = int(seg.get("to_frame", int(round(seg["to_ms"] * fps / 1000.0))))
        start = from_frame / fps
        dur = max(1, to_frame - from_frame) / fps
        if seg["rate"] == 0:
            png = frames.get(seg["id"])
            if not png:
                continue
            border = f'border:4px solid {palette["accent"]};' if seg.get("border") else ""
            body.append(f'<img class="clip" id="media-{index}" src="{_esc(png)}" data-start="{start:.4f}" '
                        f'data-duration="{dur:.4f}" data-track-index="{4 + index}" style="position:absolute;'
                        f'left:{rect["x"]}px;top:{rect["y"]}px;width:{rect["w"]}px;height:{rect["h"]}px;{border}">')
        else:
            src = media_files.get(seg["asset"])
            if not src:
                continue
            crop = seg["crop_xywh"]
            scale = rect["w"] / crop[2]
            media_start = float(seg.get("pts_ms", seg.get("source_start_ms", 0))) / 1000.0
            # The border is its own sequenced clip: putting it on the container
            # div left an empty bordered rectangle visible between windows
            # (the HyperFrames container is not timed, only class="clip" is).
            body.append(
                f'<div style="position:absolute;left:{rect["x"]}px;top:{rect["y"]}px;width:{rect["w"]}px;'
                f'height:{rect["h"]}px;overflow:hidden">'
                f'<video id="media-{index}" src="{_esc(src)}" data-start="{start:.4f}" '
                f'data-duration="{dur:.4f}" data-media-start="{media_start:.4f}" data-track-index="{4 + index}" '
                f'muted playsinline style="position:absolute;left:{-crop[0] * scale:.1f}px;top:{-crop[1] * scale:.1f}px;'
                f'width:{width * scale:.1f}px;height:{height * scale:.1f}px;max-width:none"></video></div>')
            if seg.get("border"):
                body.append(
                    f'<div class="clip" id="mediaborder-{index}" data-start="{start:.4f}" '
                    f'data-duration="{dur:.4f}" data-track-index="{track_base + len(media_segments) + index}" '
                    f'style="position:absolute;left:{rect["x"]}px;top:{rect["y"]}px;width:{rect["w"]}px;'
                    f'height:{rect["h"]}px;box-sizing:border-box;border:4px solid {palette["accent"]};'
                    f'pointer-events:none"></div>')
        if seg.get("badge"):
            body.append(f'<div class="clip" id="badge-{index}" data-start="{start:.4f}" data-duration="{dur:.4f}" '
                        f'data-track-index="{track_base + index}" style="position:absolute;'
                        f'left:{rect["x"]}px;top:{max(0, rect["y"] - int(typo["badge_px"] * 1.5))}px;'
                        f'font-size:{typo["badge_px"]}px;color:{palette["accent"]};white-space:nowrap">'
                        f'{_esc(seg["badge"][:36])}</div>')

    # captions
    cap_html = []
    for index, event in enumerate(spec["caption_events"]):
        lines = _wrap_with_offsets(event["text"], geo["caption_chars"])[:2]
        line_h = int(geo["caption_px"] * 1.38)
        total_h = len(lines) * line_h
        top = int((geo["bottom"] - geo["caption_top"] - total_h) / 2)
        event_spans = event.get("spans") or []
        line_parts = []
        for li, (line_start, line) in enumerate(lines):
            if event_spans:
                inner = "".join(
                    f'<span style="color:{color}">{_esc(chunk)}</span>' if color else _esc(chunk)
                    for chunk, color in _caption_line_runs(line, line_start, event_spans))
            else:
                inner = _esc(line)
            line_parts.append(f'<div style="position:absolute;left:20px;right:20px;top:{top + li * line_h}px;'
                              f'text-align:center;white-space:nowrap">{inner}</div>')
        spans = "".join(line_parts)
        cap_html.append(f'<div class="cap" id="cap-{index}" style="position:absolute;left:0;top:0;width:100%;'
                        f'height:100%;opacity:0;font-size:{geo["caption_px"]}px;font-weight:730;color:{palette["ink"]}">'
                        f'{spans}</div>')
        timeline.append(f'tl.set("#cap-{index}", {{opacity:1}}, {event["start_ms"] / 1000:.3f});')
        timeline.append(f'tl.set("#cap-{index}", {{opacity:0}}, {event["end_ms"] / 1000:.3f});')
    body.append(f'<section id="caption" style="position:absolute;left:{geo["margin_left"] - 16}px;'
                f'top:{geo["caption_top"]}px;width:{geo["inner_w"] + 32}px;height:{geo["bottom"] - geo["caption_top"]}px;'
                f'background:{palette["surface"]};border-radius:20px;overflow:hidden">{"".join(cap_html)}</section>')
    timeline.append(f'tl.set({{}}, {{}}, {duration_s:.3f});')

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<meta charset="utf-8">
<style>
@font-face {{font-family: {font_family}; src:url(font.ttf); font-weight:100 900}}
* {{box-sizing:border-box}}
html,body {{margin:0;padding:0}}
body {{font-family:{font_family},sans-serif; color:{palette["ink"]}; background:{palette["bg"]}}}
main {{position:relative;width:{width}px;height:{height}px;overflow:hidden;background:{palette["bg"]}}}
</style>
<main id="shot" data-composition-id="shot" data-start="0" data-duration="{duration_s:.3f}" data-width="{width}" data-height="{height}">
{chr(10).join(body)}
</main>
<script src="{gsap_src}"></script>
<script>
const tl = gsap.timeline({{paused: true}});
window.__timelines = {{shot: tl}};
{chr(10).join(timeline)}
</script>
</html>
"""


# --------------------------------------------------------------- remotion ----

def remotion_props(spec: Mapping[str, Any], *, frames: Optional[Mapping[str, str]] = None,
                   media_files: Optional[Mapping[str, str]] = None) -> Dict[str, Any]:
    """Precomputed geometry handed to the React shot composition."""
    frames = frames or {}
    media_files = media_files or {}
    geo = resolve_layout(spec)
    typo = geo["typography"]
    palette = spec["palette"]
    stage = spec.get("stage")
    stage_block = None
    if stage:
        srect = _stage_rect(geo, stage)
        sw, sh = srect["w"], srect["h"]
        stage_block = {**srect, "lanes": stage["lanes"], "ticks": stage.get("ticks"),
                       "arrival_ms": stage.get("arrival_ms"),
                       "progress": stage.get("progress") or [],
                       "text_events": stage["text_events"],
                       "objects": [{
                           "id": obj["id"], "label": obj["label"],
                           "color": palette.get(obj["tone"], palette["accent"]),
                           "textColor": palette["bg"],
                           "w": int(sw * obj["w"]), "h": int(sh * obj["h"]),
                           "keys": [{"t_ms": key["t_ms"],
                                     "x": key["x"] * sw - int(sw * obj["w"]) / 2,
                                     "y": key["y"] * sh - int(sh * obj["h"]) / 2,
                                     "opacity": key["opacity"]} for key in obj["keys"]],
                       } for obj in stage["objects"]]}
    media = []
    for index, seg in enumerate(spec.get("media") or []):
        rect = _media_rect(geo, seg)
        fps = spec["fps"]
        media.append({"index": index, "id": seg["id"], "rect": rect, "from_ms": seg["from_ms"],
                      "to_ms": seg["to_ms"], "rate": seg["rate"], "crop": seg["crop_xywh"],
                      "source_start_ms": seg["source_start_ms"],
                      "from_frame": seg.get("from_frame", int(round(seg["from_ms"] * fps / 1000.0))),
                      "to_frame": seg.get("to_frame", int(round(seg["to_ms"] * fps / 1000.0))),
                      "source_frame": seg.get("source_frame"),
                      "source_fps": seg.get("source_fps", fps),
                      "source_start_frame": seg.get("source_start_frame",
                                                    int(round((seg.get("source_start_ms") or 0) * fps / 1000.0))),
                      "badge": seg["badge"], "border": seg["border"],
                      "file": (frames.get(seg["id"]) if seg["rate"] == 0 else media_files.get(seg["asset"])) or ""})
    rows = []
    for index, row in enumerate((spec["data"].get("rows") or [])[:3]):
        key, value = (list(row) + ["", ""])[:2] if isinstance(row, (list, tuple)) else ("", str(row))
        rows.append({"key": str(key)[:16], "value": str(value)[:24], "y": 118 + index * 92 - 34})
    bars = []
    if geo["bar_items"]:
        span = max(1.0, max(abs(b["value"]) for b in geo["bar_items"]))
        for index, bar in enumerate(geo["bar_items"]):
            bars.append({"index": index, "y": index * 52, "at_ms": bar["at_ms"],
                         "target": max(8, int(geo["bars"]["w"] * 0.52 * (abs(bar["value"]) / span))),
                         "color": palette["accent"] if bar["tone"] == "accent" else palette["accent2"],
                         "label": f"{bar['label']} {bar['format']}"[:22]})
    captions = []
    for index, event in enumerate(spec["caption_events"]):
        wrapped = _wrap_with_offsets(event["text"], geo["caption_chars"])[:2]
        entry: Dict[str, Any] = {"index": index, "start_ms": event["start_ms"],
                                 "end_ms": event["end_ms"], "lines": [line for _, line in wrapped]}
        event_spans = event.get("spans") or []
        if event_spans:
            entry["line_runs"] = [
                [{"text": chunk, "color": color}
                 for chunk, color in _caption_line_runs(line, line_start, event_spans)]
                for line_start, line in wrapped]
        captions.append(entry)
    return {
        "width": geo["width"], "height": geo["height"], "fps": spec["fps"],
        "durationMs": spec["duration_ms"], "durationInFrames": max(1, round(spec["duration_ms"] * spec["fps"] / 1000)),
        "palette": palette, "typography": typo, "geometry": geo,
        "header": {"x": geo["header"]["x"], "w": geo["header"]["w"], "kickerY": geo["kicker_y"],
                   "headlineY": geo["headline_y"], "headlineDy": geo["headline_dy"],
                   "subtextY": geo["subtext_y"], "headlineLines": geo["headline_lines"]},
        "text": spec["text"], "panel": geo["panel"], "panelTitle": str(spec["data"].get("panel_title") or "证据"),
        "rows": rows, "trace": str(spec["data"].get("trace") or ""),
        "verdict": str(spec["data"].get("verdict") or ""), "bars": bars, "barsRect": geo["bars"],
        "stage": stage_block, "media": media, "captions": captions,
        "captionTop": geo["caption_top"], "captionPx": geo["caption_px"], "captionHeight": geo["bottom"] - geo["caption_top"],
        "rail": {"x": geo["margin_left"], "y": geo["rail_y"], "w": geo["inner_w"]},
    }


_REMOTION_INDEX_TSX = r'''
import React from "react";
import {
  Composition, registerRoot, AbsoluteFill, Img, OffthreadVideo, Sequence,
  staticFile, useCurrentFrame, useVideoConfig, interpolate,
} from "remotion";

type AnyProps = Record<string, any>;

const clamp = (value: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, value));

const interpKeys = (keys: any[], t: number) => {
  if (!keys.length) return { x: 0, y: 0, opacity: 0 };
  if (t <= keys[0].t_ms) {
    const first = keys[0];
    return { x: first.x, y: first.y, opacity: t === first.t_ms ? first.opacity : (first.opacity === 0 ? 0 : first.opacity) };
  }
  const last = keys[keys.length - 1];
  if (t >= last.t_ms) return { x: last.x, y: last.y, opacity: last.opacity };
  for (let i = 0; i < keys.length - 1; i++) {
    const a = keys[i], b = keys[i + 1];
    if (t >= a.t_ms && t <= b.t_ms) {
      const ratio = (t - a.t_ms) / Math.max(1, b.t_ms - a.t_ms);
      return {
        x: a.x + (b.x - a.x) * ratio, y: a.y + (b.y - a.y) * ratio,
        opacity: a.opacity + (b.opacity - a.opacity) * ratio,
      };
    }
  }
  return { x: last.x, y: last.y, opacity: last.opacity };
};

const stageText = (events: any[], t: number) => {
  let current = "";
  for (const row of events) { if (row.t_ms <= t) current = row.text; }
  return current;
};

const progressAt = (rows: any[], t: number) => {
  if (!rows.length) return 0;
  if (t <= rows[0].t_ms) return rows[0].value;
  if (t >= rows[rows.length - 1].t_ms) return rows[rows.length - 1].value;
  for (let i = 0; i < rows.length - 1; i++) {
    const a = rows[i], b = rows[i + 1];
    if (t >= a.t_ms && t <= b.t_ms) return a.value + (b.value - a.value) * (t - a.t_ms) / Math.max(1, b.t_ms - a.t_ms);
  }
  return rows[rows.length - 1].value;
};

const ShotFilm: React.FC<AnyProps> = (p) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = (frame / fps) * 1000;
  const pal = p.palette;
  const geo = p.geometry;
  const typo = p.typography;
  const stage = p.stage;
  const activeCaption = p.captions.find((c: any) => c.start_ms <= t && t < c.end_ms);

  return (
    <AbsoluteFill style={{ backgroundColor: pal.bg, color: pal.ink, fontFamily: '"Noto Sans SC", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif' }}>
      <div style={{ position: "absolute", left: p.rail.x, top: p.rail.y, width: p.rail.w, height: 8, background: pal.accent2 }}>
        <div style={{ position: "absolute", left: clamp((t / p.durationMs) * (p.rail.w - 10), 0, p.rail.w - 10), top: -10, width: 10, height: 28, background: pal.accent }} />
      </div>
      {p.text.kicker ? (
        <div style={{ position: "absolute", left: p.header.x, top: p.header.kickerY, fontSize: typo.kicker_px, fontWeight: 650, color: pal.accent, whiteSpace: "nowrap" }}>{p.text.kicker}</div>
      ) : null}
      {p.header.headlineLines.map((line: string, i: number) => (
        <div key={"hl" + i} style={{ position: "absolute", left: p.header.x, top: p.header.headlineY + i * p.header.headlineDy, fontSize: typo.headline_px, fontWeight: 760, whiteSpace: "nowrap", color: pal.ink }}>{line}</div>
      ))}
      {p.text.subtext ? (
        <div style={{ position: "absolute", left: p.header.x, top: p.header.subtextY, fontSize: typo.subtext_px, color: pal.sub, whiteSpace: "nowrap" }}>{p.text.subtext.slice(0, 34)}</div>
      ) : null}
      <div style={{ position: "absolute", left: p.panel.x, top: p.panel.y, width: p.panel.w, height: p.panel.h, border: "3px solid " + pal.accent2, borderRadius: 28, background: pal.surface }}>
        <div style={{ position: "absolute", left: 44, top: 34, fontSize: typo.panel_title_px, color: pal.accent }}>{p.panelTitle}</div>
        {p.rows.map((row: any, i: number) => (
          <div key={"row" + i} style={{ position: "absolute", left: 44, top: row.y, width: p.panel.w - 88, fontSize: typo.row_px, lineHeight: "92px", display: "flex" }}>
            <span style={{ width: "46%", color: pal.sub, whiteSpace: "nowrap" }}>{row.key}</span>
            <b style={{ color: pal.ink, fontWeight: 700, whiteSpace: "nowrap" }}>{row.value}</b>
          </div>
        ))}
        {p.trace ? (
          <div style={{ position: "absolute", left: 0, top: p.panel.h + 16, fontSize: typo.stage_label_px, color: pal.sub, whiteSpace: "nowrap" }}>{p.trace.slice(0, 64)}</div>
        ) : null}
      </div>
      {p.verdict ? (
        <div style={{ position: "absolute", left: geo.margin_left, top: p.captionTop - Math.round(typo.row_px * 1.6), fontSize: Math.round(typo.row_px * 1.15), fontWeight: 700, color: pal.accent, whiteSpace: "nowrap" }}>{p.verdict.slice(0, 30)}</div>
      ) : null}
      {p.bars.length ? (
        <div style={{ position: "absolute", left: p.barsRect.x, top: p.barsRect.y, width: p.barsRect.w, height: p.barsRect.h }}>
          {p.bars.map((bar: any) => {
            const local = t - bar.at_ms;
            const grow = local <= 0 ? 0 : clamp(local / 1200, 0, 1);
            const width = Math.round(bar.target * grow);
            const shown = local > 0;
            return (
              <React.Fragment key={"bar" + bar.index}>
                <div style={{ position: "absolute", left: 0, top: bar.y, height: 30, width: shown ? Math.max(8, width) : 0, background: bar.color, borderRadius: "0 8px 8px 0" }} />
                <div style={{ position: "absolute", left: (shown ? Math.max(8, width) + 16 : 16), top: bar.y - 6, fontSize: typo.bar_label_px, color: shown ? pal.ink : pal.sub, whiteSpace: "nowrap", opacity: shown ? 1 : 0 }}>{bar.label}</div>
              </React.Fragment>
            );
          })}
        </div>
      ) : null}
      {stage ? (
        <div style={{ position: "absolute", left: stage.x, top: stage.y, width: stage.w, height: stage.h, border: "2px solid " + pal.accent2, borderRadius: 24, background: pal.surface }}>
          {stage.lanes.map((lane: any, i: number) => (
            <div key={"lane" + i} style={{ position: "absolute", left: 14, top: Math.max(0, Math.round(stage.h * lane.y) - Math.round(typo.stage_label_px * 2.2)), fontSize: typo.stage_label_px, color: pal.sub }}>{lane.label}</div>
          ))}
          {stage.ticks ? (
            <>
              <div style={{ position: "absolute", left: 8, top: stage.h * 0.5 - 2, width: stage.w - 16, height: 4, background: pal.accent2 }} />
              {Array.from({ length: Math.floor((stage.ticks.to_ms - stage.ticks.from_ms) / stage.ticks.step_ms) + 1 }, (_: any, i: number) => {
                const value = stage.ticks.from_ms + i * stage.ticks.step_ms;
                const x = 8 + (stage.w - 16) * (value - stage.ticks.from_ms) / (stage.ticks.to_ms - stage.ticks.from_ms);
                return (
                  <React.Fragment key={"tick" + i}>
                    <div style={{ position: "absolute", left: x - 1, top: stage.h * 0.5 - 8, width: 2, height: 16, background: pal.sub }} />
                    <div style={{ position: "absolute", left: x - 12, top: stage.h * 0.5 + 12, fontSize: Math.round(typo.stage_label_px * 0.9), color: pal.sub }}>{Math.floor(value / 1000) + "s"}</div>
                  </React.Fragment>
                );
              })}
            </>
          ) : null}
          {stage.arrival_ms != null && stage.ticks ? (
            <div style={{ position: "absolute", left: 8 + (stage.w - 16) * (stage.arrival_ms - stage.ticks.from_ms) / (stage.ticks.to_ms - stage.ticks.from_ms) - 2, top: 8, width: 4, height: stage.h - 16, background: pal.accent }} />
          ) : null}
          {stage.progress.length ? (
            <>
              <div style={{ position: "absolute", left: 8, top: stage.h * 0.5 + 34, width: stage.w - 16, height: 9, background: pal.accent2, borderRadius: 4 }} />
              <div style={{ position: "absolute", left: 8, top: stage.h * 0.5 + 34, width: (stage.w - 16) * progressAt(stage.progress, t), height: 9, background: pal.accent, borderRadius: 4 }} />
            </>
          ) : null}
          {stage.objects.map((obj: any) => {
            const state = interpKeys(obj.keys, t);
            if (state.opacity <= 0.02) return null;
            return (
              <div key={obj.id} style={{ position: "absolute", left: 0, top: 0, width: obj.w, height: obj.h, borderRadius: 17, background: obj.color, color: obj.textColor, fontSize: typo.chip_px, fontWeight: 800, display: "flex", alignItems: "center", justifyContent: "center", opacity: state.opacity, transform: "translate(" + state.x + "px," + state.y + "px)" }}>{obj.label}</div>
            );
          })}
          {(() => { const text = stageText(stage.text_events, t); return text ? (
            <div style={{ position: "absolute", left: 12, bottom: 6, fontSize: typo.stage_label_px, color: pal.accent, whiteSpace: "nowrap" }}>{text.slice(0, 40)}</div>
          ) : null; })()}
        </div>
      ) : null}
      {p.media.map((seg: any) => {
        const from = seg.from_frame;
        const duration = Math.max(1, seg.to_frame - seg.from_frame);
        if (!seg.file) return null;
        const borderStyle = seg.border ? { position: "absolute", left: 0, top: 0, width: "100%", height: "100%", boxSizing: "border-box", border: "4px solid " + pal.accent, pointerEvents: "none" } : null;
        if (seg.rate === 0) {
          return (
            <Sequence key={seg.id} from={from} durationInFrames={duration}>
              <Img src={staticFile(seg.file)} style={{ position: "absolute", left: seg.rect.x, top: seg.rect.y, width: seg.rect.w, height: seg.rect.h }} />
              {borderStyle ? <div style={{ ...borderStyle, left: seg.rect.x, top: seg.rect.y, width: seg.rect.w, height: seg.rect.h }} /> : null}
            </Sequence>
          );
        }
        const scale = seg.rect.w / seg.crop[2];
        const trim = seg.source_start_frame != null ? seg.source_start_frame : Math.round((seg.source_start_ms || 0) / 1000 * (seg.source_fps || fps));
        return (
          <Sequence key={seg.id} from={from} durationInFrames={duration}>
            <div style={{ position: "absolute", left: seg.rect.x, top: seg.rect.y, width: seg.rect.w, height: seg.rect.h, overflow: "hidden" }}>
              <OffthreadVideo src={staticFile(seg.file)} trimBefore={trim} muted style={{ position: "absolute", left: -seg.crop[0] * scale, top: -seg.crop[1] * scale, width: p.width * scale, height: p.height * scale, maxWidth: "none" }} />
              {borderStyle ? <div style={borderStyle} /> : null}
            </div>
          </Sequence>
        );
      })}
      {p.media.filter((seg: any) => seg.badge).map((seg: any) => (
        <Sequence key={"badge" + seg.id} from={seg.from_frame} durationInFrames={Math.max(1, seg.to_frame - seg.from_frame)}>
          <div style={{ position: "absolute", left: seg.rect.x, top: Math.max(0, seg.rect.y - Math.round(typo.badge_px * 1.5)), fontSize: typo.badge_px, color: pal.accent, whiteSpace: "nowrap" }}>{seg.badge.slice(0, 36)}</div>
        </Sequence>
      ))}
      <div style={{ position: "absolute", left: geo.margin_left - 16, top: p.captionTop, width: geo.inner_w + 32, height: p.captionHeight, background: pal.surface, borderRadius: 20, overflow: "hidden" }}>
        {activeCaption ? activeCaption.lines.map((line: string, i: number) => {
          const runs = activeCaption.line_runs && activeCaption.line_runs[i];
          return (
            <div key={"cap" + i} style={{ position: "absolute", left: 20, right: 20, top: Math.round((p.captionHeight - activeCaption.lines.length * p.captionPx * 1.38) / 2) + i * Math.round(p.captionPx * 1.38), textAlign: "center", fontSize: p.captionPx, fontWeight: 730, color: pal.ink, whiteSpace: "nowrap" }}>
              {runs ? runs.map((run: any, j: number) => (<span key={"run" + j} style={{ color: run.color || pal.ink }}>{run.text}</span>)) : line}
            </div>
          );
        }) : null}
      </div>
    </AbsoluteFill>
  );
};

const Root: React.FC<AnyProps> = () => (
  <Composition
    id="ShotFilm"
    component={ShotFilm}
    durationInFrames={1}
    fps={30}
    width={1080}
    height={1920}
    defaultProps={{}}
    calculateMetadata={({ props }: { props: AnyProps }) => ({
      durationInFrames: props.durationInFrames ?? 1,
      fps: props.fps ?? 30,
      width: props.width ?? 1080,
      height: props.height ?? 1920,
      props,
    })}
  />
);
registerRoot(Root);
'''
