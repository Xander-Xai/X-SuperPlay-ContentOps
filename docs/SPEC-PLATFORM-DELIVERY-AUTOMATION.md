# 多平台内容生产与运营自动化 Spec
> Last verified: 2027-01-03 — 分支 `feat/597-custom-scene-16x9`（Spec #596，T1 #597）在本规范映射路径中仅更新 `config/governance/branch-registry.json`（刷新 `verified_at` 并登记 T1 PR 分支）；无交付 / gzh / x / zhihu / weibo 脚本、`src/contentops/platforms/`、`config/platforms/` 或 `config/accounts/` 改动；平台交付门禁、账号隔离与发布授权未变，实跑验收仍为 `NOT_RUN`。
> Last verified: 2027-01-02. #556 更新分支登记验证时间。视频主链仍按 ADR-031；片段验证局限于本机 FIFO 模板，平台交付与授权按现行规则，实跑验收为 NOT_RUN。
> Last verified: 2027-01-02 — 本规范映射代码仅改动 `config/governance/branch-registry.json`：issue #593 后续 PR 将已合并 PR #572/#573/#580/#591/#592 的分支状态由 active 对账为 merged；无交付 / gzh / x / zhihu / weibo 脚本、`src/contentops/platforms/`、`config/platforms/` 或 `config/accounts/` 改动；平台交付门禁、账号隔离与发布授权未变，实跑验收仍为 `NOT_RUN`。
> 最后验证：2027-01-01（ADR-031 统一视频主链，Spec #582；T4 #586 / T5 #587）：VIDEO 行核心入口改为 `scripts/make_content.py check` → `make_content.py run --mode STRICT` → `scripts/video_deliver.py pack`（统一 HyperFrames 0.10.84 v2 producer `src/contentops/workflow/video_production.py`），旧 `m5_production.py`/`run_v1.py`/`assemble_easel.py` 已删除；图文交付规则、账号隔离与发布授权未变，实跑验收仍为 `NOT_RUN`。
> Last verified: 2027-01-01，分支 `feat/video-chain-v2-consolidation`（Issue #579 / ADR-030）：`config/accounts/` 仅将 `motion_profile.backend` 从已卸载的 `huashu-art-motion` 改为 `remotion` 并同步 `production_gates` 动效选项；账号路由、平台交付与图文包规则均未改变。
> 最后验证：2027-01-01 — 分支登记表 `config/governance/branch-registry.json` 刷新 `verified_at` 并登记 Issue #570 存储模块分支（PR #571）；交付门禁、账号隔离与发布授权未变，实跑验收仍为 `NOT_RUN`。

> Last verified: 2027-01-01 on branch `feat/574-master-chain-capability`: `config/governance/branch-registry.json` gained an entry for PR #578 (governance-only path change touching this doc's freshness mapping); no delivery/gzh/x/zhihu/weibo script, `src/contentops/platforms/`, `config/platforms/` or `config/accounts/` behavior changed and the platform delivery spec rules below are unchanged from the 2026-12-31 review.
> 最后验证：2026-12-31，分支 `feat/video-chain-v2-consolidation`（基线 `main` @ `f229bd4b`）：记录 ADR-026/027/028 —— HyperFrames 0.10.84 是唯一整片渲染线（`src/contentops/workflow/video_v2_compose.py` + `scripts/render_video_v2.py`；Remotion 模板只作组件源码，不执行 `remotion render`；Easel 退出渲染，仅保留为原生回环工作台 `scripts/easel_workbench.py`）；MiniMax 订阅 `asr-1.0` 配具名人工签批策略（`scripts/asr_authorize.py`、`asr_policy.py`）取代无条件 `ONLINE_ASR_BLOCKED`，`produce-video` 改走 `make_content.py run --mode STRICT`；质量标准按账号 DNA/题材配置纠偏并新增 `contentops.media.aigc_disclosure` 声明清单；旧渲染入口已删除（`render_film.py`、`animation_preview.py`、`build_motion_film.py`、代码动画样片驱动/打包/拆分、`huashu_motion.py` CLI 与 `media/huashu_motion.py`）；`config/ci/test-suites.json` 在册套件 207/207。仅离线验证：30 秒以上真实账号实跑、实机渲染、平台交付与外发仍为 `NOT_RUN`。平台交付门禁与账号隔离未变，仅视频渲染线与 ASR 检测器变更。
> 最后验证：2026-12-30 — PR #553 合入 `strategy/` 并更新 `x_growth_contract.py` 双主 X 账号白名单与 `x-superplay-1024.json` `business.proposition`；交付门禁、账号隔离与发布授权未变，实跑验收仍为 `NOT_RUN`。

