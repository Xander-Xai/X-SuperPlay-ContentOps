---
translation_of: docs/PRECOPY-RESEARCH.md
language: zh-CN
translation_status: synced
---

# 写文案前的预研契约

[English](PRECOPY-RESEARCH.md) | [简体中文](PRECOPY-RESEARCH.zh-CN.md)

> 契约 `contentops.precopy-research/v1`。只记录已核实事实。
>
> 最后验证：2026-12-20——Agent 来源核查与人工文案审批分开记录。

## 为什么要有这一环

`AGENTS.md` §1.3 要求 **Evidence before Claim（证据先于断言）**。实际操作中最容易破坏这条规则的方式，就是在没人读过仓库、没核对过来源之前就开始写文案。本契约保留不可绕过的证据门：**文案审批和正式交付前必须完成预研核查**。Agent 逐条核查来源并留记录，本人可直接审阅具体内容，不必单独签署预研。Agent 核查不是人工批准，也不授权发布。

它在两条产线分叉之前生效，同时覆盖 `VIDEO`（`script/master.md`）与 `GRAPHIC_TEXT`（`02_draft/draft.md`）。它不是第三条产线，也不新增账号或平台。

相关文档：[CONTENT-LIFECYCLE-STAGES.md](CONTENT-LIFECYCLE-STAGES.md)、
[RUNBOOK.md](RUNBOOK.md)、[TEST-PLAN.md](TEST-PLAN.md)。

## 契约产物

| 产物 | 必须包含 | 机器校验 |
|---|---|---|
| `00_preresearch/content-intent.json` | 本次预研所服务的、router 产出的 `contentops.content-intent/v1` 文档，逐字拷贝 | `schema` 匹配；`route_mode` ∈ {`USER_TOPIC`、`HOTSPOT_DISCOVERY`}；`topic`、`account_id`、`account_profile_version` 非空；`route_context.topic_origin` 与模式一致；`HOTSPOT_DISCOVERY` 还必须有 `candidate_id` 与 `search_plan_id` |
| `00_preresearch/project-reading.md` | 实际读了本仓库哪些文件、从中得到哪些事实，附路径与行号 | 有章节标题、达到最小长度、至少 3 个不同的仓库内路径 |
| `00_preresearch/outline.md` | 在写正式文案之前先产出大纲 / 手册 | 至少 3 条大纲项或标题、达到最小长度 |
| `00_preresearch/evidence-list.json` | 可追溯、可打开的权威信源，按类型分级 | 至少 3 条；每条需 `id`、`title`、`kind`（`primary` / `official` / `interpretation`）与 `http(s)://` 或 `repo://` URL；至少一条 `primary` 或 `official` |
| `00_preresearch/boundary.md` | 诚实边界：核实了什么、没核实什么、本阶段不产出什么 | 必须写明 `production_ready: false` 与 `publish_authorized: false` |
| `receipts/precopy-research.json` | 绑定指纹的 Agent 来源核查或已有人工签署 | `AGENT_CHECKED` 附 Agent 来源核查记录，或 `APPROVED` 附具名审核与意见 |

指纹是对五份产物按标签拼接后的字节做 SHA-256。核查后改动任何一份产物都会报 `STALE`；Agent 须重新核查，核查不冒充人工审批或发布授权。

## 选题从哪来

预研环节不发明选题，也不接受手写选题。它消费 router 已经产出的 `ContentIntent`，这正是两条入口在此汇合、而不是在文案处汇合的原因：

| 入口 | `route_mode` | `route_context.topic_origin` | intent 必须额外携带的来源 |
|---|---|---|---|
| 用户指定主题 | `USER_TOPIC` | `USER_INPUT` | — |
| 从热点探查中选定 | `HOTSPOT_DISCOVERY` | `HOTSPOT_SELECTION` | `candidate_id`、`search_plan_id` |

两种模式产出的都是同一个 `contentops.content-intent/v1` 形状，因此本门禁之后的下游，除了读 `route_context` 之外无法分辨走了哪条入口。`HOTSPOT_DISCOVERY` 在预研前多一道人工决策（`CANDIDATES_READY → TOPIC_SELECTED`），但两条入口都不能跳过预研：它们都抵达 `EVIDENCE_REQUIRED`，而 `BRIEF_READY` 只能经由本门禁到达。

