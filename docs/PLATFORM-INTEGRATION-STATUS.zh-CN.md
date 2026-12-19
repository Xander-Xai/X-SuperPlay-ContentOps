---

> 最后验证：2026-12-19——离线实包核对微博比较表达和公众号 HTML 引用（#315/#316）；不涉及平台操作或权限调整。
translation_of: docs/PLATFORM-INTEGRATION-STATUS.md
language: zh-CN
translation_status: synced
---

# 平台集成状态

[English](PLATFORM-INTEGRATION-STATUS.md) | 简体中文

> 本仓库在每个平台上实际能做什么。数据在
> [`config/registry/platforms.json`](../config/registry/platforms.json)；决策记录在
> [ADR-015](adr/ADR-015-platform-placeholders-and-content-bundle.md)。
> 一行说的是**本分支**的事实，永远不是组合策略。
>
> 最后按注册表重生成：2026-12-08，`main` 的 `7afd0c9d`——注册表仍为 9 行，
> 1 行 `INTEGRATED`（`x`）、8 行 `PLANNED`。
> 最后验证：2026-12-13（#259 合并后）。在 `main` 上复核 `delivery_gate.py` 与
> `content_kernel/handoff.py`；按权限分级的 blocker 与 approved Bundle 门禁与下文一致。
> 注册表仍为 9 行，1 个 `INTEGRATED`（`x`）、8 个 `PLANNED`；发布计数未变。此行记录
> squash 合并提交的 2026-12-13 日期，行为本身未变。
> 最后验证：2026-12-12——`src/contentops/platforms/delivery_gate.py` 现在按 blocker
> 撤销的权限分级：仅当 blocker 撤销 `PLATFORM_DELIVERY`/`EXTERNAL_WRITE` 时交付才拒绝，
> 仅影响生产的 blocker 记为 `required_conditions`，未知代码失败关闭；
> `content_kernel.handoff` 在结构规则之前检查 `bundle.status == approved`。
> 没有注册表行变化，发布计数也没有变化。
> 最后验证：2026-12-11（P0 安全分支）——所有图文交付路径在任何网络/浏览器动作前先授权，
> 视频上传端在消费者侧重新校验绑定且未过期的交付授权。没有注册表行变化，发布计数也没有变化。
> 最后验证：2026-12-08——复核注册表行并修正下方 Easel 固定版本身份；
> 没有注册表行变化，发布计数也没有变化。

## 如何读状态

| 状态 | 含义 | 前提 |
|---|---|---|
| `PLANNED` | 未绑定公开账号，也没有发布授权，即使已有传输通道 | 无（占位） |
| `INTEGRATED` | 本分支有平台专属代码，离线测试通过 | 代码 + 测试 |
| `TESTED` | 有一次真实本地运行并留下回执 | 代码 + 测试 + 运行 |
| `PILOT_READY` | 真的创建过平台草稿 | 上一条 + 草稿 |
| `PRODUCTION_ACCEPTED` | 真的发布过，并有回执记录 | 上一条 + URL + 人工审核 |

占位不是进展。`PLANNED` 不等于"已配置"，`INTEGRATED` 不等于"已发布"，
任何一行都不意味着账号访问、指标回收或发布授权。两条内容线都有交付运行器；
只有绑定真实账号且存在真实回执时，某一行才会升级。

## 九条注册表记录

