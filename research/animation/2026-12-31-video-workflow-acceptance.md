---
status: experiment
canonical: false
issue: "#550"
date: 2026-12-31
round: "Round 15 · 视频工作流完整验收 + 补齐剩余项 · Claude Code · claude-opus-5 · effort max"
---

# #550 Round 15 · 视频工作流完整验收 + 剩余项补齐（2026-12-31）

> 验收对象：[视频生产线路纠正 + 工作台蓝图规范](2026-12-31-video-pipeline-correction-spec.md) §2 线路（S0–S11）、§4 工作台蓝图、§5 票 T1–T9。证据来自 Round 11–14 报告与回执，以及本轮（Round 15）的实测。
> 约束执行：仅 Claude Code；未调用 Codex；未合并 `main`（PR #559 仍 Draft）；未批准人审（`human-review.json` 保持 `PENDING_FOUNDER_REVIEW`，`production_ready: false`）；未发布；未调用付费 provider（本轮唯一一次订阅语音调用是修复前的失败尝试，见 §2.E，`cash_cost_cny: 0`）；未改 `.runtime/easel-v030/` 与 `Easel/`；未提交私有/主机绝对路径素材；后台子进程均经 `scripts/process_utils.py`；未新增第三方仓库依赖（TTS/ASR 只装在隔离 host venv）。
> 分支 `feat/550-round2-material`（Draft PR #559）。

## 0. 一句话结果

**线路与工作台的主体（T1–T9 + Round 14 端到端）已交付并有本地/CI 证据；本轮补齐 6 项剩余（TTS 开源实测、faster-whisper `small`、RUNBOOK 双语、安全区重渲、Host 驱动 `advance` 真实冒烟、调研笔记入库），其中 2 项有真实新结果（`small` 转录、安全区重渲 + Host 驱动 `advance` 到 QC_PASSED），2 项部分完成（TTS：只完成隔离安装与权重/许可核实，中文合成仍 `NOT_RUN`；安全区重渲的活跃度指标下降需人工判断），2 项为文档交付（RUNBOOK、调研笔记）。**仍有 9 类事项必须由用户签字或提供真实数据/凭据，自动化不代签**（§3）。**

## 1. 验收标准逐项判定

| # | 验收项（规范） | 判定 | 证据（命令/文件/行/回执） |
|---|---|---|---|
| T1 | 线路解锁：去 `ONLINE_ASR_BLOCKED`、`make_content` 支持 `existing` 旁白、收敛唯一官方入口、`make_content run`→`QC_PASSED` | **PASS** | Round 11 报告 §T1；本轮 `tests/test_video_pipeline_round11.py` 13/13 OK；本轮 Host 驱动 `advance` 再跑同一沙箱到 `QC_PASSED`（§2.E） |
| T2 | M5 合成对齐主链（去硬编码 easel；HyperFrames+FFmpeg 主链；Pillow 回退；QC 不再强要 Huashu） | **PASS** | Round 11 报告 §T2；`tests/test_video_pipeline_round11.py`、`tests/test_m5_compose_recovery.py`、`tests/test_qc_rhythm_checks.py` 通过（Round 14 §5）；本轮 `test_m5_motion_integration.py` 112/112 |
| T3 | shot-spec 生成器（`motion_planner` 为 shot-spec 引擎生成 `motion.shot_plan`） | **PASS** | Round 11 报告 §T3；`tests/test_video_pipeline_round11.py::ShotSpecGeneratorTests` 通过 |
| T4 | 统一 Project/Run ledger + receipt schema 收敛（信封/哈希链/覆盖留档） | **PASS** | Round 12 报告 §1；`tests/test_project_ledger.py` 14 OK、`tests/test_workbench_host.py` 22 OK（本轮重跑）；本轮沙箱 `project_ledger.py verify` → `OK · events 3 · head 2aba0ddd73f6` |
| T5 | Workbench Project Host + CLI（受校验命令 + operation receipt；`approve`/`reject` 仅具名人类） | **PASS** | Round 12 报告 §2；本轮 `tests/test_workbench_host.py` 22 OK、`tests/test_agent_driver.py` 32/32；本轮真实 `workbench.py advance` 全链冒烟（§2.E） |
| T6 | 最小 Web 工作台（回环 + token；看板/审批） | **PASS（自动化）/ 真浏览器人工走查 `NOT_RUN`** | Round 12 报告 §3；`tests/test_workbench_web.py` 15 OK（Round 13 §4 未变）；本轮只把启动方式写进 RUNBOOK §5.4.2/§5.5.2，没有人工在浏览器里走一遍 |
| T7 | 证据/权利账本 + 素材闭环（material-needs、media_use 显式 NOT_RUN、1024 模拟录屏链） | **PASS（缺真实录屏，见 §3）** | Round 13 报告 §1；`tests/test_rights_ledger_materials.py` 17 OK（Round 13 §4）；`workbench.py rights/materials` 已写进 RUNBOOK |
| T8 | 合规门禁（6 步 + 词库占位 + AI 标识）+ 安全区修正 + 标题/封面先行 | **PASS（无真实签署 PASS 回执，见 §3）** | Round 13 报告 §2；`tests/test_compliance_gate.py` 13 OK、`tests/test_brief_deliverables.py` 10/10；安全区重渲实测见 §2.D |
| T9 | 48h 数据回流（离线 import → ANALYSIS → LEARNING_FEEDBACK） | **PASS（无真实平台数据，见 §3）** | Round 13 报告 §3；`tests/test_video_feedback_48h.py` 21 OK；`scripts/video_feedback_48h.py` 写进 RUNBOOK |
| 调研 | 两路调研（GitHub 开源盘点 + 自媒体最佳实践）有可追溯记录 | **PASS（本轮入库）** | [2026-12-31-video-pipeline-research-notes.md](2026-12-31-video-pipeline-research-notes.md)（来源 URL 清单 + 可信度标注 + 未核实项） |
| 工作台（Agent/Web） | Agent 经 Host 命令真正推进整链；Web 走同一组 Host 命令 | **PASS（Agent 真实全链）/ Web 如 T6** | §2.E：`workbench.py advance` 在沙箱项目上 `produce-video → qc-video（并入 produce）→ waiting_on human-review` |
| 交付 | 成片、回执、报告可追溯；不自动发布 | **PARTIAL** | 见 §3；本轮安全区版双账号成片已交付到 `D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-31/round15/safezone/` |

