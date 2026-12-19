# 知乎运营 V1.0：剩余工作 Spec

> 状态：非 OK；本文件是后续工作清单，不是完成证明。核对日期：2026-12-20。

## 2026-12-20 后续：七候选比较与首题推荐（无代码改动；代码候选 `9641d5e2`）

- 状态刷新：PR #353 远端 head `a245ed5b7f5f9666e2e97aed5994aa2fdbbe8808`（本轮只在其上补文档）；代码候选仍 `9641d5e21fda404a1bad7dfed2bcb2292fc832ca`；`main` `1d1d78de`、#285 `0f9da7ac` CLEAN、#286 `1d3479e8` UNSTABLE 沿用前节。未改代码、未重跑已验证的 TrendRadar 采集/三宿主只读/专项回归；未推 main、未合并 PR，主工作区未提交修改/stash/其他 worktree 未触碰。
- **七候选比较**：将既有 5 个公开候选（A–E）与 2026-12-20 新鲜 TrendRadar 2 条真实候选（F、G）按账号定位、读者需求、证据可获得性、原创增量、时效/风险对照，详见 ignored `projects/_local/zhihu-research-20261220/research-notes.md`（未提交）：
  - A《Codex可以100%正式接管所有编程工作了吗？》：定位最匹配、一手公开资料可查、切口清晰，仍需 Owner 真实 Codex/Agent 经历补原创增量。
  - B 依赖本人大量日常记录且易清单化；C/D 分别为 Agent 工程/评测与 RAG 的技术备选，需本人真实实验数据；E 与 C 重叠。
  - F《如何看待诺奖得主 David Baker 用 AI 自查实验室论文，结果发现 4 篇有问题的论文？》：真实热点候选，但启发式仅匹配 “AI”（`audience_value=0`、`evidence_availability=3.0`、`originality_potential=2.0`、总分 3.65），一手来源未定位（2026-12-19T17:52Z 公开搜索无结果/额度错误），事实与已有回答 **unknown**；账号领域匹配弱，不作首题。
  - G《网传「本质哥」张林患双相情感障碍，真实情况如何？AI 行业极速内卷，会给从业者带来怎样的心理压力？》：真实热点候选，但含具名个人健康“网传”信息；不推断诊断、不重复为事实；隐私/伦理/平台风险高且账号无相关专业定位，不作首题。
- **推荐**：仍推荐 **A**（`https://www.zhihu.com/question/1999136031413384196`）。可查证据：OpenAI《Harness engineering》(2026-02-11，约 100 万行/1500 PR、0 行人工代码，但明确仓库特定/长期架构未知/不保证推广，且 Humans steer. Agents execute.)、OpenAI《Introducing Codex》(2025-05-16，研究预览、需人工审查所有生成代码、部分内容过时)、Anthropic《Building effective agents》(2024-12-19，workflow 与 agent 边界、成本与错误累积)；六段回答大纲与各来源限制见上述研究笔记。限制：A 的问题页与同题回答 `.../answer/2017030752542400599` 直接打开仍为 HTTP 403，只有 Owner Spec 摘要“框架优化的成功与失败”，回答正文/票数/完整回答列表/当前补充 **unknown**；`owner_contribution` 留空、`risk=unknown`。
- **分类边界**：
  - **已验证的真实热点候选交接**：2026-12-20 新鲜 TrendRadar 库 → `zhihu_ops hotspots` 2 条真实 `OBSERVE` → Editorial Ops `added=2`（仅观察线索；未生成正式图文项目/成品，`start --select` 被拒）。
  - **尚未完成的真实内容与平台验收**：首个真实回答/文章/想法、真实评论、T+7/14/30 指标、真实 X 资产与跨平台案例、三宿主交互式完整项目起稿/恢复、真实平台发布；真实 15 格仍 **0/15**。
  - **仍需处理的工程或权限问题**：官方知乎热榜/搜索/已有回答 API 及账号 ACL/额度/费用；外部事实自动监测（当前仅本地快照 `pin/recheck`）；语义级内容/评论审查与查重（启发式仅作提示）；三宿主交互式完整流程与环境警告；`zhihu-hot` 仍 HTTP 500。
