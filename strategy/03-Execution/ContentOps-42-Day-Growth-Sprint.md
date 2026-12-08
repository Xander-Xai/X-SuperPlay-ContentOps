# ContentOps 42 天增长 Sprint

> 上位策略：`01-Strategy/Self-Media-ContentOps-Growth-System-V1.md`  
> Workstream：`WS-008`  
> 原则：不以日更和全平台铺量为目标，以可归因的内容学习、Qualified Signal 和可复用资产为目标。
>
> **X 专项例外的现行口径（2026-12-07，V2.0-R1）**：本文件是跨平台42天实验，不是X的独立日配额来源。**唯一双语X账号**现由[单平台SOP V2.0-R1](../01-Strategy/X-Original-Content-Rewards-Growth-V1.md)管理：每日原创**实验目标 2 条、允许 0–3 条**，互动约 25 分钟（预计 5–15 次，20 次仅参考上限），全部人工工作 **≤120 分钟/天**，纯文字优先，不设固定中英比例。旧 V1.4 的 160 条回复（A40/B40/C80）+24 条原创（中20/英4）已降级为历史，不得用作可完成承诺。真实工时、健康/求职优先级、平台规则与人工发布门禁均须保留；无法合规完成则减少并记真实差额。X单账号Creator Studio Q仍为P0，跨平台Qualified Signal/Cost不可代替Q，X状态仍为Experiment；不得自动批量运营或创建第二账号。

## 1. Sprint 目标

42 天只验证四件事：

1. 哪些 `Topic Cluster × Packaging` 能稳定进入本账号 Rolling Baseline 上位区间；
2. 哪些内容产生具体问题、代码/资料请求、私信和 Discovery，而不仅是播放；
3. 哪些平台真正适合当前 X-SuperPlay 内容，而不是理论上“都可以发”；
4. 能否把 1 个真实 Source Artifact 稳定收敛为 Content Bundle，再派生为多个原生平台资产，同时把 Founder 工时控制在可持续范围内。

## 2. 平台状态

本 Sprint 默认：

```yaml
active:
  - douyin
  - xiaohongshu
  - bilibili
derived:
  - wechat_channels
  - wechat_official_account
  - zhihu
  - csdn
experiment:
  - youtube
  - x
infrastructure:
  - github
```

任何扩平台动作必须满足：

```text
连续 2 周硬门槛通过
AND 有稳定 Source 供给
AND Active 平台至少出现 Qualified Signal
AND 新平台可由现有 Content Bundle 派生
AND Founder 工时仍在预算内
```

## 3. 内容实验矩阵

第一阶段只测 3 个 Topic Cluster：

| Cluster | 定义 | 示例 |
|---|---|---|
| A AI 新能力实测 | 新模型、新 GitHub、新 Agent、新硬件能力 | Coding Agent、ComfyUI、Local AI |
| B AI × 真实工作 | AI 是否能完成真实岗位/业务任务 | 自动化、客服、运营、开发、资料处理 |
| C AI 生意/自动化实验 | 从问题到 Demo、工作流、服务或产品验证 | OPC、自动化获客、内容系统、客户需求 |

每个 Cluster 主要测试 3 种包装：

```text
R = Result-first   结果型
C = Conflict-first 冲突/反常识型
Q = Question-first 问题型
```

实验最小单元：

```yaml
source_id:
bundle_id:
account_treatment: explorer | thinktank
platform:
topic_cluster:
packaging: R | C | Q
primary_variable:
hypothesis:
window:
stop_condition:
```

`bundle_id` 用于固定本次 Experiment 所使用的 Account Treatment、production lane、asset requirements 与 provenance 上下文。一次内容不要同时大改标题、封面、时长、叙事、CTA、配音、音乐等全部变量，否则无法归因。

### 3.1 可选同源配对：成果展示 vs 原理解释（2026-10-17 研究输入）

[研究与反证来源](../04-Research/AI-Application-Results-vs-Principles-Content-Research-20261017.md) 提出一个未证实的受众假设：结果型内容可能更易理解，但问题驱动的工程解释也可能取得更高质量的需求信号。**这是现有 Sprint 中的包装表达子实验，不替代**上文的 `A/B/C Topic Cluster` 和 `R/C/Q Packaging`，也不新增发布配额或更改 Baseline。

