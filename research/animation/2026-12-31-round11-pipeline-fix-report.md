---
status: experiment
canonical: false
issue: "#550"
date: 2026-12-31
round: "Round 11 · 线路纠正实现 T1–T3 · Claude Code · claude-opus-5 · effort max"
---

# #550 Round 11 · 视频线路纠正实现：T1 线路解锁 / T2 M5 合成对齐主链 / T3 shot-spec 生成器（2026-12-31）

> 依据：[视频生产线路纠正 + 工作台蓝图规范](2026-12-31-video-pipeline-correction-spec.md)（本轮权威依据）、[视频工作流统一架构](../../docs/VIDEO-WORKFLOW-ARCHITECTURE.zh-CN.md)、[CURRENT-STATE](../../docs/CURRENT-STATE.md)、[AGENTS](../../AGENTS.md)。分支 `feat/550-round2-material`（Draft PR #559）。
>
> 约束执行：仅 Claude Code；未调用 Codex；未合并 main；未自动批准 human review；未发布；未调用付费 provider；未改 `.runtime/easel/` 与 `Easel/`；未提交私有/绝对主机路径/版权素材；后台子进程均经 `scripts/process_utils.py`。所有产出仍为本地证据：`production_ready: false`、`publish_authorized: false`、`human_review: PENDING_FOUNDER_REVIEW`。
>
> 范围：本轮实现 T1–T3（审计的 P0 断点）。T4（统一 ledger / receipt schema）与 T5（Workbench Project Host）未做，记为 `NOT_RUN`。

## 0. 一句话结果

审计的 P0-1 / P0-2 / P0-3 / P0-4 已修掉：账号项目不再被 `ONLINE_ASR_BLOCKED` 一刀切拦死（显式 detector 策略 + 本地检测器接入 + `NOT_RUN` 证据）；`make_content` 旁白支持 `existing`；`m5_production` 直连不再能绕过门禁、`--diagnostic` 显式标记为诊断；M5 合成默认走 FFmpeg（`m5_ffmpeg_compose`），storyboard/review 不再硬编码 `easel`，preflight 按选定渲染器探测，visual QC 不再强制 Huashu；`motion_planner.build_auto_plan` 为 shot-spec 引擎生成 `motion.shot_plan`。**官方链 `make_content run → produce_video → m5_production → QC_PASSED` 在本机真实跑通**（唯一端到端测试，见 §1.4）。

## 1. T1 线路解锁

### 1.1 ASR 检测器与显式策略（去掉无条件 `ONLINE_ASR_BLOCKED`）

新增 `src/contentops/media/asr_detector.py`：

- `POLICIES = ("auto", "local", "not-run")`；策略来源：签名 production intent 的 `asr_detector` 优先，其次 `project.yaml` 的 `asr.detector`，默认 `auto`；未知值报 `DetectorPolicyError`（门禁失败关闭）。
- `probe_local_detector(root)`：只读探测本机可用检测器——① 已审核的 pinned whisper.cpp 运行时（`contentops.media.asr_local.load_runtime`），② 可导入的 `faster_whisper`，③ 可导入的 `whisper`；都没有时 `available: false` 并给出原因。
- `local_transcriber(...)`：按同一优先级返回可调用检测器（whisper.cpp 保留其既有审核旁白契约；faster-whisper / whisper 惰性离线加载）。

修改 `src/contentops/workflow/m5_asr_stage.py`（离线分支）：

- 未注入 transcriber 时自动尝试本地检测器；命中后 receipt 记录 `detector_source: local`、`provider: local-detector`，并照常只做 `DETECTOR_ONLY` 检测（`DETECTED_PROBLEM` 仍进入人审，不阻断）。
- 账号项目且 `result.status == "SKIPPED"` 时：`asr_detector=local` → 维持原有 fail-closed 阻断（消息保留 `manual listening`，新增 `detector_policy=local`）；`auto` / `not-run` → 写 `status: "NOT_RUN"` receipt（`detector_policy`、`detector_source`、`detector_evidence: false`、`manual_listening_required: true`、`blocks_human_review: false`），绝不当成检测通过。

