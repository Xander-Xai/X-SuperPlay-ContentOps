# Decision Log

本文件只记录已经做出的仓库级重要决策。未决想法应进入机会或实验记录，不要提前写成结论。

## 记录格式

```yaml
decision_id: DECISION-YYYYMMDD-NNN
date: YYYY-MM-DD
owner: 
scope: strategy|account|platform|research|experiment|mvp|governance
decision: 
evidence_refs: []
options_considered: []
chosen_reason: 
tradeoffs: 
revisit_when: 
status: proposed|accepted|rejected|superseded
```

本日志只登记已明确决策；真实发布、运营结果和后台数值仍须由对应平台执行证据证明，历史战略内容见 `01-Strategy` 和对应账号/执行文档。

> **2026-11-14 二次验收补充**：`DECISION-20261113-002` 整体每日数量状态为 `superseded`；`DECISION-20261113-003` 仅保留唯一双语账号身份约束（`active_scope: account_identity_only`），其100+10数量标记为已被004替代。仅004拥有生效的日目标，历史原文用于审计回溯。

> **现行决策（2026-12-07）**：**DECISION-20261207-005** 取代 **DECISION-20261113-004** 的每日数量方案。现行唯一 [SOP V2.0-R1](../01-Strategy/X-Original-Content-Rewards-Growth-V1.md) 为：单一双语 X 账号，每日原创**实验目标 2 条、允许 0–3 条**，互动约 25 分钟（预计 5–15 次，20 次仅参考上限），全部人工工作 **≤120 分钟/天**，纯文字优先，不设固定中英比例，`MANUAL_ONLY`。V1.4 的 A40+B40+C80=160 回复、中20+英4=24 原创以及 168 条/周均为历史，不再作为执行上限。唯一账号边界继承 003、合规与长期主义继承 001。下方 001–004 保留为历史决策记录。


## DECISION-20261207-005｜X V2.0-R1 高质量原创优先 + 120 分钟闭环（当前唯一运营口径）

```yaml
decision_id: DECISION-20261207-005
date: 2026-12-07
owner: Founder (Xander-Xai), OWNER_AUTHORIZED
scope: account|platform|experiment
decision: >-
  将唯一双语X账号的运营口径由 V1.4 的 160 回复 + 24 原创固定数量，
  改为高频稀释风险下的高质量原创优先与 120 分钟闭环：
  每日原创实验目标 2 条（允许 0–3 条）；每日互动约 25 分钟
  （预计 5–15 次，20 次仅参考上限）；全部人工工作 ≤120 分钟/天；
  纯文字优先；不设固定中英比例；外链位置为实验变量；MANUAL_ONLY。
evidence_refs:
  - 01-Strategy/X-Original-Content-Rewards-Growth-V1.md
  - 03-Execution/Platforms/X.md
  - 90-Templates/x-original-rewards-daily-review.md
  - https://help.x.com/en/using-x/original-content-rewards
  - https://legal.x.com/en/original-content-rewards-terms
  - https://help.x.com/en/using-x/video-kickstart-bonus
  - https://help.x.com/en/rules-and-policies/authenticity
  - https://help.x.com/en/rules-and-policies/x-automation
options_considered:
  - 继续 V1.4 的 160 回复 + 24 原创固定数量
  - V2.0-R1：2 条原创实验目标（0–3）、25 分钟互动、≤120 分钟人工、纯文字优先
  - 等待真实素材后再建视频专项
chosen_reason: >-
  已确认瓶颈是合格首页曝光不足（账号级快照约 3.1K / 500K）；
  本地台账缺少足以评估历史原创表现的真实发布记录（无一条可核验 URL，
  仅 Owner 自报 2026-10-26 手动发布 3 篇，账号实际发布总量 unknown），
  不能把台账缺 URL 当作“原创供给为零”。固定高数量目标不可持续且可能挤压
  真实创作与求职优先级；Owner 明确授权以实验参数替代固定配额，
  并保留人工审核与平台合规边界。
tradeoffs: >-
  数量下降可能在短期内减少触达总量；以单位工时的真实反馈和可复制母题为准，
  不以单爆款外推。算法权重只作方向参考，不写死为生产规则。
revisit_when: >-
  每 7 天复盘；连续 14 天无改善、平台警告、净掉粉、工时超 120 分钟或求职冲突时。
status: accepted
supersedes: DECISION-20261113-004 (daily quantity only)
identity_scope: inherited from DECISION-20261113-003
```

