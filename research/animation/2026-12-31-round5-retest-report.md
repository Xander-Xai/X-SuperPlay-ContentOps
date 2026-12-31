---
status: experiment
canonical: false
issue: "#550"
date: 2026-12-31
round: "Round 5 补测 · Claude Code · claude-opus-5 · effort max"
---

# #550 Round 5（补测）：1024 账号消融/对照、Huashu Art Motion 完整片与适配器项目流、DNA→shot spec 自动导出（2026-12-31）

> 口径：沿用 [解耦实验设计](2026-12-31-decoupling-experiment-plan.md) 的规则与评分标准；前序记录为 [Round 1](2026-12-31-round1-decoupling-engine-report.md)、[Round 2](2026-12-31-round2-decoupling-report.md)、[Round 3](2026-12-31-round3-final.md)、[Round 4](2026-12-31-round4-retest-report.md)。本轮所有实测均为 2026-12-31 在本 worktree `feat/550-round2-material` 完成；未做的写 `NOT_RUN`，不推测、不伪造。所有成片/样片仍是**内部实验样本**：`production_ready: false`、`publish_authorized: false`、`human_review: NOT_RUN`。交付目录：`<OUTPUT_ROOT>/X-SuperPlay-ContentOps/2026-12-31/550-round5/`；过程文件：`<WORKTREE>/.scratch/spikes/round5/`（gitignored）。本轮没有需要新授权或新安装的项被跳过：只做 Round 4 列出、且不需要新授权/新安装剩余测试。

## 0. 本轮总览（逐项）

| # | 项目 | 方法一句话 | 结论 |
|---|---|---|---|
| A1 | 1024 同引擎版式消融 | 同一 1024 spec 只把读数面板移到媒体窗上方、媒体窗下移（Pillow 12.3.0 + FFmpeg 8.1.1） | **PASS** |
| A2 | 1024 同引擎节拍消融 | 同一 spec 去掉逐句冻结帧推进与逐句徽章/播放段切分（每相位一段、停在相位首帧） | **PASS**（`static_hold_limit` FAIL → 因果成立） |
| A3 | 1024 连续画布 vs 拼接式 | 31 张逐句独立卡片（标题=该句字幕，窗口/读数/字幕与证据不变）硬切拼接 vs 连续画布 | **PASS**（指标与连续版相当；差异在版式重置，不在活跃度） |
| A4 | 1024 跨引擎混合 | 同一 spec：HF 0.10.75 前 695 帧（0–23.17 s）+ Pillow 后 687 帧 | **PASS（有缝：接缝 MAD 9.23 vs 源内 4.19/4.11；纯渲染器差 6.5–7.1）** |
| A5 | 360px 随机顺序静音抽帧盲评 | 10 项随机排序（seed 202612315），8 个时间点/板，先记录后解盲 | **PASS（可行部分）** |
| B1 | Huashu Art Motion 1.2.0 完整片（官方流程） | 镜头表 17 镜 → `storyboard_lint` 绿灯 → 17 个 ≤8 s 参数化片段（y3 白板 15 镜 + t3 柱图 2 镜，同一 `ink` 主题）→ 硬切拼接 → 同一 FI 旁白 | **PARTIAL（不升级）** |
| B2 | Huashu 适配器项目流（正常入口） | 新建 `projects/e2e-huashu-art-motion-film`，`huashu_motion_adapter.py --preflight` → `--render` 逐镜 17 次 → 回执/登记/拼片 | **PASS**（17/17 EXECUTED；预检 READY） |
| B3 | Huashu 官方 `qa.py`（17 镜） | skill 自带 QA，逐镜 | **FAIL**（17/17 退出码 1：确定性 ✗、favicon 404 页面错误；跳变 0、框景 0） |
| B4 | Huashu 官方 `deliver.py` 门禁（整片） | skill 自带交付门禁 | **FAIL（红灯，不交付）**：快速运动帧占比 0.000 < 0.035；硬切 2 |
| B5 | Huashu 渲染确定性复核 | `huashu_render.py` 同一 spec 两次新渲 + 适配器成品 | **PASS**（三者 SHA-256 相同） |
| C1 | DNA → shot spec 自动导出/校验 | `shot_engine.style_from_account_dna / apply_account_dna / check_account_dna_style` + `scripts/shot_spec_dna.py` + 8 条测试 | **PASS**（实现 + 测试；CI 已登记） |
| C2 | 对 Round 3 规格复核 | `check` 两份 Round 3 spec | **PARTIAL**：FI spec 一致；1024 spec 只有 `palette.accent2` 不一致（手工 `#94A3B8` vs 导出 `#F1F5F9`） |
| C3 | DNA 导出 spec 实渲 | 去掉 DNA 字段的 1024 spec → `export` → Pillow 重渲 + 同一旁白 | **PASS**（1382 帧、PCM 不变、仅面板描边色变，帧 MAD ≤0.75） |
| D1 | `engine_render.py --compose` 的 BT.709 选项位置缺陷（本轮测试暴露） | `-vf setparams` 写在输出路径之后，ffmpeg 忽略尾部输出选项 → 无色彩标签的片段合成后仍无标签；移到输出路径之前并补回归测试 | **PASS（已修：tests/test_engine_registry.py 18/18）** |
| D | 仍 NOT_RUN | 见 §7 | — |

---

## 1. A：1024 账号的消融/对照

### 公共控制变量（A1–A4）

- 同一 1024 内容与旁白：Round 3 的 `1024/voice.wav`（SHA-256 前 16 `a1f49746259aafd7`）；同一 31 条 `caption_events`（文本与毫秒不变）；1080×1920 / 30 fps；同一调色板/字体规格/安全区；同一 `pillow-ffmpeg` 引擎（Pillow 12.3.0 + FFmpeg 8.1.1）；同一 `engine_render.py --compose` 合成。
- 同一证据绑定：`data.measurement` 与 `assets` 不变；所有冻结段仍按 `source_frame` 精确解码并通过 `validate_evidence`（渲染前校验）。
- 四条消融成片与 Round 3 1024 控制片：**1382 帧 / 46.067 s / H.264 yuv420p / BT.709 tv**；解码 PCM 同哈希 `fd40778c9263ef9f`；响度均为 −21.7 LUFS / −2.0 dBTP。
- 控制片：Round 3 `1024-pillow-audio.mp4`（`a2410ad55bfc8b96`，纯画面 `e2f5d8046b891107`）；spec 与交付副本同 SHA `995b97d3…`。
- 全部成片、spec、回执、联系表在交付目录 `550-round5/`；评测原始 JSON `550-round5-ablation-eval.json`、`550-round5-boundary-detail.json`。

