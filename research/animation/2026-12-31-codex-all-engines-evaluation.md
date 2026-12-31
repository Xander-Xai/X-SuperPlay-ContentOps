---
status: evaluation
canonical: false
issue: "#550"
date: 2026-12-31
---

# #550 全引擎独立评估 · Round 1–7

**总评：实验链 PARTIAL，生产验收 FAIL。** 同一规格确实渲出了双账号各三条可播放候选。未来智能的 FIFO 状态推进和 1024 的固定视窗各有局部进步。现有证据足以选择下一次内部制作的工具组合。生产主链选型、整体观感超越基准和双账号成片验收仍缺证据。

## 范围与核验口径

按[实验设计](2026-12-31-decoupling-experiment-plan.md)复核 [Round 1](2026-12-31-round1-decoupling-engine-report.md)、[Round 2](2026-12-31-round2-decoupling-report.md)、[Round 3](2026-12-31-round3-final.md)、[Round 4](2026-12-31-round4-retest-report.md)、[Round 5](2026-12-31-round5-retest-report.md)、[Round 6](2026-12-31-round6-retest-report.md)、[Round 7](2026-12-31-round7-retest-report.md)及 [Audit 1](2026-12-31-audit-round1.md)、[Audit 2](2026-12-31-audit-round2.md)。`PASS` 限明示的用途，`PARTIAL` 表示已有可用证据及未解决的缺口，`FAIL` 表示实测目标未达到，`NOT_RUN` 表示缺执行或验收证据。2027-01-01 的 Orca 复核重新解码、抽帧、计算相邻帧差并校验回执，引擎矩阵冻结在 Round 7。后发的 H1 线索仅用于补充历史对照。

- 用 FFprobe 8.1.1 `-count_frames` 和 FFmpeg 8.1.1 `-xerror` 复测交付目录中的 **64 条 Round 1–7 MP4**，另测 v4.2、v5、两条本机参考和后来指认的 H1 目录中五条 MP4，共 73 条。小白debug 的帧数取全片，运动只测前 90 秒。Round 7 索引 59/59 条的字节数及完整 SHA-256 一致。索引漏收 Motion Canvas 两条原导出，以及 FI 的 `hold-sample-v1`、`replace-sample-v1`、`hyperframes-hold-v3`，五条也已复测。另在项目生成资产中抽查该索引未收录的 Huashu 17 个原始镜头，逐条复核 SHA 和解码帧数，17/17 与适配器日志一致，合计 1547 帧，原镜头均为静音且未标记色彩。
- 从原 MP4 按时间戳重新抽帧至 360px 宽并检查。另以 `fps=5,scale=90:160,format=gray` 独立复算相邻帧 8-bit MAD。横屏参考用 `90:50`，`MAD ≥ 0.35` 算活跃，`MAD ≥ 10` 算大变化。低于 0.35 的最长连续区间按相邻帧数除以 5，字形、时钟或进度线也可触发活跃。六条 Round 3 成片另外重跑 `scripts/video_eval.py --account <账号> --json`，均退出 0、判 `PARTIAL`，硬项通过，响度建议项未达 `-14 ± 1 LUFS`。FI 为 `-21.1 LUFS / -1.9 dBTP`，1024 为 `-21.7 LUFS / -2.0 dBTP`。
- 复算时用下列命令导出每个相邻对的输入，每帧 14,400 字节。按 `abs(int16(frame[n+1]) - int16(frame[n])).mean()` 计算，以免 8-bit 无符号减法回绕。活动率统计整帧，无法判定镜头是否给出了新的叙事证据。

  ```sh
  ffprobe -v error -count_frames -show_streams -show_format -of json input.mp4
  ffmpeg -nostdin -v error -xerror -i input.mp4 -map 0:v:0 -vf 'fps=5,scale=90:160,format=gray' -threads 1 -f rawvideo -
  ffmpeg -nostdin -v error -xerror -ss 18.0 -i input.mp4 -map 0:v:0 -vf scale=360:-2 -frames:v 1 frame.png
  ffmpeg -nostdin -xerror -i input.mp4 -vn -af ebur128=peak=true -f null -
  ```
