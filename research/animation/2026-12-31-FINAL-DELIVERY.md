---
status: delivery
canonical: false
issue: "#550"
date: 2026-12-31
---

# #550 最终交付：八引擎决策、对拍样片、验收回执与质量结论（2026-12-31）

> **给用户**：这是 Issue #550 视频引擎评估的最终交付。所有成片/样片都是**内部实验样本**，生产与发布标志为 false，人审尚未签署，未发布。逐项实测见 [Round 9 收尾报告](2026-12-31-round9-retest-report.md)（落实用户 4 个弹窗回答）与 [Round 8 收尾报告](2026-12-31-round8-retest-report.md)，前序见 [Round 1](2026-12-31-round1-decoupling-engine-report.md)–[Round 7](2026-12-31-round7-retest-report.md) 与 [Codex 全引擎评估](2026-12-31-codex-all-engines-evaluation.md)。交付目录：`<OUTPUT_ROOT>/2026-12-31/final/`（`manifest.json` 列出全部文件 SHA-256）。独立实物核验和处置见 [Codex 最终审阅](2026-12-31-codex-final-review.md)。
>
> Round 8/9 制作时未合并 main、未自动批准人审、未发布、未调用付费 provider、未提交本地成片或第三方参考媒体。
>
> **Round 10–15 后续更新（同一分支，2026-12-31 晚）**：§0–§5 保留 Round 9（Codex 受审版本 `6bee9314`）的交付快照。其后 Round 10 删除退役项、Round 11–13 打通并验收视频主链 T1–T9、Round 14 用 MiniMax 订阅旁白端到端出片、Round 15 完成双账号安全区重渲与剩余项。被改写的行已加「Round 10/15 更新」标注，逐项对照见 §6。

> **归一化终审补包（2027-01-01）**：final-r3 随包提供原规格、安全区规格、纯画面、归一化旁白、字幕、源素材清单及复跑入口。两条终审片沿用 Round 15 画面，成片响度分别为 FI −14.8 LUFS / −1.4 dBTP、1024 −14.6 LUFS / −1.1 dBTP。下文 −21.x LUFS 为旧成片快照。终审 1024 仍缺真实录屏和 T5 高亮，真机与具名带声盲审仍待验。 [Round 3 终审补充](2026-12-31-round3-final.md)

## 0. 一句话结论

同一规格已能稳定产出双账号可播放候选；**HyperFrames 0.10.75 画面 + FFmpeg 合成**仍是当前最佳实验组合，Manim / Remotion / Huashu / Easel / Motion Canvas 按模板或专项留用，Easel v0.2.1 维持 `NOT_RUN`（**Round 10 更新：已按用户指令退役并从项目删除，见 §6**）。**生产验收仍 FAIL**：带声盲评和具名真人签署尚未执行（`NOT_RUN`）、1024 真实素材 0%、响度不达标、成片版式未避抖音 UI 安全区（**Round 15 更新：已重排版式并重渲双账号成片，有机贴参数模型 0 命中，660 px 广告底区仍命中；动效强度下降待用户取舍，真机复核仍 `NOT_RUN`，见 §6**）、多个模板/实现缺陷未修。Round 8 补上了此前"没实测"的授权项（Remotion clip、HyperFrames 0.10.75 离线 media-use、Huashu Art Motion 1.3.2、Huashu Motion `om qa`、Easel 作者 ASS/workbench-runtime/混音管线、Manim 工具链归位、1024 模拟录屏）；**Round 9 落实用户 4 个弹窗回答**：H1 基准由用户指认 `2026-12-30/550-fifo-review` 目录（主基准选 `v3-audio-first`）并完成拆解对拍；T5 `<hl>` 词级高亮接入 shot spec `caption_events` 并在 1024 实渲；双账号封面与成片抖音 UI 安全区参数复核完成；Pillow 变量字重缺陷已修。

## 1. 基准片与本地参考：带时间戳拆解（基准 H1 由用户指认）

### 1.1 H1 基准：用户指认 `2026-12-30/550-fifo-review` 目录（主基准 v3-audio-first）