### A1 同引擎版式消融（`1024-spec-layout.json`）

- **项目**：同一引擎换版式：读数面板从底部（`panel_pct [7,61,86,20]`）移到顶部（`[7,15.5,86,20]`）；播放窗 A `[7,18.6,68,19]`→`[7,38.5,68,19]`、B `[7,41,68,19]`→`[7,60.5,68,19]`；冻结/测量窗 `[7,20,75,35.5]`→`[7,38.5,75,35.5]`；其余（事件、时间、字幕、字体、旁白、证据）不变。徽章与面板、字幕带均不重叠（面板底 682 px、徽章顶 682 px、字幕带顶 1555 px、B 窗底 1527 px）。
- **证据**：1382 帧 / 46.066 s；PCM `fd40778c…`；5 fps 90×160 灰度 MAD：活跃 81/229 = **0.354**（控制 83/229 = 0.362）；最长近静止 **1.4 s**（起点 24.6 s，与控制相同）；平均 MAD 0.654（控制 0.655）；大跳切 0；`video_eval` **PARTIAL**（仅 `loudness_advisory`）。360px（board-08）：读数表在最上、A/B 双窗在下，无重叠无截断；阅读顺序变成先数字后画面。
- **结论**：**PASS（消融成立：更换版式不改变节拍挡位，最长近静止仍是 1.4 s ≤ 1024 上限 2.5 s）**。
- **剩余待办**：只试了一种版式变体；未覆盖 HF/Remotion 的版式对照。

### A2 同引擎节拍消融（`1024-spec-rhythm.json`）

- **项目**：同一引擎、同版式；去掉「逐句推进」：① 冻结相位（8.50–29.23 s 的 12+4 步冻结帧、38.23–41.77 s 的 4 步）各只留相位首帧（`source-a` 第 125 帧，切前）整段不动；② 播放相位不再按句切分与改徽章，每个相位每个资产一条连续播放窗（源片继续播放，但徽章只标该相位首句）。字幕、读数表、旁白与全部 caption 事件不变。
- **证据**：1382 帧 / 46.066 s；PCM `fd40778c…`；活跃 63/229 = **0.275**（控制 0.362）；最长近静止 **20.4 s**（起点 8.6 s；控制 1.4 s）；平均 MAD 0.451；大跳切 0；`video_eval` **FAIL**：`static_hold_limit` **FAIL**（20.4 s > 2.5 s）+ `active_frame_ratio` PARTIAL + `loudness_advisory` PARTIAL。360px（board-05）：冻结段多个抽样都是同一帧「A 切构图 · 切前 · 第 125 帧」，播放段徽章只剩首句文字。
- **结论**：**PASS（因果成立：1024 的 `static_hold_limit` PASS 来自逐句冻结帧推进 + 按句切分改标签的播放窗，不是引擎或版式差异）**；与 Round 4 FI C2（去掉每句状态线+时钟 → 5.8 s FAIL）同型。
- **剩余待办**：未把「冻结步进」与「播放窗按句切分」拆成两个独立因子；未跨引擎重复。

### A3 连续画布 vs 拼接式（`card-00..30.json` → `1024-stitched-audio.mp4`）

- **项目**：同一引擎、同一旁白、同一字幕语义、同一画幅/调色板/证据绑定；拼接式 = 31 张逐句独立卡片：每句一张 spec（帧边界取 `timeline` 句首，合计 1382 帧），标题 = 该句字幕文字（去掉句末标点），保留同一读数表、同一媒体窗切片（冻结段按卡片边界裁切、播放段保留连续源帧号）、同一字幕；逐卡 Pillow 实渲后 `ffmpeg concat -c copy` 硬切拼接。连续画布 = Round 3 1024 控制片。
- **证据**：1382 帧 / 46.067 s；PCM `fd40778c…`；活跃 95/229 = **0.415**（控制 0.362）；最长近静止 **1.4 s**（起点 26.2 s；控制 1.4 s@24.6）；平均 MAD 0.715（控制 0.655）；大跳切 0；`video_eval` **PARTIAL**（仅 `loudness_advisory`）。360px（board-03）：每格大标题=该句字幕、与底部字幕重复；窗口/读数/字幕可读，无截断重叠；标题每句重置。
- **结论**：**PASS（正式对照完成）**：在 1024 这种**每句都有媒体窗推进**的题材上，逐句卡片拼接的活跃度（0.415）反而略高于连续画布（0.362）、最长近静止相同（1.4 s）——因为每张卡片的标题切换本身就是一次画面变化；连续画布的代价在这里是固定标题不随句变化。度量指标**不能**区分二者；可见差异是「标题每句重置、与字幕重复」的翻页感（与 Round 4 FI 结论的差别来自题材：FI 有持续 stage 对象与时钟，1024 没有）。H4 在 1024 题材上**未被指标支持**，需要人类观感判断（见 §7）。
- **剩余待办**：未复现旧版 5 镜拼接模板；未做带声整片盲评与具名评审。

### A4 跨引擎混合（`1024-hybrid-audio.mp4`）

