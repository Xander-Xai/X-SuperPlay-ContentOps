# 抖音执行 Playbook

> 状态：`Active`  
> 主任务：陌生人发现、Hook 测试、结果/冲突型选题验证。

## 1. 进入条件

优先进入抖音的 Source Artifact：

- 有强视觉结果、前后对比或真实 Demo；
- 能在前几秒明确表达结果、冲突或反常识；
- AI 新能力、真实工作挑战、硬件极限、Agent 对比、GitHub 真跑、商业实验；
- 不需要长篇背景才能理解核心价值。

## 2. 原生结构

```text
结果 / 冲突 / 反常识
→ 真实 Demo / Evidence
→ 一条核心结论
→ 一个具体 CTA / 问题
```

禁止用“大家好，今天给大家介绍……”作为默认开头；不承担完整教学，深度解释路由到 B站/公众号/CSDN。

## 3. 实验变量

每次主要只改 1–2 个：

- `hook_type`: result | conflict | question
- 首屏文字；
- 首个 Demo 画面；
- 时长；
- CTA。

## 4. 指标

至少记录 `T+2H / T+24H / T+72H / T+7D`：

- views / reach（可得时）；
- watch time / retention / completion（可得时）；
- share；
- profile visit；
- follow；
- qualified comment；
- DM / artifact request。

## 5. 决策

- 高 Reach + 高 Signal → `EXPLOIT`，形成系列；
- 低 Reach + 高 Signal → `REPACKAGE`，先改 Hook/首屏，不砍 Topic；
- 高 Reach + 低 Signal → `ACQUISITION_ONLY`；
- 低 Reach + 低 Signal + 高成本 → `RETIRE`。

## 6. 发布门禁

发布前核验平台当前 AI 标识、商业内容、版权、账号资格与自动化规则。非官方浏览器自动化只作为受控发布助手，必须保留人工批准与发布回执。

## 7. 证据入口

机制与官方来源索引：`04-Research/Platform-Mechanism-Source-Registry.md`。