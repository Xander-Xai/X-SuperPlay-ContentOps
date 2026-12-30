# 14 平台覆盖同步与常规内容生产工作流（2026-10-25）

> 状态：Research / Workflow Reference；**不是**已部署、已登录或已自动发布的声明。
> 权威边界：Strategy 控制平台状态；OPC-Blueprint 消费其清单和商业信号；执行仓库存放实际代码、凭证之外的制作产物及发布回执。
> 对齐口径：14 个 canonical platform ID，其中已采用运营组合 10 个、候选 4 个。见 [`Platform-Portfolio-Canonical-20261025.yaml`](../03-Execution/Platform-Portfolio-Canonical-20261025.yaml) 与 [平台覆盖与工作流审计](../03-Execution/Platform-Coverage-and-Workflow-Audit-20261025.md)。

## 统一内容生产契约

`Source Artifact（可追溯）→ Audience/Intent → Original Outline → Platform-native Adapter → Asset Build → Fact/License/Privacy QC → Human Publishing Gate → URL/Screenshot Receipt → 2h/24h/72h Metrics（可取得时）→ Weekly Learnings`

开源仓库只是构件或参考，不保证覆盖平台完整发布 API、自动登录、合规或账号资格。严禁 Cookie/Token 入库和绕过反爬与发布权限。表中「工作流」为**针对平台的人工可执行 SOP 设计**，不是声称所引第三方仓库能单独一键完成整条流程。

> **「既有执行仓」列已过期（2026-11-12）**：表中 `douyin-1024`、`xhs-FA`、`bilibili-matrix-skills`、`shipinhao-matrix-skills`、`X-SuperPlay-X-Growth-OS` 在已认证账户下已无法解析，执行仓已统一改指 `X-SuperPlay-ContentOps`。本表保留 2026-10-25 的历史快照；当前执行绑定以 [Platform Repository Registry](../03-Execution/Platform-Repository-Registry.yaml) 为准。

