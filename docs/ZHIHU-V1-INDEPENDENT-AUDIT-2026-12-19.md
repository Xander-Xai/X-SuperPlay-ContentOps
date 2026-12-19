# 知乎运营 V1.0 独立验收报告

> Last verified: 2026-12-20 — code candidate `9641d5e21fda404a1bad7dfed2bcb2292fc832ca` (prior `9dc3d71c` TrendRadar path/filter and `b8e49dd9` public-search provenance retained). Fresh public TrendRadar crawl succeeded via the existing pinned entry (254 rows, 20 Zhihu question rows, 2 `OBSERVE` candidates); PR #285 DIRTY conflict was resolved in an isolated worktree and pushed to its branch without merging or touching `main`; the five public candidates were compared with the two fresh real TrendRadar candidates and A《Codex可以100%正式接管所有编程工作了吗？》 remains the recommended first question pending Owner confirmation; F's facts are unverified and G concerns a named person's “网传” health information (no diagnosis inferred); real platform acceptance remains 0/15.

审计基线：本对话提供的《知乎自媒体运营体系：完整需求与验收标准 V1.0》Z001–Z100、S01–S30、15 个真实平台验收格及 L1–L5 定义。本报告不改写或缩减原始验收标准，只记录独立核对结果；候选自报矩阵见 [ZHIHU-V1-ACCEPTANCE.md](ZHIHU-V1-ACCEPTANCE.md)，运行手册见 [ZHIHU-NATIVE-OPS.md](ZHIHU-NATIVE-OPS.md)。

## 1. 固定审计对象与范围

本轮固定对象（2026-12-19）：

| 对象 | 固定 SHA / 状态 | 与本次验收的关系 |
|---|---|---|
| `main` | 开始核对时 `16b7385970d4c4a2f95aecbcf577b4627ebaed8e`；期间并发推进到 `1d1d78def970f4dc62b6d1c6e6362f7e3d8bde7e`（#356 文档/治理同步，不含知乎能力；main CI 50511190476 success） | 不声称 main 已交付知乎能力；未合并我们的分支；主工作区未提交修改与 `AGENTS.md` 并发修改未触碰 |
| PR #285 `fix/graphic-v2-seven-platforms` | `0f9da7ac079b7bc68facfca61fb17343ea93ba30` — OPEN / Draft，base `main`；在独立 worktree 解决与 main 的文档/治理冲突并推送，`MERGEABLE/CLEAN`，同头 CI 50511893858、50511889267 全部 success | 图文 V2.0 依赖；不含 `scripts/zhihu_ops.py`；未合并 |
| PR #286 `feat/zhihu-native-operations-v1` | `1d3479e82766ce62c3407035427738eb0f66c417` — OPEN / Draft，base #285 分支，`MERGEABLE/UNSTABLE`（历史 cancelled 检查），未合并 | 初始知乎候选；#285 更新后 merge-tree 与 #286 无冲突；仍为 #353 的 base |
| PR #353 `fix/296-zhihu-audit-gaps` | 本轮代码候选 `9641d5e21fda404a1bad7dfed2bcb2292fc832ca`；前步 `9dc3d71c`；最终 head 与同 SHA Checks 以 GitHub PR #353 为准 | 本轮未改代码；PR #353 OPEN / Draft，base `feat/zhihu-native-operations-v1`（#286 分支），未合并；TrendRadar 新鲜实测与 Editorial Ops 桥已验证 |

- 本轮工作在独立 worktree `D:\Temp\AI-Agents\claude\z19`（基于上轮 head `c55aa3fc`；历史 `9dc3d71c`/`b8e49dd9`/`96849b00`/`464df16a`/`2e0b4af3` 保留）；另在 `D:\Temp\AI-Agents\claude\pr285-audit-20261220` 独立 worktree 处理 #285 冲突。未改动主工作区未提交的 `draft.py`、`test_bundle_draft.py`、`AGENTS.md`（其他进程修改）或既有 stash，也未改动其他 worktree；未修改 main。
- 结论：**main 没有知乎能力；#286 含初始知乎候选；#353 在其上补审计修复与缺口闭环；均未合并。** 本轮未代签、未登录/付费/投递/发布；新鲜 TrendRadar 只读公开抓取已由现有入口完成，真实平台验收仍 0/15。

### 同 SHA CI 核对

| 对象 | 运行 | 结果 |
|---|---|---|
| `main` `f633d16b` | [50067133812](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50067133812)（push） | **success**（三项全部通过） |
| #285 `736b9e4f` | [50229121516](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50229121516) 与 [50229113988](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50229113988) | **success** |
| #286 `1d3479e8` | [50238123276](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50238123276)（push） | **success**；较晚 [50251737892](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50251737892) 为 cancelled，不是失败 |
| #353 原 head `42e2f298` | [50474337466](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50474337466) | **success**（Ubuntu、Windows、Repo policy） |
| #353 前轮 head `93faaf6b` | [50480288195](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50480288195) | **success**（Ubuntu、Windows、Repo policy） |
| #353 本轮 head `dceb28a3` | [50481806383](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50481806383) | **success**（Ubuntu、Windows、Repo policy）；其后的提交仅补录本行/报告文字，不改代码逻辑；最终 head Checks 以 PR #353 为准 |
| #353 前轮 head `08780f78` | [50482621233](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50482621233) | **success**（Ubuntu、Windows、Repo policy） |
| #353 本轮 head `ed883159` | [50485190859](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50485190859) | **success**（Ubuntu、Windows、Repo policy）；代码候选为 `b8e49dd9`，`ed883159` 为其上文档/报告提交；其后的仅补录 CI 行的提交不改代码，最终 head Checks 以 PR #353 为准 |
| #285 冲突处理 head `0f9da7ac` | [50511893858](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50511893858) 与 [50511889267](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50511889267) | **success**（Ubuntu、Windows、Repo policy）；`MERGEABLE/CLEAN` |
| `main` `1d1d78de` | [50511190476](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50511190476) | **success**（文档/治理同步 #356） |

### 本次实际运行的离线验证（无付费、无登录、无外部写入、无公开发布）

- 在隔离 worktree `z19` 上对本轮代码候选 `9641d5e2`（TrendRadar 修复 `9dc3d71c` + Editorial Ops 桥）运行/复跑：
  - `python tests/test_zhihu_ops.py` — **26/26 pass**。新增/扩展 `test_hotspots_read_only_trendradar_for_zhihu_platform`：真实临时 TrendRadar 库的 `platform_id=zhihu` 过滤、非问题 URL 排除、过期 `STALE_SOURCE` 拒绝、缺失库 `SOURCE_UNAVAILABLE_STATE`、`hotspot_candidates` 输出（1 条问题 URL）重导入 `zhihu_ops hotspots --input` 以及 `editorial_ops.import_hotspots` added=1；保留公开搜索来源、启发式误判/漏判、前言拒绝、claim evidence/来源快照、评论上下文、回答/文章审查、X 资产与 7/14/30 复盘等测试。
  - `python tests/test_hotspot_sources.py` — **53/53 pass**；`test_content_router.py` — 72/72；`test_graphic_project.py` 10/10；`test_graphic_workflow.py` 21/21；`test_account_discovery.py` 23/23（均在 `9dc3d71c` 时运行）。`test_editorial_ops.py` 16/16（在 `9641d5e2` 时复跑）。受控正反例仅验证离线工程行为，不证明真实成品或平台通过。
  - 本次 2026-12-20 新增真实操作证据：`router_schedule.py run` 现有入口成功生成 `2026-12-20.db`（254 行、20 行知乎问题、所有 URL 去重），`zhihu_ops.py hotspots --collect --limit 30 --timeout 8 --trendradar-db <2026-12-20.db>` 得到 2 条 `OBSERVE` 候选、18 条 `NO_ACCOUNT_TERM` 拒绝；真实输出导入 Editorial Ops `added=2`；`discover` 确认缺项；`start --select` exit 4 拒绝且未创建项目。旧 `2026-11-11.db` 仍 stale：`hotspots --collect --limit 30 --timeout 6` 25 条知乎行被 `STALE_SOURCE` 拒绝、0 观察。旧库/新鲜库区分与新鲜库非 stale 均有上述实际输出及前轮回归测试。`zhihu-hot` 本次仍 HTTP 500 `SOURCE_UNAVAILABLE`。
  - `python scripts/dev_check.py` — **11/11 ALL CHECKS PASSED**（repo policy、subprocess、skill refs、docs、i18n、freshness、branch registry、governance ledger、basic tests、whitespace）。
- **公开候选研究（人工研究辅助，不是仓库搜索/热榜）**：
  - Owner 更新 Spec 列出的候选：`https://www.zhihu.com/question/1999136031413384196`《Codex可以100%正式接管所有编程工作了吗？》（同题回答 `.../answer/2017030752542400599`，Owner Spec 记为讨论框架优化成败）与 `https://www.zhihu.com/question/2038938447092638635`《你日常生活中都在用哪些 AI 工具提升效率？》（同题回答 `.../answer/2041198303048683746`，Owner Spec 记为特定教学流程工具）。
  - Agent 公开搜索补充：`https://www.zhihu.com/question/628670548`《大模型Agent的核心还是prompt? 目前有什么挑战?》、`https://www.zhihu.com/question/643138720`《在大模型应用中，如何提升RAG（检索增强生成）的能力？》、`https://www.zhihu.com/question/1894891236617332066`《大模型 Agent 是不是就是各种 Prompt 的堆叠?》。
  - 采集时间 2026-12-19 19:56:25 +08:00（11:56:25Z）；直接打开五个知乎问题/回答页均返回 **HTTP 403**（未登录、未绕过）。因此只取得公开搜索索引/转载摘要：前两个候选的既有回答正文未由 Agent 独立核对（仅 Owner Spec 摘要）；后三个有公开转载摘要但非原页全文。所有候选均记录 `origin=public_search_result`、来源 URL、观察时间、二手摘要/限制、读者需求建议、未解缺口建议、可查公开证据（已打开核对的 arXiv/Anthropic/OpenAI 页面）与回答提纲；`owner_contribution` 全部留空。
  - 运行 `python scripts/zhihu_ops.py discover --input projects/_local/zhihu-research-20261219/candidates.json`：5 个候选全部为 **OBSERVE**，`missing` 均含 `owner_contribution`，理由均含 `risk=low`；未伪造 ANSWER。研究笔记与候选 JSON 位于 gitignored `projects/_local/zhihu-research-20261219/`（未提交），不包含私有数据。
  - 真实公共来源实跑：2026-12-19T11:58:57Z `hotspots --collect --limit 5` 中 `zhihu-hot` HTTP 500（3 次尝试失败）→ `NOT_RUN`；随后接入 TrendRadar 的只读运行（上述 2026-11-11 库）读取 25 条知乎行但 `stale=true` → 全部 `STALE_SOURCE` 拒绝、0 观察。因此真实热榜/站内搜索仍为 **L4 BLOCKED**；公开网页检索仅是仓库外人工研究辅助，不冒称仓库能力。
- 外部工具可复现性沿用前轮固定记录（本轮未重跑）：从 GitHub API 读取固定提交 `420a19d305e67960ad1c4eaca651e5aca406f370` 的 `zhihu-validate/scripts/finalize_validate_json.py`，SHA-256 `6ad6940cd5b44579fcaa508f6256b04c9afcff192fc8bb945f779b0dd785630a`；前轮隔离临时目录结果为 article/question/pin 退出 0、answer 退出 3、非法 JSON 退出 2、失败时旧 `latest.json` 字节不变；根目录无 LICENSE、未内嵌；未运行浏览器预览或发布。
- 仍为合成的证据：上述测试全部使用临时/合成输入，仅证明 L1/L2 工程行为；没有任何真实知乎题、真实 X 资产、真实评论、真实指标或公开 URL 被记为验收通过。

## 2. 复用与平台隔离核查（不只看文件名）

- **真实调用链**：`scripts/zhihu_ops.py` 实际导入并调用 `graphic_project.new`、`graphic_offline.read_current/build`、`contentops.workflow.preresearch`、`contentops.workflow.shared_copy`、`contentops.workflow.claim_evidence`、`contentops.platforms.zhihu`、`contentops.platforms.zhihu_x_assets`、`contentops.platforms.zhihu_review`、`contentops.routing.hotspot_route`（热点计划/采集）、`graphic_offline.build` 内的 `multichannel.MultiChannelAdapter`；`graphic_project.new` 生成 `ContentIntent`、`bundle.json`、`00_brief/evidence-pack.json`、`graphic-input.json`；`start` 初始化 claim 模板；导出前执行 `preresearch.check`、`claim_evidence.require`（`SourceArtifact`/`ClaimLedger`）、`graphic_offline.read_current`（重建并比对 `build_package`，校验图片字节/权利/版权门，可选校验 claim evidence）、`copy_review` 绑定（含 claims 文件指纹、`graphic-input.json`、`draft.md`、研究回执、图片资产哈希）以及 `zhihu.validate_context`。
- **前轮与本轮已接入的缺口（均有测试，但无真实数据）**：`SourceArtifact`/`ClaimLedger` 经 `claim_evidence.py` 接入图文链与知乎导出（`export` 强制 `VERIFIED`，篡改 claims/来源快照使旧审批或导出失效；`pin`/`recheck` 检测本地快照变化）；现有 `hotspot_route` 计划/收集/候选 ID 与 `editorial_ops.import_hotspots` 接入知乎来源导入（`zhihu-hot` 实跑 HTTP 500 记为阻断）；`zhihu_x_assets` 提供只读 X 资产索引、冻结导入及知乎→X 便携候选；`zhihu_review.py` 对回答/文章草稿做启发式预审并由 `export` 拒绝 blocking；`comment` 接收评论正文并可绑定原回答上下文与 thread，给出建议/占位草稿（不发送、纠错保持未核实）；`platform_learning_loop.py review` 提供 T+7D/T+14D/T+30D 日历复盘。官方热榜/搜索/已有回答 API、真实账号权限与额度仍未接入或未验证。
- **隔离**：`config/accounts/zhihu/x-superplay-zhihu-pilot.json` 放在平台子目录；`list_account_slugs`/`iter_accounts`/`video_accounts` 不扫描它；`tests/test_zhihu_ops.py` 验证 X 账号发现和视频账号集合不变、`workflow_routes(ROOT,"x")[0]["skill_declared"]` 仍为 `False`。`graphic-platforms.yaml` 的知乎通道为 `native:zhihu`/`native_manual`；`graphic_deliver._bridge_adapter("zhihu")` 为空，`graphic_deliver.py` 与 `platform_delivery.py` 对 `suitable_platforms == ["zhihu"]` 直接返回 `NATIVE_ZHIHU_MANUAL_ONLY`。X 蓝标、收益资格、字数/分发规则没有写入知乎逻辑。
- **文档一致性**：README、ARCHITECTURE、CURRENT-STATE、INDEX、PLATFORM-INTEGRATION-STATUS（中英）、PRD、RUNBOOK、TEST-PLAN 与 registry、AGENTS/CLAUDE 已同步；`check_docs.py`、`check_i18n.py`、`check_doc_freshness.py`、`check_skill_references.py`、`repo_policy` 均通过。`PLATFORM-INTEGRATION-STATUS` 的 X 渠道由旧的 `api, browser_bridge` 改为 `native_manual` 与 `config/platforms/graphic-platforms.yaml` 一致。
- **未在真实宿主验证**：仓库内有 `skills/zhihu-native-ops/SKILL.md` 和 `AGENTS.md`/`CLAUDE.md` 路由，但 Claude Code/Codex/OpenCode 的新会话自然语言触发与恢复都未实际执行。

