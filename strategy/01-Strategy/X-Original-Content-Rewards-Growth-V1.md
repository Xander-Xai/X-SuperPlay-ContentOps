# X（Twitter）商业化增长 SOP V2.0-R1｜高质量原创优先 + 120 分钟可执行闭环

> **制定日期：2026-12-07｜复核：2026-12-08｜状态：已合并（PR #48）；2026-12-20 Owner 确认增量修订（首条台账可核验发布 + 安卓执行通道 + 首轮 7 天实验锚点），其余规则不变｜上一权威：V1.4（2026-11-14）**
> **权威范围：** 本文件是 X 平台策略、运营规则与实验决策的唯一完整权威；[X 执行 Playbook](../03-Execution/Platforms/X.md) 为执行摘要，[账号级记录模板](../90-Templates/x-original-rewards-daily-review.md) 供每天使用。其他跨平台 ContentOps / OPC 战略不因此被覆盖。
> **信息分级：**【官方】X 公布的规则；【自报/后台截图】用户提供、本机未第二次抓取的读数；【计划】本阶段自主选择的实验参数；【未知】未确认的条件。
> **核心判断：** 当前已确认的瓶颈是**合格首页曝光不足（账号级快照约 3,100，对照门槛 500,000）**。本地台账缺少足以评估历史原创表现的真实发布记录：`posts.csv` 没有一条可核验的发布 URL，只有 Owner 自报的 2026-10-26 手动发布 3 篇；**账号实际发布总量仍为 `unknown`**。单日 Daily OS 完成率（如 2026-12-06 的 0/5）不能证明长期原创能力。因此 V2.0-R1 减少机械数量，把有限人工时间集中在能产生真实受众反馈的原创上；所有每日数量都是**实验参数，不是固定配额**。

## 0. Owner 已确认的事实与授权（2026-12-07）

```text
subscription_eligible: true
age_eligible: true
verified_followers_threshold_met: true
impressions_threshold_met: false
residence_feasibility: OWNER_CONFIRMED
payout_feasibility: OWNER_CONFIRMED
residence_eligibility_evidence: OWNER_REPORTED
identity_verification: unknown
tax_information_status: unknown
platform_payout_verification: unknown
enrollment_status: NOT_ELIGIBLE_YET
active_commercialization_route: ORIGINAL_CONTENT_REWARDS
fallback_plan_b: STANDBY
current_growth_stage: S1_EXPLORATION
```

- Owner 已确认具有**合法境外居住及收款条件**。本仓库不保存、不推断、不公开任何身份、税务或收款敏感资料；平台侧身份/收款审核仍为 `unknown`。
- Owner 确认不等于 X 已完成身份、税务或收款账户审核；`OWNER_CONFIRMED` 与 `PLATFORM_VERIFIED` 必须分开记录。
- **账号基线（2026-12-07：Owner 自报 + 历史截图，非实时值）：**

| 指标 | 数值 | 口径 |
|---|---:|---|
| 总粉丝 | 1,378 | **Owner 自报**（USER_REPORTED，as_of 2026-12-07）；不是平台读取 |
| 认证粉丝 | 1,159 | **Owner 自报**；2026-12-07 截图只证明 ≥500 门槛已满足，不证明精确数 |
| 滚动 90 天合格首页曝光 Q | ≈3,100 | **2026-12-07 历史截图快照，不是实时值** |
| 资格门槛 | 500,000 | 【官方】 |
| 完成度 | ≈0.62% | 数学计算（基于上述历史快照） |
| 尚差 | ≈496,900 | 数学计算（基于上述历史快照） |

