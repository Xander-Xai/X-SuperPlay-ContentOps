# MotionClone 只读摸底与集成架构评估报告

> 审计日期：2026-11-29
> 审计范围：`D:\Projects\MotionClone`（只读）与 `D:\Projects\X-SuperPlay-ContentOps`（只读，仅输出本报告）
> 结论摘要：**选择方案 A（完全外部工具 + 模板包导入适配器）**——不合并源码、不做运行时桥接，仅在主仓构建清洗与参数化导入脚本，将 MotionClone 导出的可编辑层转换为符合 ContentOps 门禁与 MiniMax `word_timestamps.json` 同步契约的受控模板资产。

---

## 1. 项目身份与合规边界核查

### 1.1 Git 身份与近期提交

- **仓库路径**：`D:\Projects\MotionClone`
- **Remote**：`origin https://github.com/blixvip/MotionClone.git`（fetch / push）
- **当前 HEAD 与最近 10 条提交**（`git -C D:\Projects\MotionClone log -n 10 --oneline`）：
  - `9873ef2` `README: more from blixvip`
  - `9fba71f` `Use a real screenshot as the social preview`
  - `1cf3039` `docs: polish README header and add social preview image`
  - `3a8af08` `docs: add Discord community link`
  - `2f3f8bf` `refactor: remove unused imports in app modules`
  - `8696290` `docs: add badges and a why section to README`
  - `c2bdab5` `Merge latest GitHub presentation with editor and export updates`
  - `2493349` `Add sequence editor, hosted gateway, and reliable recording exports`
  - `448217f` `Polish reference cards and add ChatGPT account settings`
  - `12618d6` `Polish GitHub landing README and separate the full walkthrough`
- **工作区未跟踪文件**：根目录存在两份本地评估文档 `MotionClone-ContentOps-双账号复刻参数评审稿.md`、`MotionClone-ContentOps-双账号复刻最终方案.md`（未修改）。

### 1.2 开源协议与法律/合规风险

- **无根目录 `LICENSE` 文件**：根目录未分配全局开源许可证。
- **官方合规声明**：
  - `D:\Projects\MotionClone\README.md:169`：*"No project-wide open-source license has been assigned. Third-party components retain their own licenses; see THIRD_PARTY.md and licenses/."*
  - `D:\Projects\MotionClone\docs\AGENT-WORKFLOW.md:45`：*"There is no assigned project-wide open-source license; do not imply blanket commercial or redistribution rights."*
- **第三方许可清单**（`D:\Projects\MotionClone\THIRD_PARTY.md`、`D:\Projects\MotionClone\licenses/`）：
  - `D:\Projects\MotionClone\licenses\Tejashmakwana-MIT.txt`：仅覆盖 `app/render.py:clear_region` 的梯度区域擦除逻辑。
  - `hyperframes`（`heygen-com/hyperframes`，Apache-2.0）、`gsap`（本地打包，保留上游许可）、`Agbalumo-Regular.ttf`（SIL OFL）。
- **合规结论（硬红线）**：
  1. 未指定全局开源协议在默认著作权法下等同 **All Rights Reserved（保留所有权利）**。**严禁**将 `MotionClone` 的任何 Python/前端源码（`app/*`、`web/*`）直接拷贝、改写合并或以子模块形式并入 `X-SuperPlay-ContentOps`。
  2. 仅可将其作为操作者本机运行的**外部工具**，消费其导出的可编辑工程数据（`project.json` 等）；且参考视频本身受权利约束（`README.md:167` 与 `MotionClone-ContentOps-双账号复刻最终方案.md` §2.3/§7）：原片画面、原声、水印及第三方 UI 截图不得进入任何对外交付物，导出动效仅作为 `VISUAL_SUPPORT`（`evidence_capable: false`）。

### 1.3 技术路线判定

MotionClone **不是 GPU Diffusion 视频生成工具，也不是单纯的前端模板库**，而是 **“参考视频自适应抽帧 + 本机 Codex CLI（ChatGPT 视觉分析）→ 可编辑 HyperFrames/GSAP 图层代码”的轻量级本地重建工作台**：