## 3. 审计发现与最小修复

### 第一轮（#353 原 head `42e2f298`，保留不重复开发）

1. 修复 `scripts/editorial_ops.py` 的格式白名单，允许知乎 `answer`/`pin`，加正反例测试。
2. `scripts/zhihu_ops.py start` 增加可选 `--image-channel` 透传，仅记录入口，不生成/扣费，加测试。

### 本轮（代码候选 `2e0b4af3`，按 Spec 依赖顺序关闭已证实缺口）

1. **合法来源发现与手工导入（Z021–Z025）**：`zhihu_ops hotspots --plan-only/--collect/--input` 复用既有 `hotspot_route` 的计划、允许来源、相关性/候选 ID 校验；`--input` 离线导入 `public_hotspot_export` 观察，仅保留知乎问题 URL 并保留来源 provenance，默认 `OBSERVE`；`editorial_ops.import_hotspots` 现可解析知乎 pilot DNA 子目录、为知乎账号导入候选。2026-12-19 `zhihu-hot` 只读实跑 HTTP 500 → `NOT_RUN`，未伪造数据；官方热榜/搜索/摘要 API 仍因无权限/额度保持 BLOCKED，人工路径完整保留。
2. **X 资产检索与双向溯源（Z041–Z050）**：新增 `src/contentops/platforms/zhihu_x_assets.py` 与 CLI `x-assets`/`x-import`/`x-topic`。只读索引指定本地 X 项目的短帖、长文、图片与研究笔记；冻结导入仅限 Bundle `draft`、需 `--confirm --owner-attested`，写入忽略目录并记录 SHA-256/来源/无绝对路径 manifest，向 Bundle 追加 `repo://...#citation-only`；反向写 `handoff/x-topic-candidate.json`，不修改 X、不自动路由、禁止照搬/机械翻译。真实跨平台案例仍为 L5 NOT_RUN。
3. **图文链证据关联（Z031）**：新增 `src/contentops/workflow/claim_evidence.py`，复用 `SourceArtifact`/`ClaimLedger` 验证 `claims/source-refs.json`、`claims/claim-ledger.json` 与 `claims/sources/*` 的字节、权限与逐字引文；`zhihu_ops start` 初始化 fail-closed 模板，`resume` 显示 `NEEDS_CLAIM_EVIDENCE`，`export`/`graphic_offline.read_current` 拒绝无效 claim evidence，`copy_review` 指纹纳入 claims 文件防止改后复用旧审批；正反例覆盖缺引文、`NONE` 权限、越界路径、SHA 不符、篡改失效。真实 claim 由本人填写。
4. **评论正文分析与可审核回复建议（Z071–Z078）**：`zhihu.comment_advice` 支持 `--text`/`--comment-id` 与 `kind=auto`，输出确定性关键词 `signals`/`suggested_kind`、三态行动与带 `<待本人…>` 占位的 `reply_draft`，标明 `draft_requires_human_edit`/`human_confirmation_required`、`outbound=false`、`validated_demand=false`/`buyer_verified=false`；`comment_batch` 支持最多 50 条 JSON 行且不回显正文；无发送、无抓取、无买家认定。真实评论仍未取得。
5. **7/14/30 天运营复盘（Z086）**：`platform_learning_loop.py review` 复用同一本地 CSV，提供 T+7D/T+14D/T+30D 同龄窗口（6–8/13–15/28–32 天）、知乎指标中文标签映射、缺失→`None`/unknown、重复快照/付费/错龄/晚于 `as_of` 过滤，输出 `DESCRIPTIVE_ONLY` 或 `INSUFFICIENT_DATA`，并写入本地 `learning/review-latest.*` 与历史；无真实时窗数据，L5 仍 INSUFFICIENT_DATA。
6. **外部工具校验可复现性（Z006–Z010 等）**：隔离复现固定 `420a19d` 校验脚本行为并记录 SHA-256/退出码/旧文件保留；确认根目录无 LICENSE、不内嵌；上游固定文档记录官方 `POST openapi.zhihu.com/openapi/publish` 的凭证/签名/额度边界，但本仓库不接入、不调用；账号 ACL、额度、费用与预览/发布仍由本人核实。

明确未修复/未声称：官方热榜/搜索/回答读取 API 客户端；真实账号 ACL 或远程草稿；官方发布接口集成；真实评论抓取或自动分类；自动翻译/搬运；任何自动发送或公开发布。

### 本轮续作（代码候选 `464df16a`，对应 Spec“知乎原生创作核查”）

1. **问题筛选去关键词单点化（Z021–Z030、Z062）**：`zhihu.candidates` 新增 `question_detail`/`reader_need`/`owner_fit`；`ANSWER` 要求读者需求、已知风险 low、同题已有回答对照、未解之处、本人经验/增量和可查证据齐全；`matched_terms` 仅是提示（`keyword_hints_only=true`），关键词未命中时必须由本人填写 `owner_fit`；缺项以 `missing` 列表返回 `OBSERVE`；来源不可用/HTTP 500 继续如实标 `NOT_RUN`，不伪造。
2. **回答与文章创作审查（Z032–Z040、Z056–Z062）**：新增 `src/contentops/platforms/zhihu_review.py` 与 `zhihu_ops.py review --slug`。它读取真实 `draft.md`、`00_brief/zhihu-question.json`、`graphic-input.json` 与 claim evidence，输出 `blocking`/`review_required` 发现并写 `receipts/zhihu-draft-review.json`：回答检查直答开头、与问题/读者需求词项重叠（答非所问）、无可见 HTTPS 链接、量化/研究型句子缺链接或 `C\d+` claim id（无依据）、与已有回答摘要高包含度（低价值复述）、未体现本人贡献；文章检查标题/摘要/封面/主题/读者需求/内容价值/论点、标题与段落结构、论点词项、论据链接与适用边界。`export` 在存在 blocking 时以 `NEEDS_DRAFT_REVIEW` 拒绝；报告永远 `human_review_required=true`、`content_quality_passed=false`、`heuristic_only=true`，不能代替或声称为真实内容质量通过。
3. **直答格式限制核查（Z056）**：`native_body` 不再强制首行只能是 `## 直接回答`；新增 `answer_opening` 接受显式 `## 直接回答` 小节或无标题的直接回答首段，拒绝背景/前言/非回答块/过短开头与空标题；安全、研究、claim、人工审核门全部保留，并有正反例测试。
4. **评论上下文（Z071–Z075）**：`comment_advice`/`comment_batch` 支持原回答文本与 thread 列表，基于本地词项匹配返回 `answer_matched`/`answer_excerpt` 或 unknown；追问/讨论草稿可引用匹配段落并要求本人核对补充，纠错一律 `correction_verification_required=true`、`verification_status=NOT_VERIFIED`；不发送、不自动认定需求。CLI 可 `--answer-file` 或 `--slug` 绑定本地草稿。
5. **来源事实变化重查触发（Z035、S18）**：`claim_evidence pin` 记录来源快照 SHA-256/大小，`recheck` 只做本地比对（`UNCHANGED`/`CHANGED`/`UNPINNED`/`MISSING`），不联网、不自动监控；`copy_review` 指纹纳入 `claims/sources/*` 字节，来源快照变化会使旧审批失效，需本人重新取证、更新/固定快照、复核 claim 并重新审核。外部网页变化仍不会自动触发。
6. **资格与声明区分（Z063–Z064）**：`ai_assistance` 明确仅为项目本地记录；导出写入 `creation_statement_local_only=true`、`platform_declaration=OWNER_MUST_SET_IN_EDITOR`、`account_eligibility=UNKNOWN`；runbook 引用创作者手册/科技创作者指南/致知计划并区分平台实际声明与发布/收益/致知资格，不能把项目字段当平台资格。
7. **文档矛盾修正（Z012、Z035、Z100）**：修正 Z012 仍写“SourceArtifact/ClaimLedger 未接入”的旧表述；Z035 由 L2 PASS 调整为 L2 PARTIAL，明确仅本地材料/来源快照变化可触发，外部网页无自动监控。

### 本轮独立复核与最小修复（代码候选 `96849b00`）

- 复核发现：`zhihu_review.py` 把语义类启发式（词项重叠判答非所问、数字/研究句式判无依据、与已有回答摘要包含度判复述）作为 `blocking`，会使合理改写或为纠错引用已有回答的有效草稿被误阻断，也把关键词/链接存在当作语义与依据证明。已降为 `review_required`；`export` 仅对客观结构项（直答开头缺失、无可见 HTTPS 链接、文章元数据缺失、claim evidence 未验证等）阻断。`answer_opening` 增补拒绝“这是一个关于…的问题/本文/下面/接下来”等前言。新增误判/漏判测试（合理改写不阻断；仅关键词+链接空泛句可通过 blocking，必须人工判断；个人数字经历被提示但不阻断）；报告新增 `limitations`，恒为 `heuristic_only=true`、`human_review_required=true`、`content_quality_passed=false`。
- 复核结论：启发式不能证明语义相关性、事实真实性、原创质量或评论价值；测试仅记录已知边界，真实回答/文章/评论仍需本人审核。真实公共来源本轮再次 HTTP 500/`NOT_RUN`，无真实候选问题或已有回答数据；不将其称为站内搜索或真实热榜。`SourceArtifact`/`ClaimLedger`/Bundle/X 资产/图文/人工审核的实际调用链与本地来源快照变化已核对；外部事实变化仍无自动监控（Z035 L2 PARTIAL）。

### 本轮续作：公开来源、候选研究与独立核对（代码候选 `b8e49dd9`）

1. **合法发现/搜索/已有回答路径核对**：`zhihu_ops hotspots --plan-only` 的 source plan 明确 `zhihu-hot` 为 `LIST_ONLY`（本地过滤，不是站内搜索）；2026-12-19T11:58:57Z `--collect --limit 5` 仍以 HTTP 500 失败并正确返回 `SOURCE_UNAVAILABLE`/`NOT_RUN`、0 条观察；出错后不伪造、不写外部。仓库仍无官方搜索或已有回答读取适配器，账号 ACL/额度/费用未知；本次公开网页搜索由 Agent 在仓库外使用公开搜索/转载页完成，未登录、未绕过 403，不能算作仓库实现。
2. **最小范围内修复（来源标记缺口）**：核对发现已有 `ORIGINS` 只有 `owner_manual` / `official_operator_export` / `authorized_public_excerpt` / `public_hotspot_export`，无法准确标注“操作者/Agent 根据公开搜索结果人工整理的候选摘要”，若硬套会造成来源误称。已在 `zhihu.py` 增加 `public_search_result`，仅在本地 `discover` 输入中作为来源元数据，不新增抓取/搜索代码；同步 runbook 与 Skill，新增正向测试 `test_public_search_result_is_an_operator_supplied_provenance`；运行 `tests/test_zhihu_ops.py` 25/25 通过。该标记明确“不是仓库站内搜索/真实热榜、不代表平台授权”，仍要求链接、时间、限制与人工核对。
3. **真实候选问题预备（公开资料层，不是正式稿）**：对 Owner Spec 两个候选（Codex 100% 接管编程工作；日常 AI 工具提效）及 Agent 公开搜索补充的三个候选（Agent 的核心还是 Prompt 吗；如何提升 RAG；Agent 是否 Prompt 堆叠）完成：（a）公开检索可得的同题回答 URL/二手摘要与“未取得完整回答列表”的限制；（b）读者需求与未解缺口建议；（c）已打开核对的公开证据（OpenAI《Harness engineering》2026-02-11 与《Introducing Codex》2025-05-16、Anthropic《Building effective agents》2024-12-19、RAG 原论文 arXiv:2005.11401、RAGAS arXiv:2309.15217、ReAct arXiv:2210.03629、Reflexion arXiv:2303.11366、Agent 评测综述 arXiv:2503.16416）；（d）逐题回答提纲。直接知乎页面均返回 HTTP 403；前两个候选的既有回答正文未独立核对，后三个仅有转载摘要，不能声称完整竞争分析。所有候选 `owner_contribution` 留空；`discover` 结果全部为 `OBSERVE`（缺本人真实经历、`risk=low`），没有把公开资料冒称 `ANSWER`、没有签署研究或写正式稿。
4. **回答/文章/想法逐形态核对**：实际调用链 `start → claims/preresearch → copy_review → export` 对三形态均复用现有图文门；测试覆盖 answer（直答开头、主题/依据/复述/增量提示）、article（title/summary/cover/topic/audience/content_value/core_thesis、结构/论据/边界）与 pin（空值、350 字/9 行项目建议、TXT 本地包）；均为合成输入，无真实成品。`zhihu_review` 只做词项/标记启发式，语义、事实、原创性与版权仍须人工审核，且报告恒 `content_quality_passed=false`；pin 仅做空值和明显事实句提示，不能证明观点质量。
5. **评论/X/指标/经验/宿主/外部变化核对**：
   - 评论：`comment_advice`/`comment_batch` 支持原回答与 thread 上下文、占位草稿、纠错 `NOT_VERIFIED`、`outbound=false`、不推断购买意向；有合成测试。真实评论未取得，L4 仍 `NOT_RUN`；关键词/词项匹配不等于语义理解。
   - X 双向复用：`x-assets` 只读索引授权本地 X 项目，`x-import` 需 `--confirm --owner-attested` 冻结为研究引用并保留 SHA/来源，`x-topic` 仅写便携候选、不自动路由/照搬；有 fixture 测试。没有真实授权 X 资产或前后对照，跨平台 L5 仍 `NOT_RUN`，不能称已完成真实双向复用。
   - 真实指标/经验召回：`platform_learning_loop.py review` 的 T+7/14/30 窗口、缺失→unknown、过滤重复/付费/错龄/晚于 as_of 快照有 18 项测试；无可比真实同龄数据 → L5 `INSUFFICIENT_DATA`。知乎经验条目与跨会话召回/改稿前后对照都没有，L5 `NOT_RUN`。
   - 三宿主：本轮只在 Claude Code 环境做代码/测试审计，未在 Claude Code、Codex、OpenCode 全新会话中实际运行自然语言启动/恢复；三者真实结果保持 `BLOCKED`，不能用仓库 Skill/CLAUDE 文件替代。
   - 外部事实变化：`claim_evidence pin/recheck` 只比较本地冻结来源的 SHA-256/字节，`recheck` 明确 `network_used=false`、`auto_monitor=false`；`copy_review` 会因本地 `claims/sources/*` 变化使旧审批失效，但外部网页变化不会主动触发。Z035 保持 L2 PARTIAL，须本人重新取证、更新快照、pin/check 并重审。
6. **剩余工程缺口（已证实、本轮未声称解决）**：官方热榜/搜索/已有回答 API 适配及账号 ACL/额度/费用核实；外部网页变化自动监测（当前只有本地快照）；语义级相关性/事实/原创/评论理解与查重（当前启发式有已知误判和漏判）；三宿主新会话真实行为与工具调用轨迹；任何真实平台发布/指标/跨平台运行证据。只修本次证实的来源标记缺口，不因缺少真实数据扩建系统。

### 前轮后续：候选比较与首题推荐（当时无代码改动；候选 `b8e49dd9`）

