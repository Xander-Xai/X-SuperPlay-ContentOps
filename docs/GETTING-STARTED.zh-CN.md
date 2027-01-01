---
translation_of: docs/GETTING-STARTED.md
language: zh-CN
translation_status: synced
---

# 创作者上手指南

[English](GETTING-STARTED.md) | [简体中文](GETTING-STARTED.zh-CN.md)

> 最后验证：2027-01-01（ADR-031 统一视频主链，Spec #582，T4 #586 / T5 #587：下文视频路径改为单一 HyperFrames 0.10.84 v2 producer —— `make_content.py check` → `make_content.py run --mode STRICT` → `video_deliver.py pack`；旧 M5/V1/证据包命令已删除；`contentops.py next` 导航同一套统一回执；OSS 子命令与 Phase 2 默认关闭边界不变）。本文只陈述离线、只读事实；下方所有实机平台步骤均为 `NOT_RUN`。

本指南面向从空仓库走到每周运营闭环的自媒体创作者。它不替代
[RUNBOOK](RUNBOOK.md)，而是给出最短的正确路径，并用
`scripts/contentops.py` 告诉你下一步该运行什么。

所有命令背后只有一条铁律：**CLI 永不自动审批、永不发布、永不花钱、永不编造状态。**
每个人工门禁都由真人签字，发布由本人在平台手动完成，然后如实登记。

```bash
# 随时询问「我在哪个阶段、下一步唯一该跑什么命令」：
python scripts/contentops.py next --project projects/<slug>
python scripts/contentops.py next --project projects/<slug> --json
```

`next` 只读取项目文件与回执：不创建文件、不修改文件、绝不自动审批任何门禁，
并且始终返回 `production_ready: false` 与 `publish_authorized: false`。

## 1. 从 0 到 1 的五步闭环

### 第一步 — 安装并体检环境

```bash
python -m pip install -r requirements.txt
python scripts/doctor.py
python scripts/contentops.py doctor          # 转发到同一个 doctor
python scripts/contentops.py status          # 离线汇总注册表、路由与本地健康
python scripts/contentops.py status --json
python scripts/contentops.py extensions --json    # 7 个 Phase 2 默认关闭接口，只读
python scripts/contentops.py diagnostics --json   # 脱敏诊断包，只读
python scripts/contentops.py breakdown --json     # 离线三层拆解（--srt / --asr-segments）
python scripts/contentops.py handoff-audit --json # Easel 交接 / AGPL 审计，只读
python scripts/contentops.py gzh-readiness --account x-superplay-1024 --content-version v1 --json
```

`contentops.py status` 完全离线：读取平台注册表（`1 INTEGRATED / 8 PLANNED`）、
7 条图文交付路由与本地就绪状态，不触网、不读取凭据。可选依赖
（`.[video]`、`.[graphic]`、`.[metrics]`）在 `pyproject.toml` 中声明。

同一入口还以只读方式转发到 OSS 辅助脚本（`extensions_status.py`、`diagnostic_bundle.py`、`content_breakdown.py`、`easel_handoff_audit.py`、`gzh_m1_readiness.py`），对应子命令 `extensions`、`diagnostics`、`breakdown`、`handoff-audit`、`gzh-readiness`；参数原样转发，实机步骤保持 `NOT_RUN`，Phase 2 接口保持默认关闭。

### 第二步 — 选账号建项目、预研与 Creator Grill

仓库登记的账号 slug 有 `x-superplay-1024` 与
`x-superplay-future-intelligence`（图文 + 视频 DNA）以及
`x-superplay-english`（X）。选一个；账号 DNA 决定走哪条生产线。

```bash
python scripts/new_project.py --slug my-video --title "My video" \
    --account-slug x-superplay-1024
python scripts/contentops.py next --project projects/my-video
```

任何新项目都从 `precopy-research` 开始，文案绝不先于预研：

