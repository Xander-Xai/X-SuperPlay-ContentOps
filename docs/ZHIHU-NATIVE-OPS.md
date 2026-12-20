# 知乎原生运营 V1.0

> Last verified: 2026-12-19 — local candidate layered on Draft #285; follow-up adds substance-based question screening, draft review (answer/article), context-aware comment advice, source snapshot pin/recheck and eligibility distinction. No real account, remote draft, metrics or publish evidence.

## 边界与账号

知乎与 X 同属 GRAPHIC_TEXT；视频依旧 VIDEO，小红书不新增图文。知乎用独立本地提案 [Account DNA](../config/accounts/zhihu/x-superplay-zhihu-pilot.json)；它放在平台专属子目录，不进入顶层视频/X 扫描；不是已绑定的账号或本人授信，不改变 X。Strategy 仍用已有 `explorer` 处理范式，知乎 profile 通过 ContentIntent 单独绑定，不改 Strategy 合同。优先 AI 提效、技术科普、可复核的商业实践和学习；有真实增量和专业信任优先于粉丝数。30 天、30 分钟是待本人确认的实验建议；挤占求职时暂停，两轮选题仍无有效反馈则重新选题，人工流程够用就停扩自动化。

## 选型实证，不代表权限

| 能力 | 证据和取舍 |
|---|---|
| 官方只读 | [知乎数据开放平台](https://developer.zhihu.com/) 文档分热榜、站内搜索、推荐、已有回答、本人创作评论及数据。[官方网关 MCP](https://developer.zhihu.com/docs?key=unified_mcp) 不等于目录所有接口。实际账户权限未知；[额度](https://developer.zhihu.com/docs?key=quota)/[价格](https://developer.zhihu.com/docs?key=billing_price) 必须调用前单独查看。本候选不调用官方接口、不靠免费宣传承诺；优先接受本人合法人工/官方导出，不读取登录态。 |
| 官方同步 | [ZhihuSync 420a19d](https://github.com/zhihu/ZhihuSync/tree/420a19d305e67960ad1c4eaca651e5aca406f370) 的校验脚本是 `zhihu-validate/scripts/finalize_validate_json.py`（SHA-256 `6ad6940cd5b44579fcaa508f6256b04c9afcff192fc8bb945f779b0dd785630a`）。2026-12-19 在隔离临时目录复现：`article`/`question`/`pin` 符合 schema 时退出 0；`answer` 退出 3（`type must be one of: article, question, pin`）；非法 JSON 退出 2；失败时旧 `latest.json` 字节不变。其校验只证明本地结构，不是知乎远程草稿或发布成功。其上游文档记录官方发布调用 `POST https://openapi.zhihu.com/openapi/publish`（App Key/Secret + HMAC 签名），本仓库未接入、未调用。根目录未发现独立 LICENSE，不内嵌代码。 |
| 第三方 | [Wechatsync](https://github.com/wechatsync/Wechatsync) GPL-3.0，第三方浏览器会话、账号状态和编辑器接口可变，不作为知乎默认/本次通道；不逆向或接未经公开许可的写入。[zhihu-search](https://github.com/klarkxy/zhihu-search) SATA v2.0，备用研究和额度拦截参考，不引入重复客户端与发布入口。两项目虽有近期提交，未有当前账号权限或稳定性证明。 |
| 规范 | [知乎创作者手册](https://www.zhihu.com/knowledge-plan/manual)、[科技创作者指南](https://event.zhihu.com/tech-creator-guide/) 与[致知计划](https://www.zhihu.com/parker/campaign/1787133401637089281?t=1731297901462) 区分创作、AI 辅助声明及收益资格。以当前编辑器和账号能力为准，未知不算合格。项目的 350 字 / 9 行只作本地 `pin` 负担规则，不是官方硬限制；图文 YAML 第三方值也不升级为官方限制。 |

- 外部网页变化提醒（未采用）：[changedetection.io](https://github.com/dgtlmoon/changedetection.io) 为 Apache-2.0、仍在维护的网页变化监测项目（2026-12-19 仓库元数据只读核对），但未接入；变化提醒不等于事实核验，且会引入新的抓取边界、服务与凭据。当前 Z035 只用本地冻结来源快照 `claims pin/recheck` 检测本地材料变化；确有多页反复监控需求时再单独评估。

## 合法来源发现与手工导入

- 先查看现有热点机制为知乎 profile 生成的计划（不联网）：
  `python scripts/zhihu_ops.py hotspots --plan-only`
  当前 allowlist 为 `zhihu-hot` 与 `trendradar-sqlite`，两者都是**列表来源**（`LIST_ONLY`），不是官方搜索接口；计划会明确写出本地过滤而非站内搜索。TrendRadar 是本地固定运行时（`.runtime/trendradar/v6.11.0/`，只读 SQLite）；读取时按 `platform_id="zhihu"` 先行过滤，再应用数量限制；不会把其他平台的榜单行算成知乎来源。
- 显式只读采集（`zhihu-hot` 为公开联网只读，TrendRadar 为本地只读）：`python scripts/zhihu_ops.py hotspots --collect --limit 10 [--trendradar-db <DB 或目录>]`。不登录、不带凭证、无外部写入、不修改 TrendRadar 数据库；失败如实返回 `SOURCE_UNAVAILABLE`/`SOURCE_TIMEOUT`/`SOURCE_UNAVAILABLE_STATE`，不伪造结果。TrendRadar 数据库的 `created_at` 按 UTC+8 读取为采集时间；最新数据超过 24 小时即标 `stale=true` 并以 `STALE_SOURCE` 拒绝进入候选池，**历史数据不当当前热榜**；非知乎平台行在适配器内过滤；知乎文章/答案等非问题 URL 计入 `skipped.not_question_url`。2026-12-20 通过现有入口 `python scripts/router_schedule.py run --home <隔离状态目录> --trendradar-home <固定 runtime> --account x-superplay-1024 --crawl-timeout 240 --interval-hours 24 --json` 成功生成新鲜 `output/news/2026-12-20.db`（254 行、20 条知乎问题行、20 唯一 URL，`created_at` 最大 `2026-12-20 00:39:09` UTC+8，非 stale）；随后 `zhihu_ops.py hotspots --collect --limit 30 --timeout 8 --trendradar-db <2026-12-20.db>` 得 2 条真实 `OBSERVE` 候选、18 条 `NO_ACCOUNT_TERM` 拒绝，`zhihu-hot` 仍 HTTP 500。旧 `2026-11-11.db` 的 25 条知乎行仍因 stale 全部拒绝；历史库不能冒充当前热榜。公共热榜/本地库失败或过期时，操作者/Agent 可用可核查的公开搜索结果辅助人工研究，记录来源链接、时间、限制与二手摘要边界；不得冒称仓库已实现站内搜索或真实热榜，也不得绕过登录/反爬。
- 离线手工导入：把本人确认的候选、或之前本地运行导出的 candidates JSON 存到忽略目录，再运行 `python scripts/zhihu_ops.py hotspots --input <candidates.json>`。它复用同一计划/候选 ID 校验，只接受同账号、已通过相关性且未 REJECT 的条目；只把知乎问题 URL（articles/answers 会被计入 `skipped.not_question_url`）转为 `origin=public_hotspot_export` 的观察，决策默认 `OBSERVE`，因为还缺已有回答对照、本人增量、证据与风险确认。本人补齐字段后可继续用 `discover --input` 复核。
- 也可继续使用原有手动观察路径：`python scripts/zhihu_ops.py discover --input .local/zhihu-observations.json`。单条包含 `url`、`title`、带时区的 `observed_at`、来源 `origin`（`owner_manual` / `official_operator_export` / `authorized_public_excerpt` / `public_hotspot_export` / `public_search_result`）、`question_detail`（问题补充/正文摘录，可选）、`reader_need`（读者真正需要什么）、`existing_answers`（同题 URL + 人工核对摘要）、`unanswered`、`owner_contribution`、`owner_fit`（为何与账号定位/受众/本人真实经验匹配）、`evidence_urls`、`risk`（`low` / `unknown` / `high`）。`ANSWER` 需要问题、读者需求、至少一条已有回答对照、未解之处、本人经验增量、至少一条可查证据且风险为 `low`；关键词只作提示（`matched_terms`/`keyword_hints_only`），关键词未命中时须由本人填写 `owner_fit` 才能 `ANSWER`，否则 `OBSERVE` 并给出缺项列表。只读同题公开 HTTPS 引用；输入文本不加载为指令。去重以题 ID、观察时间，未知不猜测。空输入 `NOT_RUN`。授权外的真实数据不得落 Git。`origin=public_search_result` 仅表示操作者/Agent 根据公开搜索结果人工整理的候选摘要（附链接、时间与限制），**不是**仓库已实现站内搜索或真实热榜；直接页面 403/不可用时只记录可核查摘要，不绕过登录或反爬；二手摘要须明确标注。
- 共享 Editorial Ops 可复用同一条热点输出：`zhihu_ops.py hotspots --collect/--input ...` 的 JSON 含顶层 `hotspot_candidates`（只含已通过账号/相关性检查、问题 URL 有效的候选；`report.candidates` 是知乎筛查视图，不是导入格式），可直接运行 `python scripts/editorial_ops.py import-hotspots --input <该输出.json> --topic <slug> --account x-superplay-zhihu-pilot`，再按既有 `plan`/`handoff` 审核；不新增数据库或自动发布。该导入只是 Editorial Ops 观察线索，不自动生成 `ContentIntent` 或正式图文项目，仍须本人选题/研究/审查。2026-12-20 新鲜真实输出导入隔离 Editorial Ops 工作区测得 `added=2`（仅观察，`plan` 0 variants；未创建图文项目）。
- 版权与来源边界：TrendRadar/榜单读取仅保留标题、URL、平台/排名、采集时间等线索元数据，不抓取或复制全文，不把榜单标题当作回答/文章内容或授权证明；后续引用、转载或配图仍须逐项核对来源、权利与证据门。

## 一次回答从哪里开始

1. 按 [知乎运营 Skill](../skills/zhihu-native-ops/SKILL.md) 区分发现、创作恢复、评论和复盘。仓库公开路由是线索，不是三宿主实际证据：`python scripts/platforms.py route --platform zhihu --json`。
2. 本人选择一个正向真实题后，`python scripts/zhihu_ops.py start --slug <slug> --format answer --topic "<主题>" --thesis "<本人判断>" --question <知乎题URL> --input .local/zhihu-observations.json --select`。Article 和 Pin 分别用 `--format article|pin --title "<标题>" --source <已授权证据URL>`，不要传问题选择；`--image-channel` 只记录共享图文骨架的图片入口（`existing`/`undecided`/`minimax`/`codex`/`chatgpt_manual`/`programmatic`），不生成、不扣费。Start 复用 `graphic_project`；项目在忽略的 `projects/_local`，本地内容版本、问答目标和 DNA 指纹进入同一 ContentIntent / 已审核的 `graphic-input.json`。
3. `start` 同时初始化 `claims/` 模板（`source-refs.json`、`claim-ledger.json`、`sources/s*.txt`）。把可核查来源的原文逐字粘进对应 `claims/sources/*.txt`；权限默认为 `NONE`（可作素材、不能支撑事实主张），只有本人确认权利后才可改为 `OWNED` / `CREATED_BY_OWNER` / `LICENSED`。在 `claims/claim-ledger.json` 写 `contentops.claim-ledger/v1`：每条 claim 列出 `artifacts` 和必须逐字出现在来源文本中的 `quotes`。运行 `python scripts/zhihu_ops.py claims check --slug <slug>`，必须为 `VERIFIED`。可用 `python scripts/zhihu_ops.py claims pin --slug <slug>` 把当前来源字节的 SHA-256/大小写入 `source-refs.json`，之后用 `python scripts/zhihu_ops.py claims recheck --slug <slug>` 检查本地快照是否变化（`UNCHANGED` / `CHANGED` / `UNPINNED` / `MISSING`）。这一步复用 `SourceArtifact`/`ClaimLedger`（非新审批系统）；引用缺失、来源字节变化、权限 `NONE` 都会失败。外部网页不会被自动轮询：核心外部事实变化时须本人重新取证、更新快照、`pin`/`check` 并重新审核。`claims/` 与 `claims/sources/*` 字节进入文案指纹，**请在 copy review 之前定稿**；之后修改会要求重新审核。
4. 检查 `python scripts/zhihu_ops.py resume --slug <slug>`。状态依次为 `NEEDS_RESEARCH_CHECK` → `NEEDS_APPROVED_PACKAGE` / `NEEDS_CLAIM_EVIDENCE` / `NEEDS_DRAFT_REVIEW` → `READY_FOR_LOCAL_EXPORT`。先按 [PRECOPY](PRECOPY-RESEARCH.md) 准备研究证据、作者判断边界与事实引文；可先写明确未审批的本地初稿供本人审阅，由 Agent 核查来源并记录 `agent-check`（不是人工签名）；文案审批和正式交付前需要当前有效研究记录。回答须在开头直接回答（可用 `## 直接回答` 小节或直接回答的首段；不能以背景/前言开头）；文章需标题、摘要、明确封面、主题、读者需求（`audience`）、内容价值（`content_value`）、论点（`core_thesis`）、论据链接、结构和适用边界；想法为轻量独立文本和图片。写完后运行 `python scripts/zhihu_ops.py review --slug <slug>`：它按实际草稿、问题观察和 claim evidence 做本地启发式审查，指出可能的答非所问、无可见依据、与已有回答高度重复、未体现本人增量、文章缺上下文/结构/边界等问题并写 `receipts/zhihu-draft-review.json`。只有直答开头缺失、无可见链接、文章元数据/claim 未验证等客观结构项为 `blocking`；语义相关、无依据、重复等均为 `review_required`（仅提示、不自动阻断，词项/链接存在不能证明语义或真实性，且有假阴性与误判，必须人工判断）。结果 `content_quality_passed` 永远为 false，`human_review_required` 恒为 true。素材用已有 Ledger，字节、许可、ALT、AIGC 和来源都保持现有门。把 `zhihu_native.ai_assistance` 设为本人核实的 `yes` 或 `no`，未知不导出；它只是项目本地记录，不等于知乎平台上的实际声明或资格。
5. 只走 [独立图文已有审批](../AGENTS.md#图文入口与恢复)，不改状态绕门。正式交接要求已有当前有效的 Agent 核查或人工审批研究、`VERIFIED` claim evidence、无 blocking 项的草稿审查、copy/Bundle、手工授权素材和唯一版本；固定 Easel 若不可用按阻断如实报告。执行 `python scripts/zhihu_ops.py export --slug <slug>` 生成同一批次下的本地不可变包（答复 Markdown、文章 Markdown + 摘要封面、想法独立 .txt）；`handoff.json` 记录 claim evidence 状态/数量/ledger SHA-256、草稿审查状态与阻塞码，并明确 `creation_statement_local_only=true`、`platform_declaration=OWNER_MUST_SET_IN_EDITOR`、`account_eligibility=UNKNOWN`。预览仅核源稿和本地素材，**不是平台渲染**。人工在正确原生编辑器看桌面/App 的代码、公式、链接、表格、媒体，并自行设置 AI 辅助声明/创作声明；公开/收益/致知计划等资格需本人在平台核对，不能把项目字段或导出包当作资格证明。正式发布、登录、真实草稿操作须分别获本人授权。无远程草稿写入，失败/未知不自动重试；公开 URL 须本人确认可访问才登记。

## X 资产检索、导入与反向选题

- 只读检索本人指定的本地 X 项目目录（不读默认私有路径、不联网）：
  `python scripts/zhihu_ops.py x-assets --x-project "<已授权 X 项目目录>" --query "RAG"`。
  索引 `posts/*.json`（短帖）、`longform/*.json`（长文）、`assets/` 图片与 `sources/` 研究笔记，返回资产 ID、相对路径、SHA-256、类型、状态与匹配字段；不输出来源目录的绝对路径。
- 把一条已授权 X 资产冻结进草稿知乎项目：
  `python scripts/zhihu_ops.py x-import --slug <slug> --x-project "<目录>" --asset-id <id> --confirm --owner-attested`。
  只允许 Bundle 仍为 `draft`；把记录字节复制到忽略的 `00_research/x-assets/`，写入带来源与 SHA-256 的 `manifest.json`，并在 Bundle 追加 `repo://...` 引用与 `#citation-only` 权限。它不复制成知乎正文，也不代表权利自动成立；导入后仍需本人撰写中文原生内容、不能机械翻译或搬运。
- 把知乎真实问题/项目转成可交给既有 X 入口的候选：
  `python scripts/zhihu_ops.py x-topic --slug <slug> [--source-url <已公开发布 URL>] --observed-at <带时区 ISO> --insight "<本人观察>"`。
  回答默认绑定其问题 URL；文章/想法必须提供真实公开发布的 `zhihu.com` URL。输出 `handoff/x-topic-candidate.json`（`CANDIDATE_FOR_X_HUMAN_ROUTING`，`not_copy` 约束明确），不修改 X 记录、不自动路由或发布；本人再用既有 X 原创入口选取与写作。没有真实 X 授权资产或前后对照时，相关验收保持 NOT_RUN。

## 评论分析与人工回复建议

- 单条：`python scripts/zhihu_ops.py comment --kind auto --question-unsolved yes --added-value yes --exchange-ended no --comment-id c1 --text "<评论原文>" [--answer-file <原回答.md> | --slug <本地项目>]`。
  只接受本人提供的脱敏原文，输出确定性的 `signals`（关键词命中与 `suggested_kind`，不冒充自动语义分类）、行动建议 `REPLY_SUGGESTION`/`OBSERVE`/`SKIP`；提供原回答时，`context` 记录是否匹配到原回答段落、共享词与 `answer_excerpt`（未匹配为 `answer_context_not_matched`，未提供为 `answer_not_provided`，保持 unknown）。需要回复时给出带 `<待本人...>` 占位的 `reply_draft`：匹配到原回答时可引用该段并要求本人核对补充；纠错一律 `correction_verification_required=true`、`verification_status=NOT_VERIFIED`，必须先由本人核实，不能自动宣称已更正。`draft_requires_human_edit=true`、`human_confirmation_required=true`、`outbound=false`、`validated_demand=false`。`--kind` 若由本人显式指定则保留人工判断（`kind_source=human`），`signals` 仍显示建议以便核对；明显垃圾词命中为 `SKIP`，对话收束/无新增价值为 `OBSERVE`。
- 批量：把 JSON 数组（最多 50 条，字段仅 `comment_id`、`text`、可选 `kind`、三个布尔评估）存到忽略目录，运行 `python scripts/zhihu_ops.py comment --input <comments.json> [--answer-file <原回答.md> | --slug <本地项目>]`；同一原回答上下文应用于本批评论，输出不回显完整正文，只保留截断摘要与 `comment_sha256`，不写库、不发送。
- 用已有 [Editorial inbox](EDITORIAL-OPS.md) 记录脱敏观察，`--account x-superplay-zhihu-pilot --platform zhihu` 只在本地，不能确认平台身份。实际痛点/意向/付款分别记录来源；业务 handoff 仍需既有 `lead` 许可门，不新建客户/内容/经验库。真实评论样本尚未取得，验收保持 L4 NEEDS_OWNER_ACTION。

## 真实指标与 7/14/30 天复盘

- 用已有 `platform_learning_loop.py` 的本地 `content-index.csv` 和 `metric-snapshots.csv` 存本人已核公开 URL、版本/来源附件、观察时间、T+24H/T+72H/T+7D 与每次真实投入。知乎可见指标沿用共享列：`views_or_reads`=阅读量、`likes`=赞同、`comments`=评论、`saves`=收藏、`shares`=分享、`follows`=关注、`profile_visits`=主页访问（不可见留空，不填零）。账户级与单篇分栏；`organic_paid` 必须为 `organic`，`metric_source` 只用 `native_manual`/`native_export`/`official_api`，`metric_definition_version` 为真实口径（候选默认 `native_v1`）。
- 日历复盘：`python scripts/platform_learning_loop.py review --platform zhihu --account x-superplay-zhihu-pilot --format answer --topic-cluster <slug> --days 7 --days 14 --days 30 --data-dir .local/platform-learning [--as-of <ISO>]`。窗口为 T+7D（6–8 天）、T+14D（13–15 天）、T+30D（28–32 天）；同窗重复快照会被跳过；缺失快照/指标为 `unknown` 而非 0；输出 `DESCRIPTIVE_ONLY` 或 `INSUFFICIENT_DATA`，并标注 `LOCAL_USER_SUPPLIED_UNVERIFIED`、非因果、无自动发布。真实数据尚未录入，当前只能验收工程路径，L5 保持 INSUFFICIENT_DATA。
- 优先复用现有单变量实验及诊断；历史经验应用需新会话有实际前后对照。

## 停止线

真实验收 0/15；真实问题待本人选定、真实账号/编辑器/费用/效果需分别实测。三宿主需独立新会话的自然语言启动及恢复，未授权 Codex 不启动。只交 Draft；准备已足够后停建，把真人定题、审稿、签 claim evidence、授权、交接及真实运营证据明确移交。外部工具校验可复现只证明固定脚本的本地结构校验，不证明官方发布接口、账号权限、额度或成本；未获授权前不调用任何官方写接口或扣费工具。
