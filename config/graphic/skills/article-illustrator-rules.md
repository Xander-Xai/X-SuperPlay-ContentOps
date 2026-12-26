# Article Illustrator Rules Skill Card

> 2026-12-26 二轮调研后重写（方法论蒸馏，未复制上游源码，原文已在 `references/`）：
> - `helloianneo/ian-xiaohei-illustrations`（MIT，13.6k★）：纯白手绘、主体 40–60%、留白 ≥35%、中文手写标注 ≤5–8 处（每处 2–8 字）、红橙蓝三色语义、**一张图一个核心动作/结构/隐喻**、不要做成 PPT 信息图。
> - `JimLiu/baoyu-skills`: `baoyu-article-illustrator`（Type × Style × Palette，6 类型 × 22 风格 × 3 配色；prompt 先落盘）、`baoyu-comic`（6 画风 × 7 基调 × 7 分镜）、`baoyu-infographic`（21 布局 × 22 风格）。
> - `vssinghh/article-illustrations`：16:9 横版 shot list 与留白隐喻。
> - `smixs/visual-skills` · `image`（CC BY 4.0）、OpenAI Academy、Gemini 图片最佳实践、MiniMax image-01 指南。

## 定位
让文章「读起来没压力」的**解释型插图 / 轻漫画**：不是装饰图，也不是 PPT 信息图，而是把一个认知动作、状态、对比或流程画成一张一眼能懂、愿意多看两秒的图。

## 选点（shot list，先想再画）
- 不要平均配图，只挑**认知锚点**：核心判断、前后对比、输入→输出闭环、常见坑、承接路径、角色状态变化、两个断点。
- 平台基线：公众号/头条 3 张；知乎/CSDN/掘金/微博 2–3 张；X 单图 1 张。

## 类型 × 风格矩阵（每张选 1 类型 + 1 风格，全篇锁定同一风格）
| Type（信息结构） | 画什么 | 适合 |
| --- | --- | --- |
| `scene` | 焦点主体 + 环境氛围 | 开篇痛点、情绪锚点 |
| `comparison` | 左右/前后分栏对比 | 选型、前后变化、值不值 |
| `workflow` | 步骤节点 + 箭头 | 流程、教程、自动化链路 |
| `framework` | 3–5 个模块 + 关系连线 | 架构/概念框架（轻量版） |
| `timeline` | 时间轴 + 事件节点 | 演变、里程碑 |
| `comic-strip` | 2–4 格小漫画 | 真实过程、吐槽、翻车→修复 |
| `infographic` | 分区 + 图标 + 短标注 + 关键数字 | 数据/清单/速查 |

风格（Style，写死在 prompt 里）：`sketch-notes`（白底手绘讲解，默认）、`flat-vector`（扁平编辑插画）、`bold-graphic`（粗描边漫画 + 网点）、`blueprint`（蓝图线稿）、`storybook-watercolor`（柔和水彩）、`notion`（极简扁平）、`hand-drawn-edu`（白板手绘）、`screen-print`（丝网印刷）。
配色（Palette）：`cool-slate`（默认：黑线 + 石板灰 + 天蓝 `#0284C7` + 橙 `#D97706` + 红 `#DC2626`）、`warm-cream`、`mono-ink`。

## 信息量下限（反「过于素雅」）
- 每张图必须包含 **1 个核心动作 + 3–5 个可辨识元素 + 至少 2 组关系（箭头/前后/输入→输出/因果）**；主体占画面 40%–60%，留白 ≥35% 但必须有一整块「有内容的安静区」，不允许全画面只有一个孤零零的物件。
- 中文标注 **5–8 处、每处 2–8 字**；数字与结论必须逐字来自 brief/文章（例：「60.4% 浪费」「3.42 亿输入」）。
- 颜色语义：黑=主线稿/主体；橙=主流程/箭头；红=问题/重点/警示；蓝=补充说明/系统状态。各色都不滥用。
- 一张图只讲一个核心结构，不要在图上写「流程图 / 架构图 / 常见坑」这类类型标题。

## AI Prompt 模板（codex / minimax 共用，唯一占位符 `<配图内容：一个核心动作 + 3-5 个元素 + 中文标注词>`）
```text
Create one standalone 16:9 horizontal Chinese article illustration, reader-friendly editorial explainer style. Core idea: <配图内容：一个核心动作 + 3-5 个元素 + 中文标注词>. Style: pure white #FFFFFF background, thin slightly wobbly black hand-drawn ink outlines, flat soft colour blocks (slate grey #334155, light blue #DBEAFE, one sky-blue #0284C7 accent), small orange #D97706 arrows for the main flow and one or two red #DC2626 marks for problems, clean product-sketch feeling, lots of breathing room. Composition: one clear focal scene occupying 45-60% of the frame with 3 to 5 recognisable objects and at least two visible relationships, a quiet empty block on one side, generous margins. Lighting: flat daylight graphic, no shadows, no gradients. Mood: curious, light, slightly playful, deadpan rather than cute. Strictly no paragraphs, no long text, no title in the top-left corner, no real UI screenshots, no photo-realism, no 3D gloss, no dark background, no neon glow, no PPT infographic look.
```
- **comic-strip 变体**：把 Style 换成「4-panel comic strip in 2×2 or 1×4 grid, clean black panel borders, white gutters 8-12px, ligne-claire / manga / ink-brush / chalk / minimalist art style, tone warm / energetic / dramatic / vintage; each panel shows ONE action, speech bubbles carry at most 6 Chinese characters or no text; the goal is a light 4-beat story, not a dense explainer」。
- 总 prompt ≤ 1450 字符（MiniMax）；参考规则由 `image_router` 从 `references/` 自动注入。
- AI 不画长文字/段落；标题与短副标题由 HTML overlay 精确叠加（`cover` 左侧、`diagram` 居中卡片）。如需更多中文标注，写进 `brief.highlights` 由 HTML 层渲染。

## HTML 兜底
沿用同一 `skill_id` 的版式与语义色；渲染后 DOM 校验（溢出/越界/字号）+ 目视检查。
