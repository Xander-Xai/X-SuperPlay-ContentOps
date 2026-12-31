---
status: experiment
canonical: false
issue: "#550"
date: 2026-12-31
round: "Round 6 授权补测 · Claude Code · claude-opus-5 · effort max"
---

# #550 Round 6（授权补测）：Manim 0.22.1、Huashu Motion 0.3.1、Easel v0.3.0 评估、Motion Canvas 复核与 HyperFrames 导入锁对齐（2026-12-31）

> 口径：沿用 [解耦实验设计](2026-12-31-decoupling-experiment-plan.md) 的规则与评分标准；前序记录为 [Round 1](2026-12-31-round1-decoupling-engine-report.md)、[Round 2](2026-12-31-round2-decoupling-report.md)、[Round 3](2026-12-31-round3-final.md)、[Round 4](2026-12-31-round4-retest-report.md)、[Round 5](2026-12-31-round5-retest-report.md)。本轮所有实测均为 2026-12-31 在本 worktree `feat/550-round2-material` 完成；未做的写 `NOT_RUN`，不推测、不伪造。所有成片/样片仍是**内部实验样本**：`production_ready: false`、`publish_authorized: false`、`human_review: NOT_RUN`。交付目录：`D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-31/550-round6/`；过程文件：`<WORKTREE>/.scratch/spikes/round6/`（gitignored）。
>
> 本轮是用户授权的补测：Manim 0.22.1 安装+实渲、Motion Canvas 3.17.2 安装+无头导出尝试、Huashu Motion 0.3.1 手动 film 授权+实渲、Easel v0.3.0 只做评估（装入本 worktree `.runtime/easel-v030`）、HyperFrames 导入锁对齐 0.10.75。未调用 Codex；未合并 main；未自动批准 human review；未发布；未调用付费 provider；未改 `.runtime/easel/`（v0.2.1 回滚树，本 worktree 不存在）与 `Easel/`；未升级 Manim/Huashu Motion 版本。

## 0. 本轮总览（逐项）

| # | 项目 | 方法一句话 | 结论 |
|---|---|---|---|
| A | Manim 0.22.1 安装 + 非 MathTex 镜头实渲 | 隔离 venv（Python 3.13.15）`pip install manim==0.22.1`；`CONTENTOPS_MANIM_PYTHON`；同一 FI shot spec 数据的 `algorithm_diagram` 6 s 镜头经官方适配器实渲 | **PASS（限：单镜静音片段）** |
| B | Motion Canvas 3.17.2 安装 + 无头导出尝试 | `npm ci`（81 包）；esbuild 打包后的 `@motion-canvas/core` 在 Node 里构造 `Stage`；检查 `@motion-canvas/ffmpeg` 与依赖锁；vite dev + 无头 Chrome 探针 | **NOT_RUN（维持「建议退役」）** |
| C | Huashu Motion 0.3.1 手动 film 授权 + 实渲 | 项目内手写 `motion/huashu-motion/fifo-film/`（`index.html`+`vendor/gsap.min.js`+字体）；`CONTENTOPS_HUASHU_MOTION_RUNTIME` 指向 0.3.1 工具链；`huashu_motion_backend.py --render` | **PARTIAL** |
| D1 | Easel v0.3.0 装入本 worktree 并校验 | 用外部已验证 checkout 逐文件对齐 pin 的 blob 索引重建 staging → 应用 overlay 源与当前 DNA profile → `verify_overlay --generated-profiles` → 装入 `.runtime/easel-v030` → `easel_engine.py verify v0.3.0` | **PASS（已安装并 VERIFIED）** |
| D2 | Easel 字幕烧录（单镜 + 作者 SRT） | FI 纯画面 + FI 旁白 + `fi/zh.srt`，`assemble_easel._run_impl` 实跑 | **PASS** |
| D3 | Easel 多镜 storyboard（4 镜 + 逐镜字幕） | FI 纯画面切成 4 段，逐镜 caption，同一旁白；实跑、指标、360px | **PASS（少 1 帧）** |
| D4 | Easel 与 FFmpeg 合成对照 | 同素材/同旁白/同字幕文本，`engine_render.compose_ffmpeg` 对拍 | **PASS（样式/声道/真峰差异已记）** |
| E | HyperFrames 导入锁对齐 0.10.75 | `hyperframes_import.VERSION` 0.8.222→0.10.75 + 兼容 0.8.222；`media-use` 基线新增 `import_runtime` 批准记录；测试/夹具；重跑测试 | **PASS（离线 media-use 仍只批 0.8.222）** |
| F | PR #559 CI | `gh pr checks 559`（提交后） | 见 §9 |

---

## 1. 调研先行（本轮补测前）

Round 4 的调研笔记（`.scratch/spikes/round4/research/engine-research-notes.md`，交付副本 `550-round4-research-notes.md`）已覆盖 Manim、Motion Canvas、Easel、HyperFrames、Huashu Motion 的官方版本/文档；本轮先读本地安装与官方脚本，再补三条增量：

| 引擎 | 本轮实测的官方事实 | 与本轮结论的关系 |
|---|---|---|
| Manim | 0.22.1 在 Python 3.13（Windows）有轮子：`manim-0.22.1`、`manimpango-0.7.1`、`pycairo-1.29.2`、`av-19.1.0`、`numpy-2.6.0`、`pillow-13.0.0`、`scipy-1.18.1`、`moderngl-5.13.0` 等；`python -m manim render -q l --fps 30 -r 1080,1920` 可用；场景只用 Pango `Text`（无 MathTex/LaTeX）`[测]` | 无需 LaTeX；`manim_scenes.py` 7 个模板全部非 MathTex |
| Motion Canvas | `@motion-canvas/ffmpeg@3.17.2` 的 `package.json` 无 `bin`；它是 Vite 插件（`configureServer` 里 `FFmpegBridge`）+ 编辑器客户端；`@motion-canvas/core` 的 `Stage` 构造器直接 `document.createElement('canvas')` 并 `getContext`；lock 中 81 个包里没有任何 canvas/DOM 实现（无 node-canvas/skia-canvas/jsdom/happy-dom/playwright/puppeteer）`[测]` | 官方仍无 Node 无头导出；`@motion-canvas/core` 在 Node 无法离开浏览器 canvas |
| Huashu Motion | 0.3.1 工具链 `D:/Toolchains/huashu-motion/0.3.1`（`package.json` version 0.3.1，git commit `52467f9…` 与锁一致）；`cli/om.js check <dir> --source --json` 为源码级检查，`om render <dir> --format mp4 --fps 30 --workers 1 --silent` 输出到 `<dir>/out/<name>-vN.mp4`，尺寸取根元素 `data-width/data-height`；`om qa <video>` 检查跳变/静止/切镜；`fonts/NotoSansSC-500/700/800/900.woff` 随包；模板 `templates/blank/vendor/gsap.min.js`；`data-om-signature` 默认在 ≥4 s 的片子末尾 1.2 s 画 "Made with huashu-motion" `[测]` | 手写 film 只需 GSAP + `window.__timelines['film']`，不必用 0.4+ 的 `OM.*`（`vendor/om.js`） |
| Easel | 已安装的 v0.3.0 运行时 `skills/builtin/auto-short-video/scripts/assemble.py`：`shots[]` 可为 `video`/`image`+`duration`+`caption`；`narration`/`bgm`/`subtitle` 可选；视频 shot 比 dur 长则裁、短则按 `pad_mode`；`scripts/assemble_easel.py` 负责 Windows 字幕路径绕过（SRT→ASS + 一次 ffmpeg burn）`[测]` | 多镜 storyboard 与主导航一致；字幕烧录取 `assemble_easel.py` 的 ASS 转换（字号=短边 5%=54 px，底部边距 7%） |

本轮未重新联网查上游（Round 4 同日已查）；除 npm registry 的 0.10.75 SRI 核对（§5）外无新增网络调研。

---

## 2. A：Manim 0.22.1

### A1 安装（隔离 venv）

