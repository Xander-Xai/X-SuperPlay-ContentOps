# 多平台内容生产与运营自动化 Spec

> v0.3 · 提案 · 2026-12-21 · 核对基线 `main` @ `aea566ef`（PR #385；同步 7 个图文平台本地/分支就绪事实与「收口合入 → 脱敏与幂等加固 → 图文 Orca Bot 先行 + 视频线主攻」节奏）

## 1. 目标与首轮范围

创作者提供一个可公开的选题或素材来源，ContentOps 负责串起预研、图文或视频制作、审核、平台交接、发布回执、指标回收与下一轮选题。每个外部动作的权限按平台和账号确认。当前 [AGENTS.md](../AGENTS.md) 规定人工发布，自动发布属于未来另行评审的能力。

首轮提议 **M1 公众号草稿交接**。维度冻结为 `wechat_article × 一个有资质的账号 × 一篇中文图文 × 草稿写入及回读`。开跑前，在唯一的试点 Issue 记录账号别名、稿件版本、源码提交、责任人、已获授权的动作和下表验收编号。把真实素材纳入该项目的证据链，凭证和私有回执留在授权环境。账号选择、正式外部操作及最终内容结论由 Owner 确认。

账号权限、素材权利或草稿回读受阻时，记录 `BLOCKED`、证据与复测条件。可以交付一份本地预览供审阅。若改用人工包验收，须先更新试点 Issue 的目标和 Spec 版本。X、第二账号、其他图文渠道、视频、定时生产、公开发布与指标拉取各自有后续里程碑。

## 2. 架构与迁移顺序

| 环节 | 复用边界 | 试点验证 |
| --- | --- | --- |
| 选题、身份与证据 | `routing/` 绑定 `ContentIntent`，复用账号配置、`content_kernel/` 和具名预研审批 | 来源可核对，账号、意图和输入版本一致 |
| 制作与审阅 | 使用 `make_content.py`、现有图文生产和内容、权利门禁；视频继续按现有固定 Easel 运行时生产 | 作者可读的成品与审核结果绑定到同一版本 |
| 平台交接 | 平台能力由现有注册表和适配器承载。离线打包与远端写入分别记录，公众号通过 `wechat_draft.py` 工作流回读 | 账号正确，草稿内容由平台返回值核对 |
| 发布与反馈 | 人工发布后登记真实 URL 或平台发布标识，指标按账号、内容与观察窗对齐，再形成下一条编辑假设 | M5 拿真实回执和真实指标验收 |

按 [生命周期](CONTENT-LIFECYCLE-STAGES.md)、[适配器合约](PLATFORM-ADAPTER-CONTRACT.md)和[质量标准](QUALITY-STANDARD.zh-CN.md)复用现有路径。先跑通现有入口，再修复实际阻塞。第二个平台出现同类重复后，再评审是否提取共用实现。业务状态由生产流程和回执持有，调度器调用同一入口。架构现状见[架构文档](ARCHITECTURE.zh-CN.md)，分支能力见[平台状态](PLATFORM-INTEGRATION-STATUS.zh-CN.md)。

### 2.1 两条自媒体工作流线路

