---
status: experiment
canonical: false
issue: "none"
date: 2026-12-20
task_status: PENDING
---

# Easel 能力使用盘点与未接入能力待处理清单（2026-12-20）

> **状态：待处理事项（PENDING）/ 未开始执行。**
> 本文件记录一次只读调研：Easel v0.3.0 有什么能力、本仓库实际用了哪些、哪些尚未使用但后续可能用到。
> 它是**待处理清单与事实记录**，不是接入完成、不是执行授权、不是审批，也不是发布依据。未被本文使用的能力不因出现在本文中而获得任何权限。

| 项 | 值 |
|---|---|
| 核对日期 | 2026-12-20 |
| Issue | 尚未建立（front matter 为 `issue: "none"`；推进任一项前按 §4 规则建 Issue） |
| 代码基线 | 当前检出 `feat/251-m2-bundle-draft-entry` @ `0a0e29a0`（工作区另有未提交改动；不是 `main` 发布态声明） |
| Easel pin | v0.3.0 / `bb3c8ff0463f36c202454d74171682ba6e470cb1`；树摘要 `c26fc96a653c0ff25ef3bc7486eee372c81f44e67d5ff2c30f1786c63c7d4ec8`；布局 `skills/builtin`（来源：`runtime/easel-pins.json`、`runtime/easel.lock.json`） |
| 调研范围 | `scripts/`、`src/contentops/`、`config/`、`runtime/`、`extensions/`、`.runtime/easel-v030/` 与相关文档的只读检查 |
| 未执行 | 未运行测试/渲染/付费调用/平台发布/真实 Agent；未修改 Easel 上游；未改变 `runtime/easel-pins.json` 或 `runtime/easel.lock.json` |
| 关联地图 | `.runtime/easel-v030/docs/skill-function-mapping.md`（Easel 上游能力地图，114 个内置 Skill） |
| 旧文档提示 | `docs/EASEL-CAPABILITY-INVENTORY.md` 是 2026-11-02、v0.2.1 时期的旧快照；当前以本文件、`runtime/easel-pins.json` 与当前代码为准 |

---

## 1. Easel v0.3.0 能力总览

- **114 个内置 Skill**（`skills/builtin/`）：基础 6、发现 9、策划 16、创作 52、发布 20、归因 11。
- **51 个共享脚本**（`skills/shared/scripts/*.py`），另有各 Skill 自带脚本。
- **非 Skill 能力**：Web 工作台（`web/app.py` + 前端）、账号画像（`profiles/` 六文件）、OpenClaw Agent / Gateway / CLI、平台登录与发布通道。
- **许可**：Apache-2.0；例外是随树 vendored 的 `skills/builtin/gzh-design/`，为 AGPL-3.0（见 `runtime/easel-pins.json`）。代码许可存在不等于具体产出有权利或商业授权；权利仍按本仓权利门处理。

| 层 | 数量 | 能力范围 |
|---|---:|---|
| 基础 | 6 | 素材归档、批处理、账号查询、画像构建/管理、模板库 |
| 发现 | 9 | 热榜、行业资讯、RSS、算法动态、竞品、内容缺口、UGC、跨平台差异、节日节点 |
| 策划 | 16 | 账号诊断、受众、人设/声音、定位、选题矩阵与评分、Hook、大纲、日历、活动/直播/系列 |
| 创作 | 52 | 文案/脚本、卡片/海报/信息图/图表/报告/导图、AI 图/视频/音乐、配音/克隆/多角色、字幕/翻译/章节、剪辑/切片/横竖转换/片头片尾/相册/卡点/波形 |
| 发布 | 20 | 质量门、风险扫描、SEO、发布清单、排期、通知、评论运营、跨平台复用，以及小红书/抖音/快手/知乎/B站/视频号/公众号的登录与发布 |
| 归因 | 11 | ROI、评论洞察、数据记录、复盘、帖子评分、发布分析、月度复盘、策略建议、日历回写 |

---

## 2. 本仓库已经使用的 Easel 能力

**实际执行的 Easel 上游脚本共 6 个**（全部由本仓适配器以子进程方式调用，不 import、不改上游）；另有 1 个脚本仅做存在性检查、1 个宿主与画像投影、1 个 Skill 发现入口。