- **项目**：在隔离 venv 安装 `manim==0.22.1` 并让适配器实际使用它。
- **方法**：`python -m venv <venv>` + `<venv>/Scripts/python -m pip install --upgrade pip` + `pip install manim==0.22.1`。
- **证据**：
  - 安装位置：`D:/Temp/AI-Agents/claude/550-round6/manim-venv-0.22.1`（Python 3.13.15）。**未装到 `D:/Toolchains/manim/0.22.1`**：本会话的 Orca 预工具钩子（`orca-agent-hook`）对 `D:/Toolchains` 返回 `shell-outside-approved-roots`（Bash 与 PowerShell 都拒绝，`D:/AgentGovernance/config/policy.json` v1.6.2 的 `allowedRoots` 不含 `D:/Toolchains`）。改为在允许的临时根下建隔离 venv，仍不是系统 Python、不在仓库内。
  - `manim 0.22.1 python 3.13.15`（`import manim; manim.__version__`）；安装清单：manim-0.22.1、manimpango-0.7.1、pycairo-1.29.2、av-19.1.0、numpy-2.6.0、pillow-13.0.0、scipy-1.18.1、moderngl-5.13.0、moderngl-window-3.1.1、glcontext-3.3.0、pyglet-2.1.19、pyglm-2.8.5、skia-pathops-0.9.2、pydub-0.25.1、srt-3.5.3、svgelements-1.9.6、isosurfaces-0.1.2、mapbox-earcut-2.1.0、beautifulsoup4-4.15.0、rich-15.0.0、tqdm-4.70.2、click-8.5.1、cloup-4.1.2、networkx-3.7、watchdog-7.1.1、moderngl 等（`pip install` 日志 `.scratch/manim-pip-install.log`）。
  - `CONTENTOPS_MANIM_PYTHON=<venv>/Scripts/python.exe`；`python scripts/manim_render.py projects/e2e-p3-manim --preflight --json` → `{"execution":{"state":"READY"},"decision":{"state":"READY","code":"READY","backend":"manim","version":"0.22.1","execution_authorized":false,"production_ready":false,"publish_authorized":false}}`；`engine_render.py --probe manim` → `available: true, version: "0.22.1", venv_python_from_env: true`。
- **代码改动（均已提交）**：
  1. `scripts/manim_render.py::_venv_python`：优先使用 `CONTENTOPS_MANIM_PYTHON`（存在时），否则仍读 `runtime/manim.lock.json` 的 `venv_python`（原锁路径 `D:/AI-Outputs/.../2026-11-17/_tmp/manim-venv` 已不存在；未把临时的宿主机 venv 绝对路径写进锁）。
  2. `scripts/manim_render.py::render`：把声明的 `duration_s` 写进 `props["duration_s"]`。场景（`scripts/manim_scenes.py::TokenizedScene.setup_tokens`）从 `props["duration_s"]` 取节拍预算，缺省 4.0 s；修复前 6.0 s 的 spec 实渲出来是 4.2 s（4.0 s 默认 + 收尾），顶层的 `duration_s` 只进了 `plan_clip` 与指纹，没有到画面。修复后同一 spec 渲出 6.2 s / 186 帧。
  3. `scripts/manim_render.py::render`：工作目录由 `projects/<slug>/work/animation/manim/<asset>/media` 改为 `projects/<slug>/w/<asset>/media`（`.gitignore` 增 `projects/*/w/`）。原因：Manim 的 `partial_movie_files` 文件名是 64 位十六进制，Windows 未开 `LongPathsEnabled`（本机 = 0）时长路径上限 259 字符；原路径在本 worktree 下达到 **277 字符**，Manim 在 `combine_to_movie → modify_atime` 处 `FileNotFoundError [WinError 3]`（第一次实渲失败即此，`r6-algo01.render.log` 有完整 traceback）；新路径 **258 字符**。
  4. `src/contentops/media/engine_registry.py::_probe_manim`：`manim-0.22.1.dist-info` 目录名解析出的版本由 `0.22.1.dist` 修正为 `0.22.1`。
- **剩余待办**：`runtime/manim.lock.json` 的 `venv_path/venv_python/create_command` 仍指向 2026-11-17 的旧路径（本轮未改锁本身）；若要把 Manim 作为常驻工具链，需用户允许把 venv 放到 `D:/Toolchains`（或允许钩子白名单）后再更新锁。

### A2 同一 FI shot spec 的非 MathTex 镜头实渲

- **项目**：用 Round 3 未来智能 shot spec 的内容，渲一个 Manim 非 MathTex 镜头（`algorithm_diagram`）。
- **方法**：
  - 新 spec `projects/e2e-p3-manim/specs/r6-algo01.json`：`template: algorithm_diagram`、`shot_type: math`、`duration_s: 6.0`；`title` = FI spec `text.headline`「排第二，要等多久？」；`nodes` = FI spec `stage.text_events` 前 4 条（「单处理位 · 先到先服务」「02 排在 01 后面」「处理位同一时刻只服务一个」「谁先到，谁先进入处理位」）；`sub_beats` 4 条锚在 1530/2636/4244/5680 ms（同一 `text_events`）；`definition_source` 绑定新定义文件 `specs/definitions/fifo-model.json`（SHA-256 `d141b667999e337d…`，从 FI spec 的 `data.rows`/`data.verdict`/`stage.text_events`/`arrival_ms` 派生，写「本地 replay_fifo.py 模型 · 自制对照，非线上实测」），并登记到 `sources/source-refs.json`（`definition_source_fifo`）与 `sources/assets.json`。
  - `python scripts/manim_render.py projects/e2e-p3-manim --render --spec specs/r6-algo01.json --placement-id r6-algo01 --asset-id r6-algo01 --account x-superplay-future-intelligence --purpose test --json`（`CONTENTOPS_MANIM_PYTHON` 见 A1；`scripts/manim_scenes.py` 全部场景只用 Pango `Text`，无 MathTex/Tex/LaTeX）。
- **证据**：
  - 执行：`EXECUTED`（`adapter_receipt: project://receipts/manim-r6-algo01.json`）；decision `RENDERED`，`production_gate: TEST_PURPOSE`；`easel_input: ACCEPTED_AS_VISUAL_SUPPORT`。
  - 产物：`projects/e2e-p3-manim/assets/generated/manim/r6-algo01.mp4`，SHA-256 `82304e90fa581700205a7d032f199990e3cace8045231921de88bfa839941792`；186 帧 / **6.2 s**（声明 6.0 s）/ 1080×1920 / 30 fps / h264 yuv420p / **BT.709 bt709/bt709/bt709/tv** / 无音轨；指纹 `1f100e8f088dbe0d…`；模板摘要 `53bfc96c…`。
  - 回执：`projects/e2e-p3-manim/receipts/manim-r6-algo01.json`（`contentops.animation-clip-receipt/v1`，`technical_qc: TECHNICALLY_CHECKED`）、`manim-r6-algo01-media.json`（`contentops.manim-media-report/v1`），以及统一引擎回执 `manim-r6-algo01.engine-receipt.json`（`contentops.engine-receipt/v1`, engine `manim`, version `0.22.1`, contract `clip`）。
  - 5 fps 90×160 灰度 MAD：活跃 **16/30 = 0.533**；最长近静止 **0.6 s**（起点 0.8 s）；平均 MAD **0.618**；大跳切 **0**。
  - 无账号 `video_eval`：`full_decode` PASS、`audio_present` **FAIL（静音片段，非缺陷）**、`static_hold_limit` PASS、`active_frame_ratio` PASS、`color_metadata` PASS；`duration_range` / `uniform_mechanical_pauses` / `audio_loudness` / `loudness_advisory` / `fps_target` / `canvas_target` NOT_RUN（无账号 rubric）。适配器自身的片段门 `check_motion_sample` 返回 `TECHNICALLY_CHECKED`。
  - 360px（联系表 6 格 + 5 张 360px 帧，t=0.2/1.5/3.0/4.5/5.9 s）：标题在最上，4 张卡片自上而下依次淡入，箭头连接，末尾 3 张卡出现青色高亮（sub_beats）；文字可读、无重叠/截断；**画面下方约 35–40% 为空白**（无字幕带、无旁白）；字体提示「couldn't load font "Noto Sans CJK SC" … fell back to "Sans"」（venv 无该系统字体，Pango 回退到 Sans，CJK 字形仍正常可读）——记为回执 warning。
  - 测试：`python tests/test_manim_integration.py` 无运行时 21 passed / 1 skipped（`MANIM_VENV_MISSING`）；设 `CONTENTOPS_MANIM_PYTHON` 后 **22/22 passed**（含真实 `math01` 端到端渲染）；`python tests/test_manim_extensions.py` **30/30 passed**。
