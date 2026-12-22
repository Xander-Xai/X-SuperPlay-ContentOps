# Spec：全生命周期知识库沉淀、SQLite 数据分析与 AI 运营闭环

> 状态：**PROPOSED（规划中，尚未开发）** · 基线：`main` @ `dc1620d5`（2026-12-22）
>
> 本文档定义 ContentOps 从“单篇内容生产工具”演进为“AI 全流程制作 + 运营 + 资产复利系统”的后续模块契约。**当前优先级仍为 Phase 1（图文 7 平台真实发布闭环 → 视频 6 平台打通）；本文档中的新模块在 Phase 1 跑通真实作品后再按阶段立项开发与测试。**

## 1. 为什么需要双存储（SQLite + Obsidian Markdown）？

目前仓库的运营与内容资产分散在 `.local/platform-learning/*.csv`、`x` 的 CSV 以及各 `projects/*/receipts/*.json` 中。随着发布篇数与多平台时间窗增长，纯 CSV 会出现三大瓶颈：
1. **无法跨平台/跨时间窗聚合归因**（同一母稿在 7 图文 + 6 视频 × T+24h/72h/7d/30d 的表现无法联表分析）；
2. **无法支撑 AI 定量校准**（选题评分权重、钩子类型胜率、每小时投入产出比缺少结构化查询）；
3. **非结构化资产无法检索复用**（写新稿时无法自动查出以前测过什么、哪张图用过、哪条论据拿过高赞）。

因此采用**轻量本地双存储架构**（零服务器运维、全本地、严格遵守 `local-only` 隐私边界）：

| 存储层 | 载体 | 职责 | 主要消费者 |
| --- | --- | --- | --- |
| **结构化分析库** | SQLite（`.local/analytics/contentops.db`） | 作品台账、平台发布记录、时间窗指标、A/B 实验、读者线索与转化事件 | AI 数据分析 Agent、`ops_brief.py`、复盘脚本 |
| **非结构化知识库** | Obsidian Markdown Vault（只读单向投影） | 已发布母稿、已验证 `Claim` 卡片、主题 MOC `[[wikilinks]]` 图谱、核心截图索引 | AI 创作 Agent（`preresearch` 查重与复用）、创始人阅读 |

**核心原则**：ContentOps 仍是唯一生产真相源；Obsidian Vault 与 SQLite 均由已登记真实 URL 的作品**单向同步写入**，绝不人工维护两份内容。

---

## 2. 全维度 AI 闭环架构（6 层）

```mermaid
flowchart TB
    L1["L1 选题与信号雷达<br/>hotspots · RSS · 同行爆款 · 读者提问 · 知识库查重"]
    L2["L2 预研与个人语感写稿<br/>preresearch · ClaimLedger · style_samples · audit_copy_style"]
    L3["L3 双线生产与门禁<br/>图文 7 平台 *_deliver.py / 视频 M5 + Easel v0.3.0"]
    L4["L4 人工发布与 URL 登记<br/>graphic_operations.py · video_deliver.py record"]
    L5["L5 SQLite 指标回收与 AI 归因分析<br/>T+24h/72h/7d/30d 指标 · 钩子/题材/平台 ROI"]
    L6["L6 Obsidian 资产沉淀与长青翻新<br/>posts/ · claims/ · topics/ · 60/90 天翻新提醒 · 线索导出"]

    L1 --> L2 --> L3 --> L4 --> L5 --> L6
    L5 -->|"校准选题权重与语感样本"| L1 & L2
    L6 -->|"历史实测资产与读者需求"| L1 & L2
```

---

## 3. 模块一：SQLite 本地分析库契约（`.local/analytics/contentops.db`）

### 3.1 核心表结构（6 张表）

1. **`contents`**（内容母本主表）
   - `content_id` (PK), `slug`, `topic_cluster`, `account_slug`, `format_line` (`GRAPHIC_TEXT|VIDEO|X_EDITORIAL`), `hook_type`, `angle`, `author_minutes` (人工耗时), `created_at`, `evergreen_flag`
2. **`publications`**（跨平台发布实例，一条母本对应最多 13 条记录）
   - `pub_id` (PK), `content_id` (FK), `platform_id`, `account_slug`, `published_url` (UNIQUE, 必填真实 URL), `title_used`, `cover_variant`, `published_at`, `status` (`VERIFIED_PUBLISHED`)
3. **`metric_snapshots`**（多时间窗指标快照）
   - `snapshot_id` (PK), `pub_id` (FK), `window` (`T+24H|T+72H|T+7D|T+30D`), `observed_at`, `impressions`, `views_or_reads`, `likes`, `comments`, `saves`, `shares`, `profile_visits`, `new_followers`, `data_source` (`official_api|manual_export|manual_entry`), `raw_json`
   - 约束：未知指标存 `NULL`，禁止填 `0`。
4. **`experiments`**（受控单变量实验）
   - `experiment_id` (PK), `content_id` (FK), `variable` (`hook|title|cover|cta|duration|posting_time`), `arm` (`A|B`), `hypothesis`, `verdict` (`A_WIN|B_WIN|INCONCLUSIVE`)