| 能力 | Easel 上游入口 | 本仓调用点 | 实际状态与边界 |
|---|---|---|---|
| 视频合成 | `skills/builtin/auto-short-video/scripts/assemble.py` | `scripts/assemble_easel.py`；由 `scripts/run_v1.py`、`scripts/m5_production.py`、`src/contentops/workflow/m5_compose_stage.py`、`scripts/build_golden_variant_ab.py` 使用 | 已接入并实际调用。字幕字段先剥离，再由本仓单独烧录（绕开上游 Windows 路径缺陷）；上游未修改 |
| TTS 配音 | `skills/shared/scripts/tts.py` | `scripts/run_v1.py` | 已接入，**仅 V1 路径**（edge-tts）；M5 旁白走本仓 Windows SAPI / MiniMax，不调用此脚本 |
| 卡片 HTML→PNG | `skills/shared/scripts/render_card.py` | `src/contentops/graphic/cards.py`、`scripts/render_cards.py`、`scripts/package_code_animation_sample.py` | 已接入。它同时是 `card-quote`、`card-xiaohongshu`、`comparison-card`、`poster-hero`、`data-report`、`xhs-note-creator` 等 Skill 的共用渲染器；**仅渲染器被本仓使用，这些 Skill 的模板与工作流未使用** |
| 卡片密度门 | `skills/builtin/card-design/scripts/card_audit.py` | `src/contentops/graphic/cards.py`、`scripts/render_cards.py`、`scripts/package_code_animation_sample.py` | 已接入 |
| 公众号 HTML 校验 | `skills/builtin/gzh-design/scripts/validate_gzh_html.py` | `src/contentops/graphic/articles.py`、`scripts/render_article.py`；`scripts/production_gates.py` 检查其存在性 | 已接入 |
| 公众号预览包装 | `skills/builtin/gzh-design/scripts/wrap_preview.py` | `src/contentops/graphic/articles.py`、`scripts/render_article.py` | 已接入 |
| 公众号组件 lint | `skills/builtin/gzh-design/scripts/component_lint.py` | `src/contentops/graphic/articles.py` | **仅检查文件存在**；当前未实际执行 |
| 工作台宿主 | `web/app.py` | `src/contentops/easel/host.py`、`scripts/easel_host.py` | loopback + guard；生产宿主只读，workbench 另有离线脚手架（`--offline-tasks-only`）；**真实 Agent、Gateway、浏览器 E2E 均未验证** |
| 账号画像 | `profiles/<account>/` 六文件 | `scripts/easel_profile.py` | 由 `config/accounts/*.json` 投影生成（`x-superplay-1024`、`x-superplay-future-intelligence`）；是生成产物，不是第二真相源 |
| Skill 发现 | 114 个 Skill 的 front matter | `scripts/skill_route.py` | 只读发现；每次解析都带 `execution_authorized: false`；`runtime/skill-registry.json` **没有声明任何 Easel Skill** |
| `video-script` 调优覆盖 | `extensions/easel-workbench/skills/builtin/video-script/`（`SKILL.md` + `references/benchmark-playbook.md`） | 登记在 `runtime/easel-workbench-overlay.json` | 仅保存为 overlay 源；当前生产流水线不执行该 Skill |

共享脚本层面：51 个 `skills/shared/scripts/*.py` 中，本仓直接调用的只有 `tts.py` 与 `render_card.py` 这 2 个；其余 49 个目前未调用。

> **运行树状态（2026-12-20 迁移后）：** `assemble.py`、V1 `tts.py` 以及卡片/文章/宿主默认路径现在都解析到唯一运行时 `.runtime/easel-v030`（v0.3.0，`skills/builtin`）。原 v0.2.1 回滚树、按引擎来源记录与切换记录已移除；`scripts/render_cards.py`、`scripts/render_article.py`、`scripts/package_code_animation_sample.py`、`scripts/make_content.py`、`scripts/production_gates.py` 的默认根均已更新。下文表格中的 `skills/builtin/...` 即当前唯一上游入口。

---

## 3. 114 个内置 Skill 使用状态总表

状态图例：

- **已用**：已实际调用该能力对应的上游脚本（仅脚本级，不代表采用完整 Skill 工作流）。
- **待处理**：未接入；登记为后续可能评估/接入的待处理事项（见 §4）。
- **重叠**：未接入；本仓已有对应机制，不建议重复接入（可作为方法/清单参考）。
- **受限**：未接入；涉及发布、登录、账号数据、付费、外部 API、模型下载或 Agent 隔离，当前不纳入常规接入。
- **排除**：本仓运营决定不纳入（小红书图文线，2026-11-09 排除）。