```bash
python scripts/preresearch.py init --project projects/my-video
python scripts/preresearch.py intent --project projects/my-video  # 复制 router 的 ContentIntent
# 填写 00_preresearch/{project-reading.md,outline.md,evidence-list.json,boundary.md}
python scripts/preresearch.py check --project projects/my-video
python scripts/preresearch.py approve --project projects/my-video \
    --reviewer "<name>" --opinion "<你核实了什么>" --confirm
```

然后记录你自己的创作者观点。AI 只能提问并原话转录，严禁编造你的经历：

```bash
python scripts/creator_grill.py init --project projects/my-video
# 亲自回答 00_preresearch/creator-grill.md 的 Q1–Q4
python scripts/creator_grill.py check --project projects/my-video
python scripts/creator_grill.py confirm --project projects/my-video \
    --reviewer "<name>" --opinion "<你自己的回答>" --confirm
```

随后签署文案审核（绑定文案指纹的真人决定）：

```bash
# 视频 / 图文打包项目（script/ 或 draft.md）：
python scripts/copy_review.py projects/my-video --check
python scripts/copy_review.py projects/my-video --approve \
    --reviewer "<name>" --opinion "<你的判断>" --confirm

# 图文交付项目（brief.json + article.md）：
python scripts/copy_review.py projects/my-article --delivery --check
python scripts/copy_review.py projects/my-article --delivery --approve \
    --reviewer "<name>" --opinion "<你的判断>" --confirm
```

### 第三步 — 生产：7 平台图文本地打包 / 统一 HyperFrames v2 视频链

**图文线（7 平台）。** 先生成交付简报，再运行对应交付入口：

```bash
python scripts/graphic_brief.py --platform zhihu --account x-superplay-1024 \
    --out projects/my-article/brief.json
# 逐平台离线预检（不对外写入，不创建平台草稿）：
python scripts/gzh_deliver.py --project projects/my-article       # wechat_article
python scripts/zhihu_deliver.py --project projects/my-article
python scripts/juejin_deliver.py --project projects/my-article
python scripts/csdn_deliver.py --project projects/my-article
python scripts/toutiao_deliver.py --project projects/my-article
python scripts/weibo_deliver.py --project projects/my-article
python scripts/x_deliver.py --project projects/my-x --id <content-id>
# 多平台离线批量 dry-run：
python scripts/batch_deliver.py --manifest <manifest>
```

**命令边界。** 上面这些命令都是离线预检（offline preflight）：只校验 brief、
上游审校与本地产物并写入本地预览文件。创建平台草稿或交接包（`--execute`）
属于对外写入，必须获得**显式授权**，且正式批量执行还需要已审阅的
manifest 与具名确认。`contentops.py next` 默认只打印离线预检，绝不替你打印
或运行执行标志。交付回执只有在绑定当前已批准文案的有效交接状态时才成立
（例如带 `published: false` 且回读通过的 `DRAFT_READBACK`，或 `x` 的
`MANUAL_PACKAGE`）。缺失、空、失败、过期或范围不匹配的交付证据绝不会让项目
推进；回执无法核验时，请运行权威平台预检（或 `graphic_daily.py` 检查器），
不要手改回执。交付回执（例如 `zhihu-delivery-receipt.json`）是草稿/交接包，
带有 `published: false`，**不是**发布。

**视频线（统一 HyperFrames 0.10.84 v2 主链）。** 受治理的生产入口是
`make_content.py`；它与直接 CLI `render_video_v2.py` 调用同一个
`src/contentops/workflow/video_production.py` producer，写出
`receipts/produce-video.json`（`contentops.produce-video/v2`）、
`qc-report-<slug>.json`、`visual-gate.json`、待签 `human-review.json` 与参考
sidecar `assets/captions/default.srt`（成片字幕仍是原生 HyperFrames captions
轨）。旧 M5/V1/证据包链路已按 ADR-031 删除。`--preview` 只写入 `work/`：

