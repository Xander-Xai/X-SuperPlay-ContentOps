---
status: experiment
canonical: false
issue: "#550"
date: 2026-12-31
round: "Round 13 · T7 证据/权利账本 + 素材闭环 · T8 合规门禁/安全区/标题封面先行 · T9 48h 数据回流 · Claude Code · claude-opus-5 · effort max · 2026-12-31"
---

# #550 Round 13 · T7 证据/权利账本 + 素材闭环 · T8 合规门禁/安全区/标题封面先行 · T9 数据回流（2026-12-31）

> 依据：[视频生产线路纠正 + 工作台蓝图规范](2026-12-31-video-pipeline-correction-spec.md)（§2 线路、§5 票 T7–T9），[Round 11 报告](2026-12-31-round11-pipeline-fix-report.md)（T1–T3），[Round 12 报告](2026-12-31-round12-workbench-host-report.md)（T4–T6 与 §7 接手点）。分支 `feat/550-round2-material`（Draft PR #559）。
>
> 约束执行：仅 Claude Code；未调用 Codex；未合并 main；未自动批准 human review；未发布；未调用付费 provider；未改 `.runtime/easel-v030/` 与 `Easel/`；未提交私有素材/凭据；后台子进程均经 `scripts/process_utils.py`；仓库未新增第三方依赖（faster-whisper 只装在隔离 host venv，见 §1.4）。所有产出仍为本地证据：`production_ready` 仅由具名人工签名置位，`publish_authorized` 恒为 `false`。
>
> 协同说明：本轮同一 worktree 有另一个并行 Claude 会话同时在做 T7–T9（Orca 重复触发）。两个会话约定分开文件所有权后合并：对方完成 T7（证据/权利账本、material-needs 生成器、模拟录屏链、media_use NOT_RUN、ASR 探测代码）与 T8 主体（合规门禁、安全区地板、工作台命令）；本会话完成 T9（48h 数据回流）、标题/封面先行（brief 交付物）、安全区数值与来源校正、ASR 隔离运行时与 lock/文档、集成验证与提交。以下统一按票叙述，不区分作者。

## 0. 一句话结果

T7/T8/T9 三项全部落地，全部为离线、本地、只读推导或显式 NOT_RUN：T7 新增统一 **Evidence/Rights ledger**（`contentops.evidence-rights-ledger/v1`，claim↔source↔permission、asset↔license/provenance/checksum/generated/simulated），并接入项目账本（`rights` 段 + 10 个新回执 kind：`evidence-rights-ledger`、`source-permissions`、`media-rights-review`、`evidence-pack`、`material-needs`、`material-plan`、`simulated-recording-source`、`simulated-recording-chain`、`compliance-gate`、`video-feedback-48h`；KINDS 24 → 34）；新增 `material-needs.json` 生成器（`contentops.material-needs/v1`）；media_use 在无可信锁的 clean checkout 上**显式 NOT_RUN 回执**而不是报错或静默；1024 的「未来智能成片作为模拟录屏素材」沿 capture-plan → assets → claims 正式链走通并每处标注模拟；本地 ASR 用隔离 venv 装上 **faster-whisper 1.2.1**（`runtime/faster-whisper.lock.json`），`asr_detector` 经 `CONTENTOPS_FASTER_WHISPER_PYTHON` 可发现并真实转录了一个 4.5 s 语音素材。T8 新增**独立合规门禁**（6 步自检 + 平台词库占位 + AI 内容标识），接在 `copy_review` 之后 / `video_deliver` 交付之前硬阻断；**安全区**按 Round 9 §4.1 `strict_union` 参数模型把双账号 DNA 上调为底 480 px/顶 240 px/侧 0.1667，并加 shot-spec 地板校验与配置来源；brief 现在**必带** `hook_formula`（6 选 1 枚举）+ 标题 + 封面文案。T9 新增离线 **48h 指标回流**（3 秒留存/完播/平均播放/评论关键词）→ ANALYSIS（同长度分档描述性对比，无绝对阈值）→ LEARNING_FEEDBACK 反馈模板，接入现有 `.local/platform-learning` 存储与 `video_metric_intake` 的离线约定，不自动发布。

## 1. T7 证据/权利账本 + 素材闭环

### 1.1 统一 Evidence/Rights ledger

新增 `src/contentops/evidence/rights_ledger.py`（`contentops.evidence-rights-ledger/v1`，从项目文件只读推导）与 `scripts/evidence_rights_ledger.py`：

- **claim ↔ source ↔ permission**：读 `script/claims.json` / `script/claim-map.json`，把每个 claim 的 artifact 引用解析到 `sources/assets.json` 资产、`receipts/source-artifacts.json` 或 `project.yaml source_refs`、`00_brief/source-permissions.json` 的 permission；给出 `EVIDENCE_BACKED` / `DISCLOSURE_ONLY` / `PROBLEM` / `NOTICE`。引用不可解析、permission 不能作为证据、资产被标 generated/simulated 却 `evidence_capable: true` 都是 problem。
- **asset ↔ license / provenance / checksum / generated**：每个资产记录 `sha256_recorded` 与重算的 `sha256_actual`、`checksum_ok`、`permission`、`generated`、`simulated_recording`、`real_recording`、`license`/`attribution`（含 `media-rights-review` 的 `license_id`）、`provenance`（origin/notes/source_ref/usage_scope）、`rights.valid`。**generated/simulated 永远 `evidence_capable: false`**（即使清单写 true 也报 problem）；simulated 资产必须 `real_recording: false`、`generated: true` 且带「模拟/simulated」标注。
- **与 ledger 集成**：`src/contentops/ledger/project_ledger.py` `build_ledger()` 增加 `rights` 段（schema/ok/summary/problems/generated_assets/simulated_recording_assets）；`ledger/receipts.py` 新登记 `evidence-rights-ledger`、`source-permissions`、`media-rights-review`、`evidence-pack`、`material-needs`、`material-plan`、`simulated-recording-source`、`simulated-recording-chain`、`compliance-gate`、`video-feedback-48h`；`STAGE_ORDER` 增加 `compliance`（copy_review 之后）与 `metrics`。未注册 schema 仍按 fail-closed `unregistered / ok=None`。
- 工作台新增只读命令：`python scripts/workbench.py rights <project>`（`ProjectHost.evidence_rights`）。