> 当前范围（2026-12-22）· 图文七平台均支持双账号，共 14 个计划目标。Owner 确认 X 中文账号 `x-superplay-1024` 对应 `XanderShi_`，英文账号 `x-superplay-future-intelligence` 对应 `Xandersenai`。`x-superplay-english` 仅作 X 兼容别名，按 handle 查询归到 1024。真实验收仍为 `NOT_RUN`，视频双账号另列 `PLANNED`，小红书仅限视频。
>
> v1.0 · 核对基线 `main` @ `eaf7af12`（2026-12-22）。本文件是 7 个图文平台交付链的现行契约；M1-C/D/E 的真实账号回读、重放与 X 实帖 URL 仍为 `NOT_RUN`，等待授权试点。

## 1. 目标与范围

创作者提供一个可公开的选题或素材来源。ContentOps 串起预研、图文或视频制作、审核、平台交接与人工发布登记。每个外部动作按平台和账号确认。当前发布策略是人工发布。自动发布、指标抓取和其他平台不在本 Spec 范围内。

范围内的图文平台（`config/platforms/graphic-platforms.yaml`）与账号范围：

| 平台 | 允许账号 |
| --- | --- |
| `wechat_article` | `x-superplay-future-intelligence`（凭据槽 1）、`x-superplay-1024`（凭据槽 2） |
| `x` | `x-superplay-english`、`x-superplay-1024`、`x-superplay-future-intelligence`。后两者不得隐式继承英文账号的 handle 或栏目 |
| `zhihu`、`juejin`、`toutiao`、`csdn`、`weibo` | `x-superplay-future-intelligence`、`x-superplay-1024` |

微信公众号、知乎、CSDN、X、掘金、头条号、微博在图文产品规划和运营验收中地位相同。各平台按受众和选题适配、账号授权、权利及原生通道条件独立安排交付。账号选择、正式外部操作和内容结论由 Owner 确认。

首轮制作和运营的调研、平台检查与政策适用性核验见 [AI 内容制作与运营计划验收](PLAN-AI-CONTENT-OPS.md)。其中的分期补充为提案，试点真实通过条件仍依本文件 §3 和关联 Issue 记录。

明确不做：自动发布、未授权的指标抓取、`xiaohongshu_image`（图文规格中为 `excluded`）、以及本表以外的平台。

## 2. 架构与契约

### 2.1 两条产线与上游 / 交付布局

| 产线 | 契约 | 核心入口 | 停机 |
| --- | --- | --- | --- |
| 图文 `GRAPHIC_TEXT` | `contentops.copy-to-graphic/v1` | `make_content.py` → `graphic_package.py` / `graphic_offline.py` → 交付项目 | 只建草稿或停在人工审阅 |
| 视频 `VIDEO` | `contentops.copy-to-video/v1` | `make_content.py check` → `run --mode STRICT` → `video_deliver.py pack`（统一 HyperFrames 0.10.84 v2 producer `src/contentops/workflow/video_production.py`；回执 `contentops.produce-video/v2`） | 上传器 exit 0 不是实帖 |
| X 编辑轨道 `X_EDITORIAL` | 短帖用 `posts/<id>.json`；X Articles 用 `longform/<id>.json` 或 `brief.json`+`article.md` | `x_deliver.py`、`x_longform.py`、`x_daily.py` | 短帖 `MANUAL_ONLY`；X Articles 经 `wechatsync:x` 仅建草稿不发布 |

上游项目（路由布局）：`00_preresearch/`、`00_brief/brief.json`、`02_draft/`、`copy_review`、可选 `bundle_draft.py` 与 `graphic_studio.py`。

交付项目（每平台一个目标）：根目录 `brief.json`（`contentops.graphic-delivery-brief/v1`）+ `article.md` + 封面与配图。微博兼容旧的 `weibo-post.json`；两者并存且不一致时拒绝（`AMBIGUOUS_PROJECT_INPUT`）。X 使用 `project.yaml` + `posts/<id>.json` 或 `longform/<id>.json`。