```bash
python scripts/make_content.py answer --project projects/my-video --interactive
python scripts/make_content.py check --project projects/my-video
python scripts/make_content.py run --project projects/my-video --mode STRICT
python scripts/render_video_v2.py --project projects/my-video --preview   # 仅诊断预览，绝不写 final/
python scripts/qc_video.py projects/my-video           # 生成技术质检回执
python scripts/qc_visual.py projects/my-video          # 生成供人审看的联系表
```

视频只有经过真人观看并填写 `receipts/human-review.json` 才算审过，且必须绑定
当前 `video_target` 与 `video_sha256`（`decision: APPROVE/APPROVED`、
`reviewer`、`reviewed_at`、`scores`）。没有任何脚本会自动批准这个门禁。
交接打包使用 `python scripts/video_deliver.py pack --project projects/my-video`。

`python scripts/contentops.py next --project projects/my-video` 会替你走完这些
阶段：`precopy-research` → `creator-grill` → `copy-review` →
`produce` / `delivery` → `qc` → `human-review` → `publish-backfill` →
`ops-review`。

### 第四步 — 人工发布并回填真实链接

本仓库不替任何人发布。请在平台自己的创作者后台手动上传或发布，然后登记真实链接：

```bash
python scripts/publish_backfill.py --record --project projects/my-video \
    --platform zhihu --id <content-id> --url "https://example.org/post/real-url" \
    --published-at "<ISO-8601>" --confirmed-by "<name>" --artifact-sha256 "<sha256>"
python scripts/publish_backfill.py --verify --project projects/my-video \
    --receipt receipts/publish_backfill/backfill-zhihu-<id>.json \
    --method MANUAL_INSPECT --evidence "<screenshot-or-export>"
python scripts/publish_backfill.py --list --project projects/my-video --json
```

手工填写的链接只是 `PUBLISHED_RECORDED`（人报告的事实），不是
`PUBLISHED_VERIFIED`；只有独立回读才能升级为已核实。规范回执位于
`receipts/publish_backfill/backfill-<platform>-<id>.json`，使用与写入器相同的
校验规则。空、回读失败、未来时间或范围不匹配的回执不会让项目推进；边界无法
核验时，运行 `publish_backfill.py --list --project <dir> --json` 作为权威
检查器。视频发布也可以用 `video_deliver.py record` 登记。

### 第五步 — 周复盘

一旦存在经校验的发布回执，`contentops.py next` 就进入 `ops-review`：

```bash
python scripts/ops_brief.py                     # 只读今日运营简报
python scripts/ops_brief.py --json
python scripts/dual_draft_view.py --json        # 本地与远端草稿对账视图
python scripts/x_learning_loop.py init          # 本地 X 指标模板
python scripts/x_learning_loop.py analyze --window T+24H
python scripts/x_learning_loop.py route --decision ADJUST --reviewer "<name>" \
    --topic "<approved topic>" --evidence-url "<https source>" --confirm
```

`ops_brief.py` 与 `dual_draft_view.py` 严格只读。X 学习闭环只读本地 CSV，
不登录、不抓取、不发布。

### 运营与诊断工具箱（只读）

OSS 辅助脚本全部本地、只读、离线：不触网、不读凭据、不写文件，仅输出到 stdout。
可直接运行，也可通过 `scripts/contentops.py` 子命令（`matrix`、`extensions`、
`diagnostics`、`breakdown`、`handoff-audit`、`gzh-readiness`；参数原样转发）：

```bash
python scripts/contentops.py matrix --json          # 平台能力/限制/风险/证据矩阵
python scripts/contentops.py extensions --json      # 7 个 Phase 2 默认关闭扩展接口
python scripts/contentops.py diagnostics --json     # 脱敏诊断包
python scripts/contentops.py breakdown --srt <file> --json   # 或 --asr-segments <file>
python scripts/contentops.py handoff-audit --json   # Easel 交接 / AGPL 审计
python scripts/contentops.py gzh-readiness --account x-superplay-1024 --content-version v1 --json
```

