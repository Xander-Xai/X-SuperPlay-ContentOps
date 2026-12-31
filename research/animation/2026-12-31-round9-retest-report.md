---
status: experiment
canonical: false
issue: "#550"
date: 2026-12-31
round: "Round 9 落实用户弹窗回答与收尾 · Claude Code · claude-opus-5 · effort max"
---

# #550 Round 9：H1 基准拆解与对拍、T5 `<hl>` 词级高亮接入、抖音 UI 安全区与封面复核（2026-12-31）

> 口径：沿用 [解耦实验设计](2026-12-31-decoupling-experiment-plan.md) 与 [Round 1](2026-12-31-round1-decoupling-engine-report.md)–[Round 8](2026-12-31-round8-retest-report.md)、[Codex 全引擎评估](2026-12-31-codex-all-engines-evaluation.md)。本轮全部实测于 2026-12-31 在 worktree `feat/550-round2-material` 完成；没做的写 `NOT_RUN`，不推测、不伪造。所有成片/样片仍是**内部实验样本**：`production_ready: false`、`publish_authorized: false`、`human_review: NOT_RUN`，未发布。
>
> 本轮落实用户在弹窗中的 4 个回答：① H1 基准用户指认 `D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-30/550-fifo-review` 目录；② 具名带声盲评 / human review **由 Codex 执行**（本轮不代做）；③ T5 字幕词级高亮 `<hl>` 批准接入 shot spec `caption_events`；④ 真机 360px 安全区 / 封面复核（只做参数与 360px 图核对，不上传不发布）。
>
> 约束执行：仅 Claude Code；未调用 Codex；未合并 main；未自动批准 human review；未发布；未调用付费 provider；未改 `.runtime/easel/` 与 `Easel/`（本 worktree 两者均不存在）；未提交成片/版权素材/绝对主机路径进仓库。交付目录：`D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-31/final/round9/`；过程文件：`<WORKTREE>/.scratch/spikes/round9/`（gitignored）。

## 0. 本轮总览

| # | 用户回答 | 本轮落实 | 状态 |
|---|---|---|---|
| 1 | H1 基准 = `2026-12-30/550-fifo-review` 目录 | 5 条文件全量校验（SHA 与目录内 `verification*.json` 吻合）；**按目录内最新最完整版选定 `v3-audio-first` 为主基准**（`5adaf10b…`，25.4 s / 762 帧），v2/v1/01/02 作同目录较早版本与对照；对 v3 做带时间戳拆解、指标重测、360px 抽帧目检；与 Round 3–8 FI 候选逐段对拍 | **完成（结论 PARTIAL：节拍与信息覆盖达到/超过，平台安全区与响度未超过）** |
| 2 | 具名带声盲评 / human review 由 Codex 做 | 本轮不代做、不代签；所有回执保持 `human_review: NOT_RUN`，记 `reviewer=Codex, state=PENDING_CODEX` | 待 Codex（`NOT_RUN`） |
| 3 | T5 字幕词级高亮 `<hl>` 批准接入 `caption_events` | `shot_engine.py` 支持 `<hl>` 标记与显式 `highlights` 字符区间（含 `highlight_color`），Pillow / HyperFrames / Remotion 三适配器渲染；22 项单测；两条账号 DNA 改 `RENDERED_SHOT_SPEC`；顺手修复 Pillow 可变字重轴缺陷；1024 最终候选 11 句实渲（HF 0.10.75 + Pillow 12.3.0）并 360px 复核 | **完成** |
| 4 | 真机 360px 安全区 / 封面复核 | 双账号各产出 1080×1920 封面 + 360px 预览 + 安全区叠加图 + 参数核对；对 6 条成片做 1 fps 像素分区检查；参数取自公开资料并写明来源与不确定性 | **完成（封面 PASS；成片按参数模型不合格；真机 NOT_RUN）** |

## 1. H1 基准：用户指认目录与主基准选定

### 1.1 目录与文件身份（只读核验）

用户指认目录 `D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-30/550-fifo-review`。目录内 5 条 MP4 与 4 份 JSON/2 张关键帧图；文件 SHA-256 逐条复算，与 `verification.json`、`verification-v1-sapi.json`、`verification-v2-timeline.json` 记录一致（v3/v2/v1 的 SHA 也与 2026-12-30 同名原件一致）。用户只说“这个文件目录下”，未单独点名文件；**本报告写明：主基准由我们按目录内最新、最完整版本选定 `x-superplay-future-intelligence-fifo-v3-audio-first.mp4`**（mtime 12-30 03:16，目录内最新，25.4 s 完整叙事含 5 句字幕），v1/v2 是同目录较早版本，01/02 是 18 s 的 A/B 连续性对照片段。

| 文件 | SHA-256 | 字节 | 帧 / 时长 | 规格 | 解码 | PCM SHA-256（前 16） | 响度 | 角色 |
|---|---|---:|---|---|---|---|---|---|
| `x-superplay-future-intelligence-fifo-v3-audio-first.mp4` | `5adaf10bd5a20bc7…` | 1,240,492 | 762 / 25.400 s | 1080×1920 / 30 fps / h264 yuv420p BT.709 tv / AAC 48 kHz 单声道 | 视频+音频完整解码 PASS | `0aa043d0d39e42c8` | −18.3 LUFS / −1.5 dBTP | **主基准** |
| `…-v2-timeline.mp4` | `25236ee1704b720b…` | 1,881,916 | 900 / 30.000 s | 同上 | PASS | `e0c790954af84cba` | −18.7 / −1.5 | 较早版本 |
| `…-v1-sapi.mp4` | `aaea4fbd8710ec34…` | 1,854,996 | 900 / 30.000 s | 同上 | PASS | `e0c790954af84cba` | −18.7 / −1.5 | 较早版本 |
| `01.mp4` | `0914ae92e89ac6f0…` | 1,028,894 | 540 / 18.000 s | 同上 | PASS | `552e5ac82538742f` | −18.6 / −1.5 | 重构图对照（见 1.4） |
| `02.mp4` | `32a5995d30feb02f…` | 955,742 | 540 / 18.000 s | 同上 | PASS | `552e5ac82538742f` | −18.6 / −1.5 | 连续构图对照（见 1.4） |