- 该轮状态刷新：`main` `f633d16b`；#285 `736b9e4f`（OPEN/Draft，base `main`）；#286 `1d3479e8`（OPEN/Draft，base #285 分支）；当时 #353 head `b290fe19`；该轮未改代码，后续 TrendRadar 修复见下一节。
- 复核运行：`tests/test_zhihu_ops.py` 25/25、`tests/test_platform_learning_loop.py` 18/18；对 ignored `projects/_local/zhihu-research-20261219/candidates.json` 再运行 `zhihu_ops discover`，5 个候选均为 `OBSERVE`（缺 `owner_contribution`、理由含 `risk=low`），未伪造 ANSWER。
- 候选比较（公开资料研究，未冒称仓库搜索/热榜）：A《Codex可以100%正式接管所有编程工作了吗？》最贴合 AI 工具提效/技术科普定位与 AI 应用开发者受众，切口可核查、可用一手公开资料支撑，且便于 Owner 用真实 Codex/Agent 协作经历补足；建议作为首题。D（RAG）与 C（Agent 核心/Prompt）可作为技术备选；B（日常 AI 工具提效）依赖大量本人日常记录且公开证据弱；E 与 C 相近但公开回答较早。完整对照、读者需求建议、可查证据与 A–E 大纲保存在 ignored `projects/_local/zhihu-research-20261219/research-notes.md`（未提交）。
- 来源可访问性：本轮 A 的问题页与同题回答页仍为 **HTTP 403**，回答正文/票数/完整回答列表/问题当前补充均 **unknown**；Owner Spec 仅有“讨论框架优化的成功与失败”摘要。OpenAI《Harness engineering》（2026-02-11）与《Introducing Codex》（2025-05-16）成功打开并核对；RAGAS（arXiv:2309.15217）成功打开；其余 arXiv/Anthropic 资料沿用前轮已核对记录。公开网页搜索与二手摘要不是仓库站内搜索或真实热榜。
- 范围与责任：本轮未证实新的原需求工程缺陷，故无新代码修复；A 的 `reader_need`/`unanswered` 仅为 Agent 建议，真实经历、`owner_contribution`、公开范围与 `risk=low` 须 Owner 亲自核实确认。确认前不签署预研究、不写正式母稿、不登录/付费/投递/发布。

### 本轮续作：TrendRadar 到双线/知乎链路、外部工具与三宿主实测（候选 `9dc3d71c` + Editorial Ops 桥 `9641d5e2`）

1. **TrendRadar 固定运行时与真实数据（只读核对）**：
   - 主工作区实际运行时 `.runtime/trendradar/v6.11.0/`：锁文件 `runtime/trendradar.lock.json` 固定 `sansan0/TrendRadar` tag `v6.11.0`、commit `ceabb027fe9bbdafec59dbbfa12cb46c2ba256ce`；本地配置 `config/config.yaml` 中 `schedule.enabled: false`、平台含 `zhihu`、通知/AI 关闭；`runtime/trendradar.lock.json` 指定消费方为 `TrendRadarSqliteAdapter` 与 `router_schedule.py`。
   - 最新新闻库 `output/news/2026-11-11.db`：352 条、352 条有 URL、`created_at` 范围 `2026-11-11 11:41:55`–`14:08:03`（UTC+8；最新即 `2026-11-11T06:08:03Z`），`platforms` 含 `zhihu`；其中 `platform_id=zhihu` 共 25 条，URL 为 `https://www.zhihu.com/question/...`。最新 RSS 库也为 `2026-11-11.db`。相对 2026-12-19 已超过 24 小时新鲜度上限 → **stale**，不能当作当前热榜。
   - 调度状态：`router_schedule.py status --home <主工作区>/.local/content-router --json` 显示最后一次成功运行 `2026-11-11T06:10:03Z`（28/38 候选，均 `CANDIDATES_READY`），`missed=true`、约 919.9 小时未成功；Windows 任务 `ContentOps-Router-Observe` 查询不存在（`schtasks` exit 1）。无当前真实采集。

2. **实际调用链与已证实最小修复**：
   - 视频/X 路由：`router_schedule.py` 选择最新 TrendRadar DB → `ContentRouter(..., trendradar_db=chosen)` → `hotspot_route.collect` → `TrendRadarSqliteAdapter` 只读 SQLite → `CANDIDATES_READY`；`router.db` 历史存在 14 个 `HOTSPOT_DISCOVERY` 运行，状态仅到 `CANDIDATES_READY`，无热点路由 `APPROVED_FOR_PRODUCTION`；两个 X 账号 `target_pipeline_for` 为 `VIDEO`（`platforms` 非空）。`tests/test_content_router.py` 72/72 通过覆盖路由/审批/项目物化；无真实 TrendRadar 视频成品或批准。
   - 知乎接入缺口（已修复）：原 pilot `source_allowlist` 只有 `zhihu-hot`；`zhihu_ops.hotspots` 未把 TrendRadar DB 路径传给共享 `hotspot_route.collect`；且 `TrendRadarSqliteAdapter` 按全平台 `platform_id, rank` 截前 N 行，`limit=30/80` 实测均为 `baidu`/`bilibili` 行、**零条知乎行**（即使数据新鲜也会被截断）。本轮复用共享适配器与入口做最小修复：`TrendRadarSqliteAdapter(platforms=...)` 在 SQL 层按 `platform_id IN (...)` 过滤后再应用 `limit`；`hotspot_route.collect(..., trendradar_platforms=...)` 透传；`zhihu_ops.py hotspots --trendradar-db` 显式传入数据库并以 `trendradar_platforms=("zhihu",)` 读取；pilot allowlist 增加 `trendradar-sqlite`。另补齐 `hotspot_candidates` 输出与 `editorial_ops.import_hotspots` 的 dict 兼容，使同一输出可进入本地 Editorial Ops（不自动起稿）。未新增抓取器、服务或数据库。TrendRadar 运行时 `git rev-parse HEAD` 与 lock 一致（`ceabb027…`，tag 包含 v6.11.0），只读读取；数据库行仅保留标题/URL/平台/排名/采集时间元数据，不复制正文。
   - 真实只读验证（2026-12-19）：`zhihu_ops.py hotspots --collect --limit 30 --timeout 6 --trendradar-db <主工作区 2026-11-11.db>` 结果：`zhihu-hot` HTTP 500（`SOURCE_UNAVAILABLE`）；`trendradar-sqlite` 读到 **25 条知乎行**、`stale=true`；共享路由以 `STALE_SOURCE` 拒绝 25 条；`observations=[]`、`source_state=NOT_RUN`。因此过期库不会冒充当前热榜；当前知乎来源仍为空。
   - 边界与失败状态：非知乎平台行在适配器过滤，不进入候选；知乎非问题 URL（如专栏）在 `zhihu_ops` 计入 `skipped.not_question_url`；缺失 DB → `SOURCE_UNAVAILABLE_STATE`；旧库 → `STALE_SOURCE`；`zhihu-hot` 失败 → `SOURCE_UNAVAILABLE`。新增测试 `test_trendradar_platform_filter_is_applied_before_limit`、`test_trendradar_platform_filter_rejects_a_string`、`test_hotspots_read_only_trendradar_for_zhihu_platform`；`test_hotspot_sources.py` 53/53、`test_zhihu_ops.py` 26/26 通过。
   - 图文/Editorial Ops 交接：`zhihu_ops.hotspots` 输出 `hotspot_candidates`（仅通过账号/相关性检查且为知乎问题 URL 的候选；不复制正文）与 `report` 筛查视图；`editorial_ops.import_hotspots` 现兼容该输出 JSON 的 `hotspot_candidates`，可导入本地 Editorial Ops 观察（未自动生成 `ContentIntent` 或正式项目）。以临时新鲜 TrendRadar 库实测该桥：`hotspot_candidates` 1 条问题 URL（排除百度行与专栏 URL）→ `import_hotspots` added=1；真实固定库仍为 stale、0 候选。`zhihu_ops.start` 只在本人 `--select` 真实观察后经 `graphic_project.new` 与预研究/claim/copy review 门创建 `ContentIntent` 和项目，**不存在自动 TrendRadar → 正式图文成品链路**，未生成真实图文成品。`test_editorial_ops.py` 16/16、`test_graphic_project.py` 10/10、`test_graphic_workflow.py` 21/21 通过。

3. **官方平台、ZhihuSync、第三方与 changedetection.io 评估**：
   - 沿用固定证据：官方发布 OpenAPI `POST https://openapi.zhihu.com/openapi/publish`（App Key/Secret + HMAC 与账号授权）及额度/价格文档已知，但本仓库未接入、未调用；ZhihuSync `420a19d` 的 `finalize_validate_json.py` 只校验本地 JSON schema（前轮复现退出码/字节保留记录，均不证明远程草稿或发布）；Wechatsync GPL-3.0、zhihu-search SATA v2.0 仍只作第三方边界记录，不作为默认/已集成。
   - changedetection.io（只读 GitHub 元数据）：Apache-2.0、未归档、`pushed_at=2026-12-18`、约 400 open issues；它是网页变化提醒工具，**提醒不等于事实核验**，且引入新服务/抓取权限/凭据与运维。本轮不接入，Z035 仍只靠本地冻结来源快照 `claims pin/recheck` 检测本地材料变化；如未来多页反复监控确有必要再单独评估。

4. **启发式审查与三宿主实测**：
   - 启发式：`zhihu_review`/`comment_advice` 仍为词项/标记启发式；本轮无可用的真实草稿/真实评论案例，未能证实新的实际缺陷，不新增修复；继续明确 `content_quality_passed=false`、`human_review_required=true`，关键词/链接/AI 输出不能证明语义、事实或原创性。
   - Claude Code `2.1.353`：新非交互会话读取 `skills/zhihu-native-ops/SKILL.md` 与 5 个候选，返回 `SKILL_LOADED=是`、`CANDIDATES=5`；session `080dc96d-dbd2-4a3b-8860-f367e746fd68` 启动返回 `SESSION_START_OK`，同 session resume 返回 `SESSION_RESUME_OK`（exit 0）。环境提示 `deepseek-v4-flash` 未识别（按 1m context 处理）；未改文件。
   - Codex `codex-cli 0.179.0`：`codex exec -s read-only --json` 新线程 `01a28eab-79ea-7ec1-965e-e0b8b65642b0` 读取同两文件返回 `SKILL_LOADED=是`、`CANDIDATES=5`；同 thread resume 返回 `SESSION_RESUME_OK`（exit 0）。环境警告：模型刷新超时、技能扫描遍历上限（`D:/Projects/codex/skills`）、一个无关技能缺 frontmatter、MCP server pending/unavailable；未改文件。
   - OpenCode `1.19.6`：`opencode run --format json` 新 session `ses_d71515f90ffeFtrfld776fqKrj` 读取同两文件返回 `SKILL_LOADED=是`、`CANDIDATES=5`；同 session resume 返回 `SESSION_RESUME_OK`（exit 0）；未改文件。
   - 范围限制：以上为三宿主只读、非交互新会话的启动/恢复实测；未在交互式 TUI 中验证，也未在三宿主分别执行真实本地知乎项目的起稿/恢复或真实平台操作。故宿主相关项记 `L4 PARTIAL`，不把只读探测等同于完整三宿主运营验收。

5. **本轮实际运行**：`test_zhihu_ops.py` 26/26、`test_hotspot_sources.py` 53/53、`test_content_router.py` 72/72、`test_graphic_project.py` 10/10、`test_graphic_workflow.py` 21/21、`test_editorial_ops.py` 16/16、`test_account_discovery.py` 23/23；`zhihu_ops hotspots --plan-only` 显示 allowlist 为 `zhihu-hot` + `trendradar-sqlite`（均 `LIST_ONLY`）；真实只读 hotspots 运行结果见第 2 点。仍无真实平台 URL、真实成品或真实运营数据（0/15）。

### 2026-12-20 续作：PR #285 冲突处理、TrendRadar 新鲜采集与真实候选转接（代码候选 `9641d5e2`）

1. **固定候选、CI 与 #285 冲突**：
   - 开始时 `main` 为 `16b7385970d4c4a2f95aecbcf577b4627ebaed8e`；期间并发推进到 `1d1d78def970f4dc62b6d1c6e6362f7e3d8bde7e`（#356，仅文档/治理同步，无知乎能力）。#285 原 head `736b9e4f` 对 `main` 为 `DIRTY/CONFLICTING`，冲突仅在 `config/governance/branch-registry.json`、`docs/CURRENT-STATE.md`、`docs/CURRENT-STATE.zh-CN.md`（治理/日期/表格），无代码或测试冲突。
   - 在独立 worktree `D:\Temp\AI-Agents\claude\pr285-audit-20261220` 中先合并 `origin/main` 到 `fddecbb9`，main 再推进后第二次合并到 `0f9da7ac`；只保留 `main` 最新条目与 `#285` 自身登记/历史段落，未改代码；临时 worktree `dev_check.py` 11/11 PASS。已把 `0f9da7ac` 以快进推送到 `fix/graphic-v2-seven-platforms`，**未推送 main、未合并任何 PR**。GitHub 刷新：#285 OPEN/Draft，head `0f9da7ac`，`mergeable=MERGEABLE`、`mergeStateStatus=CLEAN`，同头 Checks 50511893858 与 50511889267 全部 SUCCESS；#286 head `1d3479e8` OPEN/Draft，`mergeable=MERGEABLE`、`UNSTABLE`（历史 cancelled 检查）；#353 head `c55aa3fc`（本轮随后仅文档提交）OPEN/Draft，`MERGEABLE/CLEAN`。`merge-tree` 验证 #285→#286 与 #286→#353 均可自动合并；下游若再同步分支仍需处理同类治理文件冲突，当前不抢改/合并。
   - 主工作区未提交 `draft.py`/`test_bundle_draft.py`、其他进程的 `AGENTS.md` 修改、stash 和其他 worktree 均未触碰；未读取私有数据。

2. **现有 TrendRadar 入口取得新鲜合法数据（无需登录/付费/发消息）**：
   - 命令：`python scripts/router_schedule.py run --home D:\Temp\AI-Agents\claude\z19\projects\_local\trendradar-fresh-20261220 --trendradar-home D:\Projects\X-SuperPlay-ContentOps\.runtime\trendradar\v6.11.0 --account x-superplay-1024 --crawl-timeout 240 --interval-hours 24 --json`；UTC 开始 `2026-12-19T16:37:52Z`、结束 `2026-12-19T16:41:46Z`，退出 0；crawl exit 0、83.9s；写 `output/news/2026-12-20.db` 与 `output/rss/2026-12-20.db`。配置 `schedule.enabled:false`、通知/AI 关闭；使用已固定 v6.11.0 runtime 自带 `.venv`，未安装新抓取器、未登录、未付费、未发送消息。
   - 新鲜库核验：254 条、254 条有 URL；时间戳均 `2026-12-20 00:39:09`（UTC+8 / `2026-12-19T16:39:09Z`），`stale=false`；平台含 `zhihu`，`platform_id=zhihu` 共 20 条，20 条 URL 均为 `https://www.zhihu.com/question/...`、20 个唯一标题；非知乎 234 行被适配器过滤；未使用旧 `2026-11-11.db` 冒充当前热榜。

