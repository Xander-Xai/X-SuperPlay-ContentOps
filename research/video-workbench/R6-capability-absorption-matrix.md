---
status: experiment
canonical: false
issue: "#251"
date: 2026-12-31
---

# R6 本机与周边引擎能力吸收矩阵（主链：HyperFrames + Remotion）

> 编写日期：2026-12-31 · 角色：能力吸收评估只读子代理 R6 · 工作目录：`video-line-rework`（分支 `research/video-line-workbench`）
> 方法：仅 `Read` / `Grep` / `Glob` / `WebFetch` / `WebSearch`；没有写入任何文件，也没有执行任何命令、渲染或测试。
> 本报告中的所有“运行行为”均属读源码或读官方文档所得，标 `NOT_RUN` 的部分未实跑；公开事实在 2026-12-31 当日核实，并附 URL 或本地 `file` 证据。

---

## 1. 一页结论

### 1.1 主链里每个视觉元素只有一个渲染归属

| 层 | 唯一归属 | 职责 | 明确排除 |
|---|---|---|---|
| 整集时间轴与最终渲染 | **HyperFrames 0.10.84** | 根 `data-duration` 决定片长；`class="clip"` + `data-start`/`data-duration` 是时间单位；每页只有一个暂停的 `gsap.timeline({ paused: true })` 注册到 `window.__timelines["<id>"]`；渲染器逐帧 seek（`hyperframes-core/SKILL.md:52-54`，`hyperframes/references/runtimes.md:59-75`） | 任何按真实时间推进的动画、第二个逐帧渲染器、第二个烧字幕引擎 |
| 组件与视觉模板来源 | **Remotion 4.0.551 模板（`extensions/animation-remotion/src/`）** | 只作“配方与组件源码”；按官方 `remotion-to-hyperframes` 三级（Native 翻译 / Hosted 驱动 / Media 片段）落入 HyperFrames 子合成（`~/.agents/skills/remotion-to-hyperframes/SKILL.md:12-20`） | Remotion 运行时**不在**成片渲染路径里（不 `npx remotion render`，不把 React 打进 composition） |
| 第三方动画库 | 只能走 HyperFrames 内置适配器之一：GSAP（默认）、Lottie/dotLottie（`window.__hfLottie`）、Three.js/WebGPU/p5/canvas（`hf-seek` + `e.detail.time`）、anime.js v4（`window.__hfAnime`）、CSS keyframes、WAAPI（`document.getAnimations()` + `currentTime`）、TypeGPU（`hyperframes-animation/SKILL.md:36-46`、`hyperframes/references/runtimes.md:19-25`） | 适配器统一由主时间轴 seek | 没有适配器、也不接受外部 seek 的库一律不进渲染，只当配方灵感 |
| 配音与 ASR | **MiniMax 订阅**：TTS `speech-2.8-turbo` + ASR `asr-1.0`（`verbose_json`、`timestamp_level: word`）（仓内回执 `research/video-workbench/minimax-asr-live-verification-2026-12-31.json:7-31`） | 词级时间戳是字幕与 retime 的唯一时间源 | 本地 whisper.cpp / `npx hyperframes transcribe` 默认的 whisper 模型（`hyperframes/references/captions.md:6-7`） |

### 1.2 Framer Motion 到底进不进渲染主链？——**不进**

**结论**：Framer Motion（npm `motion@15.1.0` / `framer-motion@15.1.0`，MIT，仓库 `motiondivision/motion` 37,977★）**不直接挂运行时**。只吸收它的**缓动/弹簧曲线参数**和**变体编排（variants / stagger / 有来有回的 enter-exit 设计）**；动画本体在 Remotion 侧用 `spring()`/`interpolate()` 表达，Native 翻译后落到 HyperFrames 的 GSAP timeline（`spring` → `back.out(N)`，`interpolate` → `gsap.fromTo`；依据 `remotion-to-hyperframes/references/timing.md:23-107`）。

**核实依据（一手）**：

1. Remotion 官方 Third-party integrations 页写明：“All animations in Remotion must be driven by the value returned by the `useCurrentFrame()` hook.”；并且 **Framer Motion “At the moment, we don't have a Framer Motion integration”**（正在 GitHub Issues 讨论）。同页列出已有集成的库是 GSAP、Lottie、Skia、Rive、Three.js、CSS animations、Anime.js 等。
   URL: https://www.remotion.dev/docs/third-party
2. Remotion 官方 troubleshooting/css-animations 页：渲染是**逐帧独立**的（帧可乱序、可重复渲染），任何不认识当前 frame 的动画“animation state will be wrong”，表现为 “Flickering or blank frames during rendering”；“using transition, @keyframes, or JavaScript-based timers like setTimeout to drive animations is also wrong”；解法是 “Drive all animations using `useCurrentFrame()`”。
   URL: https://www.remotion.dev/docs/troubleshooting/css-animations
3. Motion 官方文档：`animate` 属性在元素创建时“automatically animate to the values in `animate`”，时间由 `duration`/`ease` 驱动；页面**没有**任何 frame 函数、`seek()` 或 `currentTime` 外部驱动 API（只有 `useAnimate` 的 `time`/`speed`/`play()`/`pause()` 播放控制）。
   URL: https://motion.dev/docs/react-animation
4. HyperFrames 官方/本机技能：可被 seek 的运行时只有上表适配器；Hosted 运行时的硬契约是 “No `requestAnimationFrame` loop or timer as the time source”、必须响应 `hf-seek` / `document.getAnimations()` / `window.__hfLottie` 等（`hyperframes-animation/SKILL.md:60-68`、`hyperframes/references/runtimes.md:17-25,59-75`、`hyperframes-animation/adapters/waapi.md:79-85`）。**没有 Framer Motion 适配器**，而 Framer Motion 默认不接受外部 seek。
5. `remotion-to-hyperframes` 官方 skill 明确分级规则：“Code that depends on wall-clock time, live physics or the network can only come in as media.”（`~/.agents/skills/remotion-to-hyperframes/SKILL.md:20`）。

**逐特性裁决**（对照上述来源）：

