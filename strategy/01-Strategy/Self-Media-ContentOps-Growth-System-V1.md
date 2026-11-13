# X-SuperPlay 自媒体 ContentOps 增长系统 V1

> 状态：Active Execution Strategy  
> 生效日期：2026-09-28  
> 目标：把现有“视频工作流 + 图文工作流”升级为可学习、可度量、可分发、可回流到 OPC 的自媒体经营系统。  
> OPC Workstream：`WS-008`（SUPPORTING）  
> Parent：`Xander-Xai/X-SuperPlay-OPC-Blueprint#141`
> **仓库级永久原则（2026-11-13）**：[长期主义与平台合规原则](Sustainable-Creation-and-Platform-Compliance-20261113.md)优先于无约束的产量冲刺：守规则、做原创、稳节奏、重反馈、持续迭代。该原则不另立平台配额；各平台按官方规则、真实账号执行限制与唯一 SOP 操作，允许休息、降频和证据驱动地调整策略。

## 1. 核心判断

当前问题不是缺内容生产能力，而是缺少位于“生产”和“商业结果”之间的运行层：

```text
市场 / 趋势 / 搜索 / 用户信号
→ Source Artifact
→ 内容实验设计
→ Canonical Content + Evidence
→ Platform Adapter
→ 发布
→ 指标回收
→ Winner / Loser 判断
→ EXPLOIT / RE-EXPLORE / RETIRE
→ Qualified Signal
→ OPC Opportunity / Discovery / Experiment
```

视频工作流和图文工作流继续保留，但只承担 Renderer：

```text
ContentOps
├── Video Renderer    # 现有视频工作流
└── Graphic Renderer  # 现有图文工作流
```

系统核心从“做内容”升级为“学习什么内容值得持续做”。

## 2. 平台组合：不做九个平台九套生产线

最多保留 3 个主动生产平台，其余平台作为派生分发、搜索资产或海外实验层。

| 层 | 平台 | 建议状态 | 核心任务 |
|---|---|---|---|
| 强发现 | 抖音 | Active | 测选题、Hook、结果与新用户触达 |
| 搜索收藏 | 小红书 | Active | 搜索需求、收藏、问题验证 |
| 深度信任 | B站 | Active | 完整实测、工程拆解、长期信任 |
| 微信关系链 | 视频号 | Derived | 职场/效率/商业价值表达与微信关系链 |
| 私域/深度资产 | 公众号 | Derived | 长文、资料、案例、产品与服务说明 |
| 问题搜索 | 知乎 | Derived | 围绕真实问题做可信回答 |
| 技术搜索 | CSDN | Derived | 代码、部署、报错、工程教程 |
| 全球深度 | YouTube | Experiment | 中文 Winner 英文化、长视频和 Shorts |
| 全球讨论 | X | Experiment | Build in Public、Benchmark、技术讨论 |
| 技术证据 | GitHub | Infrastructure | Demo、代码、实验、复现、Proof |

原则：

```text
One Source Artifact
→ Many Native Platform Adapters
≠ Copy-paste the same post everywhere
```

平台级执行细节见 `03-Execution/Platforms/`，机制与来源追踪见 `04-Research/Platform-Mechanism-Source-Registry.md`。

## 3. 平台执行机制

### 3.1 抖音：选题实验室

目标：快速判断“陌生用户是否愿意停下来”。

优先结构：

```text
冲突 / 结果 / 反常识
→ 真实 Demo
→ 核心结论
→ 一个明确问题或 CTA
```

不承担完整教学。避免以“今天介绍一个项目/工具”开头。优先使用真实实验、挑战、成本、失败和结果。

适合题型：
- AI 新能力实测；
- AI 挑战真实工作；
- 本地模型 / 硬件极限；
- Agent / Coding Agent 对比；
- GitHub 项目真跑；
- AI 商业实验。

### 3.2 小红书：搜索 + 收藏资产

目标：让用户通过问题关键词发现内容，并愿意保存。

优先结构：

```text
问题关键词 + 结果型封面
→ 结论
→ 环境 / 前提
→ 步骤
→ 实测结果
→ 坑 / 限制
→ Checklist / 配置
→ 适合谁
```

重点信号：搜索进入、收藏、主页访问、具体问题评论、私信、代码/配置请求。

### 3.3 B站：深度实验与信任

目标：用完整过程证明能力，而不是把短视频脚本机械拉长。

优先结构：

```text
问题
→ 为什么值得测
→ 环境
→ 真实过程
→ 失败
→ Benchmark / Evidence
→ 结论
→ GitHub / Artifact
```

适合：项目复盘、工程拆解、Coding、部署、Benchmark、Build in Public、失败复盘。

### 3.4 视频号：微信关系链与职业/商业表达

