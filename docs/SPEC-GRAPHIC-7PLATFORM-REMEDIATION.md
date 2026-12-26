# 七平台图文工作流整改 Spec、验收标准与进度台账

> **状态**：ACTIVE（Wave 1 与 Wave 2 全部 13 项工程项 `G7-01`~`G7-13` 已关闭；Wave 3 战略决策与外部探针已核验，待补齐 `x.com` 浏览器登录与 1024 实账号脱敏回执）
> **最后更新**：2026-12-24 21:27
> **所在分支**：`feat/x-articles-wechatsync-draft`（PR #420）
> **关联契约**：[SPEC-PLATFORM-DELIVERY-AUTOMATION.md](SPEC-PLATFORM-DELIVERY-AUTOMATION.md) · [GRAPHIC-WORKFLOW-REMEDIATION-2026-12-24.zh-CN.md](GRAPHIC-WORKFLOW-REMEDIATION-2026-12-24.zh-CN.md) · [DUAL-LINE-PLATFORM-MATRIX.md](DUAL-LINE-PLATFORM-MATRIX.md) · [PLAN-AI-CONTENT-OPS.md](PLAN-AI-CONTENT-OPS.md)

---

## 1. 目标与边界

本 Spec 将 2026-12-24 对 **7 个图文自媒体平台**（`wechat_article`、`zhihu`、`csdn`、`juejin`、`toutiao`、`weibo`、`x`）的全链路专业审计问题转化为**可验证、可分工、可逐项关闭**的工程任务与验收标准。

**硬性边界（不可违背）**：
1. 绝不自动发布；所有草稿通道回执保持 `published: false`、`publish_authorized: false`、`production_ready: false`。
2. 离线测试通过不等于实账号验收；在获得授权实账号草稿回读与脱敏回执前，`config/registry/platforms.json` 保持 `1 INTEGRATED / 8 PLANNED`，实账号状态保持 `NOT_RUN`。
3. 严禁提交密钥、token、cookie 或本机绝对路径；`dev_check.py` 与 CI 必检全绿。
4. 渠道范围扩张（如恢复 `xiaohongshu_image` 或新增 `baijiahao`）须先经 Owner 签署 ADR 并修订主 Spec，不在 Wave 1/2 擅自改代码。

---

## 2. 问题清单、Spec 要求与验收标准（G7-01 ~ G7-14）

### Wave 1：核心代码漏洞、平台合规/时效台账、首发护栏与文档同步（已完成）