- **申请资格曝光 ≠ 实际奖励计算中的合格曝光 ≠ 收益。** 三者分开记录，不得换算。
- **台账缺少发布证据 ≠ 账号实际从未发布。** `posts.csv` 无已确认 URL 只说明本地台账未登记；用户自报 2026-10-26 曾手动发布 3 篇。两者都要保留，且**账号实际发布总量仍为 `unknown`**。
- **发布记录分三层：** (a) 台账可验证记录（有真实 `x.com/.../status/...` URL）；(b) Owner 自报记录（无 URL）；(c) 实际账号发布总量（`unknown`）。任何“原创供给”结论都不得把 (a) 的缺失解释为 (c)，也不得把单日 Daily OS 完成率当作长期原创能力。
- **2026-12-20 增量（Owner 确认）：** Owner 手动发布一条中文纯文字原创并提供真实 URL https://x.com/XanderShi_/status/2134507000465969495 ，账号 handle 由此确认 `XanderShi_`。三层记录更新：(a) 台账可验证记录由“无已确认 URL”更新为至少 1 条；(b) Owner 自报记录不变；(c) 账号实际发布总量仍为 `unknown`。本条不证明原创资格、不改变 S1 阶段、不改变 Q 读数（Q 当前值仍须以 Creator Studio 新快照为准）；T+24H 观察点约 2026-12-21 12:35 CST，指标由 Owner 截图提供并写入私有台账，缺失记 `unknown`。

## 1. 官方政策证据（外部独立审查记录，非 Coding Agent 本机抓取）

**来源归属：** 以下政策核验来自 **ChatGPT 独立审查记录**（2026-12-07 外部审阅，Owner 转述并确认）；Owner 另提供了 2026-12-07 的后台截图。**不是** Coding Agent 本机抓取成功，**也不是** Owner 亲自逐页读取。本机访问帮助页返回 HTTP 403，见下文证据边界。

官方来源：

1. Original Content Rewards — <https://help.x.com/en/using-x/original-content-rewards>
2. Original Content Rewards Program Terms（生效日 2026-08-07）— <https://legal.x.com/en/original-content-rewards-terms>
3. Video Kickstart Bonus — <https://help.x.com/en/using-x/video-kickstart-bonus>
4. X Automation Rules — <https://help.x.com/en/rules-and-policies/x-automation>
5. X Authenticity Rules — <https://help.x.com/en/rules-and-policies/authenticity>

外部审查记录中的政策结论（可追溯；所有者确认其适用于本账号，核查日 2026-12-07）：

- 至少 **500 名认证粉丝**。
- 过去 90 天至少 **500,000 次符合要求的认证用户首页曝光**。
- **回复曝光不计入申请资格门槛。**
- 年龄 ≥18、付费订阅、支持地区、账号状态良好、持续原创。
- 达标后仍需**提交申请并通过审核**。
- 双周结算，最低付款 **$30**；美国用户走 X Money，非美国用户走 Stripe。
- 原创内容要求；**自动化创建或发布的内容不符合奖励要求**；专门围绕奖励套利/变现教学的内容存在资格限制。
- Video Kickstart Bonus 为**邀请制**：确认收到邀请并完成报名后，才评估在 15 个不同太平洋时间日期发布 15 条符合要求的原创竖屏视频；**没有邀请不建设视频专项**。

**证据边界：** 本地 Coding Agent 于 2026-12-07 访问上述帮助页返回 **HTTP 403**（Cloudflare 反爬）。该 403 记录必须保留。本文件不声称本地 Agent 成功抓取了官方页面，也不声称 Owner 亲自读取；官方条款以外部独立审查记录与 Owner 提供的后台截图为准。`xai-org/x-algorithm` 公开仓库可直接访问，但它只说明 For You 排序，不包含任何变现/结算规则。

### 1.1 三源研究输入记录（AC01）

| ID | 来源 | 本轮状态 | 使用方式 |
|---|---|---|---|
| INPUT-A | ChatGPT《X 商业化增长战略 V2.0》 | 已读取（上一轮研究记录；原始文件不在本仓） | 提供候选框架；与 INPUT-B 的重复内容按结构推断处理 |
| INPUT-B | Grok X 商业化调研 | 已读取（上一轮研究记录；原始文件不在本仓） | 交叉核对；不单独计为独立证据 |
| INPUT-C | AntiGravity X 商业化调研 | 已读取（上一轮研究记录；原始文件不在本仓） | 交叉核对；独特发现保留在研究记录，不在本 SOP 重复复制 |

三份报告的共同结论才作为多源一致；同一原始来源被多份报告引用，不重复计为独立证明。三份完整报告不在本仓重复保存，原始材料索引由上一轮研究记录维护。

## 2. 账号约束

