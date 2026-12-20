# X 本地运营数据闭环｜唯一执行手册（2026-12-07；V2.0-R1）

**权威优先级**：X 官方与安全规范 → ContentOps 真实账号 DNA → Strategy 的
[唯一 X 增长 SOP V2.0-R1](https://github.com/Xander-Xai/X-SuperPlay-Strategy/blob/main/01-Strategy/X-Original-Content-Rewards-Growth-V1.md)
→ [灵感/时间线专项](https://github.com/Xander-Xai/X-SuperPlay-Strategy/blob/main/03-Execution/X-Inspiration-vs-Timeline-Growth-Experiment-20261113.md)
→ 本工具的指标结果与人工批准。
本手册不创设额外回复配额、发布权限或评分标准。

**当前唯一 X 账号**使用旧兼容slug `x-superplay-english`，实际DNA是 `language:multi`（允许zh/en）、`MANUAL_ONLY`。**身份分工**：`account_slug=x-superplay-english` 只是内部账号标识（用于账号 DNA、配置与工具默认值）；真实 X 用户名由 `x_post.py --mark-published` 从真实 status URL 提取并写入 `posts.csv.account_handle`。复盘可以按真实 handle 探索；注册 DNA 的 `publication.handle_status=CONFIRMED` 且唯一关联时，也可以用该 slug。未确认和未登记会在 JSON 与 Markdown 中提示，不猜测、不改写原始记录；冲突两种写法均拒绝。**同一账号**采用 V2.0-R1 实验基线：约每日 2 条原创（起始 0–3 区间，可跳过）、约 25 分钟高价值互动（起始参考 5–15 次，当前配置参考上限 20；Owner 可调整，非 X 官方阈值），全部人工时间 ≤120 分钟/天；不设固定中英比例。除 120 分钟预算外，所有数字都可经 `experiment_targets` 调整。逐条记录语言、原帖和自己帖子URL、实际工时。旧 V1.4 的 A40+B40+C80=160 回复、中文20+英文4=24 原创、以及更早的 4/day、28/week 均只作历史，不是当前目标。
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
account_handle=**真实 X 用户名**（由 `--mark-published` 从真实 status URL 写入；`x-superplay-english` 是内部 slug，只有确认关联后才转换成真实分析键）、x_post_url=**自己真正发布的回复链接**、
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

探索性查看，不会宣布哪组更好（用真实 handle 或已确认的 slug）：

    python scripts/x_learning_loop.py analyze --data-dir "<PRIVATE_ROOT>\x-growth-en\templates" --account <真实handle> --window T+24H

正式两组对照，**必须指定四个范围**：

    python scripts/x_learning_loop.py analyze --data-dir "<PRIVATE_ROOT>\x-growth-en\templates" --account <已登记DNA的account> --window T+24H --compare --experiment-id CEXP-20261113-001 --topic-cluster ai_agent --language en --definition native_v1

受控 `--compare` 要求唯一已确认的 X DNA，按真实 handle 匹配 posts.csv。关联缺失、未确认或冲突时拒绝受控比较。探索模式仍可按用户提供的真实 handle 查看，不获得账号权限；旧版仅以 slug 入表的记录最多作为探索性输入，不能冒充登记账号。已复盘的简报必须仍与当前真实 handle 一致才可进入人审路由。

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
X 账号经既有 `x_daily.py start-topic` USER_TOPIC 入口生成待审 `ContentIntent`（保留证据 URL、主题和决策角度，`approval_status=pending`），不调用通用 `content_route.py`。
**不自动批准、生产或发布。**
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

[统一执行参考](../skills/x-organic-growth-operator/references/interaction-v1.md)。灵感/时间线历史 A/B/C 比较契约不变；搜索、Lists、热点、真实关系与自帖回复等新场景可在现有私有周报记录实际渠道，绝不把新渠道伪装成 timeline_ai 或新增 A/B/C 枚举。已发回复沿用 posts.csv 的真实 own/source URL、时间、模式和 notes，原生同龄快照仍用既有指标表；新渠道 experiment_variable 留空 source（可保留真实非来源备注），脚本 `_source` 不识别则 `untagged_posts`，不进入受控分析，不表示实际零结果。手工用既有快照和周报按组描述，记组内全部筛选/跳过/发送工时、去重真实往返、正曝光且有原生点击的逐帖比率中位数及缺失；账号 Q/净粉单独。不得从该探索性观察自动走正式 B/C route；经本人同意可走独立 USER_TOPIC 正常研究门禁。只用已确认的 handle/DNA 做受控比较，不扩张来源枚举或表。二次互动（自帖评论、作者/第三方回复、多轮与通知）按同一参考 §C 判断；同一讨论多轮只计一次有效交流，回复曝光不计合格首页曝光，净粉不归因单条回复。

## 7. 自然语言互动入口（2026-12-13）

日常不需要记规则名或文件路径，直接说需求即可。触发契约以 [AGENTS.md](../AGENTS.md) §X interaction entry、[CLAUDE.md](../CLAUDE.md) 与 [Interaction V1](../skills/x-organic-growth-operator/references/interaction-v1.md) 为准；本表只是日常用法映射，不构成第二套规则。

| 你说 | 走什么 | 边界 |
|---|---|---|
| “从这些交流中帮我提取原创选题” | Interaction V1 §C6/§C7 + 现有 Editorial Ops / USER_TOPIC | 只给候选选题、角度与核查问题；第三方原帖不能单独变成完整奖励主帖，仍需本人实质输入与既有研究/文案门禁 |
| “帮我复盘最近七天的互动效果” | 普通描述性复盘：§C7 + 本手册 §6 + 私有 posts / x-metric-snapshots / 周报；§D 仅用于受控单变量实验 | 只基于实际记录；缺失数据标 `unknown` 或 `INSUFFICIENT_DATA`；受控 §D 复盘报 `INCONCLUSIVE`，不编造数量、效果或归因 |
| “这段对话还有必要继续吗” | §C4 | 无新增量、重复、对方已收尾、成本过高或存在风险就停止；没有固定回复轮数 |
| “帮我判断哪些用户值得长期交流” | §C6 | 只作定性关系判断；不新增 CRM、用户画像系统或关系数据库 |
| “这些讨论有哪些值得学习的观点、表达或真实用户需求” | §C6/§C7 | 复用私有周报与已有学习反馈；第三方原文、handle、截图和私信不进公开 Git |
| “今天去哪里互动” | Interaction V1 §A 发现入口 + 中英文可搜索关键词 | 推荐人工发现入口与可用搜索词；只按已有私有反馈调整方向，缺数据明说，不编造候选；不打开 X、不抓取 |
| “总结今天的互动” | Interaction V1 §C7 + 八维参考/私有经验台账 | 互动价值与学习价值独立；只用本人提供或已授权记录；经验写入须经确认并沿用既有授权台账；输出不出现私有路径，缺记录标 `unknown` / `INSUFFICIENT_DATA` |
| “今天我要发帖” | Copywriter 原创流程；先检索既有授权经验台账，再写初稿 | 至多用一条主要机制并说明边界；缺本人实质原创输入时只给研究简报与问题；缺台账或 `NO_MATCH` 如实说明，不套用未验证经验 |
| “复盘最近的数据” | 私有 CSV：`x_learning_loop.py analyze`；已有授权台账时用 `x_experience_ledger.py feedback` 交接 | 只看同龄、可比口径；缺数据标 `unknown` / `INSUFFICIENT_DATA`；下一轮至多一个变量由本人决定，不自动改规则或配额，不编造归因 |

普通单帖或单条评论请求保持简短：一条决策与一条草稿（必要时一句 `OBSERVE` / `SKIP` 原因），不强制输出七维表、学习或关系分析。所有动作仍是 `MANUAL_ONLY`：不发布、不点赞、不关注、不私信、不抓取。

`x_daily.py status` 输出 `data_source.kind`：`public_template`（`is_real_operating_queue: false`，仓库内模板/夹具）、`private_fixture`（`false`，仓库外但没有获授权配置或可核实来源，或没有运营记录；合成夹具同样归此类）或 `private_ledger`（`true`，仓库外且确有运营记录，并满足以下之一：已核实发布回执与该目录中的 published 记录匹配；或已确认账号配置 `handle_status=CONFIRMED` 且该目录中的 published 行/记录的状态 URL 属于该 handle）。仅有已确认账号 handle 和任意非空 CSV 不足以标为真实队列。回执含 `basis` 说明依据；外部项目路径显示为 `<PRIVATE_ROOT>/x-growth-en`，外部工作区显示为 `<PRIVATE_ROOT>/editorial-ops`，不输出本机真实私有路径。不得把模板、空夹具或含合成记录的外部夹具当作真实运营队列汇报。

## 8. 经验台账与反馈门禁

| 用户的意图 | 复用入口 |
|---|---|
| “这个帖子为什么数据好？” | Growth Operator 和 Interaction V1：说明观察与混杂因素，不自动写经验。 |
| “值得互动吗？把能迁移的经验留下” | 回复和学习分别判断；按 [八维参考](../skills/x-high-engagement-copywriter/references/learning-dimensions.md) 经确认后写一次，重复更新来源。 |
| “结合已有经验优化这篇原创” / “今天我要发帖” | 使用本人材料和 Copywriter；根据实际题材、受众、语言、形式与目标检索，至多用一条；缺证据不套用；缺本人实质输入只给研究简报与问题。 |
| “看看最近的数据，下一轮试什么？” / “复盘最近的数据” | 在已授权目录读取本节的既有 CSV，`x_learning_loop.py analyze`；已有授权台账时用 `x_experience_ledger.py feedback` 交接；看齐备窗口，只提一个变量，人工决定 CONTINUE / ADJUST / PAUSE / INCONCLUSIVE。 |

`scripts/x_experience_ledger.py` 只维护私有案例、机制及检索/应用/反馈回执；摘要是派生视图，不是规则或真实运营证据。发布和指标仍以既有 `posts.csv`、`x-metric-snapshots.csv`、账号快照及实验上下文为准，不复制入另一个指标库。初次写入需经本人批准；缺少私有目录或输入时不要建替代的公开台账。

`link-publication` 必须核对已有 `posts.csv` 发布索引（原创 `mode`、已发布 `status`、精确 `content_id` 与 `x_post_url`、匹配账号 handle）、当前机制应用回执和具名人工确认；同一 content ID 换 URL 报 `URL_CONFLICT`，完全一致才返回 `DUPLICATE`。

经验反馈按内容 ID、准确 URL、原创状态、账号、自然曝光、指标来源和口径，以及 T+24H / T+72H / T+7D 标记和实际同龄范围核对。使用既有 `x-experiment-context.csv` 匹配实验 ID、题材、语言，并使用帖表或同一上下文中已有的明确 `post_format`；旧表无格式或上下文不全时可看原始观察，不能判定支持。无新增表或迁移，不猜测缺项。两条有效实验记录和至少两条同组对照是下限，方向性信号仍只是描述性；缺对照、负向、无结论不能升级。只有主人复核才改阶段。旧的弱回执不升级；已有支持若复核未通过，不进入普通推荐；反证与原状态记入历史，撤销/淘汰可经确认标 `paused`，历史可查但不用于正向推荐。

本版本能本地执行测试，不代表 Claude Code、Codex、OpenCode 的独立新会话验收通过，也不代表已经合并或验证了真实运营价值。

第三方案例新写入按 X status ID 去重，换摘录、截图或域名不增加样本；不同时间的观察单独保留。没有 status ID 的摘录仅作探索，不计独立样本。相对表现需要人工提供同作者、同龄、同指标、未按表现筛选的对照并具名确认，信息不齐只作为探索。检索、应用、发布、反馈绑定机制版本；改写后不沿用旧证据晋级。外部指标为人提供的观察，转载地址和发布人自报都不是平台核实。
