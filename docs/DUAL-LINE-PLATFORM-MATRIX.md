# 图文 + 视频双线架构与多平台适配矩阵

> 2026-12-22 · 图文七平台均支持双账号，共 14 个计划目标。Owner 确认 X 中文账号 `x-superplay-1024` 对应 `XanderShi_`，英文账号 `x-superplay-future-intelligence` 对应 `Xandersenai`。`x-superplay-english` 仅作 X 兼容别名，按 handle 查询归到 1024。真实验收仍为 `NOT_RUN`，视频双账号另列 `PLANNED`，小红书仅限视频。

> 核对基线：`main` @ `9d482a94`（2026-12-22）。
>
> 最后验证：2026-12-25。视频链候选 #423（非 main）把共用已批母源落到独立平台制作项目：未来智能 B 站原生 1920×1080，抖音/视频号 1080×1920；1024 声明的小红书独立竖版，缺真实证据仍阻断制作。每槽经原生产链、安全门、独立审片与本地包；索引仅表示准备和阻断，不是实平台验收。
> 最后验证：2026-12-24（已合入 `main` @ `bf1a62f2` 的 PR #420 `feat/x-articles-wechatsync-draft`；知乎区分 `native_format: markdown` 与 `sync_input_format: html`，X Articles 支持 `wechatsync:x` 仅草稿同步，`graphic-platforms.yaml` 补齐合规与时效台账，`platform_audit` 统一拦截内部元数据泄漏与母稿 URL 丢失）
>
> 本文是一页式架构导航，说明 **跨两线共用底座** 与 **图文 7 平台 / 视频 6 平台各自必须定制的差异**，并给出“一鱼多吃”协同适配流程。数值权威来源分别为 [graphic-platforms.yaml](../config/platforms/graphic-platforms.yaml)、[video-platforms.yaml](../config/platforms/video-platforms.yaml) 与 [platforms.json](../config/registry/platforms.json)；图文交付契约以 [SPEC-PLATFORM-DELIVERY-AUTOMATION.md](SPEC-PLATFORM-DELIVERY-AUTOMATION.md) 为准。

## 1. 一眼看清分层边界

```mermaid
flowchart TB
    subgraph L0["第 0 层：跨图文 + 视频总共用底座（只做 1 次）"]
        U1["选题路由 / 意图绑定 / 草案 Bundle<br/>content_route.py · bundle_draft.py"]
        U2["预研签批（强制门禁）<br/>preresearch.py（precopy-research/v1）"]
        U3["证据账本 / 素材权利 / copy_review<br/>make_content.py · production_gates.py"]
        U4["账号 DNA 单一来源<br/>config/accounts/（1024 / future-intelligence / english）"]
        U1 --> U2 --> U3 --> U4
    end

    subgraph LG["图文线 GRAPHIC_TEXT + X（7 平台）"]
        GC["线内共用<br/>graphic_brief.py · platform_audit.py（含 SHARED_AI_CLICHES）<br/>delivery_gate · draft_attempts · console_io"]
        GP1["长文族：公众号 / 知乎 / CSDN / 掘金"]
        GP2["信息流族：头条 / 微博"]
        GP3["X 独立轨：短帖 MANUAL_ONLY / Articles wechatsync:x 草稿"]
        GC --> GP1 & GP2 & GP3
    end

    subgraph LV["视频线 VIDEO（6 平台）"]
        VC["线内共用<br/>M5 11 阶段 · 固定 Easel v0.3.0 · qc_video · ASR 回检<br/>platform_adapt.py · video_deliver.py"]
        VP1["竖屏短中视频：抖音 / 视频号 / 小红书视频 / 快手"]
        VP2["长视频 / 海外：B站 / YouTube Shorts"]
        VC --> VP1 & VP2
    end

    subgraph L3["第 3 层：统一安全收口与运营闭环"]
        O["回执信封（published: false · publish_authorized: false）<br/>人工登记真实 URL → 指标回收（仅已登记实帖）"]
    end

    U4 --> GC & VC
    GP1 & GP2 & GP3 & VP1 & VP2 --> O
```