- **两个已登记 X 账号（按账号属性与语言拆分，2026-12-20）：** `x-superplay-1024`（X超玩·1024，Explore，中文 `language: zh`）负责中文 X 内容；`x-superplay-future-intelligence`（X超玩·未来智能，Build，英文 `language: en`）负责英文 X 内容。X 是这两个账号的图文工作流平台之一，不独立于 Explore/Build 两个账号，也不存在第三个 X 账号；旧兼容标识 `x-superplay-english` 仅保留为历史链接别名。账号级 Q、认证关注者和 90 天窗口按各自实际 X 账号分别计数，不跨账号合并。
- **MANUAL_ONLY：** 所有发布、回复、点赞、关注均由本人手动完成；禁止自动发布、自动回复、自动点赞、自动关注、浏览器批量脚本、刷量互关。
- **AI 与人工边界（2026-12-08 收紧）：** AI 可做信息检索、事实核查、选题分析、结构建议、翻译参考、数据分析和**对本人原稿的编辑反馈**；**本人负责真实观点、亲身经历、实质写作、最终审核与发布**。奖励主线默认要求本人实质原创输入（草稿、笔记、提纲或口述转写）；缺少该输入时，AI 只输出研究/核查简报与问题，**不产出完整可直接发布的奖励主线文案**。人工审核评分、手动点击发布与真实 URL **都不是**本人原创的证明；作者声明或原创输入缺失时如实记录 `unknown` 或待本人确认，不由 AI 自行证明原创。普通非奖励写作可保留原有合法草稿能力，但必须与奖励主线明确区分（ContentOps 记录 `originality.purpose=general_writing`，不得声称奖励合格）。平台原创资格只以 Creator Studio 观察为准，不能由人审、URL、CI 或 Skill 判定。

## 3. V2.0-R1 运营基线（实验参数，不是永久配额）

| 项目 | 初始方案 | 属性 |
|---|---|---|
| 账号 | 两个账号：1024（Explore，中文）/ 未来智能（Build，英文） | 战略约束 |
| 每日原创 | 目标 2 条，允许 0–3 条，可少发/跳过 | 实验参数 |
| 每日互动 | 25 分钟预算，预计 5–15 次 | 实验参数 |
| 互动数量 | 不设最低；20 次仅作参考上限 | 非平台安全阈值 |
| 每日人工工时 | **全部人工工作 ≤120 分钟**（含 S0 核验与复盘） | 硬约束 |
| 内容形式 | 纯文字优先；真实截图/证据按需 | 默认策略 |
| 语言 | 账号固定：1024=zh，未来智能=en | 战略约束 |
| 外链位置 | 实验变量（主帖 / 自评 / 不放），不是固定规则 | 实验变量 |
| 发布 | MANUAL_ONLY | 硬约束 |
| 额外支出 | 0 元 | 本轮约束 |
| 复盘 | 每 7 天 | 管理机制 |

**不允许**把“2 条原创”或“25 分钟互动”写成新的固定代码配额或必须完成的每日命令。允许自由少发、跳过、取消和调整；当日 0 条是合法观察，不是失败。

## 4. 明确取消的旧规则

以下 V1.4 及更早规则**不再是当前运营要求**，仅作为历史实验记录保留：

- 24 条原创/天；168 条原创/周。
- 160 条回复/天；A40/B40/C80 固定分组数量。
- 中文 20 / 英文 4 固定比例。
- 强制 1600×900 图卡作为默认形式。
- 强制回复至少间隔 2 分钟。
- 禁止同日中英混发的硬性规定。
- 固定“150 曝光”阈值及固定停评论天数。
- 用“50 万 Q ≈ $500–$750”作为正式收益预测、预算或停止条件（该数字至多是未经验证的社区量级参考，本文件不用作决策依据）。
- 固定期限内必须达标。

不换一组数字重新建立同样的硬编码治理。

## 5. 内容方向与首轮探索性样本

四类候选方向（**不预设哪一类必然获胜**）：

| 方向 | 说明 |
|---|---|
| A 真实工具/实测与避坑 | 用前用后、真实成本、失败原因、适用人群；不得只转载功能列表。 |
| B 职场/效率/个人成长 | 真实方法、求职市场观察、技能取舍。 |
| C 商业/一人公司/需求观察 | 需求核查、收费拆解、获客成本、揭穿不可靠案例。 |
| D 泛兴趣/生活与其他机会 | 小规模探索更广受众，不占主线。 |

