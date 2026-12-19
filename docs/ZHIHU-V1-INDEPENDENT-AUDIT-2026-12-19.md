# 知乎运营 V1.0 独立验收报告

> Last verified: 2026-12-19

审计基线：本对话提供的《知乎自媒体运营体系：完整需求与验收标准 V1.0》Z001–Z100、S01–S30、15 个真实平台验收格及 L1–L5 定义。本报告不改写或缩减原始验收标准，只记录独立核对结果；候选自报矩阵见 [ZHIHU-V1-ACCEPTANCE.md](ZHIHU-V1-ACCEPTANCE.md)，运行手册见 [ZHIHU-NATIVE-OPS.md](ZHIHU-NATIVE-OPS.md)。

## 1. 固定审计对象与范围

| 对象 | 固定 SHA | 状态 | 与本次验收的关系 |
|---|---|---|---|
| `main` | `f633d16bc5d03b873ec28db7f047eeffa1033ac9` | 已交付 | 不含 `scripts/zhihu_ops.py`、`src/contentops/platforms/zhihu.py` 或任何知乎专属文件；只有既有共享图文/视频/X 能力 |
| PR #285 `fix/graphic-v2-seven-platforms` | `736b9e4fba068195152b3c6e7ede458587c66908` | OPEN / Draft，base `main`，未合并 | 图文 V2.0 依赖；不含 `scripts/zhihu_ops.py` |
| PR #286 `feat/zhihu-native-operations-v1` | `1d3479e82766ce62c3407035427738eb0f66c417` | OPEN / Draft，base `fix/graphic-v2-seven-platforms`，未合并 | 唯一知乎候选；相对 #285 新增 4 个提交，叠放在 #285 之上 |

- 审计发生在独立临时 worktree：先以 `D:\Temp\AI-Agents\claude\z19` 固定 `1d3479e8`；未改动主工作区 `dada3f3e` 上的未提交修改（`src/contentops/content_kernel/draft.py`、`tests/test_bundle_draft.py`）或既有 stash。
- 结论：**main 没有交付知乎能力，PR #285 没有知乎增量，知乎能力只在未合并的 Draft #286 中；#286 又依赖未合并的 Draft #285。**

### 同 SHA CI 核对

| 对象 | 运行 | 结果 |
|---|---|---|
| #286 `1d3479e8` | [50238123276](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50238123276)（push） | **success**：Ubuntu、Windows、Repo policy 三项全部通过 |
| #286 `1d3479e8` | [50251737892](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50251737892)（push） | **cancelled**：Ubuntu/Windows job 取消，Repo policy 成功；不是测试失败 |
| #285 `736b9e4f` | [50229121516](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50229121516)（pull_request）与 [50229113988](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50229113988)（push） | **success** |
| `main` `f633d16b` | [50067133812](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50067133812)（push） | **success**（三项全部通过） |
| `main` `f633d16b` | [50285321117](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50285321117)（push，较晚） | **cancelled**；不是失败 |

### 本次实际运行的离线验证（无付费、无登录、无外部写入、无公开发布）

- 在 `z19` 对 `1d3479e8` 运行：`python tests/test_zhihu_ops.py`（10/10）、`test_platform_registry.py`、`test_graphic_project.py`、`test_graphic_platform_scope.py`、`test_graphic_workflow.py`、`test_shared_copy.py`、`test_editorial_ops.py`、`test_editorial_inbox.py`、`test_platform_learning_loop.py`、`test_editorial_experiments.py`、`test_account_discovery.py`、`test_account_dna.py`、`test_account_route.py`、`test_x_post.py`、`test_x_project.py`、`test_x_longform.py`（92 个，1 个跳过）、`test_x_organic_growth.py`、`test_x_growth_metrics.py`、`test_x_learning_loop.py`、`test_x_daily.py`、`test_graphic_render.py`、`test_bundle_two_formats.py`、`test_receipt_secrets.py`、`test_platform_status_sync.py`、`test_doc_sync.py`；以及 `python scripts/dev_check.py`（11/11 项全部 PASS）。
- 在首次以较长临时路径运行 `test_zhihu_ops.py` 时，3 个导出测试因 Windows 路径超过 `MAX_PATH` 报 `FileNotFoundError`；将同一 SHA 移到较短临时路径后全部通过。这是本机临时路径长度问题，不是候选代码逻辑失败；候选的同 SHA Windows CI 也通过。
- 合成链路核查（不写仓库）：`platform_learning_loop.analyze` 对 platform=`zhihu`/account=`x-superplay-zhihu-pilot`/format=`answer` 可运行；`editorial_inbox.add` → `publication_binding` → `handoff_lead` 对知乎账号可运行并返回 `REVIEW_REQUIRED`、`paid_demand_verified=false`；`editorial_ops.plan` 对知乎 `answer`/`pin` 在修复前失败（见 §3）。
- 上游只读核对：GitHub API 确认 `zhihu/ZhihuSync` 提交 `420a19d305e67960ad1c4eaca651e5aca406f370` 存在（2026-11-26），根目录无检测到许可证；`wechatsync/Wechatsync` 为 GPL-3.0；`klarkxy/zhihu-search` LICENSE 为 Star And Thank Author License 2.0；`developer.zhihu.com` 页面静态抓取只得到平台标题，具体接口能力仍未被本次审计在线验证。

## 2. 复用与平台隔离核查（不只看文件名）

- **真实调用链**：`scripts/zhihu_ops.py` 实际导入并调用 `graphic_project.new`、`graphic_offline.read_current/build`、`contentops.workflow.preresearch`、`contentops.workflow.shared_copy`（经 `graphic_offline` 与文件校验）、`contentops.platforms.zhihu`、`graphic_offline.build` 内的 `multichannel.MultiChannelAdapter`；`graphic_project.new` 实际生成 `ContentIntent`、`bundle.json`、`00_brief/evidence-pack.json`、`graphic-input.json`；导出前实际执行 `preresearch.check`、`graphic_offline.read_current`（重建并比对 `build_package`，校验图片字节/权利/版权门）、`copy_review` 绑定（`graphic-input.json`、`draft.md`、研究回执、图片资产哈希）以及 `zhihu.validate_context`。
- **引用但未真正接入**：`SourceArtifact`/`ClaimLedger` 类只在 `scripts/m5_production.py`（视频/证据优先链）使用，知乎图文链只复用 Bundle/evidence-pack/预研究门；现有热点发现与 X 研究结果没有接入知乎选题入口；X 长文/短帖/素材检索与双向转化没有新实现；评论没有接收正文的代码入口，`comment` 只接受人工布尔判断并返回行动建议，不生成回复草稿；平台指标学习只复用通用本地 CSV，没有知乎真实账号或 7/14/30 天专用复盘脚本。
- **隔离**：`config/accounts/zhihu/x-superplay-zhihu-pilot.json` 放在平台子目录；`list_account_slugs`/`iter_accounts`/`video_accounts` 不扫描它；`tests/test_zhihu_ops.py` 验证 X 账号发现和视频账号集合不变、`workflow_routes(ROOT,"x")[0]["skill_declared"]` 仍为 `False`。`graphic-platforms.yaml` 的知乎通道为 `native:zhihu`/`native_manual`；`graphic_deliver._bridge_adapter("zhihu")` 为空，`graphic_deliver.py` 与 `platform_delivery.py` 对 `suitable_platforms == ["zhihu"]` 直接返回 `NATIVE_ZHIHU_MANUAL_ONLY`。X 蓝标、收益资格、字数/分发规则没有写入知乎逻辑。
- **文档一致性**：README、ARCHITECTURE、CURRENT-STATE、INDEX、PLATFORM-INTEGRATION-STATUS（中英）、PRD、RUNBOOK、TEST-PLAN 与 registry、AGENTS/CLAUDE 已同步；`check_docs.py`、`check_i18n.py`、`check_doc_freshness.py`、`check_skill_references.py`、`repo_policy` 均通过。`PLATFORM-INTEGRATION-STATUS` 的 X 渠道由旧的 `api, browser_bridge` 改为 `native_manual` 与 `config/platforms/graphic-platforms.yaml` 一致。
- **未在真实宿主验证**：仓库内有 `skills/zhihu-native-ops/SKILL.md` 和 `AGENTS.md`/`CLAUDE.md` 路由，但 Claude Code/Codex/OpenCode 的新会话自然语言触发与恢复都未实际执行。

