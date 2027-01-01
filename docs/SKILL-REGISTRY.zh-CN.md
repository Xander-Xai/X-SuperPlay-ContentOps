> 2027-01-01（ADR-031，Spec #582）：旧 M5/Easel/V1/证据包整片路线已在 #587 删除；`scripts/m5_production.py` 已不存在，统一 HyperFrames v2 producer 不导入路由器。下文 Huashu 段落仅作历史说明。
> 2027-01-01（ADR-030）：`x-superplay-huashu-motion` 技能、`skills/x-superplay-huashu-motion/` 与 `scripts/huashu_motion_adapter.py` 已随 Huashu 引擎卸载从本仓库移除，`runtime/skill-registry.json` 现只登记 `media-use`、`contentops-production-gates`、`contentops-remotion-clips` 三项。下文 Huashu 段落仅作历史策略说明，不可执行。
---
translation_of: docs/SKILL-REGISTRY.md
language: zh-CN
translation_status: synced
---

# Skill 注册表与 Doctor

[English](SKILL-REGISTRY.md) | [简体中文](SKILL-REGISTRY.zh-CN.md)

> 一个解析器回答三个问题：存在什么、哪个副本优先、可以交给谁。路由器从不执行 Skill。

## 入口

`scripts/skill_route.py` 是唯一的解析器。它只依赖标准库，只读取 front matter 与已声明数据，不启动子进程，不发起网络请求。

| 命令 | 回答 |
|---|---|
| `python scripts/skill_route.py --sources` | 每个已声明的目录根、其权利姿态、是否存在 |
| `python scripts/skill_route.py --list` | 去重后的全部 Skill |
| `python scripts/skill_route.py --match "<交付物>"` | 排序后的候选 |
| `python scripts/skill_route.py --resolve <名称>` | 全部精确副本，或能力判定结果 |
| `python scripts/skill_route.py --capabilities` | 每个已声明能力及其判定 |
| `python scripts/skill_route.py --doctor` | 目录根、重名、权限声明、权利与越界路径 |

加 `--json` 可获得机器可读记录。`--resolve` 接受 `--account`、`--pipeline`、`--stage` 以限定能力解析范围。

## 三个不可混同的问题

| 问题 | 层次 | 由谁回答 |
|---|---|---|
| 本机存在什么？ | 发现 | `skill_route.py --list/--sources/--match` |
| 可以交给适配器吗？ | 解析 | `skill_route.py --resolve`，对照 `runtime/skill-registry.json` |
| 真的可以执行吗？ | 执行 | 适配器、运行时锁校验器与 M5 门禁 |

仅被发现绝不等于可执行。注册表里的声明同样不授予执行权：路由器的判定是 `RESOLVABLE`，返回记录永远带 `execution_authorized: false`。

有两个字段容易被误读，因此按语义命名：

- `provider.path_permitted` 表示该能力的 provider 路径被声明的策略允许。刻意不叫 `authorized`，因为那个词会被读成调用方已获执行授权。
- `accounts: ["*"]` 是路由通配符：匹配任意请求的账号，不是在该账号上、也不是跨账号执行的许可。

## 目录根

| 优先级 | 目录根 | 轨道 | 权利姿态 |
|---:|---|---|---|
| 1 | `skills` | 仓库自有定义 | repo-owned-unverified |
| 2 | `.runtime/easel/skills/openclaw` | 固定版本 Easel 运行时 | external-pinned |
| 3 | `Easel/skills/openclaw` | 工作用 Easel 检出 | external-checkout |
| 4 | `vendor/gzh-thinktank/gzh_未来智能/skills` | 本地 vendor 的公众号轨 | unverified-vendor |
| — | `~/.agents/skills` | 共享库，单独解析 | 由操作者掌控 |

