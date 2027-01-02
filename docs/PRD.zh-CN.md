---
translation_of: docs/PRD.md
language: zh-CN
translation_status: synced
---

# PRD — X-SuperPlay ContentOps 运行时


> Last verified: 2027-01-03. 单一 HyperFrames v2 主链现支持原生 `1920×1080` 横屏与项目内 `custom_scene` HTML/SVG/GSAP 场景注入，且 `custom_scene` 不计入实测证据（Spec #596、T1 #597）。
> Last verified: 2027-01-02. 未来智能机制拆解用双结果同屏对照说明改动条件及影响。FIFO 切片在现有推导场景提供这项选项（#556）。
> 最后验证：2027-01-01，分支 `feat/unified-video-master-chain`（ADR-031，Spec #582；T4 #586 / T5 #587）：唯一整片路线为统一 HyperFrames 0.10.84 v2 链（`make_content.py check` → `run --mode STRICT` → `video_deliver.py pack`）；逐行订阅 TTS（DNA 音色 `founder_primary_v1` / `speech-2.8-hd`）或显式外部音频、人签 `asr_policy` 词级 ASR、回执 `contentops.produce-video/v2` / `qc-report-<slug>.json` / `visual-gate.json` / 待签 `human-review.json` / 参考 `assets/captions/default.srt`；H3 书挡退役（`AVATAR_BOOKENDS_RETIRED`）；旧 M5/Easel/V1/证据包/M4.5/demo 链路已在 #587 删除；发布与人审边界不变。
> 最后验证：2027-01-01，分支 `feat/video-chain-v2-consolidation`（ADR-030，Issue #579）：视频产品范围保留 HyperFrames 0.10.84 主链与 Remotion 模板/clip；Manim、Motion Canvas、Huashu 引擎接入全部移除并卸载；Easel 仅作工作台参考；发布与人审边界不变。
> 最后验证：2027-01-01，分支 `feat/574-master-chain-capability`（Spec #574，ADR-029）：v2 主链产品能力固定为契约 `contentops.video-master-chain/v1`（回执绑定 `master_chain_profile_sha256`），新增 Native `formula_reveal`/`derivation` 视觉类型、导演镜头运动与词锚点、按镜头作用域的字幕高亮与官方安全区，并在晋升前执行两遍 loudnorm（ebur128 实测 −14±1 LUFS、TP≤−1.5 dBTP）、yuv420p/BT.709/+faststart 与失败保留旧 `final/` 的原子晋升。视觉节奏阈值保持 `suggested` advisory（`hard_gate: false`）待 #561 拍板。发布边界（`production_ready`/`publish_authorized` 为 false、必须人审）不变；原 ADR-026 D4 分阶段切换规则已由 ADR-031 取代且 M5 路线已在 #587 删除；30s+ 双账号正式实跑仍 `NOT_RUN`。
> 最后验证：2026-12-31，分支 `feat/video-chain-v2-consolidation`（基线 `main` @ `f229bd4b`）：记录 ADR-026/027/028 —— HyperFrames 0.10.84 是唯一整片渲染线（`src/contentops/workflow/video_v2_compose.py` + `scripts/render_video_v2.py`；Remotion 模板只作组件源码，不执行 `remotion render`；Easel 退出渲染，仅保留为原生回环工作台 `scripts/easel_workbench.py`）；MiniMax 订阅 `asr-1.0` 配具名人工签批策略（`scripts/asr_authorize.py`、`asr_policy.py`）取代无条件 `ONLINE_ASR_BLOCKED`，`produce-video` 改走 `make_content.py run --mode STRICT`；质量标准按账号 DNA/题材配置纠偏并新增 `contentops.media.aigc_disclosure` 声明清单；旧渲染入口已删除（`render_film.py`、`animation_preview.py`、`build_motion_film.py`、代码动画样片驱动/打包/拆分、`huashu_motion.py` CLI 与 `media/huashu_motion.py`）；`config/ci/test-suites.json` 在册套件 207/207。仅离线验证：30 秒以上真实账号实跑、实机渲染、平台交付与外发仍为 `NOT_RUN`。产品范围与发布边界不变。
> 最后验证：2027-01-01（Issue #570：新增交付产物存储模块；产品范围与发布边界不变；仅离线。）
> 最后验证：2026-12-30（PR #553 将 `X-SuperPlay-Strategy` 合入 `strategy/` 并将 `x_growth_contract.py` 扩展支持双主 X 账号 + 兼容别名；产品范围与发布边界不变。）
> 最后验证：2026-12-29（PR #496–#498：M5 有效动效后端由 `contentops.motion-backend/v1` 一处解析，并把输入摘要绑定到 `receipts/m5-preflight.json`；显式 `motion:none` 仍是不可覆盖的人工决定，缺失、损坏或过期的预检回执在花费前阻断渲染；Manim 新增 5 个场景、`sub_beats` 与 TinyTeX 探针均为能力范围，真实渲染 `NOT_RUN`；产品范围与发布边界未变，仅离线。）
> 最后验证：2026-12-28（PR #491 视频收敛边界加固；产品范围未变。）
> 最后验证：2026-12-28（历史 X 草稿对账防护；范围未变。）
> 最后验证：2026-12-28（PR #478 / #140-T4 内部重构；产品范围未变。）
> 最后验证：2026-12-27 — 与受保护的 `main` @ `118ab6a2` 同步：运营者 BGM 曲库增益仍从旁白零偏移起算，合成使用 #442 项目事务锁，在线 ASR 需 #441 显式授权；未宣称服务提供方或发布验收。
> 最后验证：2026-12-27 — 草稿 #370：作者点名的素材优先；若不能支持所声明的直接观察，只读建议报阻断，不能偷偷换成示意图。人的判断与签认仍分离。
> 最后验证：2026-12-27（Issue #258，`fix/258-ci-skill-baseline`）——需求不变；Issue #258 让跳过项显式、PASS 与 SKIP 分开计数，保持 `dev_check` 分类诚实，并优先只读的工作树本地 Skill store。跨仓库 Skill 同步仍为 `NOT_RUN`。
> 最后验证：2026-12-27（Issue #256 AC2–AC4 运行时安全，基于 `main` @ `84d788a5`）。需求状态未变；`scripts/easel_engine.py` 在改写 `active` 时同步改写 `role`，`easel_host` 解析活动引擎树，路径别名/逃逸/重叠与锁不一致均被拒绝，media-use 锁绑定 `verb_prefix`，M5 在合成前预检必需运行时。
> 最后验证：2026-12-27（PR #443 主线同步：`main` @ `d631ab4e` 已含 #441 ASR 外发/成本授权与 #442 合成锁/恢复，并保留 #424 图文视觉证据复切）。仅离线验证，真实平台交付仍为 `NOT_RUN`。
> 最后验证：2026-12-26（草稿 PR #376，Refs #294）。只有明确声明的非静音循环 BGM 要求音频覆盖画面时序；首尾缺口超限时先阻断，不烧字、不替换终版。
> 最后验证：2026-12-26（fix/306-qc-artifact-binding-governed，基于受保护的 main @ 2f5d5987；Issue #306）。技术 QC 回执绑定实测视频 SHA-256：字节未变才保持有效，同路径替换或旧版仅路径回执视为过期，可变输入或 QC 进程失败不能把旧 PASS 升级，重新对当前字节执行 QC 可恢复有效性。人工审核与发布门禁保持关闭；assembler 原子化留在独立任务（#319）。
> 最后验证：2026-12-26（#311 离线候选）。指定镜头不能用命中缓存或旧文件冒充重渲成功。
> 最后验证：2026-12-26（`feat/graphic-account-isolation-image-strategy`，基于 `main` @ `bf1a62f2`）。需求状态未变；图文交付现在会核对登录账号身份，并将预览/尝试回执写入独立文件名。`DRAFT_ONLY` 与人工发布边界不变。
> 最后验证：2026-12-26（#320 离线 ASR 边界，基于 `main` @ `2f5d5987`）。检测证据缺失不能转成生产通过；账号绑定自动产线在缺少证据时停止。没有真实外发、扣费或批准。
> 最后验证：2026-12-24（图文闭环整改分支，基于 `main` @ `63b46a20`）。新图文 brief 与日计划强制启用 `creator-grill` 与上游审查（支持与稿件同批 co-sign）；历史已签字项目保留原门禁集合。`DRAFT_ONLY` 与人工发布边界不变。
> 最后验证：2026-12-22，PR #404 (`28e1ef58`). 图文交接仅走各平台专属入口。X 必须人工发布，列入 `allowed_accounts` 的账号仍需授权。
>
> 最后验证：2026-12-21（PR #387，`wechat_article` 切片）。需求未变；合入公众号统一草稿/主题流水线与双账号凭据槽位，保持 `DRAFT_ONLY`。
> 最后验证：2026-12-20 — 作者点名的素材优先；若不能支持所声明的直接观察，只读建议应报阻断，不能偷偷换成示意图。人的判断及签认单独验收。
> 最后验证：2026-12-19——旧片保全及当前视频的指纹质检只覆盖本地交付完整性，不替代权利、账号原生或本人审核。
> 最后验证：2026-12-17（X 本地候选）。互动与学习可独立，经验在私有台账按证据召回并离线回看同龄效果；人工发布、独立运行和真实效果不等于本地代码通过。
> 最后验证：2026-12-13——P0-07 的恢复要求已满足：孤儿或未知结果的付费请求有受支持、需证据的出口，绝不会静默二次 create；产品范围未变。
> 最后验证：2026-12-12（整合分支）——M1 X 日常运营切片实现了仅人工的 X 轨道运营（状态、审阅、打包、URL 登记、离线指标），不新增发布或自动指标采集；P0 其余守卫（路由迁移与具名真人/输入哈希审批绑定、按文件核验媒体类型、逐 beat 证据、bookend/motion、STRICT 生产）在不改变产品范围的前提下收口 V1–V10 需求。
> 最后验证：2026-12-11（P0 安全分支）——需求未变；P0-02/P0-07 在不改变产品范围的前提下收口 V7 审批门与 V11 重复计费风险。
> 最后验证：2026-12-09 —— 已复核本次改动的行为差异；本文其余事实未变。
> 最后验证：2026-12-08，复核 X V2.0-R1 变更（实验节奏、默认 text、短帖审核范围、状态兼容）；本文档其他事实未变。
> 最后验证：2026-11-26，#219 共享文案与离线图文入口核对；#219 已合并到 `main`（12f9065d）。
> 最后验证：2026-11-21，核对 #204/#205 的 ASR 与字幕拆分：只更改实现分层，不新增正式成片、平台发布或人工审批能力。
> 最后验证：2026-11-14；X / 跨平台本地数据回流只生成待审主题，不授予自动平台动作。
> X 原创功能按题材与格式审核：文字帖无需媒体，图文必须通过尺寸/格式/ALT检查；泛兴趣评分重原创与诚实语境，技术与新闻保留严格证据。所有帖子依旧由真人审核、发布并登记真实X URL。
> 本地 X 指标学习闭环与人工 Topic 交接不代表已验证真实账号表现；旧分支进度请以带日期的历史记录为准。
> 标为“已实现”只表示本仓库有代码，不等于有作品被发布。


