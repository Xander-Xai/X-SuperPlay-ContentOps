# Content Kernel 与 Content Bundle 架构 V1

> 状态：Proposed / WS-008 共享内容架构  
> 日期：2026-09-30  
> 实现事实源：`Xander-Xai/X-SuperPlay-Strategy`  
> 商业事实源：`Xander-Xai/X-SuperPlay-OPC-Blueprint`

## 1. 目的

当前已经有 Source Artifact、双账号、平台 Adapter 和多个平台执行仓库，但仍缺少一个稳定的中间层，把“同一真实来源”变成可供两个账号、多平台共同消费的母资产。

因此定义：

```text
Source Artifact
→ Content Thesis / Claim Boundary
→ Account Treatment
→ Content Bundle
→ Platform Adapter
→ Platform Execution Repo
→ Publish Receipt / Metric Snapshot / Market Signal
→ OPC Evidence Mapping
```

核心原则：

```text
Platform is not the production unit.
Account is not a duplicated workflow.
Provider is not a content lifecycle stage.

Source + Evidence + Account Treatment + Reusable Assets
= Content Bundle
```

## 2. Content Kernel 的职责

Content Kernel 位于 Source 与平台执行之间，只拥有跨平台、跨账号可以稳定复用的内容事实和路由信息：

- `source_id` 与真实来源；
- Evidence / Claim / Permission 边界；
- Topic Thesis：这次内容到底在解释、验证或挑战什么；
- 两个账号的不同叙事处理；
- 可复用素材与母版的指针；
- AIGC / 第三方素材 provenance；
- Platform Adapter 指针；
- 子仓执行与指标回传指针。

它**不拥有**：

- 平台登录态、Cookie、Token；
- 子仓的实际媒体二进制文件；
- 平台发布动作；
- Opportunity / Offer / Revenue / Payment / Productization；
- Provider Runtime 与凭证。

## 3. 两个账号是共享 Account Profile，不是两套平台系统

### X超玩•1024 / Explore

目标：发现新能力、实测、冲突、结果、问题和机会。

默认叙事：

```text
发现 / 冲突
→ 实测
→ 结果
→ 限制
→ 谁需要
→ 下一问题 / Opportunity Signal
```

### X超玩•未来智能 / Build

目标：把已值得解释的问题变成工程方法、Workflow、项目和解决方案。

默认叙事：

```text
工程问题
→ 为什么普通做法失败
→ 架构 / 方法
→ 关键实现
→ 成本 / 可靠性 / 边界
→ Repo / Demo / 下一步
```

从内容经营角度，可以把二者理解为：

```text
X超玩•1024 = Discovery Frontend
X超玩•未来智能 = Solution Backend
```

这不是强制的线性漏斗：未来智能可以直接消费独立工程 Source，1024 也可以独立形成有效内容；但当同一个真实 Source 同时适合两个账号时，应优先复用 Evidence / Thesis，再分别生成 Explore / Build Treatment，而不是一稿两发。

永久保持：

```text
Account Profile ≠ Platform Adapter
Account Treatment ≠ Copy-paste Variant
```

同一个 Account Profile 可以被抖音、B站、视频号、公众号等不同平台消费；平台仓库可以有本地 alias / Skill 名称，但不得重新定义第三个战略账号。

## 4. Content Bundle 是默认生产单位

建议 ID：`CB-YYYYMMDD-NNN`。

一个 Bundle 至少包含逻辑上的：

```text
Content Bundle
├─ source / evidence refs
├─ thesis / claims / permission
├─ account treatments
│  ├─ explorer
│  └─ thinktank
├─ asset requirements
├─ reusable assets / master refs
├─ AIGC provenance refs
├─ content experiment refs
├─ platform adapter refs
├─ execution pointers
└─ metric / signal pointers
```

Strategy 默认只保存结构化记录或指针，不复制平台仓库中的完整 production 目录。

## 5. Production Lane 与 Execution Profile 必须分离

现有 `Self-Media-Production-Lanes-and-Budget-Gates.md` 继续拥有且只拥有三条经营生产线：

```yaml
production_lane: baseline | enhanced | experimental
```

- `baseline`：稳定 4 条/周的主力；
- `enhanced`：对已值得投入的内容增加重点媒体能力；
- `experimental`：Web、新 Provider、新模型、新工作流的有界试验。

