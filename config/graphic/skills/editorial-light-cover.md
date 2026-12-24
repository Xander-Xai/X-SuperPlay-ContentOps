# Editorial Light Cover Skill Card

> 原创蒸馏规则卡。方法论灵感：`op7418/guizang-social-card-skill`（Editorial / Swiss 网格）与 `JimLiu/baoyu-skills/baoyu-cover-image`（5 维封面定义）。未复制上游源码。

## 适用场景
7 个图文平台的封面（`cover`）与无字封面底图（`cover_art`）。

## 色彩与亮度硬约束（去 AI 味）
- **背景**：纯白 `#FFFFFF` 或极浅灰蓝 `#F8FAFC`（可叠加 5%–10% 低对比细网格）。
- **主文字**：深石板 `#0F172A`；副文字：`#475569`。
- **点缀色**：每张图最多 1 个主点缀色（默认天蓝 `#0284C7`），必要时 1 个辅助色（青绿 `#0D9488`）。
- **严禁**：暗黑发光底（`#0F1117` + 蓝紫光晕）、霓虹赛博粒子、塑料 3D 质感、过度圆角阴影、廉价渐变。

## 平台尺寸与安全区
- **公众号**：`1800×766`（`2.35:1`），标题控制在 10–18 字内，核心元素四周留 `≥60px`。
- **知乎 / CSDN / 掘金 / 头条 / 微博 / X**：`1600×900`（`16:9`），核心标题与视觉放在居中 60%–70% 安全区，避免被信息流裁切。

## AI 无字底图 Prompt 模板（`codex` / `minimax` 优先）
```text
Bright daylight-clean editorial cover art on a seamless pure #FFFFFF white background,
subtle architectural geometry in cool slate grey and one crisp sky-blue (#0284C7) accent,
generous negative space on the left for Chinese headline overlay, flat minimalist Swiss print aesthetic,
NO text, NO letters, NO dark background, NO glowing particles, NO gradients.
Topic metaphor: <一句话视觉隐喻>
```

## 自检清单（含 2026-12-23 审计沉淀）
1. 手机缩略图 0.5 秒能否看懂主题？
2. 标题有没有孤字换行或贴边裁切？（宽幅 `2.35:1` 封面启用 `text-wrap: balance` + 字号自适应，并静默用 CSS 约束居中 `1:1` 安全区，绝不把 `1 : 1 SAFE` 印在画面上。）
3. 封面右侧拒绝空矩形块：HTML 兜底需带主题标签/结构层级（通过参数注入，严禁在通用渲染器里写死单一业务词）。
4. 图内与页脚绝不出现 `Fallback`、分辨率水印、`production_ready`、`publish_authorized` 或重复 kicker。
5. 是否完全没有暗黑光晕/AI 塑料味？