| 平台 | 本地条目 | 流水线 | 本地状态 | 发布模式 | Easel 能力 | 阻断原因 |
|---|---|---|---|---|---|---|
| 抖音 | `douyin` | `VIDEO` | `PLANNED` | `NOT_IMPLEMENTED` | `UPSTREAM_DECLARED` | `ACCOUNT_NOT_PUBLIC`；上传器还需运营授权与抖音政策确认 |
| 小红书（视频） | `xiaohongshu_video` | `VIDEO` | `PLANNED` | `NOT_IMPLEMENTED` | `UPSTREAM_DECLARED` | `ACCOUNT_NOT_PUBLIC`、`RIGHTS_UNRESOLVED` |
| B站 | `bilibili` | `VIDEO` | `PLANNED` | `NOT_IMPLEMENTED` | `UPSTREAM_DECLARED` | `ACCOUNT_NOT_PUBLIC`、`PUBLISH_NOT_IMPLEMENTED`（公开计数可读入回执） |
| 视频号 | `shipinhao` | `VIDEO` | `PLANNED` | `NOT_IMPLEMENTED` | `UPSTREAM_DECLARED` | `ACCOUNT_NOT_PUBLIC` |
| 公众号 | `wechat_article` | `GZH_EDITORIAL` | `PLANNED` | `DRAFT_ONLY` | `UPSTREAM_DECLARED` | `ACCOUNT_NOT_PUBLIC`、`RIGHTS_UNRESOLVED`；`wechat_draft.py` 可停在草稿，适配器为 `VERIFY_ONLY` |
| X | `x` | `X_EDITORIAL` | `INTEGRATED` | `MANUAL_ONLY` | `ABSENT` | — |
| 知乎 | `zhihu` | `ARTICLE_EDITORIAL` | `PLANNED` | `NOT_IMPLEMENTED` | `UPSTREAM_DECLARED` | `PLATFORM_CODE_ABSENT`、`ACCOUNT_NOT_PUBLIC` |
| CSDN | `csdn` | `ARTICLE_EDITORIAL` | `PLANNED` | `NOT_IMPLEMENTED` | `ABSENT` | `PLATFORM_CODE_ABSENT`、`ACCOUNT_NOT_PUBLIC`、`EASEL_CAPABILITY_ABSENT` |
| YouTube | `youtube` | `VIDEO` | `PLANNED` | `NOT_IMPLEMENTED` | `ABSENT` | `ACCOUNT_NOT_PUBLIC`、`EASEL_CAPABILITY_ABSENT` |

`x` 是唯一非 `PLANNED` 的行，而且范围很窄：X 发帖闸门只打包并停在
`AWAITING_MANUAL_PUBLISH`。没有任何分支返回 `PUBLISHED`，`PublishMode.API` 直接抛出，
也不回收任何指标。这个闸门属于本仓库，不构成对其他任何 X 执行仓库的授权主张。

`PLATFORM_CODE_ABSENT` 现在是例外而不是常态：每条内容线都有交付运行器
（`video_deliver.py`、`platform_delivery.py`），`PLANNED` 由缺失的账号与未解决的权利
造成，而不是缺代码。仍没有平台专属代码的两行是知乎与 CSDN；CSDN 与 YouTube 另外还缺少
上游 Easel 能力。

## 跨平台计划（2026-11-16）

`scripts/platform_adapt.py plan` 把账号 DNA 与交付规格合并成「账号声明的每个平台各一行」：
需要的画幅、打包必须遵守的上限、主成片是否够用或需要二次成片、以及该账号的录屏策略。
它不改变上面任何一行状态——计划不是发布，本文件每一行仍然只报告平台上真实发生过的事，
而那是零。

输入就是本文件已经当作权威的两样东西：注册表（`config/registry/platforms.json`）管证据，
规格（`config/platforms/video-platforms.yaml`）管形状。两者不一致时保持可见：一个平台
可以有规格，同时仍然是 `PLANNED`。

## 图文交付渠道（不是注册表记录）

`config/platforms/graphic-platforms.yaml` 把图文线塑形并交接给七个平台。其中三个按设计
没有注册表记录 —— 交付渠道不是平台状态：

| 平台 | 注册表记录 | 渠道 |
|---|---|---|
| `wechat_article` | 有 | api、browser_bridge |
| `zhihu` | 有 | browser_bridge（无官方写接口，只保留已登录态桥） |
| `csdn` | 有 | browser_bridge |
| `x` | 有 | api、browser_bridge |
| `juejin` | **无** | browser_bridge |
| `toutiao` | **无** | browser_bridge |
| `weibo` | **无** | browser_bridge |
| `xiaohongshu_image` | **无** —— 记在 `excluded` 下 | — |

