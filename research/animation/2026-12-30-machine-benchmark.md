---
status: experiment
canonical: false
issue: "#550"
date: 2026-12-30
---

# 双账号视频成片机器对标验收报告（2026-12-30）

> 评审角色：Antigravity Neon (High) 机器对标验收评审
> 受检范围：01:57 定时任务交付的 `x-superplay-future-intelligence`（未来智能）成品，以及 06:58 定时任务交付（并演进至 v4.1-tagged）的 `x-superplay-1024`（1024）成品；同步复核同日 T5 字幕高亮验证及离线边界对照工具实测结果。
> 评审依据：账号 DNA（`config/accounts/x-superplay-future-intelligence.json`、`config/accounts/x-superplay-1024.json` 及 `config/accounts/prompts/`）、Q01–Q14 专业维度（[视频工作流架构 §5.2](../../docs/VIDEO-WORKFLOW-ARCHITECTURE.zh-CN.md)）与本地参考库标杆视频只读抽帧对照。

---

## 一、受检成品盘点与测量总览

两个定时任务均已完成本地交付（无缺件 `NOT_RUN` 成品），均附有同目录 `.zh.srt` 字幕及 JSON 校验回执；历史版本一并纳入纵向演进对照。所有受检成片均由本轮独立重跑 `ffprobe -count_frames`、`ffmpeg -xerror` 全量音画解码、`ebur128` 响度、`silencedetect (-40dB / 0.30s)`、5 fps 90×160 灰度帧间亮度差（静帧停留与硬切检测）、转场/状态切换抽帧及 360px 手机宽度联系表目视复核。

### 1.1 成品身份锁定

| 账号 | 版本（角色） | 文件名（位于 `<OUTPUT_ROOT>/2026-12-30/`） | SHA-256（前 16 位） | 色彩 VUI（`qc_video`） | 全量解码 |
| --- | --- | --- | --- | --- | --- |
| 未来智能 | **v3-audio-first（最新主评）** | `x-superplay-future-intelligence-fifo-v3-audio-first-2026-12-30.mp4` | `5adaf10bd5a20bc7` | INFO（缺 primaries/transfer） | PASS（0） |
| 未来智能 | v2-timeline（基线对照） | `x-superplay-future-intelligence-fifo-v2-timeline-2026-12-30.mp4` | `25236ee1704b720b` | WARN（`yuvj420p/pc/bt470bg`） | PASS（0） |
| 1024 | **v4.1-tagged（最新主评）** | `x-superplay-1024-edit-continuity-v4.1-tagged-2026-12-30.mp4` | `6fe98781df35e1ab` | **PASS（`BT709_LIMITED_COMPLETE`）** | PASS（0） |
| 1024 | v4-fixed-viewport（同解码对照） | `x-superplay-1024-edit-continuity-v4-fixed-viewport-2026-12-30.mp4` | `dfcabea9bc6afb8d` | INFO（缺 primaries/transfer） | PASS（0） |
| 1024 | v3-linear（单调时钟对照） | `x-superplay-1024-edit-continuity-v3-linear-2026-12-30.mp4` | `4335b492e5b0489b` | INFO（缺 primaries/transfer） | PASS（0） |
| 1024 | v2-focus（早期演进对照） | `x-superplay-1024-edit-continuity-v2-focus-2026-12-30.mp4` | `a4547722fc931719` | INFO（缺 primaries/transfer） | PASS（0） |

> 关键核验：
> - **v4.1 与 v4 解码逐字节一致**：本轮独立 `streamhash` 测得 `1024 v4.1-tagged` 与 `v4-fixed-viewport` 的解码视频哈希均为 `496dd19237b01c2dc2e7c593ee593a585a92602395ee28d5580c7dbdc293a160`、解码音频哈希均为 `c0df5e4ef5f43d65a584204c4dba36847f76dc4a5cfa88c88587d06f761395e9`，证实 v4.1 仅无损补齐 H.264 BT.709 VUI 三元组。
> - **源边界亮度差实片复算**：本轮使用仓内 `scripts/video_boundary_compare.py` 实跑 `<OUTPUT_ROOT>/2026-12-30/550-fifo-review/01.mp4` 与 `02.mp4`（裁切 `84,370,912,776`、采样 `228×194`），三处切点灰度差复算为 `f126: 13.2412 vs 5.0775`、`f250: 19.0860 vs 4.8948`、`f378: 15.5907 vs 0.0000`，与 1024 成片 `11.27–15.80s` 标注 `亮度差 15.59 / 0.00` 完全一致。
> - **参考库标杆视频（仅只读测量与抽帧，未复制任何画面/脚本/音轨）**：
>   - 未来智能标杆：`小白debug`《大模型推理引擎vLLM 是什么？》（`<REFERENCE_ROOT>/小白debug/`，787.74s，1920×1080，30fps）
>   - 1024 标杆：`AI趋势报`《开发没审美怎么做产品？GitHub神级项目一键复刻顶级UI！》（`<REFERENCE_ROOT>/AI趋势报/`，67.25s，1920×1080，30fps）

### 1.2 量化指标与标杆横向对照

