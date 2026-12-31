---
status: experiment
canonical: false
issue: "#251"
date: 2026-12-31
---

# 视频线路纠偏与三驱动自媒体工作台 Master 方案（草案 · 待 Founder 拍板）

> 状态：`DRAFT_FOR_FOUNDER_DECISION` · 日期：2026-12-31 · 工作树分支：`research/video-line-workbench`
> 依据：R1–R5 一手调研 + 仓库静态审计 + 主控补抓的 Issue 正文（`.scratch/pipeline-research/github-issues-missing-refetch.txt`）。
> 边界：本文件是 research 层综合稿，**不是已批准 ADR、不是代码变更、不是发布授权**。所有“拟新增/拟修订 ADR”都待 Founder 确认；未实跑的验收一律 `NOT_RUN`；没有核实过的版本、行号或 star 不写。
> 唯一需要 Founder 拍板的内容是 §9 的 8 道题；§10 的票清单只供确认，**不直接发布到 GitHub**。
>
> **主控实测补充与修正（2026-12-31，优先于正文细节）**：
> 1. 本机实测 `src/contentops/media/asr_local.py`（whisper.cpp 1.9.6）的清单路径为 **`.runtime/local-asr/runtime.json`**（带点，正文若漏点以此为准）；该代码由 PR #423 切片 `423-B1` 经 PR #511 合入，`tests/test_asr_local.py` 为 39 个离线测试（mock runner），**本机各 worktree 当前均未安装 `.runtime/local-asr/` 二进制与 `ggml-small.bin` 模型，真实本地 whisper.cpp 运行状态为 `NOT_RUN`**。
> 2. 因此 T1 的**默认且立即可用策略修正为 `human-listening`（具名人工听审，不依赖下载任何二进制/模型）**，确保不下载新运行时也能当场解锁正式入口；`local-offline` 作为显式可选项，前提是 Founder 另行授权下载安装并实测本地 whisper.cpp 运行时。**禁止策略间静默回退**（`local-offline` 缺运行时必须明确报 `LOCAL_ASR_RUNTIME_MISSING`，不得自动降级成人听）。
> 3. ADR-024 已被在途分支/PR #571（`feat/570-deliverable-storage`，`ADR-024-deliverable-storage-destinations.md`）占用，加上 PRD §17.1 曾拟议 023/024/025，故新 ADR 从 **ADR-026** 起编号（§7.2 的 ADR-026～029 与 §3.6 提到的 ADR-028 一致；§3.6 正文若写 ADR-028 指的是工作台 ADR，编号正确）。

---

## 1. TL;DR：我们错在哪、改成什么样

### 1.1 一张图：修正后的线路

```text
V0 账号/路由锁定
  ↓
V1 预研 + 创作者 Grilling（precopy-research / creator_grill / 证据与权利预检）
  ↓
V2 素材可行性 + 权利预检（material_plan；先判断“能不能拿到”，再决定文案能不能写）
  ↓
V3 文案与 claim 锁（copy_review v2：只锁 spoken/caption 文本 + claims + intent）
  ↓
V4 分镜 scene_plan（设计表：镜头类型/来源/意图时长/景别递进/转场意图）  ← 人审 A（分镜表）
  ↓
V5 配音（逐句 TTS）+ 本地离线检测/具名听审（LOCAL_OFFLINE_PASS | HUMAN_LISTENING_SIGNED）
  ↓
V6 词级时间戳对齐 / retime（把意图时长重算成真实 in/out）  ── 回环到 V4（改句/删句）
  ↓
V7 素材采集与登记（按 required_assets.source：record/source/provided/generate；账本+权利） ← 人审 B（素材对位）
  ↓
V8 edit_decisions → Timeline IR v1 + preflight render_plan（一次锁定 L2 合成器与每镜 L1 backend）
  ↓
V9 Animatic（静帧/低清预览）  ← 人审 C（逐镜批准/驳回；驳回只重做该镜）
  ↓
V10 L1 逐镜渲染 + adapter 侧 plate 预合成（转场/叠层/PiP/J-L cut 在这里变成 Easel 可吃的镜头片段）
  ↓
V11 L2 整集合成（冻结 Easel assemble.py 唯一 L2：拼接 + BGM ducking + 字幕烧录 + 混音）→ final 候选
  ↓
V12 机器 QC（解码/同步/重复/转场可感知/节奏/静音/权利摘要/AI 声明分类）
  ↓ 回环：只重渲失败镜头（V10）→ 改决策（V8）→ 改分镜（V4）
V13 成片人审（E/Q 双轴记分卡 + 签字 human-review.json）  ← 唯一能写 production_ready 的地方
  ↓
V14 交付包 + 多平台派生 + AI 声明清单（中国《标识办法》/YouTube/TikTok 披露判定）
```

### 1.2 五句话

1. **正式入口死锁是“门禁自相矛盾”**：`account` 门禁强制写 `account_slug`（`production_gates.py:1076-1086`、`answer` 也会写入 `:201-208`），而 `runtime_readiness` 只要看到 `account_slug` 就无条件追加 `ONLINE_ASR_BLOCKED`（`production_gates.py:643-649`），测试把它锁死（`tests/test_production_gates.py:211-220`）→ `make_content run --mode STRICT` 对任何标准账号项目 **100% exit 4**。解法不是放松 #320 的在线外发规则，而是把 **本地离线检测（复用仓内 `asr_local.py` whisper.cpp 1.9.6）+ 具名人工听审签名** 变成合法的 `asr_verification` 通道，并把“是否允许在线外发”留给授权凭证。
2. **翻页感不是“引擎差”，是镜头模型错**：当前默认 `一句旁白 = 一个 placement = 一张静帧`（`m5_storyboard_stage.py:180-203`），每个 shot 硬编码 `motion: static`（`storyboard_adapter.py:251-257`），storyboard 顶层硬编码 `image_motion: static`、`pad_mode: trim`、`engine: easel`（`m5_storyboard_stage.py:328-344`），没有 transition 字段 → 句间只能硬切。正确线路是 **分镜先于配音、配音后 retime、edit_decisions 先于渲染、animatic 先于人眼终审、逐镜可重渲**。
3. **引擎不是同层互换物**：Easel `assemble.py` 是 **L2 整集时间轴合成器（唯一）**；Remotion / Huashu / Manim / Motion Canvas / HyperFrames 都是 **L1 镜头子片渲染器**，只产出 2–8 秒静音片段；`motion_backend.py` 已把“preflight 一次决议 + digest 绑定”做对，但只锁了 M5 内部，宿主 skill 直接 `npx hyperframes render` / `npx remotion render` 完全绕过它。止乱靠 **三层防线**：Timeline/Render-Plan 锁定、适配器入口收紧、仓库内 AGENTS 禁令 + 策略检查 + 孤儿产物检测。
4. **工作台现在只有壳**：`offline_task.py` 只写 `drafts/*.md` 离线草稿，`host.py` 停留在只读 guard，`driver.py` 的固定 argv 又指向死路；要像 Easel 那样成为自媒体工作台，应走 **Option B：自建独立的 ContentOps Web 工作台 + 统一 Job/Stage/Artifact/Approval 服务层 + MCP/CLI 工具层 + 可插拔 Agent Harness**，三种驱动共用同一个服务层，不修改上游 Easel 源码，继续排除 AGPL 的 `gzh-design`。
5. **“每 3–8 秒变化”“真实素材 ≥70%”不是平台官方规则**（R2 官方核验：YouTube/TikTok 均无此比例或秒表；YouTube 用原创加工/不可互换性判断）。本仓 `QUALITY-STANDARD.md:137` 把 70% 写成硬规则、DNA 又要求 1024 `≥70%`——这是**规则冲突与变更回流**：是否改为“账号 DNA 声明的 evidence_mode + 题材 asset_policy 配置，3–8 秒改为景别递进 + 最大静止时长检查”必须 Founder 拍板，**不能由 Agent 自行降质**。

---

## 2. 根因诊断汇总（有代码/官方证据编号）

### 2.1 根因 A：正式入口死锁（闭环式自相矛盾）

| 编号 | 证据 | 事实 |
|---|---|---|
| A-1 | `scripts/production_gates.py:1076-1086` | `account` 门禁要求 `account_slug == intent.account_slug == project.yaml account_slug` |
| A-2 | `scripts/production_gates.py:201-208` | `make_content answer` 必然把 `account_slug` 写进 `project.yaml` |
| A-3 | `scripts/production_gates.py:643-649` | `runtime_readiness`：只要 `intent.get("account_slug")` 非空就追加 `ONLINE_ASR_BLOCKED`，无 force、无 env 开关、无子集 |
| A-4 | `tests/test_production_gates.py:211-220` | 把“完整项目仍然只挂 `runtime_readiness`（`ONLINE_ASR_BLOCKED`）”固化为契约 |
| A-5 | `scripts/make_content.py:305-306, 364-368` | `run` 先 `gates.require()`，任何 gate 失败 → `PRODUCTION_GATES_BLOCKED`，exit 4 |
| A-6 | `scripts/produce_video.py:1101-1113-1136` | `main()` 非 `--diagnostic` 强制 STRICT + intent + `runtime_readiness`；对账号项目恒 `PRODUCTION_RUNTIME_NOT_READY`，exit 4 |
| A-7 | `src/contentops/easel/driver.py:141-155` | driver 的 `produce-video` 写死 `produce_video.py --mode STRICT`，即指向 A-6 死路 |
| A-8 | `src/contentops/workflow/m5_pipeline.py:459-620` + `scripts/m5_production.py` | `m5_production.build()` 不过 `production_gates`，是唯一“能跑”的旁路；Agent 被结构性地逼进 `--diagnostic` / `m5_production.py` |
| A-9 | `.scratch/pipeline-research/github-issues-missing-refetch.txt`：#173、#290、#292、#293、#295、#552 实为**已补抓到正文**（R4 里标“数据缺失”的条目现已可读）：#290 是 M3 质量缺口总索引（含语义分镜与中英单行字幕）、#292 是按题材选择动效机制、#293 是创作 Skill 真实消费、#295 是跨题材复跑（含 P0 写稿前 Grill Me）、#552 是 Motion.md 蓝图制作与返工成本、#173 是 Easel v0.3.0 workbench 安全交接。**R4 的“数据缺失”判断不再成立**，但它们的正文里也确实没有为 A-1..A-8 开过单独修复票（#320 只做了在线授权边界）。 |

**裁决**：解决 A 不靠“允许绕过 ASR”，而靠新增**合法的本地/人审验证通道** + 修订门禁时机（详见 §3、§9-Q1/Q2）。

### 2.2 根因 B：音频先行 + 一句一静帧 = 翻页感

| 编号 | 证据 | 事实 |
|---|---|---|
| B-1 | `src/contentops/workflow/m5_bridge.py:395-452` | 默认 `beats` 一句一个 beat → 一句一个 visual shot；visual_shots 只是可选扩展 |
| B-2 | `src/contentops/workflow/m5_storyboard_stage.py:180-203` | 无 `visual_shots` 时每行旁白一个 placement，`duration_weight=1.0` |
| B-3 | `src/contentops/workflow/m5_storyboard_stage.py:116-177` | 视觉切点 = 旁白句子边界（按实测句内区间均分） |
| B-4 | `src/contentops/media/storyboard_adapter.py:251-257` | 每个 shot 硬编码 `"motion": "static"`；image 或 video 都只此一种 |
| B-5 | `src/contentops/workflow/m5_storyboard_stage.py:328-344` | storyboard 顶层硬编码 `image_motion="static"`、`pad_mode="trim"`、`engine="easel"`；**无 transition 字段** |
| B-6 | `src/contentops/workflow/m5_pipeline.py:71-84` + `scripts/m5_production.py:61` | 默认旁白回落 SAPI；逐句合成按 0.28s 静音拼接 → 句间节奏机械 |
| B-7 | R1 §3.2 / R5 §B.1 | 上游 Easel `assemble.py` 的 shot 只有 `image`/`video` + `duration` + `caption` + `motion ∈ {static, ken-burns}`；`zoompan` 写死 `min(zoom+0.0008, 1.08)`；没有转场、叠层、关键帧、多轨 |
| B-8 | R1 §3.2 | 上游 `video-production` 已把翻页感做成检查门：`check_dup`（重复 slot FAIL、相邻同转场 FAIL）、`check_transitions`（切点 ±4 帧像素变化 ≥6%）、`check_timeline`（min-dur 0.8s / max-gap 0.6s）、`check_layout`（默认 104px 边距、未声明重叠 FAIL）；它本身用 Remotion 写码，**不能整套照搬**，但检查算法思路可以自研复刻（不改上游、不复制上游源码） |
| B-9 | `src/contentops/workflow/m5_compose_stage.py:41-64` + `scripts/assemble_easel.py:744-748` | Easel 每次按整张 storyboard 全量合成，不认“只改第 N 镜”；`rerender_shots` 只缓存 L1 clip，最终仍全片重拼 |
| B-10 | R2 §3.1/§3.2/§4.1 | “每 3–8 秒视觉变化”无官方来源，社区数字分歧（2–3s / 3–5s / 5–8s）；“真实素材 ≥70%”无官方或可靠社区来源；YouTube 官方是 original commentary / inauthentic/reused 判定；TikTok 是 unoriginal/reused 不进 FYF；中国《标识办法》2025-09-01 施行，要求显式+隐式标识与用户主动声明 |

### 2.3 根因 C：引擎层级错配与 skill 诱惑源

| 编号 | 证据 | 事实 |
|---|---|---|
| C-1 | `src/contentops/workflow/motion_backend.py:115-257` | 已有正确的“preflight 一次决议 + inputs_sha256 + 过期即 BLOCK”机制，但**只管 L1 动效子片**；没有 `engine_registry / engine_router / compositor.py`（全仓 0 命中；`ADR-023 D1:55` 明确禁止在 #464 裁决前新增） |
| C-2 | `src/contentops/workflow/m5_motion_stage.py:644-669` | 三选一分派：CLIP_BACKENDS → `animation_render.py`；`huashu-motion` → `huashu_motion_backend.py`；其它 → `huashu_motion_adapter.py` |
| C-3 | `scripts/animation_render.py:44-45, 990` / `hyperframes_import.py:1-7,34` | Remotion 是真接线（子片级）；HyperFrames **只有导入器**（只接收外部已渲染本地导出，不执行 HTML 渲染） |
| C-4 | R5 §A.4 | 宿主技能直接教 Agent：`npx hyperframes render --quality looks -o out.mp4`、`npx remotion render ...`、`python render.py --spec 镜NN.json --out 镜NN.mp4 && ffmpeg -f concat`，完全没有 ContentOps 的 rights/claim/QC/回执概念；`remotion-license` 甚至教 MCP 直接购买 license |
| C-5 | R5 §A.5 | HyperFrames 仓内三条版本线并存：`0.8.33`（`motion_handoff.py:35-39`）、`0.8.222`（`hyperframes_import.py:34` / `runtime/media-use-runtime-baseline.json`）、`0.10.46`（`runtime/skill-registry.json:10-22` / `docs/MOTION-AUTHORING-HYPERFRAMES.md`），npm latest 当日 `0.10.84` |
| C-6 | R5 §B.1 / §C.4 | Easel 是 Apache-2.0 上游但 pin 内 `gzh-design` 是 AGPL（必须继续排除；`AGENTS.md` 规则 5/6）；`@remotion/player` 不是 MIT（`package.json` 的 `license: "SEE LICENSE IN LICENSE.md"`，仓库无独立 MIT 声明） |
| C-7 | `config/accounts/x-superplay-1024.json:130-131,403-407` | 账号 DNA 默认 `huashu-art-motion`，但同文件又写 “re-express in HyperFrames, never run its Remotion assets”，与当前 HyperFrames“只导入”政策语义冲突，是 Agent 只能猜的另一来源 |
| C-8 | R5 §A.1 | `render_film.py` 自述不是帧精确成片（`:1-24, :92-95`），却出现在可运行入口清单里，最容易被误用成“出片” |

### 2.4 根因 D：工作台只有壳，没有任务模型

| 编号 | 证据 | 事实 |
|---|---|---|
| D-1 | `src/contentops/easel/offline_task.py:1-7, 536-748` | 只写 `drafts/easel-offline-*.md` 与回执；不调用 Agent/模型/网络/shell；不进入 M5 主链，**不是生产驱动** |
| D-2 | `src/contentops/easel/host.py:42, 282-350` | `HOST_BLOCKED` 由 pin/app/cli + 4 个依赖（fastapi/uvicorn/pydantic/sse_starlette）+ 前端构建 + 字节校验决定；mutations 恒 `OFFLINE_DRAFTS_ONLY` |
| D-3 | `scripts/easel_host.py:95-114` | `--offline-tasks-only` 可脱离上游依赖只起离线面板，但用途仍是离线草稿；`ADR-022 D3` 保留上游只读 guard 与 1 写 3 读 |
| D-4 | R3 摘要 | 上游 Easel `web/app.py` 60+ 路由、`.env` 通过 `env={**read_settings(ENV_FILE), **os.environ}` 传给 harness（`app.py:2979`），没有 Approval/Stage 模型；直接复用上游 React 壳（Option A）或放开 guard（Option C）等于把安全面自己重做一遍，且和规则 5/6 冲突 |
| D-5 | R4 §6.1 | `PRD-EASEL-V030-FOUNDATION.md` 的 M0–M2“已完成”只证明当天环境/离线 scaffold，不证明“工作台能驱动生产”；`§17.1` 还和真实 `ADR-023-compositor-policy.md` 编号碰撞 |

### 2.5 根因 E：把启发式当硬规则

| 编号 | 证据 | 事实 |
|---|---|---|
| E-1 | `docs/QUALITY-STANDARD.md:137` | “Real visible seconds ≥ 70% of the rendered file（`real_source_duration_ratio`，自动化在 `qc_video.py`）”；“AI-generated visuals must not be the majority”也被写成 Evidence-First Policy |
| E-2 | R2 §3.1/§4.1 | YouTube 官方无 70%、无 3–8 秒规则；Shorts 官方无画质要求；TikTok 为 unoriginal/reused 不进 FYF；中国《标识办法》是真实合规要求，但按“生成合成内容”分类而非比例 |
| E-3 | 补抓的 #295 评论 | “1024 真实外部录屏 0% → DNA 要求 >=70%”；`#199` 也把“1024 ≥70% 真实录屏”列为验收项——这是**账号/题材层**的约束，不是“所有账号、所有题材”的平台规则 |
| E-4 | `#556` 评论 + `#561` | 默认 `image_motion=static`、`pad_mode=trim`、SAPI + 0.28s 静音是实测根因；E10 节奏检查 `rhythm_static_hold / rhythm_pause_uniformity / rhythm_total_silence` 已在 `config/media/video-eval-rubric.json` 且接入 `qc_video.py`（`founder_adopted`），`rhythm_active_frame_ratio` 暂 WARN |

**结论**：70%/3–8 秒需要一次“规则来源澄清 + 配置化”的 Founder 决议（§9-Q7），但**不得由 Agent 直接改 `QUALITY-STANDARD.md` 降质**；任何修改必须同步 `.zh-CN.md`、`config/docs/doc-freshness.json` 与英文主文（规则 10）。

---

## 3. 修正后的视频生产阶段图 v2（`contentops.video-pipeline/v2` 提案）

### 3.1 阶段总表

> 记号：`[机器]` 自动检查；`[人审-签名]` 必须由具名人在工作台或具名 CLI 签署；`[人审-建议]` 可批量快速确认。所有阶段输出都写 `projects/<slug>/receipts/` 或 `work/<run_id>/`，本地路径一律逻辑 `project://` / `repo://`。