## DECISION-20261113-004｜X V1.3 唯一双语账号160回复+24原创量化调整（历史；数量已被005取代）

```yaml
decision_id: DECISION-20261113-004
date: 2026-11-13
owner: Founder (Xander-Xai)
scope: account
decision: >-
  对唯一已接入X账号 x-superplay-english （历史兼容slug，实际同一个双语账号）
  保持人工回复三组原25%/25%/50%比例，但每日总量从100改为160：
  A 灵感泛娱乐40条；B 灵感AI科技40条；C 时间线AI科技80条。
  中文原创每日目标从6条提高到20条；英文原创继续为4条；
  每日原创发布目标共24条，满额每周168条。
  以上都是有安全和内容质量条件的人工运营目标，不是实际已发布、
  X平台核准的发送量或可强制自动完成的数量。
evidence_refs:
  - 01-Strategy/X-Original-Content-Rewards-Growth-V1.md
  - 03-Execution/Platforms/X.md
  - 90-Templates/x-original-rewards-daily-review.md
  - https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/main/config/accounts/x-superplay-english.json
  - https://help.x.com/en/rules-and-policies/authenticity
  - https://help.x.com/en/rules-and-policies/x-limits
options_considered:
  - 继续旧V1.2 A25/B25/C50 + zh6/en4
  - 新V1.3 A40/B40/C80 + zh20/en4，保持单账号与高优先级平台安全约束
chosen_reason: >-
  Founder明确要求按原分组比例扩容回复至160、中文原创增至20，
  英文原创4不变，并要求双仓前后一致、经过CI与回归验收。
tradeoffs: >-
  X的技术数量上限不意味着平台会允许激进的高频未请求回复。
  保留人工逐帖审核、非重复、事实核实、可持续投入与真实本人URL回执；
  若无足够合格对话或原创，停止并记录planned/eligible/published/skipped，
  不得为凑目标刷量或规避风控。账号级Q/净粉丝不可按语言重复计。
  实际X @handle、发布记录、后台资格与效果仍需手工可核验证据。
revisit_when: >-
  平台规则/账号安全变化、7/14/30日实测时间与质量趋势、
  或Founder再次明确调整运营目标。
status: accepted
```

## DECISION-20261113-003｜历史单账号验收：V1.2 100+10 数量已由004替代

```yaml
decision_id: DECISION-20261113-003
date: 2026-11-13
owner: Founder (Xander-Xai)
scope: account
decision: >-
  全部X运营只对应ContentOps项目projects/x-growth-en已接入的唯一X账号；
  保留历史兼容slug x-superplay-english，但该账号language:multi，支持zh/en。
  同账号每天人工回复目标A25/B25/C50（100条），原创真实发布目标中文6/英文4（10条）；
  不限于AI/技术题材。中文/英文和Explore/Build内容角色绝不代表第二个X账号。
  账号级Creator Studio Q、粉丝和资格只记录一次，帖子级比较可按语言分组。
evidence_refs:
  - 01-Strategy/X-Original-Content-Rewards-Growth-V1.md
  - 03-Execution/Platforms/X.md
  - https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/main/config/accounts/x-superplay-english.json
options_considered:
  - 错误拆分为英文账号与待绑定中文账号
  - 仅使用目前已接入的唯一账号，允许双语且逐帖声明语言
chosen_reason: >-
  Founder明确确认所有X账号引用均指同一已接入项目账号，消除策略与执行代码矛盾。
tradeoffs: >-
  新目标是受规则、质量及工时制约的人工计划，不保证平台允许100条任何类型的发送；
  禁止高频无关、重复、骚扰及自动批量回复。无审核、真实本人X URL不可记已发；
  真实@handle、平台Q及用户自报数字仍需原生证据核实。
revisit_when: >-
  7/14/30天同账号真实运营复盘、平台风险或Founder明确调整目标时。
status: accepted
active_scope: account_identity_only
daily_quantity_status: superseded
quantity_superseded_by: DECISION-20261113-004
current_daily_target: "superseded by DECISION-20261207-005: 2 originals/day (0–3), ~25 min interaction, <=120 min human"
```