- 本次是带已知片名的静音抽帧，以及音轨解码、PCM、响度和字幕时码核查。360px 静音连播、带声主观整片、随机次序具名盲评和真机安全区均为 `NOT_RUN`。Round 4/5 的随机抽帧有观察价值，其 `PASS` 只覆盖该方法。各轮留存了官方资料、版本和访问记录，部分社区材料只读到摘要，部分引擎缺逐引擎的已打开创作者实作。研究先行有记录支持，完整创作者实践覆盖与访问先后无法逐引擎独证，记 `PARTIAL`。
- 下文产物路径以 `<OUTPUT_ROOT>/X-SuperPlay-ContentOps/2026-12-31/` 为根，`R4/` 至 `R7/` 分别代表 `550-round4/` 至 `550-round7/`。`FI` 指未来智能。SHA 列显示复测所得前缀，可用相应索引或回执找完整摘要。回执与字节相符证明产物和参数可追溯，本次未重复制作成片，双次新渲字节一致性只引用明确留存的历史试验。

## 逐引擎判定与实物证据

Round 3 文件名为 `<前缀>-<引擎文件后缀>-2026-12-31.mp4`。FI 前缀为 `x-superplay-future-intelligence-fifo-film-r3`，1024 前缀为 `x-superplay-1024-continuity-film-r3`。下列六条均为 1080×1920、30/1 fps、H.264/yuv420p、BT.709 矩阵/传递/原色及 tv 限幅、AAC 48 kHz 单声道。FI 各 1547 帧 / 51.567 秒，1024 各 1382 帧 / 约 46.067 秒。

| Round 3 后缀 | FI SHA / 活跃对 / 最长近静止 | 1024 SHA / 活跃对 / 最长近静止 |
|---|---|---|
| `hyperframes-0.10.75` | `a34a74a18cbd` / 129÷257 / 1.0s@0.0 | `612a69e5c926` / 105÷229 / 1.2s@23.2 |
| `pillow-ffmpeg-12.3.0` | `ff93bb445cef` / 79÷257 / 1.0s@0.0 | `a2410ad55bfc` / 83÷229 / 1.4s@24.6 |
| `remotion-film-4.0.551` | `3836d1061612` / 130÷257 / 1.0s@0.0 | `d30f3b6890a1` / 107÷229 / 1.4s@36.6 |

