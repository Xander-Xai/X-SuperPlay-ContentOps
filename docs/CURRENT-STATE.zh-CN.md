---
translation_of: docs/CURRENT-STATE.md
language: zh-CN
translation_status: synced
---

# 当前状态

[English](CURRENT-STATE.md) | [简体中文](CURRENT-STATE.zh-CN.md)
> 最后验证：2027-01-01，对照 #550 分支基线 `main` @ `aac25b0c`（分支 `feat/550-round2-material`，Draft PR #559）。M5 动效引擎是显式注册选择：账号 DNA 不再选择或否决引擎（两份视频账号文件已删除 `motion_profile.backend`）。`engine_registry.py`、`shot_engine.py`、`scripts/engine_render.py` 统一 `probe -> render -> compose` 契约与 `contentops.engine-receipt/v1` 回执。Round 2 增加证据绑定的 shot spec（`stage` 对象、`media` 视频窗、`typography`、`data.measurement`）与两个账号经 pillow-ffmpeg、HyperFrames 0.10.75、Remotion 4.0.551（`remotion-film`）的完整候选。Round 3 修复 Audit 2 阻断：冻结帧按精确源帧号解码，屏显标签与表行从已验证的测量记录推导；同一项目与同一份 spec 可安全切换引擎（pillow-ffmpeg → hyperframes → remotion-film 到 storyboard，带回滚与旧 manifest 清理）；HyperFrames 播放窗边框改为独立定时层；probe 与预检要求 GSAP 与字体现存。两条最终内部成片重排为 51.567 s（未来智能）与 46.067 s（1024），`video_eval` 全部硬项 PASS（最长近静止 1.0 s / 1.2–1.4 s）；视频主链为 HyperFrames 0.10.75 shot-spec 渲染加 FFmpeg 合成，Pillow 12.3.0 + FFmpeg 作独立交叉校验与显式离线回退；Remotion 4.0.551（`remotion-film` 与 clip 模板）、Manim 0.22.1、Motion Canvas 3.17.2、Huashu Art Motion、Huashu Motion 与 Easel v0.3.0 保留为已注册的专项/暂停待补测引擎，引擎注册表与 shot 引擎保持引擎中立（不硬绑定默认引擎，DNA 不选择后端）。创始人基准、冻结 Easel 运行时、1024 真实录屏、带声/具名审片、同引擎模板消融与连续/拼接对照仍为 `NOT_RUN`。Round 10 已退役 v0.2.1 回滚引擎及其 `.runtime/easel/` 树（`runtime/easel-pins.json` 只声明 v0.3.0；来源记录按引擎分文件为 `runtime/easel-runtime-<engine_id>.json`），从两份视频账号 DNA 及 Easel 画像生成/校验器中删除遗留的 `visual.motion.allowed` / `forbidden` 效果白名单，并删除逐字幕行单镜卡片拼接脚本（`build_motion_film.py`、`split_narration_lines.py`、`build_code_animation_sample.py`、`package_code_animation_sample.py`、`presenter_opening.py`）及其测试；整屏替换转场与旧的固定片尾静音配速记为已退役。[Round 1 报告](../research/animation/2026-12-31-round1-decoupling-engine-report.md) · [Round 2 报告](../research/animation/2026-12-31-round2-decoupling-report.md) · [Round 3 最终报告](../research/animation/2026-12-31-round3-final.md) （2027-01-01 复核：后续提交 f57c54cf、de163f00 只移除已退役 Easel v0.2.1 的残留路径、同步相关测试并记录 Piper lock 实测，本文事实未变。）

## 已有能力

