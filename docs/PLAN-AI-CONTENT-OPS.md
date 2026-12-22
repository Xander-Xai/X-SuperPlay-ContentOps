# AI 内容制作与运营计划验收

> 状态 **PROPOSED** · 2026-12-22 · 仓库审阅基线 `ed4e23dc`，生产基线 `main` @ `dc1620d5`。
>
> 本轮核对 GitHub 项目、平台公开资料和仓库实现。下表的离线能力来自代码与既有测试，实账号结果仍需运营回执。动作边界、现行里程碑和状态由 [平台交付 Spec](SPEC-PLATFORM-DELIVERY-AUTOMATION.md) 管理。归档和分析结构沿用 [知识库与分析 Spec](SPEC-KNOWLEDGE-AND-ANALYTICS.md)。

## 1. 仓库验收与补齐顺序

| 环节 | 已有证据 | 计划补齐与通过条件 |
| --- | --- | --- |
| 选题和证据 | Editorial Ops 有信号、读者收件、候选排序；预研签批绑定意图、来源与内容边界 | **首篇即做。** AI 把读者问题、现有证据和已有作品组织成选题候选。作者选择一个任务，实测或第一手材料支持核心判断，列清楚适用范围和待验证处。来源或范围改动使旧签批失效 |
| 母稿和平台表达 | Bundle、ClaimLedger、账号语感样本、文案质检；图文平台已各有交付入口，X 有人工包 | **首篇即做。** 从同一事实底稿生成不同受众与形态的变体。记录作者的实测、判断和实质改写，人工抽核关键主张、引用、素材权利和平台实际版本。语感分只用于提示审阅 |
| 视频生产 | 视频规划、分镜、固定引擎、视频 QC、ASR 回查、分平台交付包 | **M4 提案。** 用经过验证的同一主题做一条视频，先跑一平台。验收技术 QC 与人工审片，检查关键画面对应口播、字幕术语和时序、音轨、音乐/肖像/合成素材权利及标注。实际上传后的手机预览与脱敏发布登记独立验证 |
| 排期与交接 | `graphic_daily.py`、`ops_brief.py`、账号锁、草稿防重和回执 | **M1–M3 提案。** 让现有日报能指出审核人、当前动作和超时后由谁对账。平台原生预览核对标题、首屏、配图/字幕、声明及账号。待审核、草稿回读、人工发布、URL 登记分别有证据。一项通道未知时停止那一项并对账 |
| 评论与反馈 | Editorial Inbox 的脱敏输入、人工晋升选题和经确认的 OPC 交接；X 可起草回复 | **首篇采样，M5 验收。** 从真实问题中提炼一条有来源的选题或改进候选。引用、回复与线索转交沿用人工确认。公开更正由人操作，并让发布版本、归档和下次复用状态同步 |
| 指标与实验 | 既有平台/X learning loop、视频取数和覆盖审计、Editorial Experiments | **首篇记取数依据，M5 验收。** 区分自然/付费、平台原生定义、统计时点、覆盖和缺失。用一个同口径问题复盘，交付可追溯的证据和一个下一轮试验；样本不足时写明。记录人工活跃分钟、修订和可获得的实际成本 |
| AI 工作流质量 | 人审、事实与权利门禁、CLI 回执和相关离线测试 | **在重复发布前补评估集。** 将实际退稿原因和成功案例脱敏后做回归。比较事实准确性、平台适配、人工修订时间和变化成本。受限动作误触发、重大事实无证据、错误声明和虚构发布结果视为硬失败 |

仓库依据见 [编辑运营](EDITORIAL-OPS.md)、[预研](PRECOPY-RESEARCH.md)、[双线矩阵](DUAL-LINE-PLATFORM-MATRIX.md)、[视频质检](QUALITY-STANDARD.zh-CN.md)、[ASR 回查](ASR-BACKCHECK.md)、[草稿防重](../src/contentops/platforms/draft_attempts.py)、[图文日报](../scripts/graphic_operations.py)、[语感样本](../scripts/collect_style_sample.py) 和 [指标口径](PLATFORM-LOCAL-LEARNING-LOOP.md)。

## 2. GitHub 对标与采用决定