首轮 7 天**探索性候选样本**约 14 条（A 5 / B 5 / C 2 / D 2）。这是探索计划，不是配额：允许不足 14 条，不强制补齐；小样本不能因为某个方向只有两条表现一般就永久淘汰，出现有价值信号可在第二周增加样本复测。

**排除：** 专门教“如何拿 X 奖励/涨蓝 V/分成套利”的内容；搬运、洗稿、轻度改写、无独立增量的聚合；跨平台非原作者重传。

## 6. 语言策略

- 两个账号各自固定语言：`x-superplay-1024` 只发中文，`x-superplay-future-intelligence` 只发英文。
- 不在同一账号内混合 zh/en；语言分析按账号分开观察，不把两个账号的 Q、粉丝或样本合并计算。
- 每条原创记录 `language: zh|en` 且必须等于所属账号语言；旧兼容标识 `x-superplay-english` 不再代表一个独立双语账号。
- 在拿到真实受众语言构成前，不宣称英文或中文更优。

## 7. 内容形式与外链

- **纯文字优先**：适合立场、观察、轻幽默与有信息增量的互动。`post_format=text` 不带图/ALT。
- **真实截图/实测**：当图片确实提高理解或构成证据时使用；`post_format=image` 需要真实图片与准确 ALT。
- **视频**：高成本；仅在确有本人原创素材且时间允许时小规模实验。未收到 Video Kickstart 邀请不建设视频专项。
- **Thread/长文**：选择性用于多步骤教程或案例复盘。
- **外链**：放主帖、放首条自评、或不放，是**实验变量**；没有已验证的统一最优位置。

## 8. 每日 120 分钟 SOP（北京时间 UTC+8）

| 时段 | 任务 | 预算 | 完成判据 | 跳过条件 |
|---|---|---|---|---|
| 08:30–08:50 | 市场观察与选题 | 20 分钟 | 形成 1–2 个有真实来源或本人经历的候选 | 无真实素材 → 减为 1 条并记 `no_source` |
| 08:50–09:30 | 撰写主帖 1 + 证据 + 发布 | 40 分钟 | 真实 `x.com/.../status/...` URL 已记录 | 事实存疑 → 暂缓 |
| 09:30–09:40 | 发现与新讨论 | 10 分钟 | 人工筛选、有效回复与真实 URL（若发） | 无好讨论即停 |
| 20:45–21:15 | 撰写主帖 2 + 发布 | 30 分钟 | 真实 URL 已记录 | 面试/交付超时 → 跳过 |
| 21:15–21:30 | 自帖评论/已有真实对话/记录 | 15 分钟 | 按需 7/5/3 分钟，数据缺失填 `unknown` | 达总工时上限或无真实后续即停 |

表内预算合计 115 分钟，余 5 分钟供资格核验、创作或复盘机动；不默认追加外部评论。互动及其记录合计约 25 分钟，非强制满额。

**异常预案：** 仅 30 分钟 → 研究 5 + 原创 15 + 发布 3 + 互动 4 + 记录 3；仅 60 分钟 → 10/30/5/10/5；无优质选题 → 少发/不发；突发热点 → 替换低价值计划，不额外加工时；平台警告 → 立即停止风险动作；求职/面试优先 → 主动压缩或跳过。**每日任务必须可取消。** 首日 S0 资格核验与每日复盘在表内时段完成，不额外增加时间；当天可压缩创作与互动预算，始终保持全部人工时间 ≤120 分钟。

**安卓 + Agent 执行通道（2026-12-20 增量，Owner 确认）：** 上表时段与 120 分钟预算不变，仅补充等价执行方式。Owner 在安卓上以语音/短笔记提供原创输入（满足奖励主线原创门禁）；Agent 返回检索核查、结构建议与编辑包；Owner 批准后在 X App 手动发布，并把真实 URL 发回登记；数据截图经同一通道回流私有台账。互动候选（原帖、截图、通知）经同一通道按 §8a 分流；所有发送动作仍由 Owner 手动完成。该通道本身可作为 B/C 方向真实过程素材，但不构成新的内容支柱或配额。