[English](PRD.md) | [简体中文](PRD.zh-CN.md)

## 1. 背景

X-SuperPlay 运营自媒体账号（抖音/小红书/B站），从真实业务工作生产证据优先的技术视频内容。此前 5 个独立平台仓库未能产出稳定结果。ContentOps 将生产整合到一个运行时。

## 2. 问题

- 无稳定视频生产流水线 → 零发布视频
- 语音质量（edge-tts）机械感 → 内容被拒
- 无跨仓库源摄取 → 每个仓库需要自定义工作
- 无 MiniMax 套餐集成 → 已购套餐未用
- 文档与代码矛盾 → 基于过时事实决策

## 3. 用户

Founder（Xander-Xai）— 需要从真实工作产出高质量视频，最少人工投入，可追溯证据，诚实质量门控。

## 4. 待完成任务（Jobs-to-be-Done）

- 将任何业务仓库的工作转化为可发布视频
- 将同一份工作转化为可发布的图文内容，而不必重做证据工作
- 在能力验证后使用 MiniMax 套餐进行语音/图片/视频生成
- 维持证据优先完整性（不编造声明）
- 为审计产出完整凭证
- 在任何发布前通过人工批准门控

## 5. 产品目标

一套内容生产系统，任何 Xander-Xai 业务仓库都可调用，把真实工作转化为可追溯、适配平台的内容——通过**两条共享证据与审核机制、随后各自进入独立生产流程的产线**：