**Phase 2 默认关闭规则。** 7 个扩展接口 `readonly_mcp_write`、`auto_publish`、
`multipost_bridge`、`online_scraper`、`auto_reply`、`proxy_fingerprint`、
`outbound_alerts` 均登记为 `default_enabled=false`。任何使用都需要显式、限定范围
且未过期的 `ExtensionApproval`，字段包括 `approved`（严格 `True`）、`approver`、
`platform`、`account`、`action`、`data_scope` 与 `expires_at`（带显式时区偏移的
ISO-8601 时间戳）；platform、account、action 必须完全一致。每个接口都提供风险摘要
与回滚步骤（用 `python scripts/extensions_status.py --json` 查看）；许可边界排除
CreatorHub、Postiz、MultiPost 外部代码与 vendored `gzh-design` AGPL 组件。设计批准
绝不启用任何接口：启用任一接口需要 Owner 另行明确批准，实机动作仍为 `NOT_RUN`。
详见 [OSS 能力接口](OSS-CAPABILITY-INTERFACES.zh-CN.md)。

## 2. 常见故障自救速查表（Troubleshooting & Recovery SOP）

每一种恢复都显式、可审计；没有一个是自动重试。

| 现象 | 含义 | 恢复步骤 |
|---|---|---|
| 草稿尝试为 `UNKNOWN` | 浏览器/桥接草稿调用中断，草稿可能存在也可能不存在。 | 用 `python scripts/dual_draft_view.py --state-root <attempt-dir> --json` 检查。存在草稿就登记：`python scripts/draft_attempts.py reconcile --attempt <64-hex> --reviewer "<name>" --url "<draft-url>"`（或 `--store wechat --media-id "<media-id>"`）。只有在确认没有草稿后：`python scripts/draft_attempts.py supersede --attempt <64-hex> --reviewer "<name>" --reason "<原因>" --confirm-no-draft`。禁止盲重试。 |
| 付费租约为 `AMBIGUOUS` | 已预留一次计费 MiniMax 请求，但结果未知。 | 先跑 `python scripts/paid_lease.py list` 与 `python scripts/paid_lease.py orphans`。用 `paid_lease.py orphan --key <key> --operator "<name>" --reason "<原因>" --confirm`、`claim --key <key> --artifact <path> --operator "<name>" --reason "<原因>" --confirm` 或 `reconcile --key <key> --operator "<name>" --reason "<原因>" --evidence "<你检查了什么>" --evidence-source "<证据来源>" --confirm` 解决。绝不自动发起第二次付费请求。 |
| 预研或 Creator Grill 为 `STALE` | 已签字后带指纹的产物发生了变化。 | 重读 diff，运行 `python scripts/preresearch.py check --project <dir>`，再 `approve --reviewer "<name>" --opinion "<重新核实了什么>" --confirm`。若预研变化，重新确认 `creator_grill.py confirm --reviewer "<name>" --confirm`。没有 `--force`。 |
| 文案审核为 `STALE` / `CHANGES_REQUESTED` | 审核后文案被改动，或审稿人要求修改。 | 修改文案后运行 `python scripts/copy_review.py <project> --check`（图文交付项目加 `--delivery`），再 `--approve --reviewer "<name>" --opinion "<原因>" --confirm` 重新签署。 |
| QC 为 `STALE` 或 `FAIL` | 质检回执绑定的是另一份媒体字节。 | 对当前 `final/*.mp4` 重新运行 `python scripts/qc_video.py <project>`。同路径换字节、替换文件或失败的运行都不能继承旧的 PASS。 |
| 浏览器 profile / 账号不匹配 | 登录中的浏览器 profile 属于另一个账号（`ACCOUNT_MISMATCH` / `ACCOUNT_IDENTITY_MISMATCH`）。 | 只读检查登录态：`python scripts/platform_delivery.py auth --account <slug> --platforms <ids>` 与 `python scripts/platform_delivery.py health`。使用该账号的隔离 profile 或重新登录；传入 `--expect-account <alias>` 让交付脚本拒绝错误账号。绝不把内容发到别的账号。 |
| ASR 回查为 `SKIPPED` | 本地 ASR 检测器不可用或没有产出证据；`manual_listening_required: true`。 | `SKIPPED` 不是 `PASS`。请本人复听旁白并记录人工复听意见；需要自动检查时修复本地 ASR 工具。绝不把 `SKIPPED` 升级为通过。 |
| 出故障需要脱敏快照 | 需要不含密钥和宿主路径的支持证据。 | `python scripts/diagnostic_bundle.py --json`（只读、零联网、零写文件，按契约脱敏）。 |

