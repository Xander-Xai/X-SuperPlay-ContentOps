---
translation_of: docs/ARCHITECTURE.md
language: zh-CN
translation_status: synced
---

# 架构

[English](ARCHITECTURE.md) | [简体中文](ARCHITECTURE.zh-CN.md)


> 最后验证：2027-01-03（16:9 画幅解锁与失败关闭 `custom_scene` 注入，Spec #596 / T1 #597；详见下方验证日志）。

**验证日志：**

- **2027-01-03**：`video_v2_compose.py` 新增 `resolve_canvas`（默认 `1080×1920` + 横屏 `1920×1080`）与 `load_custom_scene_templates`（项目内 `.json`/`.html` 定制片段注入单一暂停 GSAP 时间轴，含资产路径改写与失败关闭的路径/安全/证据门禁；Spec #596、T1 #597）。
- **2027-01-02**: `derivation` 在既有 HyperFrames 场景模板内实现保留行，两次显示都由统一 v2 时间轴调度（#556）。
- **2027-01-01**，分支 `feat/unified-video-master-chain`（ADR-031，Spec #582；T4 #586 / T5 #587）：唯一整片路线为统一 HyperFrames 0.10.84 v2 producer `src/contentops/workflow/video_production.py`，由 `scripts/make_content.py run --mode STRICT` 与 `scripts/render_video_v2.py` 调用；逐行订阅 TTS（`MiniMaxMPlanProvider`，DNA 音色 `founder_primary_v1` / `speech-2.8-hd`）或 `--narration external-audio --narration-audio <path>`，词级 `asr-1.0` 由人签 `asr_policy` 授权（`transcribe_words_authorized`，`receipts/asr-usage.json`）；回执 `receipts/produce-video.json`（`contentops.produce-video/v2`）、`qc-report-<slug>.json`、`visual-gate.json`、待签 `human-review.json` 与参考 sidecar `assets/captions/default.srt`（字幕仍为原生 `hyperframes_captions_track/v1`）；H3 数字人书挡退役（`AVATAR_BOOKENDS_RETIRED`）；M5/Easel/V1/证据包/M4.5/demo 链路与 `assemble_easel.py` 已在 #587 删除；Easel 仅保留回环工作台参考。合并后复审跟进 PR #589 删除残留 M5 动效/预检模块（`m5_motion_stage.py`、`motion_backend.py`、`m5_preflight.py`、`m5_account_dna.py`、`m5_media_use_stage.py`）及其死调用方（`production_gates._effective_motion_backend`、`motion_planner.build_auto_plan`、`m5_storyboard_stage.stage_storyboard`）；`motion_planner.py` 现仅保留 `MotionPlanError`、`_topic_kind`、`_labelled_steps`、`fit_cues_to_retained_slot`，`m5_storyboard_stage.py` 仅保留对齐/槽位/校验辅助。`produce_video_v2` 在任何写入前通过 `ensure_writable_checkout` 拒绝脏主工作区（`DirtyCheckoutError` / `DIRTY_MAIN_CHECKOUT`），前置门对任何非空 `pronunciation` 值失败关闭 `V2_PRONUNCIATION_UNSUPPORTED`，`config/media/video-master-chain.json` 固定 `tts_model` `speech-2.8-hd` 且 `decision_refs` 含 `ADR-031`；在册 CI 套件 197/197。
- **2027-01-01**，分支 `feat/574-master-chain-capability`（Spec #574，ADR-029；Refs #550 #556 #561 #251）：新增 `config/media/video-master-chain.json` 与 `master_chain_profile.py`（回执绑定 `master_chain_profile_sha256`、`OFF_MAIN_CHAIN_ENGINE` 守卫、与 `hyperframes_runtime.VERSION` 及 npm `package.json` 双重销钉校验）；`hf_scene_templates.py` 新增 `formula_reveal`/`derivation`（Manim 配方语义、共享锚点不动、非重叠顺序交接），采用 HyperFrames 官方三平台交集安全区与 Pillow `getbbox`+中文 1.0em 下限量测且全模板兑现 `font_size_px`；`plan_scenes` 支持导演镜头运动（连续推近 ≤2 次）、可选 `caption_track` 词锚点（`timing_source=word-anchor`）与按镜头作用域的 `highlight_terms` 字幕高亮（并修复 W2 `visibility:hidden` 字幕不可见 bug）；`master_chain_qc.py` 实现两遍 `linear=true` loudnorm + 权威 ebur128 实测复验（`measure_audio`，−14±1 LUFS、TP ≤ −1.5 dBTP 精确上限）、`yuv420p`/BT.709/`+faststart`（`moov<mdat`）硬门，在原子晋升前的同一 staging 文件上执行前后两次全解码与时长校验；视觉节奏指标为 `source: suggested`、`hard_gate: false`，未达标记 `ADVISORY_FAIL` 且绝不置 `production_ready=true`。 本机零付费 15.1s 五类镜头真实渲染冒烟通过（`hyperframes check` `state=OK`、七域 0 error；ebur128 −19.9→−14.0 LUFS、TP −1.8 dBTP；`moov=32<mdat=17140`；SHA 匹配；抽帧证实字幕可见），详见 `research/v2-master-chain-capability-smoke-2027-01-01.md` 与 ADR-029。legacy M5/`make_content.py run` 切流已由 ADR-031 取代并在 #587 删除；30s+ 双账号正式实跑与人审仍为 `NOT_RUN`。；并按 ADR-030 从仓库与本机彻底卸载移除 Manim、Motion Canvas、Huashu Art Motion、Huashu Motion 运行时、适配脚本与锁文件（M5 clip 仅保留 Remotion），Easel 仅作工作台参考。
- **2026-12-31**，分支 `feat/video-chain-v2-consolidation`（基线 `main` @ `f229bd4b`）：记录 ADR-026/027/028 —— HyperFrames 0.10.84 是唯一整片渲染线（`src/contentops/workflow/video_v2_compose.py` + `scripts/render_video_v2.py`；Remotion 模板只作组件源码，不执行 `remotion render`；Easel 退出渲染，仅保留为原生回环工作台 `scripts/easel_workbench.py`）；MiniMax 订阅 `asr-1.0` 配具名人工签批策略（`scripts/asr_authorize.py`、`asr_policy.py`）取代无条件 `ONLINE_ASR_BLOCKED`，`produce-video` 改走 `make_content.py run --mode STRICT`；质量标准按账号 DNA/题材配置纠偏并新增 `contentops.media.aigc_disclosure` 声明清单；旧渲染入口已删除（`render_film.py`、`animation_preview.py`、`build_motion_film.py`、代码动画样片驱动/打包/拆分、`huashu_motion.py` CLI 与 `media/huashu_motion.py`）；`config/ci/test-suites.json` 在册套件 207/207。仅离线验证：30 秒以上真实账号实跑、实机渲染、平台交付与外发仍为 `NOT_RUN`。新增 V2（HyperFrames 主链）流水线；Easel `assemble.py` 适配层保留到 M5 合成的分阶段迁移。
- **2027-01-01**（Issue #570：新增交付产物存储适配层 `src/contentops/storage/`、`scripts/storage_deliver.py` 与 `config/storage/destinations.json`；仅打包后复制，不改发布或生产门禁；云端真实传输 `NOT_RUN`。）
- **2026-12-30**（PR #566：组件图加入 `src/contentops/extensions/`、只读 OSS 模块/CLI 与默认关闭边界；运行时边界未变，仅离线校验。）
- **2026-12-30**（PR #553 将 `X-SuperPlay-Strategy` 线性合入 `strategy/` 并新增 `tests/test_strategy_sync.py` 跨目录防漂移门禁；运行时模块边界不变，仅离线校验。）
- **2026-12-29**（PR #496–#498：`contentops.workflow.motion_backend`（`contentops.motion-backend/v1`）是 M5 动效后端唯一权威；`scripts/production_gates.py`、`m5_preflight.py` 与 `m5_motion_stage.py` 共用其绑定输入摘要的决策并记录在 `receipts/m5-preflight.json`，预检在动效被禁用、未设置或非 Huashu 时跳过 Huashu 探测，动效阶段在记录缺失或过期时失败关闭；Manim 新增 5 个 Pango 矢量场景、`sub_beats` 校验与仅能力探测的 TinyTeX 探针；仅离线测试，真实渲染为 `NOT_RUN`。）
- **2026-12-28**（PR #491 在 `m5_account_dna`、`rights_gate`、`m5_asset_stage`、`m5_production` 加固 fail-closed 边界；架构未变。）
- **2026-12-28**（历史 X 草稿对账防护；架构未变。）
- **2026-12-28**（PR #478 / #140-T4 提取 `contentops.workflow.m5_finalize`；行为未变。）
- **2026-12-27** — 与受保护的 `main` @ `118ab6a2` 同步：#441 ASR 出口/成本授权、#442 合成事务/锁恢复与 #438 BGM 曲库阶段在生产链中共存；仅离线测试。
- **2026-12-27** — 草稿 #370 为既有制作检查增加按需只读的 M5 本地素材建议（`--visual-advice`）；复用 S4 取材函数与权利校验，不改 M5 动效编排，也不授予制作或发布许可。
- **2026-12-27**（Issue #258，`fix/258-ci-skill-baseline`）——架构边界未变；Issue #258 新增 `scripts/test_harness.py` 诚实汇报 SKIP/执行数，并把 `dev_check.py` 检查分为 repo 与 host_specific。工作树本地 `.agents/skills` 优先于只读宿主 store，绝不写全局库。
- **2026-12-27**（Issue #256 AC2–AC4 运行时安全，基于 `main` @ `84d788a5`）。复核 Easel 引擎/宿主/解析器与 M5 预检改动：v0.3.0 活动树（`.runtime/easel-v030`）不变，回滚树（`.runtime/easel`）绝不会被选为生产；架构边界未变。
- **2026-12-27**（PR #443 主线同步：`main` @ `d631ab4e` 已含 #441 ASR 外发/成本授权与 #442 合成锁/恢复，并保留 #424 图文视觉证据复切）。仅离线验证，真实平台交付仍为 `NOT_RUN`。
- **2026-12-26**（#424 复切，基于 `main` @ `176973ae`；Refs #253 #255 #295，承接 #421 剩余图文条款）。声明 `visual_evidence_required` 的当前图文 brief 执行逐图 role/origin/ALT/AIGC/权利/位置契约，把图片与权利文档字节绑定进文案审核和回执（`visual_binding`），交付前须有已绑定回执（未绑定的本地回执进入 `RECONCILE_DELIVERY`，不会升级）。Studio 预览检查兼容 Windows 换行；真实平台交付仍为 `NOT_RUN`。
- **2026-12-26**（草稿 PR #376，Refs #294）。声明循环音乐时，Easel 中间成片先验音轨覆盖，再复制或烧录字幕；保留显式零 `bgm_volume`，回执携带 `bgm_timeline`。
- **2026-12-26**（fix/306-qc-artifact-binding-governed，基于受保护的 main @ 2f5d5987；Issue #306）。技术 QC 回执绑定实测视频 SHA-256：字节未变才保持有效，同路径替换或旧版仅路径回执视为过期，可变输入或 QC 进程失败不能把旧 PASS 升级，重新对当前字节执行 QC 可恢复有效性。人工审核与发布门禁保持关闭；assembler 原子化留在独立任务（#319）。
- **2026-12-26**（#311 离线候选）。现有 M5 将强制标志传给支持的单镜头适配器，注册和缓存命中分开。
- **2026-12-26**（`feat/graphic-account-isolation-image-strategy`，基于 `main` @ `bf1a62f2`）。新增 `src/contentops/platforms/account_profiles.py`，负责按账号隔离浏览器 profile 并匹配登录身份；`image_router` 将技能卡、内置参考原文与编译规则注入 prompt 与 HTML 规则校验；`graphic_brief.write_delivery_receipt` 把预览/尝试回执与已验证回执分开落盘。
- **2026-12-26**（#320 离线 ASR 边界，基于 `main` @ `2f5d5987`）。旁白回检不再自动启动线上检测通道；缺少检测证据不等于通过，账号绑定自动准备检查失败即关闭。机检证据和人工批准仍分离。
- **2026-12-24**（图文闭环整改分支，基于 `main` @ `63b46a20`）。新增 `src/contentops/graphic/image_router.py`、`src/contentops/graphic/browser_runtime.py`、`src/contentops/workflow/creator_grill.py`、`scripts/batch_deliver.py` 与 `scripts/draft_attempts.py`；掘金 profile 与 WeChatSync 隔离，旧批量/dispatch 保持失败即关闭。
- **2026-12-22**，PR #404 (`28e1ef58`). 旧批量入口与 dispatch 保留门禁拒绝原因，门禁允许时也在传输前阻断。`graphic_specs` 分别读取 `pack_projection` 和 `native_format`，并提供 `allowed_accounts`。
- **2026-12-21**（PR #387，`wechat_article` 切片）。新增 `src/contentops/graphic/wechat_theme.py`、`scripts/gzh_brief.py`、`scripts/gzh_deliver.py` 与走 `process_utils.hidden_run(..., input=...)` 的 `scripts/codex_imagegen.py`；`wechat_draft.py` 新增正文图 CDN 改写、回读归一化与双账号凭据槽位。边界与 `DRAFT_ONLY` 策略未变。
- **2026-12-20** — 仅在显式请求时，既有制作检查用 M5 项目本地素材及权利校验调用 S4 取材函数；M5 动效编排保持独立，不改默认流程。
- **2026-12-19**——合成适配器在同目录暂存并解码候选后提升；质检消费者复核上游记录的视频 SHA，名称与路径相同不再推断成片版本。
- **2026-12-17**（X 本地候选）。个人经验只存私有案例、机制与回执，权威发布指标仍由原表与确认的账号 DNA 管理；不新增抓取、联网或发布路径。
- **2026-12-13**——`media/paid_lease.py` 现在也负责恢复（`describe_request`、`orphan_requests`、`mark_orphan_ambiguous`、`claim_persisted_result`），`scripts/paid_lease.py` 是其唯一控制台；H3 Provider 先写恢复标记、后写私有任务记录，并在清除记录前先迁移租约。
- **2026-12-12**（整合分支）。`workflow/x_daily.py` 把 publish/editorial/hotspot 模块组合成 X 日常运营服务（除 `package_post`、`record_publish`、`ingest_metrics` 外只读）；`platforms/delivery_gate.py` 按 blocker 撤销的权限分级；`routing/router.py` 在写入时强制迁移表并拒绝与自身路由矛盾的已存状态；`media/asset_execution.py` 为每个 beat 写一份证据回执；生产视频步骤必须 `--mode STRICT`。
- **2026-12-11**（P0 安全分支）。`media/` 新增 `paid_lease.py`：每个 MiniMax 计费请求（H3、Speech、Image、原生 T2A）一份跨进程持久化预留，OS 锁 + 不自动过期的 RESERVED/RUNNING/SUCCEEDED/DEFINITELY_NOT_SUBMITTED/AMBIGUOUS 状态；H3 HTTP transport 在没有 RUNNING 租约时拒绝 `create_task`。Bundle 消费现在要求 `status: approved`。
- **2026-12-09** —— 已复核本次改动的行为差异；本文其余事实未变。
- **2026-12-08**，复核 X V2.0-R1 变更（实验节奏、默认 text、短帖审核范围、状态兼容）；本文档其他事实未变。
- **2026-11-26**，#219 共享文案与离线图文入口核对；#219 已合并到 `main`（12f9065d）。
- **2026-11-21**，核对 #204/#205：M5 的 ASR 与字幕实现移入 `workflow/m5_asr_stage.py` 和 `workflow/m5_subtitles_stage.py`，旧编排器继续提供兼容入口，证据、真人审核、发布授权均不变。
- **2026-11-14**；X / 跨平台本地数据回流只生成待审主题，不授予自动平台动作。X 原创稿记录通过显式 `post_format=text|image` 区分纯文字与图文，图文继续校验图片/ALT；人工评分按技术/新闻与泛兴趣模式分流。发布包与原有数据回流仍只面向人工，不执行X平台动作。本分支增加离线 X 数据分析工具，指标结果仅写本地，策略审查后才可路由下一轮内容。

