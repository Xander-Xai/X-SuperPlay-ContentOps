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

> 复核者注意：本文件第 5 节的 Registry 处置建议**尚未执行**，需 Owner 决策；本文件不构成对 Registry 现状的批准或追认。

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

这与本仓 [Draft PR #20](https://github.com/Xander-Xai/X-SuperPlay-Strategy/pull/20)（`docs/x-contentops-migration-link-20261103`，仍为 OPEN、未合并）的主题一致：**X 执行路由待迁往 ContentOps**。

## 4. 解释边界

- GitHub 对私有仓库返回 404，因此**方法 B 单独使用时**不可判定存在性；本次结论依赖方法 C 与方法 D 的已认证结果。
- 「不存在或已改名」不等于「已被删除」：可能是改名、合并进 ContentOps，或从未创建。
- 本核验不涉及：仓库内容比对、分支保护、Actions 运行状态、发布权限、Adapter 连通性、账号后台数据。
- ContentOps 自身的 `PLATFORM-INTEGRATION-STATUS.md` 明确 `PLANNED` 不等于已发布、`INTEGRATED` 不等于有发布授权；引用其状态时同样不得越界。

## 5. 后续动作（需 Owner 决策，不在本次自动执行）

1. **确认 5 条 Registry 执行仓引用的处置**：改指 `X-SuperPlay-ContentOps`、标记为已合并/已改名，或保留为历史登记并标注状态。Registry 与 `Platform-Portfolio-Canonical-20261025.yaml` 要求与 OPC 仓镜像字节一致，改动必须两侧协调并留决策记录。
2. **确认 PR #20 的迁移审批**：是否按其范围把 X 执行路由切到 ContentOps。
3. **重新核验**：Owner 更新 Registry 或合并 PR #20 后，重跑 `python -B scripts/check_repo_refs.py`（带 `GITHUB_TOKEN`）复核。
4. 下次触发：执行仓路由变更、迁移 PR 审核、或季度复核。
