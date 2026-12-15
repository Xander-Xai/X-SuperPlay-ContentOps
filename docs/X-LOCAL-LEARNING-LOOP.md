# X 本地运营数据闭环｜唯一执行手册（2026-12-07；V2.0-R1）

**权威优先级**：X 官方与安全规范 → ContentOps 真实账号 DNA → Strategy 的
[唯一 X 增长 SOP V2.0-R1](https://github.com/Xander-Xai/X-SuperPlay-Strategy/blob/main/01-Strategy/X-Original-Content-Rewards-Growth-V1.md)
→ [灵感/时间线专项](https://github.com/Xander-Xai/X-SuperPlay-Strategy/blob/main/03-Execution/X-Inspiration-vs-Timeline-Growth-Experiment-20261113.md)
→ 本工具的指标结果与人工批准。
本手册不创设额外回复配额、发布权限或评分标准。

## 0. 每日建议顺序、场景与人手材料（2026-12-14）

以下是**可跳过的建议顺序**，不是状态机、不是发帖门槛，也不是已证实的算法预热机制：
**轻量主动互动 → 原创发帖 → 评论区维护 → 机会型互动 → 复盘**。当天只有高价值原创时可以跳过前置互动；没有值得互动的对象时应提前结束。账号 DNA 的 `experiment_targets` 是数字权威：互动约 25 分钟/天，全部人工时间 ≤120 分钟/天；原创创作单独计入总人工时间。建议阶段分配：发帖前互动 5 分钟、发帖后评论区维护 10 分钟、日间机会型互动 7 分钟、回访与复盘 3 分钟，合计 25 分钟。原有 10/7/5/3 是按发现筛选、自帖维护、关系维护和记录分类的另一种互动预算视角。两种分法均可调整、跳过或提前结束，是同一预算而非两个可相加的额度，也无需同时精确满足；探索、筛选、草拟、编辑、发送与记录只计一次真实人工分钟。

| 阶段 | 人需要提供 | 可产生的结果 | 无价值时如何跳过 |
|---|---|---|---|
| 发帖前：轻量互动 | 已看到的公开帖子/截图/文本，或可用手动入口 | 判断 `REPLY_DRAFT` / `OBSERVE` / `SKIP`，最多一条草稿、真实人工分钟 | 无相关对象或无可贡献增量：`SKIP` 或 `OBSERVE`，不给发送义务 |
| 发帖时：原创 | 本人实质原创输入（草稿、笔记、提纲或口述转写）、来源/权限与公开范围 | 绑定真实 USER_TOPIC 与 ContentIntent 的待审稿 | 缺本人输入或公开范围未确认：只给研究/核查简报与问题，不产出可发主帖 |
| 发帖后：评论区维护 | 本人帖下可见评论或本人手工导出 | 按 Interaction V1 §C 区分真实问题、建设性反方、商机与重复无增量 | 感谢/简单同意可由人工点赞，不强制回复；自然结束即停止 |
| 日间：机会型互动 | 新热点、重点账号动态、商业线索或已备好的原创时间条件 | 定性取舍，仍按互动预算与既有原创门禁 | 无价值讨论/风险/疲劳/工作挤占：跳过或提前停止 |
| 回访复盘 | 真实 status URL、同年龄指标、私有工时与周报记录 | 描述性 7 天复盘、单一变量候选、停止或继续的人工决定 | 数据缺失标 `unknown` 或 `INSUFFICIENT_DATA`，不以 0 代替或编造效果 |

场景判断**按现有权威定性取舍**，不是硬编码优先级：热点须核实来源与时效；商业线索须有具体问题和同意边界，不能由浏览/点赞推断付费需求；高质量评论先答真实问题；重点账号动态看真实关系与增量；已备好的原创可独立走正常门禁；选题不足就停止或走 USER_TOPIC；无价值讨论直接跳过。正式原创必须继续经过选题、来源/Bundle、签名研究、人工复核与真实 URL 登记，不能由互动入口绕开（见本文 §8 与 [PRECOPY-RESEARCH.md](PRECOPY-RESEARCH.md)）。

**当前唯一 X 账号**使用旧兼容slug `x-superplay-english`，实际DNA是 `language:multi`（允许zh/en）、`MANUAL_ONLY`。**身份分工**：`account_slug=x-superplay-english` 只是内部账号标识（用于账号 DNA、配置与工具默认值）；真实 X 用户名由 `x_post.py --mark-published` 从真实 status URL 提取并写入 `posts.csv.account_handle`。复盘分析必须用真实 handle（`--account <真实handle>`）；用 slug 分析会静默丢弃全部真实帖。**同一账号**采用 V2.0-R1 实验基线：约每日 2 条原创（起始 0–3 区间，可跳过）、约 25 分钟高价值互动（起始参考 5–15 次，当前配置参考上限 20；Owner 可调整，非 X 官方阈值），全部人工时间 ≤120 分钟/天；不设固定中英比例。除 120 分钟预算外，所有数字都可经 `experiment_targets` 调整。逐条记录语言、原帖和自己帖子URL、实际工时。旧 V1.4 的 A40+B40+C80=160 回复、中文20+英文4=24 原创、以及更早的 4/day、28/week 均只作历史，不是当前目标。
**原创边界**：奖励主线默认需要本人实质原创输入（草稿、笔记、提纲或口述转写）；AI 只做检索、核查、选题/结构建议、数据分析和编辑反馈。缺本人输入时只输出研究/核查简报与问题，不产出完整可发主帖。人审评分、手动发布与真实 URL 都不是原创证明；普通非奖励写作须标 `originality.purpose=general_writing`，不得当作奖励合格。
未登记为 X 平台的账号不能进入 X 路由。真人复核、发布、取数。

## 1. 初始化（Windows PowerShell，在 ContentOps 仓库根目录）

真实运营使用**仓库外受控私有项目目录** `<PRIVATE_ROOT>/x-growth-en/`（由 Owner 管理，具体本机路径只保留在私有交接记录，不提交到公开库）。该目录包含 `posts/`、`receipts/`、`inputs/`、`project.yaml` 和 `templates/`。

    python scripts/x_learning_loop.py init --data-dir "<PRIVATE_ROOT>\x-growth-en\templates"
    python scripts/x_discussion_candidates.py init --data-dir "<PRIVATE_ROOT>\x-growth-en\templates"

在 `templates/` 生成**四张指标/上下文表和一张可选候选表**：

- posts.csv：唯一 content_id，已发布的自己回复 URL；与项目模板相同
- x-metric-snapshots.csv：同龄 T+24H / T+72H / T+7D 官方可得指标；与项目模板相同
- x-account-snapshots.csv：账号层的粉丝和 Q 观察，不归因给回复
- x-experiment-context.csv：一条发布内容一行，记录对照必须的语言/主题/实验 ID/工时/有效交流
- discussion-candidates.csv：可选的**人工收集**原帖候选；评分后得到 candidates-ranked.csv

已有文件**永不覆盖**。**零拷贝交接**：`x_post.py` 与 `x_learning_loop.py` 共享同一 `templates/` 目录——`x_post.py` 写 `templates/posts.csv`，`x_learning_loop.py --data-dir "<PRIVATE_ROOT>\x-growth-en\templates"` 直接读同一文件，无需复制。所有 X 命令必须使用**同一路径**。
真实报表不要写入仓库内 `projects/.../templates/`；仓库内唯一允许的私有位置是 Git 忽略的 `.local/`，仓库外受控私有目录不受该限制，也不得 `git add -f` 任何真实台账。

## 2. 记录和字段判定

### 人工候选（可选，不必给每天所有回复都打七项分）

详见 [X-DISCUSSION-CANDIDATES.md](X-DISCUSSION-CANDIDATES.md)。
候选的 source_url 是**被回复的主帖**；来源只能是：
inspiration_broad (A，泛娱乐探索)、inspiration_ai (B)、timeline_ai (C)。
B/C 为同类 AI 主题的正式比较；A 不被当成 B/C 的严格对照。A/B/C 只是发现渠道标签，不是每日配额；V2.0-R1 用约 25 分钟/天的互动预算，不设固定每组条数，也不要求发送旧 V1.4 的 160 条不合适或重复评论。草稿、人工实际发送、跳过原因必须分别保留，缺失指标不能写0。

### 已发布回复

posts.csv 每行：content_id、mode=reply、status=published 或 reported_published、
account_handle=**真实 X 用户名**（由 `--mark-published` 从真实 status URL 写入；`x-superplay-english` 只是内部 slug，不能作为分析键）、x_post_url=**自己真正发布的回复链接**、
source_url=候选主帖、experiment_variable=source:inspiration_ai（或另外两组）、
post_published_at=2026-11-12T10:00:00+08:00。
没有自己的真实回复 URL 一律不能计入对照。原创的 source:original
用于观察原创承接，不与回复的 B/C 混算；普通曝光不能代替 Q。
原创只有编辑模式属于 `workflow_artifact` / `source_analysis` / `general_interest`（以及历史别名 `original`、`original_post`、`post`）时才计入 `original` 组；`mode=reply` 的帖子即使标了 `source:original` 也会被排除。
发布 URL、真实发布时间、来源分类与实验上下文必须完整关联；缺失值留空或记为 `unknown`，**不得填 0**。

x-experiment-context.csv 与 posts.csv 通过 content_id 和 x_post_url 精确关联：

- experiment_id：例 CEXP-20261113-001；**使用 Strategy 实验的真实编号**
- topic_cluster：如 ai_agent，与当前专项明确的同类主题保持一致
- language：en 或 zh，均属于同一个账号DNA；单次B/C实验严格同语言，不能把两语言混算
- founder_minutes：人工实测的分钟（非人工实测留空）
- qualified_conversations：已人工核验的有效往返对话数（非核验留空）
- content_id、x_post_url：与 posts.csv 完全一致

**运营分类维度（彼此独立，不要混为一谈）**：

- 市场题材：A 工具实测、B 职场效率、C 商业观察、D 泛兴趣。
- 编辑模式：`workflow_artifact`、`source_analysis`、`general_interest` 等现有合法模式。
- 互动发现来源：`inspiration_broad`、`inspiration_ai`、`timeline_ai`。
- 内容形式：`text` / `image`（帖子记录的 `post_format`）。
- 内容语言：`zh` / `en`。

三种编辑模式是写作方式，**不是最终市场定位**，不得因此取消 A–D 四类市场探索方向。现有字段已能表达这些维度：题材用 `topic_cluster`，语言用 `language`，形式用 `post_format`，模式用 `mode`，发现来源用 `experiment_variable=source:*`；不新建数据表。

x-metric-snapshots.csv 用相同 content_id + x_post_url 保存
metric_definition_version=native_v1（以真实平台口径定义为准）、
age_window=T+24H 等、observed_at 真实时间、organic_paid=organic、
data_access=available 或 partial、metric_source=native_manual 等；
impressions、profile_clicks 看不到就留空。T+24H 接受 18–36h、
T+72H 接受 60–84h、T+7D 接受 144–192h；重复同窗快照需要人工消歧。

`attributed_follows` 只是平台或人工观察到的逐帖计数，属于关联观察，不是因果归因；它不能证明某条回复导致了关注。账号净粉 `platform_reported_net_follows` 继续单独在账号表统计，任何逐帖字段都不得替代或分摊账号净粉。

**强制区别**：discovery_source 只表示你如何发现这个话题，
不表示 X 官方认为你的回复曝光来自灵感/时间线渠道。
账号净增粉和 Creator Studio 合格首页曝光 Q 是账号级单独口径，
不能从逐帖普通曝光反推。

## 3. 先探索，再严格 B/C 比较

探索性查看，不会宣布哪组更好（原创复盘与 S1 首轮观察用真实 handle）：

    python scripts/x_learning_loop.py analyze --data-dir "<PRIVATE_ROOT>\x-growth-en\templates" --account <真实handle> --window T+24H

正式两组对照，**必须指定四个范围**：

    python scripts/x_learning_loop.py analyze --data-dir "<PRIVATE_ROOT>\x-growth-en\templates" --account <已登记DNA的account> --window T+24H --compare --experiment-id CEXP-20261113-001 --topic-cluster ai_agent --language en --definition native_v1

受控 `--compare` 要求 `--account` 在 `config/accounts/<account>.json` 有已登记 DNA，且 posts.csv 的 `account_handle` 与之一致；当前只登记了内部 slug `x-superplay-english`，严格 B/C 对照需先把真实 handle 与 DNA 登记对齐。S1 原创复盘（不带 `--compare`）不受此限制，直接用真实 handle。

工具只对同账号、实验 ID、语言、主题簇、同龄观察窗、原生指标定义、
organic 的**已发布回复**进行 B/C 描述性对照。
B/C 分别有至少 5 条完整曝光与单帖主页点击样本才返回 DESCRIPTIVE_ONLY；
不足时返回 INSUFFICIENT_DATA，未严格选择四个维度则为 EXPLORATORY_ONLY。
**5 条只是软件最低观察门槛，不是统计显著性证明。**

输出在本地：
- learning/latest.json 和 latest.md（最新分析）
- learning/history/XL-xxxx.json（按报告 ID 归档，避免覆盖历史）
- 每组同时显示**单帖主页点击/千次曝光的中位数（主要）**
  与**组内曝光加权合并比率（辅助）**。高曝光的单条帖子可能显著影响后者。
- 单位 Founder 小时的有效对话数仅在两项都真实填写时计算；
  留空永远不等于 0。
- 报告可描述哪组**观察上**较好，但不声称平台算法因果加成、不直接决定配额。

## 4. 人审后把建议送进已有 Content Router

人工确认最新 Learning Brief 的 report_id 和证据 URL，
由 Strategy 决定 CONTINUE 或 ADJUST、下一轮一个变量和新主题。
只有 DESCRIPTIVE_ONLY 的严格报告才能由数据回流路由创建新选题：
（把下面的报告 ID、证据 URL 和主题替换成真实值）

    python scripts/x_learning_loop.py route --data-dir "<PRIVATE_ROOT>\x-growth-en\templates" --account <已登记DNA的account> --report-id XL-REPLACE --decision ADJUST --reviewer Founder --topic "Evidence-backed Agent recovery" --evidence-url "https://docs.example.org/primary-source" --confirm

路由验证报告 ID、账号 DNA、决策与 HTTPS 证据链接，
在本地 learning/handoffs/XL-xxxx-CONTINUE.json（或 ADJUST）记录人工决定与路由回执；同一报告/决策不会重复创建运行。
将证据 URL 传给现有 content_route.py 的 --url，
并生成待审内容 Brief。**不自动批准、生产或发布。**
报告不足或明确 PAUSE/INCONCLUSIVE 时，不允许以“数据驱动增长”名义新建任务；
普通人工主题生产可以继续走原有 Router 的独立流程。

## 5. 当前可验收、仍待现实验证

CI 使用合成 CSV 覆盖对照条件、来源 URL、缺失/异常/重复快照、
中位与加权结果差异、历史报告和审核路由。尚未接收你的本地真实
X Analytics，不能从 11 月 6–12 日总览截图伪造来源转化和实验因果结论。
真实指标的可用性、人工打分成本、实际原创建议仍需要你在自己电脑上验证。

    python tests/test_x_learning_loop.py
    python tests/test_x_discussion_candidates.py

跨平台复用另见 [PLATFORM-LOCAL-LEARNING-LOOP.md](PLATFORM-LOCAL-LEARNING-LOOP.md)。

## 6. V2.0-R1 关系维护与内容形式的人工复盘（2026-11-14 起；2026-12-07 对齐）

当前数据学习程序的 **B/C** 对照仍只回答「同账号、同语种、同主题下，灵感 AI 与时间线 AI 两种发现来源，已人工回复内容的观察差异」。本章不改变已有 CLI、阈值、CSV 表头或 `experiment_variable`。

- 日常候选可在本人本地笔记中按 **表达形式 × 话题 × 内容目的** 归类，但没有现成列或可靠实验设计时，**不允许宣称代码已自动分析出哪个媒体形式涨粉最优**。
- 真正有价值的同一讨论回访，必须区分「首次候选来源」与「后续关系维护」。有实际发布时记录其 URL、真实分钟数和可得指标，不能重复算作另一个独立 B/C 首次样本；无回复也可合法结束该讨论。
- 每 7 天进行一次描述性人审：真实发表与候选数、不同形式的真实制作工时、去重有价值往返、主页兴趣、风险信号。**第 7 天 Owner 即可据此做 CONTINUE / ADJUST / PAUSE / INCONCLUSIVE 决策**，只调整下一轮一个主要变量；第 14 天不是强制等待条件，数据足够时无需空等。
- 发布后数据同龄窗口 T+24H / T+72H（必要时 T+7D）保持不变；资格 Q、蓝 V 关注、单帖浏览、主页点击、用户提出的真实问题必须分别呈报，缺数据标 `unknown`。没有逐帖点击不得以账号级主页访问替代。归因不明即描述性，不输出因果。
- 约每日 2 条原创（0–3 区间、可跳过）与约 25 分钟互动是 V2.0-R1 的**实验起始值，不是配额**；发现重复、无关、疑似骚扰、版权问题、平台警告或健康/工作成本超限立即停止风险动作。**不可通过增加模拟数据、自动发布、改账号或回避平台风控补齐计划。**

## 互动 V1：非历史来源的人工观察（2026-12-10）

[统一执行参考](../skills/x-organic-growth-operator/references/interaction-v1.md)。灵感/时间线历史 A/B/C 比较契约不变；搜索、Lists、热点、真实关系与自帖回复等新场景可在现有私有周报记录实际渠道，绝不把新渠道伪装成 timeline_ai 或新增 A/B/C 枚举。已发回复沿用 posts.csv 的真实 own/source URL、时间、模式和 notes，原生同龄快照仍用既有指标表；新渠道 experiment_variable 留空 source（可保留真实非来源备注），脚本 `_source` 不识别则 `untagged_posts`，不进入受控分析，不表示实际零结果。手工用既有快照和周报按组描述，记组内全部筛选/跳过/发送工时、去重真实往返、正曝光且有原生点击的逐帖比率中位数及缺失；账号 Q/净粉单独。不得从该探索性观察自动走正式 B/C route；经本人同意可走独立 USER_TOPIC 正常研究门禁。无需为了本专项解决既有真实handle/DNA正式比较限制或添加新数据结构。二次互动（自帖评论、作者/第三方回复、多轮与通知）按同一参考 §C 判断；同一讨论多轮只计一次有效交流，回复曝光不计合格首页曝光，净粉不归因单条回复。

## 7. 自然语言互动入口（2026-12-13）

日常不需要记规则名或文件路径，直接说需求即可。触发契约以 [AGENTS.md](../AGENTS.md) §X interaction entry、[CLAUDE.md](../CLAUDE.md) 与 [Interaction V1](../skills/x-organic-growth-operator/references/interaction-v1.md) 为准；本表只是日常用法映射，不构成第二套规则。

| 你说 | 走什么 | 边界 |
|---|---|---|
| “今天怎么运营 X” | 本手册 §0 建议顺序 + §6 复盘；Interaction V1 §A/§C | 说明今天可用输入与缺口；无可互动对象可跳过前置互动；不是自动配额或算法预热 |
| “先发帖还是互动” / “验证顺序” | §0 建议顺序 + §10 人工顺序实验规范 | 只给可调整建议/实验方案；不是硬编码状态机，不冒充既有 B/C 发现来源实验 |
| “找互动机会” | Interaction V1 §A/§A1 手动发现与筛选（Notifications、Top/Latest、Lists、Following/For You/Explore） | 需要用户提供可见帖子/截图/搜索摘要；URL 只是参考，不自动打开或抓取 |
| “看评论区” | Interaction V1 §C（自帖评论、作者/第三方回复、多轮、通知） | 需要可见评论/手工导出；点赞/关注通知不是评论；不可见内容标 `unknown` |
| “帮我复盘最近七天” / “帮我复盘最近七天的互动效果” | 普通描述性复盘：§C7 + 本手册 §6 + 私有 posts / x-metric-snapshots / 周报；§D 仅用于受控单变量实验 | 只基于实际记录；缺失数据标 `unknown` 或 `INSUFFICIENT_DATA`；受控 §D 复盘报 `INCONCLUSIVE`，不编造数量、效果或归因 |
| “从这些交流中帮我提取原创选题” | Interaction V1 §C6/§C7 + 现有 Editorial Ops / USER_TOPIC | 只给候选选题、角度与核查问题；第三方原帖不能单独变成完整奖励主帖，仍需本人实质输入与既有研究/文案门禁 |
| “这段对话还有必要继续吗” | §C4 | 无新增量、重复、对方已收尾、成本过高或存在风险就停止；没有固定回复轮数 |
| “帮我判断哪些用户值得长期交流” | §C6 | 只作定性关系判断；不新增 CRM、用户画像系统或关系数据库 |
| “这些讨论有哪些值得学习的观点、表达或真实用户需求” | §C6/§C7 | 复用私有周报与已有学习反馈；第三方原文、handle、截图和私信不进公开 Git |

## 8. 互动 → 原创 → 真实反馈 → 学习：手工可追溯路径（2026-12-14）

本节把已有入口串起来，不新增状态、指标账本或自动检索。记录时区分：草稿、具体环节已审批（研究签名与内容审核分别核实）、人工发布且登记真实 status URL、已有真实反馈（可为定性评论或可用指标）。这些是描述，不是新的统一状态枚举；研究签名不等于内容或发布批准。**草稿不能推断已发布；高互动不能推断业务价值或因果。**

| 步骤 | 现有入口/字段/位置 | 人必须提供 | 边界 |
|---|---|---|---|
| 1. 原始讨论来源 | 用户提供的帖子文本/截图/手工导出；Interaction V1 §A/C；私有周报或 `<PRIVATE_ROOT>/x-growth-en/` | 可见来源、真实观察时间、可公开范围 | URL 不自动访问；未见内容 `unknown`；第三方原文/handle/私信不进公开库 |
| 2. 本人观点 | Interaction V1 §C6/§C7；Owner 的草稿/笔记/提纲/口述转写 | 本人实质原创输入 | 没有本人输入只出研究/核查简报与问题，不出完整奖励主帖 |
| 3. 观察到的反馈 | 本文 §1–§3 的 posts.csv、x-metric-snapshots.csv、x-experiment-context.csv；反馈收件箱 `scripts/editorial_inbox.py add/report` | 真实 status URL、原发布时间、可得原生指标、脱敏观察 | 缺值留空/`unknown`，不填 0；浏览、点赞、关注不能单向归因给一条互动 |
| 4. 候选选题 | `editorial_inbox.py promote`（question/pain/request/criticism 才行）、`editorial_ops.py plan/handoff`；`x_learning_loop.py route` 仅在 `DESCRIPTIVE_ONLY` + 人决定 CONTINUE/ADJUST 时 | 选择或跳过、公开范围确认、具名 reviewer 与 `--confirm` | 一个 URL 可能同一人重复，不能当作独立需求；反馈不是付费需求；handoff 只生成既有 route 的 argv |
| 5. USER_TOPIC / Bundle / 签名研究 | `scripts/content_route.py start --mode topic`；`docs/PRECOPY-RESEARCH.md` 的五件Artifact与指纹回执 | 真实 USER_TOPIC、来源/Bundle、具名研究签名 | 编辑 Artifact 会使批准 `STALE`；没有 force；更换主题不能复用批准 |
| 6. 正式内容 | X 编辑门、`x_post.py` / `x_daily.py draft_post` → `review_post` → `package_post` | 人工复核意见、原创证明、图片/ALT（若选 image） | `MANUAL_ONLY`；包不等于发布；`publish_authorized=false` |
| 7. 人手工发布登记 | `x_post.py --mark-published` / `x_daily.py record_publish`，真实 `https://x.com/<handle>/status/<digits>` URL | 真人发帖、真实 URL、traceable handle | URL 语法不证明账号所有权；审核状态和 URL 不能证明本人原创 |
| 8. 可获得的真实反馈与学习 | `x_daily.py ingest_metrics`；`x_learning_loop.py analyze/route`；每周周报与 `editorial_*` 既有复盘 | 同年龄原生快照、实际人工分钟、具名决定 | 严格 B/C 受真实 handle/DNA 对齐限制；缺数据 `INSUFFICIENT_DATA`；不自动改 DNA 或策略 |

**可用操作与局限**：在已授权的本地资料中，`python scripts/editorial_ops.py search --data-dir <目录> --query <主题>` 可查找其支持的候选；`python scripts/editorial_inbox.py --data-dir <目录> report` 汇总反馈，人工用主题、来源和既有 ID 核对关联，不能假定 report 支持按 URL 搜索。`x_learning_loop.py analyze` 生成报告，历史回执可用 report_id 在已有私有 history 中查找；`x_daily.py status` 显示队列及待补指标。没有跨私有笔记的结构化语义检索；`notes`/`experiment_variable` 只能保存有限文本。字段不支持时，在已批准的私有周报记下来源引用、本人观点、真实反馈、后续内容 ID/URL 和可公开范围，并按日期、主题或引用人工查找；不把原文、身份、截图或客户信息复制进公开仓库。这是人工关联，不能冒称自动索引。

## 9. 五层评估与日/周/月复盘（2026-12-14）

| 层 | 实际可用数据与单位 | 时间窗与可比条件 | 缺失/隐私边界 |
|---|---|---|---|
| 曝光 | posts / x-metric-snapshots 的 `impressions`；来源帖的可见浏览只用于筛选 | X 原生同年龄窗 T+24H/T+72H/T+7D；严格比较还要同账号、实验 ID、语言、主题簇、定义、organic | 看不到留空/`unknown`；来源帖浏览不是自己的回复曝光或合格首页 Q；公开计数不区分付费 |
| 兴趣 | `profile_clicks`、`likes/reposts/replies/bookmarks`、链接点击；有效问答数需人工编码 | 同帖同龄；逐帖点击/千次曝光中位数要正曝光样本 | 点赞不是读者或需求；`qualified_signal_count` 为空不等于 0；回复曝光不计奖励资格 Q |
| 关系 | 同一讨论有无真实往返、重点读者/同行、私有 List 与周报定性记录 | 按讨论去重；多轮只算一次 | 不建 CRM/用户画像库；蓝 V 与粉丝数只是辅助；关注不自动变成长期关系 |
| 需求 | `editorial_inbox` 的 question/pain/request/criticism 分类、来源 URL、人工脱敏观察 | 同账号/平台/主题，按 URL 去重；N 条 URL 不等于 N 个人 | 赞美只观察；同意边界与原始证据留在私有位置；咨询不等于付费需求 |
| 商业价值 | `editorial_feedback.lead` 的匿名 OPC 交接回执、协议/付款须真人另行确认 | 需要明确同意、真实联系人证据与单独审批 | 匿名 handoff 不是已成交；客户信息、私信、报价不进公开库；不自动外联 |

`metric_windows.py` 只审计 T+24H / T+72H / T+7D；`x_learning_loop.py` 的严格 `--compare` 仅接受既有 B/C 发现来源组与 ≥5/组样本。`src/contentops/publish/x_tables.py` 另有 T+2H 可记录值，但没有对应的审计窗；不能把它当作 T+1H 支持。

日常用 `x_daily.py status` 只处理可见的真实待办；每 7 天按本文 §6 做描述性人审（真实发布/候选数、制作工时、去重往返、主页兴趣、风险），由 Owner 决定 CONTINUE / ADJUST / PAUSE / INCONCLUSIVE。月度可在同一私有周报/学习回执上汇总，不另设自动策略调整。经验、宿主 Skill 示例和 CI 只能证明工程规则；未经验证的经验保持 `HYPOTHESIS`，正式策略变更仍按现有治理与审批走。

策略经验也复用同一份私有周报，不新建规则账本：在 `x-rewards-weekly-review.md` 的「V2.0-R1 附加人工观察」写建议/经验、来源与证据、适用账号/受众/场景、验证状态和缺失；在「决策（本周只重点变一个因素）」写复查触发（建议 7 个真实运营日，或平台警告、垃圾互动倾向、疲劳、工作挤占等立即触发），并由具名 Owner 写 CONTINUE / ADJUST / PAUSE / INCONCLUSIVE。未验证内容保持 `HYPOTHESIS / NOT_RUN`，不得自动变成强制规则或修改账号 DNA。`x-daily-ops` 验收记录中有一个完全虚构、脱敏的填写示例；公开仓库不保存真实周报。

## 10. 顺序对照实验规范（2026-12-14；人工描述性，不新增主实验）

这是新的**发帖顺序**问题，不是既有 B/C 发现来源实验，不能把搜索/Lists/热点伪装成 `timeline_ai` 或 `inspiration_ai`。开始前把下面内容写入**已有私有周报**（不新建 CSV、枚举、定时任务或主账本）：账号与真实 handle、A/B 的 ISO 起止日（建议各 7 个连续日，共 14 天，可调整）、每组安排、内容数量/发布时间/评论区维护的匹配条件、主要观察指标、缺失规则与停止条件。A = 当天先做轻量主动互动再发帖；B = 先发帖再做互动。互动统一从同一个约 25 分钟预算支出，原创创作仍只计入总人工时间。一次只做这一个主实验；现有 B/C 发现来源实验必须先完成或暂停。

**记录窗口**：系统目前**不支持 T+1H**：`metric_windows.WINDOWS` 只有 T+24H/T+72H/T+7D，`x_learning_loop.py` 的 `--window` 也没有 T+1H。T+1H 只能用私有周报做人工记录：实际观察 ISO 时间、来源（`x_analytics` 手工导出等）、当时可得指标、覆盖率（有多少已发内容填了这一项）和干扰因素；绝不把私有笔记伪造为脚本输出。T+24H 可按既有 `x-metric-snapshots.csv` 的 18–36h 容差、同 `content_id`+真实 URL、同 `metric_definition_version` 手工导入并用 `x_daily.py metrics` / `x_learning_loop.py analyze` 查看。记录实际观察时间而非计划时间，未知指标留空/`unknown`。

**判断与停止**：到 14 天或双方各满 7 个连续块后，按同账号、同语言、同主题范围、同指标定义和同年龄窗做描述性对照；同时报告样本数、覆盖率、缺失和干扰（时间、热点、样本、账号变化）。有可解释的实践差异只供 Owner 参考；差异不明显就选择更省力、可持续的方式；数据不足标 `INCONCLUSIVE` 并停止，或由 Owner 决定是否另开验证。不宣称平台算法因果规律。平台警告、垃圾互动倾向、疲劳、工作挤占或既有时间/质量停止条件出现时立即提前停止；不允许补模拟数据、自动互动或绕过风控。

普通单帖或单条评论请求保持简短：一条决策与一条草稿（必要时一句 `OBSERVE` / `SKIP` 原因），不强制输出七维表、学习或关系分析。所有动作仍是 `MANUAL_ONLY`：不发布、不点赞、不关注、不私信、不抓取。
