---

> 2026-12-22 · 图文七平台均支持双账号，共 14 个计划目标。Owner 确认 X 中文账号 `x-superplay-1024` 对应 `XanderShi_`，英文账号 `x-superplay-future-intelligence` 对应 `Xandersenai`。`x-superplay-english` 仅作 X 兼容别名，按 handle 查询归到 1024。真实验收仍为 `NOT_RUN`，视频双账号另列 `PLANNED`，小红书仅限视频。
translation_of: docs/CURRENT-STATE.md
language: zh-CN
translation_status: synced
---

# 当前状态

[English](CURRENT-STATE.md) | [简体中文](CURRENT-STATE.zh-CN.md)

> 当前运行状态。仅经验证的事实。无展望，无过时声明。
>

> 最后验证：2026-12-22，`main` @ `eaf7af12d878ba06ba26a8786d341cc7bf3c3f69`。第一轮 `#399`–`#403` 与第二轮 `#404`–`#406` 已合并；后续 `#407`（Spec v1.0 与治理注册表收敛）、`#408`（AGENTS.md 开放任务整合触发）、`#409`（在 `platform_audit.py` 集中共享 AI 套话基础列表）与 `#410`（双线图文/视频平台矩阵指南）已合并。七个图文写手共用一份简报、账号锁，旧入口失败即关闭。M1-C/D/E 实账号回读仍为 `NOT_RUN`。注册表保持 1 `INTEGRATED` / 8 `PLANNED`。已跟踪回执不是被忽略的 `_local` 草稿。
>
> 最后验证：2026-12-21，`main` @ `68bfb076ddf1fe7574a10a8e6de295f81dd22c3e`（PR #386 已合并；PR #387 `wechat_article` 切片）。PR #383（`d5aff126`）、PR #385（`aea566ef`，双线架构与 M6 Orca Bot 路线）及 PR #386（`68bfb076`，Spec v0.3 七图文平台基线）已合入；PR #387 合入 `gzh_brief.py`、`gzh_deliver.py`、`src/contentops/graphic/wechat_theme.py`、`wechat_draft.py` 双账号凭据槽位（`WECHAT_1_*` / `WECHAT_2_*`）、走 `process_utils.hidden_run` 的 `codex_imagegen.py`，并将 `tests/test_wechat_theme.py` 接入 CI。`platforms.json` 仍为 9 行（1 `INTEGRATED`、8 `PLANNED`）；无真实付费调用或发布。
> 最后验证：2026-12-19，`main` @ `16b7385970d4c4a2f95aecbcf577b4627ebaed8e` —— PR #282（私有记录与宿主记忆边界、分支登记核对、CURRENT-STATE 同步）已合并；PR #281 已合并为 `4164f6a5`，草稿 PR #279、#280 仍未合并（#354、#355 已作为被整合项关闭）。未运行真实平台；仓库内未记录 #281 与 #282 变更的独立宿主验收。
> 最后验证：2026-12-13，`main` @ `659f453b8fabcdeea95e84c047a8febb365ec0f2`（PR #259「VNext P0 安全收口 + M1 X 日常运营整合」于 2026-12-12T19:39:15Z squash 合并）。受审 head `efc86215ada027a5734eba522ca87cef986af9d2` 的树与合并提交完全一致，三项必需检查全绿。合并后 `main` 的即时运行（49017428555）三项同因失败：squash 提交日期为 2026-12-13，而三份 Tier-1 文档仍停在 2026-12-12 检查点；PR #270 重新核验这三份文档。`scripts/paid_lease.py list` 与 `scripts/x_daily.py status` 已在该树上实跑。本轮未改代码、pin，无付费调用、发布或账号动作；真实 Provider 验证、人工内容审核与真实发布仍为 NOT_RUN；`production_ready` 仍为 false。
> 最后验证：2026-12-13，`integration/m1-p0-20261212` @ `34772ad`（付费请求恢复）。`media/paid_lease.py` 新增 `describe_request`/`list_requests`/`orphan_requests`/`mark_orphan_ambiguous`/`claim_persisted_result`，`scripts/paid_lease.py` 是唯一控制台；原生 T2A 在持久化音频之后才记 SUCCEEDED；H3 在清除私有任务记录之前先迁移租约状态。`tests/test_paid_lease_hardening.py` 为 24 项，`tests/test_minimax_h3.py` 为 116 项。未发生真实付费调用、渲染、发布或账号动作；`production_ready` 仍为 false。
> 最后验证：2026-12-12，`main` @ `0979a9db678c2501c0f12dfe8e0b8c484ba7de5f`（自 2026-12-11 未变），`integration/m1-p0-20261212` @ `aaec7f78282168be7c4667bb7432ee72ebfb82c2` 领先其上：M1 X 日常运营切片已落地——`src/contentops/workflow/x_daily.py` + `scripts/x_daily.py` 提供 `status`/`review`/`package`/`publish`/`metrics`/`discover`，`today_status` 返回队列、候选与缺失输入，发现环节以网络全部禁用为前提复用既有离线热点栈，`draft_post` 绑定 `ContentIntent` 并拒绝为改过的主题复用旧审批，`draft_reply` 仅作建议，长文为 `NOT_SUPPORTED`；`scripts/editorial_workspace.py --x-project` 只读渲染同一状态。P0 其余守卫也已落地：`routing/router.py` 在写入时强制迁移表，并拒绝与自身路由矛盾的已存状态；`copy_review` 要求 schema、具名审阅人、书面意见与 `reviewed_at`，`routing.handoff` 要求非空具名真人；`platforms/delivery_gate.py` 按 blocker 撤销的权限分级（未知代码失败关闭），且仅 `approved` Bundle 能通过 handoff 接缝；被拒派生素材在 derived 短路前判为 `REJECTED`；媒体类型按文件核验（图片嗅探 / ffprobe）；每个证据 beat 写自己的回执；`produce_video`/`m5_production` 对未确认 bookend 失败关闭、尊重 `motion:none`、生产默认 `STRICT`。新增套件：`test_x_daily.py`、`test_paid_lease_hardening.py`。未发生真实付费调用、媒体渲染、发布或账号动作；所有轨道 `production_ready` 仍为 false。

> 最后验证：2026-12-11，`main` @ `0979a9db678c2501c0f12dfe8e0b8c484ba7de5f` —— 本轮以该 main 为基线核验 P0 安全分支；未发生真实付费调用、媒体渲染或发布。

> 最后验证：2026-12-11（P0 安全分支 `fix/p0-security-20261211`，非 `main`）：P0-01..P0-07 已实现并本地验证。`video_deliver dispatch` 执行失败时返回非零；M5 `stage_bundle` 对任何 VIDEO handoff blocker 失败关闭，且 Bundle 必须为 `approved` 才可消费；图文交付 runner 在任何网络/浏览器动作前先授权；视频上传端在消费者侧重新校验交付授权；BillingGuard 读取所请求模型的额度行；跨进程持久化 `PaidRequestLease` 现在覆盖 MiniMax H3、Speech、Image 与原生 T2A 适配器。租约状态为 RESERVED / RUNNING / SUCCEEDED / DEFINITELY_NOT_SUBMITTED / AMBIGUOUS；AMBIGUOUS 创建不会自动重试，底层 H3 HTTP `create_task` 没有 RUNNING 租约时拒绝发送。未发生真实付费调用。本地套件：H3 114、speech 88、image 85、native TTS 13。所有轨道 `production_ready` 仍为 false。

> 最后验证：2026-12-08，`main` @ `a6f2458dab64dfe9d80c9707c9853bd084829787`（#233 纯文档合并；代码事实自 #236 `7afd0c9d6ee5acf5a32a9a045ee696a4378e30ff` 未变；PR #234/#235/#236；#236 修正本地学习回路中 general_interest 原创帖计数）。X V2.0-R1 现为 `main` 当前规则：实验节奏（2 条目标、起始 0–3 区间、Owner 可调整）、默认 text、短帖审核仅限 general_interest、奖励主线原创门禁（需本人输入；人审/URL 不是原创证明）、v2 帖子 schema（v1 文件仍可读取作历史证据，但缺少 originality 块时不可打包）、旧图片记录推断、旧状态别名归一。已合并，未部署；未发布、未操作账号。
> 最后验证：2026-11-27，分支 feat/production-hardening @ `2c7df65939156825f3760dc0d668dd23532295d4`；ops_brief 简报、editorial quick-create/score、copy_quality、DNA 开场收束、pinned source contain 修复（PR #230）。
> 最后验证：2026-11-26，GitHub main @ `3e25d0346061bd4d5fde720bda7e8dc86d641a4e`；#221/#222 已合并，#220/#223 候选待验收。
> 最后验证：2026-11-21，对照 #213 合并后的受保护 `main` @ `ffb87ad96eab6283c773bfd150c81497979b536a`；M5 编排器瘦身和 #199 真实视频交付未完成，未授予发布或人工审核通过。
> 下列带具体日期的 Git 表格仅为历史快照，不代表今天的远程分支数量。
> 最后验证：2026-11-14，GitHub远端只读核对受保护的 `main` @ `515c605`；纯文字/图文及模式审核尚在PR #182中，不声称已经合并或在X发布。
> 本次 X 原创稿可明确选择纯文字（无图片/ALT）或图文（真实1600×900图片及ALT）；泛兴趣采用独立人工审核口径，技术/新闻证据门禁保留。分支变更须以PR CI为验收，不代表真实X平台已发布。
> 当前 main 已包含 X 离线指标分析；本次候选分支新增跨平台本地指标比较与人工选题路由，无真实用户报表上传。
> 以下事实描述 ```main```；已推迟或权利受阻的工作会明确标注。
> “分层状态”表之后的小节是历史里程碑记录，说明某项能力当时如何被证明，
> 不代表当前状态。

## 分层状态（2026-11-12）

| 层 | 状态 |
|---|---|
| M5 证据链、媒体合约、QC、media-use 适配器、Skill 路由/授权 | 已实现 |
| 稳定生产入口（`scripts/make_content.py`、`scripts/production_gates.py`） | 已实现（PR #157）；8 个失败即拒绝的 VIDEO 门禁（`account`、`copy_review`、`evidence_links`、`asset_sufficiency`、`avatar_bookends`、`style_audio`、`runtime_readiness`、`precopy_research`）与 6 个 GRAPHIC_TEXT 门禁（`account`、`copy_review`、`evidence_links`、`asset_rights`、`runtime_readiness`、`precopy_research`）；直接运行 `m5_production.py` / `produce_video.py` 属于诊断路径 |
| 写文案前预研门禁（`src/contentops/workflow/preresearch.py`、`scripts/preresearch.py`） | 已实现（2026-11-12）；五份产物（router 的 intent + 四份文字产物）+ 绑定指纹的人工回执；未签字时 `copy_review.py --approve` 与两条产线的门禁均拒绝；签字后改动产物报 `STALE` |
| 平台注册表（`config/registry/platforms.json`、`src/contentops/platforms/`） | ```main``` 已实现（PR #101，路线由 #141 加入）；9 个 Strategy 平台对应 9 条本地记录，1 条 `INTEGRATED`（`x`），8 条 `PLANNED` |
| 视频交付（`scripts/video_deliver.py`） | 离线已实现：`plan` / `pack` / `status` / `record`；`dispatch` 需要运营授权。仓库内没有任何回执记录过已发布 URL |
| 图文交付 | `platform_delivery.py pack` 离线打包，交接走 `*_deliver.py`。旧批量入口拒绝写入，X 仅限人工交接。 |
| 卡片与文章渲染（`scripts/render_cards.py`、`scripts/render_article.py`） | 已实现（PR #149、#152）；通过固定版本 Easel 的卡片/公众号 Skill 校验并写回执，回执恒为 `production_ready: false` |
| ASR 回检门禁（`scripts/m5_production.py::stage_asr_backcheck`） | 已实现（PR #150）；无 `SILICONFLOW_API_KEY` 时为 `SKIPPED`，覆盖率不达标会阻断人工审核，但从不批准 |
| 录屏入场门（`src/contentops/media/recording_intake.py`、`scripts/ingest_recording.py`） | 已实现（2026-11-16）；按账号 DNA 的 `manual_recording` 策略把手动录屏登记为 `evidence_capable` 素材——`FORBIDDEN` 直接拒绝，`ALLOWED_CROPPED` 缺裁切矩形即阻断——并写回执，回执恒为 `production_ready: false` / `publish_authorized: false`。入场是证据资格，不是发布授权 |
| M5 特征基线（`scripts/m5_characterize.py`） | 已实现（PR #153）；`docs/m5-baseline/m5-characterization-2026-11-10.md` 固定 #140 slice 1 的通过计数 |
| Content Bundle 消费 + 双形式 handoff（`src/contentops/content_kernel/`） | 离线已实现；VIDEO 与 GRAPHIC_TEXT 计划，未发布 |
| Easel 宿主门禁（`src/contentops/easel/`、`scripts/easel_host.py`） | 离线已实现（PR #108）；状态取决于解释器已装的包（见 *Easel 宿主*）；写操作拒绝 |
| 图文人工包（`src/contentops/graphic/`、`scripts/graphic_package.py`） | 离线已实现；停在 `AWAITING_MANUAL_REVIEW`；尚无已交付包 |
| 内容路由、账号 DNA、工作流门禁、Brief/脚本/设计阶段 | S1–S4 已在 ```main```（PR #114、#118）；注册 15 个热点源，其中 1 个 `NATIVE_SEARCH`（GitHub）、14 个 `LIST_ONLY`，并在 #157 对两个账号 DNA 开放；brief→M5 桥已合并，但仍绑定人工批准的 brief |
| X / 公众号轨道 | X 仅人工门禁（#127）；公众号有渲染器、SDK 适配器、工作流运行器与 `DRAFT_ONLY` 草稿路径（#145、#152）；两者都只校验、从不发布，权利未解决（Issue #51、#56）。**小红书的运行时适配器已于 2026-11-09 移除**（`src/contentops/xhs/` 已空，`graphic_workflow.py` 只保留 gzh/x/video）；只剩 `xiaohongshu_video` 注册表记录与交付渠道配置。除 `x` 外每条注册表记录仍为 `PLANNED` |
| Motion 工作流（样片门禁、交接、规范） | ```main``` 已实现（PR #122–#124）；运动区域可从可验证的来源锚点挑选（#142） |
| M5 端到端运行 | ```main``` 上三次真实来源运行（#117、#119），全部 `PENDING_FOUNDER_REVIEW` |
| MiniMax 语音、图片、H3 视频 | 已实现；已验证子集见下文 |
| 生产就绪 | 所有轨道均为 **否** |
| 发布计数 | **0** —— 没有任何交付包持有真实平台 URL |
| 产物根（产物出 checkout） | 已实现（`src/contentops/paths.py`）；`CONTENTOPS_OUTPUT_ROOT` 选择 `<root>/{workspace,deliverables,_tmp}`——实验沙箱、复核后的成品、临时状态。变量未设时三个根与过去完全一致，CI 与每一份已提交收据照常工作。规则见 `docs/FILE-PLACEMENT-POLICY.md` |