> 系统是什么。边界在哪里。组件如何调用。
> 描述 2026-11-02 宿主决策后的目标架构，并标明今天已验证的部分。
> 目标章节不等于已运行能力。

## 系统边界

```mermaid
flowchart TB
    OPC["X-SuperPlay-OPC-Blueprint<br/>业务事实来源（独立仓库）<br/>Source / Proof / Permission / PD State"]

    subgraph CO["X-SuperPlay-ContentOps（本仓库：可执行内容生产运行时）"]
        C1["SourceArtifact 摄取 + 证据与声明绑定（M5）"]
        C2["脚本 → 分镜 + 资产规划与 media-use（M4.5 / M5）"]
        C3["媒体生成（MiniMax）+ 语音合成（edge-tts、Windows SAPI）"]
        C4["视频合成（Easel 适配器）+ 自动 QC"]
        C5["人工审核门禁（永不自动批准）+ 完整溯源回执"]
        C1 --> C2 --> C3 --> C4 --> C5
    end

    subgraph EASEL["Easel v0.3.0（活跃固定上游，受门禁保护；v0.2.1 仅作回滚）"]
        EA1["今天实际执行：auto-short-video/assemble.py · tts.py（V1）"]
        EA2["目标宿主面（尚未运行）：Agent、Web 工作台、114 个 Skill"]
    end

    GUARD["src/contentops/easel/<br/>默认拒绝的宿主边界<br/>仅监听 127.0.0.1 · 只读白名单 · HOST_BLOCKED"]
    TOOLS["FFmpeg / 确定性工具<br/>渲染与媒体工具"]

    OPC --> CO
    CO --> EASEL
    EASEL --> GUARD --> TOOLS
```

