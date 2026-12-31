---
status: cleanup
canonical: false
issue: "#550"
date: 2026-12-31
round: "Round 10 · 最终清理 · Claude Code · claude-opus-5 · effort max"
---

# #550 Round 10 · 最终清理：退役项从项目删除，主链收口（2026-12-31）

> 口径：按用户 2026-12-31 指令「把需要去退役的直接从项目里面删干净……不是备份或整合，直接清除；视频工作流要一条完整主链」执行。依据 [Codex 最终审阅](2026-12-31-codex-final-review.md)（最新最权威）、[Round 3 §3 决策表与退役清单](2026-12-31-round3-final.md)、[Round 8](2026-12-31-round8-retest-report.md)/[Round 9 报告](2026-12-31-round9-retest-report.md) 与 [最终交付](2026-12-31-FINAL-DELIVERY.md)。本轮只做删除与一致性同步：不新增功能、不调用付费 provider、不调用 Codex、不合并 main、不批准人审、不发布、不提交私有/版权素材。所有删除为真删，未留 archive/legacy 副本。

## 0. 一句话结论

退役项已从**代码、配置、测试、运行时记录与现行文档**中删除：Easel v0.2.1 回滚引擎、账号 DNA 的旧 `motion.allowed`/`forbidden` 效果白名单、旧「逐句单镜卡片 + 硬切拼接」整条脚本链及其测试与 CI 条目。默认链路不再指向任何退役项；视频主链为 **HyperFrames 0.10.75 shot-spec 渲染 + FFmpeg 合成**，**Pillow + FFmpeg** 保留为独立校验/离线回退，专项与待定引擎保留但都不作默认。`python scripts/dev_check.py` 12/12 通过；受影响 suites 全部通过，仅 1 项本机环境测试因宿主 Easel 工作台 profile 未重生成而失败（见 §5）。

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

## 2. 保留清单（分类 + 一句理由）

| 类别 | 保留项（代码/配置） | 一句理由 |
|---|---|---|
| **主链** | `scripts/engine_render.py`（`--engine hyperframes` / `--compose`）、`src/contentops/media/shot_engine.py`、`src/contentops/media/engine_registry.py`、`scripts/shot_spec_dna.py`、`scripts/video_eval.py`、`scripts/qc_video.py`、`scripts/m5_production.py`、`runtime/media-use-*` | 唯一生产方向：引擎中立的 shot spec 由 HyperFrames 0.10.75 渲纯画面、FFmpeg 合成音画，回执 `contentops.engine-receipt/v1`，默认不硬绑引擎、DNA 不选后端 |
| **等价回退 / 独立校验** | `engine_render.py --engine pillow-ffmpeg`（Pillow 12.3.0 + FFmpeg 8.1.1） | 同一 spec 的第二实现：发布前独立复渲校验与无 Node/Chrome 环境的显式离线回退 |
| **专项留用 · Remotion 4.0.551** | `remotion-film`（`engine_render.py` / `engine_registry.py`）、clip 路径 `scripts/animation_render.py`、`extensions/animation-remotion/` | React 组件/单镜复用时的专项渲染器；`title_card`/`rag_flow` 可试，`comparison`/`annotation` 深色对比度修复后再验 |
| **专项留用 · Manim 0.22.1** | `scripts/manim_render.py`、`scripts/manim_scenes.py`、`runtime/manim.lock.json` | 公式揭示/推导专项（`math_formula_reveal`、`formula_derivation`），其余模板按报告修正后复验 |
| **专项留用 · Motion Canvas 3.17.2** | `scripts/motion_canvas_adapter.py`、`extensions/motion-canvas/`、`runtime/motion-canvas.lock.json` | Codex 最终审阅「保留编辑器图解专项；暂停无人值守主链」——保留专项、不作默认 |
| **专项留用 · Easel v0.3.0** | `runtime/easel-pins.json`（仅 `v0.3.0`）、`runtime/easel.lock.json`、`runtime/easel-runtime-v0.3.0.json`、`scripts/assemble_easel.py`、`scripts/resolve_easel.py`、`scripts/verify_easel_runtime.py`、`src/contentops/easel/`、`scripts/easel_profile.py`、`scripts/rebuild_easel_workbench.py` 等 | ADR-023 现有钉住引擎与合成对照；本轮只移除 v0.2.1，不动 v0.3.0 |
| **暂停待补测 · Huashu Art Motion 1.2.0** | `scripts/huashu_motion_adapter.py`、`scripts/huashu_render.py`、`src/contentops/media/motion_planner.py`、`src/contentops/media/huashu_runtime.py` | 整片路径暂停、白板按单镜复核；`motion_planner.build_auto_plan` 只在操作者显式选 `huashu-art-motion` 时可达，不在默认链路；本轮只删其旧白名单与死键，不删适配器代码 |
| **暂停待补测 · Huashu Motion 0.3.1** | `scripts/huashu_motion_backend.py`、`scripts/huashu_motion.py`、`src/contentops/media/huashu_motion.py` | GSAP 单镜试验；暂停作为通用链路，适配器保留 |
| **通用能力** | `engine_registry`、`shot_engine`、`engine_render`、`src/contentops/workflow/motion_backend.py`（显式选择才生效，未选即 `unset`）、`config/ci/test-suites.json`（211 套件）、`unified matrix` 等 | 引擎插拔与注册契约是公共能力，未删 |
| **历史记录** | `runtime/easel-engine-switch.json`、`docs/adr/**`、`research/**`、`reports/**`、`projects/**` | 审计/决策历史不是退役能力本身，不参与默认链路 |

