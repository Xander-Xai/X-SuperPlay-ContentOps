---
status: experiment
canonical: false
issue: "#550"
date: 2026-12-31
round: "Round 7 收尾补测（不需要新授权的剩余项） · Claude Code · claude-opus-5 · effort max"
---

# #550 Round 7（收尾补测）：Manim 余下模板、Remotion clip 契约、HyperFrames 0.8.222 实渲、Motion Canvas 编辑器路径、Easel v0.3.0 的 1024 评估与 H5 复核（2026-12-31）

> 口径：沿用 [解耦实验设计](2026-12-31-decoupling-experiment-plan.md) 的规则与评分标准；前序记录为 [Round 1](2026-12-31-round1-decoupling-engine-report.md)、[Round 2](2026-12-31-round2-decoupling-report.md)、[Round 3](2026-12-31-round3-final.md)、[Round 4](2026-12-31-round4-retest-report.md)、[Round 5](2026-12-31-round5-retest-report.md)、[Round 6](2026-12-31-round6-retest-report.md)。本轮所有实测均为 2026-12-31 在本 worktree `feat/550-round2-material` 完成；未做的写 `NOT_RUN`，不推测、不伪造。所有成片/样片仍是**内部实验样本**：`production_ready: false`、`publish_authorized: false`、`human_review: NOT_RUN`。交付目录：`D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-31/550-round7/`；过程文件：`<WORKTREE>/.scratch/spikes/round7/`（gitignored）。
>
> 本轮是「收尾补测」：只做 Round 1–6 尚未测完、且**不需要新授权 / 新安装许可**的项。未调用 Codex；未合并 main；未自动批准 human review；未发布；未调用付费 provider；未改 `.runtime/easel/` 与 `Easel/`；未改 `runtime/easel-pins.json`、`runtime/media-use-runtime-baseline.json`、`runtime/remotion.lock.json` 与仓库依赖锁；HyperFrames 0.8.222 只装在**隔离临时目录**（`D:/Temp/AI-Agents/claude/550-round7/hyperframes-0.8.222`），未进仓库、未进 `D:/Toolchains`。唯一新建的运行时目录是这次隔离 npm 安装（任务第 3 项明确要求）。

## 0. 本轮总览（逐项）

| # | 项目 | 方法一句话 | 结论 |
|---|---|---|---|
| A | Manim 0.22.1 余下 6 个非 MathTex 模板 | 同一 FI 题材 / 同一注册定义源（`math-attention.json` SHA `bb4361fc…`，与 Round 6 的 FIFO 定义 `d141b667…` 并列）；6 个 6.0 s spec 各实渲一次；probe / 5fps MAD / `video_eval`（无账号）/ 360px | **5 PASS（限单镜静音片段）+ attention_matrix_flow PARTIAL（高亮把文字糊成色块）**；其中 formula_focus、cycle_graph、math_graph 另有 360px/节拍缺陷（逐模板见 §2） |
| B | Remotion clip 契约（`remotion`，`animation_render.py --backend remotion`）复核 | registry 仍登记；`--preflight` / `--render` / `probe` / `engine_render --engine remotion` 实测；查 `extensions/animation-remotion` 与 `D:/Toolchains/remotion/4.0.551` 依赖 | **NOT_RUN（缺依赖：`extensions/animation-remotion/node_modules` 未安装，属新安装，需授权）**；契约层复核见 §3 |
| C | HyperFrames 0.8.222（生产锁版本）实渲对比 | 隔离 npm 安装 `hyperframes@0.8.222`（SRI 与基线一致）→ 用 Round 3 同一 FI shot spec 经 `engine_render.py --engine hyperframes` 实渲 → 与 0.10.75 纯画面对拍 | **PASS（与 0.10.75 视觉等价）** |
| D | Motion Canvas 3.17.2 编辑器路径再试 | vite dev server 绑 `127.0.0.1`（解决 Round 6 的 loopback 卡点）→ Playwright 无头 Chrome 打开编辑器 → 点 Video(FFmpeg) 的 Render → `--import-editor-export` 走完官方适配器 | **PASS（编辑器路径可被无头浏览器自动化驱动；无官方 headless CLI，结论从「建议退役」改为「可用但仅编辑器路径」）** |
| E1 | Easel v0.3.0 + 1024 单镜 + 作者 SRT | `1024-pillow.mp4` 纯画面 + `1024/voice.wav` + `1024/zh.srt`，`assemble_easel._run_impl` 实跑 | **PASS（与 FFmpeg 对照：1.8–2.2 帧差来自字幕样式；双声道 / −5.0 dBTP）** |
| E2 | Easel v0.3.0 + 1024 四镜 storyboard + 逐镜 caption | 纯画面切 4 段（11.236 / 11.946 / 11.925 / 10.96 s）逐镜 caption → SRT→ASS→烧录；FFmpeg 对照 | **PASS（少 1 帧：1381 vs 控制 1382；FFmpeg 对照多 1 帧：1383；版式估计对第 4 条提示拆两行 REVIEW_SINGLE_LINE）** |
| F | H5 复核（干净 worktree / 缺依赖明确报错） | 新建 detached worktree（无 `.runtime/`、无 `node_modules`、清空 `CONTENTOPS_*`）跑正常入口与 probe | **PASS（H5 成立；无任何静默换路）** |
| G | NOT_RUN / 待授权清单 + 全引擎产物索引 | 见 §8、§9 与交付 `550-round7-engine-index.json` | 已交付 |

---

## 1. 调研先行（本轮测试前读取的官方事实）

| 引擎 | 本轮读到的官方事实 | 与本轮结论的关系 |
|---|---|---|
| Manim | `scripts/manim_scenes.py` 7 个模板全部只用 Pango `Text` + 矢量图元，无 MathTex/Tex；`TokenizedScene.play_timed/wait_timed` 把节拍钳在 `duration_s` 内；`_anchor_action` 对目标做 `set_stroke(...)`（对 VGroup 内的 `Text` 也会生效）`[读]` | 解释 §2 的高亮糊字与时长溢出（Manim 每个 animate 段多出收尾帧） |
| Motion Canvas | `@motion-canvas/ffmpeg@3.17.2` 的 `lib/server/index.js` 是 Vite 插件（`configureServer` → `FFmpegBridge`），`FFmpegExporterServer` 用 `fluent-ffmpeg` 写 `config.output/<name>.mp4`；渲染由编辑器客户端（`FFmpegExporterClient`）通过 websocket 送帧；编辑器 UI 的导出口在 Video Settings → Rendering → exporter=`Video (FFmpeg)` → `Render` `[读]` | Round 6 卡在「vite 默认绑 `[::1]` 不可达」；本轮改为 `--host 127.0.0.1` 后用无头 Chrome 点 Render 即完成导出 |
| HyperFrames | npm registry：`hyperframes@0.8.222` `engines.node >=22`、`dist.integrity = sha512-kTPOStlNXvbuZIsT9eHr8FlA9PK26cT/fXXZkdAZKiUIe3RElIolum+/FS/25YHBilobyPGGb78rRy+pDT73Iw==`（与 `runtime/media-use-runtime-baseline.json` 顶层 `version/integrity` 一致）；0.10.75 `node >=22.19.0`；0.8.222 随包 `dist/vendor/npm/gsap@3.15.0`，0.10.75 随包 `gsap@3.14.2`；`render --help` 支持 `--fps/--output/--workers/--frames-cache-dir off`（与适配器调用一致）`[测]` | §4 可在隔离目录真实安装并复用同一 CLI 调用 |
| Remotion | `runtime/remotion.lock.json`：`version 4.0.551`、`project extensions/animation-remotion`、`install: npm install --ignore-scripts --no-audit --no-fund --prefix extensions/animation-remotion`；`extensions/animation-remotion/package.json` 依赖 `@remotion/cli|remotion 4.0.551`、`react|react-dom 18.3.1`、`three ^0.180.0`、`@react-three/fiber ^8.18.0`、`@remotion/three 4.0.551`；`scripts/animation_render.py` 把 `REMOTION_ROOT` 硬编码为 `<repo>/extensions/animation-remotion`（不读 `CONTENTOPS_REMOTION_ROOT`）`[读]` | §3：clip 路径缺本 worktree 的 `node_modules`，且工具链目录不能直接顶替 |
| Easel | 同 Round 6：`.runtime/easel-v030`（`easel_engine.py verify v0.3.0` = VERIFIED）；`assemble_easel._run_impl` 用上游 `assemble.py` + 本地 ASS 转换烧录；`_caption_srt` 把每条 shot 的 `caption` 作为一条覆盖整段时长的 SRT cue `[读]` | §6 的 1024 用例直接复用 Round 6 方法 |

