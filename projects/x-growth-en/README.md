# X Bilingual Creator Track / Original Content Rewards

- [90 天原创奖励资格增长实验](original-content-rewards-90d.md)：当前计划草案，须人工确认账号、规则及实验恢复状态。
- **2026-12-20 增量（Owner 确认）**：首条台账可核验原创帖已手动发布并登记真实 URL（https://x.com/XanderShi_/status/2134507000465969495），handle 已按 URL 记录进账号 DNA；安卓 + Agent 为等价执行通道，不改变 V2.0-R1 基线、120 分钟预算与互动规则。指标只入私有台账。Personal Agent 机制见 [X Agent 运行手册](../../docs/X-AGENT-RUNBOOK.md)。X 长文入口为 `scripts/x_longform.py`（独立兄弟记录，人工包）。
- [资格截图的账号级快照模板](templates/x-rewards-eligibility-snapshots.csv)：只记录 Creator Studio 官方合格门槛；**没有自动采集**，公开库默认不保存真实个人账号指标。
- [每周人工复盘模板](templates/x-rewards-weekly-review.md)。
- [现有帖子索引](templates/posts.csv)、[账号观察](templates/x-account-snapshots.csv)和[帖子同龄快照](templates/x-metric-snapshots.csv)：既有数据事实源，新增计划不得覆盖旧记录。
- [项目账户契约](project.yaml)：当前 `language: multi`（允许zh/en）和 `publication_mode: MANUAL_ONLY`；本项目只绑定**同一个X账号**，旧英文目录名不表示另一账号。
- [创作者案例与最佳实践资产](../../skills/x-organic-growth-operator/references/creator-growth-patterns-2026-12-10.md)：选题、热点多角度、真实过程、互动/时段实验；[外部证据](../../skills/x-organic-growth-operator/references/creator-practice-research-2026-12-10.md)、[验收案例](../../skills/x-organic-growth-operator/references/creator-practice-acceptance-2026-12-10.md)。只作现有流程的参考，纯变现讨论不按奖励主线；真实数据在私有目录。
- Growth Operator: `../../skills/x-organic-growth-operator/`；X post gate: `../../scripts/x_post.py`；bridge: `../../scripts/x_growth_pipeline.py`。

**V2.0-R1 单账号实验基线（2026-12-07；非固定配额）：** 同一账号起始约每日 2 条原创（起始 0–3 条、可跳过），约 25 分钟高价值互动（起始参考 5–15 次，当前配置参考上限 20；Owner 可调整，非 X 官方阈值），全部人工时间 ≤120 分钟/天；默认 `post_format=text`，真实截图按需；不设固定中英比例。唯一数字权威是账号 DNA 的 `experiment_targets`；除 120 分钟预算外均可调整。这些不是平台许可或每日必须完成的数量。旧 V1.4 的 160 回复 + 24 原创、zh20/en4、A40/B40/C80 只作历史。每条记录 `language:zh|en`；没有真人审核与本人 X 真实 URL 的内容只能算草稿。

- 日常 X 互动入口：先按 [Growth Operator](../../skills/x-organic-growth-operator/SKILL.md) 与 [Copywriter](../../skills/x-high-engagement-copywriter/SKILL.md) 读取下述互动参考；直接粘贴原帖、截图、链接上下文、搜索结果、候选批次或收到的回复/通知并表达互动意图，即可进入人工辅助判断，不强制每帖评分/发帖。两套案例与互动资料共存，互动决策以 V1 为准。自帖评论、作者/第三方回复、多轮对话与通知按 [互动 V1 §C](../../skills/x-organic-growth-operator/references/interaction-v1.md) 判断；点赞/关注/屏蔽仅为人工建议，同一讨论只计一次。独立 Coding Agent 验收仍需真实执行证据。
- 互动意图路由：单帖判断/截图筛选/批量排序/评论撰写/收到回复与通知的判断统一由 Growth Operator 的 X interaction intent routing 处理（`REPLY_DRAFT` / `OBSERVE` / `SKIP`，仅对值得回复的候选给一条同语言草稿）；普通单帖回复保持简洁，显式筛选或批量才展示决策依据；不可见指标标 `unknown`；不打开 X、不抓取、不发布。宿主 Skill 发现与显式调用按 Claude Code / Codex / OpenCode 的机制执行，适配器 Skill Registry 不承担该调用。
- [互动增长 V1 执行参考](../../skills/x-organic-growth-operator/references/interaction-v1.md)：认证读者优先、混合人工发现、评论筛选/自然表达、关系与真实需求；首轮单变量观察与现有数据闭环。

