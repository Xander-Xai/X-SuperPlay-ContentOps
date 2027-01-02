---
translation_of: docs/DEVELOPMENT-PLAN.md
language: zh-CN
translation_status: synced
---

# 开发计划

[English](DEVELOPMENT-PLAN.md) | [简体中文](DEVELOPMENT-PLAN.zh-CN.md)

> 基于里程碑执行。每个里程碑都有退出标准。
>
> Last verified: 2027-01-03. Spec #596 切片 T1（#597）在单一 HyperFrames v2 主链落地 16:9 画幅支持与项目内失败关闭的 `custom_scene` 注入；后续由 T2（#598）、T3（#599）、T4（#600）承接。
> Last verified: 2027-01-02. #556 先实现单场景的 FIFO 双行对照。#199 继续跟踪双账号真实成片和具名审片。
> 最后验证：2027-01-01，分支 `feat/unified-video-master-chain`（ADR-031，Spec #582；T4 #586 / T5 #587）：已退役的 M5 证据优先链、Easel 适配层、V1、证据包与 M4.5/demo 整片链路已在 #587 删除；统一 HyperFrames 0.10.84 v2 producer（`make_content.py run --mode STRICT` → `src/contentops/workflow/video_production.py`）是唯一整片路线；未新增路线图里程碑；30s+ 在线实跑与人审仍为 `NOT_RUN`。