本轮未联网查通用资料（Round 4 同日已查）；只做了 npm registry 的版本/SRI 核对（§4）。

---

## 2. A：Manim 0.22.1 余下 6 个模板（非 MathTex）

### A1 公共方法

- 环境：Round 6 的隔离 venv `D:/Temp/AI-Agents/claude/550-round6/manim-venv-0.22.1`（Python 3.13.15，`manim 0.22.1`）；`CONTENTOPS_MANIM_PYTHON` 指向它；`python scripts/manim_render.py projects/e2e-p3-manim --preflight --json` → `READY`（`version 0.22.1`）。
- 6 个新 spec（全部 `duration_s: 6.0`、`shot_type: math`（attention 用 `attention`）、`definition_source` 绑定已注册的 `specs/definitions/math-attention.json`，SHA `bb4361fc066e9a7accdff0c727c0d8c5556f956d8eda8d3961b659f6ce6d24ad`；`sub_beats` 4 个锚点 0/1500/3000/4500 ms，间隔 ≤ 4.0 s）：
  - `specs/r7-math01.json`（`math_formula_reveal`）：terms/variables 取自定义文件的 `math_formula_reveal` 段。
  - `specs/r7-attn01.json`（`attention_matrix_flow`）：tokens/matrix/labels 取自定义文件 `attention_matrix_flow` 段。
  - `specs/r7-deriv01.json`（`formula_derivation`）：4 步卡片由定义文件的 terms 与 variables 释义组成（`Attention(Q, K, V)` → `QKᵀ/√dₖ` → `softmax(QKᵀ/√dₖ)` → `softmax(QKᵀ/√dₖ) V`）。
  - `specs/r7-focus01.json`（`formula_focus`）：3 步 + 4 个 variables（Q/K/V/dₖ）。
  - `specs/r7-cycle01.json`（`cycle_graph`）：5 个节点标签（`Q 查询`、`K 键`、`QKᵀ 打分`、`softmax 归一`、`V 加权求和`），由定义文件 terms/variables 拼出。
  - `specs/r7-graph01.json`（`math_graph`）：第 1 行注意力权重 `[(0,0.10),(1,0.60),(2,0.20),(3,0.10)]`（逐值取自定义文件 `matrix[0]`）。
- 命令（每个）：`python scripts/manim_render.py projects/e2e-p3-manim --render --spec specs/<id>.json --placement-id <id> --asset-id <id> --account x-superplay-future-intelligence --purpose test --json`（用 `process_utils.hidden_run` 驱动，日志 `.scratch/spikes/round7/manim/`）。
- 评测：`probe`（ffprobe）+ 5 fps / 90×160 灰度 MAD（活跃阈 0.35，大跳切阈 10）+ 无账号 `video_eval`（同一 rubric 1.0.0）+ 360px 联系表与抽帧（0.2/1.5/3.0/4.5/5.8 s）。

### A2 逐模板结论

| 模板（asset） | 帧 / 时长（声明 6.0 s） | 规格 / 色彩 | 活跃帧 | 最长近静止（起点） | 平均 MAD | 大跳切 | `video_eval`（无账号） | 360px 目检 | 结论 |
|---|---|---|---:|---:|---:|---:|---|---|---|
| `math_formula_reveal`（`r7-math01`） | 197 / **6.566 s** | 1080×1920 / 30 fps / h264 yuv420p / **bt709×3+tv** / 无音轨 | 8/32 = 0.250 | 1.8 s（0.6） | 0.347 | 0 | `full_decode`/`static_hold_limit`/`color_metadata` PASS；`active_frame_ratio` PARTIAL；`audio_present` FAIL（静音片段，非缺陷）；其余 NOT_RUN | 标题、公式（逐词换行显示）、变量图例（Q/K/V/dₖ）可读；下半屏约 35% 空白；**测试横幅未出现**（`_banner` 的 FadeIn 在剩余预算为 0 时被跳过） | **PASS（限单镜静音片段）** |
| `attention_matrix_flow`（`r7-attn01`） | 189 / 6.300 s | 同上 | 16/31 = 0.516 | 2.0 s（3.8） | 1.622 | **1** | `full_decode`/`static_hold_limit`/`active_frame_ratio`/`color_metadata` PASS；`audio_present` FAIL（静音） | token 行 + 4×4 权重矩阵（0.10–0.70）可读；**被高亮的 token（我/到/答案）文字被 `set_stroke` 糊成青色色块，360px 不可读**（第 4–6 帧）；底部标签小字可读 | **PARTIAL**（高亮把文字糊掉；1 次大跳切） |
| `formula_derivation`（`r7-deriv`） | 189 / 6.300 s | 同上 | 12/31 = 0.387 | 0.8 s（0.6） | 0.517 | 0 | `full_decode`/`static_hold_limit`/`active_frame_ratio`/`color_metadata` PASS；`audio_present` FAIL（静音） | 4 张步骤卡自上而下 + 箭头；末卡为强调色描边；底部「测试用途 · 技术样片」横幅可见；可读、无重叠 | **PASS（限单镜静音片段）** |
| `formula_focus`（`r7-focus01`） | 181 / **6.033 s** | 同上 | 21/29 = 0.724 | 0.4 s（4.0） | 6.010 | **10**（相机缩放移动） | 同上（PASS） | **标题在 0.78 倍相机缩放下被左右裁切**（「缩放点积注意力 · 读符号」两端出画）；**底部聚焦标签（`Q: 查询矩阵`）与测试横幅重叠**；可读性受损 | **PARTIAL**（标题裁切 + 底部文字重叠） |
| `cycle_graph`（`r7-cycle01`） | 187 / 6.233 s | 同上 | 5/30 = 0.167 | **4.8 s**（0.4） | 0.306 | 0 | `full_decode`/`color_metadata` PASS；**`static_hold_limit` PARTIAL（4.8 s）**；`active_frame_ratio` PARTIAL；`audio_present` FAIL（静音） | 5 节点环形 + 箭头；**被高亮节点文字被 `set_stroke`/箭头压成色块**（第 5–6 帧「softmax 归一」不可读）；标题与圆之间约 1/3 空白 | **PARTIAL**（4.8 s 近静止；高亮糊字） |
| `math_graph`（`r7-graph01`） | 191 / 6.366 s | 同上 | 8/31 = 0.258 | **2.8 s**（3.2） | 0.224 | 0 | `full_decode`/`color_metadata` PASS；**`static_hold_limit` PARTIAL（2.8 s）**；`active_frame_ratio` PARTIAL；`audio_present` FAIL（静音） | 坐标轴 + 4 个点 + 连线（大箭头）；**无坐标刻度、无数值标签**，只有点；画面其余大量空白 | **PARTIAL**（2.8 s 近静止；无可读数标注） |