- **下一步仅需 Owner**：亲自打开 A（或改选 B–G/自己的问题）的知乎页面，核实当前问题补充、完整回答与竞争；确认选题、本人真实经历/原创判断 `owner_contribution`、可公开范围、`owner_fit`、证据链接和 `risk=low`。确认后 Agent 才运行 `discover`、按现有门创建本地回答项目并准备 `claims`/预研究材料；**正式母稿前等待本人具名签署预研究**。不代签、不登录、不付费、不投递、不发布。

## 2026-12-20 后续：PR #285 冲突处理、TrendRadar 新鲜实测与真实候选转接

- 状态刷新：`main` 开始 `16b7385970d4c4a2f95aecbcf577b4627ebaed8e`，并发推进至 `1d1d78def970f4dc62b6d1c6e6362f7e3d8bde7e`（#356，文档/治理同步；main CI 50511190476 success）；#286 `1d3479e8`（OPEN/Draft，base #285 分支，`MERGEABLE/UNSTABLE`）；#353 代码候选 `9641d5e2`（后续文档提交见 PR final head）；#353 OPEN/Draft，未合并。主工作区未提交修改/`AGENTS.md` 并发修改/stash/其他 worktree 未触碰。
- **#285 冲突处理**：独立 worktree `D:\Temp\AI-Agents\claude\pr285-audit-20261220` 核查原 `736b9e4f` 对 main 的 `DIRTY/CONFLICTING`，仅 `config/governance/branch-registry.json`、`docs/CURRENT-STATE.md`、`docs/CURRENT-STATE.zh-CN.md` 三份治理/日期文档冲突，无代码/测试冲突。保留 main 最新治理快照/登记与 #285 条目后，第二次并入 main #356 并推送 `0f9da7ac079b7bc68facfca61fb17343ea93ba30` 到 #285 分支；worktree `dev_check.py` 11/11 PASS；#285 同头 CI 50511893858/50511889267 全绿、`MERGEABLE/CLEAN`。merge-tree 已验证 #285→#286、#286→#353 无冲突；未推 main、未合并 PR。
- **新鲜 TrendRadar 数据（现有入口）**：2026-12-19T16:37:52Z–16:41:46Z 运行 `python scripts/router_schedule.py run --home <隔离状态> --trendradar-home <固定 runtime> --account x-superplay-1024 --crawl-timeout 240 --interval-hours 24 --json`，exit 0；crawl exit 0、83.9s；写 `output/news/2026-12-20.db`（254 行、254 有 URL；20 条 `platform_id=zhihu`、20 唯一问题 URL、20 唯一标题；`created_at=2026-12-20 00:39:09` UTC+8 / `2026-12-19T16:39:09Z`；`stale=false`）与 `output/rss/2026-12-20.db`。无需登录/付费/消息；通知与 AI 关闭；未安装新抓取器。
- **验证与转接**：`zhihu_ops hotspots --collect --limit 30 --timeout 8 --trendradar-db 2026-12-20.db`（16:42Z 左右）：`zhihu-hot` 仍 HTTP 500；`trendradar-sqlite` 过滤得 20 条知乎行、`NO_ACCOUNT_TERM` 拒绝 18 条、保留 2 条真实 `OBSERVE` 候选且 `hotspot_candidates`/observations 均 2 条、来源/抓取/收集时间完整。真实候选：`question/2117572483922633444`（David Baker AI 自查论文）与 `question/2117276225890807907`（AI 行业心理压力）；`discover` 缺 `existing_answers/evidence_urls/unanswered/owner_contribution/reader_need`、`risk=unknown`；`start --select` exit 4 `this observed question is not ready to answer` 且未创建项目。真实输出经 Editorial Ops `import-hotspots` `added=2`（仅观察，`plan` 0 variants）；**未交接成正式图文项目或成品**。旧 `2026-11-11.db` stale 拒绝逻辑仍保留，前轮测试（26/53/72/10/21/16/23）不重跑。
- 三宿主只读启动/恢复证据保留不重跑（仍 `L4 PARTIAL`）；五公开候选/大纲保留，推荐 A 仍待 Owner 确认。完整真实回答/文章/想法、评论、指标、X 资产、三宿主完整项目与平台发布仍缺；真实 15 格 **0/15**，非 OK。
- 下一步：Owner 从 A–E 或 2 条新鲜真实候选/自己的问题中选题，核实当前完整回答并补真实经历、证据、`risk=low`/公开范围；确认后才建项目/签研究/审稿/发布。是否持续运行现有 TrendRadar 入口或采用官方数据接口由本人决定并授权；不把清单过滤称站内搜索，不把历史库当当前热榜。