## 3. 审计发现与最小修复

审计在 `fix/296-zhihu-audit-gaps`（基于 `1d3479e8`）只做了两项最小必要工程修复，不触发任何付费、登录、外部写入或发布：

1. **修复 `scripts/editorial_ops.py` 的格式白名单**：`account_allows` 已允许知乎 pilot 账号，但 `FORMATS` 只有 `text/image/article/video`，导致知乎 `answer`/`pin` 在共享选题规划器中报 `invalid format`（已复现）。加入 `answer`、`pin`，并在 `tests/test_zhihu_ops.py` 增加正反例（三种知乎格式通过、未知格式 `short` 被拒绝）。
2. **修复 `scripts/zhihu_ops.py start` 的图片入口透传**：原实现硬编码 `image_channel="existing"`，无法从知乎入口选择共享图文骨架已有的 `programmatic`/`minimax`/`codex`/`chatgpt_manual` 等入口，与 Z052 的“复用现有入口”不一致。新增可选 `--image-channel`（默认仍为 `existing`），只记录选择，不生成、不扣费；并在测试中验证透传。

报告同时记录未修复的范围内缺口（不扩建系统）：官方 API/热榜/搜索/已有回答获取未实现；X 资产检索与双向转化未实现；评论正文输入与回复草稿未实现；`SourceArtifact`/`ClaimLedger` 未接入图文链；知乎原生编辑器、真实账号、真实 URL、真实指标均无证据。

## 4. 验收深度定义（原文）

- **L1 需求与架构验收**：需求覆盖、模块职责、复用关系、平台能力边界清楚。
- **L2 工程实现验收**：代码、Skill、配置、路由、异常处理、正反例测试真实存在。
- **L3 本地端到端验收**：真实选题输入、研究、原创内容、本地成品及审核流程能够贯通。
- **L4 真实平台验收**：真实账号、合法接口、原生编辑器、实际成品、人工发布及真实数据。
- **L5 持续运营价值验收**：持续创作、用户反馈、成本分析、跨平台复用及经验驱动的实际改进。

## 5. Z001–Z100 逐项独立结论

> 下表的“要求”列为原始验收标准原文；“独立结论”按验收深度与统一状态标注。`NEEDS_OWNER_ACTION`、`BLOCKED`、`NOT_RUN`、`INSUFFICIENT_DATA` 不等于工程通过。工程侧证据以 `1d3479e8` 及本报告 §3 修复分支为准。