### A3 本轮新发现（Manim 适配器/场景层）

1. **Windows 路径长度余量只剩 0–2 字符**：`FormulaDerivationScene` 的 partial-movie 路径在 `w/r7-deriv01/media` 下为 **260 字符**（> 259），Manim 在 `combine_to_movie → modify_atime` 抛 `FileNotFoundError [WinError 3]`（第一次 `r7-deriv01` 渲染 `BLOCKED / RENDER_FAILED`，日志完整）。把 asset_id 缩短为 `r7-deriv`（258 字符）后成功。`AlgorithmDiagramScene` 在 `r7-algo01` 下正好 258；本 worktree 路径再深 2 个字符或 scene 类名再长一些都会复现。**这不是代码缺陷的新来源，而是 Round 6 修复（258/259）的边界记录**：建议后续把 `w/` 再缩短或在文档注明 asset_id ≤ 8 字符。
2. **实渲时长 ≠ 声明时长**：6 个 6.0 s spec 渲出 6.033–6.566 s（181–197 帧），与 Round 6 的 6.2 s 同类——Manim 在每次 `play` 末多写收尾帧；`manim_render` 的片段门 `check_motion_sample` 只要求 2–8 s，全部通过。
3. **`set_stroke` 作用到 `Text`**：`TokenizedScene._anchor_action` 对含 `Text` 的 VGroup 调 `set_stroke(accent, width≈2.4–3.0)`，在 `attention_matrix_flow`、`cycle_graph`（以及 Round 6 的 `algorithm_diagram` 末帧）把文字描成色块；360px 下不可读。
4. **`formula_focus` 的 `MovingCameraScene` 缩放把标题裁出画面**，且 `focus` 标签 `to_edge(DOWN, buff=0.55)` 与 `_banner`（`buff=0.35`）在底部重叠。
5. **测试横幅不稳定**：`_banner` 用 `play_timed`（剩余预算为 0 时不执行），`math_formula_reveal` 与 `attention_matrix_flow` 末帧没有横幅，`formula_derivation`/`formula_focus` 有。
6. 全部 6 个片段：1080×1920 / 30 fps / H.264 / yuv420p / **BT.709 bt709/bt709/bt709/tv** / 无音轨；`check_motion_sample` = `TECHNICALLY_CHECKED`；适配器回执与媒体报告齐全。CJK 字体仍在 venv 内缺失（Pango 回退 "Sans"），回执 warning 同 Round 6。

**A 结论**：7 个非 MathTex 模板（含 Round 6 的 `algorithm_diagram`）**全部完成实渲**：`math_formula_reveal`、`formula_derivation` 为 PASS（单镜静音）；`attention_matrix_flow`、`formula_focus`、`cycle_graph`、`math_graph` 为 PARTIAL（原因如上）；`algorithm_diagram` 维持 Round 6 的 PASS（限单镜静音）。MathTex/Tex 继续 `NOT_RUN`（Windows 提权下 LaTeX 首次 `\documentclass` 挂起，既有记录；本仓库 7 个模板本就全部只用 Pango `Text`）。

---

## 3. B：Remotion clip 契约（`remotion`，`scripts/animation_render.py --backend remotion`）复核

- **项目**：registry 是否仍登记、clip 契约是否可跑；若可跑做与 `remotion-film` 4.0.551 的对照，若不可记录原因。
- **方法 / 证据**（`.scratch/spikes/round7/remotion/remotion-probes.json`）：
  - registry：`engine_registry` 仍登记 `EngineSpec("remotion", "clip", "clip", "clip", "scripts/animation_render.py", "4.0.551", "remotion")`，并另有 `remotion-film`（shot-spec，`scripts/engine_render.py`）；`python scripts/engine_render.py --probe remotion` 无环境变量 → `available:false, version:null, note:"set CONTENTOPS_REMOTION_ROOT to an installed Remotion 4.0.551 tree"`；设 `CONTENTOPS_REMOTION_ROOT=D:/Toolchains/remotion/4.0.551` → `available:true, version:"^4.0.551"`、`node_modules:true, cli_present:true`。
  - 实际入口 `python scripts/animation_render.py projects/e2e-remotion-three --backend remotion --preflight --json`（无 env / 有 env 两种）→ 返回码 **1**，`{"execution":{"state":"BLOCKED","error":"missing node_modules"},"decision":{"state":"BLOCKED","code":"RUNTIME_MISSING","detail":"missing node_modules",...}}`。`--render … --asset-id r7clip01` → 返回码 1，`BLOCKED / RUNTIME_NOT_READY: remotion is not ready and no declared compatible fallback is ready`（**不换路**）。
  - 原因：clip 入口把 `REMOTION_ROOT` 硬编码为 `<WORKTREE>/extensions/animation-remotion`（不读 `CONTENTOPS_REMOTION_ROOT`），该目录的 `node_modules` 被 gitignore，本 worktree 未安装（`git check-ignore` 确认）。`extensions/animation-remotion/package.json` 声明 `@remotion/cli`+`remotion` 4.0.551、`react`/`react-dom` 18.3.1、`three` ^0.180.0、`@react-three/fiber` ^8.18.0、`@remotion/three` 4.0.551、`typescript`；而 `D:/Toolchains/remotion/4.0.551/node_modules` 只有 `@remotion/cli`/`remotion` 4.0.551 与 `react`/`react-dom` **19.3.1**，**没有** `three`、`@react-three/fiber`、`@remotion/three`、`typescript` → 不是可直接顶替的依赖树（且版本不同）。
  - 安装它需要执行 `runtime/remotion.lock.json` 里记录的 `npm install --ignore-scripts --no-audit --no-fund --prefix extensions/animation-remotion`（网络 + 新安装，本 worktree 没有已装副本；主 checkout 的副本是 4.0.543 旧锁，不能用）→ 属于**需要新安装许可**，本轮不做。
  - `python scripts/engine_render.py --engine remotion --spec <FI shot spec> --out-dir …` → 返回码 2，`ENGINE_NO_SHOT_RENDERER: remotion uses the 'clip' contract, not shot-spec`（clip 与 shot-spec film 是两条契约，设计上不互换）。
  - `remotion-film` 4.0.551 的同题材成片已有 Round 3 证据（同一 spec、同一旁白）：FI 1547 帧 / 51.567 s、活跃 50.6%、最长近静止 1.0 s、`video_eval` PARTIAL（仅 `loudness_advisory`）；1024 1382 帧 / 46.067 s、活跃 46.7%、最长 1.4 s、PARTIAL（文件在 `D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-31/x-superplay-{future-intelligence-fifo,1024-continuity}-film-r3-remotion-film-4.0.551-2026-12-31.mp4`，SHA 见 `550-round7-engine-index.json`）。
- **结论**：**NOT_RUN（缺依赖；需用户批准在 `extensions/animation-remotion` 安装 4.0.551 依赖）**。契约层复核：registry 登记仍在，但 clip 入口在本 worktree 不可跑；`--render` 明确 `BLOCKED / RUNTIME_NOT_READY`，无静默回退。未做任何安装，未改锁。

---

## 4. C：HyperFrames 0.8.222（生产锁版本）实渲对比

