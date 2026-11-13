# 运营指标 → 策略学习 → 下一轮内容生产（本地数据桥）

状态：LOCAL_PILOT_IMPLEMENTED / human-reviewed handoff，真实账号结果尚未验收。2026-11-13。
本文件不是第二套指标 Schema、第二套实验 SOP 或自动发帖授权。

## 唯一责任分配

- X-SuperPlay-Strategy：平台组合、实验假设、指标比较口径、人工决策和下一轮主题方向。
- X-SuperPlay-ContentOps：私有数据的本地导入/描述统计、内容/发布回执、候选创作与生产门禁。
- 真实运营数据：运营者的本机 .local/ 或指定的非 Git 私有路径，**禁止上传公开 GitHub**。
- 商业转化：仅在 OPC-Blueprint 的证据与 Founder 审核流程中认定。

技术入口：ContentOps 的 scripts/x_learning_loop.py；
说明：docs/X-LOCAL-LEARNING-LOOP.md。
现有 X 策略权威：01-Strategy/X-Original-Content-Rewards-Growth-V1.md。
当前冷启动和互动实验：03-Execution/Cross-Platform-Cold-Start-Distribution-SOP.md。

## 一轮实际执行

1. 依既有 Content Experiment 契约确定实验 ID、账号、唯一主要变量。来源渠道实验的变量为 discovery_source。
2. 使用 ContentOps 本地目录中的 posts.csv、x-metric-snapshots.csv 和 x-account-snapshots.csv 记录真实 URL 和官方可得指标。X 的严格 B/C 比较额外使用本地 x-experiment-context.csv 绑定 experiment_id/topic_cluster/language/founder_minutes/qualified_conversations，并锁定 metric_definition_version。X 模块的灵感/时间线来源只表示**发现路径**，不是 X 官方曝光归因。
3. 在同一账号、同一实验 ID、同一语言、同一 topic_cluster、同一指标定义、同一同龄窗口及自然流量口径生成本地 Learning Brief；未严格配置仅为 EXPLORATORY_ONLY。正式 B/C 各至少 5 条有效逐帖曝光与主页点击数据时才为 DESCRIPTIVE_ONLY。
4. Strategy 人工审阅：保留数据缺失、混杂因素，输出 CONTINUE / ADJUST / PAUSE / INCONCLUSIVE，选择下一轮一个主变量及一个具有真实证据的主题。不要把账号净增粉归因到某条回复。
5. 由操作者在最新报告 ID 不变、报告为 DESCRIPTIVE_ONLY、人审决策 CONTINUE/ADJUST 且有真实证据 URL 时，显式运行 ContentOps 的 route --report-id --decision --topic --reviewer --evidence-url --confirm；该命令只接已有 content_route.py 的待审核 Topic 路由，不发布、不批准文案。
6. 后续仍走已有 Account Treatment → Content Bundle → 内容制作 → 人工审核 → 平台手动发布 → 真实回执；从新的真实样本开始下一轮。

## 数据边界

- 账号原始截图及真实七天指标只留在用户本地。总体账号指标只能用作账号级基线，不能推断灵感/时间线的具体转化差异。
- X Creator Studio 的合格首页曝光 Q 与普通回复曝光分离；不得从此报告推算 Q 或平台收益。
- 同龄窗口 T+24H/T+72H/T+7D 不得混比。漏值记 unknown，不填 0。
- 平台间 CTR、impressions、views、reached users 定义不同，严禁硬比较一个统一总指标。
- 单个爆款、相关性或 5 条观测都不能证明算法因果；本工具的 DESCRIPTIVE_ONLY 仅为观察性数据摘要。
- 不把包含个人账号信息/用户私信/客户敏感数据的本地报表提交到 GitHub。

## 不扩建系统

不新建 Analytics-OS 仓库；不复制旧的增长指标数据库；不在 Strategy 建写入型数据同步器；
不自动修改已通过质量审核的旧视频/图文；不从 Learning Brief 自动提高平台运营状态或策略配额。

## 验收门槛