同名出现在多个根时只索引一次，取最早的根；后出现的副本作为 `shadowed` 报告，`--doctor` 统计每一处冲突。未在注册表声明的名称使用 `--resolve` 时仅列出发现的副本，不给出能力判定；`resolve_capability` 返回 `UNKNOWN_SKILL`。两者均不授予执行权。

`vendor/` 已被 gitignore。第三方 vendor 材料是本地操作资源，不是再分发授权，不得进入公开仓库。

## 已声明能力

`runtime/skill-registry.json`（schema `contentops.skill-registry/v1`）是一张指针表。每个条目记录：

| 字段 | 含义 |
|---|---|
| `id`、`name` | `--resolve` 精确匹配的标识 |
| `discovery` | Skill 目录应在何处（`shared` 或 `catalog`） |
| `source` | 发布方、上游包、版本、来源 commit |
| `canonical_path` | 拥有该集成的仓库代码 |
| `license` | 已声明的许可证状态与 SPDX id；从不是权利清零 |
| `rights` | 验证状态、范围与证据 |
| `accounts`、`pipelines`、`stages` | 该能力的服务范围；`accounts: ["*"]` 仅表示路由匹配任意账号 |
| `contract` | 输入、输出与回执 schema |
| `provider` | `path_permitted` 以及联网、付费、跨项目复用开关；其中任何一个都不是执行授权 |
| `runtime` | 依赖、已批准基线、锁环境变量、校验器 |
| `verification` | 状态、范围与证据 |
| `execution` | 适配器与 M5 阶段；`authorizes_execution: false` |

未声明的轨道被刻意排除。解析它们返回 `UNKNOWN_SKILL` —— 这是诚实答案，不是需要掩盖的缺口。

## 解析规则

| 条件 | 原因码 | 判定 |
|---|---|---|
| 没有任何声明精确匹配该名称 | `UNKNOWN_SKILL` | BLOCKED |
| 多个声明匹配 | `DUPLICATE_AMBIGUITY` | BLOCKED |
| 请求的 account/pipeline/stage 未声明 | `OUT_OF_SCOPE` | BLOCKED |
| 权利未验证，或许可证受限 | `UNVERIFIED_RIGHTS` | BLOCKED |
| provider 路径未被允许，或声明了联网/付费/复用 | `UNAUTHORIZED_PROVIDER` | BLOCKED |
| Skill 目录未安装 | `SKILL_NOT_INSTALLED` | BLOCKED |
| 已批准基线或运行时锁缺失 | `MISSING_RUNTIME` | BLOCKED |
| 唯一匹配、权利已验证、provider 路径已允许、运行时就绪 | `RESOLVABLE` | RESOLVABLE |

顺序是刻意的：歧义、范围、权利与 provider 先于运行时判定，因此一个被阻断的能力不会仅仅因为运行时恰好装着就显得可运行。Skill front matter 中的权限字段只被记录，从不被当作授权。

## 执行授权

解析到此为止，授权从这里开始。`RESOLVABLE` 只表示「可以交给适配器」，不表示「可以运行」。独立的授权决策见 ADR-009 与 `src/contentops/skills/authorization.py`：

```
DISCOVERED -> RESOLVABLE -> EXECUTION_REQUESTED -> AUTHORIZED -> EXECUTED
```

涉及外部、付费或其他受授权管理效果的操作，调用方必须出示一份与精确的 Skill 版本、账号、流水线、阶段、操作、执行主体与预算绑定的授权，并带有效期与撤销状态。任何被阻断的路径都返回 `execution_authorized: false`。适配器的运行时锁校验器与 M5 的 `rights_reviewed` 门禁保持不变，仍是各自问题的权威。见 [ADR-009](adr/ADR-009-skill-execution-authorization.md)。

### 明确的 Huashu 本地效果策略