- 用户在弹窗中把 `<OUTPUT_ROOT>/2026-12-30/550-fifo-review` 目录指认为 H1 基准证据源，只说“这个文件目录下”。目录内 5 条 MP4 的 SHA-256 已复核，v3 摘要见 Round 9 `h1-measurements.json`，同目录旧 `verification*.json` 未登记 v3；**主基准由我们按目录内最新最完整版本选定 `x-superplay-future-intelligence-fifo-v3-audio-first.mp4`**（SHA-256 `5adaf10bd5a20bc7c6cffd049e4c783e684fc3771f4c2ab217017d37b24700a5`，762 帧 / 25.400 s / 1080×1920 / 30 fps / AAC 48 kHz 单声道），`v1-sapi`、`v2-timeline` 为同目录较早版本，`01.mp4`/`02.mp4` 是 18 s 的重构图/连续构图对照片段。
- 本轮复测（2026-12-31）：v3 活跃 **12.7%（16/126）**、平均 MAD 0.283、最长近静止 **5.8 s（18.4 s 起）**、大变化 0、响度 −18.3 LUFS / −1.5 dBTP；`video_eval`（FI 账号）FAIL：时长 25.4 s 低于 DNA 的 30 s 下限（本实验目标 45–60 s）、静止 5.8 s > 2.0 s 上限、活跃比 PARTIAL。v2/v1 为另一稿（抽样画面接近、音频解码哈希相同）：活跃 20.8%、最长静止 7.4 s、`video_eval` FAIL。`01.mp4` = 重构图、`02.mp4` = 连续构图（三个切点相邻帧 MAD 与目录内 `continuity-measurements.json` 同向）。
- 带时间戳拆解（1 fps 联系表 + 关键帧目检）：0.0–3.1 s 提问「推理请求排在第二，要等多久？」；3.1–约 8.1 s 交接「只有一个处理位。一号结束，二号才开始。」（3.8–4.3 s 见 01 淡出、02 入位，7.97 s 两项已完成）；约 8.1–13.1 s 基线回放「二号第一秒到。一号用四秒，二号等三秒。」；约 13.1–18.4 s 对照回放「让一号多用两秒。二号到达没变，却要等五秒。」；18.4–约 24.4 s 总结「先到先服务，排的是顺序。排得靠前，也可能等很久。」（画面主体近静止 → 全片最长 5.8 s）；约 24.4–25.4 s（24.43 s 抽帧可见）深绿条「顺序相同，等待时间不同。」。浅米色底、左对齐字幕位于 y≈62–69%；无模型来源/边界声明、无复现命令。完整表见 [Round 9 报告](2026-12-31-round9-retest-report.md) §1.3。
- 与 Round 3–8 FI 候选逐段对拍：v3 的 5 个叙事节拍全部被 Round 3 FI 的 36 句时间轴覆盖，并新增「到达相同 · 等待多 2 秒」verdict、等待柱、本地脚本复现命令与「模型只覆盖排队，不等于线上实测」边界声明（详见 Round 9 §1.5）。量化：R3 FI HF/Remotion/Pillow 活跃 50.2%/50.6%/30.7%（vs 12.7%）、最长近静止 1.0 s（vs 5.8 s）、0 次达到阈值的大变化、51.567 s 符合实验的 FI 45–60 s 目标；R8 Huashu 活跃 78.2% 但官方交付门禁为红、1.6 s 静止 + 2 次硬切。
- **结论（是否达到/超过基准）：PARTIAL。** 节拍（活跃/静止/句密度/时长）与信息、证据覆盖**达到并超过** v3；但 ① 平台 UI 安全区：受测 R3/R9 成片的顶部 rail/kicker、右侧边距与字幕带（y 1555–1800）落在抖音 UI 覆盖参数模型内，而 v3 字幕在 y 62–69% 不落入底部 380/480 px 区（两者顶部与右缘都触界）；② 响度 −21.1 LUFS 低于基准 −18.3 LUFS，两者均未达 −14±1；③ 主观带声盲评未做（`NOT_RUN`）。安全区参数与逐片数据见 Round 9 §4。
- Codex 已完成静帧与音频客观核验。整片带声盲评与具名真人签署为 `NOT_RUN`。

### 1.2 临时对照 v4.2（FI，未来智能；2026-12-30 产物，非基准）

文件 `x-superplay-future-intelligence-fifo-v4.2-evidence-2026-12-30.mp4`（SHA-256 `d30ff8091c0e599d…`，912 帧 / 30.400 s）。

| 时间 | 画面 / 事件 | 解读 |
|---|---|---|
| 16.90 → 17.25 s | 从"处理位"画面换成"等待图"，原来 02 的位置消失 | 整屏替换式转场，同一对象（02）失去连续性 |
| 全片 | 活跃 42/151（27.8%），最长近静止 1.6 s | 停顿长、活跃低 |
| 17.25 s 后 | 图表独立给了更大的阅读面积 | 单帧读数清晰度是它的优点 |

### 1.3 临时对照 v5（1024；2026-12-30 产物，非基准）

文件 `x-superplay-1024-edit-continuity-v5-evidence-2026-12-30.mp4`（SHA-256 `d67be0346264fee9…`，1279 帧 / 42.633 s）。

| 时间 | 画面 / 事件 | 解读 |
|---|---|---|
| 14.9 → 15.1 s | 从双窗切到单窗 | 焦点重置 |
| 15.0 s / 34.8 s | 两次大变化（大跳切） | 两次整屏切换 |
| 29.8 → 34.2 s | 连续近静止（约 4.4 s） | 长时间无新信息 |
| 32 s | 读数大且来源标注集中 | 大数字对照比 HF 的密表易读 |

### 1.4 本地抖音参考（本机参考素材，只做画面定位；非基准、非同一选题，受版权保护不出现在交付目录）

| 参考 | 时间戳 | 画面 / 事件 | 复测指标（前 90 s / 全片） |
|---|---|---|---|
| 小白debug（FI 参考库，SHA `b83f1c3e70d8…`） | 13.5 s | HTTP 代码 | Round 9 记录 293/449；Codex 以 160×90 重测 300/449 |
| | 16.5 s | 手机与服务之间的请求线 | 最长近静止 1.8 s |
| | 21.2 s | GPU 与排队对象 | |
| AI趋势报（1024 参考库，SHA `042440052e9b…`） | 6.8 s / 17.8 s | 真实项目页面与文档位置 | Round 9 记录 248/335；Codex 以 160×90 重测 244/335 |
| | 27.3 s / 51.5 s | 转到项目结果界面 | 最长近静止 2.2 s |

**对照要点**：两条参考都能在场景间切换并持续加入**新证据**（真实页面/代码/界面）；FI 的 HF 候选局部做到"常驻对象接力"（02、结果板、队列坐标保留），但 38.6–50.0 s 反复占用同一画布与小刻度；1024 的候选保住了双窗与表格，但来源可信度和焦点切换仍弱。横竖画幅/选题/来源不同，活跃率仅供定位，**整体超越参考未证**。

### 1.5 本轮候选（Round 3 成片，对拍用）

