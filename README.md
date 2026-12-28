# X-SuperPlay-ContentOps

> 从选题到运营复盘的多平台自媒体自动化工作流。

简体中文 · [English](README.en.md)

> 最后验证：2026-12-29（PR #496–#499 合入 `main` @ `f5915c00`：#498 以 `contentops.motion-backend/v1` 统一 M5 动效后端权威并绑定进预检回执与动效阶段，缺/过期回执以 `MOTION_PREFLIGHT_REQUIRED` / `MOTION_PREFLIGHT_STALE` 失败即关闭；#496 新增 5 个 Manim 场景、`sub_beats` 与 TinyTeX 探测；#497 补齐证据回归；仅离线校验，实跑仍为 `NOT_RUN`。）
> 最后验证：2026-12-28（PR #491 视频收敛候选：加固畸形 intent、损坏预览回执、双分支数字人 opt-out 冲突与 preview 标记；仅离线校验，实跑仍为 `NOT_RUN`。）
> 最后验证：2026-12-28（`salvage/424-x-draft-source-fail-closed`：历史 `x-article-sync.md` 无回执时 execute fail-closed，dry-run 不覆盖；仅离线。）
> 最后验证：2026-12-28（PR #478 / #140-T4：提取 `m5_finalize.py` 并移除未调用别名；仅离线，行为不变。）
> 最后验证：2026-12-27 — 与受保护的 `main` @ `118ab6a2` 同步：#441 显式在线 ASR 出口/成本授权、#442 合成项目锁与崩溃恢复、#438 运营者 BGM 曲库与 #377 原生尾段混音共存均保留；仅离线验证，未发布。
> 最后验证：2026-12-27 — 草稿 #370（`fix/visual-material-advice`）：视频制作预检支持按需只读的本地分镜取材建议（`check --visual-advice`）。建议不代表许可制作或发布，也不改文件。
> 最后验证：2026-12-27（Issue #258，`fix/258-ci-skill-baseline`）——Issue #258 新增共用离线测试汇报器（SKIP 与 PASS 分开计数、明确执行数、有跳过时不再声称 All N passed）、`dev_check` 的 repo/host_specific 分类，以及只读的工作树本地 Skill store 优先；跨仓库宿主同步为 `NOT_RUN`。
> 最后验证：2026-12-27（Issue #256 AC2–AC4 运行时安全，基于 `main` @ `84d788a5`）。`easel_engine.py switch` 同步保持 active/role 一致并拒绝别名/重叠目标根；`easel_host` 默认解析活动引擎树并向锁投影不一致或别名/重叠路径阻断；解析器拒绝别名/逃逸/重叠路径；media-use 受信锁将 `verb_prefix` 绑定到已批准基线；M5 在合成前预检必需运行时。仅合成夹具，未做真实渲染或发布。
> 最后验证：2026-12-27（PR #443 主线同步：`main` @ `d631ab4e` 已含 #441 ASR 外发/成本授权与 #442 合成锁/恢复，并保留 #424 图文视觉证据复切）。仅离线验证，真实平台交付仍为 `NOT_RUN`。
> 最后验证：2026-12-26（#424 复切，基于 `main` @ `176973ae`；Refs #253 #255 #295，承接 #421 剩余图文条款）。声明 `visual_evidence_required` 的当前图文 brief 执行逐图 role/origin/ALT/AIGC/权利/位置契约，把图片与权利文档字节绑定进文案审核和回执（`visual_binding`），交付前须有已绑定回执（未绑定的本地回执进入 `RECONCILE_DELIVERY`，不会升级）。Studio 预览检查兼容 Windows 换行；真实平台交付仍为 `NOT_RUN`。
> 最后验证：2026-12-26（草稿 PR #376，Refs #294）。明确声明循环 BGM 的作品须在交接前核对音轨覆盖画面时序（首尾缺口 ≤ 0.12 秒）；显式零 `bgm_volume` 保持静音，检查失败不替换已有终版。
> 最后验证：2026-12-26（fix/306-qc-artifact-binding-governed，基于受保护的 main @ 2f5d5987；Issue #306）。技术 QC 回执绑定实测视频 SHA-256：字节未变才保持有效，同路径替换或旧版仅路径回执视为过期，可变输入或 QC 进程失败不能把旧 PASS 升级，重新对当前字节执行 QC 可恢复有效性。人工审核与发布门禁保持关闭；assembler 原子化留在独立任务（#319）。
> 最后验证：2026-12-26（#311 离线候选）。受支持的强制重渲只绕指定镜头缓存，并核验本次制品后才记完成。
> 最后验证：2026-12-26（`feat/graphic-account-isolation-image-strategy`，基于 `main` @ `bf1a62f2`）。新增按账号隔离的浏览器 profile 与登录身份校验（`account_profiles.py`、`platform_account_identities.json`）；全部图文 `asset_kind` 统一走 `codex → minimax → html`，内置 skill 参考原文与 `knowledge-comic` 技能卡；交付回执区分 `*-receipt-preview.json`、`*-receipt-attempt.json` 与已验证回执；自检以 `canonical_graphic_routes_tracked` 取代 `x_api_sdk_available`。注册表状态、实账号回读 `NOT_RUN` 与人工发布边界不变。
> 最后验证：2026-12-26（#320 离线 ASR 边界，基于 `main` @ `2f5d5987`）。语音回检的默认线上入口停用：缺少检测证据记为 `SKIPPED` 并提示人工复听，账号绑定自动产线在缺少证据时停止；没有真实外发、凭据、扣费或发布。
> 最后验证：2026-12-24（图文闭环整改分支，基于 `main` @ `63b46a20`）。新增 `scripts/batch_deliver.py`（支持 `--manifest`）、`scripts/creator_grill.py`、`scripts/graphic_image.py` 与 `scripts/draft_attempts.py supersede`；七平台仍走各自 `scripts/*_deliver.py`，旧 `graphic_deliver.py` 与 dispatch 保持失败即关闭。WeChatSync 扩展低于 `2.0.11` 时拒绝启动；掘金默认使用 `.runtime/juejin-browser`；注册表与人工发布边界不变。
> 最后验证：2026-12-22，`main` @ `b23c3870`。交接用 `scripts/*_deliver.py` 与 `x_longform.py`。旧批量入口与 dispatch 失败即关闭（`DEPRECATED_ENTRY_POINT`）。X 仅人工。注册表仍为 1 `INTEGRATED` / 8 `PLANNED`。实账号回读为 `NOT_RUN`。
>
> 最后验证：2026-12-21，基线 `07f10311`。7 个图文平台的权威入口是 `scripts/*_deliver.py`。注册表仍为 9 行（1 `INTEGRATED`：`x`；8 `PLANNED`），发布计数为 0。
> 最后验证：2026-12-20 — 候选 #292：运行手册新增按需分镜取材检查。建议不代表准许制作或发布。
> English mirror: 2026-12-20 — see the dated Chinese entry above.
> 最后验证：2026-12-19。视频候选只有完整解码后才替换旧文件；工作台以实际视频 SHA-256 确认 QC。默认不发布；同名重渲需重验。