- **项目**：同一 spec 的跨引擎混合：前 695 帧（0–23.167 s，第 17 句「先看第一个切点。」开始处，也是相位 2→3 的边界）来自 Round 3 `hyperframes 0.10.75` 纯画面，后 687 帧来自 `pillow-ffmpeg` 纯画面；重编码同参数（libx264 crf16 + BT.709）后 concat，合成同一 `voice.wav`。
- **证据**：1382 帧 / 46.067 s；PCM `fd40778c…`；活跃 98/229 = **0.428**；最长近静止 1.4 s@24.6；平均 MAD 0.741；`video_eval` **PARTIAL**（仅 `loudness_advisory`）。边界（帧 695）：混合 694→695 **MAD 9.225**，HF 自身 4.187，Pillow 自身 4.109；混合第 695 帧与 Pillow 第 695 帧 MAD 0.082、第 694 帧与 HF 第 694 帧 0.072（帧内容与源一致）。同一帧 HF 与 Pillow 的渲染差（270×480 灰度）：694→6.547、695→7.015、309→7.124、310→7.124。另做的「冻结步内」混合（帧 310，源画面在同一冻结步内，无内容变化）：混合 309→310 **7.131**，HF 0.004、Pillow 0.001 → 纯渲染器接缝 7.1。360px（board-02）：8 个抽帧点上与源成片一致；接缝不在抽帧点上。
- **结论**：**PASS（有缝）**：跨引擎混合内容连续、无缺帧；接缝 MAD 9.2（cue 边界）与 7.1（纯渲染器差）都低于大跳切阈值 10，但 1024 题材的渲染器差（6.5–7.1）比 FI（Round 4：7.145 混合、内部 0.002–0.004）更大，因为这里混合面多了固定的冻结窗与读数表。生产使用需跨引擎字重/颜色校准或把接缝放到叙事切点。
- **剩余待办**：未做三引擎串联（HF→Remotion→Pillow）与校准表。

### A5 360px 随机顺序静音抽帧盲评

- **项目**：10 个条目（Round 3 1024 三引擎、Round 5 四条消融/对照、Huashu 整片、Round 3 FI 两条控制）用 `random.Random(202612315)` 打乱；每条在 8 个等距时间点各抽一张 360px 宽帧，排 4×2 板 `board-01..10.jpg`；先逐板记录，再读 `blind-mapping.json` 解盲。审阅为 Claude 视觉检查（非具名人类审片；静音、抽帧、非连续播放）。
- **证据**（记录见交付 `blind/blind-observations.md`）：解盲表 board-01…10 = fi-hf、1024-hybrid、1024-stitched、huashu-film、1024-abl-rhythm、1024-r3-hf、1024-r3-pillow、1024-abl-layout、1024-r3-remotion、fi-pillow。要点：1024 三引擎在 360px 抽帧下无法区分（Pillow 字重略轻、HF/Remotion 更粗）；版式消融可读无重叠；节拍消融只表现为冻结帧重复；拼接卡片的可见差异是「标题=该句字幕、与底部字幕重复」；Huashu 整片（board-04）文字可读但信息稀疏（每镜一个图标 + 一行标签，50–70% 留白）、画笔在个别帧压住文字末尾、没有字幕。
- **结论**：**PASS（可行部分完成；AI 视觉检查不等于具名人类盲评）**。
- **剩余待办**：具名人类在 360px 连续播放下的静音/带声盲评；真机抖音 UI 安全区实测。


### D1 `engine_render.py --compose`：BT.709 `setparams` 放在输出路径之后（本轮新发现，已修）

- **项目**：Huashu 纯画面没有色彩 VUI，合成后发现成片 `ffprobe` 颜色字段仍为 `[null,null,null,null]`。
- **方法**：检查 `scripts/engine_render.py::compose_ffmpeg`：`-vf setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv`（以及 `-filter_complex` 字幕分支）被追加在输出文件路径**之后**；用最小 ffmpeg 实验确认 ffmpeg 会忽略尾部输出选项（`-vf` 在输出路径后：无标签；在输出路径前：`tv/bt709/bt709/bt709`）。把滤镜选项移到输出路径之前。
- **证据**：`tests/test_engine_registry.py` 新增 `test_compose_writes_bt709_tags_even_when_the_clip_carries_none`（lavfi 生成无标签片段 → `--compose` → 断言成片四元组 `bt709/bt709/bt709/tv`）；`python tests/test_engine_registry.py` → 18/18 通过。修好后重做 Huashu 成片：`bt709/bt709/bt709/tv`，SHA 前 16 `9efff07234319a7d`，其余指标不变（78.2%、1.6 s、PCM `88f5b33a…`）。
- **影响范围**：Round 3/4 的合成片教材来自 shot-spec 适配器（纯画面自带 BT.709），所以此前未暴露；任何「片段本身无色彩标签」的来源（Huashu、外部素材）在修复前合成都会得到无标签成片。
- **结论**：**PASS（已修 + 回归测试）**。
- **剩余待办**：未重做 Round 3/4/5-A 的既有合成片（它们本就有 BT.709 标签）；已合成片不重跑。


---

## 2. 调研先行（Huashu Art Motion 测试前）

- 本机安装与文档：共享 skill store `huashu-art-motion` 1.2.0（`SKILL.md`、`CHANGELOG.md`、`LOCAL-PATCH.md`、`references/`、`scripts/`）；上游最新 1.3.2（2026-12-11，v1.3.1 修 favicon 404 退出），本机仍 1.2.0，未升级（升级需用户授权）。
- 官方流程（`SKILL.md` 轨道档）：① 镜头表（画风/色板/角色三行 + 逐镜表）→ ② `storyboard_lint.py`（有口播稿带 `--script`）→ ③ 参数化片段逐镜渲染（`render.py --spec`，单片段 ≤8 s；全片最多 2 种片段语法、同一 theme）→ ④ 硬切拼接（`ffmpeg concat -r 30 -c:v libx264 -crf 16 -pix_fmt yuv420p -an`）+ 口播混音 → ⑤ `qa.py --spec` 逐镜 → ⑥ `deliver.py`（先跑 `film_gate.py`：快速运动帧占比 <0.035 红灯、中段 ≥0.3 s 空画面红灯、蓝紫底 ≥0.30 红灯）。
- 语法卡与样例：`references/09-视频动画语法.md` 选型表、`动画语法/y3_whiteboard.md`、`动画语法/t3_finance_chart.md`、`镜头表模板.md`、`色板.md`、`clip_schema.json`、`examples/*.json`、`clips/y3_whiteboard.js`/`t3_finance_chart.js`（cue 种类与图标表）。
- 复测发现的官方规则冲突：`storyboard_lint.py` 的蓝紫规则（色相 225–300°、饱和度 ≥0.30）会把账号 DNA `motion_profile.palette` 的底色 `#0F1117` 判为蓝紫（实测 hue 225.0、sat 0.35）→ 报告红字；本轮因此改用官方 `ink` 深墨板（`#121417/#1E2226/#F2EFE8/#A39E93/#F2B33D/#5FB3A1`），未写 `--allow-blue-purple`（题材不是蓝紫）。这使 Huashu 片的调色板与 shot-spec 片（DNA 调色板）不同，是 B 对比的一个已知混淆项。
- 本轮未重新联网查上游（Round 4 同日已查并把 1.3.2 的变更记在 `.scratch/spikes/round4/research/engine-research-notes.md`）；本轮只读本地安装的官方文档与脚本。