## 宿主接管（ADR-016）

Owner 于 2026-11-02 决定把完整 Easel 系统作为生产底座，取代 ADR-015 D1。
今天已验证的活跃运行时是固定的 v0.3.0（`.runtime/easel-v030`，commit `bb3c8ff`）；v0.2.1 / `3fe2d99` 只作回滚树。工作台/Agent 面是**目标**，不是已接通能力。

| 事实 | 状态 |
|---|---|
| 固定上游 | v0.3.0，commit `bb3c8ff`，只读；v0.2.1 / `3fe2d99` 是回滚树 |
| 宿主入口 | 只有 `scripts/easel_host.py` |
| 监听 | `127.0.0.1`；不使用上游的 `0.0.0.0` |
| 方法 | 仅 `GET`、`HEAD`、`OPTIONS` |
| 写操作 | 在到达上游前拒绝（发布、登录、凭据、设置、环境安装、删除） |
| 当前宿主状态 | 本机在 FastAPI/uvicorn 存在且宿主安全审查记录前为 `HOST_BLOCKED` |
| 宿主不携带 | 批准、发布授权、Provider 花费、账号访问 |

门禁是策略边界，不是操作系统沙箱。宿主正在运行，并不等于某个内容包已获批准。
见 [ADR-016](adr/ADR-016-easel-host-adoption.md)。

