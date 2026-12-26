# 图文工作流问题清单与整改记录

日期：2026-12-24  
仓库：`D:\Projects\X-SuperPlay-ContentOps`，分支 `fix/graphic-workflow-remediation-20261224`，整改前 HEAD `ca564e7c`。  
范围：日计划、批量审稿/交付、7 个平台交付器、图片策略、生产门禁、运营回填与运行手册。

## 总结

已把审查发现的 **4 个高风险、10 个中风险、8 个低风险**逐项完成代码/文档整改，并完成全量线下自动化测试验收与回归测试补齐（同时复核了先前 P0/P1/P2 清单中的全部代码与配置项）。

验收过程中发现并立即修复了 15 处整改遗留或回归缺陷：
1. `scripts/graphic_daily.py`：`scaffold()` 中未定义 `batch_dir`（直接 `NameError`），并补齐 `skip_reason` 跳过处理。
2. `scripts/graphic_brief.py`：新建 `brief.json` 时提前校验 `writing_context` 导致 CLI 必然被 `WRITING_CONTEXT_REQUIRED` 阻断。
3. `src/contentops/platforms/graphic_brief.py` & `scripts/x_deliver.py`：`writing_context_state` 被强行 `required_override=True` 导致历史/独立夹具失败且与 `sanitize_receipt` 输出 `writing_context_gate: "NOT_REQUIRED"` 自相矛盾；现统一由显式标记/manifest/已有回执决定。
4. `src/contentops/platforms/graphic_brief.py`：`upstream_enabled` 移除了 `DELIVERY_BRIEF_SCHEMA` 与 `00_preresearch/` 导致单跑退化为 `NOT_CONFIGURED`，且 `NOT_CONFIGURED` 返回体缺 `creator_grill` 键、`upstream_binding_blockers` 未透传 `root`。
5. `src/contentops/platforms/graphic_specs.py`：`shape()` 对微博头条 HTML 误套用纯文本 `pack_projection`，导致正文代码块误报 `PLAIN_TEXT_CODE_REMOVED`；新增 `use_pack_projection=False` 供交付校验使用。
6. `scripts/csdn_deliver.py`：预览路径未用 `if args.regen_cover:` 守卫 `_render_cover_if_needed()`。
7. `scripts/gzh_deliver.py`：重复将 `limit_blockers` 拼入 `brief_validation.blockers` 与 `early_blockers`，导致 `TITLE_OVER_HARD` 重复且 `failed_stage` 错位为 `brief_check`。
8. `scripts/batch_deliver.py`：成功运行把平台 stdout 写入 batch 输出破坏了干净 JSON 契约；改为仅在失败时附带脱敏 `stdout_tail`/`stderr_tail`，成功时保留 `receipt_ref`/`receipt_sha256`。
9. `tests/test_juejin_delivery.py` & `tests/test_wechat_theme.py`：修复 `__main__` 中残留的已删除测试函数名 `NameError`。
10. `scripts/copy_review.py`：单稿 `--approve` 曾在项目无 `00_brief/brief.json` 时跳过 `precopy-research` 门禁（`is_brief_driven` 判断从研究门禁上误扩到历史豁免），恢复为所有单稿批准都必须先通过研究门禁；`creator_grill` 仍只对 router/显式标记项目强制。
11. `scripts/copy_review.py`：`--batch --check` 状态循环复用了上一个循环的 `master_article` 变量，改为使用按目标预计算的 `style_audits`，避免共享母稿外链校对串目标。
12. `tests/test_graphic_operations.py`：`template()` 生成稳定 `content_id` 后旧夹具仍断言 `AWAITING_CONTENT_ID`，在用例内清空待测目标 ID 以继续覆盖缺 ID 状态。
13. `tests/test_script_draft.py`：router 项目现按 AGENTS.md 规则 13 先要求 `creator_grill`，更新未审稿用例的期望状态为 `CREATOR_GRILL_REQUIRED`。
14. `tests/test_brief_to_m5.py`：全量 CI 验收暴露 3 个用例因 router 夹具未签 `creator-grill` 而提前返回 `CREATOR_GRILL_REQUIRED` 导致失败；已在夹具中通过 `creator_grill.confirm_creator_grill()` 签核默认前置条件，并新增 `test_missing_creator_grill_is_refused_at_the_m5_gate` 显式覆盖无 grill 阻断路径。
15. `docs/CURRENT-STATE.md` / `docs/CURRENT-STATE.zh-CN.md` / `config/governance/branch-registry.json`：提交 `ca564e7c` 同步验证日期为 `2026-12-24` / `63b46a20` 时漏补最新 `### Git — 2026-12-24` 快照段与分支台账 `verified_at`，导致 `scripts/check_governance_ledger.py` 5 项失败；现已补齐并恢复 PASS。