- 对同一个可公开 Source Artifact 制作 `result_demo` 与 `mechanism_explanation` 两种表达；两者都必须基于真实证据与同样的 Claim / Permission 边界。
- 优先取现有客服 Agent（合成数据、只读）、Beauty RAG（合规文档、引用/拒答）作为素材；每组保持平台/账号/时长/CTA/发布时间尽量接近，变化项及无法控制的差异要记录。
- 记录 `source_id`、`content_experiment_id`、`presentation_variant`（研究标签，仅作为现有记录的备注或扩展元数据，**不改机器 Schema**）、`controlled_dimensions`、`publish_receipt_ref`、T+2H/24H/72H/7D 快照、`qualified_signals`、`founder_minutes`。
- 以相对基线和成对比较观察播放、分享/收藏、每千次观看有效问题、Founder 工时；没有真实发布/真实样本时记 `unknown`，不补 0、不宣布胜出。
- 小样本只做方向性学习；分发规则、商业需求晋级、付费与产品化仍受既有平台 Gate 与 OPC 唯一商业事实源约束。

**运行门槛**：不损害求职/现金与 Baseline，不使用未验证的企业生产指标，不为了凑四组/八条内容制造案例；这项学习可因容量不足而延期，不得以研究结果直接改变现有账号定位。

## 4. Week 1：系统校准，不追爆款

### 必做

- [ ] 建立/启用 ContentOps 记录模板；
- [ ] 导入最近 20–50 条历史内容（若可取得）；
- [ ] 按平台/格式建立 Rolling Baseline；
- [ ] 给历史内容补 `topic_cluster`、`format`、`source_id`（能追溯时）；历史内容若无法重建 Bundle，不伪造 `bundle_id`；
- [ ] 建平台状态 `active / derived / experiment / paused`；
- [ ] 选 3 个真实 Source Artifact，并为新生产记录建立 Content Bundle；
- [ ] 明确本 Sprint Founder 内容工时预算；
- [ ] 建 `T+2H / T+24H / T+72H / T+7D` 指标窗口；
- [ ] 建 Qualified Signal 定义。

### 推荐 Founder 内容工时预算

```text
6–10 hours / week
```

超过 10 小时优先砍低回报格式，不靠增加工作时长追赶欠量。

## 5. Week 2–3：EXPLORE

每周优先 1–2 个真实 Source Artifact，不为了配额制造素材。

建议每个 Source 的派生顺序：

```text
Source Artifact + Evidence
→ Content Thesis / Claims / Permission
→ Content Bundle
   ├─ Explore Treatment
   ├─ Build Treatment
   ├─ Asset Requirements
   └─ AIGC Provenance
→ 抖音 1–2 个包装实验
→ 小红书 1 个搜索/收藏版本
→ B站（仅复杂实验需要）
→ 根据 Router 派生知乎/CSDN/公众号/视频号
```

平台 Adapter 与 Content Experiment 必须保存 `bundle_id`，不能只保留 `source_id`，否则同一 Source 的不同 Bundle / Treatment 无法区分。

### 本阶段回答

- 哪个 Cluster 的陌生人触达最好？
- 哪个 Packaging 更容易触发停留/点击？
- 哪类内容收藏或高质量评论更强？
- 哪类内容产生“怎么做 / 有源码吗 / 能帮做吗 / 多少钱”等信号？
- 哪个平台需要完全不同的表达，而不是简单改标题？
- Content Bundle 是否减少了重复研究、重复素材整理和跨平台上下文搬运？

## 6. Week 4：第一次砍方向

将最近一批内容按四维审查：

```text
Reach
Signal
Commercial Progression
Founder Cost
```

### A：高 Reach + 高 Signal
动作：`EXPLOIT_CANDIDATE`

- 系列化；
- 建栏目；
- 复用 Source / Bundle 结构；
- 提高平台权重。

### B：低 Reach + 高 Signal
动作：`REPACKAGE`

- 不直接砍 Topic；
- 优先改 Hook、标题、封面、开头、搜索词；
- 保留问题本身与 Bundle Evidence 边界。

### C：高 Reach + 低 Signal
动作：`ACQUISITION_ONLY`

- 可保留 20–30% 资源作为流量入口；
- 必须设置承接层，不把流量误当需求验证。

### D：低 Reach + 低 Signal + 高成本
动作：`RETIRE`

- 停止机械复发；
- 记录失败原因；
- 仅在新 Evidence 出现时重启。

## 7. Week 5–6：EXPLOIT + RE-EXPLORE

对 Winner 建稳定栏目，例如：

- 《AI 新物种》
- 《我真跑了一遍》
- 《AI 挑战 100 个工作》
- 《AI 生意实验室》
- 《AI 工程翻车现场》
- 《一张 16G 显卡能干什么》
- 《本周 GitHub 值得跑的项目》

### EXPLOIT 条件

建议以相对基线而不是固定行业阈值判断：

```text
同平台同格式连续多个样本位于 Rolling Baseline Top 25%
AND 至少出现可复核 Qualified Signal
AND 工时/复用率可接受
```

### RE-EXPLORE 条件