`scripts/graphic_brief.py` 是交付简报的投影入口（`gzh_brief.py` 保留为公众号兼容封装）。存在 `00_preresearch/` 或 `00_brief/brief.json` 时，交付脚本可自动要求上游审阅；否则回执记录 `upstream_gate: NOT_CONFIGURED`，不把缺省夹具当成已签批。

### 2.2 七平台权威入口

| 平台 | 原生本地预览入口 | 输入 | 候选通道 | 账号锁 | 停机 |
| --- | --- | --- | --- | --- | --- |
| `wechat_article` | `python scripts/gzh_deliver.py --project <dir>` | `contentops.graphic-delivery-brief/v1` | `wechatpy:draft` | future-intelligence 或 1024 | 草稿回读，不群发 |
| `zhihu` | `python scripts/zhihu_deliver.py --project <dir>` | 同上 | `wechatsync:zhihu` | 未来智能、1024 | 草稿 |
| `juejin` | `python scripts/juejin_deliver.py --project <dir>` | 同上 | `playwright:juejin`（不走 `wechatsync:juejin`） | 未来智能、1024 | 草稿 |
| `toutiao` | `python scripts/toutiao_deliver.py --project <dir>` | 同上 | `wechatsync:toutiao` | 未来智能、1024 | 草稿 |
| `csdn` | `python scripts/csdn_deliver.py --project <dir>` | 同上 | `wechatsync:csdn` | 未来智能、1024 | 草稿 |
| `weibo` | `python scripts/weibo_deliver.py --project <dir>` | 交付简报，或兼容 `weibo-post.json` | `wechatsync:weibo` | 未来智能、1024 | 草稿；离线审阅投影可为文本，原生文章仍是 HTML |
| `x` | `python scripts/x_deliver.py --project <dir> --id <id> [--execute] [--sync-article-draft]` | 短帖 `posts/<id>.json`；X Articles `longform/<id>.json` 或 `brief.json`+`article.md` | 短帖无草稿通道（人工包 `MANUAL_ONLY`）；X Articles 经 `wechatsync:x` 创建草稿（`draft_only: true`） | 显式身份，见 §2.4 | 短帖停在本地人工包；X Articles 停在草稿回读，不发布 |

非 X 正式草稿只有当前日清单 batch-deliver 一条入口：先以 `graphic_daily.py handoff-review --manifest <path> --platform <id> --account <slug> --reviewer <姓名> --confirm` 独立具名签认当前实际 `LOCAL_PREVIEW` 回执与成品字节，核对真实通道权限及账号，再用 `graphic_daily.py draft-confirm --manifest <path> --platform <id> --account <slug> --confirmed-by <姓名> --observed-handle <handle> --confirm` 单独预录具名批确认（执行时 `--confirmed-by` / `--confirm-account` 只是必须与之相等的断言，不能自行授予权威），再运行 `batch_deliver.py --manifest <path> --account <slug> --platforms <ids> --confirm-account <platform:handle> --confirmed-by <姓名> --execute`。原生脚本直接 `--execute`、独立 `wechat_draft.py publish` 与直接 Node 上传 CLI 在读取文件或凭证前拒绝；进程内 `delivery_gate` 范围与 checkout 互斥锁约束所有原生/桥接写入，精确核对正文/标题/封面与仅 CDN 改写的派生文件。正式执行消费已签预览而不重建，拒绝 `--regen-cover` / `--regen-images`。结果 UNKNOWN 的草稿尝试按平台 + 账号跨运行阻止新尝试（`reconciliation_required`），即使受审字节已改变，也跨公众号桥接/官方 API 两个通道生效；须具名人工登记已有草稿（`draft_attempts.py reconcile --attempt <sha256> --reviewer <姓名> --url <url>`，公众号官方账本加 `--store wechat --media-id <id>`）或授权一次无草稿重试（`draft_attempts.py supersede ... --confirm-no-draft`），已消费但仍未确认的重试可按名再次授权，对账前不会自动重发。公众号桥接尝试按受审 `article.html` 记键，官方 API 尝试记账号与 AppID 摘要。

账号锁的单一来源是 YAML 的 `allowed_accounts`，计划层（`graphic_daily.py`）与六个写草稿脚本读取同一规则。

