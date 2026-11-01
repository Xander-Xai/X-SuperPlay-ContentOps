# 事实驱动的 ContentOps 执行适配

> 日期：2026-09-29  
> 状态：位于 `main` 时生效；branch / PR 中仅为 Proposed Change。  
> 上位方法：`Xander-Xai/X-SuperPlay-OPC-Blueprint/00-Governance/Evidence-Driven-Engineering-and-Learning-Loop.md`。  
> 本文件只定义 `WS-008` 的角色化适配，不创建第二套 OPC Business Source of Truth。

## 1. 本仓如何理解“学中干、干中学”

对 ContentOps 来说，学习不能停在“看了平台规则、研究了爆款、收集了选题”；执行也不能停在“发了一条内容”。

统一使用：

```text
真实来源 / 用户问题 / 平台事实
→ 明确要验证的问题
→ 拆成可观察变量
→ 提出内容或分发假设
→ 做最小内容实验
→ 收集真实发布与指标回执
→ 判断 Winner / Loser / Unknown
→ 复盘原因与限制
→ 沉淀 Source / Adapter / Template / SOP
→ 下一轮实验
```

## 2. 四类信息必须分开

每个重要内容实验应区分：

- **事实**：公开来源、平台官方规则、真实发布回执、真实指标、真实评论/私信中的脱敏信号；
- **未知**：算法真实权重、尚未核验的账号资格、无法确认的用户动机等；
- **假设**：某主题、包装、Hook、平台适配或 CTA 可能改善某个指标；
- **决策**：基于当前证据继续、降频、重包装、停止或进入 Problem / MVP 验证。

不得把“博主说有效”“某条爆了”“模型认为会火”直接升级为事实。

## 3. 最小实验而不是一次性大制作

优先验证最关键的不确定性：

```text
Baseline
→ 单一主要假设
→ 最小可发布内容
→ 预定义观察窗口
→ 指标 / 需求信号
→ 决策
```

一个实验至少提前说明：

```yaml
question:
known_facts: []
hypothesis:
primary_variable:
baseline:
observation_window:
success_signal:
failure_or_stop_signal:
required_receipts: []
next_decision:
```

已有 `Source Artifact`、`Content Experiment`、`Platform Adapter` 和 `Metric Snapshot` 模板继续作为实现载体，不额外制造平行数据结构。

## 4. 发布不等于实验完成

永久保持：

```text
Published != Validated
Views != Validated Demand
Comment / DM != Paid Demand
Content Activity != Commercial Progress
```

内容发布后还需要：

1. 保存真实发布回执；
2. 按既有窗口回收指标；
3. 区分 Reach、Engagement、Qualified Signal 与 Commercial Signal；
4. 记录失败、异常、平台限制和人工成本；
5. 给出下一步明确决策，而不是只写“继续观察”。

## 5. 对结果负责的 ContentOps Definition of Done

单次内容实验的最低完成条件：

- 来源与版权/披露边界已检查；
- 假设与目标变量在发布前明确；
- 发布结果有真实回执，失败发布也按失败记录；
- 至少完成预定的一个指标观察窗口；
- 指标与需求型信号没有混为一谈；
- 结论为 `winner / loser / repackage / retire / unknown` 中可解释的一种；
- 对 `unknown` 明确缺什么证据；
- 下一轮只保留能降低关键不确定性的动作；
- 有价值的经验进入现有 Playbook / Template / Research，而不是复制一份新方法论文档。

## 6. 研究学习的输出要求

平台研究或内容学习不以“读完”为完成标准。至少形成一个可消费资产：

- 更新的平台机制来源记录；
- 一个可执行 Content Experiment；
- 一个 Platform Adapter 修正；
- 一个可复用 Hook / Packaging 模式及其证据边界；
- 一个失败模式；
- 一个明确的 Problem Signal；
- 一个应停止继续投入的结论。

如果学习没有改变任何执行、判断或资产，应留在 Inbox / Backlog，而不是膨胀 Active Knowledge。

## 7. 与 OPC 的边界

`WS-008` 可以输出内容实验事实和市场信号，但不能自行宣布：

- Opportunity 已被 OPC 接纳；
- 用户需求已验证；
- Offer 已解锁；
- Payment / Revenue 已发生；
- Productization 已成立；
- Stage 已迁移。

这些状态继续回到 `X-SuperPlay-OPC-Blueprint` 的既有 Evidence / Operating Data / Review 链路处理。

## 8. 一句话执行准则

> **每一条内容都尽量回答一个真实问题；每一次发布都留下回执；每一个结论都能回指证据；每一轮学习都沉淀成下一次更低成本、更高确定性的执行资产。**