## DECISION-20261113-002｜X V1.2 高强度计划替代旧频率（仅目标、不强制刷量）

```yaml
decision_id: DECISION-20261113-002
date: 2026-11-13
owner: Founder (Xander-Xai)
scope: platform
decision: >-
  X 唯一账号每日人工回复目标A25/B25/C50（共100）与中文6/英文4原创真实发布目标
  已作为 X 唯一 SOP V1.2 的当前目标；旧1–3原创/天、5–10人工回复/天、
  50–65分钟、3–4原创/周仅保留历史用途。目标数不等于已发、平台授权上限，
  不合格、重复、无关、超工时、健康或平台风控风险时允许跳过、降量或暂停。
evidence_refs:
  - 01-Strategy/X-Original-Content-Rewards-Growth-V1.md
  - 01-Strategy/Sustainable-Creation-and-Platform-Compliance-20261113.md
  - 03-Execution/Platforms/X.md
options_considered:
  - 保持历史低频试验作为当前目标
  - 使用新100+10计划，但由合规、人审、真实成本与反馈质量约束执行
chosen_reason: >-
  Founder 已提出最新高强度运营目标；运营计划必须保留可持续性、
  平台合规以及草稿/合格/已发/跳过的清晰口径，不能为数量损害账户。
tradeoffs: >-
  本决定早期假设曾要求另行确认中文账号，现已由DECISION-20261113-003正式取代：同一个X账号支持中英双语；目标无法自动等同实际完成；
  不改变单账号 Q 计数、人工发布要求和 OPC 商业事实源。
revisit_when: >-
  实际账号与工时确认、平台风险事件、7/14/30天的同口径复盘，
  或用户明确批准新的账户级执行目标时。
status: superseded
superseded_by: DECISION-20261113-004
superseded_scope: daily_reply_and_original_post_counts
account_identity_ref: DECISION-20261113-003
```

## DECISION-20261113-001｜自媒体长跑与合规经营作为仓库第一原则

```yaml
decision_id: DECISION-20261113-001
date: 2026-11-13
owner: Founder (Xander-Xai)
scope: strategy
decision: >-
  所有平台运营必须先遵守官方规则、原创与人工审核、真实互动以及可持续
  工时/健康边界；持续认真创作、记录证据、周复盘改进优先于一天刷满数量。
  2026-11-13 当时的V1.2单账号100回复+10原创目标曾获批准；其数量后来被004替代，
  但任一候选不合格须跳过，允许降量/休息，不将目标数冒充已发布。
evidence_refs:
  - 01-Strategy/Sustainable-Creation-and-Platform-Compliance-20261113.md
  - 01-Strategy/X-Original-Content-Rewards-Growth-V1.md
  - https://help.x.com/en/rules-and-policies/authenticity
  - https://help.x.com/en/rules-and-policies/x-automation
  - https://support.google.com/youtube/answer/13616979
  - https://support.google.com/youtube/answer/16533387
options_considered:
  - 为完成每日数额而牺牲相关性、原创与人工审核
  - 保留行动目标但令合规、可持续质量和反馈迭代成为硬约束
chosen_reason: >-
  X 官方禁止重复、无关和骚扰式/操纵式互动，YouTube 官方强调长期
  可持续质量；高频不是天然违规，但缺少真实价值的高频存在风险。
tradeoffs: >-
  实际发帖/回复数可能小于计划；旧低频区间仍是历史记录；
  当时不改写 V1.2 的Q阶段目标或执行账号绑定事实；最新每日数量以004为准。
revisit_when: >-
  平台规则变化、实际质量和风控/健康状态变化、14/30天复盘的
  实际工时及受众反馈证明需要调整经营节奏时，由 Founder 决定。
status: accepted
```

## DECISION-20261110-001｜X 平台资格冲刺优先级调整

