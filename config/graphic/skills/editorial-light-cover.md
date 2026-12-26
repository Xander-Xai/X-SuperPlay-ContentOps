# Editorial Light Cover Skill Card

> 2026-12-26 二轮调研后重写（方法论蒸馏，未复制上游源码，原文已入库 `config/graphic/skills/references/`）：
> - `JimLiu/baoyu-skills`: `baoyu-cover-image`（六维：type/palette/rendering/text/mood/font，prompt 先落盘）、`baoyu-infographic`（21 布局 × 22 风格，风格库可直接借给封面）、`baoyu-comic`（画风 × 基调）、`baoyu-article-illustrator`（Type × Style × Palette）。
> - `helloianneo/ian-xiaohei-illustrations`（MIT，13.6k★）：纯白手绘、主体 40–60%、空白 ≥35%、中文手写标注 ≤5–8 处且每处 2–8 字、红橙蓝三色语义、一张图一个核心动作。
> - `smixs/visual-skills` · `image`（CC BY 4.0）：主体/构图/风格/光线/约束五槽；拒绝 tag soup 与空泛形容词。
> - OpenAI Academy 图像提示指南、Google Gemini 图片生成最佳实践、MiniMax image-01 指南（≤1500 字符、一个明确主体、避免冲突风格）。
> - `op7418/guizang-social-card-skill`：Swiss / Editorial 双系统、单一锚点色、文字压图先留 quiet zone。

## 适用场景
7 个图文平台的封面（`cover`）与无字封面底图（`cover_art`）。链路固定 `codex → minimax → html`。

## 视觉立场（所有 provider 共用）
- **不要把封面做成「白底 + 一个小物件」的极简海报**：主体必须是一幅**有动作、有 3–5 个可辨识元素、有前后层次**的小场景（人物/机器/工作台/道具/背景建筑/光影），占画面约 45%–60%。
- 底色 `#FFFFFF` / `#F8FAFC`；主字 `#0F172A`；副字 `#475569`；唯一主点缀 `#0284C7` + 辅 `#0D9488`；警告可用橙 `#D97706`、红 `#DC2626`（各 ≤1 处）。
- 右侧 60% 放主体场景；左侧 40% 保持干净留白给大标题（HTML overlay）。
- 可选风格（按内容情绪选 1 种，并在 prompt 里写死，不同时混用）：
  - `flat editorial`（默认：扁平编辑插画，层次丰富）
  - `bold-graphic`（高对比粗黑描边 + 网点，适合观点型/评测型）
  - `technical-schematic`（蓝图/等距线稿，适合工程拆解）
  - `storybook-watercolor`（柔和水彩，适合叙事/人文）
  - `hand-drawn-edu`（白板手绘讲解风，适合方法论/教程）
  - `craft-handmade`（纸艺拼贴，适合轻观点/生活方式）
- 严禁：暗黑发光底、霓虹赛博粒子、塑料 3D、廉价渐变、空无一物的极简白底、满屏文字墙。

## 文字规则（硬约束）
- AI 生图模型**不得在底图上画任何文字、字母、数字、logo、水印**。
- 精确中文标题、副标题、kicker 一律在生图之后由 HTML overlay 叠加；标题取 brief 原文，10–18 字内，`text-wrap: balance`。

## AI 无字底图 Prompt 模板（codex / minimax 共用，唯一占位符 `<主题视觉隐喻>`）
```text
Create a rich modern editorial cover illustration for a technology magazine, one clear visual concept: <主题视觉隐喻>. Build a complete little scene on the right 60% of the frame: 3 to 5 recognisable objects, one main character or machine performing a clear action, layered foreground / midground / background with depth, mid-tone slate grey #334155 shapes, light blue #DBEAFE and off-white #F8FAFC surfaces, one confident sky-blue #0284C7 accent and a small teal #0D9488 detail; small orange #D97706 motion arrows if useful. Leave the left 40% clean off-white #FFFFFF negative space for a Chinese headline overlay. Style: flat editorial vector illustration with subtle paper grain, crisp outlines, Swiss print composition, lively and informative, readable at thumbnail size, not photorealistic, no 3D gloss. Lighting: soft diffused daylight from upper left. Strictly no text, no letters, no numbers, no logos, no watermark, no dark background, no neon glow, no gradients, no empty minimalism.
```
使用要点：
- `<主题视觉隐喻>` 写一句话的具体场景（谁/什么/在做什么/和什么较劲），不要只写产品名。
- 总 prompt ≤ 1450 字符（MiniMax 限制）；风格只选一种。
- 模型返回无字底图；过白/过空（luma stddev 过低）由技术 QC 拒绝并回退。

## HTML 兜底版式规则
- 画布：公众号 `1800×766`（2.35:1）；其余平台 `1600×900`（16:9）。
- 右侧层级卡来自 brief `highlights`（不写死业务词）；单一 accent 色、发丝边框、极轻接触阴影。
- 宽幅 2.35:1 保留居中 1:1 分享安全区；出图后 DOM 校验（溢出/越界/字号）并目视检查四边 ≥60px 安全区、无 `Fallback`/分辨率水印/内部 gate 文案。
