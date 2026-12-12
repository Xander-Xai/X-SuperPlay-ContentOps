# X 本地运营数据闭环｜唯一执行手册（2026-12-07；V2.0-R1）

**权威优先级**：X 官方与安全规范 → ContentOps 真实账号 DNA → Strategy 的
[唯一 X 增长 SOP V2.0-R1](https://github.com/Xander-Xai/X-SuperPlay-Strategy/blob/main/01-Strategy/X-Original-Content-Rewards-Growth-V1.md)
→ [灵感/时间线专项](https://github.com/Xander-Xai/X-SuperPlay-Strategy/blob/main/03-Execution/X-Inspiration-vs-Timeline-Growth-Experiment-20261113.md)
→ 本工具的指标结果与人工批准。
本手册不创设额外回复配额、发布权限或评分标准。

**当前唯一 X 账号**使用旧兼容slug `x-superplay-english`，实际DNA是 `language:multi`（允许zh/en）、`MANUAL_ONLY`。**身份分工**：`account_slug=x-superplay-english` 只是内部账号标识（用于账号 DNA、配置、授权与工具默认值）；真实 X 用户名由 `x_post.py --mark-published` 从真实 status URL 提取并写入 `posts.csv.account_handle`，这是实际运营数据的匹配键。复盘分析可直接用真实 handle；也可传入已登记 DNA 的 slug，但只有该 DNA 的 `publication.handle_status=CONFIRMED` 且 `publication.handle` 非空时，工具才把 slug 解析为该真实 handle 再匹配。未确认时显式警告、不猜测、不自动改写历史数据；同一 handle 映射到多个 DNA 时直接拒绝。**同一账号**采用 V2.0-R1 实验基线：约每日 2 条原创（起始 0–3 区间，可跳过）、约 25 分钟高价值互动（起始参考 5–15 次，当前配置参考上限 20；Owner 可调整，非 X 官方阈值），全部人工时间 ≤120 分钟/天；不设固定中英比例。除 120 分钟预算外，所有数字都可经 `experiment_targets` 调整。逐条记录语言、原帖和自己帖子URL、实际工时。旧 V1.4 的 A40+B40+C80=160 回复、中文20+英文4=24 原创、以及更早的 4/day、28/week 均只作历史，不是当前目标。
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

**强制区别**：discovery_source 只表示你如何发现这个话题，
不表示 X 官方认为你的回复曝光来自灵感/时间线渠道。
账号净增粉和 Creator Studio 合格首页曝光 Q 是账号级单独口径，
不能从逐帖普通曝光反推。

## 3. 先探索，再严格 B/C 比较

探索性查看，不会宣布哪组更好（原创复盘与 S1 首轮观察用真实 handle；已登记且 `handle_status=CONFIRMED` 的 slug 也可）：

    python scripts/x_learning_loop.py analyze --data-dir "<PRIVATE_ROOT>\x-growth-en\templates" --account <真实handle> --window T+24H

正式两组对照，**必须指定四个范围**：

    python scripts/x_learning_loop.py analyze --data-dir "<PRIVATE_ROOT>\x-growth-en\templates" --account <已登记DNA的account或真实handle> --window T+24H --compare --experiment-id CEXP-20261113-001 --topic-cluster ai_agent --language en --definition native_v1

受控 `--compare` 要求 `--account` 能解析到一个已登记 X DNA：传 slug 时，该 DNA 必须已有 `publication.handle` 且 `handle_status=CONFIRMED`；传真实 handle 时，必须恰好映射到一个已登记 DNA。匹配使用解析后的真实 handle，而不是 slug。`publication.handle` 尚为 `UNKNOWN` 时，受控对照会明确拒绝而不是静默匹配零行；S1 原创复盘（不带 `--compare`）仍可直接用真实 handle。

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

[统一执行参考](../skills/x-organic-growth-operator/references/interaction-v1.md)。灵感/时间线历史 A/B/C 比较契约不变；搜索、Lists、热点、真实关系与自帖回复等新场景可在现有私有周报记录实际渠道，绝不把新渠道伪装成 timeline_ai 或新增 A/B/C 枚举。已发回复沿用 posts.csv 的真实 own/source URL、时间、模式和 notes，原生同龄快照仍用既有指标表；新渠道 experiment_variable 留空 source（可保留真实非来源备注），脚本 `_source` 不识别则 `untagged_posts`，不进入受控分析，不表示实际零结果。手工用既有快照和周报按组描述，记组内全部筛选/跳过/发送工时、去重真实往返、正曝光且有原生点击的逐帖比率中位数及缺失；账号 Q/净粉单独。不得从该探索性观察自动走正式 B/C route；经本人同意可走独立 USER_TOPIC 正常研究门禁。真实 handle/DNA 的正式比较限制不再需要绕开：受控比较会把已确认的 slug 解析为真实 handle（见 §3），本专项仍不添加新数据结构。二次互动（自帖评论、作者/第三方回复、多轮与通知）按同一参考 §C 判断；同一讨论多轮只计一次有效交流，回复曝光不计合格首页曝光，净粉不归因单条回复。

## 写作经验台账的存储权威（2026-12-13）

写作经验台账（`scripts/x_experience_ledger.py` + `src/contentops/x/experience.py`）是私有目录中的最小适配层，不替代任何既有台账。每个事实只有一个权威归属：

| 事实 | 权威归属 | 台账关系 |
|---|---|---|
| 案例观察与来源摘要 | `learning-cases.jsonl` | 权威；只存哈希，不存第三方原文 |
| 可复用写作机制与证据阶段 | `writing-experiences.json` | 权威；按 `mechanism_key` 合并 |
| 给人/Agent 阅读的摘要 | `experience-digest.md` | **仅派生**；重新生成，不得当作事实源 |
| 哪次检索返回了什么 | `retrieval-receipts.jsonl` | 审计记录，不是经验 |
| 哪份草稿用了哪个经验版本 | `application-receipts.jsonl` | 审计记录，不是经验 |
| 同龄数据说明了什么 | `feedback-receipts.jsonl` | 派生审计；指标仍以 CSV 为准 |
| 真实发布、时间与 URL | `posts.csv`（既有） | 只引用 `content_id` 与 status URL，不复制 |
| 同龄曝光与互动 | `x-metric-snapshots.csv`（既有） | 原地读取，不复制 |
| 账号级粉丝、Q、主页访问 | `x-account-snapshots.csv`（既有） | 不归因到单篇 |
| 实验范围、语言、主题、工时 | `x-experiment-context.csv`（既有） | 原地读取 |
| 同行作者基线研究 | Editorial Peers / Peer Patterns | 研究输入，不是自己的经验 |
| 真实读者需求 | Editorial Inbox | 需求记录，不是经验 |
| 周度人工复盘与决定 | 私有周报 | 人工叙述，不是规则引擎 |

现有 `posts.csv` 与三张指标表记录**发布了什么、观察到了什么**，但没有字段表达可迁移机制、证据阶段、草稿前的检索、以及草稿使用的经验版本。要表达这些关系，要么扩展公开表，要么保留一个只引用 ID 的私有台账；后者改动更小，且不复制指标表、发布索引或需求台账。真实私有目录兼容性仍为 `BLOCKED_STORAGE_VALIDATION`：不得读取或探测此前被拒绝的私有路径，`--confirm` 只是单次动作确认，不是真实私有写入的长期授权。所有写入持有 `ledger.lock`，两个 Coding Agent 并行不会丢失更新。

## 7. 自然语言入口（2026-12-12，不新增命令）

日常可以直接说需求；Agent 按下表复用本手册已有命令与私有周报，不新建引擎、评分或关键词库：

| 你可以说 | 使用的既有入口 |
|---|---|
| "把这个案例里可迁移的经验沉淀下来" | Copywriter 的 creator case-learning 参考 + Interaction V1 §C7；经验留在私有周报；私有经验台账（PR #264）可用时，用其 `record-case` / `record-experience`。未提供案例时先要帖子或截图，不编造。 |
| "写这条原创前，有没有相关经验可以参考" | Copywriter 的 Learning 段与 creator case-learning 参考；只召回本人已验证材料；`NO_MATCH` 是合法结果。台账可用时先 `search`，再 `record-application`。 |
| "看看我最近发的帖子表现怎么样" | 本手册 §1–§3：先 `init`，再 `x_learning_loop.py analyze --account <真实handle或已确认slug> --window T+24H`，读 `learning/latest.md`。 |
| "下一轮该试什么" | 读现有 Learning Brief + 周报模板，只选 **一个** 变量；由本人决定 CONTINUE / ADJUST / PAUSE / INCONCLUSIVE。 |

单条帖子的“为什么表现好”拆解属于互动/案例分析（Growth Operator + Interaction V1 §A），不是经验沉淀；只有你明确要求把结论保存下来、下次复用时，才走第一行的经验沉淀入口。

边界不变：抓取、登录、自动发布、自动点赞/关注/DM 都不在授权内；外部 URL 只作参考；未提供数据时标 `unknown` 或 `REAL_WORLD_UNVERIFIED`，不把模拟结果说成真实效果。