## 2. Round 15 补齐项（A–F）结果与证据

### A. TTS 开源选型实测 — **PARTIAL（隔离安装完成；中文合成 `NOT_RUN`）**

| 候选 | 隔离 venv | 安装 | 权重/资源 | 中文合成 | 证据 |
|---|---|---|---|---|---|
| Chatterbox 0.1.7（MIT） | `D:/Toolchains/tts/chatterbox/0.1.7` | **完成**（116 包，torch 2.6.0+cpu、torchaudio 2.6.0、transformers 5.2.0） | 未下载（约 3.2 GB：`t3_mtl23ls_v2.safetensors` 2.14 GB + `s3gen.pt` 1.06 GB + `ve.pt`） | `NOT_RUN` | `runtime/chatterbox.lock.json`；依赖解析坑：默认选 `numba 0.53.1→llvmlite 0.36.0` 在 Python 3.13 构建失败，改 `numba>=0.61`/`llvmlite>=0.44`（numba 0.68.1 / llvmlite 0.50.0）后装成 |
| F5-TTS 1.2.2（MIT） | — | 未装 | — | `NOT_RUN` | 仅 PyPI 元数据核对（依赖 torch/torchaudio/accelerate/datasets/gradio/bitsandbytes 等，同样多 GB） |
| CosyVoice | — | 未装 | — | `NOT_RUN` | git 仓库 + 多 GB 模型，Windows/Python 3.13 未见可行路径 |
| Piper 1.9.3（**GPL-3.0-or-later**） | `D:/Toolchains/tts/piper/1.9.3` | **完成**（初装 7 包 + `unicode-rbnf` 2.5.2；2027-01-01 加装 `[zh]` extra：g2pW 0.1.2、transformers 5.27.1、sentence-stream 1.4.0 等） | 音色 `zh_CN-huayan-medium` 63,221,984 B（sha256 `ffa9ef7e…`）；`g2pw.tar.gz` 112,991,734 B 于 2027-01-01 续传完成（sha256 `252c6f56…`）并解包到 `g2pw-resources/g2pW` | **PASS（2027-01-01 实测，见 §6）** | `runtime/piper.lock.json`；`piper.exe` 早先报 `ModuleNotFoundError: unicode_rbnf` 与 `urllib` SSL `UNEXPECTED_EOF`，续传 + `[zh]` extra 后跑通 |

