# X-SuperPlay-ContentOps

> 从选题到运营复盘的多平台自媒体自动化工作流。

简体中文 · [English](README.en.md)

> 最后验证：2026-12-22，`main` @ `b23c3870`。交接用 `scripts/*_deliver.py` 与 `x_longform.py`。旧批量入口与 dispatch 失败即关闭（`DEPRECATED_ENTRY_POINT`）。X 仅人工。注册表仍为 1 `INTEGRATED` / 8 `PLANNED`。实账号回读为 `NOT_RUN`。
>
> 最后验证：2026-12-21，基线 `07f10311`。7 个图文平台的权威入口是 `scripts/*_deliver.py`。注册表仍为 9 行（1 `INTEGRATED`：`x`；8 `PLANNED`），发布计数为 0。

ContentOps 面向自媒体创作者和运营者，将选题、信源与原始素材加工成可审阅的图文或视频，按平台规格交接，再把发布回执与表现数据带回下一轮选题。长期目标是打通从零制作到运营复盘的全流程自动化，并按平台、账号和动作逐项验收。

**当前发布策略为人工发布。** X 交接为人工包，公众号具备受授权的草稿工作流，其他通道以[平台注册表](config/registry/platforms.json)和[平台状态](docs/PLATFORM-INTEGRATION-STATUS.zh-CN.md)为准。草稿回读、人工发布与运营复盘各有独立的证据。

## 工作流与双线架构

两条产线共享同一套证据、账号 DNA 与预研签批，在生产层按介质分叉，在交付层按平台规格分叉；每一步都由门禁保护且留下回执。