| 阶段 | 输入制品 | 输出制品 / 回执 | 现有模块 → v2 模块 | 门禁 / 人审 | 失败回退到 |
|---|---|---|---|---|---|
| **V0 路由与账号锁定** | 用户选题/来源、账号选择 | `content-intent.json`、`project.yaml`（account_slug）、`receipts/production-intent.json` | `contentops.routing.router`、`production_gates.answer`（保留） | `account` [机器]；`Explicit account selection rule` 阻止静默猜测 | V0 重新选账号 |
| **V1 预研 + 创作者 Grilling** | ContentIntent、来源材料 | `contentops.precopy-research/v1` 包、`00_preresearch/creator-grill.md`、证据清单、边界声明 | `precopy-research`、`creator_grill`（现有，门禁不变） | `precopy_research` [机器+签名]；`creator_grill` [人审-签名] | V1 重问/重研 |
| **V2 素材可行性 + 权利预检** | 预研结论、source_refs、候选账号素材 | `material_plan`（来自 #554 的 `material_plan_required` / `stage_material_plan` 已实现部分）、`required_assets` 草案、每项 `source ∈ record|source|provided|generate`、`rights_status` | 新建/接线 `src/contentops/media/material_plan.py`（复用 #554 分支已落模块）；`stock_media.py` 仍无 CLI 需补入口 | 可行性 [机器]；权利不明 = 阻塞（不得进入采集）[机器]；建议人审（素材对位前置） | V2 换来源或回 V1 改写选题 |
| **V3 文案与 claim 锁** | 预研、Grill、证据、素材约束 | `script/script.json`（spoken/caption/claim）、`script/claims.json`、`receipts/script-review.json`（`contentops.copy-lock/v2`） | `copy_review.py`、`ClaimLedger`（现有）；**修订指纹语义**（见 §3.3） | `copy_review` [人审-签名]；`evidence_links` [机器] | V3 重写文案；改 claim 回 V1/V2 |
| **V4 分镜 scene_plan（设计表）** | 批准的文案+claims、素材可行性、账号 DNA shot vocabulary | `script/scene_plan.json`（`contentops.scene-plan/v1`：scene id / type / narrative_role / shot_size 递进 / intent_duration_s / required_assets / shot_language 意图 / transition_intent / overlay 意图） | 新建 `src/contentops/workflow/scene_plan.py`；改造 `m5_storyboard_stage.py` 消费它；`motion_backend` 预读 shot_type | **人审 A**：设计表确认（借鉴 Easel `video-production` checkpoint-1；“用户点头才写码”） | 驳回 → V4 改分镜，或回 V3 改文案 |
| **V5 配音 + ASR 验证** | scene_plan、script spoken text、账号 DNA voice、读音表 | `assets/voice/narration.wav`（逐句合成+静音拼接）、`receipts/narration.json`、`receipts/asr-backcheck.json`（本地/在线已有）→ **`receipts/asr-verification.json`**（新，见 §3.4） | `m5_narration_stage.py`、`m5_pronunciation.py`、`asr_local.py`（已有 whisper.cpp 1.9.6）、`asr_backcheck.py`、`asr_egress_auth.py`；新增 `asr_verification.py` | `style_audio` [机器]；读音异常 → 具名听审 [人审-签名]；ASR 验证：`LOCAL_OFFLINE_PASS` / `HUMAN_LISTENING_SIGNED` / `ONLINE_DETECTOR_PASS` [机器/签名] | 读音/多音字错 → 只重合成该句（V5）；文本改 → 回 V3 |
| **V6 Retime / 对齐** | narration 实测、sentence/词级时间戳（如本地 whisperX/faster-whisper 可选）、scene_plan intent_duration | `timeline/alignment.json`（真实 in/out）、`narration_timeline` 校验结果 | 现有 `narration_timeline`（`validate_storyboard_inputs`）；新增词级 retime 可选适配器 | 对齐有效 [机器]；坍缩/越界即 `NARRATION_ALIGNMENT_INVALID` | 回 V4 调整分镜或 V5 重配 |
| **V7 素材采集 / 登记 / 对位** | `required_assets`、material_plan、权利凭证、V6 时间窗 | `sources/assets.json`（inventory）、`sources/source-refs.json`、素材对位表 `asset-match`；生成物 `generated=true/evidence_capable=false` | 现有 `m5_asset_stage`、`media_use_adapter`、`rights_gate`；#554 `acquisition` 接线；`hyperframes_import` 等 | 权利/许可 [机器]；**人审 B** 素材对位表 [人审-签名或建议]；1024 `direct_observation` 证据比例 [机器，按 Q7 配置] | 素材不可得 → V2/V4 换镜头，不得静默降级为生成图 |
| **V8 Edit Decisions + Timeline IR + Render Plan** | scene_plan、assets、alignment、DNA、motion backend | `timeline/edit_decisions.json`、`timeline/timeline-ir.json`（`contentops.timeline-ir/v1`）、`receipts/m5-preflight.json` 内 `checks.render_plan`（`contentops.render-plan/v1`） | 新建 `src/contentops/workflow/edit_decisions.py`；扩展 `m5_preflight.py` / `motion_backend.py`；`m5_compose_stage` 读 IR 投影 | `runtime_readiness` [机器]（含 ASR 策略 + motion backend + render plan）；`render_plan` 只能由 preflight 写，Agent 不可改 | 输入变化 → `RENDER_PLAN_STALE`；回 V8 重决议 |
| **V9 Animatic（静帧/低清预览）** | Timeline IR、素材缩略、旁白 | `work/animatic/<run_id>/` 静帧序列或低清 MP4 + `receipts/animatic.json`；逐镜 approval 记录 | 新建 `shot_precompose` 的 `preview` 模式（只读、不写 `final/`）；工作台 HTML5 播放器 | **人审 C**：逐镜批准/驳回 [人审-签名]；驳回只使该镜 `shot_edit_digest` 失效 | 驳回 → V9 改决策（V8）或 V7 换素材；只重做该镜 |
| **V10 L1 逐镜渲染 + adapter plate 预合成** | Timeline IR 中每个镜头项、素材、render_plan | L1 子片（`assets/generated/...` 或引用）、adapter pre-compose plates（`derived/precomposed/<sha>/...`）、`receipts/<backend>-<asset>.json`、`receipts/precompose-<run_id>.json` | 现有 `animation_render.py` / `manim_render.py` / `huashu_motion_adapter.py` / `huashu_render.py`；新建 `src/contentops/media/shot_precompose.py` + `audio_premix` | `check_motion_sample` [机器]；`render_plan` token [机器]；禁止 fallback（`fallback_policy: NONE`） | 某镜失败 → 保留旧 plate/候选，只重该镜 + 相邻转场 plate；不替换其它镜 |
| **V11 L2 整集合成** | Easel 可吃 storyboard 投影、premix 音频、BGM、ASS 字幕 | `final/<slug>.mp4` 候选 → `PROMOTED`；`receipts/compose.json`（attempt identity：`run_id/storyboard_sha256/render_plan_sha256/upstream_video_sha256/output_sha256`） | 现有 `scripts/assemble_easel.py`（冻结 Easel v0.3.0 `assemble.py` 唯一 L2）；`m5_compose_stage` 身份检查保持 | 身份/解码/原子提升 [机器]；字幕烧录单独 pass（现有 Windows 路径 workaround） | 失败/中断 → 旧 final 保留（`m5_transaction` 回滚） |
| **V12 机器 QC 与质量门** | final 候选、Timeline IR、receipts | `qc-report-*.json`、`visual-gate.json`、`receipts/qc/`；E/Q 预览数据 | 现有 `qc_video.py`、`qc_visual.py`；新增自研 `quality/transition.py`（check_transitions/check_dup 思路）、`quality/rhythm.py`（E10 已有）；#561 两轴记分卡 | 解码/时长/同步/静音/AI 声明分类/权利摘要 [机器]；**不产出 production_ready** | 只重跑失败镜头（V10）→ 改决策（V8）→ 改分镜（V4） |
| **V13 成片人审与签字** | final、QC、E/Q 记分卡、证据包 | `receipts/human-review.json`（只有人可写；含 `edit_digest`、`output_sha256`）、`production_ready` 唯一变更点 | 现有 `human_review_package`；新工作台签字 API（`HUMAN_ONLY`） | **人审-签名**（Founder/具名人）；自动 QC 永不移动 `production_ready` | 驳回 → V10/V8/V4；任何变更使旧签字 `STALE` |
| **V14 交付包与平台派生** | final、human-review、事实/证据、AI 内容清单 | 交付包：封面/标题/平台钩子/多规格派生、`ai_disclosure` 清单与声明建议、原创性证据包（脚本/时间轴/原始素材清单/Grill 记录） | 现有平台适配器（GZH/XHS/X 只校验/描述，不发布）；新建 `delivery` 模块（发布前门禁）；`MANUAL_ONLY` | AI 披露判定 [机器+人确认]；平台规范 [机器]；发布永远人工 | 回 V13 或重做平台派生 |

### 3.2 回环边与回退策略

```text
V2 素材可行性不可得 ──→ V1/V3 改写文案（素材约束反写文案）
V5 多音字/读音错 ────→ V5 只重合成该句（不改文本则 copy lock 不失效）
V6 句删/改 ─────────→ V4 重算分镜时长；改文本则回 V3
V9 animatic 驳回 ───→ 该镜只回 V8/V7（不重跑其它镜头）
V10 某镜渲染失败 ───→ 保留旧 plate；只重该镜与相邻 transition plate
V12 QC FAIL ────────→ V10（只重失败镜头）→ V8（改决策）→ V4（改分镜）
V13 人审驳回 ───────→ 按驳回坐标回 V10/V8/V4，并重置 `STALE`
```

### 3.3 `copy_review` 语义修订（关键纠偏）

| 项 | 现状 | v2 提案（`contentops.copy-lock/v2`） |
|---|---|---|
| 锁什么 | 近似“生产前一次性锁死最终逐字稿 + 逐镜 `asset_id`” | **只锁**：`spoken_text`（narration 行）、`caption_zh/caption_en`、`claim` 映射与引用、`ContentIntent`、`precopy-research`/`creator-grill` sha、账号 slug、读音表（如已声明） |
| 不锁什么 | `asset_id` 与分镜一起变会导致重审 | `asset_id`、motion、scene_plan 镜头顺序/时长、transition、overlay、动画参数 |
| 何时失效 | 不清晰 | 改 **任一字幕/旁白文本/claim/证据引用** → `review_fingerprint` 变 → `copy_review` 变 `STALE`（必须重签）；仅改镜头素材/转场 → copy lock 仍 `CURRENT` |
| 与证据链关系 | `ClaimLedger` 单独校验 | 改 claim 必须同时使 `script/claims.json` 对应 quote/source_ref 失效 → `evidence_links` + `copy_review` 双失效；不得继承旧签署 |
| 与 animatic 关系 | 无 | `animatic_approval` 绑定 `edit_digest`/`shot_edit_digest`，逐镜批准；改一个镜头只使该镜 `shot_approval` 失效；改 claim 使全部上游审批失效 |
| 实现落点 | `scripts/copy_review.py`、`production_gates.py` | 新增字段/版本键 `review_fingerprint_v2`；旧项目保留旧指纹（expand-contract，不一次切换） |

### 3.4 ASR 验证通道（解决根因 A，不放松 #320）

**核心原则**：在线 ASR 是“少数场景才用”的可选外部处理，**不是**账号项目的必过门；本地离线与具名人工听审是正式通道，不允许冒充 detector PASS，`production_ready` 始终为 false 直到人审。

新增回执：`projects/<slug>/receipts/asr-verification.json`，schema `contentops.asr-verification/v1`：

```jsonc
{
  "schema": "contentops.asr-verification/v1",
  "status": "VERIFIED | PENDING | FAILED | STALE",
  "method": "LOCAL_OFFLINE_PASS | HUMAN_LISTENING_SIGNED | ONLINE_DETECTOR_PASS",
  "audio": {"path": "project://assets/voice/narration.wav", "sha256": "<64hex>", "duration_s": 61.84},
  "spoken_text": {"script_sha256": "<64hex>", "text_sha256": "<64hex>"},
  "detector": {
    "status": "PASS | FAIL | NOT_RUN",
    "name": "whisper.cpp",
    "version": "1.9.6",
    "model": "ggml-small.bin",
    "model_sha256": "<64hex>",
    "evidence_receipt": "project://receipts/asr-backcheck.json",
    "transcript_sha256": "<64hex>"
  },
  "human_review": {
    "reviewer": "<named person>",
    "signed_at": "2026-12-31T00:00:00Z",
    "decision": "ACCEPT | REJECT",
    "listening_receipt": "project://receipts/asr-listening.json",
    "notes_sha256": "<64hex>"
  },
  "online_grant_ref": null,
  "production_ready": false,
  "publish_authorized": false
}
```

规则（必须由测试固化）：

1. `intent.asr_verification_policy` 建议枚举：`local-offline`（默认）、`human-listening`、`online-authorized`、`online-only`（仅严格在线时必须先有授权）。`make_content answer` 写入默认 `local-offline`，并把策略纳入 `project.yaml`。
2. **preflight（`runtime_readiness`）**：若 `account_slug` 存在且策略为 `local-offline` → 只检查本地检测器运行时清单 `runtime/local-asr/runtime.json` 是否被授权/存在（缺失则 `LOCAL_ASR_RUNTIME_MISSING`）；策略 `human-listening` → 不要求在线；策略 `online-only` 且无有效 `receipts/asr-egress-authorization.json`（字段见 #320：`audio_sha256/processor/purpose/expires_at/cost_scope`）→ `ONLINE_ASR_NOT_AUTHORIZED`；**不再无条件追加 `ONLINE_ASR_BLOCKED`**。
3. **post-narration**：`m5_asr_stage` / 新 `asr_verification` 在配音后：
   - `local-offline`：调用仓内 `asr_local`（whisper.cpp 1.9.6，本地 CPU，无网络、无上传）比对 transcript 与 spoken text；PASS → 写 `asr-verification(LOCAL_OFFLINE_PASS, detector=PASS)`；FAIL → `FAILED`，不得自动改写成 PASS，需人工听审接收或修改后重配。
   - `human-listening`：具名审听人通过 `HUMAN_ONLY` CLI/工作台签字生 `receipts/asr-listening.json`，由服务写 `asr-verification(HUMAN_LISTENING_SIGNED, detector=NOT_RUN|FAIL)`；**`detector.status` 必须保持真实摘要，不能因为人审通过而清零/改 PASS**。
   - `online-authorized`：仅在有效授权 + 未过期摘要下走现有 `asr_egress_auth`；结果可写 `ONLINE_DETECTOR_PASS`；无授权不得外发（现有 `tests/test_m5_asr_boundary.py` 保持不动）。
4. **QC / `human-review.json` 的字段**：`qc-report-*.json` 记录 `asr_verification: {method, status, audio_sha256}`；`human-review.json` 可记录审听人、时间、听审摘要，但不得由 Agent/工具写；任何 narration 字节变化使旧 `asr-verification` `STALE`（`audio.sha256` 不匹配）。
5. **`tests/test_production_gates.py:211-220` 的修订**：不是“删掉阻断”，而是替换成两个契约：
   - 新：`answer` 写入 `local-offline`（或人工）策略且本地运行时可用 → 8 门全绿 → `make_content run` 可到达 producer（不再因 ASR 恒 exit 4）。
   - 保留：`online-only` 且无授权 → `runtime_readiness` 失败并含 `ONLINE_ASR_NOT_AUTHORIZED`（保留 #320 外发/费用授权边界）。
   同时新增“旧项目缺 `asr_verification_policy` 字段时保持旧阻断行为”的兼容测试（expand 阶段契约）。

### 3.5 分阶段门禁时机（回应“7/8 门禁一次性 preflight”）

`production_gates.GATES` 现有 8 项（`production_gates.py:56-65`，ADR-021 文档写 7 项，缺 `precopy_research`；PRD #556 评论称 8 gates——**口径冲突需 ADR-021 修订**）。v2 不改 `GATES` 元组数量（避免 `set(gates.GATES)` 契约崩塌），但把“何时要求”显式化：

| Gate | 触发时机 | 说明 |
|---|---|---|
| `account` | V0 | 与现有相同；账号必须显式，不许猜（`ACCOUNT_REQUIRED`） |
| `precopy_research` | V1 | 已有签名包；任何研究制品变更 → `STALE` |
| `creator_grill`（伴随门，不塞进 `GATES`） | V1 | 现有 `creator_grill` 机制，VIDEO/GRAPHIC 强制 |
| `evidence_links` | V1/V3 | 来源引用可追溯；claim 变化重查 |
| `copy_review` | V3 | **按 v2 指纹**（只锁文本/claim/intent；见 §3.3） |
| `asset_sufficiency` | V2 预检 + V7 采集前复核 | 预检看 material_plan 与权利可行性；采集前锁定每个 required_asset 的 actual source |
| `style_audio` | V5（配音前） | DNA voice/风格/读音表；本地 ASR 路径可用即放行（不再被在线 ASR 阻断） |
| `avatar_bookends` | V5/V7 | 仅当 account DNA `digital_presenter` 启用；未确认则阻止隐式开启/关闭 |
| `runtime_readiness` | V8（渲染前） | 检查 `asr_verification_policy` + 本地检测器/授权凭证、motion backend、`render_plan`、BGM runtime lock；**不再对 account_slug 无条件阻断** |

另增“阶段前置条件”（不新增 gate 名，避免破 8 门禁口径）：V9 animatic 审批、V11 `compose` 身份、V12 QC、V13 human review 各自 `require(stage=...)`；`make_content check` 仍做只读汇总，但 `make_content run` 在阶段边界检查对应 gate，不做“一次性全挂”。这是 ADR-021 的拟修订，不是放宽：任何未通过的 gate 仍 `BLOCKED`、无 `--force`。

### 3.6 与现有 M5 stage / Issue 的对应

| 旧 M5 stage（`m5_pipeline.py` 顺序） | v2 归属 | 处置 |
|---|---|---|
| `preflight` | V0/V8 | 保留，但 preflight 分两次语义：V0 账号/内容前置；V8 渲染前 `render_plan` |
| `bundle` | V3 | 保留；handoff blockers 继续 fail closed（#253） |
| `sources` / `claims` | V1/V3 | 保留；claim 变化双失效 |
| `media_use` | V2/V7 | 保留为素材提供者；默认关闭继续不变 |
| `bgm_library` | V5/V11 | 元数据预检 V5；实际混音 V11（Easel ducking） |
| `assets` | V7 | 保留；前置 V2 material_plan（#554） |
| `script` | V3 | 保留为校验/写 markdown，不创作；#550 默认 bridge 仍是一句一 beat，v2 由 scene_plan 覆盖 |
| `narration` | V5 | 保留；新增 `asr-verification` 接收 |
| `narration_timeline` | V6 | 保留；可选词级 retime |
| `asr_backcheck` | V5/V6 | 保留为 detector；不再唯一合法证据 |
| `motion` | V4 意图 + V10 L1 渲染 | v2 中**后移**到 edit_decisions 之后；v1 旧流程保留 |
| `subtitles` | V8/V11 | SRT 生成在 V8/V11；烧录保持现有 `assemble_easel` 单独 pass |
| `storyboard` | V8/V9 | 由 scene_plan + edit_decisions 投影；旧 storyboard 路径保留至 contract 切换 |
| `avatar` | V5/V7 | 仅 DNA 启用；H3 不变 |
| `compose` / `qc` / `visual_qc` / `human_review_package` | V11–V13 | 保留；compose 走 adapter pre-compose → Easel |