| 成片 | 帧 / 时长 | 5 fps 活跃 | 最长近静止（起点） | 平均 MAD | 大跳切 | 响度 / 真峰 |
|---|---|---|---|---|---|---|
| FI HF 0.10.75 | 1547 / 51.567 s | 129/257 = 50.2% | 1.0 s（0.0） | 0.456 | 0 | −21.1 LUFS / −1.9 dBTP |
| FI Pillow+FFmpeg 12.3.0 | 1547 / 51.567 s | 79/257 = 30.7% | 1.0 s（0.0） | 0.348 | 0 | −21.1 / −1.9 |
| FI Remotion film 4.0.551 | 1547 / 51.567 s | 130/257 = 50.6% | 1.0 s（0.0） | 0.444 | 0 | −21.1 / −1.9 |
| 1024 HF 0.10.75 | 1382 / 46.067 s | 105/229 = 45.9% | 1.2 s（23.2） | 0.792 | 0 | −21.7 / −2.0 |
| 1024 Pillow+FFmpeg 12.3.0 | 1382 / 46.067 s | 83/229 = 36.2% | 1.4 s（24.6） | 0.655 | 0 | −21.7 / −2.0 |
| 1024 Remotion film 4.0.551 | 1382 / 46.067 s | 107/229 = 46.7% | 1.4 s（36.6） | 0.778 | 0 | −21.7 / −2.0 |

三方六条 `video_eval` 均为 `PARTIAL`（仅 `loudness_advisory`：未达 −14 ± 1 LUFS；硬项 PASS，`color_metadata` PASS 为 bt709×3+tv）。

## 2. 八项引擎决策表（终版，并入 Round 8 结果）

| 决策项 | 最终判定 | Round 8 新事实 | 依据 / 备注 |
|---|---|---|---|
| **1. HyperFrames** | **下一轮双账号内部渲染首选（非生产优胜）；0.10.75 现在是完整离线 media-use 运行时** | 0.10.75 依赖锁 + baseline 第二 profile + 离线验收 PASS（`TRUSTED_RUNTIME`、adopt/candidates/resolve）；0.8.222 顶层基线原样保留并可同时验证 | 两账号实际输出、360px 字重/可读性、同规格可换；生产选型仍待带声盲评、真人签署与 ADR-023 |
| **2. Pillow + FFmpeg** | 独立技术复核与显式离线诊断/回退；合成可用 FFmpeg；**画面等价说法仍不成立**（引擎渲染差异仍在） | Round 9：**字重缺陷已修**（Pillow 12 轴名 bytes 解码）；1024 活跃比 36.2%→46.7%，`<hl>` 着色经双引擎抽样核验；`<hl>` 已支持 | Round 7 审计的字重缺陷关闭；与 HF 的整帧 MAD 仍约 5.8；仍只作独立复核/回退 |
| **3. Remotion 4.0.551** | `remotion-film`（shot-spec 整片）保留为 React 专项；**`remotion` clip 契约现为 PASS（可跑）**，但只按模板留用 | clip 依赖已装（267 包）；3 个 FI 同数据 clip 3/3 EXECUTED；`title_card`/`rag_flow` 360px 可读；`comparison` 深色 DNA 下标题/结论不可见（ink-on-bg 对比度 ~1.3:1）；同日重渲 remotion-film 与 R3 成片帧级 MAD 0.15–0.19 | clip 无法替代整片（无旁白/字幕轨、内容固定 3–6 s）；商业条款仍需按实际用途复核 |
| **4. Manim 0.22.1** | 按模板管理：`math_formula_reveal`、`formula_derivation` 可试；其余问题镜先修；**工具链已归位** | venv 建于 `D:/Toolchains/manim/0.22.1`，`runtime/manim.lock.json` 更新，默认 preflight READY | 7 个 Pango 模板实渲（Round 6/7）；`set_stroke` 糊字（attention/cycle/algorithm）、`formula_focus` 裁标题+底部重叠、时长比声明长 0.03–0.57 s、`w/` 路径余量 0–2 字符；MathTex/Tex 仍 NOT_RUN |
| **5. Motion Canvas 3.17.2** | 保留图解专项试验（编辑器路径可无头自动化）；不建议无人值守主链 | 无新测（沿用 Round 7） | 无官方 headless CLI；`duration_s` 非成片时长（5 s 得 7.233 s）；编辑器改写 `.meta`；仅 `animated_system_graph` 导出过 |
| **6. Huashu Art Motion 1.3.2** | **整片交付 FAIL / PARTIAL（暂停整片路径）**；白板可按单镜审片专项试用 | 共享 skill 升至官方 v1.3.2（manifest 520/520）；本地浏览器回退补丁；adapter 17 镜 EXECUTED 且 **17/17 输出与 1.2.0 字节相同**；storyboard_lint 绿、clip_lint 17/17、交付内 `qa.py` 日志镜 02–17 均退出 0，镜 01 有本机 QA 报告；**`deliver.py` 仍红灯**（快速运动帧 0.000 < 0.035，68% 帧慢漂，硬切 2） | 帧级：78.2% 活跃、最长 1.6 s、无烧录字幕、每镜图标+一行字信息稀疏；升级只解决 QA 退出码，不改变交付门禁 |
| **7. Huashu Motion 0.3.1** | 手写 GSAP 的试验路径（暂停作为通用候选）；**节奏可重调到过官方 `om qa`** | 重写 6 s 时间轴 → 仓库 backend EXECUTED（0.3.1 / `52467f99…`）→ `om check` 0 error → `om qa` **退出 0**：无 pops、无 ≥1 s 静止、0 硬切、motion/s `2.1 0.8 0.6 0.6 0.9 0.4`（mean 0.9、contrast 0.62） | 仍是 6 s 无旁白静音单镜；末尾 "Made with huashu-motion" 尾签；缺 BT.709 primaries/transfer；无相对 HF 的专项增益证据；未升级 0.6.1（不需要） |
| **8a. Easel v0.3.0** | 可测试的合成器；**只做评估，ADR-023 生产职责未改** | 作者 ASS（自写 58 px 黄字带描边）PASS；`--workbench-runtime` 在修好 overlay 4 个过期摘要后 VERIFIED 且输出与 pinned 路径**逐字节相同**（`d445f7ff…`）；原生 BGM/SFX 混音管线（合成测试音）PASS；曲库素材 NOT_RUN | 需要「无字幕纯画面」或去掉画面烧录（1024 双字幕问题仍在）；帧取整（E2 少 1 帧）、声道双/单差、字幕样式差仍阻同等验收；E1/E2 硬指标与 FFmpeg 对照一致（仅响度建议） |
| **8b. Easel v0.2.1** | **回滚角色保留，NOT_RUN（本机无回滚树）**；正式退役证据不足 | 只读检索无 v0.2.1 树；8engine-eval 记 `BLOCKED` | 从未有可执行副本；不要因为"没跑过"就宣称退役。**Round 10 更新：已按用户 2026-12-31 指令退役并从项目删除**（`runtime/easel-pins.json` 只声明 `v0.3.0`；v0.2.1 来源记录与 `.runtime/easel/` 退役路径已删；ADR-023 等历史文档不改，见 §6） |
| **T5 字幕词级高亮 `<hl>`** | **已接入** shot spec `caption_events`：`<hl>…</hl>` 与显式 `highlights` 字符区间 + `highlight_color`（默认 `palette.accent`） | Round 9：Pillow / HyperFrames 实渲，Remotion props/单测覆盖；两账号 DNA `highlight_rendering` 改为 `RENDERED_SHOT_SPEC`；1024 最终候选 11 句实渲（HF 0.10.75 + Pillow 12.3.0），360px 复核可读 | Easel ASS 烧录路径仍为单一均匀样式（未改）；真机听审 `NOT_RUN` |