> 最后验证：2027-01-01，分支 `feat/video-chain-v2-consolidation`（ADR-030，Issue #579）：引擎路线收敛为 HyperFrames 0.10.84 主链 + Remotion（模板/clip）；Manim、Motion Canvas、Huashu 开发与接入路线全部退役移除；其余里程碑不变。
> 最后验证：2027-01-01，分支 `feat/574-master-chain-capability`（Spec #574，ADR-029；Refs #550 #556 #561 #251）：新增 `config/media/video-master-chain.json` 与 `master_chain_profile.py`（回执绑定 `master_chain_profile_sha256`、`OFF_MAIN_CHAIN_ENGINE` 守卫、与 `hyperframes_runtime.VERSION` 及 npm `package.json` 双重销钉校验）；`hf_scene_templates.py` 新增 `formula_reveal`/`derivation`（Manim 配方语义、共享锚点不动、非重叠顺序交接），采用 HyperFrames 官方三平台交集安全区与 Pillow `getbbox`+中文 1.0em 下限量测且全模板兑现 `font_size_px`；`plan_scenes` 支持导演镜头运动（连续推近 ≤2 次）、可选 `caption_track` 词锚点（`timing_source=word-anchor`）与按镜头作用域的 `highlight_terms` 字幕高亮（并修复 W2 `visibility:hidden` 字幕不可见 bug）；`master_chain_qc.py` 实现两遍 `linear=true` loudnorm + 权威 ebur128 实测复验（`measure_audio`，−14±1 LUFS、TP ≤ −1.5 dBTP 精确上限）、`yuv420p`/BT.709/`+faststart`（`moov<mdat`）硬门，在原子晋升前的同一 staging 文件上执行前后两次全解码与时长校验；视觉节奏指标为 `source: suggested`、`hard_gate: false`，未达标记 `ADVISORY_FAIL` 且绝不置 `production_ready=true`。 本机零付费 15.1s 五类镜头真实渲染冒烟通过（`hyperframes check` `state=OK`、七域 0 error；ebur128 −19.9→−14.0 LUFS、TP −1.8 dBTP；`moov=32<mdat=17140`；SHA 匹配；抽帧证实字幕可见），详见 `research/v2-master-chain-capability-smoke-2027-01-01.md` 与 ADR-029。legacy M5/`make_content.py run` 切流已由 ADR-031 取代并在 #587 删除；30s+ 双账号正式实跑与人审仍为 `NOT_RUN`。 路线图里程碑不变。
> 最后验证：2026-12-31，分支 `feat/video-chain-v2-consolidation`（基线 `main` @ `f229bd4b`）：记录 ADR-026/027/028 —— HyperFrames 0.10.84 是唯一整片渲染线（`src/contentops/workflow/video_v2_compose.py` + `scripts/render_video_v2.py`；Remotion 模板只作组件源码，不执行 `remotion render`；Easel 退出渲染，仅保留为原生回环工作台 `scripts/easel_workbench.py`）；MiniMax 订阅 `asr-1.0` 配具名人工签批策略（`scripts/asr_authorize.py`、`asr_policy.py`）取代无条件 `ONLINE_ASR_BLOCKED`，`produce-video` 改走 `make_content.py run --mode STRICT`；质量标准按账号 DNA/题材配置纠偏并新增 `contentops.media.aigc_disclosure` 声明清单；旧渲染入口已删除（`render_film.py`、`animation_preview.py`、`build_motion_film.py`、代码动画样片驱动/打包/拆分、`huashu_motion.py` CLI 与 `media/huashu_motion.py`）；`config/ci/test-suites.json` 在册套件 207/207。仅离线验证：30 秒以上真实账号实跑、实机渲染、平台交付与外发仍为 `NOT_RUN`。路线图里程碑不变。
> 最后验证：2027-01-01（Issue #570：里程碑与路线图不变；新增交付产物存储模块；仅离线。）
> 最后验证：2026-12-30（PR #553 已将 `X-SuperPlay-Strategy` 合入 `strategy/` + `legacy-archive/`；路线图里程碑不变，仅离线校验。）
> 最后验证：2026-12-29（PR #496–#498：未改变里程碑或路线图；#498 将唯一权威 `contentops.motion-backend/v1` 绑定到 M5 预检与动效阶段，#496 新增 5 个 Manim 场景、`sub_beats` 与仅能力探测的 TinyTeX 探针（真实渲染 `NOT_RUN`），#497 补充 #255 AC1/AC2/AC5 证据回归；仅离线。）
> 最后验证：2026-12-28（PR #491 视频收敛加固；仅离线，路线图未变。）
> 最后验证：2026-12-28（X 草稿源防护抢救；路线图未变。）
> 最后验证：2026-12-28（PR #478 / #140-T4 重构清理；路线图未变。）
> 最后验证：2026-12-27 — 与受保护的 `main` @ `118ab6a2` 同步：#441 ASR 出口/成本授权、#442 合成锁/恢复与 #438 BGM 曲库改动同时存在；仅离线测试。
> 最后验证：2026-12-27 — 草稿 #370 限于已有分镜与已登记素材的本地只读核对；不包括自动创作、渲染或三宿主验收。
> 最后验证：2026-12-27（Issue #258，`fix/258-ci-skill-baseline`）——未改变里程碑退出标准；Issue #258 补齐验证/汇报基线缺口（SKIP 与 PASS 分开计数、明确执行数、`dev_check` 区域分类与本地 Skill store 优先）。跨仓库宿主同步为 `NOT_RUN`。
> 最后验证：2026-12-27（Issue #256 AC2–AC4 运行时安全，基于 `main` @ `84d788a5`）。未改变里程碑状态；具体行为记录于 CURRENT-STATE。仅合成夹具与模拟验证。
> 最后验证：2026-12-27（PR #443 主线同步：`main` @ `d631ab4e` 已含 #441 ASR 外发/成本授权与 #442 合成锁/恢复，并保留 #424 图文视觉证据复切）。仅离线验证，真实平台交付仍为 `NOT_RUN`。
> 最后验证：2026-12-26（#424 复切，基于 `main` @ `176973ae`；Refs #253 #255 #295，承接 #421 剩余图文条款）。声明 `visual_evidence_required` 的当前图文 brief 执行逐图 role/origin/ALT/AIGC/权利/位置契约，把图片与权利文档字节绑定进文案审核和回执（`visual_binding`），交付前须有已绑定回执（未绑定的本地回执进入 `RECONCILE_DELIVERY`，不会升级）。Studio 预览检查兼容 Windows 换行；真实平台交付仍为 `NOT_RUN`。
> 最后验证：2026-12-26（草稿 PR #376，Refs #294）。现有适配器拒绝不完整的循环 BGM 音轨，保留显式零音量，不新建混音器。
> 最后验证：2026-12-26（fix/306-qc-artifact-binding-governed，基于受保护的 main @ 2f5d5987；Issue #306）。技术 QC 回执绑定实测视频 SHA-256：字节未变才保持有效，同路径替换或旧版仅路径回执视为过期，可变输入或 QC 进程失败不能把旧 PASS 升级，重新对当前字节执行 QC 可恢复有效性。人工审核与发布门禁保持关闭；assembler 原子化留在独立任务（#319）。
> 最后验证：2026-12-26（#311 离线候选）。#311 仅收口指定镜头，不新增渲染引擎、不改版本 pin 或其他专项。
> 最后验证：2026-12-26（`feat/graphic-account-isolation-image-strategy`，基于 `main` @ `bf1a62f2`）。未改变里程碑退出标准；本分支新增图文账号 profile 隔离、skill 驱动的生图路由与回执区分，见 [CURRENT-STATE](CURRENT-STATE.zh-CN.md)。
> 最后验证：2026-12-26（#320 离线 ASR 边界，基于 `main` @ `2f5d5987`）。未来若接入线上旁白检测，必须为当前音频分别提供可信外发许可与费用授权，覆盖处理方、用途、期限和费用范围；不新增里程碑，线上入口仍停用。
> 最后验证：2026-12-24（图文闭环整改分支，基于 `main` @ `63b46a20`）。WF-01..WF-17 整改与验收结论见 [GRAPHIC-WORKFLOW-REMEDIATION-2026-12-24.zh-CN.md](GRAPHIC-WORKFLOW-REMEDIATION-2026-12-24.zh-CN.md)；剩余外部操作为扩展升级（`>= 2.0.11`）、桥接 token 轮换与掘金新 profile 登录/实盘回读。
> 最后验证：2026-12-22，`main` @ `dc1620d5`。七平台的账号白名单与交付入口以[平台交付 Spec](SPEC-PLATFORM-DELIVERY-AUTOMATION.md)为准。开放任务以 [GitHub Issues](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues) 为准。
> 最后验证：2026-12-19——保留原成片和质检指纹是本地技术整改；原生编辑器、宿主和账号验收仍独立推进，不从本地回归升级。
>
> 历次核验记录见 [2026-12-22 开发计划冻结快照](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/dc1620d54c11d3d20770a690f44aa6bc57a43836/docs/DEVELOPMENT-PLAN.zh-CN.md)。
> 最后验证：2026-12-20 — 本次 #292 候选限已有分镜和已登记素材的只读选择；未验自动创作、正式渲染和三宿主。