| 产线 | 契约 / 阶段 | 门禁（`make_content.py`） | 核心入口与产物 | 停机边界 |
| --- | --- | --- | --- | --- |
| **图文线** `GRAPHIC_TEXT` | `contentops.copy-to-graphic/v1`（7 阶段：`brief → outline → draft → images → layout → quality → delivery`） | 6 个门禁：`account`、`copy_review`、`evidence_links`（≥3 链接）、`asset_rights`、`runtime_readiness`、`precopy_research` | `render_cards.py` / `render_article.py` / `graphic_package.py` / `graphic_offline.py` / `delivery_gate.py` → 卡片 PNG、文章 HTML、离线包 | 仅创建平台草稿或停在 `AWAITING_MANUAL_REVIEW`，不发布 |
| **视频线** `VIDEO` | `contentops.copy-to-video/v1`（10 阶段：`brief → audience → research → script → audio → storyboard → assets → compose → quality → delivery`） | 8 个门禁：`account`、`copy_review`、`evidence_links`、`asset_sufficiency`、`avatar_bookends`、`style_audio`、`runtime_readiness`、`precopy_research` | `ingest_recording.py`（1024 裁切录屏 / 未来智能禁录屏）→ `m5_production.py` / `run_v1.py`（Easel v0.3.0）→ `qc_video.py` / ASR 回检 → `platform_adapt.py` → `video_deliver.py`（`06_delivery/`） | 上传器 exit 0 仅记 `UPLOADER_EXIT_0`，仅人工 `record --url` 写实帖 |
| **X 编辑轨道** `X_EDITORIAL` | 无独立 `copy-to-x` 契约，复用 `src/contentops/publish/` 与 `workflow/x_daily.py` | 280 加权字符、原创性门禁、模式化人审评分（技术/新闻 ≥24/30，泛兴趣 ≥20/30）、配图 `1600×900` + ALT | `x_post.py` / `x_daily.py` → 人工发布包与离线 CSV 复盘（`x_learning_loop.py`） | `MANUAL_ONLY`；无发布 API、无自动指标抓取 |

### 2.2 全平台规格与接入矩阵（`main` 基线）

- **图文 / 文本（[graphic-platforms.yaml](../config/platforms/graphic-platforms.yaml)，7 平台）**：`wechat_article`（API `wechatpy:draft` + 桥接）、`zhihu`（`wechatsync:zhihu`）、`csdn`（`wechatsync:csdn`）、`x`（人工包）、`juejin`\*（`wechatsync:juejin`）、`toutiao`\*（`wechatsync:toutiao`）、`weibo`\*（`wechatsync:weibo`）。`xiaohongshu_image` 在 `main` 基线位于 `excluded`（小红书归视频线）。
- **视频（[video-platforms.yaml](../config/platforms/video-platforms.yaml)，6 平台）**：`douyin`（需 `douyin_policy_ack`）、`shipinhao`（**唯一支持 `--draft`**）、`xiaohongshu_video`（标题硬 20 字，权利 #51）、`bilibili`（必填 `--tid`，支持公开计数回读）、`kuaishou`\*、`youtube`（Shorts ≤180s）。排除 `tiktok`、`instagram_reels`、`weibo_video`。
- 注：带 `*` 为仅交付渠道（`registry_row: false`），不改变 `config/registry/platforms.json` 既有 9 行状态。

### 2.3 7 个图文平台本地/分支收口基线（2026-12-21）

| 平台 | 代码所在位置 | 本地/分支证据边界（不代表已合入 `main`） | 合入 `main` 顺序与要求 |
| --- | --- | --- | --- |
| `wechat_article` | `origin/feat/gzh-future-intelligence-v1` | 双账号凭据槽位（`WECHAT_1_*`/`WECHAT_2_*`）、主题渲染与封面；本机 `issue208` 为离线 `AWAITING_MANUAL_PUBLISH` | PR #1：保留 `xiaohongshu_image` `excluded`；补 `tests/test_wechat_theme.py` 到 CI |
| `x` | `origin/feat/x-editorial-v1` | 统一 `x_deliver.py`、`x_editorial` 中英文拆分、`codex_imagegen.py`（移除冗余暗色卡渲染器） | PR #2：保留 `accounts.json` 仅 `x-superplay-english`；补 `tests/test_x_deliver.py` 到 CI |
| `zhihu` | 本机未提交工作区 | 本机可见 `DRAFT_VERIFIED` 回执（`published: false`） | PR #3：代码 + 主题 + 测试 + CI（含共享 `wcs_bridge` / `process_utils`）；不提交原始回执 |
| `juejin` | 本机未提交工作区 | 本机可见 `DRAFT_VERIFIED` 回执（API 回读 `api_err: 0`，`published: false`） | PR #4：代码 + 测试 + CI；不提交含签名 CDN URL 的原始回执 |
| `toutiao` | 本机未提交工作区 | 本机可见 `DRAFT_VERIFIED` 回执（标题/正文/图/封面均 `true`，`published: false`） | PR #5：代码 + 主题 + 排坑文档 + 测试 + CI；不提交含账号名/绝对路径的原始回执 |
| `csdn` | 本机未提交工作区 | 本机可见 `DRY_RUN_READY` 回执 | PR #6：代码 + 主题 + `platform_audit` 修复 + `registry` 路由 + 测试 + CI |
| `weibo` | 本机未提交工作区 | 本机可见打包产物与预览图 | PR #7：代码 + 测试 + CI + `graphic-platforms.yaml`（`registry_row: false` + 补齐 basis） |