- 结论：三个点名候选（Chatterbox / F5-TTS / CosyVoice）在本机都要先下 1–3 GB torch 生态 + 多 GB 权重（Round 15 实测 HF 单连接 ~200–600 KB/s，4 路并行约 0.6–0.9 MB/s），一个回合内无法完成下载 + CPU 推理，**中文合成保持 `NOT_RUN`**；Piper 1.9.3 可装可下音色，**2027-01-01 用续传的 g2pW 资源实测跑通中文合成**（§6），但许可证是 GPL-3.0-or-later，按仓库反模式只作评测用，不作为生产依赖候选。

### B. faster-whisper `small` 模型 — **PASS（已实测）**

- 权重：`Systran/faster-whisper-small` 的 `model.bin` 483,546,902 B 下载完成并 **sha256 校验一致**（`3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671`），缓存在 HF cache（不入库）；`runtime/faster-whisper.lock.json` 已记录。
- 实测（`CONTENTOPS_FASTER_WHISPER_PYTHON=D:/Toolchains/faster-whisper/1.2.1/Scripts/python.exe`，`CONTENTOPS_LOCAL_ASR_MODEL=small`，`HF_HUB_OFFLINE=1`，CPU）：
  - `projects/easel-review/assets/voice/shot_00.wav`（4.5 s）→ 13.76 s，文本「今天實測一個號稱能跑通AS媒體流水線的開源項目」。
  - `projects/e2e-fi-fifo-minimax-r14/assets/voice/narration.wav`（88.8 s，Round 14 MiniMax 订阅旁白）→ 76.67 s，文本与已审 `script/script.json` 措辞一致（数字归一为阿拉伯数字）。
- 文档：`docs/ASR-BACKCHECK.md` 该节把「small 未完成」改写为上述实测；探测输出 `available: true, kind: faster-whisper, version: 1.2.1`。

### C. RUNBOOK 双语 — **PASS**

- `docs/RUNBOOK.md` 新增 `## 5.4.2 Ledgers, material needs, simulated recording, compliance gate and 48h feedback (#550)`（约 120 行）；`docs/RUNBOOK.zh-CN.md` 新增对应 `## 5.5.2 账本、素材需求、模拟录屏、合规门禁与 48h 数据回流（#550）`；两份 5.4.1/5.5.1 的命令清单补上 `review/compliance/materials/rights/ledger --events/run-stage`。
- 覆盖：`workbench.py`（`serve`/`advance`/`approve`/`reject`/`compliance`/`rights`/`materials`/`ledger`/`review`/`plan`/`validate`/`run-stage` + 工作台启动方式与 token 边界）、`project_ledger.py`、`evidence_rights_ledger.py`、`material_needs.py`、`simulated_recording.py`、`compliance_check.py`、`video_feedback_48h.py`。
- 门禁：`python scripts/check_i18n.py` → 5 项 PASS；`python scripts/check_repo_secrets.py` → PASS（1637 tracked，0 violations）。

### D. 安全区重渲 — **PASS（重渲/像素检查通过；活跃度指标下降，见下）**

1. **重新导出 shot spec**（`shot_spec_dna.py export` 同款 `apply_account_dna`）：两份 Round 3 交付 spec → `safe_area {top 12.5, bottom 25.0, left/right 16.67}`、`typography.caption_px 47`、`palette.accent2 = ink`、`dna` 溯源块；`shot_spec_dna.py check --account …` → `check: OK`。交付：`D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-31/round15/safezone/*-shot-spec-safezone-2026-12-31.json`。
2. **版式重排**（把内容真正放进 180–900 × 240–1440）：`layout.header_pct [16.67,14.0,66.66]`、`caption_top_pct 70.0`、新 `layout.rail_y_pct 13.02`（进度条从 y=210 移入安全区并避开 HF 的 caret 240..268）、1024 的 50 个 media rect 与 FI 的 stage/panel/bars 全部按安全框重算（保持取景宽高比）。`src/contentops/media/shot_engine.py` 新增 `layout.rail_y_pct`（未设置时保持旧行为 `top−30`），`resolve_layout` 返回 `rail_y`。
3. **重渲**：HyperFrames 0.10.75 shot-spec 渲染 + FFmpeg 8.1.1 `--compose`（同一旁白 WAV）。回执：`*-safezone-pure-render.receipt.json` 与 compose 回执（`*-safezone-…mp4.receipt.json`）。

