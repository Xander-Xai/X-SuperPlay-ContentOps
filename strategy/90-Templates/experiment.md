# Experiment Template

```yaml
experiment_id: EXPERIMENT-YYYYMMDD-NNN
opportunity_ref: 
problem_refs: []
hypothesis: 
decision_question: 
experiment_type: content|user|technical|commercial|platform
independent_variable: 
control_or_baseline: 
sample_definition: 
minimum_sample: 
time_window: 
success_metric: 
success_threshold: 
stop_rule: 
budget_limit: 
owner: 
status: idea|queued|running|evidence-ready|validated|killed
content_refs: []
platform_refs: []
raw_evidence_refs: []
result_summary: 
limitations: 
decision_ref: 
created_at: YYYY-MM-DD
updated_at: YYYY-MM-DD
```

## 通过条件

- 变量、样本、窗口、基线和停止条件在实验开始前写明。
- 结果区分内容反应、需求行为和商业行为。
- 失败也要记录，不用补写结果来匹配假设。