| ID | 平台 | Strategy 状态 | 常规内容形态 | 制作流程（人工发布门禁） | GitHub 开源参考 | 既有执行仓 ||---|---|---|---|---|---|---|
| `douyin` | 抖音 | Active | 结果导向短视频 | 真实效果/问题→三秒冲突→30–90 秒脚本→录屏/图表→配音字幕→9:16 视频→人工发布→留存复盘 | [`remotion-dev/remotion`](https://github.com/remotion-dev/remotion)、[`openai/whisper`](https://github.com/openai/whisper)、[`ffmpeg/ffmpeg`](https://github.com/ffmpeg/ffmpeg) | `Xander-Xai/douyin-1024` |
| `xiaohongshu` | 小红书 | Active | 可收藏图文教程 | 可验证技术→搜索问题词→标题封面→步骤图卡→风险/前后对照→人工发布→搜索/收藏复盘 | [`doocs/md`](https://github.com/doocs/md)、[`doocs/cose`](https://github.com/doocs/cose) | `Xander-Xai/xhs-FA` |
| `bilibili` | B站 | Active | 完整视频教程 | 可复现实验→教学大纲→录屏与演示→Remotion/FFmpeg 剪辑→Whisper 字幕→章节/封面→人工发布→观看留存复盘 | [`remotion-dev/remotion`](https://github.com/remotion-dev/remotion)、[`openai/whisper`](https://github.com/openai/whisper)、[`ffmpeg/ffmpeg`](https://github.com/ffmpeg/ffmpeg) | `Xander-Xai/bilibili-matrix-skills` |
| `wechat_channels` | 视频号 | Derived | 微信生态短视频 | 已验证视频素材→职场/业务角度短剪→9:16 字幕→微信关系语境文案→人工发布→转发/咨询信号 | [`ffmpeg/ffmpeg`](https://github.com/ffmpeg/ffmpeg)、[`openai/whisper`](https://github.com/openai/whisper) | `Xander-Xai/shipinhao-matrix-skills` |
| `wechat_official_account` | 公众号 | Derived | 方法论长文 | 真实案例/源码→Markdown 成稿→doocs/md 排版→引用/图表/QC→后台草稿→人工发布→阅读/咨询复盘 | [`doocs/md`](https://github.com/doocs/md)、[`doocs/cose`](https://github.com/doocs/cose) | `Xander-Xai/X-SuperPlay-ContentOps`（`scripts/gzh_deliver.py`；原 `gzh-Future-Intelligence` 已不可解析） |
| `zhihu` | 知乎 | Derived | 高意图问答 | 明确问题→先给结论→复现步骤与对比→来源链接→Markdown 格式整理→人工问答发布→搜索/追问复盘 | [`doocs/md`](https://github.com/doocs/md)、[`doocs/cose`](https://github.com/doocs/cose) | 待绑定 |
| `csdn` | CSDN | Derived | 工程问题解决文 | Issue/错误日志→环境/症状→根因→可运行代码与验证→Markdown→草稿核对→人工发布→搜索/复现反馈 | [`doocs/cose`](https://github.com/doocs/cose)、[`doocs/md`](https://github.com/doocs/md) | 待绑定 |
| `youtube` | YouTube | Experiment | 英文技术视频/Shorts | 经过验证的深度脚本→英文改写→录屏→Remotion/FFmpeg 剪辑→Whisper 字幕→缩略图/章节→人工发布→CTR/留存 | [`remotion-dev/remotion`](https://github.com/remotion-dev/remotion)、[`openai/whisper`](https://github.com/openai/whisper)、[`ffmpeg/ffmpeg`](https://github.com/ffmpeg/ffmpeg) | 待绑定 |
| `x` | X | Experiment | 英文技术 Thread | 72 小时内可验证动态/自有实验→一条核心洞察→原始截图/可视化→最多 3–4 条 Thread→人工发布→链接回执/互动复盘 | [`gitroomhq/postiz-app`](https://github.com/gitroomhq/postiz-app)、[`DIYgod/RSSHub`](https://github.com/DIYgod/RSSHub) | `Xander-Xai/X-SuperPlay-X-Growth-OS` |
| `github` | GitHub | Infrastructure | 可复现技术证据 | 源码/实验→README→环境与复现命令→测试→截图/数据出处→PR 人工审查→合并→Issue/Discussions 反馈 | [`microsoft/playwright`](https://github.com/microsoft/playwright)、[`openai/openai-cookbook`](https://github.com/openai/openai-cookbook) | 多仓库基础设施 |
| `juejin` | 稀土掘金 | Candidate / Technical Syndication | 技术实践文章 | GitHub 已验证实现→Markdown 教程→代码/边界→掘金格式适配→人工发布→技术问答与收藏 | [`doocs/cose`](https://github.com/doocs/cose)、[`doocs/md`](https://github.com/doocs/md) | 待绑定 |
| `linkedin` | LinkedIn | Candidate / Global Later | 英文专业案例 | 有许可的项目成果→挑战/方案/证据/限制→专业英文短帖或文章→人工发布→专业互动/线索 | [`gitroomhq/postiz-app`](https://github.com/gitroomhq/postiz-app)、[`doocs/md`](https://github.com/doocs/md) | 待绑定 |
| `reddit` | Reddit | Candidate / Signal Only | 社区原生讨论 | 社区规则阅读→查找问题→复现解决办法→非促销式原生回答→人工发帖→评论反馈记录 | [`DIYgod/RSSHub`](https://github.com/DIYgod/RSSHub)、[`n8n-io/n8n`](https://github.com/n8n-io/n8n) | 待绑定 |
| `tiktok` | TikTok | Candidate / Global Later | 英文短视频 | 验证过的视频 Hook→英文重写→国际受众演示→9:16 剪辑字幕→人工发布→留存/地域复盘 | [`remotion-dev/remotion`](https://github.com/remotion-dev/remotion)、[`openai/whisper`](https://github.com/openai/whisper)、[`ffmpeg/ffmpeg`](https://github.com/ffmpeg/ffmpeg) | 待绑定 |

## 开源候选证据与适用性筛选

- [remotion-dev/remotion](https://github.com/remotion-dev/remotion)：程序化视频/字幕图层/镜头模板；只承担渲染资产，不承担平台发布。商业场景须检查许可。
- [openai/whisper](https://github.com/openai/whisper)：音视频转录与字幕初稿；手工校对专有名词与技术数据。
- [ffmpeg/ffmpeg](https://github.com/ffmpeg/ffmpeg)：裁切、转码、封装、拼接；不解决脚本、选题与平台许可。
- [doocs/md](https://github.com/doocs/md)：Markdown→公众号样式、代码高亮/图表排版；可作为长文编辑入口。
- [doocs/cose](https://github.com/doocs/cose)：浏览器内文章同步候选，覆盖知乎、掘金、CSDN、公众号等**文章入口**，不等于支持短视频全链路；使用前审查扩展权限、草稿保存行为与平台规则。
- [gitroomhq/postiz-app](https://github.com/gitroomhq/postiz-app)：社媒排期/分发类候选，仅作架构或受支持账号路线研究；不声称所有平台可用。AGPL-3.0 许可需审查。
- [DIYgod/RSSHub](https://github.com/DIYgod/RSSHub)：公开内容情报源路由；遵守来源授权与频率限制。
- [n8n-io/n8n](https://github.com/n8n-io/n8n)：任务编排、人工审批与指标采集适配基础；需按许可证与平台 API 条款单独审查。
- [microsoft/playwright](https://github.com/microsoft/playwright)：技术 Demo/网站截图测试；不作为绕过平台自动化限制的依据。
- [openai/openai-cookbook](https://github.com/openai/openai-cookbook)：技术实验材料与可复现示例参考，不应直接转载为原创成果。

## 覆盖、排程和验收

- 覆盖集合：`douyin, xiaohongshu, bilibili, wechat_channels, wechat_official_account, zhihu, csdn, youtube, x, github, juejin, linkedin, reddit, tiktok`。现有 3 Active + 4 Derived + 2 Experiment + 1 Infrastructure 保持；4 个候选只建档，不强制发布。
- 统一命名：B站=Bilibili；公众号=WeChat Official Account；视频号=WeChat Channels；掘金=稀土掘金；X=Twitter。公众号和视频号不能合并成一个平台。
- 一条 Source 可派生多渠道，但各渠道独立 `publication_instance_id` 和发布回执；不能把稿件完成算已发布。
- 先在原有 Active 平台复用 SOP；其余仅形成「可触发」候选工作流；不要为齐平台数重复创造独立选题。
- 周复盘至少记录：实际工时、QC 结论、实际发布 URL、来源证据、完播/CTR/搜索/收藏（适用时）、有效提问与下一动作；收入和商机仍由 OPC-Blueprint 审核。
- 定期从 Strategy 统一 Registry 读取平台 ID 作两仓集合比较；数量一致但 ID 不同视为失败；新平台需经 Founder Review 才能晋级 Active。

## 推荐执行顺序

1. 优先复用既有有独立执行仓的平台（抖音、小红书、B站、视频号、公众号），以及 X 的 V0 半手动链路。
2. 知乎、CSDN 和 YouTube 先完成手工样例与平台规则校验，不宣称自动化已接通。
3. 稀土掘金、LinkedIn、Reddit、TikTok 只做候选登记；收到有证据的渠道触发信号后再投入产能。