ContentOps 面向自媒体创作者和运营者，将选题、信源与原始素材加工成可审阅的图文或视频，按平台规格交接，再把发布回执与表现数据带回下一轮选题。长期目标是打通从零制作到运营复盘的全流程自动化，并按平台、账号和动作逐项验收。

**当前发布策略为人工发布。** X 交接为人工包，公众号具备受授权的草稿工作流，其他通道以[平台注册表](config/registry/platforms.json)和[平台状态](docs/PLATFORM-INTEGRATION-STATUS.zh-CN.md)为准。草稿回读、人工发布与运营复盘各有独立的证据。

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

    subgraph LG["图文线 GRAPHIC_TEXT + X（7 平台）"]
        G1["线内共享：graphic_brief.py · platform_audit.py · delivery_gate · draft_attempts"]
        G2["API 草稿：wechat_article（gzh_deliver.py → wechatpy:draft）"]
        G3["浏览器桥：zhihu · csdn · toutiao · weibo（wechatsync）"]
        G4["编辑器直连：juejin（juejin_deliver.py → playwright:juejin）"]
        G5["X 独立轨：x_deliver.py · x_longform.py · x_daily.py（MANUAL_ONLY）"]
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

## 平台矩阵（`main` 基线）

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

用 `python scripts/platform_delivery.py status` 查看七个图文交付入口及注册表证据。`list`、`health`、`self-test` 提供离线诊断。旧 `graphic_deliver.py` 和 `platform_delivery.py dispatch` 拒绝交付。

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
