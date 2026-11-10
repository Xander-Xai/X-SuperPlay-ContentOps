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
