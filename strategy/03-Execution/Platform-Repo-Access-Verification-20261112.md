# 执行仓远端可达性核验（2026-11-12）

> 本文是一次日期化核验快照，不是 Registry 状态变更，也不证明执行仓能生产、发布或回传数据。  
> 核验人：Claude Code（受用户委托执行只读检查）；复核负责人：待认领。

## 1. 核验范围与方法

- **范围**：`03-Execution/Platform-Repository-Registry.yaml` 中的 8 个 `repo:` 引用，另加根 README 跨仓导航引用的 `Xander-Xai/X-SuperPlay-Personal-OS`，合计 9 个。
- **方法 A（Git 传输层）**：`git ls-remote --heads <repo-url>`，未认证上下文。
- **方法 B（GitHub REST API，未认证）**：`GET /repos/<owner>/<repo>`。
- **方法 C（GitHub CLI，已认证）**：`gh repo view <owner>/<repo>`，使用本机 keyring 中的用户凭据。
- **方法 D（账户清单）**：`gh repo list Xander-Xai`，列出该账户下所有可见仓库。
- **时间**：2026-11-12。
- 未读取 Cookie、Token、私钥或仓库内容；未修改任何 Registry 状态。

> 复核者注意：第 5 节记录的是 Founder 已作出并已执行的路由决策；第 6 节列出的跨仓镜像同步与旧仓迁移验收**尚未完成**，不构成对它们的批准。

## 2. 结果

| 仓库引用 | 方法 A | 方法 B | 方法 C | 结论 |
|---|---|---|---|---|
| `Xander-Xai/X-SuperPlay-Strategy` | 可访问 | 404 | 存在（PRIVATE，`main`） | **可访问** |
| `Xander-Xai/X-SuperPlay-OPC-Blueprint` | 可访问 | 404 | 存在（PRIVATE，`main`） | **可访问** |
| `Xander-Xai/X-SuperPlay-Personal-OS` | 可访问 | 404 | 存在（PRIVATE，`main`） | **可访问** |
| `Xander-Xai/gzh-Future-Intelligence` | 可访问 | 404 | 存在（PRIVATE，`main`） | **可访问** |
| `Xander-Xai/douyin-1024` | not found | 404 | 无法解析 | **不存在或已改名** |
| `Xander-Xai/xhs-FA` | not found | 404 | 无法解析 | **不存在或已改名** |
| `Xander-Xai/bilibili-matrix-skills` | not found | 404 | 无法解析 | **不存在或已改名** |
| `Xander-Xai/shipinhao-matrix-skills` | not found | 404 | 无法解析 | **不存在或已改名** |
| `Xander-Xai/X-SuperPlay-X-Growth-OS` | not found | 404 | 无法解析 | **不存在或已改名** |

方法 D（账户清单，97 个仓库）中**没有**上述 5 个名称，也没有以相近命名的对应仓库。

## 3. 新发现：实际执行仓已收敛为 ContentOps

账户下存在活跃的统一执行仓 `Xander-Xai/X-SuperPlay-ContentOps`（PUBLIC，`pushed_at=2026-11-12T02:06:16Z`），其结构与本仓 Registry 的 5 条执行仓引用高度对应：

- `projects/x-growth-en/`：X 原创内容奖励项目，含 posts、receipts（`x-check-20261109-001.json` 等）、eligibility / metric 快照模板。
- `config/registry/platforms.json` 与 `config/registry/strategy_platform_status.json`：后者是本仓 `03-Execution/Platform-Operating-Matrix.md` 的只读镜像（`source` 字段指向 `Strategy ... @ main 97c2c57`，`mirrored_at: 2026-11-09`）。
- `scripts/bilibili_metrics.py`、`scripts/gzh_wechat_sdk_adapter.py` 等平台适配脚本。
- `docs/PLATFORM-INTEGRATION-STATUS.md`：逐平台声明本地能力，9 个 registry row 中仅 `x` 为 `INTEGRATED / MANUAL_ONLY`，其余为 `PLANNED`（`ACCOUNT_NOT_PUBLIC` 等阻塞）。
- `scripts/check_doc_freshness.py`、`scripts/check_docs.py`：该仓已实现自己的文档新鲜度门禁。

