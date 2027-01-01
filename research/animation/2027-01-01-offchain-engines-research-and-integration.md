---
status: experiment
canonical: false
issue: "#550"
date: 2027-01-01
---

# 主链外引擎调研与接入提案（2027-01-01）

> **状态**：调研完成；本会话**未运行任何引擎、未渲染、未改代码**（运行行为一律 `NOT_RUN`）。
> **主链基准**：ADR-026（`docs/adr/ADR-026-hyperframes-remotion-master-line.md`，Accepted — Owner directive 2026-12-31；分支 `feat/video-chain-v2-consolidation` / PR #572）。HyperFrames `0.10.84` 是唯一整集时间轴与最终渲染器；Remotion `4.0.551` 只作模板源（Native 翻译）；字幕与时钟唯一归属 MiniMax 订阅 TTS `speech-2.8-turbo` + ASR `asr-1.0` 词级时间戳 → HyperFrames captions track；Easel 退出渲染、只留 loopback workbench（ADR-028）。
> **本轮 Owner 决定（2027-01-01）**：非主链引擎先「断开生产路由、保留代码」；本轮先交付调研报告 + 接入提案。工作分支 `research/550-offchain-engine-reintegration`（从 PR #572 分支拉出）。
> **调研范围（主链之外）**：Manim 0.22.1、Motion Canvas 3.17.2、Huashu Art Motion 1.3.2、Huashu Motion 0.3.1、Easel 0.3.0 / 0.2.1、Pillow + FFmpeg；另列主链内的 Remotion 模板源作对照。
> **证据等级**：`[VERIFIED_OFFICIAL]` = 本会话 GitHub REST API / raw README / 官方文档（2027-01-01）；`[FETCHED]` = 本会话 WebFetch 打开的第三方文章；`[SEARCH_SNIPPET]` = WebSearch 摘要（未逐篇打开原文）；`NOT_RUN` = 未执行。
> **2027-01-01 实现回流更新**：本文档初稿写于调研子会话（当时分支名 `research/550-offchain-engine-reintegration`、未改代码/未渲染）；随后 Owner 指令接入，实际实现已在分支 `feat/574-master-chain-capability`（Spec #574、ADR-029）完成并跑了本机真实 `hyperframes check` 与零付费 E2E 出片冒烟（测量值见 `../v2-master-chain-capability-smoke-2027-01-01.md`）。下文标注「本轮不执行 / NOT_RUN」的表述均为调研子会话当时的状态；其中 L-B/L-C/L-A（部分）已落地，L-D 外部引擎离线预渲通道仍未实现。

## 0. 一页结论

1. **主链与主链外引擎在代码上已经互不相调**：`src/contentops/workflow/video_v2_compose.py`、`scripts/render_video_v2.py`、`src/contentops/media/hyperframes_render.py`、`src/contentops/media/hf_scene_templates.py` 里没有 Manim / Motion Canvas / Huashu / Easel 的任何调用；只出现「不调用 `remotion render`」「Remotion 模板是来源」这类注释。主链外引擎仍留在 legacy M5 clip 路径（`animation_backend.py` / `m5_motion_stage.py` / `animation_render.py` 等，见 §7）。
2. **接入原则沿用 ADR-026 D3**：**吸收「数值、词汇、数据结构、检查算法」，不吸收「时钟、运行时、第二套渲染器」**。优先级：配方/模板（`hf_scene_templates.py`）→ 场景计划词汇（`plan_scenes`）→ 我们自己的 QC 算法（ffmpeg/Pillow 帧差）→ 最后手段才是「预渲染 2–8 s 静音片段 = Media 资产」（`<video muted class="clip">`，必须 `generated=true`、`evidence_capable=false`、带 SHA-256 回执）。
3. **最高性价比的接入不需要新运行时**：
   - **Huashu Art Motion + Huashu Motion**：导演原则、镜头词汇、六种坏味道、`qa.py`/`om qa` 的检查算法（单帧闪现、死气段、硬切、快速运动帧占比、空白中段、蓝紫底）→ 场景计划提示词 + 我们自己的 QC（正对 #550 的「翻页感 / AI 味」投诉）。
   - **Easel `video-production` 的质量门算法思路**（重复卡片、转场像素变化阈值、场景时长/间隙、布局边距、音频电平、同步偏移）→ 自写 QC 重写，不复制源码；Easel 本身只作 workbench。
   - **Manim**：数学揭示语法（`Write` / `Create` / `TransformMatchingTex` / `ValueTracker` + `always_redraw` / `Axes.plot`）→ SVG + GSAP 配方；**Motion Canvas**：生成器节拍栅格（`all/chain/sequence/waitUntil`）与信号插值 → GSAP offset / 信号映射。两者的编辑器或 venv 渲染器都不进主链。
   - **FFmpeg**：two-pass `loudnorm`（`I=-14:TP=-1.5:LRA=11`）、`asplit` + `sidechaincompress` + `amix normalize=0` 的 BGM ducking、`yuv420p` + `+faststart`、`ffprobe/volumedetect/silencedetect` 验证 → 直接补齐 #550 暴露的响度 −21.1 LUFS 不达标与交付规格问题。**Pillow**：Pillow 12+ `ImageText.Text` / `textbbox` 量测规则 → 静态帧与 QC 文本安全区检查。
4. **不再接回**：Manim / Motion Canvas / Huashu 的运行时与渲染子进程不进主链；Motion Canvas 没有官方 headless，不要造 headless；Easel 的发布自动化、agent 运行时、技能实现不接回；Huashu 的角色形象与示例素材（非 MIT）不引入。
5. **版本提醒**：Huashu Motion 上游最新 v0.6.1（2026-11-23），本仓 pin 0.3.1；Easel 上游 v0.3.0（2026-10-12）与 pin 一致；Manim 上游 v0.22.1（2026-10-27）与 pin 一致，另有 0.30.0a1 预发布（未在 GitHub API 复核）；Motion Canvas 最新 v3.17.2（2024-12-14），仓库自 2026-07-02 后无推送。

## 1. 主链基准与「主链外」清单

- **主链（ADR-026）**：
  - 唯一整集时间轴与最终渲染：HyperFrames `0.10.84`（`extensions/hyperframes-composer/`、`runtime/hyperframes.lock.json`、`src/contentops/media/hyperframes_runtime.py`、`hyperframes_render.py`、`scripts/hyperframes_render.py`）。
  - 主链编排：`src/contentops/workflow/video_v2_compose.py`（`plan_scenes` / `build_composition` / `compose_project_v2`）+ `scripts/render_video_v2.py`；字幕数据 `src/contentops/media/caption_track.py`；模板翻译 `hf_scene_templates.py`。
  - 视觉模板来源：Remotion `4.0.551`（`extensions/animation-remotion/src/`，只作源码配方，不调用 `remotion render`）。
  - 素材运行时：HyperFrames `0.10.84`（`runtime/media-use-runtime-baseline.json` 已统一到 0.10.84）。
  - 时钟：MiniMax 订阅 TTS + ASR 词级时间戳。
  - Easel v0.3.0：只作原生 loopback workbench（`scripts/easel_workbench.py`，ADR-028），不作渲染器。
- **主链外（本次调研对象）**：Manim 0.22.1、Motion Canvas 3.17.2、Huashu Art Motion 1.3.2、Huashu Motion 0.3.1、Easel v0.3.0 / v0.2.1（渲染角色）、Pillow + FFmpeg（独立复核 / 离线回退）。
- **判别口径**：能在 `video_v2_compose.py` / `render_video_v2.py` / `hyperframes_render.py` 路径内被调用的才是主链。逐文件 grep 结论：主链文件只引用 Remotion 模板来源的注释与 `remotion render` 的否定说明，没有任何主链外引擎调用。