3. **知乎过滤、过期拒绝、Editorial Ops 与真实候选转接**：
   - 在新鲜库上运行 `python scripts/zhihu_ops.py hotspots --collect --limit 30 --timeout 8 --trendradar-db <2026-12-20.db>`（2026-12-19T16:42:17Z 左右）：`zhihu-hot` HTTP 500 `SOURCE_UNAVAILABLE`；`trendradar-sqlite` ok 20 行、非 stale、`schema=trendradar-v6/news_items`；`hotspot_route` 拒绝 18 条 `NO_ACCOUNT_TERM`，保留 2 条 `OBSERVE` 候选观察；`hotspot_candidates` 与 `observations` 均 2 条、去重后唯一；来源 `trendradar-sqlite`、采集时间 `2026-12-19T16:39:09Z`、收集时间 `2026-12-19T16:42:17Z`、`origin=public_hotspot_export`。
   - 真实候选两项：`https://www.zhihu.com/question/2117572483922633444`《如何看待诺奖得主 David Baker 用 AI 自查实验室论文，结果发现 4 篇有问题的论文？》与 `https://www.zhihu.com/question/2117276225890807907`《网传「本质哥」张林患双相情感障碍，真实情况如何？AI 行业极速内卷，会给从业者带来怎样的心理压力？》。二者 `discover` 均为 `OBSERVE`，缺 `existing_answers/evidence_urls/unanswered/owner_contribution/reader_need`，`risk=unknown`；尝试 `zhihu_ops.py start --select` 被拒绝（exit 4 `this observed question is not ready to answer`），未创建项目。故真实候选可进入研究观察队列，但**不能自动交接到正式图文项目**。
   - Editorial Ops 真实导入：把原输出 JSON 复制到 ignored `.local/zhihu-fresh-editorial-20261220/`，运行 `editorial_ops.py init` 与 `import-hotspots --input ... --topic fresh-hotspot-20261220 --account x-superplay-zhihu-pilot`，结果 `added=2, skipped=0`；`signals.csv` 记录两个真实问题 URL/标题/采集时间；`plan` 显示 `ADVISORY_ONLY: 0 variants`，未生成 `ContentIntent`、图文项目或成品。此前旧库过期拒绝与回归测试仍有效。
   - 五个公开候选的公开资料/大纲已在前轮准备并继续保留（推荐 A 仍待 Owner 确认）；本轮未改代码，未再次运行三宿主（保留前轮只读启动/恢复证据，完整项目仍 `PARTIAL/BLOCKED`）。

### 2026-12-20 续作：七个候选比较与 A 题推荐（无代码改动；代码候选 `9641d5e2`）

1. **本轮范围与状态**：只在 PR #353 当前分支 `fix/296-zhihu-audit-gaps` head `a245ed5b7f5f9666e2e97aed5994aa2fdbbe8808` 上补文档；代码候选仍 `9641d5e21fda404a1bad7dfed2bcb2292fc832ca`。未重复运行已验证的 TrendRadar 采集、Editorial Ops 导入、三宿主只读启动/恢复或专项回归测试，未改代码；未签研究、未登录、未付费、未投递、未发布。`main` `1d1d78de`、#285 `0f9da7ac` (CLEAN)、#286 `1d3479e8` (UNSTABLE) 沿用前节。
2. **比较对象**：既有五个公开候选（A–E，`origin=public_search_result`，直接知乎页 HTTP 403，仅有 Owner Spec 摘要或公开搜索/二手转载摘要）与 2026-12-20 新鲜 TrendRadar 真实候选两条（F、G，`origin=public_hotspot_export`，仅有标题/URL/排名/时间元数据及 `crawl_count=1`）。比较维度：账号定位与受众、读者需求、证据可获得性、原创增量及本人依赖、时效/竞争、风险。完整对照表、来源限制和 A 题证据/大纲保存在 ignored `projects/_local/zhihu-research-20261220/research-notes.md`（未提交，不含私有数据）。
3. **推荐 A**：《Codex可以100%正式接管所有编程工作了吗？》`https://www.zhihu.com/question/1999136031413384196`。定位最贴合 AI 工具提效/技术科普与 AI 应用开发者受众；“100% 代码生成 ≠ 100% 工作接管”切口清晰；可查一手公开来源：OpenAI《Harness engineering》（2026-02-11：内部 beta 实验约 100 万行/1500 PR、0 行人工代码，同时明确仓库特定、前期环境投入、不保证推广、长期架构未知，原则 “Humans steer. Agents execute.”）、OpenAI《Introducing Codex》（2025-05-16：研究预览、需人工审查/验证所有生成代码、页面注明部分过时）、Anthropic《Building effective agents》（2024-12-19：workflow 与 agent 边界、先简单、成本与错误累积）；ReAct 仅可选背景。限制不变：A 的问题页与同题回答 `.../answer/2017030752542400599` 直接页仍 HTTP 403，回答正文/票数/排序/完整回答列表/问题当前补充 **unknown**，Owner Spec 摘要仅“框架优化的成功与失败”；`owner_contribution` 留空、`risk=unknown`，需 Owner 真实经历与当前页面核实。
4. **其他候选结论**：B 依赖 Owner 大量真实日常记录、公开证据弱且易清单化；C（Agent 核心/Prompt）与 D（RAG）是技术备选，但需 Owner 真实 Agent 工程/评测或 RAG 实验数据，否则易泛化；E 与 C 重叠且公开回答较早；均竞争/当前热度 **unknown**。
5. **两条新鲜真实 TrendRadar 候选**：
   - **F** `https://www.zhihu.com/question/2117572483922633444`《如何看待诺奖得主 David Baker 用 AI 自查实验室论文，结果发现 4 篇有问题的论文？》（rank 12，`2026-12-19T16:39:09Z` 采集，`crawl_count=1`、单来源、无 rank history）。启发式 `OBSERVE` 总分 3.65，仅匹配账号词 “AI”，`audience_value=0`，`evidence_availability=3.0`（“report with no primary artifact”），`originality_potential=2.0`，freshness 10，non-repetition 10；账号方向为 AI 工具提效/Agent/RAG 工程，AI for Science/科研诚信领域匹配弱。未能定位实验室声明、论文清单或期刊/出版商通知；2026-12-19T17:52Z 左右公开搜索无结果且 MiniMax 返回额度上限错误（未付费升级）。事实、已有回答、竞争、风险均 **unknown**；不作首题，保留 OBSERVE。
   - **G** `https://www.zhihu.com/question/2117276225890807907`《网传「本质哥」张林患双相情感障碍，真实情况如何？AI 行业极速内卷，会给从业者带来怎样的心理压力？》（rank 16，同为 2026-12-19T16:39:09Z 采集、单来源）。含具名个人健康“网传”信息；Agent 不检索、不推断、不重复个人诊断；账号无心理健康/医学专业定位，隐私/伦理/平台风险高，现有回答与事实 **unknown**；不作首题，保持 OBSERVE（可由人工标 SKIP）。如 Owner 要写 AI 行业压力，应另选不含个人健康传闻且来源可核查的题目。
6. **分类边界（未改变 0/15）**：
   - **已验证的真实热点候选交接**：新鲜 TrendRadar 库 → `zhihu_ops hotspots` 2 条真实 `OBSERVE` → Editorial Ops `added=2`，仅观察线索；`start --select` exit 4、未创建正式图文项目或成品。
   - **尚未完成的真实内容与平台验收**：首个真实回答/文章/想法、真实评论、T+7/14/30 指标、授权 X 资产/跨平台案例、三宿主交互式完整项目起稿/恢复、真实平台发布。
   - **仍需处理的工程或权限问题**：官方热榜/搜索/已有回答 API 与账号 ACL/额度/费用；外部事实自动监测（仅本地快照 `pin/recheck`）；语义级内容/评论审查与查重（启发式仅为提示）；三宿主交互式完整流程与环境警告；`zhihu-hot` 仍 HTTP 500。
7. **下一步仅需 Owner**：亲自打开 A（或改选）当前知乎页面核实问题补充/完整回答/竞争；确认选题、真实经历/`owner_contribution`、原创判断、可公开范围、`owner_fit`、证据链接与 `risk=low`。确认后 Agent 才运行 `discover`、创建本地回答项目、准备 claims/预研究材料；正式母稿前等待本人具名签署预研究。当前真实平台 15 格仍 **0/15**，判定非 OK。

## 4. 验收深度定义（原文）

- **L1 需求与架构验收**：需求覆盖、模块职责、复用关系、平台能力边界清楚。
- **L2 工程实现验收**：代码、Skill、配置、路由、异常处理、正反例测试真实存在。
- **L3 本地端到端验收**：真实选题输入、研究、原创内容、本地成品及审核流程能够贯通。
- **L4 真实平台验收**：真实账号、合法接口、原生编辑器、实际成品、人工发布及真实数据。
- **L5 持续运营价值验收**：持续创作、用户反馈、成本分析、跨平台复用及经验驱动的实际改进。

## 5. Z001–Z100 逐项独立结论

> 下表的“要求”列为原始验收标准原文；“独立结论”按验收深度与统一状态标注。`NEEDS_OWNER_ACTION`、`BLOCKED`、`NOT_RUN`、`INSUFFICIENT_DATA` 不等于工程通过。本轮工程侧证据以固定代码候选 `9641d5e2`（含 `9dc3d71c` TrendRadar 修复）及本报告 §3 各轮修复/验证为准；本轮之后的提交仅补录文档/CI 文字。