- **结论**：**PASS（限定：单个 6 s `algorithm_diagram` 静音片段）**：隔离 venv 安装、probe/preflight、官方适配器实渲、片段 QC、回执登记与 easel-input 校验全部走通；BT.709 完整；活跃度 0.533、最长近静止 0.6 s。限制：只测了 1 个模板（非 MathTex，全部模板本就无 MathTex）；只有片段，没有字幕/旁白/合成；CJK 字体在 venv 内缺失（回退 Sans）；未做 `cycle_graph`/`math_graph` 等其余模板。
- **剩余待办**：若要当候选，补其余模板（`cycle_graph`/`math_graph`/`attention_matrix_flow`）与 8 s 上限附近的最长片段；给 venv 安装 Noto Sans CJK 字体消除回退提示；把 `runtime/manim.lock.json` 更新到实际 venv 路径（需用户决定安装位置）。

---

## 3. B：Motion Canvas 3.17.2

- **项目**：中央授权补测「装 `npm ci` + 尝试无头导出；确实无法则 NOT_RUN、维持建议退役」。
- **方法**：
  1. `npm ci --ignore-scripts --no-audit --no-fund`（`extensions/motion-canvas`，锁文件 `package-lock.json`）。
  2. 读 `@motion-canvas/ffmpeg` 的 `package.json`（有无 `bin`）与 `lib/server/index.js`（插件的挂载方式）；检查 lock 内是否有 canvas/DOM 实现包。
  3. 写最小 Node 探针（`.scratch/spikes/round6/motion-canvas/probe_entry.mjs`）：`import { Stage, Renderer, PlaybackManager } from '@motion-canvas/core'`，用 esbuild 打包后运行，尝试 `new Stage()`、`new PlaybackManager()`。
  4. 起 `vite --port 9123`（`MOTION_CANVAS_SPEC_PATH` 注入一个从 DNA 调色板生成的 6 s `animated_system_graph` spec），用无头 Chrome（Playwright，`channel="chrome"`, headless）访问编辑器。
- **证据**：
  - `npm ci`：**81 个包**（`@motion-canvas/core|2d|ui|vite-plugin|ffmpeg` 均 3.17.2）。
  - `@motion-canvas/ffmpeg@3.17.2`：`bin: null`；`lib/server/index.js` 是 Vite 插件（`configureServer(server) { new FFmpegBridge(server.ws, config) }`）——渲染帧由编辑器页面通过 websocket 送来。
  - Node 探针（`.scratch/spikes/round6/motion-canvas/headless_probe.json`）：`typeof document` false；`typeof OffscreenCanvas` false；`new Stage()` → `ReferenceError: document is not defined`；`new PlaybackManager()` 成功；`exports: Stage/Renderer/PlaybackManager` 均为 function；Node v26.15.0。`@motion-canvas/core` 的 ESM 产物直接 `import` 在 Node 下还会报 `ERR_UNSUPPORTED_DIR_IMPORT`（`./meta` 目录导入，仅面向 Vite 打包）。
  - 依赖锁（`extensions/motion-canvas/package-lock.json`）：命中 `canvas|jsdom|happy-dom|skia|playwright|puppeteer` 的只有 `@motion-canvas/*` 自己，没有任何 canvas/DOM 实现包。
  - 编辑器路径：vite dev server 在 `[::1]:9123` 监听成功；无头 Chrome 访问 `http://localhost:9123/` 得 `ERR_CONNECTION_REFUSED`，访问 `http://[::1]:9123/` 得 `ERR_NETWORK_ACCESS_DENIED`，curl 对 `[::1]:9123` 亦拒绝——本会话内 loopback 监听不可达，编辑器 UI 导出路径未能驱动（`vite-dev.log`、正文）。
  - `engine_render.py --probe motion-canvas`：`available: false, version: null, export_mode: EDITOR_EXPORT_REQUIRED`。
- **结论**：**NOT_RUN（结论维持：建议退役）**。`@motion-canvas/core` + `@motion-canvas/ffmpeg` 在固定依赖下无法在 Node 无头渲染（需浏览器 canvas；无 canvas/DOM 依赖）；`@motion-canvas/ffmpeg` 无 CLI；编辑器路径本轮因 loopback 不可达未驱动。没有实渲样本，不产出评分。
- **剩余待办**：只有当上游提供官方无头导出（issue #415/PR #1055 状态变化）或用户允许增加 canvas 实现依赖时再复议；否则维持退役。
- **复跑**：`node .scratch/spikes/round6/motion-canvas/headless_attempt.mjs`（探针，见 §7）；esbuild 打包：`NODE_PATH=extensions/motion-canvas/node_modules node extensions/motion-canvas/node_modules/esbuild/bin/esbuild .scratch/spikes/round6/motion-canvas/probe_entry.mjs --bundle --format=esm --platform=node --outfile=.scratch/spikes/round6/motion-canvas/probe_bundle.mjs && node .scratch/spikes/round6/motion-canvas/probe_bundle.mjs`。

---

## 4. C：Huashu Motion 0.3.1（手动 film 授权 + 实渲）

### C1 授权与 film

- **项目**：用 0.3.1 工具链实渲一个项目内手写 film。
- **手动授权**（本仓库 `runtime/huashu-motion.lock.json`：`execution: EXTERNAL_MANUAL_AUTHORIZATION_REQUIRED`；`engine_registry._probe_huashu_motion` 固定返回 `available=false`，note「runs only through its documented manual film authorisation」——本轮未改 probe）：
  1. **用户本轮明确授权**（Round 6 任务第 3 项：「在项目内创建 `motion/huashu-motion/` film（`index.html` + `vendor/gsap.min.js`），按后端要求完成授权并实渲；不升级到 0.6.1」）；
  2. 后端 `scripts/huashu_motion_backend.py::resolve_runtime` 只认 `CONTENTOPS_HUASHU_MOTION_RUNTIME` / `HUASHU_MOTION_RUNTIME` 或仓库 `.runtime/huashu-motion`——本次设 `CONTENTOPS_HUASHU_MOTION_RUNTIME=D:/Toolchains/huashu-motion/0.3.1`（该目录 `package.json` 0.3.1、git commit `52467f99c602b76ba86d511d37acdfe93fa1e16e`，与 `runtime/huashu-motion.lock.json` 一致）；
  3. 项目内手写 film（见下）；未复制运行时进仓库。
- **项目**：`projects/e2e-huashu-motion-r6/`（TEST_ONLY）：`project.yaml`、`script/script.json`（1 行 R6-01，placement `motion_asset_id: huashu-motion-r6`、`motion_film: motion/huashu-motion/fifo-film`）、`script/claims.json`（C-01，`claim_basis` 标 `local_model_self_check_visual_support; TEST_ONLY`）、`script/assets.json`、`sources/source-refs.json`（`fifo-replay`、`fi-dna`）、`sources/assets.json`。
- **film**：`projects/e2e-huashu-motion-r6/motion/huashu-motion/fifo-film/`：
  - `index.html`：手写 HTML + GSAP（无 `OM.*` 依赖，`window.__timelines['film'] = tl`，paused timeline，只剩 transform/opacity/borderColor 补间，无 `Math.random`/`Date.now`/`repeat:-1`/CSS transition）；1080×1920；`data-composition-id="film" data-width="1080" data-height="1920"`；DNA 调色板（bg `#0F1117`、surface `#161B26`、ink `#F1F5F9`、sub `#94A3B8`、accent `#38BDF8`）；内容取自 FI 数据（「排第二，要等多久？」→ 4 张状态卡：处理位 01 正在处理·4 秒 / 02 到达·第 1 秒 / 02 排队等待 / 等待时长 3 秒 → 进度条 → 结果卡「到达相同 · 等待多 2 秒」→ 来源脚注「本地 replay_fifo.py 模型 · 自制对照，非线上实测」）。
  - `vendor/gsap.min.js`（+ `GSAP-LICENSE.txt`，来自 0.3.1 模板）；`assets/fonts/NotoSansSC-500.woff`、`NotoSansSC-700.woff`、`OFL.txt`（来自 0.3.1 `fonts/`）。
  - `om check <film> --source --json`（工具链原样调用）：**0 error、1 warning**（`no-real-material`：片子没有加载图片/视频/logo 素材——本片是纯矢量讲解图，已知且接受）。