> 安全红线：以上任何 PR 均**禁止**提交原始 `*-delivery-receipt.json`、带签名的临时 CDN URL、账号 ID/昵称、本机绝对路径或 `projects/*` 草稿产物。

## 3. M1 验收

| 编号 | 验证 | 通过证据 |
| --- | --- | --- |
| M1-A | 真实选题与素材完成账号绑定和预研签批 | 意图、信源、公开范围及具名签批可追溯，输入改变后旧审核失效 |
| M1-B | 生成一篇平台规格的图文，完成内容、素材权利和质量审核 | 可打开的预览，标题、正文和本稿图片完整，成品版本与具名审核可对应 |
| M1-C | 对明确授权的试点账号提交草稿并回读 | 同一账号的草稿引用、平台回读和比对结论；Owner 在后台确认稿件一致 |
| M1-D | 对试点做一次受控的重放验证，并验证超时或结果未知分支 | 同一运行再次提交时不新增草稿；模拟未知结果时停在待对账并留下后续动作 |
| M1-E | 汇总本次验收 | 脱敏回执具备运行 ID、代码 SHA、输入与成品版本、平台与账号、动作、时间、门禁结果和 Owner 结论 |

A–E 全部通过才关闭试点。M1-D 先使用测试替身验证边界，真实重放只在明确授权的试点下进行。若现有入口欠缺持久防重，记录阻塞并修复后复测。代码存在、本地自检和 CI 绿分别记录。公共 Issue 只索引可公开的证据。

从同一检出运行下列离线命令，并按[运行手册](RUNBOOK.zh-CN.md)核对具体入参。

```bash
python scripts/platforms.py check
python scripts/platforms.py route --platform wechat_article
python scripts/platform_delivery.py list
python scripts/wechat_draft.py --help
python tests/test_wechat_draft.py
python scripts/dev_check.py
```

远端回读与草稿写入需在授权环境执行。基线的独立 verify 命令只确认草稿存在，内容比对取创建流程的回读结果。网络写入使用第一个凭证槽，试点前须核对实际身份与账号映射。基线写入路径缺少跨运行持久防重，M1-D 记录为待验证的阻塞，使用测试替身先复现，再决定要改的最小范围。网络超时或返回结果未知时，先按平台草稿记录对账。防重按平台、账号、动作与已审核产物版本定位，重试复用原意图，账号之间隔离。落实 AWS 的幂等与结果对账原则。 [AWS Builders’ Library](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/)

## 4. 逐平台路线

以下沿用 GitHub 现有 Milestones 名称。旧 Issue 标题中的 M 编号来自既有计划，归属以 GitHub Milestone 字段及本 Spec 为准。

| 里程碑 | 范围 | 退出证据 |
| --- | --- | --- |
| M1 · 公众号 | 先跑一个授权账号；第二账号复用同一标准单独验收 | 同一账号的真实草稿回读和 Owner 验收 |
| M2 · X | 按账号与语言逐一验证现有人工交接路径 | 经原创、敏感内容与格式审阅的人工包；已人工发布时单独登记实帖 |
| M3 · 其他图文 | 知乎、CSDN 优先盘点；掘金、头条、微博为候选，每次只接入一个 | 明确映射账号、内容类型与平台允许的交接动作；按冻结目标验证草稿回读或人工包 |
| M4 · 视频 | 从 B站、视频号、抖音、小红书视频、YouTube 中选一个有权利与账号条件的目标先跑 | 一部真实成片、指定规格和质检回执、平台交接与人工审片 |
| M5 · 运营闭环 | 先对已验收单账号做一个定时生产队列，再接入发布回执和获准的指标来源 | 可暂停的定时试跑、防重和告警验证；真实指标、观察窗和由此产生的下一轮选题 |
| M6 · Orca 分平台 Bot | 在单平台通过 M1–M5 真实核验后，为每个已验收平台/轨道配置独立 Orca Bot | 独立 Bot 职责卡、受限命令白名单、停在草稿/人审门禁的演练回执、失败告警与人工接管验证 |