- **项目**：用仓库生产锁写的 0.8.222（`runtime/media-use-runtime-baseline.json` 顶层 `version 0.8.222` + 其 `integrity`）在隔离目录真实安装，并用与 0.10.75 相同的 shot spec 实渲对比。
- **方法 / 证据**：
  - 隔离安装：`npm install hyperframes@0.8.222 --ignore-scripts --no-audit --no-fund --prefix D:/Temp/AI-Agents/claude/550-round7/hyperframes-0.8.222` → **75 packages**；`node node_modules/hyperframes/bin/hyperframes.mjs --version` → `0.8.222`。`npm view hyperframes@0.8.222 dist.integrity` = `sha512-kTPOStlNXvbuZIsT9eHr8FlA9PK26cT/fXXZkdAZKiUIe3RElIolum+/FS/25YHBilobyPGGb78rRy+pDT73Iw==`，**与 baseline 顶层 `integrity` 逐字节一致**；`engines.node >=22`（本机 Node v26.15.0）。**未改仓库 pin/锁/baseline，未装进仓库或 `D:/Toolchains`。**
  - 0.8.222 随包 `dist/vendor/npm/gsap@3.15.0/dist/gsap.min.js`（0.10.75 是 `gsap@3.14.2`）；`render --help` 有 `--fps/--output/--workers/--frames-cache-dir`（适配器的 `--workers 2 --frames-cache-dir off` 可被接受）。
  - `engine_render.py --probe hyperframes`（`CONTENTOPS_HYPERFRAMES_CLI` 指向 0.8.222、`CONTENTOPS_GSAP_FILE` 指向 0.8.222 的 gsap、`CONTENTOPS_FONT_FILE=C:/Windows/Fonts/NotoSansSC-VF.ttf`、`CONTENTOPS_HYPERFRAMES_BROWSER=Chrome`）→ `available:true, version:"0.8.222"`。
  - 实渲：同一份 Round 3 FI shot spec `x-superplay-future-intelligence-fifo-film-r3-shot-spec-2026-12-31.json`，`python scripts/engine_render.py --engine hyperframes --spec <该 spec> --out-dir .scratch/spikes/round7/hf08222/out --output fi-hyperframes-0.8.222.mp4 --json` → **EXECUTED**，`returns 0`，`warnings: []`，耗时 125.7 s（回执 `timing.elapsed_s 120.572`；Round 3 的 0.10.75 是 171.5 s，只作单次记录）。
- **产物**：`projects/…` 无（独立 out-dir 的临时输出，已复制到交付 `hyperframes/fi-hyperframes-0.8.222.mp4`）：**1547 帧 / 51.566 s / 1080×1920 / 30 fps / h264 yuv420p / bt709/bt709/bt709/tv / 无音轨**；SHA-256 `01b28e73954a7fae6cd5b51919a734a743c25b9085c3f55239fb2a88b89b271e`；统一回执 `contentops.engine-receipt/v1`（engine `hyperframes`, engine_version `0.8.222`, contract `shot-spec`, `shot_id fi-fifo-film-r3`）。

| 对比项 | 0.10.75（Round 3 纯画面） | 0.8.222（本轮） |
|---|---|---|
| 纯画面 SHA-256 | `0a61ce7bd73875f13133bf91907a0c48f0f0aa4245fd659cd32a521834cf5900` | `01b28e73954a7fae6cd5b51919a734a743c25b9085c3f55239fb2a88b89b271e` |
| 帧 / 时长 / 分辨率 / 色彩 | 1547 / 51.567 s / 1080×1920 / bt709×3+tv | 1547 / 51.567 s / 1080×1920 / bt709×3+tv |
| 输入 composition `index.html` | SHA `3e73281b…` | **同一字节**（SHA `3e73281b…`） |
| 字体 `font.ttf` | SHA `763146584…` | **同一字节** |
| GSAP | `3.14.2`（SHA `c174bfce…`） | **`3.15.0`**（SHA `92bb9a96…`） |
| 5 fps 90×160 灰度 MAD | 活跃 129/257 = 0.502；最长 1.0 s（0.0）；平均 0.453；大跳切 0 | 活跃 129/257 = **0.502**；最长 **1.0 s**（0.0）；平均 **0.452**；大跳切 **0** |
| 两输出逐帧差（5 fps，90×160） | — | 257 对：均值 **0.124**，范围 0.0955–0.155，0 对完全相同（非零但极小的编码/抗锯齿差） |
| 270×480 帧差（t=2/10/20/30/45/51 s） | — | 0.126 / 0.133 / 0.151 / 0.158 / 0.146 / 0.158 |
| 360px 目检 | Round 3：可读、无重叠 | 同一版式与内容，可读、无重叠（`hyperframes/contact.jpg`、6 张 360px 帧） |

- **结论**：**PASS**。生产锁版本 0.8.222 能在隔离目录安装（SRI 与基线一致）、被 `engine_registry` 正确 probe 为 `0.8.222`，并用同一 shot spec 实渲成功；与 0.10.75 的输出**视觉等价**（活跃度/最长静止/大跳切完全一致，逐帧 MAD ≤ 0.158/255），差异只在随包 GSAP 版本与编码级微差。未改任何 pin/锁；0.8.222 未测 1024 题材，0.10.75 的离线 media-use 验收仍未做（见 §8）。

---

## 5. D：Motion Canvas 3.17.2 编辑器路径再试

### D1 卡点解除：vite 默认绑 `[::1]` → `--host 127.0.0.1`

- Round 6 的失败点是本会话无法访问 vite 默认的 IPv6 loopback（`[::1]:9123`）。本轮 `node extensions/motion-canvas/node_modules/vite/bin/vite.js --host 127.0.0.1 --port 9177 --strictPort`（`MOTION_CANVAS_SPEC_PATH` 注入 spec）→ `urllib` 访问 `http://127.0.0.1:9177/` 得 **200** 与编辑器 HTML（`motion-canvas/vite-probe.json`）。
- 用 Playwright 启动本机 Chrome（`channel="chrome"`, headless）打开 `http://127.0.0.1:9178/` → 标题 `contentops-motion-canvas | Motion Canvas`；`document.body.innerText` 显示 Video Settings（General/Preview/Rendering：exporter=`Video (FFmpeg)`、fast start、按钮 `RENDER / Render`、`OUTPUT DIRECTORY`），时间轴 `[253] 00:00:08:13`，画布 1080×1920、30 fps（`motion-canvas/editor-probe.json` + 截图）。

### D2 编辑器导出（第一次：Round 6 的 FI spec，发现 8 s 门）

- 用 Round 6 的 `spec.json`（`animated_system_graph`、FI「FIFO 到达与等待」、`duration_s 6.0`、4 steps）→ 无头 Chrome 点 `Render` → 编辑器经 `@motion-canvas/ffmpeg` websocket 桥让 vite 侧的 `FFmpegExporterServer` 落盘 `extensions/motion-canvas/output/contentops-motion-canvas.mp4` → **254 帧 / 8.467 s / 1080×1920 / 30 fps / h264 yuv420p / 无色彩 VUI / 无音轨**，SHA `576af4b3…`，耗时 15.4 s。
- **发现**：场景时间轴 = `(TWEEN+hold) + n·(TWEEN+0.24+hold)`，`hold = max(0.12, duration_s/n − TWEEN)`；`duration_s 6.0`、4 steps 实际得 **8.467 s > 8.0 s**。`check_motion_sample` 判 `BLOCKED: SAMPLE_DURATION: 8.467s is outside 2-8s` → 该 spec 的导出**过不了适配器的 2–8 s 片段门**。这条 `duration_s` 语义（声明的 6.0 s 不是成片时长）与 Manim 的溢出同类，需要写进使用约束。