CLI：`python scripts/evidence_rights_ledger.py show|check --project projects/<slug> [--write] [--json]`（`--write` 只落 `receipts/evidence-rights-ledger.json` 派生记录，不批准、不发布）。

**证据**（真实项目 `projects/e2e-1024-simulated-recording-r8`）：`check` → `assets 2 (evidence-capable 0, generated 2, simulated 2)`、`claims 1 (disclosure-only 1)`、`result OK`，写入 `receipts/evidence-rights-ledger.json`；ledger 分类 `evidence-rights-ledger OK / material-plan SATISFIED / simulated-recording-chain OK / qc-canonical FAIL`（最后一项是 Round 8 已存在的 `real_source_duration_ratio=0` 实测门禁，非本轮改动）。

### 1.2 `material-needs.json` 生成器

两个真实账号 DNA 都是 `material_plan_required: true`，此前没有生成器，只能手写。新增 `src/contentops/workflow/material_needs.py` + `scripts/material_needs.py`：

- `generate --project <slug> [--write] [--force] [--json]`：从 `script/script.json`（`visual_shots` 优先，其次 `lines`）、`script/storyboard.json`、`script/lines.json` 取已写好的 beat；`script/capture-plan.json` 的 `evidence_need`/surface 与 `sources/assets.json` 的 type 决定**期望证据**；产出 `contentops.material-needs/v1` 的 `beats`：`beat_id`、`material_need`（`direct_observation` / `explanation` / `decoration`）、`expected_evidence`（`RECORDING|SCREENSHOT|DOCUMENT|DIAGRAM|CARD|GENERATED_SUPPORT`）、可选 `asset_id` / `description` / `claim` / `capture_route`。
- 保守规则：`direct_observation` 只接受可捕获资产（RECORDING/SCREENSHOT/DOCUMENT），generated/simulated 资产永远不满足直接观察；`explanation` → DIAGRAM/卡片/生成支持；无 claim 无资产的过渡 beat → `decoration`；不发明缺失字段。
- 默认 dry-run；已有不同 `material-needs.json` 不带 `--force` 拒绝覆盖；`check` 校验结构。`--write` 后可直接过现有的 `require_material_needs` / `stage_material_plan` 门。

**证据**：`python scripts/material_needs.py generate --project projects/e2e-1024-simulated-recording-r8 --write` → 1 beat（`S-SIM-REC` → `explanation / GENERATED_SUPPORT / sim-recording-fi-r3`，WRITTEN）；`require_material_needs` PASS；`stage_material_plan` → `present=true, satisfied=1, unsatisfied=0`，写 `receipts/material-plan.json`。

### 1.3 素材获取闭环（media_use 显式 NOT_RUN）与 1024 模拟录屏正式链

- **media_use 降级**：`src/contentops/workflow/m5_media_use_stage.py` 在 adapter `status().available` 为 false（clean checkout 缺可信 runtime lock → `DEPENDENCY_UNVERIFIED`）时，写显式 `NOT_RUN` 回执 `receipts/media-use-stage.json`（`state: NOT_RUN`、`not_run_reason: MEDIA_USE_RUNTIME_NOT_TRUSTED: <runtime_state>`、`reasons`、每个请求 `state: NOT_RUN`）并返回 `{"state": "NOT_RUN", "count": 0}`——不再整段失败，也绝不静默当作成功或证据。`media_use_adapter.py status` 本身仍报 `runtime_state: DEPENDENCY_UNVERIFIED` 与原因。
- **1024 模拟录屏链**（用户授权：未来智能 Round 3 成片作为 1024 模拟录屏素材，仅模拟）：`src/contentops/media/simulated_recording.py` + `scripts/simulated_recording.py check --project <slug> [--write]` 校验项目 `simulated_recording: true / real_recording: false`、capture-plan 无任何 `direct_observation` 节拍、simulated 资产 `generated: true / evidence_capable: false / real_recording: false` 且带模拟标注、sha256 与字节一致、引用模拟素材的 claim 必须是 disclosure-only（`claim_basis`/`disclosure_only`/`non_evidence`）。`visual_route._MATERIAL` 把 `SIMULATED_RECORDING(_EDIT)` 映射为 `GENERATED_SUPPORT`（绝不进 CAPTURE_ROUTES），`_material_route` 对错标模拟资产抛 `SIMULATED_RECORDING_MISLABELED`。
- **正式链实跑**（`projects/e2e-1024-simulated-recording-r8`）：`script/material-needs.json`（§1.2）→ `require_material_needs` PASS → `stage_material_plan` 1/1 满足 → `validate_capture_plan` 返回 `[]`（31 节拍）→ `simulated_recording.py check --write` OK（31 capture beats、2 simulated assets、1 disclosure claim、`real_recording=false`、`production_ready=false`）→ `evidence_rights_ledger.py check --write` OK。新落盘 4 个文件：`script/material-needs.json`、`receipts/material-plan.json`、`receipts/simulated-recording-chain.json`、`receipts/evidence-rights-ledger.json`。**每处都标注「模拟录屏素材（来自未来智能成片），非真实线上操作录屏」**；`evidence_capable` 资产 0 个；既有 `qc-report-*` 的 `real_source_duration_ratio=0` FAIL 保持不变——真实素材比例仍是 0%，本链不把它算作证据或真实素材。