---

## 3. B：Huashu Art Motion 1.2.0 完整片与适配器项目流

### B1 官方流程：镜头表 → lint → 片段

- **项目**：把未来智能 FIFO 题材（Round 3 FI 的 36 句旁白，51.567 s / 1547 帧）按官方轨道档做成完整片。
- **方法/证据**：
  - 镜头表 `projects/e2e-huashu-art-motion-film/storyboard.md`：17 镜，切点取 FI 旁白时间线的句界（帧 0/127/217/303/369/438/502/596/674/765/863/954/1041/1126/1218/1310/1397/1547），每镜 2.1–5.0 s（全部 ≤8 s；无一镜进入 6–8 s 档）；画风/色板/角色三行齐全；文字主导 0 镜。
  - `storyboard_lint.py 镜头表.md --script 文稿.txt` → **绿灯**（`整表：17 镜，51.567 秒，文字主导 0 镜`，退出码 0）。
  - 17 个参数化片段 `motion/huashu/shot-01..17.json`：y3_whiteboard 15 镜（draw 图标 + 箭头 / point / highlight）、t3_finance_chart 2 镜（第 11、12 镜：柱子 实验 A=3 秒、实验 B=5 秒，`source` 行写「来源：本地 replay_fifo.py 模型 · 自制对照，非线上实测」，`highlight` 5 秒/比实验 A 多 2 秒，第 12 镜一个大数字「到达都在 1 秒」）；同一 `theme`（官方 ink）与 `safe.bottom 380`。`clip_lint.py` 17/17 通过（`✅ spec 没有发现问题`）。
  - 镜头表与片段一一对应；第 11–12 镜的数据来自 `projects/e2e-fi-fifo-evidence/sources/replay.json`（`[{"arrival":1,"start":4,"wait":3},{"arrival":1,"start":6,"wait":5}]`）。

### B2 适配器项目流（正常入口）

- **项目**：新建 TEST_ONLY 项目 `projects/e2e-huashu-art-motion-film/`（`project.yaml`、`script/script.json` 17 个 placement P-01..P-17、`script/claims.json` C-01..C-17（artifacts=`fifo-replay`，`claim_basis` 标 `local_model_self_check_visual_support; TEST_ONLY`）、`script/assets.json`、`sources/source-refs.json`、`sources/assets.json`、`motion/huashu/shot-*.json`）。
- **方法**：`python scripts/huashu_motion_adapter.py projects/e2e-huashu-art-motion-film --preflight --json`（写 `receipts/huashu-motion-preflight.json`，并落到 `.scratch/spikes/round5/huashu/preflight.json`）；再逐个 `--render --mode AUTO --spec motion/huashu/shot-NN.json --placement-id P-NN --asset-id huashu-P-NN --json`。
- **证据**：
  - preflight：`state READY`、`problems []`、`account_id x-superplay-future-intelligence`、`skill_route.verdict RESOLVABLE`、runtime `huashu-art-motion 1.2.0`（`skill_md_sha256 865b63a6…`、`renderer_sha256 1cc29a3f…`、wrapper `scripts/huashu_render.py`）。
  - 17 次 `--render` 全部 `EXECUTED`（每镜 6.5–12.7 s）；每次写 `receipts/huashu-huashu-P-NN.json` 与 sidecar，登记 `sources/assets.json`/`script/assets.json`/`work/m45/huashu-media-manifest.json`；回执 `skill_version 1.2.0`、`generated true`、`evidence_capable false`、`evidence_use VISUAL_SUPPORT`、`technical_qc.approved true`、`human_review PENDING_FOUNDER_REVIEW`、`production_ready false`、`publish_authorized false`。
  - 第一次全量渲染时 P-04 失败一次：`RENDER_FAILED: exit=1 … [page] Failed to load resource: net::ERR_NO_BUFFER_SPACE … CLIP BOOT FAILED NetworkError`；立即重试同一镜成功（`EXECUTED`，7.2 s）。把 17 个 spec 归一化为 LF 后重新走完 17 镜，17/17 `EXECUTED`，产物 SHA-256 与第一次逐镜一致（如 P-01 `fd5972e9…`）。
  - 片段帧数合计 = 127+90+86+66+69+64+94+78+91+98+91+87+85+92+92+87+150 = **1547**，与 FI 时间线一致。

### B3 整片拼接与指标（对比同题材 FI 连续画布）

- **方法**：按官方硬切命令 `ffmpeg -f concat -safe 0 -i clips.txt -r 30 -c:v libx264 -crf 16 -pix_fmt yuv420p -an` 拼成 `huashu-fifo-film.mp4`（1547 帧 / 51.567 s，SHA 前 16 `c2dc11fda1b459d9`）；再用仓库实验合成器 `engine_render.py --compose` 合成同一 FI 旁白（`voice.wav` SHA 前 16 `0b6ae8bdcbe0e628`）→ `huashu-fifo-film-audio.mp4`（第一次合成为 `90b601e2f59aa3d2`；修好 D1 的合成选项位置问题后重做为 `9efff07234319a7d`，下述数字为修正后的版本）。评测口径同 Round 3（5 fps / 90×160 灰度 MAD；`video_eval` rubric 1.0.0；account `x-superplay-future-intelligence`）。
- **证据**：