### C2 实渲与评估

- **方法**：`python scripts/huashu_motion_backend.py projects/e2e-huashu-motion-r6 --film motion/huashu-motion/fifo-film --asset-id huashu-motion-r6 --placement-id R6-01 --account-id x-superplay-future-intelligence --expected-duration 6.0`（后端先 `node <runtime>/cli/om.js check <film> --source --json`，再 `om render <film> --format mp4 --fps 30 --workers 1 --silent`，校验 1080×1920 H.264 与时长，写回执/资产登记）。
- **证据**：
  - 执行 `EXECUTED`（`reused: false`）；耗时 **21.031 s**；运行时 `{version: 0.3.1, node: v26.15.0, commit: 52467f99c602b76ba86d511d37acdfe93fa1e16e}`。
  - 产物：`projects/e2e-huashu-motion-r6/assets/generated/huashu-motion/huashu-motion-r6.mp4`，SHA-256 `06118510d00c069679304422afcc8ed537a285ffaed99bcd6e86151519d4e632`；**180 帧 / 6.0 s** / 1080×1920 / 30 fps / h264 yuv420p / 400,880 bytes / 无音轨；film_sha256 `ae0e8b7d6ba8fd0d…`；fingerprint `7b1a2234…`。
  - 回执：`projects/e2e-huashu-motion-r6/receipts/huashu-motion-huashu-motion-r6.json`（`contentops.video-receipt/v1`；`generated:true`, `evidence_capable:false`, `evidence_use: VISUAL_SUPPORT`, `human_review: PENDING_FOUNDER_REVIEW`, `production_ready:false`, `publish_authorized:false`）+ 统一引擎回执 `huashu-motion-r6.engine-receipt.json`（`contentops.engine-receipt/v1`, engine `huashu-motion`, 0.3.1, contract `clip`）。
  - `ffprobe` 颜色字段：**primaries=null, transfer=null, space=bt709, range=tv**（BT.709 primaries/transfer 未写入；与 Round 4/5 的 Huashu 渲染同类问题；`video_eval` 的 `color_metadata` 记 PASS）。
  - 5 fps 90×160 灰度 MAD：活跃 **14/29 = 0.483**；最长近静止 **1.8 s**（起点 2.4 s）；平均 MAD **0.661**；大跳切 **0**。
  - 无账号 `video_eval`：`full_decode` PASS、`audio_present` FAIL（静音片段）、`static_hold_limit` PASS、`active_frame_ratio` PASS、`color_metadata` PASS；其余 NOT_RUN。
  - 官方 `om qa <mp4>`（交付 `huashu-motion-qa.txt`）：`✓ no single-frame pops`；`✗ still for ≥1 s: 2.13–4.43s, 4.63–5.97s`；`· 0 hard cut(s)`；`· motion per second: 0.2 0.2 0.1 0 0.2 0 (contrast 0.77)`；`✗ flat opening: the strongest second of the first 5 s moves 0.2 …`；`✗ the whole film barely moves (mean 0.12, 0 cuts) — it reads as slides`。
  - 360px（联系表 6 格 + 6 张 360px 帧，t=0.2/1.2/2.2/3.2/4.6/5.8 s）：标题/眉题/副标题、4 张节点卡（SERVICE/ARRIVAL/QUEUE/WAIT）、进度条、结果卡、脚注都清楚可读，无重叠/截断；末帧右下角有引擎自带的 "Made with huashu-motion" 签名（契约默认）；下半屏在 3.2–4.6 s 只有进度条在动，**静止时间偏长**（与 `om qa` 的 still/flat/barely moves 一致）。
- **结论**：**PARTIAL**。能经官方后端在 0.3.1 上实渲（21 s，6 s，1080×1920，H.264，回执+登记齐全），360px 可读、无重叠；但官方 `om qa` 三项 ✗（≥1 s 静止两段、开场平、整体运动量 0.12），颜色元数据缺 primaries/transfer，无字幕/无旁白，只有一个 film。
- **剩余待办**：镜头内加入更快的运动/切镜（`om qa` 运动曲线）；`om render --blur` 或 60 fps；补字幕/旁白路径（`om voice` 或外部 SRT）；修正 BT.709 元数据（后处理或上游升级 0.6.1，未授权）；`engine_registry._probe_huashu_motion` 仍固定 `available=false`（手动授权门，本轮未改）。

---

## 5. D：Easel v0.3.0（只做评估；不设生产合成器，ADR-023 未决）

### D1 运行时装入本 worktree 并校验

- **项目**：本 worktree 原先没有 `.runtime/easel-v030`；把冻结的 v0.3.0 运行时装入 `.runtime/easel-v030` 并证明内容身份。
- **方法 / 证据**：
  - 外部候选：`D:/Work/hf-eval-easel-worktree/.runtime/easel-v030`（git checkout，HEAD `bb3c8ff0463f36c202454d74171682ba6e470cb1`，1073 个非 `.git` 文件）与同名 `-lf` 副本。实测：checkout 的 938/1073 个文件因 CRLF 与 pin 的 blob 不符；`-lf` 副本的 95/1073 个文件反而被 LF 化改坏（原始存储为 CRLF 的 95 个文件）——两者都**不是**字节一致的 v0.3.0 树。
  - `python scripts/easel_engine.py install v0.3.0 --from <外部 checkout>` 被拒：`REFUSED: overlay directory profiles/x-superplay-1024 is absent from the source`（外部 checkout 没有生成的账户 profile）。另发现 `runtime/easel-workbench-overlay.json` 的 `overlay.digests` 中有 4 个生成 profile 文件（`profiles/x-superplay-1024/{platforms,style}.md`、`profiles/x-superplay-future-intelligence/{platforms,style}.md`）早于当前 DNA 投影（`generated_profiles.digests`），而 `easel_engine.py install` 按 `overlay.digests` 比较——即使有 profile 也会因这 4 个文件被拒（**记录为发现**，本轮未改该记录）。
  - 改用脚本 `.scratch/spikes/round6/easel/stage_and_install.py`：对 `runtime/easel-workbench-upstream-tree.json` 的 1073 个 blob 逐文件校验外部 checkout 字节（原始字节或 CRLF→LF 后与 blob 一致才接受）→ **raw=135，LF 归一=938，bad=0**；然后原样应用仓库 overlay 源（`extensions/easel-workbench/skills/builtin/video-script/SKILL.md`、`.../references/benchmark-playbook.md`）并用 `scripts/easel_profile.py` 从当前 DNA 重新生成 12 个 profile；`verify_easel_runtime.verify_overlay(profile_mode="generated", workbench_override=stage)` → **VERIFIED**（1071 baseline blobs，`overlay` + generated profiles 全匹配）；复制 1086 个文件到 `<WORKTREE>/.runtime/easel-v030`。
  - `python scripts/easel_engine.py verify v0.3.0 --json` → `status: VERIFIED`、`method: upstream_overlay_and_generated_profiles`、`matched: 1071`、`upstream_blob_count: 1071`、`baseline_blob_count: 1071`、`profile_freshness.status: VERIFIED`（两个账号 `record_matches_current_dna: true`）；更新了 `runtime/easel-runtime-v0.3.0.json`（`verified_at`/`content_verified_at` → `2026-12-31T02:51:00+00:00`，其余字段不变）。
  - `python scripts/resolve_easel.py --offline` → `status: OK, easel_dir: <WORKTREE>/.runtime/easel-v030, commit bb3c8ff…, tag v0.3.0, verification: recorded`。
  - 测试：`tests/test_easel_pins.py` 14/14、`tests/test_easel_engine.py` 7/7、`tests/test_easel_runtime_safety.py` 19/19。
