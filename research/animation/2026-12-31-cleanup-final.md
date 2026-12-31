---
status: cleanup
canonical: false
issue: "#550"
date: 2026-12-31
round: "Round 10 · 最终清理 · Claude Code · claude-opus-5 · effort max"
reverified: 2027-01-01
---

# #550 Round 10 · 最终清理：退役项从项目删除，主链收口（2026-12-31）

> 口径：按用户 2026-12-31 指令「把需要去退役的直接从项目里面删干净……不是备份或整合，直接清除；视频工作流要一条完整主链」执行。依据 [Codex 最终审阅](2026-12-31-codex-final-review.md)（最新最权威）、[Round 3 §3 决策表与退役清单](2026-12-31-round3-final.md)、[Round 8](2026-12-31-round8-retest-report.md)/[Round 9 报告](2026-12-31-round9-retest-report.md) 与 [最终交付](2026-12-31-FINAL-DELIVERY.md)。本轮只做删除与一致性同步：不新增功能、不调用付费 provider、不调用 Codex、不合并 main、不批准人审、不发布、不提交私有/版权素材。所有删除为真删，未留 archive/legacy 副本。
>
> **再触发复核（2027-01-01）**：Orca 以 Round 10 提示词（原记 head `70b026e3`）再次触发本任务时，分支已经过 Round 11–15 收尾（当前 head 见 §7）。Round 10 的全部删除在现行代码树中仍然成立，没有任何退役项被恢复；本轮补删了 Round 10 遗漏的退役路径残留（§1.6），并把保留清单、最终主链与待办更新到 Round 15 状态（§2、§3、§6、§7）。**不重做已完成的删除，不新增功能。**

## 0. 一句话结论

退役项已从**代码、配置、测试、运行时记录与现行文档**中删除：Easel v0.2.1 回滚引擎、账号 DNA 的旧 `motion.allowed`/`forbidden` 效果白名单、旧「逐句单镜卡片 + 硬切拼接」整条脚本链及其测试与 CI 条目。默认链路不再指向任何退役项；视频主链为 **HyperFrames 0.10.75 shot-spec 渲染 + FFmpeg 合成**，**Pillow + FFmpeg** 保留为独立校验/离线回退，专项与待定引擎保留但都不作默认。`python scripts/dev_check.py` 12/12 通过；受影响 suites 全部通过，仅 1 项本机环境测试因宿主 Easel 工作台 profile 未重生成而失败（见 §5；2027-01-01 复跑已 14/14）。

**再触发复核（2027-01-01）**：Round 10 的删除在 Round 11–15 之后的现行树上仍全部成立；本轮补删 11 个文件里的退役路径/已删脚本残留（§1.6，例如 `render_cards.py`、`verify_easel_runtime.py` 的默认运行时仍指向已退役的 `.runtime/easel`），`resolve_easel.py` 去掉了无 `root` pin 时回落到退役路径的兜底。Round 11–15 把主链做成了唯一官方入口并验收（§3）；本轮只删残留、不动主链代码，`dev_check.py` 12/12 与受影响 suites 全部通过（`test_jianying_handoff.py` 6 项因本机未安装 `pyJianYingDraft==0.3.1` 而失败，属环境依赖，见 §7）。

## 1. 删除清单（真删，无备份）

### 1.1 删除的文件（9 个，已 `git rm`）

| 类别 | 路径 | 说明 |
|---|---|---|
| Easel v0.2.1 | `runtime/easel-runtime-v0.2.1.json` | v0.2.1 引擎验证来源记录 |
| Easel v0.2.1 | `runtime/easel-runtime.json` | 旧单文件来源记录（v0.2.1 专用；v0.3.0 起改为按引擎 `runtime/easel-runtime-<engine_id>.json`） |
| 逐句卡片硬切拼接 | `scripts/build_motion_film.py` | 每句一条旁白/一个 spec/一段 clip → trim → ffmpeg concat 硬切 → compose 的整条驱动（含 `PAD_S = 0.4` 逐段 pad） |
| 逐句卡片硬切拼接 | `scripts/build_code_animation_sample.py` | 该链的合成驱动（timeline、逐句配音、SRT 烧录） |
| 逐句卡片硬切拼接 | `scripts/split_narration_lines.py` | 按字幕句切分旁白 WAV 供逐句拼贴 |
| 逐句卡片硬切拼接 | `scripts/package_code_animation_sample.py` | 该链的审阅打包 |
| 逐句卡片硬切拼接 | `scripts/presenter_opening.py` | 仅被 `build_code_animation_sample.py` 使用的片头段 |
| 测试 | `tests/test_code_animation_consistency.py` | 上述链的测试 |
| 测试 | `tests/test_motion_build_reliability.py` | 上述链的测试 |

### 1.2 删除的配置 / 符号（按文件）