| 引擎 / 评估 | 实测及可追溯证据 | 360px 观察与可支持的用途 |
|---|---|---|
| **HyperFrames 0.10.75 · PARTIAL** | Round 1 两条 8s 段、Round 2 和 3 的双账号整片，以及 Round 4/5 混合对照。Round 3 两条以上表为准，渲染回执有 Node CLI、30fps、2 workers 与纯画面 SHA。`NOT_RUN`：0.10.75 的离线 media-use `adopt/candidates/resolve/import_record` 全链和正式 M5 交付。Round 6 的导入契约改动与测试夹具未覆盖这些执行。 | FI 18.0→19.8s 的 01/02 状态与读数板易追踪，28.1s 仍有时钟徽标贴压刻度。1024 26.1s 的小字和读数较 Pillow 清楚，35.8s 双窗仍需找对象。支持双账号内部试作的首选渲染器，未证明生产优胜。 |
| **HyperFrames 0.8.222 · PASS（FI 单用例）** | `R7/hyperframes/fi-hyperframes-0.8.222.mp4`，`01b28e73954a`，1547 帧 / 51.567s，BT.709/tv、静音。CLI、版本、安装完整性记录和规范化输入 SHA `a0745cd489fc…` 可追溯。两版 FI 纯画面按 30fps 逐帧缩到 90×160，跨版本 MAD 均值 0.124、最大 0.155，5fps 各 129/257、最长 1.0s。`NOT_RUN`：1024、双账号正式链。 | 28.1s 的文字、队列与等待条几乎一致。支持该 FI 规格在两版均可渲，现有锁的离线导入验收与版本升级仍需各自的证据。 |
| **Pillow 12.3.0 + FFmpeg · PARTIAL** | Round 1–3、Round 4/5 消融及 DNA 导出。FI/1024 如上表。Round 3 回执耗时 FI 103.9s、1024 50.5s，同轮 HF 171.5s/254.6s、Remotion 218.0s/275.8s，均为单次。`NOT_RUN`：按实际字重通过的等价回退及正式链。 | FI 18.0、28.1s 的标题、读数、字幕普遍偏细，1024 26.1、30.5s 的表格更难扫读。适合无浏览器的诊断渲染和独立验证。FFmpeg 合成与 Pillow 画面应单独评价，前者的实验组合在六条均执行成功。 |
| **Remotion 4.0.551 · film PASS（实验渲染），clip NOT_RUN** | Round 2/3 的 `remotion-film` 经 CLI 和色彩归一化产出双账号成片。独立重跑 clip `--preflight` 退出 1，`RUNTIME_MISSING`、`substituted:false`。`CONTENTOPS_REMOTION_ROOT` 的 film 工具链探测与 clip 的 `extensions/animation-remotion/node_modules` 是两条路径。历史 12-30 夹具为 4.0.543，无法补记 4.0.551 clip 通过。 | FI 18.0/28.1s、1024 26.1s 文字及对象接近 HF，拥挤点也相近。支持保留 React film 专项。4.0.551 clip 实渲、与 film 受控对照及正式交付均 `NOT_RUN`，商业使用条件需按实际用途复核。 |
| **Manim 0.22.1 · PARTIAL** | `R6/manim/r6-algo01.mp4` 及 `R7/manim/r7-{math01,attn01,deriv,focus01,cycle01,graph01}.mp4`，七个 Pango 模板均实渲，命令、定义源、适配器及媒体回执齐备。六秒规格实得 181–197 帧 / 6.033–6.567s，统一 BT.709/tv、静音。`NOT_RUN`：MathTex、锁路径可移植复跑、同规格整片与带声验收。 | 公式揭示 4.5s 和推导 5.8s 可读，推导适合专项试用。算法 5.8s、矩阵 4.5/5.8s 和环图 5.8s 描边糊字。聚焦 3.0s 裁标题、4.5s 压叠底部标签。曲线 4.5s 无数值刻度。高活动度也可能来自裁字缩放。当前保留可用公式模板，问题场景暂缓。 |
| **Easel v0.3.0 · PARTIAL** | 固定 `bb3c8ff…`；本机 `verify v0.3.0` 回报 VERIFIED、1071 匹配。Round 4 FI 无新增烧录，Round 6/7 两账号均有单镜作者 SRT、多镜 caption 和同素材 FFmpeg 对照。`NOT_RUN`：ADR-023 冻结全套夹具与正式 M5、BGM/SFX、author ASS、workbench/UI、图片镜头。 | 1024 E1 0.8s 同一句叠两层。两路对照均重复，FI E2 35.0s 也可见上下字幕内容不同。1024 E2 30.5s Easel 新烧录行较小，默认 FFmpeg/libass 把句号挤到次行。支持作为可测试的合成器保留。现有字幕所有权、帧长和声道差异阻止同等验收。 |
| **Easel v0.2.1 · NOT_RUN** | Round 1–7 无产物、命令成功或冻结回滚树证明。12-30 的历史评估也记运行时缺失。 | 无帧可看。凭治理可从日常候选中移除，正式退役与删除回滚保留项证据不足。 |
| **Huashu Art Motion 1.2.0 · PARTIAL，整片交付 FAIL** | `R4/huashu/fifo-queue-whiteboard.mp4` `6f3187cff19b`，210 帧 / 7s，及柱图和两条旧主题。`R5/huashu/huashu-fifo-film-audio.mp4` `9efff0723431`，1547 帧 / 51.567s，BT.709/tv、单声道。17 镜适配器回执可追，`qa.py` 17/17 非零，`deliver.py` 退出 2（快速运动帧占比 0）。单镜重复渲染同 SHA 的历史记录只能覆盖该镜。`NOT_RUN`：1.3.x、相同 shot spec 双账号及正式交付。 | 3.3s 旧白板深底上的字几不可见，换色后恢复；柱图仍停 3.6s。整片 15.6s 仅图标和短词，空白大，32.6s 图表在进行但无跟旁白的字幕。201/257 活跃、最长 1.6s、31.8/34.8s 两次大变化，技术过线仍可明显弱于连续画布的表达量。维持暂停整片，白板可按单镜审片专项试用。 |
| **Huashu Motion 0.3.1 · PARTIAL** | `R6/huashu-motion/huashu-motion-r6.mp4` `06118510d00c`，180 帧 / 6s，静音，仅 BT.709 矩阵和 tv，缺原色和传递；回执绑定 `52467f9…` 及 `om render … --workers 1 --silent`。`om qa` 退出 2，静止、开场及总体运动三项失败；独立 5fps 14/29、最长 1.8s。`NOT_RUN`：原 JSON shot spec、双账号整片及正式入口。 | 4.0s 四卡位置清楚，主要变化靠细进度条，实际成品还有引擎尾签。支持手写 GSAP 的试验路径。继续暂停作为通用候选，专项增益暂无证据。 |
| **Motion Canvas 3.17.2 · PARTIAL** | `R7/motion-canvas/r7-mc-graph.mp4` `578078266ff6`，217 帧 / 7.233s，静音，BT.709/tv；原编辑器导出 `04ff69f3860f` 同帧数、无色彩标签。Vite/Playwright 日志及适配器回执绑定原件和归一化件。另有被片段门拒绝的 `round6-spec-6s-raw-export-8.467s.mp4` `576af4b34801`，254 帧 / 8.467s。`NOT_RUN`：官方 headless CLI、`agent_state_machine`、完整账号链。 | 0.0s 近空白，3.6s 明暗区分进度，6.8s 四节点可读。5s 原规格实得 7.233s，6s 规格超 8s 门槛。编辑器浏览器自动化实证推翻“必须人工点击”的退役依据。保留有时长约束的专项，正式无人值守链待验证。 |