## 生产线

两条产线共享证据与审核机制，随后各自进入独立的生产流程。分化早于渲染步骤：
视频脚本与图文大纲本身就是不同的产物。

```mermaid
flowchart TB
    subgraph S0["共享底座（第 0 层）"]
        S1["账号定位 → 选题 → Brief"]
        S2["SourceArtifact + ClaimLedger（权限感知证据）"]
        S3["权利校验（Rights Gate）"]
        S1 --> S2 --> S3
    end

    subgraph VL["视频产线（copy-to-video/v1）"]
        V1["脚本 → 分镜 → 配音 / 字幕"]
        V2["合成（Easel v0.3.0）→ 视频 QC"]
        V1 --> V2
    end

    subgraph GL["图文产线（copy-to-graphic/v1）"]
        G1["大纲 / 正文 → 平台适配"]
        G2["配图 / 卡片 → 排版（HTML/MD）→ 图文 QC"]
        G1 --> G2
    end

    HR["人工审核门禁 → 交付包 + 回执"]
    PV["视频（6 平台）：抖音 · 视频号 · 小红书视频 · B站 · 快手* · YouTube"]
    PG["图文（7 平台）：公众号 · 知乎 · CSDN · 掘金 · 头条 · 微博 · X"]
    PUB["由运营者手动发布 → 由运营者回填真实 URL"]

    S3 --> VL & GL
    V2 & G2 --> HR
    HR --> PV & PG --> PUB
```

