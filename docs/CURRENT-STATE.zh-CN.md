---
translation_of: docs/CURRENT-STATE.md
language: zh-CN
translation_status: synced
---

# 当前状态

[English](CURRENT-STATE.md) | [简体中文](CURRENT-STATE.zh-CN.md)
> 最后验证：2026-12-27（PR #443 主线同步：`main` @ `d631ab4e` 已含 #441 ASR 外发/成本授权与 #442 合成锁/恢复，并保留 #424 图文视觉证据复切）。仅离线验证，真实平台交付仍为 `NOT_RUN`。
> 最后验证：2026-12-26（fix/319-compose-lock-and-recovery，基于受保护的 `main` @ `176973ae`；Issue #319，从 PR #423 提取）。为合成、M5 与打包写入加入项目级视频事务锁与崩溃恢复：中断的尝试恢复先前规范的视频 SHA-256 与回执；声明的人像/后处理失败会阻止进入审核；成功替换会使绑定旧字节的 QC 与人工审核失效。仅离线测试；未做真实配音、数字人或平台实跑验收。
> 最后验证：2026-12-27（Issue #256 AC2–AC4 运行时安全，基于 `main` @ `84d788a5`）。引擎切换保持 active/role 一致，宿主解析活动引擎树并在锁不一致或别名/重叠路径时阻断，解析器拒绝别名/逃逸/重叠路径，media-use 受信锁将 `verb_prefix` 绑定到已批准基线，M5 预检在必需视觉 QC/Easel 运行时缺失时于高成本阶段前失败关闭。仅合成夹具与模拟验证；pin 仍为 v0.3.0 @ `bb3c8ff`。
> 最后验证：2026-12-26（草稿 PR #377 复切，基于 `main` @ `e381b5d0`；Refs #294）。固定 v0.3 适配器在已渲染的原生底轨上混入声明的旁白、音乐与音效，不补静音到可听原生音轨；原生底轨偏短或混音失败时保留已审终版。仅本地候选；未升级引擎，未完成发布或试听验收。
> 最后验证：2026-12-26（#424 复切，基于 `main` @ `176973ae`；Refs #253 #255 #295，承接 #421 剩余图文条款）。声明 `visual_evidence_required` 的当前图文 brief 执行逐图 role/origin/ALT/AIGC/权利/位置契约，把图片与权利文档字节绑定进文案审核和回执（`visual_binding`），交付前须有已绑定回执（未绑定的本地回执进入 `RECONCILE_DELIVERY`，不会升级）。Studio 预览检查兼容 Windows 换行；真实平台交付仍为 `NOT_RUN`。
> 最后验证：2026-12-26（草稿 #370 `fix/visual-material-advice` 候选，基于 `main` @ `2f5d5987`）。为 `make_content.py check --visual-advice` 新增按需只读的本地分镜素材建议；不渲染、不授权、不写文件，且该草稿尚未合并。
> 最后验证：2026-12-26（草稿 PR #376，Refs #294，基于 `main` @ `2f5d5987`）。明确声明循环 BGM 时，适配器在复制或烧录字幕前核对音轨覆盖画面时序；保留零 `bgm_volume`、已有终版及全部审核/发布门禁。仅本地候选；未升级引擎，未完成发布或试听验收。
> 最后验证：2026-12-26（fix/306-qc-artifact-binding-governed，基于受保护的 `main` @ `2f5d5987`；Issue #306）。技术 QC 回执绑定实测视频 SHA-256：字节未变才保持有效，同路径替换或旧版仅路径回执视为过期，可变输入或 QC 进程失败不能把旧 PASS 升级，重新对当前字节执行 QC 可恢复有效性。人工审核与发布门禁保持关闭；assembler 原子化留在独立任务（#319）。
> 最后验证：2026-12-26（#364 作者 SRT 重叠保护，基于 `main` @ `01d89150` 合并）。直接组装在解析或调用渲染器前拒绝重叠或乱序的作者 SRT 字幕以及 ASS 厘秒精度下时长为零的字幕；相接时间合法，#431 原子提交保持不变。这是本地候选结果，不是正式成片或实跑验收。
> 最后验证：2026-12-26（`fix/video-current-evidence-source-bytes`，PR #365，基于 `main` @ `ce963883`）。视频预检 `evidence_links` 门禁新增 `_video_source_bytes`：按证据包记录的摘要复核本地授权 ClaimLedger 来源的当前字节，在生产前报告 `EVIDENCE_SOURCE_STALE`、`EVIDENCE_SOURCE_INVALID` 或 `EVIDENCE_SOURCE_MISSING`，不改写稿件审核记录。这是离线文件一致性检查，不等于事实相关性、稿审或发布通过。
> 最后验证：2026-12-26（`fix/300-reviewed-video-selection`，PR #334，Refs #300，已合入 `main` @ `01d89150`）。`video_deliver.py` 只打包并交接严格生产记录指定的成片，且要求当前 PASS 的 QC 绑定同一实测 SHA-256；缺片、同路径替换或旧包均拒绝，模糊补边横版只供诊断，交接前须有绑定精确 `video_target` / `video_sha256` 的具名人审决定。不授予发布权限。
> 最后验证：2026-12-26（`feat/graphic-account-isolation-image-strategy`，基于 `main` @ `bf1a62f2`）。新增图文交付的按账号浏览器 profile 隔离与登录身份校验；基于 skill 模板与内置参考原文的 `codex → minimax → html` 生图路由及 `knowledge-comic` 技能卡；预览/尝试回执与已验证回执分开写入（`write_delivery_receipt`）；`platform_delivery.py status` 与自检改按 `workflow_routes` 核对七平台路由。平台实跑验收仍为 `NOT_RUN`。
> 最后验证：2026-12-26（PR #368 `fix/remotion-preflight-browser-readiness`）。Remotion 预检仅当所选的本地浏览器在探测超时内返回可识别的浏览器版本时才视为可用；只核验本地浏览器可用性，不代表已渲染或已授权。
> 最后验证：2026-12-26（#320 离线 ASR 边界，基于 `main` @ `2f5d5987`）。恢复 #332 的受限离线旁白回检边界：默认不启动线上服务或 MiniMax CLI；缺少检测证据记为 `SKIPPED` 并要求人工复听，账号绑定自动审核在无证据时于渲染前停止。未发生真实外发、凭据、扣费或发布。
> 最后验证：2026-12-26（#320 显式在线 ASR 外发/成本授权，基于 `main` @ `176973ae`）。新增可离线验证的按需开启契约：任何在线调用前必须有绑定 `(audio_sha256, processor, purpose, expires_at, cost_scope)` 的授权；缺失/过期/无时区/不匹配/超限的授权在零凭据读取、零传输调用前拒绝；音频字节只读取一次并上传已核验字节；持久化的 `receipts/asr-usage.json` 用量阻止授权重放（`DELIVERED` 对账保留计数，`NOT_DELIVERED` 释放预留）；任何 UNKNOWN 传输结果（含非 OSError 的适配器异常）记录须对账回执，并在具名人员对账前阻断盲目重试或验收。默认离线/人工路径及 `production_ready: false` / `publish_authorized: false` 保持不变；真实服务外发、凭据、扣费与人工复听仍为 `NOT_RUN`。
> 最后验证：2026-12-26（#294 草稿 #375，基于 `main` @ `224c2066`）。正式视频 QC 与素材验证拒绝画轨未覆盖媒体时间线，正式 QC 在旧版控制台以 UTF-8 写出 JSON；此项为本地候选，不代表生产或平台已验收。
> 最后验证：2026-12-24（`feat/x-articles-wechatsync-draft`，PR #420，基于 `main` @ `63b46a20`）。新增 X Articles `wechatsync:x` 仅草稿同步、日计划首发/节奏字段（`graphic_daily.py`）、平台合规与时效台账（`graphic-platforms.yaml`）、离线通道预检（`platform_delivery.py health`），以及统一 `image_router`、`browser_runtime`、`creator_grill` 门禁、`batch_deliver.py --manifest` 与 `draft_attempts.py supersede`；掘金默认使用独立 profile（`.runtime/juejin-browser`），WeChatSync 启动前校验扩展 `>= 2.0.11`。实盘验收、掘金登录与 token 轮换仍为外部操作项。
> 最后验证：2026-12-22，生产代码基线为 `main` @ `dc1620d5`。仓库验证与平台实跑验收分别记录。
> 最后验证：2026-12-26（#374 Easel 字幕字号覆盖，基于 `main` @ `224c2066`）。`scripts/assemble_easel.py` 为 SRT/镜头字幕基础字号新增可选 `--sub-size`，保留默认值与作者 ASS 样式，并在渲染前拒绝非法或冲突取值。仅本地测试，不代表平台或真人验收。

