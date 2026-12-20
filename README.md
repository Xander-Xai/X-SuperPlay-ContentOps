# X-SuperPlay-ContentOps

> 证据优先、逐平台打通的自媒体端到端自动化运行时：从选题立项、深度写稿、视觉出图、平台渲染到草稿回读与 Bot 运营闭环。

简体中文 | [English](README.en.md)

> 最后验证：2026-12-20

---

## 为什么做这个项目

自媒体多平台运营最容易卡在两个极端：要么“全靠人工复制粘贴和救火”，要么“用一段 Prompt 直接生成，但排版烂、插图断链、标题失控、没有回读验收”。

`X-SuperPlay-ContentOps` 的目标是把**真实工程与业务素材**，转化为**可追溯、可验收、可逐步升级自动化等级**的多平台内容资产。架构路线与冻结验收标准以 [docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md](docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md) 为唯一权威来源。

### 自动化成熟度模型（L0–L3）

| 等级 | 名称 | 定义 |
|---|---|---|
| **L0** | 手工期 | 零散脚本，人工排版与配图 |
| **L1** | 单命令到可发布草稿 | 一条命令完成立项校验、主题渲染、封面与图床上传、草稿写入及服务端回读；人只需点击「发布」 |
| **L2** | Bot 定时队列 + 人工审批 | Orca 平台 Bot 自动执行 L1 并将成品推入待审队列（`Needs you`） |
| **L3** | 授权自主发布 + 指标闭环 | 仅在官方 API/ToS 合规且 L2 稳定运行 >= 14 天、经 Owner 显式授权后开启自动发布与指标回读 |

---

## 平台打通矩阵（逐平台交付，先图文后视频）

| 里程碑 | 平台 | 账号映射 | 唯一主入口 | 通道 | 当前状态 |
|---|---|---|---|---|---|
| **M1** | 微信公众号（`wechat_article`） | `x-superplay-future-intelligence`（未来智能 / Build） | `scripts/gzh_deliver.py` | `wechatpy:draft`（API，槽位 `WECHAT_1_*`） | **L1 Verified**（已打通图床、`draft/get` 回读与 Editorial×Swiss 封面） |
| **M1** | 微信公众号（`wechat_article`） | `x-superplay-1024`（Explore） | `scripts/gzh_deliver.py` | `preview.html` 一键复制 / 预留 `WECHAT_2_*` | **L1 Preview**（API 待完成微信实名认证启用 `AppSecret`） |
| **M2** | X（`x`） | `x-superplay-1024`（zh）/ `x-superplay-future-intelligence`（en） | `scripts/x_deliver.py` | `MANUAL_PACKAGE` | **L1 Candidate**（280 加权字符 + `1600×900` Codex 配图） |
| **M3** | 知乎 / CSDN / 掘金 / 头条 / 微博 | 按平台映射 | `scripts/wechatsync_browser.py` + `scripts/graphic_deliver.py` | `wechatsync` 隔离浏览器桥 | **L0 Blocked**（待完成隔离浏览器扫码持久化与去除占位包阻断） |
| **M4** | 抖音 / B站 / 小红书视频 / 视频号 / YouTube | 双账号分叉 | `scripts/make_content.py` + `scripts/video_deliver.py` | Easel v0.3.0 / `qc_video.py` | **L0 Planned**（仅视频轨道，小红书图文已明确排除） |
| **M5** | Bot 自主运营与指标闭环 | 全平台 | Orca Bot + `orca automations` + `*_metrics.py` | 定时调度 / 数据回读 | **L0 Planned**（前置平台达标 L1 后逐个挂载） |

> 实时运行事实、历史快照与未合入能力详见 [docs/CURRENT-STATE.md](docs/CURRENT-STATE.md)；开放任务以 GitHub [Issues](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues) 与 [Pull Requests](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pulls) 为准。

---

## 系统架构（5 层唯一主链路）

```text
L1 立项与 DNA 绑定       scripts/gzh_brief.py | scripts/content_route.py | config/accounts/*.json
        │                锁定 topic / account_slug / pillar / audience / forbidden / cover_hook
        ▼
L2 证据化写稿与质检       x-superplay-copy-orchestrator + shuorenhua + scripts/copy_quality.py
        │                产出真实有来源的 article.md / post draft（拒绝编造数据）
        ▼
L3 视觉与封面生产         scripts/codex_imagegen.py (Codex image_generation: xiaohei / x-1600x900)
        │                src/contentops/graphic/wechat_theme.py (Editorial×Swiss 1800×766 + 1:1 安全区)
        ▼
L4 确定性平台交付         公众号: scripts/gzh_deliver.py
        │                X:      scripts/x_deliver.py
        │                浏览器桥图文: scripts/graphic_deliver.py + scripts/wechatsync_browser.py
        │                视频:   scripts/make_content.py + scripts/qc_video.py + scripts/video_deliver.py
        ▼
L5 探测、回读与运营闭环   wechat_draft.py probe / draft/get | *_metrics.py | Orca Bot & Automations
```

---

## 快速开始（Golden Paths）

### 1. 环境检查与本地门禁

```powershell
python scripts/doctor.py
python scripts/dev_check.py
```

### 2. 微信公众号（`M1`，唯一主链路）