| 产线 | 产出 | 目标平台 |
|---|---|---|
| **视频线** | MP4、封面、标题、简介、标签 | 抖音、视频号、B站、小红书（视频）；快手/YouTube 另列候选范围 |
| **图文线** | Markdown / HTML、原生短帖/Thread/长文、按需图片、预览 | X、公众号、知乎、CSDN、掘金、今日头条、微博 |

两条产线共享：账号定位、选题、`SourceArtifact` 证据、`ClaimLedger` 声明、权利校验，以及同一套审核原则。**分化早于渲染步骤**——视频脚本与图文大纲本身就是不同的产物；视频需要配音、分镜和合成，图文不需要。审核原则共享，但**每条产线的产物分别批准**。

内容形态与交付目标是两个独立维度，平台保留原生规则。本轮小红书仅视频，不存在小红书图文工作流；X 图文属于图文线，不新建第三条产线。**不要按平台拆分仓库。**

**所有平台交付均为人工。** 系统止步于可审核的交付包与回执；由人发布，由人回填 URL。见 §6。

## 6. 非目标（当前阶段）

以下各条同样适用于 §5 的双产线范围。新增图文线不重新开启其中任何一条。

- 自动发布到任何平台
- 评论抓取 / ROI Agent
- 数字人 / AI 短剧
- 指标抓取 / 胜者学习
- n8n / OpenClaw 全编排
- 数据库 / 复杂 FastAPI

