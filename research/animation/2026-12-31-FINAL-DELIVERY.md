---
status: delivery
canonical: false
issue: "#550"
date: 2026-12-31
---

# #550 最终交付：八引擎决策、对拍样片、验收回执与质量结论（2026-12-31）

> **给用户**：这是 Issue #550 视频引擎评估的最终交付。所有成片/样片都是**内部实验样本**：`production_ready: false`、`publish_authorized: false`、`human_review: NOT_RUN`，未发布。逐项实测见 [Round 8 收尾报告](2026-12-31-round8-retest-report.md)，前序见 [Round 1](2026-12-31-round1-decoupling-engine-report.md)–[Round 7](2026-12-31-round7-retest-report.md) 与 [Codex 全引擎评估](2026-12-31-codex-all-engines-evaluation.md)。交付目录：`D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-31/final/`（`manifest.json` 列出全部文件 SHA-256）。
>
> 本轮未调用 Codex、未合并 main、未自动批准人审、未发布、未调用付费 provider、未提交本地私有文件/版权素材/绝对主机路径。

## 0. 一句话结论

同一规格已能稳定产出双账号可播放候选；**HyperFrames 0.10.75 画面 + FFmpeg 合成**仍是当前最佳实验组合，Manim / Remotion / Huashu / Easel / Motion Canvas 按模板或专项留用，Easel v0.2.1 维持 `NOT_RUN`。**生产验收仍 FAIL**：没有 H1 基准可比、没有具名人类带声评审、1024 真实素材 0%、响度不达标、多个模板/实现缺陷未修。Round 8 补上了此前"没实测"的授权项（Remotion clip、HyperFrames 0.10.75 离线 media-use、Huashu Art Motion 1.3.2、Huashu Motion `om qa`、Easel 作者 ASS/workbench-runtime/混音管线、Manim 工具链归位、1024 模拟录屏），并明确标注模拟素材不是真实录屏。

## 1. 基准片与本地参考：带时间戳拆解（基准 H1 仍缺失）

### 1.1 H1 创始人基准：缺失证据

- 截至 2026-12-31，用户未指认 H1 成片的文件、SHA 或出处；仓库与本机交付目录中没有任何被登记为"创始人认可的基准片"的文件。
- 因此"**是否达到或超过基准**"无法给出终审结论：所有"超过基准"的说法只针对下面两条**临时对照**（v4.2 / v5）和两条**本机参考**（非基准、非同类选题，仅做定位）。
- 定时 Codex 基准片的定期评估本轮未执行（按本轮约束不调用 Codex）→ `NOT_RUN`；它的排期与产物同样没有可引用文件。
- 要补齐需要用户给出：H1 成片文件/SHA、选题、时长、以及认可的理由（哪几秒好）。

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
| 小白debug（FI 参考库，SHA `b83f1c3e70d8…`） | 13.5 s | HTTP 代码 | 活跃 293/449（65.3%） |
| | 16.5 s | 手机与服务之间的请求线 | 最长近静止 1.8 s |
| | 21.2 s | GPU 与排队对象 | |
| AI趋势报（1024 参考库，SHA `042440052e9b…`） | 6.8 s / 17.8 s | 真实项目页面与文档位置 | 活跃 248/335（74.0%） |
| | 27.3 s / 51.5 s | 转到项目结果界面 | 最长近静止 2.2 s |

**对照要点**：两条参考都能在场景间切换并持续加入**新证据**（真实页面/代码/界面）；FI 的 HF 候选局部做到"常驻对象接力"（02、结果板、队列坐标保留），但 38.6–50.0 s 反复占用同一画布与小刻度；1024 的候选保住了双窗与表格，但来源可信度和焦点切换仍弱。横竖画幅/选题/来源不同，活跃率仅供定位，**整体超越参考未证**。

### 1.5 本轮候选（Round 3 成片，对拍用）