**一句话原则**：「真相、证据、账号、门禁、防重、回执」尽量共用；「标题、结构、排版、封面、字段、画幅、通道」按平台定制。

## 2. 第 0 层：跨图文 + 视频总共用底座

| 共用层 | 具体内容 | 仓库落点 |
| --- | --- | --- |
| 选题与意图 | `ContentIntent` 绑定、公开范围确认、`USER_TOPIC` 路由 | `scripts/bundle_draft.py`、`src/contentops/routing/` |
| 预研签批 | 权威信源核验、大纲、证据清单、边界声明；具名 `--confirm`（改稿即 `STALE`） | `scripts/preresearch.py`（见 [PRECOPY-RESEARCH.md](PRECOPY-RESEARCH.md)） |
| 证据与权利 | 事实账本、引用核验、素材权利审核、AIGC 标注 | `scripts/production_gates.py`、`src/contentops/media/rights_gate.py` |
| 账号 DNA | 品牌色、受众、栏目 `content_pillars`、禁用词、角色分工 | `config/accounts/*.json` |
| 统一生产门禁 | 门禁不过即 `BLOCKED`；无自动发布，`publish_authorized` 恒为 `false` | `scripts/make_content.py`、[AGENTS.md](../AGENTS.md) |
| 运营与诚实回执 | 仅人工登记的真实 URL 算发布；草稿回执与上传器 `exit 0` 都不是实帖 | `scripts/graphic_operations.py`、`src/contentops/platforms/video_delivery.py` |

账号角色速览：
- `x-superplay-1024`（Explore）：实测 / 玩法 / 工具，视频钩子 `≤3s`、静帧 `≤10s`。
- `x-superplay-future-intelligence`（Build）：系统 / 项目 / 方法论，视频钩子 `≤4s`、静帧 `≤14s`，声明了 B站 `16:9` 横版派生需求。
- `x-superplay-english`：独立双语 X 账号。

## 3. 图文工作流（7 平台）：共用 vs 定制

### 3.1 线内共用
- **交付简报契约**：`scripts/graphic_brief.py`（`contentops.graphic-delivery-brief/v1`）与可选 `upstream` 摘要绑定；X 使用独立 post / longform JSON。
- **账号锁**：`config/platforms/graphic-platforms.yaml` 的 `allowed_accounts` 是单一来源。
- **共享去 AI 味核心词表**：`src/contentops/platforms/platform_audit.py` 的 `SHARED_AI_CLICHES`、`compose_ai_cliches`、`find_ai_cliches`；各平台在其上叠加自身增量词表（头条另行保留独立 `CLICKBAIT_PATTERNS`）。
- **门禁与防重顺序**：校验 → `delivery_gate`（禁 `publish_authorized`）→ `draft_attempts` 持久防重预留（任何 Playwright / 外部探测前）→ 平台回读 → 统一回执信封。
- **计划 / 回填 / 编码**：`scripts/graphic_daily.py`、`scripts/graphic_operations.py`、`scripts/graphic_studio.py`（只读）、`scripts/console_io.py`（Windows CP1252 安全输出）。

### 3.2 七平台差异定制矩阵

