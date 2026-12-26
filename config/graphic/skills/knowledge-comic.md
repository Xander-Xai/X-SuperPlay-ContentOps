# Knowledge Comic Skill Card

> 2026-12-26 新建（方法论蒸馏，原文已入库 `config/graphic/skills/references/`）：
> - `JimLiu/baoyu-skills` · `baoyu-comic`（MIT）：6 画风 `ligne-claire / manga / ink-brush / chalk / minimalist / realistic` × 7 基调 `neutral / warm / dramatic / romantic / energetic / vintage / action` × 7 分镜 `standard / four-panel / cinematic / dense / splash / mixed / webtoon`；分镜先写 storyboard、角色先写 character template、逐页生成。
> - `helloianneo/ian-xiaohei-illustrations`（MIT，13.6k★）：一张图只讲一个核心结构；手绘克制配色；中文批注短（2–8 字）；不要做成 PPT。
> - `smixs/visual-skills` · `image`（CC BY 4.0）：正/负约束、quote text exactly；OpenAI Academy 图像提示指南、Gemini 图片最佳实践、MiniMax image-01 指南（≤1500 字符）。

## 适用场景
需要「把一个过程/翻车/转折讲成小故事」的正文位置：`asset_kind = comic`（16:9，1600×900）。链路同其他图片：`codex → minimax → html`。

## 画风 × 基调 × 分镜（每张锁定 1 画风 + 1 基调）
- 画风：`ligne-claire`（清晰线条，默认，彩色平涂）、`manga`（黑白网点）、`ink-brush`（水墨/毛笔）、`chalk`（黑板粉笔）、`minimalist`（极简线条）、`realistic`（写实）。
- 基调：`warm`（温和）、`energetic`（活泼）、`dramatic`（冲突）、`vintage`（复古）、`neutral`（冷静）、`action`（动作）。
- 分镜：`four-panel`（起承转合四格，默认）、`standard`（3–4 格大小不一）、`cinematic`（宽画幅电影感）、`webtoon`（竖条不适合 16:9，慎用）。
- 一致性：同一篇文章只用一个主角 + 一套画风；角色外形写进 prompt（发型/服装/主色），不要每格换人。

## 信息量 / 叙事下限（反「过于素雅」）
- 每格只表达 **1 个动作或 1 个转折**，4 格连成「起因 → 冲突/翻车 → 转折 → 结果」的小故事。
- 画面要有可辨识的道具、环境与表情；主体占每格 50%–70%，不要一格里只画一个小人站着。
- 网格：2×2 或 1×4；黑色 2px 格线、白色沟槽 8–12px；阅读顺序左上→右下。
- 气泡文字：AI 中文长句不可靠 → **尽量无文字或每格 ≤6 个短中文字符**；完整标题/说明交给文章图注或 HTML 层。

## AI Prompt 模板（codex / minimax 共用，唯一占位符 `<四格漫画内容>`）
```text
Create a bright editorial knowledge comic strip in a 1x4 horizontal grid on pure white #FFFFFF paper, four equal panels with clean 2px black borders and 10px white gutters, reading left to right. Story beats: <四格漫画内容>. Art style: ligne-claire, crisp medium-weight ink outlines with flat colour fills (warm cream #FFF7ED backgrounds, slate grey #334155, one sky-blue #0284C7 accent, orange #D97706 for motion, red #DC2626 for the problem), a single consistent main character across all four panels with the same hair and outfit. Each panel shows ONE clear action with recognisable props and a readable facial expression; the main character performs the core action in every panel. Mood: warm, light, slightly deadpan humour, never childish or cute. No text except at most one short 4-6 character Chinese sound effect, no paragraphs, no speech-bubble walls, no watermark, no logos, no dark background, no neon glow, no gradients, no photo-realism, no 3D gloss.
```
- 总 prompt ≤ 1450 字符；参考规则由 `image_router` 从 `references/`（`baoyu-comic` 画风/分镜/基调 + `compiled/comic-directives.md`）自动注入。
- HTML 兜底：同 skill 的语义色与网格；当前 HTML 模板为通用标题+副标题卡片（`knowledge-comic` 不参与居中叠字），可作占位/失败兜底。

## QA 清单
- 四格是否是同一个主角？每格是否只有一个动作？阅读顺序是否直观？
- 是否出现长段中文或乱码？有就改成无字/短语气词重出。
- 是否太可爱、太像 PPT、或画面太空？太素就增加道具、环境层次与动作线。