```config/registry/platforms.json``` 里的一行**不是**集成，Content Bundle 也**不是**发布。
新增其中任何一项都不重新开启上述任何非目标（ADR-015）。

### 6.1 人工交付收据（尚未实现）

由人发布、由人记录。下面的形状是先占位，代码尚未产出；任何字段都不得推断或
默认为 0：

```json
{
  "schema": "contentops.manual-delivery/v1",
  "bundle_id": "CB-YYYYMMDD-NNN",
  "platform_id": "douyin",
  "url": null,
  "published_at": null,
  "recorded_by": null,
  "checkpoints": {"T+2H": "unknown", "T+24H": "unknown",
                  "T+72H": "unknown", "T+7D": "unknown"}
}
```

缺失的度量写作 `"unknown"`，绝不写 `0`。只有 URL 而没有记录人，不构成交付记录。
这是占位，不是发布能力。

## 7. 当前基线

2027-01-01 在统一视频主链分支 `feat/unified-video-master-chain` 上验证
（基线 `main` @ `84e08bcb`；ADR-031，Spec #582）：

- HyperFrames 0.10.84 是唯一整片渲染器。统一 v2 producer
  `src/contentops/workflow/video_production.py` 是唯一整片路线，由
  `make_content.py check` → `make_content.py run --mode STRICT` 与
  `scripts/render_video_v2.py` 调用，随后 `video_deliver.py pack`。写出
  `receipts/produce-video.json`（`contentops.produce-video/v2`）、
  `qc-report-<slug>.json`、`visual-gate.json`、待签 `human-review.json` 与参考
  sidecar `assets/captions/default.srt`（字幕仍是原生 HyperFrames captions 轨）。
  旁白为逐行订阅 TTS（`MiniMaxMPlanProvider`，DNA 音色 `founder_primary_v1` /
  `speech-2.8-hd`）或显式 `--narration external-audio --narration-audio <path>`；
  ASR 为人签 `asr_policy` 授权的词级 `asr-1.0` 并记入 `receipts/asr-usage.json`。
  H3 数字人书挡退役（`AVATAR_BOOKENDS_RETIRED`）。
- 旧 M5/Easel/V1/证据包/M4.5/demo 整片链路已在 #587 删除（ADR-031）。Easel v0.3.0
  （commit `bb3c8ff`，树摘要与 blob 数量记录在 `runtime/easel-pins.json`）仅保留为
  回环原生工作台参考（ADR-028）；v0.2.1 为回滚树。上游保持未修改。
- Owner 已把完整 Easel 系统定为工作台参考（ADR-016）。宿主只能通过回环、只读门禁启动；
  宿主可用性取决于解释器已装的包（已验证的 workbench venv 中 FastAPI/uvicorn 已装），
  不是机器级固定事实。生产未启动宿主进程，未使用账号或凭据。
- 图文线：`contentops.copy-to-graphic/v1` 与 `scripts/graphic_package.py`
  产出停在 `AWAITING_MANUAL_REVIEW` 的人工包；它不是 HTML 渲染器或平台发布器。
- 媒体层已实现：MiniMax 语音/图片/H3 Provider（H3 书挡已从整片链退役）、媒体收敛、
  media-use 适配器、计费/配额门禁、权利门禁。
