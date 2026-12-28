# X-SuperPlay-ContentOps

> 从选题到运营复盘的多平台自媒体自动化工作流。

简体中文 · [English](README.en.md)

> 最后验证：2026-12-26（#424，`6733a6b5`）。图文本地草稿写入保留原换行，Studio 预览核对统一 CRLF/CR 以通过 Windows 验收；未绑定的本地回执保持 `RECONCILE_DELIVERY` 且无交接来源，不再提升为人工交接。平台资格与人工发布边界不变。
> 最后验证：2026-12-25 新图文工作流绑定具体正文视觉用途、实际图字节、当前权利与成品版本；纯文字原生内容不需要强制生成配图。当前候选离线复验不代表真实平台授权或成品审核。
> 最后验证：2026-12-24（图文闭环整改分支，基于 `main` @ `63b46a20`）。新增 `scripts/batch_deliver.py`（支持 `--manifest`）、`scripts/creator_grill.py`、`scripts/graphic_image.py` 与 `scripts/draft_attempts.py supersede`；七平台仍走各自 `scripts/*_deliver.py`，旧 `graphic_deliver.py` 与 dispatch 保持失败即关闭。WeChatSync 扩展低于 `2.0.11` 时拒绝启动；掘金默认使用 `.runtime/juejin-browser`；注册表与人工发布边界不变。
> 最后验证：2026-12-22，`main` @ `b23c3870`。交接用 `scripts/*_deliver.py` 与 `x_longform.py`。旧批量入口与 dispatch 失败即关闭（`DEPRECATED_ENTRY_POINT`）。X 仅人工。注册表仍为 1 `INTEGRATED` / 8 `PLANNED`。实账号回读为 `NOT_RUN`。
>
> 最后验证：2026-12-21，基线 `07f10311`。7 个图文平台的权威入口是 `scripts/*_deliver.py`。注册表仍为 9 行（1 `INTEGRATED`：`x`；8 `PLANNED`），发布计数为 0。

ContentOps 面向自媒体创作者和运营者，将选题、信源与原始素材加工成可审阅的图文或视频，按平台规格交接，再把发布回执与表现数据带回下一轮选题。长期目标是打通从零制作到运营复盘的全流程自动化，并按平台、账号和动作逐项验收。

**当前发布策略为人工发布。** X 交接为人工包，公众号具备受授权的草稿工作流，其他通道以[平台注册表](config/registry/platforms.json)和[平台状态](docs/PLATFORM-INTEGRATION-STATUS.zh-CN.md)为准。草稿回读、人工发布与运营复盘各有独立的证据。

当前候选：图文按实际需制作的平台/账号显式选定，不强制十四格。使用 `graphic_daily.py template --day <date> --target <platform>:<account>`，可重复选目标；未选不制作，跳过理由留存，实际 handle 由本人确认。注册表9个证据行不变，掘金、头条、微博可经共享 route 找到本地入口但仍为 `DELIVERY_SPEC_ONLY`。人工实际发布版本及三窗同龄数据须独立回填、具名复核。非 X 原生脚本直接调用仅本地预演；正式草稿只从当前日清单 `batch_deliver.py --manifest ... --execute` 进入，须已有独立具名当前实际本地成品审核、当前上游与素材权利审定、单账号和具名实际 handle/通道许可确认。旧 root/native execute、独立微信 publish 和 Node 上传在外部动作前拒绝。未知结果先对账。双产线账号做图文时在已有 content_route 选择 `--pipeline GRAPHIC_TEXT`（映射既有 TEXT_ARTICLE）；正式稿须先经本人预研和 Creator Grill。 Studio 只读当前来源及所选成品；实际平台资格与公开发布仍须本人核实。

## 工作流与双线架构

两条产线共享同一套证据、账号 DNA 与预研签批，在生产层按介质分叉，在交付层按平台规格分叉；每一步都由门禁保护且留下回执。

```mermaid
flowchart TB
    EXT["战略与事实层（外部仓）<br/>X-SuperPlay-Strategy / OPC-Blueprint<br/>Content Bundle（status=approved）+ 只读战略镜像"]

    subgraph L0["共享证据与决策底座（第 0 层：只做 1 次）"]
        E1["evidence/：SourceArtifact · ClaimLedger 引文校验"]
        E2["hotspots/（15 源）/ 选题 → 账号 DNA → ContentIntent → Brief"]
        E3["PRECOPY_RESEARCH 签名门禁（preresearch.py）"]
        E4["统一门禁入口：make_content.py · production_gates.py"]
        E1 --> E2 --> E3 --> E4
    end

    subgraph LG["图文线 GRAPHIC_TEXT（含 X，7 平台）"]
        G1["线内共享：graphic_brief.py · platform_audit.py · delivery_gate · draft_attempts"]
        G2["API 草稿：wechat_article（gzh_deliver.py → wechatpy:draft）"]
        G3["浏览器桥：zhihu · csdn · toutiao · weibo（wechatsync）"]
        G4["编辑器直连：juejin（juejin_deliver.py → playwright:juejin）"]
        G5["X 原生分支：x_deliver.py · x_longform.py · x_daily.py（MANUAL_ONLY）"]
        G1 --> G2 & G3 & G4 & G5
    end

    subgraph LV["视频线 VIDEO（6 平台）"]
        V1["M5 11 阶段：m5_production.py + workflow/m5_*_stage.py"]
        V2["合成与质检：Easel v0.3.0 / Huashu · qc_video.py · ASR 回检"]
        V3["6 平台适配：douyin · shipinhao · xiaohongshu_video · bilibili · kuaishou* · youtube"]
        V1 --> V2 --> V3
    end

    subgraph L3["人工收口与复盘（绝不自动发布）"]
        O1["人工审核 → 手动发布 → 人工登记真实 URL"]
        O2["指标回流：wechat_metrics / bilibili_metrics（需授权）· 离线 CSV 复盘"]
        O1 --> O2
    end

    EXT --> L0
    E4 -->|"copy-to-graphic/v1"| G1
    E4 -->|"copy-to-video/v1"| V1
    G2 & G3 & G4 & G5 & V3 --> O1
```