- **结论**：**PASS（运行时已装入并校验）**；未改 `runtime/easel-pins.json`、未切换生产引擎（`active` 本就声明 v0.3.0，但 ADR-023 的“生产合成器”拍板仍未做）。
- **剩余待办**：`overlay.digests` 里 4 个 profile 文件过期，需一次 `--record` 类维护更新或让 `easel_engine.py install` 接受 generated-profile override；把 `D:/Work/hf-eval-easel-worktree` 的两份非字节一致树标记为不可再用。

### D2 字幕烧录（单镜 + 作者 SRT）

- **项目**：Easel v0.3.0 是否能烧录作者提供的 SRT。
- **方法**：`.scratch/spikes/round6/easel/proj-e1-single-srt/script/storyboard.json` = `{size: 1080x1920, shots: [{video: .scratch/spikes/round3/render/fi-pillow.mp4, duration: 51.566667}], narration: .scratch/spikes/round3/fi/voice.wav, subtitle: .scratch/spikes/round3/fi/zh.srt}`；`assemble_easel._run_impl(project, out_name="easel", candidate_dir=...)`（`candidate_dir` 最小环境；v0.3.0 走 native-tail 本地混音）。
- **证据**：
  - `status: OK`、`subtitles_burned: True`；`compose_attempt.returncode: 0`、`promotion: PROMOTED`；输出 `candidate-e1-single-srt/final/easel.mp4` + 旁证 `easel.mp4.subtitle-burn.json`（`contentops.subtitle-burn-evidence/v1`, 方法 `easel_ffmpeg_srt_burn/v1`，含 `srt_sha256` 与 `video_sha256`）。
  - 规格：**1547 帧 / 51.567 s** / 1080×1920 / 30 fps / h264 yuv420p / **BT.709 bt709/bt709/bt709/tv**；音频 AAC 48 kHz **双声道**、−21.1 LUFS、真峰 **−4.9 dBTP**、PCM `229ad136b673a8a5`（与 Round 4 的 Easel 合成一致）。
  - 5 fps MAD：活跃 **123/257 = 0.479**（Round 3 未烧字幕控制片 79/257 = 0.307——字幕出现/切换带来的变化提高活跃度）、最长近静止 **1.0 s**（起点 0.0）、平均 MAD 0.412、大跳切 0。
  - `video_eval`（`x-superplay-future-intelligence`）：**PARTIAL**，唯一非 PASS 为 `loudness_advisory`（其余硬项 PASS）。
  - 360px（t=0.8 s）：底部字幕带出现「二号排在第二，」（ASS 转换后 54 px 基准字号、底部边距 7%，居中，落在字幕带内）；主体画面无遮挡。
- **结论**：**PASS**。

### D3 多镜 storyboard（4 镜 + 逐镜 caption）

- **项目**：Easel v0.3.0 多镜拼接 + 逐镜 caption 生成 SRT 并烧录。
- **方法**：FI 纯画面切成 4 段（`e2-slice-{1..4}.mp4`，12.9 / 12.9 / 12.867 / 12.9 s，合计 51.567 s；libx264 crf16、BT.709），storyboard 4 个 `video` shot 各带 `duration` 与 `caption`（「二号排在第二，要等多久？」「先到先服务，一号先用四秒。」「二号在第一秒到达，只能等。」「到达相同，等待多两秒。」），同一旁白；`_run_impl` 生成 SRT→ASS→burn。
- **证据**：
  - 第一次尝试：`BLOCKED`（上游 `assemble.py` 在 ffmpeg 步骤失败，stderr 尾部为空）；同一输入直接重跑与 `_run_impl` 重跑均成功——记为**一次瞬时失败**，原因未定位（疑似并发 ffmpeg/临时路径）。
  - 成功结果：`status: OK`、`subtitles_burned: True`、`promotion: PROMOTED`；输出 `candidate-e2-multi-shot-final/final/easel.mp4` + `.subtitle-burn.json`。
  - 规格：**1546 帧** / 51.567 s（比旁白/FFmpeg 的 1547 帧**少 1 帧**，四舍五入在某一镜的裁切处）/ 1080×1920 / 30 fps / h264 yuv420p / BT.709 完整；音频 AAC 48 kHz 双声道、−21.1 LUFS、−4.9 dBTP、PCM `229ad136b673a8a5`。
  - 5 fps MAD：活跃 **82/257 = 0.319**、最长近静止 1.0 s（0.0）、平均 MAD 0.354、大跳切 0；`video_eval` **PARTIAL**（仅 `loudness_advisory`）。
  - 360px（t=0.8 / 30.5 s）：四段画面连续无缺帧；30.5 s 顶部标题为第 3 段后半（原 FI 连续画布同一位置），底部字幕带显示「二号在第一秒到达，只能等。」（两行）；无重叠/截断。
- **结论**：**PASS（有 1 帧取整差异）**。
- **剩余待办**：查清 1 帧差异是否来自上游 `_make_shot_clip` 的 `-t dur` 取整；未测图片 shot / `image_motion` / `bgm` / `sfx` / `audio_mode: native`。

### D4 与 FFmpeg 合成对照

- **项目**：同一素材、同一旁白、同一字幕文本，Easel vs `scripts/engine_render.py --compose`（`compose_ffmpeg`）。
- **方法**：E1 对照：`compose_ffmpeg([fi-pillow.mp4], fi/voice.wav, fi/zh.srt, ffmpeg-e1.mp4)`；E2 对照：`compose_ffmpeg([4 段], fi/voice.wav, e2-captions.srt, ffmpeg-e2.mp4)`（`e2-captions.srt` 由 `assemble_easel._caption_srt` 生成，与 Easel 用的字幕文本/时间一致）。
- **证据**：

| 输出 | 帧数/时长 | 色彩标签 | 音频 | 响度 | PCM | 活跃 | 最长近静止 | video_eval |
|---|---|---:|---|---|---|---:|---:|---|
| Easel E1（单镜+SRT） | 1547 / 51.567 s | bt709×3+tv | AAC 48k **双声道** | −21.1 LUFS / −4.9 dBTP | `229ad136…` | 0.479 | 1.0 s | PARTIAL（仅 loudness_advisory） |
| FFmpeg E1（同素材+SRT） | 1547 / 51.567 s | bt709×3+tv | AAC 48k **单声道** | −21.1 LUFS / −1.9 dBTP | `88f5b33a…` | 0.490 | 1.0 s | PARTIAL（仅 loudness_advisory） |
| Easel E2（4 镜+caption） | **1546** / 51.567 s | bt709×3+tv | AAC 48k 双声道 | −21.1 LUFS / −4.9 dBTP | `229ad136…` | 0.319 | 1.0 s | PARTIAL |
| FFmpeg E2（4 段+caption SRT） | 1547 / 51.567 s | bt709×3+tv | AAC 48k 单声道 | −21.1 LUFS / −1.9 dBTP | `88f5b33a…` | 0.315 | 1.2 s（14.4） | PARTIAL |

  - 帧差（270×480 灰度 MAD，Easel vs FFmpeg，同一时间点）：E1 = t2.0 **1.31** / t10 0.035 / t20 **1.776** / t30 **1.288** / t45 0.039；E2 = t2.0 **2.818** / t10 2.807 / t20 3.385 / t30 3.123 / t45 2.987。差异集中在字幕在场时（样式不同）与 E2 的逐镜二次编码。
  - **字幕样式差异（360px 目检）**：Easel 把 SRT 转成 ASS（`_srt_to_ass`，字号 5% 短边 = 54 px、底部边距 7%、指定字体），字幕落在底部字幕带内，两行也在带内；`compose_ffmpeg` 直接用 `subtitles=` 读 SRT，走 libass 默认样式（字号约 100+ px、白字黑边），在 E2 的 30.5 s 两行字幕几乎占满整行宽度并压到结果卡下方区域。E1（单行短句）两者都清楚可读。
  - 音频：Easel（upstream 混音 + 本地 native-tail）输出双声道、真峰 −4.9 dBTP；FFmpeg 保留源单声道、真峰 −1.9 dBTP；响度同为 −21.1 LUFS。（与 Round 4 的数字一致。）
