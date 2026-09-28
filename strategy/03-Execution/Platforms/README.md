# 平台执行 Playbook

> 上位策略：`01-Strategy/Self-Media-ContentOps-Growth-System-V1.md`  
> 运行矩阵：`03-Execution/Platform-Operating-Matrix.md`  
> 42 天实验：`03-Execution/ContentOps-42-Day-Growth-Sprint.md`

本目录把统一平台矩阵拆成可执行的平台级 Playbook。平台规则会变化，因此这里记录的是**当前执行假设、数据字段、升级/暂停条件和证据入口**，不是永久算法公式。

## 当前平台组合

| 平台 | 状态 | Playbook | 主任务 |
|---|---|---|---|
| 抖音 | Active | [Douyin](Douyin.md) | Discovery / Hook Lab |
| 小红书 | Active | [Xiaohongshu](Xiaohongshu.md) | Search / Save |
| B站 | Active | [Bilibili](Bilibili.md) | Trust / Deep Proof |
| 视频号 | Derived | [WeChat Channels](WeChat-Channels.md) | WeChat Relationship |
| 公众号 | Derived | [WeChat Official Account](WeChat-Official-Account.md) | Owned Depth Hub |
| 知乎 | Derived | [Zhihu](Zhihu.md) | Question Intent |
| CSDN | Derived | [CSDN](CSDN.md) | Developer Search |
| YouTube | Experiment | [YouTube](YouTube.md) | Global Deep / Search |
| X | Experiment | [X](X.md) | Public Lab |

GitHub 继续作为 Proof Infrastructure，不作为独立流量生产平台。

## 统一执行契约

每个 Playbook 都必须回答：

1. 平台在系统里负责什么，不负责什么；
2. 哪类 Source Artifact 才进入该平台；
3. 原生包装结构；
4. 必须回收哪些指标；
5. 什么情况下 `EXPLOIT / REPACKAGE / RETIRE / PAUSE`；
6. 哪些平台规则需要发布前重新核验；
7. 哪些指标只能作为执行证据，不能自动成为商业事实。

永久不变量：

```text
Views != Validated Demand
Comment / DM != Paid Demand
Content Activity != Commercial Progress
Platform Winner != Productized
```

官方机制与研究来源见 `04-Research/Platform-Mechanism-Source-Registry.md`。