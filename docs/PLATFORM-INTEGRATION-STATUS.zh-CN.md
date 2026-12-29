---

> 2026-12-22 · 图文七平台均支持双账号，共 14 个计划目标。Owner 确认 X 中文账号 `x-superplay-1024` 对应 `XanderShi_`，英文账号 `x-superplay-future-intelligence` 对应 `Xandersenai`。`x-superplay-english` 仅作 X 兼容别名，按 handle 查询归到 1024。真实验收仍为 `NOT_RUN`，视频双账号另列 `PLANNED`，小红书仅限视频。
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
> 最后验证：2026-12-29（`feat/522-local-ops-dual-drafts`，PR #527；Refs #522, #251）。新增只读本地运营与双草稿箱对账视图（`src/contentops/platforms/dual_draft_view.py` 与 `scripts/dual_draft_view.py`），逐行标注 `data_source`（`manual_backfill` / `platform_readback` / `cache` / `unknown`）、账号隔离、URL 规范化冲突、版本不一致与只读 `draft_attempts` 标记扫描，不自动重试、不联网、不改注册表。注册表状态（`1 INTEGRATED / 8 PLANNED`）与真实平台执行/回读（`NOT_RUN`）不变。
> 最后验证：2026-12-29（`feat/520-unified-platform-matrix`，PR #526；Refs #520, #251）。新增只读统一平台矩阵视图（`src/contentops/platforms/unified_matrix.py` 与 `scripts/platform_matrix.py`），合并 `graphic_specs.capability_matrix()`、`video_specs.capability_matrix()`、原始平台 YAML（含 `publish_semantics` 与 `supports_draft`）及 `config/registry/platforms.json`，输出 14 行（8 图文含 X 拆分 `x_short_post`/`x_article` + 6 视频）及 4 项排除平台。显式标注未登记通道、立即发布风险、未验证草稿路径、账号绑定差异与未验证结果声明，不修改注册表。注册表状态（`1 INTEGRATED / 8 PLANNED`）与真实平台执行/回读（`NOT_RUN`）不变。
> 最后验证：2026-12-28（历史 X 草稿对账防护；实跑状态仍为 `NOT_RUN`。）
> 最后验证：2026-12-27。VIDEO 注册项共用平台适配、STRICT 制作和本地交接。B站指标仍独立；没有任何视频目标因此取得外部草稿通道。B站原生横版须作为独立审过的外部选择提供；本片未新增渲染器或实际 16:9 媒体，原生横版端到端渲染仍未验证，门禁未放宽。
> 最后验证：2026-12-27（主线同步至 `origin/main` @ `d3f7fb43`：保留 #441 ASR 外发/成本授权、#442 合成锁/恢复、#443 图文视觉证据与 #444 Easel 运行时安全）。注册表平台状态与实跑回读 `NOT_RUN` 未变；未执行真实平台交付。
> 最后验证：2026-12-26（#424 复切，基于 `main` @ `176973ae`；Refs #253 #255 #295，承接 #421 剩余图文条款）。声明 `visual_evidence_required` 的当前图文 brief 执行逐图 role/origin/ALT/AIGC/权利/位置契约，把图片与权利文档字节绑定进文案审核和回执（`visual_binding`），交付前须有已绑定回执（未绑定的本地回执进入 `RECONCILE_DELIVERY`，不会升级）。Studio 预览检查兼容 Windows 换行；真实平台交付仍为 `NOT_RUN`。
> 最后验证：2026-12-26（`feat/graphic-account-isolation-image-strategy`，基于 `main` @ `bf1a62f2`）。`graphic-platforms.yaml` 移除未使用的 `wechatsync:weixin` 与 `tweepy:api-v2` 通道；公众号 `wechatpy:draft` 改为 `account_credential_slot`；注册表公众号行以 `gzh_deliver.py` 为草稿入口；图文交付按账号解析浏览器 profile 并核对登录身份。注册表状态（`1 INTEGRATED / 8 PLANNED`）与实跑回读（`NOT_RUN`）不变。
> 最后验证：2026-12-26。本地视频规划按 FFprobe 精确主显示视频流的显示比例（排除附着封面图与定时缩略图），计入像素宽高比和旋转，未知画幅或仅有附着图的文件阻断。旧交付包缺当前画幅证据时须重打包。平台规则未变；未执行账号原生检查、上传或发布。
> 最后验证：2026-12-24（`feat/x-articles-wechatsync-draft`，PR #420）。X Articles 长文新增 `wechatsync:x` 仅草稿同步通道（`draft_only: true`，含防重与回读，绝不发布），短推文仍为 `MANUAL_ONLY`；`graphic-platforms.yaml` 新增 `rules_provenance` 时效与 `compliance` 合规台账；新增只读 `platform_delivery.py health` 预检；知乎区分 `native_format: markdown` 与 `sync_input_format: html`；微博补齐标题/代码/表格渲染与正文内联图预上传；CSDN/知乎表格改为移动端列表并收紧正文容器图片回读；掘金使用 `.runtime/juejin-browser`；WeChatSync 校验扩展 `>= 2.0.11`。注册表状态（1 `INTEGRATED` / 8 `PLANNED`）与实账号未回读边界（`NOT_RUN`）不变。
> 最后验证：2026-12-22，`main` @ `b23c3870`。注册表仍为 9 行：1 `INTEGRATED`（`x`）/ 8 `PLANNED`。`wechatsync:x` 的 `draft_only` 为 false（`NO_DRAFT_CHANNEL`）。掘金通道是 `playwright:juejin`。实账号回读为 `NOT_RUN`。
>
> 最后验证：2026-12-21，`main` 基线 `07f10311`。知乎与 CSDN 已有平台专属交付代码（`zhihu_deliver.py`、`csdn_deliver.py`）；注册表仍为 9 行、状态仍为 `PLANNED`（`ACCOUNT_NOT_PUBLIC`），发布计数仍为 0。`PLATFORM_CODE_ABSENT` 不再用于这两行。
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
| 公众号 | `wechat_article` | `GZH_EDITORIAL` | `PLANNED` | `DRAFT_ONLY` | `UPSTREAM_DECLARED` | `ACCOUNT_NOT_PUBLIC`、`RIGHTS_UNRESOLVED`，`gzh_deliver.py` 停在草稿回读，外部运行时诊断为 `VERIFY_ONLY` |
| X | `x` | `X_EDITORIAL` | `INTEGRATED` | `MANUAL_ONLY` | `ABSENT` | — |
| 知乎 | `zhihu` | `ARTICLE_EDITORIAL` | `PLANNED` | `DRAFT_ONLY` | `UPSTREAM_DECLARED` | `ACCOUNT_NOT_PUBLIC`；代码在 `zhihu_deliver.py`，无已提交脱敏回执 |
| CSDN | `csdn` | `ARTICLE_EDITORIAL` | `PLANNED` | `DRAFT_ONLY` | `ABSENT` | `ACCOUNT_NOT_PUBLIC`、`EASEL_CAPABILITY_ABSENT`；代码在 `csdn_deliver.py`，无已提交脱敏回执 |
| YouTube | `youtube` | `VIDEO` | `PLANNED` | `NOT_IMPLEMENTED` | `ABSENT` | `ACCOUNT_NOT_PUBLIC`、`EASEL_CAPABILITY_ABSENT` |

