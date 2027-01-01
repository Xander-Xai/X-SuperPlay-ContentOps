---
status: experiment
canonical: false
issue: "#251"
date: 2026-12-31
---

# R1 — GitHub 开源视频生产线路调研（一手证据）

> 状态：`COMPLETE（数据）/ FILE_NOT_WRITTEN`。查询日期 `2026-12-31`。
> 数据获取方式：本会话的所有 GitHub 数据都只通过 HTTP 读取 GitHub REST API 与 `raw.githubusercontent.com`；文件内容由 WebFetch 取出，未在本地执行任何仓库代码，因此所有“运行行为”均为 `NOT_RUN`。
> 本文件属于 `research/README.md` 所定义的 RESEARCH 层，不覆盖 canonical docs。

## 0. 核心结论

1. 业界主流分两类：**素材或转录先行（footage-first）**（Easel `video-production`、`browser-use/video-use`）和**计划先行并回排时间**（`OpenMontageInc/OpenMontage`）。只有自动化配图短片（`MoneyPrinterTurbo`、Easel `auto-short-video`）采用“按音频时长硬切镜头”。
2. 最高星的 agent 视频线是 `OpenMontageInc/OpenMontage`（92,199★，AGPL-3.0），它把 `scene_plan` / `edit_decisions` / `asset_manifest` 做成 JSON Schema 契约，并在 proposal 阶段锁死 `render_runtime`。
3. 翻页感和 AI 味并非主观判断：上游用 `check_dup`（全片重复卡片即 FAIL）、`check_transitions`（切点像素变化必须 ≥6%）、`slideshow_risk_score`（strong/acceptable/revise/fail）等检查门来判定。
4. 多数“一键短片”项目（如 MoneyPrinterTurbo）的结构是：脚本 → TTS → 按配音时长裁剪素材 → 字幕，**没有分镜层**；这正是目标线路要改掉的结构。
5. 许可证红线：`OpenMontage`、`short-video-factory`、`MoneyPrinterV2` 为 **AGPL-3.0**；`Remotion` 是**两档自定义许可**（≤3 名员工免费，其他情况需公司许可，且不得再分发售卖）；`waoowaoo`、`Popost` 为 `NOASSERTION`。

## 1. 已核实仓库元数据（2026-12-31，`api.github.com/repos/<o/r>`）