### 1.4 本地 ASR：faster-whisper 隔离运行时（安装 + 探测 + 真实转录）

- **安装**：`uv venv D:/Toolchains/faster-whisper/1.2.1`（Python 3.13.15）+ `faster-whisper==1.2.1`（附带 ctranslate2 4.9.5、numpy 2.6.0、tokenizers 0.23.3、onnxruntime 1.32.0、huggingface_hub 2.9.0 等 24 个包）。**`av` 固定 17.1.0**：默认装的 av 19.1.0 的 `av.open()` 不再接受 faster-whisper 1.2.1 传入的 `metadata_errors` 关键字（实测 `TypeError`），17.1.0 是接受该关键字的 cp313 wheel。lock 记录：`runtime/faster-whisper.lock.json`（版本、venv 位置、包清单、av pin 原因、启用方式、模型下载约定，格式沿用 `runtime/manim.lock.json` 的 host toolchain 约定）。
- **发现**：`src/contentops/media/asr_detector.py` 增加 `CONTENTOPS_FASTER_WHISPER_PYTHON` 探测（子进程 import faster-whisper 并读版本，只读、不联网、不安装；带 probe 缓存）与 `_configured_python_transcriber`（经 `process_utils.hidden_run` 在隔离解释器里转录）。顺序仍是：pinned whisper.cpp → 配置的 faster-whisper 解释器 → 当前解释器里的 faster_whisper/whisper 包 → 显式策略（`auto` 记 NOT_RUN，`local` 拒绝）。没有该环境变量时行为不变：`probe_local_detector` → `available: false`，原因写清。
- **实测**（2026-12-31，本机）：
  - 设 `CONTENTOPS_FASTER_WHISPER_PYTHON` → `probe_local_detector` 返回 `{"available": true, "kind": "faster-whisper", "version": "1.2.1", ...}`；不设 → `available: false`（显式原因）。
  - `asr_detector.local_transcriber(...)` 返回可调用 → 对 `projects/easel-review/assets/voice/shot_00.wav`（4.5 s）用 `CONTENTOPS_LOCAL_ASR_MODEL=tiny` 真实转录成功：文本「今天實測一個號稱能跑通A字媒體流水線的開員項目」，`model: faster-whisper:tiny`，CPU 6.1 s。
  - **`small` 模型（默认）真实转录 NOT_RUN**：模型权重从 Hugging Face 下载在本机停在 ~270 MB 未完成（两次尝试都未下完），未得到完整转录结果。
- 文档：`docs/ASR-BACKCHECK.md` 增加「Local detector runtime: isolated faster-whisper」一节并更新 Last verified；`docs/PRD-ANIMATION-SKILLS-INTEGRATION(.en).md` 头部补记安全区变更。
- **TTS 选型（CosyVoice / F5-TTS / Chatterbox）**：本轮 **NOT_RUN**——未安装、未实测；留待下一轮。
- 重复安装清理：并行会话在同一 `D:/Toolchains/faster-whisper/` 下另建过一个 venv（`venv/`，同版本 1.2.1）+ `install.log`；已移出到任务临时目录 `D:/Temp/AI-Agents/claude/t7-asr-2026-12-31/duplicate-venv-peer`（未删除，待按临时目录生命周期审计）。

## 2. T8 合规门禁 + 安全区修正 + 标题/封面先行

### 2.1 独立合规门禁（6 步自检 + 平台词库占位 + AI 内容标识）

新增 `src/contentops/compliance/gate.py`（schema `contentops.compliance-gate/v1`）+ `scripts/compliance_check.py`：

- **六个步骤**（每步独立，全部要过）：`script`（脚本：有稿、首句不是「大家好/我是/欢迎来到…」自报家门、有 `hook_formula`、词表命中）、`narration`（口播：每行有旁白、claim 引用能在 `script/claims.json` 解析、词表命中）、`visuals`（画面：直接复用 T7 权利账本 `build_evidence_rights` 的 problems；`sources/assets.json` 必须存在）、`subtitles`（字幕：有字幕文件或每行有 caption、非空、词表命中）、`comments`（评论：必须在 checklist 里声明 `comment_guidance` 评论/置顶策略）、`publish_settings`（发布设置：有标题、有封面文案、**AI 内容标识**、平台列表、人工签署）。
- **机器检查 + 人工证言**：`compliance/checklist.json`（`contentops.compliance-checklist/v1`，模板 `config/compliance/checklist-template.json`）里每步一条具名、带日期（不得未来）的 `attestations.<step>: {by, at}`；AI 标识 `ai_content_label: {declared: true, value ∈ AI_GENERATED|AI_ASSISTED|NOT_AI, label_text}`（AI 生成/辅助必须有 `label_text`）。缺失、未签、无日期、占位都算 blocker，**永远不默认通过**。
- **平台差异词库占位**：`config/compliance/platform-wordlists.json`（`status: PLACEHOLDER`，`platforms.{douyin,xiaohongshu,kuaishou,bilibili,shipinhao}.terms = []`，`reviewed_by: null`）。空列表只表示「扫描跑了、没命中已录词」——报告显式带 `wordlist.status/placeholders`，不声称平台规则；向任一平台 `terms` 加词后命中即 blocker（测试覆盖）。
- **证据化**：报告含 `state (PASS|FAIL)`、`steps[].blockers`、`step_summary`、`inputs`（checklist/brief/script/claims/assets/wordlist 的 sha256）与 `input_sha256`、`production_ready:false`、`publish_authorized:false`。`--write` 落 `receipts/compliance-gate.json`（ledger 已登记 `compliance-gate` kind，`_state_and_ok` 以 `state == PASS` 判通过）。
- **硬阻断挂钩**：`scripts/production_gates.py` 的 `check()` 在 `copy_review` 之后紧跟 `compliance` 一行（仅对 `00_brief/brief.json` 为 router `contentops.content-brief/v1` 或存在 `compliance/checklist.json` 的项目生效；graphic brief schema 不纳入；不含该行的旧项目保持历史 gate 集合）；`scripts/video_deliver.py` `pack()` 在非 diagnostic 交付前检查同一门禁，失败抛 `COMPLIANCE_GATE_BLOCKED`。工作台新增只读 `python scripts/workbench.py compliance <project>`（`ProjectHost.compliance`）。
- 既有 `GATES` 元组未加入 compliance（peer 测试断言「未 scope 项目不出 compliance 行」），顺序由 `check()` 中 `copy_review` 下一行保证。

