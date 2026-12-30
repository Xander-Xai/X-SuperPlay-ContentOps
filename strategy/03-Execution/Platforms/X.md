# X 平台执行 Playbook（V2.0-R1）

> **启动前提醒：守规则、做原创、稳节奏、重反馈、持续迭代。** [跨平台长期主义原则](../../01-Strategy/Sustainable-Creation-and-Platform-Compliance-20261113.md)约束全部选题、互动与发布。本 Playbook 是 [X SOP V2.0-R1](../../01-Strategy/X-Original-Content-Rewards-Growth-V1.md) 的执行摘要；出现冲突时以 SOP 为准。允许人工跳过、降频、暂停并在周复盘修正。

> **当前口径（2026-12-20 两账号拆分）**：两个已登记 X 账号按账号属性与语言分工——`x-superplay-1024`（X超玩·1024，Explore，中文）负责中文内容，`x-superplay-future-intelligence`（X超玩·未来智能，Build，英文）负责英文内容；每日原创**实验目标 2 条、允许 0–3 条**（每账号实验起点）；每日互动**约 25 分钟（预计 5–15 次，20 次仅作参考上限）**；两个账号合计人工工作**≤120 分钟/天**；**纯文字优先**；`MANUAL_ONLY`。V1.4 的 160 条回复（A40/B40/C80）、24 条原创（中20/英4）、强制 1600×900 图卡、回复间隔 2 分钟与同日中英混发禁令**均已降级为历史**，不再作为现行要求。

> **业务目标独立于数量：** P0 Creator Studio 合格首页曝光 Q（资格），P1 相关关注与专业信任，P2 真实商业线索。回复曝光不计入 Q；草稿不计作已发布；普通曝光、每个账号级的资格曝光与收益三者分开记录，不得换算。

## 平台职责与双账号边界

- 状态：`Experiment`，不提升为全平台 Active。
- 主任务：原创首页合格曝光、公开实验室、真实 AI/科技/商业讨论、与目标用户建立信任。
- 执行事实源：[`X-SuperPlay-ContentOps` 的 X 项目](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/tree/main/projects/x-growth-en)（2026-11-12 路由变更）。ContentOps 自身将该平台标为 `INTEGRATED / MANUAL_ONLY`：离线门禁产出待人工发布的包，**没有**返回 `PUBLISHED` 的分支，`PublishMode.API` 会抛错，也不摄取任何指标。其 [X 90 天实验方案](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/main/projects/x-growth-en/original-content-rewards-90d.md) 在 ContentOps 侧仍标记 `PROPOSED / OWNER_REVIEW_REQUIRED`——**其存在不证明方案已批准、已真实发布或已获得 X 平台数据访问**。
- **X 是 Explore/Build 两个账号的图文工作流平台之一**，不独立于账号属性：`x-superplay-1024`（Explore，中文）与 `x-superplay-future-intelligence`（Build，英文）各自是一个实际 X 账号，各自记录 Creator Studio 资格 Q、认证关注者与 90 天窗口，不跨账号合并；不存在第三个 X 账号。

### 账号与语言（ContentOps 侧实际绑定）

ContentOps 的账号配置在 `config/accounts/x-superplay-1024.json`（Explore，`language: zh`，已确认 handle `XanderShi_`）和 `config/accounts/x-superplay-future-intelligence.json`（Build，`language: en`，已确认 handle `Xandersenai`），两者都携带按语言拆分的 `x_editorial` 块。兼容配置 `projects/x-growth-en` 与旧 slug `x-superplay-english` 仍保留用于历史链接与测试，其已确认的历史 handle（`XanderShi_`）归属 `x-superplay-1024`（见 ContentOps `tests/test_x_runtime.py`）；**新内容按主账号 slug 分发，不再新增第三个双语账号**。真实 @handle 仍须从本人实际发帖 URL 分别核对两个账号。

> **ContentOps 执行资产**：[`x-organic-growth-operator` Skill](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/main/skills/x-organic-growth-operator/SKILL.md)（发现—写作—发布—测量的人工编排流程）、`scripts/x_growth_pipeline.py`、`projects/x-growth-en/templates/` 下的 posts / 账号快照 / 指标快照 / 奖励资格快照 CSV 与周复盘模板。

## 每日口径与形式

