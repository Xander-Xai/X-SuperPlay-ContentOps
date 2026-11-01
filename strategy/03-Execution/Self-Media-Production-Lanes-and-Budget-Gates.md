# 自媒体三生产线与预算门槛（Baseline / Enhanced / Experimental）

> 日期：2026-09-30  
> Workstream：WS-008 / self_media_strategy_and_distribution_intelligence  
> 目标：在低收入、有限现金和有限 Founder 时间条件下，优先恢复稳定发布，再逐步增加视觉质量与自动化。  
> 上位约束：`ContentOps-42-Day-Growth-Sprint.md`、OPC Throughput-First / Bounded-Automation 原则。

---

## 1. 当前目标函数

自媒体生产当前不是追求“最高视觉上限”或“最低单次 API 成本”，而是：

```text
在质量底线、现金预算和 Founder 时间预算内
最大化：
Published Videos / Founder Hour
并持续获得：
Market Signal + Reusable Asset + Commercial Signal
```

当前稳定更新目标：

```text
2 个账号
× 每周各 2 条
= Baseline 4 条 / 周
```

允许另有：

```text
0–2 条 / 周 Enhanced 或 Experimental 内容
```

但它们不得阻塞 Baseline 4 条。

---

## 2. Source-first：4 条视频不等于 4 次完整研究

每周优先只建立：

```text
1–2 个真实 Source Artifact
```

每个 Source 先按共享 Content Kernel 形成一个可追溯 `Content Bundle`，再按双账号职责派生：

```text
真实 Source / Experiment / Repo / Problem
              ↓
      Source Artifact + Evidence
              ↓
     Content Thesis / Claims
              ↓
         Content Bundle
     ┌────────┴────────┐
     ↓                 ↓
X超玩•1024          X超玩•未来智能
Explore Treatment    Build Treatment
     ↓                 ↓
结果 / 冲突 / 新能力   原理 / 实现 / 工程 / 交付
     ↓                 ↓
1–2 条              1–2 条
```

Bundle 保存共享 Evidence、Claim/Permission 边界、Account Treatment、素材需求和 AIGC provenance；平台执行仓再按 Adapter 生产真实产物。禁止为了“4 条配额”制造 4 个虚假项目或做 4 次完整研究。

---

## 3. Lane A — Baseline / RUN：默认稳定生产线

### 3.1 任务

负责每周最低 4 条稳定内容。

成功标准：

```text
能发布
质量达底线
事实可追溯
Founder 工时可持续
```

### 3.2 推荐最短路径

```text
Source Artifact + Evidence
→ Content Thesis / Claims / Permission
→ Account Treatment
→ Content Bundle
→ Master Script
→ Low-cost Draft Worker
→ High-quality Review
→ TTS / Voice
→ Resolve Bundle Asset Requirements
→ Existing Assets / Screenshot / Screen Record / Diagram
→ Optional Generated Images
→ FFmpeg / Remotion / Simple Editor
→ QC
→ Publish
```

`Content Bundle` 是 Baseline 的上游输入合同，不是发布状态；真实 Render、门禁和 Publish Receipt 仍由平台执行仓拥有。

### 3.3 默认不要求

Baseline 不要求每条都包含：

- 数字人；
- AI 视频镜头；
- image-to-video；
- 多 Provider 串联；
- OpenChatCut 完整人工编辑回路；
- 高级动态图形；
- 严格生产合同的全部媒体路线。

任何高级能力只有在“缺失它会导致内容不可发布或质量明显低于底线”时，才允许进入 Baseline Critical Path。

### 3.4 Fallback 优先于阻塞

如果某个高级媒体能力失败：

```text
AI Video FAIL
→ still image motion / screen record / diagram

Digital Human FAIL
→ narration + B-roll / subtitles

Generated Image FAIL
→ real screenshot / licensed existing asset / diagram

Complex Editor FAIL
→ deterministic render / simpler timeline
```

原则：

