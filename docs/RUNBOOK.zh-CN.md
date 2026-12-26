---
translation_of: docs/RUNBOOK.md
language: zh-CN
translation_status: synced
---

# 运行手册

[English](RUNBOOK.md) | [简体中文](RUNBOOK.zh-CN.md)

> 真实可执行命令。从实际脚本行为推导，非假设。

> 最后验证：2026-12-26。`qc_video.py` 和 `video_deliver.py` 根据像素宽高比及旋转计算显示画幅；尺寸无法读取或旋转元数据冲突时拒绝通过。
> 最后验证：2026-12-25。先查平台路由与项目适配，再走 STRICT 制作，最后仅对目标平台运行 video_deliver.py plan/pack。用本期签审的 script/platform-copy.json，详见[平台矩阵第 4 节](DUAL-LINE-PLATFORM-MATRIX.md)。本地包不是已投平台草稿。
> 最后验证：2026-12-24（图文闭环整改分支，基于 `main` @ `63b46a20`）。新增 `scripts/batch_deliver.py --manifest`、`scripts/creator_grill.py`、`scripts/graphic_image.py` 与一次性重试 `scripts/draft_attempts.py supersede --attempt <sha> --reviewer <name> --reason <text> --confirm-no-draft`。`copy_review.py --batch` 已纳入 `x` 并支持同批 co-sign。
> 更新：2026-12-24。图文批量审稿/交付现在消费统一计划、图片门禁和写作上下文回执；`scaffold`、`handoff-review`、`metrics-review` 采用显式预览/确认流程。本轮未实机验证代码；平台登录身份和草稿回读仍待实机确认。
> 最后验证：2026-12-22，`main` @ `b23c3870`。图文权威命令是 `graphic_brief.py` 与七个 `*_deliver.py`，外加 `x_longform.py`。`graphic_deliver.py` 与 `dispatch` 失败即关闭。`graphic_daily.py plan` 只读。
>
> 最后验证：2026-12-21（PR #387，`wechat_article` 切片）。新增公众号入口：`scripts/gzh_brief.py`、`scripts/gzh_deliver.py`（仅止步草稿、不群发）及走 `process_utils.hidden_run` 的 `scripts/codex_imagegen.py`；`wechat_draft.py` 支持双账号凭据槽位（`WECHAT_1_*` / `WECHAT_2_*`）。
> 最后验证：2026-12-17（X 本地候选）。离线复盘走 `x_learning_loop.py analyze`，私有经验走 `x_experience_ledger.py`；见 [X 本地学习手册](X-LOCAL-LEARNING-LOOP.md) 的输入与权限要求。
> 最后验证：2026-12-13（#259 合并后）。在 `main` 上实跑 `scripts/paid_lease.py list`
> 与 `scripts/x_daily.py status`；下文命令、退出码与机器级计费状态目录均未变。此行
> 记录 squash 合并提交的 2026-12-13 日期，行为本身未变。
> 最后验证：2026-12-12，X 日常运营 M1：`status` 新增 `queue`/`candidates` 汇总与 `missing_inputs`；`discover` 离线运行热点路由；草稿绑定 `ContentIntent`；回复建议与长文 `NOT_SUPPORTED`；工作台渲染只读 X 面板。
> 最后验证：2026-12-11（P0 安全分支）。补充付费请求租约与 approved Bundle 消费规则；复核 P0-01..P0-07 差异；其余命令未变。
> 最后验证：2026-12-09 —— 已复核本次改动的行为差异；本文其余事实未变。
> 最后验证：2026-12-08，复核 X V2.0-R1 变更（实验节奏、默认 text、短帖审核范围、状态兼容）；本文档其他事实未变。
> 最后验证：2026-11-26，#219 共享文案与离线图文入口核对；#219 已合并到 `main`（12f9065d）。
> 最后验证：2026-11-21，复核 #204/#205 M5 ASR / 字幕拆分，原诊断命令及回执路径未变；离线测试不代表实际调用转写或生产渲染。
> X / 跨平台本地数据回流只生成待审主题，不授予自动平台动作。
> X 命令行 `--new` 增加 `--post-format text|image`（旧记录默认 image）。纯文字发布包不含图片/ALT步骤；图文仍须真图与ALT。`--package`只准备待发布包，`--mark-published`只记录真人确认的X URL。
> 本分支增加离线 X 数据分析工具，指标结果仅写本地，策略审查后才可路由下一轮内容。

## 0. 环境检查

```powershell
python scripts/doctor.py
```

## 1. 引导（首次或清理后）

```powershell
python scripts/bootstrap.ps1    # Windows
bash scripts/bootstrap.sh       # WSL/Linux
```

如 Easel 运行时缺失/损坏：

```powershell
python scripts/resolve_easel.py --bootstrap
```

## 2. 验证 Easel 运行时

```powershell
python scripts/verify_easel_runtime.py --resolve-tag
```

## 3. 创建新项目

```powershell
python scripts\new_project.py --slug my-video --title "My Video Title"
```

## 3.1 写文案前的预研门禁（必做）

在 `script/master.md` 或 `02_draft/draft.md` 出现之前，每期内容都必须有一份
经具名签字的预研包。契约 `contentops.precopy-research/v1`，详见
[PRECOPY-RESEARCH.md](PRECOPY-RESEARCH.md)。

```powershell
python scripts\preresearch.py init --project projects\my-video
python scripts\preresearch.py intent --project projects\my-video
# 通读项目、核实权威信源，填好四份文字产物
python scripts\preresearch.py check --project projects\my-video
python scripts\preresearch.py approve --project projects\my-video `
  --reviewer "你的名字" --opinion "已看过 diff 并核对来源" --confirm