### 3.1 基础（6）

| Skill | 状态 | 说明 |
|---|---|---|
| `asset-manager` | 重叠 | 本仓已有媒体 manifest、产物与输出根路径规则 |
| `batch-process` | 待处理 | 批量图片/视频/音频处理（本地脚本，委派 ops 脚本） |
| `skill-my-account` | 受限 | 需已登录平台的账号数据 |
| `skill-profile-builder` | 重叠 | 账号 DNA 与 `scripts/easel_profile.py` 投影已覆盖 |
| `skill-profile-manager` | 重叠 | 同上 |
| `template-library` | 重叠 | 本仓已有 `templates/` 与 Bundle 模板机制 |

### 3.2 发现（9）

| Skill | 状态 | 说明 |
|---|---|---|
| `skill-algorithm-updates` | 待处理 | 平台规则动态；需核实来源与时效，当前无抓取脚本接入 |
| `skill-competitor-analysis` | 重叠 | 本仓有 `editorial_peers.py` 等方法；真实数据来源需另行授权 |
| `skill-content-gap-analysis` | 重叠 | 与 `editorial_ops.py` 的选题/矩阵规划覆盖相近 |
| `skill-cross-platform-diff` | 待处理 | 跨平台内容差异分析（提示词型），可作策划参考 |
| `skill-event-calendar` | 待处理 | 节点日历；带本地 `lunar.py` 脚本，可做提前选题 |
| `skill-news-intelligence` | 重叠 | 本仓 `editorial_feeds.py` 已支持 RSS/Atom/JSON Feed 导入 |
| `skill-rss-aggregator` | 重叠 | 同上 |
| `skill-trending-topics` | 重叠 | 本仓 `hotspots/`、TrendRadar 等 15 源已覆盖 |
| `skill-ugc-discovery` | 待处理 | UGC 发现；需要合法联网来源与授权，接入前先核实 |

### 3.3 策划（16）

| Skill | 状态 | 说明 |
|---|---|---|
| `skill-account-diagnosis` | 重叠 | 本仓 `editorial_diagnostics.py`、学习回路等已有 |
| `skill-article-outline` | 待处理 | 长文大纲（知乎/公众号）；提示词型，需人工审 |
| `skill-audience-profiler` | 重叠 | 账号 DNA 的受众字段已覆盖 |
| `skill-brand-onboarding` | 重叠 | 账号 DNA 创建流程已覆盖 |
| `skill-campaign-planner` | 待处理 | 活动/大促策划参考；非当前核心 |
| `skill-carousel-planner` | 待处理 | 轮播图文分页结构规划 |
| `skill-collab-proposal` | 待处理 | 商单/联名策划参考；非当前核心 |
| `skill-content-calendar` | 重叠 | 本仓 `editorial_ops.py` 日历/系列已覆盖 |
| `skill-content-matrix` | 重叠 | 本仓策划/选题机制已覆盖 |
| `skill-content-strategy` | 重叠 | 账号 DNA 与策略文档已覆盖 |
| `skill-hook-generator` | 待处理 | Hook 变体清单（提示词型），可用于文案评审参考 |
| `skill-livestream` | 待处理 | 直播方案参考；非当前核心 |
| `skill-positioning-analysis` | 重叠 | 本仓定位/账号 DNA 已覆盖 |
| `skill-topic-evaluator` | 重叠 | 本仓 `editorial_ops.py` 评分与内容路由已覆盖 |
| `skill-trend-rider` | 重叠 | 本仓热点路由 / Brief 已覆盖 |
| `skill-voice-builder` | 待处理 | 个人声音画像；需与现有表达语料/账号 DNA 对照后再决定 |

### 3.4 创作（52）