- [ ] 真实本地三张 CSV 数据只在受控本机目录
- [ ] 数据按账号、来源、T+24H 等固定窗口正确分组
- [ ] 公开仓库没有完整账号原始报表
- [ ] 缺失值、重复快照、未发布、付费流量被正确处置
- [ ] Learning Brief 为描述统计并标记人工审核
- [ ] 显式 route 执行后只能进入既有内容路由草案，不可自动发布
- [ ] 一份匿名化周复盘说明下一轮一个主变量


## 跨平台通用层（2026-11-13 补充）

**普适的是可检验的运营假设，不是某个平台的“官方统一算法”：**
外部热点/讨论可以成为发现用户的入口；目标受众匹配、内容形式和持续价值承接可能改善复访/转化。不能因为“X 灵感模块回复量大”就推断所有平台的热搜评论都能带来同样效果。

推荐入口的官方资料：
- X Conversations：https://help.x.com/en/resources/recommender-systems/conversations-recommendations （回复受跟随关系、原作者互动等排序）
- TikTok：https://support.tiktok.com/en/using-tiktok/exploring-videos/how-tiktok-recommends-content （推荐流/关注流/搜索/评论使用不同信号）
- YouTube：https://blog.youtube/inside-youtube/on-youtubes-recommendation-system/ （推荐重视点击、观看时长和满意度等）

新增**本地跨平台执行入口**，仍在现有 ContentOps，不新建仓库：

    python scripts/platform_learning_loop.py init
    python scripts/platform_learning_loop.py analyze --platform youtube --account ai_lab --format video --topic-cluster ai_agent --window T+24H --metric views_or_reads --interest saves --definition native_v1

实施手册：ContentOps 的 docs/PLATFORM-LOCAL-LEARNING-LOOP.md。
此入口兼容 Strategy 的 90-Templates/metric-snapshot.yaml 列名；仅增加本地 content-index.csv 记录候选选题的发现渠道、内容格式和话题簇，**不新建第二个指标标准**。
X 专属数据继续走 scripts/x_learning_loop.py 现有三张发布/指标表 + 一张本地实验上下文辅助 CSV，避免破坏已收集记录。

注意 discovery_source 只是创作者**从哪里发现选题**，不等于视频或回复的实际流量来源。平台真正提供的推荐/搜索来源指标应作为另一类原生报表处理，不得强行推导曝光归因。

跨平台分析必须在**同一平台＋同一账号＋同一格式＋同一主题簇＋同一同龄窗口＋同一指标定义版本**内部对比。未知数据不可补零，不跨平台加总浏览量、阅读量、回放量或账号净增粉。样本少或没有对照，结论为 INCONCLUSIVE。

运营决策流程：
1. ContentOps 读取本地用户采集的 CSV，产出本地 Learning Brief；不将明细上传公开仓库。
2. Founder 在 Strategy 审核，明确数据缺口、下一轮主变量、可核验主题来源及 CONTINUE / ADJUST / PAUSE / INCONCLUSIVE。
3. 经显式人工确认后，ContentOps 的 platform_learning_loop.py route 调用已有 content_route.py 创建待审 Topic；仍需账户 Profile 与现有生产门禁。缺少平台适配器时只能形成策略建议，不能宣称发布能力。
4. 真实发布数据在本地形成下一轮快照；商业验证仍在 OPC。

验收状态：本地通用 CLI 和 X CLI 均可验证合成数据，**但尚无可核实的真实跨平台逐帖数据**。因此机制完成不意味着“哪种平台涨粉最佳”已经被实验验证。

## 本轮统一的执行命令与报告历史

在 ContentOps 运行 `python scripts/x_learning_loop.py init`；只有 `--compare --experiment-id CEXP-... --topic-cluster ai_agent --language en --definition native_v1` 才能产生严格 B/C 结果。生成本地 `learning/latest.json` 和 `learning/history/XL-<hash>.json`。主比较为逐帖主页点击/千曝光的**中位数**；加权合并比率为辅助；有效交流/工时仅按双字段均实记计算。Strategy 只记录脱敏报告 ID + DECISION + 唯一变量，不复制原始 CSV。平台通用报告使用 PL- 前缀且仅在账号别名与注册 Profile 精确匹配时路由。此规范仍服从 X 唯一 SOP 及账户 DNA。
