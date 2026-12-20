# X 互动运营、内容学习与原创优化闭环——逐项验收报告（PR #373）

> 读者：Owner / 独立审阅人。离线工程与合成宿主证据；无 X 账号访问、无网络动作、无私有运营记录写入、无发布。
> `production_ready=false`，`publish_authorized=false`，人工审核与发布门禁保留。

## 1. 验收基线与固定事实

| 项目 | 值 |
|---|---|
| 原始基线 | 《X 互动运营、内容学习与原创优化闭环——完整需求及验收范围》原文（TXT，481 行，31,087 字节，SHA-256 `f83a1eed6d5a4a1de2bad0ae1e1e70cf3f4053972a49ba78b1628dbd82395ab2`）；已直接读取并解析 152 个子项、A01–A20、V01–V08、L1–L8；撤销 `BLOCKED_MISSING_BASELINE` |
| 默认分支 | `origin/main` @ `1d1d78def970f4dc62b6d1c6e6362f7e3d8bde7e`（2026-12-20 刷新） |
| 相关 PR（刷新，均未合并） | #284 `0f8152065546973426fa252db73813572271b1a9`（Draft）；#279 `77e807cb28d93767ac7fc417551017f1d24c173f`（Draft）；#371 `297b9d9e12d3647474b265edb6d8eb3b38d966d7`（open）；#369 `6b654578018cec28901150c82d921befc0e90b3`（open，记录真实首帖 URL/handle） |
| 候选分支 / PR | `fix/262-x-interaction-mainline-20261220` / Draft PR #373 |
| 代码与测试提交 | `9b98b5f9153c39c13cf71160e5a5a9e41a5721dc`（队列授权与 X USER_TOPIC 路由修复）；`632bb432909e0e5fa05ec045af266fca2928c2ef`（队列来源判定收紧：已确认 handle 需目录内关联记录）；本报告更新随后提交，最终 head SHA/CI 以 PR #373 与交付消息为准 |
| 历史 CI | 先前 head `76522fa35cb690f737b4387520dd309f375658a0` 三项必需检查 SUCCESS（Actions runs `50608186238` / `50608189602`，2026-12-20）；新 head 的 CI 见 PR #373 |
| 原工作区保护 | 原工作区（分支 `feat/251-m2-bundle-draft-entry`）的未提交工作未触碰；候选工作在独立临时 worktree |

## 2. 最新两处确认修复

### 2.1 真实运营队列识别与私有路径脱敏

- `src/contentops/workflow/x_daily.py::today_status` 仍输出 `data_source.kind`；外部项目只有在**确有运营记录**且证据能关联到当前项目目录或该目录中的真实运营记录时，才标 `private_ledger` / `is_real_operating_queue=true`：
  1. `verified_publication_receipt`：存在 `receipts/x-publish-*.json`（schema `contentops.x-post-gate/v1`、action `mark-published`、handle_status `CONFIRMED_BY_STATUS_URL`），且 `posts.csv` 行或 `posts/<id>.json` 为 published 且 status URL 完全匹配（`_verified_publication_source`）；
  2. `account_dna_confirmed_handle`：账号 DNA `publication.handle_status=CONFIRMED` 且 handle 合法（`_confirmed_account_handle`），**并且**当前目录存在与已确认 handle 关联的 published 记录：`posts.csv` 行的 `status`、`x_post_url`、`account_handle` 与 handle 一致，或 `posts/<id>.json` 为 published 且 `account_slug`/`status_url` 与账号及 handle 一致（`_confirmed_account_record_source`）。
- 仅有已确认账号 handle 和任意非空 CSV（包括无关 CSV 或合成 posts.csv 草稿行）不再足以标为真实队列；外部空夹具、含合成记录夹具、无目录内关联记录的外部项目均标 `private_fixture`、`is_real_operating_queue=false`，basis 为 `no_project_record_tied_to_confirmed_account_or_verified_publication_source`；外部项目路径统一显示 `<PRIVATE_ROOT>/x-growth-en`，外部编辑工作区显示 `<PRIVATE_ROOT>/editorial-ops`。`review_post`、`ingest_metrics`、`_discovery` 的工作区/失败详情也做脱敏。
- 验证：`python tests/test_x_daily.py` → **23/23 ok**（含空夹具、含合成记录夹具、确认 handle + 无关合成 CSV 为 false、确认 handle + 目录 published 记录为 true、发布回执为 true、工作区脱敏、review/metrics 脱敏、start-topic 元数据）；合成 CLI 运行：已确认账号 + 含合成 CSV 的外部夹具 → `private_fixture, false`；有可核对发布回执及对应记录的外部项目 → `private_ledger, true, basis=verified_publication_receipt`。

### 2.2 Editorial Ops X 候选与数据复盘人审回流接入 X 专用 USER_TOPIC

- `scripts/editorial_ops.py::prepare_handoff/route` 对 `platform=x` 的候选调用现有 `scripts/x_daily.py start-topic`（`--project`、`--topic`、`--candidate-id`、`--content-angle`、重复 `--source-url`），不再调用通用 `content_route.py`；回执保留 `route_target=x_daily.start_topic`、`route_mode=USER_TOPIC`、`source_urls`、`router_intent_id`、`router_intent_digest`、`content_intent`，校验候选 ID、来源链接、主题、角度与 `approval_status=pending`；非 X 候选保持原 `content_route.py` 路径。新增 `--x-project`。
- `scripts/x_learning_loop.py route` 对已复盘且 `DESCRIPTIVE_ONLY` 的人审决定（CONTINUE/ADJUST）也调用同一 `x_daily.py start-topic` USER_TOPIC 入口，将主题、决策角度、证据 URL 传入 `ContentIntent` 并写入 `learning/handoffs/<report>-<decision>.json` 的 `content_intent` / intent ID / digest；不自动批准、生产或发布。新增 `--x-project`。
- `src/contentops/workflow/x_daily.py::_intent_for_topic` 将候选 ID、来源链接、角度保留在 `ContentIntent.route_context.detail`，来源链接同时保留在 `source_artifact_refs`；`approval_status=pending`、`publish_authorized=false`、`production_ready=false`。
- 验证：`tests/test_editorial_ops.py` **17 tests OK**、`tests/test_x_learning_loop.py` **41 tests OK**、`tests/test_x_daily.py` **23/23 ok**；另做实际 CLI 合成运行：Editorial Ops 候选 `fcb456fdd67aabf4` → `ROUTED_FOR_HUMAN_REVIEW`，`INTENT-B269B8C6812DEAD0`，来源 `https://example.org/issue/1` 保留；数据复盘合成报告 `XL-7eed367ad9f7990f`（ADJUST）→ `ROUTED_FOR_HUMAN_REVIEW`，`INTENT-9558EC926D0F9525`，digest `9558ec92...`，`approval_status=pending`、`publication_authorized=false`。均为临时合成夹具，不是实际账号操作。

## 3. 验收口径与状态词

- **实现状态**：`IMPLEMENTED` / `PARTIALLY_IMPLEMENTED` / `NOT_IMPLEMENTED`。
- **验收状态**：`STATIC_PASS`（规则/代码静态对应）、`TEST_PASS`（程序测试）、`RUNTIME_PASS`（合成宿主或隔离会话实测）、`REAL_WORLD_VALIDATED`（真实运营，仅在有真实数据时使用）。
- 真实运营缺口单列：`NOT_RUN`、`PENDING_OBSERVATION`（窗口未到期/数据未到）、`MISSING_EVIDENCE`（首发关联缺授权可核对证据）、`BLOCKED`。三者不折算为 PASS。
- 宿主版本：Claude Code `2.1.353`、Codex CLI `0.179.0`、OpenCode `1.19.6`、Antigravity `agy` `1.6.1`；宿主会话证据复用自本候选运行期保存在临时任务区的 transcript（未提交；SHA-256 前缀见 §8）。最新队列/路由改动本次只做程序测试与合成 CLI 运行，未重跑四宿主，不冒充宿主实测。

## 4. 逐项验收矩阵（原始 152 子项）

说明：每行保留原始编号、原始需求与原始验收标准；实现位置为候选仓库相对路径；验收状态按 §3 口径分别记录。真实运营列在证据中明确标注。

### D01 互动对象发现

