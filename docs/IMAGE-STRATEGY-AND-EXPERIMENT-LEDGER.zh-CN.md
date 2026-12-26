# 图文配图策略、Skill 借鉴台账与实验记录

> 本文档是 **X-SuperPlay-ContentOps 图文生图/配图策略的活台账**。机器可读权威配置在 [image-strategies.yaml](../config/platforms/image-strategies.yaml)，统一执行入口为 [graphic_image.py](../scripts/graphic_image.py)（路由引擎：[image_router.py](../src/contentops/graphic/image_router.py)）。
>
> **核心目的**：避免每次生图各写各的脚本、杜绝重复踩同一个已失败方案（A 方案效果不好 → 标 `TRIED_REJECTED` → 下次路由器自动跳过）。

---

## 一、三级生图回退机制与适用边界

运营指令确立的默认优先级：**`codex`（订阅内生图） → `minimax`（M Plan 套餐内生图） → `html`（本地 Playwright 明亮瑞士风兜底）**。

**2026-12-26 运营指令（覆盖旧版按 kind 分路由）：所有 `asset_kind` 统一走 `codex → minimax → html`，没有任何 kind 走 HTML 直出；每个 kind 对应的 skill 卡同时驱动 AI prompt 与 HTML 渲染/叠字。**

| 资产类型 (`asset_kind`) | 默认路由顺序 | 说明 |
| --- | --- | --- |
| `illustration` / `scene` | `codex` → `minimax` → `html` | 纯视觉隐喻；无需叠字 |
| `cover_art` | `codex` → `minimax` → `html` | **无字**封面底图（无叠字） |
| `cover` | `codex` → `minimax` → `html` | AI 无字底图 + HTML 左侧标题叠字；AI 失败/QC 拒绝时回退 HTML 全图 |
| `diagram` / `table` / `code_card` | `codex` → `minimax` → `html` | AI 无字底图 + HTML 居中卡片精确叠字（标题/副标题/数字）；AI 失败/QC 拒绝时回退 HTML 全图。回退链强制：`requested_order` 与配置不一致时 `chain_policy_state` 标记 `PROVIDER_CHAIN_BYPASSED`，交付门禁拒绝 |

**安全与成本边界：**
- `codex` 走本地已认证 Codex CLI 订阅额度；
- `minimax` 强走 [generate_image.py](../scripts/generate_image.py) + `BillingGuard`，**仅限套餐内额度**，禁止误触发按量计费；
- 每次出图生成 `.receipt.json` 旁车回执，完整记录 `provider_used`、`fallback_triggered`、`attempts[]`、`skill_id`、`strategy_id`、`sha256` 与 `production_ready: false`（所有图片仍须人工目视验收）。

---

## 二、七个图文平台出图规格与明亮去 AI 味最佳实践

| 平台 | 封面硬规格 | 正文内图要求 | 2025–2026 明亮清爽去 AI 味最佳实践 |
| --- | --- | --- | --- |
| **微信公众号** | `2.35:1`（推荐 `1800×766`）；次条分享 `1:1` | 必有封面，缺本地内图阻断；推荐 **3 张**（宽 `1080px+`） | 扁长图别塞长标题；纯白/浅灰蓝底 + 3–8 字核心钩子 + 极简结构图 |
| **知乎** | `16:9`（`1600×900`） | 至少 **1 张**内图且 **ALT/图注必填** | 克制专业：浅底架构对比图/信息图明显优于浮夸 AI 概念图 |
| **CSDN** | `16:9`，宽 `≥1200px` | 禁非 `csdnimg.cn` 外链热链；坏图阻断 | 开发者反感塑料 AI 图；首选清晰架构图、选型表、代码卡 |
| **掘金** | `16:9`（`1600×900`） | 缺本地内图阻断 | 明亮工程风 + 清晰技术栈词条 + 充足留白 |
| **头条号** | `16:9`，宽 `≥800px` | 至少 1 张，`<3 张` 软告警；推荐 **3 张**（宽 `≥600px`） | 信息流 0.5 秒扫读：浅底大字 + 单重点色 + 每 500–800 字一张图 |
| **微博** | `16:9`（头条文章必填） | 至少 **1 张**内图 | 核心内容放**居中 60% 安全区**，多图色调统一明亮 |
| **X** | `image` 模式必为真实 PNG/JPEG `1600×900` | **ALT 必填**（≤2 句、无 URL）；禁 SVG | 浅底高对比图在暗黑时间线里最醒目；四角不放关键文字 |

