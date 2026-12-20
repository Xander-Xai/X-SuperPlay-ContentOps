# ContentOps：线下运行时与平台交付研究快照 · 2026-12-20

历史技术研究归档。ContentOps 基线 [main 1d1d78d](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/commit/1d1d78def970f4dc62b6d1c6e6362f7e3d8bde7e)，上游 Easel 固定 [bb3c8ff](https://github.com/ZJU-REAL/Easel/commit/bb3c8ff0463f36c202454d74171682ba6e470cb1)。未安装或迁移工作流、未切换引擎、未启动账号自动化。本表是公开许可/接口的时间快照，不能视作个人账号已经具备权限。

## Easel 和外层调度

- [固定能力图](https://github.com/ZJU-REAL/Easel/blob/bb3c8ff0463f36c202454d74171682ba6e470cb1/docs/skill-function-mapping.md)和文件逐项核到 114 份声明（创作52、分发准备20、策划16、复盘11、发现9、通用6），不是安装或通过 114 项。本仓视频装配真消费固定 Easel，不需要 OpenClaw。Orca 是[派工与宿主 Agent 的外层](https://orca.dev/docs/bots)，不能代替渲染引擎、内容审批或账号权限。鉴于现在只是评估，没有切换默认工具。
- 本仓实际调用：视频合成；公众号 gzh-design 校验/包装 HTML；图卡有 render/audit 接线但当前固定云浏览器实跑未证；旧 Edge 配音只是条件调用且未执行联网；分镜能读取配置和绑定指引，不等于按需宿主创作已验。证据、权利、版本、审批与交付由 ContentOps 保持唯一责任。公众号校验曾用公开自制 HTML 校对 13 个正文标记；去掉运行时而不改入口会 exit 4。独立 HTML 预览不等于原生粘贴；[gzh-design 独立许可证](https://github.com/ZJU-REAL/Easel/blob/bb3c8ff0463f36c202454d74171682ba6e470cb1/skills/builtin/gzh-design/LICENSE)不可混同仓根许可或视为可整包搬运。
- **同输入消融**：四镜、单旁白、无音乐的自制样段，固定 Easel（不启动 OpenClaw）和独立 FFmpeg/libass 都实出 24.4 秒、732 画帧、12 个实声时间窗，两个文件字节不相同；只去除引擎、不改入口则无产物。复杂多轨 A 组画轨 8 秒/240 帧而横竖 AAC 约 6.677/7.637 秒；简单单步 FFmpeg 也缺尾。按合同分轨定长归一后，两个画幅均实际 8 秒和 240 帧，按时保住尾部音乐及音效，未以已丢声音的静音增补冒充尾部。相关边界/窄修复已在 [#376](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/376)、[#377](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/377)。不从这个夹具外推到真实听感或所有合法媒体。
- **可借、尚未正式接入**：公开技术 PDF 的分页证据→图表→分镜，[paper-explainer](https://github.com/ZJU-REAL/Easel/tree/bb3c8ff0463f36c202454d74171682ba6e470cb1/skills/builtin/paper-explainer) 真取过文字/位图；矢量图和纯图片 OCR 未通过，合法素材、事实和页码应接已有账本。用 [video-reframe](https://github.com/ZJU-REAL/Easel/blob/bb3c8ff0463f36c202454d74171682ba6e470cb1/skills/builtin/video-reframe/SKILL.md) 的几何变体也不能代表专业构图；只借逐镜人审的检查结构，不搬整套 SDK、模板、素材、账号工具。删除引擎前须验证真实入口、画面和多轨、横竖字幕/小屏、公众号 HTML、权利、失效与回退，不从 20 秒样段推断可删。

## 13 个交付目标

按[平台注册](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/1d1d78def970f4dc62b6d1c6e6362f7e3d8bde7e/config/registry/platforms.json)、[图文规格](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/1d1d78def970f4dc62b6d1c6e6362f7e3d8bde7e/config/platforms/graphic-platforms.yaml)和[视频规格](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/1d1d78def970f4dc62b6d1c6e6362f7e3d8bde7e/config/platforms/video-platforms.yaml)，为 7 图文＋6 视频（9 个注册＋4 个仅交付规格）。只比较各平台自有能力；仓库没有任一平台通过完整自动公开发布。

| 目标 | 能生成和能实际交付的边界 | 一手资料 |
|---|---|---|
| X 图文 | 目前人工发布；普通帖、草稿、Article 不是同一权限、费用或内容格式 | [Posts](https://docs.x.com/x-api/posts/create-or-edit-post)、[Articles](https://docs.x.com/x-api/articles/introduction)、[自动化规则](https://help.x.com/en/rules-and-policies/x-automation) |
| 知乎图文 | 定向官方接口可研究文章、提问、想法；本地草稿不是平台草稿；回答仍用本人原生路径 | [ZhihuSync](https://github.com/zhihu/ZhihuSync)、[开放平台](https://developer.zhihu.com/) |
| 微信公众号 | 只优先验证获授权的单篇草稿及回读；异步公开发布与群发另算权限 | [草稿](https://developers.weixin.qq.com/doc/service/api/draftbox/draftmanage/api_draft_add)、[异步发布](https://developers.weixin.qq.com/doc/service/api/public/api_freepublish_submit) |
| CSDN | 普通技术稿本地适配、真人编辑；官方同步工具从已发 CSDN 文章开始，不能外推普通账户通用写稿 | [官方创作](https://gitcode.csdn.net/6aa0d19d1a35784c842039e8.html)、[同步入口](https://sync.csdn.net/) |
| 掘金 | 当前仅交付规格；普通技术文原生验，AI MCP 专门发布的前端作品不是普通稿 | [创作者中心](https://juejin.cn/creator/home)、[AI 作品指南](https://aicoding.juejin.cn/post/7506466734702968847) |
| 今日头条 | 当前仅交付规格；机构内容源窄例不适用于普通稿；不套用公众号 HTML | [创作指引](https://baike.toutiao.com/detail/211/212/214)、[内容源条件](https://baike.toutiao.com/detail/242/248/0) |
| 微博 | 当前仅交付规格；第三方链接分享不是通用原生图文写入 | [官方分享接口](https://open.weibo.com/wiki/2/statuses/share) |
| 抖音 | 每次代理创作应使创作者明确感知，上传 ID 不叫平台草稿，提交后仍有审核 | [官方创建接口](https://open.douyin.com/platform/resource/docs/openapi/video-management/douyin/create/create-video/) |
| B 站 | 账号、应用、UP 授权、送审分别核；官方存在接口不是本账号通过 | [开放平台](https://open.bilibili.com/doc/)、[官方示例](https://github.com/bilibili-openplatform/demo) |
| 微信视频号 | 正式交接走本人原生界面；未证普通账号有通用写入 | [视频号助手](https://channels.weixin.qq.com/login) |
| 小红书 | 保持视频；新普通创作者用人工末端，已有获准合作方 SDK 仅移交媒体，不能当自动发稿 | [开放平台](https://agora.xiaohongshu.com/)、[Share SDK](https://agora.xiaohongshu.com/doc/js) |
| YouTube | 潜在 API 试点；账户、审查及可见性必须现时确认和显式指定 | [videos.insert](https://developers.google.com/youtube/data/reference/rest/v3/videos/insert)、[官方变更记录](https://developers.google.com/youtube/data/revision_history) |
| 快手 | 当前仅交付规格；开放接口不证明个人账号已开通/编辑器试过 | [官方开放平台](https://open.kuaishou.com/) |

生产拆成「可打开本地成品」「受权编辑器/草稿」「人审核并公开」「真实回执和运营反馈」。未获新授权不调用平台写入或费用接口；原生和人工验证不得由 CI 或上传 ID 代替。适用时查[生成合成内容标识](https://www.cac.gov.cn/2025-03/14/c_1743654684782215.htm)和目标平台的最新规则。