### 2.1 链路故障 / 模板 / 效果退役清单（终版）

| # | 项 | 处置 | 终版依据 |
|---|---|---|---|
| 1 | 旧单镜作坊 + 硬切拼贴 | **停用默认拼贴**；旧五镜受控复刻对照仍缺 | FI 卡片样片有重复重置；1024 卡片在同题实测指标打平（Round 4/5） |
| 2 | 整屏替换转场 | **限用**（同一对象因果段优先连续） | v4.2 17 s、v5 15 s 焦点重置；两条本地参考也使用有叙事目的的场景切换 |
| 3 | Huashu 自动卡片 / 旧效果白名单 | **退出默认；逐效果退役证据不足** | 1.3.2 与 1.2.0 输出字节相同、整片门禁仍红；白板换色可救（Round 4），拼接交付失败（Round 5） |
| 4 | Remotion 逐镜 clip 模板 | **更新：不再以"依赖缺失"暂停；按模板留用**；`annotation`/`comparison` 在深色 DNA 下**待修或禁用**；`title_card`/`rag_flow` 可试 | Round 8：clip 3/3 EXECUTED；comparison 标题/结论 ink-on-bg 不可见；clip 无旁白/字幕、内容固定，不能当整片 |
| 5 | 固定尾白和长停留 | **替换当前节拍**（可修） | Round 2→3 与 Round 4/5 消融；Round 8 Huashu Motion 重调后 `om qa` 从三项 ✗ 变为通过 |
| 6 | 通用字幕样式与 `<hl>` | **已接入 shot spec `caption_events`（Round 9）**；Easel ASS 路径仍单一均匀样式 | 1024 11 个高亮 cue 在 HF 0.10.75 与 Pillow 12.3.0 均出现预期词组着色，360px 可读；DNA 声明已由 `DECLARED_NOT_RENDERED` 改为 `RENDERED_SHOT_SPEC` |
| 7 | DNA 默认强绑 Huashu | **支持移除** | 两账号 DNA 与显式引擎独立，三引擎可用同一规格出候选 |
| 8 | 将自制动画当真实证据 | **支持禁止** | Round 8 1024 模拟录屏：真实口径 `real_source_duration_ratio = 0.0000`，只在假想口径为 `1.0000`（不得称真实）；成片/清单/报告三处标注「模拟录屏素材（来自未来智能成片），非真实线上操作录屏」 |
| 9（新增） | 链路/实现故障清单（非退役，待修） | 待修 | ① Remotion `AnnotationCard` ink-on-bg 深色对比度缺陷；② ~~Pillow 字重~~（Round 9 已修 + 回归测试）；③ Manim `set_stroke` 糊字、`formula_focus` 裁切+重叠、时长溢出、`w/` 路径长度；④ Motion Canvas `duration_s` 语义与 `.meta` 写入；⑤ Huashu Motion 颜色元数据缺 primaries/transfer；⑥ `assert/bgm` 本地曲库缺失（#437 0/5 usable）；⑦ Easy 1024 双字幕/帧取整/声道差；⑧ 响度 −21.x LUFS vs −14±1；⑨ 成片版式未避抖音 UI 安全区（顶部 rail/kicker y 56–160 < 240；右缘 60–76 px < 140–180；字幕带 y 1555–1800 落入底部 380/480 px 参数区）→ 见 Round 9 §4.3 改版建议。**Round 15 更新：⑨ 已重排并重渲双账号成片**（`safe_area` top 12.5 / bottom 25.0 / left-right 16.67、`caption_top_pct 70`、`layout.rail_y_pct`；1 fps 像素检查有机贴参数区命中 0 帧，`ink_bbox_union` x 180–897、y 240–1421；活跃比 50.2% / 45.9% → 37.7% / 36.7%，取舍待用户；真机复核仍 `NOT_RUN`）；⑧ 响度未变（−21.1 / −21.7 LUFS） |