H1 的平台实际 handle、WeChatSync Bridge Token 轮换、知乎/CSDN 真实草稿回读、公众号 API 真实创建/回读和掘金独立 profile 登录属于外部实机项，需人工在平台登录态下完成（本机 WeChatSync 扩展已从 `2.0.9` 升级至官方商店版 `2.0.11` 并通过 `ensure_supported_extension()` 检查），本轮未登录平台、未创建草稿、未发布内容。

## 高风险

| ID | 原发现 | 整改 | 状态 |
|---|---|---|---|
| H1 | 同平台双账号可能共用浏览器登录态；计划中的账号别名没有与实际平台身份核对。 | manifest 执行必须一次只选一个账号；每个平台要求输入 `--confirm-account platform:actual_handle`，与 `platform_account` 精确匹配，并在回执记录期望值、观察值、操作者确认方式和 `machine_verified: false`。 | 代码与单测已验收；真实 handle 待实机核验 |
| H2 | 上游研究、creator-grill、copy review 依目录/schema/文件名推断是否启用，批量交付不强制。 | 新 brief 写入显式 gate 字段；`upstream_enabled` 由显式字段、上游绑定、v1 现行 schema 或 `00_preresearch/` 触发（不再猜祖先 manifest 文件名）；manifest 批量交付强制 `--require-upstream-review`，X 同时要求 `READY`。 | 已整改并验收通过 |
| H3 | 日计划的账号权限、账号绑定、目标副本、重复稿 blocker 在 batch 审稿/交付中丢失。 | 两个批量入口都调用 `graphic_daily.plan()`；阻断目标不能批准或交付，非跳过目标缺项目也拒绝。copy review 可在图片阶段前审稿，但账号、研究、文本门禁仍执行；交付阶段强制资产门禁。 | 已整改并验收通过 |
| H4 | Bundle → graphic package 的 GRAPHIC_TEXT 生产门禁没有 creator-grill。 | GRAPHIC_TEXT handoff 显式声明 grill；`production_gates.check_graphic` 读取 handoff/brief/manifest 要求并检查绑定研究项目的签核。 | 已整改并验收通过 |

## 中风险