## 3. 最终的完整主链流程（视频工作流）

```
输入与门禁（与引擎无关）
  00_brief / 研究（precopy-research、creator-grill）→ script 文案/claims 审核
  project.yaml（account_slug、motion 显式选择；未选 = unset，不猜默认引擎）
  旁白 WAV + SRT（实测句起止毫秒；字幕含 <hl> 词组高亮由 shot spec caption_events 承载）
        │
        ▼  引擎中立 shot spec（唯一主时间轴：text / data / stage(objects, ticks, progress,
           text_events, lanes) / media(from_frame,to_frame,source_frame,crop,rect) /
           typography / layout / caption_events / palette / safe_area / evidence_refs）
  validate：scripts/shot_spec_dna.py + contentops.media.shot_engine 证据绑定（缺文件/哈希不符/
           换 A/B/错帧/改读数 → 渲染前拒绝）
        │
        ▼  主链纯画面渲染（HyperFrames 0.10.75，显式选择的引擎）
  python scripts/engine_render.py --engine hyperframes \
      --spec <shot-spec.json> --out-dir <out> --output pure.mp4 --json
  （CONTENTOPS_HYPERFRAMES_CLI / CONTENTOPS_GSAP_FILE / CONTENTOPS_FONT_FILE /
   CONTENTOPS_HYPERFRAMES_BROWSER；回执 contentops.engine-receipt/v1）
        │  ┌─ 等价回退 / 独立校验（同一 spec）：
        │  │  python scripts/engine_render.py --engine pillow-ffmpeg --spec <same> --out-dir <out> --output pure.mp4 --json
        │  └─ 专项（非默认，仅显式选择）：remotion-film / remotion clip / manim / motion-canvas /
        │     huashu-art-motion（白板单镜）/ huashu-motion / easel compose
        ▼  最终合成（FFmpeg 8.1.1：libx264 + AAC 160k 单声道 + BT.709 tv）
  python scripts/engine_render.py --compose --clips <out>/pure.mp4 \
      --audio <voice.wav> --out <final.mp4> --json
        │  合成回执（clips/audio SHA、compositor、output SHA）
        ▼  验收
  python scripts/video_eval.py <final.mp4> --account <slug> --json   （硬项 + 建议项）
  python scripts/qc_video.py projects/<slug>                          （技术 QC）
  360px 抽帧/带声人审 → 具名 human review（receipt）；生产标志保持
  production_ready=false / publish_authorized=false，发布走独立门禁
```

