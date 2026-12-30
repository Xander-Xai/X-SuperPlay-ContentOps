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

## 跨平台冷启动：主动触达与高质量原创（2026-11-12）

- [跨平台冷启动执行 SOP V1.3](Cross-Platform-Cold-Start-Distribution-SOP.md)：把“串门互动 + 原创内容 + 14天验证 + 发布窗口内按需答疑”归入**现有**42天 Sprint；按平台类型区分互动价值，沿用原有 Founder 工时上限、发布配额、数据模板和事实边界。它是执行补充，不替代 X V2.0-R1 的 50 万合格首页曝光 Q 与每日原创实验目标（2 条，0–3 区间，≤120 分钟），也不把 Threads/Instagram/Facebook 候选升级成 Active。
- **当前状态：**策略已写入；没有因此产生真实帖子、后台账号数据或互动实验结论。勿将“日更/高评论”当作推荐算法强制门槛。
- [发布后回复节奏 A/B 实验 Issue #27](https://github.com/Xander-Xai/X-SuperPlay-Strategy/issues/27)：已创建具体 14 天交叉实验任务，当前 `BLOCKED`（X 账号登录与基线未确认）；**只测试自帖答疑时机**，原对外串门 H/L 延后，不额外增加发帖与互动预算。

## 抖音生产层补齐（2026-11-12）

抖音是当前唯一被定为 `Discovery / Hook Lab` 的平台，但此前只有 61 行定性 Playbook，没有可执行的生产规格。本轮补齐三件事，**不改变平台状态、发布配额、Founder 工时预算或执行仓归属**：

- [抖音执行 Playbook](Platforms/Douyin.md)：平台职责与 Explore/Build 账号隔离、Source 准入、三秒 Hook 结构学（首帧画面 + 首屏文字 + 0–3 秒口播）、时长—内容类型起始档位、首屏文字与字幕规范、完播率优化清单、实验变量白名单、冷启动节奏（主杠杆是 Hook 而非互动量）、指标回收与口径纪律、决策门禁、发布门禁、Strategy 与执行仓分工边界。
- [抖音 Hook 候选库](Platforms/Douyin-Hook-Library.md)：Hook 句式骨架 + `Cluster A/B/C × Packaging R/C/Q` 种子候选卡 + 轮换与污染防护规则。候选**不是结论**，绑定真实 Source 前一律 `unbound`。
- [抖音短视频脚本卡](../90-Templates/douyin-video-script.md)：生产侧记录 `DS-*`，字段与 `CEXP-*` / `PAD-*` / `CB-*` 对齐，不新建机器 Schema。

**能力边界（不要误读）**：执行路由指向 `X-SuperPlay-ContentOps`，但该仓自身 registry 中抖音仍为 `PLANNED`（`ACCOUNT_NOT_PUBLIC` / `PUBLISH_NOT_IMPLEMENTED` / `RIGHTS_UNRESOLVED`）。以上是**待生产的规格**，不代表账号已绑定、已发布或已有样本；抖音的 AI 标识、商业内容与发布限制等官方来源**尚缺核验**，发布前必须回官方页面与账号后台复核。

## 20 平台登记与审查边界（2026-12-20 Strategy + ContentOps 并集；2026-12-30 合仓更新）

- [Canonical 20 平台清单](Platform-Portfolio-Canonical-20261025.yaml) 和 [端到端工作流/缺口审计](Platform-Coverage-and-Workflow-Audit-20261025.md)：**10 个已采用 + 10 个研究候选**，不代表运行 20 个平台或所有第三方工具已经接入。
- [本地一致性校验](../scripts/check_platform_coverage.py)：对比平台注册表、机器清单、运行矩阵的 20 ID 与 10/10 拆分，并校验 Registry 与机器清单的**执行仓逐平台一致**；已由根仓 `tests/test_strategy_sync.py` 自动执行。
- [本地文档检查与测试说明](../README.md#10-文档检查与持续维护)：执行离线链接/索引校验及平台一致性检查；自动检查不覆盖外链可用性与语义事实核验。
- [执行仓远端可达性核验（2026-11-12）](Platform-Repo-Access-Verification-20261112.md)：日期化只读快照与已执行的路由决策；5 个 Registry 执行仓引用已改指 `X-SuperPlay-ContentOps` 并保留 `previous_repo` 标注，**路由变更不等于能力变更**；OPC 侧镜像同步与旧仓迁移验收仍待协调。
- [开源工作流候选目录](../04-Research/Platform-Workflow-OSS-Catalog-and-Parity-20261025.md)：仅作为研究证据，不构成自动发布许可或部署证明。

## X 专项：2026-11-10 Original Content Rewards 冲刺

- [**X 阶段战略 V2.0-R1（单一双语账号 + 高质量原创优先 + 120 分钟闭环）**](../01-Strategy/X-Original-Content-Rewards-Growth-V1.md)：滚动90天50万合格曝光 Q 是 P0；主页转粉与专业信任是 P1；真实咨询/商业化交给 OPC。四周30天实验与14/30/90天目标是同一 X 专项的不同观察层次，**不另外创建第二套运营配额**。
- [X 专属 Playbook](Platforms/X.md)：2026-12-07 更新为每日原创实验目标 2 条（0–3 区间）、互动约 25 分钟、全部人工 ≤120 分钟；V1.4 的 160+24 已属历史，仍保留真实性、质量和工时风险边界。
- [人工高价值互动与正向反馈候选实验（2026-11-12）](X-Operator-Feedback-and-Interaction-Pilot-20261112.md)：探索小批次人工筛选与过程反馈的持续性；20 条仅为候选池，不新增发帖/评论配额，为历史H/L备查，现已暂停；不取代 X V2.0-R1 的当前实验参数。
- [X 账号级每日/每周记录模板](../90-Templates/x-original-rewards-daily-review.md)：与逐帖 `MS-*` 分开；真实账号分开记录 Creator Studio `Q/ΔQ`、认证关注者及长期转粉信号。
- **资源预算约束（V2.0-R1）**：宏观目标仍是单账号 50 万合格曝光，但每日人工工作上限为 ≤120 分钟（含选题、写作、发布、互动、记录与复盘）。逐日实测 Founder 工时，遇到工作、生活、平台风险时缩减实际发送并登记差额。X 文字计划与跨平台视频产能不相互兑换。


> **2026-11-12 反平台依赖策略补充（候选）**：在 [X 唯一完整 SOP](../01-Strategy/X-Original-Content-Rewards-Growth-V1.md)中记录「平台触达 → 技术证明 → 脱敏合格问题 → OPC 核验商业事实」的低容量获客方案、订阅回本与劳动机会成本核算；原 50 万 Q 的当前阶段 P0 **仍生效**。X 的策略口径以 [SOP V2.0-R1 第 14 节 Coding Agent 入口](../01-Strategy/X-Original-Content-Rewards-Growth-V1.md)为准；旧 V1.4 的 160+24 不再现行。商业证据仍由 OPC 批准，X 发布与奖赏资格未发生任何自动变更。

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


## 本轮研究的跨仓消费链：从结果证据到经营决策（2026-10-17）

> **研究原件**：[AI 应用成果 vs 技术原理：传播、买方与商业化研究](../04-Research/AI-Application-Results-vs-Principles-Content-Research-20261017.md)。该研究是 `WS-008` 的研究输入，不是已运行实验或经批准的产品路线。跨仓权威仍以本仓 [OPC-LINK.yaml](../OPC-LINK.yaml) 和父仓 [WS-008 工作流](https://github.com/Xander-Xai/X-SuperPlay-OPC-Blueprint/blob/main/02-Content/Self-Media-Strategy-Workstream.md) 为准。

| 链路节点 / 职责 | 权威位置（直接可查） | 交给下游的对象 | 当前边界 |
|---|---|---|---|
| 业务方向、商机与商业事实 | [OPC Problem-to-Value Kernel](https://github.com/Xander-Xai/X-SuperPlay-OPC-Blueprint/blob/main/01-Strategy/Problem-to-Value-Business-Kernel.md) / [Self-Media Circuit](https://github.com/Xander-Xai/X-SuperPlay-OPC-Blueprint/blob/main/01-Strategy/Self-Media-Growth-and-Intelligence-Circuit.md) | 真实问题/合规要求/候选 Source | 不由本仓更改 Stage、Offer 或收入 |
| 客服 Agent 的可公开工程证据 | [Customer-Service-AI-Agent](https://github.com/Xander-Xai/Customer-Service-AI-Agent) · [Provenance](https://github.com/Xander-Xai/Customer-Service-AI-Agent/blob/main/DATA_PROVENANCE.md) · [Limitations](https://github.com/Xander-Xai/Customer-Service-AI-Agent/blob/main/docs/limitations.md) | 合成数据演示、可复现测试链接 | 非真实 ERP / 客户生产案例 |
| RAG 的可公开工程证据 | [Beauty-Industry-RAG-QA-System](https://github.com/Xander-Xai/Beauty-Industry-RAG-QA-System) · [Provenance](https://github.com/Xander-Xai/Beauty-Industry-RAG-QA-System/blob/main/DATA_PROVENANCE.md) | 带出处的问答与拒答演示、代码/评测证据 | Benchmark/P99/生产就绪必须以当前工程仓库记录为准 |
| 内容定位、同源对照和平台选择 | [本仓研究](../04-Research/AI-Application-Results-vs-Principles-Content-Research-20261017.md) → [Source Artifact 模板](../90-Templates/source-artifact.yaml) → [Content Experiment 模板](../90-Templates/content-experiment.yaml) → [本 Sprint](ContentOps-42-Day-Growth-Sprint.md) | `source_id`、`CEXP-*`、Audience、Claim/Permission、实验假设 | 此处的 `CEXP-*` 是内容包装实验，不是 OPC `EXP-*` 商业实验 |
| 内容生产/质量/人工审查 | [ContentOps SourceArtifact 契约](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/main/docs/SOURCE-ARTIFACT-CONTRACT.md) · [跨仓接入说明](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/main/docs/CROSS-REPO-INTEGRATION.md) · [实际状态](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/main/docs/CURRENT-STATE.md) | 可公开内容资产、构建/QC/Human Review 收据（实际产生时） | **不是已接通的自动化链路**；目前 `config/repos.yaml` 未在 main 找到，Adapter 文档标注 `planned`；仅许可人工受控 handoff |
| 真实发布与测量 | [本仓 Metric Snapshot](../90-Templates/metric-snapshot.yaml) + [ContentOps 42 天 Sprint](ContentOps-42-Day-Growth-Sprint.md)；[OPC Content Record](https://github.com/Xander-Xai/X-SuperPlay-OPC-Blueprint/blob/main/02-Content/Self-Media-Operating-System.md) | 真正的 `publication_instance_id`、平台发布回执、T+2H/24H/72H/7D 快照、`MS-*` | `QC PASS`、`final.mp4`、`publishable=true` **都不等于 PUBLISHED** |
| 市场信号 → 商业事实 | [OPC 内容/信号记录模板](https://github.com/Xander-Xai/X-SuperPlay-OPC-Blueprint/blob/main/90-Templates/Self-Media-Content-and-Signal-Record.md) → [Problem Opportunity Ledger](https://github.com/Xander-Xai/X-SuperPlay-OPC-Blueprint/blob/main/04-Opportunities/Problem-Opportunity-Ledger.md) → [Feishu Evidence Promotion（该文件在 OPC main 当前标注 Proposed）](https://github.com/Xander-Xai/X-SuperPlay-OPC-Blueprint/blob/main/11-Operating-Data/feishu-evidence-promotion-contract.md) | 脱敏原话/有效问题/候选 Discovery；经 Founder 审核的经营事实 | Views、DM、Quote 不自动代表 PD4/付款/验收；付款事实只由 OPC 晋级 |

**复盘与能力复用（非商业真相源）**：经脱敏的设计取舍、反例、独立复现和验收方法可引用到 [AI-Native-Work-Learning-OS](https://github.com/Xander-Xai/AI-Native-Work-Learning-OS) 的既有学习治理体系；该仓不接收客户、支付或平台账号私密数据，亦不取代工程仓的测试事实。

### 交接核对（不增加第二套 Schema）

1. **源到研究：** 工程仓先证明运行与数据权利，Strategy 只持有工程证据**引用**（仓库/commit/测试/截图的受控引用），不复制真实企业数据与原工程记录，也不声称所有例子已经演示成功。
2. **研究到制作：** `90-Templates/source-artifact.yaml`（`source_id`）是 Strategy 自身选题记录；ContentOps `SourceArtifact.id` 是运行时输入模型。字段语义不完全等价，**不得假设两仓已自动同步**。接入可用且经过单独工程验证时再建立映射；目前手工传递时明确同源 ID、权限和 Claim。
3. **实验到发布：** `CEXP-*`、生产收据、真实 `publication_instance_id` 分开记录；作品生成成功 ≠ 平台发布。两种表达变体只能在同一 Source 可复现且各自有发布证据后比较。
4. **信号回父仓：** `MS-*`、评论/私信只是 Strategy 层测量；隐私清理、去重、资格判断和 PD/商业事件仍归 OPC，**不在本仓复制 Opportunity、Lead、Payment 账本**。
5. **缺口与失败：** 如果运行证据、权限、ContentOps Adapter、平台发布或后台数据缺失，填 `unknown / pending / not_executed` 并保留下一动作；不要为了打通架构而伪造运行记录。

### 当前已知集成缺口（不是新开发承诺）

- **有契约，不等于运行连接：** ContentOps 的跨仓接入说明仍标注 RepoSourceAdapter / `config/repos.yaml` 为 planned；`main` 读取未找到该 YAML。需要真正投产才在 ContentOps 单独建 Issue/PR、测试与权限 Gate。
- **有策略，不等于发布：** WS-008 研究和本 Sprint 已有入口，但没有因此新增的真实发布回执、观看数据或付费结果；当前不能将本次文档工作报告成商业运行闭环。
- **父仓阅读不应依赖复制研究：** 父仓存放研究消费者导航/经营权限，本仓研究是唯一长文权威；将研究原文复制回 OPC 会制造漂移。


## 跨仓库关系

- Business Source of Truth：`Xander-Xai/X-SuperPlay-OPC-Blueprint`
- WS-008 Implementation Source of Truth：本仓库
- 平台执行仓（2026-12-30 合仓后）：`Xander-Xai/X-SuperPlay-ContentOps`（本仓 `strategy/` 已与执行层同仓）—— 承载抖音、小红书、B站、视频号、X 与公众号（`scripts/gzh_deliver.py`）的规格与交付脚本；原 `gzh-Future-Intelligence` 已不可解析
- 生成式创作能力输入：`WS-006 / X-SuperPlay-GenAI-Creation-Playbook`

具体 Authority 与 reciprocal mapping 见仓库根目录 `OPC-LINK.yaml`。

> 上表不是完整清单：还有 OPC、Personal OS 等跨仓导航，完整登记以 [Platform Repository Registry](Platform-Repository-Registry.yaml) 为准。