1. **无重型 GPU / Diffusion 依赖**：`D:\Projects\MotionClone\requirements.txt` 仅含 `fastapi==0.135.1`、`uvicorn==0.41.0`、`python-multipart==0.0.32`、`httpx==0.28.1`、`opencv-python-headless==4.13.0.92`、`Pillow==12.3.0`、`numpy==2.4.3`、`yt-dlp==2026.8.19`、`pytest==9.1.1`、`playwright==1.58.0`。
2. **AI 重建核心链路**（`D:\Projects\MotionClone\app\scene_pipeline.py`、`D:\Projects\MotionClone\app\rebuild_author.py`）：
   - 先用 OpenCV 对输入参考视频（上限 120 秒、250 MB，`app/models.py:5`、`app/media.py:15`）做帧间突变检测与自适应采样（`standard` 192 帧预算切 6s 场景，`detailed` 384 帧预算切 3s 场景）。
   - 通过 `app/ai.py:codex_command()` 调用本机已登录的官方 Codex CLI（`codex exec --sandbox read-only -c forced_login_method="chatgpt"`，剥离 `OPENAI_API_KEY` / `CODEX_API_KEY`，默认模型 `FRAMEFORGE_MODEL` 或 `gpt-6-astra`，`app/rebuild_author.py:137-145`），携带采样帧图片输出严格受 Pydantic `SceneProject` 约束的结构化 JSON。
   - 再用 Playwright + Chrome 截帧与原视频逐帧计算 RGB SSIM（`app/scene_pipeline.py:112-160`），最多对最差的 2 个场景自动发起 1 轮 `SceneRevision` 补丁修复（`app/scene_pipeline.py:226-250`）。
3. **双渲染/导出模式**（`D:\Projects\MotionClone\app\models.py:76`）：
   - `hyperframes`（主推）：生成独立可编辑图层（`text`/`rect`/`ellipse`/`path`/`group`）+ HyperFrames 0.8.33 渲染，`app/reconstruction.py:41-52` 主动拒绝包含 `<video>`/`<canvas>`/`source.mp4`/大图（>12% 画幅）的伪重建。
   - `faithful`（`app/hyperframes.py`）：源视频帧直接打包进 HyperFrames，不作图层拆解。
   - `adapt` / `rebuild`（遗留）：基于 OpenCV/Pillow（`app/render.py`）与 Remotion（`app/remotion.py`）。

---

## 2. 入口能力与本机运行现状

### 2.1 入口能力：Web UI 主导，无完整无头重建 CLI

| 入口 | 文件路径 | 能力边界 | 是否可用于自动化主链 |
|---|---|---|---|
| 本地 Web Studio | `start.ps1`、`app/server.py` | FastAPI 服务（`http://127.0.0.1:4319`），含上传/URL 下载、Sequence Editor、重建队列、对比预览与 ZIP 导出 | **不适合直接桥接**：`local_boundary` 中间件（`app/server.py:86-108`）校验 `Host` 与随机生成的 `TOKEN`（`X-Frameforge-Token`），且全局单线程队列 `POOL=ThreadPoolExecutor(max_workers=1)` 与单一 `ACTIVE['id']` 锁（`app/server.py:31, 34, 271`） |
| 离线重渲染脚本 | `scripts/render_project.py` | 仅在目标目录已有 `brief.json`（及 `rebuild/` 或 `plan.json`）时重渲染输出 `output.mp4` | **无 AI 分析重建能力**：无法从参考视频发起新重建 |
| 流式 MP4 导出脚本 | `scripts/stream_rebuild.py` | 对 `data/<job_id>/rebuild` 执行 `--low-memory-mode` 流式 MP4 渲染并做逐帧 SSIM 对比 | 仅作既有重建项目的后段重打包工具 |
| Python 内部调用 | `app/rebuild_author.py:author` | 可由 Python 调用，但强依赖 `folder` 下 `source.mp4`/`temporal.json` 布局与本机 `codex login` 会话 | 属内部实现，无稳定 CLI 契约 |

### 2.2 本机依赖与 `data/` 样本实测盘点