| 仓库 | ★ | license | archived | pushed_at | 分支 | 语言 | 最近 commit |
|---|---:|---|---|---|---|---|---|
| [harry0703/MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo) | 151599 | MIT | false | 2026-12-30T03:45:48Z | main | Python | `bcd9bdb78f` 2026-12-30 |
| [RayVentura/ShortGPT](https://github.com/RayVentura/ShortGPT) | 8314 | MIT | false | 2025-02-10T19:33:18Z | stable | Python | `b6fbd68997` 2025-02-10（**停更**） |
| [FujiwaraChoki/MoneyPrinter](https://github.com/FujiwaraChoki/MoneyPrinter) | 14374 | MIT | false | 2026-03-26T22:17:17Z | main | Python | `2a7c6bc6e8` 2026-03-26 |
| [FujiwaraChoki/MoneyPrinterV2](https://github.com/FujiwaraChoki/MoneyPrinterV2) | 32807 | **AGPL-3.0** | false | 2026-12-25T09:47:35Z | main | Python | UNVERIFIED |
| [remotion-dev/remotion](https://github.com/remotion-dev/remotion) | 82707 | NOASSERTION（自定义） | false | 2026-12-31T13:17:17Z | main | TypeScript | `d0edf5cc35` 2026-12-31 |
| [AcademySoftwareFoundation/OpenTimelineIO](https://github.com/AcademySoftwareFoundation/OpenTimelineIO) | 2198 | Apache-2.0 | false | 2026-12-18T19:13:56Z | main | C++ | `8d601ce3c8` 2026-12-18 |
| [motion-canvas/motion-canvas](https://github.com/motion-canvas/motion-canvas) | 21855 | MIT | false | 2026-07-02T20:01:32Z | main | TypeScript | `7b91435c30` 2026-07-02 |
| [midrender/revideo](https://github.com/midrender/revideo) | 4322 | MIT | false | 2026-07-15T22:43:55Z | main | TypeScript | `b5de67a009` 2026-07-15 |
| [Zulko/moviepy](https://github.com/Zulko/moviepy) | 15475 | MIT | false | 2026-08-26T06:17:08Z | master | Python | `211e4b15f6` 2026-08-26 |
| [m-bain/whisperX](https://github.com/m-bain/whisperX) | 27313 | BSD-2-Clause | false | 2026-12-24T18:56:49Z | main | Python | `46a4714dd5` 2026-12-24 |
| [SYSTRAN/faster-whisper](https://github.com/SYSTRAN/faster-whisper) | 27983 | MIT | false | 2026-12-21T12:13:34Z | master | Python | `e71ebec616` 2026-12-21 |
| [modelscope/FunClip](https://github.com/modelscope/FunClip) | 6752 | MIT | false | 2026-12-31T00:30:00Z | main | Python | `9c58016406` 2026-12-31 |
| [ZJU-REAL/Easel](https://github.com/ZJU-REAL/Easel) | 5699 | Apache-2.0 | false | 2026-12-21T08:52:00Z | main | Python | `8ade57b566` 2026-12-21 |
| [OpenMontageInc/OpenMontage](https://github.com/OpenMontageInc/OpenMontage) | 92199 | **AGPL-3.0** | false | 2026-12-28T19:48:41Z | main | Python | `cdf36a0758` 2026-12-24 |
| [browser-use/video-use](https://github.com/browser-use/video-use) | 32938 | MIT | false | 2026-10-08T22:17:01Z | main | Python | `43cfc56683` 2026-10-08 |
| [nexu-io/openmotion](https://github.com/nexu-io/openmotion) | 21849 | Apache-2.0 | false | 2026-12-31T04:39:22Z | main | TypeScript | `7390abc923` 2026-12-29 |
| [diffusionstudio/editor](https://github.com/diffusionstudio/editor) | 3728 | MPL-2.0 | false | 2026-12-21T09:29:47Z | main | TypeScript | UNVERIFIED |
| [HBAI-Ltd/Toonflow-app](https://github.com/HBAI-Ltd/Toonflow-app) | 26003 | MIT | false | 2026-12-31T12:46:20Z | **master** | TypeScript | UNVERIFIED |
| [waooAI/waoowaoo](https://github.com/waooAI/waoowaoo) | 15156 | NOASSERTION | false | 2026-09-21T10:39:25Z | main | TypeScript | UNVERIFIED |
| [YILS-LIN/short-video-factory](https://github.com/YILS-LIN/short-video-factory) | 6586 | **AGPL-3.0** | false | 2026-12-29T06:37:37Z | main | TypeScript | UNVERIFIED |
| [tandryukha/aidemo](https://github.com/tandryukha/aidemo) | 48 | MIT | false | 2026-12-29T10:15:54Z | — | TypeScript | UNVERIFIED |
| [FireRedTeam/FireRed-OpenStoryline](https://github.com/FireRedTeam/FireRed-OpenStoryline) | 3875 | Apache-2.0 | false | 2026-07-31T03:16:31Z | — | Python | UNVERIFIED |

核实结果：`Revideo` 的真实仓库是 `midrender/revideo`；`OpenTimelineIO` 的 org 是 `AcademySoftwareFoundation`；`modelscope/FunClip` 归属成立。

## 2. 许可证与商用注意点

- **Remotion**：两档许可（`LICENSE.md`）：个人、≤3 名员工的营利组织、非营利组织和评估用途免费；其余需要公司许可；“may not copy or modify Remotion code to sell, rent, license, relicense, or sublicense your derivative”。
- **AGPL-3.0**（OpenMontage、short-video-factory、MoneyPrinterV2）：以网络服务方式运行也会触发源代码提供义务，不适合直接嵌入闭源工作台。
- **MPL-2.0**（diffusionstudio/editor）：文件级 copyleft，可以嵌入，但修改文件需要开源。
- **NOASSERTION**（waoowaoo、Popost）：GitHub 未能识别具体许可，需读 LICENSE 原文后再判定。
- **ShortGPT**：MIT，但自 2025-02 起停更。

## 3. 上游 Easel @ `bb3c8ff0463f36c202454d74171682ba6e470cb1`（2026-10-12，作者 lidingm）

`skills/builtin` 共约 100+ 个目录；视频相关包括：`auto-short-video`、`video-production`、`video-editing`、`video-script`、`video-highlights`、`video-reframe`、`video-intro-outro`、`video-chapters`、`slideshow-video`、`short-drama`、`beat-sync-video`、`clipify`、`auto-subtitle`、`subtitle-translate`、`tts-voiceover`、`audio-mix`、`audio-editing`、`audio-denoise`、`audio-visualizer`、`ai-music`、`ai-video-gen`、`green-screen`、`multi-voice-dubbing`。

### 3.1 `auto-short-video`（一键短视频，音频先行）
`skills/builtin/auto-short-video/SKILL.md`：脚本与分镜（`video-script`，一句口播对应一个分镜）→ 画面（ai-image-gen / ai-video-gen / 图卡）→ 配音 `tts-voiceover` → 字幕 → BGM → 合成 → 交付。输出为 `outputs/主题名/final.mp4` 与 `assets/`。
合成命令：`python skills/builtin/auto-short-video/scripts/assemble.py assemble --storyboard <json> -o <mp4>`。
`assemble.py`（34,299 B）关键函数：`cmd_assemble`、`_make_shot_clip`、`_image_filter`、`_auto_srt`、`_srt_to_ass`、`wrap_caption`、`cmd_selftest`。storyboard 字段：`size`、`image_motion`（`ken-burns`/`static`）、`shots[{image|video, duration, caption, motion, audio_mode}]`、`narration`、`bgm`、`bgm_volume`、`subtitle`、`pad_mode`、`sfx[{file, at, volume}]`。**缺少 `duration` 时，按配音均分**；`image_motion` 默认 `ken-burns`，含文字的幻灯片则强制设为 `static`。渲染全部由 ffmpeg 完成（zoompan / pad / concat / sidechaincompress / subtitles）。

### 3.2 `video-production`（原片 → 包装级成片）
`SKILL.md`：九步流程、八件质量门和两道人工确认门。SDK 位于 `vendor/video-pipeline-sdk/`（含 `INTERFACE.md`、`PITFALLS.md`、`gates/`、`pipeline/`、`tools/`）。
`pipeline/RUNBOOK.md` 九步为：1 素材摸底 → 2 转录（`tools/transcribe.py`，本地 large-v3，逐词时间戳）→ 3 素材收集（stock，`assets/stock-ledger.json`，要求“零未看素材”）→ 4 SCENES（`scenes.json`，`check_dup` + `check_timeline`）→ 5 设计表（**用户点头才写码**）→ 6 写码（Remotion）→ 7 渲染级验证（`check_frames` / `check_transitions`）→ 8 Studio 预览（`npx remotion studio`；**未经用户确认不渲全片**）→ 9 全片渲染 + 交付（`check_meta` / `check_match` / `check_audio` / `check_sync`，`|偏移|≤15ms`）。交付五件套：`final.mp4`、`design-table.md`、`asset-match.md`、`gate-report.md`、`sources.json`。
`pipeline/run.py` 阶段常量 `STAGES = ingest, transcribe, scenes, design-table, scaffold, build, verify, preview, render, deliver`；`CHECKPOINTS = {design-table: checkpoint-1, preview: checkpoint-2}`；状态文件 `run-state.json`（version 0.3.3）。
`gates/`：`check_dup.py`（同一 `(slot, form, variant)` 在全片重复即 FAIL；相邻 `transition` 相同即 FAIL）、`check_timeline.py`（`min-dur` 默认 0.8s，`max-gap` 默认 0.6s）、`check_transitions.py`（切点 `±4` 帧，覆盖率 ≥6% 才算可感知）、`check_layout.py`（`min_margin` 默认 104，非声明重叠 FAIL）、`check_frames.py`（variance/bright/color 断言）、`check_audio.py`（`max≥-3dB`，`mean≥-20dB`）、`check_meta.py`、`check_match.py`、`aggregate.py`。

## 4. 候选项目可用的接入方式（从代码或 README 确认）

- **MoneyPrinterTurbo**：WebUI（`mpt webui` / Streamlit）、FastAPI（`python main.py`，`/docs`）、CLI（`cli.py --video-subject`、`--batch-file`）、pip 包 `mpt`、Docker、桌面端。REST 路由见 `app/controllers/v1/video.py`（`POST /videos`、`/subtitle`、`/audio`、`GET /tasks/{task_id}`，支持 `stop_at=audio|subtitle|video`）。`app/services/video.py` 的 `combine_videos` 先读取配音时长，再裁剪/循环素材；另有 `generate_video`、`render_image_zoom_video`。所以它采用音频先行结构。
- **ShortGPT**：Gradio WebUI（`runShortGPT.py`，:31415）和 Docker；引擎类 `ContentShortEngine`、`ContentVideoEngine`、`ContentTranslationEngine`、`EditingEngine`；已停更。
- **FunClip**：Gradio WebUI（`funclip/launch.py`，:7860）和 CLI（`funclip/videoclipper.py --stage 1|2`）；FunASR 提供词级时间戳；输出 SRT，可用 Pillow 烧录字幕。
- **whisperX**：CLI `whisperx … --highlight_words True`；API `load_model / load_align_model / align / assign_word_speakers`；提供词级时间戳、说话人区分和 VAD。
- **faster-whisper**：CTranslate2 后端，Python API；也是 Easel `transcribe.py` 的依赖。
- **OTIO**：Python `otio.adapters.read_from_file()`、`Timeline.find_clips()`；内置适配器只有 `otio_json`、`otioz`、`otiod`（`src/py-opentimelineio/opentimelineio/adapters` 实测）；README 另外提到 Final Cut Pro XML、AAF、CMX 3600 EDL。
- **Remotion**：CLI（`npx create-video@latest`、`npx remotion studio`、`npx remotion render`）；`packages/player` 导出 `Player`、`Thumbnail` 组件；框架原语 `Sequence`、`Track`、`Series`、`AbsoluteFill`、`useCurrentFrame`、`Audio`、`Video`、`OffthreadVideo`；时间由 `from` / `durationInFrames` / `trimBefore` / `playbackRate` 表示。
- **Revideo**：`npm init @revideo@latest`、`makeScene2D`、`renderVideo()`、React `<Player/>`。
- **Motion Canvas**：monorepo 11 个包（`core`、`2d`、`player`、`ui` 编辑器、`vite-plugin`、`create`）；README 未给出产品 CLI 或导出命令（导出行为 `NOT_RUN`）。
- **OpenMontage**：用 coding agent 作为编排器（`AGENT_GUIDE.md`、`PROJECT_CONTEXT.md`）；`python -m backlot open`；固定流程 `research → proposal → script → scene_plan → assets → edit → compose`；`schemas/artifacts/` 含 21 个 JSON Schema，包括 `scene_plan`、`edit_decisions`、`action_timeline`、`asset_manifest`、`proposal_packet` 等；`pipeline_defs/` 下有 13 个 YAML（`animated-explainer`、`screen-demo`、`cinematic` 等）；stage 级字段 `checkpoint_required`、`human_approval_default`、`review_focus`、`success_criteria`。
- **video-use**：以 agent skill 形式注册在 `~/.claude/skills`；流程为 `Transcribe → Pack → LLM Reasons → EDL → Render → Self-Eval`；用 `takes_packed.md` 和 `timeline_view` PNG 让模型“看”素材；输出 `edit/final.mp4`；需要 ElevenLabs key。
- **openmotion**：Skills、MCP（本地 stdio 的 `npm run mcp`，云端 `/mcp` OAuth 2.1）和 CLI（`openmotion setup --host`）；渲染用 Chromium+Puppeteer 再交给 FFmpeg；`Motion.md` 是说明层，并非 JSON。
- **diffusionstudio/editor**：CLI `diffusion`（`open/probe/filmstrip/waveform/transcribe/capture/check/render` 等，与 MCP 工具同名）；项目由 JSX 组成（`<stage>/<scene>`，`start`/`end`，每个元素都有 `id`）；`@diffusionstudio/encoder` 用 mediabunny 离线编码。
- **aidemo**：CLI `aidemo init|voice|record|captions|compose|render|validate|mcp …`；`storyboard.json` 为 `{title, zoom, scenes[{id, narration, actions[{op,target,text,…}]}]}`；用 Playwright 驱动 Chrome 录屏、Local/OpenAI TTS 和 Whisper 字幕，再用 ffmpeg 合成。
- **FireRed-OpenStoryline**：MCP（`python -m open_storyline.mcp.server`）、CLI `cli.py`、Web UI（uvicorn :8005）、Docker、Agent Skills；MoviePy+FFmpeg+LangChain。
- **MoneyPrinter / MoneyPrinterV2**：README 未在本次核对（`UNVERIFIED`），仅核实元数据。
- **Toonflow-app**：默认分支是 `master`，README 抓取 404（`UNVERIFIED`），仅核实元数据与描述。

## 5. 剪辑结构纠正

### a) 分镜在哪一步产生？
证据显示三种模式：
1. **素材先行**（Easel `video-production` 步骤 1–4；video-use）：必须先有真实音频或视频，用 ASR 给出逐词时间戳，`scenes.json` / EDL 由真实语音切分得到，时间来自真实媒体。
2. **计划先行**（OpenMontage `pipeline_defs/screen-demo.yaml`：`script` → `scene_plan` → `assets` → `edit`）：`scene_plan.scenes[]` 含 `id/type/description/start_seconds/end_seconds`，还有 `shot_language`（`shot_size`/`camera_movement`/`lens_mm`/`lighting_key`/`depth_of_field`/`color_temperature`）、`narrative_role`、`transition_in/out`、`required_assets[{type,description,source}]`；配音在 `edit` 阶段才用 `audio.narration.segments[{asset_id,start_seconds}]` 定位。
3. **音频先行**（MoneyPrinterTurbo：先 `generate_video`，再由 `combine_videos` 读取配音时长裁素材；Easel `auto-short-video`：“缺少 duration 时按配音均分”）。

**结论**：只有“纯口播 + 图卡”这类格式适合音频先行。凡是含真实素材或屏幕演示的线，正确做法是：**文案 → 分镜（scene_plan：画面类型、素材来源、意图时长和 narrative_role）→ 配音 → 时间对齐（retime：用词级时间戳把意图时长重算为真实 in/out 点）→ edit_decisions**。分镜必须在配音前产生，否则镜头边界会由音频决定，失去叙事意图。OpenMontage 与 Easel 分别用“分镜先于 asset/edit”和“checkpoint-2 前必须逐场静帧”从两端证明这一点。

### b) 素材获取在文案锁定前还是后？
- 先做**可行性**，后做**采集**：OpenMontage 会先探测素材（resolution/codec/audio/duration）再开始创意规划；`scene_plan.required_assets[].source` 是枚举 `generate|source|provided|record`，也就是“这条线要拿什么素材、从哪来”必须写进分镜。
- Easel 的顺序是素材摸底（步骤 1）→ 转录（步骤 2）→ 素材收集（步骤 3）→ SCENES（步骤 4）→ 设计表（步骤 5），并要求“零未看素材”“素材必须匹配台词”。
- 所以：**文案锁定前必须完成素材可行性与权利核验**（能否拍到、能否授权、是否已有录屏），**锁定后才做下载/生成**。素材约束会反向改写文案，因为一条需要“真实后台录屏”的口播，如果拿不到或权利不清，编辑阶段只能退化成图卡或 AI 图，那正是翻页感的来源。

### c) 为什么线性拼槽位会产生“翻页感/AI味”，正确结构里运动/转场/画中画/演示/音画同步在哪进入？
结构原因：在“一句口播 = 一个素材 = 一个固定槽位 + 一种默认运动”的模型里，转场只能是音频边界上的硬切，运动只能是 `static` / `ken-burns`，没有字段可表达第二层、时间偏移或转场时长。
上游如何把它当作关键检查项：
- Easel `check_dup.py`：全片任意 `(slot, form, variant)` 重复即 FAIL，相邻相同转场即 FAIL。
- Easel `check_transitions.py`：切点 ±4 帧的像素变化覆盖率必须 ≥6%。
- Easel `check_timeline.py`：场景短于 0.8s、间隙大于 0.6s 即 FAIL。
- Easel `check_layout.py`：默认 104px 边距、未声明的重叠即 FAIL、单一焦点。
- OpenMontage `edit_decisions.schema.json`：`transitions[{type,at_seconds,duration_seconds}]`、`overlays[{asset_id,start_seconds,end_seconds,position,animation,opacity}]`、`audio.music.ducking{enabled,threshold_db,reduction_db,attack_ms,release_ms}`、`audio.sfx[{asset_id,start_seconds,volume}]`、`transform{scale,position,animation,crop}`、`cursorStartAt`、`screenshotSteps`、`slideshow_risk_score{verdict: strong|acceptable|revise|fail}`，这些都与 `cuts[]` 同级，属于 EDL 的一等字段。
- Remotion 用 `Sequence` / `Track` / `AbsoluteFill` / `Audio` 让重叠轨道、画中画和 L-cut / J-cut 成为原生表达。

**结论**：运动、转场、叠层、演示（cursor / zoom / crop）、音效、ducking 必须在 **edit_decisions（剪辑决策表）** 阶段写入数据模型，再由各渲染器翻译；不能在渲染器里按槽位默认。

### d) 中间表示与审稿节点
- **IR 选型**：对外交换可用 OTIO（Apache-2.0，`.otio` JSON，`Timeline/Clip/RationalTime`，内置 `otio_json/otioz/otiod`）；**内部主契约建议用自有 JSON**，参照 OpenMontage 的 `scene_plan.schema.json`（计划）和 `edit_decisions.schema.json`（可渲染 EDL，含 `render_runtime: remotion|hyperframes|ffmpeg`），并用 `asset_manifest.schema.json` 绑定素材与权利；video-use 的 EDL 文本契约可作为最小实现参照。
- **审稿节点及各节点成本**：Easel 的 checkpoint-1（设计表确认，“用户点头才写码”）和 checkpoint-2（预览静帧确认，“没有用户确认就不渲全片”）说明最省钱的节点是文案 → **静帧 animatic** → 粗剪 → 精剪；OpenMontage 的 `default_checkpoint_policy: guided`、`human_approval_default` 在 idea/script/scene_plan/assets/publish 为 true（edit、compose 默认 false），也说明应把人工审前移到计划与素材，而不是成片。

## 6. 修正后的目标生产阶段图（含回环）

```
0 选题/证据 gate
   ↓
1 调研+素材可行性（probe 时长/分辨率/权利；scene_plan.required_assets 草案）
   ↓  [回环 1→2：素材不可得 → 改写文案]
2 文案定稿（creator voice 权威）
   ↓
3 Storyboard / scene_plan（type / source / narrative_role / 意图时长 / shot_language / transition 意图）
   ↓  [人审 A：设计表/分镜表，最便宜]
4 Voice（逐句 TTS + 词级时间戳）
   ↓
5 Alignment / Retime（词级时间戳 → 真实 in/out 点；★回环 5→3：某句改/删）
   ↓
6 素材采集（按 required_assets.source：record / source / provided / generate；账本登记）
   ↓  [人审 B：素材对位表 asset-match]
7 Edit Decisions（cuts / transitions / overlays / audio(sfx,bgm,ducking) / subtitles / transform）
   ↓
8 Animatic（静帧或低清预览）
   ↓  [人审 C：animatic]
9 Render（★逐镜头可重渲：只替换失败镜头素材/决策）
   ↓
10 QC gates（frames / transitions / timeline / layout / audio / sync）
   ↓  [★回环 10→9 只重渲失败镜头；10→7 改决策；10→3 改分镜]
11 人审成片 → 12 交付回执
```

## 7. 各阶段 GitHub 项目填充表

| 阶段 | 首选 | 备选 | 为什么 | 接入方式 | 风险 |
|---|---|---|---|---|---|
| 词级时间戳 / 对齐 | **whisperX**（BSD-2） | faster-whisper（MIT）、FunClip（MIT） | 词级时间戳是 retime 的前提；whisperX 还提供 diarization | CLI / Python API（`let_r`） | 首次下载模型；diarization 需要 HF token |
| 计划与 EDL 契约 | **自有 JSON Schema**（参照 OpenMontage 架构，**不引 AGPL 代码**） | OTIO（Apache-2.0）作对外交换 | scene_plan 与 edit_decisions 需覆盖叠层、ducking 和演示 | 纯数据文件 | 需要自建；不要复制 AGPL 源码 |
| 动态渲染 | **Remotion**（已有本地 pin） | HyperFrames（本地）、Easel `assemble.py`（ffmpeg 兜底） | Track 与 Sequence 原生支持叠层和转场 | `npx remotion studio/render` | **自定义许可**：>3 名员工需公司许可，不得再分发 |
| 浏览器预览 | `@remotion/player`（`Player` / `Thumbnail`） | Revideo `<Player/>`、Motion Canvas 编辑器 | 与渲染共用同一文档 | React 组件 | 预览与成片一致性需自测 |
| 屏幕演示录制 | **aidemo**（MIT） | — | `storyboard.json` 声明式 actions + Playwright 录屏 + 自动 zoom，可确定性重放 | `aidemo record/voice/captions/compose/render`、MCP | 小项目（48★）；需要本机 Chrome |
| Agent 剪辑 | **video-use**（MIT） | diffusionstudio/editor（MPL-2.0）、openmotion（Apache-2.0） | EDL 契约 + 渲染后自评，最贴合“coding agent 驱动” | Skill + `templates` 文件 | video-use 依赖 ElevenLabs；openmotion 重 JSON 契约未公开 |
| 对标复刻 | openmotion（Apache-2.0） | Popost（NOASSERTION） | 参考视频 → 可编辑工程 | Skills/MCP | 抽取由 agent 主观完成，无 CV 基准 |
| 字幕/剪辑 | FunClip（MIT） | 自有 ASS（Easel `_srt_to_ass`） | FunASR 词时间戳 + SRT | CLI / Gradio | LLM 切片按需启用 |
| 端到端一键短片（**仅对照，不推荐作为主链路**） | MoneyPrinterTurbo（MIT） | ShortGPT（停更）、MoneyPrinterV2（AGPL-3.0）、short-video-factory（AGPL-3.0） | 展示“音频先行且没有分镜层”的现状 | WebUI/API/CLI | 许可证与“翻页感”问题 |
| 大规模平台参考 | Toonflow-app（MIT，26k★） | waoowaoo（NOASSERTION） | 画布 + agent + 资产管理的形态 | `master` 分支；README `UNVERIFIED` | 未读源码，`NOT_RUN` |

## 8. NOT_RUN / UNVERIFIED 清单

- 所有仓库代码均未在本地运行：**NOT_RUN**。包括 Remotion 渲染、whisperX、FunClip、aidemo、openmotion MCP、OpenMontage backlot。
- 未核实的字段：`MoneyPrinterV2`、`diffusionstudio/editor`、`Toonflow-app`、`waoowaoo`、`short-video-factory`、`aidemo`、`FireRed-OpenStoryline` 的最近 commit SHA；`Toonflow-app` 的 README 内容；`MoneyPrinter`（V1）的 README；Remotion `packages/player/package.json` 中的 license 字段；Motion Canvas 的实际导出命令；Easel `skills/builtin/auto-short-video/EASEL-META.md`。
- 本报告文件**未创建**（Write 被 hook 阻断），需在 hook 修复后落盘到 `research/video-workbench/R1-github-video-pipeline-practices.md`。

---

**最关键的 5 条结构纠正结论**：① 分镜先于配音，配音后做 retime，而不是音频先行切槽位；② 素材可行性与权利必须先于文案锁定核验，采集放在计划批准之后；③ 转场、叠层、演示、SFX/ducking 必须成为 edit_decisions 一等字段，而不是渲染器里的槽位默认；④ 用 scene_plan、edit_decisions、asset_manifest 三层 JSON 解耦计划与渲染器（`render_runtime` 锁定），OTIO 只做对外交换；⑤ 人工审前移到分镜表和静帧 animatic，并支持“只重渲失败镜头”的回环。
