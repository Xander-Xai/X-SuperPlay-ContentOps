# X 平台执行 Playbook

> **唯一执行优先级（2026-11-13 同步）**：以 [X SOP V1.1 的执行口径优先级](../../01-Strategy/X-Original-Content-Rewards-Growth-V1.md#执行口径优先级2026-11-13统一全-x-模块) 为准；Strategy 的 1–3/day 是整体试验区间，**不能覆盖 ContentOps 当前 X 账号 DNA 的 3–4/week、最多 1/day**。本 Playbook 是摘要，不得定义第二套配额、X 评分阈值或自动发布资格。B/C 来源实验详见 [专项实验](../X-Inspiration-vs-Timeline-Growth-Experiment-20261113.md)，实际测量参见 ContentOps 的本地 X Learning 手册。

> **2026-11-10 当前阶段性优先级**：以 [Original Content Rewards 资格冲刺与增长闭环 V1.1](../../01-Strategy/X-Original-Content-Rewards-Growth-V1.md) 为当前 X **阶段实验**：非回复原创主帖优先，早期总体计划曾提出前 14 天约 2 条/天、试验区间每天 1–3 条，**并非单账号执行配额**；具体账号先按 DNA 执行，例如 x-superplay-english 每周 3–4 条原创、每天最多 1 条；人工精选评论辅助关系建设；**Creator Studio 滚动 90 天合格曝光**为资格主指标。策略目标不自动覆盖 ContentOps 当前账号 DNA 中已声明的每周 3–4 条、每天最多 1 条英文原创执行上限，**不废除**旧实验对净掉粉、内容质量、账号角色、真实 URL、人工审查和 Founder 预算的风险约束。
>
> **历史记录**：2026-10-26 曾因作品数据差/净掉粉启动 [14 天恢复实验（执行仓历史链接）](https://github.com/Xander-Xai/X-SuperPlay-X-Growth-OS/blob/main/docs/X-GROWTH-RECOVERY-2026-10-26.md)。该仓名在已认证账户下已无法解析（2026-11-12 核验），其恢复协议、DAILY-OPERATIONS 与 WEEKLY-REVIEW 模板未迁入当前执行仓，因此**不声明该实验已经结束或代码已经同步**；原记录仅为此前策略背景，其低频、低质量门槛与 Founder 预算约束继续作为有效风险约束。

## 平台职责与账号隔离

- 状态：`Experiment`，暂不提升为全平台 Active。
- 主任务：原创首页合格曝光、公开实验室、真实 AI/科技/商业讨论、与目标用户建立信任。
- 执行事实源：[`X-SuperPlay-ContentOps` 的 X 项目](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/tree/main/projects/x-growth-en)（2026-11-12 路由变更；原 `X-SuperPlay-X-Growth-OS` 已无法解析）。ContentOps 自身将该平台标为 `INTEGRATED / MANUAL_ONLY`：离线门禁产出待人工发布的包，**没有**返回 `PUBLISHED` 的分支，`PublishMode.API` 会抛错，也不摄取任何指标。其 [X 90 天实验方案](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/main/projects/x-growth-en/original-content-rewards-90d.md) 在 ContentOps 侧仍标记 `PROPOSED / OWNER_REVIEW_REQUIRED`——**其存在不证明方案已批准、已真实发布或已获得 X 平台数据访问**。
- **两个账号必须分别标记 `Explore / Build`**，不把粉丝、Creator Studio 进度、作品或认证资格跨账号合计。
- 与跨平台母战略关系：本次是 X 平台阶段目标偏移，不代表更改 WS-008 的 OPC/商业事实源或自动调整其他平台配额。

### 账号与语言（ContentOps 侧实际绑定）

ContentOps 的 X 项目 `x-growth-en` 绑定的是 `account_slug: x-superplay-english`，`language: en`，`role: Grow`，`publication_mode: MANUAL_ONLY`，`status: DRAFT`；其 `vendor` 指向 `vendor/x-growth-os`（旧 Growth-OS 资产已作为 vendor 并入）。**不能未经核实把这个英语项目默认为所有 X 账号或已批准的双语账号**：先核实实际 handle、Explorer/Builder 角色、语言与 ICP。若确认同一账号双语，需记录一次明确批准的语言实验；若为不同账号，则各自独立基线、独立内容与快照。

> **ContentOps 执行资产**：[`x-organic-growth-operator` Skill](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/main/skills/x-organic-growth-operator/SKILL.md)（发现—写作—发布—测量的人工编排流程）、`scripts/x_growth_pipeline.py`、`src/contentops/publish/x_growth_bridge.py`、`projects/x-growth-en/templates/` 下的 posts / 账号快照 / 指标快照 / 奖励资格快照 CSV 与周复盘模板。

## 双目标（资格优先，转粉/商业为后续闭环）

当前 P0：Creator Studio 的滚动 90 天合格曝光；P1：相关粉丝、主页访问、专业信任；P2：业务咨询/真实商业信号，按 OPC 人工审核。本仓的**70/20/10 运营资源框架**与**50/35/15 当前主帖选题比例**分母不同；另有**40/35/25 AI Builder 长期垂直内容轴**作为未来可切换主题实验，不能机械相加。完整解释见 [SOP V1.1 第十一章](../../01-Strategy/X-Original-Content-Rewards-Growth-V1.md)。

2026-10-08 的 Phoenix 停留预测、10-13 的完整阅读检索更新提供方向，但没有“固定互动权重保证流量”的官方公式。主页建议优化头像、简介、封面和可复核置顶帖；若面向海外技术受众优先测试原生英文并保持主语言稳定。每天定点记录 Q；辅助记录普通曝光、主页访问、账号关注净变与相关咨询（不可跨归因）。

## 选题与原生表达

初始测试：热点观点与科技新闻 50%，AI 工具/工作流/商业化 35%，Build in Public 与独立实测 15%。全部为**实验假设**，避免机械追热点。

```text
可核验的发现 / 新角度 / 明确问题
→ 一句话观点和具体上下文
→ 1–3 项证据、亲测、反例或可复用方法
→ 可选原创图/视频/截图（版权已检查）
→ 自然讨论入口
```

- 先做原生英文价值表达，除非实际账号受众数据证明中文更好。
- Explorer 侧重点：新 AI 能力、工具实测、AI 机会；Builder：工程复现、Agent/RAG、失败与可靠性。
- 文本、图、视频、文章都可做原创；**不声称“只要主帖就必然合格”**，需满足实际平台奖励标准。
- 不依靠大量未核验截图、改写搬运、低增值聚合或机械引战获取曝光。

## 最小内容结构与形式

与 [完整 SOP](../../01-Strategy/X-Original-Content-Rewards-Growth-V1.md) 一致，四种结构都要测试：**A 热点观点（事件→事实→判断→讨论）**、**B 工具实测（工具→测试→成本/效果→人群）**、**C 争议讨论（常见观点→反证→结论）**、**D 清单教程（痛点→解决方案→步骤→实测）**。

每日计划为 10 分钟选题 + 20–30 分钟原创主帖 + 10–15 分钟人工精选评论 + 5 分钟维护自己帖子 + 5 分钟后台记录，**合计约 50–65 分钟**；预算不能保证每天 3 条，质量优先。该 50–65 分钟是 Strategy 的整体参考时间预算；具体 x-superplay-english 仍遵守账号 DNA：每周 3–4 条原创、每天最多 1 条、社区 10–15 分钟，实际资源不足则优先质量与求职。

## 人工最小 SOP

1. 选题与证据 10 分钟：找可核实事实与原创增量。
2. 主帖创作、审核与人工发布约 20–30 分钟；前 14 天以用户原计划约 2 条/天试验；质量/工时不允许时退到 1 条，并记录执行偏差；后续按证据测试最多 3 条/天。
3. 人工精选参与 5–10 条以内相关主帖（参考范围，非强制配额），重质量并保留真实后续问题；筛选、评论和复盘按下方「X 时间线互动 SOP」执行。
4. 保存真实发布 URL 和 UTC/本地时区。
5. 每天定点记录 Creator Studio 资格 Q；同时保留同龄普通作品曝光、净增粉丝、人工耗时。
6. 每 7 天复盘，14 天决定保持、扩量、改包装或降频。

具体字段与日期化基线见：[每日记录模板](../../90-Templates/x-original-rewards-daily-review.md)。

> **2026-11-12 发布前后互动补充（非独立配额）**：见 [跨平台冷启动 SOP V1.2 §10](../Cross-Platform-Cold-Start-Distribution-SOP.md#10-发布窗口互动-sop-v12发布前后及时交流而非必须聊到热闹)。自帖真实提问优先、发布前对外串门可选，不存在“前30分钟刷评论否则不推流”的官方通用门槛；所有动作计入本 Playbook 既有 10–15 分钟外部社区 + 5 分钟自帖回复预算。此补充不变更 X V1.1 的资格 Q、主帖优先、双账号分离或 H/L 实验主变量。

## X 时间线互动 SOP｜主动发现 → 专业讨论 → 复盘

> **定位**：时间线互动是 P1「相关受众、专业信任」的辅助动作，不能替代 P0 原创非回复主帖和 Creator Studio 滚动 90 天合格首页曝光 `Q`。回复曝光、点赞、主页访问和普通浏览量**不等于**资格 `Q`；不靠评论数量证明增长。使用现有每日约 10–15 分钟人工社区预算，不新增强制任务。

1. **确定账号与受众**：每次只对应一个账号、`Explore / Build` 角色和主语言，两账号指标不混算。Explore 关注 AI 新能力、工具实测、现实场景；Build 关注 Agent / RAG、开源实践、部署、工程可靠性。
2. **发现候选讨论**：从 **For You（为你推荐）**、**Following（正在关注）** 及 AI/Agent/工作流等关键词搜索进入原帖；按主题相关性、目标读者匹配、讨论质量、可核验来源、自己能否提供新增价值筛选。大 V 粉丝数、热度或蓝 V 身份不是唯一标准。
3. **决定参与或跳过**：评论至少提供一种实质增量：①有依据的补充观点；②确有发生的项目经验；③针对事实的反例与边界；④推动问题解决的具体提问。来源不明、无新信息、无关引流、恶意引战或涉隐私风险时直接跳过。
4. **人工表达与后续互动**：阅读原帖及上下文，在目标账号主语言下写自然表达；AI 可辅助拟稿，不得编造实测/数据，本人核实并决定是否亲自发布。只对真实回应继续交流；点赞、引用或关注以内容价值为依据，不为凑数量。
5. **记录有意义的证据**：沿用现有模板保留账号别名、原帖 URL、本人评论 URL、主题、互动方式、实际时间/时区、观察时间、后续有价值的回复或需求信号，以及有数据权限时的账号级变化；隐私内容脱敏处理。缺数据标 `unknown` 而非 0；**不得把账号净增粉归因到某条评论**，不得把回复普通曝光换算成资格 `Q`。
6. **每 7 天复盘**：对比专业交流、真实问题/资料请求、互动工时及可得指标；识别高价值主题和低效互动，选择 `CONTINUE / ADJUST / PAUSE / INCONCLUSIVE`，下一周期一次优先只调整一个实验变量。缺少可靠证据时不推断算法增权、粉丝归因或收入成果。

**每日参考**：在原定约 10–15 分钟社区时段，精选参与最多约 5–10 条相关讨论（试验参考，**不是 KPI 或必须刷满的配额**）；没有合适内容可以不评论，优先维护自己原创主帖下的真实提问。主帖产出与实际工作/健康预算仍优先。

**安全与权限**：禁止购买/交换互动、互粉互赞、重复模板评论、机械蹭热度、自动批量点赞/回复/关注及未经许可的私信。草稿不等于已发布；真实 X 操作及发布回执由人工核查。若出现明确商业需求，仅把脱敏信号通过现有流程交 OPC，不在这里创建第二套商业台账。

**现有权威不变**：具体原创频率、资格指标与策略依 [X 增长 SOP V1.1](../../01-Strategy/X-Original-Content-Rewards-Growth-V1.md)；记录按 [X 每日与周复盘模板](../../90-Templates/x-original-rewards-daily-review.md) 和 [生命周期运营手册](../ContentOps-Lifecycle-Operations-Runbook.md)。本节仅细化上方「人工最小 SOP」第 3 步，**不另建发布流程、指标定义或自动化系统**。

**2026-11-12 人工互动观察（候选实验，不变更现有配额）**：[分组人工互动与正向反馈验证卡](../X-Operator-Feedback-and-Interaction-Pilot-20261112.md) 将“20 条候选消息一组”定义为筛选/复盘单位，不是实际发送数量或平台最优配额；AI 辅助理解与拟稿，人工负责真实性、交流和发布。仍遵守上述每日预算、主帖优先和平台规则。

## 转粉/长期增长的补充操作

- **人工 5 秒主页检查**：新访客能否理解领域、你提供什么、有何可复核的项目/成果、为什么应该关注。
- **五类原创形式**：工具实测、争议观点、教程清单、真实构建日志、商业拆解。A/B/C/D 四种内容结构继续有效，可按内容类型组合。
- **候选发布时间**：北京时间 09:00 / 12:30 / 21:00，作为实验不当作算法黄金时间。
- **转粉数据**：主页访问率、账号关注净变化、可归因关注转化（仅官方确有数据时）、已认证关注者变化；短期资格Q与长期转化分开核算。
- 30天分四周：完善主页和内容样本 → Hook/媒体/互动 → Thread/构建日志 → 保留赢家并测试真实咨询，详见主 SOP 第十一章。

## 评价与决策

- 第一指标：Creator Studio 的滚动 90 天合格首页曝光 `Q`，日变化 `ΔQ` **仅是净变化，不代表新增曝光**。
- 第二指标：已认证关注者变化、真实主帖普通曝光、页面访问与人工评论产生的有效关系。
- 诊断指标：Topic/Hook/Media/语言、自然/付费、年龄窗口、制作分钟、账号净粉丝变化。
- **不能从 Blue-check 的点赞/评论推算其首页曝光资格**；回复曝光不会计入奖励资格。
- 连续 14 天无有效合格进度且净掉粉/工时超标：降低密度、复核受众和主题，不靠自动互动造量。
- 未有后台可复核数据时结论为 `INCONCLUSIVE`；避免声称限流或算法奖励特定行为。
- 商业需求信号继续走 OPC 的证据交接，不把奖励资格与收入直接等同。

### 账号级资格读数与帖子级指标的分离

ContentOps 的执行模板按官方 Creator Studio 字段名记录，**不得用帖子级普通 impressions 或总粉丝数估算资格**：

| 层级 | 字段 / 口径 | 说明 |
|---|---|---|
| 账号级资格 | `verified_followers`、`verified_home_timeline_impressions_rolling_90d` | 资格门槛读数；滚动窗口，超期掉出 |
| 账号级普通 | `total followers` 与净变化 | 与认证关注者分开核算，不互相换算 |
| 帖子级内容反馈 | 同龄窗口的普通 impressions、replies、reposts、profile clicks、真实技术问答 | 用于诊断包装效果，不进资格门槛 |

回复曝光不计入奖励门槛；不批量自动评论/点赞/互粉。高曝光无真实反馈则改 ICP/表达，高相关问题而低曝光则改包装，低覆盖/信息缺失则保持 `INCONCLUSIVE`。发布频率与比例都是受控假设，不是平台秘密算法。

### 90 天执行阶段（与资格窗口一致）

- D0–14：账号与资格核实、历史对账、语言/ICP 与恢复期指标基线；
- D15–30：同受众测试真实开发经验与技术拆解；
- D31–60：系列化独立原创，提高可复现内容质量；
- D61–90：滚动窗口资格核验、审核申请准备或合理降级。

该阶段划分来自 ContentOps `projects/x-growth-en/original-content-rewards-90d.md`，该方案在 ContentOps 侧仍为 `PROPOSED / OWNER_REVIEW_REQUIRED`，未获批准前不作为已排定的执行计划。

## 证据和规则

- [X 原创奖励政策](https://help.x.com/en/using-x/original-content-rewards)（2026-11-10 复核）
- [X 真实性规则](https://help.x.com/en/rules-and-policies/authenticity)
- [X 自动化规则](https://help.x.com/en/rules-and-policies/x-automation)（2026-11-10 复核）
- [For You 推荐机制](https://help.x.com/en/resources/recommender-systems/for-you-home-timeline-recommendations)
- [本仓平台来源登记](../../04-Research/Platform-Mechanism-Source-Registry.md)
- [ContentOps X 90 天方案（PROPOSED / OWNER_REVIEW_REQUIRED）](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/main/projects/x-growth-en/original-content-rewards-90d.md)

**本轮文档不代表发布了 X 内容、读取了 Creator Studio 后台数据、取得平台批准或实施了自动化。**

## 2026-11-12 反平台锁定与低成本获客（附加策略）

- **现有资格 Q 主指标及 50–65 分钟/天的已批准试验未被覆盖**。当求职/现金流与高频运营冲突时，可在周复盘记录理由后，评估启用 **最多 30 分钟/天的低容量获客候选档**；它不是另一组叠加配额，无法保障每日 2 条主帖。
- 路线：X 原创触达 → 主页与置顶作品 → GitHub/Demo 证据 → 自愿咨询和脱敏问题 → OPC 人工商业审核。**不是** X 曝光 → 自动计算收入；不能把私信视为已付费客户。
- 最小日动作：真实项目提炼原创观点约 10 分钟、人工高价值讨论约 10 分钟、回复约 5 分钟、数据/工时记录约 5 分钟；无可证内容可不发，额外视频生产时间必须计入总工时。
- 30 天按周核对主页/入口 → 技术证据与真实反馈 → 跨平台原生复用 → 成本、合格咨询与 OPC 商业事实。每周只调一个变量；无有效信号先调整 ICP/Proof/CTA，必要时降频。
- 复盘至少记录人工小时、实付/增量成本、真实信号、可复用资产、经 OPC 核验的现金事实。**不为猜测的平台分成升级订阅**。详见 [X 唯一完整 SOP 第十二章](../../01-Strategy/X-Original-Content-Rewards-Growth-V1.md#十二平台依赖与自主商业化复盘2026-11-12)；账号模板沿用现有记录，不增建 CRM。