| 文件 | 删除内容 |
|---|---|
| `runtime/easel-pins.json` | 删除 `engines.v0.2.1` 整条声明（`active`/`workbench_engine` 仍为 `v0.3.0`）；顶层 `note` 记录 v0.2.1 于 2026-12-31 退役并移除；v0.3.0 的 note 去掉对 v0.2.1 的引用 |
| `config/accounts/x-superplay-1024.json`、`config/accounts/x-superplay-future-intelligence.json` | 删除 `visual.motion.allowed` 与 `visual.motion.forbidden`（旧效果白名单）；保留 `continuity_review`、`motion_profile`（调色板/grammars/style_variants/scene_templates/direction）与 `caption_style` |
| `runtime/easel-workbench-overlay.json` | `generated_profiles.digests` 中两个 `style.md` 的摘要更新为新 DNA 投影值（1024 `a98089f8…f2593a`，FI `5700540d…b442d`）；其余 10 项与 `overlay.digests` 未动 |
| `config/ci/test-suites.json` | 移除 `test_motion_build_reliability.py`、`test_code_animation_consistency.py` 两项（213 → 211） |
| `scripts/resolve_easel.py` | 删除 `PROVENANCE_FILE`、`_provenance()` 的旧 `easel-runtime.json` 候选、`_write_provenance()` 的旧单文件分支；来源记录只读写 `runtime/easel-runtime-<engine_id>.json`；清理指向 `.runtime/easel`/v0.2.1 的 docstring |
| `scripts/easel_engine.py` | 删除未使用的 `_baseline_provenance()`；docstring 改为按引擎记录规则，去掉 v0.2.1 专属表述 |
| `scripts/verify_easel_runtime.py` | `--record` 改为写 `runtime/easel-runtime-<engine_id>.json`（新增 `_engine_id_for_commit()`；未匹配到已声明引擎则不写）；清理 v0.2.1 注释 |
| `scripts/check_account_dna.py` | 删除 `visual.motion.allowed`/`forbidden` 非空与重叠校验；保留 `continuity_review` 校验 |
| `scripts/easel_profile.py` | `validate_profile_dna` 不再要求 `visual.motion.allowed`；`build_profile` 不再输出「动效白名单」行 |
| `scripts/account_route.py` | `ALTERNATIVES["EXPLANATORY"]` 删除 `python scripts/build_motion_film.py {project}` 这一步（保留 Huashu 预检步骤） |
| `scripts/m5_characterize.py` | `M5_SUITES` 移除已删的 `test_motion_build_reliability.py` |
| `scripts/render_article.py` | 过期注释「production v0.2.1 pin」改为「pinned Easel runtime pin」 |
| `scripts/test_basic.py` | 来源记录夹具改为按引擎文件名 `easel-runtime-<engine_id>.json`（断言未弱化） |
| `scripts/check_repo_secrets.py` | 仅更新文档行号位移后的既有 allowlist 行号（见 §1.4；非新增豁免） |
| `src/contentops/evidence/repo_source.py` | `_PRIORITY_PATHS` 移除已删的 `scripts/build_motion_film.py` |
| `src/contentops/media/motion_planner.py` | 自动规划身份指纹中移除已失效的 `motion_allowed` / `motion_forbidden` 两个键（白名单删除后的死键） |

### 1.3 测试同步（除删除的 2 个套件外）

| 文件 | 变化 |
|---|---|
| `tests/test_easel_pins.py` | 真实注册表断言改为只声明 `v0.3.0` 且 `v0.2.1` 已不存在（14 项，其中 1 项受宿主运行时影响，见 §5） |
| `tests/test_easel_runtime_safety.py` | 真实注册表单引擎断言替换 v0.2.1 回滚断言；合成双引擎夹具保留（通用守卫仍被测试） |
| `tests/test_easel_workbench_overlay.py` | 示例 DNA 去掉 `motion.allowed` 夹具 |
| `tests/test_skill_doctor.py` | 单引擎注册表下改用合成的第二引擎（含完整 pin 字段）验证「切换引擎后的发现」守卫 |
| `tests/test_production_gates.py` | RUNBOOK 引文更新为新句（去掉 v0.2.1 rollback），`ArticleTools.resolve` 改用 `pins.active_root(ROOT)` 而非已退役的 `.runtime/easel` |

`tests/test_easel_engine.py`、`test_easel_bootstrap_guard.py`、`test_easel_host_guard.py` 的 `v0.2.1`/rollback 字样全部是合成夹具在测通用多引擎守卫，未改且通过。

### 1.4 文档同步（现行文档；历史记录不改）