| Issue | 归属阶段 | 使用方式 |
|---|---|---|
| #554 | V2/V7 | 复用 `material_plan_required`、`stage_material_plan`、`prepare_recording_derivative.py` 等（R4 提到 PR #559 分支已落部分）；**不重复开票**，在 #554 S1–S6 切片上接线 |
| #557 | V2/V4 | 参考复刻只产镜头语法，必须标“参考≠证据”；接入 V4 scene_plan，不产合成器、不阻塞 #464 |
| #550 | V4/V8/V9 | 根因证据已在本报告 §2.2；把“多 placement + transition/ken-burns/多镜 clip 连续性”作为 #550 的两个纵向切片 |
| #556 | V8/V10/V12 | D01/D06/D07/D09 与 `static/pad_mode=trim`、SAPI、无 BGM/SFX 对应；MB-06 → #464，MB-08 → #291/#320 |
| #561 | V12/V13 | E10（`rhythm_*`）已接 `qc_video.py`；E11/E12 在工作台/终审视图呈现；不把 WARN 冒充 PASS |
| #320 | V5/V8 | ASR 通道与授权字段的权威票；本方案只给 schema/lawful channel 提案，待 #320/#253 讨论确认 |
| #253 | V0–V13 | 门禁权威总票；新增 AC（账号项目 `make_content run --mode STRICT` 可达 producer）挂此票，不新开重复门禁票 |
| #464 | V10/V11 | compositor 决策不动；本方案不创建 `engine_registry`/`compositor.py`；adapter plate pre-compose 仅作为 Easel L2 内的适配层，需 ADR-023 修订确认 |
| #173 | 工作台 | 保留独立评估；本方案自建独立 ContentOps 工作台（ADR-028），不把 #173 当本方案实现载体，也不关闭它 |
| #251 | 三驱动工作台 | epic；新子票挂 #251，不复制第二个 tracker |

---

## 4. 引擎矩阵与统一渲染契约（重点章节）

### 4.1 四层分工表（Founder 重点“止乱”）

| 层 | 职责 | 唯一/允许引擎 | 禁止场景 | 输出 |
|---|---|---|---|---|
| **L0 素材与媒体生成层** | TTS、图片/视频生成、录屏采集、BGM/SFX、本地 ASR | 现有旁白 provider（SAPI/MiniMax 订阅 + 法律门）、本地 `asr_local`（whisper.cpp 1.9.6，仅 detector）、`media_use` 素材适配器、BGM 库（#437，文件本机缺仍 NOT_RUN） | 生成物不能当证据（`GeneratedAssetEvidenceError`）；无授权不联网/不付费；`asr_local` 不上传 | 资产 + `rights_ref` + sha256 + `source_type` |
| **L1 镜头/子片渲染层** | 2–8s 静音、确定性、单镜视觉支持 | **Remotion 4.0.551**（现有模板）、**Huashu Art Motion 1.2.0 adapter**（1024 DNA 默认）、**Manim 0.22.1**（仅 math/attention）、**Motion Canvas 3.17.2**（只编辑器导出导入）、HyperFrames（**仅导入 0.8.222**，不渲染） | 任何 L1 引擎不得直接产整集、不得写 `final/`、不得跳过 `check_motion_sample`、不得自行 `ffmpeg concat` 成片（除预览） | `assets/generated/<backend>/<asset>.mp4` + `receipts/<backend>-<asset>.json` |
| **L1.5 Adapter plate 预合成层（新）** | 把一镜内的叠层/画中画/转场/切分/裁剪/变速/conform 合成为 Easel 可吃的 `video` plate；音频 premix | `src/contentops/media/shot_precompose.py`（仅 ffmpeg filter_complex；不新增合成器品牌）；只由 V10 调用 | 不做整集最终拼接/不烧最终字幕/不替代 Easel；不可被 Agent 单独拿来产 `final/` | `derived/precomposed/<edit_digest>/<slot>.mp4` + `receipts/precompose-*.json` |
| **L2 整集时间轴合成层** | 按同一时间轴拼接、混音（BGM ducking）、字幕烧录、输出 final 候选 | **唯一：冻结 Easel `assemble.py` v0.3.0 @ `bb3c8ff`**，经 `scripts/assemble_easel.py` ADAPTER 调用 | 不授权 Remotion/HyperFrames 整片；不改上游源码；不引入第二条最终合成路径；不静默 fallback | `final/<slug>.mp4` + `receipts/compose.json`（compose attempt identity） |
| **L3 审核与多平台交付层** | QC、视觉 QC、animatic 人审、成片人审、平台派生、AI 声明清单 | `qc_video.py`、`qc_visual.py`、工作台审查 UI、`human-review.json` 签名、平台适配器（只校验/描述，不发布） | 自动 QC 不能改 `production_ready`；平台适配器不得 POST 发布；不得剥离元数据（中国隐式标识） | QC 报告、review 包、交付包（`MANUAL_ONLY`） |

**每个引擎禁用场景（硬约束）**：

- **Easel assemble.py**：禁止用作 L1，禁止新增转场/叠层参数到上游源码（只能 adapter pre-compose 生成 plate）；禁止在未经 `render_plan` 锁定的情况下直接调用产 `final/`。
- **Remotion**：禁止用作整集合成器（除非 #464 独立 ADR 批准并满足 §C.1 条件）；禁止在 MVP 采用 `@remotion/player`（**非 MIT**，同属 Remotion License）；禁止 `npx create-video` 任意目录 scaffold；禁止直接 `npx remotion render` 绕过 `animation_render.py`；许可证记录 `free_individual_or_le_3_employees`（Founder 为个人/≤3 人组织，R5 核实；不转售/再许可派生）。
- **HyperFrames**：MVP 保持“只导入不渲染”（`hyperframes_import.py` 仅认 `0.8.222`）；禁止 `npx hyperframes render/cloud/lambda/cloudrun/share`、`hyperframes browser ensure` 自动下载；若未来升级为受控 L1，必须：单一 pin 收敛到 `0.10.x`（npm 当日 latest `0.10.84`）→ 新 lock → 适配器 → `render_plan` 授权 → `check_motion_sample` → chrome-headless-shell pin（ADR-023 文档要求 `PRODUCER_HEADLESS_SHELL_PATH` / `browser ensure` 先审批）→ Apache-2.0 记录 → 16MB/64MB/10k mounts/100k elements/10min 硬限制预检；并在独立 ADR 批准后（#464 之后）才启用。
- **Huashu**：`huashu-motion` 0.3.1 **冻结不扩展**（补 `m5_motion_stage.py:224-230` 对它的时长校验跳过缺口）；`huashu-art-motion` 为 L1 主力，但只经 adapter；宿主 skill `huashu-art-motion` 的 `render.py --spec ... && ffmpeg concat` 只能作知识参考，禁止直接产交付物。
- **Manim**：仅 `math`/`attention`（`animation_backend.py` 兼容表）且必须有可信 `definition_source`；隔离 venv 路径目前含绝对路径（`runtime/manim.lock.json:10-11`），可移植性风险记入 lock。
- **Motion Canvas**：可 headless 无 CLI，`EDITOR_EXPORT_REQUIRED`；只接受人从编辑器导出 MP4 的导入，`vite build` 只作 `COMPILE_EVIDENCE`；`extensions/motion-canvas` 无 `src/`。
- **`render_film.py`**：仅 animatic/预览，产物永不登记为资产、永远不作为 `qc_video` 输入；建议改名/输出到 `work/animatic/` 或 `.scratch/previews/`，并移出“运行命令”清单。
- **`build_motion_film.py` / `build_code_animation_sample.py`**：冻结为历史样片/测试夹具，不接新项目（它们内部已经通过 `assemble_easel.run` 合成，不是第二合成器）。
- **`produce_video.py`**：只作诊断入口（其 docstring 已声明），不得作为 driver 正式步骤；`make_content run` 是稳定入口（ADR-021）。

### 4.2 Timeline / edit_decisions IR（`contentops.timeline-ir/v1`）要点

> 原则：不复刻 Easel 的“镜=图/视频”，也不引入 OTIO 作为内部依赖；OTIO（Apache-2.0）只留作未来对外交换。IR 是 `MediaManifest` 的渲染侧投影，由 `timeline[]`（每 placement 一个 `active_asset_id`）+ `render_plan` + `master_clock` 派生，不存第二份真相。

```jsonc
{
  "schema": "contentops.timeline-ir/v1",
  "project": "projects/<slug>",
  "account_slug": "x-superplay-1024",
  "target": {"width": 1080, "height": 1920, "fps": 30, "codec": "h264", "pix_fmt": "yuv420p"},
  "master_clock": {
    "state": "MEASURED_NARRATION",
    "narration_asset": "project://assets/voice/narration.wav",
    "narration_sha256": "<64hex>",
    "duration_s": 61.84,
    "asr_verification_ref": "project://receipts/asr-verification.json"
  },
  "render_plan": {
    "schema": "contentops.render-plan/v1",
    "decided_by": "preflight",
    "inputs_sha256": "<digest(script,speech,claims,assets,scene_plan,edit_decisions,DNA)>",
    "compositor": {"id": "easel", "pin": "v0.3.0", "commit": "bb3c8ff0463f36c202454d74171682ba6e470cb1"},
    "clip_backend_default": "huashu-art-motion",
    "clip_backend_per_shot": {"beat-03": "remotion"},
    "allowed_shot_types": {"huashu-art-motion": ["architecture","agent_flow","annotation","comparison","title_card"], "remotion": ["comparison","annotation","recording_mark","title_card","technical_3d_explainer"], "manim": ["math","attention"]},
    "fallback_policy": "NONE",
    "preflight_receipt": "project://receipts/m5-preflight.json"
  },
  "tracks": [
    {"id":"V1","kind":"video","role":"BASE","z_index":0},
    {"id":"V2","kind":"broll","role":"CUTAWAY","z_index":10},
    {"id":"O1","kind":"overlay","role":"CALLOUT","z_index":20},
    {"id":"C1","kind":"captions","role":"BURN_IN","z_index":30},
    {"id":"A1","kind":"narration","role":"VO"},
    {"id":"A2","kind":"bgm","role":"MUSIC","duck_db":-12},
    {"id":"A3","kind":"sfx","role":"FX"}
  ],
  "scenes": [
    {
      "id": "beat-01",
      "narrative_role": "hook | claim | evidence | mechanism | contrast | recap",
      "shot_size": "wide | medium | close | detail | text_card | recording",
      "intent_duration_s": 4.6,
      "actual_in_s": 0.0,
      "actual_out_s": 4.8,
      "required_assets": [{"type":"recording","source":"record","rights_status":"OWNED","asset_id":"..."}],
      "transition_in": {"type":"cut | dissolve | push | slide","duration_s":0.0},
      "items": [
        {"id":"beat-01/V1","track":"V1","start_s":0.0,"duration_s":4.8,"in_s":0.0,"out_s":4.8,
         "clip":"project://assets/recordings/demo-01.mp4","transform":{"scale":1.0,"x":0,"y":0,"crop":"9:16"},
         "motion":{"type":"none | push_in | pan_left | programmatic","zoom_pct":3,"ease":"linear"},
         "generated":false,"evidence_capable":true,"rights_ref":"project://sources/source-refs.json#ref-1",
         "render_backend":null}
      ],
      "overlays": [
        {"asset_id":"callout-01","start_s":1.2,"end_s":3.4,"position":"top_right","opacity":0.9,
         "animation":"fade | slide | pop","rights_ref":"..."}
      ],
      "audio_cues": {
        "j_cut": {"next_line_starts_at_s":4.55,"visual_cut_at_s":4.8},
        "l_cut": {"line_extends_s":0.25}
      }
    }
  ],
  "audio_mix": {
    "bgm_volume": 0.25,
    "duck": {"enabled":true,"threshold_db":-27,"reduction_db":12,"attack_ms":150,"release_ms":300},
    "sfx": [{"asset_id":"whoosh-01","start_s":4.7,"volume":0.6}],
    "native_source_audio": {"allowed":true,"duck_under_voice_db":-18}
  },
  "captions": {
    "layers": [
      {"id":"bottom","role":"verbatim_spoken","max_chars_per_line":16},
      {"id":"top_section","role":"section_label","enabled":false},
      {"id":"keyword","role":"emphasis","source":"word_timing","enabled":false}
    ],
    "style_source": "account_dna"
  },
  "edit_digest": "<sha256 of canonicalized IR excluding this field>"
}
```

**硬约束（写进测试）**：

1. `tracks[].kind ∈ {video,broll,overlay,captions,narration,bgm,sfx}`；视觉轨按 `z_index` 叠放；`items[].generated=true` ⇒ `evidence_capable=false` 且 `evidence_ref=null`（与 `GeneratedAssetEvidenceError` 一致）；真实素材必须有 `rights_ref` 且 permission 在白名单（`OWNED/CREATED_BY_OWNER/USER_PROVIDED_LOCAL/LICENSED...`，与 `hyperframes_import.py:128`、`animation_render.py:427-430` 同集合；`PDM-1.0` 目前 `rights_gate` 返回未知许可，#290 评论已留证据，不得静默重标 OWNED）。
2. `items[].render_backend`（如有）必须与 `render_plan.clip_backends_allowed`/`SHOT_COMPATIBILITY` 一致；`select_backend()` 兼容检查继续 fail closed；`fallback_policy: NONE` 时禁止一切隐式 fallback。
3. `edit_digest` 绑定 `master_clock.sha256` + 所有 item 的 `clip`/source sha + overlay/audio cue 时间 + `render_plan.inputs_sha256`。任何一项变 → `edit_digest` 变 → animatic/成片审批 `STALE`。
4. 字幕分层是 IR 一等字段，但 **plate 不烧字幕**：字幕由 V11 单独 pass 按 `captions.layers` 和词级 timing 生成 ASS 并烧录；所以只改字幕样式/高亮无需重渲 plate。
5. J/L cut：**视觉 cut 与音频 cue 分离**，`visual_cut_at_s` 与 `next_line_starts_at_s` 可差 ±0.25–0.5s；音频在 V10 premix 中按 cue 偏移混合，画面 plate 按视觉边界渲染。

### 4.3 Preflight `render_plan` 锁定机制（防“换引擎靠嘴”）

- 现有 `motion_backend.resolve_motion_backend()`（`motion_backend.py:115-190`）已实现：优先级 `explicit none > project motion > account DNA > intent`；`inputs_sha256`；`load_preflight_backend()`（`:193-241`）对 `receipts/m5-preflight.json` 校验 schema、problems、motion_backend、过期 `MOTION_PREFLIGHT_STALE`；`require_preflight_backend()`（`:244-257`）缺失即 `MOTION_PREFLIGHT_REQUIRED`。
- v2 扩展：`m5-preflight.json` 新增 `checks.render_plan`（`contentops.render-plan/v1`），**一次选定**：`compositor`（easel）、`clip_backend_default`、`clip_backend_per_shot`、`allowed_shot_types`、`fallback_policy`、`inputs_sha256`。`inputs_sha256` 覆盖 project.yaml motion、account DNA motion_profile、script、narration/timeline、assets、scene_plan、edit_decisions；任一变化 → 任何 `m5_motion_stage` / `shot_precompose` / `assemble_easel` 调用在循环前再次校验 → `RENDER_PLAN_STALE`，拒绝执行。
- Preflight 只能由 pipeline 内部在 V8 调用（`m5_preflight`），Agent 不可改；渲染适配器只读 receipt，不写。
- 允许 hybrid（不同镜不同 L1 backend）但必须写进 `render_plan.clip_backend_per_shot`，且限于 `animation_backend.SHOT_COMPATIBILITY` 已声明组合；不允许“默认单引擎暗中变 hybrid”。

### 4.4 **关键架构巧思**：adapter 侧预合成复杂镜头 → Easel L2 拼接混音

**约束再陈述**：Easel `assemble.py` 的每个 shot 只能是 `image` 或 `video` + `duration` + `caption` + `motion∈{static,ken-burns}`；顶层有 `narration`、`bgm`、`bgm_volume`、`subtitle`、`sfx`；没有 transition/overlay/PiP/逐镜音频/J-L cut。上游冻结（规则 5/6），不能改源码。

**方案名**：`contentops.shot-plate-precompose/v1`（L1.5，adapter-side，**不是**新整集合成器；不创建 `compositor.py`）。

**输入**：`Timeline IR`（已由 `render_plan` 锁定）+ 素材资产 + premix 输入。
**输出**：Easel storyboard 投影（一串 `video` plate + 时长 + 字幕/旁白/BGM），加 `receipts/precompose-<run_id>.json`。

实现步骤（每步有回执与原子候选替换）：

1. **Slot 展开**：把 IR 的视觉时间轴展开为“Easel shot slot 列表”：
   - 简单镜（单个素材、无叠层、无镜内切、无转场、无变速/复杂裁剪）：可直接引用原素材作为 Easel 的 `video` 或 `image`（若原素材已是目标尺寸/帧率；否则也走 plate，保持可控）；
   - 复杂镜（叠层/画中画/镜内多 cut/变速/裁剪/静帧推拉/转场）：每个 slot 渲染成一个 **plate MP4**（1080×1920 / 30fps CFR / H.264 yuv420p / 无声）；`transition` 单独生成 **boundary plate**（A 尾 + B 头用 `xfade`/`slide`/`push` 合成，时长 = `transition.duration_s`），插在 A、B 之间；因此 IR 的 `scenes[]` 展开为 `slots[]` 时，transition 是独立 slot，总时长仍严格等于 `master_clock.duration_s`（校验误差 ±1 帧）。
2. **plate 渲染**（单模块 ffmpeg `filter_complex`，无新依赖）：
   - base：`trim/atrim` 到 `in/out`，`scale/crop` 到 9:16 target，`setpts`（变速），`fps=30`，`format=yuv420p`；
   - 叠层：PNG/静态 callout 用 `overlay=enable='between(t,s,e)'` + 透明度/位移动画（可用 `overlay` 的 `x/y` 表达式；复杂矢量/动效仍走 L1 Remotion/Huashu 产出静音 clip，再作为 plate 元素）；
   - 画中画：同 `overlay` + 边框/圆角预渲染；不把字幕烧进 plate；
   - 转场：boundary plate 内 `xfade`（仅对 A 尾/B 头两段流）；Easel 层面仍是硬切相邻 plate，但观众看到的是预合成过渡；
   - 静帧推拉：限制缩放 ≤ 6%（R2/Mooko：>15% 露像素、自动漂移是廉价 AI 味来源），推荐默认无 Ken Burns；需要时由 plate 内的稳定变换实现，**不再用 Easel 的 `image_motion=ken-burns`**（其固定 1.08 不可控）。
   - 结果写入 `derived/precomposed/<edit_digest>/<slot_id>.mp4`（内容寻址，候选文件 → 完整解码 + ffprobe 检查 → 原子 rename）。简单镜可写“pass-through manifest”记录不渲染。
3. **音频 premix**：新建/同模块 `audio_premix`（仍是 adapter-side，不生成最终成片）：
   - 将所有 `narration` 句段按 IR `audio_cues`（J/L cut 偏移）排列、插入既有 0.28s 句间静音（或按 edit_decisions 配置留白）→ `work/precompose/<run_id>/voice-mix.wav`；
   - 叠加 B-roll 原声（如 `native_source_audio.allowed`，低于人声 −18 dB）与 `sfx[]` 精确时间点；
   - BGM 不在此混死，仍以独立文件传给 Easel，复用上游 `sidechaincompress` ducking（`assemble_easel.py:399-505` 的 native tail mix 逻辑保留）；如 Easel ducking 参数不足，在 IR 中固定 `duck` 参数并在 premix 里补前处理，但最终仍由 Easel 输出音频；
   - premix 生成 `# duration = master_clock.duration_s`（不足补静音/超出裁切），校验与视频总长一致（sync 目标：`|offset| ≤ 15ms`，对齐上游 `check_sync` 思路）。
