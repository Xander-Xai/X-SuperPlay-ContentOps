---
translation_of: docs/CURRENT-STATE.md
language: zh-CN
translation_status: synced
---

# 当前状态

[English](CURRENT-STATE.md) | [简体中文](CURRENT-STATE.zh-CN.md)

> 最后验证：2026-12-26（`bf1a62f2`，基于 Draft #423 叠建）。视频生产、质检、动效、多模态验收包与交付模块已接入共享 `probe.py` 探测与哈希缓存、单遍 FFmpeg 质检/封面、`video_delivery_ops` 模块化拆解及 VIDEO 条件式 `creator_grill` 门禁。所有真实平台实测仍为 `NOT_RUN`。
> 最后验证：2026-12-25（`bf1a62f2`）。视频链候选 #423，非 main：已离线验证账号目标分版与当前文件质检归属，B 站原生 1920×1080、抖音/视频号/小红书账号竖版各有独立静音诊断项目。不代表真人听审、作品审美或真实平台验收。
> 最后验证：2026-12-24（`feat/x-articles-wechatsync-draft`，PR #420，已合入 `main` @ `bf1a62f2`）。新增 X Articles `wechatsync:x` 仅草稿同步、日计划首发/节奏字段（`graphic_daily.py`）、平台合规与时效台账（`graphic-platforms.yaml`）、离线通道预检（`platform_delivery.py health`），以及统一 `image_router`、`browser_runtime`、`creator_grill` 门禁、`batch_deliver.py --manifest` 与 `draft_attempts.py supersede`；掘金默认使用独立 profile（`.runtime/juejin-browser`），WeChatSync 启动前校验扩展 `>= 2.0.11`。实盘验收、掘金登录与 token 轮换仍为外部操作项。
> 最后验证：2026-12-22，生产代码基线为 `main` @ `dc1620d5`。仓库验证与平台实跑验收分别记录。

## 已有能力