```text
战略与事实层（外部仓）               X-SuperPlay-Strategy / OPC-Blueprint
        │  Content Bundle（须 status=approved）+ 只读战略状态镜像
        ▼
┌─ 共享证据与决策层 ────────────────────────────────────────┐
│ evidence/（SourceArtifact 权限感知 · ClaimLedger 引文校验）│
│ hotspots/（15 源）/ 主动主题 → 账号 DNA → ContentIntent    │
│ → Brief → PRECOPY_RESEARCH 签名门禁（preresearch.py）      │
└───────────────────────────────────────────────────────────┘
        │
        ├── 图文线 GRAPHIC_TEXT（contentops.copy-to-graphic/v1，7 阶段）
        │   brief → outline → draft → images → layout → quality → delivery
        │   入口：make_content.py（6 个门禁）→ 各平台 `scripts/*_deliver.py`
        │         （写草稿前经过 delivery_gate.py；不走 graphic_deliver.py）
        │
        ├── 视频线 VIDEO（contentops.copy-to-video/v1，10 阶段）
        │   brief → audience → research → script → audio → storyboard
        │   → assets → compose → quality → delivery
        │   入口：ingest_recording.py（1024 裁切录屏；未来智能禁录屏）
        │         → make_content.py（8 个门禁）→ Easel v0.3.0 / Huashu
        │         → qc_video.py / ASR 回检 → platform_adapt.py → video_deliver.py
        │
        └── X 人工编辑轨道 X_EDITORIAL（MANUAL_ONLY）
            入口：x_deliver.py（复用 x_post.py / x_daily.py）
        │
        ▼
┌─ 交付层（只打包或建草稿，绝不自动发布） ──────────────────┐
│ 图文 / 文本（graphic-platforms.yaml，7 平台）：            │
│   API 草稿   wechat_article（wechatpy:draft）              │
│   浏览器桥   Wechatsync：zhihu · csdn · toutiao · weibo · wechat 备选 │
│   编辑器直连 juejin（playwright:juejin，不是 wechatsync:juejin）       │
│   人工发布   x（MANUAL_ONLY；不调用发布 API）              │
│                                                            │
│ 视频（video-platforms.yaml，6 平台 → 外部 sau 上传器）：   │
│   douyin（需 douyin_policy_ack）· shipinhao（支持 --draft）│
│   xiaohongshu_video · bilibili（必填 --tid）· kuaishou*    │
│   youtube（Shorts ≤180s）                                  │
│   * 为仅交付渠道，无注册表行；排除 tiktok / ig_reels / weibo_video │
└───────────────────────────────────────────────────────────┘
        │
        ▼
   人工审核 → 手动发布 → 人工登记真实 URL
   指标回流：wechat_metrics.py / bilibili_metrics.py（需授权）
             x_learning_loop.py / platform_learning_loop.py（离线 CSV）
```

> 状态口径：`config/registry/platforms.json` 当前为 **9 行**（1 `INTEGRATED`：`x`；8 `PLANNED`），发布计数为 0。上传器 exit 0 仅记 `UPLOADER_EXIT_0`；海外候选 `threads` / `instagram` / `facebook` 仅在 [channel-candidates.json](config/registry/channel-candidates.json) 中登记为 `PRE_CANONICAL`，不进入运行时路由。

## 平台矩阵（`main` 基线）

### 图文 / 文本自媒体（7 平台）

| 平台 | `platform_id` | 注册表状态 | 产线 / 格式 | 交付通道 | 核心规格 / 说明 |
| --- | --- | --- | --- | --- | --- |
| 微信公众号 | `wechat_article` | `PLANNED`（`DRAFT_ONLY`） | `GZH_EDITORIAL` / HTML | `gzh_deliver.py` → `wechatpy:draft` | 标题硬 64 / 软 25，封面 `2.35:1` |
| 知乎 | `zhihu` | `PLANNED`（`DRAFT_ONLY`） | `ARTICLE_EDITORIAL` / MD | `zhihu_deliver.py` → `wechatsync:zhihu` | 标题硬 100 / 软 60，封面 `16:9` |
| CSDN | `csdn` | `PLANNED`（`DRAFT_ONLY`） | `ARTICLE_EDITORIAL` / MD | `csdn_deliver.py` → `wechatsync:csdn` | 标题硬 100 / 软 60，封面 `16:9` |
| X | `x` | `INTEGRATED`（`MANUAL_ONLY`） | `X_EDITORIAL` / Text | `x_deliver.py` 人工包 | **280 加权字符**；选配 `1600×900` + ALT |
| 掘金 | `juejin` | 无（仅交付渠道） | `ARTICLE_EDITORIAL` / MD | `juejin_deliver.py` → `playwright:juejin` | 标题硬 100 / 软 50，封面 `16:9`；分类与标签必填 |
| 头条号 | `toutiao` | 无（仅交付渠道） | `ARTICLE_EDITORIAL` / HTML | `toutiao_deliver.py` → `wechatsync:toutiao` | 标题硬 30 / 软 24，封面 `16:9` |
| 微博 | `weibo` | 无（仅交付渠道） | `GRAPHIC_TEXT` / HTML | `weibo_deliver.py` → `wechatsync:weibo` | 头条文章：标题硬 32，封面 `16:9` |

> `xiaohongshu_image` 在 `main` 基线位于 `graphic-platforms.yaml` 的 `excluded`（小红书整体归视频线，见 [平台状态](docs/PLATFORM-INTEGRATION-STATUS.zh-CN.md)）。

### 视频自媒体（6 平台）

| 平台 | `platform_id` | 注册表状态 | 画幅 / 时长 / 上限 | 标题（硬/软） | 封面 / 上传器 |
| --- | --- | --- | --- | --- | --- |
| 抖音 | `douyin` | `PLANNED` | 9:16 / ≤900s / ≤4GB | 55 / 30 | `3:4` 必填 · `sau (douyin)` · 需 `douyin_policy_ack` |
| 微信视频号 | `shipinhao` | `PLANNED` | 9:16 / ≤1800s / ≤2GB | 22 / 16 | `3:4` 必填 · `sau (tencent)` · **唯一支持 `--draft`** |
| 小红书（视频） | `xiaohongshu_video` | `PLANNED` | 9:16 / ≤300s / ≤1GB | 20 / 20 | `3:4` · `sau (xiaohongshu)` · 权利未解（#51） |
| B站 | `bilibili` | `PLANNED` | 9:16 / ≤3600s / ≤8GB | 80 / 60 | `16:9` · `sau (bilibili)` · 必填 `--tid`；公开计数可读 |
| 快手 | `kuaishou` | 无（仅交付渠道） | 9:16 / ≤600s / ≤2GB | 30 / 24 | `3:4` · `sau (kuaishou)` |
| YouTube | `youtube` | `PLANNED` | 9:16 / ≤180s / ≤12GB | 100 / 70 | `16:9` · `sau (youtube)` · Shorts 竖版窗口 |

## 分层入口

| 层 | 主要职责 | 仓库入口 |
| --- | --- | --- |
| 选题与证据 | 绑定账号、内容意图、来源与预研审批 | [路由](src/contentops/routing/) · [内容合约](src/contentops/content_kernel/) |
| 内容制作 | 图文、视频和 X 编辑交付，产出可审核的成品 | [make_content.py](scripts/make_content.py) · [Easel 运行时](docs/UPSTREAM-EASEL.zh-CN.md) |
| 审核与交接 | 复用生产门禁，按目标规格打包，独立检查账号权限 | [生产门禁](scripts/production_gates.py) · [video_deliver.py](scripts/video_deliver.py) · [platform_delivery.py](scripts/platform_delivery.py) |
| 运营回路 | 登记实际发布回执，按账号和窗口复盘指标 | [运营流程](docs/PLATFORM-LOCAL-LEARNING-LOOP.md) · [指标回顾](docs/METRICS-REVIEW.md) |

## 快速开始

在仓库根目录用 Python 运行。以下命令只检查本地注册表、交付配置和开发门禁。

```bash
python scripts/platforms.py check
python scripts/gzh_deliver.py --help
python scripts/x_deliver.py --help
python scripts/zhihu_deliver.py --help
python scripts/juejin_deliver.py --help
python scripts/toutiao_deliver.py --help
python scripts/csdn_deliver.py --help
python scripts/weibo_deliver.py --help
python scripts/x_longform.py --help
python scripts/dev_check.py
```

`platform_delivery.py list` 与 `self-test` 仍是离线诊断。`graphic_deliver.py` 与 `platform_delivery.py dispatch` 失败即关闭（`DEPRECATED_ENTRY_POINT`）。

真实素材制作与交付入口见[运行手册](docs/RUNBOOK.zh-CN.md)。平台账号和现有能力以[当前状态](docs/CURRENT-STATE.zh-CN.md)与对应回执为准。

## 逐平台推进与 Orca Bot 路线

按 **架构 → Spec → 逐平台开发 → 真实验证微调 → Orca 分平台 Bot** 的顺序推进，每打通一个平台验收一个，不并行铺开未验证的自动发布：

1. **图文线单一入口**：每个平台只走对应的 `scripts/*_deliver.py`。`graphic_deliver.py`、`gzh_workflow_run.py` 与 `platform_delivery.py dispatch` 已废弃，不能写草稿。
2. **图文 Orca Bot**：白名单只包含上述 7 个入口，停在草稿回读或人工包。
3. **M4 · 视频线（当前主开发重点）**：先选一个有权利与账号条件的平台（推荐视频号 `--draft` 或 B站），用真实成片跑通质检与交接，再扩展抖音 / 小红书视频 / 快手 / YouTube。
4. **M5 · 运营闭环**：接入定时待审队列、发布回执与获准指标来源，驱动下一轮选题。
5. **M6-Video · 视频 Orca Bot**：在视频单平台通过真实验证与微调后，逐个启用对应 Orca Bot（只调用受门禁入口、在人工审片节点停下、统一写入回执）。

- [逐平台开发与 Orca Bot Spec](docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md) — 双线契约、M1–M6 验收用例、Orca Bot 职责设计及 GitHub 治理。
- [架构](docs/ARCHITECTURE.zh-CN.md) · [平台集成状态](docs/PLATFORM-INTEGRATION-STATUS.zh-CN.md) · [完整文档索引](docs/INDEX.zh-CN.md)。
- [贡献指南](CONTRIBUTING.zh-CN.md) · [安全政策](SECURITY.zh-CN.md) · [许可证](LICENSE)。