```yaml
decision_id: DECISION-20261110-001
date: 2026-11-10
owner: founder
scope: platform
decision: >-
  将 X 的阶段性增长指标从普通总曝光/回复数转为
  Original Content Rewards 滚动90天500000合格首页曝光；
  原创非回复主帖优先，评论做人际关系与潜在受众扩展辅助；
  以先低速后扩量的1-3条/天范围做14/30/90天实验。
evidence_refs:
  - https://help.x.com/en/using-x/original-content-rewards
  - https://help.x.com/en/rules-and-policies/x-automation
  - 01-Strategy/X-Original-Content-Rewards-Growth-V1.md
options_considered:
  - 延续2026-10-26恢复期3-4条/周建议
  - 每天大量人工回复争取普通曝光
  - 原创主帖优先并审慎提升频率
chosen_reason: 用户明确选择冲刺资格，并按官方计数口径重新定义目标
tradeoffs: >-
  提升发帖密度可能增加Founder工时和粉丝流失风险；
  原创、合规与证据优先，配额只是实验上限，不为数量牺牲质量。
revisit_when: 第7/14/30天数据复盘，或平台资格/政策变更
status: accepted
```

**证据边界**：用户自报 102 次合格曝光和 665 个蓝粉均非本仓后台核验值；两账号归属待确认。2026-10-26 旧方案的**发布频率建议**由本决策取代，恢复实验的账号/数据/安全原则仍保留；X 执行仓未确认同步。该决策不等于已经成功发帖、获得资格或产生商业收入。

## DECISION-20261110-002｜严格验收后恢复完整用户 SOP 的量化基线

```yaml
decision_id: DECISION-20261110-002
date: 2026-11-10
owner: founder
scope: platform
decision: >-
  以用户2026-11-10完整九章SOP为唯一操作基线：
  每天1-3条原创非回复主帖、Day1-14约2条/天、
  人工精选5-10条回复、每日50-65分钟、
  四种帖子模板A/B/C/D、50/35/15内容实验比例、
  以及每帖算术目标5556/2778/1852。
  质量/净掉粉/时间风险允许临时减至1条/天，但必须显式记录偏差。
evidence_refs:
  - 01-Strategy/X-Original-Content-Rewards-Growth-V1.md
  - 04-Research/X-Original-Rewards-SOP-Acceptance-20261110.md
  - https://help.x.com/en/using-x/original-content-rewards
options_considered:
  - 继续仅保留上轮策略摘要
  - 用首周1帖替代用户原定约2帖/天
  - 恢复用户完整SOP，同时保留风险兜底
chosen_reason: 严格验收发现量化项目未被原样保存并存在首阶段频率偏差
tradeoffs: 高频执行需受原创、信息质量和Founder实际工时约束
revisit_when: 7/14/30天真实后台数据复盘或官方资格政策变更
status: accepted
```

该补充不取消 DECISION-20261110-001 的方向，仅纠正记录完整性和执行默认值；数据与账号后台仍需独立核验。

## DECISION-20261110-003｜合并广义运营研究与资格冲刺 SOP

```yaml
decision_id: DECISION-20261110-003
date: 2026-11-10
owner: founder
scope: platform
decision: >-
  在既有50万合格曝光P0战略不变的前提下，补全长期内容曝光、
  高质量互动、主页转粉、专业信任与商业转化闭环；
  区分70/20/10运营资源框架、50/35/15冲刺选题、
  40/35/25长期AI Builder栏目，不混用分母。
evidence_refs:
  - 01-Strategy/X-Original-Content-Rewards-Growth-V1.md
  - 04-Research/X-Original-Rewards-SOP-Acceptance-20261110.md
  - https://github.com/xai-org/x-algorithm
  - https://help.x.com/en/using-x/original-content-rewards
options_considered:
  - 只保留短期冲资格策略
  - 用长线商业化指标覆盖50万指标
  - 双阶段目标并行记录，资格为当前P0
chosen_reason: 避免遗漏推荐机制、主页转粉、内容定位和长期商业闭环
tradeoffs: 不因长期转化目标稀释当前Q主指标；算法知识不可作流量保证
revisit_when: 14/30日真实X数据，或平台推荐与奖励政策发生变化
status: accepted
```


## DECISION-20261101-001 平台覆盖口径统一