```

被挡时 `check` 返回 4。`approve` 必须带具名审核人、书面理由与 `--confirm`，
没有 `--force`。签字后改动任一研究产物，回执即变为 `STALE`。这是
`production_gates.py` 中 VIDEO 的第 8 门、GRAPHIC_TEXT 的第 6 门；
`copy_review.py --approve` 在缺少它时会拒绝记录文案决策。直接运行
`m5_production.py` / `produce_video.py` 仍属诊断路径，和之前一样不受门禁约束。

## 4. 运行生产流水线

```powershell
python scripts\run_v1.py projects\my-video
```

## 5. QC

```powershell
python scripts\qc_video.py projects\my-video
```

## 5.1 证据优先生产链（M5）

```powershell
python scripts\m5_production.py projects\m5-easel-pin
```

来源 → 素材 → 声明 → 脚本 → 旁白 → 字幕 → 分镜 → 合成 → QC → 评审，每个阶段写一份凭证。
任何阶段无法被证据支撑即拒绝（`exit 4`，`state: BLOCKED`）：来源在仓库外、素材 SHA-256 变化、
声明的引文不在来源中逐字出现、素材未声明、字幕覆盖率低于 0.8。

`--skip-compose` 在分镜后停止（不调用 ffmpeg、不调用 Easel）。

旁白使用离线 Windows SAPI 语音，不调用任何联网 TTS。运行始终停在
`PENDING_FOUNDER_REVIEW`，`production_ready: false` —— QC 通过不等于允许发布。

`asr_backcheck` 默认不向任何线上服务发送音频；当前账号正式制作只在实际受审本地 Whisper 运行时及既有获权口播路径齐全时执行，缺项明确阻断。
文字转写不能证明读音或成品质量。见 [ASR-BACKCHECK.md](ASR-BACKCHECK.md)。

### M5 本地用户素材预览

为现有项目显式导入图片或视频素材：

```powershell
python scripts\m5_production.py projects\my-video --assets D:\media\selected-for-preview
```

M5 将支持的文件复制到 `assets/imported/user/`，把 SHA-256 写入
`sources/assets.json`，并生成 `receipts/user-assets-import.json`。视频保留原片，记录
编码、时长、分辨率、帧率和音轨信息，抽取起始、中段、末段三帧，并生成
`receipts/user-assets-contact-sheet.jpg`。所有导入素材仍为
`USER_PROVIDED_LOCAL` / `LOCAL_PREVIEW_ONLY`：导入不授予分发权，也不能作为事实证据。
发布前须单独核查权利；事实声明仍须绑定独立来源。此选项不修改脚本素材 ID，亦不批准发布。


### M5 自动调用 media-use 素材（仅离线）

当 PR #64 的适配器已进入当前版本、本机已有批准后的运行时锁时，
在项目 project.yaml 中声明素材需求。执行原来的 M5 命令时，
系统会自动调用 media-use，而不需要单独运行适配器命令：

~~~yaml
media_use:
  enabled: true
  mode: local-only
  requests:
    - id: support_visual
      kind: image
      intent: local support image
      rights:
        license_id: OWNED-BY-OPERATOR
        source_url: OWNED
        reviewed_by: <reviewer>
        reviewed_at: "2026-10-31"
        review_evidence: assets/support.rights.json
        attribution: project owner
        synthetic: false
~~~

单独的 `rights_reviewed: true` 会被拒绝。每个请求必须附带复核记录
（`assets/<id>.rights.json`，schema `contentops.media-rights-review/v1`），
其许可证、来源 URL、复核人、日期与署名必须与请求完全一致。
软件许可证与非商业许可证不能用于媒体；合成素材永远不能作为证据。

把已核实权利的候选图片放入该项目 assets/，然后在
script/script.json 对应镜头使用 asset_id=support_visual。
只执行正常的工作流：

~~~powershell
python scripts\m5_production.py projects\my-video
~~~

素材阶段会自动 adopt 本项目文件、通过批准的运行时离线 resolve、
生成导入回执并核验 SHA-256，再交给原有素材校验、分镜、合成及 QC。
已有 sources/assets.json 声明的素材优先。找不到素材则明确 BLOCKED，
不擅自联网或调用付费服务。

新增 receipts/media-use-stage.json 和每个文件的来源回执。
导入的授权素材只用于视觉辅助，不自动变成事实证据。
这一版支持 image/icon/logo 的自动画面接入，以及 BGM/SFX 辅助音轨；
音频不进入事实证据。
未设置 media_use.enabled=true 的旧项目保持原行为。

本接线 PR 叠加在 M5 PR #68 上，真实外部调用还需要 PR #64。
CI 使用离线合成测试数据，不运行第三方 Provider。

## 5.2 Bundle handoff 与双线

可在 `project.yaml` 中可选地绑定 Strategy Content Bundle：

```yaml
content_bundle:
  path: bundle.json          # 相对项目目录或仓库根
  account: explorer          # explorer | thinktank
  platform: x                # 可选的交付占位
  source_map:
    SRC-20261102-001: SRC-RUNTIME-001
```

M5 会在 sources 阶段之前写 `receipts/bundle-handoff-video.json`。来源映射缺失或
不匹配会阻断运行；handoff 记录到任何阻断（例如 `PLANNED` 平台 → `PLATFORM_PLACEHOLDER`）时，
会在任何媒体生产之前以 `M5Blocked` 阻断运行，而不是生产出无法交付的媒体。

每个 handoff 都记录 Bundle 的逻辑路径、作用域与 SHA-256，两条线的构建步骤都会
重新核对：Bundle 已变更时以 `BUNDLE_CHANGED` 拒绝，未记录 Bundle 时以
`HANDOFF_UNBOUND` 拒绝。改动 Bundle 后必须重建 handoff。Bundle 必须位于项目或
仓库之内，因此从 Strategy 检出复制来的文件以相对路径记录，绝不写绝对路径。

单独生成 handoff（不生产、不发布）：

```powershell
python scripts\bundle_handoff.py projects\my-video\bundle.json `
  --account explorer --format VIDEO --project-slug my-video `
  --source-map SRC-20261102-001=SRC-RUNTIME-001 --out-project projects\my-video

python scripts\bundle_handoff.py projects\my-video\bundle.json `
  --account explorer --format GRAPHIC_TEXT --project-slug my-article `
  --platform wechat_article --out-project projects\my-article
```

## 5.3 图文人工包

图文线产出可审核的包，而不是平台草稿：

```powershell
python scripts\graphic_package.py `
  --project projects\my-article `
  --handoff projects\my-article\receipts\bundle-handoff-graphic_text.json `
  --input projects\my-article\graphic-input.json
```

写入 `receipts/graphic-package.json` 与 `receipts/graphic-preview.md`，
状态 `AWAITING_MANUAL_REVIEW`、`publish_authorized: false`。每张图都需要 ALT
与已审核权利块；缺失权利、路径逃逸或不可解码图片都会阻断。

## 5.4 受门禁保护的 Easel 宿主

仅查看状态；不启动服务、不安装依赖：

```powershell
python scripts\easel_host.py status
python scripts\easel_host.py status --verify-bytes
```

`--verify-bytes` 增加内容比对：按 git 方式对运行时树做哈希，并通过 `gh` 与锁定
提交比较。它需要网络与 `gh`；两者缺失时结果为 `HOST_BYTES_UNVERIFIED`，这不是
通过。`serve` 总是执行该比对，因此离线或已被修改的树无法启动。

在 FastAPI/uvicorn 存在且宿主安全审查记录之前，`HOST_BLOCKED` 是预期结果。
`serve` 只监听 `127.0.0.1`、拒绝所有写操作，并在到达上游前关闭 websocket
scope；**不要**直接运行上游 `easel web` 或 `web/app.py`。见 ADR-016。

## 5.5 coding agent 驱动

coding agent（Claude Code、Codex CLI、OpenCode）无需 Web 宿主即可驱动流水线：
先取计划，再执行一步，然后读取回执。