## 3. 交付物（`<OUTPUT_ROOT>/2026-12-31/final/`）

- **最佳完整候选**（`candidates/`，均带旁白与回执）：
  - FI：`fi-best-hyperframes-0.10.75.mp4`（SHA `a34a74a18cbd…`，1547 帧 / 51.567 s），另有 `fi-pillow-ffmpeg-12.3.0.mp4`（`ff93bb44…`）、`fi-remotion-film-4.0.551.mp4`（`3836d106…`）；
  - 1024：`1024-best-hyperframes-0.10.75.mp4`（`612a69e5…`，1382 帧 / 46.067 s），另有 `1024-pillow-ffmpeg-12.3.0.mp4`（`a2410ad5…`）、`1024-remotion-film-4.0.551.mp4`（`d30f3b68…`）；
  - 对应回执在 `receipts/`。
- **可播放的对拍样片**（`compare/`，同时间轴 3 引擎并排 1080×640，带原旁白）：
  - `fi-same-beat-3way-compare.mp4`（HyperFrames 0.10.75 | Pillow+FFmpeg 12.3.0 | Remotion film 4.0.551；1547 帧 / 51.567 s）；
  - `1024-same-beat-3way-compare.mp4`（1382 帧 / 46.067 s）。
- **Round 8 新产物**（`round8/`）：`remotion-clips/`（3 clip + 回执）、`huashu-motion/`（r8 成片 + adapter 回执 + `om-qa.txt` + `om-check.json` + film HTML）、`huashu-art-motion/`（1.3.2 成片/纯画面 + eval + assembly + deliver-gate + adapter 日志 + qa 日志 + clip_lint 汇总）、`1024-simulated-recording/`（模拟录屏成片 + qc 报告 + ratio 记录 + capture-plan + claims + assets）。
- **Round 9 新产物**（`round9/`）：`h1/`（H1 基准测量 JSON + 联系表 + 关键帧）、`t5-highlight/`（1024 高亮 spec、HF 0.10.75 与 Pillow 12.3.0 两条高亮成片、Pillow 对照成片、纯画面/合成回执、`t5-highlight-eval.json`、12 张 360px 抽帧）、`covers/`（双账号封面 1080×1920 + 360px 预览 + 安全区叠加图 + `cover-check.json`）、`safezone/`（`film-safezone-check.json` + 6 张 360px 覆盖区叠加图）。
- **Round 14–15 新产物**（2027-01-01 复验补入 `final/`）：`round14/e2e-fi-fifo-minimax-r14.mp4`（Round 14 MiniMax 订阅旁白端到端成片，SHA `b33226fb…`）+ `round14/receipts/`（produce-video、qc-report、narration、minimax-speech、m5-run、compose）；`round15/safezone/`（Round 15 双账号安全区重渲成片 `fi-safezone-hyperframes-0.10.75-2026-12-31.mp4` `b396b4a1…`、`1024-safezone-hyperframes-0.10.75-2026-12-31.mp4` `24a7b641…` + pure-render/compose 回执、`*-video-eval.json`、`*-pixel-check.json`、360px 联系表与抽帧、两份 safezone shot spec）。
- **验收回执**（`receipts/`）：Round 3 六条成片回执、Round 8 remotion clip 回执与 eval、remotion-film 重渲结果、Easel 三例结果与 authored ASS、1024 模拟录屏 eval 与 qc 报告、Round 9 T5 渲染/合成回执与 eval、`manifest.json`（全部交付文件 SHA-256）。
- **报告**：本文件与 [Round 9 收尾报告](2026-12-31-round9-retest-report.md)、[Round 8 收尾报告](2026-12-31-round8-retest-report.md) 的副本在 `docs/`；`docs/` 另含 Round 11–14 报告、`cleanup-final`、调研笔记与 Codex 审阅（2027-01-01 复验补入），`manifest.json` 同步刷新（107 → 139 个文件，逐个 SHA-256 校验）。

**验收口径**：成片仍处于待审状态，主候选回执保留 `production_ready:false`、`publish_authorized:false`、`human_review: NOT_RUN`；未有人签署的 review receipt。模拟录屏成片在画面横幅、资产清单、claims、capture-plan、storyboard、qc 回执与报告中均明确标注为非真实录屏。

## 4. 复跑命令（从仓库根目录）

```bash
# 最佳候选（Round 3，同规格三引擎 shot-spec）
python scripts/engine_render.py --engine hyperframes --spec <FI 或 1024 shot-spec.json> --out-dir <out> --output fi.mp4 --json   # 需 CONTENTOPS_HYPERFRAMES_CLI / CONTENTOPS_GSAP_FILE / CONTENTOPS_FONT_FILE
python scripts/engine_render.py --engine remotion-film --spec <shot-spec.json> --out-dir <out> --output fi.mp4 --json             # CONTENTOPS_REMOTION_ROOT=<REMOTION_ROOT>
python scripts/engine_render.py --engine pillow-ffmpeg --spec <shot-spec.json> --out-dir <out> --output fi.mp4 --json
python scripts/engine_render.py --compose --clips <pure.mp4> --audio <voice.wav> --out <final.mp4> --json
# Round 8 逐项（A–G）见 research/animation/2026-12-31-round8-retest-report.md §11；交付清单重建：
python .scratch/spikes/round8/build_final.py
```