4. **Easel storyboard 投影**：
   - `size` = IR target；
   - `image_motion`: 顶层 `"static"`（plate 已经包含运动）；`pad_mode`: `"trim"` 或 `"auto"`（按 plate 已 conform，避免再次缩放）；
   - `shots[]`: `{ "video": <plate abs path 临时副本>, "duration": <slot duration>, "motion": "static" }`（旧 Easel 对 `video` 的 motion 不叠加变换；具体以 v0.3.0 `assemble.py:201-210` 的行为为准，用测试锁定）；
   - `narration`: premix `voice-mix.wav`；`bgm`: 原 BGM（有库则接，缺失保持 NOT_RUN）；`sfx`: 已混入 premix 的话不重复传（否则传 Easel sfx）；
   - `subtitle`: 由 `assemble_easel` 现有 `no_sub` 去字幕 + 自研 `_srt_to_ass` 单独 pass 烧录；**字幕不进入 plate**。
5. **调用 Easel**：`assemble_easel.run(project)` 保持原逻辑（临时 no_sub storyboard + 上游 `assemble.py assemble --storyboard tmp_sb -o upstream_out`），upstream 输出身份链不变。
6. **回执与缓存**：
   - `receipts/precompose-<run_id>.json`：`schema=contentops.precompose/v1`，`edit_digest`、`render_plan_sha256`、每一项输入的 sha、每个 slot 的输出 sha/时长/滤镜摘要、音频 premix sha、`promotion: PROMOTED/CANDIDATE`。
   - **逐镜可重渲**：slot 的缓存键 = `(slot_edit_digest, input asset sha, render_plan clip backend)`；只改第 N 镜素材/决策时，只重算 N 及相邻 transition plate；其它 plate 复用。Easel 仍需一次新的全量 compose（因为上游不认局部），但 `m5_compose_stage` 的 attempt identity 会重新生成、旧 final 保留直到新候选通过完整解码后 `os.replace` 提升（复用 #319 的 `m5_transaction`）；`rerender_shots` / `#311` 的“只重渲目标镜头 clip”语义保持，并在 `compose.json` 里区分“重用了哪些 plate”。
7. **禁止的偷换**：precompose 不得替代 Easel 做最终 concat/最终混音/最终字幕，不得输出 `final/`；它只产 plate + premix（属于 `work/`/`derived/` 派生）。这样“Easel 是唯一 L2”仍然成立：**最终拼接/旁白混合/ducking/字幕烧录/成片候选身份仍由 Easel + assemble_easel 完成**。

**为什么这样可行而不用等 #464**：

- R5 已证明 Easel 擅长 L2 可靠合成（旁白时长、BGM ducking、字幕烧录、attempt 身份）；弱点是 L1/镜内运动。plate 预合成把“镜内复杂性”搬到 adapter 的 ffmpeg filter_complex，仍受同一 `Timeline IR` 和 `render_plan` 管控，且不改上游字节。
- 代价：增加一次 ffmpeg 转码（plate 生成），对 1080p/30fps 几秒级子片可接受（`UNVERIFIED` 性能，需用真实样本测）；plate 为 H.264 yuv420p 同规格，避免二次质量损失；同规格拼接要测生成损失（测试用 SSIM/PSNR 门槛或人工抽检，标 `NOT_RUN` 直到实跑）。
- 边界：如果将来要“整片用 L2 Remotion/HyperFrames”，必须走 #464 → 新 ADR；本方案不评估也不授权，推荐 **Easel 继续唯一 L2**（§9-Q3）。

### 4.5 版本收敛表

| 引擎/组件 | 当前仓内证据 | 收敛建议（拟） |
|---|---|---|
| Easel | `v0.3.0` / `bb3c8ff0463f36c202454d74171682ba6e470cb1`（`runtime/easel-pins.json`，FROZEN） | 保持不动；不改 pin、不改源码；adapter 预合成仅改 ContentOps 侧 |
| Remotion | `4.0.551`（`runtime/remotion.lock.json`），npm latest 当日 `4.0.553` | 保持 `4.0.551`，不跟 latest；lock 增 `license_applicability: free_individual_or_le_3_employees` + `player_license: non-MIT (SEE LICENSE IN LICENSE.md)`；不引入 `@remotion/player` 到 MVP |
| HyperFrames | `0.8.33`（motion_handoff）/ `0.8.222`（hyperframes_import / media-use baseline）/ `0.10.46`（authoring/skill registry）；npm latest `0.10.84` | **MVP：只保留导入 `0.8.222`**；文档明确“作者参考版本 ≠ 可执行版本”；不新增 HyperFrames lock；若 Founder 选择升级受控 L1（Q4），单 pin 建议 `0.10.x`（以评估时最新稳定 `0.10.84` 为候选，`UNVERIFIED` 本机可执行性），同时 pin `chrome-headless-shell` 与 Apache-2.0 记录 |
| Manim | `0.22.1` 隔离 venv（`runtime/manim.lock.json`，venv 路径为绝对路径） | 保留但只 math/attention；把 venv 路径移入可配置/相对 root（待单独票）；未装标记仍 `NOT_INSTALLED_OR_UNVERIFIED` |
| Motion Canvas | `3.17.2`，`EDITOR_EXPORT_REQUIRED` | 冻结；仅编辑器导出导入；不接 headless |
| Huashu Art Motion | adapter 常量 `1.2.0` vs 宿主 skills 声明 `1.3.2` | 需一次版本对齐：决定“adapter 对接的实际版本”与宿主 skill 版本关系；`huashu_render.py` 的 favicon 204 补丁是唯一例外，其余错误 fail closed |
| Huashu Motion | `0.3.1` / `52467f9…` | 冻结；补 `_validate_retained_motion_plan` 时长校验 |
| Claude Agent SDK | `anthropics/claude-agent-sdk-python` `v0.2.205`（MIT，8,927★，2026-12-28 pushed） | 工作台 Agent 内核候选；pin `v0.2.205` 或评估时同许可版本（待评审）；不在本报告授权安装 |
| MCP python-sdk | `modelcontextprotocol/python-sdk` MIT，25,347★，`latest_release: null`（2026-12-31） | 需 pin 一个评审过的 tag/commit；`UNVERIFIED` 具体版本号；只作工具协议层 |
| FastAPI/uvicorn/pydantic | 本机 host guard 已检查这 4 项（含 `sse_starlette`） | 新工作台独立应用；只复用 fastapi/uvicorn/pydantic；`sse_starlette` 非必需（用 `StreamingResponse`）；依赖声明走独立 extra 并记录 |

### 4.6 防 coding agent 绕过的三道防线

**防线 1：统一 Timeline/Render-Plan 决议（一次锁定，不可篡改）**

- `contentops.render-plan/v1` 随 `receipts/m5-preflight.json` 生成，含 `inputs_sha256`、compositor、每镜 L1 backend、`fallback_policy: NONE`；适配器调用必须提供 `--render-plan <receipt>` 或 `CONTENTOPS_PREFLIGHT_RECEIPT`，缺失/过期/不匹配即 `BLOCKED`（不输出文件）。
- `m5_motion_stage` / `shot_precompose` / `assemble_easel` / `stage_compose` 在循环前再次验证 digest；`compose attempt` 身份包含 `render_plan_sha256`。
- 任何 `--force-render` 必须同时满足 `EXECUTED + reused=False + 新字节与回执 sha 一致 + render_plan_valid`（复用 `m5_motion_stage.py:694-701` 先例）。

**防线 2：适配器入口收紧（裸脚本只能 preview）**

- 所有 L1/L1.5/L2 入口（`animation_render.py`、`manim_render.py`、`huashu_motion_adapter.py`、`huashu_render.py`、`huashu_motion_backend.py`、`shot_precompose` CLI、`assemble_easel.py`）：
  - 正式模式必须带 `--render-plan` + 允许的 project 路径；输出只能进项目允许目录（`assets/generated/...` 或 `derived/precomposed/...`），并自动写回执；
  - 没有 render_plan 时只接受显式 `--standalone-preview`；输出强制到 `work/preview/<timestamp>/` 或 `.scratch/previews/`，文件名带 `-preview`，**永不写 `final/`、永不写入 `assets`/`sources/assets.json`、永不产生可被 `qc_video` 采用的 receipt**；CLI 输出 `STANDALONE_PREVIEW_ONLY`。
- 产物侧无收益：`qc_video.py`/`qc_visual.py` 增加“孤儿 MP4 检测”（`final/*.mp4` 或 `assets/generated/**/*.mp4` 无同名 receipt/sha 绑定 → `UNREGISTERED_ARTIFACT`，不进 QC、不进 compose 输入）；`check_untracked_projects.py` 拒绝无 `render_plan` 的新项目提交。
- `m5_motion_stage.py:224-230` 的 `huashu-motion` 时长校验跳过补掉（避免旧路径成为漏洞）。

**防线 3：宿主 skill 诱惑源治理（只改本仓库文件，不改宿主全局 skill）**

1. **本仓库 `AGENTS.md` 增加“引擎调用禁令与唯一入口表”**：
   - 明确：宿主 `~/.agents/skills/hyperframes*`、`remotion-*`、`huashu-art-motion`、`video-shotcraft` 的 render 命令**禁止直接产出项目交付物**；它们只作为创作知识/参考；正式渲染只能走 `python scripts/make_content.py run` →（m5/v2 内部）→ 适配器 → `render_plan`；preview 只可 `--standalone-preview` 到 `work/preview/`。
   - 在 `AGENTS.md:45` motion authoring 段后加一句禁止直接跑 `npx hyperframes render` / `npx remotion render`；不修改用户全局 `~/.agents`。
2. **仓库策略脚本**（新，注册进 `config/ci/test-suites.json` 与 `scripts/dev_check.py`）：
   - `scripts/check_engine_invocation.py`：扫描 tracked 文本中 `npx hyperframes render/cloud/...`、`npx remotion render`、`remotion-cli.js`、`@remotion/player` 渲染用法、`-m manim render`、`huashu ... engine/render.py`、`create-video@latest`、裸 `ffmpeg -f concat` 成片；只允许白名单文件/行带 `# contentops-engine-invocation: allowed(<reason>)`（docs/skills 命中同样报错，防止“文档教 Agent 复制命令”）。
   - 扩展 `scripts/check_subprocess_policy.py`：`hidden_run`/subprocess argv 命中上述 token 必须在白名单文件；禁止 `shell=True` 拼 `npx ...`。
   - `scripts/skill_route.py`/`runtime/skill-registry.json`：把宿主 remotion/hyperframes authoring 条目标 `mode: AUTHORING_ONLY`、`execution_authorized: false`、`redirect_to: scripts/make_content.py run`（`skill_route.py:848-883` 已有该字段）；`check_skill_references.py` 增加对共享 store 新命令的登记检查（用 `runtime/content-skill-status.json` 现有登记位）。
   - `config/accounts/x-superplay-1024.json:407` 文案改成“通过 pinned L1 backend（huashu-art-motion|remotion）重表达；不得运行宿主 skill render”，消除与默认后端冲突。
   - 如需宿主 `PreToolUse` hook（拦截 `npx hyperframes`/`npx remotion`），按 AgentGovernance 全局 policy 另行申请；本方案只交付仓库内策略，**不越权改宿主全局配置**。
3. **文档同步**：`docs/MOTION-WORKFLOW-SPEC.md`（Tier-1，需 `zh-CN` 镜像）补 L0–L3 分层 + `contentops.render-plan/v1` + `contentops.timeline-ir/v1`；`docs/MOTION-AUTHORING-HYPERFRAMES.md` 显式写“参考 0.10.46 ≠ 可执行 0.8.222（导入）”；`config/docs/doc-freshness.json` 按规则 10 同步日期。

---

## 5. 三驱动工作台目标架构

### 5.1 推荐方案：Option B —— 自建独立 ContentOps Web 工作台

**结论**：不改上游 Easel 源码、不放开 `host.py` 的只读 guard、不改 `easel_host.py --offline-tasks-only` 的既有语义；新建独立应用 `src/contentops/workbench/` + `scripts/workbench.py`（默认只绑定 `127.0.0.1` 的本地端口，建议 `7863`；端口需与 `DEFAULT_OFFLINE_TASK_PORT` 默认 7862 不冲突，具体以代码确认）。所有驱动都调用同一个服务层。

```text
驱动 1: 工作台内 Agent（Claude Agent SDK）──┐
驱动 2: Web UI（FastAPI + HTML5）──────────┼─→ Workbench Service 层 ─→ 现有 M5/v2 阶段函数 ─→ 回执/制品
驱动 3: 外部 Coding Agent（CLI 薄壳 + MCP）┘        │
                                                    ├─→ 权限检查: READ/PRODUCE/SPEND_REQUEST/HUMAN_ONLY
                                                    ├─→ 项目锁 + paid_lease（付费调用）
                                                    └─→ SSE 事件流 / 状态读模型
```

**与 ADR-016 / ADR-022 / ADR-017 的变更回流**：

- 不动 `ADR-016 D2`（guarded host 只读）与 `ADR-022 D3`（上游只读 + 1 写 3 读）；新工作台不是“Easel host 的扩展”，而是**独立的 ContentOps 本地应用**，沿用 ADR-022 的 `--offline-tasks-only` 独立面板先例（“独立应用/独立 guard”方向），但不就地升级 `host.py`。
- `ADR-017 D2` 拟修订为“**服务可调用步骤表**”：`driver.py` 仍只暴露命名 step、不接受 Agent 拼 argv/命令字符串；但每个 step 可指向服务层 callable（或稳定 CLI `make_content run`），`produce-video` 改为调用 `make_content.py run --project <p> --mode STRICT`（或直接 `workbench.service.run_stage(stage="produce", project)`）；另设 `produce-video-preview`（`--standalone-preview` / `--diagnostic --mode REVIEW`，只写 `work/preview/`，永不 `final/`）。
- `ADR-022 D4`（未 OSC 隔离不跑真实 Agent）仍适用：工作台内 Agent 只有在受限 env + 工具白名单 + 项目 cwd + 预算租约下才可启用；默认关闭，可由 Founder 显式开启。

### 5.2 服务层模块划分（`src/contentops/workbench/`）

| 模块 | 职责 | 关键不变量 |
|---|---|---|
| `models.py` | Pydantic 领域模型：`ProjectRef`、`Job`、`StageRun`、`Artifact`、`Approval`、`Lease`、`Event`、`Authority` enum | 只存逻辑路径 `project://`；不存 host 绝对路径；`production_ready`/`publish_authorized` 永远是受保护字段，只有人审服务能改 |
| `store.py` | 以 `projects/<slug>/receipts/workbench/*.json` 为权威记录；可选 SQLite 只作可重建读模型（不双写） | 回执即真相（Receipt Culture）；状态可从回执重建；不存密钥 |
| `state_machine.py` | 状态机：`Job` `PLANNED→READY→RUNNING→SUCCEEDED|FAILED|BLOCKED|STALE|CANCELLED`；`Approval` `PENDING→APPROVED|REJECTED|STALE`；`Artifact` `CANDIDATE→CURRENT|SUPERSEDED|REJECTED` | 任何 digest 变（`copy_fingerprint_v2`/`edit_digest`/`output_sha256`）自动把依赖审批置 `STALE`；不能跳过 `BLOCKED` |
| `service.py` | 命名 stage 函数 + 查询：`get_board`、`start_stage`、`run_stage`、`list_artifacts`、`approve_copy`、`decide_animatic_shot`、`approve_final`、`request_spend`、`get_delivery` | 所有驱动都调它；不提供任意 shell；对阶段函数做前置 gate/授权检查；写回执并 emit event |
| `leases.py` | 项目级 + 镜头级锁 + 租约：`(project, scope, holder, token, expires_at)`；`paid_lease` 复用现有 `scripts/paid_lease.py` | 同一镜头同时只允许一个 holder；并发请求返回 409 / `LEASE_HELD`；崩溃后租约按 expires 可恢复；付费调用前必须 claim |
| `events.py` | 事件总线（进程内 pub/sub + JSONL 追加） | SSE 只发状态/指针，不内联大文件；回放可从 JSONL 重建 |
| `api.py` | FastAPI 应用：REST + SSE；仅本地；`Origin` 白名单；CSRF token；请求体 Pydantic schema | 默认拒绝跨 Origin；`/docs` 只在调试开；不 import 上游 `web/app.py` |
| `mcp_server.py` | `modelcontextprotocol/python-sdk` stdio server；工具与 REST 共用同一 Pydantic schema；工具名等价服务函数 | 只注册 `READ`/`PRODUCE`/`SPEND_REQUEST`；`HUMAN_ONLY` 工具不注册（schema 枚举仍保留用于校验返回 `HUMAN_ONLY_NOT_EXPOSED`） |
| `agent_run.py` | 工作台内 Agent（可选）：Claude Agent SDK；受限工具表；env 白名单；预算租约 | 无 Bash/自由 shell；只含 workbench MCP 工具 + 项目只读读文件；不拿 provider key；模型调用受 `paid_lease`/预算约束 |
| `delivery.py` | 交付包与 AI 声明清单 | 不发布；只生成 `MANUAL_ONLY` 交付；保留元数据，不剥离隐式标识 |

### 5.3 授权模型（必须硬编码，不能只写文档）

| 权限 | 含义 | Web/CLI 谁能用 | MCP | 示例 |
|---|---|---|---|---|
| `READ` | 查看状态、回执、制品元数据、QC | 本地只读 token、Agent、外部 Agent | ✅ | `get_board`, `get_run`, `read_artifact_meta`, `list_blockers` |
| `PRODUCE` | 运行非付费阶段/渲染/预检 | 工作台会话（人或 Agent）、外部 Agent | ✅ | `run_stage(preflight, scene_plan, voice, retime, assets, edit_decisions, animatic, render_shots, compose, qc)` |
| `SPEND_REQUEST` | 声明需要付费调用，创建请求记录，**不自动扣费/不自动联网** | 人工确认后由 `paid_lease` 执行 | ✅（仅创建请求，不执行） | `request_voice_spend`, `request_online_asr_egress` |
| `HUMAN_ONLY` | 签署审批/审听/成片、`human-review.json`、发布确认 | 仅具名人的交互式会话（Web 登录/本机 CLI），需 `HUMAN_SESSION` token | ❌ 永不注册；调用即 `HUMAN_ONLY_NOT_EXPOSED` | `approve_copy`, `sign_asr_listening`, `decide_animatic_shot`, `approve_final` |

实现细节：
- 两个 token：`AGENT_TOKEN`（`READ/PRODUCE/SPEND_REQUEST`，由 `scripts/workbench.py token --kind agent` 生成、只在本地文件/环境）、`HUMAN_SESSION`（需 TTY 交互或浏览器本地登录，**不能由 Agent 进程创建**；`approve_final` 校验 token 绑定 session + Origin 同源 + CSRF header）。`human-review.json` 只由 `service.approve_final` 写，且写前校验 `HUMAN_SESSION`；外部 Agent/Claude Code 调 MCP 永远拿不到。
- Web 提交防护：只绑定 `127.0.0.1`；`Origin` 必须等于 `http://127.0.0.1:<port>` 或缺省（同源 CLI）；拒绝跨 Origin；所有非 GET 需要 `X-ContentOps-CSRF`（session cookie `SameSite=Strict`）；不做多用户 RBAC（MVP 非目标），但单用户也必须有 Origin/CSRF 测试。
- 预算：每 job 有 `budget: {max_model_calls, max_cost_units, expires_at}`；超限 `BUDGET_EXCEEDED`；真实 provider 调用前 `paid_lease.claim`（现有），失败/未知结果保留现有 `UNKNOWN` 对账语义，不自动重试。

### 5.4 REST / SSE API 清单（MVP，v1）