## TrendRadar 链路核查、最小修复与 Editorial Ops 桥：候选 9641d5e2

- 2026-12-19 本轮刷新：开始核对时 `main` `f633d16bc5d03b873ec28db7f047eeffa1033ac9`；收尾时并发推进到 `16b7385970d4c4a2f95aecbcf577b4627ebaed8e`（#282，#285 `mergeStateStatus=DIRTY`）；#285 head `736b9e4f`（OPEN/Draft，base `main`）；#286 `1d3479e8`（OPEN/Draft，base #285 分支）；#353 上轮 head `036a366d`（OPEN/Draft，base `feat/zhihu-native-operations-v1` 即 #286 分支；同头 CI 50500814117 成功）。本轮代码候选 `9641d5e21fda404a1bad7dfed2bcb2292fc832ca`（含 `9dc3d71c` TrendRadar 修复；详见独立报告与 PR #353 final head Checks）。主工作区其他进程对 `AGENTS.md` 的修改、未提交 `draft.py`/测试、stash、其他 worktree 均未触碰。
- TrendRadar 实际状态（只读主工作区）：固定 `.runtime/trendradar/v6.11.0`（tag v6.11.0 / commit `ceabb027fe9bbdafec59dbbfa12cb46c2ba256ce`）；`config.yaml` schedule.enabled=false、平台含 zhihu、通知/AI 关闭；最新 `output/news/2026-11-11.db` 352 行（全部有 URL），`created_at` 最大 `2026-11-11 14:08:03`（UTC+8，即 06:08:03Z），`platform_id=zhihu` 25 行且 URL 为 `www.zhihu.com/question/...`；最新 RSS 同为 2026-11-11；库已超过 24h stale。主工作区 `router.db` 14 个 HOTSPOT_DISCOVERY 仅到 CANDIDATES_READY，无热点审批；最后成功 receipt 2026-11-11T06:10:03Z（28/38 候选），`router_schedule status` 报 missed 约 919.9h；Windows 任务 `ContentOps-Router-Observe` 不存在。真实视频/图文成品均无。
- 已证实缺口与最小修复：原 pilot allowlist 只有 `zhihu-hot`，`zhihu_ops hotspots` 未传 TrendRadar DB；且 `TrendRadarSqliteAdapter` 按全平台截前 N 行，limit 30/80 实测 0 条知乎行。现已复用同一适配器/入口：pilot allowlist 加 `trendradar-sqlite`；适配器增加可选 `platforms` 过滤并在 SQL 层先过滤后 limit；`hotspot_route.collect` 透传 `trendradar_platforms`；`zhihu_ops hotspots --trendradar-db` 显式传入路径（仅 Zhihu 平台读取）。未新增抓取器或服务。
- 真实只读验证：`hotspots --collect --limit 30 --timeout 6 --trendradar-db <主工作区 2026-11-11.db>` → `zhihu-hot` HTTP 500；`trendradar-sqlite` 读到 25 条知乎行、`stale=true`；共享路由以 `STALE_SOURCE` 拒绝 25 条、`observations=[]`、`source_state=NOT_RUN`。缺失库 → `SOURCE_UNAVAILABLE_STATE`；非知乎平台行被过滤；知乎非问题 URL → `skipped.not_question_url`；当前没有新鲜真实热榜候选。新输出含 `hotspot_candidates`，`editorial_ops.import_hotspots` 兼容该 dict 输出并导入 Editorial Ops 观察；临时新鲜库实测 added=1（非真实数据）。`test_zhihu_ops.py` 26/26、`test_hotspot_sources.py` 53/53、`test_content_router.py` 72/72、`test_graphic_project.py` 10/10、`test_graphic_workflow.py` 21/21、`test_editorial_ops.py` 16/16、`test_account_discovery.py` 23/23 通过。
- 路径区分：`TrendRadarSqliteAdapter → hotspot_route → CANDIDATES_READY / Editorial Ops 候选导入` 已实现并可离线复用；`zhihu_ops.start` 仍需本人真实观察/选择/证据，不会自动生成正式图文；X 视频路由代码存在且历史只到候选，未有真实 TrendRadar 视频/图文成品。官方平台/ZhihuSync 证据沿用固定记录、未接入或调用；changedetection.io（Apache-2.0，维护中）仅评估未接入，提醒不等于事实核验。
- 三宿主：Claude Code 2.1.353、Codex 0.179.0、OpenCode 1.19.6 均实测非交互新会话读取知乎 Skill/5 候选并同 session resume 返回 `SESSION_RESUME_OK`；仅 `L4 PARTIAL`，交互式 TUI/完整本地知乎项目起停未测；Codex 有模型刷新/其他技能扫描/MCP 警告。启发式审查仍只作提示（无真实草稿/评论案例）。
- 下一步：Owner 选定 A–E 或自己的真实问题并核实页面/完整回答、补 `owner_contribution`/公开范围/`risk=low`；提供新鲜合法数据或授权官方接口（当前公开 `zhihu-hot` 500、TrendRadar 过期）；确认后 Agent 再建回答项目、填 claim/预研究/大纲，本人签研究并审核发布。真实平台验收仍 **0/15**。

