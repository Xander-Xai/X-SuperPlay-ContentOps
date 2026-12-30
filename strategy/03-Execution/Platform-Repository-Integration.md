# 平台执行仓库关联规范

> Strategy 是自媒体渠道组合与 ContentOps 的控制面；各平台仓库是各自工作流的执行事实源。  
> 机器可读映射见 [`Platform-Repository-Registry.yaml`](Platform-Repository-Registry.yaml)。

## 1. 为什么要拆成 Strategy + 平台执行仓库

`X-SuperPlay-Strategy` 不复制抖音、小红书、B站、视频号、公众号仓库里的生产代码，也不把各平台本地门禁重新实现一遍。

职责保持为：

```text
X-SuperPlay-Strategy
  ├─ 决定账号角色、平台角色、优先级和状态
  ├─ 将 Source / Evidence 收敛为 Account Treatment + Content Bundle
  ├─ 决定 Content Bundle → Platform 的路由与实验假设
  ├─ 定义统一指标、复盘口径与 EXPLOIT/REPACKAGE/RETIRE/PAUSE
  └─ 汇总跨平台学习
           ↓
平台执行仓库
  ├─ 消费 Content Bundle / Account Treatment / Asset Requirements
  ├─ 实现平台专属生产 Workflow / Skill
  ├─ 管理证据、素材、门禁、草稿和发布回执
  ├─ 记录真实执行失败、限制和平台特有约束
  └─ 回传指标与可复用学习
           ↓
X-SuperPlay-Strategy
  └─ 更新平台 Playbook / ContentOps 判断
           ↓
X-SuperPlay-OPC-Blueprint
  └─ 仅在满足 OPC 证据与 Founder Review 后接纳商业信号
```

## 2. 当前正式关联

| 平台 | Strategy 状态 | Strategy 角色 | 执行仓库 | 账号 / Skill 映射 |
|---|---|---|---|---|
| 抖音 | Active | Discovery / Hook Lab | `Xander-Xai/X-SuperPlay-ContentOps` | `X超玩•1024` ↔ `X•超玩1024`；ContentOps 行 `PLANNED / ACCOUNT_NOT_PUBLIC` |
| 小红书 | Active | Search / Save | `Xander-Xai/X-SuperPlay-ContentOps` | `X超玩•未来智能` / `thinktank`；ContentOps 行 `PLANNED / RIGHTS_UNRESOLVED` |
| B站 | Active | Trust / Deep Proof | `Xander-Xai/X-SuperPlay-ContentOps` | Explore ↔ `bilibili-ai-sentinel-workflow`; Build ↔ `bilibili-ai-thinktank-workflow`（角色映射，非已安装 Skill 断言）；ContentOps 行 `PLANNED` |
| 视频号 | Derived | WeChat Relationship | `Xander-Xai/X-SuperPlay-ContentOps` | matrix SOP + sentinel / thinktank 角色映射；ContentOps 行 `PLANNED` |
| 公众号 | Derived | Owned Depth Hub | `Xander-Xai/X-SuperPlay-ContentOps`（`scripts/gzh_deliver.py`） | `X超玩•未来智能` / `x-superplay-1024` 双号草稿链（原 `gzh-Future-Intelligence` 已不可解析） |
| X | Experiment | Original Content Rewards / Public Lab | `Xander-Xai/X-SuperPlay-ContentOps`（`projects/x-growth-en`） | 账号映射及实际运行态见 [X Playbook](Platforms/X.md) 与 [Registry](Platform-Repository-Registry.yaml)；ContentOps 行 `INTEGRATED / MANUAL_ONLY`，其 90 天方案仍为 `PROPOSED / OWNER_REVIEW_REQUIRED` |

以上关联以 [Platform Repository Registry](Platform-Repository-Registry.yaml) 为本仓路由登记依据；远端仓库权限、迁移审批及生产运行状态须另行核验。未登记执行仓的平台继续由 Strategy Playbook 管理；这不代表它们已经拥有可运行的自动化生产链。

> **执行路由变更（2026-11-12）**：抖音、小红书、B站、视频号、X 的执行仓由原 5 个独立仓改为统一的 `X-SuperPlay-ContentOps`（原仓名在已认证账户下已无法解析，见[可达性核验](Platform-Repo-Access-Verification-20261112.md)）。**路由指向变更不等于能力具备**：ContentOps 自身 registry 中这四个视频平台仍为 `PLANNED`，X 为 `INTEGRATED / MANUAL_ONLY`；旧仓的历史记录与未合并分支未被声称已迁移。

## 3. 双向 Handoff Contract

### Strategy → 平台仓库

一次正式内容实验至少应能追溯到以下信息：

- `account_role`：Explore / Build 或对应正式账号；
- `platform_role`：该平台在矩阵中的任务；
- `source_artifact` / `topic_thesis`：为什么做这条内容；
- `content_bundle_id`：本次跨账号、跨平台母资产 ID；
- `account_treatment`：该账号对同一 Source 的叙事处理；
- `asset_requirements`：需要什么能力、证据角色、是否必需、允许怎样 fallback；
- `aigc_provenance`：生成/第三方素材声明与标识所需指针；
- `experiment_id`：属于 ContentOps 实验时填写；
- `platform_adapter`：平台包装要求；
- `evidence_requirement`：哪些 claim 必须绑定证据；
- `disclosure_requirement`：AI、转载、商业关系等必要披露。

Strategy 只定义意图和约束，不伪造平台执行状态。`Content Bundle` 也不是已发布内容，更不是平台执行仓的二进制产物副本。

### 平台仓库 → Strategy

平台执行完成后，应回传或保存可追溯指针：