## 5. 质量结论

### 5.1 哪段达到或超过基准（H1 主基准 + 临时对照）

| 段落 | 判断 | 依据 |
|---|---|---|
| FI 18.0 → 19.8 s（HF 0.10.75） | **局部超过 v4.2** | 保留队列坐标、结果板与 02 身份；v4.2 16.90→17.25 s 换图后 02 消失；HF 活跃 129/257 vs v4.2 42/151，最长静止 1.0 vs 1.6 s |
| FI 状态/读数板段（如 28.1 s） | 局部可用但未胜 | 28.1 s 时钟徽标仍贴压刻度；38.6–50.0 s 反复占同一画布与小刻度（v4.2 的 17.25 s 图表给了更大阅读面积） |
| 1024 33.0 / 36.6 s（HF 0.10.75） | **局部超过 v5** | 保住双窗、表格与任务对照对象；最长近静止 1.2 s、无大变化；v5 有 15.0/34.8 s 两次大变化、29.8–34.2 s 连续近静止 |
| 1024 26.1 s 密表与双窗细字 | **弱于 v5** | v5 的 32 s 大数字 + 来源标注更易扫读 |
| Huashu Motion 0.3.1 r8（6 s） | 自身节奏达标 | `om qa` 由三项 ✗ 变为通过；仍只是 6 s 静音单镜 |
| Easel v0.3.0 三扩展 | 管线可用 | 作者 ASS / workbench-runtime（逐字节同 pinned）/ 原生混音（合成音） |

**对 H1 主基准 `v3-audio-first`（用户指认目录 `2026-12-30/550-fifo-review`，主基准按最新最完整版本选定）**

| 维度 | 判定 | 依据 |
|---|---|---|
| 节拍（活跃/最长静止/句密度/时长） | **超过** | FI R3 HF 活跃 50.2% vs 基准 12.7%；最长近静止 1.0 s vs 5.8 s；36 句 / 51.567 s vs 5 句 / 25.400 s；0 次达到阈值的大变化；FI R3 Pillow 30.7% |
| 内容与证据覆盖 | **达到并超过** | 基准 5/5 叙事节拍均被 R3 FI 覆盖；另加「到达相同 · 等待多 2 秒」verdict、等待柱、本地脚本复现命令、模型边界声明（基准没有） |
| 平台 UI 安全区 | **未超过** | 基准字幕位于 y 62–69%，不落入底部 380/480 px 参数区；R3/Round 9 成片字幕带 y 1555–1800 整体落入，且顶部 rail/kicker、右侧边距触界（Round 9 §4.3） |
| 响度 | **未超过** | R3 −21.1 LUFS vs 基准 −18.3 LUFS；两者均未达 −14±1 LUFS |
| 主观观感 / 带声 | **NOT_RUN** | Codex 完成客观音轨与静帧核验，听辨未执行 |

**H1 结论：PARTIAL —— 节拍与信息/证据覆盖达到并超过基准；平台安全区与响度未超过，主观带声项未测。**

### 5.2 哪段仍差、为什么

- **H1 基准已解决（用户指认目录）但结论为 PARTIAL**：节拍与信息/证据覆盖超过 `v3-audio-first`；平台 UI 安全区和响度未超过，主观带声项未测（见 §1.1 与 Round 9 §1.6、§4.3）。对 v4.2 / v5 临时对照与本机参考的"局部超过"结论保持不变，整体超越参考仍未证。
- **整片节拍**：HF 两条活跃 50.2% / 45.9%，最长静止 1.0–1.4 s；Huashu 1.3.2 整片虽 78.2% 活跃，但官方门禁仍红灯（快速运动帧 0，只是慢漂+硬切），且无烧录字幕。
- **平台 UI 安全区**：Round 9 参数复核发现 R3/Round 9 成片顶部 rail/kicker（y 56–160 < 240）、右缘（仅 60–76 px 边距 < 140–180）与字幕带（y 1555–1800 落入底部 380/480 px 区）与抖音 UI 覆盖区重叠；封面通过有机参数与中心方裁切，所列广告模型未过。改版建议见 Round 9 §4.3；真机复核 `NOT_RUN`。**Round 15 更新**：已重排版式并重渲双账号成片（`<OUTPUT_ROOT>/2026-12-31/round15/safezone/`），有机贴参数区 0 命中，广告底区仍命中，但活跃比从 50.2% / 45.9% 降到 37.7% / 36.7%（硬项仍 PASS）；版式取舍与真机复核待用户（见 §6）。
- **可读性**：Pillow 字重缺陷已于 Round 9 修复（`_pillow_font` bytes 轴名解码，100/400/730/900 字形不同；1024 Pillow 成片活跃比 36.2%→46.7%），旧 R3 Pillow 候选仍为细体历史产物；Remotion `comparison` 深色对比度缺陷；Easel 1024 双字幕。字幕 `<hl>` 关键词高亮已接入 shot spec（Round 9，Pillow/HyperFrames 实渲，Remotion 整片高亮未跑），Easel ASS 路径未接入。
- **声音**：全部成片 −21.x LUFS / −1.9~−2.0 dBTP，未达 −14 ± 1 LUFS 建议；本地 #437 BGM 库 0/5 可用（NOT_RUN）。
- **素材**：1024 只用模拟录屏素材（真实口径 `real_source_ratio = 0.0000`，假想口径 1.0000 不得称真实），正式 70% 真实素材门禁仍阻止生产验收；FI 为本地模型示例，非真实服务实测。
- **工程**：Manim 模板缺陷、Motion Canvas 时长语义、Huashu Motion 色彩元数据、Huashu Art Motion 需要本机浏览器回退补丁——均为待修项。