| Method & Path | 权限 | 说明 |
|---|---|---|
| `GET /api/v1/projects` | READ | 项目列表 + 当前阶段 + 阻塞摘要 |
| `GET /api/v1/projects/{slug}/board` | READ | 看板：每阶段状态、当前 run、待审批、阻塞原因、回执指针 |
| `GET /api/v1/projects/{slug}/stages/{stage}` | READ | 阶段详情（输入/输出摘要、digest、blockers） |
| `POST /api/v1/projects/{slug}/stages/{stage}/runs` | PRODUCE | 启动阶段（body：`expected_inputs_sha256`，可选 `shot_id`）；返回 `job_id`；过期输入 → 409 `STALE_INPUTS` |
| `GET /api/v1/jobs/{job_id}` | READ | 状态/进度/回执/错误码 |
| `POST /api/v1/jobs/{job_id}/cancel` | PRODUCE | 取消（合作式，子进程终止走 `process_utils`） |
| `GET /api/v1/projects/{slug}/events` | READ | SSE：`job.updated`, `stage.completed`, `approval.changed`, `artifact.promoted`, `lease.changed` |
| `GET /api/v1/projects/{slug}/artifacts/{artifact_id}` | READ | 元数据/逻辑路径；媒体通过 `/media/...` 只读流（支持 Range，仅 localhost） |
| `POST /api/v1/projects/{slug}/approvals/copy` | HUMAN_ONLY | 签署 copy_review v2（绑定指纹） |
| `POST /api/v1/projects/{slug}/approvals/storyboard` | HUMAN_ONLY | 批准 V4 scene_plan 设计表 |
| `POST /api/v1/projects/{slug}/approvals/animatic/{scene_id}` | HUMAN_ONLY | 逐镜 `APPROVE`/`REJECT`（body：`shot_edit_digest`, `comment`）；驳回只失效该镜 |
| `POST /api/v1/projects/{slug}/approvals/asr-listening` | HUMAN_ONLY | 具名听审签名（绑定 `audio_sha256`）→ 生成 `receipts/asr-listening.json` |
| `POST /api/v1/projects/{slug}/approvals/final` | HUMAN_ONLY | 成片签字；写 `only human-review.json`；绑定 `edit_digest`+`output_sha256` |
| `POST /api/v1/projects/{slug}/spend-requests` | SPEND_REQUEST | 创建付费请求记录（不自动执行） |
| `GET /api/v1/projects/{slug}/delivery` | READ | 交付包/平台派生/AI 声明清单；不发布 |

### 5.5 MCP tools 清单（与 REST 共用 schema）

> 工具命名统一 `contentops_*`；每个工具声明 `authority`；MCP 注册表**不含** `HUMAN_ONLY`。所有工具只接受 `project_slug`/`stage`/`shot_id`/`artifact_id` 等逻辑 ID，不接受任意文件路径或 shell 字符串。

| 工具 | 权限 | 说明 |
|---|---|---|
| `contentops_get_board` | READ | 读项目看板/阻塞 |
| `contentops_list_stages` / `contentops_get_stage` | READ | 阶段状态/输入摘要 |
| `contentops_list_artifacts` / `contentops_get_artifact_meta` | READ | 制品元数据/回执指针（不返回私密路径） |
| `contentops_get_blockers` | READ | blocker code + 修复建议（不含可执行命令字符串） |
| `contentops_start_stage` | PRODUCE | 运行命名阶段（`preflight`、`scene_plan`、`narration`、`retime`、`assets`、`edit_decisions`、`animatic`、`render_shots`、`compose`、`qc` 等；内部映射服务函数，拒绝未知 stage） |
| `contentops_get_job` / `contentops_cancel_job` | READ / PRODUCE | 查询/取消 |
| `contentops_request_spend` | SPEND_REQUEST | 创建租约请求（不执行） |
| `contentops_get_delivery` | READ | 交付包元数据/AI 声明清单 |
| `contentops_approve_*` / `contentops_sign_*` | HUMAN_ONLY（**未注册**，调用即拒） | 明确返回 `HUMAN_ONLY_NOT_EXPOSED`；只能由 Web/具名 CLI 调用 |

**明确禁止**：MCP 不提供 `run_shell`、`write_file`、`set_env`、`publish`、`approve_*`、`sign_*`；不暴露 `.env`、provider key、宿主绝对路径。

### 5.6 Web UI 页面与预览方案

| 页面/视图 | 内容 | 预览技术 | 人审动作 |
|---|---|---|---|
| 项目看板 | 各阶段状态、当前 run、阻塞、回执、lease；自动 SSE 更新 | 纯 HTML/CSS + 原生 JS（不引入前端构建链） | 跳转各审阅台 |
| Brief / 文案与证据审稿台 | `precopy-research`、`creator-grill`、`script` spoken/caption/claims、证据链接、copy 指纹 | 文本 + diff 视图 | `HUMAN_ONLY` 签 copy |
| 分镜设计表与素材对位台 | `scene_plan` 表（shot_size/role/intent duration/required_assets/source/rights）、asset-match、权利状态 | 表格 + 缩略图 | 批准/驳回设计表；看阻塞素材 |
| **Animatic 预览与逐镜批准** | 静态帧序列或低清 MP4；按 shot 时间轴；每镜状态 | **HTML5 `<video>` 播放本地 MP4**；若只有 PNG 序列，用服务端生成低清 animatic MP4（ffmpeg，输出在 `work/animatic/`）或 `<img>` 时间轴 | 逐镜 `APPROVE/REJECT`（驳回只重跑该镜）；结果绑定 `shot_edit_digest` |
| 成片播放器 + 双轴评分 | final 候选播放器；E01–E12 / Q01–Q14 记分卡（#561）；QC 摘要；ASR 验证摘要（`method` 明确不为 detector PASS 时显示） | HTML5 `<video>`；不做 `@remotion/player`（**非 MIT**；如后续评估需单列许可与依赖决策） | `HUMAN_ONLY` 签字写 `human-review.json` |
| 多平台交付包与 AI 声明 | 平台派生规格（9:16/16:9/3:4 封面/标题/hook）、AI 生成内容清单（哪些镜头/音频/数字人）、YouTube AI use 判定、中国《标识办法》显式/隐式标识提示、保留元数据提醒、原创性证据包 | 只读列表 + 下载链接；不发布 | 人工确认平台声明并 `MANUAL_ONLY` 交付 |

依赖决策：MVP 只需要 `fastapi`、`uvicorn`、`pydantic`（若本机未安装，按现有依赖授权流程）；**不引入 `sse_starlette`**（用 `StreamingResponse`）；不引入 React/Vite/`@remotion/player`。若以后引入，必须单列依赖审批与许可说明。

### 5.7 工作台内 Agent 内核推荐

- **推荐主选：Claude Agent SDK（`anthropics/claude-agent-sdk-python`，MIT）**，进程内 MCP，只挂载工作台工具：
  - 工具白名单 = §5.5 的 `READ` + `PRODUCE`（+ 受限 `SPEND_REQUEST`）；**无 Bash、无自由 shell、无 `Write` 到任意路径**；读文件只允许项目内逻辑白名单；
  - `cwd` 固定为 `projects/<slug>` 沙箱；env 只传最小白名单（`CONTENTOPS_*`、`WORKBENCH_*`），**不从 `.env` 全量读取、不把 `os.environ` 全透传**（与上游 `web/app.py:2979` 的 `env={**read_settings(ENV_FILE), **os.environ}` 明确切割）；
  - 每个 task 有预算/步数/超时；模型调用走服务层 `paid_lease`/配额记录；不得调用 provider key 直接外发（provider 调用只在服务层）；
  - Agent 只能发起 `start_stage`、读状态、给出建议；所有 `HUMAN_ONLY` 永远拒绝。
- **备选/降级：受限子进程 harness**（`agent_drive.py` 风格，命名 step 表 + `process_utils` 隐藏窗口 + 固定 argv/服务调用）；在宿主缺 SDK/需离线时可用。
- **不推荐 MVP 内嵌 Codex/OpenCode**：它们作为**外部驱动**，通过 MCP 接同一服务层即可；`openai/codex` Apache-2.0 与 `anomalyco/opencode` MIT 的事实只用于协议兼容评估，不在本阶段 vendoring。

### 5.8 与上游 Easel 的关系（不改源码、不引 AGPL）

- **不改**：`.runtime/easel-v030/`（FROZEN）、`web/app.py`、`easel/cli.py`、`host.py` guard 语义、pin/lock。
- **可 ADAPTER 调用**：`skills/builtin/auto-short-video/scripts/assemble.py`（经 `scripts/assemble_easel.py`）；仅通过已审白名单路径。`video-production` SDK 的**检查算法思想**可自研复刻（check_dup/check_transitions/check_timeline/check_layout/check_frames/check_audio/check_sync 的指标），**不复制上游源码到本仓**（规则 6）；也不引入其 Remotion 写码管线作为整片合成器。
- **明确排除**：`skills/builtin/gzh-design/LICENSE`（AGPL）；不引入 `gzh-design` 任何文件/资源；不复制 `OpenMontage`/`MoneyPrinterV2`/`short-video-factory`（AGPL-3.0）或 ComfyUI（GPL-3.0）源码。
- **上游 `.env` 不进入工作台**：工作台不 import 上游 `web/app.py`；上游若有 agent/gateway/publish 路由，保持不接入。

### 5.9 MVP 非目标（明确不做）

- 不引入 Temporal / LangGraph / Hatchet / 自研持久化工作流引擎（服务层 + 现有回执/锁足够；LangGraph MIT 47,062★ 与 Hatchet/Temporal 均不引入）；
- 不做多用户 RBAC、账号体系、团队协作（单本地用户 + 双 token）；
- 不做自动发布（`MANUAL_ONLY` 永远成立；平台适配器只校验/描述）；
- 不 fork/不改上游 Easel；不新增整集合成器；
- 不做 HyperFrames 整片/整片 Remotion 评估（留 #464）；
- 不在 MVP 采用 `@remotion/player`（非 MIT）、不引入 React 前端构建；
- 不做自动签字/自动 `production_ready`；不自动联网、不自动付费；
- 不做“全屏可视化时间轴编辑器”（先做低成本表单 + HTML5 预览；逐镜批准优先）。

---

## 6. GitHub 选型填充总表（许可、star、活跃度、接入方式）

> 数据日期 2026-12-31（`api.github.com`）；`★` 为官方元数据值，`—` 表示未核实。许可证标记以 GitHub API 为准：**AGPL/GPL 只借鉴 schema 思想与算法思路，绝不复制源码**；MIT/Apache-2.0/BSD 可代码级复用但需 pin 与许可记录。

| 阶段/用途 | 首选（许可 / ★ / 活跃度） | 借鉴不复制（禁代码级） | 接入方式 / 版本 pin | 备注 |
|---|---|---|---|---|
| 词级时间戳 / retime | **whisperX**（BSD-2-Clause，27,313★，pushed 2026-12-24）或 **faster-whisper**（MIT，27,983★，pushed 2026-12-21） | FunClip（MIT 6,752★，可代码级但需模型） | 本地离线运行；先评估是否必须词级；模型下载需单独审批；MVP 可先 sentence-level，词级列为可选适配器 | 仓库已有 `asr_local.py`（whisper.cpp 1.9.6）作 detector；不要另起一套替换它 |
| 本地离线 ASR 检测 | **仓内 `asr_local`（whisper.cpp 1.9.6 + ggml-small.bin）**（已有 pin） | faster-whisper/whisperX 作为备选评估 | 只读本地清单 `runtime/local-asr/runtime.json`；不联网不上传 | 用户提到的 faster-whisper 是候选，不是必须；先复用现有代码避免新增依赖 |
| 计划 / EDL 契约 | **自有 JSON Schema**：`scene-plan/v1`、`edit_decisions`、`timeline-ir/v1`（参照 OpenMontage 架构，**不引代码**） | OpenMontage（AGPL-3.0，92,199★，pushed 2026-12-28）的 `scene_plan` / `edit_decisions` / `asset_manifest` 字段思想 | 纯数据文件；对外交换未来可用 OTIO（Apache-2.0，2,198★，pushed 2026-12-18） | OTIO 仅留作外部交换，不作内部依赖；不复制 AGPL schema 文件（自写字段与文档） |
| L1 数据/比较/标注/代码镜头 | **Remotion 4.0.551**（自定义许可，82,709★，pushed 2026-12-31；个人/≤3 人免费；不转售派生；`@remotion/player` 同许可非 MIT） | — | `scripts/animation_render.py` → `extensions/animation-remotion`；`npx` 只在适配器内；必须 `render_plan` | 模板表 `annotation/comparison/rag_flow/recording_mark/title_card/technical_3d_explainer`；禁止宿主 `npx remotion render` |
| L1 HTML/文字动效镜头（未来） | **HyperFrames**（Apache-2.0，117,434★，pushed 2026-12-31；npm latest 0.10.84，需 Node ≥22.19） | — | **MVP 只导入 0.8.222**（`hyperframes_import.py`）；若升级受控 L1：单 pin 0.10.x + `chrome-headless-shell` pin + 适配器 + render_plan + 16MB/10k mounts 检查 + Apache-2.0 记录（待 ADR，不入 MVP） | 三条旧版本线 `0.8.33/0.8.222/0.10.46` 不可并存于生产；先记录后收敛 |
| L1 数学/公式 | **Manim 0.22.1**（现有 lock，隔离 venv） | — | `scripts/manim_render.py`；仅 math/attention；`definition_source` 绑定可信源 | venv 绝对路径可移植性缺口记入 lock |
| L1 编辑器导出导入 | **Motion Canvas 3.17.2**（MIT，21,855★，pushed 2026-07-02） | — | `scripts/motion_canvas_adapter.py`；`EDITOR_EXPORT_REQUIRED`；不 headless | `extensions/motion-canvas` 无 `src/`；冻结 |
| L1 动画/剪辑参考（不接管线） | — | **video-use**（MIT 32,938★，2026-10-08）的 EDL 文本契约思想；**openmotion**（Apache-2.0 21,849★）的 Motion.md 拆解思路；**diffusionstudio/editor**（MPL-2.0 3,728★）的 CLI 形态参考 | 不引入为依赖；仅作为设计参考 | video-use 需 ElevenLabs key；openmotion 非结构化 JSON 未核实 |
| 屏幕演示录制 | **aidemo**（MIT，48★，pushed 2026-12-29）小项目候选；优先复用现有 capture-plan 机制 | — | 若采用：`aidemo record/voice/captions/compose/render` 只在隔离任务目录；需本机 Chrome；不适配则不用 | 小项目风险高；先作为 spike，不进入 MVP 主链 |
| L2 整集合成 | **Easel v0.3.0 @ bb3c8ff**（Apache-2.0，5,699★，pushed 2026-12-21，FROZEN） | — | `scripts/assemble_easel.py`（ADAPTER）；上游 `auto-short-video/scripts/assemble.py` | 唯一 L2；不评估 Remotion/HyperFrames 整片（#464） |
| L1.5 adapter plate 预合成 | **自研 ffmpeg filter_complex**（`shot_precompose.py`） | 参考 R5/R1 的检查算法思想（Easel `video-production` 的 `check_dup`/`check_transitions`/`check_timeline`/`check_layout`；**不复制源码**） | 现有 ffmpeg 工具链；无新依赖 | 关键巧思，见 §4.4；输出派生 plate，不是整集合成器 |
| 预览播放器 | **HTML5 `<video>`**（浏览器原生，无依赖） | `@remotion/player`（**非 MIT**，仅未来评估）；Revideo（MIT 4,322★，R1 核实） | 工作台页面本地播放 MP4/PNG 序列；animatic 用服务端低清 MP4 | MVP 不引入 `@remotion/player`；许可为 Remotion License |
| 工作台 Web/API | **FastAPI + uvicorn + pydantic**（本机 host 依赖清单已有；不引上游 app） | 上游 Easel `web/app.py` 不复用（`.env` 继承风险） | 新建 `src/contentops/workbench/`；`scripts/workbench.py serve`；依赖走可选 extra | `sse_starlette` 不必需；用 `StreamingResponse` |
| 工作台 Agent | **anthropics/claude-agent-sdk-python**（MIT，8,927★，latest v0.2.205，pushed 2026-12-28） | opencode（MIT，238,199★）/ codex（Apache-2.0，140,811★）仅作外部驱动 | 进程内 MCP + 工具白名单 + env 白名单 + 预算租约；默认关闭 | 不引入 LangGraph（MIT 47,062★）等 |
| MCP 协议层 | **modelcontextprotocol/python-sdk**（MIT，25,347★，pushed 2026-12-23） | — | stdio MCP server；工具 schema 与 REST 共用；`latest_release: null` → pin 评审后 tag/commit | 不注册 HUMAN_ONLY 工具 |
| 一键短视频对照（不采用为主链） | MoneyPrinterTurbo（MIT，151,603★，2026-12-30）——只作反面对照 | MoneyPrinterV2（AGPL-3.0，32,807★）、short-video-factory（AGPL-3.0，6,586★）、ShortGPT（MIT 8,314★，2025-02 停更） | **不接入**；可用自写脚本文档记录“音频先行无分镜层”的反面证据 | 不复制任何 AGPL 代码；不因 MIT 就照搬其流程 |
| 生成式素材/节点图 | — | **ComfyUI**（GPL-3.0，154,086★，v0.50.0）只借鉴节点图/`/prompt` 思路；MoneyPrinterPlus（GPL-3.0，7,494★）不采用 | 不接入工作台主链 | GPL/AGPL 均不复制源码 |
| 参考复刻 / 多题材 | 现有 #557 分支模块 + `FireRed-OpenStoryline`（Apache-2.0 3,875★，2026-07-31）仅参考 | Toonflow-app（MIT 26,003★，README 未核实）、Jellyfish（Apache-2.0 7,845★，仅元数据）、waoowaoo（NOASSERTION） | 不新增依赖；#557 接入 V2/V4 | `Jellyfish`/`Toonflow-app` 未读源码 → 不评 |
| 音视频分析/编码 | 现有 ffmpeg/ffprobe；moviepy（MIT，15,475★，2026-08-26）仅备选 | — | 不新增 Python 依赖；ffmpeg filter_complex 足够 | 不用 moviepy 重写现有工具链 |
| 外部驱动 Agent | Claude Code / Codex / OpenCode（现有） | — | 通过 MCP + CLI 薄壳连同一服务层；不允许直接调引擎 | 不写入宿主全局 skill |

**许可证红线复述**：`OpenMontage`、`MoneyPrinterV2`、`short-video-factory` 为 **AGPL-3.0**；`ComfyUI`、`MoneyPrinterPlus` 为 **GPL-3.0**；`@remotion/player` 与 Remotion 为**自定义两档许可（不是 MIT）**；`waoowaoo`/`Popost` 为 `NOASSERTION`；`diffusionstudio/editor` 为 `MPL-2.0`。任何代码级复用必须逐项记录 license 文件、版本、是否修改；AGPL/GPL 仅允许“读公开 schema/思路后自写实现”，不复制源码/模板/资源文件。

---

## 7. 变更回流清单（ADR 与 Issue 更新计划）

### 7.1 ADR 编号实测结果

已检查 `docs/adr/`：

- 当前**落盘最大编号**：`ADR-023-compositor-policy.md`（Draft，评估计划 only）。
- 存在历史**重号**：`ADR-007-m5-evidence-production-chain.md` 与 `ADR-007-minimax-speech-transport.md`；`ADR-012-convergence-decisions.md` 与 `ADR-012-convergence-decisions.zh-CN.md`（后者是镜像，不是第二条记录）。
- `docs/PRD-EASEL-V030-FOUNDATION.md` §17.1 另有**未签的拟议编号** ADR-023 / ADR-024 / ADR-025（其中拟议 ADR-023 已被实际 `ADR-023-compositor-policy.md` 占用；`ADR-023` 头部已记录碰撞）。PRD 自己说“只提议，不代签”。