| Framer Motion 特性 | 裁决 | 理由（证据） |
|---|---|---|
| `<motion.div animate={{…}}>`（挂载自动动画） | **禁止进渲染** | 真实时间驱动，无外部 seek；Remotion 任意帧渲染 + HyperFrames 暂停后逐帧 seek 都会失配（Remotion third-party / troubleshooting 页） |
| `transition={{ type:"spring", stiffness, damping, mass }}` | **吸收为参数表** | 参数（含 `duration`/`bounce`）本身就是一组可迁移数值；落到 `spring()` → GSAP `back.out(N)`；映射表见 `timing.md:62-80`（`damping:12,stiffness:100,mass:1` ≈ `back.out(1.4)` ~0.7 s） |
| `variants` + `staggerChildren` / `delayChildren` | **吸收为编排数据** | 只是“子元素延迟 = i × Δ”的数据；直接写成 GSAP timeline 的 offset（`timing.md:160-178`），不依赖 React 树 |
| `layout` / `layoutId` 共享元素 | **禁止**（只吸收“共享元素转场”这个 *设计意图*） | 依赖 DOM 测量 + FLIP 实时插值；HyperFrames 布局契约明令 “never derive positions from `getBoundingClientRect()` at tween time”（`hyperframes-animation/SKILL.md:66`、`determinism-rules.md:48-62`）。等价做法：在 setup 阶段一次性预计算起止 box，用同一个 wrapper 做 GSAP 位移/缩放 |
| `AnimatePresence`（exit 动画） | **禁止** | 依赖组件卸载生命周期与时间推进；渲染器没有“等待卸载”的帧。等价做法：用 clip 的 `data-start`/`data-duration` 窗口 + 硬 kill（caption 组的 `tl.set(...,{visibility:"hidden"},end)` 是同一模式，`captions.md:20-28`） |
| `useMotionValue`/`useTransform` 纯映射 | **技术上可经由 `hf-seek` 强塞，但不采纳** | 那是把库当函数用；收益为零，却引入一条无适配器的自定义 hosted 路径与一套额外依赖。直接用 GSAP tween 或 `interpolate` |
| `whileHover`/`whileInView`/`drag`/scroll 驱动 | **无关** | 渲染器无输入事件（`determinism-rules.md:37-40`） |

**许可事实（一手）**：`api.github.com/repos/motiondivision/motion` → `license.spdx_id: "MIT"`，`stargazers_count: 37,977`，`pushed_at: 2026-12-31T11:35:33Z`；npm `motion@15.1.0` license MIT；`framer-motion@15.1.0` license MIT（registry 当日）。→ 许可**不是**拦路理由，确定性才是。

### 1.3 一句话吸收原则

**吸收“数值、词汇、数据结构、检查算法”，不吸收“时钟、运行时、第二套渲染器”。** 凡自带真实时间时钟或自带 DOM 测量循环的东西，只能以 Media（预渲染片段）或纯文档形式存在。

---

## 2. 能力吸收矩阵

