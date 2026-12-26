# 图文 + 视频双线架构与多平台适配矩阵

> 2026-12-22 · 图文七平台均支持双账号，共 14 个计划目标。Owner 确认 X 中文账号 `x-superplay-1024` 对应 `XanderShi_`，英文账号 `x-superplay-future-intelligence` 对应 `Xandersenai`。`x-superplay-english` 仅作 X 兼容别名，按 handle 查询归到 1024。真实验收仍为 `NOT_RUN`，视频双账号另列 `PLANNED`，小红书仅限视频。

> 核对基线：`main` @ `9d482a94`（2026-12-22）。
>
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
| X `x_deliver.py` | `english` / `1024` / `future-intelligence` 显式隔离 | 非必填（带图 `1600×900` + ALT） | 短帖无标题（Article 有） | 短帖 `280` 加权字符（CJK 计 2） | 独立 JSON 记录，X Articles 支持 `longform/<id>.json` 或 `brief.json`+`article.md` | 原创性 + 人审评分，禁隐式继承 `XanderShi_` handle 与英文栏目 | 短帖 `MANUAL_ONLY`（本地人工包），X Articles `wechatsync:x`（仅草稿） |

排除项：`xiaohongshu_image`（小红书图文）已按既定规则归入视频线。

## 4. 视频工作流（6 平台）：共用 vs 定制

### 4.1 线内共用
- **11 阶段 M5 流水线**：`src/contentops/workflow/m5_*.py`（`source → script → narration → asr → asset → storyboard → subtitles → compose → visual_qc → qc → review`）。
- **固定引擎与工具链**：冻结的 Easel v0.3.0（`scripts/assemble_easel.py` 适配层，不改上游）、`scripts/ingest_recording.py`、MiniMax TTS / 音色克隆、`media_use_adapter`、`huashu_motion` / Remotion。
- **质检与交付框架**：`scripts/qc_video.py`、`scripts/qc_visual.py`、默认离线 ASR 回检、`scripts/platform_adapt.py`、`scripts/video_deliver.py`（`plan / pack / status / dispatch / login / check / record`）。
- **诚实边界**：默认 `PACKAGE_ONLY`（只写 `06_delivery/` 包和 argv）；外部上传器返回 0 仅记 `UPLOADER_EXIT_0`，只有人工 `record --url` 可登记真实平台 URL；缩略图为机械截帧而非设计封面。

### 4.2 六平台差异定制矩阵

| 平台 | 画幅 / 约束 | 时长 / 文件上限 | 标题（硬/软） | 简介上限 | 标签数 | 缩略图比例 | 独有门禁 / 必填项 | 上传语义 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 抖音 `douyin` | `9:16`（`1080×1920`） | `900s` / `4000 MB` | `55` / `30` | `1000` | `3–5` | `3:4` 必填（可选 `4:3`/`3:4`） | 强制 `douyin_policy_ack`；DNA 要求前 3–4s 钩子 | `sau:douyin`（`immediate`） |
| 视频号 `shipinhao` | `9:16` | `1800s` / `2000 MB` | `22` / `16` | `1000` | `3–5` | `3:4` 必填（可选 `4:3`） | 支持短标题 `supports_short_title` | `sau:tencent`（唯一支持 `--draft`） |
| 小红书视频 `xiaohongshu_video` | `9:16` | `300s` / `1000 MB` | `20` / `20`（DNA 强制） | `1000` | `3–5`（垂直词） | 可选 `3:4` | 标题硬卡 20 字；权利 `#51` 仍开放 | `sau:xiaohongshu`（`immediate`） |
| B站 `bilibili` | 规格 `9:16`；DNA 想要 `16:9` 横版 | `3600s` / `8000 MB` | `80` / `60` | `2000` | `3–10` | 可选 `16:9` | 必填 `--tid` 分区 ID（`HUMAN_REQUIRED`）；横版渲染未打通前记 `BLOCKED`，不以竖版冒充 | `sau:bilibili`（`immediate`） |
| 快手 `kuaishou`\* | `9:16` | `600s` / `2000 MB` | `30` / `24` | `500` | `3–5` | 可选 `3:4` | 仅交付渠道（`registry_row: false`） | `sau:kuaishou`（`immediate`） |
| YouTube `youtube` | `9:16`（Shorts） | `180s` / `12000 MB` | `100` / `70` | `5000` | `3–15` | 可选 `16:9` | 严格按 Shorts 180s 窗 | `sau:youtube`（`immediate`） |

排除项：`tiktok`、`instagram_reels`、`weibo_video`。

## 5. 实战“一鱼多吃”协同流程

1. **共享第 0 层（做 1 遍）**：选题绑定 → `preresearch` 具名签批 → 汇总真实截图 / 录屏 / 数据 / 引用 → `copy_review` 人审。
2. **产出 2 份核心母本**：
   - 视频母版（`1080×1920`）：通吃 YouTube Shorts + 小红书时控制 `≤180s`；仅发抖音 / 视频号 / 快手 / B站时可放宽至 5–15 min；
   - 图文母稿（Markdown）：保留完整论据、带语言标的代码块、本地化原图及 ALT。
3. **分组适配（不重写 13 遍）**：
   - 视频侧：准备 3 套标题（≤20 字 / 24–30 字 / 60–70 字）+ 2 种封面裁切（`3:4` / `16:9`），补齐 B站 `--tid`、抖音 `douyin_policy_ack`、视频号优先 `--draft`；
   - 图文长文族（公众号 / 知乎 / CSDN / 掘金）：复用母稿，按平台补封面比例、标签、分类、`ai_assistance`、`evidence`；
   - 图文信息流族（头条 / 微博）：重拟 24–30 字短标题并短段化，微博补导语和 `#话题#` 短博；
   - X 独立轨：按对应账号语言重写 280 加权字符短帖或 `x_longform`。
4. **人工确认与回填**：离线测试或草稿成功均不代表已发布；人工审片 / 核对预览后发布，并登记真实平台 URL 进入复盘。

## 6. 注册表真实状态边界

`config/registry/platforms.json` 当前保持 **1 `INTEGRATED` / 8 `PLANNED`**（仅 `x` 为 `INTEGRATED / MANUAL_ONLY`）。`juejin`、`toutiao`、`weibo`、`kuaishou` 为仅交付渠道（`registry_row: false`），不得用于升级注册表状态。真实账号试点与开放项统一以 GitHub Issues/PRs 及 [SPEC-PLATFORM-DELIVERY-AUTOMATION.md](SPEC-PLATFORM-DELIVERY-AUTOMATION.md) 为准。