5. **`audience_signals`**（评论区/私信高价值信号）
   - `signal_id` (PK), `pub_id` (FK, 可空), `platform_id`, `signal_type` (`question|objection|praise|lead_intent`), `summary`, `promoted_topic_id`, `created_at`
6. **`conversions`**（商业线索与 OPC 转化）
   - `conversion_id` (PK), `pub_id` (FK, 可空), `channel` (`wechat_add|form|link_click|consult`), `count`, `recorded_at`, `note`

### 3.2 AI 数据分析能力（只读统计，不改生产权限）
- **投入产出比计算**：按 `topic_cluster` / `platform_id` / `hook_type` 统计 `有效阅读/收藏/线索 ÷ author_minutes`；
- **时间窗自动催录**：`ops_brief.py` 读取 `publications` + `metric_snapshots`，自动列出到期未录的 `T+24H` / `T+72H` 作品；
- **历史 CSV 迁移**：保留现有 `platform_learning_loop.py` 与 `x_learning_loop.py` 的 CSV 格式，提供幂等导入脚本将其写入 SQLite。

### 3.3 人工改稿 Diff 自动反哺机制（Rule of Three）
- 对标业界 Obsidian + AI 自进化工作流：每次人类修改 AI 初稿（`02_draft/draft.md` → 终稿 `article.md`）后，保留一次只读 diff 摘要；
- **三振规则**：当同一种改写模式（如砍掉某类过渡词、调整开头结构）连续出现 3 次时，由分析脚本自动提炼为候选规则，经创始人确认后写入 `style_samples`（`.local/style-samples/`）或账号 `prompts/`，从根源减少后续人工改稿量。

### 3.4 平台运营最佳实践对齐清单（2025–2026）
- **微信公众号**：算法重心已从打开率转向**完读率**与私域留存；交付前提供 3 组不同痛点切角的备选标题，前 300 字强制抛出核心结论/反常识，文末支持挂载带归因标识的私域/工具包引导卡（对应 `conversions` 表）。
- **知乎**：严打无实操支撑的 AI 车轱辘话；强制绑定 `ClaimLedger` 真实截图/数据锚点，优先结构化“痛点 → 原理 → 实测 → 结论”。
- **X**：Thread 首帖强观点 + 信息图/数据图替代纯文字墙。
- **B站 / 小红书（视频线）**：守住前 3–4 秒强钩子（`max_hook_s`）、强化“活人感”与章节分段，避免同质化流水线感。

---

## 4. 模块二：Obsidian 知识库单向投影（`Knowledge Vault Projection`）

### 4.1 准入条件
- 仅当作品拥有已登记的真实 `published_url` 时才允许投影（草稿与未过审内容不污染知识库）。
- 投影输出目录默认位于仓库外（如 `CONTENTOPS_VAULT_ROOT` 或 `.local/knowledge-vault/`），绝不将私有指标与草稿误提交至公开 Git。

### 4.2 Vault 目录布局与 Frontmatter
```text
<VAULT_ROOT>/
├── posts/YYYY-MM/<slug>.md     # 母稿正文 + 多平台 URL + T+7D 核心指标摘要
├── claims/<claim-id>.md        # 可复用的已验证事实卡片（含原始出处与验证日期）
├── topics/<topic-cluster>.md   # 自动聚合的专题 MOC，含 [[posts/...]] 与 [[claims/...]]
└── assets/index.md             # 脱敏截图/架构图逻辑索引（不复制大体积视频）
```

`posts/<YYYY-MM>/<slug>.md` 最小 Frontmatter：
```yaml
schema: contentops.vault-post/v1
content_id: "..."
account: "x-superplay-1024"
topic_cluster: "ai-agent"
platforms: ["wechat_article", "zhihu", "x"]
published_urls:
  wechat_article: "https://..."
claims: ["[[claims/CLM-001]]"]
evergreen: true
```

---

## 5. 模块三 & 四：长青翻新与读者线索桥接

1. **长青内容翻新与专题合集（`Evergreen Refresh & Bundler`）**
   - 当 `evergreen_flag = true` 且发布满 60/90 天、或关联技术栈有大版本更新时，`ops_brief.py` 标出 `REFRESH_CANDIDATE`；
   - 支持按 `topic_cluster` 从 Vault 聚合 5–10 篇高赞文章，一键打包为专题合集/专栏引流 PDF 大纲。
2. **评论区信号与线索桥接（`Audience Signal Bridge`）**
   - 人工摘录各平台评论区高频提问写入 `audience_signals`，AI 自动聚类出下周选题候选；高意向商业咨询线索经人工确认后脱敏转出至 OPC Blueprint。

---

## 6. 分阶段开发路线（不阻塞当前图文实战）

- **Phase 1（当前执行中）**：跑通图文 7 平台真实发布（`#382` 公众号 → `#296` X+知乎 → 其余 4 平台），再打通视频 6 平台。
- **Phase 2（积累 5–10 篇真实作品后）**：实现 SQLite `contentops.db` 初始化、CSV 导入与 `ops_brief.py` 到期时间窗提醒。
- **Phase 3（积累 15+ 篇后）**：实现 Obsidian Vault 单向投影器与 `preresearch.py` 历史资产查重提示。
- **Phase 4（规模化运营后）**：实现长青内容 60/90 天翻新提醒、AI 归因周报与轻量本地只读看板。