| 成片 | 帧 / 时长 | 5 fps 活跃 | 最长近静止（起点） | 平均 MAD | 大跳切 | 响度 / 真峰 |
|---|---|---|---|---|---|---|
| FI HF 0.10.75 | 1547 / 51.567 s | 129/257 = 50.2% | 1.0 s（0.0） | 0.452 | 0 | −21.1 LUFS / −1.9 dBTP |
| FI Pillow+FFmpeg 12.3.0 | 1547 / 51.567 s | 79/257 = 30.7% | 1.0 s（0.0） | 0.348 | 0 | −21.1 / −1.9 |
| FI Remotion film 4.0.551 | 1547 / 51.567 s | 130/257 = 50.6% | 1.0 s（0.0） | 0.444 | 0 | −21.1 / −1.9 |
| 1024 HF 0.10.75 | 1382 / 46.067 s | 105/229 = 45.9% | 1.2 s（23.2） | 0.723 | 0 | −21.7 / −2.0 |
| 1024 Pillow+FFmpeg 12.3.0 | 1382 / 46.067 s | 83/229 = 36.2% | 1.4 s（24.6） | 0.663 | 0 | −21.7 / −2.0 |
| 1024 Remotion film 4.0.551 | 1382 / 46.067 s | 107/229 = 46.7% | 1.4 s（36.6） | 0.671 | 0 | −21.7 / −2.0 |

三方六条 `video_eval` 均为 `PARTIAL`（仅 `loudness_advisory`：未达 −14 ± 1 LUFS；硬项 PASS，`color_metadata` PASS 为 bt709×3+tv）。

## 2. 八项引擎决策表（终版，并入 Round 8 结果）

| 决策项 | 最终判定 | Round 8 新事实 | 依据 / 备注 |
|---|---|---|---|
| **1. HyperFrames** | **下一轮双账号内部渲染首选（非生产优胜）；0.10.75 现在是完整离线 media-use 运行时** | 0.10.75 依赖锁 + baseline 第二 profile + 离线验收 PASS（`TRUSTED_RUNTIME`、adopt/candidates/resolve）；0.8.222 顶层基线原样保留并可同时验证 | 两账号实际输出、360px 字重/可读性、同规格可换；生产选型仍待 H1 基准与人审 |
| **2. Pillow + FFmpeg** | 独立技术复核与显式离线诊断/回退；合成可用 FFmpeg；**画面等价说法被推翻** | 无新测 | `shot_engine._pillow_font` 字重轴转字符串导致 100/400/760/900 同一字形（Round 7 审计）；字重缺陷未修 |
| **3. Remotion 4.0.551** | `remotion-film`（shot-spec 整片）保留为 React 专项；**`remotion` clip 契约现为 PASS（可跑）**，但只按模板留用 | clip 依赖已装（267 包）；3 个 FI 同数据 clip 3/3 EXECUTED；`title_card`/`rag_flow` 360px 可读；`comparison` 深色 DNA 下标题/结论不可见（ink-on-bg 对比度 ~1.3:1）；同日重渲 remotion-film 与 R3 成片帧级 MAD 0.15–0.19 | clip 无法替代整片（无旁白/字幕轨、内容固定 3–6 s）；商业条款仍需按实际用途复核 |
| **4. Manim 0.22.1** | 按模板管理：`math_formula_reveal`、`formula_derivation` 可试；其余问题镜先修；**工具链已归位** | venv 建于 `D:/Toolchains/manim/0.22.1`，`runtime/manim.lock.json` 更新，默认 preflight READY | 7 个 Pango 模板实渲（Round 6/7）；`set_stroke` 糊字（attention/cycle/algorithm）、`formula_focus` 裁标题+底部重叠、时长比声明长 0.03–0.57 s、`w/` 路径余量 0–2 字符；MathTex/Tex 仍 NOT_RUN |
| **5. Motion Canvas 3.17.2** | 保留图解专项试验（编辑器路径可无头自动化）；不建议无人值守主链 | 无新测（沿用 Round 7） | 无官方 headless CLI；`duration_s` 非成片时长（5 s 得 7.233 s）；编辑器改写 `.meta`；仅 `animated_system_graph` 导出过 |
| **6. Huashu Art Motion 1.3.2** | **整片交付 FAIL / PARTIAL（暂停整片路径）**；白板可按单镜审片专项试用 | 共享 skill 升至官方 v1.3.2（manifest 520/520）；本地浏览器回退补丁；adapter 17 镜 EXECUTED 且 **17/17 输出与 1.2.0 字节相同**；storyboard_lint 绿、clip_lint 17/17、官方 `qa.py` 17/17 退出 0（favicon 修复）；**`deliver.py` 仍红灯**（快速运动帧 0.000 < 0.035，68% 帧慢漂，硬切 2） | 帧级：78.2% 活跃、最长 1.6 s、无烧录字幕、每镜图标+一行字信息稀疏；升级只解决 QA 退出码，不改变交付门禁 |
| **7. Huashu Motion 0.3.1** | 手写 GSAP 的试验路径（暂停作为通用候选）；**节奏可重调到过官方 `om qa`** | 重写 6 s 时间轴 → 仓库 backend EXECUTED（0.3.1 / `52467f99…`）→ `om check` 0 error → `om qa` **退出 0**：无 pops、无 ≥1 s 静止、0 硬切、motion/s `2.1 0.8 0.6 0.6 0.9 0.4`（mean 0.9、contrast 0.62） | 仍是 6 s 无旁白静音单镜；末尾 "Made with huashu-motion" 尾签；缺 BT.709 primaries/transfer；无相对 HF 的专项增益证据；未升级 0.6.1（不需要） |
| **8a. Easel v0.3.0** | 可测试的合成器；**只做评估，ADR-023 生产职责未改** | 作者 ASS（自写 58 px 黄字带描边）PASS；`--workbench-runtime` 在修好 overlay 4 个过期摘要后 VERIFIED 且输出与 pinned 路径**逐字节相同**（`d445f7ff…`）；原生 BGM/SFX 混音管线（合成测试音）PASS；曲库素材 NOT_RUN | 需要「无字幕纯画面」或去掉画面烧录（1024 双字幕问题仍在）；帧取整（E2 少 1 帧）、声道双/单差、字幕样式差仍阻同等验收；E1/E2 硬指标与 FFmpeg 对照一致（仅响度建议） |
| **8b. Easel v0.2.1** | **回滚角色保留，NOT_RUN（本机无回滚树）**；正式退役证据不足 | 只读检索无 v0.2.1 树；8engine-eval 记 `BLOCKED` | 从未有可执行副本；不要因为"没跑过"就宣称退役 |