## 候选比较与首题推荐：候选 b8e49dd9（无代码改动）

- 2026-12-19 后续刷新：`main` `f633d16bc5d03b873ec28db7f047eeffa1033ac9`；#285 `736b9e4f`（OPEN/Draft，base `main`）；#286 `1d3479e8`（OPEN/Draft，base #285 分支）；#353 head `b290fe19d29b45789ce5e1bf8edee31f10ee139e`（OPEN/Draft，base #286 分支；[同头 CI 50485961456](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50485961456) 三项成功）；代码候选仍 `b8e49dd947ff9083b60374dccb2eb1685aeca1ee`。主工作区未提交修改、stash、其他 worktree 未改动。
- 基于既有公开研究比较 5 个候选并**推荐 A《Codex可以100%正式接管所有编程工作了吗？》**（`https://www.zhihu.com/question/1999136031413384196`）：主题最贴合账号 AI 工具提效/技术科普定位与 AI 应用开发者受众，可用“100% 代码生成 ≠ 100% 工作接管”的清晰切口，有一手公开来源与可复用工作流/Agent 边界资料，便于 Owner 用真实协作经历补足；D（RAG）/C（Agent 核心）可作技术备选，B 依赖本人大量日常记录，E 与 C 相近且公开回答较早。详见 ignored `projects/_local/zhihu-research-20261219/research-notes.md`。公开搜索/转载不冒称仓库站内搜索或真实热榜。
- 可访问性：A 的问题页与同答页本轮仍 **HTTP 403**；回答正文、票数、完整回答列表与问题当前补充均 **unknown**（只有 Owner Spec“讨论框架优化的成功与失败”摘要）。OpenAI《Harness engineering》（2026-02-11）与《Introducing Codex》（2025-05-16）成功打开核对；RAGAS（arXiv:2309.15217）成功打开；其余来源沿用前轮核对。读者需求/未解缺口仍是 Agent 建议，待本人确认。
- 复核运行：`tests/test_zhihu_ops.py` 25/25、`tests/test_platform_learning_loop.py` 18/18；5 个候选 `discover` 仍全部 `OBSERVE`（缺 `owner_contribution`、理由含 `risk=low`）。未证实新的原需求工程缺陷，本轮无代码修复；未签研究、未写正式稿、未登录/付费/投递/发布。真实平台 15 格仍 **0/15**。
- 下一步仅需 Owner：亲自打开知乎核实 A（或改选他题）的当前页面与完整回答；确认选题、真实经历/`owner_contribution`、可公开范围与 `risk=low`。确认后 Agent 再按现有门与本人具名预研究推进。

## 独立复核与公开候选研究：候选 b8e49dd9