| 成片 | 帧数 | 时长 | 纯画面 sha256 | 合成 sha256 | `video_eval` |
|---|---:|---:|---|---|---|
| 未来智能 `fi-safezone-hyperframes-0.10.75-2026-12-31.mp4` | 1547（同 Round 3） | 51.567 s | `9fec86577c2aa677…` | `b396b4a1deb0ec67…` | PARTIAL（仅 `loudness_advisory` −21.1 LUFS） |
| 1024 `1024-safezone-hyperframes-0.10.75-2026-12-31.mp4` | 1382（同 Round 3） | 46.067 s | `200da4a44cfde5c2…` | `24a7b64115c8bcfc…` | PARTIAL（仅 `loudness_advisory` −21.7 LUFS） |

- `video_eval` 动态指标（`metrics.motion`）：FI `active_ratio 0.3774 / mean_mad 0.3456 / longest_static_hold 1.4 s`（Round 3 HF：0.502 / 0.456 / 1.0 s）；1024 `0.3668 / 0.4006 / 1.4 s`（Round 3 HF：0.459 / 0.792 / 1.2 s）。硬项都 PASS（静止 ≤ 2.0/2.5 s、活跃 ≥ 30% advisory 下限），但**活跃度比 Round 3 下降**：安全区内画布变小（媒体窗 365→205 px 高、舞台 928.8×422→696.6×360）后对象位移的像素 MAD 变小。这是需要人看的取舍（安全 vs 动效强度），本轮不自行调阈值。
- **像素安全区检查**（1 fps，540×960 灰度，阈值同 Round 9 `check_films.py`）：两条成片 `ink_bbox_union` 均为 **x 180–897、y 240–1421**；`top_240 / bottom_480 / left_180 / right_180 / button_col` 命中帧数均为 **0**（共 52 / 46 帧）。对照 Round 3 同名成片：六个区在 52/52（46/46）帧全部命中（bbox 76–1021 × 56–1705）。JSON：`*-safezone-pixel-check.json`。
- **360px 抽帧目检**：联系表 `fi-safezone-contact-360.jpg`、`1024-safezone-contact-360.jpg`（4×3，5 s 间隔）与 `*-safezone-360-t12.png`；目检结论：文字可读、无裁切/重叠、底部约 160 px 留白；**已知问题**：1024 的视频小窗缩小后窗内源片小字在 360px 更难读；字幕卡片背景（surface 底色）按渲染器默认在左右各多出 16 px（仅背景填充、无文字墨迹，未改渲染器以免裁字）。
- 已知限制：`safe_area` 数值来自 Round 9 参数模型，非平台官方像素表；**真机复核 `NOT_RUN`**。

### E. Host 驱动真实全链冒烟 — **PASS（发现并修掉 2 个真实缺口）**

沙箱：`projects/_local/r15-wb-e2e-v2/e2e`（gitignored；复用 Round 11 E2E 夹具：`existing` 旁白 + recorded narration receipt，无 Content Bundle）。

1. **第一次 `workbench.py advance`**（修前）暴露缺口：`produce-video` 步直接调 `produce_video.py --mode STRICT`，**不读已签 `production-intent.json` 的旁白选择** → 回落到账号旁白配置并对 `founder_primary_v1` 发起 1 次 MiniMax 订阅语音调用（`billing_guard_verdict SAFE_INCLUDED_PLAN`，`cash_cost_cny: 0`），成片内容与脚本不匹配 → QC FAIL（exit 4）。修复：`scripts/production_gates.py` 新增 `recorded_narration_kwargs()`（与 `make_content.py run` 共用同一映射：existing/minimax-clone/sapi），`scripts/produce_video.py` 在未显式给 `--narration-provider` 时按 intent 解析；`scripts/make_content.py` 改为调用同一函数避免漂移。
2. **第二个缺口**：driver 的 `produce-video` 步无条件要求 `receipts/bundle-handoff-video.json`，但 M5 bundle 阶段只为声明了 `content_bundle` 的项目写它；主链项目永远「未完成」，`advance` 会反复重跑生产。修复：`src/contentops/easel/driver.py` 新增 `_declares_content_bundle()`，只有 Bundle 项目才多要求该回执。
3. **修复后真实运行**（`python scripts/workbench.py advance projects/_local/r15-wb-e2e-v2/e2e --json`）：
   - 第 1 次：`stage produce-video → OK · returncode 0 · advance`；`receipts/produce-video.json state QC_PASSED`、`technical_qc PASS`、`human_review PENDING_FOUNDER_REVIEW`、`production_ready false`、`provider_usage.provider_calls 0`、`cash_cost_cny 0`；`receipts/narration.json voice_provider existing`（无 `minimax-speech.json`）；`receipts/qc-report-e2e.json overall PASS currency CURRENT`；`receipts/visual-gate.json PASS`；`final/e2e.mp4` 产出。
   - 第 2 次：`stage null · advanced false · waiting_on human-review`（`NO_PENDING_STAGE`），不再重复生产。
   - 账本：`ledger/operations/op-…json` 2 条（哈希链 previous=000…→…），`ledger/events.jsonl` 3 条（`operation advance produce-video -> OK`、`checkpoint ledger checkpoint: 23 receipts, head 2aba0ddd73f6`、第 2 次 `operation advance -> OK`）；`workbench.py validate` → `OK · receipts 23 · operations 2 · events 3`；`project_ledger.py verify` → `OK · events 3 · ledger head 2aba0ddd73f6`。
