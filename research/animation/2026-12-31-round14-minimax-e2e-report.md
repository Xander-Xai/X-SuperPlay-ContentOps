---
status: experiment
canonical: false
issue: "#550"
date: 2026-12-31
round: "Round 14 · 用 MiniMax 订阅旁白把完整视频工作流端到端打通 · Claude Code · claude-opus-5 · effort max · 2026-12-31"
---

# #550 Round 14 · MiniMax 订阅旁白端到端主链（2026-12-31）

> 依据：[视频生产线路纠正 + 工作台蓝图规范](2026-12-31-video-pipeline-correction-spec.md)（§2 线路）、[Round 11 报告](2026-12-31-round11-pipeline-fix-report.md)（T1–T3 官方链）、[Round 12 报告](2026-12-31-round12-workbench-host-report.md)（T4–T6）、[Round 13 报告](2026-12-31-round13-compliance-metrics-report.md)（T7–T9）。分支 `feat/550-round2-material`（Draft PR #559，head 起点 `70537532`）。
>
> 约束执行：仅 Claude Code；未调用 Codex；未合并 main；未自动批准最终人审（`human-review.json` 保持 `PENDING_FOUNDER_REVIEW`）；未发布；未安装或实测任何开源 TTS（CosyVoice / F5-TTS / Chatterbox 全部未动）；只调用 MiniMax **订阅**语音路径（`billing_guard` 每次 `SAFE_INCLUDED_PLAN`，`allow_payg: false`）；未改 `.runtime/easel-v030/` 与 `Easel/`；未提交私密素材/凭据；后台子进程均经 `scripts/process_utils.py`；未新增第三方依赖。
>
> 范围：选一个真实可跑的合规测试项目，用 **MiniMax 订阅旁白** 把 `make_content answer → check → run --mode STRICT`（`produce_video → m5_production → M5 stages → FFmpeg compose → qc_video → visual_qc → human-review pending`）端到端真跑到 `QC_PASSED`，并修掉挡路的代码/门禁/参数缺口。审计缺口 TTS 开源选型结论作废，不在本轮范围。

## 0. 一句话结果

**主链端到端真跑通并出片**：新合规测试项目 `projects/e2e-fi-fifo-minimax-r14`（`x-superplay-future-intelligence`，单处理位 FIFO 模型 10 句口播）经官方入口 `make_content.py answer → check（8/8 gate PASS）→ run --mode STRICT`，逐句真调 MiniMax **订阅** TTS（`credential_class: SUBSCRIPTION`，`billing_guard_verdict: SAFE_INCLUDED_PLAN`，临时系统音色 `Chinese (Mandarin)_News_Anchor`，`temporary_audition_only: true`，未伪造 `founder_primary_v1` 克隆），`m5_narration_stage` → `pillow-ffmpeg` shot-spec 动作卡片（10 镜，逐镜独立 DIAGRAM 源资产）→ FFmpeg 合成（烧录 SRT）→ `qc_video` **overall PASS**（节奏四项全 PASS）→ `visual_qc` **PASS**（`local_frame_sampling`）：**final 1080×1920 / 30 fps / 2665 帧 / 88.833 s / H.264+AAC**，`produce-video.json state=QC_PASSED`、`human-review.json PENDING_FOUNDER_REVIEW`、`production_ready=false`、`publish_authorized=false`。成片已复制到 `D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-31/round14/e2e-fi-fifo-minimax-r14.mp4`（sha256 `b33226fb4633a10afd3c431081c472c7319f7a79d73b3a7820a4eaedc2d3dd69`）。沿途发现并修掉 **8 个真实缺口**（Windows CLI argv 前缀导致 `resolve_base_url` 直接 `TypeError`；`make_content` 硬编码克隆音色且不转发 `narration_model/temporary/cost_budget`；`runtime_readiness` 只看 key 是否存在；ffmpeg concat 相对路径静默截断且退出码 0；FFmpeg 合成逐镜取整丢帧导致最终片比最后字幕短、QC 判 FAIL；Windows 事务回滚长路径 `WinError 206` 掩盖真实错误；两处回执写入绝对主机路径）。

## 1. 选的项目与题材