修改 `scripts/production_gates.py`（`runtime_readiness`）：`account_slug` 不再无条件追加 `ONLINE_ASR_BLOCKED`，改为按策略探测检测器并返回 `asr_detector` 记录（`policy` / `detector_available` / `detector` / `state`）；仅 `local` 策略且无检测器时追加 `LOCAL_ASR_DETECTOR_REQUIRED`；`auto` 无检测器时 `state: NOT_RUN`，由 ASR 阶段留 `NOT_RUN` 证据并要求人审抽听。

### 1.2 `make_content` 旁白支持 `existing`

- `production_gates.py`：`NARRATION_CHOICES = ("minimax-clone", "sapi", "existing")`；`write_intent` 接受 `narration_audio` / `narration_receipt` / `asr_detector`，`existing` 必须同时给出音频与回执（否则 `NARRATION_EXISTING_INPUT_REQUIRED`）；`runtime_readiness` 校验两者在项目内存在（缺失则列出问题）。
- `scripts/make_content.py`：`answer` 新增 `--narration-audio`、`--narration-receipt`、`--asr-detector`（`auto|local|not-run`）；`run` 对 `existing` 解析项目相对路径、确认文件存在后以 `narration_provider=existing` + `narration_audio` + `narration_receipt` 转发给 `produce_video.produce`。

### 1.3 官方入口收敛

- `scripts/m5_production.py`：直接 CLI 不再绕过门禁——无 `receipts/production-intent.json` 时返回 4（`PRODUCTION_INTENT_MISSING`），有 intent 时先跑 `production_gates.require`，不通过返回 4（`PRODUCTION_GATES_BLOCKED`）；`--diagnostic` 才可跳过，运行前向 stderr 输出 `DIAGNOSTIC ONLY`、写 `receipts/m5-diagnostic-run.json` 标记，并在结果 JSON 标注 `diagnostic: true` / `production_entry: false`。`--check-pronunciation` 只读诊断路径保持不变。
- `scripts/produce_video.py`：`produce(..., diagnostic=...)` 把 `diagnostic` 写入 `produce-video.json`；`--diagnostic` 运行时 stderr 输出 `DIAGNOSTIC ONLY`，结果标注 `diagnostic: true`，非 JSON 摘要追加 `· DIAGNOSTIC`。
- `make_content run` 仍是唯一正式入口（原门禁 `require` 流程不变）。

### 1.4 端到端（真实运行，非 mock）

新增 `tests/test_video_pipeline_round11.py::OfficialChainEndToEndTests::test_existing_narration_official_chain_reaches_qc_passed`：

- 在 `projects/_local/` 沙箱创建小项目（未来智能账号、`existing` 旁白、`motion: none`、31 s 合成动态素材 + 1 条 31 s 音调 WAV + 旁白回执、material-needs、证据包、预研包、文案审核）。
- 真实执行 `make_content run --mode STRICT` → `produce_video` → `m5_production` 全阶段：门禁 8 项全绿 → preflight READY → sources/claims/assets/script → narration(existing) → ASR 回执 `NOT_RUN`（`detector_policy: auto`，非阻断）→ subtitles → storyboard（`engine: ffmpeg`，`captions_in_frame: false`）→ **FFmpeg 合成**（烧录 SRT，写 `subtitle_burn_evidence`，`compose_attempt` 身份齐备）→ **qc_video 真实检查 overall PASS** → visual QC（本地抽帧门，`gate_source: local_frame_sampling`）→ human-review 仍 `PENDING_FOUNDER_REVIEW`。
- 断言：退出码 0、`produce-video.json state=QC_PASSED`、`m5-run.json` 各阶段状态、`compose.json composer=ffmpeg`、`subtitle_burn_evidence.method=ffmpeg_srt_burn/v1`、`qc-report-e2e.json overall=PASS`、`visual-gate.json state=PASS`、`human-review.json` 仍 `state=PENDING_FOUNDER_REVIEW` 且 `decision=null`、`production_ready=false`。
- 本机实测耗时约 29 s（单测 33 s 含其余 12 个用例）；CI 需 ffmpeg/ffprobe/Pillow（缺失时该用例 SKIP）。

### 1.5 T1 测试更新