| Skill | 状态 | 说明 |
|---|---|---|
| `ai-image-gen` | 受限 | 联网/付费生成；本仓已有 MiniMax 图片与权利门，不重复接入 |
| `ai-music` | 受限 | 联网/付费生成 |
| `ai-video-gen` | 受限 | 联网/付费生成；本仓已有 MiniMax H3 通道 |
| `audio-denoise` | 待处理 | 本地 `audio_ops.py` 降噪 |
| `audio-editing` | 待处理 | 本地音频裁剪/转码/响度归一化等 |
| `audio-mix` | 待处理 | 本地 `audio_mix.py`：旁白 + BGM 混音与 ducking；可与现有 BGM 流程对照 |
| `audio-visualizer` | 待处理 | 本地 `audio_viz.py`：口播/音乐波形视频 |
| `auto-short-video` | 已用 | `assemble.py` 被 `assemble_easel.py` 调用；仅合成脚本，未运行整个“一句话出片”Skill |
| `auto-subtitle` | 待处理 | `asr.py` 语音转字幕；首次需下载 faster-whisper 模型（联网/代理） |
| `beat-sync-video` | 待处理 | 本地 `beatsync.py` 音乐卡点（librosa） |
| `card-design` | 已用 | `card_audit.py` 密度门已接入；其完整设计系统未单独跑 |
| `card-quote` | 待处理 | 16:9 金句/数据卡模板；共用 `render_card.py` 已接，模板流程未接 |
| `card-xiaohongshu` | 排除 | 本仓 2026-11-09 已将小红书图文线排除在图文工作流之外 |
| `chart-visualization` | 受限 | 调用 AntV 远程 API 产出图片 URL（联网） |
| `clipify` | 待处理 | 长视频切片 + 竖版 + 字幕（本地脚本；需按实际语种验证） |
| `comparison-card` | 待处理 | 对比图/一图流模板；共用渲染器已接 |
| `copywriting` | 重叠 | 本仓文案轨道（`x-superplay-copy-orchestrator` 等）已覆盖 |
| `data-report` | 待处理 | CSV/Excel/JSON → 本地自包含 HTML 报告（`report.py`） |
| `doc-convert` | 待处理 | Markdown → HTML/PDF/长图（本地；PDF/PNG 需 playwright + chromium） |
| `ecom-details-image` | 受限 | 外部生图 API（apimart.ai） |
| `green-screen` | 待处理 | 本地 `chromakey.py` 绿幕/换背景 |
| `gzh-design` | 已用 | `validate_gzh_html.py` + `wrap_preview.py` 已接入；`component_lint.py` 仅存在性检查；排版生成流程未直接用 |
| `image-editing` | 待处理 | 本地 `image_ops.py`：缩放/裁剪/压缩/水印等 |
| `image-enhance` | 待处理 | 本地 `img_enhance.py`：Lanczos 放大、去噪、锐化 |
| `infographic` | 待处理 | 本地信息图（AntV DSL HTML）或 GIF 图表（`gif_chart.py`） |
| `meme-generator` | 待处理 | 本地 `meme_ops.py` |
| `mindmap` | 待处理 | 本地 `mindmap.py`：MD → HTML；PNG 需 playwright + CDN |
| `multi-voice-dubbing` | 受限 | 涉及 TTS / voice clone 服务与授权 |
| `novel-writer` | 待处理 | 长篇/网文写作（非当前主线，按需） |
| `paper-explainer` | 待处理 | 论文解读；需核实 arXiv/MinerU 等外部来源与网络依赖 |
| `post-formatter` | 重叠 | 文案结构框架；本仓文案/质量门已覆盖，可作写法参考 |
| `poster-hero` | 待处理 | 1080×1920 海报模板；共用 `render_card.py` 已接 |
| `remove-bg` | 受限 | 需下载 rembg 模型（联网） |
| `short-drama` | 受限 | 涉及 AI 视频生成与付费/权利问题 |
| `slideshow-video` | 待处理 | 本地 `slideshow.py`：图片 → Ken Burns 视频 |
| `social-content` | 重叠 | 通用社媒文案；本仓文案轨道已覆盖 |
| `style-transfer` | 待处理 | 文案风格迁移（提示词型），可作改稿参考 |
| `subtitle-translate` | 待处理 | 本地 `subtitle_ops.py`：字幕解析/翻译合并/烧录；翻译由 LLM 做 |
| `text-condenser` | 待处理 | 字数剪裁/摘要（提示词型）；本地 `wordcount.py` 可做硬校验 |
| `text-polisher` | 待处理 | 去 AI 感/润色参考；需与本仓文案审核门配合，不给审批权 |
| `tts-voiceover` | 已用 | `tts.py` 仅在 V1 被调用；云 TTS provider 未用 |
| `video-chapters` | 待处理 | 章节/时间戳目录；依赖 ASR |
| `video-editing` | 待处理 | 本地 `video_ops.py`：裁剪/拼接/变速/抽帧/压缩等 |
| `video-highlights` | 待处理 | 本地 `highlight_cut.py` + ASR/librosa：长视频切片 |
| `video-intro-outro` | 待处理 | 本地 `intro_outro.py`：片头/片尾卡片与拼接 |
| `video-production` | 重叠 | 上游整片产线；本仓 M5 已是主产线，不接第二套 |
| `video-reframe` | 待处理 | 本地 `reframe.py`：横竖转换/模糊填充/人脸裁切 |
| `video-script` | 重叠 | 本仓已保存其调优 overlay；生产流水线不执行该 Skill |
| `video-strategy` | 重叠 | 本仓策略/脚本机制已覆盖 |
| `video-to-article` | 待处理 | 口播/视频转图文（依赖 ASR） |
| `voice-clone` | 受限 | 需授权/付费/权利；本仓已有自己的 MiniMax 声音克隆路径，不接上游脚本 |
| `xhs-note-creator` | 排除 | 本仓 2026-11-09 已排除小红书图文线 |