### 2.1 链路故障 / 模板 / 效果退役清单（终版）

| # | 项 | 处置 | 终版依据 |
|---|---|---|---|
| 1 | 旧单镜作坊 + 硬切拼贴 | **停用默认拼贴**；旧五镜受控复刻对照仍缺 | FI 卡片样片有重复重置；1024 卡片在同题实测指标打平（Round 4/5） |
| 2 | 整屏替换转场 | **限用**（同一对象因果段优先连续） | v4.2 17 s、v5 15 s 焦点重置；两条本地参考也使用有叙事目的的场景切换 |
| 3 | Huashu 自动卡片 / 旧效果白名单 | **退出默认；逐效果退役证据不足** | 1.3.2 与 1.2.0 输出字节相同、整片门禁仍红；白板换色可救（Round 4），拼接交付失败（Round 5） |
| 4 | Remotion 逐镜 clip 模板 | **更新：不再以"依赖缺失"暂停；按模板留用**；`annotation`/`comparison` 在深色 DNA 下**待修或禁用**；`title_card`/`rag_flow` 可试 | Round 8：clip 3/3 EXECUTED；comparison 标题/结论 ink-on-bg 不可见；clip 无旁白/字幕、内容固定，不能当整片 |
| 5 | 固定尾白和长停留 | **替换当前节拍**（可修） | Round 2→3 与 Round 4/5 消融；Round 8 Huashu Motion 重调后 `om qa` 从三项 ✗ 变为通过 |
| 6 | 通用字幕样式与 `<hl>` | 证据不足；仅隔离样片（T5） | 未接入主时间轴，无具名选型 |
| 7 | DNA 默认强绑 Huashu | **支持移除** | 两账号 DNA 与显式引擎独立，三引擎可用同一规格出候选 |
| 8 | 将自制动画当真实证据 | **支持禁止** | Round 8 1024 模拟录屏：真实口径 `real_source_duration_ratio = 0.0000`，只在假想口径为 `1.0000`（不得称真实）；成片/清单/报告三处标注「模拟录屏素材（来自未来智能成片），非真实线上操作录屏」 |
| 9（新增） | 链路/实现故障清单（非退役，待修） | 待修 | ① Remotion `AnnotationCard` ink-on-bg 深色对比度缺陷；② Pillow 字重（`_pillow_font`）；③ Manim `set_stroke` 糊字、`formula_focus` 裁切+重叠、时长溢出、`w/` 路径长度；④ Motion Canvas `duration_s` 语义与 `.meta` 写入；⑤ Huashu Motion 颜色元数据缺 primaries/transfer；⑥ `assert/bgm` 本地曲库缺失（#437 0/5 usable）；⑦ Easy 1024 双字幕/帧取整/声道差；⑧ 响度 −21.x LUFS vs −14±1 |