| 指标 | 未来智能 v2 | **未来智能 v3** | 标杆：小白debug（前 45s） | 1024 v2 | 1024 v3 | **1024 v4.1** | 标杆：AI趋势报（前 45s） |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 画幅 / 帧率 | 1080×1920 / 30 | 1080×1920 / 30 | 1920×1080 / 30 | 1080×1920 / 30 | 1080×1920 / 30 | 1080×1920 / 30 | 1920×1080 / 30 |
| 时长 / 帧数 | 30.00s / 900 | **25.40s / 762** | 787.74s（长片） | 25.43s / 763 | 25.43s / 763 | **25.43s / 763** | 67.25s / 2017 |
| 像素格式 / 范围 | `yuvj420p` / `pc`（异常） | `yuv420p` / `tv` | `yuv420p` / `tv` | `yuv420p` / `tv` | `yuv420p` / `tv` | **`yuv420p` / `tv`** | `yuv420p` / `tv` |
| BT.709 VUI 三元组 | `bt470bg`/null/null | `bt709`/**null/null** | `bt709`/`bt709`/`bt709` | `bt709`/null/null | `bt709`/null/null | **`bt709`/`bt709`/`bt709`** | `bt709`/`bt709`/`bt709` |
| 响度 / 动态 / 真峰值 | -18.7 / 6.1 LU / -1.5 | -18.3 / **2.6 LU** / -1.5 | -13.9 / 1.3 LU / -0.9 | -18.1 / 2.2 LU / -1.5 | -18.1 / 2.2 LU / -1.5 | -18.1 / **2.2 LU** / -1.5 | -22.0 / 2.8 LU / -3.9 |
| 阈下静音（次数 / 最长 / 累计） | 13 / 3.86s / 15.36s | **5 / 1.17s / 4.50s**（4 处 0.82–0.84s 等长） | **0 / 0.00s / 0.00s** | 6 / 0.67s / 3.69s | 6 / 0.67s / 3.69s | **6 / 0.67s / 3.69s**（5 处 0.62–0.67s 等长） | **1 / 0.35s / 0.35s** |
| 活跃帧占比（5fps MAD≥0.35） | 20.8% | **12.7%** | **64.3%** | 43.7% | 33.3% | **31.7%** | **78.6%** |
| 平均帧间亮度差（MAD） | 0.296 | **0.270** | **6.116**（22.6×） | 1.308 | 0.903 | **0.816** | **11.001**（13.5×） |
| 最长静止停留（s） | 7.4s（20.2–27.6s） | **5.8s**（18.4–24.2s） | **1.4s** | 3.0s（22.2–25.2s） | 4.0s（21.2–25.2s） | **4.0s**（21.2–25.2s；另 12.6–15.8s 为 3.2s） | **1.4s** |
| 大幅跳切次数（5fps MAD≥10） | 0 | 0 | 29（前 45s） | 1（19.6s, 10.95） | **0** | **0** | 44（前 45s） |
| 旁白来源 | SAPI Huihui 女声 | SAPI Kangkang 男声 | 真人配音+轻音乐 | SAPI Kangkang | SAPI Kangkang | SAPI Kangkang 男声 | 真人配音+背景乐 |
| 走 M5 / 冻结 Easel 主链 | 否（隔离脚本） | 否（隔离脚本） | — | 否（隔离 Remotion） | 否（隔离 Remotion） | 否（隔离 Remotion） | — |

---

## 二、未来智能（`x-superplay-future-intelligence`）v3 逐维度评审（Q01–Q14）

> 主评对象：`x-superplay-future-intelligence-fifo-v3-audio-first-2026-12-30.mp4`（SHA-256 `5adaf10b...`）。
> 总结评分：**0 PASS / 7 PARTIAL / 5 FAIL / 2 NOT_RUN**（媒体完整解码单项 PASS，单列不计入创作通过）。

### 2.1 做得好的地方（较 v2 的明确进步）

1. **彻底消除转场叠字**：在 `03.18s / 05.50s / 08.02s / 10.50s / 12.98s / 15.50s / 18.28s / 21.00s / 24.50s` 抽帧复核，四处句间切换均先清场再入新句，24.50s 结论胶囊（“顺序相同，等待时间不同。”）干净替代末句字幕，修复了 v2 的两处叠字故障。
2. **上下区时态重新联动，刻度完整可复算**：`10.50s / 15.50s` 顶部处理位（`02` 等待、`01` 处理中，时钟 `3.6s / 4.5s`）与底部甘特时间条推进、右上方状态标签（`二号等待中 → 二号等 3 秒 / 二号等 5 秒`）同步联动，并补齐 `0 / 1 / 4 / 6 / 8` 刻度与共享到达虚线。
3. **口播与字幕文本统一，像素范围修正**：统一使用“先到先服务”（不再与“FIFO”打架），改用 Kangkang 男声贴近账号人设，附带 `.zh.srt`；像素格式由 v2 异常 `yuvj420p/pc/bt470bg` 修正为 `yuv420p/tv/bt709`；总静音由 15.36s（51.2%）压至 4.50s（17.7%），尾段静音由 3.86s 收紧至 1.17s。
4. **360px 手机端主文字清晰，守住零手动录屏红线**：暖纸底高对比、无闪烁贴纸特效、无任何桌面/鼠标录屏画面。

### 2.2 Q01–Q14 逐维度结论

| 维度 | 结论 | 证据（时间码 / 测量 / 参考对照） | 与标杆《小白debug》的差距 |
| --- | --- | --- | --- |
| Q01 选题、受众、作者价值 | **FAIL** | 00:00–00:25 仅首句加“推理请求”4 字，其余全程为“一号 4 秒/6 秒、二号等 3 秒/5 秒”通用排队算术，无真实 LLM/vLLM/RAG 工程问题；对比《小白debug》05s–10s 即亮出开源大模型部署与真实 `HuggingFace transformers` 代码。 | 停留在概念算术示意，未触达 DNA“怎么跑起来、为什么这么设计”的真实工程深水区。 |
| Q02 Grill Me、资料、独立结论 | **FAIL** | 隔离样片无具名 `precopy-research/v1`、无 `creator-grill/v1` 原话、无仓库/实验引用台账。 | 缺少真实工程实验、失败边界与创作者独立判断。 |
| Q03 叙事、教学、文案 | **PARTIAL** | 5 句口播按“问题→单处理位→4 秒基线→6 秒对照→结论”递进，文本与字幕一致；但 18.45–24.20s 结论偏泛，未引出工程解法（如 Continuous Batching）与复现入口。 | 教学逻辑清晰，但工程信息密度远弱于标杆“代码→单卡请求→排队堆积→架构优化”的完整闭环。 |
| Q04 导演意图与跨镜头表达 | **PARTIAL** | 08.20–18.18s 保持同一画布、同一到达线并上下联动；但 00.20–07.90s 视觉推进极少，18.40–24.20s 长达 **5.8s** 零画面变化，00.50s 顶部时钟直接显示 `1.5s` 起点略突兀。 | 有锚点延续意识，但缺少标杆 14.5–28.0s“单请求→多用户排队→GPU 利用率飙升→加卡/推理引擎解法”的连续因果演进。 |
| Q05 拍摄与 A-roll | **PARTIAL** | 全程零手动录屏、零鼠标窗口，符合 `manual_recording: FORBIDDEN` 红线；但缺真人配音与真实代码/日志静态证据。 | 遵守素材边界，缺真人声轨与真实工程静帧。 |
| Q06 B-roll、信息图、代码、公式 | **PARTIAL** | 10.50–25.30s 两组时间条与 0/1/4/6/8 刻度可复算 `4-1=3s`、`6-1=5s`；纯示意无真实代码或实测指标。 | 标杆 10.0s 展示真实 Python 代码、21.5–23.5s 展示多请求排队与实时计时；本片代码/指标均为 0%。 |
| Q07 视觉设计、构图、字体色彩 | **FAIL** | 360px 联系表实查四项具体缺陷：（1）00.50–08.02s **下半屏约 55% 为纯空白**；（2）**05.50s / 08.02s 卡片内部左下角与卡片正下方重复叠印两次 `单处理位调度示意`**；（3）**21.00s / 24.50s / 25.30s 右侧“二号等 3 秒 / 5 秒”高亮绿/棕框右边框紧贴甚至轻微切压“秒”字右缘**，且贴近抖音右侧交互区；（4）`ffprobe` 显示 `color_primaries=null`、`color_transfer=null`（VUI 残缺）。 | 标杆满画幅像素风视觉辨识度强且 VUI 完整；本片版面头重脚轻且局部细节有重复标签和边框贴字。 |
| Q08 剪辑、节奏、声画同步 | **FAIL** | 虽实现 Audio-First 与句间清场，但 **活跃帧仅 12.7%**（平均 MAD **0.270**），存在 **5 段 ≥2.4s 静止**（0.2–3.0s 2.8s / 4.2–7.8s 3.6s / 8.2–10.6s 2.4s / 13.0–16.4s 3.4s / **18.4–24.2s 5.8s**）；4 处句间均为 **0.82–0.84s 等长机械静音** + 1.17s 尾静音；总长 **25.40s 低于 `qc_video.py` 30s 下限**。 | 标杆前 45s 活跃帧 64.3%、平均 MAD 6.116（22.6×）、最长静止 1.4s、0 处 ≥0.3s 静音。 |
| Q09 动效与引擎适配 | **PARTIAL** | 独立编码与全量解码通过；未走 M5 / 冻结 Easel 生产链，未跑 `ADR-023` B1–B11 基准。 | 引擎级验证停留在隔离样片，尚未证明主线可消费。 |
| Q10 口播、发音、表演 | **FAIL** | SAPI Kangkang 机械合成，`LRA = 2.6 LU` 语调平坦，叠加 4 处等长 0.83s 死寂停顿，听感 AI 味重；非创始人声音，未跑 ASR 回检与真人听审。 | 与标杆自然连贯真人讲解存在代差。 |
| Q11 音乐、SFX、混音 | **PARTIAL** | `-18.3 LUFS` / `-1.5 dBTP` 无削波；全片无事件提示音效与轻氛围底噪，无人耳审片。 | 无听觉节拍辅助，放大静帧段落的空洞感。 |
| Q12 字幕、双语、可及性 | **PARTIAL** | 句级简中清晰、附 `.zh.srt`、无转场叠字；但 DNA 声明的 `<hl>` 关键词强调仍为 `DECLARED_NOT_RENDERED`，且字幕位置偏中下（y≈63–70%）与底部大片留白割裂。 | 缺关键词重点与真机安全区复核。 |
| Q13 包装、原生平台、实际成品 | **NOT_RUN** | 仅本地竖版诊断 MP4，无 B 站 16:9 原生重排、无封面、无平台转码与公开 URL。 | 未执行。 |
| Q14 独立审阅、复盘、经营收益 | **NOT_RUN** | 无真人盲看复述记录、无具名审核回执、无发布后 24h/72h/7d 指标。 | 未执行。 |

---

## 三、1024（`x-superplay-1024`）v4.1-tagged 逐维度评审（Q01–Q14）

> 主评对象：`x-superplay-1024-edit-continuity-v4.1-tagged-2026-12-30.mp4`（SHA-256 `6fe98781...`）。
> 总结评分：**0 PASS / 8 PARTIAL / 4 FAIL / 2 NOT_RUN**（媒体完整解码与 `BT709_LIMITED_COMPLETE` 色彩元数据两项工程指标均为 PASS，单列不计入创作通过）。

### 3.1 做得好的地方（`v1 → v2 → v3 → v4 → v4.1` 的真实收口）

1. **全场唯一具备完整 BT.709 限幅 VUI 三元组的交付成片**：`yuv420p / tv / bt709 / bt709 / bt709`，通过 `qc_video.color_metadata_check` 最高档 `PASS / BT709_LIMITED_COMPLETE`，且经本轮独立解码哈希验证与 v4 音画逐像素完全一致。
2. **修复 v2/v3 连续性硬伤**：v3 改用单调递增源时钟（`1.83s → 4.03s → 6.83s → 9.63s → 11.83s → 12.53s → 12.57s → 12.60s → 14.43s → 16.23s → 16.33s → 17.97s`）并移除 v2 错位套框；v4 消除 f337（`11.23s`）与 f589（`19.63s`）两处 3–4% 缩放复位跳动，5fps 大幅跳切由 v2 的 1 次降为 **0 次**（本轮联系表 `11.20s → 11.27s` 与 `19.60s → 19.67s` 肉眼确认 0px 漂移）。
3. **证据边界诚实、读数可独立复算**：仅在 `11.27–15.80s` 证据段显示 `亮度差 15.59 / 0.00` 与 `切前 12.57s / 切后 12.60s`，且由 `scripts/video_boundary_compare.py` 实片复算完全吻合；片尾静帧问题卡（“静音回看时间 — 二号是什么时候进入处理位的？”）清晰可引导盲看，边界表述诚实（“亮度差只说明画面跳没跳”）。

### 3.2 Q01–Q14 逐维度结论

| 维度 | 结论 | 证据（时间码 / 测量 / 参考对照） | 与标杆《AI趋势报》的差距 |
| --- | --- | --- | --- |
| Q01 选题、受众、作者价值 | **FAIL** | 全片主题仍是“内部两份 FIFO 导出（01.mp4 vs 02.mp4）的剪辑构图差”，偏离 1024 DNA“实测外部 AI 新能力/新玩法/新生意，回答值不值得用、划不划算、讲翻车和成本”；对比《AI趋势报》01s–28s 直击独立开发者 UI 痛点并实测 GitHub `taste-skill` 项目。 | 属于工程内部自测题，不是面向独立开发者/小微经营者的真实外部 AI 产品实测选题。 |
| Q02 Grill Me、资料、独立结论 | **FAIL** | 无具名 `precopy-research/v1`、无 `creator-grill/v1` 原话、无外部产品成本/翻车/适用边界实测台账。 | 缺少真实业务场景证据与作者亲测取舍。 |
| Q03 叙事、教学、文案 | **PARTIAL** | 6 拍结构紧凑，开场冲突提问 + 逐帧实测 + 诚实边界收尾流畅；但缺成本与“适合谁/不适合谁”决策结论，25.43s 远短于 1024 DNA 45–60s 目标。 | 有结果前置意识，缺商业/实用决策落点。 |
| Q04 导演意图与跨镜头表达 | **PARTIAL** | 较 v2/v3 显著进步：单调源时钟、0px 视口漂移、硬切 0 次、末卡提问明确；但联系表实查两处可感知性缺口：（1）`11.27s（切前 12.57s）→ 12.67s（切后 12.60s）` A 框卡片的纵向微移**仍无水平参考基准线或位移箭头**，360px 手机端需凝视才能分辨；（2）Cue 4 标题写“原片图解区的平均灰度差”，但画面**未用虚线框标出实际采样 ROI（`84,370,912×776`）**。 | 标杆《AI趋势报》以巨字痛点花字（`渐变紫`/`毛玻璃`）→ 真网页 → 左右对比 → 推近 README 形成极强视线引导；本片视觉差异对比信号偏弱。 |
| Q05 拍摄与 A-roll | **FAIL** | 1024 为 `EVIDENCE_LED` 强实测轨道，DNA 要求 `screen_recording_ratio_min: 0.7`（≥70% 裁切后的真实外部工具/网页/终端录屏）；v4.1 内嵌均为内部 Remotion 导出 `01.mp4`/`02.mp4`，**真实外部工具录屏占比 0%**，且无真人配音。 | 与标杆全程真实 GitHub 页面、文档和实渲落地页录屏存在本质落差。 |
| Q06 B-roll、信息图、代码、公式 | **PARTIAL** | 源音轨一致且三处切点亮度差可由 `video_boundary_compare.py` 复算；但 `05.50s–25.35s` 全程内嵌原片画面仍保留**严重文字碰撞**（黄色 `任务 02` 盖住 `队首`/`处理中`，紫蓝 `任务 03` 盖住 `第二`/`队首`，绿块 `任务 01` 盖住 `处理中`）。 | 源素材自身槽位排版碰撞被原样带入 v4.1 成品，影响专业观感。 |
| Q07 视觉设计、构图、字体色彩 | **PARTIAL** | 深色网格底、青色主题、6 段底部进度条统一，且达成 **`BT709_LIMITED_COMPLETE`**；但除上述内嵌文字碰撞外，双窗右侧状态字（`等待 2 项` / `处理中` / `空闲` / `02 QUEUE` / `03 WORKER`）在 360px 宽下仅约 **8–9px**，手机端偏小难读。 | 色彩规范已追平标杆，局部小字可读性与内嵌源排版仍逊于标杆。 |
| Q08 剪辑、节奏、声画同步 | **PARTIAL** | 消除 v2 硬切（`1 → 0`）的副作用是运动能量进一步回落：活跃帧由 v2 的 `43.7%` 降至 **`31.7%`**（平均 MAD `0.816`，较《AI趋势报》`78.6% / 11.001` 差 **13.5×**）；出现**两段超过 2.5s DNA 规则的静帧停滞**：`12.6–15.8s`（**3.2s** 停留于 `切后 12.60s`）与 `21.2–25.2s`（**4.0s** 停留于片尾卡）；5 处句间均为 **0.62–0.67s 等长机械静音**；总长 **25.43s 低于 `qc_video.py` 30s 下限**。 | 连续性修正扎实，但停帧偏长、机械句间停顿与总时长偏短仍拉低成片节奏感。 |
| Q09 动效与引擎适配 | **PARTIAL** | 本机 Remotion 4.0.551 渲染、全量解码及 `BT709_LIMITED_COMPLETE` 均通过；另同日 T5 在独立隔离样本验证了 authored-ASS 与 Remotion 原生词级高亮的视觉差异（见 [T5 字幕验证证据](2026-12-30-t5-caption-evidence.md)）；但均未接入 M5 / 冻结 Easel 正式主链。 | 隔离验证成立，未闭环到 M5/Easel 生产主线。 |
| Q10 口播、发音、表演 | **FAIL** | SAPI Kangkang 本地合成，`LRA = 2.2 LU` 极为平直，叠合 5 处 0.62–0.67s 等长停顿，AI 机械朗读感明显；未跑 ASR 回检与真人听审。 | 与标杆自然口语抑扬顿挫差距最大。 |
| Q11 音乐、SFX、混音 | **PARTIAL** | `-18.1 LUFS` / `-1.5 dBTP` 无削波；全片无暗氛围电子底噪及切点/聚焦音效，无人耳验收。 | 缺少听觉层次与切点反馈。 |
| Q12 字幕、双语、可及性 | **PARTIAL** | 句级简中清晰、无转场叠字、附 `.zh.srt`；但 `<hl>` 关键词强调未落地（`DECLARED_NOT_RENDERED`），需真机确认底部 6 段进度条与抖音底部简介栏安全区。 | 缺关键词视觉抓手（对比标杆大字花字高亮）。 |
| Q13 包装、原生平台、实际成品 | **NOT_RUN** | 无 3:4 封面、无小红书/快手适配验证、无真机上传转码与公开 URL。 | 未执行。 |
| Q14 独立审阅、复盘、经营收益 | **NOT_RUN** | 无真人盲审与真实发布指标。 | 未执行。 |

---

## 四、是否可交用户验收的明确建议

1. **可以交付给 Founder 做「#550 T4 内部工程诊断盲看」**（状态严格保持 `production_ready: false`、`publish_authorized: false`）：
   - **未来智能主看版本**：`x-superplay-future-intelligence-fifo-v3-audio-first-2026-12-30.mp4`（SHA-256 `5adaf10bd5a20bc7...`），已实质修复 v2 叠字与全范围色彩问题；v2 与 18s A/B（`01.mp4`/`02.mp4`）留作演进对照。
   - **1024 主看版本**：**`x-superplay-1024-edit-continuity-v4.1-tagged-2026-12-30.mp4`**（SHA-256 `6fe98781df35e1ab...`），取代早期 v2，已收口单调时钟、错位套框、0px 视口漂移与 `BT709_LIMITED_COMPLETE` VUI 三元组。
2. **不可作为正式对外发布成品**：两账号在 **Q01/Q02（真实选题与预研/Grill）**、**Q05（1024 真实外部录屏占比 0%）**、**Q08（静帧 3.2–5.8s 超标 / 时长 <30s / 机械停顿）**、**Q10（机械 SAPI 旁白）** 上仍存在硬 FAIL。T4 盲看仅用于拍板动效方向、T5 字幕高亮路径与主引擎取舍，正式对外成片必须在完成预研、Creator Grill、真人/授权配音与 M5 主链合成后重新制作。

---

## 五、做得不好 / 需要改进

| 编号 | 维度 | 现象 | 证据（时间码 / 测量 / 文件） | 根因判断 | 改进方向 | 建议落点（票 / 文件） |
| --- | --- | --- | --- | --- | --- | --- |
| D01 | 节奏 / 静态停留 | **未来智能 v3 画面过度静止；1024 v4.1 修复硬跳后静帧停留反而拉长至 3.2s 与 4.0s。** | 未来智能 v3 活跃帧 **12.7%**、平均 MAD **0.270**、5 段 ≥2.4s 静止（最长 **18.4–24.2s 达 5.8s**，对比小白debug 64.3% / 6.116 / 1.4s）；1024 v4.1 活跃帧由 v2 的 43.7% 回落至 **31.7%**，出现 **12.6–15.8s（3.2s）** 与 **21.2–25.2s（4.0s）** 两段超 2.5s 静止（对比 AI趋势报 78.6% / 11.001 / 1.4s）。 | 视觉动画只在少数关键帧推进，句尾与证据停帧段完全冻结；1024 取消缩放硬切后未给慢看证据帧配动态引导（如扫描指示/聚焦高亮）。 | 未来智能每 ≤2s 增加连续状态推进；1024 慢看证据与片尾停留控制在 ≤2.5s，或加清晰视线扫描/基准线动画避免死帧。 | `#550`、`config/accounts/prompts/*.prompt.md`、`docs/VIDEO-WORKFLOW-ARCHITECTURE.zh-CN.md` |
| D02 | 构图 / 排版与安全区 | **未来智能 v3 前 8 秒下半屏大片空白，存在重复小标题，且右侧结论边框贴压“秒”字并逼近抖音右缘。** | 未来智能 v3 联系表实查：（1）00.50–08.02s 下半屏约 **55%** 纯空白；（2）**05.50s / 08.02s 卡片内左下与卡片正下方重复打印两次 `单处理位调度示意`**；（3）**21.00s / 24.50s / 25.30s “二号等 3 秒 / 5 秒”高亮框右缘紧贴/轻切“秒”字**，靠近右侧抖音按钮区。 | 按横版组件布版放进 9:16 上半区；卡片内外说明文案未去重；结论胶囊未预留右侧内边距与安全边距。 | 9:16 主体占满安全中区（下半屏无意义留白 ≤40%），去重卡片内外重复标签，高亮边框留足左右内边距并避开右侧安全带。 | `#292` / `#294`、`config/accounts/prompts/x-superplay-future-intelligence.prompt.md`（**本轮已补约束**） |
| D03 | 可读性 / 视觉排错 | **1024 v4.1 内嵌源片文字持续碰撞遮挡、双窗状态小字仅 ~8–9px、A/B 纵移缺基准线且 Cue 4 缺 ROI 采样框。** | 1024 v4.1 联系表 `05.50s–25.35s`：`任务 02/03/01` 胶囊全程压盖底层 `队首`/`第二`/`处理中` 标签；右侧 `等待 2 项`/`处理中` 在 360px 仅 ~8–9px；`11.27s → 12.67s` A 框纵移无参考水平线；Cue 4 宣称采样图解区灰度差却未标出 ROI 框。 | 直接复用未修槽位重叠的 18s 旧源片；上下双窗压缩字号；证据段缺视觉测量标注层。 | 修复源片槽位间距；对比页叠加固定水平基准线/位移箭头；展示区域读数时显式画出采样 ROI 框；360px 下核查最小可见字号。 | `#550` / `#292`、`config/accounts/prompts/x-superplay-1024.prompt.md`（**本轮已补约束**） |
| D04 | AI 味 / 旁白与停顿 | **两账号均用机械 SAPI 合成音 + 等长死寂句间停顿，AI 朗读味最重。** | 未来智能 v3 `LRA=2.6 LU`，4 处句间全为 **0.82–0.84s 等长静音**（总静音 4.50s 占 17.7%）；1024 v4.1 `LRA=2.2 LU`，5 处句间全为 **0.62–0.67s 等长静音**（总静音 3.69s）；标杆前 45s 仅 0–1 处 ≥0.3s 静音。 | 离线 SAPI 语调平直，逐句拼装保留固定尾白形成等长节拍器停顿。 | 正式出片切换真人录音或授权声轨并跑人耳听审与 ASR；工程剪辑按语意动态收紧句间空白至 0.15–0.35s。 | `#291` / `#320`、`config/accounts/prompts/*.prompt.md` |
| D05 | 选题与证据真实性 | **两账号均偏离各自真实业务/工程选题，1024 真实外部录屏证据为 0%。** | 未来智能 v3 仅“推理请求”4 字涉 AI，无真实代码/基准；1024 v4.1 实测对象为内部 FIFO 动画，真实外部工具录屏 **0%**（DNA 要求 ≥70%）；两账号均缺 `precopy-research` 与 `creator-grill`。 | 本轮 Spike 聚焦隔离连续性变量，成了自指工程元题材。 | 下一条正式验收片锁定真实外部选题：未来智能讲真实仓库/vLLM/RAG 机制+局部代码高亮，1024 实测外部 AI 工具（≥70% 裁切录屏 + 成本与翻车）。 | `#295` / `#552` / `#199` |
| D06 | 色彩编码与主链缺口 | **未来智能 v3 仍缺 BT.709 完整 VUI；且仓内 M5/Easel 字幕烧录入口 `scripts/assemble_easel.py` 重编码未写齐 BT.709 VUI。** | `ffprobe` 实测 `fi_v3` `color_primaries=null, color_transfer=null`（仅 `1024 v4.1` 通过 `BT709_LIMITED_COMPLETE`）；本轮核查发现 `scripts/assemble_easel.py` 字幕烧录命令行（`ffmpeg -vf subtitles=...`）未传 `-pix_fmt yuv420p -color_range tv -colorspace bt709 -color_primaries bt709 -color_trc bt709 -bsf:v h264_metadata=...`，实测红测返回 `BT709_METADATA_INCOMPLETE`。 | 前期 `MB-02` 仅修了 3 个动画标准化脚本，漏掉了主合成链最终字幕烧录重编码 pass。 | **本轮立即修复（`MB-11`）**：在 `scripts/assemble_easel.py` 字幕烧录 pass 补齐 BT.709 限幅三元组与 H.264 VUI 参数，并在 `tests/test_windows_paths.py` 新增实测 FFmpeg 红绿回归测试验证 `untagged` 与 `yuvj420p/pc` 两种输入均输出 `BT709_LIMITED_COMPLETE`。 | `scripts/assemble_easel.py`、`tests/test_windows_paths.py`、`docs/PRD-EASEL-V030-FOUNDATION*.md`（**本轮已修**） |
| D07 | 时长合规与主链脱节 | **两账号最新改版均低于 30s QC 下限，且完全绕开 M5 / 冻结 Easel 生产链。** | 未来智能 v3 为 **25.40s**（DNA 30–300s），1024 v4.1 为 **25.43s**（DNA 45–60s），均低于 `qc_video.py` `MIN_DURATION=30.0s`；隔离目录无 `script/master.md`、`storyboard.json` 与 M5 回执。 | 压缩节奏时压穿 30s 底线；当前工作树未在冻结 Easel 上复跑端到端 M5。 | 正式出片保证 ≥30s（1024 正式期 45–60s）；T4 选定引擎方向后按 `ADR-023` B1–B11 接回 M5 统一时钟与回执体系。 | `#464` / `ADR-023` |
| D08 | 字幕视觉重点（T5） | **DNA 声明的 `<hl>` 关键词高亮仍未接入主链，画面缺少类似标杆的大字视觉抓手。** | `config/accounts/*.json` 仍标 `DECLARED_NOT_RENDERED`；同日 T5 已在隔离环境完成 authored-ASS 与 Remotion 原生词高亮两份实渲证据（见 `2026-12-30-t5-caption-evidence.md`），尚未决定主线落点。 | SAPI 自动词边界不可靠；authored-ASS 与主引擎原生字幕各有维护边界，需 Founder 拍板。 | 在 `#550 T5` 由 Founder 对比两份实渲图并拍板采用句内 authored-ASS 着色还是主引擎原生字幕层。 | `#550 T5` / `#292` |
| D09 | 音频层次（SFX / BGM） | **两账号均纯干声无任何事件音效与氛围底噪，过渡点听感干瘪。** | 两片无音乐、无 SFX；标杆《小白debug》《AI趋势报》均以克制底噪配合画面节奏。 | 合规省略未授权 BGM（正确），但未接入本地合规轻提示音效。 | 在本地合规音效库就绪后，按 `#294` 相对 cue 锚点接入克制的状态切换音效并做人耳混音验收。 | `#294` / `config/media/bgm-library.json` |
| D10 | 平台原生交付与盲审闭环 | **双账号无封面、无 B 站 16:9 原生重排、无小红书 3:4 封面、无真实盲审与发布后同龄数据。** | 两账号 Q13、Q14 均为 `NOT_RUN`。 | 处于 T3→T4 诊断阶段，尚未进入真实账号试跑与发布后复盘。 | 先完成 T4 具名静音/有声盲看，再于 `#199` / `#552` 补齐封面、平台原生重排与 24h/72h/7d 同龄指标回收。 | `#199` / `#290` / `#552` |

---

## 六、可吸收候选条目表

| ID | 类型 | 证据 | 拟落点文件 | 验证命令 | 状态 |
| --- | --- | --- | --- | --- | --- |
| MB-01 | SCRIPT / TEST / DOC | `fi_v2` 出现 `yuvj420p`/`pc`/`bt470bg` 色彩异常，`fi_v3` 与 `1024 v2–v4` 缺 `color_primaries`/`color_transfer`，两标杆与 `1024 v4.1` 均具完整 BT.709 限幅三元组。 | `scripts/qc_video.py`、`tests/test_qc_verdict.py`、`docs/QUALITY-STANDARD.md`、`docs/QUALITY-STANDARD.zh-CN.md` | `python tests/test_qc_verdict.py` | ABSORBED |
| MB-02 | SCRIPT / TEST / DOC | 仓内 3 个动画标准化转码脚本仅传 `-color_range tv`，漏传 `-colorspace bt709 -color_primaries bt709 -color_trc bt709`。 | `scripts/animation_render.py`、`scripts/manim_render.py`、`scripts/motion_canvas_adapter.py`、`tests/test_animation_backend.py`、`docs/PRD-ANIMATION-SKILLS-INTEGRATION.md`（及 `.en.md`） | `python tests/test_animation_backend.py` | ABSORBED |
| MB-03 | CONFIG / PROMPT_CONSTRAINT / TEST | 未来智能 v3 前 8 秒下半屏留白 ~55%、右缘逼近抖音遮挡区、末段静止 5.8s、4 处等长 0.83s 死寂静音。 | `config/accounts/x-superplay-future-intelligence.json`、`config/accounts/prompts/x-superplay-future-intelligence.prompt.md`、`tests/test_account_dna.py` | `python scripts/check_account_dna.py --json; python tests/test_account_dna.py` | ABSORBED |
| MB-04 | CONFIG / PROMPT_CONSTRAINT / TEST | 1024 内嵌标签碰撞遮挡、A/B 纵移在 360px 缺基准线、末段静止超 2.5s、全片 25.43s 低于 30s QC 底线。 | `config/accounts/x-superplay-1024.json`、`config/accounts/prompts/x-superplay-1024.prompt.md`、`tests/test_account_dna.py` | `python scripts/check_account_dna.py --json; python tests/test_account_dna.py` | ABSORBED |
| MB-05 | DOC | 双账号对标复验沉淀出 BT.709 VUI 完整性、9:16 竖屏垂直占比与右缘安全区、静帧与机械句间停顿自查、内嵌素材防叠字 4 项可复用复核规则。 | `docs/VIDEO-WORKFLOW-ARCHITECTURE.zh-CN.md`、`research/animation/2026-12-30-absorption.md` | `python scripts/dev_check.py` | ABSORBED |
| MB-06 | MECHANISM | 隔离 Remotion 样片与 M5 / 冻结 Easel 仍未合流；是否维持 Easel 拼接、升级 Remotion 整片还是转 HyperFrames 需盲看后决策。 | `#550 T4`、`#464`、`docs/adr/ADR-023-compositor-policy.md` | 具名静音/有声盲看 + `ADR-023` B1–B11 | OWNER_DECISION |
| MB-07 | MECHANISM | 两账号 `<hl>` 关键词高亮仍为 `DECLARED_NOT_RENDERED`；同日 T5 已产出 authored-ASS 与 Remotion 原生高亮隔离实渲证据（`2026-12-30-t5-caption-evidence.md`），采用哪条生产路径需拍板。 | `#550 T5`、`#292`、`research/animation/2026-12-30-t5-caption-evidence.md` | 对比 T5 两份实渲样本并由 Founder 拍板落点 | OWNER_DECISION |
| MB-08 | CONFIG / MECHANISM | 本地 SAPI 合成音（LRA 2.2–2.6 LU）是两片“AI 味”最大来源；下一条正式验收片采用本人实录还是授权声轨需作者拍板。 | `#291`、`#320`、`#552` | 本人实录或授权声轨 + 人耳听审回执 | OWNER_DECISION |
| MB-09 | MECHANISM | 两账号下一条真实选题（未来智能真实工程机制 + 代码高亮；1024 真实外部 AI 工具 ≥70% 裁切录屏 + 成本/翻车）尚未走 `precopy-research` + `creator-grill` + M5 主链。 | `#295`、`#552`、`#199` | `python scripts/make_content.py run` 端到端回执与 `qc_video.py` PASS | NOT_RUN |
| MB-10 | DOC | 两账号真实封面、B 站 16:9 原生重排、小红书 3:4 适配、平台转码及发布后 24h/72h/7d 同龄指标均为未执行。 | `#199`、`#290`、`#550 T6` | 人工登记公开 URL + `editorial_experiments.py review` | NOT_RUN |
| **MB-11** | **SCRIPT / TEST / DOC** | `scripts/assemble_easel.py` 本地字幕烧录重编码 pass 漏传 BT.709 限幅三元组与 H.264 VUI 参数，导致红测对 `untagged` 输入返回 `BT709_METADATA_INCOMPLETE`、对 `yuvj420p/pc` 输入丢失限幅保护。 | `scripts/assemble_easel.py`、`tests/test_windows_paths.py`、`docs/PRD-EASEL-V030-FOUNDATION.md`、`docs/PRD-EASEL-V030-FOUNDATION.en.md` | `python tests/test_windows_paths.py` | **ABSORBED** |
| **MB-12** | **PROMPT_CONSTRAINT / DOC** | 本轮联系表目视复查新发现：`1024 v4.1` 证据停帧达 3.2s/4.0s 且 Cue 4 未标出灰度采样 ROI 框；`fi_v3` 在 05.50s/08.02s 重复叠印 `单处理位调度示意`、21.00–25.30s 高亮框右缘紧贴/轻切“秒”字。 | `config/accounts/prompts/x-superplay-1024.prompt.md`、`config/accounts/prompts/x-superplay-future-intelligence.prompt.md`、`docs/VIDEO-WORKFLOW-ARCHITECTURE.zh-CN.md` | `python scripts/check_account_dna.py --json; python tests/test_account_dna.py` | **ABSORBED** |