规则：

1. **只有一层证据。** 两条产线读取同一份 `SourceArtifact` 与 `ClaimLedger`。
   一条声明被修正时，两条产线的产物都要失效，而不是只失效一条。
2. **视频产线就是 `contentops.copy-to-video/v1`。** 它的阶段（`script → audio →
   storyboard → assets → compose → quality`）是视频专用的，且**不为了看起来通用而改名**。
3. **图文产线不复用这些阶段。** 配音和分镜对一篇文章没有意义。它运行
   `contentops.copy-to-graphic/v1`（`brief → outline → draft → images → layout →
   quality → delivery`），并复用门禁的顺序、指纹失效与人工批准，而不是另造一套。
   产物经过三个具名步骤，且都不发布：`scripts/graphic_package.py` 生成的**人工包**
   （停在 `AWAITING_MANUAL_REVIEW`）、`scripts/render_cards.py` 与
   `scripts/render_article.py` 的**渲染/校验**步骤（调用固定版本 Easel Skill，回执恒为
   `production_ready: false`），以及 `scripts/platform_delivery.py` /
   `scripts/*_deliver.py` 的**交付包**（经进程边界只创建草稿）。
4. **平台适配器是交付，不是生产。** 任何平台都不拥有自己的生产引擎。
   见 §ContentOps 不拥有。
5. **共享引擎的抽象是挣来的，不是假设的。** 只有当两条产线真的出现重复代码时，
   才提取公共抽象。
6. **一个 Bundle、两个 handoff、不共享批准。**
   `src/contentops/content_kernel/handoff.py` 校验 Strategy Bundle 并写出对应形式的
   handoff。两者携带相同 `bundle_sha256` 与来源映射；都不携带
   `publish_authorized: true`，图文包也不会继承视频审核。
7. **coding agent 通过计划驱动，而不是通过 shell。**
   `src/contentops/easel/driver.py` 给出固定 argv 的有序步骤、`READ` / `PRODUCE` /
   `HUMAN_ONLY` 三种权限，以及每次执行的回执。计划中不存在发布、凭据或安装步骤；
   驱动方请求 `human-review` 会被拒绝（ADR-017）。
8. **交付是打包，不是发布。** 每个运行器只产出交付包与草稿。上传器的退出只记为退出
   （`UPLOADER_EXIT_0`），只有人真正看到的 URL 才被登记为 URL。任何交付都不会把平台
   记录抬到 `PLANNED` 之上，`video_deliver.py dispatch` 除 `--execute` 外还需要运营授权。

## 分支层

仓库正处于收敛过程中。一个组件只有在 ```main``` 上才算“系统的一部分”。

| 层 | 所在位置 | ```main``` 状态 |
|---|---|---|
| M5 证据链、媒体、QC、Skill 路由/授权 | ```main```（PR #89） | 已实现 |
| X 发帖门禁、growth→编辑门禁 | ```main```（PR #87、#88） | 已实现 |
| 账号感知内容路由、工作流门禁、Brief/脚本/设计阶段 | `main`（S1 #93、S2 #95、路由 #114、S4 #118） | **已实现** —— brief→M5 桥仍绑定人工批准的 brief |
| 平台注册表 + Content Bundle 消费 | `main`（PR #101） | **已实现**；一个注册表、一个 Bundle 消费方 |
| Easel 宿主门禁、Bundle handoff、图文包 | `main`（PR #107、#108） | **离线已实现**；依赖与安全审查前宿主保持 `HOST_BLOCKED` |
| 小红书八步工作流 | `main` 上的只校验适配器（PR #125） | **只校验**；权利未解决，不执行 |
| X 平台轨道（迁移记录、提示词引用、表格门禁） | `main`（PR #127） | **已实现**；发布仍为人工 |
| 公众号十阶段 vendored 工作流 | `main` 上的只校验适配器（PR #121） | **只校验 / 权利受阻**；vendored 树不在本仓库分发 |