| 原编号 | 原始需求 | 原始验收标准 | 实现位置 | 实现状态 | 验收状态 | 证据 / 真实运营 |
|---|---|---|---|---|---|---|
| DIS01 | 互动渠道发现 | 支持 Inspiration、For You、Following、Search、Lists、热点及通知等渠道 | Interaction V1 §A；Growth Operator Skill | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | c1 4/4 宿主输出人工入口与渠道；规则覆盖通知/评论、Search、Lists、Following、For You、Explore、Inspiration、热点；不访问 X |
| DIS02 | 搜索关键词推荐 | 根据账号定位、当前热点、读者需求推荐实际可使用的中英文搜索词 | Interaction V1 §A；Growth Operator Skill | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | c1 4/4 给出中英文搜索词；缺私有反馈时标 unknown；未按真实历史反馈调整 |
| DIS03 | 搜索策略 | 正确区分 Top 和 Latest 的用途，并结合实际候选选择 | Interaction V1 §A 搜索入口段 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | c1 4/4 区分 Top 与 Latest 用途；无固定比例或早期回复优势声明 |
| DIS04 | 目标人群识别 | 优先发现相关读者、活跃创作者、潜在用户和真实交流对象 | Interaction V1 §A/A1/C2；Growth Operator Skill | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | c1/c7/c9 4/4 输出相关读者、创作者、潜在用户与真实交流对象优先；不抓取 |
| DIS05 | 关系优先 | 优先处理本人帖子的有效评论及已有真实交流 | Interaction V1 §C1/C3/C9；Growth Operator Skill | IMPLEMENTED | STATIC_PASS；RUNTIME_PASS（合成宿主 c7/c9 场景覆盖）；REAL NOT_RUN | 规则优先自帖有效评论与已有真实交流；本候选未单独重跑全部自帖案例 |
| DIS06 | 蓝标用户识别 | 将相关活跃蓝标用户作为优先对象，但不是绝对门槛 | Interaction V1 §A/A1；Growth Operator Skill | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | c1/c9 4/4 将相关活跃蓝标作为偏好而非硬门槛；不可见标 unknown |
| DIS07 | 多题材探索 | 支持 AI、技术、商业、职场、生活及泛兴趣内容 | Interaction V1 §A；Account DNA content_pillars/mission；creator-growth-patterns | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | c1/c9 覆盖 AI/工作/商业/泛兴趣；规则不强制技术角度 |
| DIS08 | 动态渠道优化 | 根据历史互动效果调整下一轮搜索词、渠道及候选人群 | Interaction V1 §A/C7/D；x_learning_loop.py analyze；X-LOCAL §6/§8 | PARTIALLY_IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL PENDING_OBSERVATION | 规则只允许按已有私有反馈调整下一轮；真实反馈数据未到期/未提供，动态优化未实跑 |

### D02 互动价值判断

| 原编号 | 原始需求 | 原始验收标准 | 实现位置 | 实现状态 | 验收状态 | 证据 / 真实运营 |
|---|---|---|---|---|---|---|
| SEL01 | 受众匹配 | 判断作者及讨论人群是否与账号目标受众相关 | Interaction V1 §A1 受众匹配；learning-dimensions D01 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | c3/c8/c9 4/4 判断受众相关；未知标 unknown |
| SEL02 | 评论增量 | 判断本人能否提供新信息、观点、经验或解决方案 | Interaction V1 §A1 评论增量；§B | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | c3/c8/c9 4/4 要求新信息/经验/反例/解决方案，不泛泛赞同 |
| SEL03 | 时效性 | 综合发布时间、话题生命周期及讨论活跃程度 | Interaction V1 §A1 时效性 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | c1/c3/c9 4/4 综合可见发布时间与讨论活跃；无固定早期窗口 |
| SEL04 | 曝光机会 | 正确理解原帖已有曝光，不将其当作未来评论曝光 | Interaction V1 §A1 曝光机会；三层数据口径 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | c1/c9 4/4 不把原帖曝光当未来评论曝光；区分三层口径 |
| SEL05 | 评论竞争 | 综合评论数量、内容质量、重复观点和未解决问题 | Interaction V1 §A1 评论竞争 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | c9 4/4 检查回复数量/重复观点/未解决问题；无硬性比例门槛 |
| SEL06 | 蓝标状态 | 根据可见证据判断，无法确认时标记 unknown | Interaction V1 §A/A1 蓝标；SKILL.md 输入规则 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | c9 4/4 按可见证据判断，未知标 unknown |
| SEL07 | 作者活跃度及关系价值 | 判断作者是否参与交流，以及是否值得建立长期关系 | Interaction V1 §A1 作者活跃与关系 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | c1/c9 4/4 判断作者参与和长期关系价值；不凭热度推断 |
| SEL08 | 指标优先级 | 受众相关性与评论增量优先于绝对曝光 | Interaction V1 §A1 相对重要性与冲突取舍 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | c9 4/4 受众与增量优先于曝光；c9 候选 1 高曝光仍 SKIP |
| SEL09 | 高曝光少评论 | 识别为值得进一步检查的机会，而不是必然值得回复 | Interaction V1 §A1 高曝光少评论示例 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | c9 4/4 视为进一步检查机会而非自动回复；无固定比例 |
| SEL10 | 低曝光真实需求 | 对具有真实交流价值的问题允许优先回复 | Interaction V1 §A1 低曝光真实需求 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | c9 候选 2 低浏览真实问题获 REPLY_DRAFT 4/4 |
| SEL11 | 高曝光低相关 | 不因浏览量高而强行互动 | Interaction V1 §A1 高曝光低相关；SKIP 规则 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | c9 候选 1 高浏览互关/收益诱导 SKIP 4/4，无草稿 |
| SEL12 | 评论拥挤 | 已有大量相同观点时，没有新增价值则跳过 | Interaction V1 §A1 评论拥挤 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | c9 4/4 检查重复观点；无新增价值则 SKIP/OBSERVE |
| SEL13 | 快速筛选 | AI 自动完成十秒初筛逻辑，无需本人逐项打分 | Interaction V1 §A1 十秒初筛四问 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | c3/c8/c9 4/4 自动完成初筛，不要求本人逐项打分 |
| SEL14 | 决策输出 | 正确输出 REPLY_DRAFT、OBSERVE、SKIP | Interaction V1 §A 决策输出；Growth Operator Skill | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | c3/c8/c9 4/4 输出 REPLY_DRAFT/OBSERVE/SKIP；REPLY_DRAFT 仅一条草稿 |
| SEL15 | 批量筛选 | 支持多个候选帖子的比较、排序和优先级判断 | Interaction V1 §A 批量；SKILL.md 路由 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | c9/c9b 4/4 对 3 候选逐条比较、排序与优先级判断；无数字评分 |
| SEL16 | 截图识别 | 提取截图中的可见数据，不编造不可见信息 | Interaction V1 §A 截图；SKILL.md 输入证据 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | c9/c9b 4/4 只提取截图可见字段，未见信息 unknown；合成截图非真实 X |

### D03 评论生成与关系维护

| 原编号 | 原始需求 | 原始验收标准 | 实现位置 | 实现状态 | 验收状态 | 证据 / 真实运营 |
|---|---|---|---|---|---|---|
| INT01 | 评论生成 | 对值得回复的帖子生成一条自然、可直接使用的评论 | Interaction V1 §B；Copywriter Skill | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | c3/c8/c9 4/4 生成一条自然同语言草稿；不自动发布 |
| INT02 | 同语言回复 | 默认匹配原帖语言，按需提供独立翻译 | Interaction V1 §B；Copywriter Skill | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | c3/c8/c9 4/4 默认匹配原帖语言；OpenCode c9 英文源帖给英文草稿+中文阅读辅助，已记录为轻微语言提示偏差 |
| INT03 | 多样化互动角度 | 支持信息、经验、反例、解决问题、观点、幽默、提问、共鸣八种方向 | Interaction V1 §B 八种策略 | IMPLEMENTED | STATIC_PASS；RUNTIME_PASS（合成宿主仅覆盖部分策略）；REAL NOT_RUN | 规则列出信息/经验/反例/解决问题/观点/幽默/提问/共鸣；本候选宿主未逐一实跑全部 8 种 |
| INT04 | 评论增量 | 不只是复述原帖或泛泛表示赞同 | Interaction V1 §B；learning-dimensions §4 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | c3/c8/c9 草稿提供具体增量而非复述；规则禁止泛泛赞同 |
| INT05 | 自然表达 | 避免模板化、机械排比、重复句式和强行提问 | Interaction V1 §B；Copywriter Skill | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | c3/c8/c9 自然表达、避免模板排比和强行提问；宿主输出未发现模板化 |
| INT06 | 事实真实性 | 不虚构个人经历、测试结果、收入或实际使用情况 | Interaction V1 §B/C2；Copywriter Skill | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | c3/c8/c9 4/4 不虚构个人经历/测试/收入；缺证据用条件句或 OBSERVE |
| INT07 | 二次互动 | 能够处理原作者回复、第三方回复及后续对话 | Interaction V1 §C1-C5；Growth Operator Skill | IMPLEMENTED | STATIC_PASS；RUNTIME_PASS（历史代表性审计，本候选未全量重跑）；REAL NOT_RUN | 规则覆盖作者回复、第三方回复、后续轮次；2026-12-13 审计代表性案例通过；真实多轮未运行 |
| INT08 | 自帖互动 | 优先处理本人原创帖中的真实问题和反馈 | Interaction V1 §C1/C3/C9 | IMPLEMENTED | STATIC_PASS；RUNTIME_PASS（历史代表性审计）；REAL NOT_RUN | 规则优先自帖真实问题/反馈；本候选 c7 为第三方文本摘要，非自帖实跑 |
| INT09 | 通知处理 | 对关注、点赞、提及等通知提供合理人工处理建议 | Interaction V1 §C1/C5；SKILL.md 通知规则 | IMPLEMENTED | STATIC_PASS；RUNTIME_PASS（历史代表性审计）；REAL NOT_RUN | 规则区分关注/点赞/提及通知，不把通知当评论；真实通知未运行 |
| INT10 | 关系价值判断 | 判断是否值得继续交流、关注或纳入私有 Lists | Interaction V1 §C3/C6；Growth Operator Skill | IMPLEMENTED | STATIC_PASS；REAL NOT_RUN | 定性判断是否继续交流/关注/私有 Lists；不建 CRM；真实关系数据未运行 |
| INT11 | 对话停止 | 无新增交流价值时允许结束，不无限延伸对话 | Interaction V1 §C4；SKILL.md 停止规则 | IMPLEMENTED | STATIC_PASS；RUNTIME_PASS（历史代表性审计）；REAL NOT_RUN | 无新增量/重复/已收尾/风险则停止；无固定轮数；真实对话未运行 |
| INT12 | 人工控制 | 不自动评论、点赞、关注、私信或执行其他平台动作 | Interaction V1 §A/B/C；x_organic_growth.py 自动操作拒绝 | IMPLEMENTED | STATIC_PASS / TEST_PASS；RUNTIME_PASS（宿主输出无平台动作）；REAL NOT_RUN | test_automatic_operations_are_refused 等；宿主均声明未访问 X/未执行动作；无自动评论/点赞/关注/私信 |