### D3 走完官方适配器（第二次：项目内 5.0 s spec）

- `python scripts/motion_canvas_adapter.py projects/e2e-p3-motion-canvas --prepare --spec motion/specs/animated-system-graph.json --placement-id R7-MC-GRAPH --asset-id r7-mc-graph --purpose test --json` → 正确返回码 1、`BLOCKED / EDITOR_EXPORT_REQUIRED`，写 `work/motion-canvas/r7-mc-graph.spec.json`（扁平化 spec，`duration_s 5.0`、4 steps）与 `receipts/motion-canvas-r7-mc-graph-editor-export-required.json`。
- 用 `MOTION_CANVAS_SPEC_PATH=<该 prepared spec>` 起 vite（`127.0.0.1:9181`）→ 无头 Chrome 点 Render → 导出 `contentops-motion-canvas.mp4`，13.8 s，复制到项目内 `work/motion-canvas/exports/r7-mc-graph.mp4`（134,035 bytes，SHA `04ff69f3…`）。
- `python scripts/motion_canvas_adapter.py projects/e2e-p3-motion-canvas --import-editor-export --spec motion/specs/animated-system-graph.json --placement-id R7-MC-GRAPH --asset-id r7-mc-graph --exported-mp4 work/motion-canvas/exports/r7-mc-graph.mp4 --purpose test --json` → **EXECUTED**，`render_verified: true`，`TECHNICALLY_CHECKED`；归一化输出 `projects/e2e-p3-motion-canvas/assets/generated/motion-canvas/r7-mc-graph.mp4`：**217 帧 / 7.233 s / 1080×1920 / 30 fps / h264 yuv420p / bt709×3+tv / 无音轨**，SHA `578078266ff627914d6d8536f816641521cb9b6cffa82824de186b096feba5ed`，fingerprint `527865f6…`，回执 `project://receipts/motion-canvas-r7-mc-graph.json` + sidecar + 素材登记。
- 评测：5 fps MAD 活跃 **16/35 = 0.457**、最长近静止 **0.8 s**（0.4）、平均 1.217、大跳切 1；无账号 `video_eval`：`full_decode`/`static_hold_limit`/`active_frame_ratio`/`color_metadata` PASS，`audio_present` FAIL（静音片段），其余 NOT_RUN。360px（contact + 6 张帧）：标题「RAG 组件链路」、4 个节点卡（Query/Recall/Rerank/Answer）按步点亮、连线出现、底部步骤字幕可读，无重叠；首帧只有标题（淡入起点），大面积深色背景。
- **副作用记录**：编辑器/服务器会改写被跟踪的 `extensions/motion-canvas/src/*.meta`（`project.meta` 重新格式化、场景 `.meta` 写入随机 `seed` 与 `timeEvents`）；本轮已 `git checkout` 还原，未提交这些变化。若把编辑器路径纳入固定流程，应把 `.meta` 加入忽略或固定 seed。
- **结论**：**PASS（编辑器路径可被无头浏览器自动化驱动）**。Round 6 的「无无头导出 → NOT_RUN」卡点已定位并绕过（loopback 绑定 + UI 自动化）；但**没有官方 headless CLI**：仍需 vite dev server + 浏览器 + 点击/等待，且 `duration_s` 必须选到时间轴 ≤ 8.0 s（如 4 steps → `duration_s ≤ 5.0` 左右；本项目 5.0 得 7.233 s）。建议把 Round 6 的「建议退役」修订为「可用，但仅限编辑器驱动（可自动化）；不建议作为无人值守主链」。

---

## 6. E：Easel v0.3.0 补 1024 题材评估（只评估；ADR-023 仍未决）

### E1 / E2 方法与结果

- 运行时：`.runtime/easel-v030`（VERIFIED，同 Round 6）。控制变量：Round 3 `1024` 纯画面 `.scratch/spikes/round3/render/1024-pillow.mp4`（1382 帧 / 46.067 s，SHA `e2f5d804…`）、旁白 `.scratch/spikes/round3/1024/voice.wav`（SHA 前 16 `a1f49746…`）、作者 SRT `.scratch/spikes/round3/1024/zh.srt`（31 条，SHA `c752db5a…`）。
- **E1（单镜 + 作者 SRT）**：storyboard `{size 1080x1920, shots:[{video: 1024-pillow.mp4, duration: 46.066667}], narration: voice.wav, subtitle: zh.srt}` → `assemble_easel._run_impl`。
- **E2（4 镜 + 逐镜 caption）**：纯画面切 4 段（0–11.236 / 11.236–23.182 / 23.182–35.107 / 35.107–46.067 s；`libx264 crf16`、BT.709；caption 取各段内 SRT 原句：「同一段动画，上面像在翻页。」「我取了三个切点。前后各一帧。」「先看第一个切点。切构图变化大。」「剪完先静音。这是自制对照，不是线上录屏。」）→ `_run_impl` 生成 SRT→ASS→烧录；FFmpeg 对照 `engine_render.compose_ffmpeg` 用同一分段、同一 `e2-1024-captions.srt`。
- **证据**：

| 输出 | 状态 / 烧录 | 帧 / 时长 | 规格 / 色彩 | 音频 | 响度 / 真峰 | 解码 PCM | 活跃 | 最长近静止（起点） | 平均 MAD | 大跳切 | `video_eval`（1024） |
|---|---|---|---|---|---:|---|---:|---:|---:|---:|---|
| Easel E1（单镜+SRT） | OK / `subtitles_burned: true` / PROMOTED | 1382 / 46.067 s | 1080×1920 30 fps h264 yuv420p bt709×3+tv | AAC 48k **双声道** | −21.7 LUFS / **−5.0 dBTP** | `9f97fdea…` | 103/229 = 0.450 | 1.4 s（36.6） | 0.723 | 0 | **PARTIAL**（仅 `loudness_advisory`） |
| FFmpeg E1（同素材+SRT） | EXECUTED | 1382 / 46.066 s | 同上 | AAC 48k **单声道** | −21.7 / −2.0 dBTP | `fd40778c…` | 107/229 = 0.467 | 1.4 s（36.6） | 0.963 | 0 | PARTIAL（仅 `loudness_advisory`） |
| Easel E2（4 镜+caption） | OK / 烧录 / PROMOTED | **1381** / 46.067 s | 同上 | AAC 48k 双声道 | −21.7 / −5.0 dBTP | `9f97fdea…` | 84/229 = 0.367 | 1.4 s（24.6） | 0.671 | 0 | PARTIAL（仅 `loudness_advisory`） |
| FFmpeg E2（4 段+caption SRT） | EXECUTED | **1383** / 46.1 s | 同上 | AAC 48k 单声道 | −21.7 / −2.0 dBTP | `fd40778c…` | 82/230 = 0.357 | 1.4 s（23.2） | 0.663 | 0 | PARTIAL（仅 `loudness_advisory`） |