### 3.5 发布（20）

| Skill | 状态 | 说明 |
|---|---|---|
| `skill-bilibili-upload` | 受限 | 真实发布被本仓 guard/driver 拒绝；平台状态 `PLANNED` |
| `skill-channels-upload` | 受限 | 同上 |
| `skill-community-ops` | 待处理 | 评论运营/危机回复话术参考；与 X 运营规则部分重叠，不自动发送 |
| `skill-content-repurposing` | 待处理 | 跨平台内容改编参考 |
| `skill-cross-platform-publish` | 受限 | 跨平台发布被拒绝 |
| `skill-douyin-upload` | 受限 | 发布被拒绝；抖音保持拒收 |
| `skill-kuaishou-upload` | 受限 | 发布被拒绝 |
| `skill-persona-check` | 待处理 | 人设一致性检查参考（提示词型）；不自动批准 |
| `skill-publish-checklist` | 待处理 | 发布前检查清单参考；可对照现有门禁，不替代 |
| `skill-publish-notify` | 受限 | 外部 webhook/通知 |
| `skill-publish-scheduler` | 受限 | 发布排期自动化；本仓只做人工发布与本地规划 |
| `skill-quality-gate` | 重叠 | 本仓 `production_gates.py`、QC、人工审核门已覆盖 |
| `skill-risk-scanner` | 重叠 | 本仓 `rights_gate`、pre-copy research 已覆盖；可参考其检查项 |
| `skill-seo-quality` | 待处理 | 平台搜索优化检查项参考 |
| `skill-short-link` | 受限 | 外部短链服务 |
| `skill-wechat-publisher` | 受限 | 发布；本仓公众号路径只到草稿且需运营授权，不走上游发布 Skill |
| `skill-xhs-comment-reply` | 受限 | 账号评论操作 |
| `skill-xhs-publisher` | 受限 | 发布被拒绝 |
| `skill-zhihu-answer` | 受限 | 发布被拒绝；知乎仍为 `PLANNED` |
| `skill-zhihu-publisher` | 受限 | 发布被拒绝 |

### 3.6 归因（11）

| Skill | 状态 | 说明 |
|---|---|---|
| `roi-calculator` | 待处理 | 本地 `calc.py` ROI 计算；有投放数据时才需要 |
| `skill-comment-insights` | 待处理 | 本地 `comment_insights.py` 评论分析；数据来源需授权 |
| `skill-content-calendar-log` | 重叠 | 本仓 `editorial_ops.py` 日历已覆盖 |
| `skill-content-postmortem` | 重叠 | 本仓 `x_learning_loop.py`、`editorial_diagnostics.py` 等已覆盖 |
| `skill-data-tracker` | 重叠 | 本仓指标记录/学习回路已覆盖 |
| `skill-post-scorer` | 待处理 | 本地 `score.py` 草稿评分；需先对照现有 `editorial_score_review.py` 是否重复 |
| `skill-publish-analytics` | 重叠 | 本仓 `editorial_diagnostics.py`、平台学习回路已覆盖 |
| `skill-publish-log` | 重叠 | 本仓发布回执与交付记录已覆盖 |
| `skill-social-performance-review` | 重叠 | 本仓 `platform_learning_loop.py` 等已覆盖 |
| `skill-strategy-advisor` | 重叠 | 本仓策略/编辑复核已有；且不自动改 DNA |
| `skill-xhs-analyzer` | 受限 | 小红书账号/内容抓取 |