| 能力来源（引擎/库/技能） | 值得吸收的具体能力（配方/算法/镜头词汇/数据结构） | 落到主链的位置 | 接入机制 | 明确不接入的部分及理由 |
|---|---|---|---|---|
| **Framer Motion**（`motiondivision/motion`，MIT，15.1.0） | ① spring 参数族（stiffness/damping/mass → `back.out(N)` 与时长换算）；② 变体编排（enter/exit 变体、stagger/children delay、父级 orchestrate）；③ “共享元素”转场的意图建模（layoutId 概念 → 预计算 FLIP）；④ 缓动命名（easeInOut/easeOut/anticipate）；⑤ 交互反馈类动效仅作视觉参考 | Remotion 组件模板（`spring`/`interpolate` 写）；Native 翻译进 HyperFrames 子合成 GSAP timeline；scene-plan prompt 的“动作词汇” | 参数表 + 纯参考（把参数抄成 JS 对象再映射为 GSAP ease/duration） | `animate`/`AnimatePresence`/`layout` 运行时（真实时间 + DOM 测量，违反逐帧 seek 与确定性契约）。依据：Remotion third-party 页 + troubleshooting 页 + `runtimes.md:74` |
| **Motion Canvas**（`motion-canvas@3.17.2`，MIT，21,855★，最后 push 2026-07-02；本机无 `motion-canvas*` skill，仓内只有 `scripts/motion_canvas_adapter.py`，`EDITOR_EXPORT_REQUIRED`） | ① `yield*` 顺序/并行编排语义（`sequence/all/chain/waitFor`）→ 抽象为场景计划的“节拍栅格”；② named timeline labels 与阻塞点；③ `createSignal` + 状态插值（值从 A 到 B 的显式区间）；④ seeded `useRandom`；⑤ 2D canvas 的程序化图形画法（曲线、节点图、几何构造）可作 SVG 配方参考 | scene-plan prompt 的节拍/并行 DSL；HyperFrames 子合成里的 SVG/Canvas 绘制配方（走 `hf-seek` 或 GSAP `onUpdate` 绘制） | 纯参考 + 数据转换（把节拍栅格写成 GSAP 位置参数） | 编辑器运行时、Vite 插件、Canvas 实时播放器；无 headless 官方导出（R1 `research/video-workbench/R1-github-video-pipeline-practices.md:84`），只能人工导出 MP4 作为 Media |
| **Huashu Art Motion**（宿主 skill 1.3.2，仓内 adapter 上游 1.2.0） | ① 镜头词汇：停 / 缓推 / 拉远 / 横移 / 快推 / 砸入 / 切，且快推与砸入只给重音；② 导演五原则：看得清就不动、过渡缓重音快、有来有回（不连续三镜推近）、整片不能只有一种节拍、不动不等于好；③ 每镜 2–6 s、屏上字 ≤8 字、文字主导镜 ≤30%、相邻两镜换构图不换画风；④ 六种做坏方式（翻页 PPT / 照搬示范 / 没有具体的物 / 死背景空画面 / 有真实素材却用代码去画 / 一眼 AI 味含蓝紫底）；⑤ 画风锁 + 色板锁 + “三方向硬门”；⑥ 门禁算法思路：快速运动帧占比 <0.035 红灯、中段 ≥0.3 s 空画面红灯、蓝紫底 >30% 红灯、`storyboard_lint` 查“最后一镜是字卡 / 连续三镜往里推 / 重音过多”；⑦ 确定性：种子随机、同刻两渲逐像素一致（`huashu-art-motion/SKILL.md:42-69,101-132`） | ①–⑤ 进 scene-plan prompt 与分镜 lint；⑥ 进我们自己的 QC 脚本（用 ffmpeg 抽帧/帧差实现，不复制其源码）；⑦ 进 composition 编写规范（GSAP timeline 里用 seeded PRNG） | 纯参考 + 自研 QC 算法重写 | 它的 Playwright `render.py` 引擎、`ffmpeg -f concat` 成片链、它自带的 `deliver.py` 门（与 ContentOps `receipts/` + `production_ready:false` 不是一套；R5 §A.4） |
| **Manim**（仓内 pin 0.22.1，`scripts/manim_render.py`；隔离 venv 是绝对路径） | ① 数学揭示语法：`Write`（笔画描出）、`Create`（图形描边）、`Transform`/`TransformMatchingTex`（公式变形匹配）、`FadeIn`+`shift`、`MoveAlongPath`、`Circumscribe`/`SurroundingRectangle`/`Brace` 标注、`ValueTracker` + `always_redraw`（数据驱动）；② `Axes`/`NumberPlane`/`plot` 的图表构造与曲线绘制；③ 3D 相机环绕（对应 Three 适配器） | 数学/机制镜头在 HyperFrames 里用 SVG 路径 + `stroke-dashoffset`/`scale`/`opacity` 的 GSAP 配方重写（`hyperframes-animation` 的 rules 里挑原子规则组合）；仅在某个变换成本过高时，才以 **Media** 形式把预渲染的静音 2–8 s 片段放进 `<video muted class="clip">` | 配方映射（公式/图形元素 → SVG + tween）；兜底为 Media 片段 | 不做并行渲染器；LaTeX 编译与它的 venv 不进主链（仓内 `runtime/manim.lock.json` 的绝对路径可移植性差，R5 §A.5）；默认不在成片里再跑一遍 Manim |
| **OpenMotion（`nexu-io/openmotion`，Apache-2.0，21,849★）+ OpenMontage（`OpenMontageInc/OpenMontage`，AGPL-3.0，92,199★）** | ① OpenMontage 的分层契约：`scene_plan`（含 `shot_language{shot_size,camera_movement,lens_mm,lighting_key,depth_of_field,color_temperature}`、`narrative_role`、`transition_in/out`、`required_assets[{type,description,source∈generate|source|provided|record}]`）、`edit_decisions`（`transitions[]`、`overlays[]`、`audio.music.ducking{enabled,threshold_db,reduction_db,attack_ms,release_ms}`、`audio.sfx[]`、`transform`、`slideshow_risk_score{strong|acceptable|revise|fail}`）、`asset_manifest`；② 阶段 checkpoint 策略（idea/script/scene_plan/assets/publish 人审，edit/compose 默认否）；③ `render_runtime` 在 proposal 阶段锁死；④ OpenMotion 的“参考视频 → 可编辑工程”流程与 skills/MCP 形态（`Motion.md` 是说明层，并非 JSON）（R1 §3-§4，文件 `research/video-workbench/R1-github-video-pipeline-practices.md:85-88,99,116`） | 我们的 `contentops.scene-plan/v1` 与 `edit_decisions` 数据模型（分镜表/剪辑决策表）、preflight 锁 `render_runtime`、人工审节点设计；`shot_language` 字段进分镜表 | 纯参考（schema 结构借鉴）+ 自写 JSON Schema | **不复制 AGPL 代码**（OpenMontage、MoneyPrinterV2、short-video-factory 均为 AGPL-3.0，网络服务也触发开源义务，R1 §2）；OpenMotion 的 Chromium+Puppeteer 渲染链不进主链（与 HyperFrames 重复） |
| **`@remotion/captions`**（npm 4.0.553；`packages/captions/package.json` 写 `license: MIT`，但仓库根 `LICENSE.md` 是 Remotion License，包目录内无独立 LICENSE 文件——两处声明冲突，按更严者处理） | ① `Caption` 类型：`{text, startMs, endMs, timestampMs|null, confidence|null, pageBreakAfter?}`（`packages/captions/src/caption.ts`）；② TikTok 风格分组：`createTikTokStyleCaptions` 把 token 流分页，token `{text, fromMs, toMs, pageBreakAfter}`、page `{text, startMs, tokens, durationMs}`，分页触发 = 超过时长阈值 / 静音间隔 `breakOnSilenceAfterMilliseconds` / `pageBreakAfter`；对汉日文字用 `Intl.Segmenter` 判断词起点；③ `ensureMaxCharactersPerLine` 的行宽约束；④ `parse-srt/vtt`、`serialize-srt/vtt` 的纯数据函数边界 | 全部落在**字幕数据模块**（Python 侧 `contentops.caption-track/v1` 生成器）：数据结构与分页算法按同一语义重写 | 数据转换 + 算法重写（不 import 包，不写 JS 依赖进 `src/`） | **不接它的 React 字幕组件**（那会成为第二套字幕渲染）；不引它作运行时依赖（许可声明冲突 + 主链字幕唯一归属 HyperFrames captions track，见 §4） |
| **MoneyPrinterTurbo**（MIT，151,599★）及 Easel `auto-short-video`（音频先行样板） | 反面教训：① “脚本 → TTS → 读配音时长按句硬切素材 → 字幕”没有分镜层，素材按关键词检索后不看画面就入轨 → 素材与台词错位、翻页感；② “缺 `duration` 时按配音均分”（`research/video-workbench/R1-github-video-pipeline-practices.md:66,76`）只能当兜底，不能当分镜策略；③ 可吸收的一点：TTS 请求/缓存的“只测时长与音频元数据”的小接口形态 | 进 scene-plan prompt 的反面规则与“素材对位表（asset-match）”强制人审；进 QC 的“素材-台词对位”检查 | 纯参考（教训条目） | 不接它的 API/WebUI/pipeline、不抄“关键词→素材”匹配、不做音频先行动作 |
| **上游 Easel `video-production` 质量门**（`gates/` 目录） | ① `check_dup`：同一 `(slot, form, variant)` 全片重复即 FAIL；相邻 `transition` 相同即 FAIL；② `check_transitions`：切点 ±4 帧像素变化覆盖率 ≥6% 才算“可感知转场”；③ `check_timeline`：场景 <0.8 s 或间隙 >0.6 s FAIL；④ `check_layout`：默认 104 px 边距、未声明重叠 FAIL、单一焦点；⑤ `check_frames`（variance/bright/color 断言）、`check_audio`（max ≥ −3 dB、mean ≥ −20 dB）、`check_sync`（|偏移| ≤ 15 ms）（R1 `:70-73,111-119`） | 我们自己的 QC 脚本（Python + ffmpeg/Pillow 帧差）在成片轨上跑；**算法自研重写，不复制上游源码** | 算法思路 + 自写实现（测试固定阈值，可按题材配置） | 不整套照搬（它本身用 Remotion 写码、目录/状态机是另一套 runbook）；不改上游 Easel 源码 |
| **HyperFrames 内置适配器**（Lottie / Three.js / anime.js / WAAPI / CSS / `hf-seek`） | 直接使用即为主链原生能力：Lottie 的 AE 导出（`autoplay:false`、`loop:false`、`window.__hfLottie.push(anim)`）；Three.js 3D 相机/网格（`hf-seek` 里从 `e.detail.time` 画帧、必须根级 `data-duration`）；WAAPI（`fill:"both"` + `pause()`，用 `delay` 表达 clip 偏移）；CSS 有限迭代 + `animation-fill-mode: both` | HyperFrames 子合成 | 原生适配器（目标端） | 无限迭代 CSS/WAAPI（无法推断时长）；`repeat:-1`；页面加载后才注册的实例；`play()` 媒体或驱动计时（`adapters/lottie.md:95-100`、`runtimes.md:27-31`） |
| **Remotion 自有 API 族**（`useCurrentFrame` / `interpolate` / `spring` / `Easing` / `Sequence` / `Series` / `AbsoluteFill` / `OffthreadVideo` / `audio`） | ① 组件模板的“纯函数式动画”写法（帧 → 样式）；② 映射表见 `remotion-to-hyperframes/references/api-map.md`：`Sequence`→clip/sub-composition host、`AbsoluteFill`→`position:absolute;inset:0`、`interpolate(linear)`→`gsap.fromTo(...,ease:"none")`、`interpolate(多段)`→多条 `tl.to` 定位、`interpolateColors`→GSAP 颜色 tween、`<OffthreadVideo trimBefore>`→`<video>`+`data-trim-start`；③ 根 `<style>* { box-sizing: border-box }</style>` 必须写一次；④ `spring`→`back.out(N)`/`power3.out`（`overshootClamping`）、`Easing.out(cubic)`→`power2.out` | Remotion 模板 → HyperFrames 子合成（Native）；复杂度高的 → Hosted（`hf-seek`）；无法翻译的 → Media（预渲染静音片段） | Native 翻译 / Hosted 驱动 / Media 片段（三级全按官方 `remotion-to-hyperframes/SKILL.md:14-20`） | 封锁项（触发即 **bow out**，不硬翻）：`useState`/`useReducer` 驱动动画、`useEffect` 非空依赖、异步 `calculateMetadata`、第三方 React UI 套件（`limitations.md:8-22`）；`@remotion/lambda` 仅告警并丢弃；当前 5 个模板均未命中封锁项（读源码确认） |