`x-superplay-huashu-motion` 是项目级 Grant 的例外，因为注册效果是固定运行时上的项目内本地渲染，`network=false` 且 `paid=false`。`scripts/huashu_motion_adapter.py` 仍会检查账号路由、已安装运行时、项目内 spec 路径、来源登记和素材权利，然后生成草稿；它不调用通用执行授权门，也不消耗 Grant。AUTO 和 REVIEW 可渲染草稿；STRICT 仍可要求文案审批。该输出不授权付费调用、网络访问、跨项目复用或发布，且保持 `production_ready=false`。

授权从何而来、如何被消耗，见 ADR-010：

| 组成 | 位置 |
|---|---|
| 批准记录 | `projects/<slug>/receipts/skill-execution-approval.json`，`purpose: skill_execution` |
| 可选证据 | `receipts/human-review.json`，仅校验摘要，从不授权 |
| 签发者白名单 | `CONTENTOPS_OWNER_IDENTITIES`（未设置则谁都不信任） |
| 执行主体 | `CONTENTOPS_EXECUTION_SUBJECT`（宿主声明的标签，不是身份认证） |
| 原子消耗 | `receipts/grants/<approval_id>/use-NNNN.json`，以 `O_EXCL` 创建 |
| 请求去重 | `receipts/grants/<approval_id>/request-<hash>.json`，以 `O_EXCL` 创建 |
| 受管入口 | `python scripts/skill_execute.py <project> --account <单一账号> --operation status\|doctor` |
| 回执 | `receipts/executions/<approval_id>-use-NNNN.json`，独占创建、已脱敏 |

视频审核（`human-review.json`）**不是**执行批准，也不能被升级为执行批准。所有范围字段都从这一份批准记录读取，不存在会漂移的派生副本。`approval_id` 必须是单一安全路径分量；路径穿越、符号链接逃逸与 Windows 设备名一律拒绝，而不是清洗。消耗在单机本地文件系统上原子；已消耗的额度不可恢复。

通用 Grant 系统仍用于需要它的操作。M5 的 Huashu 本地渲染路径不依赖项目级执行授权。见 [ADR-010](adr/ADR-010-trusted-grant-execution-gate.md)。

批准记录与执行请求还可使用 `request_scope_sha256` 绑定具体任务，格式为
`sha256:<64 位小写十六进制>`。只要任一方提供该字段，两方就必须一致；都不提供时沿用既有判断规则。Easel 的拟议 Agent 任务使用项目本机申请资料的摘要。申请资料和可选证据本身不构成授权；Easel Agent 目前尚不是可解析能力，执行器也未启用。本次尚未验证该绑定。

## media-use

| 字段 | 值 |
|---|---|
| id | `media-use` |
| 来源 | `hyperframes@0.10.84`，commit `4dd2af4ff563dc07decdb00600a71f67bc340331` |
| 规范路径 | `src/contentops/media/media_use_adapter.py` |
| 范围 | accounts `*`，pipeline `M5`，stage `media_use` |
| 运行时 | 已批准基线 `runtime/media-use-runtime-baseline.json`，锁环境变量 `CONTENTOPS_MEDIA_USE_RUNTIME_LOCK` |
| 验证 | `VERIFIED`，离线 local-only，集成验收 |
| 证据 | `reports/audits/contentops-pr71-media-use-final-audit-2026-10-31.md` |

该注册复用已合并的适配器、运行时基线、锁校验器与 M5 `media_use` 阶段。不新增第二套 Manifest，也不改变已验收的 media-use 行为。交接仅作声明：

```
Skill Discovery -> Skill Resolution -> Permission Gate -> Existing Adapter -> M5
```

原 `scripts/m5_production.py`（已在 #587 按 ADR-031 删除）不导入路由器；旧版 M5 在没有路由器时可独立运行。统一 HyperFrames v2 producer（`src/contentops/workflow/video_production.py`）同样不导入路由器。

## 内容生产 Skill（未声明）

共享库中为 X•超玩1024 工作流安装了五个 Skill：

