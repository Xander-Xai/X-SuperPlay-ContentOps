# X-SuperPlay-ContentOps

> 从选题到运营复盘的多平台自媒体自动化工作流。

简体中文 · [English](README.en.md)

> 最后验证：2026-12-21，GitHub `main` @ `1d1d78de`。本次核对仓库入口、平台配置与 GitHub 治理状态。

ContentOps 面向自媒体创作者和运营者，将选题、信源与原始素材加工成可审阅的图文或视频，按平台规格交接，再把发布回执与表现数据带回下一轮选题。长期目标是打通从零制作到运营复盘的全流程自动化，并按平台、账号和动作逐项验收。

**当前发布策略为人工发布。** X 交接为人工包，公众号具备受授权的草稿工作流，其他通道以[平台注册表](config/registry/platforms.json)和[平台状态](docs/PLATFORM-INTEGRATION-STATUS.zh-CN.md)为准。草稿回读、人工发布与运营复盘各有独立的证据。

## 工作流

```mermaid
flowchart LR
  A["选题与账号定位"] --> B["信源、素材与预研"]
  B --> C["图文 / 视频制作"]
  C --> D["质量、权利与人审"]
  D --> E["平台交接"]
  E --> F["发布回执与指标"]
  F --> A
```

| 层 | 主要职责 | 仓库入口 |
| --- | --- | --- |
| 选题与证据 | 绑定账号、内容意图、来源与预研审批 | [路由](src/contentops/routing/) · [内容合约](src/contentops/content_kernel/) |
| 内容制作 | 图文、视频和 X 编辑交付，产出可审核的成品 | [make_content.py](scripts/make_content.py) · [Easel 运行时](docs/UPSTREAM-EASEL.zh-CN.md) |
| 审核与交接 | 复用生产门禁，按目标规格打包，独立检查账号权限 | [生产门禁](scripts/production_gates.py) · [平台适配器合约](docs/PLATFORM-ADAPTER-CONTRACT.md) |
| 运营回路 | 登记实际发布回执，按账号和窗口复盘指标 | [运营流程](docs/PLATFORM-LOCAL-LEARNING-LOOP.md) · [指标回顾](docs/METRICS-REVIEW.md) |

## 快速开始

在仓库根目录用 Python 运行。以下命令只检查本地注册表、交付配置和开发门禁。

```bash
python scripts/platforms.py check
python scripts/platforms.py route --platform wechat_article
python scripts/platform_delivery.py list
python scripts/dev_check.py
```

真实素材制作与交付入口见[运行手册](docs/RUNBOOK.zh-CN.md)。平台账号和现有能力以[当前状态](docs/CURRENT-STATE.zh-CN.md)与对应回执为准。

## 逐平台推进

首轮建议选择**一个具备草稿写入与回读权限的公众号账号、一篇图文、一个冻结的交付目标**，实跑选题、预研、成稿、质检和草稿回读。X 人工包、其他图文目标、视频与运营自动化按各自里程碑推进。

- [逐平台开发 Spec](docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md) — 首轮范围、架构边界、验收用例和 GitHub 治理。
- [架构](docs/ARCHITECTURE.zh-CN.md) · [完整文档索引](docs/INDEX.zh-CN.md) — 组件边界、运行流程和历史决策。
- [贡献指南](CONTRIBUTING.zh-CN.md) · [安全政策](SECURITY.zh-CN.md) · [许可证](LICENSE)。