- `tests/test_*.py` 下的每个套件都接入了 CI。用
  `python scripts/run_ci_tests.py --verify-coverage` 读取数量（2027-01-01 为 197）。
- 账号感知内容路由：S1–S4 已在 `main`（PR #93、#95、#114、#118）；受门禁约束的文稿
  brief 路径保留。小红书仍为 VIDEO-only；公众号适配器已在 `main` 但受权利阻断（Issue #51、#56）。
- 语音：MiniMax 订阅克隆音色是生产旁白路径；edge-tts（V1）与 Windows SAPI（M5）已随被删
  路线退役。30 秒以上双账号在线 TTS/ASR 实跑仍为 `NOT_RUN`。
- 本仓没有任何交付回执登记真实平台 URL。Issue #6 的三条真实来源样片已通过 Founder
  审核并关闭（DEFERRED-WORK D-1）；其他运行的项目级 `human-review.json` 仍待完成，
  因此 `production_ready` 保持 `false`。

## 8. 功能需求

| ID | 需求 | 本分支状态 |
|---|---|---|
| FR-1 | 从任何 Xander-Xai 业务仓库摄取 SourceArtifact | **部分** — M5 摄取仓库文档/锁；一个 GitHub 仓库适配器已在 `main`，路由层已合并，其他仓库尚未覆盖 |
| FR-2 | 从证据生成主脚本（LLM 起草，证据校验） | M5 fixture 路径**已实现**；创作仍属编辑工作 |
| FR-3 | 产出带逐镜来源的结构化分镜 | **已实现** |
| FR-4 | 通过 MiniMax 套餐生成语音（逐行 `MiniMaxMPlanProvider`，DNA 音色；回退：显式外部音频） | 离线**已实现**；30s+ 在线 TTS `NOT_RUN` |
| FR-5 | 通过 MiniMax 套餐生成图片 | **已实现**，`PENDING_FOUNDER_REVIEW` |
| FR-6 | 通过 MiniMax 套餐生成视频片段（配额受限） | **已实现**（H3 Provider 已验证；数字人书挡已通过 `AVATAR_BOOKENDS_RETIRED` 从整片链退役），`PENDING_FOUNDER_REVIEW` |
| FR-7 | 在统一 HyperFrames v2 主链上合成最终视频 | 通过 `src/contentops/workflow/video_production.py` **已实现**（Easel 仅工作台，ADR-031） |
| FR-8 | 运行自动 QC（技术 + 内容 + 事实） | 技术/证据**已实现**；内容/事实仍由人工判断 |
| FR-9 | 人工审核门控（100 分评分卡） | **门控已实现；尚未被满足** |
| FR-10 | 每次运行产出完整凭证 | **已实现** |
| FR-11 | 通过固定版本校验器渲染图文卡片与公众号文章 HTML | **已实现（离线）** —— `render_cards.py`、`render_article.py`；回执恒为 `production_ready: false` |
| FR-12 | 打包各平台交付集，但不发布 | **已实现** —— `video_deliver.py`、`platform_delivery.py`、`*_deliver.py`；0 条交付回执、0 个已记录 URL |
| FR-13 | 所有生产者之前的唯一受门禁生产入口 | **已实现** —— `make_content.py` + `production_gates.py`（8 个 VIDEO / 6 个 GRAPHIC_TEXT 门禁） |

## 9. 非功能需求

| ID | 需求 |
|---|---|
| NFR-1 | Windows 一等公民（路径、PowerShell、UTF-8、FFmpeg） |
| NFR-2 | Git 中无密钥 |
| NFR-3 | 无 PAYG 回退（仅订阅） |
| NFR-4 | 幂等生成（内容哈希指纹） |
| NFR-5 | 配额感知调度（无无限重试） |
| NFR-6 | 诚实凭证（回退永不报告 production_ready） |

## 10. SourceArtifact 合约

见 [SOURCE-ARTIFACT-CONTRACT.md](SOURCE-ARTIFACT-CONTRACT.md)。

## 11. ContentRun 合约

