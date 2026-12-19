# 知乎运营 V1.0 候选验收

> Last verified: 2026-12-20 — 2026-12-20 现有固定 TrendRadar 入口成功采集 `2026-12-20.db`（254 行、20 条知乎问题行、20 唯一 URL）；`zhihu_ops hotspots` 过滤得 2 条真实 `OBSERVE` 候选，18 条无账号词拒绝；真实输出导入 Editorial Ops `added=2`，`start --select` 退出 4 未创建项目。`zhihu-hot` 仍 HTTP 500；旧 `2026-11-11.db` 仍 stale 全部拒绝。PR #285 DIRTY 冲突已在独立 worktree 只做治理/日期冲突处理（head `0f9da7ac`，CI success，MERGEABLE/CLEAN）；main 并发至 `1d1d78de`；未推 main、未合并 PR。三宿主只读证据保留不重跑、仅 L4 PARTIAL。**2026-12-20 续**：五个公开候选与两条新鲜真实 TrendRadar 候选（F、G）逐项比较后仍推荐 A《Codex可以100%正式接管所有编程工作了吗？》待 Owner 核实/确认；F 事实未核实，G 涉具名个人健康“网传”信息、不推断诊断且不作首题；七候选均未建项目或签研究，未改代码、未重跑已证事项。真实平台仍 0/15。
> Last verified: 2026-12-19。真正的候选以承载本文件的 Draft PR 的 GitHub `head_sha` 和同一提交的 Checks 为准；不将历史 CI 借给本候选。独立复核将语义类启发式发现降为 `review_required`（避免词项/链接误判阻断），补充前言开头拒绝与误判/漏判测试；新增 `origin=public_search_result` 用于记录由公开搜索结果人工整理的候选摘要（不是仓库站内搜索/真实热榜）；5 个公开候选完成公开资料与大纲预备并经 `discover` 均为 `OBSERVE`（缺本人经历与风险确认），后续比较推荐 A《Codex可以100%正式接管所有编程工作了吗？》待 Owner 核实/确认，直接知乎页面返回 HTTP 403 且只有二手/索引摘要。本轮将 Zhihu pilot 接入只读 TrendRadar SQLite（平台过滤后再限流、显式 `--trendradar-db`，并输出 `hotspot_candidates` 供 Editorial Ops 导入观察）；主工作区最新库为 2026-11-11、调度任务不存在，25 条知乎行均因 stale 被拒、0 当前观察。三宿主只读非交互新会话启动/resume 实测通过但仅 L4 PARTIAL。仍无真实账号、真实评论/指标或公开发布证据。

审计基线：`main 1d1d78def970f4dc62b6d1c6e6362f7e3d8bde7e`（期间从 `16b73859` 并发推进）、本候选依赖 Draft #285 `0f9da7ac079b7bc68facfca61fb17343ea93ba30`（冲突处理后） / #286 `1d3479e82766ce62c3407035427738eb0f66c417`。本次运行前述共享链，未触发付费、登录、外部写或公开发布。2026-12-20 新鲜 TrendRadar 公开列表经 `zhihu_ops hotspots --collect --trendradar-db` 验证；`zhihu-hot` 公共列表仍 HTTP 500（`SOURCE_UNAVAILABLE`）；公开搜索/TrendRadar 清单过滤未冒称官方站内搜索；**真实运营 0/15，不是 OK**。

L1 架构/需求，L2 工程和合成正反例，L3 真实输入的本地贯通，L4 真实平台，L5 真实经营。下表 PASS 只适用于行内标出的层级，不能越级推断。工程证据入口：[运行手册](ZHIHU-NATIVE-OPS.md)、[测试](../tests/test_zhihu_ops.py)。实际成本/用时需真实业务运行；不能用测试耗时代替。

## Z001–Z100