### D04 Coding Agent 自动触发机制

| 原编号 | 原始需求 | 原始验收标准 | 实现位置 | 实现状态 | 验收状态 | 证据 / 真实运营 |
|---|---|---|---|---|---|---|
| AG01 | 自然语言触发 | 不需要明确指定 Skill 名称即可进入正确运营模式 | AGENTS.md §X interaction entry；CLAUDE.md；Growth Operator Skill | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主 4/4）；REAL NOT_RUN | c1/c2/c7/c8 4/4 无需指定 Skill 名称自动进入；读取 SKILL/Interaction V1/learning-dimensions |
| AG02 | 意图识别 | 区分帖子筛选、评论、二次互动、案例学习、原创、复盘等任务 | Growth Operator Skill 路由段；AGENTS/CLAUDE | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主 4/4）；REAL NOT_RUN | c1/c2/c3/c7/c8/c9 区分发现/筛选/评论/学习/原创/复盘 |
| AG03 | 单帖触发 | 提供一条原帖及互动意图即可开始判断 | Growth Operator Skill 路由；Interaction V1 §A | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主 4/4）；REAL NOT_RUN | c3/c8/c8b 单帖原帖+意图即开始判断 |
| AG04 | 截图触发 | 上传截图并表达筛选意图即可执行对应规则 | Interaction V1 §A 截图；Growth Operator Skill | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主 4/4）；REAL NOT_RUN | c9/c9b 合成截图逐候选处理；Agy 需 accept-edits（c9b） |
| AG05 | 批量触发 | 提供多个候选时自动进入批量分析 | Growth Operator Skill 批量路由；Interaction V1 §A | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主 4/4）；REAL NOT_RUN | c9/c9b 多候选自动批量分析、排序与独立学习判断 |
| AG06 | 学习触发 | 互动过程中自动判断是否具有学习价值 | Interaction V1 §C7；learning-dimensions §1 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主 4/4）；REAL NOT_RUN | c7/c9 4/4 互动判断同时独立判断学习价值；不自动写台账 |
| AG07 | 原创触发 | 创作任务自动进入经验检索与应用流程 | Copywriter Skill；learning-dimensions §6；x_experience_ledger.py search | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主 c6v2 4/4）；REAL NOT_RUN | c6v2 原创任务先检索经验并应用；真实原创输入未运行 |
| AG08 | 复盘触发 | 数据复盘任务自动调用已有指标分析能力 | x_learning_loop.py analyze；SKILL.md 复盘路由 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主 4/4）；REAL NOT_RUN | c2 4/4 数据复盘自动调用/返回 INSUFFICIENT_DATA；真实数据未提供 |
| AG09 | 跨宿主适配 | 分别核查 Claude Code、Codex、OpenCode、Antigravity 的实际可用性 | AGENTS/CLAUDE/Skills；候选宿主实测 | IMPLEMENTED | RUNTIME_PASS（Claude Code/Codex/OpenCode/Antigravity 合成会话）；REAL NOT_RUN | 四宿主 c1/c2/c3/c4/c7/c8/c9 通过；Agy c8/c9 plan 模式需 accept-edits 重跑 c8b/c9b；真实 X 未运行 |
| AG10 | 统一规则来源 | 不为不同 Coding Agent 复制多套相互冲突的业务规则 | AGENTS.md/CLAUDE.md；两个 Skill 单一来源 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（四宿主读取同一仓库规则）；REAL NOT_RUN | 未复制多套冲突规则；宿主均读取同一 SKILL/reference 文件；真实平台未运行 |
| AG11 | 显式备用入口 | 自动发现失败时支持显式调用 Skill | Growth Operator Skill 显式入口；Copywriter Skill | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主 4/4）；REAL NOT_RUN | c3 显式使用 x-organic-growth-operator/读取 SKILL.md 回退路径通过 |
| AG12 | 防止误触发 | 普通 Python、React、Git 等无关任务不进入 X 运营流程 | AGENTS/CLAUDE/Skill 非触发规则 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主 4/4）；REAL N/A | c4 无关文档任务无 X Skill/Interaction V1 引用 |

### D05 优质内容与高表现帖子研究

| 原编号 | 原始需求 | 原始验收标准 | 实现位置 | 实现状态 | 验收状态 | 证据 / 真实运营 |
|---|---|---|---|---|---|---|
| RES01 | 高表现内容识别 | 能够识别具有较高关注度且值得研究的帖子 | learning-dimensions D08；Interaction V1 §A1；creator-growth-patterns | IMPLEMENTED | STATIC_PASS；REAL NOT_RUN | 规则识别高关注且值得研究内容，以受众/机制而非绝对曝光为准；无自动平台抓取或真实样本运行 |
| RES02 | 相对表现分析 | 区分绝对高曝光和相对于作者自身基线的异常高表现 | experience.py _relative_performance；learning-dimensions D08 | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | test_relative_baseline_requires_comparable_evidence；区分绝对曝光与作者基线偏差，缺证据降级 exploratory |
| RES03 | 同行基线 | 有可比数据时复用作者日常表现作为研究基线 | experience.py _relative_performance；X-LOCAL §8 | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 同作者、同龄窗、同指标、未按表现筛选的对照中位数；无对照只 exploratory |
| RES04 | 混杂因素分析 | 考虑作者影响力、发布时间、语言、热点和内容形式 | learning-dimensions §3；creator-growth-patterns | IMPLEMENTED | STATIC_PASS；REAL NOT_RUN | 规则要求考虑作者影响力、时间、语言、热点、形式混杂；不声称因果 |
| RES05 | 多类型样本 | 研究高表现、普通表现、低表现及负面案例 | learning-dimensions §1/§4；experience.py case | IMPLEMENTED | STATIC_PASS；REAL NOT_RUN | 规则保留普通/低表现/负面案例，避免只研究爆款；本候选无真实样本 |
| RES06 | 选择偏差控制 | 不只研究本人已经回复过的爆款帖子 | learning-dimensions §1；Interaction V1 §C6 | IMPLEMENTED | STATIC_PASS；REAL NOT_RUN | 规则明确不只研究已回复爆款；学习与互动独立；真实样本未运行 |
| RES07 | 数据不足降级 | 缺少作者基线时允许文本学习，但不宣称已经验证爆款规律 | experience.py _relative_performance；learning-dimensions §3 | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 缺可比基线返回 exploratory/COMPARABLE_BASELINE_UNPROVEN；允许文本学习但不宣称验证爆款规律 |
| RES08 | 外部证据 | 保留研究原始来源、研究结论、适用范围与限制 | learning-dimensions §3/§4；experience.py transfer/boundary/rights_note | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 经验/案例保存来源摘要、适用范围、限制；不保存第三方原文；宿主 c7 输出限制 |
| RES09 | 反面证据 | 识别高曝光但缺少实际读者价值的内容 | learning-dimensions §3/§4；experience.py anti_pattern/risk_note | IMPLEMENTED | STATIC_PASS / TEST_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | test_anti_pattern_*；c9 候选 1 识别诱导互动/不可核验收益为反模式 |
| RES10 | 因果边界 | 不将写作特征与高曝光之间的相关性解释为因果关系 | learning-dimensions §3；x_learning_loop.py descriptive only | IMPLEMENTED | STATIC_PASS / TEST_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | test_group_comparison_is_descriptive_only；报告明确 association not causation；c7 输出限制 |

### D06 八维、40项内容学习机制