状态机：SOURCE_CAPTURED → SOURCE_NORMALIZED → EVIDENCE_EXTRACTED → CLAIMS_BOUND →
CONTENT_BRIEF_CREATED → MASTER_SCRIPT_CREATED → STORYBOARD_CREATED →
ASSET_PLAN_CREATED → MEDIA_ASSETS_READY → VOICE_READY → VIDEO_COMPOSED →
TECHNICAL_QC → CONTENT_QC → FACT_QC → HUMAN_REVIEW → PRODUCTION_READY。

## 12. MediaProvider 合约

见 [MEDIA-PROVIDER-CONTRACT.md](MEDIA-PROVIDER-CONTRACT.md)。

## 13. MiniMax 订阅要求

- `billing_mode: subscription`
- `allow_payg: false`
- 实现前必须完成能力验证（Issue #4）
- 凭证必须记录 quota_before/after
- `MANUAL_ONLY` 对不支持的能力是有效状态

## 14. Easel 集成

- 自 2026-11-15 起固定 **v0.3.0**（commit ```bb3c8ff```，1071 baseline blob + 14 个 overlay
  文件校验通过）；v0.2.1 保留为回滚树。pin 的唯一来源是 ```runtime/easel-pins.json```；
  ```runtime/easel.lock.json``` 是它 ```active``` 引擎的派生投影，代码不再各自携带 commit。
  ```scripts/easel_engine.py``` 负责移动 ```active```，每次移动都写进
  ```runtime/easel-engine-switch.json```
- 扩展优先级：ADAPTER > EXTENSION > CUSTOM SKILL > PATCH > FORK
- 不修改上游源码
- 升级需要 Founder 批准 + 回归套件
- **当前实际执行面：六个文件** —— ```auto-short-video/scripts/assemble.py```、
  卡片与文章四件套（```render_card.py```、```card_audit.py```、```validate_gzh_html.py```、
  ```wrap_preview.py```）与 ```tts.py```（仅 V1）。上游的 Agent、Gateway、工作台宿主与
  浏览器发布在**本仓库未接入**。采用其中任何一项都是独立决策，且需要取代 ADR-002
  （ADR-015 D1）；分阶段计划见 [PRD-EASEL-V030-FOUNDATION.md](PRD-EASEL-V030-FOUNDATION.md)

## 15. 质量标准

见 [QUALITY-STANDARD.md](QUALITY-STANDARD.md)。

## 16. 人工门控

- 自动 QC PASS ≠ 生产就绪
- Founder 审核使用 100 分评分卡
- 硬失败阻止 production_ready
- 见 [ADR-005](adr/ADR-005-human-approval.md)

## 17. 安全

- Git 中无 API key、cookie、token
- `.env.example` 只有变量名
- 凭证必须脱敏
- `docs/ai-provider-selection.md` 保持 gitignored（商业策略）

## 18. 配额 / 资源模型

- 视频：每次运行最多 N 条，每日最多 M 条，每镜最多 R 次重试
- 图片：真实素材基线 50-70%，AI 生成 0-20%
- 语音：订阅配额记入凭证

## 19. 错误 / 回退模型

- 供应商失败 → LocalFallbackProvider
- 回退在凭证中记录 `quality_impact`
- 回退永不报告 `production_ready: true`
- 配额耗尽 → 转向真实资产，绝不 PAYG

## 20. 验收标准

见 [DEVELOPMENT-PLAN.md](DEVELOPMENT-PLAN.md) 的里程碑退出标准。

## 21. 发布

M0 → M1 → M2.0 → M2-M4 → M5 → M6

## 22. 终止 / 回滚条件

- MiniMax 套餐不支持程序化 API → MANUAL_ONLY
- 连续 3 次 E2E 失败 → HOLD，根因分析
- Founder 审核拒绝所有输出 → STOP，重新评估

运营策划 V1（#216）：本地需求与同行案例、建议选题评分、成本分级、原生变体、日历与系列规划；不改变研究、版权或发布门禁。详见 [EDITORIAL-OPS.md](EDITORIAL-OPS.md).

#211/#208 候选分支：从现有已审核 VIDEO 文案逐字派生 GRAPHIC_TEXT，共享文案 ID、研究/文案摘要、Bundle、claim/evidence 绑定；独立素材与审核。新增六个非 X 平台离线打包入口，不创建平台草稿、升级状态或发布。X 与小红书图文排除；当前仅同仓 projects/、同 Bundle、同账号 treatment、同主题的逐字派生，已通过 PR #219 合并到 `main`（12f9065d）；#211/#208 仍开放，等待真实双格式验收。