---

## 3. Remotion 现有模板向 HyperFrames Native 迁移的优先级

> 先纠正一个计数：`extensions/animation-remotion/src/` 下共 **7 个源文件**，但只有 **5 个已注册 Composition**（`index.tsx:90-164`：`AnnotationCard`、`RagFlow`、`RecordingMark`、`TitleCard`、`Technical3DExplainer`），另 2 个是支撑文件：`index.tsx`（`registerRoot` 根）与 `flowTiming.ts`（纯函数 `flowPhaseAt`）。全部 5 个都是帧纯函数，**无 `useState`/`useEffect`/`calculateMetadata` 异步**，所以都落在 Native 或 Hosted，不需要走 Media 兜底。

**共同翻译规则（一次写进根 `index.html`）**
- `* { box-sizing: border-box; }` 写一次，否则 `padding`+`border` 的元素会变大（`api-map.md:29-38`）。
- `time_seconds = frame / fps`，只在翻译时换算一次（`timing.md:9-21`）。
- `interpolate(..., {extrapolateLeft:"clamp", extrapolateRight:"clamp"})` → `gsap.fromTo`/`to` + GSAP 自然“保持端点值”（`timing.md:40-43`）。
- **宽度类动画必须换写法**：模板里 3 处用 `width: ${pct}%`（`TitleCard.tsx:120`、`AnnotationCard.tsx:59`）或 `height`、`top`（`RagFlow.tsx:50-51`）；HyperFrames 允许的动画属性里没有 `width`/`height`/`top`/`left`（只允许 `opacity, x, y, scale, rotation, color, backgroundColor, borderRadius` 与 transform，`determinism-rules.md:45`、`hyperframes-animation/SKILL.md:67`）→ 一律改为在**定尺寸的块级元素**上做 `scaleX`/`scaleY`（`transform-origin` 设左/顶）；若该元素被 GSAP 变换，CSS 里不要再写 `transform`（`hyperframes/SKILL.md:27`）。
- 文本安全区：DNA 的 `visualContract`（`caption_size_px: 47`、`max_chars_per_line: 18`、`margin_v_px: 120`、`side_margin_ratio: 0.07`、`forbidden_effects`）在 HyperFrames 侧用 CSS 变量 + `fitTextFontSize` 实现（`determinism-rules.md:58-59`），**不要**用 `<br>` 换行。