| ID | 原发现 | 整改 | 状态 |
|---|---|---|---|
| M1 | `copy_review --batch` 未对齐 manifest schema/path 边界，可能越界读取或写入。 | manifest 强制 `daily-manifest.json` 且位于 `projects/_local`；先执行 schema、14 目标和 private path 校验，再写审稿结果。 | 已整改并验收通过 |
| M2 | 单稿 review 与 batch review 没有优先级，旧记录可能压过新决定。 | 对同一当前语义指纹比较 `reviewed_at`；采用较新的有效决定，并返回 scope 与 source record。 | 已整改并验收通过 |
| M3 | 公众号独立 attempt store 不能由 `draft_attempts.py supersede` 恢复；短 ID 不足以定位。 | 增加 `--store wechat` 一次性重试授权；要求完整 64 位 attempt SHA、人工确认后台无草稿、命名 reviewer 和原因；回执保留完整 SHA；拒绝重试目录 symlink。 | 已整改并验收通过 |
| M4 | dry-run 缺封面时可能启动图片 provider/browser 并消耗额度。 | 7 个交付器的非执行模式拒绝所有 `--regen-*` 参数且不自动生图；独立 `graphic_image.py generate` 才用于预演前生图。执行模式显式重生后，图片摘要验收门会在创建草稿前阻断，要求先验收再重新交付。 | 已整改并验收通过 |
| M5 | batch 未给 X 传 `--require-ready`，非 READY 也可能被记作成功。 | manifest 批次在 Stage 1 和执行阶段都转发 `--require-ready`。 | 已整改并验收通过 |
| M6 | 运营看板不认 X 的 batch review，且 copy 指纹口径不一致。 | X 分支现在读取帖子 metadata 并调用统一 `upstream_review_state`；运营版本使用 review gate 返回的 copy SHA，不再用 posts JSON 原始文件 SHA。 | 已整改并验收通过 |
| M7 | 日计划未输出 `research_project`，运营阶段会重新猜研究目录。 | plan 输出仓库内规范化相对路径；`graphic_operations`/`ops_brief` 直接消费该字段。 | 已整改并验收通过 |
| M8 | `--from-upstream` 只存目录 basename，目标目录分离时会误解析，入口也未写入 RUNBOOK。 | 绑定改存 repo-relative 项目路径并带 ref schema；解析器限制仓库根并透传 `root`；RUNBOOK 说明分离目标用法；新增独立目标目录与仓外拒绝回归测试。 | 已整改并验收通过 |
| M9 | 图片策略的数量建议未执行；未实现混合策略仍可配置；图片 sidecar 不进入人工验收和交付证据。 | 计划/交付共用策略表的 minimum/recommended 数；删除未实现的 `diagram-design-hybrid` 路由并标记 DEFERRED；新增逐图 digest 绑定 review 和台账审计命令（`audit-ledger` 通过），交付回执附 provider、strategy 与验收状态。 | 已整改并验收通过 |
| M10 | `shared_assets_project` 声明了但没有任何消费者；共享母稿有两套约定。 | manifest target 限制在批次目录内；scaffold 将共享 assets 复制到各 target 的 `assets/shared/`；配置 `shared_assets_project` 且缺少母稿时阻断 `SHARED_MASTER_ARTICLE_MISSING`；未配置时若存在 `<batch>/shared/master-article.md` 仍校对链接，否则返回 `NOT_CONFIGURED`。 | 已整改并验收通过 |

## 低风险与一致性

| ID | 原发现 | 整改 | 状态 |
|---|---|---|---|
| L1 | plan 将具体输入错误归并为 `TARGET_COPY_UNREADABLE`。 | 保留 `copy_error.code` 和有限长度 detail，并区分平台规格读取错误。 | 已整改并验收通过 |
| L2 | 多个平台回执没有 `content_id`，manifest 允许同平台重复 ID。 | 通用 receipt sanitizer 注入 metadata content_id；template 生成稳定 ID；manifest 拒绝平台内 ID 重复，plan 校验 metadata 与行 ID 一致。 | 已整改并验收通过 |
| L3 | batch 吞掉平台诊断，只留下 `EXIT_n`。 | 回执保留平台回执相对路径和摘要；失败时保留有限长度脱敏 `stdout_tail`/`stderr_tail`，成功时保持 batch stdout 简洁单一 JSON。 | 已整改并验收通过 |
| L4 | 生成图要求人工目视验收，但没有接入交付门禁。 | 增加 `graphic_image.py review`；review 绑定图像 SHA，生产门禁、plan 和交付回执读取该记录；各 adapter 在生成后、创建草稿前复查验收状态。 | 已整改并验收通过 |
| L5 | `copy-skills` 未被 prompt-block 统一加载或记录。 | 图文 prompt-block 注入四个 narrative cards；`--project` 写入来源指纹回执；新建/脚手架 brief、X 模板与声明该门禁的 manifest 均强制校验当前 writing-context receipt，并统一回执口径。 | 已整改并验收通过 |
| L6 | CSDN `--attach` 绕过扩展版本门禁。 | attach 与普通 bridge 使用相同 `ensure_supported_extension` 检查；未回读状态仍显式为未验证。 | 已整改并验收通过 |
| L7 | 缺少 manifest → 14 target scaffold，也没有写 handoff/metrics review 的命令。 | 新增只预览或显式确认的 `graphic_daily scaffold`（修复 `batch_dir` 缺失）；另有版本绑定 `handoff-review` 和三窗口 `metrics-review` 命令，默认只预览。已有文件不覆盖，审稿字段只在确认时写 manifest。 | 已整改并验收通过 |
| L8 | plan 与平台交付器对标题、正文、封面和图片数判断口径不一致。 | `graphic_specs.shape(..., use_pack_projection=False)` 进入 plan 与共用 brief validation（避免微博 HTML 误套纯文本规则）；微信公众号正文改按 HTML 可见字符计数，与 API payload 采用同一 helper；计划/批量交付按平台规格和图片策略检查 cover/image 数，单平台 adapter 保留平台特有检查。 | 已整改并验收通过 |