- 指令文件：`CLAUDE.md`、`AGENTS.md`（生产链写出主链；Easel 运行时只写 `.runtime/easel-v030/`；`.runtime/easel/` 作为已退役路径删除）。
- 现行双语/单语文档：`README.md` + `README.en.md`、`docs/CURRENT-STATE.{md,zh-CN.md}`、`docs/ARCHITECTURE.{md,zh-CN.md}`、`docs/UPSTREAM-EASEL.{md,zh-CN.md}`、`docs/RUNBOOK.{md,zh-CN.md}`、`docs/FILE-PLACEMENT-POLICY.{md,zh-CN.md}`、`docs/MOTION-WORKFLOW-SPEC.{md,zh-CN.md}`、`docs/PLATFORM-INTEGRATION-STATUS.{md,zh-CN.md}`、`docs/PRD.{md,zh-CN.md}`、`docs/GETTING-STARTED.{md,zh-CN.md}`、`docs/GLOSSARY.{md,zh-CN.md}`、`docs/SKILL-REGISTRY.{md,zh-CN.md}`、`docs/EASEL-CAPABILITY-INVENTORY.md`、`docs/PRD-EASEL-V030-FOUNDATION.{md,en.md}`（仅加 2026-12-31 状态行，正文明确为历史迁移计划快照）、`docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md`、`docs/DUAL-LINE-PLATFORM-MATRIX.md`、`docs/MEDIA-PROVIDER-CONTRACT.md`、`templates/short-video-v1.md`、`architecture-map/map.js`。
- 因文档行数位移，`scripts/check_repo_secrets.py` 里**既有**的 5 组 `windows_project_path` 文档占位路径 allowlist 行号相应更新（仍是原有 8 处示例路径，未新增豁免；`repo-secrets PASS, 0 violations`）。
- **明确保留为历史、不改**：`docs/adr/**`（ADR-001/003/007/012/015/016/022/023 含 v0.2.1/rollback/sole compositor 措辞）、`docs/governance/ARCHIVE-SALVAGE-LEDGER.md`、`docs/ARCHITECTURE-AUDIT-2026-11-10.md`、`docs/AUDIT-REPORT.md`、`docs/CONVERGENCE-REQUIREMENTS-2026-11-01.md`、`docs/CONTENTOPS-ARCHITECTURE-REFACTOR-2026-11-09.zh-CN.md`、`docs/m5-baseline/**`、`docs/PRD-RECORDING-TO-PLATFORM.*`（Proposed）、`docs/PRD-ANIMATION-SKILLS-INTEGRATION.*`（需求记录）、`research/**`、`reports/**`、`projects/**`（含 pinned 快照与历史回执）、`runtime/easel-engine-switch.json`（append-only 历史日志，含 v0.2.1 切换条目）。

### 1.5 有退役结论但无专用代码可删的项

- **整屏替换（replace）转场**：Round 3 §3.2 自述「已无专用代码，仅旧模板习惯」。本轮无代码可删；其效果白名单条目（`crossfade`/`fade_in`/`fade_out` 等）已随 `visual.motion.allowed` 删除，现行文档不再把它当默认。
- **无新状态的固定尾白 / 长停留**：旧做法来自逐句旁白与剪辑参数，不是独立模块；载有 `PAD_S = 0.4` 与逐句拼接的 `scripts/build_motion_film.py` 已删除。现行 shot-spec 链由 `caption_events` 与旁白实测时间决定节拍。

### 1.6 再触发补删（2027-01-01，Round 10 遗漏的退役路径残留）

Round 10 删除了退役能力本体，但现行代码里仍有一批**默认路径/文案/测试**指向已退役的 `.runtime/easel`（v0.2.1 回滚树）。本轮逐个改为从 `runtime/easel-pins.json` 解析现行引擎根（v0.3.0：`.runtime/easel-v030`）：

| 文件 | 改动 |
|---|---|
| `scripts/render_cards.py` | `RUNTIME_ROOT = ROOT / ".runtime" / "easel"` → `pins.active_root(ROOT, fallback=True)`（与 `render_article.py` 一致）；导入 `contentops.easel.pins`；docstring 工具路径改为「active Easel runtime（v0.3.0：`.runtime/easel-v030`）」 |
| `scripts/verify_easel_runtime.py` | 模块默认 `RUNTIME`（也是 `--runtime` 的默认值）由 `.runtime/easel` 改为 `pins.active_root(ROOT, fallback=True)` |
| `scripts/render_article.py` | docstring 的 `.runtime/easel/skills/...` 路径与 `--runtime-root` 帮助文案改为现行运行时根 |
| `scripts/easel_host.py` | `--workbench` 帮助与 docstring 的「instead of / never the rollback `.runtime/easel`」改为「active engine runtime tree / legacy `.runtime/easel`」 |
| `src/contentops/graphic/articles.py` | `ARTICLE_UPSTREAM_TOOL_MISSING` 的排查提示由 `runtime/easel.lock.json` + `.runtime/easel checkout` 改为 `runtime/easel-pins.json` + 现行运行时树 |
| `src/contentops/workflow/copy_review.py` | `VIDEO_TIMELINE` 注释不再写已删脚本 `build_motion_film`（改为「由实测旁白时长生成」的通用表述） |
| `src/contentops/media/jianying_handoff.py` | docstring「Easel v0.2.1 already produces the finished film」→「生产流水线已产出成片」（不再把已退役引擎写成生产者） |
| `scripts/resolve_easel.py` | 删除 `pin["root"]` 缺失时回落到 `.runtime/easel` 的兜底；无 `root` 的 pin 直接返回 `BLOCKED`（`PINS_UNREADABLE: ... declares no repository-relative root`） |
| `tests/test_render_cards.py`、`tests/test_minimax_speech.py`、`tests/test_easel_pins.py` | 实机检查/夹具路径由 `ROOT / ".runtime" / "easel"` 改为 `pins.active_root(ROOT, fallback=True)`（或 `pins.active_root(ROOT)`），使本机真检查指向 v0.3.0 而不是永不存在的退役树 |