目录内 `verification*.json` 均标记 `production_ready:false`、`publish_authorized:false`、`not_run: ["named human review","frozen Easel integration","live platform delivery"]`；`continuity-measurements.json` 记录三个切点（第 126/250/378 帧 = 4.20/8.33/12.60 s）的图区相邻帧灰度差。

### 1.2 量化读数（本轮 2026-12-31 复测，`video_eval` rubric 1.0.0）

方法沿用 5 fps / 90×160 灰度 / 相邻帧 MAD ≥ 0.35 为活跃 / ≥10 为大变化；`video_eval` 加 `--account x-superplay-future-intelligence`。完整数据见交付 `round9/h1/h1-measurements.json`。

| 对象 | 帧 / 时长 | 活跃（5 fps） | 平均 MAD | 最长近静止（起点） | 大变化 | 响度 / 真峰 | `video_eval` |
|---|---|---|---:|---|---:|---|---|
| **H1 主基准 v3-audio-first** | 762 / 25.400 s | **12.7%（16/126）** | 0.283 | **5.8 s（18.4 s）** | 0 | −18.3 LUFS / −1.5 | **FAIL**（时长 <45 s、静止 >2.0 s；活跃比 PARTIAL） |
| H1 v2-timeline | 900 / 30.000 s | 20.8%（31/149） | 0.305 | 7.4 s（20.2 s） | 0 | −18.7 / −1.5 | FAIL（静止 >2.0 s；活跃比、色彩、响度 PARTIAL） |
| H1 v1-sapi | 900 / 30.000 s | 20.8%（31/149） | 0.302 | 7.4 s（20.2 s） | 0 | −18.7 / −1.5 | FAIL（同 v2） |
| H1 01.mp4（重构图） | 540 / 18.000 s | 50.6%（45/89） | 0.761 | 2.4 s（14.2 s） | 0 | −18.6 / −1.5 | 无账号（片段） |
| H1 02.mp4（连续） | 540 / 18.000 s | 50.6%（45/89） | 0.615 | 2.4 s（14.2 s） | 0 | −18.6 / −1.5 | 无账号（片段） |
| 临时对照 v4.2 | 912 / 30.400 s | 27.8%（42/151） | 0.555 | 1.6 s（22.2 s） | 0 | −19.4 / −1.5 | PARTIAL（活跃比、响度建议） |
| **Round 3 FI HyperFrames 0.10.75** | 1547 / 51.567 s | **50.2%（129/257）** | 0.456 | **1.0 s（0.0 s）** | 0 | −21.1 / −1.9 | PARTIAL（仅响度建议） |
| Round 3 FI Pillow+FFmpeg 12.3.0（旧） | 1547 / 51.567 s | 30.7%（79/257） | 0.348 | 1.0 s（0.0 s） | 0 | −21.1 / −1.9 | PARTIAL（仅响度建议） |
| Round 3 FI Remotion film 4.0.551 | 1547 / 51.567 s | 50.6%（130/257） | 0.444 | 1.0 s（0.0 s） | 0 | −21.1 / −1.9 | PARTIAL（仅响度建议） |
| Round 7 FI HyperFrames 0.8.222（纯画面，静音） | 1547 / 51.567 s | 50.2%（129/257） | 0.452 | 1.0 s（0.0 s） | 0 | 无音轨 | FAIL（无音轨） |
| Round 8 FI Huashu Art Motion 1.3.2 | 1547 / 51.567 s | 78.2%（201/257） | 1.219 | 1.6 s（33.0 s） | 2 | −21.1 / −1.9 | PARTIAL（仅响度建议；官方交付门禁另为红） |

旁白停顿（`silencedetect -40 dB / 0.25 s`）：v3 共 9 段、合计约 5.55 s（6 处约 0.83–0.84 s 句间停顿 + 片尾 1.17 s）；Round 3 FI 共 12 段、合计约 3.19 s（多为 0.26–0.33 s）。

### 1.3 主基准 v3-audio-first 带时间戳拆解（1 fps 联系表 + 关键帧 360px 目检）

画面：浅米色底（约 `#F5F2EC`）深绿/荧光黄绿工程线稿风格；左上栏目「未来智能 / 单处理位推理示意 · FIFO」；主标题常驻「请求排第二，要等多久？」；上方主面板「等待队列 → 处理位」以 02（黄绿）/01（深绿）胶囊表示；右上角秒表计数；中部提示条与时间条；下方左对齐两行大字幕；字幕下仍有约 25–30% 空白。

| 时码 | 画面 / 事件 | 字幕（v3 SRT 逐字） | 观察 |
|---|---|---|---|
| 0.0–3.1 s | 02 在等待队列、01 在处理位，右上秒表 1.3→3.3 s 走时；提示条「一号占着处理位，二号只能等。」 | 「推理请求排在第二，要等多久？」 | 开场同屏给出问题、约束对象与单处理位；**主体静态，只走秒表** |
| 3.1–4.3 s | 01 离开，02 进入处理位；提示条「处理位空出，二号沿原路径接手。」 | 「只有一个处理位。一号结束，二号才开始。」 | 交接可见；**同一状态延续到 8 s** |
| 4.3–8.0 s | 02 在处理位，秒表 5.1→7.x s 走时，提示条不变 | 同上 | **整段画面仅秒表变化**（5 fps 计量中大量 0 活跃帧） |
| 8.0–13.0 s | 进入「基线回放 · 二号第 1 秒到达」：单条时间条「一号处理 4 秒 / 二号等 3 秒」，0/1/4/6 s 刻度，1 s 处竖线 | 「二号第一秒到。一号用四秒，二号等三秒。」 | 首次给出可复算的等待数值与到达线 |
| 13.0–18.3 s | 进入「对照回放 · 二号第 1 秒到达」：第二条棕色时间条「一号处理 6 秒 / 二号等 5 秒」，与第一条同尺 | 「让一号多用两秒。二号到达没变，却要等五秒。」 | 对照实验讲清（到达不变、用时 +2 s、等待 +2 s） |
| 18.4–23.4 s | 两条时间条保持完成态；字幕换为总结；**画面主体无新信息** | 「先到先服务，排的是顺序。排得靠前，也可能等很久。」 | **最长近静止 5.8 s（18.4–24.2 s）** |
| 约 23.5–25.4 s（24 s 抽样帧可见） | 出现深绿横条「顺序相同，等待时间不同。」，随后保持至片尾 | 同上 | 全片无模型来源/边界声明、无复现命令；末尾无 CTA |