- `tests/test_production_gates.py`：原“账号项目必被 ASR 阻断”断言改为新行为（默认 `auto` 全绿 + `asr_detector` 记录；`local` 无检测器报 `LOCAL_ASR_DETECTOR_REQUIRED`；检测器可用时解锁；未知策略 `ASR_DETECTOR_POLICY_INVALID`）；新增 `existing` 旁白转发、`existing` 缺参数/缺文件拒绝、dry-run 记录策略；`check` 退出码随新行为更新。79 用例全过。
- `tests/test_m5_asr_gate.py`（10 过）、`tests/test_m5_asr_boundary.py`（27 过）：账号项目默认 `NOT_RUN` 记录 / `local` 策略阻断 / 在线 opt-in 边界保持无外发。
- `tests/test_m5_motion_integration.py::test_runtime_readiness_checks_the_effective_motion_backend`：更新为 `NOT_RUN` + `local` 阻断断言。
- 新套件 `tests/test_video_pipeline_round11.py` 的 `AsrDetectorPolicyTests` / `EntryConvergenceTests` / `OfficialChainEndToEndTests`；已在 `config/ci/test-suites.json` 登记（`--verify-coverage` 212/212）。

## 2. T2 M5 合成对齐主链

### 2.1 去掉硬编码 `easel`

- 新增 `src/contentops/workflow/renderer_route.py`：`resolve_compose_engine`（显式 `compose.engine` 支持 `ffmpeg` / `easel`，未知值失败关闭；默认 `ffmpeg`）；`recorded_renderer`（有效 motion 引擎，否则 composer 名）。
- `src/contentops/workflow/m5_storyboard_stage.py`：`storyboard.engine` 记录 `recorded_renderer(...)`（原硬编码 `easel`）；新增 `captions_in_frame`（仅当 motion 阶段记录到所有 shot-spec 片段都带 `captions_in_frame` 时为 true）。
- `src/contentops/workflow/m5_review_stage.py`：`human-review.engine` 取当前 storyboard 记录的引擎，缺失时 `ffmpeg`（原硬编码 `easel`）。

### 2.2 preflight 按选定渲染器

`src/contentops/workflow/m5_preflight.py`：

- `checks.renderer`：shot-spec 引擎经 `engine_registry.probe` 探测（缺失报 `RENDERER_RUNTIME_MISSING:<engine>:<note>`）；Huashu 后端保留原运行时/版本/`film_gate` 探测。
- `checks.composer`：默认 FFmpeg 合成，探测 `ffmpeg` 引擎（`ffprobe/ffmpeg` 在 PATH），缺失报 `COMPOSE_RUNTIME_MISSING:ffmpeg`。
- `checks.easel_runtime`：仅当项目显式 `compose.engine: easel` 时才调用 `resolve_easel`（否则 `NOT_CHECKED`，不阻断）。
- `checks.huashu_runtime`：仅 Huashu 后端探测，其余保持 `skipped_reason`。

### 2.3 FFmpeg 合成器（主链）

新增 `src/contentops/workflow/m5_ffmpeg_compose.py::compose_project`：

- 读 `script/storyboard.json`：逐镜生成精确时长、统一 `WxH@30fps`、BT.709/tv 标签的片段（静帧 `-loop 1`、视频 `tpad` 补齐 + `-t` 截断）；concat；按 `captions_in_frame` 决定烧录 SRT（`subtitles=` 过滤器）或嵌软字幕轨（`mov_text`）；音轨以旁白为主，存在 BGM/SFX 时用 `filter_complex` 混合（`volume`/`atrim`/`adelay`/`amix`）；输出 `final/<slug>.mp4`，返回与 M5 现有校验一致的 `compose_attempt` 身份（`run_id` / `promotion=PROMOTED` / `CURRENT_ATTEMPT_FILE` / `storyboard_sha256` / `render_plan_sha256` / `upstream_video_sha256` / `output_sha256`）。
- 烧录时返回 `subtitle_burn_evidence`（`method: ffmpeg_srt_burn/v1` + `srt_sha256`/`source_sha256`/`video_sha256`）；`scripts/qc_video.py` 的 `_subtitles_burned` 证明方法白名单加入 `ffmpeg_srt_burn/v1`（仍绑定 SRT 与视频字节哈希，未放宽其它判定）。`captions_in_frame` 场景由 QC 的 `decoded_matching_subtitle_track` 解码软轨校验（现有路径）。
- `src/contentops/workflow/m5_compose_stage.py`：ffmpeg 结果写 `compose.json`（`composer: ffmpeg`、`engine: ffmpeg`、`subtitles_burned`、`subtitles_track`、`subtitle_burn_evidence`、`compose_attempt`），不再伪造 easel 字段；显式 easel 路径的 receipt 形状保持原样（受影响测试已声明 `compose: {engine: easel}`）。
- `src/contentops/workflow/m5_pipeline.py::stage_compose`：默认 FFmpeg 合成；仅 `compose.engine: easel` 时走 `assemble_easel.run`。
- `scripts/engine_render.py`：引擎回执新增 `caption_events` 计数；`m5_motion_stage.py` 的 shot-spec 结果行据此记录 `captions_in_frame`。

