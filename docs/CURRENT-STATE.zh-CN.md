---
translation_of: docs/CURRENT-STATE.md
language: zh-CN
translation_status: synced
---

# 当前状态

[English](CURRENT-STATE.md) | [简体中文](CURRENT-STATE.zh-CN.md)
> 最后验证：2027-01-03，基线 `main` @ `e12b94be`，分支 `chore/gov-closeout-and-fix-581`（PR #602 已合并；Issue #581 CI 隔离修复与分支登记台账对齐）。

**验证日志：**

- **2027-01-03**，分支 `chore/gov-closeout-and-fix-581`（基线 `origin/main` @ `e12b94be`，PR #602 已 squash 合并）：Spec #596（`#597`–`#600`）经 PR #602（`e12b94be`，197/197 CI 全绿）合入 `main`；带已推送 `archive/branch-*` 标签归档并关闭历史/被覆盖 PR（`#601`、`#595`、`#559`、`#551`、`#423`）与未登记的 `research/video-line-workbench`；修复 Issue `#581`（`scripts/run_ci_tests.py` 的 `pytest` 模式按套件隔离 `--basetemp` 与 `TMP`/`TEMP`/`TMPDIR`，`tests/test_ci_parallel_runner.py` 12/12 通过）；对齐 `config/governance/branch-registry.json`（216 条分支，截至 `2027-01-25` 零过期）。30s+ 双账号在线 TTS/ASR 与具名人审仍为 `NOT_RUN`。
- **2027-01-03**，Spec #596 连续切片（`feat/597-custom-scene-16x9` → `feat/598-virtual-camera-captions` → `feat/599-audio-rhythm-sfx` → `feat/600-dna-blueprints-e2e`；基线 `origin/main` @ `38e2747d`，经 PR #602 合并为 `e12b94be`）：T1（#597）解锁 `1920×1080`（16:9）画幅与项目内失败关闭 `custom_scene` HTML/SVG/GSAP 注入（`NON_REAL_SOURCE_KINDS` 纳入 `"custom_scene"`）；T2（#598）新增 `media` 镜头声明式 `virtual_camera`（`zoom_to`/`pan_to`/`focus_boxes`/`dual_asset_id`）与 WCAG AA 字幕主题（`pill`/`stroked-clean`/`chalkboard-minimal`）；T3（#599）新增 `trim_wav_edge_silence` + `tight_silence`（≤0.20s 句间紧剪）、确定性本地 5 音效 `sfx_pack.py` 与 `<audio id="sfx-...">` 切点音效；T4（#600）将双账号 DNA/Prompt 对齐 HyperFrames 0.10.84 16:9 与六栏目对标方案并新增可复用母版 `scene_blueprints.py`（`explore_hook_25d`、`build_chalkboard_flow`）。离线验证通过（`test_video_v2_compose.py` 200/200、`test_account_dna.py` 43/43、`check_account_dna.py` PASS、`test_strategy_sync.py` 5/5，且双账号真实 HyperFrames 16:9 端到端渲染 `check=OK(0)`、两遍 loudnorm `-13.9 LUFS` / `TP <= -3.7 dBTP`、`delivery_qc=PASS`）；30s+ 双账号在线 TTS/ASR 与具名人审仍为 `NOT_RUN`。
- **2027-01-02**，main @ `4fc1d068`（PR #591）：HyperFrames 推导场景支持保留两条比较结果。双账号正式成片验收待跑（#556、#199）。
- **2027-01-01**，分支 `refactor/video-chain-optimize-20270101`（main @ `3e583b7b`；PR #589 于 2027-01-01T11:16:35Z squash 合并；视频链优化 PR #590；ADR-031，Spec #582；T4 #586 / T5 #587 已在 PR #588 落地）：唯一整片主链为 HyperFrames 0.10.84 统一 v2 链 —— `make_content.py check` → `make_content.py run --project <dir> --mode STRICT` → `video_deliver.py pack`，`render_video_v2.py` 调用同一个 `src/contentops/workflow/video_production.py` producer，写出 `receipts/produce-video.json`（`contentops.produce-video/v2`）、`qc-report-<slug>.json`、`visual-gate.json`、待具名 `human-review.json` 与参考 sidecar `assets/captions/default.srt`；旁白为逐行订阅 TTS（`MiniMaxMPlanProvider`，DNA 音色 `founder_primary_v1`/`speech-2.8-hd`）或显式 `--narration external-audio --narration-audio <path>`；ASR 为人签策略授权的词级 `asr-1.0` 并记入 `receipts/asr-usage.json`；记录在案的 BGM 策略 `bgm_policy`（`none`/`library`/`local-asset`）由 `production_gates.resolve_bgm` 失败关闭解析 —— 曲库曲目来自 `config/media/bgm-library.json`，`make_content.py run` 把解析后的 BGM 文件转交 producer（`local-asset` 需要记录在案的 `--bgm-audio` 项目文件与 `CONTENTOPS_MEDIA_USE_RUNTIME_LOCK`；`BGM_CHOICE_STALE` 防止 preflight 后改动；`receipts/make-content.json` 记录不含宿主路径的 `bgm` 块；`render_video_v2.py --bgm` 仍是直接显式文件覆盖）；H3 数字人书挡已退役（`AVATAR_BOOKENDS_RETIRED`）；M5/Easel/V1/证据包/M4.5/demo 链路已按 ADR-031 在 #587 删除，残留 M5 动效/预检模块（`m5_motion_stage.py`、`motion_backend.py`、`m5_preflight.py`、`m5_account_dna.py`、`m5_media_use_stage.py`）在 PR #589 删除；v2 producer 在任何写入前拒绝脏主工作区（`ensure_writable_checkout`，`DirtyCheckoutError` / `DIRTY_MAIN_CHECKOUT`），前置门对任何非空 `pronunciation` 值失败关闭 `V2_PRONUNCIATION_UNSUPPORTED`；`config/media/video-master-chain.json` 固定 `tts_model` `speech-2.8-hd` 且 `decision_refs` 含 ADR-031；Easel 仅保留回环工作台参考；在册 CI 套件 197（197/197）；零付费正式冒烟见 `research/v2-unified-chain-smoke-2027-01-01.md`（附状态认账附录 `contentops.py next --project`）；30s+ 双账号在线 TTS/ASR 实跑与具名人审 `NOT_RUN`；远端 Actions `NOT_RUN`。
- **2027-01-01**，分支 `feat/574-master-chain-capability`（main @ `d0e08364`；Spec #574，ADR-029；Refs #550 #556 #561 #251）：新增 `config/media/video-master-chain.json` 与 `master_chain_profile.py`（回执绑定 `master_chain_profile_sha256`、`OFF_MAIN_CHAIN_ENGINE` 守卫、与 `hyperframes_runtime.VERSION` 及 npm `package.json` 双重销钉校验）；`hf_scene_templates.py` 新增 `formula_reveal`/`derivation`（Manim 配方语义、共享锚点不动、非重叠顺序交接），采用 HyperFrames 官方三平台交集安全区与 Pillow `getbbox`+中文 1.0em 下限量测且全模板兑现 `font_size_px`；`plan_scenes` 支持导演镜头运动（连续推近 ≤2 次）、可选 `caption_track` 词锚点（`timing_source=word-anchor`）与按镜头作用域的 `highlight_terms` 字幕高亮（并修复 W2 `visibility:hidden` 字幕不可见 bug）；`master_chain_qc.py` 实现两遍 `linear=true` loudnorm + 权威 ebur128 实测复验（`measure_audio`，−14±1 LUFS、TP ≤ −1.5 dBTP 精确上限）、`yuv420p`/BT.709/`+faststart`（`moov<mdat`）硬门，在原子晋升前的同一 staging 文件上执行前后两次全解码与时长校验；视觉节奏指标为 `source: suggested`、`hard_gate: false`，未达标记 `ADVISORY_FAIL` 且绝不置 `production_ready=true`。 本机零付费 15.1s 五类镜头真实渲染冒烟通过（`hyperframes check` `state=OK`、七域 0 error；ebur128 −19.9→−14.0 LUFS、TP −1.8 dBTP；`moov=32<mdat=17140`；SHA 匹配；抽帧证实字幕可见），详见 `research/v2-master-chain-capability-smoke-2027-01-01.md` 与 ADR-029。legacy M5/`make_content.py run` 切流已由 ADR-031 取代并在 #587 删除；30s+ 双账号正式实跑与人审仍为 `NOT_RUN`。
- **2026-12-31**，分支 `feat/video-chain-v2-consolidation`（基线 `main` @ `f229bd4b`）：记录 ADR-026/027/028 —— HyperFrames 0.10.84 是唯一整片渲染线（`src/contentops/workflow/video_v2_compose.py` + `scripts/render_video_v2.py`；Remotion 模板只作组件源码，不执行 `remotion render`；Easel 退出渲染，仅保留为原生回环工作台 `scripts/easel_workbench.py`）；MiniMax 订阅 `asr-1.0` 配具名人工签批策略（`scripts/asr_authorize.py`、`asr_policy.py`）取代无条件 `ONLINE_ASR_BLOCKED`，`produce-video` 改走 `make_content.py run --mode STRICT`；质量标准按账号 DNA/题材配置纠偏并新增 `contentops.media.aigc_disclosure` 声明清单；旧渲染入口已删除（`render_film.py`、`animation_preview.py`、`build_motion_film.py`、代码动画样片驱动/打包/拆分、`huashu_motion.py` CLI 与 `media/huashu_motion.py`）；`config/ci/test-suites.json` 在册套件 207/207。仅离线验证：30 秒以上真实账号实跑、实机渲染、平台交付与外发仍为 `NOT_RUN`。「视频」一行改述为 v2 主链负责渲染、Easel 仅作工作台。
- **2026-12-30**，私有 `main` @ `fe1e2b81`（PR #566 已合入：关闭 OSS Phase 1/2 离线验收缺口并把 OSS CLI 接入 `scripts/contentops.py`；PR #553 已将 `X-SuperPlay-Strategy` 合入 `strategy/`，94 条原历史 + 2 条 cherry-pick 线性迁入 + `legacy-archive/`；`x_growth_contract.py` 扩展支持双主 X 账号 + 兼容别名；`check_platform_status_sync.py` 默认 `--strategy-root` 指向 `<repo-root>/strategy`；R4/R5/R8 验收缺口已闭环）。仅离线验证；远端 Actions `NOT_RUN`（账单/限额）；真实平台交付、渲染、Provider 外发与具名人工验收仍为 `NOT_RUN`。
- **2027-01-01**，私有 `main` @ `f229bd4b`（Issue #570 新增交付产物存储目的地模块（`local`、飞书经 `lark-cli`、Google Drive 经 `rclone`、百度经 `bdpan`），默认 dry-run，带敏感级/跨境/覆盖门禁、回读校验与不含宿主路径的回执；`video_deliver.py pack` 可选接存储后置步骤；仅离线适配器测试，云端真实传输 `NOT_RUN`）。仅离线验证；远端 Actions `NOT_RUN`（账单/限额）；真实平台交付、渲染、Provider 外发与具名人工验收仍为 `NOT_RUN`。