| 项目 | 可核对的做法 | 在 ContentOps 的采用点 |
| --- | --- | --- |
| Postiz | 统一发布日历、渠道变体和发布结果回看 | 借鉴按作品和渠道查看当前状态，将排期、负责人、审核阻断和对账指向现有日报。外部写入继续使用仓库现行的单平台通道。 [GitHub](https://github.com/gitroomhq/postiz-app) · [上手文档](https://github.com/gitroomhq/postiz-docs/blob/main/general/quickstart.mdx) |
| Mixpost | 日历、平台变体、可复用模板，仓库为 Lite 版 | 复用经审核的版式与预览标准；用同源输入检查两种原生交付物。功能可用性按 Lite/商业版与具体账号核验。 [GitHub README](https://github.com/inovector/mixpost/blob/main/README.md) |
| Wechatsync | 浏览器登录态上的多平台交接，接口有平台差异 | 保留现有适配层，新增平台或动作前按平台、账号、动作验证。工具返回成功后再查看平台实际草稿与显示状态。 [GitHub](https://github.com/wechatsync/Wechatsync/blob/v2/README.md) |
| n8n 与 Promptfoo | n8n 将指定工具调用挂起供人审查，并以样例回放工作流；Promptfoo 支持结果断言 | 用仓库既有 CLI/测试承接同样的思路：真实副作用前等待可核对的人审，固定样例验证稿件、决策与回执。报告候选版本差异。 [n8n 人审](https://docs.n8n.io/build/integrate-ai/ai-examples/human-in-the-loop-for-tools/) · [n8n 评估](https://github.com/n8n-io/n8n-docs/blob/main/docs/build/integrate-ai/test-and-improve-ai-workflows/run-quick-evaluations.md) · [Promptfoo 断言](https://github.com/promptfoo/promptfoo/blob/main/site/docs/configuration/expected-outputs/index.md) |
| GrowthBook | 实验指标和护栏定义，检查实际分流比例异常 | 有平台原生随机分流证据时才按受控试验解读。自然分发的分组先作为描述性观察，沿用既有同群组指标与证据不足判定。 [GitHub](https://github.com/growthbook/growthbook) · [实验诊断](https://docs.growthbook.io/guides-for-agents/investigate-sample-ratio-mismatch) |

这些项目为当前交接、预览、评估和复盘提供设计参考。首轮使用现有脚本和记录验证收益，共享排期、集中采数和额外工作流服务按真实瓶颈立项。

## 3. 平台创作与取数检查

以下覆盖双线配置中的七个图文目标与六个视频目标。**来源支持平台规则或功能，创作切角和建议指标属于待账号验证的运营假设。** 所有指标以账号实际可见、允许使用的原生数据为准。活动指南仅适用于对应活动。按场景核对 AIGC、原创、演绎、营销和转载声明，保存素材来源与平台回读；中国短视频验收还要覆盖实际发布界面的类别标注。 [生成合成内容标识办法](https://www.cac.gov.cn/2025-03/14/c_1743654684782215.htm) · [短视频内容标注部署](https://www.cac.gov.cn/2026-05/12/c_1780328273038196.htm)

| 平台 | 发布包与编辑检查 | 首选观察与来源 |
| --- | --- | --- |
| 微信公众号 | 作者交付亲测和个人判断，AI 辅助整理、校对和版式；作者核对标题、摘要、首屏、配图与声明，确认当前账号下草稿交接方式符合规则后才验证该方式 | 原生阅读及已开放的读完、分享或收藏字段，按后台实际定义登记。公开依据为微信团队答复和行业协会转载的来源标注公告；确切账号权限与界面待试点核对。 [微信团队答复](https://www.thepaper.cn/newsDetail_forward_32934993) · [来源标注公告](https://www.cnsa.cn/art/2026/5/15/art_1957_48808.html) |
| 知乎 | 回答先对准一个真实问题，给出结论、适用条件和实证。系统性叙述使用独立文章；问答作为内容形态备选，单独验收交接路径 | 分开比较回答与文章的阅读、收藏或有效追问。 [官方创作者手册](https://www.zhihu.com/knowledge-plan/manual) · [科技创作者指南](https://event.zhihu.com/tech-creator-guide/) |
| CSDN | 技术稿附环境版本、可复现步骤、结果和踩坑说明。引用代码、截图和素材时检查归属与许可 | 观察阅读、收藏与有效复现反馈。官方实战征文作为编辑参考。 [CSDN 博客团队实战征文](https://blog.csdn.net/blogdevteam/article/details/172163178) |
| 掘金 | 聚焦一个可复现开发问题，展示方案取舍、环境和结果；跨平台复用前复核所选活动的首发资格 | 观察同主题收藏和有效讨论。引文中的首发和技术体裁要求只适用于该活动。 [掘金官方活动说明](https://juejin.cn/post/7434698783642583059) |
| 头条号 | 把技术结论转成普通读者可理解的场景，标题与正文一致。单独确认账号原创权益和内容资格；官方规则列出 AI 创作内容不可声明原创 | 观察平台给出的阅读与评论，原生声明以发布界面确认。 [头条创作者帮助中心](https://baike.toutiao.com/detail/242/243/0) |
| 微博 | 一条动态围绕一个可证实观点，保留图示来源；核对 feed 与原生文章入口，以及适用的 AI 声明 | 使用可取得的阅读或互动，抽样分析真实追问。 [微博社区公约](https://service.account.weibo.com/h5/roles/gongyue) · [微博标识治理公示](https://weibo.com/2/detail/5338014710762639) |
| X | 首条表达一个判断或结果。必要时用原生图表或短线程，中文和英文账号分别适配，经人工发布 | 按账号、格式及窗口观察曝光、互动或实际点击；人工输入。 [X 官方运营简表](https://business.x.com/content/dam/business-twitter/resources/x-downloadable-guides/build-your-presence-on-x-one-sheet.pdf) |
| 抖音 | 单主题短视频，尽早展示真实结果，竖屏预览检查字幕可读性及内容标识 | 先看账号的原生观看表现，再决定是否测试开头。 [抖音标识使用规范](https://trust.douyin.com/article/7151778480801102) · [创作者数据中心说明](https://www.douyin.com/video/7199486330609356087) |
| 微信视频号 | 手机端核对封面、字幕、音乐和肖像权利、原创与标识选项，草稿能力按账号和动作单独验收 | 优先回收账号能取得的观看与分享指标，具体字段仍待后台核对。 [视频号白皮书发布报道](https://www.digitalchina.gov.cn/2024/xwzx/szkx/202408/t20240809_4873649.htm) · [短视频内容标注部署](https://www.cac.gov.cn/2026-05/12/c_1780328273038196.htm) |
| 小红书（视频） | 以可复现的具体使用场景组织封面和视频，说明效果与条件，核对 AI 使用声明 | 观看、收藏与有效问题可作为下一轮选题信号；自然流量字段待后台核对。 [小红书 AI 治理公告转载](https://www.sina.cn/news/detail/5292329809478069.html) |
| B站 | 过程和论据完整的拆解，检查字幕、重点章节与创作声明 | 观察可取得的观看时长、收藏和针对过程的问题。 [B站 AI 标识公告](https://www.bilibili.com/opus/1106496554576904197) |
| 快手 | 展示真实场景与结果，按作品分析反馈选一个内容或封面变量，核对发布标注 | 留存平台作品分析的可用字段和定义。 [快手帮助中心](https://www.kuaishou.com/help/feedback/2732?categoryId=2714&subCategoryId=2716) · [短视频内容标注部署](https://www.cac.gov.cn/2026-05/12/c_1780328273038196.htm) |
| YouTube Shorts | 原生短视频包校对标题、字幕和画面；逼真的重大改动或合成按官方场景判断是否披露 | 分开存 Views 与 Engaged views，留存定义版本；可用时另记 Stayed to watch。 [观看量口径](https://support.google.com/youtube/thread/333869549) · [内容表现](https://support.google.com/youtube/answer/12220281) · [合成披露](https://support.google.com/youtube/answer/14328491) |

标题字数、开头秒数、发布频率和发布时间都用账号自己的同口径观测验证。候选文案可用同一事实底稿比较，未经人审的算法猜测不进入平台门禁。

## 4. 分阶段验收

| 阶段 | 退出证据 |
| --- | --- |
| **P0 · 先交付一篇** | 在 [#382](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/382) 的授权范围内，先固定单篇实测、来源、作者判断、声明检查，以及发布界面与账号适用的交接方式。先核当前后台条款、能力及素材权利。草稿接口若适用且已获授权，保留真实草稿回读和重放证据。当适用性无法确认时，保全原生人工交接包，在 Issue 中提出经 Owner 决策的试点调整，M1 自动草稿相关项保持待实证。涉及旧 GZH 归档源时，应用 [#56 权利审计](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/56) 的单独清权边界 |
| **P1 · 从作品验证到运营验证** | 作者实际发布后另行登记 URL 和公开版本，完成知识 Spec 的 K0。到期采一个已定义的原生指标或登记不可取得的原因；人工挑一个真实读者问题进入既有 Inbox。复盘给出有证据的下一选题或单变量假设。用 [#296](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/296) 做 X/知乎同源原生物对照时，X 与知乎的实账号证据仍按交付 Spec 各自阶段归档 |
| **P2 · 真视频与质量回归** | 从已验证内容中选择一条可呈现的真实过程，按 M4 审片及人工交接。将至少一条真实退稿和一条通过案例脱敏入库，用于变更前后复测。补充合成样例覆盖无证据主张、混用账号与语言、素材或声明遗漏、签批后版本变化、结果未知的重试、晚到及缺失指标 |
| **P3 · 可重复的多渠道运营** | 按 M5 实测队列、已授权的数据路径、复盘和下一轮实验。以人工活跃时间和人工改稿量变化衡量 AI 收益，同时检查事实、权利、声明和平台预览质量。应用发布版本、指标与归档对账的验收。M6 保留为在实际通过之后评估的角色配置 |

一次试点的证据链以作品 ID、发布变体、目标账号与操作、源码版本、审核与实际结果引用串接。报告标明离线验证、账号回读、实帖和观察窗覆盖四类证据；缺证按原有状态记 `NOT_RUN` 或阻断原因。GitHub Issue 继续记录当前执行状态，本文提供立项和验收依据。
