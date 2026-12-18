"""Image-channel selection and manual prompt packs for the graphic line.

The six-platform batch may need pictures. Three legitimate ways exist, and the
repository only implements one of them as a callable API:

* ``minimax``        — ``scripts/generate_image.py`` (MiniMax M Plan, subscription
                       billing, one attempt, fingerprint cache). Paid-call safety
                       is gated separately; see PR #259 / the billing lease.
* ``codex``          — the coding agent's own image tool. It is **not** wired into
                       this repository as an API. When the host has it, the agent
                       generates the file and it enters as ``GENERATED-REMOTE-
                       REVIEWED``; this module only names the channel honestly.
* ``chatgpt_manual`` — the owner generates in the ChatGPT web product and imports
                       the file. This module builds the copyable prompt pack.
* ``programmatic``   — deterministic local drawing (Pillow), e.g. a cover or a
                       diagram. No provider, no cost, no rights ambiguity.
* ``existing``       — reuse an already reviewed screenshot or asset.

Nothing here calls a provider, spends quota, or writes an image. The project records a preference only. The existing image_task grant owns
provider choice, budget and the returned-file ledger for each actual task.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

INPUT_SCHEMA = "contentops.graphic-input/v1"
PLAN_SCHEMA = "contentops.graphic-image-plan/v1"

CHANNELS = ("undecided", "minimax", "codex", "chatgpt_manual",
            "programmatic", "existing")

#: What each channel can actually do in this checkout.
CHANNEL_STATUS = {
    "minimax": {"callable": True, "paid": True,
                "note": "scripts/generate_image.py; subscription billing, the existing guard and #259 lease"},
    "codex": {"callable": False, "paid": False,
              "note": "external coding-agent tool; not an API in this repository"},
    "chatgpt_manual": {"callable": False, "paid": False,
                       "note": "owner generates in the web product and imports the file"},
    "programmatic": {"callable": True, "paid": False,
                     "note": "deterministic local drawing (Pillow); cover/diagram only"},
    "existing": {"callable": True, "paid": False,
                 "note": "reuse a reviewed real screenshot or asset"},
}


class ImagePlanError(ValueError):
    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


def _read(path: Path) -> Dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ImagePlanError("INPUT_UNREADABLE", str(exc)) from None
    if not isinstance(data, dict):
        raise ImagePlanError("INPUT_INVALID", "graphic-input.json must be an object")
    return data


def manual_prompt(item: Dict[str, Any]) -> str:
    """A copyable prompt for the ChatGPT web route, in the operator's language."""
    purpose = str(item.get("purpose") or "正文配图").strip()
    ratio = str(item.get("ratio") or "16:9").strip()
    content = str(item.get("content") or "").strip()
    style = str(item.get("style") or "简洁、现代、克制的编辑设计感；留白充足；不要荧光绿、廉价科技渐变、拥挤信息图").strip()
    text = str(item.get("text") or "无文字").strip()
    avoid = item.get("avoid") or []
    avoid_line = "；".join(str(value) for value in avoid) or "真实人物肖像、品牌 Logo、伪造的截图或数据"
    return (
        f"用途：{purpose}\n"
        f"画面：{content}\n"
        f"风格：{style}\n"
        f"比例：{ratio}\n"
        f"文字：{text}\n"
        f"禁止：{avoid_line}\n"
        "要求：说明性配图，不代表任何实测结果；生成后人工检查中文、可读性与版权，再导入项目。"
    )


def plan(project: Path) -> Dict[str, Any]:
    """Describe the chosen channel and the prompts the owner needs to run it."""
    project = Path(project)
    data = _read(project / "graphic-input.json")
    channel = str(data.get("image_channel") or "undecided").strip()
    if channel not in CHANNELS:
        raise ImagePlanError(
            "IMAGE_CHANNEL_UNKNOWN",
            f"{channel!r} is not one of {', '.join(CHANNELS)}")
    items = data.get("image_plan")
    items = items if isinstance(items, list) else []
    prompts: List[Dict[str, Any]] = []
    if channel == "chatgpt_manual":
        prompts = [{"id": f"IMG{index}", "prompt": manual_prompt(item)}
                   for index, item in enumerate(items, start=1)
                   if isinstance(item, dict)]
    return {
        "schema": PLAN_SCHEMA,
        "project": project.name,
        "channel": channel,
        "channel_status": CHANNEL_STATUS.get(channel, {}),
        "declared_images": len(data.get("images") or []),
        "image_plan_items": len(items),
        "prompts": prompts,
        "provider_authorized": False,
        "next_action": (
            "use image_task.py --plan for the current task; ask only if its grant is missing"
            if channel == "undecided"
            else "reuse the current image_task grant/receipt or a reviewed local asset; add ALT, rights and AIGC"),
        "production_ready": False,
        "publish_authorized": False,
    }