| 成片 | 帧数/时长 | 活跃帧 | 最长近静止（起点） | 平均 MAD | 大跳切 | 响度 | `video_eval` |
|---|---|---:|---:|---:|---:|---|---|
| **Huashu 整片（17 镜拼接 + 旁白）** | 1547 / 51.567 s | **201/257 = 78.2%** | **1.6 s（33.0 s）** | 1.219 | 2 | −21.1 LUFS / −1.9 dBTP | **PARTIAL**（仅 `loudness_advisory`） |
| FI 连续画布 · Pillow（Round 3） | 1547 / 51.567 s | 79/257 = 30.7% | 1.0 s（0.0） | 0.348 | 0 | −21.1 / −1.9 | PARTIAL |
| FI 连续画布 · HyperFrames（Round 3） | 1547 / 51.567 s | 129/257 = 50.2% | 1.0 s（0.0） | 0.456 | 0 | −21.1 / −1.9 | PARTIAL |
| FI 连续画布 · Remotion（Round 3） | 1547 / 51.567 s | 130/257 = 50.6% | 1.0 s（0.0） | 0.444 | 0 | −21.1 / −1.9 | PARTIAL |

  - 规格：1547 帧 / 51.567 s / H.264 yuv420p / 1080×1920 / 30 fps；AAC 48 kHz 单声道；解码 PCM 与 FI 控制片同哈希 `88f5b33a5fb313e1`。颜色标签：Huashu 纯画面 `ffprobe` 颜色字段为 `[null,null,null,null]`（同 Round 4）；第一次用 `engine_render.py --compose` 合成后仍为 null（暴露 D1 缺陷，`video_eval` 的 `color_metadata` 以 `BT709_METADATA_INCOMPLETE` 记 PASS 而非 FAIL）；修好 D1 后重做合成，成片为 `bt709/bt709/bt709/tv`。
  - `video_eval` 明细：`full_decode / audio_present / duration_range / static_hold_limit / active_frame_ratio / uniform_mechanical_pauses / audio_loudness / color_metadata / fps_target / canvas_target` 全 **PASS**，仅 `loudness_advisory` **PARTIAL**。
  - 17 个硬切点的帧差（270×480 灰度 MAD，前一帧→边界帧）：白板镜之间 1.78–4.81；第 11→12 镜（t3→t3）**16.21**（帧 954）；第 12→13 镜（t3→y3 白板）**13.13**（帧 1041）→ 对应 `big_changes` 2；镜内相邻帧 MAD 多在 0.00–0.73。
  - **对比要点**：Huashu 整片的 5 fps 活跃度（78.2%）和平均 MAD（1.219）高于三条 FI 连续画布（30.7–50.6%，0.348–0.456），最长近静止 1.6 s 也低于 FI DNA 上限 2.0 s——因为白板在每镜内持续描线。但：① 无烧录字幕（FI 有 47 px 字幕带；Huashu 片段自带少量书画标签）；② 调色板为官方 ink（琥珀强调）而非 DNA 调色板（青强调）；③ 每镜一个图标 + 一行标签，360px 下信息密度低（见 §3.5）；④ 有 17 次硬切（2 次大跳切），FI 连续画布 0 次。
- **结论**：整片能拼出来、能通过仓库的 `video_eval` 硬检，但见 B4 的官方门禁结论。

### B4 官方 `qa.py` 与 `deliver.py`

- **`qa.py`（逐镜，17 镜）**：全部 **退出码 1**。每镜都有 `page_errors: ["console.error: Failed to load resource: the server responded with a status of 404 (File not found)"]`（即 1.2.0 已知的 favicon 404，上游 v1.3.1 修复；仓库的 `huashu_render.py` 包装只修 `render.py`，`qa.py` 没有这层包装）；`确定性 ✗`（`det_maxdiff` 2–50，17/17）；`运动 0.21–0.96%`；`静止帧对 0.0–66.3%`（最高的是两镜 t3 柱图：第 11 镜 66.3%、第 12 镜 50.6%）；`跳变 0`、`镜头事件 0`、`框景 0`。运行方式：系统 Python 的 Playwright 包没有自带 Chromium（`D:/DevCaches/ms-playwright` 也不存在），用 scratch 里的 `qa_wrapper.py` 给 `p.chromium.launch` 加了与 skill 自身 `render.py` 相同的 `channel: chrome/msedge` 回退（不改共享 skill 安装）。
- **确定性复核**：`scripts/huashu_render.py` 对 `shot-01.json` 两次新渲 + 适配器成品，三者 SHA-256 相同（`fd5972e98caed446…`）→ **渲染器输出是字节确定的**；`qa.py` 的「确定性 ✗」是其冷帧抓取（页面就绪后立刻抓末帧）造成的差异，不是渲染随机性（未逐帧定位冷帧差异来源，标为观察）。
- **`deliver.py`（整片）**：在合成后的整片上运行（`--root projects/e2e-huashu-art-motion-film --out <scratch>/deliver`）→ **退出码 2、红灯、不交付**：`快速运动帧占比：0.000`（< 0.035 红灯；「整片没有一次镜头内的快速动作，读起来像翻页。68% 的帧只是在缓慢漂移；画面变化主要靠转场（硬切 2、淡化 0）」）；其余报告项：中段空画面 0.000 s（绿）、蓝紫底 0.000（绿）、最长连续静止 1.500 s、死背景 0.726、慢漂帧 0.679、静止帧 0.235、视觉事件密度 0.390 次/10 秒、最长无事件间隔 31.750 s、最大主体块占画面 0.064、浅色空底 0.000。未复制成片、未写交付说明。原文见交付 `huashu/550-round5-huashu-deliver-gate.txt`（对修正后的成片 `9efff072…` 重跑，结论相同；重跑前有两次瞬时 ffprobe 退出码 0xC000013A，第三次成功）。
- **说明**：`deliver.py`/`film_gate.py` 的阈值是在 1–2 分钟的成片上标定的（skill 文档），但本次是在完整的 51.6 s 成片上跑的，符合其用法；红灯是因为白板笔画的逐帧变化面积小（不是「快速运动帧」）且无镜头内快速运镜（15 个 y3 镜没有 camera 动作；`qa.py` 镜头事件 0）。把镜头表里的「缓推/横移/拉远」写进表，不等于片段真的做了相机运动——y3 参数化片段本身没有相机参数（`specData: camera`，但本轮未设），这是本片与镜头表不一致的地方，应如实记为**镜头表声明与片段实际不一致**。

### B5 360px（见 §1 A5 board-04）

- 白板镜：图标 + 手写标签可读但小，主体集中在右上/中上，**50–70% 画面为深色空白**；画笔在个别帧压住文字末尾（「它现在等五…」）；无字幕；第 11 镜 t3 柱图一帧只见实验 A 的柱（入场中）。与 FI 连续画布（board-01/10：标题 + 舞台 + 读数表 + 结论行 + 字幕，满屏）相比，同一句话的画面承载量明显更少。

### B6 结论：PARTIAL → 能否升级