> 最后验证：2026-12-26（#311 离线候选）。受保护的 `main` @ `bf1a62f2`；#311 是隔离离线候选，不是引擎实测。
> 最后验证：2026-12-20，`main` @ `1d1d78def970f4dc62b6d1c6e6362f7e3d8bde7e`（仅文档的 #356；[CI 50511190476](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50511190476) 三项通过）。#292 候选新增离线取材建议，未合入、未上平台。
> 最后验证：2026-12-19——`main` @ `f633d16bc5d03b873ec28db7f047eeffa1033ac9`; 视频合成在目标同目录暂存，通过完整解码后原子替换；工作台及正式生产不沿用旧片或换片后的质检结果。本次未做原生账号验收。

## 已有能力

| 环节 | 已核对的仓库能力 | 执行入口与依据 |
| --- | --- | --- |
| 预研与共用生产 | 已有账号路由、预研签批、事实与证据关联、文案审核及 Bundle 交接。`make_content.py` 是稳定生产入口。 | [生命周期](CONTENT-LIFECYCLE-STAGES.md) · [预研](PRECOPY-RESEARCH.zh-CN.md) · [运行手册](RUNBOOK.zh-CN.md) |
| 图文 | 七个平台与两个账号可规划为 14 个目标。共用交付简报、原生打包、适用的草稿检查及账号锁已实现，离线校验已通过。 | [平台交付 Spec](SPEC-PLATFORM-DELIVERY-AUTOMATION.md) · [平台状态](PLATFORM-INTEGRATION-STATUS.zh-CN.md) |
| X 编辑轨道 | 短帖人工发布（`MANUAL_ONLY`），X Articles 支持经 `wechatsync:x` 仅建草稿不发布；按账号隔离交付包、稿件建议和本地指标复盘。已确认的账号身份与兼容规则由交付 Spec 维护。 | [X 交付与身份](SPEC-PLATFORM-DELIVERY-AUTOMATION.md#24-x-身份隔离) · [X 本地运营](X-LOCAL-LEARNING-LOOP.md) |
| 视频 | 固定版本 Easel、视频制作与质检、平台交付包和人工审片环节可用，双账号真实交付仍待验收。 | [质量标准](QUALITY-STANDARD.zh-CN.md) · [视频实跑验收](REAL-DELIVERY-ACCEPTANCE.md) |
| 运营 | 每日简报汇总选题、排期、图文矩阵与账号语感样本，已有本地指标回收、实验复盘和读者反馈入箱。 | [编辑运营](EDITORIAL-OPS.md) · [指标回收](METRICS-REVIEW.md) |

Easel 固定为 `v0.3.0`（`bb3c8ff0463f`），TrendRadar 固定为 `v6.11.0`（`ceabb027`）。实际可用性由本机已安装的运行时和授权配置决定。 [Easel 锁文件](../runtime/easel.lock.json) · [TrendRadar 锁文件](../runtime/trendradar.lock.json)

`resolve_easel.py --bootstrap` 只以当前引擎声明的 pin 根目录为目标；若该目录与另一已声明引擎根目录（例如 `.runtime/easel` 的 v0.2.1 回滚树）重叠，或经过符号链接/junction 别名，则在任何改动之前失败关闭。`bootstrap.ps1` / `bootstrap.sh` 完成既有工具链与锁文件检查后转交给同一受保护解析器，并透传其退出码。该行为仅由合成夹具、静态检查与仅解析的原生语法检查验证，不代表真实运行时结果；本次未对实机运行时执行重新引导。

Issue #256 AC2–AC4 运行时安全已在仓库代码中实现：`easel_engine.py switch` 在改写 `active` 的同时保持所有引擎的 `role` 一致（仅活动引擎为 `production`，原生产引擎降为 `rollback`）并重新派生锁文件；若目标根目录经过符号链接/junction 别名、解析到仓库之外，或与另一已声明引擎根目录重叠，则在验证前拒绝；`pins.load` 拒绝 active/role 不一致的注册表。`easel_host.py` 与 `host_status` 解析活动引擎声明的运行时树（v0.3.0 为 `.runtime/easel-v030`），不再指向回滚树 `.runtime/easel`；当锁投影与活动引擎不一致，或路径经过别名/重叠时阻断。`resolve_easel.py` 在接受候选前同样执行别名/逃逸/重叠检查；media-use 受信锁在任何启动前将 `verb_prefix` 精确绑定到已批准基线。M5 `build()` 在需要合成时于任何高成本阶段之前执行预检：缺少 `scripts/qc_visual.py`、Huashu 运行时缺失或未声明版本或缺少 `scripts/film_gate.py`，或 Easel 运行时被阻断，都会写入 `receipts/m5-preflight.json` 并在生成前停止。仅合成夹具与模拟验证；未执行真实引擎切换、渲染、Provider 调用或发布。

## 实跑验收

- **图文。** 微信公众号、知乎、CSDN、X、掘金、头条号、微博共同验收原生交接、人工发布和 URL、指标观测、反馈复盘和资产归档。核对基线的实跑验收仍为 `NOT_RUN`。各平台、账号和动作的具体任务见[交付 Spec](SPEC-PLATFORM-DELIVERY-AUTOMATION.md)和 [GitHub Issues](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues)。
- **视频。** 对交付的确切成片检查字幕、音轨与素材权利，分别记录人工审片与真实交付。双账号样本由 [#199](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/199) 跟踪。
- **复盘与资产。** 后续选题使用已验证的发布与指标、经允许记录的读者反馈。知识库投影和衍生分析处于提案阶段。 [反馈闭环 #224](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/224) · [知识库与分析 Spec](SPEC-KNOWLEDGE-AND-ANALYTICS.md)

## 核验入口

| 要查什么 | 去哪里核验 |
| --- | --- |
| 当前开放任务与合并状态 | [GitHub Issues](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues) · [Pull requests](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pulls) |
| 平台支持的动作和账号范围 | [平台状态](PLATFORM-INTEGRATION-STATUS.zh-CN.md) · [图文配置](../config/platforms/graphic-platforms.yaml) · [视频配置](../config/platforms/video-platforms.yaml) |
| 运行及规则变化的证据 | 查实际动作与产物对应的回执、现行 Spec 或 ADR 及验收 Issue。核验范围见[测试计划](TEST-PLAN.zh-CN.md)。 |
| 历次状态与核验细节 | [2026-12-22 中文冻结快照](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/dc1620d54c11d3d20770a690f44aa6bc57a43836/docs/CURRENT-STATE.zh-CN.md) · [英文冻结快照](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/dc1620d54c11d3d20770a690f44aa6bc57a43836/docs/CURRENT-STATE.md) · [文档索引](INDEX.zh-CN.md) |

### Git — 2026-12-27（PR #443 主线同步）

| Item | Verification baseline |
| --- | --- |
| 默认分支 | `main` @ `d631ab4e` |
### Git — 2026-12-27（Issue #256 AC2–AC4 运行时安全）

| 项目 | 核对基线 |
| --- | --- |
| 默认分支 | `main` @ `84d788a5`（本地 fetch 后的 `origin/main`） |

### Git — 2026-12-26（#377 复切候选）

| 项目 | 核对基线 |
| --- | --- |
| 默认分支 | `main` @ `176973ae` |

### 早期快照 — 2026-12-26（#370 基线）

| 项目 | 核对基线 |
| --- | --- |
| 默认分支 | `main` @ `2f5d5987` |

### 强制重渲动效镜头 — 2026-12-26（#311 离线候选）

| 项目 | 核实值 |
| --- | --- |
| 默认分支 | `main` @ `bf1a62f2`（远端只读核对） |
| 候选 | 指定镜头强制重渲，离线 FFmpeg 和适配器测试；未作真实引擎实测。 |

### Git — 2026-12-24

| 项目 | 核对基线 |
| --- | --- |
| 默认分支 | `main` @ `63b46a20` |

### Git — 2026-12-22

| 项目 | 核对基线 |
| --- | --- |
| 默认分支 | `main` @ `dc1620d5` |

### Git — 2026-12-20，当前默认分支

| 项目 | 核实结果 |
|---|---|
| 默认分支 | `1d1d78def970f4dc62b6d1c6e6362f7e3d8bde7e`；#356 已合入（仅文档）；[CI 50511190476](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50511190476) 三项通过。 |
### Git — 2026-12-19 视频候选基线（远端只读核对）

| Item | Observed |
|---|---|
| 默认分支 | `main` @ `f633d16bc5d03b873ec28db7f047eeffa1033ac9` |