- **项目**：`projects/e2e-fi-fifo-minimax-r14`（新建的合规测试项目，`test_only: true`、`status: internal_review_only`；`account_slug: x-superplay-future-intelligence`，`content_type: technical_explainer`）。
- **题材**：单处理位 FIFO 排队模型 —— 到达都在第 1 秒，处理用时 4 s vs 6 s 让等待变成 3 s vs 5 s（10 句口播，自撰；数字只取自仓库自有模型的标准输出）。
- **证据与权利**：
  - `project.yaml source_refs` → `fifo-replay`：`projects/e2e-fi-fifo-evidence/sources/replay.json`（`CREATED_BY_OWNER`，真实模型输出 `[{"arrival": 1, "start": 4, "wait": 3}, {"arrival": 1, "start": 6, "wait": 5}]`，sha `65d1133553…`）。`make_content answer` 由 `ensure_inputs` 生成 `00_brief/evidence-pack.json` + `sources/source-refs.json`。
  - `script/claims.json`：1 条 claim `C-FIFO-01` → artifact `fifo-replay`，5 条 quote 均为 `replay.json` 的字面子串（`"arrival": 1`、`"start": 4`、`"wait": 3`、`"start": 6`、`"wait": 5`），`ClaimLedger.verify` 通过；措辞只写模型能支持的事实（“逻辑时间示例模型，非线上实测”）。
  - `script/material-needs.json`：10 个 beat 均为 `explanation / DIAGRAM`，逐 beat 对应 `fifo-diagram-L01…L10`（`stage_material_plan` 10/10 satisfied）。
  - `assets/diagram/fifo-diagram-L01..L10.png`：`scripts/prepare_visuals.py` 逐 beat 绘制的项目自有 DIAGRAM 草图（`permission: CREATED_BY_OWNER`，`sources/assets.json` 登记 sha256）。
  - 权利台账：`evidence_rights_ledger.py check` → `ok: true`，`assets 20（evidence_capable 0、generated 10）`、`claims 1（DISCLOSURE_ONLY）`、problems `[]`。
- **前置门禁记录（非创始人签发，如实标注）**：`00_preresearch` 五件套 + `preresearch.py approve`；`copy_review.py --approve`；reviewer 均为 `Orca Round 14 automation (Claude Code, test project)`，opinion 写明是自动化测试项目的 gate answer，不是 founder 签核。最终 `human-review.json` 未签、`production_ready=false`。
- **未走 router brief**：项目没有 `00_brief/brief.json`（router brief），因此 T8 compliance 门禁**不在本项目的 `make_content check` scope 内**（与 Round 11 E2E 夹具一致）；见 §6 阻塞说明。

## 2. 凭据与计费（只走 MiniMax 订阅）

| 检查 | 实测 |
|---|---|
| `resolve_credential()` | `credential_class: SUBSCRIPTION`，`credential_source: MINIMAX_API_KEY_ENV`（`MINIMAX_API_KEY` 以 `sk-cp-` 开头；`MINIMAX_SUBSCRIPTION_KEY` 未设置；`MINIMAX_CLONE_KEY` 未设置，克隆步骤从未尝试） |
| `mmx` 官方 CLI | `mmx 1.0.27`，`D:\Toolchains\npm-global\mmx.CMD`；`resolve_cli()` 在 Windows 返回 argv 前缀（node + `mmx-cli/dist/mmx.mjs`） |
| `resolve_base_url()` | `https://api.minimax.cn`（经 `mmx config show --output json`；见 §4 修复 1） |
| `billing_guard.evaluate("speech", "speech-2.8-hd")` | 首次：`SAFE_INCLUDED_PLAN`，quota interval 100% / weekly 87%；全部结束后：97% / 76% |
| 生成期 verdict | 每次真实调用 `SAFE_INCLUDED_PLAN`（逐行 receipt 记录 `quota_before/after`）；最终主链重跑为 `CACHE_ONLY_NO_NEW_AUTHORIZATION`（10/10 行缓存复用，`provider_calls: 0`、`provider_cache_hits: 10`） |
| `allow_payg` | `false`（`contentops.mplan_identity`；未使用任何 PAYG 凭据） |
| 真实请求数 | 共 **15** 次 `mmx speech synthesize`（全部订阅）：4 次 `Reliable_Executive` 探针 + 1 次 `Male_Announcer` 探针 + 1 次 `News_Anchor` 探针 + 4 次 `News_Anchor` 行探针 + 5 次项目成片新行（其余 5 行复用探针缓存）；0 次付费/PAYG |

## 3. 主链命令与结果（真实运行）