- 输出 SHA-256：Easel E1 `d445f7ff5cfee4656f7886d1567b1b68e80ed36f57534671f41377c385be6f33`；FFmpeg E1 `8aef57ff2957706457d42b4278edda0565f6491377f56591acc05ea643d815cb`；Easel E2 `9c2d30b5b0f940b24d821be7ffc1e018c5d956ef3925b51990015be299446e00`；FFmpeg E2 `87cf98f7460a13a472dc9ced8d51f83fe45dfe777f33ad4a360a4304be91a8d0`。E1/E2 的 `.subtitle-burn.json` 旁证（`easel_ffmpeg_srt_burn/v1`，含 `srt_sha256`/`video_sha256`）在交付 `easel/`。
- 帧差（270×480 灰度 MAD，Easel vs FFmpeg 同时间点）：E1 = t2 **1.931** / t10 2.168 / t20 1.814 / t30 1.822 / t45 1.877；E2 = t2 **3.302** / t10 3.298 / t20 3.466 / t30 4.212 / t45 5.176（逐镜二次编码 + 字幕样式差；E1 全程有字幕在场）。
- `layout_advice`：E1 `NO_ESTIMATED_PRESSURE`（31 cue）；E2 `REVIEW_SUGGESTED`——第 4 条 cue（「剪完先静音。这是自制对照，不是线上录屏。」）估计拆两行（`REVIEW_SINGLE_LINE`，54 px）。
- **360px 目检**：
  - Easel E1（t=0.8 s）：底部字幕带出现「同一段动画，」（54 px、带内、单行）；**同时纯画面自身底部已经画了同一句「同一段动画，」→ 双字幕重复**（1024 的 Pillow 纯画面把 `caption_events` 画进画面，Easel 再烧 SRT 就叠加了）。
  - Easel E2（t=30.5 s）：带内单行「先看第一个切点。切构图变化大。」；**FFmpeg E2 同刻**走 libass 默认样式（字号大、拆成两行「先看第一个切点」/「。切构图变化大。」，句号掉到下一行行首），几乎占满底部并压住结果卡下方区域——与 Round 6 FI 的字幕样式差异同型。
  - 两版的画面主体（A/B 双窗、读数表）一致，无遮挡/截断。
- **结论**：**PASS（对照完成；差异已量化）**。Easel v0.3.0 在 1024 题材上同样能做单镜/多镜合成与 SRT 烧录，硬指标与 FFmpeg 合成一致（仅 `loudness_advisory` PARTIAL），差异是：① 音频双声道 / 真峰 −5.0 dBTP（FFmpeg 单声道 / −2.0；解码 PCM 不同，但响度同为 −21.7 LUFS）；② 字幕样式（Easel 54 px 单行带内 vs FFmpeg libass 默认大字折行）；③ **帧数取整**：Easel E2 少 1 帧（1381 vs 控制 1382），FFmpeg E2 多 1 帧（1383 / 46.1 s），来自 4 段切点 11.236/11.946/11.925/10.96 s 不在 1/30 s 帧网格上；④ **双字幕**：当纯画面已画入字幕（1024 的做法）时，再用 Easel 烧 SRT 会重复；Easel 路径需要「无字幕纯画面」的素材，或把 caption 从纯画面里去掉。**仍只是评估，不是生产合成器决议。**

---

## 7. F：H5 复核（干净 worktree / 缺依赖 → 正确环节明确报错，不悄悄换路）

- **方法**：`git worktree add --detach D:/Temp/AI-Agents/claude/550-round7/clean-worktree HEAD`（HEAD `a8b8dc04`；无 `.runtime/`、无 `node_modules`、无 `.scratch`），清空环境里的 `CONTENTOPS_*` / `HYPERFRAMES*` / `MOTION_CANVAS*` 后从该 worktree 跑正常入口（`.scratch/spikes/round7/h5/h5_recheck.py`，结果交付 `h5/h5-recheck.json`）；测完已 `git worktree remove --force` 移除。
- **证据**：

| 入口（干净 worktree） | 返回码 | 输出 |
|---|---:|---|
| `engine_render.py --list --json` | 0 | 10 个引擎逐个 probe：`hyperframes`、`remotion-film`、`manim`、`motion-canvas`、`easel` 均 `available:false` 且原因非空；`pillow-ffmpeg` true（Pillow 12.3.0）；`huashu-art-motion` true（1.2.0，宿主共享 skill store） |
| `--probe hyperframes` | 0 | `available:false`，note `missing required dependencies: CONTENTOPS_HYPERFRAMES_CLI, CONTENTOPS_GSAP_FILE` |
| `--probe remotion-film` | 0 | `available:false`，`set CONTENTOPS_REMOTION_ROOT to an installed Remotion 4.0.551 tree` |
| `--probe manim` | 0 | `available:false`，`set CONTENTOPS_MANIM_PYTHON to the isolated Manim venv interpreter` |
| `--probe motion-canvas` | 0 | `available:false`，`Motion Canvas has no headless CLI; video export requires the editor` |
| `--probe easel` | 0 | `available:false`，`pinned Easel v0.3.0 runtime tree is not installed here` |
| `--engine hyperframes --spec <FI spec> --out-dir …` | **2** | `execution {state BLOCKED, error RUNTIME_MISSING: HyperFrames is missing required dependencies: CONTENTOPS_HYPERFRAMES_CLI, CONTENTOPS_GSAP_FILE}`；`receipt: null`；无替代引擎 |
| `--engine remotion-film --spec <FI spec>` | **2** | `BLOCKED RUNTIME_MISSING: set CONTENTOPS_REMOTION_ROOT to an installed Remotion 4.0.551 tree`；`receipt: null` |
| `--engine not-an-engine` | **2** | `BLOCKED ENGINE_UNKNOWN: unsupported motion backend 'not-an-engine'`（列出已注册名） |
| `animation_render.py projects/e2e-remotion-three --preflight --json` | **1** | `BLOCKED RUNTIME_MISSING: missing node_modules`（`substituted:false`） |
| `animation_render.py … --render --backend remotion` | **1** | `BLOCKED RUNTIME_NOT_READY: remotion is not ready and no declared compatible fallback is ready` |
| `manim_render.py projects/e2e-p3-manim --preflight --json` | **1** | `execution BLOCKED`、`decision code MANIM_VENV`、`detail MANIM_VENV_MISSING: D:/AI-Outputs/…/2026-11-17/_tmp/manim-venv/Scripts/python.exe`（锁里记录的旧 venv 不存在；提示在 preflight 就给出） |
| `motion_canvas_adapter.py … --probe` | 0 | `node_modules:false, headless_export:false, export_mode: EDITOR_EXPORT_REQUIRED, pinned_version 3.17.2, render_verified:false` |
| `motion_canvas_adapter.py … --preflight --json` | **1** | `state BLOCKED, code EDITOR_EXPORT_REQUIRED`，`headless_preflight.code NO_HEADLESS_EXPORT` |

- **结论**：**PASS（H5 成立）**。Round 1/2 的结论在新 worktree 与清空环境变量下复核通过：缺运行时在 probe/preflight/render 的正确环节返回 `BLOCKED` + 明确原因 + `receipt:null`，未发生静默换路或替代；`huashu-art-motion` 显示 available 只是宿主共享 skill store 存在（不是回退，显式 `--engine huashu-art-motion` 才会用它）。注意 `motion_canvas_adapter --probe/--preflight` 的 stdout 在 `--json` 下仍是多行 JSON（非单行），解析脚本需整段读取。

---

## 8. G：本轮 NOT_RUN / 待授权项清单（要用户给的权限或资源）

