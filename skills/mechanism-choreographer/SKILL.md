---
name: mechanism-choreographer
description: "技术机制编导 Skill：把技术概念映射到 4 大数据驱动通用视觉原语（cycle_graph / slot_matrix / formula_derivation / live_workflow），严禁正片核心段用纯文字列表卡敷衍，强制因果步进动作与词级时间锚点。"
---

# Mechanism Choreographer（技术机制编导）

## 1. 铁律：先选原语，再填 JSON，严禁在项目目录手写散装代码

任何新题材（Agent、RAG、MCP、MoE、KV Cache、开源工具实操）**必须**优先通过 `config/engine_registry.json` 与 `src/contentops/media/engine_router.py` 路由至通用原语 JSON Schema（`script/script.json`），禁止每做一条片子就新建 `scenes/hf_*.html` 或 `scenes/manim_*.py`（仅在通用原语确定无法表达的极少数特例才允许）。

## 2. 概念 → 视觉原语路由决策表

| 讲解概念 / 机制类型 | 必选 `beat_type` 槽位 | 调度引擎 | 适用原语与核心数据结构 |
|---|---|---|---|
| **循环 / 状态机 / 调用链 / 死循环**（Agent ReAct、RAG 重试、MCP Tool Calling、状态流转） | `cycle_graph` | `manim` | `CycleGraphScene`：`nodes`（必带 Lucide `icon`）+ `edges`（含 `kind: "feedback"` 弯曲回边与 `Yes/No` 分支）+ `events`（`trigger_keyword` 绑定发光脉冲、`loop_counter`、`camera: "focus"`） |
| **显存 / 上下文窗口 / 槽位 / 矩阵路由**（KV Cache、Context Overflow、PagedAttention、MoE 专家路由、Tokenizer 切块） | `slot_matrix` | `hyperframes` | `SlotMatrixStage`：`slot_matrix` 对象（`phases` 阶段条、`items` 左流→SVG 连线→右槽位、`overflow_alert` 爆窗红警、`counter_from -> counter_to` 实时计数器） |
| **数学公式 / 向量点积 / 复杂度推导**（Attention、Loss、Cosine、Scaling Law） | `formula_derivation` | `manim` | `FormulaFocusScene`：`formula_steps`（真 TinyTeX `tex_parts` + `TransformMatchingTex`）+ `focus_terms`（`term_index` + `trigger_keyword` + `camera_focus_on` 几何箭头注释） |
| **开源项目 / 工具实操 / 终端跑通**（CLI 评测、工作台实测、Bug 现场，面向 `x-superplay-1024`） | `live_workflow` | `hyperframes` | `LiveWorkflowStage`：`live_workflow` 对象（`pages` 多页切换/录屏、2.5D 倾斜漫游、`cursor_steps` 光标轨迹+点击波纹+聚光灯压暗、`terminal_lines` 打字机、`hud` 状态角标） |
| **3 秒反常识开场钩子**（痛点对比 / 数字冲突） | `hook_card` (`HOOK_FULL`) | `hyperframes` | `strike_value` + `new_value` / `hero_stat` + `bars` 对比条 + `points`（每点必配 `trigger_keyword`） |
| **结尾破局方案 / 工程权衡收口**（高潮金句 / 行动清单） | `insight_cards` (`KINETIC_CALLOUT`) | `hyperframes` | `counter_to` / `hero_stat` + `gauge_label` + `dropout_keyword`（金句前 BGM 骤停）+ 3 条带图标可落地方案 |

## 3. 正片核心段硬规矩（禁止列表卡敷衍）

1. **核心机制段禁用纯文字列表卡**：第 2、3 拍讲解系统机制时，**严禁**只用 `CONCEPT_CARD`（标题 + 3 行 bullet 文字）敷衍交差，必须选用 `cycle_graph`、`slot_matrix`、`formula_derivation` 或 `live_workflow` 之一。
2. **每个 Beat 必须具备因果步进动作**：
   - `cycle_graph` 至少包含 1 条 `feedback` 或条件分支边 + `events` 脉冲流动 + 至少 1 次 `camera: "focus"`。
   - `slot_matrix` 至少包含 3 个按词级锚点逐行写入的 `items` + 实时计数器或溢出告警。
   - `formula_derivation` 必须有 `TransformMatchingTex` 或 `focus_terms` 逐项推镜注释，禁止静态堆 3 个矩形框。
   - `live_workflow` 在 `x-superplay-1024` 上优先承接真实裁剪 `.mp4`/截图；在 `x-superplay-future-intelligence`（禁止手动录屏）上只能用静态代码/架构卡片，严禁出现鼠标指针操作录屏。
3. **强制词级时间锚点（Audio-First Sync）**：
   - 所有 `items`、`events`、`focus_terms`、`points`、`pips`、`dropout_keyword` 必须绑定口播稿中的真实关键词（`trigger_keyword`），由 `scripts/render_hyperframes.py` 与 `scripts/manim_scenes.py` 从 MiniMax `word_timestamps.json` 自动对齐毫秒时间戳。
   - 任何单拍静态停留不得超过 4.0 秒（Manim `> 4.0s` 必须经 `sub_beats` 或 `events` 切分，HyperFrames 由 `_collect_visual_events_ms` 强制校验）。