- **结论：维持 PARTIAL，不升级。** 本轮把 Round 4 缺的「完整片 + 适配器项目流」补完了（17 镜 ≤8 s、官方 lint 绿灯、适配器预检 READY 与 17/17 EXECUTED、整片 1547 帧、`video_eval` 硬项全 PASS、活跃度 78.2%、最长近静止 1.6 s），但四道官方门禁/限制仍不满足：`deliver.py` **红灯**、`qa.py` 17/17 退出码 1（确定性 ✗ + favicon 404）、无字幕、360px 信息密度低；另有 2 次大跳切与调色板偏离 DNA。
- **不升级到 1.3.x**（需用户授权）；若授权升级到 1.3.1+，favicon 404 应消失（上游修复），但 `deliver.py` 的快速运动帧门禁（需要镜头内快速动作/真实素材运动）仍需重设镜头设计（例如改用带 CAM 运动的语法、或接入真实录屏）。
- **剩余待办**：用镜头表里的镜头动作真正驱动片段（y3 `camera` 或换语法）；字幕（ASS/SRT）路径；把 favicon 修复纳入 `qa.py`（需要 ADR/上游升级决策）；提交需求给用户决定是否升级 1.3.x。

---

## 4. C：DNA → shot spec 自动导出

- **项目**：把 `config/accounts/*.json`（`contentops.account-dna/v2`）的 `visual.caption_style`（`size_px`、`safe_zone.margin_v_px`、`side_margin_ratio`）与 `visual.motion.motion_profile.palette` 自动导出到 shot spec，替代 Round 3 的手工对齐。
- **实现**（已提交）：
  - `src/contentops/media/shot_engine.py`：`style_from_account_dna(dna, height=1920)`（返回 `palette`、`safe_area{bottom_pct,left_pct,right_pct}`、`typography{caption_px}`、逐字段 `provenance` 与一致性提示）、`apply_account_dna(spec, dna, account=…)`（写回 raw spec，保留 DNA 不管的字段，附 `dna` 溯源块：`schema contentops.dna-style/v1`、account、provenance）、`check_account_dna_style(spec, dna)`（逐字段比对，返回 `mismatches`）。
  - 映射：`palette.bg/surface/ink/sub/accent` ← `motion_profile.palette` 同名键；`palette.accent2` ← DNA `ink`（理由：spec 的 accent2 用在 `surface` 上的面板描边与次柱，DNA 的 accent2 `#1E293B` 是底色附近的暗色，在 `surface #161B26` 上看不见；不发明新颜色）；`safe_area.bottom_pct = margin_v_px / height × 100`（120/1920 = 6.25）；`left/right_pct = side_margin_ratio × 100`（7.0）；`typography.caption_px = size_px`（47）。**不导出**：`safe_area.top_pct`（DNA 无此字段）、`layout.caption_top_pct`（字幕带高度是版式选择）、其它字号。
  - `scripts/shot_spec_dna.py`：`export --account <slug> --spec <in> [--out <out>]`、`check --account <slug> --spec <spec>`（一致退出 0，不一致退出 1 并列出字段）。只读 DNA 与输入，只写 `--out`。
  - `tests/test_shot_spec_dna.py`（8 条，standalone；已登记到 `config/ci/test-suites.json`）：两个视频账号的导出值、画布高度换算、apply 只写 DNA 字段且不改输入、check 对 7 种篡改字段逐一报错、无 DNA 字段的 spec 报默认值不一致、非视频/缺字段/越界 DNA 被拒、CLI export→check 往返与未知账号退出 1。
- **证据**：
  - `python tests/test_shot_spec_dna.py` → `Ran 8 tests … OK`。
  - 对 Round 3 真实 spec 复核：`check --account x-superplay-future-intelligence --spec .scratch/spikes/round3/fi/shot-spec-fi-film.json` → **OK**（0 不一致）；`check --account x-superplay-1024 --spec …/1024/shot-spec-1024-film.json` → **DNA_STYLE_MISMATCH**，唯一不一致 `palette.accent2: spec '#94A3B8' != DNA '#F1F5F9'`（Round 3 两份 spec 的 accent2 一个用 ink、一个用 sub，均非 DNA 值）。
  - 实渲对照：取 1024 Round 3 spec，删去 `palette`、`safe_area` 仅留 `top_pct`、`typography` 删 `caption_px`（`raw-1024-spec.json`）→ `export` 得 `styled-1024-spec.json`（`check` 退出 0）→ Pillow 12.3.0 重渲 1382 帧 + 同一旁白：`video_eval` **PARTIAL**（仅 `loudness_advisory`）、PCM `fd40778c9263ef9f` 与控制片相同、活跃 83/229 = 0.362、最长近静止 1.4 s@24.6、平均 MAD 0.657（控制 0.655）；与控制片逐帧 MAD（270×480 灰度）t=1/5/10/20/30/44 s 为 0.729/0.749/0.654/0.594/0.540/0.448（唯一差异是面板描边由 `#94A3B8` 变为 `#F1F5F9`）。与 Round 3 控制的字段差异只有两项：`dna` 溯源块 + `palette.accent2`。
- **结论**：**PASS**（自动导出已实现、有测试、有实渲证据；DNA 能决定的字段不再手抄）。
- **剩余待办**：① Round 3 的构建脚本是 scratch 过程文件，未改写为调用导出器（下次从 spec 模板构建时改用 `shot_spec_dna.py export`）；② `layout.caption_top_pct` / `safe_area.top_pct` 仍由版式决定，如要 DNA 管需在 DNA 里加字段；③ 若用户接受把 accent2 统一为 DNA `ink`，1024 的后续重渲会得到极小的描边色变化（本报告的量）。

---

## 5. 交付清单（`<OUTPUT_ROOT>/X-SuperPlay-ContentOps/2026-12-31/550-round5/`）