`x` 是唯一非 `PLANNED` 的行，而且范围很窄：X 发帖闸门只打包并停在
`AWAITING_MANUAL_PUBLISH`。没有任何分支返回 `PUBLISHED`，`PublishMode.API` 直接抛出，
也不回收任何指标。这个闸门属于本仓库，不构成对其他任何 X 执行仓库的授权主张。

`PLATFORM_CODE_ABSENT` 不再用于知乎或 CSDN：两行都有交付脚本和离线测试。它们仍是 `PLANNED`，因为没有绑定公开账号，也没有已提交的脱敏草稿回执。发布计数仍是 0。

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

| 平台 | 注册表记录 | 权威入口 | 通道 | 允许账号 |
|---|---|---|---|---|
| `wechat_article` | 有，`PLANNED` | `scripts/gzh_deliver.py` | `wechatpy:draft` | `x-superplay-future-intelligence`、`x-superplay-1024` |
| `zhihu` | 有，`PLANNED` | `scripts/zhihu_deliver.py` | `wechatsync:zhihu` | `x-superplay-future-intelligence`、`x-superplay-1024` |
| `csdn` | 有，`PLANNED` | `scripts/csdn_deliver.py` | `wechatsync:csdn` | `x-superplay-future-intelligence`、`x-superplay-1024` |
| `x` | 有，`INTEGRATED`，`MANUAL_ONLY` | `scripts/x_deliver.py`、`scripts/x_longform.py` | 短推文：人工包（`MANUAL_ONLY`）；X Articles：`wechatsync:x`（`draft_only: true`，仅建草稿不发布） | 英文、1024、未来智能（不继承 handle） |
| `juejin` | **无** | `scripts/juejin_deliver.py` | `playwright:juejin` | `x-superplay-future-intelligence`、`x-superplay-1024` |
| `toutiao` | **无** | `scripts/toutiao_deliver.py` | `wechatsync:toutiao` | `x-superplay-future-intelligence`、`x-superplay-1024` |
| `weibo` | **无** | `scripts/weibo_deliver.py` | `wechatsync:weibo` | `x-superplay-future-intelligence`、`x-superplay-1024` |
| `xiaohongshu_image` | **无** —— `excluded` | — | — | — |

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