| 环节 | 已核对的仓库能力 | 执行入口与依据 |
| --- | --- | --- |
| 预研与共用生产 | 已有账号路由、预研签批、事实与证据关联、文案审核及 Bundle 交接。`make_content.py` 是稳定生产入口。 | [生命周期](CONTENT-LIFECYCLE-STAGES.md) · [预研](PRECOPY-RESEARCH.zh-CN.md) · [运行手册](RUNBOOK.zh-CN.md) |
| 图文 | 七个平台与两个账号可规划为 14 个目标。共用交付简报、原生打包、适用的草稿检查及账号锁已实现，离线校验已通过。 | [平台交付 Spec](SPEC-PLATFORM-DELIVERY-AUTOMATION.md) · [平台状态](PLATFORM-INTEGRATION-STATUS.zh-CN.md) |
| X 编辑轨道 | 短帖人工发布（`MANUAL_ONLY`），X Articles 支持经 `wechatsync:x` 仅建草稿不发布；按账号隔离交付包、稿件建议和本地指标复盘。已确认的账号身份与兼容规则由交付 Spec 维护。 | [X 交付与身份](SPEC-PLATFORM-DELIVERY-AUTOMATION.md#24-x-身份隔离) · [X 本地运营](X-LOCAL-LEARNING-LOOP.md) |
| 视频 | 引擎中立的 shot-spec 主链为 HyperFrames 0.10.75 shot-spec 渲染（`scripts/engine_render.py --engine hyperframes`）加 FFmpeg 合成（`scripts/engine_render.py --compose`）；Pillow 12.3.0 + FFmpeg 作独立交叉校验与显式离线回退。Remotion 4.0.551、Manim 0.22.1、Motion Canvas 3.17.2、Huashu Art Motion、Huashu Motion 与 Easel v0.3.0 保留为已注册的专项/暂停待补测引擎。视频制作与质检、平台交付包和人工审片环节可用，双账号真实交付仍待验收。 | [质量标准](QUALITY-STANDARD.zh-CN.md) · [视频实跑验收](REAL-DELIVERY-ACCEPTANCE.md) |
| 运营 | 每日简报汇总选题、排期、图文矩阵与账号语感样本，已有本地指标回收、实验复盘和读者反馈入箱。 | [编辑运营](EDITORIAL-OPS.md) · [指标回收](METRICS-REVIEW.md) |

Easel 固定为 `v0.3.0`（`bb3c8ff0463f`），TrendRadar 固定为 `v6.11.0`（`ceabb027`）。实际可用性由本机已安装的运行时和授权配置决定。 [Easel 锁文件](../runtime/easel.lock.json) · [TrendRadar 锁文件](../runtime/trendradar.lock.json)

`resolve_easel.py --bootstrap` 只以当前引擎声明的 pin 根目录（`.runtime/easel-v030`）为目标；若该目录与另一已声明引擎根目录重叠，或经过符号链接/junction 别名，则在任何改动之前失败关闭。`bootstrap.ps1` / `bootstrap.sh` 完成既有工具链与锁文件检查后转交给同一受保护解析器，并透传其退出码。该行为仅由合成夹具、静态检查与仅解析的原生语法检查验证，不代表真实运行时结果；本次未对实机运行时执行重新引导。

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

### Git — 2027-01-01（#550 Round 10–15 复核：主链、工作台、安全区重渲）

历史 Issue #258 验证基线：`main` @ `fa527ff5`。

| 项目 | 验证基线 |
| --- | --- |
| 默认分支 | `main` @ `aac25b0c`（#550 分支基线） |
| 分支 | `feat/550-round2-material`，Draft PR #559 |
| 范围 | 对照提交 `f57c54cf`（清理已退役 Easel v0.2.1 残留路径并同步测试）与 `de163f00`（Piper lock 实测）复核本页，上文事实未变。Round 10 删除 v0.2.1 回滚引擎、效果白名单与逐句单卡拼贴链；Round 11–13 交付 T1–T9（主链 `make_content ... run --mode STRICT` 到 QC_PASSED、统一 ledger 与回执、Project Host + CLI + 回环 Web 工作台、证据/权利账本、合规门禁、48h 数据回流）；Round 14 用 MiniMax 订阅旁白端到端出片（`projects/e2e-fi-fifo-minimax-r14`，88.833 s）；Round 15 在安全区参数模型内重渲双账号成片（`round15/safezone/`）、实测 faster-whisper `small`，开源 TTS 中文合成保持 `NOT_RUN` |
| 未运行 | 具名真人评审与带声盲评、1024 真实录屏、48h 真实平台数据、真机安全区复核、合规签署、生产音色克隆、media-use 可信运行时、开源 TTS 中文合成、安全区动效取舍 |

### Git — 2026-12-31（#550 Round 3：最终成片、证据帧修复、引擎决策）

历史 Issue #258 验证基线：`main` @ `fa527ff5`。

| 项 | 验证基线 |
| --- | --- |
| 默认分支 | `main` @ `aac25b0c`，#550 分支基线 |
| 分支 | `feat/550-round2-material`，Draft PR #559 |
| 范围 | 精确源帧号证据绑定（`source_frame`/`source_start_frame`、`select=eq(n,frame)` 解码、表行与 badge 由测量记录推导）；同项目安全切换引擎（生成片替换、回滚、旧 manifest 清理、adapter 派发、预检要求 GSAP/字体）；窗口帧边界、字重与播放窗边框对齐；两账号重排并由 pillow-ffmpeg、HyperFrames 0.10.75、Remotion 4.0.551 出最终片（51.567 s / 46.067 s）；`video_eval` 全部硬项 PASS（最长近静止 1.0 s / 1.2–1.4 s，响度建议项 PARTIAL）；引擎决策表与退役清单见 Round 3 报告 |
| 未运行 | 创始人基准身份、1024 真实录屏、带声/具名审片、同引擎模板消融、连续/拼接对照、Easel/Manim/Motion Canvas/Huashu 实渲、ADR-023 生产合成器切换、平台真机安全区 |

### Git — 2026-12-31（#550 Round 2 正常入口、完整候选、三引擎）

历史 Issue #258 核对基线为 `main` @ `fa527ff5`。

| 项目 | 验证基线 |
| --- | --- |
| 默认分支 | `main` @ `aac25b0c`，#550 分支基线 |
| 分支 | `feat/550-round2-material`，Draft PR #559 |
| 范围 | 证据绑定的 shot spec（状态对象与媒体窗）；M5 motion stage 渲染并登记 shot-spec 引擎（pillow-ffmpeg、HyperFrames 0.10.75、Remotion 4.0.551 经 `remotion-film`）；两账号完整候选（47.933 秒与 50.700 秒）含纯画面与合成 SHA；`video_eval` 的 static hold FAIL；360px 备注 |
| 未运行 | Easel 运行时、Manim/Motion Canvas/Huashu 实渲、1024 真实录屏、带声主观审听、Windows CI 复跑、具名审片 |

### Git — 2026-12-31（#550 Round 1 解耦）

历史 Issue #258 核对基线为 `main` @ `fa527ff5`。

| 项目 | 验证基线 |
| --- | --- |
| 默认分支 | `main` @ `aac25b0c`，#550 分支基线 |
| 分支 | `feat/550-round2-material` @ `b197c694`（代码）与 `13808a48`（文档），Draft PR #559 |
| 范围 | 离线引擎注册表解耦、probe 与 8 秒对拍样片；无生产候选、无具名审片 |
| 未运行 | 冻结 Easel 运行时、Remotion/Manim/Motion Canvas/Huashu 实渲、完整成片、发布 |

### Git — 2026-12-30（#550 核验基线）

历史 Issue #258 核对基线为 `main` @ `fa527ff5`。

| 项目 | 验证基线 |
| --- | --- |
| 默认分支 | `main` @ `aac25b0c`，本次获取的 #550 基线 |
| 范围 | T1 配置、提示与投影离线审查 |

### Git — 2026-12-29（治理台账收口）

历史 Issue #258 核对基线：`main` @ `fa527ff5`（仅保留作验证参考，非当前快照）。

| 项目 | 验证基线 |
| --- | --- |
| 默认分支 | `main` @ `3a8e74fe`（完整 `3a8e74fe06148a3ed688c1c0f4622379c1add64f`，受保护） |
| 已合并 PR | `#519`（`feat/423-c-abroll-authority`，`939b786b`）、`#526`（`feat/520-unified-platform-matrix`，`ea3f2b7e`）、`#527`（`feat/522-local-ops-dual-drafts`，`24f0ad50`）、`#528`（`feat/523-diagnostic-bundle`，`a34e9fe1`）、`#529`（`feat/524-content-breakdown`，`abee03a5`）、`#530`（`feat/423-c2-cue-asr-width`，`0e8d5033`）、`#531`（`feat/521-gzh-m1-readiness`，`cc1643f5`）、`#532`（`feat/173-easel-handoff-audit`，`69430d23`）、`#533`（`feat/525-phase2-extension-interfaces`，`3a8e74fe`）；注册表对应九条均由 `active` 改为 `merged` |
| 开放 PR | 1 个：`#423` Draft（`feat/video-reviewed-platform-chain`）；本收口 PR `#542`（`fix/534-governance-ledger-worktree`，Issue `#534`）在开放期间以 `active` 自登记 |
| 开放 Issue | 29（2026-12-29 只读观测） |
| 远端分支 | `origin` 共 2 条（`main`、`#423` 分支）；`#423` 与自登记的 `#542` 为 `active`；无未登记远端分支 |
| 注册表条目 | 190（1 persistent、2 active、141 merged、16 archived、30 closed） |
| 台账检查 | `scripts/check_governance_ledger.py --compare-head` 以纯 Python 解析链接 worktree 的 HEAD SHA（`gitdir`、`commondir`、`refs`、`packed-refs`）；损坏指针回退为 `unavailable` |
| 未执行 | 仅离线检查；真实平台交付、真实渲染、Provider 外发与具名人工验收仍为 `NOT_RUN` |

### Git — 2026-12-29（上一基线：远端分支归档与删除收口）

| 项目 | 验证基线 |
| --- | --- |
| 默认分支 | `main` @ `15d951eb`（完整 `15d951eb8292da5e4f6c1f7bed0e5435db4cebd0`，受保护；PR #518 之前的基准） |
| 远端分支清理 | 25 条非 `main` 的 `closed`/`archived` 远端分支先归档为 `origin` 上的附注标签 `archive/branch-<slug>-<sha8>`（25/25 提交 SHA 核验一致），随后从 `origin` 删除（`删除 25 条、0 失败`） |
| 注册表条目 | 自条目前 179 条，含 PR #518 自条目 180 条（1 persistent、2 active、131 merged、16 archived、30 closed） |
| 未执行 | 仅离线检查；真实账号平台交付、真实渲染、真实 Provider 外发与具名人工验收仍为 `NOT_RUN` |