**有意保留、不再删的残留（不是默认链路）**：
- `src/contentops/easel/pins.py::active_root(..., fallback=True)` 仍返回 `.runtime/easel`：只服务没有 pin 注册表的合成根（测试夹具），真实仓库一律走注册表；`scripts/test_basic.py` 与 `tests/test_production_gates.py` 的合成夹具依赖它。
- `src/contentops/easel/host.py::LEGACY_RUNTIME_TREE` 与 `scripts/easel_profile.py` 的 `.runtime/easel` 字符串：前者仅在仓库没有 `runtime/easel-pins.json` 时作为拒绝/阻断判定输入，后者是拒绝把旧树当工作台的守卫。
- `tests/test_easel_bootstrap_guard.py`、`test_easel_host_guard.py`、`test_easel_runtime_safety.py`、`test_easel_engine.py` 里的 `v0.2.1` / `.runtime/easel`：合成的多引擎回滚夹具，测的是通用守卫（Round 10 已说明保留）。
- `config/accounts/x-superplay-english.json` 的 `visual.video_motion.backend = huashu-art-motion`：X_EDITORIAL 段的旧字段，不在 M5 引擎解析路径、无代码读取（[Round 1 报告](2026-12-31-round1-decoupling-engine-report.md) §表已记录未动）。
- 文案/语料里的 `v0.2.1` 字样（`scripts/run_v1.py` 旁白、`src/contentops/media/lexicon.py` 读音表、账号描述文本、历史截图说明）：内容数据与历史事实，不是退役能力，不改。

## 2. 保留清单（分类 + 一句理由）

