# 图文 + 视频双线架构与多平台适配矩阵

> 2026-12-22 · 图文七平台均支持双账号，共 14 个计划目标。Owner 确认 X 中文账号 `x-superplay-1024` 对应 `XanderShi_`，英文账号 `x-superplay-future-intelligence` 对应 `Xandersenai`。`x-superplay-english` 仅作 X 兼容别名，按 handle 查询归到 1024。真实验收仍为 `NOT_RUN`，视频双账号另列 `PLANNED`，小红书仅限视频。

> 核对基线：`main` @ `9d482a94`（2026-12-22）。
>
> 最后验证：2027-01-01（ADR-031 统一视频主链：VIDEO 线不再走 M5 11 阶段 / 固定 Easel 合成 / `produce_video.py`，改为 HyperFrames 0.10.84 统一 v2 producer `make_content.py check` → `make_content.py run --mode STRICT` → `video_deliver.py pack`，回执 `contentops.produce-video/v2`、`qc-report-<slug>.json`、`visual-gate.json`、待签 `human-review.json` 与参考 SRT `assets/captions/default.srt`；Easel 仅保留回环工作台参考；外部草稿与真实验收仍为 `NOT_RUN`）
> 最后验证：2026-12-30（PR #553：修正第 64 行 `x-superplay-english` 兼容别名描述，与文首及 `strategy/03-Execution/Platform-Repository-Registry.yaml` 一致；外部草稿与真实验收仍为 `NOT_RUN`）
> 最后验证：2026-12-27（VIDEO 本地交接：按本期签审的 `script/platform-copy.json` 与已审当前成片打包，仅交付选中平台的本地包；B站原生横版须由外部独立审片的选择提供，本片未新增渲染器或实际 16:9 媒体，原生端到端渲染仍未验证，门禁未放宽；外部草稿与真实验收仍为 `NOT_RUN`）
> 最后验证：2026-12-26（`feat/graphic-account-isolation-image-strategy`，基于 `main` @ `bf1a62f2`；X 长文入口并入 `x_deliver.py`，`x_longform.py --sync-draft` 仅兼容转发；图文按账号隔离浏览器 profile 并核对登录身份；生图统一 `codex → minimax → html`）
> 最后验证：2026-12-24（PR #420 `feat/x-articles-wechatsync-draft`；知乎区分 `native_format: markdown` 与 `sync_input_format: html`，X Articles 支持 `wechatsync:x` 仅草稿同步，`graphic-platforms.yaml` 补齐合规与时效台账，`platform_audit` 统一拦截内部元数据泄漏与母稿 URL 丢失）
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
        VC["线内共用<br/>统一 HyperFrames 0.10.84 v2 主链 · qc_video · 视觉 QC · 待签人审<br/>platform_adapt.py · video_deliver.py"]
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
- `x-superplay-english`：X 历史兼容别名（已确认历史 handle `XanderShi_` 归属 `x-superplay-1024`，不再作为第三个独立账号）。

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
| X `x_deliver.py` | `english` / `1024` / `future-intelligence` 显式隔离 | 非必填（带图 `1600×900` + ALT） | 短帖无标题（Article 有） | 短帖 `280` 加权字符（CJK 计 2） | 独立 JSON 记录，X Articles 支持 `longform/<id>.json` 或 `brief.json`+`article.md` | 原创性 + 人审评分，禁隐式继承 `XanderShi_` handle 与英文栏目 | 短帖 `MANUAL_ONLY`（本地人工包），X Articles `wechatsync:x`（仅草稿） |

排除项：`xiaohongshu_image`（小红书图文）已按既定规则归入视频线。

## 4. 视频工作流（6 平台）：共用 vs 定制