### 5.3 仍需具名人类确认（不能由代理替代）

1. **具名带声整片评审**：Codex 已提交客观音轨与静帧审阅。实际带声盲评和具名真人签署为 `NOT_RUN`。建议先看 1024 高亮成片 4.6 / 16.5 / 22.4 / 31.4 / 45.2 s 与 R3 1024 的 26.1 / 30.5–36.6 s、FI 的 18–20 / 38.6–50 s。
2. **H1 基准身份**：用户指认的是 `2026-12-30/550-fifo-review` 目录；主基准 `v3-audio-first` 由我们按最新最完整版本选定。如用户要改指 v1/v2 或 01/02，按 Round 9 同一张表重读。
3. **1024 真实授权录屏**（替换模拟素材）；FI 的真实服务/模型输出授权（若要从"示例模型"升级）。
4. **成片版式改抖音 UI 安全区**：顶部墨迹下移 ≥240 px、右缘边距 ≥140–180 px（按钮列 x≥900,y≥840 避让）、字幕带抬到 y≤1540（抖音 380 模型）/ ≤1440（保守 480 模型）；改后复测并再做真机复核。**Round 15 更新：重排与重渲已完成（有机贴参数区 0 命中）；仍待用户确认：接受活跃比下降后的版式取舍，并做真机复核（真机仍 `NOT_RUN`）。**
5. **ADR-023**：Easel 的生产合成职责边界；HyperFrames 双版本（0.10.75 实渲 + 0.8.222/0.10.75 离线 media-use 双基线）的长期安排。
6. **Remotion `comparison`/`annotation` 深色对比度修复或禁用**、Manim 场景层修复的授权与排期（Pillow 字重已在 Round 9 修复）。
7. **是否投入使用 #437 BGM 曲库**（当前本机无文件）。
8. **任何发布/对外授权**：当前全部为内部实验样本，`production_ready:false`、`publish_authorized:false`。

## 6. Round 10–15 后续更新（最终收尾，2026-12-31 晚）

本文件 §0–§5 保留 Round 9（Codex 受审版本 `6bee9314`）的交付快照。同一分支随后完成 Round 10–15，以下事实改写前文对应行；前文原句保留为历史，本表为最终状态。