| 环节 | 已核对的仓库能力 | 执行入口与依据 |
| --- | --- | --- |
| 预研与共用生产 | 已有账号路由、预研签批、事实与证据关联、文案审核及 Bundle 交接。`make_content.py` 是稳定生产入口。 | [生命周期](CONTENT-LIFECYCLE-STAGES.md) · [预研](PRECOPY-RESEARCH.zh-CN.md) · [运行手册](RUNBOOK.zh-CN.md) |
| 图文 | 七个平台与两个账号可规划为 14 个目标。共用交付简报、原生打包、适用的草稿检查及账号锁已实现，离线校验已通过。 | [平台交付 Spec](SPEC-PLATFORM-DELIVERY-AUTOMATION.md) · [平台状态](PLATFORM-INTEGRATION-STATUS.zh-CN.md) |
| X 编辑轨道 | 短帖人工发布（`MANUAL_ONLY`），X Articles 支持经 `wechatsync:x` 仅建草稿不发布；按账号隔离交付包、稿件建议和本地指标复盘。已确认的账号身份与兼容规则由交付 Spec 维护。 | [X 交付与身份](SPEC-PLATFORM-DELIVERY-AUTOMATION.md#24-x-身份隔离) · [X 本地运营](X-LOCAL-LEARNING-LOOP.md) |
| 视频 | 固定版本 Easel、视频制作与质检、平台交付包和人工审片环节可用，双账号真实交付仍待验收。 | [质量标准](QUALITY-STANDARD.zh-CN.md) · [视频实跑验收](REAL-DELIVERY-ACCEPTANCE.md) |
| 运营 | 每日简报汇总选题、排期、图文矩阵与账号语感样本，已有本地指标回收、实验复盘和读者反馈入箱。 | [编辑运营](EDITORIAL-OPS.md) · [指标回收](METRICS-REVIEW.md) |

Easel 固定为 `v0.3.0`（`bb3c8ff0463f`），TrendRadar 固定为 `v6.11.0`（`ceabb027`）。实际可用性由本机已安装的运行时和授权配置决定。 [Easel 锁文件](../runtime/easel.lock.json) · [TrendRadar 锁文件](../runtime/trendradar.lock.json)

## 实跑验收

- **图文。** 微信公众号、知乎、CSDN、X、掘金、头条号、微博共同验收原生交接、人工发布和 URL、指标观测、反馈复盘和资产归档。核对基线的实跑验收仍为 `NOT_RUN`。各平台、账号和动作的具体任务见[交付 Spec](SPEC-PLATFORM-DELIVERY-AUTOMATION.md)和 [GitHub Issues](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues)。
- **视频。** 对交付的确切成片检查字幕、音轨与素材权利，分别记录人工审片与真实交付。双账号样本由 [#199](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/199) 跟踪。
- **复盘与资产。** 后续选题使用已验证的发布与指标、经允许记录的读者反馈。知识库投影和衍生分析处于提案阶段。 [反馈闭环 #224](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/224) · [知识库与分析 Spec](SPEC-KNOWLEDGE-AND-ANALYTICS.md)

## 核验入口

| 要查什么 | 去哪里核验 |
| --- | --- |
| 当前开放任务与合并状态 | [GitHub Issues](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues) · [Pull requests](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pulls) |
| 平台支持的动作和账号范围 | [平台状态](PLATFORM-INTEGRATION-STATUS.zh-CN.md) · [图文配置](../config/platforms/graphic-platforms.yaml) · [视频配置](../config/platforms/video-platforms.yaml) |
| 运行及规则变化的证据 | 查实际动作与产物对应的回执、现行 Spec 或 ADR 及验收 Issue。核验范围见[测试计划](TEST-PLAN.zh-CN.md)。 |
| 历次状态与核验细节 | [2026-12-22 中文冻结快照](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/dc1620d54c11d3d20770a690f44aa6bc57a43836/docs/CURRENT-STATE.zh-CN.md) · [英文冻结快照](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/dc1620d54c11d3d20770a690f44aa6bc57a43836/docs/CURRENT-STATE.md) · [文档索引](INDEX.zh-CN.md) |

### Git — 2026-12-26

| 项目 | 核对基线 |
| --- | --- |
| 默认分支 | `main` @ `bf1a62f2` |
| 视频候选 | `refactor/251-video-chain-ai-hero`（基于 Draft #423 叠建，未合入） |

### Git — 2026-12-25

| 项目 | 核对基线 |
| --- | --- |
| 默认分支 | `main` @ `bf1a62f2` |
| 视频候选 | Draft #423，未合入 |

### Git — 2026-12-24

| 项目 | 核对基线 |
| --- | --- |
| 默认分支 | `main` @ `63b46a20` |

### Git — 2026-12-22

| 项目 | 核对基线 |
| --- | --- |
| 默认分支 | `main` @ `dc1620d5` |

Draft #423 另实跑 HyperFrames 显式本地导入，经原 M5 分镜，两个原生6秒静音镜头。未授权自动渲染，不等于成片、听审或平台验收，主线状态见上。

**Draft #423 AB08（未进入 main）**：统一 `make_content.py run --mode STRICT` 正式视频入口，旧三种直接生产停用；当前研究、账号与独立平台槽一致。1024 含快手五个本地目标、未来智能三个，YouTube 无账号。实测画轨采用当前账号45–60／30–300秒约束。无真实草稿、上传、发表或运营验收；详见 [SPEC](SPEC-VIDEO-AROLL-BROLL.md)。

**Draft #423 AB07（未进入 main）**：本地 whisper.cpp 固定源和多语模型/当前源音权益与指纹、独立检测、精确真人听审、实际录屏割合/构图角色/静态时长/最终音轨验证已接当前工程门。本云未安装模型/CLI，无有声真实验收；未发配置、权重或私材，无线上检测。

**Draft #423 AB07/09 最终移交（未进入 main）**：当前所有显式镜头重算实际 cue 时窗，正式合成及复核只接受本项目获权配音、同源检测、字幕及已审核支持音轨；native/KEEP 拒绝。五平台、八账号目标本地制作/人工交接及同龄回填合同已列于 [SPEC](SPEC-VIDEO-AROLL-BROLL.md)。原声 A-roll 未支持；自动草稿0/5、真实平台0/8。无新素材及合法实际音源/检测器、真人审片与账号实测，不能宣称全部完成。
