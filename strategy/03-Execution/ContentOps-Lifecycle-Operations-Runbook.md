> **每次执行先提醒：守规则、做原创、稳节奏、重反馈、持续迭代。** [长期主义与平台合规原则](../01-Strategy/Sustainable-Creation-and-Platform-Compliance-20261113.md)约束所有平台：先质量与合规，再计划数量；高强度目标不强制刷满，出现风险或不可持续工时可降量/暂停。
>
> **2026-11-14 X V1.4 现行运营基线（数量延续 V1.3）**：以 [X 唯一 SOP V1.4](../01-Strategy/X-Original-Content-Rewards-Growth-V1.md) 为权威，每日目标为 **A灵感泛娱乐40条+B灵感AI科技40条+C时间线AI科技80条=160条合规人工回复**，以及 **同一个X账号中文20条+英文4条=24条原创发布目标**，允许非技术选题。旧每日1–3原创/5–10互动/50–65分钟及恢复期3–4条/周均为历史，不得误作当前上限。实际发送须逐条人工审查，禁止高频重复/无关/骚扰和自动化批量发送。详见 [更新后的每日模板](../90-Templates/x-original-rewards-daily-review.md)。
>
> **2026-10-26 X 历史恢复治理记录（频率建议已被 2026-11-10 新实验替代）：** X 执行仓当时使用的 [14 天增长恢复协议](https://github.com/Xander-Xai/X-SuperPlay-X-Growth-OS/blob/main/docs/X-GROWTH-RECOVERY-2026-10-26.md) 在试验期间优先适用于 X 选题与节奏；不改变此处跨平台的分层权威。用户确认 2026-10-26 三篇 X 作品已人工发布，但还未取得真实 X URL/发布时间/后台指标，因此状态为 `reported_published_url_pending`，**不是 verified published**。优先记录真实链接、同年龄快照、账号级 follower 时序与账号角色/ICP，缺失不可补零。不推断限流，不用重复发布或自动互动追涨粉。试验每个 X 账号 3–4 原创/周为人工可调整上限建议，不是算法黄金频率，同时服从 ContentOps Founder 每周 6–10 小时全平台预算。
>
> **执行路由更新（2026-11-12）：** X 执行仓改为 [`X-SuperPlay-ContentOps` 的 X 项目](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/tree/main/projects/x-growth-en)；原 `X-SuperPlay-X-Growth-OS` 仓名在已认证账户下已无法解析，其恢复协议与运营模板未迁入，**不作为当前执行事实源**。ContentOps 侧 X 为 `INTEGRATED / MANUAL_ONLY`，其 90 天方案仍为 `PROPOSED / OWNER_REVIEW_REQUIRED`。

---

# ContentOps 全生命周期最小运营手册：从 X 跑通，再延伸到九平台

> 本手册是 `ContentOps-42-Day-Growth-Sprint.md` 的**执行补充**，不建立第二个独立增长战略；先手工形成可追溯闭环，再申请自动化权限。初始 MVP：X + 1 个已 Active 的中文平台，只用用户当前能够登录核验的官方后台。

## A. 首日准备（约 45–90 分钟，单次）
> 可直接复制的运营表单：[每周复盘](../90-Templates/weekly-contentops-review.md)、[平台指标权限核查](../90-Templates/platform-metric-access-checklist.md)、[可追溯快照](../90-Templates/metric-snapshot.yaml)。优先复用原有字段；不要把一个账号的未知权限写成所有平台都支持。


1. 先阅读 [长期主义与平台合规原则](../01-Strategy/Sustainable-Creation-and-Platform-Compliance-20261113.md) 并主动提醒 Founder；再打开本库 `README.md`、`03-Execution/Platform-Operating-Matrix.md`、`03-Execution/ContentOps-42-Day-Growth-Sprint.md`，保留现有 Account Role、平台状态、真实工时和质量门禁。
2. 在执行库（当前 X 为 `X-SuperPlay-ContentOps` 的 `projects/x-growth-en`）建立或补充真实发布回执；只有 URL + 可访问证据才能写 `published`。
3. 选 `topic_cluster=A/B/C`、`packaging=R/C/Q`、目标受众、具体问题、主 CTA。一次实验主要只改变一种因素。
4. 检查各平台实际账号能看见哪些指标、能否 CSV 导出、能否官方 API/OAuth、授权状态与限制；填写能力矩阵，不可假设有权限。
5. 如果历史不足20条：标注 `cold_start=true`，逐条保留 24/72 小时快照，不宣称统计意义上的 Top 25%。
6. 仅公开虚构/示例记录，真实私信、客户信息、Cookie、token、账号报表原件必须存放受控私有资产，公开仓库只放聚合脱敏数据。

## B. 每日 X 当前操作（V1.4 高强度目标）

| 当前步骤 | 每日目标 | 说明 |
|---|---:|---|
| A组人工回复 | 40 | 灵感模块 · 泛娱乐热点；语境相关、非骚扰，实际发送需有人审和真URL |
| B组人工回复 | 40 | 灵感模块 · AI科技热点；真实观点、技术机制或可验证问题 |
| C组人工回复 | 80 | 时间线 · AI科技相关；优先真实关系和具体讨论，不能机械模板 |
| 中文原创发布目标 | 20 | 与英文相同的唯一X账号，语言zh；人审后按真实URL计已发 |
| 英文原创发布目标 | 4 | 与中文相同的唯一X账号，语言en；图片/证据/人审门禁仍生效 |

**实际工时应记录**，不能预设旧25–45/50–65分钟足以完成。按来源/账号分别记录候选、合格、真实已发、跳过，不为目标量发送无关回复。下面的旧低容量流程仅作历史资料参考。

### B.1 历史低容量示例（非现行执行配额）

| 场景 | 行动 | 回执 |
|---|---|---|
| 选题（5 min） | 从真实工程/官方更新挑选 **1** 个可验证观点，尽量依托项目实测，不为追热点造事实 | `source_id + source_refs` |
| 创作与审查（10–20 min） | 一条英文原创 Post + 可选英文图；不足以讲清楚才做最多3条 Thread。核验截图、数字、源码、商标/版权与声明 | `experiment_id + claim_qc` |
| 发布（3 min） | 人工确认通过 X 发布；复制真实 URL，记录时间/时区 | `post_id/url/status=published` |
| 社区（5–10 min） | 人工回复本帖有内容的问题；阅读相关细分话题，参与专业讨论，不能机械或自动回复 | `question/intent log` |
| 收数（3–5 min） | 处理到期的前期帖子 T+24h、72h、7d 数据，不以随机截图代替固定窗口 | `snapshot_id` |
| 收尾（2 min） | 记工时、失败、下条候选，不做多平台独立内容生产 | `time_cost / next_test` |

当前 X 执行事实源是 [`X-SuperPlay-ContentOps` 的 X 项目](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/tree/main/projects/x-growth-en)，其 `projects/x-growth-en/` 下的 posts、receipts、资格快照与周复盘模板承接专属执行（该仓为 `INTEGRATED / MANUAL_ONLY`：离线门禁产出待人工发布的包，不接 X API、不摄取指标）。旧私有 `X-SuperPlay-X-Growth-OS` 已无法解析，不作为执行事实源。此处不声称已接入 X API 或账号分析。

## C. 数据记录（优先复用现有 YAML；CSV 是兼容视图）

**每一行内容索引必须有**：
```yaml
content_id: CT-YYYYMMDD-NNN
source_id: SOURCE-...
experiment_id: EXP-...
platform: x
account: x-superplay-english  # 唯一已接入X账号的历史兼容别名
format: single_post
topic_cluster: A | B | C  # 仅内容簇，不代表多个X账号
packaging: R | C | Q
audience: null
hook: null
cta: null
proof_level: L0 | L1 | L2 | L3
permission_status: public | authorized | private_do_not_publish | unknown
published_at: null  # ISO 8601 + timezone
publish_status: draft
platform_post_id: null
post_url: null
founder_minutes: null
organic_paid: organic | paid | mixed | unknown
```

**每个内容 × 时间窗口追加不可覆盖的快照**（避免一个 updated_at 混掉旧值）：
```yaml
metric_snapshot_id: MS-YYYYMMDD-NNN
content_id: CT-YYYYMMDD-NNN
window: T+24H  # 另记 T+2H / T+72H / T+7D
observed_at: null
metric_source: native_manual | official_api | native_export
metric_definition_version: 2026-10
data_access: available | partial | unavailable
missing_reason: null
timezone: null
impressions: null
views: null
platform_engagements: null
profile_clicks: null
link_clicks: null
follows_attributed: null
account_net_follower_change: null
qualified_signal_count: null
comments: null
shares: null
saves: null
watch_time_or_retention: null
notes: null
```

**重要**：`null ≠ 0`；`impressions ≠ unique reach`；YouTube 的 Thumbnail impressions 与 X 的 Post impressions **不是**同一分母；周粉丝净增长 ≠ 特定帖子的粉丝归因。数据只能在定义相同且窗口一致时比较。

**问题信号**：依现有 `market_signal` 模板记录 `signal_id/content_id/平台/时间/问题类别/是否求资料/是否明确求帮助/是否主动谈预算/脱敏摘要/后续行动`，不要在 GitHub 保存可识别个人的原话或 DM 截图。Signal 进入 OPC 仍需经营证据标准。

## D. 周日 30–45 分钟复盘模板

1. **数据质量 5 min**：真实 URL 比例、四个年龄窗口完成率、字段缺失率、官方导出/账号截图来源、人工耗时。
2. **Reach 5 min**：按同平台同格式排列 24h/72h 曝光，排除付费流量；不与跨平台曝光硬比较。
3. **Consumption 5 min**：YouTube CTR/前30秒、抖音完播/停留、小红书收藏/搜索、X 互动/主页点击（仅采到才看）。
4. **Intent 10 min**：有几个去重技术提问、索取模板、请求部署、报价/试点请求？引用 Evidence ID，绝不把全部评论视为需求。
5. **Efficiency 5 min**：本周 Founder 总工时、每条分钟数、每有效问题信号工时、1个母资产生成几个合格平台版本。
6. **Decision 5 min**：每个 Content Family 仅一个 `EXPLOIT / REPACKAGE / RE-EXPLORE / RETIRE / INCONCLUSIVE` 决定，说明证据、替代解释、下周主要变量、何时再观察。
7. **Commercial handoff 5 min**：符合条件的需求候选人工送 OPC；只在 OPC 经批准后才写报价/试点/付款事实，禁止本库自动晋升 PD 状态。

**四象限行动**：
- 高曝光、高有效信号 → 系列化相同价值类型，不直接克隆重复帖。
- 低曝光、高有效信号 → 优先换标题/开头/发布语境/适配平台。
- 高曝光、低有效信号 → 检查不相干受众、简介和 CTA，设置获客内容预算上限。
- 低曝光、低有效信号、高工时 → 停止这类制作，记录失败与未来重启触发。

小样本：写 `inconclusive`；推测“算法限流”时先排查账号资格、作品合规、时间窗口和内容需求，不作无证据的断言。

## E. 按阶段学习平台（每次完成一个真实作品，不只是看教程）

| 阶段 | 平台 | 官方入口与任务 | 能力验收 |
|---|---|---|---|
| 当前（第1周） | X | [X 数据分析说明](https://business.x.com/en/help/campaign-measurement-and-analytics/tweet-activity-dashboard)、[X 自动化政策](https://help.x.com/en/rules-and-policies/x-automation) | 3–7个真实 post URL；可得的数据手工记录；1份周复盘；所有评论人工回复 |
| 中文探索（第2周起） | 抖音 | [创作者中心](https://creator.douyin.com/)、[开放平台权限表](https://open.douyin.com/platform/resource/docs/accession-guide/type-and-permission) | 至少1个真实实验视频、7日快照、发现一处 Hook/停留弱点 |
| 中文探索 | 小红书 | [创作平台](https://creator.xiaohongshu.com/)、[社区公约](https://pgy.xiaohongshu.com/help/detail?id=1eda0a065dd894063c2e029a49e8f6a1&userType=4) | 1个同源原生图文笔记、1个真实搜索问题记录、收藏/需求复盘 |
| 复杂实验 | B站 | [创作中心](https://member.bilibili.com/)、[B站官方创作者生命周期](https://www.bilibili.com/opus/959811803783626806) | 1个带过程/失败/复现的长视频与指标记录 |
| 第二阶段 | 视频号 | 平台账号原生创作者助手 | 1个非机械搬运的业务价值版本、可验证导流动作 |
| 第二阶段 | 公众号 | [微信公众平台](https://mp.weixin.qq.com/) 与公众号开发者后台 | 1篇长文与资料索引，真实文章阅读/用户增长；先确认2026新版统计API |
| 第二阶段 | 知乎 | 平台创作中心 | 对一个真实技术问题作完整可信回答，记录追问 |
| 第二阶段 | CSDN | 平台创作后台 | 一篇 Error→Cause→Fix→Verification，链接真实代码/复现实验 |
| 有中文 Winner 后 | YouTube | [Studio Analytics](https://support.google.com/youtube/answer/9002587?hl=en)、[留存教程](https://support.google.com/youtube/answer/9314415?hl=en)、[官方指标API](https://developers.google.com/youtube/analytics/metrics) | 英文原生视频 1 个，记录 CTR/观看时长/首30秒留存及流量源 |
| 始终 | GitHub | 源码 + README + Issue | 复现可执行，外部读者能验证结论 |

每次学习：`官方指南（15min）→ 实际操作（30–90min）→ 指标读取（10min）→ 一页复盘（10min）`。累计真实作品后才增加下一渠道独立制作配额。

## F. 自动化成熟度与门禁

| 级别 | 允许的功能 | 晋级证据 |
|---|---|---|
| **V0 手工闭环** | Source→创作→人工发布→官方后台取数→每周决策 | 连续2周有真实发表回执 + 固定窗口快照 + 周复盘 |
| **V1 低风险辅助** | RSS/变更监测、自动排任务、人工导出CSV清洗、自动算同比/基线、生成复盘草稿 | 数据完整性稳定、人工能在10分钟内检查异常 |
| **V2 受控官方集成** | 某个明确账号/API scope 的只读指标获取、官方 OAuth/API 授权排期 | 账号范围、错误重试、去重、撤销权限、成本与合规验收 |
| **V3 跨平台扩展** | 多平台路由、可追溯指标、匿名 Signal 聚类、内容/商业关联 | 不同平台权限验证、真实时间节省、真实用户质量不下降 |

- X 自动化不使用网站脚本模拟操作；**AI 自动回复须 X 预先书面批准**，否则只做人审草稿。
- 国内浏览器/Cookie 发布工具仅供研究和合规单账号人工辅助评估，不允许绕过验证码、风控、平台权限、账号安全。
- 流量/账号指标自动收集必须以官方开放权限和用户授权为前提；失去权限时停止采集，不以爬虫规避。
- 任何内容的商业转化未经 OPC 确认不能记为付费成功。

## G. 最小交付验收（14 天）

- [ ] 至少 7 个**真实** X 作品或明确记录为什么不足（质量高于凑数）。
- [ ] 每个 `published` 都有可访问 URL；至少一个 T+24h 和 T+72h 快照。
- [ ] 对所有可得字段有 `source/window/definition`；缺失记录 `null`。
- [ ] 每天能说明相关评论是否带来真实下一步（问题、资料请求、复现、咨询）；有脱敏记录。
- [ ] 至少 2 次复盘；每次有一个可验证的下周主要实验变量。
- [ ] 账号关注净增长与单条帖子表现分开记录。
- [ ] 总工时受控；没有未经授权的发布/互动脚本。
- [ ] 只有经授权的商业信号回流 OPC，绝不把曝光当商机。
- [ ] 根据复盘决定保留、重包装、降低频率、退出的内容方向，而非只统计发布数量。

## H. 证据缺口及下一个可开发的最小任务

**优先开发** `Read-only Metric Importer`（读 CSV/人工导出）和 `Weekly Review Generator`：
- 输入：`posts.csv` + `metric-snapshot.yaml` / 原生数据导出（经确认）；新数据只追加不可覆盖；字段定义版本固定；
- 处理：ID校验、重复URL检查、同龄窗口聚合、缺失标记、滚动基线、Signal人工标签、工时；
- 输出：含所有作品链接、四象限建议、数据完整性和反例的 `WEEKLY-REVIEW.md`；
- **不调用发布API，不自动评论，不操作私信，不修改 OPC 商业事实。**

当且仅当它能在真实数据集上正确复现人工周报、没有重复计数、明确空值处理，才进入 n8n/官方 API 集成评估。