360px 目检（360×640）：标题与两行字幕可读（字幕约 16 px 字高、黑字米白底对比高）；面板内小字（「二号等待」「一号处理中」「基线回放 · 二号第 1 秒到达」「单处理位调度示意」）约 10–12 px，偏小需凝视；秒表数字约 12 px；无裁切/重叠；字幕位于 y≈62–69%（1194–1323 px），按后文参数模型**不落入**抖音底部 380/480 px 区。

### 1.4 v1 / v2 / 01 / 02 与 v3 的关系（本轮实测）

- **v1-sapi 与 v2-timeline 画面相同、音频解码哈希相同**：抽样帧（2.0/4.2/8.33/12.6/16.5/24.6 s）两两灰度 MAD 0.007–0.356；两者的设计是另一稿（主标题「排在第二，要等多久？」、等待队列 03→处理位 02、Systems/FIFO 角标）。其旁白停顿 13 段合计 15.36 s，含 17.35–20.32 s（约 3.0 s）与 26.16–30.0 s（约 3.9 s）长静音 → 被 v3「audio-first」重做取代（v3 用 5.6 s 总停顿覆盖 25.4 s）。
- **01 = 重构图（reframed），02 = 连续构图（continuous）**：用 `crop=930:785:72:365,scale=228:194` 复算相邻帧灰度差——01 在 126/250/378 帧为 13.04/18.71/15.34，02 为 4.93/4.75/0.00，与 `continuity-measurements.json` 的 13.24/5.08、19.09/4.89、15.59/0.00 同向、量级一致（缩放与裁切实现差异）。两者同一旁白（PCM `552e5ac8…`），18 s 截取，是 v3 之前的连续性对照实验素材，不是完整叙事。

### 1.5 与 Round 3–8 FI 候选逐段对拍

Round 3–8 的 FI 整片候选共用同一份 FI shot spec（Round 3 起 36 句、51.567 s；R7 0.8.222 与 R8 Huashu 1.3.2 为同规格复渲/换引擎，数据与旁白一致）。主基准 v3 的 5 个叙事节拍与 R3 FI 的对位如下（R3 时码为成片时码）：

| v3 节拍（时码 + 字幕） | R3–8 FI 对应时码与字幕 | 对拍结论 |
|---|---|---|
| 开场提问 0.0–3.1 s「推理请求排在第二，要等多久？」 | 0.00–2.50「二号排在第二，要等多久？」；2.64–4.10「只有一个处理位。」；4.24–5.54「先到先服务。」 | 同题同答，R3 把约束与规则提前显式说出；画面直接给出等待区/处理位与 01/02 对象 |
| 规则与交接 3.1–8.0 s「只有一个处理位。一号结束，二号才开始。」 | 5.68–13.19「一号先用四秒 / 二号第一秒到 / 二号只能等 / 到第四秒， / 一号结束。 / 二号接手。」 | R3 逐秒推进状态（阶段对象 01/02、刻度 0–6 s、进度线、阶段文字事件），不再只走秒表；基本持续活跃 |
| 实验 A 等待 8.0–13.0 s「二号第一秒到。一号用四秒，二号等三秒。」 | 10.10–15.54「到第四秒，一号结束。二号接手。它等了三秒。看实验 B。」+ 12.29–13.19「二号接手」+ panel 行「实验 A · 一号 4s → 到 1s · 接 4s · 等 3s」 | 数值一致（等 3 秒）；R3 用 panel 行常驻显示三量（到达/接手/等待） |
| 实验 B 对照 13.0–18.3 s「让一号多用两秒。二号到达没变，却要等五秒。」 | 15.68–23.87「到达没变。一号多用两秒。二号照样早到。它现在等五秒。等了五秒。打开本地脚本。」+ panel 行「实验 B · 一号 6s → 到 1s · 接 6s · 等 5s」 | 语义完整对应；R3 补「到达没变」与「照样早到」的显式对照语句 |
| 总结 18.4–25.4 s「先到先服务，排的是顺序。排得靠前，也可能等很久。」+ 深绿条「顺序相同，等待时间不同。」 | 24.01–38.78「运行这个脚本。输出两行结果。一号用时四秒，二号等三秒。一号用时六秒，二号等五秒。到达都在一秒。变的是用时。先到先服务，排的是顺序。」+ 27.2/30.2 s 两条等待柱 + verdict「到达相同 · 等待多 2 秒」；38.92–51.40 追加「这是我写的模型。单处理位排队。输入只有到达和处理用时。命令在项目里，可以照着重跑。模型只覆盖排队，不等于线上实测。」 | R3 保留“先到先服务/顺序”并加「到达相同、等待多 2 秒」可复算 verdict、等待柱、模型来源与边界声明（v3 无）；v3 的「排得靠前，也可能等很久」「顺序相同，等待时间不同」在 R3 没有逐字对应（由数字与 verdict 表达） |

量化对拍（同一测量口径）：