### 2.3 共享契约

**交付简报** `contentops.graphic-delivery-brief/v1`（根目录 `brief.json`）：`schema`、`platform`、`account_slug`、标题与摘要、正文路径、封面与配图引用。`publish_authorized` 必须缺席或为 false。平台扩展（标签、分类、微博 `lead` / `feed_post`）由各校验器执行。非 X 正式外部草稿要求当前 brief、实际 canonical `article.md`、当前上游/写作上下文/素材权利、独立具名的当前 `LOCAL_PREVIEW` 交接以及清单账号/通道许可确认；历史 schema 可本地预览，不能沿原生直接 CLI 执行。

**回执信封**（各平台保留自己的 `contentops.<platform>-deliver/v1` schema，字段对齐）：`status`、`published: false`、`publish_authorized: false`、`production_ready: false`、`gate`、`attempt`、`upstream_gate`，以及逻辑路径（`project://` / `repo://`）。成功回执绑定 `content_id` 与 `reviewed_semantic_sha256`。预演和失败尝试各写独立回执路径。不得写入密钥、账号 ID、原始回执或本机绝对路径。

**防重**：`draft_attempts` 在提交前预检既有尝试并持久预留，未知结果进入人工对账。公众号由 `gzh_deliver.py` 预检后再探测，随后调用内部传输。人工确认平台没有草稿后，可用 `python scripts/draft_attempts.py supersede --attempt <sha256> --reviewer <name> --reason "..." --confirm-no-draft` 授权一次重试；旧记录保留，授权和新预留追加在原记录下。

**浏览器配置隔离**：未来智能沿用既有的 WeChatSync、掘金 profile，1024 使用各自的 `-1024` profile。桥接凭据缓存随 profile 隔离。WeChatSync 启动前核对扩展版本，最低接受 `2.0.11`。当前清单交付在发送草稿前核对浏览器实际账号。

**门禁**：`delivery_gate.authorize_delivery` 拒绝 `publish_authorized` 声明和非 `draft` 模式；七个图文平台（含 X Articles 的 `wechatsync:x`）均仅开放 `DRAFT_ONLY` 草稿边界，X 短帖仍只走人工包而不触发桥接。校验失败先于门禁返回；门禁与预检都在封面渲染和浏览器启动之前。

**规则台账与离线健康检查**：`config/platforms/graphic-platforms.yaml` 为每平台记录 `rules_provenance`（`verified_at` / `review_due_at` / `source_urls`）与 `compliance`（AI 标识、原创声明、外链策略、首发敏感度与日发上限建议）；`python scripts/platform_delivery.py health` 在不启动浏览器、不打印凭据的前提下输出各通道本机就绪状态（`READY_LOCAL` / `MANUAL_FALLBACK`，始终声明 `live_login_verified: false`）与规则时效。

**旧入口处置**：

| 入口 | 行为 |
| --- | --- |
| `scripts/graphic_deliver.py`（含 `--all`） | 门禁拒绝仍保留原回执；门禁允许时在 Playwright / CLI 之前返回废弃入口 |
| `scripts/platform_delivery.py dispatch` | 同上。`list` / `pack` / `self-test` 保持离线只读 |
| `wcs_login.py --then-deliver` 与 `graphic_deliver.py login --then-deliver` | 登录窗口之前拒绝 |
| `wcs_bridge_run.py` | 仅允许 `platforms` 与 `auth` 诊断 |
| `wechat_draft.py publish` | CLI 拒绝。公众号交付脚本调用内部传输 |
| `x_longform.py --sync-draft` | 兼容转发至 `x_deliver.py` 的完整门禁 |
| `gzh_wechat_sdk_adapter.py publish` | 拒绝；规范入口是 `gzh_deliver.py` |
| `gzh_workflow_run.py` | 只读诊断，不是交付步骤 |

`wechat_draft.py` 是公众号内部传输，不是第二套生产入口。

### 2.4 X 身份隔离

`src/contentops/publish/x_account.py` 是 `x_post`、`x_deliver`、`x_longform`、`x_daily` 与运行时身份解析的共用解析器。`x-superplay-1024` 与 `x-superplay-future-intelligence` 只可继承英文账号的审阅量规、视觉默认和原创规则，**不继承** `publication.handle`（包括 `XanderShi_`）和英文栏目。URL 与发布就绪要求该账号自己的 `x_editorial.publication.handle` 且状态已确认。未确认时可以规划或预览，不得把英文 handle 写入包或登记实帖。

