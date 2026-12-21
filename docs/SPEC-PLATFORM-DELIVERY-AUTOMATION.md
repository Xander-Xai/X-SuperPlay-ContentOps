# 多平台内容生产与运营自动化 Spec

> v0.4 · 2026-12-21 · 核对基线 `main` @ `07f10311`。7 个图文平台的权威入口是 `scripts/*_deliver.py`；竞争运行器已标 `[DEPRECATED]`。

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

- **图文 / 文本（[graphic-platforms.yaml](../config/platforms/graphic-platforms.yaml)，7 平台）**：`wechat_article`（`wechatpy:draft`，入口 `gzh_deliver.py`）、`zhihu`（`wechatsync:zhihu`，`zhihu_deliver.py`）、`csdn`（`wechatsync:csdn`，`csdn_deliver.py`）、`x`（人工包，`x_deliver.py`）、`juejin`（`playwright:juejin`，`juejin_deliver.py`）、`toutiao`（`wechatsync:toutiao`，`toutiao_deliver.py`）、`weibo`（`wechatsync:weibo`，`weibo_deliver.py`）。`xiaohongshu_image` 在 `excluded`。除 `x` 外，`--execute` 写草稿前必须经过 `delivery_gate.authorize_delivery`。
- **视频（[video-platforms.yaml](../config/platforms/video-platforms.yaml)，6 平台）**：`douyin`（需 `douyin_policy_ack`）、`shipinhao`（**唯一支持 `--draft`**）、`xiaohongshu_video`（标题硬 20 字，权利 #51）、`bilibili`（必填 `--tid`，支持公开计数回读）、`kuaishou`\*、`youtube`（Shorts ≤180s）。排除 `tiktok`、`instagram_reels`、`weibo_video`。
- 注：带 `*` 为仅交付渠道（`registry_row: false`），不改变 `config/registry/platforms.json` 既有 9 行状态。

### 2.3 7 个图文平台权威入口（`07f10311` 起，本 PR 对齐）

| 平台 | 唯一生产入口 | 账号默认 | 通道 | 停机 |
| --- | --- | --- | --- | --- |
| `wechat_article` | `python scripts/gzh_deliver.py --project <dir> [--execute]` | `x-superplay-future-intelligence`（1024 走凭据槽位 2） | `wechatpy:draft` | 草稿回读，不群发 |
| `x` | `python scripts/x_deliver.py --project <dir> --id <id> [--execute]` | `x-superplay-english`；1024 的 `x_editorial` 为 zh；未来智能为 en | 人工包 | `MANUAL_ONLY` |
| `zhihu` | `python scripts/zhihu_deliver.py --project <dir> [--execute]` | `x-superplay-1024` | `wechatsync:zhihu` | 草稿 |
| `juejin` | `python scripts/juejin_deliver.py --project <dir> [--execute]` | `x-superplay-1024` | `playwright:juejin` | 草稿 |
| `toutiao` | `python scripts/toutiao_deliver.py --project <dir> [--execute]` | `x-superplay-1024` | `wechatsync:toutiao` | 草稿 |
| `csdn` | `python scripts/csdn_deliver.py --project <dir> [--execute]` | 锁定 `x-superplay-1024` | `wechatsync:csdn` | 草稿 |
| `weibo` | `python scripts/weibo_deliver.py publish --project <dir> [--execute]` | 锁定 `x-superplay-1024` | `wechatsync:weibo` | 草稿 |

`scripts/graphic_deliver.py`、`scripts/gzh_workflow_run.py` 与 `scripts/platform_delivery.py dispatch` 已标 `[DEPRECATED — use scripts/*_deliver.py]`。`platform_delivery.py list` 仍可只读查看规格。不要把这些旧入口写进 Orca Bot 白名单。

> 安全红线：禁止提交原始 `*-delivery-receipt.json`、带签名的临时 CDN URL、账号 ID/昵称、本机绝对路径或 `projects/*` 草稿产物。X 长文由独立兄弟记录 `scripts/x_longform.py` 处理，仍是人工包。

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
python scripts/gzh_deliver.py --help
python scripts/x_deliver.py --help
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
| `wechat-bot` | 公众号图文排版、封面与草稿同步 | `gzh_deliver.py`（内部调用 `wechat_draft.py`） | 草稿写入与回读比对后等待 Owner 后台确认 |
| `x-bot` | X 选题筛选、互动建议与人工发布包 | `x_deliver.py`、`x_post.py`、`x_daily.py`、`x_longform.py`（长文人工包） | 输出人工包；不自动发帖 |
| `cn-article-bot`（按平台拆分） | 知乎 / CSDN / 掘金 / 头条 / 微博原生改写与草稿 | `zhihu_deliver.py`、`csdn_deliver.py`、`juejin_deliver.py`、`toutiao_deliver.py`、`weibo_deliver.py` | 逐平台校验后停在草稿回读；禁止调用已废弃的 `graphic_deliver.py` / `platform_delivery.py dispatch` |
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