| 指标 | v3 主基准 | R3 FI HF 0.10.75 | R3 FI Pillow（旧） | R3 FI Remotion film | R7 HF 0.8.222 | R8 Huashu 1.3.2 | 判定 |
|---|---|---|---|---|---|---|---|
| 时长 / 帧 | 25.400 s / 762 | 51.567 s / 1547 | 51.567 s / 1547 | 51.567 s / 1547 | 51.567 s / 1547 | 51.567 s / 1547 | R3–8 满足 FI 45–60 s；v3 不满足 |
| 活跃比（5 fps） | 12.7% | **50.2%** | 30.7% | **50.6%** | 50.2% | 78.2% | R3–8 全部超过（R8 Huashu 最高但官方门禁红） |
| 最长近静止 | 5.8 s @18.4 s | **1.0 s** | 1.0 s | 1.0 s | 1.0 s | 1.6 s | R3–8 全部更短（≤ FI DNA 2.0 s，v3 超限） |
| 平均 MAD | 0.283 | 0.456 | 0.348 | 0.444 | 0.452 | 1.219 | R3–8 均更高 |
| 大变化（MAD≥10） | 0 | 0 | 0 | 0 | 0 | 2 | R3 系列与 v3 持平（无硬切）；R8 Huashu 有 2 次硬切 |
| 字幕句数 / 句均时长 | 5 / ≈5.1 s | 36 / ≈1.43 s | 同 | 同 | 同 | 同 | R3–8 信息密度约 7 倍；句均 1.4 s 更接近抖音节奏，但是否“太快”属主观（NOT_RUN） |
| 旁白停顿总计 | 5.55 s（9 段） | 3.19 s（12 段，多为 0.26–0.33 s） | 同 | 同 | 同 | 同 | R3 句间更紧凑，无长静音 |
| 响度 / 真峰 | −18.3 LUFS / −1.5 | −21.1 / −1.9 | −21.1 / −1.9 | −21.1 / −1.9 | 无音轨 | −21.1 / −1.9 | **v3 更响**；两者均未到 −14±1 LUFS |
| 平台 UI 安全区（参数模型，见 §5） | 字幕在 y 62–69%：不落入底部 380/480 px 区；顶部栏目/标题落入 220–240 px 顶部区；右 180 px 区落入 | 顶部 rail/kicker、右 140/180 px 区、底部 380/480 px 区（字幕带 81–93.75%）全部落入 | 同 | 同 | 同 | 同 | **R3–8 均未经过平台 UI 安全区校正**；v3 字幕位置更安全 |

360px 抽帧目检（双方各 9–13 帧）：v3 与 R3 FI 的标题（约 25 px 高）与字幕（约 15–16 px 高）在 360px 下均可读；R3 面板行/刻度/阶段标签约 10–13 px 偏小但可辨；v3 的浅色底对比度高。R3 深色 DNA 底（`#0F1117`）与 v3 浅米色底是两套视觉方向，喜好判断没有具名盲评（`NOT_RUN`，转 Codex）。

### 1.6 H1 结论：“是否达到/超过基准”

**PARTIAL —— 在节拍、信息密度与证据覆盖上达到并超过 H1 基准；在平台 UI 安全区、响度与主观观感上未超过基准。**

达到/超过的证据：
1. 活跃比 50.2–78.2% vs 12.7%；最长近静止 1.0–1.6 s vs 5.8 s；平均 MAD 0.35–1.22 vs 0.283；无新增硬切（R3 三引擎 0 次）。
2. 时长/句数：51.567 s / 36 句 vs 25.400 s / 5 句；同样覆盖 v3 的 5 个叙事节拍（见 §1.5 表），并新增「到达相同 · 等待多 2 秒」verdict、等待柱、本地脚本复现命令与「模型只覆盖排队，不等于线上实测」边界声明。
3. `video_eval`（FI 账号 rubric 1.0.0）：R3 三引擎仅 `loudness_advisory` PARTIAL，全部硬项 PASS；v3 自身 FAIL（时长、静止）。

未超过 / 仍需处理的证据：
1. 平台 UI 安全区：按 §5 参数模型，R3–8 的顶部 rail/kicker、右侧边距与底部字幕带与抖音 UI 覆盖区重叠；v3 的字幕在 y 62–69% 不落入底部 380/480 px 区（但顶部栏目与右缘同样落入）。
2. 响度：−21.1 LUFS 低于基准的 −18.3 LUFS，两者都未达 −14±1 LUFS 建议值。
3. 主观观感（深色 vs 浅色、句速 1.4 s 是否过快、配音自然度）没有具名带声盲评 → 由 Codex 执行，本轮 `NOT_RUN`。
4. H1 身份说明：用户指认的是目录；主基准 v3 是“我们按目录内最新最完整版本选定”，不是用户逐字点名文件；如用户要改指 v1/v2 或 01/02，结论需按同一张表重读。

## 2. 具名带声盲评 / human review（reviewer = Codex）

- 用户已指定：具名带声盲评 / human review **由 Codex 做**。本轮不代做、不代签。
- 所有成片回执保持 `human_review: "NOT_RUN"`、`production_ready: false`、`publish_authorized: false`。
- 建议 Codex 优先听看：1024 高亮成片（§3.4，重点 4.6 / 16.5 / 22.4 / 31.4 / 45.2 s）与 Round 3 1024 候选（26.1 / 30.5–36.6 s）、FI 候选（18–20 s、38.6–50 s，以及 §1.5 对拍表）；结论需记录 `reviewer=Codex`、时间码、逐项判断（静音 / 带声）。
- 状态：`PENDING_CODEX / NOT_RUN`（本轮）。

## 3. T5：`<hl>` 词级高亮接入 shot spec `caption_events`

### 3.1 实现（`src/contentops/media/shot_engine.py`）