合并顺序见
[CONVERGENCE-REQUIREMENTS-2026-11-01.md](CONVERGENCE-REQUIREMENTS-2026-11-01.md)。
引用未合并层的 Skill 在 [SKILL-REGISTRY.md](SKILL-REGISTRY.md) 中如实声明，
不会在 ```main``` 上被描述为可运行。

## 组件图

```text
scripts/
├── make_content.py       ← 唯一稳定生产入口（显式决策 + 门禁）
├── render_video_v2.py    ← 统一 HyperFrames v2 producer CLI（调用 src/contentops/workflow/video_production.py）
├── production_gates.py   ← 8 个 VIDEO + 6 个 GRAPHIC_TEXT 失败即拒绝门禁
├── bundle_handoff.py     ← Bundle → VIDEO / GRAPHIC_TEXT 计划
├── graphic_package.py    ← 人工图文包（停在审核）
├── render_cards.py       ← HTML 卡片 → PNG + 密度审计（固定版本 Skill）
├── render_article.py     ← 文章 HTML 校验 + 预览包装（固定版本 Skill）
├── video_deliver.py      ← 各平台视频交付包；dispatch 需运营授权
├── graphic_brief.py      ← 交付简报投影（contentops.graphic-delivery-brief/v1）
├── graphic_daily.py      ← 只读 7 平台日计划
├── graphic_operations.py ← 仅人工发布回填
├── bundle_draft.py       ← Bundle 草案准备，不发布
├── graphic_studio.py     ← 离线图文 Studio 投影
├── gzh_deliver.py        ← 公众号权威写手（wechatpy:draft）
├── zhihu_deliver.py      ← 知乎权威写手（wechatsync:zhihu）
├── juejin_deliver.py     ← 掘金权威写手（playwright:juejin）
├── toutiao_deliver.py    ← 头条权威写手（wechatsync:toutiao）
├── csdn_deliver.py       ← CSDN 权威写手（wechatsync:csdn）
├── weibo_deliver.py      ← 微博权威写手（wechatsync:weibo）
├── x_deliver.py          ← X 短帖人工包
├── x_longform.py         ← X 长文兄弟记录，人工包
├── platform_delivery.py  ← 离线打包与诊断；dispatch 失败即关闭
├── graphic_deliver.py    ← 失败即关闭的旧批量入口（DEPRECATED_ENTRY_POINT）
├── wechat_draft.py       ← 公众号草稿路径（DRAFT_ONLY，需运营授权）
├── easel_host.py         ← 受门禁保护的宿主状态 / 回环启动
├── qc_video.py           ← 自动技术与证据 QC
├── resolve_easel.py      ← 唯一运行时解析器
├── verify_easel_runtime.py ← 内容哈希校验
├── doctor.py             ← 环境检查
├── process_utils.py      ← 隐藏窗口子进程层
├── media_use_adapter.py  ← media-use 运维 CLI
├── media_use_runtime.py  ← 已批准基线 / 安装 / 锁定 / 校验
├── skill_route.py        ← 发现 + 权利感知解析（不执行）
├── skill_execute.py      ← 通过可信授权执行
├── platform_matrix.py    ← 只读 OSS 统一平台矩阵
├── dual_draft_view.py    ← 只读 OSS 本地运营 / 双草稿箱视图
├── diagnostic_bundle.py  ← 只读 OSS 脱敏诊断包
├── content_breakdown.py  ← 只读 OSS 离线三层内容拆解
├── gzh_m1_readiness.py   ← 只读 OSS 公众号 M1 就绪预检
├── easel_handoff_audit.py ← 只读 OSS Easel 交接 / AGPL 审计
├── extensions_status.py  ← 只读 OSS Phase 2 默认关闭扩展状态
├── dev_check.py          ← 统一本地门禁
└── test_basic.py         ← 脚本级冒烟套件

src/contentops/
├── evidence/             ← SourceArtifact、ClaimLedger；diagnostic_bundle.py（脱敏 OSS 诊断包）
├── content_kernel/       ← Bundle 校验 + 形式 handoff
├── easel/                ← 宿主门禁、回环生命周期与 coding agent 驱动；handoff_audit.py（OSS）
├── extensions/           ← Phase 2 默认关闭扩展接口：policy + 7 个 id（无实机动作）
├── graphic/              ← 人工图文包 + 权利绑定图片
├── gzh/                  ← 公众号运行时；m1_readiness.py（离线 OSS 预检）
├── platforms/            ← 唯一机器可读平台注册表；unified_matrix.py + dual_draft_view.py（只读 OSS）
├── workflow/             ← 视频/图文有序阶段与人工门禁
├── media/                ← 合约、计费、供应商、清单、校验、
│                           变换、QC 规范化、权利门禁、media-use；
│                           content_breakdown.py（离线 OSS 三层拆解）
├── skills/               ← 授权、执行门禁、授权来源
└── golden/               ← Golden 身份、证据锁、评审、A/B 变体

runtime/
├── easel.lock.json               ← 规范 Easel 固定版本
├── easel-runtime.json            ← 来源记录
├── media-use-runtime-baseline.json
├── media-use-package-lock.json
└── skill-registry.json           ← 已声明能力（仅 media-use）

projects/<slug>/
├── project.yaml          ← 元数据 + source_refs + media_use 请求
├── sources/              ← 真实证据
├── script/               ← 主脚本、分镜、声明
├── assets/               ← 语音、字幕、导入/生成资产
├── work/                 ← 中间渲染（gitignored）
├── final/                ← 输出 MP4（gitignored）
└── receipts/             ← 构建、QC、运行时、人工审核凭证
```