同一个主题，视频号优先回答：
- 对工作意味着什么；
- 对小团队/老板意味着什么；
- 能节省什么；
- 适合什么行业；
- 如何进入公众号/微信生态继续了解。

不是抖音镜像。

### 3.5 YouTube：中文 Winner 的全球复用

初期不建立独立选题生产线。

```text
中文平台 Winner
→ B站/母脚本已有证据
→ 英文重包装
→ 英文 Voiceover / Subtitle
→ YouTube Long / Shorts
```

重点观察：Impression、CTR、前 30 秒、Retention Curve、Average View Duration、Returning Viewers、Search Intent。

### 3.6 知乎：Question Intent Engine

从真实问题出发，而不是从“我要写一篇文章”出发。

优先：
- 技术选型差异；
- 为什么 Demo 成、生产失败；
- 真实部署边界；
- 成本/显存/性能；
- 工程方法论。

已有实验、B站、GitHub、公众号内容可被改写为答案。

### 3.7 CSDN：Developer Search Asset

只做开发者会主动搜索的内容：

```text
Problem
→ Environment
→ Error / Symptom
→ Root Cause
→ Solution
→ Code
→ Verification
→ Limitations
```

### 3.8 公众号：Owned Depth Hub

不承担第一冷启动流量。承接短视频/B站/知乎后的深度阅读、资料索引、案例、项目更新、服务与产品说明。

### 3.9 X：公开实验室（2026-11-10 单平台冲刺专项优先）

**单一策略来源**：[X Original Content Rewards 冲刺与增长闭环 V1.1](X-Original-Content-Rewards-Growth-V1.md)。下方技术讨论结构是适用类型之一，**不是 X 在当前 30 天唯一允许的内容**。X 本轮 P0 是单个实际账号的 Creator Studio 滚动90天50万合格首页曝光，非回复原创主帖优先，评论是关系建设；P1 才是主页转粉和商业线索。现有跨平台 `Reach × Signal × Cost` 框架继续适用，但不能代替 X 奖励资格 Q；X 实验也不自动增加全平台视频产能或改变双账号既定职责。

优先短、可验证、可讨论：

```text
I'm testing X today
→ Screenshot / GIF
→ Finding #1/#2
→ Code / benchmark
→ Question
```

适合 GitHub、Agent、Local LLM、Benchmark 和 Build in Public。

## 4. Source Artifact：一切平台内容的共同母资产

任何跨平台内容先有 Source Artifact，再生成平台版本。

最小结构：

```yaml
source_id:
topic_cluster:
problem:
source_refs: []
experiment:
  environment:
  task:
  method:
  result:
evidence:
  screenshots: []
  videos: []
  commits: []
  timings: []
  cost: null
findings: []
limitations: []
target_audience: []
problem_signals: []
permission_status:
proof_level:
```

Source Artifact 不要求一定是代码项目，也可以来自：
- Research；
- GitHub 项目实测；
- 客户/交付（经授权脱敏）；
- 失败复盘；
- 行业变化；
- 用户重复问题；
- Opportunity / Experiment。

## 5. Content Family：一份真实工作，多种内容资产

示例：测试一个多 Coding Agent 项目。

```text
Source Artifact
├── 抖音：我让 5 个 AI 程序员写同一个需求
├── 小红书：5 Agent 并行开发实测：速度、成本、4 个坑
├── B站：完整 Benchmark 与复盘
├── 视频号：一个人能不能管理一支 AI 开发团队？
├── 知乎：多个 Coding Agent 并行是否真的提高效率？
├── CSDN：多 Worktree / Agent 并行开发实测
├── 公众号：完整方法、证据和复盘
├── X：benchmark thread
├── YouTube：英文验证版
└── GitHub：代码 / Evidence / Reproduction
```

目标不是“一次发 9 份”，而是按内容特征做 Router：

```text
有代码 → CSDN + GitHub
大众传播强 → 抖音 + 视频号
有 Checklist → 小红书
有复杂实验 → B站
有明确问题 → 知乎
有长期沉淀价值 → 公众号
中文数据已验证 → YouTube + X
```

## 6. 指标体系：拒绝固定神秘阈值

不采用“完播率 X% 就一定进入下一级流量池”之类无法稳定验证的规则。

平台内使用 Rolling Baseline：

```text
最近 20 条同平台 + 同内容格式
Top 25%      → Winner
25%–75%      → Normal
Bottom 25%   → Loser
```

统一指标树：

```text
Exposure
├── Consumption
│   ├── CTR / click
│   ├── watch time
│   └── completion / retention
├── Intent
│   ├── save
│   ├── share
│   ├── profile visit
│   └── search
├── Signal
│   ├── qualified comment
│   ├── DM
│   ├── GitHub / artifact action
│   └── help / artifact request
└── Business
    ├── discovery
    ├── quote
    ├── paid
    └── repeat / referral
```