**结论**：为避免与实际 ADR-023 及 PRD 草案 ADR-024/025 碰撞，本方案新 ADR **从 ADR-026 起**（若 Founder 决定把 PRD 的 024/025 标记为作废/未采纳，可改用 024/025；但需先补编号碰撞说明）。以下编号均为“拟新增，待确认”。

### 7.2 拟新增 ADR（Draft 提案，不代签）

| 编号（拟） | 标题 | 内容 | 关系 |
|---|---|---|---|
| **ADR-026** | Video production line v2: scene plan, Timeline IR, render plan, adapter plate pre-compose | §3 阶段图 v2；`contentops.scene-plan/v1`、`edit_decisions`、`timeline-ir/v1`、`render-plan/v1`；`copy-lock/v2`；adapter 预合成；防绕过三防线 | 补充 ADR-007；部分细化 ADR-023（不改变“Easel 唯一 L2”） |
| **ADR-027** | ASR verification channels and staged production gates | `asr-verification/v1` 三通道（`LOCAL_OFFLINE_PASS`/`HUMAN_LISTENING_SIGNED`/`ONLINE_DETECTOR_PASS`）；`asr_verification_policy`；`runtime_readiness` 不再无条件 `ONLINE_ASR_BLOCKED`；8 门禁分阶段触发 | 修订 ADR-021 的“一次性 preflight/7 门禁”表述；保持 #320 在线外发授权不变 |
| **ADR-028** | Three-driver ContentOps workbench (independent app + service layer + MCP) | Option B：独立 FastAPI 工作台、服务层模型、REST/SSE、MCP、Agent 内核、权限枚举、租约、Origin/CSRF、人审隔离；不动上游 host | 澄清 ADR-016 D2（host 只读不变）、ADR-022 D3（离线 API 不改）、ADR-017 D2（服务步骤表） |
| **ADR-029** | Quality standard correction: evidence ratio and visual rhythm | 70% 与 3–8s 的来源核验、配置化规则、`QUALITY-STANDARD.md` + zh-CN + doc-freshness 同步；account DNA `evidence_mode` / `asset_policy`；景别递进 + 最大静止时长检查 | 待 Founder Q7 批准后才改 canonical docs；不得 Agent 自行降质 |

### 7.3 需修订 ADR（拟修订，待确认）

| ADR | 修订点 | 具体 |
|---|---|---|
| **ADR-007**（M5 evidence chain） | stage 顺序对齐 | 实际 `build_locked` 序与 ADR 记录不一致（R4 §4.1 第 6 项）：`preflight → bundle → sources → media_use → bgm_library → claims → assets → script → narration → … → motion → subtitles → storyboard → avatar → compose/QC/visual_qc/review`；ADR 应记录实际序列并引用 v2 阶段映射（旧 M5 保留，不作为 v2 权威） |
| **ADR-016** | D2 只读宿主边界澄清 | 不修改 `host.py`/上游 guard；新工作台是**独立应用**，不通过 host 写；D6 依赖审批仍适用（新工作台依赖单独记录） |
| **ADR-017** | D2 固定 argv 表 → 服务可调用步骤表 | driver `produce-video` 改为 `make_content run` 或服务层 callable；保留“Agent 不拼命令字符串/不拿 shell”；新增 `produce-video-preview`（只写 preview）；D3 权限表加 `SPEND_REQUEST`（若工作台统一） |
| **ADR-021** | 7→8 门禁口径 + 分阶段触发 | 明确 `GATES` 8 项与顺序（`production_gates.py:56-65`），`precopy_research` 入列；`check()` 汇总只读，`run` 按阶段 `require(stage=...)`；`ONLINE_ASR_BLOCKED` 改为策略化 `ONLINE_ASR_NOT_AUTHORIZED`/本地通道 |
| **ADR-022** | D3/D4 关系澄清 | 保留 `--offline-tasks-only` 现有语义；它是独立面板先例而非新工作台；不把新工作台说成“升级同一 API”；D4“无 OS 隔离不跑真实 Agent”继续绑定新 `agent_run` |
| **ADR-023** | D1/D2 边界补丁 | 不改变“Easel 唯一合成器”“不建 `engine_registry`/`compositor.py`”；明确 **adapter plate pre-compose 是 L2 内部适配步骤**，不构成新合成器；HyperFrames 仍只导入；#464 仍是唯一整片合成器裁决点 |
| **ADR-005** | 审批粒度 | 补充 copy / storyboard / animatic 逐镜 / final 四级审批与 `edit_digest` 失效规则；明确自动 QC 永不改 `production_ready` |

### 7.4 文档同步（Tier-1 双语与 freshness）

修改 `docs/QUALITY-STANDARD.md`（及 `docs/QUALITY-STANDARD.zh-CN.md` 镜像）必须同 PR 更新；`config/docs/doc-freshness.json` 登记日期按规则 10 更新；`docs/CURRENT-STATE.md`、`docs/DEVELOPMENT-STANDARD.md`、`docs/MOTION-WORKFLOW-SPEC.md`（+ zh-CN）、`docs/MOTION-AUTHORING-HYPERFRAMES.md`、`docs/ASR-BACKCHECK.md`、`docs/PRD-EASEL-V030-FOUNDATION.md`（§17 编号碰撞说明）同步；`scripts/check_i18n.py`、`check_doc_freshness.py`、`dev_check.py` 跑完整 gate 一次（PR 准备时）。

### 7.5 GitHub Issue 处置计划（不重复开已有缺口票）

| Issue / PR | 处置建议（拟） |
|---|---|
| **#320**（在线语音回检授权） | 保持 OPEN；本报告 §3.4 作为其“本地/人审合法通道”设计输入；请在其下确认 `asr-verification/v1` schema 与策略枚举；不新开 ASR 票。 |
| **#253**（统一生产/交付门禁） | 保持 OPEN，作为门禁唯一权威票；新增 AC：账号项目 `make_content run --mode STRICT` 可到达 producer（本地 ASR/人审策略下）；driver 迁移到 `make_content run`；保留 `tests/test_m5_asr_boundary.py` 不变。 |
| **#464**（compositor 决策） | 保持 OPEN；本报告 §4.4 作为输入证据：Easel 唯一 L2 + adapter plate pre-compose 不构成第二合成器；HyperFrames 仍只导入；Remotion/HyperFrames 整片评估仍 `NOT_RUN`。不在本票前新增 `engine_registry/engine_router/compositor.py/render_hyperframes.py`。 |
| **#550**（AI 味/翻页感） | 核心 OPEN；把 §2.2 的硬编码证据挂入；新增两个纵向切片：多 placement weights 的 authoring 路径（V4/V8）、transition/多镜 clip 连续性（V8/V10）；与 #552 的 Motion.md 成本测量合并执行环境。 |
| **#556**（D01–D10 + MB 复核） | 保留整改清单；D01/D06/D07/D09 对应 `image_motion=static`/`pad_mode=trim`/SAPI/0.28s/无 BGM；MB-06 → #464，MB-08 → #291/#320。 |
| **#561**（E/Q 两轴计分卡） | 保留；把 §2.2 的默认镜头模型作为 E10 根因证据；E11 接工作台成片/预览视图；E12 保留；不把 WARN 当 PASS。 |
| **#554**（acquisition 阶段） | 保留 `ready-for-agent`；V2/V7 直接用它的 `material_plan_required`/`stage_material_plan` 等；不另开 acquisition 票；补齐 `stock_media.py` 无 CLI 入口缺口。 |
| **#555**（来源策略 D-1..D-6） | Owner 决策票；D-5 BGM/SFX 与本报告 V11 混音事实一起呈交；不新开。 |
| **#557**（参考复刻闭环） | 保留；接入 V4/V2，明确“参考≠证据”；不产合成器、不阻塞 #464。 |
| **#311**（指定重渲绕过缓存） | 保留；本方案把“只重渲目标镜头 L1/plate”作为验收；整片 Easel 重拼限制写入文档并接受（不伪称局部整片合成）。 |
| **#319**（保留上一受审成片） | 保留；`m5_transaction` + attempt identity 已是实现；plate 预合成候选也复用该协议；真实生产仍 `NOT_RUN`。 |
| **#173**（Easel v0.3.0 workbench & handoff） | 保持 OPEN（#532 已交付离线 handoff/GHZ 排除审计；live workbench 仍 `NOT_RUN`）；本方案的独立 ContentOps 工作台不等于“采纳 Easel workbench”，请在其下注明关系，不关闭不取代。 |
| **#251**（VNext epic） | 保留为总 epic；本方案 §10 新票以子票挂 #251；把“视频线入口死锁”与“三驱动工作台决策”追加到 epic body/评论；不创建第二 tracker。 |
| **#290**（M3 质量缺口总索引，补抓） | 保留；其子项 #291/#292/#293/#294/#295 不合并；把 V4/V8/V9 与语义分镜/双语字幕关联。 |
| **#291**（中文 AI 纠音） | 保留；V5 读音覆盖/具名听审与其衔接；与 #320 一起决定语音路线。 |
| **#292**（按题材选择动效机制） | 保留；把引擎四层矩阵与 shot compatibility 作为输入；不重复开“引擎路由”票。 |
| **#293**（创作 Skill 真实产物） | 保留；本方案只改仓库内 skill-registry 标记（AUTHORING_ONLY），不改宿主全局 skill；其真实宿主验收继续 `NOT_RUN`。 |
| **#294**（成片质量闸） | 保留；V12/V13 与其质量门对接；把 `static/pad_mode` 证据补入。 |
| **#295**（跨题材复跑） | 保留；V1 的 Grill Me P0 与 V13 四种状态（局部样片/可审成片/真实平台/已发布）沿用其边界；不新开复跑票。 |
| **#437**（BGM 库） | 保留；`config/media/bgm-library.json` 已有元数据但本机音频目录不存在（#556 D09）→ V11 BGM ducking 的实跑仍 `NOT_RUN`，挂入素材清单。 |
| **#552**（Motion.md 成本） | 保留；V8/V9 的 Motion.md/设计表返工成本可由其测量；不新开重复研究票。 |
| **#199**（双账号原生视频验收） | 保留为验收票；不把机制缺口塞入；引用 #554/#555/#556。 |
| **PR #423** | 保持 Draft 不合并；按切片已并入 main（#511/#512/#514/#516 的 423-B1..B4）；在 #199/#554/#253 留指向，关闭或标注 superseded（具体由维护者操作），**不要复用 conflicting draft 当权威**。 |
| **#293 / #295 / #552 等补抓结果** | 已由 `.scratch/pipeline-research/github-issues-missing-refetch.txt` 验证；R4 的“数据缺失”标注应更新为“已补抓”，但本报告不声称完成了对所有历史评论的逐条核对。 |

---

## 8. Spec 草案（按 `to-spec` 模板）

> 状态：DRAFT，待 Founder 确认。Spec 不是实现；所有验收需真实测试/回执，未实跑标 `NOT_RUN`。

### 8.1 Problem Statement

ContentOps 的视频生产链存在五类结构性问题，导致“正式入口不可达、成片翻页感、引擎各自为政、工作台只有壳、启发式当硬规则”：

- **入口死锁**：`make_content run --mode STRICT` 对标准账号项目因 `ONLINE_ASR_BLOCKED` 恒 exit 4；`driver` 也指向死路。团队只能从 `--diagnostic`/`m5_production.py` 旁路出片，绕开正式治理。
- **镜头模型错误**：默认“一句旁白一张静帧、`motion=static`、无转场”，Easel 只能拼接固定槽位，结果翻页感可复现。
- **引擎层级错配**：Remotion/HyperFrames/Huashu/Manim 被当成整片引擎；宿主 skills 直接教 Agent 运行 `npx ... render`，绕开 `preflight`、`render_plan`、权利、QC、回执。
- **工作台缺失**：`offline_task.py` 只写草稿，`host.py` 只读，driver 固定 argv；没有一个统一的 Job/Stage/Artifact/Approval 状态机给三种驱动共享。
- **规则失真**：`QUALITY-STANDARD.md:137` 的 70% 真实素材硬规则与“每 3–8 秒变化”没有平台官方依据，可能与题材/账号定位冲突。

### 8.2 Solution

1. 引入 `contentops.video-pipeline/v2`：`evidence/feasibility → copy+claim lock → scene_plan → voice(+local offline ASR/human listening) → retime → asset acquisition → edit_decisions(Timeline IR) → animatic(逐镜) → L1 逐镜渲染 + adapter plate 预合成 → Easel L2 合成 → QC → 成片人审 → 多平台交付`。
2. 新增 `contentops.asr-verification/v1` 与 `asr_verification_policy`：`LOCAL_OFFLINE_PASS | HUMAN_LISTENING_SIGNED | ONLINE_DETECTOR_PASS`；在线外发继续受 #320 授权约束；`runtime_readiness` 不再无条件阻断。
3. 把 `copy_review` 改为 `copy-lock/v2`：只锁文本/claim/intent，素材/分镜/转场变更不推翻 copy 批准；claim 变更仍同时失效证据链。
4. 建立四层引擎模型与 `Timeline IR` + `render_plan`：Easel 唯一 L2；L1 受 `render_plan` 锁定；adapter plate 预合成解决转场/叠层/J-L cut/PiP；三道防线阻止绕过。
5. 新建独立 `contentops.workbench`：服务层（Job/StageRun/Artifact/Approval/Lease）+ REST/SSE + MCP + HTML5 Web UI + 可选 Claude Agent SDK 内核；MCP 永不注册 `HUMAN_ONLY`；`human-review.json` 只能由 `HUMAN_SESSION` 写。
6. 把 70%/3–8 秒规则改为“账号 DNA evidence_mode + 题材 asset_policy 配置 + 景别递进/最大静止时长检查”（需 Founder 批准 ADR-029，不擅自改 canonical 文档）。
7. 采用 expand–contract：旧 M5/v1 与 v2 并存，默认旧行为不变；v2 通过开关/新字段启用；contract 阶段再切默认并同步测试与文档。

### 8.3 User Stories（≥15；含异常）

1. 作为总监，我能在看板看到每个阶段的状态、当前 run、阻塞原因和回执，不需要翻文件系统（US-01）。
2. 作为 Founder，我能对账号项目运行 `make_content run --mode STRICT`，在 `asr_verification_policy=local-offline` 且本地检测器可用时到达 producer，不再因 `ONLINE_ASR_BLOCKED` 恒 exit 4（US-02）。
3. 作为 Founder，如果我把策略设为 `online-only` 且没有有效授权，系统仍拒绝并提示 `ONLINE_ASR_NOT_AUTHORIZED`，不会外发音频（US-03）。
4. 作为具名审听人，我可以签署 `receipts/asr-listening.json`（绑定 `audio_sha256`），使 `asr-verification` 记 `HUMAN_LISTENING_SIGNED`，但 `detector.status` 仍如实显示 `NOT_RUN/FAIL`，不冒充 PASS（US-04）。
5. 作为作者，我修改一句旁白或一个 claim 后，旧 `copy_review` 变 `STALE`，必须重新签署；我只换某镜头的素材/转场时，copy 批准保持 `CURRENT`（US-05）。
6. 作为审稿人，我能看到改 claim 后 `evidence_links` 与 `copy_review` 同时失效，不能继承旧签名（US-06）。
7. 作为导演，我能在配音之前看到并批准 `scene_plan`（镜头类型、来源、意图时长、景别递进、转场意图），不必等成片（US-07）。
8. 异常：某镜头要求的真实录屏权利不明或被拒，系统在 V2/V7 阻塞并给出可替代来源；资产不得被静默替换为 AI 生成图（US-08）。
9. 异常：某句多音字读错，我只修改该句读音/重新合成该句，`copy_review` 不因非文本改动失效，但该句 ASR 验证/听审需重新确认（US-09）。
10. 作为剪辑者，我能在 `edit_decisions` 中表达切点、转场、叠层、画中画、J/L cut、SFX、BGM ducking、字幕分层，且渲染前被 `render_plan` 锁定（US-10）。
11. 作为审片人，我在 animatic 查看静帧/低清预览，逐镜批准/驳回；驳回只重做该镜，其他镜头不被无谓重渲（US-11）。
12. 异常：preflight 之后某个输入（脚本/素材/决策/DNA）被修改，下一次适配器/合成调用拒绝并报 `RENDER_PLAN_STALE`，不会产出错片（US-12）。
13. 异常：某镜 L1 渲染失败，旧候选/旧成片保留，只重试该镜或返回明确 `BLOCKED`；不静默 fallback 到其他引擎（US-13）。
14. 异常：工作台 Agent 尝试调用签署/审批接口（伪造 `human-review.json`），服务返回 `HUMAN_ONLY` 拒绝且不写文件（US-14）。
15. 异常：浏览器从其他 Origin 跨站 POST 审批/修改接口，服务因 Origin/CSRF 校验拒绝（US-15）。
16. 异常：两个 coding agent 同时请求渲染同一镜头，租约只授予一个，另一个收到 `LEASE_HELD`，不会互相覆盖候选（US-16）。
17. 作为任何驱动，MCP/CLI/Web 对同一项目显示同一状态，并可通过同一套阶段/回执完成“查看→运行→读回执”（US-17）。
18. 异常：Agent 裸跑 `animation_render.py --standalone-preview`，输出只能落在预览目录，不写 `final/`、不登记资产、不被 QC 当作成片（US-18）。
19. 作为 Founder，我能在成片页看到 E/Q 双轴记分卡、ASR 验证方式、AI 声明清单，并以具名 `HUMAN_SESSION` 签署成片；自动 QC 永不能改 `production_ready`（US-19）。
20. 作为发布操作者，我能得到多平台派生包与 AI 披露判定（YouTube AI use / 中国《标识办法》显式+隐式标识提示/保留元数据），但系统不自动发布（US-20）。
21. 异常：工作台内 Agent 的外部模型调用超预算或无租约，服务拒绝（`BUDGET_EXCEEDED`/`LEASE_REQUIRED`），不扣费不重试（US-21）。
22. 异常：没有任何 `render_plan` 却尝试正式渲染，适配器返回 `RENDER_PLAN_REQUIRED` 并只允许 preview 路径（US-22）。

### 8.4 Non-goals（本案不解决）

- 不引入 Temporal/LangGraph/Hatchet；不建通用 DAG 工作流引擎。
- 不做多用户/租户/RBAC；不做远程访问。
- 不自动发布到任何平台；不做自动评论/互动。
- 不改上游 Easel 源码、不升级 pin、不 fork；不引入 `gzh-design`（AGPL）。
- 不在本 Spec 中授权 Remotion/HyperFrames 整片合成器（留给 #464）。
- 不在 MVP 采用 `@remotion/player`（非 MIT）。
- 不自动下载模型/浏览器/依赖；不自动联网/付费。
- 不修改宿主全局 skill；只改仓库内规则/脚本。
- 不声称 70%/3–8 秒是平台官方规则；不擅自降低 `QUALITY-STANDARD`。

### 8.5 Testing Seams（测试接缝）

**主接缝：工作台任务服务层 API（`src/contentops/workbench/service.py` + `api.py` 的同一组服务函数）**。

理由：

- 它是三种驱动（Web/Agent/MCP/CLI）唯一的共同入口；把测试放在服务层能同时覆盖授权、状态机、租约、回执、审批失效，不需要分别测 UI 和 MCP 工具（MCP 只是 schema 映射）。
- 服务层是“可注入依赖”的纯边界：渲染/音频/LLM 可以用 fake 实现（`NOT_LIVE`）或真实适配器；不依赖浏览器/模型即可测失败与并发。
- 回执（receipts）是外部可观察输出，适合现有仓库 `tests/` 的“命令/回执驱动”风格；同时可让 HTTP 层用 FastAPI TestClient 做薄测试（Origin/CSRF/HUMAN_ONLY 拒绝）。