| 编号 | 要求（原文） | 独立结论（深度/状态） | 实现位置或调用链 | 验证方法、实际结果与证据 | 剩余问题/责任方 |
|---|---|---|---|---|---|
| Z001 | 有明确的知乎账号定位、目标受众及价值主张 | L1 PARTIAL | `config/accounts/zhihu/x-superplay-zhihu-pilot.json` → `load_profile` → `zhihu_ops profile` | 配置含 mission/promise/core_audience；`identity_status=LOCAL_PILOT_NOT_BOUND`；profile CLI 与 test_registry 通过 | 本地提案不等本人确认定位；定位确认由本人完成 |
| Z002 | 内容方向覆盖 AI 工具提效、赚钱与商业实践、技术科普及个人成长 | L1 PASS | 同上 content_pillars | 四个 pillar 明载；profile CLI 输出可核对；test_zhihu_ops 通过 | 真实内容仍需本人创作 |
| Z003 | 明确 X 与知乎的差异化运营目标及共享关系 | L1 PARTIAL | 独立 DNA + `docs/ZHIHU-NATIVE-OPS.md` | runbook 说明同属 GRAPHIC_TEXT、独立规则、不改变 X；但未写出 X/知乎具体目标差异 | 本人补充两平台目标差异；工程无阻断 |
| Z004 | 真实用户需求、商业价值和专业信任优先于单纯粉丝数量 | L1 PASS | DNA mission/promise + `zhihu.candidates` | 发现逻辑按主题匹配/风险/增量，不含粉丝或热度门槛；test_zhihu_ops 通过 | 真实运营按此执行由本人负责 |
| Z005 | 有运营时间预算、阶段目标及停止条件，不挤占核心求职任务 | L1 PARTIAL | DNA `pilot.experiment_suggestion_only` / `pilot.stop` | 配置 30 天、30 分钟建议与停止条件；明确为建议值 | 预算、阶段目标、求职优先级须本人确认；到期复盘由本人负责 |
| Z006 | 核查知乎官方开放平台、CLI、MCP 的真实能力及限制 | L1 PARTIAL | `docs/ZHIHU-NATIVE-OPS.md` 选型表；上游固定 `420a19d` 只读核对（含官方 `POST /openapi/publish` 文档） | 官方文档列出开放平台/网关 MCP/额度/价格；固定提交文档记录发布 OpenAPI 需 App Key/Secret + HMAC 与账号授权；账号 ACL/额度/价格未实测 | 本人登录核对官方权限/额度/费用；未建立或调用 API 适配器 |
| Z007 | 核查 ZhihuSync 的内容类型、格式、校验、预览和发布能力 | L2 PARTIAL | 隔离复现 `420a19d` 的 `zhihu-validate/scripts/finalize_validate_json.py`（SHA-256 `6ad6940c…`）；runbook 记录 | 前轮 2026-12-19 隔离临时目录运行（本轮未重跑）：article/question/pin 退出 0；answer 退出 3（`type must be one of: article, question, pin`）；非法 JSON 退出 2；失败时旧 `latest.json` 字节不变。根目录无 LICENSE，不内嵌；浏览器预览与发布未运行 | 只证明固定校验脚本的本地 schema 行为，不证明远程草稿/发布；正式采用需本人评估许可并重跑留脱敏回执 |
| Z008 | 核查 Wechatsync、zhihu-search 等第三方项目的可复用能力 | L1 PASS | runbook 选型表 + 外部仓库核对 | GitHub API：Wechatsync GPL-3.0；zhihu-search LICENSE 为 SATA 2.0；两仓仍在维护；文档说明边界 | 真实使用需另行许可评估；不作为默认通道 |
| Z009 | 对候选项目的维护状态、许可证、费用、安全性、稳定性进行评估 | L1 PARTIAL | runbook 选型表 + 固定提交核对 | 维护时间/许可证已核对；官方发布额度/价格、当前账号权限、稳定性无实证；标注未知 | 费用/稳定性需真实环境验证；本人确认后再考虑接入 |
| Z010 | 形成采用、备选、借鉴、不采用的决策，并说明理由；不得仅凭 README 宣称集成成功 | L1 PASS | runbook 选型表 + `graphic-platforms.yaml` | 官方只读/人工导入优先，Third-party 备用，浏览器桥不采用；代码无未经许可的投递；配置改为 native_manual | 无真实账号权限，不宣称集成官方工具 |
| Z011 | 保持图文、视频两条生产主线 | L1 PASS | `config/platforms/graphic-platforms.yaml`、`graphic_specs.py`、registry | 知乎新增仅在 GRAPHIC_TEXT；视频/小红书未改；test_graphic_platform_scope/test_platform_registry 与 CI 通过 | 真实运营不改变双线边界 |
| Z012 | 知乎复用已有证据、文案、图片、审核、交付和治理能力 | L2 PASS（实现路径） | `zhihu_ops.start/resume/export` → `graphic_project` → `preresearch` → `claim_evidence`（SourceArtifact/ClaimLedger）→ `copy_review` → `graphic_offline`/`graphic.package`/`media.rights_gate`/`multichannel`；`editorial_ops.account_allows` | 代码实际导入调用；test_zhihu_ops 覆盖合成整链、claim evidence、权利与指纹；dev_check 通过 | 真实内容与真实平台由本人 |
| Z013 | X 与知乎保留独立的平台原生规则，不相互污染 | L2 PASS；宿主盲测未做 | 知乎独立 DNA 子目录；`zhihu.py`/`zhihu_ops.py`；X 路由与账号扫描测试 | test_zhihu_ops 验证 X 账号/视频账号/路由未被改动；generic bridge 拒绝知乎；profile 隔离 | 三宿主同请求盲测由本人/宿主完成（Z092/Z094） |
| Z014 | 不重复建设已有工作流、数据库、素材系统和审批系统 | L2 PASS | 无新服务/新数据库/新审批表；复用现有项目、Bundle、media ledger、Editorial inbox、learning CSV | diff 仅新增知乎入口与平台适配；tests/shared suites 通过；无新 schema 注册表 | 后续若接官方 API 须继续复用共享门 |
| Z015 | README、架构文档、平台注册表、Agent 规则和实际运行行为一致 | L2 PASS（仓库层） | README/ARCHITECTURE/CURRENT-STATE/INDEX/registry/AGENTS/CLAUDE/RUNBOOK/TEST-PLAN；`platforms.py route` | 文档检查、i18n、freshness、skill references 通过；CLI route 输出与文档一致；test_platform_registry 通过 | 真实宿主加载行为未验（见 Z094） |
| Z016 | 知乎具有独立账号身份、语言、受众和内容方向 | L2 PASS | `config/accounts/zhihu/x-superplay-zhihu-pilot.json` → `current_profile` | 独立 slug、language zh、受众、四 pillar、formats answer/article/pin；test_zhihu_ops 通过 | 本地 pilot，不是已绑定账号；账号绑定由本人 |
| Z017 | 能够配置内容价值主张、表达风格及专业边界 | L1 PASS | DNA mission/promise/decision_question/not_doing | 配置字段可编辑并被 `load_profile` 读取；profile CLI 输出 | 真实表达风格校准由本人 |
| Z018 | X 和知乎共享个人品牌及真实经历，不强制共享平台表达风格 | L5 NOT_RUN | 无共享个人品牌/经历资产；DNA 声明只用本人认可真实故事 | 仅配置说明；无跨平台实证 | 本人确认共享身份/真实经历；未建立跨平台历史资产 |
| Z019 | 账号策略变更能够被实际创作和选题流程读取 | L2 PASS | `current_profile` → `discover` keywords/指纹；`native_context.profile_sha256` → brief/route_context/resume/export | 修改配置会改变指纹并使旧项目 `STALE_PROFILE`；test_zhihu_ops 验证；discover 读取新关键词 | 既有项目无 rebind 命令，需新建 slug；由工程/本人决定是否补 |
| Z020 | 修改知乎账号配置不会意外改变 X 的运营规则 | L2 PASS | 知乎配置在 `config/accounts/zhihu/`；`iter_accounts`/`list_account_slugs`/`video_accounts` 排除；X 路由不变 | test_zhihu_ops 断言账号扫描与 X route 不变；test_account_* 通过 | 本人改配置后按需复核 |
| Z021 | 支持获取真实知乎热榜、问题推荐及搜索结果 | L2 PASS（真实清单=公开 TrendRadar）+ L3 PARTIAL / L4 BLOCKED（官方搜索/推荐/账号未接入） | `zhihu_ops hotspots --collect --trendradar-db` 复用只读 `TrendRadarSqliteAdapter` + `hotspot_route`；pilot allowlist 含 `zhihu-hot`、`trendradar-sqlite`；SQL 平台过滤、stale/缺失/URL 边界 | 2026-12-20 现有 `router_schedule.py run` 成功生成新鲜 `2026-12-20.db`（254 行、20 知乎问题行、20 唯一 URL）；`hotspots --collect --limit 30 --timeout 8 --trendradar-db` 得到 2 条真实 `OBSERVE` 候选、18 条 `NO_ACCOUNT_TERM` 拒绝、`stale=false`；`zhihu-hot` 仍 HTTP 500；旧 `2026-11-11.db` 25 条知乎行全部 `STALE_SOURCE` 拒绝；未冒充官方搜索/推荐 | 官方热榜/搜索/推荐权限/额度仍缺；真实候选待 Owner 选定；不把列表过滤当站内搜索 |
| Z022 | 支持根据 AI、工作、学习、商业等主题进行主动搜索 | L4 BLOCKED | 无官方搜索适配器；`zhihu-hot`/`trendradar-sqlite` 均 `LIST_ONLY`，本地按账号词过滤；新鲜 TrendRadar 仅能提供预排榜单单过滤，不是站内搜索 | 未调用官方搜索；未获账号权限/额度；20 条知乎清单经本地过滤得 2 条候选；无法做关键词站内搜索 | 本人授权官方接口与额度后再实现/验证；当前不可称支持站内搜索 |
| Z023 | 支持获取已有回答或官方提供的回答摘要 | L2 PARTIAL | `existing_answers` 只接受同题 URL + 人工核对摘要；`TrendRadarSqliteAdapter` 只返回标题/URL/采集时间，不提供回答正文 | 同题 URL 校验、跨题拒绝在 test 通过；摘要由人工填入；无抓取或账号读取；5 个候选直接页 HTTP 403，前两个既有回答正文未独立核对，后三个仅有转载摘要 | 官方摘要/真实回答获取由本人授权；竞争分析需本人核实当前页面 |
| Z024 | 能够复用现有热点发现机制以及 X 研究结果 | L2 PASS（共享机制）/ L5 NOT_RUN | 复用 `contentops.routing.hotspot_route`、`TrendRadarSqliteAdapter` 与 `editorial_ops.import_hotspots`（知乎账号路径）；`zhihu_x_assets` 可只读索引授权本地 X 记录 | 测试覆盖 source plan/离线导入/错账号/editorial import；本轮新鲜真实输出直接导入 Editorial Ops `added=2`（仅观察）；X 索引/导入测试通过但无真实 X 资产 | 真实 X 研究资产与跨平台前后对照未运行；不读取默认私有目录 |
| Z025 | 搜索结果具备来源、链接、获取时间及去重机制；失败时不伪造数据 | L2 PASS | `zhihu.candidates` / `zhihu.text` / `https` / `_stamp` / `unique`；`ORIGINS` 含 `public_search_result`；TrendRadar 只读行保留平台/抓取时间、`STALE_SOURCE`/`SOURCE_UNAVAILABLE_STATE` 状态 | 2026-12-20 新鲜库 20 个知乎行全为唯一问题 URL、20 唯一标题；`hotspot_candidates`/observations 各 2 条，`source_id=trendradar-sqlite`、`published_at=2026-12-19T16:39:09Z`、`collected_at=2026-12-19T16:42:17Z`、`origin=public_hotspot_export`；旧库 stale 拒绝；tests 验证 URL/时间/来源/去重/冲突/STALE/缺失；未伪造热榜或 ANSWER | 真实数据输入与限制说明由本人核对；公开搜索/TrendRadar 清单不等于官方站内搜索或平台授权 |
| Z026 | 判断问题与目标受众、账号定位的匹配程度 | L2 PARTIAL | `zhihu.candidates` 标题关键词仅为提示（`matched_terms`/`keyword_hints_only`），以 `question_detail`/`reader_need`/`owner_fit` 与账号定位匹配说明补充；关键词不再单独决定 | test：无关键词+owner_fit+实质字段齐全→ANSWER；无关键词且无 owner_fit→OBSERVE；缺 reader_need 进入 missing | 语义匹配与最终适配由本人确认；关键词只是提示 |
| Z027 | 分析现有回答质量、竞争情况及尚未解决的问题 | L2 PARTIAL | `existing_answers` 人工同题摘要 + `unanswered`/`reader_need` 记录缺口；不自动抓取/核验摘要；review 以词项包含度提示重复 | test 验证字段缺失→OBSERVE/missing；review `REPETITION_SIGNAL` 反例；5 个公开候选仅有公开搜索/二手摘要，直接页 403，无完整竞争分析 | 真实公开摘要/竞争判断由本人填；自动竞争分析未实现 |
| Z028 | 判断本人是否具备真实经验、可靠证据和原创增量 | L2 PARTIAL | `owner_contribution`/`evidence_urls` 必填，`owner_fit` 说明定位匹配；review 检查草稿是否体现本人增量 | test 验证缺增量/证据拒绝；review `ORIGINAL_INCREMENT_MISSING`；公开候选均未代填 `owner_contribution`，不验证经历真实性 | 真实经历与贡献由本人填写/确认，不得代签 |
| Z029 | 输出 ANSWER、OBSERVE、SKIP 等明确决策与简洁理由 | L2 PASS | `zhihu.candidates` 三态决策、理由与 `missing` 缺项列表 | 正反例 test 覆盖 ANSWER/OBSERVE/SKIP、缺项与关键词提示语义；5 个真实候选经 `discover` 均 OBSERVE（缺 owner_contribution、risk=low） | 真实题选择由本人确认 |
| Z030 | 不仅依据热度筛选，不虚构曝光预测，不强制回答数量 | L2 PASS | 候选结构无热度/曝光预测/数量强制；risk high → SKIP | test 验证高风险 SKIP，结构仅含匹配词/理由/来源；无预测字段 | 持续真实运营由本人 |
| Z031 | 复用 SourceArtifact、ClaimLedger 和 Content Bundle 等已有能力 | L2 PASS（工程）/ L3 NEEDS_OWNER_ACTION | 新增 `src/contentops/workflow/claim_evidence.py` 复用 `SourceArtifact`/`ClaimLedger`；`zhihu_ops start` 初始化模板，`export`/`graphic_offline.read_current` 校验，`copy_review` 指纹包含 claims；`handoff.json` 记录 ledger SHA | 正反例：有效引文 VERIFIED；缺引文/权限 NONE/越界路径/SHA 不符/空 claims INVALID；篡改 claims 使旧审批失效或导出被拒；合成整链 export 记录 claim_evidence VERIFIED | 真实知乎 claim 与来源字节快照须由本人填写并核对 |
| Z032 | 支持官方文档、GitHub、论文、实际实验等证据来源 | L2 PARTIAL | evidence-pack/预研究/Bundle 接受 https/repo://；claim evidence 冻结官方文档/代码/论文摘录；review 提示无依据句子 | 模板/解析/claim 校验与 `UNSUPPORTED_CLAIM_SIGNAL` 正反例通过；无真实论文/实验采集或真实知乎证据包 | 实际论文/实验来源由本人选择并填摘要 |
| Z033 | 事实、个人观点、合理推断及未验证信息明确区分 | L2 PARTIAL | 草稿模板提示事实/判断分离；claim ledger 要求逐字引文；review 对研究/数据型句子要求链接或 claim id | 工程要求引文/链接可核，未自动区分观点/推断；无真实知乎稿 | 真实知乎稿由本人审查；工程可后续细化 |
| Z034 | 不虚构使用体验、收入、实验结果或个人经历 | L2 PARTIAL | 模板/复制审查/具名审批；`zhihu_review` 检查量化/研究型句子引用与本人增量提示；`native_body` 不生成内容 | 未发现自动生成/伪造路径；无自动识别虚构真实经历；test 覆盖 AI 声明与结构门 | 本人对真实经历负责；真实稿待审 |
| Z035 | 核心事实变化能够触发关联内容的重新校验 | L2 PARTIAL | `claim_evidence.pin/recheck` 固定/核对本地来源快照 SHA；`copy_review` 指纹纳入 claims 与 `claims/sources/*` 字节；导出拒绝失效审批 | test：修改 draft/ledger/来源快照后审批失效、recheck 报 CHANGED、旧审批/导出被拒；不轮询外部网页。评估 changedetection.io（Apache-2.0，维护中）但未接入：变化提醒不等于事实核验 | 外部网页主动监控未实现；核心外部事实变化须本人重新取证、pin/recheck 并重审；不默认新增监测服务 |
| Z036 | 支持针对指定知乎问题进行回答创作 | L3 NEEDS_OWNER_ACTION | `zhihu_ops start --format answer --select` → `graphic_project` → `resume` → `export` | 合成真实形状整链通过测试；5 个公开候选已完成公开资料与大纲预备但均 OBSERVE（缺本人经历/风险）；2026-12-20 新鲜真实 2 个候选同样 `OBSERVE`，`start --select` exit 4 拒绝、未创建项目；尚无真实初稿 | 本人选择真实问题、确认经历/风险、签研究、写稿；不必等其余 99 项 |
| Z037 | 支持独立主题的知乎长文创作 | L2 PASS | `zhihu_ops start --format article --title --source` → article 导出 | test 合成 article 链通过；导出 title/summary/cover/body；无真实文章 | 真实文章与平台元数据由本人验证（见 Z057） |
| Z038 | 支持适合短观点表达的知乎想法 | L2 PASS | `zhihu_ops start --format pin` → `zhihu-pin.txt` | test 合成 pin 链通过；限制为项目轻量规则（350 字/9 行）；无真实想法 | 真实想法由本人创作/发布验证 |
| Z039 | 内容包含本人真实判断、经验、实验或原创转化，不仅是第三方信息复述 | L3 NEEDS_OWNER_ACTION | `start` 要求 `--thesis`；`zhihu_review` 检查草稿是否体现 `owner_contribution` 与核心论点；复制审查由具名人工 | 工程仅能给词项/结构信号，无法自动证明原创/真实经历；合成测试通过；无真实稿 | 本人真实判断/经验与审查由本人完成 |
| Z040 | 创作过程中可以进行修改、审核和恢复，且最终内容符合对应形式的需求 | L2 PASS | `resume`、修改 draft、`copy_review.decide_graphic_bundle`、`export` 不可变目录 | test 验证修改内容后旧包被拒、resume 状态、重复 export 字节一致；结构门分别覆盖答案/文章/想法 | 真实内容修改/审核由本人 |
| Z041 | 支持检索已有 X 研究、原创帖子、长文和相关素材 | L2 PARTIAL / L5 NOT_RUN | 新增 `zhihu_x_assets.index_x_assets`/`zhihu_ops x-assets`：只读索引指定本地 X 项目的 `posts/*.json`、`longform/*.json`、`assets/`、`sources/` | fixture 测试覆盖查询命中/未命中、相对路径与无绝对路径、缺失目录拒绝；输出 `read_only/network_used=false`；无真实 X 项目内容 | 真实授权 X 资产未提供；默认不读取私有目录 |
| Z042 | 支持将 X 长文转化为针对具体问题的知乎回答或文章 | L5 NOT_RUN | 可用 `x-import` 将授权 X 长文记录冻结为研究引用，或 `start --source` 引用来源后人工改写；无自动转换 | 工程索引/导入测试通过；无真实 X 长文→知乎流程或适配证据 | 本人授权真实 X 长文样本并人工完成中文语境适配；仍禁止机械翻译复制 |
| Z043 | 支持从 X 短帖及互动中提炼知乎原创选题 | L5 NOT_RUN（工程检索路径可用） | `x-assets` 可检索授权 X 短帖记录；无互动数据入口 | 检索测试仅合成 fixture；无真实短帖/互动样本 | 本人授权样本后人工提炼选题并验证 |
| Z044 | 共享内容保留原始来源、原创身份、资产版本及证据关联 | L2 PARTIAL | Bundle/source_refs、assets SHA-256、`x-assets/manifest.json`（source_ref/imported_path/bundle_ref/sha256）保留溯源 | 导入测试验证 manifest 不含绝对主机路径、Bundle 追加 `repo://...#citation-only`、重复导入幂等；无真实跨端资产 | 真实跨端版本/来源关联由本人验证 |
| Z045 | 不机械翻译或复制 X 成品；知乎内容须完成中文语境和用户需求适配 | L5 NOT_RUN | `zhihu.native_body` 要求知乎原生结构；无自动翻译/适配检查 | 仅有结构门；无真实适配成品 | 本人/宿主完成中文语境适配与审核 |
| Z046 | 知乎真实问题可以形成 X 原创选题 | L2 PARTIAL / L5 NOT_RUN | 新增 `zhihu_ops x-topic`：从回答问题 URL 或已公开发布的文章/想法 URL 写 `handoff/x-topic-candidate.json`（不自动路由 X、禁止照搬/机械翻译） | 测试验证问题/公开 URL 校验、未来时间/非知乎 URL 拒绝、artifact 写入；无真实题→X 原创流程 | 本人使用既有 X 原创入口选题、写作并留前后对照 |
| Z047 | 知乎评论中的有效观点、反馈和需求能够进入共享研究资产 | L2 PARTIAL | `comment_advice/comment_batch` 分析脱敏评论正文并给行动/草稿建议；`editorial_inbox` 仍为手工观察入口（知乎账号） | 测试覆盖评论信号、占位草稿、批量、无发送/无买家认定；合成 inbox/binding 可运行；无真实评论 | 真实评论由本人授权提供；X 侧消费仍待真实案例 |
| Z048 | 同一主题能够产生 X、知乎各自适配的原生成品 | L5 NOT_RUN | 共享 Bundle 理论可复用；无实际双成品 | 无真实同源双成品证据 | 本人/宿主完成同一研究双平台原生成品 |
| Z049 | 内容资产具有可追溯关系，避免重复研究和重复创建 | L2 PARTIAL | Bundle id/source id/sha256、copy review 指纹、immutable export、`x-assets/manifest.json` | 工程内指纹/来源可追溯；无跨平台去重或真实重复研究案例 | 跨平台重复检测与真实追踪由本人/后续工程 |
| Z050 | 至少通过一个真实案例证明跨平台学习成果实际改变了后续内容 | L5 NOT_RUN | 无真实案例 | 未运行；无前后对照 | 本人真实运营积累案例 |
| Z051 | 支持复用已有原创图片、技术架构图及真实截图 | L2 PARTIAL | 图片权利/哈希/ALT 门沿用；`x-assets` 可索引授权 X 项目图片并冻结到研究目录 | 合成图片门与 X 资产索引测试通过；无真实 X 原图或架构图样本 | 本人提供已授权真实图片并验证展示 |
| Z052 | 复用现有程序化绘图、Easel、MiniMax、Codex 宿主生图和 ChatGPT 手动生图入口 | L2 PARTIAL / L4 BLOCKED | `graphic_project --image-channel`；本报告修复 `zhihu_ops start --image-channel` 透传 | 默认 existing；合成测试验证透传 programmatic；不触发生成/付费；无真实生图授权/环境 | 本人按月/按需授权具体生图入口；真实生成与 Easel/宿主验证未执行 |
| Z053 | 图片来源、版权、哈希、ALT 和 AIGC 属性完整 | L2 PARTIAL | `graphic/package.py`、`media.rights_gate`、`visual_task_input`、`graphic_offline.verify_images` | 合成图片验证 rights/license/hash/alt/aigc 字段；无真实知乎图 | 真实图片权利与 AIGC 标注由本人确认 |
| Z054 | 图片尺寸、清晰度、封面及正文位置符合知乎实际展示需求 | L4 NOT_RUN | 平台规格有项目/第三方值；未做真实编辑器/桌面 App 检查 | 无真实设备或平台展示证据 | 本人在知乎编辑器桌面/App 检查并留指纹/时间 |
| Z055 | 生成可实际打开的图文成品，并完成桌面端及移动端展示检查 | L3 PARTIAL | `zhihu_ops.export` 生成 body + `local-preview.html` | 合成导出文件打开为 HTML，test 验证；无真实内容、无桌面/移动端检查 | 本人用真实内容完成桌面/移动端检查 |
| Z056 | 回答能够针对指定问题，具有清晰、直接的回答结构 | L2 PASS | `question_url`/`selection` 绑定 + `answer_opening` 允许 `## 直接回答` 小节或直接回答首段，拒绝背景/前言/“这是一个关于…”/空标题/非回答块；review 主题相关仅为启发式提示 | test 覆盖自然直答首段、旧标题可用、长背景/前言/空标题/非回答块拒绝；合成整链通过 | 真实回答内容与结构由本人审核 |
| Z057 | 文章支持完整标题、正文、封面及平台实际需要的元数据 | L2 PARTIAL | article 导出要求 title/summary/cover；`zhihu_review` 额外检查 topic/audience/content_value/core_thesis、结构、论据链接与适用边界 | test 覆盖完整文章通过、缺元数据/缺证据/结构弱/无论点/无边界被指出；平台编辑器元数据未验 | 本人或真实编辑器验证知乎平台元数据/标签/封面规则 |
| Z058 | 想法符合短观点和轻量内容表达特点 | L2 PASS | `native_body` pin 项目规则 + `.txt` 产物 | 350 字/9 行及禁 Markdown 块的合成正反例通过；错误信息明确非官方硬限制 | 真实想法由本人验证 |
| Z059 | 图片、代码块、公式、引用、链接和表格在原生编辑器中正确展示或合理降级 | L4 NOT_RUN | `native_body` 检查 raw HTML/非 HTTPS 链接/内联图片；上游固定文档记录转换/HTML 安全规则；本地导出保留 Markdown/文本 | 仅合成/代码级与上游文档只读核对；未在知乎原生编辑器打开 | 本人在原生编辑器逐项检查；真实检查前不得判通过 |
| Z060 | 平台能力限制、格式规则和长度规则有可核验来源，不把项目建议值冒充官方硬限制 | L1 PARTIAL | `graphic-platforms.yaml`（basis: third_party/project）与上游固定文档只读核对 | 配置明确区分第三方/项目值；上游文档列出平台格式/长度/配置规则但未在真实编辑器核验；固定校验只检 schema | 本人核实当前官方编辑器规则；未知不得当合格 |
| Z061 | 内容通过真实性、原创性、相关性、表达质量和版权审核 | L2 PARTIAL / L3 NEEDS_OWNER_ACTION | `preresearch`、具名 `copy_review`、`rights_gate`、`multichannel` 与 `zhihu_review` 启发式预审；仅客观结构项为 blocking，语义/重复/无依据类为 review_required | 受控正反例：答非所问/无依据/复述/文章缺论证边界可出现提示；合理改写误判不阻断、关键词+链接空泛句漏判有测试；`content_quality_passed=false`、人工审核必需；无真实初稿 | 本人完成真实初稿质量/事实/版权审查；启发式不能证明语义/真实性 |
| Z062 | 已有回答的重复观点能够被识别，不进行低价值改写搬运 | L2 PARTIAL | `existing_answers` 摘要输入 + `REPETITION_SIGNAL`（词项包含度）为 review_required；引用/改写可能误判，同义改写可能漏判；人工审核最终判断 | test：重复已有摘要被标出且不自动阻断；改写加入增量不触发；非语义查重 | 自动语义查重未实现；真实对照由本人完成 |
| Z063 | 按真实创作过程执行知乎要求的 AI 辅助创作声明 | L2 PASS（记录）/ L4 NEEDS_OWNER_ACTION | `zhihu_native.ai_assistance` 仅本地记录；`export` 明确 `creation_statement_local_only=true`、`platform_declaration=OWNER_MUST_SET_IN_EDITOR`；未知拒绝导出 | test 验证未知拒绝、导出保留本地声明标记且不冒充平台声明；未替本人声明 | 本人在知乎编辑器核对/设置实际 AI 辅助与创作声明 |
| Z064 | 独立核查创作者激励与商业收益资格，不混淆发布资格与收益资格 | L1 PARTIAL | runbook 引用创作者手册/科技创作者指南/致知计划规则，区分发布、AI 声明与收益/创作资格；导出 `account_eligibility=UNKNOWN` | 文档明确资格边界；无账号资格核查或回执；不把项目字段当平台资格 | 本人核对账号发布/收益/致知计划资格与最新规则；不得混淆 |
| Z065 | 人工审批与内容版本、身份、指纹绑定；修改内容后旧审批正确失效 | L2 PASS | `copy_review.decide_graphic_bundle` 绑定 graphic-input/draft/research/assets；`validate_context` 绑定 profile/question | test 验证改 draft 后旧 export 被拒；共享测试验证资产/身份改动拒绝；STALE_PROFILE 测试通过 | 真实审批由本人具名完成 |
| Z066 | 支持生成完整的本地交付成品和预览 | L3 PARTIAL | `zhihu_ops.export` 写 body、`local-preview.html`、`handoff.json`、不可变目录 | test 合成三种形态均导出本地文件且重复导出一致；无真实三形态成品 | 本人用真实内容完成三形态本地成品 |
| Z067 | 对已验证支持的内容类型，复用合法的官方工具或现有草稿交付适配器 | L2 PARTIAL / L4 BLOCKED | `export` 仍标 `official_remote_draft=UNSUPPORTED`，只输出人工编辑器包；上游文档记录官方 `POST /openapi/publish`，本仓库未接入 | 代码检索/测试无外部写入；ZhihuSync 无许可证未内嵌；官方 API 需 App Key/Secret 与账号授权，未调用 | 本人核对账号 ACL/额度/费用并授权后才考虑接入；当前人工路径可用 |
| Z068 | 不支持的交付能力明确标记 UNSUPPORTED，提供人工操作路径 | L2 PASS | `zhihu_ops.export` 的 `official_remote_draft`、`native_editor`、`native_qc=NOT_RUN` | test 断言 `UNSUPPORTED`、人工编辑器目标、本地文件；无虚假投递 | 人工编辑器操作由本人执行 |
| Z069 | 登录、草稿投递、公开发布分别遵循授权边界；未知执行结果不得自动重发 | L2 PASS | 知乎模块无登录/网络/投递代码；export 写一次不可变、无重试 | 代码检索无外部写；test 验证 export 幂等/冲突拒绝；文档区分授权 | 登录/草稿/发布授权与执行均由本人决定 |
| Z070 | 只有人工确认公开发布并登记真实可访问 URL 后，才记录 PUBLISHED | L2 PASS（共享机制）/ L4 NEEDS_OWNER_ACTION | `editorial_inbox.bind-publication` → `publication_binding`；`platform_learning_loop` 的发布状态校验 | 合成验证 bind/lead 需要具名 reviewer 与 HTTPS URL；无真实知乎发布 URL，导出不改 PUBLISHED | 本人发布后登记真实 URL、版本与时间；未取得前不得称 PUBLISHED |
| Z071 | 支持分析本人回答、文章下的真实评论 | L2 PARTIAL / L4 NEEDS_OWNER_ACTION | `zhihu_ops comment --text/--input [--answer-file 或 --slug]` 接受本人脱敏评论并匹配原回答上下文；`editorial_inbox` 手工记录 | test 覆盖单条/批量、原回答匹配/未匹配、纠错未核实、无发送与 SHA；无真实评论 | 真实评论尚无，需本人提供授权样本 |
| Z072 | 能够区分真实问题、纠错、专业讨论、普通反馈及垃圾评论 | L2 PARTIAL | 确定性关键词 `signals/suggested_kind` + 原回答词项匹配 `context`（matched/unknown）；显式人工 `kind` 优先；不冒充语义分类 | test 覆盖问题/纠错/讨论/反馈/垃圾信号、上下文匹配与未匹配 unknown | 真实评论分类与上下文判断由本人确认 |
| Z073 | 对值得互动的内容提供有实际增量的自然回复建议 | L2 PARTIAL / L4 NOT_RUN | 对需回复文本生成 `reply_draft`：匹配原回答时引用对应段落并带 `<待本人…>` 占位；纠错 `verification_status=NOT_VERIFIED` | test 验证追问引用原回答、纠错先核对、未匹配保持 unknown/占位、OBSERVE/SKIP 无草稿、outbound=false；无真实评论 | 真实评论需本人提供并修改草稿；不能自动声称已核实/已回复 |
| Z074 | 支持多轮交流判断，能够识别何时继续、何时结束 | L2 PASS | `comment_advice` 的 `question_unsolved`/`added_value`/`exchange_ended` | test 验证 spam→SKIP、correction→REPLY_SUGGESTION、讨论结束→OBSERVE；人工判定 | 真实多轮由本人决定 |
| Z075 | 不强制互动数量、不批量自动回复、不制造虚假互动 | L2 PASS | `comment_advice` `manual_only=true`、`outbound=false`；无发送代码 | test 断言 false/false；代码无互动 API；无数量门槛 | 真实互动由本人手动执行 |
| Z076 | 能够从问题、回答、评论及交流中识别真实用户痛点 | L5 NOT_RUN | discover/inbox 可记录人工观察；无真实数据 | 无真实问题/评论样本；无需求识别实证 | 本人在真实运营中提供样本并判断痛点 |
| Z077 | 区分普通兴趣、明确需求、商业意向及实际付费行为 | L5 NOT_RUN / L2 PARTIAL | inbox category（question/pain/request/criticism/...）+ `buyer_verified=false` | 手工类别与 lead 信号检查存在；无付费行为数据或真实验证 | 本人记录真实意向/付款证据；不得把阅读当付费 |
| Z078 | 需求结论关联真实来源，不从阅读量直接推断购买意愿 | L2 PARTIAL | `editorial_inbox.validate` 校验 HTTPS 来源与时间；lead 要求 consent/reviewer | test/合成链验证来源与审批；无真实运营验证 | 真实需求来源由本人提供并核对 |
| Z079 | 能够将有价值的重复需求反馈至已有商业策略体系 | L2 PASS（合成路径）/ L5 NOT_RUN | `editorial_inbox.promote` → `handoff_lead` → `editorial_feedback.lead` | 合成验证：知乎账号/platform 可生成 `REVIEW_REQUIRED` OPC lead，`paid_demand_verified=false`；test_editorial_inbox/feedback 通过 | 真实知乎需求 handoff 由本人授权/确认；不自动外发 |
| Z080 | 不未经授权开展营销、私信推广或建立不必要的用户画像数据库 | L2 PASS | 无营销/私信/自动发送代码；无新用户库；仅本地 CSV 记录 | 代码检索无 outbound；test 断言 `outbound=false`、`paid_demand_verified=false`；无新 DB | 任何对外营销/私信须单独授权，不属本轮 |
| Z081 | 支持通过已授权的官方接口或人工方式记录真实创作数据 | L2 PARTIAL / L4 NEEDS_OWNER_ACTION | `platform_learning_loop` 本地 CSV；知乎账号可作 platform/account 记录 | 合成验证 `platform_learning_loop.analyze` 接受 zhihu/answer 数据；官方 API 未接入；无真实账号数据 | 本人人工填真实指标或授权官方接口 |
| Z082 | 区分阅读、赞同、收藏、评论、关注等实际可获取指标 | L2 PARTIAL | runbook 明确知乎列映射（阅读/赞同/评论/收藏/分享/关注）；共享 CSV 列不变 | 工程字段映射已记录；未从真实知乎账号核对口径 | 本人确认账号可见指标口径后填真实值；缺失保持 UNKNOWN |
| Z083 | 支持 T+24H、T+72H、T+7D 等同龄内容观察窗口 | L2 PASS | `WINDOW_HOURS`（18–36h/60–84h/144–192h）；analyze 校验 | test_platform_learning_loop 通过；合成 T+24 数据可分析 | 真实观察窗口数据由本人采集 |
| Z084 | 支持按主题、内容形式、受众及实际投入时间进行分析 | L5 NOT_RUN / L2 PARTIAL | `platform_learning_loop.analyze` 分组含 platform/account/format/discovery_source/topic/window/founder_hours | 代码支持主题/形式/投入；无受众字段/真实知乎数据 | 受众维度与真实分析需本人运营数据 |
| Z085 | 未获取数据标记 UNKNOWN，不将缺失值视为零，不伪造运营结果 | L2 PASS | `platform_learning_loop._metric` 空值→None；分组报告 missing_interest；报告 data_origin 标注 | test_platform_learning_loop 通过；合成缺值得空/缺失计数而非 0；无自动预测 | 真实数据缺失时本人保持 UNKNOWN |
| Z086 | 支持 7 天、14 天、30 天运营复盘 | L2 PASS（工程）/ L5 INSUFFICIENT_DATA | `platform_learning_loop.py review --days 7/14/30` 复用本地 CSV；T+7D/T+14D/T+30D 同龄窗口、missing→unknown、重复/付费/错龄/晚于 as_of 处理 | `tests/test_platform_learning_loop.py` 18 项通过（含 7/14/30 窗口、缺失非零、重复/付费/错龄/as_of 过滤）；CLI smoke 生成 review-latest；无真实数据 | 本人按 T+7/14/30 填真实指标后再复盘；当前 INSUFFICIENT_DATA |
| Z087 | 支持分析高价值及低价值内容的可能原因 | L5 INSUFFICIENT_DATA | 共享 peers/experiments 机制存在；无知乎真实样本 | 无真实可比较观察，无法形成高低价值分析 | 本人积累真实数据后再分析 |
| Z088 | 支持单变量实验，避免把偶然流量当作因果规律 | L2 PASS（共享机制）/ L5 NOT_RUN | `editorial_experiments` 单变量 hook/title/cover 等 + 实验链接校验 | test_editorial_experiments 5/5 通过；无知乎真实实验样本；报告写明 observational not causal | 本人真实实验需授权/样本；不得宣称因果 |
| Z089 | 学习经验具有来源、适用范围、验证状态及失效条件 | L2 PARTIAL / L5 NOT_RUN | 沿用既有 X 经验/学习记录格式；知乎无真实经验条目 | 无知乎实证条目；仅结构与文档 | 本人在真实运营中记录来源/范围/失效条件 |
| Z090 | 新 Agent 会话能够召回有效经验，并证明其实际影响后续决策或内容 | L5 NOT_RUN | 无新会话前后对照；无真实经验条目 | 未运行；无证据 | 本人/宿主完成跨会话召回与改稿对照 |
| Z091 | 支持使用自然语言启动知乎各类运营任务 | L4 PARTIAL | `skills/zhihu-native-ops/SKILL.md`、`AGENTS.md`、`CLAUDE.md`、`platforms.py route` | SKILL 文件与路由存在；三宿主非交互新会话均能按自然语言读取该 Skill 与 5 个候选（Claude `SKILL_LOADED=是`、Codex/OpenCode 同）；未测交互 TUI/完整真实项目流程 | 宿主进一步实测完整知乎任务与人工交互；工程入口已存在 |
| Z092 | 能准确区分知乎与 X 的任务意图，加载正确的平台规则 | L2 PARTIAL | Skill description 明示不触发 X-only/无关任务；AGENTS/CLAUDE 分入口；平台配置隔离 | 静态路由与测试隔离通过；三宿主只读了知乎 Skill；未做同请求跨平台意图盲测 | 本人做宿主交叉意图测试；工程规则已分离 |
| Z093 | 按需加载当前任务所需内容，不重复调用无关 Skill 或读取大量无关文档 | L4 NOT_RUN | Skill 指示按步骤加载；宿主有 token/usage 输出但无完整工具调用轨迹统计 | 未测量上下文效率；只读探测不足以证明按需加载 | 宿主侧验证；当前只有约定 |
| Z094 | Claude Code、Codex、OpenCode 新会话能够完成任务启动及恢复 | L4 PARTIAL | 三宿主 CLI 均可用；仓库 Skill/候选可读；实际新会话与同 session resume 通过 | Claude Code 2.1.353（session `080dc96d…`）、Codex 0.179.0（thread `01a28eab…`）、OpenCode 1.19.6（session `ses_d71515f90ffeFtrfld776fqKrj`）均启动并 resume 返回 `SESSION_RESUME_OK`；Codex 有模型刷新/其他技能扫描/MCP 警告；未做交互 TUI、完整知乎本地项目起稿/恢复 | 需在三宿主分别实测完整项目启动/恢复/人工审核；仅只读探测不足以称完整 L4 |
| Z095 | 记录典型任务真实耗时、模型调用或可获得的消耗数据，能够定位效率瓶颈 | L5 NOT_RUN | 无业务耗时/模型消耗记录机制或真实运营数据；宿主探测返回 token/cost 仅测试 | 未测量真实知乎运营耗时或成本；宿主报告数字不能替代真实业务数据 | 本人真实运营后补数据；工程按需最小采集 |
| Z096 | 官方接口调用前核查权限、额度及费用，禁止未经授权扣费 | L2 PARTIAL | 知乎代码无官方接口调用；共享 billing guard 未触碰；文档要求调用前查权限/额度/价格 | 代码检索无付费/外部调用；无 ACL/额度实测 | 本人授权并核对官方额度/费用；未授权不调用 |
| Z097 | 密钥、登录态及真实私有运营数据不得进入 Git | L2 PASS | 无密钥/登录态代码；配置为公开 pilot DNA；测试不读私有数据 | `test_receipt_secrets.py` 29 通过；`check_subprocess_policy`/`repo_policy`/`dev_check` 通过；未读取 `.env`/登录态 | 真实评论/账号数据仍由本人放在 ignored/私有位置 |
| Z098 | 复用现有安全、审批、计费、素材权利及状态恢复机制 | L2 PASS | 复用 copy review、rights gate、media validation、不可变写入、profile/context 校验 | test_zhihu_ops 26/26（含 TrendRadar 只读/过期门与既有修复）、共享套件通过；无新付费路径 | 真实审批/登录仍须本人 |
| Z099 | 新功能具有正反例测试和实际运行证据，不能破坏 X 与其他图文、视频能力 | L2 PARTIAL | `tests/test_zhihu_ops.py` 26 项、`test_hotspot_sources.py` 53 项（含 TrendRadar 平台过滤/缺失/stale）、Editorial Ops bridge 与其他回归；dev_check 与同 SHA CI | 本轮代码候选 `9641d5e2` 的前轮测试均通过（26/53/72/10/21/16/23）；新鲜真实 TrendRadar 采集、Editorial Ops added=2、discover OBSERVE、start 拒绝 exit4 为实际 CLI 运行；#285 冲突处理 worktree dev_check 11/11；#353 同头 PR Checks 以最终 head 为准；真实平台 0/15 | 真实平台证据由本人积累；CI 不等于 L4 |
| Z100 | 需求、实现、测试、真实验收和未完成事项逐项对应，禁止通过修改状态或降低标准伪造完成 | L2 PASS | 候选 `docs/ZHIHU-V1-ACCEPTANCE.md` + 本独立报告 + `docs/ZHIHU-V1-REMAINING-WORK-SPEC.md`（含原生创作核查与最新复核） | 本报告逐项核对并区分固定代码 SHA、本地合成测试、真实平台 0/15 与阻断；修正 Z012 矛盾与 Z035 外部变化表述，记录启发式误判/漏判；不冒充 L4/L5 | 真实证据由本人完成；后续变更继续按层级记录 |

