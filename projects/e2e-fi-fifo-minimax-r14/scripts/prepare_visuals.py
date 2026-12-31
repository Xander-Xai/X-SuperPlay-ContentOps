#!/usr/bin/env python3
"""Prepare the Round 14 project's owned visual assets (Issue #550).

Two deterministic outputs, both written inside this project only:

* ``assets/diagram/fifo-model-diagram.png`` -- the static FIFO model diagram
  registered in ``sources/assets.json`` as the source DIAGRAM for every beat.
  It is the visual nomination the script cites before the motion stage; it is
  never claim evidence.
* ``motion/specs/<placement>.json`` + ``motion/shot_plan.json`` -- one
  engine-neutral ``contentops.shot-spec/v1`` card per narration line, timed to
  the *measured* narration slots from ``receipts/narration.json``. The M5
  motion stage renders them with the registered ``pillow-ffmpeg`` engine and
  registers each rendered clip as GENERATED_VIDEO visual support.

Run after the narration stage has written its receipt:

    python projects/e2e-fi-fifo-minimax-r14/scripts/prepare_visuals.py --specs

Nothing here calls a provider, grants rights, approves a review or publishes.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT.parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

DIAGRAM_DIR = PROJECT / "assets" / "diagram"
REPLAY_REF = "project://projects/e2e-fi-fifo-evidence/sources/replay.json"


def diagram_id(line_id: str) -> str:
    """Each beat has its own registered DIAGRAM source asset.

    The visual-QC reuse rule needs a distinct renderer-recorded
    ``source_asset_id`` per placement (a shared anchor is a
    REPEATED_SOURCE_WITHOUT_PURPOSE failure), and a per-beat sketch is the
    truthful record of what each beat explains.
    """
    return f"fifo-diagram-{line_id}"


def diagram_path(line_id: str) -> Path:
    return DIAGRAM_DIR / f"{diagram_id(line_id)}.png"

#: Palette and safe area follow the account DNA (visual.caption_style.safe_zone
#: after the Round 13 floor: bottom 25%, top 12.5%, sides 16.67%).
PALETTE = {
    "bg": "#0F1117", "surface": "#161B26", "ink": "#F1F5F9",
    "sub": "#94A3B8", "accent": "#38BDF8", "accent2": "#1E293B",
}
SAFE_AREA = {"top_pct": 12.5, "bottom_pct": 25.0, "left_pct": 16.67, "right_pct": 16.67}
TYPOGRAPHY = {
    "kicker_px": 30, "headline_px": 62, "subtext_px": 32, "panel_title_px": 30,
    "row_px": 30, "bar_label_px": 28, "caption_px": 44, "chip_px": 40,
    "stage_label_px": 26, "badge_px": 26,
}
LAYOUT = {
    "header_pct": [16.67, 12.5, 66.66],
    "panel_pct": [16.67, 29.0, 66.66, 16.0],
    "caption_top_pct": 70.0,
}
STAGE_RECT = [16.67, 46.0, 66.66, 21.0]

PANEL = {
    "panel_title": "本地复算 · replay_fifo.py 输出",
    "rows": [
        ["实验 A · 一号 4s", "到 1s · 接 4s · 等 3s"],
        ["实验 B · 一号 6s", "到 1s · 接 6s · 等 5s"],
    ],
    "trace": "python replay_fifo.py",
}

#: Per-line on-screen copy. ``events`` are the three stage call-outs shown
#: across the line; text is drawn from the shared replay measurement only.
LINE_COPY = {
    "L01": {"headline": "排第二，要等多久？", "subtext": "单处理位 FIFO 模型 · 示例输入",
            "events": ["02 排在 01 后面", "先到先服务", "只有一个处理位"]},
    "L02": {"headline": "先到先服务", "subtext": "先进入等待区的人先拿到处理位",
            "events": ["按到达顺序排队", "处理位一次只服务一个", "先到先服务"]},
    "L03": {"headline": "只有一个处理位", "subtext": "其余请求按到达顺序等待",
            "events": ["等待区排队", "处理位一次一个", "按到达顺序"]},
    "L04": {"headline": "实验 A：01 用 4 秒", "subtext": "02 在第 1 秒到达等待区",
            "events": ["01 占用处理位 4 秒", "02 第 1 秒到达", "等到第 4 秒接手"]},
    "L05": {"headline": "实验 A：等 3 秒", "subtext": "第 1 秒到 · 第 4 秒接手",
            "events": ["01 结束 · 02 接手", "02 等待 3 秒", "等待 = 接手 − 到达"]},
    "L06": {"headline": "实验 B：01 用 6 秒", "subtext": "到达时刻完全不变",
            "events": ["01 占用处理位 6 秒", "02 仍在第 1 秒到达", "等到第 6 秒接手"]},
    "L07": {"headline": "实验 B：等 5 秒", "subtext": "第 1 秒到 · 第 6 秒接手",
            "events": ["01 结束 · 02 接手", "02 等待 5 秒", "等待多 2 秒"]},
    "L08": {"headline": "到达相同 · 等待不同", "subtext": "变的是处理用时",
            "events": ["两次到达都在第 1 秒", "实验 A 等 3 秒", "实验 B 等 5 秒"],
            "verdict": "到达相同 · 等待多 2 秒"},
    "L09": {"headline": "数字来自本地复算", "subtext": "replay_fifo.py 标准输出",
            "events": ["python replay_fifo.py", "输出两行结果", "可以照着重算"]},
    "L10": {"headline": "只覆盖排队模型", "subtext": "不等于线上实测结果",
            "events": ["单处理位 FIFO 模型", "先到先服务", "范围仅限这个示例模型"]},
}


def _sha256(path: Path) -> str:
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest()


def _draw_diagram(line_id: str, copy: dict) -> Path:
    """Draw one beat's static FIFO model sketch (project-owned DIAGRAM material)."""
    from PIL import Image, ImageDraw

    width, height = 1080, 1920
    image = Image.new("RGB", (width, height), PALETTE["bg"])
    draw = ImageDraw.Draw(image)
    font = None
    try:
        from contentops.media import shot_engine

        path = shot_engine.pillow_font_path()
        if path:
            from PIL import ImageFont

            font = ImageFont.truetype(path, 44)
            small = ImageFont.truetype(path, 34)
    except Exception:  # noqa: BLE001 - the diagram still renders with the default font
        font = small = None

    def text(xy, value, fill, f=None):
        draw.text(xy, value, fill=fill, font=f or font)

    text((180, 240), "X超玩 · 未来智能", PALETTE["accent"], small)
    text((180, 320), str(copy["headline"])[:16], PALETTE["ink"])
    text((180, 420), str(copy["subtext"])[:30], PALETTE["sub"], small)
    text((180, 500), f"{line_id} · {copy['events'][0]}", PALETTE["accent"], small)
    draw.rounded_rectangle((180, 590, 900, 1010), radius=28, fill=PALETTE["surface"],
                           outline=PALETTE["accent"], width=4)
    text((220, 630), "等待区", PALETTE["sub"], small)
    draw.rounded_rectangle((240, 730, 520, 870), radius=24, fill=PALETTE["accent2"])
    text((300, 770), "02", PALETTE["ink"])
    text((220, 910), "处理位", PALETTE["sub"], small)
    draw.rounded_rectangle((560, 890, 840, 1030), radius=24, fill=PALETTE["accent"])
    text((660, 930), "01", PALETTE["bg"])
    draw.rounded_rectangle((180, 1100, 900, 1400), radius=28, fill=PALETTE["surface"],
                           outline=PALETTE["accent2"], width=4)
    text((220, 1140), "本地复算 · replay_fifo.py 输出", PALETTE["accent"], small)
    text((220, 1220), "实验 A · 一号 4s → 到 1s · 接 4s · 等 3s", PALETTE["ink"], small)
    text((220, 1290), "实验 B · 一号 6s → 到 1s · 接 6s · 等 5s", PALETTE["ink"], small)
    text((220, 1360), str(copy["events"][1])[:28], PALETTE["sub"], small)
    target = diagram_path(line_id)
    target.parent.mkdir(parents=True, exist_ok=True)
    image.save(target, format="PNG")
    return target


