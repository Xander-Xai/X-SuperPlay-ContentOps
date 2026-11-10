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