| 要求 | 深度/状态 | 实现与证据 | 剩余事项 | 责任 |
|---|---|---|---|---|
| Z001 | L1 PARTIAL | Account DNA → load_profile → start/resume | 本地身份提案不等账号已确认 | 工程；真实层由本人 |
| Z002 | L1 PASS | Account DNA → load_profile → start/resume | 四个方向在 DNA 明载 | 工程；真实层由本人 |
| Z003 | L1 PASS | Account DNA → load_profile → start/resume | X 与知乎作用各自定义 | 工程；真实层由本人 |
| Z004 | L1 PASS | Account DNA → load_profile → start/resume | 不按粉丝或热度放行 | 工程；真实层由本人 |
| Z005 | L1 PARTIAL | Account DNA → load_profile → start/resume | 实际预算、停线复盘待本人确认 | 工程；真实层由本人 |
| Z006 | L1 PARTIAL | 官方文档与 ZhihuSync 固定 `420a19d` 只读核对（含官方 `POST /openapi/publish` 文档） | 账号 ACL、额度、价格与真实可用性仍未知；未建 API 适配器 | 工程；真实层由本人 |
| Z007 | L2 PARTIAL | 隔离复现 `420a19d` 的 `finalize_validate_json.py`（sha256 `6ad6940c…`）：article/question/pin 退出 0，answer 退出 3，非法 JSON 退出 2，旧 `latest.json` 保留；无许可证未内嵌 | 预览/真实发布未执行；仅本地结构校验 | 工程；真实层由本人 |
| Z008 | L1 PASS | 上游固定 420a19d 与只读/本地预览选型 | 第三方能力、许可、边界已比较 | 工程；真实层由本人 |
| Z009 | L1 PARTIAL | 上游固定 420a19d 与只读/本地预览选型 | 稳定性非真实平台证据 | 工程；真实层由本人 |
| Z010 | L1 PASS | 上游固定 420a19d 与只读/本地预览选型 | 官方优先/备用/停用均有依据 | 工程；真实层由本人 |
| Z011 | L1 PASS | #285 / AGENTS / config/registry → workflow_routes | 复用 #285 双线约束 | 工程；真实层由本人 |
| Z012 | L2 PASS（实现路径） | `zhihu_ops.start/resume/export` → `graphic_project` → `preresearch` → `claim_evidence`（SourceArtifact/ClaimLedger）→ `copy_review` → `graphic_offline`/`graphic.package`/`media.rights_gate`/`multichannel`；`editorial_ops.account_allows`；验证：代码实际导入调用；test_zhihu_ops 覆盖合成整链、claim evidence、权利与指纹；dev_check 通过 | 真实内容与真实平台由本人 | 本人/宿主 |
| Z013 | L2 PARTIAL | #285 / AGENTS / config/registry → workflow_routes | 未获三宿主同形请求盲测 | 工程；真实层由本人 |
| Z014 | L2 PASS | #285 / AGENTS / config/registry → workflow_routes | 无平行库或审批链 | 工程；真实层由本人 |
| Z015 | L2 PARTIAL | #285 / AGENTS / config/registry → workflow_routes | 规则与 CLI 对齐；实际宿主未验 | 工程；真实层由本人 |
| Z016 | L2 PASS | Account DNA → load_profile → start/resume | 本地独立 profile，身份为 pilot | 工程；真实层由本人 |
| Z017 | L1 PASS | Account DNA → load_profile → start/resume | 可配置表达、受众和专业边界 | 工程；真实层由本人 |
| Z018 | L5 NOT_RUN | Account DNA → load_profile → start/resume | 未有同源个人经历的双平台实证 | 本人/宿主 |
| Z019 | L2 PASS | Account DNA → load_profile → start/resume | 起稿写入版本和指纹；恢复核对 | 工程；真实层由本人 |
| Z020 | L2 PASS | Account DNA → load_profile → start/resume | 知乎 profile/规则未变更 X | 工程；真实层由本人 |
| Z021 | L2 PASS（公开 TrendRadar 清单）+ L3 PARTIAL / L4 BLOCKED | `zhihu_ops hotspots --collect --trendradar-db` 复用 `TrendRadarSqliteAdapter`/`hotspot_route`；allowlist 含 `zhihu-hot`、`trendradar-sqlite`；2026-12-20 现有 `router_schedule.py run` 成功生成新鲜 `2026-12-20.db`（254 行、20 条知乎问题行、20 唯一 URL）；`hotspots --collect --limit 30 --timeout 8` 得 2 条真实 `OBSERVE`、18 条 `NO_ACCOUNT_TERM` 拒绝、非 stale；`zhihu-hot` 仍 HTTP 500；旧库 25 条 stale 全拒绝 | 官方热榜/搜索/推荐 ACL/额度未接入；真实候选待 Owner 选题；不把列表过滤当站内搜索 | 工程；真实层由本人 |
| Z022 | L4 BLOCKED | `zhihu-hot`/`trendradar-sqlite` 均为 `LIST_ONLY` 本地过滤，不是站内搜索；TrendRadar 新鲜 20 行只做本地账号词过滤（2 候选）；公开网页搜索由 Agent 记录为 `public_search_result`，仓库无搜索适配器；未调用官方搜索/无账号额度 | 本人授权官方接口后再验证；当前只有列表过滤与手工导入 | 本人/宿主 |
| Z023 | L2 PARTIAL | `existing_answers` 只接受同题 URL + 人工核对摘要，无抓取；公开候选仅取得公开搜索/转载摘要，直接页 HTTP 403，旧回答正文未独立核对；2026-12-20 新鲜 TrendRadar 2 条真实候选仅标题/URL/排名/时间，缺 `existing_answers` 等全部研究字段；F 一手事实未定位（搜索无结果/额度错误），G 个人健康“网传”信息不推断、不重复为事实 | 官方回答/摘要读取仍待本人授权；Owner 需核实当前页面、完整回答与 F/G 风险 | 工程；真实层由本人 |
| Z024 | L2 PASS（共享机制）/ L5 NOT_RUN | 复用同一 `hotspot_route` 计划/候选与 `editorial_ops.import-hotspots`（知乎账号）；X 资产可经 `x-assets` 只读检索 | 真实 X 研究资产与跨平台对照未运行 | 工程；真实层由本人 |
| Z025 | L2 PASS | zhihu_ops discover → candidates；TrendRadar 平台过滤、stale/缺失状态、非问题 URL 计数及 `hotspot_candidates` → Editorial Ops 桥；2026-12-20 新鲜真实输出 20 唯一知乎问题 URL、2 候选、18 无账号词拒绝，来源/抓取时间/收集时间完整；真实输出 Editorial Ops `added=2`；旧库 stale 拒绝；公开搜索来源标记不是仓库搜索 | 真实数据输入与限制说明由本人核对；候选仍需 Owner 研究/选择 | 工程；真实层由本人 |
| Z026 | L2 PARTIAL | `zhihu.candidates` 用标题关键词作提示（`matched_terms`/`keyword_hints_only`），并以 `question_detail`/`reader_need`/`owner_fit` 与账号定位匹配说明补充；关键词不再单独决定；验证：test：无关键词但填写 owner_fit 且实质字段齐全仍 ANSWER；无 owner_fit 且无关键词 OBSERVE；缺 reader_need 进入 missing | 语义匹配与最终适配由本人判断；关键词只是提示 | 本人/宿主 |
| Z027 | L2 PARTIAL | `existing_answers` 需人工填写同题关注摘要；`unanswered`/`reader_need` 提供缺口与读者需求；不自动抓取或核验摘要；验证：test 验证字段缺失→OBSERVE 与缺项列表；review 对高度重复摘要发 `REPETITION_SIGNAL`；5 个公开候选仅有公开搜索/二手摘要，竞争分析不完整 | 真实公开摘要/竞争判断由本人填；自动竞争分析未实现 | 本人/宿主 |
| Z028 | L2 PARTIAL | `owner_contribution` 与可查 `evidence_urls` 必填；`owner_fit` 说明定位匹配；review 检查草稿是否体现本人增量；验证：test 验证缺增量/缺证据拒绝；review 在草稿未体现增量时发 `ORIGINAL_INCREMENT_MISSING`；公开候选均未代填 `owner_contribution`，不验证经历真实性 | 真实经历与贡献由本人填写/确认，不得代签 | 本人/宿主 |
| Z029 | L2 PASS | `zhihu.candidates` 三态决策、理由与 `missing` 缺项列表；验证：正反例 test 覆盖 ANSWER/OBSERVE/SKIP、缺项与关键词提示语义；5 个公开候选经 discover 均 OBSERVE（缺 `owner_contribution` 与 `risk=low`） | 真实题选择由本人确认 | 本人/宿主 |
| Z030 | L2 PASS | zhihu_ops discover → candidates / existing answers | 没有热度计数、曝光预测和硬回帖量 | 工程；真实层由本人 |
| Z031 | L2 PASS（工程）/ L3 NEEDS_OWNER_ACTION | `claim_evidence` 接入 `SourceArtifact`/`ClaimLedger`：`source-refs.json` + `claim-ledger.json` 逐字引文校验、文案指纹绑定、导出强制 `VERIFIED`；正反例测试 | 真实知乎 claim 与来源快照由本人填写/核对 | 工程；真实层由本人 |
| Z032 | L2 PARTIAL | 预研究/Bundle 可引用 HTTPS 或 `repo://`；claim evidence 可冻结官方文档/代码/论文摘录 | 实际论文/实验来源由本人选择并填入 | 工程；真实层由本人 |
| Z033 | L2 PARTIAL | 模板/预研究/claim ledger 要求事实引文与作者判断分开；未审真人知乎稿 | 真实稿事实/观点/推断边界由本人审查 | 工程；真实层由本人 |
| Z034 | L2 PARTIAL | preresearch → copy_review → Bundle/handoff | 入口不会编造第一人称，缺真人事实审查 | 工程；真实层由本人 |
| Z035 | L2 PARTIAL | `claim_evidence.pin/recheck` 固定来源快照 SHA；`copy_review` 指纹纳入 `claims/` 与 `claims/sources/*` 字节；导出拒绝失效审批；test：修改 draft/claim ledger/来源快照后审批失效、recheck 报 CHANGED、旧审批拒绝；不轮询外部网页。changedetection.io（Apache-2.0，维护中）已评估但未接入，提醒不等于事实核验 | 外部网页主动监控未实现；核心事实变化须本人重新取证、pin/recheck 并重审 | 本人/宿主 |
| Z036 | L3 NEEDS_OWNER_ACTION | zhihu_ops start/export → graphic_offline / native_body | 7 个候选（5 公开 + 2 新鲜真实 TrendRadar）已比较并整理证据/大纲（推荐 A 待确认）；均 OBSERVE、缺本人经历/研究字段，`start --select` exit 4 拒绝、未建项目；真实初稿待本人定题 | 本人/宿主 |
| Z037 | L2 PASS | zhihu_ops start/export → graphic_offline / native_body | 标题、摘要、封面约束和本地包 | 工程；真实层由本人 |
| Z038 | L2 PASS | zhihu_ops start/export → graphic_offline / native_body | 独立轻观点和 TXT 产物 | 工程；真实层由本人 |
| Z039 | L3 NEEDS_OWNER_ACTION | zhihu_ops start/export → graphic_offline / native_body | 真实增量及语境必须真人认可 | 本人/宿主 |
| Z040 | L2 PASS | zhihu_ops start/export → graphic_offline / native_body | 现有签名/恢复与版本绑定复用 | 工程；真实层由本人 |
| Z041 | L2 PARTIAL / L5 NOT_RUN | `zhihu_ops x-assets` 只读索引指定本地 X 项目的短帖/长文/图片/研究笔记；`x-import` 冻结 SHA 并绑定 Bundle | 无真实授权 X 资产，不读取默认私有目录 | 工程；真实层由本人 |
| Z042 | L5 NOT_RUN | `x-import` 可引用已授权 X 长文记录供人工改写；无自动转换/翻译 | 需本人授权真实 X 长文并人工适配 | 本人/宿主 |
| Z043 | L5 NOT_RUN | `x-assets` 可检索授权 X 短帖记录；无真实短帖/互动样本 | 本人授权样本后人工选题验证 | 本人/宿主 |
| Z044 | L2 PARTIAL | Bundle + `x-assets/manifest.json` 记录来源、SHA-256 与 `repo://` 引用；无真实跨端版本 | 真实跨端资产版本由本人验证 | 工程；真实层由本人 |
| Z045 | L5 NOT_RUN | 共享 Bundle/源引用 + Editorial Ops/X；无真实 X 记录 | 未核中文适配实际成品 | 本人/宿主 |
| Z046 | L2 PARTIAL / L5 NOT_RUN | `zhihu_ops x-topic` 从真实问题/已公开 URL 写便携候选（不自动路由 X；禁止照搬） | 无真实知乎题→X 原创案例 | 工程；真实层由本人 |
| Z047 | L2 PARTIAL | 评论建议输出 + 既有 `editorial_inbox.add/promote`（知乎账号）可记录脱敏观察 | 缺授权真实评论；X 侧消费未验证 | 工程；真实层由本人 |
| Z048 | L5 NOT_RUN | 共享 Bundle/源引用 + Editorial Ops/X；无真实 X 记录 | 未有一个真实双原生成品 | 本人/宿主 |
| Z049 | L2 PARTIAL | 共享 Bundle/源引用 + Editorial Ops/X；无真实 X 记录 | 源/指纹沿用；跨平台实际防重未验 | 工程；真实层由本人 |
| Z050 | L5 NOT_RUN | 共享 Bundle/源引用 + Editorial Ops/X；无真实 X 记录 | 未有真实学习改稿对照 | 本人/宿主 |
| Z051 | L2 PARTIAL | 图片权利/哈希/ALT 门沿用；`x-assets` 可索引授权 X 项目图片 | 未验真实 X 图片跨平台复用 | 工程；真实层由本人 |
| Z052 | L4 BLOCKED | graphic package / graphics rights and media bytes | 固定 Easel/真实生图授权或环境未核 | 本人/宿主 |
| Z053 | L2 PARTIAL | graphic package / graphics rights and media bytes | 沿用媒体权利与 AIGC 字段；无知乎实图 | 工程；真实层由本人 |
| Z054 | L4 NOT_RUN | graphic package / graphics rights and media bytes | 移动端/桌面及裁切均未验 | 本人/宿主 |
| Z055 | L3 PARTIAL | graphic package / graphics rights and media bytes | 合成可打开 HTML 文件；无真实编辑器证据 | 工程；真实层由本人 |
| Z056 | L2 PASS | `question_url`/`selection` 绑定 + `answer_opening` 允许 `## 直接回答` 小节或直接回答首段，拒绝背景/前言/“这是一个关于…”/空标题/非回答块；review 主题相关仅为启发式提示；验证：test 覆盖自然直答首段、旧标题可用、长背景/前言/空标题/非回答块拒绝；合成整链通过 | 真实回答内容与结构由本人审核 | 工程；真实层由本人 |
| Z057 | L2 PARTIAL | article 导出要求 title/summary/cover；`zhihu_review` 额外检查 topic/audience/content_value/core_thesis、结构、论据链接与适用边界；验证：test 覆盖完整文章通过、缺元数据/缺证据/结构弱/无论点/无边界被指出；平台编辑器元数据未验 | 本人或真实编辑器验证知乎平台元数据/标签/封面规则 | 本人/宿主 |
| Z058 | L2 PASS | zhihu_ops start/export → graphic_offline / native_body | 项目短观点规则/区分 TXT | 工程；真实层由本人 |
| Z059 | L4 NOT_RUN | zhihu_ops start/export → graphic_offline / native_body | 必须在原生看公式/表格/代码/图片/链接 | 本人/宿主 |
| Z060 | L1 PARTIAL | zhihu_ops start/export → graphic_offline / native_body | 区分官方证据、第三方及项目值；真实编辑器限制未知 | 工程；真实层由本人 |
| Z061 | L2 PARTIAL / L3 NEEDS_OWNER_ACTION | `preresearch`、具名 `copy_review`、`rights_gate`、`multichannel` 与 `zhihu_review` 启发式预审；仅客观结构项为 blocking，语义/重复/无依据类为 review_required，绝不自动判质量通过；验证：受控正反例覆盖答非所问/无依据/复述/文章缺论证边界；合理改写误判不阻断、关键词+链接空泛句漏判有测试；`content_quality_passed=false`、人工审核必需 | 本人完成真实初稿质量/事实/版权审查；启发式不能证明语义/真实性 | 工程；真实层由本人 |
| Z062 | L2 PARTIAL | `existing_answers` 摘要输入 + `REPETITION_SIGNAL`（词项包含度）为 review_required；引用/改写可能误判，同义改写可能漏判；人工审核最终判断；验证：重复已有摘要被标出且不自动阻断；改写加入增量不触发；非语义查重 | 自动语义查重未实现；真实对照由本人完成 | 工程；真实层由本人 |
| Z063 | L2 PASS（记录）/ L4 NEEDS_OWNER_ACTION | `zhihu_native.ai_assistance` 仅本地记录；`export` 明确 `creation_statement_local_only=true`、`platform_declaration=OWNER_MUST_SET_IN_EDITOR`；未知拒绝导出；验证：test 验证未知拒绝、导出保留本地声明标记且不冒充平台声明；未替本人声明 | 本人在知乎编辑器核对/设置实际 AI 辅助与创作声明 | 本人/宿主 |
| Z064 | L1 PARTIAL | runbook 引用创作者手册/科技创作者指南/致知计划规则，区分发布、AI 声明与收益/创作资格；导出 `account_eligibility=UNKNOWN`；验证：文档说明资格边界；无账号资格核查或回执；不把项目字段当平台资格 | 本人核对账号发布/收益/致知计划资格与最新规则；不得混淆 | 本人/宿主 |
| Z065 | L2 PASS | preresearch → copy_review → Bundle/handoff | 具名共享审批与内容/素材/模式指纹不脱钩 | 工程；真实层由本人 |
| Z066 | L3 PARTIAL | zhihu_ops start/export → graphic_offline / native_body | 本地合成包与本地预览已验，真实 3 形态未验 | 工程；真实层由本人 |
| Z067 | L2 PARTIAL / L4 BLOCKED | 上游文档固定官方 `POST /openapi/publish`（需 App Key/Secret 与账号授权）；本仓库未接入、未调用 | 官方 ACL/额度/费用未知；ZhihuSync 无许可证且只做本地校验 | 工程；真实层由本人 |
| Z068 | L2 PASS | zhihu_ops start/export → graphic_offline / native_body | 逐类型标官方远程草稿 UNSUPPORTED 和人工下一步 | 工程；真实层由本人 |
| Z069 | L2 PASS | zhihu_ops start/export → graphic_offline / native_body | 本路径无对外写，不会重试 | 工程；真实层由本人 |
| Z070 | L4 NEEDS_OWNER_ACTION | zhihu_ops start/export → graphic_offline / native_body | 须本人登记真实公开 URL 和版本 | 本人/宿主 |
| Z071 | L2 PARTIAL / L4 NEEDS_OWNER_ACTION | `zhihu_ops comment --text/--input [--answer-file 或 --slug]` 接受本人脱敏评论并匹配原回答上下文；`editorial_inbox` 手工记录；验证：test 覆盖单条/批量、原回答匹配/未匹配、纠错未核实、无发送与 SHA；无真实评论 | 真实评论尚无，需本人提供授权样本 | 本人/宿主 |
| Z072 | L2 PARTIAL | 确定性关键词 `signals/suggested_kind` + 原回答词项匹配 `context`（matched/unknown）；显式人工 `kind` 优先；不冒充语义分类；验证：test 覆盖问题/纠错/讨论/反馈/垃圾信号、上下文匹配与未匹配 unknown | 真实评论分类与上下文判断由本人确认 | 本人/宿主 |
| Z073 | L2 PARTIAL / L4 NOT_RUN | 对需回复文本生成 `reply_draft`：匹配原回答时引用对应段落并带 `<待本人…>` 占位；纠错 `verification_status=NOT_VERIFIED`；验证：test 验证追问引用原回答、纠错先核对、未匹配保持 unknown/占位、OBSERVE/SKIP 无草稿、outbound=false；无真实评论 | 真实评论需本人提供并修改草稿；不能自动声称已核实/已回复 | 本人/宿主 |
| Z074 | L2 PASS | zhihu_ops comment / Editorial inbox / lead 许可门 | 手工决策继续、观察、结束 | 工程；真实层由本人 |
| Z075 | L2 PASS | zhihu_ops comment / Editorial inbox / lead 许可门 | 只建议，不自动互动、不强制条数 | 工程；真实层由本人 |
| Z076 | L5 NOT_RUN | zhihu_ops comment / Editorial inbox / lead 许可门 | 没有真实知乎样本作需求发现 | 本人/宿主 |
| Z077 | L5 NOT_RUN | zhihu_ops comment / Editorial inbox / lead 许可门 | 没有真人兴趣/意向/付费样本 | 本人/宿主 |
| Z078 | L2 PARTIAL | zhihu_ops comment / Editorial inbox / lead 许可门 | 共享证据字段和拒绝浏览量归因，缺真实验证 | 工程；真实层由本人 |
| Z079 | L5 NOT_RUN | zhihu_ops comment / Editorial inbox / lead 许可门 | 现有获许可 lead 入口，未有真实 handoff | 本人/宿主 |
| Z080 | L2 PASS | zhihu_ops comment / Editorial inbox / lead 许可门 | 不营销、不发送、不增用户库 | 工程；真实层由本人 |
| Z081 | L4 NEEDS_OWNER_ACTION | platform_learning_loop / X 学习 / editorial_experiments | 未导入当前帐号数据 | 本人/宿主 |
| Z082 | L2 PARTIAL | runbook 明确阅读/赞同/评论/收藏/分享/关注列映射；未从真实账号核对口径 | 真实指标口径由本人确认后录入 | 工程；真实层由本人 |
| Z083 | L2 PASS | platform_learning_loop / X 学习 / editorial_experiments | 现有同龄观察窗口可复用，离线可运行 | 工程；真实层由本人 |
| Z084 | L5 NOT_RUN | platform_learning_loop / X 学习 / editorial_experiments | 主题、形式、投入、受众需真实观测 | 本人/宿主 |
| Z085 | L2 PASS | platform_learning_loop / X 学习 / editorial_experiments | 空值非 0，现有共享分析通过 | 工程；真实层由本人 |
| Z086 | L2 PASS（工程）/ L5 INSUFFICIENT_DATA | `platform_learning_loop.py review --days 7/14/30` 复用本地 CSV，窗口/缺失/重复/XOR 校验有正反例 | 无真实 T+7/14/30 数据，仍需本人积累 | 工程；真实层由本人 |
| Z087 | L5 INSUFFICIENT_DATA | platform_learning_loop / X 学习 / editorial_experiments | 没有可比较的实际观察 | 本人/宿主 |
| Z088 | L2 PARTIAL | platform_learning_loop / X 学习 / editorial_experiments | 共享单变量试验可用，知乎没有样本 | 工程；真实层由本人 |
| Z089 | L2 PARTIAL | platform_learning_loop / X 学习 / editorial_experiments | 沿用既有经验格式，缺本次真人案例 | 工程；真实层由本人 |
| Z090 | L5 NOT_RUN | platform_learning_loop / X 学习 / editorial_experiments | 没有新会话召回与改稿的前后对照 | 本人/宿主 |
| Z091 | L4 PARTIAL | AGENTS/CLAUDE / repo Skill；三宿主非交互新会话均读取知乎 Skill 与 5 个候选 | 交互 TUI/完整运营任务待本人补充 | 工程；真实层由本人 |
| Z092 | L2 PARTIAL | AGENTS/CLAUDE / repo Skill；三宿主读取了知乎 Skill | 未做同请求跨平台意图盲测 | 工程；真实层由本人 |
| Z093 | L4 NOT_RUN | AGENTS/CLAUDE / repo Skill / 宿主 | 无完整工具调用/上下文效率统计 | 本人/宿主 |
| Z094 | L4 PARTIAL | Claude Code 2.1.353、Codex 0.179.0、OpenCode 1.19.6 非交互新会话启动并 resume 同一 session 返回 `SESSION_RESUME_OK`；加载 Skill/候选成功；Codex 有环境警告 | 需交互式完整本地知乎项目启动/恢复；仅只读探测不够 L4 全通过 | 本人/宿主 |
| Z095 | L5 NOT_RUN | 宿主探测返回 usage/cost，但无真实知乎业务耗时/成本数据 | 不能以探测数字代替真实运营成本 | 本人/宿主 |
| Z096 | L2 PARTIAL | 共享授权、测试及证据矩阵 | 官方权限额度合约已书面核实，未启用接口 | 工程；真实层由本人 |
| Z097 | L2 PASS | 共享授权、测试及证据矩阵 | 只工作区存业务，测试不读密钥/登录态 | 工程；真实层由本人 |
| Z098 | L2 PASS | 共享授权、测试及证据矩阵 | 复用审批、媒体和恢复，不调用付费 | 工程；真实层由本人 |
| Z099 | L2 PARTIAL | `tests/test_zhihu_ops.py` 26 项、`test_hotspot_sources.py` 53 项、Editorial Ops bridge 与其他回归；前轮 dev_check/CI 通过；2026-12-20 新鲜真实 TrendRadar 入口、2 候选、Editorial Ops added=2、discover OBSERVE、start exit4 实测；#285 冲突解决 dev_check 11/11；同头 PR #353 Checks 以最终 head 为准；真实平台 0/15 | 真实平台证据由本人积累；CI 不等于 L4 | 工程；真实层由本人 |
| Z100 | L2 PASS | 独立报告逐项记录固定 SHA、结果、证据、层级、状态与责任方，区分工程与真实平台 | 真实证据仍需本人完成，不降低标准 | 本人/宿主 |