| # | 项 | 状态 | 需要的权限 / 资源 |
|---|---|---|---|
| 1 | Remotion clip 契约实渲（`remotion` 4.0.551） | **NOT_RUN（缺依赖）** | 允许在 `extensions/animation-remotion` 执行 `runtime/remotion.lock.json` 的 `npm install --ignore-scripts --no-audit --no-fund --prefix extensions/animation-remotion`（网络 + 约 300+ 包，4.0.551）；或决定退役这条逐镜 clip 契约（Round 3 已把逐镜模板列为退役项） |
| 2 | Manim MathTex / Tex 模板 | **NOT_RUN** | 无现成模板；Windows 提权下 LaTeX 首次 `\documentclass` 挂起（既有记录）。若要，需要非提权 TeX 安装或 Linux runner |
| 3 | Motion Canvas `agent_state_machine` 模板 / `?render` 等编辑器其它入口 | **NOT_RUN** | 无新权限（编辑器路径已验证可自动化）；本轮只导出 `animated_system_graph` 一个模板。若要常驻，需要接受「vite + Chrome + Playwright」的无人值守依赖，并处理 `.meta` 写入（固定 seed 或 ignore） |
| 4 | Motion Canvas 官方 headless CLI | **仍无** | 上游功能（issue #415 / PR 状态未变）；当前只有编辑器 websocket 导出 |
| 5 | HyperFrames 0.8.222 的 1024 题材 / 0.10.75 的离线 media-use 验收（adopt/candidates/resolve/import_record） | **NOT_RUN** | 无新安装（0.8.222 已在隔离目录）；需决定是否推进 0.10.75 依赖锁与离线验收（ADR-008 语义） |
| 6 | Easel：BGM/SFX、author ASS、`--workbench-runtime`、前端 UI、图片 shot / `image_motion` | **NOT_RUN** | 同 Round 6：不在评估范围；无需新权限但本轮未排期 |
| 7 | Easel 作为生产合成器（ADR-023） | **未决** | 用户具名拍板；本轮只做评估 |
| 8 | 具名人类 human review（含 360px 连续播放/带声盲评） | **NOT_RUN** | 需要具名审片人；本会话无听觉输入，只做静音抽帧目检（E1/E2 带声主观观感未评） |
| 9 | 1024 真实授权录屏、H1 基准片、真机安全区/发布 | **NOT_RUN（同前）** | 用户授权与资源（同 Round 3–6） |
| 10 | `runtime/manim.lock.json` 指向的 venv 路径 | **未改** | 需用户决定是否允许把 venv 放到 `D:/Toolchains` 并更新锁（Round 6 遗留） |

**Codex 全引擎评估前的产物索引**：交付 `550-round7-engine-index.json`（`contentops.round7-engine-index/v1`）——按引擎列出 Round 1–7 的全部成片/样片：`engine / round / account / kind / path（相对 D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-31/）/ bytes / sha256 / note`。摘要：

| 引擎 | 代表产物（路径相对 `D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-31/`） | 备注 |
|---|---|---|
| hyperframes 0.10.75 | `x-superplay-future-intelligence-fifo-film-r3-hyperframes-0.10.75-2026-12-31.mp4`（`a34a74a1…`）、`x-superplay-1024-continuity-film-r3-hyperframes-0.10.75-2026-12-31.mp4`（`612a69e5…`）；Round 1/2 8 s 与候选片；Round 4/5 hybrid 片 | 最终成片 2 条 + 历史样片 |
| hyperframes 0.8.222 | `550-round7/hyperframes/fi-hyperframes-0.8.222.mp4`（`01b28e73…`，纯画面 51.567 s） | 本轮新增；与 0.10.75 视觉等价 |
| pillow-ffmpeg（Pillow 12.3.0） | `x-superplay-future-intelligence-fifo-film-r3-pillow-ffmpeg-12.3.0-2026-12-31.mp4`（`ff93bb44…`）、`x-superplay-1024-continuity-film-r3-pillow-ffmpeg-12.3.0-2026-12-31.mp4`（`a2410ad5…`）；Round 4/5 的 layout/rhythm/hybrid/stitched 消融片 | 最终成片 2 条 + 消融 |
| remotion-film 4.0.551 | `x-superplay-future-intelligence-fifo-film-r3-remotion-film-4.0.551-2026-12-31.mp4`（`3836d106…`）、`x-superplay-1024-continuity-film-r3-remotion-film-4.0.551-2026-12-31.mp4`（`d30f3b68…`） | 最终成片 2 条 |
| manim 0.22.1 | `550-round6/manim/r6-algo01.mp4`（`82304e90…`）；`550-round7/manim/r7-{math01,attn01,deriv,focus01,cycle01,graph01}.mp4` | 7 个模板各 1 条 6 s 静音片段 |
| huashu-motion 0.3.1 | `550-round6/huashu-motion/huashu-motion-r6.mp4`（`06118510…`） | 1 条 6 s 片段（`om qa` 三项 ✗，PARTIAL） |
| huashu-art-motion 1.2.0 | `550-round5/huashu/huashu-fifo-film-audio.mp4`（`9efff072…`）；Round 4 的 4 个白板/柱图片段 | 17 镜整片（PARTIAL）+ 片段 |
| easel v0.3.0 | `550-round6/easel/easel-e1-single-srt.mp4`、`easel-e2-multi-shot.mp4`；`550-round7/easel/easel-e1-1024-single-srt.mp4`（`d445f7ff…`）、`easel-e2-1024-multi-shot.mp4`（`9c2d30b5…`） | FI 与 1024 各两条（单镜/多镜） |
| ffmpeg compose（对照） | `550-round6/easel/ffmpeg-e1-single-srt.mp4`、`ffmpeg-e2-multi-shot.mp4`；`550-round7/easel/ffmpeg-e1-1024.mp4`（`8aef57ff…`）、`ffmpeg-e2-1024.mp4`（`87cf98f7…`） | 同素材/同字幕文本的对照 |
| motion-canvas 3.17.2 | `550-round7/motion-canvas/r7-mc-graph.mp4`（`57807826…`）；原始编辑器导出 `editor-export-raw-r7-mc-graph.mp4`（`04ff69f3…`）；8.467 s 过门失败样本 `round6-spec-6s-raw-export-8.467s.mp4`（`576af4b3…`） | 编辑器导出 + 适配器归一化 |

完整列表（含 Round 1/2 的 8 s 样片、Round 4/5 每条消融片、Round 6 的回执对照）见 `550-round7-engine-index.json`（每条带 `bytes` 与 `sha256`）。

---

## 9. 交付清单（`D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-31/550-round7/`）

