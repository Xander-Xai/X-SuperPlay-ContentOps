# X 灵感 vs 时间线：人工候选热帖筛选（本地 V1）

> Last reviewed: 2026-12-07 (V2.0-R1). Local human-scored candidates only; no X network access, publication or real-result validation.

策略唯一权威：Strategy 仓 01-Strategy/X-Original-Content-Rewards-Growth-V1.md（V2.0-R1，2026-12-07）。本文件只说明执行脚本，不另起一套配额或新阈值。V2.0-R1 采用实验基线：约每日 2 条原创（起始 0–3 区间）、约 25 分钟高价值互动（起始参考 5–15 次，当前配置参考上限 20；Owner 可调整，非 X 官方阈值），全部人工时间 ≤120 分钟/天；单一已注册 X 账号 `x-superplay-english` 同时负责中英文内容。这些是**实验参数**，不是固定配额（唯一数字权威是账号 DNA 的 `experiment_targets`）；旧 V1.4 的 A40+B40+C80=160 回复、中文20+英文4=24 原创只作历史。每条声明 `language=zh|en`，不创建中文第二账号。奖励主线默认需要本人实质原创输入；AI 只做核查、选题/结构建议与编辑反馈，人审与真实 URL 都不是原创证明。

## 初始化 / 排序（Windows PowerShell）

在 ContentOps 仓根目录：

    python scripts/x_discussion_candidates.py init

编辑被 Git 忽略的本地文件：

    .local/x-growth-en/discussion-candidates.csv

每个候选一行，全部为人工自己看到的公开 X 主帖，不抓取、不猜测。**日常轻量运营只需记录原帖来源与真实回复 URL；下面七维评分只在正式选帖实验中人工使用，并非每个日常回复的强制门槛。**

- source_url：公开主帖的 https://x.com/<handle>/status/<id>。
- account_handle：如 x-superplay-english；不是原作者的 handle。
- language：每条候选使用en或zh；同一个账号可分别按语言筛选和复盘，不是两个账号。
- discovery_source：仅 inspiration_broad、inspiration_ai、timeline_ai 三类。
- topic_cluster：真实主题簇，可用于之后实验配对。
- observed_at：有时区的真实观察时间，如 2026-11-13T11:00:00+08:00。
- source_access：确实人工看到原帖及上下文才填 operator_viewed。
- author_active：人工观察 yes / no / unknown；不可臆造。
- trend_signal：观察到有依据的热度趋势才按 0–5 主观评分；未知留空。
- source_impressions：公开可见主帖浏览数，仅供上下文记录，不参与排序分数。
- 七项人工 0–5 评分：topic_relevance 话题相关、audience_fit 受众吻合、
  incremental_value 新信息、evidence_quality 证据质量、discussion_potential 讨论空间、
  duplication_risk 重复风险、compliance_risk 规则风险。

**这里的七项 0–5 评分是历史 A/B/C 实验的 CSV 数据契约，只服务该实验与既有排序脚本；日常互动使用 [Interaction V1](../skills/x-organic-growth-operator/references/interaction-v1.md) §A1 的定性七维（受众匹配、评论增量、时效、曝光机会、评论竞争、蓝标、作者活跃与关系），由 Agent 自主判断，不要求 Owner 为每条日常回复打分，评分也不是回复门槛。**

输入示例（合成评分，非实际账号数据）：
AI 工具故障讨论可评 topic_relevance=5、audience_fit=5、incremental_value=4、
evidence_quality=4、discussion_potential=4、duplication_risk=1、compliance_risk=1。
评分只表达作者对当前候选的判断。

运行：

    python scripts/x_discussion_candidates.py rank --account x-superplay-english --language en
    python scripts/x_discussion_candidates.py rank --account x-superplay-english --language zh

本地输出：

    .local/x-growth-en/candidates-ranked.csv

REVIEW_CANDIDATE 只允许下一步人工看稿。SKIP 会附原因，包括
无来源链接、未亲自见过、缺评分（仅历史实验排序）、受众不匹配、重复或高风险。
评分公式以受众吻合与增量为主，热度最多加 1 分，作者活跃最多加 0.5 分；
没有算法权重解释，也不是自动评论、自动抓热搜。

仅筛选高分候选，不把排名当成必须发送配额。人工检查完整上下文后，
可用 skills/x-organic-growth-operator 讨论规划、skills/x-high-engagement-copywriter
按 Interaction V1 给一条自然回复草稿（必要时另给明确标注的参考翻译，不是第二条可发布评论）。最终发布必须人工进行。没有合格候选就停止。

## 与真实运营数据闭环的衔接

候选池和已发布记录严格分开：