| 编号 | 要求（原文） | 独立结论（深度/状态） | 实现位置或调用链 | 验证方法、实际结果与证据 | 剩余问题/责任方 |
|---|---|---|---|---|---|
| Z001 | 有明确的知乎账号定位、目标受众及价值主张 | L1 PARTIAL | `config/accounts/zhihu/x-superplay-zhihu-pilot.json` → `load_profile` → `zhihu_ops profile` | 配置含 mission/promise/core_audience；`identity_status=LOCAL_PILOT_NOT_BOUND`；profile CLI 与 test_registry 通过 | 本地提案不等本人确认定位；定位确认由本人完成 |
| Z002 | 内容方向覆盖 AI 工具提效、赚钱与商业实践、技术科普及个人成长 | L1 PASS | 同上 content_pillars | 四个 pillar 明载；profile CLI 输出可核对；test_zhihu_ops 通过 | 真实内容仍需本人创作 |
| Z003 | 明确 X 与知乎的差异化运营目标及共享关系 | L1 PARTIAL | 独立 DNA + `docs/ZHIHU-NATIVE-OPS.md` | runbook 说明同属 GRAPHIC_TEXT、独立规则、不改变 X；但未写出 X/知乎具体目标差异 | 本人补充两平台目标差异；工程无阻断 |
| Z004 | 真实用户需求、商业价值和专业信任优先于单纯粉丝数量 | L1 PASS | DNA mission/promise + `zhihu.candidates` | 发现逻辑按主题匹配/风险/增量，不含粉丝或热度门槛；test_zhihu_ops 通过 | 真实运营按此执行由本人负责 |
| Z005 | 有运营时间预算、阶段目标及停止条件，不挤占核心求职任务 | L1 PARTIAL | DNA `pilot.experiment_suggestion_only` / `pilot.stop` | 配置 30 天、30 分钟建议与停止条件；明确为建议值 | 预算、阶段目标、求职优先级须本人确认；到期复盘由本人负责 |
| Z006 | 核查知乎官方开放平台、CLI、MCP 的真实能力及限制 | L1 PARTIAL | `docs/ZHIHU-NATIVE-OPS.md` 选型表 | 文档列出开放平台文档、官方网关 MCP、额度/价格链接并标注未验 ACL；静态抓取仅见平台标题 | 官方接口能力/账号 ACL/额度需本人登录核对；未建立 API 适配器 |
| Z007 | 核查 ZhihuSync 的内容类型、格式、校验、预览和发布能力 | L1 PARTIAL / L2 NOT_RUN | runbook 选型表；无仓库内集成脚本 | GitHub API 确认 `420a19d` 提交存在且根目录无许可证；runbook 自述本地校验 article 0/answer 3，但仓库无脚本、回执或测试可重复 | 若需正式核查，本人按固定提交本地重跑并留脱敏回执；不得内嵌无许可证代码 |
| Z008 | 核查 Wechatsync、zhihu-search 等第三方项目的可复用能力 | L1 PASS | runbook 选型表 + 外部仓库核对 | GitHub API：Wechatsync GPL-3.0；zhihu-search LICENSE 为 SATA 2.0；两仓仍在维护；文档说明边界 | 真实使用需另行许可评估；不作为默认通道 |
| Z009 | 对候选项目的维护状态、许可证、费用、安全性、稳定性进行评估 | L1 PARTIAL | runbook 选型表 | 维护时间/许可证已核对；费用、当前账号权限、稳定性无实证；标注为未知 | 费用/稳定性需真实环境验证；本人确认后再考虑接入 |
| Z010 | 形成采用、备选、借鉴、不采用的决策，并说明理由；不得仅凭 README 宣称集成成功 | L1 PASS | runbook 选型表 + `graphic-platforms.yaml` | 官方只读/人工导入优先，Third-party 备用，浏览器桥不采用；代码无未经许可的投递；配置改为 native_manual | 无真实账号权限，不宣称集成官方工具 |
| Z011 | 保持图文、视频两条生产主线 | L1 PASS | `config/platforms/graphic-platforms.yaml`、`graphic_specs.py`、registry | 知乎新增仅在 GRAPHIC_TEXT；视频/小红书未改；test_graphic_platform_scope/test_platform_registry 与 CI 通过 | 真实运营不改变双线边界 |
| Z012 | 知乎复用已有证据、文案、图片、审核、交付和治理能力 | L2 PASS（实现路径） | `zhihu_ops.start/resume/export` → `graphic_project` → `preresearch` → `copy_review` → `graphic_offline`/`graphic.package`/`media.rights_gate`/`multichannel`；`editorial_ops.account_allows` | 代码实际导入调用；test_zhihu_ops 覆盖合成整链、权利与指纹；dev_check 通过 | `SourceArtifact`/`ClaimLedger` 未接入（见 Z031）；真实内容由本人 |
| Z013 | X 与知乎保留独立的平台原生规则，不相互污染 | L2 PASS；宿主盲测未做 | 知乎独立 DNA 子目录；`zhihu.py`/`zhihu_ops.py`；X 路由与账号扫描测试 | test_zhihu_ops 验证 X 账号/视频账号/路由未被改动；generic bridge 拒绝知乎；profile 隔离 | 三宿主同请求盲测由本人/宿主完成（Z092/Z094） |
| Z014 | 不重复建设已有工作流、数据库、素材系统和审批系统 | L2 PASS | 无新服务/新数据库/新审批表；复用现有项目、Bundle、media ledger、Editorial inbox、learning CSV | diff 仅新增知乎入口与平台适配；tests/shared suites 通过；无新 schema 注册表 | 后续若接官方 API 须继续复用共享门 |
| Z015 | README、架构文档、平台注册表、Agent 规则和实际运行行为一致 | L2 PASS（仓库层） | README/ARCHITECTURE/CURRENT-STATE/INDEX/registry/AGENTS/CLAUDE/RUNBOOK/TEST-PLAN；`platforms.py route` | 文档检查、i18n、freshness、skill references 通过；CLI route 输出与文档一致；test_platform_registry 通过 | 真实宿主加载行为未验（见 Z094） |
| Z016 | 知乎具有独立账号身份、语言、受众和内容方向 | L2 PASS | `config/accounts/zhihu/x-superplay-zhihu-pilot.json` → `current_profile` | 独立 slug、language zh、受众、四 pillar、formats answer/article/pin；test_zhihu_ops 通过 | 本地 pilot，不是已绑定账号；账号绑定由本人 |
| Z017 | 能够配置内容价值主张、表达风格及专业边界 | L1 PASS | DNA mission/promise/decision_question/not_doing | 配置字段可编辑并被 `load_profile` 读取；profile CLI 输出 | 真实表达风格校准由本人 |
| Z018 | X 和知乎共享个人品牌及真实经历，不强制共享平台表达风格 | L5 NOT_RUN | 无共享个人品牌/经历资产；DNA 声明只用本人认可真实故事 | 仅配置说明；无跨平台实证 | 本人确认共享身份/真实经历；未建立跨平台历史资产 |
| Z019 | 账号策略变更能够被实际创作和选题流程读取 | L2 PASS | `current_profile` → `discover` keywords/指纹；`native_context.profile_sha256` → brief/route_context/resume/export | 修改配置会改变指纹并使旧项目 `STALE_PROFILE`；test_zhihu_ops 验证；discover 读取新关键词 | 既有项目无 rebind 命令，需新建 slug；由工程/本人决定是否补 |
| Z020 | 修改知乎账号配置不会意外改变 X 的运营规则 | L2 PASS | 知乎配置在 `config/accounts/zhihu/`；`iter_accounts`/`list_account_slugs`/`video_accounts` 排除；X 路由不变 | test_zhihu_ops 断言账号扫描与 X route 不变；test_account_* 通过 | 本人改配置后按需复核 |
| Z021 | 支持获取真实知乎热榜、问题推荐及搜索结果 | L2 PARTIAL | `zhihu_ops discover` 读取本地 JSON；无热榜/搜索客户端 | 仅支持人工或官方导出观察输入；空输入 `NOT_RUN`；test 通过 | 无 API 采集实现；需本人授权/导出 |
| Z022 | 支持根据 AI、工作、学习、商业等主题进行主动搜索 | L4 BLOCKED | 无官方搜索适配器；文档列出官方查询需权限/额度 | 未调用外部接口；未获账号权限/额度 | 本人授权官方接口与额度后再实现/验证；当前不可称支持 |
| Z023 | 支持获取已有回答或官方提供的回答摘要 | L2 PARTIAL | `zhihu.candidates` 的 `existing_answers` 接受同题 URL + 人工摘要 | 同题 URL 校验、跨题拒绝在 test 通过；摘要由人工填入；无抓取 | 官方摘要/真实回答获取由本人授权；工程无采集实现 |
| Z024 | 能够复用现有热点发现机制以及 X 研究结果 | L2 PARTIAL | 复用账户 DNA 机制与主题输入；未接入 hotspot/X 研究 | 代码中没有调用 `editorial_ops.import_hotspots` 或 X 研究索引；仅文档描述 | 工程需做最小适配（本人确认后）；真实 X 研究需本人提供授权资产 |
| Z025 | 搜索结果具备来源、链接、获取时间及去重机制；失败时不伪造数据 | L2 PASS | `zhihu.candidates` / `zhihu.text` / `https` / `_stamp` / `unique` | test 验证 URL/时间/来源校验，重复题去重、同时间冲突拒绝、未来时间拒绝、空输入 NOT_RUN；无网络 | 真实数据输入由本人/授权导出 |
| Z026 | 判断问题与目标受众、账号定位的匹配程度 | L2 PASS | `zhihu.candidates` 对 DNA `keywords_positive` 匹配 | 匹配词返回 `matched_terms`；不相关标题 OBSERVE；test 通过；负词列表当前为空 | 负词/not_doing 未配置为过滤；本人可按 DNA 补充 |
| Z027 | 分析现有回答质量、竞争情况及尚未解决的问题 | L2 PARTIAL | `existing_answers` 摘要 + `unanswered` 人工备注 | 只校验并展示人工摘要，无自动竞争/质量分析；test 只验证缺失→OBSERVE | 需人工或后续研究输入；不得自动伪造 |
| Z028 | 判断本人是否具备真实经验、可靠证据和原创增量 | L2 PARTIAL | `owner_contribution`、`evidence_urls` 必填才可 ANSWER | test 验证缺增量→OBSERVE；不校验经历真实性 | 由本人填写/确认真实增量；不得代签 |
| Z029 | 输出 ANSWER、OBSERVE、SKIP 等明确决策与简洁理由 | L2 PASS | `zhihu.candidates` 决策分支 | 正反例 test 覆盖 ANSWER/OBSERVE/SKIP 与理由；discover CLI 输出 | 真实题选择由本人确认 |
| Z030 | 不仅依据热度筛选，不虚构曝光预测，不强制回答数量 | L2 PASS | 候选结构无热度/曝光预测/数量强制；risk high → SKIP | test 验证高风险 SKIP，结构仅含匹配词/理由/来源；无预测字段 | 持续真实运营由本人 |
| Z031 | 复用 SourceArtifact、ClaimLedger 和 Content Bundle 等已有能力 | L2 PARTIAL | 复用 Bundle/evidence-pack/ContentIntent/preresearch/copy_review；`SourceArtifact`/`ClaimLedger` 仅在 `m5_production.py` | 代码检索确认；test 验证 Bundle/预研究/审批链；无 Zhihu claim 样本 | `SourceArtifact`/`ClaimLedger` 未接入图文链（工程缺口）；真实 claim 由本人提供 |
| Z032 | 支持官方文档、GitHub、论文、实际实验等证据来源 | L2 PARTIAL | `evidence-pack`/Bundle 接受 https/repo:// 引用；`preresearch` 人工证据列表 | 模板接受任意公开来源 URL；test_precopy_research 通过；无类型化来源采集 | 实际论文/实验来源由本人选择并填摘要；工程未做采集 |
| Z033 | 事实、个人观点、合理推断及未验证信息明确区分 | L2 PARTIAL | draft 模板提示事实/判断分离；`evidence-pack.verification_status=required` | 仅模板与人工证据；无机器字段强制区分事实/观点/推断 | 真实知乎稿由本人审查；工程可后续细化 |
| Z034 | 不虚构使用体验、收入、实验结果或个人经历 | L2 PARTIAL | 模板/复制审查/具名审批；`zhihu.native_body` 不生成内容 | 未发现自动生成/伪造路径；无自动检测；test 覆盖 AI 声明与结构门 | 本人对真实经历负责；真实稿待审 |
| Z035 | 核心事实变化能够触发关联内容的重新校验 | L2 PASS | 预研究指纹 -> 复制审查绑定（graphic-input/draft/assets/research）-> Bundle/package 校验 | 修改 draft 后 export 被拒（test）；修改证据/资产使旧审批失效（shared tests）；外部网页变更不主动轮询 | 外部来源内容变化检测未实现；本人变更证据时重签 |
| Z036 | 支持针对指定知乎问题进行回答创作 | L3 NEEDS_OWNER_ACTION | `zhihu_ops start --format answer --select` → `graphic_project` → `resume` → `export` | 合成真实形状整链通过测试；`start` 要求 observation 为 ANSWER 且 `--select`；尚无真实问题/初稿 | 本人选择真实问题、签研究、写稿；不必等其余 99 项 |
| Z037 | 支持独立主题的知乎长文创作 | L2 PASS | `zhihu_ops start --format article --title --source` → article 导出 | test 合成 article 链通过；导出 title/summary/cover/body；无真实文章 | 真实文章与平台元数据由本人验证（见 Z057） |
| Z038 | 支持适合短观点表达的知乎想法 | L2 PASS | `zhihu_ops start --format pin` → `zhihu-pin.txt` | test 合成 pin 链通过；限制为项目轻量规则（350 字/9 行）；无真实想法 | 真实想法由本人创作/发布验证 |
| Z039 | 内容包含本人真实判断、经验、实验或原创转化，不仅是第三方信息复述 | L3 NEEDS_OWNER_ACTION | `start` 必须提供 `--thesis`；复制审查由具名人工 | 工程无法自动证明原创/真实经历；无真实稿 | 本人真实判断/经验与审查由本人完成 |
| Z040 | 创作过程中可以进行修改、审核和恢复，且最终内容符合对应形式的需求 | L2 PASS | `resume`、修改 draft、`copy_review.decide_graphic_bundle`、`export` 不可变目录 | test 验证修改内容后旧包被拒、resume 状态、重复 export 字节一致；结构门分别覆盖答案/文章/想法 | 真实内容修改/审核由本人 |
| Z041 | 支持检索已有 X 研究、原创帖子、长文和相关素材 | L2 PARTIAL | 共享 Bundle 可引用授权来源；无 X 索引检索/读取实现 | 代码检索无 X 资产搜索入口；文档仅说明可用授权 X 快照引用 | 工程未实现检索；真实授权 X 资产由本人提供 |
| Z042 | 支持将 X 长文转化为针对具体问题的知乎回答或文章 | L5 NOT_RUN | 无转换实现；可用 `start --source` 引用来源并人工改写 | 无真实 X 长文→知乎的流程证据 | 需本人授权 X 长文样本与人工适配；不允许机械复制 |
| Z043 | 支持从 X 短帖及互动中提炼知乎原创选题 | L5 NOT_RUN | 无 X 短帖/互动入口接入；仅文档指示 | 未运行；无真实样本 | 本人授权 X 短帖/互动数据后验证 |
| Z044 | 共享内容保留原始来源、原创身份、资产版本及证据关联 | L2 PARTIAL | Bundle/source_refs、assets/sha256、version、copy review 绑定 | 共享包保留来源与哈希；无真实跨端资产版本实证 | 真实跨端资产关联由本人验证 |
| Z045 | 不机械翻译或复制 X 成品；知乎内容须完成中文语境和用户需求适配 | L5 NOT_RUN | `zhihu.native_body` 要求知乎原生结构；无自动翻译/适配检查 | 仅有结构门；无真实适配成品 | 本人/宿主完成中文语境适配与审核 |
| Z046 | 知乎真实问题可以形成 X 原创选题 | L5 NOT_RUN | 未实现知乎→X 选题入口；现有 X 路由可手工输入主题/URL | 无真实知乎题→X 的流程证据 | 本人选择真实题后用既有 X 原创入口验证 |
| Z047 | 知乎评论中的有效观点、反馈和需求能够进入共享研究资产 | L2 PARTIAL | `editorial_inbox.add/promote`（`editorial_ops.account_allows` 支持 zhihu）+ 共享 signals | test_zhihu_ops 验证 inbox 记录；合成验证 promote/lead 链可运行；无真实评论；X 研究消费未验证 | 真实评论由本人授权提供；X 侧消费待真实案例 |
| Z048 | 同一主题能够产生 X、知乎各自适配的原生成品 | L5 NOT_RUN | 共享 Bundle 理论可复用；无实际双成品 | 无真实同源双成品证据 | 本人/宿主完成同一研究双平台原生成品 |
| Z049 | 内容资产具有可追溯关系，避免重复研究和重复创建 | L2 PARTIAL | Bundle id/source id/sha256、copy review 指纹、immutable export | 工程内指纹可追溯；无跨平台去重/检索实现 | 跨平台重复检测与真实追踪由本人/后续工程 |
| Z050 | 至少通过一个真实案例证明跨平台学习成果实际改变了后续内容 | L5 NOT_RUN | 无真实案例 | 未运行；无前后对照 | 本人真实运营积累案例 |
| Z051 | 支持复用已有原创图片、技术架构图及真实截图 | L2 PARTIAL | `graphic-input.json` images/cover → `graphic.package` → `graphic_offline` 媒体校验 | 合成 1x1 PNG 走通权利/哈希/ALT 门；无真实 X 图片或架构图样本 | 本人提供已授权真实图片并验证展示 |
| Z052 | 复用现有程序化绘图、Easel、MiniMax、Codex 宿主生图和 ChatGPT 手动生图入口 | L2 PARTIAL / L4 BLOCKED | `graphic_project --image-channel`；本报告修复 `zhihu_ops start --image-channel` 透传 | 默认 existing；合成测试验证透传 programmatic；不触发生成/付费；无真实生图授权/环境 | 本人按月/按需授权具体生图入口；真实生成与 Easel/宿主验证未执行 |
| Z053 | 图片来源、版权、哈希、ALT 和 AIGC 属性完整 | L2 PARTIAL | `graphic/package.py`、`media.rights_gate`、`visual_task_input`、`graphic_offline.verify_images` | 合成图片验证 rights/license/hash/alt/aigc 字段；无真实知乎图 | 真实图片权利与 AIGC 标注由本人确认 |
| Z054 | 图片尺寸、清晰度、封面及正文位置符合知乎实际展示需求 | L4 NOT_RUN | 平台规格有项目/第三方值；未做真实编辑器/桌面 App 检查 | 无真实设备或平台展示证据 | 本人在知乎编辑器桌面/App 检查并留指纹/时间 |
| Z055 | 生成可实际打开的图文成品，并完成桌面端及移动端展示检查 | L3 PARTIAL | `zhihu_ops.export` 生成 body + `local-preview.html` | 合成导出文件打开为 HTML，test 验证；无真实内容、无桌面/移动端检查 | 本人用真实内容完成桌面/移动端检查 |
| Z056 | 回答能够针对指定问题，具有清晰、直接的回答结构 | L2 PASS | `question_url`/`selection` 绑定 + `native_body` 的 `## 直接回答` 强约束 | test 覆盖错误开头拒绝、无选择拒绝、同题绑定；合成整链通过 | 真实回答内容与结构由本人审核 |
| Z057 | 文章支持完整标题、正文、封面及平台实际需要的元数据 | L2 PARTIAL | article 导出 title/summary/cover/body；平台元数据未定 | 合成测试通过；未核实知乎编辑器所需标签/分类/封面规则 | 本人或后续真实编辑器验证平台元数据 |
| Z058 | 想法符合短观点和轻量内容表达特点 | L2 PASS | `native_body` pin 项目规则 + `.txt` 产物 | 350 字/9 行及禁 Markdown 块的合成正反例通过；错误信息明确非官方硬限制 | 真实想法由本人验证 |
| Z059 | 图片、代码块、公式、引用、链接和表格在原生编辑器中正确展示或合理降级 | L4 NOT_RUN | `native_body` 检查 raw HTML/非 HTTPS 链接/内联图片；Markdown 由导出保存；图片单列 gallery | 仅合成/代码级；未在知乎原生编辑器打开；正文内联图片被拒绝，图片仅作为单独交付列表 | 本人在原生编辑器逐项检查；真实检查前不得判通过 |
| Z060 | 平台能力限制、格式规则和长度规则有可核验来源，不把项目建议值冒充官方硬限制 | L1 PARTIAL | `config/platforms/graphic-platforms.yaml`（basis: third_party/project），runbook 选型 | 配置明确区分第三方/项目值；pin 错误信息声明非官方硬限制；外部官方文档静态抓取不足 | 本人核实官方编辑器规则；未知不得当合格 |
| Z061 | 内容通过真实性、原创性、相关性、表达质量和版权审核 | L2 PARTIAL / L3 NEEDS_OWNER_ACTION | `preresearch`、具名 `copy_review`、`rights_gate`、`multichannel` 审计 | 合成链通过门禁；无知乎专用质量评分；无真实初稿人工审查 | 本人完成真实初稿质量/事实/版权审查 |
| Z062 | 已有回答的重复观点能够被识别，不进行低价值改写搬运 | L2 PARTIAL | `existing_answers` 摘要输入；无相似度/查重模块 | test 验证同题答案 URL 与摘要录入；未实现自动重复观点识别 | 需人工对照现有回答填写；自动识别属后续工程 |
| Z063 | 按真实创作过程执行知乎要求的 AI 辅助创作声明 | L2 PASS（记录）/ L4 NEEDS_OWNER_ACTION | `zhihu_native.ai_assistance` → `native_body` 未知即拒；导出记录 | test 验证 unknown 拒绝导出；导出保留 yes/no；未替本人声明 | 本人在知乎编辑器核对实际 AI 标识与声明 |
| Z064 | 独立核查创作者激励与商业收益资格，不混淆发布资格与收益资格 | L1 PARTIAL | runbook 规范段区分创作资格/AI 声明/收益资格 | 仅文档说明；无账号资格核查或回执 | 本人核对账号发布/收益资格；不得混淆 |
| Z065 | 人工审批与内容版本、身份、指纹绑定；修改内容后旧审批正确失效 | L2 PASS | `copy_review.decide_graphic_bundle` 绑定 graphic-input/draft/research/assets；`validate_context` 绑定 profile/question | test 验证改 draft 后旧 export 被拒；共享测试验证资产/身份改动拒绝；STALE_PROFILE 测试通过 | 真实审批由本人具名完成 |
| Z066 | 支持生成完整的本地交付成品和预览 | L3 PARTIAL | `zhihu_ops.export` 写 body、`local-preview.html`、`handoff.json`、不可变目录 | test 合成三种形态均导出本地文件且重复导出一致；无真实三形态成品 | 本人用真实内容完成三形态本地成品 |
| Z067 | 对已验证支持的内容类型，复用合法的官方工具或现有草稿交付适配器 | L2 PARTIAL | 无已接入官方远程草稿；只走人工 editor 路径；ZhihuSync 未集成 | 代码只输出本地包；导出标 `official_remote_draft=UNSUPPORTED`；无官方工具调用 | 官方工具无许可证/未验证远程草稿；本人可用人工路径 |
| Z068 | 不支持的交付能力明确标记 UNSUPPORTED，提供人工操作路径 | L2 PASS | `zhihu_ops.export` 的 `official_remote_draft`、`native_editor`、`native_qc=NOT_RUN` | test 断言 `UNSUPPORTED`、人工编辑器目标、本地文件；无虚假投递 | 人工编辑器操作由本人执行 |
| Z069 | 登录、草稿投递、公开发布分别遵循授权边界；未知执行结果不得自动重发 | L2 PASS | 知乎模块无登录/网络/投递代码；export 写一次不可变、无重试 | 代码检索无外部写；test 验证 export 幂等/冲突拒绝；文档区分授权 | 登录/草稿/发布授权与执行均由本人决定 |
| Z070 | 只有人工确认公开发布并登记真实可访问 URL 后，才记录 PUBLISHED | L2 PASS（共享机制）/ L4 NEEDS_OWNER_ACTION | `editorial_inbox.bind-publication` → `publication_binding`；`platform_learning_loop` 的发布状态校验 | 合成验证 bind/lead 需要具名 reviewer 与 HTTPS URL；无真实知乎发布 URL，导出不改 PUBLISHED | 本人发布后登记真实 URL、版本与时间；未取得前不得称 PUBLISHED |
| Z071 | 支持分析本人回答、文章下的真实评论 | L2 PARTIAL / L4 NEEDS_OWNER_ACTION | `editorial_inbox` 手工输入；`zhihu.comment_advice` | 手工/脱敏输入路径可用；无评论抓取或真实评论样本 | 本人提供授权评论或导出；不得读登录态 |
| Z072 | 能够区分真实问题、纠错、专业讨论、普通反馈及垃圾评论 | L2 PARTIAL | `COMMENT_KIND = question/correction/discussion/feedback/spam`，由人工选择 | test 验证不同 kind 输出行动；无自动分类器 | 分类判断由本人/宿主完成；真实评论待输入 |
| Z073 | 对值得互动的内容提供有实际增量的自然回复建议 | L2 PARTIAL / L4 NOT_RUN | `zhihu.comment_advice` 返回 `REPLY_SUGGESTION` 与下一步说明；不接收评论正文 | test 只验证 action 标志；代码不生成回复草稿，无评论区输入 | 需真实评论由本人/宿主用 Copywriter 起草；工程未实现草稿生成 |
| Z074 | 支持多轮交流判断，能够识别何时继续、何时结束 | L2 PASS | `comment_advice` 的 `question_unsolved`/`added_value`/`exchange_ended` | test 验证 spam→SKIP、correction→REPLY_SUGGESTION、讨论结束→OBSERVE；人工判定 | 真实多轮由本人决定 |
| Z075 | 不强制互动数量、不批量自动回复、不制造虚假互动 | L2 PASS | `comment_advice` `manual_only=true`、`outbound=false`；无发送代码 | test 断言 false/false；代码无互动 API；无数量门槛 | 真实互动由本人手动执行 |
| Z076 | 能够从问题、回答、评论及交流中识别真实用户痛点 | L5 NOT_RUN | discover/inbox 可记录人工观察；无真实数据 | 无真实问题/评论样本；无需求识别实证 | 本人在真实运营中提供样本并判断痛点 |
| Z077 | 区分普通兴趣、明确需求、商业意向及实际付费行为 | L5 NOT_RUN / L2 PARTIAL | inbox category（question/pain/request/criticism/...）+ `buyer_verified=false` | 手工类别与 lead 信号检查存在；无付费行为数据或真实验证 | 本人记录真实意向/付款证据；不得把阅读当付费 |
| Z078 | 需求结论关联真实来源，不从阅读量直接推断购买意愿 | L2 PARTIAL | `editorial_inbox.validate` 校验 HTTPS 来源与时间；lead 要求 consent/reviewer | test/合成链验证来源与审批；无真实运营验证 | 真实需求来源由本人提供并核对 |
| Z079 | 能够将有价值的重复需求反馈至已有商业策略体系 | L2 PASS（合成路径）/ L5 NOT_RUN | `editorial_inbox.promote` → `handoff_lead` → `editorial_feedback.lead` | 合成验证：知乎账号/platform 可生成 `REVIEW_REQUIRED` OPC lead，`paid_demand_verified=false`；test_editorial_inbox/feedback 通过 | 真实知乎需求 handoff 由本人授权/确认；不自动外发 |
| Z080 | 不未经授权开展营销、私信推广或建立不必要的用户画像数据库 | L2 PASS | 无营销/私信/自动发送代码；无新用户库；仅本地 CSV 记录 | 代码检索无 outbound；test 断言 `outbound=false`、`paid_demand_verified=false`；无新 DB | 任何对外营销/私信须单独授权，不属本轮 |
| Z081 | 支持通过已授权的官方接口或人工方式记录真实创作数据 | L2 PARTIAL / L4 NEEDS_OWNER_ACTION | `platform_learning_loop` 本地 CSV；知乎账号可作 platform/account 记录 | 合成验证 `platform_learning_loop.analyze` 接受 zhihu/answer 数据；官方 API 未接入；无真实账号数据 | 本人人工填真实指标或授权官方接口 |
| Z082 | 区分阅读、赞同、收藏、评论、关注等实际可获取指标 | L2 PARTIAL | `platform_learning_loop.SNAPSHOT_COLUMNS` 含 views_or_reads/likes/comments/saves/shares/follows 等 | 列结构与测试存在；未定义知乎“赞同/收藏”到字段的中文映射或真实账号口径 | 本人确认真实知乎指标口径后填入；缺失保持 UNKNOWN |
| Z083 | 支持 T+24H、T+72H、T+7D 等同龄内容观察窗口 | L2 PASS | `WINDOW_HOURS`（18–36h/60–84h/144–192h）；analyze 校验 | test_platform_learning_loop 通过；合成 T+24 数据可分析 | 真实观察窗口数据由本人采集 |
| Z084 | 支持按主题、内容形式、受众及实际投入时间进行分析 | L5 NOT_RUN / L2 PARTIAL | `platform_learning_loop.analyze` 分组含 platform/account/format/discovery_source/topic/window/founder_hours | 代码支持主题/形式/投入；无受众字段/真实知乎数据 | 受众维度与真实分析需本人运营数据 |
| Z085 | 未获取数据标记 UNKNOWN，不将缺失值视为零，不伪造运营结果 | L2 PASS | `platform_learning_loop._metric` 空值→None；分组报告 missing_interest；报告 data_origin 标注 | test_platform_learning_loop 通过；合成缺值得空/缺失计数而非 0；无自动预测 | 真实数据缺失时本人保持 UNKNOWN |
| Z086 | 支持 7 天、14 天、30 天运营复盘 | L2 PARTIAL / L5 INSUFFICIENT_DATA | 仅复用 `platform_learning_loop` 的 T+24/72/7D 观察窗口与共享报告；无专门 7/14/30 日历复盘 | 代码检索未找到 7/14/30 专用报告；无真实时窗数据 | 若确需该复盘报告由工程补最小脚本；真实数据由本人积累 |
| Z087 | 支持分析高价值及低价值内容的可能原因 | L5 INSUFFICIENT_DATA | 共享 peers/experiments 机制存在；无知乎真实样本 | 无真实可比较观察，无法形成高低价值分析 | 本人积累真实数据后再分析 |
| Z088 | 支持单变量实验，避免把偶然流量当作因果规律 | L2 PASS（共享机制）/ L5 NOT_RUN | `editorial_experiments` 单变量 hook/title/cover 等 + 实验链接校验 | test_editorial_experiments 5/5 通过；无知乎真实实验样本；报告写明 observational not causal | 本人真实实验需授权/样本；不得宣称因果 |
| Z089 | 学习经验具有来源、适用范围、验证状态及失效条件 | L2 PARTIAL / L5 NOT_RUN | 沿用既有 X 经验/学习记录格式；知乎无真实经验条目 | 无知乎实证条目；仅结构与文档 | 本人在真实运营中记录来源/范围/失效条件 |
| Z090 | 新 Agent 会话能够召回有效经验，并证明其实际影响后续决策或内容 | L5 NOT_RUN | 无新会话前后对照；无真实经验条目 | 未运行；无证据 | 本人/宿主完成跨会话召回与改稿对照 |
| Z091 | 支持使用自然语言启动知乎各类运营任务 | L2 PARTIAL | `skills/zhihu-native-ops/SKILL.md`、`AGENTS.md`、`CLAUDE.md`、`platforms.py route` | SKILL 文件与路由存在；route 输出可见；check_skill_references 通过；无三宿主真实盲测 | 宿主实际加载/触发由本人/宿主验证（Z094） |
| Z092 | 能准确区分知乎与 X 的任务意图，加载正确的平台规则 | L2 PARTIAL | Skill description 明示不触发 X-only/无关任务；AGENTS/CLAUDE 分入口；平台配置隔离 | 静态路由与测试隔离通过；无跨宿主同请求实测 | 本人做宿主交叉意图测试；工程规则已分离 |
| Z093 | 按需加载当前任务所需内容，不重复调用无关 Skill 或读取大量无关文档 | L4 NOT_RUN | Skill 指示按步骤加载；无工具调用轨迹统计 | 未测量上下文/加载行为 | 宿主侧验证；当前只有约定 |
| Z094 | Claude Code、Codex、OpenCode 新会话能够完成任务启动及恢复 | L4 BLOCKED | 仓库规则/Skill 存在；未启动三宿主测试 | 本次仅在单个宿主环境人工审计；未运行三宿主新会话 | 本人分别在 Claude Code、Codex、OpenCode 新会话按同一提示验证启动/恢复 |
| Z095 | 记录典型任务真实耗时、模型调用或可获得的消耗数据，能够定位效率瓶颈 | L5 NOT_RUN | 无耗时/模型消耗记录机制或数据 | 未实现/未测量；测试耗时不能替代业务耗时 | 本人真实运营后补数据；工程按需最小采集 |
| Z096 | 官方接口调用前核查权限、额度及费用，禁止未经授权扣费 | L2 PARTIAL | 知乎代码无官方接口调用；共享 billing guard 未触碰；文档要求调用前查权限/额度/价格 | 代码检索无付费/外部调用；无 ACL/额度实测 | 本人授权并核对官方额度/费用；未授权不调用 |
| Z097 | 密钥、登录态及真实私有运营数据不得进入 Git | L2 PASS | 无密钥/登录态代码；配置为公开 pilot DNA；测试不读私有数据 | `test_receipt_secrets.py` 29 通过；`check_subprocess_policy`/`repo_policy`/`dev_check` 通过；未读取 `.env`/登录态 | 真实评论/账号数据仍由本人放在 ignored/私有位置 |
| Z098 | 复用现有安全、审批、计费、素材权利及状态恢复机制 | L2 PASS | 复用 copy review、rights gate、media validation、不可变写入、profile/context 校验 | test_zhihu_ops 11/11（含本报告修复）、共享套件与 dev_check 通过；无新付费路径 | 真实审批/登录仍须本人 |
| Z099 | 新功能具有正反例测试和实际运行证据，不能破坏 X 与其他图文、视频能力 | L2 PARTIAL | `tests/test_zhihu_ops.py`、平台/图文/X 回归、CI | 本地定向回归全绿；同 SHA CI（Ubuntu/Windows/policy）success；无真实知乎运行证据 | 真实平台证据由本人积累；CI 不等于 L4 |
| Z100 | 需求、实现、测试、真实验收和未完成事项逐项对应，禁止通过修改状态或降低标准伪造完成 | L2 PARTIAL | 候选 `docs/ZHIHU-V1-ACCEPTANCE.md` + 本独立报告 | 本报告逐项核对并纠正：候选部分 L1/L2 声明比证据更乐观；真实 0/15、无假完成 | 本人完成真实证据；工程侧继续按层级记录，不以自报或 CI 冒充 L4/L5 |