| 优先级 | 模板（文件） | 用到的 Remotion API（读源码） | 目标级别 | 翻译要点 | 难度/风险 |
|---|---|---|---|---|---|
| **P0（先做，最干净）** | `TitleCard`（`TitleCard.tsx:1-160`） | `AbsoluteFill`、`interpolate`（4 段 fade）、`useCurrentFrame`、`useVideoConfig(fps)`；无媒体、无 Three | **Native** | 4 个 `fade(from,to)` → 4 个 `tl.fromTo(el,{opacity:0,y:24},{opacity:1,y:0,duration:(to-from),ease:"none"},from)`（`ease:"none"` 与 Remotion 线性一致）；`ruleWidth` 的 `width%` → 定宽块 `scaleX`；`conflictSize` 用 `fitTextFontSize` 或按 `maxChars` 预计算（**不要**在 tween 时测量）；`kicker`/`stakes` 颜色取 `palette` 变量；`testBanner` 是调试用 → 生产 `data-var-text=""` 或删 | 低。建议作为“翻译样例 + `npx hyperframes diff` 对照”的第一块 |
| **P1** | `AnnotationCard`（`AnnotationCard.tsx:1-116`） | 同 P0；`[leftLabel,rightLabel].map` 两个卡片、`translateY` 按 index 偏移 | **Native** | 两张卡片 → 两个 clip 或同一 clip 内两个子块，offset `i*0.4 s` 风格（`timing.md:160-178`）；`bar` 的 `width%` → `scaleX`；右上角 `frame+1/durationInFrames` 计数器是调试件 → 删除或改成 `counter` tween 写 `textContent`（`timing.md:126-158`）；`minHeight:420` 与 `flex:1` 直接保留为 CSS | 低 |
| **P1（需媒体接线）** | `RecordingMark`（`RecordingMark.tsx:1-65`） | `OffthreadVideo` + `staticFile` + `trimBefore`（`sourceInSeconds*fps`）；`frame % Math.round(fps*1.2)` 的脉冲；`box` 用四项百分比 | **Native**（媒体用 HF 自己的 `<video>`） | `OffthreadVideo` → `<video class="clip" muted data-start data-duration src="assets/...">`（`api-map.md:74-75`）；`trimBefore` → `data-trim-start`（或直接换算 `sourceInSeconds` 写进 clip 选项，见 `references/media.md`）；脉冲 = 有限重复 `repeat = Math.max(0, Math.floor(dur/1.2) - 1)`，**用 `floor` 不用 `ceil`**（`determinism-rules.md:41`）；盒子四边用 `%` + 固定边框宽；`textShadow` 属于静态样式，可保留（不是 filter） | 中。需确认源的 rights/证据属性仍由上层门禁决定（它只是“框选已登记画面”） |
| **P2** | `RagFlow`（`RagFlow.tsx:1-82` + `flowTiming.ts:1-14`） | `flowPhaseAt(frame, frames, weights)` 纯函数、`interpolate(local, [0,0.22,1],[0.78,1,1])`、`stepH` 由 `height` 计算、进度线 `height` 与 `top` 动态 | **Native** | `flowTiming.ts` 原样移植为 composition 内 `<script>` 的纯函数（无依赖）；`active`/`local` 无法直接当 GSAP 属性 → 用“每个节点的 clip 时间窗”表达：按 `weights` 累计时长把每个 step 的进入时间写进 timeline offset；进度线 `height: stepH*min(active+local, n-1)` → 定高块 `scaleY`（`transform-origin: top`）；`activeAlpha` 分段 → 每步的 `tl.to(node,{opacity:1})`；节点文本与 `focusNotes` 走 `data-var-text` 变量以便 Studio 可编辑 | 中。step 多时 timeline 较长，但仍是单 timeline |
| **P3（最后，改 Hosted）** | `Technical3DExplainer`（`Technical3DExplainer.tsx:1-184`） | `@remotion/three` 的 `ThreeCanvas`、`@react-three/fiber` 的 `useFrame`（**但只读 `frame` prop，不用 `useFrame` 的 delta**）、`interpolate`、CSS 2D 文字层 | **Hosted**（Three.js 适配器） | 去掉 r3f/React：原生 `three` 场景 + 在 `hf-seek` 监听里用 `e.detail.time` 推相机角度/节点 opacity/rise/scale（`runtimes.md:59-72`、`adapters/three.md`）；**Three 时长不可推断，根必须 `data-duration`**（`determinism-rules.md:29-31`）；HTML 标题/列表/脚注照常写成静态 DOM + GSAP（与 3D 同子合成）；若需 shader 编译等异步准备，用 `window.__hf.buildReady["<key>"]` 的 promise，不用 rAF/定时器（`runtimes.md:29`） | 高。版本锁定 `three ^0.180.0` 已存在但需本地打包；若排在后面，可先用 P0–P2 的四块 Native 模板覆盖 1024 的卡片/标注/流程镜头 |

**迁移验证**：每翻完一块，按 `remotion-to-hyperframes/SKILL.md:27-28` 用 `npx hyperframes diff <original.mp4> . --at <t,…>` 与渲染后 `diff <hf.mp4>` 做帧级对照（Remotion 侧用 `Config.setVideoImageFormat("png")` + bt709 才不测到编码器差异），并把没平顺翻译的地方写进 `TRANSLATION_NOTES.md`。

---

## 4. 统一字幕与配音时钟方案

### 4.1 唯一时钟与唯一字幕归属

- **时间源**：MiniMax 订阅 TTS（`speech-2.8-turbo`）产出旁白音频 → MiniMax 订阅 ASR（`asr-1.0`，`verbose_json`，`timestamp_level: word`，`language_header: zh`）产出词级时间戳。实测回执字段：`segments[] = {id, start(s), end(s), speaker, text}`，中文**按字**切段（21 字 → 21 段，首段 `{start:0.12,end:0.32,text:"今"}`）；英文按词（`research/video-workbench/minimax-asr-live-verification-2026-12-31.json:14-31`）。`start`/`end` 是**秒**（浮点），不是毫秒——与 `@remotion/captions` 的 `startMs/endMs` 单位不同，转换时 ×1000 或统一用自己的秒制结构。
- **字幕最终由谁渲染**：**HyperFrames 的 captions track（HTML + GSAP）**，根 `index.html` 里**一个** `data-track-kind="captions"` 的宿主子合成装全部字幕组（`hyperframes/references/captions.md:14`、`hyperframes/SKILL.md:42`）。
  - **不再**用 Easel/ffmpeg `subtitles=` 烧一条 SRT/ASS 作为主链字幕（会与 composition 内字幕双写）；
  - **不**引入 `@remotion/captions` 的 React 组件作渲染；
  - **不**调用 `npx hyperframes transcribe` 的默认 whisper 模型（本地模型 + 会翻译非英语，`captions.md:6`）；我们只是把 MiniMax 的词表喂成它约定的同形状 `[{id,text,start,end}]`。
