# 平台机制与来源追踪表

> 用途：把平台执行 Playbook 的关键假设绑定到可复核来源，避免把经验帖、固定“算法公式”或旧规则写成永久事实。  
> 最初整理：2026-09-28；X Original Content Rewards 条目复核：2026-11-10  
> 规则：发布前遇到平台资格、AI 标识、商业内容、自动化、支付/收益等高时效事项，必须回到官方页面或账号后台复核。

## 1. 来源等级

| 等级 | 来源 | 用途 |
|---|---|---|
| A | 平台官方帮助中心、规则、算法说明、创作者后台 | 执行与硬门禁 |
| B | 平台官方创作者教育/产品说明 | 内容策略与操作参考 |
| C | 监管披露、平台公开技术资料 | 机制背景 |
| D | 社区/媒体/经验帖 | 只能发现线索，不能单独证明算法或资格 |

## 2. 当前关键机制映射

| 平台 | 当前执行假设 | 来源入口 | 等级 | 执行含义 |
|---|---|---|---|---|
| 抖音 | 推荐不是固定“500→3000 流量池”公式；官方公开材料描述召回、排序和多种交互信号 | https://trust.douyin.com/algorithm/ | A | 用真实 Hook/观看/互动/后续信号做实验，不采用神秘固定阈值 |
| 小红书 | 搜索、传播、互动、点击等行为可作为内容发现/热点判断的重要线索；完整 Feed 权重不公开 | `04-Research/01_小红书自媒体制作深度调研.md` 与官方后台/规则页 | A/B | 优先问题关键词、可保存结构和搜索/收藏信号，不声称固定权重 |
| B站 | 推荐涉及观看、互动、搜索和负反馈等多类行为信号 | https://www.bilibili.com/blackboard/activity-gPIvOmhxbh.html | A | 深度内容同时观察点击、留存、收藏/投币/分享、搜索与回访 |
| 视频号 | 微信生态公开信息显示关系链推荐与算法推荐共同作用 | https://www.cac.gov.cn/2025-05/22/c_1749536203490537.htm | C | 不做抖音镜像，增加工作/关系/行业价值表达与微信承接 |
| 公众号 | 微信搜索/内容生态承担长期索引和关系承接；账号能力与流量主等资格以后台为准 | `04-Research/公众号推文制作流程与能力要求调研报告.md` | A/B | 作为 Owned Depth Hub，不承担唯一冷启动入口 |
| 知乎 | 官方创作者手册说明问答是平台代表性内容形态，并适合新创作者 | https://www.zhihu.com/knowledge-plan/manual | A | 从明确问题出发，优先可信回答而不是泛文章生产 |
| CSDN | 官方定位为开发者社区，平台适合技术教程、问题解决与开发者内容 | https://www.csdn.net/company/ | A/B | 只派生开发者会搜索、能复现的问题/代码/部署内容 |
| YouTube | 官方将内容表现归纳为 Appeal / Engagement / Satisfaction；Search 关注相关性与互动/质量 | https://support.google.com/youtube/answer/16559650?hl=en ; https://support.google.com/youtube/answer/9962575?hl=en | A | 重点看 CTR、前段留存、观看时长、满意度/回访与搜索意图 |
| X | 官方 For You 说明从关注网络和网络外召回内容，并基于持续训练的交互相关性排序 | https://help.x.com/en/resources/recommender-systems/for-you-home-timeline-recommendations | A | 做可讨论的 Finding/Benchmark/Build in Public，不采用单一权重公式 |

## 2.1 X Original Content Rewards 资格规则（2026-11-10 日期化复核）