## 6. S01–S30 端到端场景验收

| 场景 | 验收内容（原文） | 独立结论 | 验证方法与实际结果 | 证据/剩余问题 |
|---|---|---|---|---|
| S01 | 新会话识别知乎运营任务 | L4 BLOCKED | 仓库有 Skill/路由，未做新会话宿主测试 | 本人/宿主要求实测；见 S29 |
| S02 | 从真实知乎热榜发现选题 | L4 BLOCKED | 无官方热榜客户端、未授权 | 需本人授权/导出；当前仅本地输入 |
| S03 | 根据指定主题搜索真实问题 | L4 BLOCKED | 无官方搜索客户端、未授权 | 需本人授权；当前 discover 只能筛本地观察 |
| S04 | 筛选多个候选知乎问题 | L2 PASS | test_zhihu_ops 覆盖多候选去重、风险/关键词/增量分支，决策 ANSWER/OBSERVE/SKIP | 合成样本；真实题由本人 |
| S05 | 分析已有回答及原创增量 | L2 PARTIAL | existing_answers 摘要 + unanswered/owner_contribution 手工填写；test 只验证必填门 | 无真实公开摘要/人工对照；本人填 |
| S06 | 正确拒绝低价值、高风险问题 | L2 PASS | test 验证 risk high→SKIP，缺匹配/回答/增量→OBSERVE，跨题/未来/污染输入拒绝 | 合成正反例通过 |
| S07 | 对选定问题开展证据研究 | L3 NEEDS_OWNER_ACTION | 预研究门/证据包共享；无真实选定问题 | 本人选择真实题并签 pre-copy research |
| S08 | 针对指定问题制作原创回答 | L3 NEEDS_OWNER_ACTION | 合成 answer 从 start/resume/签审/export 全链通过；无真实回答 | 本人定题、写稿、审签；勿等全项完成 |
| S09 | 独立主题制作知乎长文 | L3 NOT_RUN | 合成 article 导出通过；无真实长文 | 在首个回答后按本人节奏做真实文章 |
| S10 | 制作符合平台特点的想法 | L3 NOT_RUN | 合成 pin 导出通过；无真实想法 | 真实想法由本人创作/发布 |
| S11 | X 短帖转化为知乎选题 | L5 NOT_RUN | 无授权 X 短帖样本/流程 | 本人授权 X 资产后验证 |
| S12 | X 长文转化为知乎文章或回答 | L5 NOT_RUN | 无 X 长文转换实现/样本 | 本人授权 X 长文后人工适配并验证 |
| S13 | X 原创图片跨平台复用 | L4 NOT_RUN | 仅合成图片通过权利/哈希校验；无 X 原图 | 本人提供已授权 X 图片 |
| S14 | 同一研究形成 X 与知乎原生成品 | L5 NOT_RUN | 共享 Bundle 可用，但无同一研究双成品 | 本人/宿主完成真实双成品 |
| S15 | 知乎真实问题反哺 X 选题 | L5 NOT_RUN | 无真实案例 | 本人选定真实题后在 X 路由验证 |
| S16 | 完成图文质量、版权和原创性检查 | L2 PARTIAL | 共享复制审查、权利门、平台审计在合成链运行 | 真实知乎稿人工审核未做；本人 |
| S17 | 生成可实际打开的本地预览 | L3 PARTIAL | `export` 生成 `local-preview.html` 合成可打开；无真实内容/设备检查 | 本人完成真实三形态预览检查 |
| S18 | 修改内容后旧审批失效 | L2 PASS | test 验证改 draft 后 export 被拒；共享 copy review/asset 改动测试通过；graphic-input 指纹绑定 | 外部来源变化不主动检测（见 Z035） |
| S19 | 通过授权渠道交付真实平台草稿，或使用明确的人工路径 | L4 NEEDS_OWNER_ACTION | 本地 export 标 `UNSUPPORTED` 远程草稿并给人工编辑器路径；未登录/投递 | 本人决定人工编辑器交接/授权 |
| S20 | 人工发布并登记真实 URL | L4 NEEDS_OWNER_ACTION | 无真实发布；共享 inbox/learning URL 登记机制合成可运行 | 本人发布并登记；未取得前不得称 PUBLISHED |
| S21 | 获取真实评论并进行互动筛选 | L4 NEEDS_OWNER_ACTION | 无真实评论；`comment_advice` 仅人工标签 | 本人提供授权/脱敏评论 |
| S22 | 针对真实用户问题提出有效回复 | L4 NOT_RUN | 无评论正文输入/回复草稿生成；test 只验证 action | 本人提供真实评论，宿主用 Copywriter 起草并人工确认 |
| S23 | 从评论中提取实际用户需求 | L5 NOT_RUN | 共享 inbox 合成可记录/绑定/lead；无真实样本 | 本人积累真实评论并按 consent 流程记录 |
| S24 | 记录真实创作指标及观察时间 | L4 NEEDS_OWNER_ACTION | `platform_learning_loop` 合成 zhihu/answer T+24 分析可运行；无真实指标 | 本人按 T+24/72/7D 填本地 CSV，不填零 |
| S25 | 完成基于实际数据的运营复盘 | L5 INSUFFICIENT_DATA | 无真实时窗数据 | 本人积累至少可比样本后复盘 |
| S26 | 跨会话召回历史经验并改变内容 | L5 NOT_RUN | 无真实经验/前后对照 | 本人/宿主完成跨会话试验 |
| S27 | 额度耗尽时阻止未授权付费调用 | L2 PARTIAL | 知乎路径无任何付费/API 调用；共享 billing guard 未改动；无真实额度耗尽测试 | 本人授权/核对官方额度；未授权不接付费 |
| S28 | 接口失败或执行结果未知时安全恢复 | L2 PASS | 无外部接口；export 不可变、重复调用幂等、冲突拒绝；共享审批失效/恢复测试通过 | 未来接入接口时须继承无重试/未知不重发规则 |
| S29 | 三种 Coding Agent 宿主分别实测自然语言入口及恢复 | L4 BLOCKED | 仅仓库 Skill/AGENTS/CLAUDE 静态核验，未启动三宿主 | 本人分别在 Claude Code、Codex、OpenCode 新会话测试 |
| S30 | 知乎新增能力不破坏 X 和其他平台既有流程 | L2 PARTIAL | 本地定向回归、X/图文/平台测试与 dev_check 通过；同 SHA CI success；无真实平台运行 | 真实平台回归由后续真实运营验证 |