**测试** `tests/test_compliance_gate.py`（13）：完整项目过 6 步并 PASS；scope 只认 router brief / checklist；缺 checklist/证言/AI 标识失败；自报家门开头 blocker；词表命中 blocker；缺标题/封面 blocker；generated 资产标 evidence 时 visuals blocker；CLI 写回执且 ledger 能分类；scoped 项目的 `production_gates.check` 在 `copy_review` 后紧接着出 compliance 行；host.compliance 只读；DNA 安全区值；config 是地板来源；低于地板的 DNA-styled spec 被 `SHOT_SPEC_SAFE_ZONE_FLOOR` 拒绝。
**现有项目无签署的真实 PASS 合规回执**：`python scripts/compliance_check.py --project projects/e2e-1024-simulated-recording-r8 --json` → `checklist_present: false`、FAIL（无 checklist，门禁按设计 fail closed）；模板已备。

### 2.2 安全区修正：DNA `margin_v_px 120 → 480`，顶部/两侧按已查口径

- **数值与来源**（`research/animation/2026-12-31-round9-retest-report.md` §4.1 参数模型 `strict_union` 有机贴组合，1080×1920）：**底 480 px = 25%**（原 120 px = 6.25%）；**顶 240 px = 12.5%**（新增 `top_margin_px`）；**侧 180 px = 0.1667**（`side_margin_ratio`，保守取右缘 180 px，同时覆盖左缘 120 px 的要求）；按钮列 x≥900、y≥840 作为版式约束记在配置里。来源是公开资料整理的**参数模型**、不是平台官方像素表，真机复核仍 `NOT_RUN`；DNA 里写明 `profile` / `basis` / `floor_note`，可按账号改。
- **配置**：新 `config/platforms/video-safe-zone.json`（`contentops.video-safe-zone/v1`）：`vertical.{min_bottom_pct:25.0, max_bottom_pct:35.0, min_top_pct:12.5, min_side_pct:16.67, bottom_px_range:[480,672], top_px:240, side_px:180}`、`verification_status: DESK_RESEARCH`、`parameter_model: strict_union organic profile`、来源与「非官方数值、真机 NOT_RUN」说明、按平台同值（`by_platform` 五平台）。
- **代码同步**：
  - `src/contentops/media/shot_engine.py`：`style_from_account_dna` 导出 `safe_area.top_pct`（来自 `top_margin_px`/height，带 provenance；无该字段的旧 DNA 不导出 top_pct）；`validate_shot_spec` 对带 `dna` 溯源（`contentops.dna-style/v1`）的竖屏 spec 校验 `config/platforms/video-safe-zone.json` 的地板，违反抛 `SHOT_SPEC_SAFE_ZONE_FLOOR`；`check_account_dna_style` 用 `enforce_safe_zone_floor=False` 仍只报命名不匹配；`safe_zone_profile()` 读配置。
  - `src/contentops/media/animation_backend.py`：`hook_visual_contract` 的 `margin_v_px` 上限 clamp 400 → 700（覆盖 480–672 的 25–35% 区间）。
  - `scripts/shot_spec_dna.py`：文档同步（export 含 `top_pct`、check 走地板）。
  - **派生文件再生成**：`projects/x-superplay-1024/easel.yaml`、`projects/x-superplay-future-intelligence/easel.yaml` 用 `scripts/export_easel_yaml.py` 重新生成（`margin_v_px 480 / side_margin_ratio 0.1667`）；`runtime/easel-workbench-overlay.json` 的 `generated_profiles.digests` 更新两个 `style.md` 摘要（`overlay.digests` 未动，沿用 2026-12-30 同步先例）；`python scripts/check_account_dna.py` → PASS（3 账号）。
- **影响面（逐项测试）**：`tests/test_shot_spec_dna.py` 8 OK、`tests/test_animation_backend.py` 47/47、`tests/test_compliance_gate.py` 13 OK、`tests/test_easel_workbench_overlay.py` 46/46（修好 profile 摘要后）、`tests/test_account_dna.py` 45 passed/2 skipped、`tests/test_account_discovery.py` 23 OK、`tests/test_engine_registry.py` 22、`tests/test_easel_offline_task.py` 19/19、`tests/test_style_samples.py` 5 OK、`tests/test_s4_stages.py` 12、`tests/test_reviewed_caption_lanes.py` 19 OK。**未重渲**：既有成片/spec（Round 3/9 的 `bottom_pct 6.25`、`top_pct 5`）仍是旧值历史文件；用新 DNA 重新导出/校验的 spec 会因低于地板被拒（有意），重渲与 360px 目检 `NOT_RUN`。

### 2.3 标题/封面先行：Brief 必带 `hook_formula` + 标题 + 封面文案

新增 `src/contentops/routing/brief_deliverables.py`（6 个 hook 公式枚举，取自 pinned Easel v0.3.0 的 `skill-hook-generator/references/hook-formulas.md`）：`number_led`（数字领衔）、`contrarian`（逆向认知）、`personal_transformation`（个人蜕变）、`authority_steal`（权威借势）、`admission`（自我坦白）、`future_shock`（未来冲击）。

