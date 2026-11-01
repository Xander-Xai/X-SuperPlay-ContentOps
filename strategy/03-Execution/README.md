# Execution Index

本目录是 `WS-008 / self_media_strategy_and_distribution_intelligence` 的执行入口。执行文件必须服务于真实发布、可归因学习和 Founder 工时约束，不把内部工作量当成商业进展。

## 上游共享内容架构

执行层不再从平台各自重新组织 Source。统一先消费：

- [Content Kernel 与 Content Bundle 架构](../01-Strategy/Content-Kernel-and-Bundle-Architecture-V1.md)：定义 `Source → Account Treatment → Content Bundle → Platform Adapter → Execution Repo`；
- [`content-bundle.yaml`](../90-Templates/content-bundle.yaml)：跨账号、跨平台母资产记录模板。

永久保持：`Content Bundle != Published Content`，平台执行仓仍拥有真实生产产物、门禁与发布回执。

## 当前执行主线

1. [自媒体三生产线与预算门槛](Self-Media-Production-Lanes-and-Budget-Gates.md)
   - `Baseline / RUN`：两账号各 2 条/周，合计 4 条/周；优先恢复稳定发布。
   - `Enhanced / GROW`：只给已验证或高价值内容增加生成媒体、数字人和复杂剪辑。
   - `Experimental / EXPERIMENT`：网页端、新模型、新 Provider、新自动化先做有边界实验，不得阻塞 Baseline。
   - 总目标：在质量、现金和 Founder 时间边界内最大化 `Published Videos / Founder Hour`。
2. [ContentOps 42 天增长 Sprint](ContentOps-42-Day-Growth-Sprint.md)
   - 验证 Topic Cluster × Packaging、Qualified Signal、平台适配和 Founder 成本。
3. [30 / 60 / 90 天验证计划](30-60-90-Day-Validation-Plan.md)
   - 从内容方向验证进入重复 Problem，再进入 Concierge MVP / 付费验证。
4. [平台运行矩阵](Platform-Operating-Matrix.md)
   - 定义 Active / Derived / Experiment / Infrastructure 平台状态。
5. [平台级 Playbook](Platforms/README.md)
   - 各平台原生表达、发布和反馈执行。
6. [AI 文本 / 生图 / 生视频成本快照 — 2026-09-30](../04-Research/Self-Media-AI-Media-Cost-Snapshot-20260930.md)
   - 保存 DeepSeek 与 Google 官方 API 的日期化价格证据，用于解释为什么普通文本 token 不是当前主要成本中心，而生成视频秒数、重跑与 Founder 人工才需要严格预算 Gate。
   - 该文件是 Research Evidence，不是长期 Provider Runtime 合同；采购前必须重新核验官方价格与实际账户权益。

## 本阶段可直接开始的闭环

- [ContentOps 全生命周期最小运营手册](ContentOps-Lifecycle-Operations-Runbook.md)：X 人工发布/互动、数据快照、周度诊断、14天验收和自动化权限门禁。是现有42天 Sprint 的执行补充，不另外设工作量配额。

## 生产与增长的关系

```text
1–2 Source Artifacts / week
→ Account Treatment
→ Content Bundle
→ Baseline production
→ 4 stable video outputs / week across two accounts
→ publish receipts + T+2H/T+24H/T+72H/T+7D metrics
→ ContentOps learning
→ Winner / Repackage / Retire
→ Qualified Signal
→ OPC business evidence mapping
```

`4 条视频 / 周` 是当前视频生产恢复阶段的容量保护规则，不等于 4 次完整研究，也不意味着每个平台都必须机械发布相同内容。

## 运行边界

```text
Baseline on track
→ Enhanced / Experimental capacity allowed

Baseline blocked
→ fix measured production bottleneck first
```

新工具或 Provider 只有在重复可用、验收稳定，并实测降低 Founder Minutes 或提高质量/吞吐后，才可晋级生产路径。

## 跨仓库关系

- Business Source of Truth：`Xander-Xai/X-SuperPlay-OPC-Blueprint`
- WS-008 Implementation Source of Truth：本仓库
- 抖音视频生产实现：`Xander-Xai/douyin-1024`
- 生成式创作能力输入：`WS-006 / X-SuperPlay-GenAI-Creation-Playbook`

具体 Authority 与 reciprocal mapping 见仓库根目录 `OPC-LINK.yaml`。