### 4.1 线内共用
- **统一 v2 主链**：`scripts/make_content.py check` → `make_content.py run --project <dir> --mode STRICT` → `scripts/video_deliver.py pack`；`scripts/render_video_v2.py` 调用同一个 producer `src/contentops/workflow/video_production.py`（编排 `video_v2_compose.py`），写出 `receipts/produce-video.json`（schema `contentops.produce-video/v2`）、`qc-report-<slug>.json`、`visual-gate.json`、待签 `human-review.json` 与参考 sidecar `assets/captions/default.srt`（成片字幕仍是原生 `hyperframes_captions_track/v1`）；逐行订阅 TTS（`MiniMaxMPlanProvider`，DNA 音色 `founder_primary_v1`/`speech-2.8-hd`）或显式 `--narration external-audio --narration-audio <path>`；ASR 为人签 `asr_policy` 授权的词级转写并记入 `receipts/asr-usage.json`；H3 数字人书挡退役（`AVATAR_BOOKENDS_RETIRED`）。旧 M5 11 阶段链、Easel 适配层 `assemble_easel.py`、V1、证据包与 M4.5/demo 整片链已在 #587 删除（ADR-031）。
- **引擎与工具链**：HyperFrames 0.10.84 是唯一整片渲染器；Easel v0.3.0 仅保留为回环工作台参考（ADR-028/031，不改上游）；`scripts/ingest_recording.py`、MiniMax TTS / 音色克隆、`media_use_adapter` 素材管理、Remotion（模板源与隔离的离线片段素材生成器）。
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
2. 研究、Grill Me 与现有文案审批之后，走同一个统一 v2 主链：`python scripts/make_content.py check --project <项目>`，再 `python scripts/make_content.py run --project <项目> --mode STRICT`（等价的直接 CLI 为 `scripts/render_video_v2.py --project <项目>`）。旁白使用账号 DNA 克隆音色逐行生成，或预先给出 `--narration external-audio --narration-audio <path>`。只有指定镜头需要时才选离线动画片段素材；提供者不可用、ASR 未获授权、素材未知或证据不足等不得冒充通过。保留既有镜头的证据、画幅、QC 与人审规则，不另开渲染引擎。
3. 把本期的原生标题、简介、标签放进 `script/platform-copy.json`：例如 `{"bilibili":{"title":"本期标题","description":"本期简介","hashtags":["主题"]}}`。它和口播稿走同一个 `scripts/copy_review.py` 签审指纹。不读取 DNA 里旧节目标题作本期标题；未提供或未审不能交接。改了任何平台稿须重审再打包。
4. 以 `video_deliver.py plan --project <项目> --platforms bilibili --tid <本人选择的分区>` 查看**指定平台**，本地计划不落盘。用同样参数运行 `pack`，必要时加 `--thumbnails` 做机械封面初稿。B站原生横版须作为独立审过的外部选择提供：加 `--variant horizontal` 只接受已存在的真实 1920×1080 重排、相应分镜/QC 和同一成片人工确认；本片不新增渲染器或实际 16:9 媒体，原生横版端到端渲染仍未验证，门禁未放宽；模糊填充仅诊断，不能替代。
5. 只按当前 `06_delivery/video-package.json` 列出的项目内 MP4、字幕、封面与平台文案做本地审核；旧的独立目标文件不表示入选。换成片、稿件、账号、字幕、受审封面会被拒绝或需重新打包。在实际平台编辑器打开核对、人工发布和数据回填前，一律不算真实验收。四个主目标：抖音重开场动作及遮挡区；B站重证据/章节和横屏可读性；视频号重首帧和简介在分享上下文的可读性；小红书视频重封面、搜索词和具体步骤。这里是创作验收，不是平台硬规定。

各接口的创建许可与个人账号资格独立：见[抖音官方创建说明](https://open.douyin.com/platform/resource/docs/openapi/video-management/douyin/create/create-video)；B站两种封面呈现见[官方客服说明](https://www.bilibili.com/opus/1106096748969852979)。这里的本地缩略图不等于编辑器中可用的精制封面。视频号的供应商 `--draft` 开关不是经核的账号草稿能力；本注册表没有已验视频草稿通道，所有现有视频目标的 `dispatch --execute` 均拒绝。快手仅交付规格，YouTube 已登记但不扩展，X 不是本组视频交付目标。

### 4.3 六平台差异定制矩阵

| 平台 | 画幅 / 约束 | 时长 / 文件上限 | 标题（硬/软） | 简介上限 | 标签数 | 缩略图比例 | 独有门禁 / 必填项 | 上传语义 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 抖音 `douyin` | `9:16`（`1080×1920`） | `900s` / `4000 MB` | `55` / `30` | `1000` | `3–5` | `3:4` 必填（可选 `4:3`/`3:4`） | 强制 `douyin_policy_ack`；DNA 要求前 3–4s 钩子 | `sau:douyin`（`immediate`） |
| 视频号 `shipinhao` | `9:16` | `1800s` / `2000 MB` | `22` / `16` | `1000` | `3–5` | `3:4` 必填（可选 `4:3`） | 支持短标题 `supports_short_title` | `sau:tencent`（唯一支持 `--draft`） |
| 小红书视频 `xiaohongshu_video` | `9:16` | `300s` / `1000 MB` | `20` / `20`（DNA 强制） | `1000` | `3–5`（垂直词） | 可选 `3:4` | 标题硬卡 20 字；权利 `#51` 仍开放 | `sau:xiaohongshu`（`immediate`） |
| B站 `bilibili` | 竖版 `9:16`；原生 `16:9` 须外部提供并独立审片，本片未验证其端到端渲染 | `3600s` / `8000 MB` | `80` / `60` | `2000` | `3–10` | 可选 `16:9` | 必填 `--tid` 分区 ID（`HUMAN_REQUIRED`）；原生横版门不通过即 `BLOCKED`，不以竖版或横屏填充冒充；门禁未放宽 | `sau:bilibili`（`immediate`） |
| 快手 `kuaishou`\* | `9:16` | `600s` / `2000 MB` | `30` / `24` | `500` | `3–5` | 可选 `3:4` | 仅交付渠道（`registry_row: false`） | `sau:kuaishou`（`immediate`） |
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
