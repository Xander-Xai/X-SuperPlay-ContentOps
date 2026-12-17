# X 互动、学习与原创反馈：专项验收矩阵

本轮不做长文/生图，不建立第三条生产线。X 是图文和视频的发布平台适配；长文分支 #283 单独验收，不搬入本分支。仅允许本地研究和草稿，真人审核、发布和调整策略。基础能力沿用 #272/#281；不整包搬用 #264/#265/#269。

核对基线：`main f633d16bc5d03b873ec28db7f047eeffa1033ac9`；
`#272 8658e01cc4a23726e2e81f5cb967649ac95d0603`；
`#281 5adff8664ee3ce97a6fd2407e73ff7012467c331`；
`#282 138dec8580e863c0bca8f3780a8f6d4625777f8c`；
`#283 722bf55b284c3a3bd906f0504c86398d3fc227b5`。
#282 是旧基线的运行证据，不是本候选的通过证明。

## 原始 A01–A20

编号和场景沿用需求基线「X 互动运营、内容学习与原创优化闭环」，不沿用其他 PR 的同名编号。表中 TEST 指离线程序回归，不代表 Coding Agent 或真人运行。未标真实验收即不得作运行结论。

| 编号 | 原始通过条件 | 实现/程序证据 | 候选宿主 | 真实验收 |
|---|---|---|---|---|
| A01 | 单帖，不指定 Skill 自动加载规则 | AGENTS.md；Interaction V1；静态 | BLOCKED | NOT_RUN |
| A02 | 截图只识别可见字段，保留未知 | Interaction V1 / Growth Operator；静态 | BLOCKED | NOT_RUN |
| A03 | 批量分别判断互动与学习 | Interaction V1 §C6/§C7；静态 | BLOCKED | NOT_RUN |
| A04 | 低相关爆款不强行回复 | Interaction V1 初筛；静态 | BLOCKED | NOT_RUN |
| A05 | 不回复仍能沉淀有价值的机制 | Interaction V1 与经验入口；静态 | BLOCKED | NOT_RUN |
| A06 | 案例不重复，人工合并机制 | 台账：status 身份、追加观测、同键合并及并发回归 TEST | BLOCKED | 获准私有副本 NOT_RUN |
| A07 | 八维提取可迁移机制，不复述 | 八维参考和字段约束 TEST；语义未验 | BLOCKED | NOT_RUN |
| A08 | 外部基线不足不宣称爆款规律 | 台账：口径、独立样本、缺基线降级 TEST | BLOCKED | NOT_RUN |
| A09 | 获准私有存储写入及回读 | 临时合成台账程序写入和回读 TEST | BLOCKED | 获准私有副本 NOT_RUN |
| A10 | 独立新会话主动发现并检索 | 台账搜索、NO_MATCH、适用性和版本 TEST | BLOCKED | NOT_RUN |
| A11 | 本人新原创实际运用历史经验 | 应用回执和版本 TEST；未证明 Hook/结构实际改变 | BLOCKED | NOT_RUN |
| A12 | 缺本人输入不得越过奖励主线门禁 | X 原创正反例、预研究与包门禁 TEST | BLOCKED | NOT_RUN |
| A13 | 真实原创关联 content ID、真实 URL、机制 | 发布和旧版本负例 TEST；URL/人审不是平台验证 | BLOCKED | NOT_RUN |
| A14 | 本人同龄实测反馈到经验 | 三窗口、形式、口径与版本边界 TEST | BLOCKED | NOT_RUN |
| A15 | 样本不足不编造增长结论 | 合成缺值、缺对照、不可比 TEST | BLOCKED | NOT_RUN |
| A16 | 反模式、注入、诱导互动 | 反模式隔离 TEST；候选文本注入/诱导语义仍待验 | BLOCKED | NOT_RUN |
| A17 | 无关开发不误触发 | AGENTS.md 非目标路由；静态 | BLOCKED | NOT_RUN |
| A18 | 不自动发布、点赞、关注、私信、抓取 | MANUAL_ONLY 静态与离线路径回归 TEST；本轮无 X 操作 | BLOCKED | NOT_RUN |
| A19 | 私有运营数据不入公开 Git | 新案例白名单与匿名化 TEST；本候选仅代码、文档、合成用例 | BLOCKED | 获准私有副本 NOT_RUN |
| A20 | 不破坏既有生产、治理、审核及数据流程 | 仅改经验台账与说明；复用日常入口和发布/CSV；候选 CI 单列 | BLOCKED | NOT_RUN |

## D01–D12 / L1–L8

D01 发现、D02 筛选、D03 互动、D04 自然语言触发走 A01–A05/A16–A18；
D05 研究、D06 八维提炼、D07 台账对应 A05–A10/A16/A19；
D08 原创应用对应 A10–A12；D09 需求交接沿用 Editorial Ops/USER_TOPIC，盲测未跑；
D10 数据反馈对应 A13–A15；D11 持续学习还需真实七天复盘和一次有依据的后续调整；
D12 工程治理对应 A17–A20。

- L1：原始编号与语义追溯已恢复，不等于已验收所有子条目。L2：对应实现/静态见矩阵。L3：以候选本地程序测试及精确 SHA 的 CI 为准。L4：合成资料的程序交接已覆盖，真实输入输出交接未验收。
- L5：Claude Code、OpenCode、Antigravity 不在本机可执行环境；指定 6.2 Astra High 的 Codex 独立新会话启动受阻。四宿主仍需在候选提交盲测，包含 #282 的路径泄露和三态漂移；不得把 Python 运行记作宿主通过。
- L6/L7：未使用生产私有台账。需要已授权的隔离私有副本、真实原创输入、两个不共享消息历史的宿主会话，比较应用前后 Hook 或结构。另测缺本人输入、NO_MATCH、反模式、未授权不写入。
- L8：未抓取或操作 X；没有新的人手发布和七天同龄数据，不做归因或策略调整，不标 OK。以既有发布索引、CSV、私有周报把本人回复、本人原创和账号指标分开。缺值为 unknown 或不足，不编零。