## 2. GitHub 仓库事实（2027-01-01，`[VERIFIED_OFFICIAL]`）

| 引擎 | 仓库 | ★ | License | 最近 push | 最新正式 release | 本仓 pin（本分支） | 备注 |
|---|---|---:|---|---|---|---|---|
| Manim (Community Edition) | `ManimCommunity/manim` | 45,267 | MIT（3blue1brown LLC + Manim Community Developers 双版权） | 2026-12-30 | v0.22.1（2026-10-27） | `0.22.1`（`runtime/manim.lock.json`） | README 声明 CE 是从 3b1b/manim fork 并推荐社区版；另有预发布 0.30.0a1（第三方追踪站，未在 GitHub API 复核）；第三方文章称项目处于大重构期、新功能贡献暂停 |
| Motion Canvas | `motion-canvas/motion-canvas` | 21,859 | MIT | 2026-07-02 | v3.17.2（2024-12-14） | `3.17.2`（`runtime/motion-canvas.lock.json`） | 仓库 README：TypeScript 生成器动画库 + 编辑器实时预览；无 CLI 渲染说明；社区有 headless fork Revideo（未接入） |
| Huashu Art Motion | `alchaincyf/huashu-art-motion` | 9,355 | MIT（有 carve-out） | 2026-12-27 | v1.3.2（2026-12-11） | 宿主共享 skill 1.3.2（`~/.agents/skills/huashu-art-motion`，本仓 `.runtime/huashu-art-motion` 未装） | MIT carve-out：Arphic 笔画数据、OFL 字体、花叔卡通形象与 Clawd 演示素材不在 MIT 内 |
| Huashu Motion | `alchaincyf/huashu-motion` | 3,974 | MIT（有 carve-out） | 2026-12-10 | v0.6.1（2026-11-23） | `0.3.1`（`runtime/huashu-motion.lock.json`） | 上游 0.6.1 领先 pin；"豆子花叔"角色不在 MIT 内 |
| Easel | `ZJU-REAL/Easel` | 5,700 | Apache-2.0 | 2026-12-21 | v0.3.0（2026-10-12） | `v0.3.0` `bb3c8ff`（`runtime/easel-pins.json`；v0.2.1 为 rollback） | 113 skills；内置 AGPL `gzh-design` 不复制；v0.2.1 本机无树 |
| Pillow | `python-pillow/Pillow` | 14,172 | HPND（GitHub API 显示 `NOASSERTION`） | 2026-12-31 | 12.x（12/12.2） | `requirements.txt`（未 pin 版本） | 12.2 新增 `ImageText.Text`；`textsize()` 在 Pillow 10 已移除 |
| FFmpeg | `FFmpeg/FFmpeg` | 71,355 | LGPL/GPL（取决于构建配置；GitHub API 显示 `NOASSERTION`） | 2026-12-31 | 系统 FFmpeg（#550 记录 12.3.0） | 系统二进制 | 需含 libass/libfreetype 的完整构建；`ffmpeg -filters` 自检 |
| （主链内对照）HyperFrames | `heygen-com/hyperframes` | 117,557 | Apache-2.0 | 2026-12-31 | —（本仓 pin 0.10.84） | 0.10.84 | 主链唯一成片渲染器 |
| （主链内对照）Remotion | `remotion-dev/remotion` | 82,743 | 自定义（Remotion License；GitHub `NOASSERTION`） | 2026-12-31 | —（本仓 pin 4.0.551） | 4.0.551 | 主链只作模板源 |

## 3. 统一接入机制（四层，不新增并行渲染器）

| 层 | 做什么 | 仓库落点 | 允许的主链外能力 | 禁止 |
|---|---|---|---|---|
| **L-A 配方 / 模板** | 把引擎的动效语法翻成 HyperFrames HTML + GSAP 子合成或模板 | `src/contentops/media/hf_scene_templates.py`（现有 `TitleCard` / `AnnotationCard` / `callout_overlay` 等）；`extensions/animation-remotion/src/` 作对照 | 纯数学/几何/时间函数；无运行时、无 DOM 测量的配方 | 运行时组件、编辑器、实时播放器 |
| **L-B 场景词汇** | 镜头类型、节拍栅格、动作词表、坏味道清单进 scene plan 与提示词 | `video_v2_compose.plan_scenes`、`caption_track.py`、scene-plan JSON 词汇 | 词汇、参数表、数据结构、打分/分页算法 | 第二套字幕/时间源 |
| **L-C QC 算法** | 用 ffmpeg / Pillow 抽帧、帧差、像素统计实现检查 | `src/contentops/workflow/m5_visual_qc_stage.py`、`scripts/qc_visual.py`、`scripts/qc_video.py` | 阈值与算法思路（自写实现，不复制源码） | 照搬上游源码 / 引入上游依赖 |
| **L-D Media 边缘通道（最后手段）** | 预渲染 2–8 s 静音片段作为 `<video muted class="clip">` 进入 HyperFrames 时间线 | `generated_clip` / M45 manifest / `assets/generated/<group>/` | 仅当 L-A 翻译成本过高且该镜头值得；必须 `generated=true`、`evidence_capable=false`、`source_kind=vector_animation`、带 SHA-256 回执 | 把引擎 CLI/子进程接进 `video_v2_compose` 或 `hyperframes_render`；第二套时钟；第二套字幕烧录 |

## 4. 分引擎调研与接入提案

### 4.1 Manim 0.22.1（公式 / 推导专项）

**GitHub / 官方事实** `[VERIFIED_OFFICIAL]`
- 仓库 `ManimCommunity/manim`：45,267★，MIT（3blue1brown LLC + Community Developers 双版权），Python，2026-12-30 有推送；最新正式 release v0.22.1（2026-10-27）。
- README：社区版从 3b1b/manim fork 而来并被推荐；官方文档 `manim.community`；安装依赖需按 OS 文档安装（Cairo/Pango/FFmpeg，LaTeX 可选）；支持 Docker 镜像与在线 Jupyter。
- 本仓：`scripts/manim_render.py` + `scripts/manim_scenes.py`，7 个 Pango 模板（`math_formula_reveal`、`attention_matrix_flow`、`formula_derivation`、`formula_focus`、`cycle_graph`、`algorithm_diagram`、`math_graph`），`runtime/manim.lock.json` pin 0.22.1；MathTex/LaTeX 在本机（管理员权限）会卡住，保持 `NOT USED`（Pango Text only）。
- **本分支的 lock 仍写旧 venv 路径**（`D:/AI-Outputs/.../_tmp/manim-venv`）；`D:/Toolchains/manim/0.22.1` 已存在于本机，PR #559 分支已把 lock 改到那里。若走 L-D Media 通道，需先修 lock。