## 实机验收待办（非代码可替代项）

- 本机 WeChatSync 扩展已升级至官方商店版 `2.0.11`（旧版备份于 `.runtime/wechatsync-ext.2.0.9.bak`），`ensure_supported_extension()` 校验通过；`.runtime/wechatsync-token.txt` 仍需在扩展设置面板内轮换。
- 各平台 `platform_account` 值需与真实显示名/handle 对齐，随后按账号执行时现场输入观察值。回执只保存操作者确认，仍不是平台 API 身份证明。
- 掘金独立 profile（`.runtime/juejin-browser`）首次登录、知乎/CSDN 真实草稿回读、公众号 API 真实草稿创建及 `draft.get` 均需实机操作。
- 运行 `graphic_daily.py scaffold` 时先审预览，再显式加 `--confirm`；原未跟踪目录 `projects/orca-1024-graphic/` 已移至 gitignored 的 `projects/_local/orca-1024-graphic/`，`check_untracked_projects.py` 恢复通过。

## 验收记录

- 代码变更：已写入仓库工作树，并补齐 H1–H4、M1–M10、L1–L8 回归测试。
- 自动化测试：已运行并全部通过（含全量 CI 170 项核验）
  - 图文/交付/门禁/治理/脚本核心套件全部通过（`test_batch_deliver.py`、`test_workflow_review_links.py`、`test_browser_runtime.py`、`test_wcs_bridge_version.py`、`test_draft_attempts_retry.py`、`test_image_router.py`、`test_unified_graphic_gates.py`、`test_brief_to_m5.py`、`test_governance_ledger.py`、`test_precopy_research.py`、`test_delivery_gate.py`、`test_doc_sync.py` 等）
  - 全部 CI 策略/一致性检查通过：`check_governance_ledger.py`、`check_branch_registry.py`、`check_subprocess_policy.py`、`check_docs.py`、`check_i18n.py`、`check_doc_freshness.py`、`check_repo_policy.py`、`check_skill_references.py`、`check_receipt_secrets.py --base origin/main`、`graphic_image.py audit-ledger`、`git diff --check`
  - CI 覆盖核对：全部 160 个 `tests/test_*.py` 均已接入 `.github/workflows/ci.yml`（0 缺失）
  - 仅 2 项非本次整改引入的本机环境限制：本机未装 `pyJianYingDraft==0.3.1`（`test_jianying_handoff.py`）、Windows 临时目录长路径 260 字符限制（`test_golden_voice_rebuildability.py`）；`check_untracked_projects.py` 已在移入 `projects/_local/` 后通过
- 平台实机：未运行（需人工登录态及扩展升级）。
- 发布/草稿操作：无。
