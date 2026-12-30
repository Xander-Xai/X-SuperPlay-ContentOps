---
status: experiment
canonical: false
issue: "#550"
date: 2026-12-30
---

# 多引擎配合调研：现状、不稳定根因与收敛方案

> 触发：用户反馈「M5 端到端成片画面不如 Codex 的 v4.x」「链路不稳定，是不是有多个版本」。
> 事实来源：本机运行库探测（2026-12-30）、`animation_backend.py`、`m5_motion_stage.py`、`production_gates.py`、`runtime/*.lock.json`、`projects/e2e-p2-fi-video/receipts/*`、版本对照文档 `2026-12-30-video-pipeline-version-map.md`。

## 0. 结论

1. 仓库里**不是"多个引擎协同作战"，而是 1 个合成器 + 5 个互不相同的"动效片段后端"**。这 5 个后端里，本机**真正能跑的只有 2 个（`huashu-art-motion` 和 `remotion`，而 remotion 只在主 checkout 有依赖）**，其余 3 个缺运行时。
2. 画面变差的直接原因：M5 的默认/首选后端 `huashu-art-motion` 走 `y3_whiteboard` 手绘白板自动动效——就是这个画风；Codex 的好画面来自**隔离的 Remotion 手写脚本**（不在 M5 链上）。
3. 不稳定的根因是三层叠加：**① 选择面分散 5 处且不一致；② 运行时按 worktree 分开装（Easel 760MB 每棵树一份，多数树是空的）；③ 3 个后端本机根本没有运行时，选了必败**。
4. 建议收敛：**Easel 唯一合成 + Remotion 唯一动效片段后端**；`manim`、`motion-canvas`、`huashu-art-motion`、`huashu-motion` 从"可生产选项"里下架（代码保留为 legacy / diagnostic）。

## 1. 引擎清单（角色、入口、本机状态）

| 引擎 | 角色 | 代码入口 | 本机运行时 | 现状判定 |
| --- | --- | --- | --- | --- |
| **Easel v0.3.0**（commit `bb3c8ff`） | **唯一整片合成器**（拼接 shot → 1080×1920 MP4 + 字幕烧录） | `scripts/assemble_easel.py` → `resolve_easel` → `.runtime/easel-v030` | 仅在本 worktree 有（我 2026-12-30 从 `D:\Work\hf-eval-easel-worktree\.runtime\easel-v030` 拷入 760MB）；`osprey`/`wobbegong` 的 `.runtime` 是空目录 | 必需，但**每 worktree 都要一份**（`.runtime` 被 gitignore） |
| Easel v0.2.1 | rollback / 旧样例 | `.runtime/easel` | 不存在 | 历史；旧 `compose.json` 里的 `easel@v0.2.1:skills/...` 是它，容易被误读成"现在用 v0.2.1" |
| **Huashu Art Motion 1.2.0** | 动效片段后端（`huashu-art-motion`） | `scripts/huashu_motion_adapter.py`；`motion_planner.build_auto_plan`（`y3_whiteboard` 等语法） | 有：`~/.agents/skills/huashu-art-motion`（用户级，全局可用） | **能跑，但画质最差（白板风）**——正是 M5 端到端片"难看"的来源 |
| Huashu Motion（`huashu-motion`） | 另一个 huashu 后端（HTML film，`author_auto_film`） | `scripts/huashu_motion_backend.py` | **无**：`runtime/huashu-motion.lock.json` 写 `install_path: .runtime/huashu-motion`，本机没有 | 声明存在，运行时缺失 |
| **Remotion 4.0.551** | 动效片段后端（React 代码渲染） | `scripts/animation_render.py --backend remotion`（`extensions/animation-remotion`） | **只在本机主 checkout** `D:\Projects\X-SuperPlay-ContentOps\extensions\animation-remotion\node_modules`（165 个包）；本 worktree 没有 node_modules | 唯一做出过好画面的引擎（Codex v4.x 的隔离 Remotion） |
| Manim 0.22.1 | 数学/公式片段 | `scripts/manim_render.py` | **无**：`runtime/manim.lock.json` 的 venv `D:/AI-Outputs/.../2026-11-17/_tmp/manim-venv` 不存在 | 声明存在，运行时已消失 |
| Motion Canvas 3.17.2 | 手导短片（编辑器手动） | `extensions/motion-canvas` | **无**：node_modules 不存在（主 checkout 也是 0） | 声明存在，运行时缺失 |

旁注：`MotionClone`（`D:\Projects\MotionClone`）和参考复刻（`reference_ingest`/`replication`）**不是渲染引擎**，只做参考拆解；不要算进"引擎配合"。

## 2. 多引擎导致不稳定的具体机制