| 平台（唯一入口） | 账号锁 | 封面 / 比例 | 标题（硬/软） | 正文 / 摘要 | 原生格式与排版 | 独有必填与硬门禁 | 通道 / 停机 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 公众号 `gzh_deliver.py` | `future-intelligence`（槽 1）、`1024`（槽 2） | `2.35:1`（`1800×766` + 1:1 安全区） | `64` / `25` | `≥200`、硬 `20000`；摘要 `≤120` | 内联 CSS + `<span leaf="">`；禁 `<div>`/`<style>`/`class`；外链转文末脚注 `[1]` | `validate_gzh_html`；`pillar` 必在账号 DNA 栏目中 | `wechatpy:draft`（草稿回读） |
| 知乎 `zhihu_deliver.py` | `future-intelligence`、`1024` | `16:9`（`1600×900`） | `100` / `60` | `≥600`、软 `5000`、硬 `100000`；摘要 `≤120` | Draft.js 安全 MD；去重顶部 H1；690px 预览 | `tags` 1–5 + `ai_assistance: yes\|no`；套话 ≥2 处阻断；配图需 ALT | `wechatsync:zhihu`（草稿） |
| CSDN `csdn_deliver.py` | `future-intelligence`、`1024` | `16:9`（暗黑 Swiss） | `100` / `60` | `≥800`、软 `10000`、硬 `100000`；摘要 `≤120` | 技术长文 MD（github-light 代码块） | `category` + `tags` + `evidence` 列表；≥2 个 `##`；裸代码块阻断；禁外链热链图 | `wechatsync:csdn`（草稿） |
| 掘金 `juejin_deliver.py` | `future-intelligence`、`1024` | `16:9` | `100` / `50` | `≥800`、软 `10000`、硬 `100000`；摘要 `≤100` | 开发者向 MD | `category` 限 8 选 1 枚举 + `tags` 1–5；裸代码块阻断 | `playwright:juejin`（API 回读） |
| 头条号 `toutiao_deliver.py` | `future-intelligence`、`1024` | `16:9` | `30` / `24` | `≥600`、软 `5000`、硬 `50000`；摘要 `≤100` | 洁净语义 HTML；外链转 `[1]`（无外跳 `<a>`） | ≥2 个 H2/H3；独立 `CLICKBAIT_PATTERNS` 禁标题党；短段化 | `wechatsync:toutiao`（草稿） |
| 微博 `weibo_deliver.py` | `future-intelligence`、`1024` | `16:9`（宽 `≥1000`） | `32` / `24` | 软 `2500`、硬 `50000`；导语 `60`/`44` | 原生 HTML（离线 pack 投影 text） | `lead` 导语 + `feed_post` 配套短博（`#话题#`，软 `180`/硬 `2000`）+ 证据锁；段落 `≤180` 字；兼容 `weibo-post.json` | `wechatsync:weibo`（草稿） |
| X `x_deliver.py` / `x_longform.py` | `english` / `1024` / `future-intelligence` 显式隔离 | 非必填（带图 `1600×900` + ALT） | 短帖无标题（Article 有） | 短帖 `280` 加权字符（CJK 计 2） | 独立 JSON 记录；X Articles 支持 `longform/<id>.json` 或 `brief.json`+`article.md` | 原创性 + 人审评分；禁隐式继承 `XanderShi_` handle 与英文栏目 | 短帖 `MANUAL_ONLY`（本地人工包）；X Articles `wechatsync:x`（仅草稿） |

排除项：`xiaohongshu_image`（小红书图文）已按既定规则归入视频线。

## 4. 视频工作流（6 平台）：共用 vs 定制

### 4.1 线内共用
- **11 阶段 M5 流水线**：`src/contentops/workflow/m5_*.py`（`source → script → narration → asr → asset → storyboard → subtitles → compose → visual_qc → qc → review`）。
- **固定引擎与工具链**：冻结的 Easel v0.3.0（`scripts/assemble_easel.py` 适配层，不改上游）、`scripts/ingest_recording.py`、MiniMax TTS / 音色克隆、`media_use_adapter`、`huashu_motion` / Remotion。
- **质检与交付框架**：`scripts/qc_video.py`、`scripts/qc_visual.py`、默认离线 ASR 回检、`scripts/platform_adapt.py`、`scripts/video_deliver.py`（`plan / pack / status / dispatch / login / check / record`）。
- **诚实边界**：默认 `PACKAGE_ONLY`（只写 `06_delivery/` 包和 argv）；外部上传器返回 0 仅记 `UPLOADER_EXIT_0`，只有人工 `record --url` 可登记真实平台 URL；缩略图为机械截帧而非设计封面。

