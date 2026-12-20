# X-SuperPlay-ContentOps

> 证据优先、多平台的内容运营运行时，为 Xander-Xai 服务。

简体中文 | [English](README.en.md)

> 最后验证：2026-12-20。明确选知乎回答或文章仅生成待本人审阅稿，继续要求当前的共享文案校验和素材权利。
> Last verified: 2026-12-20. Explicit Zhihu answer/article targets are local author-review drafts only; current shared-copy and rights checks remain required.
> Last verified: 2026-12-20 — 候选 #291：逐句纠音仅对显式选用的稿件开启，复用通过当前人工听审记录绑定的本地声轨。普通入口及对外权限不变；未做真人听审或跨引擎验收。
> 最后验证：2026-12-20。X 长文纯文本预览复用现行签认与稿审，不核原生编辑资格或发帖权限。
> Last verified: 2026-12-20. X long-form text-only preview consumes the current signed graphic intent and copy, but does not check editor qualification or authority to post.
> Last verified: 2026-12-19。视频候选只有完整解码后才替换旧文件；工作台以实际视频 SHA-256 确认 QC。默认不发布；同名重渲需重验。
> Last verified: 2026-12-20. Read-only brief candidate reports an incomplete local graphic review pair without claiming rights or approval; local CLI text and JSON verified with simulated CP1252.
> 最后验证：2026-12-20。只读简报候选提示本地图文审阅件不完整，不判定权利或审批。已用模拟 CP1252 实跑文本和 JSON。
> Last verified: 2026-12-20. Shared offline HTML review preserves standalone code indentation and quotes; unsupported blocks stay literal with a warning. WeChat and Toutiao exports checked locally, not in native editors.
> 最后验证：2026-12-20。共享图文本地 HTML 保留独立代码块缩进和引用结构，不支持的结构保留字面并提示。已验证公众号和头条离线导出，未实测原生编辑器。
> 最后验证：2026-12-17（X 本地候选）。写作经验单独私有保存；复盘显式核对账号与同龄反馈，所有发布仍由人操作。见 [X 本地学习手册](docs/X-LOCAL-LEARNING-LOOP.md)。
> Last verified: 2026-12-20 — 直接组装的作者 SRT 采用单字幕轨：原始毫秒重叠或 ASS 厘秒量化后区间为空时，转换在调用组装前拒绝；相接时间合法。不是整片可读性或 VFR 证明。
> Last verified: 2026-12-17 (X local candidate relying on private records and preserving manual-only publication).
> 最后验证：2026-12-12（M1 X 日常运营切片 + P0 安全收口，分支 `integration/m1-p0-20261212`）。新增只读 X 日常控制台（`scripts/x_daily.py` 基于 `src/contentops/workflow/x_daily.py`，`MANUAL_ONLY`，永不发布、不调用 X API）：`status` 汇总队列、候选与缺失输入；`draft_post` 绑定 `ContentIntent`，拒绝为改过的主题复用旧审批；`draft_reply` 仅作建议；长文为 `NOT_SUPPORTED`。P0 其余守卫已实现：路由迁移表与具名审批人/输入哈希绑定、交付 blocker 按权限分级、仅消费 approved Bundle、被拒派生素材优先、按文件核验媒体类型、逐 beat 证据回执、bookend 失败即关闭、`motion:none` 生效、生产默认 `STRICT`。未发生真实付费调用、发布或媒体渲染。
> Last verified: 2026-12-13 (paid-request recovery). Billable MiniMax requests now expose `scripts/paid_lease.py` (`list`/`orphans`/`status`/`orphan`/`claim`/`reconcile`): an orphaned RUNNING can be reconciled only with a named operator, a reason, evidence and its source; native T2A records SUCCEEDED only after the audio is durably written; H3 transitions the lease before clearing its private task record. No real paid call, render or publication.
> Last verified: 2026-12-12 (M1 X daily-ops slice + P0 security closeout on `integration/m1-p0-20261212`). Adds a read-only X daily console (`scripts/x_daily.py` over `src/contentops/workflow/x_daily.py`, `MANUAL_ONLY`, never publishes or calls the X API): `status` summarises queue, candidates and missing inputs; `draft_post` binds a `ContentIntent` and refuses to reuse an approval for a changed topic; `draft_reply` is advisory; long-form is `NOT_SUPPORTED`. Remaining P0 guards: router transition table with named-human/input-hash approval binding, delivery blockers classified by permission, approved-only Bundle consumption, rejected-derived-asset ordering, file-verified media type, per-beat evidence receipts, fail-closed bookend, honoured `motion:none`, and a STRICT production default. No real paid call, publication or media render.
> 最后验证：2026-12-11（P0 安全分支）。付费请求现在由跨进程持久化租约保护（H3/Speech/Image/T2A），AMBIGUOUS 不自动重试；Bundle 必须 approved 才可消费；图文/视频交付在副作用前授权。未进行真实付费调用、未发布、未渲染媒体。
> 最后验证：2026-12-09，`main` @ `3fc3117c91d8ee417ba3d05daaa86d4f472916d4`（存量收口：#239–#244 已合并；#208/#211/#215/#226 已关闭；#232 descoped 待 Owner 批准；未渲染媒体、未发布）。
> Last verified: 2026-12-11 (P0 security branch). Billable requests are guarded by a cross-process durable lease (H3/Speech/Image/T2A); AMBIGUOUS is never retried; a Bundle must be `approved` before consumption; delivery authorizes before any side effect. No real paid call or publication.
> Last verified: 2026-12-09, `main` @ `3fc3117c91d8ee417ba3d05daaa86d4f472916d4` (backlog closeout: #239–#244 merged; #208/#211/#215/#226 closed; #232 descoped pending Owner approval; no media rendered, nothing published).
> 最后验证：2026-12-08，`main` @ `7afd0c9d6ee5acf5a32a9a045ee696a4378e30ff`（2026-12-08 11:45 +08:00，PR #236）。本轮逐项核对了测试套件数、CI 步骤数、引擎固定版本、门禁数量、技能声明与平台注册表；未重新渲染任何媒体，也未执行发布。
> Last verified: 2026-12-08 on `main` @ `7afd0c9d`.

## 1. 项目定位与价值

ContentOps 把真实业务工作（GitHub 仓库、实验、研究、线上反馈）转化为**可追溯**的视频、图文包、公众号文章与 X 帖子。每条轨道有自己的生产门禁、质量门禁和人工审核；运行时只负责渲染、校验与打包，**不负责发布**——交付停在“人真正看到并登记 URL”那一步。

## 2. 它是什么、不是什么

**是：**

- 一个多轨道内容生产运行时：证据层 → 决策层 → 生产层 → 门禁层 → 交付层 → 人工。
- 一套诚实的门禁：证据不足、文案未审、素材权利不明、运行时不可用，都会失败即拒绝，而不是静默降级。
- 一套回执机制：每次运行在 `projects/<slug>/receipts/` 留下可核对证据（构建、QC、运行时、人审）。

**不是：**

- 不是社交平台账号、付费客户 CRM、收入事实来源或自动发布器。
- 不是 Easel 上游的分支或补丁仓库；上游保持未修改。
- 不授予任何平台的发布权、账号操作权或指标采集权。
- 不把代码存在、CI 通过或历史测试片当作成片验收或真实发布。

公开职责边界：本仓只界定技术职责，不代表任何私有作品集、商业运营、真实发布量或收入。核心原则：采用优先于构建，发布优先于自动化；测量优先于优化，删除优先于扩展；证据优先于声明，合约优先于集成；额度优先于生成，质量优先于规模；运行时现实优先于文档。

## 3. 当前真实能力与限制

下表描述 `main` 基线。代码存在、历史渲染和 CI 通过，都不等于成片验收或发布。

| 项目 | 所在层 | 状态（2026-12-08 核实） |
|---|---|---|
| Easel 运行时 | `main` | **v0.3.0 为生产引擎**（commit `bb3c8ff`，2026-11-15 切换；上游基线 1071 个 blob + 已登记 overlay，树共 1073 个 blob，见 `runtime/easel-pins.json`）。v0.2.1 为回滚树 |
| 稳定生产入口（`make_content.py`、`production_gates.py`） | `main` | 已实现：8 个失败即拒绝的 VIDEO 门禁（含签署的 pre-copy research 门禁）与 6 个 GRAPHIC_TEXT 门禁。直接运行 `m5_production.py` / `produce_video.py` 仍是**诊断**路径，不过门禁 |
| 视频流水线（`run_v1.py`） | `main` | 已实现（`easel` + 诊断用 `fallback`）；`production_ready: false` |
| M5 证据优先链（`m5_production.py`） | `main` | 已实现，并在 `projects/m5-media-use` 完成集成验证；可选 ASR 旁白回检；`production_ready: false`、`PENDING_FOUNDER_REVIEW` |
| 卡片与文章渲染（`render_cards.py`、`render_article.py`） | `main` | 已实现：卡片转 PNG 并跑密度审计，文章 HTML 经固定版本 Easel Skill 校验并生成预览；PASS 不等于批准 |
| media-use 适配器（HyperFrames） | `main` | 已实现；仅本地、零联网/零付费。需要主机运行时锁——干净检出默认 `BLOCKED / MISSING_RUNTIME` |
| MiniMax 媒体 | `main` | 语音、图片、H3 视频已实现；已验证子集见 CURRENT-STATE；`PENDING_FOUNDER_REVIEW` |
| Skill 路由 / 执行授权 | `main` | 已实现；`runtime/skill-registry.json` 声明 4 项能力：`media-use`、`x-superplay-huashu-motion`、`contentops-production-gates`、`contentops-remotion-clips`。路由从不授予执行权，每次解析都带 `execution_authorized: false` |
| 内容路由、账号 DNA、工作流门禁 | `main` | 已通过 PR #114、#118 合入；注册 15 个热点源（1 个原生搜索 + 14 个纯列表），两个账号 DNA 均已对全部源开放（#157）。热点与主动主题入口均可生成 Brief；审批与文案审核仍受门禁约束 |
| 视频交付（`video_deliver.py`） | `main` | 已实现：`plan` / `pack` / `status` 生成各平台交付包与缩略图；`dispatch` 需运营授权。上传器 exit 0 只记 `UPLOADER_EXIT_0`，永不算发布 |
| 图文交付（`platform_delivery.py`、`graphic_deliver.py`） | `main` | 已实现：离线打包，经进程边界调用外部 CLI，只创建草稿；没有 `PUBLISHED` 分支，代码永不写 URL |
| 公众号 | `main` 渲染 + 草稿路径 | HTML 可渲染并校验；`wechat_draft.py` 可停在真实平台草稿、`wechat_metrics.py` 可读数据立方，均需运营授权且 `DRAFT_ONLY`。注册表仍为 `PLANNED`；Issue #56 权利未解决 |
| 小红书 | `main` 视频规格 | 仅 `xiaohongshu_video` 视频目标；图文工作流明确排除（2026-11-09 运营指令）。账号绑定、权利与上传验收仍未完成（Issue #51） |
| X | `main` 人工编辑轨道 | 编辑门禁、人工发布包、URL 登记与离线指标分析已实现；不调用发布 API，也不自动采集指标。V2.0-R1 参数已并入 `main`（#234/#235，修正 #236） |
| 自动发布 | — | **不在范围内** |
| 发布记录 | — | 本仓现有回执中没有登记真实平台 URL 的交付包（以 `docs/CURRENT-STATE.md` 为准，2026-12-08：0） |
| 测试 | `main` | 2026-12-09：`tests/test_*.py` 共 135 个套件，CI 逐一具名接入；权威数量以 `git ls-files 'tests/test_*.py' \| wc -l` 为准。完整本地门禁：`python scripts/dev_check.py` |
| 生产就绪 | — | **否**——没有任何轨道达到 `PRODUCTION_ACCEPTED` |

**进行中、尚未进入 `main` 的工作：** 多引擎路由（`EngineRouter` + `config/engine_registry.json` + 账号 DNA `render.engine_policy`）与配套模板/令牌改动在未合并的 `refactor/p0-dna-multi-engine` 分支上开发中，**不是**本文描述的 `main` 能力。整合分支 `integration/m1-p0-20261212` 另含 M1 X 日常运营控制台（`scripts/x_daily.py`，`MANUAL_ONLY`，只读状态/审阅/打包/URL 登记/离线指标，永不发布）与 P0 安全收口，同样尚未进入 `main`。开放 PR 与 Issue 见 GitHub；本 README 不固化实时数量。

## 4. 多平台高层架构

一句话：**来源 → 证据 → 决策 → 按平台生产 → 门禁 → 交付包 → 人**。每一层只做一件事，跨层捷径都要付代价。

```text
真实来源                            Strategy
GitHub 仓库 / 实验 / 研究 / 反馈  →  方向 · 口径 · Bundle 模板
                    │
                    ▼
┌─ 证据层 ─────────────────────────────────────────────────┐
│ SourceArtifact（权限感知）· ClaimLedger（引文校验）      │
│ Content Bundle（计划，不是发布）                         │
└──────────────────────────────────────────────────────────┘
                    │
                    ▼
┌─ 决策层 ─────────────────────────────────────────────────┐
│ 内容路由：热点（15 源）/ 主动主题                        │
│ → 账号 DNA → Brief → 脚本 / 分镜 / 设计                  │
└──────────────────────────────────────────────────────────┘
                    │
                    ▼
┌─ 生产层（按平台分叉） ───────────────────────────────────┐
│ VIDEO   旁白 · 字幕 · 分镜 → Easel 合成 → QC             │
│ GRAPHIC 提纲 · 正文 → 卡片 PNG / 文章 HTML → 校验        │
│ X       人工编辑轨道 → 帖子/线程包（不渲染、不发布）      │
└──────────────────────────────────────────────────────────┘
                    │
                    ▼
┌─ 门禁层 ─────────────────────────────────────────────────┐
│ make_content.py：8 个 VIDEO / 6 个 GRAPHIC_TEXT 门禁     │
│ 文案审核（指纹绑定）· QC · ASR 回检（只检测）            │
└──────────────────────────────────────────────────────────┘
                    │
                    ▼
┌─ 交付层（只打包，绝不发布） ─────────────────────────────┐
│ video_deliver：各平台包 + 缩略图                         │
│ platform_delivery / graphic_deliver：草稿（进程边界）    │
└──────────────────────────────────────────────────────────┘
                    │
                    ▼
        人工审核 → 人工登记实际看到的 URL
```

## 5. 快速开始

```powershell
python scripts\doctor.py                 # 环境检查
python scripts\dev_check.py              # 完整本地门禁
python scripts\new_project.py --slug my-video --title "My Video"
python scripts\make_content.py check --project projects\my-video
python scripts\make_content.py run   --project projects\my-video --mode STRICT
python scripts\qc_video.py projects\my-video
```

`make_content.py` 是受门禁的生产入口：任一门禁不过就拒绝调用生产者。直接运行 `m5_production.py` / `produce_video.py` 属于诊断路径。交付命令见 [docs/RUNBOOK.md](docs/RUNBOOK.md)；没有运营授权时它们都不会发布。

## 6. X 运营入口

- 项目：`projects/x-growth-en/`，绑定 `x-superplay-english` 账号，`MANUAL_ONLY`。
- 规则：X V2.0-R1 已并入 `main`（#234/#235，修正 #236）——实验节奏（2 条/日目标、起始 0–3 区间、Owner 可调）、默认 text、短帖审核仅限 general_interest、奖励主线原创门禁。
- 真实运营数据：只保存在仓外私有目录，不复制进本仓；本仓只有模板与不含真实指标的结构。
- 执行边界：不调用 X 发布 API、不自动采集指标；发布由人完成并登记真实 URL。本仓不声称任何发布量、奖励或收入。
- 互动筛选：日常把原帖文本、截图、搜索结果或收到的回复直接交给 Agent，按 [Interaction V1](skills/x-organic-growth-operator/references/interaction-v1.md) 与 [Growth Operator](skills/x-organic-growth-operator/SKILL.md)、[Copywriter](skills/x-high-engagement-copywriter/SKILL.md) 输出 `REPLY_DRAFT` / `OBSERVE` / `SKIP`；默认一条同语言草稿，发布仍是人工。

## 7. 视频与图文生产入口

| 目的 | 命令 | 会发布吗 |
|---|---|---|
| 完整本地门禁 | `python scripts/dev_check.py` | — |
| 视频/图文受门禁生产 | `python scripts/make_content.py run --project <项目> --mode STRICT` | 否 |
| 诊断跑 M5 | `python scripts/m5_production.py <项目>` | 否 |
| 卡片 / 文章渲染 | `render_cards.py` / `render_article.py` | 否 |
| 视频交付包 | `video_deliver.py plan` / `pack` / `status` | 否 |
| 图文交付 | `platform_delivery.py pack`、`graphic_deliver.py --all` | 只建草稿 |
| 公众号草稿 | `wechat_draft.py`（需运营授权） | 只建草稿 |
| 登记真实 URL | `video_deliver.py record --url <真实URL>` | 登记，不是发布 |

## 8. Agent 协作入口

- [AGENTS.md](AGENTS.md)：核心纪律、轨道边界与收口清单。
- [CLAUDE.md](CLAUDE.md)：Claude Code 的启动协议、命令与架构约束。
- Skill 路由：[scripts/skill_route.py](scripts/skill_route.py) + `runtime/skill-registry.json`。只允许白名单内的能力；解析结果永不授予执行权。
- media-use：`src/contentops/media/media_use_adapter.py` 是唯一知道该 Skill 的模块；执行需要可信主机锁，干净检出默认阻断。
- 回执文化：每次运行写 `projects/<slug>/receipts/`；没有回执等于没有完成。

## 9. 人工审批、计费、版权与安全边界

1. **生产不发布。** 交付层最多产出交付包与平台草稿；`PUBLISHED` 不存在于交付代码路径，URL 只能由人登记。上传器 exit 0 记作 `UPLOADER_EXIT_0`，不算发布。
2. **证据先于声明。** LLM 起草、证据校验；QC PASS 不是批准，`production_ready` 恒为 `false`，直到有人工审核回执。生成媒体是辅证，永不作为证据（`generated=true`、`evidence_capable=false`）。
3. **计费失败即关闭。** 仅订阅制，`allow_payg: false`；每次调用前过 `billing_guard`；一次尝试，不自动重试；额度只报观测增量，不折算成价格。
4. **权利是独立门禁。** 小红书权利（#51）与公众号权利（#56）未解决；测试通过不能消除版权风险。生成图片仍需逐张权利审查与人工确认。
5. **密钥不进 Git。** `.env`、凭据、浏览器登录态、`.verify-tmp/` 与本地 provider 调研均不提交。
6. **不自动操作账号。** 没有自动发布、自动回复、自动采集指标或付费升级。

## 10. 核心目录与模块职责

| 位置 | 职责 |
|---|---|
| `src/contentops/evidence/` | `SourceArtifact`、`ClaimLedger`：一切断言的出处 |
| `src/contentops/content_kernel/` | Bundle 校验 + VIDEO / GRAPHIC_TEXT 两种 handoff |
| `src/contentops/routing/` | 路线（热点 / 主动主题）、账号 DNA、Brief、脚本与设计阶段 |
| `src/contentops/hotspots/` | 15 个源的能力注册表、抓取、去重、质量与排序 |
| `src/contentops/script/` | 文案草稿的生成与拒绝路径 |
| `src/contentops/media/` | 媒体合约、计费门、provider、manifest、QC 归一化、ASR 回检、media-use 适配器 |
| `src/contentops/workflow/` | 有序阶段契约与人工门禁 |
| `src/contentops/easel/` | 固定版本 Easel 的宿主门禁与步骤驱动（不改上游） |
| `src/contentops/platforms/` | 唯一平台注册表 + 交付渠道规格（视频/图文） |
| `src/contentops/publish/` | X 人工发布门禁（没有 `PUBLISHED` 分支） |
| `src/contentops/graphic/` | 人工图文包、卡片、公众号文章（渲染后仍不是批准） |
| `src/contentops/gzh/` | 公众号运行时适配器（`VERIFY_ONLY`） |
| `src/contentops/skills/` | Skill 解析、执行门禁与授权来源 |
| `src/contentops/golden/` | Golden 身份、证据锁、复核与 A/B 变体 |
| `scripts/` | 全部 CLI 入口 + 门禁脚本（`check_*`、`dev_check`） |

## 11. 工程验证、CI 与证据原则

- 本地完整门禁：`python scripts/dev_check.py`（仓库策略、子进程策略、Skill 引用、文档、i18n、文档保鲜、基础测试、`git diff --check`）。
- 测试：没有 pytest；每个 `tests/test_*.py` 是独立脚本，必须在 `.github/workflows/ci.yml` 中具名接入，否则从不运行。2026-12-09：135 个套件、135 个具名 Python CI 步骤。CI 安装 Pillow 与 ffmpeg；缺少可选运行时的套件会 SKIP，绿色运行可能掩盖未覆盖。
- 文档保鲜：每份跟踪文档带验证日期；其映射代码在日期之后有提交即判定过期，由 `scripts/check_doc_freshness.py` 在本地与 CI 校验（规则见 [docs/DOC-SYNC.md](docs/DOC-SYNC.md)）。
- 分支治理：`config/governance/branch-registry.json` 由 `scripts/check_branch_registry.py --today <日期>` 离线校验；`expires` 是复核日期，不是删除期限。
- 回执：QC 回执经 `contentops.qc_canonical` 规范化（逻辑 `project://`/`repo://` 路径、显式 `currency` 与 `graded_target`）；不得提交绝对主机路径。
- 分支保护：必需检查 `Tests (ubuntu-latest)`、`Tests (windows-latest)`、`Repo policy checks`；必须 PR；线性历史；禁止 force push；管理员强制。

## 12. 生态系统与权威文档导航

**跨仓职责：**

- [X-SuperPlay-Strategy](https://github.com/Xander-Xai/X-SuperPlay-Strategy)：双账号内容到创业战略、平台口径与 X SOP 的唯一战略来源。
- [X-SuperPlay-Daily-OS](https://github.com/Xander-Xai/X-SuperPlay-Daily-OS)：日常/每周计划与收件箱。
- [X-SuperPlay-Personal-OS](https://github.com/Xander-Xai/X-SuperPlay-Personal-OS)：生态索引与职责映射。
- [X-SuperPlay-Dev-Workbench](https://github.com/Xander-Xai/X-SuperPlay-Dev-Workbench)：工程方法与 agent 执行契约。
- [X-SuperPlay-AgentGovernance](https://github.com/Xander-Xai/X-SuperPlay-AgentGovernance)：本地文件系统、清理与生命周期治理。

**本仓权威文档：**

| 文档 | 用途 |
|---|---|
| [docs/INDEX.md](docs/INDEX.md) | 导航中心 |
| [docs/CURRENT-STATE.md](docs/CURRENT-STATE.md) | 当前运行状态（唯一当前事实源） |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | 系统边界与组件关系 |
| [docs/PRD.md](docs/PRD.md) | 产品需求 |
| [docs/RUNBOOK.md](docs/RUNBOOK.md) | 真实可执行命令 |
| [docs/TEST-PLAN.md](docs/TEST-PLAN.md) | 测试清单、CI 接线与 L0–L3 验证策略 |
| [docs/QUALITY-STANDARD.md](docs/QUALITY-STANDARD.md) | 质量门控 |
| [docs/PLATFORM-INTEGRATION-STATUS.md](docs/PLATFORM-INTEGRATION-STATUS.md) | 各平台状态（来自注册表） |
| [docs/DEFERRED-WORK.md](docs/DEFERRED-WORK.md) | 已降级/延后的工作及其重启条件 |
| [docs/DOC-SYNC.md](docs/DOC-SYNC.md) | 文档保鲜机制 |
| [docs/UPSTREAM-EASEL.md](docs/UPSTREAM-EASEL.md) | Easel 固定版本策略 |
| [docs/adr/](docs/adr/) | 架构与治理决策记录 |
| [AGENTS.md](AGENTS.md) | AI Agent 执行纪律 |

## 13. 路线、限制与贡献入口

- **开放工作**以 GitHub [Issues](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues) 与 [Pull Requests](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pulls) 为准；本 README 不维护实时数量。
- **当前非目标：** 自动发布到任何平台；评论抓取 / ROI agent；自主数字人产品 / AI 短剧；指标爬取 / 爆款学习；n8n / OpenClaw 全量编排。
- **贡献入口：** [CONTRIBUTING.md](CONTRIBUTING.md)；所有变更经 PR 合入，禁止直接推 `main`。
- **维护者与求助：** 维护者为 Xander-Xai。环境或运行问题先跑 `python scripts/doctor.py`；安全相关问题见 [SECURITY.md](SECURITY.md)；功能与缺陷请开 Issue。

## 附录：Easel 固定版本

| 属性 | 值 |
|---|---|
| 仓库 | https://github.com/ZJU-REAL/Easel |
| Tag | v0.3.0（生产）；v0.2.1（回滚） |
| Commit | `bb3c8ff0463f36c202454d74171682ba6e470cb1` |
| 本地路径 | `.runtime/easel-v030/`；回滚树 `.runtime/easel/` |
| 唯一来源 | `runtime/easel-pins.json`——代码读其 `active` 引擎，不再各自携带 commit |
| 锁文件 | `runtime/easel.lock.json`（由 pins 派生） |
| 升级 | 需要 Founder 批准 + 回归套件；上游 tag 曾被强制替换，身份以 commit + 树摘要为准 |

完整策略见 [docs/UPSTREAM-EASEL.md](docs/UPSTREAM-EASEL.md)。


**双线本地合流验收：** 本地合流供审阅：图文签认写稿保留原路由 Brief，便携预览与回执校对实际字节；视频验收绑定已审成片。不新增生产授权或平台能力。