```yaml
decision_id: DECISION-20261101-001
date: 2026-11-01
owner: Founder (Xander-Xai)
scope: governance
decision: >-
  Strategy 的平台登记口径统一为 14 个 canonical platform ID，其中已采用运营组合 10 个
  （3 Active + 4 Derived + 2 Experiment + 1 Infrastructure），候选 4 个
  （稀土掘金、LinkedIn、Reddit、TikTok）只登记、不计入运营平台数、不增加内容配额。
evidence_refs:
  - 03-Execution/Platform-Portfolio-Canonical-20261025.yaml
  - 03-Execution/Platform-Repository-Registry.yaml
  - 03-Execution/Platform-Coverage-and-Workflow-Audit-20261025.md
  - 04-Research/Platform-Workflow-OSS-Catalog-and-Parity-20261025.md
  - scripts/check_platform_coverage.py
  - PR #12 / #13 / #14（三份并行草稿，已关闭）
  - PR #18（收敛合并）
options_considered:
  - 只保留 10 平台口径（PR #13）
  - 只保留 14 平台覆盖登记（PR #14）
  - 只保留候选登记与开源目录（PR #12）
  - 三合一：14 个 ID 为登记底座，10 个为已采用，4 个为候选
chosen_reason: >-
  两份口径实际兼容：10 个平台的状态在两仓一致，4 个候选在两仓都只做登记。
  合并后既保留机器可校验的 ID 集合，又避免把「登记 14 个」误读为「运营 14 个」。
tradeoffs: >-
  文件数量增加（portfolio yaml + audit + research catalog + checker），
  但消除了三份草稿互相覆盖同一份 registry 的维护风险。
revisit_when: >-
  已核实 OPC-Blueprint #186 于本次前合并，#184/#185 已关闭未合并；后续任一候选平台通过
  Platform Activation Gate 晋级为 Active。
status: accepted
```

## DECISION-20261101-002 分支与 PR 生命周期

```yaml
decision_id: DECISION-20261101-002
date: 2026-11-01
owner: Founder (Xander-Xai)
scope: governance
decision: >-
  PR 合并后立即删除对应分支；仓库开启 delete_branch_on_merge。
  已合并分支不得长期留存，未合并分支必须对应一个开放 PR。
evidence_refs:
  - 仓库设置 delete_branch_on_merge=true
  - 2026-11-01 治理：17 个远端分支清理为 4 个
options_considered:
  - 保留合并后分支作为历史记录
  - 合并即删并开启自动删除
chosen_reason: >-
  合并内容已在 main 与 PR 历史中可追溯，保留分支只增加分支列表噪声与
  「哪些分支仍活跃」的判断成本。
tradeoffs: >-
  分支删除后若需继续开发须从 PR 重建；GitHub 保留已关闭 PR 的提交可访问性，
  实际恢复成本低。
revisit_when: 出现需要长期维护的 release 分支或热修复通道时。
status: accepted
```

## DECISION-20261112-001｜文档时效以离线检查 + 有时效事实登记维护

```yaml
decision_id: DECISION-20261112-001
date: 2026-11-12
owner: claude-code（受 founder 委托执行）
scope: governance
decision: >-
  文档时效改为三层机制：(1) 离线自动检查本地链接、标题锚点、关键入口文件与
  14 平台 ID 集合；(2) 联网快照检查外链可达性与 Registry 仓库引用，仅作日期化快照、
  不作 PR 门禁；(3) 有时效的平台/跨仓事实登记在 Platform-Verification-Register.yaml，
  只有实际核验后才写 last_verified_at，未核验保持「待核验」。
  离线检查进入推送与 PR 工作流，联网检查进入每月定时工作流并输出人工复核清单。
evidence_refs:
  - scripts/check_docs.py
  - scripts/check_platform_coverage.py
  - scripts/check_external_links.py
  - scripts/check_repo_refs.py
  - tests/
  - .github/workflows/docs.yml
  - 03-Execution/Platform-Verification-Register.yaml
  - 03-Execution/Platform-Repo-Access-Verification-20261112.md
  - 04-Research/External-Link-Health-20261112.md
options_considered:
  - 只写文档规范，依赖人工自觉执行
  - 引入外部 Markdown/YAML 解析框架与网络依赖作为 PR 门禁
  - 标准库离线检查 + 联网快照 + 显式事实登记
chosen_reason: >-
  仓库是知识库而非应用代码，漂移主要来自导航与时效事实，而不是语法错误。
  标准库离线检查可离线复现、不引入供应链依赖；联网结果在本地与 CI 网络下都不可靠，
  因此只作快照；平台后台读数无法由任何自动检查得到，必须由有权限的人核验并登记。
tradeoffs: >-
  自动检查覆盖不到语义正确性、平台后台状态与跨仓内容，仍需人工月度/季度复核；
  关键入口列表硬编码在脚本中，新增权威文件需同步脚本与测试。
revisit_when: >-
  出现需要硬门禁的文档类型（如必须逐字一致的跨仓镜像），或本地/运行环境
  无法稳定执行离线检查时。
status: accepted
```