| 项目 | V2.0-R1 |
|---|---|
| 每日原创 | 每账号实验目标 2 条，允许 0–3 条，可少发/跳过；两账号共享人工预算 |
| 每日互动 | 约 25 分钟；预计 5–15 次；20 次仅参考上限 |
| 全部人工工时 | 两账号合计 ≤120 分钟/天（含 S0 核验与复盘） |
| 默认形式 | 纯文字 `post_format=text` |
| 语言 | 账号固定：1024 只发 zh；未来智能只发 en；不混合、不跨账号合并统计 |
| 外链位置 | 实验变量（主帖 / 自评 / 不放） |
| 发布 | MANUAL_ONLY |

```text
可核验的发现 / 新角度 / 明确问题
→ 一句话观点和具体上下文
→ 1–3 项证据、亲测、反例或可复用方法
→ 可选真实截图（版权已检查）
→ 自然讨论入口
```

- 纯文字执行仓声明 `post_format=text`，无需图片与 ALT；真实截图/实测声明 `post_format=image`，必须有真实图片与准确 ALT。两类均须原创、事实与版权核查、人工审核、真实发布回执。
- 中文内容由 1024 账号原创，英文内容由未来智能账号原创；不把同篇翻译同时发到两个账号。Explore/Build 同时是账号属性与选题边界。
- 不依靠未核验截图、改写搬运、低增值聚合或机械引战获取曝光。

## 人工最小 SOP

1. 人工发现候选、核实语境与事实；记录候选数、审核通过数、实际发送数、跳过数与真实分钟。
2. 原创：题材可宽泛，每条具有独立观点；纯文字或真实截图均可；全部由**对应账号本人**人工审核发布（1024 发 zh，未来智能发 en）；无真实发布 URL 不计已发。
3. 互动：逐帖判断相关性、独创性与人工表达；候选不足则少做或不做，并记录偏差。
4. 保存真实发布 URL 和 UTC/本地时区。
5. 每天定点记录 Creator Studio 资格 Q；同时记录普通作品曝光、净增粉丝、人工耗时。
6. 每 7 天复盘并可决定 CONTINUE / ADJUST / PAUSE / INCONCLUSIVE；14 天可复核，不是强制等待。

具体字段与日期化基线见：[每日记录模板](../../90-Templates/x-original-rewards-daily-review.md)。