`scripts/x_daily.py` 提供 `draft` / `reply`，并可读取 `--trendradar-db`（来源过期记 `LOCAL_SOURCE_STALE`）。`scripts/x_longform.py` 是短帖的兄弟记录：长文自带预研与事实账本，不走 `brief.json`。

### 2.5 只读日计划与人工回填

`scripts/graphic_daily.py` 是只读 7 平台日计划。其中 `plan` 只读，`scaffold` 与签认命令在明确确认后写入。有效输入可得 14 个 `READY_TO_BUILD`。清单支持可选 `distribution` 块（`first_release_platform`、`release_order`、`min_interval_minutes`、`same_copy_same_day_allowed`），多平台同批活跃但未声明首发平台时发出 `FIRST_RELEASE_NOT_DECLARED` 警告；`batch_deliver.py` 按 `release_order` 排定阶段内顺序，并在通道执行失败时附带 `manual_fallback` 人工降级指引。首发与间隔用于人工公开发布计划。若配置收紧，仍检查 `ADAPTER_LOCKED_TO_1024` 与 `PLATFORM_NOT_AUTHORIZED`。

`scripts/graphic_operations.py` 只读汇总已有的人工发布登记与观察窗指标，运营人员沿用各轨道原入口记录。草稿回执不是发布。`publish_authorized` 保持 false。

运行 `python scripts/ops_brief.py --graphic-manifest <当批清单>`，同一份清单会重新核对产物并列出全部 14 个目标。需要指定本地运营和反馈数据时使用 `--graphic-metrics-dir` 和 `--graphic-feedback-dir`。缺少清单和缺少运营数据都有单独提示。

- 每个实跑目标填 `project`、`content_id` 和实际平台账号。计划可在该目标填写 `skip_reason`，日报保留原因。日清单的预研签批支持两个独立账号，实际目标稿继续独立审核。
- 运营视图按目标项目、内容 ID、平台和账号核对既有发布回执，投影进本次报告。原有 CSV 与真实回执一致时合并查看，身份或 URL 冲突时要求人工对账。X 原生登记时间不作为发布时间，须用实际时间才能计算观测窗。
- 草稿回读或人工包完成后，签认当前目标的稿件语义摘要与交付回执摘要。人工发布后用 `publish_backfill.py` 登记真实链接与实际时间。指标签认核对回填 URL、观测窗状态及当前观测数据摘要。只有所有目标完成复盘或有明确跳过原因，批次才标记完成。

`scripts/console_io.py` 让 CLI 在 CP1252 控制台上失败即替换不可编码字符，而不是让帮助文本崩溃。

### 2.6 通道、物证与生图备注

- **图文物证。** 声明 `visual_evidence_required` 的图文 brief 使用 `graphic/visual_evidence.py` 校验逐图 role/origin/ALT/AIGC/权利/位置及声明字节，把图片与权利文档字节绑定进文案审核与交付回执（`visual_binding`）；未绑定当前成品的本地回执进入 `RECONCILE_DELIVERY` 对账而非交接。Studio 预览比较兼容 Windows 换行。
- **账号隔离与回读。** 每个账号使用独立浏览器 profile 与登录身份校验（`--account` / `--expect-account`），`platform_delivery.py auth` 只读检查登录；预览回执与尝试回执分开写入，`juejin_deliver.py --reconcile-draft` 回读补回执。旧入口 `wcs_bridge_run.py` 仅保留诊断；`x_longform.py --sync-draft` 转发到 `x_deliver.py` 的完整门禁。
- **通道细节。** 知乎为 `native_format: markdown` 搭配 `sync_input_format: html`；微博渲染标题/代码/表格并预上传正文内联图；CSDN/知乎把表格线性化为移动端列表并收紧正文容器图片回读；掘金使用 `.runtime/juejin-browser`；WeChatSync 要求扩展 `>= 2.0.11`。
- **图像生成。** 图文封面与内图统一经 `contentops.graphic.image_router`（CLI `scripts/graphic_image.py`）按 `codex → minimax → html` 依次尝试，并注入对应 skill/参考原文；`scripts/codex_imagegen.py` 与 `scripts/generate_image.py` 只是下层 Provider Backend，不绕过路由。
- **草稿权威与 Grill。** 正式非 X 批量入口与 UNKNOWN 草稿尝试的对账见 §2.2；此前 UNKNOWN 的尝试跨运行按平台 + 账号阻止新尝试，直到具名人工对账（公众号桥接尝试按受审 `article.html` 记键）。图文 brief、日计划与 `copy_review.py --batch` 检查 `creator_grill` 签认，并支持同批 co-sign 研究与稿件（见 [PRECOPY-RESEARCH.md](PRECOPY-RESEARCH.md) 与 `AGENTS.md`）。

