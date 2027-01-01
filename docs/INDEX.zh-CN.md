---
translation_of: docs/INDEX.md
language: zh-CN
translation_status: synced
---

# 文档索引

[English](INDEX.md) | [简体中文](INDEX.zh-CN.md)

> 按要解决的问题查找文档。各类信息的维护归属见[文档治理](DOC-SYNC.zh-CN.md#文档归属与生命周期)。**现行（Active）** 分区描述今天实际运行的内容；**提案** 还不是契约；**归档（Archive）** 是带日期的历史记录，绝不代表当前能力。

## 现行 — 创作者快速入门

1. [README.md](../README.md) — 仓库入口
2. [创作者上手指南](GETTING-STARTED.zh-CN.md)（[English](GETTING-STARTED.md)） — 从 0 到 1 五步闭环、故障自救 SOP 与 Owner 交接清单
3. [当前状态](CURRENT-STATE.zh-CN.md) — 当前能力、验收边界与核验依据
4. [ARCHITECTURE.md](ARCHITECTURE.md) — 系统边界
5. [PRD.md](PRD.md) — 产品需求
6. [RUNBOOK.md](RUNBOOK.md) — 可执行命令
7. [开放任务](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues) · [Pull requests](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pulls) — 当前任务与评审状态
8. [QUALITY-STANDARD.md](QUALITY-STANDARD.md) — 质量门控
9. [TEST-PLAN.md](TEST-PLAN.md) — 测试策略
10. [GLOSSARY.md](GLOSSARY.md) — 高频术语表，覆盖双线与运营概念

## 现行 — 生产契约

- [SOURCE-ARTIFACT-CONTRACT.md](SOURCE-ARTIFACT-CONTRACT.md)
- [MEDIA-PROVIDER-CONTRACT.md](MEDIA-PROVIDER-CONTRACT.md)
- [平台集成状态](PLATFORM-INTEGRATION-STATUS.zh-CN.md) — 平台能力、配置状态与接入阻碍
- [EASEL-CAPABILITY-INVENTORY.md](EASEL-CAPABILITY-INVENTORY.md) —— Easel 能力盘点：上游已声明 / 已接入 / 已执行 / 允许生产
- [PLATFORM-ADAPTER-CONTRACT.md](PLATFORM-ADAPTER-CONTRACT.md) —— 交付层适配器接口；不建第二套注册表，不建第二套生产引擎
- [STORAGE-DELIVERY.md](STORAGE-DELIVERY.md) —— 交付产物存储目的地（本地 / 飞书 / Google Drive / 百度网盘）、敏感级别与覆盖策略、回执；云端真实传输 NOT_RUN
- [CONTENT-LIFECYCLE-STAGES.md](CONTENT-LIFECYCLE-STAGES.md) —— 有序生命周期阶段、归属、当前状态与回执
- [PRECOPY-RESEARCH.md](PRECOPY-RESEARCH.md) —— 写文案前的强制预研门禁：绑定 router 的 intent、项目通读、权威信源、大纲、证据清单、边界声明与具名批准
- [OSS 能力接口](OSS-CAPABILITY-INTERFACES.zh-CN.md) — 只读 OSS Phase 1 交付物、7 个 Phase 2 默认关闭扩展接口、许可边界与 `contentops.py` 子命令
- [ASR-BACKCHECK.md](ASR-BACKCHECK.md) —— 旁白 ASR 门禁：可以报告问题，但永远不能批准视频
- [MOTION-WORKFLOW-SPEC.md](MOTION-WORKFLOW-SPEC.md) —— 双账号视频工作流契约：样片门、动效交接、真实素材时长、路由 → M5
- [HyperFrames 时间轴创作指引](MOTION-AUTHORING-HYPERFRAMES.md) / [Remotion React 片段指引](MOTION-AUTHORING-REMOTION.md)：按需只读参考，不授予执行权。
- [adr/ADR-008-media-use-adapter.md](adr/ADR-008-media-use-adapter.md) — HyperFrames `media-use` 集成：固定版本适配器，不复制上游
- [CROSS-REPO-INTEGRATION.md](CROSS-REPO-INTEGRATION.md)

## 现行 — 战略与账号定位（`strategy/`）

> 原 `X-SuperPlay-Strategy` 已完整合入本仓 `strategy/` 目录。一致性由 `tests/test_strategy_sync.py`（已接入 `scripts/dev_check.py` 与 CI）自动校验。

- [strategy/README.md](../strategy/README.md) — WS-008 内容到创业 OS 总览与导航
- [长期主义与平台合规原则](../strategy/01-Strategy/Sustainable-Creation-and-Platform-Compliance-20261113.md) — 全平台长期经营原则与合规底线
- [X SOP V2.0-R1](../strategy/01-Strategy/X-Original-Content-Rewards-Growth-V1.md) — X 唯一权威策略与 §14a Personal Agent 机制
- [账号定位：1024（Explore）](../strategy/02-Accounts/X-SuperPlay-1024.md) · [未来智能（Build）](../strategy/02-Accounts/X-SuperPlay-Future-Intelligence.md)
- [平台运行矩阵](../strategy/03-Execution/Platform-Operating-Matrix.md) · [20 平台机器清单](../strategy/03-Execution/Platform-Portfolio-Canonical-20261025.yaml) · [执行路由注册表](../strategy/03-Execution/Platform-Repository-Registry.yaml)
- [旧仓归档](../strategy/00-Governance/legacy-archive/README.md) — 原独立 Strategy 仓保留的 Issue `#19`/`#27` 与未合并 PR diff

## 现行 — X 与平台运营

- [X-LOCAL-LEARNING-LOOP.md](X-LOCAL-LEARNING-LOOP.md) — X 本地运营唯一执行手册（V2.0-R1，2026-12-07）：本地指标导入、人工复核，不创设新配额或发布权限
- [X-DISCUSSION-CANDIDATES.md](X-DISCUSSION-CANDIDATES.md) — 本地人工打分的热帖/灵感候选；不访问 X 网络
- [X-AGENT-RUNBOOK.md](X-AGENT-RUNBOOK.md) — X Personal Agent 机制映射（入口为 `x_deliver.py` / `x_post.py` / `x_daily.py`；长文兄弟记录为 `x_longform.py`）；不记录实例
- [Interaction V1](../skills/x-organic-growth-operator/references/interaction-v1.md) — X 互动的权威筛选参考（REPLY_DRAFT / OBSERVE / SKIP、默认一条草稿、MANUAL_ONLY）；由宿主加载的 Skill 位于 [skills/x-organic-growth-operator/](../skills/x-organic-growth-operator/SKILL.md) 与 [skills/x-high-engagement-copywriter/](../skills/x-high-engagement-copywriter/SKILL.md)
- [PLATFORM-LOCAL-LEARNING-LOOP.md](PLATFORM-LOCAL-LEARNING-LOOP.md) — 跨平台本地反馈闭环（仅本地试点；未导入真实指标）
- [METRICS-REVIEW.md](METRICS-REVIEW.md) — 发布后人工导入指标；不登录、不抓取、不估算
- [EDITORIAL-OPS.md](EDITORIAL-OPS.md) — 本地运营策划与公开学习/构建成果接入口径
- [头条号 1024 交付记录](TOUTIAO-1024-DELIVERY.md) — 账号专项排查记录，现行授权和验收查平台交付 Spec

## 现行 — 交付与验收

- [SPEC-PLATFORM-DELIVERY-AUTOMATION.md](SPEC-PLATFORM-DELIVERY-AUTOMATION.md) — Spec v1.0 现行契约：七个图文入口、简报/回执/账号锁，以及基于规则的 GitHub 治理
- [SPEC-GRAPHIC-7PLATFORM-REMEDIATION.md](SPEC-GRAPHIC-7PLATFORM-REMEDIATION.md) — 七平台图文工作流整改 Spec、验收标准（AC-01~AC-14）与进度台账
- [DUAL-LINE-PLATFORM-MATRIX.md](DUAL-LINE-PLATFORM-MATRIX.md) — 双线一页式架构导航：共用底座与图文 7 平台 / 视频 6 平台各自必须定制的差异
- [视频实跑验收](REAL-DELIVERY-ACCEPTANCE.md) — #199 双账号原生视频验收流程与证据
- [PRD-RECORDING-TO-PLATFORM.md](PRD-RECORDING-TO-PLATFORM.md)（[EN](PRD-RECORDING-TO-PLATFORM.en.md)）— 录屏优先交付：手动录屏成为证据、双账号分叉、平台变体、发布分级 —— **R1 已落地，R2–R4 未开始**
- [PRD-ANIMATION-SKILLS-INTEGRATION.md](PRD-ANIMATION-SKILLS-INTEGRATION.md)（[EN](PRD-ANIMATION-SKILLS-INTEGRATION.en.md)）—— 历史多后端短镜头 PRD（现仅保留 Remotion clip 后端；Manim、Motion Canvas 与 Huashu 按 ADR-030 退役移除）
- [统一视频主链与路由收敛](adr/ADR-031-single-video-master-chain.md)

## 现行 — 上游

- [UPSTREAM-EASEL.md](UPSTREAM-EASEL.md) — Easel 固定版本策略
- [TrendRadar 锁文件](../runtime/trendradar.lock.json) — 固定的上游版本

## 已批准的栏目规划

- [双账号六栏目视频制作方案](VIDEO-EDITORIAL-PRODUCTION-PLAN.md) — 六个栏目的对标、建议首发形态、制作方法与验收证据。工作流实现单独评审。

## 提案与草案（尚非契约）

- [知识库与分析 Spec](SPEC-KNOWLEDGE-AND-ANALYTICS.md) — 已发布资产归档、可移植 Markdown 与衍生分析
- [AI 内容运营计划](PLAN-AI-CONTENT-OPS.md) — 外部对标与制作到运营的分期验收
- [Easel 工作台接入 PRD](PRD-EASEL-V030-FOUNDATION.md)（[EN](PRD-EASEL-V030-FOUNDATION.en.md)）— 工作台采用与审批边界
- [海外渠道候选](OVERSEAS-CHANNEL-CANDIDATES-20261111.md) — 海外渠道研究
- [动效交接草案](motion-asset-handoff-draft.md) · [动效素材权利台账](motion-source-rights-ledger-20261102.md) — 交接草案与待清权记录

## 治理

- [DEVELOPMENT-STANDARD.md](DEVELOPMENT-STANDARD.md) — 开发规则
- [FILE-PLACEMENT-POLICY.md](FILE-PLACEMENT-POLICY.md) — 文件归属规则
- [GLOSSARY.md](GLOSSARY.md) — 高频术语表
- [SKILL-REGISTRY.md](SKILL-REGISTRY.md) — Skill 发现、已声明能力、解析判定与 Doctor
- [DEFERRED-WORK.md](DEFERRED-WORK.md) — 已 descope 工作、归档位置与重开条件
- [DOC-SYNC.md](DOC-SYNC.md) — 文档保鲜：契约、触发条件、执行步骤与机器校验
- [governance/ARCHIVE-SALVAGE-LEDGER.md](governance/ARCHIVE-SALVAGE-LEDGER.md) — 归档快照与 `main` 的 path+blob 比对

## 决策

- [adr/ADR-001-easel-runtime.md](adr/ADR-001-easel-runtime.md)
- [adr/ADR-002-contentops-boundaries.md](adr/ADR-002-contentops-boundaries.md)
- [adr/ADR-003-minimax-plan-provider.md](adr/ADR-003-minimax-plan-provider.md)
- [adr/ADR-004-cross-repo-source-contract.md](adr/ADR-004-cross-repo-source-contract.md)
- [adr/ADR-005-human-approval.md](adr/ADR-005-human-approval.md)
- [adr/ADR-006-upstream-upgrade-policy.md](adr/ADR-006-upstream-upgrade-policy.md)
- [adr/ADR-007-m5-evidence-production-chain.md](adr/ADR-007-m5-evidence-production-chain.md) — ADR-007「Evidence layer in front of the existing pipeline」
- [adr/ADR-007-minimax-speech-transport.md](adr/ADR-007-minimax-speech-transport.md) — ADR-007「MiniMax M Plan speech transport」。编号由两份历史记录共用；以文件名为准，均不重新编号，已有链接继续有效
- [adr/ADR-008-media-use-adapter.md](adr/ADR-008-media-use-adapter.md)
- [adr/ADR-009-skill-execution-authorization.md](adr/ADR-009-skill-execution-authorization.md)
- [adr/ADR-010-trusted-grant-execution-gate.md](adr/ADR-010-trusted-grant-execution-gate.md)
- [adr/ADR-012-convergence-decisions.md](adr/ADR-012-convergence-decisions.md) —— 收敛决策 D1–D6（2026-11-01）。ADR-011 由未合并的 `feat/content-router` 分支预留
- [adr/ADR-013-media-use-mutating-authorization-proposal.md](adr/ADR-013-media-use-mutating-authorization-proposal.md) — **仅提案**：写操作授权与幂等性（不修改执行权限）
- [adr/ADR-014-delivery-validation-hold.md](adr/ADR-014-delivery-validation-hold.md) —— P2 扩展暂停七天（2026-11-01 → 2026-11-07），以完成第一次真实交付；已追加 Owner 限域授权（平台注册表）
- [adr/ADR-015-platform-placeholders-and-content-bundle.md](adr/ADR-015-platform-placeholders-and-content-bundle.md) —— 九平台占位、单一注册表复用、Content Bundle 消费契约与 Easel 能力边界；D1 已被 ADR-016 取代
- [adr/ADR-016-easel-host-adoption.md](adr/ADR-016-easel-host-adoption.md) —— Owner 采用固定版本 Easel 宿主，回环/只读门禁与双线 handoff
- [adr/ADR-017-coding-agent-driver.md](adr/ADR-017-coding-agent-driver.md) —— coding agent 通过固定步骤计划成为受支持的驱动方，不获得发布或批准权限
- [adr/ADR-018-governance-closeout-scope.md](adr/ADR-018-governance-closeout-scope.md) —— Apache-2.0 许可、未完成轨道 descope、X 权限保持人工、上游 watch 改为产物、零积压目标
- [adr/ADR-019-receipt-history-exposure.md](adr/ADR-019-receipt-history-exposure.md) —— 轮换 PAYG key、接受已公开的余额/voice_id/fingerprint,并继续拦截新 receipt
- [adr/ADR-020-read-only-scene-analysis-adapter.md](adr/ADR-020-read-only-scene-analysis-adapter.md) —— 可选的外部媒体分析以只读适配器形式接入：试验边界，不授予写权限
- [adr/ADR-021-stable-production-gates.md](adr/ADR-021-stable-production-gates.md) —— 唯一稳定生产入口，VIDEO 与 GRAPHIC_TEXT 各自一套失败即拒绝的门禁
- [adr/ADR-022-easel-v030-workbench-candidate.md](adr/ADR-022-easel-v030-workbench-candidate.md) —— v0.3.0 工作台保持独立候选；前端来源、只读宿主和系统隔离门禁
- [adr/ADR-023-compositor-policy.md](adr/ADR-023-compositor-policy.md) —— 合成器选型评估草稿门（已由 ADR-026 细化/取代）
- [adr/ADR-024-deliverable-storage-destinations.md](adr/ADR-024-deliverable-storage-destinations.md) —— 交付产物目的地调用各自官方工具（本地、lark-cli、rclone、bdpan）；默认 dry-run、审批门禁、回读校验、不含宿主路径的回执
- [adr/ADR-026-hyperframes-remotion-master-line.md](adr/ADR-026-hyperframes-remotion-master-line.md) —— HyperFrames 0.10.84 唯一整片渲染器，Remotion 仅作模板源，Easel 退出渲染，只吸收配方
- [adr/ADR-027-minimax-subscription-asr.md](adr/ADR-027-minimax-subscription-asr.md) —— MiniMax 订阅 `asr-1.0` 置于具名人工签批策略门禁之后
- [adr/ADR-028-easel-native-workbench.md](adr/ADR-028-easel-native-workbench.md) —— 原生上游 Easel 工作台仅限回环地址（仅工作台角色，不作渲染器）
- [adr/ADR-029-video-master-chain-capability-pin.md](adr/ADR-029-video-master-chain-capability-pin.md) —— 主链能力契约销钉、主链外配方内化与晋升前响度/容器/节奏门禁
- [adr/ADR-030-only-hyperframes-remotion-engines.md](adr/ADR-030-only-hyperframes-remotion-engines.md) —— 仅保留 HyperFrames 0.10.84 + Remotion 引擎（Easel 仅作工作台参考）；本机卸载并从仓库移除 Manim、Motion Canvas 与 Huashu 引擎

## Agent 规则

- [../AGENTS.md](../AGENTS.md) — AI Agent 执行纪律
- [agents/issue-tracker.md](agents/issue-tracker.md) — 以 `gh` 操作 GitHub Issues，作为唯一任务权威：约定、阻塞依赖、triage 与 wayfinding
- [agents/triage-labels.md](agents/triage-labels.md) — 五个规范 triage 角色与本仓库标签字符串的映射
- [agents/domain.md](agents/domain.md) — 工程 Skill 如何读取 `docs/GLOSSARY.md`、`docs/adr/` 与 `docs/CURRENT-STATE.md`

## 研究

- [../research/README.md](../research/README.md) — 研究索引和归档

## 双语政策

Tier-1 文档默认英文为原文、中文为 `.zh-CN.md` 镜像。**README 是例外（2026-11-12）：**
`README.md` 是中文原文，`README.en.md` 是英文镜像，因为本仓库的主要读者是中文用户；
**Easel v0.3.0 底座 PRD 沿用同一方向（2026-11-15）：**
`docs/PRD-EASEL-V030-FOUNDATION.md` 是中文原文，`docs/PRD-EASEL-V030-FOUNDATION.en.md`
是英文镜像，因为这份文档是给 Founder 直接执行的。两处例外都在
`scripts/check_i18n.py::ZH_PRIMARY_DOCS` 中声明；其余 Tier-1 文档保持英文原文。

`python scripts/check_i18n.py` 校验两个方向的结构一致性，
`python scripts/check_doc_freshness.py` 校验每份被跟踪文档确实对着它描述的代码核验过
（规则见 [DOC-SYNC.md](DOC-SYNC.md)）。

## 归档 — 历史记录与审计（非当前状态）

> 以下全部是带日期的历史记录，不应读作当前能力。当前运行内容以[当前状态](CURRENT-STATE.zh-CN.md)和上方现行分区为准。

- [2026-12-22 当前状态冻结快照](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/dc1620d54c11d3d20770a690f44aa6bc57a43836/docs/CURRENT-STATE.zh-CN.md) · [English](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/dc1620d54c11d3d20770a690f44aa6bc57a43836/docs/CURRENT-STATE.md) — 原始核验与回执记录，固定在已验证的提交
- [开发计划](DEVELOPMENT-PLAN.zh-CN.md) — 原生产里程碑和现行验收入口
- [收敛需求](CONVERGENCE-REQUIREMENTS-2026-11-01.md) · [M4 H3 计划](M4-H3-PLAN.md) · [M4.5 媒体收敛计划](M4.5-MEDIA-CONVERGENCE-PLAN.md) — 早期交付计划
- [Enhanced Golden](ENHANCED-GOLDEN-PLAN.md) — 2026 年 10 月 A/B/C/D 实验方案
- [M5 特征基线](m5-baseline/m5-characterization-2026-11-10.md) · [基线数据](m5-baseline/m5-characterization-2026-11-10.json) — #140 的日期基线
- [2026-11-09 架构重构审查](CONTENTOPS-ARCHITECTURE-REFACTOR-2026-11-09.zh-CN.md) — 当时分支的重构提案与评估
- [AUDIT-REPORT.md](AUDIT-REPORT.md) — **历史快照**：仓库审计（2026-10-03），不代表当前状态
- [ARCHITECTURE-AUDIT-2026-11-10.md](ARCHITECTURE-AUDIT-2026-11-10.md) —— **历史快照**（2026-11-10）：当时从输入到输出的子系统地图
- [governance/PR-ISSUE-BRANCH-AUDIT-2026-10-31.md](governance/PR-ISSUE-BRANCH-AUDIT-2026-10-31.md) — **已被取代 / 历史**：2026-10-31 的 PR/Issue/分支远端快照
- [governance/ARCHIVE-SALVAGE-LEDGER.md](governance/ARCHIVE-SALVAGE-LEDGER.md) —— 归档快照与 `main` 的三态 path+blob 比对（2026-11-11）
- [audits/windows-subprocess-audit.zh-CN.md](audits/windows-subprocess-audit.zh-CN.md) — Windows 控制台弹窗审计、每个子进程调用点的分类，以及统一进程层（Issue #16）
- [../reports/audits/github-governance-2026-10-31.md](../reports/audits/github-governance-2026-10-31.md) — GitHub 治理执行：PR/Issue/Branch/CI/安全复核与 PR #48 合并（2026-10-31）
- [../reports/audits/contentops-phase2-security-and-unblock-2026-10-31.md](../reports/audits/contentops-phase2-security-and-unblock-2026-10-31.md) — 第二阶段安全、第三方版权与 PR 解锁审计（2026-10-31）
- [../reports/audits/contentops-phase3-p0-convergence-2026-10-31.md](../reports/audits/contentops-phase3-p0-convergence-2026-10-31.md) — 第三阶段 P0 收敛与堆栈解锁（2026-10-31）
- [../reports/audits/contentops-pr71-media-use-final-audit-2026-10-31.md](../reports/audits/contentops-pr71-media-use-final-audit-2026-10-31.md) — PR #71 media-use 集成：安全、版权、代码、端到端与合并门禁审计（2026-10-31）
- [../reports/audits/media-use-premerge-convergence-2026-11-01.md](../reports/audits/media-use-premerge-convergence-2026-11-01.md) — PR #86/#89 合并前状态、集成门禁及发布边界
- [../reports/audits/contentops-phase4-delivery-unlock-2026-10-31.md](../reports/audits/contentops-phase4-delivery-unlock-2026-10-31.md) — 第四阶段交付解锁：#62 合并准备、M5 联合验收、#49 顺序与 Owner 决策（2026-10-31）
- [../reports/audits/contentops-phase5-integration-convergence-2026-10-31.md](../reports/audits/contentops-phase5-integration-convergence-2026-10-31.md) — 第五阶段集成收敛：#71 重叠矩阵、推荐路线、素材授权门禁与 #62 复核（2026-10-31）
- [../reports/audits/worktree-and-branch-audit-2026-11-01.md](../reports/audits/worktree-and-branch-audit-2026-11-01.md) — worktree 与分支清单、分类与清理顺序（2026-11-01）
- [../reports/audits/github-governance-2026-11-03.md](../reports/audits/github-governance-2026-11-03.md) — PR、Issue 与分支治理；删除候选等待 Owner 点名授权（2026-11-03）
- [../reports/audits/github-governance-closeout-2026-11-04.md](../reports/audits/github-governance-closeout-2026-11-04.md) — 零积压收尾：许可、descope 轨道、归档分支与最终验证（2026-11-04）
- [../reports/audits/rights-audit-2026-11-04.md](../reports/audits/rights-audit-2026-11-04.md) — GZH/XHS 许可矩阵与公开 receipt 暴露；仍需决策（2026-11-04）
- [../reports/audits/workbench-usage-feedback-2026-12-13.md](../reports/audits/workbench-usage-feedback-2026-12-13.md) — Dev-Workbench 消费方反馈（WB-F07–WB-F11）：合并门禁生效、审查证据衔接、审批层体验、崩溃/持久化审查项、恢复路径验收（2026-12-13）

## 事实优先级

```text
真实执行凭证 > 当前代码 > 机器可读锁/配置 > 当前 ADR > 当前状态 > 运行手册 > 研究 > 旧计划
```