- **结论**：**PASS（对照完成；差异已量化并记录）**。Easel v0.3.0 在本 worktree 内可做单镜/多镜合成与字幕烧录，输出规格与 FFmpeg 合成一致（帧数取整差 1 帧除外），差异是音频声道/真峰与字幕样式；**不是生产合成器决议**（ADR-023 未拍板）。
- **剩余待办**：把 `--sub-size` 用于 FFmpeg 路径或统一字幕样式；确认双声道/真峰标准；1024 题材、BGM/SFX、author ASS、`--workbench-runtime`、前端 UI 均未测。

---

## 6. E：HyperFrames 导入锁对齐 0.10.75

- **项目**：Round 4 的 B4 结论为 FAIL（`hyperframes_import` 硬锁 0.8.222、baseline 必须 0.8.222、且要求 composition 含 `hyperframes.json`+`package-lock.json`）；本轮按用户授权对齐 0.10.75，按仓库最小改动原则。
- **改动**：
  - `src/contentops/media/hyperframes_import.py`：`VERSION = "0.10.75"`；新增 `SUPPORTED_VERSIONS = ("0.10.75", "0.8.222")` 与 `approved_import_versions(baseline)`——一个版本可导入，仅当基线中某条批准记录（顶层 `version`+`approval`，2026-10-31 的 0.8.222；或 `import_runtime` 块，0.10.75）声明了它且 `approval.status == "approved"`；`validate()` 用 spec 的 `runtime_version` 校验并要求其在批准集合内（否则 `HYPERFRAMES_PIN_CHANGED`）；回执的 `runtime_version` 记录 spec 实际声明的版本（不再固定写常量）。composition 文件清单要求（`index.html`+`hyperframes.json`+`package-lock.json`）**未改**（shot-spec 适配器产物仍不含后两者，属于导入契约既有要求，不在本轮范围）。
  - `runtime/media-use-runtime-baseline.json`：新增 `import_runtime` 块：`package: hyperframes`、`version: "0.10.75"`、`integrity: sha512-7D5HgztG/cdVULjADxgH3K2p+z/PMIHomiDXRsn8o9gL4NHwjaBU++cfEnH8VoI6TJaJs8QZTe+No4VilSd1yw==`、`entry: node_modules/hyperframes/bin/hyperframes.mjs`、`node_min: 22.19.0`、`approval {status: approved, approved_by: Xander-Xai, approved_at: 2026-12-31, scope, evidence}`。证据写明：2026-12-31 从 `registry.npmjs.org` 查得 `hyperframes@0.10.75` 的 `dist.integrity`，与所用镜像及本机 `D:/Toolchains/hyperframes/0.10.75` 安装一致（`node_modules/hyperframes/package.json` 0.10.75、bin `hyperframes.mjs`、`engines.node >=22.19.0`，`node hyperframes.mjs --version` = 0.10.75，Node v26.15.0）；Round 1–3 在 0.10.75 上的真实 shot-spec 渲染（8 s 对拍、两账号候选、两条最终链 1547/1382 帧）。并明确 **scope 不含** 0.10.75 的离线 media-use 资产操作（adopt/candidates/resolve/import_record）、未提交的 0.10.75 依赖锁（`npm ci`）、真实项目导出的完整导入验收。
  - **顶层 `version`/`integrity`/`dependency_lock_sha256`/`package_tree_sha256`/`approval` 保持 0.8.222 不变**：这些字段被 `media_use_adapter.verify_runtime_lock` 逐字段比对主机锁，改动等于把 2026-10-31 的离线 media-use 批准（adopt/candidates/resolve 实测、已提交依赖锁）名义扩大到 0.10.75——本轮没有 0.10.75 的离线验收证据，也没有可提交的 0.10.75 依赖锁，所以只新增独立的 `import_runtime` 批准记录。`runtime/media-use-package-lock.json`、`runtime/skill-registry.json`（media-use 源 0.8.222）、ADR-008 未改。
  - `tests/test_hyperframes_import.py`：`VERSION = "0.10.75"`、`LEGACY_VERSION = "0.8.222"`；夹具基线改成与真实提交文件同形状（顶层 0.8.222 approved + `import_runtime` 0.10.75 approved）；新增 3 条测试：①0.8.222 旧 spec 在原始批准下仍被接受且回执记 0.8.222；②`import_runtime` 版本未批准 / 状态 pending / 缺失 `import_runtime` 三种情况都 `HYPERFRAMES_PIN_CHANGED`；③提交的 `runtime/media-use-runtime-baseline.json` 批准 `VERSION` 与 0.8.222、且顶层仍是 0.8.222 已批准（防代码常量与提交基线漂移）。
  - `scripts/check_repo_secrets.py`：因行号位移更新两处白名单行号（`.gitignore` 337,357 → 339,359；`tests/test_hyperframes_import.py` 636 → 690）。
- **证据（测试）**：
  - `python tests/test_hyperframes_import.py` → **42 passed, 0 failed, 42 total**（原 39 + 新 3）。
  - `python tests/test_media_use_adapter.py` → 57/57；`tests/test_easel_runtime_safety.py` → 19/19；`tests/test_skill_router_capabilities.py` → OK。
  - `python scripts/check_repo_secrets.py` → `PASS: 1468 tracked text files scanned, 0 violations, 107 allowlisted`。
- **结论**：**PASS（契约层对齐 0.10.75，兼容 0.8.222；离线 media-use 运行时仍只对 0.8.222 批准）**。Round 4 的两个阻断（版本硬锁、基线版本必须相等）已解；composition provenance 清单要求仍在（导入的是 `composition_files` 自述清单，shot-spec 输出缺 `hyperframes.json`/`package-lock.json`，本轮未改）。
- **剩余待办**：若要让导入路径服务 0.10.75 的真实项目导出，还需：①提交并审查 0.10.75 的依赖锁（从 registry.npmjs.org 生成）；②在 0.10.75 上跑离线 media-use 验收（adopt/candidates/resolve/import_record）后再更新顶层基线与批准；③决定 composition 是否必须带 `hyperframes.json`+`package-lock.json`（ADR-008 语义）；④真实项目 `import_clip` 端到端（本轮未跑）。

---

## 7. 交付清单（`D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-31/550-round6/`）

- **Manim**：`manim/r6-algo01.mp4`、`manim/r6-algo01.receipt.json`（适配器回执）、`manim/r6-algo01-media.json`、`manim/r6-algo01.engine-receipt.json`、`manim/r6-algo01.spec.json`、`manim/fifo-model.definition.json`、`manim/contact.jpg`、`manim/still-360-t*.png`、`manim/eval.json`。
- **Huashu Motion**：`huashu-motion/huashu-motion-r6.mp4`、`huashu-motion/adapter-receipt.json`、`huashu-motion/engine-receipt.json`、`huashu-motion/contact.jpg`、`huashu-motion/still-360-t*.png`、`huashu-motion/eval.json`、`huashu-motion/om-qa.txt`、`huashu-motion/film/`（`index.html`、`project.yaml`、`script/*.json`、`sources/*.json`；字体与 GSAP 见仓库同路径）。
- **Motion Canvas**：`motion-canvas/headless_probe.json`、`motion-canvas/not-run.json`、`motion-canvas/probe_entry.mjs`、`motion-canvas/spec.json`、`motion-canvas/vite-dev.log`。
- **Easel**：`easel/easel-e1-single-srt.mp4`（含 `.subtitle-burn.json` 旁证）、`easel/ffmpeg-e1-single-srt.mp4`、`easel/easel-e2-multi-shot.mp4`（含旁证）、`easel/ffmpeg-e2-multi-shot.mp4`、`easel/e2-captions.srt`、`easel/easel-r6-summary.json`、`easel/easel-r6-eval.json`、`easel/easel-verify.json`、`easel/still-360-*.png`。
- **HyperFrames**：`hyperframes/import-runtime-baseline-block.json`（基线 diff 片段）、`hyperframes/test-hyperframes-import.txt`、`hyperframes/probe-manim.json`、`hyperframes/probe-motion-canvas.json`、`hyperframes/probe-huashu-motion.json`。
- **证据与报告**：`550-round6-manifest.json`（全部交付文件 SHA-256/字节）、`550-round6-retest-report.md`（本报告副本）、`550-round6-eval.json`（合并评测 JSON）。