[双账号六栏目视频制作方案](VIDEO-EDITORIAL-PRODUCTION-PLAN.md)是已批准的创作基线。下表记录当前可执行的生产能力。

## 已有能力

| 环节 | 已核对的仓库能力 | 执行入口与依据 |
| --- | --- | --- |
| 预研与共用生产 | 已有账号路由、预研签批、事实与证据关联、文案审核及 Bundle 交接。`make_content.py` 是稳定生产入口。 | [生命周期](CONTENT-LIFECYCLE-STAGES.md) · [预研](PRECOPY-RESEARCH.zh-CN.md) · [运行手册](RUNBOOK.zh-CN.md) |
| 图文 | 七个平台与两个账号可规划为 14 个目标。共用交付简报、原生打包、适用的草稿检查及账号锁已实现，离线校验已通过。 | [平台交付 Spec](SPEC-PLATFORM-DELIVERY-AUTOMATION.md) · [平台状态](PLATFORM-INTEGRATION-STATUS.zh-CN.md) |
| X 编辑轨道 | 短帖人工发布（`MANUAL_ONLY`），X Articles 支持经 `wechatsync:x` 仅建草稿不发布；按账号隔离交付包、稿件建议和本地指标复盘。已确认的账号身份与兼容规则由交付 Spec 维护。 | [X 交付与身份](SPEC-PLATFORM-DELIVERY-AUTOMATION.md#24-x-身份隔离) · [X 本地运营](X-LOCAL-LEARNING-LOOP.md) |
| 视频 | HyperFrames 0.10.84 是唯一整片渲染线（统一 v2 主链：`scripts/make_content.py run --mode STRICT` 与 `scripts/render_video_v2.py` 都调用 `src/contentops/workflow/video_production.py` 并编排 `video_v2_compose.py`）；Remotion 模板只作组件源码；Easel 退出渲染，仅保留为原生回环工作台（`scripts/easel_workbench.py`）。旁白为逐行订阅 TTS（`MiniMaxMPlanProvider`，DNA 音色/模型）或显式外部旁白音频；MiniMax 订阅 `asr-1.0` 配具名人工签批项目策略充当 ASR 检测器；H3 数字人书挡已退役（`AVATAR_BOOKENDS_RETIRED`）。回执为 `receipts/produce-video.json`（`contentops.produce-video/v2`）、`qc-report-<slug>.json`、`visual-gate.json`、待签 `human-review.json` 及参考 sidecar `assets/captions/default.srt`。旧 M5/Easel/V1/证据包链路已按 ADR-031 在 #587 删除，残留 M5 动效/预检模块在合并后复审跟进 PR #589 删除。统一 producer 在任何写入前拒绝脏主工作区（`DirtyCheckoutError` / `DIRTY_MAIN_CHECKOUT`），前置门对逐句 `pronunciation` 覆盖失败关闭 `V2_PRONUNCIATION_UNSUPPORTED`，主链契约固定 `tts_model` `speech-2.8-hd` 且 `decision_refs` 含 ADR-031。记录在案的 BGM 策略（`bgm_policy` `none`/`library`/`local-asset`）由 `production_gates.resolve_bgm` 失败关闭解析；`make_content.py run` 把解析后的文件转交 producer（`local-asset` 需要记录在案的 `--bgm-audio` 项目文件与 `CONTENTOPS_MEDIA_USE_RUNTIME_LOCK`；`BGM_CHOICE_STALE` 防止 preflight 后改动；`receipts/make-content.json` 记录不含宿主路径的 `bgm` 块）；`render_video_v2.py --bgm` 仍是直接显式文件覆盖；曲库目录为 `config/media/bgm-library.json`。视频质检、平台交付包与人工审片环节可用；双账号真实交付仍待验收，30 秒以上真实账号实跑为 `NOT_RUN`。 | [质量标准](QUALITY-STANDARD.zh-CN.md) · [视频实跑验收](REAL-DELIVERY-ACCEPTANCE.md) |
| 运营 | 每日简报汇总选题、排期、图文矩阵与账号语感样本，已有本地指标回收、实验复盘和读者反馈入箱。 | [编辑运营](EDITORIAL-OPS.md) · [指标回收](METRICS-REVIEW.md) |
| OSS 能力与接口 | 六项 Phase 1 只读交付物（平台矩阵、双草稿视图、脱敏诊断包、离线三层内容拆解、公众号 M1 就绪预检、Easel 交接/AGPL 审计）可离线检查，也可经 `contentops.py` 子命令调用。7 个 Phase 2 扩展接口（`readonly_mcp_write`、`auto_publish`、`multipost_bridge`、`online_scraper`、`auto_reply`、`proxy_fingerprint`、`outbound_alerts`）均为 `default_enabled=false`，需要显式限定范围的 `ExtensionApproval`；设计批准绝不启用它们。 | [OSS 能力接口](OSS-CAPABILITY-INTERFACES.zh-CN.md) · [运行手册](RUNBOOK.zh-CN.md) |
| 交付产物存储 | 成品文件或目录可经 `scripts/storage_deliver.py` 复制到已配置目的地（`local`、飞书云盘、Google Drive、百度网盘），默认 dry-run，带敏感级/跨境/覆盖门禁、回读校验与回执；`video_deliver.py pack` 可选接一个存储后置步骤。仅离线适配器测试；云端真实传输仍为 `NOT_RUN`。 | [存储交付](STORAGE-DELIVERY.md) · [运行手册](RUNBOOK.zh-CN.md) |

所有真实平台草稿、回读与发布、实机工作台交接/渲染及 Provider 外发仍为 `NOT_RUN`。离线 OSS 套件已在本地通过，但通过不等于实机验收，`production_ready` / `publish_authorized` 仍为 `false`。

Easel 固定为 `v0.3.0`（`bb3c8ff0463f`），TrendRadar 固定为 `v6.11.0`（`ceabb027`）。实际可用性由本机已安装的运行时和授权配置决定。 [Easel 锁文件](../runtime/easel.lock.json) · [TrendRadar 锁文件](../runtime/trendradar.lock.json)

`resolve_easel.py --bootstrap` 只以当前引擎声明的 pin 根目录为目标；若该目录与另一已声明引擎根目录（例如 `.runtime/easel` 的 v0.2.1 回滚树）重叠，或经过符号链接/junction 别名，则在任何改动之前失败关闭。`bootstrap.ps1` / `bootstrap.sh` 完成既有工具链与锁文件检查后转交给同一受保护解析器，并透传其退出码。该行为仅由合成夹具、静态检查与仅解析的原生语法检查验证，不代表真实运行时结果；本次未对实机运行时执行重新引导。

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

### Git — 2027-01-03

Issue #258 的历史核对基线为 `main` @ `fa527ff5`。本轮核对使用下表基线。

| 项目 | 状态 |
|---|---|
| 默认分支 | main @ `e12b94be`（origin/main，已合入 Spec #596 / PR #602） |
| 当前维护切片 | `chore/gov-closeout-and-fix-581`：修复 Issue #581（`scripts/run_ci_tests.py` 按套件隔离 `pytest` `--basetemp` 与 `TMP`/`TEMP`/`TMPDIR`），并对齐 PR #602 合并与历史 PR 归档（`#601`、`#595`、`#559`、`#551`、`#423`、`research/video-line-workbench`）后的 `config/governance/branch-registry.json`。 |

### Git — 2027-01-02

Issue #258 的历史核对基线为 `main` @ `fa527ff5`。本轮核对使用下表基线。

| 项目 | 状态 |
|---|---|
| 默认分支 | main @ `4fc1d068`，已合并六栏目方案 PR #591 |
| 视频试制 | #550 两段纸面分镜已记录，#556 [同屏比较](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/556#issuecomment-8285069624) 按片段验收 |

### Git — 2027-01-01

历史 Issue #258 核对基线：`main` @ `fa527ff5`（仅保留作验证参考，非当前快照；当前快照基线为 `3e583b7b`，见下表）。

| 项目 | 验证基线 |
| --- | --- |
| 默认分支 | main @ `3e583b7b`（origin/main；PR #589 于 2027-01-01T11:16:35Z squash 合并，父提交 `f7e7fbe8`，远端分支 `fix/582-final-review-20270101` 已删除；已含 PR #588） |
| 分支 | `refactor/video-chain-optimize-20270101`（视频链优化轮次，PR #590，基于 `3e583b7b`；Spec #582；ADR-031；Refs #582 #588 #589 #251） |
| 存储模块 | `config/storage/destinations.json`、`src/contentops/storage/`、`scripts/storage_deliver.py`、`docs/STORAGE-DELIVERY.md`、ADR-024；`tests/test_storage_delivery.py` 离线检查 |
| 主链与能力销钉 | 统一 HyperFrames 0.10.84 v2 producer `src/contentops/workflow/video_production.py`，经 `make_content.py run --mode STRICT` / `render_video_v2.py` → `video_deliver.py pack`；回执 `contentops.produce-video/v2`、`qc-report-<slug>.json`、`visual-gate.json`、待签 `human-review.json`、参考 SRT `assets/captions/default.srt`；逐行 TTS（`MiniMaxMPlanProvider`，DNA `founder_primary_v1`/`speech-2.8-hd`）或外部音频，授权词级 ASR（`transcribe_words_authorized`，`receipts/asr-usage.json`）；H3 书挡退役（`AVATAR_BOOKENDS_RETIRED`）；M5/Easel/V1/证据包/M4.5/demo 链路已按 ADR-031 在 #587 删除，残留 M5 动效/预检模块（`m5_motion_stage.py`、`motion_backend.py`、`m5_preflight.py`、`m5_account_dna.py`、`m5_media_use_stage.py`）在 PR #589 删除；任何写入前拒绝脏主工作区（`ensure_writable_checkout`，`DirtyCheckoutError` / `DIRTY_MAIN_CHECKOUT`）；v2 前置门对非空 `pronunciation` 失败关闭 `V2_PRONUNCIATION_UNSUPPORTED`；Easel 仅回环工作台；契约 `config/media/video-master-chain.json`（`tts_model` `speech-2.8-hd`、`decision_refs` 含 `ADR-031`、规范 profile sha256 `8ab90d568054635613f7bfad08e2e578a9239d1d8f60fb799f5abb153e0ceb3c`）；记录在案的 BGM 策略由 `production_gates.resolve_bgm` 失败关闭解析（`none`/`library`/`local-asset`；曲库目录 `config/media/bgm-library.json`；`local-asset` 需要记录在案的 `--bgm-audio` 项目文件与 `CONTENTOPS_MEDIA_USE_RUNTIME_LOCK`；`make_content.py run` 转交解析后的文件，`BGM_CHOICE_STALE` 防止 preflight 后改动，`receipts/make-content.json` 记录不含宿主路径的 `bgm` 块；`render_video_v2.py --bgm` 直接覆盖不变）；晋升前两遍 loudnorm（ebur128 复验）与 yuv420p/BT.709/+faststart 硬门；`config/ci/test-suites.json` 在册套件 197/197 |
| 本机就绪 | `local` READY；`feishu` NOT_CONFIGURED；`google_drive` / `baidu` `TOOL_NOT_INSTALLED` |
| 未运行 | 30s+ 双账号在线 TTS/ASR 正式题材实跑与具名人审 `NOT_RUN`；远端 Actions `NOT_RUN`；`visual_qc` suggested 阈值硬门待 #561 拍板；云端真实传输 `NOT_RUN` |

### Git — 2026-12-31（视频线 v2 收口 —— 分支 `feat/video-chain-v2-consolidation`）

历史 Issue #258 核对基线：`main` @ `fa527ff5`（仅保留作验证参考，非当前快照）。

| 项目 | 验证基线 |
| --- | --- |
| 默认分支 | `main` @ `f229bd4b`（PR #569 已合入：恢复本文件中的 #258 基线锚点） |
| 分支 | `feat/video-chain-v2-consolidation`（领先 `main` 15 个提交，Draft PR）；已记录 ADR-026/027/028；已合入 HyperFrames 0.10.84 v2 主链；旧渲染入口退场；11 篇过期 Tier-1 文档已双语同步 |
| 离线检查 | `python scripts/dev_check.py` 本地 13/13 项通过；`config/ci/test-suites.json` 在册套件 207/207 |
| 未运行 | 远端 GitHub Actions `NOT_RUN`；30 秒以上真实账号实跑、实机渲染、平台交付、外发与具名人工验收仍为 `NOT_RUN` |

### Git — 2026-12-30（OSS Phase 1/2 验收收口）

历史 Issue #258 核对基线：`main` @ `fa527ff5`（仅保留作验证参考，非当前快照）。

| 项目 | 验证基线 |
| --- | --- |
| 默认分支 | `main` @ `fe1e2b81`（PR #566 已合入：关闭 OSS Phase 1/2 离线验收缺口，并把 `extensions_status`、`diagnostic_bundle`、`content_breakdown`、`easel_handoff_audit`、`gzh_m1_readiness` 接入 `scripts/contentops.py`） |
| 离线 OSS 套件 | 本地 7 个套件通过：平台统一矩阵 15/15、公众号 M1 就绪 12/12、Easel 交接审计 7/7、双草稿视图 15/15、脱敏诊断包 8/8、内容拆解 11/11、Phase 2 扩展 12/12；`config/ci/test-suites.json` 共登记 203/203 个套件 |
| Phase 2 接口 | 7 个默认关闭扩展接口（`default_enabled=false`）；未启用任何接口；实机动作 `NOT_RUN` |
| 未执行 | 远端 GitHub Actions `NOT_RUN`（Billing & plans 账单/限额）；真实平台草稿/回读/发布、实机渲染、Provider 外发与具名人工验收仍为 `NOT_RUN` |

### Git — 2026-12-30（Strategy 合仓收口与私有切换）

| 项目 | 验证基线 |
| --- | --- |
| 默认分支 | `main` @ `0d95aae2`（私有仓库；经 PR `#553` 将 `X-SuperPlay-Strategy` 94 条原历史 + 2 条 cherry-pick 线性迁入与 `legacy-archive/` 合入 `strategy/`，验证并备份后原仓已归档并删除） |
| 同步与接线 | `tests/test_strategy_sync.py` 已接入 `scripts/dev_check.py` 与 `config/ci/test-suites.json`（覆盖 20 平台、`check_docs.py`、51 条 `strategy/tests`、`check_platform_status_sync.py --strict` 及 YAML 解析版 X 账号一致性） |
| 跨仓引用 | `OPC-Blueprint` PR `#225` 与 `Personal-OS` PR `#53` 已合并 |
| 未执行 | 远端 GitHub Actions `NOT_RUN`（Billing & plans 账单/限额）；真实平台交付、渲染、Provider 外发与具名人工验收仍为 `NOT_RUN` |

### Git — 2026-12-29（治理台账收口）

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