```powershell
python scripts\agent_drive.py status
python scripts\agent_drive.py plan --project projects\my-video --json
python scripts\agent_drive.py run --project projects\my-video --step produce-video --execute
```

计划固定 argv，agent 只能选步骤 id，不能给命令。`run` 不带 `--execute` 时只打印
将要执行的命令。每次执行都会写 `receipts/agent-driver-<step>.json`，包含返回码、
截断输出与 `publish_authorized: false`。

`human-review` 标注为 `authority: HUMAN_ONLY`，驱动方尝试执行会被拒绝。计划中
不存在发布、凭据或安装步骤。该驱动不需要 FastAPI、uvicorn 或运行中的宿主；
`host-status` 只是让 agent 能报告宿主状态的只读步骤。

## 5.6 Brief 文案人工审核

Brief-to-M5 桥接写入最终脚本与分镜后，先检查或记录人工文案审核，再运行 M5：

```powershell
python scripts\copy_review.py projects\my-episode --check
python scripts\copy_review.py projects\my-episode --approve `
  --reviewer "审核人姓名" --opinion "已审核最终旁白" --confirm
python scripts\copy_review.py projects\my-episode --request-changes `
  --reviewer "审核人姓名" --opinion "补充缺失的来源引用" --confirm
```

审核决定必须填写审核人、书面意见并显式传入 `--confirm`。收据绑定当前文案指纹；
修改脚本、字幕、声明、分镜或已登记资产后，旧批准会过期。该命令只记录审核决定，
不会修改文案、运行 M5 或发布内容。

## 5.7 卡片与公众号文章渲染

两个渲染器都调用固定版本 Easel Skill 并写出回执。两者都不是批准。

```powershell
python scripts\render_cards.py   projects\my-note
python scripts\render_article.py projects\my-article
```

- `render_cards.py` 把 HTML 渲染为 PNG 并跑卡片密度审计；退出码 4 表示被阻断或审计未过。
  它需要真正装好 Chromium 的 Playwright 构建：设置 `CONTENTOPS_CARD_PYTHON` 与
  `PLAYWRIGHT_BROWSERS_PATH`。
- `render_article.py` 校验文章 HTML 并包装浏览器预览；退出码 4 表示被阻断或校验未过。
  它使用 `CONTENTOPS_PYTHON` 或当前解释器，从不扫描其他解释器。
- 回执：`receipts/card-render.json`、`receipts/gzh-article.json`，两者都保持
  `production_ready: false` 与 `publish_authorized: false`。
- 两个命令都不启动宿主、不调用 agent、不访问网络。

## 5.8 交付包（视频与图文）

打包全程离线。这里没有任何一步会发布：上传器 exit 0 只记为 `UPLOADER_EXIT_0`，
只有人真正看到的 URL 才被登记为 URL。

打包之前先问清账号声明的每个平台各自要什么：计划会给出画幅、上限，以及哪些平台需要
二次成片；账号没声明的平台会被拒绝，而不是被跳过。

```powershell
python scripts\platform_adapt.py plan --project projects\my-video
python scripts\platform_adapt.py plan --project projects\my-video --platform bilibili --json
```

```powershell
python scripts\video_deliver.py plan   --project projects\my-video
python scripts\video_deliver.py pack   --project projects\my-video --thumbnails
python scripts\video_deliver.py status --project projects\my-video
python scripts\video_deliver.py record --project projects\my-video --platform douyin --url <真实URL> --confirmed-by <本人姓名> --published-at <带时区时间> --artifact-sha256 <成片摘要> --confirm
python scripts\platform_delivery.py list
python scripts\graphic_brief.py --help
python scripts\gzh_deliver.py --help
python scripts\zhihu_deliver.py --help
python scripts\juejin_deliver.py --help
python scripts\toutiao_deliver.py --help
python scripts\csdn_deliver.py --help
python scripts\weibo_deliver.py --help
python scripts\x_deliver.py --help
python scripts\x_longform.py --help
python scripts\graphic_daily.py --help
python scripts\graphic_operations.py --help
python scripts\bundle_draft.py --help
python scripts\graphic_studio.py --help
```

- `video_deliver.py dispatch` 会运行外部上传器，必须同时给出 `--execute` 和运营授权（`--grant`）；
  缺任一项时它只打印将要执行的 argv。
- 图文交接用 `graphic_brief.py`，再调用一个 `scripts/*_deliver.py`。`--from-upstream` 会保存仓库内相对路径，
  因此目标目录可以与上游项目分离。批量清单必须命名为 `daily-manifest.json`，位于 `projects/_local`；
  批量审稿和交付都会消费 `graphic_daily.py plan` 的阻断结果。执行批次每次只选一个账号，且需在逐个平台核对
  当前实际登录 handle 后，为每个平台提供 `--confirm-account platform:actual_handle`；handle 必须与清单的
  `platform_account` 完全一致。回执记录期望值、观察值和 `machine_verified: false`，表示操作者现场核对，
  不宣称已由机器验证平台 handle。平台预演模式拒绝 `--regen-cover` / `--regen-images`；先运行
  `graphic_image.py generate`，完成绑定图片摘要的人工目视验收，再运行交付且不带重新生成参数。
  执行模式显式重新生成后，图片验收门会阻断草稿创建，需先完成验收再重新交付。不要使用 `graphic_deliver.py --all`。
  该入口与 `platform_delivery.py dispatch` 在 Playwright 或桥接之前失败即关闭（`DEPRECATED_ENTRY_POINT`）。
  `login --then-deliver` 被拒绝。
- `graphic_daily.py plan` 只读。先用 `graphic_daily.py scaffold --manifest <path>` 预览，再加 `--confirm` 创建缺失目标；
  它不会覆盖现有文件，会把共享素材复制到各目标的 `assets/shared/`。交付后用 `handoff-review` 预览/确认回执与稿件摘要，
  指标复盘用 `metrics-review --windows-json '{"T+24H":"ORGANIC_OBSERVATION_RECORDED",...}'`；两条记录命令都需 `--confirm` 才写 manifest。
  `graphic_operations.py` 登记人工发布；草稿回执不是发布。
  `bundle_draft.py` 与 `graphic_studio.py` 不发布。
- `gzh_workflow_run.py` 只是只读诊断，不是公众号交付路径。交付用 `gzh_deliver.py`。
- 公众号 attempt 卡在对账时，取完整 64 位 `attempt_sha256`；人工确认后台确实没有草稿后运行
  `draft_attempts.py supersede --store wechat --attempt <sha256> --reviewer <姓名> --reason <原因> --confirm-no-draft`，
  只授权一次重试。若已保存 draft ID，应先 verify，不得授权重投。
