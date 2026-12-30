# 自媒体平台运行矩阵

> 用途：把平台研究转换成可执行 Adapter，不把“平台很多”误解为“每个平台都要独立生产”。  
> 规则与资格细节以 `04-Research/AI自媒体平台层战略与规则收益调研报告.md` 和平台官方后台为准。  
> 平台执行仓库映射见 [`Platform-Repository-Registry.yaml`](Platform-Repository-Registry.yaml)，协作边界见 [`Platform-Repository-Integration.md`](Platform-Repository-Integration.md)。

| 平台 | 系统角色 | 原生内容入口 | 主要观察信号 | 典型 CTA | 状态 | 执行事实源 |
|---|---|---|---|---|---|---|
| 抖音 | Discovery / Hook Lab | 结果、冲突、Demo、挑战 | 停留/观看、分享、主页访问、具体评论 | 提交问题/职业/场景 | Active | [`X-SuperPlay-ContentOps`](https://github.com/Xander-Xai/X-SuperPlay-ContentOps)（抖音视频规格与交付） |
| 小红书 | Search / Save | 问题词、封面、清单、配置、案例 | 搜索、收藏、主页访问、私信、资料请求 | 求配置/代码/问题 | Active | [`X-SuperPlay-ContentOps`](https://github.com/Xander-Xai/X-SuperPlay-ContentOps)（小红书视频规格与交付；图文工作流暂未启用） |
| B站 | Trust / Deep Proof | 完整实验、教程、失败复盘、Coding | 点击、留存、回访、收藏、技术提问 | GitHub/复现/问题 | Active | [`X-SuperPlay-ContentOps`](https://github.com/Xander-Xai/X-SuperPlay-ContentOps)（B站视频规格、交付与公开计数读取） |
| 视频号 | WeChat Relationship | 职场、效率、行业、商业价值 | 分享、关系链反馈、主页/公众号动作 | 公众号/微信生态承接 | Derived | [`X-SuperPlay-ContentOps`](https://github.com/Xander-Xai/X-SuperPlay-ContentOps)（视频号视频规格与交付） |
| 公众号 | Owned Depth Hub | 长文、SOP、资料、案例、更新 | 阅读深度、搜索、收藏/转发、后续咨询 | 资料/产品/服务 | Derived | [`gzh-Future-Intelligence`](https://github.com/Xander-Xai/gzh-Future-Intelligence)（并列支持 `X-SuperPlay-ContentOps` `gzh_deliver.py` 双号草稿链） |
| 知乎 | Question Intent | 问答、比较、原因、方法与边界 | 搜索、赞同/收藏、追问、主页行为 | 完整案例/代码/深读 | Derived | 未绑定 |
| CSDN | Developer Search | Error/Root Cause/Solution/Code | 搜索、收藏、代码动作、技术评论 | GitHub/复现 | Derived | 未绑定 |
| YouTube | Global Deep / Search | 英文长视频、Shorts、Benchmark | Impression、CTR、Retention、Returning | Repo/subscribe/next video | Experiment | 未绑定 |
| X | Original Content Rewards 资格实验 / Public Lab | 原创非回复主帖、观点、实测、图文/短视频 | **Creator Studio 滚动90天合格首页曝光（P0）**；Reply、Repost、Profile/Repo action 为诊断 | discuss/reproduce | Experiment | [`X-SuperPlay-ContentOps`](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/tree/main/projects/x-growth-en)（X 离线门禁 + 人工发布） |
| GitHub | Proof Infrastructure | Repo、README、Demo、Issue、Evidence | clone/visitor、Issue、Discussion、引用 | reproduce/contribute | Infrastructure | 多仓库基础设施，不单独绑定 |
| 稀土掘金 | Technical Syndication | 已审校技术实践、复盘、教程 | 搜索、收藏、代码动作 | GitHub/复现 | Candidate / Technical Syndication | 未绑定 |
| LinkedIn | Global Professional Trust | 英文专业案例、文章 | 专业反馈、合格线索 | 资料/Discovery | Candidate / Global Later | 未绑定 |
| Reddit | Community Signal | 遵守版规的原生技术回答 | 高质量追问、社区反馈 | 原生讨论 | Candidate / Signal Only | 未绑定 |
| TikTok | Global Short-video Later | 验证过的 Hook 英文短片 | 完播、地区、转发 | 经许可的后续动作 | Candidate / Global Later | 未绑定 |
| 快手 | Broad Reach / Short-video | 实用、真实、强互动的 AI 应用演示 | 完播、点赞、分享、评论 | 提交问题/场景 | Candidate / Discovery Expansion | 未绑定 |
| 微博 | Conversation / Search | 公共讨论、摘要导流、搜索话题 | 搜索、转发、评论 | 讨论入口 | Candidate / Conversation Observation | 未绑定 |
| 头条号 | Distribution / Search | 图文与中视频分发、教程与案例 | 阅读、收藏、评论 | 关注/收藏 | Candidate / Distribution Observation | 未绑定 |
| Threads | Conversation / Discussion | X 已审核观点的原生讨论改写 | 回复、转发、关注 | 讨论入口 | Candidate / Pre-canonical Observation | 未绑定 |
| Instagram | Global Visual | 复用合格竖视频、截图与图卡（Reels/Carousel） | 观看、互动、收藏、分享 | 关注/收藏 | Candidate / Pre-canonical Observation | 未绑定 |
| Facebook | Global Community / Reels | 复用合格视频与业务案例（Page/Groups） | 观看、分享、评论 | 社群反馈 | Candidate / Pre-canonical Observation | 未绑定 |

> **执行路由变更（2026-11-12）**：抖音、小红书、B站、视频号、X 的执行仓统一改为 `X-SuperPlay-ContentOps`；原 5 个仓名在已认证账户下已无法解析（见[可达性核验](Platform-Repo-Access-Verification-20261112.md)）。**这只是路由指向变更，不改变平台状态，也不代表已绑定账号或具备生产能力**——ContentOps 自身 registry 中这四个视频平台仍为 `PLANNED`（`ACCOUNT_NOT_PUBLIC` / `PUBLISH_NOT_IMPLEMENTED`），X 为 `INTEGRATED / MANUAL_ONLY`。公众号仍指向 `gzh-Future-Intelligence`。

> **海外渠道观察池（2026-11-11；2026-12-20 登记为候选）**：Facebook、Instagram、Threads 已补充[独立的预候选 Playbook 与最小实验计划](Overseas-Channel-Expansion-20261111.md)；WhatsApp、LINE 仅作为私域转化触点，不是独立公域发布平台。2026-12-20 按“Strategy + ContentOps 取并集”把快手、微博、头条号、Threads、Instagram、Facebook 登记为 canonical 候选（仍是非运营候选，不进入日常运营数量、发布配额、执行权限或能力声明）；平台镜像与覆盖校验已同步。

> **当前登记总数 20 个 canonical ID：运营组合 10 个（3 Active、4 Derived、2 Experiment、1 Infrastructure），候选 10 个仅登记，不计入日常运营数量或发布配额。** [机器登记清单](Platform-Portfolio-Canonical-20261025.yaml) · [工作流审计](Platform-Coverage-and-Workflow-Audit-20261025.md) · [校验脚本](../scripts/check_platform_coverage.py)。X 目前仍为 Experiment，具体奖励与账号级指标见 [唯一完整 V2.0-R1 策略](../01-Strategy/X-Original-Content-Rewards-Growth-V1.md)。

> “执行事实源”表示该仓库拥有平台专属 Workflow / Skill、门禁、生产产物或发布回执；它不拥有 Strategy 的平台状态，也不拥有 OPC 的商业事实。

## 1. 平台 Adapter 规则

### 抖音

```yaml
opening: result_or_conflict
body: demo_then_conclusion
full_tutorial: false
preferred_source:
  - visual_result
  - challenge
  - benchmark
  - new_capability
```

### 小红书

```yaml
opening: searchable_problem_plus_result
body:
  - conclusion
  - environment
  - steps
  - pitfalls
  - checklist
preferred_source:
  - configuration
  - workflow
  - before_after
  - summary
```

### B站

```yaml
opening: problem_and_stakes
body:
  - setup
  - method
  - real_process
  - failure
  - evidence
  - conclusion
  - reproduction
preferred_source:
  - complex_experiment
  - engineering_postmortem
  - project_build
```

### 视频号

```yaml
opening: work_or_business_implication
body: practical_case_then_implication
preferred_source:
  - productivity
  - business_case
  - industry_case
```

### 知乎

```yaml
opening: answer_the_question_first
body:
  - definition_or_boundary
  - evidence
  - comparison
  - counterexample
  - actionable_method
preferred_source:
  - explicit_question
  - recurring_confusion
```

### CSDN

```yaml
opening: problem_environment
body:
  - symptom
  - root_cause
  - solution
  - code
  - verification
  - limitations
preferred_source:
  - bugfix
  - deployment
  - configuration
  - benchmark
```

### 公众号

```yaml
opening: why_this_matters
body:
  - context
  - complete_method
  - evidence
  - links
  - next_step
preferred_source:
  - durable_asset
  - weekly_digest
  - full_case
```

### YouTube

```yaml
entry_gate: chinese_winner_or_global_first_party_signal
body:
  - packaging_for_global_audience
  - strong_first_30_seconds
  - evidence_and_retention_structure
preferred_source:
  - benchmark
  - build
  - tutorial
```

### X

```yaml
opening: finding_or_experiment
body:
  - screenshot_or_gif
  - findings
  - code_or_benchmark
  - question
preferred_source:
  - build_in_public
  - github
  - benchmark
```

## 2. Router

```text
Source has executable code?        → GitHub + CSDN
Source has strong visual outcome?   → 抖音 + 视频号
Source has checklist/configuration? → 小红书
Source needs process/evidence?       → B站
Source answers a known question?    → 知乎
Source has durable reference value? → 公众号
Source proven in Chinese market?     → YouTube / X experiment
```

Router 只决定 Strategy 侧的候选平台与包装方向。进入已绑定平台后，实际生产是否可继续由对应执行仓库的门禁决定；Strategy 不得把候选路由视为生产完成。

## 3. 退出条件

一个平台进入 `paused`，当：
- 连续多个周期无有效信号；
- 独立生产成本过高且无法从 Source 派生；
- 账号资格/地区/支付/合规条件不成立；
- 平台作用与另一个 Active 平台高度重叠；
- 数据无法支撑继续投入。

一个平台从 `derived/experiment` 升级 `active`，必须有真实数据证明其独立价值，不因为“别人都在做”、执行仓库已经建成或技术 Workflow 已跑通而升级。