---

## 4. 待处理事项清单（PENDING，未开始）

以下事项**全部尚未接入、尚未开始**；可按你的实际需要任选推进，不必按编号顺序或推荐优先级。这里只登记清单，不预设采用方案。

| 编号 | 待处理事项 | 包含能力（上游入口） | 可能用途（待确认，不是承诺） | 前置核验 / 边界 | 状态 |
|---|---|---|---|---|---|
| T-01 | 字幕与转写链路 | `auto-subtitle`（`asr.py`）、`subtitle-translate`（`subtitle_ops.py`）、`video-chapters`、`video-to-article` | 真实录屏/口播转 SRT；双语字幕；长视频章节；视频转图文 | ASR 首次需下载模型（联网/代理）；需确认本机运行环境与模型许可；对应脚本为本地子进程 | [ ] 待处理 |
| T-02 | 视频二次加工工具 | `video-editing`（`video_ops.py`）、`video-reframe`（`reframe.py`）、`video-highlights`（`highlight_cut.py`）、`clipify`、`video-intro-outro`（`intro_outro.py`） | 长片/直播切片、横竖转换、统一片头片尾 | 依赖 ffmpeg/ffprobe；`video-reframe` smart 需 opencv；`highlight_cut` energy 需 librosa；按实际语种验证 `clipify` | [ ] 待处理 |
| T-03 | 图片/卡片转视频与可视音频 | `slideshow-video`（`slideshow.py`）、`beat-sync-video`（`beatsync.py`）、`audio-visualizer`（`audio_viz.py`）、`green-screen`（`chromakey.py`） | 图集/卡片成片、音乐卡点、口播金句波形、绿幕换背景 | 本地 ffmpeg（卡点需 librosa）；需验证与现有时间线/QC 的衔接 | [ ] 待处理 |
| T-04 | 图文视觉模板 | `card-quote`、`comparison-card`、`poster-hero`、`data-report`、`infographic`、`mindmap`、`doc-convert`、`meme-generator` | X/知乎/公众号的 16:9 卡片、对比图、海报、数据报告、信息图、思维导图、长图/PDF | `render_card.py` 已接；需确认模板文件、许可与中文排版；`mindmap` PNG 需 CDN/playwright；`infographic` 静态模式为本地 HTML | [ ] 待处理 |
| T-05 | 图片处理工具 | `image-editing`（`image_ops.py`）、`image-enhance`（`img_enhance.py`）、`batch-process` | 批量缩放/压缩/水印、图片增强 | 本地 Pillow/可选 OpenCV；`remove-bg` 需模型下载，单列受限 | [ ] 待处理 |
| T-06 | 音频处理工具 | `audio-editing`（`audio_ops.py`）、`audio-mix`（`audio_mix.py`）、`audio-denoise` | 响度归一化、旁白+BGM 混音/ducking、降噪 | 本地 ffmpeg；`audio-mix` 需先与现有 BGM/合成路径对照，避免重复链路 | [ ] 待处理 |
| T-07 | 文案与图文策划辅助（提示词/清单型） | `skill-hook-generator`、`skill-article-outline`、`skill-carousel-planner`、`text-condenser`、`text-polisher`、`style-transfer`、`skill-content-repurposing`、`skill-cross-platform-diff`、`skill-seo-quality`、`skill-persona-check`、`skill-publish-checklist` | 改稿、标题/Hook、提纲、平台适配清单、人设一致性参考 | 这些多为提示词型 Skill；不得替代本仓文案审核、证据、权利与人工门 | [ ] 待处理 |
| T-08 | 选题/运营参考与内容形式候选 | `skill-event-calendar`、`skill-ugc-discovery`、`skill-algorithm-updates`、`skill-campaign-planner`、`skill-collab-proposal`、`skill-livestream`、`skill-voice-builder`、`skill-community-ops`、`paper-explainer`、`novel-writer` | 节点日历、UGC/算法动态参考、活动/直播/商单方案、论文科普、长篇写作 | 涉及外部来源/联网的须先核实合法来源与权限；`paper-explainer` 需 PDF/网络来源 | [ ] 待处理 |
| T-09 | 归因辅助 | `roi-calculator`、`skill-comment-insights`、`skill-post-scorer` | ROI 计算、评论洞察、草稿评分 | 数据来源须授权；先对照本仓既有学习回路/评分器是否重复 | [ ] 待处理 |
| T-10 | 工作台驾驶舱（可选） | `web/app.py`、`scripts/easel_host.py`（`--workbench` / `--offline-tasks-only`） | 本地 loopback 查看草稿、回执、画像 | 已有 guard 与离线脚手架；真实 Agent、Gateway、浏览器 E2E 仍未验证，当前只读/离线 | [ ] 待处理 |