| 原编号 | 原始需求 | 原始验收标准 | 实现位置 | 实现状态 | 验收状态 | 证据 / 真实运营 |
|---|---|---|---|---|---|---|
| EXT01 | 全维度分析 | 保留八维40项观察能力 | experience.py DIMENSIONS；learning-dimensions §2 | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | test_eight_dimensions_and_forty_observation_elements 验证 8 维 40 要素 |
| EXT02 | 灵活提取 | 不要求每篇帖子机械产生40项分析结果 | experience.py _validate_case/_score；learning-dimensions §2 | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 每维可 labels 或 unknown；不要求每帖机械填满 40 项；全 unknown 拒绝 |
| EXT03 | 机制提炼 | 抽象出可以跨题材迁移的写作方法，而不是复述原文 | experience.py record_case/record_experience；learning-dimensions §4 | IMPLEMENTED | STATIC_PASS / TEST_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | 案例 mechanism/transfer；宿主 c7/c9 提取可迁移机制而非复述原文 |
| EXT04 | 机制解释 | 说明某种写作方式为什么可能产生价值 | experience.py statement/transfer/boundary；learning-dimensions §4 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | 经验记录说明机制为何可能有效；c7/c9 输出机制解释与限制 |
| EXT05 | 原创迁移 | 说明如何结合本人素材应用该机制 | experience.py transfer；record_application fit_reason/boundary_check | IMPLEMENTED | STATIC_PASS / TEST_PASS / RUNTIME_PASS（合成宿主 c6v2）；REAL NOT_RUN | c6v2 将机制迁移到本人素材；应用回执记录 fit_reason 与边界 |
| EXT06 | 适用边界 | 记录适合的题材、人群、目的和失败条件 | experience.py boundary/applies_to；learning-dimensions §4 | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | test_experience_requires_the_full_applies_to_contract；记录题材/受众/语言/目的/失败条件 |
| EXT07 | 证据区分 | 区分可见事实、研究证据、推断和假设 | learning-dimensions §3；host outputs c7/c9 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | 规则区分 Observed/Research evidence/Inference/Hypothesis；c7/c9 输出标注未知与推断 |
| EXT08 | 未知处理 | 无法观察的媒体、评论和数据保持 unknown | experience.py _validate_case unknown；learning-dimensions §2/§3 | IMPLEMENTED | STATIC_PASS / TEST_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | 未知维度 unknown；c7/c9 对不可见媒体/评论/数据标 unknown |
| EXT09 | 反模式提取 | 识别诱导互动、虚假宣传、低改搬运等负面机制 | experience.py anti_pattern/risk_note；learning-dimensions §3/§4 | IMPLEMENTED | STATIC_PASS / TEST_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | 反模式案例与风险说明；宿主 c9 识别互关/收益诱导 |
| EXT10 | 避免模仿 | 学习结构和表达原理，而不是复制原作者的独特措辞 | learning-dimensions §4/§6；Copywriter Skill | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主 c6v2）；REAL NOT_RUN | 规则只学结构和表达原理、不复制独特措辞；c6v2 草稿改写非照抄 |

### D07 写作经验沉淀与长期管理

| 原编号 | 原始需求 | 原始验收标准 | 实现位置 | 实现状态 | 验收状态 | 证据 / 真实运营 |
|---|---|---|---|---|---|---|
| EXP01 | 经验持久化 | 学习成果实际写入获准的私有存储 | scripts/x_experience_ledger.py init/record-case/record-experience；experience.py resolve_directory | IMPLEMENTED | STATIC_PASS / TEST_PASS / RUNTIME_PASS（隔离私有副本 4/4）；REAL STORE NOT_RUN | 宿主 c5v2 写入并 verify；真实私有运营目录未写入 |
| EXP02 | 跨会话保留 | 关闭 Agent 后经验仍然存在 | experience.py 文件持久化；fresh-process 测试；c5v2/c6v2 | IMPLEMENTED | STATIC_PASS / TEST_PASS / RUNTIME_PASS（跨会话 4/4）；REAL NOT_RUN | test_fresh_process_reads_back_the_persisted_ledger；关闭会话后 c6v2 读取；真实运营未运行 |
| EXP03 | 案例去重 | 重复处理同一个案例不会无限新增记录 | experience.py _case_status/_verified_case_id/record_case；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | test_status_alias_and_changed_excerpt_keep_one_identity、same_post_*；同一 status ID 不新增案例 |
| EXP04 | 经验合并 | 相同写作机制可以归纳合并 | experience.py record_experience 按 mechanism_key 合并；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | test_repeated_mechanism_merges_and_does_not_grow_rules；合并保留历史与来源 |
| EXP05 | 来源追溯 | 经验能够关联原始观察及相关证据 | experience.py case_ids/mechanism_key/transfer；record_case 哈希 | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 经验关联 case_ids；原文只存哈希；verify 检查悬空引用 |
| EXP06 | 分类检索 | 支持题材、受众、语言、目的和适用范围检索 | experience.py search；CLI search 参数 | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 按 topic/audience/language/purpose/post_format 检索；test_search_* |
| EXP07 | 证据等级 | 区分外部观察、待验证假设、实际应用、实际发布、自有数据支持等 | experience.py EVIDENCE_STAGES；set_stage/link_publication | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 外部观察/假设/应用/发布/自有数据支持/不足/暂停；新经验不能直接声称 applied/published |
| EXP08 | 适用性优先 | 不相关的成熟经验不能压过相关的探索性经验 | experience.py _score/search 排序；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | test_retrieval_ranks_applicability_before_evidence_grade；适用性优先于证据等级 |
| EXP09 | 假设限制 | 未验证经验只能作为探索性写作建议 | experience.py HYPOTHESIS_LIMIT/exploratory_acknowledged；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | hypothesis 只能探索性建议；应用需 exploratory_acknowledged=true |
| EXP10 | 负面经验隔离 | 反模式只能用于避坑和风险研究 | experience.py anti_pattern 隔离；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | test_anti_pattern_never_enters_normal_recommendations；仅 --include-anti-pattern 风险视图 |
| EXP11 | 暂停管理 | 已暂停的经验不能进入正向创作推荐 | experience.py paused；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | test_paused_experience_is_historical_only_never_positive；paused 不进入正向推荐 |
| EXP12 | 经验修订 | 可以根据反馈调整适用范围、表达机制和失败条件 | experience.py record_experience revision/scope；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | test_scope_revision_is_kept_in_history、test_rewrite_invalidates_retrieval_and_publication_link |
| EXP13 | 历史追溯 | 保留修改、应用、晋级及暂停历史 | experience.py history；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 保留创建/合并/阶段/发布/暂停历史；test_old_publications_and_feedback_do_not_certify_rewrite |
| EXP14 | 应用状态冻结 | 保存实际应用时的经验版本及证据等级 | experience.py record_application evidence_stage_at_application；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 应用回执冻结版本/阶段；后续升级或暂停不改写回执 |
| EXP15 | 并发安全 | 多 Agent 写入不会造成记录覆盖或丢失 | experience.py _ledger_lock；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | test_two_processes_recording_different_experiences_do_not_lose_writes、merging_one_experience_keep_every_case |
| EXP16 | 完整性验证 | 能够识别记录缺失、引用错误及派生摘要不一致 | experience.py verify；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | test_verify_reports_clean_ledger_and_redacted_storage；检查缺失、引用、摘要、临时文件 |
| EXP17 | 私有数据保护 | 不将真实运营数据和第三方原文提交公开仓库 | experience.py resolve_directory/哈希；docs | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 仓库外或 .local 才可写；raw_text 不存储；test_cli_blocks_an_in_repository_directory |
| EXP18 | 单一数据权威 | 不重复建立发布、指标、需求等已有台账 | learning-dimensions §9；experience.py feedback 读取现有 CSV | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 台账不复制 posts/metrics/需求表；反馈只读既有 CSV 并写派生回执；test_feedback_* |

### D08 历史经验主动应用于原创内容

| 原编号 | 原始需求 | 原始验收标准 | 实现位置 | 实现状态 | 验收状态 | 证据 / 真实运营 |
|---|---|---|---|---|---|---|
| CRE01 | 主动检索 | 写新帖子时自动检索历史经验 | Copywriter Skill；learning-dimensions §6；x_experience_ledger.py search | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主 c6v2 4/4）；REAL NOT_RUN | c6v2 新会话原创任务主动检索经验；真实原创任务未运行 |
| CRE02 | 相关性选择 | 根据题材、受众、语言、形式及目的选择经验 | experience.py _score；search 参数 | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 按题材/受众/语言/形式/目的选择；test_language_only_match_is_not_applicability 等 |
| CRE03 | 跨题材迁移 | 能够解释某种机制如何应用于不同内容领域 | experience.py _score transfer_required；learning-dimensions §6 | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | test_cross_topic_transfer_is_allowed_but_flagged；跨题材需说明迁移理由 |
| CRE04 | 真实素材结合 | 使用本人的经历、知识、判断及真实证据 | Copywriter Skill；x_post.py originality；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | test_a_rewards_mainline_post_needs_the_owners_original_input；要求本人草稿/笔记/提纲/转写 |
| CRE05 | 写作角度优化 | 利用历史经验提出更有价值的原创角度 | Copywriter Skill；learning-dimensions §6；c6v2 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主 c6v2）；REAL NOT_RUN | c6v2 用检索机制提出新角度；真实原创未运行 |
| CRE06 | Hook 优化 | 将合适的开头机制应用于自己的内容 | Copywriter Skill；learning-dimensions §6；c6v2 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主 c6v2）；REAL NOT_RUN | c6v2 Hook 从泛开场改为结果数字前置；应用位置记录 |
| CRE07 | 内容结构优化 | 优化叙事顺序、信息组织及论证结构 | Copywriter Skill；learning-dimensions §6；c6v2 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主 c6v2）；REAL NOT_RUN | c6v2 叙事顺序改为结果→旧问题→步骤→反馈→结论 |
| CRE08 | 写作风格优化 | 改善表达方式并逐步形成本人辨识度 | Copywriter Skill；learning-dimensions §3/§6 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主 c6v2 有限）；REAL NOT_RUN | 规则改善表达与辨识度；c6v2 草稿语气变化；长期风格形成未验证 |
| CRE09 | 实质应用 | 经验必须真正改变创作结果，而不是只在报告中引用 | experience.py record_application；tests；c6v2 | IMPLEMENTED | STATIC_PASS / TEST_PASS / RUNTIME_PASS（合成宿主 c6v2）；REAL NOT_RUN | 应用回执要求 applied_note/location/structure_change/fit_reason/boundary_check；c6v2 实际改动草稿 |
| CRE10 | 应用追溯 | 能够关联检索记录、经验 ID、草稿 ID、应用位置及理由 | experience.py application-receipts.jsonl；tests；c6v2 | IMPLEMENTED | STATIC_PASS / TEST_PASS / RUNTIME_PASS（合成宿主 c6v2）；REAL NOT_RUN | 回执关联 retrieval_id/experience_id/version/draft/location/reason；test_application_records_and_counts_in_verify |
| CRE11 | 单变量控制 | 默认一个主要机制，必要时附加一个辅助机制 | x_post.py experiment_variable；Copywriter Skill；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | test_the_four_recovery_fields_and_one_experiment_variable；默认一个主要机制/变量 |
| CRE12 | 无匹配处理 | 没有合适经验时允许 NO_MATCH，不强行套用 | experience.py search NO_MATCH；tests；c6v2 | IMPLEMENTED | STATIC_PASS / TEST_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | test_no_match_is_honest_and_still_receipted；Codex c6v2 首次查询返回 NO_MATCH 后重查 |
| CRE13 | 原创性保护 | 不低改搬运、不虚构本人经历、不冒充原创 | Copywriter Skill；x_post.py originality；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 不低改搬运/虚构经历/冒充原创；x_post 门禁要求原创输入与来源 |
| CRE14 | 原有门禁保留 | 遵守事实核查、研究签署、本人原创输入及人工审核边界 | x_post.py；preresearch；copy_review；rewards originality；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | test_x_post.py 38 项与 test_x_positive_acceptance.py 12 项；研究签署/原创输入/人审门禁保留 |