## 7. 15 个真实平台验收格：0/15

仅以下状态为本次独立审计结论；没有真实 URL、审核、平台展示或运营数据，**不得声称完成**。

| 验收维度 | 回答 | 文章 | 想法 |
|---|---|---|---|
| 原创内容质量 | NEEDS_OWNER_ACTION（无真实选定问题/初稿） | NOT_RUN | NOT_RUN |
| 素材与格式 | NOT_RUN（仅合成结构门） | NOT_RUN（仅合成结构门） | NOT_RUN（仅合成结构门） |
| 本地成品预览 | NOT_RUN（真实内容未生成可打开预览） | NOT_RUN | NOT_RUN |
| 真实平台交付 | NEEDS_OWNER_ACTION（仅人工编辑器路径，未登录/投递） | NEEDS_OWNER_ACTION | NEEDS_OWNER_ACTION |
| 真人审核及发布 | NEEDS_OWNER_ACTION（无具名审核/发布 URL） | NEEDS_OWNER_ACTION | NEEDS_OWNER_ACTION |

每格后续补录必须包含：内容版本与指纹、同一候选 SHA、采证时间、授权状态、真实 URL 或可适用的本地原生预览、具名审核/责任方；账号、费用、未取得指标保持 UNKNOWN；不得向 Git 提交账号令牌、截图中的私有数据或未授权私有资料。