| 类别 | 保留项（代码/配置） | 一句理由 |
|---|---|---|
| **主链 · 唯一官方入口** | `scripts/make_content.py`（`answer` / `check` / `status` / `run --mode STRICT`）、`scripts/produce_video.py`、`scripts/m5_production.py`（阶段 `bundle → sources → media_use → claims → assets → script → narration → motion → subtitles → storyboard → avatar → compose → QC → visual QC → review`）、`src/contentops/workflow/m5_*.py`（含 `m5_ffmpeg_compose.py`、`renderer_route.py`）、`src/contentops/workflow/m5_preflight.py` | Round 11 收敛的唯一正式生产入口：门禁全绿后 `make_content run` → `produce_video` → M5 全阶段 → `QC_PASSED`，非官方入口（直接 `m5_production` / `produce_video`）无 intent 时拒绝，或用 `--diagnostic` 显式标为诊断 |
| **主链 · 渲染与合成** | `scripts/engine_render.py`（`--engine hyperframes` / `--compose`）、`src/contentops/media/shot_engine.py`、`src/contentops/media/engine_registry.py`、`scripts/shot_spec_dna.py`、`scripts/video_eval.py`、`scripts/qc_video.py`、`runtime/media-use-*` | 引擎中立的 shot spec 由 HyperFrames 0.10.75 渲纯画面、FFmpeg 8.1.1 合成音画（`compose.engine` 默认 `ffmpeg`，`easel` 只有显式声明才用），回执 `contentops.engine-receipt/v1`；默认不硬绑引擎、DNA 不选后端 |
| **主链 · 控制面（Round 12–15，T4–T9）** | `src/contentops/ledger/`、`scripts/project_ledger.py`（Project/Run ledger、哈希链与 receipt 信封）；`src/contentops/workbench/`、`scripts/workbench.py`（Project Host + CLI，`approve`/`reject` 仅具名人类）；`src/contentops/evidence/rights_ledger.py`、`scripts/evidence_rights_ledger.py`、`scripts/material_needs.py`、`src/contentops/media/simulated_recording.py`；`src/contentops/compliance/gate.py`、`scripts/compliance_check.py`、`config/platforms/video-safe-zone.json`；`scripts/video_feedback_48h.py` | T4–T9 的账本、证据/权利、合规门禁、安全区与 48h 回流是主链的控制面（只读/受校验命令 + operation receipt），不改变「一条 shot-spec 主链」本身；全部不自动发布、不自动批准 |
| **主链 · 旁白与回检（Round 11/14/15）** | `scripts/synthesize_narration.py`、`src/contentops/media/minimax_speech.py`（订阅制、`allow_payg:false`）、`src/contentops/media/asr_detector.py`、`src/contentops/workflow/m5_asr_stage.py`、`runtime/faster-whisper.lock.json`、`runtime/chatterbox.lock.json`、`runtime/piper.lock.json` | 旁白支持 `existing`（已有录音）/`sapi`/`minimax-clone`（订阅）；ASR 回检按显式策略 `auto`/`local`/`not-run`，无检测器时留 `NOT_RUN` 证据并交人抽听；TTS/ASR 的 lock 只记录实测事实（Piper 为 GPL-3.0-or-later，不作生产依赖） |
| **等价回退 / 独立校验** | `engine_render.py --engine pillow-ffmpeg`（Pillow 12.3.0 + FFmpeg 8.1.1） | 同一 spec 的第二实现：发布前独立复渲校验与无 Node/Chrome 环境的显式离线回退 |
| **专项留用 · Remotion 4.0.551** | `remotion-film`（`engine_render.py` / `engine_registry.py`）、clip 路径 `scripts/animation_render.py`、`extensions/animation-remotion/` | React 组件/单镜复用时的专项渲染器；`title_card`/`rag_flow` 可试，`comparison`/`annotation` 深色对比度修复后再验 |
| **专项留用 · Manim 0.22.1** | `scripts/manim_render.py`、`scripts/manim_scenes.py`、`runtime/manim.lock.json` | 公式揭示/推导专项（`math_formula_reveal`、`formula_derivation`），其余模板按报告修正后复验 |
| **专项留用 · Motion Canvas 3.17.2** | `scripts/motion_canvas_adapter.py`、`extensions/motion-canvas/`、`runtime/motion-canvas.lock.json` | Codex 最终审阅「保留编辑器图解专项；暂停无人值守主链」——保留专项、不作默认 |
| **专项留用 · Easel v0.3.0** | `runtime/easel-pins.json`（仅 `v0.3.0`）、`runtime/easel.lock.json`、`runtime/easel-runtime-v0.3.0.json`、`scripts/assemble_easel.py`、`scripts/resolve_easel.py`、`scripts/verify_easel_runtime.py`、`src/contentops/easel/`、`scripts/easel_profile.py`、`scripts/rebuild_easel_workbench.py` 等 | ADR-023 现有钉住引擎与合成对照；本轮只移除 v0.2.1，不动 v0.3.0 |
| **暂停待补测 · Huashu Art Motion 1.3.2** | `scripts/huashu_motion_adapter.py`、`scripts/huashu_render.py`、`src/contentops/media/motion_planner.py`、`src/contentops/media/huashu_runtime.py` | Codex 最终审阅：整片交付 FAIL（暂停整片路径）、白板按单镜复核；`motion_planner.build_auto_plan` 只在操作者显式选 `huashu-art-motion` 时可达，不在默认链路；Round 10 只删其旧白名单与死键，不删适配器代码 |
| **暂停待补测 · Huashu Motion 0.3.1** | `scripts/huashu_motion_backend.py`、`scripts/huashu_motion.py`、`src/contentops/media/huashu_motion.py` | GSAP 单镜试验；暂停作为通用链路，适配器保留 |
| **通用能力** | `engine_registry`、`shot_engine`、`engine_render`、`src/contentops/workflow/motion_backend.py`（显式选择才生效，未选即 `unset`）、`config/ci/test-suites.json`（Round 15 时 221 套件）、`unified matrix` 等 | 引擎插拔与注册契约是公共能力，未删 |
| **历史记录** | `runtime/easel-engine-switch.json`、`docs/adr/**`、`research/**`、`reports/**`、`projects/**` | 审计/决策历史不是退役能力本身，不参与默认链路 |

## 3. 最终的完整主链流程（视频工作流，Round 15 状态）

> 这是 Round 11–15 实现并验收（T1–T9）后的唯一主链；Round 10 的图是同一引擎主链的早期版本，入口以本图为准。主链代码全部保留，退役项不在链上任何位置。

```
S0 Brief 立项（显式选账号：未来智能 / 1024）· 账号 DNA 只给视觉/证据约束，不选引擎
        │  content-intent / production-intent（六项人工门禁回答）
        ▼
S1 调研与证据：precopy-research/v1 + sources/source-refs.json（权限/权利）
S2 方案：proposer route 在此锁定渲染器与合成器（显式选择，无默认引擎硬绑）
S3 口播稿：script/master.md → script.json + claims.json；copy_review --check（hook/CTA/防泄漏）
S4 分镜/镜头计划：storyboard / cut-plan；安全区（config/platforms/video-safe-zone.json）
S5 旁白：existing | sapi | minimax-clone（订阅，allow_payg:false）→ narration.wav
      + ASR 回检（asr_detector: auto/local/not-run；无检测器 → NOT_RUN 证据，不冒充通过）
S6 素材：assets/source 清单（generated=true 不当证据；模拟录屏明确标注、real_source_duration_ratio 单独计）
S7 时间线/EDL：唯一 timeline；字幕与旁白同源（caption_events 带 <hl> 词组高亮）
S8 渲染：引擎中立 shot spec
      ├─ 主链：HyperFrames 0.10.75  python scripts/engine_render.py --engine hyperframes --spec <shot-spec.json> --out-dir <out> --output pure.mp4 --json
      ├─ 等价回退/独立校验：Pillow 12.3.0 + FFmpeg  python scripts/engine_render.py --engine pillow-ffmpeg --spec <同一 spec> --out-dir <out> --output pure.mp4 --json
      └─ 专项（只在显式选择时）：remotion-film / remotion clip / manim / motion-canvas / huashu-art-motion（白板单镜）/ huashu-motion / easel compose
   合成：FFmpeg 8.1.1（libx264 + AAC 160k 单声道 + BT.709 tv）
      python scripts/engine_render.py --compose --clips <pure.mp4> --audio <voice.wav> --out <final.mp4> --json
      （compose.engine 默认 ffmpeg；easel 只在项目显式声明 compose.engine: easel 时使用）
S9 QC：scripts/video_eval.py <final.mp4> --account <slug> --json（硬项 + 建议项）
      + scripts/qc_video.py projects/<slug>（技术 QC：ffprobe/抽帧/亮度/响度/字幕/claim/ASR）
      + 合规门禁 scripts/compliance_check.py（6 步具名 attestation + AI 标识 + 平台词库，fail closed）
S10 人审：具名人类在 workbench（scripts/workbench.py approve/reject 或 Web 回环工作台）签 review；
      自动流程停在 human-review PENDING_FOUNDER_REVIEW，production_ready=false / publish_authorized=false
S11 交付/学习：平台变体/标题/封面（标题封面先行）；48h 数据 scripts/video_feedback_48h.py（import → ANALYSIS → LEARNING_FEEDBACK）
```