- X Articles 长文草稿支持经 `wechatsync:x` 同步到 `https://x.com/compose/articles/edit/<id>`（仅建草稿不发布，需账号已开通 X Articles 并在 `.runtime/wechatsync-browser` 中登录 `x.com`）：可用 `python scripts/x_longform.py <project> --id <id> --sync-draft` 或 `python scripts/x_deliver.py --project <dir> --id <id> --sync-article-draft --execute`；批量交付 `batch_deliver.py` 会在检测到 X Article 目标时自动归入 Stage 3 共享 `bridge_session()`。280 字短推文与 Thread 仍保留原手工交接包。
- 上传器与 `wechatsync` 桥接位于被 gitignore 的 `.runtime/` 树，经进程边界调用，绝不被导入。

## 5.9 公众号工作流状态

```powershell
python scripts\gzh_deliver.py --help
python scripts\gzh_runtime.py status
```

`gzh_workflow_run.py` 只读诊断，不是交付步骤。

`gzh_workflow_run.py` 运行只读链路（运行时依赖 → 身份 → 矩阵校验 → 洁净室检查 →
SDK 适配器自检 → 10 项门禁检查）并写出状态回执。它从不推进门禁，被阻断的门禁会
带上真实错误数上报。`gzh_runtime.py` 保持 `VERIFY_ONLY`：`execution_authorized` 与
`publish_authorized` 恒为 false。

## 5.10 MiniMax 付费请求状态与恢复

每个 MiniMax 计费请求都把持久租约写入机器级状态目录：Windows 为 `D:/Data/ContentOps/billing`；POSIX 为 `$XDG_STATE_HOME/contentops/billing`（默认 `~/.local/state/contentops/billing`）。`CONTENTOPS_BILLING_STATE_DIR` 可以覆盖，但同一账号的所有进程/worktree 必须使用同一个目录。请求键包含非秘密账号作用域及请求指纹的 SHA-256。OS advisory lock 只协调同一机器、同一 OS 用户；它不是跨机器或跨用户的分布式锁。不要在机器间复制状态，也不要为了重试直接删除状态文件。

进程退出会释放锁，但租约状态会保留：

- `RESERVED`：本地预留已创建，尚未进入传输层；若没有矛盾的 attempt 证据，同一请求可重新进入。
- `RUNNING`：请求可能已发送，结果未知。运行 `python scripts/paid_lease.py status --key <key>`；若 `active: yes`，说明仍有进程持锁，不得接管。孤儿状态仍保持阻断，直到恢复已有任务或基于证据对账。
- `DEFINITELY_NOT_SUBMITTED`：有正面本地证据证明本次请求未发出，或操作员用记录的证据对未知请求完成了人工对账。CLI 非零退出**不能**证明未提交。
- `AMBIGUOUS`：请求可能已到 Provider 或已计费；禁止自动重发。只有租约处于 `RUNNING` 且私有任务记录已验证时才能恢复 H3 任务；`AMBIGUOUS` 的 H3 记录只能通过 `claim`（产物已在盘上）或有证据的人工对账解除。
- `SUCCEEDED`：已记录结果摘要；原生 T2A 还绑定了 WAV 文件名和摘要。状态是机器级而产物按输出根存放，因此在另一个 worktree 写入的记录会报告“绑定文件不在本输出目录”，而不是直接复用。缺失或不匹配时阻断，不静默重生成。仅部分 Provider 支持 `--force` 作为明确的第二次付费生成。

恢复控制台（只有带 `--confirm` 的命令会修改持久租约状态）：

```powershell
python scripts\paid_lease.py list
python scripts\paid_lease.py orphans
python scripts\paid_lease.py status --key <64位十六进制请求键>
python scripts\paid_lease.py orphan --key <key> --operator <姓名> --reason "进程已退出" --confirm
python scripts\paid_lease.py claim --key <key> --artifact <已持久化音频.wav> --operator <姓名> --reason "已核验付费产物" --confirm
python scripts\paid_lease.py reconcile --key <key> --operator <姓名> --reason "查询 Provider 任务" --evidence "无匹配请求；余额快照未变化" --evidence-source "Provider 控制台，2026-12-12" --confirm
# 仅当 RUNNING 记录没有 task reference、且恢复记录无法指向可用任务时：
python scripts\paid_lease.py reconcile --key <key> --operator <姓名> --reason "任务不可恢复" --evidence "..." --evidence-source "..." --running-without-task-ref --confirm
```

`orphan` 仅在互斥锁已释放、且 RUNNING 记录没有 task reference 时，将其转为 `AMBIGUOUS`；它不会授权新的 create。活跃进程持锁时不能接管。有 task reference 的 RUNNING 必须由 Provider 集成恢复原任务（H3 会继续同一个任务，绝不创建替代任务）。`claim` 把现存文件的实际 SHA-256 绑定到 RUNNING/AMBIGUOUS 请求；操作前必须检查文件及其来源，且带 task reference 的 RUNNING 必须恢复原任务而不是被 claim。`reconcile` 必须记录操作员、理由、证据本身以及证据来源；单纯声称没有计费会被拒绝。它会把状态记为 `DEFINITELY_NOT_SUBMITTED`，但这仍是人工判断，不代表协议层 exactly-once 证明。若 Provider 无法提供可信证据，就让请求继续阻断。

Speech、Image 和 Native TTS 没有 Provider task ID 可恢复。硬杀进程可能留下 RUNNING；捕获到的 `KeyboardInterrupt` 会转为 AMBIGUOUS。Native TTS 会先持久化付费 WAV，再写 SUCCEEDED；在原子 rename 之后、写成功状态之前崩溃，可用 `claim` 恢复 `activation-raw.wav`；已有 SUCCEEDED WAV 只有在摘要匹配时才会复用。若崩溃发生在写文件与 rename 之间，会留下 `activation-raw.wav.partial`，脚本不会忽略它：确认它是完整的 RIFF/WAVE 文件后，改名为 `activation-raw.wav`，记录其 SHA-256（此时没有更早的摘要可比对），再对它执行 `paid_lease.py claim`；若是截断片段，先核对 Provider 账号再决定是否重发。恢复命令本身不会调用 Provider。H3 先写恢复标记、再写私有任务记录、最后绑定 task reference；重启后继续同一任务，命名了标记或引用的 RUNNING 记录不能用 `orphan` 丢弃；若该记录已无法指向可用任务，用 `paid_lease.py reconcile --running-without-task-ref` 并附证据解除。所有 Provider 都只保证同一请求键不会被系统自动重复 create，不声称 Provider 协议提供 exactly-once。

机器级共享仍要求同一 OS 用户及一致的 `CONTENTOPS_BILLING_STATE_DIR` 配置。不同机器或不同 OS 用户互不协调，不应并发使用同一账号/请求。

## 6. 开发门控

```bash
python scripts/dev_check.py
```

依次运行：仓库策略 → 子进程策略 → Skill 引用 → 文档 → i18n → 冒烟测试 → 空格检查。

## 6.1 Skill 引用完整性

```bash
python scripts/check_skill_references.py
python scripts/check_skill_references.py --json
```