- **输入**：`caption_events[i].text` 可含 `<hl>词</hl>`（可多段）；规范化后 `text` 为纯文本，新增 `spans:[{start,end,color}]`（字符区间，左闭右开，按 `start` 排序、不可重叠）。不写高亮的事件结构**保持原样**（无 `spans` 键，既有 spec 哈希不受影响）。
- **颜色**：事件可选 `highlight_color`（`#RRGGBB`，默认 `palette.accent`，两账号 DNA 的 `caption_style.highlight` 同为 `#38BDF8`）；亦可写显式 `highlights:[{start,end,color?}]` 字符区间（自动从纯文本计算）。
- **拒绝**：未闭合 `<hl>`、孤立 `</hl>`、嵌套 `<hl>`、空 `<hl></hl>`、非法颜色、越界/空/重叠区间 → `SHOT_SPEC_INVALID`。
- **渲染**：
  - `pillow-ffmpeg`：按换行后的行偏移切 run，逐 run 用 `draw.textlength(前缀)` 定位；无高亮时走原单段绘制路径（输出与改前一致）。
  - `hyperframes`：行内 `<span style="color:#RRGGBB">…</span>`；无高亮输出与改前一致。
  - `remotion-film`：`remotion_props` 增加 `line_runs`（仅带高亮的事件），TSX 以 `<span style={{color}}>` 渲染；无 `line_runs` 时保持原路径。
- **Pillow 可变字重缺陷修复**：Pillow 12 的 `get_variation_axes()` 返回 `{'name': b'Weight'}`；原代码 `str(name).lower()` 得 `"b'weight'"` 永不命中，实际绘制默认 100（极细）。改为 bytes 解码后 `100/400/730/900` 得到不同字形掩膜（Round 7 审计的第 ② 项缺陷关闭）。
- **DNA 配置**：`config/accounts/x-superplay-1024.json` 与 `x-superplay-future-intelligence.json` 的 `visual.caption_style.highlight_rendering`：`DECLARED_NOT_RENDERED` → `RENDERED_SHOT_SPEC`；`highlight_note` 更新为“shot-spec 适配器已渲染；Easel ASS 烧录仍为单一均匀样式”。`projects/*/sources/pinned/*` 是历史快照，不改。
- **文档**：[T5 证据](2026-12-30-t5-caption-evidence.md) 追加 Round 9 更新；[吸收账本](2026-12-30-absorption.md) MB-07 改为 ABSORBED。历史报告（2026-12-30 对标、Round 3 表）保留当时事实。

### 3.2 测试（`tests/test_engine_registry.py`，CI 经 `config/ci/test-suites.json` 全覆盖）

新增 4 项 + 原 18 项 → **22/22 PASS**（本机）：
- `test_caption_highlight_markup_parses_and_validates`：默认/自定义颜色、显式 `highlights`、无标记保持旧结构；4 类非法标记 + 4 类非法区间/颜色全部拒绝。
- `test_caption_highlight_runs_across_wrapped_lines`：跨折行 span 的 run 切分。
- `test_caption_highlight_renders_in_pillow_html_and_remotion`：HF HTML 的 `<span style="color:#38BDF8">`/`#FBBF24`；Remotion `line_runs`；Pillow 像素级核对——高亮帧在字幕带出现青色/金色像素（>50 px），纯文本对照为 0；高亮帧与纯文本帧的差异 bbox 完全落在字幕带内。
- `test_pillow_font_applies_the_variable_weight_axis`：100 < 400 < 730 字形墨量递增。
另运行：`tests/test_shot_spec_dna.py` 8/8、`tests/test_account_dna.py` 45 passed / 2 skipped、`python scripts/check_account_dna.py --json` → overall PASS。

### 3.3 应用到 1024 最终候选（11 句）

以 `D:/AI-Outputs/.../2026-12-31/x-superplay-1024-continuity-film-r3-shot-spec-2026-12-31.json` 为底，仅给 11 句加 `<hl>`（DNA/调色板默认高亮色 `#38BDF8`，无其它改动）：

| 起点 | 字幕（`<hl>` 标注） | 时间（成片时码） |
|---|---|---|
| 3.94 s | 只盯`<hl>黄色二号</hl>`。 | 3.94–5.37 |
| 6.92 s | 下面`<hl>留住二号</hl>`。 | 6.92–8.35 |
| 11.24 s | 我取了`<hl>三个切点</hl>`。 | 11.24–12.78 |
| 15.90 s | 算`<hl>平均灰度差</hl>`。 | 15.90–17.39 |
| 21.50 s | `<hl>固定构图</hl>`都更小。 | 21.50–23.04 |
| 26.18 s | 切构图`<hl>变化大</hl>`。 | 26.18–27.58 |
| 27.72 s | 固定构图`<hl>很小</hl>`。 | 27.72–29.09 |
| 30.80 s | `<hl>不替你判好坏</hl>`。 | 30.80–32.23 |
| 38.23 s | `<hl>复现命令</hl>`在项目里。 | 38.23–40.04 |
| 43.07 s | 这是`<hl>自制对照</hl>`， | 43.07–44.36 |
| 44.50 s | `<hl>不是线上录屏</hl>`。 | 44.50–45.90 |

渲染与合成（`scripts/engine_render.py`，均 `EXECUTED`；纯画面回执与合成回执在交付 `round9/t5-highlight/`）：