1. discussion-candidates.csv 保存原帖 URL，不等于你的回复。
2. 发布后在本地 posts.csv 用 source_url 记原帖、x_post_url 记你自己的真实回复 URL，
   experiment_variable 填 source:inspiration_ai / source:inspiration_broad / source:timeline_ai。
3. 在 x-metric-snapshots.csv 记录每条回复同龄后台指标，
   x-account-snapshots.csv 单列账号粉丝变化；严格 B/C 比较还需在 x-experiment-context.csv 记录 experiment_id/topic_cluster/language，真实工时和有效对话在可核验时填写。
4. 用以下命令做来源分组描述统计，输出本地 learning/latest.md：

    python scripts/x_learning_loop.py analyze --account x-superplay-english --window T+24H --compare --experiment-id CEXP-20261113-001 --topic-cluster ai_agent --language en --definition native_v1

5. Strategy 人工审核最新 Learning Brief 的 report_id，并选择 CONTINUE/ADJUST 后，经带 report-id/decision/evidence-url/reviewer/topic/confirm 的 x_learning_loop.py route 显式进入 Content Router 待审选题；未受控和无比较样本不能冒充增长决策。

原始数据和账号敏感信息留本地，请勿 git add -f .local/。

## 质量边界

- 本地真实 X 数据尚未提供给脚本，测试只用合成数据。
- 不从原帖浏览数推导自己的回复浏览或转化。
- 不把账号级增粉、原创首页合格曝光 Q 分摊给某条回复。
- V2.0-R1 以实验基线取代旧高强度数量目标：约每日 2 条原创（0–3 区间、可跳过）、约 25 分钟互动、全部人工时间 ≤120 分钟/天。实际工时需人工记录，不因任何数字目标强行发送重复、无关或骚扰回复。
- B（灵感 AI）与 C（时间线 AI）应尽量配齐发布时间、语言、主题和热度；
  A（泛娱乐）仅作为探索性参考。
- 无自动抓取、自动发布、自动点赞、绕过风控或秘密/私信输入。
- 标准 Python 即可，不需要新数据库、API Key 或第三个 GitHub 仓库。

本地验收：

    python tests/test_x_discussion_candidates.py
    python tests/test_x_learning_loop.py

## V2.0-R1 补充：三轴分类与真实关系回访（2026-11-14 起；2026-12-07 对齐 V2.0-R1）

- 「22 天通关、25 主帖、500+ 评论」来自未核实的个体经验，**不构成**本项目目标，也不是 X 官方最佳实践。当前采用 V2.0-R1 实验基线：约每日 2 条原创（0–3 区间、可跳过）、约 25 分钟互动、全部人工时间 ≤120 分钟/天、无固定中英比例；不恢复 A40/B40/C80=160 或 zh20/en4 的固定配额。
- A/B/C 仍仅表示**发现渠道与原帖类型**。可选在人工选题备注中区分「表达形式（纯文字/图文/本人原创视频/Thread）」「话题（泛娱乐/AI/商业等）」「内容作用（触达/讨论/关系/证据/咨询）」，不要覆盖 `experiment_variable` 的 `source:inspiration_broad|inspiration_ai|timeline_ai`，不要虚构新字段。
- 发现 → 审核 → 真人回复之后，如果**同一讨论确实出现值得继续的追问**，优先维护真实交流。回访可作为现有讨论的后续行动实记时间和已发布链接（确有链接时）；**不是新增 D 组、不是必须回访的任务、不是新一条独立首访 B/C 样本**。不为了凑数刷赞或重复发表评论。
- 最少保留来源 URL 与本人真实回复 URL；进一步比较需真实的账号、语言、主题、同龄窗口、原生指标版本和实验上下文。以 7/14 天人工评估质量与时间成本，缺原生逐帖点击则返回 `INSUFFICIENT_DATA` / `unknown`；不要把账号净粉或 Q 强归因到评论。
- 官方 [真实性规则](https://help.x.com/en/rules-and-policies/authenticity) 约束高量未经请求回复与重复内容。停止条件：平台警告、无合格候选、复制评论倾向、时间成本过大；可少发并如实记录。

**互动 V1 补充（2026-12-10）**：上述正式候选 CSV 的来源枚举和七维评分保持不变，只适用于历史受控 A/B/C；新人工搜索、Lists、热点、自帖和关系候选不强行入枚举。日常输入原帖可按 [统一执行参考](../skills/x-organic-growth-operator/references/interaction-v1.md) 一次筛选、回复/观察/跳过；可见蓝标优先但未知不推断，安全有效的非蓝标亦可回复。确实发布后沿用真实 URL 与现有 notes/同龄指标，实际新来源记在私有周报；无真实来源或未发不计效果。新渠道只做手工描述，不声称既有脚本支持新来源正式对照。