**官方与社区最佳实践** `[VERIFIED_OFFICIAL]` + `[SEARCH_SNIPPET]`
- **3b1b 官方 `3b1b/videos` 仓库的 `CLAUDE.md`** `[VERIFIED_OFFICIAL]`：场景文件以 `from manim_imports_ext import *` 开头；多数场景继承 `InteractiveScene` / `Scene`；方程用 `Tex()`（`MathTex()` 属于 ManimCE，二者 API 不通用）；交互调试 `manimgl <file> <scene> -se <line>` 与 `checkpoint_paste()`；布局用 `.arrange()` / `.next_to()` / `.move_to()` 而不是手算坐标；`LaggedStart(..., lag_ratio=...)` 做错落节奏；静态元素 `self.add()`，动画用 `self.play()` / `self.wait()`；4K30 配置在 `custom_config.yml`。
- 社区教程（`[SEARCH_SNIPPET]`，未逐篇打开）：核心是**连续性**（`Transform` / `TransformMatchingTex` 变一个项而不是切图）、一屏一个想法、颜色语义固定、公式逐项变化；`always_redraw` 生成的对象不能直接 animate，`run_time` 应绑定 `ValueTracker.duration`；竖屏需显式设置 `pixel_width/height` 与 `frame_width/height`；`-pql` 草稿、`-qh` 成片、`-s` 只渲染最后一帧查布局；`-ql` 初稿再 `-qh`；Claude/Manim 组合的常见问题是对象出画、标签重叠。
- 2026 年出现多个 Manim agent skill（如 `adithya-s-k/manim_skill` 约 1.2k★，MIT），以及「3b1b 风格可以用 SVG/HTML/GSAP 复刻」的替代路线（Subclip「Manim Composer」自述无 Manim 运行环境、用 SVG+HTML+GSAP 重建）——这支持我们的 Native 翻译路线。
- **B 站 / 知乎一手教程未检索到直接条目**（搜索引擎未收录 B 站列表页）；中文资料集中在博客、掘金、博客园。

**接入主链提案**
1. **L-A 配方（首选）**：把 `Write`（笔画描出）→ SVG `stroke-dashoffset`；`Create`（描边）→ 同上；`TransformMatchingTex` / `Transform`（公式变形）→ 两个 SVG/HTML 文本层的 `opacity`/`x`/`scale` 对齐 + 换字；`ValueTracker` + `always_redraw` → GSAP `onUpdate` 写 `textContent` / SVG 属性；`Axes` / `NumberPlane` / `plot` → SVG path 生成 + `stroke-dashoffset`；`Brace` / `SurroundingRectangle` / `Circumscribe` → HTML/SVG 覆盖层；`LaggedStart` → GSAP stagger。落点 `hf_scene_templates.py` 新增 `formula_reveal` / `derivation` / `axes_plot` 模板，source 注释标明「配方来自 Manim 0.22.1 语义，自写实现」。
2. **L-B 场景词汇**：`math` / `attention` / `derivation` 镜头的 `animation_type` 与 scene-plan 参数（`formula_changes[]`、`axis_range`、`highlight_terms[]`）进 `plan_scenes`。
3. **L-D Media（兜底，可选）**：若某个变换（复杂 `TransformMatchingTex`）转 SVG 成本过高，可用现有 `manim_render.py` 离线渲 2–8 s 静音片段，走 `generated_clip` 登记为媒体资产，再嵌入 HyperFrames `<video muted class="clip">`；必须标 `generated=true`、`evidence_capable=false`、`source_kind=vector_animation`，并带回执。**不得在 `video_v2_compose` 内调用 `manim render`**。
4. **不接入**：Manim venv 与 `manim render` 子进程不进主链；MathTex/LaTeX 不进主链；#550 列为待修的 `set_stroke` 糊字、`formula_focus` 裁切/重叠、4.5 s 高亮发糊、时长溢出未修前，不启用对应模板。

**优先级 / 成本 / 风险**：P1；L-A 中等成本（模板 + 测试），L-D 低成本（已有脚本，需修 lock）；风险：LaTeX/系统权限、字体与布局需自行对齐、Manim 处于重构期不追新。

### 4.2 Motion Canvas 3.17.2（编辑器图解专项）

**GitHub / 官方事实** `[VERIFIED_OFFICIAL]`
- 仓库 `motion-canvas/motion-canvas`：21,859★，MIT，TypeScript，2026-07-02 后无推送；最新 release v3.17.2（2024-12-14）；主页 `motioncanvas.io`。
- README：TypeScript 生成器动画库 + 编辑器实时预览；包 `core` / `2d` / `vite-plugin` / `player`；**未描述 CLI 渲染**（渲染依赖编辑器 websocket；官方文档 `motioncanvas.io/docs`）。本仓 `extensions/motion-canvas/` + `scripts/motion_canvas_adapter.py`（`--import-editor-export`，`EDITOR_EXPORT_REQUIRED`）。

**官方与社区最佳实践** `[SEARCH_SNIPPET]` + `[FETCHED]`（playbook 抓取 403）
- 官方文档（中文镜像 `min.net.cn/zh-Hans/docs`）：`npm init @motion-canvas@latest` → `npm start`（编辑器 localhost:9000）；`yield*` 生成器时间轴；流程控制 `all()` / `chain()` / `sequence()` / `delay()` / `loop()`；`waitUntil()` 时间事件对齐配音；`createSignal` + `createRef` 状态插值；`Layout` 做 Flexbox 排版；`Code` 组件支持逐行高亮/选区；确定性要求（不用 `Math.random` / `setTimeout`）；单音频轨；逐帧 PNG → ffmpeg；导出竖屏需先定分辨率。
- AI 辅助 playbook（`claudecodehq.com`，未打开原文）：场景按口播词命名、`waitUntil()` 做旁白同步、边调边渲局部区间、先用固定分辨率再动画；有 skill 声称 `npx motion-canvas render --scene=...`（与官方「无 CLI 渲染」矛盾，`[UNVERIFIED]`，不要采信）。
- 中文社区（腾讯云开发者文章、开源示例 `template-method-mc`）：Motion Canvas + Whisper 时间戳做语义驱动同步、组件复用/版本管理；作者自述 B 站有系列教程；缺点是学习曲线、生态小、音频同步需手调。
- 2026 年对比文章指出 Motion Canvas 基本休眠（稳定版停在 2024-12，提交极少），headless 需求应看 Revideo 而不是自己造。

**接入主链提案**
1. **L-B 场景词汇（主要）**：吸收 `all/chain/sequence/loop/waitUntil` 的**节拍栅格**与 `createSignal` 的显式区间语义 → 映射为 `plan_scenes` 的 `beat_grid` 与 GSAP `position` 参数；`waitUntil` 语义可对齐 `caption_track` 的词级时间锚点。
2. **L-A 配方**：2D Canvas / SVG 程序化图形（节点图、状态机、几何构造）的画法 → HyperFrames SVG 或 `hf-seek` 驱动的 Canvas 配方；`Code` 组件的逐行高亮/选区语义 → 代码镜头配方（不引入其运行时）。
3. **L-D Media（可选）**：人工在编辑器导出 2–8 s 静音 MP4 后，用现有 `motion_canvas_adapter.py --import-editor-export` 导入并登记为生成资产；**不自动驱动编辑器**（用户提到「可用浏览器驱动编辑器导出」，这是可能的自动化方向，但依赖上游编辑器 websocket、版本已停更，列为 P2 试验，不在主链）。
4. **不接入**：编辑器运行时、Vite 插件、实时播放器；不伪造 headless CLI。

**优先级 / 成本 / 风险**：P2；L-B/L-A 低成本；若尝试浏览器驱动编辑器导出，成本高且脆弱，仅作独立试验。

### 4.3 Huashu Art Motion 1.3.2（整片交付 FAIL → 暂停整片，白板按单镜）