## Git

> **Git 状态在下方按 2026-11-12（只读文档同步）重新核验。** 其后的所有小节都是为可追溯性保留的历史快照，均不代表当前状态。

### Git — 2026-12-22

| 项目 | 核验结果 |
|---|---|
| 默认分支 | `main` @ `eaf7af12d878ba06ba26a8786d341cc7bf3c3f69` |
| 第一轮 | `#399`–`#403` 已合并：每平台一个入口、只读日计划、人工回填报告 |
| 第二轮 | `#404` 旧写手失败即关闭；`#405` X 身份隔离；`#406` 交付简报与门禁顺序 |
| 后续 | `#407` Spec v1.0 与治理注册表收敛；`#408` AGENTS.md 开放任务整合触发；`#409` 在 `platform_audit.py` 集中共享 AI 套话基础列表；`#410` 双线图文/视频平台矩阵指南 |
| 边界 | `production_ready` 为 false；发布计数 0；实账号回读 `NOT_RUN`；注册表保持 1 `INTEGRATED` / 8 `PLANNED`。已跟踪回执用逻辑路径。`projects/_local` 仍被忽略 |

### Git — 2026-12-21 于 `main` @ `68bfb076` 验证（PR #386 已合并；PR #387 开放）

| 项目 | 核对状态 |
|---|---|
| 默认分支 | `main` @ `68bfb076ddf1fe7574a10a8e6de295f81dd22c3e` —— PR #385（`aea566ef`，双线架构与 M6 Orca Bot 路线）与 PR #386（`68bfb076`，Spec v0.3 七图文平台基线）已于 2026-12-21 squash 合并；已同步 `origin/main` |
| 候选 PR | PR #387（`feat/wechat-article-pipeline`）：`wechat_article` 统一草稿/主题流水线、双账号凭据槽位、走 `hidden_run` 的 `codex_imagegen.py` 及 `tests/test_wechat_theme.py` 接入 CI |
| 边界 | `platforms.json` 仍为 9 行（1 `INTEGRATED`、8 `PLANNED`）；无真实付费调用或发布；`production_ready` 仍为 false |

### Git — 2026-12-19 于 `main` @ `16b73859` 验证（PR #282 已合并）

