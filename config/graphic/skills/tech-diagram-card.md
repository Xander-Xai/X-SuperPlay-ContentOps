# Tech Diagram Card Skill Card

> 原创蒸馏规则卡。方法论灵感：`cathrynlavery/diagram-design`（无冗余阴影 Swiss 网格技术图）与 `coleam00/excalidraw-diagram-skill`（图表用于论证 + 渲染后自检）。未复制上游源码。

## 核心原则
1. **图表要论证，不是罗列**：每张图只回答一个清晰工程问题（例如“三层各自管什么？”“怎么防失控烧钱与越权？”“什么时候选哪一层？”）。
2. **代码与事实零错字**：所有文件名、类名、常量名（如 `GovernedChatOpenAI`、`HarnessProfile`、`run_limit=8`）必须走确定性 HTML/SVG 渲染，**绝不让生图模型手绘**。

## 排版规范
- 画布：`1600×900`（`16:9`），内边距 ≥ `48px`，容器设 `overflow: hidden` 并在出图后**强制目视检查四边与页脚无裁切**。
- 背景：`#FFFFFF` 或 `#F8FAFC`；边框：`1.5–2px solid #CBD5E1/#E2E8F0`；极轻接触阴影（`rgba(15,23,42,0.04)`）。
- 语义色固定：
  - 主结构/流程：天蓝 `#0284C7`（底 `#F0F9FF`）
  - 治理/中间件：青绿 `#0D9488`（底 `#F0FDFA`）
  - 风险/禁止项：暗红 `#991B1B`（底 `#FEF2F2`）
  - 提示/边界：琥珀 `#B45309`（底 `#FFFBEB`）
  - 已验证通过：翠绿 `#065F46`（底 `#ECFDF5`）

## 必做目视验收项与防踩坑规范（2026-12-23 审计沉淀）
1. **严禁内部治理/调试字样上画面**：图内与页脚不得出现 `production_ready`、`publish_authorized`、`静态核验`、`未触发真实外部模型调用`、`Fallback`、`1 : 1 SAFE`、分辨率水印。每次渲染 HTML 前必须先过 `image_router.find_forbidden_image_labels()` 和 `platform_audit.find_internal_metadata_leaks()`。
2. **防页脚裁切布局硬约束**：画布为固定 `1600×900` 的 Flex 纵列时，中间主区容器**必须**加 `min-height: 0`，页头与页脚**必须**加 `flex-shrink: 0`；出图后目视确认底边页脚完整可见。
3. **防徽标/表格单字折行**：英文技术名徽标（如 `Deep Agents`、`LangGraph`）**必须**加 `white-space: nowrap`；多列表格**必须**设 `table-layout: fixed` 并显式分配 `<colgroup>` 列宽，避免单字换行。
4. **干净来源页脚**：只标注简洁的真实来源与图号（例如 `来源：Gaobao-Advisor @ 386c62b | X超玩 · 未来智能 | Fig 1/3`），不贴免责声明。