**证据边界**：分支已推送并创建 PR #28，CI 离线检查在 GitHub 上实际运行通过（run 43137773696）。
5 个执行仓引用在**已认证** CLI 与账户仓库清单下均无法解析，判为不存在或已改名；活跃的统一执行仓为
`X-SuperPlay-ContentOps`。
外链检查两轮均只发现 3 个明确 404，其余为环境超时或鉴权拒绝，均按未核验处理。
该决策不代表已建立自动化的语义时效保证。

## DECISION-20261112-002｜平台执行仓路由统一至 ContentOps

```yaml
decision_id: DECISION-20261112-002
date: 2026-11-12
owner: Founder (Xander-Xai)
scope: platform
decision: >-
  抖音、小红书、B站、视频号、X 的执行仓统一改指 Xander-Xai/X-SuperPlay-ContentOps，
  并在 Registry 中保留 previous_repo 与 previous_repo_status: MERGED_OR_RENAMED 标注。
  公众号保持 gzh-Future-Intelligence。平台状态（Active/Derived/Experiment/Infrastructure）、
  14 canonical ID 与 10/4 拆分均不变。
  同时指定 Claude Code 为平台核验登记的复核负责人。
evidence_refs:
  - 03-Execution/Platform-Repo-Access-Verification-20261112.md
  - 03-Execution/Platform-Verification-Register.yaml
  - 03-Execution/Platform-Repository-Registry.yaml
  - 03-Execution/Platform-Portfolio-Canonical-20261025.yaml
  - https://github.com/Xander-Xai/X-SuperPlay-ContentOps（config/registry/platforms.json、
    config/platforms/video-platforms.yaml、config/platforms/graphic-platforms.yaml、projects/x-growth-en/）
options_considered:
  - 保留旧仓名并标注为不可达（不迁移路由）
  - 直接合并 Draft PR #20 的迁移 diff
  - 基于最新 main 重做路由变更，保留旧仓历史标注
chosen_reason: >-
  旧 5 个仓名在已认证账户下确实无法解析，路由指向不存在的仓库等于无法执行；
  ContentOps 实际承载这五个平台的规格文件、交付脚本与 X 项目。
  PR #20 基于 97c2c57 旧基线，其 X.md diff 会覆盖 2026-11-10 V1.1 Playbook
  与时间线互动 SOP，合并即回退已生效的策略，因此不能作为合并源。
  采用「基于最新 main 重做 + 保留 previous_repo 标注」既修正可执行性，
  又不丢失旧仓的历史信息与未决迁移事项。
tradeoffs: >-
  路由变更不等于能力变更。ContentOps 自身 registry 中抖音/小红书/B站/视频号仍为
  PLANNED（ACCOUNT_NOT_PUBLIC、PUBLISH_NOT_IMPLEMENTED、RIGHTS_UNRESOLVED），
  X 为 INTEGRATED / MANUAL_ONLY，其 X 90 天方案仍是 PROPOSED / OWNER_REVIEW_REQUIRED。
  因此文档必须同时声明「路由已切换」与「能力未获得」。旧仓历史数据、Skills 与
  未合并分支未被声称已迁移。
revisit_when: >-
  任一平台的 ContentOps 行离开 PLANNED、X 90 天方案获 Owner 批准、
  旧私有仓历史数据完成迁移验收、或季度复核发现新的执行仓归属变化。
status: accepted
```