## 3. 一页式 Owner 真实运营最后 1 公里交接清单

离线代码与合成测试已完成。下面这些实机平台步骤均为 **NOT_RUN**，必须由负责人在真实机器上验收。
先运行离线预检；不要因为离线预检通过就升级任何状态。

| 门禁 | 离线状态 | 负责人实机步骤 | 实机证据 |
|---|---|---|---|
| **#521** 微信公众号单账号 M1-A..E 试点 | 预检与就绪检查已存在；仅离线测试 | 运行 `python scripts/gzh_m1_readiness.py --account x-superplay-1024 --content-version v1 --json`（只读、不触网、不读凭据），再用负责人账号完成真实 M1-A..E 试点 | **NOT_RUN** — 无真实草稿回读、未发布 |
| **#173** Easel 工作台交接（离线审计） | 离线只读交接 / AGPL 排除审计已存在；未修改上游；离线测试通过 | 运行 `python scripts/easel_handoff_audit.py --json` 并记录输出；仅在负责人授权后才做实机工作台交接 | **NOT_RUN** — 无实机交接、无实机渲染 |
| **#525** OSS Phase 2 默认关闭扩展接口 | 7 个接口已离线交付且 `default_enabled=false`；仅契约测试 | 用 `python scripts/extensions_status.py --json` 只读查看；若要启用任何具体接口/动作，须另行明确批准 | **NOT_RUN** — 未启用任何接口、无出站动作 |
| **#464** 合成器策略（仅 Easel 还是 HyperFrames 合成器） | ADR 决策未定；固定版 Easel v0.3.0 仍是生产合成器 | 负责人在 #464 决定策略并记录决定 | **NOT_RUN** |
| **#314** 凭据形态差异 | 仓库静态密钥门禁与回执门禁已存在；离线测试通过 | 对账 Workbench 凭据形态扫描与仓库 CI 覆盖的差异并记录结果 | **NOT_RUN** |
| **#51** / **#56** 版权边界（小红书 / 公众号） | 版权边界保持关闭；禁止公开再分发 | 由负责人完成版权复核与任何清权决定 | **NOT_RUN** |

负责人清单：

1. 阅读 issue **#521**、**#173**、**#525**、**#464**、**#314**、**#51**、**#56**；它们都不会被离线代码关闭。
2. 运行上面的离线预检命令，把 `--json` 输出贴进对应 issue，作为本地已检查的证据。
3. 在真实账号上完成每一项实机检查，并把真实链接、回读结果或裁决记录为回执。
4. 在真实证据出现之前，所有未执行的实机项都保持 `NOT_RUN`。

本指南之后仍为 `NOT_RUN` 的项目：真实账号登录探测、真实平台草稿回读、真实发布、
真实指标导入、实机工作台交接、Phase 2 扩展启用，以及实机渲染验收。

相关文档：[INDEX](INDEX.zh-CN.md)、[RUNBOOK](RUNBOOK.zh-CN.md)、
[CONTENT-LIFECYCLE-STAGES](CONTENT-LIFECYCLE-STAGES.md)、
[PRECOPY-RESEARCH](PRECOPY-RESEARCH.md)、
[DUAL-LINE-PLATFORM-MATRIX](DUAL-LINE-PLATFORM-MATRIX.md)、
[SPEC-PLATFORM-DELIVERY-AUTOMATION](SPEC-PLATFORM-DELIVERY-AUTOMATION.md)。