**GitHub / 官方事实** `[VERIFIED_OFFICIAL]`
- 仓库 `alchaincyf/huashu-art-motion`：9,355★，MIT（有 carve-out），JavaScript，2026-12-27 有推送；最新 release v1.3.2（2026-12-11）。
- README：36 种艺术风格、9 种解说语法、8 种可参数化片段、口播整片参考代码；53 个风格配方 / 53 个场景脚本；长卷穿越；`render.py --solo/--stills` 与 `--spec --out`；依赖 `uv` + `ffmpeg` + Playwright Chromium；渲染是 Playwright Chromium 逐帧 + ffmpeg。
- License carve-out：`spacex_wb/assets/strokes.js`（Arphic Public License）、字体（OFL）、花叔卡通形象与演示素材不在 MIT 内、Clawd 为 Anthropic 吉祥物（非官方 fan demo）、Met 作品 CC0。
- 质量门：`qa.py`（稳定/效率/动感/流畅/文字框检查）、`film_gate.py`（幻灯片式节奏 + 中段空白；快动作不足即红灯）、`deliver.py`（门 → 拷贝终稿 → 写交付说明）、`render.py --audit`、`clip_lint.py`、`stress_clip.py`、`regress_clips.py`、`storyboard_lint`。
- **本仓 #550 实测（写在交付报告里，本会话未重跑）**：1.3.2 与 1.2.0 输出字节相同；`deliver.py` 红灯（快速运动帧 0.000 < 0.035、68% 帧慢漂、硬切 2）；活跃 78.2%、最长近静止 1.6 s；无烧录字幕；每镜图标+一行字信息稀疏；17/17 适配器 EXECUTED、官方 `qa.py` 17/17 退出 0 但 `deliver.py` 仍红。

**官方与社区传播** `[SEARCH_SNIPPET]` + `[VERIFIED_OFFICIAL]`
- 官方站点 `huasheng.ai/skills/huashu-art-motion/`；作者账号：B 站「花叔v」、小红书「花叔」、YouTube @Alchain、X @AlchainHust。
- 代表案例（README/媒体）：《花叔闯进超级玛丽》65 s、《Clawd 博物馆奇妙夜》98 s 16 场景、《花叔穿越名画》2 分 08 秒 23 种画风；社区评测提到「竖屏白板风偏素」「动态文字被抖音安全区遮挡」（后者与本仓 Round 9 安全区问题同源）。
- 未检索到 B 站/小红书专门教程条目（搜索未收录），一手官方文档 + 社区评测为主。

**接入主链提案**
1. **L-B 场景词汇（高价值）**：导演五原则（看得清就不动；过渡缓、重音快；有来有回，不连续三镜推近；整片不能只有一种节拍；不动不等于好）、镜头词汇（停 / 缓推 / 拉远 / 横移 / 快推 / 砸入 / 切；快推与砸入只给重音）、每镜 2–6 s、屏上字 ≤8 字、文字主导镜头 ≤30%、相邻两镜换构图不换画风、画风锁/色板锁、六种坏味道（翻页 PPT、照搬示范、没有具体的物、死背景空画面、有真实素材却用代码画、一眼 AI 味含蓝紫底）→ 进 `plan_scenes` 规则与 scene-plan 提示词。
2. **L-C QC 算法（高价值，自写实现）**：快速运动帧占比 <0.035 红灯；中段 ≥0.3 s 空画面红灯；蓝紫底 >30% 红灯；`storyboard_lint` 的「最后一镜是字卡 / 连续三镜往里推 / 重音过多」→ 用 ffmpeg/Pillow 帧差重写进 `qc_visual.py` / `m5_visual_qc_stage.py`；不复制其源码。
3. **不接入**：Playwright `render.py` 渲染器、`ffmpeg -f concat` 成片链、`deliver.py` 门、整套运行时与技能代码。

**优先级 / 成本 / 风险**：P0（L-B + L-C）；成本低；风险低（纯参考与自写规则）。

### 4.4 Huashu Motion 0.3.1（GSAP 单镜试验通过 om qa，暂停作通用链路）

**GitHub / 官方事实** `[VERIFIED_OFFICIAL]`
- 仓库 `alchaincyf/huashu-motion`：3,974★，MIT（carve-out：豆子花叔角色不在 MIT），JavaScript，2026-12-10 有推送；上游最新 release **v0.6.1**（2026-11-23），本仓 pin **0.3.1**（`runtime/huashu-motion.lock.json`）。
- README：一支片子就是一个 `index.html`（GSAP / Canvas / Three.js / SVG，无视频生成模型）；`om` CLI：`om new/templates/grab/fork/studio/inbox/look/done/sound/music/voice/check/qa/still/doctor/render/share/export html/learn/undo/demo`；作曲模式（ABC 记谱、按小节对齐）；23 个音效、12 类配乐库、20 种运动语言、12 个模板、27 个字体；4 秒以上默认带 1.2 s「Made with huashu-motion」尾签（`data-om-signature="off"` 关闭）；依赖 Node 22+、Chrome/Chromium/Edge、FFmpeg；作者只验过 macOS。
- 质量门：`om check`（脚本、缺失资源、被禁动画模式、文字裁切/遮挡/低对比度）、`om qa`（单帧闪现、死气段、硬切、运动曲线；`--sheet` 联系表）；响度跳变 >6 dB 拒绝；cue 必须落在小节/拍线。

**社区最佳实践** `[FETCHED]`（掘金 60 s 发布片复盘）+ `[SEARCH_SNIPPET]`
- 掘金《用 huashu-motion 让 AI 拍了一支 60 秒发布片，我只点了两下》`[FETCHED]`：项目 `.nvmrc` pin Node 20 与需求 Node 22 冲突，用 `nvm exec 22` 包裹 `om`；`om check` 报 `font-not-shipped`（系统字体不能随片归档，渲染环境变化字形会变 → 归档最终 mp4，不要假设可逐字节重渲）；scaffold 里 `GSAP-LICENSE.html` 被 gitleaks 拦截（有 csrfKey/analytics token）→ 忽略该 html、保留 txt，不绕过 hook；mp4 不入 git（15 MB/次）；`om check` 0 error 不等于画面正确——用 18 张 `om still` 联表人工目检发现文字压波形、文字重叠、波形出右缘、便签盖标题 4 个缺陷；单帧闪现（36.4 s）源于先设 visible 再开始 fade，去掉先设 visible 的一行；静态 ≥1 s 警告需人工判断「无聊」与「阅读停顿」；先写节拍表再写代码（112 BPM，1 小节 = 2.143 s，28 小节 = 60.0 s，切点落小节线）；结尾延长记号（fermata）把 60.0 s 拉到 60.43 s 是时间 bug；`K:Dm` 转 E 自动降 B 的音阶坑；逐字 span 吞空格、对比度/下伸部碰撞；`om studio` 点选批注携带时间/场景/元素/源码行，依赖「画面是时间的纯函数 + `data-om-id`」两不变量；`om learn harvest` 沉淀可复用偏好规则；最终仍需人正常速度看/听。
- 其它实测（`[SEARCH_SNIPPET]`）：30 秒片 8 个浏览器实例约 1–2 分钟渲完；一次 22 秒片约 1.95 元（DeepSeek V4.1 Flash，缓存命中 99.4%）；同一产物三次渲染逐帧哈希一致（CSDN 实测），但 `om qa` 把官方模板判为「像幻灯片」且对「文字压柱」不报错；不生成真人/实拍；AI 听不了配乐只能看能量曲线和频谱；Windows/Linux 未由作者验证。
- **#550 Round 8 本仓实测**：重写 6 s 时间轴后 `om check` 0 error、`om qa` 退出 0（无 pops、无 ≥1 s 静止、0 硬切、motion/s `2.1 0.8 0.6 0.6 0.9 0.4`，mean 0.9、contrast 0.62）；仍是 6 s 无旁白静音单镜；末尾有尾签；缺 BT.709 primaries/transfer；未升级 0.6.1。