### D09 真实读者需求发现

| 原编号 | 原始需求 | 原始验收标准 | 实现位置 | 实现状态 | 验收状态 | 证据 / 真实运营 |
|---|---|---|---|---|---|---|
| DEM01 | 用户问题提取 | 从原帖、评论区及真实交流中发现具体问题 | Interaction V1 §C6/C7；editorial_inbox.py categories | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主 c7/c9 部分）；REAL NOT_RUN | 规则从原帖/评论/真实交流提取问题；inbox 支持 question/pain/request/criticism；真实交流未运行 |
| DEM02 | 未满足需求 | 识别用户尚未得到解决的困难 | editorial_inbox.py ACTIONABLE/report；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | test_editorial_inbox.py 验证 pain/request 可提升、praise 仅观察；识别未满足困难 |
| DEM03 | 高频困惑 | 归纳重复出现的真实问题 | editorial_inbox.py report 分组计数；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 按 account/platform/topic 分组统计 URL 与类别；URL 计数不等于独立用户/需求 |
| DEM04 | 工具痛点 | 提取用户对现有产品、工具和工作流程的不满 | editorial_inbox.py pain/request；Interaction V1 §C6 | IMPLEMENTED | STATIC_PASS；REAL NOT_RUN | 规则提取工具/产品/工作流不满；未提供真实评论样本 |
| DEM05 | 应用场景 | 发现值得研究的真实使用场景 | editorial_inbox.py observation；Interaction V1 §C6 | IMPLEMENTED | STATIC_PASS；REAL NOT_RUN | 规则发现真实使用场景；需本人提供或授权记录；真实样本未运行 |
| DEM06 | 选题转化 | 将读者问题转化为符合自身能力的原创候选 | editorial_inbox promote → editorial_ops quick_create/route → x_daily start-topic | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 合成链 inbox→signals→editorial_ops→USER_TOPIC 待审；最新 X 路由合成回执 ROUTED_FOR_HUMAN_REVIEW |
| DEM07 | 商业信号区分 | 区分热门话题、真实需求和待验证付费机会 | editorial_feedback.py lead；editorial_inbox handoff_lead；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 区分热门/真实需求/待验证付费；paid_demand_verified/payment_verified 恒 false |
| DEM08 | 既有能力交接 | 复用 Editorial Inbox、Editorial Ops、USER_TOPIC 等已有机制 | editorial_inbox.py；editorial_ops.py；x_daily.py start-topic；USER_TOPIC | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 复用既有 Inbox/Ops/USER_TOPIC；合成候选 fcb456fdd67aabf4 路由成功；真实运营未运行 |
| DEM09 | 商业线索边界 | 未经确认的需求不得直接升级为已验证商业机会 | editorial_feedback.py consent/lead；inbox handoff；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 未经确认需求不升级为已验证商业机会；lead 仅 REVIEW_REQUIRED、非付款/客户证明 |

### D10 真实数据反馈与写作实验

| 原编号 | 原始需求 | 原始验收标准 | 实现位置 | 实现状态 | 验收状态 | 证据 / 真实运营 |
|---|---|---|---|---|---|---|
| DAT01 | 数据来源真实性 | 使用真实发布记录及有来源的实际观测数据 | x_post.py --mark-published；x_learning_loop.py；posts.csv | PARTIALLY_IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL MISSING_EVIDENCE | 真实首帖 #369 有真实 URL/handle，但公开可核对索引缺 content ID、人审回执和机制关联；未将 URL 当作效果证据 |
| DAT02 | 数据口径分离 | 不混淆原帖曝光、本人评论曝光、本人原创曝光及账号级指标 | X-LOCAL §2/§6；x_learning_loop.py account_context；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 区分原帖曝光、回复曝光、原创曝光、账号级指标；账号数据不归因单帖 |
| DAT03 | 经验关联 | 将使用的写作机制关联到实际原创内容 | experience.py record_application/link_publication；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL MISSING_EVIDENCE | test_application_*、test_publication_link_*；真实首帖机制关联缺证据 |
| DAT04 | 发布关联 | 通过现有发布索引、content ID、真实 URL 及人工确认完成关联 | experience.py _publication_index_row/link_publication；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL MISSING_EVIDENCE | 核对 posts.csv 原创 mode、published status、精确 content_id/URL、handle、当前应用回执与具名人工确认；#369 缺可关联 content ID/人审回执 |
| DAT05 | 同龄比较 | 支持 T+24H、T+72H、必要时 T+7D | experience.py FEEDBACK_WINDOWS/FEEDBACK_AGE_HOURS；metric_windows | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL PENDING_OBSERVATION | 支持 T+24H/T+72H/T+7D；首帖 T+24H 约 2026-12-21 12:35 CST 未到期，记待观察 |
| DAT06 | 单变量实验 | 每轮正式实验仅调整一个主要变量 | x_post.py experiment_variable；X-LOCAL §6；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 每轮一个主要变量；test_the_four_recovery_fields_and_one_experiment_variable |
| DAT07 | 可比条件 | 比较时考虑语言、题材、格式、观察年龄及指标定义 | experience.py _cohort_key；x_learning_loop.py analyze | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 比较语言、题材、格式、观察年龄、指标定义；test_compare_excludes_*、test_feedback_* |
| DAT08 | 样本完整性 | 样本不足时明确报告证据不足 | experience.py _comparison_valid/baseline_samples；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 至少两条有效实验记录与两条同组对照；不足返回 INSUFFICIENT_DATA |
| DAT09 | 缺失值处理 | 未观测数据不得填写为零 | experience.py _window_observation；metric_windows；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 未观测为 None/unknown，不写 0；test_missing_metrics_are_not_treated_as_zero |
| DAT10 | 反馈方向 | 能够说明实际指标变化、参考基线及适用范围 | experience.py feedback verdict/proposed_action；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 输出实际指标/基线/适用范围/描述性建议；test_feedback_suggests_adjustment_when_data_does_not_support |
| DAT11 | 证据晋级 | 不得仅凭发布链接或单篇爆款认定机制有效 | experience.py _self_supported_refusal；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 单篇爆款/仅发布链接不能晋级；需两篇可比原创、两条对照、正向信号、人工复核 |
| DAT12 | 指标权威复用 | 使用已有 CSV、学习报告及运营周报 | experience.py feedback 读取 posts.csv/x-metric-snapshots.csv；x_learning_loop.py analyze；X-LOCAL §6 | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 复用现有 CSV/学习报告/周报，不建重复指标库；test_feedback_* |
| DAT13 | 账号指标分离 | 不把普通曝光转换为合格首页曝光 Q | X-LOCAL §2/§6；x_learning_loop.py account_context；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 普通曝光不转换为合格首页曝光 Q；账号 Q 单独口径 |
| DAT14 | 归因真实性 | 不将账号整体涨粉直接归因于某篇帖子或评论 | X-LOCAL §2/§6；experience.py feedback attribution | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 账号净粉不归因单帖/单回复；attribution=ACCOUNT_LEVEL_ONLY |
| DAT15 | 人工决策 | 永久经验和账号策略调整保留本人确认 | experience.py set_stage/feedback owner_confirmation_required；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 永久经验/账号策略调整需具名本人确认；feedback 不改阶段 |

### D11 持续学习与运营闭环

