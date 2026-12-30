# 平台执行 Playbook

> 上位策略：`01-Strategy/Self-Media-ContentOps-Growth-System-V1.md`  
> 运行矩阵：`03-Execution/Platform-Operating-Matrix.md`  
> 42 天实验：`03-Execution/ContentOps-42-Day-Growth-Sprint.md`  
> 执行仓库 Registry：[`../Platform-Repository-Registry.yaml`](../Platform-Repository-Registry.yaml)  
> 仓库协作契约：[`../Platform-Repository-Integration.md`](../Platform-Repository-Integration.md)

本目录把统一平台矩阵拆成可执行的平台级 Playbook。平台规则会变化，因此这里记录的是**当前执行假设、数据字段、升级/暂停条件和证据入口**，不是永久算法公式。

## 当前平台组合

| 平台 | 状态 | Playbook | 主任务 | 执行事实源 |
|---|---|---|---|---|
| 抖音 | Active | [Douyin](Douyin.md) | Discovery / Hook Lab | [`X-SuperPlay-ContentOps`](https://github.com/Xander-Xai/X-SuperPlay-ContentOps) |
| 小红书 | Active | [Xiaohongshu](Xiaohongshu.md) | Search / Save | [`X-SuperPlay-ContentOps`](https://github.com/Xander-Xai/X-SuperPlay-ContentOps) |
| B站 | Active | [Bilibili](Bilibili.md) | Trust / Deep Proof | [`X-SuperPlay-ContentOps`](https://github.com/Xander-Xai/X-SuperPlay-ContentOps) |
| 视频号 | Derived | [WeChat Channels](WeChat-Channels.md) | WeChat Relationship | [`X-SuperPlay-ContentOps`](https://github.com/Xander-Xai/X-SuperPlay-ContentOps) |
| 公众号 | Derived | [WeChat Official Account](WeChat-Official-Account.md) | Owned Depth Hub | [`gzh-Future-Intelligence`](https://github.com/Xander-Xai/gzh-Future-Intelligence) |
| 知乎 | Derived | [Zhihu](Zhihu.md) | Question Intent | 未绑定 |
| CSDN | Derived | [CSDN](CSDN.md) | Developer Search | 未绑定 |
| YouTube | Experiment | [YouTube](YouTube.md) | Global Deep / Search | 未绑定 |
| X | Experiment | [X](X.md) | Original Content Rewards 资格冲刺 / Public Lab | [`X-SuperPlay-ContentOps`](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/tree/main/projects/x-growth-en)（X 离线门禁 + 人工发布） |

> **执行路由变更（2026-11-12）**：抖音、小红书、B站、视频号、X 的执行仓统一指向 `X-SuperPlay-ContentOps`（原 5 个仓名在已认证账户下已无法解析，见[可达性核验](../Platform-Repo-Access-Verification-20261112.md)）。**路由变更不等于能力具备**：ContentOps 自身 registry 中这四个视频平台仍为 `PLANNED`（无绑定账号、未实现发布），X 为 `INTEGRATED / MANUAL_ONLY`。公众号仍指向 `gzh-Future-Intelligence`。

### 海外渠道预候选（不计入正式矩阵或发布配额）

- [Threads](Threads.md)：P1，X 已审核观点的原生讨论适配，暂不发布。
- [Instagram](Instagram.md)：P1，复用 Reels / Carousel 母素材，暂不发布。
- [Facebook](Facebook.md)：P2，Reels / Page / Groups 轻量验证，暂不发布。
- WhatsApp、LINE：仅做客户明确许可后的私域转化触点，见[海外渠道补充方案](../Overseas-Channel-Expansion-20261111.md)，不构建内容发布 Playbook。

这三项处于 `pre-canonical candidate` 研究层，并不自动成为 `Experiment`，没有账号绑定、发布授权或已验收 Adapter。正式 ID 变更须同时更新 Strategy/OPC 镜像及覆盖测试。

**平台覆盖口径**：平台注册总集含 20 个 canonical ID（10 个已采用平台 + 10 个候选，2026-12-20 与 ContentOps 取并集），候选不需要单独的 Playbook 或运营配额，见 [完整覆盖与工作流审计](../Platform-Coverage-and-Workflow-Audit-20261025.md)。X 的完整执行 SOP 以 **V2.0-R1 双账号（1024 中文 Explore / 未来智能 英文 Build）高质量原创优先 + 120 分钟闭环**为准。

X 当前阶段的 [2026-12-07 V2.0-R1（2026-12-20 两个已登记 X 账号；唯一完整 SOP）](../../01-Strategy/X-Original-Content-Rewards-Growth-V1.md) 已替代 V1.4 的 160 回复 + 24 原创方案；每日原创实验目标每账号 2 条（0–3 区间），互动约 25 分钟，两账号合计人工 ≤120 分钟；目标为各实际账号滚动 90 天 50 万合格曝光，具体执行与快照模板见 [X Playbook](X.md) 和 [每日记录](../../90-Templates/x-original-rewards-daily-review.md)。不改变其他平台状态与内容工时约束。

GitHub 继续作为 Proof Infrastructure，不作为独立流量生产平台。

这里的“执行事实源”只表示平台专属 Workflow / Skill、生产门禁、真实产物和发布回执的权威位置。平台仓库不能自行改变 Strategy 中的渠道状态，也不能把技术完成晋升为商业事实。

## 抖音生产层（2026-11-12 补齐）

抖音是当前唯一被定为 `Discovery / Hook Lab` 的平台，也是此前执行深度最薄的一环。本轮补齐**生产规格**，不改变平台状态、发布配额或执行仓归属：

- [抖音 Playbook](Douyin.md)：平台职责与账号隔离、Source 准入、三秒 Hook 结构学、时长档位、首屏文字与字幕规范、完播率优化清单、实验变量白名单、冷启动节奏、指标回收、决策门禁、发布门禁、Strategy 与执行仓分工。
- [抖音 Hook 候选库](Douyin-Hook-Library.md)：Hook 句式骨架 + `Cluster × Packaging` 种子候选卡 + 轮换与污染防护规则。**候选不是结论**，未绑定真实 Source Artifact 前一律 `unbound`，不进入任何平台结论或 Winner 列表。
- [抖音短视频脚本卡](../../90-Templates/douyin-video-script.md)：生产侧记录（`DS-*`），字段与 `CEXP-*` / `PAD-*` / `CB-*` 对齐，不新建机器 Schema。

**当前能力边界**：执行路由指向 `X-SuperPlay-ContentOps`，但该仓自身 registry 中抖音仍为 `PLANNED`（`ACCOUNT_NOT_PUBLIC` / `PUBLISH_NOT_IMPLEMENTED` / `RIGHTS_UNRESOLVED`）。上述三份文件是**待生产的规格**，不是已运行的流程；本仓不声称具备抖音发布能力。抖音的 AI 标识、商业内容、发布限制等官方来源**尚缺核验**，发布前必须回官方页面与账号后台复核。

## 统一执行契约

每个 Playbook 都必须回答：

1. 平台在系统里负责什么，不负责什么；
2. 哪类 Source Artifact 才进入该平台；
3. 原生包装结构；
4. 必须回收哪些指标；
5. 什么情况下 `EXPLOIT / REPACKAGE / RETIRE / PAUSE`；
6. 哪些平台规则需要发布前重新核验；
7. 哪些指标只能作为执行证据，不能自动成为商业事实；
8. 已绑定执行仓库时，Strategy 与子仓库分别拥有哪些状态和证据。

### Strategy → 执行仓库

至少传递：账号角色、平台角色、Source / Topic Thesis、实验 ID（如有）、平台 Adapter、证据要求和披露要求。

### 执行仓库 → Strategy

至少可追溯：真实生产状态、发布回执、指标快照、工作流失败、受众/需求信号和需要更新 Playbook 的学习。

完整字段与边界以 [`Platform-Repository-Integration.md`](../Platform-Repository-Integration.md) 为准。

永久不变量：

```text
Views != Validated Demand
Comment / DM != Paid Demand
Content Activity != Commercial Progress
Platform Winner != Productized
Workflow PASS != Published
```

官方机制与研究来源见 `04-Research/Platform-Mechanism-Source-Registry.md`。