**Manim 七段复测定位**（视频时长，统一静音）：`algo01` `82304e90fa58` 186 / 6.200s，`math01` `578f42b63af5` 197 / 6.567s，`attn01` `666bf94d5835` 189 / 6.300s，`deriv` `4f27ea6ea2e2` 189 / 6.300s，`focus01` `ae37173dfccf` 181 / 6.033s，`cycle01` `ee1384abbd1d` 187 / 6.233s，`graph01` `eb140f6ed80f` 191 / 6.367s。环图和曲线最长近静止 4.8s/2.8s。Round 7 总览“5 PASS + 1 PARTIAL”与正文不符，Round 7 六段应按该轮逐模板表记 **2 PASS / 4 PARTIAL**。本评对 Round 6 算法镜的 360px 观感再降为 PARTIAL。

**Easel 合成复测定位**（先报视频流，音频/容器可略长）：`R6/easel/easel-e1-single-srt.mp4` `bd25096f31f9` 1547 / 51.567s，`easel-e2-multi-shot.mp4` `e9a6ba98030b` 1546 / 51.533s，对照两条皆 1547。`R7/easel/easel-e1-1024-single-srt.mp4` `d445f7ff5cfe` 1382 / 约 46.067s，`easel-e2-1024-multi-shot.mp4` `9c2d30b5b0f9` 1381 / 46.033s，FFmpeg `ffmpeg-e{1,2}-1024.mp4` `8aef57ff2957` / `87cf98f7460a` 为 1382 / 1383 帧（E2 46.100s）。两套均 BT.709/tv，Easel 为 AAC 48k 双声道，FFmpeg 为单声道，PCM 不同。Easel E2 的音轨约 46.067s，报告中以 46.067s 概括整文件容易掩盖视频短一帧。多镜非整帧边界是本组条件，帧差不能外推为某合成器的固定表现。

## 解耦、同规格与证据完整性