- 连续衰减；
- 受众与商业目标偏离；
- 同质化严重；
- 平台搜索意图变化；
- 高 Reach 长期不产生有效行为；
- 新 Source 类型出现。

## 8. 每周运行节奏

| 时间 | 动作 | 输出 |
|---|---|---|
| 周一 | 选 Source / 问题 / 主要变量 | Weekly Experiment Card |
| 周二 | 完成真实实验与 Evidence | Source Artifact |
| 周三 | 建 Account Treatment + Content Bundle + 母脚本 + 平台 Adapter | Bundle + Drafts |
| 周四 | Claim / Permission / Asset Requirement / Platform QC | QC receipt |
| 周五 | 发布第一批内容 | Publish receipts |
| 周六 | 从同一 Bundle 派生深度/搜索资产 | B站/知乎/CSDN/公众号等 |
| 每日 | 记录评论、私信、搜索和 Artifact Request | Market Signal |
| 周日 | 指标快照 + Winner/Loser Review | Weekly Review |

## 9. 指标窗口

每个内容至少保留：

```yaml
T+2H:
T+24H:
T+72H:
T+7D:
```

原因：不同平台分发速度不同，不能只截图一个随机时间点比较。

记录字段尽量包括：
- impression / reach（可得时）；
- views / reads；
- CTR / click（可得时）；
- watch time / retention / completion（视频）；
- save；
- share；
- comment；
- profile visit；
- follow；
- DM；
- external / GitHub action；
- qualified signal；
- discovery / quote / paid（仅 OPC 权威事件回链）。

## 10. Qualified Signal 定义

下列行为优先级高于泛点赞：

```text
Payment / Contract / Explicit Budget
> Explicit Help / Diagnostic Request
> Artifact / Code / Template Request
> Repeated Problem-specific Question
> Correction / Supplement from real practitioner
> Search / Save / Generic engagement
```

但：

```text
Operational Priority != Evidence Promotion
```

评论、私信、收藏不能自动升级为 PD4 或 Paid Demand。

## 11. 平台 Router

```text
if code_or_reproduction:
  → GitHub + CSDN

if strong_visual_result_or_conflict:
  → 抖音 + 视频号

if checklist_or_configuration:
  → 小红书

if complex_experiment:
  → B站

if explicit_question_intent:
  → 知乎

if durable_owned_asset:
  → 公众号

if chinese_winner_and_global_relevance:
  → YouTube + X
```

Router 选择平台后，仍消费同一 `bundle_id` 的事实、Treatment、Asset Requirement 和 provenance，再由各平台 Adapter 原生改写。

## 12. 自动化接入顺序

### Phase A：Sensing

- RSSHub；
- GitHub Releases/API；
- changedetection.io；
- 官方 RSS/API。

### Phase B：Orchestration

使用 n8n 处理：
- schedule；
- webhook；
- dedupe；
- status transition；
- metric ingestion；
- notification；
- retry；
- approval gate。

### Phase C：Agent

Agent 只做：
- 候选摘要；
- Topic Cluster；
- Hook 候选；
- Account Treatment 草稿；
- Platform Adapter 草稿；
- 周报草稿；
- Signal 聚类。

### Phase D：Publishing

优先官方 API/OAuth；浏览器自动化仅作为受控助手。所有首次接入和高风险渠道必须 Human Approval。

## 13. Sprint 结束验收

42 天结束不问“涨了多少粉”，而回答：

1. 是否至少找到 1–2 个可重复 Winner Content Family？
2. 是否知道抖音、小红书、B站各自最适合什么角色？
3. 是否把历史和新内容纳入同一指标记录？
4. 是否能从 Source Artifact 稳定建立 Content Bundle，并从 Bundle 派生多个平台资产？
5. Experiment / Adapter / Execution 是否都能反查 `bundle_id`？
6. 是否产生可复核 Qualified Signal？
7. 是否有内容信号进入 OPC Opportunity / Discovery / Experiment？
8. Founder 每条 Qualified Signal 的工时是否下降？
9. 哪些平台/格式应暂停？
10. 哪些步骤已稳定到值得自动化？

## 14. 停止与降级规则

```text
连续 2 周无 Qualified Signal，但有曝光
→ 改问题 / Packaging / CTA，不加产量

连续 2 周低曝光且账号/内容正常
→ 检查 Source、Content Bundle、搜索意图和平台 Adapter

内容工时 >10h/week
→ 减平台、减格式、提高复用

Permission / Claim / Privacy 事故
→ 暂停相关渠道，人工复核

无真实 Source
→ 不制造内容，回 Research / Build / Delivery 获取真实工作
```

本 Sprint 的成功标准是形成可持续的 `Source → Content Bundle → Platform Execution → Metric / Signal → Learning` 回路，而不是短期“全平台日更”。