这与本仓 [Draft PR #20（已归档）](../00-Governance/legacy-archive/pr-20.md)（`docs/x-contentops-migration-link-20261103`；本次核验时仍为 OPEN、未合并，后于 2026-11-12 关闭且未合并）的主题一致：**X 执行路由待迁往 ContentOps**。

## 4. 解释边界

- GitHub 对私有仓库返回 404，因此**方法 B 单独使用时**不可判定存在性；本次结论依赖方法 C 与方法 D 的已认证结果。
- 「不存在或已改名」不等于「已被删除」：可能是改名、合并进 ContentOps，或从未创建。
- 本核验不涉及：仓库内容比对、分支保护、Actions 运行状态、发布权限、Adapter 连通性、账号后台数据。
- ContentOps 自身的 `PLATFORM-INTEGRATION-STATUS.md` 明确 `PLANNED` 不等于已发布、`INTEGRATED` 不等于有发布授权；引用其状态时同样不得越界。

## 5. Owner 决策与执行（2026-11-12）

Founder 决策：**改指 `X-SuperPlay-ContentOps`，并标注已合并/已改名**。已执行：

| 平台 | Registry `repo` | `previous_repo` | 状态标注 |
|---|---|---|---|
| 抖音 | `Xander-Xai/X-SuperPlay-ContentOps` | `Xander-Xai/douyin-1024` | `MERGED_OR_RENAMED` |
| 小红书 | `Xander-Xai/X-SuperPlay-ContentOps` | `Xander-Xai/xhs-FA` | `MERGED_OR_RENAMED` |
| B站 | `Xander-Xai/X-SuperPlay-ContentOps` | `Xander-Xai/bilibili-matrix-skills` | `MERGED_OR_RENAMED` |
| 视频号 | `Xander-Xai/X-SuperPlay-ContentOps` | `Xander-Xai/shipinhao-matrix-skills` | `MERGED_OR_RENAMED` |
| X | `Xander-Xai/X-SuperPlay-ContentOps`（`projects/x-growth-en`） | `Xander-Xai/X-SuperPlay-X-Growth-OS` | `MERGED_OR_RENAMED` |
| 公众号 | `Xander-Xai/gzh-Future-Intelligence` | — | 未变更（该仓可访问） |

同步更新：机器清单 `Platform-Portfolio-Canonical-20261025.yaml`、运行矩阵、平台 Playbook 索引、跨仓集成文档、`OPC-LINK.yaml`、Content Kernel 架构文档。平台状态与 14 canonical ID / 10-4 拆分**未改变**。

### 路由变更不等于能力变更

ContentOps 自身 `config/registry/platforms.json` 的实际状态：

| 平台 | ContentOps 状态 | 阻塞项 |
|---|---|---|
| 抖音 | `PLANNED` | `ACCOUNT_NOT_PUBLIC`、`PUBLISH_NOT_IMPLEMENTED` |
| 小红书 | `PLANNED` | `ACCOUNT_NOT_PUBLIC`、`RIGHTS_UNRESOLVED`、`PUBLISH_NOT_IMPLEMENTED` |
| B站 | `PLANNED` | `ACCOUNT_NOT_PUBLIC`、`PUBLISH_NOT_IMPLEMENTED` |
| 视频号 | `PLANNED` | `ACCOUNT_NOT_PUBLIC`、`PUBLISH_NOT_IMPLEMENTED` |
| X | `INTEGRATED` / `MANUAL_ONLY` | 无 API 发布分支、无指标摄取；90 天方案为 `PROPOSED / OWNER_REVIEW_REQUIRED` |

因此文档同时声明「路由已切换」与「能力未获得」，未把旧仓的执行能力声明平移到新仓。

### 仍未核验、也未声称

- 旧仓的历史数据、Skills、DAILY-OPERATIONS/WEEKLY-REVIEW 模板与未合并分支**是否已迁移**。
- 账号是否已绑定、发布是否已实现、指标是否可摄取。
- ContentOps X 90 天方案是否获批。

### 路由变更后的复核（2026-11-12，变更后重跑）

改指 ContentOps 后重跑 `scripts/check_repo_refs.py`（带 `GITHUB_TOKEN`），Registry 现行的 4 个仓库引用**全部可访问**：

| 仓库引用 | 状态 | 可见性 | 默认分支 |
|---|---|---|---|
| `Xander-Xai/X-SuperPlay-ContentOps` | EXISTS | PUBLIC | `main` |
| `Xander-Xai/X-SuperPlay-OPC-Blueprint` | EXISTS | PRIVATE | `main` |
| `Xander-Xai/X-SuperPlay-Strategy` | EXISTS | PRIVATE | `main` |
| `Xander-Xai/gzh-Future-Intelligence` | EXISTS | PRIVATE | `main` |

路由不再指向任何无法解析的仓库。

## 6. 后续动作

1. **OPC 侧镜像同步**：`X-SuperPlay-OPC-Blueprint` 的 `02-Content/Self-Media-14-Platform-Sync-and-Workflow-Registry-20261025.md` 与 `00-Governance/Repository-Semantic-Manifest.yaml`（`ws_008_downstream_video_runtime`）仍指向旧仓名，需按该仓自身治理流程协调更新；本仓本次未改动 OPC 仓，已向该仓会话提出协调请求，**在对方完成前不声称两侧已一致**。
2. **PR #20 的处置**：该 Draft 基于 `97c2c57` 旧基线，其 `Platforms/X.md` diff 会覆盖 2026-11-10 的 V1.1 Playbook 与时间线互动 SOP，**不适合作为合并源**；建议保留为迁移背景存档，或由 Owner 重新基于最新 main 提交。迁移内容以本仓当前 registry / matrix / playbook 为准。
3. **旧仓迁移验收**：若需要保留旧仓历史数据，需单独完成迁移验收并经 Owner 批准后归档或删除。
4. **重新核验**：Owner 更新 OPC 镜像或处置 PR #20 后，重跑 `python -B scripts/check_repo_refs.py`（带 `GITHUB_TOKEN`）复核。
5. 下次触发：执行仓路由变更、迁移验收、或季度复核。