1. **依赖安装状态（已就绪）**：
   - `.venv\Scripts\python.exe`：Python `3.13.15`；安装就绪标记 `D:\Projects\MotionClone\.venv\frameforge-ready` 存在。
   - `D:\Projects\MotionClone\hyperframes\package.json` & `D:\Projects\MotionClone\hyperframes\node_modules\hyperframes\package.json`：均已安装并锁定 `hyperframes@0.8.33`、`gsap@3.14.2`。
2. **`D:\Projects\MotionClone\data\` 现有项目（共 10 个任务目录 + `editor-draft.json`）**：

| Job ID | 任务名 | 状态 | 画布 & 时长 | 图层结构 | 实测检测到的样式/动效特征 |
|---|---|---|---|---|---|
| `24725cc7d7a4` | `X-SuperPlay vertical capability test` | `complete` | `720×1280`, `7.0s` | 49 层（rect:15, group:5, text:20, ellipse:9） | 字体 `[Arial]`；`rot_nonzero=0`、`grad=0`、`shadow=0`、`filter=0`；SSIM 均值 `0.9737`（`verification.json:18`） |
| `28a2cf7e3371` | `Document-to-chunks motion study` | `complete` | `1280×566`, `5.0s` | 47 层（rect:4, group:11, path:20, text:12） | 字体 `[Arial]`；`grad=7`、`shadow=11`（`boxShadow`/`textShadow`）、`filter=4` |
| `2921b9e8d822` | `Document split motion study` | `complete` | `1280×580`, `7.0s` | 101 层（rect:43, group:11, path:17, text:30） | 字体 `[Arial]`；`grad=135`、`shadow=37` |
| `54d40a9129da` | `XSP- pilots A round1` | `complete` | `720×1280`, `26.97s` | 200 层（rect:42, text:94, group:13, path:38, ellipse:13） | 字体 `[Arial, Consolas]`；`rot_nonzero=47`、`grad=32`、`shadow=32`、`filter=4` |
| `cc274ef1469f` | `XSP- pilots B round1` | `complete` | `720×1280`, `43.17s` | 243 层（rect:67, group:20, text:121, path:35） | 字体 `[Arial, Consolas]`；`rot_nonzero=1`、`grad=14`、`shadow=29` |
| `f97e0237dd04` | `Two-column motion study` | `complete` | `670×740`, `7.0s` | 29 层（rect:7, path:18, group:4） | 无文字层；`rot_nonzero=0`、`grad=0`、`shadow=0`、`filter=0`（纯图形结构） |
| `40a08a2e73f7` / `6d5e6b68e763` / `d59e426f383c` / `f8eee23e28cc` | 4 个 pilot/study 任务 | `draft` | — | 无 `rebuild/` | 仅含 `input.bin`、`source.mp4`、`media.json`、`job.json`、`thumbnail.jpg` |

---

## 3. 产物结构与当前 `HyperFramesEngine` 的兼容性比对

### 3.1 导出物格式实证澄清（Generated vs Authored）

`D:\Projects\MotionClone\app\reconstruction.py:15-17` 与 `D:\Projects\MotionClone\docs\AGENT-WORKFLOW.md:29` 提及两类结构：
- **手写格式（Authored）**：`scene-*.js`、`scene-*.css`、`tokens.css`、`shared.js`、`timeline.js` 等（仅作为兼容打包白名单存在；本地 `data/*/rebuild/` 中**没有任何样本使用该格式**）。
- **AI 重建实际导出格式（Generated，6/6 样本一致）**：由 `app/rebuild_author.py:158-205` 生成，目录结构固定为：
  - `index.html`（固定模板、`Agbalumo` `@font-face`、内联 `<div id="root" data-composition-id="rebuilt" ...>`）
  - `project.json`（完整 `SceneProject` 数据 + `width`、`height`、`duration`）
  - `project.js`（`window.project = ...;` 用于 `file://` 无服务器预览）
  - `renderer.js`（逐帧插值运行时，`window.drawFrame = draw`，用单个 `gsap.timeline({paused:true}).to(clock, {t: duration, ease:'none', onUpdate: () => draw(clock.t)})` 驱动）
  - `sync-project.cjs`（修改 `project.json` 后同步生成 `project.js`）
  - `package.json`（固定 `"hyperframes": "0.8.33"`）、`manifest.json`、`README.md`、`assets/Agbalumo-Regular.ttf`（可选 `assets/audio.m4a`）、`vendor/gsap.min.js`
  - **注意**：`rebuild/` 目录下未写入 `hyperframes.json`（该文件仅见于 `faithful` 模式 `app/hyperframes.py:55`）。

### 3.2 与 `X-SuperPlay-ContentOps` 主链逐项兼容性比对

| 对比维度 | MotionClone 导出物 (`rebuild/`) | ContentOps 主链 (`scripts/render_hyperframes.py` / `config/`) | 兼容判定与具体冲突 |
|---|---|---|---|
| **HyperFrames 版本与契约** | `hyperframes@0.8.33`；`data-composition-id="rebuilt"`，`window.__timelines["rebuilt"]`；全画布靠单 `clock.t` 线性插值重绘 DOM，无 `class="clip"` 分轨标签 | `hyperframes@0.9.104`（本机缓存于 `D:\Caches\npm-cache\_npx\702923228c2ce1e6\node_modules\hyperframes\package.json`、`runtime/skill-registry.json:22`）；模板 `templates/video/{tech-demo-pip,insight-cards}/index.html` 使用 `data-composition-id="main"`、`section.clip[data-start][data-duration][data-track-index]` 与 `window.__timelines["main"]` | **不兼容，需适配层转译**；不能直接把 `0.8.33` 产物喂给 `render_hyperframes.py` |
| **引擎路由与模板锁定** | 独立导出工程目录，自包含 `renderer.js` + `project.json` | `AGENTS.md` §1.5 & Phase 2 + `src/contentops/media/engine_router.py`：必须通过 `EngineRouter` 与 `scripts/render_hyperframes.py` 消费锁定模板（`tech-demo-pip` / `insight-cards`）及 `contentops.audio-first-timeline/v1` | **不可绕过**；不允许编码代理手写自由 CSS 或脱离模板体系直接渲染 |
| **CSS / 动效门禁 (`FORBIDDEN_CSS_*`)** | `app/rebuild_author.py:14-18` 允许 `background`、`backgroundImage`、`boxShadow`、`textShadow`、`filter` 及 `Pose.rotation`。实测样本中大量出现 `linear-gradient`（最高 135 处）、`boxShadow`/`textShadow`（最高 37 处）、`filter`（4 处）与非零 `rotation`（`54d40a9129da` 达 47 处） | `scripts/render_hyperframes.py:70-96, 737-749`：`FORBIDDEN_CSS_TOKENS` 与 `FORBIDDEN_CSS_PATTERNS` 严格拦截 `linear-gradient`、`radial-gradient`、`box-shadow`、`text-shadow`、`backdrop-filter`、`filter: blur(...)`、`filter: drop-shadow(...)`、`rotate(`、`--*blur*`、`-webkit-text-stroke` 及 `bounce`/`shake`/`flash` | **高概率触发门禁 / 违反品牌约束**；需注意 `MotionClone` 将样式存为 `project.json` 中的 camelCase（`boxShadow` 等）并由 `renderer.js` 运行时写入 `el.style`，导入适配器必须在进入 HTML/CSS 模板前主动清洗 |
| **Design Tokens 与画布安全区** | 画布随参考视频变化（实测 `720×1280`、`1280×566`、`1280×580`、`670×740`），背景常为 `#101923` 甚至渐变；字体仅支持 `Arial`、`Georgia`、`Consolas`、`Agbalumo`（`app/rebuild_author.py:116, 179`） | `config/design_tokens.json` & `config/accounts/*.json`：固定 `1080×1920 @ 30fps`；`restrained_budget`（1 背景色 / 1 主字体 / 1 强调色）；`x-superplay-1024`（`#F4F2ED`/`#FFFFFF`/`#18181B`/`#087FA6`/`#C84D42`）与 `x-superplay-future-intelligence`（`#E9EDEF`/`#F9FBFA`/`#18181B`/`#157F8B`/`#BD5149`）；抖音安全区（top `120px`, left `64px`, right `160px`, bottom `360px`）；字体 `msyh.ttc` + `consola.ttf` | **必须重排版与 Token 映射**：且 `group` 子图层坐标相对父组初始框（`renderer.js:200-201`），仅整体缩放会导致偏移与底部字幕区遮挡 |
| **音频与 `word_timestamps.json`** | `project.json` 的 `start`/`end` 与 `frames[].t` 为硬编码绝对秒数；音频直接保留原片 `assets/audio.m4a` | `scripts/render_hyperframes.py:402-600, 1044-1124`：Audio-First 管线要求以 MiniMax `word_timestamps.json`（`align_keyword_ms` / `align_phrase_window_ms`）驱动 beat/PiP/要点逐词显隐与 `<=14` 字底部高亮字幕，再经 FFmpeg 两遍 `-14 LUFS` 响度均衡 + 4–6 dB BGM 闪避 + 程序化 SFX 混音 | **必须剥离原声并重绑定时间轴**（见 3.3 分析） |

### 3.3 接入障碍与“静态时长 → `word_timestamps.json` 动态参数化”可行性

1. **直接触发/冲突的门禁与规则清单**：
   - **样式层冲突**：`linear-gradient`、`radial-gradient`、`boxShadow`、`textShadow`、`filter`（`blur`/`drop-shadow`）、非零 `rotation` 均违反 `scripts/render_hyperframes.py:70-96` 与账号 DNA `brand.forbidden_effects`。
   - **色板与字体校验冲突**：`validate_timeline`（`scripts/render_hyperframes.py:650-657`）强制 `meta.palette` 必须与 `config/accounts/<slug>.json#brand.palette` 逐键精确一致；MotionClone 的 `#101923` 深色背景与 `Arial`/`Agbalumo` 字体无法直接通过账号视觉规范。
   - **节奏与安全区冲突**：`validate_timeline`（`scripts/render_hyperframes.py:720-734`）要求首 3 秒（`OPENING_HOOK_WINDOW_MS = 3000`）内必须有视觉变化，且任意静止间隔不得超过 `6000ms`（推荐 3–5s）；MotionClone 局部静态长保持镜头（如 `f97e0237dd04` 7 秒里仅约 1 秒有效动作）直接不满足节奏门禁。
   - **证据边界冲突**：`AGENTS.md` §1.2/1.3 与账号 DNA 规定生成动效不得冒充真实实测证据；导入产物必须显式标记 `generated: true` / `evidence_capable: false`。
2. **改造成绑定 MiniMax `word_timestamps.json` 动态参数化模板的可行性**：
   - **结论：完全可行，但前提是将“绝对秒数关键帧”拆分为“阶段锚点（Phase-Anchored Retiming）”**。
   - **原因与机制**：MotionClone 的 `project.json` 结构极其规整（`Layer.start` / `Layer.end` / `frames[].t` 均为显式浮点数，`renderer.js:197-202` 仅做分段线性插值）。导入适配器可对动效做 3 段式归一化拆解：
     - `enter`（入场阶段，通常原片前 `0.2s–0.4s`，导入后锁定为 ContentOps 规范的 `0.2s–0.3s` 速率）；
     - `hold / stage_steps`（中间停留或依次亮起的关键状态节点，绑定 `trigger_keyword` 数组）；
     - `exit`（退场阶段，绑定结束词或下一个 beat 边界）。
   - 渲染时由 `scripts/render_hyperframes.py` 先用 `align_keyword_ms()` / `align_phrase_window_ms()` 从 `word_timestamps.json` 算出真实 `[start_ms, end_ms]` 与各要点 `reveal_at_ms`，再将参数化模板的相对时间锚点实时展开为适配当前口播语速的绝对关键帧时间。

---

## 4. 三选一架构建议（基于实证）

### 方案对比矩阵

| 维度 | 方案 A：完全外部工具 + 模板包导入适配器（**推荐**） | 方案 B：本地子进程 / HTTP 桥接调用 | 方案 C：完全放弃接入 |
|---|---|---|---|
| **合规与版权风险** | **最低**：零源码合并，不触碰 MotionClone 无开源协议红线；人工仅导入脱敏且清洗后的结构化动效资产 | **高**：把无全局开源协议的工具纳入主仓自动化运行依赖 | 零风险，但损失已验证的图解重建能力 |
| **运行时与版本隔离** | **完全隔离**：MotionClone 保留 `0.8.33` 自用；主仓继续以 `0.9.104` + `EngineRouter` 统一渲染 `final.mp4` | **耦合风险高**：需并存 `0.8.33` 与 `0.9.104` 两套 Node 运行时与 Chromium 进程管理 | 无耦合 |
| **主仓工程门禁冲击** | **零冲突**：适配器纯 Python 读写 JSON/CSS，不直接执行外部进程（满足 `scripts/check_subprocess_policy.py`）；输出经 `validate_composition_html` 与 `hyperframes lint/check` 校验 | **高风险**：MotionClone `app/process.py` 直接调用 `subprocess.Popen`，且 `server.py` 依赖全局锁、CSRF Token 与本机 Codex/ChatGPT 交互登录；单任务分析+渲染耗时百秒级（`24725cc7d7a4` 实测分析 96.15s + 渲染 18.4s），极易触发超时或账号配额中断 | 无冲击 |
| **证据与质量门禁** | **可控**：导入时可强制剔除原声/原帧、映射 `brand.palette`、绑定 `word_timestamps.json`、落盘 `VISUAL_SUPPORT` 溯源回执 | 难以把原始参考窗口采样质量（如前 3 秒空场）纳入前置人工筛选 | — |

### 4.1 最终决策：**采纳方案 A（完全外部工具 + 模板包导入适配器）**

**实证依据总结**：
1. MotionClone 在本地已安装完整且通过实测证明能输出干净、轻量的纯矢量/文字可编辑工程（如 `f97e0237dd04` 仅 29 层无文本/无源帧、SSIM 0.97–0.99），因此**不应直接放弃（排除方案 C）**。
2. MotionClone 没有无项目许可（无 `LICENSE`）、没有无头参考视频重建 CLI、强制依赖本机 ChatGPT/Codex 登录与随机 CSRF Token、且其运行时（HyperFrames `0.8.33` + `subprocess.Popen` + Windows 偶发 `EPERM`）与主仓 `0.9.104`、`EngineRouter`、`check_subprocess_policy.py` 存在结构性冲突，因此**禁止做代码合并或子进程/HTTP 桥接（排除方案 B）**。
3. **方案 A 的最小落地契约**（供后续立项时参考，本阶段未做任何代码改动）：
   - **外部生产侧（MotionClone）**：人工/操作者在 `D:\Projects\MotionClone` 内完成 4–8 秒单机制参考窗口重建与 G1/G2 核验，导出 `hyperframes-rebuilt.zip`（或 `rebuild/` 目录）。
   - **主仓导入侧（拟建 `scripts/import_motionclone_pack.py`）**：
     1. **安全与权限闸门**：校验不存在 `<video>`/`<canvas>`/大图/外链音频，剥离 `assets/audio.m4a` 与 `Agbalumo` 字体引用；
     2. **样式与色板清洗**：剥离或降级 `linear-gradient`/`radial-gradient`/`boxShadow`/`textShadow`/`filter`/`rotation!=0`，将十六进制颜色自动映射为账号 DNA `brand.palette`（`base`/`surface`/`ink`/`muted`/`accent`/`problem`），字体替换为 `ContentOpsSans` / `ContentOpsMono`；
     3. **画布与安全区重排**：依据 `config/design_tokens.json#safe_zones.douyin` 将原画布（如 `720×1280` 或横版 `1280×566`）中的顶层图层与 `group` 坐标严格分离缩放并重排至 `1080×1920` 主舞台，避开底部 `360px` 字幕区与右侧 `160px` 控件区；
     4. **动态参数化与词级同步**：把硬编码文本抽离为模板 `slots`，把时间轴拆解为 `enter` / `stage_anchors` / `exit` 阶段锚点，接入 `scripts/render_hyperframes.py` 的 `word_timestamps.json` 对齐管线；
     5. **引擎登记与溯源落盘**：作为可复用的参数化视觉模块/子模板接入 `templates/video/` 与 `EngineRouter`（`hyperframes` 引擎），强制写入 `generated: true`、`evidence_capable: false`、`use: VISUAL_SUPPORT` 回执，接受 `validate_composition_html`、`hyperframes lint/check` 与 Founder `human-review.json` 门禁。