### 2.4 visual QC 不再强制 Huashu

`src/contentops/workflow/m5_visual_qc_stage.py`：

- 仅当项目记录的渲染器是 Huashu 后端时，才探测 Huashu 运行时并调用 `film_gate.py`（`gate_source: huashu_film_gate`）；运行时缺失时回落到本地门而非直接阻断。
- 其它渲染器（shot-spec 主链 / FFmpeg / Easel）使用仓库自有抽帧证据（`qc_visual` 的 `status` / `shot_content_qc` / 联系表）生成 fail-closed 判定（`gate_source: local_frame_sampling`）：PASS→绿、WARN→黄、FAIL→红、其余→BLOCKED；抽帧/联系表不完整仍 `BLOCKED`（原样保留）。

### 2.5 T2 测试

- 新套件 `RendererAlignmentTests`：FFmpeg 合成器身份 + 字幕证明、`stage_compose` 选 FFmpeg 并写 `composer: ffmpeg`、storyboard/review 引擎字段、非 Huashu 本地门与 Huashu 专属门。
- 更新：`test_easel_runtime_safety.py`（20 过；Huashu/易用 preflight 测试改为显式项目、新增“按选定渲染器 + FFmpeg 合成 + 显式 easel opt-in”用例）、`test_m5_evidence.py`（73 过；两个 Easel compose 固定装置声明 `compose.engine: easel`）、`test_m5_compose_recovery.py`（5 过；同上）、`test_m5_motion_integration.py`（112 过；clip 引擎 preflight 改为经 registry probe 断言）。

## 3. T3 shot-spec 生成器

- `src/contentops/media/motion_planner.py`：`build_auto_plan` 对 registry 中 `contract == "shot-spec"` 的引擎（`hyperframes`、`pillow-ffmpeg`、`remotion-film` 及声明式 shot-spec 引擎）分派到 `_build_shot_spec_plan`：
  - 输入：`script`（lines / 可选 `visual_shots` / caption / narration / visual_focus / visual_role / evidence_ref）、`narration`（逐行测量时间与总时长，经 `planned_visual_slots` 同一时钟）、账号 DNA 风格（有效时导出 `palette` / `safe_area` / `typography`，无效或缺失时用 shot-spec 默认值）、画幅（`project.yaml target.resolution`，其次 `script/storyboard.json size`，默认 1080×1920）；
  - 输出：每镜经 `shot_engine.validate_shot_spec` 校验的 `contentops.shot-spec/v1`（`shot_id` / `start_ms` / `duration_ms` 精确等于测量槽位 / `text.headline|subtext|kicker` / `caption_events`（字幕文本、0..duration_ms）/ `palette` / `safe_area` / `visual_goal`），写入 `motion/auto/specs/<placement>-<sha12>.json`；计划写入 `motion/auto/<backend>-shot-plan-<fingerprint12>.json`（`contentops.motion-shot-plan/v1`）；确定性、同输入复用同一文件，冲突内容报 `AUTO_MOTION_STALE_SPEC`；跳过 authored SOURCE/ANIMATE 素材。
- `src/contentops/workflow/m5_motion_stage.py`：未配置 `motion.shot_plan` 时，shot-spec 引擎不再要求账号 DNA，只需已测量旁白即可自动生成计划并渲染/注册；Huashu 自动计划前提不变。

### 3.1 T3 验证