### 4.2 从图文复用什么，视频在哪里分流

| 阶段 | 两条线只做一次 | 图文的成品门 | 视频的成品门 |
| --- | --- | --- | --- |
| 确认需求与事实 | 账号、目标受众、价值、本人观点、已签研究、研究后的 Grill Me、来源与素材许可 | 观点落到段落、示例、图、ALT 和来源链接 | 把同一主张落实到能看清的镜头；口播、镜头和字幕共享语义，不把动态图当证据 |
| 创作与改稿 | 作者判断与具名审稿；内容变动须复核 | 平台标题、摘要、正文、封面、移动端阅读 | 导演卡决定实录、二维图或空间动效；口播多音字、时间轴、横竖布局、音画同步逐项验 |
| 交付 | 一个平台一个目标；可打开成品、权利与指纹先于交接 | 原生编辑器核对图、表、代码和引用 | 按本期项目的已审平台文案打包；核对选中 MP4、实测画幅、字幕、当前封面与具名审片，不用文件名排序 |
| 运营 | 账号本人审核、人工发布、真实 URL；拿不到的数据保留未知 | 阅读/收藏/评论按同龄窗口比较 | 播放、留存、有效观看与制作耗时；不能用渲染回执替代播放数据 |

**操作顺序**（示例为 B站，不是授权本人账号）：

1. 查 `python scripts/platforms.py route --platform bilibili --json`。先用 `platform_adapt.py plan --project <项目> --platform bilibili --no-write` 概览平台规格、证据边界和版式；平台名不在该账号的视频目标内即退回。角色描述不等于账号已绑定。
2. 研究、Grill Me 与现有文案审批之后，走同一个 `make_content.py run --project <项目> --mode STRICT`。只有指定镜头需要时才选动画工具；提供者不可用、发音未听审、素材未知等不得冒充通过。保留当前 M5 证据、镜头、画幅、QC 和预算规则，不另开渲染引擎。
3. 把本期的原生标题、简介、标签放进 `script/platform-copy.json`：例如 `{"bilibili":{"title":"本期标题","description":"本期简介","hashtags":["主题"]}}`。它和口播稿走同一个 `scripts/copy_review.py` 签审指纹。不读取 DNA 里旧节目标题作本期标题；未提供或未审不能交接。改了任何平台稿须重审再打包。
4. 以 `video_deliver.py plan --project <项目> --platforms bilibili --tid <本人选择的分区>` 查看**指定平台**，本地计划不落盘。用同样参数运行 `pack`，必要时加 `--thumbnails` 做机械封面初稿。B站原生横版加 `--variant horizontal`：必须是真实 1920×1080 重排、相应分镜/QC 和同一成片人工确认；模糊填充仅诊断，不能替代。
5. 只按当前 `06_delivery/video-package.json` 列出的项目内 MP4、字幕、封面与平台文案做本地审核；旧的独立目标文件不表示入选。换成片、稿件、账号、字幕、受审封面会被拒绝或需重新打包。在实际平台编辑器打开核对、人工发布和数据回填前，一律不算真实验收。五个已声明视频目标：快手重真实操作与实用表达；抖音重开场动作及遮挡区；B站重证据/章节和横屏可读性；视频号重首帧和简介在分享上下文的可读性；小红书视频重封面、搜索词和具体步骤。这里是创作验收，不是平台硬规定。