- 2026-12-19 本轮刷新：`main` `f633d16bc5d03b873ec28db7f047eeffa1033ac9`（不含知乎能力）；#285 `736b9e4fba068195152b3c6e7ede458587c66908`（OPEN/Draft，base `main`）；#286 `1d3479e82766ce62c3407035427738eb0f66c417`（OPEN/Draft，base `fix/graphic-v2-seven-platforms` 即 #285 分支）；#353 上轮 head `08780f78`（OPEN/Draft，base `feat/zhihu-native-operations-v1` 即 #286 分支，同头 CI 50482621233 成功）；本轮代码候选 `b8e49dd947ff9083b60374dccb2eb1685aeca1ee`，其上文档/报告提交不改代码。主工作区未提交修改、stash 与其他 worktree 未改动；Owner 在 19:48 更新的 Spec 已同步进本文件顶部原有段落并保留。
- 本轮修复的已证实范围内缺口：既有 `ORIGINS` 无法准确区分“操作者/Agent 根据公开搜索结果人工整理的候选摘要”，新增 `public_search_result` 来源标记（仅本地 `discover` 元数据，不新增搜索/抓取代码）。同步 `docs/ZHIHU-NATIVE-OPS.md` 与 Skill，新增 `test_public_search_result_is_an_operator_supplied_provenance`；`tests/test_zhihu_ops.py` 25/25 通过。公开搜索不是仓库站内搜索或真实热榜，不代表平台授权，不绕过 403。
- 真实来源核对：2026-12-19T11:58:57Z 再次只读实跑 `python scripts/zhihu_ops.py hotspots --collect --limit 5`，允许公共列表源 `zhihu-hot` 仍 HTTP 500（3 次尝试）→ `SOURCE_UNAVAILABLE`/`NOT_RUN`、0 条观察；无官方搜索/已有回答读取适配器与账号 ACL/额度。Agent 在仓库外用公开搜索与转载页完成 5 个候选研究（Owner 已列的 Codex 100% 接管编程、日常 AI 工具提效；Agent 补充的 Agent 核心是否 Prompt、如何提升 RAG、Agent 是否 Prompt 堆叠），记录来源、链接、时间与限制；直接知乎页面均返回 HTTP 403，只有搜索/二手摘要，前两个 Owner 候选的既有回答正文未独立核对。研究笔记/候选 JSON 在 ignored `projects/_local/zhihu-research-20261219/`。
- 5 个候选经 `discover` 全部为 `OBSERVE`：均缺本人 `owner_contribution` 且 `risk=unknown`（理由含 `risk=low`）；未伪造 `ANSWER`、未签研究、未写正式稿。每个候选的公开证据链接与回答提纲已准备；Owner 需核实当前页面与完整回答、确认选题/真实经历/公开范围/风险后方可起项目。
- 工程能力核对：回答/文章/想法三形态仍为合成测试覆盖（直答、文章元数据/结构/边界、pin 轻量规则、claims/preresearch/copy_review/export/本地预览）；审查为启发式，不能证明语义、事实、原创或版权；评论为建议不发送；X 资产索引/冻结导入/反向候选无真实资产；7/14/30 复盘无真实数据 → `INSUFFICIENT_DATA`；三宿主新会话未运行 → BLOCKED；`pin/recheck` 仅本地快照（`network_used=false`、`auto_monitor=false`），外部网页无自动监控（Z035 L2 PARTIAL）。
- 已验证测试：`test_zhihu_ops.py` 25/25、`test_platform_learning_loop.py` 18/18、`test_copy_review_integrity.py` 26/26、`test_precopy_research.py` 25/25、`test_graphic_project.py` 10/10、`test_graphic_workflow.py` 21/21；其余与 dev_check/CI 见[最新独立报告](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/fix/296-zhihu-audit-gaps/docs/ZHIHU-V1-INDEPENDENT-AUDIT-2026-12-19.md)。真实平台证据仍 **0/15**；不以工程测试或公开搜索候选代替真实验收。
- 下一步：Owner 从候选 A–E 或自己的问题中确认一题，核实当前回答并补充真实经历；Agent 再运行 `discover`、建回答项目、准备 claim/研究/大纲，最后由本人签署研究、填写 claim evidence、审核并完成平台登录/发布。工程缺口（官方 API/ACL、外部自动监控、语义级内容与评论理解）与本轮补齐度保持如实标注，不因缺真实数据扩建系统。

## 公开搜索补充：候选问题可人工发现