- `ShotSpecGeneratorTests::test_build_auto_plan_generates_shot_spec_for_shot_spec_engines`：`pillow-ffmpeg` 与 `hyperframes` 均生成合法计划与逐镜 shot spec；`duration_ms` 等于槽位、headline/caption_events 来自 script、spec 不含引擎名、重复调用路径一致。
- `ShotSpecGeneratorTests::test_stage_motion_auto_plans_shot_spec_without_handwritten_plan`（本机真实执行 pillow-ffmpeg 渲染）：无 `motion.shot_plan` 的小项目 `stage_motion` 生成 `pillow-ffmpeg-shot-plan-*.json` → 渲染 2 镜并注册 → `stage_assets` → `stage_storyboard` 成功；`storyboard.engine == "pillow-ffmpeg"`、`captions_in_frame == true`、每镜 `video` 为已生成片段。此即 T3 要求的“不手写 shot_plan 也能走通 stage_motion → storyboard”。

## 4. 测试与门禁结果（本机，2026-12-31）

| 命令 | 结果 |
|---|---|
| `python tests/test_video_pipeline_round11.py`（新） | 13/13 通过（33.2 s，含真实 E2E） |
| `python tests/test_production_gates.py` | 79/79 通过 |
| `python tests/test_m5_asr_gate.py` / `test_m5_asr_boundary.py` | 10/10、27/27 通过 |
| `python tests/test_m5_motion_integration.py` | 112/112 通过 |
| `python tests/test_m5_evidence.py` | 73/73 通过 |
| `python tests/test_engine_registry.py` | 22/22 通过 |
| `python tests/test_easel_runtime_safety.py` | 20/20 通过 |
| `python tests/test_m5_compose_recovery.py` | 5/5 通过 |
| `python tests/test_m5_pronunciation.py` / `test_narration_policy_and_pauses.py` | 9/9、12/12 通过 |
| `python tests/test_m5_media_use_workflow.py` / `test_brief_to_m5.py` / `test_s4_stages.py` | 38/38、27/27、12/12 通过 |
| `python tests/test_material_needs_gate.py` / `test_e2e_creator_journey.py` | 7/7、5/5 通过 |
| `python tests/test_account_dna.py` / `test_m5_authored_motion_boundary.py` | 45 通过（2 项既有 Easel catalog 跳过）、7/7 通过 |
| `python scripts/run_ci_tests.py --verify-coverage` | 212/212 套件已登记 |
| `python scripts/dev_check.py` | 12/12 通过（repo_policy、secrets、subprocess、docs、i18n、doc freshness、branch registry、governance ledger、basic tests、whitespace） |
| `gh pr checks 559`（v1 代码提交，run `52936621949`） | Repo policy checks pass（18 s）；Tests (ubuntu-latest) pass（3m16s）；Tests (windows-latest) pass（4m8s） |

## 5. 仍 `NOT_RUN` / 未做 / 已知限制

- **T4**（统一 Project/Run ledger + receipt schema 收敛）与 **T5**（Workbench Project Host + CLI）本轮未做，`NOT_RUN`。
- **真实本地 ASR 识别**：本机未安装 pinned whisper.cpp 运行时，也无 `faster_whisper` / `whisper` 包；因此本机实际走的是 `auto` → `NOT_RUN` 证据路径。检测器接入仅以注入/桩验证（`AsrDetectorPolicyTests`），未做真实 whisper 推理。
- **HyperFrames 0.10.75 实时渲染**：T3 只验证了 `hyperframes` 的 shot-spec 计划生成；本机未配置 `CONTENTOPS_HYPERFRAMES_CLI` / `CONTENTOPS_GSAP_FILE`，未执行 HyperFrames 渲染。Pillow 路径已真跑。
- **Remotion / Manim / Huashu 渲染与 visual film gate 实跑**：未在真实项目上复跑（Huashu 门仅单测桩验证选择逻辑）。
- **自动生成 shot spec 的节奏门**：自动卡片画面进展条过细，`video_eval` 5 fps 采样下活跃帧比率为 0、静帧停驻 > 2.0 s（本机实测 4 s 样片）。这是 `rhythm_*` 质量门的真实反馈，不是 T3 阻断；要在账号项目上通过 QC 的节奏检查，仍需在 shot spec 中加入受控的大面积状态变化或真实动态素材。本轮 E2E 用带动态的源素材（`motion: none` + 动态视频资产）走通链路，未改动节奏门阈值。
- **Windows 长路径回滚**：在原型失败路径中观察到事务回滚把失败候选归档到 `work/video-transactions/<id>/failed/<sha>/...` 时可能超过 260 字符（`WinError 206`），会掩盖原始阻断原因并中止回滚。属既有事务实现问题，本轮未改，记为后续项。
- **真实 provider / 发布 / 人审**：未调用 MiniMax 或任何付费 provider；未发布；`human_review` 保持 `PENDING_FOUNDER_REVIEW`；`production_ready` / `publish_authorized` 恒为 `false`。
- **GitHub CI**：T1–T3 代码提交推送后 `gh pr checks 559` 三项全部通过（见 §4；后续仅追加本报告文字修订）。