| 编号 | 问题与 Spec 要求 | 验收标准（AC） | 责任方 | 当前状态 | 证据 / 落点 |
| --- | --- | --- | --- | --- | --- |
| **G7-01** | `graphic_daily.target_shape()` 未支持 X Articles，导致长文被按短帖空串校验 | **AC-01**：X `brief.json + article.md` 与 `longform/<id>.json` 不触发 280 字截断，且正确拦截缺标题/空正文/缺内联图 | Coordinator | `DONE` | `scripts/graphic_daily.py`、`tests/test_graphic_audit_fixes.py` |
| **G7-02** | `copy_review._read_style_audit()` 未读取 X `longform/<id>.json`，泄漏字段逃逸 | **AC-02**：X Longform 含 `production_ready: false` 等内部字段时被 `INTERNAL_METADATA_LEAK` 阻断 | Coordinator | `DONE` | `scripts/copy_review.py`、`tests/test_graphic_audit_fixes.py` |
| **G7-03** | `x_deliver._deliver_article_draft()` dry-run 硬编码 gate，未真正调门禁 | **AC-03**：dry-run 实际调用 `delivery_gate.authorize_delivery()`，门禁拒绝时抛出 `DELIVERY_GATE_REFUSED` | Coordinator | `DONE` | `scripts/x_deliver.py`、`tests/test_graphic_audit_fixes.py` |
| **G7-04** | 平台规格缺合规与时效台账；公众号 `body_max_soft == body_max_hard == 20000` | **AC-04**：公众号 `body_max_soft=5000 < 20000`；7 平台全部具备 `rules_provenance` 与 `compliance`；`check_rule_freshness()` 对过期日期返回 `ok=False` | Coordinator | `DONE` | `config/platforms/graphic-platforms.yaml`、`src/contentops/platforms/graphic_specs.py` |
| **G7-05** | 缺少首发平台声明、分发顺序与失败人工降级 | **AC-05**：`graphic_daily` 支持 `distribution` 并对多平台未声明首发发 `FIRST_RELEASE_NOT_DECLARED` 警告；`batch_deliver` 按 `effective_release_order` 排序并在执行失败时输出 `manual_fallback` | Coordinator | `DONE` | `scripts/graphic_daily.py`、`scripts/batch_deliver.py` |
| **G7-06** | 缺少离线 7 通道预检与复盘诊断线索 | **AC-06**：`platform_delivery.py health` 离线返回 7 通道 `READY_LOCAL`/`MANUAL_FALLBACK` 与规则时效且 `live_login_verified=false`、零密钥泄露；`graphic_operations` 输出 `compliance` 与遵循 5 样本下限的 `diagnostics` | Coordinator | `DONE` | `src/contentops/platforms/channel_health.py`、`scripts/platform_delivery.py`、`scripts/graphic_operations.py` |
| **G7-07** | X Articles 代码与权威文档冲突；整改清单仍写扩展 `2.0.9` | **AC-07**：Spec、Platform Status（EN/ZH）、Dual-Line Matrix、Current State（EN/ZH）与整改清单口径统一，通过 `check_docs`、`check_i18n`、`check_doc_freshness`、`check_governance_ledger` | Coordinator | `DONE` | `docs/*.md`、`dev_check.py` 全绿 |

---

### Wave 2：自媒体一线运营护栏、图文实验与通道韧性增强（Claude Code + OpenCode 并行完成，已合并验收）

| 编号 | 问题与 Spec 要求 | 验收标准（AC） | 负责 Agent | 证据 / 提交 | 当前状态 |
| --- | --- | --- | --- | --- | --- |
| **G7-08** | **发布前合规前置审计**：将极限词/震惊党、站外导流/联系方式、AI 声明冲突（如头条 AI 稿不得声明原创）、图片 ALT 缺失固化为确定性审计 | **AC-08**：`platform_audit.audit_platform_compliance()` 离线返回结构化 `blockers`/`warnings`/`checklist`；接入 `copy_review.py`（单稿与 `--batch`）且不破坏既有单测 | **Claude Code (`claude`)** | `d061fac4` (`platform_audit.py`、`copy_review.py`、`test_graphic_compliance_seo_ops.py`) | `DONE` |
| **G7-09** | **搜索/关键词 SEO 就绪检查**：补齐“标题前 12–20 字核心词 + 首段 200 字关键词自然出现 + H2/H3 结构密度”的离线检查 | **AC-09**：`platform_audit.audit_search_readiness()` 支持自动提取与可选 `target_keywords`，输出可读性/搜索覆盖评分与缺失词提示，并接入 `copy_review.py` 审稿报告 | **Claude Code (`claude`)** | `d061fac4` (`platform_audit.py`、`copy_review.py`、`test_graphic_compliance_seo_ops.py`) | `DONE` |
| **G7-10** | **`ops_brief.py` 一屏运营控制台整合**：汇总 7 通道离线健康态、规则时效、首发声明提醒与按阶段归类的今日待办队列 | **AC-10**：`ops_brief.py` 的 JSON/Text/HTML 输出包含 `channel_health` 摘要与待办清单；零网络、零浏览器、零密钥打印；新增 `tests/test_graphic_compliance_seo_ops.py` 接入 CI 并全绿 | **Claude Code (`claude`)** | `d061fac4` (`ops_brief.py`、`test_graphic_compliance_seo_ops.py`、`ci.yml`) | `DONE` |
| **G7-11** | **图文标题/封面有界 A/B 实验**：扩展 `editorial_experiments.py` 覆盖 7 个图文平台与 `title`/`cover`/`hook`/`cta`/`posting_time` 变量 | **AC-11**：支持 `format="graphic"` 与 7 图文平台；保持 DNA 不可变、`minimum_valid_per_arm: 5`、`publish_authorized: false`；原有视频实验测试 `test_editorial_experiments.py` 100% 通过 | **OpenCode (`opencode`)** | `4c26d2e4` (`editorial_experiments.py`、`test_graphic_experiments_fallback.py`) | `DONE` |
| **G7-12** | **失败自动落盘人工降级卡片 + 头条交付回归固化**：批交付单平台失败时在目标项目下写出 `receipts/manual-fallback-<platform>.md`，并固化 `TOUTIAO-1024-DELIVERY.md` 关键坑点回归 | **AC-12**：`batch_deliver.py` 执行失败时自动写出只含 `project://` 逻辑路径与合规清单的降级 Markdown 卡片；回归测试覆盖头条外链编号、标题党阻断与单图封面校验 | **OpenCode (`opencode`)** | `4c26d2e4` (`batch_deliver.py`、`test_graphic_experiments_fallback.py`) | `DONE` |
| **G7-13** | **平台规则台账 CI 自检守护**：将 `rules_provenance` 时效与 `compliance` 完整性纳入 `platform_delivery.py self-test` | **AC-13**：`platform_delivery.py self-test` 新增 `platform_rules_fresh` 与 `platform_compliance_complete` 检查并全部通过；新增 `tests/test_graphic_experiments_fallback.py` 接入 CI 并全绿 | **OpenCode (`opencode`)** | `4c26d2e4` (`platform_delivery.py`、`test_graphic_experiments_fallback.py`、`ci.yml`) | `DONE` |