| 项目 | 核对状态 |
|---|---|
| 默认分支 | `main` @ `16b7385970d4c4a2f95aecbcf577b4627ebaed8e` —— PR #282 于 2026-12-19T14:06:01Z 从 head `c54449259be7a1addc7584a44d30973dacc6ee4b` squash 合并（树 `399fd607e2848b67bc6bb57a795c0d88c80bcbb4`）；PR #278 合并为 `f633d16b`，PR #281 合并为 `4164f6a5`；只读远端指针与本地 fetch 一致 |
| 必需检查 | `main` CI 运行 [50496728042](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50496728042)（`16b73859`）：`Tests (ubuntu-latest)`、`Tests (windows-latest)`、`Repo policy checks` 全部 SUCCESS（2026-12-19 用 `gh` 核对） |
| 未合并草稿 | [草稿 PR #279](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/279) 与 [草稿 PR #280](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/280) 仍未合并；均不在 `main`。#354、#355 已作为被整合项关闭 |
| 边界 | 未运行真实平台；仓库内未记录 #281 与 #282 变更的独立宿主验收。`production_ready` 仍为 false |

### Git — 2026-12-19 于 `main` @ `f633d16b` 验证（#278；PR #281 已合并；#282 合入前历史快照）

| 项目 | 核对状态 |
|---|---|
| 默认分支 | `main` @ `f633d16bc5d03b873ec28db7f047eeffa1033ac9` —— PR #278 于 2026-12-17T13:44:40Z 合并；PR #281（`fix/262-x-local-closeout-1424416`，统一 X 账号身份与私有经验反馈）于 2026-12-17T03:57:32Z 合并为 `4164f6a5b5776933464e2b862ecd056f078ce49e`；只读远端指针与本地 fetch 一致 |
| 必需检查 | `main` CI 运行 [50067133812](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50067133812)（`f633d16b`）：`Tests (ubuntu-latest)`、`Tests (windows-latest)`、`Repo policy checks` 全部 SUCCESS（2026-12-19 用 `gh` 核对） |
| 候选与未合并草稿 | 整合后的[草稿 PR #282](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/282)（私有记录与宿主记忆边界、已合并条目登记核对、CURRENT-STATE 同步）仍未合并；[草稿 PR #279](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/279) 与 [草稿 PR #280](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/280) 也仍未合并。均不在 `main`。PR #354、#355 已作为被整合项关闭（未合并，分支保留） |
| 边界 | 未运行真实平台；仓库内未记录 #281 账号身份与经验反馈变更的独立宿主验收。`production_ready` 仍为 false |

### Git — 2026-12-17 X 收尾基线与草稿 PR #281 登记（历史快照：合入前）

| 项目 | 核对状态 |
|---|---|
| 默认分支 | `main` @ `19f93bf69861a60d97a2e7294422ff513f9983bd`（#272）；只读远端指针与云端取回基线一致 |
| 范围 | [草稿 PR #281](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/281)登记 `fix/262-x-local-closeout-1424416`，复核日期 2027-01-16；#264、#269（含 #265）仍为既有输入。[三项检查通过](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/49964225486)对应登记前的 `fa2f448`，本次仅治理更新，按新 head 复核。未合入，未运行独立宿主或真实运营。 |

### Git — 2026-12-13 于 `main` @ `659f453` 验证（PR #259 已合并）

| 属性 | 核实值 |
|---|---|
| 默认分支 | `main` @ `659f453b8fabcdeea95e84c047a8febb365ec0f2` —— PR #259 于 2026-12-12T19:39:15Z squash 合并；树与受审 head `efc86215ada027a5734eba522ca87cef986af9d2` 完全一致 |
| 必需检查 | 受审 head `efc8621`：`Tests (ubuntu-latest)`、`Tests (windows-latest)`、`Repo policy checks` 全部 SUCCESS。合并后 `main` 运行 `49017428555`：三项均因同一文档新鲜度日期漂移而 FAIL，已由 PR #270 修复 |
| 运行入口 | `scripts/paid_lease.py list` 报出 AMBIGUOUS 租约；`scripts/x_daily.py status --project projects/x-growth-en` 返回 MANUAL_ONLY 且 `publish_authorized=false`。无付费调用、发布或账号动作 |
| 说明 | 仅离线内部一致性；此行不查询 GitHub |

### Git — 2026-12-13 验证（付费请求恢复）

| 属性 | 核实值 |
|---|---|
| 默认分支 | `34772ad`，位于 `integration/m1-p0-20261212`；该 head 必需检查全绿 |
| 变更范围 | 仅付费请求恢复：租约查询/孤儿/claim/reconcile、原生 T2A 先持久化后成功、H3 标记与状态迁移顺序。无付费调用、渲染、发布或账号动作 |
| 说明 | 仅离线内部一致性；此行不查询 GitHub |

### Git — 2026-12-12 于 `main` @ `0979a9d` 验证（整合分支领先）

| 属性 | 已验证值 |
|---|---|
| 默认分支 | `main` @ `0979a9db678c2501c0f12dfe8e0b8c484ba7de5f` —— 自 2026-12-11 未变（#248 已合并） |
| 核验工作区 | `integration/m1-p0-20261212` @ `aaec7f78282168be7c4667bb7432ee72ebfb82c2`，领先 `main` 19 个提交 |
| 安全边界 | 本轮无真实付费 Provider 调用、媒体渲染、发布或账号操作 |

### Git — 2026-12-11 于 `main` @ `0979a9d` 验证（P0 安全分支基线）

| 属性 | 已验证值 |
|---|---|
| 默认分支 | `main` @ `0979a9db678c2501c0f12dfe8e0b8c484ba7de5f` —— #248 已合并 |
| 核验工作区 | `fix/p0-security-20261211` @ `a79b8eb9d4ceffae1df636efb104e141469e1dc2`，领先 `main` 5 个提交 |
| 安全边界 | 本轮无真实付费 Provider 调用、媒体渲染、发布或账号操作 |

### Git — 2026-12-09 于 `main` @ `3fc3117` 验证（存量收口）

| 属性 | 已验证值 |
|---|---|
| 默认分支 | `main` @ `3fc3117c91d8ee417ba3d05daaa86d4f472916d4` —— #239 #240 #241 #242 #243 #244 已合并 |
| 合并 HEAD SHA | #239 `d6a3f68b46681838ff783cc7dd7d31dd7cb3d040`（FI 30–300 秒）；#240 `1b1eb4f157555c0d7f01153f0a4d3cf95d5c3e52`（评分复盘 + 反馈交接）；#241 `648f79b54f3dbdf81c6d4e5969ac49b418af8a5c`（原生编辑工作台）；#242 `e5ce0cae80ad16657057d5bc6d8310a37cbc1ce6`（原生 16:9 QC + 账号 Schema 派发）；#243 `115d56a3a2da2b69ceb96c6ad96c4782ab7b947e`（双语当前状态快照 + 注册表对账）；#244 `3fc3117c91d8ee417ba3d05daaa86d4f472916d4`（移除公开注册表中的宿主机 worktree 路径） |
| 开放 Issue | 7： #7、#51、#56、#140、#173、#199、#224。#208/#211 按离线 AC 关闭；#215/#226 随合并 PR 关闭 |
| 开放 PR 记录 | #218/#227/#223/#210 已被 #239/#240/#241/#242 替代；#232 建议 descope（并行 harness/模板/导演）；#238 并发多引擎草稿。替代记录关闭待 Owner 批准 |
| 安全边界 | 本轮不声称真实素材、Founder 审核、版权或发布已完成 |

### Git — 2026-12-08 于 `main` 验证（#233 已合并）

| 属性 | 已验证值 |
|---|---|
| 默认分支 | `main` @ `a6f2458dab64dfe9d80c9707c9853bd084829787` —— #233（纯文档接入口径）在 #236 `7afd0c9d` 之后合并 |
| 合并 HEAD SHA | #234 `33309de9a270642e947679c5e81cc47ac537590b` → `760ec2f3bb0283191e33078db40c8cb160b62f95`；#235 `1258038b`（文档记录）；#236 `7afd0c9d`（general_interest 原创帖计数修正）；基线 `a1dd99d27867ccef70821549837313d22c45bb61` |
| 变更 | X V2.0-R1 现为 `main` 当前规则：实验节奏、默认 text、general-interest 短帖审核、奖励主线原创门禁 + v2 schema、旧图片记录推断、旧状态别名归一；#236 修正本地学习回路的原创帖计数 |
| 边界 | 已合并至 `main`；未发布、未操作账号、未部署 |

### Git — 2026-11-27 于 feat/production-hardening 验证（PR #230）

| 属性 | 已验证值 |
|---|---|
| 默认分支 | `2c7df65939156825f3760dc0d668dd23532295d4`（基线 `3711818a521e5fa220b8f27f2a5cda99ece25222`）|
| 改动 | ops_brief 简报、editorial quick-create/score、copy_quality、DNA 开场收束、pinned source contain 修复 |
| 边界 | 只读工具；无发布、账号验收或状态升级 |

### Git — 2026-11-26 #222 合并后核验

| 属性 | 已核验事实 |
|---|---|
| 默认分支 | `3e25d0346061bd4d5fde720bda7e8dc86d641a4e` |
| PR | #221/#222 已合并；#220/#223 为候选 |
| 边界 | 公开 Issue 需求观察已入主线；无真实账号验收或发布授权 |

### Git — 2026-11-26 #221 合并后核验

| 属性 | 已核验事实 |
|---|---|
| 默认分支 | `d0cc70c7b4a0980b369f1922090346eff005a712` |
| PR | #221 已合并；#220/#222/#223 为候选 |
| 边界 | 运营排产、草稿审核、增长诊断已入主线；无真实账号验收或发布授权 |

### Git — 2026-11-26 #219 合并后核验

| 属性 | 已核验事实 |
|---|---|
| 默认分支 | `12f9065d9ccf0f6339bd8b74023b3d0e2d399e1b` |
| PR | #217、#219 已合并；#210、#218、#220 为 Draft |
| 边界 | #220 候选只读离线授权数据导入；无真实账号验证 |

### Git — 2026-11-26 #217 合并后核验

| 属性 | 已核验事实 |
|---|---|
| 默认分支 | `9e5242231222f9ce95b0cc3eab9b1647d866a7d4` |
| PR | #217 已合并；#218、#219 为 Draft，#210 冲突待协调 |
| CI | #217 合并后 main 的 Ubuntu、Windows、Repo policy 全通过；候选分支待完整 CI |
| 安全边界 | 不代表真实媒体、账号验收或发布授权；#216 保持 OPEN |

### Git — 2026-11-26 只读核验

| 属性 | 已核验事实 |
|---|---|
| 默认分支 | `1fc95bbabefae1d86a4840cf43920a48abaf945e` |
| 开放 PR | #210 与 #217，均 Draft；#210 存在冲突 |
| 开放 Issue | 10 个（不含 PR）；#216 保持 OPEN |
| 远程分支 | 7 条（只读快照） |
| 安全边界 | 未证明真实作品发布或账号验收；#217 尚未合并 |

### Git — 2026-11-21 #213 合并后的只读核验

| 属性 | 已核验事实 |
|---|---|
| 默认分支 | `main` @ `ffb87ad96eab6283c773bfd150c81497979b536a`（#213 squash 后，通过只读 GitHub 分支接口确认） |
| 开放 PR | 1 个：#210 Draft（仅 TEST_ONLY 代码合同，真实媒体验收仍未完成） |
| 开放 Issue | 8 个：#7、#51、#56、#140、#173、#199、#208、#211；没有擅自关闭 |
| 远程分支 | 核验时 6 条，尚未创建本治理 PR 分支：受保护主分支、归档分支、#199 Draft、历史 docs/199、#192 与 #194 的被替代特性分支 |
| M5 重构 | #204/#205/#206/#207/#209/#212/#213 均受保护合并；`scripts/m5_production.py` 仍有 2306 行，因此 #140 保持 OPEN |
| 安全边界 | 版权与 Founder 审核仍有阻塞；没有正式生产、发布授权或双账号最终视频验收 |

### Git — 2026-11-21 远程只读核验

| 属性 | 已核验事实 |
|---|---|
| 默认分支 | `main` @ `08d52ce6d6c0bd14471e857b1bed8181d2739fd7`（PR #204 squash 合并后的只读 GitHub 分支接口） |
| 开放 PR | 5 个：#205、#206、#207、#209、#210（Draft，测试失败） |
| 开放 Issue | 8 个：#7、#51、#56、#140、#173、#199、#208、#211；版权阻塞任务保持 OPEN |
| 远程分支 | 12 个，含受保护主分支、明确保留的归档及开发分支；本轮文档修订没有删除分支 |
| CI 范围 | #204 经绿灯检查合并；#205 仍在集成核验，不构成正式视频或发布授权 |

### Git — 2026-11-17 复核（分支 `feat/194-title-card-and-trusted-cache`，PR #195）

| 属性 | 已核验值 |
|---|---|
| 默认分支 | `main` @ `10017c2b74dca40a0d2f0df85c8023ccb01c3566` — PR #191 squash，2026-11-17 只读 `git ls-remote` |
| 受核验工作树 | `feat/194-title-card-and-trusted-cache` @ `d216082`，基线 `10017c2`；领先 `main` 3 个提交 |
| 开放 PR | **2**：#193 — Huashu 六个 DNA 模板（仍开放，未合并、未改动）；#195 — DNA `title_card` + 可信镜头缓存 |
| 分支登记 | `verified_at` 2026-11-17；`feat/194-title-card-and-trusted-cache` 登记为 `active`，复核日期 2026-12-17 |
| 传输 | 2026-11-17 https `git push` 成功，无需 Git Database API 回退 |
| 发布数 | **0** — 未变 |
| 2026-11-17 改动 | 在 `src/contentops/media/animation_backend.py`、`scripts/animation_render.py` 与 `extensions/animation-remotion/src/` 新增 Remotion `title_card` composition 与指纹校验的可信镜头缓存；本文的 Easel/Huashu/生命周期/QC 事实均未变化。 |

### Git — 2026-11-16 复核（分支 `feat/173-easel-m0-pin`，PR #185）

| 属性 | 核验值 |
|---|---|
| 默认分支 | `main` @ `d40980006f5211f13000d6c102079ae43353b96b` —— PR #185 的 squash 提交，2026-11-16 只读 fetch |
| 待复核工作树 | `feat/173-easel-m0-pin` @ `74a5d35`，合并基点 `464ab63d`；领先 22、落后 15 |
| 开放 PR | **1**：#185 —— Easel v0.3.0 作为固定引擎（M0–M2）+ 录屏入场切片（R1） |
| 分支注册表 | `verified_at` 2026-11-16；`feat/173-easel-m0-pin` 登记为 `active`，复核日 2026-12-16 |
| 传输 | 本机代理拒绝 https 的 `git push`（CONNECT 隧道 502）。两份文档/回执提交改经 Git Database API 发布，对象内容一致（树、父提交、消息与作者时刻相同；GitHub 把 committer 时区归一到 UTC），本地分支随后对齐到远端 SHA |
| 发布计数 | **0** —— 未变 |
| 失败后定性 | 回执密钥检查点名十份离线任务回执的 `task_id`。这些 id 由 `contentops/easel/offline_task.py` 本地生成，且回执是哈希链式的，因此把规则收窄到该来源，而不是改写证据 |

本表是 2026-11-16 唯一重读的部分；下方各节保留各自核验时的日期。
### Git — 2026-11-14 复核（远端只读受保护main基线）
| 默认分支 | `main` @ `515c605`，受保护（2026-11-14 GitHub branches/main只读查询） |
| 变更边界 | X 纯文字与图文格式、分题材人工审核仍在PR #182；此快照不表示已经合并或向X发布 |
以下2026-11-13及更早Git快照仅用于历史审计。
### Git — 2026-11-13 复核（远端只读主线基线）
| 默认分支 | `main` @ `98a61f2`，受保护；2026-11-13 从 GitHub 分支接口只读核对 |
| 当前扩展 | X 与跨平台本地分析已合并，人工审核的 Topic 回流已实现；不代表 X 实际发布、奖励资格或用户增长验证 |
下方 2026-11-12 的详细快照保留为历史记录，不把本分支功能记作主线已实现。

### Git — 2026-11-12 复核（只读文档同步）

| 属性 | 核验值 |
|---|---|
| 默认分支 | `main` @ `c1da6dd`（PR #159，治理注册表整理，提交于 2026-11-11 19:56Z），受保护。前序合并：`fed3dd3`（#157 开放全部 15 个热点源）← `1bcb2fb`（#156）← `3358158`（#155）← `bcd5dd1`（#154） |
| 开放 PR | **1**：#158 `docs(test): add isolated overseas channel candidate catalog without runtime registration` —— 仅文档与测试，不做运行时注册 |
| 开放 issue | **4**：#7（EPIC）、#51 / #56（保持开放的权利 DEFERRED 闸门）、#140（M5 阶段拆分；slice 1 由 `e4987fa8` 落地） |
| 远端分支 | **3**：`main`、`archive/minimax-wt-snapshot-20261110`、`feat/overseas-channel-candidates-20261111`（PR #158；注册表状态 `active`，复核日 2026-12-11） |
| 远端 tag | **2**：`archive/converge-a2910c6`、`archive/pr1-pr2-1c127df` —— 未变 |
| 分支保护 | 3 个必需检查（`Tests (ubuntu-latest)`、`Tests (windows-latest)`、`Repo policy checks`）、`strict=true`、`enforce_admins=true`、审批数 0、线性历史、禁 force push、禁删除；仅 squash 合并 |
| 本地 worktree | **1**：仅主工作区 |
| Stash | **0** |
| `main` 上 CI | `CI @ c1da6dd = success`；`CI @ fed3dd3 = success` |
| 本地策略门控 | `check_branch_registry.py --today 2026-11-12` PASS（4 个分支、1 个长期分支、0 个待退役）；`check_untracked_projects.py` 报告 0 个未跟踪项目；本次同步后 `check_governance_ledger.py` PASS |

本轮只改文档：没有触碰任何运行时行为、注册表状态或平台记录。上表的 Git 数据于
2026-11-12 从 GitHub 实时 API 读取（提交头、开放 PR/issue 列表、分支列表、tag 列表、
保护规则对象、工作流运行），本地门控在本机执行。仓库自带的账本检查仍然**只做离线的
内部一致性校验** —— 它不查询 GitHub，也不能当作远端状态的证据。同一轮里还修正了
`docs/PLATFORM-INTEGRATION-STATUS.md`：它此前仍列出一条已不存在的 `xiaohongshu_image`
注册表记录。

### Git — 2026-11-11 复核（治理第 4 轮）

| 属性 | 核验值 |
|---|---|
| 默认分支 | `main` @ `bcd5dd1`（PR #154，2026-11-10 15:32Z squash 合并），受保护 |
| 开放 PR | **0** —— 显式 `state=open` 查询返回 `[]`；最近更新的 100 条 PR 全部关闭 |
| 开放 issue | **4**：#7（EPIC）、#51 / #56（保持开放的权利 DEFERRED 闸门）、#140（M5 拆分路线图；slice 1 由 #153 落地）。#147 已于 2026-11-10 14:52Z 关闭 |
| 远端分支 | **2**：`main` + `archive/minimax-wt-snapshot-20261110`（@`7aef6ae`，2,300 行未提交 Huashu 工作的刻意归档；登记为 `archived`） |
| 远端 tag | **2**：`archive/converge-a2910c6`、`archive/pr1-pr2-1c127df`；本地与远端 SHA 一致 |
| 分支保护 | 3 个必需检查、`strict=true`、`enforce_admins=true`、线性历史、禁 force push、禁删除、必须走 PR、审批数 0；仅 squash 合并，合并后自动删分支 |
| 本地 worktree | **1**：仅主工作区；上一快照中的 `pr2-gzh-articles` 已在 2026-11-10 漂移清理中移除 |
| Stash | **0** —— 上一快照提到的切片前快照已不存在 |
| `main` 上 CI | `CI @ bcd5dd1 = success`；`Easel Upstream Watch @ bcd5dd1 = success` |
| 本地策略门控 | `test-huashu-local-l141dino` 实验目录移入 `projects/_local/` 后 `check_untracked_projects.py` exit=0；`check_branch_registry.py --today 2026-11-11` PASS |

第 4 轮未改变任何运行时行为：修正账本、登记归档分支与本治理分支、清理陈旧本地远程跟踪引用，并新增离线账本一致性检查。该检查**只校验内部一致性**（两份语言镜像与分支注册表之间的 SHA/日期），不查询 GitHub，绝不能当作远端实时状态的验证。#51 / #56 保持 OPEN / DEFERRED；归档分支保留。

### Git — 2026-11-04 历史快照

| 属性 | 值 |
|---|---|
| 默认分支 | ```main``` —— 受保护 |
| ```main``` | `218c91d` |
| 验证时开放 PR | 本次治理 PR #131 创建前为 0 |
| 验证时的分支 | 本地与远程都只有 ```main```；不存在非 ```main``` 分支 |
| Main 保护 | **已保护** — 必需状态检查 + PR + 禁止 force push + 禁止删除 + 线性历史（管理员不强制） |
| 必需检查 | ```Tests (ubuntu-latest)```、```Tests (windows-latest)```、```Repo policy checks``` |
| 分支策略 | Issue 作用域短生命周期分支，Squash 合并，合并后自动删除 |
| 近期合并 | #129/#130 TrendRadar 运行时层级；#127 X 编辑工作流；#125 GZH/XHS 图文适配器；#121 GZH 适配器；#118 S4 阶段；#117/#119 M5 端到端运行 |
| 后果 | ```main``` 是唯一持久分支；已 descope 的工作记录在 [DEFERRED-WORK.zh-CN.md](DEFERRED-WORK.zh-CN.md)，未决问题留在对应 Issue |

## Easel 运行时

| 属性 | 值 |
|---|---|
| 版本 | **v0.3.0（生产）** |
| Commit | ```3fe2d9904c1619281ef57f81d9ee0b7854998399``` |
| 路径 | ```.runtime/easel/``` |
| 获取方式 | Git clone 固定 tag，并以 ```core.autocrlf=false```、```core.eol=lf``` 检出 |
| 验证 | 982/982 blob SHA-1 匹配上游 tree（```scripts/verify_easel_runtime.py```） |
| 复核 | 2026-11-01：982 个文件，缺失 0，不一致 0，多余 0 |
| 换行风险 | Windows 默认 ```core.autocrlf=true``` 的检出会产生 **847 个 blob 不一致**，而 ```resolve_easel.py --offline``` 仍报 ```OK```（它只证明 git HEAD，不证明内容）。必须先验证内容再信任运行时 |
| 实际执行面 | ```skills/openclaw/auto-short-video/scripts/assemble.py```（合成）与 ```skills/shared/scripts/tts.py```（仅 V1 旁白；M5 用 Windows SAPI） |
| 独立交叉校验 | 2026-10-31 对照官方 ```v0.2.1``` Release 归档：982 个文件，缺失 0，不一致 0 |
| 本地多出文件 | 仅 ```outputs/``` 与 ```__pycache__/```；没有任何受跟踪文件与上游不同 |
| 锁文件 | ```runtime/easel.lock.json``` |
| 来源记录 | ```runtime/easel-runtime.json``` |
| 上游稳定版 | v0.3.0（2026-10-12）—— **已于 2026-11-15 采用为生产固定版本**（Skill 从 ```skills/openclaw/``` 迁至 ```skills/builtin/```，```assemble.py``` 变更，且上游强制替换过该 tag；因此身份以 `runtime/easel-pins.json` 中的 commit + 树摘要为准） |

## TrendRadar 运行时（2026-11-04）

| 属性 | 值 |
|---|---|
| 版本 | v6.11.0 |
| Commit | `ceabb027fe9bbdafec59dbbfa12cb46c2ba256ce` |
| 仓库 | `https://github.com/sansan0/TrendRadar` |
| 路径 | `.runtime/trendradar/v6.11.0/`（被 gitignore，位于仓库之外） |
| 获取方式 | git clone，保留完整 `.git` 元数据，检出固定 tag |
| 验证 | 2026-11-04：源码树与 tag `v6.11.0` 的新 shallow clone 逐字节 diff —— 除下方本地 config 差异外完全一致 |
| 本地 config 差异 | `config/config.yaml`：通知、AI 分析、AI 翻译、HTML 报告全部关闭（保留 `config.yaml.orig`）；该部署只做无 API 的纯抓取，产出供 hotspots adapter 读取 |
| 消费方 | `src/contentops/hotspots/adapters.py`（`TrendRadarSqliteAdapter`，只读）与 `scripts/router_schedule.py`（通过自带 `.venv` 驱动 `python -m trendradar`） |
| 运行验证 | 2026-11-04：从新位置真实爬取一次，exit 0，70.8 s，写出 `output/news/2026-11-04.db`（255 行），adapter 读取正常 |
| 锁文件 | `runtime/trendradar.lock.json` |
| 已知缺陷 | TrendRadar 自身 CLI 在 GBK 控制台打印 emoji 时会崩溃；`router_schedule._crawl` 始终注入 `PYTHONUTF8=1`，调度路径不受影响 |
| 升级口径 | 不要自动升级（pin 注记）；SQLite adapter 是按 v6.11.0 的 schema 写的 —— 采用新 tag 前必须重新验证 |
| 合入于 | PR #129 |

## Easel 宿主（2026-11-02）

Owner 已决定把完整 Easel 系统作为生产底座（ADR-016）。本节只记录实际运行过的内容；
工作台/Agent 面尚未成为已验证集成。

| 属性 | 值 |
|---|---|
| 入口 | `scripts/easel_host.py status` / `serve`（加 `--workbench` 指向工作台实例） |
| 本机 `status` 结果 | **`HOST_BLOCKED`** —— `HOST_DEPENDENCY_MISSING:sse_starlette`；工作台候选还要求存在可信前端构建清单 |
| 检查的依赖集 | `fastapi`、`uvicorn`、`pydantic`、`sse_starlette`（`HOST_IMPORT_MODULES`）。早先只查前两个，会为「导入即失败」的宿主报告 `HOST_READY`——2026-11-12 修复 |
| 报告的固定版本 | v0.3.0 / `bb3c8ff` |
| 此 worktree 的 runtime 安装状态 | `python scripts/resolve_easel.py --offline` → `BLOCKED: no Easel runtime found`；独立主工作区仍可解析其固定 commit 下的 `.runtime/easel` |
| 运行时字节 | `status --verify-bytes` → `VERIFIED`，982/982 blob（2026-11-02 实测）；`serve` 总是执行该比对 |
| 监听 | 仅 `127.0.0.1` |
| 方法 | `GET`、`HEAD`、`OPTIONS` |
| Scope | `lifespan` 放行；websocket scope 在到达上游前关闭 |
| 写操作 | 在到达上游前拒绝：发布、登录、凭据、设置、环境安装、删除 |
| 门禁测试 | `python tests/test_easel_host_guard.py` — 23/23 |
| 宿主权限 | 不拥有批准、发布、Provider 花费或账号 |
| 未做的事 | 本次核查没有启动或停止宿主、登录账号或发布。回环端口 7899 仍由预存工作台进程监听（PID 71960，父 PID 46704，父进程路径 `D:\Projects\Easel-Workbench\.venv\Scripts\python.exe`；命令 `scripts/easel_host.py serve --workbench --port 7899`，2026-11-12 启动）；没有重启该进程，也未把它作为当前代码的验证证据 |

### Easel 工作台（2026-11-12）

Owner 2026-11-12 的决定是：Easel 是可调优的**成熟底座**，不只是被调用的库。那需要一个
可运行实例，而 `.runtime/easel` 不是（它从没有过前端构建、OpenClaw profile 或账号画像）。

| 属性 | 值 |
|---|---|
| 实例 | 现有 `D:\Projects\Easel-Workbench` 仍是无 Git 元数据的解压源码树。另在批准位置 `D:\Projects\_worktrees\easel-v030-rebuild-20261113` 按固定 commit 归档重建了一个干净候选，并应用仓库自有 overlay 和 DNA 画像。该候选也无 Git 元数据；完整 commit 与仓库自有 overlay 源构成版本记录 |
| 上游版本 | **v0.3.0**，commit `bb3c8ff0463f36c202454d74171682ba6e470cb1`（2026-10-12） |
| skill 布局 | v0.3.0 把所有 skill 从 `skills/openclaw/` 移到 `skills/builtin/`（114 个，同一批） |
| 基线证明 | 干净重建时上游基线 **1071/1071 blob 匹配**且无额外路径。API 返回 HTTP 403 后，严格 codeload 回退独立重算出记录的上游树摘要和许可证。候选中仍有一个本轮额外文件 `.isolated-host-env/localappdata/GitHub CLI/device-id`；未读取内容。用户已授权删除，但自动审查再次以 `blocked by policy` 拒绝，因此候选仍为 `MISMATCH` |
| 调优层 | 2 个 skill 覆盖文件 + 2 个账号画像目录（共 14 个已安装文件），记录在 `runtime/easel-workbench-overlay.json`，含 sha256；skill 源文件现存于 `extensions/easel-workbench/` 并由验证器核对摘要。清单另存由当前账号 DNA 生成的画像目标摘要，避免把陈旧安装字节当作重建目标。benchmark 原始逐字稿/复核笔记未入库，相关历史案例仍非已验证证据 |
| 画像 | 现有 `D:\Projects\Easel-Workbench` 两个账号快照仍为 `STALE`：12 个原始文件都与当前 DNA 投影不同；每个账号有五个仅 CRLF/LF 换行不同，`style.md` 另有内容漂移。没有覆盖旧快照。批准重建的候选从 DNA 生成了全部 12 个文件；`verify_easel_runtime.py --overlay --generated-profiles` 报告 `VERIFIED`，摘要不匹配为 0，无链接路径 |
| 宿主 | 仓库环境 Python 仍报告 `HOST_BLOCKED:HOST_DEPENDENCY_MISSING:sse_starlette`。批准候选的 Python 3.13.15 venv 前端为 `VERIFIED`；六项宿主依赖的 `pip check` 通过，完整媒体／运行时依赖仍未安装。此前 `--workbench` 宿主曾通过 `Start-Process -Environment` 启动并提供离线 ContentOps 路由；因未指定变量会继承父进程环境，该进程凭据隔离 **NOT_ESTABLISHED**。验证器匿名直连 HTTPS 且不运行 CLI／读取代理配置；API 403 后，严格 codeload 回退独立匹配上游树摘要及许可证。候选 composer gate 随后因一个额外临时文件失败关闭。用户授权删除该精确文件，但自动审查再次以 `blocked by policy` 拒绝；未读其内容，候选仍为 `MISMATCH`，没有 workbench 宿主提供服务。另以精确环境 allowlist 运行 `--offline-tasks-only`，在 `127.0.0.1:7861` 成功完成画像选择、无效账户排除、草稿和回执读回，任务 `576893e4-1518-42b4-a0cf-d95150eca4a3`，随后停止；该模式不导入 Easel，也不访问 GitHub。没有调用模型/Gateway 路由，也未输出凭据值 |
| 前端完整性 | `npm ci --registry=https://registry.npmjs.org/` 安装 31 个包；lock SHA-256 保持 `23f33fcd5d606b6ffdd077ad7d35a231cdb6034d4f25622944dd0ea4672ea889`。`npm run build` 使用 Node `v24.16.0`／npm `11.13.0` 成功。`runtime/easel-workbench-frontend-build.json` 将 commit `bb3c8ff0463f36c202454d74171682ba6e470cb1`、锁文件、工具链绑定到全部 5 个 dist 文件；树 SHA-256 为 `8ab3d814f2e8c8acf807c61c98a180b4a89fa6af65d8f88a9b4607b55944e5c1`。主 JS chunk 为 515.78 kB，Vite 发出了超过 500 kB 的提示 |
| 离线任务 API | `/contentops/offline-task` 面板、固定 schema 的项目任务提交及绑定回执／草稿读取；`serve --offline-tasks-only` 只运行 ContentOps ASGI 适配器，不导入 Easel，默认端口 7862。执行器只写入 `OFFLINE_DRAFT_ONLY` 框架，stdin JSON CLI 仍可用。18 项 API／执行器契约测试通过，覆盖 HTML 注入拒绝、overlay/dist 损坏时降级、不完整账号排除和画像投影器失败阻断；HTTP 验收任务 `c6554e6e-06fd-4e52-a2b6-a5f58f888627` 与精确 allowlist 下第二次验收 `576893e4-1518-42b4-a0cf-d95150eca4a3` 均选择 `x-superplay-1024` 并读回回执／草稿，`production_ready=false`、`publish_authorized=false`、`human_review=PENDING`。第二份回执在 `projects/easel-isolated-env-check-20261113/receipts/`。回执 overlay 为 `PRESENT_UNVERIFIED`、前端构建为 `VERIFIED`；离线执行器不调用上游 verifier，因此该状态不证明实时校验源码树。没有调用 Agent／模型/Gateway |
| 生产引擎 | **v0.3.0**（2026-11-15 切换）。v0.2.1 保留为回滚树：`python scripts/easel_engine.py switch v0.2.1`；历史回执仍锚在 v0.2.1 上，回执里现在带 `easel.engine_id` 区分 |
| 未完成 | 第二个干净环境的重建尚未执行。浏览器 UI E2E 仍为 **NOT_RUN**：computer-use 浏览器宿主不可用，执行审查拒绝启动本机无头 Chrome 截图（`blocked by policy`）；没有浏览器渲染或截图证据。离线框架回执不是真实 Agent 结果。此前 workbench 服务进程凭据隔离仍为 **NOT_ESTABLISHED**。现在 codeload 回退已校验 upstream 树摘要，但候选额外文件仍在；删除虽经用户授权，执行审查仍以 `blocked by policy` 拒绝，未读其内容，candidate composer gate 因此未放行。精确 allowlist `--offline-tasks-only` 已完成离线画像／草稿／回执流程并停止。没有输出凭据，也未调用模型/Gateway。此前某次 `--workbench` 启动曾通过 `gh api` 查询 GitHub 上游树，其认证来源未检查。Windows 未发现 OpenClaw/Gateway 服务；WSL `Ubuntu-22.04` 有通用 Node v20.20.2 进程，路径 `/home/dev/.nvm/versions/node/v20.20.2/bin/node`、工作目录 `/home/dev/.hermes`，未读取命令行或环境。18789／37289 无监听。Docker CLI 存在但 Engine 不可用。Gateway 版本／路径未建立，未调用 CLI。源码审查发现 `easel doctor` 会调用 `read_settings(PROJECT_ROOT / ".env")` 且 `_env_key_valid` 会读 `.env`，因此未运行 doctor。没有主动读取 `.env` 或浏览器认证文件。Agent 隔离和真实 Agent 回执未验证。 |
| 契约验证（2026-11-13） | Host guard 27/27；overlay／画像／来源 44/44；重建／归档安全 5/5；离线 API／任务 18/18；skill router 29/29；skill doctor 12 项（1 项环境相关跳过）；agent driver 29/29；production gates 30/30；图文工作流 14/14；文章渲染器 36/36；卡片渲染器 19/19（当前 worktree 无 `.runtime/easel`，可选实时渲染跳过）；M5 evidence 22/22；双格式 Bundle 14/14；M5 handoff 6/6。Verifier 覆盖匿名直连 HTTPS、不用代理、绑定精确 commit 的 codeload 归档回退、Git blob 树摘要匹配、归档穿越／链接／成员数／展开大小限制、annotated tag 剥离、重定向拒绝及畸形响应失败关闭。Overlay 测试拒绝链接记录、基线文件、前端构建输入、不安全仓库源、源文件摘要漂移及生成画像摘要漂移；校验器不会跟随链接读取。Account-DNA 套件有 3 项失败，原因是 `C:\Users\Administrator\.agents\skills` 缺少共享 skill `b-roll-finder`；未修改外部共享 skill 目录。 |

### Easel v0.3.0 里程碑状态（2026-11-13）

| 里程碑 | 状态与证据 |
|---|---|
| 固定源码身份与 overlay 输入 | **PASS** —— 已记录并验证 commit、Apache-2.0 许可、全树摘要和仓库自有 skill 源文件 |
| 单次干净源码重建与重新生成画像 | **PASS** —— 在批准目录 `D:\Projects\_worktrees\easel-v030-rebuild-20261113` 重建；固定树 1071/1071、14 个 overlay 和 12 个画像摘要均通过 |
| 前端依赖安装与构建 | **PASS** —— 官方 registry、31 个包；Node/npm 固定版本；构建回执复核全部 5 个 dist 文件 |
| 第二个干净环境重建 | **NOT_RUN** |
| 工作台只读基线 | **BLOCKED** —— 干净重建时 1071/1071 基线匹配；当前精确 allowlist 复核检测到一个本轮产生的额外临时文件，verifier 因此拒绝启动 |
| 跟踪 Issue／PR | **Issue #173 OPEN** —— 验收标准涵盖固定版本重建、账号画像交接、受限任务回执、真实模型任务的单独授权和有门禁的生产迁移；当前未找到关联 PR |
| 离线任务/API 契约 | **PASS** —— API／执行器测试 18/18，并通过 localhost HTTP 提交／读回 `OFFLINE_DRAFT_ONLY` 回执；浏览器 UI E2E 为 **NOT_RUN** |
| 真实画像上下文 | **PARTIAL / NOT_VERIFIED** —— 源码显示 Direct API 会内联 `load_profile_text(persona)`；OpenClaw Gateway／CLI 路径只发送画像前缀，要求 Agent 从其 workspace 读取 `profiles/<name>`。隔离工作台的画像目录是否为 Agent 实际 workspace 尚未验证；没有调用 Gateway／Agent |
| 真实 Agent 与 gateway 隔离 | **BLOCKED** —— gateway 版本／路径和系统级隔离尚未验证；未获真实任务授权 |
| v0.3.0 生产切换 | **RUN（2026-11-15）** —— `projects/m5-easel-pin` 用 v0.3.0 重出片，QC PASS，产物 sha256 `07ff16dd…` 与 v0.2.1 逐字节相同；回切演练 v0.3.0→v0.2.1→v0.3.0 三次全部通过。人工审看与 Founder 批准仍待完成 |
| 人工／Founder 审核 | **NOT_RUN** |

核验期间 computer-use 浏览器宿主不可用。隔离服务已经启动并停止；只调用 localhost API 路由，浏览器渲染与交互仍未验证。

### Easel v0.3.0 生产兼容性审计（2026-11-13）

以下为只读源码比较，不代表运行时或渲染验收。

| 检查项 | 结果 |
|---|---|
| Skill 目录名 | v0.2.1 的 `skills/openclaw` 和 v0.3.0 的 `skills/builtin` 均有 114 个目录，名称集合完全相同 |
| 关键文件相同 | `auto-short-video/scripts/assemble.py`、`skills/shared/scripts/tts.py`、`skills/shared/scripts/render_card.py`、`card-design/scripts/card_audit.py`、`gzh-design/scripts/{validate_gzh_html,wrap_preview}.py` 的 SHA-256 一致 |
| Skill 指引变化 | `auto-short-video/SKILL.md` 将合成器示例路径从 `skills/openclaw` 改为 `skills/builtin`；`tts-voiceover/SKILL.md` 更新共享脚本路径。对比的 `auto-subtitle/SKILL.md` 字节完全相同 |
| ContentOps 路径耦合 | 合成、卡片审计、文章校验及技能发现现支持两个 skill 根目录；生产 pin 仍通过 v0.2.1 resolver 选择。`assemble_easel.py`、`render_cards.py` 和 `render_article.py` 都提供独立的 `--workbench-runtime` 开关，经共享 resolver 验证上游树、overlay 源文件和生成画像后才返回 v0.3。`m5_production` 仍走生产 resolver，并记录实际合成器路径 |
| v0.3 工作台路由差异 | 新增的设置、gateway 重启、本地 Agent／模型选择和制品归档 API 仍被默认拒绝宿主封锁。新增回归覆盖代表性 v0.3 路由；API 守卫测试不等于 Agent／工具隔离证明 |
| 依赖差异 | v0.3.0 声明 `requests>=2.32,<3` 及完整运行时／媒体依赖。候选副本只安装有限的宿主／导入环境；未安装全部上游依赖，也未执行 `pip check` |
| 迁移结论 | 路径兼容之外，切换本身已完成并留下回执（`runtime/easel-engine-switch.json`）；产物逐字节等同，因此切换没有改变输出。工作台接管（M2）与发布分级（M4）仍未开始 |
| 证据边界 | 哈希相同与源码审阅不能证明 Windows 执行、字幕／音频正确、golden render 等价、QC、回执或人工批准；这些仍是迁移前置条件 |

抽查文件 SHA-256：合成器 `08359a03f4fd40101aef7dfc8b7f58183d735827756815e7b3d2f63d0087470b`、共享 TTS `8f55b95a3b1f125960766f0dc9cbcf07d46c67856a2fb02bfd6245e218e88cbd`、卡片渲染 `fcc5d0d7a877bded9e056a8faea2ce487d35231de07f6b0407d22eec81eb83ac`、卡片审计 `7c80025120cfce0e41e1645717d0e56a961f858981aaf6f982332b231b524ccb`、公众号校验 `de21aa3decac10c6ef89040bdc4e19930dbed33d6ccf7bc963b744c53da01185`、换行预览 `3f3c4d48a7fd2e6781d5d831d9221122ac2df0983d4d2a6665dd903e72cc95c1`。

## coding agent 驱动（2026-11-02）

| 属性 | 值 |
|---|---|
| 入口 | `scripts/agent_drive.py status` / `plan` / `run` |
| 本机宿主 | `claude`、`codex`、`opencode` —— 均存在（ADR-017） |
| VIDEO 步骤 | `host-status` → `produce-video` → `qc-video` → `human-review`（`HUMAN_ONLY`） |
| GRAPHIC_TEXT 步骤 | `host-status` → `produce-graphic` → `human-review`（`HUMAN_ONLY`） |
| 权限 | 无发布、凭据、安装或批准步骤；驱动方请求 `human-review` 会被拒绝 |
| 执行 | argv 固定，必须显式 `--execute`；每次执行写 `receipts/agent-driver-<step>.json` |
| 宿主依赖 | 无 —— `host-status` 是只读步骤，不是依赖 |
| QC 绑定 | `qc-video` 执行 `qc_video.py --video <slug>.mp4`，并要求 `receipts/qc-report-<slug>.json`；该回执必须声明 `graded_target: project://final/<slug>.mp4`，且成片仍然存在 |
| QC 判定 | `FAIL`、非当前回执、针对另一个成片的回执、成片已不存在的回执，都不能算完成 |
| 测试 | 较早一次运行：`python tests/test_agent_driver.py` —— 29/29；该结果早于后续 driver 修改，不能验证新改动。 |

## 内容路由与 brief 桥接（2026-11-04）

| 属性 | 值 |
|---|---|
| 入口 | `HOTSPOT_DISCOVERY`（账号 DNA 规划并排序来源）或 `USER_TOPIC`（用户给的主题不会被替换）；入口 `scripts/router_e2e.py` |
| 来源 | 只有 GitHub search 是服务端查询；13 个列表型来源（GitHub Trending、知乎、微博、掘金、V2EX、36氪、Hacker News、Product Hunt、IT之家、抖音、哔哩哔哩、百度、Solidot）在本地读取后过滤；本地 TrendRadar 数据库只读。不在账号 allowlist 上的来源不会被联系 |
| 账号 DNA | `config/accounts/x-superplay-1024.json` 与 `x-superplay-future-intelligence.json`；每个关键词都注明取自 DNA 的哪个字段，`scripts/check_account_dna.py` 会让无法解析的引用失败 |
| 选题 | 候选列表只是提案；状态机没有从 `CANDIDATES_READY` 绕过人直接出 brief 的边（`select` → `approve`） |
| 草稿 | `scripts/brief_script.py` 只从已采集、已哈希的材料写 `script/lines.json`、`claim-map.json`、`storyboard.json`、`master.md`；材料不足是 `DRAFT_CONTENT_INSUFFICIENT`，绝不用转场填充 |
| 桥接 | `scripts/brief_to_m5.py` 把已批准草稿转成 `script/script.json`、`script/claims.json` 与 `sources/source-refs.json`；每个 placement 必须有已登记素材，每条事实 claim 必须有明确权限，且引文必须真的出现在已保存文档中 |
| 文案门 | M5 拒绝 final copy 未审或已失效的 brief 驱动项目（`00_brief/brief.json`）；没有 brief 的历史样例保持原路径 |
| 调度 | `scripts/router_schedule.py run` / `status`；`scripts/router_observe.py --report --days 7`；抓取目录默认指向已固定的 TrendRadar 运行时（`.runtime/trendradar/v6.11.0/`），可用 `TRENDRADAR_HOME` 或 `--trendradar-db` 覆盖 |
| 测试 | `test_content_router.py`（61）、`test_hotspot_sources.py`（51）、`test_account_dna.py`（干净检出下 23）、`test_account_discovery.py`（23）、`test_script_draft.py`（13）、`test_source_quality.py`（16）、`test_account_route.py`（12）、`test_brief_to_m5.py`（10） |
| 权限 | 对发布、provider 花费、批准或凭据均无权限；测试不联系任何真实来源 |
| 未完成 | 没有真实 A/B 样片、没有采集、没有旁白、没有渲染（该层本身已在 #114 合并） |

## 实测真实素材时长门（2026-11-04）

| 属性 | 值 |
|---|---|
| 入口 | `qc_video.py` → `src/contentops/media/real_source_duration.py` |
| 测量 | 真实可见秒数的并集 / 渲染文件的实际时长；每个镜头的区间就是它自己的时长，重叠区间只计一次 |
| 计入真实 | 录制、截图、文档、日志及 `claim_coverage.CAPTURE_SPELLINGS` 中的其他采集写法 |
| 不计入 | 图解、标题卡、生成图片/视频、动效渲染、图库素材，以及任何未知类型 |
| 拒绝 | 缺少成片时长、镜头时长、镜头来源或真实镜头的权利记录时为 `BLOCKED`，绝不静默从分母中排除 |
| 严重度 | 声明了 `account_slug` 的项目（A/B）为 `FAIL`；早于该规则的历史样例为 `WARN` |
| 历史项 | 镜头数 `real_source_ratio` 仅保留为诊断 |
| 测试 | `python tests/test_real_source_duration.py` —— 13 项 |
| 未完成 | 还没有真实 A/B 成片可测；样例分镜没有逐镜头时长，按设计报告 `BLOCKED`/`WARN` |

## 公众号工作流适配器（2026-11-04）

| 属性 | 值 |
|---|---|
| 入口 | `python scripts/gzh_runtime.py status` / `verify` / `plan`；包 `src/contentops/gzh/` |
| 运行时 | 安装在本仓库之外的公众号工作流根目录，由 `CONTENTOPS_GZH_ROOT` 或 `--root` 指定 |
| 信任 | `runtime/gzh-runtime.lock.json` 记录身份（`gzh-thinktank` / `thinktank` / `wechat_article`）、合同文件哈希与权利状态；每个记录字节都会重新哈希校验 |
| 拒绝 | `MISSING_RUNTIME`、`LOCK_MISSING`、`ROOT_INSIDE_REPO`、`HASH_DRIFT`、`IDENTITY_MISMATCH`、`LOCK_PATH_ILLEGAL`、`CONTRACT_INCOMPLETE` |
| 权限 | 无：`execution_authorized` 与 `publish_authorized` 恒为 false；`plan` 只描述操作，从不执行 |
| 权利 | `UNRESOLVED`（Issue #56）：vendor 树不在此仓库再分发；即使文件全部校验通过，`production_ready` 仍为 false |
| 注册表 | `wechat_official_account` 保持 `PLANNED`：没有草稿、发布路径或真实本地运行 |
| 测试 | `python tests/test_gzh_runtime.py` —— 12 项，基于合成根目录 |
| 未完成 | 尚未生产任何公众号文章；没有草稿、发布、指标或真实工作区运行 |

## Bundle 与双线 handoff（2026-11-02）

| 属性 | 值 |
|---|---|
| 入口 | `scripts/bundle_handoff.py`、`src/contentops/content_kernel/handoff.py` |
| 形式 | `VIDEO`（`contentops.copy-to-video/v1`）、`GRAPHIC_TEXT`（`contentops.copy-to-graphic/v1`） |
| 测试 | `tests/test_bundle_two_formats.py` 14/14；`tests/test_graphic_workflow.py` 14/14；`tests/test_m5_bundle_handoff.py` 5/5 |
| Bundle 绑定 | 每个 handoff 记录 `bundle_path`、`bundle_scope` 与 `bundle_sha256`；两条线的构建步骤重新读取 Bundle，`BUNDLE_CHANGED` / `HANDOFF_UNBOUND` 拒绝 |
| 审核绑定 | 视频 `human-review.json` 记录 Bundle 摘要；Bundle 变更会以 `review_revoked_reason: BUNDLE_CHANGED` 撤销已写审核 |
| 宿主能力 | handoff 只接受 `UNVERIFIED`；调用方不能用字符串自我提升 |
| 视频接线 | `project.yaml` 的 `content_bundle` → `stage_bundle` 在 sources 之前写 `receipts/bundle-handoff-video.json` |
| 图文包 | `scripts/graphic_package.py` 写 `receipts/graphic-package.json` + `graphic-preview.md`，状态 `AWAITING_MANUAL_REVIEW` |
| 真实双线样例 | `projects/bundle-dual-line/` —— 同一 Bundle 产出 `bundle-dual-line-video` MP4（22.47 s，1080x1920，h264+AAC，QC `WARN`，`PENDING_FOUNDER_REVIEW`）与 `bundle-dual-line-graphic` 人工包（`AWAITING_MANUAL_REVIEW`） |
| 样例 Provider/网络 | 无；Windows SAPI 旁白 + 固定 Easel 合成；图文包未渲染、未建草稿 |
| 发布 | 未实现；每个 handoff/包都携带 `publish_authorized: false` |

## 流水线

两个入口共享固定版本的 Easel 合成器。两者都不发布。

| 属性 | `run_v1.py`（V1） | `m5_production.py`（M5） |
|---|---|---|
| 输入 | 人工编写的 `storyboard.json` + `master.md` | `project.yaml` 的 `source_refs` + 声明 |
| 旁白 | edge-tts（`zh-CN-YunxiNeural`） | Windows SAPI，离线 |
| 语音质量 | `edge_tts_fallback` —— 非生产级 | `windows_sapi_offline` —— 非生产级 |
| 合成失败 | V1 保留 `BLOCKED`，不再把失败的合成标记为待人工审核；此改动尚未运行或测试。 | M5 使用独立阶段门禁。 |
| 证据层 | 无 | `SourceArtifact` + `ClaimLedger` |
| 合成 | 通过 `assemble_easel.run` 调用固定版本 Easel `assemble.py` | 同上 |
| 字幕处理 | `assemble_easel` 移除后运行上游，再单独烧录 | 按旁白时间轴烧录 |
| 生产就绪 | **否** | **否** —— `PENDING_FOUNDER_REVIEW` |

诊断引擎：`python scripts/run_v1.py <project> --engine fallback`
（仅 ffmpeg，永不生产，永不报告 `production_ready: true`）。

## 交付层（2026-11-12）

流水线的出口。它只打包并交接，从不发布；仓库内没有任何交付回执记录过平台 URL。

| 属性 | 值 |
|---|---|
| 视频入口 | `scripts/video_deliver.py` —— `plan` / `pack` / `status` / `dispatch` / `login` / `check` / `record` |
| 视频交付包 | 每个平台一套 `06_delivery/`：标题按该平台限制调整（原文保留）、机械裁帧生成的封面并标注为裁帧、以及回执 |
| 上传器结果 | exit 0 记为 `UPLOADER_EXIT_0`，永远不算发布声明；只有 `record` 能写入人真正看到的 URL |
| 图文入口 | `platform_delivery.py pack` 离线打包，交接走 `*_deliver.py`。旧批量入口拒绝写入，X 仅限人工交接。 |
| 图文渠道 | `config/platforms/graphic-platforms.yaml`：`wechat_article`、`zhihu`、`csdn`、`x`、`juejin`、`toutiao`、`weibo`。`xiaohongshu_image` 位于 `excluded` —— 该平台整体归 VIDEO 线（2026-11-09 运营指令） |
| 外部工具 | `wechatsync` CLI 与浏览器桥接位于被 gitignore 的 `.runtime/` 树，经进程边界调用，绝不导入 Apache-2.0 源码树 |
| 草稿而非发布 | 每次图文调用只创建平台草稿。`multichannel` 没有 `PUBLISHED` 分支，缺少完整校验的授权时 `publish` 直接抛出 |
| 权限 | 对发布、账号登录、指标或注册表状态均无权限；任何一次交付都不会提升 `platforms.json` 的记录状态 |
| 本仓库结果 | `projects/` 下 **0** 条交付回执；上表发布计数仍为 0 |
| 测试 | `test_delivery_gate.py`、`test_video_platforms.py`、`test_platform_registry.py`、`test_platform_status_sync.py`、`test_workflow_contract.py` —— 全部离线 |

## 卡片与公众号文章渲染（2026-11-12）

| 属性 | 值 |
|---|---|
| 卡片渲染 | `scripts/render_cards.py` → 固定版本 `render_card.py` 与 `card_audit.py`（密度审计）；写 `receipts/card-render.json`；卡片被阻断或审计失败时退出码 4 |
| 文章渲染 | `scripts/render_article.py` → 固定版本 `validate_gzh_html.py` 与 `wrap_preview.py`；写 `receipts/gzh-article.json` |
| 解释器 | `CONTENTOPS_CARD_PYTHON` / `CONTENTOPS_PYTHON`，卡片另需 `PLAYWRIGHT_BROWSERS_PATH`；不扫描、不猜测解释器 |
| 样例 | `projects/gzh-qc-gap/` —— 真实文章输入，保持 `BLOCKED`、`validation: NOT_RUN`，未生成预览 |
| 判定 | PASS 不等于批准：两份回执都保持 `production_ready: false` 与 `publish_authorized: false` |
| 权利 | 上游 `gzh-design` 目录为 AGPL-3.0，本仓库不再分发；`runtime/gzh-runtime.lock.json` 仍为 `UNRESOLVED` |
| 测试 | `test_render_cards.py`、`test_render_articles.py` —— 密闭测试 |

## M5 证据优先生产链（Issue #6）—— 已实现 2026-10-31

| 属性 | 值 |
|---|---|
| 入口 | ```python scripts/m5_production.py projects/<slug>``` |
| 证据层 | ```src/contentops/evidence/``` — ```SourceArtifact```、```ClaimLedger``` |
| 阶段 | 来源 → 素材 → 声明 → 脚本 → 旁白 → 字幕 → 分镜 → 合成 → QC → 评审 |
| 首次运行 | ```projects/m5-easel-pin``` — 4 个来源、4 条声明、3 个已声明素材、7 行文案 |
| 旁白 | Windows SAPI，离线，45.1 秒，```voice_quality: windows_sapi_offline``` |
| 字幕 | 7 条字幕按旁白时间轴烧录，覆盖率 0.963 |
| 合成 | 钉版 Easel，1080×1920 H.264 + AAC |
| QC | PASS — 19 项检查，真实来源占比 1.0 |
| 生产就绪 | **否** — ```PENDING_FOUNDER_REVIEW```，评分为 null |
| 测试 | ```tests/test_m5_evidence.py``` — 22 项离线测试，含 v0.3 候选 resolver／合成门禁与默认 v0.2 生产 pin 验证 |

同一次变更修复了合成器缺陷：ASS 字幕时间戳被写成三位小数，libass 按厘秒解析，
导致每条字幕被拉长约十倍并相互重叠。```assemble_easel._srt_to_ass``` 现按厘秒输出；
通过在纯黑画面上渲染字幕条、并与未烧录版本逐秒比对完成验证。

## MiniMax

| 属性 | 值 |
|---|---|
| 集成 | 语音**已实现**（Issue #19），`PENDING_FOUNDER_REVIEW` |
| 图像集成 | **已实现**（Issue #20，PR #25），`PENDING_FOUNDER_REVIEW` |
| 视频集成 | **已实现**（Issue #22，PR 待审），`PENDING_FOUNDER_REVIEW` |
| 语音传输通道 | 官方 MiniMax CLI `mmx`；锁定的 Easel 路径为 `EASEL_MPLAN_AUTH_INCOMPATIBLE` |
| 图像传输通道 | 官方 MiniMax CLI `mmx` |
| 视频传输通道 | **公开文档 API** `POST /v2/video_generation` —— CLI 无法设置分辨率 |
| 声音克隆 | **DOCUMENTED_BUT_NOT_TESTED**（Issue #23），需要权利清晰的样本 |
| 能力验证 | **已完成**（Issue #4，2026-10-04） |
| PAYG 允许 | **否** |
| 计费模式 | subscription，**已验证** |
| 语音 | **VERIFIED** —— `speech-2.8-hd`，32 kHz 单声道 WAV |
| 图像 | **VERIFIED** —— `image-01`，9:16 竖版，支持 seed |
| H3 视频 T2VA | **VERIFIED** —— 用订阅 Key 真实创建 `MiniMax-H3` 768P 4 秒任务并成功（M2.0） |
| H3 视频 I2VA | **VERIFIED** —— 真实参考图任务成功，2026-10-05（M4） |
| H3 Ref2VA / FL2VA / L2VA、H3-Max | **DOCUMENTED_BUT_NOT_TESTED** —— 已实现并有 fixture 测试，未实测 |
| 积分包余额 | 实测 `0.00`，每次生成前重新检查 |
| 余额读取依赖 | `UNDOCUMENTED_FIRST_PARTY_IMPLEMENTATION_DEPENDENCY`，fail closed |
| H3 时长 | 整数枚举 4-15（H3）、5-15（H3 Max）；测试最短 4 秒 / 5 秒 |
| 证据 | `research/providers/minimax-mplan-explore-capability.md`、`research/providers/minimax-voice-clone-entitlement.md` |

## 测试

| 套件组 | 文件 | 数量 |
|---|---|---|
| 脚本冒烟 | ```scripts/test_basic.py``` | 10 |
| 媒体 / 供应商（离线 fixture） | 语音、图片、H3、收敛、media-use 适配器 | 432 个 ```test_*``` 函数 |
| M5 证据 + media-use 可追溯性 | ```test_m5_evidence.py```、```test_m5_*``` | 22 + 列表驱动套件 |
| Golden / 可复现性 | A/B 变体、语音资产、锁定输入 | 47 |
| Skill / 授权 | 路由、doctor、执行门禁、授权来源 | 列表驱动套件 |
| Skill 引用完整性 | `tests/test_skill_references.py` | 6 |
| Windows | 子进程、路径 | 53 |
| 策略 / 密钥 | gitignore、本地批准、凭证密钥 | 19 + 列表驱动套件 |
| **合计** | **本文档不声明数量** | 2026-12-08 在 `origin/main` `7afd0c9d` 核实：133 个套件、133 个具名 Python CI 步骤。当前检出数量在检查时读取：`git ls-files 'tests/test_*.py' \| wc -l` |

```python scripts/dev_check.py``` 运行本地门禁。CI 为每个套件设置具名步骤；没有 CI
步骤的套件不会运行，一次绿色运行也不等于所有套件都通过。CI 会安装 ```ffmpeg```
与 ```Pillow```；需要它们但缺失的测试会报告 skip。

完整清单见 [TEST-PLAN.md](TEST-PLAN.md)。

## 已知阻碍

1. 语音质量 — edge-tts 机械感重，Windows SAPI 离线且平直；两者都非生产级。MiniMax
   语音已实现但未批准。
2. 人工审查 — 没有任何项目获得批准的 `human-review.json`。已跟踪的
   `projects/easel-review/receipts/human-review.json` 记录为 `REJECTED_FOUNDER`；
   其他生产运行仍为 `PENDING_FOUNDER_REVIEW`。
3. media-use 运行时锁 — 干净检出（以及本机当前）判定为
   ```BLOCKED / MISSING_RUNTIME```。已批准基线存在，但必须先为本机生成并信任锁。
4. 权利 — ```main``` 上的小红书、X、公众号适配器只校验、从不执行；公众号渲染器也只能通过
   未随仓库分发的 AGPL-3.0 上游 Skill 校验。剩余阻断是权利清理（Issue #51、#56），
   不是缺少代码。
5. 未绑定公开账号 — 每条内容线都有交付运行器，但 9 条注册表记录中有 8 条仍为
   `PLANNED`，因为没有绑定公开账号、也没有任何作品持有真实平台 URL。没有账号的交付
   代码只是打包，不是发布。
6. 文档收敛 — 本文档于 2026-11-01 重构；PRD、DEVELOPMENT-PLAN、TEST-PLAN 在同一次
   变更中更新，Tier-1 文档集于 2026-11-12 再次同步。历史需求见
   [CONVERGENCE-REQUIREMENTS-2026-11-01.md](CONVERGENCE-REQUIREMENTS-2026-11-01.md)。
7. 上游固定版本 — Easel v0.3.0 **已采用并生效**（2026-11-15）；已批准的 media-use 运行时基线为 HyperFrames 0.8.222，0.8.225 未采用。见 `docs/UPSTREAM-EASEL.md` 与收敛需求文档。
8. ~~Main 分支未保护~~ — **已解决**（G0.6）。
9. Easel 宿主 — 状态取决于解释器已装的包，不是机器级固定事实。FastAPI 与 uvicorn 已装；
   但 `web/app.py` 导入的某个模块缺失时仍会 block（如系统 Python 上的 `sse_starlette`）。
   使用真实账号或启动宿主，都需要在宿主安全审查后另行批准（ADR-016）。宿主运行不等于发布授权。
10. ASR 回检 — 缺少 `SILICONFLOW_API_KEY` 时为 `SKIPPED`，因此没有凭证的运行不能证明任何
    旁白准确性问题。

## M3 图片生成（Issue #20）—— 已验证 2026-10-04

分支 `feat/20-minimax-mplan-image`。已执行一次真实 provider 生成。

| 属性 | 值 |
|---|---|
| 传输 | 官方 CLI `mmx 1.0.27`，`mmx image generate` |
| 模型 | `image-01` |
| 请求 | 768x1360，seed 42 |
| **请求扩展名** | `.png` |
| **实际检测容器** | **`JPEG`** |
| **规范扩展名** | `.jpg`（保留原始字节，未转码） |
| 实际尺寸 | 768x1360（已用 `ffprobe` 独立确认：`mjpeg`） |
| 宽高比 | 0.564706，9:16 = 0.5625，在 0.02 容差内 |
| 输出 SHA-256 | `fb0ee9489df856bc2cd554ab98d34fd73e0737ca733cdd0af6022342512f8e21` |
| 技术 QC | 通过 — 亮度标准差 29.97（下限 6）、极差 146（下限 24）、可解码 |
| `text_contamination_suspected` | `false`（边缘密度 0.0668，阈值 0.18） |
| 计费预检 | `SAFE_INCLUDED_PLAN`，凭据类别 `SUBSCRIPTION` |
| 生成前配额 | 5 小时 99%，周度 58% |
| 生成后配额 | 5 小时 99%，周度 58% |
| 观测差值 | 两个窗口均为 **0 个百分点** |
| `production_ready` | `false` |
| `human_review` | `PENDING_FOUNDER_REVIEW` |

### 容器缺陷第二次复现

provider 从 `.png` 请求返回了 **JPEG 字节**，内独重现了 M2.0 测到的现象。
若流程相信扩展名，一个 JPEG 会被存为 `.png`，并交给每个按后缀选择解码器的工具。
最终规范文件为 `.jpg`，凭据分别记录了请求与现实。

### 配额只报告差值，不报告价格

套餐仅暴露百分比。一张图片未造成任何窗口的变化，故观测差值为 0 个百分点。
这并不等于“生成一张图不花钱”，也未据此推导单张成本：MiniMax 在此处未暴露精确单位。

### 证据边界

生成资产已登记为 `GENERATED_IMAGE` / `VISUAL_SUPPORT`，`generated=true`、`evidence_capable=false`。
尝试任何事实引用角色都会在代码中抛出 `GeneratedAssetEvidenceError`。

### 人工评审

`.verify-tmp/m3/human-review.json` 已生成评审字段，但 **所有评分均为 null**。
技术 QC 通过不等于可作为发布。
## M4 H3 视频生成（Issue #22）—— VERIFIED 2026-10-05

分支 `feat/22-minimax-h3-video`。执行了一次真实生成，是一次**参考图**测试，
因为 M2.0 只验证了 T2VA，完全没有图像内容。

| 属性 | 值 |
|---|---|
| 传输通道 | 公开文档 API `POST /v2/video_generation`，API schema `v2` |
| 模型 / 模式 | `MiniMax-H3`，**I2VA**（首帧参考） |
| 请求 | 4 秒、`768P`、比例 `adaptive`（i2va 由输入图决定比例） |
| 参考图 | `data:image/jpeg;base64`，768x1360，45 800 字节，`role: first_frame` |
| 对齐指令 | 作为第一行输出，逐字采用上游措辞 |
| 任务创建数 | **恰好 1 次**，轮询至 `succeeded`，仅下载一次 |
| 实际产出 | h264 / mp4，768x1344，24 fps，**4.458 秒**，424 543 字节，可完整解码 |
| 画面比例 | 0.571429 对参考图 0.5647 —— 用容差，不做等值判断 |
| 时长偏差 | 请求 4.000 秒 → 实际 4.458 秒（偏差 0.458 秒，阈值 1.0 秒） |
| 音频 | 出现**未被请求的 AAC**，与 M2.0 实测一致；`audio_policy=REPLACE` |
| 黑帧 / 冻结 | 最长黑帧段 0.0 秒，最长冻结段 0.0 秒，帧间差均值 0.0131 |
| 产出 SHA-256 | `b761ea2a69b3ad6181b8a48b93dddefb56edd897867f42a8b160610e74ac249a` |
| 计费前置检查 | `SAFE_INCLUDED_PLAN`，凭证类别 `SUBSCRIPTION` |
| 配额（生成前） | weekly 58% |
| 配额（生成后） | weekly **51%** |
| 实测变化 | weekly **7 个百分点**，与声明的 `7pp` 预算一致 |
| 现金 / 积分包 / 券 / 欠款 | 前后均为 `0.00` |
| `production_ready` | `false` |
| `human_review` | `PENDING_FOUNDER_REVIEW` |

### 参考路径此前确实没有被证明过

M2.0 的回执里只有一个 `text` 项，**没有任何图像内容**。因此它对参考路径的每个
环节都没有发言权：`image_url` 项是否被接受、`role: first_frame` 是否被兑现、
`data:` URI 是否是受支持的 URL 形式、对齐指令能否与首帧同行、I2VA 在本账号上
能否渲染。该账号解析到的是区域 CN 镜像，而不是公开文档所描述的域名，所以参考
处理完全可能存在差异。用一次 4 秒调用补上这个缺口，是代价最低的做法。

### 配额只作为差值报告，绝不当作价格

7 个百分点是「一次 4 秒 / 768P 任务」的**实测**差值。它不是价格公式：没有据此推导
任何每秒、每条或按积分的单价。它只用于保守地规划测试预算。weekly 现为 **51%**。

### 用真实产物验证缓存复用

第二次运行走缓存，传输通道被指向一个**不可路由的地址**，因此任何网络调用都会立刻
失败暴露：

| 属性 | 值 |
|---|---|
| 命中复用 | `true` |
| 创建次数 | **0** |
| 轮询次数 | **0** |
| 计费调用 | **0** |
| 原始回执是否被覆盖 | `false` |

### 证据边界

该镜头注册为 `GENERATED_VIDEO` / `VISUAL_SUPPORT`，`generated=true`、
`evidence_capable=false`，并且**只在不可变回执写入之后**才注册。任何承载论断的
角色都会抛出 `GeneratedAssetEvidenceError`。

### 人工审阅

`<shot>.mp4.human-review.json` 带有 11 个具名审阅字段，**每一项分数都为 null**。
自动测量结果并列保留，并明确标注为测量而非判断。在这条真实片段上观察到的现象记录
为「观察」而非评分：首帧忠实复现了参考图；运动存在且与所要求的缓慢推进一致；但从
首帧到末帧，圆形前灯光从圆环变成了实心圆盘，且一块霓虹灯牌发生了位置漂移。几何形状
保持连贯，没有融化或扭曲。这种漂移对「辅助视觉」而言是否可接受，属于人的判断，
不该由本流水线代劳。

### 仍未验证

Ref2VA 的参考视频与参考音频路径、FL2VA、L2VA，以及 MiniMax-H3-Max（包括其 5 秒
下限和 480P 选项）均已实现并有 fixture 测试，但尚未对线上服务实测。
# M4.5 — 收敛的媒体层（Issue #27）

## 模态不是资产种类

M2–M4 产出了三个 provider，它们的回执 schema 几乎没有共同点：

|                          | speech                        | image                 | video                 |
|--------------------------|-------------------------------|-----------------------|-----------------------|
| `schema` 字段            | **不存在**                    | `...image-receipt/v1` | `...video-receipt/v1` |
| 资产摘要字段              | `normalized_sha256` / `raw_sha256` | `output_sha256`       | `output_sha256`       |
| `generated`              | **不存在**                    | `true`                | `true`                |
| `evidence_capable`       | **不存在**                    | `false`               | `false`               |
| `AssetKind`              | **无**                        | `GENERATED_IMAGE`     | `GENERATED_VIDEO`     |
| 是否注册进 registry       | **从不**                      | 由 CLI 脚本注册       | 由 provider 注册      |

因此 `MediaModality`（SPEECH / IMAGE / VIDEO）是一个与 `AssetKind` **相互独立**的
维度，而 `MediaAssetEnvelope` 总是携带 `modality`，`asset_kind` 可选——语音为 `None`。

我们刻意**没有**发明 `GENERATED_SPEECH`。那会把非视觉内容塞进视觉证据枚举，并且
暗示旁白拥有它并不拥有的证据边界。旁白是确定性的，不是证明。

`AssetKind` 仍是证据真值表的唯一所有者。收敛层向它**询问**，从不复述。

## 一个校验器，三个适配器

```
validate_media_asset(envelope, adapter)
        |
        +-- SpeechValidationAdapter
        +-- ImageValidationAdapter
        +-- VideoValidationAdapter
```

校验器只负责真正共通的部分：文件存在、回执存在且可解析、摘要一致、指纹、
仅订阅计费、有针对性的凭证与任务隐私不变量、审阅状态、回退必须显式，以及血缘。

适配器负责差异部分。协议边界上有一张分派表；公共路径**没有**任何模态分支，
并有一条测试强制保证这一点。

实现中新增、原始设计未提及的两条规则：

- **provider 生成**必须声明其模态的 schema
- **非生成**资产**不得**声明，因为没有 provider 的 API 生产过它
- `technical_qc` 缺失会让**生成**失败，但对**导入**或**变换**属于**不适用**——
  没有 provider 运行过，也就没有可报告的内容；强制要求它只会要么拦截诚实的
  记录，要么诱使有人编造一份

凭证检查是有针对性的，而不是无边界的正则扫描：公开回执中任何字符串值都不得
匹配封闭的 provider key 形状，且不得出现 `Authorization` 头值。provider 层的
哨兵测试仍是权威依据，因为它们知道真实的 key。

## 不可变性与派生资产

provider 生成的规范资产不可变。`AudioPolicy` 的应用方式是产出一个**派生资产**，
并附上一份 `contentops.media-transform/v1` 回执，其中记录来源摘要：

```
shot.mp4（provider，不可变）
  └─ shot-mute.mp4 / shot-replace.mp4（派生）
       └─ <name>.transform.json → source_asset_sha256、output_sha256、tool、command
            └─ shot.mp4.receipt.json（未被触碰）
```

| 策略 | 派生资产 | 输出中的音频 | 是否需要旁白 |
|------|----------|--------------|--------------|
| `KEEP` | **无** —— 复用原件 | 有（已记录） | 否 |
| `MUTE` | 有 | 无 | 否 |
| `REPLACE` | 有 | 无 | **是** |

`KEEP` 不写任何东西：没有移动过的字节，不应获得暗示它们移动过的来源证明。
`REPLACE` 不混流旁白——那由合成阶段从确定性音轨完成，因此这一步不可能产出
无声混音。移除音频时视频流是**复制**而非重新编码，静音因此不会劣化画面。

## 能力注册表

| 能力 | 状态 | 证据 |
|------|------|------|
| `SPEECH/NARRATION` | `VERIFIED` | PR #24 |
| `IMAGE/GENERATED_SUPPORT_VISUAL` | `VERIFIED` | PR #25 |
| `VIDEO/H3_T2VA` | `VERIFIED` | M2.0 真实任务 |
| `VIDEO/H3_I2VA` | `VERIFIED` | M4 真实任务 |
| `VIDEO/H3_FL2VA` / `H3_L2VA` / `H3_REF2VA` / `H3_MAX` | `DOCUMENTED_BUT_NOT_TESTED` | 仅 fixture |
| `VISUAL/REAL_EVIDENCE` / `VISUAL/DIAGRAM` | `MANUAL_ONLY` | 人工 / 本地渲染 |

能力标识符中不含任何厂商名。注册接受一个**可调用对象**，而不是 provider 对象，
因此注册表无法持有凭证或计费状态。`VERIFIED` 能力若不引用证据就无法构造，
这防止该表退化成一张愿望清单。不支持的能力抛出 `CapabilityNotSupported`，
绝不替换。

Fixture 证据证明代码的行为，但绝不能证明账号被授予了什么权限，二者未被混同。

## 配额策略不是成本模型

`MediaQuotaPolicy` 保存显式的操作者取值。周配额下限是**选定的**，并非由实测的
约 7pp H3 增量推导而来——那只是保守规划的输入，不是价格，因为 provider 只暴露
百分比，且单一时长、单一分辨率的一次观测并不构成费率。

`QuotaScheduler` 对所有动作只取**一次**快照，因为三个模态共享同一份账号套餐状态。
优先级由策略固定：

1. 可复用资产
2. 必需的实或已采集证据
3. 旁白
4. 确定性本地资产
5. 生成的图像辅助视觉
6. 生成的视频辅助视觉

视频排在最后，因为它是 ContentOps 最昂贵的调用，也是对视频真实性最不具
负载意义的一项。它绝不能挤占旁白或某个论断所依赖的证据。

决策：`ALLOW` / `REUSE_REQUIRED` / `DEFER` / `MANUAL_REQUIRED` / `BLOCKED`，
每一条都记录了当时生效的策略与所做的观测。

**调度决策不授权任何事情。** 每个 provider 在调用前仍会运行自己的 `BillingGuard`，
因为在此期间配额可能被别的东西消耗。

## 证据优先的执行

承载论断的 beat 只能解析为 `REAL` / `SCREENSHOT` / `SCREEN_RECORDING`。
若所需素材缺失，beat 返回 `EVIDENCE_ASSET_REQUIRED`——一个结构化的拒绝，
而不是异常，也不是替代品。定位器报告 `MISSING_REAL_ASSET` 或 `NEEDS_CAPTURE`。

采纳真实素材会写下一份 `contentops.media-import/v1` 回执，记录其来源、摘要，
以及没有 provider 参与。只有摘要的导入会成为整条链上最薄弱的一环。

回退是一个被记录下来的字段，而不是一种行为。替代品必须说明请求了什么、
实际用了什么、以及原因；未命名的替换会被拒绝。

## 收敛的门禁词汇

| 状态 | 含义 |
|------|------|
| `BLOCKED` | 校验或技术 QC 失败 |
| `DEGRADED_FALLBACK` | 技术上正常，但使用了已声明的替代品 |
| `PENDING_HUMAN_REVIEW` | 技术上正常，等待人来判断 |
| `PRODUCTION_READY` | 技术上正常**且**有人已批准 |
| `REJECTED` | 人已查看并拒绝 |

技术 PASS 不等于批准。没有记录在案的人工决定，门禁无法到达 `PRODUCTION_READY`；
**校验器**也会拒绝那些一边声明 `production_ready: true`、一边仍是
`PENDING_FOUNDER_REVIEW` 的回执——这种矛盾正是流水线相信自己已过关的途径。

## Manifest 是唯一的资产清单

`contentops.media-manifest/v1` 是合成与最终 QC 读取的唯一清单。它是一个
**索引**而非回执：模态专属细节仍留在各自回执中，因为一份复制了每个字段的
manifest 只会成为可能与前者矛盾的第二个事实来源。

按构造即确定：资产按 `asset_id` 排序、键序固定、正文**不含时间戳**。
时间戳属于回执，那里已经记录了某件事何时发生；放在 manifest 里只会让每次构建
都无信息增益地产生差异。没有门禁决定的资产，或重复的 `asset_id`，会被拒绝
而不是被接纳。

### 路径是逻辑引用，不是本机路径

已提交 manifest 中的资产路径是**逻辑引用**：`project://assets/shot.mp4`
（相对项目）或 `repo://docs/x.png`（相对仓库），在使用时才解析为本地路径。

绝对路径**永不写入**。第一份已提交的 manifest 带有 8 处
`D:\Projects\...`，这让「确定性 manifest」只在一个检出根目录下成立——因此既不能
当缓存键，也无法在评审中比较。位于两个根之外的路径无法用逻辑形式表达，
于是被拒绝，而不是被写成某个机器的路径。

### 资产清单与时间线是两件事

`assets` 是**库存**，`timeline` 才是**时间线**，两者都必需。

`usable_assets()` 回答的是「这个资产**可以**出现吗」，而不是「这个资产**在这里**
出现吗」。一次 AudioPolicy 变换会保留原片**并**新增派生资产，两者都声称占用
`beat-05`——而遍历库存会把 `beat-05` 与 `beat-05-h3-replaced` 一起放上时间线，
于是变换前的原生音轨叠在 REPLACE 本应保证是唯一音轨的旁白之上。

因此合成读取 `active_visual_assets()`：每个 placement 恰好一个资产，并记录
`selection_reason` 与被取代的 `superseded_asset_ids`。MUTE/REPLACE 时派生资产
取代原片；KEEP 不产生派生资产。两个派生资产争夺同一 placement 会被以
`AMBIGUOUS_DERIVED_ASSETS` 拒绝，而不是用某种平局规则解决——因为这个选择无法从
数据推导出来。

每个在用镜头的音频结果都写为 `audio_postcondition`，因此「REPLACE：无原生音轨、
必须旁白」是可核对的声明，而不是需要评审者自行推断的结论。

### 变换改变字节，不改变来源

变换回执记录三件独立的事，而不是一个被重载的布尔值：
`provider_generated_bytes`（本次变换的字节是否由 API 产生）、`derived`
（是否运行了变换）、`source_generated`（**来源链**是否为生成内容）。

因此派生 envelope 保持 `generated: true`。本地编辑不会抹掉来源：对生成的镜头
去掉音轨，它仍然是生成内容。`MediaAssetEnvelope` 拒绝构造出
`GENERATED_*` 类型配 `generated=False` 的 envelope——**两个方向都拒绝**，派生与否
都一样。派生的记录方式是 `derived_from`，而不是把 `generated` 降级。

## 合成复用锁定的 Easel 路径

```
manifest → 轻量的 manifest-to-storyboard 转换
         → 锁定的 Easel v0.2.1（assemble_easel.run）
         → final.mp4
         → qc_video.qc，读取同一份由 manifest 生成的 storyboard
```

没有构建第二个合成器。上游保持未修改。`qc_video` 读取 manifest 产出的那份
storyboard，因此最终 QC 是对 manifest 的检查，而不是另一份独立意见——
并且回退引擎保持其仅诊断的语义，绝不声称 `production_ready`。

## 技术集成证明了什么、没有证明什么

`scripts/m45_media_integration.py` 用本地、fixture 驱动的方式产出一个
`project://final/m45.mp4`，证明 `registry → manifest → compose → 最终 QC`，
且 **provider 调用为零**。周配额未被触碰。

| 规范事实 | 值 |
|---|---|
| 产出 | `project://final/m45.mp4` |
| QC 报告 | `receipts/qc-report-m45.json` — `overall: WARN`，`currency: CURRENT` |
| `production_ready` | `false` |
| `human_review` | `PENDING_FOUNDER_REVIEW` |
| provider 调用 | speech 0 / image 0 / video 0 |
| 时间线 | 5 个 placement，每个恰好一个在用资产 |
| 库存 | 7 个资产（5 个在用 + 1 个被取代 + 1 个旁白） |

每一个资产都是确定性 fixture，并在其回执、manifest 头部以及集成报告中
被如此标注。媒体二进制文件被 gitignore；manifest、回执与 storyboard 会被提交。

**只有一份 QC 报告、一个结论。** `qc-report-m45.json` 是 M4.5 的规范 QC 报告，
也是唯一一份。另一份已跟踪的 `qc-report-final.json` 记录 `FAIL`，因为它评分的是
`final/final.mp4`——本阶段从不产出该文件——并与真实的 `WARN` 并列，看起来像一个
同样当前、却互相矛盾的结果。它是早期某次调用的过期产物，已删除。

QC 回执在被提交前会经过一道净化边界（`contentops.qc_canonical`）。`qc_video`
是运行时工具，运行时保留本地路径是正确的；而已跟踪的回执会被就地改写为
`contentops.qc-canonical/v1`，使用逻辑引用，并显式声明 `currency` 与
`graded_target`。于是读者无需从文件名猜测**结论针对什么**以及**它是否当前**。
另有一条回归测试扫描规范产物中的宿主相关路径。

**H3 复用是显式的，绝不靠发现。** `--reuse-h3-shot PATH` 表示复用真实镜头而不
生成 fixture；不传该参数就**始终**使用 fixture。不做任何文件系统扫描。此前版本会
在 `.verify-tmp/m4` 中 glob 任意 `*.mp4.receipt.json`，于是干净克隆产出 fixture，
而残留 M4 产物的机器会静默产出真实 provider 媒体——两次运行都被当作
「本次集成」提交。一次运行的含义必须是其参数的函数。

复用是被校验的，而不是被信任的：镜头及其回执都必须存在，回执必须是真实的
`contentops.video-receipt/v1` 生成回执，且其 `output_sha256` 必须与文件匹配。
没有回执的镜头会被拒绝——否则一个来历不明的文件就进入了已提交的运行。
报告中的 `h3_shot_source` 会说明用的是 `fixture_generated` 还是
`explicit_reuse`，无需从「本地恰好存在哪些产物」去推断。

## 最终评审在已提交产物中发现并修复的五个缺陷

这些阻塞项是通过阅读已提交的回执（而不是读代码）发现的，现均已修复并附
回归测试：

1. **一个 placement，两个镜头。** `manifest_to_storyboard` 遍历的是
   `usable_assets()`——那是**库存**，不是时间线。`beat-05` 与 `beat-05-h3-replaced`
   都是门禁可接纳的，于是两者都落在 placement `beat-05` 上。
2. **生成来源被降级。** 派生 H3 envelope 写着 `asset_kind=GENERATED_VIDEO` 却
   `generated=False`，因为变换回执用一个布尔值同时表达「这些字节是否由 provider
   产生」与「内容是否生成」。现在构造时即拒绝，双向拒绝。
3. **已提交 manifest 中含本机路径。** 8 处 `D:\Projects\...` 使「确定性 manifest」
   只在一个检出根下成立，因而无法作为缓存键或评审对比依据。路径现为逻辑引用。
4. **`--reuse-h3-shot` 毫无作用。** `main()` 解析了它却没有传参，而 provider
   另行 glob `.verify-tmp/m4`。复用现改为按路径显式指定并校验。
5. **两个看起来都当前的 QC 结论。** `qc-report-m45.json`（WARN，评分
   `final/m45.mp4`）与 `qc-report-final.json`（FAIL，评分 `final/final.mp4`——
   本阶段从不产出该文件）被同时跟踪，且两者都带有绝对 `D:\Projects\...` 路径。
   过期的那份已删除，规范的那份现在显式声明 `currency` 与 `graded_target`。

它**不**证明真实的 `SourceArtifact` 摄取、`Claim Ledger` 完整性、创始人批准、
生产黄金样本，或三次连续生产构建。产出为 `production_ready=false` /
`PENDING_FOUNDER_REVIEW`，且代码路径中没有任何分支能给出相反结论。

## HyperFrames media-use 集成（Issue #57）—— 已实现 2026-10-31

所有者批准后于 2026-10-31 复验。分支 `feat/57-media-use-adapter`。**零供应商调用。**
已验证运行时是在无网络出口的环境下执行的；安装本身是独立、经过审核的准备步骤。

| 项目 | 值 |
|---|---|
| 上游 | `heygen-com/hyperframes` @ `5e4f5aefb58a9996ea5920f008184e9789346871`（Apache-2.0） |
| 技能提交 | `f2358315e59731833334c5d881a7fb5543c22a97`（`skills/media-use`） |
| 适配器 | `src/contentops/media/media_use_adapter.py` —— 唯一知道该技能存在的模块 |
| CLI | `scripts/media_use_adapter.py` —— `status/doctor/candidates/resolve/adopt/ingest/import/verify/demo` |
| 新增类型 | `AssetKind.LICENSED_EXTERNAL`、`MediaModality.AUDIO` |
| 回执 | `contentops.media-import/v1`，含 `output_sha256`、`fingerprint`、`generated`、`evidence_capable`、`production_ready`、`human_review`、`license` |
| 证据边界 | 所有导入均为 `evidence_capable=false`；生成结果一律 `GENERATED_NOT_IMPORTABLE` |
| 跨项目 | 未显式授权则阻断；子进程 `HOME` 固定在项目内 |
| 运行时信任 | 两层：仓库内、由所有者批准的基线（`runtime/media-use-runtime-baseline.json`，2026-10-31 批准，仅限离线范围）与本机锁（`CONTENTOPS_MEDIA_USE_RUNTIME_LOCK`）。锁只有在以摘要指名已批准基线、且每个字节都匹配时才可信。干净检出在生成机器锁之前仍拒绝执行；批准基线不等于安装或信任某台主机的运行时 |
| 已验证运行时 | `hyperframes@0.8.222`（与官方 SRI 一致）、官方 Node v22.23.4 Linux 与 win-x64（与 SHASUMS 一致）、127 条依赖锁。包树摘要 `be8e24df…` 在两个平台独立复现 |
| 验收 | Linux：无出口命名空间内 `TRUSTED_RUNTIME`，通过适配器执行 `adopt`/`candidates`/`resolve`。Windows：`install` → `lock` → `TRUSTED_RUNTIME` → 真实 CLI。隔离目录内真实 Easel 合成：`compose` OK、QC `WARN`、`production_ready:false` |
| 安装 / 生成锁入口 | `scripts/media_use_runtime.py` —— `approve`、`install`、`lock`、`verify`、`selfcheck`；批准与生成锁是两个独立动作 |
| 测试 | 53 项适配器测试通过；97 项 M4.5 收敛测试通过（2026-10-31 重新运行） |
| Pull Request | Draft [#64](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/64) |
| Skill Router | **已通过 [#77](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/77) 合并** —— `scripts/skill_route.py` 与 `runtime/skill-registry.json` 已将 `media-use` 注册为声明能力。#49 仍未合并；#59 已因被 #77 替代而关闭。适配器仍暴露 `status/doctor/candidates/resolve/adopt`；注册表是路由指针 |

### 批准覆盖与不覆盖的范围

- 已批准基线授权使用固定版本 `hyperframes@0.8.222` 运行时执行**离线本地素材操作**：
  `adopt`、`candidates` 与本地 `resolve`。
- 它**不**授权网络供应商、付费生成、跨项目复用、自动发布、生产交付，也不授予任何
  源素材许可证。可信运行时只证明*执行了什么*，从不证明*素材来自哪里*或*其许可证是什么*。
- 每个导入素材仍需显式许可证，并保持 `evidence_capable=false`、
  `production_ready=false`、`human_review=PENDING`。
- 隔离 Easel 演示使用的是另一套已验证运行时。它**不**表示原始 `.runtime/easel`
  已健康或已恢复。

### 离线端到端样本

`python scripts/media_use_adapter.py demo`（退出码 `0`）产出
`project://final/media-use-demo.mp4` —— 1080x1920，h264，30.0 秒，300,437 字节。

| 事实 | 值 |
|---|---|
| Manifest | `receipts/media-manifest.json`，指纹 `2b01c1cb716723007527a422dff4810b16db1d9b090e61a5f2a5de578a5ba75d` |
| 清单 | 7 个资产：2 张真实截图、2 张授权图片、1 个图标、1 段 BGM、1 段内置 SFX |
| 时间线 | 2 个占位，均为 `SCREENSHOT`，`real_source_ratio` **1.0** |
| 经 media-use 导入 | 5 条记录（4 个本地夹具标注 `OWNED-FIXTURE-DEMO`，1 段内置 SFX `Pixabay-Content-License`） |
| 门控 | 所有资产 `PENDING_HUMAN_REVIEW` |
| 最终 QC | `overall: WARN`（无 FAIL），`currency: NON_CURRENT_DIAGNOSTIC` |
| 供应商调用 | 语音 0 / 图像 0 / 视频 0 |
| `production_ready` | `false` |

两张真实截图来自 `projects/easel-review/sources/screenshots/`。图片与 BGM 夹具由 demo
确定性生成，回执中已明确标注；它们**不是**第三方授权素材。当本地无候选且未授权网络时，
图片解析会记录为 `NEEDS_HUMAN_ACTION` —— 不会为了"看起来完整"而下载或生成任何东西。

该渲染只是技术集成样本：无音轨、无字幕、无创始人批准，`qc_video` 正是对这些点给出警告。

## M5 media-use 自动化 —— INTEGRATION_VERIFIED 2026-10-31

已通过 [#71](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/71) 合并到 `main`。
权利门禁后续为 [#76](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/76)。
**零供应商调用、零网络。** 真实的 `scripts/m5_production.py` 入口在 Windows 上调用真实的
`MediaUseAdapter`，运行时为已批准的 `hyperframes@0.8.222`。

| 属性 | 值 |
|---|---|
| 入口 | `python scripts/m5_production.py projects/m5-media-use` |
| 运行时 | 本机锁 `contentops.media-use-runtime-lock/v2`，状态 `TRUSTED_RUNTIME`，基线摘要匹配 |
| 配置 | `projects/m5-media-use/project.yaml` → `media_use.requests`（image、bgm、sfx） |
| 执行阶段 | sources → media_use → assets → claims → script → narration → subtitles → storyboard → Easel compose → QC → review |
| 导入视觉 | `project://assets/support.png`，SHA-256 `85c4ab5c5368b1ab60a98854ee292529d6b7908be58acfccc1d5f4ed06cddb53`，`evidence_capable=false` |
| 导入 BGM | 本地确定性音床，SHA-256 `1dcb9c7e3708cfc0cc68663642cc9d6b779ff7bd5812fdb6e31e4d74f5b4ee5e` |
| 导入 SFX | 内置 `sfx_001`，Pixabay Content License，回执 `contentops.media-import/v1` |
| 最终产物 | `projects/m5-media-use/final/m5-media-use.mp4` —— h264 1080x1920 + AAC 48 kHz 立体声，25.07 秒，505,448 字节，SHA-256 `d4915f45f98008e4adbaa52d29beb787ffc437d383f15415780830aeaf33d731` |
| QC | `overall: WARN`，存在音频流，无 FAIL |
| 人工审阅 | `PENDING_FOUNDER_REVIEW`；`production_ready: false` |
| 合成证据 | 1 秒、2 秒、13 秒、14 秒的帧都能看到导入截图与对应烧录字幕 |
| BGM 证据 | 行间停顿 11.70–12.20 秒：有 BGM 为 −60.9 dB，无 BGM 为 −91.0 dB（相差 30.1 dB） |
| SFX 证据 | 6.15–6.28 秒：有 SFX 为 −33.4 dB，无 SFX 为 −60.8 dB（相差 27.4 dB） |
| 旁白保留 | 三段渲染中同一语音窗口均为 −26.8 dB，说明两条音轨都没有替代旁白 |
| 音频控制 | 音量、放置与混音已验证；逐轨淡入淡出在钉死的 Easel 合约中**无法表达**（示例音床把淡入淡出烘焙进了文件） |
| 负向验收 | 11/11 正确阻断：缺失/错误锁、素材缺失、哈希不匹配、路径越界、导入文件缺失、网络、付费、未授权、重复 ID、旧项目行为不变 |
| 权利门禁 | `src/contentops/media/rights_gate.py` 拒绝裸 `rights_reviewed`；每个请求必须匹配 `assets/<id>.rights.json` 复核记录。未知、软件与非商业许可证一律拒绝；合成素材永远不能作为证据 |
| 提交的示例 | `projects/m5-media-use/`；媒体二进制与 `.media/` 仍被忽略，回执入库 |
| Pull Request | 已合并 [#71](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/71)；权利门禁后续 [#76](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/76) |
| 路由 | **已通过 [#77](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/77) 合并** —— `scripts/skill_route.py` 与 `runtime/skill-registry.json` 已在 `main`；见下文「Skill 发现与解析」 |

`INTEGRATION_VERIFIED` 只说明这台机器与这把锁。它不是 `MERGED_TO_MAIN`，也不代表
导入素材、旁白或视频已获批发布。

## Skill 发现与解析（Issue #57）—— 已合并 2026-10-31

已通过 [#77](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/77) 合并到 `main`。
路由器与注册表已在 `main` 上运行；本节记录它们做什么、还有哪些仍被阻断。

| 属性 | 值 |
|---|---|
| 入口 | `python scripts/skill_route.py`（仅标准库；不起子进程、不联网） |
| 发现 | `--sources`、`--list`、`--match`、`--resolve`，覆盖仓库自有、Easel 目录根与共享 Skill 库 |
| Doctor | `--doctor` —— 目录根、重名、权限声明、权利、越界与悬空路径 |
| 已声明能力 | `runtime/skill-registry.json`，schema `contentops.skill-registry/v1` |
| 已注册能力 | 仅 `media-use`，指向已合并的适配器、运行时基线、锁校验器与 M5 `media_use` 阶段 |
| 解析判定 | `RESOLVABLE`，或以 `UNKNOWN_SKILL`、`DUPLICATE_AMBIGUITY`、`OUT_OF_SCOPE`、`UNVERIFIED_RIGHTS`、`UNAUTHORIZED_PROVIDER`、`SKILL_NOT_INSTALLED`、`MISSING_RUNTIME` 阻断 |
| 执行授权 | 路由器**从不授予**；每条记录都带 `execution_authorized: false` |
| 有本机运行时锁时的 media-use | `RESOLVABLE`（已在本机对照 `runtime/media-use-runtime-baseline.json` 验证） |
| 无锁时的 media-use | `BLOCKED / MISSING_RUNTIME`（干净检出的默认结果） |
| 旧版 M5 | 未改变 —— `scripts/m5_production.py` 不导入路由器，并有测试断言 |
| VIDEO 轨 | 仅发现，直到本机存在目录根 |
| GZH 轨 | `BLOCKED` —— vendor 第三方轨，权利未验证，`vendor/` 已 gitignore |
| X 轨 | `BLOCKED` —— ```main``` 上的只校验适配器（PR #127）；权利与发布仍为人工 |
| XHS 轨 | `BLOCKED` —— ```main``` 上的只校验适配器（PR #125）；权利审查开放于 Issue #51 |
| 测试 | `tests/test_skill_doctor.py`、`tests/test_skill_router_capabilities.py`，均已注册进 CI |
| Pull Request | 已合并 [#77](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/77) |

路由器不建第二套 Skill Engine，也不复制任何第三方 Skill。声明只是指向本仓库已拥有的代码；
适配器、运行时锁校验器与 M5 门禁各自保留最终权威。

运营策划 V1（#216）：本地需求与同行案例、建议选题评分、成本分级、原生变体、日历与系列规划；不改变研究、版权或发布门禁。详见 [EDITORIAL-OPS.md](EDITORIAL-OPS.md).

#211/#208 候选分支：从现有已审核 VIDEO 文案逐字派生 GRAPHIC_TEXT，共享文案 ID、研究/文案摘要、Bundle、claim/evidence 绑定；独立素材与审核。新增六个非 X 平台离线打包入口，不创建平台草稿、升级状态或发布。X 与小红书图文排除；当前仅同仓 projects/、同 Bundle、同账号 treatment、同主题的逐字派生，已通过 PR #219 合并到 `main`（12f9065d）；#211/#208 已于 2026-12-09 在离线 AC 复核后关闭，真实双格式验收由 #199 跟踪。