## 6. S01–S30 端到端场景验收

| 场景 | 验收内容（原文） | 独立结论 | 验证方法与实际结果 | 证据/剩余问题 |
|---|---|---|---|---|
| S01 | 新会话识别知乎运营任务 | L4 PARTIAL | 仓库有 Skill/路由；三宿主非交互新会话均按自然语言读取 `skills/zhihu-native-ops/SKILL.md` 与 5 个候选 | 交互 TUI 与完整知乎任务由本人/宿主补充实测；见 S29 |
| S02 | 从真实知乎热榜发现选题 | L3 PARTIAL / L4 BLOCKED | 2026-12-20 现有 TrendRadar 入口成功取得新鲜 `2026-12-20.db`（20 知乎问题行、20 唯一 URL、非 stale）并经 `zhihu_ops hotspots` 得到 2 条真实 `OBSERVE` 候选（18 条无账号词拒绝）；`zhihu-hot` 仍 HTTP 500；旧 `2026-11-11.db` stale 全部拒绝；无 Owner 选题 | 官方热榜/合法新导出仍需本人授权或验证；候选待 Owner 选择；历史库不当当前热榜；公开网页搜索仅辅助人工研究 |
| S03 | 根据指定主题搜索真实问题 | L4 BLOCKED | 无官方搜索适配器/额度；`zhihu-hot`/`trendradar-sqlite` 均为本地过滤列表，不称站内搜索；本轮 Agent 在仓库外做公开网页搜索并记录 5 个候选（OBSERVE） | 本人授权官方接口后实现/验证；当前不可称支持站内搜索 |
| S04 | 筛选多个候选知乎问题 | L2 PASS | test_zhihu_ops 覆盖多候选去重、风险/关键词/增量分支，决策 ANSWER/OBSERVE/SKIP；5 个真实候选经 discover 均 OBSERVE | 合成样本 + 公开候选研究；真实题由本人 |
| S05 | 分析已有回答及原创增量 | L2 PARTIAL | existing_answers 摘要 + unanswered/owner_contribution 人工填写；test 验证必填门；5 个公开候选仅有搜索/转载摘要，直接页 403 | 真实公开摘要/竞争对照与本人增量由本人填 |
| S06 | 正确拒绝低价值、高风险问题 | L2 PASS | test 验证 risk high→SKIP，缺匹配/回答/增量→OBSERVE，跨题/未来/污染输入拒绝 | 合成正反例通过 |
| S07 | 对选定问题开展证据研究 | L3 NEEDS_OWNER_ACTION | 预研究门/证据包共享；5 个公开候选已有公开资料、证据链接与大纲预备，均缺本人经历/风险确认 | 本人选择真实题、确认真实经历并签 pre-copy research |
| S08 | 针对指定问题制作原创回答 | L3 NEEDS_OWNER_ACTION | 合成 answer 从 start/resume/签审/export 全链通过；5 个公开候选及 2 条新鲜真实 TrendRadar 候选均 OBSERVE，`start --select` 拒绝、无正式稿 | 本人定题、写稿、审签；勿等全项完成 |
| S09 | 独立主题制作知乎长文 | L3 NOT_RUN | 合成 article 导出通过；无真实长文 | 在首个回答后按本人节奏做真实文章 |
| S10 | 制作符合平台特点的想法 | L3 NOT_RUN | 合成 pin 导出通过；无真实想法 | 真实想法由本人创作/发布 |
| S11 | X 短帖转化为知乎选题 | L5 NOT_RUN（工程索引可用） | x-assets 可检索授权 X 短帖；无真实短帖/互动样本 | 本人授权 X 资产后人工选题验证 |
| S12 | X 长文转化为知乎文章或回答 | L5 NOT_RUN（工程引用/索引可用） | x-import 可冻结授权 X 长文作为研究引用；无自动转换/真实适配 | 本人授权长文样本并完成中文原生适配 |
| S13 | X 原创图片跨平台复用 | L4 NOT_RUN | 合成图片门与 X 图片索引通过；无真实 X 原图 | 本人提供已授权 X 图片 |
| S14 | 同一研究形成 X 与知乎原生成品 | L5 NOT_RUN | 共享 Bundle 可用，但无同一研究双成品 | 本人/宿主完成真实双成品 |
| S15 | 知乎真实问题反哺 X 选题 | L5 NOT_RUN | 无真实案例 | 本人选定真实题后在 X 路由验证 |
| S16 | 完成图文质量、版权和原创性检查 | L2 PARTIAL | 共享复制审查、权利门、平台审计 + `zhihu_review` 受控正反例（提示类不阻断；误判/漏判有测试；不自动判质量通过） | 真实知乎稿人工审核未做；本人 |
| S17 | 生成可实际打开的本地预览 | L3 PARTIAL | `export` 生成 `local-preview.html` 合成可打开；无真实内容/设备检查 | 本人完成真实三形态预览检查 |
| S18 | 修改内容后旧审批失效 | L2 PASS | test 验证改 draft/claim ledger/来源快照后旧审批失效或 recheck 报 CHANGED；共享 copy review/asset 改动测试通过 | 外部网页不自动轮询（见 Z035）；本人重新取证后重审 |
| S19 | 通过授权渠道交付真实平台草稿，或使用明确的人工路径 | L4 NEEDS_OWNER_ACTION | 本地 export 标 `UNSUPPORTED` 远程草稿并给人工编辑器路径；未登录/投递 | 本人决定人工编辑器交接/授权 |
| S20 | 人工发布并登记真实 URL | L4 NEEDS_OWNER_ACTION | 无真实发布；共享 inbox/learning URL 登记机制合成可运行 | 本人发布并登记；未取得前不得称 PUBLISHED |
| S21 | 获取真实评论并进行互动筛选 | L4 NEEDS_OWNER_ACTION | `comment --text/--input` 与 Editorial inbox 可记录脱敏评论；无真实评论 | 本人提供授权/脱敏评论；不得读登录态 |
| S22 | 针对真实用户问题提出有效回复 | L2 PARTIAL / L4 NOT_RUN | `comment` 可绑定原回答上下文，给引用匹配段落的占位建议；纠错保持 NOT_VERIFIED；test 覆盖匹配/未匹配/纠错/垃圾/OBSERVE；无真人评论 | 本人提供真实评论，核实纠错、修改草稿并人工决定 |
| S23 | 从评论中提取实际用户需求 | L5 NOT_RUN | 共享 inbox 合成可记录/绑定/lead；无真实样本 | 本人积累真实评论并按 consent 流程记录 |
| S24 | 记录真实创作指标及观察时间 | L4 NEEDS_OWNER_ACTION | `platform_learning_loop review/analyze` 本地 CSV 工程可用；无真实指标 | 本人按 T+7/14/30 记录真实指标，缺失留 UNKNOWN |
| S25 | 完成基于实际数据的运营复盘 | L5 INSUFFICIENT_DATA | `review --days 7/14/30` 输出 INSUFFICIENT_DATA 直到有真实同龄快照 | 本人积累可比真实样本后复盘 |
| S26 | 跨会话召回历史经验并改变内容 | L5 NOT_RUN | 无真实经验/前后对照 | 本人/宿主完成跨会话试验 |
| S27 | 额度耗尽时阻止未授权付费调用 | L2 PARTIAL | 知乎路径无任何付费/API 调用；共享 billing guard 未改动；无真实额度耗尽测试 | 本人授权/核对官方额度；未授权不接付费 |
| S28 | 接口失败或执行结果未知时安全恢复 | L2 PASS | 无外部接口；export 不可变、重复调用幂等、冲突拒绝；共享审批失效/恢复测试通过 | 未来接入接口时须继承无重试/未知不重发规则 |
| S29 | 三种 Coding Agent 宿主分别实测自然语言入口及恢复 | L4 PARTIAL | Claude Code 2.1.353、Codex 0.179.0、OpenCode 1.19.6 均实测非交互新会话：读取 Skill/5 候选成功（`SKILL_LOADED=是`、`CANDIDATES=5`），同 session/thread resume 返回 `SESSION_RESUME_OK`；Codex 有环境警告 | 三宿主交互式 TUI 与完整知乎本地项目起稿/恢复待本人补充实测 |
| S30 | 知乎新增能力不破坏 X 和其他平台既有流程 | L2 PARTIAL | 本地定向套件 `test_zhihu_ops` 26/26、`test_hotspot_sources` 53/53、`test_content_router` 72/72、`test_graphic_project` 10/10、`test_graphic_workflow` 21/21、`test_editorial_ops` 16/16、`test_account_discovery` 23/23 通过；同头 CI 以 PR #353 final head Checks 为准；无真实平台运行 | 真实平台回归由本人后续真实运营验证 |