永久保持：

```text
Views != Validated Demand
Content Activity != Commercial Progress
Comment / DM != Paid Demand
```

商业证据晋升以 OPC 为准。

## 7. Winner / Loser 决策

使用 `Reach × Signal × Commercial × Cost` 四维判断。

### A. 高 Reach + 高 Signal
加码：系列化、复用、建立栏目。

### B. 低 Reach + 高 Signal
Topic 可能有价值，优先修改 Hook / 标题 / 封面 / 平台包装，不直接砍主题。

### C. 高 Reach + 低 Signal
保留为获客/品牌内容，但限制资源比例，避免虚荣指标绑架业务。

### D. 低 Reach + 低 Signal + 高成本
RETIRE，释放生产能力。

## 8. 内容学习状态机

沿用现有 `EXPLORE → EXPLOIT → RE-EXPLORE`：

### EXPLORE
受控测试：
- Hook；
- 结果型 / 冲突型 / 问题型包装；
- Story / Tutorial / Postmortem / Checklist；
- CTA；
- Platform Adapter。

一次实验只改变少量主要变量，避免无法归因。

### EXPLOIT
当同一 Content Family / Topic Cluster 多次进入本账号 Rolling Baseline 上位区间，并持续产生 Qualified Signal 时，加码系列化。

### RE-EXPLORE
触发条件：
- Winner 连续衰减；
- 内容同质化；
- 平台/搜索意图变化；
- 高曝光但长期无有效信号；
- Source 类型变化。

## 9. 自动化技术栈

### Sensing
- `DIYgod/RSSHub`：统一 RSS / 信息源；
- `dgtlmoon/changedetection.io`：官网、定价、Changelog、政策与页面变化；
- GitHub API / Releases；
- 官方 RSS / API。

### Orchestration
- `n8n-io/n8n`：定时、Webhook、数据写入、状态迁移、重试、审批与通知；
- Agent / OpenClaw：研究、摘要、选题候选、平台改写建议。

### Distribution
- 海外：`gitroomhq/postiz-app`（优先官方 OAuth/API 路径）；
- 国内：`dreammis/social-auto-upload` 可作为浏览器自动化发布助手进行受控验证；
- 高风险/非官方发布方式默认 Human Approval，并按平台规则决定是否启用。

自动化边界：

```text
DRAFT
→ FACT / CLAIM / PERMISSION CHECK
→ PLATFORM ADAPTER
→ HUMAN APPROVAL
→ PUBLISHER
→ RECEIPT
→ METRIC SNAPSHOT
```

不得使用自动化绕过平台限制、风控、身份或地区规则。

## 10. 目标技术架构

```text
GitHub / Official Docs / RSS / User Signals
                    ↓
          RSSHub / changedetection
                    ↓
                   n8n
                    ↓
          Research / Topic Agent
                    ↓
              Topic Backlog
                    ↓
             Human Selection
                    ↓
             REAL EXPERIMENT
                    ↓
             Source Artifact
                    ↓
         Video / Graphic Renderers
                    ↓
            Platform Adapters
                    ↓
              Human Approval
                    ↓
          Publisher / Manual Post
                    ↓
               Publish Receipt
                    ↓
             Metric Snapshot
                    ↓
             Weekly Review
                    ↓
      EXPLOIT / RE-EXPLORE / RETIRE
                    ↓
 Qualified Signal → OPC Evidence Route
```

## 11. 与 OPC 的职责边界

本仓库是 `WS-008` 的 Implementation Source of Truth，负责：
- 自媒体组合与平台角色；
- 账号/内容战略；
- ContentOps 实验设计；
- 平台 Adapter / Playbook；
- 平台研究；
- 内容与流量学习；
- Channel-level 指标与信号整理。

`X-SuperPlay-OPC-Blueprint` 仍唯一负责：
- Personal Economic Stage；
- Canonical Offer；
- Opportunity 接纳；
- PD Evidence Promotion；
- Revenue / Payment / Acceptance Truth；
- Productization；
- Founder Business Decision。

`WS-006 GenAI Creation Playbook` 负责生成式内容创作/渲染能力，`WS-008` 不重复建设其方法或 Renderer，只消费它的能力。

## 12. 执行顺序

```text
1. 扩展 ContentOps 数据契约
2. 导入历史内容建立 Rolling Baseline
3. 启动 42 天增长实验
4. 建 Sensing（RSSHub / changedetection）
5. 用 n8n 编排确定性任务
6. 接现有视频/图文工作流
7. 建 Platform Adapter
8. 受控半自动发布
9. T+2H / T+24H / T+72H / T+7D 回收指标
10. 每周 Winner / Loser / Signal Review
11. 合格信号回流 OPC
```

完整周度执行见 `03-Execution/ContentOps-42-Day-Growth-Sprint.md`。