**全平台通用反 AI 味禁令**：禁用暗黑发光底、青紫渐变、赛博朋克粒子、廉价塑料质感插画、假握手/光束人物图。

---

## 三、借鉴的 GitHub 开源生图/配图 Skills 台账

> 说明：以下项目仅吸收其**方法论、比例规范与结构约束**，编写为本仓库原创规则卡（位于 `config/graphic/skills/`），**未盲拷未清权的上游源码**。

| 上游仓库 | 借鉴要点 | 本地落点 | 状态 |
| --- | --- | --- | --- |
| [JimLiu/baoyu-skills](https://github.com/JimLiu/baoyu-skills)（`baoyu-cover-image` / `baoyu-article-illustrator`） | 5 维封面定义（类型×配色×渲染×文字×情绪）；按文章结构自动拆解配图点（`Type × Style × Palette`） | [editorial-light-cover.md](../config/graphic/skills/editorial-light-cover.md) · [article-illustrator-rules.md](../config/graphic/skills/article-illustrator-rules.md) | `ADOPTED` |
| [op7418/guizang-social-card-skill](https://github.com/op7418/guizang-social-card-skill) | 公众号 `21:9` + `1:1` 封面配对；*Editorial* 杂志风与 *Swiss Internationalism* 网格高对比 | [editorial-light-cover.md](../config/graphic/skills/editorial-light-cover.md) | `ADOPTED` |
| [cathrynlavery/diagram-design](https://github.com/cathrynlavery/diagram-design) | 无多余阴影、强网格排版、单文件自包含 HTML/SVG 技术图（治 Mermaid-slop） | [tech-diagram-card.md](../config/graphic/skills/tech-diagram-card.md) | `ADOPTED` |
| [coleam00/excalidraw-diagram-skill](https://github.com/coleam00/excalidraw-diagram-skill) | “图表要论证而非罗列”原则 + 渲染后自检裁切/对比度 | [tech-diagram-card.md](../config/graphic/skills/tech-diagram-card.md) | `ADOPTED` |
| [vssinghh/article-illustrations](https://github.com/vssinghh/article-illustrations) | 16:9 横版文章配图 shot list 与留白隐喻构图 | [article-illustrator-rules.md](../config/graphic/skills/article-illustrator-rules.md) | `ADOPTED` |
| [smixs/visual-skills](https://github.com/smixs/visual-skills)（`image`，CC BY 4.0） | 主体 / 构图 / 风格 / 光线 / 约束五槽 prompt 模板；拒绝 tag soup、空泛形容词与长否定清单；模型差异（NB vs GPT Image） | [editorial-light-cover.md](../config/graphic/skills/editorial-light-cover.md) · [article-illustrator-rules.md](../config/graphic/skills/article-illustrator-rules.md) | `ADOPTED`（2026-12-25 补研） |
| [OpenAI Academy · Creating images with ChatGPT](https://openai.com/academy/image-generation) | 用途 + 主体 + 场景 + 风格 + 构图 + 光线 + 短而具体的约束；图中文字要短、放引号、给位置与字体 | [editorial-light-cover.md](../config/graphic/skills/editorial-light-cover.md) | `ADOPTED`（2026-12-25 补研） |
| [Google Gemini 图片生成最佳实践](https://docs.cloud.google.com/gemini/platform/models/capabilities/gemini-image-generation-best-practices) | 具体视觉属性、后→中→前空间层次、正面描述目标、镜头/光线前置、直接写 hex 色值 | [editorial-light-cover.md](../config/graphic/skills/editorial-light-cover.md) | `ADOPTED`（2026-12-25 补研） |
| MiniMax image-01 prompt 指南（[社区适配说明](https://github.com/0xsline/openchatcut/blob/HEAD/src/agent/skills/image-gen/references/image-01.md) / 官方 API 限制） | prompt ≤1500 字符；`[主体]+[场景/环境]+[构图]+[光线]+[风格/媒介]+[用途]+[约束]`；一个明确主体、避免冲突风格词；图中中文文字不可靠 | [editorial-light-cover.md](../config/graphic/skills/editorial-light-cover.md) · [article-illustrator-rules.md](../config/graphic/skills/article-illustrator-rules.md) | `ADOPTED`（2026-12-25 补研） |
| [JimLiu/baoyu-skills · prompt-template](https://github.com/JimLiu/baoyu-skills) | 封面 prompt 先落盘再调用后端；Content Context / Visual Design / Text Elements / Composition（内容隐喻）/ 字体与 mood 分节；标题必须取原文原词 | `image_router._skill_prompt_template` + 回执 `prompt_used` / `skill_sha256` | `ADOPTED`（2026-12-25 补研） |
| [JimLiu/baoyu-skills · baoyu-infographic](https://github.com/JimLiu/baoyu-skills)（MIT） | 21 种信息布局（bento-grid、hierarchical-layers、linear-progression、hub-spoke、circular-flow、comparison-matrix、funnel、iceberg、timeline…）× 22 种视觉风格（technical-schematic、bold-graphic、hand-drawn-edu、storybook-watercolor、corporate-memphis…）；结构化内容模板逐字保留数据 | `config/graphic/skills/references/baoyu-infographic/`（已入库）→ `tech-diagram-card.md` / `editorial-light-cover.md` | `ADOPTED`（2026-12-26 二轮） |
| [JimLiu/baoyu-skills · baoyu-comic](https://github.com/JimLiu/baoyu-skills)（MIT） | 6 画风（ligne-claire、manga、ink-brush、chalk、minimalist、realistic）× 7 基调（warm、energetic、dramatic…）× 7 分镜（four-panel、standard、cinematic…）；storyboard / character template | `config/graphic/skills/references/baoyu-comic/` → 新 skill `knowledge-comic.md`（`asset_kind=comic`） | `ADOPTED`（2026-12-26 二轮） |
| [JimLiu/baoyu-skills · baoyu-diagram](https://github.com/JimLiu/baoyu-skills)（MIT） | architecture / flowchart / sequence / structural 四类图的节点、连线、标注与自检规则；手写 SVG 精确文字 | `config/graphic/skills/references/baoyu-diagram/` → `tech-diagram-card.md` 架构图专项 | `ADOPTED`（2026-12-26 二轮） |
| [helloianneo/ian-xiaohei-illustrations](https://github.com/helloianneo/ian-xiaohei-illustrations)（MIT，13.6k★） | 纯白手绘、主体 40–60%、留白 ≥35%、中文手写标注 ≤5–8 处（2–8 字）、红橙蓝三色语义、一张图一个核心动作、不要 PPT 化 | `config/graphic/skills/references/ian-xiaohei-illustrations/` → `article-illustrator-rules.md` / `knowledge-comic.md` / 封面「反过于素雅」规则 | `ADOPTED`（2026-12-26 二轮） |
| [JimLiu/baoyu-skills · baoyu-article-illustrator](https://github.com/JimLiu/baoyu-skills)（MIT） | Type × Style × Palette 三维（6 类型 × 22 风格 × 3 配色）；prompt 先落盘；LABELS 必须用真实数据 | `config/graphic/skills/references/baoyu-article-illustrator/` → `article-illustrator-rules.md` | `ADOPTED`（2026-12-26 二轮） |

> **Skill 生效保障（2026-12-25）**：
> - **参考原文已入库**：`config/graphic/skills/references/` 下按 commit 固定拉取了 `baoyu-cover-image`（MIT）与 `visual-skills-image`（CC BY 4.0，含 LICENSE/NOTICE）的 SKILL 与关键 references；`manifest.json` 记录每个文件的上游 URL、commit、字节数与 sha256。
> - **每次生图自动加载**：`image_router` 读取 skill 卡的 ```text``` 模板 + `references` 清单 + `rules_file`（`references/compiled/*-directives.md`），codex / minimax 的 prompt 同时包含 skill 模板与参考规则；HTML 渲染后用 Playwright DOM 校验（溢出 / 文本越界 / 最小字号）并沿用同一 `skill_id` 与 brief `highlights`。
> - **可审计**：回执记录 `skill_id`、`skill_path`、`skill_sha256`、`skill_template_applied`、`skill_references[]`、`skill_reference_rules_file/sha256`、`reference_directives_applied`、`html_rule_check`、`prompt_used`。
> - **Style / Layout 可切换（2026-12-26）**：`config/platforms/image-strategies.yaml` 新增 `style_catalog`（14 种风格：flat-editorial、bold-graphic、technical-schematic、hand-drawn-edu、sketch-notes、storybook-watercolor、craft-handmade、corporate-memphis、ligne-claire、manga、ink-brush、chalk、minimalist、notion）与 `layout_catalog`（18 种布局：split-left、full-bleed、single-scene、center-band、bento-grid、hierarchical-layers、linear-progression、hub-spoke、circular-flow、comparison-matrix、before-after、funnel、iceberg、timeline、tree-branching、venn、four-panel、dashboard）；`graphic_image.py generate --style <id> --layout <id>` 替换 skill 模板里的 `{{STYLE}}` / `{{LAYOUT}}` 槽位，未知 id 直接失败（`UNKNOWN_STYLE` / `UNKNOWN_LAYOUT`），选择结果写入回执 `style` / `layout` / `style_explicit` / `layout_explicit`；未指定时取 `asset_routing.<kind>.default_style/default_layout`。
> - 测试 `tests/test_image_router.py` 校验：模板/参考规则进入 prompt 且 ≤1450 字符、manifest 哈希与磁盘文件一致、回退链不可绕过、HTML 规则校验、style/layout 替换与校验、comic 接线。

---

## 四、持久实验台账（避免重复踩坑）

| exp_id | 日期 | 平台/范围 | 资产类型 | `strategy_id` | 提供方 | 状态 | 结论与下次避免事项 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `EXP-20261223-01` | 2026-12-23 | 7 平台（尤其知乎） | `cover` | `dark-editorial-v1` | `html` | `TRIED_REJECTED` | 暗黑 `#0F1117` + 蓝光渐变沉重偏 AI 味，且知乎曾误用旧图 `cover-169.png`。**已在 `image-strategies.yaml` 标记禁用，路由器自动跳过。** |
| `EXP-20261223-02` | 2026-12-23 | 7 平台 | `cover` / `diagram` / `table` | `editorial-light-swiss-html` | `html` | `ADOPTED` | 白底 `#FFFFFF/#F8FAFC` + `#0284C7` 点缀，明媚清爽、文字精确零乱码，已用于 `gaobao-lc-lg-da-20261223` 全部 4 张新图（`cover-235` / `cover-16x9` / `fig2` / `fig3`）。 |
| `EXP-20261223-03` | 2026-12-23 | 7 平台 | `cover` / `illustration` / `scene` | `codex-editorial-light-v1` | `codex` | `CANDIDATE` | 已接入回退链 #1（本机 CLI 可用），待真实主题出图目视验收后升级或淘汰。 |
| `EXP-20261223-04` | 2026-12-23 | 7 平台 | `cover` / `illustration` / `scene` | `minimax-mplan-image01-v1` | `minimax` | `CANDIDATE` | 已接入回退链 #2（本机 `mmx` 与 key 可用，强锁套餐内额度），待真实出图验收。 |
| `EXP-20261223-05` | 2026-12-23 | 7 平台封面 | `cover` | `diagram-design-hybrid` | `codex` + `html` | `DEFERRED` | 组合策略尚无实现，已从机器路由配置移除；实现组合生成器后再重新登记候选。 |

---

## 五、如何记录实验结论 & 防止重复试错

1. **查看当前策略与健康探测**（不触发计费）：
   ```powershell
   python scripts\graphic_image.py health
   python scripts\graphic_image.py strategies
   ```
2. **某个方案不好用 → 一键标为 `TRIED_REJECTED`（路由器下次自动跳过）**：
   ```powershell
   python scripts\graphic_image.py record-outcome --strategy <strategy_id> --status TRIED_REJECTED --reason "具体不好用的原因"
   ```
   同时在本文件第四节追加一行实验记录，确保人机两份台账一致。
3. **统一出图命令（自动走 `codex -> minimax -> html` 回退）**：
   ```powershell
   python scripts\graphic_image.py generate --platform zhihu --kind cover --prompt "..." --title "..." --out assets\cover-16x9.png
   ```
4. **人工目视验收并核对策略台账**：
   ```powershell
   python scripts\graphic_image.py review --image assets\cover-16x9.png --reviewer "Founder" --opinion "核对文字、裁切、事实和平台尺寸" --confirm
   python scripts\graphic_image.py audit-ledger
   ```
   验收回执绑定图片 SHA-256；图片改变后必须重新验收。交付门禁读取生成回执和对应验收回执。

### 附：七平台唯一主链路验收矩阵（消灭双轨）

| 平台交付入口 | 封面生成主链 | 内图生成主链 | 预览/浏览器启动器 | 旧重复直调已清理 |
| --- | --- | --- | --- | --- |
| `scripts/gzh_deliver.py` | `image_router.ensure_cover`（`--regen-cover --image-mode`） | `image_router.ensure_inline_images`（`--regen-images`） | `browser_runtime`（经 `image_router`） | ✅ 已移除内联 `render_wechat_cover_html` + 裸 Playwright 启动 |
| `scripts/zhihu_deliver.py` | `image_router.ensure_cover`（优先 `brief.cover`） | `image_router.ensure_inline_images`（`--regen-images`） | `browser_runtime.launch_chromium` | ✅ `_render_cover_png` 已委托 `image_router` |
| `scripts/csdn_deliver.py` | `image_router.ensure_cover` | `image_router.ensure_inline_images`（`--regen-images`） | `browser_runtime.launch_chromium` | ✅ `_render_cover_if_needed` 已委托 `image_router` |
| `scripts/juejin_deliver.py` | `image_router.ensure_cover` | `image_router.ensure_inline_images`（`--regen-images`） | `browser_runtime.launch_chromium` | ✅ 已接入统一主链（Claude Opus 协同完成，Coordinator 修正顺序） |
| `scripts/toutiao_deliver.py` | `image_router.ensure_cover`（新增 `--regen-cover`） | `image_router.ensure_inline_images`（`--regen-images`） | `browser_runtime.launch_chromium` | ✅ 已接入统一主链（Claude Opus 协同完成） |
| `scripts/weibo_deliver.py` | `image_router.ensure_cover`（新增 `--regen-cover`） | `image_router.ensure_inline_images`（`--regen-images`） | `browser_runtime.launch_chromium` | ✅ 已接入统一主链 |
| `scripts/x_deliver.py` | `image_router.ensure_cover`（新增 `--regen-image`） | 单图模式（`image` + `ALT`） | `browser_runtime.launch_chromium` | ✅ 已接入统一主链 |

> **唯一入口边界**：图文线 7 个平台的封面与内图统一走 `contentops.graphic.image_router`（CLI：`scripts/graphic_image.py`）。`scripts/codex_imagegen.py` 与 `scripts/generate_image.py` 仅作为其下层 Provider Backend（`generate_image.py` 同时继续服务视频线）。

### 附：本次排查的工作流 vs 执行根因归档

- **工作流 Bug（已修代码）**：
  - `wechat_draft.py` 拿含内联 CSS 的 HTML 总长度（68k）比 20,000 字上限误拦 → 已改为按可见纯文本计数 + `1 MB` 原始体积上限；
  - `zhihu_deliver.py` 硬编码 `cover-169.png` 忽略 `brief.cover` → 已改为优先读 `--cover` / `brief.cover`；
  - 缺少统一出图路由与 fallback → 已新增 `image_router.py` + `scripts/graphic_image.py` + `image-strategies.yaml`；
  - Playwright 路径漂移（`D:\Caches\playwright` vs `AppData\Local\ms-playwright`）→ 已抽共享模块 `src/contentops/graphic/browser_runtime.py`；
  - `codex_imagegen.py` 的 `cover-235` 默认提示仍写死暗黑 `#0F1117` → 已改为明亮 `#FFFFFF / #F8FAFC`。
- **执行问题（已补防复发）**：
  - 正文仅配 1 张图触发头条告警、X 未挂图、知乎目录残留旧图 → 已补齐 `fig2`/`fig3` 并挂载 X `cover-16x9.png` + `ALT`，删除旧 `cover-169.png`。
- **双轨残留清理（已移除，2026-12-23）**：
  - 已删除 `wechat_theme.render_wechat_cover_html`、`zhihu_theme.render_zhihu_cover_html`、`csdn_theme.render_csdn_cover_html`、`juejin_delivery.render_juejin_cover_html` 与 `render_juejin_cover_png`（含裸 `chromium.launch()` 与旧暗黑 `#0F1117` / `#38BDF8` 样式）；
  - 已删除 `juejin_delivery.ensure_playwright_browsers_path` 重复实现，统一改用 `contentops.graphic.browser_runtime.ensure_playwright_browsers_path`；`zhihu_deliver.py` 的旧封面死导入已移除；
  - 旧微信封面独有的「1800×766 居中 1:1 分享安全区」优点已吸收进 `image_router._render_editorial_light_html`（宽幅封面自动收束到 `max-width: 高度 px` 居中安全区，其余 16:9 封面保持安全留白）。
