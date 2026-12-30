# 平台覆盖一致性与完整工作流审计（2026-10-25，2026-11-01 整合）

> 本文件整合此前三份并行草稿：14 平台覆盖核对、逐平台整链工作流审计、开源工作流目录。
> 权威边界：`X-SuperPlay-Strategy` 拥有平台状态与 ID 集合；`X-SuperPlay-OPC-Blueprint` 拥有运营组合、商业与营收决策；子仓库拥有具体生产实现与账号凭据。

> **执行路由已变更（2026-11-12）**：下表中的 `douyin-1024`、`xhs-FA`、`bilibili-matrix-skills`、`shipinhao-matrix-skills`、`X-SuperPlay-X-Growth-OS` 在已认证账户下已无法解析（见[可达性核验](Platform-Repo-Access-Verification-20261112.md)）。这五个平台的执行仓已统一改指 `X-SuperPlay-ContentOps`。**本表保留 2026-10-25 的历史结论与边界判断**，其「首选工作流基座」一列反映当时状态；当前执行绑定以 [Platform Repository Registry](Platform-Repository-Registry.yaml) 为准，平台状态与 10/4 拆分未因此改变。

## 1. 口径与结论

- strategy 侧与 OPC 侧统一到 **14 个 canonical platform ID**：`douyin, xiaohongshu, bilibili, wechat_channels, wechat_official_account, zhihu, csdn, youtube, x, github, juejin, linkedin, reddit, tiktok`。
- 其中**已采用运营组合 10 个**：3 Active + 4 Derived + 2 Experiment + 1 Infrastructure。
- 其余 **4 个为候选**（稀土掘金、LinkedIn、Reddit、TikTok），只登记，不计入运营平台数，不增加内容配额。
- 机器清单：`Platform-Portfolio-Canonical-20261025.yaml`；执行绑定：`Platform-Repository-Registry.yaml`；OSS 参考：`04-Research/Platform-Workflow-OSS-Catalog-and-Parity-20261025.md`。
- 平台数量一致不代表 ID 一致；数量与 ID 都必须逐项核对。

严格区分三类工作流，不得混淆：

| 类别 | 定义 | 允许的表述 |
|---|---|---|
| 完整工作流 | 可自选题运行至复盘，有真实发布与指标证据 | 可写「已验证闭环」 |
| 工作流参考 | 流程成立，但未在本账号实际运行 | 只能写「候选基座」 |
| 组件 | 只负责链路中的一环（如排版、上传、转录） | 不得称为整链 |

## 2. 平台 × 首选工作流基座与缺口