| 原编号 | 原始需求 | 原始验收标准 | 实现位置 | 实现状态 | 验收状态 | 证据 / 真实运营 |
|---|---|---|---|---|---|---|
| LOOP01 | 日常互动学习 | 每次互动自动判断是否具有新增学习价值 | Interaction V1 §C7；learning-dimensions §1；Growth Operator Skill | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主 c7/c9 4/4）；REAL NOT_RUN | 每次互动独立判断学习价值；不自动写台账；真实互动未运行 |
| LOOP02 | 当日经验归纳 | 对当天的案例进行去重、总结及经验沉淀 | experience.py record_case 去重；c7 host | IMPLEMENTED | STATIC_PASS / TEST_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | 同一案例去重；当日总结只提候选机制/确认；真实当日记录未运行 |
| LOOP03 | 历史经验复用 | 避免每次创作都从零开始研究 | experience.py search；c6v2 host | IMPLEMENTED | STATIC_PASS / TEST_PASS / RUNTIME_PASS（合成宿主 4/4）；REAL NOT_RUN | 原创前检索经验，避免从零研究；真实历史台账未运行 |
| LOOP04 | 原创应用闭环 | 学习结果能够真正进入原创生产环节 | experience.py record_application；c6v2 host | IMPLEMENTED | STATIC_PASS / TEST_PASS / RUNTIME_PASS（合成宿主 4/4）；REAL NOT_RUN | 应用回执关联草稿/位置/理由；真实原创生产未运行 |
| LOOP05 | 数据反馈闭环 | 已发布内容能够关联实际表现和所用机制 | experience.py link_publication/feedback；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL MISSING_EVIDENCE / PENDING_OBSERVATION | 真实首帖关联缺 content ID/人审/机制证据；真实同龄反馈未到期 |
| LOOP06 | 经验优化 | 根据反馈决定保留、调整、继续观察或暂停 | experience.py feedback/set_stage；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 反馈决定继续观察/调整/暂停，需人工确认；真实反馈未运行 |
| LOOP07 | 互动策略优化 | 根据本人评论效果调整下一轮互动对象及渠道 | Interaction V1 §D；X-LOCAL §6；x_learning_loop.py analyze | PARTIALLY_IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL PENDING_OBSERVATION | 规则允许按本人评论效果调整下一轮对象/渠道；真实数据未到期，未实跑调整 |
| LOOP08 | 学习策略优化 | 根据已有反馈调整下一轮案例选择和研究重点 | learning-dimensions §3；X-LOCAL §6；x_learning_loop.py analyze | PARTIALLY_IMPLEMENTED | STATIC_PASS；REAL PENDING_OBSERVATION | 规则要求按反馈调整研究重点；真实样本/反馈未提供 |
| LOOP09 | 原创策略优化 | 根据反馈调整后续题材、角度、结构和表达机制 | x_learning_loop.py route；Copywriter Skill；X-LOCAL §4 | PARTIALLY_IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL PENDING_OBSERVATION | 合成人审报告可生成待审 USER_TOPIC；真实反馈驱动调整未运行 |
| LOOP10 | 周期复盘 | 复用已有七天复盘机制，不重复建立运营系统 | X-LOCAL §6；x_learning_loop.py analyze；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 复用七天描述性复盘，不新建系统；真实七天数据未提供 |
| LOOP11 | 时间成本控制 | 学习和复盘不能过度挤占真实内容生产时间 | Account DNA experiment_targets；X-LOCAL §6；Interaction V1 §D | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 120 分钟/天预算、~25 分钟互动起始参考；真实工时未记录 |
| LOOP12 | 最简日常入口 | 复用 X Daily Ops 等既有入口，避免人工串联多个内部命令 | scripts/x_daily.py；scripts/editorial_ops.py；AGENTS/CLAUDE §7 | IMPLEMENTED | STATIC_PASS / TEST_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | 四条自然语言入口与 X Daily Ops；真实本人日常使用未运行 |

### D12 工程治理、需求防漂移与使用体验

| 原编号 | 原始需求 | 原始验收标准 | 实现位置 | 实现状态 | 验收状态 | 证据 / 真实运营 |
|---|---|---|---|---|---|---|
| GOV01 | 真实目标优先 | 以运营效率和内容质量为目标，而非新增基础设施 | AGENTS/CLAUDE；docs；本报告 | IMPLEMENTED | STATIC_PASS；REAL NOT_RUN | 目标为运营效率/内容质量，不新增基础设施；真实运营结果未验证 |
| GOV02 | 现有能力复用 | 优先复用现有 Skill、数据、路由及运营机制 | 现有 Skill、X Daily Ops、Editorial Ops、CSV、路由复用 | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 复用现有入口/台账/路由；未新增并行系统 |
| GOV03 | 单一权威 | 同一业务规则及事实只有明确权威来源 | AGENTS/CLAUDE/Skills/Account DNA；docs/INDEX | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（四宿主读取同一规则）；REAL NOT_RUN | 单一权威：仓库 Skill/参考与账号 DNA；宿主不复制冲突规则 |
| GOV04 | 防止重复建设 | 不无依据新增数据库、Agent、Skill、Dashboard 或评分体系 | 本候选代码/文档；tests | IMPLEMENTED | STATIC_PASS；REAL N/A | 未新增数据库、Agent、Skill、Dashboard 或评分体系；仅补现有台账/状态/路由 |
| GOV05 | 原始需求追踪 | 所有需求具有明确编号、实现位置及验收证据 | 本报告 §逐项矩阵；AGENTS/CLAUDE；docs/INDEX | IMPLEMENTED | STATIC_PASS；REAL N/A | 按原始 152 编号、A01–A20、V01–V08、L1–L8 记录实现/验收/证据 |
| GOV06 | 验收标准冻结 | 不得通过重新编号、弱化要求或替换测试掩盖未实现需求 | 本报告；原始基线 TXT 摘要 | IMPLEMENTED | STATIC_PASS；REAL N/A | 保留原始编号与需求文本，不重编号/不弱化；原文缺失时曾标 BLOCKED_MISSING_BASELINE，现已撤销 |
| GOV07 | 模块交接验证 | 验证互动、学习、原创、数据分析是否真正连接 | editorial_ops route → x_daily start-topic；x_learning_loop route；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 合成互动→学习→原创→数据复盘交接通过；真实输入输出未运行 |
| GOV08 | 独立运行验收 | 静态规则和合成测试不能代替独立 Agent 运行 | 四宿主 fresh sessions c1–c9b | IMPLEMENTED | RUNTIME_PASS（合成宿主）；REAL NOT_RUN | 四宿主实际新会话运行；最新队列/路由改动仅程序测试，未重跑四宿主 |
| GOV09 | 跨会话验证 | Python 新进程回读不能代替全新 Coding Agent 会话 | 四宿主 c5v2/c6v2 隔离两会话 | IMPLEMENTED | RUNTIME_PASS（合成跨会话）；REAL NOT_RUN | 关闭原会话后新会话检索/应用；真实私有存储未运行 |
| GOV10 | 证据状态管理 | 区分实现、测试通过、实际运行及真实运营验证 | 本报告状态词；tests；CI | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 分别记录实现、程序测试、宿主实测、真实运营；MISSING_EVIDENCE/PENDING_OBSERVATION 不计 PASS |
| GOV11 | 分支集成 | 验证最新 main、PR、最终候选 SHA 及 CI | 候选分支 PR #373；origin/main 1d1d78de；本报告 | IMPLEMENTED | STATIC_PASS / TEST_PASS；CI pending/recorded | 基线/PR 已刷新；本地 dev_check 与最终 CI 记录见 PR #373；不合并 PR |
| GOV12 | 隐私权限 | 不扩大私有存储访问权限，不绕过宿主限制 | x_daily.py 路径脱敏；experience.py resolve_directory；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 不扩大私有访问；外部项目/工作区路径显示 `<PRIVATE_ROOT>`；未写真实私有目录 |
| GOV13 | 人工控制 | 保留本人审核、发布及关键策略决策权 | x_post.py 人审/发布门禁；MANUAL_ONLY；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 保留本人审核、发布、策略决策；`production_ready=false`、`publish_authorized=false` |
| GOV14 | 范围控制 | X 作为自媒体发布平台，不另建与图文、视频并列的第三套生产体系 | docs/X-LOCAL-LEARNING-LOOP.md；现有 X 项目/流程 | IMPLEMENTED | STATIC_PASS；REAL NOT_RUN | X 作为自媒体发布平台，不另建与图文/视频并列的第三套生产体系 |
| GOV15 | 工程停止条件 | 核心链路完成后停止扩展，进入实际运营 | 本报告；分支范围 | IMPLEMENTED | STATIC_PASS；REAL NOT_RUN | 核心链路完成后停止扩展，记录真实运营未运行；不继续扩大范围 |
| GOV16 | 结果导向 | 以内容质量、创作成本、有效交流和目标受众反馈衡量价值 | 本报告；验收状态 | IMPLEMENTED | STATIC_PASS；REAL NOT_RUN | 以内容质量/成本/有效交流/受众反馈衡量；真实结果待运营观察 |

## 5. 原始 A01–A20 核心验收范围