> **Baseline 允许降级视觉表现，不允许因为非核心高级能力长期停止发布。**

---

## 4. Lane B — Enhanced / GROW：对值得投入的内容加码

### 4.1 进入条件

至少满足一项：

- 主题已在同平台进入 Rolling Baseline 上位区间；
- 出现高质量评论 / 私信 / Artifact Request；
- 属于重要系列 / Showcase / 商业 Proof；
- 需要视觉能力才能清晰展示结果；
- 复用已有付费媒体权益即可明显提升质量。

### 4.2 允许增加

```text
Baseline
+ 1–3 个重点 AI Video 镜头
+ 更高质量生成图
+ 数字人
+ motion graphics
+ 更复杂剪辑
+ 更强模型二次审稿
```

### 4.3 决策指标

Enhanced 不是“看起来更高级”即可成立。

至少比较：

```yaml
baseline_founder_minutes:
enhanced_founder_minutes:
baseline_cash_cost:
enhanced_cash_cost:
quality_gain:
retention_or_signal_gain:
asset_reuse_gain:
```

如果连续样本没有带来明显质量、信号、商业或复用收益，降回 Baseline。

---

## 5. Lane C — Experimental / EXPERIMENT：网页端 / 新模型 / 新工作流试验

### 5.1 任务

用于测试：

- 网页端新模型；
- 新生图 / 生视频能力；
- 新数字人；
- 新 TTS / Voice Clone；
- 新 Agent；
- 新剪辑 / Motion 流程；
- 新 Provider / API；
- 新自动化代码路径。

### 5.2 运行原则

```text
Experiment Lane
≠ Production Dependency
```

每个实验必须有：

```yaml
hypothesis:
current_problem:
expected_gain:
cash_budget_cap:
founder_time_cap:
sample_size:
acceptance:
stop_condition:
promotion_gate:
```

### 5.3 晋级条件

网页端 / 手工探索能力只有满足：

```text
Repeated Useful Output
+ Stable Prompt / Input
+ Stable Acceptance
+ Measured Founder Time Saving or Quality Gain
+ Failure / Fallback Known
```

才进入 API / 自动化 Candidate。

再满足：

```text
Repeated Production Acceptance
+ Sustainable Economics
```

才可晋级 Baseline 或 Enhanced 正式路线。

---

## 6. Web / API / Local 的使用边界

### Web：探索和高价值人工创作

优先场景：

- 新模型能力探索；
- 少量高质量关键镜头；
- prompt / visual style 试错；
- 已购会员权益；
- API 尚不稳定或价格不合适；
- 需要人工视觉判断。

### API：稳定、重复、需要自动化

优先场景：

- 输入 / 输出格式已经稳定；
- 需要 batch；
- 需要 retry / logging / receipt；
- 每周重复运行；
- 人工搬运已经成为真实瓶颈。

### Local：确定性、高频、可复用

优先：

- TTS / ASR；
- FFmpeg；
- OCR；
- 字幕；
- 音视频转码；
- 模板化 Render；
- 能在现有 GPU 稳定运行的重复任务。

总路由：

```text
Exploration → Web
Stable Repetition → API
Deterministic High-frequency → Local
High Uncertainty → Strong Model
Mechanical Transformation → Cheap Model / Script
```

---

## 7. AI 模型任务分层

### Strong Planner / Reviewer

负责：

- 选题优先级；
- 事实与逻辑审查；
- 复杂脚本结构；
- 失败诊断；
- 新流程架构；
- 最终 QC；
- 商业 / 风险判断。

### Low-cost Worker

负责：

- 文案初稿；
- 标题候选；
- 平台 Adapter；
- 结构化转换；
- 字幕清洗；
- 批量 description / metadata；
- 已经稳定的简单 Prompt 执行。

### Deterministic Tool

负责：

- 转码；
- 合成；
- 字幕烧录；
- 文件规范化；
- 音量处理；
- 规则检查。

禁止因为 Worker 单价低而让其无限承担不确定性任务。