4. 新测试 `tests/test_round15_host_advance.py`（12 例：intent→kwargs 映射、CLI 显式参数优先、录音缺失时先阻断、主链项目只需 `m5-run.json` 即可 ready、Bundle 项目仍需 handoff、`advance` 在 `m5-run` 落地后推进到 `qc-video`）；已登记 `config/ci/test-suites.json`（`--verify-coverage` 221/221）。
5. 回归：`tests/test_agent_driver.py` 32/32、`tests/test_workbench_host.py` 22/22、`tests/test_production_gates.py` 79/79、`tests/test_round14_minimax_narration.py` 19/19、`tests/test_video_pipeline_round11.py` 13/13、`tests/test_m5_motion_integration.py` 112/112、`tests/test_engine_registry.py` 22/22、`tests/test_animation_backend.py` 47/47、`tests/test_shot_spec_dna.py` OK。

### F. 调研记录入库 — **PASS**

`research/animation/2026-12-31-video-pipeline-research-notes.md`：两路调研（GitHub 开源盘点选型表、跨平台竖屏/安全区/创作者实践）、来源 URL 清单（本轮核实 / 仓内已记录 / 仅有名称未保存 URL 三类）、可信度标注 `[官][厂][社][二][测][规]`、未核实 `NOT_RUN` 清单；不含私密信息。

## 3. 仍不能交付 / 必须由用户签字或提供的事项

1. **合规门禁人工签署**：没有任何项目签 `compliance/checklist.json`（6 步具名带日期 attestation + AI 内容标识 + 标题/封面 + 评论策略）；`compliance_check.py` 对现有项目返回 FAIL（按设计 fail closed）。自动化不得代签。平台差异词库仍是 `PLACEHOLDER` 空列表，需人工按平台录入。
2. **1024 真实录屏**：`real_source_duration_ratio = 0`（`x-superplay-1024` 的 `EVIDENCE_LED` 要求 ≥70% 真实素材）；现有 1024 素材是已授权的模拟替身（来自未来智能成片），**不是证据、不计入真实比例**。
3. **48h 真实平台数据**：无真实创作者中心数字导入（只有合成夹具测试）；`video_feedback_48h.py import/analyze/template` 的首个真实 `LEARNING_FEEDBACK` 需操作者转录并具名审阅签署。
4. **真机安全区复核**：`config/platforms/video-safe-zone.json` 的数值来自公开资料参数模型；本轮重渲的像素检查只证明「片内墨迹在模型框内」，不等于抖音/小红书 App 真机无遮挡。
5. **人审签名**：`human-review.json` 在各项目保持 `PENDING_FOUNDER_REVIEW`、`production_ready: false`、`publish_authorized: false`；`workbench.py approve` 只能由具名人类执行。
6. **生产旁白音色**：本机无克隆凭据（`MINIMAX_CLONE_KEY` 未配置）；Round 14 成片用的是临时系统音色（`temporary_audition_only: true`）；`founder_primary_v1` 克隆库存未验证。
7. **media-use 可信运行时**：clean checkout 没有可信 lock → `media_use` 显式 `NOT_RUN`（`DEPENDENCY_UNVERIFIED`）；真实 adopt/resolve/import 路径 `NOT_RUN`。
8. **开源 TTS 中文合成**：Chatterbox / F5-TTS / CosyVoice 均 `NOT_RUN`（权重/依赖体量与本机带宽）；Piper 1.9.3 已实测跑通中文合成（2027-01-01，§6），但 GPL-3.0-or-later 只能评测、不能作生产依赖；合成音色/质量是否可用仍待用户判断。
9. **安全区重渲的动效取舍**：两条成片 `active_ratio` 从 Round 3 的 50.2% / 45.9% 降到 37.7% / 36.7%（硬项仍 PASS）；是否接受更「小」的版式，或另行放大媒体窗/减面板，需人判断后再定。