## 状态标记

| 标记 | 含义 |
|---|---|
| **DONE** | 退出标准已满足且有证据 |
| **PARTIAL** | 机制存在；某个具名退出标准未满足 |
| **ACTIVE** | 当前工作 |
| **NOT STARTED** | 无实现 |
| **NOT_RUN** | 仍待实跑验收证据 |

## 里程碑

| 里程碑 | 描述 | 状态 | 证据 / 阻碍 |
|---|---|---|---|
| M0 | 仓库规范化：文档、运行时事实、治理 | **DONE** | `dev_check.py` 通过；锁与文档检查 |
| G0.5 | GitHub 与 Claude Code 开发治理 | **DONE** | 分支保护、PR 模板、Agent 规则 |
| G0.6 | 上游监控、双语文档、Windows 子进程策略 | **DONE** | `check_easel_upstream.py`、`check_i18n.py`、`process_utils.py` |
| M1 | 稳定 Easel V1 流水线与黄金回归 | **PARTIAL** | 构建与 QC 存在；没有任何项目持有 APPROVED 的 `human-review.json` |
| M2.0 | MiniMax 能力验证 | **DONE** | `research/providers/*`（Issue #4） |
| M2-M4 | MiniMax 语音 / 图片 / H3 集成 | **DONE（已实现）** | 已验证子集见 CURRENT-STATE；`PENDING_FOUNDER_REVIEW` |
| M4.5 | 媒体收敛：唯一清单、唯一门禁词汇 | **DONE** | 97 项测试；`projects/m45-technical-integration` |
| M5 | 证据优先生产链 | **SUPERSEDED（已在 #587 删除；ADR-031）** | 原入口 `scripts/m5_production.py` 及其阶段模块已物理删除；由统一 HyperFrames 0.10.84 v2 链（`scripts/make_content.py run --mode STRICT` → `src/contentops/workflow/video_production.py`，回执 `contentops.produce-video/v2`）取代 |
| 稳定生产入口 | 所有生产者之前的唯一受门禁 CLI | **DONE** | `scripts/make_content.py` + `scripts/production_gates.py`（#157）；8 个 VIDEO / 6 个 GRAPHIC_TEXT 失败即拒绝门禁 |
| 渲染：卡片与公众号文章 | HTML 卡片转 PNG 并做密度审计；文章 HTML 校验 | **DONE（离线）** | `render_cards.py`（#149）、`render_article.py`（#152）；回执恒为 `production_ready: false` |
| M5-M6 | 跨仓库 `SourceArtifact` 工作流与生产 E2E | **DONE（证据在 issue）** | `main` 上三次真实来源运行（#117、#119）通过自动与视觉 QC；Founder 审核 PASS 记录在 #6，已于 2026-11-10 关闭。注意：批准记录在 issue 里，而不是 APPROVED 的 `human-review.json` |
| 内容路由 | 账号 DNA → 路线 → Brief → 现有流水线 | **DONE** | PR #114 / #118；15 个热点源对两个账号开放（#157） |
| 交付层 | 各平台交付包、缩略图与仅草稿交接 | **DONE（打包）** | `video_deliver.py`、`platform_delivery.py`、`*_deliver.py`；仓库内 0 条交付回执 |
| 发布 | 经授权发布，记录真实 URL 与运营证据 | **NOT_RUN** | 具体平台与账号的验收条件见[平台交付 Spec](SPEC-PLATFORM-DELIVERY-AUTOMATION.md) |
| M5 阶段拆分（#140） | 把编排器拆成阶段模块 | **SUPERSEDED（已在 #587 删除；ADR-031）** | 拆分出的阶段模块已随退役 M5 链删除；保留的共享原语（`m5_transaction`、`m5_qc_stage`、`m5_visual_qc_stage`、`m5_review_stage`）位于 `src/contentops/workflow/` |
| 收敛 | 文档、Skill、分支与固定版本收敛 | **DONE（2026-11-01 计划；步骤 3–5 后落地）** | [CONVERGENCE-REQUIREMENTS-2026-11-01.md](CONVERGENCE-REQUIREMENTS-2026-11-01.md)；步骤 3–5 由 #114/#118 与 #132–#159 关闭 |

