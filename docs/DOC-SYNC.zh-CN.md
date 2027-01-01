---
translation_of: docs/DOC-SYNC.md
language: zh-CN
translation_status: synced
---

# 文档同步

[English](DOC-SYNC.md) | [简体中文](DOC-SYNC.zh-CN.md)

> 最后验证：2027-01-01（下方跟踪表现列出全部 19 份被跟踪文档；`scripts/assemble_easel.py` 在 #587 按 ADR-031 删除后，`config/docs/doc-freshness.json` 已把它从 PRD-EASEL track 中移除；本页的保鲜契约与规则不变）。
> 最后验证：2026-12-30（`config/docs/doc-freshness.json` 现已显式豁免 `strategy/`：合并后的策略树由 `strategy/scripts/check_docs.py`、`strategy/scripts/check_platform_coverage.py`、`strategy/tests/` 与 `tests/test_strategy_sync.py` 治理，本页不对它做基于日期的跟踪；本页的保鲜契约与规则不变）。
> 最后验证：2026-12-29（Issue #539 在 `scripts/check_i18n.py` 中把 `docs/GETTING-STARTED.md` 登记为 Tier-1 文档，并在 `config/docs/doc-freshness.json` 中新增其 track；本页的保鲜契约与规则不变）。
> 最后验证：2026-12-26。`docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md` 是已跟踪的非 Tier-1 契约。其映射代码在此日期之后变动时，`check_doc_freshness.py` 失败。Git 执行失败现在会以有界诊断失败关闭，`--report-only` 也不例外。本页中英验证日相同。

> 本仓库如何防止文档说谎。规则是机械的，不是口号：每份被跟踪的文档都写明它是在哪一天
> 对着哪个提交核验的，而一旦它描述的代码在那之后发生变更，CI 就会失败。

## 为什么需要这个机制

文档会悄悄腐烂。状态表继续描述上个月的架构，没有任何东西会崩，于是这份过期文档活过了
所有测试和所有评审。2026-11-12 的同步发现：README 仍把公众号和小红书写成"仅校验、
没有交付层"，而 `video_deliver.py` 与 `platform_delivery.py` 已经在 `main` 上好几天了。
没有检查失败。读者只会相信那份旧页面。

"保持文档最新"这句话不是机制。**一个日期 + 一个会失败的检查**才是。

## 文档归属与生命周期