**推进任一事项时的现有规则**：按 `docs/DEVELOPMENT-STANDARD.md` 先建/关联 GitHub Issue；按 `ADR-016 D6` 一次只评估一个能力；优先 ADAPTER、不改上游字节；做依赖/许可/权利与安全核验；接入后跑对应风险级的定向测试并留下回执。涉及付费、联网、账号、发布或个人数据的，另按各自门禁与授权处理。

---

## 5. 当前不建议直接接入的部分

### 5.1 受限（当前不纳入常规接入）

| 类别 | 能力 |
|---|---|
| 发布 / 登录 / 账号数据 | `skill-bilibili-upload`、`skill-channels-upload`、`skill-cross-platform-publish`、`skill-douyin-upload`、`skill-kuaishou-upload`、`skill-publish-notify`、`skill-publish-scheduler`、`skill-short-link`、`skill-wechat-publisher`、`skill-xhs-comment-reply`、`skill-xhs-publisher`、`skill-zhihu-answer`、`skill-zhihu-publisher`、`skill-xhs-analyzer`、`skill-my-account` |
| 付费/外部生成 API | `ai-image-gen`、`ai-music`、`ai-video-gen`、`chart-visualization`、`ecom-details-image`、`multi-voice-dubbing`、`short-drama` |
| 模型下载 / 外部模型 | `remove-bg`（rembg 模型） |
| 授权/权利敏感 | `voice-clone`（本仓已有自有 MiniMax 路径；上游脚本不接） |
| Agent / Gateway / CLI / 安装 | `easel/openclaw_*`、`easel/gateway_*`、`easel/cli.py`、`install_tool.py`（隔离未验证；安装/升级 token 禁用） |

### 5.2 排除（本仓运营决定）

- `card-xiaohongshu`、`xhs-note-creator`：本仓 2026-11-09 已将小红书图文线排除在图文工作流之外；`xiaohongshu_image` 不列入交付渠道（见 `config/platforms/graphic-platforms.yaml` 与 `docs/PLATFORM-INTEGRATION-STATUS.md`）。

### 5.3 重叠（本仓已有对应机制，未接入）

`asset-manager`、`skill-profile-builder`、`skill-profile-manager`、`template-library`、`skill-competitor-analysis`、`skill-content-gap-analysis`、`skill-news-intelligence`、`skill-rss-aggregator`、`skill-trending-topics`、`skill-account-diagnosis`、`skill-audience-profiler`、`skill-brand-onboarding`、`skill-content-calendar`、`skill-content-matrix`、`skill-content-strategy`、`skill-positioning-analysis`、`skill-topic-evaluator`、`skill-trend-rider`、`copywriting`、`post-formatter`、`social-content`、`video-production`、`video-script`、`video-strategy`、`skill-quality-gate`、`skill-risk-scanner`、`skill-content-calendar-log`、`skill-content-postmortem`、`skill-data-tracker`、`skill-publish-analytics`、`skill-publish-log`、`skill-social-performance-review`、`skill-strategy-advisor`。

这些未接入的能力可以在具体人工评审场景中作为参考文本摘录，但不应另建路由、注册表或第二套引擎。

---

## 6. 维护与更新方式

- 本文件是 research 记录（`canonical: false`），不替代 `docs/CURRENT-STATE.md`、`docs/EASEL-CAPABILITY-INVENTORY.md` 或机器注册表。
- 每完成一项接入：在 §4 对应行把 `[ ] 待处理` 改为 `[x] 已完成`，补上 Issue/PR、代码入口、测试与回执路径，并同步更新 `research/README.md` 的索引行。
- 任何改动若改变生产行为、注册表或平台状态，按 `docs/DOC-SYNC.md` 同步 canonical 文档；不得用本文件代替人工审核或发布授权。
