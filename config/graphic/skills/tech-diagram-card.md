# Tech Diagram Card Skill Card

> 2026-12-26 二轮调研后重写（方法论蒸馏，原文已入库 `references/`）：
> - `JimLiu/baoyu-skills`: `baoyu-diagram`（architecture / flowchart / sequence / structural 四类图，手写 SVG 精确文字）、`baoyu-infographic`（21 布局 × 22 风格：bento-grid、hierarchical-layers、linear-progression、hub-spoke、circular-flow、comparison-matrix、binary-comparison、funnel、iceberg、timeline、tree-branching、venn、dashboard、winding-roadmap… + bold-graphic、technical-schematic、hand-drawn-edu、corporate-memphis、craft-handmade、storybook-watercolor…）。
> - `cathrynlavery/diagram-design`（27 种编辑级图表，品牌色/字体，拒绝 Mermaid-slop）、`coleam00/excalidraw-diagram-skill`（图表要论证 + 渲染后自检）、`op7418/guizang-social-card-skill`（Swiss 网格 / 单一锚点色 / validator）、`smixs/visual-skills`（prompt 槽位与约束）。
>
> **链路（2026-12-26）**：`diagram` / `table` / `code_card` 与封面一样走 **`codex → minimax → html`**。AI 画无字底图（下方模板），精确标题/副标题/数字由 HTML 居中卡片 overlay 叠加；AI 失败或 QC 拒绝时回退 HTML 全图渲染。

## 核心原则
1. **图表要论证，不是罗列**：一张图只回答一个清晰问题（如「5 个坑按杀伤力怎么排？」「钱浪费在哪一段？」「什么人该用、什么人不该用？」）。
2. **信息量下限（反「过于素雅」）**：每张图至少要承载 **3 个信息区块 或 6–12 个具体事实/数字/标签**（逐字来自 brief/文章）；不允许只有一个孤零零的标题 + 一张空卡片。
3. **代码与事实零错字**：文件名、类名、常量名（`GovernedChatOpenAI`、`HarnessProfile`、`run_limit=8`）和数字只能由确定性 HTML / overlay 渲染，**绝不让生图模型手绘文字**。

## 布局 × 风格矩阵（每张选 1 布局 + 1 风格）
| Layout（信息结构） | 适合内容 |
| --- | --- |
| `hierarchical-layers` | 分层架构、职责边界、能力栈（3–7 层） |
| `linear-progression` / `structural-breakdown` | 请求链路、流水线、组件拆解 |
| `hub-spoke` / `circular-flow` | 中心平台 + 周边角色、闭环流程 |
| `comparison-matrix` / `binary-comparison` | 选型对比、前后对比、值不值 |
| `bento-grid` / `dashboard` | 多指标速览、清单、速查卡 |
| `funnel` / `iceberg` | 转化漏斗、表象 vs 隐性成本 |
| `timeline` / `winding-roadmap` | 演变、里程碑、上手路线 |
| `tree-branching` / `venn` | 分类决策、交集关系 |

风格（选 1 种写死在 prompt）：`technical-schematic`（蓝图/等距线稿，默认工程向）、`bold-graphic`（粗描边 + 网点，观点/评测向）、`hand-drawn-edu`（白板手绘讲解，教程向）、`corporate-memphis`（扁平商务）、`craft-handmade`（纸艺拼贴）、`storybook-watercolor`（水彩）、`morandi-journal`（莫兰迪手账）、`retro-pop-grid`（复古波普）。

## 架构图专项规则（`diagram` 的 architecture 变体）
- 组件按**层/容器**分组（虚线框或底色块），每层有标题；组件用带语义色的小方块 + 短标签。
- 依赖/调用箭头要有方向、尽量少交叉；关键连线带 1–2 个词标注（请求 / 事件 / 异步写入）。
- 颜色有含义并给图例：屏幕/入口=蓝 `#0284C7`、服务=青绿 `#0D9488`、数据存储=石板 `#334155`、风险/禁止=红 `#991B1B`、提示/边界=琥珀 `#B45309`、已验证=绿 `#065F46`。
- 规模控制：主图 8–14 个节点；超过 20 个拆成「总览 + 细节」两张。
- 渲染后自检：无重叠、无文字溢出、无箭头穿过方框、标签不被遮挡（HTML 路径由 `_render_rule_check` 自动做 DOM 校验）。

## AI 无字底图 Prompt 模板（codex / minimax 共用，唯一占位符 `<图表结构隐喻>`）
```text
Create a rich bright modern editorial infographic illustration that supports a Chinese technology diagram card, 16:9. One clear visual concept: <图表结构隐喻>. Build a structured scene with 3 to 5 visual clusters arranged around the frame edges and top/bottom bands (simple flat-vector icons, layered blocks, connecting lines, nodes, arrows, small charts, gears, shields, documents) in slate grey #334155 and light blue #DBEAFE with one sky-blue #0284C7 accent, a small teal #0D9488 detail and one orange #D97706 arrow path; keep the central horizontal band (about 50% height) calm and light off-white #FFFFFF as a quiet panel for an exact Chinese title card overlay. Style: flat editorial infographic illustration, Swiss grid, subtle paper grain, crisp outlines, informative and lived-in, not empty minimalism, not photorealistic, no 3D gloss. Strictly no text, no letters, no numbers, no code symbols, no logos, no watermark, no dark background, no neon glow, no gradients.
```
- `<图表结构隐喻>` 写一句话的具体结构（例：「五条并行传送带，其中一条被过长账单缠住，右侧五张提示卡」）。
- 总 prompt ≤ 1450 字符；参考规则由 `image_router` 从 `references/`（`baoyu-infographic` 布局/风格、`golden-rules.md`、`font.md` + `compiled/diagram-directives.md`）自动注入。
- HTML overlay 提供精确标题 + 副标题（可放关键数字/清单，` · ` 分隔）；更多要点写进 brief `highlights` / 图注。

## HTML 兜底 / 叠字规范（skill 驱动）
- 画布：`1600×900`（16:9），内边距 ≥ 48px，`overflow: hidden`；渲染后 `_render_rule_check` DOM 校验 + 目视四边页脚无裁切。
- 背景 `#FFFFFF` / `#F8FAFC`；边框 `1.5–2px solid #CBD5E1/#E2E8F0`；接触阴影极轻 `rgba(15,23,42,0.04)`。
- 语义色固定：主结构/流程 `#0284C7`（底 `#F0F9FF`）、治理/中间件 `#0D9488`（底 `#F0FDFA`）、风险/禁止 `#991B1B`（底 `#FEF2F2`）、提示/边界 `#B45309`（底 `#FFFBEB`）、已验证 `#065F46`（底 `#ECFDF5`）。
- 严禁内部治理/调试字样上画面（`production_ready`、`publish_authorized`、`Fallback`、`1 : 1 SAFE`、分辨率水印等），渲染前过 `find_forbidden_image_labels`。
- 防页脚裁切：固定 1600×900 Flex 纵列时中间主区 `min-height: 0`、页头页脚 `flex-shrink: 0`；英文徽标 `white-space: nowrap`；表格 `table-layout: fixed`。
- 干净来源页脚：只标简洁真实来源与图号（如 `来源：Gaobao-Advisor @ 386c62b | X超玩 · 未来智能 | Fig 1/3`）。