## 8. 必须由本人完成的下一步（按顺序，先交付首个回答）

1. **本人选定一个真实知乎问题并授权取证**（不等待 100 项）：打开知乎确认问题 URL、内容方向、本人真实经验/证据、已有回答缺口与风险；按 `docs/ZHIHU-NATIVE-OPS.md` 格式把脱敏观察写入 ignored 本地 JSON（`url/title/observed_at/origin/existing_answers/unanswered/owner_contribution/evidence_urls/risk`），运行 `python scripts/zhihu_ops.py discover --input <该JSON>`；本人确认 `ANSWER` 后再用 `--select` 起项目。
2. **本人具名签署预研究与文案审查**：填写 `00_preresearch` 四个文件与 evidence-pack 引文，运行 `python scripts/preresearch.py status --project <slug>` 后由本人具名 `approve`；写 `draft.md`（回答以 `## 直接回答` 开头）；设置 `zhihu_native.ai_assistance` 为本人核实的 `yes`/`no`；运行 `python scripts/copy_review.py <slug> --approve-graphic-bundle --reviewer <本人> --opinion "<理由>" --confirm` 与 `python scripts/zhihu_ops.py export --slug <slug>`。
3. **本人在知乎原生编辑器检查并发布**：在桌面端与 App 逐项检查标题、封面、摘要、图片、代码块、公式、引用、链接、表格、AI 辅助声明；记录内容指纹、检查时间、账号与授权状态；人工发布后只登记真实可访问 URL，才能记录 PUBLISHED。不得让 Agent 替本人登录/投递/发布。
4. **真实平台 15 格写回**：按回答→文章→想法分别补齐真实证据；每格缺项保持 NOT_RUN/NEEDS_OWNER_ACTION；不得用本地文件/CI 代替。
5. **官方接口/费用与账号资格核对（需要时）**：本人登录知乎开放平台确认账号 ACL、额度、价格、接口权限与创作/收益资格；授权前不接入官方写/读接口，不调用任何扣费工具。若要采信 ZhihuSync 校验结论，本人按固定提交 `420a19d` 在本地重跑并留脱敏回执；无许可证不内嵌代码。
6. **评论与需求闭环**：真实发布后，本人提供授权或脱敏评论，使用 `zhihu_ops.py comment` 与 Copywriter 起草人工回复建议；把有效观察送入 `editorial_inbox` 并在授权后使用 `lead` 路径；不自动发送、不建立用户画像库。
7. **真实指标与复盘**：本人按 T+24H/T+72H/T+7D 填写 `.local/platform-learning/content-index.csv` 与 `metric-snapshots.csv`，运行 `platform_learning_loop.py`；缺失值留空/UNKNOWN；至少积累可比样本后再复盘，不把偶然流量当因果。
8. **三宿主验收（S01/S29/Z091–Z095）**：本人分别在 Claude Code、Codex、OpenCode 全新会话粘贴同一自然语言任务（如“今天知乎有哪些值得回答的问题？”、“继续我的知乎回答”）并记录是否加载 `skills/zhihu-native-ops/SKILL.md`、能否恢复本地项目；任何未运行宿主保持 BLOCKED，不凭静态文件称通过。
9. **X/跨平台复用验收（Z041–Z050）**：本人提供已授权 X 短帖/长文/图片/研究资产，按同一 Bundle 引用并人工完成知乎适配；记录一个真实的前后对照案例后再宣称双向复用。不要复制或机械翻译 X 成品。
10. **停止条件**：人工流程已足够高效时停止新增自动化；连续两轮选题调整仍无有效需求反馈时重新评估内容定位/平台选择；显著挤占核心求职任务时暂停。不要为凑满 Z001–Z100 推迟首个真实回答。

## 9. 最终判定

**非 OK。** 在固定 SHA `1d3479e8` 上，工程候选达到的主要是 L1/L2（离线、合成、正反例与共享门禁复用），同 SHA 历史 CI 成功但较晚一次 push CI 被取消；没有 L4 真实平台验收，也没有 L5 持续运营价值证据。真实 15 格为 **0/15**。任何未取得真实 URL、真人审核、平台展示和真实运营数据的事项都保持 NOT_RUN / NEEDS_OWNER_ACTION / BLOCKED / INSUFFICIENT_DATA，不以自报矩阵、文件名、README 或 CI 代替。
