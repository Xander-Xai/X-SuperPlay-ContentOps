# X 互动增长专项 V1.0：外部证据与需求追踪
日期：2026-12-10 UTC+8；Owner 八轮需求及最终 Confirmed 已取得。策略权威仍为 [唯一 X SOP](../01-Strategy/X-Original-Content-Rewards-Growth-V1.md)，本文件只登记证据和验收范围，不另立 SOP。
 
| ID | 来源（本次公开网页核查） | 可借鉴 | 局限 |
|---|---|---|---|
| E01 | [X Original Content Rewards](https://help.x.com/en/using-x/original-content-rewards) | 申请500认证关注、90天50万认证用户首页曝光，回复排除；另有收益合格曝光口径（Premium Basic等订阅观看者、首页至少50%帖文可见、按账号/帖子去重，排除付费及人工操纵），不把两种口径混为同一个已核验统计；禁止人工操纵、反复索取互动；原创性要求 | 资格/到账必须本人后台确认，蓝V身份/回复指标非Q |
| E02 | [X Conversations](https://help.x.com/en/resources/recommender-systems/conversations-recommendations) | 作者回应、关注关系、认证状态、相关性、可信和安全参与排序；Latest/Likes可观察对话 | 公开说明不是现网权重或抢前排保证 |
| E03 | [X Authenticity](https://help.x.com/en/rules-and-policies/authenticity) | 禁止协调交换互动、重复无关回复、操纵关注 | 无安全发送数量保证 |
| E04 | [X Community management](https://business.x.com/en/basics/community-management) | 社交倾听、Lists、真实回复和关系 | 企业指南，不是本账号增长证据 |
| E05 | [Advanced search](https://help.x.com/en/using-x/x-advanced-search) | 关键词/人/语言/日期筛选；手工搜索 | 需要登录，搜索结果并非完整人群 |
| E06 | [xai-org/x-algorithm](https://github.com/xai-org/x-algorithm) README main（本次网页读取，未固定新commit） | 首页根据近期互动预测多种动作 | For You不是评论排序；不引用具体权重，不推断主动互动因果 |
| E07 | [Buffer回复研究](https://buffer.com/resources/replying-to-comments-boosts-engagement/)（2025-11-12 发布，采样截止日期未单独核实） | 约3万X帖子、1.6万账号，约2100个有作者回复的帖子；账号内模型约8%关联，p≈0.097，约51%账号正向 | 边缘显著、反向因果/未控混杂；自帖回复，不是外部评论，非Q |
| E08 | [X Premium/蓝标](https://help.x.com/en/managing-your-account/about-x-bluecheck) | 蓝标表示有效 Premium 订阅且符合显示条件，不是身份证明；可见标签是筛选信号 | 不证明受众真实、付费资格或单次曝光合格 |
| E09 | [X Lists](https://help.x.com/en/using-x/x-lists) | 官方操作指引：私有列表、固定到首页、添加用户无需先关注 | 人工发现工具，不证明增长，不批量建组 |

未核验社区成功者实际收益或个体账号后台；不采用 Reddit 自述、固定评论数量/间隔、跟随交换、预估收益；未安装第三方软件。相关研究只能形成假设。当前真实评论、主页转化、资格读数仍缺：不诊断已发生的质量问题或增长因果。

## 需求/任务追踪
R01 B 灵感推什么评什么；R02 B 直接使用AI评论；R03 F 商业化优先；R04 C 认证用户优先；R05 E 混合发现；R06 E 综合辅助（替代先前D），无AI味、原帖同语、本人可修改后发；R07 E 综合关系；R08 E 综合动态进化。R01–02为Owner自述，不是平台观测。全程一个双语账号、MANUAL_ONLY、现有120分钟/25分钟实验预算，不添固定数量。
T01 本证据；T02 本需求与SOP；T03/04 SOP互动节；T05/06 ContentOps既有Growth Operator与Copywriter；T07/08 SOP关系与承接；T09 Playbook；T10 SOP单变量实验；T11 现有每日/周报及私有数据闭环；T12 ContentOps调用回执；T13 不增Skill、CSV、代码或自动化；T14 双仓PR与真实检查回执。状态以PR检查、独立Agent调用及真实运营证据为准，未运行不报PASS。

## 反方审计与验收修正（同日后续）
- A01 时间冲突：原§8的两个互动/记录窗口30分钟且按次数描述；已改为10+15，表内115分钟，5分钟机动；保留原120上限与25实验值。A02 旧快速入口和Playbook不完整，已统一§8a、7天可决策和八策略。A03 蓝标非身份，申请Q与收益曝光不能混用；E01/E07/E08修正、E09新增。A04 新发现渠道不是历史B/C；手工组内指标须定义、去重、全成本、记录缺失，已补齐§8a/模板。A05 旧模型示例为同一会话内生成/自审的合成样例，未独立调用真实Skill执行器，不能算独立运行；T12仍未通过完整验收。A06 旧PR #247与ContentOps #248有共同改动文件，必须在合并任一后复查另一分支，不能以当前单独mergeable证明联合合并。A07 真实X数据/账号验收及收益仍NOT_RUN。A08 归档现有研究/验收入口，不额外建设工具；最终工程验收以最新exact-head CI和PR状态为准。

## 八轮契约逐项静态验收（设计/文档，不代表运行）
| 需求 | 落点 | 审查结论 |
|---|---|---|
| R01 B 灵感被动发现 | SOP §8a 背景；保留灵感作比较组 | COVERED（本人自述） |
| R02 B 直接用AI评论 | §8a 背景；人工修改/核查 | COVERED（本人自述） |
| R03 F 商业化优先 | §8a P0资格与相关受众中间价值；§10 | COVERED |
| R04 C 认证用户优先 | §8a 蓝标优先但非身份/资格证明；高价值非蓝标允许 | COVERED |
| R05 E 混合发现 | §8a 七种人工入口、对象筛选与私人列表 | COVERED |
| R06 E 综合AI辅助 | ContentOps 两个既有Skill与interaction-v1 §A/B；不造经历、同语一条、自然表达、本人修改、真实反馈 | COVERED / 风格偏好未实测 |
| R07 E 关系维护 | §8a 新发现、自帖、真实后续与同行；不机械回访 | COVERED |
| R08 E 动态评价 | §8a 单变量、同龄指标、总工时、去重、停止及7天决策 | COVERED / 真实观察未运行 |

T01–T11、T13：文档/执行设计覆盖，非现实业务结果。T12：历史14条为同会话合成样例自审，不是独立运行；独立调用 BLOCKED_RUNTIME（本次无可调用独立Coding Agent）；按 ContentOps 参考的最小用例和实际输出验收再判。T14：最新PR远端回读、CI、跨仓主分支合并分别记录，未合并不视为全交付。当前不扩大范围，不新增测试系统。2026-12-10 后续核验：本会话经公开网页重新读取 E01–E09 全部9个来源，E01 申请门槛与收益口径、E02 对话排序信号、E07 样本及边缘显著性、E08 蓝标非身份等均与登记一致；不代表独立审查平台真实运行。Creator case PR #247 已于 ContentOps main 合并，后续 #248 合并候选保留双方资产并统一入口；工程最终状态以两个 PR 的最新头和主分支回读为准。独立 Coding Agent 运行不可由 CI 或同会话模拟替代；文档发布与运行验收分开。真实运营实验仅在本人实际使用后形成结果，非本次文档验收的硬门槛；不可用无数据来否定策略，也不可用文档证明增长。