**唯一官方入口（Round 11 收敛）**

```
python scripts/make_content.py answer  ...        # 记录六项人工门禁回答 / 旁白选择
python scripts/make_content.py check              # 8 道路由门禁（account/copy_review/evidence_links/asset_sufficiency/avatar_bookends/style_audio/runtime_readiness/precopy_research）
python scripts/make_content.py run --mode STRICT  # 门禁 → produce_video → m5_production → shot-spec 渲染 → FFmpeg 合成 → qc_video → visual QC → human-review
```

- 主入口 `make_content.py run` 是唯一正式生产入口；`scripts/produce_video.py`、`scripts/m5_production.py` 直接调用时没有 `receipts/production-intent.json` 会被拒绝，`--diagnostic` 才可跳过并明确标记 `diagnostic: true`。
- 工作台/Agent：`scripts/workbench.py advance <project>` 调同一组受校验的 Host 命令推进同一主链（Round 15 §2.E 冒烟：`produce-video → qc-video → waiting_on human-review`），`approve`/`reject` 只能具名人类签。
- 控制面：Project/Run ledger（`project_ledger.py` 哈希链）、证据/权利账本（`evidence_rights_ledger.py`）、素材需求（`material_needs.py`）、合规门禁（`compliance_check.py`）、48h 回流（`video_feedback_48h.py`）贯穿 S0–S11；`media_use` 在 clean checkout 无可信 lock 时显式 `NOT_RUN`。
- 默认链路上不存在任何退役项：没有 Easel v0.2.1、没有 `.runtime/easel` 默认路径、没有旧 `motion.allowed` 白名单、没有逐句卡片拼接脚本、没有默认整屏替换或固定尾白模板；`render_cards.py` / `verify_easel_runtime.py` / `render_article.py` 的默认运行时根都从 `runtime/easel-pins.json` 解析（v0.3.0）。

## 4. 验证记录（2026-12-31，本 worktree）

| 检查 | 结果 |
|---|---|
| `python scripts/dev_check.py` | **12/12 PASS**（repo_policy、repo_secrets、untracked_projects、subprocess_policy、skill_references、docs_check、i18n_check、doc_freshness、branch_registry、governance_ledger、basic_tests 12/12、whitespace） |
| `python scripts/check_account_dna.py` | PASS（3 账号） |
| `python tests/test_production_gates.py` | 72/72 OK |
| `python tests/test_m5_motion_integration.py` | 112/112 OK |
| `python tests/test_easel_pins.py` | 13/14（见 §5 宿主环境项） |
| `python tests/test_easel_engine.py` / `test_easel_bootstrap_guard.py` / `test_easel_runtime_safety.py` / `test_easel_host_guard.py` | 7/7、11/11、19/19、28/28 |
| `python tests/test_engine_registry.py` | 22/22 |
| `python tests/test_account_route.py` | 13/13 |
| `python tests/test_copy_review_integrity.py` | 30/30 |
| `python tests/test_account_dna.py` | 45 passed / 2 skipped（Easel catalog 缺席时的既有跳过） |
| `python tests/test_easel_workbench_overlay.py` / `test_easel_offline_task.py` / `test_easel_workbench_rebuild.py` | 46/46、19/19、5/5 |
| `python tests/test_skill_doctor.py` / `test_shot_spec_dna.py` / `test_account_discovery.py` | 13/13、8 OK、23/23 |
| `python scripts/resolve_easel.py --offline` | OK（按记录来源信任 v0.3.0，`engine_id: v0.3.0`） |

### 4.2 再触发复核（2027-01-01，Round 15 之后）