## 7. 15 个真实平台验收格：0/15

仅以下状态为本次独立审计结论；本轮工程修复、合成测试、外部校验复现与 CI 都不改变真实平台证据为空的事实。没有真实 URL、审核、平台展示或运营数据，**不得声称完成**；仍为 0/15。

| 验收维度 | 回答 | 文章 | 想法 |
|---|---|---|---|
| 原创内容质量 | NEEDS_OWNER_ACTION（无真实选定问题/初稿） | NOT_RUN | NOT_RUN |
| 素材与格式 | NOT_RUN（仅合成结构门） | NOT_RUN（仅合成结构门） | NOT_RUN（仅合成结构门） |
| 本地成品预览 | NOT_RUN（真实内容未生成可打开预览） | NOT_RUN | NOT_RUN |
| 真实平台交付 | NEEDS_OWNER_ACTION（仅人工编辑器路径，未登录/投递） | NEEDS_OWNER_ACTION | NEEDS_OWNER_ACTION |
| 真人审核及发布 | NEEDS_OWNER_ACTION（无具名审核/发布 URL） | NEEDS_OWNER_ACTION | NEEDS_OWNER_ACTION |

每格后续补录必须包含：内容版本与指纹、同一候选 SHA、采证时间、授权状态、真实 URL 或可适用的本地原生预览、具名审核/责任方；账号、费用、未取得指标保持 UNKNOWN；不得向 Git 提交账号令牌、截图中的私有数据或未授权私有资料。

