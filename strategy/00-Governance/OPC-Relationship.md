# 与 X-SuperPlay OPC 总库的关系

> Workstream：`WS-008`  
> Parent Repository：[`Xander-Xai/X-SuperPlay-OPC-Blueprint`](https://github.com/Xander-Xai/X-SuperPlay-OPC-Blueprint)  
> Registration Issue：[`Xander-Xai/X-SuperPlay-OPC-Blueprint#139`](https://github.com/Xander-Xai/X-SuperPlay-OPC-Blueprint/issues/139)

## 1. 仓库定位

`X-SuperPlay-Strategy` 是 X-SuperPlay OPC 体系下的 **自媒体策略与分发智能专项仓库**，作为 `WS-008` 的 Implementation Source of Truth。

本仓负责回答：

- 哪些自媒体平台值得投入；
- 每个平台承担什么角色；
- 一个真实 Source Artifact 如何派生多平台原生内容；
- 如何设计可归因的 ContentOps 实验；
- 如何建立 Rolling Baseline、Winner/Loser 和 Explore/Exploit 学习机制；
- 如何把内容层 Signal 安全地回流 OPC。

## 2. OPC 总库仍是唯一 Business Source of Truth

本仓不得自行改变以下事实：

- Personal Economic Stage；
- Canonical Offer / Offer Priority；
- Opportunity 是否被 OPC 接纳；
- PD Evidence State；
- Revenue / Payment / Acceptance；
- Productization；
- Founder Business Decision。

这些对象只以 `X-SuperPlay-OPC-Blueprint` 为权威事实源。

## 3. 与 OPC 内容系统的关系

```text
X-SuperPlay-OPC-Blueprint
Business / Research / Opportunity / Experiment / Delivery / Review
                         ↓
                   Source Artifact
                         ↓
X-SuperPlay-Strategy (WS-008)
Platform Portfolio / ContentOps / Adapter / Growth Learning
                         ↓
                  Published Content
                         ↓
                 Channel Signals
                         ↓
X-SuperPlay-OPC-Blueprint
Signal → Evidence Mapping → Opportunity / Discovery / Experiment
```

本仓产生的播放、收藏、搜索、评论、私信等指标，默认只是内容/市场执行证据。

```text
Views != Validated Demand
Comment / DM != Paid Demand
Content Activity != Commercial Progress
```

## 4. 与 WS-006 的关系

`WS-006 GenAI Creation Playbook`：
- 生成式内容制作；
- Renderer；
- 视频/图文/生成能力；
- 可复用创作方法。

`WS-008 X-SuperPlay Strategy`：
- 内容组合；
- 平台角色；
- Platform Adapter；
- 内容增长实验；
- 分发学习；
- 平台 Signal。

因此：

```text
WS-006 = how to create/render
WS-008 = what/where/how to test, distribute and learn
OPC    = whether the signal becomes business truth
```

## 5. 跨仓执行规则

涉及 OPC 商业判断的活动，应遵守：

```text
OPC Parent Object / Issue
→ X-SuperPlay-Strategy Issue / PR / Content Experiment
→ Execution Result
→ Evidence / Signal Reference
→ OPC Operating Data / Review
→ Founder Decision
```

本仓 PR / Issue 可使用：

```text
OPC-Workstream: WS-008
OPC-Parent: Xander-Xai/X-SuperPlay-OPC-Blueprint#139
OPC-Opportunity: OP-xxx   # 如适用
OPC-Experiment: EXP-xxx  # 如适用
```

## 6. 机器可读契约

仓库根目录：[`OPC-LINK.yaml`](../OPC-LINK.yaml)

OPC Registry：[`X-SuperPlay-OPC-Blueprint/11-Operating-Data/workstream-registry.yaml`](https://github.com/Xander-Xai/X-SuperPlay-OPC-Blueprint/blob/main/11-Operating-Data/workstream-registry.yaml)

二者必须保持 `WS-008 / SUPPORTING / self_media_strategy_and_distribution_intelligence` 一致。