| 检查 | 结果 |
|---|---|
| `python scripts/dev_check.py` | **12/12 PASS**（repo_policy、repo_secrets 1642 tracked 0 violations、untracked_projects、subprocess_policy、skill_references、docs_check、i18n_check、doc_freshness、branch_registry、governance_ledger、basic_tests 12/12、whitespace） |
| `python tests/test_render_cards.py` | 18 passed / 1 skipped（live render skipped: `PLAYWRIGHT_BROWSER_MISSING`，本机无匹配 Chromium） |
| `python tests/test_render_articles.py` | 38/38 ok |
| `python tests/test_easel_pins.py` | 14/14 ok |
| `python tests/test_easel_engine.py` / `test_easel_runtime_safety.py` / `test_easel_bootstrap_guard.py` / `test_easel_host_guard.py` | 7/7、20/20、11/11、28/28 |
| `python tests/test_minimax_speech.py` | 89/89 ok |
| `python tests/test_skill_doctor.py` / `test_production_gates.py` | 13 OK、79 OK |
| `python tests/test_copy_review_integrity.py` / `test_shared_copy.py` | 30/30、18 OK |
| `python tests/test_jianying_handoff.py` | **6 failed**：`LIBRARY_MISSING` —— 本机未安装 `pyJianYingDraft==0.3.1`（`requirements.txt` 声明的依赖；本轮只改了该模块 docstring，不是本次改动引入；CI 安装依赖后运行） |
| `python scripts/test_basic.py` | 12/12 |
| `python scripts/resolve_easel.py`（在线）与 `--offline` | 均 `OK`（`.runtime/easel-v030`，`v0.3.0`，verified blobs 1071，overlay + generated profiles） |
| `python scripts/render_cards.py --help` / `verify_easel_runtime.py --help` | 正常；默认运行时根解析为 `.runtime/easel-v030` |

## 5. 宿主注意事项（不影响仓库代码，但会影响带 `.runtime` 的机器）

1. **Easel v0.3.0 工作台生成 profile 需重生成**：`visual.motion.allowed` 删除后，`scripts/easel_profile.py` 产出的 `style.md` 不再含「动效白名单」行，且 `runtime/easel-workbench-overlay.json` 的 `generated_profiles.digests` 已更新为新投影。已安装的 `.runtime/easel-v030/profiles/<account>/style.md` 若仍是旧 DNA 产物，本机 `resolve_easel()` 在线校验会报 `profile_freshness MISMATCH`（离线 `--offline` 仍 OK），`tests/test_easel_pins.py::test_resolution_reports_the_engine_it_used` 因此失败 1 项。按项目规则本轮**未修改** `.runtime/easel-v030/`。**2027-01-01 复跑**：本机 `resolve_easel.py`（在线）与 `test_easel_pins.py` 14/14 均 OK，说明该机工作台 profile 已刷新；换机仍可能遇到同一问题。刷新方式（二选一，官方生成器）：
   - `python scripts/easel_profile.py --account x-superplay-1024 --write --workbench .runtime/easel-v030`
   - `python scripts/easel_profile.py --account x-superplay-future-intelligence --write --workbench .runtime/easel-v030`
   - 或在需要时按 `scripts/rebuild_easel_workbench.py` 重建工作台实例。主仓检出的 `.runtime/easel-v030` 同样需要刷新。
2. CI（干净检出、无 `.runtime`）中 `test_easel_pins` 的在线解析测试按既有设计 SKIP，不会失败。

## 6. 仍待用户拍板

1. **旧 Huashu 自动规划卡片模板本体**：本轮删除了旧 `motion.allowed` 白名单、旧默认绑定与死键；`motion_planner.build_auto_plan` 的六类自动规划模板（`architecture_flow`、`state_transition`、`code_focus`、`evidence_zoom`、`metric_transition`、`comparison_reveal`）仍作为**暂停待补测引擎 Huashu Art Motion 的适配器代码**保留（只在显式选择 `huashu-art-motion` 时可达，不在默认链路；Codex 最终审阅也写「退役旧自动卡片默认用法不等同删除所有模板」）。若要把这六类模板连适配器一起删除，会改动 `motion_planner.py`、`m5_motion_stage.py` 与 112 项 M5 测试，需要单独拍板。
2. **Motion Canvas 3.17.2**：Round 3 曾判「建议退役」，Codex 最终审阅改为「保留编辑器图解专项；暂停无人值守主链」。本轮按最新结论保留专项；若要按 Round 3 退役，需再删适配器/扩展/锁文件。
3. **ADR-023 与主链地位**：现行文档已把 HyperFrames 0.10.75 + FFmpeg 合成写成主链、Pillow+FFmpeg 为独立校验/离线回退；ADR-023 仍是 Draft 且写着「Easel 为唯一成片合成器」（历史决策记录未改）。是否正式接受/改写 ADR-023 以确认主链与 Easel v0.3.0 的合成对照定位，待用户决定。
4. **HyperFrames 导入锁 0.8.222 vs 实渲 0.10.75**：顶层 `runtime/` 中 media-use 基线仍含 0.8.222（Codex：「0.8.222 保留兼容基线」）；是否把生产导入锁对齐到 0.10.75 仍待决定。
5. **Codex 最终审阅 §5 的生产项**：下一轮双账号安全区成片、1024 授权真实录屏重做、响度到 −14±1 LUFS、360px 带声盲评与具名真人签署——均非清理范围，仍待办。
6. **历史文档**：`docs/adr/**` 与历史审计/基线/Proposed PRD 里的 v0.2.1 措辞按「历史不改」保留；如需统一措辞，另行一个文档 PR。