`xiaohongshu_image` 已于 2026-11-09 按运营指令移出注册表并排除出图文线：整个小红书平台
归 VIDEO 线。该排除记录在规格文件中，不是隐含约定。

## GitHub —— 证据基础设施，不是平台

GitHub **不**是 `platforms.json` 中的一行。它没有流水线、没有账号、也没有发布目标；
loader 要求三者都有值，写一行就等于强行填假值。GitHub 的角色改记在这里。

| 字段 | 取值 |
|---|---|
| 行类型 | `INFRASTRUCTURE` |
| 集成状态 | `NOT_APPLICABLE` —— 没有可集成的东西 |
| 发布目标 | `NOT_A_PUBLISH_TARGET` |
| 指标 | `NONE` |
| 本地代码 | 无；唯一关联是本仓库自身的 Git 历史与 CI |

## Easel 上游覆盖

Easel v0.3.0（当前生产固定版本，`bb3c8ff`；v0.2.1 为回滚树）声明支持若干平台的登录、
适配与发布。那是上游的陈述，不是本仓库已验证的能力。每条注册表记录现在携带
`easel_capability`：`UPSTREAM_DECLARED` 并给出上游 Skill 路径，或 `ABSENT`。
没有任何一行为 `verified_here: true`；宿主本身受门禁保护，其可用性取决于解释器已装的包
（已验证的 workbench venv 中为 `HOST_READY`；缺少宿主模块的解释器为 `HOST_BLOCKED`）。

| 覆盖情况 | 平台 |
|---|---|
| 上游已声明 | 抖音、小红书、B站、视频号、公众号、知乎 |
| 上游未覆盖 | CSDN、YouTube、X |
| 仅上游、组合之外 | 快手 —— 按设计不建本地行 |

九个平台中有六个被上游声明。这是关于 Easel 的事实，永远不是对九平台范围的限制：
CSDN、YouTube、X 是 ContentOps 自己的原生工作，不是需要被解释掉的缺口。ADR-016 让
Easel 成为生产基座，但上游声明仍然不会把本地平台抬到 `PLANNED` 之上。

## 重新生成与检查

```bash
python scripts/platforms.py check
python scripts/platforms.py list --json
python tests/test_platform_registry.py
```

新增一个平台 = 新增一行加它的证据，永远不是新增第二套生产系统。


## #219 共享文案（已合并）

已通过 PR #219（12f9065d）合并：接入同源文案及六平台离线打包，禁止平台草稿创建或发布；平台登记状态和发布数量不变。真实账号人工验收仍待完成，#211/#208 因此保持开放。

### 本地验收：保留比较符和引用（#315 / #316）

- 微博纯文本包保留带空格、不带空格的数学比较；真正的排版标签单独去掉。围栏代码、公式块或复杂 HTML 无法保真时留审阅阻断，先改用等义表达，不当成可发稿。
- 公众号本地 HTML 只把受支持的绝对 HTTP(S) 引用安全转成可点击链接，并保留可阅读的来源地址。空链接、相对地址与其他未支持形式不激活，保留可复核文本和提示。原生编辑器外链、账号和权限仍未核验；不解锁素材审核或发布。共享文案的既有严格字面路径不改。
- 参考 [CommonMark 原规范](https://spec.commonmark.org/spec#raw-html)、[Markdown 原作者说明](https://daringfireball.net/projects/markdown/syntax#autoescape)、[markdown-it 安全说明](https://github.com/markdown-it/markdown-it/blob/master/docs/safety.md)以及 [Markdown Nice 作者的脚注实践](https://product.mdnice.com/article/intro/battle-with-wechat/)。借鉴明确的格式边界和可阅读降级，不安装或引入这几个工具。