```powershell
# 1) 录入门禁答案（MiniMax 订阅 + 临时系统音色）
python scripts/make_content.py answer --project projects/e2e-fi-fifo-minimax-r14 `
  --account x-superplay-future-intelligence --asset-policy local-free `
  --avatar-intro no --avatar-outro no `
  --narration minimax-clone --narration-voice "Chinese (Mandarin)_News_Anchor" `
  --temporary-narration-voice --narration-model speech-2.8-hd --cost-budget-cny 0 `
  --motion pillow-ffmpeg --bgm none --asr-detector auto `
  --reviewer "Orca Round 14 automation (Claude Code, test project)" --opinion "..."
# 2) 预研审批 / 资产与脚本阶段（生成 master.md）/ 文案审阅（指纹绑定）
python scripts/preresearch.py approve --project projects/e2e-fi-fifo-minimax-r14 --reviewer ... --opinion ... --confirm
python scripts/copy_review.py projects/e2e-fi-fifo-minimax-r14 --approve --reviewer ... --opinion ... --confirm
# 3) 真跑 MiniMax 订阅旁白（10 行：5 行新调 + 5 行复用），并据实测时长生成 shot spec / shot plan
python projects/e2e-fi-fifo-minimax-r14/scripts/prepare_visuals.py --diagram --specs
# 4) 门禁 + 官方主链
python scripts/make_content.py check --project projects/e2e-fi-fifo-minimax-r14     # ok: true，8/8 PASS
python scripts/make_content.py run   --project projects/e2e-fi-fifo-minimax-r14 --mode STRICT   # exit 0
# 5) 账本与校验
python scripts/project_ledger.py refresh --project projects/e2e-fi-fifo-minimax-r14 --actor "..."
python scripts/project_ledger.py verify  --project projects/e2e-fi-fifo-minimax-r14  # OK · events 1 · head 5e8ab5b6b4b4
```

- `make_content.py check`：8 个 gate 全 PASS（`account` / `copy_review` / `evidence_links` / `asset_sufficiency` / `avatar_bookends` / `style_audio` / `runtime_readiness` / `precopy_research`）；`runtime_readiness.minimax_narration = {transport: official_cli, transport_resolvable: true, credential_class: SUBSCRIPTION, temporary_voice: true, voice: "Chinese (Mandarin)_News_Anchor"}`。
- `make_content.py run --mode STRICT`（最终一次，exit 0，约 3 分钟）：
  - `produce-video.json`：`state: QC_PASSED`、`mode: STRICT`、`technical_qc: PASS`、`visual_qc: PASS`、`video: project://final/e2e-fi-fifo-minimax-r14.mp4`、`video_sha256: b33226fb4633…`、`human_review: PENDING_FOUNDER_REVIEW`、`production_ready: false`、`published: false`；`provider_usage = {provider_calls: 0, provider_cache_hits: 10, cash_cost_cny: 0}`。
  - `m5-run.json` 阶段：`preflight READY`；`sources 1`；`media_use DISABLED`；`bgm_library DISABLED`；`claims 1`；`assets 20`；`material_plan 10/10 satisfied`；`script 10 lines`；`narration duration_s 88.846 / engine minimax_speech / provider minimax_temporary_system_voice`；`asr_backcheck NOT_RUN`（`detector_policy: auto`，`detector_source: none`，`manual_listening_required: true`，`blocks_human_review: false`）；`motion OK pillow-ffmpeg 10 shots`；`subtitles 10 cues`；`storyboard 10 shots`；`compose OK ffmpeg`；`qc overall PASS`；`visual_qc PASS`；`human_review PENDING_FOUNDER_REVIEW`。
  - `compose.json`：`composer: ffmpeg`、`subtitles_burned: true`、`subtitle_burn_evidence.method: ffmpeg_srt_burn/v1`（SRT sha `e770d5eb…`、video sha `b33226fb…`）。
  - `qc-report-e2e-fi-fifo-minimax-r14.json`：`overall PASS`、`currency CURRENT`、`graded_target project://final/e2e-fi-fifo-minimax-r14.mp4`；全部检查 PASS（仅 `narration_intelligibility` INFO `NEEDS_HUMAN`、`voice_quality_declared` INFO）。关键值：`rhythm_active_frame_ratio 1.0`（443/443 比较，min 0.50）、`rhythm_static_hold 0.0 s`（max 2.0）、`rhythm_pause_uniformity`（10 段，最短 0.36 s，最长 0.8492 s，spread 0.4892 → 非机械均一）、`rhythm_total_silence 0.0765`（6.795 s / 88.83 s，max 0.15）、`video_timeline_coverage decoded_frames 2665 / media_end_s 88.833333`、`real_source_duration_ratio PASS (0/0, EXPLANATORY floor 0)`、`voice_not_silence SIGNAL_OK_LISTEN_REQUIRED`、`subtitle_burned_or_track PASS`（burn evidence 绑定 SRT 与视频字节）。
  - `visual-gate.json`：`state PASS`、`gate_light green`、`gate_source local_frame_sampling`、`frame_sampling PASS`（`extraction_failures: 0`，10 镜×3 相 30 帧，`shot_content_qc.state VISUAL_PASS`，无 `REPEATED_SOURCE_WITHOUT_PURPOSE` 未决项）。
  - `human-review.json`：`state PENDING_FOUNDER_REVIEW`、`decision null`、`engine pillow-ffmpeg`、`production_ready false`。
  - `make-content.json`：`schema contentops.make-content-run/v1`、`mode STRICT`、`producer_state QC_PASSED`、`human_review PENDING_FOUNDER_REVIEW`、`production_ready false`、`publish_authorized false`。
  - 账本：`project_ledger.py refresh` → 33 个回执归档、追加 1 条 `checkpoint` 事件，head `5e8ab5b6b4b4`；`verify` OK；`workbench.py validate` → `ok: true, problems: []`（未登记 schema 列表 `asr-backcheck / inputs-bootstrap / minimax-speech / precopy-research` 如实列出）。

