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
| 抖音 | Active | [Douyin](Douyin.md) | Discovery / Hook Lab | [`douyin-1024`](https://github.com/Xander-Xai/douyin-1024) |
| 小红书 | Active | [Xiaohongshu](Xiaohongshu.md) | Search / Save | [`xhs-FA`](https://github.com/Xander-Xai/xhs-FA) |
| B站 | Active | [Bilibili](Bilibili.md) | Trust / Deep Proof | [`bilibili-matrix-skills`](https://github.com/Xander-Xai/bilibili-matrix-skills) |
| 视频号 | Derived | [WeChat Channels](WeChat-Channels.md) | WeChat Relationship | [`shipinhao-matrix-skills`](https://github.com/Xander-Xai/shipinhao-matrix-skills) |
| 公众号 | Derived | [WeChat Official Account](WeChat-Official-Account.md) | Owned Depth Hub | [`gzh-Future-Intelligence`](https://github.com/Xander-Xai/gzh-Future-Intelligence) |
| 知乎 | Derived | [Zhihu](Zhihu.md) | Question Intent | 未绑定 |
| CSDN | Derived | [CSDN](CSDN.md) | Developer Search | 未绑定 |
| YouTube | Experiment | [YouTube](YouTube.md) | Global Deep / Search | 未绑定 |
| X | Experiment | [X](X.md) | Original Content Rewards 资格冲刺 / Public Lab | [X-SuperPlay-X-Growth-OS](https://github.com/Xander-Xai/X-SuperPlay-X-Growth-OS)（实际运行态待核验） |

### 海外渠道预候选（不计入正式矩阵或发布配额）

- [Threads](Threads.md)：P1，X 已审核观点的原生讨论适配，暂不发布。
- [Instagram](Instagram.md)：P1，复用 Reels / Carousel 母素材，暂不发布。
- [Facebook](Facebook.md)：P2，Reels / Page / Groups 轻量验证，暂不发布。
- WhatsApp、LINE：仅做客户明确许可后的私域转化触点，见[海外渠道补充方案](../Overseas-Channel-Expansion-20261111.md)，不构建内容发布 Playbook。

这三项处于 `pre-canonical candidate` 研究层，并不自动成为 `Experiment`，没有账号绑定、发布授权或已验收 Adapter。正式 ID 变更须同时更新 Strategy/OPC 镜像及覆盖测试。

**平台覆盖口径**：平台注册总集含 10 个已采用平台和 4 个研究性候选，候选不需要单独的 Playbook 或运营配额，见 [完整覆盖与工作流审计](../Platform-Coverage-and-Workflow-Audit-20261025.md)。X 的完整执行 SOP 仍以 V1.1 为准。

X 当前阶段的 [2026-11-10 原创内容资格冲刺与长期转粉商业闭环 **V1.1（唯一完整 SOP）**](../../01-Strategy/X-Original-Content-Rewards-Growth-V1.md) 已替代 10 月恢复实验的旧发布频率建议；目标为单账号滚动 90 天 50 万合格曝光，具体执行与快照模板见 [X Playbook](X.md) 和 [每日记录](../../90-Templates/x-original-rewards-daily-review.md)。不改变其他平台状态与内容工时约束。

GitHub 继续作为 Proof Infrastructure，不作为独立流量生产平台。

这里的“执行事实源”只表示平台专属 Workflow / Skill、生产门禁、真实产物和发布回执的权威位置。平台仓库不能自行改变 Strategy 中的渠道状态，也不能把技术完成晋升为商业事实。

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