**次级接缝（现有）**：

- `production_gates.check/require`（8 门禁与策略）；`m5_asr_gate`/`asr_local`（本地检测器）；`motion_backend.resolve/load_preflight`；`m5_transaction`/`m5_compose_stage`（候选/身份）；`copy_review`/`ClaimLedger`；`shot_precompose.build_precompose_plan`（纯函数）；`render_plan` validator；`driver` step 表。

### 8.6 Testing Decisions（映射真实 `tests/test_*.py` 套件）

| 行为 | 套件 | 接缝 / 说明 |
|---|---|---|
| account 项目本地 ASR 策略不再恒阻断；online-only 无授权仍阻断；answer 写策略；旧项目兼容 | `tests/test_production_gates.py`（改造 `:211-220` 对应测试） | `production_gates.check/answer`；这是唯一被正式修订的既有契约，需 Founder Q1/Q2 批准 |
| ASR 回执 schema、三方法、detector 不冒充、sha 绑定、STALE | 新增 `tests/test_asr_verification.py`，并把 `tests/test_m5_asr_gate.py` 继续作为 account-bound gate 回归；`tests/test_m5_asr_boundary.py` **不动** | 新模块 `asr_verification`；必须把新套件加入 `config/ci/test-suites.json` 并本地实跑 |
| copy lock v2 指纹不被 asset/分镜污染、claim 变化双失效 | `tests/test_m5_evidence.py`、`tests/test_brief_to_m5.py`、新增 `tests/test_copy_lock_v2.py`（或复用 `test_m5_*` 现有 copy_review 测试） | `copy_review` + `ClaimLedger`；改动 claim 的断言必须是红转绿 |
| scene_plan → storyboard v2 投影、motion/transition 默认不再静态 | `tests/test_m5_motion_integration.py`、`tests/test_animation_backend.py`（先确认登记）、新增 `tests/test_scene_plan_v2.py` | `m5_storyboard_stage`/`storyboard_adapter`；旧 storyboard 快照回归保持 |
| Timeline IR / render_plan / 过期拒绝 / hybrid 限制 / 缺失绑定 | 新增 `tests/test_render_plan.py`、扩展 `tests/test_m5_motion_integration.py` | `timeline-ir` schema + `render_plan` validator；`motion_backend.load_preflight_backend` |
| adapter plate 预合成：transition 时长守恒、J/L cut premix、叠层、只重渲目标 plate、失败保留旧候选 | 新增 `tests/test_shot_precompose.py`；`tests/test_m5_compose_recovery.py` | `build_precompose_plan` 纯函数 + fake ffmpeg；`assemble_easel` 调用的 storyboard 投影断言 |
| driver `produce-video` 走 `make_content run` / preview 步 / 禁止 argv 字符串 | `tests/test_agent_driver.py` | `driver._steps` + `_assert_allowed`；保留 forbidden token 断言 |
| 工作台服务层状态机、审批失效、租约并发、HUMAN_ONLY、Origin/CSRF | 新增 `tests/test_workbench_api.py`、`tests/test_workbench_service.py`；MCP 映射 `tests/test_workbench_mcp.py` | 主接缝；TestClient + fake adapters；并发用线程/进程锁 |
| MCP 不暴露 HUMAN_ONLY / 工具 schema 与 REST 一致 | `tests/test_workbench_mcp.py` | 检查 `list_tools()` 不含 `approve_*`；调用返回拒绝 |
| 引擎调用禁令、裸脚本 preview 路径、孤儿 MP4 检测 | 新增 `tests/test_engine_invocation.py`；`tests/test_repo_policy` 相关（现有 `check_repo_policy` 测试） | `check_engine_invocation.py` + adapter 单测；注册进 `test-suites.json` |
| 现有 HOST guard/离线面板不回归 | `tests/test_easel_host_guard.py`、`tests/test_easel_offline_task.py`、`tests/test_easel_workbench_overlay.py` | 新工作台不 import 上游；这些测试保持不动 |
| BGM/SFX 缺失诚实 NOT_RUN；QC/人审不自动通过 | `tests/test_m5_evidence.py`、`tests/test_qc_verdict.py`（确认登记） | 不伪造实跑 |

> 所有新套件必须注册到 `config/ci/test-suites.json` 并能 `python tests/<suite>.py` 实际跑过（规则 §9）；未运行标 `NOT_RUN`。`python scripts/dev_check.py` 完整 gate 在 PR 准备时运行一次；新增策略检查会改 dev_check 检查数（现 13），需同步文档/freshness 与相关测试。

### 8.7 Out of Scope

- #464 的 Remotion/HyperFrames 整片合成对照与最终 compositor ADR 结论（只在 #464 裁决）。
- HyperFrames 受控 L1 的具体实现（不在 MVP；需单独 ADR/pin/安装审批）。
- 文件系统级 OS 沙箱、容器/VM 隔离（ADR-022 D4 继续要求；本 Spec 仅做进程内工具白名单与 env 白名单）。
- 真实平台发布/上传/账号登录/指标采集（全程 `MANUAL_ONLY`）。
- 70%/3–8s canonical 文档修改（在 ADR-029 经 Founder 批准后由独立变更实施）。
- 词级 retime 的必需性证明（可选评估；MVP 先保留句级对齐）。
- UI 全功能可视化时间轴编辑器/拖拽剪辑（后续波次）。

---

## 9. Founder 拍板清单（Grilling 格式 · 8 题）

> 每题 `回答 yes = 接受推荐答案`。这是本次唯一需要 Founder 拍板的清单；拍板后再开子票、写 ADR、改 canonical 文档。

### Q1. 是否接受：**在不放松 #320 在线外发/费用授权的前提下，把“本地离线 ASR（复用仓内 whisper.cpp 1.9.6，或经评估的 faster-whisper MIT）+ 具名人工听审签名”定为账号项目的合法正式通道，在线 ASR 仅作为需要单独授权的可选路径？**

- **背景与证据**：`production_gates.py:643-649` 只要 `account_slug` 就 `ONLINE_ASR_BLOCKED`；`tests/test_production_gates.py:211-220` 把它锁死；`make_content.py:305-306` 因此 exit 4；`driver.py:141-155` 指向 `produce_video.py:1128-1136` 死路。另一方面，仓库已有 `asr_local.py`（whisper.cpp 1.9.6，本地只检测，不联网）和 `asr_backcheck.py`，但从未被接入 `asr-verification` 合法通道。#320 的“在线外发授权”边界（`test_m5_asr_boundary.py` 27/27、`test_m5_asr_gate.py`）**必须保留**，不能被本案削弱。
- **推荐答案**：**yes**。采用 `contentops.asr-verification/v1`，方法枚举 `LOCAL_OFFLINE_PASS | HUMAN_LISTENING_SIGNED | ONLINE_DETECTOR_PASS`；`LOCAL_OFFLINE_PASS` 需本地 detector 真实比对通过；`HUMAN_LISTENING_SIGNED` 记录具名审听人与 `audio_sha256`，且 `detector.status` 如实保留（不冒充 PASS）；`ONLINE_DETECTOR_PASS` 仅在有效 egress grant 下。`runtime_readiness` 按 `asr_verification_policy` 决策，不再无条件阻断；`production_ready` 仍 false。
  - **默认策略（主控按本机实测修正）**：新项目 `answer` 默认写 **`human-listening`**（本机当前无 `.runtime/local-asr/` 二进制/模型，此策略立即可用：preflight 放行，M5 在配音后暂停等待具名听审签名再继续合成）；若 Founder 授权安装并实测本地 whisper.cpp，可在 `answer` 显式选 `local-offline`（配音后自动本地比对通过即可，无需逐片人耳听审中间停）。策略间禁止静默回退。
- **备选与代价**：
  - B：保留阻断，另开“本地离线生产入口”，与 `make_content` 平行——会造成第二条正式入口，违背 ADR-021 的“one stable CLI”，且 Agent 仍会混淆。
  - C：撤掉 account 门禁对 `account_slug` 的强制——破坏 DNA 驱动（voice/avatar/motion 都靠它），不可接受。
  - D：直接给在线 ASR 写死 grant——违反 #320 外发/费用边界。
- **若答非所问需补充什么**：明确是否允许 `human-listening` 作为独立 method（还是只允许 local detector PASS）；是否需要“听审人名单/角色”与最小留存字段；是否要求本地检测器必须 pinned manifest 才能预检放行。

### Q2. 是否接受：**把 8 门禁从“一次性 preflight 全挂”改为“分阶段 fail-closed 门禁”（V0/V1/V3/V5/V7/V8 各阶段检查对应门，`make_content check` 仍汇总），同时把 `copy_review` 改成 `copy-lock/v2`（只锁文本+claims+intent，不锁 `asset_id`/分镜/转场；改 claim 仍双失效）？**

- **背景与证据**：ADR-021 写 7 个 VIDEO 门禁，代码 `GATES` 是 8 个（`production_gates.py:56-65`）；`copy` 指纹与“逐镜 asset_id”绑定导致改镜头素材就重审（R4 §8.2 第 6 项/工作流矛盾）；#556 评论已把口径收敛为 8 gates。不调整时机，后续 V9/V10 的逐镜迭代会不断触发“全量审批失效”，违背 animatic 人审前置的目的。
- **推荐答案**：**yes**。8 个 gate 名称/数量不变（避免破 `set(gates.GATES)` 和文档口径）；`copy_review` 升 v2，指纹只覆盖 spoken/caption/claims/intent/precopy/grill/账号/读音表；任何 claim/证据变化仍使 `evidence_links` + `copy_review` 失效；素材与分镜变更不使 copy 失效，但 `animatic_approval` 绑定 `edit_digest`/`shot_edit_digest`，改哪个镜头只失效哪个镜头；成片签字永远按 `edit_digest` 失效。
- **备选与代价**：
  - B：保持一次性 preflight + 现有 copy 语义——最安全但生产迭代成本极高，且与“逐镜 animatic 审批”目标冲突。
  - C：只改 copy 不改门禁时机——死锁修了但阶段前置无法表达，V9 审核前仍会撞一堆无关 gate。
  - D：彻底拆掉 gate 用工作流引擎——引入复杂依赖、违背 MVP 非目标。
- **若答非所问需补充什么**：确认“改 claim 是否同时使已批准的 scene_plan/animatic 失效”（推荐 yes）；确认是否需要保留 `make_content check` 作为唯一人工汇总；确认 70%/节奏规则（Q7）是否与 copy lock 指纹解耦（推荐解耦，作为质量策略另行配置）。

### Q3. 是否接受：**L2 整集合成器继续唯一使用冻结 Easel v0.3.0（`assemble.py`），不启动“Remotion/HyperFrames 整集”并行评估；用 adapter 侧 `shot_precompose` 把转场/叠层/PiP/J-L cut/premix 合成成 Easel 可吃的镜头 plate，再由 Easel 完成最终拼接/混音/字幕/成片候选？**

- **背景与证据**：`docs/MOTION-WORKFLOW-SPEC.md:17-21` 与 `ADR-023 D1` 要求 Easel 唯一；R5 §B.1 证实 Easel 只有 image/video + static/ken-burns；`m5_compose_stage.py:41-64` 的 compose attempt 身份链只有 Easel 有；Remotion 整片要重写旁白/BGM/字幕/身份链并涉及自定义许可；#464 仍是未决。Easel `assemble.py` 的输入足够接 plate：每个 plate 是 `video` + 精确 duration，音频可传连续 premix。
- **推荐答案**：**yes**。不在 MVP 做 Remotion/HyperFrames 整集；adapter plate pre-compose 明确是 L2 内部适配，不新建 `compositor.py`/`engine_registry`；#464 保留为未来唯一裁决点；`final/` 仍必须经 Easel `assemble_easel` 生成并保留 attempt identity。需要同时修订 ADR-023 文字，确认 adapter 预合成不违反 D1。
- **备选与代价**：
  - B：同步评估 Remotion/HyperFrames 整集——成本高（重写 + 身份链 + 许可 + 破唯一不变量），收益集中在 L1，可在 plate 内先用 L1 获取。
  - C：直接换 Remotion 整集——违反规则 5/6 与 ADR-023，不可在本阶段。
  - D：什么都不做、只改 L1 子片——解决不了 transition/overlay/J-L cut（Easel 输入表达不了）。
- **若答非所问需补充什么**：确认 plate 是否允许作为 `derived/precomposed` 缓存（可被删除/重算）以及是否要纳入 gitignore；确认是否接受“整片 Easel 仍需全量重拼，即使只改一个镜头”的现状上限；确认 pre-compose 转码的质量门槛（SSIM/人工抽检）由谁定。

### Q4. 是否接受：**HyperFrames 在 MVP 保持“只导入 0.8.222、不渲染”；若未来升级为受控 L1 渲染器，必须先把三条版本线收敛到单一 0.10.x pin、补 chrome-headless-shell pin、Apache-2.0 记录、适配器、`render_plan` 与 16MB/10k mounts 预检，并走独立 ADR/审批？**

- **背景与证据**：R5 核实 HyperFrames 是 Apache-2.0（117,434★），但仓内并存 `0.8.33`/`0.8.222`/`0.10.46`，npm latest `0.10.84`；`hyperframes_import.py` 只认 `0.8.222`；宿主 skills 教 Agent `npx hyperframes render`（无门禁）；渲染有 16MB 文件 / 64MB 挂载 / 10k mounts / 10min 编译等硬限制；启用渲染等于新增 L1 backend，需新的 pin 与审批（ADR-023 D2 明确当前不授权安装/下载）。
- **推荐答案**：**yes（MVP 保持只导入）**。理由：当前没有“必须用 HTML 渲染”的阻塞需求；Remotion + Huashu + Manim 已覆盖 L1 常见镜头；HyperFrames 版本不一致 + 宿主 skill 绕过风险 > 收益。未来若要启用，按推荐条件另行评估（不在本案）。
- **备选与代价**：
  - B：立即升级到 0.10.x 作 L1——需要安装/下载审批、lock/浏览器 pin、重写导入契约、重新验证 sample 与许可，且会与“只导入”政策冲突；在当前入口死锁未修前不划算。
  - C：彻底移除导入器——会丢失已核验的本地导出接收能力，不推荐。
  - D：直接允许宿主 `npx hyperframes render`——无 rights/claim/QC/回执，明确禁止。
- **若答非所问需补充什么**：若希望提前启用，需指定评估版本（如 `0.10.84`）、允许的镜头类型、headless-shell 安装路径与许可确认人；以及是否允许把 HyperFrames 作者文档版本从 `0.10.46` 对齐到实际 pin。

### Q5. 是否接受：**三驱动工作台走“自建独立 ContentOps Web 应用（`src/contentops/workbench/` + FastAPI + HTML5）”而不是复用/放开上游 Easel host；不修改 `host.py` 只读 guard、不升级 `easel_host.py --offline-tasks-only` 的语义；以新 ADR-028 澄清 ADR-016 D2/ADR-022 D3 边界？**

- **背景与证据**：R3 Option B：上游 `web/app.py` 会把 `.env` + `os.environ` 全透传给 harness（`app.py:2979`），没有 Approval/Stage 模型，60+ 路由含 chat/gateway/publish；复用上游壳或放开 guard 都要自建安全面；ADR-022 的 `--offline-tasks-only` 已证明“独立本地面板 + 不含上游”可行；现有 `offline_task.py` 只能写草稿，不是生产驱动。新应用复用 `fastapi/uvicorn/pydantic`（已有 host 依赖检查），不引入 `sse_starlette`/React/`@remotion/player`。
- **推荐答案**：**yes**。新建 `contentops.workbench` 独立应用 + 服务层；三种驱动（Agent/Web/外部 Agent）共用；不劫持/升级上游 host；不修改 ADR-016 D2 的只读语义；`easel_host.py --offline-tasks-only` 保留现状（可作为 legacy 只读面板/对照）。MVP 非目标：多用户 RBAC、远程访问、自动发布、Temporal/LangGraph。
- **备选与代价**：
  - A：复用上游 React 壳——要读 `.env`/gateway，扩大安全面并触碰上游修改红线。
  - B：扩展 `offline_task.py` 的 1 写 3 读 API 到生产——改 ADR-022 D3，需单独 guard 审查，仍缺 Stage/Approval/Lease 模型。
  - C：纯 CLI 加只读面板——无法满足“像 Easel 的自媒体工作台/逐镜 animatic 审批”的目标。
- **若答非所问需补充什么**：确认新应用端口与本地访问策略（是否仅 `127.0.0.1`）；是否需要与 Easel host 共存/互链；是否允许工作台将来成为唯一 UI（本方案只建议先并存）。

### Q6. 是否接受：**工作台内 Agent 内核首选 Claude Agent SDK（MIT，仅挂载工作台工具、无自由 shell、env 白名单、预算/租约）；SDK 不可用时降级为受限子进程 harness；Codex/OpenCode 只作为外部驱动经 MCP 接入，不在 MVP 内嵌？**

- **背景与证据**：R3 核实 `anthropics/claude-agent-sdk-python` MIT 8,927★ v0.2.205，支持 in-process MCP/工具白名单/hooks；上游 `web/app.py` 的 `env={**read_settings(ENV_FILE), **os.environ}` 是危险先例；`driver.py` 的固定 step 表（ADR-017 D2）证明“命名步骤而非命令字符串”可行；本仓库已有 `paid_lease.py` 控制付费租约；外部 Codex/OpenCode 可经 `modelcontextprotocol/python-sdk`（MIT）走同一服务层。
- **推荐答案**：**yes**。Claude Agent SDK 为主选（默认关闭，需 Founder 显式启用）；工具表只含 `READ/PRODUCE/SPEND_REQUEST`；禁止 Bash/自由写；env 只白名单 `CONTENTOPS_*`/`WORKBENCH_*`；provider key 不进 Agent 进程；每条任务绑定预算/租约；备选为 `agent_drive` 风格受限子进程；外部驱动统一 MCP。
- **备选与代价**：
  - B：不内嵌任何模型，只做确定性工作流 + 外部 driver——最安全、最快；但“工作台内自然语言驱动”体验缺失。
  - C：用 LangGraph/自研 agent loop——多一个 MIT 依赖与状态机复杂度，当前恢复/审批模型已有服务层，不值得。
  - D：内嵌 Codex/OpenCode——跨宿主配置和版本风险大，非 MVP 必需。
- **若答非所问需补充什么**：确认是否允许 SDK 作为新依赖（`pyproject` optional extra / 许可记录）；确认 Agent 工具是否可写项目内草稿文件（推荐只写草稿、不可改 receipts/final）；确认预算上限与谁给“真人确认”。

### Q7. 是否接受：**把“真实素材 ≥70%”和“每 3–8 秒视觉变化”从全局硬规则改为：按账号 DNA 的 `evidence_mode` + 题材 `asset_policy` 配置（1024 的 `direct_observation` 题材可继续要求 ≥70%，纯讲解/动画题材按配置并标非证据），并把“3–8 秒”改为“景别递进 + 最大静止时长（按平台配置上限，如抖音 5s、B站 8s）+ 不设全局机械秒表”，同时修订 `QUALITY-STANDARD.md` 与 zh-CN 镜像、doc-freshness（需 ADR-029）？**