- `x-superplay-copy-orchestrator`
- `x-superplay-source-research`
- `x-superplay-capture-plan`
- `x-superplay-broll-production`
- `x-superplay-design-direction`

它们**不是已声明能力**，路由器也不把它们当作可运行。其正文引用账号感知的
content-router 层；该层已通过 PR #114/#118 合并到 `main`，本检出中代码存在：

| 被引用的代码 | 本分支 / `main` 存在？ |
|---|---|
| `scripts/workflow_gate.py` | 是 |
| `src/contentops/workflow/{contract,gate}.py` | 是 |
| `src/contentops/workflow/validators.py` | 是 |
| `src/contentops/workflow/sources.py` | 是 |
| `src/contentops/workflow/capture_plan.py` | 是 |
| `scripts/recording_plan.py` | 是 |
| `scripts/workflow_docs.py` | 是 |
| `src/contentops/workflow/{audience,duration}.py` | 是 |
| `scripts/design_router.py` | 是 |

五个 Skill 仍未声明，是因为它们还引用了本检出未携带的路径，而不是因为路由未合并。
这些路径的权威记录在 `runtime/content-skill-status.json`；本节不重复该清单。
只有当 Skill 记录的引用与真实存在的代码一致时，才能添加声明。声明一个指向缺失代码
的指针，会让 `RESOLVABLE` 变成假话，而这正是本注册表要防止的失败。在此之前，
这些 Skill 可被发现，但解析受阻。

Skill store 的解析只读且有序：若设置了 `CONTENTOPS_SKILL_STORE` 则优先使用，其后是工作树本地的 `<worktree>/.agents/skills`，最后才是宿主全局的 `~/.agents/skills`。同名 Skill 以工作树本地副本优先，检查绝不写入任一 store。没有任何 store 时（CI），宿主扫描报告为 `[SKIP]`，只执行仓库记录与当前分支的核对。状态文件中的 `verified_on` / `verified_branch` 标明最近核对的基线（`2026-12-26`，`main`）。

## 轨道状态

| 轨道 | 状态 | 原因 |
|---|---|---|
| VIDEO（Easel） | 仅发现，直到本机存在目录根 | 公开仓库不含 vendor 内容 |
| 内容生产（`x-superplay-*`） | 共享库中可发现，**未声明** | 内容路由已合并到 `main`（PR #114/#118）；五个内容 Skill 仍未在此声明，`runtime/content-skill-status.json` 记录本检出不携带的路径 |
| GZH | BLOCKED | vendor 的第三方轨，权利未验证，不再分发 |
| X | INTEGRATED（MANUAL_ONLY） | X_EDITORIAL 人工交接已在 `main`（#127）；无 X API，不自动发布 |
| XHS | BLOCKED | 迁移未合并且处于权利审查中；无目录根 |

## 边界

`--doctor` 报告结构、许可证、权限声明与越界路径。它不清理权利，不授予权限，也不授权执行。Issue #57 保持开启，直到执行授权成为一个独立的、经审查的决定。

## 由宿主调用的操作型 Skill（非注册表能力）

部分仓库 Skill 由 Coding Agent 通过已注册的宿主 Skill 加载器调用，或在宿主未注册仓库 Skill 时直接读取 Skill 文件（Claude Code、Codex、OpenCode），而不是通过本适配器注册表。`x-organic-growth-operator` 与 `x-high-engagement-copywriter` 是 X 互动组合：Operator 负责七维筛选与 `REPLY_DRAFT` / `OBSERVE` / `SKIP` 决策，Copywriter 只撰写被选中的回复。它们有意不出现在 `runtime/skill-registry.json` 中：注册它们会把宿主 Skill 发现与适配器能力解析混为一谈，并暗示存在一条并不存在的执行路径。其触发契约声明在 [AGENTS.md](../AGENTS.md) 与各自的 `SKILL.md` 中；提供的 URL 不授权抓取 X，也不执行任何 X 动作。