| 成片 | 纯画面 SHA-256（前 16） | 成片 SHA-256（前 16） | 帧 / 时长 | 活跃（5 fps） | 最长近静止 | 响度 | `video_eval` |
|---|---|---|---:|---|---|---|---|
| 1024 基准 HF 0.10.75（R3） | — | `612a69e5c926f109` | 1382 / 46.067 | 45.9% (105/229)，MAD 0.792 | 1.2 s @23.2 | −21.7 / −2.0 | PARTIAL（仅响度建议） |
| 1024 基准 Pillow（R3，旧细字重） | — | `a2410ad55bfc8b96` | 1382 / 46.066 | 36.2% (83/229)，MAD 0.655 | 1.4 s @24.6 | −21.7 / −2.0 | PARTIAL（仅响度建议） |
| **1024 高亮 HF 0.10.75** | `9552c33d6302faf…` | `0597ab89c06a59d9…` | 1382 / 46.067 | 45.9% (105/229)，MAD 0.777 | 1.2 s @23.2 | −21.7 / −2.0 | PARTIAL（仅响度建议） |
| **1024 高亮 Pillow 12.3.0（字重修复后）** | `c5d4f9ad6fce7835…` | `3b1b5d3242e3b18d…` | 1382 / 46.066 | 46.7% (107/229)，MAD 0.758 | 1.4 s @36.6 | −21.7 / −2.0 | PARTIAL（仅响度建议） |
| 1024 Pillow 对照（同 spec 无 `<hl>`，字重修复后） | `cca0d6d969721abb…` | `335a1259389fffea…` | 1382 / 46.066 | 46.7% (107/229)，MAD 0.771 | 1.4 s @36.6 | −21.7 / −2.0 | PARTIAL（仅响度建议） |

- 5 条成片解码 PCM SHA-256 同为 `fd40778c9263ef9f…`（与 R3 1024 旁白一致）；Video 流均 1080×1920 / 30 fps / BT.709 三元组 + tv / AAC 48 kHz 单声道；完整解码 PASS。
- **只改字幕颜色**：与各自同引擎对照的整帧灰度 MAD 0.154–0.247（仅字幕带差异）；与 R3 HF 基准 MAD 0.215/0.340/0.376（4.6/22.4/31.4 s）。
- **像素核对（字幕带 `x 60–1020, y 1555–1800`，9 个抽样时刻）**：基准 HF 与 Pillow 对照均为 0 个青色像素；HF 高亮 2517–5641 px；Pillow 高亮 2520–5496 px（逐时刻与 HF 相差 <4%）；白色文本像素相应减少（高亮词由白变青），说明两个字素范围与颜色一致。
- **Pillow 字重修复效果**：同一 1024 spec 的 Pillow 成片活跃比 36.2% → 46.7%（字幕由 100 字重细体恢复为 730 粗体），与 HF 的 45.9% 接近；旧 R3 Pillow 候选（细体）未重渲，保留为历史产物。
- **360px 复核**：`round9/t5-highlight/stills-360/` 12 张（hf / pillow-fixed / pillow-control × 4.6、16.5、22.4、45.2 s）。目检：高亮词青色清晰、与白字区分明显；字幕位置/换行无变化；无裁切、无重叠；360px 下高亮词（如“黄色二号”“固定构图”“不是线上录屏”）一眼可辨。`video_eval` 与基准同为 PARTIAL，仅 `loudness_advisory`。
- **NOT_RUN**：Easel ASS 烧录路径仍是单一均匀样式（未改）；真机听审；生产 M5 主链接入（本轮只走 `engine_render.py` 独立样片）。

## 4. 真机 360px 安全区 / 封面复核（不上传、不发布）

### 4.1 参数来源与口径（先调研）

没有找到抖音官方发布的像素安全区文件（未检索到官方数字；公开资料一致说平台只给模板/无公开像素表）。本轮用可查的公开资料建立**参数模型**并保守取并集，全部写成可复算参数（`round9/covers/cover-check.json` 的 `parameters`）：

| 模型 | top | bottom | left | right | 额外 | 来源（2026-12 检索） |
|---|---:|---:|---:|---:|---|---|
| 抖音第三方指南（`douyin_guide`） | 220 | 380 | — | — | — | cardcrafter 2026-07《抖音封面 9:16 尺寸与避安全区》；另 xaxcp 2026-11：右栏约 120、底部约 350、顶部约 150 |
| TikTok 信息流广告安全区文件（缩放到 1080×1920，`tiktok_ad_template`） | 240 | 660 | 120 | 120 | 按钮列 180 px 宽、y≥840（x≥780） | TikTok In-Feed safe-zone file（720×1280 → ×1.5），多家 2026-10/12 复核 |
| 竖屏普通贴保守下限（`organic_min`） | 210–240 | 480 | 60–120 | 140–178 | 按钮列 x≥900, y≥840 | revid.ai / fooh.com / amplifier.so 2026-10 |
| **封面设计并集（`strict_union`，本轮采用）** | **240** | **480** | **120** | **180** | 按钮列 x≥900, y≥840 | 以上各行最严值 |
| 封面个人主页栅格裁切（`center_square`） | 420 | 420 | 0 | 0 | 1080×1080 中心方 | TikTok/抖音封面 3:4–1:1 栅格裁切（click-thumb / thumbnailstudiohq 2026） |

说明：这些是**参数模型，不是抖音官方数值**；不同机型/文案长度/版本会移动边界。真机实测 `NOT_RUN`（本轮不上传、不登录平台；按用户指示只做参数 + 360px 图复核）。

### 4.2 双账号封面（交付 `round9/covers/`）

封面为本地 Pillow 生成（1080×1920，DNA 调色板 `#0F1117/#161B26/#F1F5F9/#94A3B8/#38BDF8`，NotoSansSC-VF），按 DNA 的封面约束：单行主标题、留白 ≥30%、非渐变、非全幅截图。

| 账号 | 主标题（单行） | 副行 / 冲突句 | 线稿 | 墨迹 bbox（1080×1920） | 背景占比 | strict_union | center_square | 按钮列 |
|---|---|---|---|---|---|---|---:|---|
| 未来智能（FI） | 排第二，要等多久？ | 单处理位 FIFO · 示例输入 / 一号占 4 秒，二号就要等 3 秒 / 一号加到 6 秒，二号就等 5 秒 | 等待队列（02）→ 单处理位（01）线稿 + 箭线 + “只处理一个”刻度 | x 120–846, y 476–1278 | 90.9% | **PASS** | **PASS** | **PASS** |
| 1024 | 画面为什么会跳？ | 同源回放 · 固定取景窗 · 自制对照 / 上面切构图，下面留住二号 / 切点前后帧：固定构图变化更小 | A/B 两层取景窗 + 黄色 02 胶囊 | x 120–896, y 476–1317 | 90.7% | **PASS** | **PASS** | **PASS** |