**接入主链提案**
1. **L-C QC 算法（高价值）**：`om qa` 的单帧闪现（相邻帧亮度/像素突变）、死气段（帧差低于阈值且 ≥1 s）、硬切（帧差峰值）、运动曲线（每秒运动量）→ 自写在 `qc_visual.py` / `m5_visual_qc_stage.py`；`om check` 的文字裁切/遮挡/低对比度 → 接入我们的抽帧目检/像素统计。
2. **L-A 配方**：GSAP 暂停时间线 + seek 驱动的写法、按小节/拍线排场景、`data-*` 标记批注目标（对将来 workbench 的「点选改帧」有借鉴，不引入其编辑器）→ 进 `hf_scene_templates.py` 与 `video_v2_compose` 的 scene timing；20 种运动语言/12 模板仅作映射参考。
3. **L-B 词汇**：画面是时间纯函数、裁剪/遮挡/对比度、节奏栅格进 scene-plan 规则。
4. **不接入**：`om render` / Chrome 逐帧渲染器、`om studio` 编辑器、`om` 音乐/音效库（如要使用须单独核 CC0/CC-BY 条款）、其运行时；pin 0.3.1 与上游 0.6.1 的差异不要顺手升级（升级需单独审）。

**优先级 / 成本 / 风险**：P1；QC/配方成本低；注意 MIT carve-out 与 Node/Chrome 依赖只在离线索取时存在。

### 4.5 Easel 0.3.0 / 0.2.1（退出渲染，只留 workbench）

**GitHub / 官方事实** `[VERIFIED_OFFICIAL]`
- 仓库 `ZJU-REAL/Easel`：5,700★，Apache-2.0，Python，2026-12-21 有推送；最新 release v0.3.0（2026-10-12）；本仓 pin 为 v0.3.0 `bb3c8ff`（`runtime/easel-pins.json`；v0.2.1 为 rollback，本机无树；`runtime/easel-runtime*.json`、`easel-engine-switch.json`、`easel.lock.json` 仍在）。
- 能力：浙大 REAL Lab + 北大 OpenDCAI Lab 的社媒内容工作台（OpenClaw 多代理）；五阶段（发现/策划/创作/发布/归因），113 skills（release note 写内置 114 个），10 平台；视频类 skill 依赖 FFmpeg、可选 `VIDEO_PROVIDER` / `VOICE_PROVIDER` / `MUSIC_PROVIDER`；`skills/openclaw/video-production/vendor/video-pipeline-sdk/` 为 MIT（第三方）；自带发布质量门禁、敏感/版权检查、账号画像记忆；`easel doctor/ping/web/chat/skill ...`。
- 本仓 #550 对 Easel 的实测（Round 8/9）：作者 ASS（58 px 黄字描边）PASS；`--workbench-runtime` 修 overlay 摘要后 VERIFIED 且输出与 pinned 路径逐字节相同；原生 BGM/SFX 混音管线 PASS；曲库素材 NOT_RUN；v0.2.1 树本机不存在（`NOT_RUN`，不要宣称退役）。

**社区反馈** `[SEARCH_SNIPPET]`
- 中文介绍文章强调「五层工作流 + 113 个可执行 skill + 账号画像六维 + 多平台发布 + 归因」；官方警告小红书自动发布可能触发验证/限流/风控，建议人工确认；第三方评测稀缺（inspirationworld.ai 明确「本站没有实际测试」）；Windows 全链路「持续完善中」；不要把未认证工作台暴露公网。

**接入主链提案**
1. **L-C QC 算法（自写重写）**：`video-production` 的质量门思路 —— `check_dup`（同一 `(slot, form, variant)` 全片重复即 FAIL；相邻转场相同即 FAIL）、`check_transitions`（切点 ±4 帧像素变化覆盖率 ≥6%）、`check_timeline`（场景 <0.8 s 或间隙 >0.6 s FAIL）、`check_layout`（默认 104 px 边距、未声明重叠 FAIL、单一焦点）、`check_frames`（variance/bright/color 断言）、`check_audio`（max ≥ −3 dB、mean ≥ −20 dB）、`check_sync`（|偏移| ≤ 15 ms）→ 用 ffmpeg/Pillow 重写进我们的 QC；阈值按账号 DNA / 平台调参，不照搬。
2. **L-B 参考**：五阶段工作流与「质量门 / 风险检查 / 多平台适配 checklist」的分类作为我们的流程矩阵参考（我们已有 platform adapters，不新增平台表）。
3. **不接入**：Easel 渲染（ADR-026 已退役；旧 M5 的 `assemble_easel.py` 迁移前仍在，但新项目不走）、Easel 的发布自动化与 agent 运行时、`skills/builtin/gzh-design`（AGPL，不得复制）；workbench 只按 ADR-028 用 `scripts/easel_workbench.py` 启原生 loopback UI。

**优先级 / 成本 / 风险**：P1（QC 算法）；成本低；风险：闸值需验证，勿直接写死。

### 4.6 Pillow + FFmpeg（独立复核 / 离线回退）

**事实** `[VERIFIED_OFFICIAL]`
- Pillow：`python-pillow/Pillow` 14,172★，HPND（GitHub 显示 `NOASSERTION`），本仓 `requirements.txt` 核心依赖、未 pin 版本；Pillow 12.x 新增 `ImageText.Text`；`textsize()` 在 Pillow 10 已移除。
- FFmpeg：`FFmpeg/FFmpeg` 71,355★，LGPL/GPL（构建配置决定），本仓使用系统二进制（#550 记录 12.3.0）；CI 安装 ffmpeg。
- #550 Round 9 修复：Pillow 12 轴名 bytes 解码 → 字重缺陷修复；1024 活跃比 36.2%→46.7%，`<hl>` 高亮像素与 HF 一致（差 <4%）；但整帧 MAD 与 HF 仍约 5.8，只作独立复核/回退。

**社区/官方最佳实践** `[SEARCH_SNIPPET]` + `[FETCHED]`
- **FFmpeg 交付管线**（`[FETCHED]` 掘金中文管线 + `[SEARCH_SNIPPET]` dev.to 英文 Shorts 管线）：
  - 两遍 `loudnorm`：`I=-14:TP=-1.5:LRA=11`，第一遍 `print_format=json`，第二遍回填 `measured_I/TP/LRA/thresh/offset` + `linear=true`；单遍明显差。
  - Ducking：`voice` 先 `asplit=2`，一路做 `sidechaincompress=threshold=0.03:ratio=8:attack=10:release=400`（中文管线阈值 `0.02:ratio=6:attack=50:release=300`），再 `amix=inputs=2:normalize=0`（默认归一化会抵消响度目标）；`sidechaincompress` 不会自动 duck，必须显式 asplit+amix。
  - 编码：`libx264 -preset slow -crf 19 -profile:v high -level 4.2 -pix_fmt yuv420p -r 30`，AAC 192k/48k，`-movflags +faststart`；`deband`/`-ar 48000` 注意 loudnorm 输出 192 kHz；`-c:a copy` 不能和 `-af loudnorm` 同用。
  - 转场/规格：concat `-c copy` 仅在同分辨率/fps/pix_fmt 时成立；`force_original_aspect_ratio=increase,crop=1080:1920`；抽帧验证用 `ffprobe` / `volumedetect` / `silencedetect=noise=-40dB:d=2`；字幕 ASS `MarginV` 避开平台 UI、`drawtext` 行宽约 ≤34 字符。