## 编号说明

本仓库中的 “M5” 指两件不同的事：

- **M5 证据优先生产链** —— 原证据优先链；已退役并在 #587 删除（ADR-031），由统一 HyperFrames v2 链取代。
- **M5-M6 跨仓库 SourceArtifact / 生产 E2E** —— Issue #6 中的原始里程碑计划，现已随
  Founder 审核记录一起关闭。

文档说 “M5” 时，以上表为准，不要只看 Issue 编号。

## 退出标准

### M1 —— 流水线稳定

- 连续 3 次 Easel 构建通过，QC 通过，运行时校验通过。
- 至少一个项目存在人工审核凭证。
- 当前阻碍：第三个标准从未满足。#6 的审核是一条 issue 评论，不是项目回执，因此
  不能关闭这一条。

### M2-M4 —— 供应商集成

- 每种模态的真实订阅冒烟测试通过。
- 凭证以观测差值记录生成前后的配额。
- 回退在凭证中具名，且永不报告生产就绪。
- 当前阻碍：Founder 批准，而非实现。

### M5-M6 —— 生产 E2E

- 3 个不同来源 → 同一 ContentRun 工作流 → 3 个 final MP4。
- 无仓库专用代码。
- 每个都经过 Founder 审核。
- 当前状态：已满足，但审核记录在 Issue #6，而不是每项目回执中。发布仍未获授权。

### 发布验收

- 图文七平台的授权账号、原生交接、真实 URL、运营证据和整体通过条件见[平台交付 Spec](SPEC-PLATFORM-DELIVERY-AUTOMATION.md) §4。

## 历史生产里程碑顺序

```text
M0 → G0.5 → G0.6 → M1 → M2.0 → M2-M4 → M4.5 → M5 → M5-M6 → 发布
```

这条顺序记录原生产链里程碑。当前平台验收按平台交付 Spec 及关联 Issue 跟踪。

## 当前任务入口

1. 平台交付验收与证据要求见[平台交付 Spec](SPEC-PLATFORM-DELIVERY-AUTOMATION.md)。
2. 任务的实时状态与处置见 [GitHub Issues](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues)。

运营策划 V1（#216）：本地需求与同行案例、建议选题评分、成本分级、原生变体、日历与系列规划；不改变研究、版权或发布门禁。详见 [EDITORIAL-OPS.md](EDITORIAL-OPS.md).

历史交付：PR #219（`12f9065d`）实现把已审核的 VIDEO 文案逐字投影为 GRAPHIC_TEXT，保留共同的事实与证据引用，分别审核素材。该交付覆盖六个离线导出渠道。[#211](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/211) 和 [#208](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/208) 已于 2026-12-08 关闭。