- **对齐方法**：词表文本以**锁定稿**（creator 定稿）为准，ASR 只负责时间；按**位置**对齐而不是按文本匹配（`captions.md:9`），防止重复词取错时间；剔除纯标点/空白/`♪`/`�` 的 token（`captions.md:10`），或者把标点附着到前一个字的 group 里但不单独占时间。

### 4.2 聚合算法（中文按字、英文按词 → 字幕 cue）

1. **清理**：丢弃纯标点/空白 token；`speaker` 仅做记录（单人旁白忽略）。
2. **切短句**：累计文本，遇到以下任一条件就关组：① 句末标点（。！？；…）；② 相邻 token 间隔 `next.start - cur.end ≥ 0.15 s`（`captions.md:19` 的 150 ms）；③ 字数达到上限（高能 4–8 字 / 常规 8–14 字 / 硬上限 18 字一行，DNA `max_chars_per_line`）；④ 行宽超限（用 `fitTextFontSize` + `pretext` 在生成时算，不靠 `getBoundingClientRect`）。
3. **组时机**：`group.start ≤ 首 token.start`（可前提前 0.06–0.10 s 让文字先于声音出现，但不要早于上一组 end）；`group.end ≥ 末 token.end`，短组不需要等到下一组。**全片第一组不得从 0 s 开始**：从 0.1–0.3 s 进场（`captions.md:20`）。
4. **不要逐字蹦字**：默认整句短行整体出现（整组 opacity 0→1，0.1–0.12 s）；**行内关键词高亮**用同一组内内层 `<span>` 在词（字）时间点做 `color` tween 或 `background-clip:text` 局部填充（渐变/`background-clip` 放内层 span，不放被变换的容器，`captions.md:37`）。卡拉OK 逐字填充只在标成 `emphasis` 的词上做，默认**不**做逐字 scale-pop（DNA `forbidden_effects: bounce/flash/shake/sticker/flashy_transition`，见 `TitleCard.tsx` 默认 `visualContract`）。
5. **行数与位置**：9:16 建议 1 行（最多 2 行，只在长句无停顿且内容无法再切时）；字幕底边距画面底部 **≥672 px**（y ≥ 1248，9:16 安全区下限），或按 DNA 的 `margin_v_px` 上取较大值；在 80% title-safe 内；`overflow: visible` 不裁切；一个绝对定位的全宽容器 + `text-align:center`，**不用** `left:50%;translateX(-50%)`（会裁边）（`captions.md:32-37`）。
6. **硬 kill**：每组末尾 `tl.to(group,{opacity:0,duration:0.12,ease:"power2.in"}, end-0.12)` + `tl.set(group,{opacity:0,visibility:"hidden"}, end)`；只对非 `.clip` 组做 `tl.set` 硬隐藏（`captions.md:21-28`、`determinism-rules.md:45`）。同屏只显示一组。
7. **重叠/分层**：字幕层 z-index 在画面层之上；如果有 presenter 抠像，顺序是 video → captions → cutout（`captions.md:42-45`），别让整块底盖子幕。

### 4.3 换算与字段映射示意 JSON（`contentops.caption-track/v1`）

```jsonc
{
  "schema": "contentops.caption-track/v1",
  "clock": {
    "owner": "miniMax-subscription",
    "tts": { "model": "speech-2.8-turbo", "billing_mode": "subscription" },
    "asr": { "model": "asr-1.0", "response_format": "verbose_json",
             "timestamp_level": "word", "language": "zh", "time_unit": "second" },
    "narration": { "path": "project://assets/narration/voice.wav", "duration_s": 5.508, "sha256": "<64-hex>" },
    "script_sha256": "<locked copy sha256>"
  },
  "words": [                       // 来自 asr-1.0 segments：id/start/end/speaker/text
    { "id": "w000", "text": "今", "start": 0.12, "end": 0.32, "speaker": "S1" },
    { "id": "w001", "text": "天", "start": 0.32, "end": 0.52, "speaker": "S1" },
    { "id": "w002", "text": "我", "start": 0.52, "end": 0.66, "speaker": "S1" }
    // …单字/单词粒度；纯标点 token 已在构建时剔除或附着
  ],
  "cues": [
    {
      "id": "cue-001",
      "start": 0.12, "end": 1.90,            // 秒；group 包住首 token.start 与末 token.end
      "text": "今天我们验证",                 // 以锁定稿为准
      "tokens": [                             // 与 @remotion/captions 的 TikTokToken 语义同构
        { "id": "w000", "text": "今", "from": 0.12, "to": 0.32 },
        { "id": "w001", "text": "天", "from": 0.32, "to": 0.52 },
        { "id": "w002", "text": "我", "from": 0.52, "to": 0.66 }
      ],
      "highlight": [ { "token_ids": ["w005","w006"], "role": "keyword", "mode": "fill" } ],
      "layout": {
        "max_width_px": 900, "font_size_px": 78, "font_min_px": 42,
        "bottom_px": 672, "lines": 1, "align": "center",
        "safe_box": "title-safe-80"
      }
    }
  ],
  "render": {
    "owner": "hyperframes-captions-track",
    "track_kind": "captions",
    "composition_id": "episode-captions",   // 唯一宿主：<div data-composition-id="episode-captions" data-track-kind="captions">
    "gsap": true, "html": true,
    "ass_engine": null, "remotion_captions_runtime": null
  }
}
```

**HyperFrames 侧生成片段示意**（每组一个绝对定位元素，`id` 前缀避免跨文件重复，`hyperframes-core/SKILL.md:64`）：

