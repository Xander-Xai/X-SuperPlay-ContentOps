"""Shared topic classification and retained-slot cue timing helpers.

After ADR-031 the legacy M5 Huashu auto shot planner (``build_auto_plan``) is
retired: the unified HyperFrames v2 chain renders scenes natively. The pure
utilities kept here are still used by retained code and tests:

- ``_topic_kind`` / ``_labelled_steps`` classify a spoken line and derive
  process labels for the source-anchor rebuild script;
- ``fit_cues_to_retained_slot`` bounds motion cue starts to frames that
  survive the final trim (an engineering visibility contract, not a score).
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Sequence


class MotionPlanError(ValueError):
    """The account or narration cannot be rendered without guessing visuals."""


def _topic_kind(text: str) -> str:
    folded = str(text or "").casefold()
    if re.search(r"rag|检索|召回|retriev|rank|排序|融合|rrf", folded):
        return "retrieval"
    if re.search(r"agent|智能体|状态|工具调用|tool call", folded):
        return "agent"
    if re.search(r"mcp|协议|接口|api|服务端|client|server", folded):
        return "protocol"
    if re.search(r"源码|代码|code|仓库|github|实现|函数|配置|easel|runtime|release|version|pinned|verified|checkout", folded):
        return "code"
    if re.search(r"数据|指标|数值|增长|性能|延迟|吞吐|metric", folded):
        return "metric"
    # Model-training / adaptation topics are classified from the spoken
    # line's semantics, not from the visual form of the asset (a verbatim
    # excerpt card, a screenshot or a vector).
    if re.search(r"证据|声明|收据|工作流|人工审核|复核|门禁|链路|审批|"
                 r"receipt|workflow|gate", folded):
        return "workflow"
    if re.search(
            r"sft|qlora|lora|微调|量化|低秩|显存|参数|模型|训练|推理|rlhf|"
            r"nf4|4-bit|4bit|transformer|adapter|注意力|梯度|checkpoint|"
            r"蒸馏|对齐|监督|预训练|batch|epoch", folded):
        return "model"
    return "unsupported"


def _labelled_steps(kind: str, text: str) -> List[tuple[str, str]]:
    """Process labels a whiteboard shot can draw, derived from the spoken line."""
    if kind == "retrieval":
        lexical = "BM25 召回" if re.search(r"\bbm25\b", text, re.I) else "词项召回"
        semantic = "向量召回" if "向量" in text or "vector" in text.lower() else "语义召回"
        final = "重排候选" if re.search(r"重排|rerank", text, re.I) else "候选汇合"
        return [(lexical, "doc"), (semantic, "target"), (final, "stack")]
    if kind == "agent":
        return [("Agent 状态", "person"), ("调用工具", "screen"), ("结果返回", "check")]
    if kind == "protocol":
        return [("客户端", "screen"), ("协议边界", "network"), ("服务端工具", "gear")]
    if kind == "metric":
        return [("来源指标", "chart"), ("对照口径", "target"), ("结论一条", "check")]
    if kind == "model":
        return [("预训练主干", "gear"), ("低秩适配器", "stack"),
                ("量化与显存", "chart")]
    if kind == "workflow":
        return [("真实来源", "doc"), ("人工复核", "check"), ("收据留痕", "stack")]
    return [("真实代码", "screen"), ("配置入口", "gear"), ("运行结果", "check")]


def fit_cues_to_retained_slot(cues: Sequence[Mapping[str, Any]], retained: float, *, fps: int
                              ) -> tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Bound event starts to frames that survive the final trim.

    This is an engineering visibility contract, not a reading/pedagogy score.
    Explicitly simultaneous events remain simultaneous, but distinct events
    may not be compressed into the same displayed frame.
    """
    import math

    if (not isinstance(retained, (int, float)) or not math.isfinite(retained)
            or not isinstance(fps, int) or fps <= 0 or retained < 1 / fps or not cues):
        raise MotionPlanError("AUTO_MOTION_RETAINED_TIMING_INVALID: no visible output frame")
    try:
        starts = [float(cue["at"]) for cue in cues]
        if any(not math.isfinite(value) or value < 0 for value in starts):
            raise ValueError()
    except (KeyError, TypeError, ValueError, OverflowError):
        raise MotionPlanError("AUTO_MOTION_RETAINED_TIMING_INVALID: invalid cue time") from None
    frames = math.floor(retained * fps + 1e-9)
    # Preserve the existing 0.1s minimum event-start buffer, where the slot
    # allows it, and never schedule beyond the last complete retained frame.
    limit = min(max(0.0, retained - 0.1), (frames - 1) / fps)
    latest = max(starts)
    scale = min(1.0, limit / latest) if latest else 1.0
    fitted = [{**cue, "at": math.floor(value * scale * 1000 + 1e-8) / 1000}
              for cue, value in zip(cues, starts)]
    # Engines evaluate an event at the first frame at or after its time.
    frame_by_start = {a: math.ceil(b["at"] * fps - 1e-8)
                      for a, b in zip(starts, fitted)}
    if (len(set(frame_by_start.values())) != len(frame_by_start)
            or any(frame >= frames for frame in frame_by_start.values())):
        raise MotionPlanError("AUTO_MOTION_RETAINED_TIMING_INVALID: distinct actions "
                              "collapse or fall outside the retained slot; split or simplify the shot")
    return fitted, {"latest_cue_start_s": max(cue["at"] for cue in fitted),
                    "retained_complete_frames": frames,
                    "cue_scale": round(scale, 6),
                    "semantic_completion_verified": False}