- Brief 包（`00_brief/brief.json`，`contentops.content-brief/v1`）新增顶层字段：`hook_formula`（6 选 1）、`title`（单行 ≤100 字）、`cover: {main_text（单行 ≤40 字，必填）, conflict_line（可选 ≤60 字）}`——对应 DNA qc「封面留白≥30%，单行主标题，底部一行冲突句」。
- **缺失即拒**（命名 code）：`HOOK_FORMULA_MISSING/INVALID/UNKNOWN`、`TITLE_MISSING/INVALID/MULTILINE/TOO_LONG`、`COVER_MISSING/INVALID`、`COVER_MAIN_TEXT_MISSING/...`、`COVER_CONFLICT_LINE_...`。
- **门禁位置**：`validate_brief_package` 增加 `deliverables:` 失败项；`routing.handoff.check` 最先校验，缺交付物返回 `BRIEF_DELIVERABLES_INVALID`（连本地 preview 也拒）；`ContentRouter.start/select/resume` 经 `_require_deliverables` 拒绝 `BRIEF_INVALID`（USER_TOPIC 启动即要；HOTSPOT 可在 start 存下或 select 提供）；`content_digest` 把三者纳入已批准内容（审批后改标题/封面即 stale）；`content_route.py start/select/resume` 加 `--hook-formula --title --cover-main-text --cover-conflict-line`；`raw_video_inputs.prepare_raw_project` 与 `scripts/router_e2e.py` 显式提供；`handoff_record` 带入 handoff。
- **测试** `tests/test_brief_deliverables.py`（10/10）：6 公式封闭枚举；完整交付物通过、逐字段缺失/非法命名 code；`compose_deliverables` 不发明字段；`validate_brief_package` 报告 deliverables 失败；`handoff.check` 对缺交付物（含 preview）拒绝、补齐后 PREVIEW_ONLY；`content_digest` 覆盖三者；router USER_TOPIC 缺失即拒 `BRIEF_INVALID`、带交付物写出并验证干净；HOTSPOT select 无交付物被拒、带交付物成功。
- 既有 brief/router 测试同步补齐交付物：`tests/test_content_router.py` 76、`tests/test_brief_to_m5.py` 27、`tests/test_script_draft.py` 24、`tests/test_s4_stages.py` 12、`tests/test_graphic_workflow.py` 36 全过。

## 3. T9 数据回流：48h 指标 → ANALYSIS → LEARNING_FEEDBACK

新增 `scripts/video_feedback_48h.py`（**离线**，无网络/登录/抓取/付费/发布）+ `tests/test_video_feedback_48h.py`（21 OK）+ `docs/FEEDBACK-48H-TEMPLATE.md`（模板与离线导入约定）。

- **intake（`import --input <file>`）**：输入 `contentops.video-feedback-48h-input/v1`：`platform`（douyin/bilibili）、`account`、`content_id`、`post_url`（必须是该平台规范视频 URL：抖音 `https://www.douyin.com/video/<数字>`、B站 `https://www.bilibili.com/video/BV<10位>`，无 query/fragment/尾斜杠）、`published_at`/`observed_at`（带时区；观测须落在 48h 窗口 **36–60 h**）、`duration_s`、`metrics: {retention_3s_pct 0–100, completion_rate_pct 0–100, avg_play_s 0–duration, plays/likes/comments 可选非负整数}`、`comment_keywords`（去空白/去重/截断 40 字/最多 50）、`organic: true`（必须字面 `true`，操作者声明；否则拒）、`source`（`creator_center_manual_export` / `creator_center_screenshot_transcription` / `creator_center_manual_reading` / `operator_manual_transcription`）。严格类型（布尔当整数拒）、范围、账号-平台白名单、`content-index.csv` 唯一已发布 video 索引（URL/发布时间一致）全部校验；相同输入重放 `REPLAYED`，同身份不同数值拒绝要求人工核对；单写者锁与现有 intake 共用。
- **存储（只在 gitignored `.local/platform-learning`）**：① `metric-snapshots.csv` 追加一行 `window=T+48H`、`metric_definition_version=creator_center_48h_v1`、`metric_source=native_manual`、`data_access=available`、`organic_paid=organic`，`avg_watch_time=avg_play_s`、`completion_or_retention=completion_rate_pct`、`views_or_reads=plays`，`notes` 只写来源与 sha256；② 48h 独有字段（`retention_3s_pct`、`avg_play_s`、`duration_s`、`comment_keywords`、`source`、`organic`、`input_sha256`）进 `feedback-48h/records.jsonl`（一行一规范 JSON）。`platform_learning_loop.WINDOW_HOURS` 增加 `"T+48H": (36, 60)`，因此现有 `platform_learning_loop.analyze(..., window="T+48H")` 也能用这些快照。**副作用**：`graphic_daily`/`graphic_operations` 的窗口集合按 `WINDOW_HOURS` 生成，图形流程因此多一个 T+48H 窗口；两个测试断言与 `graphic_daily` 的报错文案已随之更新。
- **ANALYSIS（`analyze --platform --account [--content-id]`）**：`contentops.video-feedback-48h-analysis/v1`，`stage: ANALYSIS`。**同长度分档**：`DURATION_BANDS = le_30s (0,30] / 31_60s (30,60] / 61_120s (60,120] / 121_300s (120,300] / gt_300s (>300]`；同 `(platform, account, window, definition, duration_band)` 为 cohort；始终给 cohort 统计（中位 3s 留存、完播、平均播放比、平均播放秒、时长、评论热词）。cohort ≥ `MIN_BAND_SAMPLE=5` → `DESCRIPTIVE_ONLY` + 逐条 `deltas_vs_band_median`；否则 `INSUFFICIENT_DATA`（`deltas_vs_band_median: null`）。**没有绝对阈值、没有通过/失败判定**；不同分档互不比较；`data_origin: LOCAL_USER_SUPPLIED_UNVERIFIED`、`network_used: false`、`production_authorized: false`、`publish_authorized: false`。报告写 `learning/feedback-48h/latest.json` 并按 report_id 归档 `history/`。
- **LEARNING_FEEDBACK（`template`）**：`contentops.learning-feedback-48h/v1`，`stage: LEARNING_FEEDBACK`。模板只**照抄 ANALYSIS 的事实数字**（分档、cohort n、中位数、状态），留空 `interpretation_hypothesis.response`、`next_single_variable.response`、`decision.{choice,reviewer,date,rationale}`（选项 `CONTINUE/ADJUST/PAUSE/INCONCLUSIVE`），固定 `guardrails`（无绝对阈值/无证据不立 claim/不自动发布/必须人审）、`human_review: REQUIRED`、`production_authorized:false`、`publish_authorized:false`；`template_from_dir` 在源数据摘要变化后拒绝。输出 `learning/feedback-48h/<report_id>.template.json|.md` 与 `latest.template.*`。
- **离线导入与人约定**（写在模块 docstring 与 `docs/FEEDBACK-48H-TEMPLATE.md`）：操作者从平台创作者中心手动读出 48h 数字（手动导出/截图转写）并转录为一个 JSON；这是操作者证言不是平台证明；不处理账号凭据/cookie；只在 `organic: true` 显式声明时记为 organic；一视频一窗口一文件；重放安全；人工填写反馈模板并由具名审阅签署；工具不发布任何内容。