- **Pillow 文字量测**（`[SEARCH_SNIPPET]`）：
  - 量测与绘制参数必须一致（font/size/anchor/stroke_width/direction/language/features）；`textbbox()` 相对 anchor，可能为负；用探针 1×1 图先量后建画布；canvas = `(right-left)+2*pad`，绘制在 `(pad-left, pad-top)`；居中 `x=(W-(r-l))//2-l`，再断言 ±1 px。
  - `getlength()` 在 Raqm 下有 1/64 px 精度、BASIC 为整数；kerning 存在（整行量测）；
  - 变量字体：`get_variation_axes()` → `set_variation_by_axes([...])` 按顺序；`set_variation_by_name()` 与 `set_variation_by_axes()` 同对象会静默失败，用新 font 实例；改轴后重新量测；`getmetrics()` 算行高；无自动换行；字体文件随片、记录版本；
  - Pillow 12+ 优先 `ImageText.Text`（`get_bbox()` / `get_length()` / `wrap(width,height,"shrink"|"grow")`）。

**接入主链提案**
1. **L-C / 验证层（P0）**：把 FFmpeg 的两遍 `loudnorm`（目标 −14 LUFS、TP −1.5 dBTP）与 `ffprobe/volumedetect/silencedetect` 接入 v2 最终候选的验收以及 `qc_video.py`；把 `yuv420p` + `+faststart` 作为交付硬编码检查；把 BGM ducking 的 `asplit + sidechaincompress + amix normalize=0` 作为 v2 `--bgm` 的实现候选（当前 v2 compose 只有 BGM 音量淡入淡出，未做 ducking——见 `video_v2_compose.py` 的 `bgm-audio` GSAP 音量 tween）。
2. **L-C / 静态帧**：Pillow 的 `textbbox`/`ImageText` 量测规则 + 变量字体轴设置进入静态卡片/联系表/回退渲染工具与文本安全区检查；字体文件随项目、量测结果写入回执；不把 Pillow 当主链渲染器。
3. **不接入**：Pillow/FFmpeg 不是主链外「引擎」，不需要解耦；它们是依赖与验证层。

**优先级 / 成本 / 风险**：P0（响度与交付规格直接对应 #550 缺口）；成本低；风险：系统 FFmpeg 构建差异（须 `-filters` 自检并锁定）。

### 4.7 对照：Remotion 4.0.551（主链内模板源，不是主链外引擎）

- 事实：`remotion-dev/remotion` 82,743★，自定义 Remotion License（GitHub 显示 NOASSERTION），最新活跃；本仓 pin 4.0.551，`extensions/animation-remotion/src/` 有 5 个已注册模板（TitleCard、AnnotationCard、RagFlow、RecordingMark、Technical3DExplainer）+ 2 个支撑文件；`scripts/render_film.py` 已删除；主链 `hf_scene_templates.py` 只把模板 Native 翻译成 HyperFrames HTML + GSAP。
- 既有结论（R6，2026-12-31）：翻译优先级 TitleCard（P0）→ AnnotationCard（P1）→ RecordingMark（P1）→ RagFlow（P2）→ Technical3DExplainer（P3, Hosted/Three）；`width/height/top/left` 不能直接动，改 `scaleX/scaleY`；根 `* { box-sizing: border-box }` 写一次；`useState/useEffect` 驱动动画等封锁项不硬翻。
- 接入提案：Remotion 只继续作为模板源；其社区最佳实践（确定性 `useCurrentFrame`、spring→GSAP 映射、`remotion-to-hyperframes` 三级）已经吸收进 R6 与 `hf_scene_templates.py`；`remotion render` 永不进主链。

## 5. 接入优先级与路线图（建议）

| 优先级 | 动作 | 引擎 | 层 | 预期收益 | 成本 |
|---|---|---|---|---|---|
| **P0** | v2 验收加两遍 loudnorm + ffprobe/volumedetect/silencedetect + `yuv420p`/`+faststart` 硬检查；BGM ducking（asplit+sidechaincompress+amix normalize=0） | FFmpeg | L-C | 直接关闭 #550「−21.1 LUFS / 未达 −14±1」与交付规格缺口 | 低 |
| **P0** | 坏味道/导演原则/镜头词汇进 scene-plan 提示词；六种坏味道 + 节奏 lint 自写进 QC（快动作占比、空白中段、蓝紫底、最后一镜字卡、连续三镜推近、重音过多） | Huashu Art Motion | L-B/L-C | 去 AI 味、去翻页感（#550 的核心诉求） | 低 |
| **P1** | 单帧闪现/死气段/硬切/运动曲线自写进 `qc_visual`；文字裁切/遮挡/低对比度检查 | Huashu Motion | L-C | 少返工、提高 360px 可读性 | 低 |
| **P1** | 重复卡片/转场像素变化/场景时长与间隙/布局边距/音频电平/同步偏移 QC（阈值按 DNA 调） | Easel（仅算法） | L-C | 结构化质检，补充现有 QC | 低 |
| **P1** | 数学揭示语法 → `hf_scene_templates.py` 新模板（formula_reveal / derivation / axes_plot）；MathTex 不进；Media 兜底可选 | Manim | L-A/L-B/L-D | 公式/推导镜头可读；覆盖 `math`/`attention` 题材 | 中 |
| **P1** | Pillow `ImageText`/`textbbox`/变量字体量测 → 静态帧与文本安全区 QC | Pillow | L-C | 修复文本越界/偏移，提升 360px 可读 | 低 |
| **P2** | 节拍栅格/信号语义 → GSAP offset；2D 图解 SVG 配方；编辑器导出 Media 试验 | Motion Canvas | L-A/L-B/L-D | 图解/状态机镜头；可选 | 低–中 |
| **P2** | 点选批注（时间+元素+源码行）与 `om` 学习规则的 UX 概念 → 未来 workbench 参考 | Huashu Motion | 参考 | 改进人工审阅效率 | 中 |

验收建议：每条接入在 `hf_scene_templates.py` / QC 里都带自己的测试（成本低），并在 `research` 层留一条实测（`NOT_RUN` 不得写成通过）；任何 L-D Media 片段走 `generated_clip` 登记，回执 `production_ready:false` / `publish_authorized:false`。

## 6. 对应 #550 / Round 9 的质量缺口

| #550 缺口（本仓交付报告，2026-12-31） | 可从本次调研吸收的解决思路 |
|---|---|
| 响度 −21.1 LUFS（目标 −14±1） | FFmpeg two-pass `loudnorm`（`I=-14:TP=-1.5:LRA=11`，`linear=true`） |
| 版式未避抖音 UI 安全区（顶部 rail/kicker y 56–160 < 240；右缘 60–76 < 140–180；字幕带 y 1555–1800 落入底部 380/480 区） | Easel `check_layout` 边距规则 + Pillow `textbbox`/安全区断言 + ASS `MarginV` 经验；装入 scene-plan 的布局约束 |
| Remotion `AnnotationCard` 深色 DNA 对比度 ~1.3:1；Manim `set_stroke` 糊字、`formula_focus` 重叠、4.5 s 高亮发糊；Motion Canvas `duration_s` 非成片时长 | 对比度检查（`om check`/`check_frames` 思路）；Manim 问题模板在 L-A 重写时修正或禁用；不启用 Motion Canvas 运行时 |
| 翻页感 / AI 味 | Huashu Art Motion 六种坏味道 + 导演五原则；Easel `check_dup`/`check_transitions`；Huashu Motion `om qa`（pops/死气段/硬切） |
| 单帧闪现（Huashu Motion 复盘 36.4 s） | 进我们的 QC（相邻帧亮度/像素突变） |
| 文字压/重叠/出界（Huashu Motion 复盘、Pillow 量测） | `om check` 思路 + Pillow `textbbox`/安全区断言 + 抽帧目检 |
| 音画同步（字幕/旁白） | 继续 MiniMax ASR 词级时间戳 + HyperFrames captions track；`check_sync`（≤15 ms）思路 |

