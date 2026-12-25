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

> 历史记录保留。2026-12-25 图文候选复核 X 官方规则后，以下历史 X bridge 登录/同步计划不再是可执行生产动作；当前须人工原生编辑，具体门禁见 §5.4。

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


---

## 5. 图文主体与辅助视觉内容专项复验（2026-12-25）

适用主线基线 `bf1a62f2`（#420 已合入）；#421、#422 均为尚未合入的独立候选，不改动其分支，不把候选通过认作主线通过。本节延续本 Spec 和 #251/#253/#295/#224，**不采用历史视频 A/B-roll 编号、不开第三条产线、不新增素材数据库/评分器**。

- A-roll 在图文中指读者问题、作者真实判断、证据与主要论证；并不指视频或配音。
- B-roll 在图文中指实际帮助理解主文的辅助视觉：真实截图/实测数据、准确的机制图/表格、必要的说明插图。封面与装饰不得虚充证据或正文配图数量，AI 生成图不得冒充真实实验或亲历。
- 工作流：真实选题 → 预研与 Grill Me → 具名确认 → 同源事实、按平台原生稿 → 在现有 brief.images / 素材权利记录内绑定图的语义和位置 → 真实本地排版 → 当前稿/实际素材/权利与成品的审批 → 依法授权交接或人工编辑器 → 人工公开发布和真实 URL → 同龄指标、问题/反馈、下一轮选题。历史已经批准的项目保留其历史身份，不能将其重用为当前已验版本；当前新流程采用本节门禁。
- 参考：[W3C Images Tutorial](https://www.w3.org/WAI/tutorials/images/) 和 [Complex images](https://www.w3.org/WAI/tutorials/images/complex/) 区分信息图、功能图、装饰图，复杂图应有文本等价说明；[CommonMark](https://spec.commonmark.org/0.31.2/) 区分代码字面量和实际图片；[markdown-it-py](https://github.com/executablebooks/markdown-it-py)（MIT，成熟 token/source map 工具，暂不引入额外解析依赖，安全地复用已有窄语法，无法可靠表达的类型明确阻断/人工处理）；[ZhihuSync](https://github.com/zhihu/ZhihuSync) 区分源稿和预览、发布。沿用已有 [图文配图策略](IMAGE-STRATEGY-AND-EXPERIMENT-LEDGER.zh-CN.md) 和 [运营计划](PLAN-AI-CONTENT-OPS.md)，不盲目复制上游模板，不强制生成图或新增付费能力。

### 5.1 发现的问题与验收

| 子项 | 实际缺口与要求 | 可独立验收条件 | 当前状态 |
| --- | --- | --- | --- |
| GV-01 | 主文内容先行和作者贡献 | 复用现有已签预研/Grill Me/文案门；不允许虚构作者判断、经验。X 短/长/Thread/Article 与其他平台原生结构各自保留 | 现有基础，真人使用待验 |
| GV-02 | 正文图语义及权利：图片库存与实际可见位置不一致，代码示例被算图，无生成回执的图可能跳过视觉验收 | 新流程实际可见本地图，明确用途、当前 SHA、权利、ALT、AI 来源；正文参考脚注/示例不能冒充真实图，真实截图须绑定事实文字与已有 evidence，说明/装饰不是实证；不自动获取外链。缺字段、错位置、变字节、删视觉回执都不得签成充分证据 | 已补工程；待最终复验 |
| GV-03 | 原生本地表现与离线批复核：HTML 投影将正文 Markdown 图片保留为字面字符串，未真正显示；普通批验收没有重新复核源和真实图片 | 实际运行受控离线 producer、打开成品；真实图与正文位置对应，代码示例原样保留；未声明素材拒绝或明确阻断，不带私有绝对路径；修改原图/权利/源不能复用旧当前交付 | 已补工程；待最终复验 |
| GV-04 | 同一稿件和辅助图的审批、授权与恢复 | 单/批审稿不能只核正文文本而忽略真实图及 rights，版本更改失效；继承 #253 权限、#254 决策及既有 draft_attempts；无权不写，未知不重发；旧候选 #421 等价改动单独评估，不重做 | 本轮新稿工程已补；历史候选待集成 |
| GV-05 | 七平台各自原生交接与质量 | X 短/图/Thread/长帖/Articles；知乎回答/文章/想法分别处理；公众号/知乎/CSDN/掘金/头条/微博真实成品按格式、原生桌面和手机验收，权限不足走人工；图文不含小红书，无真实平台动作不计 PUBLISHED | 真实账号/本人环节本轮 NOT_RUN |
| GV-06 | 发布与学习闭环 | 当前真实发布变体、URL、时间、授权，24h/72h/7d 同龄分层；反馈改变下一轮选题/写法，缺值未知；无真实数据不造运营结果 | 本轮 NOT_RUN / NEEDS_OWNER_ACTION |

**工程验证门**：优先使用当前真实图文入口上的本地渲染、源/成品核验和正反例；运行相关同一候选回归 + 必需 CI；记录精确 SHA。所有未能验证的角色、素材、真实平台、自然语言宿主与运营任务明确标记，不降低原先 G001–G100/30 场景/真实验收目标；本节只处理已证实的工程缺口，已找回原始 V2.0 需求，未逐条验证的部分不标通过。本次禁止登录、真实草稿上传、公开发布、付费、私有数据进入 Git，不因 #420 合入视为任何自动化授权。

### 5.2 候选实现、使用约定与证据边界

**权威入口和链路**：沿用项目 `brief.json` → `graphic_daily` / `copy_review` → 七平台 native producer → 本地真实成品回执 → `graphic_daily handoff-review` → `graphic_operations`。素材生成、导入、权利文件和原有 `graphic_image review` 不另起台账。新 brief 带 `visual_evidence_required: true`；新日计划不能省去该门禁。旧稿继续读取历史记录，不反向伪造审批。图文的纯文字原生稿不强行插入装饰图；共享母稿包旧有强制图片规则已在第二批按内容类型和目标封面规则收敛（见 §5.4）。

| 当前新稿字段（已有 brief） | 约定 |
| --- | --- |
| `images[]` | 每张真实正文图记录 `asset_id,path,role,origin,alt,sha256,aigc,rights,placement_anchor`；角色为 evidence、data、diagram、support、illustration、decoration、share_card 等，按语义按需用图。不将未使用库存、外链或只在代码示例出现的 Markdown 图算作正文已审核配图。 |
| `cover_evidence` | 与实际 `cover` 同文件；同样核对身份、真实字节、权利并人工视觉审核，但不填补正文位置数量。X 原生帖只核真实附件，不强造封面。 |
| `evidence / data` | 真实来源、现有证据映射中的 `claim_ref/source_ref` 和近邻的 `placement_anchor`；原生 X 的结构化证据按现有 FactLedger 绑定。生成图不得冒充实验/截图；不能因删除生成回执转成“原创证据图”。 |
| 图像来源、版权和审核 | 每张当前图通过原有 `graphic_image review` 签实际字节及现有 rights review 的 digest；修改图、角色、权利证明或渲染文件应使相关当前签批失效。审核 CLI 不等于 Owner 已批准。 |

当前安全渲染只处理可确定的本地 Markdown 图；复杂 reference-style、裸 HTML 或无法投影的混排拒绝正式交付并提示改为受支持写法。公众号、头条、微博原有共享文章 HTML 的图按声明位置输出实际图片，不再把 Markdown 图片语法当正文。微博日常仍可用原生微博短观点、摘要+配图，不强制新建长文。远端图不下载；合法来源先按现有导入权利流程人工核实。历史移动项目可读旧回执，但旧回执不可直接通过当前交接验收。

**进一步一手依据**： [X Articles 创作](https://help.x.com/en/using-x/articles)、[X 图片替代文本](https://help.x.com/en/using-x/write-image-descriptions)、[知乎科技创作者指南](https://event.zhihu.com/tech-creator-guide/)、[知乎知识计划](https://www.zhihu.com/knowledge-plan/manual)、[CSDN 实战活动](https://blog.csdn.net/blogdevteam/article/details/172163178)、[掘金推荐规则](https://juejin.cn/post/7049199895575527437/)、[今日头条发文手册](https://baike.toutiao.com/detail/211/212/214?enter_from=left_navigation)、[微博社区公约](https://service.account.weibo.com/h5/roles/gongyue)。对真实有效解释和专业证据优先，不将活动推荐写法作为平台硬规则。X [automation rules](https://help.x.com/en/rules-and-policies/x-automation) 限制非 API 自动操作；#420 的浏览器扩展与本地回读并不证明平台政策已许可当前账号使用。实盘桥接已在第二批实际失败即关，仅本地准备或人工原生编辑器；另验正式接口授权/费用。微信官方开发文档本轮不可读，不能据第三方摘要升级平台能力。

### 5.3 原始 V2.0 验收追溯

本次已复核用户原始《ContentOps 自媒体图文工作流——完整需求与验收标准 V2.0》（G001–G100、S01–S30、L1–L5、七平台×5真实验收格）。以下为本专项覆盖范围，并非重编号或整份验收判为通过。

| 原编号 | 本轮范围与状态 |
| --- | --- |
| G001–G016 | 两条主线、七平台职责不扩大；旧文档/注册条目、多个入口和固定×2账号的架构遗留仍须结合 #421/#422 对抗核验；宿主自然语言盲测 S26 NOT_RUN，禁止未经授权使用 Codex。 |
| G017–G040 | 沿既有 research、Grill Me、Bundle/current copy 审批；作者真实论证与实际真实创作、差异化改稿仍需本人。 |
| G041–G044 | 生图供应商/宿主/人工真实调用 NOT_RUN，不增加扣费。 |
| G045–G050 | 复用现有账本/附件/素材；当前可见图权利、角色、位置、ALT、AIGC、图片 bytes 和图版本失效已补工程。独立原生纯文 X 正例，第二批补齐明确空图的本地母稿以及X形式适配；现有需封面目标的正式交付待真实成品裁切和原生验证。 |
| G051–G058 | 离线 HTML 实际文件和有效图样本为 L2/L3 工程验收，不等于精美排版、真实手机端和本人视觉验收；Easel 真实运行时/既有视觉工作流不在本专项重做。 |
| G059–G068 | 保持七平台原生路由、历史短文能力、当前 native XML/HTML/Markdown 传递字段；平台实际内容类型和限制依原生实测，允许不适合平台跳过，不把两账号×七固定全投当首轮运营。 |
| G069–G075 | 复验 existing approval；当前带图稿语义指纹失效和独立成品图签证已补，人工同意不代造。历史候选 #421 的旧项目交接、旧批次审批、重复低层入口问题仍须整合或等价证据。 |
| G076–G084 | 当前离线成品验据复查，实际 HTML 图文件可读；真实账号/草稿、未知网络结果恢复等仍需已授权真实环境；仅入口代码/退出码不计成品。 |
| G085–G096 | 不造真实经验、URL、指标或商业需求；7/24h/72h/7d 实际指标、反馈与成本未在本轮取得，S27–29 NOT_RUN。 |
| G097–G100 | 无实际供应商费用或账号状态外传；精确候选的同版本回归见下一节；全量仓库与真实接受、一次七平台和另外两篇稳定生产仍未达到。 |

S13/S16/S20 本轮补当前可见图、版本和版权的离线正反例；S14 仅独立纯文 X 已证，S15/S24/S25 真机原生编辑器、S26 三宿主、S27–29 运营、S30 全量视频和 X 最终回归未齐。G100 对应真实 35 格本轮没有独立取得任何一格真实运营证据，不能用合成彩块、测试程序或 CLI 码计入。当前 L1 需求已核、L2 局部已实现、L3 指定离线路径有真实文件证据；L4/L5 待本人实际操作。

### 5.4 2026-12-25 第二批：真实合规通路与不强制生图

| 事项 | 已实现的核验点 | 验收边界 |
| --- | --- | --- |
| GV-07 / G059、G066、G077、G079、G082–084：X 非 API 网页自动化 | [X 官方自动化规则](https://help.x.com/en/rules-and-policies/x-automation) 约束已落实为 `X_NON_API_AUTOMATION_BLOCKED`。`delivery_gate`、`x_article_sync`、低层 `wcs_bridge.run_cli/preupload_images`、JS 上传辅助程序和 `draft_attempts.submit_draft_once` 在真实浏览器/凭据/传图/持久预留前拒绝；通用登录与诊断不探测 X。旧 #420 传输代码和历史记录保留，不当作当前交付授权 | 仅支持普通 `x_deliver --execute` 本地人工包；批次所有 X 原生格式进 Stage 2，零 X 桥接。历史 `--sync-article-draft --execute` / `x_longform --sync-draft` 返回失败。已经取得或结果未知的旧外部回执不能被新回执覆盖或认作当前成品；历史 `x-article-sync.md` 可能是干跑也可能是中断提交，即使没有回执也不猜测不存在草稿。可继续本地干跑，但当前正式手工交接须本人核验旧草稿。对外部工具自行运行不作全系统安全承诺。 |
| 原生 X 文章/长帖 | 复用 `x_longform --package` 的原生结构与可移植 ZIP，并用唯一 `x_deliver` 生成实际 Article/Longer Post 本地稿件和人工交接卡；修复旧 Article Markdown 漏掉 `body.sections[].paragraphs`；媒体保留章节归属、ALT、实际相对路径，拒绝未审远程图，不改代码示例；形成同版当前成品回执 | 本地稿/ZIP 可读不代表真实原生编辑器或账号资格；仅作者确认后人工公开，未实际发帖。官方 [Articles API](https://docs.x.com/xdks/typescript/reference/clients/articles) 的草稿/发布端点为后续授权候选，当前不实现、不调用、不推断费用与资格。 |
| GV-08 / G045、G046、G050、G073–G076：纯文字母稿 | `graphic-input.json` 显式 `images: []`，无实际图片引用或正文伪称有图，可构建真实本地母稿/预览，QC 记录 `TEXT_ONLY`；X 无图适合的原生目标可以完成本地正式门禁。拒绝缺少素材清单、未声明图、正文“见图”事实不符、无法可靠解析的图片语法、非静态/损坏图与当前版权不符 | 六站当前的共享文章配置 `needs_cover` 是**本仓项目规则**，不是外部平台一律必须有封面的官方硬限制。在这些现有目标的正式生产/交付阶段严格检查实际选中封面，缺失记录 `COVER_REQUIRED`；纯文字母稿仍可准备审阅，不为库存或装饰强制生图，不生成空封面伪通过。不额外要求必要封面之外的无意义正文图片；后续具体平台原生短格式可另按官方与实测校准。 |
| GV-09 / G071、G074：公用文案审批 | 现 `copy_review._graphic_source_assets` 在通用图文源存在时把实际选择图的 SHA、具名 rights review 文件 SHA 与非默认正文源版本绑定原 copy fingerprint。实际变更后已批准内容标 STALE，需要本人重审；旧离线批同样不能通过，VIDEO 无图文输入保留原指纹 | 已有含图稿在此次契约增强后可能需重审，不批量盖新章；原生图文与视频规则分别保留。 |

上述仍是本地 L2/L3 证据；真实本人图文、七平台×5实盘验收、三个宿主独立盲测与实际运营指标仍不是 PASS。#421/#422 的历史路径/架构和现有 `graphic_studio.status` 在下节收敛；历史 #421/#422 仍需要独立比较、同头验证，不将未合候选算入主线。对应 #253 权限、#295 跨题材与 #251 总任务树。

### 5.5 2026-12-25 第三批：唯一批次权威与当前只读状态

| 项 | 实际整改和验证条件 | 状态边界 |
| --- | --- | --- |
| GV-10 / G009、G071、G074、G076–G084 | 原 `batch_deliver --root --execute` 可直达非 X 六站且没有当前日清单、具名账号确认及审稿。旧 root 仅保留本地预演；X 本地人工包例外。非 X 正式批必须用 `--manifest`（唯一真实 `projects/_local/.../daily-manifest.json`），单活跃账号、逐目标精准 handle、具名 `--confirmed-by`、现有作者预研/Grill Me/文案和写作上下文/素材批准；禁止竞争嵌套清单。进入桥及执行之前重新核指纹。未提供真实平台许可时只能离线准备。 | 实际 CSDN native 本地写入、可打开 HTML 与同版 visual binding 的正反例；真实草稿传输/账号/费用未启用。旧低层直接脚本的兼容正式入口不是本节修补后的批入口，仍需逐个审核权限边界，不能说全仓所有直达写入口均已统一。 |
| GV-11 / G076–G084 | Batch 不再将 CLI 退出码 0、缺实际成品或旧预演视为成功；非 X 仅依同版原生 DRAFT_READBACK+locator，X 依实际 MANUAL_PACKAGE。检查当前渲染文件 SHA，只能复用同批、同授权、同版真实回执；已有/未知送单保留且不再提交，旧 batch 报告原字节归档。单 checkout 批预演/execute 锁，异常中断须对账，不自动抢占；无当前批准不发人工交付卡。 | 合成发送、回读、失败都只测试控制流；已有未知操作不得以测试结果为由重投。现有低层 attempt 对账保留，不造第二套业务台账、不自动登录或发布。 |
| GV-12 / G009、G017、G073–076 | 原 Studio 只看文件名、批准字符串和硬编码两平台，不能看到现嵌套离线批。现在 `graphic_studio status` 只读实际当前 Bundle / 具名 copy / 共享源与 Grill Me、真实 package 重新计算、已有工作流依赖和投影、selected platform、current offline batch / native receipts；历史或漂移拒绝，native 项目沿 `graphic_daily.plan` / `graphic_operations.target_workflow`，未知状态给对账而非重新建项目。 | 只返回一个下一步、不运行它；Markdown 预览文字存在不等于桌面/手机视觉验收。旧历史报告、ops_brief 兼容视图和 #421/#422 未合入能力仍须核对；本轮未合并其它候选。 |
| GV-13 / G059、G065、G068 | 日计划实际读取 X native Article 每节 paragraphs 和 Longer Post parts，区别标题完整文章与无标题长帖。不按短帖 280 字错误截断，原 X 原生 validator 负责其完整格式门。 | 本地样本、非真实编辑器。 |

本批测试包括实际本地 CSDN native CLI 预演且核实际 HTML/当前内容指纹、测试替身回读有/无、错/遗漏/重复账号、未具名、审批变化、嵌套清单、批互斥、同版结果复用和失败降级；Studio 真实 CLI 普通和共享目标、已签旧投影漂移、陌生回执、native 日清单，实际文件开读且只读前后项目字节相同。继续维持本地 L2/L3 局部证据而非 L4/L5；35 个真实运营验收格没有独立取得新证据。规则参考 [X 官方自动化规则](https://help.x.com/en/rules-and-policies/x-automation)、前节已核的其他平台官方帮助和现有 [平台交付合规 SPEC](SPEC-PLATFORM-DELIVERY-AUTOMATION.md)。不因技术适配器存在宣称账号授权、不登录/上传、未公开发布、未扣费。下一批优先排查所有低层正式旁路、账户唯一启用规则与 #421/#422 尚未整合的交接/运营同版问题，再推进本人愿意发布的真实作品。

### 5.6 第四批：实际外写唯一权威与成品独立具名审核（2026-12-25）

| 事项 | 当前实际整改 | 验收边界 |
| --- | --- | --- |
| GV-14 / G009、G071、G074、G076–084 | 六个非 X 原生 CLI direct execute（包括微博两种命令及公开 cmd_publish）在内容、凭证、素材生成和 provider 前拒绝。原生脚本直接本地预演；正式草稿仅从现有 daily manifest batch。 | 不自动登录、上传、付费或发布，不能把技术通道或人工确认账号说成平台许可。X 仍仅本地人工包。 |
| GV-15 / G071、G073–076 | 唯一实际 graphic_daily formal authority + 现有 delivery_gate 进程范围及 checkout mutex。独立具名 handoff-review 绑定真实 LOCAL_PREVIEW 的账号/平台/content ID/receipt SHA、当前 semantic/rendition bytes；同时核当前预研、Grill、写作上下文及实际素材权利。正式批消费现有已审真实预览，不在阶段1覆盖；旧版须重审。 | 当前 native canonical article.md 必须与实际 producer 一致；generic 母稿可有自己有效源。正式资产严禁 regen。真实微信 article.json/HTML、知乎同步 HTML 也纳入当前绑定。 |
| GV-16 / G076–084 | WCS正文、真实标题/封面/选中图、仅已授权图的CDN派生、attempt生产包装及掘金直接writer 检查同一当前范围；独立 Node upload 和微信 publish CLI 拒绝。微信保留内部 SDK 请求超时、原子 attempt、回读。掘金只读探测不打开新draft editor。 | 真实通道仍需本人核许可；旧/未知草稿保留并对账，不自动重试/公开。 |

工程实际验收：CSDN、知乎、掘金、头条、微博的当前自制工程样本实际核本地原生成品、文件 SHA、具名预览。公众号本云缺 pinned HTML validator/preview wrapper，实际 HTML 和 article.json 存在但 PREVIEW_ONLY，正式具名交接拒绝。CSDN 真本地 native producer、实际 CDN 派生控制流及持久尝试贯通，上传和平台回读均为明确的测试替身。真实账号、原生编辑器、用户审美和原创观点审核、实际作品/发布/指标仍未验，0/35；不扩视频或小红书、不另建台账、#421/#422 余下有效能力继续择优吸收。


### 5.7 2026-12-25 第五批：实名选中目标、实物/发布/指标/复盘的同一运营投影

**基线**：同一 Draft #424 上一版 `d5419818`；#421、#422 的有效思想逐项吸收，不整体合并、改远端候选或删除历史。用户 V2.0 G001–G100 原编号及真实 35 格不变。

| 缺口 / 基线 | 最小实现、验收标准 | 边界 |
|---|---|---|
| GV-19 / G001、G009、G017、G062–066 | 7 个图文平台共用一个 `GRAPHIC_TEXT` 规格，X 保留原生格式。现有注册表证据不升级；3 个交付规格专有平台可 route 本地入口及正式批而非冒称已集成。显式 `template --target platform:account` 可选子集，略过目标不读/建、批命令拒未选平台。历史十四格可读兼容；单账号不因自己角度相同被拦。 | 真实账号和权限 Owner 核。头条官方[账号类型](https://baike.toutiao.com/detail/204/205/0?enter_from=left_navigation) 单身份证最多一普通个人号；两品牌不等于已注册双个人账号。X 历史兼容别名非第三账号。 |
| GV-20 / G073–076 | `handoff-review` 与 `graphic_operations` 使用同一当前 receipt_kind/visual_binding、目标/平台/账号/实际 handle、稿件和真实 rendition SHA；旧未绑定、失败、错版和未知结果不能具名签当前交接，文案批签不替代实物审版；LOCAL_PREVIEW 不等于 DRAFT_READBACK。 | PREVIEW_ONLY 仍不是 formal 草稿。用户本地实际眼审和平台回读待做。 |
| GV-21 / G077–080 | 真人公开后沿既有 `publish_backfill.py --record` 或 X 原生 `x_post/x_longform --mark-published` 回填，日清单匹配独立签字的实际 rendition、目标/真实 handle、URL、具名确认与版本；保留旧无绑定历史。X 独立原生工作区继续使用既有当前 native package/实际文件，不建虚假日清单；X Article/Longer Post 的人工 URL 不假冒验证。 | 真人报告/本地回执不是机器验证；实际原生发布、编辑器、账号权限无实测。知乎[官方创作指南示例](https://www.zhihu.com/pin/special/1529873974746341376) 使用原生 pin URL；只支持 URL 回填规则，不宣称回答/想法正式交付能力。 |
| GV-22 / G081–090 | 复用私有原 CSV、`editorial_lifecycle` 与 `graphic_operations`，14格旧可回看，仅当前实际选中目标；签批绑定 current publication、真实同龄 24h/72h/7d 观察行的内容摘要、定义/来源/缺失原因，指标100→10000 即使状态同样存在亦撤回旧签；空窗不凭状态名批准。微博阅读数不冒称 impressions；反馈区分已知 URL 与未链接候选，非实际商业成交。 | 不自动获取指标，不从阅读数推导商业意向或归因；真实学习改变文案和持续效果尚未验证。 |
| GV-23 / G091–095 | `ops_brief` 复用实际 Studio 下一步（非文件名/状态字符串），原生 X 工作区要求先选明内容ID而不猜、不造Bundle；共享/原生已有真实当前 producer 继续用现有入口。 | 未启动真实三宿主；不会自动执行建议下一步。 |

**定向验收**：`test_graphic_publication_chain.py` 使用真实本地 producer 成品与具名合成测试，执行当前 CLI 拒错稿/旧回执、实际发布声明的版本约束、同龄数据修改、未授权/未选择目标、X 独立 native package 字节漂移；有关 legacy 全矩阵及 registry、Studio、现有 X/发布回填仍需通过回归。测试 URL/作者/数据为明确合成输入，不能计入 L4/L5 或真实 35 格。真实七平台、实际独立母稿质量、原生编辑器、三宿主、真实人审发布、成本与运营反馈继续待验。


### 5.8 2026-12-25 第六批：由真实题材检验选题、主论证和图文证据

**基线**：同一 #424 上一版 `9bec1218`。A-roll/B-roll 在本专项仅指可独立成立的原创主论证和与其实际相邻的解释图/实验图表/真实证据，不引入视频音轨、镜头或第三产线。

| 缺口 / 原需求 | 实际最小整改与可复验标准 | 证据边界 |
|---|---|---|
| GV-24 / G005、G009、G016、G020–025 | 双产线账号在自然启动时旧路由隐式选视频。现 `content_route.py start --mode topic --pipeline GRAPHIC_TEXT` 及热点 plan-only 明确选择图文，复用既有 `TEXT_ARTICLE` 下游格式，选择跟随 run/恢复，与账号许可不一致拒绝；原视频默认兼容，无新增生产引擎。实际已选 Attention 题材经公开证据计划生成当前待批准图文 brief，原有 pre-copy intent 合法绑定。 | 真实三宿主尚未盲测。没有人为填充批准、授权或伪造本人观点。 |
| GV-25 / G009、G025–036、G073 | 原 native Studio 在有效 brief、尚无正文时误报需要修 brief；当前保留缺正文门、向作者显示正确预研/Grill Me/写作上下文/稿件/资产待办。在 CP1252 环境 actual graphic_package 中文标题输出采用既有 console_io。 | Attention 实际 pre-copy 核对 `AWAITING_APPROVAL`（三个公开来源，无缺项）；Creator Grill 0/5 回答 `INCOMPLETE`；write-copy 退出 4，无正式母稿。Git 实际 init/check 也阻于本人研究及答复。研究样张未进入正式项目稿件。 |
| GV-26 / G046–050、G057–060、G065–066 | 真实 Attention 图中 ALT 含 Q=[1,2] 和结果向量时旧选择器漏两图，原生 CSDN/公众号裸 Markdown 且公众号缺 ALT。复用已存在的共享可见图片解析、规范化 ALT 和代码片段排除；支持有界平衡/转义方括号，复杂不支持语法由严格当前素材门拒绝。真实母稿三图计入，未登记图不放行。各原生适配调用同一 selector；不把初始库存替代正文图。 | 不新增通用 Markdown 引擎，不绕过 rights/签字或将示意图当实测模型证据。 |
| GV-27 / G058–066 | 原本手机真实 emulation CSDN/知乎/掘金布局 980px 导致缩小；掘金引用裸 Markdown 且溢屏、微博双栏溢屏，X 无 viewport。七平台原生本地 renderer 调整 viewport、窄屏留白、局部代码滚动、微博响应式列、链接安全渲染；未知 AI 状态预览明确待作者核对，正式门仍拒。 | 真实浏览器为本地文件、外网请求已禁止，不等于各平台原生编辑器/实际账号。公众号为现有片段包装，云缺实际 pinned validator。 |

**两篇不同内容实证（私人审阅包，不往仓库提交未获同意的作者资料）**：

- Attention：实际构造 Q=[1,2]，三个 Key 和 Value，由 Python 标准库 + NumPy 2.3.5 交叉复算一行，独立 Decimal 核实；权重约 [0.140029,0.283995,0.575975]，输出 [1.867955,1.143966]。只换 V3 改第一分量至 0.140029，因果 mask 首行仅第一项；不外推训练权重、真实模型解释或性能，未运行 PyTorch。原创三张机制/反例图、两种封面和英文 X 原图。七站不是同文搬运，分别检验复算教程、问题研究、工程排查、长文机制、大众解释、短观点和英文 Thread。其中知乎未确认真实提问，微博实际 validator 仍有 EVIDENCE_MISSING，37/100 不是正式质量合格；三帖 X weighted 180/169/234 均≤280。
- Git：Git 2.56.1 实际三方合并，原 base/ours/theirs 为 30/60/10，同一行冲突 UU（exit 1），演示选择45后两父提交；独立反例两分支测试分别通过、ort 合并成功，但合并候选 15<20 断言退出1。研究中保留真实脱敏命令输出、可重放脚本、原创证据图，CSDN/掘金/知乎三种本地 renderer。不得冒认个人实测经历、真实知乎问题或真人发布。
- 独立 Chrome 152 实跑 Attention 七站各真手机390×844、有触摸和 mobile viewport、桌面1280×900 共14页；全部加载，innerWidth=scrollWidth=目标 width、零整页溢出、零外网请求；按X/微博/头条/公众号/CSDN/知乎/掘金为1/3/3/4/4/4/3图，两端44次图片实际加载且ALT非空，文件SHA未变。本地 Git三站另实测移动版 scale1、正文16px、图358px、各2个官方链接。头条来源文本及公众号脚注、X 原生复制文本不得冒称平台超链接验证。阅读样张及源图可人工复核，未取得用户本人质量认可。

一手资料与创作实践（仅引用机制、事实及可核查规则，原创图不复制第三方非商用素材）：[Attention原论文](https://arxiv.org/abs/1706.03762)、[PyTorch SDPA](https://docs.pytorch.org/docs/stable/generated/torch.nn.functional.scaled_dot_product_attention.html)、[Attention权重解释边界](https://arxiv.org/abs/1902.10186)、[Pro Git合并](https://git-scm.com/book/en/v2/Git-Branching-Basic-Branching-and-Merging.html)、[Git merge-base](https://git-scm.com/docs/git-merge-base)、[3Blue1Brown原创教学实践](https://www.3blue1brown.com/lessons/attention/)、[CommonMark](https://spec.commonmark.org/0.31.2/)、[W3C重排](https://www.w3.org/WAI/WCAG22/Understanding/reflow)、[W3C图像用途](https://www.w3.org/WAI/tutorials/images/)、[X原生文章](https://help.x.com/en/using-x/articles)、[X图像说明](https://help.x.com/en/using-x/write-image-descriptions)、[知乎科技创作者](https://event.zhihu.com/tech-creator-guide/)、[CSDN官方实战征文](https://blog.csdn.net/blogdevteam/article/details/172163178)、[掘金推荐规则](https://juejin.cn/post/7049199895575527437/)、[头条创作规范](https://baike.toutiao.com/detail/211/212/570)、[微博长文入口](https://kefu.weibo.com/faqdetail?id=20850)。平台活动偏好不作为通用硬门，个人账号写权、费用及当期权益未经核实不调用。

**完成深度**：新增局部 L2/L3 离线真实验与设计样张，真实 G001–G100/S01–S30/L1–L5 的完整验收标准不变；不得成为 L4/L5 或占用真实35格（当前仍0/35）。工程确定性部分已可继续本人审版本，在无法取得本人原创观点、素材权利、正式作品审美、人审和真实平台权限前，应暂停无端扩张或重复新建研究稿，等待作者逐项确认后从同一入口继续真实成品与24h/72h/7d运营、实际费用和反馈学习。

**同一候选本地回归**：定向 pytest 163 passed、21 subtests passed、72 deselected（182.25秒，无失败）；路由只选择离线显式图文用例，未运行需热点网络的历史套件。七站测试使用真实本地渲染、实际项目入口及明确合成拒绝案例，不接真实平台。