---

### Wave 3：Owner 决策与外部实机验收状态

| 编号 | 事项 | 验收标准（AC） | 责任方 | 当前状态 | 实测结论 / 下一步 |
| --- | --- | --- | --- | --- | --- |
| **G7-14-ADR** | 渠道矩阵扩张决策（小红书图文 / 百家号 / 知乎回答 / 微头条） | **AC-14D**：Owner 明确执行顺序并记录决策 | **Owner（决策）** | `DECIDED` | **Owner 2026-12-24 拍板：先完成方案 A**（收敛并打通当前 AI 技术品牌 7 平台全闭环），确认无误后再启动方案 B（起草 ADR 评估恢复小红书图文与新增百家号）。 |
| **G7-14-EXT1** | WeChatSync 桥接（扩展 `2.0.11`）连接与平台登录态只读核验 | **AC-14A**：CLI↔扩展握手正常、无 token 泄漏、核验 5 个桥接平台登录态 | **Owner + Coordinator** | `PARTIAL_VERIFIED` | **2026-12-24 只读实测**：扩展 `2.0.11` 握手 `OK`（`offline: false`）；`zhihu`、`csdn`、`toutiao`、`weibo` 均已登录（当前为 `X超玩·未来智能`）；**`x` 返回 `logged_in: false`**，如需实测 X Articles 草稿同步需先在 `.runtime/wechatsync-browser` 登录 `x.com`。 |
| **G7-14-EXT2** | 掘金独立 profile `.runtime/juejin-browser` 登录核验（WF-15） | **AC-14B**：独立 profile 已登录且不与 WeChatSync profile 冲突 | **Owner + Coordinator** | `VERIFIED` | **2026-12-24 只读实测通过**：`juejin_deliver.py --probe` 返回 `ok: true`（当前登录 `X超玩未来智能`，`has_codemirror: true`）。交付 1024 时需切换账号或使用独立 `--profile`。 |
| **G7-14-EXT3** | 双账号实账号闭环与脱敏回执沉淀（M1-C/D/E） | **AC-14C**：将未来智能已上线实帖 URL / 脱敏回执与 1024 新批次草稿回读、受控重放证据入库后，再按 Spec 升级注册表 | **Owner + Coordinator** | `IN_PROGRESS` | Owner 确认「未来智能」已完成首轮验收上线、「1024」新批次已完成 7 平台 `DRY_RUN_READY`；**注意**：执行 1024 实盘写草稿前需先把浏览器登录态从「未来智能」切换为「1024」，并补登 `x.com`；同时待把脱敏实账号回执与实帖 URL 登记沉淀后再升级 `config/registry/platforms.json`。 |