---

## 8. 当前预算纪律

当前阶段保持低固定成本策略。

### 8.1 固定订阅

新增固定订阅默认：`NO`。

只有满足：

```text
Measured Constraint
+ Existing Paid Assets Fully Used
+ Repeated Need
+ Measured Founder Time / Throughput Block
+ Incremental Plan Solves That Constraint
+ Cancel Condition
```

才进入采购评估。

### 8.2 PAYG / Burst

允许对 Enhanced / Experimental 使用小额 PAYG，但必须绑定：

```yaml
experiment_id:
max_cash_cny:
expected_published_outputs:
expected_founder_minutes_saved:
stop_condition:
```

### 8.3 既有资源优先级

当前优先消费已有资源：

```text
ChatGPT
→ research / planning / high-quality review

OpenCode / domestic worker models
→ workflow coding / batch work / replaceable execution

Existing Gemini memberships
→ media / Google ecosystem / experiments

Local GPU
→ TTS / ASR / FFmpeg / deterministic media
```

不要因为已有会员“必须把它用满”而制造无价值工作。

---

## 9. 每条视频生产记录

至少保存：

```yaml
video_id:
source_id:
bundle_id:
account: explorer | thinktank
account_treatment: explorer | thinktank
lane: baseline | enhanced | experimental
execution_profile_hint: default | strict_evidence
published: true | false
cash_cost_cny:
founder_minutes:
wall_clock_minutes:
manual_handoffs:
rework_rounds:
provider_failures:
strong_model_calls:
worker_model_calls:
reused_assets:
new_reusable_assets:
```

生产记录必须能反查 Bundle；发布后继续进入既有 T+2H / T+24H / T+72H / T+7D 指标窗口。

---

## 10. 每周容量门槛

### Baseline PASS

```text
Published >= 4
AND Founder Content Hours <= weekly budget
```

如果未达到，周复盘先处理生产瓶颈，不允许用新的高级实验掩盖基础生产失败。

### Enhanced / Experimental Capacity

只有：

```text
Baseline on track
```

才允许增加 Enhanced / Experimental 容量。

建议：

```text
Baseline: 4 / week
Enhanced + Experimental: 0–2 / week
```

这不是永久内容战略，而是恢复稳定生产阶段的容量保护规则。

---

## 11. 两周恢复 Sprint

### Week 1

目标：4 条真实发布。

动作：

1. 选 1–2 个真实 Source，并形成可追溯 Content Bundle；
2. 给两个账号生成 Explore / Build Account Treatment；
3. 优先做 Baseline；
4. 所有非关键媒体失败立即 Fallback；
5. 记录 Bundle ID、Founder Minutes / Cash / Handoffs / Rework；
6. 不增加固定订阅；
7. 不做与本周发布无关的 Workflow 美化。

### Week 2

目标：再发布 4 条，并比较两周数据。

回答：

- 最大瓶颈在哪一步？
- 哪个步骤重复发生？
- 哪个步骤 Founder Minutes 最高？
- 哪个高级能力真正提升了结果？
- 哪个便宜工具造成了返工？
- 哪个手工步骤已经值得 API 化？
- Content Bundle 是否真实减少了重复研究与素材整理？

两周结束后才允许重排自动化 Backlog。

---

## 12. 自动化晋级规则

只自动化满足以下条件的步骤：

```text
Repeated
+ Stable
+ Measurable
+ Expensive in Founder Time
+ Clear Acceptance
+ Recoverable Failure
```

排序依据：

```text
Founder Minutes Saved
× Weekly Frequency
× Reliability Gain
```

而不是：

```text
“这个 API 很酷”
“这个模型便宜”
“这个项目 Star 很多”
```

---

## 13. 一句话运行规则

> **Lane A 保证不断更，Lane B 放大已经值得投入的内容，Lane C 探索未来能力；所有生产先从可追溯 Content Bundle 进入平台执行，任何探索都不能再次让基础生产停摆。**