### 3.1 旁白（真实 MiniMax 订阅合成）

- 10 句、总长 **88.846 s**（`assets/voice/narration.wav` sha256 `fb993fa6…`，文本 sha `fc3468da…`）；逐句实测 `start/duration`：L01 0.000/6.908、L02 7.208/7.721、L03 15.229/9.810、L04 25.339/8.615、L05 34.254/8.313、L06 42.866/9.300、L07 52.466/8.011、L08 60.777/9.636、L09 70.713/8.533、L10 79.547/9.300（句间插入 `pause_seconds_for_text` 0.30 s）。
- `receipts/narration.json`：`engine minimax_speech`、`voice_provider minimax_temporary_system_voice`、`voice Chinese (Mandarin)_News_Anchor`、`model speech-2.8-hd`、`temporary_audition_only true`、`voice_alias null`、`credential_class SUBSCRIPTION`、`credential_source MINIMAX_API_KEY_ENV`、`billing_guard_verdict CACHE_ONLY_NO_NEW_AUTHORIZATION`（最终重跑）、逐行 `line_receipts` 保留首次生成回执（`SAFE_INCLUDED_PLAN` + `quota_before/after`）、`cache {line_count: 10, reused_line_count: 10}`。
- **为什么不是 `founder_primary_v1` 克隆**：本机未配置克隆凭据（`MINIMAX_CLONE_KEY` 缺失），克隆路径未调用、未伪造；按既有允许的 `--temporary-narration-voice` 路线选临时系统音色并在 intent / narration / minimax-speech 回执中如实标记：`temporary_audition_only: true`、`quality_note: "ordinary voice audition only; no clone identity or production quality is claimed"`。
- **音色更换记录（如实）**：先用 `Chinese (Mandarin)_Reliable_Executive` 合成 10 句，实测 `rhythm_total_silence = 0.2824`（21.78 s / 77.13 s，37 段 ≥0.30 s 静音）超过 founder-adopted `≤0.15` 门禁 → 同订阅下探针比较 3 个普通话系统音色，`Chinese (Mandarin)_News_Anchor` 的 5 句抽样中 4 句 0 段 ≥0.30 s 静音、1 句 0.36 s；改用它后成片 `rhythm_total_silence = 0.0765`、pause spread 0.4892（非均一）→ 两项均 PASS。`Reliable_Executive` 那 10 条缓存仍留在 `work/minimax-narration/`（gitignored），未被使用。

### 3.2 成片

| 项 | 值 |
|---|---|
| 仓库路径（gitignored） | `projects/e2e-fi-fifo-minimax-r14/final/e2e-fi-fifo-minimax-r14.mp4` |
| 交付副本 | `D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-31/round14/e2e-fi-fifo-minimax-r14.mp4` |
| sha256 | `b33226fb4633a10afd3c431081c472c7319f7a79d73b3a7820a4eaedc2d3dd69` |
| 大小 | 3,801,287 bytes |
| 规格 | 1080×1920、30 fps、2665 帧、88.833 s、H.264 yuv420p bt709/tv、AAC 单声道 |
| 字幕 | 10 条 SRT 烧录（`assets/captions/default.srt`，sha `e770d5eb…`），compose 回执 `ffmpeg_srt_burn/v1` 绑定 |
| 画面 | 10 张 `pillow-ffmpeg` shot-spec 动作卡片（playhead 连续扫过 + 01/02 状态条 + 每镜 3 条 stage 文本事件），逐镜渲染回执 `receipts/pillow-ffmpeg-pillow-ffmpeg-L*.json` |

## 4. 修了什么（本轮代码/门禁/参数缺口）