## 3. 交付物（`D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-31/final/`）

- **最佳完整候选**（`candidates/`，均带旁白与回执）：
  - FI：`fi-best-hyperframes-0.10.75.mp4`（SHA `a34a74a18cbd…`，1547 帧 / 51.567 s），另有 `fi-pillow-ffmpeg-12.3.0.mp4`（`ff93bb44…`）、`fi-remotion-film-4.0.551.mp4`（`3836d106…`）；
  - 1024：`1024-best-hyperframes-0.10.75.mp4`（`612a69e5…`，1382 帧 / 46.067 s），另有 `1024-pillow-ffmpeg-12.3.0.mp4`（`a2410ad5…`）、`1024-remotion-film-4.0.551.mp4`（`d30f3b68…`）；
  - 对应回执在 `receipts/`。
- **可播放的对拍样片**（`compare/`，同时间轴 3 引擎并排 1080×640，带原旁白）：
  - `fi-same-beat-3way-compare.mp4`（HyperFrames 0.10.75 | Pillow+FFmpeg 12.3.0 | Remotion film 4.0.551；1547 帧 / 51.567 s）；
  - `1024-same-beat-3way-compare.mp4`（1382 帧 / 46.067 s）。
- **Round 8 新产物**（`round8/`）：`remotion-clips/`（3 clip + 回执）、`huashu-motion/`（r8 成片 + adapter 回执 + `om-qa.txt` + `om-check.json` + film HTML）、`huashu-art-motion/`（1.3.2 成片/纯画面 + eval + assembly + deliver-gate + adapter 日志 + qa 日志 + clip_lint 汇总）、`1024-simulated-recording/`（模拟录屏成片 + qc 报告 + ratio 记录 + capture-plan + claims + assets）。
- **验收回执**（`receipts/`）：Round 3 六条成片回执、Round 8 remotion clip 回执与 eval、remotion-film 重渲结果、Easel 三例结果与 authored ASS、1024 模拟录屏 eval 与 qc 报告、`manifest.json`（全部交付文件 SHA-256）。
- **报告**：本文件与 [Round 8 收尾报告](2026-12-31-round8-retest-report.md) 的副本在 `docs/`。

**验收口径**：每条成片都保留 `production_ready:false`、`publish_authorized:false`、`human_review: NOT_RUN`；未有人签署的 review receipt。模拟录屏成片在画面横幅、资产清单、claims、capture-plan、storyboard、qc 回执与报告中均明确标注为非真实录屏。

## 4. 复跑命令（从仓库根目录）

```bash
# 最佳候选（Round 3，同规格三引擎 shot-spec）
python scripts/engine_render.py --engine hyperframes --spec <FI 或 1024 shot-spec.json> --out-dir <out> --output fi.mp4 --json   # 需 CONTENTOPS_HYPERFRAMES_CLI / CONTENTOPS_GSAP_FILE / CONTENTOPS_FONT_FILE
python scripts/engine_render.py --engine remotion-film --spec <shot-spec.json> --out-dir <out> --output fi.mp4 --json             # CONTENTOPS_REMOTION_ROOT=D:/Toolchains/remotion/4.0.551
python scripts/engine_render.py --engine pillow-ffmpeg --spec <shot-spec.json> --out-dir <out> --output fi.mp4 --json
python scripts/engine_render.py --compose --clips <pure.mp4> --audio <voice.wav> --out <final.mp4> --json
# Round 8 逐项（A–G）见 research/animation/2026-12-31-round8-retest-report.md §11；交付清单重建：
python .scratch/spikes/round8/build_final.py
```