## 8a. 互动增长专项 V1.0（2026-12-10 Owner Confirmed，V2.0-R1 补充）

本专项的 Owner Confirmed 已取得；以合并到 main 的版本为当前文档执行指令（[Strategy PR #49](https://github.com/Xander-Xai/X-SuperPlay-Strategy/pull/49)、[ContentOps PR #248](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/248) 查实际状态）。该确认只涉及本专项，不扩大历史 G06.1 审批范围；独立 Coding Agent 调用、本人语气偏好、真实 X 运营和收益仍需真实验收。

[证据与八轮契约](../04-Research/X-Interaction-Growth-Evidence-20261210.md)。Owner 自述过去依赖灵感、直接使用AI评论；目前只是潜在筛选/表达/承接缺陷，不是实测失败。以尽快获得合规商业化收益为最高目标，P0=Creator Studio Q及资格进展，互动以可持续相关受众与有效交流为中间结果。蓝标（用户习惯称认证用户）优先，但蓝标仅表示符合 X 的订阅/显示条件，不等于身份证明或实际有效读者；须人工观察，unknown不填蓝V；非认证高价值读者尤其自帖真实问题不排除。认证者的点赞/回复并非Q或已认证关注。禁止协调互关、互刷、重复索取互动、自动化。

**发现与选择：** 灵感（保留探索）、For You、Following、高级搜索、私人 X Lists（行业源、成熟创作者、同阶段同行、潜在读者、已交流者）、相关热点和自帖评论区，均为人工发现入口而非曝光归因。受众与真实讨论价值优先于作者粉丝量；蓝V身份不能弥补低相关、低增量或高风险。先读原帖/必要上下文；有真实增量则 REPLY_DRAFT，仅值得关注暂不适合回复则 OBSERVE，无关/重复/互关诱导/风险则 SKIP；未知身份不推断，关键事实不可核验仅观察或跳过。不把分类当新平台状态、硬评分或配额。

**AI 与关系：** 现有 [Growth Operator](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/main/skills/x-organic-growth-operator/SKILL.md) 和 [Copywriter](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/main/skills/x-high-engagement-copywriter/SKILL.md) 协作。输入原帖即可，内部筛选、语境、八种策略（信息、经验、反例、解决问题、观点、幽默、深度提问、情绪共鸣）、真实性/重复检查，默认一条简短同语自然评论；本人修改或跳过，全部手动。无个人素材不编造经验/观点；不伪装真实原创或承诺流量。优先回复自己评论区的真实问题，延续有内容的往返，适时与同行自然交流；不机械回访/私信、不设互惠。人工检查简介/置顶作品是否有清晰价值、真实证据和持续关注理由；把真实读者问题独立提炼成候选，通过既有 Editorial Ops/USER_TOPIC、签署研究、本人实质原创输入和审核后手动发布；回复不是奖励主帖，不将AI草稿或人工轻改当原创证明。商业需求脱敏走既有OPC。纯变现指导/讨论不作为奖励主线。

**日常预算：** 约25分钟内可试10分钟发现与新讨论、7分钟自帖评论、5分钟已有关系、3分钟记录；初始建议可调，无候选则缩短，全部人工不超过现有120分钟。保持原账号DNA频率、语言、内容形式，不恢复旧24/160或新增配额。

**实际落地：** 第一次使用可只建一个私有 X List（优质讨论/潜在读者），逐步按需求细分；通过 X 高级搜索的关键词/语言/日期/账号过滤发现真实需求，原帖时间、作者是否仍参与、已有回复内容仅用于机会判断，不追逐固定分钟数或头部账号。优先真实自帖问题，不以无蓝标拒绝；泛生活、商业、职场等可探索，不因蓝标把题材强制锁定为 AI。评论默认同语一条；非真实经验不写第一人称见证。读者需求与主页价值核验可每周一次，不额外占用固定配额。对应 ContentOps 执行参考和既有周报；发现入口/评论策略/对话阶段为人工备注，不当算法分。

**首轮7天：** 与原§9题材实验不同时作为主变量；Owner本次Confirmed允许下一轮优先选择对象发现策略，若已有S1实验在运行先完成/暂停，不并行宣称因果。对照：灵感发现+共同基本质量筛选；实验：主动搜索/Lists等找相关认证用户，之后同样筛选。优先匹配两组已观察认证身份、语言、题材、原帖热度/年龄、原有关系、评论质量及工时；交替安排相近窗口，避免挑结果，不限制真实自帖回访。若认证身份/相关性本身不同，明确为组合策略的探索性观察，不把差异归因于入口。记录发现/跳过成本、已发URL、T+24H/T+72H同龄指标与有效交流；比较单位人工小时的核实有效对话、每条主页点击/千曝光中位数（可得时），作者回复、真实需求、普通曝光为辅助；账号Q、净增粉、资格单独观测，不归因。7天可做CONTINUE/ADJUST/PAUSE/INCONCLUSIVE，样本少/口径缺失不判胜；不改变既有正式B/C比较和阈值，新入口用私有周报备注，绝不伪造source标签。一次只改一主要变量；无合适候选、平台警告/折叠、重复、隐私版权、疲劳、总预算/就业冲突即停。真实后台与真实评论样本待本人提供；增长与资格均NOT_RUN。启动前在私有周报记录起止、组别、主要指标、初始Q与可用数据，若缺后台仍可做真实讨论观察但资格未知。按组统计全部实记发现/筛选/草拟/修改/发送分钟（含跳过），同一独立讨论最多计一次有实质往返的有效交流，礼貌互赞不算；0 仅在完整观察明确为零时使用。有效交流/小时=60×去重有效交流数÷组内总分钟，主页点击效率=有真实同龄原生数据且曝光>0的逐帖点击/千曝光中位数，报告分子分母、有效样本数和缺失。先分同语同主题，后续回访与自帖服务单列，不重复计发现。第7天用已成熟样本，后续72h数据可补，不强制14天等待；若缺任一主指标可呈报可得项但不夸大结论。不要把7天或数量本身当成果。


## 9. 首轮 7 天真实运营实验

- **目标：** 不是 7 天达标，而是拿到第一批可改进的真实证据。
- **主变量：** 默认题材与受众匹配（A/B/C/D 四类混排）；若 Owner 选择 §8a 互动专项作为下一轮主变量，则不同时将题材当主变量。
- **控制变量：** 频率稳定（目标约 2 条/天，允许 0–3 与跳过）、形式稳定（文字/真实截图）、语言不设固定比例、两个固定时段。
- **每日记录：** Q90、认证/总粉丝、真实 URL、单帖普通曝光、主页访问（可得时）、实际工时、题材/语言/形式、收益状态、缺失原因。
- **窗口：** T+24H 为主，T+72H 复核；最后一天未满 24h 的帖子不与成熟帖混算。
- **第 7 天复盘：** 样本量、中位数、ΔQ、粉丝净变化、工时；单爆款不外推；缺失标 `unknown`。

- **启动锚点（2026-12-20 增量，Owner 确认）：** 首轮 7 天实验 Day 1 为 2026-12-20，第 7 天复盘点约 2026-12-27。首条帖子（见 §0 增量）计入探索样本 1 条，方向主归 B 职场/效率、兼具 C 一人公司属性，归类写入私有台账；其余样本按 §5 原计划推进，不强制补齐。主变量仍为题材与受众匹配；§8a 互动专项若作主变量须另行选择，不并行宣称因果。

## 10. 数据与指标纪律

- **Q（滚动 90 天合格首页曝光）** 只能来自 Creator Studio 账号级读数；不能用普通曝光、回复曝光或总粉丝估算。
- **ΔQ = 本次 Q − 上次 Q**，是净变化，包含 90 天前曝光滚出与后台延迟；**不是当天新增曝光**。
- 单帖只有普通曝光；账号级 Q 与粉丝不得分摊到单帖。
- 缺失即 `unknown`，不是 0。
- 普通曝光、认证用户普通曝光、账号级资格曝光、实际收益，四者分开记录。
- 未获得单帖资格曝光时，不做单帖资格归因。

## 11. 商业化阶段 S0–S5

| 阶段 | 目标 | 进入条件 | 验收 | 失败/停止 |
|---|---|---|---|---|
| **S0 准备** | 核实订阅档位、身份/税务/收款、邀请制项目 | 立即 | 订阅条件已满足；收款路径明确为 `FEASIBLE` 或记录 `BLOCKED` | 平台侧确认不可收款 → Plan B |
| **S1 探索** | 找到可重复的题材×形式×语言组合 | S0 可与低成本 S1 **并行** | ≥1 个方向多个样本中位表现与单位工时持续占优 | 连续 14 天无改善 → 改单变量 |
| **S2 资格冲刺** | 扩大已验证方向，接近 500K Q | S1 有可复制母题且收款/资格路径可行 | 官方后台显示门槛满足 | 单位工时回报下降 → 降频；违规 → 停 |
| **S3 首次到账** | 提交申请，收到首笔 ≥$30 | S2 达标 | 真实款项到账 + 脱敏凭证 | 拒批 → 核实原因，不刷量 |
| **S4 稳定经营** | 收入可重复、工时合理 | S3 完成 | 至少 3 个付款周期可重复 | 不覆盖机会成本 → 降级 |
| **S5 长期定位** | 精准定位与多元变现 | S4 稳定 | 有稳定受众与可重复商业价值 | Owner 按真实机会决定 |

**S5 不设“自主收入必须超过平台分成”的永久门槛。** 是否继续、收缩或转向，由 Owner 根据真实证据决定。

## 12. 动态决策与停止条件

每 7 天复盘一次，只改一个主要变量：

- 某题材多个样本持续占优 → 加投入。
- 仅一个爆款 → 复测机制，不全面转型。
- 全部方向都低 → 先改选题/受众匹配，不先加量。
- 英文成本高、反馈弱 → 降英文投入；反之加样本。
- 互动时间占比过高而原创表现好 → 减少外部互动。
- 连续 7 天完成率 <60% 或超出 120 分钟 → 立即降频。
- 出现平台警告、回复折叠、降权迹象或连续净掉粉 → 暂停外部高频互动，仅保留原创与自帖评论区。

**冷启动高频稀释是待验证假设**（公开代码可见作者冷启动与作者多样性机制），不是已证平台罚则；不得据此宣称“每天 X 条一定被降权”。

**算法源码引用（2026-12-08 复核）：** `xai-org/x-algorithm` @ `e19d150d054046b0df526ebd21ac50d818167626`
- `home-mixer/scorers/author_cold_start.rs`：`impression_threshold`、`max_post_age`、`max_position_ratio` 来自查询参数（`ColdStartImpressionThreshold`、`ColdStartMaxPostAgeSecs`、`LowImpressionsMaxPositionRatio`），**不是文件内固定常量**。
- `home-mixer/params/param.rs`：定义 `EnablePhoenixOonReplies` 等开关。
- 因此“帖龄 <2 小时 / Home 曝光 <200 / 抬到第 15–16 位”只能作为**可配置参数与社区观察**描述，不得写成平台固定权重，也不能换算成“1 举报抵消 N 赞”。

## 13. F01–F18 纠错落实

- F01：远端 Strategy 基线为 `5004a380c57eb30bf191c34ede7f2b50385babb6`（2026-12-07 复核；2026-12-08 再次 `git fetch` 后 origin/main 未变化）；本地旧 `483e472`（V1.1）不是远端当前版本。
- F02：远端 `03-Execution/X-Inspiration-vs-Timeline-Growth-Experiment-20261113.md` 存在，保留并降级其旧数量为历史。
- F03：第 1 节已登记外部独立审查记录（ChatGPT）与 Owner 提供的后台截图、官方链接，并保留本地 403 记录；不记为本机抓取或 Owner 亲自读取。
- F04：删除 $500–750 作为正式收益预测/预算/停止条件。
- F05：区分“台账缺少发布证据”与“账号实际未发布”。
- F06：取消禁止日内中英混发的硬性规定。
- F07：高频冷启动稀释降级为待验证假设。
- F08：算法权重必须关联源码路径、commit 与上下文。
- F09：取消回复必须间隔 2 分钟的强制规则。
- F10：取消未验证的 150 曝光阈值及固定停评论规则。
- F11：INPUT-A（ChatGPT）与 INPUT-B（Grok）的混排归属是**结构推断**，不宣称已证明独立来源；INPUT-C（AntiGravity）仅作交叉核对，三源记录见 §1.1。
- F12：首周 A5/B5/C2/D2 仅是探索性样本计划。
- F13：S0 与低成本 S1 允许并行。
- F14：所有人工任务（含 S0 与复盘）合计 ≤120 分钟。
- F15：外链位置改为实验变量。
- F16：区分 Daily-OS 文档、历史任务与真实运行态；真实 Vikunja/DB 未核验即标 `BLOCKED_RUNTIME`。
- F17：取消 S5“自主收入必须超过平台分成”的永久条件。
- F18：区分 `DESIGN_ACCEPTED` / `IMPLEMENTATION_VERIFIED` / `RUNTIME_VERIFIED` / `BUSINESS_OUTCOME_VERIFIED`；未运行测试不得标 PASS，未实际到账不得标商业成功。

## 14. Coding Agent 唯一执行入口

Coding Agent 读取本节即可知道当前状态，不需要读完整历史；涉及 X 互动或评论，必须同时读取本文件 §8a 与 ContentOps 现有 Growth Operator / Copywriter，按本轮已确认专项执行。

```yaml
strategy_version: "2.0-R1"
authority: "01-Strategy/X-Original-Content-Rewards-Growth-V1.md"
accounts:
  - "x-superplay-1024 (Explore, Chinese, handle XanderShi_; legacy alias x-superplay-english)"
  - "x-superplay-future-intelligence (Build, English, handle Xandersenai)"
stage: S1_EXPLORATION
route: ORIGINAL_CONTENT_REWARDS
plan_b: STANDBY

experiment_parameters:   # NOT permanent quotas
  originals_per_day: {target: 2, range: [0, 3]}
  interaction_minutes_per_day: 25
  interaction_count: {expected: [5, 15], hard_cap: 20} # existing DNA field; reference cap only, not a quota or platform threshold
  human_minutes_per_day_max: 120

hard_constraints:
  publication: MANUAL_ONLY
  automated_engagement: forbidden
  ai_full_reward_copy: blocked_without_owner_original_input
  owner_original_input_required_for_rewards: true
  human_review_or_status_url_is_not_originality_proof: true
  platform_eligibility: "Creator Studio observation only (never inferred locally)"
  identity_tax_payout_details: never_committed

data_sources:
  qualified_impressions: "Creator Studio Q90 (account-level only)"
  followers: "X backend snapshot"
  post_metrics: "native per-post impressions; unknown if unavailable"

stop_conditions:
  - platform warning or reply deboosting
  - repeated low-quality or unsolicited replies
  - sustained net follower loss
  - human time over 120 min/day
  - job-interview or client delivery conflict

next_review: "7 days after the selected experiment actually starts; compare mature observations only"
owner_can_change: [originals_per_day, interaction_minutes, language_block, topics, posting_times]
```

## 15. 历史版本（保留，不再作为现行规则）

- **V1.4（2026-11-14）：** 每日 160 条人工回复（A40/B40/C80）+ 24 条原创（中 20 / 英 4），单账号，MANUAL_ONLY。已于 2026-12-07 被 V2.0-R1 取代为实验参数；V1.4 的 24/160、固定语言比例与强制图卡不再是当前要求。
- **V1.3（2026-11-13）：** 首次把数量目标调整为 160+24。
- **V1.2 / V1.1 / V1.0：** 更早的低频与主题配比方案，全部为历史。
- 完整历史文本保留在 Git 提交历史中；本文件不删除旧版本的决策证据。

## 16. 来源、边界与不承诺

- 本文件是运营实验与记录规范，**不保证** 90 天达标、通过平台审核或实现收益。
- 官方规则、支付国家、后台口径变化时，优先更新来源与资格 Gate。
- `Views != Validated Demand`；`PUBLISHED != APPROVED FOR REWARDS`；`EXPOSURE != REVENUE`。
- 平台侧身份、税务、收款审核状态保持 `unknown`，直到本人提供真实后台结果；本仓库不保存敏感资料。
- 复盘记录：[X 每日/周记录模板](../90-Templates/x-original-rewards-daily-review.md)；[平台 Playbook](../03-Execution/Platforms/X.md)。