## 4. 测试与门禁结果（本机，2026-12-31）

| 命令 | 结果 |
|---|---|
| `python tests/test_rights_ledger_materials.py`（新，T7） | Ran 17 tests, OK（权利账本 generated 标 evidence/模拟错标/校验和/未知 artifact；ledger 新 kind 与 rights 段；material-needs 生成覆盖每 beat、模拟资产不得作 direct_observation、拒绝覆盖；模拟链 OK/拒绝 direct_observation/无 disclosure claim/real_recording=true；media_use 不可信 runtime 显式 NOT_RUN；ASR 配置解释器探测） |
| `python tests/test_compliance_gate.py`（新，T8） | Ran 13 tests, OK（见 §2.1/2.2） |
| `python tests/test_brief_deliverables.py`（新，T8） | Passed 10/10（见 §2.3） |
| `python tests/test_video_feedback_48h.py`（新，T9） | Ran 21 tests, OK（import/重放/冲突/范围/类型/organic/窗口/账号平台/规范 URL/索引；1 vs 5 条分析的 INSUFFICIENT_DATA→DESCRIPTIVE_ONLY 与分档隔离；模板与 CLI；拒绝路径） |
| `python tests/test_shot_spec_dna.py` | Ran 8 tests, OK |
| `python tests/test_animation_backend.py` | 47/47 ok |
| `python tests/test_easel_workbench_overlay.py` | 46/46 ok（更新 `style.md` 摘要后） |
| `python tests/test_account_dna.py` / `test_account_discovery.py` | 45 passed, 2 skipped / 23 OK |
| `python tests/test_engine_registry.py` / `test_easel_offline_task.py` / `test_style_samples.py` | 22 / 19 of 19 / 5 OK |
| `python tests/test_production_gates.py` | Ran 79 tests, OK |
| `python tests/test_compliance_gate.py` 中 production_gates 集成 | 见上（compliance 紧跟 copy_review，仅 scoped 项目） |
| `python tests/test_brief_to_m5.py` / `test_content_router.py` / `test_script_draft.py` / `test_s4_stages.py` / `test_graphic_workflow.py` | 27 / 76 / 24 / 12 of 12 / 36 of 36 全过 |
| `python tests/test_project_ledger.py` / `test_workbench_host.py` / `test_workbench_web.py` | 14 / 22 / 15 OK |
| `python tests/test_material_needs_gate.py` / `test_m5_media_use_workflow.py` / `test_m5_asr_gate.py` / `test_asr_local.py` / `test_video_pipeline_round11.py` | 7/7 / 38/38 / 10 OK / 39 OK / 13 OK |
| `python tests/test_delivery_gate.py` / `test_video_platforms.py` / `test_reviewed_caption_lanes.py` | 14 / 49 of 49 / 19 OK |
| `python tests/test_video_metric_intake.py` / `test_metric_windows.py` / `test_manual_metrics.py` / `test_platform_learning_loop.py` | 5 OK / all passed / 15 OK / 16 OK |
| `python tests/test_graphic_operations.py` / `test_graphic_workflow.py` / `test_editorial_workspace_series.py` / `test_x_experience_ledger.py` / `test_x_learning_loop.py` | 12 OK / 36/36 / 8 OK / 95 OK / 42 OK |
| `python scripts/run_ci_tests.py --verify-coverage` | 219/219 套件已登记（新增 4 个 standalone：test_rights_ledger_materials、test_compliance_gate、test_brief_deliverables、test_video_feedback_48h） |
| `python scripts/dev_check.py` | 12/12 PASS（repo_policy、repo_secrets、untracked_projects、subprocess_policy、skill_references、docs_check、i18n_check、doc_freshness、branch_registry、governance_ledger、basic_tests、whitespace） |
| `python scripts/check_repo_secrets.py` | PASS（1572 tracked files，0 violations，107 allowlisted；含新暂存文件） |
| `python scripts/check_receipt_secrets.py` | PASS（base origin/main，71 existing，0 new） |
| `python scripts/check_subprocess_policy.py` / `check_repo_policy.py` | PASS / all pass |
| `gh pr checks 559` | 提交 `5a0c22b2`（run `52951987305`）：Repo policy checks pass（18 s）；Tests (ubuntu-latest) pass（2m34s）；Tests (windows-latest) pass（6m10s）——三项全绿 |