## 5. 质量结论

### 5.1 哪段达到或超过（临时对照）基准

| 段落 | 判断 | 依据 |
|---|---|---|
| FI 18.0 → 19.8 s（HF 0.10.75） | **局部超过 v4.2** | 保留队列坐标、结果板与 02 身份；v4.2 16.90→17.25 s 换图后 02 消失；HF 活跃 129/257 vs v4.2 42/151，最长静止 1.0 vs 1.6 s |
| FI 状态/读数板段（如 28.1 s） | 局部可用但未胜 | 28.1 s 时钟徽标仍贴压刻度；38.6–50.0 s 反复占同一画布与小刻度（v4.2 的 17.25 s 图表给了更大阅读面积） |
| 1024 33.0 / 36.6 s（HF 0.10.75） | **局部超过 v5** | 保住双窗、表格与任务对照对象；最长近静止 1.2 s、无大变化；v5 有 15.0/34.8 s 两次大变化、29.8–34.2 s 连续近静止 |
| 1024 26.1 s 密表与双窗细字 | **弱于 v5** | v5 的 32 s 大数字 + 来源标注更易扫读 |
| Huashu Motion 0.3.1 r8（6 s） | 自身节奏达标 | `om qa` 由三项 ✗ 变为通过；仍只是 6 s 静音单镜 |
| Easel v0.3.0 三扩展 | 管线可用 | 作者 ASS / workbench-runtime（逐字节同 pinned）/ 原生混音（合成音） |

### 5.2 哪段仍差、为什么

- **无 H1 基准可比**：所有"达到/超过"只对 v4.2 / v5 临时对照与本机参考定位；整体超越参考**未证**。
- **整片节拍**：HF 两条活跃 50.2% / 45.9%，最长静止 1.0–1.4 s；Huashu 1.3.2 整片虽 78.2% 活跃，但官方门禁仍红灯（快速运动帧 0，只是慢漂+硬切），且无烧录字幕。
- **可读性**：Pillow 字重缺陷使 100/400/760/900 同形（FI 18.0/28.1 s、1024 26.1/30.5 s 需复核）；Remotion `comparison` 深色对比度缺陷；Easel 1024 双字幕。
- **声音**：全部成片 −21.x LUFS / −1.9~−2.0 dBTP，未达 −14 ± 1 LUFS 建议；本地 #437 BGM 库 0/5 可用（NOT_RUN）。
- **素材**：1024 只用模拟录屏素材（真实口径 `real_source_ratio = 0.0000`，假想口径 1.0000 不得称真实），正式 70% 真实素材门禁仍阻止生产验收；FI 为本地模型示例，非真实服务实测。
- **工程**：Manim 模板缺陷、Motion Canvas 时长语义、Huashu Motion 色彩元数据、Huashu Art Motion 需要本机浏览器回退补丁——均为待修项。

### 5.3 仍需具名人类确认（不能由代理替代）

1. **具名人类带声整片评审**（360px 静音连续播放已做抽帧目检，带声主观观感、节奏、配音与字幕样式均未做）；建议先看 1024 的 26.1 s、30.5–36.6 s 与 FI 的 18–20 s、38.6–50 s。
2. **H1 基准片的文件/SHA/认可理由**。
3. **1024 真实授权录屏**（替换模拟素材）；FI 的真实服务/模型输出授权（若要从"示例模型"升级）。
4. **ADR-023**：Easel 的生产合成职责边界；HyperFrames 双版本（0.10.75 实渲 + 0.8.222/0.10.75 离线 media-use 双基线）的长期安排。
5. **Remotion `comparison`/`annotation` 深色对比度修复或禁用**、Pillow 字重修复、Manim 场景层修复的授权与排期。
6. **是否投入使用 #437 BGM 曲库**（当前本机无文件）。
7. **任何发布/对外授权**：当前全部为内部实验样本，`production_ready:false`、`publish_authorized:false`。