> 状态口径：`config/registry/platforms.json` 当前为 **9 行**（1 `INTEGRATED`：`x`；8 `PLANNED`），发布计数为 0。上传器 exit 0 仅记 `UPLOADER_EXIT_0`；海外候选 `threads` / `instagram` / `facebook` 仅在 [channel-candidates.json](config/registry/channel-candidates.json) 中登记为 `PRE_CANONICAL`，不进入运行时路由。

## 平台矩阵（`main` 证据基线；候选本地 route 另见上文）

> **如何理解“注册表状态”？** `config/registry/platforms.json` 只记录**已绑定公开账号且完成实测的证据级别**，不等于“有没有写代码”：
> - **`INTEGRATED`（`MANUAL_ONLY`）**：`x` 已绑定公开账号行（`x-superplay-english`）且定位就是人工包，无需真实草稿回读即可满足离线集成。
> - **`PLANNED`（`DRAFT_ONLY`）**：`wechat_article` / `zhihu` / `csdn` 等**交付代码与离线单测均已完备**，但尚未绑定公开账号并提交真实后台草稿回读回执，因此证据级别停留在 `PLANNED`。
> - **`仅交付渠道（未入注册表）`**：`juejin` / `toutiao` / `weibo` / `kuaishou` 均**已有完整交付代码与单测**，因属后期扩展的交付通道（`registry_row: false`），不占原 9 行战略注册表名额。

### 图文 / 文本自媒体（7 平台）

| 平台 | `platform_id` | 注册表状态 | 产线 / 格式 | 交付通道 | 核心规格 / 说明 |
| --- | --- | --- | --- | --- | --- |
| 微信公众号 | `wechat_article` | `PLANNED`（`DRAFT_ONLY`） | `GZH_EDITORIAL` / HTML | `gzh_deliver.py` → `wechatpy:draft` | 标题硬 64 / 软 25，封面 `2.35:1` |
| 知乎 | `zhihu` | `PLANNED`（`DRAFT_ONLY`） | `ARTICLE_EDITORIAL` / MD | `zhihu_deliver.py` → `wechatsync:zhihu` | 标题硬 100 / 软 60，封面 `16:9` |
| CSDN | `csdn` | `PLANNED`（`DRAFT_ONLY`） | `ARTICLE_EDITORIAL` / MD | `csdn_deliver.py` → `wechatsync:csdn` | 标题硬 100 / 软 60，封面 `16:9` |
| X | `x` | `INTEGRATED`（`MANUAL_ONLY`） | `X_EDITORIAL` / Text | `x_deliver.py` 人工包 | **280 加权字符**；选配 `1600×900` + ALT |
| 掘金 | `juejin` | 仅交付渠道（未入注册表，`DRAFT_ONLY`） | `ARTICLE_EDITORIAL` / MD | `juejin_deliver.py` → `playwright:juejin` | 标题硬 100 / 软 50，封面 `16:9`；分类与标签必填 |
| 头条号 | `toutiao` | 仅交付渠道（未入注册表，`DRAFT_ONLY`） | `ARTICLE_EDITORIAL` / HTML | `toutiao_deliver.py` → `wechatsync:toutiao` | 标题硬 30 / 软 24，封面 `16:9` |
| 微博 | `weibo` | 仅交付渠道（未入注册表，`DRAFT_ONLY`） | `GRAPHIC_TEXT` / HTML | `weibo_deliver.py` → `wechatsync:weibo` | 头条文章：标题硬 32，封面 `16:9` |

> `xiaohongshu_image` 在 `main` 基线位于 `graphic-platforms.yaml` 的 `excluded`（小红书整体归视频线，见 [平台状态](docs/PLATFORM-INTEGRATION-STATUS.zh-CN.md)）。

### 视频自媒体（6 平台）

| 平台 | `platform_id` | 注册表状态 | 画幅 / 时长 / 上限 | 标题（硬/软） | 封面 / 上传器 |
| --- | --- | --- | --- | --- | --- |
| 抖音 | `douyin` | `PLANNED` | 9:16 / ≤900s / ≤4GB | 55 / 30 | `3:4` 必填 · `sau (douyin)` · 需 `douyin_policy_ack` |
| 微信视频号 | `shipinhao` | `PLANNED` | 9:16 / ≤1800s / ≤2GB | 22 / 16 | `3:4` 必填 · `sau (tencent)` · **唯一支持 `--draft`** |
| 小红书（视频） | `xiaohongshu_video` | `PLANNED` | 9:16 / ≤300s / ≤1GB | 20 / 20 | `3:4` · `sau (xiaohongshu)` · 权利未解（#51） |
| B站 | `bilibili` | `PLANNED` | 9:16 / ≤3600s / ≤8GB | 80 / 60 | `16:9` · `sau (bilibili)` · 必填 `--tid`；公开计数可读 |
| 快手 | `kuaishou` | 仅交付渠道（未入注册表） | 9:16 / ≤600s / ≤2GB | 30 / 24 | `3:4` · `sau (kuaishou)` |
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
