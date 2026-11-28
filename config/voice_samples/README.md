# 创始人声线样本与去 AI 味锚定目录

本目录存放创始人真实通过的高满意文案模板与去 AI 味规则配置，作为后续脚本改写、审校与语音合成前的确定性锚点。

## 文件说明

- [video_narration_sample.md](video_narration_sample.md)：短视频口播样本模板（含 `<#0.4#>` 停顿标签与 `[CUE: pip|card|highlight 目标词]` 视觉指令）。
- [graphic_post_sample.md](graphic_post_sample.md)：公众号 / 小红书 / X 图文样本模板（结构克制、事实可溯源、无空洞套话）。
- [ai_cliche_rules.json](ai_cliche_rules.json)：`scripts/lint_copy.py` 读取的确定性去 AI 味黑名单与节奏阈值配置。

## 口播标记规范

1. **短句断行**：每行一句口播，单句无断句连续长度不超过 **28** 个中文字符单元。
2. **停顿标签**：允许透传 MiniMax `<#0.4#>`（范围 `0.1`–`3.0` 秒）控制呼吸停顿。
3. **视觉指令**：使用 `[CUE: pip 目标词]`、`[CUE: card 目标词]`、`[CUE: highlight 目标词]`（可带 `| 标签 | 素材路径` 参数），由 `scripts/lint_copy.py` 直接编译为 `timeline.json`，禁止手写散装 JSON。