- **背景与证据**：R2 §3.1/§4.1 官方核验：YouTube 没有 70%/3–8s 规则；TikTok 用 unoriginal/reused 判定；中国《标识办法》是合规标识要求不是比例；社区数字分歧 2–3s/3–5s/5–8s。ES: `QUALITY-STANDARD.md:137` 把 70% 写成 Evidence-First 硬规则；#295 评论确认 1024 DNA 要求 `>=70%`；#561 E10 已有 `rhythm_*` 机器检查。降为“可解释检查”不是降质：改为“来源+权利可追溯 + 原创加工点清单（观点/亲历/反例/原创图表/录屏）+ 不可互换性检查”，比例降为诊断/按题材配置。
- **推荐答案**：**yes（但保留 1024 的 direct_observation 70% 为默认硬要求）**。具体：
  - 账号 DNA 增 `evidence_mode` / `asset_policy`；1024 `direct_observation` 仍 ≥70% 真实可见秒数（与 `QUALITY-STANDARD.md:137` 一致）；纯解释/动画题材可由 Founder 明确降低并标“非证据/非真实比例”，不得伪装 70%；
  - 3–8s 改为：景别递进检查（远→中→近→留白，参考 R2/Mooko 的单源启发式仅作建议）、最大静止时长/活跃帧检查（复用 `qc_video.py` 的 `rhythm_static_hold` 等 E10）、同一镜头连续上限按平台/账号配置；不设“机械每秒切”；
  - `QUALITY-STANDARD.md` + `.zh-CN.md` + `config/docs/doc-freshness.json` 同 PR 更新；`ADR-029` 待批；**任何 Agent 不得自行修改**；
  - 平台合规（YouTube AI 披露 / TikTok / 中国《标识办法》）作为独立检查进 V14 AI 声明清单，不用 70% 比例代替。
- **备选与代价**：
  - B：维持全局硬 70% + 3–8s——可能误杀讲解/动画题材，逼迫机械切镜；但最简单、最保守。
  - C：全部取消为诊断——会弱化 1024 `direct_observation` 的真实证据链，涉嫌降质。
  - D：只改文档不改代码——检查与文档继续不一致，Agent 继续被误导。
- **若答非所问需补充什么**：给出各账号/题材允许的 `asset_policy` 默认值与下限；明确哪些题材可低于 70%；确认 3–8s 是否仅作“建议”不进门禁；确认改 `QUALITY-STANDARD.md` 的审批人与变更窗口。

### Q8. 是否接受：**首批按 §10 的 8 张纵向切片票执行（T1 先做 ASR 验证通道 + 正式入口解锁 tracer bullet，T2 driver 迁移，T3 copy-lock v2，T4 storyboard v2，T5 Timeline IR/render_plan，T6 adapter plate 预合成，T7 工作台服务层，T8 animatic 逐镜审批 UI；全部 expand–contract，不删旧 M5/旧测试），其余（MCP、Agent SDK、HyperFrames L1、质量规则代码化、多平台交付）放后续波次？**

- **背景与证据**：根因 A 必须先解锁正式入口，否则所有后续工作只能通过诊断旁路验证；T1 是最小端到端 tracer（gate → make_content → 回执）；T5/T6 依赖 Timeline/IR（T4）；T7/T8 依赖服务层和 precompose；旧 `tests/test_m5_*` 20+ 套件不能一把梭全红，必须 expand–contract（新增字段/开关，最后 contract 切换）。
- **推荐答案**：**yes**。按 T1→T2（可并行 T3/T4）→T5→T6→T7→T8；每票 ≤45 分钟单上下文，超出即切；T1 立即可在 Founder Q1/Q2 同意后实施；HyperFrames、Remotion 整集、质量标准代码化不在首批（Q4/Q7 决议后另开）。
- **备选与代价**：
  - B：先做工作台 UI——没有服务层/审批模型会返工；且入口死锁未解，工作台也跑不出正式片。
  - C：先做视觉（Animatic/plate）——仍会被 `make_content` 死锁阻断正式验证，只能 diagnostic；不建议。
  - D：一次性重构旧 M5 incl. 删旧路径——200+ 测试与历史回执会断裂，违反 expand–contract 与回滚要求。
- **若答非所问需补充什么**：确认是否允许首批引入新依赖（FastAPI/uvicorn/pydantic 已存在则不需要；MCP/SDK 在后续波次）；确认优先顺序是否改为“先 T7 服务层骨架”；确认发布节奏（每票独立 PR、挂 #251 子票、不自动合并）。

---

## 10. 纵向切片票清单草案（按 `to-tickets`，仅待确认，绝不发布）

> 规则：每张票是端到端可演示行为；单上下文 ≤45 分钟；expand–contract；新子票挂 **#251**（不新建第二 tracker）；已有缺口票只链接不复制。
> “已有 Issue”列：`链接` 表示只在这张票评论/更新 AC；`新子票` 表示需要新建并挂 #251（待 Founder 确认后才创建）。

| 票 | 标题 | Blocked by | What it delivers（端到端可演示行为） | 已有 Issue / 新子票 | expand–contract / 兼容 | 主要测试 |
|---|---|---|---|---|---|---|
| **T1（tracer bullet）** | 本地离线 ASR / 具名听审合法通道 + 正式入口可解锁 | Q1、Q2（Founder 拍板）；本地 ASR runtime manifest 可用 | 账号项目 `make_content answer --asr-verification-policy local-offline` 后，`production_gates.check` 不再因 `ONLINE_ASR_BLOCKED` 恒挂；本地 detector PASS 写 `receipts/asr-verification.json`；human-listening 需具名签收且不冒充 detector PASS；`online-only` 无授权仍阻断；`make_content run --mode STRICT` 能进入 producer（在其它 gate 满足时） | **链接 #320**（ASR 授权）+ **#253**（门禁 AC）；若需新子票挂 #251（**待确认**） | expand：新增 `asr_verification_policy` 字段/新模块；旧项目无字段保持旧行为；`tests/test_m5_asr_boundary.py` 原样保留 | 见 §10.3 红绿计划 |
| **T2** | driver `produce-video` 迁移到 `make_content run` + `produce-video-preview` | T1 | `driver.py` 的 `produce-video` 指向 `make_content.py run --project <p> --mode STRICT`（固定 argv，无 shell）；新增 preview 步输出 `work/preview/` 不写 final；`_assert_allowed` 仍拒绝发布/凭据 token；`plan` 显示新步骤 | **链接 #253**（agent-drive AC）、#173（保持独立） | expand：新步骤 id/预览步并存；旧 `produce_video.py` 保留诊断；测试断言更新为服务步骤 | `tests/test_agent_driver.py` |
| **T3** | `copy-lock/v2`：copy 审批只锁文本+claim，不锁镜头资产 | Q2 | 修改 `script/script.json` 的 `asset_id`/分镜字段 → `copy_review` 保持 `CURRENT`；修改 narration/caption/claim → `STALE` 且 `evidence_links` 同步失效；`human-review` 旧签名按 `edit_digest` 失效；对外回执/指纹可读 | 新子票挂 #251（**待确认**）；关联 #253 | expand：双指纹（v1 保留、v2 新字段）；旧项目仍按 v1；contract 留待后续 | `tests/test_m5_evidence.py`、`tests/test_brief_to_m5.py`、新 `tests/test_copy_lock_v2.py` |
| **T4** | `scene_plan/v1` 与 storyboard v2：去掉 `image_motion=static`/`pad_mode=trim` 硬编码，支持多 placement/transition/motion 意图 | Q2（语义）、T3（可选并行）；#554 material_plan 已可用 | `scene_plan.json` 写出镜头类型/来源/意图时长/景别递进；`visual_shots` 多 placement 权重生效；storyboard 投影支持 `transition`/有界 `motion`（上限缩放、不默认 Ken Burns）；不改上游 Easel | **链接 #550 + #556（D01/D06/D07）**；新子票挂 #251（**待确认**） | expand：旧 `build_locked` 默认仍可用；新 `pipeline: v2` 开关；旧 storyboard 快照测试不变 | `tests/test_m5_motion_integration.py`、`tests/test_animation_backend.py`（确认登记）、新 `tests/test_scene_plan_v2.py` |
| **T5** | Timeline IR v1 + render_plan preflight 锁定 + 适配器 render_plan 校验 | T4；Q3/Q4 | `edit_decisions` → `timeline-ir.json`（tracks/items/overlays/cuts/audio/captions/edit_digest）；`m5-preflight` 写 `checks.render_plan`（compositor=easel、per-shot L1、SHOT_COMPATIBILITY、fallback NONE、inputs_sha）；输入变更 → `RENDER_PLAN_STALE`；适配器无 render_plan 拒绝或只 preview；`engine_registry/compositor.py` 不创建 | **链接 #464**（不裁决、只记录输入）、#550；新子票挂 #251（**待确认**） | expand：render_plan 是 `m5-preflight` 子块；旧流程无此块仍可跑；新路径启用校验；不改上游 | 新 `tests/test_render_plan.py`；`tests/test_m5_motion_integration.py` 扩展 |
| **T6** | adapter 侧 plate 预合成（转场/叠层/PiP/J-L cut/premix）+ 逐镜重渲 | T5；Q3 | 复杂镜生成 `derived/precomposed/<edit_digest>/<slot>.mp4` + `receipts/precompose-*.json`；transition boundary plate 时长守恒；premix 音频与总长一致；Easel storyboard 投影只传 `video` plate；只改第 N 镜只重算该镜+相邻 transition；失败保留旧 plate；Easel 仍最终输出 final 候选 | **链接 #311**（指定重渲）、#319（候选保留）；新子票挂 #251（**待确认**） | expand：旧 storyboard 路径保留；新 compose v2 分支；旧 `tests/test_m5_compose_recovery.py` 保持并通过 | 新 `tests/test_shot_precompose.py`；`tests/test_m5_compose_recovery.py` |
| **T7** | 工作台服务层骨架 + REST/SSE + Approval/Lease/HUMAN_ONLY token | Q5；可在 T1 后并行 | `src/contentops/workbench/`：models/store/state_machine/service/leases/events/api；`GET board`、`POST stage runs`、`GET job`、SSE events；Approval 状态机；`HUMAN_ONLY` 只有 `HUMAN_SESSION` 能调；Origin/CSRF 拒绝；租约并发 409；不含 Agent/MCP | **链接 #251（M5 工作台）**、#173（说明独立关系）；新子票挂 #251（**待确认**） | expand：旧 `easel_host --offline-tasks-only` 不动；新服务独立启动；无新前端构建 | 新 `tests/test_workbench_service.py`、`tests/test_workbench_api.py` |
| **T8** | Web Animatic 预览 + 逐镜批准/驳回（HTML5，不引 player） | T6、T7 | 浏览器看板→animatic 页面：播放低清 MP4/帧序列；逐镜 `APPROVE/REJECT`；驳回只触发该镜重渲并写审批事件；审批绑定 `shot_edit_digest`；页面无 `@remotion/player`；MCP 尚未接入 | **链接 #550/#561**（质量可见化）；新子票挂 #251（**待确认**） | expand：只新增页面/API；旧 CLI 仍可用；不自动改 `production_ready` | 扩展 `tests/test_workbench_api.py`（或新 `tests/test_workbench_ui.py`） |

### 10.1 后续波次（不放进首批 8 票）

1. **MCP server**（`modelcontextprotocol/python-sdk`）与 `tests/test_workbench_mcp.py`：READ/PRODUCE/SPEND_REQUEST 工具；验证 HUMAN_ONLY 不注册。
2. **工作台内 Agent（Claude Agent SDK）**：默认关闭、env 白名单、工具白名单、预算/租约；仅 Q6 批准后实施。
3. **引擎防绕过治理**：`check_engine_invocation.py` + `check_subprocess_policy` 扩展 + `AGENTS.md` 入口表 + `skill-registry` AUTHORING_ONLY + 孤儿 MP4 检测 + `config/accounts/x-superplay-1024.json:407` 修正；`dev_check` 计数文档同步。
4. **HyperFrames L1 受控评估**（只 Q4 若选升级）：单一 0.10.x pin、headless-shell pin、适配器、16MB/10k 检查、Apache-2.0 记录；独立 ADR。
5. **质量规则代码化**（Q7 后）：ADR-029、`QUALITY-STANDARD.md` + zh 镜像、`asset_policy`/`evidence_mode`、节奏/景别检查、`qc_video` 规则；同步 doc-freshness。
6. **AI 声明清单与多平台交付包**（V14）：YouTube AI use 判定、TikTok、中国《标识办法》显式/隐式标识、保留元数据、封面/标题/平台 hook；`MANUAL_ONLY` 交付。
7. **词级 retime 可选适配器**：whisperX/faster-whisper 本地离线评估（独立依赖/模型下载审批）；先 sentence-level 可用。
8. **完整 6 页 Web UI**（看板/文案/素材/animatic/成片/交付）从 T8 扩展；只读回执、复核、原创性证据包。
9. **真实生产验收**：在 1024/未来智能各跑一条真实 `make_content run` + 具名听审 + 成片人审；此前所有“能跑”只到 fake/离线测试，`NOT_RUN`。
10. **`m5_motion_stage` 时长校验缺口修复**、Manim venv 路径相对化、Remotion lock 许可字段补充。

### 10.2 第一批票的 expand–contract 总原则

- 旧 M5/v1 全链路与 20+ 既有套件保持绿色；v2 通过新字段（`asr_verification_policy`、`pipeline: v2`、`render_plan`、`timeline-ir`）与开关启用。
- T1 是唯一主动改变既有“契约断言”的票（`test_production_gates.py:211-220`），且只改“策略化阻断”这条语义：无授权在线仍阻断，本地/人审是新增合法通道；由 Founder Q1/Q2 明确批准后才能改。
- 新测试先红后绿；红先写，`git add tests/` staged red；`git diff tests/` 在修复后为空，除非有批准；每张票必须注册新套件到 `config/ci/test-suites.json`（规则 §9）。
- 不删除旧 `scripts/produce_video.py`/`m5_production.py` 诊断路径；只把它们文档化为诊断并在 contract 阶段另票处理。
- 不修改上游 Easel、任何宿主全局 skill、任何 AGENTS 规则 5/6 的内容。

### 10.3 第 1 张 tracer bullet 票（T1）详细验收标准与 TDD 红绿计划

**标题**：`fix(video): local offline ASR and named listening channel unlock the formal produce entry`

**范围**：`contentops.asr-verification/v1` schema/validator；`asr_verification_policy` 写入与 `runtime_readiness` 决策；本地检测器（复用 `asr_local` whisper.cpp 1.9.6）与具名听审 receipt 的接线；`tests/test_production_gates.py:211-220` 的契约按 Q1/Q2 修订；新增 `tests/test_asr_verification.py`；不改 `tests/test_m5_asr_boundary.py`。**不包含**：driver 迁移、copy-lock v2、工作台。

**验收行为（可观察）**：

1. 新项目（或 `answer` 后）`project.yaml`/`production-intent.json` 记录 `asr_verification_policy`；默认 `human-listening`（因本机未装 `.runtime/local-asr/`；`local-offline` 为显式可选且需本地运行时清单可用）；同一命令可幂等重复，不产生冲突。
2. 策略=`local-offline` 且本地检测器 runtime manifest 可用/已授权：
   - `production_gates.check(project, root=ROOT)` 对完整项目返回 `ok=True`，`runtime_readiness.ok=True`；`production_ready=False`、`publish_authorized=False` 不变；
   - `make_content run --mode STRICT` 不再在 `gates.require()` 因 ASR 失败退出 4（若后续阶段失败，给出其自身明确错误码，而非 ASR 阻断）。
3. 策略=`online-only` 且无有效 `receipts/asr-egress-authorization.json`：`runtime_readiness.ok=False`，detail 包含 `ONLINE_ASR_NOT_AUTHORIZED`（不是旧的 `ONLINE_ASR_BLOCKED`）；不触发任何网络/凭证读取（用 guard/fake 断言）。
4. 本地检测器未配置/未授权：`check` 返回 `LOCAL_ASR_RUNTIME_MISSING`（明确、可操作），而非“ASR 一概阻断”。
5. 配音后本地验证：`asr-verification` 由 local detector 结果生成；`LOCAL_OFFLINE_PASS` 必须绑定当前 `narration.wav` 的 `audio_sha256` 与 `script_sha256/text_sha256`，并且 `detector.status=PASS`；若 detector 失败，`status=FAILED`，不得自动 `VERIFIED`。
6. 具名听审：`HUMAN_ONLY` 签收工具写 `receipts/asr-listening.json`（reviewer/signed_at/audio_sha256/decision），服务据此写 `asr-verification.method=HUMAN_LISTENING_SIGNED`，但 `detector.status` 保持 `NOT_RUN` 或 `FAIL`，绝不写 `PASS`；无具名/无签名不能生成；Agent/测试夹具不得冒充。
7. 任何 narration 字节变化后旧 `asr-verification` 变 `STALE`（校验器按 `audio_sha256` 拒绝 `VERIFIED`）。
8. 既有项目无 `asr_verification_policy` 字段：保持旧行为（`check` 仍失败且 detail 含 `ONLINE_ASR_BLOCKED`）直到迁移/contract，防止旧测试与旧回执被静默改变。
9. `tests/test_m5_asr_boundary.py` 原断言全部保持通过（在线外发/费用授权不被放松）。

**TDD 红绿计划（只写测试名与行为，不写实现）**：

- **红（先写失败测试并记录红输出）**：
  - `tests/test_production_gates.py::test_answer_writes_default_local_asr_policy`（当前 `answer` 不写策略 → 红）；
  - `tests/test_production_gates.py::test_account_project_with_local_asr_policy_reaches_ready`（当前仍 `ONLINE_ASR_BLOCKED` → 红）；
  - `tests/test_production_gates.py::test_online_only_without_authorized_grant_still_blocks`（新错误码断言 → 红）；
  - `tests/test_production_gates.py::test_legacy_project_without_policy_keeps_old_block`（兼容契约 → 红/先锁定现状）；
  - 新 `tests/test_asr_verification.py::test_local_offline_pass_binds_audio_and_text_digest`（无模块 → 红）；
  - `tests/test_asr_verification.py::test_human_listening_signed_requires_named_reviewer_and_never_claims_detector_pass`（红）；
  - `tests/test_asr_verification.py::test_verification_stale_when_narration_changes`（红）；
  - `tests/test_asr_verification.py::test_online_detector_pass_requires_valid_egress_grant`（红）；
  - `tests/test_asr_verification.py::test_local_runtime_missing_is_an_explicit_blocker`（红）。
  - 操作：测试先写、运行并保存红输出；`git add tests/` 暂存红（规则 TDD 防作弊）。
- **绿（最小实现）**：
  - 新增 `asr-verification` schema/validator 与策略决策（最小字段）；
  - `production_gates.runtime_readiness` 按策略分支；`apply_project_config`/`make_content answer` 写默认策略；保留旧字段兼容；
  - 接入 `AUTO`/测试用 fake detector（真实本地检测器路径在测试中用注入进程响应，标 `TEST_ONLY`，不得作为真实 detector authority，沿用 `asr_local.py:1-6` 的纪律）；
  - 修订 `tests/test_production_gates.py:211-220` 中的旧断言为上述新契约（此测试修改必须有 Founder Q1/Q2 的明确批准记录才允许；不得弱化其它断言）。
- **绿后验证**：
  - `python tests/test_production_gates.py`、`python tests/test_asr_verification.py`、`python tests/test_m5_asr_boundary.py`、`python tests/test_m5_asr_gate.py` 全绿；
  - 新套件登记 `config/ci/test-suites.json` 并 `python scripts/run_ci_tests.py --verify-coverage`；
  - `git diff tests/` 除批准的两处契约修改外为空；
  - 在 PR 准备时跑一次 `python scripts/dev_check.py`；未跑的真实本地 whisper.cpp / 真实账号 run 标 `NOT_RUN`，不得写成通过。

**不在 T1 的明确事项**：不开启任何在线 ASR、不创建 grant、不写 `production_ready`、不修改 `QUALITY-STANDARD.md`、不动上游 Easel pin。

---

**报告结束。** 需要 Founder 拍板的只有 §9 的 8 道题；未经确认不创建 Issue、不写 ADR、不改 canonical 文档、不改任何代码或上游。