- **manim/**：`r7-{math01,attn01,deriv,focus01,cycle01,graph01}.mp4`、`.receipt.json`（适配器回执）、`-media.json`、`.engine-receipt.json`、`.spec.json`、`contact-{math,attn,deriv,focus,cycle,graph}.jpg`、`manim-<key>-360-t*.png`、`eval.json`（6 模板指标/`video_eval`）、`render-summary.json`。
- **hyperframes/**：`fi-hyperframes-0.8.222.mp4`、`fi-hyperframes-0.8.222.receipt.json`、`engine-receipt.json`、`probe-hyperframes-0.8.222.json`、`adapter-log.json`、`hf08222-compare.json`、`contact.jpg`、`hf08222-fi-360-t*.png`。
- **motion-canvas/**：`r7-mc-graph.mp4`、`adapter-receipt.json`、`editor-export-required.json`、`editor-export-raw-r7-mc-graph.mp4`、`prepared-spec.json`、`engine-receipt.json`、`round6-spec-6s-raw-export-8.467s.mp4`、`editor-export-log.json`、`editor-probe.json`、`vite-probe.json`、`import-log.json`、`eval.json`、`contact.jpg`、`mc-r7-graph-360-t*.png`、`contact-round6-spec.jpg`、`round6-spec-mc-360-t*.png`。
- **easel/**：`easel-e1-1024-single-srt.mp4`（+ `.subtitle-burn.json`）、`ffmpeg-e1-1024.mp4`、`easel-e2-1024-multi-shot.mp4`（+ `.subtitle-burn.json`）、`ffmpeg-e2-1024.mp4`、`e2-1024-captions.srt`、`easel-r7-1024-summary.json`、`result-e1.json`、`result-e2.json`、`eval.json`、`1024-*-360-t0.8/30.5.png`、`1024-*-contact.jpg`。
- **remotion/**：`remotion-probes.json`（B 的全部 probe/attempt 输出）。**h5/**：`h5-recheck.json`。
- **索引与评测**：`550-round7-engine-index.json`、`550-round7-eval.json`、`550-round7-manifest.json`（全部交付文件 SHA-256/字节）、`550-round7-retest-report.md`（本报告副本）。

## 10. 复跑命令索引（从仓库根目录）

```bash
# A：Manim 0.22.1 余下 6 个模板（隔离 venv 同 Round 6）
export CONTENTOPS_MANIM_PYTHON="D:/Temp/AI-Agents/claude/550-round6/manim-venv-0.22.1/Scripts/python.exe"
python scripts/manim_render.py projects/e2e-p3-manim --preflight --json
python scripts/manim_render.py projects/e2e-p3-manim --render --spec specs/r7-math01.json \
  --placement-id r7-math01 --asset-id r7-math01 --account x-superplay-future-intelligence --purpose test --json
# 其余 5 个同形（r7-attn01 / r7-deriv01→asset r7-deriv / r7-focus01 / r7-cycle01 / r7-graph01）
python .scratch/spikes/round7/run_manim.py && python .scratch/spikes/round7/eval_manim.py
python .scratch/spikes/round7/engine_receipts.py

# B：Remotion clip 复核（只读 probe；安装未授权）
python scripts/engine_render.py --probe remotion
python scripts/animation_render.py projects/e2e-remotion-three --backend remotion --preflight --json
CONTENTOPS_REMOTION_ROOT=D:/Toolchains/remotion/4.0.551 python scripts/engine_render.py --probe remotion

# C：HyperFrames 0.8.222（隔离安装 + 实渲）
npm install hyperframes@0.8.222 --ignore-scripts --no-audit --no-fund \
  --prefix D:/Temp/AI-Agents/claude/550-round7/hyperframes-0.8.222
python .scratch/spikes/round7/run_hf08222.py
python .scratch/spikes/round7/compare_hf.py

# D：Motion Canvas 编辑器路径（vite 绑 127.0.0.1 + 无头 Chrome 点 Render）
python scripts/motion_canvas_adapter.py projects/e2e-p3-motion-canvas --prepare \
  --spec motion/specs/animated-system-graph.json --placement-id R7-MC-GRAPH --asset-id r7-mc-graph --purpose test --json
python .scratch/spikes/round7/motion-canvas/editor_export.py \
  --spec "<WORKTREE>/projects/e2e-p3-motion-canvas/work/motion-canvas/r7-mc-graph.spec.json" \
  --port 9181 --dest "projects/e2e-p3-motion-canvas/work/motion-canvas/exports/r7-mc-graph.mp4" --tag r7-mc-graph
python scripts/motion_canvas_adapter.py projects/e2e-p3-motion-canvas --import-editor-export \
  --spec motion/specs/animated-system-graph.json --placement-id R7-MC-GRAPH --asset-id r7-mc-graph \
  --exported-mp4 work/motion-canvas/exports/r7-mc-graph.mp4 --purpose test --json

# E：Easel v0.3.0 + 1024
python .scratch/spikes/round7/easel/e7_easel_1024.py
python .scratch/spikes/round7/eval_easel_1024.py

# F：H5（干净 worktree）
git worktree add --detach D:/Temp/AI-Agents/claude/550-round7/clean-worktree HEAD
python .scratch/spikes/round7/h5/h5_recheck.py
git worktree remove --force D:/Temp/AI-Agents/claude/550-round7/clean-worktree

# 交付
python .scratch/spikes/round7/deliver_round7.py
```

## 11. 本轮运行的门禁/测试与未做（NOT_RUN）

**本轮运行并通过**：`python scripts/dev_check.py` → `ALL CHECKS PASSED (12 passed, 0 failed, 0 skipped; 12/12 executed)`（含 repo policy / repo secrets / untracked projects / subprocess policy / skill references / docs / i18n / doc freshness / branch registry / governance ledger / test_basic.py / whitespace）；`python scripts/check_repo_secrets.py`（dev_check 内 `repo_secrets` PASS，含本轮新提交的项目 receipt/spec 文件）；`gh pr checks 559`（提交推送后由 GitHub 复跑，结果见 PR 最新检查）。

**本轮未重跑**：`tests/test_manim_integration.py`、`tests/test_manim_extensions.py`、`tests/test_engine_registry.py`、`tests/test_animation_backend.py`——本轮未改任何 `src/` 或 `scripts/` 代码（只加项目数据：6 个 Manim spec / 回执、Motion Canvas 2 个回执、asset 登记，以及本报告与一份交付），这些套件不在改动面；CI 会照常跑全部套件。

**本轮未做（NOT_RUN）**：见 §8 表（Remotion clip 实渲、Manim MathTex/Tex、Motion Canvas `agent_state_machine`/其它编辑器入口、HyperFrames 0.8.222 的 1024 题材与 0.10.75 离线 media-use 验收、Easel BGM/SFX/author ASS/`--workbench-runtime`/前端 UI、Easel 生产合成器决议、具名人类带声盲评、1024 真实录屏、H1 基准片、真机安全区/发布、`runtime/manim.lock.json` 路径）。

## 12. 本轮新暴露、需用户决定的事项

1. **Motion Canvas 结论修订**：编辑器路径可自动化（vite `127.0.0.1` + 无头 Chrome 点 Render → 适配器导入 EXECUTED）。是否接受这条「带浏览器依赖的编辑器驱动」作为可留用引擎（仅专项、非主链）？同时 `duration_s` 语义需约束（4 steps 时 `duration_s ≤ 5` 才能 ≤ 8.0 s；编辑器还会改写被跟踪的 `.meta`）。
2. **Remotion clip 契约**：要么批准安装 `extensions/animation-remotion` 的 4.0.551 依赖后补测，要么明确退役逐镜 clip 契约（Round 3 已把逐镜模板列为退役项，仅保留 `remotion-film` shot-spec）。
3. **Manim 场景层缺陷**：`_anchor_action` 的 `set_stroke` 把 `Text` 描成色块（attention/cycle/algorithm 高亮时不可读）；`formula_focus` 相机缩放裁标题 + 底部标签与横幅重叠；`_banner` 在预算耗尽时不显示；渲出时长比声明长 0.03–0.57 s。是否授权修场景层（属评估代码）以及把 `w/` 路径再缩短（asset_id ≤ 8 字符，否则 260 字符 WinError 3）。
4. **Easel 与 1024 的双字幕**：1024 纯画面已把字幕画进画面，Easel 再烧 SRT 会重复。若选 Easel 合成，需要「无字幕纯画面」或从纯画面移除 `caption_events`。
5. **HyperFrames 0.8.222 与 0.10.75 的双轨**：0.8.222 已证明可实渲且视觉等价，是否继续维持「导入锁/离线 media-use 走 0.8.222，实渲走 0.10.75」的双轨，或推进 0.10.75 的依赖锁与离线验收。