- 每个账号 4 个文件：`<account>-cover-1080x1920.png`（成品）、`<account>-cover-360.png`（360×640 预览）、`<account>-cover-safezone-overlay-1080.png`（红色=严格并集覆盖区、绿框=安全框、黄框=中心方格）、`<account>-cover-360-overlay.png`（360px 叠加图）。360px 目检：标题在 360 宽约 29–31 px、冲突句约 18 px，均清晰；在叠加图里标题、线稿、冲突句全部落在绿框与黄框内；360px 预览无文字压边、无裁切。
- 结论：**双账号封面通过全部参数模型（含最严并集与主页栅格裁切）**。未上传、未发布、未做平台封面预览（`NOT_RUN`）。

### 4.3 成片（R3 与 Round 9 高亮成片）抖音 UI 安全区参数复核

方法：1 fps 抽帧（1080×1920→540×960 灰度），统计每个参数区内的“墨迹像素”（深色 UI 用亮度 >70；浅色 UI 自动切换为 <140）；阈值 >20 px 记为该帧命中。数据 `round9/safezone/film-safezone-check.json`；每片另存 360px 覆盖区叠加图（`round9/safezone/*-360-*.png`）。

| 成片 | 采样帧 | 墨迹总 bbox | top 220/240 命中帧 | right 140/180 命中帧 | bottom 380 命中帧 | bottom 480 命中帧 | 按钮列命中帧（x≥900,y≥840） | 字幕带带内（y 1555–1800） |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| FI Round 3 HF 0.10.75（最佳 FI 候选） | 52 | x 76–1021, y 56–1705 | 52/52 | 52/52 | 52/52 | 52/52 | 52/52 | 44/52 |
| FI Round 3 Pillow / Remotion（同布局） | 同 | 同 | 同 | 同 | 同 | 同 | 同 | 同 |
| 1024 Round 3 HF 0.10.75（最佳 1024 候选） | 46 | x 76–1005, y 56–1705 | 46/46 | 46/46 | 46/46 | 46/46 | 46/46 | 46/46 |
| 1024 Round 3 Pillow（旧） | 46 | x 76–1005, y 68–1693 | 46/46 | 46/46 | 46/46 | 46/46 | 46/46 | 46/46 |
| 1024 高亮 HF 0.10.75（Round 9） | 46 | x 76–1005, y 56–1705 | 46/46 | 46/46 | 46/46 | 46/46 | 46/46 | 46/46 |
| 1024 高亮 Pillow（Round 9） | 46 | x 76–1005, y 68–1697 | 46/46 | 46/46 | 46/46 | 46/46 | 46/46 | 46/46 |
| **H1 主基准 v3-audio-first** | 25 | x 84–913, y 144–1333 | 25/25 | 0/25（right 140）/ 25 在 right 180 边界外缘 | **0/25** | **0/25** | 1/25（24 s 深绿条） | 0/25 |

读法与结论（成片层面）：
1. **R3/Round 9 全部成片不通过参数模型**：顶部 progress rail + kicker 位于 y 56–160（落入 top 220/240）；主内容右缘到 x 1005–1021（右侧边距仅 60–76 px，落入 right 140/180 列，且在 y≥840 的按钮列 x≥900 内）；**字幕带 1555–1800 整体落入 bottom 380（y≥1540）与 bottom 480（y≥1440）区**。字幕文字中心约 y≈1680，正好在抖音底部文案/用户名区。
2. **H1 主基准 v3 的字幕在底部安全区内**：其字幕位于 y≈1194–1323（62–69%），bottom 380/480 均为 0 命中——这是 v3 相对 R3 的一个明确优势；但 v3 的顶部栏目/标题（y 144–约 230）仍在 top 220/240 内，面板右缘接近 right 180 边界。
3. 最小改动建议（待 Owner 批准，本轮不改成片）：① `typography/layout` 把顶栏内容下移，使最上墨迹 ≥ 240 px（当前 56–96）；② 左右安全边距由 `left_pct/right_pct 7%`（76 px）提高到 ≥140 px（保守 180 px，且下移区域避开 x≥900 的按钮列）；③ 字幕带底边不要锚在 6.25%（y=1800），应把字幕带抬到 y≤1540（抖音 380 模型）或 y≤1440（保守 480 模型）——例如把 `safe_area.bottom_pct` 提到 ≥20%（384 px）或单独定义 `caption_band` 底边，使整条字幕带落在底部 UI 区之上；④ 改完用同一脚本复测（`check_films.py`）。

## 5. 最终引擎决策与链路（并入 Round 9 结果）

| 决策项 | Round 8 判定 | Round 9 更新 |
|---|---|---|
| **1. HyperFrames 0.10.75** | 下一轮双账号内部渲染首选（非生产优胜）；完整离线 media-use 运行时 | 不变。Round 9 用它渲染 1024 高亮成片（含 `<span style>` 高亮支持），EXECUTED、1382 帧、`video_eval` 同基准 |
| **2. Pillow + FFmpeg 12.3.0** | 独立技术复核与离线回退；**画面等价说法被推翻（字重缺陷未修）** | **字重缺陷已修**（`_pillow_font` bytes 轴名解码）；Pillow 字幕恢复 730 粗体，1024 活跃比 36.2%→46.7%，高亮像素与 HF 一致（差 <4%）。仍只作独立复核/回退；Pillow 与 HF 的整帧 MAD 仍约 5.8（光学/字形渲染差异未消除） |
| **3. Remotion 4.0.551** | `remotion-film` 的 React 专项；clip 契约 PASS 但只按模板留用 | `remotion_props`/TSX 已支持 `line_runs` 高亮（单测覆盖）；未重渲整片 |
| **4. Manim / 5. Motion Canvas / 6–7. Huashu** | 见 Round 8 表 | 无变化（未重测） |
| **8a. Easel v0.3.0 / 8b. v0.2.1** | 见 Round 8 表 | 无变化；Easel ASS 路径的 `<hl>` 仍为单一均匀样式（JSON 已改为 `RENDERED_SHOT_SPEC` 并注明范围） |