## 7. 解耦清单（口径：断开生产路由、保留代码；本轮不执行）

> Owner 决定：非主链引擎「断开生产路由、保留代码」。以下为下一阶段代码改动的最小清单（本分支只做调研，不改代码）。目标：生产路径只能解析到 HyperFrames 主链；非主链引擎只可在 `preview` / 诊断/独立试验中显式调用，并写 `BLOCKED`（建议错误码 `OFF_MAIN_CHAIN_ENGINE`）。

### 7.1 主链外引擎的生产接线（需断开）

| 位置 | 当前作用 | 断开动作 |
|---|---|---|
| `src/contentops/media/animation_backend.py` | `HUASHU_BACKENDS` / `CLIP_BACKENDS` / `TEMPLATES`（manim、motion-canvas）/ `SHOT_COMPATIBILITY` 注册主链外 clip 后端 | 生产选择器只允许 `hyperframes`；非主链后端在生产入口 → `OFF_MAIN_CHAIN_ENGINE`；模块保留 |
| `src/contentops/workflow/motion_backend.py` | `allowed = HUASHU_BACKENDS | CLIP_BACKENDS`；默认后端决议 | 生产模式 `allowed` 收敛到主链；保留 legacy 分支仅用于诊断/显式 preview |
| `src/contentops/workflow/m5_preflight.py` | 写入 `receipts/m5-preflight.json` 的后端决议 | 主链模式下写 `hyperframes`/`v2`；拒绝非主链后端进入生产 payload |
| `src/contentops/workflow/m5_motion_stage.py` | 分发 `animation_render.py`（remotion/manim/motion-canvas）、`huashu_motion_adapter.py`、`huashu_motion_backend.py` | 新项目走 `video_v2_compose`；legacy 分支加主链守卫；不得在 v2 编排里调用 |
| `scripts/animation_render.py` | `--backend remotion|manim|motion-canvas` 的 clip 渲染入口 | 保留文件；从生产路径移除主链外后端；`--preview` 才可显式调用 |
| `scripts/manim_render.py`、`scripts/manim_scenes.py` | Manim 7 模板渲染 | 保留；仅 L-D 离线 Media 或试验使用 |
| `scripts/motion_canvas_adapter.py` | Motion Canvas 编辑器导出导入 | 保留；仅人工导出导入（`EDITOR_EXPORT_REQUIRED`） |
| `scripts/huashu_motion_adapter.py`、`scripts/huashu_motion_backend.py`、`scripts/huashu_render.py`、`src/contentops/media/huashu_runtime.py` | Huashu 系 clip 适配与运行时查找 | 保留；从生产路由断开 |
| `config/accounts/x-superplay-1024.json`（`motion_profile.backend: huashu-art-motion`）、`x-superplay-future-intelligence.json`（同字段）、`x-superplay-english.json`（`video_motion.backend: huashu-art-motion`） | 账号 DNA 默认后端 | 默认改为主链（`hyperframes`/v2），或移除 `backend` 字段（由 v2 compose 决定）；保留旧值仅作历史 |
| `src/contentops/workflow/m5_account_dna.py`、`m5_visual_qc_stage.py`、`visual_gate.py`、`motion_planner.py`、`source_anchor.py`、`scripts/account_route.py`、`scripts/make_content.py`、`scripts/production_gates.py`、`scripts/qc_visual.py`、`scripts/video_deliver.py`、`scripts/raw_video_inputs.py`、`scripts/rebuild_source_anchors.py` | 含 huashu 字符串（资产 source/type/lint/默认后端等）的辅助引用 | 逐项判定：生产路由引用需断开；纯标签/兼容字符串保留（不要一次性大删，按 ADR-026 D4 分阶段） |
| `src/contentops/workflow/m5_pipeline.py`（`stage_compose` → `assemble_easel.run`）、`scripts/assemble_easel.py`、`scripts/m45_media_integration.py`、`scripts/media_use_adapter.py`、`scripts/run_v1.py`、`scripts/build_golden_variant_ab.py`、account DNA 的 `easel_yaml`/`assemble_easel` 字段 | Easel 旧 M5 合成路径 | ADR-026 D4：v2 端到端验证通过后再断开（当前 v2 只有 19.6 s 合成测试冒烟，正式 30 s+ 双账号验收 `NOT_RUN`）；第 1 阶段先在文档/入口标注 legacy，不在生产默认路径调用 |

### 7.2 锁文件与目录（保留，不删）

- `runtime/manim.lock.json`、`runtime/motion-canvas.lock.json`、`runtime/huashu-motion.lock.json`、`extensions/motion-canvas/`、`runtime/easel-pins.json`、`runtime/easel-runtime*.json`、`runtime/easel-engine-switch.json`、`runtime/easel.lock.json`、`extensions/easel-workbench/`。
- 注：本分支 `runtime/manim.lock.json` 的 venv 路径仍为旧 `D:/AI-Outputs/.../_tmp/manim-venv`；PR #559 已更新为 `D:/Toolchains/manim/0.22.1`。如果合并或启用 L-D Media 路径，先统一 lock 与 preflight。

### 7.3 测试与 CI（需同 PR 调整，保持 `run_ci_tests.py --verify-coverage` 绿）

| 测试 | 关系 |
|---|---|
| `tests/test_animation_backend.py`、`tests/test_m5_motion_integration.py`、`tests/test_manim_integration.py`、`tests/test_manim_extensions.py`、`tests/test_p3_motion_canvas.py`、`tests/test_huashu_runtime_contract.py` | 主链外后端行为断言；断开后改为「生产入口 BLOCKED / preview 可用」或迁到 legacy 套件 |
| `tests/test_m5_authored_motion_boundary.py`、`tests/test_m5_evidence.py`、`tests/test_m5_media_use_workflow.py`、`tests/test_production_gates.py`、`tests/test_skill_router_capabilities.py`、`tests/test_source_anchor_render.py`、`tests/test_visual_qc_states.py`、`tests/test_easel_runtime_safety.py` | 含 huashu/easel 引用；逐项判定 |
| `config/ci/test-suites.json` | 现有条目：`test_huashu_runtime_contract.py`、`test_manim_integration.py`、`test_manim_extensions.py`、`test_p3_motion_canvas.py`、`test_m5_motion_integration.py`、`test_animation_backend.py`；任何改名/删除必须同步 manifest |

### 7.4 文档（Tier-1 需同一 PR 同步 zh-CN 镜像）

