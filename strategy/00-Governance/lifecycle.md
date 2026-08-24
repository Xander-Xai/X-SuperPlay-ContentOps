# Lifecycle and Evidence Gates

状态表示工作当前处于什么阶段，不表示该阶段一定成功。没有必要证据时不得向前转移。

## 通用状态

```text
idea → screened → queued → running → evidence-ready
                         ↘ rejected
evidence-ready → validated → productized
evidence-ready → killed
```

## 最小状态要求

| 状态 | 必须具备 | 允许的下一步 |
|---|---|---|
| `idea` | 一句话想法和提出日期 | `screened`、`rejected` |
| `screened` | 用户/场景、价值假设、风险和粗略成本 | `queued`、`rejected` |
| `queued` | owner、优先级、目标日期和资源预算 | `running`、`rejected` |
| `running` | 实验假设、变量、样本、指标和记录位置 | `evidence-ready`、`killed` |
| `evidence-ready` | 原始数据、来源、限制和复盘草稿 | `validated`、`killed` |
| `validated` | 明确的用户行为/价值证据和下一步决策 | `productized`、`killed` |
| `productized` | 可复用交付物、依赖、成本、维护人和风险 | 迭代或归档 |
| `rejected` / `killed` | 原因、证据和复查条件 | 重新提出新记录，不覆盖旧记录 |

## 发布门禁

每个公开版本至少需要：

- `source_refs` 或明确标注为个人假设；
- 素材、字体、音乐、人物、截图和第三方内容的权利状态；
- AI 生成/重大改动和商业关系的披露状态；
- 内容版本、账号、平台、发布时间和作品/草稿回执；
- 人工批准记录；
- 首轮数据和限制说明。

## 失效和回滚

平台规则、资格、来源页面或用户同意发生变化时，相关记录进入 `stale` 或 `review-required`，不能静默沿用。已发布内容需要修订时，保留旧版本和原因，不覆盖历史证据。