`workflow/` 包含已合并的 S1/S2 合约与门禁，以及图文合约。
`platforms/`、`content_kernel/`、`routing/` 与 `graphic/` 已通过 PR #101、#114、#118
进入 ```main```。目录存在不等于其阶段已接通。

只读 OSS CLI（`platform_matrix.py`、`dual_draft_view.py`、`diagnostic_bundle.py`、
`content_breakdown.py`、`gzh_m1_readiness.py`、`easel_handoff_audit.py`、
`extensions_status.py`）均离线、仅输出 stdout，也可经 `scripts/contentops.py` 调用。
`src/contentops/extensions/` 中的 7 个 Phase 2 扩展接口均为 `default_enabled=false`，
需要显式限定范围的批准；设计批准绝不启用它们。详见
[OSS 能力接口](OSS-CAPABILITY-INTERFACES.zh-CN.md)。

## 流水线

### 统一 HyperFrames v2 主链（ADR-026/029/031）

```text
project.yaml source_refs + 账号 DNA + 已审文案（copy_review APPROVED）+ 已签 precopy_research
  → 发布前门禁（production-intent 的 avatar_intro/outro="no"，否则 AVATAR_BOOKENDS_RETIRED）
  → 逐行订阅 TTS（MiniMaxMPlanProvider + BillingGuard，DNA 音色 founder_primary_v1 / speech-2.8-hd，0.28s 停顿）
      或显式 `--narration external-audio --narration-audio <path>`
  → 实测行时长驱动 plan_scenes 镜头边界（以声定切）
  → 人签 `asr_policy` 授权的 asr-1.0 词级时间戳（`transcribe_words_authorized`，receipts/asr-usage.json）
  → caption_track 非重叠字幕 cue（原生 HyperFrames captions 轨）与参考 sidecar assets/captions/default.srt
  → hf_scene_templates（含 formula_reveal/derivation）/ plan_scenes（镜头运动、词锚点、DNA palette）→ HyperFrames HTML + GSAP 时间线
  → `hyperframes check` 门禁 → 销钉 HyperFrames 0.10.84 受控适配器渲染
  → work/ staging 候选 → master_chain_qc：两遍 loudnorm + yuv420p/BT.709/+faststart、ebur128（−14±1 LUFS、TP ≤ −1.5 dBTP）、moov<mdat、前后全解码/时长、视觉节奏指标（suggested，hard_gate:false）
  → m5_transaction.production 项目锁内原子晋升 final/<slug>.mp4 → 规范 qc_video（qc-report-<slug>.json）+ 原生视觉 QC（visual-gate.json）+ 待签 human-review.json（engine="hyperframes"）
  → receipts/produce-video.json（contentops.produce-video/v2，state=QC_PASSED，production_ready: false，publish_authorized: false）
  → 具名 human-review.json → contentops.py status / video_deliver.py pack
```

`scripts/make_content.py run --mode STRICT`（受治理入口）与 `scripts/render_video_v2.py`（直接 CLI）都调用唯一的业务层 producer `src/contentops/workflow/video_production.py`（编排 `video_v2_compose.py`）。`--preview` 只写入 `work/`，绝不写 `final/`。Remotion 模板只作组件源码（不执行 `remotion render`），不调用 Easel（仅保留回环工作台参考，ADR-028），Manim / Motion Canvas / Huashu 运行时永不调用（`OFF_MAIN_CHAIN_ENGINE` 守卫；ADR-029）。每次渲染通过 `receipts/compose-v2.json` 的 `master_chain_profile_sha256` 绑定 `config/media/video-master-chain.json`。旧 M5/Easel/V1/证据包/M4.5/demo 链路已在 #587 删除（ADR-031）。

唯一统一链以 `PENDING_FOUNDER_REVIEW`、`production_ready: false` 结束。

## 媒体收敛

唯一的 `MediaManifest` 是资产清单的唯一来源。`assets` 是库存（可同时保留源文件与其
派生变换）；`timeline` 为每个 placement 选择恰好一个活动资产。合成读取时间线，
绝不遍历库存。

所有路径都是逻辑路径（`project://`、`repo://`），在使用点解析。已提交的清单与凭证
拒绝绝对主机路径。QC 凭证会规范化为 `contentops.qc-canonical/v1`，显式携带
`currency` 与 `graded_target`。

## media-use 集成（Issue #57）

`media-use` 是上游 HyperFrames 仓库（Apache-2.0）中的技能。它以**固定版本的外部
依赖**方式使用，不复制进本仓库（ADR-008）。