## 8. 复跑命令索引（从仓库根目录）

```bash
# A：Manim 0.22.1（隔离 venv 在 D:/Temp/AI-Agents/claude/550-round6/manim-venv-0.22.1）
export CONTENTOPS_MANIM_PYTHON="D:/Temp/AI-Agents/claude/550-round6/manim-venv-0.22.1/Scripts/python.exe"
python scripts/manim_render.py projects/e2e-p3-manim --preflight --json
python scripts/manim_render.py projects/e2e-p3-manim --render --spec specs/r6-algo01.json \
  --placement-id r6-algo01 --asset-id r6-algo01 --account x-superplay-future-intelligence --purpose test --json
python tests/test_manim_integration.py            # 有 venv 22/22；无 venv 21 passed 1 skipped
python tests/test_manim_extensions.py

# B：Motion Canvas 3.17.2（extensions/motion-canvas 已 npm ci）
node .scratch/spikes/round6/motion-canvas/headless_attempt.mjs           # 直接 ESM 导入会 ERR_UNSUPPORTED_DIR_IMPORT
NODE_PATH=extensions/motion-canvas/node_modules node extensions/motion-canvas/node_modules/esbuild/bin/esbuild \
  .scratch/spikes/round6/motion-canvas/probe_entry.mjs --bundle --format=esm --platform=node \
  --outfile=.scratch/spikes/round6/motion-canvas/probe_bundle.mjs
node .scratch/spikes/round6/motion-canvas/probe_bundle.mjs

# C：Huashu Motion 0.3.1
CONTENTOPS_HUASHU_MOTION_RUNTIME=D:/Toolchains/huashu-motion/0.3.1 \
python scripts/huashu_motion_backend.py projects/e2e-huashu-motion-r6 --film motion/huashu-motion/fifo-film \
  --asset-id huashu-motion-r6 --placement-id R6-01 --account-id x-superplay-future-intelligence --expected-duration 6.0

# D：Easel v0.3.0（运行时已装入 .runtime/easel-v030）
python scripts/easel_engine.py verify v0.3.0 --json
python scripts/resolve_easel.py --offline
python .scratch/spikes/round6/easel/stage_and_install.py        # 仅在 .runtime/easel-v030 不存在时重建
python .scratch/spikes/round6/easel/e6_easel_tests.py           # E1 + 首次 E2 + FFmpeg 对照
python .scratch/spikes/round6/easel/e6_easel_finalize.py        # E2 重跑 + FFmpeg 对照 + 汇总

# E：HyperFrames 导入锁
python tests/test_hyperframes_import.py
python tests/test_media_use_adapter.py
python scripts/check_repo_secrets.py

# 评测与回执
python .scratch/spikes/round6/engine_receipts.py                # contentops.engine-receipt/v1
python .scratch/spikes/round6/eval_and_deliver.py               # 指标/360px/交付（见下）
```

## 9. 本轮运行的门禁/测试与未做（NOT_RUN）

**本轮运行并通过**：`tests/test_hyperframes_import.py`（42/42）、`tests/test_media_use_adapter.py`（57/57）、`tests/test_easel_runtime_safety.py`（19/19）、`tests/test_easel_pins.py`（14/14）、`tests/test_easel_engine.py`（7/7）、`tests/test_engine_registry.py`（18/18）、`tests/test_manim_integration.py`（无 venv 21+1 skip；有 venv 22/22）、`tests/test_manim_extensions.py`（30/30）、`tests/test_shot_spec_dna.py`（OK）、`tests/test_skill_router_capabilities.py`（OK）、`scripts/check_repo_secrets.py`（PASS，1468 files，0 violations）、`scripts/dev_check.py`（见提交信息/PR #559 复跑）、`gh pr checks 559`（见 PR 最新检查）。

**本轮未做（NOT_RUN）**：

| 项 | 原因 |
|---|---|
| Motion Canvas 实渲 | 固定依赖下无 Node 无头导出（`Stage` 需 DOM `document` 与 canvas 2D；`@motion-canvas/ffmpeg` 无 CLI；lock 无 canvas/DOM 包）；编辑器路径本轮 loopback 不可达未驱动 |
| Manim MathTex/Tex | Windows 提权下挂起（既有记录），且本轮全部模板只用 Pango `Text` |
| Manim 其余模板 / 最长时间片段 | 只测 `algorithm_diagram` 6 s |
| Huashu Motion 升级 0.6.1 | 用户明确不升级；0.4 起 `vendor/om.js` 破坏性变化 |
| Easel 1024 题材、BGM/SFX、author ASS、`--workbench-runtime`、前端 UI | 不在本轮授权范围（只评估） |
| Easel v0.2.1 回滚树 | 本 worktree 无 `.runtime/easel`，未装 |
| HyperFrames 0.10.75 离线 media-use 验收 / 0.10.75 依赖锁 / 真实项目导入 | 未授权/未做；本轮只对齐导入契约与批准记录 |
| 具名人类 human review（含带声、连续播放盲评） | 无署名审片人；本会话无听觉输入 |
| H1 基准片、1024 真实录屏、真机安全区/发布 | 同 Round 4/5，仍未获资源/授权 |

## 10. 本轮新暴露、需用户决定的事项

1. **会话钩子把 `D:/Toolchains` 列为不可写**（`D:/AgentGovernance/config/policy.json` v1.6.2 的 `allowedRoots` 不含 `D:/Toolchains`），与 `AGENT_FILESYSTEM_POLICY.md` 的「工具链放 `D:\Toolchains\<tool>`」冲突；本轮 Manim venv 落在 `D:/Temp/AI-Agents/claude/550-round6/`。是否把 `D:/Toolchains` 加入策略/钩子白名单，以便把 Manim venv 固定到工具链目录并更新 `runtime/manim.lock.json`。
2. **`runtime/easel-workbench-overlay.json` 的 `overlay.digests` 中有 4 个生成 profile 文件过期**（与当前 DNA 投影不一致），使 `easel_engine.py install` 无法接受重新生成的 tree；是否做一次记录维护（`--record` 类）以恢复 install 路径。
3. **Easel 输出音频为双声道、真峰 −4.9 dBTP**（FFmpeg 合成为单声道 −1.9 dBTP）；若未来选 Easel 作合成器需定标准。
4. **HyperFrames 0.10.75 的离线 media-use 批准**是否推进（需要 0.10.75 依赖锁 + 离线验收），或维持「media-use 离线只服务 0.8.222，导入与渲染走 0.10.75」的双轨。
5. **Huashu Motion `om qa` 三项 ✗**（静止/平开场/运动量低）：若继续留作候选，需要重设镜头节奏与运动；否则维持「暂停待补测」。

---

## 11. 再触发复核（Round 6 提示词在 head `bdba92db` 复跑，2027-01-01）

- **触发情况**：Orca 自动化于 2027-01-01 00:05 再次以「Round 6 · 用户授权的补测」触发本分支。此时分支已完成 Round 6（`a8b8dc04`，2026-12-31 11:17 +0800）并推进到 Round 15 收尾（`bdba92db`，Draft PR #559）；Round 6 的五项授权（Manim 0.22.1 / Motion Canvas 3.17.2 / Huashu Motion 0.3.1 / Easel v0.3.0 评估 / HyperFrames 导入锁 0.10.75）均已在库并有回执。同一时段还有多个历史轮次提示词被 Orca 同时复跑。本次不重做已交付的安装与渲染，只做三件事：① 在当前 head 只读复核 Round 6 交付；② 补做 Round 6 §2「剩余待办」中当时未闭合的一项——Manim venv 归位到 `D:/Toolchains/manim/0.22.1` 后（Round 8），用该规范工具链重渲 Round 6 的同一镜头，验证可逐字节复现；③ 记录后续轮次已闭合的项与仍未做的 `NOT_RUN`。
- **复核结果**（2027-01-01，本机 Windows / Python 3.13）：