- **H3 · PASS（实验渲染），生产链 PARTIAL。** 原始 spec SHA-256 前缀 FI `b4b1840dae30`、1024 `995b97d353ad`，均与 Round 3 manifest 相符。按 `engine + normalized spec` 复算六份 `inputs_sha256` 全相符，分引擎哈希不同符合定义。六份命令回执、留存的实际纯画面 SHA、成片 SHA、合成输入指纹均能闭合。传入的是同一账号的 WAV，SRT 与 36/31 条 `caption_events` 逐文本、起止毫秒一致，合成命令只加旁白。六条解码 PCM 在各账号内逐字节相同（FI `88f5b33a5fb3`，1024 `fd40778c9263`）。同项目 `placement/asset_id` 切换与回滚有 Round 3 测试路径及记录，本次未复跑正向渲染。Manim、Motion Canvas、Huashu 各用自身 spec 或 HTML，Easel 接的是已渲视频。统一回执结构和同题数据仅能支持各自的契约，跨这些契约的同一 JSON 实渲仍 `NOT_RUN`。生产 `m5_pipeline.stage_compose` 仍直连 Easel。 [正常入口切换测试](../../tests/test_engine_registry.py#L671) · [生产合成入口](../../src/contentops/workflow/m5_pipeline.py#L479)
- **1024 冻结证据 · PASS（自制夹具）。** 重新精确解出 A/B 的 f125/126、249/250、377/378，共 12 个冻结帧 RGB SHA 与三引擎回执均相符。例 A f125 `a6e534371599…`，f126 `9a429073fe0e…`。用既定 `crop=930:785:72:365:exact=1,scale=228:194:flags=area,format=gray` 复算三处读数 A/B 为 12.9646/4.9288、18.7637/4.7527、15.5141/0.0000。三引擎各 50 条证据段。HF 10.9s 的 B 切前 125 与 13.2s 的切后 126 画面/标签对应。画面上的「越接近 0 越连续」只在这三处固定裁切、同一对相邻帧内有测量支持，0.00 只表示采样像素相同。真实授权录屏覆盖仍为 0%，正式项目要求的 70% 未达。FI 的证据文件是同 SHA 的本地 FIFO 模型输出，真实服务实测 `NOT_RUN`。 [1024 读数文件](../../projects/e2e-1024-edit-evidence/sources/frame-pixel-measurement.json)
- **H5 · PASS（所核入口）。** 本机未配置渲染运行时变量，HF 和 Remotion film 实际命令返回 2、`RUNTIME_MISSING`、`receipt:null`，未知引擎返回 2、`ENGINE_UNKNOWN`。Remotion clip 预检明确返回 1。Round 7 的干净工作树回执与这些结果一致。Pillow 可用与显式选择失败是两件事。Motion Canvas 的 CLI readiness 表达编辑器要求，编辑器脚本已经能交出特定片段。
- **H7 · PARTIAL。** 两账号的视觉约束可与引擎选择分开，Round 5 导出件 `R5/dna/dna-1024-audio.mp4` `e52a8e7d7749`，1382 帧，同 PCM，30.5s 可见保留媒体区和读数区，`accent2` 取值与 Round 3 手配件不同。以 `f0585c0d` 的 `_pillow_font` 和同一份 `NotoSansSC-VF.ttf`（SHA `763146584cf0…`）请求字重 100/400/760/900，四个掩膜同 SHA `c5cb617f429a…`。轴名 `b'Weight'` 被转成字符串后无法命中 `weight`。复核当天分支上的修订实现输出四个不同掩膜，旧 MP4 仍保留细字。FI 18.0/28.1s 相对 HF 的纯画面灰度 MAD 7.84/8.06（270×480），Remotion 为 2.75/3.21。Round 3 的规格字重对齐在落盘画面未兑现。 [Round 9 字重修订](2026-12-31-round9-retest-report.md)

## 观感与对照结论

| 对照 | 360px 独立观察和复算 | 支持的判断 |
|---|---|---|
| **FI vs v4.2 临时对照** `d30ff8091c0e`、912 帧 / 30.400s | v4.2 16.90→17.25s 从处理位换成等待图，02 原位置消失。Round 3 HF 18.00→19.80s 保留队列坐标、结果板和 02，适合追因果。HF 数字为 129/257、最长 1.0s，v4.2 为 42/151、1.6s。HF 38.6→50.0s 又反复占用同一画布与小刻度，v4.2 的 17.25s 图表独立给了更大阅读面积。 | 局部对象连续性超过 v4.2，整片优胜未证。内容与时长均变，属于历史对照。 |
| **1024 vs v5 临时对照** `d67be0346264`、1279 帧 / 42.633s | v5 14.9→15.1s 从双窗切到单窗，32s 读数大且来源标注集中；15.0/34.8s 两次大变化、29.8–34.2s 连续近静止。Round 3 HF 33.0/36.6s 保住双窗、表格和任务对照对象，最长 1.2s、无大变化。26.1s 的密表和双窗细字在 v5 的大数字对照下更难扫读。 | 局部连续性及停顿改善，数字强调有退步。自制素材能讲剪法，无法验证线上实际操作。 |
| **小白debug / AI趋势报**（本机参考，只做画面分析） | 小白debug `b83f1c3e70d8`，13.5s 有 HTTP 代码、16.5s 手机与服务间的请求线、21.2s GPU 和排队对象。前 90s 活跃 293/449、最长 1.8s。AI趋势报 `042440052e9b`，6.8/17.8s 给出实际项目页面与文档位置，27.3/51.5s 转到项目结果界面，活动 248/335、最长 2.2s。 | FI 局部已做到常驻对象接力，参考能在场景间切换并持续加入新证据。1024 两窗的来源可信度和焦点切换仍弱。横竖画幅、选题及来源不同，活跃率仅供定位，整体超越参考未证。 |

**H2/H4/H6。** Round 1 FI 两引擎 4.2s 同有大段空白，Round 2 双账号整片最长 3.2–6.4s，Round 3 下降到 1.0–1.4s。Round 4/5 同引擎关掉状态线/时钟或改为固定画面，FI 最长近静止变为 5.8s，1024 为 20.4s。观察支持 H2 的分镜/节拍归因，字重证据证明引擎实现也影响可读性。H4 有限支持：FI 逐句卡片 `R4/fi-stitched-audio.mp4` 14.6/25.8s 只见标题换句，队列关系消失，活跃 35/257 对连续 Pillow 79/257。1024 卡片 30.5s 仍保有双窗与表格，95/229 对连续 Pillow 83/229、两者最长 1.4s，逐句标题重置的观感与近静止分数并不一致。Round 4/5 的混合片没有改善叙事证据，混接会露出字重/进度线差异。Easel E1/E2 是合成对照，不能单独用来回答连续画布对旧版五镜拼贴的优劣。旧五镜完全等条件复刻、H6 两账号独立优胜、H1 创始人认可基准，均 `NOT_RUN`。

### H1 的后续线索与独立复测

截至 Round 7，实验设计的 H1（指认基准）缺具名证据。[Round 9](2026-12-31-round9-retest-report.md)记载用户指认了 `2026-12-30/550-fifo-review/`，文件由当轮制作方选为 `x-superplay-future-intelligence-fifo-v3-audio-first.mp4`。本次独立校验得到 SHA-256 `5adaf10bd5a20bc7c6cffd049e4c783e684fc3771f4c2ab217017d37b24700a5`、762 帧 / 25.400s。目录归属有记录，具名确认该 SHA 和能把文件绑定到原定时任务的回执仍缺，H1 身份据此为 `PARTIAL`。

| 独立对照 | 复算和 360px 观察 | 支持的结论 |
|---|---|---|
| v3 8.6 / 16.5 / 23.8s，R3 FI HF 18.0 / 19.8 / 28.1s | v3 为 16/126 活跃、近静止 5.8s@18.4，R3 为 129/257、1.0s@0.0。R3 保留了 02 状态、明确列出本地复算命令和两组读数。v3 的 23.8s 将 3 秒和 5 秒标在上下对齐的等待条，字幕距底明显更远，扫读优于 R3 的小刻度和两行命令输出。v3 −18.3 LUFS / −1.5 dBTP，R3 −21.1 / −1.9。 | R3 在状态更新及复算信息上有进步，v3 保留数字强调与字幕位置优势。两条的时长和旁白不同，整片观感优胜 `NOT_RUN`。 |
| 目录内 `01.mp4` / `02.mp4`，4.20 / 8.33 / 12.60s | SHA `0914ae92e89a…` / `32a5995d30fe…`，各 540 帧 / 18.000s，解码 PCM 同 SHA `552e5ac82538…`。两条都是 45/89 活跃、2.4s@14.2。360px 下 `01` 的入口和队列框在切点后位移，`02` 保留位置，如 8.33s 的队列与处理位。 | 有同口播的构图对照实物，整帧活动率无法反映锚点位移。Issue #550 自有的 H1 验收还要求旧拼接与新连续样片的静音盲看，当前缺该具名结果。 [Issue #550](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/550) |

## Round 3 决策逐条复审

| Round 3 §3.1 决策 | 判定 | 截至 Round 7 应采用的表述 |
|---|---|---|
| 1. HyperFrames 作主链 | **需修正** | 同意 0.10.75 作下一轮双账号内部渲染首选，证据是两账号实际输出、360px 字重和同规格可换。生产选型、离线导入验收和按账号优胜尚未建立。 |
| 2. Pillow+FFmpeg 等价渲染、独立验证及回退 | **需修正** | 支持独立技术复核与显式离线诊断；字重实证推翻画面等价。合成可以用 FFmpeg，不能把这种成功转成 Pillow 的观感结论。 |
| 3. Remotion 专项留用 | **支持** | 限 `remotion-film` 的 React 专项。`remotion` clip 目前预检阻断，保留或退出需另决。 |
| 4. Manim 暂停待补测 | **需修正** | 可按模板管理：公式揭示和推导试用，其余问题镜头先修。七模板已实渲，暂停全引擎的事实依据已变。 |
| 5. Motion Canvas 建议退役 | **需修正** | 编辑器可由无头浏览器驱动，保留图解专项试验。原始时长偏差及编辑器 `.meta` 写入仍需约束。 |
| 6. Huashu Art Motion 暂停待补测 | **支持** | 暂停当前整片路径，依据是实际整片门禁和观感。DNA 换色白板可局部复用，退役旧自动卡片默认用法不等同删除所有模板。 |
| 7. Huashu Motion 暂停待补测 | **支持** | 0.3.1 已试手写片段，官方 QA 和色彩均有缺陷，且暂无相对 HF 的专项增益。 |
| 8a. Easel v0.3.0 暂停待补测 | **需修正** | 任合成器评估对照已完成至两账号，字幕、帧长、声道还要统一。现行生产职责依 ADR-023 处理，评估结果未改权威路径。 |
| 8b. Easel v0.2.1 建议退役 | **证据不足** | 保留回滚角色和 `NOT_RUN`。实测从未跑过，无质量依据作永久退役。 |

| Round 3 §3.2 退役项 | 独立证据与处置 |
|---|---|
| 1. 旧单镜作坊 + 硬切拼贴 | **需修正。** FI 卡片样片有重复重置问题，1024 卡片在同题实测指标打平。支持停用默认拼贴，旧五镜受控复刻尚缺。 |
| 2. 整屏替换转场 | **支持限用。** v4.2 的 17s、v5 的 15s 有焦点重置，同一对象的因果段优先连续。但本机 FI hold/replace 各 360 帧、17/59 活跃、最长均 1.6s，无法从技术统计推出禁用切换。两条参考也使用有叙事目的的场景切换。 |
| 3. Huashu 自动卡片/旧效果白名单 | **支持退出默认；逐效果退役证据不足。** Round 1 的空卡不是对 Huashu 各效果的实渲。Round 4 验证了白板换色可救可读性，Round 5 验证了本次拼接用法的交付失败。 |
| 4. Remotion 逐镜 clip 模板 | **证据不足。** 本轮依赖预检失败只能支持暂停该入口，不能支持对 `rag_flow/annotation/title_card` 逐项观感判废。 |
| 5. 固定尾白和长停留 | **支持替换当前节拍。** Round 2→3 与 Round 4/5 消融支持让状态跟随语义推进。仅改运动层就会显著变动 MAD，实际听感与固定 0.14s 句隙的适用性仍待具名听审。 |
| 6. 通用字幕样式与 `<hl>` | **证据不足。** [T5](2026-12-30-t5-caption-evidence.md) 有隔离样片，接入主时间轴及具名选型 `NOT_RUN`。Easel 双字幕只证明所有权冲突。 |
| 7. DNA 默认强绑 Huashu | **支持移除。** 两账号 DNA 与显式引擎独立，三引擎可用同一规格出候选。 |
| 8. 将自制动画当真实证据 | **支持禁止该用途。** 可复算的 A/B 帧只对应原自制动画，现有标题和结尾已交代来源，授权真实录屏仍缺。 |

## 治理核验

- Round 7 受审提交 `f0585c0d` 在已登记分支 `feat/550-round2-material`（PR #559，登记复核日 2027-01-13）。Round 1–7 制作提交引用 #550，两次审计在提交标题中写明 #550。`git merge-base --is-ancestor f0585c0d origin/main` 返回 1。PR #559 为 OPEN/DRAFT，实际基线是叠加分支 `Xander-Xai/repo-delivery-readiness-audit`（Draft #551），`mergedAt=null`。受审提交三项 CI 有历史 PASS 记录，Orca 复核开始时 `bdba92db` 三项均 PASS。分支在复核期间推进了后续文档提交，新 head 的 CI 需按各自运行结果读取。关联 Issue #550 仍 OPEN，本报告登记处置为实验评估已交付、生产验收待办。 [Draft PR #559](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/559) · [Issue #550](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/550) · [Round 7 CI](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/52899940426) · [复核开始时的 CI](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/52976200576)
- 叠加基点到 head 的历史和树差均无 `.runtime/easel/`、`Easel/`、`runtime/easel-pins.json` 或 `runtime/easel.lock.json` 修改。Round 6 登记 `.runtime/easel-v030` 的隔离运行时及 overlay 元数据。引擎校验命令刷新了本地校验时间戳，评估已还原这一副作用。对历史忽略目录的每次写操作没有完整日志，无法仅凭 Git 证明。
- 六条落盘回执和验收清单均保留 `production_ready:false`、`publish_authorized:false`、`human_review:NOT_RUN`，专项素材也未见已批准的成片回执。Round 7 Motion Canvas 统一回执的 `human-exported` 注释与编辑器日志的自动点击不一致，应更正溯源描述，导出事实有原件、日志和导入回执支持。Round 1–7 旁白和渲染记录走本地 SAPI、Node/Python、FFmpeg 或编辑器路径，未发现付费调用、平台发布或正式批准的证据。历史账单与平台后台未查询。后续轮次的 MiniMax 流程属于其他验收对象。本次仅复核本地素材与 GitHub 状态，未调用 Claude Code 或付费 provider，未发布或批准人审。
- 初次评估的 `dev_check.py` 记录为 12/12 通过。本次仅改报告，按 L0 检查文档差异与链接。原始读数与联系表保留在任务临时区供复查，版权参考仅在本机分析。临时文件保留待后续清理审批。

## 制作链与后续决策

**同意当前最佳实验组合：HyperFrames 0.10.75 画面 + FFmpeg 合成。** Pillow 与 Remotion 用于同 spec 的独立检查，Pillow 作为显式诊断回退，Remotion film 作 React 专项。单片使用同一画面渲染器。需要公式推导时可试 Manim 已可读模板，按独立片段合同验证时长与字幕位置。实测内部链从「现有证据 + 已有旁白 WAV 与 SRT → 规范化 shot spec 与证据校验 → 画面渲染和字幕 → FFmpeg 合成并关联回执 → `video_eval` 与 360px 目检」成立。

**不同意称为完整生产链。** 生产流程还要先过账号路由、签署 pre-copy 和 creator grill，再接授权素材、`capture-plan`、claims 与旁白/ASR，统一时间轴和字幕责任，走正式 M5 合成、`qc_video`、真机与具名人审后才能交付。当前正常生产入口仍调用 Easel，SAPI 属诊断语音，双账号实验绕开了未获验收的接入段。FI 可进内部审片，1024 可作剪辑教学诊断件，两个账号均未达到生产成片验收。

### 必须修

1. 若选 Pillow 为正式回退，用修订实现重测目标账号的可读性，保留字体摘要与回执。优先看 FI 18.0/28.1s 的时钟和刻度、1024 26.1/30.5s 的双窗小字和读数优先级。
2. 在 1024 正式候选接入授权操作录屏，绑定每镜来源、帧号与 claim，复跑真实素材比例及 `qc_video`。FI 继续明确示例模型范围。两账号需有可验收旁白与具名 360px 静音及带声整片评审。
3. 同一次正式合成只保留一个字幕渲染责任方，按整数帧规划镜界。用 ADR-023 既定夹具统一声道、声轨长度、字幕样式和帧栅格再比较。Motion Canvas/Manim 等片段的声明时长偏差，应在插入整片前显式处理。

### 建议

1. 补齐 59 条索引漏掉的五件，修订 Round 7 Manim 总览及 Motion Canvas 导出回执注释。把可公开的输入指纹、工具版本与复跑命令随各轮产物保管。
2. 评审先看 1024 的 26.1s、30.5–36.6s 和 FI 的 18–20s、38.6–50s。把字幕、读数、素材可信度与声画节拍分别记录。只为仍影响选型的问题补旧五镜拼贴对照和专项模板试验。

### 待用户拍板

1. 在已指认的 H1 目录内确认基准文件 SHA 或提供原定时任务回执，给出 1024 录屏、两账号旁白的授权范围与具名审片人。
2. 决定 ADR-023 的评估及生产合成边界、HyperFrames 版本双轨或离线验收安排，以及是否为 Remotion clip 安装依赖。Manim、Motion Canvas、Huashu 的额外维护投入可按具体镜头需求定，Easel v0.2.1 回滚角色的正式退役另决。