| 前文位置 | Round 9 快照 | 最终状态（Round 10–15） | 证据 |
|---|---|---|---|
| §0、§2 行 8b（Easel v0.2.1） | 回滚角色保留、`NOT_RUN`、「正式退役证据不足」 | **已退役并从项目删除**（用户 2026-12-31 指令）：`runtime/easel-pins.json` 只声明 `v0.3.0`；删除 `runtime/easel-runtime-v0.2.1.json`、`runtime/easel-runtime.json`、`.runtime/easel/` 退役路径及其脚本/测试引用；ADR-023 等历史文档不改 | [Round 10 清理报告](2026-12-31-cleanup-final.md) §1 |
| §2.1 #3/#7、§0（旧默认链） | 旧效果白名单与逐句单镜卡片硬切拼接链在默认链上停用 | **已真删**：两账号 DNA 的 `visual.motion.allowed`/`forbidden` 白名单、逐句卡片拼接 5 个脚本（`build_motion_film.py` 等）与 2 个测试及 CI 条目已从代码/配置/测试删除；默认链无退役项，未留 archive 副本 | Round 10 §1 |
| §0、§2 行 1（主链） | HyperFrames 0.10.75 渲染 + FFmpeg 合成（最佳实验组合） | 同一组合成为**唯一视频主链**，官方入口端到端打通：`make_content.py answer → check → run --mode STRICT` → `produce_video` → `m5_production` → shot-spec 渲染 → FFmpeg 合成 → `qc_video` → `visual_qc` → `human-review PENDING_FOUNDER_REVIEW`（`production_ready:false`）。Round 14 用 MiniMax **订阅**旁白出片 88.833 s / 2665 帧（`projects/e2e-fi-fifo-minimax-r14`，临时系统音色 `temporary_audition_only:true`，即该片用 `pillow-ffmpeg` shot-spec 渲染 + FFmpeg 合成）；Round 15 补直接 STRICT produce 的 intent 旁白解析与 bundle-aware 驱动就绪判定 | [Round 11](2026-12-31-round11-pipeline-fix-report.md)、[Round 14](2026-12-31-round14-minimax-e2e-report.md)、[Round 15 验收](2026-12-31-video-workflow-acceptance.md) |
| 新增线路 T4–T9（Round 9 未覆盖） | — | 统一 Project/Run ledger 与 receipt 信封/哈希链（T4，Round 12）；Project Host + CLI 受校验命令与 operation receipt，`approve`/`reject` 仅具名人类（T5，Round 12）；回环 Web 工作台（T6，Round 12）；证据/权利账本与素材闭环（T7，Round 13）；合规门禁 6 步 + 安全区配置 `config/platforms/video-safe-zone.json` + 标题/封面先行（T8，Round 13）；48h 数据回流（T9，Round 13）。Round 15 验收表：T1–T5 PASS；T6 自动化 PASS / 真浏览器人工走查 `NOT_RUN`；T7–T9 PASS（分别缺真实录屏/真实签署/真实平台数据） | Round 12/13 报告；Round 15 §1 |
| §2.1 #9 ⑨、§5.2「平台 UI 安全区」、§5.3 #4 | 成片版式未避抖音 UI 安全区（按参数模型 FAIL） | **已重排并重渲双账号成片**（Round 15 §2.D）：shot spec 加 `safe_area {top 12.5, bottom 25.0, left/right 16.67}`、`caption_top_pct 70`、`layout.rail_y_pct`（`shot_engine.py` 新增）；1 fps 像素检查 `top_240 / bottom_480 / left_180 / right_180 / button_col` 命中 0 帧（FI 52 帧、1024 46 帧），`ink_bbox_union` 为 x 180–897、y 240–1421。660 px 广告底区仍为 FI 52/52、1024 46/46；独立检查 380 px 底区也为 0。Round 15 1024 规格缺少 Round 9 的 T5 高亮 cue，组合验收待补。**代价**：`active_ratio` FI 0.502→0.377、1024 0.459→0.367（硬项仍 PASS，静止 ≤ 2.0 s、活跃比仍高于 30% advisory 下限；`video_eval` 仅响度建议 PARTIAL），是否接受更小画布待用户判断；**真机复核仍 `NOT_RUN`** | `<OUTPUT_ROOT>/2026-12-31/round15/safezone/`（两条 `*-safezone-hyperframes-0.10.75-2026-12-31.mp4`、像素检查与 eval JSON、360px 联系表、两份 safezone shot spec） |
| 音频/旁白（§5.2「声音」） | 无生产旁白路径；本地 BGM 库 0/5 | Round 14 经 MiniMax **订阅**语音路径（每次调用 `billing_guard` 判 `SAFE_INCLUDED_PLAN`，`allow_payg:false`；最终重跑缓存复用 `provider_calls:0 / provider_cache_hits:10 / cash_cost_cny:0`）端到端生成旁白；克隆凭据未配置（`MINIMAX_CLONE_KEY`），`founder_primary_v1` 克隆库存未验证；响度仍 −21.1 / −21.7 LUFS（未达 −14±1）；本地 BGM 库仍 0/5 | Round 14 §0；Round 15 §3 #6 |
| 开源 TTS / ASR（Round 9 未覆盖） | — | Round 15：faster-whisper `small` 实测 PASS（权重 sha256 校验一致、两段真实音频转录、`runtime/faster-whisper.lock.json`）；Chatterbox 0.1.7 与 Piper 1.9.3 隔离安装完成但**中文合成 `NOT_RUN`**（权重/g2pW 未下完；Piper 为 GPL-3.0-or-later，不作生产依赖）；`runtime/chatterbox.lock.json`、`runtime/piper.lock.json` | Round 15 §2.A/§2.B |
| 文档 | Round 9 报告 | 新增双语 RUNBOOK §5.4.2/§5.5.2（`docs/RUNBOOK.md`、`docs/RUNBOOK.zh-CN.md`）、`docs/ASR-BACKCHECK.md` 更新、研究笔记 [2026-12-31-video-pipeline-research-notes.md](2026-12-31-video-pipeline-research-notes.md)；`check_i18n.py` 5 项 PASS | Round 15 §2.C/§4 |

**2027-01-01 复验（Round 8 提示词在 head 复跑）**：见 [Round 8 报告](2026-12-31-round8-retest-report.md) §12。当前 head 复核：HyperFrames 0.10.75 media-use 锁 `TRUSTED_RUNTIME`（5690 文件）、`test_media_use_adapter.py` 64/64；Huashu Art Motion 1.3.2 preflight `READY`（整片门禁仍 PARTIAL）；Huashu Motion `om qa` 仍通过；Easel workbench overlay `VERIFIED`（digest_mismatch 0）；Manim preflight `READY 0.22.1`；1024 模拟录屏未变（`real_source_duration_ratio 0.0`）；BGM 库仍 0/5 `NOT_RUN`。Remotion clip 在 head 重渲 3/3 `EXECUTED`：`r8-fi-cmp` / `r8-fi-rag` 与 Round 8 逐字节相同，`r8-fi-title` 因 FI DNA `safe_zone` 在 Round 9–15 变更（`margin_v_px 120→480`、`side_margin_ratio 0.07→0.1667` → `hook_visual_contract` → `TitleCard`）而改变（新 SHA `e4c1226c…`；交付目录的 Round 8 快照保留原字节）。更正：Round 8 报告 §8 对 1024 模拟录屏 `qc_video` 的描述「仅 2 项未过」不准 —— 回执实际 FAIL 级 3 项（另有 `script_exists` 缺 `script/master.md`、`subtitle_burned_or_track` 无字幕轨/烧录证据）与 WARN 4 项，结论不变（详见 §12.1）。最终交付目录已补入 Round 14/15 产物与 Round 11–14 报告副本；`manifest.json` 107 → 139 个文件并加 `reverify_note`。
**仍为 `NOT_RUN` / 待用户（Round 15 §3，9 项）**：合规门禁具名签署与平台词库、1024 真实授权录屏（`real_source_duration_ratio = 0`）、48h 真实平台数据、真机安全区复核、人审签名（`PENDING_FOUNDER_REVIEW`）、生产旁白克隆音色、media-use 可信运行时（clean checkout 无 lock）、开源 TTS 中文合成、安全区重渲后的动效取舍。**H1 主基准结论（PARTIAL）、八引擎决策表与响度结论不变**；PR #559 仍为 Draft，CI 在 `bdba92db` 三项全绿。