1. **选择面有 5 处、口径不一致**：
   - `project.yaml` 的 `motion.backend` / `motion.shot_plan`
   - `config/accounts/*.json` 的 `visual.motion.motion_profile.backend`
   - `src/contentops/media/animation_backend.py` 的 `KNOWN_BACKENDS`（`huashu-art-motion, huashu-motion, remotion, motion-canvas, manim`）
   - `scripts/production_gates.py::MOTION_CHOICES`（本轮之前还没有 remotion/manim/motion-canvas）
   - `src/contentops/workflow/m5_motion_stage.py::select_motion_backend` 的每镜覆盖
   结果：同一台机器上「文档可选」和「装了的」「跑得通的」三张表并不一致。
2. **运行时按 worktree 分离**：`.runtime/easel-v030` 是 gitignored 的 760MB 目录。`osprey`、`wobbegong` 等 worktree 下是空目录；谁在本 worktree 第一次跑 M5，就先卡在 `EASEL_RUNTIME_BLOCKED`（本轮就是）。要能跑，每个 worktree 都得单独拷/装一遍。
3. **3 个后端没有运行时**：`manim`（venv 不存在）、`motion-canvas`（node_modules 不存在）、`huashu-motion`（`.runtime/huashu-motion` 不存在）。选了它们只会在渲染时失败。
4. **默认/被使用的后端恰是最差的那个**：`motion_planner.build_auto_plan` 生成的 `huashu-art-motion` 自动白板动效；`e2e-p2-fi-video` 14 镜全是它 → 画面就是"深灰底 + 手绘蓝勾/叉 + 小字"。
5. **好画面来自链外**：Codex v4.x 是手写 Remotion 脚本（未走 M5）。主链里没有任何地方调用这套 Remotion 模板——所以"最好的成片"和"M5 端到端成片"天然是两套画风。
6. **双 Easel 版本痕迹**：旧回执里仍是 `easel@v0.2.1`，新回执是 v0.3.0；容易把旧产物误认为当前链路产物。

## 3. 解决方案（三选一）

| 方案 | 做法 | 优点 | 缺点 |
| --- | --- | --- | --- |
| **A（推荐）** | **Easel 唯一合成 + Remotion 唯一动效**。`manim`/`motion-canvas`/`huashu-art-motion`/`huashu-motion` 从 `MOTION_CHOICES` 与 DNA 默认里下架（代码与测试保留为 legacy/诊断）；为 worktree 统一装 `extensions/animation-remotion` 依赖 | 画面与 Codex v4.x 同一路线（可把 v4.1/v4.2 的模板搬进 Remotion）；引擎只有两个，职责清楚 | 要一次性安装 Remotion 依赖、把 Codex 的模板落成 M5 的 Remotion shot 模板 |
| B | 保留 `huashu-art-motion` + Easel | 零改动 | 画面就是白板风（用户已否定）；3 个后端仍无运行时，仍会选错 |
| C | 只保留 Easel + 作者手工提供的片段 | 极简 | 没人提供片段就没片；等于放弃自动动效 |

## 4. 如果执行方案 A：具体动作

1. `scripts/production_gates.py::MOTION_CHOICES` → 只留 `("remotion", "none")`（`huashu-motion` 可作 legacy 备选，视决定）；`make_content answer --motion` 的选项随之收敛。
2. 账号 DNA `config/accounts/*.json` 的 `visual.motion.motion_profile.backend` 指向 `remotion`（现为 huashu）；`huashu-art-motion` 只作为 diagnostic 文档保留。
3. `animation_backend.KNOWN_BACKENDS` 保持不变（代码兼容），新增 `PRODUCTION_BACKENDS = ("remotion",)` 与明确报错：非生产后端 → `BACKEND_LEGACY_NON_PRODUCTION`。
4. 运行时：`cd extensions/animation-remotion && npm ci`（每个需要出片的 worktree 一次，或文档改成主 checkout 共享路径）；Easel `.runtime/easel-v030` 给出"拷一份/共享"的说明。
5. 文档：`GETTING-STARTED`、`VIDEO-WORKFLOW-ARCHITECTURE` 增加「引擎选型：2 个」一节；旧版对照见 `2026-12-30-video-pipeline-version-map.md`。
6. 测试：把上面 1/2/3 的断言更新（`tests/test_narration_policy_and_pauses.py`、`test_production_gates.py`、`test_account_dna.py` 的默认 backend 断言）。

## 5. NOT_RUN / 未核实

- 未实际执行 `npm ci` 安装 Remotion（本 worktree 目前没有 `node_modules`）；`animation_render.py --backend remotion` 在本 worktree 未跑过。
- 未核实 `huashu-motion` 后端在本机是否有未记录的运行时。
- 未估算把 Codex v4.x 的 Remotion 模板迁进 M5 的工作量（需要改写脚本 → M5 的 motion/shot spec 契约）。