**证据边界**：已核验的是「路由指向已改」与「ContentOps 承载这些平台的规格与交付脚本」。
**未核验、也不声称**：账号已绑定、发布已实现、指标可摄取、X 90 天方案获批、旧仓内容已迁移完毕。
OPC-Blueprint 侧的 14 平台同步登记仍指向旧仓名，两侧镜像尚待协调，本仓本次未改动 OPC 仓。
PR #20 保持 Draft 未合并，作为迁移背景留存。

## DECISION-20261112-003｜抖音生产层规格补齐

```yaml
decision_id: DECISION-20261112-003
date: 2026-11-12
owner: Founder (Xander-Xai)（2026-11-12 选择「抖音生产层补齐（P0）」；文档由 Claude Code 起草）
scope: platform
decision: >-
  为抖音补齐生产层规格，把抖音从「只有定性 Playbook」推进到「有可执行生产标准」：
  (1) 抖音 Playbook 扩写为平台职责与 Explore/Build 账号隔离、Source 准入、
  三秒 Hook 结构学（第 1 帧画面 + 首屏文字 + 0-3 秒口播）、时长起始档位、
  首屏文字与字幕规范、完播率优化清单、实验变量白名单、冷启动节奏、
  指标口径纪律、决策门禁、发布门禁、Strategy 与执行仓分工；
  (2) 新增抖音 Hook 候选库，候选一律 unbound，未绑定真实 Source 不产生任何结论；
  (3) 新增抖音短视频脚本卡 DS-*，字段与 CEXP-*/PAD-*/CB-* 对齐，不新建机器 Schema。
  不改变平台状态、发布配额、Founder 工时预算、42 天 Sprint 的 A/B/C × R/C/Q
  实验契约与 OPC 商业事实源。
evidence_refs:
  - 03-Execution/Platforms/Douyin.md
  - 03-Execution/Platforms/Douyin-Hook-Library.md
  - 90-Templates/douyin-video-script.md
  - 03-Execution/Cross-Platform-Cold-Start-Distribution-SOP.md
  - 03-Execution/ContentOps-42-Day-Growth-Sprint.md
  - 03-Execution/Platform-Operating-Matrix.md
  - 03-Execution/Platform-Repository-Registry.yaml
  - 04-Research/Platform-Mechanism-Source-Registry.md
options_considered:
  - 维持现状，抖音规格等账号绑定后再写
  - 只补 Hook 句式库，不动 Playbook 与模板
  - 补齐 Playbook 生产规格 + 候选库 + 脚本卡三件套
  - 另建抖音独立指标体系或独立内容台账
chosen_reason: >-
  抖音是当前唯一被定为 Discovery / Hook Lab 的平台，却只有 61 行定性描述；
  全仓讨论了 R/C/Q 包装，却没有落到第 1 帧画面、首屏文字与时长档位，
  执行时无法据此生产。而执行仓侧抖音仍为 PLANNED，账号公开与发布器实现需要
  Owner 权限，不在本仓可控范围。先补齐本仓能独立闭合的生产规格，是不依赖外部权限、
  且能立即缩短「Source → 可发布资产」距离的唯一路径。另建指标体系或台账会与
  既有 CEXP/MS/周复盘契约重复，故不采用。
tradeoffs: >-
  规格先行会在账号尚未绑定时产生「看起来已就绪」的错觉，因此三份文件都强制声明
  能力边界与 unbound 状态；候选库与脚本卡也可能被误当成已验证结论，
  故候选卡必须绑定真实 Source 才能流转，且本库自身不产出平台级结论。
  时长档位与完播清单是行业经验假设而非官方规则，必须用本账号真实后台数据校准。
revisit_when: >-
  抖音账号公开或发布器实现、ContentOps registry 中抖音离开 PLANNED、
  首个真实抖音发布回执与同龄窗口指标产生、或首轮 Hook 实验给出方向性结论时。
status: accepted
```

**证据边界**：本决策登记的是**规格与模板的存在**，不是执行成果。未核验、也不声称：
抖音账号已绑定、已发布任何内容、已产生任何 Hook 结论、后台指标已读取、
抖音 AI 标识与商业内容规则已完成官方核验（机制来源登记中抖音当前仅 1 条，等级 A）。
文中时长档位与完播优化清单为行业经验假设，不是抖音官方规则或流量保证。