- `docs/MOTION-WORKFLOW-SPEC.md`（§1 的「唯一合成器 = Easel」在新主链下需更新为 ADR-026；`Last verified` 按实际读过的代码更新）、`docs/CURRENT-STATE.md`、`docs/ARCHITECTURE.md`、`docs/PRD-ANIMATION-SKILLS-INTEGRATION.md`、`docs/RUNBOOK.md`、`docs/QUALITY-STANDARD.md`；`docs/INDEX.md`（ADR-026/027/028 纳入索引）。
- AGENTS.md 的「Extension Priority / Easel 冻结」表述需与 ADR-026 对齐（Easel 不再是唯一生产合成器；主链为 HyperFrames 0.10.84）。

### 7.5 过程约束

- 不得一次性删除文件（ADR-026 D4：分阶段 PR；删除时同步测试与 `config/ci/test-suites.json`）。
- 解耦后任何非主链引擎调用都是 `OFF_MAIN_CHAIN_ENGINE`（建议错误码）；`--preview`/诊断写 `work/`、不进入 `final/`、不登记 `assets/generated`。
- 主链是 `video_v2_compose.py` / `render_video_v2.py` / `hyperframes_render.py`；`make_content.py run`（legacy M5）在迁移完成前仍可达 Easel 合成，不在本轮强行切断。

## 8. 未验证 / 风险 / 边界

- **未运行（`NOT_RUN`）**：Manim / Motion Canvas / Huashu / Easel 的任何实际渲染、预览、`om check`/`om qa`、`easel doctor` 等；所有行为结论来自源码/文档/上游 README/既有 #550 记录。
- **社交平台证据**：多数为 WebSearch 摘要（`[SEARCH_SNIPPET]`），未逐篇打开；B 站/小红书/知乎一手教程未检索到（Reddit 等在本机曾 BLOCKED，见 R2）。社区经验值（每镜时长、阈值）互相有冲突，不能直接当硬规则。
- **许可**：Huashu Art Motion / Huashu Motion 的 MIT 覆盖不到角色形象与演示素材（花叔卡通形象、豆子花叔、Clawd 等）；Easel 内置 `gzh-design` 为 AGPL（不复制）；Remotion 为自定义 Remotion License（≤3 人/个人免费，不转售派生）；FFmpeg 许可取决于构建；Pillow 为 HPND。
- **版本漂移**：Huashu Motion 上游 v0.6.1 vs pin 0.3.1；Manim 有 0.30.0a1 预发布（未在 GitHub API 复核）与「重构期」说法；Motion Canvas 自 2026-07-02 无推送；Easel v0.3.0 pin 与上游一致。
- **运行时事实**：本 worktree `.runtime/` 为空；`.runtime/easel-v030` 目前只在 `integration-v2` 与 `Video-550-round-2` worktree；改造本分支（`feat/video-chain-v2-consolidation`）有 `extensions/hyperframes-composer/node_modules` 0.10.84（`extensions/hyperframes-composer/package.json` 锁 0.10.84）。主链渲染在本机是否可用仍需实跑验证，本报告不做 `READY` 声明。
- **主链未合并**：ADR-026/027/028 与 v2 主链仍在 Draft PR #572；本分支从其拉出，`main` 仍是旧 Easel + clip 状态。

## 9. 来源

### GitHub / 官方
- https://github.com/ManimCommunity/manim （API: https://api.github.com/repos/ManimCommunity/manim ；release: https://api.github.com/repos/ManimCommunity/manim/releases/latest ；README: https://raw.githubusercontent.com/ManimCommunity/manim/main/README.md）
- https://github.com/3b1b/videos/blob/master/CLAUDE.md （raw: https://raw.githubusercontent.com/3b1b/videos/master/CLAUDE.md）
- https://github.com/motion-canvas/motion-canvas （API: https://api.github.com/repos/motion-canvas/motion-canvas ；README: https://raw.githubusercontent.com/motion-canvas/motion-canvas/main/README.md ；docs: https://motioncanvas.io/docs ）
- https://github.com/alchaincyf/huashu-art-motion （API: https://api.github.com/repos/alchaincyf/huashu-art-motion ；release: https://api.github.com/repos/alchaincyf/huashu-art-motion/releases/latest ；README: https://raw.githubusercontent.com/alchaincyf/huashu-art-motion/main/README.zh-CN.md ）
- https://github.com/alchaincyf/huashu-motion （API: https://api.github.com/repos/alchaincyf/huashu-motion ；release: https://api.github.com/repos/alchaincyf/huashu-motion/releases/latest ；README: https://raw.githubusercontent.com/alchaincyf/huashu-motion/main/README.zh-CN.md ）
- https://github.com/ZJU-REAL/Easel （API: https://api.github.com/repos/ZJU-REAL/Easel ；release: https://api.github.com/repos/ZJU-REAL/Easel/releases/latest ；README: https://raw.githubusercontent.com/ZJU-REAL/Easel/main/README.md ）
- https://github.com/python-pillow/Pillow ；https://github.com/FFmpeg/FFmpeg ；https://github.com/heygen-com/hyperframes ；https://github.com/remotion-dev/remotion
- https://pillow.readthedocs.org/en/latest/reference/ImageText.html
- https://www.huasheng.ai/skills/huashu-art-motion/ ；https://www.huasheng.ai/skills/huashu-motion/
- https://zju-real.github.io/Easel/

### 第三方（WebFetch 打开 = FETCHED，其余为 WebSearch 摘要）
- https://juejin.cn/post/7699308376320786451 （huashu-motion 60 s 发布片复盘，`[FETCHED]`）
- https://juejin.cn/post/7714593032324268058 （FFmpeg 高并发商业短视频渲染管线，`[FETCHED]`）
- https://dev.to/jamiefirst/a-faceless-shorts-pipeline-in-10-ffmpeg-commands-verified-on-ffmpeg-9-152g （FFmpeg Shorts 管线，`[SEARCH_SNIPPET]`）
- https://dev.to/algoent/stop-eyeballing-your-generated-images-measure-the-ink-with-pillow-3el3 （Pillow 文字量测，`[SEARCH_SNIPPET]`）
- https://www.claudecodehq.com/playbooks/motion-canvas-animations （Motion Canvas playbook，抓取 403，`[SEARCH_SNIPPET]`）
- https://www.explainroo.com/guides/motion-canvas （`[SEARCH_SNIPPET]`）
- https://developer.cloud.tencent.cn/article/2665777 （Motion Canvas + AI 中文文章，`[SEARCH_SNIPPET]`）
- https://www.cnblogs.com/0xBuilder/articles/23254616 ；https://www.cnblogs.com/0xBuilder/articles/23306046 （Manim 中文教程，`[SEARCH_SNIPPET]`）
- https://www.whattoupload.com/blog/manim-math-animations-with-claude （Manim + Claude 实践，`[SEARCH_SNIPPET]`）
- https://www.zhooke.com/blog/ai-tools/huashu-art-motion.html ；https://www.zhooke.com/blog/ai-tools/huashu-motion.html （`[SEARCH_SNIPPET]`）
- https://z-ab.com/2026/11/01/easel-social-media-ai-agent ；https://baoshare.com/posts/1671 （Easel 中文介绍，`[SEARCH_SNIPPET]`）
- https://beginnersinai.org/remotion-vs-motion-canvas-vs-manim/ （三工具对比，`[SEARCH_SNIPPET]`）
- https://www.aiposthub.com/en/what-is-motion-canvas-tutorial-for-the-open-source-typescript-animation-tool-with-over-18-000-stars-pair-it-with-claude-to-write-code-and-auto-generate-educational-animated-charts-and-product-demo-videos （`[SEARCH_SNIPPET]`）