- `content_bundle_execution_pointer`：该平台执行对应的 Bundle / production package 指针；
- `production_status`：实际走到哪一个门禁；
- `publication_receipt`：草稿、人工发布或公开页面的真实状态；
- `metric_snapshot`：按 Strategy 时间窗记录的真实指标；
- `workflow_failure`：生产失败、平台限制、依赖异常；
- `audience_signal`：评论、收藏、私信、搜索等信号及证据等级；
- `learning`：需要更新平台 Playbook 的可复用结论。

原则上保留“指针 + 摘要”，不要把完整生产目录复制进 Strategy。

## 4. Source of Truth 边界

### Strategy 拥有

- Content Kernel / Content Bundle / Account Treatment 的共享契约；
- 平台组合与状态：Active / Derived / Experiment / Paused；
- 平台角色与账号组合；
- ContentOps 实验设计；
- 跨平台路由、统一指标与复盘口径；
- `EXPLOIT / REPACKAGE / RETIRE / PAUSE` 决策；
- 平台级战略 Playbook。

### 平台执行仓库拥有

- 本平台 Workflow / Skill 的实现；
- 本平台门禁和依赖检查；
- 生产工作区与真实产物；
- 草稿箱、发布回执和本平台可观测状态；
- 工作流故障与修复证据。

### OPC 拥有

以下事实不得由 Strategy 或平台仓库自行晋升：

- Opportunity 是否接纳；
- Offer 状态和优先级；
- 收入、支付、验收；
- 是否产品化；
- Founder 商业决策。

## 5. 统一状态原则

永久保持：

```text
Content Bundle != Published
Workflow PASS != Published
Published != Content Winner
Content Winner != Validated Demand
Comment / DM != Paid Demand
Technical Completion != Commercial Progress
```

另外：

- 平台仓库完成技术链路，不能自动把 `Derived` 升为 `Active`；
- Strategy 调整平台优先级，不能直接覆盖子仓库的 blocked / pending / human-review 状态；
- 平台指标变化必须先形成快照和复盘，再改变战略状态；
- Cookie、Token、AppSecret、用户私信和其他私密数据不得写入跨仓库 Handoff。

## 6. Issue / PR 应该开在哪里

| 变更类型 | 应进入的仓库 |
|---|---|
| Content Kernel / Bundle / Account Treatment / 跨平台素材需求契约 | `X-SuperPlay-Strategy` |
| 平台角色、Active/Derived/Experiment 状态调整 | `X-SuperPlay-Strategy` |
| 统一 ContentOps 指标、实验设计、跨平台 Router | `X-SuperPlay-Strategy` |
| 抖音视频生产门禁、素材、渲染、Delivery | `X-SuperPlay-ContentOps`（`config/platforms/video-platforms.yaml`、`scripts/video_deliver.py`） |
| 小红书卡片、草稿箱、发布后指标记录 | `X-SuperPlay-ContentOps`（`config/platforms/graphic-platforms.yaml`、`scripts/video_deliver.py`） |
| B站 Skill 路由与生产能力 | `X-SuperPlay-ContentOps`（`config/platforms/video-platforms.yaml`、`scripts/bilibili_metrics.py`） |
| 视频号矩阵 Skill、分发适配 | `X-SuperPlay-ContentOps`（`config/platforms/video-platforms.yaml`、`scripts/video_deliver.py`） |
| X 原创准备、离线门禁、人工发布交接与回执 | `X-SuperPlay-ContentOps`（`projects/x-growth-en`） |
| 公众号文章、视觉、证据、草稿与回读 | `X-SuperPlay-ContentOps`（`scripts/gzh_deliver.py`；原 `gzh-Future-Intelligence` 已不可解析） |
| 商业 Opportunity / Offer / Revenue / Productization | `X-SuperPlay-OPC-Blueprint` |

如果一个问题横跨 Strategy 与平台实现，先在 Strategy 定义目标和验收，再在子仓库实现；回到 Strategy 只登记结果和学习，不复制实现细节。

## 7. 后续新增平台仓库

知乎、CSDN、YouTube、X 等后续有独立执行仓库时：

1. 先确认 Strategy 中的平台角色与状态；
2. 新仓库建立自己的执行事实源和人工审批边界；
3. 在 `Platform-Repository-Registry.yaml` 登记；
4. 对应 Playbook 增加执行仓库链接；
5. 至少完成一次真实 `Content Bundle → Platform Adapter → Execution → Metric` Handoff 与指标回收，才视为“已关联”；
6. 不因为仓库创建完成就把平台状态升级为 Active。


## 本地数据反馈接口（2026-11-13）

跨平台 Learning Brief 的可执行入口已统一由
[X-SuperPlay-ContentOps](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/main/docs/PLATFORM-LOCAL-LEARNING-LOOP.md)
维护；X 现有专属分析继续保留。数据在运营者的 .local/ 或指定的非 Git 本地路径。
策略仓只保存经人工审核的下一轮实验结论和内容路由意图，不复制后台原始报表。

回流顺序：本机内容索引 + Strategy 同名指标快照 → 同平台/同账号/同格式/同窗口分析 →
Learning Brief → Founder 审核 → ContentOps 现有 content_route.py 待审主题运行 →
人工制作/发布/取数。对于未拥有注册 Account Profile 和平台适配器的目标渠道，
只能输出实验建议，绝不可声明已具备真实分发能力。

发现热点的渠道（discovery_source）不等于平台官方归因的流量来源；
「热点带来曝光，用户匹配带来转化」仍是待验证的广义假设，
并非 X / 抖音 / YouTube 共享的算法规则。