| 规则 | 官方链接 | 等级 | 注意 |
|---|---|---|---|
| 资格：滚动 90 天 500,000 verified users Home Timeline impressions；回复曝光排除；500 verified followers；其他账户条件与审核 | https://help.x.com/en/using-x/original-content-rewards | A | 主帖普通曝光不等于进度条；用户自述的 102 / 665 尚未后台核验 |
| 合格曝光：Premium 首页唯一展示、至少 50% 内容可见；排除重复、付费/欺诈曝光 | https://help.x.com/en/using-x/original-content-rewards | A | 不反向推算单帖合格曝光；不把蓝 V 互动当直接分子 |
| 原创和奖励资格：不能低增值聚合、无原创转载、纯收益优化内容或自动方式创作/发布的作品 | https://help.x.com/en/using-x/original-content-rewards | A | 以人工原创与发布为默认；与一般自动发布规则区分 |
| 自动化：普通合规信息自动发布可允许，但不可非 API 网页脚本/自动低质互动；AI 自动回复须事先书面批准 | https://help.x.com/en/rules-and-policies/x-automation | A | **自动化允许 ≠ 原创奖励可计数** |
| 申请附加条件：地区清单、18+、账号状态/类型、合格 Premium 订阅、审核批准；非美 Stripe 与身份验证，支付门槛 $30/两周 | https://help.x.com/en/using-x/original-content-rewards | A | 官方当前列表包含新加坡/香港/澳门，未列中国大陆；观看者 Premium Basic 与创作者合格订阅不能混为一谈 |
| 进度条刷新周期 | 官方未公布固定 SLA | unknown | “通常延迟数小时”不能作为平台硬保证；靠时间戳快照观察 |

本表是来源索引，不取代 [X 运营阶段战略](../01-Strategy/X-Original-Content-Rewards-Growth-V1.md)。上述门槛、官方定义和账号真实状态应分别记录。

## 2.2 X 2026 年推荐与主页增长证据（2026-11-10）

| 证据 | 官方来源 | 运营含义 | 边界 |
|---|---|---|---|
| 2026-10-08 Phoenix 排序增强停留时间预测 | https://github.com/xai-org/x-algorithm | 可以测试有价值的前两行与可读结构 | 停留≠保证曝光，不能逆推固定权重 |
| 2026-10-13 Phoenix 检索训练覆盖读到结尾的内容 | https://github.com/xai-org/x-algorithm | 试验清楚、可读、值得看完的原创内容 | 并非“长帖自动增权” |
| For You 关注网络及网络外相关性推荐 | https://help.x.com/en/resources/recommender-systems/for-you-home-timeline-recommendations | 长期稳定相关受众的内容价值 | 推荐系统与合格曝光资格不是同一个计数指标 |
| Profile: 头像、封面、Bio；文案对话简洁、图片视频、1–2个相关标签 | https://business.x.com/en/basics/get-your-business-started-with-x | 主页5秒价值认知与原生包装 | 商业最佳实践不等于自然曝光算法权重 |
| 普通View Counts 可能包含主页/搜索/多次浏览 | https://help.x.com/en/using-x/view-counts | 普通View不等于独立人次，更不等于90天合格Q | 始终以 Creator Studio Q 为资格主指标 |

本仓 [X V1.1 完整 SOP](../01-Strategy/X-Original-Content-Rewards-Growth-V1.md) 专门区分70/20/10资源框架、50/35/15冲刺主帖主题与40/35/25长期AI Builder主题分类，不把它们混为一个统计分母。

## 3. 自动化与 GitHub 工具来源

| 能力 | 项目 | 用途 | 边界 |
|---|---|---|---|
| RSS 情报 | `DIYgod/RSSHub` | 聚合公开信息源 | Route 可用性需测试 |
| 页面变化 | `dgtlmoon/changedetection.io` | 官网、政策、Pricing、Changelog 监测 | 登录页/反爬页面需单独验证 |
| 编排 | `n8n-io/n8n` | schedule/webhook/status/retry/approval | 确定性任务优先，不把业务判断全交给 Agent |
| 海外分发 | `gitroomhq/postiz-app` | API/OAuth 优先的社媒分发候选 | 每个平台权限与发布能力单独核验 |
| 国内发布助手 | `dreammis/social-auto-upload` | 浏览器自动化发布候选 | 非官方自动化，必须 Human Approval、小批量验证并遵守平台规则 |

## 4. 证据债规则

每个 Playbook 的关键机制若没有 A/B/C 级来源，应标记：

```yaml
confidence: hypothesis
source_status: needs_verification
operational_use: experiment_only
```

不得把：

- 第三方“最佳发布时间”；
- 固定完播率阈值；
- 固定流量池层级；
- 每万播放固定收益；
- 未核验的地区/支付资格；

写成仓库硬规则。

## 5. 复核入口

更完整的平台规则、收益、地区、AI 标识与版权研究仍以：

`04-Research/AI自媒体平台层战略与规则收益调研报告.md`

为研究母文档；本表只负责把当前运行 Playbook 与证据入口连接起来。