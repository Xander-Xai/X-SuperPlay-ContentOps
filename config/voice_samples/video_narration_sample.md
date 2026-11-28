# 创始人实测口播声线样本（Few-shot 锚点）

> 用法：可将历史最满意的 1–3 篇实测口播直接替换到下方正文。`scripts/lint_copy.py` 会校验短句断句（<=28 字）、禁用 AI 套话，并将 `[CUE: ...]` 编译为 `timeline.json`。

[CUE: highlight 实测] 今天实测一个真实踩坑。
宿主机两百多个 Skill 互相打架，怎么调都出不了片。<#0.4#>
[CUE: card 收敛 | metric_zoom | 19 个白名单 Skill]
我直接做激进减法，把渲染彻底收敛成 HyperFrames 单一引擎。<#0.4#>
[CUE: pip 词级时间戳 | 词级对齐实测] 再接上 MiniMax 克隆音色，用毫秒级词时间戳反推画面切换。<#0.4#>
[CUE: highlight 全绿] 看右下角终端截图，Doctor 直接全绿通过，现在就能稳定渲染成片。
