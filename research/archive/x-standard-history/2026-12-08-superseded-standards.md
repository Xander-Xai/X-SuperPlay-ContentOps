---
status: superseded
superseded_by: projects/x-growth-en/README.md + config/accounts/x-superplay-english.json (experiment_targets)
historical_context: V1.2/V1.3/V1.4 X cadence and format history; retained only so old numbers are never mistaken for current policy.
---

# X 标准历史（已废弃，仅供追溯）

> **不要按本文件执行。** 当前唯一标准是
> [`projects/x-growth-en/README.md`](../../../projects/x-growth-en/README.md)
> 与账号 DNA 的 `experiment_targets`。本文件只回答“以前的数字是什么、为什么被替换”。

## 当前标准（V2.0-R1，2026-12-07）

- 约 2 条原创/天，起始 0–3 区间，可跳过。
- 约 25 分钟互动/天（参考 5–15，当前配置参考上限 20）。
- 全部人工时间 ≤120 分钟/天（唯一硬预算）。
- 单一双语账号，不设固定中英比例；`MANUAL_ONLY`。
- 默认 `post_format=text`；`image` 才需要真实 1600×900 + ALT。
- 奖励主线必须由本人提供实质原创输入；AI 只做检索、核查、建议与编辑反馈。

## 已废弃的 V1.4（2026-11-14，PR #234 取代）

- 每日 160 条人工回复：A=40（inspiration_broad）、B=40（inspiration_ai）、C=80（timeline_ai）；即 A40 / B40 / C80。
- 每日 24 条原创：中文 20 + 英文 4（zh20 / en4）。
- 每周 168 条原创（`original_posts_per_week: [168, 168]`）。
- 这些是“质量条件下的挑战目标”，不是平台许可；实际从未形成可执行的每日产能。
- 被取代原因：与 X 真实性规则冲突、人工审核成本不可承受、把工程指标当成发布成果。

## 已废弃的 V1.3（2026-11 上旬）

- 每日 32 条回复、2 条原创、50–65 分钟互动预算。
- 被 V1.4 取代，随后整体被 V2.0-R1 废弃。

## 已废弃的 V1.2（2026-10 下旬）

- 每日 100 条回复（A25/B25/C50）。
- 每日 10 条原创（zh6/en4），每周 70 条。
- 被 V1.3 取代。

## 已废弃的格式规则

- `default_post_format: image` 曾作为账号默认，要求每条原创都配 1600×900 卡片与 ALT。
- V2.0-R1 改为默认 `text`；图片只在真实增加信息且权利、ALT、人审都齐备时使用。

## 仍然现行、不要误删的门槛

以下不是旧标准，属于当前 V2.0-R1 的单条门禁，保留在 README 与账号 DNA：

- 280 加权字符、前 160 字符钩子、最多 3 段。
- `post_format=text|image` 与 1600×900 图片要求（仅 image）。
- 技术/新闻 ≥24/30 且 novelty/evidence/mechanism ≥4；泛兴趣/短帖 ≥20/30 且 novelty/evidence ≥4。
- P0–P3 proof grade、四恢复字段、真实 status URL、空值不等于 0。