- **1024 消融/对照**（均 1382 帧 / 46.067 s / 1080×1920 / 30 fps / H.264 yuv420p / BT.709 tv / AAC 48 kHz 单声道，PCM `fd40778c…`）：`1024-layout-audio.mp4`、`1024-rhythm-audio.mp4`、`1024-stitched-audio.mp4`、`1024-hybrid-audio.mp4`；纯画面 `1024-layout.mp4`、`1024-rhythm.mp4`、`1024-stitched.mp4`、`1024-hybrid.mp4`；合成回执 `*-audio.receipt.json`；渲染回执 `1024-layout.receipt.json`、`1024-rhythm.receipt.json`（`1024-stitched.mp4` 为 ffmpeg concat、`1024-hybrid.mp4` 为 ffmpeg 拼接产物，无适配器渲染回执）；联系表 `*-contact.jpg`；spec `specs/`（`1024-spec-layout.json`、`1024-spec-rhythm.json`、`card-00..30.json`、`specs-manifest.json`）；`550-round5-ablation-eval.json`、`550-round5-boundary-detail.json`、`550-round5-render-log.json`。
- **Huashu Art Motion**：`huashu/huashu-fifo-film.mp4`（纯画面）、`huashu/huashu-fifo-film-audio.mp4`（成片）与回执、`huashu/huashu-fifo-film-contact.jpg`、`huashu/550-round5-huashu-eval.json`、`huashu/550-round5-huashu-shots-manifest.json`、`huashu/550-round5-huashu-preflight.json`、`huashu/550-round5-huashu-adapter-render-log.json`、`huashu/550-round5-huashu-deliver-gate.txt`、`huashu/550-round5-huashu-qa-summary.json`、`huashu/qa/shot-NN-qa.md`（17 份）、`huashu/specs/shot-01..17.json`、`huashu/storyboard.md`、`huashu/script.txt`。
- **DNA 导出**：`dna/raw-1024-spec.json`、`dna/styled-1024-spec.json`、`dna/550-round5-dna-export-result.json`、`dna/550-round5-dna-demo.json`、`dna/dna-1024.mp4`（纯画面）与 `dna-1024-audio.mp4`。
- **360px 盲评**：`blind/board-01..10.jpg`、`blind/blind-mapping.json`（seed 与每板时间点）、`blind/550-round5-blind-observations.md`。
- **证据与报告**：`550-round5-manifest.json`（全部交付文件 SHA-256/字节）、`550-round5-retest-report.md`（本报告副本）。

## 6. 复跑命令索引（从仓库根目录）

```bash
# A：1024 消融（spec → Pillow 实渲 → 拼接/混合/合成/评测）
python .scratch/spikes/round5/ablation/build_specs.py
python .scratch/spikes/round5/ablation/render_ablation.py
python .scratch/spikes/round5/ablation/finish_ablation.py
python .scratch/spikes/round5/ablation/boundary_detail.py
python .scratch/spikes/round5/make_blind.py

# B：Huashu 整片（官方 lint → 适配器预检/渲染 → 拼接合成 → 评测 → 官方 qa/deliver）
python "<SHARED_SKILL_STORE>/huashu-art-motion/scripts/storyboard_lint.py" projects/e2e-huashu-art-motion-film/storyboard.md --script projects/e2e-huashu-art-motion-film/script.txt
python scripts/huashu_motion_adapter.py projects/e2e-huashu-art-motion-film --preflight --json
python .scratch/spikes/round5/huashu/run_adapter_all.py          # 17 次 adapter --render
python .scratch/spikes/round5/huashu/assemble.py                 # concat + engine_render --compose
python .scratch/spikes/round5/huashu/evaluate_huashu.py
python .scratch/spikes/round5/huashu/run_qa.py                   # 官方 qa.py（经 qa_wrapper.py 的浏览器回退）
python .scratch/spikes/round5/huashu/summarize_qa.py

# C：DNA 导出与测试
python tests/test_shot_spec_dna.py
python scripts/shot_spec_dna.py check  --account x-superplay-future-intelligence --spec .scratch/spikes/round3/fi/shot-spec-fi-film.json
python scripts/shot_spec_dna.py check  --account x-superplay-1024 --spec .scratch/spikes/round3/1024/shot-spec-1024-film.json
python scripts/shot_spec_dna.py export --account x-superplay-1024 --spec .scratch/spikes/round5/dna/raw-1024-spec.json --out .scratch/spikes/round5/dna/styled-1024-spec.json
python .scratch/spikes/round5/dna/demo_render.py
```

## 7. NOT_RUN 与需要用户授予的权限/资源

**本轮补齐后仍 NOT_RUN（均需要用户授权/资源，不是本轮遗漏）：**

| 项 | 原因 | 需要的授权/资源 |
|---|---|---|
| Huashu Art Motion 升级到 1.3.x（含 favicon 修复） | 用户授权项；本机仍 1.2.0 | 用户批准升级共享 skill store（或 git pull） |
| Manim 0.22.1 实渲 | 缺隔离 venv | 用户批准建 venv 并安装 `manim==0.22.1` |
| Motion Canvas 3.17.2 实渲 | 上游无 headless CLI | — （退役建议维持） |
| Huashu Motion 0.3.1 实渲 | 需手写 film + 手动授权 | 用户授权 |
| Easel v0.3.0 作为生产合成器 | 本 worktree 无 `.runtime/easel-v030`；ADR-023 未拍板 | 用户按 ADR-023 批准并安装/固定运行时 |
| HyperFrames 生产导入锁 0.8.222 → 0.10.x | 锁/基线需一起对齐 | 用户授权改锁与批准记录 |
| 1024 真实授权录屏 + `capture-plan`/`claims`/`qc_video` 正式链 | 无授权录屏；DNA `real_source_ratio_min_70` 未达标 | 用户授权录屏范围与工具界面 |
| H1 基准片（用户认可的「定时 Codex 成片」） | 找不到文件/SHA/出处 | 用户指认文件、SHA 或出处 |
| 具名人类 human review（含带声主观听审、360px 连续播放盲评） | 本会话无听觉输入、无署名审片人 | 具名审片人；如需带声需换真人/授权声轨 |
| T5 词级高亮（`<hl>`） | 待用户拍板 | 用户决策 |
| 真机安全区/封面/发布 | 不授权自动做 | 用户另行安排 |