**CI 重跑记录（如实）**：报告文字提交 `ddbe98ce` 的 windows-latest 首跑在 `tests/test_ci_parallel_runner.py::test_pytest_mode_runs_through_pytest_and_classifies_skip` 失败（该测试在 temp 目录用 pytest 模式起并行 runner 跑两个合成套件，当时两个都报 failed）；它与本次改动无关——同一测试在代码提交 `5a0c22b2` 的 windows run 通过，且本提交只改了本节报告文字。`gh run rerun 52953098924 --failed` 后三项全绿（run `52953098924`：Repo policy checks pass 14 s；Tests (ubuntu-latest) pass 2m19s；Tests (windows-latest) pass 5m17s）。未修改该测试。

真实 CLI 冒烟（非 mock）：`evidence_rights_ledger.py check --write`、`simulated_recording.py check --write`、`material_needs.py generate --write`、`compliance_check.py --project projects/e2e-1024-simulated-recording-r8`、`workbench.py rights|materials`（输出见 §1–§2）；ASR 探测与转录见 §1.4。

**过程中修正**：并行会话为安全区取的数值（顶 154 px=8%、侧 0.07）不是本仓 Round 9 §4.1 已查口径；已改回 strict_union（240/480/0.1667）并同步 config、DNA、测试、easel.yaml、overlay 摘要与文档。`tests/test_graphic_workflow.py` 新增 5 行导致 `scripts/check_repo_secrets.py` 旧 allowlist 行号漂移（1094→1099），已更新行号而**未**加白名单。`compliance_scope` 收紧为不把 graphic brief 当视频 brief；`material-plan` / `simulated-recording-chain` 两个新回执补登记进 ledger。

## 5. 交付物清单

- **新增**：
  - T7：`src/contentops/evidence/rights_ledger.py`、`scripts/evidence_rights_ledger.py`、`src/contentops/workflow/material_needs.py`、`scripts/material_needs.py`、`src/contentops/media/simulated_recording.py`、`scripts/simulated_recording.py`、`runtime/faster-whisper.lock.json`；`projects/e2e-1024-simulated-recording-r8/{script/material-needs.json,receipts/material-plan.json,receipts/simulated-recording-chain.json,receipts/evidence-rights-ledger.json}`。
  - T8：`src/contentops/compliance/{__init__,gate}.py`、`scripts/compliance_check.py`、`config/compliance/{platform-wordlists,checklist-template}.json`、`config/platforms/video-safe-zone.json`、`src/contentops/routing/brief_deliverables.py`。
  - T9：`scripts/video_feedback_48h.py`、`docs/FEEDBACK-48H-TEMPLATE.md`。
  - 测试：`tests/test_rights_ledger_materials.py`、`tests/test_compliance_gate.py`、`tests/test_brief_deliverables.py`、`tests/test_video_feedback_48h.py`。
- **修改**：`config/accounts/x-superplay-{1024,future-intelligence}.json`（safe_zone）、`config/ci/test-suites.json`（+4 套件）、`scripts/{production_gates,video_deliver,content_route,raw_video_inputs,router_e2e,shot_spec_dna,workbench,graphic_daily,platform_learning_loop,check_repo_secrets}.py`、`src/contentops/{evidence/__init__,ledger/receipts,ledger/project_ledger,media/asr_detector,media/shot_engine,media/animation_backend,routing/{brief,handoff,router},workbench/host,workflow/{visual_route,m5_media_use_stage}}.py`、`projects/x-superplay-{1024,future-intelligence}/easel.yaml`、`runtime/easel-workbench-overlay.json`、`docs/{ASR-BACKCHECK,PRD-ANIMATION-SKILLS-INTEGRATION,PRD-ANIMATION-SKILLS-INTEGRATION.en}.md`、既有测试 `tests/{test_animation_backend,test_brief_to_m5,test_content_router,test_graphic_operations,test_graphic_workflow,test_s4_stages,test_script_draft,test_shot_spec_dna}.py`（补交付物/新窗口/新安全区值）。
- **未改**：`.runtime/easel-v030/`、`Easel/`、`runtime/easel-pins.json`、`runtime/easel.lock.json`。

## 6. 仍 `NOT_RUN` / 未做 / 已知限制

- **TTS 开源选型**（CosyVoice / F5-TTS / Chatterbox）：未安装、未实测，`NOT_RUN`。下一轮可先装一个隔离 venv 实测后填 `runtime/*.lock.json`。
- **faster-whisper `small` 模型真实转录**：模型权重下载未完成（停在 ~270 MB），`NOT_RUN`；`tiny` 真实转录已验证链路。模型权重不入库、不由 lock 校验。
- **media-use 可信运行时路径**：clean checkout 无可信锁 → 显式 `NOT_RUN`（receipts/media-use-stage.json）；真实 adopt/resolve/import 与运行时可信路径 `NOT_RUN`（未装/未配 lock）。
- **1024 真实录屏**：仍 0%；本轮只把已授权的**模拟录屏**素材正式走完 capture-plan → assets → claims 链。`real_source_duration_ratio=0` FAIL 不变。
- **合规门禁真实 PASS**：尚无任何项目签署 `compliance/checklist.json`，无真实 PASS 合规回执；门禁 fail closed 是有意行为。平台差异词库仍是空占位（`PLACEHOLDER`），不代表平台规则已调研。
- **安全区真机复核 / 成片重渲**：数值来自 Round 9 §4.1 参数模型（非官方像素表），真机 `NOT_RUN`；既有成片与 shot spec（旧 6.25% 底部）未重渲，360px 目检 `NOT_RUN`。
- **48h 真实平台数据**：无真实创作者中心数字导入（仅合成夹具测试）；离线 `NOT_RUN`。
- **Runbook**：新 CLI（evidence_rights_ledger / material_needs / simulated_recording / compliance_check / video_feedback_48h / workbench rights|materials|compliance）未写入 `docs/RUNBOOK.md`（Tier-1 双语文档）；本报告与各脚本 docstring 已记录用法。
- **Host 驱动整链 / 人审 / 发布 / 付费 provider**：同前几轮，`NOT_RUN`；`production_ready` 仅具名人工签名，`publish_authorized` 恒 `false`。
- **GitHub CI**：代码提交 `5a0c22b2` 的 `gh pr checks 559` 三项全绿（见 §4）；本报告若再有文字修订（含本条），仅需 docs/whitespace 类检查保持通过。