**Round 11–15 之后的更新（2026-12-31 晚，[Round 15 验收](2026-12-31-video-workflow-acceptance.md) §3）**：
- 已由后续轮次关闭/推进的：主链官方入口与 T1–T9 控制面已实现并验收（Round 11–15；上列 5 的「下一轮双账号安全区成片」已重排重渲，参数模型六区 0 命中）；T5 高亮已验收；Round 14 MiniMax 订阅旁白端到端出片。
- 仍待用户签字/提供（自动化不代签）：
  1. 合规门禁具名签署（`compliance/checklist.json` 6 步 attestation + AI 标识 + 平台词库）；`compliance_check.py` 无签署时按设计 FAIL。
  2. 1024 真实授权录屏（`real_source_duration_ratio = 0`；现有为已授权模拟替身，不计真实比例）。
  3. 48h 真实平台数据导入（`video_feedback_48h.py` 目前只有合成夹具）。
  4. 真机安全区复核（`config/platforms/video-safe-zone.json` 为参数模型；像素检查只证明片内墨迹在模型框内）。
  5. 人审签名（`human-review.json` 保持 `PENDING_FOUNDER_REVIEW`、`production_ready:false`、`publish_authorized:false`；`workbench.py approve` 只能由具名人类执行）。
  6. 生产旁白音色（本机无克隆凭据；Round 14 成片是临时系统音色 `temporary_audition_only: true`）。
  7. media-use 可信运行时（clean checkout 无 lock → `media_use` 显式 `NOT_RUN`）。
  8. 开源 TTS 中文合成（Chatterbox / F5-TTS / CosyVoice `NOT_RUN`；Piper GPL-3.0-or-later 不作生产依赖）。
  9. 安全区重渲后的动效取舍（`active_ratio` 50.2% / 45.9% → 37.7% / 36.7%，硬项仍 PASS）与真机复核。
  10. 响度 −21.1 / −21.7 LUFS 未达 −14±1；#437 BGM 曲库仍 0/5。

Refs #550

## 7. 再触发复核记录（Round 10 提示词在 Round 15 之后复跑，2027-01-01）

- **触发情况**：Orca 自动化以 Round 10 提示词（提示词记 head `70b026e3`）再次触发本分支。此时分支已完成 Round 10–15（Round 10 清理 `e061a783`/de8cfdcd、Round 11 `45ce93f7`、Round 12 `982de901`、Round 13 `5a0c22b2`、Round 14 `4c68147a`、Round 15 `58405279`，随后为报告/CI 记录提交与 FINAL-DELIVERY 的 Round 10–15 勘误表 `49691619`；本轮开始时的 head 为 `ee7f963e`）。
- **Round 10 删除仍成立**：9 个退役文件不存在（`scripts/build_motion_film.py`、`build_code_animation_sample.py`、`split_narration_lines.py`、`package_code_animation_sample.py`、`presenter_opening.py`、`runtime/easel-runtime-v0.2.1.json`、`runtime/easel-runtime.json`、`tests/test_code_animation_consistency.py`、`tests/test_motion_build_reliability.py`）；`runtime/easel-pins.json` 仍只声明 `v0.3.0`；两账号 DNA 无 `visual.motion.allowed`/`forbidden`；`config/ci/test-suites.json` 无已删套件。Round 11–15 没有把任何退役项重新接回默认链路。
- **本轮新增的删除**：见 §1.6（11 个文件的退役路径/已删脚本残留）；`resolve_easel.py` 不再回落到 `.runtime/easel`。没有新增功能、没有改动主链行为、没有备份/归档任何文件。
- **本轮改动清单**：`scripts/render_cards.py`、`scripts/render_article.py`、`scripts/verify_easel_runtime.py`、`scripts/easel_host.py`、`scripts/resolve_easel.py`、`src/contentops/graphic/articles.py`、`src/contentops/workflow/copy_review.py`、`src/contentops/media/jianying_handoff.py`、`tests/test_render_cards.py`、`tests/test_minimax_speech.py`、`tests/test_easel_pins.py`、本报告。
- **门禁**：`python scripts/dev_check.py` 12/12 PASS；§4.2 所列受影响 suites 全绿（`test_jianying_handoff.py` 6 项 `LIBRARY_MISSING` 为本机缺 `pyJianYingDraft`，非本轮引入）。提交推送后 CI 结果记录在 Draft PR #559 的 check rollup。
- **未做（约束）**：未合并 `main`（PR #559 保持 Draft）；未批准人审；未发布；未调用付费 provider；未调用 Codex；未提交私有/版权素材；未改 `.runtime/easel-v030/` 与 `Easel/`。

Refs #550