Strict 不是 Strategy 的第四条 Lane，而是具体执行仓库可能提供的高证据 / 高审计执行 Profile。Bundle 只允许给子仓一个非权威提示：

```yaml
execution_profile_hint: default | strict_evidence
```

永久保持：

```text
Production Lane = business / capacity routing
Execution Profile = child-runtime implementation choice
Strategy hint != child executable contract
```

因此 `X-SuperPlay-Strategy` 不得通过 Bundle 字段静默把执行仓的 Profile 契约降级、迁移或改写；真正 Profile 变更必须在执行仓完成 code / schema / test / migration 验收。

> **2026-11-12 更新**：抖音执行仓已由 `douyin-1024` 改为 `X-SuperPlay-ContentOps`（原仓名在已认证账户下已无法解析）。原 `canonical-copy-to-video-v2` 契约随该仓一并不可再核验，按历史契约处理，不视为当前运行时事实；新 Profile 需在 ContentOps 内重新验收。

## 6. 素材解析原则：Capability-driven，而不是 Provider-driven

Bundle 只表达素材意图，例如：

```yaml
asset_requirement:
  claim_refs: []
  capability: real_capture | reusable_asset | information_motion | generated_image | generated_video | digital_human
  evidence_role: direct_evidence | illustration | explanation
  required: true | false
```

执行仓库再决定具体 Provider。

稳定叙事线默认优先级：

```text
真实截图 / 录屏 / 文档证据
> 已有可复用素材
> Diagram / Typography / Motion
> Generated Image
> Generated Video
```

生成媒体不能替代真实证据。AI Video 和 Digital Human 默认从 `0` 开始，仅在内容承诺或质量收益需要时进入关键路径。

## 7. Web、API、Local 的边界

复用现有三生产线政策：

```text
Exploration / Hero Creative → Web
Stable Repetition / Batch / Receipt → API
Deterministic High-frequency → Local / Script
```

Web 产出的优质人工素材通过 `manual-premium` / `external_asset` 指针进入 Bundle，之后仍复用统一的后处理、QC 与 Platform Adapter；不建立第二套从头到尾的剪辑系统。

稳定 Baseline 不依赖浏览器 Session、Cookie、手工下载或网页端模型可用性；Web 只承担高价值创意和实验性资产。

## 8. 多平台执行边界

永久保持：

```text
One Content Bundle
→ Many Native Platform Adapters
≠ Same Post Everywhere
```

平台负责不同任务：Hook、Search/Save、Deep Proof、Relationship、Owned Depth 等；允许共享 Source、Evidence、母素材和核心结论，但平台开头、正文结构、CTA、封面、标题、时长与深度应原生适配。

实际平台执行继续由 `03-Execution/Platform-Repository-Registry.yaml` 登记的子仓拥有。

## 9. 跨仓库 Authority Map

```text
X-SuperPlay-OPC-Blueprint
= Stage / Offer / Opportunity / Revenue / Purchase Gate / Business Truth

X-SuperPlay-Strategy
= Content Kernel / Account Profile / Platform Portfolio / ContentOps Learning

Platform Execution Repos
= 本平台生产 Workflow / 产物 / 门禁 / 发布回执

X-SuperPlay-Model-Access-Gateway
= 模型与 Provider Access；不拥有 Content Orchestration
```

`AI-Creator-OS` 等历史大系统可以作为组件矿山和参考，不因已有代码重新成为当前业务 Source of Truth。

## 10. 何时才抽出新的共享媒体基础设施

当前不新建独立 Media Gateway。

只有当至少两个真实执行仓库反复需要同一能力，并且已经观察到：

```text
Repeated Need
+ Stable Input / Output
+ Shared Acceptance
+ Measured Duplicate Maintenance Cost
+ Clear Failure Recovery
```

才考虑从子仓提取共享实现。

先重复，后抽象；先运行，后平台化。

## 11. 质量、标识与 provenance

Content Bundle 必须保留可追溯的 AIGC / 第三方素材声明入口。中国现行生成合成内容标识规则覆盖文本、图片、音频、视频和虚拟场景，因此 Platform Adapter 必须能够消费 provenance 并完成当期平台要求的声明/标识检查。

外部依据：

