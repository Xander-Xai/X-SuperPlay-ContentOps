"""Local Lucide SVG icon resolver shared by HyperFrames and Manim scenes."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[3]
ICONS_DIR = ROOT / "assets" / "icons"

_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9\-]{0,48}$")
_COMMENT_RE = re.compile(r"<!--.*?-->\s*", re.DOTALL)

_KEYWORD_ICON_MAP = (
    (("显存", "vram", "hbm", "memory", "内存", "记忆"), "memory-stick"),
    (("缓存", "kv cache", "kv", "cache", "数据库", "读表", "建表", "database"), "database"),
    (("算力", "prefill", "gpu", "cpu", "投影", "计算"), "cpu"),
    (("瓶颈", "代价", "重算", "冗余", "报错", "失败", "坑", "死循环", "warning", "error"), "alert-triangle"),
    (("权衡", "平衡", "对比", "tradeoff", "scale"), "scale"),
    (("循环", "react", "loop", "重试", "迭代", "repeat"), "repeat"),
    (("工作流", "流水线", "workflow", "pipeline", "状态机"), "workflow"),
    (("终端", "命令行", "terminal", "cli", "bash"), "terminal"),
    (("代码", "源码", "code", "git"), "code-2"),
    (("分支", "路由", "router", "branch"), "git-branch"),
    (("搜索", "检索", "rag", "search", "query", "查询"), "search"),
    (("提速", "加速", "缩减", "效率", "zap", "快"), "zap"),
    (("层级", "架构", "layers", "模块"), "layers"),
    (("文档", "笔记", "file", "prompt", "提示词"), "file-text"),
    (("智能体", "agent", "bot"), "bot"),
    (("大脑", "模型", "llm", "transformer", "attention"), "brain"),
    (("通过", "成功", "锁定", "check", "对齐"), "check-circle-2"),
)


def list_available_icons() -> list[str]:
    """Return sorted icon names available under ``assets/icons/``."""
    if not ICONS_DIR.is_dir():
        return []
    return sorted(p.stem for p in ICONS_DIR.glob("*.svg"))


def resolve_icon_path(icon_name: str, *, icons_dir: Optional[Path] = None) -> Optional[Path]:
    """Resolve ``icon_name`` to an existing SVG path inside ``assets/icons/``."""
    clean = str(icon_name or "").strip().lower().replace("_", "-")
    if not _NAME_RE.fullmatch(clean):
        return None
    base = icons_dir or ICONS_DIR
    cand = (base / f"{clean}.svg").resolve()
    try:
        cand.relative_to(base.resolve())
    except ValueError:
        return None
    return cand if cand.is_file() else None


def infer_icon_for_text(text: str, *, fallback: str = "layers") -> str:
    """Deterministically infer a clean Lucide icon name from Chinese/English technical copy."""
    low = str(text or "").strip().lower()
    if low:
        for keywords, icon in _KEYWORD_ICON_MAP:
            if any(kw in low for kw in keywords):
                if resolve_icon_path(icon) is not None:
                    return icon
    return fallback if resolve_icon_path(fallback) is not None else "cpu"


def resolve_icon_svg(
    icon_name: str,
    color: str = "currentColor",
    *,
    size: int = 24,
    stroke_width: float = 2.0,
    icons_dir: Optional[Path] = None,
    fallback: str = "layers",
) -> str:
    """Return clean inline ``<svg>...</svg>`` markup styled with ``color`` and ``size``."""
    path = resolve_icon_path(icon_name, icons_dir=icons_dir)
    if path is None and fallback:
        path = resolve_icon_path(fallback, icons_dir=icons_dir)
    if path is None:
        raise FileNotFoundError(f"SVG icon not found: {icon_name!r}")

    raw = path.read_text(encoding="utf-8")
    svg = _COMMENT_RE.sub("", raw, count=1).strip()
    px = max(8, int(size))
    sw = f"{float(stroke_width):g}"
    safe_color = str(color or "currentColor").strip()
    svg = re.sub(r'\bwidth="[^"]*"', f'width="{px}"', svg, count=1)
    svg = re.sub(r'\bheight="[^"]*"', f'height="{px}"', svg, count=1)
    svg = re.sub(r'\bstroke="[^"]*"', f'stroke="{safe_color}"', svg, count=1)
    svg = re.sub(r'\bstroke-width="[^"]*"', f'stroke-width="{sw}"', svg, count=1)
    return svg