- 编排入口 `scripts/m5_production.py` 走同一链（sources → media_use → assets → claims → script → narration → subtitles → storyboard → compose → QC → review），引擎必须显式登记/选择（`scripts/production_gates.py`、`contentops.workflow.motion_backend`），没有默认引擎硬绑。
- 默认链路上不存在任何退役项：没有 Easel v0.2.1、没有旧 `motion.allowed` 白名单、没有逐句卡片拼接脚本、没有默认整屏替换或固定尾白模板。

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

## 5. 宿主注意事项（不影响仓库代码，但会影响带 `.runtime` 的机器）

1. **Easel v0.3.0 工作台生成 profile 需重生成**：`visual.motion.allowed` 删除后，`scripts/easel_profile.py` 产出的 `style.md` 不再含「动效白名单」行，且 `runtime/easel-workbench-overlay.json` 的 `generated_profiles.digests` 已更新为新投影。已安装的 `.runtime/easel-v030/profiles/<account>/style.md` 仍是旧 DNA 产物，因此本机 `resolve_easel()` 在线校验会报 `profile_freshness MISMATCH`（离线 `--offline` 仍 OK），`tests/test_easel_pins.py::test_resolution_reports_the_engine_it_used` 因此失败 1 项。按项目规则本轮**未修改** `.runtime/easel-v030/`。刷新方式（二选一，官方生成器）：
   - `python scripts/easel_profile.py --account x-superplay-1024 --write --workbench .runtime/easel-v030`
   - `python scripts/easel_profile.py --account x-superplay-future-intelligence --write --workbench .runtime/easel-v030`
   - 或在需要时按 `scripts/rebuild_easel_workbench.py` 重建工作台实例。主仓 `D:\Projects\X-SuperPlay-ContentOps\.runtime\easel-v030` 同样需要刷新。
2. CI（干净检出、无 `.runtime`）中 `test_easel_pins` 的在线解析测试按既有设计 SKIP，不会失败。

## 6. 仍待用户拍板

1. **旧 Huashu 自动规划卡片模板本体**：本轮删除了旧 `motion.allowed` 白名单、旧默认绑定与死键；`motion_planner.build_auto_plan` 的六类自动规划模板（`architecture_flow`、`state_transition`、`code_focus`、`evidence_zoom`、`metric_transition`、`comparison_reveal`）仍作为**暂停待补测引擎 Huashu Art Motion 的适配器代码**保留（只在显式选择 `huashu-art-motion` 时可达，不在默认链路；Codex 最终审阅也写「退役旧自动卡片默认用法不等同删除所有模板」）。若要把这六类模板连适配器一起删除，会改动 `motion_planner.py`、`m5_motion_stage.py` 与 112 项 M5 测试，需要单独拍板。
2. **Motion Canvas 3.17.2**：Round 3 曾判「建议退役」，Codex 最终审阅改为「保留编辑器图解专项；暂停无人值守主链」。本轮按最新结论保留专项；若要按 Round 3 退役，需再删适配器/扩展/锁文件。
3. **ADR-023 与主链地位**：现行文档已把 HyperFrames 0.10.75 + FFmpeg 合成写成主链、Pillow+FFmpeg 为独立校验/离线回退；ADR-023 仍是 Draft 且写着「Easel 为唯一成片合成器」（历史决策记录未改）。是否正式接受/改写 ADR-023 以确认主链与 Easel v0.3.0 的合成对照定位，待用户决定。
4. **HyperFrames 导入锁 0.8.222 vs 实渲 0.10.75**：顶层 `runtime/` 中 media-use 基线仍含 0.8.222（Codex：「0.8.222 保留兼容基线」）；是否把生产导入锁对齐到 0.10.75 仍待决定。
5. **Codex 最终审阅 §5 的生产项**：下一轮双账号安全区成片、1024 授权真实录屏重做、响度到 −14±1 LUFS、360px 带声盲评与具名真人签署——均非清理范围，仍待办。
6. **历史文档**：`docs/adr/**` 与历史审计/基线/Proposed PRD 里的 v0.2.1 措辞按「历史不改」保留；如需统一措辞，另行一个文档 PR。

Refs #550