五个已安装的内容 Skill 引用了未合并分支上的代码。`runtime/content-skill-status.json`
记录了每一条这样的路径；当记录与当前检出不一致时检查失败：未记录的悬空引用、
已经落地（记录过时）的引用，或标记为已合并却缺少代码的 Skill。没有共享 Skill 库
的主机（CI）会跳过引用扫描，只运行“记录与分支”的一致性检查。

这里失败意味着记录需要更新——当某一层落地后，也意味着该能力现在可以在
`runtime/skill-registry.json` 中声明。

## 6.9 成片与人工发布

V1 与交付层都**不自动发布**。成片在 `final/` 下：V1 引擎写 `final/easel.mp4`
（跑过诊断引擎时另有 `final/fallback.mp4`）；受门禁的生产路径
（`make_content.py` → `produce_video.py` / `m5_production.py`）写
`final/<slug>.mp4`。每个独立账号/平台制作槽只消费当前 STRICT 选中的实际成片，
不按目录文件名猜测。打开当前成片、接触表和本期平台文案，由本人填写现有审片
评分卡：具名、带时区审核时间、八项分数、总分至少 80 且无硬伤、decision/state
为 APPROVED、production_ready 为 true。不要复制旧审批或手填指纹；本期成片、
质检、证据、Bundle 或文案改变要求重新核准。

`pack --thumbnails` 生成本地交付包；本人使用原生编辑器核查后发布。母项目适配索引、
`video_deliver.py status` 与 `ops_brief.py` 使用同一当前状态和下一步，未知外部结果
须先人工核实，禁止重发。真实人工发布之后，按上面的 `record` 完整命令登记；此为
具名操作者证据，不等于已联网核验。未识别的分享链接、未验证的作品 URL 类型须
另行人工核对。`status --metrics-dir` 可读指定的现有授权同龄指标目录，缺值仍 UNKNOWN，
旧 metrics-review 文件不证明本期复盘。工具 exit0 不是发布。

## 6.10 X 日常运营

`scripts/x_daily.py` 在同一套 X 把关之上回答“今天状态如何、下一件事是什么”，从不发布，也不调用 X API。

```bash
# 当日状态：额度、草稿判定、声称已发布但无 URL 的行、到期的 T+24H/T+72H/T+7D 窗口，以及唯一的下一步动作。
python scripts/x_daily.py status --project projects/x-growth-en

# 给单条记录评级；把 READY 的记录打成人工粘贴/上传包。
python scripts/x_daily.py review --id 20261030-001
python scripts/x_daily.py package --id 20261030-001

# 真人发布后记录真实状态 URL（委托 scripts/x_post.py --mark-published；非 x.com 状态 URL 会先被拒绝）。
python scripts/x_daily.py publish --id 20261030-001 \
    --url https://x.com/<handle>/status/<digits> --reviewer <name>

# 追加一次观测快照。未观测的指标直接省略；留空必须给 --missing-reason，0 表示观测到的零。
python scripts/x_daily.py metrics --id 20261030-001 --age-window T+24H \
    --source x_analytics --impressions 1200 --likes 12
```

任意命令加 `--json` 输出完整回执。`status` 还返回 `queue` 汇总（待处理草稿、待登记发布 URL、待采指标、候选数）与 `missing_inputs`，逐条说明真正缺失的输入。`discover` 在给定 `--editorial-dir` 时组合本地选题规划器；否则离线运行按账号限定的热点路由：只生成计划并读取本地缓存，不联网，没有可用来源时如实返回空列表并附 `missing_inputs`。

同一组服务函数也供本地工作台使用：`python scripts/editorial_workspace.py --x-project projects/x-growth-en` 渲染只读的 X 日常面板（加 `--x-review-id <id>` 查看单条复核）。UI 按错误码显示服务拒绝，绝不显示虚假成功。服务层还可把草稿绑定到 `ContentIntent`（`start_topic`/`draft_post`；换主题不能复用旧审批），并返回回复草稿建议（`draft_reply`），它不会写入 `posts/` 或 `posts.csv`；账号 DNA 未声明长文格式时返回 `NOT_SUPPORTED`。

## 7. Easel 上游监控

```bash
python scripts/check_easel_upstream.py
```

## 8. i18n 一致性检查

```bash
python scripts/check_i18n.py
```

## 9. media-use 素材（可选）

需要 `~/.agents/skills/media-use` 固定版本技能与 Node ≥ 22（HyperFrames 官方 CLI 下限）。**默认不授权网络、付费供应商、跨项目复用或自动发布。** 可信运行时只证明执行了什么，不授予任何发现素材的许可证。

```powershell
python scripts\media_use_adapter.py status
python scripts\media_use_adapter.py doctor

python scripts\media_use_adapter.py candidates --type image --project projects\<slug>
python scripts\media_use_adapter.py resolve --type sfx --intent "soft transition" --project projects\<slug>

python scripts\media_use_adapter.py adopt --project projects\<slug>
python scripts\media_use_adapter.py import --type image --record-id img_001 `
  --license "CC-BY-4.0" --attribution "..." --project projects\<slug>

python scripts\media_use_adapter.py verify --project projects\<slug> --path assets\pic.png

python scripts\media_use_adapter.py demo --project projects\media-use-demo
```

退出码：`0` 完成，`2` 用法错误，`5` 被阻断／需要人工决定，`1` 意外失败。授权开关（`--allow-network`、`--allow-paid --budget`、`--allow-cross-project`、`--allowed-provider`）必须显式给出，默认关闭。

`import` 拒绝空 `--license`。media-use 记录本身没有许可证字段，因此许可证必须由人决定，不能被默认填充。

### 运行时信任（任何外部调用前必需）

必须同时具备两层，任一层都不能替代另一层：

- `runtime/media-use-runtime-baseline.json` —— 提交到仓库并由所有者批准
  （2026-10-31，仅限离线范围）。批准是记录在文件里的人为决定；它不会安装运行时。
- 本机生成的锁 —— 绝对路径、node 哈希、逐文件哈希，以及已批准基线的摘要 —— 由
  `CONTENTOPS_MEDIA_USE_RUNTIME_LOCK` 指向，绝不提交。

干净检出的机器在生成机器锁之前仍拒绝执行。基线批准记录一旦变化，基线文件摘要也会
变化，之前生成的锁将不再匹配：任何批准变更后都要重新生成锁。不要通过手工编辑锁来
让它匹配新基线。

在一台机器上准备一次：

```powershell
# 1. 人审查证据后批准已提交的基线
python scripts\media_use_runtime.py approve --approved-by "Your Name"

# 2. 安装已批准的发布（唯一需要联网的步骤）
python scripts\media_use_runtime.py install --runtime-dir D:\Data\contentops-media-use --node D:\Toolchains\node\node.exe