**本轮新暴露、需用户决定的事项：**
1. Huashu 官方 `storyboard_lint` 的蓝紫规则会拒绝账号 DNA 底色 `#0F1117`（hue 225.0）——是否接受 Huashu 片改用官方 `ink` 板，或改 DNA 底色/加 `--allow-blue-purple` 理由。
2. Huashu 整片 `deliver.py` 红灯（快速运动帧占比 0）：是否值得为 Huashu 重设镜头（带相机运动/真实录屏）再评，或按「暂停待补测」收尾。
3. Round 3 的 1024 spec 与 DNA 导出在 `palette.accent2` 上不一致（`#94A3B8` vs `#F1F5F9`）：是否接受导出值为准。
4. 1024「连续画布 vs 逐句卡片」在指标上打平（0.362 vs 0.415）：H4 的取舍要由人的观感决定（「标题每句重置+与字幕重复」的翻页感 vs 固定标题不随句变化）。

## 8. 本轮运行的门禁/测试

- `python tests/test_shot_spec_dna.py` → 8 tests OK。
- `python tests/test_engine_registry.py` → 18/18 通过（含新增的 compose BT.709 回归测试）。
- 本轮新代码改动：`src/contentops/media/shot_engine.py`（新增账户 DNA 样式导出/校验三个函数）、`scripts/shot_spec_dna.py`（新）、`tests/test_shot_spec_dna.py`（新）、`config/ci/test-suites.json`（登记新套件，213 条）、`scripts/engine_render.py`（compose 的 BT.709 选项位置修正）、`tests/test_engine_registry.py`（新增 compose 色彩标签回归测试）。
- 新增 TEST_ONLY 项目 `projects/e2e-huashu-art-motion-film/`：`project.yaml`、`storyboard.md`、`script.txt`、`script/{script,claims,assets}.json`、`sources/{source-refs,assets}.json`、`motion/huashu/shot-01..17.json`、`receipts/huashu-motion-preflight.json`、`receipts/huashu-huashu-P-01..17.json`（`assets/generated/` 与 `work/` 按 `.gitignore` 不入库）。
- `python scripts/dev_check.py` / CI 结果见提交信息与 PR #559 最新检查（本报告提交后由 GitHub 复跑）。
- 边界：未合并 main、未自动批准 human review、未发布、未调用付费 provider、未改 `.runtime/easel/` 与 `Easel/`、未升级任何版本锁、未提交本机私有文件或绝对宿主路径（交付在本机 `D:/AI-Outputs`，报告只用占位符与正斜杠）。

## 9. 再触发复核（Round 5 提示词在 head `bdba92db` 复跑，2027-01-01）

- **触发情况**：Orca 自动化于 2027-01-01 00:03 再次以「Round 5 · 继续补测（不需要新授权的项）」触发本分支。此时分支已完成 Round 5（`4f592daa`，2026-12-31 10:37）并推进到 Round 15 收尾（`bdba92db`，Draft PR #559）；Round 5 的报告、交付目录与代码均已在库。**本次未重做任何渲染/消融，也未新增测试项**，只对 Round 5 交付做当前 head 的只读复核并把证据记在这里（同一时段还有多个历史轮次提示词被 Orca 同时复跑，本会话没有改动其它轮次文件、没有新增代码/测试/渲染产物）。
- **复核结果（2027-01-01，本机 Windows / Python 3.13）**：

| 复核项 | 结果 |
|---|---|
| `git merge-base --is-ancestor 4f592daa HEAD` | 真：Round 5 提交在分支历史中（其后为 Round 6–15） |
| 报告与交付副本 SHA-256 | `research/animation/2026-12-31-round5-retest-report.md` 与交付目录 `550-round5/550-round5-retest-report.md` 相同（`71aa1965debfaa2b…`） |
| 交付清单 `550-round5-manifest.json` | 125 个文件逐个校验 SHA-256：125 一致、0 不一致、0 缺失；标志 `production_ready: false`、`publish_authorized: false`、`human_review: NOT_RUN` |
| `python tests/test_shot_spec_dna.py` | `Ran 8 tests … OK`（登记于 `config/ci/test-suites.json`） |
| `550-round5-ablation-eval.json` 关键值 | 控制 pillow 活跃 0.362 / 最长 1.4 s；版式 0.354；节拍 0.275 且 `video_eval` FAIL；卡片拼接 0.415；HF+Pillow 混合 0.428；全部 1382 帧、PCM `fd40778c…`；旁白 `a1f49746…` |
| `huashu/550-round5-huashu-eval.json` | 1547 帧 / 51.567 s、活跃 0.782、最长 1.6 s、`video_eval` PARTIAL（同 §3 的 1.2.0 PARTIAL，不升级） |
| `blind/blind-mapping.json` | seed `202612315`，10 板随机顺序（同 §1 A5） |
| `gh pr checks 559`（`bdba92db`，run `52976200576`） | Repo policy checks / Tests (ubuntu-latest) / Tests (windows-latest) 三项 pass |

- **并发复跑说明**：本次复跑开始时 PR head 为 `bdba92db`；同一时段其它被重新触发的轮次会话向本分支提交了新文档提交（`49691619`、`ddf8dc21`、`efef76a7` 等），因此这些新 head 上的 CI 由 GitHub 重跑；本会话未合并 `main`、未改人审/发布标志。
- **Round 5 当时列为「需用户授权/资源」的 NOT_RUN 项，后续轮次状态**（以 Round 6–15 报告为准，本会话未重跑）：Manim 0.22.1（Round 6 已授权实渲）、Motion Canvas 3.17.2（Round 7）、Huashu Motion 0.3.1（Round 6）、Easel v0.3.0（Round 8）、HyperFrames 0.10.75 导入锁（Round 6/8）、Huashu Art Motion 升 1.3.2（Round 8，用户授权；Round 5 的 1.2.0 PARTIAL 结论保留）、H1 基准片（Round 9 用户指认）、T5 `<hl>` 词级高亮（Round 9）、1024 模拟录屏（Round 8，真实录屏仍 `NOT_RUN`）、安全区重排版式（Round 15 重渲；真机复核仍 `NOT_RUN`）。**现在仍 `NOT_RUN`**：1024 真实授权录屏（`real_source_duration_ratio = 0`）、具名人类 human review 与带声盲评/主观听审、真机安全区/封面复核、人审签名（`PENDING_FOUNDER_REVIEW`）、合规门禁签署与平台词库、生产旁白克隆音色、48h 真实平台数据、发布（`publish_authorized: false`）。
- **边界**：本次复跑没有新增代码/测试改动、没有重渲、没有调用付费 provider、没有改 `.runtime/easel-v030/` 与 `Easel/`、没有提交本地私有文件或主机绝对路径。