| 信息 | 维护来源 | 在这里更新什么 |
| --- | --- | --- |
| 导航与上手 | [README](../README.md) 和[索引](INDEX.zh-CN.md) | 入门步骤、文档入口及现行、提案、历史标识 |
| 开放任务与评审 | [GitHub Issues](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues) 和 [PR](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pulls) | 实时状态、阻碍与处置。任务快照在 Git 之外按需重新生成。 |
| 当前能力和运行现状 | [CURRENT-STATE](CURRENT-STATE.zh-CN.md)、平台状态与实际证据 | 维护简明能力与验收摘要；各平台状态由状态页和注册表维护，实跑结果引用回执。 |
| 需求与执行 | 适用的 PRD/Spec、[运行手册](RUNBOOK.zh-CN.md)和[测试计划](TEST-PLAN.zh-CN.md) | Spec 定义范围与验收，运行手册维护可执行命令，测试计划记录验证方式。 |
| 决策、研究与历史 | [索引里的决策、研究和历史记录](INDEX.zh-CN.md#历史记录与审计) | 保留已接受的决策和带日期的观察。链接替代条目，已有 Git 记录的旧状态使用固定提交链接。 |

通过索引查找现行文档、提案与历史记录。提案通过后，在同一 PR 更新现行契约或决策及其索引入口。依赖页面链接维护来源。当前事实转为历史时，导航指向带日期的原始记录，保留稳定的证据链接。

## 契约

每份被跟踪的文档在开头写一行验证声明：

```markdown
> 最后验证：2026-11-12，`main` 的 `c1da6dd`。
```

检查器接受以下形式（中英皆可）：

| 形式 | 示例 |
|---|---|
| `Last verified:` / `最后验证：` | `> 最后验证：2026-11-12 …` |
| `Status verified:` / `状态验证：` | `> 状态验证：2026-11-12，main` |
| `Last updated:` / `最后更新：` | `> 最后更新：2026-11-12` |
| `Last reviewed:` / `最后复核：` | `> 最后复核：2026-11-12` |
| `Last regenerated …:` | `> 最后按注册表重生成：2026-11-12` |

这一行的含义是：**本文件中的事实，是在这一天、对着这个提交的代码核验过的。**
它不是构建戳，也不是"碰过文件"的计数。不看 diff 就改日期，是唯一能让这套机制失效的动作。

## 跟踪范围

权威定义在 [`config/docs/doc-freshness.json`](../config/docs/doc-freshness.json)；
本节只解释结构，不复制其中的路径。→ [英文版](DOC-SYNC.md)

| 文档 | 覆盖内容 |
|---|---|
| `README.md` / `README.en.md` | 仓库状态表、入口命令 |
| `docs/GETTING-STARTED.md` | 创作者上手与最短正确路径 |
| `docs/CURRENT-STATE.md` | 当前能力、验收边界及历史入口 |
| `docs/OSS-CAPABILITY-INTERFACES.md` | 只读 OSS 辅助与默认关闭的 Phase 2 扩展 |
| `docs/PLATFORM-INTEGRATION-STATUS.md` | 注册表记录、各平台阻断原因 |
| `docs/DEVELOPMENT-PLAN.md` | 原生产里程碑和现行验收入口 |
| `docs/TEST-PLAN.md` | 套件清单与 CI 接线 |
| `docs/RUNBOOK.md` | 可执行命令 |
| `docs/ARCHITECTURE.md` | 边界、组件地图、规则 |
| `docs/PRD.md` | 功能需求状态 |
| `docs/PRD-EASEL-V030-FOUNDATION.md` | 引擎 pin、工作台宿主、门控挂载、发布分级 |
| `docs/PRD-RECORDING-TO-PLATFORM.md` | 录屏入场、双账号分叉、平台交付 |
| `docs/PRD-ANIMATION-SKILLS-INTEGRATION.md` | 历史动效整合 PRD（带取代声明） |
| `docs/QUALITY-STANDARD.md` | 门禁定义 |
| `docs/ASR-BACKCHECK.md` | 旁白 ASR 门禁 |
| `docs/CONTENT-LIFECYCLE-STAGES.md` | 内容生命周期阶段（非 Tier-1） |
| `docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md` | 平台交付契约（非 Tier-1） |
| `docs/DUAL-LINE-PLATFORM-MATRIX.md` | 图文 + 视频双线矩阵（非 Tier-1） |
| `docs/DOC-SYNC.md` | 本机制自身 |

豁免项在配置里写明理由：ADR（决策记录不可改，改动等于新 ADR）、带日期的审计快照、
术语表、`docs/INDEX.md`（纯导航，索引覆盖由
`check_repo_policy.check_index_tracking` 负责），以及 `strategy/`（合并后的策略树，
由 `strategy/scripts/check_docs.py`、`strategy/scripts/check_platform_coverage.py`、
`strategy/tests/` 与 `tests/test_strategy_sync.py` 治理，本页不对它做基于日期的跟踪）。

新增一份 Tier-1 文档，必须在同一次变更里为它分类；检查器会拒绝未分类的 Tier-1 文档。

## 触发条件

出现以下任一情况时执行同步：

1. 合入 `main` 的变更触及某份跟踪文档映射的代码路径。
2. 某能力、平台记录、门禁或回执的状态发生变化。
3. Tier-1 文档新增、改名或删除。
4. ADR 被接受、被取代，或被代码推翻。
5. 供应商事实变化（模型 id、端点、配额、固定版本）。

## 执行步骤

1. **读 diff，不读结论。** `git log --oneline <文档日期>..HEAD -- <映射路径>`，
   再对有意义的提交执行 `git show --stat`。
2. **远端事实必须查远端。** 分支、PR、issue、tag 与保护规则用 `gh` 查，不能用本地锁
   或上一份快照。本地检查只能证明内部一致。
3. **改事实。** 不适用的行直接删掉，不要绕着解释；一张短的、真实的表胜过一张长的、
   到处打补丁的表。
4. **主文档和镜像在同一次变更里改日期。** 检查器会在两份日期不一致时失败，
   半更新的一对发不出去。
5. **跑门禁：**
   ```bash
   python scripts/check_doc_freshness.py
   python scripts/check_i18n.py
   python scripts/check_docs.py
   python scripts/check_governance_ledger.py
   ```
6. **写明证据来源**（PR 号、回执路径、提交、URL）。没有指针的断言，就是下一行过期内容。
7. **走 PR 合入。** `main` 受保护，不存在直接推送。

## 诚实规则

- **运行时现实高于文档。** 回执 > 当前代码 > 机器可读锁/配置 > 当前 ADR >
  CURRENT-STATE > RUNBOOK > 旧计划。
- **只有回执才能提升状态。** 代码存在不抬升任何东西：注册表记录不动、
  `production_ready` 不翻转、不暗示任何发布。
- **宁可写"未验证"，也不要猜。** 没跑过的路径就写没跑过，哪怕代码看起来已经完成。
- **降级要记录，不要抹平。** 回退与跳过（`SKIPPED`、`HOST_BLOCKED`、`NOT_RUN`）
  在文档里和在回执里必须一致。
- **日期本身也是断言。** 比它描述的代码更旧的验证日期，就是一条失败的断言，
  不管有没有人读到。

## 机器校验

| 命令 | 捕获什么 |
|---|---|
| `python scripts/check_doc_freshness.py` | 映射代码在文档日期之后有提交；中英成对日期不一致；日期比 UTC 运行日超前超过一天（允许一天，因为作者按本地时区写日期）；Tier-1 文档未分类；Git 执行非零退出 |
| `python scripts/check_i18n.py` | 缺镜像、缺 front matter、语言切换单向或断链、重复的中文 README |
| `python scripts/check_docs.py` | 内部链接断裂、必备文档缺失、固定版本引用过时、密钥 |
| `python scripts/check_governance_ledger.py` | CURRENT-STATE 中英与注册表的日期/SHA 漂移（离线） |

`check_doc_freshness.py` 接入 `dev_check.py` 与 CI 的 `Repo policy checks` 任务。
它需要 git 历史，因此 CI 使用 `fetch-depth: 0` 检出。

本地排查可用只报告模式：

```bash
python scripts/check_doc_freshness.py --report-only
python scripts/check_doc_freshness.py --json
```

只报告模式只压制由检查发现项触发的退出码。如果 Git 本身无法执行（例如
`git log` 非零退出或缺少 Git），检查器会报告 `ERROR` 发现项，并且即使使用
`--report-only` 也返回 1，因为无法读取历史并不等于健康报告。成功的空 Git 结果
（例如没有提交触及映射路径）仍然是正常通过。

只报告模式永远不能替代 CI 门禁。没人修的过期文档，否则就是默认结果。

## 检查失败时

`STALE` 不是噪音，改日期也不是修复。必须显式选择其一：

- **更新文档。** 常规情况：读 diff，改正事实。
- **退役该断言。** 如果这一节已经不再描述系统，删掉它。
- **调整跟踪范围。** 如果该文档确实不依赖那条路径，改
  `config/docs/doc-freshness.json` 并在 PR 里写明理由。

绝不要为了让检查变绿而改日期。一条绿了但没人读过的 diff，比一条红的更糟 ——
它把谎言挪进了"机器已校验"的那一栏。

## 节奏

- **每次变更：** 上述门禁，作为 PR 的一部分。
- **每月：** 对着 GitHub 实时状态完整重读一遍 Tier-1 文档集 —— 2026-11-12 那一轮
  （issue、PR、分支、tag、保护规则、CI、套件数量）就是模板。
- **每季度：** 删除不再值得保留的文档。删除优先于扩展。