# 3. 生成机器锁，并与基线比对验证
python scripts\media_use_runtime.py lock --runtime-dir D:\Data\contentops-media-use --node D:\Toolchains\node\node.exe --out D:\Data\contentops-media-use\runtime-lock.json

# 4. 通过生产适配器执行本地、离线操作
python scripts\media_use_runtime.py selfcheck --lock D:\Data\contentops-media-use\runtime-lock.json --project projects\demo
```

```powershell
$env:CONTENTOPS_MEDIA_USE_RUNTIME_LOCK = "D:\Data\contentops-media-use\runtime-lock.json"
python scripts\media_use_adapter.py status
```

`install` 使用仓库内的 `runtime/media-use-package-lock.json` 执行
`npm ci --ignore-scripts`；该文件的 SHA-256 必须等于基线的
`dependency_lock_sha256`，依赖树不同即被拒绝。

`status` 每次都会重新哈希整棵运行时树，并报告 `TRUSTED_RUNTIME`、
`RUNTIME_MISSING`、`INTEGRITY_MISMATCH`、`VERSION_MISMATCH`、
`BASELINE_MISMATCH` 或 `DEPENDENCY_UNVERIFIED` 之一。重新生成锁永远不会批准发布。
没有可信锁时，项目内本地导入仍然可用，但所有外部调用都会被拒绝。

### 升级或回退 HyperFrames

升级是显式、经过审核的变更；适配器从不自动更新。

1. 更新 `runtime/media-use-runtime-baseline.json` 中的版本、官方 SRI、依赖锁摘要与包树摘要。
2. 人工审查证据后运行 `python scripts\media_use_runtime.py approve --approved-by "<name>"`。
3. 安装到**新的**运行时目录（不要覆盖可信目录），再执行 `lock` 与 `verify`。
4. 离线运行 `selfcheck`，再运行 `tests/test_media_use_adapter.py` 与 `tests/test_media_convergence.py`。
5. 将 `CONTENTOPS_MEDIA_USE_RUNTIME_LOCK` 指向新锁。

回退：保留旧的运行时目录与其锁，把环境变量指回旧锁，并验证它针对生成时的基线报告
`TRUSTED_RUNTIME`。绝不要手工编辑锁或逐文件哈希。

### M5 自动获取素材

在 `projects/<slug>/project.yaml` 里声明一次，主入口就会自动解析，无需单独调用 media-use：

```yaml
media_use:
  enabled: true
  mode: local-only
  requests:
    - {id: hero, kind: image, intent: "...", rights: {license_id: OWNED-BY-OPERATOR, source_url: OWNED, reviewed_by: me, reviewed_at: "2026-10-31", review_evidence: assets/hero.rights.json, attribution: "owner capture", synthetic: false}}
    - {id: bed, kind: bgm, intent: "...", volume: 0.18, rights: {license_id: OWNED-GENERATED-LOCAL, source_url: GENERATED, reviewed_by: me, reviewed_at: "2026-10-31", review_evidence: assets/bed.rights.json, attribution: "generated tone", synthetic: true}}
    - {id: click, kind: sfx, intent: "...", at: 6.15, volume: 0.55, rights: {license_id: Pixabay-Content-License, source_url: "https://pixabay.com/sound-effects/", reviewed_by: me, reviewed_at: "2026-10-31", review_evidence: assets/click.rights.json, attribution: "Pixabay", synthetic: false}}