绑定靠两处强制：

- `scripts/preresearch.py intent` 把 `00_brief/brief.json` 里的 `intent` 对象拷进 `00_preresearch/content-intent.json`。这是产生该产物的唯一受支持方式：没有 brief 时拒绝（`NO_ROUTED_INTENT`），已经批准时也拒绝（`ALREADY_APPROVED`）。
- `00_brief/brief.json` 存在时，`check` 要求预研里的这份 intent 与之逐字一致。因此把同一个项目改路由到另一个主题，门禁会自己变红，而不必动那份已签字的回执。

## 操作流程

```powershell
# 1. 生成四份文字产物骨架（不覆盖已有文件）
python scripts\preresearch.py init --project projects\my-video

# 2. 绑定 router 为这个项目产出的 intent
python scripts\preresearch.py intent --project projects\my-video

# 3. 通读项目、核实信源，填好大纲、证据清单与边界声明

# 4. 为每条来源记录 checked_by=agent、checked_url（与 url 一致）、checked_at（带时区）、check_note、snapshot_path 和 snapshot_sha256。
# 5. 记录 Agent 核查，不冒充人工签字。
python scripts\preresearch.py agent-check --project projects\my-video
python scripts\preresearch.py check --project projects\my-video
```

第 5 步前可以准备未审批的本地初稿；第 5 步后由本人审核并决定是否批准文案：

```powershell
python scripts\copy_review.py projects\my-video --approve `
  --reviewer "你的名字" --opinion "已核对旁白" --confirm
python scripts\make_content.py check --project projects\my-video
```

## 门禁生效点

| 生效点 | 行为 |
|---|---|
| `scripts/production_gates.py` — VIDEO 第 8 门、GRAPHIC_TEXT 第 6 门 | `make_content.py check` / `run`、经 `require` 调用的 `produce_video.produce()`、Easel driver 的 check 步骤全部 fail-closed |
| `scripts/copy_review.py --approve` | 预研状态为 `NOT_STARTED` / `INCOMPLETE` / `AWAITING_APPROVAL` / `STALE` / `INVALID_RECEIPT` 时拒绝文案批准；可对未审批初稿记录经确认的 `CHANGES_REQUESTED` |
| `scripts/preresearch.py` | `init` / `intent` / `check` / `status` / `agent-check` / `approve`；被挡时退出码 4 |

直接调用 `m5_production.py` / `produce_video.py` 仍属**诊断路径**，原本就不经过门禁，本契约不改变这一边界，也不新增发布步骤。

## 状态

| 状态 | 含义 |
|---|---|
| `NOT_STARTED` | 所有产物都缺，等于还没开始 |
| `INCOMPLETE` | 缺少部分产物，或内容不合格（未绑定 intent、证据清单为空、缺边界声明、仓库路径不足等） |
| `AWAITING_APPROVAL` | 文件结构齐备，尚未记录研究核查 |
| `AGENT_CHECKED` | Agent 已为当前指纹记录来源核查，并非人工审批 |
| `INVALID_RECEIPT` | 回执状态或必要来源信息无效 |
| `STALE` | 核查后改动了产物；须重新核查来源 |
| `APPROVED` | 以往的具名人工研究审批仍有效 |

## 诚实边界

- 预研批准**不等于**文案批准、生产批准或发布许可；两份回执都保持
  `production_ready: false` 与 `publish_authorized: false`。
- `init` 生成的骨架本身无法通过：此时还没有 intent，证据清单为空，通读记录带 `TODO`；占位 URL 会被拒绝。
- AI 生成的图 / 视频只是视觉辅助，永不承担事实举证。
- 没有预研包的历史项目现在会在预检时报 `NOT_STARTED`（一份都没有）或
  `INCOMPLETE`（只有一部分）。文案审批或生产前需 `init`、`intent`、填写并记录逐条来源核查，运行
  `agent-check`。不做静默豁免。

## 验证

`tests/test_precopy_research.py`（30 个用例）覆盖产物缺失、骨架拒绝、`init`
幂等、两条入口的 intent 绑定、改路由失效、证据与边界校验、具名审核人要求、
指纹漂移、CLI 的 `init → intent → check → approve`，以及 `copy_review.py`
的拒绝行为。该套件已在 `.github/workflows/ci.yml` 具名注册。