> **发布窗口互动**：见 [跨平台冷启动 SOP V1.3 §10](../Cross-Platform-Cold-Start-Distribution-SOP.md#10-发布窗口互动-sop-v13发布前后及时交流而非必须聊到热闹)。发布前后有真实问题可答，没有就停止；此动作计入 120 分钟人工工时，不叠加为另一套回复配额，也无“发布前30分钟必须聊天”的官方门槛。

## X 时间线互动 SOP｜主动发现 → 专业讨论 → 复盘

> **定位**：时间线互动为 P1 相关受众与长期信任服务；V2.0-R1 用约 25 分钟预算做 5–15 次高质量互动，不设最低数量、不以 20 次为安全阈值。

1. **确定语言与受众**：中文内容走 `x-superplay-1024`，英文内容走 `x-superplay-future-intelligence`；每条记录语言、所属账号、目标受众与来源。
2. **发现候选讨论**：按 §8a 混合人工发现（灵感、For You、Following、搜索、Lists、热点、自帖评论区），AI/Agent/工作流等为例而非唯一赛道；按相关性、读者匹配、讨论质量、可核验来源、能否提供新增价值筛选。大 V 粉丝数、热度或蓝 V 身份不是唯一标准。
3. **决定参与或跳过**：按 §8a 选择八种策略之一；真实共鸣或贴合语境的幽默也可有价值，不能强制每条都技术化。来源不明、无新信息、无关引流、恶意引战或涉隐私风险时直接跳过。
4. **人工表达与后续互动**：阅读原帖及上下文，用中文或英文自然表达；AI 可辅助拟稿，不得编造实测/数据，本人核实并决定是否亲自发布。只对真实回应继续交流；点赞、引用或关注以内容价值为依据，不为凑数量。
5. **记录有意义的证据**：保留账号别名、原帖 URL、本人评论 URL、主题、互动方式、实际时间/时区、观察时间、后续有价值回复或需求信号，以及有数据权限时的账号级变化；隐私脱敏。缺数据标 `unknown` 而非 0；**不得把账号净增粉归因到某条评论**，不得把回复普通曝光换算成资格 Q。
6. **每 7 天复盘**：对比专业交流、真实问题/资料请求、互动工时及可得指标；选择 `CONTINUE / ADJUST / PAUSE / INCONCLUSIVE`；下一周期一次只调整一个实验变量。缺少可靠证据时不推断算法增权、粉丝归因或收入成果。

**安全与权限**：禁止购买/交换互动、互粉互赞、重复模板评论、机械蹭热度、自动批量点赞/回复/关注及未经许可的私信。草稿不等于已发布；真实 X 操作及发布回执由人工核查。若出现明确商业需求，仅把脱敏信号通过现有流程交 OPC，不在这里创建第二套商业台账。

### 互动专项 V1.0 执行入口（2026-12-10）
按 [唯一 SOP（§8a）](../../01-Strategy/X-Original-Content-Rewards-Growth-V1.md) 执行：认证用户优先、混合发现，REPLY_DRAFT/OBSERVE/SKIP；同语自然评论、本人可改、真实关系回访。约25分钟建议10/7/5/3（发现/自帖/关系/记录），可调或跳过；7天只选一个主变量。新来源只在既有私有备注观察，不伪装B/C；Q单独观测。每日记录与ContentOps周报共享事实来源，不新建台账。

## 转粉/长期增长的补充操作

- **人工 5 秒主页检查**：新访客能否理解领域、你提供什么、有何可复核的项目/成果、为什么应该关注。
- **内容结构**：工具实测、争议观点、教程清单、真实构建日志、商业拆解；A/B/C/D 四种结构继续有效，可按内容类型组合。
- **候选发布时间**：北京时间 09:00 / 12:30 / 21:00，作为实验，不当作算法黄金时间。
- **转粉数据**：主页访问率、账号关注净变化、可归因关注转化（仅官方确有数据时）、已认证关注者变化；短期资格 Q 与长期转化分开核算。

## 评价与决策

- 第一指标：Creator Studio 的滚动 90 天合格首页曝光 `Q`，日变化 `ΔQ` **仅是净变化，不代表新增曝光**。
- 第二指标：已认证关注者变化、真实主帖普通曝光、页面访问与人工评论产生的有效关系。
- 诊断指标：Topic/Hook/Media/语言、自然/付费、年龄窗口、制作分钟、账号净粉丝变化。
- **不能从 Blue-check 的点赞/评论推算其首页曝光资格**；回复曝光不会计入奖励资格。
- 连续 14 天无有效合格进度且净掉粉/工时超标：降低密度、复核受众和主题，不靠自动互动造量。
- 未有后台可复核数据时结论为 `INCONCLUSIVE`；避免声称限流或算法奖励特定行为。
- **冷启动高频稀释是待验证假设**：公开代码可见 2 小时窗口与作者多样性机制，但不得据此宣称“每天 X 条一定被降权”，也不得把算法权重换算成“1 举报抵消 N 赞”。任何权重引用须注明源码路径、commit 与上下文。
- 商业需求信号继续走 OPC 的证据交接，不把奖励资格与收入直接等同。

### 账号级资格读数与帖子级指标的分离

ContentOps 的执行模板按官方 Creator Studio 字段名记录，**不得用帖子级普通 impressions 或总粉丝数估算资格**：

| 层级 | 字段 / 口径 | 说明 |
|---|---|---|
| 账号级资格 | `verified_followers`、`verified_home_timeline_impressions_rolling_90d` | 资格门槛读数；滚动窗口，超期掉出 |
| 账号级普通 | `total followers` 与净变化 | 与认证关注者分开核算，不互相换算 |
| 帖子级内容反馈 | 同龄窗口的普通 impressions、replies、reposts、profile clicks、真实技术问答 | 用于诊断包装效果，不进资格门槛 |

回复曝光不计入奖励门槛；不批量自动评论/点赞/互粉。高曝光无真实反馈则改 ICP/表达，高相关问题而低曝光则改包装，低覆盖/信息缺失则保持 `INCONCLUSIVE`。发布频率与比例都是受控假设，不是平台秘密算法。

### 商业化阶段（与 SOP 第 11 节一致）

S0 准备（可与低成本 S1 并行）→ S1 探索 → S2 资格冲刺 → S3 首次到账 → S4 稳定经营 → S5 长期定位。具体进入条件、验收与停止条件以 [SOP 第 11–12 节](../../01-Strategy/X-Original-Content-Rewards-Growth-V1.md)为准。D0–90 的窗口划分来自 ContentOps `projects/x-growth-en/original-content-rewards-90d.md`，该方案在 ContentOps 侧仍为 `PROPOSED / OWNER_REVIEW_REQUIRED`，未获批准前不作为已排定的执行计划。

## 证据和规则

- [X 原创奖励政策](https://help.x.com/en/using-x/original-content-rewards)
- [X 原创奖励条款（2026-08-07 生效）](https://legal.x.com/en/original-content-rewards-terms)
- [X Video Kickstart Bonus](https://help.x.com/en/using-x/video-kickstart-bonus)（邀请制）
- [X 真实性规则](https://help.x.com/en/rules-and-policies/authenticity)
- [X 自动化规则](https://help.x.com/en/rules-and-policies/x-automation)
- [For You 推荐机制](https://help.x.com/en/resources/recommender-systems/for-you-home-timeline-recommendations)
- [本仓平台来源登记](../../04-Research/Platform-Mechanism-Source-Registry.md)
- [ContentOps X 90 天方案（PROPOSED / OWNER_REVIEW_REQUIRED）](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/main/projects/x-growth-en/original-content-rewards-90d.md)

> 官方帮助页在本地 Coding Agent 访问于 2026-12-07 返回 HTTP 403（Cloudflare 反爬），本地未能直接核对页面。政策条目引自 **ChatGPT 独立审查记录**（Owner 转述并确认），见 [SOP 第 1 节](../../01-Strategy/X-Original-Content-Rewards-Growth-V1.md)：**不是** Coding Agent 本机抓取成功，**也不是** Owner 亲自逐页阅读。平台资格与规则仍以 X 官方页面/后台为准。

**本轮文档不代表发布了 X 内容、读取了 Creator Studio 后台数据、取得平台批准或实施了自动化。**

## 反平台锁定与低成本获客（附加策略）

- **资格 Q 主指标不变，但 V2.0-R1 已把每日工时上限定为 ≤120 分钟**。如果求职/现金流与运营冲突，可进一步压缩或跳过当日任务；不能宣称固定时间一定完成某数量。
- 路线：X 原创触达 → 主页与置顶作品 → GitHub/Demo 证据 → 自愿咨询和脱敏问题 → OPC 人工商业审核。**不是** X 曝光 → 自动计算收入；不能把私信视为已付费客户。
- 30 天按周核对主页/入口 → 技术证据与真实反馈 → 跨平台原生复用 → 成本、合格咨询与 OPC 商业事实。每周只调一个变量；无有效信号先调整 ICP/Proof/CTA，必要时降频。
- 复盘至少记录人工小时、实付/增量成本、真实信号、可复用资产、经 OPC 核验的现金事实。**不为猜测的平台分成升级订阅**。详见 [X SOP V2.0-R1](../../01-Strategy/X-Original-Content-Rewards-Growth-V1.md)；账号模板沿用现有记录，不增建 CRM。

## 外部案例吸收（历史参考）

- 「22 天通关、25 主帖/天、500+ 评论/天」是未核实个人陈述，不能据此上调数量目标。证据卡见 [Strategy 研究](../../04-Research/X-22-Day-Creator-Case-Review-20261114.md)。
- **三轴标签**：表达形式（纯文字 / 原创图 / 本人原创视频 / Thread）× 话题（泛内容 / AI 科技 / 商业等）× 目的（触达 / 讨论 / 关系 / 作品证明 / 需求），用于观察，不是配额。
- 关系维护：真实增量回复 → 仅对有继续交流价值的问题回访 → 从可验证的真实问题独立创作主帖；不为蹭粉互赞互关。
- 复盘与停损：复用真实 URL、候选/审核/已发/跳过、语言、同龄指标、工时及 Q 快照；7 天看单位工时表现，14 天选择 CONTINUE / ADJUST / PAUSE / INCONCLUSIVE。无合格对象、警告/限制、版权或健康/就业冲突则停。