def write_diagrams() -> list[Path]:
    script = json.loads((PROJECT / "script" / "script.json").read_text(encoding="utf-8"))
    written = []
    for line in script["lines"]:
        written.append(_draw_diagram(str(line["id"]), LINE_COPY[str(line["id"])]))
    return written


def _spec_for(line_id: str, slot: dict, copy: dict) -> dict:
    duration_ms = int(round(float(slot["duration_s"]) * 1000))
    start_ms = int(round(float(slot["start"]) * 1000))
    third = max(1, duration_ms // 3)
    events = list(copy["events"])[:3]
    data = dict(PANEL)
    if copy.get("verdict"):
        data["verdict"] = copy["verdict"]
    return {
        "schema": "contentops.shot-spec/v1",
        "shot_id": line_id,
        "start_ms": start_ms,
        "duration_ms": duration_ms,
        "width": 1080,
        "height": 1920,
        "fps": 30,
        "text": {"kicker": "X超玩 · 未来智能", "headline": copy["headline"],
                 "subtext": copy["subtext"]},
        "data": data,
        "caption_events": [],
        "palette": dict(PALETTE),
        "safe_area": dict(SAFE_AREA),
        "typography": dict(TYPOGRAPHY),
        "layout": dict(LAYOUT),
        "visual_goal": copy["headline"],
        "evidence_refs": [REPLAY_REF],
        "stage": {
            "rect_pct": list(STAGE_RECT),
            "lanes": [{"label": "等待区", "y": 0.09}, {"label": "处理位", "y": 0.34}],
            "ticks": {"from_ms": 0, "to_ms": 6000, "step_ms": 1000},
            "arrival_ms": 1000,
            "progress": [{"t_ms": 0, "value": 0.0}, {"t_ms": duration_ms, "value": 1.0}],
            "objects": [
                # The model-clock playhead sweeps the stage continuously, so the
                # frame is never static while a sentence is spoken.
                {"id": "playhead", "label": "|", "tone": "ink", "w": 0.05, "h": 0.92,
                 "keys": [{"t_ms": 0, "x": 0.06, "y": 0.5, "opacity": 1},
                          {"t_ms": duration_ms, "x": 0.94, "y": 0.5, "opacity": 1}]},
                # 01 occupies the single processing slot; it drifts slowly so
                # the state change stays visible without leaving the lane.
                {"id": "01", "label": "01", "tone": "accent", "w": 0.16, "h": 0.22,
                 "keys": [{"t_ms": 0, "x": 0.40, "y": 0.34, "opacity": 1},
                          {"t_ms": duration_ms, "x": 0.50, "y": 0.34, "opacity": 1}]},
                # 02 waits in the waiting lane and moves towards the slot as the
                # clock advances (still waiting in this explanatory model).
                {"id": "02", "label": "02", "tone": "ink", "w": 0.16, "h": 0.22,
                 "keys": [{"t_ms": 0, "x": 0.22, "y": 0.09, "opacity": 1},
                          {"t_ms": duration_ms, "x": 0.62, "y": 0.09, "opacity": 1}]},
            ],
            "text_events": [{"t_ms": 0, "text": events[0]},
                            {"t_ms": third, "text": events[1]},
                            {"t_ms": 2 * third, "text": events[2]}],
        },
    }


def write_specs() -> dict:
    from contentops.media import shot_engine
    from contentops.workflow.m5_storyboard_stage import planned_visual_slots

    script = json.loads((PROJECT / "script" / "script.json").read_text(encoding="utf-8"))
    narration = json.loads((PROJECT / "receipts" / "narration.json").read_text(encoding="utf-8"))
    slots = planned_visual_slots(script, narration, blocked_error=ValueError)
    specs_dir = PROJECT / "motion" / "specs"
    specs_dir.mkdir(parents=True, exist_ok=True)
    shots = []
    for slot in slots:
        line_id = str(slot["placement_id"])
        copy = LINE_COPY[line_id]
        spec = shot_engine.validate_shot_spec(_spec_for(line_id, slot, copy))
        spec_path = specs_dir / f"{line_id}.json"
        spec_path.write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
        shots.append({
            "placement_id": line_id,
            "asset_id": f"pillow-ffmpeg-{line_id}",
            "segment_id": str(slot["segment_id"]),
            "source_asset_id": diagram_id(line_id),
            "visual_role": "explain",
            "content_point": copy["headline"],
            "backend": "pillow-ffmpeg",
            "spec": f"motion/specs/{line_id}.json",
            "duration_s": float(slot["duration_s"]),
            "start_s": float(slot["start"]),
            "end_s": float(slot["end"]),
            "source_refs": ["projects/e2e-fi-fifo-evidence/sources/replay.json"],
            "visual_match": "PENDING_FRAME_REVIEW",
        })
    plan = {
        "schema": "contentops.motion-shot-plan/v1",
        "account_id": "x-superplay-future-intelligence",
        "compiler": "projects/e2e-fi-fifo-minimax-r14/scripts/prepare_visuals.py",
        "shots": shots,
    }
    plan_path = PROJECT / "motion" / "shot_plan.json"
    plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")
    return {"plan": plan_path.relative_to(PROJECT).as_posix(), "shots": len(shots)}


def write_manifest() -> dict:
    """Register the per-beat DIAGRAM source assets in ``sources/assets.json``."""
    manifest_path = PROJECT / "sources" / "assets.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        manifest = {"schema": "contentops.m5-assets/v1", "assets": []}
    script = json.loads((PROJECT / "script" / "script.json").read_text(encoding="utf-8"))
    prefixes = ("fifo-diagram-", "fifo-model-diagram")
    # Keep generated clip rows (registered by the motion stage) and any other
    # material; replace only this script's diagram rows.
    assets = [row for row in manifest.get("assets", [])
              if not str(row.get("id", "")).startswith(prefixes)]
    rows = []
    for line in script["lines"]:
        line_id = str(line["id"])
        path = diagram_path(line_id)
        rows.append({
            "id": diagram_id(line_id),
            "type": "DIAGRAM",
            "repo_path": path.relative_to(ROOT).as_posix(),
            "sha256": _sha256(path),
            "permission": "CREATED_BY_OWNER",
            "origin": f"project-owned per-beat FIFO model diagram ({line_id}) drawn by prepare_visuals.py",
            "notes": "Explanation diagram only; the numbers come from the registered replay.json.",
        })
    manifest["assets"] = rows + assets
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
    return {"assets": len(manifest["assets"]), "diagrams": len(rows)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--diagram", action="store_true", help="only redraw + register the diagrams")
    parser.add_argument("--specs", action="store_true", help="only write specs + shot plan")
    args = parser.parse_args()
    result = {}
    if args.diagram or not (args.diagram or args.specs):
        result["diagrams"] = [p.name for p in write_diagrams()]
        result["manifest"] = write_manifest()
    if args.specs or not (args.diagram or args.specs):
        result["specs"] = write_specs()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