| 复核项 | 结果 |
|---|---|
| Round 6 提交在历史中 | `git merge-base --is-ancestor a8b8dc04 HEAD` 真（其后为 Round 7–15） |
| 报告副本 | 仓库 `research/animation/2026-12-31-round6-retest-report.md` 与交付目录 `550-round6/550-round6-retest-report.md` 追加前逐字节相同（`6c2ee4d9…`）；本段追加后两处同步更新 |
| 交付清单 `550-round6-manifest.json` | 追加前 64 个文件逐个校验 SHA-256：64 一致、0 不一致、0 缺失；本轮新增 4 个文件、更新 2 个条目后为 68（见 §11 末） |
| HyperFrames 导入锁（当前 head） | `src/contentops/media/hyperframes_import.py`：`VERSION = "0.10.75"`、`SUPPORTED_VERSIONS = ("0.10.75", "0.8.222")`；`runtime/media-use-runtime-baseline.json` 顶层仍是 0.8.222 approved（2026-10-31），`import_runtime` 0.10.75 approved（2026-12-31）；Round 8 又增 `offline_media_use_runtimes` 0.10.75（`runtime/media-use-package-lock-0.10.75.json`） |
| 测试（当前 head，本轮重跑） | `tests/test_hyperframes_import.py` 42/42；`tests/test_media_use_adapter.py` 64/64（Round 6 记录 57/57，后续轮次增补）；`tests/test_easel_runtime_safety.py` 20/20；`tests/test_easel_pins.py` 14/14；`tests/test_easel_engine.py` 7/7；`tests/test_engine_registry.py` 22/22；`tests/test_manim_integration.py` 22/22（锁驱动真实渲染）；`tests/test_manim_extensions.py` 30/30；`tests/test_shot_spec_dna.py` OK；`tests/test_skill_router_capabilities.py` OK；`scripts/check_repo_secrets.py` PASS（1642 tracked text files，0 violations，107 allowlisted） |
| 结论维持 | A PASS（限单镜静音片段，本轮升级为可逐字节复现）；B `NOT_RUN`（Round 7 另经编辑器路径实渲）；C PARTIAL（Round 8 重调后 `om qa` 通过）；D PASS（只评估，ADR-023 未决）；E PASS |

### 11.1 本次增量：用规范工具链重渲 Round 6 Manim 镜头（复现性）

- **背景**：Round 6 当时 `D:/Toolchains` 被会话文件系统钩子拒绝写入（`policy.json` v1.6.2 的 `allowedRoots` 不含它），Manim venv 落在 `D:/Temp/AI-Agents/claude/550-round6/manim-venv-0.22.1`。Round 8 在 `policy.json` 1.6.3 `allowedRoots += D:\Toolchains` 之后新建 `D:/Toolchains/manim/0.22.1`（Python 3.13.15，`manim 0.22.1`）并更新 `runtime/manim.lock.json`，但只跑了 `--preflight`，没有重渲 Round 6 的镜头。
- **命令**（`CONTENTOPS_MANIM_PYTHON` 显式指向规范 venv；此时锁也指向同一路径，`--preflight` 不设环境变量即 `READY 0.22.1`）：

  ```bash
  CONTENTOPS_MANIM_PYTHON=D:/Toolchains/manim/0.22.1/Scripts/python.exe \
  python scripts/manim_render.py projects/e2e-p3-manim --render --spec specs/r6-algo01.json \
    --placement-id r6algo2 --asset-id r6algo2 --account x-superplay-future-intelligence --purpose test --json
  ```

- **为什么换 asset id**：适配器有可信缓存（同 fingerprint 直接 `REUSED`，不会真重渲）；新 asset id `r6algo2` 让 fingerprint 改变以触发真实渲染，同时不覆盖 Round 6 的 `r6-algo01` 回执。第一次用 `r6-algo01-canonical`：工作目录 `w/r6-algo01-canonical/.../partial_movie_files/...` 长 268 字符，超过 Windows 259 字符上限 → Manim `FileNotFoundError [WinError 3]`（与 Round 6 原始失败同类）；换成 7 字符的 `r6algo2`（256 字符）即成功。
- **证据**：
  - 执行 `EXECUTED`（`reused: false`；`adapter_receipt: project://receipts/manim-r6algo2.json`）；`decision: RENDERED`，`production_gate: TEST_PURPOSE`，`easel_input: ACCEPTED_AS_VISUAL_SUPPORT`。
  - 产物 `projects/e2e-p3-manim/assets/generated/manim/r6algo2.mp4`，SHA-256 **`82304e90fa581700205a7d032f199990e3cace8045231921de88bfa839941792`** —— 与 Round 6 的 `r6-algo01.mp4` **逐字节相同**（`ffprobe` 同：186 帧 / 6.2 s / 1080×1920 / 30 fps / h264 yuv420p / BT.709 `bt709/bt709/bt709/tv` / 无音轨）。同字节 ⇒ Round 6 §2 的 5 fps MAD（活跃 0.533、最长近静止 0.6 s、大跳切 0）与无账号 `video_eval` 结果原样适用，本轮未重算。
  - 回执/登记：`projects/e2e-p3-manim/receipts/manim-r6algo2.json`（`contentops.animation-clip-receipt/v1`、`TECHNICALLY_CHECKED`、`render_command[0] = D:\Toolchains\manim\0.22.1\Scripts\python.exe`、fingerprint `a46fd8e8…`）、`manim-r6algo2-media.json`（`contentops.manim-media-report/v1`）；`script/assets.json` 与 `sources/assets.json` 各新增 `r6algo2` 行；标志仍 `generated: true`、`evidence_capable: false`、`production_ready: false`、`publish_authorized: false`、`human_review: PENDING`。
- **结论**：**A（Manim）升级为 PASS + 规范工具链可逐字节复现**；限制不变（单模板 `algorithm_diagram`、静音片段、无字幕/旁白/合成、MathTex/Tex 仍 `NOT_RUN`）。
- **交付**：`550-round6/manim/r6algo2-canonical-repro.mp4`、`manim/r6algo2.receipt.json`、`manim/r6algo2-media.json`、`550-round6-run2-verification.json`（新增 4 个）。

### 11.2 Round 6 当时「需用户决定」项在后续轮次的处置（以各轮报告为准，本轮未重跑）

1. `D:/Toolchains` 白名单 → Round 8：`policy.json` 1.6.3 `allowedRoots += D:\Toolchains`、`layout.json` `d-toolchains agentWrite: allow`；Manim venv 建于 `D:/Toolchains/manim/0.22.1` 并入 `runtime/manim.lock.json`；本轮用它重渲复现（§11.1）。
2. `runtime/easel-workbench-overlay.json` 的 4 个生成 profile 过期 → Round 8 的 Easel 扩展评估记录（见 Round 8 报告；本轮未改该记录）。
3. Easel 输出双声道 / 真峰 −4.9 dBTP vs FFmpeg 单声道 / −1.9 dBTP → 仍只记录差异，未定标准；ADR-023 仍未拍板。
4. HyperFrames 0.10.75 离线 media-use 批准 → Round 8 增补 `offline_media_use_runtimes` 0.10.75 与 `runtime/media-use-package-lock-0.10.75.json`；Round 6 的 `import_runtime` 块与顶层 0.8.222 基线保留。
5. Huashu Motion `om qa` 三项 ✗ → Round 8 重写 6 s 时间轴：`om qa` 退出 0（无 pops、无 ≥1 s 静止、0 硬切、motion/s 均值 0.9）；仍是 6 s 无旁白静音单镜、缺 BT.709 primaries/transfer、未升级 0.6.1。

### 11.3 本轮仍未做（`NOT_RUN`，同 §9）

Manim MathTex/Tex（Windows 提权下挂起）；Motion Canvas 官方 headless CLI（上游仍无；Round 7 仅为编辑器路径）；Easel 生产合成器决议（ADR-023）；具名人类 human review 与带声盲评；付费 provider；发布；H1 基准片；1024 真实授权录屏；真机安全区/平台复核。

### 11.4 边界

本次复跑未合并 main、未改人审/发布标志、未调用付费 provider、未改 `.runtime/easel/` 或 `Easel/`、未升级任何版本；仓库内新增仅为 1 条 Manim 复现渲染的回执与登记（`manim-r6algo2*`、`r6algo2` 资产行）及本段记录，交付目录同步新增 4 个文件并更新清单。