各接口的创建许可与个人账号资格独立：见[抖音官方创建说明](https://open.douyin.com/platform/resource/docs/openapi/video-management/douyin/create/create-video)；B站两种封面呈现见[官方客服说明](https://www.bilibili.com/opus/1106096748969852979)。这里的本地缩略图不等于编辑器中可用的精制封面。视频号的供应商 `--draft` 开关不是经核的账号草稿能力；本注册表没有已验视频草稿通道，所有现有视频目标的 `dispatch --execute` 均拒绝。快手规格专属但已支持1024本地独立竖版槽（Draft #423，未合并）；YouTube 已登记但无目标账号，X 不是本组视频交付目标。

### 4.3 六平台差异定制矩阵

| 平台 | 画幅 / 约束 | 时长 / 文件上限 | 标题（硬/软） | 简介上限 | 标签数 | 缩略图比例 | 独有门禁 / 必填项 | 上传语义 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 抖音 `douyin` | `9:16`（`1080×1920`） | `900s` / `4000 MB` | `55` / `30` | `1000` | `3–5` | `3:4` 必填（可选 `4:3`/`3:4`） | 强制 `douyin_policy_ack`；DNA 要求前 3–4s 钩子 | `sau:douyin`（`immediate`） |
| 视频号 `shipinhao` | `9:16` | `1800s` / `2000 MB` | `22` / `16` | `1000` | `3–5` | `3:4` 必填（可选 `4:3`） | 支持短标题 `supports_short_title` | `sau:tencent`（唯一支持 `--draft`） |
| 小红书视频 `xiaohongshu_video` | `9:16` | `300s` / `1000 MB` | `20` / `20`（DNA 强制） | `1000` | `3–5`（垂直词） | 可选 `3:4` | 标题硬卡 20 字；权利 `#51` 仍开放 | `sau:xiaohongshu`（`immediate`） |
| B站 `bilibili` | 竖版 `9:16`；原生长视频用显式验证的 `16:9` | `3600s` / `8000 MB` | `80` / `60` | `2000` | `3–10` | 可选 `16:9` | 必填 `--tid` 分区 ID（`HUMAN_REQUIRED`）；原生横版门不通过即 `BLOCKED`，不以竖版或横屏填充冒充 | `sau:bilibili`（`immediate`） |
| 快手 `kuaishou`\* | `9:16` | `600s` / `2000 MB` | `30` / `24` | `500` | `3–5` | 项目要求 `3:4` | 1024本地独立槽（规格专属）（`registry_row: false`） | `sau:kuaishou`（`immediate`） |
| YouTube `youtube` | `9:16`（Shorts） | `180s` / `12000 MB` | `100` / `70` | `5000` | `3–15` | 可选 `16:9` | 严格按 Shorts 180s 窗 | `sau:youtube`（`immediate`） |

排除项：`tiktok`、`instagram_reels`、`weibo_video`。

## 5. 实战“一鱼多吃”协同流程

1. **共享第 0 层（做 1 遍）**：选题绑定 → `preresearch` 具名签批 → 汇总真实截图 / 录屏 / 数据 / 引用 → `copy_review` 人审。
2. **产出 2 份核心母本**：
   - 视频母版（`1080×1920`）：通吃 YouTube Shorts + 小红书时控制 `≤180s`；仅发抖音 / 视频号 / 快手 / B站时可放宽至 5–15 min；
   - 图文母稿（Markdown）：保留完整论据、带语言标的代码块、本地化原图及 ALT。
3. **分组适配（不重写 13 遍）**：
   - 视频侧：准备 3 套标题（≤20 字 / 24–30 字 / 60–70 字）+ 2 种封面裁切（`3:4` / `16:9`），补齐 B站 `--tid`、抖音 `douyin_policy_ack`、视频号本地交付后由本人进原生编辑器；
   - 图文长文族（公众号 / 知乎 / CSDN / 掘金）：复用母稿，按平台补封面比例、标签、分类、`ai_assistance`、`evidence`；
   - 图文信息流族（头条 / 微博）：重拟 24–30 字短标题并短段化，微博补导语和 `#话题#` 短博；
   - X 独立轨：按对应账号语言重写 280 加权字符短帖或 `x_longform`。
4. **人工确认与回填**：离线测试或草稿成功均不代表已发布；人工审片 / 核对预览后发布，并登记真实平台 URL 进入复盘。

## 6. 注册表真实状态边界

`config/registry/platforms.json` 当前保持 **1 `INTEGRATED` / 8 `PLANNED`**（仅 `x` 为 `INTEGRATED / MANUAL_ONLY`）。`juejin`、`toutiao`、`weibo`、`kuaishou` 为仅交付渠道（`registry_row: false`），不得用于升级注册表状态。真实账号试点与开放项统一以 GitHub Issues/PRs 及 [SPEC-PLATFORM-DELIVERY-AUTOMATION.md](SPEC-PLATFORM-DELIVERY-AUTOMATION.md) 为准。

**本期和账号不可串用。** STRICT 生产与待审回执都绑定账号 DNA、项目配置、本期创作输入/证据和已声明 Bundle。重包时重新读源；文件和 MP4 不变也不能把 1024 的片直接交给未来智能。旧回执无绑定的，请在正确账号项目下重跑 STRICT，让既有 M5 生成人审模板，打开本期成片和最终平台文案后由本人重新具名审片；不要手填摘要迁移旧签字。改平台摘要不必重渲同一成片，但旧审片决策不再授权这份新平台文案。未来智能的 B 站横版要求也适用于未给画幅选项的默认入口。

**制作链路中的媒体质量门（#375–377 增量）**：合成及烧字幕候选 → 实际主画轨覆盖 → 已声明完整底音的实际音帧覆盖 → 原子晋升 → 同一实际文件的技术 QC → 本期签审及各平台本地包。非零时间戳与 Matroska 时长语义须有可核测依据；故意静音保持静音。这些工程保护不等于音轨内容、真人听觉质量或作品发布。跨平台分版各自使用独立成片与审核索引；不能多次导出后只看最后一个平台的回执。

**本次制作与旧中间件（#319）**：固定 Easel [合成器源码](https://github.com/ZJU-REAL/Easel/blob/bb3c8ff0463f36c202454d74171682ba6e470cb1/skills/builtin/auto-short-video/scripts/assemble.py#L361-L363) 支持显式 `-o`，不需修改引擎。每次投入独占临时输出，需本次新文件、实际输入/画轨验证及原子晋升，M5 同一摘要接续；不靠时间戳或“哈希必须变化”识别本次成功。空写失败保留原视频，更改输入须重来。

**分版实施与共同状态**：`platform_adapt prepare` 复用已批准母 Brief、Bundle 和唯一项目脚手架，按声明账号/平台/画幅建立独立子项目，独立研究质询、制作、质检、具名审核和交付；不复制签字。B站未来智能采用原生横版，非黑边/模糊填充载体。母索引通过 `video_deliver status` 的同一只读当前查询列出各版产物、SHA、审核、当前包及下一步；`ops_brief` 也读取相同查询，不把旧签字或空指标称为完成。每槽落盘复用既有包与平台文件，摘要回执最后提交，损坏或中断导致重包，不能借别的槽交付。旧路径仍是兼容读取而非全平台分版流程；真实成片质量、编辑器和人审仍待验证。

**生产事务更新**：统一正式 produce/M5/普通合成/打包同项目互斥，既有 work 下可恢复上次规范成片、QC、人审及生产回执。已要求头像而后处理失败绝不再审裸主体；横版原生头像未验证，提前阻断，不擅自取消；技术和视觉报告均要有本次真实输出及相同文件摘要，最终身份从合成→后处理→QC→人审→生产→包贯通。现有[Huashu 官方 film_gate 参数](https://github.com/alchaincyf/huashu-art-motion/blob/c781d1ab5357ff3e9031151f000c1cf9099262e1/scripts/film_gate.py#L756-L768) 支持 vertical auto/yes/no，已按技术 QC 所声明原生画幅选 yes/no，不换 pin 或自动装新工具；本轮仅模拟调用参数，完整 Huashu 真实视觉门未验。独立 QC CLI 已纳入同项目锁，M5 可信进程内调用；外部编辑器不属协作锁。分版当前工程诊断不代表完整真实创作验收。

**发布/复盘边界**：仅本人实际发布后，使用现有 publish_backfill 以目标、账号、成片、包、人审摘要、具名确认和时间登记规范作品 URL。未知或旧回执先对账；不自动投递。不假设视频号/快手一般分享链接就是可验证作品 ID。快手仅接受官方文档所示 `/short-video/<encrypted id>` 作为本地本人确认回填；无联网验证。指标仅引用既有 content-index 和 metric-snapshots 同龄窗口；无实际记录为 UNKNOWN，不创建第二数据账本。

**可见内容能力诊断：** 同一事实源可根据主题采取完全不同的表现法。例如可信数学
定义与玩具数值用连续的计算对象、热力/权重和逐维贡献表现；真实开发实验用
实际命令状态、源码或录屏、失败→修复→验证结果表达。不是所有模型题目都用
LoRA 图，也不强制所有东西做3D。专业制作参考 [原始 Attention 论文 §3.2.1](https://proceedings.neurips.cc/paper/2017/file/3f5ee243547dee91fbd053c1c4a845aa-Paper.pdf#page=4)、
[3Blue1Brown 的机制可视化](https://www.3blue1brown.com/lessons/attention/)（仅借鉴对象连续性，不复制受限视频/源代码）、
[Git 官方 merge](https://git-scm.com/docs/git-merge)、
[HyperFrames 官方指南](https://github.com/heygen-com/hyperframes) 与
[KaTeX API](https://katex.org/docs/api.html)。内部可按需用固定版本工具验证关键帧、
可读性与正确公式；只有显式接入现有 motion→素材权利→M5 的实际受审路径，
才算完成该能力。#423 已实跑 HyperFrames 0.8.222 两个6秒、180帧的独立
横/竖短镜头，经现有 generated_clip、事实与素材门、M5 motion→storyboard
实际取用。导入为 LOCAL_EXPORT_IMPORT_ONLY，不开放自动渲染或外部渠道。
不得把静音短镜头、平台规格、截图或技术通过标为真人审美、听审或真实平台作品通过。


**Draft #423 口播/时序区别（#320/#332/#336/#346/#359）。** 图文可独立审核文字及可打开预览；视频每句仍需要实测时间窗、双语单行排版、特殊读音的真实具名听审、整条时间轴及最终同一成片审核。默认不发送语音给线上 ASR；AB07 接显式获权本地 Whisper 检测器，缺固定实际运行时或当前合法源音/听审保留 BLOCKED。只完成文本、时序、指纹及未授权的拒绝回归，不填真人声学、作品审美或平台实测。


**Draft #423 A/B-roll 专项**：共用研究与口播母稿不丢分镜，按账户分别决定主体、证据与辅助镜头；选择 SOURCE 实材或明确 ANIMATE，图库不得替代证据；真实源时钟、用途、画幅和当前字节独立核验。见 [专项 SPEC](SPEC-VIDEO-AROLL-BROLL.md)；快手已接1024本地分版、YouTube未绑定账号，不能升级为已打通。

**AB05（Draft #423）**：1024 的现有录屏入口已连真实裁切/裁时/静态遮挡的静音实体派生、具名独立画面权利审核以及母稿、分镜、合成包装器和当前交付；未来智能禁止录屏不变。真实本人录屏、真人音画/各平台验收仍待完成，工程夹具不是作品。


**AB06（Draft #423）**：视频独有的图库补镜通过现有权利与素材基础接本期明确 SOURCE 分镜、原生画幅和实测秒数；只允许语境/转场，来源、实际文件与具名权益/镜头权限绑定。无外部检索/下载、声轨或平台动作，静音程序证据不代表真实授权、真人作品或发布。