### 4.1 M6 · Orca 分平台 Bot 职责设计（目标态）

每个 Orca Bot 只负责一个平台或轨道的内容制作与交接准备，**共享** ContentOps 底层门禁与回执，不自建第二套脚本、不绕过人审、不持有自动发布权限：

| Orca Bot 角色 | 负责范围 | 仅允许调用的入口 | 停机与人工确认点 |
| --- | --- | --- | --- |
| `topic-research-bot` | 共享选题、账号绑定与 `PRECOPY_RESEARCH` 草稿 | `content_route.py`、`preresearch.py`（不含 `--confirm`） | 具名人工签署预研后才能进稿 |
| `wechat-bot` | 公众号图文排版、封面与草稿同步 | `make_content.py`、`render_article.py`、`wechat_draft.py` | 草稿写入与回读比对后等待 Owner 后台确认 |
| `x-bot` | X 选题筛选、互动建议与人工发布包 | `x_daily.py`、`x_post.py`、`x_learning_loop.py` | 输出 `REPLY_DRAFT`/`OBSERVE`/`SKIP` 与人工包；不自动发帖 |
| `cn-article-bot`（按平台拆分） | 知乎 / CSDN / 掘金 / 头条 / 微博原生改写与草稿包 | `shared_copy.py`、`graphic_offline.py`、`platform_delivery.py`、`graphic_deliver.py` | 逐平台校验字数/封面/标签，草稿回读后停机 |
| `video-bot`（按平台拆分） | 视频脚本、分镜、质检与平台交付包（视频号/抖音/小红书视频/B站/快手/YouTube） | `ingest_recording.py`、`make_content.py`、`qc_video.py`、`platform_adapt.py`、`video_deliver.py` | 成片 QC + 人工审片；抖音须另行 `douyin_policy_ack` |
| `metrics-review-bot` | 已登记实帖的指标汇总与下一轮编辑假设 | `wechat_metrics.py`、`bilibili_metrics.py`、`platform_learning_loop.py` | 缺测标 `NONE`/`unknown`，只输出待审选题 |

Bot 启用门禁：对应平台必须先在 GitHub Milestone 完成真实验证与微调，再编写该 Bot 的操作手册并做一次干跑演练；任意 Bot 遇凭据缺失、风控、权利存疑或回读失败立即停在 `BLOCKED` 并通知人工。

成熟度按 **平台 × 账号 × 动作** 记录。L0 为能力盘点，L1 为真实素材到约定交接，L2 为经验证的定时生产与待审队列，L3 为有授权的发布与反馈自动化。自动发布评审需单独覆盖平台权限、可撤销授权、审计、重复发布防护和停机机制。X 保持人工发布与授权数据导入，直至该轨道另有决策。

## 5. 开发与 GitHub 治理