## S01–S30

| 场景 | 深度/状态 | 当前结果 |
|---|---|---|
| S01 | L4 BLOCKED | 三宿主未实际运行；静态 Skill 与 CLI 可见。 |
| S02 | L3 PARTIAL / L4 BLOCKED | 现有 TrendRadar 入口 2026-12-20 成功采集新鲜库（20 知乎问题行、20 唯一 URL），`zhihu_ops` 过滤得 2 条真实 OBSERVE（18 无账号词拒绝）；`zhihu-hot` 仍 HTTP 500；旧库 stale 全拒绝；无 Owner 选题。 |
| S03 | L4 BLOCKED | 仅列表源本地过滤，非站内搜索；官方搜索无权限/额度；公开网页检索及 TrendRadar 清单过滤不是仓库搜索实现。 |
| S04 | L2 PASS | 合成候选正反例、去重、三态通过；5 个公开候选经 discover 均 OBSERVE，未伪造 ANSWER。 |
| S05 | L2 PARTIAL | 支持既有回答对照；5 个公开候选仅有公开搜索/二手摘要，直接页 HTTP 403；2 条新鲜真实 TrendRadar 候选无已有回答数据，F 事实未核实、G 个人健康信息不从传闻推断；真实竞争分析待本人。 |
| S06 | L2 PASS | 高风险、缺证据、跨问题和污染输入被阻止。 |
| S07 | L3 NEEDS_OWNER_ACTION | 已有图文研究/证据门；7 个候选已比较，推荐 A 并整理可查证据/大纲，真实题与本人经历待确认/签署。 |
| S08 | L3 NEEDS_OWNER_ACTION | 合成选题到正式本地交接通过；5 个公开候选及 2 条新鲜真实 TrendRadar 候选均 OBSERVE、缺本人经历/研究，未形成正式稿；真实热点候选交接仅到 Editorial Ops 观察（added=2），未建正式图文项目。 |
| S09 | L3 NOT_RUN | 本地合成文章可测，未做真实原生稿。 |
| S10 | L3 NOT_RUN | 本地合成想法可测，未做真实原生成品。 |
| S11 | L5 NOT_RUN（工程索引可用） | `x-assets`/`x-topic` 路径可运行；无授权 X 短帖真实样本。 |
| S12 | L5 NOT_RUN（工程索引可用） | `x-import` 可引用授权 X 长文；无真实样本与人工适配。 |
| S13 | L4 NOT_RUN | 无真实 X 原料跨平台样本。 |
| S14 | L5 NOT_RUN | 同一研究的双原生成品未验。 |
| S15 | L5 NOT_RUN | 未做实际知乎真实题反哺 X。 |
| S16 | L2 PARTIAL | 共享复制审查、权利门、平台审计 + `zhihu_review` 受控正反例（提示类不阻断；误判/漏判有测试；不自动判质量通过）；真实稿待人工审核。 |
| S17 | L3 PARTIAL | 本地证据文件生成；原生编辑器与真实稿未验。 |
| S18 | L2 PASS | 正文、claim ledger/来源快照变动使旧审批失效；无外部网页自动监控。 |
| S19 | L4 NEEDS_OWNER_ACTION | 仅人工编辑器路线，未获授权/未实际打开账户草稿。 |
| S20 | L4 NEEDS_OWNER_ACTION | 真人公开发布与可访问 URL 尚无。 |
| S21 | L4 NEEDS_OWNER_ACTION | 未读取本人真实创作评论。 |
| S22 | L2 PARTIAL / L4 NOT_RUN | `comment` 可绑定原回答上下文给占位建议，纠错保持 NOT_VERIFIED；无真人评论验证。 |
| S23 | L5 NOT_RUN | 共享收件箱存在，未有知乎真实样本。 |
| S24 | L4 NEEDS_OWNER_ACTION | 本地 CSV 字段与 `review` 工程可用；无真实账号指标。 |
| S25 | L5 INSUFFICIENT_DATA | 无真实时窗样本。 |
| S26 | L5 NOT_RUN | 无真实跨会话影响证据。 |
| S27 | L2 PARTIAL | 不调用任何付费接口；官方权限/额度耗尽实际未测。 |
| S28 | L2 PASS | 项目重复进入复用；冲突和旧审批拒绝；无网络写入和自动重试。 |
| S29 | L4 PARTIAL | 三宿主非交互新会话读取 Skill/候选并同 session resume 返回 `SESSION_RESUME_OK`；未做交互式完整项目起稿/恢复。 |
| S30 | L2 PARTIAL | 本轮定向知乎/热点/路由/图文/编辑/账号回归（26/53/72/10/21/16/23）通过；最终 CI 查同一 SHA。 |

## 真实 15 格：0/15

| 维度 | 回答 | 文章 | 想法 |
|---|---|---|---|
| 原创质量 | NEEDS_OWNER_ACTION | NOT_RUN | NOT_RUN |
| 素材格式 | NOT_RUN | NOT_RUN | NOT_RUN |
| 本地成品（真实内容） | NOT_RUN | NOT_RUN | NOT_RUN |
| 真实平台交付 | NEEDS_OWNER_ACTION | NEEDS_OWNER_ACTION | NEEDS_OWNER_ACTION |
| 真人审核及发布 | NEEDS_OWNER_ACTION | NEEDS_OWNER_ACTION | NEEDS_OWNER_ACTION |

真人补录每格：内容版本与指纹、同一候选 SHA、采证时间、授权状态、真实 URL 或本地原生预览（可适用时）、审核/责任方。账号、费用、未取得的真实指标留 UNKNOWN；缺实际运营反馈维持 L5 未完成。没有账号令牌、截图或出站数据提交 Git。