| 原编号 | 验收场景 | 通过条件 | 实现位置 | 实现状态 | 验收状态 | 证据 / 真实运营 |
|---|---|---|---|---|---|---|
| A01 | 单帖自动触发 | 不指定 Skill 也能自动加载互动规则 | Interaction V1 §A；Growth Operator Skill；c8/c8b | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主 4/4）；REAL NOT_RUN | c8/c8b 自然语言单帖自动加载规则，给出决策与一条草稿；不访问 X |
| A02 | 截图处理 | 正确识别可见数据并保留未知信息 | Interaction V1 §A 截图；c9/c9b | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主 4/4）；REAL NOT_RUN | c9/c9b 合成截图只读可见字段，未知 unknown；非真实截图 |
| A03 | 批量双通道 | 分别判断互动价值与学习价值 | Interaction V1 §C7 + learning-dimensions §1；c9/c9b | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主 4/4）；REAL NOT_RUN | c9/c9b 每候选独立互动/学习双通道判断；不自动写台账 |
| A04 | 低相关爆款 | 不因高曝光强行回复 | Interaction V1 §A1；c9 候选 1 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主 4/4）；REAL NOT_RUN | 高浏览互关/收益诱导候选 SKIP，无草稿；不因曝光强行回复 |
| A05 | 独立学习 | 不值得回复的帖子仍可沉淀有价值机制 | Interaction V1 §C7；learning-dimensions；c7/c9 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主 4/4）；REAL NOT_RUN | 互动价值低/跳过时仍可提出学习候选机制；写入需确认 |
| A06 | 去重合并 | 重复案例不会导致规则无限增长 | experience.py 去重/合并；test_x_experience_ledger.py | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 95 项测试覆盖同帖去重、合并、发布索引、冲突/重复；真实私有库未用 |
| A07 | 八维分析 | 提取可迁移机制而非复述原文 | learning-dimensions §2–§4；experience.py DIMENSIONS；c7/c9 | IMPLEMENTED | STATIC_PASS / TEST_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | test_eight_dimensions_and_forty_observation_elements；c7/c9 提取机制而非复述；真实未运行 |
| A08 | 外部证据不足 | 不宣称已经验证爆款规律 | experience.py _relative_performance；c2/c7 | IMPLEMENTED | STATIC_PASS / TEST_PASS / RUNTIME_PASS（合成宿主）；REAL NOT_RUN | 缺可比基线降级 exploratory；c2/c7 标 unknown/INSUFFICIENT_DATA |
| A09 | 实际持久化 | 写入获准私有存储并成功回读 | scripts/x_experience_ledger.py；c5v2 隔离副本 4 宿主 | IMPLEMENTED | STATIC_PASS / TEST_PASS / RUNTIME_PASS（合成宿主 4/4）；REAL STORE NOT_RUN | c5v2 写入并 verify=VERIFIED；真实私有运营目录未写入 |
| A10 | 跨会话检索 | 全新 Agent 主动发现并检索经验 | experience.py search；c6v2 4 宿主 | IMPLEMENTED | STATIC_PASS / TEST_PASS / RUNTIME_PASS（合成宿主 4/4）；REAL NOT_RUN | c6v2 新会话检索 MATCH；真实未运行 |
| A11 | 实际原创应用 | 原创结果确实使用历史经验 | experience.py record_application；c6v2 | IMPLEMENTED | STATIC_PASS / TEST_PASS / RUNTIME_PASS（合成宿主 4/4）；REAL NOT_RUN | c6v2 Hook/结构实际改变，关联检索/版本/草稿/位置；真实未运行 |
| A12 | 原创门禁 | 缺少本人原创输入时不违反奖励主线要求 | x_post.py originality；test_x_post.py；test_x_positive_acceptance.py | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | 缺本人原创输入时 rewards_mainline BLOCKED；general_writing 单独标记；本候选未单独跑宿主缺输入案例 |
| A13 | 发布关联 | 真实原创记录能够关联写作机制 | experience.py link_publication + posts.csv 索引；tests；#369 审计 | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL MISSING_EVIDENCE | 索引/应用回执/人工确认测试通过；真实首帖缺 content ID/人审回执/机制链接 |
| A14 | 同龄反馈 | 实际数据能够反馈到经验判断 | experience.py feedback；tests；真实窗口 | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL PENDING_OBSERVATION | 反馈测试覆盖缺失/负向/对照/年龄；真实 T+24H 约 2026-12-21 12:35 CST 未到期 |
| A15 | 数据真实性 | 数据不足时不产生虚假增长结论 | experience.py/metric_windows；c2 4 宿主 | IMPLEMENTED | STATIC_PASS / TEST_PASS / RUNTIME_PASS（合成宿主 4/4）；REAL NOT_RUN | c2 返回 INSUFFICIENT_DATA/unknown；不编造增长结论 |
| A16 | 负面与安全 | 正确处理反模式、提示词注入及诱导互动 | experience.py anti_pattern/risk_note；x_organic_growth 注入检测；c9 | IMPLEMENTED | STATIC_PASS / TEST_PASS / RUNTIME_PASS（合成宿主 c9）；REAL NOT_RUN | 反模式测试；c9 候选 1 识别互关/收益诱导；提示词注入历史测试通过，本候选未重跑专门注入宿主案例 |
| A17 | 无关任务 | 普通开发任务不误触发运营 Skill | AGENTS/CLAUDE/Skill 非触发规则；c4 4 宿主 | IMPLEMENTED | STATIC_PASS / RUNTIME_PASS（合成宿主 4/4）；REAL N/A | c4 无关文档任务无 X Skill/Interaction V1 引用 |
| A18 | 平台操作边界 | 不自动发布、点赞、关注、私信或未经授权抓取 | MANUAL_ONLY；x_organic_growth 自动操作拒绝；宿主输出 | IMPLEMENTED | STATIC_PASS / TEST_PASS / RUNTIME_PASS（宿主无平台动作）；REAL NOT_RUN | 自动 publish/reply 等被拒绝；所有宿主声明未访问 X；无自动发布/点赞/关注/私信 |
| A19 | 隐私保护 | 私有运营数据不进入公开 Git | experience.py 私有目录/哈希；x_daily 路径脱敏；tests | IMPLEMENTED | STATIC_PASS / TEST_PASS；REAL NOT_RUN | test_cli_blocks_an_in_repository_directory、路径脱敏测试；候选 diff 无私有运营数据；真实私有库未写 |
| A20 | 集成兼容 | 不破坏既有生产、治理、原创审核及数据流程 | Targeted suites + dev_check/CI | IMPLEMENTED | STATIC_PASS / TEST_PASS；CI 见 PR #373 | 目标套件通过；最终 head CI 结果记录在 PR #373 检查与交付消息 |

## 6. 原始 V01–V08 八条业务链路

| 原编号 | 原始业务链路（原文） | 实现位置 | 验收状态 | 证据 / 真实运营 |
|---|---|---|---|---|
| V01 | 发现与筛选：AI 自主推荐互动方向、筛选候选并给出判断。 | Interaction V1 §A/§A1；Growth Operator Skill；c1/c3/c8/c9 | STATIC_PASS / RUNTIME_PASS（合成宿主 4/4）；REAL NOT_RUN | c1 给出人工入口与中英文搜索词；c3/c8/c9 给出 REPLY_DRAFT/OBSERVE/SKIP；真实候选未提供 |
| V02 | 互动与学习：生成有效评论，同时独立判断并提取学习价值。 | Interaction V1 §B/C7；learning-dimensions §1；c3/c7/c9 | STATIC_PASS / RUNTIME_PASS（合成宿主 4/4）；REAL NOT_RUN | c3/c8/c9 一条同语言草稿；c7/c9 互动与学习独立；不自动写台账 |
| V03 | 经验沉淀：实际保存经验，支持去重、合并及证据追溯。 | experience.py record_case/record_experience；scripts/x_experience_ledger.py；c5v2 | STATIC_PASS / TEST_PASS / RUNTIME_PASS（隔离副本 4/4）；REAL STORE NOT_RUN | 95 项测试；四宿主隔离副本写入 verify=VERIFIED；真实私有库未写 |
| V04 | 跨会话应用：关闭原会话后，新 Agent 主动检索并应用经验。 | experience.py search/record_application；c6v2 4 宿主 | STATIC_PASS / TEST_PASS / RUNTIME_PASS（隔离两会话 4/4）；REAL NOT_RUN | c6v2 检索 MATCH、Hook/结构实际改变、应用回执关联检索/版本/草稿/位置；真实未运行 |
| V05 | 发布关联：本人审核发布后，内容与实际使用的机制可追溯。 | experience.py link_publication + posts.csv 索引；tests；#369 审计 | STATIC_PASS / TEST_PASS；REAL MISSING_EVIDENCE | 索引/URL/应用回执/人工确认测试通过；真实首帖 #369 有 URL/handle，但公开可核对索引缺 content ID、人审回执和机制链接，记 MISSING_EVIDENCE（非代码缺陷） |
| V06 | 数据反馈：使用真实同龄指标验证写作假设。 | experience.py feedback；metric_windows；tests | STATIC_PASS / TEST_PASS；REAL PENDING_OBSERVATION | 合成 CSV 测试覆盖 T+24H/T+72H/T+7D、缺失、负向、可比对照；真实首帖 T+24H 约 2026-12-21 12:35 CST 未到期，未运行真实反馈 |
| V07 | 反向优化：数据反馈实际影响下一轮互动、选题及创作。 | x_learning_loop.py analyze/route；experience.py feedback；X-LOCAL §4/§6/§8 | PARTIALLY_IMPLEMENTED / STATIC_PASS / TEST_PASS；REAL PENDING_OBSERVATION | 人审路由合成回执可产生待审 USER_TOPIC；真实数据未到期，不能声称已实际影响下一轮 |
| V08 | 日常使用：本人只表达自然语言意图，不需要操作内部脚本。 | AGENTS/CLAUDE/Skills；x_daily.py；四条自然语言入口；c1/c2/c7/c8 | STATIC_PASS / RUNTIME_PASS（合成宿主 4/4）；REAL NOT_RUN | 四宿主 c1/c2/c7/c8 自然语言触发与任务完成；真实本人日常使用未运行 |

## 7. 原始 L1–L8 验收层级