1. **Spec → Issue → PR → 证据。** 每个切片的 Issue 记录 Spec 版本、目标、明确范围、验收编号和复测方式。PR 链接对应 Issue，每次只提交一个平台能力或一个已证实的共用修复。 [GitHub Spec Kit](https://github.com/github/spec-kit) · [Google Engineering Practices](https://google.github.io/eng-practices/review/developer/small-cls.html)
2. **先更新验收，再变更范围。** 如需更换平台、账号、交接方式或通过条件，先提交 Spec 修订并记录 Owner 决策。与当前验收无直接关系的发现记录到后续 Issue。已有合约、脚本和门禁仍是执行依据。
3. **沿用现有保护。** `main` 走 PR 和 squash，要求 Ubuntu、Windows、Repo policy 三项检查，禁止强推与删除。当前审批数为 0，CODEOWNERS 已配置。团队出现第二位有写权限的审阅者时，再按仓库规则复核审批要求。 [GitHub 受保护分支](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches)
4. **按试点依赖整理积压。** 2026-12-21 远端快照有 92 个分支、80 个开放 PR（72 个草稿），五个新 Milestone 尚无 Issue。现有治理 PR [#381](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/381) 同时改动文档、CI 和平台实现。先评审文档，再按平台提取能解除实际阻塞的提交。优先对照 [#56](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/56) 的公众号权利、[#313](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/313) 的草稿对账和 [#316](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/316) 的来源引用。确认重复或过时的 PR 时，逐条记录继任 Issue、独有提交与处置意见。
5. **用现有台账。** GitHub Milestone 与 Labels 管排期，`config/governance/branch-registry.json` 记录分支来源和复审日期，当前状态和平台文档只在有对应证据时更新。独立工作树保留进行中改动。任何清理按仓库及本机的批准流程处理。

## 6. 首轮任务和顺序

| 顺序 | 任务 | 停止条件与验证 |
| --- | --- | --- |
| 1 | 确认试点账号、素材、负责人和授权动作 | Issue 记录固定范围；缺项登记 `BLOCKED` |
| 2 | 跑现有生产入口，完成研究、成品和质量审核 | 收集 M1-A/B 证据；只针对实际阻塞拆小 PR |
| 3 | 实跑草稿写入和回读，验证防重与对账 | 收集 M1-C/D 证据 |
| 4 | Owner 验收，并同步平台状态与后续工作 | 收集 M1-E，确认下一账号或平台与其独立验收范围 |

## 7. 每日图文双账号批次

每日规划覆盖 7 个平台、14 个目标。公众号、知乎、CSDN、掘金、头条、微博和 X 各对应「1024 / 未来智能」。两者分别使用 `x-superplay-1024` 和 `x-superplay-future-intelligence` 的账号 DNA。

| 层 | 可共用 | 各自负责 |
| --- | --- | --- |
| 主题来源 | 选定主题或热点、权威信源、实测记录、获准复用的原图和图表数据 | 按账号定位判断是否值得做，补充各自所需的证据 |
| 账号编辑 | 可复核的事实和原始素材 | 1024 写实测、限制和可用性。未来智能写工程方案、取舍和复现。各自确定主题角度、预研、长文母稿、视觉包装和审阅 |
| 平台适配 | 各账号自己的经过审阅的母稿 | 公众号排版，知乎问题与论证，CSDN 复现过程，掘金实现与取舍，头条大众表达，微博长文与信息流，X 短帖与账号语言 |
| 交付 | 同一份日批清单和结果索引 | 独立的平台与账号绑定、预览、审批和草稿回执 |

用 `python scripts/graphic_daily.py template --day YYYY-MM-DD` 输出 14 项模板。将它存到检出的 `projects/_local/`，填写 `source`、两份 `editorial` 和各目标的产物目录。主题来源的 `mode` 取 `USER_TOPIC` 或 `HOTSPOT_DISCOVERY`，`reference` 写用户指定主题或已选热点依据。每个账号填自己的 `topic`、`angle` 和 `research_project`，引用现有已签批的路由项目。适配稿 `account_slug` 必须匹配，X 还需 `content_id`。

`shared_assets_project` 可指向一个含 `assets/` 的本地素材目录，各平台稿以 `assets/shared/<文件>` 引用。两套账号的证据表可分别补料。共用素材的权利按现有门禁确认，平台尺寸与文案按目标处理。

```bash
python scripts/graphic_daily.py plan --manifest projects/_local/daily-manifest.json
python scripts/graphic_daily.py build --manifest projects/_local/daily-manifest.json --role articles
python scripts/graphic_daily.py build --manifest projects/_local/daily-manifest.json --role short-form
```

批次只调用现有平台本地入口。两账号的正文不得重复，平台可用性、研究签批、账号一致性或稿件缺失会留下明确阻塞。每次构建写入独立本地目录，产物保留平台和账号身份。通过构建后进入人工内容审核，单平台失败时其他有效目标继续生成。

启用 Orca 前，要求同一批 14 个目标在受保护主线的部署检出具备专属适配能力，分别留下可打开的预览和账号绑定证据，且两套内容各自通过质量检查。远端草稿授权与回读继续按对应平台里程碑验收。

## 8. 每日运营、数据分析和 Orca 分工

满量运行先设定 9 个职责席位。选题主编负责共用信源、两套账号简报和日批清单；七个平台各有一个执行负责人，每个负责人管理本平台的 1024 与未来智能两套独立目标；数据复盘负责人负责 14 个目标的数据时间窗和反馈。现有码中的公众号、知乎、X Bot 分别占用对应平台席位，CSDN、掘金、头条、微博各补一个平台席位，另有主编和数据席位。九席位是职责设计，是否由九个 Bot 常驻，取决于真实日批的工时和交付延迟。

| 平台席位 | 制作与运营交付 | 数据复盘首选口径 |
| --- | --- | --- |
| 公众号 | 两账号的长文排版、封面、平台草稿或人工包、留言与选题问题 | 阅读与分享 |
| 知乎 | 两账号各自的问题和证据论证、专栏交接、评论追问 | 阅读与收藏 |
| CSDN | 两账号的代码与复现步骤、分类标签、草稿回读、复现反馈和勘误 | 阅读与收藏 |
| 掘金 | 两账号的技术实现及取舍、分类标签、草稿回读、实现讨论 | 阅读与收藏 |
| 头条 | 两账号的阅读切入和配图、草稿与回读、评论疑问 | 展现与评论 |
| 微博 | 两账号的导语、信息流文案和长文、草稿或人工包、评论与转发讨论 | 展现与转发 |
| X | 两账号各自的语言和原创短帖、人工交接、回复与引用的待审建议 | 展现与回复 |

主编是每日清单的写入者，平台席位只交付自己的两条目标，使用平台与账号隔离的目录及登录槽。数据席位读取统一结果和已有的本地分析 CSV，输出每个账号的到期测量窗口、数据缺口和反馈复核候选，并将可验证的问题返回主编。别的 Bot 暂停或某个平台受阻时，其他席位可以继续交自己的产物。各平台原生运营结果不共享，分析按平台、账号、内容格式、指标定义、实验和时间窗分组。

内容 ID 每个目标独立。先形成待审预览，人工确认后执行获准的平台交接，再登记真实已发表链接和版本。草稿回读与公开发布分别留证。评论候选和回复建议交由平台负责人审阅后处理。用 `publish_backfill.py --record` 回填，人工核对再用 `--verify`。七个平台的发布回填只接受该平台的公开作品链接，部分平台可用 `--account-handle` 核对链接内的账号。官方或导出的指标按已有 `content-index.csv` 和 `metric-snapshots.csv` 合约导入，`account_alias` 使用逻辑账号 slug。历史 `gzh` 行在日报中归到 `wechat_article`，真实原始记录保持原样。

```bash
python scripts/platform_learning_loop.py init
python scripts/graphic_operations.py --batch projects/_local/daily-graphic/<run>/daily-receipt.json
```

使用 `editorial_inbox.py --data-dir .local/graphic-feedback add --graphic-matrix` 导入单条经人工确认的公开反馈，沿用该命令的确认、来源和账号字段。数据席位为日报传入 `--feedback-dir .local/graphic-feedback` 后即可看到待复核条目。由同一人或同一串行任务合并运营输入，避免在共享 CSV 中同时写入。

日报把制作待审、发布登记、评论复核和 T+24H、T+72H、T+7D 的指标状态拆开。无数据保留为空，只有真实有分母的组织流量样本才计算每千次兴趣事件，当前样本不足时不出增长结论。平台间使用各自指标。原生导出及已购开权限的官方入口可以陆续替换人工录入，保持同一份数据合约。

启用 Orca 的验收需要一个部署后的真实同日批次，覆盖 14 个平台账号。逐目标验证独立内容和审核、平台交接证据、运营回执和可达的原生指标输入，明确每个平台的权限、失败恢复与责任人。数据时间窗尚未到期要等待到期试跑；历史回执和测试样本只补充通道能力证据。