**运营执行位置与身份（2026-12-08）：** 真实运营在**仓库外受控私有项目目录** `<PRIVATE_ROOT>/x-growth-en/` 进行，具体本机路径由 Owner 持有，不提交公开库；本目录只是公开结构模板。记录、校验与打包针对私有项目执行：`python scripts/x_post.py <PRIVATE_ROOT>/x-growth-en ...`；复盘用 `python scripts/x_learning_loop.py analyze --data-dir <PRIVATE_ROOT>/x-growth-en/templates --account <真实handle> --window T+24H`，两者共享同一 `templates/`，零拷贝交接。`account_slug=x-superplay-english` 只是内部账号标识；真实 X 用户名由 `--mark-published` 从真实 status URL 写入 `posts.csv.account_handle`，分析必须用真实 handle，不能用兼容 slug。发布 URL、真实发布时间、来源分类与实验上下文需完整关联；缺失值留空或记 `unknown`，不得填 0。第 7 天 Owner 即可决策 CONTINUE / ADJUST / PAUSE / INCONCLUSIVE，第 14 天不是强制等待条件。详见 [本地运营学习手册](../../docs/X-LOCAL-LEARNING-LOOP.md)。

**奖励主线原创边界（2026-12-08）**：默认商业化运营走奖励主线，需要本人实质原创输入（草稿、笔记、提纲或口述转写）。AI 可做检索、事实核查、选题/结构建议、数据分析与编辑反馈；缺本人输入时只输出研究/核查简报与问题，不产出完整可发主帖。人审评分、手动发布和真实 URL 都不是原创证明；普通非奖励写作须记录 `originality.purpose=general_writing`，不得当作奖励合格。平台原创资格只以 Creator Studio 观察为准。

**内容格式与人工审核**：原生纯文字原创使用 `post_format=text`（无图、无ALT）；图文原创使用 `post_format=image`（真实1600×900图片与ALT）。技术/新闻事实分析保持>=24/30及严格证据门槛；泛娱乐/生活类使用>=20/30、原创性和真实语境各>=4的人工审核档，不强制技术实测。每条均须人工确认和真实发布URL；这些评分不是平台流量预测。

**状态边界**：ContentOps 对 X 已集成离线内容审核和人工发布门禁；X 平台真实发布、官方认证粉丝/合格首页曝光导入、最终收益资格均未在此仓自动实现。原 `X-SuperPlay-X-Growth-OS` 属待下线迁移来源，不是未来执行仓。严格禁止把 GitHub 文件写入视为 X 发帖成功。

- High-engagement **original post writing**: [x-high-engagement-copywriter](../../skills/x-high-engagement-copywriter/SKILL.md) — conversation-derived hypotheses, editorial drafts and A/B design, **not** verified virality or an auto-publish tool. This registered account is explicitly bilingual. Chinese and English posts use the same account slug; no second account or separate approval is required.

### Copywriter offline validation and learning

- Skill: [X high-engagement copywriter](../../skills/x-high-engagement-copywriter/SKILL.md). Verified source IDs S01–S10 + summary-only S11 are in [sample ledger](../../skills/x-high-engagement-copywriter/references/sample-ledger.json); the pasted examples' X performance remains **user-reported, not authenticated here**.
- Runnable draft example: [synthetic JSON fixture](../../tests/fixtures/x-copywriter-draft.json). Draft checker (no platform access): \`python skills/x-high-engagement-copywriter/tools/check.py --corpus\` and \`python skills/x-high-engagement-copywriter/tools/check.py --check tests/fixtures/x-copywriter-draft.json\`.
- After **real manual publication**, retain account-specific real X URL and metrics in the existing \`templates/posts.csv\` and \`templates/x-metric-snapshots.csv\`. Label \`posts.csv.experiment_variable\` with \`cw:Pxx:hook_variant\` then use \`python skills/x-high-engagement-copywriter/tools/check.py --review projects/x-growth-en --age-window T+24h\` for descriptive review. No auto-publish and no new analytics table.

**2026-11-14 内容优化**：三轴「表达形式 × 话题领域 × 内容目标」与有价值的关系回访，仅为人审/数据观察，不新增每日配额或自动回复。详见 [X Organic Growth Operator](../../skills/x-organic-growth-operator/SKILL.md)、[X High-Engagement Copywriter](../../skills/x-high-engagement-copywriter/SKILL.md) 和 [本地运营学习手册](../../docs/X-LOCAL-LEARNING-LOOP.md)。视频不属于现有 `post_format=text|image` 发布门禁，须另走原创版权和人审流程，不可伪装为此项目已发布。