| ID | 平台 | 策略状态 | 首选工作流基座 | 当前可证实边界与缺口 |
|---|---|---|---|---|
| `douyin` | 抖音 | Active | [douyin-1024](https://github.com/Xander-Xai/douyin-1024) | 任务驱动脚本→视频制作与质检门禁；发布回执与真实统计须逐次验证 |
| `xiaohongshu` | 小红书 | Active | [xhs-FA](https://github.com/Xander-Xai/xhs-FA) | 选题复现、视觉卡片、草稿交接、2/24/72h 复盘约定；运行状况待验 |
| `bilibili` | B站 | Active | [bilibili-matrix-skills](https://github.com/Xander-Xai/bilibili-matrix-skills) | 账号 Skill、长视频脚本、复现门禁；发布回执与分析须验证 |
| `wechat_channels` | 视频号 | Derived | [shipinhao-matrix-skills](https://github.com/Xander-Xai/shipinhao-matrix-skills) | 矩阵路由、视频复用、人工发布交接；需补账号数据采集 |
| `wechat_official_account` | 公众号 | Derived | `X-SuperPlay-ContentOps`（`scripts/gzh_deliver.py`；原 `gzh-Future-Intelligence` 已于 2026-12-30 确认不可解析） | 草稿箱回读；真实群发与数据不得视为已完成。外部参考 [gzhflow](https://github.com/Andiii208/gzhflow) 仅为多阶段写作参考 |
| `zhihu` | 知乎 | Derived | [ip-publisher](https://github.com/veeicwgy/ip-publisher) | 文章生产+草稿同步框架；**无通过验收的整链单仓**，发布与指标需人工回执 |
| `csdn` | CSDN | Derived | [MediaManager](https://github.com/LDJ-creat/MediaManager) | 含选题、写作、配图、发布与数据模块；**端到端未验收**，接口稳定性待验 |
| `youtube` | YouTube | Experiment | [self-media-content-workflow](https://github.com/yanhua1010/self-media-content-workflow) | 视频创作+发布+复盘框架；**未证明一体化整链**，API 资格与真实发布未核验 |
| `x` | X | Experiment | [X-SuperPlay-X-Growth-OS](https://github.com/Xander-Xai/X-SuperPlay-X-Growth-OS) | 来源核验→英文文案+配图→人工发布→日志与周复盘；非全自动 API |
| `github` | GitHub | Infrastructure | 多仓库与 Issues/Discussions | 可复现证据发布与反馈闭环；不是普通流量账号 |
| `juejin` | 稀土掘金 | Candidate / Technical Syndication | [ip-publisher](https://github.com/veeicwgy/ip-publisher) | 生成→审校→同步草稿；发布与指标需验收 |
| `linkedin` | LinkedIn | Candidate / Global Later | [MixpostMCP](https://github.com/ZenFrogStudio/MixpostMCP) | 原生改写/排期/分析；需账号、API 及试发验证 |
| `reddit` | Reddit | Candidate / Signal Only | [SocialPost](https://github.com/alfredang/socialmediapost) | 自述支持文本/排期/分析；社区规则与发布权限优先，禁止自动群发 |
| `tiktok` | TikTok | Candidate / Global Later | [MixpostMCP](https://github.com/ZenFrogStudio/MixpostMCP) | 视频发布与分析需账号权限、地区与 API 验证 |

**未通过整链标准**：知乎、CSDN、YouTube 目前没有核实到可满足全部环节的单一开源仓库。本次只标出缺口，不虚报「每平台已找到整链」。

## 3. 端到端验收协议（每个平台单独执行）

1. **Sources**：记录权威引用与独立链接；拒绝未经核验的数值、收益与案例。
2. **Creation**：以一份真实 source artifact 生成平台原生文案，以及真实截图/可核验配图或视频，保留编辑记录。
3. **Policy & review**：核对平台当前规范、著作权、内容/广告声明、登录与 API 许可；人工确认标题、素材与最终动作。
4. **Publish**：使用官方入口或人工操作；记录草稿链接、正式帖子链接、账号、时间与可见性。**无帖子 URL 不可称发布成功。**
5. **Analytics**：分别记录后台截图/导出或授权 API、采集时间与指标定义；不伪造 impressions、CTR、留存或转化。
6. **Feedback**：实际运行 1 个从源材料到 72 小时复盘的样例，记录用时、成本、故障与可复用程度，给出 `exploit / repackage / retire` 决策。

### 状态推进链

```text
candidate           项目可作为基座
  → integration-ready  接口与步骤静态核验
  → dry-run            生成并审校发布包
  → published-verified 有帖子 URL
  → closed-loop-verified 有真实数据复盘
```

本次所有新增推荐最多到 `candidate`，不得冒充 E2E tested。`QC_PASSED != PUBLISHED`。

## 4. 候选仓库与风险

- 优先复用既有执行仓：douyin-1024、xhs-FA、bilibili-matrix-skills、shipinhao-matrix-skills、`X-SuperPlay-ContentOps`（`scripts/gzh_deliver.py`；原 `gzh-Future-Intelligence` 已于 2026-12-30 确认不可解析）、X-SuperPlay-X-Growth-OS；不因找到新项目就替换。
  - **2026-11-12 更新**：上述除 `gzh-Future-Intelligence` 外的 5 个仓名在已认证账户下已无法解析，实际执行仓已统一为 `X-SuperPlay-ContentOps`；「优先复用」原则本身不变。
  - **2026-12-30 更新**：`gzh-Future-Intelligence` 亦已确认无法解析，公众号执行路由改指 `X-SuperPlay-ContentOps`（`scripts/gzh_deliver.py`）；历史结论保留不删。
- [veeicwgy/ip-publisher](https://github.com/veeicwgy/ip-publisher)：知识库文章、事实审查、七平台发布包与草稿同步；适合知乎/掘金，**不是免审直发**。
- [LDJ-creat/MediaManager](https://github.com/LDJ-creat/MediaManager)：选题、文章、配图、多平台发布及数据模块；接口稳定性、登录与许可待验。
- [yanhua1010/self-media-content-workflow](https://github.com/yanhua1010/self-media-content-workflow)：平台原生内容与跨端发布的人审框架；执行能力取决于具体运行环境。
- [ZenFrogStudio/MixpostMCP](https://github.com/ZenFrogStudio/MixpostMCP)：LinkedIn/TikTok 发布计划与有限 API 分析；需审核 fork 维护、安全与 API 权限。
- [alfredang/socialmediapost](https://github.com/alfredang/socialmediapost)：Reddit 等内容、排期与数据管理自述；API 覆盖、托管成本与规则待验。
- [wechatsync/Wechatsync](https://github.com/wechatsync/Wechatsync)：29+ 平台文章同步；**只是分发组件**，不可单独计为完整闭环。
- 所有第三方仓库仅依据 README 调研；未执行依赖安装、端到端测试、真实账号发布与指标读取。使用前必须核清确切 URL、license、近期维护、支持平台、账号权限与可执行路径，未验证的标记 `research_only`。
- 严禁 Cookie/Token 入库，严禁绕过平台风控、身份、地区或发布限制。

## 5. 同步治理与扩平台 Gate

- Strategy 为 platform ID、层级、受众实验与跨平台复盘的事实源；OPC 保留运营组合与商业决策边界；子仓库保留生产实现与凭据。
- 每次跨仓变更都检查 14 个 ID 集合一致，且 Active/Derived/Experiment 与候选状态不被意外混淆。
- 新平台增量只能由已有 Source Artifact 派生，须有 Founder Hours 上限与真实效果退出条件，并通过单独的 Platform Activation Gate。
- 一条 Source 可派生多渠道，但各渠道有独立 `publication_instance_id` 与发布回执；稿件完成不等于已发布。

## 6. 覆盖、排程与验收

- 覆盖集合：上述 14 个平台 ID。现有 10 个已采用平台状态保持不变；4 个候选只建档。
- 统一命名：B站=Bilibili；公众号=WeChat Official Account；视频号=WeChat Channels；掘金=稀土掘金；X=Twitter。公众号与视频号不可合并计为一个平台。
- 先在 Active 平台复用 SOP；其余仅形成「可触发」候选工作流；不要为凑平台数重复创造独立选题。
- 周复盘至少记录：实际工时、QC 结论、实际发布 URL、来源证据、完播/CTR/搜索/收藏（适用时）、有效提问与下一动作；收入与商机仍由 OPC 审核。
- 优先顺序：① 核实 6 个既有绑定工作流的生产证据；② 以知乎/CSDN/掘金文章闭环做非破坏 dry-run；③ 再测试 LinkedIn/TikTok/Reddit 等需授权发布入口；未验证前不自动发布。


> **2026-11-10 当前策略提示**：本文件的平台名录与旧 workflow 路由反映历史研究时点；X 的奖励资格和每日执行优先级以 [SOP V1.1](../01-Strategy/X-Original-Content-Rewards-Growth-V1.md) 为准。X 迁移至 ContentOps 的 PR #20 仍属独立草稿/审批事项，不能靠此名录推定已获准切换；主仓 X 执行引用以当前 Registry 为准。
