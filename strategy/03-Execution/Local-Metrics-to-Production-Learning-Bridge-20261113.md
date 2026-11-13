# 运营指标 → 策略学习 → 下一轮内容生产（本地数据桥）

状态：PROPOSED / human-reviewed handoff。2026-11-13。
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
2. 使用 ContentOps 本地目录中的 posts.csv、x-metric-snapshots.csv 和 x-account-snapshots.csv 记录真实 URL 和官方可得指标。X 模块的灵感/时间线来源只表示**发现路径**，不是 X 官方曝光归因。
3. 在同一账号、同一同龄窗口及自然流量口径生成本地 Learning Brief。
4. Strategy 人工审阅：保留数据缺失、混杂因素，输出 CONTINUE / ADJUST / PAUSE / INCONCLUSIVE，选择下一轮一个主变量及一个具有真实证据的主题。不要把账号净增粉归因到某条回复。
5. 由操作者显式运行 ContentOps 的 route --topic --reviewer --confirm；该命令只接已有 content_route.py 的待审核 Topic 路由，不发布、不批准文案。
6. 后续仍走已有 Account Treatment → Content Bundle → 内容制作 → 人工审核 → 平台手动发布 → 真实回执；从新的真实样本开始下一轮。

## 数据边界

- X 2026-11-06 至 2026-11-12 的七天截图：110.6K 曝光、464 主页访问、11-12 单日 89,268 曝光和 0.85% 互动率。这些只用于**账号级基线**，不能推断灵感/时间线的具体转化差异。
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