- 已核实 PR #353 head `08780f789aa630a4ff29862ed8d9560776f6a679` 为 OPEN / Draft，[同头 CI](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50482621233) 三项成功。用户报告的本地回归本次未重跑。
- 既有 `zhihu-hot` 来源 HTTP 500 不能推出所有真实选题发现路径均不可用。本次通过公开搜索结果找到了知乎候选及已有回答，不代表该仓库已接入站内搜索或真实热榜。候选：
  - [Codex可以100%正式接管所有编程工作了吗？](https://www.zhihu.com/question/1999136031413384196)：[已有回答](https://www.zhihu.com/question/1999136031413384196/answer/2017030752542400599)讨论框架优化的成功与失败；可考虑从需求、人工验证和责任边界切入，实际原创增量待 Owner 确认。
  - [你日常生活中都在用哪些 AI 工具提升效率？](https://www.zhihu.com/question/2038938447092638635)：[已有回答](https://www.zhihu.com/question/2038938447092638635/answer/2041198303048683746)讲述特定教学流程中的工具；可考虑以可复核的具体工作流和限制为切入，实际经历待 Owner 确认。
- 来源是第三方搜索索引提供的公开网页内容，获取时间为本次检索；可能有缓存或时效性问题，未核实问题当前开放状态、全部回答及竞争情况。均为观察候选，不能标为 ANSWER、真实运营验收通过或本人已选择；先核实最新页面，研究和大纲可由 Agent 准备，Owner 确认选题与真实经历，正式文案前仍须具名签署预研究。

## 最新复核：候选 93faaf6b

- PR #353 为 OPEN / Draft，head `93faaf6b054abce8d7906668432f16d9e9ab5e43`，base 为 `feat/zhihu-native-operations-v1`；[同头 CI](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50480288195) 三项成功；远端 main 为 `f633d16bc5d03b873ec28db7f047eeffa1033ac9`。#285 核实为 OPEN / Draft；#286 状态查询超时，不能据此断言其当前状态。
- 本次在固定 head 的现有干净 worktree 定向运行 `python tests/test_zhihu_ops.py`（23/23）和 `python tests/test_platform_learning_loop.py`（18/18），均退出 0。其余回归和 dev_check 沿用候选独立报告，不冒称本次复跑。
- 静态核查 `zhihu_review.py`：存在回答/文章启发式检查、阻断和人工审核标记；词项重合、链接和标记检查不证明语义相关、证据真实或原创质量。真实来源发现、选题、原生成品、平台编辑和三宿主行为按[最新独立报告](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/93faaf6b054abce8d7906668432f16d9e9ab5e43/docs/ZHIHU-V1-INDEPENDENT-AUDIT-2026-12-19.md)逐项保留未完成状态；报告称真实平台 0/15，本次未发现新的真实验收证据。
- 下一步先依据真实问题和实际运行复核启发式的适用性与误判，发现缺陷才进行最小修复；合法来源不可用时保留人工路径，不将新增自动化或人工责任无条件视为已满足所有 Z 项。历史条目描述对应当时快照，不能覆盖本次状态。

## 知乎原生创作核查：2026-12-19

依据[知乎创作者手册](https://www.zhihu.com/knowledge-plan/manual)和[知乎科技创作者指南](https://event.zhihu.com/tech-creator-guide/)，本项目的运营重点应是：围绕真实问题提供有用、有观点、有依据的回答；将适合系统论述的主题组织成文章；通过评论纠错、补充与追问发现需求。想法是轻量表达。具体效果及最佳配比须通过真实运营验证，不能承诺流量或转化。此定位不改变两条生产线及原始 Z/S 范围。

以下是对 `f38dcdeba1dbb2cee4b29a711eaa79b8a2c8a4a5` 静态检查与既有独立报告的发现，不是新的验收标准，也不等于所有问题已做运行复现：

1. **问题选择与已有回答分析（Z021–Z030、Z062；S02–S06）**：`zhihu.candidates` 只在标题做关键词匹配，并要求人工填写同题回答摘要、未解决点和作者贡献；代码检查字段存在，不验证摘要事实或分析回答质量、竞争、用户意图和原创增量。低热度、长效需求和专业适配须结合实际内容作人工可审查判断，关键词只是提示，不应冒充完整筛选。真实搜索和热榜来源目前不可靠或未接入；使用合法手工或可核实授权来源，失败如实记录。
2. **回答与文章创作质量（Z032–Z040、Z056–Z062；S07–S10）**：`start`/`resume`/`export` 与预研究、人工审核、claim/媒体门及三种本地形式存在；回答的固定标题检查及文章标题、摘要、封面字段只能证明格式，不能证明答中问题、证据支持、解释深度、原创经验或完整论证。真实回答和真实文章均尚未完成，当前不能称内容制作已经完善。按现有 Skill 和研究门补充可实际操作的回答、文章研究与质量审查指引；先用受控正反例验证审查确能指出答非所问、无依据、复述和文章论证不足，避免只新增打分表。核对固定 `## 直接回答` 强制格式是否不必要地限制自然表达；保留直答及安全门，任何变更须有针对性测试。
3. **评论（Z071–Z075；S21–S23）**：`comment_signals` 用关键词及固定模板产生建议，需人工确认；不能视为已理解上下文或形成有实质增量的回复。基于用户授权评论、原回答及可核证据进行人工可审的语境判断，纠错先核实，无法判断时保留 unknown；不自动发送、不批量制造互动。只在实际任务证明不足时修改现有入口。
4. **证据与文档一致性（Z031–Z035、Z100）**：报告 Z012 仍称 SourceArtifact/ClaimLedger 未接入，而 Z031 和其他段落称本轮已接入，存在自相矛盾；需要在固定候选上实查调用链和定向测试后修订，不凭某一处自报判定。Z035 的外部事实变化不会主动触发检查；现有指纹只能覆盖本地材料变化，不能直接判整项完成。先核对原要求并设计低成本、可验证的重查触发方式，不声称具备自动监控。
5. **资格区分（Z063–Z064）**：[知乎致知计划规则](https://www.zhihu.com/parker/campaign/1787133401637089281?t=1731297901462)列出该计划的具体资格和内容要求，包括 AI 创作及 AI 辅助内容限制；这不是平台全部发布资格，规则可能变化，账号资格需本人核实。不能把项目声明字段等同实际平台声明或收益资格。

下一轮优先：先在固定 head 验证上述已发现问题与已有工作，补齐知乎原生研究/创作和人工审查所需的最小机制；再以 Owner 选定的真实问题做研究和回答、按独立主题做文章。预研究签署之前可准备选题、证据与大纲，正式母稿、审核和发布遵循现有门。真实证据、宿主验证和运营数据仍单列，无法以合成测试代替。

## 2026-12-19 后续交付更新

- 本次只读核实 PR #353 仍为 OPEN / Draft，base 为 `feat/zhihu-native-operations-v1`，最新 head `f38dcdeba1dbb2cee4b29a711eaa79b8a2c8a4a5`；[同头 CI](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50477844174) 的 Ubuntu、Windows、Repo policy 均成功。远端 main 仍为 `f633d16bc5d03b873ec28db7f047eeffa1033ac9`。
- 更新后的[独立验收报告](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/f38dcdeba1dbb2cee4b29a711eaa79b8a2c8a4a5/docs/ZHIHU-V1-INDEPENDENT-AUDIT-2026-12-19.md) 报告代码候选 `2e0b4af3cb6960dfcd417d27a7853334b3c844b5` 实现了热点导入、X 资产溯源、claim evidence、评论建议和周期复盘等补充；真实来源抓取曾 HTTP 500，真实平台验收 0/15。上述实现和本地测试是报告所述，本次未独立重跑，不据此宣布全部工程要求通过。
- 下一步优先依据现有证据准备首个真实回答。本人需选择问题并确认可公开的经验与资料；具名研究和文案审核、登录及发布依各自授权门执行。其他工程事项以更新后的逐项报告和真实使用中确认的缺陷为依据，不按旧版清单重新开发。

## 基线与证据

- 唯一需求基线是 Owner 提供的《知乎自媒体运营体系：完整需求与验收标准 V1.0》，包含 Z001–Z100、S01–S30、15 个真实平台验收格及 L1–L5。不得用本摘要替代原文或降低标准。
- [独立验收报告](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/fix/296-zhihu-audit-gaps/docs/ZHIHU-V1-INDEPENDENT-AUDIT-2026-12-19.md) 是逐项证据和状态的现有入口；后续工作先核对其结论和实际代码，不重做已证实工作。
- 用户提供的审计快照：main `f633d16bc5d03b873ec28db7f047eeffa1033ac9`；候选 #286 `1d3479e82766ce62c3407035427738eb0f66c417`，依赖 #285 `736b9e4fba068195152b3c6e7ede458587c66908`。均须在下一次实施前刷新。
- 本次核实 #353 为 OPEN / Draft，base 为 #286 分支，head `42e2f2982576f17fdfb817fcb9d6ba57c44553ff`；[同 SHA CI](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50474337466) 的 Ubuntu、Windows、Repo policy 均成功。这不证明真实平台验收通过，也不代表已合并。
- 用户反馈的本地测试和历史运行结果以独立报告及原始回执为准，本次未重跑。用户反馈真实平台验收为 0/15；新证据出现前维持该状态。

## 范围和原则

知乎属于现有图文生产线，视频与图文仍是两条生产主线。复用现有研究、账号、素材、审核、打包、发布登记和学习机制；不创建独立工作流、数据库或审批系统，不重写 X。安全、权利、签署和人工发布门禁在相关功能启用时同时生效。先验代码与实际调用链，再决定是否需要最小修复；已有充分证据的事项不重复整改。

## 执行顺序和验收

1. **固定候选与已有修复。** 刷新 main、#285、#286、#353 的 head、base、合并与 CI；保护其他工作、stash、worktree 和私有数据。检查 #353 的 answer/pin 规划及 `--image-channel` 修复是否仍适用于新候选，运行相关测试；不把未合并候选写成 main 能力。对应 Z015、Z099–Z100、S30。
2. **优先打通真实回答。** 选题由 Owner 选择；基于真实问题、本人可公开经历和可核查来源进行研究，沿用签名 pre-copy、文案和素材权利门，生成本地回答及可打开预览。由 Owner 审核，并在获得相应授权后使用知乎原生编辑器人工交付和发布。记录版本、指纹、时间、授权和本人确认的真实 URL。不得代签或代发布。对应 Z021–Z040、Z051–Z070、S02–S08、S16–S20 及回答的五个真实验收格。选题、证据或授权缺失时标明阻断，先完成不依赖它们的工作，不以虚构样本替代。
3. **解决已证实的功能缺口，按实际使用需求分批实施。** 对照独立审计核查：真实发现的合法来源及手工导入；X 资产检索与双向溯源；SourceArtifact/ClaimLedger 与图文链的真实衔接；评论正文分析与可审核回复建议；7/14/30 天复盘。逐项先确认共享能力与用户真实工作流可否满足，确有缺口才最小扩展，并绑定原需求 Z021–Z025、Z031、Z041–Z050、Z071–Z090 及相应 S 场景。官方接口不可用或权限、额度、费用未知时保留人工路径，标注 BLOCKED/UNSUPPORTED，不接逆向发布接口。禁止自动发送或把流量当购买意向。
4. **外部工具证据。** 对 ZhihuSync 等已有选型记录核查来源、许可、适用形式及成本边界。若采信具体校验结果，应在合法授权和环境允许时固定版本复现并保留脱敏回执；无法复现则标 NOT_RUN/BLOCKED，不声称已集成。对应 Z006–Z010、Z059–Z060、Z067–Z069。
5. **文章、想法及真实反馈。** 在不推迟首个回答的前提下，分别验证文章和想法的原创质量、素材格式、本地预览、真实平台交付、真人审核发布；人工方式可满足交付，但不能称为官方自动草稿。真实评论、指标、跨平台反馈和经验召回只用 Owner 授权的资料；空值 UNKNOWN，不把测试数据当真实结果。对应 S09–S15、S21–S26 和剩余 10 格。
6. **宿主、成本和回归。** 在 Claude Code、Codex、OpenCode 各自的新会话真实测试自然语言启动与恢复，并记录宿主、输入、路由、结果和可获得的实际耗时或消耗。无法运行的宿主标 BLOCKED。按变更风险运行正反例和相关 X/图文回归，准备 PR 时运行一次完整本地门禁；核对精确 SHA 的 CI。对应 Z091–Z100、S27–S30。

## 完成与停止

独立报告对每项保留需求编号、实现、验证方法、实际结果、证据、层级、状态和剩余责任；真实验收附内容版本、授权、时间和 URL。L1/L2 及 CI 不能代替 L3–L5；仅具备真实证据的格可通过。任何证据或权限缺失保持 NOT_RUN、BLOCKED、NEEDS_OWNER_ACTION 或 INSUFFICIENT_DATA。

不因追求编号满分推迟真实回答。若人工流程已足够高效，停止新增自动化；连续两轮选题调整仍无有效反馈则重评定位；挤占求职主线则暂停。30 天、每日 30 分钟、每周数量均是待 Owner 确认的建议，不是硬性目标。
