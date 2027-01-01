# ADR-030: 只保留 HyperFrames 与 Remotion 引擎（Easel 仅作工作台参考）

- 状态：Accepted
- 日期：2027-01-01
- 关联：Issue #579（Owner 直接指令）· Refs #550 #251 #574 PR #572 PR #578
- 细化/部分取代：ADR-026 D3/D4 中「保留 Manim/Motion Canvas/Huashu 旧 M5 clip 路径、待正式验收后再移除」的过渡安排；本 ADR 保留 ADR-026 的 HyperFrames 唯一主链定位与 ADR-028 的 Easel 工作台定位。

## Context

在 #550 多引擎对拍与 v2 主链收口之后，Manim、Motion Canvas、Huashu Art Motion、Huashu Motion 的运行时、适配器与旧自动化仍散落在仓库和本机上，并存在多个 Orca 定时自动化在宽限期集中补触发、试图重装 Manim / 运行 Huashu 的情况；部分共享技能还写着「公式走 Manim、禁用 Remotion」，与已定主链冲突。Owner 于 2027-01-01 明确指令：

> 立即实现到仓库中，而且只保留 hyperframes 和 remotion，请把任何其他引擎从我电脑卸载删除。Easel 作为工作台成熟参考项目不卸载，其他都卸载已经对我产生困扰了。

## Decision

1. **保留的引擎只有两类**
   - **HyperFrames 0.10.84**：唯一整集主时间线与渲染器（ADR-026 / ADR-029，`config/media/video-master-chain.json` 契约销钉，`render_video_v2.py` / `compose_project_v2` 入口）。
   - **Remotion 4.0.551**：主链的模板/组件来源（`hf_scene_templates` Native 翻译），以及 legacy M5 中唯一保留的显式 clip 后端（`CLIP_BACKENDS = ("remotion",)`，仅按显式 `motion.shot_plan` 渲染，主链不调用 `remotion render` 作整集合成）。
2. **Easel 仅作工作台与成熟参考项目保留**：本机 Easel 运行时与 `Easel-Workbench` 项目不卸载；`scripts/easel_workbench.py` 原生回环工作台保留。legacy M5 既有 `assemble_easel.py` 仅保留给未迁移的历史 M5 项目路径（ADR-026 D4 历史兼容），不再是主链合成器，不升级上游销钉。
3. **卸载并移除四个非保留引擎**：
   - 本机卸载：`D:/Toolchains/manim`、`D:/Projects/X-SuperPlay-ContentOps/.venv-manim`、`D:/Temp/AI-Agents/claude/550-round6/manim-venv-0.22.1`、`D:/Toolchains/huashu-motion`、`~/.agents/skills/huashu-art-motion`（连同 `.claude`/`.codex` 链接）、各 worktree 的 `motion-canvas/node_modules`；同时清理已被取代的旧 `HyperFrames 0.10.75` 独立工具链（保留 0.10.84）。
   - 仓库移除：`scripts/manim_render.py`、`manim_scenes.py`、`motion_canvas_adapter.py`、`huashu_motion_adapter.py`、`huashu_motion_backend.py`、`huashu_render.py`、`src/contentops/media/huashu_runtime.py`、三个对应 lock 文件、`extensions/motion-canvas/`、`skills/x-superplay-huashu-motion/` 及 4 个专用运行时测试套件；`runtime/skill-registry.json` 移除 Huashu skill 条目（注册技能变为 3 个）。
   - 账户 DNA `visual.motion.motion_profile.backend` 改为 `remotion`；`production_gates.MOTION_CHOICES` 改为 `("remotion", "none")`；`motion_backend.resolve_motion_backend` 与 `_select_motion_backend` 只放行 `CLIP_BACKENDS`（`remotion`），其余显式或隐式名字一律 `unsupported motion backend` / `UNSUPPORTED_BACKEND` 失败关闭。
4. **M5 preflight 与 visual gate 去 Huashu 化**：`m5_preflight` 只检查 `scripts/qc_visual.py`、有效 motion 后端解析结果与可选的调用方 `resolve_easel` 回调，不再探测 Huashu `film_gate.py`；`stage_visual_qc` 改用 `visual_gate.evaluate_visual_report` 解释仓内 `qc_visual.py` 的抽帧、黑帧与 shot-contact 指标（纯函数、无外部 film gate 子进程），回执 schema 仍为 `contentops.visual-gate/v1`，恒 `production_ready=false` 且保留人工审片。
5. **基础媒体工具不算竞争引擎**：FFmpeg/ffprobe 与 Python Pillow 是 HyperFrames 渲染/验证、响度归一（loudnorm + ebur128）、接触表与字宽量测自身的依赖，予以保留；不因此把 Pillow+FFmpeg 当作主链画面渲染器。`pyJianYingDraft` 剪映草稿 handoff 库（纯本地 JSON 草稿生成）与 MotionClone（基于 HyperFrames+Remotion 的外部参考项目）保留。
6. **防止自动重装**：禁用本机 18 条已过期的 `Issue 550` Orca 定时自动化（保留定义与运行历史，可恢复）；清理共享技能 `x-superplay-broll-production` 与 `x-superplay-design-direction` 中指向未合并实验分支 `EngineRouter` / `manim_render.py` 并禁用 Remotion 的路由段落，改为 HyperFrames 主链 + Native `formula_reveal`/`derivation` + Remotion 模板源。历史 `projects/` 收据与评测报告归档不篡改（它们是历史证据，不是可执行引擎安装）。
7. **守卫不变**：主链 `assert_master_chain_backend` 仍只对 `hyperframes` 放行，其余报 `OFF_MAIN_CHAIN_ENGINE`；Remotion clip 选择对退役引擎报 `UNSUPPORTED_BACKEND` 且 `substituted=false`；`math`/`attention` 不静默映射到 Remotion（无显式引擎时 `BLOCKED`，公式讲解在主链由 `formula_reveal`/`derivation` 承担）。所有交付仍须人审，`production_ready` / `publish_authorized` 不因本收敛自动置真。

## Consequences

- 本机与 `main` 仓库不再存在可运行的 Manim、Motion Canvas、Huashu Art Motion、Huashu Motion 入口；未来 agent 无法误选、误装这些引擎（除非人显式恢复已卸载运行时）。
- 任何显式要求 `huashu-*`、`manim`、`motion-canvas` 的旧脚本/project.yaml 会在 preflight/selection 阶段立即失败关闭，而不是静默降级到别的引擎。
- CI 套件总数从 207 调整为 204（移除 4 个退役引擎专用套件，合并 `main` 新增的套件并按磁盘实际 `tests/test_*.py` 同步）。
- `tests/test_storage_delivery.py` 原先硬编码 `2026-12-31` 的跨午夜日期断言改为显式传 `today="2026-12-31"`（`deliver` / `verify_delivery` 新增可选 `today` 透传），断言本身未削弱。

## Non-goals

- 不删除历史 `projects/` 与 `research/` 中的既有评测产物路径或报告（历史记录只读）。
- 不关闭或删除 `Video-550-round-2` worktree 与远端分支（保留分支历史与未合并 PR 记录，仅禁用其 Orca 定时自动化）。
- 不修改 Easel 上游源码或销钉（`runtime/easel-pins.json` 保持 v0.3.0 `bb3c8ff`）。