```powershell
# 1) 绑定账号 DNA 与封面反差钩子，产出 brief.json
python scripts/gzh_brief.py `
  --account x-superplay-future-intelligence `
  --topic "Muse 运营多平台的自媒体" `
  --pillar "AI 工程拆解" `
  --title "用 Muse 运营多平台自媒体：4 层工程化交付" `
  --cover-hook "别把 Prompt`n当流水线" `
  --cover-subtitle "Muse 多平台自媒体 4 层门禁实录" `
  --out <project>\brief.json

# 2) 使用 Codex 订阅原生 image_generation 生成手绘插图（可选）
python scripts/codex_imagegen.py --style xiaohei --prompt "..." --out <project>\assets\fig1.png

# 3) 自动渲染内联 HTML、1800×766 封面、合规校验、probe 探测、图床上传与 draft/get 回读
python scripts/gzh_deliver.py --project <project> --regen-cover --env <wechat.env> --execute
```

不传 `--execute` 时仅生成本地 `article.html`、`assets/cover-235.png` 与带「一键复制」按钮的 `preview.html`（适用于 `x-superplay-1024` 未实名期间的快速预览与交付）。

### 3. X 双账号（`M2`）

```powershell
python scripts/x_deliver.py --help
```

### 4. 视频受门禁生产（`M4`）

```powershell
python scripts/new_project.py --slug my-video --title "My Video"
python scripts/make_content.py check --project projects/my-video
python scripts/make_content.py run --project projects/my-video --mode STRICT
python scripts/qc_video.py projects/my-video
```

---

## 安全、质量与成本护栏

1. **草稿优先（Draft-First）**：代码默认停在交付包或平台草稿箱，无越权群发分支；真实发布 URL 仅由人工或 L3 显式授权流程登记。
2. **失败即拒绝（Fail-Closed）**：缺少证据、缺图、HTML 不合规、出口 IP 未加白（`40164`）、未审批 Bundle 都会在副作用前直接阻断。
3. **回读验收（Readback Verification）**：公众号 `draft/add` 后强制执行 `draft/get` 回读比对（兼容微信 `data-src` / CDN 归一化）；不以 `exit 0` 充当交付成功。
4. **凭证与计费隔离**：`.env`、微信凭证、浏览器 Profile 与私有运营数据永不入库；付费调用受订阅制与 `paid_lease` 租约保护，Codex 生图通过 `scripts/process_utils.py::hidden_run` 统一调用。

---

## 目录结构与权威文档

| 路径 | 职责 |
|---|---|
| `src/contentops/` | 核心运行时库（`evidence/`、`content_kernel/`、`routing/`、`graphic/`、`platforms/`、`media/`、`easel/`、`workflow/`、`publish/`） |
| `scripts/` | CLI 主入口与 `check_*` 治理门禁脚本（统一经 `process_utils.py` 调用子进程） |
| `config/` | 账号 DNA（`config/accounts/`）、平台规格（`config/platforms/`）、注册表与治理台账（`config/governance/`） |
| `tests/` | 独立 `test_*.py` 回归套件（每套均须在 `.github/workflows/ci.yml` 中具名接入） |
| `docs/` | 架构、Spec、状态、运行手册与 ADR |

**权威导航：**

- [docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md](docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md) — **端到端自动化 Spec（L0–L3、5 层架构、冻结验收门禁）**
- [docs/INDEX.md](docs/INDEX.md) — 文档总导航
- [docs/CURRENT-STATE.md](docs/CURRENT-STATE.md) — 当前运行事实（唯一状态源）
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — 系统边界与组件关系
- [docs/RUNBOOK.md](docs/RUNBOOK.md) — 完整可执行命令手册
- [docs/QUALITY-STANDARD.md](docs/QUALITY-STANDARD.md) — 质量门禁标准
- [docs/TEST-PLAN.md](docs/TEST-PLAN.md) — 测试策略与 CI 覆盖
- [docs/PLATFORM-INTEGRATION-STATUS.md](docs/PLATFORM-INTEGRATION-STATUS.md) — 各平台集成状态
- [docs/DOC-SYNC.md](docs/DOC-SYNC.md) — 文档保鲜校验规则
- [AGENTS.md](AGENTS.md) / [CLAUDE.md](CLAUDE.md) — 多 Agent 执行纪律

---

## 工程治理与贡献

- **主干优先与 Worktree 隔离**：所有变更经 PR 合入受保护的 `main`（必需检查：`Tests (ubuntu-latest)`、`Tests (windows-latest)`、`Repo policy checks`）；多会话开发务必在独立 worktree 中进行，禁止共用检出目录。
- **本地全量校验**：提交前运行 `python scripts/dev_check.py`（仓库策略、未跟踪项目、子进程策略、Skill 引用、文档链接、i18n、文档保鲜、分支登记、治理台账、基础测试、空白符检查）。
- **固定引擎（Easel）**：唯一生产视频引擎为 `ZJU-REAL/Easel` **v0.3.0**（commit `bb3c8ff0463f36c202454d74171682ba6e470cb1`，位于 `.runtime/easel-v030/`，单一来源 `runtime/easel-pins.json`）；策略见 [docs/UPSTREAM-EASEL.md](docs/UPSTREAM-EASEL.md)。
- **贡献与安全**：见 [CONTRIBUTING.md](CONTRIBUTING.md) 与 [SECURITY.md](SECURITY.md)。