## 8. 必须由本人完成的下一步（按顺序，先交付首个回答）

1. **本人选定一个真实知乎问题并授权取证**（不等待 100 项）：本轮已准备 5 个公开候选的公开资料、有限已有回答对照、读者需求建议、可查证据链接与回答提纲（本地 ignored `projects/_local/zhihu-research-20261219/`，未提交；直接知乎页均返回 HTTP 403，需本人打开核实当前内容与完整回答）。**本轮推荐候选 A**（《Codex可以100%正式接管所有编程工作了吗？》），因其最贴合账号定位/受众、有一手公开来源且便于用本人真实 Agent 协作经历补足；排序与理由见报告 §3 后续小节。仍须 Owner 确认：
   - A（Owner Spec 已列）：[Codex可以100%正式接管所有编程工作了吗？](https://www.zhihu.com/question/1999136031413384196)，同题回答 `.../answer/2017030752542400599`（Owner Spec 记为讨论框架优化成败，待本人复核）。
   - B（Owner Spec 已列）：[你日常生活中都在用哪些 AI 工具提升效率？](https://www.zhihu.com/question/2038938447092638635)，同题回答 `.../answer/2041198303048683746`（Owner Spec 记为特定教学流程工具，待本人复核）。
   - C（Agent 补充）：[大模型Agent的核心还是prompt? 目前有什么挑战?](https://www.zhihu.com/question/628670548)，公开转载摘要引述同题回答 `.../answer/1999575175772016853`。
   - D（Agent 补充）：[在大模型应用中，如何提升RAG（检索增强生成）的能力？](https://www.zhihu.com/question/643138720)，公开转载摘要引述同题回答 `.../answer/3495870046`。
   - E（Agent 补充）：[大模型 Agent 是不是就是各种 Prompt 的堆叠?](https://www.zhihu.com/question/1894891236617332066)，公开转载摘要引述同题回答 `.../answer/1897665876154622135`。
   - 2026-12-20 新鲜 TrendRadar 实际观察到的 2 条真实候选（`OBSERVE`，非公开资料研究替代项）：[如何看待诺奖得主 David Baker 用 AI 自查实验室论文，结果发现 4 篇有问题的论文？](https://www.zhihu.com/question/2117572483922633444) 与 [网传「本质哥」张林患双相情感障碍，真实情况如何？AI 行业极速内卷，会给从业者带来怎样的心理压力？](https://www.zhihu.com/question/2117276225890807907)。
   请本人从 A–E（或上述新鲜 TrendRadar 候选、自己的问题）中确认一题，核实当前问题/完整回答/竞争情况，补充 `owner_contribution`（本人真实经历或原创判断）、确认 `risk=low` 与可公开范围；公开候选及 2 条新鲜真实候选当前在 `discover` 中均为 `OBSERVE`（缺本人经历/风险），不得由 Agent 代填经历。补齐后运行 `python scripts/zhihu_ops.py discover --input <该JSON>`，确认为 `ANSWER` 后本人用 `--select` 起项目。若想用官方热榜/搜索，需本人先登录知乎开放平台确认 ACL、额度与费用，未经授权不调用；公开网页搜索/TrendRadar 清单筛选仅是人工研究辅助。
2. **本人填写并复核 claim evidence**：`start` 后进入 `projects/_local/<slug>/claims/`，把可公开核查来源原文逐字粘入 `claims/sources/*.txt`；只有确认权利后才把 `permission` 从 `NONE` 改为 `OWNED`/`CREATED_BY_OWNER`/`LICENSED`；填写 `claims/claim-ledger.json` 的 claim id、artifacts 与逐字 quotes；运行 `python scripts/zhihu_ops.py claims check --slug <slug>` 至 `VERIFIED`，可用 `claims pin --slug <slug>` 固定本地快照后用 `claims recheck --slug <slug>` 复核。请在 copy review 前定稿，之后修改或来源快照变化会要求重新审核；外部网页不会被自动监控。
3. **本人具名签署预研究与文案审查**：填写 `00_preresearch` 四个文件与 evidence-pack 引文，运行 `python scripts/preresearch.py status --project <slug>` 后由本人具名 `approve`；写 `draft.md`（回答在开头直接回答，可用 `## 直接回答` 小节或直接回答首段，不能以背景/前言开头；文章补齐主题、读者需求 `audience`、内容价值 `content_value`、论点 `core_thesis`、结构/论据与适用边界）；运行 `python scripts/zhihu_ops.py review --slug <slug>` 查看 blocking 与 review_required 项（blocking 为客观结构项；语义类提示可能误判/漏判，仅作人工审核辅助，`content_quality_passed=false`）；设置 `zhihu_native.ai_assistance` 为本人核实的 `yes`/`no`（仅本地记录，平台声明须本人在编辑器设置）；运行 `python scripts/copy_review.py <slug> --approve-graphic-bundle --reviewer "<本人>" --opinion "<理由>" --confirm` 与 `python scripts/zhihu_ops.py export --slug <slug>`。`resume` 应到达 `READY_FOR_LOCAL_EXPORT`。
4. **本人在知乎原生编辑器检查并发布**：在桌面端与 App 逐项检查标题、封面、摘要、图片、代码块、公式、引用、链接、表格、AI 辅助声明；记录内容指纹、检查时间、账号与授权状态；人工发布后只登记真实可访问 URL，才能记录 PUBLISHED。不得让 Agent 替本人登录/投递/发布；发布后可运行 `python scripts/zhihu_ops.py x-topic --slug <slug> --source-url <真实公开 URL> --observed-at <时间> --insight "<观察>"` 作为回传 X 的人工候选（仍需本人用既有 X 入口原创）。
5. **真实平台 15 格写回**：按回答→文章→想法分别补齐真实证据；每格缺项保持 NOT_RUN/NEEDS_OWNER_ACTION；不得用本地文件/CI/合成 fixture 代替。若需 X 资产复用，本人提供授权 X 项目目录，运行 `x-assets`/`x-import` 并确认 `--owner-attested`；不得读取未授权私有目录或机械翻译。
6. **官方接口/费用与账号资格核对（需要时）**：本人登录知乎开放平台确认账号 ACL、额度、价格、接口权限、创作/收益资格；上游文档记录官方发布 OpenAPI `https://openapi.zhihu.com/openapi/publish` 需 App Key/Secret 与账号授权，本仓库未接入、未调用。若要采信 ZhihuSync 校验结论，本人按固定提交 `420a19d` 与脚本文档在本地重跑并留脱敏回执；无许可证不内嵌代码。
7. **评论与需求闭环**：真实发布后，本人提供授权或脱敏评论与原回答，运行 `python scripts/zhihu_ops.py comment --kind auto --text "<评论>" --question-unsolved yes|no --added-value yes|no --exchange-ended yes|no --comment-id <id> --answer-file <原回答.md>`（或 `--slug <slug>`；批量用 `--input <comments.json>`）；输出仅作建议，匹配到的原回答段与未匹配 unknown 需本人核对，纠错一律 `NOT_VERIFIED`，需本人修改草稿并人工决定是否回复；把有效观察送 `editorial_inbox` 并在授权后使用 `lead` 路径；不自动发送、不建立用户画像库、不把阅读当付费。
8. **真实指标与 7/14/30 天复盘**：本人按 T+24H/T+72H/T+7D 及 T+7D/T+14D/T+30D 在 `.local/platform-learning/content-index.csv` 与 `metric-snapshots.csv` 填真实可见指标（阅读/赞同/评论/收藏/分享/关注，缺失留空）；运行 `python scripts/platform_learning_loop.py review --platform zhihu --account x-superplay-zhihu-pilot --format answer --topic-cluster <slug> --days 7 --days 14 --days 30`；当前无真实数据应为 `INSUFFICIENT_DATA`，不得填零或当因果。
9. **三宿主验收（S01/S29/Z091–Z095）**：本轮已在 Claude Code 2.1.353、Codex 0.179.0、OpenCode 1.19.6 做非交互新会话读取 Skill/候选与同 session resume 实测（均通过，详见 §3）；仍需本人分别在交互式全新会话用同一自然语言任务验证完整本地 zhihu 项目启动/恢复，记录加载 Skill、恢复项目与真实限制；只读探测不等于完整运营验收。
10. **X/跨平台复用验收（Z041–Z050）**：本人提供授权 X 短帖/长文/图片/研究资产，经 `x-assets`/`x-import` 引用到同一 Bundle 并人工完成知乎适配；记录一个真实前后对照案例后再宣称双向复用。停止条件：人工流程已足够高效时停止新增自动化；连续两轮选题调整仍无有效需求反馈时重评定位；显著挤占核心求职任务时暂停。

## 9. 四类事项汇总

### 已有充分证据的事项（工程/离线层）
- 候选与 PR 状态、同 SHA CI 读取流程；仓库政策/文档/i18n/新鲜度/技能引用检查；目标测试稳定通过。
- 真实调用链：知乎 `start/resume/export` 实际复用 `graphic_project`、`preresearch`、`claim_evidence`（`SourceArtifact`/`ClaimLedger`）、`copy_review`（含 claims/来源字节指纹）、`graphic_offline`/`graphic.package`/`media.rights_gate`/`multichannel`；`export` 输出不可变本地人工包并保持 `production_ready=false`、`publish_authorized=false`。
- 来源/候选筛选：URL/时间/去重/未来时间/跨题回答/假来源校验；关键词仅提示；`owner_contribution`/证据/风险门；`public_search_result` 来源可记录且不触发外部动作；5 个真实候选 `discover` 均 OBSERVE。
- 审查启发式：回答直答开头拒绝前言/空标题；回答/文章受控正反例；已完成语义类启发式降级为 `review_required`，并记录误判/漏判与 `content_quality_passed=false`、`human_review_required=true`。
- 回答/文章/想法本地形状与交付：三种形式合成链、claims/预研究/文案审查/权利/指纹/不可变导出、本地预览；没有真实成品。
- 评论：上下文词项匹配、三态建议、占位草稿、纠错 `NOT_VERIFIED`、`outbound=false`、批量上限；X 资产：只读索引、需确认+Owner attestation 的冻结导入、便携反向选题候选；指标：7/14/30 窗口、缺失→unknown、过滤规则与 `INSUFFICIENT_DATA`；本地快照：`pin/recheck` 及指纹失效；外部校验脚本固定复现记录。
- TrendRadar 只读共享路径：适配器按 `platform_id=zhihu` 过滤后限流，`zhihu_ops hotspots --trendradar-db` 与 pilot allowlist 已接通；2026-12-20 现有入口实际取得新鲜库（254 行、20 知乎问题行、2 `OBSERVE`）、真实输出导入 Editorial Ops `added=2`；旧库 stale 拒绝、缺失库/非问题 URL 有明确状态和测试；三宿主只读新会话启动+resume 已实测通过（范围有限）。
- PR #285 DIRTY 冲突在隔离 worktree 解决：仅治理/日期文档冲突，无代码冲突；`0f9da7ac` 已推 #285 分支，CI 全绿、`MERGEABLE/CLEAN`；下游 `merge-tree` 检查无冲突。

### 已证实且仍需处理的工程缺口
- 官方热榜/站内搜索/已有回答读取适配器及账号 ACL/额度/费用核实（当前无权限/无适配器，公共 `zhihu-hot` 源 HTTP 500；TrendRadar 是公开列表过滤，不是官方站内搜索）。
- TrendRadar 新鲜采集目前由本轮手动运行现有入口取得；Windows 调度任务不存在且 `schedule.enabled=false`，是否持续/周期运行与费用/环境授权须本人决定（不新增抓取器）。
- 外部事实变化的自动监测（当前只检测本地冻结快照，不联网、不轮询；changedetection.io 仅评估未接入）。
- 语义级相关性/事实/原创性/低价值复述/评论理解与自动查重（当前仅确定性词项/标记启发式，已知误判与漏判）。
- 三宿主交互式完整知乎项目启动/恢复与工具调用轨迹；真实平台运行与真实运营数据采集仍需实际执行。

### 需要本人确认或操作的事项
- 从 A–E、2026-12-20 新鲜 TrendRadar 的 2 条真实 `OBSERVE` 候选或自己的问题中选题；打开知乎核实当前问题、完整回答与竞争；提供 `owner_contribution` 真实经历/判断、确认 `risk` 与可公开范围。
- 填写 `claims/sources` 原文、权限与逐字 quotes；运行 claims check/pin/recheck；本人具名签署 pre-copy 研究与 copy review。
- 写/修改真实稿并运行草稿审查；在知乎原生编辑器检查桌面/App 展示、AI 辅助与创作声明、发布资格/收益/致知资格；人工发布并登记真实 URL；提供授权评论、真实指标和授权 X 资产。
- 在三宿主交互式新会话验证完整本地知乎项目的启动/恢复；决定是否需要持续运行现有 TrendRadar 入口或官方数据授权。

### 需要真实运营和时间积累的证据
- 真实回答/文章/想法的 15 个平台验收格（当前 **0/15**）；真实内容质量/原创性/事实与版权人工审核；真实编辑器展示与发布 URL。
- 真实评论/反馈、用户需求与商业意向、跨会话经验召回与改稿前后对照、X/知乎双向真实案例。
- T+7/T+14/T+30 同龄真实指标、运营复盘、单变量实验与实际效果；在真实数据出现前保持 `NOT_RUN`/`NEEDS_OWNER_ACTION`/`BLOCKED`/`INSUFFICIENT_DATA`。

## 10. 最终判定

**非 OK。** 在固定代码候选 `9641d5e21fda404a1bad7dfed2bcb2292fc832ca`（含 `9dc3d71c` TrendRadar 只读过滤与 Editorial Ops `hotspot_candidates` 桥）上，工程候选达到主要是 L1/L2（离线、正反例、受控启发式审查、local 快照、公开搜索来源、TrendRadar 平台过滤/过期缺失拒绝、Editorial Ops 候选桥）；2026-12-20 通过现有固定 TrendRadar 入口成功取得新鲜公开列表（`2026-12-20.db`，254 行、20 知乎问题行），`zhihu_ops hotspots` 产出 2 条真实 `OBSERVE` 候选并导入 Editorial Ops `added=2`，但 `zhihu-hot` 仍 HTTP 500，真实候选仍缺 Owner 选题、本人经历、证据与签署，未创建正式图文项目，真实 15 格仍 **0/15**；未取得任何 L4 真实平台成品/发布证据或 L5 持续运营价值证据。三宿主只读新会话启动/resume 仅 `L4 PARTIAL`；PR #285 的 DIRTY 冲突已在独立 worktree 只做必要治理文件解决并推入 #285 分支（CI success），未推 main、未合并 PR。真实评论、真实指标、真实 X 资产、账号 ACL/额度、平台声明/资格与发布均未完成；任何缺真实 URL、真人审核、平台展示和运营数据的事项保持 NOT_RUN / NEEDS_OWNER_ACTION / BLOCKED / INSUFFICIENT_DATA，不以自报矩阵、文件名、README、测试 fixture 或 CI 代替。所有需要本人完成的事项见 §8；本分支保持 Draft，不合并。
