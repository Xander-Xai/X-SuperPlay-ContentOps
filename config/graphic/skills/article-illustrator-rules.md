# Article Illustrator Rules Skill Card

> 原创蒸馏规则卡。方法论灵感：`JimLiu/baoyu-skills/baoyu-article-illustrator`（结构化配图分析）与 `vssinghh/article-illustrations`（16:9 留白隐喻）。未复制上游源码。

## 适用场景
根据文章章节内容，决定**在哪里插图、插什么类型的图、用什么提供方生成**。

## 章节 → `asset_kind` 路由表
| 章节内容类型 | 建议 `asset_kind` | 推荐提供方 | 说明 |
| --- | --- | --- | --- |
| 架构分工 / 调用链路 / 状态机 | `diagram` | `html` 直出 | 含精确代码符号与节点名，禁用 AI 直接绘字 |
| 多维度对比 / 选型清单 | `table` | `html` 直出 | 强可读性网格表 + 3 条行动提示卡 |
| 真实关键代码片段 | `code_card` | `html` 直出 | 等宽字体高亮，保持逐字真实 |
| 开篇痛点 / 情绪共鸣 / 概念隐喻 | `illustration` / `scene` | `codex` → `minimax` → `html` | 纯视觉隐喻，留白 40%+，最多 3 个短词 |

## 配图数量基线
- **头条号 / 公众号长文**：推荐 **3 张**正文图（大约每 600–900 字 1 张，避免大段文字墙）。
- **知乎 / CSDN / 掘金 / 微博**：推荐 **2–3 张**正文图（知乎必有 ≥1 张且必带 ALT/图注）。
- **X**：单图帖配 **1 张** `1600×900` 真实 PNG/JPEG + `≤2 句` ALT（无 URL）。

## Prompt 约束（`illustration` / `scene`）
- 明亮自然光、纯白 `#FFFFFF` 无缝背景、简洁实物/几何隐喻。
- 禁用：暗黑赛博科技背景、假人握手、抽象大脑发光球、PPT 堆满图标。
