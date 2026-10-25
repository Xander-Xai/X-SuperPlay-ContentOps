# 平台数据权限与指标可用性核查表（可复制）

> 目的：在接任何开源数据采集项目或自动化 API 之前，先核实账号可见的数据及合法采集途径。本表是核查清单，**不是“已授权”证明**。不得提交账号ID、访问令牌、Cookie、私信或后台截图原件到公开仓库。权限状态是针对某一真实账号和某一时点的，不是平台普遍事实。

## 1. 本次核查元信息

- 账号角色（不可识别的别名）：
- 平台：
- 核查时间与时区：
- 账号可访问的原生数据后台：
- 实际查询步骤（仅菜单，不要凭据）：
- 账号所显示的导出选项：
- 是否经过账号本人授权：`yes / no / unknown`
- 官方 API / OAuth scope（只填文档公开名称）：
- API 接口状态：`not_requested / pending / approved / rejected / not_applicable`
- 原生导出状态：`available / unavailable / unknown`
- 数据最小保留策略与权限撤销负责人：
- 非敏感依据/平台官方文档链接：

## 2. 平台覆盖矩阵（默认一律未验证）

| 平台 | 优先指标类型 | 原生后台核验 | 原生导出核验 | 官方 API 权限核验 | 下次行动 |
|---|---|---|---|---|---|
| X | 曝光、互动、主页点击、关注、链接点击 | unknown | unknown | unknown | 登录后核验 |
| YouTube | 曝光、CTR、时长、留存、回访 | unknown | unknown | unknown | Studio → Analytics |
| 抖音 | 播放、观看、粉丝、分享 | unknown | unknown | unknown | 创作者中心与开放平台双核验 |
| 小红书 | 阅读、收藏、搜索、粉丝 | unknown | unknown | unknown | 创作中心核验 |
| B站 | 曝光、观看时长、收藏、关注 | unknown | unknown | unknown | 创作中心核验 |
| 视频号 | 播放、转发、关注 | unknown | unknown | unknown | 视频号助手核验 |
| 公众号 | 内容阅读、分享、用户增长 | unknown | unknown | unknown | 开发者后台核对现行统计接口 |
| 知乎 | 阅读、收藏、追问 | unknown | unknown | unknown | 创作中心核验 |
| CSDN | 阅读、收藏、技术反馈 | unknown | unknown | unknown | 创作后台核验 |
| GitHub | Insights、Issue、Discussion、站外访问 | unknown | unknown | unknown | Repo Insights/授权范围核验 |

## 3. 单个平台的“取数 POC”验收

- [ ] 只能读取已授权账号自身数据，记录平台/账号别名/API scope 或手工后台路径
- [ ] 从官方数据来源得到至少一条**真实**作品指标，记录 `post_url/content_id/observed_at/timezone`
- [ ] 记录 `metric_definition_version`，区分曝光、覆盖、播放与阅读
- [ ] 记录 `T+24H/T+72H/T+7D`；若无法取准确时点，将该快照标为迟取，不伪造历史数值
- [ ] 记录 `organic / paid / mixed / unknown`；不混用不同分母
- [ ] 统一字段缺失是 `null + missing_reason`，真实 0 才写 0
- [ ] 不重复写入同一个 `metric_snapshot_id`；重复导出时报告冲突
- [ ] 禁止使用未获授权的 Cookie 抓取或绕过风控；不对第三方账号采集隐私
- [ ] API 使用费用、配额限制、权限撤回、速率限制与失败恢复均已评估
- [ ] 获得人工验收后才将此平台标记为可自动采集

## 4. 现成官方入口（核查时更新）

- [X Post Activity](https://business.x.com/en/help/campaign-measurement-and-analytics/tweet-activity-dashboard)
- [X 自动化政策](https://help.x.com/en/rules-and-policies/x-automation)
- [YouTube Studio Analytics](https://support.google.com/youtube/answer/9002587?hl=en)
- [YouTube Analytics API](https://developers.google.com/youtube/analytics/metrics)
- [抖音开放平台权限](https://open.douyin.com/platform/resource/docs/accession-guide/type-and-permission)
- [微信公众平台](https://mp.weixin.qq.com/)（账号内确认当前统计 API；旧样例可能失效）

若实际账号未开放功能，记录为 `unavailable`，不要以第三方 README 表述替代权限证据。