## 3. M1 公众号草稿专项验收

[#382](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/382) 的范围为一个已授权账号、一篇中文图文及草稿写入回读。七平台共同的图文闭环验收见 §4。

| 编号 | 验证 | 当前证据 |
| --- | --- | --- |
| M1-A | 真实选题完成账号绑定和预研签批 | 代码路径存在。真实选题签批 `NOT_RUN` |
| M1-B | 一篇符合平台规格的图文，内容与权利审核可对应 | 离线渲染与校验已有测试。真实素材审阅 `NOT_RUN` |
| M1-C | 对明确授权的试点账号提交草稿并回读 | **`NOT_RUN`**。没有已提交的脱敏实账号回读 |
| M1-D | 受控重放，以及超时或结果未知时停在待对账 | **离线已实现**：六个写草稿脚本的持久预留与重放拒绝有测试（`#399`、`#402`、`#406`）。真实账号重放 **`NOT_RUN`** |
| M1-E | 脱敏回执含运行 ID、代码 SHA、版本、平台、账号、动作、门禁和 Owner 结论 | 回执字段在离线测试中检查。Owner 结论与实账号回执 **`NOT_RUN`** |

A–E 全部有实账号证据才关闭试点。本地自检和 CI 绿不是平台验收。

同一检出的离线命令：

```bash
python scripts/platforms.py check
python scripts/gzh_deliver.py --help
python scripts/x_deliver.py --help
python scripts/zhihu_deliver.py --help
python scripts/juejin_deliver.py --help
python scripts/toutiao_deliver.py --help
python scripts/csdn_deliver.py --help
python scripts/weibo_deliver.py --help
python scripts/platform_delivery.py self-test
python scripts/dev_check.py
```

`platform_delivery.py self-test` 可以把本机缺 CLI 或缺 `tweepy` 报为环境阻断。那不是“微博标题丢失”或“已发布”。远端回读只在授权试点中做。

## 4. 逐平台路线与 M6

GitHub Milestone 用于归集专项证据。七个平台以同一组业务结果独立验收：原生交付与审核、人工实际发布及 URL 登记、观察窗记录、反馈复盘和资产归档。交接证据按通道分为草稿回读或人工交接。验收按 **平台 × 账号 × 动作** 记录；L0 盘点、L1 真实交接、L2 定时队列、L3 授权后的发布反馈。各平台满足条件即可独立推进。

| 里程碑 | 范围 | 退出证据 | 当前 |
| --- | --- | --- | --- |
| M1 · 公众号 | 一个授权账号的草稿回读；第二账号单独验收 | 同一账号的真实草稿回读和 Owner 验收 | 入口与离线防重已有。实账号 `NOT_RUN` |
| M2 · X | 按账号与语言验证人工交接 | 人工包；实帖单独登记 | 身份隔离已落地。实帖 URL `NOT_RUN` |
| M3 · 知乎、CSDN、掘金、头条、微博 | 五个平台分别验证 | 账号映射与草稿回读或人工包 | 入口与离线测试已有。均 `PLANNED`，实收 `NOT_RUN` |
| M4 · 视频 | 一个有权利与账号条件的目标 | 成片、质检回执、人工审片 | 不在本 Spec 的图文验收内 |
| M5 · 运营闭环 | 已验收账号的队列、回执和获准指标 | 可暂停试跑；真实指标与下一选题 | `graphic_daily` / `graphic_operations` 只读。无自动抓取 |
| M6 · Orca 分平台 Bot | 单平台通过 M1–M5 真实验证后再配 Bot | 职责卡、白名单、停在草稿的演练回执 | **目标态，未启用** |

| Orca Bot | 允许入口 | 停机 |
| --- | --- | --- |
| `topic-research-bot` | `content_route.py`、`preresearch.py`（不含 `--confirm`） | 具名签署后才能进稿 |
| `wechat-bot` | `graphic_brief.py`、`gzh_deliver.py` | 草稿回读后等 Owner |
| `x-bot` | `x_deliver.py`、`x_longform.py`、`x_daily.py`、`x_post.py` | 人工包，不发帖 |
| `cn-article-bot` | `zhihu_deliver.py`、`juejin_deliver.py`、`toutiao_deliver.py`、`csdn_deliver.py`、`weibo_deliver.py` | 草稿。禁止旧入口 |
| `video-bot` | `ingest_recording.py`、`make_content.py`、`qc_video.py`、`platform_adapt.py`、`video_deliver.py` | QC + 人工审片 |
| `metrics-review-bot` | `wechat_metrics.py`、`bilibili_metrics.py`、`platform_learning_loop.py` | 缺测标 `unknown`，只出待审选题 |
| 共享准备（不是第二套写手） | `bundle_draft.py`、`graphic_studio.py`、`graphic_daily.py` | 草案与计划只读或待批；不发布 |

Bot 白名单只有上表入口。`graphic_deliver.py`、`platform_delivery.py dispatch`、`wcs_login.py --then-deliver` 不在白名单。

## 5. 开发与 GitHub 治理

规则，不是某日的分支计数快照。

1. **Spec → Issue → PR → 证据。** Issue 记录 Spec 版本、范围、验收编号和复测方式。PR 链接 Issue。一次只交一个平台能力或一个已证实的共用修复。
2. **先改验收，再改范围。** 更换平台、账号、交接方式或通过条件时，先修订 Spec 并记录 Owner 决策。
3. **`main` 保护不变。** PR、squash、禁止强推与删除。必检为 Ubuntu、Windows、Repo policy。审批数仍以仓库设置为准，不在本文声称已有第二位审阅者。
4. **分支台账。** `config/governance/branch-registry.json` 记录来源与复核日。`status=merged` 且过了复核日的条目在月度治理 PR 中删除；Git 历史保留审计轨迹。活跃条目过期仍是硬失败。
5. **权利。** [#56](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/56)（公众号权利）仍然开放。未关闭的权利 Issue 不是“已验收”。
6. **文档新鲜度。** `config/docs/doc-freshness.json` 跟踪本文。映射代码（`scripts/*_deliver.py`、`scripts/graphic_daily.py`、`src/contentops/platforms/`、`config/platforms/`、`config/accounts/`、`config/governance/`）在验证日之后变动时，检查失败。更新日期之前必须重读差异。

不要把已关闭的 Issue 或已合并的 PR 写成仍开放。不要用某日的开放 PR 数量代替上面的规则。

## 6. 执行顺序与离线验收基线

已合并到本基线的两轮，均未包含实账号写入：

| 轮次 | PR | 交付 |
| --- | --- | --- |
| Round 1 | `#399`–`#403` | 每平台一个入口、门禁、浏览器桥防重、注册表口径、只读日计划与人工回填报告 |
| Round 2 | `#404` | 旧写手 fail-closed；X 无草稿通道；微博离线投影与 HTML 交付分开；YAML `allowed_accounts` |
| Round 2 | `#405` | X 身份隔离；`x_daily` 草案/回复；Bundle 与知乎审阅防护恢复 |
| Round 2 | `#406` | `contentops.graphic-delivery-brief/v1`、六写手账号锁与门禁顺序、回执信封、微博顶层 CLI |

离线验收（本 Spec 的通过线）与实账号边界：

- 七个 `*_deliver.py --help`、`platforms.py check`、`dev_check.py` 可在同一检出运行。
- 持久预留与重放拒绝由 CI 套件覆盖，不是实账号回读。
- M1-C/D/E 实账号、真实 Playwright/Wechatsync 写入、X 实帖 URL、指标导入保持 `NOT_RUN`，直到授权试点把脱敏证据写进试点 Issue。

下一轮为七个平台准备原生首作和各自的交接、采数及归档计划。满足授权与权利条件的平台分别执行，按 §4 留存证据。涉及历史归档源时按 §5 跟进权利事项。