```html
<div id="episode-captions" class="clip" data-start="0" data-duration="5.508" data-track-kind="captions">
  <div class="cap" id="episode-captions-cue-001">
    <span class="tok" data-t="0.84">验</span><span class="tok" data-t="0.98" data-em="1">证</span>
  </div>
</div>
<script>
  const tl = gsap.timeline({ paused: true });
  // 1) 整组入场（opacity only；位置用 bottom_px，不用 left:50% 技巧）
  tl.fromTo("#episode-captions-cue-001", { opacity: 0, y: 16 },
            { opacity: 1, y: 0, duration: 0.12, ease: "power2.out" }, 0.12);
  // 2) 关键词行内填充（只动 color / 内层 span 的 background-position）
  tl.to("#episode-captions-cue-001 [data-em='1']", { color: "#38BDF8", duration: 0.16, ease: "none" }, 0.98);
  // 3) 硬 kill
  tl.to("#episode-captions-cue-001", { opacity: 0, duration: 0.12, ease: "power2.in" }, 1.78);
  tl.set("#episode-captions-cue-001", { opacity: 0, visibility: "hidden" }, 1.90);
  window.__timelines["episode-captions"] = tl;
</script>
```

> 注：`data-start`/`data-duration` 用整集时间，组内 offset 用绝对秒（`hyperframes/references/runtimes.md:8`）；若根没有 `data-duration` 则由 timeline 推断，但本项目根一定写死整集时长。`caption-group` 元素不是 `.clip`，`tl.set(...,visibility)` 合法。

---

## 5. 给实现子代理的硬规则

1. **唯一渲染归属**：成片只由 HyperFrames 0.10.84 渲染。`src/` 与 `compositions/` 里不得出现 `npx remotion render`、`@remotion/cli`、Remotion React 运行时、React 打包产物。Remotion 代码只存在于 `extensions/animation-remotion/`，作为“模板来源”；它的输出是 HTML/CSS/JS 子合成源码或 `hf-seek` 驱动脚本，不是第二个渲染器。
2. **渲染路径里绝对禁止的时钟/库**：`framer-motion`、`motion`、`motion/react`、`AnimatePresence`、`layout`/`layoutId`、任何依赖 `requestAnimationFrame`、`Date.now()`、`performance.now()`、`setTimeout` 或输入事件的动画；`repeat:-1`；页面加载后异步注册的 timeline；`useState`/`useReducer`/`useEffect(非空依赖)` 驱动的动画（`remotion-to-hyperframes/limitations.md:8-22`）。一律用 `tl` 的绝对秒 offset + 有限重复 + seeded PRNG（各库的适配器除外：`window.__hfLottie`、`window.__hfAnime`、`document.getAnimations()`、`hf-seek`）。
3. **动画属性白名单**：只可 tween `opacity`、`x`、`y`、`scale`、`rotation`、`color`、`backgroundColor`、`borderRadius` 与 transform；禁 `display`/`visibility`（除零时长边界 `set` 且不针对 `.clip`）、禁 `width`/`height`/`top`/`left` 做布局动画。模板翻译时百分比 `width`/`height` 进度条改成定尺寸块的 `scaleX`/`scaleY`。布局常量在 setup 时一次算完（`pretext`/`fitTextFontSize`），**不在 tween 回调或初始化后测量**。
4. **字幕唯一引擎**：字幕只由 HyperFrames captions track（HTML + GSAP）渲染；数据只来自 `contentops.caption-track/v1`（MiniMax `asr-1.0` 词时间戳 + 锁定稿文本）。禁止 ASS/SRT 烧录作为第二字幕源，禁止 `@remotion/captions` 运行组件，禁止本地 whisper/离线 ASR 模型（包括 `npx hyperframes transcribe` 的默认模型）。`@remotion/captions` 的分页/行宽算法若需要，用 Python 重写（它是 MIT 声明但仓库许可冲突，且没必要引入 JS 依赖）。
5. **依赖边界**：`src/contentops/**` 新增能力优先用标准库/Python 自实现；允许“只读参考”的 JS 依赖清单仅限 HyperFrames 适配器已内置的（GSAP 由 HyperFrames 提供、`three`、`lottie-web` 轻量版、`@lottiefiles/dotlottie-web`、`animejs`）。`@remotion/*`、`framer-motion`、`motion` **不得**出现在 composition 的 `<script src>` 或 `src/` 的任何导入里。新增任何 npm 包前先回答“为什么 GSAP timeline / `hf-seek` 不够用”。
6. **许可红线**：OpenMontage (AGPL-3.0)、MoneyPrinterV2、short-video-factory 的代码**一字不抄**，只借鉴 schema 结构与流程思想；MoneyPrinterTurbo (MIT) 只吸收“音频先行无分镜层”的反面教训；Huashu / Easel `video-production` / `remotion-to-hyperframes` 的检查算法、配方向量**自写实现**，不复制源码。Remotion 相关（含 `@remotion/captions`、`@remotion/player`）按 Remotion License 处理（个人/≤3 人免费，不得转售/再许可派生），`@remotion/captions` 的 `package.json` MIT 声明与仓库 LICENSE 冲突时按更严者记录。
7. **镜头词汇与门禁归位**：Huashu 的镜头词汇（停/缓推/拉远/横移/快推/砸入/切）、五条导演原则、六种做坏方式、`slideshow_risk`、`check_dup`/`check_transitions`/`check_timeline`/`check_layout`/`check_sync` 等全部放在 **scene-plan prompt + 我们的 QC 脚本** 里，用成片抽帧/帧差实现；**不**写进 composition 的渲染逻辑，**不**在渲染器里按槽位默认运动。
8. **每一项外部能力进入主链前必须有对应证据**：落点是 `scene-plan` 数据字段 / `caption-track` 数据 / `compositions/` 模板 / QC 规则 四者之一；落点是“运行时”的，必须证明它接受外部 seek（`hf-seek`/适配器注册表/`document.getAnimations()`）并且能通过 `npx hyperframes check` 与帧级 `diff`。任何“先在旁边加个引擎试试”的提案直接拒绝——没有第二个时间轴。

---

## 附录：证据索引（便于主控复核）