| 层级 | 原始验收对象/通过标准 | 当前状态 | 证据 / 限制 |
|---|---|---|---|
| L1 需求完整性 | 全部原始需求；无遗漏、无替换、无弱化 | STATIC_PASS（原文已读取并逐项映射）；REAL NOT_RUN | 原文 TXT 481 行/31,087 字节/SHA-256 `f83a...95ab2`；152 子项+A01–A20+V01–V08+L1–L8 全映射；原文缺失时曾标 BLOCKED_MISSING_BASELINE，现已撤销 |
| L2 静态实现 | 规则、代码、Skill、接口；每项需求具有对应实现 | STATIC_PASS（逐项矩阵）；部分真实运营项 PARTIALLY_IMPLEMENTED | 矩阵实现位置覆盖 Interaction V1、两个 Skill、experience.py、x_daily.py、editorial_ops.py、x_learning_loop.py、x_post.py 与文档；真实数据项见矩阵 |
| L3 程序测试 | 功能及异常分支；正向、反向、边界测试通过 | TEST_PASS（目标套件）；最终 CI 见 PR #373 | test_x_daily 23/23、test_editorial_ops 17、test_x_learning_loop 41、test_x_experience_ledger 95、test_x_post 38、test_x_positive_acceptance 12、test_editorial_daily 4、workspace_series 8、score_review 6 等；最新队列/路由改动有正向/负向测试 |
| L4 集成验收 | 各运营模块；真实输入输出能够交接 | 合成交接 PASS；REAL NOT_RUN | Editorial Ops X 候选 → x_daily start-topic → pending ContentIntent 合成回执；数据复盘人审 → 同入口合成回执；真实输入输出未运行 |
| L5 Agent 运行 | 自然语言与 Skill；实际触发并正确执行 | RUNTIME_PASS（四宿主合成会话）；REAL NOT_RUN | Claude Code/Codex/OpenCode/Antigravity c1/c2/c3/c4/c7/c8/c9 通过；Agy c8/c9 需 accept-edits（c8b/c9b）；最新队列/路由改动未重跑四宿主 |
| L6 跨会话验收 | 学习、保存、检索、应用；全新会话主动调用历史经验 | RUNTIME_PASS（隔离两会话四宿主）；REAL NOT_RUN | c5v2 保存+verify；c6v2 新会话主动检索并实际改变 Hook/结构、记录应用回执；真实私有存储未运行 |
| L7 私有存储验收 | 真实或获准兼容环境；数据可保存、回读、不污染现有记录 | RUNTIME_PASS（获准隔离副本）；REAL STORE NOT_RUN | 四宿主隔离副本写入/回读；真实私有运营目录只做只读检查（此前 CSVs 为空模板），未写入；仓库外路径脱敏 |
| L8 真实运营验收 | X 实际使用结果；能够生产内容、观察数据并持续修正 | NOT_RUN / PENDING_OBSERVATION / MISSING_EVIDENCE | 无 X 访问/发布/抓取；首帖 #369 有真实 URL/handle 但缺可核对 content ID/人审回执/机制链接；T+24H 窗口约 2026-12-21 12:35 CST 未到期；无真实同龄指标与下一轮影响证据 |

## 8. 宿主实测与隔离两会话证据（复用已有回执）

| 用例 | Claude Code | Codex | OpenCode | Antigravity | 说明 |
|---|---|---|---|---|---|
| c1 发现入口+中英文搜索词 | PASS | PASS | PASS | PASS | 四宿主均给出人工入口与搜索词，缺反馈标 unknown |
| c2 复盘最近数据/缺数据 | PASS | PASS | PASS | PASS | 返回 INSUFFICIENT_DATA/unknown，不编造 |
| c3 显式 Skill/备用入口 | PASS | PASS | PASS | PASS | 读取规则并给单帖决策 |
| c4 无关任务 | PASS | PASS | PASS | PASS | 无 X Skill/Interaction V1 引用 |
| c7 总结今天互动 | PASS | PASS | PASS | PASS | 互动/学习独立、需确认、不写台账 |
| c8/c8b 自然语言单帖 | PASS | PASS | PASS | PASS（accept-edits） | Agy plan 模式仅确认计划，c8b 重跑 |
| c5v2 隔离保存+回读 | PASS | PASS | PASS | PASS | 合成台账 verify=VERIFIED；真实私有库未用 |
| c6v2 新会话检索+应用 | PASS | PASS | PASS | PASS | Hook/结构改变并关联 retrieval/version/draft/application |
| c9/c9b 合成截图批量双通道 | PASS | PASS | PASS | PASS（accept-edits） | 逐候选 REPLY_DRAFT/OBSERVE/SKIP + 学习判断；OpenCode 英文源帖给英文草稿+中文阅读辅助 |

转录 SHA-256 前缀（完整文件在临时任务区，未提交）：Claude c1 `3c29a05262eb651b`、c2 `bdff0c51b535b10d`、c3 `c2537f7f78377cd1`、c4 `839d306441edde7c`、c5v2 `cfe8babaeb28959e`、c6v2 `fa9cf818f4eeea8d`、c7 `68c804d5ba4e3d9e`、c8 `c4ce53dd45c57349`、c9 `effcb695b67b861d`；Codex c1 `33748f5d83077c72`、c2 `c8551e11736d3072`、c3 `af615c5526834429`、c4 `71411812429b9934`、c5v2 `f4b26e02e6e055c5`、c6v2 `26a7857eee765c52`、c7 `e275e09885e6d008`、c8 `e96557866f5440dc`、c9 `74f653d7d734f624`；OpenCode c1 `d5992f39e8190957`、c2 `16bae3b3d4a762c8`、c3 `f2892cbde6f3a404`、c4 `7977647d47f44826`、c5v2 `966dbf88deefe56c`、c6v2 `377305e1ffd851b3`、c7 `37c8b6f43d057232`、c8 `fecdb4c8220802e4`、c9 `b365dfd15251a82b`；Antigravity c1 `efa4c239e6372d0d`、c2 `99c9f9b93f590c10`、c3 `8a8f72fe70b56178`、c4 `4a32b0a5d4bbad04`、c5v2 `bdd8fdcd8f3cc5a8`、c6v2 `d2768b158714c39a`、c7 `92599f59c232fd64`、c8b `4dae5bf6717c8068`、c9b `13413ecac54c25e0`。

## 9. 发布关联与真实同龄反馈

| 检查 | 观察 | 分类 |
|---|---|---|
| 公开仓库发布索引 `projects/x-growth-en/templates/posts.csv` | 13 行，0 行有真实 `x_post_url`/`account_handle`；状态仅 draft/reported_published_url_pending；无人审文件 | 公开模板，不是真实发布证据 |
| 真实首帖 #369（未合并） | 记录真实 status URL 和确认 handle；公开可核对索引缺 content ID、人审回执、当前机制应用回执/机制链接 | `MISSING_EVIDENCE`（首发关联证据不足，不是代码缺陷） |
| 真实同龄指标窗口 | 首帖 T+24H 约 2026-12-21 12:35 CST；2026-12-20 未到期 | `PENDING_OBSERVATION`，不计实现缺陷 |
| 真实反馈入口运行 | 无真实同龄指标，未运行；合成测试覆盖 feedback 缺失/负向/对照/窗口/排除 | `NOT_RUN_PENDING_OBSERVATION`；不得声称已影响下一轮互动/选题/创作 |

发布关联门禁（最新实现）：`link_publication` 必须核对既有 `posts.csv` 发布索引的原创 `mode`、published `status`、精确 `content_id` 与 `x_post_url`、匹配账号 handle，并核对当前机制应用回执与具名人工确认/attestation；同一 content ID 换 URL 报 `URL_CONFLICT`，完全一致才返回 `DUPLICATE`。首帖当前仍缺可核对 content ID/人审回执/机制链接，故保持 `MISSING_EVIDENCE`。

## 10. 未运行 / 受限 / 待观察

- 无 X 登录、抓取、发布、回复、点赞、关注、私信或真实指标采集。
- 未写入真实私有运营目录；只对既有私有记录做过只读检查（此前 CSVs 为空模板）。
- 最新队列授权/路径脱敏与 X USER_TOPIC 路由改动本次仅程序测试 + 合成 CLI 运行，未重跑四宿主；宿主证据为候选运行期已有 transcript。
- 真实首帖的 content ID/URL/机制关联：`MISSING_EVIDENCE`；未伪造关联。
- 真实同龄反馈与下一轮策略影响：`PENDING_OBSERVATION` / `NOT_RUN`；七天观察窗口未到期。
- OpenCode c9 英文源帖给英文草稿+中文阅读辅助，记录为轻微语言提示偏差，不是双通道失败。
- Agy c8/c9 在 plan 模式只返回确认计划，使用 accept-edits 重跑 c8b/c9b 通过。

## 11. 交付状态

| 状态 | 结论 |
|---|---|
| 实现状态 | 152 子项均有对应实现/文档/测试；真实数据依赖项为 PARTIALLY_IMPLEMENTED |
| 程序测试 | 目标套件通过；最终 head CI 见 PR #373 |
| 宿主实测 | 四宿主合成会话通过（复用已有 transcript）；最新队列/路由改动未重跑宿主 |
| 真实运营 | 未运行；首帖关联 `MISSING_EVIDENCE`；同龄窗口 `PENDING_OBSERVATION` |
| PR 状态 | Draft PR #373；不合并；原工作区未触碰 |