## 7. 剩余待办（交接）

1. TTS：装 1 个开源 TTS 隔离 venv 并实测（补 `runtime/*.lock.json`、`docs`）；faster-whisper `small` 模型下载完成后重跑 §1.4 的探测转录并替换 NOT_RUN。
2. 给真实项目签 `compliance/checklist.json`（6 步 + AI 标识 + 评论策略）并 `python scripts/compliance_check.py --write` 记录首个真实 PASS 合规回执；平台词库按平台人工录入。
3. 用新安全区重渲双账号成片做 360px 目检与真机复核；旧 spec 重新 `export` 并 `check`。
4. 真实 1024 录屏（目前 0%）与真实 48h 平台数字导入；`video_feedback_48h.py analyze/template` 出首个真实学习反馈。
5. 把新 CLI 写入 `docs/RUNBOOK.md` + `docs/RUNBOOK.zh-CN.md`（同一 PR 双语）。

## 8. 再触发复核（Round 13 提示词在 head `bdba92db` 复跑，2027-01-01）

- **触发情况**：Orca 自动化再次以「Round 13 · T7 证据/权利账本 + 素材闭环 · T8 合规门禁/安全区/标题封面先行 · T9 数据回流」触发本分支。此时分支已在 `bdba92db`（Round 15 收尾），T7–T9 已在 Round 13（代码 `5a0c22b2`，报告 `ddbe98ce`/`70537532`）交付，并在 Round 15 验收报告 §1 逐项判 **PASS**（T7–T9 分别缺真实录屏 / 真实签署 / 真实平台数据）。**本轮未新增代码**，只对当前 head 做只读复核并记录证据。
- **head `bdba92db` 实测（2027-01-01，本机 Windows / Python 3.13.15）**：

| 命令 | 结果 |
|---|---|
| `python tests/test_rights_ledger_materials.py`（T7） | Ran 17 tests, OK（0.38 s） |
| `python tests/test_material_needs_gate.py`（T7 门） | Passed 7/7 |
| `python tests/test_compliance_gate.py`（T8） | Ran 13 tests, OK（0.52 s） |
| `python tests/test_brief_deliverables.py`（T8 标题/封面先行） | Passed 10/10 |
| `python tests/test_shot_spec_dna.py`（T8 安全区） | Ran 8 tests, OK |
| `python tests/test_video_feedback_48h.py`（T9） | Ran 21 tests, OK（0.56 s） |

- **只读 CLI 冒烟（未写任何回执）**：

| 命令 | 结果 |
|---|---|
| `python scripts/evidence_rights_ledger.py check --project projects/e2e-1024-simulated-recording-r8` | `result OK`；assets 2（evidence-capable 0、generated 2、simulated 2），claims 1（disclosure-only 1）——模拟素材仍不计为证据 |
| `python scripts/material_needs.py check --project projects/e2e-1024-simulated-recording-r8` | `result OK (1 beats)` |
| `python scripts/compliance_check.py --project projects/e2e-1024-simulated-recording-r8`（不带 `--write`） | `state FAIL (scoped=False)`，退出码 1：缺 `hook_formula` / title / cover / `ai_content_label` 与 6 步具名 attestation；`wordlist PLACEHOLDER (placeholders=True)`——按设计 fail closed，无真实签署 PASS 回执，未写文件 |
| `python scripts/video_feedback_48h.py --help` | `import|analyze|template` 三个离线子命令就绪；数据口径 `LOCAL_USER_SUPPLIED_UNVERIFIED`，不自动发布 |

- **与 §6/§7 的差异**：§6/§7 是 Round 13 当轮的 NOT_RUN 快照；其后 Round 14/15 已补：faster-whisper `small` 真实转录 PASS（Round 15 §B）、Chatterbox 0.1.7 与 Piper 1.9.3 隔离安装完成但中文合成仍 `NOT_RUN`（Round 15 §A）、新 CLI 已写入 `docs/RUNBOOK.md` + `docs/RUNBOOK.zh-CN.md`（Round 15 §C）、双账号成片按新安全区重渲（Round 15 §D，`active_ratio` 下降待用户判断）、Host 驱动真实全链冒烟到 `QC_PASSED`（Round 15 §E）。仍未变：无真实平台 48h 数据、无真实 1024 录屏、无合规签署、无真机安全区复核、无生产旁白克隆音色、media-use 在 clean checkout 显式 `NOT_RUN`。
- **仍 `NOT_RUN`（Round 15 §3 的 9 项，本轮无变化）**：`production_ready` / `publish_authorized` 恒为 `false`，`human_review` 保持 `PENDING_FOUNDER_REVIEW`；不自动批准、不自动发布、不调用付费 provider。
- **CI**：`gh pr checks 559` 在 `bdba92db` 三项全绿；本追加提交只改本报告文字。