**本机技能与外部运行时契约（只读）**
- `~/.codebuddy/skills/hyperframes-core/SKILL.md:36-65`（两种根形态、sub-composition 规则、根须定尺寸、每页唯一个 paused timeline、非协商规则、唯一 id、`data-duration` 定长）
- `~/.codebuddy/skills/hyperframes-core/references/determinism-rules.md`（动画运行时契约、非 GSAP 时长推断、确定性禁令、可视属性白名单、布局契约）
- `~/.codebuddy/skills/hyperframes-animation/SKILL.md:36-68`（适配器列表与选型、预计算布局、只动 transform 别名）
- `~/.codebuddy/skills/hyperframes-animation/adapters/{lottie,waapi,css-animations}.md`、`three.md`（各适配器 seek 契约）
- `~/.codebuddy/skills/hyperframes/references/runtimes.md:1-75`（GSAP 陷阱、适配器表、`hf-seek` seek 协议、禁 rAF 作为时钟）
- `~/.codebuddy/skills/hyperframes/references/captions.md:1-45`（词表结构、中文按字、分组/间隔/字数、硬 kill、字号适配、安全区、遮挡与层级）
- `~/.codebuddy/skills/hyperframes/SKILL.md:18-52`（12 条契约、可编辑性、captions 轨）
- `~/.agents/skills/remotion-to-hyperframes/SKILL.md:12-45`（Native/Hosted/Media 三级、lint 阻断项、`box-sizing`、帧级 diff）
- `~/.agents/skills/remotion-to-hyperframes/references/{api-map,timing,limitations}.md`（API 映射、`spring`→`back.out` 表、拒绝模式）
- `~/.agents/skills/remotion-captions/SKILL.md:1-41`（`Caption` 类型字段）
- `~/.agents/skills/huashu-art-motion/SKILL.md:16-69,101-132`（导演原则、六种做坏方式、门禁阈值）
- `~/.agents/skills/motion-canvas*`：**不存在**（Glob 空）；仓内 `scripts/motion_canvas_adapter.py`、`runtime/motion-canvas.lock.json`（`EDITOR_EXPORT_REQUIRED`，R5 §A.1/A.5）

**本仓（本 worktree）**
- `extensions/animation-remotion/src/{index.tsx,TitleCard.tsx,AnnotationCard.tsx,RecordingMark.tsx,RagFlow.tsx,Technical3DExplainer.tsx,flowTiming.ts}`（7 个源文件、5 个注册 Composition；全部 `useCurrentFrame` 纯函数；`Technical3DExplainer` 用 `@remotion/three` + `useFrame` 但只读 `frame` prop）
- `extensions/animation-remotion/package.json:9-17`（固定 `remotion`/`@remotion/cli`/`@remotion/three` 4.0.551，`three ^0.180.0`，`@react-three/fiber ^8.18.0`）
- `research/video-workbench/minimax-asr-live-verification-2026-12-31.json:1-33`（`asr-1.0` verbose_json 词级、中文字粒度、`segments[]{id,start,end,speaker,text}`）
- `research/video-workbench/R5-render-engine-matrix-and-router.md`（引擎分层、许可、版本线、限制）
- `research/video-workbench/R1-github-video-pipeline-practices.md`（OpenMontage/OpenMotion/Motion Canvas/Manim/MoneyPrinterTurbo 元数据与结构、`video-production` 门禁清单）
- `research/video-workbench/00-MASTER-CORRECTION-PLAN.md`（分镜先于配音、retime、edit_decisions 模型，与本报告互补）

**公开一手来源（2026-12-31 抓取）**
- `https://api.github.com/repos/motiondivision/motion` → MIT、37,977★、pushed 2026-12-31
- `https://registry.npmjs.org/motion/latest` → 15.1.0、MIT；`framer-motion/latest` → 15.1.0、MIT（无弃用）
- `https://www.remotion.dev/docs/third-party` → 所有动画须由 `useCurrentFrame()` 驱动；无 Framer Motion 集成
- `https://www.remotion.dev/docs/troubleshooting/css-animations` → 帧独立渲染、真实时间动画会闪烁/空帧
- `https://motion.dev/docs/react-animation` → `animate` 自动播放、`duration`/`ease` 驱动、无 seek API
- `https://raw.githubusercontent.com/remotion-dev/remotion/main/LICENSE.md` → Remotion License（Free + Company 两档；禁止转售/再许可派生）
- `https://raw.githubusercontent.com/remotion-dev/remotion/main/packages/captions/package.json` → `license: MIT`、4.0.553；`packages/captions` 目录无 LICENSE 文件；`registry.npmjs.org/@remotion/captions/latest` → MIT
- `https://raw.githubusercontent.com/remotion-dev/remotion/main/packages/captions/src/caption.ts` → `Caption` 字段确认（`text, startMs, endMs, timestampMs|null, confidence|null, pageBreakAfter?`）
- `https://raw.githubusercontent.com/remotion-dev/remotion/main/packages/captions/src/create-tiktok-style-captions.ts` → token `{text, fromMs, toMs, pageBreakAfter}`、page `{text, startMs, tokens, durationMs}`、分页条件（时长阈值/静音间隔/`pageBreakAfter`）、汉日 `Intl.Segmenter` 词起点
- `https://raw.githubusercontent.com/remotion-dev/remotion/main/packages/captions/src/index.ts` → 导出 `CaptionsInternals.ensureMaxCharactersPerLine`、parse/serialize SRT/VTT、concat

**未核实 / NOT_RUN**
- 所有渲染、`npx hyperframes check/diff/snapshot`、`lint_source.py`、Remotion 渲染均为 `NOT_RUN`（本会话只读，无 shell）。
- 本 worktree 无 `.runtime/` 与 `extensions/animation-remotion/node_modules`（R5 §A.5–A.6），HyperFrames 0.10.84 / Remotion 4.0.551 本机可执行状态未在本会话探测，标 `NOT_INSTALLED_OR_UNVERIFIED`。
- `@remotion/captions` 包级 MIT 声明与仓库 Remotion License 的法律关系未做进一步核实；本报告按“更严者（Remotion License）+ 不引入该依赖”处理。