## 4. 本轮改动与门禁结果

**改动**：`scripts/production_gates.py`（`recorded_narration_kwargs`）、`scripts/produce_video.py`（直接 STRICT 调用按 intent 解析旁白）、`scripts/make_content.py`（共用同一映射）、`src/contentops/easel/driver.py`（`_declares_content_bundle` + produce-video 回执条件）、`src/contentops/media/shot_engine.py`（`layout.rail_y_pct`）、`docs/RUNBOOK.md` + `docs/RUNBOOK.zh-CN.md`（§5.4.2/§5.5.2）、`docs/ASR-BACKCHECK.md`、`runtime/faster-whisper.lock.json`（测量）、新增 `runtime/chatterbox.lock.json`、`runtime/piper.lock.json`、`tests/test_round15_host_advance.py`、`config/ci/test-suites.json`、`research/animation/2026-12-31-video-pipeline-research-notes.md`、本报告。

**门禁（本机，2026-12-31）**：
- 受影响套件：见 §2.E 第 5 条；另 `python scripts/run_ci_tests.py --verify-coverage` → 221/221。
- `python scripts/check_i18n.py` → 5 项 PASS。
- `python scripts/check_repo_secrets.py` → PASS（1637 tracked，0 violations）。过程中它两次拦下本轮的文档：RUNBOOK 的示例 URL 带 token 查询参数、以及本报告原稿引用了该参数字面量（都被 `credential_url` 规则命中），均已改写为不含凭据形状的描述，未加白名单。
- `python scripts/dev_check.py` → 12/12 PASS（本机提交前两次：代码改动后、报告落盘后各一次）。
- `gh pr checks 559`（提交 `77cc7c53`，run `52974986692`）：Repo policy checks pass（13 s）；Tests (ubuntu-latest) pass（2m49s）；Tests (windows-latest) pass（6m36s）——三项全绿。首轮提交 `0788dee4` 的 CI 三项 fail，原因是本报告原稿引用了 token 查询参数字面量被 repo-secrets 拦下；`77cc7c53` 改写后全绿。本报告若再有文字修订，只需 docs/whitespace 类检查保持通过。

## 5. 交付物

- 安全区重渲（交付目录 `D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-31/round15/safezone/`）：两份 `*-shot-spec-safezone-2026-12-31.json`、两条成片 `*-safezone-hyperframes-0.10.75-2026-12-31.mp4`、`*-safezone-pure-render.receipt.json`、compose 回执、`*-safezone-video-eval.json`、`*-safezone-pixel-check.json`、`*-safezone-contact-360.jpg`、`*-safezone-360-t12.png`。
- 仓库：见 §4 改动清单（报告两份：本文件与调研笔记）。
- 沙箱冒烟：`projects/_local/r15-wb-e2e-v2/`（gitignored，未提交）。
- 运行时：`D:/Toolchains/tts/chatterbox/0.1.7`、`D:/Toolchains/tts/piper/1.9.3`（隔离 venv；未改仓库依赖）；HF cache 中的 `faster-whisper-small` 权重（未入库）。

## 6. 再触发复核（Round 14 验收提示词在 head 复跑，2027-01-01）