1. **`scripts/synthesize_narration.py::resolve_base_url`（Windows 必炸）**：`resolve_cli()` 在 Windows 的 npm `.cmd` shim 下返回 argv 前缀列表（`[node, mmx.mjs]`），旧代码把它当单个字符串拼进 `hidden_run([cli, "config", "show", ...])`，在调用 `build_guard()` 时直接 `TypeError: expected str, bytes or os.PathLike object, not list`。改为识别 list/tuple 前缀（与 `generate_image.py` 同形）。
2. **`scripts/production_gates.py`**：
   - `write_intent` 新增并校验 `narration_voice` / `narration_model` / `temporary_narration_voice` / `cost_budget_cny` 并落盘 intent：临时系统音色必须有具名非克隆音色（`NARRATION_TEMPORARY_VOICE_REQUIRED`）、非克隆音色必须带临时旗标（`NARRATION_VOICE_NEEDS_TEMPORARY_FLAG`）、克隆选项只能配 `minimax-clone`（`NARRATION_CLONE_OPTIONS_ONLY_FOR_MINIMAX`）、预算非负数值（`NARRATION_COST_BUDGET_INVALID`）。
   - 新增探针 `_minimax_transport_present()`（`resolve_cli()` 可解析）与 `_minimax_credential_class()`（只用 `resolve_credential()` 的 class，不暴露值）；`runtime_readiness` 的 minimax 分支不再只看 key 是否存在：CLI 不可解析 → `MINIMAX_CLI_MISSING`；凭据 class 非 `SUBSCRIPTION`（PAYG/ABSENT/UNKNOWN）→ `MINIMAX_CREDENTIAL_NOT_SUBSCRIPTION`；返回值新增 `minimax_narration` 记录。