## 6. 再触发复核（Round 11 提示词在 head `bdba92db` 复跑，2027-01-01）

- **触发情况**：Orca 自动化再次以「Round 11 · 线路纠正实现 T1–T3」触发本分支。此时分支已在 `bdba92db`（Round 15 收尾），T1–T3 已在 Round 11 实现（`45ce93f7`，报告 `a66d5c45`）并在 Round 15 验收报告逐项判 **PASS**；T4/T5 已在 Round 12（`982de901`）交付。**本轮未新增代码**，只做当前 head 的复核并记录证据。
- **head `bdba92db` 实测（2027-01-01，本机 Windows / Python 3.13.15 / FFmpeg on PATH / Pillow 12.3.0）**：

| 命令 | 结果 |
|---|---|
| `python tests/test_video_pipeline_round11.py`（T1–T3 专用套件，含真实 E2E 与真实 pillow-ffmpeg 自动计划） | 13/13 OK（49.7 s） |
| `python tests/test_production_gates.py` | 79/79 OK |
| `python tests/test_m5_asr_gate.py` / `tests/test_m5_asr_boundary.py` | 10/10、27/27 OK |
| `python tests/test_m5_compose_recovery.py` / `tests/test_easel_runtime_safety.py` / `tests/test_engine_registry.py` | 5/5、20/20、22/22 OK |
| `gh pr checks 559`（run `52976200576`） | Repo policy checks pass；Tests (ubuntu-latest) pass；Tests (windows-latest) pass |

- **代码抽查（head `bdba92db`）**：`scripts/production_gates.py` 的 `NARRATION_CHOICES = ("minimax-clone", "sapi", "existing")`，`runtime_readiness` 按策略探测本地检测器（仅 `local` 策略无检测器时 `LOCAL_ASR_DETECTOR_REQUIRED`）；`src/contentops/media/asr_detector.py` `POLICIES = ("auto", "local", "not-run")`，探测 pinned whisper.cpp / `faster_whisper`（`CONTENTOPS_FASTER_WHISPER_PYTHON`）/ `whisper`；`src/contentops/workflow/renderer_route.py` 默认 `ffmpeg` 合成、`easel` 仅显式 `compose.engine` 才用；`m5_storyboard_stage.py` / `m5_review_stage.py` 记录 `recorded_renderer(...)`（无硬编码 `"engine": "easel"`）；`motion_planner.py::build_auto_plan` 对 `contract == "shot-spec"` 引擎分派 `_build_shot_spec_plan`。
- **工作区卫生**：本轮开始时唯一未提交改动是 `runtime/easel-workbench-frontend-build.json`（此前本机构建重新生成的前端构建回执，含主机绝对路径，非本票产出），已还原为已提交版本且未提交。
- **仍 `NOT_RUN`（与 §5 一致，后续轮次状态另注）**：Round 11 当轮 T4/T5 为 `NOT_RUN`（其后 Round 12 已交付、Round 15 已验收）；Round 11 当轮真实 ASR 推理为 `NOT_RUN`（Round 15 §B 已用 faster-whisper 1.2.1 `tiny`/`small` 实测）；M5 流水线内 HyperFrames 实渲仍未配置 `CONTENTOPS_HYPERFRAMES_CLI` / `CONTENTOPS_GSAP_FILE`（Round 15 §D 以 HF 0.10.75 直接重渲验证过渲染器本身）；真实付费 provider、发布、人审签署仍未执行，`production_ready` / `publish_authorized` 恒为 `false`，`human_review` 保持 `PENDING_FOUNDER_REVIEW`。