```

```powershell
$env:CONTENTOPS_MEDIA_USE_RUNTIME_LOCK = "<本机已验证的锁>"
python scripts\m5_production.py projects\m5-media-use
```

`stage_media_use` 在素材门控之前执行 `adopt → resolve → import_record → verify`。
视觉导入会进入 `sources/assets.json` 校验；BGM 与 SFX 写入 `script/storyboard.json`
（`bgm`、`bgm_volume`、`sfx[].at`、`sfx[].volume`），由钉死的 Easel 合成器混在旁白之下。
`at` 必须落在旁白时间轴内，重复的音效放置会被拒绝。不会调用任何供应商。
运行时锁缺失或不匹配时，运行以退出码 `4` / `BLOCKED` 停止。`project.yaml`
没有 `media_use` 块的项目行为完全不变。

### 隔离 Easel 演示不等于原始运行时

media-use 演示通过另一套已验证的 Easel 运行时合成。演示成功与 QC `WARN` **不**表示
原始 `.runtime/easel` 检出已健康或已恢复；那仍是一个独立的完整性问题是。

运营策划 V1（#216）：本地需求与同行案例、建议选题评分、成本分级、原生变体、日历与系列规划；不改变研究、版权或发布门禁。详见 [EDITORIAL-OPS.md](EDITORIAL-OPS.md).

#211/#208 候选分支：从现有已审核 VIDEO 文案逐字派生 GRAPHIC_TEXT，共享文案 ID、研究/文案摘要、Bundle、claim/evidence 绑定；独立素材与审核。新增六个非 X 平台离线打包入口，不创建平台草稿、升级状态或发布。X 与小红书图文排除；当前仅同仓 projects/、同 Bundle、同账号 treatment、同主题的逐字派生，已通过 PR #219 合并到 `main`（12f9065d）；#211/#208 仍开放，等待真实双格式验收。 命令：`python scripts/shared_copy.py --source projects/<video> --project projects/<graphic>`，图文输入使用 `shared-copy.md` 和相同审核标题，经原 graphic_package.py 打包；`python scripts/graphic_offline.py --project projects/<graphic> --platform wechat_article --platform zhihu`。

### 本地视频增长诊断

运行 `python scripts/editorial_diagnostics.py --help`，范围参数示例见 [EDITORIAL-OPS.md](EDITORIAL-OPS.md)。只读已有 platform-learning CSV，输出描述性 JSON，不是批准、平台取数或发布。

使用 `python scripts/editorial_daily.py plan --day YYYY-MM-DD --minutes 90` 获得本地排产建议；`rubric` 和 `review` 子命令提供绑定草稿的人工传播质量清单。见 [EDITORIAL-OPS.md](EDITORIAL-OPS.md)。不自动路由或批准。

使用 `python scripts/editorial_issue_signals.py search --help`，按 [EDITORIAL-OPS.md](EDITORIAL-OPS.md) 示例预览公开 Issue，再人工确认登记需求观察。不登录账号，不自动采集或发布。

视频数据覆盖诊断：`python scripts/video_metric_coverage.py --help`，只读核对已有发布索引与指标，累计/未知流量不改标自然流量，见 EDITORIAL-OPS.md。

创作实验可在 plan 时预注册 --min-primary-ratio 与 --min-quality-per-hour-ratio，复盘不得事后修改阈值；见 EDITORIAL-OPS.md。

原生文案改写试点：`python scripts/native_editorial_draft.py --help`；使用现有已核验的共享图文包，流程见 [EDITORIAL-OPS.md](EDITORIAL-OPS.md)。审核预览不是生产输入。

同行表达手法研究：`python scripts/editorial_peer_patterns.py init`，人工标注后执行 `review`。见 [EDITORIAL-OPS.md](EDITORIAL-OPS.md)，不自动爬取。

可选生产成本范围：`python scripts/make_content.py run --project projects/<project> --mode STRICT --lane L2 --dry-run`。见 [EDITORIAL-OPS.md](EDITORIAL-OPS.md)。L1 仅现有图文，L1/L2 禁止额外生成素材及 H3，L3 保留已有门禁。不保证工时或额度，不静默降级。

每日运营工作台：`python scripts/editorial_workspace.py --day YYYY-MM-DD --minutes 90`；在现有可编辑工作台显示只读排产、需求计数与延期原因，见 EDITORIAL-OPS.md。

系列排期：`python scripts/editorial_series.py schedule --help`，按 EDITORIAL-OPS.md 示例查看每周计划缺口和现有选题来源重复提示，不代表实际发布。

原生改写离线交付：native_editorial_draft.py approve 后 export（见 EDITORIAL-OPS.md）；人工复核实际预览，检查证据与素材，不发布。

本地生命周期：editorial_lifecycle.py init/status；工作台可选 --metrics-dir .local/platform-learning 展示同一视图。见 EDITORIAL-OPS.md。

**交接前核对实际时间轴。** `qc_video.py --video <name>.mp4` 与 `video_deliver.py plan/pack/status` 重读真实画帧时刻；`VIDEO_TIMELINE_INCOMPLETE` 需重新渲染而非改容器时长。已声明完整底音的场景若音轨缺失或过早结束，在烧字幕后替换旧成片前阻断；主动静音保持静音。原声混合只取已声明且获权的素材，真实试听/许可另验。

遇到 `UPSTREAM_CURRENT_RUN_OUTPUT_REQUIRED` 不要复用旧运行时 `outputs/<topic>/final.mp4`：进程结束却没有本次新文件。按原入口恢复缺少的声明素材或重跑；既有项目成片与此前的历史中间件保持不变。遇到 `COMPOSE_INPUT_CHANGED` 或 `M5_COMPOSE_ATTEMPT_IDENTITY_REQUIRED`，先核当前分镜和素材后重新运行，不转移旧审核。`compose.json` 记录尝试编号、实际使用素材指纹、晋升输出摘要；仅清理当前尝试的临时中间件。

遇到 VIDEO_PROJECT_BUSY，另一个协作写入/打包已占该项目，勿重复启动或删锁。VIDEO_PRODUCTION_RECOVERY_REQUIRED 表示检出中断生产；核对现有输入后按原生产入口重跑，它在新作业开始前恢复上一规范版。旧回执若缺最终身份绑定，需完整重跑。头像横版阻断须本人选择确认不使用头像的方案或以后实际原生横版书签，不静默取消需求。独立 QC 已共享项目锁，仍须区分诊断回执与已审规范版。

### 视频视觉设计预演（正式渲染前）

走完既有预研究及本人 Grill Me 审核，先明确每个镜头要解释/证明什么。
机制科普用可信定义与可复算数字的原创建图；工具实测用真实来源、命令输出
或权利清楚的录屏，不虚构界面。延续账号 DNA 与相邻镜头中的同一视觉对象；
声明须横/竖时原生重排，不拉伸或模糊填充竖片。

内部视觉诊断可使用手动准备、已锁定的 HyperFrames 0.8.222，走其
`init --skip-skills --skip-transcribe`、本地字体/GSAP、`check` 指定关键时刻、
无音频输入的 `render --format png-sequence`。如需静音审片文件，仅对实际
渲染帧 `-an` 编码。此为实测可用的独立视觉工具，#423 接入显式本地短镜头导入（不执行 HTML）；
当前 media-use 的锁定版本不是一般视频执行授权。不另建旁路生产线、不调用
配音/音乐/音效、不执行不可信下载作品；预演在本地，与公开发布隔离。正式
交审前检查实际解码的手机画面、公式字形（根号、上下标）、转场、证据遮挡
和停留节奏。缺运行环境则 BLOCKED。

遇 `AUTO_MOTION_SEMANTIC_TOO_DENSE`，复用已有 `visual_shots` 分镜安排，
逐操作分配有意义的时长，或显式使用可信定义绑定的数学镜头。自动镜头不再把
Attention/Transformer 文案画成无关 LoRA、量化或显存图，也不从名称列表推断
Q→K→V 或编造矩阵。Manim/Remotion 既有 clip 路径用于 B站原生横版前，仍需
实证其原生横屏能力，不将硬竖屏当已打通。

HyperFrames 本地短镜头接入（#423 候选）：项目明确选择
`motion.backend: hyperframes`、`motion.shot_plan`，按
[动画接入契约](PRD-ANIMATION-SKILLS-INTEGRATION.md)登记独立原生横/竖静音
MP4。现有素材、事实、技术质检与真人审核仍是同一条主链。导入不执行 HTML、
不代表运行时获准或作品通过；缺少、改变来源/画幅/镜头计划或实际时长不合时
明确阻断。真实配音、逐镜人审、平台发布仍未验。


### Draft #423：逐句判音、双语字幕与真实听审

新平台槽或共享 Bundle 视频经 Grill Me、研究、文案审核后，在已有
`script/lines.json`（或历史直接入口 `script/script.json`）逐句填
`pronunciation: []` 表示未识别特殊读音；或
`[{"anchor":"这一行","reading":"zhè yì háng","reason":"矩阵的行"}]`。
“行走 / xíng” 属另一句，不做全局替换。口播文字中的 anchor 必须唯一且不重叠，
不改原文字幕。技术名词、版本号也按此范围记录。

同一审核稿填 `caption_zh`、`caption_en`，桥接自动拼接 `中文 / English` 单行；
确需单语，用 `caption_exception` 留具体原因与对应语言，不强制假翻译。
超目标版式宽度时缩短/拆句并复审，不缩成小字、不截断；中英独立 SRT 共用实测时钟。
逐句等量、有效正时长、顺序不重叠，严格 ASS 拒绝重叠、舍入归零及换行；
程序门不代表真人翻译/手机可读性验收。

`make_content.py answer --narration existing` 显式选择项目内
`assets/voice/reviewed-input.wav` 和 `receipts/reviewed-narration.json`，
都不入 Git。原回执须提供实际 `sha256`、`text_sha256` 和
`lines`（`line_id`、`start`、`duration` 对齐实测）。
有特殊读音时使用只读
`m5_production.py <project> --check-pronunciation --narration-audio <file> --narration-receipt <file>`
取得当前 review material；实际听审人将其及
`method: HUMAN_LISTENING`、`decision: ACCEPTED`、具名 reviewer 与含时区的 reviewed_at
写入 `pronunciation_review`。不得编造听审人、音源或时间。未验收 SAPI/MiniMax 逐句控制能力，
此类任务只接受已获权、本地真实听过的音源；变更脚本锚点、读音、时序、音频或字幕轨道，
相应旧证据立即失效。该机制不是已经实现自动纠音、拟真语音或真人听审。

ASR 检测和真人听审各自独立：即使有具名听审，未获权检测仍阻断账号正式制作；
历史无声明项目仅保留原有历史语义，不冒充新作品验收。


### Draft #423 主体/补镜（A/B-roll）专项

见 [SPEC-VIDEO-AROLL-BROLL.md](SPEC-VIDEO-AROLL-BROLL.md)。在本人审核的
`script/lines.json` 口播 beats 旁声明有序 `visual_shots`：每镜唯一 shot_id、
segment_id 对应口播；`roll: A_ROLL | B_ROLL`；`visual_role: proof | demo | explain | context | transition`；
`motion_mode: SOURCE | ANIMATE`；`visual_focus` 说明本镜让观众理解什么。
新平台独立槽须有明确选择；素材仍由原 `script/asset-map.json` 指认，桥接不丢镜。
不强制露脸、不强制插补镜；专业解释动画可作叙事主体，但非实测证据。
库存素材只能作具备许可的 context/transition B-roll，不能冒充主镜或事实证据。
原始录屏中的 crop/trim 声明不是实际脱敏，不能通过手改权限入镜。
SOURCE 保留原选材，ANIMATE 仅处理明确的镜头；使用本次实际选中素材，按解码画轨测可用窗口，
短片不能循环/冻帧冒充长证明。显式镜头跟随已审旁白（dub），不得误混入原声。
当前选片、时间窗及素材绑定改变须重新验收。录屏实体派生已接入本 Draft 的程序主链；真实录屏和完整的本人脱敏、权利审查、图库实际许可、
真人完整音画及平台验收仍然独立，不宣称已完成。

#### AB05 录屏 → 实体派生 → 可用画面（Draft #423）

使用实际目标平台的本地私有项目。1024 允许裁切录屏，未来智能仍禁止手动录屏。
先登记本人提供的真实原件，绑定经核实的事实和录屏展示来源；再选取真实空间/时间范围：

```sh
python scripts/ingest_recording.py --project <本地项目> --file <本人录屏> --claim C-01 --source-ref <录屏来源> --crop 32,24,64,48 --in-ms 500 --out-ms 2500
python scripts/ingest_recording.py --project <本地项目> --derive-from <原件ID> --in-ms 1000 --out-ms 2500 --redact 16,12,16,16
```

裁切、遮挡使用偶数像素，遮挡是裁切后的坐标；目前仅支持已明确归一化、零起点、正方像素、无旋转、
恒定帧率录屏。未知或变帧时钟阻断，不自动补帧。派生只有静音画轨，旁白仍走独立已审音源。
完整观看准确的派生片后，由本人填写输出中的 `unapproved_review_template`（建议本地权利记录路径）：
具名、时间、实际媒体许可，完整审片、隐私清除、事实语境保留和画面使用权；不可代签或自动填 true。

```sh
python scripts/ingest_recording.py --project <本地项目> --register-cut <派生ID> --review-evidence receipts/recording-derivatives/<派生ID>.review.json
```

已登记派生 ID 才能填入原 asset-map 与同一事实的 SOURCE 镜头，原件、旁路别名、原件音轨不能入镜。
源/事实/审核/转换参数与真实派生改变即失效。真实本人录屏和完整审核仍必需，不授权发布。


#### AB06 本地图库 B-roll 选镜（Draft #423）

先声明本期 B_ROLL 的 context/transition、SOURCE 及用途，后查候选；不触发外部请求。
只接收本人已合法取得的本地静音文件和真实官方来源身份：

```sh
python scripts/make_content.py broll --project <本地项目> --action plan --shot-id <镜头ID> --seconds 1 --kind video --keyword "<镜头用途>"
python scripts/make_content.py broll --project <本地项目> --action import --file <本地静音片.mp4> --provider pexels_videos --provider-id <来源ID> --source-url <官方源页> --author "<作者>" --license Pexels-License --shot-id <镜头ID> --seconds 1
python scripts/make_content.py broll --project <本地项目> --action review --asset-id <素材ID> --shot-id <镜头ID> --seconds 1
python scripts/make_content.py broll --project <本地项目> --action select --asset-id <素材ID> --shot-id <镜头ID> --seconds 1 --review-evidence <项目内审核路径>
```

完整观看实际素材后由真实审核人填写未批准权利模板，核实第三方许可、关联语境、无误导背书及独立素材原样分发。
禁止代签、原声、补帧循环/重复库存视频和冒充 proof/demo，实测画幅、字节及片段时长须与本期用途一致；
更新现有 asset-map 及作者分镜，未选库存不影响当前成片。更换素材、用途、权利及镜头重新核验。
真实图库API与自动下载仍阻断；本地测试不替代真实供应商权益或平台验收。

#### AB08 — 唯一正式视频入口 / Canonical video entry (Draft #423)

`account_route.py` → `make_content.py answer/check/run --mode STRICT` (internal produce_video/M5) → `video_deliver.py` local manual handoff. An approved shared Bundle + brief is a mother, not a platform film: `platform_adapt.py plan/prepare` gives independent native children. 1024 has five declared local targets including Kuaishou; Future Intelligence has three (Bilibili native horizontal). Kuaishou remains spec-only; YouTube is unassigned. No verified video draft or external posting; actual audio/listening, production quality, owner and platform validation remain blocked/NOT_RUN. See [SPEC](SPEC-VIDEO-AROLL-BROLL.md).

#### AB07 local ASR / 本地口播检测 (Draft #423)

For current accounts, prepare the one reviewed local runtime and the exact permitted `reviewed-input.wav` plus `reviewed-narration.json` using [ASR-BACKCHECK](ASR-BACKCHECK.md). `make_content check` enforces both; the current cue helper can provide unsigned local-ASR source material. No online TTS/ASR or native-shot sound is enabled. Actual complete-video listening remains independently signed. The current A/B plan includes account `dna_role`; actual verified recording share and measured static holds are hard gates, and the creator reviews any default composition drift. Do not call a silent clip or typed receipt a publishable work.

Final A/B-roll handoff: see [SPEC §9–10](SPEC-VIDEO-AROLL-BROLL.md). Use the existing project-local reviewed narration and exact offline detector before formal composition; arbitrary/natively mixed source audio cannot replace it. Native speaking-camera audio requires an authorized continuous original plus real synchronization acceptance. Five platform types / eight account targets have local/manual workflow contracts only; verified native drafts 0/5 and live targets 0/8. Owner performs the native editing/publish, then supplies actual identifiable URL/time and same-age observations. No automatic website, upload, publication, paid or interaction action is enabled.