- **触发情况**：Orca 自动化再次以「Round 14 · 视频工作流完整验收 + 补齐剩余项」触发本分支。此时分支已含 Round 15 收尾（`bdba92db`）及若干并行会话的只读复核提交（Round 10–15 勘误、Round 1–7 引擎复核、Round 15 审计、Round 14 再触发复核等）；T1–T9 与 A–F 的结论见 §1–§2。**本轮唯一新增实测**是把 §2.A 里一直 `NOT_RUN` 的开源中文 TTS 跑通：Piper 1.9.3 中文合成 + faster-whisper `small` 回读。未新增仓库代码、未改依赖、未改 `.runtime/` 与 `Easel/`。
- **Piper 中文 TTS 实测（2027-01-01，Windows / Python 3.13.15 / CPU）**：
  1. `g2pw.tar.gz` 用 `curl -C -` 续传完成：112,991,734 B，sha256 `252c6f561c11014fbb243d70aec993a816d82109887b91edcda0261ab9967060`，解包到 `D:/Toolchains/tts/piper/1.9.3/g2pw-resources/g2pW`（`g2pw.onnx` 159,287,362 B + `config.py` + 单调/多音字表 + `version`）。
  2. 只向隔离 venv 装 piper 声明的 `[zh]` extra：g2pW 0.1.2、transformers 5.27.1、sentence-stream 1.4.0（连带 tokenizers 0.23.3 等）；**未进仓库依赖**。
  3. 合成命令（`--extra-models-dir` 指向 g2pW 资源）：
     `D:/Toolchains/tts/piper/1.9.3/Scripts/piper.exe -m voices/zh_CN-huayan-medium.onnx -c voices/zh_CN-huayan-medium.onnx.json --extra-models-dir D:/Toolchains/tts/piper/1.9.3/g2pw-resources -i zh.txt -f zh-huayan.wav`
     输入「大家好，这里是超玩实验室。今天实测一段开源中文语音合成。」→ 6.478 s、22050 Hz、单声道、pcm_s16le，285,740 B，sha256 `6183af05c931e9b38fa1250d4366787b30bde54503aadcb654453fea353ed18d`；CPU 墙钟 56 s（含一次性的 bert-base-chinese 分词器下载到 HF 缓存，权重本身不用）。中文素化需要 g2pW 的三张查表由已装的 `g2pW` 包提供（`_find_data_dir` 回退路径）。
  4. ASR 回读（faster-whisper 1.2.1 `small`，CPU int8，`HF_HOME=D:/Caches/huggingface`、`HF_HUB_OFFLINE=1`）：「大家好,这里是超玩实验室,今天实测一段开源中文与音合成。」——只有「语」→「与」一个同音字误差，其余逐字一致、标点位置正确。
  5. 记录：`runtime/piper.lock.json` 改为 `INSTALLED_AND_CHINESE_SYNTHESIS_MEASURED`，含 g2pW 校验值、包清单与本次实测块；探针文件（`zh.txt` / `zh-huayan.wav` / `transcribe.py`）放在 `D:/Temp/AI-Agents/claude/round14-tts-probe/`，未入库。**许可未变**：Piper 是 GPL-3.0-or-later，只作评测候选，不作生产依赖；一个能出声的 TTS 也不代表人审通过音色或旁白。
- **复核门禁（2027-01-01，本机）**：`python scripts/check_i18n.py` → 5 项 PASS；`python scripts/run_ci_tests.py --verify-coverage` → `CI test coverage OK: 221/221`；`python scripts/check_repo_secrets.py` → PASS（0 violations）。本轮改动只涉及 `runtime/piper.lock.json` 与本报告文字。
- **分支门禁旁注**：提交 `de163f00` 时，`python scripts/dev_check.py` 的 `doc_freshness` 曾失败——2027-01-01 的三笔代码提交（`78d24e9a` web 请求体 drain、`f57c54cf` Round 10 残留路径清理、`de163f00` 本 lock 的 `runtime/`）晚于 10 份文档的 `Last verified: 2026-12-31`；并行提交 `f283834f` 已把这 10 份文档（含 zh-CN 镜像）的验证日期改为 `2027-01-01` 并注明复核结论（事实未变），此后 `python scripts/check_doc_freshness.py` → `PASS: 18 tracked doc(s), 7 exempt`。同期的 `governance_ledger` 由并行提交对齐到 2027-01-01 后直接运行 PASS；分支在并行会话持续推送下 CI run 反复被新推送取消，最终以 PR 最新 head 的检查为准。
- **仍未变**：Chatterbox / F5-TTS / CosyVoice 中文合成仍 `NOT_RUN`（权重与 torch 体量）；§3 的 9 项需用户签字/真实数据事项不变；`production_ready` / `publish_authorized` 恒 `false`，`human_review` 保持 `PENDING_FOUNDER_REVIEW`；未自动批准、未自动发布、未调用付费 provider。