---

## 3. 总体验收门禁（Wave 1 + Wave 2 全部关闭条件）

1. `python scripts/dev_check.py` 全部 11 项 **PASS**。
2. `python scripts/platform_delivery.py self-test` 全部 **passed（0 blocked）**。
3. `python scripts/platform_delivery.py health` 正常输出 7 平台状态且 `rules_fresh: true`、`live_login_verified: false`。
4. 新增与受影响回归测试套件全部退出码 0，且所有 `tests/test_*.py` 均已登记在 `.github/workflows/ci.yml`：
   - `tests/test_graphic_audit_fixes.py`
   - `tests/test_graphic_compliance_seo_ops.py`
   - `tests/test_graphic_experiments_fallback.py`
   - `tests/test_x_article_sync.py`、`tests/test_batch_deliver.py`、`tests/test_unified_graphic_gates.py`
   - `tests/test_graphic_daily.py`、`tests/test_graphic_operations.py`、`tests/test_editorial_experiments.py`
   - `tests/test_delivery_gate.py`、`tests/test_copy_review_integrity.py`、`tests/test_doc_sync.py`

---

## 4. 实时进度日志

| 时间 | 阶段 | 执行方 | 进展与验证摘要 |
| --- | --- | --- | --- |
| 2026-12-24 18:36 | Wave 1 | Coordinator | 完成 G7-01 ~ G7-07 修复、文档同步与 `test_graphic_audit_fixes.py`；`dev_check.py` 11/11 PASS，`self-test` 27/27 PASS，`health` 7/7 `READY_LOCAL`。 |
| 2026-12-24 20:55 | Wave 2 启动 | Coordinator → Claude Code & OpenCode | 建立本 Spec 与验收标准文档，提交 Wave 1 基线（`f242680d`、`d4448b98`）并派发 Claude Code（`ctx_d3ef4a671b61`）与 OpenCode（`ctx_29c2c6e75851`）并行实施。 |
| 2026-12-24 21:03 | Wave 2 Track A | Claude Code (`claude`) | 完成 G7-08/09/10，commit `d061fac4` fast-forward 合并至主分支；`test_graphic_compliance_seo_ops.py` 17/17 OK。 |
| 2026-12-24 21:14 | Wave 2 Track B & 总验收 | OpenCode (`opencode`) + Coordinator | 完成 G7-11/12/13，cherry-pick 为 `4c26d2e4` 并解决 `.github/workflows/ci.yml` 邻行合并；全量回归（129+ 用例）与 `platform_delivery.py self-test` 29/29 PASS、`health` 7/7 `READY_LOCAL`、`ops_brief.py --json` 7/7 `OK`、`dev_check.py` 11/11 PASS。Wave 1 + Wave 2 全部工程项关闭，进入 Wave 3 Owner 交互收口。 |
| 2026-12-24 21:27 | Wave 3 核验与收口 | Owner + Coordinator | 记录 Owner 战略决策（先方案 A 后方案 B）；只读实测确认 `.runtime/juejin-browser` 已登录（`X超玩未来智能`，`ok: true`）、WeChatSync `2.0.11` 握手正常且知乎/CSDN/头条/微博均已登录（`X超玩·未来智能`）、`x` 尚未登录（`logged_in: false`）；清理两个已合并临时子 Worktree 并推送 PR #420。 |