**当前最佳实验链路**：`shot spec（含 caption_events <hl> spans）→ engine_render.py --engine hyperframes 0.10.75（或 pillow-ffmpeg 复核）→ --compose（FFmpeg 封装旁白）→ video_eval / 360px 抽帧 / 安全区参数脚本`。Round 9 该链路在 1024 上跑通两条成片与一条对照。生产合成职责仍依 ADR-023 未改。

## 6. 质量结论（更新）

1. **H1**：已由用户指认目录解决“缺失证据”；以目录内最新最完整 `v3-audio-first` 为主基准，FI 候选在节拍/信息密度/证据覆盖上**达到并超过**（PARTIAL 全会话结论），平台安全区/响度/主观观感**未超过**。
2. **T5**：`<hl>` 已接入 shot spec 并三引擎支持；1024 高亮成片 HF/Pillow 两条已出、360px 可读、只改字幕颜色；Easel ASS 未接入。
3. **安全区**：双账号封面通过参数模型；R3/Round 9 成片在顶部、右侧与底部字幕带与抖音 UI 覆盖区重叠（参数模型），需改版式后再验收；真机 `NOT_RUN`。
4. **仍阻断生产验收**：具名带声审片（转 Codex，`NOT_RUN`）；1024 真实授权录屏（0% 真实素材，仍用自制对照）；FI 真实服务输出（示例模型）；响度 −21.1/−21.7 vs −14±1 LUFS；成片安全区改版（§4.3 建议）；Easel 双字幕/帧取整/声道差；ADR-023 生产合成职责。
5. **Pillow 字重**从“待修”变为“已修并加回归测试”。

## 7. 本轮运行的门禁/测试与 NOT_RUN

**已运行通过**：`python tests/test_engine_registry.py` 22/22（新增 4 项，含 Pillow 真渲染与 HF HTML/Remotion props）；`python tests/test_shot_spec_dna.py` 8/8；`python tests/test_account_dna.py` 45 passed / 2 skipped；`python scripts/check_account_dna.py --json` overall PASS；`python scripts/dev_check.py` 结果见提交/CI。另：`python scripts/engine_render.py` pillow-ffmpeg 与 hyperframes 渲染均 `EXECUTED`。

**NOT_RUN**：具名带声盲评/human review（Codex）；真机抖音 UI 安全区与平台封面预览；上传/发布；Easel ASS `<hl>` 路径；Remotion 整片含高亮重渲；1024 真实录屏；响度归一化；`dev_check.py` 之外的完整 pytest 矩阵。

## 8. 交付与复跑命令

交付目录 `D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-31/final/round9/`（总清单 `../manifest.json` 更新）：

- `h1/`：`h1-measurements.json`、`h1-v3-contact-1s.jpg`、`h1-v2-contact-1s.jpg`、`h1-r3-fi-hf-contact-2s.jpg`、`h1-v42-contact-2s.jpg`、`h1-v3-t02.00.png`、`h1-v3-t08.33.png`、`h1-v3-t18.40.png`、`h1-v3-t24.80.png`。
- `t5-highlight/`：`spec-1024-caption-highlight.json`、`1024-caption-highlight-hyperframes-0.10.75.mp4`、`1024-caption-highlight-pillow-ffmpeg-12.3.0.mp4`、`1024-control-pillow-ffmpeg-12.3.0.mp4`、`pure/`（纯画面 + 回执 ×3）、`receipts/`（合成回执 ×3）、`t5-highlight-eval.json`、`stills-360/`（12 张）。
- `covers/`：`future-intelligence-cover-*.png` ×4、`1024-cover-*.png` ×4、`cover-check.json`。
- `safezone/`：`film-safezone-check.json`、360px 覆盖区叠加图 ×6。
- `../docs/`：本报告与更新后的 FINAL-DELIVERY 副本。

```bash
# T5：1024 高亮 spec 渲染 + 合成（在 worktree 根目录）
CONTENTOPS_HYPERFRAMES_CLI=D:/Toolchains/hyperframes/0.10.75/node_modules/hyperframes/bin/hyperframes.mjs \
CONTENTOPS_HYPERFRAMES_BROWSER="C:/Program Files/Google/Chrome/Application/chrome.exe" \
CONTENTOPS_GSAP_FILE=D:/Toolchains/huashu-motion/0.3.1/templates/blank/vendor/gsap.min.js \
CONTENTOPS_FONT_FILE=C:/Windows/Fonts/NotoSansSC-VF.ttf \
python scripts/engine_render.py --engine hyperframes --spec <round9>/t5-highlight/spec-1024-caption-highlight.json \
  --out-dir <work>/render --output 1024-hl-hf-pure.mp4 --json
python scripts/engine_render.py --engine pillow-ffmpeg --spec <...>/spec-1024-caption-highlight.json \
  --out-dir <work>/render --output 1024-hl-pillow-pure.mp4 --json
python scripts/engine_render.py --compose --clips <...>/1024-hl-hf-pure.mp4 --audio <...>/voice.wav --out <...>/1024-caption-highlight-hf.mp4 --json
python tests/test_engine_registry.py
# 封面 + 安全区（过程脚本，gitignored）
python .scratch/spikes/round9/covers/make_covers.py
python .scratch/spikes/round9/safezone/check_films.py .scratch/spikes/round9/safezone/films.json
# H1 复测
python .scratch/spikes/round9/h1/measure.py
```
