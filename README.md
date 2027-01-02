# X-SuperPlay-ContentOps

[![CI](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/workflows/ci.yml)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](pyproject.toml)
[![Policy: local-first | manual publish only](https://img.shields.io/badge/Policy-Local--First%20%7C%20Manual--Publish--Only-red.svg)](SECURITY.md)

> 证据优先的双线自媒体生产与运营工作流：共享证据与门禁 → 图文 7 平台 / 视频 6 平台 → 人工审核、手动发布与复盘回执。

简体中文 | [English](README.en.md)

> 最后验证：2027-01-03，分支 `feat/597-custom-scene-16x9`（Spec #596，T1 #597）：HyperFrames v2 主链解锁 `1920×1080`（16:9）画幅并接通项目内失败关闭的 `custom_scene` 定制场景注入（离线单测与 16:9 `hyperframes check` 通过；30s+ 实跑与具名人审 `NOT_RUN`）。
> 最后验证：2027-01-02. ADR-031 的 HyperFrames v2 单时间轴支持在一个解释场景内依次展示两条可同时读取的比较结果（#556）。
> 最后验证：2027-01-01，分支 `feat/unified-video-master-chain`（ADR-031，Spec #582；T4 #586 / T5 #587）：唯一整片主链为 HyperFrames 0.10.84 统一 v2 producer（`make_content.py check` → `make_content.py run --project <dir> --mode STRICT` → `video_deliver.py pack`；`scripts/render_video_v2.py` 调用同一个 `src/contentops/workflow/video_production.py`），回执 `receipts/produce-video.json`（schema `contentops.produce-video/v2`）、`qc-report-<slug>.json`、`visual-gate.json` 与待具名 `human-review.json`，并原子写出参考 sidecar `assets/captions/default.srt`（成片字幕仍是原生 `hyperframes_captions_track/v1`）；旁白为逐行订阅 TTS（`MiniMaxMPlanProvider`，DNA 音色 `founder_primary_v1` / `speech-2.8-hd`）或显式 `--narration external-audio --narration-audio <path>`，ASR 为人签 `asr_policy` 授权的词级转写并记入 `receipts/asr-usage.json`；H3 数字人书挡已退役（`AVATAR_BOOKENDS_RETIRED`）；M5/Easel 成片链、V1、证据包与 M4.5/demo 整片链已按 ADR-031 从代码、专属测试与 CI 清单删除；Easel 仅保留回环工作台参考；CI 在册套件 197（以 `config/ci/test-suites.json` 实测计数为准，下方历史记录中的 203/204/207 为当时文档误差）。合并后复审跟进 PR #589（分支 `fix/582-final-review-20270101`）删除了残留 M5 动效/预检模块（`m5_motion_stage.py`、`motion_backend.py`、`m5_preflight.py`、`m5_account_dna.py`、`m5_media_use_stage.py`），v2 producer 在任何写入前拒绝脏主工作区（`DirtyCheckoutError` / `DIRTY_MAIN_CHECKOUT`），前置门对任何非空 `pronunciation` 值失败关闭 `V2_PRONUNCIATION_UNSUPPORTED`，主链契约 `config/media/video-master-chain.json` 固定 `tts_model` `speech-2.8-hd` 且 `decision_refs` 含 `ADR-031`（规范 profile sha256 `8ab90d568054635613f7bfad08e2e578a9239d1d8f60fb799f5abb153e0ceb3c`）；在册套件仍为 197/197。
> 最后验证：2027-01-01，分支 `feat/video-chain-v2-consolidation`（ADR-030，Issue #579）：v2 HyperFrames 0.10.84 主链与能力销钉随 #578/#572 落地；本机与仓库只保留 HyperFrames 与 Remotion 引擎（Easel 仅作工作台参考），卸载移除 Manim、Motion Canvas、Huashu Art Motion、Huashu Motion；CI 在册套件 204。
> 最后验证：2027-01-01，分支 `feat/574-master-chain-capability`（Spec #574，Refs #550 #251）：固定 v2 主链能力契约 `config/media/video-master-chain.json`（HyperFrames `0.10.84` 与 runtime/npm 双销钉、`master_chain_profile_sha256` 入回执、`OFF_MAIN_CHAIN_ENGINE` 守卫）；新增 Native `formula_reveal`/`derivation` 模板、导演镜头运动与词锚点、按镜头作用域的字幕高亮、官方安全区；候选晋升前强制两遍 loudnorm + ebur128 复验（−14±1 LUFS、TP≤−1.5 dBTP）与 yuv420p/BT.709/+faststart/全解码/视觉节奏检查，并修复 W2 字幕 `visibility:hidden` 缺陷。本机零付费 15.1s 五类镜头真实冒烟通过（check 七域 0 error、响度 −19.9→−14.0 LUFS），见 `research/v2-master-chain-capability-smoke-2027-01-01.md`；30s+ 双账号正式验收 `NOT_RUN`。
> 最后验证：2026-12-31，分支 `feat/video-chain-v2-consolidation`（基线 `main` @ `f229bd4b`）：记录 ADR-026/027/028 —— HyperFrames 0.10.84 是唯一整片渲染线（`src/contentops/workflow/video_v2_compose.py` + `scripts/render_video_v2.py`；Remotion 模板只作组件源码，不执行 `remotion render`；Easel 退出渲染，仅保留为原生回环工作台 `scripts/easel_workbench.py`）；MiniMax 订阅 `asr-1.0` 配具名人工签批策略（`scripts/asr_authorize.py`、`asr_policy.py`）取代无条件 `ONLINE_ASR_BLOCKED`，`produce-video` 改走 `make_content.py run --mode STRICT`；质量标准按账号 DNA/题材配置纠偏并新增 `contentops.media.aigc_disclosure` 声明清单；旧渲染入口已删除（`render_film.py`、`animation_preview.py`、`build_motion_film.py`、代码动画样片驱动/打包/拆分、`huashu_motion.py` CLI 与 `media/huashu_motion.py`）；`config/ci/test-suites.json` 在册套件 207/207。仅离线验证：30 秒以上真实账号实跑、实机渲染、平台交付与外发仍为 `NOT_RUN`。
> 最后验证：2026-12-30（基于 `main` @ `fe1e2b81`：PR #553 已把 `X-SuperPlay-Strategy` 迁入 `strategy/`，PR #566 关闭 OSS Phase 1/2 离线验收缺口并把 OSS CLI 接入 `scripts/contentops.py`；本页补充只读 OSS 子命令与 Phase 2 默认关闭说明；离线检查通过，203/203 测试套件在册；远端 GitHub Actions 因账单/限额 `NOT_RUN`，真实平台交付、实机渲染与发布均为 `NOT_RUN`。）
> 最后验证：2027-01-01（基于 `main` @ `fe1e2b81`：PR #553 已把 `X-SuperPlay-Strategy` 迁入 `strategy/`，PR #566 关闭 OSS Phase 1/2 离线验收缺口并把 OSS CLI 接入 `scripts/contentops.py`；新增交付产物存储目的地模块（本地 / 飞书 / Google Drive / 百度网盘，默认 dry-run，云端真实传输 `NOT_RUN`）；离线检查通过，204 个测试套件在册；远端 GitHub Actions 因账单/限额 `NOT_RUN`，真实平台交付、实机渲染与发布均为 `NOT_RUN`。）

## 为什么

自媒体从「一个选题」到「平台成品」通常散落在浏览器、脚本和手工表格里：来源无法追溯，平台规格靠记忆，草稿与发布混为一谈，数据无法回流。

ContentOps 是一条**本地优先、可审计**的内容流水线：

- **第 0 层共享证据（每个选题只做一次）**：账号 DNA → `ContentIntent` → 预研签批（`precopy-research`）→ 创作者口述（`creator-grill`）→ 文案审核（`copy_review`）→ 带指纹的回执。
- **两条产线分叉**：图文 7 平台按各平台规格排版、打包与草稿回读；视频只有一条 HyperFrames 0.10.84 统一 v2 主链（`make_content.py check` → `make_content.py run --project <dir> --mode STRICT` → `video_deliver.py pack`，`scripts/render_video_v2.py` 调用同一个 `video_production.py` producer），Remotion 仅作模板/组件源与隔离的离线片段素材生成器，Easel 仅保留回环工作台参考（ADR-031）；技术 QC、原生视觉 QC 与具名人审边界不变。
- **人工收口**：默认停在草稿或本地人工包；发布由本人在平台完成，真实 URL 由本人登记，指标只从已登记实帖回流。

## 架构一览

```mermaid
flowchart TB
    EXT["选题 / 战略 / 事实来源<br/>Content Bundle（status=approved）· 只读证据"]

    subgraph L0["第 0 层 · 共享证据与门禁（只做一次）"]
        E1["SourceArtifact · ClaimLedger 引文校验"]
        E2["账号 DNA → ContentIntent → Brief"]
        E3["precopy-research 签批 → creator-grill → copy_review"]
        E1 --> E2 --> E3
    end

    subgraph LG["图文线 GRAPHIC_TEXT + X（7 平台）"]
        G1["graphic_brief · platform_audit · delivery_gate · draft_attempts"]
        G2["wechat_article / zhihu / csdn / juejin / toutiao / weibo"]
        G3["x 独立轨（MANUAL_ONLY 人工包）"]
        G1 --> G2 & G3
    end

    subgraph LV["视频线 VIDEO（6 平台）"]
        V1["make_content.py run → 统一 v2 producer（video_production.py）"]
        V2["HyperFrames 0.10.84 单时间线 · qc_video · 视觉 QC · 待具名人审"]
        V3["douyin / shipinhao / xiaohongshu_video / bilibili / kuaishou / youtube"]
        V1 --> V2 --> V3
    end

    subgraph L3["人工门禁与运营回路（绝不自动发布）"]
        O1["人工审核 → 手动发布 → 登记真实 URL"]
        O2["指标回流 · 离线复盘 → 下一轮选题"]
        O1 --> O2
    end

    EXT --> L0
    E3 -->|"copy-to-graphic/v1"| G1
    E3 -->|"copy-to-video/v1"| V1
    G2 & G3 & V3 --> O1
    O2 -.-> E2
```

## 3 分钟快速开始

要求 Python ≥ 3.10（见 [pyproject.toml](pyproject.toml)）。除安装命令外，下列命令均在仓库根目录运行，默认离线、只读、不读取凭据。

### 安装

```bash
python -m pip install -r requirements.txt
# 或可编辑安装；可选 extras：.[video] .[graphic] .[metrics] .[dev] .[all]
python -m pip install -e ".[dev]"
```

`requirements.txt` 包含 `Pillow`、`PyYAML`、`pyJianYingDraft==0.3.1`、`pytest`；可选依赖见 [pyproject.toml](pyproject.toml)。

### 自检与下一步

```bash
python scripts/doctor.py                                            # 环境体检；缺 Easel 运行时会以非零退出
python scripts/contentops.py status                                 # 离线汇总注册表、7 条图文路由与本地健康
python scripts/contentops.py next --project projects/m5-media-use   # 只读：当前阶段与唯一下一步命令（换成你的 projects/<slug>）
python scripts/contentops.py matrix --json                          # 只读平台能力/限制/风险/证据矩阵
python scripts/contentops.py extensions --json                      # 7 个 Phase 2 默认关闭扩展接口
python scripts/contentops.py diagnostics --json                     # 脱敏诊断包（不触网、不写文件）
python scripts/contentops.py breakdown --srt <file> --json          # 离线三层内容拆解（或 --asr-segments <file>）
python scripts/contentops.py handoff-audit --json                   # Easel 交接 / AGPL 只读审计
python scripts/contentops.py gzh-readiness --account x-superplay-1024 --content-version v1 --json  # GZH M1 只读预检
python scripts/platforms.py check                                   # 账号与平台注册表一致性
python scripts/platform_delivery.py status                          # 7 条图文交付路由与注册表证据
python scripts/dev_check.py                                         # 提交前完整本地门禁
```

- `doctor.py` 在未安装固定版 Easel 的克隆上会把 `easel_checkout` 标为 `FAIL` 并以非零退出；按提示运行 `python scripts/resolve_easel.py --bootstrap` 安装 v0.3.0。本页其余自检命令均已在本仓库实测通过。
- `contentops.py next` 只读取项目文件与回执：不创建、不修改、不自动审批，始终报告 `production_ready: false` 与 `publish_authorized: false`。
- 完整的 0 → 1 五步闭环（安装 → 建项目并预研/口述 → 生产 → 人工发布回填 → 周复盘）见[创作者上手指南](docs/GETTING-STARTED.zh-CN.md)；出现异常先查其中的[常见故障自救速查表](docs/GETTING-STARTED.zh-CN.md)（第 2 节）。

## 平台与能力矩阵

> **如何区分两件事**
> - **注册表状态**（[platforms.json](config/registry/platforms.json)）只反映**已绑定公开账号并完成实测的证据级别**：当前 9 行，`1 INTEGRATED / 8 PLANNED`（仅 `x` 为 `INTEGRATED / MANUAL_ONLY`），发布计数为 0。
> - **离线代码就绪**：仓库同时带有平台规格（[graphic-platforms.yaml](config/platforms/graphic-platforms.yaml)、[video-platforms.yaml](config/platforms/video-platforms.yaml)）、交付入口与离线测试。`PLANNED` 不代表缺代码，只代表还没有真实账号草稿回读回执。
> - **实账号证据**：草稿回读、上传、发布与指标导入全部为 `NOT_RUN`。上传器 `exit 0` 只记为 `UPLOADER_EXIT_0`，不是发布。

### 图文 / 文本（7 平台）

| 平台 | `platform_id` | 注册表证据 | 离线代码 / 交付通道 | 关键规格 |
| --- | --- | --- | --- | --- |
| 微信公众号 | `wechat_article` | `PLANNED`（`DRAFT_ONLY`） | `gzh_deliver.py` → `wechatpy:draft`（草稿回读，不群发） | 标题 64 / 25，封面 `2.35:1`，HTML |
| 知乎 | `zhihu` | `PLANNED`（`DRAFT_ONLY`） | `zhihu_deliver.py` → `wechatsync:zhihu` | 标题 100 / 60，封面 `16:9`，Markdown |
| CSDN | `csdn` | `PLANNED`（`DRAFT_ONLY`） | `csdn_deliver.py` → `wechatsync:csdn` | 标题 100 / 60，封面 `16:9`，Markdown |
| X | `x` | `INTEGRATED`（`MANUAL_ONLY`） | `x_deliver.py` 短帖人工包；X Articles 经 `wechatsync:x` 仅建草稿 | 280 加权字符（CJK 计 2）；选配 `1600×900` + ALT |
| 掘金 | `juejin` | 未入注册表（`registry_row: false`，`DRAFT_ONLY`） | `juejin_deliver.py` → `playwright:juejin` | 标题 100 / 50，封面 `16:9`；分类与标签必填 |
| 头条号 | `toutiao` | 未入注册表（`registry_row: false`，`DRAFT_ONLY`） | `toutiao_deliver.py` → `wechatsync:toutiao` | 标题 30 / 24，封面 `16:9`，HTML |
| 微博 | `weibo` | 未入注册表（`registry_row: false`，`DRAFT_ONLY`） | `weibo_deliver.py` → `wechatsync:weibo` | 标题 32 / 24，封面 `16:9`，HTML + 配套短博 |

> `xiaohongshu_image`（小红书图文）已从图文线排除，小红书整体归视频线。`juejin` / `toutiao` / `weibo` 是交付渠道，不占 9 行战略注册表名额，也不能用来升级注册表状态。

### 视频（6 平台）

| 平台 | `platform_id` | 注册表证据 | 画幅 / 时长上限 / 文件上限 | 标题（硬/软） | 封面 / 上传器 |
| --- | --- | --- | --- | --- | --- |
| 抖音 | `douyin` | `PLANNED` | `9:16` / ≤900s / ≤4000 MB | 55 / 30 | `3:4` 必填 · `sau (douyin)` · 需 `douyin_policy_ack` |
| 微信视频号 | `shipinhao` | `PLANNED` | `9:16` / ≤1800s / ≤2000 MB | 22 / 16 | `3:4` 必填 · `sau (tencent)` · 唯一支持 `--draft` |
| 小红书（视频） | `xiaohongshu_video` | `PLANNED` | `9:16` / ≤300s / ≤1000 MB | 20 / 20 | `3:4` · `sau (xiaohongshu)` · 权利未解（#51） |
| B站 | `bilibili` | `PLANNED` | `9:16` / ≤3600s / ≤8000 MB | 80 / 60 | `16:9` · `sau (bilibili)` · 必填 `--tid`；原生横版 16:9 未验证 |
| 快手 | `kuaishou` | 未入注册表（`registry_row: false`） | `9:16` / ≤600s / ≤2000 MB | 30 / 24 | `3:4` · `sau (kuaishou)` |
| YouTube | `youtube` | `PLANNED` | `9:16`（Shorts）/ ≤180s / ≤12000 MB | 100 / 70 | `16:9` · `sau (youtube)` |

**离线测试基线（2027-01-01 实测）**：`python scripts/run_ci_tests.py --verify-coverage` → `CI test coverage OK: 197/197 tests/test_*.py suites enumerated in config/ci/test-suites.json`。CI 在 `ubuntu-latest` 与 `windows-latest` 上执行。

## 安全、治理与不可协商的边界

- **Evidence before Claim**：LLM 只负责起草，证据负责核实。草稿回执、上传器成功退出都不等于发布；只有人工核实并登记的真实 URL 才是已发事实。
- **Manual Publish Only**：所有产线都不自动发布。短帖交接包停在 `AWAITING_MANUAL_PUBLISH`，草稿/人工包回执带 `published: false` 与 `publish_authorized: false`，没有任何分支返回 `PUBLISHED`。
- **Paid-Call Fail-Closed**：付费能力仅限订阅计费（`allow_payg: false`），每次调用前先过计费校验，一次尝试、不自动重试；付费租约状态持久化，`AMBIGUOUS` 结果只能人工核对，绝不自动发起第二次请求。
- **Pinned Easel v0.3.0（`bb3c8ff`）**：上游源码冻结、不改；按 ADR-026/028/031 Easel 已退出渲染线，仅保留为原生回环工作台（见 [easel_workbench.py](scripts/easel_workbench.py)）；原 M5 的 `assemble_easel.py` 适配器已随 ADR-031 在 #587 删除，锁定信息见 [easel.lock.json](runtime/easel.lock.json)。
- **Receipt Culture**：每次运行都在 `projects/<slug>/receipts/` 留下回执；技术 QC 回执绑定实测视频的 SHA-256，换字节即失效。没有回执 = 任务未完成。
- **Secrets & Host-Path Hygiene**：密钥、Cookie、令牌与宿主绝对路径不得进入 Git；`.env` 与 `.private/wechat.env` 均为本地忽略文件。`python scripts/check_repo_secrets.py` 扫描全部受跟踪文本文件；漏洞报告流程见 [SECURITY.zh-CN.md](SECURITY.zh-CN.md)。
- **Fail Closed**：`FAIL` 就是 `FAIL`，不静默降级；`SKIPPED` 与 `NOT_RUN` 永远不会被当成 `PASS`。
- **OSS 能力接口（高风险默认关闭）**：Phase 1 的六项只读能力（平台矩阵、双草稿视图、脱敏诊断包、离线三层内容拆解、GZH M1 就绪预检、Easel 交接/AGPL 审计）可离线检查；Phase 2 的 7 个扩展接口（`readonly_mcp_write`、`auto_publish`、`multipost_bridge`、`online_scraper`、`auto_reply`、`proxy_fingerprint`、`outbound_alerts`）全部 `default_enabled=false`，需要具名、限范围且未过期的 `ExtensionApproval` 才能使用，设计批准不等于启用，实机动作仍为 `NOT_RUN`。详见 [OSS 能力接口](docs/OSS-CAPABILITY-INTERFACES.zh-CN.md)。

## 文档地图、排障与贡献

| 主题 | 文档 |
| --- | --- |
| 创作者的 0 → 1 五步闭环与故障自救 | [GETTING-STARTED.zh-CN.md](docs/GETTING-STARTED.zh-CN.md) |
| 可执行命令与运行手册 | [RUNBOOK.zh-CN.md](docs/RUNBOOK.zh-CN.md) |
| 系统边界与组件图 | [ARCHITECTURE.zh-CN.md](docs/ARCHITECTURE.zh-CN.md) |
| 今天实际跑什么、验收边界 | [CURRENT-STATE.zh-CN.md](docs/CURRENT-STATE.zh-CN.md) |
| 平台交付契约（M1–M6） | [SPEC-PLATFORM-DELIVERY-AUTOMATION.md](docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md) |
| 逐平台状态与阻塞项 | [PLATFORM-INTEGRATION-STATUS.zh-CN.md](docs/PLATFORM-INTEGRATION-STATUS.zh-CN.md) |
| 图文 + 视频双线适配矩阵 | [DUAL-LINE-PLATFORM-MATRIX.md](docs/DUAL-LINE-PLATFORM-MATRIX.md) |
| 术语表 | [GLOSSARY.zh-CN.md](docs/GLOSSARY.zh-CN.md) |
| 文档新鲜度规则 | [DOC-SYNC.zh-CN.md](docs/DOC-SYNC.zh-CN.md) |
| 全部文档索引 | [INDEX.zh-CN.md](docs/INDEX.zh-CN.md) |
| 安全政策 | [SECURITY.zh-CN.md](SECURITY.zh-CN.md) |
| 贡献指南 | [CONTRIBUTING.zh-CN.md](CONTRIBUTING.zh-CN.md) |
| 许可证 | [LICENSE](LICENSE)（Apache 2.0） |

**排障入口**：没有单独的 `TROUBLESHOOTING.md`。预研/文案/QC 指纹过期（`STALE`）、草稿尝试 `UNKNOWN`、付费租约 `AMBIGUOUS`、账号不匹配、ASR 回检 `SKIPPED` 等恢复步骤统一维护在[创作者上手指南第 2 节](docs/GETTING-STARTED.zh-CN.md)；账号专属排障笔记见 [TOUTIAO-1024-DELIVERY.md](docs/TOUTIAO-1024-DELIVERY.md)。

**贡献**：`main` 受保护，只接受经 Issue 分支发起的 PR；提交前运行 `python scripts/dev_check.py`。流程、分支命名与提交格式见 [CONTRIBUTING.zh-CN.md](CONTRIBUTING.zh-CN.md)。