```text
src/contentops/media/media_use_adapter.py  ← 唯一知道该技能存在的模块
scripts/media_use_adapter.py               ← 运维 CLI
   status | doctor | candidates | resolve | adopt | ingest | import | verify
```

两项契约扩展使映射保持诚实：

- `AssetKind.LICENSED_EXTERNAL` —— 已授权的第三方素材。它既不是实拍捕获，也不是
  模型生成，因此同时排除在 `EVIDENCE_CAPABLE` 与 `GENERATED` 之外。
- `MediaModality.AUDIO` —— 背景音乐与音效。它不是旁白，因此不带 `asset_kind`，
  也永远不能作为证据。

导入结果写入 `contentops.media-import/v1` 回执，并进入唯一的 `MediaManifest`。
技能的 `.media/manifest.jsonl` 只用于按记录 ID 查询，绝不构成第二套资产清单。

默认全部关闭：无网络、无付费供应商、无跨项目复用、不强制指定供应商。可信主机锁
必须引用已批准的基线；干净检出默认是 `BLOCKED / MISSING_RUNTIME`。

## 平台注册表与 Content Bundle

生产与交付之间有两份契约。两者都不渲染、不发布、不花钱（ADR-015）。

```
config/registry/platforms.json              ← contentops.platform-registry/v1（数据）
src/contentops/platforms/registry.py        ← 唯一的 loader 与校验器
scripts/platforms.py                        ← list | accounts | resolve | check
docs/PLATFORM-INTEGRATION-STATUS.md         ← 人读镜像，同一 PR 更新

Strategy Content Bundle（YAML，Strategy 拥有）
src/contentops/content_kernel/bundle.py     ← 仅做消费侧校验
scripts/content_bundle.py                   ← check | summary
```

**平台注册表描述的是 ```main```，不是组合策略。** 一行说明这里有什么代码、能产出什么、被什么阻断。
`PLANNED` 表示没有平台代码；`INTEGRATED` 表示有代码且离线测试通过；非 `PLANNED` 行必须带证据。
状态是对证据的主张，不会因为账号存在、渲染通过或配置写好而升级。
GitHub 是证据基础设施，用文档记录而不登记为行，因为它没有可声明的流水线、账号或发布目标。

**Content Bundle 是计划。** Strategy 拥有模板、选题、账号处理、制作等级
（`baseline | enhanced | experimental`）与执行档位提示（`default | strict_evidence`）。
ContentOps 只在消费前检查 Bundle 是否完整：标识形状、`direct_evidence` 的声明绑定、
四条失败即关闭的不变式，以及形似凭据的字段。它不会重新推导选题，也不会把 Bundle 变成已发布内容。

跨仓所有权不变：Strategy 决定做什么，ContentOps 拥有执行证据与回执，平台执行仓库在
另一次经批准的迁移之前保留其生产权威，商业事实留在 OPC。

## Skill 路由与执行

三个问题保持分离：

| 问题 | 层次 | 由谁回答 |
|---|---|---|
| 本机存在什么？ | 发现 | `skill_route.py --list/--sources/--match` |
| 可以交给适配器吗？ | 解析 | `skill_route.py --resolve` + `runtime/skill-registry.json` |
| 真的可以执行吗？ | 执行 | 适配器、运行时锁校验器、授权门禁 |

路由器从不授予执行权。每条记录都带 `execution_authorized: false`。声明必须指向
```main``` 上存在的代码；代码未合并的 Skill 不会被声明。

## 扩展策略

```text
ADAPTER     → 封装外部 API，不修改上游
EXTENSION   → 在 X-SuperPlay 空间新增模块
CUSTOM SKILL → 在 extensions/ 或 skills/ 新增 Easel skill
UPSTREAM PATCH → 修改 Easel 源码（需补丁文件 + 测试）
FORK        → 最后手段
```

当前：无 fork。无上游修改。`scripts/assemble_easel.py` 是原 Easel 适配器，已在 #587 删除（ADR-031）；Easel 工作台参考（`scripts/easel_workbench.py`，ADR-028）保留且不改上游。

## ContentOps 不拥有

- 业务判断（在 OPC Blueprint）
- 商业事实（在 OPC）
- 平台发布（保持人工，人工门控）
- 指标抓取（尚未实现）
- 自动发布（明确不在范围内）

运营策划 V1（#216）：本地需求与同行案例、建议选题评分、成本分级、原生变体、日历与系列规划；不改变研究、版权或发布门禁。详见 [EDITORIAL-OPS.md](EDITORIAL-OPS.md).

#211/#208 候选分支：从现有已审核 VIDEO 文案逐字派生 GRAPHIC_TEXT，共享文案 ID、研究/文案摘要、Bundle、claim/evidence 绑定；独立素材与审核。新增六个非 X 平台离线打包入口，不创建平台草稿、升级状态或发布。X 与小红书图文排除；当前仅同仓 projects/、同 Bundle、同账号 treatment、同主题的逐字派生，已通过 PR #219 合并到 `main`（12f9065d）；#211/#208 仍开放，等待真实双格式验收。