- 国家互联网信息办公室《人工智能生成合成内容标识办法》：https://www.cac.gov.cn/2025-03/14/c_1743654684782215.htm
- Remotion 官方文档（程序化 React 视频与参数化渲染）：https://www.remotion.dev/docs/

外部规则会变化；Platform Playbook 与实际平台后台核验优先于本文件中的概括。

## 12. 反模式

禁止回到：

```text
N Platforms × N Independent Research Pipelines
N Platforms × Duplicate Account Prompts
Provider Name = Workflow Stage
Web Session = Baseline Production Dependency
Experimental Capability = Default Critical Path
Technical Completion = Commercial Progress
```

## 13. 当前验证目标

Content Kernel V1 是否有效，不看文档完整度，而看未来真实运行是否改善：

```text
Qualified Sources / Week
Publishable Units / Source
Founder Minutes / Source
Cross-platform Reuse Ratio
Manual Handoffs
Claim / Permission Incidents
Qualified Signals / Source
```

恢复阶段的组合目标可以写成：

```text
2 Qualified Sources / Week
× 2 Account Treatments when both are justified
≈ 4 Baseline Shorts / Week
```

这里 `2 Sources → 4 Shorts` 是当前恢复实验的容量假设，不是永久内容配额。强 Source 可以额外派生小红书卡片、B站深度版、视频号或长文；弱 Source 不为了凑量强行扩平台。

若 Content Bundle 不能减少重复研究、重复素材整理或跨平台重复劳动，则应简化，而不是继续扩 Schema。

## 14. X-SuperPlay Content Infrastructure 的五层视图

当前多个仓库应被理解为同一内容基础设施的不同责任层，而不是多个互相竞争的“自媒体系统”：

```text
X-SuperPlay-OPC-Blueprint
→ 为什么做 / 预算 / 商业证据与购买 Gate

X-SuperPlay-Strategy
→ 做什么 / 两个账号如何处理 / 平台组合与 Content Kernel

Source Graph
→ Research / GitHub Build / Experiment / Authorized Client Case / Problem

Content Bundle + Platform Execution Repos
→ 生产、素材、QC、发布与真实回执

Metric / Signal
→ 回流 Strategy 学习，再按 OPC 证据门槛进入 Opportunity / Experiment
```

核心不是“再建一个 Content OS 大仓库”，而是让已有 Authority 与 Handoff 真正连通。

## 15. Canonical Master 是平台适配前的共享母版，不是新的商业事实源

当视频执行仓已经生成可复用母版时，Bundle 可以保存 `canonical_master_refs`。母版用于降低重复渲染与跨平台搬运成本，建议保持：

```text
9:16 / 1080x1920（Short-form 默认候选）
无平台水印
无平台专属 Logo
字幕数据可独立重建
封面素材与标题候选独立
CTA 可被平台 Adapter 覆盖
```

这些只是 Strategy 层的可复用输出约束；具体编码、码率、音轨、文件布局、渲染器和发布规格仍由平台执行仓拥有。

因此：

```text
Content Bundle
→ Canonical Master (optional, reusable)
→ Platform Adapter
→ Native Platform Package
```

平台适配应是生产链后段，而不是从选题和调研重新开始。

## 16. GitHub / Build 可以成为 Source Graph 输入，但不能自动等于内容

X-SuperPlay 已有大量真实 Repo、Commit、实验、失败与架构变化。未来可建立 Source Candidate Scanner，发现：

```text
new commit / release
new experiment
new failure / postmortem
new benchmark
new architecture decision
new reusable lesson
```

这些只能形成 `Content Candidate`，仍必须经过：

```text
Evidence / Permission
→ Thesis
→ Account Treatment
→ Content Bundle
```

禁止把“有新 Commit”直接等价为“应该发布内容”。开发行为可以产生内容候选，但不自动产生 Content Winner 或商业进展。

## 17. 当前不产品化 Content Infrastructure

即使这套系统未来可能形成 `Developer Content OS` 或 `Build-in-Public → Multi-platform Content Engine`，当前仍保持：

```text
Dogfood
→ Measure
→ Stabilize
→ Document
→ Repeat
→ only then evaluate productization
```

产品化必须由 OPC 的真实重复需求、外部用户问题、付费证据和 Founder Review 触发；不能因为内部架构完整就提前建设 SaaS。