3. **`scripts/make_content.py`**：`answer` 新增 `--narration-voice / --narration-model / --temporary-narration-voice / --cost-budget-cny`；`cmd_run` 把 intent 记录的音色/模型/临时旗标/预算原样转发给 `produce_video.produce`（旧代码把 `narration_voice` 硬编码为 `founder_primary_v1`，且不转发另外三项）。
4. **`src/contentops/workflow/m5_narration_stage.py`**（真跑时抓到的静默截断）：`concat_with_pauses` 的 concat 列表混用绝对路径（行 wav）与相对路径（静音文件），ffmpeg concat demuxer 对打不开的条目**退出码仍是 0**、只写出第一句 → `assets/voice/narration.wav` 6.3 s 而回执时序 77 s。修复：列表条目统一为绝对路径；新增 `_concat_and_verify`（minimax / sapi 两条路径共用）把实测输出时长与最后一行时序比对，不一致报 `NARRATION_CONCAT_TRUNCATED`；`stage_narration` 入口 `Path(project).resolve()`。
5. **`src/contentops/workflow/m5_ffmpeg_compose.py`**（QC FAIL 修复）：逐镜 `-t <秒>` 各自向下取整到整帧，10 镜累计丢 0.046 s → 最终片 88.800 s 比最后字幕 cue（88.846 s）短 → `qc_video` `subtitle_burned_or_track` FAIL（"cue ranges exceed the current video"）。改为**累计取整的帧分配**（`round(累计时长×fps)` 差分，`-frames:v` 精确输出），总帧数 `round(总时长×30)=2665`，实测 88.833 s；plan 记录每镜 `frames` 与 `nominal_duration_s`。
6. **`src/contentops/workflow/m5_transaction.py`**（Windows 长路径回滚）：失败运行的 `_rollback` 在 `failed/<sha>/<relative>` 归档时路径超 260 字符（`WinError 206`），掩盖原始阻断原因并中止回滚。新增 `_extended()`：Windows 下对 ≥240 字符的绝对路径加 `\\?\` 前缀（布局不变），用于 `_rollback` / `_copy` 的快照与归档读写。
7. **`src/contentops/media/audio.py`**：`technical_qc` 的 `file_exists` 明细改为文件名（basename），不把绝对主机路径带进会被提交的 speech 回执（`narration.json` / `minimax-speech.json`）。
8. **`scripts/engine_render.py`**：引擎回执的 `font` 字段只记字体文件名（basename），不写宿主绝对字体路径。
9. 测试：新增 `tests/test_round14_minimax_narration.py`（19 例：argv 前缀 `resolve_base_url`、intent 克隆选项校验、`make_content` 转发、`runtime_readiness` minimax 探针/PAYG 阻断、concat 绝对路径与截断拒绝、FFmpeg 合成帧精确 91 帧、长路径 `_extended`）；`config/ci/test-suites.json` 登记（`--verify-coverage` 220/220）；`tests/test_production_gates.py` 夹具补 stub 两个新探针（gate 逻辑保持真实）。

## 5. 测试与门禁结果（本机，2026-12-31）

| 命令 | 结果 |
|---|---|
| `python tests/test_round14_minimax_narration.py`（新） | 19/19 OK |
| `python tests/test_production_gates.py` | 79/79 OK |
| `python tests/test_narration_policy_and_pauses.py` | 12/12 |
| `python tests/test_video_pipeline_round11.py` | 13/13 OK（32 s，含真实 E2E） |
| `python tests/test_m5_compose_recovery.py` | 5/5 |
| `python tests/test_qc_rhythm_checks.py` | 7/7 |
| `python tests/test_minimax_speech.py` | 88 passed, 1 skipped |
| `python tests/test_m5_evidence.py` | 73/73 |
| `python tests/test_m5_motion_integration.py` | 112/112 |
| `python tests/test_engine_registry.py` | 22/22 |
| `python scripts/run_ci_tests.py --verify-coverage` | 220/220 套件已登记 |
| `python scripts/dev_check.py` | 12/12 PASS（repo_policy、repo_secrets、untracked_projects、subprocess_policy、skill_references、docs_check、i18n_check、doc_freshness、branch_registry、governance_ledger、basic_tests、whitespace） |
| `python scripts/check_repo_secrets.py` | PASS（1637 tracked files，0 violations，107 allowlisted） |
| `python scripts/check_receipt_secrets.py` | PASS（base origin/main，71 existing，0 new） |
| `gh pr checks 559`（提交 `4c68147a`，run `52964238875`） | Repo policy checks pass（29 s）；Tests (ubuntu-latest) pass（2m47s）；Tests (windows-latest) pass（5m14s）——三项全绿 |
| `gh pr checks 559`（分支 head `131d471c`，run `52965111412`） | Repo policy checks pass（17 s）；Tests (ubuntu-latest) pass（2m48s）；Tests (windows-latest) pass（6m47s）——三项全绿（`9b962a9f` 的报告文字一度带入反斜杠绝对路径被 repo-secrets 拦下，`131d471c` 已改成正斜杠写法） |

**过程中如实记录**：`dev_check` 首次跑 `repo_secrets` 报 3 处 `windows_project_path`——本报告初稿把交付副本路径写成了反斜杠形式的 Windows 绝对路径（仓库密钥门禁把 Windows 项目根绝对路径当泄漏形状）。改为仓库既有写法 `D:/AI-Outputs/…`（正斜杠）后通过；未加白名单。主链本身共跑了 4 次：第 1 次暴露 concat 静默截断（旁白 6.3 s）+ 回滚长路径 `WinError 206`；第 2 次暴露 FFmpeg 合成丢帧（88.80 s < 最后字幕 88.846 s，`subtitle_burned_or_track` FAIL）；第 3 次成功（QC_PASSED）但回执里有 `Technical_qc.file_exists` 绝对主机路径与 `engine_receipt.font` 绝对路径；修掉两个写入端后第 4 次成功重跑（10/10 行缓存复用、0 新 provider 调用，成片 sha 不变 `b33226fb…`），缓存 sidecar 的 `file_exists.detail` 由宿主绝对路径归一为文件名（无任何测量值变化，缓存复用重新校验了音频 sha 与 technical QC），随后清空派生 `ledger/` 重新 `refresh` 得到干净的账本归档与事件（head `5e8ab5b6b4b4`）。

## 6. 阻塞 / 待用户事项 / 已知限制（如实）

- **`founder_primary_v1` 克隆音**：本机无克隆凭据（`MINIMAX_CLONE_KEY` 未配置），克隆库存/可用性未验证，本轮**没有**使用克隆音；按既有 `--temporary-narration-voice` 路线用临时系统音色 `Chinese (Mandarin)_News_Anchor` 并全程标记 `temporary_audition_only: true`。要出“生产音色”需要用户提供可用的克隆凭据/库存或用真人录音走 `existing`。
- **ASR 回检 NOT_RUN**：`asr_detector=auto` 且本轮未设置 `CONTENTOPS_FASTER_WHISPER_PYTHON`（Round 13 的 faster-whisper 1.2.1 在 `D:/Toolchains/faster-whisper/1.2.1`），回执如实记 `NOT_RUN / manual_listening_required: true`，人审仍需抽听。
- **T8 合规门禁**：本项目没有 router brief、也没有 `compliance/checklist.json`，因此 `compliance_scope=false`、`make_content check` 不含 compliance 行（与 Round 11 夹具同）。单独跑 `python scripts/compliance_check.py --project projects/e2e-fi-fifo-minimax-r14` 返回 `FAIL`：缺 `hook_formula`、缺 6 项**具名人类** attestation（script/narration/visuals/subtitles/comments/publish_settings）、缺 AI 内容标识与发布设置等 → **BLOCKED：需具名人审签署 `compliance/checklist.json`（自动化不代签）**。模板在 `config/compliance/checklist-template.json`。
- **人审**：`receipts/human-review.json` 仍 `PENDING_FOUNDER_REVIEW`（`decision: null`），`production_ready=false`、`publish_authorized=false`，未发布。
- **烧录字幕样式**：`m5_ffmpeg_compose` 用 ffmpeg `subtitles=` 默认样式，字幕字号偏大（libass 默认 PlayResY 缩放）并落在 T8 底部 25% 安全区以下/之外；caption 文本是整句口播（`caption_pressure` 会标 `REVIEW_SINGLE_LINE` / 阅读速度建议，仅 advisory）。这是样式的已知缺口，未阻塞 QC，建议下一轮给 composer 增加受控字幕样式（force_style + 安全区对齐）。
- **素材形态**：没有使用真实录屏（1024 真实录屏仍为 0%）；本片视觉是 10 张 `pillow-ffmpeg` shot-spec 动作卡片 + 逐 beat DIAGRAM 源资产（`generated` 视觉支持，`evidence_capable: false`），Round 3 的 36 句口播与成片没有作为视觉复用。
- **账号 DNA 的 `evidence`**：`x-superplay-future-intelligence` 为 `EXPLANATORY`，`real_source_duration_ratio` floor 为 0（0/0 PASS）；`x-superplay-1024` 为 `EVIDENCE_LED`（需 70% 真实素材），不经真实录屏无法过该门。
- **运行期细节**：主链共尝试 4 次（前两次分别因 concat 截断 / 合成丢帧+回滚长路径失败），失败运行的候选字节归档在 gitignored `work/video-transactions/<attempt>/failed/…`；这些本地工作区状态未提交。`docs/RUNBOOK` 未新增本轮新参数说明（本报告与脚本 docstring 已记录）。
- **GitHub CI**：代码提交 `4c68147a` 的 `gh pr checks 559` 三项全绿（Repo policy checks / Tests ubuntu / Tests windows，run `52964238875`，见 §5）；本报告若再有文字修订，仅需 docs/whitespace 类检查保持通过。

## 7. 交付物

- **新增项目**：`projects/e2e-fi-fifo-minimax-r14/`（`project.yaml`、`script/{script,claims,material-needs,master,assets,storyboard}.json`、`sources/{assets,source-refs}.json`、`00_preresearch/*`、`00_brief/evidence-pack.json`、`motion/shot_plan.json`、`motion/specs/L01..L10.json`、`scripts/prepare_visuals.py`、`receipts/*.json`、`ledger/ledger.json` + `ledger/events.jsonl` + `ledger/archive/*`）。媒体文件（MP4/WAV/SRT/PNG）按仓库规则 gitignored，不进 Git；成片副本在 `D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-31/round14/`。
- **新增测试**：`tests/test_round14_minimax_narration.py`。
- **修改**：`scripts/{synthesize_narration,production_gates,make_content,engine_render}.py`、`src/contentops/workflow/{m5_narration_stage,m5_ffmpeg_compose,m5_transaction}.py`、`src/contentops/media/audio.py`、`tests/test_production_gates.py`、`config/ci/test-suites.json`。
- **报告**：本文件。

## 8. 再触发复核（Round 14 提示词在 head `bdba92db` 复跑，2027-01-01）

- **触发情况**：Orca 自动化再次以「Round 14 · 用 MiniMax 订阅旁白把完整视频工作流端到端打通」触发本分支。此时分支已在 `bdba92db`（Round 15 收尾，PR #559 Draft）；Round 14 的交付已在 `4c68147a`…`ffa1f2dc` 提交（本报告 §0–§7），Round 15 验收报告（[2026-12-31-video-workflow-acceptance.md](2026-12-31-video-workflow-acceptance.md)）已逐项判 T1–T9 PASS 并列出 9 类待用户签字/提供项。**本轮未新增代码**，只对当前 head 做一次**真实重跑复核**并记录证据。重跑发生在 Round 15 改动（`production_gates.recorded_narration_kwargs`、`produce_video.py` 按 intent 解析旁白、`make_content.py` 共用映射）之后，因此同时验证了 MiniMax 订阅旁白主链无回归。
- **head `bdba92db` 实测（2027-01-01，本机 Windows / Python 3.13.15 / FFmpeg on PATH / Pillow 12.3.0）**：

| 命令 | 结果 |
|---|---|
| `python scripts/make_content.py check --project projects/e2e-fi-fifo-minimax-r14` | `ok: true`，8/8 gate PASS（`account` / `copy_review` / `evidence_links` / `asset_sufficiency` / `avatar_bookends` / `style_audio` / `runtime_readiness` / `precopy_research`）；`checked_narration: minimax-clone`，`intent_sha256: a70c0e54…`，`production_ready: false` |
| `python scripts/make_content.py run --project projects/e2e-fi-fifo-minimax-r14 --mode STRICT` | **exit 0**，耗时 492.9 s（`motion` 335.3 s、`compose` 97.7 s、`visual_qc` 21.0 s、`qc` 18.5 s、`narration` 18.9 s） |
| `qc-report-e2e-fi-fifo-minimax-r14.json` | `overall PASS`、`currency CURRENT`、`graded_target project://final/e2e-fi-fifo-minimax-r14.mp4`，29 项检查 0 FAIL；`rhythm_active_frame_ratio 1.0`（443/443 比较）、`rhythm_static_hold 0.0 s`（max 2.0）、`rhythm_pause_uniformity`（10 段，最短 0.36 s / 最长 0.8492 s，spread 0.4892）、`rhythm_total_silence 0.0765`（6.795 s / 88.8333 s）、`voice_not_silence SIGNAL_OK_LISTEN_REQUIRED` —— 与 §3 数值一致 |
| `visual-gate.json` / `make-content.json` / `human-review.json` | `state PASS`、`gate_light green`、`gate_source local_frame_sampling`；`mode STRICT`、`producer_state QC_PASSED`、`human_review PENDING_FOUNDER_REVIEW`、`production_ready false`、`publish_authorized false`；`decision: null` |
| 成片 | `projects/e2e-fi-fifo-minimax-r14/final/e2e-fi-fifo-minimax-r14.mp4`，sha256 `b33226fb4633a10afd3c431081c472c7319f7a79d73b3a7820a4eaedc2d3dd69`（3,801,287 bytes，与 §3.2 及交付副本 `D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-31/round14/e2e-fi-fifo-minimax-r14.mp4` 逐字节相同，重跑未改变成片） |

- **凭据与计费（本轮 0 次新调用）**：`MINIMAX_API_KEY` 已设置（`sk-cp-` 前缀）；`MINIMAX_SUBSCRIPTION_KEY` / `MINIMAX_CLONE_KEY` 未设置；`resolve_credential()` 仍判 `credential_class: SUBSCRIPTION`。重跑时 `narration.json`：`engine minimax_speech`、`voice Chinese (Mandarin)_News_Anchor`、`temporary_audition_only true`、`credential_class SUBSCRIPTION`、`billing_guard_verdict CACHE_ONLY_NO_NEW_AUTHORIZATION`、`cache {line_count: 10, reused_line_count: 10}`；`produce-video.json` 的 `provider_usage`：`provider_calls 0`、`provider_cache_hits 10`、`cash_cost_cny 0`。**本轮没有向 MiniMax 发任何请求**（10/10 行命中本地缓存），`allow_payg` 仍为 `false`，未使用任何 PAYG 凭据。
- **工作区卫生**：重跑就地改写了 21 个 tracked 回执（第 5 次 run 的 run id/耗时/时间戳字段）。为让 PR 只含复核结论，已把该项目回执还原为已提交内容（`git restore` + 把工作副本行尾恢复成账本归档的 CRLF 形态，并刷新索引）；`git status` 对该项目为干净、无 staged 变更。`receipts/produce-video.json` 仍记录 Round 14 的 4 次 run（含最终 `cb6fcf6a`，成片 sha 相同），ledger 未 refresh，head 仍为 `5e8ab5b6b4b4`。同期本工作区有其它轮次的再触发会话在提交文档与改动非本票文件，本轮只追加本报告、不触碰它们。
- **观察（既有问题，非本轮引入，未改代码）**：还原回执后 `python scripts/project_ledger.py verify --project projects/e2e-fi-fifo-minimax-r14` 报 `ledger/ledger.json is stale against the receipts on disk; run project_ledger.py refresh`。原因：`build_ledger` 的每条回执信封含 `modified_at`（文件 mtime），`_ledger_head` 对 ledger 正文（不含 `generated_at`/`events`）取哈希——任何 `git restore`/重新检出都会改 mtime，使 live head 与已提交 ledger 的 `head_sha256` 不同；此外账本归档存的是 CRLF 工作副本字节而 `.gitattributes` 把 `*.json` 归一为 LF，干净检出（LF）下还会报 `receipt … has no archived copy`（`projects/e2e-1024-simulated-recording-r8`、`projects/e2e-fi-fifo-evidence` 同样如此）。Round 14 当轮的 `verify OK` 是在同一工作副本 refresh 之后、行尾与 mtime 未变时测得的。属账本设计对 mtime/行尾敏感的问题，建议单独一轮处理（例如把 `modified_at` 排除出 head，或归档/写入统一 LF）；本轮不改代码、不 refresh。
- **未变（沿用 §6）**：无克隆凭据（`MINIMAX_CLONE_KEY` 未配置），克隆音未使用、未伪造；本轮未设置 `CONTENTOPS_FASTER_WHISPER_PYTHON`，ASR 回检仍 `NOT_RUN`；T8 合规门禁仍需具名人类签署 `compliance/checklist.json`（自动化不代签）；`human-review.json` 保持 `PENDING_FOUNDER_REVIEW`，`production_ready` / `publish_authorized` 恒为 `false`；未发布；未调用付费 provider；未改 `.runtime/easel-v030/` 与 `Easel/`；未安装或实测任何开源 TTS。
- **CI**：`gh pr checks 559` 见 PR 最新检查；本追加提交只改本报告文字（docs/whitespace 类检查）。
